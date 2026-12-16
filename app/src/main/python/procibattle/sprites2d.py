"""2D sprites of the work and factory packs: every state a 2D game needs, as rows of one sprite sheet.

A 3D game builds a rock, a crop or a belt with the parameter it needs at the moment (stage="cracked",
shape="left"); a 2D game needs them all drawn ahead of time. sprite_clips(asset, variant) gives an
asset's animation clips (idle, work, walk...) plus one row per state, named for it:

    work/rock      idle (whole), cracked, rubble
    work/herb      idle (grown), picked
    work/crop      idle (ripe), seed, sprout, young, grown, wilted
    work/field     idle (dry), wet
    work/animal    its clips, then young_idle, young_walk (and shorn, shorn_walk for the sheep)
    work/station   idle, work, unlit (stations that burn fuel)
    factory/belt   idle, work (the belt running), left, work_left, right, work_right (corners fed
                   from the left or right)
    factory/rail   idle (straight), corner (joining the tile's south edge to its east edge)
    factory/cart   idle, work (rolling), half, work_half, full, work_full (its load)
    factory/machine idle, work, unlit (the furnace)

sheet() renders them with procibattle.views at a fixed scale: four map rotations (r0, r90, r180,
r270, clockwise) for pieces on a grid, eight directions for animals, one for the side view. info
gets "states": {row name: the params it was built with}. The export command's bundles use these for
the work and factory kits (python -m procibattle export --target pygame --kits work,factory), and
write the work icons (work.icon_sheet) beside them.

    from procibattle import sprites2d, texgen
    clips = sprites2d.sprite_clips(registry.get("factory/belt"), "belt")
    img, info = sprites2d.sheet("factory/belt", "belt", "topdown", ppm=32)
    info["animations"]["work_left"]   # {"row", "frames", "fps", "loop"}
    sprites2d.sheet("factory/cart", "cart", rows=["idle", "half", "full"], directions=[("r0", 0)])

A factory tile is 1 m: for top-down sprites T pixels to the tile use ppm = T (views.topdown_ppm is
for 4 m map cells).
"""

from . import views

# asset id -> [(param, [(value, row label)], clips to keep for that state or None for the still)]
STATES = {
    "work/rock": [("stage", [("cracked", "cracked"), ("rubble", "rubble")], None)],
    "work/herb": [("picked", [(True, "picked")], None)],
    "work/crop": [("stage", [(s, s) for s in ("seed", "sprout", "young", "grown", "wilted")], None)],
    "work/field": [("wet", [(True, "wet")], None)],
    "work/animal": [("young", [(True, "young")], ("idle", "walk"))],
    "work/station": [("lit", [(False, "unlit")], None)],
    "factory/belt": [("shape", [("left", "left"), ("right", "right")], ("idle", "work"))],
    "factory/rail": [("shape", [("corner", "corner")], None)],
    "factory/cart": [("load", [(0.5, "half"), (1.0, "full")], ("idle", "work"))],
    "factory/machine": [("lit", [(False, "unlit")], None)],
}
SHORN = {"work/animal": ("woolback_sheep",)}      # variants that can be shorn
FIRES = {"work/station": ("smelter", "forge", "oven", "alembic"), "factory/machine": ("furnace",)}


def _still(model):
    return {"models": [model], "fps": 1, "loop": False}


def states_for(asset, variant):
    """[(param, [(value, label)], keep)] for an asset and variant (what its sheet shows beyond its clips)."""
    out = list(STATES.get(asset.id, []))
    if asset.id in SHORN and variant in SHORN[asset.id]:
        out.append(("shorn", [(True, "shorn")], ("idle", "walk")))
    if asset.id in FIRES:
        out = [s for s in out if s[0] != "lit" or variant in FIRES[asset.id]]
    return out


def sprite_clips(asset, variant=None, seed=0):
    """An asset's clips plus a row (or rows) per state, for a 2D sheet: {name: {"models", "fps", "loop"}},
    and {name: params} saying how each was built."""
    variant = variant or asset.variants[0]
    clips = dict(asset.clips(variant, seed))
    params = {name: {} for name in clips}
    for param, values, keep in states_for(asset, variant):
        for value, label in values:
            kw = {param: value}
            if keep is None:
                clips[label] = _still(asset.build(variant, seed, **kw))
                params[label] = kw
                continue
            more = asset.clips(variant, seed, **kw)
            for name in keep:
                if name not in more:
                    continue
                row = label if name == "idle" else f"{name}_{label}"
                clips[row] = more[name] if name != "idle" else _still(more[name]["models"][0])
                params[row] = kw
    return clips, params


def directions(asset, view):
    """The columns of an asset's sheet: eight directions for animals, four map rotations for pieces on a
    grid (and the props, rocks and stations), the one side for the side view."""
    if view == "side":
        return views.directions_for(view, static="creature" not in asset.tags)
    if "creature" in asset.tags:
        return views.directions_for(view)
    base = {"iso": 45.0, "topdown": 0.0, "rts": 0.0}.get(view, 0.0)
    return [(f"r{a}", base + a) for a in (0, 90, 180, 270)]


_columns = directions      # sheet() has a parameter of that name


def sheet(asset, variant=None, view="topdown", ppm=32.0, seed=0, atlas_image=None, shadow="auto", rows=None,
          directions=None, **kw):
    """Renders sprite_clips into one sheet with views.sheet: (RGBA image, info); info["states"] gives
    each row's params. asset: a registry Asset or its id. shadow "auto": under everything but side.
    rows: only these clips and states (names, in that order); directions: [(name, azimuth)] in place of
    the usual columns (a game that turns a sprite itself needs only [("r0", 0)])."""
    from . import registry, texgen
    if isinstance(asset, str):
        asset = registry.get(asset)
    variant = variant or asset.variants[0]
    if atlas_image is None:
        atlas_image = texgen.atlas_image("woodland", "blue", 64, layout=asset.layout)
    if shadow == "auto":
        shadow = "under" if view != "side" else None
    clips, params = sprite_clips(asset, variant, seed)
    if rows is not None:
        missing = [r for r in rows if r not in clips]
        if missing:
            raise ValueError(f"{asset.id} {variant} has no rows {missing}: it has {sorted(clips)}")
        clips, params = {r: clips[r] for r in rows}, {r: params[r] for r in rows}
    cols = directions if directions is not None else _columns(asset, view)
    img, info = views.sheet(clips, atlas_image, view, ppm, directions=cols, shadow=shadow, **kw)
    info["states"] = params
    info["asset"], info["variant"] = asset.id, variant
    return img, info


def icons(size=32):
    """The work icons (every skill, resource and tool) on one sheet: (image, {name: [x, y, w, h]})."""
    from . import work
    img, where = work.icon_sheet(size)
    return img, {k: list(v) for k, v in where.items()}
