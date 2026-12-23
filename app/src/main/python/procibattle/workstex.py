"""Atlas tiles of the works layout (the industrial district, sewers and
metro, and military base kits) that no other atlas has: north-light roof
glazing, a roller shutter, black dock bumpers, banded chimney brick, a
stained cooling tower, aluminium pipe lagging, crane yellow, slag, a heap of
scrap, glowing molten metal, a yard slab with oil stains, a panel of dials,
a ribbed conveyor belt and cement dust; murky sewer water, an outfall
stain, segmented tunnel lining, cream glazed metro tiles with a coloured
band, a ribbed steel metro car, patterned seat cloth, a third-rail cover
and a glowing signal lamp; woodland and desert camouflage, welded armour
plate, track links, a wire-mesh barrier basket, razor wire, an ammunition
box, target rings, khaki tent canvas, a grey wool blanket, a green locker,
a parade ground and a weathered bunker; and a rat's fur. Every pattern is
geometric or noise; nothing is writing, and the stencils are bars and
chevrons. Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down).
"""

import numpy as np

from . import atlas
from .kittex import _metal
from .noise import fbm, mix, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand, _wear
from .uplandtex import _hair
from .urbantex import _fill, _xy

C = atlas.WORKS_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _ribs(n, rng, colour, count=8, depth=0.25, axis=0):
    """Pressed ribs or corrugations running along v (axis 0) or u (axis 1)."""
    x, y = _xy(n)
    t = x if axis == 0 else y
    rib = 0.5 + 0.5 * np.cos(t * count * 2 * np.pi)
    return shade(_tone(n, rng, colour, 0.9, 1.05), 1.0 - depth + depth * 1.4 * rib)


def _camo(n, rng, colours, scales=(3, 5, 8)):
    """Blotches of several colours, each layer a threshold of its own noise."""
    out = _fill(n, colours[0]).copy()
    for colour, period in zip(colours[1:], scales):
        f = fbm(n, rng, period, 4)
        out[f > 0.55] = rgb(colour)[0, 0]
    return shade(out, 0.92 + 0.1 * fbm(n, rng, 6, 3)) + speckle(n, rng, 5)[:, :, None]


# --------------------------------------------------------------------------- industry

def sawtooth_glass(n, rng):
    """Wired glazing in a steel grid, grimy towards the bottom of each pane."""
    x, y = _xy(n)
    out = shade(_fill(n, C["sawtooth_glass"]), 0.85 + 0.25 * (1 - y) + 0.1 * fbm(n, rng, 3, 3))
    fx, fy = (x * 4) % 1.0, (y * 2) % 1.0
    out = mix(out, rgb((90, 92, 80)), np.clip(fy - 0.6, 0, 1)[..., None] * 0.6 * fbm(n, rng, 5, 3)[..., None])
    wire = (((x * 24) % 1.0) < 0.06) | (((y * 24) % 1.0) < 0.06)
    out[wire] = mix(out[wire], rgb((120, 124, 126))[0, 0], 0.35)
    out[(fx < 0.05) | (fy < 0.05)] = rgb((60, 64, 68))[0, 0]
    return out


def shutter_door(n, rng):
    """A roller shutter: narrow horizontal slats, scuffed at the foot."""
    x, y = _xy(n)
    slat = (y * 20) % 1.0
    out = shade(_metal(n, rng, C["shutter_door"], 0.08), 0.8 + 0.3 * np.sin(slat * np.pi))
    out[slat < 0.08] *= 0.6
    return _wear(out, rng, (90, 80, 70), 0.3)


def dock_bumper(n, rng):
    """Heavy black rubber blocks on a dock face, a yellow band above."""
    x, y = _xy(n)
    out = _tone(n, rng, C["dock_bumper"], 0.8, 1.2, 6, 8)
    out[y < 0.18] = mix(_fill(n, (220, 180, 40)), rgb((40, 36, 30)), 0.15 * fbm(n, rng, 4, 3)[..., None])[y < 0.18]
    edge = ((x * 3) % 1.0 < 0.04) & (y >= 0.18)
    out[edge] *= 0.5
    return out


