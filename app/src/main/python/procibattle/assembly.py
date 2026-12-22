"""Sockets, attaching models together, prefabs and colliders.

Sockets are named attachment points stored in model.meta["sockets"]:

    {"top": {"part": "body", "pos": [x, y, z], "normal": [...], "up": [...], "size": 0.2}}

`pos` is in the part's own space, `normal` points out of the surface and `up`
is a reference direction across it (it fixes the spin). Exporters write each
socket as an empty node named "socket_<name>" under its part, with +Y along
the normal and +Z along up, so engines can attach things there too.

attach() snaps one model's socket onto another's, facing each other: the
attached model's parts become children of the socket's part (keeping their
pivots, so pistons and rotors still animate). place() puts a whole model
into a scene model (a prefab) under one group node. Both share the meshes of
what they add, and the GLB exporters write a shared mesh once, so a prefab
with a hundred bolts stores one bolt.

Colliders are boxes in part space, in model.meta["colliders"]: assets can
set their own, otherwise colliders() makes one box per part.

Standard library only.
"""

import copy
import math

from . import atlas
from .mesh import IDENTITY, Mesh, Model, apply, compose, cross, dot, matmul, mul, normalize, scale, sub


# --------------------------------------------------------------------------- matrices

def matrix_to_euler(m):
    """(rx, ry, rz) with euler(rx, ry, rz) == the rotation part of m."""
    sy = -m[2][0]
    sy = max(-1.0, min(1.0, sy))
    ry = math.asin(sy)
    if abs(sy) < 0.999999:
        rx = math.atan2(m[2][1], m[2][2])
        rz = math.atan2(m[1][0], m[0][0])
    else:  # gimbal lock: put everything in rz
        rx = 0.0
        rz = math.atan2(-m[0][1], m[1][1])
    return (rx, ry, rz)


def invert_rigid(m):
    r = [[m[j][i] for j in range(3)] for i in range(3)]
    t = [-(r[i][0] * m[0][3] + r[i][1] * m[1][3] + r[i][2] * m[2][3]) for i in range(3)]
    return [r[0] + [t[0]], r[1] + [t[1]], r[2] + [t[2]], [0.0, 0.0, 0.0, 1.0]]


def frame(pos, normal, up=None):
    """A matrix whose +Y is `normal`, +Z is `up` (made perpendicular) and origin is pos."""
    y = normalize(normal)
    if up is None or abs(dot(normalize(up), y)) > 0.999:
        up = (0.0, 0.0, 1.0) if abs(y[2]) < 0.9 else (1.0, 0.0, 0.0)
    z = normalize(sub(up, mul(y, dot(up, y))))
    x = cross(y, z)
    return [[x[0], y[0], z[0], pos[0]], [x[1], y[1], z[1], pos[1]], [x[2], y[2], z[2], pos[2]],
            [0.0, 0.0, 0.0, 1.0]]


def _rot_about_y(a):
    c, s = math.cos(a), math.sin(a)
    return [[c, 0.0, s, 0.0], [0.0, 1.0, 0.0, 0.0], [-s, 0.0, c, 0.0], [0.0, 0.0, 0.0, 1.0]]


