"""Atlas tiles of the space kit (the "space" layout) that no other layout has.

Rock for asteroids (grey and dark carbon rock, dusty regolith, blue ice,
veined metal ore, crystal and glowing crystal, frost), the surfaces of
low-poly planets seen from orbit (one tile per biome in space.BIOMES: seas,
shores, grass, forest, jungle, desert, snow, rock, lava, toxic seas, city
grids, gas giant bands...), cloud decks, planetary rings (cut-out bands),
the faces of stars by colour and a corona, and station and gate fittings:
solar panels, radiator fins, habitat plating with windows, lit window strips,
docking lights, a warp gate's energy and its segmented frame, an open truss
(cut-out) and orbit lines.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 (or x 4 for cut-outs) float image, u right, v down. Needs numpy.
"""

import numpy as np

from . import atlas
from .noise import fbm, rgb, shade, speckle, worley
from .urbantex import _fill, _xy

C = atlas.SPACE_COLOURS


def _edges(n, cells, rng):
    """Distance to the nearest cell edge (cellular noise, cell units: 0 on an edge)."""
    f1, f2, _ = worley(n, cells, rng)
    return f2 - f1


def _noisy(name, var=0.2, period=4, octaves=4, grain=4):
    def painter(n, rng):
        out = shade(_fill(n, C[name]), (1.0 - var / 2 + var * fbm(n, rng, period, octaves))[..., None])
        return np.clip(out + speckle(n, rng, grain)[:, :, None], 0, 255)
    painter.__name__ = name
    return painter


# ---------------------------------------------------------------------------- rock

def _rock(name, crack=0.25, pits=0.4):
    def painter(n, rng):
        out = shade(_fill(n, C[name]), (0.72 + 0.5 * fbm(n, rng, 4, 5))[..., None])
        w = _edges(n, 6, rng)
        out = shade(out, (1.0 - crack * np.clip(1 - w * 6, 0, 1))[..., None])  # cracks between plates
        pit = fbm(n, rng, 10, 2) > 1 - pits * 0.3
        out[pit] *= 0.78
        return np.clip(out + speckle(n, rng, 7)[:, :, None], 0, 255)
    painter.__name__ = name
    return painter


rock_grey = _rock("rock_grey")
rock_dark = _rock("rock_dark", 0.35, 0.6)
regolith = _noisy("regolith", 0.3, 6, 5, 10)
ice_rock = _rock("ice_rock", 0.4, 0.2)


def metal_ore(n, rng):
    """Dark rock run through with bright metal veins."""
    out = rock_dark(n, rng)
    x, y = _xy(n)
    v = np.abs(fbm(n, rng, 3, 4) - 0.5)
    vein = v < 0.025
    out[vein] = (190, 170, 120)
    out[(v >= 0.025) & (v < 0.04)] = (130, 110, 80)
    return out


def _crystal(name, glow):
    def painter(n, rng):
        x, y = _xy(n)
        w = _edges(n, 5, rng)
        facet = (x * 3 + y * 2 + fbm(n, rng, 3, 2) * 2) % 1
        out = shade(_fill(n, C[name]), (0.7 + 0.45 * facet)[..., None])
        out[w < 0.02] = shade(rgb(C[name]), 1.4 if glow else 0.6)[0, 0]
        return np.clip(out, 0, 255)
    painter.__name__ = name
    return painter


crystal = _crystal("crystal", False)
crystal_glow = _crystal("crystal_glow", True)


def frost(n, rng):
    """Rime: white with blue shadows and sparkle."""
    out = shade(_fill(n, C["frost"]), (0.85 + 0.2 * fbm(n, rng, 5, 4))[..., None])
    sparkle = rng.random((n, n)) > 0.985
    out[sparkle] = (255, 255, 255)
    return np.clip(out, 0, 255)


# ---------------------------------------------------------------------------- planets from orbit

def _sea(name):
    def painter(n, rng):
        x, y = _xy(n)
        out = shade(_fill(n, C[name]), (0.88 + 0.2 * fbm(n, rng, 3, 4))[..., None])
        glint = fbm(n, rng, 8, 3, stretch=(1, 3)) > 0.68
        out[glint] = shade(rgb(C[name]), 1.25)[0, 0]
        return np.clip(out, 0, 255)
    painter.__name__ = name
    return painter


def _canopy(name, dots=0.55):
    def painter(n, rng):
        out = shade(_fill(n, C[name]), (0.75 + 0.4 * fbm(n, rng, 6, 4))[..., None])
        crowns = rng.random((n, n))
        crowns = np.maximum(crowns, np.roll(crowns, 1, 1))
        out[crowns > 1 - dots * 0.25] *= 1.15
        out[crowns < dots * 0.2] *= 0.75
        return np.clip(out, 0, 255)
    painter.__name__ = name
    return painter


