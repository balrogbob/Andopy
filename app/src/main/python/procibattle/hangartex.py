"""Atlas tiles of the hangar layout (the armour, mech and titan kits) that no
other atlas has. Armour paint in a dozen schemes (each a plate with bevelled
seams, rivets on some seams, bare metal chipped along the edges and a faint
grime in the corners), the machine under it (a dark frame with lightening
holes, polished hydraulic rams, ribbed rubber bellows, cooling fins, vent
slats and machined joint caps), what it sees with (tinted cockpit glass, lit
visors and sensor lenses), what it burns (thruster, reactor, blade and beam
glow), its markings (a stencilled unit number, warning chevrons, an invented
squad emblem, a medic band, a tally of marks) and, for the giants, hull
plating with port lights, rows of lit windows, a hangar door and gold
filigree. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image, u right and v down. Round parts (rams, barrels) have
u running round them.
"""

import numpy as np

from . import atlas
from .kittex import _base, _bolt, _seam, _split
from .noise import fbm, mix, rgb, shade, speckle
from .urbantex import _cov, _text, _xy

C = atlas.HANGAR_COLOURS


# --------------------------------------------------------------------------- armour paint

def _armour(n, rng, colour, depth=2, chips=0.05, grime=0.18, rivets=True):
    """Painted armour: plates split by bevelled seams, rivets along some of
    them, paint chipped to bare metal near the seams and grime in the low corners."""
    out = _base(n, rng, colour, 0.05, 3, 3.0)
    x, y = _xy(n)
    out = shade(out, 1.05 - 0.1 * y)  # a little lighter where it faces the sky
    rects = _split(rng, (0.0, 0.0, 1.0, 1.0), depth, 0.25)
    # distance to the nearest seam, for chips and grime
    edge = np.full((n, n), 1.0)
    for x0, y0, x1, y1 in rects:
        inside = (x >= x0) & (x < x1) & (y >= y0) & (y < y1)
        d = np.minimum(np.minimum(x - x0, x1 - x), np.minimum(y - y0, y1 - y))
        edge = np.where(inside, d, edge)
        if rivets and (x1 - x0) > 0.45 and rng.random() < 0.5:
            for k in range(6):
                _bolt(out, x0 + (x1 - x0) * (k + 0.5) / 6, y0 + 0.035, 0.011)
    wear = fbm(n, rng, 10, 3)
    chip = (wear > 1 - chips * 6) & (edge < 0.05)
    out[chip] = mix(out[chip], rgb((168, 170, 174))[0, 0], 0.8)
    dirt = np.clip(0.06 - edge, 0, 0.06) / 0.06 * fbm(n, rng, 6, 3) * grime * 2
    out = shade(out, 1.0 - dirt)
    _seam(out, rects, 0.5, 1.16)
    return np.clip(out, 0, 255)


def mech_white(n, rng):
    return _armour(n, rng, C["mech_white"])


def mech_grey(n, rng):
    return _armour(n, rng, C["mech_grey"])


def mech_olive(n, rng):
    return _armour(n, rng, C["mech_olive"], chips=0.07)


def mech_sand(n, rng):
    return _armour(n, rng, C["mech_sand"], chips=0.07)


def mech_navy(n, rng):
    return _armour(n, rng, C["mech_navy"])


def mech_red(n, rng):
    return _armour(n, rng, C["mech_red"])


def mech_orange(n, rng):
    return _armour(n, rng, C["mech_orange"])


def mech_black(n, rng):
    return _armour(n, rng, C["mech_black"], chips=0.03, grime=0.08)


def mech_teal(n, rng):
    return _armour(n, rng, C["mech_teal"])


def mech_yellow(n, rng):
    """Work-machine yellow: heavily chipped, rust running down from the seams."""
    out = _armour(n, rng, C["mech_yellow"], chips=0.1, grime=0.3)
    x, y = _xy(n)
    streak = (fbm(n, rng, 16, 2, stretch=(1, 8)) > 0.62) & (fbm(n, rng, 4, 3) > 0.5)
    out[streak] = mix(out[streak], rgb((120, 70, 40))[0, 0], 0.45)
    return np.clip(out, 0, 255)


