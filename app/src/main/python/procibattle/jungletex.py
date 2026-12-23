"""Atlas tiles of the jungle layout (the jungle kit and the swamp kit) that
no other atlas has: pale buttressed kapok bark, a strangler fig's netted
roots, lianas, glossy rainforest leaves, split monstera, banana and palm
fronds, heliconia and bromeliad bracts, orchids, green and dry bamboo, tree
fern and cycad fronds, pitcher plants, a carrion flower and jungle fruit;
the rainforest floor, leaf litter, red laterite and river mud; temple
stone, carved glyph panels, mossy stone and jade; a woven hammock and
mosquito netting; and for the swamp cypress and mangrove bark, hanging
moss, murky water, duckweed, peat, bog, sawgrass, cattail heads, water
hyacinth, algae, shelf fungus, rotten wood, shack boards, rusty corrugated
iron and a will-o'-the-wisp glow; and snake, frog and insect-wing skins.
Needs numpy.

Each painter takes the tile size and a numpy Generator and returns an
n x n x 3 float image (u right, v down). The kits lay their models' UVs on
face by face, so these are patterns that repeat, not pictures.
"""

import numpy as np

from . import atlas
from .naturetex import _foliage, _furrows
from .noise import fbm, mix, palette, rgb, shade, speckle, value_noise_aniso, worley
from .sitetex import _rand
from .urbantex import _fill, _xy

C = atlas.JUNGLE_COLOURS


def _tone(n, rng, colour, low=0.85, high=1.1, period=4, grain=6):
    return shade(_fill(n, colour), low + (high - low) * fbm(n, rng, period, 4)) + speckle(n, rng, grain)[:, :, None]


def _leaf(n, rng, colour, k=2, vein=(170, 200, 110), slits=False, sheen=0.25):
    """Big glossy leaves along v: a pale midrib, side veins and a waxy highlight."""
    x, y = _xy(n)
    fx = (x * k) % 1.0 - 0.5
    out = shade(_fill(n, colour), 0.8 + sheen * np.cos(fx * np.pi * 1.6) + 0.12 * fbm(n, rng, 4, 3))
    side = np.abs(((y * 10 + np.abs(fx) * 3) % 1.0) - 0.5) < 0.04
    out[side] = mix(out[side], rgb(vein)[0, 0], 0.3)
    if slits:
        cut = (((y * 6 + np.abs(fx) * 2.5) % 1.0) < 0.12) & (np.abs(fx) > 0.2)
        out[cut] = rgb((20, 40, 24))[0, 0]
    out[np.abs(fx) < 0.025] = rgb(vein)[0, 0]
    out[np.abs(fx) > 0.47] *= 0.55
    return out + speckle(n, rng, 5)[:, :, None]


def _frond(n, rng, colour, k=3, leaflets=22, mid=(120, 110, 70)):
    """Fronds: a stalk with narrow leaflets slanting off both sides."""
    x, y = _xy(n)
    fx = (x * k) % 1.0 - 0.5
    slant = ((y * leaflets + np.abs(fx) * 7) % 1.0) < 0.6
    out = shade(_fill(n, colour), 0.75 + 0.35 * fbm(n, rng, 4, 3))
    out[~slant] *= 0.55
    out[np.abs(fx) < 0.03] = rgb(mid)[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def _bract(n, rng, colour, tip=(240, 200, 60), cells=6):
    """Waxy flower bracts: bright cells, pale tips, dark edges."""
    f1, f2, ids = worley(n, cells, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, colour), (0.8 + 0.3 * tone) * (1.2 - 0.5 * np.clip(f1, 0, 1)))
    out = mix(out, rgb(tip)[0, 0], np.clip(0.25 - f1, 0, 1) * 2.5)
    out[(f2 - f1) < 0.04] *= 0.5
    return out + speckle(n, rng, 4)[:, :, None]


# --------------------------------------------------------------------------- rainforest trees

def kapok_bark(n, rng):
    """Smooth pale-grey bark with a few lichen blotches and fine rings."""
    _, y = _xy(n)
    out = _tone(n, rng, C["kapok_bark"], 0.85, 1.1, 3, 4)
    ring = np.abs((y * 9 + 0.3 * fbm(n, rng, 3, 3)) % 1.0 - 0.5) < 0.03
    out[ring] *= 0.8
    blot = fbm(n, rng, 5, 3) > 0.68
    out[blot] = mix(out[blot], rgb((170, 180, 140))[0, 0], 0.5)
    return out


