"""Texture-atlas layouts shared by the mesh and the texture generator.

Every model uses ONE texture: an atlas split into a grid of material tiles.
The mesh generator writes UVs that point into these tiles and the texture
generator paints them, so any atlas of the same layout (any camo scheme, any
team colour, textured or flat) fits any model of that layout. To recolour a
unit for another team, swap the atlas.

There is one layout per theme. "rts" (8x8: camo, team colour, military and
structure materials) is the default; kits add their own, such as "urban"
(8x16: roads, signs, shopfronts, car paints). A model names its layout in
model.meta["atlas"] (missing = "rts"), and every exporter follows it.

UV convention: (0, 0) is the TOP-LEFT of the image (the glTF convention).
The OBJ exporter flips v, because OBJ puts (0, 0) at the bottom-left.

This module only needs the standard library.
"""

GRID = 8  # tiles per row/column (64 slots; unused slots are reserved)

# Order matters: index -> tile position (row-major, row 0 at the top).
SLOTS = [
    "paint",     # main camouflage paint
    "panel",     # plated panels in the secondary colour, with seams and rivets
    "team",      # team colour
    "metal",     # bare, brushed steel
    "gunmetal",  # dark metal: barrels, hubs, engines
    "tread",     # tank-track links
    "rubber",    # tyres, black rubber
    "glass",     # canopies, windows
    "deck",      # wooden deck planks
    "hull_low",  # anti-fouling red under a ship's waterline
    "skin",      # skin
    "cloth",     # uniform fabric
    "leather",   # boots, belts, straps
    "glow",      # lights and engine exhaust (draw unlit if you can)
    "insignia",  # team roundel on the paint colour
    "grille",    # vents and slats
    # --- structures, props and resources
    "concrete",    # cast concrete with formwork lines
    "brick",       # red brick
    "roof_tile",   # clay roof tiles
    "roof_metal",  # corrugated metal sheet
    "plaster",     # rendered/plastered wall
    "stone",       # stone blocks
    "planks",      # wooden wall planks (vertical)
    "window",      # a grid of window panes (some lit)
    "door",        # metal door / hangar door
    "hazard",      # yellow and black warning stripes
    "sandbag",     # stacked sandbags
    "camo_net",    # camouflage netting
    "canvas",      # tent canvas
    "pad",         # asphalt pad with a painted marking
    "bark",        # tree bark
    "leaves",      # broadleaf foliage
    "pine",        # conifer needles
    "palm",        # palm fronds
    "rock",        # natural rock
    "dirt",        # bare earth
    "grass",       # grass (prop bases, turf roofs)
    "char",        # burnt, sooty surface (wrecks, ruins)
    "rubble",      # broken concrete and brick
    "rust",        # rusted metal
    "crate",       # wooden crate with a frame
    "drum",        # oil drum with ribs
    "ore",         # gold ore crystals (resource)
    "crystal",     # blue crystal (resource)
    "oil",         # glossy crude oil
    "solar",       # solar panel cells
]
SLOT_INDEX = {name: i for i, name in enumerate(SLOTS)}

# Fraction of each tile left as a border inside the tile, so texture filtering
# and mipmaps do not bleed the neighbouring tiles in.
PAD = 0.04

SCHEMES = {
    "woodland": {
        "camo": [(78, 86, 54), (104, 96, 62), (52, 50, 36), (30, 32, 26)],
        "panel": (84, 90, 62),
        "cloth": (92, 96, 66),
    },
    "desert": {
        "camo": [(198, 172, 122), (170, 142, 98), (142, 114, 80)],
        "panel": (182, 158, 112),
        "cloth": (190, 170, 126),
    },
    "arctic": {
        "camo": [(228, 232, 234), (184, 190, 194), (122, 128, 132)],
        "panel": (212, 216, 220),
        "cloth": (222, 224, 228),
    },
    "navy": {
        "camo": [(124, 132, 140), (110, 118, 126)],
        "panel": (102, 110, 118),
        "cloth": (54, 64, 90),
    },
    "urban": {
        "camo": [(132, 134, 138), (98, 100, 104), (162, 164, 168), (62, 64, 68)],
        "panel": (112, 114, 118),
        "cloth": (92, 94, 100),
    },
}

TEAMS = {
    "red": (204, 42, 36),
    "blue": (40, 92, 214),
    "green": (52, 172, 62),
    "yellow": (232, 192, 40),
    "purple": (142, 62, 192),
    "orange": (236, 122, 30),
    "cyan": (40, 192, 202),
    "white": (232, 232, 232),
    "black": (40, 40, 44),
}

# Plain colours for the materials that do not depend on the scheme or team.
FIXED_COLOURS = {
    "metal": (150, 154, 158),
    "gunmetal": (58, 60, 64),
    "tread": (60, 58, 54),
    "rubber": (34, 34, 36),
    "glass": (90, 140, 180),
    "deck": (150, 116, 76),
    "hull_low": (140, 46, 40),
    "skin": (214, 164, 128),
    "leather": (70, 50, 34),
    "glow": (255, 200, 90),
    "grille": (44, 46, 48),
    "concrete": (150, 148, 142),
    "brick": (150, 70, 52),
    "roof_tile": (160, 80, 56),
    "roof_metal": (120, 126, 130),
    "plaster": (206, 196, 176),
    "stone": (140, 134, 124),
    "planks": (128, 92, 58),
    "window": (60, 90, 120),
    "door": (88, 92, 96),
    "hazard": (230, 190, 30),
    "sandbag": (170, 150, 108),
    "camo_net": (80, 92, 56),
    "canvas": (150, 142, 108),
    "pad": (62, 62, 64),
    "bark": (90, 66, 44),
    "leaves": (66, 112, 44),
    "pine": (40, 78, 46),
    "palm": (92, 136, 52),
    "rock": (120, 116, 110),
    "dirt": (112, 84, 56),
    "grass": (82, 124, 46),
    "char": (36, 32, 30),
    "rubble": (128, 122, 114),
    "rust": (130, 70, 36),
    "crate": (150, 112, 66),
    "drum": (60, 90, 60),
    "ore": (220, 176, 50),
    "crystal": (70, 170, 230),
    "oil": (20, 20, 24),
    "solar": (30, 50, 90),
}


def parse_colour(value):
    """Accept a team name, '#rrggbb', 'rrggbb' or an (r, g, b) tuple."""
    if isinstance(value, (tuple, list)):
        return tuple(int(c) for c in value[:3])
    text = str(value).strip().lower()
    if text in TEAMS:
        return TEAMS[text]
    text = text.lstrip("#")
    if len(text) == 6:
        try:
            return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            pass
    raise ValueError(f"unknown colour {value!r}: use one of {sorted(TEAMS)} or #rrggbb")


def scheme(name):
    try:
        return SCHEMES[name]
    except KeyError:
        raise ValueError(f"unknown scheme {name!r}: use one of {sorted(SCHEMES)}") from None


def slot_colours(scheme_name="woodland", team="blue", layout_="rts"):
    """Average colour of every slot: used for vertex colours and fallbacks."""
    lay = layout(layout_)
    if lay.name != "rts":
        return dict(lay.colours)
    s = scheme(scheme_name)
    team_rgb = parse_colour(team)
    camo = s["camo"]
    avg = tuple(sum(c[i] for c in camo) // len(camo) for i in range(3))
    colours = dict(FIXED_COLOURS)
    colours.update(paint=avg, panel=s["panel"], team=team_rgb, cloth=s["cloth"], insignia=team_rgb)
    return colours


# --------------------------------------------------------------------------- layouts

class Layout:
    """A grid of named material tiles: `cols` x `rows` tiles, row-major from the top-left.

    colours: average colour of each material (vertex colours, flat style, fallbacks)
    unlit:   materials that emit light (draw them unlit if you can)
    graphic: materials whose tile is a design (signs, windows, stripes) that the
             flat style keeps, posterized, instead of filling with one colour
    cutout:  materials with see-through holes (chain-link, netting): the atlas
             gets an alpha channel, and exporters give them an alpha-masked material
    """

    def __init__(self, name, slots, cols=8, rows=8, colours=None, unlit=(), graphic=(), cutout=()):
        if len(slots) > cols * rows:
            raise ValueError(f"layout {name!r}: {len(slots)} slots do not fit {cols}x{rows}")
        if len(set(slots)) != len(slots):
            raise ValueError(f"layout {name!r} repeats a slot")
        self.name, self.slots, self.cols, self.rows = name, list(slots), cols, rows
        self.index = {n: i for i, n in enumerate(self.slots)}
        self.colours = dict(colours or {})
        self.unlit = set(unlit)
        self.graphic = set(graphic)
        self.cutout = set(cutout)
        if self.cutout & self.unlit:
            raise ValueError(f"layout {name!r}: a material cannot be both unlit and cutout")

    def __contains__(self, material):
        return material in self.index

    def cell(self, material):
        try:
            i = self.index[material]
        except KeyError:
            raise KeyError(f"material {material!r} is not in the {self.name!r} atlas layout") from None
        return i % self.cols, i // self.cols

    def tile_rect(self, material):
        """(u0, v0, u1, v1) of a material's tile, padding included."""
        col, row = self.cell(material)
        return col / self.cols, row / self.rows, (col + 1) / self.cols, (row + 1) / self.rows

    def to_atlas(self, material, u, v):
        """Map a tile-local (u, v) in [0, 1] to atlas UVs, inside the padding."""
        col, row = self.cell(material)
        u = min(max(u, 0.0), 1.0)
        v = min(max(v, 0.0), 1.0)
        span = 1.0 - 2.0 * PAD
        return (col + PAD + u * span) / self.cols, (row + PAD + v * span) / self.rows

    def image_size(self, tile):
        """(width, height) in pixels of an atlas with `tile`-pixel tiles."""
        return self.cols * tile, self.rows * tile


LAYOUTS = {}


def register_layout(layout):
    LAYOUTS[layout.name] = layout
    return layout


def layout(which="rts"):
    """A Layout from a Layout, a layout name, or a model (its meta["atlas"])."""
    if isinstance(which, Layout):
        return which
    if which is None:
        which = "rts"
    if not isinstance(which, str):
        which = getattr(which, "meta", {}).get("atlas", "rts")
    try:
        return LAYOUTS[which]
    except KeyError:
        raise ValueError(f"unknown atlas layout {which!r}: use one of {sorted(LAYOUTS)}") from None


def tile_rect(material, layout_="rts"):
    """(u0, v0, u1, v1) of a material's tile, padding included."""
    return layout(layout_).tile_rect(material)


def to_atlas(material, u, v, layout_="rts"):
    """Map a tile-local (u, v) in [0, 1] to atlas UVs, inside the padding."""
    return layout(layout_).to_atlas(material, u, v)


RTS = register_layout(Layout(
    "rts", SLOTS, 8, 8, FIXED_COLOURS, unlit={"glow"},
    graphic={"insignia", "grille", "window", "door", "hazard", "crate", "solar", "pad", "tread", "drum"}))

# --------------------------------------------------------------------------- urban layout

URBAN_SLOTS = [
    # shared with the rts atlas (painted the same way)
    "metal", "gunmetal", "rubber", "glass", "glow", "grille", "concrete", "brick",
    "roof_tile", "roof_metal", "plaster", "stone", "planks", "window", "door", "hazard",
    "canvas", "bark", "leaves", "pine", "grass", "dirt", "rust", "crate",
    "drum", "rubble", "char", "sandbag", "rock",
    # roads
    "asphalt", "paving", "kerb", "road_white", "road_yellow", "cobble", "manhole", "gravel",
    # sign faces (each tile is the whole sign) and their backs
    "sign_stop", "sign_yield", "sign_speed", "sign_noentry", "sign_warning", "sign_info",
    "sign_parking", "sign_street", "sign_crossing", "sign_noparking", "sign_direction", "sign_back",
    # lights (unlit)
    "lamp_red", "lamp_amber", "lamp_green", "lamp_white",
    # city
    "shopfront", "awning_red", "awning_green", "awning_blue", "billboard", "neon_pink", "neon_cyan",
    "roof_tar", "siding", "shingle", "office_glass", "office_band", "shop_sign",
    # vehicles
    "car_red", "car_blue", "car_white", "car_black", "car_yellow", "car_silver", "car_green",
    # odds and ends
    "plastic_green", "plastic_grey", "plastic_blue", "orange", "water", "poster", "white_paint",
    # building sites (sitetex.py)
    "machine_yellow", "primer", "galvanised", "rebar", "track", "tyre", "plywood", "osb",
    "chainlink", "weld_mesh", "netting", "tarp_blue", "sand", "mud", "container_red", "container_blue",
    "container_green", "cabin", "cast_concrete", "blocks", "bags", "lumber", "stripe_red", "hoarding",
    "site_sign",
    # suburbs and small towns (towntex.py)
    "siding_blue", "siding_cream", "siding_sage", "barn_red", "shingle_dark", "brick_buff", "garage_door",
    "house_window", "shutter", "front_door", "lawn", "mulch", "flowers", "hedge", "pool_tile", "hay",
    "town_sign", "clock", "church_window", "fuel_pump", "town_sign_2",
    # emergency vehicles (emergencytex.py)
    "lamp_blue", "livery",
]

URBAN_COLOURS = {k: FIXED_COLOURS[k] for k in URBAN_SLOTS if k in FIXED_COLOURS}
URBAN_COLOURS.update({
    "asphalt": (58, 60, 62), "paving": (168, 164, 156), "kerb": (186, 182, 174), "road_white": (232, 232, 226),
    "road_yellow": (232, 186, 40), "cobble": (122, 116, 108), "manhole": (70, 70, 72), "gravel": (136, 130, 120),
    "sign_stop": (196, 30, 36), "sign_yield": (222, 210, 200), "sign_speed": (226, 222, 216),
    "sign_noentry": (196, 34, 36), "sign_warning": (228, 196, 60), "sign_info": (34, 82, 170),
    "sign_parking": (34, 82, 170), "sign_street": (32, 110, 60), "sign_crossing": (40, 100, 190),
    "sign_noparking": (40, 80, 170), "sign_direction": (30, 104, 64), "sign_back": (150, 152, 154),
    "lamp_red": (250, 40, 30), "lamp_amber": (255, 170, 20), "lamp_green": (40, 240, 110),
    "lamp_white": (255, 244, 214),
    "shopfront": (70, 96, 116), "awning_red": (176, 40, 40), "awning_green": (40, 120, 70),
    "awning_blue": (40, 76, 150), "billboard": (200, 180, 120), "neon_pink": (255, 70, 190),
    "neon_cyan": (60, 240, 255), "roof_tar": (56, 56, 58), "siding": (196, 202, 196), "shingle": (84, 74, 70),
    "office_glass": (80, 120, 150), "office_band": (150, 154, 158), "shop_sign": (220, 210, 180),
    "car_red": (176, 28, 30), "car_blue": (30, 70, 160), "car_white": (230, 230, 228), "car_black": (30, 30, 34),
    "car_yellow": (236, 186, 20), "car_silver": (170, 174, 178), "car_green": (40, 100, 60),
    "plastic_green": (40, 110, 60), "plastic_grey": (96, 100, 104), "plastic_blue": (40, 90, 170),
    "orange": (240, 110, 20), "water": (50, 110, 150), "poster": (200, 170, 120), "white_paint": (236, 236, 230),
    "machine_yellow": (228, 170, 24), "primer": (140, 58, 40), "galvanised": (168, 172, 172), "rebar": (120, 68, 40),
    "track": (66, 64, 62), "tyre": (40, 40, 42), "plywood": (208, 174, 122), "osb": (196, 160, 104),
    "chainlink": (150, 156, 158), "weld_mesh": (160, 164, 164), "netting": (40, 112, 60), "tarp_blue": (40, 96, 180),
    "sand": (204, 176, 128), "mud": (98, 76, 54), "container_red": (150, 46, 34), "container_blue": (36, 76, 130),
    "container_green": (48, 100, 62), "cabin": (222, 222, 214), "cast_concrete": (170, 168, 160),
    "blocks": (176, 174, 166), "bags": (196, 184, 156), "lumber": (204, 166, 112), "stripe_red": (218, 134, 130),
    "hoarding": (60, 90, 80), "site_sign": (210, 214, 220),
    "siding_blue": (132, 158, 182), "siding_cream": (224, 212, 180), "siding_sage": (150, 168, 140),
    "barn_red": (138, 40, 32), "shingle_dark": (60, 60, 64), "brick_buff": (196, 164, 120),
    "garage_door": (226, 224, 218), "house_window": (120, 150, 170), "shutter": (44, 70, 60),
    "front_door": (120, 34, 36), "lawn": (88, 140, 60), "mulch": (96, 62, 40), "flowers": (120, 110, 70),
    "hedge": (52, 96, 46), "pool_tile": (90, 170, 200), "hay": (206, 176, 96), "town_sign": (200, 190, 160), "town_sign_2": (200, 190, 160),
    "clock": (220, 216, 204), "church_window": (120, 90, 120), "fuel_pump": (200, 70, 60),
    "lamp_blue": (40, 110, 255), "livery": (240, 240, 240),
})

URBAN = register_layout(Layout(
    "urban", URBAN_SLOTS, 8, 16, URBAN_COLOURS,
    unlit={"glow", "lamp_red", "lamp_amber", "lamp_green", "lamp_white", "neon_pink", "neon_cyan", "lamp_blue"},
    graphic={"grille", "window", "door", "hazard", "crate", "drum", "manhole", "shopfront", "billboard", "livery",
             "awning_red", "awning_green", "awning_blue", "office_glass", "shop_sign", "poster", "siding",
             "brick", "track", "tyre", "blocks", "bags", "lumber", "stripe_red", "hoarding", "site_sign", "cabin",
             "container_red", "container_blue", "container_green", "cast_concrete", "chainlink", "weld_mesh",
             "siding_blue", "siding_cream", "siding_sage", "barn_red", "shingle_dark", "brick_buff", "garage_door",
             "house_window", "shutter", "front_door", "lawn", "flowers", "pool_tile", "town_sign", "clock",
             "church_window", "fuel_pump", "town_sign_2"}
    | {s for s in URBAN_SLOTS if s.startswith("sign_")},
    cutout={"chainlink", "weld_mesh", "netting"}))


KITBASH_SLOTS = [
    # shared with the rts and urban atlases
    "metal", "gunmetal", "rubber", "glass", "glow", "grille", "concrete", "brick",
    "plaster", "stone", "planks", "window", "door", "hazard", "canvas", "rust",
    "crate", "drum", "rock", "bark", "leaves", "cobble", "water", "orange",
    "lamp_red", "lamp_amber", "lamp_green", "lamp_white", "neon_pink", "neon_cyan", "white_paint", "roof_tile",
    # hard surface
    "panel_light", "panel_dark", "panel_lines", "plate_bolted", "tread_plate", "vent", "louvre", "hex_mesh",
    "carbon", "chrome", "brass", "copper", "gold", "bronze", "iron", "heat",
    "paint_red", "paint_yellow", "paint_blue", "paint_white", "paint_green", "paint_orange", "paint_black",
    "decal_marks", "screen", "light_strip", "hose", "cable",
    # stone and wood
    "marble", "sandstone", "ashlar", "carved", "slate", "moss_stone", "terracotta", "dark_wood", "oak",
    # fantasy
    "rune_glow", "crystal", "fire", "stained_glass", "leather", "cloth_red", "cloth_blue", "cloth_purple",
    "bone", "obsidian",
]


def _kitbash_colours():
    from_urban = {k: URBAN_COLOURS[k] for k in KITBASH_SLOTS if k in URBAN_COLOURS}
    from_fixed = {k: FIXED_COLOURS[k] for k in KITBASH_SLOTS if k in FIXED_COLOURS}
    out = dict(from_fixed)
    out.update(from_urban)
    out.update(KITBASH_COLOURS)
    return out


KITBASH_COLOURS = {
    "panel_light": (178, 182, 184), "panel_dark": (72, 76, 82), "panel_lines": (148, 152, 156),
    "plate_bolted": (120, 124, 128), "tread_plate": (140, 142, 144), "vent": (64, 66, 70),
    "louvre": (110, 114, 118), "hex_mesh": (60, 62, 66), "carbon": (40, 42, 46), "chrome": (196, 200, 206),
    "brass": (196, 160, 82), "copper": (184, 104, 64), "gold": (230, 184, 60), "bronze": (150, 104, 56),
    "iron": (58, 58, 60), "heat": (150, 120, 120), "paint_red": (170, 40, 34), "paint_yellow": (226, 178, 30),
    "paint_blue": (40, 76, 150), "paint_white": (222, 222, 216), "paint_green": (58, 100, 62),
    "paint_orange": (226, 110, 30), "paint_black": (34, 34, 38), "decal_marks": (150, 154, 158),
    "screen": (40, 200, 190), "light_strip": (140, 230, 255), "hose": (40, 40, 42), "cable": (30, 30, 32),
    "marble": (226, 224, 218), "sandstone": (204, 170, 120), "ashlar": (156, 150, 140), "carved": (150, 144, 134),
    "slate": (70, 74, 82), "moss_stone": (110, 118, 92), "terracotta": (180, 96, 64), "dark_wood": (70, 46, 30),
    "oak": (150, 110, 66), "rune_glow": (70, 210, 255), "crystal": (150, 110, 240), "fire": (255, 150, 40),
    "stained_glass": (120, 60, 140), "leather": (104, 70, 44), "cloth_red": (150, 30, 36),
    "cloth_blue": (36, 60, 130), "cloth_purple": (90, 40, 110), "bone": (222, 210, 182), "obsidian": (24, 20, 30),
}

KITBASH = register_layout(Layout(
    "kitbash", KITBASH_SLOTS, 8, 16, _kitbash_colours(),
    unlit={"glow", "lamp_red", "lamp_amber", "lamp_green", "lamp_white", "neon_pink", "neon_cyan", "screen",
           "light_strip", "rune_glow", "fire", "crystal", "stained_glass"},
    graphic={"grille", "window", "door", "hazard", "crate", "drum", "brick", "panel_light", "panel_dark",
             "panel_lines", "plate_bolted", "tread_plate", "vent", "louvre", "hex_mesh", "carbon", "decal_marks",
             "screen", "light_strip", "ashlar", "carved", "slate", "rune_glow", "stained_glass", "moss_stone"}))


# --------------------------------------------------------------------------- rustic layout

RUSTIC_SLOTS = [
    # shared with the other atlases (painted the same way)
    "metal", "gunmetal", "glass", "glow", "brick", "plaster", "stone", "planks",
    "canvas", "bark", "leaves", "pine", "grass", "dirt", "rust", "crate",
    "rock", "cobble", "gravel", "water", "white_paint", "lamp_amber", "roof_metal", "roof_tile",
    "fire", "iron", "brass", "gold", "slate", "ashlar", "moss_stone", "terracotta",
    "dark_wood", "oak", "leather", "cloth_red", "cloth_blue", "stained_glass", "sand", "mud",
    "hay", "flowers", "hedge",
    # timber, earth and stone (towntex.py)
    "weathered", "boards_red", "boards_white", "boards_blue", "boards_green", "adobe", "daub", "thatch",
    "wood_shingle", "fieldstone", "logs", "log_end",
    # fittings
    "window_old", "window_leaded", "door_plank", "barrel", "sacks", "rope",
    # signs and cloth
    "sign_western", "sign_medieval", "wanted", "stripes_red", "stripes_blue", "cloth_green", "sign_western_2",
    # house interiors (walkable kit; colours copied from the dungeon layout below)
    "wood_light", "marble", "carved", "steel", "silver", "blade", "bone", "char",
    "book_red", "book_blue", "book_brown", "pages", "candle_wax", "tapestry", "potion_red", "potion_green",
    "crystal", "lava",
    # castles: their walls, dungeons and fittings (colours from the dungeon layout below)
    "dungeon_wall", "dungeon_wall_mossy", "dungeon_wall_cracked", "dungeon_brick", "flagstone", "flagstone_dark",
    "floor_cracked", "grate_floor", "iron_bars", "portcullis", "door_iron", "door_dungeon", "trapdoor", "cobweb",
    "bones_decal", "blood_decal", "coin", "gold_pile", "gem_red", "gem_blue", "gem_green", "rug", "bronze",
    "rubble", "ash",
]

RUSTIC_COLOURS = {
    "weathered": (140, 128, 112), "boards_red": (150, 60, 46), "boards_white": (214, 208, 192),
    "boards_blue": (90, 112, 136), "boards_green": (96, 120, 90), "adobe": (196, 152, 110), "daub": (222, 208, 176),
    "thatch": (172, 140, 84), "wood_shingle": (120, 92, 64), "fieldstone": (140, 134, 122), "logs": (128, 92, 60),
    "log_end": (178, 140, 96), "window_old": (90, 110, 120), "window_leaded": (100, 110, 110),
    "door_plank": (110, 76, 48), "barrel": (120, 82, 50), "sacks": (180, 156, 112), "rope": (176, 150, 104),
    "sign_western": (90, 70, 50), "sign_western_2": (90, 70, 50), "sign_medieval": (110, 80, 50), "wanted": (214, 196, 150),
    "stripes_red": (200, 120, 110), "stripes_blue": (120, 140, 190), "cloth_green": (50, 100, 56),
}


def _rustic_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS):
        out.update({k: v for k, v in src.items() if k in RUSTIC_SLOTS})
    return out


