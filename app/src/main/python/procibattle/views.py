"""Camera presets and fixed-scale sprite sheets for 2D games. Needs numpy.

Views:
    side     elevation 0, facing right ("e") and left ("w"): side-scrollers and platformers
    iso      elevation 30 degrees, which makes ground tiles exactly 2:1 diamonds
    topdown  straight down
    rts      the classic 35 degree tilt
    oblique  40 degrees, for sprites over square top-down tiles (2D role-playing games, procibattle.jrpg)

Unlike render.sprite_sheet (which fills each cell), these sheets use a fixed
scale in pixels per metre, so every unit, building and tile is to scale, and
each sheet records its anchor: the pixel where the model's ground origin
(feet, hull centre, building footprint centre) lands. Place a sprite by putting
its anchor on the unit's ground position.

    from procibattle import anim, views
    img, info = views.sheet(anim.clips("soldier", "rifle"), atlas, "side", ppm=32)

Matching tiles: a map cell is 4 m, so for top-down tiles of T pixels use
ppm = T / 4, and for iso tiles T pixels wide use ppm = views.iso_ppm(T).
"""

import math

import numpy as np

from .render import model_arrays, render

VIEWS = {
    "side": {"elevation": 0.0, "directions": [("e", 270.0), ("w", 90.0)], "static": [("e", 270.0)]},
    "iso": {"elevation": 30.0, "directions": 8, "static": [("se", 45.0)]},
    "topdown": {"elevation": 90.0, "directions": 8, "static": [("n", 0.0)]},
    "rts": {"elevation": 35.0, "directions": 8, "static": [("s", 0.0)]},
    "oblique": {"elevation": 40.0, "directions": 4, "static": [("s", 0.0)]},
}
DIRECTION_NAMES_8 = ["s", "sw", "w", "nw", "n", "ne", "e", "se"]  # azimuth 0, 45, ... (screen directions)
CELL_M = 4.0


def iso_ppm(tile_width):
    """Pixels per metre at which a 4 m map cell becomes an iso diamond `tile_width` pixels wide."""
    return tile_width / (CELL_M * math.sqrt(2))


def topdown_ppm(tile):
    return tile / CELL_M


def directions_for(view, count=None, static=False):
    """[(name, azimuth)] for a view. static=True: the single view used for
    buildings and props (iso buildings sit square on the diamond grid)."""
    v = VIEWS[view]
    if static:
        return list(v["static"])
    d = v["directions"] if count is None else count
    if isinstance(d, list):
        return list(d)
    if d == 8:
        return [(DIRECTION_NAMES_8[i], i * 45.0) for i in range(8)]
    return [(f"d{i}", i * 360.0 / d) for i in range(d)]


def _view(azimuth, elevation):
    a, e = math.radians(azimuth), math.radians(elevation)
    ca, sa, ce, se = math.cos(a), math.sin(a), math.cos(e), math.sin(e)
    ry = np.array([[ca, 0, -sa], [0, 1, 0], [sa, 0, ca]])
    rx = np.array([[1, 0, 0], [0, ce, -se], [0, se, ce]])
    return rx @ ry


def without_parts(model, names):
    """A copy of the model with the named parts (and their children) removed."""
    from .mesh import Model

    drop = set(names)
    changed = True
    while changed:
        changed = False
        for n, p in model.parts.items():
            if p.parent in drop and n not in drop:
                drop.add(n)
                changed = True
    out = Model(model.name, model.meta)
    for n, p in model.parts.items():
        if n not in drop:
            out.add(n, p.mesh, p.offset, p.rot, p.parent if p.parent not in drop else None)
    return out


def only_parts(model, names):
    """A copy keeping only the named parts and their children, placed where they were."""
    from .mesh import Mesh, Model

    keep = set(names)
    changed = True
    while changed:
        changed = False
        for n, p in model.parts.items():
            if p.parent in keep and n not in keep:
                keep.add(n)
                changed = True
    out = Model(model.name, model.meta)
    out.add("_root", Mesh())
    for n, p in model.parts.items():
        if n in keep:
            if p.parent in keep:
                out.add(n, p.mesh, p.offset, p.rot, p.parent)
            else:  # bake the ancestors' transform into a fixed offset part
                out.add(n, p.mesh, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), "_root")
                out.parts[n].fixed_world = model.world_matrix(n)
    return out


def _arrays(model):
    """model_arrays, honouring parts whose world matrix was baked by only_parts()."""
    from .mesh import Mesh, Model

    if not any(getattr(p, "fixed_world", None) for p in model.parts.values()):
        return model_arrays(model)
    flat = Model(model.name, model.meta)
    world = Mesh()
    for n, p in model.parts.items():
        m = getattr(p, "fixed_world", None) or model.world_matrix(n)
        world.merge(p.mesh, m)
    flat.add("all", world)
    return model_arrays(flat)


