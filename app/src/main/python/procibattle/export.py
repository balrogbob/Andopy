"""Engine export formats for sprite sheets, tilesets and tilemaps.

Sheets (from views.sheet):
    json           procibattle's own layout: frames, animations, anchor, scale
    texturepacker  TexturePacker "JSON hash" with pivots and animations
                   (Phaser, PixiJS, Defold, Cocos, Solar2D, many custom loaders)
    godot          Godot 4 SpriteFrames .tres (AnimatedSprite2D), one
                   animation per clip and direction, e.g. "walk_e"
    libgdx         libGDX / TextureAtlas .atlas (regions named clip_direction, indexed)
    raylib         C header: Rectangle tables and animation records for raylib / C / C++

Tilesets (from tiles.tileset):
    tiled          Tiled .tsx with one Wang corner set per terrain (autotiling in the editor)
    godot          Godot 4 TileSet .tres (square or isometric)
    json, raylib   plain data

Tilemaps (a terrain.Map plus a tileset):
    tiled          Tiled .tmx: one tile layer per terrain, an object layer with
                   starts, resources and props (readable by pytmx, Godot and
                   raylib Tiled importers, and most engines' Tiled loaders)
    tmj            Tiled JSON map with the tileset embedded (Phaser, PixiJS, Excalibur...)
    json           layers as arrays plus objects in cell coordinates
    raylib         C header with the layer arrays

Paths inside Godot resources start at `res_root` (default "res://").
"""

import json
import os
import shutil
import struct
from xml.sax.saxutils import quoteattr

from . import pngio

SHEET_FORMATS = ["json", "texturepacker", "godot", "libgdx", "raylib"]
TILESET_FORMATS = ["json", "tiled", "godot", "raylib"]
MAP_FORMATS = ["json", "tiled", "tmj", "raylib"]


def _c_name(s):
    out = "".join(c if c.isalnum() else "_" for c in s)
    return out if not out[0].isdigit() else "_" + out


def sheet_frames(info):
    """[(animation, direction, frame_index, x, y, w, h)] for every cell of a sheet."""
    w, h = info["cell"]
    out = []
    for anim_name, a in info["animations"].items():
        for f in range(a["frames"]):
            for c, col in enumerate(info["columns"]):
                out.append((anim_name, col["direction"], f, c * w, (a["row"] + f) * h, w, h))
    return out


# --------------------------------------------------------------------------- sheets

def write_sheet(folder, name, img, info, formats=("json",), res_root="res://", res_dir=None):
    """Write a sprite sheet PNG and its descriptions. Returns the written paths.
    `img` is an RGBA array, or the path of the same sheet already written as a PNG
    (it is copied, which saves rendering it again for another engine)."""
    os.makedirs(folder, exist_ok=True)
    png = f"{name}.png"
    if isinstance(img, str):
        if os.path.abspath(img) != os.path.abspath(os.path.join(folder, png)):
            shutil.copyfile(img, os.path.join(folder, png))
        with open(img, "rb") as f:
            W, H = struct.unpack(">II", f.read(24)[16:24])  # the PNG IHDR chunk
    else:
        pngio.write_png(os.path.join(folder, png), img)
        W, H = img.shape[1], img.shape[0]
    written = [png]
    frames = sheet_frames(info)
    cw, ch = info["cell"]
    ax, ay = info["anchor"]
    for fmt in formats:
        if fmt == "json":
            data = dict(info, image=png, size=[W, H],
                        frames=[{"animation": a, "direction": d, "frame": i, "x": x, "y": y, "w": w, "h": h}
                                for a, d, i, x, y, w, h in frames])
            path = f"{name}.json"
            with open(os.path.join(folder, path), "w") as f:
                json.dump(data, f, indent=1)
        elif fmt == "texturepacker":
            tp = {"frames": {}, "animations": {}, "meta": {
                "app": "procibattle", "version": "1.0", "image": png, "format": "RGBA8888",
                "size": {"w": W, "h": H}, "scale": "1",
                "procibattle": {"ppm": info["ppm"], "view": info["view"], "anchor_px": [ax, ay]}}}
            for a, d, i, x, y, w, h in frames:
                key = f"{name}_{a}_{d}_{i:02d}"
                tp["frames"][key] = {"frame": {"x": x, "y": y, "w": w, "h": h}, "rotated": False, "trimmed": False,
                                     "spriteSourceSize": {"x": 0, "y": 0, "w": w, "h": h},
                                     "sourceSize": {"w": w, "h": h}, "pivot": {"x": ax / w, "y": ay / h}}
                tp["animations"].setdefault(f"{a}_{d}", []).append(key)
            path = f"{name}.tp.json"
            with open(os.path.join(folder, path), "w") as f:
                json.dump(tp, f, indent=1)
        elif fmt == "godot":
            path = f"{name}.tres"
            with open(os.path.join(folder, path), "w") as f:
                f.write(_godot_sprite_frames(png, frames, info, res_root, res_dir))
        elif fmt == "libgdx":
            lines = [png, f"size: {W}, {H}", "format: RGBA8888", "filter: Linear, Linear", "repeat: none"]
            for a, d, i, x, y, w, h in frames:
                lines += [f"{a}_{d}", "  rotate: false", f"  xy: {x}, {y}", f"  size: {w}, {h}",
                          f"  orig: {w}, {h}", "  offset: 0, 0", f"  index: {i}"]
            path = f"{name}.atlas"
            with open(os.path.join(folder, path), "w") as f:
                f.write("\n" + "\n".join(lines) + "\n")
        elif fmt == "raylib":
            path = f"{name}.h"
            with open(os.path.join(folder, path), "w") as f:
                f.write(_raylib_sheet_header(name, png, frames, info))
        else:
            raise ValueError(f"unknown sheet format {fmt!r}: use {SHEET_FORMATS}")
        written.append(path)
    return written


