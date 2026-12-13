"""Command line: python -m procibattle <command> [options]

  models    3D models (.glb with the atlas embedded, and/or .obj + .mtl), plus a
            .json per model listing its parts and pivots; optional LODs and wrecks
  textures  atlases (camo scheme x team colour, optionally battle-damaged) and
            tileable world textures
  sprites   pre-rendered sprite sheets (directions x frames) for 2D games
  preview   one image showing many models, to eyeball a seed or scheme
  names     faction, map, unit, commander and operation names, and briefings
  sfx       synthesized sound effects (.wav)
  music     adaptive music: calm / tension / battle loops (.wav) that share
            one score, victory and defeat stingers, and the score as .mid
  effects   animated effect sprite sheets (explosions, smoke, fire...) + .json
  emblems   faction emblems and flags (.png) + their design specs (.json)
  ui        HUD kit (panels, buttons, bars, selection rings, markers, cursors,
            icons, rank badges, pixel font) and unit portraits / build icons
  map       RTS maps: heightmap, colour map, minimap, walk/build grids,
            starts, resources and scenery (.json), optional terrain .glb
  faction   complete factions: name, colours, emblem, doctrine, named roster
            with stats, models, portraits, icons, UI kit, voice and music
  kits      list every kit, its assets, variants and tags
  kit       models (.glb/.obj + .json), the kit's atlas and a preview for any
            kit: roads, city, rts... (--kits roads,city --style flat); also
            voxels: MagicaVoxel .vox and voxel .glb (--formats vox,voxglb)
  recipe    custom assets from recipes (a pack asset plus added parts and
            edits, see procibattle/recipe.py): new, info and build
  gui       a local web page to browse kits, tweak seeds and params with a 3D
            preview and its animations, build recipes and download packs
  export    engine-ready bundles: --target gltf | godot | raylib | pygame |
            tiled | phaser | libgdx | sheets (comma list or all): animated
            glTF/GLB, side / iso / top-down sprite sheets in each engine's
            format, autotile tilesets, tilemaps, loaders and demos
  all       everything, with the defaults

Run `python -m procibattle <command> -h` for the options of each.
"""

import argparse
import json
import os
import sys
import time

from . import atlas, mesh, props, units


def _need_numpy(what):
    try:
        import numpy  # noqa: F401
    except ImportError:
        sys.exit(f"{what} needs numpy: pip install numpy")


def _seeds(text):
    out = []
    for part in str(text).split(","):
        part = part.strip()
        if "-" in part[1:]:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def _list(text, allowed, name):
    if text in (None, "", "all"):
        return list(allowed)
    items = [t.strip() for t in text.split(",") if t.strip()]
    bad = [t for t in items if t not in allowed]
    if bad:
        sys.exit(f"unknown {name}: {', '.join(bad)} (choose from {', '.join(allowed)})")
    return items


def catalog():
    """kind -> (builder(variant, seed), variants) for everything that makes a model."""
    cat = {kind: (lambda v, s, fn=fn: fn(v, s), variants) for kind, (fn, variants) in units.UNITS.items()}
    cat["prop"] = (props.build, list(props.PROPS))
    try:
        from . import buildings
        cat["building"] = (buildings.build, list(buildings.BUILDINGS))
    except ImportError:
        pass
    return cat


DEFAULT_KINDS = "tank,plane,boat,soldier,building,prop"


def _jobs(args):
    """(kind, variant, seed) for every model the arguments ask for."""
    cat = catalog()
    kinds = _list(args.kinds, [k for k in DEFAULT_KINDS.split(",") if k in cat], "kind")
    jobs = []
    for kind in kinds:
        variants = cat[kind][1]
        chosen = variants if args.variants in (None, "", "all") else [v for v in args.variants.split(",") if v in variants]
        for variant in chosen:
            for seed in _seeds(args.seeds):
                jobs.append((kind, variant, seed))
    if not jobs:
        sys.exit("nothing to generate: check --kinds/--variants")
    return jobs


def _build(kind, variant, seed):
    return catalog()[kind][0](variant, seed)


def _scheme_for(kind, args):
    return args.boat_scheme if kind == "boat" and args.boat_scheme else args.scheme


_atlas_cache = {}


def _atlas(scheme, team, tile, out_dir, damaged=False):
    """Generate (once) and save the atlas; returns (path, png bytes, image) or Nones without numpy."""
    key = (scheme, team, tile, damaged)
    if key not in _atlas_cache:
        suffix = "_damaged" if damaged else ""
        path = os.path.join(out_dir, "textures", f"atlas_{scheme}_{team.lstrip('#')}{suffix}.png")
        try:
            from . import pngio, texgen
        except ImportError:
            _atlas_cache[key] = (path, None, None)
        else:
            img = texgen.atlas_image(scheme, team, tile)
            if damaged:
                from . import damage
                img = damage.damaged_atlas(img, 0.65)
            data = pngio.encode_png(img)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            _atlas_cache[key] = (path, data, img)
    return _atlas_cache[key]