RUSTIC = register_layout(Layout(
    "rustic", RUSTIC_SLOTS, 8, 16, _rustic_colours(),
    unlit={"glow", "lamp_amber", "fire", "lava"},
    graphic={"brick", "crate", "ashlar", "slate", "moss_stone", "stained_glass", "flowers", "weathered",
             "boards_red", "boards_white", "boards_blue", "boards_green", "thatch", "wood_shingle", "fieldstone",
             "logs", "log_end", "window_old", "window_leaded", "door_plank", "barrel", "rope", "sign_western",
             "sign_western_2", "sign_medieval", "wanted", "stripes_red", "stripes_blue", "roof_tile", "roof_metal",
             "carved", "blade", "pages", "book_red", "book_blue", "book_brown", "tapestry",
             "dungeon_wall", "dungeon_wall_mossy", "dungeon_wall_cracked", "dungeon_brick", "flagstone",
             "flagstone_dark", "floor_cracked", "grate_floor", "door_iron", "door_dungeon", "trapdoor", "coin",
             "gold_pile", "rug"},
    cutout={"iron_bars", "cobweb", "portcullis", "bones_decal", "blood_decal"}))


# --------------------------------------------------------------------------- wilds layout

WILDS_SLOTS = [
    # shared with the other atlases (painted the same way)
    "metal", "iron", "rust", "glow", "fire", "planks", "dark_wood", "oak",
    "logs", "log_end", "weathered", "canvas", "rope", "leather", "cloth_red", "cloth_blue",
    "stripes_red", "stripes_blue", "crate", "barrel", "sacks", "thatch", "hay", "flowers",
    "stone", "ashlar", "carved", "sandstone", "moss_stone", "terracotta", "adobe", "bone",
    "gold", "crystal", "obsidian", "char", "bark", "leaves", "pine", "palm",
    "rock", "dirt", "grass", "sand", "mud", "water", "gravel",
    # forest (naturetex.py)
    "bark_birch", "bark_dark", "bark_red", "leaves_dark", "leaves_light", "leaves_autumn", "leaves_gold", "blossom",
    "willow", "pine_dark", "snow", "ice", "moss", "fern", "forest_floor", "needles",
    "mushroom_red", "mushroom_brown", "fungus", "lichen", "reeds", "lily_pad", "berries", "trail",
    "ash",
    # desert (naturetex.py)
    "cactus", "agave", "sage", "dry_grass", "twigs", "palm_trunk", "dune", "cracked_earth",
    "red_rock", "red_sand", "salt", "bloom", "rug",
    # other worlds (spacetex.py: the space atlas's biome tiles)
    "lava", "basalt", "crater_dust", "rust_dust", "toxic_land", "toxic_sea",
]

WILDS_COLOURS = {
    "bark_birch": (214, 210, 200), "bark_dark": (62, 50, 40), "bark_red": (128, 70, 48),
    "leaves_dark": (40, 84, 40), "leaves_light": (110, 160, 60), "leaves_autumn": (196, 92, 38),
    "leaves_gold": (214, 168, 50), "blossom": (236, 170, 190), "willow": (120, 150, 70), "pine_dark": (34, 64, 44),
    "snow": (236, 240, 246), "ice": (180, 214, 236), "moss": (86, 118, 50), "fern": (70, 130, 56),
    "forest_floor": (96, 74, 50), "needles": (130, 94, 60), "mushroom_red": (190, 40, 36),
    "mushroom_brown": (140, 100, 64), "fungus": (226, 214, 186), "lichen": (128, 132, 112), "reeds": (150, 150, 80),
    "lily_pad": (60, 120, 60), "berries": (60, 90, 50), "trail": (150, 120, 86), "ash": (96, 94, 92),
    "cactus": (80, 128, 72), "agave": (100, 140, 130), "sage": (140, 150, 120), "dry_grass": (196, 170, 110),
    "twigs": (150, 120, 84), "palm_trunk": (130, 100, 70), "dune": (222, 190, 136), "cracked_earth": (190, 150, 110),
    "red_rock": (176, 96, 62), "red_sand": (200, 120, 78), "salt": (236, 232, 222), "bloom": (230, 80, 120),
    "rug": (150, 50, 40), "lava": (255, 120, 30), "basalt": (44, 40, 40), "crater_dust": (140, 138, 134),
    "rust_dust": (176, 92, 56), "toxic_land": (180, 170, 80), "toxic_sea": (120, 150, 30),
}


def _wilds_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS):
        out.update({k: v for k, v in src.items() if k in WILDS_SLOTS})
    return out


WILDS = register_layout(Layout(
    "wilds", WILDS_SLOTS, 8, 16, _wilds_colours(),
    unlit={"glow", "fire", "lava"},
    graphic={"crate", "barrel", "flowers", "thatch", "logs", "log_end", "weathered", "stripes_red", "stripes_blue",
             "ashlar", "carved", "moss_stone", "bark_birch", "blossom", "mushroom_red", "lily_pad", "berries",
             "cactus", "palm_trunk", "cracked_earth", "red_rock", "bloom", "rug"}))


# --------------------------------------------------------------------------- neon (cyber city kit)

NEON_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "gunmetal", "rubber", "glass", "glow", "grille", "concrete", "brick",
    "plaster", "window", "door", "hazard", "rust", "crate", "drum", "water",
    "asphalt", "paving", "kerb", "road_white", "road_yellow", "manhole", "gravel", "roof_tar",
    "lamp_red", "lamp_amber", "lamp_green", "lamp_white", "neon_pink", "neon_cyan", "light_strip", "screen",
    "billboard", "poster", "shopfront", "office_glass", "office_band", "garage_door", "chainlink", "galvanised",
    "panel_light", "panel_dark", "panel_lines", "plate_bolted", "tread_plate", "vent", "louvre", "hex_mesh",
    "carbon", "chrome", "cable", "hose", "decal_marks", "tyre", "plastic_grey", "white_paint",
    "paint_red", "paint_yellow", "paint_blue", "paint_white", "paint_black", "paint_orange", "leaves", "bark",
    "car_red", "car_blue", "car_white", "car_black", "car_silver", "car_yellow",
    # neon and signs (lit)
    "neon_green", "neon_yellow", "neon_purple", "neon_orange", "glyph_sign", "glyph_bar", "arrow_sign",
    "cross_sign", "holo", "holo_ad", "led_ad", "ad_screen", "data_wall", "lane_glow", "thruster", "vending",
    # facades
    "night_windows", "tower_glass", "mirror_glass", "megablock", "panel_cyber", "streaked_concrete", "wall_tile",
    "roll_shutter", "capsule", "graffiti", "menu_board", "cable_bundle",
    # ground and vehicles
    "wet_asphalt", "wet_paving", "grate", "drone_pad", "taxi",
]

NEON_COLOURS = {
    "neon_green": (80, 255, 140), "neon_yellow": (255, 230, 70), "neon_purple": (170, 90, 255),
    "neon_orange": (255, 140, 40), "glyph_sign": (60, 30, 60), "glyph_bar": (40, 30, 70), "arrow_sign": (40, 40, 50),
    "cross_sign": (40, 200, 120), "holo": (90, 200, 255), "holo_ad": (120, 160, 255), "led_ad": (180, 60, 160),
    "ad_screen": (200, 80, 140), "data_wall": (20, 120, 60), "lane_glow": (80, 230, 255), "thruster": (120, 200, 255),
    "vending": (200, 210, 230), "night_windows": (70, 70, 80), "tower_glass": (40, 56, 80),
    "mirror_glass": (34, 40, 52), "megablock": (120, 118, 112), "panel_cyber": (44, 48, 58),
    "streaked_concrete": (110, 108, 104), "wall_tile": (190, 190, 180), "roll_shutter": (130, 134, 138),
    "capsule": (200, 200, 196), "graffiti": (120, 110, 120), "menu_board": (60, 40, 30), "cable_bundle": (50, 50, 56),
    "wet_asphalt": (40, 42, 48), "wet_paving": (84, 84, 90), "grate": (70, 72, 76), "drone_pad": (60, 62, 66),
    "taxi": (236, 190, 40),
}


def _neon_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS):
        out.update({k: v for k, v in src.items() if k in NEON_SLOTS})
    return out


NEON = register_layout(Layout(
    "neon", NEON_SLOTS, 8, 16, _neon_colours(),
    unlit={"glow", "lamp_red", "lamp_amber", "lamp_green", "lamp_white", "neon_pink", "neon_cyan", "light_strip",
           "screen", "neon_green", "neon_yellow", "neon_purple", "neon_orange", "glyph_sign", "glyph_bar",
           "arrow_sign", "cross_sign", "holo", "holo_ad", "led_ad", "ad_screen", "data_wall", "lane_glow", "thruster",
           "vending"},
    graphic={"window", "door", "hazard", "crate", "drum", "manhole", "billboard", "poster", "shopfront",
             "office_glass", "office_band", "garage_door", "screen", "decal_marks", "vent", "louvre", "hex_mesh",
             "tread_plate", "glyph_sign", "glyph_bar", "arrow_sign", "cross_sign", "holo_ad", "led_ad", "ad_screen",
             "data_wall", "vending", "night_windows", "tower_glass", "megablock", "panel_cyber", "wall_tile",
             "roll_shutter", "capsule", "graffiti", "menu_board", "cable_bundle", "grate", "drone_pad", "taxi"},
    cutout={"chainlink"}))


# --------------------------------------------------------------------------- characters and items ("folk")

FOLK_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "gunmetal", "rubber", "glass", "glow", "canvas", "leather", "bone",
    "brass", "bronze", "chrome", "copper", "crystal", "dark_wood", "oak", "fire",
    "gold", "iron", "rope", "sacks", "hay", "cloth_red", "cloth_blue", "cloth_green",
    "cloth_purple", "rune_glow", "neon_cyan", "neon_pink", "light_strip", "screen", "carbon", "panel_dark",
    "plastic_grey", "rust", "paint_black", "paint_white", "paint_red", "paint_yellow",
    # skin, faces (see-through decals over the skin) and hair
    "skin_pale", "skin_light", "skin_tan", "skin_olive", "skin_brown", "skin_deep", "skin_green", "skin_grey",
    "face_real", "face_real_stern", "face_stylized", "face_stylized_smile", "face_chibi", "face_chibi_happy",
    "hair_black", "hair_brown", "hair_auburn", "hair_blonde", "hair_red", "hair_grey", "hair_white", "hair_blue",
    "hair_pink",
    # cloth and leather
    "cloth_white", "cloth_black", "cloth_grey", "cloth_brown", "cloth_tan", "cloth_yellow", "cloth_orange",
    "cloth_teal", "cloth_navy", "cloth_maroon", "cloth_olive", "denim", "plaid", "pinstripe", "camo_cloth", "knit",
    "linen", "hi_vis", "tech_suit", "trim_gold", "trim_silver", "leather_dark", "leather_red", "fur", "suede",
    # armour, metal and wood
    "chainmail", "plate", "plate_dark", "plate_gold", "steel", "silver", "blade", "blade_glow", "wood_light",
    # gems, magic and potions
    "gem_red", "gem_blue", "gem_green", "gem_purple", "gem_yellow", "magic_blue", "magic_purple", "magic_green",
    "potion_red", "potion_blue", "potion_green", "potion_purple",
    # paper, food, coins and insignia
    "parchment", "pages", "book_red", "book_blue", "book_brown", "bread", "cheese", "apple", "meat", "coin",
    "crest_red", "crest_blue", "badge", "star_badge", "medic_cross", "visor", "polymer",
    # work (procibattle.work): fuel, soil, crops, fleece and clay
    "coal", "leaves", "dirt", "wheat", "wool", "clay",
]

# creatures (beasttex.py), in the folk layout so they share it with characters and items
BEAST_SLOTS = [
    "fur_grey", "fur_black", "fur_white", "fur_tawny", "fur_dark", "hide", "hide_grey", "skin_pink",
    "scales_green", "scales_red", "scales_black", "scales_gold", "chitin_black", "chitin_brown", "chitin_red",
    "slime_green", "slime_blue", "slime_purple", "membrane", "horn", "claw", "maw", "eye_red", "eye_yellow",
    "eye_glow", "ecto", "feathers",
    "rock", "moss", "ice",  # shared: golems
]
FOLK_SLOTS += BEAST_SLOTS

# people of every age, their everyday clothes and hero suits (peopletex.py)
AGE_FACES = ["face_child", "face_child_smile", "face_child_stylized", "face_child_stylized_smile",
             "face_elder", "face_elder_smile", "face_elder_stylized", "face_elder_stylized_smile",
             "face_elder_chibi", "face_elder_chibi_happy"]
EMBLEMS = ["emblem_wave", "emblem_sunrise", "emblem_comet", "emblem_leaf", "emblem_peak", "emblem_hive",
           "emblem_orbit", "emblem_flame"]
PRINTS = ["print_rocket", "print_flower", "print_dino", "print_rainbow"]
PEOPLE_SLOTS = AGE_FACES + EMBLEMS + PRINTS + [
    "cloth_pink", "cloth_lilac", "cloth_mint", "jersey_navy", "jersey_red", "polka", "floral", "cloth_check",
    "denim_light", "denim_black", "puffer", "oilskin", "fleece", "sequins", "leather_tan",
    "hero_red", "hero_blue", "hero_green", "hero_gold", "hero_purple", "hero_black", "hero_white", "hero_orange",
    "hero_teal", "hero_silver", "hero_scale",
]
FOLK_SLOTS += PEOPLE_SLOTS
PEOPLE_COLOURS = {
    "emblem_wave": (90, 200, 230), "emblem_sunrise": (250, 190, 60), "emblem_comet": (240, 240, 250),
    "emblem_leaf": (120, 210, 90), "emblem_peak": (230, 230, 236), "emblem_hive": (240, 180, 40),
    "emblem_orbit": (230, 150, 240), "emblem_flame": (250, 120, 40),
    "print_rocket": (220, 70, 60), "print_flower": (250, 200, 70), "print_dino": (80, 170, 90),
    "print_rainbow": (230, 110, 90),
    "cloth_pink": (226, 140, 164), "cloth_lilac": (172, 150, 206), "cloth_mint": (150, 208, 180),
    "jersey_navy": (140, 146, 166), "jersey_red": (206, 140, 134), "polka": (70, 90, 150),
    "floral": (232, 214, 200), "cloth_check": (150, 180, 210), "denim_light": (120, 152, 192),
    "denim_black": (46, 48, 56), "puffer": (190, 70, 50), "oilskin": (240, 196, 40), "fleece": (120, 142, 150),
    "sequins": (170, 60, 110), "leather_tan": (166, 112, 66),
    "hero_red": (190, 34, 44), "hero_blue": (36, 74, 176), "hero_green": (30, 130, 80), "hero_gold": (226, 172, 44),
    "hero_purple": (100, 50, 150), "hero_black": (34, 36, 44), "hero_white": (226, 228, 234),
    "hero_orange": (224, 104, 34), "hero_teal": (24, 140, 150), "hero_silver": (160, 168, 180),
    "hero_scale": (60, 70, 96),
}
BEAST_COLOURS = {
    "fur_grey": (128, 124, 118), "fur_black": (40, 36, 34), "fur_white": (226, 222, 212),
    "fur_tawny": (180, 132, 76), "fur_dark": (82, 60, 44), "hide": (120, 96, 80), "hide_grey": (110, 112, 108),
    "skin_pink": (214, 150, 146), "scales_green": (70, 120, 60), "scales_red": (150, 46, 36),
    "scales_black": (44, 46, 52), "scales_gold": (200, 160, 70), "chitin_black": (36, 34, 40),
    "chitin_brown": (96, 64, 40), "chitin_red": (180, 30, 30), "slime_green": (110, 190, 60),
    "slime_blue": (70, 140, 220), "slime_purple": (150, 80, 200), "membrane": (96, 72, 68), "horn": (170, 150, 120),
    "claw": (226, 216, 190), "maw": (150, 50, 56), "eye_red": (210, 40, 30), "eye_yellow": (230, 190, 40),
    "eye_glow": (120, 240, 255), "ecto": (150, 230, 220), "feathers": (50, 50, 60),
}

SKINS = ["skin_pale", "skin_light", "skin_tan", "skin_olive", "skin_brown", "skin_deep"]
HAIRS = ["hair_black", "hair_brown", "hair_auburn", "hair_blonde", "hair_red", "hair_grey", "hair_white",
         "hair_blue", "hair_pink"]
FACES = ["face_real", "face_real_stern", "face_stylized", "face_stylized_smile", "face_chibi",
         "face_chibi_happy"] + AGE_FACES
PEOPLE_COLOURS.update({k: (58, 42, 34) for k in AGE_FACES})

FOLK_COLOURS = {
    "skin_pale": (240, 206, 186), "skin_light": (226, 180, 146), "skin_tan": (200, 150, 110),
    "skin_olive": (176, 130, 90), "skin_brown": (132, 88, 58), "skin_deep": (84, 54, 38),
    "skin_green": (110, 150, 80), "skin_grey": (150, 156, 160),
    "face_real": (60, 40, 32), "face_real_stern": (60, 40, 32), "face_stylized": (50, 34, 30),
    "face_stylized_smile": (50, 34, 30), "face_chibi": (40, 30, 40), "face_chibi_happy": (40, 30, 40),
    "hair_black": (30, 26, 26), "hair_brown": (90, 58, 34), "hair_auburn": (130, 60, 34),
    "hair_blonde": (214, 176, 100), "hair_red": (180, 70, 36), "hair_grey": (140, 138, 134),
    "hair_white": (226, 224, 218), "hair_blue": (60, 110, 210), "hair_pink": (236, 120, 180),
    "cloth_white": (226, 222, 210), "cloth_black": (34, 34, 38), "cloth_grey": (120, 120, 120),
    "cloth_brown": (110, 76, 48), "cloth_tan": (184, 156, 112), "cloth_yellow": (214, 176, 50),
    "cloth_orange": (210, 110, 40), "cloth_teal": (40, 140, 140), "cloth_navy": (30, 40, 76),
    "cloth_maroon": (110, 30, 40), "cloth_olive": (92, 98, 52), "denim": (60, 84, 130), "plaid": (150, 50, 46),
    "pinstripe": (50, 52, 60), "camo_cloth": (96, 100, 70), "knit": (150, 140, 126), "linen": (206, 194, 168),
    "hi_vis": (230, 220, 40), "tech_suit": (40, 44, 54), "trim_gold": (200, 160, 60), "trim_silver": (180, 184, 190),
    "leather_dark": (60, 40, 28), "leather_red": (120, 46, 36), "fur": (130, 104, 80), "suede": (160, 120, 84),
    "chainmail": (120, 122, 126), "plate": (176, 180, 186), "plate_dark": (70, 72, 78), "plate_gold": (210, 170, 70),
    "steel": (190, 194, 200), "silver": (200, 202, 208), "blade": (196, 200, 206), "blade_glow": (90, 230, 255),
    "wood_light": (186, 146, 96),
    "gem_red": (200, 30, 50), "gem_blue": (40, 90, 220), "gem_green": (30, 180, 90), "gem_purple": (150, 60, 200),
    "gem_yellow": (240, 200, 40), "magic_blue": (80, 170, 255), "magic_purple": (190, 90, 255),
    "magic_green": (90, 255, 140), "potion_red": (200, 30, 40), "potion_blue": (40, 80, 220),
    "potion_green": (60, 190, 70), "potion_purple": (140, 50, 190),
    "parchment": (222, 200, 150), "pages": (230, 222, 196), "book_red": (130, 36, 36), "book_blue": (36, 56, 120),
    "book_brown": (100, 66, 40), "bread": (200, 140, 70), "cheese": (236, 196, 80), "apple": (190, 40, 40),
    "meat": (170, 80, 60), "coin": (220, 176, 60), "crest_red": (160, 40, 40), "crest_blue": (40, 70, 150),
    "badge": (210, 176, 70), "star_badge": (210, 176, 70), "medic_cross": (226, 226, 226), "visor": (60, 220, 255),
    "polymer": (40, 40, 44),
    "coal": (40, 38, 40), "wheat": (214, 180, 90), "wool": (228, 224, 210), "clay": (176, 96, 66),
}


def _folk_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, BEAST_COLOURS, PEOPLE_COLOURS):
        out.update({k: v for k, v in src.items() if k in FOLK_SLOTS})
    return out


FOLK = register_layout(Layout(
    "folk", FOLK_SLOTS, 8, 26, _folk_colours(),
    unlit={"glow", "fire", "rune_glow", "neon_cyan", "neon_pink", "light_strip", "screen", "blade_glow",
           "magic_blue", "magic_purple", "magic_green", "visor", "eye_glow", "ecto"},
    graphic={"screen", "plaid", "pinstripe", "camo_cloth", "hi_vis", "tech_suit", "trim_gold", "trim_silver",
             "chainmail", "blade", "pages", "book_red", "book_blue", "book_brown", "coin", "crest_red", "crest_blue",
             "badge", "star_badge", "medic_cross", "parchment", "panel_dark", "scales_green", "scales_red",
             "scales_black", "scales_gold", "chitin_red", "feathers", "eye_red", "eye_yellow", "jersey_navy",
             "jersey_red", "polka",
             "floral", "cloth_check", "puffer", "sequins", "hero_scale"} | set(FACES + EMBLEMS + PRINTS),
    cutout=set(FACES + EMBLEMS + PRINTS)))


# --------------------------------------------------------------------------- dungeons

DUNGEON_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "iron", "rust", "glow", "fire", "brass", "gold", "silver",
    "bronze", "steel", "stone", "ashlar", "moss_stone", "carved", "cobble", "slate",
    "marble", "obsidian", "brick", "rock", "rubble", "dirt", "mud", "gravel",
    "sand", "water", "ice", "planks", "dark_wood", "oak", "wood_light", "logs",
    "door_plank", "barrel", "crate", "sacks", "rope", "hay", "leather", "canvas",
    "cloth_red", "cloth_blue", "cloth_green", "cloth_purple", "rug", "parchment", "pages", "book_red",
    "book_blue", "book_brown", "bone", "crystal", "ore", "rune_glow", "magic_blue", "magic_purple",
    "magic_green", "gem_red", "gem_blue", "gem_green", "coin", "potion_red", "potion_blue", "potion_green",
    "chainmail", "blade", "crest_red", "crest_blue", "stained_glass", "moss", "lichen", "fungus",
    "mushroom_red", "mushroom_brown", "char", "ash", "trim_gold", "glass",
    # walls (dungeontex.py)
    "dungeon_wall", "dungeon_wall_mossy", "dungeon_wall_cracked", "dungeon_brick", "crypt_wall", "ossuary",
    "cave_wall", "mine_wall", "sewer_brick", "wall_carving",
    # floors
    "flagstone", "flagstone_dark", "floor_cracked", "floor_mossy", "floor_checker", "cave_floor", "wet_stone",
    "sludge", "lava", "lava_crust", "pit", "rune_floor", "grate_floor", "pressure_plate",
    # fittings, cloth and clutter
    "iron_bars", "cobweb", "portcullis", "door_iron", "door_dungeon", "trapdoor", "bones_decal", "blood_decal",
    "banner_red", "banner_blue", "banner_green", "tapestry", "candle_wax", "slime", "glowshroom", "gold_pile",
    # house interiors and the ground over dungeon entrances (interiors kit)
    "plaster", "daub", "window_leaded", "weathered", "fieldstone", "grass",
]

DUNGEON_COLOURS = {
    "dungeon_wall": (88, 90, 96), "dungeon_wall_mossy": (80, 92, 76), "dungeon_wall_cracked": (86, 86, 90),
    "dungeon_brick": (96, 66, 56), "crypt_wall": (168, 156, 132), "ossuary": (150, 136, 110),
    "cave_wall": (92, 82, 72), "mine_wall": (100, 88, 74), "sewer_brick": (84, 88, 66), "wall_carving": (130, 124, 112),
    "flagstone": (112, 110, 106), "flagstone_dark": (72, 74, 80), "floor_cracked": (104, 102, 98),
    "floor_mossy": (92, 102, 84), "floor_checker": (130, 128, 126), "cave_floor": (98, 86, 72),
    "wet_stone": (66, 70, 76), "sludge": (70, 86, 44), "lava": (255, 120, 30), "lava_crust": (52, 40, 36),
    "pit": (14, 12, 12), "rune_floor": (60, 70, 90), "grate_floor": (40, 40, 42), "pressure_plate": (110, 106, 100),
    "iron_bars": (52, 50, 50), "cobweb": (220, 220, 216), "portcullis": (48, 46, 46), "door_iron": (74, 74, 78),
    "door_dungeon": (82, 58, 40), "trapdoor": (96, 70, 46), "bones_decal": (214, 204, 180),
    "blood_decal": (110, 20, 20), "banner_red": (150, 30, 34), "banner_blue": (36, 56, 130),
    "banner_green": (34, 96, 52), "tapestry": (130, 70, 50), "candle_wax": (236, 228, 204),
    "slime": (110, 190, 60), "glowshroom": (80, 220, 230), "gold_pile": (220, 170, 60),
}


