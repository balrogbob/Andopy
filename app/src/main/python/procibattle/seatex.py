"""Atlas tiles of the coast kit (the "coast" layout) that no other atlas has:
corals (branching, brain, bleached), sponges, anemones, kelp, seagrass and
red weed; the seabed, wet sand, shingle, barnacles, driftwood, shells,
pearls, starfish, crab shell, urchins and foam; fish scales in five
colours, clownfish and reef stripes, bellies, fins and eyes; shark, ray,
whale, dolphin, turtle, seal, octopus and eel skins; jellyfish (one of them
glowing); and beach things: a lifebuoy, lighthouse paint, a beach towel,
umbrella stripes and a fishing net. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down).
"""

import numpy as np

from . import atlas
from .noise import fbm, mix, palette, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .urbantex import _fill, _xy

C = atlas.COAST_COLOURS


def _tone(n, rng, colour, low=0.8, high=1.15, period=4, grain=8):
    """A colour with soft fractal shading and a little grain."""
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


# --------------------------------------------------------------------------- reefs

def _coral(colour):
    def paint(n, rng):
        """Living coral: a rough surface of tiny polyp pits."""
        f1, f2, _ = worley(n, 22, rng)
        out = shade(_fill(n, colour), 0.75 + 0.45 * np.clip(f1 * 1.6, 0, 1) + 0.1 * fbm(n, rng, 4, 3))
        out[f1 < 0.12] *= 0.6
        return out + speckle(n, rng, 10)[:, :, None]
    return paint


def brain_coral(n, rng):
    """Winding ridges and grooves, like a maze."""
    t = fbm(n, rng, 3, 4)
    x, y = _xy(n)
    ridge = np.abs(np.sin((x * 9 + y * 4 + t * 5) * np.pi + np.cos(y * 11 + t * 4) * 1.8))
    out = shade(_fill(n, C["brain_coral"]), 0.6 + 0.55 * ridge)
    out[ridge < 0.2] = mix(out[ridge < 0.2], rgb((120, 90, 60))[0, 0], 0.6)
    return out + speckle(n, rng, 6)[:, :, None]


def sponge(n, rng):
    """Spongy and full of round pores."""
    f1, _, _ = worley(n, 14, rng)
    out = _tone(n, rng, C["sponge"], 0.85, 1.1)
    pores = f1 < 0.18
    out[pores] = mix(out[pores], rgb((120, 80, 20))[0, 0], 0.8)
    return out


def anemone(n, rng):
    """Tentacles with pale tips."""
    x, y = _xy(n)
    stalks = value_noise_aniso(n, 2, 40, rng)
    out = shade(_fill(n, C["anemone"]), 0.6 + 0.6 * stalks)
    out = mix(out, rgb((250, 220, 236))[0, 0], np.clip((0.3 - y) * 3, 0, 1) * stalks)
    return out + speckle(n, rng, 6)[:, :, None]


def kelp(n, rng):
    """Long olive fronds with a wavy midrib."""
    x, y = _xy(n)
    band = value_noise_aniso(n, 2, 10, rng)
    out = shade(_fill(n, C["kelp"]), 0.7 + 0.45 * band + 0.1 * fbm(n, rng, 4, 3))
    rib = np.abs(x - 0.5 - 0.06 * np.sin(y * 12)) < 0.025
    out[rib] = mix(out[rib], rgb((170, 150, 60))[0, 0], 0.6)
    return out + speckle(n, rng, 6)[:, :, None]


def seagrass(n, rng):
    """Thin upright blades."""
    stalks = value_noise_aniso(n, 1, 56, rng)
    out = shade(_fill(n, C["seagrass"]), 0.55 + 0.65 * stalks)
    out[stalks < 0.3] *= 0.5
    return out + speckle(n, rng, 6)[:, :, None]


def seaweed_red(n, rng):
    """Frilly red weed."""
    f1, f2, _ = worley(n, 9, rng)
    out = shade(_fill(n, C["seaweed_red"]), 0.7 + 0.5 * np.clip(f1 * 1.8, 0, 1))
    out[(f2 - f1) < 0.05] *= 0.55
    return out + speckle(n, rng, 8)[:, :, None]


# --------------------------------------------------------------------------- seabed and shore

def seabed(n, rng):
    """Pale sand in gentle ripples, with darker silt in the troughs."""
    x, y = _xy(n)
    t = fbm(n, rng, 3, 4)
    ripple = np.sin((y * 10 + t * 2.5) * np.pi)
    out = shade(_fill(n, C["seabed"]), 0.88 + 0.1 * ripple + 0.08 * t)
    return out + speckle(n, rng, 12)[:, :, None]


