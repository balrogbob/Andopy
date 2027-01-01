"""Blockhaven: a small survival game in a world of 1 m blocks, drawn with andopy_voxel (stb_voxel_render).
The terrain, the block textures, the villagers, the animals and monsters and every item are generated:
procibattle's models become voxel models at 16 voxels to the metre (items get 16 voxels along their
longest side), and its painters paint the blocks.

Break blocks and place them, craft tools at a crafting table, smelt ore at a furnace (copper and tin make
bronze, which the smith pays well for), eat before you starve, mind the fall, don't swim in lava, and fill a
pail with water (it flows, and runs out: there is only so much of it). Mining ore and stone trains your Mining
skill (procibattle.work): each level breaks rock a little quicker, and the bag shows how far along you are. A
stray dog hangs about the village: give it raw meat (USE) and it's yours, follows you anywhere and bites the
monsters that come for you. Tiny compies bolt through the grass, and the odd ceratopsian grazes there too:
leave it be and it leaves you be, but strike it and it charges. Monsters come out at night and in dark caves;
they drop coins, which the villagers take in trade.

Left thumb: move. Right thumb: look. Buttons on the right: JUMP, MINE (hold), PLACE, USE (eat, fill or
pour a pail, trade with a villager), BAG (your bag and crafting). Tap the hotbar to pick what you hold.
Keyboard: WASD to move, arrows to look, space to jump, F to mine, R to place, T to use, E for the bag,
1-9 for the hotbar. With keyboard and mouse (on the menu: Chromebooks and PCs) the mouse looks, the left button
mines, the right places, the middle uses and the wheel picks from the hotbar. II (P or Esc; Start on a gamepad)
pauses. In a headset, squeeze a grip on a block's edge that juts out to hold on to it, and climb. What you hold is in
your hand: swing a tool at a block or a monster (the trigger works too), and hold it across to block a blow or an arrow.
The headset's options let you touch and take hold of people and creatures as well: lead a villager along, pat a dog,
pick up a fox, a compy or a slime. An empty hand does it, so choose an empty slot to have the right one free.
"""
import io
import math
import random
from types import SimpleNamespace

import numpy as np
import andopy_voxel as vx
from andopy_gui import afoot, awards, blows, carried, controls, ears, gl, handson, imgui, pausing, posture
from andopy_gui import prizes, procgen, rumble, vr
from andopy_gui import saves, scene, touch
from andopy_gui.gl import gles as g
from andopy_gui.maker import digging
from procibattle import work

TITLE = "Blockhaven"
SIZE = (128, 64, 128)
EYE, HALF, HEIGHT = 1.62, 0.3, 1.8
REACH, GRAVITY, JUMP = 5.0, 24.0, 7.8
DAY = 420.0          # seconds in a day
SKY = vx.Sky(changes=True, seed=11)   # time of day, clouds and weather that changes every few minutes
WEATHER_SOUNDS = procgen.WeatherSounds(volume=0.7)   # rain, rain on the roof, wind and thunder
ICON = 64            # icon size in pixels
SLOTS, HOTBAR = 36, 9

# --------------------------------------------------------------------------- items

blocks = vx.default_blocks()
ITEMS = {}  # name -> label, show (("block", name) or ("model", asset, variant, seed)), food, tool, damage...


def item(name, show, label=None, **kw):
    d = {"label": label or name.replace("_", " "), "show": show, "food": 0, "tool": None, "damage": 1.0,
         "stack": 64, "block": None, "pour": None, "mark": None}
    d.update(kw)
    ITEMS[name] = d


TIERS = ("wood", "stone", "iron")
TIER_MATERIAL = ("planks", "cobblestone", "iron_ingot")
TIER_MARK = ((0.62, 0.45, 0.25), (0.55, 0.55, 0.55), (0.92, 0.92, 0.98))
TOOL_SHOW = {"pickaxe": ("items/tool", "pickaxe"), "shovel": ("items/tool", "shovel"),
             "axe": ("items/melee", "axe"), "sword": ("items/melee", "sword")}
TOOL_WEIGHS = {"pickaxe": "pickaxe", "shovel": "axe", "axe": "axe", "sword": "sword"}
TOOL_ENDS = {"pickaxe": (0.15, 0.58), "shovel": (0.2, 0.75), "axe": (0.15, 0.58), "sword": (0.1, 0.84)}  # from the fist
LEAN = scene.rotate_x(-20)                                # how what's held leans ahead, out of a fist, in a headset
TOOL_DAMAGE = {"pickaxe": 2.0, "shovel": 1.5, "axe": 3.0, "sword": 4.0}
for _tier, _mat in enumerate(TIERS):
    for _kind, (_asset, _variant) in TOOL_SHOW.items():
        item(f"{_mat}_{_kind}", ("model", _asset, _variant, 1 + _tier * 7), tool=(_kind, _tier),
             damage=TOOL_DAMAGE[_kind] + _tier, stack=1, mark=TIER_MARK[_tier])
item("stick", ("model", "items/magic", "wand", 2))
item("coal", ("block", "coal_ore"))
item("iron_ingot", ("model", "items/treasure", "gold_bar", 3), mark=(0.9, 0.9, 0.95))
item("copper_ingot", ("model", "items/treasure", "gold_bar", 5), mark=(0.85, 0.5, 0.3))
item("tin_ingot", ("model", "items/treasure", "gold_bar", 6), mark=(0.8, 0.82, 0.86))
item("bronze_ingot", ("model", "items/treasure", "gold_bar", 7), mark=(0.75, 0.55, 0.25))
item("coin", ("model", "items/treasure", "coin", 1))
item("apple", ("model", "items/consumable", "apple", 1), food=4)
item("bread", ("model", "items/consumable", "bread", 1), food=5)
item("raw_meat", ("model", "items/consumable", "ham", 3), food=2, mark=(0.9, 0.35, 0.35))
item("cooked_meat", ("model", "items/consumable", "ham", 9), food=8)
item("pail", ("model", "items/gear", "canteen", 1), stack=1)
item("water_pail", ("model", "items/gear", "canteen", 1), stack=1, pour="water", mark=(0.3, 0.5, 1.0))
item("lava_pail", ("model", "items/gear", "canteen", 1), stack=1, pour="lava", mark=(1.0, 0.45, 0.1))
for _b in blocks:
    if _b.name not in ("air", "water", "lava", "bedrock", "tall_grass", "snow_layer", "ice"):
        item(_b.name, ("block", _b.name), block=_b.name)

RECIPES = [  # (where: None, "table" or "furnace"; what it takes; what it makes; how many)
    (None, {"log": 1}, "planks", 4),
    (None, {"planks": 2}, "stick", 4),
    (None, {"planks": 4}, "crafting_table", 1),
    (None, {"coal": 1, "stick": 1}, "torch", 4),
    ("table", {"cobblestone": 8}, "furnace", 1),
    ("table", {"iron_ingot": 3}, "pail", 1),
    ("table", {"glass": 4, "torch": 1}, "lamp", 2),
    ("table", {"stone": 4}, "ashlar", 4),
    ("table", {"stick": 4}, "thatch", 2),
    ("furnace", {"log": 2}, "coal", 1),
    ("furnace", {"iron_ore": 1, "coal": 1}, "iron_ingot", 1),
    ("furnace", {"gold_ore": 1, "coal": 1}, "coin", 4),
    ("furnace", {"copper_ore": 1, "coal": 1}, "copper_ingot", 1),
    ("furnace", {"tin_ore": 1, "coal": 1}, "tin_ingot", 1),
    ("table", {"copper_ingot": 3, "tin_ingot": 1}, "bronze_ingot", 4),
    ("furnace", {"sand": 4, "coal": 1}, "glass", 4),
    ("furnace", {"cobblestone": 4, "coal": 1}, "stone", 4),
    ("furnace", {"gravel": 4, "coal": 1}, "bricks", 4),
    ("furnace", {"raw_meat": 2, "coal": 1}, "cooked_meat", 2),
]
for _tier, _mat in enumerate(TIERS):
    _m = TIER_MATERIAL[_tier]
    RECIPES += [("table", {_m: 3, "stick": 2}, f"{_mat}_pickaxe", 1),
                ("table", {_m: 1, "stick": 2}, f"{_mat}_shovel", 1),
                ("table", {_m: 3, "stick": 2}, f"{_mat}_axe", 1),
                ("table", {_m: 2, "stick": 1}, f"{_mat}_sword", 1)]

MINING_XP = {"stone": 1, "cobblestone": 1}           # xp for breaking rock; ores give their vein's
MINING_XP.update({b: work.SOURCES[src]["xp"] for b, src in digging.ORE.items()})
MINING_SPEED = 0.35                                    # how much quicker rock breaks at the top level

MOBS = {  # asset, scale, hp, speed, kind (passive, hostile, villager, pet), damage, drop (item, least, most);
    # grain: voxels to the metre (16, fewer for the big ones); shy: metres it bolts at; charges: when struck
    "boar": dict(asset=("creatures/beast", "boar"), scale=1.0, hp=10, speed=2.0, kind="passive",
                 drop=("raw_meat", 1, 3), noise="growl"),
    "fox": dict(asset=("creatures/beast", "fox"), scale=1.3, hp=6, speed=3.2, kind="passive",
                drop=("raw_meat", 1, 1), noise="growl"),
    "compy": dict(asset=("dinosaurs/dino", "compy"), scale=1.3, hp=3, speed=4.2, kind="passive", shy=7.0,
                  drop=("raw_meat", 0, 1), noise="squeak"),
    "ceratopsian": dict(asset=("dinosaurs/dino", "ceratopsian"), scale=0.55, hp=30, speed=2.6, kind="passive",
                        half=0.8, grain=9, charges=True, damage=5, drop=("raw_meat", 3, 6), noise="bellow"),
    "dog": dict(asset=("pets/pet", "shepherd"), scale=1.0, hp=20, speed=3.4, kind="pet", bite=3),
    "zombie": dict(asset=("creatures/undead", "zombie"), scale=1.0, hp=18, speed=2.3, kind="hostile", damage=3,
                   drop=("coin", 0, 2), noise="growl"),
    "skeleton": dict(asset=("creatures/undead", "skeleton"), scale=1.0, hp=14, speed=2.4, kind="hostile", damage=2,
                     drop=("coin", 0, 2), ranged=True, noise="hiss"),
    "spider": dict(asset=("creatures/bug", "giant_spider"), scale=0.75, hp=14, speed=3.6, kind="hostile", damage=2,
                   drop=("coin", 0, 1), noise="hiss"),
    "slime": dict(asset=("creatures/slime", "slime"), scale=1.8, hp=10, speed=2.8, kind="hostile", damage=2,
                  drop=("coin", 0, 1), hops=True, noise="hiss"),
    "peasant": dict(asset=("characters/fantasy", "peasant"), scale=1.0, hp=20, speed=1.3, kind="villager"),
    "merchant": dict(asset=("characters/fantasy", "merchant"), scale=1.0, hp=20, speed=1.2, kind="villager"),
    "blacksmith": dict(asset=("characters/fantasy", "blacksmith"), scale=1.0, hp=20, speed=1.2, kind="villager"),
}
TRADES = {  # what each villager takes and gives
    "peasant": [({"coin": 1}, "apple", 3), ({"coin": 2}, "bread", 3), ({"raw_meat": 3}, "coin", 1)],
    "merchant": [({"coin": 3}, "glass", 8), ({"coin": 4}, "lamp", 2), ({"coin": 5}, "pail", 1),
                 ({"coal": 6}, "coin", 1)],
    "blacksmith": [({"coin": 6}, "iron_sword", 1), ({"coin": 8}, "iron_pickaxe", 1), ({"coin": 3}, "iron_ingot", 2),
                   ({"iron_ore": 2}, "coin", 1), ({"bronze_ingot": 2}, "coin", 3)],
}

