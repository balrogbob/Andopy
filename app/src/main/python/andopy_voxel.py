"""Voxel worlds for Andopy programs: blocks stored, generated, lit, flowing and meshed in C, drawn with
OpenGL ES. Meshing is stb_voxel_render (Sean Barrett, public domain), terrain noise stb_perlin.

    import andopy_voxel as voxel
    from andopy_gui import gl, scene

    blocks = voxel.default_blocks()              # stone, dirt, grass, water, lava, logs, ores, torches...
    world = voxel.World((128, 64, 128), blocks)  # x, y (up), z, in 1 m blocks
    world.generate(seed=7)                       # hills, sea, caves, ores, trees, flowers
    world.set(10, 40, 10, "glass")

    view = gl.window("Voxels")
    cam = scene.Camera(position=(64, 50, 90), target=(64, 30, 64), far=160)
    r = None

    def draw(f):
        global r
        r = r or voxel.Renderer(blocks)          # textures painted by procibattle, GL objects made here
        world.step()                             # fluids flow, light catches up
        sky = voxel.Sky(0.25)                    # noon; sky.at(clock) for other times, stars at night
        world.daylight = world.day_level(sky.daylight)   # dims sky light, not torches or lava
        r.begin(cam, f, sky=sky.fog, sun=sky.sun, daylight=sky.daylight)
        r.draw_sky(sky)
        r.draw_world(world)                      # meshes dirty chunks a few at a time, nearest first
        world.bits.step(f.dt)                    # what world.smash(10, 40, 10) broke: little cubes that pile up
        r.end()

    gl.run(view, draw)

What's in C (libandopy_voxel, built from app/src/main/cpp like miniaudio and Dear ImGui): the block arrays,
terrain generation, light (sky light down each column and block light from torches and lava, each
flood-filled and kept apart; the shader draws them from 3D textures, so World.daylight darkens the sky but
not the torches, and torch and lava light take on colour and flicker without remeshing), finite flowing water
and lava (water sets lava into obsidian or cobblestone), chunk meshing, ray casts for picking blocks and box
movement against blocks. Python sees the block arrays as numpy arrays
without copying (world.ids, world.meta, world.light, indexed [x, z, y]).

Blocks are 1 m. Small voxel models (items, mobs) are 16 voxels to the metre: VoxelModel voxelizes any
procibattle model (procibattle.voxel), meshes each part with stb_voxel_render's colour mode and plays the
model's animation clips, as procgen.Rig does.

Axes are y up, as in andopy_gui.scene. Faces are named east (+x), north (+z), west (-x), south (-z), up
(+y) and down (-y).
"""

import ctypes
import math
import os
import time as time_module
from collections import namedtuple

import numpy as np

__all__ = ["VoxelError", "Block", "Blocks", "World", "Bits", "Hit", "Renderer", "VoxelModel", "default_blocks",
           "paint_tile", "FACES", "GENERATE"]


class VoxelError(RuntimeError):
    """The voxel library couldn't be loaded, or was given something it can't use."""


FACES = ("east", "north", "west", "south", "up", "down")
# block ids vx_generate needs, in the C library's order
GENERATE = ("stone", "dirt", "grass", "sand", "water", "log", "leaves", "coal_ore", "iron_ore", "gravel", "bedrock",
            "lava", "snow", "tall_grass", "flower", "gold_ore")

_SOLID, _OPAQUE, _WATER, _LAVA, _PLANT, _TARGET, _LAYER = 1, 2, 4, 8, 16, 32, 64
# stb_voxel_render geometry
_GEOM = {"empty": 0, "cube": 2, "transparent": 3, "slab_upper": 4, "slab_lower": 5, "cross": 10, "leaves": 11,
         "layer": 0}
_UNIFORMS = ("face_data", "transform", "tex_array", "texscale", "color_table", "normals", "texgen", "ambient",
             "camera_pos")
_SWAP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=np.float32)  # stbvox z up <-> y up
CHUNK = 16

_lib = None


def _load():
    global _lib
    if _lib is not None:
        return _lib
    from andopy_gui import _platform
    lib = _platform.load_library("andopy_voxel", "ANDOPY_VOXEL_LIB", VoxelError)
    P, I, F = ctypes.c_void_p, ctypes.c_int, ctypes.c_float
    IP, FP, BP = ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_uint8)
    CP = ctypes.c_char_p
    sigs = {
        "vx_new": (P, [I, I, I]), "vx_free": (None, [P]), "vx_data": (P, [P, I]), "vx_size": (None, [P, IP]),
        "vx_define": (None, [P, I, I, I, I, I, BP, BP]), "vx_set_lava_turns": (None, [P, I, I, I]),
        "vx_set_light_curve": (None, [P, BP]), "vx_get_light_curve": (None, [P, BP]),
        "vx_define_glow": (None, [P, I, I, I, I, I]), "vx_light_changes": (I, [P, IP]),
        "vx_light_texels": (None, [P, I, I, I, I, BP, BP]), "vx_light_source": (I, [P, I, I, I]),
        "vx_get": (I, [P, I, I, I]), "vx_get_meta": (I, [P, I, I, I]), "vx_get_light": (I, [P, I, I, I]),
        "vx_set": (I, [P, I, I, I, I, I]), "vx_fill": (None, [P, I, I, I, I, I, I, I]), "vx_top": (I, [P, I, I, I]),
        "vx_touch_all": (None, [P]), "vx_dirty_chunks": (I, [P, IP, I, F, F]),
        "vx_set_daylight": (None, [P, I]), "vx_get_daylight": (I, [P]),
        "vx_relight_all": (None, [P]), "vx_update_light": (I, [P]),
        "vx_fluid_step": (I, [P, I]), "vx_fluid_pending": (I, [P]), "vx_wake_fluids": (None, [P]),
        "vx_generate": (None, [P, I, IP, F, F, F, I]),
        "vx_mesh_chunk": (I, [P, I, I]), "vx_mesh_quads": (I, [P, I]), "vx_mesh_data": (P, [P, I]),
        "vx_mesh_transform": (None, [P, FP]), "vx_layer_quads": (I, [P]), "vx_layer_data": (P, [P]),
        "vx_define_layer": (None, [P, I, I]), "vx_define_ice": (None, [P, I, I]),
        "vx_snow": (I, [P, I, I, I, I, I, I, I]), "vx_thaw": (I, [P, I, I, I, I, I, I, F]),
        "vx_define_puddles": (None, [P, F]), "vx_dry": (I, [P, I, I, I, I, I]),
        "vx_raycast": (I, [P, F, F, F, F, F, F, F, I, IP, FP]),
        "vx_box_solid": (I, [P, F, F, F, F, F, F]), "vx_box_fluids": (I, [P, F, F, F, F, F, F]),
        "vx_move": (I, [P, FP, F, F, FP, F]),
        "vx_shader": (CP, [I]), "vx_uniform": (I, [I, IP, IP, IP, ctypes.POINTER(CP), ctypes.POINTER(FP)]),
        "vx_bits_new": (P, [P, I]), "vx_bits_free": (None, [P]), "vx_bits_clear": (None, [P]),
        "vx_bits_count": (I, [P, I]), "vx_bits_wake": (None, [P]),
        "vx_bits_burst": (I, [P, I, I, I, F, I, FP, F, FP, FP, F]), "vx_bits_step": (I, [P, F, FP, I]),
        "vx_bits_rows": (I, [P, FP]), "vx_bits_take": (I, [P, FP, F]), "vx_bits_where": (I, [P, I, FP]),
        "vx_bits_hold": (I, [P, I, FP]), "vx_bits_drop": (None, [P, I, FP, FP]),
        "vx_image_load": (P, [P, I, IP, IP]), "vx_image_free": (None, [P]), "vx_image_error": (CP, []),
        "vxm_new": (P, []), "vxm_free": (None, [P]), "vxm_mesh": (I, [P, P, I, I, I]), "vxm_data": (P, [P]),
        "vxm_transform": (None, [P, FP]), "vxm_shader": (CP, [I]),
        "vxm_uniform": (I, [I, IP, IP, IP, ctypes.POINTER(CP), ctypes.POINTER(FP)]),
    }
    for name, (res, args) in sigs.items():
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    _lib = lib
    return lib


def available():
    """Whether the native voxel library loads here."""
    try:
        _load()
        return True
    except VoxelError:
        return False


def _ptr(a, ctype):
    return a.ctypes.data_as(ctypes.POINTER(ctype))


def load_image(data):
    """Decodes PNG, JPEG, BMP or TGA bytes (stb_image) into an (h, w, 4) uint8 array."""
    lib = _load()
    w, h = ctypes.c_int(), ctypes.c_int()
    buf = ctypes.create_string_buffer(bytes(data), len(data))
    p = lib.vx_image_load(buf, len(data), ctypes.byref(w), ctypes.byref(h))
    if not p:
        raise VoxelError("can't decode the image: " + (lib.vx_image_error() or b"?").decode())
    try:
        return np.ctypeslib.as_array(ctypes.cast(p, ctypes.POINTER(ctypes.c_uint8)),
                                     (h.value, w.value, 4)).copy()
    finally:
        lib.vx_image_free(p)


# --------------------------------------------------------------------------- blocks

class Block:
    """A kind of block. textures: one tile name for every face, (top, side, bottom), or {face: name} (faces:
    east, north, west, south, up, down; "side" fills the four sides). Tile names are procibattle's materials
    (paint_tile lists the extras). shape: cube, cross (a plant: two crossed quads), slab, leaves (a cube that
    shows the faces between neighbours), transparent (glass: hides faces between neighbours) or layer (thin
    layers, a sixteenth of a block each, kept in the meta 1..15: snow; the sixteenth layer makes the block
    named by the full prop).
    fluid: None, "water" or "lava". glow: drawn full bright. emit: light given off (0..15), coloured
    light_colour (r, g, b 0..1; warm white if None) and flickering by flicker (0 steady .. 1 a torch).
    props: anything a game wants (hardness, drops).
    """

    def __init__(self, name, textures, solid=True, opaque=None, fluid=None, plant=False, emit=0, shape="cube",
                 blend=False, glow=False, target=None, light_colour=None, flicker=0.0, **props):
        self.name, self.id = name, None
        self.fluid, self.plant, self.emit, self.shape, self.blend, self.glow = fluid, plant, int(emit), shape, blend, glow
        c = np.asarray(light_colour if light_colour is not None else (1.0, 0.92, 0.8), np.float32)
        self.light_colour = tuple(float(v) for v in c / max(1e-6, float(c.max())))
        self.flicker = max(0.0, min(1.0, float(flicker)))
        self.solid = bool(solid) and not fluid and shape != "cross"
        self.opaque = (shape == "cube" and not fluid and not blend) if opaque is None else bool(opaque)
        self.target = (not fluid) if target is None else bool(target)
        self.props = props
        self.faces = self._faces(textures)

    @staticmethod
    def _faces(t):
        if isinstance(t, str):
            return [t] * 6
        if isinstance(t, (tuple, list)):
            top, side, bottom = (list(t) + [t[-1]] * 3)[:3]
            return [side, side, side, side, top, bottom]
        faces = []
        for f in FACES:
            faces.append(t.get(f) or t.get("side" if f not in ("up", "down") else ("top" if f == "up" else "bottom"))
                         or t.get("all"))
        return faces

    def __getattr__(self, key):
        try:
            return self.__dict__["props"][key]
        except KeyError:
            raise AttributeError(key) from None

    def __repr__(self):
        return f"Block({self.name!r}, id={self.id})"


class Blocks:
    """The kinds of block a world uses: up to 255, id 0 is air. blocks["stone"] -> Block, blocks[3] -> Block,
    blocks.id("stone") -> 3. Their textures become the layers of one texture array (paint_tile)."""

    def __init__(self, tile=16):
        self.tile = tile
        self.list = [Block("air", "air", solid=False, opaque=False, target=False, shape="empty")]
        self.list[0].id = 0
        self.by_name = {"air": self.list[0]}
        self.colours = [(1.0, 1.0, 1.0, 1.0), (1.0, 1.0, 1.0, 2.0)]  # 0: plain, 1: full bright
        self.version = 0

    def add(self, name, textures=None, **kw):
        """Adds a block kind (see Block) and returns it."""
        if name in self.by_name:
            raise VoxelError(f"there is already a block called {name!r}")
        if len(self.list) >= 256:
            raise VoxelError("a world holds at most 255 kinds of block")
        b = Block(name, textures or name, **kw)
        b.id = len(self.list)
        self.list.append(b)
        self.by_name[name] = b
        self.version += 1
        return b

    def __getitem__(self, key):
        return self.list[key] if isinstance(key, int) else self.by_name[key]

    def __contains__(self, key):
        return key in self.by_name if isinstance(key, str) else 0 <= key < len(self.list)

    def __iter__(self):
        return iter(self.list)

    def __len__(self):
        return len(self.list)

    def id(self, key):
        if isinstance(key, (int, np.integer)):
            return int(key)
        return self.by_name[key].id

    def textures(self):
        """Every tile name the blocks use, in texture-array layer order."""
        out = []
        for b in self.list[1:]:
            for t in b.faces:
                if t not in out:
                    out.append(t)
        return out

    def define(self, world):
        """Tells a world's C side what each block is."""
        lib = _load()
        layers = {t: i for i, t in enumerate(self.textures())}
        for b in self.list:
            flags = ((_SOLID if b.solid else 0) | (_OPAQUE if b.opaque else 0) | (_PLANT if b.plant else 0)
                     | (_TARGET if b.target else 0) | (_WATER if b.fluid == "water" else 0)
                     | (_LAVA if b.fluid == "lava" else 0) | (_LAYER if b.shape == "layer" else 0))
            if b.id == 0:
                geom = 0
            elif b.fluid:
                geom = _GEOM["transparent"]
            else:
                geom = _GEOM.get(b.shape, _GEOM["cube"])
            tex = np.array([layers.get(t, 0) for t in b.faces], dtype=np.uint8)
            colour = np.full(6, (1 + 64) if b.glow else 0, dtype=np.uint8)
            lib.vx_define(world._w, b.id, flags, b.emit, geom, 1 if (b.blend or b.fluid == "water") else 0,
                          _ptr(tex, ctypes.c_uint8), _ptr(colour, ctypes.c_uint8))
            r, g, bl = (int(round(255 * v)) for v in b.light_colour)
            lib.vx_define_glow(world._w, b.id, r, g, bl, int(round(255 * b.flicker)))
            if b.shape == "layer":
                lib.vx_define_layer(world._w, b.id, self.id(b.props.get("full", b.id)))
        ice = [b for b in self.list if b.props.get("thaws")]
        lib.vx_define_ice(world._w, ice[0].id if ice else 0, self.id(ice[0].thaws) if ice else 0)
        chance = getattr(world, "_puddles", None)
        if chance is None:
            chance = float(ice[0].props.get("puddles", 0.3)) if ice else 0.0
        lib.vx_define_puddles(world._w, chance)
        if "obsidian" in self.by_name and "cobblestone" in self.by_name:
            lib.vx_set_lava_turns(world._w, self.id("obsidian"), self.id("cobblestone"), 4)


