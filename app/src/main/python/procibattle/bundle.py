"""Engine-ready asset bundles: python -m procibattle export --target <name>.

Targets and what each one writes (under <out>/<target>/):

  gltf       3D: models/*.gltf (+ .bin/.png, node animation) and
             models/skinned/*.glb (skeletal animation)   any glTF engine
  godot      3D models/*.glb (animations -> AnimationPlayer), 2D sprite sheets
             with SpriteFrames .tres, TileSets .tres, maps (.json + .tmx),
             procibattle_map.gd loader, sfx; paths are res://<folder>/...
  raylib     3D models/*.glb (skinned, so raylib plays the animations), sheets
             and tilesets with C headers, maps as C headers + .json, sfx,
             raylib_demo.py (pyray) to start from
  pygame     sheets + .json, tilesets, maps (.json + .tmx for pytmx), sfx,
             procibattle_pygame.py (loader) and pygame_demo.py
  tiled      tilesets (.tsx with Wang autotile sets) and maps (.tmx)
  phaser     TexturePacker JSON sheets, Tiled JSON maps (.tmj, tileset embedded)
  libgdx     libGDX .atlas sheets, Tiled .tmx maps and .tsx tilesets
  sheets     every sheet / tileset / map format at once (generic 2D)

2D sprites come in the views asked for (default side, iso and topdown) at a
scale matching the tiles: top-down tiles of T px use T/4 px per metre, iso
tiles T px wide use T/(4*sqrt 2), side view uses --side-ppm. The work and
factory kits' sheets have a row per state as well as their clips (rocks
cracked and broken, crops growing, belt corners running, carts loaded:
procibattle.sprites2d), and their bundles get icons/work_icons.png (+ .json).
"""

import os
import shutil

import json

from . import export, pngio, sprites2d, views

# assets that move get no static collision shapes in the Godot bundle
MOVING = {"unit", "vehicle", "character", "infantry", "creature"}

TARGETS = {
    "gltf": {"models": ("gltf", "skinned"), "sheets": [], "tilesets": [], "maps": [], "views": []},
    "godot": {"models": ("glb",), "colliders": True, "sheets": ["godot", "json"], "tilesets": ["godot", "json"],
              "maps": ["json", "tiled"], "extras": ["procibattle_map.gd"], "audio": True, "res": True},
    "raylib": {"models": ("skinned",), "sheets": ["raylib", "json"], "tilesets": ["raylib", "json"],
               "maps": ["raylib", "json"], "extras": ["raylib_demo.py"], "audio": True},
    "pygame": {"models": (), "sheets": ["json"], "tilesets": ["json", "tiled"], "maps": ["json", "tiled"],
               "extras": ["procibattle_pygame.py", "pygame_demo.py"], "audio": True},
    "tiled": {"models": (), "sheets": [], "tilesets": ["tiled"], "maps": ["tiled"], "views": ["iso", "topdown"]},
    "phaser": {"models": (), "sheets": ["texturepacker"], "tilesets": ["json"], "maps": ["tmj"]},
    "libgdx": {"models": (), "sheets": ["libgdx"], "tilesets": ["tiled"], "maps": ["tiled"]},
    "sheets": {"models": (), "sheets": list(export.SHEET_FORMATS), "tilesets": list(export.TILESET_FORMATS),
               "maps": list(export.MAP_FORMATS)},
}
UNIT_KINDS = ["soldier", "tank", "plane", "boat"]  # the rts kit's units
ENGINE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine")


def _log(msg):
    print(msg, flush=True)


def _rotations(view):
    """Four map rotations of a modular piece: r0 as built, then 90 degrees clockwise each."""
    base = {"iso": 45.0, "topdown": 0.0, "rts": 0.0}.get(view, 0.0)
    return [(f"r{a}", base + a) for a in (0, 90, 180, 270)]