def _dungeon_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, DUNGEON_COLOURS):
        out.update({k: v for k, v in src.items() if k in DUNGEON_SLOTS})
    return out


DUNGEON = register_layout(Layout(
    "dungeon", DUNGEON_SLOTS, 8, 16, _dungeon_colours(),
    unlit={"glow", "fire", "rune_glow", "magic_blue", "magic_purple", "magic_green", "lava", "rune_floor",
           "glowshroom"},
    graphic={"window_leaded", "fieldstone", "brick", "ashlar", "carved", "moss_stone", "slate", "crate", "barrel",
             "door_plank", "stained_glass",
             "pages", "book_red", "book_blue", "book_brown", "coin", "crest_red", "crest_blue", "chainmail", "blade",
             "dungeon_wall", "dungeon_wall_mossy", "dungeon_wall_cracked", "dungeon_brick", "crypt_wall", "ossuary",
             "sewer_brick", "wall_carving", "flagstone", "flagstone_dark", "floor_cracked", "floor_mossy",
             "floor_checker", "rune_floor", "grate_floor", "pressure_plate", "door_iron", "door_dungeon", "trapdoor",
             "banner_red", "banner_blue", "banner_green", "tapestry", "gold_pile", "rug"},
    cutout={"iron_bars", "cobweb", "portcullis", "bones_decal", "blood_decal"}))

# the rustic interior slots take their colours from here (defined after rustic)
RUSTIC.colours.update({k: v for k, v in DUNGEON.colours.items() if k in RUSTIC.index and k not in RUSTIC.colours})


# --------------------------------------------------------------------------- modern buildings

MODERN_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "gunmetal", "steel", "chrome", "rubber", "glass", "glow", "grille",
    "concrete", "cast_concrete", "brick", "brick_buff", "plaster", "white_paint", "stone", "marble",
    "paving", "asphalt", "kerb", "road_white", "gravel", "lawn", "hedge", "mulch",
    "flowers", "roof_tar", "office_glass", "office_band", "house_window", "front_door", "garage_door",
    "siding_cream", "panel_light", "panel_dark", "wall_tile", "louvre", "vent", "hazard", "galvanised",
    "chainlink", "lamp_white", "lamp_red", "lamp_green", "poster", "shop_sign", "shopfront", "awning_red",
    "awning_blue", "plastic_grey", "plastic_blue", "plastic_green", "leather", "cloth_red", "cloth_blue",
    "cloth_green", "wood_light", "oak", "dark_wood", "planks", "rug", "book_red", "book_blue", "book_brown",
    "pages", "water", "leaves", "bark", "terracotta", "vending", "menu_board", "screen", "paint_red",
    "paint_yellow", "crate", "canvas", "solar",
    # floors (moderntex.py)
    "carpet_grey", "carpet_blue", "carpet_tile", "floor_tile", "tile_dark", "terrazzo", "laminate", "parquet",
    "lino",
    # walls and ceilings
    "drywall", "paint_cream", "paint_sage", "paint_slate", "paint_accent", "ceiling_tile", "light_panel",
    # doors and signs
    "wood_veneer", "door_flush", "door_glass", "lift_door", "lift_panel", "exit_sign", "floor_sign", "logo_wall",
    # soft things, screens and pictures
    "fabric_grey", "fabric_blue", "fabric_teal", "fabric_mustard", "linen", "duvet", "monitor", "tv_screen",
    "whiteboard", "corkboard", "artwork", "artwork_2",
    # kitchens and bathrooms
    "appliance", "countertop", "kitchen_tile", "bath_tile", "mirror", "porcelain", "mailbox",
    # outsides
    "render", "cladding", "spandrel",
]

MODERN_COLOURS = {
    "carpet_grey": (104, 106, 110), "carpet_blue": (62, 78, 110), "carpet_tile": (84, 88, 96),
    "floor_tile": (222, 220, 212), "tile_dark": (70, 72, 76), "terrazzo": (214, 210, 200),
    "laminate": (196, 164, 120), "parquet": (164, 116, 72), "lino": (150, 164, 156),
    "drywall": (232, 230, 224), "paint_cream": (232, 222, 196), "paint_sage": (168, 184, 160),
    "paint_slate": (110, 124, 138), "paint_accent": (190, 110, 80), "ceiling_tile": (236, 236, 232),
    "light_panel": (250, 250, 244),
    "wood_veneer": (176, 132, 90), "door_flush": (176, 132, 90), "door_glass": (130, 160, 170),
    "lift_door": (170, 174, 178), "lift_panel": (150, 154, 158), "exit_sign": (30, 150, 70),
    "floor_sign": (48, 60, 76), "logo_wall": (40, 42, 48),
    "fabric_grey": (120, 122, 126), "fabric_blue": (60, 90, 140), "fabric_teal": (50, 120, 120),
    "fabric_mustard": (200, 156, 60), "linen": (236, 234, 226), "duvet": (120, 150, 180),
    "monitor": (230, 234, 240), "tv_screen": (22, 24, 28), "whiteboard": (244, 246, 246),
    "corkboard": (170, 124, 76), "artwork": (190, 140, 100), "artwork_2": (160, 180, 170),
    "appliance": (238, 238, 234), "countertop": (90, 88, 86), "kitchen_tile": (240, 240, 236),
    "bath_tile": (150, 190, 200), "mirror": (190, 200, 204), "porcelain": (244, 244, 240),
    "mailbox": (150, 154, 160),
    "render": (226, 218, 204), "cladding": (150, 146, 140), "spandrel": (44, 52, 62),
}


def _modern_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, DUNGEON_COLOURS, DUNGEON.colours, MODERN_COLOURS):
        out.update({k: v for k, v in src.items() if k in MODERN_SLOTS})
    return out


MODERN = register_layout(Layout(
    "modern", MODERN_SLOTS, 8, 16, _modern_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_green", "light_panel", "exit_sign", "monitor", "screen"},
    graphic={"brick", "brick_buff", "office_glass", "house_window", "front_door", "garage_door", "siding_cream",
             "poster", "shop_sign", "shopfront", "awning_red", "awning_blue", "book_red", "book_blue",
             "book_brown", "pages", "vending", "menu_board", "screen", "crate", "solar", "wall_tile", "hazard",
             "carpet_tile", "floor_tile", "tile_dark", "terrazzo", "laminate", "parquet", "ceiling_tile",
             "light_panel", "door_flush", "door_glass", "lift_door", "lift_panel", "exit_sign", "floor_sign",
             "logo_wall", "duvet", "monitor", "whiteboard", "corkboard", "artwork", "artwork_2", "kitchen_tile",
             "bath_tile", "mailbox", "cladding", "spandrel"},
    cutout={"chainlink"}))


# --------------------------------------------------------------------------- cyber megablocks ("mega")

MEGA_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "gunmetal", "steel", "chrome", "rubber", "glass", "glow", "grille",
    "concrete", "cast_concrete", "plaster", "white_paint", "roof_tar", "panel_light", "panel_dark", "panel_lines",
    "plate_bolted", "tread_plate", "vent", "louvre", "hex_mesh", "hazard", "galvanised", "chainlink",
    "cable", "hose", "carbon", "plastic_grey", "paint_red", "paint_yellow", "crate", "rust",
    # light: lamps, neon and signs
    "lamp_white", "lamp_red", "lamp_amber", "lamp_green", "neon_pink", "neon_cyan", "neon_green", "neon_yellow",
    "neon_purple", "neon_orange", "light_strip", "screen", "glyph_sign", "glyph_bar", "arrow_sign", "cross_sign",
    "holo", "holo_ad", "led_ad", "ad_screen", "data_wall", "vending", "menu_board", "poster",
    # outsides and the street
    "night_windows", "tower_glass", "mirror_glass", "megablock", "panel_cyber", "streaked_concrete", "wall_tile",
    "roll_shutter", "capsule", "graffiti", "cable_bundle", "wet_asphalt", "wet_paving", "grate", "drone_pad",
    "shopfront", "office_glass", "leaves", "bark", "wood_light", "dark_wood", "leather", "cloth_red", "water",
    # inside (the modern layout's)
    "carpet_tile", "floor_tile", "tile_dark", "terrazzo", "lino", "drywall", "paint_slate", "paint_accent",
    "ceiling_tile", "light_panel", "exit_sign", "door_flush", "door_glass", "lift_door", "lift_panel", "floor_sign",
    "fabric_grey", "fabric_teal", "fabric_mustard", "linen", "duvet", "monitor", "tv_screen", "appliance",
    "countertop", "kitchen_tile", "bath_tile", "mirror", "porcelain", "spandrel", "wood_veneer",
    # the megablock's own (megatex.py)
    "server_rack", "hydro_tray", "grow_light", "clinic_tile", "med_screen", "hab_door", "escalator", "pad_marking",
    "zone_sign", "soil", "mural", "hab_panel",
]

MEGA_COLOURS = {
    "server_rack": (34, 36, 42), "hydro_tray": (80, 150, 60), "grow_light": (220, 70, 230),
    "clinic_tile": (200, 226, 218), "med_screen": (30, 90, 70), "hab_door": (120, 126, 132),
    "escalator": (160, 164, 170), "pad_marking": (58, 60, 64), "zone_sign": (24, 26, 34), "soil": (70, 52, 38),
    "mural": (110, 60, 120), "hab_panel": (204, 196, 178),
}


def _mega_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, DUNGEON_COLOURS, DUNGEON.colours, MODERN.colours, MEGA_COLOURS):
        out.update({k: v for k, v in src.items() if k in MEGA_SLOTS})
    return out


MEGA = register_layout(Layout(
    "mega", MEGA_SLOTS, 8, 16, _mega_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_amber", "lamp_green", "neon_pink", "neon_cyan", "neon_green",
           "neon_yellow", "neon_purple", "neon_orange", "light_strip", "screen", "glyph_sign", "glyph_bar",
           "arrow_sign", "cross_sign", "holo", "holo_ad", "led_ad", "ad_screen", "data_wall", "vending",
           "light_panel", "exit_sign", "monitor", "grow_light", "med_screen", "zone_sign"},
    graphic={"hazard", "crate", "poster", "shopfront", "office_glass", "vent", "louvre", "hex_mesh", "tread_plate",
             "screen", "glyph_sign", "glyph_bar", "arrow_sign", "cross_sign", "holo_ad", "led_ad", "ad_screen",
             "data_wall", "vending", "menu_board", "night_windows", "tower_glass", "megablock", "panel_cyber",
             "wall_tile", "roll_shutter", "capsule", "graffiti", "cable_bundle", "grate", "drone_pad",
             "carpet_tile", "floor_tile", "tile_dark", "terrazzo", "ceiling_tile", "light_panel", "door_flush",
             "door_glass", "lift_door", "lift_panel", "exit_sign", "floor_sign", "monitor", "kitchen_tile",
             "bath_tile", "spandrel", "server_rack", "hydro_tray", "grow_light", "clinic_tile", "med_screen",
             "hab_door", "escalator", "pad_marking", "zone_sign", "mural", "hab_panel"},
    cutout={"chainlink"}))


# --------------------------------------------------------------------------- shopping malls ("mall")

MALL_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "gunmetal", "steel", "chrome", "rubber", "glass", "glow", "grille",
    "concrete", "cast_concrete", "brick", "brick_buff", "plaster", "white_paint", "stone", "marble",
    "paving", "asphalt", "kerb", "road_white", "gravel", "lawn", "hedge", "mulch", "flowers",
    "roof_tar", "roof_metal", "panel_light", "panel_dark", "wall_tile", "louvre", "vent", "hazard", "galvanised",
    "chainlink", "lamp_white", "lamp_red", "lamp_green", "poster", "shopfront", "awning_red", "awning_blue",
    "plastic_grey", "plastic_blue", "plastic_green", "leather", "cloth_red", "cloth_blue",
    "wood_light", "oak", "dark_wood", "rug", "water", "leaves", "bark", "terracotta", "vending", "menu_board",
    "screen", "paint_red", "paint_yellow", "crate", "canvas",
    # inside (the modern layout's)
    "carpet_grey", "carpet_tile", "floor_tile", "tile_dark", "terrazzo", "laminate", "lino",
    "drywall", "paint_cream", "paint_sage", "paint_slate", "paint_accent", "ceiling_tile", "light_panel",
    "wood_veneer", "door_flush", "door_glass", "lift_door", "lift_panel", "exit_sign", "floor_sign",
    "fabric_grey", "fabric_blue", "fabric_teal", "monitor", "tv_screen", "artwork",
    "appliance", "countertop", "kitchen_tile", "bath_tile", "mirror", "porcelain", "render", "cladding", "spandrel",
    # from the megablock, the tombs and the city
    "escalator", "tread_plate", "roll_shutter", "graffiti", "pool_tile", "sign_parking", "moss", "rubble",
    "plywood", "apple", "orange", "bread", "light_strip",
    # the mall's own (malltex.py)
    "mall_floor", "food_court_tile", "brand_sign", "brand_sign_2", "directory", "skylight", "goods_shelf",
    "produce", "clothes", "cinema_carpet", "cinema_screen", "dirty_floor", "stained_ceiling", "broken_glass",
    "dead_panel", "grime_wall",
]

MALL_COLOURS = {
    "mall_floor": (226, 218, 200), "food_court_tile": (232, 222, 200), "brand_sign": (120, 60, 60),
    "brand_sign_2": (60, 70, 120), "directory": (200, 202, 206), "skylight": (190, 220, 248),
    "goods_shelf": (150, 120, 90), "produce": (170, 110, 50), "clothes": (140, 120, 120),
    "cinema_carpet": (54, 24, 50), "cinema_screen": (230, 220, 200), "dirty_floor": (170, 160, 140),
    "stained_ceiling": (214, 208, 196), "broken_glass": (170, 190, 190), "dead_panel": (196, 198, 200),
    "grime_wall": (200, 192, 170),
}


def _mall_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, DUNGEON_COLOURS, DUNGEON.colours, MODERN.colours, MEGA.colours, MALL_COLOURS):
        out.update({k: v for k, v in src.items() if k in MALL_SLOTS})
    return out


MALL = register_layout(Layout(
    "mall", MALL_SLOTS, 8, 16, _mall_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_green", "light_panel", "exit_sign", "monitor", "screen",
           "light_strip", "brand_sign", "brand_sign_2", "directory", "skylight", "cinema_screen", "vending"},
    graphic={"brick", "brick_buff", "poster", "shopfront", "awning_red", "awning_blue", "vending", "menu_board",
             "screen", "crate", "wall_tile", "hazard", "carpet_tile", "floor_tile", "tile_dark", "terrazzo",
             "laminate", "ceiling_tile", "light_panel", "door_flush", "door_glass", "lift_door", "lift_panel",
             "exit_sign", "floor_sign", "monitor", "artwork", "kitchen_tile", "bath_tile", "cladding", "spandrel",
             "escalator", "tread_plate", "roll_shutter", "graffiti", "pool_tile", "sign_parking", "plywood",
             "mall_floor", "food_court_tile", "brand_sign", "brand_sign_2", "directory", "skylight", "goods_shelf",
             "produce", "clothes", "cinema_carpet", "cinema_screen", "dirty_floor", "stained_ceiling",
             "dead_panel", "grime_wall"},
    cutout={"chainlink", "broken_glass"}))


SCHOOL_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "gunmetal", "steel", "chrome", "glass", "glow", 
    "concrete", "cast_concrete", "brick", "brick_buff", "plaster", "white_paint", "stone", 
    "paving", "asphalt", "kerb", "road_white", "gravel", "lawn", "hedge", "mulch", "flowers", "sand",
    "roof_tar", "roof_metal", "panel_light", "panel_dark", "wall_tile", "vent", "galvanised",
    "chainlink", "lamp_white", "lamp_red", "lamp_green", "poster",
    "plastic_grey", "plastic_blue", "plastic_green", "leather", "cloth_red", "cloth_blue",
    "wood_light", "oak", "dark_wood", "rug", "water", "leaves", "bark", "vending", "menu_board",
    "screen", "paint_red", "paint_yellow", "crate", "gold",
    "car_yellow", "car_white", "car_black", "tyre",
    "book_red", "book_blue", "book_brown",
    # inside (the modern layout's)
    "carpet_grey", "carpet_tile", "floor_tile", "tile_dark", "terrazzo", "laminate", 
    "drywall", "paint_cream", "paint_sage", "paint_slate", "paint_accent", "ceiling_tile", "light_panel",
    "wood_veneer", "door_flush", "door_glass", "lift_door", "lift_panel", "exit_sign", "floor_sign",
    "fabric_grey", "fabric_blue", "fabric_teal", "monitor", "tv_screen", "artwork", "whiteboard", "corkboard",
    "appliance", "countertop", "kitchen_tile", "bath_tile", "mirror", "porcelain", "render", "cladding",
    # from the megablock, the city and the mall (a dead school)
    "tread_plate", "roll_shutter", "graffiti", "sign_parking", "moss", "rubble", "plywood", "apple", "orange",
    "dirty_floor", "stained_ceiling", "broken_glass", "dead_panel", "grime_wall",
    # the school's own (schooltex.py)
    "chalkboard", "lockers", "gym_floor", "school_tile", "kid_art", "school_map", "periodic_chart",
    "alphabet_strip", "school_sign", "pennant", "playground_mat", "scoreboard", "stage_curtain",
    "projector_screen", "cubby_bins", "track_red",
]

SCHOOL_COLOURS = {
    "chalkboard": (44, 70, 56), "lockers": (60, 90, 150), "gym_floor": (214, 170, 110), "school_tile": (226, 222,
                                                                                                       206),
    "kid_art": (240, 240, 236), "school_map": (90, 150, 210), "periodic_chart": (230, 228, 220),
    "alphabet_strip": (250, 248, 236), "school_sign": (30, 70, 140), "pennant": (30, 70, 140),
    "playground_mat": (176, 70, 60), "scoreboard": (24, 24, 26), "stage_curtain": (140, 20, 30),
    "projector_screen": (240, 240, 238), "cubby_bins": (214, 180, 130), "track_red": (170, 60, 50),
}


def _school_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, DUNGEON_COLOURS, DUNGEON.colours, MODERN.colours, MEGA.colours, MALL_COLOURS,
                SCHOOL_COLOURS):
        out.update({k: v for k, v in src.items() if k in SCHOOL_SLOTS})
    return out


SCHOOL = register_layout(Layout(
    "school", SCHOOL_SLOTS, 8, 16, _school_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_green", "light_panel", "exit_sign", "monitor", "screen",
           "vending", "scoreboard", "projector_screen"},
    graphic={"brick", "brick_buff", "poster", "vending", "menu_board", "screen", "crate", "wall_tile",
             "carpet_tile", "floor_tile", "tile_dark", "terrazzo", "laminate", "ceiling_tile", "light_panel",
             "door_flush", "door_glass", "lift_door", "lift_panel", "exit_sign", "floor_sign", "monitor", "artwork",
             "whiteboard", "corkboard", "kitchen_tile", "bath_tile", "cladding", "tread_plate", "roll_shutter",
             "graffiti", "sign_parking", "plywood", "dirty_floor", "stained_ceiling", "dead_panel", "grime_wall",
             "chalkboard", "lockers", "gym_floor", "school_tile", "kid_art", "school_map", "periodic_chart",
             "alphabet_strip", "school_sign", "pennant", "playground_mat", "scoreboard", "stage_curtain",
             "projector_screen", "cubby_bins"},
    cutout={"chainlink", "broken_glass"}))


# --------------------------------------------------------------------------- sports fields, stadiums and pools

SPORTS_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "gunmetal", "steel", "chrome", "glass", "glow", "concrete", "cast_concrete",
    "brick", "plaster", "white_paint", "paving", "asphalt", "kerb", "road_white", "gravel",
    "lawn", "hedge", "sand", "roof_tar", "roof_metal", "panel_light", "panel_dark", "vent",
    "galvanised", "chainlink", "netting", "lamp_white", "lamp_red", "lamp_green", "poster", "plastic_grey",
    "plastic_blue", "plastic_green", "leather", "cloth_red", "cloth_blue", "wood_light", "oak", "dark_wood",
    "water", "leaves", "bark", "vending", "menu_board", "screen", "paint_red", "paint_yellow",
    "crate", "gold", "car_yellow", "car_white", "car_black", "tyre", "pool_tile", "floor_tile",
    "tile_dark", "bath_tile", "kitchen_tile", "mirror", "porcelain", "door_flush", "door_glass", "drywall",
    "paint_cream", "ceiling_tile", "light_panel", "exit_sign", "countertop", "appliance", "cladding", "render",
    "wall_tile", "tread_plate", "roll_shutter", "graffiti", "sign_parking", "moss", "rubble", "plywood",
    # from the school (schooltex.py)
    "scoreboard", "track_red", "gym_floor", "lockers", "pennant", "playground_mat",
    # the sports kit's own (sportstex.py)
    "turf", "infield_dirt", "clay_court", "rink_ice", "court_blue", "court_green", "pool_water", "pool_lining",
    "stadium_seats", "crowd", "jumbotron", "ad_board", "team_crest", "rink_boards", "yard_numbers", "net_white",
    "padding", "stadium_sign", "lane_lines", "beach_sand",
    # the racing kit's (sportstex.py)
    "race_kerb", "chequer", "armco", "tyre_wall", "carbon", "track_dirt", "race_numbers",
    "race_red", "race_blue", "race_green", "race_orange", "race_purple", "race_silver",
    # sports equipment (kits/sportsgear.py)
    "ball_orange", "ball_leather", "ball_white", "felt_yellow", "bowling_swirl", "rubber_black", "grip_tape",
    "foam_mat", "string_bed",
]

SPORTS_COLOURS = {
    "ball_orange": (214, 104, 40), "ball_leather": (120, 66, 36), "ball_white": (238, 234, 224),
    "felt_yellow": (206, 222, 70), "bowling_swirl": (40, 60, 140), "rubber_black": (32, 32, 34),
    "grip_tape": (28, 28, 30), "foam_mat": (40, 90, 160), "string_bed": (236, 236, 228),
    "turf": (70, 140, 60), "infield_dirt": (176, 120, 80), "clay_court": (196, 100, 60), "rink_ice": (226, 236, 242),
    "court_blue": (50, 100, 160), "court_green": (60, 130, 90), "pool_water": (70, 170, 210),
    "pool_lining": (150, 210, 226), "stadium_seats": (40, 80, 150), "crowd": (120, 100, 90), "jumbotron": (20, 22, 30),
    "ad_board": (40, 40, 60), "team_crest": (30, 60, 130), "rink_boards": (236, 236, 232),
    "yard_numbers": (250, 250, 250), "net_white": (236, 236, 236), "padding": (30, 60, 130),
    "stadium_sign": (30, 40, 70), "lane_lines": (150, 210, 226), "beach_sand": (226, 204, 150),
    "race_kerb": (200, 70, 60), "chequer": (128, 128, 128), "armco": (170, 174, 176), "tyre_wall": (36, 36, 38),
    "carbon": (38, 40, 44), "track_dirt": (140, 104, 70), "race_numbers": (236, 236, 232),
    "race_red": (196, 28, 30), "race_blue": (26, 72, 180), "race_green": (24, 120, 70),
    "race_orange": (240, 120, 20), "race_purple": (110, 40, 150), "race_silver": (180, 186, 194),
}


def _sports_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, DUNGEON_COLOURS, DUNGEON.colours, MODERN.colours, MEGA.colours, MALL_COLOURS,
                SCHOOL_COLOURS, SPORTS_COLOURS):
        out.update({k: v for k, v in src.items() if k in SPORTS_SLOTS})
    return out


SPORTS = register_layout(Layout(
    "sports", SPORTS_SLOTS, 8, 16, _sports_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_green", "light_panel", "exit_sign", "screen", "vending",
           "scoreboard", "jumbotron"},
    graphic={"brick", "poster", "vending", "menu_board", "screen", "crate", "wall_tile", "floor_tile", "tile_dark",
             "ceiling_tile", "light_panel", "door_flush", "door_glass", "exit_sign", "kitchen_tile", "bath_tile",
             "cladding", "tread_plate", "roll_shutter", "graffiti", "sign_parking", "plywood", "scoreboard",
             "gym_floor", "lockers", "pennant", "turf", "stadium_seats", "crowd", "jumbotron", "ad_board",
             "team_crest", "rink_boards", "yard_numbers", "stadium_sign", "lane_lines", "pool_lining",
             "race_kerb", "chequer", "armco", "tyre_wall", "carbon", "race_numbers"},
    cutout={"chainlink", "netting", "net_white", "crowd", "yard_numbers", "string_bed"}))