def wet_sand(n, rng):
    """Dark wet sand with a shine and a few shell flecks."""
    out = _tone(n, rng, C["wet_sand"], 0.85, 1.1, 5, 14)
    flecks = rng.random((n, n)) > 0.99
    out[flecks] = rgb((236, 226, 210))[0, 0]
    return out


def pebbles(n, rng):
    """Rounded pebbles, each its own grey."""
    f1, f2, ids = worley(n, 12, rng)
    tone = _rand(ids.astype(float))
    base = palette(tone, [(0.0, (100, 96, 92)), (0.5, (150, 146, 138)), (1.0, (196, 188, 172))])
    out = shade(base, 1.15 - 0.5 * np.clip(f1, 0, 1))
    out[(f2 - f1) < 0.06] *= 0.4
    return out + speckle(n, rng, 6)[:, :, None]


def barnacle(n, rng):
    """Crusted barnacles: little pale cones with dark mouths."""
    f1, _, ids = worley(n, 18, rng)
    out = _tone(n, rng, C["barnacle"], 0.7, 1.0)
    cone = f1 < 0.35
    out[cone] = shade(rgb((220, 214, 200)) * np.ones((n, n, 3)), 1.2 - f1 * 1.5)[cone]
    out[f1 < 0.08] = rgb((40, 40, 44))[0, 0]
    return out


def driftwood(n, rng):
    """Bleached, sea-worn wood with soft grain."""
    grain = fbm(n, rng, 2, 4, stretch=(8, 1))
    out = shade(_fill(n, C["driftwood"]), 0.75 + 0.45 * grain)
    out[grain < 0.25] *= 0.7
    return out + speckle(n, rng, 8)[:, :, None]


def shell(n, rng):
    """A ribbed shell fanning out, banded in cream and coral."""
    x, y = _xy(n)
    ang = np.arctan2(x - 0.5, y + 0.1)
    rib = 0.5 + 0.5 * np.cos(ang * 26)
    band = 0.5 + 0.5 * np.sin(np.hypot(x - 0.5, y + 0.1) * 30)
    out = shade(_fill(n, C["shell"]), 0.8 + 0.25 * rib)
    out = mix(out, rgb((220, 150, 120))[0, 0], 0.35 * band)
    return out + speckle(n, rng, 4)[:, :, None]


def pearl(n, rng):
    """Nacre: white with a faint rainbow sheen."""
    t = fbm(n, rng, 3, 4)
    out = palette(t, [(0.0, (226, 226, 240)), (0.4, (244, 236, 236)), (0.7, (230, 244, 236)),
                      (1.0, (250, 250, 252))])
    return out + speckle(n, rng, 3)[:, :, None]


def starfish(n, rng):
    """Orange skin with rows of pale bumps."""
    f1, _, _ = worley(n, 20, rng)
    out = _tone(n, rng, C["starfish"], 0.85, 1.1)
    bumps = f1 < 0.2
    out[bumps] = mix(out[bumps], rgb((250, 220, 170))[0, 0], 0.7)
    return out


def crab_shell(n, rng):
    """A hard shell, red on top, mottled, paler at the rim."""
    x, y = _xy(n)
    out = shade(_fill(n, C["crab_shell"]), 0.8 + 0.3 * fbm(n, rng, 5, 3))
    out = mix(out, rgb((236, 180, 140))[0, 0], np.clip((y - 0.75) * 3, 0, 1))
    return out + speckle(n, rng, 8)[:, :, None]


def urchin(n, rng):
    """A dark purple body bristling with spines."""
    spines = value_noise_aniso(n, 40, 2, rng) * value_noise_aniso(n, 2, 40, rng)
    out = shade(_fill(n, C["urchin"]), 0.6 + 1.2 * spines)
    return out + speckle(n, rng, 10)[:, :, None]


def sea_foam(n, rng):
    """White foam with lacy holes showing the water."""
    f1, f2, _ = worley(n, 10, rng)
    out = shade(_fill(n, C["sea_foam"]), 0.9 + 0.1 * fbm(n, rng, 4, 3))
    holes = (f2 - f1) > 0.25
    out[holes] = mix(out[holes], rgb((120, 180, 200))[0, 0], 0.6)
    return out + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- fish and sea animals