def strangler(n, rng):
    """A strangler fig's netted roots: grey-brown strands fused round dark gaps."""
    f1, f2, _ = worley(n, 7, rng, 0.8)
    edge = np.clip((f2 - f1) * 6, 0, 1)
    out = shade(_fill(n, C["strangler"]), 0.6 + 0.6 * (1 - edge) * (0.85 + 0.2 * fbm(n, rng, 4, 3)))
    out[edge > 0.75] = rgb((40, 32, 24))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def liana(n, rng):
    """Twisted woody vine: spiral ridges round it."""
    x, y = _xy(n)
    twist = np.sin((x * 3 + y * 6) * np.pi * 2)
    out = shade(_fill(n, C["liana"]), 0.8 + 0.25 * twist + 0.1 * fbm(n, rng, 4, 3))
    return out + speckle(n, rng, 8)[:, :, None]


def jungle_leaf(n, rng):
    """Dense glossy canopy: dark leaves overlapping with bright wet highlights."""
    return _foliage(n, rng, C["jungle_leaf"], 14, (120, 190, 90))


def monstera(n, rng):
    """Big split leaves: midrib, side veins and slits between them."""
    return _leaf(n, rng, C["monstera"], 2, (140, 190, 100), slits=True)


def banana_leaf(n, rng):
    """Broad bright banana leaf with fine parallel veins and torn edges."""
    x, y = _xy(n)
    out = _leaf(n, rng, C["banana_leaf"], 2, (210, 220, 140), sheen=0.15)
    fx = (x * 2) % 1.0 - 0.5
    tear = (np.abs(fx) > 0.38) & (((y * 14) % 1.0) < 0.15)
    out[tear] = rgb((140, 130, 70))[0, 0]
    return out


def palm_frond(n, rng):
    return _frond(n, rng, C["palm_frond"], 3, 20, (150, 140, 80))


def heliconia(n, rng):
    """Zig-zag red bracts tipped yellow and green."""
    return _bract(n, rng, C["heliconia"], (240, 210, 60))


def bromeliad(n, rng):
    """A rosette's flushed pink-red heart fading to green leaves."""
    x, y = _xy(n)
    r = np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2) * 2
    out = palette(np.clip(r + 0.15 * fbm(n, rng, 4, 3), 0, 1), [(0.0, (230, 70, 110)), (0.45, C["bromeliad"]),
                                                                  (0.7, (110, 120, 60)), (1.0, (60, 110, 50))])
    return out + speckle(n, rng, 5)[:, :, None]


def orchid(n, rng):
    """Orchid petals: pale violet flushed deeper at the throat, with freckles."""
    f1, _, ids = worley(n, 5, rng)
    out = shade(_fill(n, C["orchid"]), 0.85 + 0.3 * np.clip(f1 * 1.6, 0, 1))
    out = mix(out, rgb((140, 40, 120))[0, 0], np.clip(0.2 - f1, 0, 1) * 4)
    dots = (rng.random((n, n)) > 0.97) & (f1 < 0.35)
    out[dots] = rgb((110, 30, 90))[0, 0]
    return out


def _culm(colour, node=(90, 110, 40)):
    def paint(n, rng):
        """Bamboo culm: long fibres, a ridged node every so often."""
        _, y = _xy(n)
        out = shade(_fill(n, colour), 0.85 + 0.2 * fbm(n, rng, 3, 3, stretch=(1, 8)))
        k = (y * 3) % 1.0
        out[np.abs(k - 0.5) < 0.04] = rgb(node)[0, 0]
        out[np.abs(k - 0.45) < 0.015] *= 1.3
        return out + speckle(n, rng, 4)[:, :, None]
    return paint


bamboo = _culm(C["bamboo"])
bamboo_dry = _culm(C["bamboo_dry"], (150, 120, 70))


def tree_fern(n, rng):
    return _frond(n, rng, C["tree_fern"], 4, 28, (90, 80, 50))


def cycad(n, rng):
    """Stiff narrow leaflets, dark and glossy."""
    return _frond(n, rng, C["cycad"], 3, 14, (150, 140, 90))


def pitcher(n, rng):
    """Pitcher plant: green below, red-veined and blotched toward the lip."""
    x, y = _xy(n)
    out = palette(np.clip(1 - y + 0.2 * fbm(n, rng, 3, 3), 0, 1), [(0.0, C["pitcher"]), (0.6, (160, 110, 50)),
                                                                    (1.0, (170, 40, 40))])
    vein = np.abs((x * 10 + 0.4 * fbm(n, rng, 4, 3)) % 1.0 - 0.5) < 0.05
    out[vein] = mix(out[vein], rgb((120, 20, 30))[0, 0], 0.6)
    return out + speckle(n, rng, 5)[:, :, None]