def build(target, out, views_=("side", "iso", "topdown"), kinds=None, seed=0, scheme="woodland", team="blue",
          topdown_tile=64, iso_tile=96, side_ppm=32.0, map_size=64, map_style="temperate", players=2,
          atlas_tile=64, audio=None, variants=None, turrets=True, cache=None, kits=("rts",), style="textured",
          terrain_maps=None):
    """Write one target's bundle; returns its folder.

    kits: which kits to include ("rts", "roads", "city"...; see registry.kits()).
    kinds: only these assets (by name, e.g. tank, road, sign), variants: only
    these variants. style: "textured" or "flat" atlases. terrain_maps: write the
    terrain tilesets and a map (default: when the rts kit is included).
    Pass the same `cache` dict to several calls (as build_many does) to render
    each sprite sheet only once. RTS files keep their flat names
    (models/tank_heavy.glb); other kits go in a sub-folder per kit
    (models/roads/road_corner.glb)."""
    from . import registry, texgen

    if target not in TARGETS:
        raise ValueError(f"unknown target {target!r}: use one of {sorted(TARGETS)}")
    cfg = TARGETS[target]
    cache_ = {} if cache is None else cache
    root = os.path.join(out, target)
    os.makedirs(root, exist_ok=True)
    kits = [kits] if isinstance(kits, str) else list(kits)
    vlist = [v for v in views_ if not cfg.get("views") or v in cfg["views"]]
    folder_name = os.path.basename(os.path.normpath(root))
    items = [(a, v) for a in registry.assets(kit=kits, names=kinds) for v in a.variants
             if not variants or v in variants]
    if kinds:
        unknown = set(kinds) - {a.name for a, _ in items} - {a.id for a, _ in items}
        if unknown and not variants:
            raise ValueError(f"unknown kinds {sorted(unknown)} in kits {kits}")

    atlases = {}

    def atlas_for(asset):
        key = "navy" if asset.kit == "rts" and asset.name == "boat" else asset.layout
        if key not in atlases:
            if key == "navy":
                atlases[key] = texgen.atlas_image("navy", team, atlas_tile, style=style)
            elif key == "rts":
                atlases[key] = texgen.atlas_image(scheme, team, atlas_tile, style=style)
            else:
                atlases[key] = texgen.atlas_image(scheme, team, atlas_tile, layout=key, style=style)
        return atlases[key]

    def sub(folder, asset):
        return folder if asset.kit == "rts" else os.path.join(folder, asset.kit)

    # ------------------------------------------------------------- 3D models
    if cfg["models"]:
        from . import gltf
        pngs = {}
        mroot = os.path.join(root, "models")
        for asset, v in items:
            clips = asset.clips(v, seed)
            base = clips["idle"]["models"][0]
            at = atlas_for(asset)
            png = pngs.setdefault(id(at), pngio.encode_png(at))
            mdir = sub(mroot, asset)
            os.makedirs(mdir, exist_ok=True)
            stem = f"{asset.name}_{v}"
            if "glb" in cfg["models"]:
                gltf.export(base, os.path.join(mdir, f"{stem}.glb"), png, clips=clips,
                            godot_colliders=bool(cfg.get("colliders")) and not asset.tags & MOVING)
            if "gltf" in cfg["models"]:
                gltf.export(base, os.path.join(mdir, f"{stem}.gltf"), png, clips=clips)
            if "skinned" in cfg["models"]:
                sdir = mdir if cfg["models"] == ("skinned",) else os.path.join(mdir, "skinned")
                os.makedirs(sdir, exist_ok=True)
                gltf.export(base, os.path.join(sdir, f"{stem}.glb"), png, clips=clips, skinned=True)
            ext = ".gltf" if cfg["models"] == ("gltf", "skinned") else ".glb"
            for cname, clip in clips.items():  # construction stages / ruins change the mesh: one file each
                if clip.get("rigid", True):
                    continue
                for i, m in enumerate(clip["models"]):
                    suffix = f"{cname}{i}" if len(clip["models"]) > 1 else cname
                    gltf.export(m, os.path.join(mdir, f"{stem}_{suffix}{ext}"), png)
        _log(f"  {len(items)} models -> {mroot}")

    res_root = "res://"

    def res_dir(*parts):
        return "/".join((folder_name,) + parts) if cfg.get("res") else None

    # ------------------------------------------------------------- 2D sheets
    if cfg["sheets"]:
        for view in vlist:
            if view == "side":
                ppm = side_ppm
            elif view == "iso":
                ppm = views.iso_ppm(iso_tile)
            else:
                ppm = views.topdown_ppm(topdown_tile)
            count = 0
            for asset, v in items:
                kind = asset.name
                rts = asset.kit == "rts"
                if view == "side" and ((rts and kind in ("building", "prop")) or asset.tags & {"tile", "building"}):
                    continue  # side-scroller scenery and floor tiles are better drawn for the game
                sdir = sub(os.path.join(root, "sprites", view), asset)
                key = (asset.id, v, view, ppm, seed, scheme, team, atlas_tile, style)
                names = [f"{kind}_{v}"]
                if turrets and rts and kind == "tank" and view in ("topdown", "iso"):
                    names += [f"{kind}_{v}_hull", f"{kind}_{v}_turret"]
                if key in cache_:
                    sheets_ = cache_[key]
                elif asset.id in sprites2d.STATES:   # work and factory: every state, as rows
                    sheets_ = [sprites2d.sheet(asset, v, view, ppm, seed, atlas_for(asset))]
                else:
                    clips = asset.clips(v, seed)
                    at = atlas_for(asset)
                    shadow = "under" if view != "side" and not (rts and kind == "plane") else None
                    if rts:
                        sheets_ = [views.sheet(clips, at, view, ppm, shadow=shadow)]
                    else:  # modular pieces and street props: four map rotations (one side view)
                        dirs = views.directions_for(view, static=True) if view == "side" else _rotations(view)
                        sheets_ = [views.sheet(clips, at, view, ppm, directions=dirs, shadow=shadow)]
                    if len(names) > 1:
                        sheets_ += list(views.turret_sheets({"idle": clips["idle"]}, at, view, ppm, 16))
                rel = os.path.relpath(sdir, root).replace(os.sep, "/").split("/")
                for name, (img, info) in zip(names, sheets_):
                    export.write_sheet(sdir, name, img, info, cfg["sheets"], res_root, res_dir(*rel))
                cache_[key] = [(os.path.join(sdir, f"{n}.png"), info) for n, (_, info) in zip(names, sheets_)]
                count += 1
            _log(f"  {count} {view} sheets at {ppm:.2f} px/m -> {os.path.join(root, 'sprites', view)}")

    if cfg["sheets"] and "work" in kits:   # the skill, resource and tool icons
        idir = os.path.join(root, "icons")
        os.makedirs(idir, exist_ok=True)
        img, where = sprites2d.icons(32)
        pngio.write_png(os.path.join(idir, "work_icons.png"), img)
        with open(os.path.join(idir, "work_icons.json"), "w") as f:
            json.dump({"image": "work_icons.png", "size": 32, "icons": where}, f, indent=1)
        _log(f"  {len(where)} work icons -> {idir}")

    # ------------------------------------------------------------- tiles and maps
    if terrain_maps is None:
        terrain_maps = "rts" in kits
    if terrain_maps and (cfg["tilesets"] or cfg["maps"]):
        from . import terrain, tiles
        game_map = terrain.generate(map_size, players, map_style, seed)
        for view in [v for v in vlist if v in ("iso", "topdown")] or ["topdown"]:
            size = iso_tile if view == "iso" else topdown_tile
            ts = tiles.tileset(size, view, seed=seed)
            tdir = os.path.join(root, "tiles")
            name = f"terrain_{view}"
            export.write_tileset(tdir, name, ts, cfg["tilesets"] or ["json"], res_root, res_dir("tiles"))
            if cfg["maps"]:
                uses_tiled = any(f in cfg["maps"] for f in ("tiled", "tmj"))
                if "tiled" in cfg["maps"] and "tiled" not in cfg["tilesets"]:
                    export.write_tileset(tdir, name, ts, ["tiled"])  # a .tmx needs its .tsx
                ref = f"../tiles/{name}.tsx" if uses_tiled else f"../tiles/{name}.json"
                layers = tiles.map_layers(game_map, ts, seed=seed)
                mdir = os.path.join(root, "maps")
                export.write_tilemap(mdir, f"{map_style}_{view}", game_map, ts, ref, layers, cfg["maps"])
                if map_size <= 96:  # a pre-rendered picture of the map, handy for checking
                    pngio.write_png(os.path.join(mdir, f"{map_style}_{view}_preview.png"),
                                    tiles.render_layers(layers, ts))
        _log(f"  tilesets and '{game_map.name}' map -> {root}")

    # ------------------------------------------------------------- audio and helpers
    if audio if audio is not None else cfg.get("audio"):
        from . import sfx, wavio
        adir = os.path.join(root, "sfx")
        os.makedirs(adir, exist_ok=True)
        for name in sfx.SOUNDS:
            wavio.write_wav(os.path.join(adir, f"{name}.wav"), sfx.make(name, seed), sfx.RATE)
        _log(f"  {len(sfx.SOUNDS)} sounds -> {adir}")
    for extra in cfg.get("extras", []):
        shutil.copy(os.path.join(ENGINE_DIR, extra), os.path.join(root, extra))
    return root


def build_many(targets, out, **kw):
    """Build several targets, rendering each sprite sheet once; returns their folders."""
    cache = {}
    return [build(t, out, cache=cache, **kw) for t in targets]