def _scales(colour):
    def paint(n, rng):
        """Overlapping scales, each with a light edge. (The kit swaps the belly
        faces to fish_belly, so the tile is the same colour all over.)"""
        x, y = _xy(n)
        k = 8
        u, v = x * k + (np.floor(y * k) % 2) * 0.5, y * k
        d = np.hypot((u % 1.0) - 0.5, (v % 1.0) - 0.2)
        out = shade(_fill(n, colour), (1.08 - 0.35 * np.clip(d * 1.6, 0, 1)) * (0.9 + 0.2 * fbm(n, rng, 3, 3)))
        out[d > 0.62] *= 0.75
        return out + speckle(n, rng, 5)[:, :, None]
    return paint


def clown_stripes(n, rng):
    """Bright orange scales (the kit lays the white bands on as faces)."""
    return _scales(C["clown_stripes"])(n, rng)


def reef_stripes(n, rng):
    """Bright yellow with diagonal blue stripes."""
    x, y = _xy(n)
    s = np.sin((x + y) * np.pi * 4)
    out = _fill(n, C["reef_stripes"])
    out[s > 0.55] = rgb((40, 80, 180))[0, 0]
    return out + speckle(n, rng, 4)[:, :, None]


def fish_belly(n, rng):
    return _tone(n, rng, C["fish_belly"], 0.9, 1.05, 4, 4)


def fin(n, rng):
    """A translucent fin: fine rays fanning out."""
    rays = value_noise_aniso(n, 2, 30, rng)
    out = shade(_fill(n, C["fin"]), 0.7 + 0.45 * rays)
    return out + speckle(n, rng, 4)[:, :, None]


def fish_eye(n, rng):
    """A glossy black eye with a pale glint."""
    x, y = _xy(n)
    out = shade(_fill(n, C["fish_eye"]), 0.8 + 0.4 * fbm(n, rng, 2, 2))
    out[np.hypot(x - 0.35, y - 0.3) < 0.12] = 235.0
    return out


def _skin(colour, spots=None, mottle=0.25):
    def paint(n, rng):
        """Smooth skin, mottled, maybe spotted (bellies are fish_belly faces)."""
        out = shade(_fill(n, colour), 1 - mottle / 2 + mottle * fbm(n, rng, 4, 4))
        if spots is not None:
            f1, _, _ = worley(n, 9, rng)
            out[f1 < 0.14] = mix(out[f1 < 0.14], rgb(spots)[0, 0], 0.8)
        return out + speckle(n, rng, 5)[:, :, None]
    return paint


def turtle_shell(n, rng):
    """Plated scutes: brown plates with pale seams and radiating streaks."""
    f1, f2, ids = worley(n, 4, rng, 0.6)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, C["turtle_shell"]), 0.75 + 0.35 * tone + 0.25 * np.clip(f1, 0, 1))
    out[(f2 - f1) < 0.05] = rgb((200, 184, 130))[0, 0]
    return out + speckle(n, rng, 8)[:, :, None]


def seal_fur(n, rng):
    """Short sleek fur with dark spots."""
    hair = fbm(n, rng, 2, 4, stretch=(1, 8))
    out = shade(_fill(n, C["seal_fur"]), 0.8 + 0.3 * hair)
    f1, _, _ = worley(n, 10, rng)
    out[f1 < 0.12] *= 0.6
    return out + speckle(n, rng, 6)[:, :, None]


def octopus(n, rng):
    """Mottled reddish skin with paler suckers in rows."""
    out = _skin(C["octopus"], mottle=0.45)(n, rng)
    x, y = _xy(n)
    k = 8
    d = np.hypot((x * k) % 1.0 - 0.5, (y * k) % 1.0 - 0.5)
    out[(d < 0.3) & (y > 0.5)] = rgb((240, 200, 180))[0, 0]
    return out


def jelly(n, rng):
    """A pale bell with faint radiating canals."""
    x, y = _xy(n)
    ang = np.arctan2(x - 0.5, y - 0.5)
    canal = 0.5 + 0.5 * np.cos(ang * 8)
    out = shade(_fill(n, C["jelly"]), 0.85 + 0.2 * canal + 0.08 * fbm(n, rng, 3, 3))
    return out + speckle(n, rng, 3)[:, :, None]