def _dunes(name):
    def painter(n, rng):
        x, y = _xy(n)
        ripple = np.sin((x * 9 + fbm(n, rng, 3, 3) * 4) * np.pi * 2) * 0.06
        out = shade(_fill(n, C[name]), (0.92 + 0.15 * fbm(n, rng, 4, 4) + ripple)[..., None])
        return np.clip(out + speckle(n, rng, 5)[:, :, None], 0, 255)
    painter.__name__ = name
    return painter


def lava(n, rng):
    """Glowing rivers of lava between dark crusts (unlit)."""
    w = _edges(n, 5, rng)
    heat = np.clip(1 - w * 7, 0, 1) + fbm(n, rng, 4, 3) * 0.4
    out = np.stack([255 * np.clip(heat * 1.2, 0.25, 1), 160 * np.clip(heat - 0.2, 0, 1) + 30,
                    40 * np.clip(heat - 0.6, 0, 1) + 10], -1)
    crust = w > 0.14
    out[crust] = shade(rgb((50, 30, 26)), 1.0)[0, 0]
    return np.clip(out, 0, 255)


def city_grid(n, rng):
    """A world-city from orbit: blocks in a grid, arteries, lit spots."""
    x, y = _xy(n)
    out = shade(_fill(n, C["city_grid"]), (0.75 + 0.4 * rng.random((n, n)))[..., None])
    k = 8
    street = ((x * k) % 1 < 0.1) | ((y * k) % 1 < 0.1)
    out[street] = (60, 62, 70)
    artery = ((x * 2) % 1 < 0.03) | ((y * 2) % 1 < 0.03)
    out[artery] = (210, 190, 140)
    return np.clip(out, 0, 255)


def _bands(name):
    def painter(n, rng):
        x, y = _xy(n)
        swirl = fbm(n, rng, 3, 4, stretch=(1, 4))
        band = np.sin((y * 5 + swirl * 1.5) * np.pi * 2) * 0.1
        out = shade(_fill(n, C[name]), (0.95 + band + 0.1 * swirl)[..., None])
        return np.clip(out, 0, 255)
    painter.__name__ = name
    return painter


def _cloud(name):
    def painter(n, rng):
        f = fbm(n, rng, 3, 5)
        out = shade(_fill(n, C[name]), (0.8 + 0.35 * f)[..., None])
        return np.clip(out, 0, 255)
    painter.__name__ = name
    return painter


def _ring(name):
    def painter(n, rng):
        """Rings across u, solid along v; alpha cuts gaps (cut-out)."""
        x, _ = _xy(n)
        dens = np.zeros(n)
        for _ in range(8):
            c, w = rng.random(), rng.uniform(0.02, 0.15)
            dens += rng.uniform(0.3, 1.0) * np.exp(-((x[0] - c) / w) ** 2)
        dens += 0.3 * np.sin(x[0] * rng.uniform(40, 90)) ** 2
        col = shade(_fill(n, C[name]), (0.8 + 0.3 * dens[None, :] / max(dens.max(), 1e-6))[..., None])
        alpha = np.broadcast_to(np.where(dens > 0.45, 255.0, 0.0)[None, :], (n, n))
        return np.concatenate([np.clip(col, 0, 255), alpha[..., None]], -1)
    painter.__name__ = name
    return painter


# ---------------------------------------------------------------------------- stars

def _star(name):
    def painter(n, rng):
        w = _edges(n, 10, rng)
        c = rgb(C[name])[0, 0]
        hot = c + (255 - c) * 0.35
        out = np.broadcast_to(hot, (n, n, 3)) * (0.82 + 0.3 * np.clip(w * 8, 0, 1))[..., None]
        spots = fbm(n, rng, 3, 3) > 0.74
        out = np.where(spots[..., None], out * 0.7, out)
        return np.clip(out, 0, 255)
    painter.__name__ = name
    return painter


def corona(n, rng):
    """Streaming light round a star (unlit): bright at v = 1, fading to v = 0."""
    x, y = _xy(n)
    streak = 0.6 + 0.4 * fbm(n, rng, 6, 3, stretch=(1, 8))
    out = np.broadcast_to(rgb(C["corona"])[0, 0], (n, n, 3)) * (y ** 1.5 * streak)[..., None]
    return np.clip(out, 0, 255)


# ---------------------------------------------------------------------------- stations and gates