# --------------------------------------------------------------------------- hospitals and emergency stations

EMERGENCY_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "gunmetal", "steel", "chrome", "glass", "glow",
    "concrete", "cast_concrete", "brick", "brick_buff", "plaster", "white_paint",
    "paving", "asphalt", "kerb", "road_white", "gravel", "lawn", "hedge", "mulch", "flowers", "sand",
    "roof_tar", "roof_metal", "panel_light", "panel_dark", "wall_tile", "vent", "galvanised",
    "chainlink", "lamp_white", "lamp_red", "lamp_green", "poster",
    "plastic_grey", "plastic_blue", "plastic_green", "leather", "cloth_red",
    "wood_light", "oak", "dark_wood", "water", "leaves", "bark", "vending",
    "screen", "paint_red", "paint_yellow", "crate",
    "book_red", "book_blue",
    # inside (the modern layout's)
    "carpet_grey", "carpet_tile", "floor_tile", "tile_dark", "terrazzo", "laminate",
    "drywall", "paint_cream", "paint_sage", "paint_slate", "paint_accent", "ceiling_tile", "light_panel",
    "wood_veneer", "door_flush", "door_glass", "lift_door", "lift_panel", "exit_sign",
    "fabric_grey", "fabric_blue", "fabric_teal", "monitor", "tv_screen", "artwork", "whiteboard", "corkboard",
    "appliance", "countertop", "kitchen_tile", "bath_tile", "mirror", "porcelain", "render", "cladding",
    # from the megablock, the city, the mall and the school (a dead hospital)
    "tread_plate", "roll_shutter", "graffiti", "sign_parking", "moss", "rubble", "plywood",
    "dirty_floor", "stained_ceiling", "broken_glass", "dead_panel", "grime_wall", "lockers",
    # vehicles (the urban layout's)
    "car_red", "car_blue", "car_white", "car_black", "car_yellow", "tyre", "rubber", "lamp_amber", "hazard",
    "lamp_blue", "livery",
    # the emergency kit's own (emergencytex.py)
    "hospital_floor", "privacy_curtain", "lightbox", "vitals_screen", "hospital_sign", "station_sign", "emblem",
    "turnout_gear", "hose", "apparatus_floor", "bay_door", "cell_bars", "height_chart", "linen", "med_shelf",
    "helipad", "dispatch_map",
]

EMERGENCY_COLOURS = {
    "hospital_floor": (222, 226, 222), "privacy_curtain": (170, 206, 210), "lightbox": (220, 230, 236),
    "vitals_screen": (10, 16, 18), "hospital_sign": (30, 110, 80), "station_sign": (170, 26, 30),
    "emblem": (30, 130, 90), "turnout_gear": (150, 128, 70), "hose": (220, 200, 150),
    "apparatus_floor": (130, 70, 56), "bay_door": (226, 226, 222), "cell_bars": (120, 124, 128),
    "height_chart": (226, 230, 226), "linen": (244, 246, 248), "med_shelf": (230, 230, 226),
    "helipad": (60, 90, 70), "dispatch_map": (14, 22, 40), "lamp_blue": (40, 110, 255), "livery": (240, 240, 240),
}


def _emergency_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, DUNGEON_COLOURS, DUNGEON.colours, MODERN.colours, MEGA.colours, MALL_COLOURS,
                SCHOOL_COLOURS, EMERGENCY_COLOURS):
        out.update({k: v for k, v in src.items() if k in EMERGENCY_SLOTS})
    return out


EMERGENCY = register_layout(Layout(
    "emergency", EMERGENCY_SLOTS, 8, 16, _emergency_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_green", "lamp_amber", "lamp_blue", "light_panel", "exit_sign",
           "monitor", "screen", "vending", "lightbox", "vitals_screen", "dispatch_map"},
    graphic={"brick", "brick_buff", "poster", "vending", "screen", "crate", "wall_tile", "carpet_tile", "floor_tile",
             "tile_dark", "terrazzo", "laminate", "ceiling_tile", "light_panel", "door_flush", "door_glass",
             "lift_door", "lift_panel", "exit_sign", "monitor", "artwork", "whiteboard", "corkboard", "kitchen_tile",
             "bath_tile", "cladding", "tread_plate", "roll_shutter", "graffiti", "sign_parking", "plywood",
             "dirty_floor", "stained_ceiling", "dead_panel", "grime_wall", "lockers", "hazard", "livery",
             "privacy_curtain", "lightbox", "vitals_screen", "hospital_sign", "station_sign", "emblem",
             "turnout_gear", "bay_door", "height_chart", "med_shelf", "helipad", "dispatch_map"},
    cutout={"chainlink", "broken_glass", "cell_bars"}))


# --------------------------------------------------------------------------- pyramids and tombs

TOMB_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "iron", "bronze", "steel", "blade", "gold", "silver", "brass",
    "glow", "fire", "stone", "ashlar", "carved", "sandstone", "marble", "obsidian",
    "rock", "rubble", "sand", "dirt", "gravel", "dune", "red_rock", "cracked_earth",
    "bone", "rope", "planks", "dark_wood", "oak", "wood_light", "logs", "leather",
    "canvas", "linen", "cloth_red", "cloth_blue", "rug", "sacks", "barrel", "crate",
    "parchment", "pages", "crystal", "gem_red", "gem_blue", "gem_green", "coin", "gold_pile",
    "cobweb", "bones_decal", "pit", "pressure_plate", "grate_floor", "flagstone", "flagstone_dark", "floor_cracked",
    "crypt_wall", "wall_carving", "cave_wall", "cave_floor", "rune_glow", "magic_blue", "candle_wax", "water",
    "palm", "palm_trunk", "dry_grass", "cactus", "char", "ash", "trim_gold", "terracotta",
    # the tomb's own (tombtex.py)
    "limestone", "limestone_blocks", "granite_red", "granite_dark", "alabaster", "basalt", "bedrock", "ramp_floor",
    "hieroglyphs", "tomb_paint", "star_ceiling", "ochre_plaster", "mud_brick", "column_lotus", "coffin_paint",
    "faience", "gold_leaf", "lapis", "seal_plaster", "false_door", "frieze", "linen_wrap",
]

TOMB_COLOURS = {
    "limestone": (226, 218, 198), "limestone_blocks": (196, 170, 128), "granite_red": (176, 112, 100),
    "granite_dark": (54, 54, 60), "alabaster": (238, 230, 214), "basalt": (40, 40, 44), "bedrock": (170, 146, 112),
    "ramp_floor": (200, 182, 150), "hieroglyphs": (214, 200, 170), "tomb_paint": (214, 180, 120),
    "star_ceiling": (34, 44, 96), "ochre_plaster": (206, 160, 90), "mud_brick": (150, 116, 82),
    "column_lotus": (218, 202, 170), "coffin_paint": (214, 170, 60), "faience": (60, 170, 170),
    "gold_leaf": (226, 180, 70), "lapis": (36, 56, 140), "seal_plaster": (222, 210, 186),
    "false_door": (210, 196, 166), "frieze": (214, 186, 130), "linen_wrap": (196, 176, 140),
}


def _tomb_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, DUNGEON_COLOURS, DUNGEON.colours, MODERN.colours, TOMB_COLOURS):
        out.update({k: v for k, v in src.items() if k in TOMB_SLOTS})
    return out


TOMB = register_layout(Layout(
    "tomb", TOMB_SLOTS, 8, 16, _tomb_colours(),
    unlit={"glow", "fire", "rune_glow", "magic_blue"},
    graphic={"ashlar", "carved", "crate", "barrel", "pages", "coin", "blade", "flagstone", "flagstone_dark",
             "floor_cracked", "crypt_wall", "wall_carving", "pressure_plate", "gold_pile", "rug", "cactus",
             "palm_trunk", "cracked_earth", "red_rock",
             "limestone", "limestone_blocks", "ramp_floor", "hieroglyphs", "tomb_paint", "star_ceiling", "mud_brick",
             "column_lotus", "coffin_paint", "seal_plaster", "false_door", "frieze"},
    cutout={"cobweb", "bones_decal"}))


# --------------------------------------------------------------------------- ships and spaceships

SHIP_SLOTS = [
    # shared with the other layouts (painted the same way)
    "metal", "gunmetal", "steel", "chrome", "glass", "glow", "galvanised", "rubber", "white_paint", "paint_red",
    "paint_yellow", "paint_orange", "plastic_grey", "plastic_blue", "hazard", "tread_plate", "grate_floor", "vent",
    "screen", "monitor", "lamp_white", "lamp_red", "lamp_green", "lamp_amber", "cable", "carbon", "thruster", "heat",
    "insignia", "holo", "server_rack", "container_blue", "container_red", "container_green", "crate", "tarp_blue",
    "water", "concrete",
    # wooden ships (the rustic, folk and dungeon layouts')
    "oak", "dark_wood", "planks", "rope", "canvas", "iron", "brass", "barrel", "sacks", "parchment", "linen",
    "leather", "cloth_red", "book_red", "gold", "candle_wax", "fire", "fieldstone", "wood_light",
    # inside (the modern layout's)
    "carpet_grey", "floor_tile", "tile_dark", "laminate", "drywall", "paint_cream", "paint_slate", "ceiling_tile",
    "light_panel", "wood_veneer", "door_flush", "door_glass", "exit_sign", "fabric_grey", "fabric_blue",
    "appliance", "countertop", "kitchen_tile", "bath_tile", "mirror", "porcelain", "lockers", "tv_screen",
    "leather_dark",
    # run down (a derelict)
    "dirty_floor", "grime_wall", "dead_panel", "broken_glass", "rust", "rubble",
    # the ship kit's own (shiptex.py)
    "hull_planks", "hull_black", "hull_navy", "hull_white", "hull_grey", "hull_green", "hull_red", "antifoul",
    "deck_teak", "deck_green", "sailcloth", "porthole", "ship_names", "radar_screen", "chart_screen", "sea_chart",
    "hull_plate", "hull_plate_dark", "heat_tiles", "space_floor", "bulkhead", "bulkhead_dark", "pipe_run",
    "space_console", "star_chart", "viewport", "cryo_glass", "reactor_glow", "engine_glow", "airlock_door",
    "space_decal",
    # orbitals (the urban and modern layouts'): hydroponics, the park, solar wings
    "leaves", "dirt", "grass", "solar",
    # aircraft (shiptex.py): riveted skins, doped fabric, tail codes, a balloon's envelope, runway
    "air_skin", "air_white", "doped_fabric", "tail_codes", "envelope", "runway",
]

SHIP_COLOURS = {
    "hull_planks": (110, 78, 50), "hull_black": (34, 36, 40), "hull_navy": (30, 46, 80), "hull_white": (232, 234, 232),
    "hull_grey": (120, 128, 132), "hull_green": (40, 96, 70), "hull_red": (150, 40, 34), "antifoul": (140, 50, 40),
    "deck_teak": (176, 128, 80), "deck_green": (70, 104, 76), "sailcloth": (226, 214, 186), "porthole": (226, 228, 224),
    "ship_names": (30, 40, 70), "radar_screen": (8, 30, 18), "chart_screen": (70, 130, 190),
    "sea_chart": (226, 214, 180), "hull_plate": (190, 194, 200), "hull_plate_dark": (70, 74, 82),
    "heat_tiles": (34, 34, 38), "space_floor": (96, 100, 108), "bulkhead": (196, 200, 206),
    "bulkhead_dark": (80, 84, 94), "pipe_run": (90, 92, 98), "space_console": (30, 32, 38),
    "star_chart": (4, 8, 20), "viewport": (2, 4, 12), "cryo_glass": (120, 200, 240), "reactor_glow": (80, 230, 255),
    "engine_glow": (90, 160, 255), "airlock_door": (170, 174, 180), "space_decal": (210, 212, 216),
    "air_skin": (176, 182, 188), "air_white": (236, 238, 240), "doped_fabric": (214, 200, 160),
    "tail_codes": (236, 238, 240), "envelope": (200, 60, 50), "runway": (58, 60, 62),
}


def _ship_colours():
    out = {}
    for src in (FIXED_COLOURS, URBAN_COLOURS, KITBASH_COLOURS, RUSTIC_COLOURS, WILDS_COLOURS, NEON_COLOURS,
                FOLK_COLOURS, DUNGEON_COLOURS, DUNGEON.colours, MODERN.colours, MEGA.colours, MALL_COLOURS,
                SCHOOL_COLOURS, EMERGENCY_COLOURS, SHIP_COLOURS):
        out.update({k: v for k, v in src.items() if k in SHIP_SLOTS})
    return out


SHIP = register_layout(Layout(
    "ship", SHIP_SLOTS, 8, 16, _ship_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_green", "lamp_amber", "light_panel", "exit_sign", "monitor",
           "screen", "tv_screen", "thruster", "heat", "holo", "fire", "radar_screen", "chart_screen", "star_chart",
           "viewport", "cryo_glass", "reactor_glow", "engine_glow", "space_console"},
    graphic={"hazard", "tread_plate", "grate_floor", "insignia", "container_blue", "container_red", "container_green",
             "crate", "floor_tile", "tile_dark", "ceiling_tile", "light_panel", "door_flush", "door_glass",
             "exit_sign", "kitchen_tile", "bath_tile", "lockers", "dirty_floor", "dead_panel", "hull_planks",
             "deck_teak", "porthole", "ship_names", "radar_screen", "chart_screen", "sea_chart", "hull_plate",
             "heat_tiles", "space_floor", "bulkhead", "bulkhead_dark", "pipe_run", "space_console", "star_chart",
             "viewport", "airlock_door", "space_decal", "sailcloth", "tail_codes", "envelope", "runway"},
    cutout={"broken_glass"}))


# --------------------------------------------------------------------------- space

# the surface of each biome of a planet seen from orbit (also procibattle.space's biome colours)
BIOME_COLOURS = {
    "deep_ocean": (14, 40, 92), "ocean": (30, 84, 150), "ice_sea": (196, 220, 236), "shore": (206, 190, 140),
    "grassland": (96, 140, 62), "forest": (44, 94, 46), "jungle": (34, 110, 52), "savanna": (170, 156, 82),
    "desert": (214, 176, 116), "tundra": (124, 126, 104), "snow": (238, 242, 248), "bare_rock": (110, 102, 96),
    "rust_dust": (176, 92, 56), "basalt": (44, 40, 40), "lava": (255, 120, 30), "toxic_sea": (120, 150, 30),
    "toxic_land": (180, 170, 80), "crystal": (150, 110, 210), "city_grid": (96, 100, 110),
    "crater_dust": (140, 138, 134), "gas_light": (226, 206, 170), "gas_mid": (196, 150, 100),
    "gas_dark": (140, 90, 60), "gas_storm": (200, 100, 70), "ice_giant_light": (170, 220, 236),
    "ice_giant": (110, 170, 210), "ice_giant_dark": (60, 100, 170),
}

SPACE_SLOTS = [
    # shared with the ship layout (painted the same way)
    "metal", "gunmetal", "steel", "chrome", "glass", "glow", "white_paint", "paint_red", "paint_yellow",
    "paint_orange", "hazard", "grate_floor", "vent", "screen", "lamp_white", "lamp_red", "lamp_green", "lamp_amber",
    "cable", "carbon", "thruster", "heat", "insignia", "holo", "container_blue", "container_red", "container_green",
    "crate", "rust", "rubble", "dead_panel", "hull_plate", "hull_plate_dark", "heat_tiles", "viewport",
    "reactor_glow", "engine_glow", "space_decal", "airlock_door", "pipe_run", "bulkhead_dark",
    # asteroids
    "rock_grey", "rock_dark", "regolith", "ice_rock", "metal_ore", "crystal_glow", "frost",
    # planets from orbit: one per biome (crystal doubles as an asteroid's)
    *BIOME_COLOURS,
    "cloud", "ash_cloud", "toxic_cloud", "ring_dust", "ring_ice",
    # stars
    "star_blue", "star_white", "star_yellow", "star_orange", "star_red", "corona",
    # stations and gates
    "solar_panel", "radiator", "hab_module", "station_windows", "dock_lights", "gate_energy", "gate_metal", "truss",
    "orbit_line",
    # on the ground (procibattle.landing): alien plants, landing pads and outposts
    "alien_skin", "alien_frond", "alien_cap", "bio_glow", "pad_concrete", "pad_marking", "dome_glass",
]

SPACE_COLOURS = dict(BIOME_COLOURS, **{
    "rock_grey": (112, 108, 104), "rock_dark": (58, 54, 52), "regolith": (150, 144, 136), "ice_rock": (190, 214, 232),
    "metal_ore": (70, 64, 60), "crystal_glow": (110, 230, 240), "frost": (226, 236, 246),
    "cloud": (246, 248, 252), "ash_cloud": (96, 88, 84), "toxic_cloud": (210, 212, 120),
    "ring_dust": (196, 180, 150), "ring_ice": (210, 220, 232),
    "star_blue": (170, 190, 255), "star_white": (240, 242, 255), "star_yellow": (255, 236, 190),
    "star_orange": (255, 190, 120), "star_red": (255, 130, 80), "corona": (255, 230, 190),
    "solar_panel": (40, 60, 120), "radiator": (226, 230, 234), "hab_module": (214, 216, 220),
    "station_windows": (255, 224, 160), "dock_lights": (80, 230, 140), "gate_energy": (120, 200, 255),
    "gate_metal": (70, 74, 86), "truss": (160, 164, 170), "orbit_line": (110, 160, 200),
    "alien_skin": (120, 70, 130), "alien_frond": (40, 140, 130), "alien_cap": (200, 90, 60),
    "bio_glow": (120, 255, 200), "pad_concrete": (150, 150, 146), "pad_marking": (230, 200, 60),
    "dome_glass": (150, 200, 220),
})


def _space_colours():
    out = {k: v for k, v in SHIP.colours.items() if k in SPACE_SLOTS}
    out.update(SPACE_COLOURS)
    return out


SPACE = register_layout(Layout(
    "space", SPACE_SLOTS, 8, 16, _space_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_green", "lamp_amber", "screen", "thruster", "heat", "holo",
           "viewport", "reactor_glow", "engine_glow", "crystal_glow", "lava", "star_blue", "star_white",
           "star_yellow", "star_orange", "star_red", "corona", "station_windows", "dock_lights", "gate_energy",
           "orbit_line", "bio_glow"},
    graphic={"hazard", "grate_floor", "insignia", "container_blue", "container_red", "container_green", "crate",
             "dead_panel", "hull_plate", "heat_tiles", "viewport", "space_decal", "airlock_door", "pipe_run",
             "city_grid", "solar_panel", "radiator", "hab_module", "station_windows", "dock_lights", "gate_metal",
             "truss", "ring_dust", "ring_ice", "pad_concrete", "pad_marking", "dome_glass"},
    cutout={"truss", "ring_dust", "ring_ice"}))


# --------------------------------------------------------------------------- alien worlds

# alientex.py: the creatures of procibattle.alien (every world theme) and the
# plants, rocks and minerals of prehistoric worlds
ALIEN_SLOTS = [
    # skins: scales, banded and spotted patterns, hides, armour, bellies
    "scales_olive", "scales_teal", "scales_ochre", "scales_rust", "scales_slate", "scales_violet", "scales_sand",
    "scales_crimson", "banded_green", "banded_orange", "banded_blue", "spotted_tan", "spotted_grey",
    "striped_dark", "hide_olive", "hide_brown", "hide_ash", "hide_ochre", "osteoderm", "belly_cream",
    "belly_pale",
    # feathers, shells, wings, horn, teeth, eyes
    "down_red", "down_blue", "down_brown", "quills", "feathers", "chitin_green", "chitin_amber", "chitin_blue",
    "chitin_dark", "membrane", "membrane_pale", "horn", "claw", "maw", "bone", "eye_red", "eye_yellow", "eye_glow",
    "eye_amber", "eye_green", "eye_black", "eye_compound", "egg_shell",
    # prehistoric plants
    "fern", "frond_dark", "cycad_trunk", "cycad_leaf", "treefern_bark", "scale_bark", "needles", "horsetail",
    "giant_leaf", "moss", "lichen", "mud", "bark_dark",
    # rocks and minerals
    "rock", "rock_grey", "rock_dark", "basalt", "metal_ore", "ore_iron", "ore_copper", "ore_gold", "amber",
    "sulfur", "obsidian", "quartz", "crystal_glow",
    # furrian folk: fur, face paint, cloth, leather, metal and wood for their gear
    "fur_grey", "fur_black", "fur_white", "fur_tawny", "fur_dark", "fur_red", "fur_cream", "fur_brown", "fur_sand",
    "fur_tabby", "fur_spotted", "fur_brindle", "fur_patched", "paint_black", "paint_white", "paint_red",
    "cloth_red", "cloth_blue", "cloth_green", "cloth_purple", "cloth_white", "cloth_brown", "cloth_tan",
    "cloth_orange", "cloth_teal", "cloth_maroon", "cloth_woven", "leather", "leather_dark", "rope", "linen",
    "canvas", "beads", "iron", "steel", "brass", "copper", "gold", "silver", "dark_wood", "wood_light",
    # later eras of the folk (procibattle.civ): uniforms, armour, suits, guns and energy
    "cloth_olive", "camo_cloth", "uniform_khaki", "uniform_navy", "uniform_grey", "kevlar", "gunmetal", "rubber",
    "chrome", "carbon", "glass", "screen", "visor", "helmet_glass", "tech_suit", "suit_white", "suit_orange",
    "armour_white", "armour_black", "armour_red", "armour_blue", "panel_tech", "energy_blue", "energy_red",
    "energy_green", "energy_violet",
    # horror worlds: flesh, sinew, veins, biomechanical ribbing, ichor, eyes by the dozen, teeth, tendrils
    "flesh_red", "flesh_pale", "flesh_grey", "flesh_bruise", "sinew", "veined", "biomech_black", "biomech_bone",
    "biomech_oil", "ribbed_tube", "ichor_green", "ichor_violet", "eye_cluster", "eye_milky", "eye_void", "pustule",
    "teeth", "tendril", "void_skin", "spore_cap", "membrane_dark",
    # race ships and orbitals (procibattle.fleet): hull plating, solar panels, lit windows
    "hull_light", "hull_grey", "hull_dark", "solar_panel", "window_lights",
    # cybernetic: grafted skin, boards, optics, plates, muscle and cable
    "cyber_skin", "cyber_skin_dark", "circuit", "optic", "cyber_plate", "synth_muscle", "cable",
    # robotic: painted panels and joints
    "robo_white", "robo_yellow", "robo_red", "robo_blue", "robo_black", "servo",
    # humanoid worlds (procibattle.humanoid): skins, faces (see-through decals), plants, carved stone
    "skin_blue", "skin_teal", "skin_violet", "skin_ash", "skin_jade", "skin_rose", "skin_gold", "skin_slate",
    "skin_freckled", "skin_marked", "face_almond", "face_slit", "face_tri", "face_wide", "face_marked", "face_four",
    "leaf_violet", "leaf_teal", "bark_pale", "petals", "glow_pod", "stone_carved",
    # settlements of the intelligent races (procibattle.settlement): building materials
    "logs", "thatch", "door_plank", "fieldstone", "plaster", "roof_tile", "house_window", "hab_door", "concrete",
    "roof_metal", "ashlar",
    # dinosaurs and companion pets (pettex.py): dinosaur skins and fossil bone, pet furs and feathers, a
    # tortoise's shell, and the bedding, food and toys of pet gear
    "dino_mottle", "dino_stripe", "dino_dusk", "dino_crest", "fossil", "fur_golden", "fur_merle", "fur_calico",
    "fur_chocolate", "fur_points", "fur_silver", "feathers_green", "feathers_yellow", "feathers_blue",
    "feathers_grey", "tortoise_shell", "pet_fleece", "kibble", "sawdust", "carpet_post", "plastic_teal",
    "gravel_tank",
]