def mech_camo(n, rng):
    """Digital camouflage: blocks of three greys and greens on armour plate."""
    out = _armour(n, rng, C["mech_camo"], rivets=False)
    k = 12
    x, y = _xy(n)
    cells = (np.floor(y * k).astype(int) * k + np.floor(x * k).astype(int))
    f = fbm(k, rng, 3, 3)
    v = f.reshape(-1)[cells]
    for t, col in ((0.55, (70, 82, 64)), (0.66, (46, 50, 44))):
        m = v > t
        out[m] = mix(out[m], rgb(col)[0, 0], 0.85)
    return np.clip(out, 0, 255)


def mech_snow(n, rng):
    out = _armour(n, rng, C["mech_snow"], rivets=False)
    blot = fbm(n, rng, 4, 4) > 0.6
    out[blot] = mix(out[blot], rgb((150, 156, 164))[0, 0], 0.7)
    return np.clip(out, 0, 255)


def mech_gold(n, rng):
    """Gilded plate with engraved scrollwork (a ceremonial titan's)."""
    out = _armour(n, rng, C["mech_gold"], depth=1, chips=0.02, grime=0.1, rivets=False)
    x, y = _xy(n)
    for k in range(3):  # engraved bands of running scrolls
        cy = 0.2 + 0.3 * k
        wave = cy + 0.06 * np.sin((x * 6 + k * 0.3) * np.pi * 2)
        line = (np.abs(y - wave) < 0.008) | (np.abs(y - cy - 0.1) < 0.005) | (np.abs(y - cy + 0.1) < 0.005)
        out[line] *= 0.62
        curl = np.hypot((x * 6 % 1) - 0.5, (y - cy) * 6 - 0.0) < 0.22
        ring = curl & (np.hypot((x * 6 % 1) - 0.5, (y - cy) * 6) > 0.16)
        out[ring] *= 0.7
    shine = np.clip(1 - np.abs(x + y - 0.9) * 3, 0, 1) * 0.15
    return np.clip(shade(out, 1 + shine), 0, 255)


# --------------------------------------------------------------------------- the machine underneath

def frame_dark(n, rng):
    """The endoskeleton: dark metal with a row of rounded lightening holes."""
    out = _base(n, rng, C["frame_dark"], 0.06, 4, 4)
    x, y = _xy(n)
    for k in range(3):
        cx = (k + 0.5) / 3
        d = np.hypot((x - cx) * 1.6, (y - 0.5)) - 0.2
        hole = d < 0
        rim = (d >= 0) & (d < 0.04)
        out[hole] = rgb((18, 18, 20))[0, 0]
        out[rim] *= 1.25
    out[(y < 0.06) | (y > 0.94)] *= 1.15
    return np.clip(out, 0, 255)


def hydraulic(n, rng):
    """A polished ram: bright down its middle (u runs round it), rings near the ends."""
    x, y = _xy(n)
    out = _base(n, rng, C["hydraulic"], 0.03, 6, 2)
    out = shade(out, 0.55 + 0.75 * np.clip(np.cos((x - 0.35) * np.pi * 2) * 0.5 + 0.5, 0, 1))
    for r in (0.08, 0.12, 0.88, 0.92):
        out[np.abs(y - r) < 0.012] *= 0.55
    return np.clip(out, 0, 255)


def bellows(n, rng):
    """A ribbed rubber boot over a joint: ridges across, light on each crest."""
    x, y = _xy(n)
    out = _base(n, rng, C["bellows"], 0.06, 4, 4)
    ridge = np.cos(y * 10 * np.pi * 2)
    return np.clip(shade(out, 0.75 + 0.35 * ridge), 0, 255)


def heat_sink(n, rng):
    """Rows of cooling fins, each lit along its top edge."""
    x, y = _xy(n)
    out = _base(n, rng, C["heat_sink"], 0.04, 4, 3)
    f = (y * 12) % 1
    out = shade(out, np.where(f < 0.2, 1.3, np.where(f > 0.7, 0.45, 0.9)))
    heat = np.clip(0.35 - np.abs(x - 0.5), 0, 1) * fbm(n, rng, 3, 3)
    out = mix(out, rgb((150, 90, 70)), heat * 0.5)
    return np.clip(out, 0, 255)


