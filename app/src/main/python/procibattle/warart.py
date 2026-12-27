"""The real-time strategy rules' pictures (warfront.py's), drawn for a 2D game: sheets of sprites made from the
warfront kit, the ground of each battlefield, and square icons. Needs numpy.

The view is from the south, SLANT degrees above the ground: a cell PPC pixels wide is PPC * sin(SLANT) tall, and
something h cells up is drawn h * PPC * cos(SLANT) higher (place() does the sum). So buildings stand on their cells.

    img, info = warart.sheet("trooper", team="red")            # every clip, sixteen ways round
    info["rows"]["walk"]                                       # {"row": 1, "frames": 8, "fps": 12, "loop": True}
    x, y, w, h = warart.cell(info, "walk", frame=3, facing=5)  # where in img; info["anchor"] stands on the ground
    ground = warart.ground("rust")                             # {"low", "mid", "high", "cliff", "pool"}: they tile
    warart.icon("bastion", 96, team="blue")

A sheet has a row of facings for each frame of each clip. Facing k looks k * 360 / 16 degrees round from down the
screen towards the right. A game with a graphics card can draw the same sheets itself from clips_of and framing.
"""

import math

import numpy as np

from . import atlas, pngio, registry, render, texgen
from .noise import fbm, mix, palette, rgb, shade, speckle, worley
from .warkinds import BUILDINGS, UNITS

SLANT = 52.0
PPC = 48  # pixels to a cell
FACINGS = 16
LEVEL = 0.9  # how many cells higher each height of the ground is
ROWS = ("idle", "walk", "attack", "work", "surge", "trick", "burrow", "anchor", "anchored", "anchored_attack", "die")
_atlas = {}


def place(x, y, h=0.0, ppc=PPC):
    """Where on a flat picture of the battlefield a place is: cells (x, y) and how many cells up, in pixels."""
    a = math.radians(SLANT)
    return x * ppc, y * ppc * math.sin(a) - h * ppc * math.cos(a)


def _image(team):
    if team not in _atlas:
        _atlas[team] = texgen.atlas_image(layout="front", tile=64, team=team)
    return _atlas[team]


def clips_of(kind):
    """{clip: {"models", "fps", "loop"}} of a unit or a building, in the order of ROWS."""
    a = registry.get("warfront/unit" if kind in UNITS else "warfront/building")
    if kind not in a.variants:
        raise ValueError(f"no such kind: {kind!r}")
    got = a.clips(kind)
    return {k: got[k] for k in ROWS if k in got}


def bounds(models):
    """(radius on the ground, lowest, highest) of some models."""
    r2, lo, hi = 0.0, 1e9, -1e9
    for m in models:
        p = np.array([q for t in m.world_mesh().tris for q in t[:3]])
        r2 = max(r2, float((p[:, 0]**2 + p[:, 2]**2).max()))
        lo, hi = min(lo, float(p[:, 1].min())), max(hi, float(p[:, 1].max()))
    return math.sqrt(r2), lo, hi


def framing(kind, clips=None):
    """(half the width of a sprite in cells, the height its middle is at): a square that holds every frame."""
    clips = clips or clips_of(kind)
    r, lo, hi = bounds([m for c in clips.values() for m in c["models"][::2] + c["models"][-1:]])
    mid = (lo + hi) / 2
    a = math.radians(SLANT)
    return max(r, r * math.sin(a) + (hi - lo) / 2 * math.cos(a)) + 0.06, mid