ALIEN_COLOURS = {
    "scales_olive": (96, 112, 56), "scales_teal": (40, 120, 116), "scales_ochre": (186, 140, 60),
    "scales_rust": (150, 70, 40), "scales_slate": (84, 92, 104), "scales_violet": (104, 70, 130),
    "scales_sand": (196, 176, 130), "scales_crimson": (150, 30, 44), "banded_green": (74, 120, 60),
    "banded_orange": (206, 120, 46), "banded_blue": (56, 96, 160), "spotted_tan": (190, 156, 106),
    "spotted_grey": (130, 132, 128), "striped_dark": (70, 64, 56), "hide_olive": (104, 108, 70),
    "hide_brown": (112, 84, 62), "hide_ash": (128, 126, 120), "hide_ochre": (170, 128, 76),
    "osteoderm": (140, 126, 100), "belly_cream": (220, 206, 170), "belly_pale": (190, 196, 180),
    "down_red": (186, 60, 40), "down_blue": (60, 100, 170), "down_brown": (120, 90, 60), "quills": (60, 50, 44),
    "feathers": (50, 50, 60), "chitin_green": (40, 110, 70), "chitin_amber": (170, 110, 30),
    "chitin_blue": (40, 70, 140), "chitin_dark": (36, 34, 40), "membrane": (96, 72, 68),
    "membrane_pale": (190, 150, 130), "horn": (170, 150, 120), "claw": (226, 216, 190), "maw": (150, 50, 56),
    "bone": (222, 210, 182), "eye_red": (210, 40, 30), "eye_yellow": (230, 190, 40), "eye_glow": (120, 240, 255),
    "eye_amber": (220, 130, 30), "eye_green": (90, 200, 80), "eye_black": (20, 20, 26),
    "eye_compound": (60, 90, 70), "egg_shell": (226, 220, 196),
    "fern": (70, 130, 56), "frond_dark": (40, 90, 50), "cycad_trunk": (110, 90, 60), "cycad_leaf": (60, 110, 50),
    "treefern_bark": (70, 56, 40), "scale_bark": (96, 100, 70), "needles": (130, 94, 60),
    "horsetail": (110, 140, 70), "giant_leaf": (50, 120, 46), "moss": (86, 118, 50), "lichen": (128, 132, 112),
    "mud": (90, 72, 52), "bark_dark": (62, 50, 40),
    "rock": (120, 116, 110), "rock_grey": (112, 108, 104), "rock_dark": (58, 54, 52), "basalt": (44, 40, 40),
    "metal_ore": (70, 64, 60), "ore_iron": (130, 76, 56), "ore_copper": (60, 150, 130), "ore_gold": (220, 180, 70),
    "amber": (220, 140, 30), "sulfur": (220, 210, 60), "obsidian": (24, 20, 30), "quartz": (226, 226, 236),
    "crystal_glow": (110, 230, 240),
}

ALIEN_COLOURS.update({
    "fur_grey": (128, 124, 118), "fur_black": (40, 36, 34), "fur_white": (226, 222, 212),
    "fur_tawny": (180, 132, 76), "fur_dark": (82, 60, 44), "fur_red": (176, 84, 40), "fur_cream": (226, 204, 160),
    "fur_brown": (120, 82, 50), "fur_sand": (196, 170, 120), "fur_tabby": (170, 120, 70),
    "fur_spotted": (206, 160, 80), "fur_brindle": (130, 92, 56), "fur_patched": (224, 218, 204),
    "paint_black": (34, 34, 38), "paint_white": (222, 222, 216), "paint_red": (170, 40, 34),
    "cloth_red": (150, 30, 36), "cloth_blue": (36, 60, 130), "cloth_green": (50, 100, 56),
    "cloth_purple": (90, 40, 110), "cloth_white": (226, 222, 210), "cloth_brown": (110, 76, 48),
    "cloth_tan": (184, 156, 112), "cloth_orange": (210, 110, 40), "cloth_teal": (40, 140, 140),
    "cloth_maroon": (110, 30, 40), "cloth_woven": (160, 70, 40), "leather": (104, 70, 44),
    "leather_dark": (60, 40, 28), "rope": (176, 150, 104), "linen": (206, 194, 168), "canvas": (150, 142, 108),
    "beads": (60, 150, 160), "iron": (58, 58, 60), "steel": (190, 194, 200), "brass": (196, 160, 82),
    "copper": (184, 104, 64), "gold": (230, 184, 60), "silver": (200, 202, 208), "dark_wood": (70, 46, 30),
    "wood_light": (186, 146, 96),
    "cloth_olive": (92, 98, 52), "camo_cloth": (96, 100, 70), "uniform_khaki": (176, 156, 108),
    "uniform_navy": (40, 48, 78), "uniform_grey": (110, 114, 118), "kevlar": (70, 74, 60), "gunmetal": (58, 60, 64),
    "rubber": (34, 34, 36), "chrome": (196, 200, 206), "carbon": (40, 42, 46), "glass": (90, 140, 180),
    "screen": (40, 200, 190), "visor": (60, 220, 255), "helmet_glass": (60, 90, 120), "tech_suit": (40, 44, 54),
    "suit_white": (222, 224, 226), "suit_orange": (226, 118, 40), "armour_white": (214, 216, 220),
    "armour_black": (44, 46, 52), "armour_red": (160, 40, 40), "armour_blue": (50, 80, 150),
    "panel_tech": (150, 156, 164), "energy_blue": (90, 200, 255), "energy_red": (255, 80, 70),
    "energy_green": (110, 255, 130), "energy_violet": (190, 110, 255),
    "flesh_red": (150, 50, 54), "flesh_pale": (206, 168, 150), "flesh_grey": (130, 118, 116),
    "flesh_bruise": (100, 60, 90), "sinew": (196, 150, 120), "veined": (190, 170, 160), "biomech_black": (36, 36, 42),
    "biomech_bone": (196, 186, 160), "biomech_oil": (44, 40, 52), "ribbed_tube": (70, 66, 74),
    "ichor_green": (150, 255, 90), "ichor_violet": (200, 90, 255), "eye_cluster": (200, 180, 150),
    "eye_milky": (210, 214, 206), "eye_void": (20, 12, 30), "pustule": (200, 190, 90), "teeth": (226, 214, 186),
    "tendril": (70, 60, 76), "void_skin": (26, 22, 34), "spore_cap": (120, 70, 110), "membrane_dark": (60, 40, 50),
    "hull_light": (200, 202, 204), "hull_grey": (130, 134, 140), "hull_dark": (60, 62, 68),
    "solar_panel": (40, 60, 120), "window_lights": (255, 220, 150),
    "cyber_skin": (196, 170, 156), "cyber_skin_dark": (110, 84, 72), "circuit": (40, 110, 70),
    "optic": (255, 60, 50), "cyber_plate": (150, 154, 160), "synth_muscle": (150, 60, 66), "cable": (34, 34, 38),
    "robo_white": (222, 222, 216), "robo_yellow": (232, 182, 40), "robo_red": (196, 56, 44),
    "robo_blue": (52, 96, 170), "robo_black": (44, 46, 52), "servo": (70, 72, 78),
    "skin_blue": (96, 136, 196), "skin_teal": (70, 156, 150), "skin_violet": (140, 110, 176),
    "skin_ash": (190, 192, 196), "skin_jade": (100, 160, 104), "skin_rose": (206, 120, 120),
    "skin_gold": (214, 176, 100), "skin_slate": (92, 100, 116), "skin_freckled": (190, 150, 120),
    "skin_marked": (120, 150, 190), "face_almond": (20, 20, 26), "face_slit": (200, 190, 60),
    "face_tri": (40, 30, 30), "face_wide": (30, 40, 40), "face_marked": (220, 220, 240), "face_four": (30, 26, 30),
    "leaf_violet": (110, 70, 140), "leaf_teal": (50, 140, 130), "bark_pale": (196, 190, 176),
    "petals": (230, 130, 150), "glow_pod": (250, 210, 120), "stone_carved": (150, 140, 124),
    "logs": (128, 92, 60), "thatch": (172, 140, 84), "door_plank": (110, 76, 48), "fieldstone": (140, 134, 122),
    "plaster": (206, 196, 176), "roof_tile": (160, 80, 56), "house_window": (120, 150, 170),
    "hab_door": (120, 126, 132), "concrete": (150, 148, 142), "roof_metal": (120, 126, 130), "ashlar": (156, 150, 140),
    "dino_mottle": (92, 110, 62), "dino_stripe": (168, 136, 84), "dino_dusk": (78, 88, 104),
    "dino_crest": (190, 60, 44), "fossil": (150, 118, 82), "fur_golden": (214, 162, 82), "fur_merle": (130, 136, 146),
    "fur_calico": (224, 214, 196), "fur_chocolate": (92, 58, 40), "fur_points": (214, 196, 166),
    "fur_silver": (176, 178, 182), "feathers_green": (60, 160, 70), "feathers_yellow": (232, 200, 60),
    "feathers_blue": (60, 120, 200), "feathers_grey": (150, 152, 160), "tortoise_shell": (120, 96, 56),
    "pet_fleece": (90, 130, 170), "kibble": (150, 96, 52), "sawdust": (214, 190, 140), "carpet_post": (170, 150, 120),
    "plastic_teal": (40, 160, 160), "gravel_tank": (120, 140, 150),
})
HUMANOID_FACES = ["face_almond", "face_slit", "face_tri", "face_wide", "face_marked", "face_four"]

ALIEN = register_layout(Layout(
    "alien", ALIEN_SLOTS, 16, 16, ALIEN_COLOURS,
    unlit={"eye_glow", "crystal_glow", "screen", "visor", "energy_blue", "energy_red", "energy_green", "energy_violet",
           "ichor_green", "ichor_violet", "window_lights", "optic", "glow_pod"},
    graphic={"banded_green", "banded_orange", "banded_blue", "spotted_tan", "spotted_grey", "striped_dark",
             "eye_compound", "cloth_woven", "beads", "fur_tabby", "fur_spotted", "fur_patched", "camo_cloth",
             "panel_tech", "screen", "eye_cluster", "teeth", "solar_panel", "window_lights",
             "circuit", "optic", "skin_freckled", "skin_marked", "petals", "stone_carved", "dino_stripe",
             "fur_merle", "fur_calico", "tortoise_shell", "pet_fleece", "kibble", "gravel_tank"} | set(HUMANOID_FACES),
    cutout=set(HUMANOID_FACES)))


# --------------------------------------------------------------------------- tabletop: boards, dice, pieces, cards

TABLETOP_COLOURS = {
    "felt_green": (40, 110, 60), "felt_red": (130, 30, 36), "felt_blue": (30, 60, 120), "felt_black": (32, 34, 36),
    "walnut": (100, 66, 40), "maple": (214, 176, 120), "ebony": (36, 30, 28), "ivory": (238, 230, 208),
    "marble_white": (230, 228, 224), "marble_black": (44, 44, 48), "mahogany": (110, 44, 30), "cork": (180, 140, 96),
    "chess_board": (150, 112, 74), "draughts_board": (120, 150, 100), "go_board": (220, 180, 110),
    "track_board": (220, 220, 200), "hex_board": (220, 204, 168),
    "pips_ivory": (236, 230, 214), "pips_red": (190, 36, 40), "numbers_ivory": (236, 230, 214),
    "numbers_blue": (40, 70, 160),
    "plastic_red": (200, 40, 40), "plastic_blue": (40, 90, 200), "plastic_green": (40, 150, 70),
    "plastic_yellow": (236, 196, 40), "plastic_white": (236, 236, 232), "plastic_black": (36, 36, 40),
    "plastic_purple": (120, 60, 170), "plastic_orange": (236, 120, 30),
    "card_face": (240, 236, 226), "card_back": (60, 60, 140), "card_edge": (236, 234, 226),
    "gold": (220, 180, 70), "silver": (196, 198, 204), "brass": (190, 150, 70), "glass": (200, 220, 226),
    "sand": (226, 196, 130),
    "chip_red": (180, 30, 36), "chip_blue": (36, 60, 160), "chip_green": (30, 120, 60), "chip_black": (30, 30, 34),
    "hex_grass": (90, 150, 70), "hex_forest": (40, 96, 50), "hex_hills": (120, 140, 80),
    "hex_mountain": (130, 126, 120), "hex_field": (220, 190, 90), "hex_desert": (226, 200, 140),
    "hex_water": (50, 110, 180), "hex_snow": (236, 240, 244),
    "stone_white": (236, 234, 226), "stone_black": (30, 30, 34), "leather": (110, 60, 36), "paper": (240, 236, 222),
    # instruments (procibattle.kits.instruments)
    "spruce_top": (226, 196, 140), "rosewood": (84, 40, 30), "sunburst": (150, 80, 30), "piano_keys": (236, 232, 220),
    "piano_black": (20, 20, 24), "drum_head": (234, 228, 212), "drum_shell": (160, 30, 40), "cymbal": (200, 160, 80),
    "nickel": (200, 202, 206), "speaker_cloth": (40, 40, 44), "bellows_pleat": (120, 30, 40),
}
TABLETOP_SLOTS = list(TABLETOP_COLOURS)

TABLETOP = register_layout(Layout(
    "tabletop", TABLETOP_SLOTS, 8, 8, TABLETOP_COLOURS,
    graphic={"chess_board", "draughts_board", "go_board", "track_board", "hex_board", "pips_ivory", "pips_red",
             "numbers_ivory", "numbers_blue", "card_face", "card_back", "chip_red", "chip_blue", "chip_green",
             "chip_black", "paper", "piano_keys", "bellows_pleat", "sunburst", "cymbal"}))


# --------------------------------------------------------------------------- coast: sea life, reefs, beaches

# shared with the other atlases (painted the same way)
COAST_SHARED = [
    "metal", "iron", "rust", "glow", "fire", "planks", "dark_wood", "weathered", "oak", "canvas", "rope",
    "cloth_red", "cloth_blue", "stripes_red", "stripes_blue", "crate", "barrel", "sacks", "thatch", "stone",
    "ashlar", "sandstone", "moss_stone", "terracotta", "plaster", "white_paint", "glass", "gold", "bone", "char",
    "rock", "dirt", "grass", "sand", "mud", "water", "gravel", "dry_grass", "reeds", "palm", "palm_trunk", "dune",
    "logs", "log_end",
]

# the coast's own (seatex.py)
COAST_COLOURS = {
    # reefs: corals, sponges, anemones, weed
    "coral_red": (200, 70, 60), "coral_pink": (236, 140, 160), "coral_orange": (236, 140, 60),
    "coral_purple": (130, 70, 150), "coral_yellow": (226, 200, 80), "coral_bleached": (232, 228, 216),
    "brain_coral": (186, 170, 110), "sponge": (220, 170, 60), "anemone": (210, 110, 150), "kelp": (100, 110, 40),
    "seagrass": (70, 130, 70), "seaweed_red": (140, 50, 60),
    # the seabed and the shore
    "seabed": (170, 160, 130), "wet_sand": (170, 150, 110), "pebbles": (140, 136, 128), "barnacle": (150, 146, 136),
    "driftwood": (176, 166, 150), "shell": (236, 222, 200), "pearl": (238, 236, 240), "starfish": (230, 120, 60),
    "crab_shell": (200, 70, 40), "urchin": (60, 40, 70), "sea_foam": (240, 246, 248),
    # fish and sea animals
    "scales_silver": (176, 188, 200), "scales_blue": (60, 110, 180), "scales_gold": (226, 180, 60),
    "scales_green": (90, 140, 90), "scales_red": (200, 70, 60), "clown_stripes": (236, 120, 40),
    "reef_stripes": (230, 210, 60), "fish_belly": (230, 232, 230), "fin": (150, 160, 170), "fish_eye": (30, 30, 34),
    "shark_skin": (110, 124, 136), "ray_skin": (120, 110, 96), "whale_skin": (60, 70, 86),
    "dolphin_skin": (130, 146, 160), "turtle_shell": (110, 100, 60), "turtle_skin": (120, 130, 90),
    "seal_fur": (110, 104, 96), "octopus": (190, 90, 70), "eel_skin": (90, 90, 60), "jelly": (200, 180, 230),
    "jelly_glow": (170, 200, 255),
    # beach things
    "lifebuoy": (226, 60, 50), "lighthouse_paint": (230, 60, 50), "beach_towel": (60, 150, 200),
    "umbrella_stripes": (240, 200, 60), "net": (140, 120, 90),
}
COAST_SLOTS = COAST_SHARED + list(COAST_COLOURS)


def _coast_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in COAST_SHARED and k not in out})
    out.update(COAST_COLOURS)
    return out


COAST = register_layout(Layout(
    "coast", COAST_SLOTS, 8, 16, _coast_colours(),
    unlit={"glow", "fire", "jelly_glow"},
    graphic={"crate", "barrel", "thatch", "logs", "log_end", "stripes_red", "stripes_blue", "ashlar", "brain_coral",
             "starfish", "clown_stripes", "reef_stripes", "fish_eye", "turtle_shell", "lifebuoy",
             "lighthouse_paint", "beach_towel", "umbrella_stripes", "net", "shell"}))


# --------------------------------------------------------------------------- frost: snow, ice and the Norse

FROST_SHARED = [
    "metal", "iron", "rust", "glow", "fire", "planks", "dark_wood", "oak", "logs", "log_end", "weathered", "canvas",
    "rope", "leather", "fur", "cloth_red", "cloth_blue", "crate", "barrel", "sacks", "thatch", "hay", "stone",
    "ashlar", "carved", "moss_stone", "bone", "gold", "char", "bark", "bark_birch", "bark_dark", "pine", "pine_dark",
    "rock", "dirt", "grass", "mud", "water", "gravel", "snow", "ice", "moss", "lichen", "needles", "ash", "dry_grass",
    "reeds", "berries", "trail", "glass",
]

# the frost layout's own (frosttex.py)
FROST_COLOURS = {
    # snow and ice
    "packed_snow": (228, 234, 242), "snow_drift": (240, 244, 250), "slush": (170, 176, 180), "blue_ice": (150, 200, 236),
    "glacier": (182, 214, 236), "icicle": (214, 236, 250), "frost": (220, 232, 240), "frozen_lake": (120, 160, 190),
    "snow_rock": (170, 174, 180), "permafrost": (120, 110, 100), "snow_pine": (70, 100, 80),
    "snow_block": (236, 240, 246), "tundra_scrub": (130, 120, 90),
    # camp hides
    "hide": (150, 116, 84), "fur_rug": (200, 190, 170),
    # the Norse
    "sod": (90, 110, 60), "wattle": (130, 100, 70), "daub": (184, 164, 134), "knotwork": (140, 100, 60),
    "tarred": (52, 42, 36), "smoke_timber": (74, 58, 48), "studded_door": (110, 80, 50), "runestone": (132, 132, 126),
    "shield_red": (190, 50, 40), "shield_blue": (50, 80, 150), "shield_yellow": (220, 180, 60),
    "wool_red": (160, 50, 40), "wool_blue": (60, 80, 130), "wool_natural": (210, 200, 180), "wool_check": (150, 100, 70),
    "sail_stripes": (200, 60, 50), "hearth": (110, 100, 90), "bronze": (180, 130, 60), "fish_dried": (190, 160, 110),
}
FROST_SLOTS = FROST_SHARED + list(FROST_COLOURS)


def _frost_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in FROST_SHARED and k not in out})
    out.update(FROST_COLOURS)
    return out


FROST = register_layout(Layout(
    "frost", FROST_SLOTS, 8, 16, _frost_colours(),
    unlit={"glow", "fire"},
    graphic={"crate", "barrel", "thatch", "logs", "log_end", "ashlar", "knotwork", "studded_door", "runestone",
             "wool_check", "sail_stripes", "snow_block"}))


# --------------------------------------------------------------------------- railway: track, trains and stations

RAILWAY_SHARED = [
    "metal", "gunmetal", "rubber", "glass", "glow", "grille", "concrete", "brick", "plaster", "stone", "planks",
    "window", "door", "hazard", "canvas", "rust", "crate", "drum", "rock", "bark", "leaves", "pine", "grass", "dirt",
    "gravel", "water", "white_paint", "lamp_red", "lamp_amber", "lamp_green", "lamp_white", "roof_metal", "roof_tile",
    "slate", "iron", "brass", "chrome", "copper", "steel", "dark_wood", "oak", "sand", "mud", "sacks", "barrel",
    "logs", "log_end", "rope", "fire", "char", "asphalt", "paving", "kerb", "road_white", "clock", "poster",
    "galvanised", "chainlink", "coal", "paint_black", "paint_red", "paint_yellow", "paint_white", "hedge", "lawn",
    "flowers", "cobble", "ashlar", "weathered", "plate_bolted", "tread_plate", "vent", "louvre", "cable", "leather",
    "container_red", "container_blue", "container_green",
]

# the railway layout's own (railtex.py)
RAILWAY_COLOURS = {
    # the permanent way
    "ballast": (128, 122, 114), "sleeper": (70, 56, 44), "concrete_sleeper": (168, 166, 160), "rail_steel": (190, 192, 196),
    "rail_rust": (120, 76, 50), "cinders": (70, 66, 64), "girder": (90, 104, 96), "tunnel_dark": (20, 18, 18),
    # locomotives
    "loco_green": (30, 90, 50), "loco_red": (150, 30, 30), "loco_maroon": (110, 30, 40), "loco_black": (34, 34, 36),
    "loco_blue": (40, 70, 130), "smokebox": (40, 40, 42), "boiler_lagging": (60, 110, 70), "diesel_yellow": (230, 190, 40),
    "diesel_blue": (40, 90, 160), "diesel_red": (180, 50, 40), "electric_white": (226, 228, 226),
    "electric_red": (200, 40, 50), "steam": (226, 226, 224),
    # carriages and wagons
    "coach_green": (40, 96, 70), "coach_maroon": (120, 40, 44), "coach_cream": (232, 220, 186), "coach_teak": (150, 96, 50),
    "train_window": (60, 80, 96), "moquette": (110, 50, 70), "freight_brown": (120, 70, 44), "freight_red": (150, 60, 40),
    "freight_grey": (130, 132, 130), "tank_black": (40, 40, 42), "tank_silver": (190, 194, 196),
    # stations and signals
    "platform_paving": (176, 170, 160), "platform_edge": (220, 200, 80), "name_board": (236, 236, 230),
    "timetable": (240, 236, 220), "canopy_valance": (120, 70, 40), "signal_arm": (200, 40, 40),
    "crossing_boom": (220, 60, 50), "crossbuck": (240, 240, 236),
}
RAILWAY_SLOTS = RAILWAY_SHARED + list(RAILWAY_COLOURS)


def _railway_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in RAILWAY_SHARED and k not in out})
    out.update(RAILWAY_COLOURS)
    return out


RAILWAY = register_layout(Layout(
    "railway", RAILWAY_SLOTS, 8, 16, _railway_colours(),
    unlit={"glow", "fire", "lamp_red", "lamp_amber", "lamp_green", "lamp_white"},
    graphic={"crate", "barrel", "logs", "log_end", "clock", "poster", "timetable", "name_board", "signal_arm",
             "crossing_boom", "crossbuck", "platform_edge", "canopy_valance", "container_red", "container_blue",
             "container_green", "brick", "ashlar"}))


# --------------------------------------------------------------------------- jungle: rainforest, ruins and swamp

JUNGLE_SHARED = [
    "metal", "iron", "rust", "glow", "fire", "planks", "dark_wood", "oak", "logs", "log_end", "weathered", "canvas",
    "rope", "leather", "cloth_red", "cloth_blue", "crate", "barrel", "sacks", "thatch", "hay", "stone", "ashlar",
    "carved", "moss_stone", "sandstone", "terracotta", "obsidian", "bone", "gold", "char", "bark", "bark_dark",
    "bark_red", "leaves", "leaves_dark", "leaves_light", "willow", "palm_trunk", "rock", "dirt", "grass", "sand",
    "mud", "water", "gravel", "moss", "fern", "lichen", "reeds", "lily_pad", "berries", "trail", "forest_floor",
    "mushroom_red", "mushroom_brown", "fungus", "flowers", "bloom", "twigs", "rug", "copper", "brass", "glass",
    "drum", "galvanised", "paint_red", "paint_yellow", "paint_black", "paint_white", "turtle_shell", "turtle_skin",
    "fish_eye",
]