def vent_slats(n, rng):
    """Angled slats over a dark intake, in a framed panel."""
    x, y = _xy(n)
    out = _base(n, rng, C["vent_slats"], 0.04, 4, 3)
    inner = (np.abs(x - 0.5) < 0.42) & (np.abs(y - 0.5) < 0.42)
    f = (y * 8) % 1
    out[inner] *= np.where(f[inner] < 0.35, 1.25, 0.3)[:, None]
    _seam(out, [(0.06, 0.06, 0.94, 0.94)], 0.5, 1.2)
    return np.clip(out, 0, 255)


def joint_cap(n, rng):
    """A machined disc: turned rings, six bolts and a centre boss."""
    x, y = _xy(n)
    out = _base(n, rng, C["joint_cap"], 0.03, 4, 2)
    r = np.hypot(x - 0.5, y - 0.5)
    out = shade(out, 0.92 + 0.1 * np.sin(r * 90))
    out[np.abs(r - 0.42) < 0.02] *= 0.55
    out[r < 0.12] *= 1.2
    for k in range(6):
        a = k * np.pi / 3
        _bolt(out, 0.5 + 0.3 * np.cos(a), 0.5 + 0.3 * np.sin(a), 0.035)
    return np.clip(out, 0, 255)


def barrel_steel(n, rng):
    """Blued gun steel: dark, a cool sheen down the middle, cooling rings."""
    x, y = _xy(n)
    out = _base(n, rng, C["barrel_steel"], 0.04, 4, 3)
    out = shade(out, 0.7 + 0.5 * np.clip(np.cos((x - 0.3) * np.pi * 2), 0, 1))
    out[(y * 6) % 1 < 0.06] *= 0.6
    return np.clip(out, 0, 255)


def missile_pod(n, rng):
    """The face of a launcher: a 3 x 3 grid of tubes, each with a coloured warhead."""
    x, y = _xy(n)
    out = _base(n, rng, C["missile_pod"], 0.04, 4, 3)
    for i in range(3):
        for j in range(3):
            cx, cy = (i + 0.5) / 3, (j + 0.5) / 3
            r = np.hypot(x - cx, y - cy)
            out[r < 0.13] = rgb((24, 24, 26))[0, 0]
            tip = r < 0.085
            out[tip] = rgb((200, 60, 40))[0, 0] * (1.2 - r[tip][:, None] * 4)
    return np.clip(out, 0, 255)


# --------------------------------------------------------------------------- glass and sensors

def cockpit_glass(n, rng):
    """Tinted canopy glass: dark blue-grey, a soft sky reflection band across it."""
    x, y = _xy(n)
    out = _base(n, rng, C["cockpit_glass"], 0.03, 3, 1)
    band = np.exp(-((y - 0.3 + 0.2 * x) ** 2) / 0.006)
    out = mix(out, rgb((190, 210, 225)), band * 0.6)
    return np.clip(out, 0, 255)


def _lit(n, rng, colour, core=1.0):
    x, y = _xy(n)
    out = _base(n, rng, colour, 0.04, 3, 2)
    out = mix(out, rgb((255, 255, 255)), np.clip(1 - np.abs(y - 0.5) * 3, 0, 1) * 0.45 * core)
    return out


def visor_glow(n, rng):
    """A lit visor: cyan, brighter along its middle, fine scanlines."""
    x, y = _xy(n)
    out = _lit(n, rng, C["visor_glow"])
    out[(y * 24) % 1 < 0.2] *= 0.82
    return np.clip(out, 0, 255)


def visor_amber(n, rng):
    x, y = _xy(n)
    out = _lit(n, rng, C["visor_amber"])
    out[(y * 24) % 1 < 0.2] *= 0.82
    return np.clip(out, 0, 255)