def rafflesia(n, rng):
    """A huge carrion flower: brick red petals covered in pale warts."""
    f1, _, _ = worley(n, 12, rng)
    out = _tone(n, rng, C["rafflesia"], 0.8, 1.1, 4, 5)
    out[f1 < 0.18] = rgb((230, 200, 180))[0, 0]
    return out


def fruit(n, rng):
    """Ripe fruit skins: yellow and orange with a soft bloom and dark spots."""
    t = fbm(n, rng, 3, 3)
    out = palette(t, [(0.0, (200, 110, 30)), (0.6, C["fruit"]), (1.0, (240, 220, 90))])
    out[rng.random((n, n)) > 0.985] = rgb((90, 60, 30))[0, 0]
    return out


# --------------------------------------------------------------------------- ground and ruins

def jungle_floor(n, rng):
    """Dark wet soil, roots, seedlings and a scatter of leaves."""
    out = shade(_fill(n, C["jungle_floor"]), 0.7 + 0.4 * fbm(n, rng, 6, 4))
    f1, _, ids = worley(n, 16, rng, 0.9)
    tone = _rand(ids.astype(float))
    leaf = (f1 < 0.33) & (tone > 0.45)
    cols = palette(tone, [(0.0, (90, 70, 40)), (0.6, (130, 90, 50)), (0.85, (60, 110, 50)), (1.0, (40, 90, 40))])
    out[leaf] = cols[leaf] * (1.1 - 0.6 * f1[leaf])[:, None]
    root = np.abs(value_noise_aniso(n, 2, 12, rng) - 0.5) < 0.02
    out[root] = rgb((110, 84, 60))[0, 0]
    return out + speckle(n, rng, 10)[:, :, None]


def leaf_litter(n, rng):
    """Deep brown and tan fallen leaves, curled and overlapping."""
    f1, f2, ids = worley(n, 12, rng, 0.9)
    tone = _rand(ids.astype(float))
    out = palette(tone, [(0.0, (90, 56, 30)), (0.5, C["leaf_litter"]), (0.85, (170, 130, 70)), (1.0, (110, 90, 50))])
    out = shade(out, 1.15 - 0.5 * np.clip(f1, 0, 1))
    out[(f2 - f1) < 0.04] *= 0.4
    return out + speckle(n, rng, 8)[:, :, None]


def laterite(n, rng):
    """Red tropical clay: rust-red, cracked and pitted."""
    out = _tone(n, rng, C["laterite"], 0.75, 1.15, 5, 10)
    f1, f2, _ = worley(n, 6, rng)
    out[(f2 - f1) < 0.02] *= 0.6
    return out


def river_mud(n, rng):
    """Smooth grey-brown silt with wet sheen and ripples."""
    _, y = _xy(n)
    t = fbm(n, rng, 4, 4)
    out = shade(_fill(n, C["river_mud"]), 0.8 + 0.3 * t + 0.05 * np.sin((y * 12 + t * 3) * np.pi * 2))
    wet = t > 0.62
    out[wet] = mix(out[wet], rgb((140, 140, 130))[0, 0], 0.3)
    return out + speckle(n, rng, 5)[:, :, None]


def _blocks(n, rng, colour, rows=3, cols=2):
    x, y = _xy(n)
    r = np.floor(y * rows)
    u = (x * cols + 0.5 * (r % 2)) % 1.0
    v = (y * rows) % 1.0
    out = shade(_fill(n, colour), 0.8 + 0.25 * fbm(n, rng, 4, 4) + 0.06 * _rand(np.floor(x * cols + 0.5 * (r % 2)) + r * 7))
    joint = (u < 0.03) | (u > 0.97) | (v < 0.04) | (v > 0.96)
    out[joint] *= 0.5
    return out, u, v


def temple_stone(n, rng):
    """Big worn limestone blocks, weathered dark in the joints."""
    out, _, _ = _blocks(n, rng, C["temple_stone"])
    return out + speckle(n, rng, 8)[:, :, None]