def stack_bands(n, rng):
    """Chimney brick in red and white bands (a warning to aircraft), sooty."""
    x, y = _xy(n)
    band = np.floor(y * 4) % 2
    out = np.where(band[..., None] > 0, _tone(n, rng, (230, 226, 218), 0.88, 1.05), _tone(n, rng, C["stack_bands"]))
    r = np.floor(y * 16)
    bx = (x * 4 + 0.5 * (r % 2)) % 1.0
    joint = (bx < 0.04) | (((y * 16) % 1.0) < 0.08)
    out[joint] *= 0.7
    soot = np.clip(1.2 - y * 2.0, 0, 1) * fbm(n, rng, 4, 4)
    return mix(out, rgb((40, 38, 36)), (soot * 0.7)[..., None])


def cooling_concrete(n, rng):
    """Smooth shuttered concrete with long rain streaks and board lines."""
    x, y = _xy(n)
    out = _tone(n, rng, C["cooling_concrete"], 0.88, 1.05, 3)
    streak = value_noise_aniso(n, 2, 40, rng)
    out = shade(out, 1.0 - 0.18 * np.clip(streak - 0.5, 0, 1) * 2)
    out[((y * 6) % 1.0) < 0.02] *= 0.85
    return out


def lagging(n, rng):
    """Aluminium cladding round a pipe: crinkled sheet with banded joints."""
    x, y = _xy(n)
    out = _metal(n, rng, C["lagging"], 0.1, 5)
    out = shade(out, 0.92 + 0.1 * np.sin(x * 40 + 4 * fbm(n, rng, 4, 3)))
    seam = ((y * 3) % 1.0) < 0.05
    out[seam] = rgb((150, 152, 150))[0, 0]
    return out


def crane_yellow(n, rng):
    """Painted steel in crane yellow, rust bleeding from the seams."""
    out = _wear(_tone(n, rng, C["crane_yellow"], 0.88, 1.06, 3), rng, (130, 80, 40), 0.25)
    x, y = _xy(n)
    run = (value_noise_aniso(n, 2, 30, rng) > 0.72) & (y > 0.3)
    out[run] = mix(out[run], rgb((140, 80, 40))[0, 0], 0.5)
    return out


def slag(n, rng):
    """Glassy, pitted grey-brown slag in broken lumps."""
    f1, f2, ids = worley(n, 9, rng)
    out = shade(_fill(n, C["slag"]), 0.7 + 0.5 * _rand(ids.astype(float)) + 0.2 * (1 - f1))
    out[(f2 - f1) < 0.03] = rgb((40, 36, 34))[0, 0]
    glint = rng.random((n, n)) > 0.985
    out[glint] = rgb((180, 176, 170))[0, 0]
    return out + speckle(n, rng, 8)[:, :, None]


def scrap_metal(n, rng):
    """A heap of scrap: bent plates in rust, grey and old paint."""
    f1, f2, ids = worley(n, 7, rng)
    pick = _rand(ids.astype(float))
    colours = [(130, 80, 50), (120, 122, 124), (80, 100, 120), (150, 60, 40), (100, 90, 80)]
    out = _fill(n, C["scrap_metal"]).copy()
    for k, c in enumerate(colours):
        sel = (pick * len(colours)).astype(int) == k
        out[sel] = rgb(c)[0, 0]
    out = shade(out, 0.6 + 0.6 * (1 - f1) + 0.1 * fbm(n, rng, 8, 3))
    out[(f2 - f1) < 0.04] = rgb((30, 28, 26))[0, 0]
    return out + speckle(n, rng, 10)[:, :, None]