# the jungle layout's own (jungletex.py)
JUNGLE_COLOURS = {
    # rainforest trees and plants
    "kapok_bark": (150, 146, 130), "strangler": (120, 104, 84), "liana": (96, 84, 56), "jungle_leaf": (30, 96, 46),
    "monstera": (36, 110, 50), "banana_leaf": (110, 170, 60), "palm_frond": (70, 130, 50), "heliconia": (210, 50, 40),
    "bromeliad": (200, 60, 90), "orchid": (200, 120, 200), "bamboo": (120, 160, 60), "bamboo_dry": (190, 170, 100),
    "tree_fern": (60, 120, 50), "cycad": (50, 100, 50), "pitcher": (120, 140, 50), "rafflesia": (160, 40, 30),
    "fruit": (230, 170, 40),
    # jungle ground and ruins
    "jungle_floor": (70, 56, 36), "leaf_litter": (120, 80, 44), "laterite": (160, 80, 50), "river_mud": (100, 84, 60),
    "temple_stone": (130, 128, 112), "temple_carved": (120, 118, 100), "temple_moss": (90, 110, 70), "jade": (60, 150, 110),
    # camp
    "hammock": (190, 160, 110), "mosquito_net": (220, 222, 210),
    # swamp
    "cypress_bark": (120, 96, 80), "spanish_moss": (140, 150, 126), "mangrove_bark": (96, 80, 66),
    "swamp_water": (60, 70, 44), "duckweed": (84, 122, 42), "peat": (56, 40, 30), "bog": (80, 70, 50),
    "sawgrass": (150, 150, 80), "cattail": (110, 70, 40), "hyacinth": (150, 110, 200), "algae": (90, 120, 50),
    "shelf_fungus": (200, 160, 100), "rotten_wood": (90, 76, 60), "shack_boards": (140, 130, 116),
    "corrugated_rust": (140, 90, 60), "wisp": (170, 240, 230),
    # small animals
    "snake_green": (70, 140, 60), "snake_banded": (200, 60, 40), "frog_green": (90, 170, 60),
    "frog_poison": (40, 120, 220), "dragonfly_wing": (190, 220, 230), "butterfly_wing": (60, 120, 220),
}
JUNGLE_SLOTS = JUNGLE_SHARED + list(JUNGLE_COLOURS)


def _jungle_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in JUNGLE_SHARED and k not in out})
    out.update(JUNGLE_COLOURS)
    return out


JUNGLE = register_layout(Layout(
    "jungle", JUNGLE_SLOTS, 8, 16, _jungle_colours(),
    unlit={"glow", "fire", "wisp"},
    graphic={"crate", "barrel", "thatch", "logs", "log_end", "ashlar", "carved", "temple_carved", "rug",
             "heliconia", "bromeliad", "orchid", "rafflesia", "snake_banded", "frog_poison", "butterfly_wing",
             "hyacinth", "shelf_fungus", "bamboo", "corrugated_rust"}))


# --------------------------------------------------------------------------- upland: grassland, savanna and mountains

UPLAND_SHARED = [
    "rock", "stone", "gravel", "dirt", "grass", "sand", "mud", "water", "moss", "lichen", "snow", "ice", "planks",
    "logs", "log_end", "oak", "dark_wood", "weathered", "thatch", "hay", "rope", "canvas", "leather", "cloth_red",
    "cloth_blue", "iron", "metal", "rust", "galvanised", "crate", "barrel", "sacks", "bark", "bark_dark", "leaves",
    "leaves_dark", "leaves_light", "pine_dark", "needles", "flowers", "bloom", "twigs", "dry_grass", "cracked_earth",
    "trail", "bone", "char", "fire", "glow", "paint_black", "paint_white", "paint_red", "paint_yellow", "glass",
    "ashlar", "brass",
    # what the beast rigs are made of
    "fur_grey", "fur_black", "fur_white", "fur_tawny", "fur_dark", "fur_sand", "fur_brown", "fur_cream",
    "fur_spotted", "hide", "hide_grey", "horn", "claw", "maw", "membrane", "eye_yellow", "eye_red", "feathers",
]

# the upland layout's own (uplandtex.py)
UPLAND_COLOURS = {
    # grassland and savanna
    "savanna_grass": (196, 168, 96), "prairie_grass": (150, 160, 80), "red_earth": (164, 90, 56),
    "termite_clay": (178, 110, 70), "acacia_bark": (110, 96, 78), "acacia_leaf": (96, 128, 56),
    "baobab_bark": (150, 130, 112), "euphorbia": (80, 120, 70), "thorn_scrub": (120, 104, 70),
    "seed_heads": (210, 190, 130), "wildflower_mix": (140, 150, 70), "aloe": (110, 140, 100),
    "thistle": (150, 110, 170), "waterhole": (84, 86, 62), "daub": (196, 160, 120), "kraal_thorn": (110, 90, 66),
    # grassland animals
    "coat_zebra": (230, 228, 220), "coat_giraffe": (210, 170, 110), "coat_wildebeest": (100, 96, 92),
    "coat_antelope": (190, 130, 76), "hide_elephant": (130, 126, 120), "coat_bison": (86, 60, 40),
    "mane_lion": (150, 96, 50), "coat_hyena": (170, 150, 110),
    # mountains
    "granite": (150, 148, 144), "granite_dark": (96, 96, 98), "limestone": (196, 190, 176), "strata": (150, 136, 120),
    "scree": (134, 130, 124), "slate": (84, 88, 96), "alpine_turf": (100, 130, 66), "firn": (226, 232, 238),
    "glacier": (170, 210, 230), "pine_bark": (110, 76, 56), "larch_needles": (150, 160, 60), "juniper": (60, 90, 70),
    "alpine_flowers": (110, 140, 70), "gentian": (40, 70, 200), "star_flower": (230, 230, 220),
    "heather": (150, 80, 130), "cushion_plant": (200, 120, 160), "tussock": (170, 160, 100),
    "shingles": (120, 96, 72), "hut_timber": (90, 70, 54), "drystone": (140, 136, 128),
    "trail_marker": (200, 60, 50),
    # mountain animals
    "coat_goat": (230, 226, 214), "coat_yak": (60, 46, 38), "coat_ibex": (150, 120, 86),
    "coat_marmot": (150, 116, 80), "coat_snow_leopard": (200, 200, 196), "feather_eagle": (90, 64, 44),
}
UPLAND_SLOTS = UPLAND_SHARED + list(UPLAND_COLOURS)


def _upland_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in UPLAND_SHARED and k not in out})
    out.update(UPLAND_COLOURS)
    return out


UPLAND = register_layout(Layout(
    "upland", UPLAND_SLOTS, 8, 16, _upland_colours(),
    unlit={"glow", "fire"},
    graphic={"crate", "barrel", "thatch", "logs", "log_end", "ashlar", "coat_zebra", "coat_giraffe", "coat_hyena",
             "coat_snow_leopard", "gentian", "thistle", "star_flower", "trail_marker", "shingles", "drystone"}))


# --------------------------------------------------------------------------- ember (volcanic, step-pyramid city)

# shared with the other layouts (painted the same way)
EMBER_SHARED = [
    "rock", "stone", "gravel", "dirt", "grass", "sand", "mud", "water", "moss", "lichen", "planks", "logs",
    "log_end", "dark_wood", "weathered", "thatch", "rope", "canvas", "leather", "cloth_red", "cloth_white",
    "cloth_yellow", "cloth_teal", "iron", "metal", "rust", "galvanised", "concrete", "crate", "barrel", "sacks",
    "bark", "bark_dark", "leaves", "leaves_dark", "leaves_light", "palm_frond", "palm_trunk", "twigs", "dry_grass",
    "bone", "char", "fire", "glow", "paint_black", "paint_white", "paint_red", "paint_yellow", "glass", "brass",
    "gold_leaf", "jade", "lava", "lava_crust", "ash", "ash_cloud", "steam", "obsidian", "basalt", "sulfur",
    "temple_stone", "temple_moss", "temple_carved", "limestone_blocks", "ochre_plaster", "adobe", "terracotta",
    "clay", "feathers", "wool_red", "cloth_woven", "fieldstone", "flagstone", "reeds",
]

# the ember layout's own (embertex.py)
EMBER_COLOURS = {
    # volcanic
    "magma": (240, 120, 30), "pahoehoe": (58, 54, 58), "aa_lava": (70, 60, 58), "scoria": (130, 60, 46),
    "pumice": (196, 190, 176), "tuff": (190, 176, 150), "cinder": (44, 40, 40), "sulfur_crust": (226, 210, 70),
    "fumarole_clay": (226, 214, 190), "hot_spring": (110, 190, 196), "sinter": (220, 206, 176),
    "charred_wood": (40, 34, 32), "fireweed": (210, 70, 150), "ash_grass": (110, 120, 96),
    "silver_rosette": (176, 186, 184), "pioneer_fern": (90, 150, 70), "hazard_stripe": (230, 190, 40),
    "steel_grate": (120, 122, 126), "observatory_white": (226, 228, 230),
    # the step-pyramid city
    "stucco_red": (170, 54, 40), "stucco_white": (228, 222, 206), "stucco_teal": (60, 140, 130),
    "stucco_ochre": (200, 150, 70), "step_fret": (160, 60, 44), "serpent_scales": (80, 130, 90),
    "plaza_plaster": (216, 204, 180), "causeway": (222, 216, 200), "stair_stone": (190, 180, 160),
    "roof_comb": (200, 190, 170), "maize_leaf": (100, 150, 60), "milpa_soil": (90, 66, 48),
    "cacao_pod": (196, 90, 40), "ceiba_bark": (130, 140, 120), "squash": (226, 130, 40),
    "agave_leaf": (100, 140, 130), "quetzal_feather": (30, 140, 90), "woven_mat": (190, 160, 110),
    "pottery_painted": (160, 80, 50), "maize_cob": (230, 190, 60),
}
EMBER_SLOTS = EMBER_SHARED + list(EMBER_COLOURS)


def _ember_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in EMBER_SHARED and k not in out})
    out.update(EMBER_COLOURS)
    return out


EMBER = register_layout(Layout(
    "ember", EMBER_SLOTS, 8, 16, _ember_colours(),
    unlit={"glow", "fire", "lava", "magma"},
    graphic={"crate", "barrel", "thatch", "logs", "log_end", "hazard_stripe", "steel_grate", "step_fret",
             "serpent_scales", "roof_comb", "woven_mat", "pottery_painted", "temple_carved"}))


# --------------------------------------------------------------------------- caves

# shared with the other layouts (painted the same way)
CAVE_SHARED = [
    "metal", "iron", "rust", "glow", "fire", "brass", "gold", "silver", "copper", "steel", "stone", "rock",
    "rubble", "dirt", "mud", "gravel", "sand", "water", "ice", "planks", "dark_wood", "oak", "logs", "log_end",
    "weathered", "rope", "leather", "canvas", "cloth_red", "cloth_blue", "crate", "barrel", "sacks", "bone",
    "crystal", "ore", "gem_red", "gem_blue", "gem_green", "coin", "gold_pile", "moss", "lichen", "fungus",
    "mushroom_red", "mushroom_brown", "glowshroom", "cave_wall", "cave_floor", "mine_wall", "wet_stone", "lava",
    "lava_crust", "cobweb", "char", "ash", "obsidian", "candle_wax", "glass", "slime", "paint_red", "paint_yellow",
    "paint_black", "galvanised", "parchment", "hay", "basalt", "slate", "marble", "sleeper", "rail_rust",
    "rail_steel", "coal", "limestone", "quartz", "salt", "sulfur", "blue_ice", "permafrost", "crystal_glow",
    "bio_glow", "skin_pale", "chitin_black", "pearl", "fish_eye",
]

# the cave layout's own (cavetex.py)
CAVE_COLOURS = {
    # rock and dripstone
    "flowstone": (196, 150, 104), "dripstone": (176, 150, 120), "calcite": (226, 220, 206), "shale": (70, 70, 74),
    "cave_mud": (84, 66, 50), "guano": (120, 110, 96), "cave_sand": (170, 150, 120), "rimstone": (210, 196, 170),
    "cave_paint": (150, 120, 96), "chalk_mark": (110, 104, 98),
    # water and fire
    "cave_lake": (24, 70, 84), "cave_pool": (60, 150, 160), "waterfall": (200, 220, 226), "magma": (255, 150, 40),
    # glowing life (unlit)
    "glowcap_green": (130, 240, 110), "glowcap_violet": (190, 120, 250), "glow_moss": (90, 210, 170),
    "glowworm": (120, 200, 255),
    # crystals and ore
    "amethyst": (140, 80, 190), "citrine": (230, 180, 60), "geode_rind": (130, 120, 108), "vein_iron": (110, 80, 66),
    "vein_copper": (90, 130, 110), "vein_gold": (120, 104, 80), "vein_silver": (110, 110, 116),
    # mines
    "mine_timber": (120, 90, 60), "dynamite": (180, 40, 30),
    # cave animals
    "olm_skin": (230, 196, 190), "cavefish": (220, 214, 206), "cricket": (150, 120, 84), "spider_cave": (70, 56, 44),
    "crayfish": (200, 180, 170),
}
CAVE_SLOTS = CAVE_SHARED + list(CAVE_COLOURS)


def _cave_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in CAVE_SHARED and k not in out})
    out.update(CAVE_COLOURS)
    return out


CAVE = register_layout(Layout(
    "cave", CAVE_SLOTS, 8, 16, _cave_colours(),
    unlit={"glow", "fire", "lava", "magma", "glowshroom", "crystal_glow", "bio_glow", "glowcap_green",
           "glowcap_violet", "glow_moss", "glowworm"},
    graphic={"crate", "barrel", "logs", "log_end", "sleeper", "cave_paint", "chalk_mark", "dynamite", "amethyst",
             "citrine", "vein_iron", "vein_copper", "vein_gold", "vein_silver", "rimstone", "spider_cave"}))


# --------------------------------------------------------------------------- salvage (the wasteland and steampunk kits)

SALVAGE_SHARED = [
    "metal", "iron", "rust", "rust_dust", "glow", "fire", "brass", "gold", "silver", "copper", "steel", "gunmetal",
    "chrome", "glass", "broken_glass", "planks", "weathered", "shack_boards", "corrugated_rust", "galvanised", "rope",
    "leather", "leather_dark", "canvas", "sandbag", "tyre", "rubber", "concrete", "rebar", "chainlink",
    "cracked_earth", "desert", "dirt", "sand", "gravel", "rubble", "asphalt", "crate", "barrel", "drum", "bone", "char",
    "ash", "coal", "steam", "hazard", "paint_red", "paint_yellow", "paint_black", "paint_white", "grille", "lamp_amber",
    "lamp_red", "lamp_white", "dark_wood", "oak", "mahogany", "brick", "cobble", "slate", "plaster", "window_old",
    "clock", "stained_glass", "boiler_lagging", "smokebox", "pipe_run", "plate_bolted", "girder", "grate",
    "tread_plate", "oil", "cloth_red", "cloth_brown", "cloth_tan", "sacks", "road_white", "road_yellow", "stone",
    "porthole", "envelope",
]

# the salvage layout's own (salvagetex.py)
SALVAGE_COLOURS = {
    # scrap and wrecks
    "scrap_panel": (128, 104, 86), "wreck_red": (140, 70, 56), "wreck_blue": (84, 104, 122),
    "wreck_cream": (186, 170, 140), "wreck_green": (96, 112, 84), "rust_flake": (130, 66, 34),
    "barbed_wire": (90, 86, 82), "bullet_plate": (110, 110, 106), "bunker_door": (92, 98, 84),
    "duct_tape": (150, 150, 146),
    # wasteland ground and growth
    "wasteland": (168, 140, 104), "dust_drift": (196, 172, 132), "scorched_earth": (70, 60, 52),
    "cracked_road": (78, 78, 76), "dead_grass": (160, 140, 92), "dead_wood": (128, 116, 102),
    # radiation (unlit)
    "rad_glow": (150, 255, 80), "rad_sludge": (110, 200, 60),
    # signs and cloth
    "rad_barrel": (214, 180, 40), "warning_skull": (200, 190, 170), "scrawled_sign": (170, 150, 120),
    "tattered_cloth": (140, 120, 96), "patched_tarp": (90, 110, 120), "mutant_hide": (170, 130, 120),
    # steampunk metal and machines
    "brass_plate": (200, 160, 80), "copper_patina": (100, 170, 140), "gear_brass": (190, 150, 70),
    "gauge_face": (230, 220, 196), "boiler_iron": (52, 50, 50), "cast_iron": (64, 62, 64),
    "brass_grille": (170, 136, 66), "copper_coil": (184, 110, 70), "clock_dial": (226, 214, 186),
    # airships
    "envelope_tan": (200, 180, 140), "envelope_red": (150, 60, 50), "propeller_wood": (150, 100, 60),
    # parlours and workshops
    "leather_quilt": (110, 50, 40), "velvet": (120, 30, 40), "damask": (90, 60, 70), "soot_brick": (100, 70, 60),
    "blueprint": (40, 80, 150),
    # steam and sparks (unlit)
    "furnace_glow": (255, 130, 40), "aether_glow": (100, 240, 220), "tesla_arc": (190, 160, 255),
}
SALVAGE_NATURE = ["grass", "leaves", "water"]   # for what grows round a town built into this atlas (region.LAYOUTS)
SALVAGE_SLOTS = SALVAGE_SHARED + list(SALVAGE_COLOURS) + SALVAGE_NATURE


def _salvage_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in SALVAGE_SHARED + SALVAGE_NATURE and k not in out})
    out.update(SALVAGE_COLOURS)
    return out


SALVAGE = register_layout(Layout(
    "salvage", SALVAGE_SLOTS, 8, 16, _salvage_colours(),
    unlit={"glow", "fire", "steam", "lamp_amber", "lamp_red", "lamp_white", "rad_glow", "rad_sludge", "furnace_glow",
           "aether_glow", "tesla_arc"},
    graphic={"crate", "barrel", "hazard", "clock", "stained_glass", "porthole", "road_white", "road_yellow",
             "window_old", "rad_barrel", "warning_skull", "scrawled_sign", "bunker_door", "gauge_face", "gear_brass",
             "clock_dial", "blueprint", "damask"},
    cutout={"chainlink", "broken_glass", "barbed_wire"}))


# --------------------------------------------------------------------------- heritage (classical and gothic kits)

HERITAGE_SHARED = [
    "stone", "marble", "marble_white", "marble_black", "alabaster", "terracotta", "frieze", "sandstone",
    "limestone_blocks", "ashlar", "flagstone", "cobble", "brick", "plaster", "roof_tile", "gold", "gold_leaf",
    "bronze", "iron", "rust", "iron_bars", "oak", "dark_wood", "planks", "weathered", "hull_planks", "sailcloth",
    "rope", "canvas", "cloth_red", "cloth_purple", "cloth_white", "linen", "fire", "glow", "lamp_amber", "candle_wax",
    "bone", "grass", "dirt", "mud", "gravel", "moss", "moss_stone", "lichen", "leaves", "leaves_dark",
    "leaves_autumn", "bark", "bark_dark", "water", "stained_glass", "church_window", "crypt_wall", "coffin_paint",
    "cobweb", "slate", "wood_shingle", "soil", "sand", "rubble", "copper_patina", "damask", "velvet", "dead_grass",
    "dead_wood", "parquet", "tapestry", "rug", "book_red", "book_brown", "book_blue", "feathers", "glass", "wisp",
    "ecto", "char", "ash", "steam", "crate", "barrel", "sacks", "wool", "fur_rug", "hay",
]

HERITAGE_COLOURS = {
    # classical
    "travertine": (226, 214, 190), "mosaic": (190, 160, 120), "fresco": (200, 90, 70),
    "inscription": (220, 212, 196), "pottery_figure": (200, 110, 60), "laurel": (70, 100, 50),
    "olive_leaf": (120, 135, 95), "olive_bark": (110, 100, 85), "stone_pine": (60, 85, 45),
    "arena_sand": (214, 190, 140), "galley_paint": (40, 60, 90), "porphyry": (110, 40, 60),
    "grape_vine": (80, 110, 50), "bronze_shield": (180, 130, 60),
    # gothic
    "gravestone": (130, 130, 128), "grave_soil": (70, 55, 45), "wrought_iron": (40, 40, 44),
    "lancet_window": (70, 80, 120), "window_glow": (250, 200, 110), "ivy": (50, 80, 40),
    "rotted_shingle": (70, 65, 60), "manor_siding": (75, 70, 80), "ghost_glow": (170, 240, 220),
    "jack_lantern": (255, 190, 60), "pumpkin": (225, 120, 30), "portrait": (60, 45, 35),
    "cemetery_grass": (70, 90, 55),
}

HERITAGE_SLOTS = HERITAGE_SHARED + list(HERITAGE_COLOURS)


def _heritage_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in HERITAGE_SHARED and k not in out})
    out.update(HERITAGE_COLOURS)
    return out


HERITAGE = register_layout(Layout(
    "heritage", HERITAGE_SLOTS, 8, 16, _heritage_colours(),
    unlit={"fire", "glow", "lamp_amber", "stained_glass", "steam", "wisp", "ecto", "window_glow", "ghost_glow",
           "jack_lantern"},
    graphic={"ashlar", "barrel", "book_blue", "book_brown", "book_red", "brick", "church_window", "coffin_paint",
             "crate", "crypt_wall", "damask", "feathers", "flagstone", "frieze", "hull_planks", "limestone_blocks",
             "moss_stone", "parquet", "roof_tile", "rope", "rug", "sailcloth", "slate", "stained_glass", "tapestry",
             "weathered", "wood_shingle", "mosaic", "fresco", "inscription", "pottery_figure", "galley_paint",
             "bronze_shield", "lancet_window", "window_glow", "jack_lantern", "portrait", "gravestone"},
    cutout={"cobweb", "iron_bars"}))


# --------------------------------------------------------------------------- pennant (age of sail and carnival kits)

PENNANT_SHARED = [
    "hull_planks", "hull_black", "hull_red", "hull_navy", "hull_white", "deck", "deck_teak", "sailcloth", "tarred",
    "rope", "net", "canvas", "brass", "copper", "iron", "gunmetal", "gold", "trim_gold", "oak", "dark_wood", "planks",
    "driftwood", "weathered", "wood_light", "barrel", "crate", "sacks", "sand", "wet_sand", "beach_sand", "water",
    "palm_trunk", "palm_frond", "grass", "dry_grass", "cobble", "brick", "flagstone", "slate", "thatch",
    "white_paint", "paint_red", "paint_yellow", "paint_blue", "paint_green", "paint_black", "lighthouse_paint",
    "shell", "starfish", "crab_shell", "stone", "glass", "lamp_amber", "lamp_white", "lamp_red", "fire", "glow",
    "steam", "gold_pile", "cloth_red", "cloth_white", "cloth_blue", "cloth_black", "cloth_yellow", "cloth_purple",
    "stripes_red", "stripes_blue", "umbrella_stripes", "clown_stripes", "neon_pink", "neon_yellow", "neon_cyan",
    "mirror", "velvet", "chrome", "rubber", "gravel", "dirt", "mud", "plaster", "roof_tile", "wood_shingle",
    "leather", "bone", "rust", "hay", "tyre", "seagrass", "sea_chart",
]

PENNANT_COLOURS = {
    # age of sail
    "gunport_row": (28, 26, 24), "copper_sheathing": (180, 110, 60), "sail_patched": (226, 214, 186),
    "black_flag": (22, 22, 24), "ensign": (30, 120, 120), "signal_flags": (200, 40, 40),
    "tavern_sign": (40, 70, 120), "pitch": (26, 22, 20), "coconut": (110, 75, 45), "fort_stone": (176, 166, 144),
    "gilded_carving": (196, 156, 60), "stern_windows": (60, 80, 110), "powder_keg": (70, 50, 36),
    # carnival
    "big_top": (196, 40, 40), "circus_star": (28, 36, 90), "carousel_paint": (240, 234, 214),
    "bulb_string": (255, 220, 150), "marquee_lights": (170, 30, 40), "ticket_sign": (245, 205, 60),
    "popcorn": (248, 238, 200), "candy_floss": (248, 170, 210), "toffee_apple": (170, 30, 30),
    "sawdust": (200, 160, 100), "midway_paint": (170, 130, 90), "prize_plush": (200, 170, 220),
    "booth_sign": (240, 230, 200), "ferris_paint": (100, 180, 210), "fortune_glow": (140, 80, 200),
    "painted_backdrop": (250, 180, 110), "checker": (30, 30, 32), "confetti": (248, 246, 240),
    "bunting": (220, 50, 60), "harlequin": (200, 40, 50), "target": (200, 40, 40), "candy_stripe": (210, 40, 50),
}

PENNANT_SLOTS = PENNANT_SHARED + list(PENNANT_COLOURS)


def _pennant_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in PENNANT_SHARED and k not in out})
    out.update(PENNANT_COLOURS)
    return out


PENNANT = register_layout(Layout(
    "pennant", PENNANT_SLOTS, 8, 16, _pennant_colours(),
    unlit={"fire", "glow", "lamp_amber", "lamp_red", "lamp_white", "neon_cyan", "neon_pink", "neon_yellow", "steam",
           "bulb_string", "marquee_lights", "fortune_glow"},
    graphic={"barrel", "brick", "clown_stripes", "crate", "deck_teak", "flagstone", "gold_pile", "hull_planks",
             "lighthouse_paint", "net", "palm_trunk", "roof_tile", "rope", "sailcloth", "shell", "slate", "starfish",
             "stripes_blue", "stripes_red", "thatch", "trim_gold", "tyre", "umbrella_stripes", "weathered",
             "wood_shingle", "gunport_row", "black_flag", "ensign", "signal_flags", "sea_chart", "tavern_sign",
             "stern_windows", "powder_keg", "big_top", "circus_star", "carousel_paint", "bulb_string", "marquee_lights",
             "ticket_sign", "booth_sign", "painted_backdrop", "checker", "bunting", "harlequin", "target",
             "candy_stripe", "midway_paint"},
    cutout={"bunting"}))