def sheet(kind, team="blue", ppc=PPC, facings=None, rows=None, supersample=2, outline=True):
    """(image, info) of a unit or a building: a column for each facing (buildings have one), a row for each frame.
    info has "cell" (pixels), "anchor" (the pixel of a cell that stands on the ground), "facings" and "rows"."""
    clips = clips_of(kind)
    if rows is not None:
        missing = [r for r in rows if r not in clips]
        if missing:
            raise ValueError(f"{kind} has no {missing}: it has {list(clips)}")
        clips = {r: clips[r] for r in rows}
    n = facings or (FACINGS if kind in UNITS else 1)
    half, mid = framing(kind, clips)
    size = int(math.ceil(half * ppc)) * 2
    img, info, row = _image(team), {}, 0
    lines = []
    for name, c in clips.items():
        info[name] = {"row": row, "frames": len(c["models"]), "fps": c["fps"], "loop": c["loop"]}
        for m in c["models"]:
            lines.append(
                np.concatenate([
                    render.render(m, img, size, 360.0 - 360.0 * k / n, SLANT, supersample, outline,
                                  (0.0, mid, 0.0), half) for k in range(n)
                ], axis=1))
            row += 1
    up = mid * ppc * math.cos(math.radians(SLANT))
    return np.concatenate(lines), {
        "kind": kind, "cell": size, "anchor": [size // 2, int(round(size / 2 + up))], "facings": n, "ppc": ppc,
        "rows": info
    }


def cell(info, row, frame=0, facing=0):
    """(x, y, w, h) of a frame in its sheet."""
    r, s = info["rows"][row], info["cell"]
    return (facing % info["facings"]) * s, (r["row"] + frame % r["frames"]) * s, s, s


def model_of(kind, seed=0, **params):
    """The model of anything with a picture: a unit, a building, or "node/ore", "doodad/rust", "site/compact"..."""
    if kind in UNITS:
        return registry.build("warfront/unit", kind, seed)
    if kind in BUILDINGS:
        return registry.build("warfront/building", kind, seed)
    asset, variant = kind.split("/")
    return registry.build(f"warfront/{asset}", variant, seed, **params)


def picture(kind, seed=0, team="blue", ppc=PPC, supersample=2, outline=True, **params):
    """(image, anchor) of one thing as it stands on the battlefield, facing down the screen."""
    m = model_of(kind, seed, **params)
    r, lo, hi = bounds([m])
    a = math.radians(SLANT)
    half, mid = max(r, r * math.sin(a) + (hi - lo) / 2 * math.cos(a)) + 0.06, (lo + hi) / 2
    size = int(math.ceil(half * ppc)) * 2
    return render.render(m, _image(team), size, 0.0, SLANT, supersample, outline, (0.0, mid, 0.0), half), \
        [size // 2, int(round(size / 2 + mid * ppc * math.cos(a)))]


def icon(kind, size=64, team="blue", back=(30, 34, 44)):
    """A square picture of a unit or a building for a button or a portrait, on a lit ground."""
    m = model_of(kind)
    img = render.render(m, _image(team), size, 325.0, 24.0 if kind in UNITS else 40.0, 3, True).astype(float)
    yy, xx = (np.mgrid[0:size, 0:size] + 0.5) / size
    ground = rgb(back) * np.clip(1.7 - 1.7 * np.hypot(xx - 0.5, yy - 0.42), 0.45, 1.8)[..., None]
    a = img[..., 3:] / 255.0
    return np.clip(np.concatenate([img[..., :3] * a + ground * (1 - a), np.full((size, size, 1), 255.0)], 2), 0, 255) \
        .astype(np.uint8)


# --------------------------------------------------------------------------- the ground

#  low, mid and high ground, the cliff's face, what fills a pool, and what's strewn about
GROUND = {
    "rust": dict(low=(120, 74, 52), mid=(150, 98, 66), high=(178, 128, 88), cliff=(104, 62, 46), pool=(196, 88, 34),
                 fleck=(206, 164, 116), look="sand"),
    "glacier": dict(low=(128, 146, 164), mid=(172, 188, 202), high=(214, 224, 232), cliff=(92, 116, 142),
                    pool=(28, 66, 98), fleck=(244, 250, 255), look="snow"),
    "verdant": dict(low=(62, 82, 54), mid=(88, 108, 62), high=(122, 132, 78), cliff=(84, 70, 54), pool=(38, 92, 92),
                    fleck=(152, 168, 84), look="moss"),
    "ash": dict(low=(54, 50, 52), mid=(78, 72, 72), high=(106, 98, 94), cliff=(44, 38, 40), pool=(236, 96, 28),
                fleck=(140, 128, 118), look="crust"),
    "deck": dict(low=(70, 78, 88), mid=(98, 106, 114), high=(132, 138, 142), cliff=(56, 62, 70), pool=(8, 10, 20),
                 fleck=(214, 172, 60), look="plates"),
}


def _tiled(n, rng, look, colour, fleck):
    y, x = np.mgrid[0:n, 0:n] / n
    base = np.ones((n, n, 1)) * rgb(colour)
    big, fine = fbm(n, rng, 3, 5), fbm(n, rng, 12, 4)
    out = shade(base, 0.8 + 0.28 * big + 0.12 * fine)
    if look == "plates":
        k = 4
        off = 0.5 * (np.floor(y * k) % 2)
        fx, fy = (x * k + off) % 1.0, (y * k) % 1.0
        out = shade(base,
                    0.92 + 0.12 * ((np.floor(x * k + off) % k * 0.61 + np.floor(y * k) * 0.37) % 1.0) + 0.06 * fine)
        edge = np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy))
        out = shade(out, np.where(edge < 0.02, 0.62, np.where(edge < 0.035, 1.12, 1.0)))
        out = mix(out, rgb((70, 58, 48)), np.clip(fbm(n, rng, 6, 5) - 0.62, 0, 1) * 1.6)
        lines = (np.floor(y * k) == 1) & (np.abs(fy - 0.5) < 0.04) & (fine < 0.6)
        return mix(out, rgb(fleck), lines * 0.55)
    if look in ("sand", "snow"):  # ripples the wind left
        w = 5 if look == "sand" else 3
        r = np.sin(math.tau * (w * y + 2 * np.sin(math.tau * x) * 0.12 + 0.7 * big))
        out = shade(out, 1 + (0.06 if look == "sand" else 0.04) * r)
    if look in ("crust", "moss"):
        f1, f2, _ = worley(n, 9 if look == "crust" else 12, rng)
        out = shade(out, 1 - 0.4 * np.clip(0.12 - (f2 - f1), 0, 1) * 8) if look == "crust" else \
            mix(out, rgb(fleck), np.clip(0.3 - f1, 0, 1) * 1.6 * (big > 0.45))
    f1, _, _ = worley(n, 22, rng)  # pebbles, or tufts, or crusts of snow
    some = np.clip(0.13 - f1, 0, 1) * 7 * (fbm(n, rng, 5, 3) > 0.62)
    out = mix(out, rgb(fleck), np.clip(some, 0, 0.75))
    return shade(out, 1 - 0.35 * np.clip(np.roll(some, (2, 2), (0, 1)) - some, 0, 1))