def molten(n, rng):
    """Molten metal: a white-hot core under a cooling skin cracked in plates."""
    f1, f2, _ = worley(n, 6, rng)
    heat = np.clip(1.0 - (f2 - f1) * 6, 0, 1) * 0.7 + 0.3 * fbm(n, rng, 4, 4)
    out = mix(rgb((200, 60, 10)), rgb((255, 240, 180)), heat[..., None])
    return out + speckle(n, rng, 6)[:, :, None]


def yard_concrete(n, rng):
    """A worn yard slab: expansion joints, tyre marks and oil stains."""
    x, y = _xy(n)
    out = _tone(n, rng, C["yard_concrete"], 0.86, 1.06, 4, 8)
    out[(((x * 2) % 1.0) < 0.012) | (((y * 2) % 1.0) < 0.012)] *= 0.6
    stain = fbm(n, rng, 3, 5) > 0.66
    out[stain] = mix(out[stain], rgb((50, 48, 44))[0, 0], 0.55)
    tyre = (np.abs(x - 0.3 - 0.05 * np.sin(y * 6)) < 0.03) | (np.abs(x - 0.7 - 0.05 * np.sin(y * 6)) < 0.03)
    out[tyre] *= 0.88
    return out


def gauge_panel(n, rng):
    """A control panel: round dials with needles, square lamps and switches."""
    x, y = _xy(n)
    out = _tone(n, rng, C["gauge_panel"], 0.9, 1.05, 3)
    for cx, cy in ((0.25, 0.28), (0.72, 0.28)):
        d = np.hypot(x - cx, y - cy)
        out[d < 0.17] = rgb((230, 228, 214))[0, 0]
        out[(d > 0.17) & (d < 0.2)] = rgb((40, 40, 40))[0, 0]
        a = rng.uniform(-2.2, 0.6)
        t = np.clip((x - cx) * np.cos(a) + (y - cy) * np.sin(a), 0, 0.15)
        needle = np.hypot(x - cx - t * np.cos(a), y - cy - t * np.sin(a)) < 0.012
        out[needle & (d < 0.16)] = rgb((180, 30, 20))[0, 0]
        ticks = (d > 0.13) & (d < 0.16) & ((np.arctan2(y - cy, x - cx) * 8 / np.pi) % 1.0 < 0.15)
        out[ticks] = rgb((30, 30, 30))[0, 0]
    for k, c in enumerate(((60, 200, 80), (230, 180, 40), (220, 50, 40), (60, 200, 80))):
        cx = 0.17 + 0.22 * k
        lamp = (np.abs(x - cx) < 0.05) & (np.abs(y - 0.65) < 0.05)
        out[lamp] = rgb(c)[0, 0]
        sw = (np.abs(x - cx) < 0.025) & (np.abs(y - 0.84) < 0.06)
        out[sw] = rgb((200, 200, 200))[0, 0]
    return out


def conveyor_belt(n, rng):
    """A black rubber belt with raised chevron cleats."""
    x, y = _xy(n)
    out = _tone(n, rng, C["conveyor_belt"], 0.85, 1.15, 6, 6)
    v = (y * 4 + np.abs(x - 0.5) * 1.2) % 1.0
    cleat = (v < 0.12) & (x > 0.08) & (x < 0.92)
    out[cleat] = shade(out[cleat], 1.6)
    out[(x < 0.04) | (x > 0.96)] *= 0.6
    return out


def cement_dust(n, rng):
    """Grey cement powder, fine and drifted."""
    return _tone(n, rng, C["cement_dust"], 0.9, 1.06, 5, 10)


# --------------------------------------------------------------------------- sewers and metro

def sewer_water(n, rng):
    """Slow murky water with floating scum and a dull sheen."""
    x, y = _xy(n)
    flow = value_noise_aniso(n, 4, 20, rng)
    out = shade(_fill(n, C["sewer_water"]), 0.75 + 0.35 * flow + 0.1 * fbm(n, rng, 3, 3))
    scum = fbm(n, rng, 6, 4) > 0.66
    out[scum] = mix(out[scum], rgb((140, 130, 90))[0, 0], 0.5)
    return out