def solar_panel(n, rng):
    """Blue photovoltaic cells in a silver frame."""
    x, y = _xy(n)
    out = shade(_fill(n, C["solar_panel"]), (0.85 + 0.3 * fbm(n, rng, 2, 2))[..., None])
    k = 6
    fx, fy = (x * k) % 1, (y * k) % 1
    out[(fx < 0.06) | (fy < 0.06)] = (180, 186, 196)
    out[((x * k * 4) % 1 < 0.08) & ~((fx < 0.06) | (fy < 0.06))] *= 0.85
    out[(x < 0.02) | (x > 0.98) | (y < 0.02) | (y > 0.98)] = (200, 204, 210)
    return np.clip(out, 0, 255)


def radiator(n, rng):
    """Radiator fins: white panels ribbed with coolant lines."""
    x, y = _xy(n)
    out = shade(_fill(n, C["radiator"]), (0.92 + 0.08 * fbm(n, rng, 3, 2))[..., None])
    out[(x * 10) % 1 < 0.12] = (170, 176, 184)
    out[(y * 2) % 1 < 0.02] = (150, 156, 164)
    return np.clip(out, 0, 255)


def hab_module(n, rng):
    """Habitat plating: panels, rivets, a row of small lit windows."""
    x, y = _xy(n)
    out = shade(_fill(n, C["hab_module"]), (0.93 + 0.08 * fbm(n, rng, 3, 3))[..., None])
    out[((x * 4) % 1 < 0.015) | ((y * 4) % 1 < 0.015)] *= 0.8
    win = (np.abs(y - 0.5) < 0.06) & ((x * 8) % 1 > 0.3) & ((x * 8) % 1 < 0.7)
    out[win] = (255, 226, 150)
    out[(np.abs(y - 0.5) < 0.08) & ~win & ((x * 8) % 1 > 0.22) & ((x * 8) % 1 < 0.78)] = (60, 64, 72)
    return np.clip(out, 0, 255)


def station_windows(n, rng):
    """Rows of lit windows on a dark band (unlit), some dark."""
    x, y = _xy(n)
    out = _fill(n, (24, 26, 32)).astype(float)
    rows, cols = 4, 12
    fx, fy = (x * cols) % 1, (y * rows) % 1
    cell = (np.floor(x * cols) + np.floor(y * rows) * 31).astype(int)
    lit = rng.random(cols * rows * 40)[cell % (cols * rows * 40)] > 0.22
    pane = (fx > 0.2) & (fx < 0.8) & (fy > 0.3) & (fy < 0.75)
    out[pane & lit] = (255, 224, 160)
    out[pane & ~lit] = (40, 46, 60)
    return out


def dock_lights(n, rng):
    """Docking guide lights: chevrons pointing in, on dark (unlit)."""
    x, y = _xy(n)
    out = _fill(n, (30, 32, 36)).astype(float)
    chev = np.abs(((y * 3 + np.abs(x - 0.5) * 2) % 1) - 0.5) < 0.12
    out[chev & (np.abs(x - 0.5) < 0.45)] = (80, 230, 140)
    out[(x < 0.06) | (x > 0.94)] = (255, 170, 40)
    return out


def gate_energy(n, rng):
    """A warp gate's field: a swirl of blue-white light (unlit)."""
    x, y = _xy(n)
    f = fbm(n, rng, 3, 5)
    s = np.sin((x * 3 + y * 2 + f * 3) * np.pi * 2) * 0.5 + 0.5
    out = np.stack([60 + 140 * s, 150 + 90 * f, 255 * np.ones_like(s)], -1)
    return np.clip(out, 0, 255)


def gate_metal(n, rng):
    """A gate's frame: dark segments, seams, a glowing conduit down the middle."""
    x, y = _xy(n)
    out = shade(_fill(n, C["gate_metal"]), (0.85 + 0.2 * fbm(n, rng, 3, 3))[..., None])
    out[(y * 4) % 1 < 0.04] = (30, 32, 40)
    out[np.abs(x - 0.5) < 0.05] = (70, 170, 255)
    out[(np.abs(x - 0.5) >= 0.05) & (np.abs(x - 0.5) < 0.08)] = (40, 44, 56)
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def truss(n, rng):
    """An open lattice truss: square frame and a diagonal (cut-out)."""
    x, y = _xy(n)
    w = 0.09
    bar = (x < w) | (x > 1 - w) | (y < w) | (y > 1 - w) | (np.abs(x - y) < w * 0.8)
    out = shade(_fill(n, C["truss"]), (0.85 + 0.2 * fbm(n, rng, 3, 2))[..., None])
    alpha = np.where(bar, 255.0, 0.0)
    return np.concatenate([np.clip(out, 0, 255), alpha[..., None]], -1)


def orbit_line(n, rng):
    """A thin bright line for drawing orbits (unlit)."""
    return _fill(n, C["orbit_line"]).astype(float)


# ---------------------------------------------------------------------------- on the ground