def temple_carved(n, rng):
    """Carved panels: invented square glyphs in relief, one to a block."""
    out, u, v = _blocks(n, rng, C["temple_carved"], 2, 2)
    rim = (np.abs(u - 0.5) < 0.38) & (np.abs(v - 0.5) < 0.38) & ~((np.abs(u - 0.5) < 0.33) & (np.abs(v - 0.5) < 0.33))
    out[rim] *= 0.7
    seed = rng.integers(0, 1 << 16)
    x, y = _xy(n)
    cell = np.floor(x * 2) + np.floor(y * 2) * 3 + seed
    gx, gy = np.floor((u - 0.17) / 0.66 * 4), np.floor((v - 0.17) / 0.66 * 4)
    inside = (u > 0.17) & (u < 0.83) & (v > 0.17) & (v < 0.83)
    glyph = inside & (_rand(cell * 31 + gx * 5 + gy * 17) > 0.5)
    out[glyph] *= 0.62
    eye = inside & (np.abs(u - 0.5) < 0.06) & (np.abs(v - 0.4) < 0.06)
    out[eye] *= 1.3
    return out + speckle(n, rng, 6)[:, :, None]


def temple_moss(n, rng):
    """Stone blocks swallowed by moss and creeping roots."""
    out, _, _ = _blocks(n, rng, C["temple_stone"])
    moss = fbm(n, rng, 4, 4) > 0.42
    out[moss] = shade(rgb(C["temple_moss"]), 0.8 + 0.4 * fbm(n, rng, 8, 3)[moss][:, None])[0]
    return out + speckle(n, rng, 10)[:, :, None]


def jade(n, rng):
    """Polished jade: cloudy green with pale veins."""
    t = fbm(n, rng, 3, 5)
    out = palette(t, [(0.0, (30, 100, 70)), (0.5, C["jade"]), (1.0, (170, 220, 190))])
    vein = np.abs(fbm(n, rng, 2, 4) - 0.5) < 0.02
    out[vein] = rgb((210, 240, 220))[0, 0]
    return out


def hammock(n, rng):
    """Woven cotton: a basket weave with coloured bands."""
    x, y = _xy(n)
    weave = ((np.floor(x * 24) + np.floor(y * 24)) % 2) * 0.12
    out = shade(_fill(n, C["hammock"]), 0.85 + weave + 0.05 * fbm(n, rng, 3, 3))
    band = (y * 4 % 1.0)
    out[band < 0.08] = rgb((170, 60, 40))[0, 0]
    out[(band > 0.1) & (band < 0.14)] = rgb((40, 90, 120))[0, 0]
    return out


def mosquito_net(n, rng):
    """Fine pale netting."""
    x, y = _xy(n)
    out = _tone(n, rng, C["mosquito_net"], 0.9, 1.05, 3, 2)
    mesh = ((x * 40) % 1.0 < 0.18) | ((y * 40) % 1.0 < 0.18)
    out[~mesh] *= 0.88
    return out


# --------------------------------------------------------------------------- swamp

def cypress_bark(n, rng):
    """Stringy reddish-grey bark in long shreds."""
    return _furrows(n, rng, C["cypress_bark"], 0.65, 40)


def mangrove_bark(n, rng):
    """Smooth dark bark streaked with tide lines and barnacle grey."""
    _, y = _xy(n)
    out = _tone(n, rng, C["mangrove_bark"], 0.8, 1.1, 3, 6)
    tide = np.abs((y * 3 + 0.2 * fbm(n, rng, 4, 3)) % 1.0 - 0.5) < 0.05
    out[tide] = mix(out[tide], rgb((170, 166, 150))[0, 0], 0.5)
    return out


def spanish_moss(n, rng):
    """Grey-green hanging strands."""
    s = value_noise_aniso(n, 2, 48, rng)
    out = shade(_fill(n, C["spanish_moss"]), 0.6 + 0.6 * s)
    out[s < 0.3] = rgb((60, 64, 52))[0, 0]
    return out + speckle(n, rng, 6)[:, :, None]


def swamp_water(n, rng):
    """Still, murky green-brown water: tannin swirls and a dull sky glint."""
    t = fbm(n, rng, 3, 4)
    out = shade(_fill(n, C["swamp_water"]), 0.75 + 0.4 * t)
    glint = fbm(n, rng, 2, 3, stretch=(1, 4)) > 0.7
    out[glint] = mix(out[glint], rgb((140, 150, 130))[0, 0], 0.4)
    return out + speckle(n, rng, 3)[:, :, None]


def duckweed(n, rng):
    """Tiny floating leaves packed over dark water, a few clear gaps."""
    f1, _, ids = worley(n, 40, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, C["duckweed"]), (0.8 + 0.35 * tone) * (1.15 - 0.6 * np.clip(f1, 0, 1)))
    gap = fbm(n, rng, 3, 3) < 0.36
    out[gap] = rgb((36, 46, 30))[0, 0]
    return out