def _godot_sprite_frames(png, frames, info, res_root, res_dir):
    tex_path = f"{res_root}{res_dir + '/' if res_dir else ''}{png}"
    subs, anims = [], {}
    for k, (a, d, i, x, y, w, h) in enumerate(frames):
        subs.append(f'[sub_resource type="AtlasTexture" id="AtlasTexture_{k}"]\natlas = ExtResource("1_tex")\n'
                    f'region = Rect2({x}, {y}, {w}, {h})\n')
        anims.setdefault(f"{a}_{d}", []).append(k)
    blocks = []
    for key, ids in anims.items():
        a = info["animations"][key.rsplit("_", 1)[0]]
        frames_txt = ", ".join('{\n"duration": 1.0,\n"texture": SubResource("AtlasTexture_%d")\n}' % k for k in ids)
        blocks.append('{\n"frames": [%s],\n"loop": %s,\n"name": &"%s",\n"speed": %.1f\n}'
                      % (frames_txt, "true" if a["loop"] else "false", key, float(a["fps"] or 1)))
    head = (f'[gd_resource type="SpriteFrames" load_steps={len(subs) + 2} format=3]\n\n'
            f'[ext_resource type="Texture2D" path="{tex_path}" id="1_tex"]\n\n')
    meta = (f'metadata/anchor = Vector2({info["anchor"][0]}, {info["anchor"][1]})\n'
            f'metadata/cell = Vector2i({info["cell"][0]}, {info["cell"][1]})\n'
            f'metadata/ppm = {float(info["ppm"])}\n')
    return head + "\n".join(subs) + "\n[resource]\nanimations = [" + ", ".join(blocks) + "]\n" + meta