def default_blocks(tile=16):
    """The blocks of a small survival game: ground (stone, dirt, grass, sand, gravel, snow, bedrock), snow
    layers and ice (World.snow), ores (coal, iron, gold; copper and tin, which World.generate leaves to the
    game), water and lava, logs and leaves, plants, and things to build with (planks, cobblestone, bricks,
    glass, obsidian), a crafting table, a furnace, torches and lamps. props: hardness (seconds by hand),
    drop (what breaking it gives), tool (the tool that's quicker), grip (how well feet hold: ice 0.03, see
    World.ground)."""
    b = Blocks(tile)
    add = b.add
    add("stone", "stone", hardness=2.0, drop="cobblestone", tool="pickaxe")
    add("dirt", "dirt", hardness=0.6, tool="shovel")
    add("grass", ("grass", "grass_side", "dirt"), hardness=0.7, drop="dirt", tool="shovel")
    add("sand", "sand", hardness=0.6, tool="shovel")
    add("water", "water", fluid="water", hardness=-1)
    add("log", ("log_end", "bark", "log_end"), hardness=1.6, tool="axe")
    add("leaves", "leaves", shape="leaves", opaque=False, hardness=0.3, drop="sapling_chance")
    add("coal_ore", "coal_ore", hardness=2.6, drop="coal", tool="pickaxe")
    add("iron_ore", "iron_ore", hardness=3.0, drop="iron_ore", tool="pickaxe", tier=1)
    add("gravel", "gravel", hardness=0.7, tool="shovel")
    add("bedrock", "bedrock", hardness=-1)
    add("lava", "lava", fluid="lava", emit=15, glow=True, hardness=-1, light_colour=(1.0, 0.36, 0.08), flicker=0.3)
    add("snow", ("snow", "snow_side", "dirt"), hardness=0.5, drop="dirt", tool="shovel")
    add("tall_grass", "tall_grass", shape="cross", plant=True, hardness=0.05, drop=None)
    add("flower", "flower", shape="cross", plant=True, hardness=0.05)
    add("gold_ore", "gold_ore", hardness=3.0, drop="gold_ore", tool="pickaxe", tier=2)
    add("cobblestone", "cobble", hardness=2.0, tool="pickaxe")
    add("planks", "planks", hardness=1.2, tool="axe")
    add("glass", "glass", shape="transparent", opaque=False, blend=False, hardness=0.4, drop=None)
    add("obsidian", "obsidian", hardness=8.0, tool="pickaxe", tier=2)
    add("bricks", "brick", hardness=2.2, tool="pickaxe")
    add("crafting_table", ("crafting_top", "crafting_side", "planks"), hardness=1.4, tool="axe")
    add("furnace", {"south": "furnace_front", "side": "furnace_side", "top": "furnace_top", "bottom": "furnace_top"},
        hardness=2.4, tool="pickaxe")
    add("torch", "torch", shape="cross", plant=True, emit=14, glow=True, hardness=0.05,
        light_colour=(1.0, 0.68, 0.36), flicker=1.0)
    add("lamp", "glow", emit=15, glow=True, hardness=1.0, light_colour=(1.0, 0.9, 0.7))
    add("thatch", "thatch", hardness=0.8)
    add("ashlar", "ashlar", hardness=2.4, tool="pickaxe")
    add("snow_layer", "snow", shape="layer", full="snow", hardness=0.1, drop=None, tool="shovel")
    add("ice", "ice", shape="transparent", blend=True, thaws="water", grip=0.03, hardness=0.5, drop=None,
        tool="pickaxe")
    add("copper_ore", "copper_ore", hardness=2.8, drop="copper_ore", tool="pickaxe")
    add("tin_ore", "tin_ore", hardness=2.8, drop="tin_ore", tool="pickaxe", tier=1)
    return b


# --------------------------------------------------------------------------- textures

def _procibattle_tile(name, px):
    from procibattle import texgen
    if name in texgen.WORLD_TEXTURES:
        return np.asarray(texgen.world_texture(name, px), dtype=np.float32)
    import importlib
    for m in ("kittex", "urbantex", "sitetex", "towntex", "naturetex", "cybertex", "folktex", "dungeontex",
              "beasttex", "moderntex", "megatex", "tombtex", "malltex", "schooltex", "sportstex", "emergencytex",
              "shiptex", "spacetex", "alientex"):
        painters = getattr(importlib.import_module("procibattle." + m), "PAINTERS", {})
        if name in painters:
            return np.asarray(painters[name](px, texgen._rng("atlas", "voxel", 0, name)), dtype=np.float32)
    shared = _shared_tiles(px)
    if name in shared:
        return np.asarray(shared[name], dtype=np.float32)
    return None


_shared = {}


def _shared_tiles(px):
    if px not in _shared:
        from procibattle import texgen
        _shared[px] = texgen.atlas_tiles(tile=px)
    return _shared[px]


def _down(img, tile):
    """Box-filters a square image down to tile x tile (crisp pixel art from a smooth painting)."""
    n = img.shape[0] // tile
    return img[:n * tile, :n * tile].reshape(tile, n, tile, n, -1).mean(axis=(1, 3))


def _rgba(rgb, alpha=255.0):
    a = np.full(rgb.shape[:2] + (1,), alpha, np.float32)
    return np.concatenate([np.clip(rgb[..., :3], 0, 255), a], axis=2)


def _speckle(base, colour, tile, seed, amount=0.18, size=2):
    rng = np.random.default_rng(seed)
    out = base.copy()
    for _ in range(int(tile * tile * amount / (size * size))):
        x, y = rng.integers(0, tile - size + 1, 2)
        out[y:y + size, x:x + size, :3] = np.array(colour, np.float32) * rng.uniform(0.8, 1.15)
    return out


def _sprite(tile, kind, seed=0):
    """Cut-out tiles: plants and torches."""
    rng = np.random.default_rng(seed)
    img = np.zeros((tile, tile, 4), np.float32)
    s = tile / 16.0
    if kind in ("tall_grass", "flower"):
        for _ in range(9 if kind == "tall_grass" else 4):
            x = rng.uniform(2, 14) * s
            h = rng.uniform(6, 14) * s
            lean = rng.uniform(-0.25, 0.25)
            for k in range(int(h)):
                xx = int(x + lean * k)
                if 0 <= xx < tile:
                    g = rng.uniform(0.75, 1.1)
                    img[tile - 1 - k, xx] = (70 * g, 150 * g, 50 * g, 255)
        if kind == "flower":
            cx, cy = tile // 2, int(5 * s)
            for k in range(int(10 * s)):
                img[tile - 1 - k, cx] = (60, 140, 50, 255)
            petal = (230, 70, 80) if seed % 2 else (240, 210, 60)
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
                img[cy + dy, cx + dx] = (*petal, 255)
            img[cy, cx] = (250, 230, 120, 255)
    elif kind == "torch":
        c = tile // 2
        for y in range(int(6 * s), tile):
            img[y, c - 1:c + 1] = (120, 80, 45, 255)
        for y in range(int(3 * s), int(7 * s)):
            img[y, c - 1:c + 1] = (255, 200, 70, 255)
        img[int(3 * s), c - 1:c + 1] = (255, 245, 170, 255)
    return img