def cmd_models(args):
    formats = _list(args.formats, ["glb", "obj"], "format")
    model_dir = os.path.join(args.out, "models")
    os.makedirs(model_dir, exist_ok=True)
    from . import damage, lod

    poses = _list(args.poses, units.SOLDIER_POSES, "pose")
    lods = [float(x) for x in args.lods.split(",") if x.strip()] if args.lods else []
    warned = False
    count = 0
    for kind, variant, seed in _jobs(args):
        scheme = _scheme_for(kind, args)
        atlas_path, atlas_png, _ = _atlas(scheme, args.team, args.tile, args.out)
        if atlas_png is None and not warned:
            print("note: numpy is not installed, so no atlas was made; the models point at "
                  f"{os.path.relpath(atlas_path, args.out)} - make it with `textures` on a machine with numpy")
            warned = True
        builds = []
        if kind == "soldier":
            for pose in poses:
                phases = [i / args.walk_frames for i in range(args.walk_frames)] if pose == "walk" else [0.0]
                for i, ph in enumerate(phases):
                    suffix = f"_{pose}" + (f"{i}" if pose == "walk" else "")
                    builds.append((units.soldier(variant, seed, pose, ph), suffix))
        elif kind == "building" and args.stages:
            from . import buildings
            builds += [(m, "" if label == "complete" else f"_{label}") for label, m in buildings.stages(variant, seed)]
            builds.insert(0, builds.pop(len(builds) - 2))  # the finished building first (for LODs/wrecks)
        else:
            builds.append((_build(kind, variant, seed), ""))
        extra = []
        for model, suffix in builds[:1]:
            for i, ratio in enumerate(lods):
                extra.append((lod.simplify(model, ratio), f"{suffix}_lod{i + 1}"))
            if args.wrecks and kind != "building":  # buildings have ruins instead (--stages)
                extra.append((damage.wreck(model, seed), f"{suffix}_wreck"))
        for model, suffix in builds + extra:
            base = os.path.join(model_dir, f"{kind}_{variant}_{seed}{suffix}")
            path_, png_ = (atlas_path, atlas_png)
            if suffix.endswith("_wreck"):
                path_, png_, _ = _atlas(scheme, args.team, args.tile, args.out, damaged=True)
            rel_atlas = os.path.relpath(path_, model_dir).replace(os.sep, "/")
            if "glb" in formats:
                mesh.export_glb(model, base + ".glb", texture_png=png_, texture_uri=rel_atlas)
            if "obj" in formats:
                mesh.export_obj(model, base + ".obj", texture=rel_atlas, scheme=scheme, team=args.team)
            mesh.export_meta(model, base + ".json")
            count += 1
            print(f"  {os.path.relpath(base, args.out)}  ({model.triangle_count()} triangles)")
    print(f"{count} models -> {model_dir}")


def cmd_textures(args):
    _need_numpy("textures")
    from . import pngio, texgen

    schemes = _list(args.schemes, list(atlas.SCHEMES), "scheme")
    teams = [t.strip() for t in args.teams.split(",") if t.strip()]
    for t in teams:
        atlas.parse_colour(t)
    tex_dir = os.path.join(args.out, "textures")
    os.makedirs(tex_dir, exist_ok=True)
    for scheme in schemes:
        for team in teams:
            path = os.path.join(tex_dir, f"atlas_{scheme}_{team.lstrip('#')}.png")
            img = texgen.atlas_image(scheme, team, args.tile, args.seed)
            pngio.write_png(path, img)
            print(f"  {os.path.relpath(path, args.out)}")
            if args.damaged:
                from . import damage
                pngio.write_png(path[:-4] + "_damaged.png", damage.damaged_atlas(img, 0.65, args.seed))
    names = _list(args.world, list(texgen.WORLD_TEXTURES), "world texture") if args.world != "none" else []
    world_dir = os.path.join(tex_dir, "world")
    if names:
        os.makedirs(world_dir, exist_ok=True)
    for name in names:
        col, height = texgen.world_texture(name, args.world_size, args.seed, with_height=True)
        pngio.write_png(os.path.join(world_dir, f"{name}.png"), col)
        if args.normals:
            pngio.write_png(os.path.join(world_dir, f"{name}_normal.png"), texgen.normal_map(height))
        print(f"  textures/world/{name}.png" + (" (+ normal map)" if args.normals else ""))
    print(f"{len(schemes) * len(teams)} atlases, {len(names)} world textures -> {tex_dir}")


def cmd_sprites(args):
    _need_numpy("sprites")
    from . import pngio, render

    sprite_dir = os.path.join(args.out, "sprites")
    os.makedirs(sprite_dir, exist_ok=True)
    for kind, variant, seed in _jobs(args):
        scheme = _scheme_for(kind, args)
        _, _, img = _atlas(scheme, args.team, args.tile, args.out)
        if kind == "soldier":
            rows = [("idle", units.soldier(variant, seed, "idle"))]
            rows += [(f"walk_{i}", units.soldier(variant, seed, "walk", i / args.walk_frames))
                     for i in range(args.walk_frames)]
            rows.append(("aim", units.soldier(variant, seed, "aim")))
        elif kind == "building" and args.stages:
            from . import buildings
            rows = [(label, m) for label, m in buildings.stages(variant, seed)]
        else:
            rows = [("idle", _build(kind, variant, seed))]
        shadow = args.shadow
        if shadow == "auto":
            shadow = "layer" if kind == "plane" else "under"
        shadow = None if shadow == "none" else shadow
        models = [m for _, m in rows]
        base = os.path.join(sprite_dir, f"{kind}_{variant}_{seed}")
        if shadow == "layer":
            pngio.write_png(base + "_shadow.png", render.sprite_sheet(models, img, args.directions, args.size,
                                                                       args.elevation, shadow="layer"))
            shadow = None
        sheet = render.sprite_sheet(models, img, args.directions, args.size, args.elevation,
                                    outline=not args.no_outline, shadow=shadow)
        if args.wrecks:
            from . import damage
            _, _, dimg = _atlas(_scheme_for(kind, args), args.team, args.tile, args.out, damaged=True)
            wreck_sheet = render.sprite_sheet([damage.wreck(models[0], seed)], dimg, args.directions, args.size,
                                              args.elevation, outline=not args.no_outline, shadow=shadow)
            pngio.write_png(base + "_wreck.png", wreck_sheet)
        pngio.write_png(base + ".png", sheet)
        with open(base + ".json", "w") as f:
            json.dump({"cell": [args.size, args.size], "directions": args.directions,
                       "direction_degrees": [d * 360.0 / args.directions for d in range(args.directions)],
                       "direction_note": "0 faces the viewer (down the screen), 90 faces screen-left, "
                                         "180 away, 270 screen-right",
                       "rows": [name for name, _ in rows], "elevation": args.elevation,
                       "shadow": args.shadow if args.shadow != "auto" else ("layer" if kind == "plane" else "under"),
                       "files": {"shadow_layer": os.path.basename(base) + "_shadow.png" if kind == "plane" and
                                 args.shadow == "auto" else None,
                                 "wreck": os.path.basename(base) + "_wreck.png" if args.wrecks else None}},
                      f, indent=2)
        print(f"  {os.path.relpath(base, args.out)}.png  ({len(rows)} rows x {args.directions} directions)")
    print(f"sprites -> {sprite_dir}")