FLIP = [[-1.0, 0.0, 0.0, 0.0], [0.0, -1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]  # 180 deg about Z


# --------------------------------------------------------------------------- sockets

def add_socket(model, name, pos, normal, up=None, part=None, size=0.1, kind=None):
    """Add a socket (see the module docstring). part defaults to the first part."""
    part = part or next(iter(model.parts))
    if up is None:
        y = normalize(normal)
        up = (0.0, 0.0, 1.0) if abs(y[2]) < 0.9 else (0.0, 1.0, 0.0)
    s = {"part": part, "pos": [round(float(c), 5) for c in pos], "normal": [round(float(c), 5) for c in normalize(normal)],
         "up": [round(float(c), 5) for c in normalize(up)], "size": round(float(size), 4)}
    if kind:
        s["kind"] = kind
    model.meta.setdefault("sockets", {})[name] = s
    return s


def sockets(model):
    return model.meta.get("sockets", {})


def socket_matrix(model, name, world=True):
    """The socket's frame (see frame()); in model space, or in its part's space."""
    s = sockets(model)[name]
    local = frame(s["pos"], s["normal"], s["up"])
    return matmul(model.world_matrix(s["part"]), local) if world else local


def attach(base, base_socket, other, other_socket, spin=0.0, prefix=None):
    """Snap other's socket onto base's socket (face to face, `up` directions
    matching, then turned `spin` radians about the socket normal). other's
    parts are added to base, named prefix + part name, under the socket's
    part. The two sockets used are removed; other's remaining sockets are
    added (prefixed) so you can keep building. Returns base."""
    if base_socket not in sockets(base):
        raise ValueError(f"{base.name} has no socket {base_socket!r}: {sorted(sockets(base))}")
    if other_socket not in sockets(other):
        raise ValueError(f"{other.name} has no socket {other_socket!r}: {sorted(sockets(other))}")
    prefix = prefix if prefix is not None else _unique_prefix(base, other.name)
    lay = base.meta.get("atlas")
    if lay and other.meta.get("atlas") not in (None, lay):  # from another atlas: use this one's materials
        other = retarget(other, lay)
    sa = sockets(base)[base_socket]
    parent = sa["part"]
    a_local = socket_matrix(base, base_socket, world=False)  # in the parent part's space
    b = socket_matrix(other, other_socket)
    t = compose(a_local, FLIP, _rot_about_y(spin), invert_rigid(b))  # other's model space -> parent's part space
    _graft(base, other, prefix, parent, t)
    del base.meta["sockets"][base_socket]
    for name, s in sockets(other).items():
        if name == other_socket:
            continue
        s2 = dict(s, part=prefix + s["part"])
        base.meta.setdefault("sockets", {})[prefix + name] = s2
    for key in ("joints",):  # movable parts keep working after attaching
        for j in other.meta.get(key, []):
            base.meta.setdefault(key, []).append(dict(j, part=prefix + j["part"]))
    base.meta.setdefault("attached", []).append(
        {"prefix": prefix, "socket": base_socket, "model": other.name,
         **{k: other.meta[k] for k in ("kit", "asset", "variant", "seed") if k in other.meta}})
    return base


def _unique_prefix(model, name):
    k = 1
    while any(p.startswith(f"{name}_{k}/") for p in model.parts):
        k += 1
    return f"{name}_{k}/"


def _graft(base, other, prefix, parent, t):
    """Add other's parts to base; other's roots get transform t (other model
    space -> parent part space) composed with their own local matrix."""
    for name, part in other.parts.items():
        if part.parent is None:
            m = matmul(t, part.local_matrix())
            offset = (m[0][3], m[1][3], m[2][3])
            rot = matrix_to_euler(m)
            base.add(prefix + name, part.mesh, offset, rot, parent)
        else:
            base.add(prefix + name, part.mesh, part.offset, part.rot, prefix + part.parent)


# --------------------------------------------------------------------------- scaling

def _rotation(m):
    return [m[0][:3] + [0.0], m[1][:3] + [0.0], m[2][:3] + [0.0], [0.0, 0.0, 0.0, 1.0]]


def _box_through(m, center, size):
    """The bounds (center, size) of a box after the linear map m."""
    pts = [apply(m, tuple(center[i] + size[i] / 2 * s[i] for i in range(3)))
           for s in [(a, b, c) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return [round((lo[i] + hi[i]) / 2, 4) for i in range(3)], [round(hi[i] - lo[i], 4) for i in range(3)]


def scaled(model, s):
    """A copy of model scaled by s (a number or (x, y, z)) about its origin.
    Parts keep their rotations and their pivots move with the scale, so
    joints still turn about the right points; the scale is baked into each
    part's mesh. Sockets and colliders are scaled too."""
    sx, sy, sz = (s, s, s) if isinstance(s, (int, float)) else s
    big = scale(sx, sy, sz)
    inv = scale(1.0 / sx, 1.0 / sy, 1.0 / sz)
    out = Model(model.name, copy.deepcopy(model.meta))
    worlds = {n: model.world_matrix(n) for n in model.parts}
    local = {}  # part -> (linear map of its space, inverse transpose)
    for name, part in model.parts.items():
        w = worlds[name]
        r = _rotation(w)
        local[name] = (compose(invert_rigid(r), big, r), compose(invert_rigid(r), inv, r))
        p = apply(big, (w[0][3], w[1][3], w[2][3]))
        if part.parent is None:
            offset = p
        else:
            pw = worlds[part.parent]
            offset = apply(invert_rigid(_rotation(pw)), sub(p, apply(big, (pw[0][3], pw[1][3], pw[2][3]))))
        out.add(name, part.mesh.transformed(local[name][0]), offset, part.rot, part.parent)
    mean = abs(sx * sy * sz) ** (1.0 / 3.0)
    for sock in out.meta.get("sockets", {}).values():
        x, xt = local[sock["part"]]
        sock["pos"] = [round(c, 5) for c in apply(x, sock["pos"])]
        sock["normal"] = [round(c, 5) for c in normalize(apply(xt, sock["normal"]))]
        sock["up"] = [round(c, 5) for c in normalize(apply(x, sock["up"]))]
        sock["size"] = round(sock["size"] * mean, 4)
    for c in out.meta.get("colliders", []):
        c["center"], c["size"] = _box_through(local[c["part"]][0], c["center"], c["size"])
    return out


# --------------------------------------------------------------------------- prefabs

def scene(name, layout="rts", **meta):
    """An empty prefab: place() models into it, export it like any model."""
    m = Model(name, dict(meta, atlas=layout, kind="prefab", instances=[]))
    return m


def place(scene_model, model, pos=(0.0, 0.0, 0.0), turn=0.0, name=None, rot=None):
    """Put `model` into a prefab at pos, turned `turn` radians about y (or
    with a full euler `rot`). Its parts go under a group node called `name`;
    its sockets, joints and colliders come along, renamed to match.
    Models in another atlas layout are retargeted to the prefab's layout."""
    lay = scene_model.meta.get("atlas", "rts")
    if model.meta.get("atlas", "rts") != lay:
        model = retarget(model, lay)
    name = name or _unique_name(scene_model, model.name)
    rot = tuple(rot) if rot is not None else (0.0, turn, 0.0)
    scene_model.add(name, Mesh(), tuple(pos), rot)
    _graft(scene_model, model, name + "/", name, IDENTITY)
    inst = {"name": name, "pos": [round(c, 4) for c in pos], "rot": [round(c, 5) for c in rot], "model": model.name}
    inst.update({k: model.meta[k] for k in ("kit", "asset", "variant", "seed", "params") if k in model.meta})
    scene_model.meta.setdefault("instances", []).append(inst)
    for sname, s in sockets(model).items():
        scene_model.meta.setdefault("sockets", {})[f"{name}/{sname}"] = dict(s, part=f"{name}/{s['part']}")
    for j in model.meta.get("joints", []):
        scene_model.meta.setdefault("joints", []).append(dict(j, part=f"{name}/{j['part']}"))
    for c in colliders(model):
        scene_model.meta.setdefault("colliders", []).append(dict(c, part=f"{name}/{c['part']}"))
    return name


def pose(model, values):
    """Set movable parts: values maps a joint's part name to an amount (an
    angle in radians for "rotate" joints, metres for "slide" joints) applied
    on top of the part's rest pose (stored the first time)."""
    for j in model.meta.get("joints", []):
        if j["part"] not in values:
            continue
        part = model.parts[j["part"]]
        rest = j.setdefault("rest", [list(part.offset), list(part.rot)])
        amount = values[j["part"]]
        axis = {"x": 0, "y": 1, "z": 2}[j["axis"]]
        if j.get("type", "rotate") == "rotate":
            rot = list(rest[1])
            rot[axis] += amount
            part.rot = tuple(rot)
        else:
            off = list(rest[0])
            off[axis] += amount
            part.offset = tuple(off)
    return model


def joint_clips(build, frames=8, fps=8, name="work"):
    """A looping clip that moves every joint of build() through its range:
    each joint swings with its own phase, so assemblies look busy."""
    models = []
    for i in range(frames):
        m = build()
        if any(m is x for x in models):  # build() handed back the same model: pose a copy
            m = copy.deepcopy(m)
        t = i / frames
        values = {}
        for k, j in enumerate(m.meta.get("joints", [])):
            lo, hi = j.get("range", (-0.5, 0.5))
            mid, amp = (lo + hi) / 2, (hi - lo) / 2
            if j.get("spin"):
                values[j["part"]] = j["spin"] * t
            else:
                values[j["part"]] = mid + amp * math.sin(2 * math.pi * (t + k * 0.17))
        models.append(pose(m, values))
    return {"idle": {"models": [build()], "fps": 1, "loop": True, "rigid": True},
            name: {"models": models, "fps": fps, "loop": True, "rigid": True}}


def _unique_name(model, base):
    k = 1
    while f"{base}_{k}" in model.parts:
        k += 1
    return f"{base}_{k}"


# --------------------------------------------------------------------------- retargeting materials

# where a material is missing from a layout, the first of these that it has is used
FALLBACK = {
    "panel_light": ["plaster", "metal"], "panel_dark": ["gunmetal"], "panel_lines": ["metal"],
    "plate_bolted": ["metal"], "tread_plate": ["grate_floor", "metal"], "vent": ["grille"], "louvre": ["grille"],
    "hex_mesh": ["grille"], "carbon": ["gunmetal", "rubber"], "chrome": ["metal"], "brass": ["metal"],
    "copper": ["rust", "metal"], "gold": ["metal"], "bronze": ["rust", "metal"],
    "paint_red": ["car_red", "awning_red", "metal"], "paint_yellow": ["car_yellow", "hazard", "metal"],
    "paint_blue": ["car_blue", "metal"], "paint_white": ["white_paint", "car_white", "plaster"],
    "paint_green": ["car_green", "plastic_green", "metal"], "paint_orange": ["orange", "metal"],
    "paint_black": ["car_black", "gunmetal"], "decal_marks": ["metal"], "screen": ["glow"],
    "light_strip": ["glow"], "rune_glow": ["glow"], "fire": ["glow"], "crystal": ["glass"],
    "stained_glass": ["window", "glass"], "marble": ["plaster", "concrete"],
    "sandstone": ["plaster", "stone", "desert"],
    "ashlar": ["stone", "brick"], "carved": ["stone"], "slate": ["roof_tile", "roof_metal"],
    "moss_stone": ["stone", "rock"], "dark_wood": ["planks", "crate"], "oak": ["planks", "crate"], "iron": ["gunmetal"],
    "leather": ["canvas"], "cloth_red": ["awning_red", "canvas"], "cloth_blue": ["awning_blue", "canvas"],
    "bone": ["plaster"], "hose": ["rubber"], "cable": ["rubber"],
    "asphalt": ["concrete"], "paving": ["concrete", "pad_concrete"], "kerb": ["concrete"],
    "road_white": ["white_paint", "plaster"],
    "car_red": ["paint_red"], "car_blue": ["paint_blue"], "car_white": ["paint_white"],
    "car_black": ["paint_black"], "car_yellow": ["paint_yellow"], "car_silver": ["chrome", "metal"],
    "car_green": ["paint_green"], "white_paint": ["paint_white"], "orange": ["paint_orange"],
    "lamp_red": ["glow"], "lamp_amber": ["glow"], "lamp_green": ["glow"], "lamp_white": ["glow"],
    "neon_pink": ["glow"], "neon_cyan": ["glow"],
    # modern buildings (the "modern" layout) in other atlases
    "carpet_grey": ["rug", "concrete"], "carpet_blue": ["rug", "concrete"], "carpet_tile": ["rug", "concrete"],
    "floor_tile": ["paving", "plaster"], "tile_dark": ["flagstone_dark", "asphalt", "concrete"],
    "terrazzo": ["marble", "paving", "concrete"], "laminate": ["wood_light", "planks"], "parquet": ["oak", "planks"],
    "lino": ["plaster", "concrete"], "drywall": ["plaster"], "paint_cream": ["plaster"], "paint_sage": ["plaster"],
    "paint_slate": ["plaster"], "paint_accent": ["brick", "plaster"], "ceiling_tile": ["plaster"],
    "light_panel": ["lamp_white", "glow"], "wood_veneer": ["wood_light", "oak", "planks"],
    "door_flush": ["door", "planks"], "door_glass": ["glass"], "lift_door": ["steel", "metal"],
    "lift_panel": ["steel", "metal"], "exit_sign": ["lamp_green", "glow"], "floor_sign": ["sign_info", "metal"],
    "logo_wall": ["billboard", "gunmetal"], "fabric_grey": ["canvas"], "fabric_blue": ["cloth_blue", "canvas"],
    "fabric_teal": ["cloth_green", "canvas"], "fabric_mustard": ["canvas"], "linen": ["canvas", "plaster"],
    "duvet": ["cloth_blue", "canvas"], "monitor": ["screen", "glow"], "tv_screen": ["gunmetal"],
    "whiteboard": ["white_paint", "plaster"], "corkboard": ["planks"], "artwork": ["poster", "canvas"],
    "artwork_2": ["poster", "canvas"], "appliance": ["white_paint", "plaster"], "countertop": ["stone", "concrete"],
    "kitchen_tile": ["wall_tile", "plaster"], "bath_tile": ["pool_tile", "wall_tile", "plaster"],
    "mirror": ["glass"], "porcelain": ["white_paint", "plaster"], "mailbox": ["steel", "metal"],
    "render": ["plaster"], "cladding": ["concrete"], "spandrel": ["office_glass", "glass"],
    "steel": ["metal"], "terracotta": ["brick"],
    # sports grounds (the "sports" layout) in other atlases
    "turf": ["lawn", "grass"], "infield_dirt": ["dirt", "sand", "track_red"], "clay_court": ["track_red", "brick"],
    "rink_ice": ["ice", "snow", "plaster"], "court_blue": ["plastic_blue", "paint_blue", "cloth_blue"],
    "court_green": ["plastic_green", "lawn"], "pool_water": ["water"], "pool_lining": ["pool_tile", "bath_tile"],
    "lane_lines": ["pool_tile", "bath_tile"], "stadium_seats": ["plastic_blue", "fabric_blue"],
    "crowd": ["cloth_red", "canvas"], "jumbotron": ["screen", "tv_screen", "glow"], "ad_board": ["poster", "billboard"],
    "team_crest": ["pennant", "poster"], "rink_boards": ["white_paint", "plaster"],
    "yard_numbers": ["road_white", "white_paint"], "net_white": ["netting", "chainlink"],
    "padding": ["plastic_blue", "cloth_blue"], "stadium_sign": ["school_sign", "billboard", "poster"],
    "beach_sand": ["sand"], "gym_floor": ["laminate", "wood_light"], "track_red": ["brick", "paint_red"],
    "scoreboard": ["screen", "glow"],
    "race_red": ["car_red", "paint_red", "cloth_red"], "race_blue": ["car_blue", "paint_blue", "cloth_blue"],
    "race_green": ["car_green", "paint_green", "cloth_green"], "race_orange": ["orange", "cloth_orange"],
    "race_purple": ["cloth_purple", "paint_purple"], "race_silver": ["chrome", "silver", "metal"],
    # sports equipment (kits/sportsgear.py) in other atlases
    "ball_orange": ["cloth_orange", "orange", "leather"], "ball_leather": ["leather", "leather_dark", "suede"],
    "ball_white": ["cloth_white", "paint_white", "white_paint"], "felt_yellow": ["cloth_yellow", "paint_yellow"],
    "bowling_swirl": ["gem_blue", "plastic_blue", "cloth_blue"], "rubber_black": ["rubber", "tyre", "paint_black"],
    "grip_tape": ["rubber_black", "rubber", "paint_black"], "foam_mat": ["padding", "plastic_blue", "cloth_blue"],
    "string_bed": ["net_white", "netting", "chainlink"],
    "netting": ["net_white", "chainlink", "rope"], "plastic_blue": ["paint_blue", "cloth_blue"],
    # instruments and the tabletop layout's woods and plastics (kits/instruments.py) in other atlases
    "spruce_top": ["wood_light", "pine", "plank", "cloth_tan"], "maple": ["wood_light", "pine", "plank"],
    "rosewood": ["dark_wood", "wood_dark", "leather_dark"], "mahogany": ["dark_wood", "wood_dark", "leather_red"],
    "walnut": ["dark_wood", "wood_dark", "wood"], "ebony": ["paint_black", "cloth_black", "dark_wood"],
    "sunburst": ["leather_red", "dark_wood", "wood"], "ivory": ["bone", "paint_white", "cloth_white"],
    "piano_keys": ["paint_white", "bone", "cloth_white"], "piano_black": ["paint_black", "cloth_black", "gunmetal"],
    "drum_head": ["cloth_white", "paint_white", "linen"], "drum_shell": ["paint_red", "cloth_red", "leather_red"],
    "cymbal": ["brass", "gold", "bronze"], "nickel": ["steel", "chrome", "silver", "metal"],
    "speaker_cloth": ["cloth_black", "paint_black", "grille"], "bellows_pleat": ["cloth_maroon", "leather_red"],
    "plastic_black": ["paint_black", "rubber", "cloth_black"], "plastic_white": ["paint_white", "cloth_white"],
    "plastic_red": ["paint_red", "cloth_red"], "plastic_yellow": ["paint_yellow", "cloth_yellow"],
    "felt_red": ["cloth_red", "carpet_red"], "felt_blue": ["cloth_blue", "carpet_blue"],
    # hospitals and emergency stations (the "emergency" layout) in other atlases
    "hospital_floor": ["floor_tile", "terrazzo", "plaster"], "privacy_curtain": ["fabric_teal", "cloth_blue", "canvas"],
    "lightbox": ["screen", "glow"], "vitals_screen": ["monitor", "screen", "glow"],
    "hospital_sign": ["school_sign", "shop_sign", "poster"], "station_sign": ["school_sign", "shop_sign", "poster"],
    "emblem": ["poster", "white_paint"], "turnout_gear": ["canvas", "cloth_red"],
    "apparatus_floor": ["concrete"], "bay_door": ["garage_door", "roll_shutter", "metal"],
    "cell_bars": ["chainlink", "grille", "metal"], "height_chart": ["white_paint", "plaster"],
    "med_shelf": ["goods_shelf", "crate"],
    "helipad": ["asphalt", "concrete"], "dispatch_map": ["screen", "monitor", "glow"],
    "lamp_blue": ["neon_cyan", "glow"], "livery": ["white_paint", "car_white"], "iron_bars": ["cell_bars"],
    # the wilds (nature) in other atlases: trees, ground, water
    "leaves": ["hedge", "grass", "forest"], "leaves_light": ["leaves", "hedge", "grass"],
    "leaves_dark": ["pine", "leaves"],
    "leaves_autumn": ["leaves_autumn", "awning_red", "leaves"], "leaves_gold": ["hay", "leaves"],
    "blossom": ["flowers", "leaves"], "willow": ["leaves", "moss"], "pine_dark": ["pine", "leaves", "forest"],
    "pine": ["leaves", "forest"],
    "bark": ["dark_wood", "planks", "crate"], "bark_birch": ["white_paint", "bark", "dead_wood"],
    "bark_dark": ["bark", "crate"],
    "bark_red": ["bark"], "palm": ["leaves"], "palm_trunk": ["bark"], "fern": ["leaves", "moss"],
    "reeds": ["hay", "leaves"],
    "lily_pad": ["leaves"], "berries": ["leaves", "jungle"], "cactus": ["leaves"], "agave": ["leaves"],
    "sage": ["leaves"],
    "twigs": ["bark", "crate"], "grass": ["lawn", "moss", "leaves", "grassland"], "lawn": ["grass"],
    "hedge": ["leaves_dark", "leaves"],
    "moss": ["grass", "jungle"],
    "lichen": ["grass", "gravel", "tundra"], "forest_floor": ["mulch", "dirt", "forest"], "needles": ["mulch", "dirt"],
    "dry_grass": ["hay", "dead_grass", "grass", "savanna"], "trail": ["dirt", "tundra"],
    "dirt": ["mud", "gravel", "tundra"],
    "mud": ["dirt", "gravel", "tundra"],
    "sand": ["gravel", "paving", "desert"], "red_sand": ["sand", "rust_dust", "dirt"], "dune": ["sand", "desert"],
    "cracked_earth": ["dirt", "sand", "rust_dust"],
    "rock": ["stone", "concrete", "rock_grey"], "red_rock": ["rock", "rust_dust"],
    "stone": ["rock", "concrete", "rock_grey"],
    "gravel": ["rubble", "concrete", "regolith"], "snow": ["white_paint", "plaster", "paint_white", "cloth_white"],
    "ice": ["glass", "water"],
    "water": ["glass"], "flowers": ["leaves", "grassland"], "hay": ["planks", "savanna"],
    "mushroom_red": ["awning_red", "brick", "cloth_red"],
    "mushroom_brown": ["bark"], "fungus": ["bark", "dead_wood"], "salt": ["white_paint", "sand", "gravel"],
    "bloom": ["flowers", "blossom", "cloth_red"],
    # other worlds' ground (the wilds) in the space atlas, and back
    "ash": ["crater_dust", "rock_grey", "gravel"], "char": ["basalt", "rock_dark", "ash"],
    "obsidian": ["basalt", "rock_dark", "gunmetal"], "crater_dust": ["ash", "gravel"], "basalt": ["char", "rock"],
    "rust_dust": ["red_sand", "sand"], "toxic_land": ["moss", "mud"], "toxic_sea": ["rad_sludge", "water"],
    "lava": ["fire", "glow"],
    "alien_skin": ["mushroom_brown", "leather"], "alien_frond": ["leaves", "fern"], "alien_cap": ["mushroom_red"],
    "concrete": ["pad_concrete", "rock_grey"], "plaster": ["white_paint", "pad_concrete"],
    "plastic_grey": ["steel", "gunmetal"], "rubber": ["carbon", "gunmetal"], "canvas": ["hab_module", "white_paint"],
    "rug": ["canvas", "crate"],
    "bio_glow": ["glow"], "pad_concrete": ["concrete", "stone"], "pad_marking": ["hazard", "paint_yellow"],
    "dome_glass": ["glass", "ice"],
    # the jungle's plants and huts, and small-town timber, in a region chunk's atlas (region.LAYOUTS)
    "jungle_leaf": ["leaves_dark", "leaves"], "monstera": ["leaves_dark", "leaves"], "cycad": ["palm_frond", "leaves"],
    "banana_leaf": ["leaves_light", "palm_frond", "leaves"], "tree_fern": ["pioneer_fern", "fern", "leaves"],
    "bromeliad": ["cloth_red", "leaves"], "heliconia": ["cloth_red", "leaves"],
    "orchid": ["blossom", "cloth_white", "leaves"],
    "rafflesia": ["terracotta", "cloth_red"], "pitcher": ["leaves_light", "leaves"], "fruit": ["cloth_yellow", "hay"],
    "jungle_floor": ["forest_floor", "milpa_soil", "dirt"], "liana": ["leaves_dark", "rope"],
    "strangler": ["ceiba_bark", "bark"], "kapok_bark": ["ceiba_bark", "bark"], "bamboo": ["leaves_light", "leaves"],
    "bamboo_dry": ["reeds", "hay", "planks"], "mosquito_net": ["cloth_white", "canvas"],
    "hammock": ["cloth_woven", "canvas"],
    "log_end": ["planks", "dead_wood", "weathered"], "barn_red": ["paint_red", "cloth_red"],
    "shingle_dark": ["slate", "wood_shingle"], "house_window": ["window_old", "glass"],
    "window_leaded": ["lancet_window", "window_old", "glass"], "door_plank": ["dark_wood", "planks"],
    "fieldstone": ["cobble", "stone"],
    "gunmetal": ["iron", "char", "metal"],
}


def material_map(materials, layout_name):
    lay = atlas.layout(layout_name)
    out = {}
    for mat in materials:
        if mat in lay.slots:
            out[mat] = mat
            continue
        for alt in FALLBACK.get(mat, []):
            if alt in lay.slots:
                out[mat] = alt
                break
        else:
            out[mat] = "metal" if "metal" in lay.slots else lay.slots[0]
    return out


def retarget(model, layout_name):
    """A copy of model using only materials of another atlas layout (each
    missing one replaced by its closest stand-in, see FALLBACK)."""
    mats = {t[6] for p in model.parts.values() for t in p.mesh.tris}
    mapping = material_map(mats, layout_name)
    out = Model(model.name, dict(model.meta, atlas=layout_name))
    cache = {}
    for name, part in model.parts.items():
        key = id(part.mesh)
        if key not in cache:
            m = Mesh()
            m.tris = [t[:6] + (mapping[t[6]],) for t in part.mesh.tris]
            cache[key] = m
        out.add(name, cache[key], part.offset, part.rot, part.parent)
    return out


# --------------------------------------------------------------------------- colliders

def colliders(model):
    """model.meta["colliders"], or one box per part with geometry:
    [{"type": "box", "part": name, "center": [...], "size": [...]}] in part space."""
    if model.meta.get("colliders"):
        return model.meta["colliders"]
    out = []
    for name, part in model.parts.items():
        if not part.mesh.tris:
            continue
        lo, hi = part.mesh.bounds()
        size = [max(hi[i] - lo[i], 0.01) for i in range(3)]
        out.append({"type": "box", "part": name, "center": [round((lo[i] + hi[i]) / 2, 4) for i in range(3)],
                    "size": [round(s, 4) for s in size]})
    return out


def box_collider(model, part, lo, hi):
    """Add a hand-made box collider (lo, hi corners in part space)."""
    c = {"type": "box", "part": part, "center": [round((lo[i] + hi[i]) / 2, 4) for i in range(3)],
         "size": [round(hi[i] - lo[i], 4) for i in range(3)]}
    model.meta.setdefault("colliders", []).append(c)
    return c


def collider_mesh(c):
    """A box Mesh for a collider (for engines that take collision meshes)."""
    from .mesh import box
    return box(*c["size"], "metal", center=tuple(c["center"]))


def socket_nodes(model):
    """[(part, node_name, translation, quaternion)] for the GLB exporters."""
    from .mesh import euler_to_quat
    out = []
    for name, s in sockets(model).items():
        m = frame(s["pos"], s["normal"], s["up"])
        out.append((s["part"], "socket_" + name, tuple(s["pos"]), euler_to_quat(*matrix_to_euler(m))))
    return out


__all__ = ["add_socket", "attach", "box_collider", "collider_mesh", "colliders", "frame", "invert_rigid",
           "matrix_to_euler", "material_map", "place", "retarget", "scaled", "scene", "socket_matrix", "socket_nodes",
           "sockets"]
