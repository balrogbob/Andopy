"""Tinmarsh Works: a small top-down factory in 2D. Drills mine copper and coal, belts carry the ore to a
furnace, the bars ride a cart along the rails to the store. Build more: pick a piece in the Build panel,
turn it, and tap the map to put it down. Tap a piece to see what it holds, turn it or take it away.
Drag to scroll; + and - (or the keys) zoom.

Everything on the map is a sprite: procibattle.sprites2d renders the factory and work kits' 3D models
into sprite sheets (a row for each state and animation, a column for each way a piece can face), drawn
here with Dear ImGui's draw list. procibattle.factory runs the works: belts, machines, rails and carts.
The sheets are rendered once and kept in procgen's cache.
"""
import json
import math
import os

from andopy_gui import gl, imgui, procgen, scene, touch
from procibattle import factory as F
from procibattle import pngio, sprites2d, work

PPM = 28          # sprite pixels to a 1 m tile
W, H = 26, 16     # the map, in tiles
SHEETS = {  # name: (asset, variant, rows (None: all), directions (None: the four turns))
    "belt": ("factory/belt", "belt", None, None),
    "fast_belt": ("factory/belt", "fast_belt", None, None),
    "drill": ("factory/machine", "drill", None, None),
    "furnace": ("factory/machine", "furnace", None, None),
    "crate": ("factory/machine", "crate", ["idle"], None),
    "splitter": ("factory/machine", "splitter", None, None),
    "rail": ("factory/rail", "rail", None, None),
    "cart": ("factory/cart", "cart", ["idle", "half", "full"], [("r0", 0.0)]),  # turned here, any angle
    "copper_vein": ("work/rock", "copper_vein", ["idle"], None),
    "coal_seam": ("work/rock", "coal_seam", ["idle"], None),
}
TOOLS = ["belt", "fast_belt", "drill", "furnace", "crate", "splitter", "rail", "cart"]
ARROWS = ("down", "right", "up", "left")   # the way each direction points on screen (north is +z: down)

view = gl.window("Tinmarsh Works")
ui = imgui.Renderer(view)
pad = touch.layer(view)
gpu = {}
game = {"zoom": 1.25, "scroll": [-5.5, -1.0], "tool": "belt", "dir": F.EAST, "picked": None, "hover": None,
        "t": 0.0, "note": ""}
keys = set()


# --------------------------------------------------------------------------- the works

def new_works():
    """The starting works: a copper drill and a coal drill feed a furnace; its bars go by cart to a crate."""
    f = F.Factory()
    for x, z, source in [(1, 2, "copper_vein"), (8, 6, "coal_seam"), (1, 10, "copper_vein"), (14, 12, "coal_seam")]:
        for dx in range(3):
            for dz in range(3):
                f.deposits[(x + dx, z + dz)] = source
    f.place("drill", 1, 2, F.EAST)
    f.belt_line("belt", 3, 2, F.EAST, 5)
    f.place("furnace", 8, 2, F.EAST)
    f.place("drill", 8, 6, F.SOUTH)          # south is -z: up the screen, into the furnace
    f.belt_line("belt", 8, 5, F.SOUTH, 2)
    f.belt_line("belt", 10, 2, F.EAST, 1)
    f.belt_line("belt", 11, 2, F.NORTH, 4)   # a corner, then down to the rails
    for x in range(11, 19):
        f.place("rail", x, 6)
    for z in range(7, 11):
        f.place("rail", 18, z)
    f.place("crate", 19, 10)
    f.add_cart(11, 6, F.EAST)
    return f


def sheet_steps():
    """Renders the sprite sheets (or reads them from the cache) and makes their textures: for a Loader."""
    names = list(SHEETS)
    for k, name in enumerate(names):
        yield k / (len(names) + 1), f"Drawing the {name.replace('_', ' ')}"
        asset, variant, rows, cols = SHEETS[name]
        path = os.path.join(procgen.cache_dir(), f"sheet2d_{name}_{PPM}")
        try:
            img = pngio.read_png(path + ".png")
            with open(path + ".json", encoding="utf-8") as fh:
                info = json.load(fh)
        except (OSError, ValueError):
            img, info = sprites2d.sheet(asset, variant, "topdown", PPM, rows=rows, directions=cols)
            pngio.write_png(path + ".png", img)
            with open(path + ".json", "w", encoding="utf-8") as fh:
                json.dump(info, fh)
        gpu[name] = (procgen.image_texture(img), info, img.shape[1], img.shape[0])
    yield len(names) / (len(names) + 1), "Drawing the icons"
    icons, where = work.icon_sheet(24)
    gpu["icons"] = (procgen.image_texture(icons), where, icons.shape[1], icons.shape[0])
    game["works"] = new_works()