def peat(n, rng):
    """Dark fibrous peat, wet and crumbly."""
    out = _tone(n, rng, C["peat"], 0.7, 1.2, 6, 12)
    fib = np.abs(value_noise_aniso(n, 6, 24, rng) - 0.5) < 0.03
    out[fib] = rgb((96, 70, 44))[0, 0]
    return out


def bog(n, rng):
    """Squelching bog: mud, moss hummocks and brown pools."""
    t = fbm(n, rng, 4, 4)
    out = shade(_fill(n, C["bog"]), 0.75 + 0.35 * t)
    hum = t > 0.6
    out[hum] = mix(out[hum], rgb((100, 120, 60))[0, 0], 0.7)
    pool = t < 0.3
    out[pool] = mix(out[pool], rgb((50, 46, 34))[0, 0], 0.7)
    return out + speckle(n, rng, 8)[:, :, None]


def sawgrass(n, rng):
    """Tall serrated blades, straw-yellow over green."""
    _, y = _xy(n)
    s = value_noise_aniso(n, 1, 56, rng)
    out = palette(np.clip(1 - y + 0.2 * s, 0, 1), [(0.0, (80, 110, 50)), (0.6, C["sawgrass"]), (1.0, (200, 190, 120))])
    out = shade(out, 0.7 + 0.5 * s)
    return out + speckle(n, rng, 6)[:, :, None]


def cattail(n, rng):
    """The velvety brown seed head: fine fur with a soft sheen."""
    x, _ = _xy(n)
    out = shade(_fill(n, C["cattail"]), 0.85 + 0.2 * np.cos((x - 0.5) * np.pi * 1.4) + 0.1 * fbm(n, rng, 8, 3))
    return out + speckle(n, rng, 10)[:, :, None]


def hyacinth(n, rng):
    """Lilac flower spikes, each bloom with a yellow eye, over glossy leaves."""
    f1, _, ids = worley(n, 9, rng)
    tone = _rand(ids.astype(float))
    out = shade(_fill(n, (60, 110, 50)), 0.8 + 0.3 * tone)
    bloom = f1 < 0.38
    out[bloom] = shade(rgb(C["hyacinth"]), 0.85 + 0.3 * tone[bloom][:, None])[0]
    out[f1 < 0.07] = rgb((240, 210, 60))[0, 0]
    return out


def algae(n, rng):
    """Slimy green scum in swirls."""
    t = fbm(n, rng, 3, 5)
    out = shade(_fill(n, C["algae"]), 0.7 + 0.5 * t)
    out = mix(out, rgb((170, 190, 80))[0, 0], np.clip(t - 0.65, 0, 1) * 2)
    return out + speckle(n, rng, 4)[:, :, None]


def shelf_fungus(n, rng):
    """A bracket's banded top: rings of tan, orange and cream."""
    x, y = _xy(n)
    r = np.sqrt((x - 0.5) ** 2 + (y - 1.0) ** 2) * 2 + 0.1 * fbm(n, rng, 4, 3)
    band = (r * 6) % 1.0
    out = palette(band, [(0.0, (230, 210, 170)), (0.4, C["shelf_fungus"]), (0.75, (170, 90, 40)), (1.0, (230, 210, 170))])
    return out + speckle(n, rng, 5)[:, :, None]


def rotten_wood(n, rng):
    """Soft punky wood: cracked into blocks, damp and mossy in places."""
    f1, f2, _ = worley(n, 8, rng)
    out = shade(_fill(n, C["rotten_wood"]), 0.7 + 0.35 * fbm(n, rng, 4, 4, stretch=(1, 4)))
    out[(f2 - f1) < 0.03] = rgb((40, 30, 24))[0, 0]
    moss = fbm(n, rng, 5, 3) > 0.66
    out[moss] = mix(out[moss], rgb((80, 110, 50))[0, 0], 0.6)
    return out + speckle(n, rng, 8)[:, :, None]


def shack_boards(n, rng):
    """Weathered grey boards with dark gaps, nail heads and water stains."""
    x, y = _xy(n)
    k = 5
    board = np.floor(x * k)
    out = shade(_fill(n, C["shack_boards"]), 0.78 + 0.2 * fbm(n, rng, 4, 3, stretch=(6, 1)) + 0.1 * _rand(board))
    out[(x * k % 1.0) < 0.05] = rgb((40, 36, 30))[0, 0]
    nail = ((x * k % 1.0 - 0.5) ** 2 + ((y * 2) % 1.0 - 0.1) ** 2) < 0.002
    out[nail] = rgb((90, 60, 40))[0, 0]
    stain = fbm(n, rng, 3, 3) > 0.7
    out[stain] *= 0.8
    return out