def _raylib_sheet_header(name, png, frames, info):
    n = _c_name(name).upper()
    lines = [f"// {name}: generated by procibattle. Load the texture with LoadTexture(\"{png}\").",
             "#pragma once", "#include \"raylib.h\"", "",
             f"#define {n}_CELL_W {info['cell'][0]}", f"#define {n}_CELL_H {info['cell'][1]}",
             f"#define {n}_ANCHOR_X {info['anchor'][0]:.1f}f", f"#define {n}_ANCHOR_Y {info['anchor'][1]:.1f}f",
             f"#define {n}_PPM {float(info['ppm']):.3f}f", f"#define {n}_DIRECTIONS {len(info['columns'])}", "",
             "// directions (columns): " + ", ".join(f"{c['direction']}={i}" for i, c in enumerate(info["columns"])),
             "#ifndef PROCIBATTLE_ANIM_T", "#define PROCIBATTLE_ANIM_T",
             "typedef struct { const char *name; int first; int frames; float fps; bool loop; } ProcibattleAnim;",
             "#endif", "",
             f"// frame rectangle for (animation frame f, direction d) = {_c_name(name)}_frames[(first + f) * {n}_DIRECTIONS + d]",
             f"static const Rectangle {_c_name(name)}_frames[] = {{"]
    for a, d, i, x, y, w, h in frames:
        lines.append(f"    {{ {x}, {y}, {w}, {h} }},  // {a} {d} {i}")
    lines += ["};", "", f"static const ProcibattleAnim {_c_name(name)}_anims[] = {{"]
    for k, a in info["animations"].items():
        lines.append(f"    {{ \"{k}\", {a['row']}, {a['frames']}, {float(a['fps'] or 1):.1f}f, "
                     f"{'true' if a['loop'] else 'false'} }},")
    lines += ["};", f"#define {n}_ANIM_COUNT {len(info['animations'])}", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------- tilesets

TERRAIN_COLOURS = {"water": "#244a78", "shallows": "#3c6e96", "sand": "#d2be8c", "mud": "#5a4a34",
                   "dirt": "#806442", "grass": "#5c8838", "forest": "#305c2a", "rock": "#7c7870", "snow": "#ecf0f6"}


def write_tileset(folder, name, ts, formats=("json",), res_root="res://", res_dir=None):
    from .tiles import COLUMNS

    os.makedirs(folder, exist_ok=True)
    png = f"{name}.png"
    img = ts["image"]
    pngio.write_png(os.path.join(folder, png), img)
    tw, th = ts["tile_width"], ts["tile_height"]
    count = len(ts["terrains"]) * COLUMNS
    written = [png]
    for fmt in formats:
        if fmt == "json":
            path = f"{name}.json"
            data = {k: v for k, v in ts.items() if k != "image"}
            data.update(image=png, tilecount=count,
                        id_rule="id = terrain_row * columns + corner_mask (NW=1, NE=2, SE=4, SW=8); "
                                "16 and 17 are full variants; column 0 is empty")
            with open(os.path.join(folder, path), "w") as f:
                json.dump(data, f, indent=1)
        elif fmt == "tiled":
            path = f"{name}.tsx"
            with open(os.path.join(folder, path), "w") as f:
                f.write(_tsx(name, png, ts, count, img.shape))
        elif fmt == "godot":
            path = f"{name}.tres"
            tex = f"{res_root}{res_dir + '/' if res_dir else ''}{png}"
            cells = "\n".join(f"{c}:{r}/0 = 0" for r in range(len(ts["terrains"])) for c in range(1, COLUMNS))
            iso = ts["view"] == "iso"
            shape = "tile_shape = 1\ntile_layout = 5\n" if iso else ""  # isometric, diamond-down layout
            with open(os.path.join(folder, path), "w") as f:
                f.write(f'[gd_resource type="TileSet" load_steps=3 format=3]\n\n'
                        f'[ext_resource type="Texture2D" path="{tex}" id="1_tex"]\n\n'
                        f'[sub_resource type="TileSetAtlasSource" id="TileSetAtlasSource_1"]\n'
                        f'texture = ExtResource("1_tex")\ntexture_region_size = Vector2i({tw}, {th})\n{cells}\n\n'
                        f'[resource]\n{shape}tile_size = Vector2i({tw}, {th})\n'
                        f'sources/0 = SubResource("TileSetAtlasSource_1")\n')
        elif fmt == "raylib":
            path = f"{name}.h"
            n = _c_name(name).upper()
            with open(os.path.join(folder, path), "w") as f:
                f.write(f"// {name}: generated by procibattle. Load with LoadTexture(\"{png}\").\n#pragma once\n"
                        f"#define {n}_TILE_W {tw}\n#define {n}_TILE_H {th}\n#define {n}_COLUMNS {COLUMNS}\n"
                        f"#define {n}_ISO {1 if ts['view'] == 'iso' else 0}\n"
                        f"// source rectangle of tile id t: x = (t % COLUMNS) * TILE_W, y = (t / COLUMNS) * TILE_H\n"
                        f"// terrain rows: {', '.join(ts['terrains'])}\n")
        else:
            raise ValueError(f"unknown tileset format {fmt!r}: use {TILESET_FORMATS}")
        written.append(path)
    return written


def _tsx(name, png, ts, count, shape):
    from .tiles import COLUMNS

    tw, th = ts["tile_width"], ts["tile_height"]
    out = [f'<?xml version="1.0" encoding="UTF-8"?>',
           f'<tileset version="1.10" tiledversion="1.10.2" name={quoteattr(name)} tilewidth="{tw}" '
           f'tileheight="{th}" tilecount="{count}" columns="{COLUMNS}">']
    if ts["view"] == "iso":
        out.append(f' <grid orientation="isometric" width="{tw}" height="{th}"/>')
    out.append(f' <image source={quoteattr(png)} width="{shape[1]}" height="{shape[0]}"/>')
    out.append(" <wangsets>")
    for r, terrain in enumerate(ts["terrains"]):
        out.append(f'  <wangset name={quoteattr(terrain)} type="corner" tile="{r * COLUMNS + 15}">')
        out.append(f'   <wangcolor name={quoteattr(terrain)} color="{TERRAIN_COLOURS.get(terrain, "#808080")}" '
                   f'tile="{r * COLUMNS + 15}" probability="1"/>')
        for mask in range(1, 16):
            # Tiled wangid: top, top-right, right, bottom-right, bottom, bottom-left, left, top-left
            ne, se, sw, nw = (mask >> 1) & 1, (mask >> 2) & 1, (mask >> 3) & 1, mask & 1
            out.append(f'   <wangtile tileid="{r * COLUMNS + mask}" wangid="0,{ne},0,{se},0,{sw},0,{nw}"/>')
        out.append("  </wangset>")
    out.append(" </wangsets>")
    out.append("</tileset>")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- tilemaps

def map_objects(game_map):
    """Starts, resources and props as plain dicts in cell coordinates."""
    objs = [{"type": "start", "x": x + 0.5, "y": y + 0.5, "player": i} for i, (x, y) in enumerate(game_map.starts)]
    objs += [{"type": "resource", "x": r["x"] + 0.5, "y": r["y"] + 0.5, "resource": r["type"], "amount": r["amount"],
              "owner": -1 if r["owner"] is None else r["owner"]} for r in game_map.resources]
    objs += [{"type": "prop", "x": p["x"], "y": p["y"], "prop": p["prop"], "rotation": p["rotation"],
              "seed": p["seed"]} for p in game_map.props]
    return objs


def write_tilemap(folder, name, game_map, ts, tileset_file, layers=None, formats=("json",)):
    """Write a map for a tileset already written as `tileset_file` (its .tsx for Tiled)."""
    from .tiles import map_layers

    os.makedirs(folder, exist_ok=True)
    layers = layers or map_layers(game_map, ts, seed=game_map.seed)
    n = game_map.size
    tw, th = ts["tile_width"], ts["tile_height"]
    iso = ts["view"] == "iso"
    objs = map_objects(game_map)
    written = []
    for fmt in formats:
        if fmt == "json":
            path = f"{name}.json"
            data = {"name": game_map.name, "width": n, "height": n, "tile_width": tw, "tile_height": th,
                    "orientation": "isometric" if iso else "orthogonal", "tileset": tileset_file,
                    "layers": layers, "objects": objs, "empty": -1,
                    "walkable": game_map.walkable.astype(int).tolist(),
                    "buildable": game_map.buildable.astype(int).tolist()}
            with open(os.path.join(folder, path), "w") as f:
                json.dump(data, f, separators=(",", ":"))
        elif fmt == "tiled":
            path = f"{name}.tmx"
            with open(os.path.join(folder, path), "w") as f:
                f.write(_tmx(game_map, layers, ts, tileset_file, objs))
        elif fmt == "tmj":
            path = f"{name}.tmj"
            with open(os.path.join(folder, path), "w") as f:
                json.dump(_tmj(game_map, layers, ts, tileset_file, objs), f, separators=(",", ":"))
        elif fmt == "raylib":
            path = f"{name}.h"
            cn = _c_name(name)
            out = [f"// {game_map.name}: generated by procibattle. -1 = no tile in this layer.", "#pragma once",
                   f"#define {cn.upper()}_W {n}", f"#define {cn.upper()}_H {n}",
                   f"#define {cn.upper()}_LAYERS {len(layers)}",
                   f"// layers bottom to top: {', '.join(l['terrain'] for l in layers)}",
                   f"static const short {cn}_tiles[{len(layers)}][{n}][{n}] = {{"]
            for layer in layers:
                out.append("  {" + ",\n   ".join("{" + ",".join(str(v) for v in row) + "}" for row in layer["data"])
                           + "},")
            out.append("};")
            with open(os.path.join(folder, path), "w") as f:
                f.write("\n".join(out) + "\n")
        else:
            raise ValueError(f"unknown map format {fmt!r}: use {MAP_FORMATS}")
        written.append(path)
    return written


def _tmx(game_map, layers, ts, tileset_file, objs):
    n = game_map.size
    tw, th = ts["tile_width"], ts["tile_height"]
    iso = ts["view"] == "iso"
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<map version="1.10" tiledversion="1.10.2" orientation="{"isometric" if iso else "orthogonal"}" '
           f'renderorder="right-down" width="{n}" height="{n}" tilewidth="{tw}" tileheight="{th}" infinite="0" '
           f'nextlayerid="{len(layers) + 2}" nextobjectid="{len(objs) + 1}">',
           ' <properties>', f'  <property name="name" value={quoteattr(game_map.name)}/>',
           f'  <property name="seed" type="int" value="{int(game_map.seed)}"/>',
           f'  <property name="style" value={quoteattr(game_map.style)}/>', ' </properties>',
           f' <tileset firstgid="1" source={quoteattr(tileset_file)}/>']
    for i, layer in enumerate(layers):
        csv = ",\n".join(",".join(str(v + 1 if v >= 0 else 0) for v in row) for row in layer["data"])
        out += [f' <layer id="{i + 1}" name={quoteattr(layer["terrain"])} width="{n}" height="{n}">',
                f'  <data encoding="csv">\n{csv}\n</data>', ' </layer>']
    # object coordinates: orthogonal maps use pixels; isometric maps use tile-height units on both axes
    ux, uy = (tw, th) if not iso else (th, th)
    out.append(f' <objectgroup id="{len(layers) + 1}" name="objects">')
    reserved = ("x", "y", "type", "rotation", "name", "id")  # Tiled object attributes, not properties
    for k, o in enumerate(objs):
        label = o.get("prop") or o.get("resource") or f"player {o.get('player')}"
        props = "".join(f'<property name="{key}" value={quoteattr(str(v))}/>' for key, v in o.items()
                        if key not in reserved)
        rot = f' rotation="{o["rotation"]}"' if "rotation" in o else ""
        out.append(f'  <object id="{k + 1}" name={quoteattr(str(label))} type="{o["type"]}" '
                   f'x="{o["x"] * ux:.1f}" y="{o["y"] * uy:.1f}"{rot}><point/><properties>{props}</properties></object>')
    out += [" </objectgroup>", "</map>"]
    return "\n".join(out) + "\n"