# --------------------------------------------------------------------------- the map on screen

def tile_px():
    return PPM * game["zoom"] * pad.scale


def to_screen(x, z):
    """A point in tile units (tile (x, z) spans x..x+1) on screen: +x right, +z down."""
    t = tile_px()
    return (x - game["scroll"][0]) * t, (z - game["scroll"][1]) * t


def to_tile(px, py):
    t = tile_px()
    return int(math.floor(px / t + game["scroll"][0])), int(math.floor(py / t + game["scroll"][1]))


def frame_of(name, row, frame=0, column=0):
    """The texture and uv corners of one cell of a sheet (images are upside down in GL: v runs up)."""
    tex, info, w, h = gpu[name]
    cw, ch = info["cell"]
    r = info["animations"][row]["row"] + frame
    return tex, (column * cw / w, 1 - r * ch / h), ((column + 1) * cw / w, 1 - (r + 1) * ch / h)


def sprite(dl, name, row, x, z, column=0, frame=0, tint=0xFFFFFFFF):
    """Draws a sprite with its anchor (the model's origin) at tile point (x, z)."""
    tex, info, _, _ = gpu[name]
    k = game["zoom"] * pad.scale      # the sheets are drawn at PPM pixels a tile
    ax, ay = info["anchor"]
    cw, ch = info["cell"]
    sx, sy = to_screen(x, z)
    _, uv0, uv1 = frame_of(name, row, frame, column)
    dl.add_image(tex.id, (sx - ax * k, sy - ay * k), (sx + (cw - ax) * k, sy + (ch - ay) * k), uv0, uv1, tint)


def turned_sprite(dl, name, row, x, z, yaw):
    """A sprite turned to any heading (yaw in degrees, 0 facing +z), from its r0 column."""
    tex, info, _, _ = gpu[name]
    k = game["zoom"] * pad.scale
    ax, ay = info["anchor"]
    cw, ch = info["cell"]
    sx, sy = to_screen(x, z)
    a = -math.radians(yaw)       # r0 faces +z, down the screen; turning by -yaw on screen faces the heading
    c, s = math.cos(a), math.sin(a)
    corners = [(-ax, -ay), (cw - ax, -ay), (cw - ax, ch - ay), (-ax, ch - ay)]
    pts = [(sx + (u * c - v * s) * k, sy + (u * s + v * c) * k) for u, v in corners]
    _, (u0, v0), (u1, v1) = frame_of(name, row)
    dl.add_image_quad(tex.id, *pts, (u0, v0), (u1, v0), (u1, v1), (u0, v1))


def icon(dl, name, x, z, size=0.42):
    tex, where, w, h = gpu["icons"]
    if name not in where:
        return
    ix, iy, iw, ih = where[name]
    sx, sy = to_screen(x, z)
    r = size * tile_px() / 2
    dl.add_image(tex.id, (sx - r, sy - r), (sx + r, sy + r), (ix / w, 1 - iy / h), ((ix + iw) / w, 1 - (iy + ih) / h))


def column(d):
    """The sheet column for a piece facing d: the columns turn clockwise on screen, and with +z down the
    directions north, east, south, west run anticlockwise."""
    return (4 - d) % 4


def animate(name, row):
    a = gpu[name][1]["animations"][row]
    return int(game["t"] * a["fps"]) % a["frames"]