def jelly_glow(n, rng):
    """Bioluminescent: bright blue-white veins."""
    f1, f2, _ = worley(n, 7, rng)
    out = shade(_fill(n, C["jelly_glow"]), 0.75 + 0.2 * fbm(n, rng, 3, 3))
    out[(f2 - f1) < 0.06] = rgb((236, 250, 255))[0, 0]
    return out


# --------------------------------------------------------------------------- beach things

def lifebuoy(n, rng):
    """Red foam with a soft sheen (the kit lays the white quarters on as faces)."""
    return _tone(n, rng, C["lifebuoy"], 0.88, 1.1, 3, 5)


def lighthouse_paint(n, rng):
    """Weathered red paint over stone courses (the white bands are white_paint faces)."""
    x, y = _xy(n)
    out = shade(_fill(n, C["lighthouse_paint"]), 0.9 + 0.15 * fbm(n, rng, 4, 4))
    out[(y % 0.25) < 0.02] *= 0.8
    return out + speckle(n, rng, 7)[:, :, None]


def beach_towel(n, rng):
    """Blue towelling with white and yellow stripes across it."""
    x, y = _xy(n)
    out = _fill(n, C["beach_towel"])
    out[(y % 0.25) < 0.05] = rgb((240, 240, 236))[0, 0]
    out[np.abs((y % 0.25) - 0.12) < 0.02] = rgb((240, 200, 60))[0, 0]
    return shade(out, 0.92 + 0.1 * fbm(n, rng, 8, 2)) + speckle(n, rng, 10)[:, :, None]


def umbrella_stripes(n, rng):
    """Sunny yellow canvas (the kit alternates it with white panels)."""
    weave = value_noise_aniso(n, 1, 48, rng) * 0.5 + value_noise_aniso(n, 48, 1, rng) * 0.5
    return shade(_fill(n, C["umbrella_stripes"]), 0.88 + 0.18 * weave) + speckle(n, rng, 4)[:, :, None]


def net(n, rng):
    """A knotted fishing net over dark gaps."""
    x, y = _xy(n)
    k = 8
    gx, gy = np.abs((x * k) % 1.0 - 0.5), np.abs((y * k) % 1.0 - 0.5)
    out = _fill(n, (60, 56, 50))
    cord = (gx > 0.42) | (gy > 0.42)
    out[cord] = shade(rgb(C["net"]) * np.ones((n, n, 3)), 0.9 + 0.2 * fbm(n, rng, 6, 2))[cord]
    return out + speckle(n, rng, 6)[:, :, None]


PAINTERS = {
    "coral_red": _coral(C["coral_red"]), "coral_pink": _coral(C["coral_pink"]),
    "coral_orange": _coral(C["coral_orange"]), "coral_purple": _coral(C["coral_purple"]),
    "coral_yellow": _coral(C["coral_yellow"]), "coral_bleached": _coral(C["coral_bleached"]),
    "brain_coral": brain_coral, "sponge": sponge, "anemone": anemone, "kelp": kelp, "seagrass": seagrass,
    "seaweed_red": seaweed_red,
    "seabed": seabed, "wet_sand": wet_sand, "pebbles": pebbles, "barnacle": barnacle, "driftwood": driftwood,
    "shell": shell, "pearl": pearl, "starfish": starfish, "crab_shell": crab_shell, "urchin": urchin,
    "sea_foam": sea_foam,
    "scales_silver": _scales(C["scales_silver"]), "scales_blue": _scales(C["scales_blue"]),
    "scales_gold": _scales(C["scales_gold"]), "scales_green": _scales(C["scales_green"]),
    "scales_red": _scales(C["scales_red"]), "clown_stripes": clown_stripes,
    "reef_stripes": reef_stripes, "fish_belly": fish_belly, "fin": fin, "fish_eye": fish_eye,
    "shark_skin": _skin(C["shark_skin"]), "ray_skin": _skin(C["ray_skin"], spots=(210, 200, 170)),
    "whale_skin": _skin(C["whale_skin"], mottle=0.15), "dolphin_skin": _skin(C["dolphin_skin"], mottle=0.12),
    "turtle_shell": turtle_shell,
    "turtle_skin": _skin(C["turtle_skin"], spots=(200, 196, 140)), "seal_fur": seal_fur, "octopus": octopus,
    "eel_skin": _skin(C["eel_skin"], mottle=0.4), "jelly": jelly, "jelly_glow": jelly_glow,
    "lifebuoy": lifebuoy, "lighthouse_paint": lighthouse_paint, "beach_towel": beach_towel,
    "umbrella_stripes": umbrella_stripes, "net": net,
}