def sheet(clips, atlas_image, view="side", ppm=32.0, directions=None, static=None, shadow=None,
          outline=True, supersample=3, pad=2, clip_names=None, shadow_light=None):
    """Render clips (dict name -> {"models", "fps", "loop"}, see anim.clips) into
    one sheet: one row per frame (clips one after another), one column per direction.

    Returns (RGBA image, info). info holds cell size, anchor, ppm, view, the
    columns (direction name and azimuth) and, per animation, its first row,
    frame count, fps and looping. static=True uses the view's single static
    direction (buildings, props); by default it is chosen from the first model's kind.
    shadow_light: the light direction in view space (render.SHADOW_LIGHT by default); a larger y
    makes shorter shadows.
    """
    names = clip_names or list(clips)
    frames = [(n, i, m) for n in names for i, m in enumerate(clips[n]["models"])]
    if not frames:
        raise ValueError("no frames to render")
    first = frames[0][2]
    if static is None:
        static = first.meta.get("kind") in ("building", "prop") or "footprint_tiles" in first.meta
    cols = directions_for(view, directions, static) if not isinstance(directions, list) else directions
    elev = VIEWS[view]["elevation"]

    # common framing: everything rendered around the ground origin at a fixed scale
    arrays = [_arrays(m) for _, _, m in frames]
    pts = np.concatenate([a[0].reshape(-1, 3) for a in arrays])
    reach = float(np.sqrt((pts ** 2).sum(1)).max())
    if shadow:
        reach *= 1.6
    S = int(math.ceil(reach * ppm)) * 2 + 8
    if S > 1600:  # huge cells (cranes, towers): 2x supersampling is plenty and much faster
        supersample = min(supersample, 2)
    radius = (S / 2 - 2) / ppm  # render(): pixels per metre = (size/2 - 2) / radius
    cells = []
    for arr in arrays:
        extra = {"shadow_light": shadow_light} if shadow_light is not None else {}
        row = [render(arr, atlas_image, S, az, elev, supersample, outline, centre=(0.0, 0.0, 0.0), radius=radius,
                      shadow=shadow, ground_y=0.0 if shadow else None, **extra) for _, az in cols]
        cells.append(row)

    # crop every cell to the union of what was drawn, so cells stay aligned
    alpha = np.zeros((S, S), bool)
    for row in cells:
        for c in row:
            alpha |= c[:, :, 3] > 0
    ys, xs = np.nonzero(alpha)
    y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, S)
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad + 1, S)
    h, w = y1 - y0, x1 - x0
    img = np.zeros((h * len(cells), w * len(cols), 4), np.uint8)
    for r, row in enumerate(cells):
        for c, cell in enumerate(row):
            img[r * h:(r + 1) * h, c * w:(c + 1) * w] = cell[y0:y1, x0:x1]

    animations, row = {}, 0
    for n in names:
        k = len(clips[n]["models"])
        animations[n] = {"row": row, "frames": k, "fps": clips[n]["fps"], "loop": clips[n]["loop"]}
        row += k
    info = {
        "view": view, "elevation": elev, "ppm": ppm, "cell": [int(w), int(h)],
        "anchor": [float(S / 2 - x0), float(S / 2 - y0)],
        "columns": [{"direction": d, "azimuth": az} for d, az in cols],
        "rows": len(cells), "animations": animations,
        "kind": first.meta.get("kind"), "name": first.name,
    }
    if "footprint_tiles" in first.meta:
        info["footprint_tiles"] = first.meta["footprint_tiles"]
    return img, info


def turret_sheets(clips, atlas_image, view="topdown", ppm=8.0, directions=16, **kw):
    """For top-down and iso RTS games that turn turrets independently: a hull
    sheet (no turret) and a turret sheet (turret and gun only), sharing one
    cell size and anchor, so the engine draws the turret frame for its own
    angle over the hull frame. Returns ((hull_img, hull_info), (turret_img, turret_info))."""
    hull = {n: dict(c, models=[without_parts(m, ["turret"]) for m in c["models"]]) for n, c in clips.items()}
    tur = {n: dict(c, models=[only_parts(m, ["turret"]) for m in c["models"]]) for n, c in clips.items()}
    _, frame = sheet(clips, atlas_image, view, ppm, directions, **kw)  # the whole vehicle sets the window
    out = []
    for part_clips in (hull, tur):
        img, info = sheet(part_clips, atlas_image, view, ppm, directions, **kw)
        out.append(_reframe(img, info, frame))
    return out[0], out[1]


def _reframe(img, info, frame):
    """Move each cell of a sheet into a larger window (frame's cell size and anchor)."""
    fw, fh = frame["cell"]
    w, h = info["cell"]
    dx = int(round(frame["anchor"][0] - info["anchor"][0]))
    dy = int(round(frame["anchor"][1] - info["anchor"][1]))
    rows, cols = info["rows"], len(info["columns"])
    out = np.zeros((rows * fh, cols * fw, 4), np.uint8)
    for r in range(rows):
        for c in range(cols):
            cell = img[r * h:(r + 1) * h, c * w:(c + 1) * w]
            y0, x0 = max(dy, 0), max(dx, 0)
            y1, x1 = min(dy + h, fh), min(dx + w, fw)
            if y1 > y0 and x1 > x0:
                out[r * fh + y0:r * fh + y1, c * fw + x0:c * fw + x1] = cell[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
    return out, dict(info, cell=[fw, fh], anchor=list(frame["anchor"]))