def paint_tile(name, tile=16, seed=0):
    """A block texture as (tile, tile, 4) uint8 RGBA: any procibattle material (stone, planks, bark,
    leaves, brick, glass, obsidian, thatch...; texgen's world textures: grass, dirt, sand, rock, snow, water,
    gravel, lava, cobble...) painted at 4x and box-filtered down, or one of these extras: grass_side,
    snow_side, coal_ore, iron_ore, gold_ore, copper_ore, tin_ore, bedrock, crafting_top, crafting_side,
    furnace_front, furnace_side, furnace_top, tall_grass, flower, torch. Unknown names get a checkerboard."""
    px = tile * 4
    special = {"tall_grass", "flower", "torch"}
    if name in special:
        return np.clip(_sprite(tile, name, seed + (1 if name == "flower" else 0)), 0, 255).astype(np.uint8)
    if name == "grass_side" or name == "snow_side":
        img = _rgba(_down(_procibattle_tile("dirt", px), tile))
        top = _rgba(_down(_procibattle_tile("grass" if name == "grass_side" else "snow", px), tile))
        rng = np.random.default_rng(3)
        for x in range(tile):
            d = int(tile * 0.2) + int(rng.integers(0, max(2, tile // 6)))
            img[:d, x] = top[:d, x]
        out = img
    elif name.endswith("_ore"):
        stone = _rgba(_down(_procibattle_tile("stone", px), tile))
        colour = {"coal_ore": (40, 38, 36), "iron_ore": (205, 160, 120), "gold_ore": (245, 205, 60),
                  "copper_ore": (196, 112, 58), "tin_ore": (196, 204, 212)}[name]
        out = _speckle(stone, colour, tile, hash(name) & 0xFFFF)
    elif name == "bedrock":
        out = _rgba(_down(_procibattle_tile("basalt", px), tile) * 0.6)
    elif name in ("crafting_top", "crafting_side"):
        out = _rgba(_down(_procibattle_tile("planks", px), tile))
        k = max(1, tile // 8)
        if name == "crafting_top":
            out[:k], out[-k:], out[:, :k], out[:, -k:] = 90, 90, 90, 90
            out[tile // 2 - k // 2:tile // 2 + k, :, :3] *= 0.55
            out[:, tile // 2 - k // 2:tile // 2 + k, :3] *= 0.55
        else:
            out[tile // 3:tile // 3 + k, k:tile - k, :3] = (110, 110, 115)
            out[tile // 2:, tile // 4:tile // 4 + k, :3] = (95, 65, 40)
        out[..., 3] = 255
    elif name.startswith("furnace"):
        out = _rgba(_down(_procibattle_tile("cobble", px), tile))
        if name == "furnace_front":
            k = tile // 4
            out[tile // 2:tile - k // 2, k:tile - k, :3] = (35, 30, 28)
            out[tile - k:tile - k // 2, k + 1:tile - k - 1, :3] = (230, 120, 40)
    else:
        t = _procibattle_tile(name, px)
        if t is None:
            out = np.zeros((tile, tile, 4), np.float32)
            out[..., :3] = 200
            out[(np.indices((tile, tile)).sum(0) // max(1, tile // 4)) % 2 == 0, :3] = 80
            out[..., 3] = 255
        else:
            out = _rgba(_down(t, tile))
        if name == "water":
            out[..., 3] = 170
        elif name == "ice":
            out[..., 3] = 215
        elif name == "glass":
            out[..., 3] = 0
            k = max(1, tile // 16)
            for e in (slice(0, k), slice(tile - k, tile)):
                out[e, :] = (215, 235, 240, 255)
                out[:, e] = (215, 235, 240, 255)
            out[3 * k:5 * k, 3 * k:4 * k] = (245, 250, 255, 255)
        elif name == "leaves":
            rng = np.random.default_rng(11)
            holes = rng.random((tile, tile)) < 0.12
            out[holes, :3] *= 0.45
    # a little per-pixel grain, so the filtered-down painting reads as pixel art
    grain = np.random.default_rng(sum(map(ord, name))).uniform(0.9, 1.08, (tile, tile, 1))
    out[..., :3] *= grain
    return np.clip(out, 0, 255).astype(np.uint8)


def _texture_layers(blocks):
    """(layers, tile, tile, 4) uint8 for blocks, cached on disk by procgen."""
    names = blocks.textures()
    key = None
    try:
        import hashlib
        from andopy_gui import procgen
        key = hashlib.sha1(repr((names, blocks.tile, 3)).encode()).hexdigest()[:16]
        path = os.path.join(procgen.cache_dir(), f"voxel_tiles_{key}.npy")
        if os.path.exists(path):
            return np.load(path)
    except Exception:
        path = None
    arr = np.stack([paint_tile(n, blocks.tile, k) for k, n in enumerate(names)]) if names else \
        np.zeros((1, blocks.tile, blocks.tile, 4), np.uint8)
    if path:
        try:
            np.save(path, arr)
        except OSError:
            pass
    return arr


# --------------------------------------------------------------------------- the world

Hit = namedtuple("Hit", "block before id distance")
Hit.__doc__ = """A ray's hit: block (x, y, z) it hit, before (x, y, z) the empty block in front of it (where a
placed block goes), id the block's id, distance along the ray."""


class World:
    """A block world of size (x, y up, z) blocks, each 1 m, in chunks of 16 x 16 columns.

    ids, meta and light are numpy views of the C arrays, indexed [x, z, y]: block ids, fluid levels (1..8)
    and light, two nibbles: sky light (light >> 4) and block light from torches and lava (light & 15), each
    0..15. Changing them directly skips the bookkeeping: call touched() afterwards.

    daylight (0..15) dims the sky light but not block light, so torches glow at night."""

    def __init__(self, size=(128, 64, 128), blocks=None):
        lib = _load()
        sx, sy, sz = (int(v) for v in size)
        self._w = lib.vx_new(sx, sy, sz)
        if not self._w:
            raise VoxelError(f"can't make a world of {sx} x {sy} x {sz} (y at most 250)")
        self.size = (sx, sy, sz)
        self.blocks = blocks or default_blocks()
        self.blocks.define(self)
        self._defined = self.blocks.version
        n = sx * sy * sz
        self.ids, self.meta, self.light = [
            np.ctypeslib.as_array(ctypes.cast(lib.vx_data(self._w, k), ctypes.POINTER(ctypes.c_uint8)), (n,))
            .reshape(sx, sz, sy) for k in range(3)]
        self.chunks = ((sx + CHUNK - 1) // CHUNK, (sz + CHUNK - 1) // CHUNK)
        self._out = (ctypes.c_int * 7)()
        self._t = ctypes.c_float()
        self._pos = (ctypes.c_float * 3)()
        self._delta = (ctypes.c_float * 3)()
        self.fluid_rate, self._fluid_t = 10.0, 0.0
        self._daylight = 15.0
        self._bits = None

    def __del__(self):
        if getattr(self, "_w", None) and _lib is not None:
            _lib.vx_free(self._w)
            self._w = None

    def _sync(self):
        if self._defined != self.blocks.version:
            self.blocks.define(self)
            self._defined = self.blocks.version
            _lib.vx_touch_all(self._w)

    # -- blocks
    def inside(self, x, y, z):
        return 0 <= x < self.size[0] and 0 <= y < self.size[1] and 0 <= z < self.size[2]

    def get(self, x, y, z):
        """The block id at (x, y, z) (integers), or -1 outside the world."""
        return _lib.vx_get(self._w, int(x), int(y), int(z))

    def block(self, x, y, z):
        """The Block at (x, y, z), or None outside the world."""
        i = self.get(x, y, z)
        return self.blocks[i] if i >= 0 else None

    def ground(self, pos, half=0.3):
        """The solid Block a body standing at pos (the middle of its feet) stands on: the one under the middle
        of its feet, else under a corner; None in the air. Its grip prop (default 1; ice 0.03) is how well
        feet hold on it."""
        y = int(math.floor(float(pos[1]) - 0.05))
        x, z = float(pos[0]), float(pos[2])
        for dx, dz in ((0, 0), (-half, -half), (half, -half), (-half, half), (half, half)):
            i = self.get(math.floor(x + dx), y, math.floor(z + dz))
            if i > 0 and self.blocks[i].solid:
                return self.blocks[i]
        return None

    def at(self, p):
        """The block id at a point (floats, metres)."""
        return self.get(math.floor(p[0]), math.floor(p[1]), math.floor(p[2]))

    def level(self, x, y, z):
        """A fluid block's level, 1..8 (8 is full)."""
        return _lib.vx_get_meta(self._w, int(x), int(y), int(z))

    def light_at(self, x, y, z):
        """How lit a block is, 0..15: the brighter of its block light and its sky light dimmed by daylight."""
        l = _lib.vx_get_light(self._w, int(x), int(y), int(z))
        return max((l >> 4) - (15 - _lib.vx_get_daylight(self._w)), l & 15)

    def sky_light_at(self, x, y, z):
        """Sky light at a block, 0..15, whatever the time of day (15 open to the sky)."""
        return _lib.vx_get_light(self._w, int(x), int(y), int(z)) >> 4

    def block_light_at(self, x, y, z):
        """Light from torches, lava and other glowing blocks, 0..15."""
        return _lib.vx_get_light(self._w, int(x), int(y), int(z)) & 15

    @property
    def daylight(self):
        """How bright the sky is, 0 (night) .. 15 (noon); fractions fade smoothly. The shader draws light, so
        changing it every frame costs nothing (day_level turns a 0..1 time of day into one)."""
        return self._daylight

    @daylight.setter
    def daylight(self, level):
        self._daylight = max(0.0, min(15.0, float(level)))
        _lib.vx_set_daylight(self._w, int(round(self._daylight)))

    @staticmethod
    def day_level(daylight, night=6):
        """A daylight level for a time of day 0..1 (night to noon): night .. 15."""
        return night + (15 - night) * max(0.0, min(1.0, daylight))

    def light_curve(self):
        """The brightness (0..1) of each light level 0..15, as the shader draws it."""
        out = (ctypes.c_uint8 * 16)()
        _lib.vx_get_light_curve(self._w, out)
        return np.array(out, np.float32) / 255.0

    def brightness_at(self, x, y, z):
        """light_at as a 0..1 brightness on the shader's light curve (no colour, no flicker)."""
        return float(self.light_curve()[self.light_at(x, y, z)])

    def light_rgb(self, p, time=0.0):
        """The light at a point p (x, y, z floats) as the shader draws it: an (r, g, b) multiplier with the
        colour of torch or lava light and its flicker at time (the Renderer's clock, r.time). Pass it as a
        model's or a held block's light so they match the blocks round them."""
        x, y, z = (int(math.floor(v)) for v in p)
        l = _lib.vx_get_light(self._w, x, y, z)
        src = self.blocks[_lib.vx_light_source(self._w, x, y, z)]
        sky = (l >> 4) - (15.0 - self._daylight)
        blk = (l & 15) * flicker(p, src.flicker, time)
        w = float(np.clip((blk - sky + 1.0) / 2.5, 0, 1))
        w = w * w * (3 - 2 * w)
        tint = 1.0 + (np.asarray(src.light_colour, np.float32) - 1.0) * w
        curve = self.light_curve()
        level = max(0.0, min(15.0, max(sky, blk)))
        i = int(level)
        b = curve[i] + (curve[min(i + 1, 15)] - curve[i]) * (level - i)
        return tint * b

    def roofs(self):
        """[x, z]: the height above each column's highest block (air and plants don't count): where rain and
        snow stop."""
        ids = self.ids
        lut = np.array([0 if (b.id == 0 or b.plant) else 1 for b in self.blocks], np.uint8)
        full = np.zeros(256, np.uint8)
        full[:len(lut)] = lut
        filled = full[ids]
        top = filled.shape[2] - np.argmax(filled[:, :, ::-1], axis=2)
        top[filled.max(axis=2) == 0] = 0
        return top.astype(np.int32)

    def snow(self, count, box=None, melt=False, layer="snow_layer"):
        """Snow settling: count flakes land on random columns of box (x0, z0, x1, z1; default the whole world)
        and each adds a sixteenth-high layer on the column's top block (on roofs and trees too), burying grass
        and flowers. Sixteen layers make a full snow block and new layers start on top of it. Not on lava, or
        next to a torch's warm light; still water (a source) freezes into ice instead (a block with the prop
        thaws="water": default_blocks' ice), and snow then settles on the ice. melt takes a layer off instead,
        or thaws the ice back into water; a column's last layer melting away may leave a puddle (puddles,
        dry), and snow falling on a puddle soaks it up into a layer. Returns the columns changed."""
        self._sync()
        x0, z0, x1, z1 = box or (0, 0, self.size[0], self.size[2])
        return _lib.vx_snow(self._w, self.blocks.id(layer), int(count), int(x0), int(z0), int(x1), int(z1),
                            int(bool(melt)))

    def thaw(self, box=None, warm=11, rate=0.6, layer="snow_layer"):
        """Snow and ice melt by warm light: in box (x0, z0, x1, z1; default the whole world) each snow layer,
        snow block and ice block with block light of warm or more in or beside it (within about three blocks
        of a torch, four of lava) melts a step, with chance rate scaled by how warm it is: layers get thinner
        and go (maybe leaving a puddle: puddles), a snow block becomes fifteen layers, ice turns back into
        water. Call it now and then (it
        visits the whole box); light must be up to date (step). Returns the blocks changed."""
        self._sync()
        x0, z0, x1, z1 = box or (0, 0, self.size[0], self.size[2])
        return _lib.vx_thaw(self._w, self.blocks.id(layer), int(x0), int(z0), int(x1), int(z1), int(warm),
                            float(rate))

    def puddles(self, chance):
        """How often snow melting away (snow's melt, thaw) leaves a puddle: a level of the ice's water on the
        ground (0 never .. 1 always; default the ice block's prop puddles, 0.3). dry dries them up."""
        self._puddles = float(chance)
        _lib.vx_define_puddles(self._w, self._puddles)

    def dry(self, count, box=None):
        """Puddles drying: count random columns of box (x0, z0, x1, z1; default the whole world) whose top is
        a puddle (a level or two of the ice's water, no deeper water beside it) under the open sky or by a
        torch lose a level, and the last level goes. Call it while it isn't raining or snowing (as snow
        with melt). Returns the puddles changed."""
        self._sync()
        x0, z0, x1, z1 = box or (0, 0, self.size[0], self.size[2])
        return _lib.vx_dry(self._w, int(count), int(x0), int(z0), int(x1), int(z1))

    def layer_mesh(self):
        """The last mesh_chunk's layered blocks (snow) as quads: (float32 [quads * 4, 9] vertices: position
        in stb_voxel_render's space (x, z, y up), texture u, v, layer, normal; quads)."""
        q = _lib.vx_layer_quads(self._w)
        if not q:
            return np.zeros((0, 9), np.float32), 0
        p = ctypes.cast(_lib.vx_layer_data(self._w), ctypes.POINTER(ctypes.c_float))
        return np.ctypeslib.as_array(p, (q * 4, 9)), q

    def light_changes(self):
        """(x0, z0, x1, z1): the columns whose light changed since the last call, or None."""
        out = (ctypes.c_int * 4)()
        return tuple(out) if _lib.vx_light_changes(self._w, out) else None

    def light_texels(self, x0, z0, x1, z1):
        """The light texture of a box of columns: (rgba [x, z, y, 4], sky [x, z, y]) uint8 arrays (see
        vx_light_texels)."""
        n = (x1 - x0, z1 - z0, self.size[1])
        rgba, sky = np.empty(n + (4,), np.uint8), np.empty(n, np.uint8)
        _lib.vx_light_texels(self._w, x0, z0, x1, z1, _ptr(rgba, ctypes.c_uint8), _ptr(sky, ctypes.c_uint8))
        return rgba, sky

    def set(self, x, y, z, block, level=0):
        """Puts a block (id or name; 0 or "air" to clear). Light, meshes and fluids nearby catch up on the next
        step(). Returns the old id (-1 outside the world)."""
        self._sync()
        return _lib.vx_set(self._w, int(x), int(y), int(z), self.blocks.id(block), int(level))

    @property
    def bits(self):
        """The little cubes broken blocks burst into (Bits), made when they're first asked for."""
        if self._bits is None:
            self._bits = Bits(self)
        return self._bits

    def smash(self, x, y, z, push=(0.0, 0.0, 0.0), leave="air", **how):
        """Breaks a block: it bursts into little cubes that tumble and pile up (bits), and leave is there instead.
        push: which way it's struck (m/s); how: as Bits.burst has it. Returns the old id. Call bits.step(dt) each
        frame; Renderer.draw_world draws them."""
        self.bits.burst((x, y, z), push, **how)
        return self.set(x, y, z, leave)

    def fill(self, a, b, block):
        """Fills the box between corners a and b (inclusive)."""
        self._sync()
        (x0, x1), (y0, y1), (z0, z1) = [sorted((int(a[i]), int(b[i]))) for i in range(3)]
        _lib.vx_fill(self._w, x0, y0, z0, x1, y1, z1, self.blocks.id(block))

    def top(self, x, z, solid=True):
        """The height you'd stand at on column (x, z): one above its highest solid block (or any block)."""
        return _lib.vx_top(self._w, int(x), int(z), 0 if solid else 1)

    def touched(self):
        """After changing ids/meta directly: relights everything, remeshes every chunk, wakes fluids."""
        self._sync()
        _lib.vx_relight_all(self._w)
        _lib.vx_touch_all(self._w)
        _lib.vx_wake_fluids(self._w)

    def generate(self, seed=0, sea=0.38, hills=1.0, trees=1.0, caves=True):
        """Generates terrain (stb_perlin): hills, mountains with snowy tops, rivers, a sea and beaches, caves
        with lava at the bottom, coal, iron and gold, gravel, trees, grass and flowers. Needs the blocks named
        in GENERATE (default_blocks has them)."""
        self._sync()
        missing = [n for n in GENERATE if n not in self.blocks]
        if missing:
            raise VoxelError("generate needs blocks called " + ", ".join(missing))
        ids = (ctypes.c_int * len(GENERATE))(*[self.blocks.id(n) for n in GENERATE])
        _lib.vx_generate(self._w, int(seed), ids, float(sea), float(hills), float(trees), int(bool(caves)))

    # -- time
    def step(self, dt=None, budget=0):
        """Moves fluids on (fluid_rate steps a second; every call if dt is None) and brings light up to date.
        Returns the number of blocks fluids changed."""
        self._sync()
        changed = 0
        if dt is None:
            changed = _lib.vx_fluid_step(self._w, int(budget))
        else:
            self._fluid_t += dt
            while self._fluid_t >= 1.0 / self.fluid_rate:
                self._fluid_t -= 1.0 / self.fluid_rate
                changed += _lib.vx_fluid_step(self._w, int(budget))
        _lib.vx_update_light(self._w)
        return changed

    def fluids_moving(self):
        return _lib.vx_fluid_pending(self._w)

    def settle(self, steps=400):
        """Steps the fluids until they stop (or steps run out)."""
        for _ in range(steps):
            if not self.fluids_moving():
                break
            self.step()

    # -- rays and boxes
    def raycast(self, origin, direction, distance=6.0, fluids=False):
        """The first block a ray hits (blocks with target; fluids too if fluids), as a Hit, or None."""
        o, d = origin, direction
        if not _lib.vx_raycast(self._w, float(o[0]), float(o[1]), float(o[2]), float(d[0]), float(d[1]), float(d[2]),
                               float(distance), int(bool(fluids)), self._out, ctypes.byref(self._t)):
            return None
        r = self._out
        return Hit((r[0], r[1], r[2]), (r[3], r[4], r[5]), r[6], self._t.value)

    def box_solid(self, lo, hi):
        """Whether a box (corners in metres) overlaps any solid block (or leaves the world's sides)."""
        return bool(_lib.vx_box_solid(self._w, *(float(v) for v in lo), *(float(v) for v in hi)))

    def fluids(self, pos, half=0.3, height=1.8):
        """Which fluids a body standing at pos touches: a set of "water" and "lava"."""
        f = _lib.vx_box_fluids(self._w, pos[0] - half, pos[1], pos[2] - half, pos[0] + half, pos[1] + height,
                               pos[2] + half)
        return {n for n, bit in (("water", 1), ("lava", 2)) if f & bit}

    def move(self, pos, delta, half=0.3, height=1.8, step=0.0):
        """Moves a body standing at pos (the middle of its feet) by delta, stopping at solid blocks; it steps up
        onto blocks up to step high while on the ground. Returns (new pos, hits): hits is a set of "x", "z",
        "ground" and "head"."""
        p, d = self._pos, self._delta
        p[0], p[1], p[2] = (float(v) for v in pos)
        d[0], d[1], d[2] = (float(v) for v in delta)
        flags = _lib.vx_move(self._w, p, float(half), float(height), d, float(step))
        hits = {n for n, bit in (("x", 1), ("ground", 2), ("head", 4), ("z", 8)) if flags & bit}
        return np.array([p[0], p[1], p[2]], dtype=np.float32), hits

    # -- meshes
    def dirty_chunks(self, near=(0.0, 0.0), most=64):
        """[(cx, cz)] of chunks whose meshes are out of date, nearest to near (x, z) first."""
        out = (ctypes.c_int * (2 * most))()
        n = _lib.vx_dirty_chunks(self._w, out, most, float(near[0]), float(near[1]))
        pairs = [(out[2 * k], out[2 * k + 1]) for k in range(n)]
        return sorted(pairs, key=lambda c: ((c[0] + 0.5) * CHUNK - near[0]) ** 2 + ((c[1] + 0.5) * CHUNK - near[1]) ** 2)

    def mesh_chunk(self, cx, cz):
        """Meshes a chunk: [(opaque vertex bytes, quads), (blended vertex bytes, quads)] and its transform
        uniform (3 x 3 floats). The bytes are views of C memory, good until the next mesh_chunk."""
        self._sync()
        if not _lib.vx_mesh_chunk(self._w, int(cx), int(cz)):
            raise VoxelError("out of memory meshing a chunk")
        out = []
        for m in (0, 1):
            q = _lib.vx_mesh_quads(self._w, m)
            p = _lib.vx_mesh_data(self._w, m)
            data = np.ctypeslib.as_array(ctypes.cast(p, ctypes.POINTER(ctypes.c_uint8)), (q * 32,)) if q else \
                np.zeros(0, np.uint8)
            out.append((data, q))
        t = (ctypes.c_float * 9)()
        _lib.vx_mesh_transform(self._w, t)
        return out, np.array(t[:], dtype=np.float32).reshape(3, 3)

    # -- saving
    def save(self, path):
        """Saves the blocks and fluid levels (numpy .npz, with the block names so ids can change)."""
        np.savez_compressed(path, ids=self.ids, meta=self.meta, names=np.array([b.name for b in self.blocks]),
                            size=np.array(self.size))

    @classmethod
    def load(cls, path, blocks=None):
        """A world saved by save(), with blocks (default_blocks() if None); unknown names become air."""
        d = np.load(path, allow_pickle=False)
        w = cls(tuple(int(v) for v in d["size"]), blocks)
        remap = np.zeros(256, np.uint8)
        for i, n in enumerate(d["names"]):
            remap[i] = w.blocks.by_name[str(n)].id if str(n) in w.blocks.by_name else 0
        w.ids[...] = remap[d["ids"]]
        w.meta[...] = d["meta"]
        w.touched()
        return w


# --------------------------------------------------------------------------- drawing

_WAVES = ((0.55, 1.0, (1.7, 2.3, 1.3)), (0.3, 1.9, (-2.1, 1.1, 2.9)), (0.15, 3.1, (0.7, -2.5, 1.9)))


class Bits:
    """What broken blocks burst into: little cubes with the block's own texture, that fall, tumble, pile up, float in
    water and burn up in lava, then sink away. world.smash() makes them, and world.bits is where they are. They're
    andopy_voxel's own physics, made for thousands (andopy_bits.h), and nothing's stopped by them; people and hands
    push them about, and a hand's grip picks one up.

        world.bits.hands(view)                       # in a headset: before the player's step
        world.bits.step(dt, [(pos, half, height)])   # each frame, with whoever's walking about (feet, half width)

    fine: n x n x n cubes to a block. life: about how many seconds they lie there. most: how many there can be; more
    than that take the oldest ones' places."""

    REACH = 0.06                                         # metres from the palm: near enough to pick up

    def __init__(self, world, most=2500, fine=5, life=9.0):
        self.world, self.most, self.fine, self.life = world, int(most), fine, life
        self._b = _lib.vx_bits_new(world._w, self.most)
        if not self._b:
            raise VoxelError("no memory for a world's little cubes")
        self._was, self._held, self._hands = [], {}, []
        self.rows = np.zeros((self.most, 16), np.float32)

    def __del__(self):
        if getattr(self, "_b", None) and _lib is not None:
            _lib.vx_bits_free(self._b)
            self._b = None

    def __len__(self):
        return _lib.vx_bits_count(self._b, 0)

    @property
    def awake(self):
        """How many are moving: the others lie still, and cost next to nothing."""
        return _lib.vx_bits_count(self._b, 1)

    def burst(self, cell, push=(0.0, 0.0, 0.0), block=None, wild=1.0, fine=None, life=None):
        """Bursts the block at cell (or a block of another kind there: block) without taking it out of the world:
        see World.smash. wild: how hard they fly apart. Returns how many there were."""
        x, y, z = (int(v) for v in cell)
        w = self.world
        b = w.block(x, y, z) if block is None else w.blocks[w.blocks.id(block)]
        if b is None or not b.id or b.fluid or not w.inside(x, y, z):
            return 0
        n, high = int(fine or self.fine), 1.0
        if b.shape == "cross":                           # a plant's hardly there
            n = min(n, 2)
        elif b.shape == "layer":
            high = max(1, w.level(x, y, z)) / 16.0 if block is None else 1.0
        names = w.blocks.textures()
        look = np.array([names.index(t) for t in b.faces], np.float32)
        clear = b.shape == "transparent" and not b.blend  # glass: only its cubes' edges are drawn
        tint = np.array([2.0 if b.glow else 1.0, 2.0 if clear else 1.0, 1.0], np.float32)
        return _lib.vx_bits_burst(self._b, x, y, z, high, n, _ptr(np.array(push, np.float32), ctypes.c_float),
                                  float(wild), _ptr(look, ctypes.c_float), _ptr(tint, ctypes.c_float),
                                  float(life or self.life))

    def step(self, dt, who=()):
        """dt seconds more. who: (feet, half width, height) of those walking about, who push them aside."""
        who = [(np.array(p, np.float32), float(h), float(t)) for p, h, t in who]
        things = []
        for k, (p, half, tall) in enumerate(who):
            v = (p - self._was[k]) / dt if k < len(self._was) and dt > 0 else np.zeros(3)
            if np.linalg.norm(v) > 20:                   # (somebody else, or somewhere else)
                v = np.zeros(3)
            r = min(half, tall / 2)
            things.append((p[0], p[1] + r, p[2], r, max(0.0, tall - 2 * r), *v))
        self._was = [p for p, _, _ in who]
        things += self._hands
        self._hands = []
        rows = np.array(things, np.float32).reshape(-1, 8)
        return _lib.vx_bits_step(self._b, float(dt), _ptr(rows, ctypes.c_float) if len(rows) else None, len(rows))

    def hands(self, view):
        """A player's hands in a headset (andopy_gui.vr) push them, and a grip picks one up; opened, it's thrown."""
        from andopy_gui import vr
        stage = vr.stage(view)
        if stage is None or not stage.world.on:
            for i in list(self._held):
                self.drop(self._held.pop(i)[0])
            return
        origin = np.asarray(stage.world.origin, float)
        for h in stage.hands:
            got = self._held.get(h.side)
            if not h.here:
                if got:
                    self.drop(self._held.pop(h.side)[0])
                continue
            m = np.array(h.grip.matrix, float)
            m[:3, :3] = h.aim.R
            m = origin @ m
            now, p = time_module.perf_counter(), m[:3, 3]
            if got is None:
                if "grip" in h.pressed and not h.busy:
                    i = self.take(p)
                    if i:
                        lie = np.linalg.inv(m) @ self.where(i)
                        lie[:3, 3] *= min(1.0, 0.05 / max(1e-6, float(np.linalg.norm(lie[:3, 3]))))
                        got = self._held[h.side] = [i, lie, [(now, p)]]
                        h.buzz(0.3, 0.02)
                if got is None:
                    v = getattr(h, "_bits_was", None)
                    v = (p - v[1]) / max(1e-3, now - v[0]) if v is not None else np.zeros(3)
                    self._hands.append((*p, 0.05, 0.0, *np.clip(v, -4, 4)))
                    h._bits_was = now, p
                    continue
            got[2] = [(t, q) for t, q in got[2] if now - t < 0.12][-8:] + [(now, p)]
            h.busy = h.keeps = True
            h.shape = "hold"
            if not self.hold(got[0], m @ got[1]):
                self._held.pop(h.side)
            elif "grip" not in h.held:
                (t, q), i = got[2][0], self._held.pop(h.side)[0]
                self.drop(i, (p - q) / max(0.01, now - t))

    def take(self, p, reach=REACH):
        """Takes hold of the cube nearest p, if one's within reach: its number, or 0. It goes where hold() says."""
        return _lib.vx_bits_take(self._b, _ptr(np.array(p, np.float32), ctypes.c_float), float(reach))

    def where(self, i):
        """The matrix of cube number i, or None if it's gone."""
        from andopy_gui import physics
        out = np.zeros(7, np.float32)
        if not _lib.vx_bits_where(self._b, i, _ptr(out, ctypes.c_float)):
            return None
        return physics.matrix(out[:3], out[3:])

    def hold(self, i, matrix):
        """Where a cube that's been taken should be. False if it's gone."""
        from andopy_gui import physics
        m = np.asarray(matrix, float)
        to = np.array([*m[:3, 3], *physics.quaternion(m[:3, :3])], np.float32)
        return bool(_lib.vx_bits_hold(self._b, i, _ptr(to, ctypes.c_float)))

    def drop(self, i, speed=(0.0, 0.0, 0.0), turning=(0.0, 0.0, 0.0)):
        """Lets go of a cube, thrown at speed."""
        v, w = np.array(speed, np.float32), np.array(turning, np.float32)
        _lib.vx_bits_drop(self._b, i, _ptr(v, ctypes.c_float), _ptr(w, ctypes.c_float))

    def look(self):
        """(n, 16) floats, for drawing: middle, half a side; quaternion; texture layer, which part of the block (x, y,
        z, 0..1); tint, and how much of the block."""
        return self.rows[:_lib.vx_bits_rows(self._b, _ptr(self.rows, ctypes.c_float))]

    def clear(self):
        """No more of them: another level, or the same one from the start."""
        _lib.vx_bits_clear(self._b)
        self._held, self._was = {}, []


def flicker(p, amount, time):
    """How much block light at a point p (x, y, z) is scaled by its flicker (amount 0..1) at a time: three
    slow sine waves in space and time, so neighbouring blocks waver together (the shader does the same)."""
    if amount <= 0.0:
        return 1.0
    t = time * (1.5 + 4.5 * amount)
    n = sum(a * math.sin(t * k + 0.25 * (d[0] * p[0] + d[1] * p[1] + d[2] * p[2])) for a, k, d in _WAVES)
    return 1.0 + 0.07 * amount * n


def _glsl_waves():
    return " + ".join(f"{a} * sin(t * {k} + dot(q, vec3({d[0]}, {d[1]}, {d[2]})))" for a, k, d in _WAVES)


# compute_lighting for stb_voxel_render (STBVOX_CONFIG_LIGHTING): light from the world's light textures
_LIGHTING = """
uniform lowp sampler3D light_tex;
uniform lowp sampler3D sky_tex;
uniform vec4 light_size;
uniform vec4 light_info;
uniform float light_curve[16];

float vx_curve(float l) {
   l = clamp(l, 0.0, 15.0);
   int i = int(floor(l));
   return mix(light_curve[i], light_curve[min(i + 1, 15)], l - float(i));
}

float vx_flicker(vec3 q, float f) {
   if (f <= 0.004) return 1.0;
   float t = light_info.x * (1.5 + 4.5 * f);
   q *= 0.25;
   return 1.0 + 0.07 * f * (WAVES);
}

vec3 compute_lighting(vec3 pos, vec3 norm, vec3 albedo, vec3 ambient) {
   if (light_size.w < 0.5) return albedo * ambient;
   vec3 p = pos + norm * 0.5;
   vec3 uvw = p.zyx / light_size.xyz;
   vec4 b = texture(light_tex, uvw);
   float sky = texture(sky_tex, uvw).r * 15.0 - (15.0 - light_info.y);
   float m = max(b.r, max(b.g, b.b));
   float blk = m * 15.0 * vx_flicker(p.xzy, b.a);
   vec3 tint = m > 0.002 ? b.rgb / m : vec3(1.0);
   tint = mix(vec3(1.0), tint, smoothstep(-1.0, 1.5, blk - sky));
   return albedo * ambient * vx_curve(max(sky, blk)) * tint;
}
""".replace("WAVES", _glsl_waves())

# snow layers: their own quads (World.layer_mesh), shaded like the world's faces
_LAYER_VS = """#version 300 es
in vec3 attr_pos;
in vec3 attr_uvl;
in vec3 attr_normal;
uniform mat4 model_view;
out vec3 voxelspace_pos;
out vec3 v_uvl;
out vec3 v_normal;
void main() {
   voxelspace_pos = attr_pos;
   v_uvl = attr_uvl;
   v_normal = attr_normal;
   gl_Position = model_view * vec4(attr_pos, 1.0);
}
"""

_LAYER_FS = """#version 300 es
precision highp float;
precision lowp sampler2DArray;
precision lowp sampler3D;
in vec3 voxelspace_pos;
in vec3 v_uvl;
in vec3 v_normal;
uniform vec4 camera_pos;
uniform vec4 ambient[4];
uniform sampler2DArray tex_array[2];
out vec4 outcolor;
vec3 compute_lighting(vec3 pos, vec3 norm, vec3 albedo, vec3 ambient);
void main() {
   vec3 albedo = texture(tex_array[0], v_uvl).rgb;
   vec3 amb = clamp(dot(v_normal, ambient[0].xyz) * ambient[1].xyz + ambient[2].xyz, 0.0, 1.0);
   vec3 lit = compute_lighting(voxelspace_pos, v_normal, albedo, amb);
   vec3 d = voxelspace_pos - camera_pos.xyz;
   float f = clamp(dot(d, d) * ambient[3].w, 0.0, 1.0);
   f = 3.0 * f * f - 2.0 * f * f * f;
   outcolor = vec4(mix(lit, ambient[3].xyz, f), 1.0);
}
"""


# the little cubes of broken blocks (Bits): one mesh, a row of Bits.look() each, shaded like the world's faces
_BITS_VS = """#version 300 es
in vec3 corner;
in vec3 side;
in vec4 where;
in vec4 turn;
in vec4 look;
in vec4 tint;
uniform mat4 model_view;
out vec3 voxelspace_pos;
out vec3 v_uvl;
out vec3 v_normal;
out vec3 v_tint;
out vec3 v_in;
vec3 turned(vec3 v) { return v + 2.0 * cross(turn.xyz, cross(turn.xyz, v) + turn.w * v); }
void main() {
   voxelspace_pos = (where.xyz + turned(corner) * where.w).xzy;
   v_normal = turned(side).xzy;
   vec3 p = look.yzw + (corner * 0.5 + 0.5) * tint.w;
   v_uvl = vec3(abs(side.x) > 0.5 ? p.zy : abs(side.y) > 0.5 ? p.xz : p.xy, look.x);
   v_uvl.y = 1.0 - v_uvl.y;
   v_tint = tint.rgb;
   v_in = corner;
   gl_Position = model_view * vec4(voxelspace_pos, 1.0);
}
"""
_BITS_FS = _LAYER_FS.replace("in vec3 v_normal;", "in vec3 v_normal;\nin vec3 v_tint;\nin vec3 v_in;").replace(
    "   vec3 albedo = texture(tex_array[0], v_uvl).rgb;",
    "   vec4 t = texture(tex_array[0], v_uvl);\n"          # (what's glass or a gap in the leaves: a plain bit of it)
    "   vec3 e = step(0.72, abs(v_in));\n"
    "   if (v_tint.g > 1.5 && t.a < 0.5 && e.x + e.y + e.z < 1.5) discard;\n"
    "   vec4 all_ = textureLod(tex_array[0], v_uvl, 8.0);\n"
    "   vec3 albedo = mix(all_.rgb / max(all_.a, 0.05), t.rgb, step(0.5, t.a));").replace(
    "   vec3 lit = compute_lighting(voxelspace_pos, v_normal, albedo, amb);",
    "   vec3 lit = v_tint.r > 1.5 ? albedo :\n"
    "      compute_lighting(voxelspace_pos + vec3(0, 0, 0.35), vec3(0), albedo, amb);")


class _LayerProgram:
    """The program for snow layers, or little cubes: answers _use and _mv like a _Program."""

    def __init__(self, vs=_LAYER_VS, fs=_LAYER_FS, attributes=("attr_pos", "attr_uvl", "attr_normal")):
        from andopy_gui import gl
        from andopy_gui.gl import gles as g
        self.program = gl.program(vs, fs + _LIGHTING, attributes={n: i for i, n in enumerate(attributes)})
        self.loc = {n: g.glGetUniformLocation(self.program, n)
                    for n in ("model_view", "transform", "camera_pos", "normal_table", "ambient", "tex_array",
                              "texscale", "color_table", "texgen", "light_tex", "sky_tex", "light_size",
                              "light_info", "light_curve")}


def _layer_vao(data, ebo):
    from andopy_gui.gl import gles as g
    vao = g.glGenVertexArrays(1)
    g.glBindVertexArray(vao)
    vbo = g.glGenBuffers(1)
    g.glBindBuffer(g.GL_ARRAY_BUFFER, vbo)
    g.glBufferData(g.GL_ARRAY_BUFFER, data, g.GL_STATIC_DRAW)
    for k in range(3):
        g.glEnableVertexAttribArray(k)
        g.glVertexAttribPointer(k, 3, g.GL_FLOAT, g.GL_FALSE, 36, 12 * k)
    g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, ebo)
    g.glBindVertexArray(0)
    return vao, vbo


def _uniforms(model_mesher=False):
    lib = _load()
    fn = lib.vxm_uniform if model_mesher else lib.vx_uniform
    out = {}
    t, per, n = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
    name, default = ctypes.c_char_p(), ctypes.POINTER(ctypes.c_float)()
    for k, key in enumerate(_UNIFORMS):
        if fn(k, ctypes.byref(t), ctypes.byref(per), ctypes.byref(n), ctypes.byref(name), ctypes.byref(default)):
            vals = None
            if default:
                vals = np.ctypeslib.as_array(default, (n.value * max(per.value, 1),)).copy()
            out[key] = (name.value.decode(), t.value, per.value, n.value, vals)
    return out


_DISCARD = "   outcolor = final_color;\n"


class _Program:
    def __init__(self, vs, fs, cutout):
        from andopy_gui import gl
        from andopy_gui.gl import gles as g
        if cutout:
            fs = fs.replace(_DISCARD, "   if (fragment_alpha < 0.5) discard;\n" + _DISCARD)
        self.program = gl.program(vs, fs, attributes={"attr_vertex": 0, "attr_face": 1})
        self.loc = {}
        for n in ("model_view", "transform", "camera_pos", "normal_table", "ambient", "tex_array", "texscale",
                  "color_table", "texgen", "light_tex", "sky_tex", "light_size", "light_info", "light_curve"):
            self.loc[n] = g.glGetUniformLocation(self.program, n)


def _vao(data, ebo):
    from andopy_gui.gl import gles as g
    vao = g.glGenVertexArrays(1)
    g.glBindVertexArray(vao)
    vbo = g.glGenBuffers(1)
    g.glBindBuffer(g.GL_ARRAY_BUFFER, vbo)
    g.glBufferData(g.GL_ARRAY_BUFFER, data, g.GL_STATIC_DRAW)
    g.glEnableVertexAttribArray(0)
    g.glVertexAttribIPointer(0, 1, g.GL_UNSIGNED_INT, 8, 0)
    g.glEnableVertexAttribArray(1)
    g.glVertexAttribIPointer(1, 4, g.GL_UNSIGNED_BYTE, 8, 4)
    g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, ebo)
    g.glBindVertexArray(0)
    return vao, vbo


class Renderer:
    """Draws voxel worlds, blocks (held or dropped) and VoxelModels with stb_voxel_render's shaders. Make it
    while GL runs; between begin(camera, frame) and end(), draw_world, draw_block and VoxelModel.draw as
    often as you like.

    remesh: chunks meshed per draw_world (nearest the camera first)."""

    def __init__(self, blocks=None, remesh=6):
        from andopy_gui.gl import gles as g
        lib = _load()
        self.blocks = blocks or default_blocks()
        self.remesh = remesh
        self.world_vs = lib.vx_shader(0).decode()
        fs = lib.vx_shader(1).decode() + _LIGHTING
        self.solid = _Program(self.world_vs, fs, cutout=True)
        self.blend = _Program(self.world_vs, fs, cutout=False)
        self.model = _Program(lib.vxm_shader(0).decode(), lib.vxm_shader(1).decode(), cutout=False)
        self.defaults = _uniforms()
        self.model_defaults = _uniforms(True)
        # the block textures, one layer each
        layers = _texture_layers(self.blocks)
        self._layers_version = self.blocks.version
        self.texture = g.glGenTextures(1)
        self._upload_layers(layers)
        self.chunks = {}          # (cx, cz) -> [(vao, vbo, quads) opaque, (...) blended, transform]
        self.layers = {}          # (cx, cz) -> (vao, vbo, quads): snow layers
        self.layer = None         # their program, made when first needed
        self.cubes = None         # and the little cubes': (program, vertex array, buffer)
        self.world = None
        self._block_meshes = {}
        self._ebo, self._ebo_quads = g.glGenBuffers(1), 0
        self._grow_ebo(4096)
        self._tiny = None
        self.colours = np.zeros((64, 4), np.float32)
        self.colours[:] = 1.0
        for k, c in enumerate(self.blocks.colours[:64]):
            self.colours[k] = c
        self.stats = {"chunks": 0, "quads": 0, "meshed": 0}
        self._frame = None
        self._light = None        # the world's light textures: (rgba, sky)
        self._t0 = time_module.perf_counter()
        self.time = 0.0
        self.light = 1.0
        # draw lists go to native code in one call each (False: a Python loop, as before)
        from andopy_gui.gl import batch
        self._batch = batch
        self.batched = batch.available()

    def _upload_layers(self, layers):
        from andopy_gui.gl import gles as g
        n, t = layers.shape[0], layers.shape[1]
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, self.texture)
        g.glTexImage3D(g.GL_TEXTURE_2D_ARRAY, 0, g.GL_RGBA8, t, t, n, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                       np.ascontiguousarray(layers))
        g.glGenerateMipmap(g.GL_TEXTURE_2D_ARRAY)
        g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, g.GL_TEXTURE_MIN_FILTER, g.GL_NEAREST_MIPMAP_LINEAR)
        g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, g.GL_TEXTURE_MAG_FILTER, g.GL_NEAREST)
        g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, g.GL_TEXTURE_WRAP_S, g.GL_REPEAT)
        g.glTexParameteri(g.GL_TEXTURE_2D_ARRAY, g.GL_TEXTURE_WRAP_T, g.GL_REPEAT)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, 0)

    def _grow_ebo(self, quads):
        from andopy_gui.gl import gles as g
        if quads <= self._ebo_quads:
            return
        n = max(quads, self._ebo_quads * 2)
        q = np.arange(n, dtype=np.uint32)[:, None] * 4
        idx = (q + np.array([0, 1, 2, 0, 2, 3], dtype=np.uint32)).ravel()
        g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, self._ebo)
        g.glBufferData(g.GL_ELEMENT_ARRAY_BUFFER, idx, g.GL_STATIC_DRAW)
        g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, 0)
        self._ebo_quads = n
        # every vertex array uses the same index buffer: rebind it in the ones made so far
        for parts in self.chunks.values():
            for vao, _, _ in parts[:2]:
                if vao:
                    g.glBindVertexArray(vao)
                    g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, self._ebo)
        for parts in list(self._block_meshes.values()) + list(self.layers.values()):
            g.glBindVertexArray(parts[0])
            g.glBindBuffer(g.GL_ELEMENT_ARRAY_BUFFER, self._ebo)
        g.glBindVertexArray(0)

    # -- frames
    def begin(self, camera, frame, sky=(0.62, 0.78, 0.95), sun=(0.35, -1.0, 0.25), daylight=1.0, fog=None,
              light=1.0, time=None):
        """Starts a frame: camera (andopy_gui.scene camera), frame (gl's), sky (the fog colour), sun (the
        direction it shines), daylight 0..1 (night to noon), fog (far distance; default the camera's far).
        daylight here only tints the ambient light a little; set World.daylight to darken the sky light in
        the world's meshes (torch light stays bright). time (seconds; default the clock) drives the torch
        flicker: r.time is what World.light_rgb wants."""
        from andopy_gui.gl import gles as g
        aspect = frame.width / max(1, frame.height)
        self.view = np.asarray(camera.view_matrix(), dtype=np.float32)
        self.projection = np.asarray(camera.projection_matrix(aspect), dtype=np.float32)
        self.pv = self.projection @ self.view
        self.eye = np.asarray(camera.position, dtype=np.float32)
        d = -np.asarray(sun, dtype=np.float32)
        d /= max(1e-6, float(np.linalg.norm(d)))
        day = 0.6 + 0.4 * max(0.0, min(1.0, daylight))
        far = float(fog or camera.far)
        self.ambient = np.array([[d[0], d[2], d[1], 0.0],
                                 [0.35 * day, 0.33 * day, 0.30 * day, 0.0],
                                 [0.62 * day, 0.64 * day, 0.70 * day, 0.0],
                                 [sky[0], sky[1], sky[2], 1.0 / (far * far)]], dtype=np.float32)
        self.cam_vox = np.array([self.eye[0], self.eye[2], self.eye[1], 0.0], dtype=np.float32)
        self.light = light
        self.time = float(time) if time is not None else time_module.perf_counter() - self._t0
        g.glEnable(g.GL_DEPTH_TEST)
        g.glEnable(g.GL_CULL_FACE)
        g.glCullFace(g.GL_BACK)
        self._frame = frame

    def end(self):
        from andopy_gui.gl import gles as g
        g.glBindVertexArray(0)
        g.glUseProgram(0)
        g.glDisable(g.GL_CULL_FACE)
        g.glDisable(g.GL_BLEND)
        g.glDepthMask(g.GL_TRUE)

    def _use(self, p, ambient_scale=1.0, colours=True, model=False, lit=False):
        from andopy_gui.gl import gles as g
        g.glUseProgram(p.program)
        defaults = self.model_defaults if model else self.defaults
        L = p.loc
        if L["normal_table"] >= 0:
            g.glUniform3fv(L["normal_table"], 32, defaults["normals"][4])
        if L["camera_pos"] >= 0:
            g.glUniform4fv(L["camera_pos"], 1, self.cam_vox)
        a = self.ambient.copy()
        a[1:3, :3] *= np.asarray(ambient_scale, np.float32)
        self._amb = a
        if L["ambient"] >= 0:
            g.glUniform4fv(L["ambient"], 4, a)
        if model:
            return
        if L["texscale"] >= 0:
            g.glUniform4fv(L["texscale"], 64, defaults["texscale"][4])
        if L["texgen"] >= 0:
            g.glUniform3fv(L["texgen"], 64, defaults["texgen"][4])
        if L["color_table"] >= 0:
            g.glUniform4fv(L["color_table"], 64, self.colours)
        if L["tex_array"] >= 0:
            g.glUniform1iv(L["tex_array"], 2, np.zeros(2, np.int32))
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glBindTexture(g.GL_TEXTURE_2D_ARRAY, self.texture)
        if L["light_size"] < 0:
            return
        if not (lit and self._light and self.world is not None):
            g.glUniform4f(L["light_size"], 1.0, 1.0, 1.0, 0.0)
            return
        sx, sy, sz = self.world.size
        g.glUniform4f(L["light_size"], float(sy), float(sz), float(sx), 1.0)
        g.glUniform4f(L["light_info"], self.time, self.world.daylight, 0.0, 0.0)
        g.glUniform1fv(L["light_curve"], 16, self.world.light_curve())
        for unit, (name, tex) in enumerate(zip(("light_tex", "sky_tex"), self._light), 1):
            g.glActiveTexture(g.GL_TEXTURE0 + unit)
            g.glBindTexture(g.GL_TEXTURE_3D, tex)
            g.glUniform1i(L[name], unit)
        g.glActiveTexture(g.GL_TEXTURE0)

    def _update_light(self, world):
        """Uploads the world's light into two 3D textures (sized y, z, x, as the world's arrays are laid
        out): all of it the first time, then just the columns whose light changed."""
        from andopy_gui.gl import gles as g
        sx, sy, sz = world.size
        box = world.light_changes()
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        if self._light is None:
            self._light = (g.glGenTextures(1), g.glGenTextures(1))
            rgba, sky = world.light_texels(0, 0, sx, sz)
            for tex, fmt, inner, data in ((self._light[0], g.GL_RGBA, g.GL_RGBA8, rgba),
                                          (self._light[1], g.GL_RED, g.GL_R8, sky)):
                g.glBindTexture(g.GL_TEXTURE_3D, tex)
                g.glTexImage3D(g.GL_TEXTURE_3D, 0, inner, sy, sz, sx, 0, fmt, g.GL_UNSIGNED_BYTE, data)
                for k in (g.GL_TEXTURE_MIN_FILTER, g.GL_TEXTURE_MAG_FILTER):
                    g.glTexParameteri(g.GL_TEXTURE_3D, k, g.GL_LINEAR)
                for k in (g.GL_TEXTURE_WRAP_S, g.GL_TEXTURE_WRAP_T, g.GL_TEXTURE_WRAP_R):
                    g.glTexParameteri(g.GL_TEXTURE_3D, k, g.GL_CLAMP_TO_EDGE)
        elif box:
            x0, z0, x1, z1 = box
            rgba, sky = world.light_texels(x0, z0, x1, z1)
            for tex, fmt, data in ((self._light[0], g.GL_RGBA, rgba), (self._light[1], g.GL_RED, sky)):
                g.glBindTexture(g.GL_TEXTURE_3D, tex)
                g.glTexSubImage3D(g.GL_TEXTURE_3D, 0, 0, z0, x0, sy, z1 - z0, x1 - x0, fmt, g.GL_UNSIGNED_BYTE,
                                  data)
        g.glBindTexture(g.GL_TEXTURE_3D, 0)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 4)

    def _release_light(self):
        from andopy_gui.gl import gles as g
        if self._light:
            g.glDeleteTextures(2, (ctypes.c_uint * 2)(*self._light))
        self._light = None

    def _mv(self, p, matrix):
        from andopy_gui.gl import gles as g
        g.glUniformMatrix4fv(p.loc["model_view"], 1, g.GL_TRUE, np.ascontiguousarray(matrix, dtype=np.float32))

    def _local(self, p, model):
        """For a mesh placed by model (mesh space -> world): the camera, the sun and the fog distance in the
        mesh's own space, which is where stb_voxel_render's shaders work them out."""
        from andopy_gui.gl import gles as g
        inv = np.linalg.inv(np.asarray(model, dtype=np.float64))
        eye = inv @ np.array([self.eye[0], self.eye[1], self.eye[2], 1.0])
        a = self._amb.copy()
        sun = inv[:3, :3] @ np.array([a[0, 0], a[0, 2], a[0, 1]])  # ambient keeps it z up
        a[0, :3] = sun / max(1e-9, float(np.linalg.norm(sun)))
        k = abs(float(np.linalg.det(model[:3, :3]))) ** (1.0 / 3.0)
        a[3, 3] = self._amb[3, 3] * k * k
        if p.loc["camera_pos"] >= 0:
            g.glUniform4fv(p.loc["camera_pos"], 1, np.array([eye[0], eye[1], eye[2], 0.0], np.float32))
        if p.loc["ambient"] >= 0:
            g.glUniform4fv(p.loc["ambient"], 4, a.astype(np.float32))

    # -- worlds
    def _check_world(self, world):
        from andopy_gui.gl import gles as g
        if world is not self.world:
            self.release_chunks()
            self._release_light()
            self.world = world
        if self.blocks.version != self._layers_version:
            self._upload_layers(_texture_layers(self.blocks))
            self._layers_version = self.blocks.version
            self._block_meshes.clear()
        return g

    def release_chunks(self):
        from andopy_gui.gl import gles as g
        for parts in self.chunks.values():
            for vao, vbo, _ in parts[:2]:
                if vao:
                    g.glDeleteVertexArrays(1, (ctypes.c_uint * 1)(vao))
                    g.glDeleteBuffers(1, (ctypes.c_uint * 1)(vbo))
        for vao, vbo, _ in self.layers.values():
            g.glDeleteVertexArrays(1, (ctypes.c_uint * 1)(vao))
            g.glDeleteBuffers(1, (ctypes.c_uint * 1)(vbo))
        self.chunks, self.layers = {}, {}

    def update(self, world, near=None, budget=None):
        """Remeshes up to budget out-of-date chunks of world, nearest near (x, z) first. Returns how many."""
        self._check_world(world)
        if near is None:
            near = (self.eye[0], self.eye[2]) if self._frame is not None else (world.size[0] / 2, world.size[2] / 2)
        todo = world.dirty_chunks(near, budget or self.remesh)
        for cx, cz in todo:
            self._upload_chunk(world, cx, cz)
        self.stats["meshed"] = len(todo)
        return len(todo)

    def build_all(self, world):
        """Meshes every chunk now (a loading screen's job)."""
        self._check_world(world)
        while True:
            todo = world.dirty_chunks((0, 0), 256)
            if not todo:
                break
            for cx, cz in todo:
                self._upload_chunk(world, cx, cz)

    def _upload_chunk(self, world, cx, cz):
        from andopy_gui.gl import gles as g
        meshes, transform = world.mesh_chunk(cx, cz)
        old = self.chunks.get((cx, cz))
        parts = []
        for k, (data, quads) in enumerate(meshes):
            prev = old[k] if old else (0, 0, 0)
            if not quads:
                if prev[0]:
                    g.glDeleteVertexArrays(1, (ctypes.c_uint * 1)(prev[0]))
                    g.glDeleteBuffers(1, (ctypes.c_uint * 1)(prev[1]))
                parts.append((0, 0, 0))
                continue
            self._grow_ebo(quads)
            if prev[0]:
                g.glBindBuffer(g.GL_ARRAY_BUFFER, prev[1])
                g.glBufferData(g.GL_ARRAY_BUFFER, data, g.GL_STATIC_DRAW)
                g.glBindBuffer(g.GL_ARRAY_BUFFER, 0)
                parts.append((prev[0], prev[1], quads))
            else:
                vao, vbo = _vao(data, self._ebo)
                parts.append((vao, vbo, quads))
        parts.append(transform)
        self.chunks[(cx, cz)] = parts
        data, quads = world.layer_mesh()
        prev = self.layers.pop((cx, cz), None)
        if quads:
            self._grow_ebo(quads)
            if prev:
                g.glBindBuffer(g.GL_ARRAY_BUFFER, prev[1])
                g.glBufferData(g.GL_ARRAY_BUFFER, np.ascontiguousarray(data), g.GL_STATIC_DRAW)
                g.glBindBuffer(g.GL_ARRAY_BUFFER, 0)
                self.layers[(cx, cz)] = (prev[0], prev[1], quads)
            else:
                self.layers[(cx, cz)] = _layer_vao(np.ascontiguousarray(data), self._ebo) + (quads,)
        elif prev:
            g.glDeleteVertexArrays(1, (ctypes.c_uint * 1)(prev[0]))
            g.glDeleteBuffers(1, (ctypes.c_uint * 1)(prev[1]))

    def _visible(self, world):
        """Chunks in the view frustum, with their distances."""
        from andopy_gui import stereo
        keys = list(self.chunks)
        if not keys:
            return []
        sy = world.size[1]
        c = np.array(keys, dtype=np.float32) * CHUNK
        corners = np.zeros((len(keys), 8, 4), np.float32)
        for k in range(8):
            corners[:, k, 0] = c[:, 0] + (CHUNK if k & 1 else 0)
            corners[:, k, 1] = sy if k & 2 else 0
            corners[:, k, 2] = c[:, 1] + (CHUNK if k & 4 else 0)
        corners[:, :, 3] = 1
        clip = corners @ (stereo.wide(self.projection) @ self.view).T
        w = clip[..., 3:4]
        out = np.zeros(len(keys), bool)
        for axis in range(3):
            out |= np.all(clip[..., axis] > w[..., 0], axis=1) | np.all(clip[..., axis] < -w[..., 0], axis=1)
        centre = c + CHUNK / 2
        dist = np.hypot(centre[:, 0] - self.eye[0], centre[:, 1] - self.eye[2])
        return [(float(dist[i]), keys[i]) for i in range(len(keys)) if not out[i]]

    def draw_world(self, world, update=True):
        """Draws a world: meshes some dirty chunks first (update), opaque chunks front to back, then water and
        glass back to front."""
        g = self._check_world(world)
        if update:
            self.update(world)
        self._update_light(world)
        vis = sorted(self._visible(world))
        mv = self.pv @ _SWAP
        p = self.solid
        self._use(p, self.light, lit=True)
        self._mv(p, mv)
        quads = self._draw_meshes(p, [(c[0][0], c[0][2], c[2]) for c in (self.chunks[k] for _, k in vis)])
        layered = [key for _, key in vis if key in self.layers]
        if layered:  # snow layers
            if self.layer is None:
                self.layer = _LayerProgram()
            p = self.layer
            self._use(p, self.light, lit=True)
            self._mv(p, mv)
            g.glDisable(g.GL_CULL_FACE)
            quads += self._draw_meshes(p, [(self.layers[k][0], self.layers[k][2], None) for k in layered])
            g.glEnable(g.GL_CULL_FACE)
        if world._bits is not None and len(world._bits):
            self._draw_bits(world._bits, mv)
        blended = [(d, key) for d, key in vis if self.chunks[key][1][2]]
        if blended:
            p = self.blend
            self._use(p, self.light, lit=True)
            self._mv(p, mv)
            g.glEnable(g.GL_BLEND)
            g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
            g.glDepthMask(g.GL_FALSE)
            g.glDisable(g.GL_CULL_FACE)
            quads += self._draw_meshes(p, [(self.chunks[k][1][0], self.chunks[k][1][2], self.chunks[k][2])
                                           for _, k in sorted(blended, reverse=True)])
            g.glDepthMask(g.GL_TRUE)
            g.glDisable(g.GL_BLEND)
            g.glEnable(g.GL_CULL_FACE)
        g.glBindVertexArray(0)
        self.stats["chunks"], self.stats["quads"] = len(vis), quads

    def _draw_bits(self, bits, mv):
        """All the little cubes of broken blocks, in one call."""
        from andopy_gui.gl import gles as g
        rows = bits.look()
        if self.cubes is None:
            p = _LayerProgram(_BITS_VS, _BITS_FS, ("corner", "side", "where", "turn", "look", "tint"))
            points = []
            for k in range(3):
                for way in (-1.0, 1.0):
                    n, u, v = np.zeros(3), np.zeros(3), np.zeros(3)
                    n[k], u[(k + 1) % 3], v[(k + 2) % 3] = way, way, 1.0
                    for a, b in ((-1, -1), (1, -1), (1, 1), (-1, -1), (1, 1), (-1, 1)):
                        points.append((*(n + a * u + b * v), *n))
            vao, cube, buf = g.glGenVertexArrays(1), g.glGenBuffers(1), g.glGenBuffers(1)
            g.glBindVertexArray(vao)
            g.glBindBuffer(g.GL_ARRAY_BUFFER, cube)
            g.glBufferData(g.GL_ARRAY_BUFFER, np.array(points, np.float32), g.GL_STATIC_DRAW)
            for k in range(2):
                g.glEnableVertexAttribArray(k)
                g.glVertexAttribPointer(k, 3, g.GL_FLOAT, g.GL_FALSE, 24, 12 * k)
            g.glBindBuffer(g.GL_ARRAY_BUFFER, buf)
            for k in range(4):
                g.glEnableVertexAttribArray(2 + k)
                g.glVertexAttribPointer(2 + k, 4, g.GL_FLOAT, g.GL_FALSE, 64, 16 * k)
                g.glVertexAttribDivisor(2 + k, 1)
            self.cubes = p, vao, buf
        p, vao, buf = self.cubes
        self._use(p, self.light, lit=True)
        self._mv(p, mv)
        g.glBindVertexArray(vao)
        g.glBindBuffer(g.GL_ARRAY_BUFFER, buf)
        g.glBufferData(g.GL_ARRAY_BUFFER, np.ascontiguousarray(rows), g.GL_STREAM_DRAW)
        g.glDisable(g.GL_CULL_FACE)
        g.glDrawArraysInstanced(g.GL_TRIANGLES, 0, 36, len(rows))
        g.glEnable(g.GL_CULL_FACE)
        g.glBindVertexArray(0)
        self.stats["bits"] = len(rows)

    def _draw_meshes(self, p, meshes):
        """Draws [(vao, quads, transform or None)] with program p: in one native call (andopy_gui.gl.batch)
        when it can, else a GL call or three per mesh. Returns the quads drawn."""
        from andopy_gui.gl import gles as g
        meshes = [m for m in meshes if m[1]]
        if not meshes:
            return 0
        loc = p.loc["transform"] if meshes[0][2] is not None else -1
        if self.batched:
            transforms = np.array([m[2] for m in meshes], np.float32) if loc >= 0 else None
            self._batch.draw_list([m[0] for m in meshes], [m[1] * 6 for m in meshes], transforms, loc)
        else:
            for vao, n, transform in meshes:
                if loc >= 0:
                    g.glUniform3fv(loc, 3, transform)
                g.glBindVertexArray(vao)
                g.glDrawElements(g.GL_TRIANGLES, n * 6, g.GL_UNSIGNED_INT, 0)
        return sum(m[1] for m in meshes)

    # -- single blocks
    def _block_mesh(self, block_id):
        if block_id not in self._block_meshes:
            if self._tiny is None:
                self._tiny = World((1, 2, 1), self.blocks)
            t = self._tiny
            t._sync()
            t.ids[...] = 0
            t.meta[...] = 0
            t.ids[0, 0, 0] = block_id
            t.meta[0, 0, 0] = 8 if self.blocks[block_id].fluid else 0
            t.light[...] = 15
            _lib.vx_touch_all(t._w)
            meshes, transform = t.mesh_chunk(0, 0)
            data = np.concatenate([meshes[0][0], meshes[1][0]])
            quads = meshes[0][1] + meshes[1][1]
            self._grow_ebo(max(1, quads))
            vao, vbo = _vao(data if quads else np.zeros(32, np.uint8), self._ebo)
            self._block_meshes[block_id] = (vao, vbo, quads, transform)
        return self._block_meshes[block_id]

    def draw_block(self, block, matrix, light=1.0):
        """Draws one block (id or name) as a 1 m cube (or its shape) centred on matrix's origin: dropped items,
        the block in your hand. light 0..1 dims it, or (r, g, b) tints it too (World.light_rgb)."""
        from andopy_gui.gl import gles as g
        bid = self.blocks.id(block)
        if bid <= 0:
            return
        self._check_world(self.world)
        vao, _, quads, transform = self._block_mesh(bid)
        if not quads:
            return
        p = self.solid
        self._use(p, self.light * np.asarray(light, np.float32))
        m = np.asarray(matrix, dtype=np.float32) @ np.array(
            [[1, 0, 0, -0.5], [0, 1, 0, -0.5], [0, 0, 1, -0.5], [0, 0, 0, 1]], dtype=np.float32)
        self._mv(p, self.pv @ m @ _SWAP)
        self._local(p, m @ _SWAP)
        g.glUniform3fv(p.loc["transform"], 3, transform)
        blend = self.blocks[bid].fluid == "water"
        if blend:
            g.glEnable(g.GL_BLEND)
            g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glDisable(g.GL_CULL_FACE)
        g.glBindVertexArray(vao)
        g.glDrawElements(g.GL_TRIANGLES, quads * 6, g.GL_UNSIGNED_INT, 0)
        g.glBindVertexArray(0)
        g.glEnable(g.GL_CULL_FACE)
        if blend:
            g.glDisable(g.GL_BLEND)

    def draw_sky(self, sky):
        """Draws a Sky behind everything (call it after begin, before draw_world): the gradient, the sun's
        glow, the sun and moon, and the stars at night."""
        from andopy_gui import gl
        from andopy_gui.gl import gles as g
        if getattr(self, "_sky", None) is None:
            prog = gl.program(_SKY_VS, _SKY_FS)
            names = ("inv_pv", "zenith", "horizon", "to_sun", "info", "clock", "clouds", "cloud_off", "cloud_lit",
                     "cloud_shade")
            self._sky = (prog, {n: g.glGetUniformLocation(prog, n) for n in names}, g.glGenVertexArrays(1))
        prog, loc, vao = self._sky
        rot = self.view.copy()
        rot[:3, 3] = 0.0
        inv = np.linalg.inv(self.projection.astype(np.float64) @ rot.astype(np.float64)).astype(np.float32)
        g.glUseProgram(prog)
        g.glUniformMatrix4fv(loc["inv_pv"], 1, g.GL_TRUE, np.ascontiguousarray(inv))
        g.glUniform3f(loc["zenith"], *(float(v) for v in sky.zenith))
        g.glUniform3f(loc["horizon"], *(float(v) for v in sky.horizon))
        g.glUniform3f(loc["to_sun"], *(float(v) for v in sky.to_sun))
        g.glUniform4f(loc["info"], self.time, float(sky.stars), float(sky.dusk), float(sky.overcast))
        g.glUniform1f(loc["clock"], float(sky.clock))
        g.glUniform4f(loc["clouds"], float(sky.cover), 90.0, float(sky.flash), 0.0)
        g.glUniform2f(loc["cloud_off"], float(self.eye[0] + sky.drift[0]), float(self.eye[2] + sky.drift[1]))
        g.glUniform3f(loc["cloud_lit"], *(float(v) for v in sky.cloud_lit))
        g.glUniform3f(loc["cloud_shade"], *(float(v) for v in sky.cloud_shade))
        g.glDepthMask(g.GL_FALSE)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDisable(g.GL_CULL_FACE)
        g.glBindVertexArray(vao)
        g.glDrawArrays(g.GL_TRIANGLES, 0, 3)
        g.glBindVertexArray(0)
        g.glDepthMask(g.GL_TRUE)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glEnable(g.GL_CULL_FACE)

    def draw_weather(self, sky, world, most=1400):
        """Draws a Sky's rain (streaks) or snow (flakes) in a box round the camera, after draw_world. They
        stop at roofs, trees and the ground (World.roofs, refreshed every second or so)."""
        from andopy_gui import gl
        from andopy_gui.gl import gles as g
        n = int(most * max(0.0, min(1.0, sky.precip)))
        if n < 4:
            return
        if getattr(self, "_fall", None) is None:
            prog = gl.program(_FALL_VS, _FALL_FS, attributes={"pos": 0})
            loc = {k: g.glGetUniformLocation(prog, k) for k in ("pv", "point", "color", "round_points")}
            vao, vbo = g.glGenVertexArrays(1), g.glGenBuffers(1)
            g.glBindVertexArray(vao)
            g.glBindBuffer(g.GL_ARRAY_BUFFER, vbo)
            g.glEnableVertexAttribArray(0)
            g.glVertexAttribPointer(0, 3, g.GL_FLOAT, g.GL_FALSE, 12, 0)
            g.glBindVertexArray(0)
            seeds = np.random.default_rng(7).random((most, 4)).astype(np.float32)
            self._fall = {"prog": prog, "loc": loc, "vao": vao, "vbo": vbo, "seeds": seeds, "roofs": None,
                          "roofs_t": -1e9}
        st = self._fall
        if st["roofs"] is None or st["world"] is not world or abs(self.time - st["roofs_t"]) > 1.0:
            st["roofs"], st["roofs_t"], st["world"] = world.roofs(), self.time, world
        u = st["seeds"][:n]
        t, box, high = self.time, 22.0, 14.0
        speed = 2.2 if sky.snow else 15.0
        wind = np.asarray(sky.wind, np.float32) * (0.35 if sky.snow else 0.12)
        e = self.eye
        x = e[0] + np.mod(u[:, 0] * box + wind[0] * t - e[0], box) - box / 2
        z = e[2] + np.mod(u[:, 1] * box + wind[1] * t - e[2], box) - box / 2
        y = e[1] + high / 2 - np.mod(u[:, 2] * high + t * speed * (0.8 + 0.4 * u[:, 3]) + e[1], high)
        if sky.snow:
            x = x + 0.4 * np.sin(t * 1.3 + u[:, 3] * 40.0)
            z = z + 0.4 * np.cos(t * 1.1 + u[:, 3] * 30.0)
        roofs = st["roofs"]
        ix = np.clip(np.floor(x).astype(np.int32), 0, roofs.shape[0] - 1)
        iz = np.clip(np.floor(z).astype(np.int32), 0, roofs.shape[1] - 1)
        open_air = (y > roofs[ix, iz]) & (x >= 0) & (z >= 0) & (x < roofs.shape[0]) & (z < roofs.shape[1])
        p = np.stack([x, y, z], axis=1)[open_air].astype(np.float32)
        if not len(p):
            return
        light = 0.35 + 0.65 * max(sky.daylight, 0.0)
        if sky.snow:
            data, mode, count = p, g.GL_POINTS, len(p)
            colour, size, rounded = (0.95 * light, 0.96 * light, light, 0.85), 40.0, 1.0
        else:
            tail = p - np.array([wind[0], -speed, wind[1]], np.float32) * 0.045
            data = np.stack([p, tail], axis=1).reshape(-1, 3)
            mode, count = g.GL_LINES, 2 * len(p)
            colour, size, rounded = (0.7 * light, 0.75 * light, 0.85 * light, 0.45), 1.0, 0.0
        g.glUseProgram(st["prog"])
        g.glUniformMatrix4fv(st["loc"]["pv"], 1, g.GL_TRUE, np.ascontiguousarray(self.pv, np.float32))
        g.glUniform1f(st["loc"]["point"], size)
        g.glUniform4f(st["loc"]["color"], *colour)
        g.glUniform1f(st["loc"]["round_points"], rounded)
        g.glBindVertexArray(st["vao"])
        g.glBindBuffer(g.GL_ARRAY_BUFFER, st["vbo"])
        g.glBufferData(g.GL_ARRAY_BUFFER, np.ascontiguousarray(data, np.float32), g.GL_STREAM_DRAW)
        g.glEnable(g.GL_BLEND)
        g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glDepthMask(g.GL_FALSE)
        g.glDrawArrays(mode, 0, count)
        g.glDepthMask(g.GL_TRUE)
        g.glDisable(g.GL_BLEND)
        g.glBindVertexArray(0)
        self.stats["falling"] = len(p)

    def draw_outline(self, cell, colour=(0, 0, 0, 0.6)):
        """Outlines a block (x, y, z): the one you're looking at."""
        from andopy_gui import scene
        from andopy_gui.gl import gles as g
        if not hasattr(self, "_outline"):
            c = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], np.float32)
            edges = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
            pts = np.array([c[i] for e in edges for i in e], np.float32)
            self._outline = scene.Mesh(pts, mode=g.GL_LINES)
        cam = _FixedCamera(self.view, self.projection, self.eye)
        e = 0.004
        m = scene.translate(cell[0] - e, cell[1] - e, cell[2] - e) @ scene.scale(1 + 2 * e)
        scene.draw(self._outline, cam, self._frame, model=m, color=colour, lit=False)


def _smooth(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


class Sky:
    """The sky for a time of day: colours that change smoothly from night through dawn, day and dusk, the sun
    and the moon, and stars that come out at night and wheel round with the clock. Renderer.draw_sky draws
    it; use sky.fog as begin's sky= so the world fades into the horizon, sky.sun as its sun= and
    sky.daylight as its daylight= (and World.day_level(sky.daylight) for the world's light).

    clock: 0..1 a day: 0 sunrise, 0.25 noon, 0.5 sunset, 0.75 midnight. overcast 0..1 greys it and hides
    the sun, moon and stars.

    Weather: set sky.weather to one of WEATHER (clear, cloudy, rain, storm, snow) and call step(dt) each
    frame: cloud cover, rain or snow and the greying of the sky move smoothly to it, clouds drift with wind
    (x, z metres a second), storms flash with lightning (flash 0..1) and changes=True picks new weather now
    and then by itself. Renderer.draw_weather draws the rain or snow round the camera."""

    # name: (cloud cover, how much falls, grey, it's snow)
    WEATHER = {"clear": (0.3, 0.0, 0.0, False), "cloudy": (0.68, 0.0, 0.25, False),
               "rain": (0.95, 0.75, 0.78, False), "storm": (1.0, 1.0, 0.9, False),
               "snow": (0.93, 0.7, 0.7, True)}

    DAY = ((0.25, 0.5, 0.92), (0.64, 0.8, 0.96))          # zenith, horizon
    DUSK = ((0.24, 0.27, 0.52), (0.98, 0.52, 0.28))
    NIGHT = ((0.008, 0.012, 0.035), (0.035, 0.045, 0.09))
    GREY = ((0.42, 0.45, 0.5), (0.58, 0.6, 0.64))

    def __init__(self, clock=0.25, overcast=0.0, tilt=0.35, weather="clear", wind=(5.0, 1.5), changes=False,
                 seed=0):
        self.tilt, self.overcast = tilt, overcast
        self.weather, self.wind, self.changes = weather, tuple(wind), changes
        cover, fall, grey, snow = self.WEATHER[weather]
        self.cover, self.precip, self.grey, self.snow = cover, fall, grey, snow
        self.flash, self.drift = 0.0, np.zeros(2, np.float64)
        self.strikes = []     # distances (m) of lightning since take_strikes(): for thunder
        self._rng = np.random.default_rng(seed)
        self._next = 120.0 + 240.0 * self._rng.random()
        self.at(clock)

    def step(self, dt):
        """Moves the weather on by dt seconds: cover, rain or snow and grey towards sky.weather, the clouds
        with the wind, lightning in a storm, and (changes) new weather every few minutes. Then call at()."""
        dt = max(0.0, float(dt))
        self.drift += np.asarray(self.wind, np.float64) * dt
        if self.changes:
            self._next -= dt
            if self._next <= 0:
                names = ["clear", "clear", "cloudy", "cloudy", "rain", "storm", "snow"]
                self.weather = names[int(self._rng.integers(len(names)))]
                self._next = 150.0 + 300.0 * self._rng.random()
        cover, fall, grey, snow = self.WEATHER[self.weather]
        k = 1.0 - math.exp(-dt / 12.0)                      # about half a minute to turn
        self.cover += (cover - self.cover) * k
        self.grey += (grey - self.grey) * k
        if snow != self.snow:                               # rain turns to snow only once it has stopped
            self.precip -= min(self.precip, dt / 6.0)
            if self.precip <= 0.01:
                self.snow = snow
        else:
            self.precip += (fall - self.precip) * k
        self.flash *= math.exp(-dt * 7.0)
        stormy = self.weather == "storm" and self.cover > 0.9
        if stormy and self._rng.random() < dt * 0.12:            # a bolt: the closer, the brighter
            d = float(250.0 + 3250.0 * self._rng.random() ** 1.5)
            self.flash = max(self.flash, float(np.clip(1.3 - d / 3000.0, 0.3, 1.0)))
            self.strikes.append(d)
        elif stormy and self._rng.random() < dt * 0.05:          # beyond the hills: a glow, a far rumble
            self.flash = max(self.flash, 0.1)
            self.strikes.append(float(4000.0 + 5000.0 * self._rng.random()))
        return self

    def take_strikes(self):
        """The distances (m) of lightning since the last call: hand them to procgen.WeatherSounds.thunder."""
        out, self.strikes = self.strikes, []
        return out

    def sound_levels(self):
        """(rain, wind) 0..1 for procgen.WeatherSounds.update: rain as it falls (not snow), wind that rises
        with the clouds, rain and snow."""
        rain = 0.0 if self.snow else self.precip
        storm = 1.0 if self.weather == "storm" else 0.0
        wind = 0.1 + 0.3 * self.grey + 0.25 * self.precip * (1.0 if self.snow else 0.5) + 0.25 * storm * self.cover
        return float(min(1.0, rain)), float(min(1.0, wind))

    def at(self, clock, overcast=None):
        """Moves the sky to a time of day (0..1). Returns self."""
        if overcast is not None:
            self.overcast = overcast
        self.clock = clock % 1.0
        a = self.clock * 2 * math.pi
        to_sun = np.array([math.cos(a), math.sin(a), self.tilt * math.sin(a) * 0.3 + self.tilt], np.float32)
        to_sun /= float(np.linalg.norm(to_sun))
        self.to_sun = to_sun
        e = float(to_sun[1])                                     # the sun's height, -1..1
        self.daylight = max(0.0, min(1.0, math.sin(a) * 3 + 0.3))
        day, night = _smooth(-0.02, 0.4, e), _smooth(0.02, -0.28, e)
        dusk = max(0.0, 1.0 - day - night)
        self.dusk = dusk
        grey = max(0.0, min(1.0, max(self.overcast, self.grey)))
        cols = []
        for k in range(2):
            c = np.array(self.DAY[k]) * day + np.array(self.DUSK[k]) * dusk + np.array(self.NIGHT[k]) * night
            g = np.array(self.GREY[k]) * (0.15 + 0.85 * max(day, 0.0) + 0.3 * dusk)
            cols.append((c * (1 - grey) + g * grey).astype(np.float32))
        self.zenith, self.horizon = cols
        self.fog = tuple(float(v) for v in self.horizon)
        self.stars = (1 - grey) * _smooth(0.05, -0.2, e) * (1 - _smooth(0.5, 0.95, self.cover))
        # clouds: lit white by day, pink and orange at dusk, a dim grey at night; storms darken them
        lit = np.array([1.0, 1.0, 1.0]) * day + np.array([1.0, 0.62, 0.48]) * dusk + np.array([0.1, 0.11, 0.15]) * night
        lit *= 1.0 - 0.5 * grey
        self.cloud_lit = (lit * 0.97).astype(np.float32)
        self.cloud_shade = (lit * (0.62 - 0.25 * grey) + cols[1] * 0.15).astype(np.float32)
        self.visibility = 1.0 - 0.45 * self.precip * (1.0 if not self.snow else 1.2) - 0.15 * grey
        self.daylight *= 1.0 - 0.35 * grey
        self.daylight = max(self.daylight, 0.85 * self.flash)
        # the light: the sun by day, the moon by night, never grazing
        light = to_sun if e > -0.05 else -to_sun
        light = np.array([light[0], max(0.3, abs(float(light[1]))), light[2]], np.float32)
        self.sun = tuple(float(v) for v in -light / float(np.linalg.norm(light)))
        return self


_FALL_VS = """#version 300 es
in vec3 pos;
uniform mat4 pv;
uniform float point;
void main() {
   gl_Position = pv * vec4(pos, 1.0);
   gl_PointSize = clamp(point / max(gl_Position.w, 0.6), 1.0, 7.0);
}
"""

_FALL_FS = """#version 300 es
precision mediump float;
uniform vec4 color;
uniform float round_points;
out vec4 outcolor;
void main() {
   if (round_points > 0.5) {
      vec2 d = gl_PointCoord - 0.5;
      if (dot(d, d) > 0.25) discard;
   }
   outcolor = color;
}
"""

_SKY_VS = """#version 300 es
out vec2 ndc;
void main() {
   vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2)) * 2.0 - 1.0;
   ndc = p;
   gl_Position = vec4(p, 0.9999, 1.0);
}
"""

_SKY_FS = """#version 300 es
precision highp float;
in vec2 ndc;
out vec4 outcolor;
uniform mat4 inv_pv;        // clip -> direction (the view's rotation and projection, no translation)
uniform vec3 zenith, horizon, to_sun;
uniform vec4 info;          // time, stars 0..1, dusk 0..1, overcast 0..1
uniform float clock;
uniform vec4 clouds;        // cover 0..1, layer height (m), lightning 0..1
uniform vec2 cloud_off;     // the camera's x, z plus the wind's drift
uniform vec3 cloud_lit, cloud_shade;

float h2(vec2 p) {
   vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
   q += dot(q, q.yzx + 33.33);
   return fract((q.x + q.y) * q.z);
}

float vnoise(vec2 p) {
   vec2 i = floor(p), f = fract(p);
   f = f * f * (3.0 - 2.0 * f);
   return mix(mix(h2(i), h2(i + vec2(1.0, 0.0)), f.x), mix(h2(i + vec2(0.0, 1.0)), h2(i + vec2(1.0, 1.0)), f.x), f.y);
}

float fbm(vec2 p) {
   float s = 0.0, a = 0.5;
   for (int i = 0; i < 4; ++i) {
      s += a * vnoise(p);
      p = p * 2.03 + vec2(17.1, 9.2);
      a *= 0.5;
   }
   return s / 0.9375;
}

float hash(vec3 p) {
   p = fract(p * vec3(0.1031, 0.1030, 0.0973));
   p += dot(p, p.yxz + 33.33);
   return fract((p.x + p.y) * p.z);
}

vec3 rot(vec3 v, vec3 axis, float a) {
   float c = cos(a), s = sin(a);
   return v * c + cross(axis, v) * s + axis * dot(axis, v) * (1.0 - c);
}

float stars(vec3 r) {
   float sum = 0.0;
   for (int layer = 0; layer < 2; ++layer) {
      float scale = layer == 0 ? 90.0 : 170.0;
      vec3 p = r * scale;
      vec3 cell = floor(p);
      float h = hash(cell + float(layer) * 17.0);
      float keep = layer == 0 ? 0.985 : 0.965;
      if (h > keep) {
         vec3 centre = cell + 0.25 + 0.5 * vec3(hash(cell + 1.3), hash(cell + 2.7), hash(cell + 4.1));
         float d = length(p - centre);
         float b = (h - keep) / (1.0 - keep);
         float tw = 0.65 + 0.35 * sin(info.x * (1.5 + 3.0 * hash(cell + 7.7)) + h * 60.0);
         sum += smoothstep(0.55, 0.0, d) * (0.35 + 0.65 * b) * tw * (layer == 0 ? 1.0 : 0.6);
      }
   }
   return sum;
}

void main() {
   vec4 w = inv_pv * vec4(ndc, 1.0, 1.0);
   vec3 r = normalize(w.xyz / w.w);
   float h = r.y;
   float up = clamp(h, 0.0, 1.0);
   vec3 col = mix(horizon, zenith, pow(up, 0.55));
   if (h < 0.0) col = mix(horizon, horizon * 0.55, clamp(-h * 3.0, 0.0, 1.0));
   float s = dot(r, to_sun);
   float clear = 1.0 - info.w;
   // the glow round the sun, wide and orange at dusk, white and tight by day
   vec3 glow = mix(vec3(1.0, 0.85, 0.6), vec3(1.0, 0.45, 0.18), info.z);
   col += glow * (pow(max(s, 0.0), 6.0) * (0.15 + 0.5 * info.z) + pow(max(s, 0.0), 200.0) * 0.4) * clear
          * smoothstep(-0.25, 0.0, to_sun.y);
   // the sun and the moon
   col = mix(col, vec3(1.0, 0.96, 0.85), smoothstep(0.99955, 0.9998, s) * clear * step(-0.1, h));
   float m = dot(r, -to_sun);
   float moon = smoothstep(0.99945, 0.9997, m) * clear * info.y;
   col = mix(col, vec3(0.86, 0.88, 0.95), moon);
   col += vec3(0.5, 0.55, 0.7) * pow(max(m, 0.0), 300.0) * 0.25 * info.y * clear;
   // stars, turning with the sky, fading towards the horizon
   if (info.y > 0.001 && h > -0.05) {
      vec3 axis = normalize(vec3(0.0, 0.35, 1.0));
      float st = stars(rot(r, axis, -clock * 6.2831853));
      col += vec3(0.95, 0.95, 1.0) * st * info.y * smoothstep(-0.02, 0.25, h) * (1.0 - moon);
   }
   // clouds: a layer of noise overhead, drifting with the wind, lit from the sun's side
   if (clouds.x > 0.001 && h > 0.0) {
      vec2 p = (r.xz * (clouds.y / max(h, 0.03)) + cloud_off) * 0.012;
      float n = fbm(p);
      float thr = mix(0.8, 0.25, clouds.x);
      float c = smoothstep(thr, thr + 0.2, n);
      float lit = clamp(0.6 + (n - fbm(p + normalize(to_sun.xz + 1e-4) * 0.3)) * 2.5, 0.0, 1.0);
      vec3 cc = mix(cloud_shade, cloud_lit, lit);
      cc = mix(horizon, cc, smoothstep(0.0, 0.3, h));          // far clouds melt into the horizon
      col = mix(col, cc, c * smoothstep(0.0, 0.12, h) * 0.96);
   }
   col += vec3(0.55, 0.6, 0.78) * clouds.z;                       // lightning
   outcolor = vec4(col, 1.0);
}
"""


class _FixedCamera:
    def __init__(self, view, projection, eye):
        self._v, self._p, self.position = view, projection, eye

    def view_matrix(self):
        return self._v

    def projection_matrix(self, aspect):
        return self._p


# --------------------------------------------------------------------------- voxel models

class VoxelModel:
    """A procibattle model as coloured voxels, vpm to the metre (16: items and mobs), one stb_voxel_render
    mesh per part, so its clips play: model.draw(r, matrix, clip="walk", time=t). Make it while GL runs.

    model: a procibattle Model (procgen.build(...)); image: its atlas (default procgen.atlas_pixels of its
    layout); clips: procgen.clips(model) by default, made on first use. fit: instead of vpm, this many voxels
    across the model's longest side (fit=16 makes an apple and a sword both 16 voxels long); size is that side
    in metres, so scale(k / size) draws it k metres long."""

    def __init__(self, model, vpm=16, image=None, clips=None, fill="thin", fit=None):
        from andopy_gui import procgen
        from andopy_gui.gl import gles as g
        from procibattle import voxel as pv
        lib = _load()
        lo, hi = model.world_mesh().bounds()
        self.bounds = (np.array(lo), np.array(hi))
        self.size = max(1e-3, float(np.max(self.bounds[1] - self.bounds[0])))
        if fit:
            vpm = fit / self.size
        self.model, self.vpm, self._clips = model, vpm, clips
        if image is None:
            image = procgen.atlas_pixels(model.meta.get("atlas", "rts"))
        vox = pv.voxelize(model, image, vpm=vpm, fill=fill, local=True)
        self.palette = vox.palette
        self.parts = {}
        self.count = 0
        m = lib.vxm_new()
        try:
            for name, ijk, idx in vox.objects:
                if not len(ijk):
                    continue
                lo = ijk.min(0)
                span = ijk.max(0) - lo + 3
                if span[0] > 125 or span[2] > 125 or span[1] > 248:
                    continue
                grid = np.zeros((span[0], span[2], span[1], 4), np.uint8)
                q = ijk - lo + 1
                grid[q[:, 0], q[:, 2], q[:, 1]] = vox.palette[idx]
                grid[q[:, 0], q[:, 2], q[:, 1], 3] = 255
                quads = lib.vxm_mesh(m, grid.ctypes.data, int(span[0]), int(span[1]), int(span[2]))
                if quads <= 0:
                    continue
                data = np.ctypeslib.as_array(ctypes.cast(lib.vxm_data(m), ctypes.POINTER(ctypes.c_uint8)),
                                             (quads * 32,)).copy()
                t = (ctypes.c_float * 9)()
                lib.vxm_transform(m, t)
                self.parts[name] = {"data": data, "quads": quads, "transform": np.array(t[:], np.float32),
                                    "offset": lo.astype(np.float32), "vao": None}
                self.count += len(ijk)
        finally:
            lib.vxm_free(m)
        self._g = g

    @property
    def clips(self):
        if self._clips is None:
            from andopy_gui import procgen
            self._clips = procgen.clips(self.model)
        return self._clips

    def matrices(self, pose=None):
        from andopy_gui import procgen
        return procgen.Rig.matrices(self, pose)

    def frame(self, clip, t):
        from andopy_gui import procgen
        return procgen.Rig.frame(self, clip, t)

    def clip_length(self, clip):
        from andopy_gui import procgen
        return procgen.Rig.clip_length(self, clip)

    def draw(self, r, matrix=None, clip=None, time=0.0, pose=None, light=1.0):
        """Draws the model placed by matrix (in a clip at a time, or a pose), dimmed by light 0..1 or lit by
        an (r, g, b) light (World.light_rgb, to take on torch colour and flicker)."""
        g = self._g
        if clip is not None:
            pose = self.frame(clip, time)
        base = np.identity(4, np.float32) if matrix is None else np.asarray(matrix, dtype=np.float32)
        p = r.model
        r._use(p, r.light * np.asarray(light, np.float32), model=True)
        g.glDisable(g.GL_CULL_FACE)
        inv = 1.0 / self.vpm
        mats = self.matrices(pose)
        if r.batched:
            self._draw_batched(r, p, base, mats)
            g.glEnable(g.GL_CULL_FACE)
            return
        for name, part in self.parts.items():
            if name not in mats:
                continue
            if part["vao"] is None:
                r._grow_ebo(part["quads"])
                part["vao"], part["vbo"] = _vao(part["data"], r._ebo)
            o = part["offset"]
            local = np.array([[inv, 0, 0, o[0] * inv], [0, inv, 0, o[1] * inv], [0, 0, inv, o[2] * inv], [0, 0, 0, 1]],
                             np.float32)
            placed = base @ mats[name] @ local @ _SWAP
            r._mv(p, r.pv @ placed)
            r._local(p, placed)
            g.glUniform3fv(p.loc["transform"], 3, part["transform"])
            g.glBindVertexArray(part["vao"])
            g.glDrawElements(g.GL_TRIANGLES, part["quads"] * 6, g.GL_UNSIGNED_INT, 0)
        g.glBindVertexArray(0)
        g.glEnable(g.GL_CULL_FACE)

    def _draw_batched(self, r, p, base, mats):
        """Every part in one native call (andopy_gui.gl.batch.draw_parts): their matrices, camera, sun and fog
        are worked out in C, not in numpy part by part."""
        b = getattr(self, "_batch", None)
        if b is None:  # made once: the parts' vertex arrays, sizes, transforms and voxel-to-metre matrices
            names = list(self.parts)
            inv = 1.0 / self.vpm
            locs, tfs, idx, vaos = [], [], [], []
            for name in names:
                part = self.parts[name]
                if part["vao"] is None:
                    r._grow_ebo(part["quads"])
                    part["vao"], part["vbo"] = _vao(part["data"], r._ebo)
                o = part["offset"]
                local = np.array([[inv, 0, 0, o[0] * inv], [0, inv, 0, o[1] * inv], [0, 0, inv, o[2] * inv],
                                  [0, 0, 0, 1]], np.float32)
                locs.append(local @ _SWAP)
                tfs.append(part["transform"])
                idx.append(part["quads"] * 6)
                vaos.append(part["vao"])
            b = self._batch = {"names": names, "locals": np.array(locs, np.float32),
                               "transforms": np.array(tfs, np.float32), "indices": np.array(idx, np.int32),
                               "vaos": np.array(vaos, np.uint32), "poses": np.zeros((len(names), 4, 4), np.float32)}
        vaos = b["vaos"].copy()
        for k, name in enumerate(b["names"]):
            m = mats.get(name)
            if m is None:
                vaos[k] = 0
            else:
                b["poses"][k] = m
        loc = p.loc
        r._batch.draw_parts(vaos, b["indices"], base, b["poses"], b["locals"], r.pv, r.eye, r._amb, b["transforms"],
                            np.array([loc["model_view"], loc["camera_pos"], loc["ambient"], loc["transform"]],
                                     np.int32))
        self._g.glBindVertexArray(0)
