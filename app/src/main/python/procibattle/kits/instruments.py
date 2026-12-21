"""Musical instruments, in the "tabletop" atlas (its woods, metals and felts plus a spruce top, rosewood, a
sunburst finish, piano keys, piano black, drum heads and shells, cymbal bronze, nickel, speaker cloth and
accordion bellows):

  instruments/held   guitar, electric guitar, bass guitar, ukulele, lute, accordion, marching drum (each
                     hangs from a strap: a "front" socket that a character's chest takes), violin, bow,
                     flute, recorder, clarinet, trumpet, trombone, tambourine, maracas and a drumstick
                     (each with a "grip" socket for a hand).
  instruments/large  upright piano, grand piano, keyboard on a stand, drum kit, harp, cello, double bass,
                     xylophone, music stand, amplifier and microphone stand, standing on the ground. A
                     "player" socket marks where the player sits or stands (+Y up, its up vector the way
                     the player faces); a piano's bench and a drummer's stool come with them.

Every instrument's meta["music"] names the procibattle.music voice it sounds with ({"voice", "range": [low,
high] MIDI pitches}, or {"voice": "drums", "hits": [...]} for drums: play them with music.note()), and
meta["play"] the figure clip that plays it ({"clip", "socket", "seated"}: figure.PLAY_CLIPS). Moving parts
(the accordion's bellows, a drum kit's cymbals, a harp's strings) have a play clip of their own.

Sizes are real-world metres. A strapped instrument's model space is the player's: the player faces +Z, its
left hand is +X, and the strap socket sits on the chest. Plain finishes only: no makers' names, logos or
lettering. Standard library only.
"""

import copy
import math

from .. import assembly as asm
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, rot_z, sphere, translate, triangulate
from ..registry import register
from ..shapes import lathe
from . import houses as H
from .items import hoop, tube

LAYOUT = "tabletop"
TAU = 2 * math.pi
OCTAVE = 0.1645                 # seven white keys of a full-size keyboard


def _rng(*key):
    return H.rng_for("instruments", *key)


def _model(name, kind, **meta):
    return H.model(name, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- shared pieces

def _outline(half_width, x0, x1, n=14):
    """A closed outline in (x, y), symmetric about y = 0: half_width(x) from x0 to x1 (both ends closed)."""
    xs = [x0 + (x1 - x0) * (0.5 - 0.5 * math.cos(math.pi * k / n)) for k in range(n + 1)]
    right = [(x, -half_width(x)) for x in xs]
    left = [(x, half_width(x)) for x in reversed(xs[1:-1])]
    return right + left


def _bouts(lower, upper, length, waist=0.0):
    """A guitar's (violin's) half width along its length (x from -length / 2, the lower bout, to +length / 2)."""
    h = length / 2
    c1, r1 = -h + lower, lower
    c2, r2 = h - upper, upper

    def w(x):
        a = math.sqrt(max(r1 * r1 - (x - c1) ** 2, 0.0))
        b = math.sqrt(max(r2 * r2 - (x - c2) ** 2, 0.0))
        return max(a, b, waist) if c1 <= x <= c2 else max(a, b)
    return w


def _slab(mesh, outline, z0, z1, front, side, back=None):
    """An outline in (x, y) made solid from z0 (back) to z1 (front); each face maps the whole tile once."""
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
    uv = [((x - bx0) / (bx1 - bx0), (by1 - y) / (by1 - by0)) for x, y in outline]
    for z, mat, sign in ((z1, front, 1.0), (z0, back or side, -1.0)):
        for i, j, k in triangulate(outline):
            pts = [(outline[q][0], outline[q][1], z) for q in (i, j, k)]
            c = sum(p[0] for p in pts) / 3, sum(p[1] for p in pts) / 3
            mesh.poly(pts, mat, outward=(c[0], c[1], z - sign), uvs=[uv[i], uv[j], uv[k]])
    n = len(outline)
    cx, cy = sum(xs) / n, sum(ys) / n
    for i in range(n):
        (ax, ay), (bx, by) = outline[i], outline[(i + 1) % n]
        mesh.poly([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)], side,
                  outward=(cx, cy, (z0 + z1) / 2))
    return mesh


def _strings(mesh, x0, x1, count, spread0, spread1, z, mat="nickel", r=0.0008):
    """Strings along x from x0 to x1, fanning from spread0 to spread1 (their total width), at height z."""
    for k in range(count):
        t = (k - (count - 1) / 2) / max(count - 1, 1)
        mesh.merge(tube([(x0, t * spread0, z), (x1, t * spread1, z)], r, mat, 3))


def _pegs(mesh, x0, x1, y, z, count, side=1.0, mat="nickel"):
    for k in range(count):
        x = x0 + (x1 - x0) * (k + 0.5) / count
        mesh.merge(cylinder(0.004, 0.004, 0.03, mat, 6, "y", (x, y + side * 0.015, z)))
        mesh.merge(box(0.012, 0.004, 0.016, mat, center=(x, y + side * 0.032, z)))


def _place(mesh, at, tilt, frame_mesh):
    """Merge frame_mesh (built along +X) into mesh, turned up by tilt about Z and moved to `at`."""
    mesh.merge(frame_mesh, compose(translate(*at), rot_z(tilt)))
    return mesh