def outfall_stain(n, rng):
    """A wall stained by what runs out of a pipe: dark streaks with mineral crust."""
    x, y = _xy(n)
    out = _tone(n, rng, C["outfall_stain"], 0.8, 1.1, 4)
    streak = value_noise_aniso(n, 2, 24, rng)
    out = shade(out, 0.75 + 0.4 * streak)
    crust = (fbm(n, rng, 8, 4) > 0.64) & (y > 0.5)
    out[crust] = mix(out[crust], rgb((200, 196, 170))[0, 0], 0.55)
    return out


def tunnel_lining(n, rng):
    """Segmented concrete tunnel rings, bolt pockets and seepage at the joints."""
    x, y = _xy(n)
    out = _tone(n, rng, C["tunnel_lining"], 0.86, 1.05, 4, 8)
    seg = ((y * 2) % 1.0) < 0.025
    radial = (((x * 3 + 0.5 * np.floor(y * 2)) % 1.0) < 0.015)
    out[seg | radial] *= 0.55
    fy = (y * 2) % 1.0
    for cx in (1 / 6, 0.5, 5 / 6):
        pocket = (np.abs(((x * 3) % 1.0) - (cx * 3) % 1.0) < 0.04) & (np.abs(fy - 0.12) < 0.04)
        out[pocket] *= 0.5
    seep = (value_noise_aniso(n, 2, 30, rng) > 0.7) & (fy < 0.6)
    out[seep] = mix(out[seep], rgb((90, 100, 80))[0, 0], 0.4)
    return out


def metro_tile(n, rng):
    """Cream glazed tiles in a running bond with one coloured band across."""
    x, y = _xy(n)
    r = np.floor(y * 12)
    bx = (x * 6 + 0.5 * (r % 2)) % 1.0
    tone = 0.94 + 0.08 * _rand(np.floor(x * 6 + 0.5 * (r % 2)) + r * 31.0)
    out = shade(_fill(n, C["metro_tile"]), tone + 0.04 * fbm(n, rng, 3, 3))
    band = (r >= 5) & (r <= 6)
    out[band] = shade(_fill(n, (40, 110, 90)), tone)[band]
    gloss = ((y * 12) % 1.0) < 0.25
    out[gloss] *= 1.05
    out[(bx < 0.04) | (((y * 12) % 1.0) < 0.06)] = rgb((150, 146, 136))[0, 0]
    return out


def metro_car(n, rng):
    """A metro car's ribbed stainless steel side."""
    out = _ribs(n, rng, C["metro_car"], 10, 0.12, axis=1)
    return _metal(n, rng, (180, 184, 188), 0.1) * 0.4 + out * 0.6


def metro_seat(n, rng):
    """Seat cloth woven in a small repeat of squares and dots."""
    x, y = _xy(n)
    out = _tone(n, rng, C["metro_seat"], 0.88, 1.08, 6, 6)
    gx, gy = (x * 8) % 1.0, (y * 8) % 1.0
    sq = (np.abs(gx - 0.5) < 0.22) & (np.abs(gy - 0.5) < 0.22) & ((np.floor(x * 8) + np.floor(y * 8)) % 2 == 0)
    out[sq] = rgb((200, 160, 40))[0, 0]
    dot = np.hypot(gx - 0.5, gy - 0.5) < 0.1
    out[dot & ~sq] = rgb((180, 60, 60))[0, 0]
    weave = value_noise_aniso(n, 40, 40, rng)
    return shade(out, 0.9 + 0.15 * weave)


def third_rail(n, rng):
    """The yellow cover board over a third rail, chevrons painted along it."""
    x, y = _xy(n)
    out = _wear(_tone(n, rng, C["third_rail"], 0.88, 1.06, 3), rng, (70, 60, 50), 0.35)
    chev = ((x * 3 + np.abs(y - 0.5)) % 1.0) < 0.3
    out[chev] = mix(out[chev], rgb((30, 30, 30))[0, 0], 0.85)
    return out