# --------------------------------------------------------------------------- arcade (tower defence and shoot-em-up kits)

ARCADE_SHARED = [
    "metal", "steel", "gunmetal", "chrome", "brass", "copper", "iron", "rust", "concrete", "stone", "brick", "planks",
    "oak", "dark_wood", "grass", "dirt", "gravel", "sand", "water", "lava", "ash", "snow", "ice", "glass",
    "lamp_amber", "lamp_red", "lamp_white", "neon_cyan", "neon_pink", "neon_yellow", "glow", "fire", "steam", "hazard",
    "rubber", "white_paint", "paint_red", "paint_blue", "paint_green", "paint_yellow", "paint_black", "bone",
    "crystal", "marble", "gold", "gold_pile", "canvas", "thatch", "roof_tile", "cobble", "flagstone", "moss", "rock",
    "basalt", "magma", "sandstone", "dry_grass", "asphalt", "roof_tar", "circuit", "panel_tech", "panel_dark",
    "panel_light", "plate_bolted", "tread_plate", "hull_plate", "hull_plate_dark", "energy_blue", "energy_green",
    "energy_red", "energy_violet", "thruster", "engine_glow", "armour_red", "armour_blue", "rune_glow", "magic_blue",
    "magic_purple", "frost", "tesla_arc", "copper_coil", "cable", "grate", "banner_blue", "banner_red", "solar_panel",
    "screen", "star_white", "cloth_red", "cloth_blue", "visor", "leaves",
]

ARCADE_COLOURS = {
    # tower defence
    "td_path": (170, 140, 100), "build_pad": (150, 146, 136), "spawn_swirl": (150, 60, 200),
    "range_ring": (120, 220, 255), "crystal_core": (90, 200, 255), "upgrade_star": (240, 200, 60),
    "arcane_stone": (70, 66, 96),
    # shoot-em-up
    "hull_hero": (226, 232, 240), "hull_foe": (170, 40, 46), "hull_boss": (96, 60, 130), "cockpit": (40, 90, 140),
    "shot_yellow": (255, 230, 90), "shot_pink": (255, 90, 190), "laser_cyan": (110, 240, 255),
    "plasma_green": (120, 255, 120), "missile_body": (230, 230, 226), "explosion": (255, 160, 40),
    "power_weapon": (220, 60, 50), "power_shield": (60, 140, 230), "power_speed": (60, 200, 90),
    "power_bomb": (240, 180, 40), "power_life": (240, 90, 140), "score_gem": (140, 255, 230),
    "ocean_deep": (24, 70, 120), "canopy_top": (50, 110, 50), "rooftops": (120, 110, 104),
    "station_deck": (110, 116, 126), "starfield": (8, 8, 20), "nebula": (60, 30, 90), "asteroid": (96, 88, 80),
    "boss_eye": (255, 60, 60),
}

ARCADE_SLOTS = ARCADE_SHARED + list(ARCADE_COLOURS)


def _arcade_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in ARCADE_SHARED and k not in out})
    out.update(ARCADE_COLOURS)
    return out


ARCADE = register_layout(Layout(
    "arcade", ARCADE_SLOTS, 8, 16, _arcade_colours(),
    unlit={"fire", "glow", "lamp_amber", "lamp_red", "lamp_white", "neon_cyan", "neon_pink", "neon_yellow", "steam",
           "lava", "magma", "energy_blue", "energy_green", "energy_red", "energy_violet", "engine_glow", "thruster",
           "rune_glow", "tesla_arc", "spawn_swirl", "crystal_core", "shot_yellow", "shot_pink",
           "laser_cyan", "plasma_green", "explosion", "score_gem", "starfield", "nebula", "boss_eye"},
    graphic={"brick", "circuit", "hazard", "panel_tech", "plate_bolted", "tread_plate", "hull_plate", "grate",
             "banner_blue", "banner_red", "solar_panel", "screen", "roof_tile", "build_pad", "range_ring",
             "upgrade_star", "hull_hero", "hull_foe", "hull_boss", "missile_body", "power_weapon", "power_shield",
             "power_speed", "power_bomb", "power_life", "rooftops", "station_deck"},
    cutout={"range_ring"}))


# --------------------------------------------------------------------------- front (the warfront kit)

FRONT_COLOURS = {
    # the Meridian Compact
    "fr_plate": (196, 186, 166), "fr_steel": (112, 120, 128), "fr_dark": (54, 58, 66), "fr_track": (66, 62, 58),
    "fr_vent": (70, 74, 80), "fr_glass": (62, 132, 156), "fr_lamp": (255, 196, 96), "fr_flame": (255, 130, 40),
    "fr_pad": (138, 136, 130), "fr_hatch": (122, 118, 110), "fr_stripe": (150, 126, 52), "fr_scorch": (46, 40, 38),
    # the skarn
    "sk_hide": (112, 86, 62), "sk_shell": (104, 74, 48), "sk_bone": (222, 206, 170), "sk_flesh": (164, 74, 70),
    "sk_vein": (58, 50, 48), "sk_sac": (76, 220, 176), "sk_membrane": (182, 116, 88), "sk_eye": (255, 214, 70),
    "sk_root": (78, 62, 50),
    # the lattice
    "la_pale": (232, 230, 236), "la_stone": (52, 46, 68), "la_rose": (204, 142, 130), "la_light": (190, 130, 255),
    "la_core": (176, 96, 255), "la_facet": (150, 116, 206),
    # what's in the ground
    "ore_plain": (84, 190, 222), "ore_rich": (240, 190, 84), "ore_rock": (104, 96, 90), "ore_gas": (150, 240, 110),
    # in the side's colour
    "team_plate": (40, 92, 214), "team_hide": (40, 92, 214), "team_enamel": (40, 92, 214), "team_light": (99, 137, 226),
}

FRONT = register_layout(Layout(
    "front", list(FRONT_COLOURS), 8, 8, FRONT_COLOURS,
    unlit={"ore_plain", "ore_rich", "fr_lamp", "fr_flame", "sk_sac", "sk_eye", "la_light", "la_core", "ore_gas", "team_light"},
    graphic={"fr_plate", "fr_steel", "fr_track", "fr_vent", "fr_glass", "fr_pad", "fr_hatch", "fr_stripe", "sk_shell",
             "la_facet", "team_plate"}))


# --------------------------------------------------------------------------- leisure (fishing and golf kits)

LEISURE_SHARED = [
    "water", "reeds", "lily_pad", "mud", "sand", "wet_sand", "grass", "dry_grass", "moss", "rock", "pebbles", "gravel",
    "dirt", "planks", "dark_wood", "oak", "weathered", "driftwood", "logs", "bark", "bark_birch", "leaves",
    "pine", "pine_dark", "rope", "net", "canvas", "rubber", "cork", "brass", "steel", "chrome", "gunmetal",
    "metal", "iron", "rust", "gold", "white_paint", "paint_red", "paint_blue", "paint_green", "paint_yellow",
    "paint_black", "hull_white", "hull_red", "hull_green", "leather", "glass", "lamp_amber", "glow",
    "fire", "flagstone", "brick", "stone", "plaster", "roof_tile", "thatch", "shingle", "wood_shingle", "siding",
    "siding_blue", "siding_cream", "awning_green", "house_window", "front_door", "ice", "snow", "frozen_lake",
    "fish_eye", "fin", "fish_belly", "scales_silver", "scales_blue", "scales_gold", "scales_green", "scales_red",
    "crate", "barrel", "cloth_red", "stripes_red", "plastic_white", "plastic_black", "plastic_red",
    "plastic_green", "felt_green", "turf", "asphalt", "concrete",
    "menu_board",
]

# the fishing and golf kits' own (leisuretex.py)
LEISURE_COLOURS = {
    # fish skins
    "trout_skin": (150, 140, 110), "bass_skin": (100, 124, 64), "pike_skin": (92, 112, 62), "carp_skin": (184, 144, 64),
    "catfish_skin": (92, 86, 78), "perch_stripes": (176, 166, 72), "koi_skin": (240, 236, 230),
    "sunfish_skin": (110, 140, 120),
    # tackle and the water
    "lure_spoon": (210, 190, 120), "lure_paint": (230, 200, 40), "bobber": (220, 40, 40), "tackle_green": (60, 110, 70),
    "worm_pink": (200, 120, 120), "pond_water": (60, 92, 72), "river_water": (70, 112, 132), "dock_boards": (140, 130, 116),
    "life_ring": (230, 96, 40), "bait_sign": (232, 222, 192), "ice_hole": (20, 40, 60),
    # golf
    "fairway": (92, 160, 60), "putting_green": (84, 172, 72), "rough": (70, 118, 50), "bunker_sand": (230, 214, 170),
    "tee_box": (96, 168, 70), "golf_ball": (246, 246, 240), "golf_flag": (222, 40, 40), "hole_cup": (30, 30, 30),
    "cart_body": (236, 234, 226), "golf_bag": (40, 80, 140), "club_head": (200, 200, 206), "grip_rubber": (40, 40, 40),
    "scorecard": (240, 236, 220), "yardage_post": (240, 240, 240), "minigolf_felt": (40, 150, 80),
    "mini_bumper": (220, 180, 40), "windmill_sail": (230, 220, 200), "driving_mat": (60, 124, 60),
}

LEISURE_SLOTS = LEISURE_SHARED + list(LEISURE_COLOURS)


def _leisure_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in LEISURE_SHARED and k not in out})
    out.update(LEISURE_COLOURS)
    return out


LEISURE = register_layout(Layout(
    "leisure", LEISURE_SLOTS, 8, 16, _leisure_colours(),
    unlit={"fire", "glow", "lamp_amber"},
    graphic={"brick", "roof_tile", "menu_board", "stripes_red", "perch_stripes", "koi_skin", "lure_paint", "bobber",
             "life_ring", "bait_sign", "golf_flag", "hole_cup", "golf_bag", "scorecard", "yardage_post", "mini_bumper",
             "windmill_sail", "driving_mat", "fairway", "tee_box"}))


# --------------------------------------------------------------------------- pantry (the food kit)

PANTRY_SHARED = [
    "apple", "bread", "cheese", "meat", "fruit", "popcorn", "pumpkin", "mushroom_brown", "mushroom_red", "egg_shell",
    "toffee_apple", "candy_floss", "porcelain", "kitchen_tile", "countertop", "cast_iron", "checker", "salt", "sacks",
    "crate", "steel", "copper", "iron", "chrome", "glass", "oak", "dark_wood", "wood_light", "planks", "marble_white",
    "granite_dark", "cloth_red", "cloth_blue", "white_paint", "paint_red", "paint_black", "paint_yellow", "paint_green",
    "paint_blue", "plastic_white", "plastic_red", "leaves", "grass", "thatch", "canvas", "gold", "fire", "glow",
    "steam", "lamp_amber", "brick", "plaster", "awning_red", "menu_board", "barrel", "char", "coal",
    "plastic_black", "metal", "wheat", "cloth_white", "water", "paper", "terracotta", "rope", "cork",
]

# the food kit's own (pantrytex.py)
PANTRY_COLOURS = {
    # produce
    "pear_skin": (196, 200, 90), "orange_peel": (240, 140, 30), "lemon_peel": (246, 220, 70),
    "banana_peel": (240, 210, 80), "grape_skin": (100, 50, 110), "strawberry_skin": (220, 40, 50),
    "melon_rind": (60, 120, 50), "melon_flesh": (236, 80, 80), "carrot_skin": (236, 120, 30),
    "potato_skin": (190, 150, 100), "onion_skin": (200, 140, 80), "tomato_skin": (220, 50, 40),
    "cabbage_leaf": (140, 190, 100), "corn_kernels": (240, 200, 70), "eggplant_skin": (70, 40, 90),
    "chili_skin": (200, 30, 30), "broccoli": (60, 120, 50),
    # baking
    "bread_crust": (180, 110, 50), "bread_crumb": (236, 214, 170), "cake_sponge": (240, 210, 150),
    "frosting_pink": (246, 170, 190), "frosting_white": (248, 244, 236), "chocolate": (92, 54, 34),
    "sprinkles": (246, 200, 210), "pie_lattice": (210, 150, 80), "donut_glaze": (236, 140, 170),
    "cookie_dough": (214, 170, 110), "pastry_flaky": (226, 170, 90),
    # meals
    "burger_bun": (210, 140, 60), "patty": (100, 60, 40), "lettuce": (120, 190, 70), "pizza_top": (230, 180, 90),
    "rice_grains": (244, 242, 236), "nori": (30, 50, 36), "salmon_flesh": (246, 140, 100), "noodles": (240, 210, 140),
    "broth": (200, 140, 70), "steak_raw": (180, 50, 60), "steak_seared": (120, 70, 50), "roast_skin": (190, 120, 50),
    "egg_white": (250, 250, 246), "egg_yolk": (250, 190, 40), "pancake": (220, 160, 80), "maple_syrup": (160, 80, 20),
    "sausage_skin": (170, 80, 50), "bacon": (200, 90, 80),
    # drinks
    "coffee": (60, 36, 24), "tea": (170, 90, 40), "wine_red": (110, 20, 40), "milk": (248, 248, 244),
    "orange_juice": (250, 160, 40), "soda_label": (200, 30, 40), "bottle_green": (40, 90, 50), "foam": (240, 230, 210),
    # the kitchen and the market
    "plate_rim": (240, 240, 236), "gingham": (200, 60, 60), "enamel_red": (200, 40, 40), "stove_top": (40, 40, 44),
    "oven_window": (40, 30, 30), "fridge_white": (236, 238, 240), "price_tag": (250, 240, 200),
}

PANTRY_SLOTS = PANTRY_SHARED + list(PANTRY_COLOURS)


def _pantry_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in PANTRY_SHARED and k not in out})
    out.update(PANTRY_COLOURS)
    return out


PANTRY = register_layout(Layout(
    "pantry", PANTRY_SLOTS, 8, 16, _pantry_colours(),
    unlit={"fire", "glow", "lamp_amber", "steam"},
    graphic={"checker", "kitchen_tile", "menu_board", "brick", "sprinkles", "pie_lattice", "pizza_top", "soda_label",
             "plate_rim", "gingham", "price_tag", "oven_window", "awning_red", "corn_kernels"}))


# --------------------------------------------------------------------------- garage (the vehicles kit)

GARAGE_SHARED = [
    "metal", "gunmetal", "steel", "chrome", "glass", "rubber", "tyre", "tyre_wall", "carbon", "grip_rubber",
    "gauge_face", "leather", "leather_dark", "leather_quilt", "hazard", "tread_plate", "grate", "grille", "lamp_white",
    "lamp_red", "lamp_amber", "car_red", "car_blue", "car_white", "car_black", "car_yellow", "car_silver",
    "car_green", "paint_black", "paint_white", "paint_red", "paint_yellow", "paint_blue", "paint_orange",
    "white_paint", "plastic_grey", "plastic_black", "canvas", "tarp_blue", "rust", "primer", "planks", "logs",
    "log_end", "bark", "wood_light", "oak", "corrugated_rust", "tank_silver", "roof_metal", "chainlink", "glow",
    "brass", "cloth_red", "cloth_blue", "crate", "water", "menu_board", "awning_red", "rope",
]

# the vehicles kit's own (garagetex.py)
GARAGE_COLOURS = {
    "car_orange": (232, 112, 30), "car_teal": (30, 140, 140), "car_purple": (110, 60, 150), "car_cream": (236, 226, 196),
    "car_maroon": (120, 30, 40), "matte_olive": (92, 100, 64),
    "tyre_road": (44, 44, 46), "tyre_knobby": (50, 48, 46),
    "brushed_alu": (196, 198, 202), "exhaust_pipe": (200, 200, 204), "engine_fins": (150, 152, 156),
    "bike_chain": (150, 150, 148), "disc_brake": (170, 170, 172), "truck_grille": (200, 202, 206),
    "seat_vinyl": (50, 44, 42), "number_plate": (240, 238, 228), "headlamp": (230, 232, 236), "tail_lamp": (200, 30, 30),
    "corrugated_alu": (200, 202, 204), "reefer_panel": (236, 238, 240), "tanker_steel": (206, 208, 212),
    "trailer_deck": (140, 100, 64), "conspicuity_tape": (220, 60, 60), "mud_flap": (36, 36, 38),
    "dump_yellow": (228, 176, 40), "refuse_green": (60, 110, 60), "camper_white": (240, 240, 236),
    "livery_freight": (240, 240, 236), "livery_icecream": (250, 236, 240), "livery_food": (230, 90, 50),
}

GARAGE_SLOTS = GARAGE_SHARED + list(GARAGE_COLOURS)


def _garage_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in GARAGE_SHARED and k not in out})
    out.update(GARAGE_COLOURS)
    return out


GARAGE = register_layout(Layout(
    "garage", GARAGE_SLOTS, 8, 16, _garage_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_amber", "headlamp", "tail_lamp"},
    graphic={"hazard", "number_plate", "headlamp", "tail_lamp", "disc_brake", "truck_grille", "conspicuity_tape",
             "mud_flap", "livery_freight", "livery_icecream", "livery_food", "gauge_face", "menu_board", "grille",
             "awning_red", "bike_chain", "log_end"}))


# --------------------------------------------------------------------------- hangar (armour, mech and titan kits)

HANGAR_SHARED = [
    "metal", "gunmetal", "steel", "chrome", "glass", "rubber", "carbon", "hazard", "grate", "glow", "lamp_white",
    "lamp_red", "lamp_amber", "lamp_blue", "servo", "cable_bundle", "cable", "panel_dark", "panel_light", "thruster",
    "tread", "vent", "paint_black", "paint_white", "paint_red", "paint_yellow", "rust", "concrete", "tread_plate",
    "helmet_glass", "solar_panel", "decal_marks", "plate_bolted", "exhaust_pipe", "screen", "radar_screen",
    "grate_floor", "hull_plate_dark",
]

# the mech kits' own (hangartex.py)
HANGAR_COLOURS = {
    "mech_white": (220, 222, 224), "mech_grey": (128, 132, 138), "mech_olive": (96, 104, 70),
    "mech_sand": (188, 168, 126), "mech_navy": (44, 58, 90), "mech_red": (170, 40, 36), "mech_orange": (222, 112, 36),
    "mech_black": (40, 42, 46), "mech_teal": (40, 130, 128), "mech_yellow": (226, 176, 36), "mech_camo": (118, 128, 110),
    "mech_snow": (226, 230, 234), "mech_gold": (200, 160, 70),
    "frame_dark": (56, 58, 62), "hydraulic": (200, 204, 210), "bellows": (40, 40, 42), "heat_sink": (110, 112, 116),
    "vent_slats": (70, 72, 76), "joint_cap": (150, 152, 158), "barrel_steel": (60, 64, 72), "missile_pod": (80, 84, 80),
    "cockpit_glass": (60, 80, 100), "visor_glow": (90, 220, 240), "visor_amber": (250, 170, 60),
    "sensor_eye": (230, 50, 40),
    "thruster_glow": (150, 200, 255), "reactor_core": (120, 230, 255), "energy_blade": (160, 240, 255),
    "beam_glow": (240, 90, 220),
    "unit_marks": (60, 64, 70), "warning_stencil": (70, 72, 76), "squad_emblem": (40, 46, 60),
    "medic_mark": (30, 150, 140), "kill_tally": (60, 66, 60), "shield_face": (70, 74, 82),
    "titan_hull": (120, 124, 130), "titan_windows": (40, 44, 52), "titan_hangar": (90, 94, 100),
    "flight_suit": (96, 104, 92),
}

HANGAR_SLOTS = HANGAR_SHARED + list(HANGAR_COLOURS)


def _hangar_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in HANGAR_SHARED and k not in out})
    out.update(HANGAR_COLOURS)
    return out


HANGAR = register_layout(Layout(
    "hangar", HANGAR_SLOTS, 8, 16, _hangar_colours(),
    unlit={"glow", "lamp_white", "lamp_red", "lamp_amber", "lamp_blue", "thruster", "visor_glow", "visor_amber",
           "sensor_eye", "thruster_glow", "reactor_core", "energy_blade", "beam_glow", "titan_windows"},
    graphic={"hazard", "decal_marks", "screen", "radar_screen", "unit_marks", "warning_stencil", "squad_emblem",
             "medic_mark", "kill_tally", "shield_face", "missile_pod", "titan_windows", "titan_hangar", "vent_slats",
             "joint_cap", "sensor_eye", "reactor_core", "grate"}))


# --------------------------------------------------------------------------- farm (the farming kit)

FARM_SHARED = [
    "metal", "gunmetal", "steel", "chrome", "glass", "rubber", "hydraulic", "hazard", "tread_plate", "grate", "grille",
    "gauge_face", "headlamp", "tail_lamp", "lamp_white", "lamp_red", "lamp_amber", "brushed_alu", "exhaust_pipe",
    "seat_vinyl", "leather", "grip_rubber", "paint_black", "paint_yellow", "white_paint", "plastic_black",
    "plastic_grey",
    "plastic_blue", "rust", "iron", "brass", "galvanised", "corrugated_alu", "corrugated_rust", "tank_silver", "planks",
    "oak", "dark_wood", "canvas", "tarp_blue", "rope", "chainlink", "concrete", "grass", "dirt", "leaves", "water",
    "crate", "sacks", "screen", "mud_flap",
]

# the farming kit's own (farmtex.py)
FARM_COLOURS = {
    "farm_green": (42, 112, 52), "farm_red": (176, 34, 30), "farm_blue": (38, 84, 156), "farm_yellow": (232, 182, 34),
    "farm_cream": (228, 218, 190), "farm_grey": (126, 132, 134),
    "cab_glass": (92, 116, 126), "slow_triangle": (220, 80, 34), "tyre_lug": (48, 47, 46), "track_belt": (44, 44, 44),
    "disc_steel": (168, 170, 172), "share_steel": (176, 178, 180), "tine_steel": (78, 74, 72),
    "auger_flight": (130, 132, 130), "sieve_plate": (170, 172, 172),
    "bin_ribbed": (196, 200, 202), "milk_steel": (212, 216, 218), "poly_film": (220, 230, 224),
    "bale_wrap": (166, 200, 168), "shade_net": (48, 92, 62),
    "straw_side": (214, 182, 108), "straw_end": (212, 180, 106), "grain_heap": (214, 166, 88),
    "maize_heap": (240, 184, 56), "root_heap": (168, 126, 98), "silage": (134, 130, 66), "slurry": (70, 58, 42),
    "wheat_top": (218, 182, 92), "wheat_side": (204, 168, 84), "green_corn": (96, 142, 58),
    "corn_blade": (78, 128, 52), "corn_kernels_row": (242, 192, 62), "sunflower": (246, 190, 30),
    "rape_bloom": (238, 212, 40), "beet_leaf": (62, 114, 54), "cabbage_crop": (112, 156, 132),
    "vine_leaf": (84, 126, 50),
    "soil_ploughed": (104, 76, 54), "soil_ridged": (118, 88, 62), "soil_drilled": (134, 104, 74),
    "stubble": (206, 176, 108), "ley_grass": (104, 146, 62), "yard_mud": (104, 88, 68), "straw_bed": (214, 184, 114),
    "slat_floor": (150, 146, 138), "cow_mat": (50, 50, 52), "puddle": (96, 100, 98),
}

FARM_SLOTS = FARM_SHARED + list(FARM_COLOURS)


def _shared_colours(shared, own):
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in shared and k not in out})
    out.update(own)
    return out


FARM = register_layout(Layout(
    "farm", FARM_SLOTS, 8, 13, _shared_colours(FARM_SHARED, FARM_COLOURS),
    unlit={"lamp_white", "lamp_red", "lamp_amber", "headlamp", "tail_lamp", "screen"},
    graphic={"hazard", "slow_triangle", "headlamp", "tail_lamp", "gauge_face", "grille", "cab_glass", "sunflower",
             "straw_end", "disc_steel", "mud_flap", "corn_kernels_row"},
    cutout={"chainlink"}))


# --------------------------------------------------------------------------- undersea (the undersea kit)