def _tmj(game_map, layers, ts, tileset_file, objs):
    from .tiles import COLUMNS

    n = game_map.size
    tw, th = ts["tile_width"], ts["tile_height"]
    iso = ts["view"] == "iso"
    image = os.path.splitext(tileset_file)[0] + ".png"
    rows = len(ts["terrains"])
    tileset = {"firstgid": 1, "name": os.path.splitext(os.path.basename(tileset_file))[0], "image": image,
               "imagewidth": COLUMNS * tw, "imageheight": rows * th, "tilewidth": tw, "tileheight": th,
               "columns": COLUMNS, "tilecount": COLUMNS * rows, "margin": 0, "spacing": 0}
    ux, uy = (tw, th) if not iso else (th, th)
    data_layers = [{"id": i + 1, "name": l["terrain"], "type": "tilelayer", "width": n, "height": n, "x": 0, "y": 0,
                    "opacity": 1, "visible": True,
                    "data": [v + 1 if v >= 0 else 0 for row in l["data"] for v in row]} for i, l in enumerate(layers)]
    objects = []
    for k, o in enumerate(objs):
        objects.append({"id": k + 1, "name": str(o.get("prop") or o.get("resource") or f"player {o.get('player')}"),
                        "type": o["type"], "x": o["x"] * ux, "y": o["y"] * uy, "point": True,
                        "rotation": o.get("rotation", 0), "width": 0, "height": 0, "visible": True,
                        "properties": [{"name": key, "type": "string", "value": str(v)} for key, v in o.items()
                                       if key not in ("x", "y", "type", "rotation", "name", "id")]})
    data_layers.append({"id": len(layers) + 1, "name": "objects", "type": "objectgroup", "objects": objects,
                        "opacity": 1, "visible": True, "x": 0, "y": 0, "draworder": "topdown"})
    return {"type": "map", "version": "1.10", "tiledversion": "1.10.2", "orientation": "isometric" if iso else
            "orthogonal", "renderorder": "right-down", "width": n, "height": n, "tilewidth": tw, "tileheight": th,
            "infinite": False, "nextlayerid": len(layers) + 2, "nextobjectid": len(objs) + 1,
            "properties": [{"name": "name", "type": "string", "value": game_map.name}],
            "tilesets": [tileset], "layers": data_layers}