def sensor_eye(n, rng):
    """A lens: rings of red round a white-hot pupil."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    out = _base(n, rng, C["sensor_eye"], 0.03, 3, 1)
    out = shade(out, 0.5 + 0.6 * np.cos(r * 30) ** 2)
    out = mix(out, rgb((255, 240, 230)), np.clip(0.16 - r, 0, 1) / 0.16)
    out[r > 0.46] *= 0.4
    return np.clip(out, 0, 255)


# --------------------------------------------------------------------------- glows

def thruster_glow(n, rng):
    return np.clip(_lit(n, rng, C["thruster_glow"], 1.4), 0, 255)


def reactor_core(n, rng):
    """A reactor seen through its port: bright rings pulsing out from the centre."""
    x, y = _xy(n)
    r = np.hypot(x - 0.5, y - 0.5)
    out = _base(n, rng, C["reactor_core"], 0.03, 3, 1)
    out = mix(out, rgb((255, 255, 255)), np.clip(0.3 - r, 0, 1) / 0.3 * 0.8)
    out = shade(out, 0.85 + 0.2 * np.cos(r * 50))
    return np.clip(out, 0, 255)


def energy_blade(n, rng):
    return np.clip(_lit(n, rng, C["energy_blade"], 1.6), 0, 255)


def beam_glow(n, rng):
    return np.clip(_lit(n, rng, C["beam_glow"], 1.3), 0, 255)


# --------------------------------------------------------------------------- markings

def unit_marks(n, rng):
    """A stencilled unit number over two chevrons on armour plate."""
    out = _armour(n, rng, C["unit_marks"], depth=1, rivets=False)
    num = f"{rng.integers(1, 99):02d}"
    _text(out, num, (236, 234, 226), 0.5, 0.36, 0.62, 0.38)
    x, y = _xy(n)
    for k in range(2):
        cy = 0.7 + 0.12 * k
        chev = (np.abs(y - (cy - 0.4 * np.abs(x - 0.5))) < 0.03) & (np.abs(x - 0.5) < 0.3)
        out[chev] = rgb((236, 234, 226))[0, 0]
    return out


def warning_stencil(n, rng):
    """Yellow and black chevrons above a stencilled warning arrow."""
    x, y = _xy(n)
    out = _base(n, rng, C["warning_stencil"], 0.04, 4, 3)
    band = y < 0.34
    stripe = band & (((x + y) * 5) % 1 < 0.5)
    out[band] = rgb((30, 30, 32))[0, 0]
    out[stripe] = rgb((230, 186, 30))[0, 0]
    # a heavy arrow pointing at the joint, and a triangle with a bar in it
    arrow = ((np.abs(x - 0.3) < 0.06) & (y > 0.48) & (y < 0.8)) | \
            ((y > 0.78) & (y < 0.94) & (np.abs(x - 0.3) < (0.94 - y) * 1.0))
    out[arrow] = rgb((236, 234, 226))[0, 0]
    tri = (y > 0.46) & (y < 0.9) & (np.abs(x - 0.72) < (y - 0.46) * 0.6)
    out[tri] = rgb((230, 186, 30))[0, 0]
    out[tri & (np.abs(x - 0.72) < 0.025) & (y > 0.58) & (y < 0.8)] = rgb((30, 30, 32))[0, 0]
    return np.clip(out, 0, 255)


def squad_emblem(n, rng):
    """An invented emblem: a winged arrowhead in a ring, on dark plate."""
    x, y = _xy(n)
    out = _armour(n, rng, C["squad_emblem"], depth=1, rivets=False)
    r = np.hypot(x - 0.5, y - 0.5)
    gold = rgb((222, 186, 90))[0, 0]
    out[np.abs(r - 0.36) < 0.03] = gold
    head = (y > 0.26) & (y < 0.7) & (np.abs(x - 0.5) < (y - 0.26) * 0.55)
    out[head] = gold
    wing = (np.abs(y - 0.55 + np.abs(x - 0.5) * 0.35) < 0.035) & (np.abs(x - 0.5) < 0.3)
    out[wing] = gold
    return np.clip(out, 0, 255)


def medic_mark(n, rng):
    """A teal band with a white plus in a ring (a field medic's suit)."""
    x, y = _xy(n)
    out = _armour(n, rng, C["medic_mark"], depth=1, rivets=False)
    r = np.hypot(x - 0.5, y - 0.5)
    out[r < 0.32] = rgb((236, 238, 236))[0, 0]
    plus = ((np.abs(x - 0.5) < 0.07) | (np.abs(y - 0.5) < 0.07)) & (r < 0.24)
    out[plus] = rgb((30, 150, 140))[0, 0]
    return np.clip(out, 0, 255)


def kill_tally(n, rng):
    """Rows of small stencilled marks, bundled in fives."""
    x, y = _xy(n)
    out = _armour(n, rng, C["kill_tally"], depth=1, rivets=False)
    white = rgb((230, 228, 220))[0, 0]
    for row in range(3):
        cy = 0.22 + row * 0.28
        count = int(rng.integers(5, 16))
        for k in range(count):
            cx = 0.1 + (k % 5) * 0.035 + (k // 5) * 0.27
            if k % 5 == 4:
                m = (np.abs((y - cy) - (x - cx + 0.07) * 0.9) < 0.012) & (np.abs(x - cx + 0.07) < 0.09)
            else:
                m = (np.abs(x - cx) < 0.008) & (np.abs(y - cy) < 0.08)
            out[m] = white
    return np.clip(out, 0, 255)


def shield_face(n, rng):
    """A tower shield's face: dark plate, a raised rim and a broad chevron."""
    x, y = _xy(n)
    out = _armour(n, rng, C["shield_face"], depth=1, rivets=False)
    out[(np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.07)] *= 1.3
    chev = (np.abs(y - (0.35 + 0.6 * np.abs(x - 0.5))) < 0.08) & (np.abs(x - 0.5) < 0.38)
    out[chev] = rgb((210, 200, 180))[0, 0]
    return np.clip(out, 0, 255)


# --------------------------------------------------------------------------- the giants

def titan_hull(n, rng):
    """A giant's hull: a grid of plates, each split again, with port lights in rows."""
    x, y = _xy(n)
    out = _base(n, rng, C["titan_hull"], 0.06, 3, 3)
    rects = [(i / 4, j / 4, (i + 1) / 4, (j + 1) / 4) for i in range(4) for j in range(4)]
    for r in list(rects):
        if rng.random() < 0.5:
            rects += _split(rng, r, 1, 0.06)
    _seam(out, rects, 0.55, 1.14)
    out = shade(out, 0.9 + 0.15 * fbm(n, rng, 2, 3))
    for j in range(4):
        for i in range(8):
            if rng.random() < 0.35:
                cx, cy = (i + 0.5) / 8, j / 4 + 0.08
                m = (np.abs(x - cx) < 0.012) & (np.abs(y - cy) < 0.008)
                out[m] = rgb((255, 220, 150))[0, 0]
    return np.clip(out, 0, 255)


def titan_windows(n, rng):
    """Rows of lit windows in a dark band (crew decks inside a giant): most lit, some dark."""
    x, y = _xy(n)
    out = _base(n, rng, C["titan_windows"], 0.04, 3, 2)
    out = shade(out, 0.25)
    for j in range(4):
        for i in range(6):
            cx, cy = (i + 0.5) / 6, (j + 0.5) / 4
            win = (np.abs(x - cx) < 0.055) & (np.abs(y - cy) < 0.07)
            lit = rng.random() < 0.75
            col = rgb((255, 214, 140) if rng.random() < 0.7 else (190, 230, 255))[0, 0]
            out[win] = col * (1.0 if lit else 0.15)
            out[win & (np.abs(y - cy) < 0.006)] *= 0.6  # a mullion
    return np.clip(out, 0, 255)


def titan_hangar(n, rng):
    """A hangar door: horizontal leaves, hazard edges, a lit slit along the bottom."""
    x, y = _xy(n)
    out = _base(n, rng, C["titan_hangar"], 0.05, 4, 3)
    out[(y * 6) % 1 < 0.05] *= 0.5
    edge = (x < 0.07) | (x > 0.93)
    stripe = edge & (((x + y) * 8) % 1 < 0.5)
    out[edge] = rgb((30, 30, 32))[0, 0]
    out[stripe] = rgb((230, 186, 30))[0, 0]
    out[y > 0.95] = rgb((255, 220, 150))[0, 0]
    return np.clip(out, 0, 255)


def flight_suit(n, rng):
    """A pilot's suit: grey-green cloth, quilted seams."""
    x, y = _xy(n)
    out = _base(n, rng, C["flight_suit"], 0.06, 4, 5)
    q = (((x + y) * 6) % 1 < 0.05) | (((x - y) * 6) % 1 < 0.05)
    out[q] *= 0.8
    return np.clip(out + speckle(n, rng, 3)[:, :, None], 0, 255)


PAINTERS = {k: v for k, v in globals().items() if k in C}
_ = _cov