# --------------------------------------------------------------------------- input

view = gl.window(TITLE)
ui = imgui.Renderer(view)
pad = touch.layer(view)
jump_btn = pad.button((0.70, 0.78, 0.84, 1.0), name="jump")    # buttons first: they win over the look area
low_btn = pad.button((0.70, 0.56, 0.84, 0.76), name="crouch")
mine_btn = pad.button((0.86, 0.56, 1.0, 0.76), name="mine")
place_btn = pad.button((0.86, 0.78, 1.0, 1.0), name="place")
use_btn = pad.button((0.86, 0.34, 1.0, 0.54), name="use")
bag_btn = pad.button((0.90, 0.0, 1.0, 0.14), name="bag")
move = pad.stick((0, 0.3, 0.3, 1), radius=70)
look = pad.drag((0.3, 0.12, 0.86, 0.84))
cam = scene.Camera(fov=70, near=0.05, far=90)
cam.tall = EYE                                   # (for your own body, in a headset)
treads = ears.Steps(cam)                         # everybody's footsteps
ctl = controls.Controls(view)  # touch, or keyboard and mouse (the mouse looks, locked to the view in play)
ctl.pads.bind({"rt": ("@mine", "Mine"), "lt": ("@place", "Place"), "a": ("@jump", "Jump"), "x": ("@use", "Use"),
               "y": ("@bag", "Bag"), "lb": ("wheel_up", ""), "rb": ("wheel_down", "Next item"),
               "ls": ("z", "Crouch"), "start": ("@pause", "Pause")},
              menus={"y": "e"})         # a gamepad: the sticks move and look
strokes = afoot.Strokes()                                   # and swimming with your arms
feet = afoot.Feet(view, lambda: game["world"], tall=EYE, hops=False)   # climbing by hand, in a headset
folk = handson.Folk(view, feet)                            # and hands on whoever's about, if the player likes
keys, tapped = ctl.held, ctl.tapped


def how_to_play():
    return ("Left thumb moves, right thumb looks; JUMP, CROUCH, MINE, PLACE, USE and BAG are on the "
            "right, II pauses. "
            "Keys: WASD, arrows, space, F mine, R place, T use, E bag, 1-9, P pause." if not ctl.mouse else
            "WASD moves, the mouse looks, space jumps, Ctrl (or Z) crouches. Left button mines, "
            "right places, middle (or T) uses, the wheel or 1-9 picks; E opens the bag, P or Esc pauses.")


pause = pausing.Pause(ctl, area=(0.90, 0.15, 1.0, 0.25), how=how_to_play, leave="Leave the world",
                      more=lambda: imgui.text_wrapped("The world is saved as you go, and as you leave."))
menu = {"seed": random.randrange(10000)}
gpu = {"models": {}, "mobs": {}, "icons": {}}
game = {"state": "menu"}
CUPS = awards.Awards("blockhaven", [
    awards.Award("table", "Somewhere to Work", "Make a crafting table", icon="hammer"),
    awards.Award("iron", "Hot Metal", "Smelt an iron ingot", icon="smith"),
    awards.Award("gold", "Yellow Seam", "Find gold ore", icon="gold"),
    awards.Award("deep", "Bedrock and Bother", "Dig down to the bottom of the world", icon="down"),
    awards.Award("night", "Until Morning", "Live through a night", icon="danger"),
    awards.Award("week", "Settled In", "Live through seven nights", icon="home", goal=7),
    awards.Award("dog", "Good Dog", "Win over the stray", icon="favourite"),
    awards.Award("trade", "Fair Exchange", "Trade with a villager", icon="shop"),
    awards.Award("build", "Master Builder", "Place 1,000 blocks", icon="town", goal=1000),
    awards.Award("mine", "Mole", "Dig out 2,000 blocks", icon="pickaxe", goal=2000),
    awards.Award("hunt", "Things in the Dark", "Fell 50 of the night's creatures", icon="sword", goal=50)])
PRIZES = {"crafting_table": "table", "iron_ingot": "iron", "gold_ore": "gold"}      # getting one of these
slot, auto = saves.Slot("blockhaven"), saves.Auto(60.0)  # the saved game, and when to save it again
KEPT = ("seed", "centre", "spawn", "clock", "time", "mobs", "drops", "inv", "sel", "pos", "vel", "yaw", "pitch", "hp",
        "food", "tired", "air", "top")                    # what it keeps of game as it is

# --------------------------------------------------------------------------- the world