def cmd_preview(args):
    _need_numpy("preview")
    from . import pngio, render

    images = []
    for kind, variant, seed in _jobs(args):
        _, _, img = _atlas(_scheme_for(kind, args), args.team, args.tile, args.out)
        images.append(render.render(_build(kind, variant, seed), img, args.size, args.azimuth, args.elevation))
    path = args.output or os.path.join(args.out, "preview.png")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    pngio.write_png(path, render.contact_sheet(images, args.columns))
    print(f"{len(images)} units -> {path}")


def cmd_names(args):
    from .names import Names

    gen = Names(args.seed, args.style)
    data = {
        "style": args.style, "seed": args.seed,
        "factions": [gen.faction() for _ in range(args.count)],
        "maps": [gen.map_name() for _ in range(args.count)],
        "places": [gen.place() for _ in range(args.count)],
        "operations": [gen.operation() for _ in range(args.count)],
        "commanders": [gen.commander() for _ in range(args.count)],
        "callsigns": [gen.callsign() for _ in range(args.count)],
        "units": {kind: [gen.unit(kind) for _ in range(args.count)] for kind in
                  ("tank", "plane", "boat", "soldier", "building")},
        "briefings": [gen.briefing() for _ in range(max(1, args.count // 3))],
    }
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w") as f:
            json.dump(data, f, indent=2)
        print(f"names -> {args.json}")
        return
    for key, value in data.items():
        if isinstance(value, list):
            print(f"{key}:")
            for v in value:
                print(f"  {v}")
        elif isinstance(value, dict):
            for k, v in value.items():
                print(f"{k} names: {', '.join(v)}")


def cmd_sfx(args):
    _need_numpy("sfx")
    from . import sfx, wavio

    names = _list(args.sounds, list(sfx.SOUNDS), "sound")
    sfx_dir = os.path.join(args.out, "sfx")
    os.makedirs(sfx_dir, exist_ok=True)
    for name in names:
        for v in range(args.variants):
            path = os.path.join(sfx_dir, f"{name}_{v}.wav" if args.variants > 1 else f"{name}.wav")
            wavio.write_wav(path, sfx.make(name, args.seed + v, args.pitch), sfx.RATE)
        loop = " (loops)" if name in sfx.LOOPING else ""
        print(f"  sfx/{name}{'_*' if args.variants > 1 else ''}.wav{loop}")
    print(f"{len(names) * args.variants} sounds -> {sfx_dir}")


def cmd_music(args):
    _need_numpy("music")
    from . import music, wavio

    out = os.path.join(args.out, "music")
    os.makedirs(out, exist_ok=True)
    for seed in _seeds(args.seeds):
        song = music.compose(seed, args.scale or None, args.key or None, args.tempo or None, args.bars)
        stem = f"theme_{seed}"
        music.write_midi(song, os.path.join(out, f"{stem}.mid"))
        if not args.midi_only:
            for layer, audio in music.render_layers(song, seed).items():
                wavio.write_wav(os.path.join(out, f"{stem}_{layer}.wav"), audio, music.RATE)
            for kind in ("victory", "defeat"):
                wavio.write_wav(os.path.join(out, f"{stem}_{kind}.wav"), music.render_stinger(kind, song, seed),
                                music.RATE)
                music.write_midi(music.stinger(kind, song), os.path.join(out, f"{stem}_{kind}.mid"))
        info = song.describe()
        with open(os.path.join(out, f"{stem}.json"), "w") as f:
            json.dump(info, f, indent=1)
        print(f"  {stem}: {info['key']} {info['scale']}, {info['tempo']} bpm, {info['seconds']}s loop")
    print(f"music -> {out}")


def cmd_effects(args):
    _need_numpy("effects")
    from . import effects, pngio

    names = _list(args.effects, list(effects.EFFECTS), "effect")
    out = os.path.join(args.out, "effects")
    os.makedirs(out, exist_ok=True)
    index = {}
    for name in names:
        frames, info = effects.make(name, args.size or None, args.seed, args.frames or None)
        pngio.write_png(os.path.join(out, f"{name}.png"), effects.sheet(frames, args.columns or None))
        index[name] = info
        print(f"  effects/{name}.png  {info['frames']} frames of {info['size']}px, {info['blend']} blend")
    with open(os.path.join(out, "effects.json"), "w") as f:
        json.dump(index, f, indent=1)
    print(f"{len(names)} effects -> {out}")


def cmd_emblems(args):
    _need_numpy("emblems")
    from . import emblems, pngio

    out = os.path.join(args.out, "emblems")
    os.makedirs(out, exist_ok=True)
    specs = {}
    for seed in _seeds(args.seeds):
        primary = atlas.parse_colour(args.colour) if args.colour else None
        img, spec = emblems.emblem(seed, primary, args.size)
        pngio.write_png(os.path.join(out, f"emblem_{seed}.png"), img)
        flag_img, _ = emblems.flag(seed, primary, args.size, spec=spec)
        pngio.write_png(os.path.join(out, f"flag_{seed}.png"), flag_img)
        specs[seed] = spec
    with open(os.path.join(out, "emblems.json"), "w") as f:
        json.dump(specs, f, indent=1, default=list)
    print(f"{len(specs)} emblems and flags -> {out}")


def cmd_ui(args):
    _need_numpy("ui")
    from . import pngio, ui

    th = ui.theme(args.team, args.style)
    out = os.path.join(args.out, "ui", f"{args.team.lstrip('#')}_{args.style}")
    os.makedirs(out, exist_ok=True)
    count = ui.save_kit(out, th, args.seed, args.font_scale)["count"]
    if args.portraits:
        kinds = _list(args.portraits, ["tank", "plane", "boat", "soldier", "building"], "kind")
        cat = catalog()
        _, _, at = _atlas(args.scheme, args.team, 64, args.out)
        for kind in kinds:
            build, variants = cat[kind]
            for v in variants:
                model = build(v, args.seed)
                if kind != "building":
                    pngio.write_png(os.path.join(out, f"portrait_{kind}_{v}.png"), ui.portrait(model, at, 96, th))
                for state in ("normal", "hover", "disabled"):
                    suffix = "" if state == "normal" else f"_{state}"
                    pngio.write_png(os.path.join(out, f"icon_{kind}_{v}{suffix}.png"),
                                    ui.build_icon(model, at, 64, th, hotkey=v[0], state=state))
                count += 1
    print(f"{count} ui pieces -> {out}")


def cmd_faction(args):
    from . import faction

    for seed in _seeds(args.seeds):
        f = faction.generate(seed, args.colour or None, args.name_style or None, args.scheme or None)
        print(f"  {f.name} ({f.short_name}): {f.doctrine['name']}, {f.camo_scheme} camo, {len(f.roster)} units")
        if args.json_only:
            os.makedirs(os.path.join(args.out, "factions"), exist_ok=True)
            with open(os.path.join(args.out, "factions", f"faction_{seed}.json"), "w") as fh:
                fh.write(f.to_json())
            continue
        _need_numpy("faction export")
        folder = faction.export(f, os.path.join(args.out, "factions"), tile=args.tile,
                                models=not args.no_models, audio=not args.no_audio)
        from . import pngio
        pngio.write_png(os.path.join(folder, "card.png"), faction.card(f))
        print(f"    -> {folder}")


def cmd_map(args):
    _need_numpy("map")
    from . import terrain

    for seed in _seeds(args.seeds):
        m = terrain.generate(args.size, args.players, args.style, seed, prop_density=args.props)
        folder = os.path.join(args.out, "maps", f"{args.style}_{args.players}p_{seed}")
        m.save(folder, args.px_per_cell)
        if args.glb:
            m.export_glb(os.path.join(folder, "terrain.glb"), step=args.glb_step, px_per_cell=args.px_per_cell)
        print(f"  {m.name}: {args.size}x{args.size} cells, {len(m.starts)} starts, {len(m.resources)} resource "
              f"fields, {len(m.props)} props -> {folder}")


def cmd_dungeon(args):
    from . import dungeon

    folder = os.path.join(args.out, "dungeons")
    os.makedirs(folder, exist_ok=True)
    for variant in args.variants.split(","):
        for seed in _seeds(args.seeds):
            d = dungeon.generate(variant, seed, args.size, args.rooms or None, args.density, args.traps, args.loops)
            base = os.path.join(folder, f"{variant}_{seed}")
            with open(base + ".json", "w", encoding="utf-8") as f:
                json.dump(d.to_dict(), f)
            with open(base + ".txt", "w", encoding="utf-8") as f:
                f.write(d.ascii() + "\n")
            if args.print:
                print(d.ascii())
            print(f"  {variant} {seed}: {args.size}x{args.size} cells, {len(d.rooms)} rooms, {len(d.doors)} doors, "
                  f"{len(d.features)} features -> {base}.json")


def cmd_kits(args):
    from . import registry

    for kit in registry.kits():
        assets = registry.assets(kit=kit)
        layouts = ", ".join(sorted({a.layout for a in assets}))
        print(f"{kit}  ({len(assets)} assets, atlas layout {layouts})")
        for a in assets:
            tags = ", ".join(sorted(a.tags))
            print(f"  {a.name:<16} {', '.join(a.variants)}" + (f"   [{tags}]" if tags else ""))
            for k, prm in a.params.items():
                print(f"  {'':<16}   --param {k}={prm.describe()}" + (f"  {prm.doc}" if prm.doc else ""))


def cmd_kit(args):
    from . import mesh, registry

    kits = _list(args.kits, registry.kits(), "kit")
    names = None if args.assets == "all" else [a.strip() for a in args.assets.split(",") if a.strip()]
    chosen = registry.assets(kit=kits, names=names)
    if not chosen:
        sys.exit("nothing to generate: check --kits/--assets")
    formats = _list(args.formats, ["glb", "obj", "vox", "voxglb"], "format")
    seeds = _seeds(args.seeds)
    user_params = {}
    for item in args.param or []:
        if "=" not in item:
            sys.exit(f"--param takes name=value, not {item!r}")
        k, v = item.split("=", 1)
        user_params[k.strip()] = v.strip()
    unused = sorted(set(user_params) - {k for a in chosen for k in a.params})
    if unused:
        sys.exit(f"no chosen asset takes --param {', '.join(unused)} (the kits command lists each asset's params)")
    textures, previews, count = {}, [], 0
    for asset in chosen:
        variants = asset.variants if args.variants == "all" else \
            [v for v in args.variants.split(",") if v in asset.variants]
        folder = os.path.join(args.out, "kits", asset.kit)
        tex_name = f"atlas_{asset.layout}" + ("" if args.style == "textured" else f"_{args.style}") + ".png"
        key = (asset.kit, asset.layout)
        if key not in textures:
            try:
                from . import pngio, texgen
                img = texgen.atlas_image(args.scheme, args.team, args.tile, layout=asset.layout, style=args.style)
                os.makedirs(os.path.join(folder, "textures"), exist_ok=True)
                png = pngio.encode_png(img)
                with open(os.path.join(folder, "textures", tex_name), "wb") as f:
                    f.write(png)
                textures[key] = (img, png)
            except ImportError:
                print("note: numpy is not installed, so no atlas or preview was made")
                textures[key] = (None, None)
        img, png = textures[key]
        mdir = os.path.join(folder, "models")
        os.makedirs(mdir, exist_ok=True)
        params = {k: v for k, v in user_params.items() if k in asset.params}
        tag = "".join(f"_{k}{v}" for k, v in sorted(params.items()))
        for v in variants:
            for seed in seeds:
                model = asset.build(v, seed, **params)
                base = os.path.join(mdir, f"{asset.name}_{v}_{seed}{tag}")
                rel = f"../textures/{tex_name}"
                if "glb" in formats:
                    mesh.export_glb(model, base + ".glb", texture_png=png if args.embed else None, texture_uri=rel)
                if "obj" in formats:
                    mesh.export_obj(model, base + ".obj", texture=rel)
                if ("vox" in formats or "voxglb" in formats) and img is None:
                    sys.exit("voxel output needs numpy")
                if "vox" in formats:
                    from . import voxel
                    frames = [model]
                    names = [base + ".vox"]
                    if args.vox_clips and (asset.clips_take_params or not params):  # or the default params
                        for cname, clip in asset.clips(v, seed, **params).items():
                            for i, fm in enumerate(clip["models"]):
                                frames.append(fm)
                                names.append(f"{base}_{cname}_{i}.vox")
                    vox = voxel.voxelize_frames(frames, img, args.vpm, args.vox_fill, parts=args.vox_parts)
                    for vx, path in zip(vox, names):
                        voxel.write_vox(vx, path)
                if "voxglb" in formats:
                    from . import gltf, voxel
                    vmodel, pal_png = voxel.voxel_model(model, img, args.vpm, args.vox_fill)
                    gltf.export(vmodel, base + "_vox.glb", texture_png=pal_png,
                                clips=asset.clips(v, seed, **params) if asset.clips_take_params or not params
                                else None)
                mesh.export_meta(model, base + ".json")
                count += 1
                if args.preview and img is not None:
                    from . import render
                    previews.append(render.render(model, img, args.preview_size, 35, 35))
        print(f"  {asset.id}: {len(variants) * len(seeds)} models -> {mdir}")
    if previews:
        from . import pngio, render
        path = os.path.join(args.out, "kits", "preview_" + "_".join(kits) + ".png")
        pngio.write_png(path, render.contact_sheet(previews, 8))
        print(f"  preview -> {path}")
    print(f"{count} models")


def cmd_recipe(args):
    try:
        _recipe(args)
    except ValueError as e:  # bad recipes and unknown assets
        sys.exit(f"recipe: {e}")


def _recipe(args):
    from . import gltf, recipe, registry

    if args.action == "new":
        if len(args.target) != 2:
            sys.exit("recipe new NAME KIT/ASSET")
        name, asset_id = args.target
        asset = registry.get(asset_id)
        path = os.path.join(args.dir, name + ".json")
        if os.path.exists(path):
            sys.exit(f"{path} already exists")
        recipe.save(recipe.new(name, asset.id, args.variant or asset.variants[0]), path)
        print(f"wrote {path}")
        return
    for target in args.target:
        r = recipe.load(target) if target.endswith(".json") else registry.get(target).recipe
        if args.action == "info":
            m = recipe.build(r)
            print(f"{r['name']}: {r['base']['asset']} + {len(r.get('steps', []))} steps, "
                  f"{m.triangle_count()} triangles, atlas {m.meta['atlas']}")
            print("  parts:   " + ", ".join(m.parts))
            print("  sockets: " + ", ".join(m.meta.get("sockets", {})))
            print("  params:  " + ", ".join(f"{k}={v}" for k, v in m.meta["params"].items()))
            continue
        _need_numpy("recipe build")
        from . import pngio, texgen
        os.makedirs(os.path.join(args.out, "textures"), exist_ok=True)
        for seed in _seeds(args.seeds) if args.seeds else [r.get("seed", 0)]:
            for variant in args.variants.split(",") if args.variants else [None]:
                m = recipe.build(r, seed, variant)
                tex = f"atlas_{m.meta['atlas']}" + ("" if args.style == "textured" else f"_{args.style}") + ".png"
                tex_path = os.path.join(args.out, "textures", tex)
                if not os.path.exists(tex_path):
                    pngio.write_png(tex_path, texgen.atlas_image(tile=args.tile, layout=m.meta["atlas"],
                                                                 style=args.style))
                base = os.path.join(args.out, f"{r['name']}_{variant or 'default'}_{seed}")
                gltf.export(m, base + ".glb", texture_uri=f"textures/{tex}",
                            clips=recipe.clips(r, seed, variant) if args.clips else None)
                mesh.export_meta(m, base + ".json")
                print(f"  {base}.glb  ({m.triangle_count()} triangles)")


def cmd_gui(args):
    _need_numpy("gui")
    from .gui import server
    server.serve(args.port, not args.no_browser, args.recipes)


def cmd_export(args):
    _need_numpy("export")
    from . import bundle

    targets = _list(args.target, list(bundle.TARGETS), "target")
    from . import registry
    kits = _list(args.kits, registry.kits(), "kit")
    kinds = None if args.kinds == "all" else [k.strip() for k in args.kinds.split(",") if k.strip()]
    variants = None if args.variants == "all" else [v.strip() for v in args.variants.split(",") if v.strip()]
    vlist = _list(args.views, ["side", "iso", "topdown"], "view")
    cache = {}  # sheets rendered for one target are copied into the next
    for t in targets:
        t0 = time.time()
        print(f"== {t}")
        root = bundle.build(t, args.out, vlist, kinds, args.seed, args.scheme, args.team, args.topdown_tile,
                            args.iso_tile, args.side_ppm, args.map_size, args.map_style, args.players, args.tile,
                            False if args.no_audio else None, variants, not args.no_turrets, cache, kits, args.style)
        print(f"{t} -> {root} ({time.time() - t0:.1f}s)")


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m procibattle", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp, out_default="assets"):
        sp.add_argument("--out", default=out_default, help="output folder (default: %(default)s)")
        sp.add_argument("--tile", type=int, default=128, help="atlas tile size in pixels (>= 32); atlas = 8x tile")

    def unit_opts(sp):
        sp.add_argument("--kinds", default="all", help=f"comma list of {DEFAULT_KINDS} (default all)")
        sp.add_argument("--variants", default="all", help="comma list of variants, e.g. heavy,apc,fighter,pine")
        sp.add_argument("--seeds", default="0", help="seeds: 0 | 0-4 | 1,5,9 (default %(default)s)")
        sp.add_argument("--scheme", default="woodland", choices=sorted(atlas.SCHEMES), help="camo scheme")
        sp.add_argument("--boat-scheme", default="navy", help="scheme for boats (default %(default)s; '' = --scheme)")
        sp.add_argument("--team", default="blue", help=f"team colour: {', '.join(atlas.TEAMS)} or #rrggbb")
        sp.add_argument("--walk-frames", type=int, default=4, help="soldier walk-cycle frames")

    sp = sub.add_parser("models", help="export 3D models")
    common(sp)
    unit_opts(sp)
    sp.add_argument("--formats", default="glb,obj", help="glb, obj or both (default %(default)s)")
    sp.add_argument("--poses", default="idle", help="soldier poses to export: idle,walk,aim or all")
    sp.add_argument("--lods", default="", help="extra simplified copies, e.g. 0.5,0.25 (written as _lod1, _lod2)")
    sp.add_argument("--wrecks", action="store_true", help="also export a wreck of each model (_wreck)")
    sp.add_argument("--stages", action="store_true", help="buildings: also export construction stages and the ruin")
    sp.set_defaults(func=cmd_models)

    sp = sub.add_parser("textures", help="export atlases and world textures")
    common(sp)
    sp.add_argument("--schemes", default="all", help="camo schemes (default all)")
    sp.add_argument("--teams", default="red,blue", help="team colours (default %(default)s)")
    sp.add_argument("--world", default="all", help="world textures, 'all' or 'none'")
    sp.add_argument("--world-size", type=int, default=256)
    sp.add_argument("--normals", action="store_true", help="also write a normal map per world texture")
    sp.add_argument("--damaged", action="store_true", help="also write battle-damaged atlases (_damaged)")
    sp.add_argument("--seed", type=int, default=0)
    sp.set_defaults(func=cmd_textures)

    sp = sub.add_parser("sprites", help="render sprite sheets")
    common(sp)
    unit_opts(sp)
    sp.add_argument("--directions", type=int, default=8)
    sp.add_argument("--size", type=int, default=96, help="cell size in pixels")
    sp.add_argument("--elevation", type=float, default=35.0, help="camera tilt in degrees (90 = top-down)")
    sp.add_argument("--no-outline", action="store_true")
    sp.add_argument("--shadow", default="auto", choices=["auto", "under", "layer", "none"],
                    help="auto = a separate _shadow sheet for planes, a drop shadow for everything else")
    sp.add_argument("--wrecks", action="store_true", help="also render a _wreck sheet")
    sp.add_argument("--stages", action="store_true", help="buildings: one row per construction stage, then the ruin")
    sp.set_defaults(func=cmd_sprites)

    sp = sub.add_parser("preview", help="render every unit into one image")
    common(sp)
    unit_opts(sp)
    sp.add_argument("--output", help="image path (default <out>/preview.png)")
    sp.add_argument("--size", type=int, default=192)
    sp.add_argument("--columns", type=int, default=6)
    sp.add_argument("--azimuth", type=float, default=35.0)
    sp.add_argument("--elevation", type=float, default=30.0)
    sp.set_defaults(func=cmd_preview)

    sp = sub.add_parser("names", help="generate names and briefings")
    sp.add_argument("--style", default="hard", help="hard, flowing, clipped, grand or frost")
    sp.add_argument("--seed", type=int, default=0)
    sp.add_argument("--count", type=int, default=6)
    sp.add_argument("--json", help="write to this .json file instead of printing")
    sp.set_defaults(func=cmd_names)

    sp = sub.add_parser("sfx", help="synthesize sound effects")
    sp.add_argument("--out", default="assets")
    sp.add_argument("--sounds", default="all", help="comma list of sounds (default all)")
    sp.add_argument("--variants", type=int, default=1, help="variations of each sound")
    sp.add_argument("--pitch", type=float, default=1.0, help="pitch multiplier (a faction's voice)")
    sp.add_argument("--seed", type=int, default=0)
    sp.set_defaults(func=cmd_sfx)

    sp = sub.add_parser("music", help="adaptive music loops, stingers and MIDI")
    sp.add_argument("--out", default="assets")
    sp.add_argument("--seeds", default="0")
    sp.add_argument("--scale", default="", help="minor, dorian, phrygian, harmonic, major or mixolydian")
    sp.add_argument("--key", default="", help="tonic, e.g. A or F#")
    sp.add_argument("--tempo", type=int, default=0, help="beats per minute (default picked per seed)")
    sp.add_argument("--bars", type=int, default=16)
    sp.add_argument("--midi-only", action="store_true", help="write the .mid score only (fast)")
    sp.set_defaults(func=cmd_music)

    sp = sub.add_parser("effects", help="animated effect sprite sheets")
    sp.add_argument("--out", default="assets")
    sp.add_argument("--effects", default="all", help="comma list of effects (default all)")
    sp.add_argument("--size", type=int, default=0, help="frame size in pixels (default per effect)")
    sp.add_argument("--frames", type=int, default=0, help="frame count (default per effect)")
    sp.add_argument("--columns", type=int, default=0, help="frames per sheet row (default all in one row)")
    sp.add_argument("--seed", type=int, default=0)
    sp.set_defaults(func=cmd_effects)

    sp = sub.add_parser("emblems", help="faction emblems and flags")
    sp.add_argument("--out", default="assets")
    sp.add_argument("--seeds", default="0-7")
    sp.add_argument("--size", type=int, default=256)
    sp.add_argument("--colour", default="", help="main colour (team name or #rrggbb; default picked per seed)")
    sp.set_defaults(func=cmd_emblems)

    sp = sub.add_parser("ui", help="HUD kit, cursors, icons, font, portraits")
    sp.add_argument("--out", default="assets")
    sp.add_argument("--team", default="blue", help="theme colour: team name or #rrggbb")
    sp.add_argument("--style", default="steel", choices=["steel", "brass", "light"])
    sp.add_argument("--portraits", default="", help="also portraits and build icons for these kinds "
                                                    "(e.g. tank,soldier,building or all)")
    sp.add_argument("--scheme", default="woodland", choices=sorted(atlas.SCHEMES), help="camo for portraits")
    sp.add_argument("--font-scale", type=int, default=2)
    sp.add_argument("--seed", type=int, default=0)
    sp.set_defaults(func=cmd_ui)

    sp = sub.add_parser("map", help="generate RTS maps")
    sp.add_argument("--out", default="assets")
    sp.add_argument("--style", default="temperate", help="temperate, islands, desert, arctic, highlands or river")
    sp.add_argument("--players", type=int, default=2)
    sp.add_argument("--size", type=int, default=128, help="cells across (each 4 m)")
    sp.add_argument("--seeds", default="0")
    sp.add_argument("--props", type=float, default=1.0, help="scenery density multiplier")
    sp.add_argument("--px-per-cell", type=int, default=4, help="colour map resolution")
    sp.add_argument("--glb", action="store_true", help="also export the terrain as a textured mesh")
    sp.add_argument("--glb-step", type=int, default=1, help="cells per terrain mesh vertex")
    sp.set_defaults(func=cmd_map)

    sp = sub.add_parser("dungeon", help="dungeon layouts as JSON and text (build them with the dungeon kit)")
    sp.add_argument("--out", default="assets")
    sp.add_argument("--variants", default="dungeon", help="dungeon, crypt, prison, sewer, cave, mine (comma list)")
    sp.add_argument("--seeds", default="0")
    sp.add_argument("--size", type=int, default=32, help="cells across (each 2 m)")
    sp.add_argument("--rooms", type=int, default=0, help="rooms to aim for (0: from the size)")
    sp.add_argument("--density", type=float, default=1.0, help="prop density multiplier")
    sp.add_argument("--traps", type=float, default=0.04, help="chance of a trap on a corridor cell")
    sp.add_argument("--loops", type=float, default=0.3, help="share of extra corridors")
    sp.add_argument("--print", action="store_true", help="print the maps")
    sp.set_defaults(func=cmd_dungeon)

    sp = sub.add_parser("faction", help="generate complete factions")
    sp.add_argument("--out", default="assets")
    sp.add_argument("--seeds", default="0-1")
    sp.add_argument("--colour", default="", help="team colour (name or #rrggbb; default picked per seed)")
    sp.add_argument("--name-style", default="", help="hard, flowing, clipped, grand or frost")
    sp.add_argument("--scheme", default="", help="camo scheme (default picked per seed)")
    sp.add_argument("--tile", type=int, default=64, help="atlas tile size")
    sp.add_argument("--no-models", action="store_true", help="skip models, portraits and icons")
    sp.add_argument("--no-audio", action="store_true", help="skip voice lines and music")
    sp.add_argument("--json-only", action="store_true", help="only faction.json (no numpy needed)")
    sp.set_defaults(func=cmd_faction)

    sp = sub.add_parser("kits", help="list kits, assets and variants")
    sp.set_defaults(func=cmd_kits)

    sp = sub.add_parser("kit", help="models, atlas and preview for any kit (roads, city, rts...)")
    sp.add_argument("--kits", default="all", help="comma list of kits or all (see the kits command)")
    sp.add_argument("--assets", default="all", help="only these assets, e.g. sign,road")
    sp.add_argument("--variants", default="all", help="only these variants")
    sp.add_argument("--seeds", default="0")
    sp.add_argument("--out", default="assets")
    sp.add_argument("--formats", default="glb", help="comma list of glb, obj, vox (MagicaVoxel) and voxglb "
                                                     "(a .glb of voxel faces, parts and clips kept) "
                                                     "(default %(default)s)")
    sp.add_argument("--embed", action="store_true", help="embed the atlas in every .glb (default: point at it)")
    sp.add_argument("--vpm", type=int, default=32, help="voxels per metre for vox/voxglb (default %(default)s)")
    sp.add_argument("--vox-fill", default="thin", choices=["thin", "solid", "shell"],
                    help="voxel interiors: thin fills walls, slabs and tubes but keeps rooms and cabs hollow, "
                         "solid fills everything enclosed, shell fills nothing (default %(default)s)")
    sp.add_argument("--vox-parts", action="store_true", help=".vox: one named object per part")
    sp.add_argument("--vox-clips", action="store_true",
                    help=".vox: also every frame of every clip, as <model>_<clip>_<frame>.vox sharing one palette")
    sp.add_argument("--style", default="textured", choices=["textured", "flat", "clay"])
    sp.add_argument("--param", action="append", metavar="NAME=VALUE",
                    help="asset parameter, e.g. --param length=6 (repeatable; see the kits command)")
    sp.add_argument("--tile", type=int, default=64, help="atlas tile size in pixels")
    sp.add_argument("--scheme", default="woodland", choices=sorted(atlas.SCHEMES), help="camo (rts kit)")
    sp.add_argument("--team", default="blue")
    sp.add_argument("--preview", action="store_true", help="also render a contact sheet of every model")
    sp.add_argument("--preview-size", type=int, default=160)
    sp.set_defaults(func=cmd_kit)

    sp = sub.add_parser("recipe", help="custom assets from recipes: new, info, build")
    sp.add_argument("action", choices=["new", "info", "build"])
    sp.add_argument("target", nargs="+", help="recipe files or custom/<name> assets; for new: NAME KIT/ASSET")
    sp.add_argument("--dir", default="recipes", help="where new writes the recipe (default %(default)s)")
    sp.add_argument("--variant", help="new: the base asset's variant")
    sp.add_argument("--variants", help="build: comma list of the recipe's variants")
    sp.add_argument("--seeds", help="build: seeds, e.g. 0-3 (default: the recipe's seed)")
    sp.add_argument("--clips", action="store_true", help="build: include the animations")
    sp.add_argument("--out", default="assets/custom")
    sp.add_argument("--style", default="textured", choices=["textured", "flat", "clay"])
    sp.add_argument("--tile", type=int, default=64, help="atlas tile size in pixels")
    sp.set_defaults(func=cmd_recipe)

    sp = sub.add_parser("gui", help="a local web GUI: browse, edit with a 3D preview, recipes, packs")
    sp.add_argument("--port", type=int, default=8765)
    sp.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    sp.add_argument("--recipes", default="recipes", help="where recipes are saved (default %(default)s)")
    sp.set_defaults(func=cmd_gui)

    sp = sub.add_parser("export", help="engine-ready bundles (glTF, Godot, raylib, pygame, Tiled, Phaser, libGDX)")
    sp.add_argument("--target", default="all", help="gltf, godot, raylib, pygame, tiled, phaser, libgdx, sheets "
                                                     "(comma list or all)")
    sp.add_argument("--out", default="export", help="output folder; each target gets a sub-folder (default %(default)s)")
    sp.add_argument("--views", default="all", help="2D views: side, iso, topdown (default all)")
    sp.add_argument("--kits", default="rts", help="kits to include: rts, roads, city (comma list or all; default rts)")
    sp.add_argument("--kinds", default="all", help="only these assets, e.g. tank,soldier,road,sign (default all)")
    sp.add_argument("--variants", default="all", help="only these variants, e.g. rifle,medium,factory,pine")
    sp.add_argument("--style", default="textured", choices=["textured", "flat", "clay"], help="atlas style")
    sp.add_argument("--seed", type=int, default=0)
    sp.add_argument("--scheme", default="woodland", choices=sorted(atlas.SCHEMES))
    sp.add_argument("--team", default="blue")
    sp.add_argument("--tile", type=int, default=64, help="model atlas tile size (default %(default)s)")
    sp.add_argument("--topdown-tile", type=int, default=64, help="top-down tile size in px; sprites use tile/4 px per m")
    sp.add_argument("--iso-tile", type=int, default=96, help="iso tile width in px (height is half)")
    sp.add_argument("--side-ppm", type=float, default=32.0, help="side-view pixels per metre (default %(default)s)")
    sp.add_argument("--map-size", type=int, default=64, help="tilemap cells across (default %(default)s)")
    sp.add_argument("--map-style", default="temperate")
    sp.add_argument("--players", type=int, default=2)
    sp.add_argument("--no-audio", action="store_true", help="skip the sound effects")
    sp.add_argument("--no-turrets", action="store_true", help="skip separate tank hull / turret sheets")
    sp.set_defaults(func=cmd_export)

    sp = sub.add_parser("all", help="everything with default options")
    common(sp)
    sp.set_defaults(func=None)

    args = p.parse_args(argv)
    start = time.time()
    if args.func is None:  # all
        out, tile = args.out, args.tile
        steps = [["textures", "--tile", str(tile), "--damaged"], ["models", "--tile", str(tile)],
                 ["sprites", "--tile", str(tile)], ["sfx"], ["music"], ["effects"], ["emblems"], ["ui", "--portraits", "all"],
                 ["map", "--glb"], ["map", "--style", "islands", "--players", "4"], ["faction"], ["names", "--json", os.path.join(out, "names.json")]]
        for c in steps:
            print(f"== {c[0]}")
            main(c + (["--out", out] if c[0] != "names" else []))
        print(f"done in {time.time() - start:.1f}s")
        return
    args.func(args)


if __name__ == "__main__":
    main()