UNDERSEA_SHARED = [
    "metal", "gunmetal", "steel", "chrome", "brass", "glass", "rubber", "hydraulic", "hazard", "tread_plate",
    "grate_floor", "rust", "galvanised", "concrete", "white_paint", "paint_yellow", "paint_orange", "paint_red",
    "paint_black", "plastic_black", "plastic_grey", "plastic_blue", "tank_silver", "cable", "rope", "canvas",
    "tarp_blue", "crate", "container_blue", "container_red", "container_green", "bone", "iron", "seat_vinyl",
    "lamp_white", "lamp_red", "lamp_green", "lamp_amber", "light_panel", "glow", "screen", "space_console",
    "radar_screen", "reactor_glow", "pipe_run", "bulkhead", "bulkhead_dark", "space_floor", "airlock_door",
    "hull_plate", "hull_plate_dark", "porthole", "leaves", "dirt", "grass", "water",
    # the coast's, so that its reefs, weed and fish can live here
    "rock", "sand", "seabed", "pebbles", "barnacle", "shell", "pearl", "starfish", "urchin", "octopus", "char",
    "coral_red", "coral_pink", "coral_orange", "coral_purple", "coral_yellow", "brain_coral", "sponge", "anemone",
    "kelp", "seagrass", "seaweed_red", "scales_silver", "scales_blue", "scales_gold", "scales_green", "scales_red",
    "clown_stripes", "reef_stripes", "fish_belly", "fin", "fish_eye", "jelly", "jelly_glow",
]

# the undersea kit's own (undertex.py)
UNDERSEA_COLOURS = {
    "base_white": (224, 230, 230), "base_orange": (226, 116, 44), "base_yellow": (236, 190, 52),
    "base_teal": (52, 122, 128), "base_dark": (64, 74, 82), "base_overgrown": (130, 142, 126),
    "dome_pane": (206, 214, 214), "tunnel_glass": (198, 208, 210), "acrylic": (70, 138, 156),
    "hull_window": (200, 190, 160), "lit_window": (240, 200, 130), "wheel_hatch": (168, 178, 182),
    "moon_pool": (60, 190, 196), "buoyancy_foam": (238, 180, 48), "ballast_block": (128, 130, 120),
    "zinc": (160, 164, 166),
    "neoprene": (38, 42, 46), "blade_white": (222, 226, 224), "growth_lamp": (220, 100, 190),
    "flood_lamp": (255, 250, 228), "sonar_face": (60, 62, 64),
    "abyss_silt": (118, 112, 100), "nodule_bed": (84, 78, 72), "pillow_basalt": (74, 76, 80), "cut_ore": (112, 98, 82),
    "vent_chimney": (92, 80, 72), "vent_mat": (226, 180, 110), "worm_plume": (206, 44, 48),
    "worm_tube": (226, 220, 204),
    "black_smoke": (56, 56, 60),
    "fish_net": (92, 128, 110), "oyster_tray": (150, 146, 136), "kelp_line": (108, 114, 42),
}

UNDERSEA_SLOTS = UNDERSEA_SHARED + list(UNDERSEA_COLOURS)

UNDERSEA = register_layout(Layout(
    "undersea", UNDERSEA_SLOTS, 8, 17, _shared_colours(UNDERSEA_SHARED, UNDERSEA_COLOURS),
    unlit={"lamp_white", "lamp_red", "lamp_green", "lamp_amber", "light_panel", "glow", "screen", "space_console",
           "radar_screen", "reactor_glow", "jelly_glow", "lit_window", "moon_pool", "growth_lamp", "flood_lamp"},
    graphic={"hazard", "tread_plate", "grate_floor", "container_blue", "container_red", "container_green", "crate",
             "bulkhead", "bulkhead_dark", "pipe_run", "airlock_door", "space_floor", "hull_plate", "porthole",
             "space_console", "radar_screen", "light_panel", "brain_coral", "starfish", "clown_stripes",
             "reef_stripes", "fish_eye", "shell", "wheel_hatch", "lit_window", "hull_window", "acrylic",
             "dome_pane", "tunnel_glass", "worm_plume"},
    cutout={"dome_pane", "tunnel_glass", "fish_net"}))


# --------------------------------------------------------------------------- pagoda (East Asian-inspired temples and gardens)

# shared with the other layouts (painted the same way)
PAGODA_SHARED = [
    "rock", "stone", "gravel", "dirt", "grass", "sand", "mud", "water", "moss", "lichen", "snow", "planks", "logs",
    "log_end", "dark_wood", "weathered", "thatch", "rope", "canvas", "cloth_red", "cloth_white", "cloth_blue",
    "iron", "metal", "brass", "gold_leaf", "crate", "barrel", "sacks", "bark", "bark_dark", "leaves",
    "leaves_dark", "leaves_light", "pine_dark", "twigs", "dry_grass", "char", "fire", "glow", "paint_black",
    "paint_white", "paint_red", "glass", "jade", "bamboo", "bamboo_dry", "blossom", "koi_skin", "pond_water",
    "paper", "reeds", "willow", "pebbles", "granite", "fieldstone", "flagstone", "hay",
    # what the beast rigs are made of
    "fur_grey", "fur_white", "fur_dark", "fur_brown", "fur_cream", "hide", "horn", "claw", "maw", "eye_yellow",
    "feathers",
]

# the pagoda layout's own (pagodatex.py)
PAGODA_COLOURS = {
    # roofs, timber and walls
    "tile_grey": (96, 100, 106), "tile_green": (60, 130, 100), "tile_ochre": (200, 150, 50),
    "lacquer_red": (170, 40, 32), "lacquer_black": (30, 26, 26), "cypress_wood": (200, 168, 120),
    "painted_beam": (50, 120, 110), "paper_screen": (236, 230, 212), "lattice": (120, 70, 40),
    "plaster_white": (232, 228, 218), "stone_base": (150, 148, 140), "cast_bronze": (90, 110, 90),
    "lantern_paper": (250, 200, 120), "tatami": (196, 184, 120),
    # gardens and fields
    "raked_gravel": (206, 204, 196), "moss_garden": (80, 120, 60), "stepping_stone": (130, 128, 122),
    "lotus_leaf": (70, 130, 70), "lotus_flower": (240, 170, 190), "maple_red": (200, 50, 36),
    "maple_gold": (220, 160, 40), "cherry_bark": (90, 60, 56), "cloud_pine": (50, 90, 60),
    "azalea": (220, 70, 130), "bamboo_leaf": (110, 160, 70), "rice_paddy": (110, 150, 120),
    "tea_bush": (60, 110, 50), "fallen_petals": (240, 196, 206),
    # animals
    "coat_deer": (150, 100, 60), "coat_macaque": (140, 130, 116), "face_pink": (210, 130, 120),
    "coat_red_panda": (180, 80, 40), "feather_crane": (236, 236, 232),
}
PAGODA_SLOTS = PAGODA_SHARED + list(PAGODA_COLOURS)


def _pagoda_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in PAGODA_SHARED and k not in out})
    out.update(PAGODA_COLOURS)
    return out


PAGODA = register_layout(Layout(
    "pagoda", PAGODA_SLOTS, 8, 16, _pagoda_colours(),
    unlit={"glow", "fire", "lantern_paper"},
    graphic={"crate", "barrel", "thatch", "logs", "log_end", "paper_screen", "lattice", "painted_beam", "tatami",
             "raked_gravel", "tile_grey", "tile_green", "tile_ochre"}))


# --------------------------------------------------------------------------- bazaar (walled market city)

# shared with the other layouts (painted the same way)
BAZAAR_SHARED = [
    "rock", "stone", "gravel", "dirt", "grass", "sand", "mud", "water", "pond_water", "moss", "planks", "logs",
    "log_end", "dark_wood", "weathered", "thatch", "rope", "canvas", "leather", "cloth_red", "cloth_white",
    "cloth_yellow", "cloth_teal", "cloth_blue", "cloth_green", "cloth_woven", "wool_red", "iron", "metal", "brass",
    "copper", "gold_leaf", "crate", "barrel", "sacks", "bark", "bark_dark", "leaves", "leaves_dark", "leaves_light",
    "palm_frond", "palm_trunk", "twigs", "dry_grass", "char", "fire", "glow", "paint_black", "paint_white",
    "paint_red", "paint_yellow", "glass", "awning_red", "awning_blue", "rug", "mosaic", "adobe", "mud_brick", "sandstone",
    "terracotta", "marble", "limestone_blocks", "flagstone", "clay", "hay",
    # what the beast rigs are made of
    "fur_grey", "fur_white", "fur_dark", "fur_brown", "fur_cream", "fur_sand", "fur_tawny", "hide", "horn", "claw",
    "maw", "eye_yellow", "feathers",
]

# the bazaar layout's own (bazaartex.py)
BAZAAR_COLOURS = {
    # walls, roofs and woodwork
    "whitewash_wall": (236, 232, 222), "plaster_pink": (220, 150, 140), "plaster_blue": (70, 110, 170),
    "dome_tile": (50, 160, 170), "zellige": (40, 120, 110), "lattice_screen": (120, 80, 50),
    "cedar_door": (110, 60, 36), "arch_stone": (220, 200, 160), "cobble_sand": (196, 176, 140),
    "packed_earth": (170, 130, 90), "roof_plaster": (200, 176, 140),
    "tent_wool": (40, 36, 34),
    # goods
    "spice_red": (190, 50, 30), "spice_yellow": (230, 180, 30), "spice_green": (110, 130, 60),
    "spice_brown": (140, 80, 40), "dates": (110, 56, 30), "oranges": (240, 140, 30), "pomegranate": (180, 40, 50),
    "olives": (110, 120, 50), "carpet_star": (150, 30, 36), "kilim": (170, 50, 40), "brass_tray": (200, 160, 70),
    "lamp_glass": (230, 70, 80), "pottery_blue": (40, 70, 160),
    # plants
    "fig_leaf": (80, 130, 60), "orange_leaf": (40, 90, 40), "oleander": (230, 120, 150),
    "bougainvillea": (200, 40, 140), "prickly_pear": (100, 140, 110),
    # animals
    "coat_camel": (190, 150, 100), "coat_donkey": (130, 124, 118), "feather_pigeon": (130, 136, 150),
}
BAZAAR_SLOTS = BAZAAR_SHARED + list(BAZAAR_COLOURS)


def _bazaar_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in BAZAAR_SHARED and k not in out})
    out.update(BAZAAR_COLOURS)
    return out


BAZAAR = register_layout(Layout(
    "bazaar", BAZAAR_SLOTS, 8, 16, _bazaar_colours(),
    unlit={"glow", "fire", "lamp_glass"},
    graphic={"crate", "barrel", "thatch", "logs", "log_end", "zellige", "lattice_screen", "cedar_door",
             "arch_stone", "awning_blue", "awning_red", "carpet_star", "kilim", "rug", "mosaic", "brass_tray",
             "lamp_glass", "pottery_blue", "dome_tile"}))


# --------------------------------------------------------------------------- works (industry, sewers and metro, military base)

# shared with the other layouts (painted the same way)
WORKS_SHARED = [
    "rock", "stone", "gravel", "dirt", "grass", "sand", "mud", "water", "planks", "dark_wood", "rope", "canvas",
    "iron", "metal", "steel", "rust", "crate", "barrel", "sacks", "leaves", "bark", "dry_grass",
    "char", "fire", "glow", "paint_black", "paint_white", "paint_red", "paint_yellow", "paint_orange",
    "glass", "rubber", "tyre", "paint_blue", "coal", "container_red", "container_blue", "container_green",
    # industry
    "concrete", "cast_concrete", "streaked_concrete", "asphalt", "wet_asphalt", "brick", "soot_brick", "roof_tar",
    "corrugated_rust", "corrugated_alu", "chainlink", "hazard", "tread_plate", "plate_bolted", "grate", "vent",
    "pipe_run", "cable_bundle", "tarp_blue", "tank_silver", "barrel_steel", "window_old", "office_glass", "oil",
    "graffiti", "gunmetal",
    # sewers and metro
    "sewer_brick", "wet_stone", "sludge", "slime", "moss", "rail_steel", "sleeper", "ballast", "wall_tile",
    "floor_tile", "light_panel", "train_window", "platform_edge",
    # military
    "sandbag", "camo_net", "matte_olive", "cloth_olive", "radar_screen", "warning_stencil",
    # what the beast rigs are made of
    "fur_grey", "fur_dark", "fur_brown", "hide", "claw", "maw", "eye_yellow", "scales_olive",
    "feather_pigeon",
]

# the works layout's own (workstex.py)
WORKS_COLOURS = {
    # industry
    "sawtooth_glass": (150, 176, 186), "shutter_door": (150, 154, 156), "dock_bumper": (30, 30, 30),
    "stack_bands": (200, 70, 50), "cooling_concrete": (176, 172, 164), "lagging": (190, 192, 190),
    "crane_yellow": (230, 180, 40), "slag": (90, 80, 76), "scrap_metal": (120, 100, 86),
    "molten": (255, 150, 40), "yard_concrete": (150, 148, 140), "gauge_panel": (70, 90, 80),
    "conveyor_belt": (40, 40, 42), "cement_dust": (196, 192, 184),
    # sewers and metro
    "sewer_water": (80, 84, 60), "outfall_stain": (110, 96, 60), "tunnel_lining": (130, 128, 122),
    "metro_tile": (226, 220, 200), "metro_car": (180, 184, 188),
    "metro_seat": (60, 70, 120), "third_rail": (200, 160, 40), "signal_lamp": (90, 220, 120),
    # military
    "camo_woodland": (80, 90, 60), "camo_desert": (190, 170, 120), "armour_plate": (76, 82, 60),
    "track_link": (70, 66, 60), "hesco": (176, 160, 120), "razor_wire": (170, 172, 176),
    "ammo_box": (80, 88, 56), "target_rings": (230, 226, 210), "tent_khaki": (170, 150, 100),
    "army_blanket": (100, 100, 96), "locker_green": (90, 104, 80), "parade_ground": (110, 110, 112),
    "concrete_bunker": (140, 136, 126), "rat_fur": (110, 100, 92),
}
WORKS_SLOTS = WORKS_SHARED + list(WORKS_COLOURS)


def _works_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in WORKS_SHARED and k not in out})
    out.update(WORKS_COLOURS)
    return out


WORKS = register_layout(Layout(
    "works", WORKS_SLOTS, 8, 16, _works_colours(),
    unlit={"glow", "fire", "molten", "signal_lamp", "light_panel", "radar_screen"},
    graphic={"crate", "barrel", "hazard", "warning_stencil", "graffiti", "stack_bands", "container_red",
             "container_blue", "container_green", "dock_bumper", "gauge_panel", "platform_edge", "metro_seat",
             "target_rings", "shutter_door", "ammo_box", "metro_tile"},
    cutout={"chainlink", "razor_wire"}))


# --------------------------------------------------------------------------- civic buildings
# (kits/venues.py: prisons, museums, labs, churches, warehouses, office lobbies, taverns)

CIVIC_SHARED = [
    # common outside and structure
    "metal", "gunmetal", "steel", "chrome", "glass", "glow",
    "concrete", "cast_concrete", "brick", "brick_buff", "plaster", "white_paint", "render", "cladding", "spandrel",
    "paving", "asphalt", "road_white", "gravel", "lawn", "hedge", "flowers", "sand",
    "roof_tar", "roof_metal", "slate", "panel_dark", "wall_tile", "vent", "chainlink", "lamp_white",
    "plastic_grey", "leather", "cloth_red", "velvet", "canvas", "rope",
    "wood_light", "oak", "dark_wood", "water", "leaves", "bark", "screen", "paint_red", "paint_yellow", "crate",
    "book_red", "book_brown", "tread_plate", "roll_shutter", "lockers", "hazard", "tyre", "rubber",
    # inside (the modern layout's)
    "carpet_grey", "carpet_tile", "floor_tile", "tile_dark", "terrazzo", "laminate", "parquet", "lino", "rug",
    "drywall", "paint_cream", "paint_sage", "paint_slate", "paint_accent", "ceiling_tile", "light_panel",
    "wood_veneer", "door_flush", "door_glass", "lift_door", "lift_panel", "exit_sign",
    "fabric_grey", "fabric_blue", "fabric_teal", "monitor", "artwork", "whiteboard", "corkboard",
    "appliance", "countertop", "kitchen_tile", "bath_tile", "mirror", "porcelain", "linen",
    # the other layouts' that these buildings want
    "marble", "stone", "brass", "gold", "stained_glass", "candle_wax", "bone", "felt_green", "barrel",
    "bottle_green", "server_rack", "cell_bars", "periodic_chart",
    # cars in the car parks
    "car_red", "car_blue", "car_white", "car_black", "lamp_amber",
]

# the civic layout's own (civictex.py)
CIVIC_COLOURS = {
    # church
    "altar_cloth": (236, 230, 214), "organ_pipes": (200, 186, 140), "nave_stone": (196, 186, 166),
    # museum
    "painting_land": (110, 130, 90), "painting_abstract": (180, 90, 60),
    # lab
    "specimen_jar": (170, 200, 180), "cleanroom_wall": (236, 240, 242),
    # prison
    "prison_paint": (180, 186, 170), "prison_floor": (150, 150, 146), "steel_door": (120, 126, 128),
    # warehouse
    "racking": (40, 90, 160), "cardboard": (176, 136, 90), "pallet_wrap": (200, 204, 206),
    "warehouse_floor": (160, 160, 156),
    # office lobby
    "wood_slats": (170, 120, 76),
    # tavern
    "bottles": (90, 120, 70), "dartboard": (40, 40, 36), "pub_carpet": (120, 40, 44), "bar_wood": (110, 66, 36),
}
CIVIC_SLOTS = CIVIC_SHARED + list(CIVIC_COLOURS)


def _civic_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in CIVIC_SHARED and k not in out})
    out.update(CIVIC_COLOURS)
    return out


CIVIC = register_layout(Layout(
    "civic", CIVIC_SLOTS, 8, 16, _civic_colours(),
    unlit={"glow", "lamp_white", "lamp_amber", "light_panel", "exit_sign", "monitor", "screen"},
    graphic={"brick", "brick_buff", "crate", "wall_tile", "carpet_tile", "floor_tile", "tile_dark", "terrazzo",
             "laminate", "ceiling_tile", "light_panel", "door_flush", "door_glass", "lift_door", "lift_panel",
             "exit_sign", "monitor", "artwork", "whiteboard", "corkboard", "kitchen_tile", "bath_tile", "cladding",
             "tread_plate", "roll_shutter", "lockers", "hazard", "stained_glass", "periodic_chart",
             "painting_land", "painting_abstract", "racking", "dartboard", "pub_carpet", "bottles", "server_rack"},
    cutout={"chainlink", "cell_bars"}))


# --------------------------------------------------------------------------- cockpit (the cockpits kit)

COCKPIT_SHARED = [
    "metal", "gunmetal", "steel", "chrome", "brass", "copper", "iron", "cast_iron", "boiler_iron", "brushed_alu",
    "carbon", "glass", "glow", "rubber", "hazard", "tread_plate", "grate_floor", "plate_bolted", "bulkhead",
    "space_floor", "pipe_run", "cable_bundle", "hydraulic", "vent_slats", "frame_dark", "heat_sink",
    "leather", "leather_dark", "leather_quilt", "oak", "dark_wood", "rosewood", "deck_teak", "planks", "rope",
    "canvas", "sailcloth", "hull_planks", "hull_white", "hull_navy", "hull_plate", "hull_plate_dark", "titan_hull",
    "air_white", "air_skin", "doped_fabric", "propeller_wood", "tarred", "coal", "fire", "white_paint",
    "car_red", "car_blue", "car_white", "car_black", "car_yellow", "car_silver", "car_green", "car_orange",
    "car_cream", "car_maroon", "matte_olive", "race_red", "race_blue", "race_green", "race_orange",
    "race_purple", "race_silver", "mech_white", "mech_grey", "mech_olive", "mech_sand", "mech_navy", "mech_red",
    "mech_orange", "mech_black", "mech_camo", "mech_snow",
    "loco_green", "loco_red", "loco_black", "loco_blue", "loco_maroon", "diesel_yellow", "diesel_blue", "diesel_red",
    "electric_white", "dump_yellow", "steam", "radar_screen", "chart_screen", "sea_chart", "star_chart", "holo",
    "lamp_white", "lamp_red", "lamp_amber", "lamp_green", "lamp_blue", "reactor_core", "flight_suit",
    "cloth_navy", "cloth_brown", "cloth_white", "skin_light", "skin_tan", "skin_brown", "skin_deep",
]

# the cockpits kit's own (cockpittex.py)
COCKPIT_COLOURS = {
    "dial_dark": (24, 24, 26), "dial_cream": (232, 222, 196), "dial_race": (240, 240, 238), "dial_aero": (18, 18, 20),
    "dial_alt": (18, 18, 20), "dial_brass": (236, 228, 204), "dial_lit": (90, 220, 240), "compass_card": (22, 24, 30),
    "horizon_sky": (70, 140, 210), "horizon_ground": (116, 78, 44),
    "dash_black": (44, 44, 47), "dash_tan": (166, 128, 88), "dash_grey": (112, 114, 118), "dash_red": (128, 30, 32),
    "burr_walnut": (142, 82, 42), "panel_black": (40, 41, 44), "panel_grey": (120, 124, 126),
    "cockpit_green": (122, 136, 92), "headlining": (206, 202, 192), "cab_carpet": (52, 50, 50),
    "door_card": (62, 60, 60), "suede_black": (42, 40, 42),
    "seat_black": (42, 42, 44), "seat_tan": (170, 122, 76), "seat_grey": (110, 112, 116), "seat_blue": (54, 72, 112),
    "belt_red": (176, 34, 34), "belt_grey": (112, 114, 112), "rubber_mat": (52, 52, 54), "quilted_steel": (190, 194, 198),
    "glove_black": (40, 40, 42), "glove_tan": (150, 108, 68), "glove_white": (226, 226, 222),
    "switch_row": (52, 54, 58), "breaker_panel": (62, 66, 70), "button_pad": (22, 24, 28), "dash_vent": (44, 44, 48),
    "speaker_grille": (70, 70, 74),
    "lens_red": (74, 20, 18), "lens_green": (18, 58, 30), "lens_amber": (82, 56, 18), "lens_blue": (20, 40, 76),
    "screen_off": (16, 20, 26), "screen_map": (90, 190, 250), "screen_engine": (90, 220, 150),
    "screen_target": (110, 240, 130), "screen_status": (90, 230, 140), "screen_sounder": (20, 50, 110),
    "screen_flight": (60, 130, 210), "hud_glow": (120, 255, 150), "hud_amber": (255, 180, 70),
}

COCKPIT_SLOTS = COCKPIT_SHARED + list(COCKPIT_COLOURS)


def _cockpit_colours():
    out = {}
    for lay in LAYOUTS.values():
        out.update({k: v for k, v in lay.colours.items() if k in COCKPIT_SHARED and k not in out})
    out.update(COCKPIT_COLOURS)
    return out


COCKPIT = register_layout(Layout(
    "cockpit", COCKPIT_SLOTS, 8, 20, _cockpit_colours(),
    unlit={"glow", "fire", "lamp_white", "lamp_red", "lamp_amber", "lamp_green", "lamp_blue", "holo", "reactor_core",
           "radar_screen", "chart_screen", "star_chart", "dial_lit", "button_pad", "screen_off", "screen_map",
           "screen_engine", "screen_target", "screen_status", "screen_sounder", "screen_flight", "hud_glow",
           "hud_amber"},
    graphic={"hazard", "dial_dark", "dial_cream", "dial_race", "dial_aero", "dial_alt", "dial_brass", "dial_lit",
             "compass_card", "horizon_sky", "horizon_ground", "switch_row", "breaker_panel", "button_pad",
             "dash_vent", "lens_red", "lens_green", "lens_amber", "lens_blue", "screen_map", "screen_engine",
             "screen_target", "screen_status", "screen_sounder", "screen_flight", "radar_screen", "chart_screen",
             "sea_chart", "star_chart"}))


# --------------------------------------------------------------------------- seabase (walkable undersea bases)

# the ship atlas's rooms and furniture without what only ships carry outside, and the undersea kit's hulls
_SEABASE_LESS = {"ship_names", "space_decal", "tail_codes", "envelope", "runway", "sailcloth", "hull_planks",
                 "deck_teak", "insignia"}
SEABASE_NEW = ["base_white", "base_orange", "base_yellow", "base_teal", "base_dark", "base_overgrown", "tunnel_glass",
               "dome_pane", "acrylic", "moon_pool", "ballast_block", "abyss_silt", "wheel_hatch", "neoprene",
               "flood_lamp",
               "growth_lamp", "tank_silver"]
SEABASE_SLOTS = [s for s in SHIP_SLOTS if s not in _SEABASE_LESS and s not in SEABASE_NEW] + SEABASE_NEW

SEABASE = register_layout(Layout(
    "seabase", SEABASE_SLOTS, 8, 17,
    dict({k: v for k, v in SHIP.colours.items() if k in SEABASE_SLOTS},
         **{k: UNDERSEA.colours[k] for k in SEABASE_NEW}),
    unlit=(set(SHIP.unlit) | {"moon_pool", "flood_lamp", "growth_lamp"}) & set(SEABASE_SLOTS),
    graphic=(set(SHIP.graphic) | {k for k in SEABASE_NEW if k in UNDERSEA.graphic}) & set(SEABASE_SLOTS),
    cutout={"broken_glass", "tunnel_glass", "dome_pane"}))