def build_village(world, rng):
    """Four huts round a well, on the flattest dry ground near the middle; returns (centre, huts)."""
    sx, _, sz = world.size
    ground = {blocks.id(n) for n in ("grass", "dirt", "sand", "snow")}
    water = blocks.id("water")

    def water_top(cx, cz):
        """The highest water level within 24 blocks, or -1."""
        wet = np.nonzero((world.ids[cx - 24:cx + 25, cz - 24:cz + 25, :] == water).any(axis=(0, 1)))[0]
        return int(wet[-1]) if len(wet) else -1
    best, best_score = None, 1e9
    for _ in range(80):
        cx, cz = rng.randrange(26, sx - 26), rng.randrange(26, sz - 26)
        hs, ok = [], True
        for dx in (-9, 0, 9):
            for dz in (-9, 0, 9):
                y = world.top(cx + dx, cz + dz)
                hs.append(y)
                ok = ok and world.get(cx + dx, y - 1, cz + dz) in ground
        score = max(hs) - min(hs) + abs(cx - sx / 2) * 0.05 + abs(cz - sz / 2) * 0.05
        # levelling cuts into banks: keep the square above any lake or river nearby, or it floods
        score += 100 * (water_top(cx, cz) >= sorted(hs)[4] - 1)
        if ok and score < best_score:
            best, best_score = (cx, cz, sorted(hs)[4]), score
    if best is None:
        best = (sx // 2, sz // 2, world.top(sx // 2, sz // 2))
    cx, cz, y = best
    # raise the square a block above any water nearby so none can run onto it, then level the ground
    y = max(y, water_top(cx, cz) + 2)
    world.fill((cx - 13, y, cz - 13), (cx + 13, y + 9, cz + 13), "air")
    world.fill((cx - 13, y - 8, cz - 13), (cx + 13, y - 2, cz + 13), "dirt")
    world.fill((cx - 13, y - 1, cz - 13), (cx + 13, y - 1, cz + 13), "grass")
    # the well
    world.fill((cx - 1, y - 3, cz - 1), (cx + 1, y - 1, cz + 1), "cobblestone")
    world.fill((cx, y - 3, cz), (cx, y - 1, cz), "water")
    for x, z in ((cx - 1, cz - 1), (cx + 1, cz - 1), (cx - 1, cz + 1), (cx + 1, cz + 1)):
        world.fill((x, y, z), (x, y + 2, z), "log")
    world.fill((cx - 1, y + 3, cz - 1), (cx + 1, y + 3, cz + 1), "thatch")
    huts = []
    for k, (ox, oz) in enumerate(((-8, -7), (7, -7), (-8, 7), (7, 7))):
        hx, hz = cx + ox, cz + oz
        x0, x1, z0, z1 = hx - 2, hx + 2, hz - 2, hz + 2
        wall = ("planks", "cobblestone", "bricks", "planks")[k]
        world.fill((x0, y - 1, z0), (x1, y - 1, z1), "planks")
        world.fill((x0, y, z0), (x1, y + 2, z1), wall)
        world.fill((x0 + 1, y, z0 + 1), (x1 - 1, y + 2, z1 - 1), "air")
        for x, z in ((x0, z0), (x1, z0), (x0, z1), (x1, z1)):
            world.fill((x, y, z), (x, y + 2, z), "log")
        for d in range(4):  # a roof that steps in
            world.fill((x0 - 1 + d, y + 3 + d, z0 - 1 + d), (x1 + 1 - d, y + 3 + d, z1 + 1 - d), "thatch")
        # a door towards the well, windows on the sides
        door = (hx, hz + (2 if oz < 0 else -2))
        world.fill((door[0], y, door[1]), (door[0], y + 1, door[1]), "air")
        world.set(x0, y + 1, hz, "glass")
        world.set(x1, y + 1, hz, "glass")
        world.set(hx + 1, y, hz - (1 if oz < 0 else -1), "torch")
        # a path from the door to the well
        step = 1 if cz > door[1] else -1
        for z in range(door[1] + step, cz - step * 2, step):
            world.set(hx, y - 1, z, "gravel")
        for x in range(min(hx, cx), max(hx, cx) + 1):
            if abs(x - cx) > 1:
                world.set(x, y - 1, cz - step * 2, "gravel")
        huts.append((hx, y, hz))
    smith = huts[1]
    world.set(smith[0] - 1, smith[1], smith[2] - 1, "furnace")
    world.set(smith[0] - 1, smith[1], smith[2] + 1, "crafting_table")
    for x, z in ((cx - 4, cz - 3), (cx + 4, cz + 3)):  # lamp posts
        world.fill((x, y, z), (x, y + 1, z), "log")
        world.set(x, y + 2, z, "lamp")
    return (cx, y, cz), huts


def save_game():
    """Saves the world and everything in it, unless you're dead."""
    s = game
    if s["state"] != "play" or s["hp"] <= 0:
        return
    auto.t = 0.0
    out = io.BytesIO()
    s["world"].save(out)
    d = {k: s[k] for k in KEPT}
    if s["cursor"]:                             # what's held over the open bag goes back in it
        d["drops"] = s["drops"] + [{"item": s["cursor"][0], "n": s["cursor"][1], "pos": s["pos"] + (0, 1, 0),
                                    "age": 0.0, "vel": np.zeros(3, np.float32)}]
    slot.write(dict(d, world=out.getvalue(), skills=s["skills"].xp), f"World {s['seed']}, day {day()}")


def day():
    return 1 + int(game["time"] / DAY + 0.04)


def new_world(seed, saved=None):
    """Makes a world (or puts a saved game's back) a step at a time, for procgen.Loader."""
    yield 0.0, "Painting the blocks"
    if "r" not in gpu:
        gpu["r"] = vx.Renderer(blocks, remesh=8)
    yield 0.12, "Shaping the land"
    if saved is not None:
        world, centre, huts = vx.World.load(io.BytesIO(saved["world"]), blocks), saved["centre"], ()
    else:
        world = vx.World(SIZE, blocks)
        world.generate(seed)
        digging.sprinkle(world, seed)    # copper and tin through the stone (generate makes coal, iron and gold)
        world.touched()
        yield 0.2, "Building a village"
        centre, huts = build_village(world, random.Random(seed))
        world.step()
    yield 0.25, "Meshing the world"
    gpu["r"].build_all(world)
    shows = sorted({it["show"] for it in ITEMS.values() if it["show"][0] == "model"})
    for k, show in enumerate(shows):
        if show not in gpu["models"]:
            yield 0.3 + 0.3 * k / len(shows), f"Voxelizing a {show[2].replace('_', ' ')}"
            gpu["models"][show] = vx.VoxelModel(procgen.build(show[1], show[2], seed=show[3]), fit=16)
    for k, (kind, spec) in enumerate(MOBS.items()):
        if kind not in gpu["mobs"]:
            yield 0.6 + 0.25 * k / len(MOBS), f"Voxelizing a {kind}"
            vm = vx.VoxelModel(procgen.build(*spec["asset"], seed=1 + k), vpm=spec.get("grain", 16) / spec["scale"])
            lo, hi = vm.bounds
            vm.half = float(np.clip(max(hi[0] - lo[0], hi[2] - lo[2]) * spec["scale"] * 0.4, 0.25,
                                    spec.get("half", 0.6)))
            vm.height = float(hi[1] * spec["scale"])
            gpu["mobs"][kind] = vm
    yield 0.9, "Drawing icons"
    for name in ITEMS:
        icon(name)
    game.clear()
    feet.reset()
    folk.close()
    game.update(state="play", world=world, seed=seed, centre=centre, spawn=np.array(
        [centre[0] + 0.5, centre[1], centre[2] - 4.5], np.float32), clock=0.04, time=0.0, mobs=[], drops=[],
        arrows=[], inv=[None] * SLOTS, sel=0, cursor=None, bag=False, trade=None, msg="", msg_t=0.0, hurt=0.0,
        spawn_t=0.0, mine=None, swing=0.0, cool=0.0, skills=work.Skills())
    respawn(first=True)
    feet.way.at(game["spawn"], facing(), floor)          # (back to the hub, if this was opened from there)
    if saved is not None:
        game.update({k: saved[k] for k in KEPT}, skills=work.Skills(saved["skills"]))
        say(f"Welcome back. Day {day()} in Blockhaven.")
        return
    give("wood_pickaxe", 1)
    give("apple", 3)
    for kind, home in zip(("peasant", "merchant", "blacksmith"), (huts[0], huts[3], huts[1])):
        spawn_mob(kind, np.array([home[0] + 0.5, home[1], home[2] + 0.5], np.float32), home=home)
    dx, dz = int(centre[0]) + 2, int(centre[2]) - 6      # the stray, a few steps from where you start
    spawn_mob("dog", np.array([dx + 0.5, world.top(dx, dz), dz + 0.5], np.float32), home=(dx, 0, dz))
    say("Welcome to Blockhaven. Night falls in a few minutes: build a shelter or keep a sword ready.")


def respawn(first=False):
    s = game
    s.update(pos=s["spawn"].copy(), vel=np.zeros(3, np.float32), yaw=90.0, pitch=-10.0, hp=20.0, food=20.0,
             tired=0.0, air=10.0, top=float(s["spawn"][1]), ground=True, regen_t=0.0, starve_t=0.0, lava_t=0.0,
             drown_t=0.0, step_t=0.0)
    if not first:
        s["state"] = "play"


# --------------------------------------------------------------------------- inventory

def give(name, n=1):
    """Puts n of an item in the inventory (hotbar first); returns what didn't fit."""
    inv, stack = game["inv"], ITEMS[name]["stack"]
    if name in PRIZES:
        CUPS.unlock(PRIZES[name])
    for i, slot in enumerate(inv):
        if n and slot and slot[0] == name and slot[1] < stack:
            add = min(n, stack - slot[1])
            slot[1] += add
            n -= add
    for i, slot in enumerate(inv):
        if n and slot is None:
            add = min(n, stack)
            inv[i] = [name, add]
            n -= add
    return n


def count(name):
    return sum(slot[1] for slot in game["inv"] if slot and slot[0] == name)


def take(name, n):
    inv = game["inv"]
    for i, slot in enumerate(inv):
        if n and slot and slot[0] == name:
            used = min(n, slot[1])
            slot[1] -= used
            n -= used
            if slot[1] <= 0:
                inv[i] = None


def held():
    slot = game["inv"][game["sel"]]
    return slot[0] if slot else None


def can_pay(cost):
    return all(count(k) >= n for k, n in cost.items())


def near(names, radius=4):
    """Whether any of the named blocks is within radius of you."""
    w, p = game["world"], game["pos"]
    ids = [blocks.id(n) for n in names]
    x0, x1 = max(0, int(p[0]) - radius), int(p[0]) + radius + 1
    z0, z1 = max(0, int(p[2]) - radius), int(p[2]) + radius + 1
    y0, y1 = max(0, int(p[1]) - radius), int(p[1]) + radius + 1
    return bool(np.isin(w.ids[x0:x1, z0:z1, y0:y1], ids).any())


def drop(name, n, pos, fling=1.5):
    game["drops"].append({"item": name, "n": n, "pos": np.array(pos, np.float32), "age": 0.0,
                          "vel": np.array([random.uniform(-fling, fling), 3.0, random.uniform(-fling, fling)],
                                          np.float32)})


def say(text, t=4.0):
    game["msg"], game["msg_t"] = text, t


def sound(name, volume=0.7, pitch=1.0, at=None):
    return procgen.play(name, volume, pitch * random.uniform(0.94, 1.06), at=at, camera=cam if at is not None else None,
                        reach=24)


# --------------------------------------------------------------------------- the player

def hurt(amount, why):
    s = game
    if s["state"] != "play" or amount <= 0:
        return
    amount *= carried.soak()
    s["hp"] -= amount
    s["hurt"] = 0.4
    s["tired"] += 0.1
    sound("hurt", 0.7)
    rumble.play("hurt")
    if s["hp"] <= 0:
        s["hp"] = 0
        s["bag"], s["trade"] = False, None
        prizes.death(lambda: die(why), risen)


def risen():
    # bought back with a nickel (andopy_gui.prizes); out of the void, too
    s = game
    s["hp"] = 20
    if s["pos"][1] < 0:
        s["pos"] = np.array(s["spawn"], np.float32)
        s["vel"] = np.zeros(3, np.float32)


def die(why):
    s = game
    s["state"] = "dead"
    s["why"] = why
    sound("death_cry", 0.9, 0.9)
    rumble.play("fail")
    for i, slot in enumerate(s["inv"]):
        if slot:
            drop(slot[0], slot[1], s["pos"] + (0, 1, 0), 3.0)
            s["inv"][i] = None


def eye():
    return game["pos"] + np.array([0, EYE, 0], np.float32)


def sights():
    """Where the player looks from: their eye, or in a headset their own head, down low or round a corner."""
    return eye() + posture.head(view).astype(np.float32)


def height():
    """How tall the player stands: under a block, if they've crouched low enough, till there's room to get up."""
    s, w = game, game["world"]
    low = posture.low(view)
    tall = 0.95 if low > 0.55 else HEIGHT - low
    x, y, z = (float(c) for c in s["pos"])
    if tall > s.get("tall", HEIGHT) and w.box_solid((x - HALF, y + 0.05, z - HALF), (x + HALF, y + tall, z + HALF)):
        tall = s["tall"]
    if tall < 1.0:
        roof = w.box_solid((x - HALF, y + 0.05, z - HALF), (x + HALF, y + HEIGHT, z + HALF))
        if roof:
            posture.hold(view, EYE - 0.8)
    s["tall"] = tall
    return tall


def facing():
    yaw, pitch = math.radians(game["yaw"]), math.radians(game["pitch"])
    return np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)], np.float32)


def ray_box(o, d, lo, hi):
    t0, t1 = 0.0, 1e9
    for a in range(3):
        if abs(d[a]) < 1e-9:
            if o[a] < lo[a] or o[a] > hi[a]:
                return None
            continue
        ta, tb = (lo[a] - o[a]) / d[a], (hi[a] - o[a]) / d[a]
        t0, t1 = max(t0, min(ta, tb)), min(t1, max(ta, tb))
    return t0 if t0 <= t1 else None


def aimed_mob():
    """The mob you're looking at within reach, and how far."""
    o, d = sights(), facing()
    best = None
    for m in game["mobs"]:
        if m["state"] == "die":
            continue
        vm = gpu["mobs"][m["kind"]]
        t = ray_box(o, d, m["pos"] - (vm.half, 0, vm.half), m["pos"] + (vm.half, vm.height, vm.half))
        if t is not None and t < REACH * 0.8 and (best is None or t < best[1]):
            best = (m, t)
    return best


def break_time(block):
    hard = block.props.get("hardness", 1.0)
    if hard < 0:
        return None
    t = hard * 1.5
    tool = ITEMS[held()]["tool"] if held() else None
    need = block.props.get("tool")
    if tool and tool[0] == need:
        t /= (2.0, 4.0, 6.0)[tool[1]]
    elif need == "pickaxe":
        t *= 3.3
    if block.name in MINING_XP:          # the better your Mining, the quicker rock breaks
        lv = game["skills"].level("mining")
        t *= 1.0 - MINING_SPEED * (lv - 1) / (work.MAX_LEVEL - 1)
    return t


def trained(block, got):
    """Mining xp for breaking rock that gave something; says so when the skill goes up."""
    if block.name not in MINING_XP or not got:
        return None
    up = game["skills"].add("mining", MINING_XP[block.name])
    if up is not None:
        say(f"Mining is now level {up}: rock breaks quicker.")
        sound("skill_up", 0.7)
    return up


def shot(at, way, far, harm):
    """Something from the hub's bag flies: how far off it hits a block or a creature, or None."""
    if not np.all(np.isfinite(at)):
        return None
    hit = game["world"].raycast(at, way, far)
    best, who = hit.distance if hit else None, None
    for m in game["mobs"]:
        if m["state"] == "die" or m["tame"]:
            continue
        vm = gpu["mobs"][m["kind"]]
        t = ray_box(at, way, m["pos"] - (vm.half, 0, vm.half), m["pos"] + (vm.half, vm.height, vm.half))
        if t is not None and t <= far and (best is None or t < best):
            best, who = t, m
    if who is not None:
        strike(who, harm, way)
    return best


def burst(at, reach, harm):
    """And a grenade goes off."""
    rumble.play("explosion")
    for m in list(game["mobs"]):
        to = m["pos"] + (0, 0.7, 0) - at
        d = float(np.linalg.norm(to))
        if m["state"] != "die" and not m["tame"] and d < reach:
            strike(m, harm * (1.0 - 0.6 * d / reach), to / max(d, 0.1))