def _keybed(mesh, octaves, x0, y, z_back, depth, cheeks="piano_black"):
    """A keyboard's keys from x0 (lowest note, the player's left is -X here) along +X, front edge at
    z_back + depth: one piano_keys tile per octave."""
    for k in range(octaves):
        a, b = x0 + k * OCTAVE, x0 + (k + 1) * OCTAVE
        mesh.poly([(a, y, z_back), (b, y, z_back), (b, y, z_back + depth), (a, y, z_back + depth)], "piano_keys",
                  outward=((a + b) / 2, y - 1.0, z_back + depth / 2), uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
    w = octaves * OCTAVE
    mesh.merge(box(w, 0.03, 0.01, "piano_black", center=(x0 + w / 2, y - 0.015, z_back + depth + 0.005)))
    for x in (x0 - 0.02, x0 + w + 0.02):
        mesh.merge(box(0.04, 0.05, depth + 0.02, cheeks, center=(x, y, z_back + depth / 2)))
    return w


def _flare(mesh, x0, x1, r0, r1, mat, sides=14, steps=5, power=3.0):
    """A bell along +X: radius r0 at x0 opening to r1 at x1 (a horn's flare)."""
    prof = [(r0 + (r1 - r0) * (k / steps) ** power, x0 + (x1 - x0) * k / steps) for k in range(steps + 1)]
    bell = lathe(prof, sides, mat, caps=False)
    mesh.merge(bell, rot_z(-math.pi / 2))
    return mesh


def _copy(m):
    f = copy.copy(m)
    f.parts = {k: copy.copy(p) for k, p in m.parts.items()}
    return f


# --------------------------------------------------------------------------- held

STRAPPED = ["guitar", "electric_guitar", "bass_guitar", "ukulele", "lute", "accordion", "marching_drum"]
HANDHELD = ["violin", "bow", "flute", "recorder", "clarinet", "trumpet", "trombone", "tambourine", "maracas",
            "drumstick"]
HELD = STRAPPED + HANDHELD

MUSIC = {  # voice and MIDI range of each instrument (procibattle.music.note)
    "guitar": ("guitar", 40, 84), "electric_guitar": ("e_guitar", 40, 86), "bass_guitar": ("pluck_bass", 28, 60),
    "ukulele": ("guitar", 60, 81), "lute": ("lute", 43, 79), "accordion": ("organ", 53, 89),
    "violin": ("fiddle", 55, 96), "bow": ("fiddle", 55, 96), "flute": ("flute", 60, 96),
    "recorder": ("flute", 72, 98), "clarinet": ("clarinet", 50, 91), "trumpet": ("lead", 54, 82),
    "trombone": ("stabs", 40, 72), "piano": ("piano", 21, 108), "grand_piano": ("piano", 21, 108),
    "keyboard": ("organ", 36, 96), "harp": ("harp", 24, 103), "cello": ("strings", 36, 76),
    "double_bass": ("bass_soft", 28, 55), "xylophone": ("mallet", 65, 96), "amp": ("e_guitar", 40, 86),
}
HITS = {"marching_drum": ["snare", "tom_high"], "tambourine": ["shaker", "hat"], "maracas": ["shaker"],
        "drumstick": ["snare", "tom_high", "tom_low"],
        "drum_kit": ["kick", "snare", "hat", "open_hat", "tom_high", "tom_low", "crash"]}
PLAY = {  # the figure clip that plays it, the socket the player holds it by, seated?
    "guitar": ("strum", "front", False), "electric_guitar": ("strum", "front", False),
    "bass_guitar": ("strum", "front", False), "ukulele": ("strum", "front", False), "lute": ("strum", "front", False),
    "accordion": ("squeeze", "front", False), "marching_drum": ("march_drum", "front", False),
    "violin": ("fiddle", "grip", False), "bow": ("fiddle", "grip", False), "flute": ("flute", "grip", False),
    "recorder": ("horn", "grip", False), "clarinet": ("horn", "grip", False), "trumpet": ("horn", "grip", False),
    "trombone": ("horn", "grip", False), "tambourine": ("shake", "grip", False), "maracas": ("shake", "grip", False),
    "drumstick": ("march_drum", "grip", False),
    "piano": ("keys_seated", "player", True), "grand_piano": ("keys_seated", "player", True),
    "keyboard": ("keys", "player", False),
    "drum_kit": ("drum", "player", True), "harp": ("harp", "player", True), "cello": ("cello", "player", True),
    "double_bass": ("strum", "player", False), "xylophone": ("mallets", "player", False),
}


SEATED_CLIPS = ["keys_seated", "drum", "cello", "harp"]   # figure.PLAY_CLIPS played sitting (origin at the seat)


def _meta(m, variant):
    if variant in MUSIC:
        voice, lo, hi = MUSIC[variant]
        m.meta["music"] = {"voice": voice, "range": [lo, hi]}
    elif variant in HITS:
        m.meta["music"] = {"voice": "drums", "hits": list(HITS[variant])}
    if variant in PLAY:
        clip, sock, seated = PLAY[variant]
        m.meta["play"] = {"clip": clip, "socket": sock, "seated": seated}


def _guitar(rng, variant):
    """A flat-topped guitar (or ukulele, lute or solid-body) built along +X, its back at z = 0."""
    g, parts = Mesh(), {}
    if variant in ("guitar", "ukulele"):
        s = 1.0 if variant == "guitar" else 0.5
        length, depth = 0.5 * s, 0.1 * s
        out = _outline(_bouts(0.19 * s, 0.145 * s, length, 0.12 * s), -length / 2, length / 2, 16)
        top = rng.pick(["spruce_top", "sunburst", "spruce_top"] if s == 1.0 else ["maple", "mahogany", "spruce_top"])
        _slab(g, out, 0.0, depth, top, rng.pick(["rosewood", "mahogany", "maple"]))
        g.merge(cylinder(0.044 * s, 0.044 * s, 0.002, "ebony", 16, "z", (0.07 * s, 0.0, depth + 0.001)))
        g.merge(box(0.025 * s, 0.11 * s, 0.008, "ebony", center=(-0.15 * s, 0.0, depth + 0.004)))
        neck_x0, neck_len, strings, nut = length / 2, (0.43 if s == 1.0 else 0.25), (6 if s == 1.0 else 4), 0.045 * s
        bridge_x = -0.15 * s
    elif variant == "lute":   # a pear-shaped bowl back, a flat top with a rose, the pegbox bent sharply back
        length = 0.46
        dome = sphere(1.0, rng.pick(["maple", "walnut", "rosewood"]), 5, 14, hemisphere=True)
        dome = dome.transformed(compose(translate(0.0, 0.0, 0.16), rot_x(-math.pi / 2), _scale(0.25, 0.16, 0.16)))
        g.merge(dome)
        out = _outline(lambda x: 0.16 * math.sqrt(max(1 - (x / 0.25) ** 2, 0.0)), -0.25, 0.25, 16)
        _slab(g, out, 0.155, 0.162, "spruce_top", "maple")
        g.merge(cylinder(0.04, 0.04, 0.002, "ebony", 16, "z", (0.05, 0.0, 0.163)))
        g.merge(box(0.02, 0.12, 0.006, "ebony", center=(-0.16, 0.0, 0.165)))
        neck_x0, neck_len, strings, nut, bridge_x, depth = 0.24, 0.26, 8, 0.07, -0.16, 0.16
    else:  # electric_guitar / bass_guitar: a solid body with two horns, pickups, knobs and a scratch plate
        bass = variant == "bass_guitar"
        length, depth = (0.5 if bass else 0.44), 0.045
        pts = [(-0.22, 0.0), (-0.2, -0.13), (-0.1, -0.165), (0.02, -0.13), (0.1, -0.11), (0.2, -0.13), (0.24, -0.1),
               (0.16, -0.05), (0.15, 0.0), (0.2, 0.06), (0.26, 0.12), (0.22, 0.15), (0.12, 0.11), (0.02, 0.13),
               (-0.1, 0.165), (-0.2, 0.13)]
        k = length / 0.48
        out = [(x * k, y * (1.08 if bass else 1.0)) for x, y in pts]
        body = rng.pick(["drum_shell", "piano_black", "sunburst", "plastic_red", "plastic_blue", "plastic_white"])
        _slab(g, out, 0.0, depth, body, body)
        guard = [(-0.12, -0.08), (0.12, -0.09), (0.16, -0.04), (0.14, 0.05), (0.02, 0.06), (-0.1, 0.04)]
        _slab(g, [(x * k, y) for x, y in guard], depth, depth + 0.002, rng.pick(["plastic_white", "plastic_black"]),
              "plastic_white")
        for px in ((-0.02,) if bass else (-0.03, 0.06)):
            g.merge(box(0.025, 0.07, 0.006, "piano_black", center=(px * k, 0.0, depth + 0.005)))
        for kx, ky in ((-0.15, 0.08), (-0.11, 0.1)):
            g.merge(cylinder(0.009, 0.009, 0.014, "nickel", 8, "z", (kx * k, ky, depth + 0.007)))
        g.merge(box(0.03, 0.075, 0.006, "nickel", center=(-0.12 * k, 0.0, depth + 0.003)))
        neck_x0, neck_len, strings, nut, bridge_x = 0.15 * k, (0.66 if bass else 0.43), (4 if bass else 6), 0.043, \
            -0.12 * k
    # the neck and fingerboard, the headstock and its pegs, the strings
    neck_w = nut * (0.95 if variant != "lute" else 1.0)
    zt = depth + 0.006 if variant != "lute" else 0.168
    g.merge(box(neck_len, 0.022, neck_w, rng.pick(["mahogany", "maple"]), center=(neck_x0 + neck_len / 2, 0.0, 0.0))
            .transformed(compose(translate(0.0, 0.0, zt - 0.016), rot_x(math.pi / 2))))
    g.merge(box(neck_len, 0.005, neck_w, rng.pick(["rosewood", "ebony"]), center=(neck_x0 + neck_len / 2, 0.0, 0.0))
            .transformed(compose(translate(0.0, 0.0, zt - 0.0025), rot_x(math.pi / 2))))
    for f in range(1, 12):   # frets, closer together up the neck
        fx = neck_x0 + neck_len * (1 - 2 ** (-f / 12)) * 1.6
        if fx < neck_x0 + neck_len - 0.01:
            g.merge(box(0.0015, neck_w * 0.98, 0.0012, "nickel", center=(fx, 0.0, zt + 0.0004)))
    hx = neck_x0 + neck_len
    head = Mesh()
    hl = 0.16 if variant != "lute" else 0.14
    head.merge(box(hl, 0.016, nut * 1.7, rng.pick(["rosewood", "ebony", "mahogany"]), center=(hl / 2, 0.0, 0.0))
               .transformed(rot_x(math.pi / 2)))
    _pegs(head, 0.02, hl - 0.01, nut * 0.85, 0.0, (strings + 1) // 2, 1.0)
    _pegs(head, 0.02, hl - 0.01, -nut * 0.85, 0.0, strings // 2, -1.0)
    back = 1.4 if variant == "lute" else 0.25
    g.merge(head, compose(translate(hx, 0.0, zt - 0.01), rot_y(back)))
    _strings(g, bridge_x, hx, strings, nut * (1.4 if variant != "lute" else 1.2), nut * 0.8, zt + 0.003)
    return g, parts, depth


def _scale(sx, sy, sz):
    return [[sx, 0.0, 0.0, 0.0], [0.0, sy, 0.0, 0.0], [0.0, 0.0, sz, 0.0], [0.0, 0.0, 0.0, 1.0]]


def held(variant="guitar", seed=0):
    rng = _rng("held", variant, seed)
    m = _model(f"{variant}_{seed}", "item")
    mesh = Mesh()
    front = None     # (pos, normal) of the strap socket
    grip = ((0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0))
    if variant in ("guitar", "electric_guitar", "bass_guitar", "ukulele", "lute"):
        g, _, depth = _guitar(rng, variant)
        small = variant == "ukulele"
        # slung across the body, the neck up to the player's left (+X), the back against the chest
        at = (-0.06, -0.12, 0.0) if small else (-0.1, -0.24, 0.0)
        tilt = 0.45 if small else 0.32
        _place(mesh, at, tilt, g)
        mesh.merge(tube([(at[0] - 0.22, at[1] + 0.02, 0.02), (-0.18, 0.12, -0.02), (0.0, 0.2, -0.05),
                         (0.16, 0.1, -0.02), (at[0] + 0.3 * math.cos(tilt), at[1] + 0.3 * math.sin(tilt), 0.02)],
                        0.006, "leather", 4))
        front = ((0.0, 0.0, 0.0), (0.0, 0.0, -1.0))
        neck = 0.48 if variant == "guitar" else 0.4
        gx, gy = at[0] + neck * math.cos(tilt), at[1] + neck * math.sin(tilt)
        grip = ((gx, gy, depth / 2), (-math.cos(tilt), -math.sin(tilt), 0.0), (0.0, 0.0, 1.0))
        m.add("body", mesh)
    elif variant == "accordion":  # two end boxes and the pleated bellows between them; keys on the right end
        body = rng.pick(["drum_shell", "piano_black", "plastic_red", "plastic_white"])
        y, z, hgt, dep = -0.24, 0.11, 0.4, 0.2
        right = Mesh()
        right.merge(box(0.08, hgt, dep, body, center=(0.0, 0.0, 0.0)))
        right.poly([(-0.04, -hgt / 2 + 0.03, dep / 2 + 0.001), (0.04, -hgt / 2 + 0.03, dep / 2 + 0.001),
                    (0.04, hgt / 2 - 0.03, dep / 2 + 0.001), (-0.04, hgt / 2 - 0.03, dep / 2 + 0.001)], "piano_keys",
                   outward=(0.0, 0.0, 0.0), uvs=[(1, 1), (1, 0), (0, 0), (0, 1)])
        left = Mesh()
        left.merge(box(0.08, hgt, dep, body, center=(0.0, 0.0, 0.0)))
        for k in range(12):
            left.merge(cylinder(0.006, 0.006, 0.006, "ivory", 6, "z", (0.0, -0.15 + k * 0.027, dep / 2 + 0.003)))
        m.add("body", right, offset=(-0.17, y, z))
        m.add("left_end", left, offset=(0.17, y, z), parent=None)
        for k in range(4):      # four pleated sections that spread apart as the bellows open
            pleats = box(0.07, hgt * 0.96, dep * 0.96, "bellows_pleat", center=(0.0, 0.0, 0.0))
            m.add(f"bellows_{k}", pleats, offset=(-0.105 + k * 0.07, y, z))
        m.meta["moving"] = [{"part": "left_end", "kind": "slide", "axis": "x", "amount": 0.08}] + [
            {"part": f"bellows_{k}", "kind": "slide", "axis": "x", "amount": 0.08 * (k + 0.5) / 4} for k in range(4)]
        front = ((0.0, 0.0, 0.0), (0.0, 0.0, -1.0))
        grip = ((0.17, y, z - dep / 2), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))
    elif variant == "marching_drum":  # a snare on a strap, tilted towards the player, its head up
        r, d = 0.18, 0.15
        drum = Mesh()
        drum.merge(cylinder(r, r, d, rng.pick(["drum_shell", "plastic_white", "piano_black"]), 20, "y",
                            cap_mats=("drum_head", "drum_head")))
        for yy in (-d / 2, d / 2):
            drum.merge(hoop(r + 0.004, 0.006, "nickel", yy, 20))
        for k in range(8):
            a = k * TAU / 8
            drum.merge(box(0.006, d * 0.8, 0.006, "nickel", center=(math.cos(a) * (r + 0.006), 0.0,
                                                                    math.sin(a) * (r + 0.006))))
        mesh.merge(drum, compose(translate(0.0, -0.42, r + 0.06), rot_x(0.25)))
        mesh.merge(tube([(-0.12, -0.36, 0.08), (-0.12, 0.05, 0.0), (0.0, 0.18, -0.02), (0.12, 0.05, 0.0),
                         (0.12, -0.36, 0.08)], 0.008, "leather", 4))
        front = ((0.0, 0.0, 0.0), (0.0, 0.0, -1.0))
        m.add("body", mesh)
    elif variant in ("violin", "bow"):
        if variant == "violin":   # held by the neck: the body runs back from the hand (-Y), the scroll ahead
            v = Mesh()
            out = _outline(_bouts(0.1, 0.083, 0.356, 0.056), -0.178, 0.178, 16)
            wood = rng.pick(["maple", "mahogany", "sunburst"])
            _slab(v, out, -0.02, 0.02, wood, "maple", wood)
            v.merge(box(0.27, 0.006, 0.026, "ebony", center=(0.2, 0.0, 0.0)).transformed(
                compose(translate(0.0, 0.0, 0.024), rot_x(math.pi / 2))))
            v.merge(box(0.13, 0.02, 0.025, "maple", center=(0.24, 0.0, 0.0)).transformed(
                compose(translate(0.0, 0.0, 0.012), rot_x(math.pi / 2))))
            v.merge(box(0.08, 0.018, 0.03, "maple", center=(0.34, 0.0, 0.012)))
            v.merge(hoop(0.012, 0.006, "maple", 0.0, 8, "y", (0.39, 0.0, 0.012)))
            _pegs(v, 0.31, 0.37, 0.015, 0.012, 2, 1.0, "ebony")
            _pegs(v, 0.31, 0.37, -0.015, 0.012, 2, -1.0, "ebony")
            v.merge(box(0.06, 0.04, 0.008, "ebony", center=(-0.13, 0.0, 0.026)))
            v.merge(box(0.006, 0.035, 0.016, "maple", center=(-0.06, 0.0, 0.028)))
            v.merge(box(0.05, 0.05, 0.012, "ebony", center=(-0.17, 0.035, 0.026)))
            _strings(v, -0.1, 0.32, 4, 0.03, 0.018, 0.034)
            mesh.merge(v, compose(rot_z(-math.pi / 2), translate(-0.26, 0.0, 0.0)))
        else:     # a bow: the stick over a flat ribbon of hair, the frog at the grip
            _rod_y(mesh, 0.0, 0.72, 0.004, "rosewood")
            mesh.merge(box(0.012, 0.66, 0.002, "drum_head", center=(0.0, 0.36, -0.012)))
            mesh.merge(box(0.014, 0.045, 0.022, "ebony", center=(0.0, 0.03, -0.01)))
            mesh.merge(box(0.01, 0.025, 0.018, "rosewood", center=(0.0, 0.715, -0.008)))
        m.add("body", mesh)
    elif variant in ("flute", "recorder", "clarinet"):   # a tube along +Y from the grip; the mouth end at -Y
        if variant == "flute":
            _rod_y(mesh, -0.22, 0.45, 0.0095, "nickel", 12)
            mesh.merge(box(0.02, 0.03, 0.004, "nickel", center=(0.0, -0.17, 0.011)))
            for k in range(13):
                mesh.merge(cylinder(0.006, 0.006, 0.004, "nickel", 8, "z", (0.0, -0.05 + k * 0.035, 0.0105)))
        elif variant == "recorder":
            mat = rng.pick(["maple", "walnut", "plastic_white"])
            _rod_y(mesh, -0.12, 0.2, 0.011, mat, 10)
            mesh.merge(cylinder(0.011, 0.014, 0.05, mat, 10, "y", (0.0, 0.205, 0.0)))
            mesh.merge(cylinder(0.013, 0.008, 0.035, mat, 10, "y", (0.0, -0.137, 0.0)))
            for k in range(7):
                mesh.merge(cylinder(0.003, 0.003, 0.002, "ebony", 6, "z", (0.0, -0.07 + k * 0.035, 0.0105)))
        else:
            _rod_y(mesh, -0.2, 0.32, 0.0125, "ebony", 10)
            bell = lathe([(0.0125, 0.0), (0.018, 0.04), (0.03, 0.07), (0.034, 0.08)], 12, "ebony", caps=False)
            mesh.merge(bell, translate(0.0, 0.32, 0.0))
            mesh.merge(cylinder(0.01, 0.005, 0.07, "ebony", 10, "y", (0.0, -0.235, 0.0)))
            for k in range(9):
                mesh.merge(box(0.004, 0.02, 0.002, "nickel", center=(0.0, -0.12 + k * 0.045, 0.0125)))
                mesh.merge(cylinder(0.005, 0.005, 0.003, "nickel", 6, "z", (0.006, -0.11 + k * 0.045, 0.012)))
        m.add("body", mesh)
    elif variant == "trumpet":  # leadpipe, three valves, a looped tube and the bell ahead along +Z
        brass = rng.pick(["brass", "brass", "silver", "gold"])
        mesh.merge(tube([(0.0, 0.035, -0.18), (0.0, 0.035, 0.12)], 0.006, brass, 6))
        mesh.merge(cylinder(0.003, 0.008, 0.03, "silver", 6, "z", (0.0, 0.035, -0.19)))
        for k in range(3):
            z = -0.03 + k * 0.025
            mesh.merge(cylinder(0.009, 0.009, 0.075, brass, 8, "y", (0.0, 0.0, z)))
            mesh.merge(cylinder(0.007, 0.007, 0.012, "ivory", 8, "y", (0.0, 0.044, z)))
        mesh.merge(tube([(0.0, -0.03, 0.04), (0.0, -0.03, -0.12), (0.0, 0.0, -0.15), (0.0, 0.035, -0.12)], 0.006,
                        brass, 6))
        b = Mesh()
        _flare(b, 0.0, 0.14, 0.006, 0.06, brass)
        mesh.merge(b, compose(translate(0.0, 0.035, 0.11), rot_y(-math.pi / 2)))
        grip = ((0.0, -0.04, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0))
        m.add("body", mesh)
    elif variant == "trombone":   # the long slide (two tubes and a crook) ahead, the bell over the shoulder
        brass = rng.pick(["brass", "brass", "silver"])
        for x in (-0.03, 0.03):
            mesh.merge(tube([(x, 0.0, -0.05), (x, 0.0, 0.62)], 0.007, brass, 6))
        mesh.merge(tube([(-0.03, 0.0, 0.62), (0.0, 0.0, 0.66), (0.03, 0.0, 0.62)], 0.007, brass, 6))
        mesh.merge(tube([(0.03, 0.0, -0.05), (0.03, 0.06, -0.15), (0.03, 0.1, 0.25)], 0.007, brass, 6))
        mesh.merge(box(0.07, 0.01, 0.01, brass, center=(0.0, 0.0, 0.1)))
        b = Mesh()
        _flare(b, 0.0, 0.25, 0.007, 0.1, brass, 16)
        mesh.merge(b, compose(translate(0.03, 0.1, 0.22), rot_y(-math.pi / 2)))
        mesh.merge(cylinder(0.003, 0.009, 0.03, "silver", 6, "z", (-0.03, 0.0, -0.065)))
        m.add("body", mesh)
    elif variant == "tambourine":  # a wooden hoop with a skin, pairs of jingles in slots round it
        r = 0.12
        mesh.merge(cylinder(r, r, 0.045, rng.pick(["maple", "walnut", "plastic_red"]), 20, "z", (0.0, r, 0.0),
                            cap_mats=("drum_head", "drum_head")))
        for k in range(5):
            a = TAU * (k + 0.5) / 5
            for dz in (-0.008, 0.008):
                mesh.merge(cylinder(0.022, 0.022, 0.003, "nickel", 10, "z",
                                    (math.cos(a) * (r + 0.004), r + math.sin(a) * (r + 0.004), dz)))
        m.add("body", mesh)
    elif variant == "maracas":  # a round head on a turned handle
        mat = rng.pick(["drum_shell", "plastic_yellow", "plastic_red", "maple"])
        _rod_y(mesh, -0.06, 0.08, 0.012, rng.pick(["maple", "walnut"]), 8)
        mesh.merge(sphere(0.045, mat, 6, 10, (0.0, 0.12, 0.0), (1.0, 1.15, 1.0)))
        m.add("body", mesh)
    else:  # drumstick: a tapered stick with a bead tip
        _rod_y(mesh, -0.1, 0.3, 0.007, rng.pick(["maple", "walnut"]), 8, 0.004)
        mesh.merge(sphere(0.0055, "maple", 3, 6, (0.0, 0.305, 0.0), (1.0, 1.4, 1.0)))
        m.add("body", mesh)
    if not m.parts:
        m.add("body", mesh)
    part = "body"
    pos, normal, up = grip
    asm.add_socket(m, "grip", pos, normal, up, part, 0.03, kind="grip")
    if front:
        p0 = m.parts[part].offset
        fp = tuple(a - b for a, b in zip(front[0], p0))
        asm.add_socket(m, "front", fp, front[1], (0.0, 1.0, 0.0), part, 0.2, kind="front")
    _meta(m, variant)
    (x0, y0, z0), (x1, y1, z1) = m.world_mesh().bounds()
    m.meta.update(length=round(max(x1 - x0, y1 - y0, z1 - z0), 3), footprint=[round(x1 - x0, 3), round(z1 - z0, 3)])
    return m


def _rod_y(mesh, y0, y1, r, mat, sides=8, r1=None):
    mesh.merge(cylinder(r, r if r1 is None else r1, y1 - y0, mat, sides, "y", (0.0, (y0 + y1) / 2, 0.0)))


# --------------------------------------------------------------------------- large

LARGE = ["piano", "grand_piano", "keyboard", "drum_kit", "harp", "cello", "double_bass", "xylophone", "music_stand",
         "amp", "mic_stand"]


def _bench(mesh, z, wood, w=0.75, h=0.48):
    mesh.merge(box(w, 0.05, 0.36, "leather" if wood == "piano_black" else wood, center=(0.0, h - 0.025, z)))
    for x in (-w / 2 + 0.04, w / 2 - 0.04):
        for dz in (-0.14, 0.14):
            mesh.merge(box(0.04, h - 0.05, 0.04, wood, center=(x, (h - 0.05) / 2, z + dz)))


def _stand(mesh, x, z, h, legs=3, spread=0.28, mat="nickel"):
    """A tripod stand: legs splayed round (x, z), a pole up to h."""
    mesh.merge(cylinder(0.012, 0.01, h, mat, 6, "y", (x, h / 2, z)))
    for k in range(legs):
        a = TAU * k / legs + 0.3
        mesh.merge(tube([(x, 0.3, z), (x + math.cos(a) * spread, 0.01, z + math.sin(a) * spread)], 0.008, mat, 4))


def _cymbal(r, at=(0.0, 0.0, 0.0)):
    c = Mesh()
    c.merge(cylinder(r, r * 0.95, 0.004, "cymbal", 20, "y", at, cap_mats=("cymbal", "cymbal")))
    c.merge(sphere(r * 0.18, "cymbal", 3, 10, at, (1.0, 0.6, 1.0), hemisphere=True))
    return c


def _drum(r, d, mat, axis="y", at=(0.0, 0.0, 0.0)):
    m = cylinder(r, r, d, mat, 18, axis, at, cap_mats=("drum_head", "drum_head"))
    h = d / 2
    for s in (-1, 1):
        off = {"y": (0.0, s * h, 0.0), "z": (0.0, 0.0, s * h), "x": (s * h, 0.0, 0.0)}[axis]
        m.merge(hoop(r + 0.003, 0.005, "nickel", 0.0, 18, axis, tuple(a + b for a, b in zip(at, off))))
    return m


def large(variant="piano", seed=0):
    rng = _rng("large", variant, seed)
    m = _model(f"{variant}_{seed}", "prop")
    mesh = Mesh()
    moving = []
    player = None    # (pos, facing)
    if variant == "piano":   # an upright: a tall cabinet, the keys on a shelf, pedals, a bench in front
        wood = rng.pick(["piano_black", "walnut", "mahogany"])
        octs = 7
        w = octs * OCTAVE + 0.1
        mesh.merge(box(w + 0.08, 1.25, 0.32, wood, center=(0.0, 0.625, -0.14)))
        mesh.merge(box(w + 0.08, 0.04, 0.38, wood, center=(0.0, 1.27, -0.12)))
        mesh.merge(box(w - 0.1, 0.3, 0.02, wood, center=(0.0, 1.0, 0.03)))
        _keybed(mesh, octs, -octs * OCTAVE / 2, 0.72, 0.02, 0.15, wood)
        mesh.merge(box(w + 0.08, 0.05, 0.19, wood, center=(0.0, 0.67, 0.095)))
        for x in (-w / 2, w / 2):
            mesh.merge(box(0.05, 0.05, 0.25, wood, center=(x, 0.6, 0.12)))
            mesh.merge(box(0.05, 0.6, 0.05, wood, center=(x, 0.3, 0.22)))
        for dx in (-0.06, 0.0, 0.06):
            mesh.merge(box(0.025, 0.015, 0.07, "brass", center=(dx, 0.04, 0.06)))
        _bench(mesh, 0.55, wood)
        player = ((0.0, 0.48, 0.55), (0.0, 0.0, -1.0))
    elif variant == "grand_piano":   # a curved case on three legs, the lid propped open on its stick
        octs = 7
        kw = octs * OCTAVE
        w = kw + 0.12
        case = [(-w / 2, 0.0), (w / 2, 0.0), (w / 2, -0.55), (w / 2 - 0.12, -1.0), (0.05, -1.25), (-0.15, -1.6),
                (-0.3, -1.85), (-0.45, -1.92), (-w / 2, -1.88)]
        _slab_y(mesh, case, 0.62, 0.98, "piano_black")
        _keybed(mesh, octs, -kw / 2, 0.73, 0.02, 0.15)
        mesh.merge(box(w, 0.06, 0.2, "piano_black", center=(0.0, 0.68, 0.1)))
        for x, z in ((-w / 2 + 0.1, -0.1), (w / 2 - 0.1, -0.1), (-0.3, -1.7)):
            mesh.merge(cylinder(0.05, 0.035, 0.62, "piano_black", 8, "y", (x, 0.31, z)))
        mesh.merge(box(0.12, 0.3, 0.05, "piano_black", center=(0.0, 0.15, -0.05)))
        for dx in (-0.05, 0.0, 0.05):
            mesh.merge(box(0.025, 0.015, 0.07, "brass", center=(dx, 0.04, 0.0)))
        m.add("body", mesh)
        lid = Mesh()
        _slab_y(lid, [(x - w / 2, z) for x, z in case], 0.0, 0.02, "piano_black")
        m.add("lid", lid, offset=(w / 2, 0.98, 0.0), rot=(0.0, 0.0, 0.85), parent="body")
        mesh.merge(tube([(-w / 2 + 0.1, 0.98, -0.9), (-w / 2 + 0.05 - 0.3, 1.58, -0.9)], 0.008, "piano_black", 4))
        _bench(mesh, 0.55, "piano_black")
        player = ((0.0, 0.48, 0.55), (0.0, 0.0, -1.0))
    elif variant == "keyboard":  # a slim synth keyboard on an X stand
        octs = 5
        kw = octs * OCTAVE
        mesh.merge(box(kw + 0.12, 0.08, 0.3, "piano_black", center=(0.0, 0.87, -0.02)))
        _keybed(mesh, octs, -kw / 2, 0.915, -0.05, 0.14)
        for k in range(6):
            mesh.merge(cylinder(0.008, 0.008, 0.01, "nickel", 8, "y", (-kw / 2 + 0.05 + k * 0.05, 0.915, -0.12)))
        mesh.merge(box(0.18, 0.004, 0.05, "speaker_cloth", center=(0.25, 0.913, -0.12)))
        for s in (-1, 1):
            for x in (-0.35, 0.35):
                mesh.merge(tube([(x, 0.0, s * 0.22), (x, 0.82, -s * 0.12)], 0.014, "nickel", 6))
        mesh.merge(cylinder(0.01, 0.01, 0.72, "nickel", 6, "x", (0.0, 0.41, 0.0)))
        player = ((0.0, 0.0, 0.45), (0.0, 0.0, -1.0))
    elif variant == "drum_kit":   # a bass drum, a snare, two rack toms, a floor tom, a hi-hat, crash and ride
        shell = rng.pick(["drum_shell", "piano_black", "plastic_white", "plastic_blue"])
        mesh.merge(_drum(0.28, 0.4, shell, "z", (0.0, 0.29, -0.2)))
        for x in (-0.18, 0.18):
            mesh.merge(tube([(x, 0.15, -0.1), (x * 1.6, 0.0, 0.0)], 0.008, "nickel", 4))
        for x, y, r, d in ((-0.16, 0.7, 0.12, 0.17), (0.16, 0.72, 0.135, 0.18)):   # rack toms on the bass drum
            t = _drum(r, d, shell, "y")
            mesh.merge(t, compose(translate(x, y, -0.18), rot_x(0.35)))
        mesh.merge(tube([(0.0, 0.56, -0.2), (0.0, 0.68, -0.2)], 0.01, "nickel", 6))
        mesh.merge(_drum(0.19, 0.38, shell, "y", (0.45, 0.42, 0.12)))     # floor tom, on three legs
        for k in range(3):
            a = TAU * k / 3
            mesh.merge(tube([(0.45 + math.cos(a) * 0.2, 0.42, 0.12 + math.sin(a) * 0.2),
                             (0.45 + math.cos(a) * 0.26, 0.0, 0.12 + math.sin(a) * 0.26)], 0.007, "nickel", 4))
        _stand(mesh, -0.32, 0.18, 0.55)
        mesh.merge(_drum(0.17, 0.14, shell, "y", (-0.32, 0.62, 0.18)))   # the snare, its own stand
        _stand(mesh, -0.6, 0.05, 0.9)                                    # hi-hat
        _stand(mesh, -0.55, -0.35, 1.2)                                  # crash
        _stand(mesh, 0.62, -0.3, 1.1)                                    # ride
        m.add("body", mesh)
        for name, (x, y, z, r) in {"hihat": (-0.6, 0.9, 0.05, 0.18), "crash": (-0.55, 1.2, -0.35, 0.22),
                                   "ride": (0.62, 1.1, -0.3, 0.26)}.items():
            cym = _cymbal(r)
            if name == "hihat":
                cym.merge(_cymbal(r, (0.0, -0.02, 0.0)))
            m.add(name, cym, offset=(x, y + 0.004, z), parent="body")
            moving.append({"part": name, "kind": "sway", "axis": "x", "amount": 0.12 if name != "hihat" else 0.04})
        stool = Mesh()
        stool.merge(cylinder(0.17, 0.17, 0.08, "leather", 12, "y", (0.0, 0.52, 0.6)))
        _stand(stool, 0.0, 0.6, 0.48, 3, 0.25)
        mesh.merge(stool)
        player = ((0.0, 0.56, 0.6), (0.0, 0.0, -1.0))
    elif variant == "harp":   # a concert harp: the pillar, the curved neck and the sloping soundboard
        wood = rng.pick(["maple", "walnut", "gold"])
        mesh.merge(box(0.42, 0.1, 0.5, wood, center=(0.0, 0.05, 0.0)))
        pillar_top = (0.0, 1.72, 0.22)
        mesh.merge(tube([(0.0, 0.1, 0.22), (0.0, 1.0, 0.22), pillar_top], 0.035, wood, 8))
        mesh.merge(cylinder(0.05, 0.035, 0.12, "gold", 8, "y", (0.0, 1.66, 0.22)))
        neck = [pillar_top, (0.0, 1.62, 0.05), (0.0, 1.55, -0.1), (0.0, 1.62, -0.25), (0.0, 1.5, -0.42)]
        mesh.merge(tube(neck, 0.03, wood, 6))
        base, top = (0.0, 0.12, 0.12), (0.0, 1.48, -0.42)
        board = Mesh()
        blen = math.dist(base, top)
        board.merge(box(0.22, blen, 0.12, wood, center=(0.0, blen / 2, -0.06), top=(0.35, 0.5)))
        ang = math.atan2(top[2] - base[2], top[1] - base[1])
        mesh.merge(board, compose(translate(*base), rot_x(ang)))
        m.add("body", mesh)
        strings = Mesh()
        for k in range(22):
            t = (k + 0.5) / 22
            bx = (base[1] + (top[1] - base[1]) * t, base[2] + (top[2] - base[2]) * t)
            nz = 0.2 - 0.6 * t
            ny = 1.6 - 0.06 * math.sin(math.pi * t) - 0.05 * t
            mat = "felt_red" if k % 7 == 0 else ("felt_blue" if k % 7 == 4 else "nickel")
            strings.merge(tube([(0.0, bx[0], bx[1]), (0.0, ny, nz)], 0.0012, mat, 3))
        m.add("strings", strings, parent="body")
        moving.append({"part": "strings", "kind": "shiver", "axis": "x", "amount": 0.004})
        mesh_stool = Mesh()
        _bench(mesh_stool, 0.0, "walnut", 0.4, 0.5)
        m.add("stool", mesh_stool, offset=(0.0, 0.0, -0.75), parent="body")
        player = ((0.0, 0.5, -0.75), (0.0, 0.0, 1.0))
    elif variant in ("cello", "double_bass"):   # standing on its spike, leaning back a little
        s = 1.0 if variant == "cello" else 1.45
        v = Mesh()
        length = 0.76 * s
        out = _outline(_bouts(0.22 * s, 0.17 * s, length, 0.12 * s), -length / 2, length / 2, 16)
        wood = rng.pick(["maple", "mahogany", "sunburst"])
        _slab(v, out, -0.06 * s, 0.06 * s, wood, "maple", wood)
        nl = 0.3 * s
        v.merge(box(nl, 0.03, 0.045 * s, "maple", center=(length / 2 + nl / 2, 0.0, 0.0)).transformed(
            compose(translate(0.0, 0.0, 0.05 * s), rot_x(math.pi / 2))))
        v.merge(box(nl + 0.12 * s, 0.008, 0.04 * s, "ebony", center=(length / 2 + nl / 2 - 0.06 * s, 0.0, 0.0))
                .transformed(compose(translate(0.0, 0.0, 0.07 * s), rot_x(math.pi / 2))))
        v.merge(box(0.18 * s, 0.035, 0.04 * s, "maple", center=(length / 2 + nl + 0.09 * s, 0.0, 0.05 * s)))
        v.merge(hoop(0.025 * s, 0.01 * s, "maple", 0.0, 8, "y", (length / 2 + nl + 0.19 * s, 0.0, 0.05 * s)))
        _pegs(v, length / 2 + nl + 0.02 * s, length / 2 + nl + 0.16 * s, 0.03 * s, 0.05 * s, 2, 1.0, "ebony")
        _pegs(v, length / 2 + nl + 0.02 * s, length / 2 + nl + 0.16 * s, -0.03 * s, 0.05 * s, 2, -1.0, "ebony")
        v.merge(box(0.015, 0.09 * s, 0.05 * s, "maple", center=(-0.12 * s, 0.0, 0.085 * s)))
        v.merge(box(0.12 * s, 0.07 * s, 0.015, "ebony", center=(-0.26 * s, 0.0, 0.07 * s)))
        _strings(v, -0.2 * s, length / 2 + nl, 4, 0.06 * s, 0.03 * s, 0.09 * s, r=0.0012 * s)
        v.merge(cylinder(0.008, 0.003, 0.12 * s, "nickel", 6, "x", (-length / 2 - 0.06 * s, 0.0, 0.0)))
        foot = length / 2 + 0.12 * s
        mesh.merge(v, compose(translate(0.0, 0.0, 0.0), rot_x(-0.25), rot_z(math.pi / 2), translate(foot, 0.0, 0.0)))
        player = ((0.0, 0.48, -0.55), (0.0, 0.0, 1.0)) if variant == "cello" else ((0.25, 0.0, -0.45),
                                                                                    (0.0, 0.0, 1.0))
        if variant == "cello":
            _bench(mesh, -0.55, "walnut", 0.42, 0.48)
    elif variant == "xylophone":   # rosewood bars on a frame over a row of resonator tubes
        n = 22
        x0 = -0.62
        for k in range(n):
            x = x0 + k * 0.057
            ln = 0.38 - 0.2 * k / (n - 1)
            mesh.merge(box(0.045, 0.025, ln, "rosewood", center=(x, 0.86, 0.0)))
            mesh.merge(cylinder(0.02, 0.02, 0.3 - 0.2 * k / n, "nickel", 8, "y", (x, 0.84 - (0.15 - 0.1 * k / n), 0.0)))
        for z in (-0.21, 0.21):
            mesh.merge(tube([(x0 - 0.04, 0.84, z), (-x0 + 0.04, 0.84, z * 0.6)], 0.012, "walnut", 4))
        for x in (x0, -x0):
            for z in (-0.18, 0.18):
                mesh.merge(cylinder(0.018, 0.018, 0.84, "walnut", 6, "y", (x, 0.42, z)))
                mesh.merge(sphere(0.022, "plastic_black", 2, 6, (x, 0.022, z)))
        player = ((0.0, 0.0, 0.45), (0.0, 0.0, -1.0))
    elif variant == "music_stand":   # a tripod and a tilted desk holding a ruled sheet
        _stand(mesh, 0.0, 0.0, 1.1, 3, 0.3, "piano_black")
        desk = Mesh()
        desk.merge(box(0.5, 0.33, 0.01, "piano_black", center=(0.0, 0.0, 0.0)))
        desk.merge(box(0.5, 0.012, 0.05, "piano_black", center=(0.0, -0.17, 0.025)))
        desk.poly([(-0.2, -0.15, 0.006), (0.2, -0.15, 0.006), (0.2, 0.14, 0.006), (-0.2, 0.14, 0.006)], "paper",
                  outward=(0.0, 0.0, -1.0), uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        mesh.merge(desk, compose(translate(0.0, 1.2, 0.02), rot_x(-0.35)))
    elif variant == "amp":   # a combo amplifier: a cloth-fronted cabinet, a panel of knobs on top
        mesh.merge(box(0.6, 0.5, 0.28, "piano_black", center=(0.0, 0.25, 0.0)))
        mesh.merge(box(0.54, 0.38, 0.004, "speaker_cloth", center=(0.0, 0.22, 0.141)))
        mesh.merge(box(0.56, 0.006, 0.08, "nickel", center=(0.0, 0.502, 0.08)))
        for k in range(6):
            mesh.merge(cylinder(0.01, 0.01, 0.014, "piano_black", 8, "y", (-0.2 + k * 0.07, 0.51, 0.09)))
        mesh.merge(box(0.18, 0.03, 0.04, "leather", center=(0.0, 0.52, -0.04)))
        for x in (-0.26, 0.26):
            for z in (-0.11, 0.11):
                mesh.merge(box(0.04, 0.015, 0.04, "plastic_black", center=(x, 0.0075, z)))
    else:  # mic_stand: a round base, a pole and a boom holding the microphone at mouth height
        mesh.merge(cylinder(0.14, 0.15, 0.025, "piano_black", 16, "y", (0.0, 0.0125, 0.0)))
        mesh.merge(cylinder(0.011, 0.011, 1.5, "nickel", 8, "y", (0.0, 0.775, 0.0)))
        mesh.merge(tube([(0.0, 1.5, 0.0), (0.0, 1.56, 0.08)], 0.008, "nickel", 6))
        mesh.merge(cylinder(0.015, 0.02, 0.13, "piano_black", 10, "z", (0.0, 1.57, 0.14)))
        mesh.merge(sphere(0.028, "speaker_cloth", 4, 10, (0.0, 1.57, 0.225)))
        mesh.merge(hoop(0.028, 0.003, "nickel", 0.0, 10, "z", (0.0, 1.57, 0.205)))
    if "body" not in m.parts:
        m.add("body", mesh)
    if player:
        pos, facing = player
        asm.add_socket(m, "player", pos, (0.0, 1.0, 0.0), facing, "body", 0.4, kind="seat")
    m.meta["moving"] = moving
    _meta(m, variant)
    (x0, _, z0), (x1, y1, z1) = m.world_mesh().bounds()
    m.meta.update(height=round(y1, 3), footprint=[round(x1 - x0, 3), round(z1 - z0, 3)])
    return m


def _slab_y(mesh, outline_xz, y0, y1, mat):
    """An outline on the ground (x, z) made solid from y0 to y1."""
    flat = _slab(Mesh(), [(x, -z) for x, z in outline_xz], y0, y1, mat, mat, mat)
    mesh.merge(flat, rot_x(-math.pi / 2))
    return mesh


# --------------------------------------------------------------------------- clips

def _moving_clips(build, variant, seed):
    m = build(variant, seed)
    out = H.idle(lambda: m)
    moving = m.meta.get("moving") or []
    if not moving:
        return out
    n = 12
    frames = []
    for i in range(n):
        f = _copy(m)
        a = TAU * i / n
        for mv in moving:
            part = f.parts[mv["part"]]
            x, y, z = m.parts[mv["part"]].offset
            if mv["kind"] == "sway":     # struck: a quick tilt that rings down
                k = i / n
                part.rot = (mv["amount"] * math.exp(-4 * k) * math.cos(3 * TAU * k), 0.0, 0.0)
            elif mv["kind"] == "shiver":
                part.offset = (x + mv["amount"] * math.sin(5 * a), y, z)
            else:
                part.offset = (x + mv["amount"] * (0.5 - 0.5 * math.cos(a)), y, z)
        frames.append(f)
    out["play"] = {"models": frames, "fps": 12, "loop": True, "rigid": True}
    return out


register("instruments", "held", held, HELD, ("music", "instrument", "item", "held"), LAYOUT,
         clips=lambda variant, seed=0: _moving_clips(held, variant, seed),
         doc="strapped guitars, a lute, an accordion and a drum; a violin and bow, woodwind, brass and percussion")
register("instruments", "large", large, LARGE, ("music", "instrument", "prop", "interior"), LAYOUT,
         clips=lambda variant, seed=0: _moving_clips(large, variant, seed),
         doc="pianos, a keyboard, a drum kit, a harp, cello and double bass, a xylophone, stands and an amp")