def alien_skin(n, rng):
    """Organic hide: soft cells with darker veins between them."""
    w = _edges(n, 6, rng)
    out = shade(_fill(n, C["alien_skin"]), (0.75 + 0.35 * np.clip(w * 5, 0, 1) + 0.1 * fbm(n, rng, 4, 3))[..., None])
    return np.clip(out, 0, 255)


def alien_frond(n, rng):
    """Leaf: a rib down the middle (v) and veins slanting off it."""
    x, y = _xy(n)
    rib = np.exp(-((x - 0.5) / 0.03) ** 2)
    veins = (np.sin((y * 10 + np.abs(x - 0.5) * 8) * np.pi * 2) > 0.85) * 0.12
    out = shade(_fill(n, C["alien_frond"]), (0.85 + 0.2 * fbm(n, rng, 3, 3) + rib * 0.4 - veins)[..., None])
    return np.clip(out, 0, 255)


def alien_cap(n, rng):
    """A fungal cap: warm colour with pale spots."""
    out = shade(_fill(n, C["alien_cap"]), (0.85 + 0.25 * fbm(n, rng, 4, 3))[..., None])
    f1, _, _ = worley(n, 5, rng)
    out[f1 < 0.18] = (236, 220, 200)
    return np.clip(out, 0, 255)


def bio_glow(n, rng):
    """Bioluminescence (unlit): bright cells fading at their edges."""
    w = _edges(n, 5, rng)
    out = shade(_fill(n, C["bio_glow"]), (0.55 + 0.5 * np.clip(w * 4, 0, 1))[..., None])
    return np.clip(out, 0, 255)


def pad_concrete(n, rng):
    """Landing-pad slabs: poured panels with seams and scorch."""
    x, y = _xy(n)
    out = shade(_fill(n, C["pad_concrete"]), (0.88 + 0.15 * fbm(n, rng, 4, 4))[..., None])
    seam = ((x % 0.5) < 0.02) | ((y % 0.5) < 0.02)
    out[seam] = shade(rgb(C["pad_concrete"]), 0.6)[0, 0]
    scorch = fbm(n, rng, 2, 3) > 0.62
    out[scorch] = out[scorch] * 0.7
    return np.clip(out + speckle(n, rng, 4)[:, :, None], 0, 255)


def pad_marking(n, rng):
    """Pad paint: a yellow band with black chevrons across it."""
    x, y = _xy(n)
    out = _fill(n, C["pad_marking"]).astype(float)
    chev = ((x + np.abs(y - 0.5)) * 4) % 1 < 0.35
    out[chev] = (34, 34, 36)
    wear = fbm(n, rng, 6, 3) > 0.66
    out[wear] = out[wear] * 0.6 + np.array(C["pad_concrete"]) * 0.4
    return np.clip(out, 0, 255)


def dome_glass(n, rng):
    """Glazing in a triangular frame: tinted panes between struts."""
    x, y = _xy(n)
    strut = ((x % 0.5) < 0.04) | ((y % 0.5) < 0.04) | (np.abs((x + y) % 0.5) < 0.03)
    out = shade(_fill(n, C["dome_glass"]), (0.8 + 0.3 * (1 - y) + 0.08 * fbm(n, rng, 3, 3))[..., None])
    out[strut] = (200, 204, 210)
    return np.clip(out, 0, 255)


PAINTERS = {f.__name__: f for f in (
    rock_grey, rock_dark, regolith, ice_rock, metal_ore, crystal, crystal_glow, frost, lava, city_grid, corona,
    solar_panel, radiator, hab_module, station_windows, dock_lights, gate_energy, gate_metal, truss, orbit_line,
    alien_skin, alien_frond, alien_cap, bio_glow, pad_concrete, pad_marking, dome_glass)}
for _n in ("deep_ocean", "ocean", "toxic_sea", "ice_sea"):
    PAINTERS[_n] = _sea(_n)
for _n in ("forest", "jungle", "grassland", "savanna", "tundra"):
    PAINTERS[_n] = _canopy(_n)
for _n in ("desert", "shore", "rust_dust", "crater_dust", "toxic_land"):
    PAINTERS[_n] = _dunes(_n)
for _n in ("snow", "bare_rock", "basalt"):
    PAINTERS[_n] = _noisy(_n, 0.25, 5, 5, 6)
for _n in ("gas_light", "gas_mid", "gas_dark", "gas_storm", "ice_giant_light", "ice_giant", "ice_giant_dark"):
    PAINTERS[_n] = _bands(_n)
for _n in ("cloud", "ash_cloud", "toxic_cloud"):
    PAINTERS[_n] = _cloud(_n)
for _n in ("ring_dust", "ring_ice"):
    PAINTERS[_n] = _ring(_n)
for _n in ("star_blue", "star_white", "star_yellow", "star_orange", "star_red"):
    PAINTERS[_n] = _star(_n)