arms = carried.Arms(view, shot, foe=15.0, burst=burst)       # what's brought along from the hub


def drops_of(block):
    props = block.props
    if "drop" in props and props["drop"] is None:
        return []
    what = props.get("drop", block.name)
    if what == "sapling_chance":
        return [("apple", 1)] if random.random() < 0.12 else []
    if props.get("tool") == "pickaxe":
        tool = ITEMS[held()]["tool"] if held() else None
        if not tool or tool[0] != "pickaxe" or tool[1] < props.get("tier", 0):
            return []
    return [(what, 1)] if what in ITEMS else []


def grip(pos, half, ground):
    """How well feet hold where a body stands: 1 on most ground, a little on ice (Block grip), 1 in the air."""
    under = game["world"].ground(pos, half) if ground else None
    return under.props.get("grip", 1.0) if under else 1.0


def floor(p):
    """How high the blocks under feet at p are, if they're near."""
    x, z = math.floor(p[0]), math.floor(p[2])
    for y in range(math.floor(p[1] + 0.45), math.floor(p[1] - 1.5), -1):
        i = game["world"].get(x, y, z)
        if i > 0 and blocks[i].solid:
            return y + 1.0 if y + 1.0 <= p[1] + 0.45 else None
    return None


def under(q):
    """Whether a place (from the eyes', over the feet) is in water."""
    return game["world"].block(*(int(math.floor(c)) for c in q + (0, EYE, 0))).fluid == "water"


def physics(dt):
    s, w = game, game["world"]
    dx, dy = ctl.look(look)
    s["yaw"] -= dx / pad.scale * 0.3 + (("right" in keys) - ("left" in keys)) * 110 * dt
    s["pitch"] -= dy / pad.scale * 0.3 + (("down" in keys) - ("up" in keys)) * 90 * dt
    s["pitch"] = max(-89.0, min(89.0, s["pitch"]))
    mx, my = move.value
    mx += ("d" in keys) - ("a" in keys)
    my += ("s" in keys) - ("w" in keys)
    yaw = math.radians(s["yaw"])
    fwd, right = np.array([-math.sin(yaw), 0, -math.cos(yaw)]), np.array([math.cos(yaw), 0, -math.sin(yaw)])
    fluids = w.fluids(s["pos"], HALF, HEIGHT)
    wet, burning = "water" in fluids, "lava" in fluids
    # on ice, feet hardly grip: you speed up and slow down slowly, and slide on when you stop
    hold = grip(s["pos"], HALF, s["ground"])
    speed = 1.6 if burning else 2.4 if wet else 4.3 * (1.3 if hold < 0.5 else 1.0)
    speed *= carried.pace() * posture.keys(view, ctl, dt, tap=low_btn.pressed)
    amount = min(1.0, math.hypot(mx, my))
    wish = scene.normalize(fwd * -my + right * mx) * speed * amount if amount > 0.05 else np.zeros(3)
    v = s["vel"]
    k = min(1.0, 60 * hold * dt) if s["ground"] else min(1.0, 8 * dt)
    v[0] += (wish[0] - v[0]) * k
    v[2] += (wish[2] - v[2]) * k
    jumping = jump_btn.held or "space" in keys or "space" in tapped
    if wet or burning:
        v[1] = max(v[1] - 8 * dt, -2.5)
        if jumping:
            v[1] = min(v[1] + 26 * dt, 3.2)
    else:
        v[1] = max(v[1] - GRAVITY * dt, -50.0)
        if jumping and s["ground"]:
            v[1] = JUMP
            s["tired"] += 0.05
    stage = vr.stage(view)
    if wet and stage is not None and stage.world.want:
        turn = stage.world.origin[:3, :3]
        pull = strokes.step(dt, stage.hands, turn, -(turn @ stage.head.R)[:, 2], lambda q: under(s["pos"] + q))
        v += (pull - v) * min(1.0, dt * 6) * (np.abs(pull) > 0.15)
        if strokes.pulled:
            sound("swim_stroke", 0.4)
    else:
        strokes.stop()
    grasped(dt)
    at = feet.step(dt, s["pos"], fwd, wish, jumping, floor)      # up what a hand has hold of, in a headset
    folk.after()
    if at is not None:
        s["pos"], s["vel"], s["ground"], s["top"] = np.asarray(at, s["pos"].dtype), np.zeros(3), True, float(at[1])
        v = s["vel"]
    was_ground = s["ground"]
    pos, hits = w.move(s["pos"], v * dt, HALF, height())
    moved = float(np.hypot(pos[0] - s["pos"][0], pos[2] - s["pos"][2]))
    s["pos"] = pos
    s["ground"] = "ground" in hits
    if "head" in hits and v[1] > 0:
        v[1] = 0
    if s["ground"]:
        fall = s["top"] - pos[1]
        if not was_ground and fall > 3.4 and not wet:
            hurt(int(fall - 3), "You fell too far.")
            sound("footstep_stone", 0.9, 0.6)
        v[1] = 0
        # walk up single blocks by yourself (on a phone, jumping while steering is fiddly)
        if ("x" in hits or "z" in hits) and amount > 0.3 and move.value != (0, 0):
            v[1] = JUMP
    if s["ground"] or wet or burning:
        s["top"] = float(pos[1])
    else:
        s["top"] = max(s["top"], float(pos[1]))
    if s["ground"] and moved > 0:
        s["step_t"] += moved
        if s["step_t"] > 2.0:
            s["step_t"] = 0
            sound("footstep_stone", 0.25 * posture.quiet(view), 1.2)
    # hunger, health, breath, burning
    s["tired"] += dt * 0.025 + moved * 0.012
    while s["tired"] >= 1.0:
        s["tired"] -= 1.0
        s["food"] = max(0.0, s["food"] - 1)
    s["regen_t"] += dt
    if s["food"] >= 16 and s["hp"] < 20 and s["regen_t"] > 3.0:
        s["regen_t"] = 0
        s["hp"] = min(20.0, s["hp"] + 1)
        s["tired"] += 0.5
    if s["food"] <= 0:
        s["starve_t"] += dt
        if s["starve_t"] > 4.0:
            s["starve_t"] = 0
            hurt(1, "You starved.")
    head = w.block(*(int(math.floor(c)) for c in sights()))
    if head.fluid == "water":
        s["air"] -= dt
        if s["air"] < 0:
            s["drown_t"] += dt
            if s["drown_t"] > 1.0:
                s["drown_t"] = 0
                hurt(2, "You drowned.")
    else:
        s["air"] = min(10.0, s["air"] + dt * 4)
    if burning:
        s["lava_t"] += dt
        if s["lava_t"] > 0.5:
            s["lava_t"] = 0
            hurt(4, "You tried to swim in lava.")
    if pos[1] < -5:
        hurt(20, "You fell out of the world.")


def act(dt):
    """Mining, fighting, placing and using."""
    s, w = game, game["world"]
    s["cool"] -= dt
    s["swing"] = max(0.0, s["swing"] - dt * 3)
    for k in range(HOTBAR):
        if str(k + 1) in tapped:
            s["sel"] = k
            arms.away()
    if ctl.wheel and not feet.held:                       # the wheel steps through the hotbar
        s["sel"] = (s["sel"] - int(math.copysign(1, ctl.wheel))) % HOTBAR
        arms.away()
    o, d = sights(), facing()
    hit = w.raycast(o, d, REACH)
    s["target"] = hit
    mob = aimed_mob()
    if mob and hit and hit.distance < mob[1]:
        mob = None
    mining = mine_btn.held or ctl.down(1) or "f" in keys or "f" in tapped
    if arms.step(dt, o, d, mining):
        mining = False
    if mob and mob[0]["tame"] and mining:
        mob = None
    chipping = swung(dt)                                  # (in a headset: with what's in the hand)
    if mining and mob and s["cool"] <= 0:
        m = mob[0]
        it = ITEMS[held()] if held() else None
        strike(m, (it["damage"] if it else 1.0) * carried.strength(), d)
        s["cool"], s["swing"] = 0.45, 1.0
        s["mine"] = None
    elif mining and hit and not mob:
        block = blocks[hit.id]
        need = break_time(block)
        if s["mine"] is None or s["mine"][0] != hit.block:
            s["mine"] = [hit.block, 0.0]
        if need is not None:
            s["mine"][1] += dt
            if s["swing"] <= 0:
                s["swing"] = 1.0
                sound("footstep_stone", 0.3, 1.5)
            if s["mine"][1] >= need:
                breaks(hit.block, np.array(hit.before, float) - hit.block)
    elif not chipping:
        s["mine"] = None
    if place_btn.pressed or ctl.tap(3, "r"):
        place(hit)
    if use_btn.pressed or ctl.tap(2, "t"):
        use(hit, mob)
    if bag_btn.pressed or "e" in tapped:
        s["bag"] = not s["bag"]
        s["trade"] = None


def breaks(at, out):
    """The block at a place comes to bits, which come out the way you got in."""
    s, w = game, game["world"]
    block = w.block(*at)
    got = drops_of(block)
    for name, n in got:
        drop(name, n, np.array(at, np.float32) + 0.5, 1.0)
    trained(block, got)
    w.smash(*at, push=out * 1.3, leave=block.props.get("thaws", "air"))  # broken ice leaves water
    rumble.play("tap")
    CUPS.add("mine")
    if at[1] <= 2:
        CUPS.unlock("deep")
    s["tired"] += 0.025
    sound("footstep_stone", 0.6, 0.8)
    s["mine"] = None


def swung(dt):
    """In a headset, what's in the hand hits who it's swung through, and wears down the block it runs into. Whether
    there's one that it has been at, a moment ago."""
    s, w, b, name = game, game["world"], blows.of(view), held()
    s["chip"] = max(0.0, s.get("chip", 0.0) - dt)
    tool = ITEMS[name]["tool"] if name else None
    if b is None or tool is None or arms.out is not None:
        s["chip"] = 0.0
        return False
    b.hold(None, blows.WEIGHTS[TOOL_WEIGHS[tool[0]]], 1.8, [(LEAN @ (0, y, 0, 1))[:3] for y in TOOL_ENDS[tool[0]]])
    foes = [(m, m["pos"], gpu["mobs"][m["kind"]].half, gpu["mobs"][m["kind"]].height) for m in s["mobs"]
            if m["state"] != "die" and not m["tame"] and MOBS[m["kind"]]["kind"] != "villager"]
    for m, _, power in b.hits(foes):
        strike(m, ITEMS[name]["damage"] * power * carried.strength(), scene.normalize(m["pos"] - s["pos"]))

    def solid(p):
        block = w.block(*(int(math.floor(c)) for c in p))
        return block is not None and block.solid

    got = b.digs(solid)
    if got is not None:
        place_, way, power = got
        at = tuple(int(math.floor(c)) for c in place_ + way * 0.01)
        block = w.block(*at)
        need = break_time(block) if block is not None and block.solid else None
        sound("footstep_stone", 0.5, 1.3, at=place_)
        if need is not None:
            had = s["mine"][1] if s["mine"] is not None and s["mine"][0] == at else 0.0
            s["mine"], s["chip"] = [at, had + 0.75 * power], 3.0
            if s["mine"][1] >= need:
                k = int(np.argmax(np.abs(way)))
                breaks(at, -np.sign(way[k]) * np.eye(3)[k])
    return s["chip"] > 0 and s["mine"] is not None