def corrugated_rust(n, rng):
    """Corrugated iron rusted orange-brown with grey left in the ridges."""
    x, _ = _xy(n)
    ridge = np.cos(x * 12 * np.pi * 2)
    t = fbm(n, rng, 4, 4)
    out = palette(np.clip(t + 0.15 * ridge, 0, 1), [(0.0, (110, 110, 106)), (0.4, C["corrugated_rust"]),
                                                     (0.8, (110, 60, 36)), (1.0, (160, 100, 50))])
    out = shade(out, 0.85 + 0.2 * ridge)
    return out + speckle(n, rng, 8)[:, :, None]


def wisp(n, rng):
    """A ghostly glow: bright pale core fading to sea green."""
    x, y = _xy(n)
    r = np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2) * 2
    return palette(np.clip(r + 0.2 * fbm(n, rng, 3, 3), 0, 1), [(0.0, (250, 255, 250)), (0.5, C["wisp"]),
                                                                  (1.0, (60, 160, 140))])


# --------------------------------------------------------------------------- small animals

def snake_green(n, rng):
    """Green scales with a paler diamond chain down the back."""
    x, y = _xy(n)
    f1, f2, _ = worley(n, 20, rng)
    out = shade(_fill(n, C["snake_green"]), 0.85 + 0.25 * np.clip(f1 * 2, 0, 1))
    out[(f2 - f1) < 0.05] *= 0.6
    diamond = (np.abs(x - 0.5) + np.abs((y * 4) % 1.0 - 0.5)) < 0.3
    out[diamond] = mix(out[diamond], rgb((200, 220, 120))[0, 0], 0.5)
    return out


def snake_banded(n, rng):
    """Warning bands round the body: red, black and pale yellow."""
    _, y = _xy(n)
    b = (y * 4) % 1.0
    out = _fill(n, C["snake_banded"])
    out[(b > 0.45) & (b < 0.7)] = rgb((24, 22, 20))[0, 0]
    out[((b > 0.38) & (b < 0.45)) | ((b > 0.7) & (b < 0.77))] = rgb((240, 220, 120))[0, 0]
    f1, f2, _ = worley(n, 20, rng)
    out[(f2 - f1) < 0.04] *= 0.7
    return out


def frog_green(n, rng):
    """Smooth bright green skin, pale underneath, a few dark freckles."""
    out = _tone(n, rng, C["frog_green"], 0.9, 1.15, 3, 3)
    out[rng.random((n, n)) > 0.99] = rgb((40, 70, 30))[0, 0]
    return out


def frog_poison(n, rng):
    """Vivid blue with black blotches."""
    f1, _, _ = worley(n, 7, rng)
    out = _tone(n, rng, C["frog_poison"], 0.9, 1.15, 3, 3)
    out[f1 < 0.22] = rgb((16, 16, 20))[0, 0]
    return out


def dragonfly_wing(n, rng):
    """Clear veined wing with a rainbow sheen."""
    f1, f2, _ = worley(n, 10, rng)
    x, y = _xy(n)
    out = palette((x + y + 0.3 * fbm(n, rng, 3, 3)) % 1.0, [(0.0, C["dragonfly_wing"]), (0.4, (210, 200, 240)),
                                                              (0.7, (200, 240, 210)), (1.0, C["dragonfly_wing"])])
    out[(f2 - f1) < 0.03] = rgb((50, 50, 50))[0, 0]
    return out


def butterfly_wing(n, rng):
    """Shimmering blue wing with a black rim and a row of pale spots."""
    x, y = _xy(n)
    r = np.sqrt((x - 0.2) ** 2 + (y - 0.5) ** 2)
    out = shade(_fill(n, C["butterfly_wing"]), 1.2 - 0.6 * np.clip(r, 0, 1) + 0.1 * fbm(n, rng, 3, 3))
    rim = r > 0.7
    out[rim] = rgb((20, 20, 26))[0, 0]
    spot = rim & ((((y * 6) % 1.0 - 0.5) ** 2 + (r - 0.78) ** 2 * 30) < 0.03)
    out[spot] = rgb((240, 230, 200))[0, 0]
    return out


PAINTERS = {k: v for k, v in globals().items() if k in C}