def _cliff(n, rng, colour, look):
    """A cliff's face, u along it and v down it: it tiles along u."""
    y, x = np.mgrid[0:n, 0:n] / n
    base = np.ones((n, n, 1)) * rgb(colour)
    if look == "plates":
        out = shade(base, 0.8 + 0.35 * (np.abs((x * 8) % 1.0 - 0.5) < 0.4))
        out = shade(out, np.where(np.abs(y - 0.5) < 0.04, 0.6, 1.0))
    else:
        f = fbm(n, rng, 4, 5, stretch=(1, 5))
        beds = np.sin(math.tau * (5 * y + 0.5 * fbm(n, rng, 4, 4)))
        out = shade(base, 0.62 + 0.7 * f + 0.1 * beds)
        f1, f2, _ = worley(n, 7, rng)
        out = shade(out, 1 - 0.5 * np.clip(0.1 - (f2 - f1), 0, 1) * 8)
    return shade(out, 1.2 - 0.6 * y)


def _pool(n, rng, colour, theme):
    f1, f2, _ = worley(n, 6, rng)
    big = fbm(n, rng, 3, 5)
    if theme == "ash":
        crust = np.clip((f2 - f1) * 4, 0, 1)
        return mix(palette(big, [(0.0, (180, 40, 10)), (0.6, colour), (1.0, (255, 210, 110))]), rgb((48, 34, 34)),
                   crust * 0.8)
    if theme == "deck":  # nothing at all, and stars
        out = np.ones((n, n, 1)) * rgb(colour) + 18 * big[..., None]
        return mix(out, rgb((235, 240, 255)), (rng.random((n, n)) > 0.9985) * 1.0)
    out = shade(np.ones((n, n, 1)) * rgb(colour), 0.75 + 0.45 * big)
    line = np.clip(0.1 - (f2 - f1), 0, 1) * 6
    light = tuple(min(255, int(c * 1.2 + 60)) for c in colour)
    return mix(out, rgb(light), line * (0.7 if theme != "glacier" else 0.9))


def ground(theme="rust", n=256, seed=0):
    """{"low", "mid", "high", "cliff", "pool"}: n x n x 3 pictures of a theme's ground that tile. Laid 8 cells wide
    they're at the sprites' scale."""
    if theme not in GROUND:
        raise ValueError(f"theme must be one of {', '.join(GROUND)}")
    g = GROUND[theme]

    def rng(what):
        return np.random.default_rng([seed, *what.encode(), *theme.encode()])

    out = {k: _tiled(n, rng(k), g["look"], g[k], g["fleck"]) for k in ("low", "mid", "high")}
    out["cliff"] = _cliff(n, rng("cliff"), g["cliff"], g["look"])
    out["pool"] = _pool(n, rng("pool"), g["pool"], theme)
    return {k: np.clip(v + speckle(n, rng(k + "."), 3)[..., None], 0, 255).astype(np.uint8) for k, v in out.items()}


def mat(n=256, seed=0):
    """What grows round a skarn's heart, n x n x 4: lay it over the ground. It tiles."""
    rng = np.random.default_rng([seed, 77])
    f1, f2, _ = worley(n, 7, rng)
    big = fbm(n, rng, 4, 5)
    out = shade(np.ones((n, n, 1)) * rgb((70, 58, 54)), 0.7 + 0.6 * big)
    out = mix(out, rgb((40, 128, 110)), np.clip(0.1 - (f2 - f1), 0, 1) * 7)
    out = shade(out, 0.8 + 0.5 * np.clip(f1 * 1.5, 0, 1))
    return np.clip(np.concatenate([out, np.full((n, n, 1), 235.0)], 2), 0, 255).astype(np.uint8)


