"""Atlas tiles of the railway layout that no other atlas has: track ballast,
timber and concrete sleepers, rail steel and rusty rail sides, yard
cinders, riveted bridge girders and the black of a tunnel; locomotive
liveries (green, red, maroon, black, blue), the smokebox, boiler lagging
bands, diesel and electric liveries and a puff of steam; carriage liveries
(green, maroon, cream and varnished teak panelling), carriage glass and seat
moquette, wagon browns, reds and greys and tank finishes; platform paving and
its painted edge, a station name board, a timetable, a sawtooth canopy
valance, a semaphore signal arm, a crossing boom and a crossbuck. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). The kit lays its models' UVs on face
by face, so these are patterns that repeat, not pictures.
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .urbantex import _fill, _xy

C = atlas.RAILWAY_COLOURS


def _tone(n, rng, colour, low=0.88, high=1.08, period=4, grain=5):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _gloss(colour, sheen=0.12, grime=0.08):
    """Painted steel: a soft highlight across the tile and a little road grime low down."""
    def paint(n, rng):
        x, y = _xy(n)
        light = 1.0 + sheen * np.cos((y - 0.3) * np.pi * 1.4) - grime * np.clip(y - 0.7, 0, 1) * 3
        out = shade(_fill(n, colour), light * (0.96 + 0.06 * fbm(n, rng, 3, 3)))
        return out + speckle(n, rng, 3)[:, :, None]
    return paint


# --------------------------------------------------------------------------- the permanent way

def ballast(n, rng):
    """Broken stone: grey chips in many shades, dark gaps between."""
    f1, f2, ids = worley(n, 10, rng)
    tone = 0.75 + 0.45 * (ids % 7) / 6.0
    out = shade(_fill(n, C["ballast"]), tone * (0.85 + 0.25 * np.clip(f2 - f1, 0, 1)))
    out[(f2 - f1) < 0.06] *= 0.45
    return out + speckle(n, rng, 10)[:, :, None]


def sleeper(n, rng):
    """Creosoted timber: dark grain running along the sleeper, split ends."""
    grain = fbm(n, rng, 4, 4, stretch=(1, 8))
    out = shade(_fill(n, C["sleeper"]), 0.75 + 0.45 * grain)
    cracks = value_noise_aniso(n, 24, 2, rng) > 0.9
    out[cracks] *= 0.55
    return out + speckle(n, rng, 6)[:, :, None]


def concrete_sleeper(n, rng):
    """Cast concrete with fine pits and a rust stain where the clip sits."""
    out = _tone(n, rng, C["concrete_sleeper"], 0.9, 1.05, 6, 8)
    x, y = _xy(n)
    stain = np.exp(-(((x - 0.5) / 0.15) ** 2 + ((y - 0.5) / 0.3) ** 2))
    return mix(out, rgb((140, 100, 70))[0, 0], 0.35 * stain)


def rail_steel(n, rng):
    """The polished running surface: bright streaks along the rail."""
    streak = fbm(n, rng, 2, 3, stretch=(1, 16))
    return shade(_fill(n, C["rail_steel"]), 0.85 + 0.3 * streak) + speckle(n, rng, 3)[:, :, None]


def rail_rust(n, rng):
    """The rail's web and foot: rust brown, darker where the oil runs."""
    t = fbm(n, rng, 5, 4)
    out = shade(_fill(n, C["rail_rust"]), 0.75 + 0.4 * t)
    _, y = _xy(n)
    out = shade(out, 1.0 - 0.25 * np.clip(y - 0.6, 0, 1) * 2.5)
    return out + speckle(n, rng, 8)[:, :, None]


def cinders(n, rng):
    """Engine-yard ash and clinker: black and grey grit with rusty flecks."""
    t = fbm(n, rng, 8, 4)
    out = shade(_fill(n, C["cinders"]), 0.7 + 0.55 * t)
    fleck = rng.random((n, n))
    out[fleck > 0.97] = rgb((130, 80, 50))[0, 0]
    out[fleck < 0.03] = rgb((140, 140, 136))[0, 0]
    return out + speckle(n, rng, 12)[:, :, None]


def girder(n, rng):
    """Painted bridge steel: a rivet line along each edge and weathering streaks."""
    x, y = _xy(n)
    streak = fbm(n, rng, 3, 3, stretch=(8, 1))
    out = shade(_fill(n, C["girder"]), 0.85 + 0.2 * streak)
    k = 8
    rivet = ((x * k % 1.0 - 0.5) ** 2 + (np.minimum(y, 1 - y) * k - 0.5) ** 2) < 0.06
    out[rivet] *= 1.25
    out[(np.minimum(y, 1 - y) < 0.03)] *= 0.7
    return out + speckle(n, rng, 4)[:, :, None]