def guarded(source, harm):
    """What's left of a blow from there, if a tool's held across it in a headset (andopy_gui.blows), and how."""
    b = blows.of(view)
    what = b.guard(source) if b is not None and b.on else None
    return harm * blows.LEFT[what], what


def place(hit):
    s, w = game, game["world"]
    name = held()
    if not name or not hit:
        return
    it = ITEMS[name]
    if it["pour"]:
        return pour(hit)
    if not it["block"]:
        return
    x, y, z = hit.before
    here = w.block(x, y, z)
    if here.solid or not w.inside(x, y, z):
        return
    block = blocks[it["block"]]
    if block.solid:
        lo, hi = np.array([x, y, z], np.float32), np.array([x + 1, y + 1, z + 1], np.float32)
        bodies = [(s["pos"], HALF, HEIGHT)] + [(m["pos"], gpu["mobs"][m["kind"]].half, gpu["mobs"][m["kind"]].height)
                                                for m in s["mobs"]]
        for p, h, ht in bodies:
            if (p[0] + h > lo[0] and p[0] - h < hi[0] and p[2] + h > lo[2] and p[2] - h < hi[2]
                    and p[1] + ht > lo[1] and p[1] < hi[1]):
                return
    w.set(x, y, z, block.name)
    take(name, 1)
    CUPS.add("build")
    rumble.play("tick")
    s["swing"] = 1.0
    sound("ui_click", 0.5, 0.7)


def pour(hit):
    s, w = game, game["world"]
    x, y, z = hit.before
    if w.block(x, y, z).solid:
        return
    w.set(x, y, z, ITEMS[held()]["pour"], 8)
    s["inv"][s["sel"]] = ["pail", 1]
    s["swing"] = 1.0
    sound("potion_drink", 0.5, 0.6)


def use(hit, mob):
    s, w = game, game["world"]
    name = held()
    if mob and MOBS[mob[0]["kind"]]["kind"] == "villager":
        s["trade"], s["bag"] = mob[0], False
        mob[0]["talk"] = 4.0
        return
    if mob and mob[0]["kind"] == "dog":
        return befriend(mob[0], name)
    if name and ITEMS[name]["food"]:
        if s["food"] >= 20:
            say("You're not hungry.", 2)
            return
        s["food"] = min(20.0, s["food"] + ITEMS[name]["food"])
        take(name, 1)
        sound("potion_drink", 0.6, 0.7)
        say(f"You eat the {ITEMS[name]['label']}.", 2)
        return
    if name == "pail":
        wet = w.raycast(sights(), facing(), REACH, fluids=True)
        if wet and blocks[wet.id].fluid:
            if w.level(*wet.block) < 8:
                say("Too shallow to fill a pail.", 2)
                return
            fluid = blocks[wet.id].fluid
            w.set(*wet.block, "air")
            s["inv"][s["sel"]] = [f"{fluid}_pail", 1]
            sound("potion_drink", 0.5, 1.2)
        return
    if name and ITEMS[name]["pour"] and hit:
        return pour(hit)
    if hit and blocks[hit.id].name in ("crafting_table", "furnace"):
        s["bag"] = True


def befriend(m, name):
    """USE on the dog: raw meat makes a stray yours (and heals a hurt one); without it, a word and a pat."""
    if name == "raw_meat" and (not m["tame"] or m["hp"] < MOBS["dog"]["hp"]):
        take(name, 1)
        m["hp"] = MOBS["dog"]["hp"]
        say("The dog wolfs it down." if m["tame"] else "The stray wolfs it down, and decides you'll do. It's yours.")
        m["tame"] = True
        CUPS.unlock("dog")
    elif not m["tame"]:
        say("The stray sniffs at you, hungry. Raw meat might win it over.", 3)
        return sound("whine", 0.6, 0.85, at=m["pos"])
    m["wag"] = 2.0
    sound("bark", 0.6, 0.85, at=m["pos"])


def strike(m, damage, d):
    m["hp"] -= damage
    m["hit"] = 0.25
    m["vel"] += np.array([d[0] * 6, 4.0, d[2] * 6], np.float32)
    spec = MOBS[m["kind"]]
    sound("sword_hit", 0.6, at=m["pos"])
    rumble.play("strike")
    if spec.get("charges"):
        m["angry"] = 12.0
        sound(spec["noise"], 0.8, at=m["pos"])
    elif spec["kind"] == "passive":
        m["flee"] = 5.0
    if spec["kind"] == "villager":
        m["flee"] = 3.0
    if m["hp"] <= 0:
        m["state"], m["t"] = "die", 0.0
        if spec["kind"] == "hostile":
            CUPS.add("hunt")
        sound("death_cry", 0.6, 1.3 if spec["kind"] == "passive" else 0.8, at=m["pos"])
        if "drop" in spec:
            what, lo, hi = spec["drop"]
            n = random.randint(lo, hi)
            if n:
                drop(what, n, m["pos"] + (0, 0.5, 0))


# --------------------------------------------------------------------------- mobs

def spawn_mob(kind, pos, home=None):
    game["mobs"].append({"kind": kind, "pos": pos, "vel": np.zeros(3, np.float32), "yaw": random.uniform(0, 360),
                         "hp": MOBS[kind]["hp"], "t": random.uniform(0, 5), "state": "idle", "timer": 0.0,
                         "cool": 0.0, "hit": 0.0, "flee": 0.0, "want": np.zeros(3, np.float32), "home": home,
                         "talk": 0.0, "ground": False, "lava_t": 0.0, "angry": 0.0, "tame": False,
                         "wag": 0.0, "still": 0.0})


def daylight():
    return float(np.clip(math.sin(game["clock"] * 2 * math.pi) * 3 + 0.3, 0, 1))


def spawning(dt):
    s, w = game, game["world"]
    s["spawn_t"] -= dt
    if s["spawn_t"] > 0:
        return
    s["spawn_t"] = 1.0
    night = daylight() < 0.25
    hostile = sum(1 for m in s["mobs"] if MOBS[m["kind"]]["kind"] == "hostile")
    passive = sum(1 for m in s["mobs"] if MOBS[m["kind"]]["kind"] == "passive")
    a, r = random.uniform(0, 2 * math.pi), random.uniform(18, 34)
    x, z = int(s["pos"][0] + math.cos(a) * r), int(s["pos"][2] + math.sin(a) * r)
    if not w.inside(x, 1, z) or abs(x - s["centre"][0]) + abs(z - s["centre"][2]) < 16:
        return
    y = w.top(x, z)
    under = w.block(x, y - 1, z)
    if night and hostile < 8 and under.solid:
        kind = random.choice(["zombie", "zombie", "skeleton", "spider", "slime"])
        spawn_mob(kind, np.array([x + 0.5, y, z + 0.5], np.float32))
    elif not night and passive < 8 and under.name == "grass":
        kind = random.choice(["boar", "boar", "fox", "fox", "compy", "compy", "ceratopsian"])
        for k in range(3 if kind == "compy" else 1):       # compies go about in threes
            px, pz = x + k % 2, z + k // 2
            if w.inside(px, 1, pz):
                spawn_mob(kind, np.array([px + 0.5, w.top(px, pz), pz + 0.5], np.float32))
    elif hostile < 4:  # caves: dark air with ground under it
        yy = random.randrange(2, max(3, y - 4))
        if w.get(x, yy, z) == 0 and w.get(x, yy + 1, z) == 0 and w.block(x, yy - 1, z).solid \
                and w.light_at(x, yy, z) < 5:
            spawn_mob(random.choice(["zombie", "skeleton", "spider", "slime"]),
                      np.array([x + 0.5, yy, z + 0.5], np.float32))


SMALL = ("fox", "compy", "slime")                         # what a hand can pick up
TOUCHED = ("Yes?", "Oh! You startled me.", "Need something?", "Hm? What is it?")
HELD = ("Let go, please.", "Hey! Hands off.", "All right, all right. I'm coming.", "I can walk by myself, thank you.")


def grasped(dt):
    """In a headset: what comes of a hand on somebody, if the player's chosen that (andopy_gui.handson)."""
    s, about = game, []
    for m in s["mobs"]:
        if m["state"] != "die" and (folk.how(m) or np.linalg.norm(m["pos"] - s["pos"]) < 3.5):
            spec, vm = MOBS[m["kind"]], gpu["mobs"][m["kind"]]
            small = m["kind"] in SMALL
            about.append(handson.around(
                m, m["pos"], m["yaw"], (vm.bounds[1] - vm.bounds[0]) * spec["scale"], grab=not spec.get("charges"),
                light=small, bites=small and spec["kind"] == "hostile",
                lasts=5.0 if spec["kind"] == "villager" else 2.5))
    for e in folk.step(dt, eye(), about):
        m, spec = e.who, MOBS[e.who["kind"]]
        if m["state"] == "die":
            continue
        person, foe = spec["kind"] == "villager", spec["kind"] == "hostile"
        lines = {"touch": TOUCHED, "take": HELD}.get(e.kind)
        if person and lines and s["msg_t"] <= 0:
            say(f"{m['kind'].capitalize()}: {random.choice(lines)}", 2.5)
        if e.kind == "touch":
            if person:
                m["talk"] = max(m["talk"], 3.0)
            elif m["kind"] == "dog":
                m["wag"], m["still"] = 2.0, 0.0
                sound("whine" if not m["tame"] else "bark", 0.4, 1.1, at=m["pos"])
            elif spec.get("charges"):
                sound(spec["noise"], 0.5, at=m["pos"])   # (it warns you, and no more than that)
            elif spec.get("shy"):
                m["flee"] = max(m["flee"], 2.0)
            elif not foe:                                # a calm hand
                m["want"], m["timer"] = np.zeros(3, np.float32), 2.0
        elif e.kind == "take" and "noise" in spec:
            sound(spec["noise"], 0.5, 1.2, at=m["pos"])
        elif e.kind == "bite":
            sound(spec["noise"], 0.6, at=m["pos"])
            hurt(spec["damage"] * 0.5, f"The {m['kind']} bites your hand.")
        elif e.kind == "tap" and person and not s["bag"]:       # as USE does it
            s["trade"], m["talk"] = m, 4.0
        elif e.kind == "tap" and m["kind"] == "dog":
            befriend(m, held())
        if e.kind in ("let", "loose", "tap"):
            m["cool"] = max(m["cool"], 0.8)
            if spec["kind"] == "passive":
                m["flee"] = 3.0