def draw_map(f):
    dl = imgui.get_background_draw_list()
    fw, t = game["works"], tile_px()
    x0, z0 = max(0, int(game["scroll"][0])), max(0, int(game["scroll"][1]))
    x1, z1 = min(W, int(game["scroll"][0] + f.width / t) + 2), min(H, int(game["scroll"][1] + f.height / t) + 2)
    for x in range(x0, x1):          # the ground
        for z in range(z0, z1):
            a, b = to_screen(x, z), to_screen(x + 1, z + 1)
            g = 0.30 + 0.025 * ((x * 7 + z * 13) % 3)
            dl.add_rect_filled(a, b, imgui.color_u32(0.22, g, 0.16, 1))
    for (x, z), source in fw.deposits.items():   # ore in the ground, under whatever stands on it
        if x0 <= x < x1 and z0 <= z < z1:
            sprite(dl, source, "idle", x + 0.5, z + 0.5, column=(x * 3 + z) % 4)
    order = sorted(fw.pieces, key=lambda p: (p.kind != "rail", not p.belt, p.z))   # rails, belts, then machines
    for p in order:
        cx, cz = p.centre()
        if p.kind == "rail":
            shape, k = fw.rail_shape(p)
            sprite(dl, "rail", "idle" if shape == "straight" else "corner", cx, cz, column(k))
        elif p.belt:
            shape = fw.shape(p)
            row = "work" if shape == "straight" else "work_" + shape
            sprite(dl, p.kind, row, cx, cz, column(p.dir), animate(p.kind, row))
        else:
            row = "idle"
            info = gpu[p.kind][1]
            if p.busy and "work" in info["animations"]:
                row = "work"
            elif not p.busy and "unlit" in info["animations"]:
                row = "unlit"
            sprite(dl, p.kind, row, cx, cz, column(p.dir), animate(p.kind, row))
    for name, p, s in fw.items():     # what the belts carry
        shape = fw.shape(p)
        lx, lz = F.path_point(shape, s)
        (fx, fz), (sx, sz) = F.DIRS[p.dir], F.DIRS[F.turn(p.dir, 1)]
        cx, cz = p.centre()
        icon(dl, name, cx + lx * sx + lz * fx, cz + lx * sz + lz * fz)
    for c in fw.carts:
        x, z, yaw = c.position()
        load = c.load_count() / F.CART_SIZE
        turned_sprite(dl, "cart", "idle" if load == 0 else "half" if load < 0.75 else "full", x, z, yaw)
    hover = game["hover"]
    if hover is not None:      # where the next piece goes
        w, d = F.PIECES[game["tool"]][1] if game["tool"] != "cart" else (1, 1)
        if game["dir"] % 2:
            w, d = d, w
        fits = game["tool"] == "cart" or fw.fits(game["tool"], *hover, game["dir"])
        a, b = to_screen(*hover), to_screen(hover[0] + w, hover[1] + d)
        dl.add_rect(a, b, imgui.color_u32(1, 1, 1, 0.8) if fits else imgui.color_u32(1, 0.3, 0.2, 0.8), 0, 2)
    p = game["picked"]
    if p is not None and p in fw.pieces:
        a, b = to_screen(p.x, p.z), to_screen(p.x + p.size[0], p.z + p.size[1])
        dl.add_rect(a, b, imgui.color_u32(1, 0.85, 0.2, 1), 0, 3)


# --------------------------------------------------------------------------- building

def tap(px, py):
    fw = game["works"]
    x, z = to_tile(px, py)
    if not (0 <= x < W and 0 <= z < H):
        return
    p = fw.at(x, z)
    game["hover"] = (x, z) if p is None else None
    if game["tool"] == "cart":
        if p is not None and p.kind == "rail" and fw.cart_at(x, z) is None:
            fw.add_cart(x, z, game["dir"])
            game["note"] = "A cart on the rails"
        else:
            game["note"] = "Carts go on rails"
        return
    if p is not None:
        game["picked"] = p
        return
    w, d = F.PIECES[game["tool"]][1]
    if game["dir"] % 2:
        w, d = d, w
    if x + w > W or z + d > H or fw.place(game["tool"], x, z, game["dir"]) is None:
        game["note"] = "Something's in the way"
        return
    game["note"] = f"{F.PIECES[game['tool']][0]} built"
    game["picked"] = None


def turn_piece(p):
    fw = game["works"]
    kind, x, z, d = p.kind, p.x, p.z, F.turn(p.dir, -1)
    fw.remove(x, z)
    game["picked"] = fw.place(kind, x, z, d) or fw.place(kind, x, z, p.dir)


fingers = {}


def finger_down(f):
    fingers[f.id] = f