def battlefield(field, ppc=16, team_names=("blue", "red", "yellow", "purple"), nodes=True, seed=0):
    """A picture of a whole field (warfield.Field) from above with its ore, vents and obstacles: for a map's card."""
    n = field.n
    tex = {k: v.astype(float) for k, v in ground(field.theme, 256, seed).items()}
    a = math.radians(SLANT)
    lift = int(math.ceil(2 * LEVEL * ppc * math.cos(a)))
    w, h = n * ppc, int(n * ppc * math.sin(a)) + lift
    out = np.zeros((h + ppc, w, 3))
    step = ppc * math.sin(a)
    scale = 256 / (8 * ppc)
    for y in range(n):  # from the far edge to the near one, so near things cover far
        for x in range(n):
            wall, hh = field.wall[y][x], field.h[y][x]
            if wall == "edge":
                continue
            top = tex["pool"] if wall == "pool" else tex["low" if hh < 0.5 else "mid" if hh < 1.5 else "high"]
            py = y * step - hh * LEVEL * ppc * math.cos(a) + lift
            y0, y1 = int(py), int(py + step) + 1
            ys, xs = np.mgrid[y0:y1, x * ppc:(x + 1) * ppc]
            u, v = (xs * scale).astype(int) % 256, ((ys - py + y * step) * scale / math.sin(a)).astype(int) % 256
            out[y0:y1, x * ppc:(x + 1) * ppc] = top[v, u] * (0.7 if wall == "cliff" else 1.0)
            south = field.h[y + 1][x] if y + 1 < n and field.wall[y + 1][x] != "edge" else 0.0
            drop = (hh - south) * LEVEL * ppc * math.cos(a)
            if drop > 2:
                d1 = int(py + step + drop) + 1
                ys, xs = np.mgrid[y1 - 1:d1, x * ppc:(x + 1) * ppc]
                v = np.clip((ys - y1 + 1) / max(1.0, d1 - y1) * 255, 0, 255).astype(int)
                out[y1 - 1:d1, x * ppc:(x + 1) * ppc] = tex["cliff"][v, (xs * scale).astype(int) % 256]
    img = np.concatenate([out, np.full(out.shape[:2] + (1, ), 255.0)], 2)

    def put(kind, x, y, **kw):
        pic, (ax, ay) = picture(kind, ppc=ppc, outline=False, **kw)
        px, py = place(x, y, field.h[min(n - 1, int(y))][min(n - 1, int(x))] * LEVEL, ppc)
        x0, y0 = int(px) - ax, int(py) + lift - ay
        if x0 < 0 or y0 < 0 or x0 + pic.shape[1] > w or y0 + pic.shape[0] > img.shape[0]:
            return
        spot = img[y0:y0 + pic.shape[0], x0:x0 + pic.shape[1]]
        k = pic[..., 3:] / 255.0
        spot[..., :3] = spot[..., :3] * (1 - k) + pic[..., :3] * k

    if nodes:
        for y in range(n):
            for x in range(n):
                if field.wall[y][x] == "rock":
                    put(f"doodad/{field.theme}", x + 0.5, y + 0.5, seed=(x * 7 + y * 3) % 5)
        for k in field.nodes:
            kind = "vent" if k["kind"] == "vent" else "ore_rich" if k["rich"] else "ore"
            put(f"node/{kind}", k["x"] + k["w"] / 2, k["y"] + k["h"] / 2, seed=(k["x"] + k["y"]) % 4)
    return np.clip(img, 0, 255).astype(np.uint8)


def export(folder, team="blue", ppc=PPC, kinds=None, facings=None):
    """Writes sheets (kind.png and kind.json), icons and grounds to a folder; returns the names written."""
    import json
    import os
    atlas.parse_colour(team)
    os.makedirs(folder, exist_ok=True)
    out = []

    def write(name, img):
        pngio.write_png(os.path.join(folder, name), img)
        out.append(name)

    for kind in kinds or [*UNITS, *BUILDINGS]:
        img, info = sheet(kind, team, ppc, facings)
        write(f"{kind}.png", img)
        with open(os.path.join(folder, f"{kind}.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, indent=1)
        out.append(f"{kind}.json")
        write(f"icon_{kind}.png", icon(kind, 64, team))
    if kinds is None:
        for theme in GROUND:
            for part, img in ground(theme).items():
                write(f"ground_{theme}_{part}.png", img)
        write("ground_mat.png", mat())
    return out