def led(m, dt):
    """What a hand has of somebody: "carry" (they're where it is), "limb" (they come along), or "" (they're free)."""
    s, vm, how = game, gpu["mobs"][m["kind"]], folk.how(m)
    if how == "flies":                                   # thrown: it falls like anything else from here
        m["vel"], how = np.asarray(folk.thrown(m), np.float32), ""
        m["ground"] = False
    elif how == "carry":
        m["pos"], _ = s["world"].move(m["pos"], folk.to(m) - m["pos"], vm.half, vm.height)
        m["vel"], m["ground"] = np.zeros(3, np.float32), False
        m["state"] = "run"
    return how


def dog_wants(m, to, dist):
    """Where your dog goes and what it does: (velocity, clip). It keeps near you, turns up beside you when it's
    left behind, and goes for monsters (and anything charging you) that come close."""
    s, spec = game, MOBS["dog"]
    still = np.zeros(3, np.float32)
    if dist > 28 and s["ground"]:
        m["pos"], m["vel"] = s["pos"].copy(), np.zeros(3, np.float32)
        return still, "idle"
    prey, near = None, 9.0
    for o in s["mobs"]:
        if o["state"] != "die" and (MOBS[o["kind"]]["kind"] == "hostile" or o["angry"] > 0):
            d = float(np.linalg.norm(o["pos"] - s["pos"]))
            if d < near:
                prey, near = o, d
    if prey is not None:
        v = prey["pos"] - m["pos"]
        d = float(math.hypot(v[0], v[2])) + 1e-6
        m["still"] = 0.0
        if d < 0.9 + gpu["mobs"][prey["kind"]].half:
            if m["cool"] <= 0 and abs(v[1]) < 1.6:
                m["cool"] = 0.9
                m["yaw"] = math.degrees(math.atan2(v[0], v[2]))
                sound("growl", 0.5, 1.2, at=m["pos"])
                strike(prey, spec["bite"], (v[0] / d * 0.4, 0, v[2] / d * 0.4))
            return still, "attack"
        return np.array([v[0] / d, 0, v[2] / d], np.float32) * spec["speed"] * 1.6, "run"
    if dist > (2.0 if m["state"] in ("walk", "run") else 3.4):      # sets off later than it stops
        m["still"] = 0.0
        run = dist > 6
        return np.array([to[0] / dist, 0, to[2] / dist], np.float32) * spec["speed"] * (1.6 if run else 1.0), \
            "run" if run else "walk"
    return still, "wag" if m["wag"] > 0 else "sit" if m["still"] > 3 else "idle"


def mob_step(m, dt):
    s, w = game, game["world"]
    spec, vm = MOBS[m["kind"]], gpu["mobs"][m["kind"]]
    m["t"] += dt
    m["cool"] -= dt
    m["hit"] -= dt
    m["flee"] -= dt
    m["talk"] -= dt
    m["angry"] -= dt
    m["wag"] -= dt
    m["still"] += dt
    if m["state"] == "die":
        return m["t"] < 1.2
    to = s["pos"] - m["pos"]
    dist = float(math.hypot(to[0], to[2])) + 1e-6
    if dist > 60 and spec["kind"] not in ("villager", "pet"):
        return False
    if spec["kind"] == "hostile" and daylight() > 0.6 and w.light_at(*(int(c) for c in m["pos"] + (0, 1, 0))) > 12 \
            and dist > 12 and random.random() < dt * 0.1:
        return False  # they fade away by day
    how = led(m, dt)
    if how == "carry":
        return True
    want = np.zeros(3, np.float32)
    clip = "idle"
    alive = s["state"] == "play"
    if dist < spec.get("shy", 0) * posture.quiet(view):
        m["flee"] = max(m["flee"], 1.5)
    if how:                                              # (by a hand, and no mind of its own meanwhile)
        want, m["talk"] = folk.pull(m, m["pos"]).astype(np.float32), 0.2
        clip = "walk" if np.any(want) else "idle"
    elif m["tame"]:
        want, clip = dog_wants(m, to, dist)
        dist = 1e9                                          # it may have just turned up beside you
    elif (spec["kind"] == "hostile" or m["angry"] > 0) and alive and \
            dist < 18 * (1.0 if m["state"] == "run" else posture.quiet(view)):
        if spec.get("ranged") and dist < 11:
            low = posture.low(view)
            if m["cool"] <= 0 and w.raycast(m["pos"] + (0, 1.5, 0), to + (0, 0.2 - low, 0), dist) is None:
                d = scene.normalize(to + np.array([0, EYE - 1.5 - low + dist * 0.06, 0], np.float32))
                s["arrows"].append({"pos": m["pos"] + np.array([0, 1.5, 0], np.float32), "vel": d * 16, "t": 0.0})
                m["cool"] = 2.0
                sound("bow_shot", 0.5, at=m["pos"])
                clip = "attack"
            if dist < 5:
                want = -to / dist * spec["speed"]  # back off a little
        else:
            want = to / dist * spec["speed"] * (2.0 if m["angry"] > 0 else 1.0)
            clip = "run"
        if dist < 1.0 + vm.half and abs(to[1]) < 1.6 and m["cool"] <= 0 and not spec.get("ranged"):
            harm, what = guarded(m["pos"] + (0, 0.7 * vm.height, 0), spec["damage"])
            hurt(harm, f"A {m['kind']} got you.")
            if what is None:
                s["vel"] += np.array([to[0] / dist * 5, 3.5, to[2] / dist * 5], np.float32)
            else:
                m["vel"] -= np.array([to[0] / dist * 4, -2.0, to[2] / dist * 4], np.float32)
            m["cool"] = 1.0 + (blows.REELS if what == "parry" else 0.0)
            m["state"], m["t"] = "attack", 0.0
    elif m["flee"] > 0:
        want = -to / dist * spec["speed"] * 1.6
        clip = "run"
    else:
        m["timer"] -= dt
        if m["timer"] <= 0:
            m["timer"] = random.uniform(2, 6)
            if random.random() < 0.6:
                a = random.uniform(0, 2 * math.pi)
                m["want"] = np.array([math.cos(a), 0, math.sin(a)], np.float32) * spec["speed"] * 0.6
            else:
                m["want"] = np.zeros(3, np.float32)
            home = m["home"]
            if home is not None and math.hypot(m["pos"][0] - home[0], m["pos"][2] - home[2]) > 7:
                back = np.array([home[0] - m["pos"][0], 0, home[2] - m["pos"][2]], np.float32)
                m["want"] = scene.normalize(back).astype(np.float32) * spec["speed"] * 0.6
        want = m["want"]
        if m["talk"] > 0:
            want = np.zeros(3, np.float32)
        if np.any(want):
            clip = "walk"
    if m["talk"] > 0:
        m["yaw"] = math.degrees(math.atan2(to[0], to[2]))
    elif np.any(want):
        target = math.degrees(math.atan2(want[0], want[2]))
        m["yaw"] += ((target - m["yaw"] + 180) % 360 - 180) * min(1.0, dt * 8)
    v = m["vel"]
    fluids = w.fluids(m["pos"], vm.half, vm.height)
    hop = spec.get("hops")
    # on ice they slide like you do: slow to start, slow to stop or turn, knocked back further
    hold = grip(m["pos"], vm.half, m["ground"])
    k = min(1.0, dt * (min(8.0, 60 * hold) if m["ground"] else 2))
    if not hop or not m["ground"]:
        v[0] += (want[0] - v[0]) * k
        v[2] += (want[2] - v[2]) * k
    else:
        v[0] *= 1 - 0.5 * min(1.0, 60 * hold * dt)
        v[2] *= 1 - 0.5 * min(1.0, 60 * hold * dt)
    if fluids:
        v[1] = min(v[1] + 20 * dt, 2.0) if "water" in fluids else max(v[1] - 6 * dt, -2.0)
    else:
        v[1] = max(v[1] - GRAVITY * dt, -40)
    pos, hits = w.move(m["pos"], v * dt, vm.half, vm.height)
    m["ground"] = "ground" in hits
    if m["ground"] and np.any(want):
        treads.step(id(m), pos, "footstep_grass", vm.height / 1.8)
    if m["ground"]:
        v[1] = 0
        if hop and np.any(want) and random.random() < dt * 2:
            v[1] = 6.5
            v[0], v[2] = want[0] * 1.6, want[2] * 1.6
        elif ("x" in hits or "z" in hits) and np.any(want):
            v[1] = JUMP * 0.95
    if "lava" in fluids:
        m["lava_t"] += dt
        if m["lava_t"] > 0.5:
            m["lava_t"] = 0
            strike(m, 4, np.zeros(3))
    m["pos"] = pos
    if m["state"] == "attack":
        if m["t"] > 0.5:
            m["state"] = "idle"
    else:
        m["state"] = clip
    return True


def arrows_step(dt):
    s, w, blade = game, game["world"], blows.of(view)
    keep = []
    for a in s["arrows"]:
        a["t"] += dt
        a["vel"][1] -= 9.8 * dt
        was, a["pos"] = a["pos"], a["pos"] + a["vel"] * dt
        p = a["pos"]
        what = blade.stops(was, p) if blade is not None and blade.on and not a.get("back") else None
        if what == "block":
            continue
        if what == "parry":                               # (met with a swing, it goes back where it came from)
            a.update(vel=-a["vel"] * 1.2, back=True, t=0.0)
            keep.append(a)
            continue
        if a["t"] > 4 or w.block(*(int(math.floor(c)) for c in p)).solid:
            continue
        if a.get("back"):
            hit = next((m for m in s["mobs"] if m["state"] != "die" and all(
                np.abs(p - m["pos"] - (0, gpu["mobs"][m["kind"]].height / 2, 0)) <
                np.array((0.15, 0.1, 0.15)) + (gpu["mobs"][m["kind"]].half, gpu["mobs"][m["kind"]].height / 2,
                                               gpu["mobs"][m["kind"]].half))), None)
            if hit is not None:
                strike(hit, 4.0, scene.normalize(a["vel"]))
            else:
                keep.append(a)
            continue
        me = s["pos"]
        if abs(p[0] - me[0]) < HALF + 0.1 and abs(p[2] - me[2]) < HALF + 0.1 and \
                me[1] < p[1] < me[1] + HEIGHT - posture.low(view):
            hurt(2, "A skeleton shot you.")
            sound("arrow_hit", 0.6)
            continue
        keep.append(a)
    s["arrows"] = keep


def drops_step(dt):
    s, w = game, game["world"]
    keep = []
    for d in s["drops"]:
        d["age"] += dt
        d["vel"][1] = max(d["vel"][1] - GRAVITY * dt, -30)
        d["pos"], hits = w.move(d["pos"], d["vel"] * dt, 0.12, 0.25)
        if "ground" in hits:
            d["vel"] *= np.array([0.8, 0, 0.8], np.float32)
        if s["state"] == "play" and d["age"] > 0.6 and np.linalg.norm(d["pos"] - (s["pos"] + (0, 0.8, 0))) < 2.0:
            left = give(d["item"], d["n"])
            if left < d["n"]:
                sound("coin" if d["item"] == "coin" else "ui_click", 0.5, 1.4)
            d["n"] = left
        if d["n"] > 0 and d["age"] < 300:
            keep.append(d)
    s["drops"] = keep


