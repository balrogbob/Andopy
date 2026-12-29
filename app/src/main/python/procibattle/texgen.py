"""Procedural textures: the unit atlas and tileable world textures.

Needs numpy. Every texture here tiles seamlessly (the noise is periodic), and
every function takes a seed, so the same arguments always give the same image.

    atlas_image(scheme="desert", team="red", tile=128)    -> HxWx3 uint8
    world_texture("grass", size=256, seed=1)               -> HxWx3 uint8
    normal_map(height)                                     -> HxWx3 uint8
"""

import numpy as np

from . import atlas

from .noise import (blur, fbm, finish, mix, palette, rgb, rng_for, shade, speckle, stretch,  # noqa: F401
                    value_noise, value_noise_aniso, warp, worley)

_rng = rng_for
_speckle = speckle
_value_noise_aniso = value_noise_aniso

# --------------------------------------------------------------------------- atlas tiles

def _tile_paint(n, sch, rng, style):
    camo = [rgb(c) for c in sch["camo"]]
    if style == "digital" or (style == "auto" and len(camo) >= 4 and sch is atlas.SCHEMES["urban"]):
        block = max(4, n // 16)
        small = n // block
        out = np.broadcast_to(camo[0], (n, n, 3)).copy()
        for i, col in enumerate(camo[1:]):
            m = stretch(fbm(small, rng, 2, 3)) > 0.6
            m = np.kron(m, np.ones((block, block))).astype(bool)
            out[m] = col[0, 0]
    elif len(camo) <= 2:  # near-flat paint (navy grey)
        out = mix(camo[0], camo[-1], fbm(n, rng, 2, 4))
    else:  # blotches: thresholded, domain-warped noise layers
        out = np.broadcast_to(camo[0], (n, n, 3)).copy()
        for i, col in enumerate(camo[1:]):
            f = stretch(fbm(n, rng, 3, 4))
            f = warp(f, fbm(n, rng, 4, 2), fbm(n, rng, 4, 2), n * 0.25)
            m = f > 0.58 + 0.02 * i
            out[m] = col[0, 0]
    grime = fbm(n, rng, 4, 5)
    out = shade(out, 0.9 + 0.18 * grime)
    return out + _speckle(n, rng, 8)[:, :, None]


def _tile_panel(n, sch, rng):
    base = rgb(sch["panel"])
    out = shade(np.broadcast_to(base, (n, n, 3)).copy(), 0.92 + 0.14 * fbm(n, rng, 4, 4))
    plates = 2
    step = n // plates
    yy, xx = np.mgrid[0:n, 0:n]
    # brick-offset plates with dark seams and light bevels
    off = ((yy // step) % 2) * (step // 2)
    lx = (xx + off) % step
    ly = yy % step
    seam = (lx < 2) | (ly < 2)
    bevel = ((lx >= 2) & (lx < 4)) | ((ly >= 2) & (ly < 4))
    out[bevel] *= 1.15
    out[seam] *= 0.55
    # rivets along the plate edges
    rivet = ((ly - 7) ** 2 + ((lx % (step // 4)) - step // 8) ** 2 <= 4)
    out[rivet] *= 1.3
    return out + _speckle(n, rng, 6)[:, :, None]


def _tile_team(n, team, rng):
    base = rgb(team)
    out = shade(np.broadcast_to(base, (n, n, 3)).copy(), 0.88 + 0.2 * fbm(n, rng, 3, 4))
    wear = fbm(n, rng, 8, 3) > 0.74
    out[wear] = out[wear] * 0.6 + 50
    return out + _speckle(n, rng, 6)[:, :, None]


def _tile_metal(n, rng, colour, brushed=True):
    f = fbm(n, rng, 2, 5, stretch=(1, 16) if brushed else (1, 1))
    out = shade(np.broadcast_to(rgb(colour), (n, n, 3)).copy(), 0.8 + 0.4 * f)
    return out + _speckle(n, rng, 10)[:, :, None]


def _tile_tread(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    links = 8
    period = n // links
    lx = xx % period
    out = np.broadcast_to(rgb(atlas.FIXED_COLOURS["tread"]), (n, n, 3)).copy()
    gap = lx < period // 5
    grouser = (lx > period * 0.45) & (lx < period * 0.65)
    pin = (np.abs(yy - n // 2) < n // 10) & gap
    out[gap] *= 0.35
    out[grouser] *= 1.35
    out[pin] = rgb((120, 118, 112))[0, 0]
    out = shade(out, 0.85 + 0.25 * fbm(n, rng, 4, 4))
    return out + _speckle(n, rng, 10)[:, :, None]


def _tile_rubber(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    out = np.broadcast_to(rgb(atlas.FIXED_COLOURS["rubber"]), (n, n, 3)).copy()
    chevron = ((xx + np.abs(yy - n // 2) // 2) % (n // 8)) < 3
    out[chevron] *= 0.55
    return shade(out, 0.9 + 0.2 * fbm(n, rng, 6, 3)) + _speckle(n, rng, 6)[:, :, None]


def _tile_glass(n, rng):
    yy, xx = np.mgrid[0:n, 0:n] / n
    out = palette(yy, [(0.0, (150, 200, 230)), (0.55, (70, 120, 165)), (1.0, (30, 55, 85))])
    streak = np.abs((xx + yy * 0.8) % 1.0 - 0.35) < 0.06
    out[streak] = out[streak] * 0.5 + 120
    return out + _speckle(n, rng, 4)[:, :, None]


def _tile_deck(n, rng):
    """Planks run down the tile (along v), so they run along a ship's length."""
    planks = 8
    w = n // planks
    yy, xx = np.mgrid[0:n, 0:n]
    idx = xx // w
    shade_per_plank = rng.uniform(0.8, 1.1, planks)[idx % planks]
    grain = _value_noise_aniso(n, 32, 2, rng) * 0.6 + fbm(n, rng, 4, 3) * 0.4
    out = shade(np.broadcast_to(rgb(atlas.FIXED_COLOURS["deck"]), (n, n, 3)).copy(), shade_per_plank * (0.8 + 0.35 * grain))
    out[(xx % w) == 0] *= 0.45
    ends = ((yy + (idx * 37) % n) % (n // 2)) == 0
    out[ends] *= 0.55
    return out + _speckle(n, rng, 6)[:, :, None]


def _tile_hull_low(n, rng):
    out = shade(np.broadcast_to(rgb(atlas.FIXED_COLOURS["hull_low"]), (n, n, 3)).copy(), 0.85 + 0.25 * fbm(n, rng, 3, 5))
    algae = fbm(n, rng, 6, 3) > 0.68
    out[algae] = out[algae] * 0.6 + rgb((30, 50, 20))[0, 0] * 0.4
    return out + _speckle(n, rng, 8)[:, :, None]


def _tile_cloth(n, colour, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    weave = ((xx + yy) % 4 < 2) * 0.06 - 0.03
    out = shade(np.broadcast_to(rgb(colour), (n, n, 3)).copy(), 0.9 + 0.15 * fbm(n, rng, 4, 4) + weave)
    folds = fbm(n, rng, 3, 2, stretch=(4, 1))
    return shade(out, 0.88 + 0.2 * folds) + _speckle(n, rng, 6)[:, :, None]


def _tile_skin(n, colour, rng):
    return shade(np.broadcast_to(rgb(colour), (n, n, 3)).copy(), 0.92 + 0.12 * fbm(n, rng, 3, 4)) \
        + _speckle(n, rng, 4)[:, :, None]


def _tile_leather(n, rng):
    f1, _, _ = worley(n, 12, rng)
    out = shade(np.broadcast_to(rgb(atlas.FIXED_COLOURS["leather"]), (n, n, 3)).copy(),
                0.75 + 0.3 * np.clip(f1, 0, 1) + 0.15 * fbm(n, rng, 4, 3))
    return out + _speckle(n, rng, 6)[:, :, None]


def _tile_glow(n, rng):
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n - 0.5
    d = np.sqrt(xx ** 2 + yy ** 2) * 2
    return palette(d, [(0.0, (255, 252, 230)), (0.45, (255, 214, 110)), (1.0, (240, 140, 40))])


def _tile_insignia(n, paint_tile, team, rng):
    """Team roundel over the paint, framed by a white ring (reads well from above)."""
    yy, xx = (np.mgrid[0:n, 0:n] + 0.5) / n - 0.5
    d = np.sqrt(xx ** 2 + yy ** 2) * 2
    out = paint_tile.copy()
    t = rgb(team)
    white = rgb((235, 235, 230))
    dark = rgb((25, 25, 28))
    out[d < 0.92] = dark[0, 0]
    out[d < 0.84] = white[0, 0]
    out[d < 0.68] = t[0, 0]
    # five-point star: the ray at angle a (within one point) meets the edge
    # from the outer vertex P to the inner vertex Q at distance cross(P, Q-P) / cross(dir, Q-P)
    ang = np.arctan2(xx, -yy)
    k = 2 * np.pi / 5
    a = np.abs(np.mod(ang + k / 2, k) - k / 2)
    r_out, r_in = 0.46, 0.19
    px, py = r_out, 0.0
    qx, qy = r_in * np.cos(k / 2), r_in * np.sin(k / 2)
    ex, ey = qx - px, qy - py
    edge = (px * ey - py * ex) / (np.cos(a) * ey - np.sin(a) * ex)
    out[d < edge] = white[0, 0]
    return shade(out, 0.94 + 0.1 * fbm(n, rng, 4, 3))


def _tile_grille(n, rng):
    yy, xx = np.mgrid[0:n, 0:n]
    out = np.broadcast_to(rgb(atlas.FIXED_COLOURS["grille"]), (n, n, 3)).copy()
    slat = (yy % (n // 10)) < (n // 20)
    out[slat] *= 2.0
    frame = (xx < 4) | (xx >= n - 4) | (yy < 4) | (yy >= n - 4)
    out[frame] = rgb((90, 92, 94))[0, 0]
    return out + _speckle(n, rng, 6)[:, :, None]


def atlas_tiles(scheme="woodland", team="blue", tile=128, seed=0, skin=None, camo_style="auto"):
    """Every atlas tile as a dict name -> tile x tile x 3 float array (tile >= 32)."""
    if tile < 32:
        raise ValueError("atlas tiles must be at least 32 pixels")
    sch = atlas.scheme(scheme)
    team_rgb = atlas.parse_colour(team)
    skin_rgb = atlas.parse_colour(skin) if skin is not None else atlas.FIXED_COLOURS["skin"]
    r = lambda name: _rng("atlas", scheme, seed, name)  # noqa: E731 - independent stream per tile
    t = {}
    t["paint"] = _tile_paint(tile, sch, r("paint"), camo_style)
    t["panel"] = _tile_panel(tile, sch, r("panel"))
    t["team"] = _tile_team(tile, team_rgb, r("team"))
    t["metal"] = _tile_metal(tile, r("metal"), atlas.FIXED_COLOURS["metal"])
    t["gunmetal"] = _tile_metal(tile, r("gunmetal"), atlas.FIXED_COLOURS["gunmetal"], brushed=False)
    t["tread"] = _tile_tread(tile, r("tread"))
    t["rubber"] = _tile_rubber(tile, r("rubber"))
    t["glass"] = _tile_glass(tile, r("glass"))
    t["deck"] = _tile_deck(tile, r("deck"))
    t["hull_low"] = _tile_hull_low(tile, r("hull_low"))
    t["skin"] = _tile_skin(tile, skin_rgb, r("skin"))
    t["cloth"] = _tile_cloth(tile, sch["cloth"], r("cloth"))
    t["leather"] = _tile_leather(tile, r("leather"))
    t["glow"] = _tile_glow(tile, r("glow"))
    t["insignia"] = _tile_insignia(tile, t["paint"], team_rgb, r("insignia"))
    t["grille"] = _tile_grille(tile, r("grille"))
    from . import structtex
    t.update(structtex.structure_tiles(tile, sch, r, lambda name, n, rng: WORLD_TEXTURES[name](n, rng)[0]))
    return t


def painter_for(name):
    """The painter (n, rng) -> n x n x 3 float tile of a material of the non-rts layouts, or None."""
    from . import beasttex, cybertex, dungeontex, folktex, kittex, moderntex, naturetex, peopletex, sitetex, towntex
    from . import alientex, emergencytex, malltex, megatex, schooltex, shiptex, spacetex, sportstex, tombtex, urbantex
    from . import (arcadetex, cavetex, frosttex, garagetex, hangartex, heritagetex, jungletex, leisuretex,
                   pantrytex, pennanttex, railtex, salvagetex, seatex, tabletex, uplandtex, embertex, pagodatex,
                   bazaartex, workstex, civictex, pettex, cockpittex, farmtex, undertex, fronttex)
    painter = (kittex.PAINTERS.get(name) or urbantex.PAINTERS.get(name) or sitetex.PAINTERS.get(name)
               or towntex.PAINTERS.get(name) or naturetex.PAINTERS.get(name) or cybertex.PAINTERS.get(name)
               or folktex.PAINTERS.get(name) or dungeontex.PAINTERS.get(name) or beasttex.PAINTERS.get(name)
               or peopletex.PAINTERS.get(name)
               or moderntex.PAINTERS.get(name) or megatex.PAINTERS.get(name)
               or tombtex.PAINTERS.get(name) or malltex.PAINTERS.get(name)
               or schooltex.PAINTERS.get(name) or sportstex.PAINTERS.get(name)
               or emergencytex.PAINTERS.get(name) or shiptex.PAINTERS.get(name) or spacetex.PAINTERS.get(name)
               or alientex.PAINTERS.get(name) or tabletex.PAINTERS.get(name)
               or seatex.PAINTERS.get(name) or frosttex.PAINTERS.get(name)
               or railtex.PAINTERS.get(name) or jungletex.PAINTERS.get(name) or cavetex.PAINTERS.get(name)
               or salvagetex.PAINTERS.get(name)
               or heritagetex.PAINTERS.get(name) or pennanttex.PAINTERS.get(name)
               or arcadetex.PAINTERS.get(name) or leisuretex.PAINTERS.get(name)
               or pantrytex.PAINTERS.get(name) or garagetex.PAINTERS.get(name)
               or hangartex.PAINTERS.get(name) or uplandtex.PAINTERS.get(name)
               or embertex.PAINTERS.get(name) or pagodatex.PAINTERS.get(name)
               or bazaartex.PAINTERS.get(name) or workstex.PAINTERS.get(name)
               or civictex.PAINTERS.get(name) or pettex.PAINTERS.get(name)
               or cockpittex.PAINTERS.get(name) or farmtex.PAINTERS.get(name)
               or undertex.PAINTERS.get(name) or fronttex.PAINTERS.get(name))
    return painter


def layout_tiles(layout="rts", scheme="woodland", team="blue", tile=128, seed=0, skin=None, camo_style="auto"):
    """Every tile of an atlas layout as a dict name -> tile x tile x 3 float array."""
    lay = atlas.layout(layout)
    if lay.name == "rts":
        return atlas_tiles(scheme, team, tile, seed, skin, camo_style)
    from . import fronttex
    shared = atlas_tiles(scheme, team, tile, seed, skin, camo_style)
    out = {}
    for name in lay.slots:
        painter = painter_for(name)
        if name in fronttex.TEAMED:                     # (the tiles that take the side's colour)
            out[name] = fronttex.TEAMED[name](tile, _rng("atlas", lay.name, seed, name), atlas.parse_colour(team))
        elif painter is not None:
            out[name] = painter(tile, _rng("atlas", lay.name, seed, name))
        elif name in shared:
            out[name] = shared[name]
        else:
            raise ValueError(f"no painter for material {name!r} of layout {lay.name!r}")
    return out


def flatten_tile(img, graphic=False, levels=4):
    """The flat style: a plain colour, or for a design (sign, window, stripes)
    its few main colours with the noise and speckle removed."""
    if not graphic:
        return np.broadcast_to(img.reshape(-1, 3).mean(0), img.shape).copy()
    n = img.shape[0]
    px = img.reshape(-1, 3)
    # k-means on a subsample, seeded from luminance quantiles (deterministic)
    lum = px @ np.array([0.3, 0.59, 0.11])
    order = np.argsort(lum)
    centres = px[order[np.linspace(0, len(px) - 1, levels).astype(int)]].astype(float)
    sample = px[:: max(1, len(px) // 4096)]
    for _ in range(8):
        lab = np.argmin(((sample[:, None, :] - centres[None]) ** 2).sum(-1), 1)
        for k in range(levels):
            if (lab == k).any():
                centres[k] = sample[lab == k].mean(0)
    # merge centres that are nearly the same colour (noise, not design)
    keep = []
    for c in centres:
        if all(np.abs(c - k).max() > 28 for k in keep):
            keep.append(c)
    centres = np.array(keep)
    lab = np.argmin(((px[:, None, :] - centres[None]) ** 2).sum(-1), 1).reshape(n, n)
    # remove isolated specks (a pixel whose 8 neighbours nearly all disagree),
    # which keeps one-pixel lines such as small text
    votes = np.zeros((len(centres), n, n))
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            shifted = np.roll(np.roll(lab, dy, 0), dx, 1)
            for k in range(len(centres)):
                votes[k] += shifted == k
    lab = np.where(votes.max(0) >= 8, votes.argmax(0), lab)
    return centres[lab]


def clay_tile(img, base=176.0, relief=0.45):
    """The clay style: one light grey for every material, keeping a faint
    version of the texture's detail (panel lines, bricks, bolts) as relief."""
    lum = img[..., :3] @ np.array([0.3, 0.59, 0.11])
    grey = np.clip(base + (lum - lum.mean()) * relief, 0, 255)
    return np.repeat(grey[..., None], 3, -1)


def atlas_image(scheme="woodland", team="blue", tile=128, seed=0, skin=None, camo_style="auto", layout="rts",
                style="textured"):
    """A full atlas as an RGB uint8 array, ready for pngio.write_png.

    layout: "rts" (8x8 tiles, the default) or another registered layout such as
    "urban" (8x16). style: "textured" (the default), "flat", which fills each
    material with one colour and keeps designs (signs, windows) as crisp
    shapes, or "clay", one light grey with a faint relief of the detail (for
    kitbashing and blockouts). Reserved (unused) slots are left mid-grey.

    Layouts with cutout materials (chain-link, netting) give an RGBA image:
    those tiles' painters return an alpha channel, and every other pixel is
    opaque. The colour under transparent pixels is the tile's own colour, so
    filtering and mipmaps do not bleed dark fringes."""
    if style not in ("textured", "flat", "clay"):
        raise ValueError("style must be 'textured', 'flat' or 'clay'")
    lay = atlas.layout(layout)
    if hasattr(lay, "paint"):                          # a model of one's own (made.py) paints its own
        return lay.paint(tile, style)
    tiles = layout_tiles(lay, scheme, team, tile, seed, skin, camo_style)
    w, h = lay.image_size(tile)
    out = np.full((h, w, 4 if lay.cutout else 3), 128.0)
    if lay.cutout:
        out[..., 3] = 255.0
    for name, img in tiles.items():
        alpha = img[..., 3] if img.shape[-1] == 4 else None
        img = img[..., :3]
        if style == "flat":
            img = flatten_tile(img, name in lay.graphic)
        elif style == "clay":
            img = clay_tile(img)
        c, r = lay.cell(name)
        out[r * tile:(r + 1) * tile, c * tile:(c + 1) * tile, :3] = img
        if alpha is not None and lay.cutout:
            out[r * tile:(r + 1) * tile, c * tile:(c + 1) * tile, 3] = alpha
    return finish(out)


# --------------------------------------------------------------------------- world textures

def _grass(n, rng):
    base = fbm(n, rng, 4, 5)
    blades = rng.random((n, n))
    blades = np.maximum(blades, np.roll(blades, 1, 0) * 0.9)
    t = base * 0.6 + blades * 0.4
    col = palette(t, [(0.0, (44, 74, 28)), (0.45, (72, 112, 40)), (0.8, (104, 146, 56)), (1.0, (150, 172, 80))])
    dry = fbm(n, rng, 3, 3) > 0.66
    col[dry] = col[dry] * 0.7 + rgb((150, 140, 80))[0, 0] * 0.3
    return col, t


def _dirt(n, rng):
    t = fbm(n, rng, 4, 6)
    f1, _, _ = worley(n, 24, rng)
    pebbles = np.clip(1 - f1 * 3.5, 0, 1)
    col = palette(t, [(0.0, (74, 52, 34)), (0.5, (110, 80, 52)), (1.0, (146, 112, 76))])
    col = mix(col, rgb((150, 136, 120)), pebbles * 0.6)
    return col + _speckle(n, rng, 12)[:, :, None], t * 0.7 + pebbles * 0.3


def _sand(n, rng):
    t = fbm(n, rng, 3, 5)
    yy, xx = np.mgrid[0:n, 0:n]
    ripples = np.sin((yy + fbm(n, rng, 2, 3) * n * 0.25) * 2 * np.pi * 10 / n) * 0.5 + 0.5
    h = t * 0.6 + ripples * 0.4
    col = palette(h, [(0.0, (186, 160, 110)), (0.6, (216, 192, 140)), (1.0, (236, 218, 172))])
    return col + _speckle(n, rng, 14)[:, :, None], h


def _rock(n, rng):
    f1, f2, cell = worley(n, 7, rng)
    cracks = np.clip((f2 - f1) * 4, 0, 1)
    t = fbm(n, rng, 4, 6)
    tone = (cell % 7) / 7.0
    h = t * 0.5 + cracks * 0.4 + tone * 0.1
    col = palette(t * 0.7 + tone * 0.3, [(0.0, (88, 86, 84)), (0.5, (124, 120, 114)), (1.0, (160, 156, 148))])
    col = shade(col, 0.35 + 0.65 * cracks)
    return col + _speckle(n, rng, 10)[:, :, None], h


def _snow(n, rng):
    t = fbm(n, rng, 3, 5)
    col = palette(t, [(0.0, (196, 208, 224)), (0.6, (232, 238, 246)), (1.0, (252, 252, 255))])
    sparkle = rng.random((n, n)) > 0.995
    col[sparkle] = 255
    return col, t


def _water(n, rng):
    f1, f2, _ = worley(n, 8, rng)
    caustic = np.clip(1 - (f2 - f1) * 3, 0, 1) ** 3
    t = fbm(n, rng, 2, 4)
    col = palette(t, [(0.0, (18, 52, 92)), (0.5, (28, 82, 128)), (1.0, (40, 110, 150))])
    col = col + caustic[:, :, None] * rgb((70, 110, 120))
    return col, t * 0.5 + caustic * 0.5


def _mud(n, rng):
    t = fbm(n, rng, 3, 6)
    f1, _, _ = worley(n, 6, rng)
    puddle = np.clip((0.35 - f1) * 6, 0, 1) * (fbm(n, rng, 2, 3) > 0.45)
    col = palette(t, [(0.0, (52, 40, 28)), (0.6, (82, 64, 44)), (1.0, (110, 88, 62))])
    col = mix(col, rgb((60, 58, 50)), puddle * 0.7)
    return col + _speckle(n, rng, 8)[:, :, None], t * (1 - puddle * 0.8)


def _asphalt(n, rng):
    t = fbm(n, rng, 8, 4)
    col = palette(t, [(0.0, (42, 42, 44)), (1.0, (78, 78, 80))])
    grit = rng.random((n, n))
    col[grit > 0.97] += 50
    col[grit < 0.03] -= 20
    return col, t


def _cobble(n, rng):
    f1, f2, cell = worley(n, 8, rng, jitter=0.6)
    edge = np.clip((f2 - f1) * 5, 0, 1)
    stone = edge > 0.18
    tone = ((cell * 2654435761) % 1000) / 1000.0
    col = palette(tone * 0.6 + fbm(n, rng, 6, 3) * 0.4,
                  [(0.0, (96, 92, 86)), (0.5, (132, 126, 116)), (1.0, (162, 154, 140))])
    col = shade(col, 0.6 + 0.4 * np.sqrt(edge))
    col[~stone] = rgb((58, 52, 44))[0, 0]
    return col + _speckle(n, rng, 10)[:, :, None], np.where(stone, np.sqrt(edge), 0.0)


def _concrete(n, rng):
    t = fbm(n, rng, 4, 6)
    col = palette(t, [(0.0, (132, 132, 128)), (1.0, (176, 174, 168))])
    yy, xx = np.mgrid[0:n, 0:n]
    joint = ((xx + n // 4) % (n // 2) < 2) | ((yy + n // 4) % (n // 2) < 2)
    col[joint] *= 0.6
    stains = fbm(n, rng, 2, 3) > 0.62
    col[stains] *= 0.85
    return col + _speckle(n, rng, 12)[:, :, None], np.where(joint, 0.0, t)


def _forest(n, rng):
    t = fbm(n, rng, 4, 5)
    col = palette(t, [(0.0, (48, 38, 24)), (0.5, (78, 60, 36)), (1.0, (96, 84, 46))])
    for _ in range(3):  # scattered leaves and needles
        leaf = rng.random((n, n)) > 0.94
        leaf = leaf | np.roll(leaf, 1, 1)
        tint = rgb(rng.choice([(120, 84, 34), (150, 110, 40), (70, 90, 36)]))
        col[leaf] = tint[0, 0] * rng.uniform(0.7, 1.1)
    moss = fbm(n, rng, 3, 3) > 0.62
    col[moss] = col[moss] * 0.5 + rgb((54, 88, 34))[0, 0] * 0.5
    return col, t


def _gravel(n, rng):
    f1, f2, cell = worley(n, 20, rng)
    stone = (f2 - f1) > 0.12
    tone = ((cell * 40503) % 997) / 997.0
    col = palette(tone, [(0.0, (90, 86, 80)), (0.5, (140, 134, 124)), (1.0, (180, 172, 160))])
    col = shade(col, 0.6 + 0.5 * np.clip(1 - f1, 0, 1))
    col[~stone] = rgb((60, 54, 46))[0, 0]
    return col, np.where(stone, 1 - f1, 0.0)


def _lava(n, rng):
    f1, f2, _ = worley(n, 6, rng)
    cracks = np.clip(1 - (f2 - f1) * 5, 0, 1) ** 2
    t = fbm(n, rng, 3, 5)
    crust = palette(t, [(0.0, (30, 24, 22)), (1.0, (70, 56, 48))])
    hot = palette(cracks, [(0.0, (120, 20, 0)), (0.6, (240, 110, 10)), (1.0, (255, 230, 120))])
    return mix(crust, hot, cracks), 1 - cracks


def _ice(n, rng):
    f1, f2, _ = worley(n, 5, rng)
    cracks = np.clip((f2 - f1) * 8, 0, 1)
    t = fbm(n, rng, 3, 4)
    col = palette(t, [(0.0, (150, 190, 214)), (1.0, (214, 236, 246))])
    col = shade(col, 0.75 + 0.25 * cracks)
    return col, t * 0.3 + cracks * 0.7


WORLD_TEXTURES = {
    "grass": _grass, "dirt": _dirt, "sand": _sand, "rock": _rock, "snow": _snow, "water": _water,
    "mud": _mud, "asphalt": _asphalt, "cobble": _cobble, "concrete": _concrete, "forest": _forest,
    "gravel": _gravel, "lava": _lava, "ice": _ice,
}


def world_texture(name, size=256, seed=0, with_height=False):
    """Seamless world texture. with_height=True also returns its height field (for normal_map)."""
    try:
        fn = WORLD_TEXTURES[name]
    except KeyError:
        raise ValueError(f"unknown world texture {name!r}: use one of {sorted(WORLD_TEXTURES)}") from None
    col, height = fn(size, _rng("world", name, seed))
    col = finish(col)
    return (col, height) if with_height else col


def normal_map(height, strength=4.0):
    """Tangent-space normal map (OpenGL convention, +Y up) from a height field."""
    h = blur(height, 1)
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.stack([-dx, dy, np.ones_like(h)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return finish((n * 0.5 + 0.5) * 255)


def terrain_blend(heightmap, size=None, seed=0, layers=None):
    """Paint a terrain colour map from a heightmap in [0, 1] (water, sand,
    grass, rock, snow by height). Returns a uint8 RGB image the size of the
    heightmap; the layer textures repeat every `tile` pixels."""
    h = np.asarray(heightmap, dtype=float)
    hh, ww = h.shape
    layers = layers or [(0.0, "water"), (0.30, "sand"), (0.36, "grass"), (0.62, "rock"), (0.82, "snow")]
    tile = size or 128
    out = np.zeros((hh, ww, 3))
    weight_total = np.zeros((hh, ww))
    noise = value_noise(max(hh, ww), 8, _rng("blend", seed))[:hh, :ww] * 0.04
    for i, (start, name) in enumerate(layers):
        end = layers[i + 1][0] if i + 1 < len(layers) else 1.01
        tex = world_texture(name, tile, seed).astype(float)
        reps = (hh // tile + 1, ww // tile + 1, 1)
        tex = np.tile(tex, reps)[:hh, :ww]
        hv = h + noise
        w = np.clip(np.minimum(hv - start + 0.03, end - hv + 0.03) / 0.03, 0, 1)
        out += tex * w[:, :, None]
        weight_total += w
    return finish(out / np.maximum(weight_total, 1e-6)[:, :, None])