def signal_lamp(n, rng):
    """A glowing signal lens behind its hood."""
    x, y = _xy(n)
    d = np.hypot(x - 0.5, y - 0.5)
    out = mix(rgb((20, 40, 30)), _fill(n, C["signal_lamp"]), np.clip(1.4 - d * 2.6, 0, 1)[..., None])
    out[d < 0.12] = rgb((220, 255, 230))[0, 0]
    return out


# --------------------------------------------------------------------------- military

def camo_woodland(n, rng):
    """Vehicle camouflage in green, brown and black blotches."""
    return _camo(n, rng, [C["camo_woodland"], (110, 90, 60), (40, 44, 34), (110, 120, 80)])


def camo_desert(n, rng):
    """Vehicle camouflage in sand and pale brown."""
    return _camo(n, rng, [C["camo_desert"], (150, 120, 80), (210, 196, 150)], (4, 7))


def armour_plate(n, rng):
    """Thick olive armour plate: weld seams, bolt rows and chipped paint."""
    x, y = _xy(n)
    out = _wear(_tone(n, rng, C["armour_plate"], 0.86, 1.06, 3), rng, (110, 96, 70), 0.3)
    seam = (np.abs(x - 0.5) < 0.012) | (np.abs(y - 0.3) < 0.012)
    out[seam] = shade(out[seam], 1.3)
    for cy in (0.1, 0.9):
        bolt = (np.hypot((x * 8) % 1.0 - 0.5, (y - cy) * 8) < 0.22)
        out[bolt] = shade(out[bolt], 1.25)
    return out


def track_link(n, rng):
    """Tank track links: steel shoes with a raised grouser and pins between."""
    x, y = _xy(n)
    fy = (y * 4) % 1.0
    out = _metal(n, rng, C["track_link"], 0.15, 10)
    out = shade(out, 0.75 + 0.4 * np.sin(fy * np.pi))
    out[fy < 0.08] = rgb((40, 38, 36))[0, 0]
    grouser = np.abs(fy - 0.5) < 0.08
    out[grouser] *= 1.25
    out[(np.abs(x - 0.5) < 0.06) & ~grouser] *= 0.7
    return _wear(out, rng, (120, 90, 60), 0.25)


def hesco(n, rng):
    """A wire-mesh basket lined with sand-coloured cloth, earth showing through."""
    x, y = _xy(n)
    out = _tone(n, rng, C["hesco"], 0.82, 1.08, 4, 8)
    out = shade(out, 0.9 + 0.12 * value_noise_aniso(n, 2, 6, rng))
    mesh = (((x * 8) % 1.0) < 0.05) | (((y * 8) % 1.0) < 0.05)
    out[mesh] = rgb((160, 162, 160))[0, 0]
    return out


def razor_wire(n, rng):
    """Coils of razor wire, see-through between the loops: loops with small barbs."""
    x, y = _xy(n)
    out = _fill(n, C["razor_wire"]).copy()
    wire = np.zeros((n, n), bool)
    for k in range(3):
        cy = 0.2 + 0.3 * k
        loop = np.abs(np.hypot((x * 4) % 1.0 - 0.5, (y - cy) * 4) - 0.4) < 0.12
        wire |= loop
        barb = loop & ((((x * 4) % 1.0) * 10) % 1.0 < 0.2)
        out[barb] = rgb((220, 222, 226))[0, 0]
    out = out + speckle(n, rng, 4)[:, :, None]
    alpha = np.where(wire, 255.0, 0.0)
    return np.concatenate([out, alpha[..., None]], -1)


def ammo_box(n, rng):
    """An olive steel box: a lid seam, a handle and two stencilled bars."""
    x, y = _xy(n)
    out = _wear(_tone(n, rng, C["ammo_box"], 0.88, 1.06, 3), rng, (120, 110, 80), 0.25)
    out[np.abs(y - 0.25) < 0.015] *= 0.55
    out[(np.abs(x - 0.5) < 0.18) & (np.abs(y - 0.12) < 0.025)] = rgb((50, 52, 40))[0, 0]
    for cy in (0.5, 0.62):
        bar = (np.abs(x - 0.5) < 0.3) & (np.abs(y - cy) < 0.03)
        out[bar] = rgb((220, 200, 80))[0, 0]
    return out