def finger_move(f):
    if len(fingers) == 1 and math.hypot(f.dx, f.dy) > 12 * pad.scale:
        t = tile_px()
        game["scroll"][0] -= (f.x - f._px) / t
        game["scroll"][1] -= (f.y - f._py) / t


def finger_up(f):
    fingers.pop(f.id, None)
    if "works" in game and math.hypot(f.dx, f.dy) <= 12 * pad.scale and not fingers:
        tap(f.x, f.y)


pad.on_touch(down=finger_down, move=finger_move, up=finger_up, name="map")
view.master.bind("<KeyPress>", lambda e: keys.add(e.keysym.lower()))
view.master.bind("<KeyRelease>", lambda e: keys.discard(e.keysym.lower()))


def zoom(by):
    game["zoom"] = min(3.0, max(0.5, game["zoom"] * by))


# --------------------------------------------------------------------------- panels

def panels(f):
    fw = game["works"]
    s = pad.scale
    imgui.set_next_window_pos((10 * s, 10 * s), imgui.Cond_.first_use_ever)
    imgui.begin("Build", None, imgui.WindowFlags_.always_auto_resize)
    for k, tool in enumerate(TOOLS):
        label = F.PIECES[tool][0] if tool in F.PIECES else "Cart"
        if imgui.radio_button(label, game["tool"] == tool):
            game["tool"] = tool
        if k % 2 == 0:
            imgui.same_line(110 * s)
    if imgui.button(f"Turn (facing {ARROWS[game['dir']]})"):
        game["dir"] = F.turn(game["dir"], -1)
    if imgui.button(" + "):
        zoom(1.2)
    imgui.same_line()
    if imgui.button(" - "):
        zoom(1 / 1.2)
    tool = game["tool"]
    imgui.text_wrapped(F.PIECES[tool][3] if tool in F.PIECES else "rides the rails, loading and unloading at the ends")
    if game["note"]:
        imgui.text_disabled(game["note"])
    imgui.separator()
    made = ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in sorted(fw.made.items())) or "nothing yet"
    imgui.text_wrapped(f"Made: {made}")
    imgui.end()
    p = game["picked"]
    if p is None or p not in fw.pieces:
        return
    imgui.set_next_window_pos((f.width - 10 * s, 10 * s), imgui.Cond_.first_use_ever, (1, 0))
    imgui.begin("Piece", None, imgui.WindowFlags_.always_auto_resize)
    imgui.text(f"{p.label()} at {p.x}, {p.z}, facing {ARROWS[p.dir]}")
    if p.why:
        imgui.text_disabled(p.why)
    held = dict(p.store)
    for k, n in p.inbox.items():
        held[k] = held.get(k, 0) + n
    for name in p.outbox:
        held[name] = held.get(name, 0) + 1
    for k, n in sorted(held.items()):
        imgui.bullet_text(f"{n} {k.replace('_', ' ')}")
    cart = fw.cart_at(p.x, p.z)
    if cart is not None:
        imgui.text(f"Cart: {cart.load_count()} of {F.CART_SIZE} aboard")
    if p.kind != "rail" and imgui.button("Turn it"):
        turn_piece(p)
    imgui.same_line()
    if imgui.button("Take it away"):
        fw.remove(p.x, p.z)
        game["picked"] = None
    imgui.same_line()
    if imgui.button("Close"):
        game["picked"] = None
    imgui.end()


def draw(f):
    if "loader" not in gpu:
        gpu["loader"] = procgen.Loader(sheet_steps(), "Tinmarsh Works")
    if not gpu["loader"].run():
        gpu["loader"].screen(f, ui, (0.1, 0.12, 0.1, 1), "Rendering the sprite sheets (only the first time).")
        return
    dt = min(f.dt, 0.05)
    game["t"] += dt
    game["works"].step(dt)
    pan = 8 * dt / game["zoom"]
    game["scroll"][0] += (("d" in keys or "right" in keys) - ("a" in keys or "left" in keys)) * pan
    game["scroll"][1] += (("s" in keys or "down" in keys) - ("w" in keys or "up" in keys)) * pan
    if "plus" in keys or "equal" in keys:
        zoom(1 + dt)
    if "minus" in keys:
        zoom(1 - dt)
    scene.clear((0.08, 0.09, 0.08, 1))
    ui.new_frame(f)
    draw_map(f)
    panels(f)
    ui.render()


gl.run(view, draw)