def weather_sounds(dt):
    """Thunder for each bolt (it comes later the further off it struck); rain on the roof under cover, and
    everything quieter underground."""
    s, w = game, game.get("world")
    for distance in SKY.take_strikes():
        WEATHER_SOUNDS.thunder(distance)
    rain, wind = SKY.sound_levels()
    sheltered = muffled = 0.0
    if w is not None and s["state"] == "play":
        e = eye()
        x, y, z = (int(math.floor(c)) for c in e)
        sheltered = 1.0 if w.top(x, z, solid=False) > y + 1 else 0.0
        muffled = float(np.clip((10 - w.sky_light_at(x, y, z)) / 8.0, 0.0, 1.0))
    WEATHER_SOUNDS.update(dt, rain, wind, sheltered, muffled)


SNOW_RATE = 1 / 25.0   # layers a column gains a second in a heavy snowfall (sixteen make a block)
DRY_RATE = 1 / 60.0    # how often a puddle (snow melted away) dries a level a second, in the midday sun


def settle_snow(dt):
    """Snow lands round the player while it snows, a sixteenth of a block at a time, and still water
    freezes over (in batches, so chunks are remeshed now and then, not every frame); rain washes the layers
    away and thaws the ice, the midday sun slowly melts them, and torches and lava melt what's near them.
    Snow melting away leaves puddles, which dry up when it isn't raining (faster in the sun)."""
    s, w = game, game.get("world")
    if w is None or s["state"] != "play":
        return
    s["snow_t"] = s.get("snow_t", 0.0) + dt
    if s["snow_t"] < 1.5:
        return
    t, s["snow_t"] = s["snow_t"], 0.0
    r = 40
    x, z = int(s["pos"][0]), int(s["pos"][2])
    box = (x - r, z - r, x + r, z + r)
    columns = (2 * r) ** 2
    w.thaw(box)
    if SKY.snow and SKY.precip > 0.15:
        w.snow(int(columns * SNOW_RATE * SKY.precip * t), box)
    elif SKY.precip > 0.15 or daylight() > 0.8:
        rate = SNOW_RATE * (SKY.precip if SKY.precip > 0.15 else 0.1)
        w.snow(int(columns * rate * t), box, melt=True)
    if SKY.precip <= 0.15:
        w.dry(int(columns * DRY_RATE * (0.25 + daylight()) * t), box)


def step(dt):
    s = game
    s["time"] += dt
    clock, s["clock"] = s["clock"], (s["clock"] + dt / DAY) % 1.0
    if s["clock"] < clock and s["state"] == "play":            # morning, and still here
        CUPS.unlock("night")
        CUPS.add("week")
    SKY.step(dt)
    weather_sounds(dt)
    settle_snow(dt)
    s["msg_t"] -= dt
    s["hurt"] = max(0.0, s["hurt"] - dt)
    if s["state"] == "play":
        s["world"].bits.hands(view)                            # in a headset, a grip picks up a little cube
        physics(dt)
        if not s["bag"] and s["trade"] is None:
            act(dt)
        elif bag_btn.pressed or "e" in tapped or "escape" in tapped:
            s["bag"], s["trade"] = False, None
    spawning(dt)
    s["mobs"] = [m for m in s["mobs"] if mob_step(m, dt)]
    arrows_step(dt)
    drops_step(dt)
    s["world"].step(dt)
    who = [(s["pos"], HALF, HEIGHT)] + [(m["pos"], gpu["mobs"][m["kind"]].half, gpu["mobs"][m["kind"]].height)
                                        for m in s["mobs"] if abs(m["pos"] - s["pos"]).max() < 24]
    s["world"].bits.step(dt, who)                              # what broken blocks burst into: kicked about


# --------------------------------------------------------------------------- drawing

def item_matrix(name, matrix, size):
    """matrix for drawing an item size metres across, centred on matrix's origin."""
    show = ITEMS[name]["show"]
    if show[0] == "block":
        return matrix @ scene.scale(size * 0.7)
    vm = gpu["models"][show]
    mid = (vm.bounds[0] + vm.bounds[1]) / 2
    return matrix @ scene.scale(size / vm.size) @ scene.translate(*(-mid))


def draw_item(r, name, matrix, size=0.4, light=1.0):
    show = ITEMS[name]["show"]
    m = item_matrix(name, matrix, size)
    if show[0] == "block":
        r.draw_block(show[1], m, light)
    else:
        gpu["models"][show].draw(r, m, light=light)


def icon_pose(vm):
    """Turns a model so its broad side faces the camera (down -z) and its long side lies corner to corner."""
    ext = vm.bounds[1] - vm.bounds[0]
    thin, long_axis = int(np.argmin(ext)), int(np.argmax(ext))
    face = (scene.rotate_y(90), scene.rotate_x(90), np.identity(4, np.float32))[thin]
    along = face[:3, :3] @ np.eye(3)[long_axis]
    roll = 45 - math.degrees(math.atan2(along[1], along[0]))
    return scene.rotate_x(12) @ scene.rotate_y(-18) @ scene.rotate_z(roll) @ face


def icon(name):
    """The item's icon: a texture id, drawn once into a render target."""
    if name in gpu["icons"]:
        return gpu["icons"][name]
    r = gpu["r"]
    target = scene.RenderTarget(ICON, ICON)
    show = ITEMS[name]["show"]
    if show[0] == "block":
        icam = scene.Camera(position=(2.2, 1.8, 2.2), target=(0, 0, 0), fov=30, near=0.1, far=20)
        m = np.identity(4, np.float32)
    else:
        icam = scene.Camera(position=(0, 0, 3.2), target=(0, 0, 0), fov=30, near=0.1, far=20)
        m = icon_pose(gpu["models"][show])
    frame = SimpleNamespace(width=ICON, height=ICON)
    with target:
        scene.clear((0, 0, 0, 0))
        r.begin(icam, frame, fog=1000)
        draw_item(r, name, m, 1.05 if show[0] == "model" else 1.0, 1.35)
        r.end()
    gpu["icons"][name] = target
    return target


def draw_world(f):
    s, r, w = game, gpu["r"], game["world"]
    e = eye() - np.array([0, posture.sink(view), 0], np.float32)
    cam.position = e
    cam.target = e + facing()
    sky = SKY.at(s["clock"])  # colours, sun, moon, stars, clouds and weather for the hour
    scene.clear((*sky.fog, 1))
    w.daylight = w.day_level(sky.daylight)  # dims sky light, not torch or lava light (the shader draws it)
    r.begin(cam, f, sky=sky.fog, sun=sky.sun, daylight=sky.daylight, fog=70 * sky.visibility)
    r.draw_sky(sky)
    r.draw_world(w)
    r.draw_weather(sky, w)
    for d in s["drops"]:
        p = d["pos"] + (0, 0.25 + 0.06 * math.sin(s["time"] * 3 + d["age"]), 0)
        light = w.light_rgb(d["pos"], r.time)   # torch colour and flicker, as on the blocks round it
        draw_item(r, d["item"], scene.translate(*p) @ scene.rotate_y(s["time"] * 80 + d["age"] * 30), 0.32, light)
    for m in s["mobs"]:
        if np.linalg.norm(m["pos"] - s["pos"]) > 50:
            continue
        spec, vm = MOBS[m["kind"]], gpu["mobs"][m["kind"]]
        light = w.light_rgb(m["pos"] + (0, 0.5, 0), r.time)
        if m["hit"] > 0:
            light *= 2.2
        clip = m["state"] if m["state"] in vm.clips else "idle"
        t = m["t"]
        if clip == "die":
            t = min(t, vm.clip_length("die") - 1e-3)
        vm.draw(r, procgen.yaw_matrix(*m["pos"], m["yaw"]) @ scene.scale(spec["scale"]), clip=clip, time=t,
                light=light)
    for a_ in s["arrows"]:
        d = scene.normalize(a_["vel"])
        yaw, pitch = math.degrees(math.atan2(d[0], d[2])), math.degrees(math.asin(max(-1, min(1, d[1]))))
        draw_item(r, "stick", scene.translate(*a_["pos"]) @ scene.rotate_y(yaw) @ scene.rotate_x(90 - pitch), 0.5)
    feet.way.draw(cam, f, 0.25 + 0.65 * sky.daylight, fog=(sky.fog, 30, 70 * sky.visibility))
    hit = s.get("target")
    if hit and s["state"] == "play":
        mine = s["mine"]
        k = mine[1] / max(1e-3, break_time(blocks[hit.id]) or 1e9) if mine and mine[0] == hit.block else 0
        r.draw_outline(hit.block, (k, 0, 0, 0.55 + 0.45 * k))
    if s["state"] == "play" and s.get("chip") and s["mine"] and (not hit or hit.block != s["mine"][0]):
        k = min(1.0, s["mine"][1] / max(1e-3, break_time(w.block(*s["mine"][0])) or 1e9))      # what a swing's been at
        r.draw_outline(s["mine"][0], (k, 0, 0, 0.55 + 0.45 * k))
    # what you hold, in front of the camera and never inside a wall
    name = held()
    if s["state"] == "play" and arms.draw(cam, f, 0.25 + 0.65 * sky.daylight):
        name = None
    if s["state"] == "play" and name and in_hand(r, name, e):
        name = None
    if name and s["state"] == "play":
        g.glClear(g.GL_DEPTH_BUFFER_BIT)
        inv_view = np.linalg.inv(np.asarray(cam.view_matrix(), np.float32))
        sw = math.sin(s["swing"] * math.pi)
        bob = math.sin(s["step_t"] * math.pi) * 0.02
        light = np.maximum(0.2, w.light_rgb(e, r.time))
        hand = inv_view @ scene.translate(0.42, -0.36 + bob - sw * 0.1, -0.7 + sw * 0.1) @ scene.rotate_x(-sw * 50)
        if ITEMS[name]["show"][0] == "block":
            r.draw_block(ITEMS[name]["show"][1], hand @ scene.rotate_y(30) @ scene.scale(0.28), light)
        else:
            draw_item(r, name, hand @ scene.rotate_y(-80) @ scene.rotate_z(30), 0.45, light)
    r.end()


def in_hand(r, name, e):
    """In a headset what's held is in the player's own hand, as big as it is. Whether there is one."""
    through = scene.through
    m = through.carry(1, swings=True) if hasattr(through, "carry") else None
    if m is None:
        return False
    through.fits(np.asarray(LEAN, float))
    m = (m @ LEAN).astype(np.float32)
    light = np.maximum(0.2, game["world"].light_rgb(e, r.time))
    tool = ITEMS[name]["tool"]
    if tool is None:
        draw_item(r, name, m @ scene.translate(0, 0.09, 0), 0.2, light)
    elif tool[0] == "shovel":                             # (its blade's at the other end of a long handle)
        gpu["models"][ITEMS[name]["show"]].draw(r, m @ scene.rotate_x(180) @ scene.scale(0.75), light=light)
    else:
        gpu["models"][ITEMS[name]["show"]].draw(r, m @ scene.rotate_y(180), light=light)
    return True