def tunnel_dark(n, rng):
    """The soot-black inside of a tunnel."""
    return _tone(n, rng, C["tunnel_dark"], 0.7, 1.3, 3, 3)


# --------------------------------------------------------------------------- locomotives

def smokebox(n, rng):
    """Graphite black with a dull sheen and heat bloom."""
    t = fbm(n, rng, 3, 3)
    out = shade(_fill(n, C["smokebox"]), 0.8 + 0.4 * t)
    return mix(out, rgb((90, 70, 60))[0, 0], 0.15 * np.clip(t - 0.6, 0, 1) * 2.5)


def boiler_lagging(n, rng):
    """A boiler's painted cladding with brass-lined bands round it."""
    _, y = _xy(n)
    out = _gloss(C["boiler_lagging"])(n, rng)
    band = np.abs((y * 2) % 1.0 - 0.5) < 0.05
    out[band] = rgb((200, 160, 70))[0, 0]
    edge = np.abs(np.abs((y * 2) % 1.0 - 0.5) - 0.07) < 0.012
    out[edge] = rgb((20, 20, 20))[0, 0]
    return out


def steam(n, rng):
    """White steam, billowing grey at the edges."""
    t = fbm(n, rng, 3, 4)
    return mix(_fill(n, C["steam"]), rgb((170, 172, 176))[0, 0], np.clip(0.6 - t, 0, 1))


# --------------------------------------------------------------------------- carriages and wagons

def coach_teak(n, rng):
    """Varnished teak panelling: vertical boards with beaded joints and a waist rail."""
    x, y = _xy(n)
    grain = fbm(n, rng, 4, 4, stretch=(8, 1))
    out = shade(_fill(n, C["coach_teak"]), 0.8 + 0.35 * grain)
    out[(x * 4 % 1.0) < 0.04] *= 0.6
    out[np.abs(y - 0.5) < 0.03] *= 0.75
    return out + speckle(n, rng, 4)[:, :, None]


def train_window(n, rng):
    """Carriage glass: dark blue-grey with a pale reflection across it."""
    x, y = _xy(n)
    out = shade(_fill(n, C["train_window"]), 0.9 + 0.15 * fbm(n, rng, 2, 2))
    glint = np.clip(1 - np.abs((x + y * 0.6) - 0.6) * 8, 0, 1)
    return mix(out, rgb((180, 200, 214))[0, 0], 0.4 * glint)


def moquette(n, rng):
    """Seat cloth: a small woven diamond pattern."""
    x, y = _xy(n)
    k = 8
    d = np.abs((x * k) % 1.0 - 0.5) + np.abs((y * k) % 1.0 - 0.5)
    out = shade(_fill(n, C["moquette"]), 0.8 + 0.35 * (d < 0.3))
    return out + speckle(n, rng, 8)[:, :, None]


def _planked(colour):
    """Wagon sides: horizontal planks with iron strapping."""
    def paint(n, rng):
        x, y = _xy(n)
        out = shade(_fill(n, colour), 0.85 + 0.25 * fbm(n, rng, 4, 3, stretch=(1, 6)))
        out[(y * 5 % 1.0) < 0.05] *= 0.6
        strap = (x * 2 % 1.0) < 0.06
        out[strap] = rgb((50, 48, 46))[0, 0]
        return out + speckle(n, rng, 6)[:, :, None]
    return paint


def freight_grey(n, rng):
    """Steel wagon sides: pressed ribs and rust weeping from the seams."""
    x, _ = _xy(n)
    rib = np.cos(x * np.pi * 2 * 4)
    out = shade(_fill(n, C["freight_grey"]), 0.92 + 0.08 * rib)
    weep = fbm(n, rng, 4, 3, stretch=(8, 1))
    out = mix(out, rgb((140, 90, 60))[0, 0], 0.3 * np.clip(weep - 0.55, 0, 1) * 3)
    return out + speckle(n, rng, 5)[:, :, None]


# --------------------------------------------------------------------------- stations and signals

def platform_paving(n, rng):
    """Square slabs with dark joints and a little wear."""
    x, y = _xy(n)
    k = 4
    out = _tone(n, rng, C["platform_paving"], 0.88, 1.06, 6, 8)
    joint = ((x * k % 1.0) < 0.03) | ((y * k % 1.0) < 0.03)
    out[joint] *= 0.65
    return out