def target_rings(n, rng):
    """A target face: concentric rings on paper, a few holes."""
    x, y = _xy(n)
    d = np.hypot(x - 0.5, y - 0.5)
    out = _tone(n, rng, C["target_rings"], 0.92, 1.04, 3)
    ring = (d * 10) % 1.0 < 0.12
    out[ring & (d < 0.48)] = rgb((30, 30, 30))[0, 0]
    out[d < 0.1] = rgb((30, 30, 30))[0, 0]
    out[d < 0.04] = rgb((200, 40, 30))[0, 0]
    for _ in range(6):
        hx, hy = rng.uniform(0.25, 0.75, 2)
        out[np.hypot(x - hx, y - hy) < 0.012] = rgb((10, 10, 10))[0, 0]
    return out


def tent_khaki(n, rng):
    """Khaki tent canvas, a coarse weave with weathered patches."""
    out = _tone(n, rng, C["tent_khaki"], 0.86, 1.06, 4)
    weave = value_noise_aniso(n, 48, 2, rng) * 0.5 + value_noise_aniso(n, 2, 48, rng) * 0.5
    return _wear(shade(out, 0.92 + 0.12 * weave), rng, (110, 96, 70), 0.2)


def army_blanket(n, rng):
    """A grey wool blanket with two dark stripes."""
    x, y = _xy(n)
    out = _hair(n, rng, C["army_blanket"], 4, 60, 0.85)
    stripe = (np.abs(y - 0.18) < 0.03) | (np.abs(y - 0.82) < 0.03)
    out[stripe] = shade(out[stripe], 0.45)
    return out


def locker_green(n, rng):
    """A steel locker door: vent slots near the top and a handle."""
    x, y = _xy(n)
    out = _wear(_tone(n, rng, C["locker_green"], 0.9, 1.05, 3), rng, (80, 80, 70), 0.2)
    slots = (y > 0.08) & (y < 0.28) & (((y * 30) % 1.0) < 0.35) & (np.abs(x - 0.5) < 0.3)
    out[slots] = rgb((30, 32, 28))[0, 0]
    out[(np.abs(x - 0.85) < 0.03) & (np.abs(y - 0.55) < 0.08)] = rgb((170, 170, 170))[0, 0]
    out[(x < 0.03) | (x > 0.97)] *= 0.7
    return out


def parade_ground(n, rng):
    """Smooth dark asphalt with a painted white line along one side."""
    x, y = _xy(n)
    out = _tone(n, rng, C["parade_ground"], 0.85, 1.08, 6, 12)
    line = np.abs(x - 0.06) < 0.025
    out[line] = mix(out[line], rgb((230, 230, 224))[0, 0], 0.85)
    return out


def concrete_bunker(n, rng):
    """Thick weathered concrete with board marks, lichen and black staining."""
    x, y = _xy(n)
    out = _tone(n, rng, C["concrete_bunker"], 0.82, 1.06, 4, 10)
    out[((y * 8) % 1.0) < 0.03] *= 0.85
    stain = value_noise_aniso(n, 3, 20, rng) > 0.62
    out[stain] = mix(out[stain], rgb((60, 60, 56))[0, 0], 0.4)
    lichen = fbm(n, rng, 7, 4) > 0.72
    out[lichen] = mix(out[lichen], rgb((150, 160, 90))[0, 0], 0.5)
    return out


def rat_fur(n, rng):
    """A rat's coarse brown-grey fur."""
    return _hair(n, rng, C["rat_fur"], 3, 40, 0.55)


PAINTERS = {k: v for k, v in globals().items() if k in C}