def slot_button(i, size=44):
    """One inventory slot as an image button; returns whether it was clicked."""
    slot = game["inv"][i]
    imgui.push_id(i)
    if slot:
        clicked = imgui.image_button("slot", icon(slot[0]).texture.id, (size, size), (0, 1), (1, 0),
                                     (0.1, 0.1, 0.12, 0.8))
    else:
        clicked = imgui.button("##empty", (size + 8, size + 8))
    p0, p1 = imgui.get_item_rect_min(), imgui.get_item_rect_max()
    dl = imgui.get_window_draw_list()
    if slot:
        mark = ITEMS[slot[0]]["mark"]
        if mark:
            dl.add_rect_filled((p0[0] + 4, p0[1] + 4), (p0[0] + 11, p0[1] + 11), imgui.color_u32(*mark, 1.0))
        if slot[1] > 1:
            dl.add_text((p1[0] - 20, p1[1] - 17), imgui.color_u32(1, 1, 1, 1), str(slot[1]))
        if imgui.is_item_hovered():
            imgui.set_tooltip(ITEMS[slot[0]]["label"])
    if i == game["sel"]:
        dl.add_rect(p0, p1, imgui.color_u32(1, 1, 0.4, 1), 3, 3)
    imgui.pop_id()
    return clicked


def hud(f):
    s = game
    w, h = f.width, f.height
    dl = pause.draw_list()
    if s["hurt"] > 0:
        dl.add_rect_filled((0, 0), (w, h), imgui.color_u32(0.8, 0, 0, s["hurt"] * 0.8))
    if game["world"].block(*(int(math.floor(c)) for c in sights())).fluid == "water":
        dl.add_rect_filled((0, 0), (w, h), imgui.color_u32(0.1, 0.25, 0.6, 0.35))
    cx, cy = scene.middle(w, h)
    dl.add_line((cx - 10, cy), (cx + 10, cy), imgui.color_u32(1, 1, 1, 0.8), 2)
    dl.add_line((cx, cy - 10), (cx, cy + 10), imgui.color_u32(1, 1, 1, 0.8), 2)
    buttons = ((jump_btn, "JUMP"), (mine_btn, "MINE"), (place_btn, "PLACE"), (use_btn, "USE"), (bag_btn, "BAG"),
               (low_btn, "UP" if posture.crouched(view) else "CROUCH"))
    for btn, label in buttons if ctl.touch else ():
        x0, y0, x1, y1 = btn.rect()
        dl.add_circle_filled(((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.36,
                             imgui.color_u32(1, 1, 1, 0.25 if btn.held else 0.12))
        dl.add_text(((x0 + x1) / 2 - 4 * len(label), (y0 + y1) / 2 - 7), imgui.color_u32(1, 1, 1, 0.85), label)
    # status
    imgui.set_next_window_pos((10, 10))
    imgui.set_next_window_bg_alpha(0.45)
    imgui.begin("status", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                | imgui.WindowFlags_.no_inputs)
    imgui.push_style_color(imgui.Col_.plot_histogram, (0.85, 0.15, 0.15, 1))
    imgui.progress_bar(s["hp"] / 20, (200, 0), f"health {int(s['hp'])}")
    imgui.pop_style_color()
    imgui.push_style_color(imgui.Col_.plot_histogram, (0.8, 0.55, 0.2, 1))
    imgui.progress_bar(s["food"] / 20, (200, 0), f"food {int(s['food'])}")
    imgui.pop_style_color()
    if s["air"] < 10:
        imgui.push_style_color(imgui.Col_.plot_histogram, (0.3, 0.6, 1.0, 1))
        imgui.progress_bar(max(0.0, s["air"]) / 10, (200, 0), "air")
        imgui.pop_style_color()
    hour = (s["clock"] * 24 + 6) % 24
    imgui.text(f"{int(hour):02d}:{int(hour % 1 * 60):02d}  {'day' if daylight() > 0.3 else 'night'}  {SKY.weather}")
    if s["msg_t"] > 0:
        imgui.text_wrapped(s["msg"])
    imgui.end()
    # hotbar
    size = 44
    imgui.set_next_window_pos((w / 2, h - 6), imgui.Cond_.always, (0.5, 1.0))
    imgui.set_next_window_bg_alpha(0.4)
    imgui.begin("hotbar", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                | imgui.WindowFlags_.no_move)
    for i in range(HOTBAR):
        if i:
            imgui.same_line()
        if slot_button(i, size):
            s["sel"] = i
    imgui.end()


def window(title, width, height=0.0):
    """A centred window width pixels wide (at most the screen's) and height of the screen tall (0: fit)."""
    f = gpu["frame"]
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((min(width, f.width * 0.95), f.height * height))
    return imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                       | imgui.WindowFlags_.no_resize)


def cost_text(cost):
    return " + ".join(f"{n} {ITEMS[k]['label']}" for k, n in cost.items())


def bag():
    s = game
    window("Bag and crafting", 640, 0.94)
    imgui.text("Tap a slot to pick it up, then another to put it there.")
    for row in range(SLOTS // HOTBAR):
        for col in range(HOTBAR):
            i = ((row + 1) % (SLOTS // HOTBAR)) * HOTBAR + col  # the hotbar is the bottom row
            if col:
                imgui.same_line()
            if slot_button(i, 36):
                s["cursor"], s["inv"][i] = s["inv"][i], s["cursor"]
                if s["cursor"] and s["inv"][i] and s["cursor"][0] == s["inv"][i][0]:
                    room = ITEMS[s["inv"][i][0]]["stack"] - s["inv"][i][1]
                    moved = min(room, s["cursor"][1])
                    s["inv"][i][1] += moved
                    s["cursor"][1] -= moved
                    if s["cursor"][1] <= 0:
                        s["cursor"] = None
    if s["cursor"]:
        imgui.text(f"Holding {s['cursor'][1]} {ITEMS[s['cursor'][0]]['label']}")
    sk = s["skills"]
    imgui.text(f"Mining level {sk.level('mining')}")
    imgui.same_line()
    imgui.progress_bar(sk.progress("mining"), (-1, 0), f"{sk.xp['mining']} xp")
    stations = {None, "table" if near(["crafting_table"]) else None, "furnace" if near(["furnace"]) else None}
    imgui.separator_text("Craft")
    imgui.text_disabled("Near a crafting table: tools and more. Near a furnace: smelting (it burns coal).")
    imgui.begin_child("recipes", (0, -50))
    for k, (where, need, out, n) in enumerate(RECIPES):
        if where not in stations:
            continue
        ok = can_pay(need)
        imgui.push_id(k)
        if not ok:
            imgui.begin_disabled()
        if imgui.button("Make", (70, 0)):
            for name, c in need.items():
                take(name, c)
            left = give(out, n)
            if left:
                drop(out, left, s["pos"] + (0, 1, 0))
            sound("ui_click", 0.6)
        if not ok:
            imgui.end_disabled()
        imgui.same_line()
        imgui.text(f"{n} {ITEMS[out]['label']}  <-  {cost_text(need)}")
        imgui.pop_id()
    imgui.end_child()
    if imgui.button("Close", (-1, 40)):
        s["bag"] = False
    imgui.end()
    if not s["bag"] and s["cursor"]:
        left = give(*s["cursor"])
        if left:
            drop(s["cursor"][0], left, s["pos"] + (0, 1, 0))
        s["cursor"] = None


def trade():
    s = game
    m = s["trade"]
    m["talk"] = 2.0
    window(f"The {m['kind']}", 520)
    imgui.text_wrapped({"peasant": "Fresh from the orchard! Coins, or meat if you've got it.",
                        "merchant": "Glass, lamps, pails. And I'll buy coal.",
                        "blacksmith": "Iron's my trade. Bring coins or ore."}[m["kind"]])
    imgui.text(f"You have {count('coin')} coins.")
    for k, (cost, out, n) in enumerate(TRADES[m["kind"]]):
        imgui.push_id(k)
        ok = can_pay(cost)
        if not ok:
            imgui.begin_disabled()
        if imgui.button("Trade", (80, 0)):
            for name, c in cost.items():
                take(name, c)
            left = give(out, n)
            if left:
                drop(out, left, s["pos"] + (0, 1, 0))
            sound("coin", 0.7)
            CUPS.unlock("trade")
        if not ok:
            imgui.end_disabled()
        imgui.same_line()
        imgui.text(f"{n} {ITEMS[out]['label']}  for  {cost_text(cost)}")
        imgui.pop_id()
    if imgui.button("Goodbye", (-1, 40)) or np.linalg.norm(m["pos"] - s["pos"]) > 6 or m["state"] == "die":
        s["trade"] = None
    imgui.end()


def draw(f):
    gpu["frame"] = f
    dt = min(f.dt, 0.05)
    state = game["state"]
    free = not game.get("bag") and game.get("trade") is None
    ctl.update(playing=state == "play" and free and not pause.on)
    if state == "loading":
        loader = game["loader"]   # held here: the world's build replaces game's contents (loader too)
        if not loader.run() and game["state"] == "loading":
            loader.screen(f, ui, (0.05, 0.07, 0.1, 1), TITLE)
            ctl.end_frame()
            return
        state = game["state"]
    if state in ("play", "dead"):
        if state == "dead" or not pause.step(free):
            step(dt)
        if auto.due(dt):
            save_game()
        draw_world(f)
    else:
        scene.clear((0.08, 0.12, 0.18, 1))
    ui.new_frame(f)
    if state == "play":
        hud(f)
        if game["bag"]:
            bag()
        elif game["trade"] is not None:
            trade()
        elif free and pause.window(f) == "leave":      # (a bag shut this frame: the pause waits for the next)
            save_game()
            game["state"] = "menu"
    elif state == "dead":
        window("You died", 420)
        imgui.text_wrapped(game.get("why", ""))
        imgui.text_wrapped("Your things are where you fell.")
        if imgui.button("Wake up in the village", (-1, 48)):
            respawn()
        imgui.end()
    else:
        window(TITLE, 480)
        imgui.text_wrapped("A world of blocks to dig and build in: generated hills, caves, rivers and a village. "
                           "Craft tools, smelt ore, keep fed, and keep out of the dark at night.")
        _, menu["seed"] = imgui.input_int("world seed", menu["seed"])
        controls.option(ctl)
        CUPS.menu()
        imgui.text_wrapped(how_to_play())
        pick = saves.menu(slot, "Start")
        if pick:
            saved = slot.read() if pick == "continue" else None
            game["state"] = "loading"
            game["loader"] = procgen.Loader(new_world(saved["seed"] if saved else menu["seed"], saved),
                                            "Opening your world" if saved else "Making a world")
        imgui.end()
    ctl.hint(f)
    ui.render()
    ctl.end_frame()


try:
    gl.run(view, draw)
finally:
    save_game()  # the window closed