def platform_edge(n, rng):
    """The coping: white stone with a yellow safety line set back from the edge."""
    _, y = _xy(n)
    out = _tone(n, rng, (226, 224, 216), 0.92, 1.04, 4, 5)
    line = (y > 0.55) & (y < 0.75)
    out[line] = rgb(C["platform_edge"])[0, 0] * (0.95 + 0.1 * fbm(n, rng, 4, 2))[line][:, None]
    return out


def name_board(n, rng):
    """An enamel name board: white face, dark rim and a blank band for the name."""
    x, y = _xy(n)
    out = _tone(n, rng, C["name_board"], 0.96, 1.02, 3, 2)
    rim = (np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y)) < 0.08)
    out[rim] = rgb((30, 40, 60))[0, 0]
    letters = (np.abs(y - 0.5) < 0.12) & (np.abs(x - 0.5) < 0.32) & ((x * 16) % 1.0 < 0.62)
    out[letters] = rgb((30, 40, 60))[0, 0]
    return out


def timetable(n, rng):
    """A printed timetable: columns of small figures under a heading."""
    x, y = _xy(n)
    out = _tone(n, rng, C["timetable"], 0.95, 1.02, 3, 2)
    out[y < 0.14] = rgb((150, 40, 40))[0, 0]
    rows = ((y * 14) % 1.0 < 0.45) & (y > 0.2) & ((x * 5) % 1.0 > 0.15) & ((x * 5) % 1.0 < 0.85)
    out[rows & (rng.random((n, n)) > 0.35)] = rgb((40, 40, 46))[0, 0]
    return out


def canopy_valance(n, rng):
    """A canopy's fringe of boards, each cut to a point, painted with a pale edge."""
    x, y = _xy(n)
    k = 6
    tooth = np.abs((x * k) % 1.0 - 0.5) * 2
    board = y < 0.55 + 0.4 * (1 - tooth)
    out = shade(_fill(n, C["canopy_valance"]), 0.85 + 0.2 * fbm(n, rng, 4, 3, stretch=(6, 1)))
    out[(x * k % 1.0) < 0.05] *= 0.6
    out[~board] = rgb((236, 228, 200))[0, 0]
    return out


def signal_arm(n, rng):
    """A semaphore arm: red with a white stripe near the end."""
    x, _ = _xy(n)
    out = _gloss(C["signal_arm"], 0.08, 0.0)(n, rng)
    out[(x > 0.62) & (x < 0.75)] = rgb((240, 240, 236))[0, 0]
    return out


def _stripes(colour, other=(240, 240, 236), k=4):
    def paint(n, rng):
        x, y = _xy(n)
        out = _gloss(colour, 0.06, 0.0)(n, rng)
        white = ((x + y) * k % 1.0) < 0.5
        out[white] = rgb(other)[0, 0]
        return out + speckle(n, rng, 3)[:, :, None]
    return paint


def crossbuck(n, rng):
    """A crossing sign's board: white with a red rim."""
    x, y = _xy(n)
    out = _tone(n, rng, C["crossbuck"], 0.96, 1.02, 3, 2)
    out[np.minimum(y, 1 - y) < 0.16] = rgb((200, 40, 40))[0, 0]
    return out


PAINTERS = {
    "ballast": ballast, "sleeper": sleeper, "concrete_sleeper": concrete_sleeper, "rail_steel": rail_steel,
    "rail_rust": rail_rust, "cinders": cinders, "girder": girder, "tunnel_dark": tunnel_dark,
    "smokebox": smokebox, "boiler_lagging": boiler_lagging, "steam": steam,
    "coach_teak": coach_teak, "train_window": train_window, "moquette": moquette,
    "freight_brown": _planked(C["freight_brown"]), "freight_red": _planked(C["freight_red"]),
    "freight_grey": freight_grey,
    "platform_paving": platform_paving, "platform_edge": platform_edge, "name_board": name_board,
    "timetable": timetable, "canopy_valance": canopy_valance, "signal_arm": signal_arm,
    "crossing_boom": _stripes(C["crossing_boom"]), "crossbuck": crossbuck,
}
for _name in ("loco_green", "loco_red", "loco_maroon", "loco_black", "loco_blue", "diesel_yellow", "diesel_blue",
              "diesel_red", "electric_white", "electric_red", "coach_green", "coach_maroon", "coach_cream",
              "tank_black", "tank_silver"):
    PAINTERS[_name] = _gloss(C[_name], 0.16 if _name.startswith(("loco", "tank")) else 0.1)
