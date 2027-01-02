"""Crypt Crawler: a first-person dungeon game on levels generated as you go (procibattle's dungeon
generator and kit, drawn with andopy_gui.procgen). The creatures, your staff and the arms that hold it,
the sparks, the blood and cracks on the floor, every sound and the music are generated too.

Left thumb: move. Right thumb: look. FIRE casts a bolt from your staff, USE opens chests, JUMP jumps, WARD raises a
bubble of blue force round you for a few seconds: blows and spikes burst against it in blue flame until it
breaks, then it needs time to come back. The II button (P or Esc; Start on a gamepad) pauses. Where you've got to is
kept at the top of each stair, and the menu says how fierce the creatures are.
Keyboard and mouse (pick it on the menu; Chromebooks and PCs): WASD or arrows to move, the mouse to look,
left button to fire, right button or F to use, space to jump, middle button or R for the ward; Esc frees the
mouse. (Without the mouse, space fires and C jumps.) In a headset, squeeze a grip on anything that juts out to hold on
to it, and climb. Its options let you take hold of the creatures, too: a slime can be picked up and thrown.
Find the stairs down (the minimap marks them once you've seen them) to go deeper.
"""
import math
import random

import numpy as np
from andopy_gui import afoot, awards, carried, controls, ears, gl, handson, imgui, pausing, prizes, procgen, rumble
from andopy_gui import saves
from andopy_gui import scene, touch
from andopy_gui import hud as hudkit
from andopy_gui import posture, wayback
import andopy_texel as tx
from procibattle import adaptive, shields
from procibattle import dungeon as layouts
from procibattle.kits import dungeon as kit
from procibattle.mesh import Mesh as PMesh
from procibattle.views import without_parts

C = layouts.CELL
EYE, RADIUS = 1.6, 0.3
FOES = [  # asset, variant, hp, speed, damage, decal it bleeds: tougher ones come deeper down
    ("creatures/slime", "slime", 2, 2.0, 6, "slime"), ("creatures/undead", "skeleton", 3, 3.0, 7, "crack"),
    ("creatures/humanoid", "goblin", 3, 3.4, 7, "blood_splat"),
    ("creatures/bug", "giant_spider", 4, 3.6, 9, "slime"),
    ("creatures/undead", "skeleton_warrior", 5, 2.6, 11, "crack"),
    ("creatures/humanoid", "orc", 6, 2.6, 13, "blood_splat"),
]
FLOOR_MARKS = ["crack", "moss", "puddle", "dirt", "blood_pool", "claw_marks", "rune_circle"]
LIGHTS = {"candles": ((1.0, 0.75, 0.4), 5.0), "brazier": ((1.4, 0.8, 0.35), 10.0), "campfire": ((1.4, 0.8, 0.3), 10.0),
          "sconce": ((1.2, 0.7, 0.35), 8.0), "crystals": ((0.4, 0.6, 1.3), 6.0), "glowshrooms": ((0.3, 1.0, 1.0), 5.0),
          "rune": ((0.7, 0.4, 1.4), 6.0), "altar": ((1.0, 0.8, 0.5), 6.0), "lantern": ((1.1, 0.9, 0.5), 7.0),
          "support": ((1.1, 0.9, 0.5), 7.0)}
CUPS = awards.Awards("fps_crypt", [
    awards.Award("down", "Deeper", "Find the stairs down", icon="dungeon"),
    awards.Award("five", "Five Floors Under", "Reach depth 5", icon="down"),
    awards.Award("ten", "Where the Torches End", "Reach depth 10", icon="danger"),
    awards.Award("whole", "Ghost of the Halls", "Clear a floor without a scratch", icon="health"),
    awards.Award("sweep", "Nobody Left", "Fell every foe on a floor", icon="sword"),
    awards.Award("chests", "Lid Lifter", "Open 25 chests", icon="chest", goal=25),
    awards.Award("gold", "Heavy Pockets", "Carry 500 gold out of one descent", icon="gold", goal=500),
    awards.Award("kills", "Crypt Keeper", "Fell 200 foes", icon="attack", goal=200)])
DYNAMIC = {"chest", "gold", "spikes"}  # props the game moves or takes away; doors too

view = gl.window("Crypt Crawler")
ui = imgui.Renderer(view)
pad = touch.layer(view)
fire_btn = pad.button((0.8, 0.6, 1, 1), name="fire")      # buttons first: they win over the look area
use_btn = pad.button((0.8, 0.35, 1, 0.58), name="use")
ward_btn = pad.button((0.62, 0.72, 0.8, 1), name="ward")
jump_btn = pad.button((0.62, 0.46, 0.8, 0.7), name="jump")
low_btn = pad.button((0.47, 0.8, 0.61, 1), name="crouch")
move = pad.stick((0, 0.3, 0.45, 1), radius=70)
look = pad.drag((0.45, 0.12, 1, 1))
cam = scene.Camera(fov=72, near=0.03, far=40)
steps = ears.Steps(cam)                          # the footsteps of what comes for you, behind you too
ctl = controls.Controls(view)  # touch, or keyboard and mouse (the mouse looks, locked to the view in play)
ctl.pads.bind({"rt": ("@fire", "Fire"), "a": ("c", "Jump"), "x": ("@use", "Use"), "b": ("@ward", "Ward"),
               "ls": ("z", "Crouch"), "start": ("@pause", "Pause")})  # a gamepad's buttons
feet = afoot.Feet(view, lambda: gpu["solid"])  # jumping; and climbing by hand in a headset
folk = handson.Folk(view, feet)                # and hands on the foes, if the player likes
keys, tapped = ctl.held, ctl.tapped  # keys held now; keys pressed since the last frame
slot = saves.Slot("fps_crypt")


def how_to_play():
    return ("WASD moves, the mouse looks. Left button fires, right button (or F) uses, Space (or C) jumps, Ctrl "
            "(or Z) crouches, middle button (or R) raises a ward. P or Esc pauses." if ctl.mouse else
            "Left thumb moves, right thumb looks. FIRE, USE, JUMP, CROUCH and WARD are on the right, "
            "II pauses.")


pause = pausing.Pause(ctl, area=(0.91, 0.25, 1.0, 0.35), how=how_to_play, leave="Leave the crypt", awards=CUPS,
                      lost="This floor will start again from its stairs when you come back.")

menu = {"variant": 1, "seed": random.randrange(1000), "look": 0, "blocky": False, "hard": 1}
HARD = {"Gentle": 0.5, "Normal": 1.0, "Fierce": 1.5}      # how hard the creatures and traps hit
LOOKS = ["Smooth", "Texel splats (96)", "Texel splats (128)", "Texel splats (192)", "Texel splats (256, PC)"]
LOOK_SIZES = [0, 96, 128, 192, 256]
gpu = {}        # GL objects, made while GL runs
game = {"state": "menu"}
music = {}      # the dungeon's music and ambient loop, started once they're made


# --------------------------------------------------------------------------- building a level

def ceiling(d, height, material):
    """A ceiling over every open cell, facing down, as a procibattle model in the dungeon atlas."""
    m = kit.model("ceiling", "ceiling")
    mesh = PMesh()
    for x, y in d.open_cells():
        x0, z0 = x * C, y * C
        mesh.poly([(x0, height, z0), (x0 + C, height, z0), (x0 + C, height, z0 + C), (x0, height, z0 + C)],
                  material, outward=(x0 + 1, height + 1, z0 + 1),
                  uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
    m.add("body", mesh)
    return m


def placed(inst):
    return scene.translate(*inst["pos"]) @ scene.rotate_y(math.degrees(inst["rot"][1]))


def foe_rig(kind):
    """kind: an index into FOES."""
    key = ("foe", kind)
    if key not in gpu:
        asset, variant = FOES[kind][:2]
        gpu[key] = procgen.Rig(procgen.build(asset, variant, seed=7))
    return gpu[key]


def voice(foe, what):
    """A foe's own sound for alert, attack, hurt or die (each creature has a voice)."""
    name, pitch = foe_rig(foe["kind"]).model.meta["voice"][what]
    procgen.play(name, 0.9, pitch * random.uniform(0.95, 1.05), at=foe["pos"], camera=cam, reach=20)


def new_level(variant, seed, depth):
    """Makes a level a step at a time: a generator for procgen.Loader, yielding (progress, what's next)."""
    yield 0.0, "Painting the dungeon's textures"
    procgen.texture("dungeon")
    yield 0.15, "Painting the creatures' and the staff's textures"
    procgen.texture("folk")
    yield 0.3, "Laying out rooms and corridors"
    d = layouts.generate(variant, seed, size=22 + 4 * min(depth, 4), traps=0.04 + 0.01 * depth)
    st = kit.STYLES[variant]
    yield 0.35, "Building walls, doors and props"
    full = kit.build(d, "level", cutaway="none", caps=False)
    yield 0.6, "Baking the level"
    kinds = {f"{f['kind']}_{f['cell'][0]}_{f['cell'][1]}" + (f"_{f['wall']}" if f["wall"] else ""): f["kind"]
             for f in d.features}  # instance name -> prop kind, as the kit names them
    kinds.update({f"door_{dr['cell'][0]}_{dr['cell'][1]}": "door" for dr in d.doors
                  if dr["kind"] != "arch"})  # arches have no leaf: they stay in the level mesh
    dynamic = [i for i in full.meta["instances"] if kinds.get(i["name"]) in DYNAMIC | {"door"}]
    static = without_parts(full, [i["name"] for i in dynamic])
    gpu["solid"] = [static, ceiling(d, st["height"], st["cap"])]
    gpu["level"] = procgen.Static.merge([(m, scene.identity()) for m in gpu["solid"]])
    feet.reset()
    folk.close()
    yield 0.7, "Placing doors, chests and traps"
    lights = []
    for name, pos in procgen.sockets(full).items():
        if name.endswith("/light"):
            color, rng = LIGHTS.get(kinds.get(name.split("/")[0]), ((1.0, 0.8, 0.5), 6.0))
            lights.append((pos, color, rng))
    doors, chests, gold, spikes = [], [], [], []
    for inst in dynamic:
        kind = kinds[inst["name"]]
        if kind == "door":
            dk = inst["model"].split("_")[1]
            key = f"door_{variant}_{dk}"
            if key not in gpu:
                gpu[key] = procgen.Rig(kit.door(dk, d.seed, st["height"], variant))
            doors.append({"rig": gpu[key], "m": placed(inst), "pos": np.array(inst["pos"]), "open": 0.0,
                          "range": gpu[key].model.meta["joints"][0]["range"][1]})
        elif kind == "chest":
            gpu.setdefault("chest", procgen.Rig(kit.prop("chest", 0)))
            chests.append({"m": placed(inst), "pos": np.array(inst["pos"]), "open": 0.0, "opening": False})
        elif kind == "gold":
            gpu.setdefault("gold", procgen.Static(kit.prop("gold", 0)))
            gold.append({"m": placed(inst), "pos": np.array(inst["pos"])})
        elif kind == "spikes":
            gpu.setdefault("spikes", procgen.Rig(kit.prop("spikes", 0)))
            spikes.append({"m": placed(inst), "cell": tuple(int(v) for v in inst["name"].split("_")[1:3]),
                           "phase": random.random() * 3})
    # props that block the way: a box round each one, where the kit put it
    blockers = []
    for inst in full.meta["instances"]:
        if kinds.get(inst["name"]) in layouts.BLOCKING:
            blockers.append((inst["pos"][0], inst["pos"][2], 0.5))
        elif kinds.get(inst["name"]) == "stairs_up":  # the way you came in: a stair up into the rock
            blockers.append((inst["pos"][0], inst["pos"][2], 0.9))
    yield 0.75, "Waking the creatures"
    # foes in every room but the first, more the deeper you go
    rng = random.Random(seed * 31 + depth)
    start_room = d.region[d.start[1]][d.start[0]]
    rooms = [r for r in d.rooms if r.id != start_room]
    foes = []
    blocked = d.blocked()
    for k in range(min(2 + 2 * depth, 3 * len(rooms))):
        room = rooms[k % len(rooms)]
        cells = [c for c in room.cells if d.walkable(*c) and c not in blocked and c != d.exit]
        if not cells:
            continue
        cx, cy = rng.choice(cells)
        kind = min(rng.randrange(2 + depth), len(FOES) - 1)
        _, _, hp, speed, dmg, _ = FOES[kind]
        foes.append({"kind": kind, "hp": (hp + depth // 2) * 10, "speed": speed, "dmg": dmg,
                     "pos": np.array([(cx + 0.5) * C, 0.0, (cy + 0.5) * C]), "yaw": rng.uniform(0, 360),
                     "state": "idle", "t": rng.random(), "cool": 0.0, "hit": 0.0})
        foe_rig(kind)
    yield 0.9, "Scattering potions, cracks and puddles"
    potions = []
    open_floor = [c for c in d.open_cells() if d.at(*c) == layouts.FLOOR and c not in blocked
                  and c not in (d.start, d.exit) and d.region[c[1]][c[0]] >= 0]
    gpu.setdefault("potion", procgen.Static(procgen.build("items/consumable", "health_potion", 0)))
    for c in rng.sample(open_floor, min(len(open_floor), 1 + depth // 2)):
        potions.append({"pos": np.array([(c[0] + 0.5) * C, 0.0, (c[1] + 0.5) * C])})
    gpu.setdefault("marks", procgen.Decals(FLOOR_MARKS + ["scorch", "blood_splat", "slime"], seed=1))
    gpu["marks"].clear()
    for c in rng.sample(open_floor, min(len(open_floor), len(open_floor) // 6)):
        mark = rng.choice(FLOOR_MARKS)
        if mark != "rune_circle" or rng.random() < 0.2:  # glowing runes are rare
            gpu["marks"].add(mark, (c[0] + rng.uniform(0.3, 0.7)) * C, (c[1] + rng.uniform(0.3, 0.7)) * C)
    gpu.setdefault("staff", procgen.Viewmodel("fps/magic", "staff", seed=2))
    gpu["staff"].play("draw")
    yield 0.97, "Tuning the dungeon's music"
    if not music:
        music["tune"] = procgen.AdaptiveMusic("dungeon", seed)   # calm, then danger as foes close in
        music["air"] = procgen.play("amb_dungeon", 0.35, loop=True)
    # start beside the stairs you came down, facing away from them
    sx, sy = d.start
    ax, ay = next(((dx, dy) for dx, dy in layouts.DIRS.values()
                   if d.walkable(sx + dx, sy + dy) and (sx + dx, sy + dy) not in blocked), (0, 0))
    game.update(state="play", d=d, variant=variant, seed=seed, depth=depth, height=st["height"],
                lights=lights, doors=doors, chests=chests, gold_piles=gold, spikes=spikes, blockers=blockers,
                foes=foes, potions=potions, bolts=[], flashes=[],
                pos=np.array([(sx + ax + 0.5) * C, 0.0, (sy + ay + 0.5) * C]),
                yaw=math.degrees(math.atan2(-ax, -ay)), pitch=0.0, bob=0.0,
                seen=set(), flow={}, flow_from=None, hurt=0.0, cool=0.0, msg="", msg_t=0.0, time=0.0,
                fx=procgen.Effects(), step_t=0.0, scratched=False,
                numbers=hudkit.DamageNumbers(seed=seed), arcs=hudkit.DamageArcs(),
                spread=hudkit.Spread(rest=6, most=26), hit_t=0.0, kill=False)
    feet.way.at(game["pos"], (ax, 0.0, ay), wayback.clear(push_out))      # (back to the hub, if opened from there)
    game.setdefault("hp", 100)
    game.setdefault("ward", shields.Shield.spell(45, duration=8.0, cooldown=12.0, radii=(0.8, 1.1, 0.8),
                                                 centre=(0.0, 1.0, 0.0)))
    game["ghost"] = hudkit.GhostBar(game["hp"], 100)
    game.setdefault("gold", 0)
    say(f"Depth {depth}: {variant}. Find the stairs down.")
    slot.write({k: game[k] for k in ("variant", "seed", "depth", "hp", "gold", "hard")},
               f"Depth {depth}, {game['gold']} gold")
    if depth >= 5:
        CUPS.unlock("five")
    if depth >= 10:
        CUPS.unlock("ten")


def drop(items, item):
    """Takes item out of a list by identity (list.remove compares the dicts, and their numpy arrays can't be)."""
    items[:] = [x for x in items if x is not item]


def say(text):
    game["msg"], game["msg_t"] = text, 3.0


# --------------------------------------------------------------------------- the grid

def cell_of(p):
    return int(p[0] // C), int(p[2] // C)


def solid(cx, cy):
    return not game["d"].walkable(cx, cy)


def push_out(p, radius):
    """Moves p (x, z on the floor) out of rock cells and blocking props."""
    for _ in range(2):
        cx, cy = cell_of(p)
        boxes = [((x * C, y * C), ((x + 1) * C, (y + 1) * C)) for x in range(cx - 1, cx + 2)
                 for y in range(cy - 1, cy + 2) if solid(x, y)]
        boxes += [((bx - h, bz - h), (bx + h, bz + h)) for bx, bz, h in game["blockers"]
                  if abs(bx - p[0]) < 2 and abs(bz - p[2]) < 2]
        for (x0, z0), (x1, z1) in boxes:
            qx, qz = min(max(p[0], x0), x1), min(max(p[2], z0), z1)
            dx, dz = p[0] - qx, p[2] - qz
            dist = math.hypot(dx, dz)
            if dist < radius:
                if dist < 1e-6:  # inside: out along the shorter way
                    dx, dz = (p[0] - (x0 + x1) / 2), (p[2] - (z0 + z1) / 2)
                    dist = math.hypot(dx, dz) or 1.0
                    p[0] += dx / dist * radius
                    p[2] += dz / dist * radius
                else:
                    p[0] += dx / dist * (radius - dist)
                    p[2] += dz / dist * (radius - dist)
    return p


def line_of_sight(a, b):
    v = b - a
    n = max(1, int(np.linalg.norm(v[[0, 2]]) / 0.4))
    return all(not solid(*cell_of(a + v * (k / n))) for k in range(1, n))


def flow_to_player():
    here = cell_of(game["pos"])
    if game["flow_from"] != here:
        game["flow"], game["flow_from"] = game["d"].distances(here), here
    return game["flow"]


def floor(p):
    """How high the floor is there: it's all at 0, where there's any."""
    return None if solid(*cell_of(p)) else 0.0


def grasped(dt):
    """In a headset: what comes of a hand on a foe, if the player's chosen that (andopy_gui.handson)."""
    s, about = game, []
    for foe in s["foes"]:
        if foe["state"] != "dead" and (folk.how(foe) or np.linalg.norm(foe["pos"] - s["pos"]) < 3.0):
            (x0, y0, z0), (x1, y1, z1) = foe_rig(foe["kind"]).bounds
            small = y1 - y0 < 0.6
            about.append(handson.around(foe, foe["pos"], foe["yaw"], (x1 - x0, y1 - y0, z1 - z0),
                                        light=small, bites=small))
    for e in folk.step(dt, s["pos"] + (0, EYE + feet.lift, 0), about):
        foe = e.who
        if foe["state"] == "dead":
            continue
        if foe["state"] == "idle":                       # (it was asleep)
            foe["state"] = "chase"
            voice(foe, "alert")
        if e.kind == "touch":
            continue
        foe["state"], foe["cool"] = "chase", max(foe["cool"], 0.8)
        if e.kind == "bite":
            voice(foe, "attack")
            hurt(foe["dmg"] * 0.5, f"The {FOES[foe['kind']][1].replace('_', ' ')} bites your hand")
        elif e.kind == "lands":
            procgen.play("blunt_hit", 0.5, 1.2, at=foe["pos"], camera=cam)
            s["fx"].spawn("smoke", foe["pos"] + (0, 0.2, 0), 0.5, color=(0.6, 0.6, 0.65, 0.5))


def led(foe, dt):
    """Whether a hand has that foe, or has thrown it: then it does nothing else."""
    if foe["state"] == "dead" or not folk.how(foe):
        foe["pos"][1] = max(0.0, foe["pos"][1] - 6.0 * dt)
        return False
    foe["state"] = "chase"
    if folk.how(foe) == "limb":
        to = game["pos"] - foe["pos"]
        foe["yaw"] = math.degrees(math.atan2(to[0], to[2]))
    foe["pos"] = folk.place(foe, foe["pos"], dt, lambda p: push_out(p, 0.35))
    return True


# --------------------------------------------------------------------------- one step of the game

def struck(hit, dmg, crit=False):
    """A blow or a bolt that lands on a foe."""
    s = game
    hit["hp"] -= dmg
    s["numbers"].add(hit["pos"] + (0, 1.3, 0), round(dmg), "crit" if crit else "damage", target=id(hit))
    s["hit_t"], s["kill"] = 0.25, hit["hp"] <= 0
    hit["hit"] = 0.2
    if hit["state"] == "idle":
        voice(hit, "alert")
    hit["state"] = "chase"
    gpu["marks"].add(FOES[hit["kind"]][5], hit["pos"][0], hit["pos"][2], size=0.9)
    if hit["hp"] <= 0:
        hit["state"], hit["t"] = "dead", 0.0
        s["gold"] += 5
        CUPS.add("kills")
        if len(s["foes"]) >= 4 and all(foe["state"] == "dead" for foe in s["foes"]):
            CUPS.unlock("sweep")
        voice(hit, "die")
        s["fx"].spawn("smoke", hit["pos"] + (0, 0.6, 0), 1.6, color=(0.6, 0.6, 0.65, 0.8))
        say(f"The {FOES[hit['kind']][1].replace('_', ' ')} falls. +5 gold")
    else:
        voice(hit, "hurt")


def standing():
    """The foes there still are, as carried.first has them."""
    for foe in game["foes"]:
        if foe["hp"] > 0:
            middle = foe_rig(foe["kind"]).bounds[1][1] * 0.5
            yield foe, foe["pos"] + (0, middle, 0), 0.35 + middle * 0.4


def shot(at, way, far, harm):
    """Something from the hub's bag flies: how far off it hits, or None."""
    d, foe = carried.first(at, way, far, lambda p: solid(*cell_of(p)) or not 0 < p[1] < game["height"], standing())
    if foe is not None:
        struck(foe, harm)
    return d


def burst(at, reach, harm):
    """And a grenade goes off."""
    game["fx"].spawn("explosion", at, reach * 0.6)
    rumble.play("explosion")
    for foe, middle, _ in list(standing()):
        if np.linalg.norm(middle - at) < reach and line_of_sight(at, middle):
            struck(foe, harm * (1.0 - 0.6 * float(np.linalg.norm(middle - at)) / reach))


arms = carried.Arms(view, shot, foe=40.0, burst=burst)       # what's brought along from the hub


def step(dt):
    s = game
    s["time"] += dt
    s["msg_t"] -= dt
    # look and move
    dx, dy = ctl.look(look)
    s["yaw"] -= dx / pad.scale * 0.3
    s["pitch"] = max(-70.0, min(70.0, s["pitch"] - dy / pad.scale * 0.3))
    s["yaw"] += (("q" in keys) - ("e" in keys)) * 120 * dt
    mx, my = move.value
    mx += ("d" in keys or "right" in keys) - ("a" in keys or "left" in keys)
    my += ("s" in keys or "down" in keys) - ("w" in keys or "up" in keys)
    yaw = math.radians(s["yaw"])
    fwd, right = np.array([-math.sin(yaw), 0, -math.cos(yaw)]), np.array([math.cos(yaw), 0, -math.sin(yaw)])
    speed = 4.2 * min(1.0, math.hypot(mx, my)) * carried.pace() * posture.keys(view, ctl, dt, tap=low_btn.pressed)
    want = scene.normalize(fwd * -my + right * mx) * speed if speed > 0 else np.zeros(3)
    grasped(dt)
    at = feet.step(dt, s["pos"], fwd, want, ctl.jump(jump_btn), floor)      # (and up what a hand has hold of, in VR)
    folk.after()
    if feet.jumped or feet.landed:
        procgen.play("footstep_stone", 0.25 if feet.jumped else 0.5, 1.3 if feet.jumped else 0.8)
    if at is not None:
        s["pos"] = at
    elif speed > 0:
        s["pos"] = push_out(s["pos"] + want * dt, RADIUS)
        s["bob"] += dt * speed * 2.2
        s["step_t"] += dt * speed
        if s["step_t"] > 2.2:  # a footstep every couple of metres
            s["step_t"] = 0.0
            procgen.play("footstep_stone", 0.35 * posture.quiet(view), random.uniform(0.9, 1.1))
    s["moving"] = speed > 0
    here = cell_of(s["pos"])
    for x in range(here[0] - 3, here[0] + 4):
        for y in range(here[1] - 3, here[1] + 4):
            if line_of_sight(s["pos"] + (0, 1, 0), np.array([(x + 0.5) * C, 1.0, (y + 0.5) * C])):
                s["seen"].add((x, y))
    # fire
    s["cool"] -= dt
    ward = s["ward"]
    if ward_btn.pressed or ctl.tap(2, "r"):
        if not ward.cast():
            say(f"The ward returns in {ward.cooldown_left:.0f} s" if not ward.up else "The ward is up")
    ward.step(dt)
    gpu["bubbles"].step(dt)
    gpu["bubbles"].react(ward, scene.translate(*s["pos"]), s["fx"])
    pitch = math.radians(s["pitch"])
    aim = np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)])
    eye = s["pos"] + (0, EYE + feet.lift, 0) + posture.head(view)
    fire = fire_btn.held or ctl.down(1) or not ctl.mouse and ("space" in keys or "space" in tapped)
    if not arms.step(dt, eye, aim, fire) and fire and s["cool"] <= 0:
        s["bolts"].append({"pos": eye + (0, -0.15, 0) + right * 0.15 + aim * 0.9,
                           "vel": aim * 18.0,
                           "life": 2.0})
        s["cool"] = 0.45
        s["spread"].kick()
        gpu["staff"].play("cast")
        procgen.play("magic_bolt", 0.7, random.uniform(0.95, 1.08))
        rumble.play("shot", 0.8)
    for b in list(s["bolts"]):
        b["pos"] = b["pos"] + b["vel"] * dt
        b["life"] -= dt
        hit = None
        for foe in s["foes"]:
            middle = foe_rig(foe["kind"]).bounds[1][1] * 0.5
            if foe["hp"] > 0 and np.linalg.norm(foe["pos"] + (0, middle, 0) - b["pos"]) < 0.4 + middle * 0.4:
                hit = foe
        wall = solid(*cell_of(b["pos"])) or not 0 < b["pos"][1] < s["height"]
        if hit or wall or b["life"] <= 0:
            drop(s["bolts"], b)
            at = b["pos"] - b["vel"] * dt
            s["flashes"].append({"pos": at, "t": 0.25})
            s["fx"].spawn("sparks", at, 0.9, color=(0.6, 0.8, 1.0, 1.0))
            if wall and not hit:
                if b["pos"][1] <= 0.05:
                    gpu["marks"].add("scorch", at[0], at[2], size=0.8)
                procgen.play("arrow_hit", 0.5, 1.4, at=at, camera=cam)
            if hit:
                crit = random.random() < 0.1
                struck(hit, random.randint(8, 12) * (2 if crit else 1) * carried.strength(), crit)
    s["fx"].step(dt)
    gpu["staff"].update(dt, s["moving"])
    for fl in list(s["flashes"]):
        fl["t"] -= dt
        if fl["t"] <= 0:
            drop(s["flashes"], fl)
    # foes
    flow = flow_to_player()
    for foe in s["foes"]:
        foe["t"] += dt
        foe["hit"] = max(0.0, foe["hit"] - dt)
        handled = led(foe, dt)
        if foe["state"] == "dead":
            continue
        if handled:
            continue
        to = s["pos"] - foe["pos"]
        dist = float(np.hypot(to[0], to[2]))
        if foe["state"] == "idle" and dist < 12 * posture.quiet(view) and line_of_sight(
                foe["pos"] + (0, 1.5, 0), s["pos"] + (0, 1.5, 0) + posture.head(view)):
            foe["state"] = "chase"
            voice(foe, "alert")
        steps.step(id(foe), foe["pos"], "footstep_stone")
        if foe["state"] in ("chase", "attack"):
            foe["yaw"] = math.degrees(math.atan2(to[0], to[2]))
            foe["cool"] -= dt
            if dist < 1.4:
                if foe["state"] != "attack" and foe["cool"] <= 0:
                    foe["state"], foe["t"], foe["struck"] = "attack", 0.0, False
                    voice(foe, "attack")
            elif foe["state"] == "chase":
                if dist < 2.5 or line_of_sight(foe["pos"] + (0, 1, 0), s["pos"] + (0, 1, 0)):
                    goal = s["pos"]
                else:  # down the distance field toward the player
                    fx, fy = cell_of(foe["pos"])
                    nxt = min(((fx + ax, fy + ay) for ax, ay in layouts.DIRS.values()),
                              key=lambda c: flow.get(c, 1e9))
                    goal = np.array([(nxt[0] + 0.5) * C, 0.0, (nxt[1] + 0.5) * C])
                step_v = goal - foe["pos"]
                step_v[1] = 0
                n = np.linalg.norm(step_v)
                if n > 1e-3:
                    foe["pos"] = push_out(foe["pos"] + step_v / n * foe["speed"] * dt, 0.35)
                    foe["yaw"] = math.degrees(math.atan2(step_v[0], step_v[2]))
            if foe["state"] == "attack":
                length = foe_rig(foe["kind"]).clip_length("attack")
                if foe["t"] > length * 0.5 and not foe["struck"]:
                    foe["struck"] = True
                    if dist < 1.8:
                        s["arcs"].add(foe["pos"], s["pos"], foe["dmg"])
                        hurt(foe["dmg"], f"A {FOES[foe['kind']][1].replace('_', ' ')} hits you",
                             foe["pos"] + (0, 1.0, 0))
                if foe["t"] >= length:
                    foe["state"], foe["cool"] = "chase", 0.6
    hunting = [f for f in s["foes"] if f["state"] in ("chase", "attack")]
    close = sum(1 for f in hunting if np.hypot(*(s["pos"] - f["pos"])[[0, 2]]) < 4.0)
    if hunting and "tune" in music:                    # the music follows the danger
        music["tune"].threat(adaptive.danger(near=len(hunting), attacking=close, spotted=True,
                                             health=game.get("hp", 100) / 100))
    for a in s["foes"]:  # keep them apart
        for b in s["foes"]:
            if a is not b and a["state"] != "dead" and b["state"] != "dead":
                v = a["pos"] - b["pos"]
                n = float(np.hypot(v[0], v[2]))
                if 1e-6 < n < 0.8:
                    a["pos"] = a["pos"] + v / n * (0.8 - n) * 0.5
    # doors open for anyone near; spikes go up and down and hurt
    movers = [s["pos"]] + [f["pos"] for f in s["foes"] if f["state"] != "dead"]
    for door in s["doors"]:
        near = min(float(np.linalg.norm(p - door["pos"])) for p in movers) < 3.0
        if near and door["open"] == 0.0:
            procgen.play("door_creak", 0.6, random.uniform(0.9, 1.1), at=door["pos"], camera=cam)
        door["open"] = min(1.0, door["open"] + dt * 2) if near else max(0.0, door["open"] - dt)
    for sp in s["spikes"]:
        up = (s["time"] + sp["phase"]) % 3.0 > 2.0
        if up and not sp.get("up"):
            procgen.play("trap_spikes", 0.6, at=sp["m"][:3, 3], camera=cam, reach=14)
        sp["up"] = up
        if sp["up"] and here == sp["cell"]:
            hurt(25 * dt, "Spikes!", s["pos"] - (0, 1.0, 0))
    # pick things up, open chests, leave
    for gp in list(s["gold_piles"]):
        if np.linalg.norm(gp["pos"] - s["pos"]) < 1.0:
            drop(s["gold_piles"], gp)
            s["gold"] += 10
            procgen.play("coin", 0.8)
            say("+10 gold")
    for p in list(s["potions"]):
        if np.linalg.norm(p["pos"] - s["pos"]) < 1.0 and s["hp"] < 100:
            drop(s["potions"], p)
            s["hp"] = min(100, s["hp"] + 35)
            procgen.play("potion_drink", 0.8)
            say("A health potion: +35")
    s["near_chest"] = None
    for ch in s["chests"]:
        if ch["opening"]:
            ch["open"] = min(1.0, ch["open"] + dt * 1.5)
        elif np.linalg.norm(ch["pos"] - s["pos"]) < 1.8:
            s["near_chest"] = ch
    if s["near_chest"] is not None and (use_btn.pressed or ctl.tap(3, "f")):
        ch = s["near_chest"]
        ch["opening"] = True
        found = random.randint(15, 40)
        s["gold"] += found
        procgen.play("chest_open", 0.8)
        CUPS.add("chests")
        procgen.play("coin", 0.7, 0.9)
        say(f"The chest holds {found} gold")
    s["hurt"] = max(0.0, s["hurt"] - dt)
    for part in ("numbers", "arcs", "spread", "ghost"):  # the HUD's bookkeeping
        s[part].step(dt)
    s["spread"].moving(speed / 4.2)
    s["ghost"].set(max(0.0, s["hp"]))
    s["hit_t"] = max(0.0, s["hit_t"] - dt)
    ex, ey = s["d"].exit
    if math.hypot(s["pos"][0] - (ex + 0.5) * C, s["pos"][2] - (ey + 0.5) * C) < 0.9:
        down()
    if s["hp"] <= 0:
        prizes.death(fallen, risen)


def down():
    s = game
    s["state"] = "down"
    procgen.play("level_up", 0.8)
    CUPS.unlock("down")
    CUPS.best("gold", s["gold"])
    if not s.get("scratched"):
        CUPS.unlock("whole")


def fallen():
    game["state"] = "dead"
    procgen.play("death_cry", 0.9, 0.8)
    rumble.play("fail")


def risen():
    game["hp"] = 100                             # (bought back with a nickel: andopy_gui.prizes)


def cube():
    # what the rainbow cube does: this floor's done
    pause.close()
    down()


prizes.levels(lambda: cube if game["state"] == "play" else None)


def hurt(amount, text, source=None):
    amount *= HARD[list(HARD)[game["hard"]]] * carried.soak()
    if game["ward"].up and source is not None:   # the ward takes the blow on the side it came from
        amount = gpu["bubbles"].strike(game["ward"], scene.translate(*game["pos"]), amount, source)
        rumble.play("block")
        if amount <= 0:
            return
    game["hp"] -= amount
    game["scratched"] = True
    if amount >= 1 or game["hurt"] <= 0:
        procgen.play("hurt", 0.7, random.uniform(0.95, 1.05))
        rumble.play("hurt")
    game["hurt"] = 0.35
    if amount >= 1:
        say(text)


# --------------------------------------------------------------------------- drawing

def texel():
    """The texel-splat look for this level (made once per level), or None for the smooth look."""
    size = LOOK_SIZES[menu["look"]]
    if not size:
        return None
    key = (id(gpu["level"]), size, menu["blocky"])
    if gpu.get("look_key") != key:
        if "look" in gpu:
            gpu["look"].delete()
        gpu["look"] = tx.Look(size, far=30.0, blocky=3 if menu["blocky"] else 0)
        gpu["look"].add(gpu["level"])
        gpu["look_key"] = key
    gpu["look"].decals(gpu["marks"])
    return gpu["look"]


def draw_world(f):
    s = game
    r = procgen.renderer()
    eye = s["pos"] + (0, EYE + feet.lift - posture.sink(view) + math.sin(s["bob"]) * 0.04, 0)
    yaw, pitch = math.radians(s["yaw"]), math.radians(s["pitch"])
    cam.position = eye
    cam.target = eye + np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)])
    L = r.lights
    L.sun_dir, L.sun, L.ambient = (0.2, -1.0, 0.3), (0.12, 0.11, 0.1), (0.16, 0.16, 0.19)
    L.fog, L.fog_near, L.fog_far = (0.02, 0.02, 0.03), 5.0, 26.0
    extra = [(eye + (0, 0.3, 0), (0.75, 0.6, 0.45), 7.0)]  # your own light
    extra += [(b["pos"], (0.5, 0.8, 1.6), 5.0) for b in s["bolts"]]
    extra += [(fl["pos"], (1.2, 1.4, 2.0), 6.0) for fl in s["flashes"]]
    L.nearest(s["lights"], eye, 8 - min(len(extra), 4))
    L.points = extra[:4] + L.points
    lk = texel()
    if lk:   # the level and its marks as texel splats, lit by the torches and your own light
        r = lk.frame(cam, f, L, steady=s["lights"], lamp=((0.75, 0.6, 0.45), 7.0))
    else:
        scene.clear((0.02, 0.02, 0.03, 1))
        r.begin(cam, f)
        gpu["level"].draw(r)
        gpu["marks"].draw(r)
    feet.way.draw(cam, f, L)                               # (back to the hub, if this was opened from there)
    for door in s["doors"]:
        door["rig"].draw(r, door["m"], joints={"leaf": door["open"] * door["range"]})
    for ch in s["chests"]:
        gpu["chest"].draw(r, ch["m"], joints={"lid": ch["open"] * -1.7})
    for gp in s["gold_piles"]:
        gpu["gold"].draw(r, gp["m"])
    for sp in s["spikes"]:
        gpu["spikes"].draw(r, sp["m"], joints={"spikes": 0.5 if sp.get("up") else 0.0})
    for p in s["potions"]:
        gpu["potion"].draw(r, procgen.yaw_matrix(p["pos"][0], 0.3 + 0.1 * math.sin(s["time"] * 3), p["pos"][2],
                                                 s["time"] * 90, 2.0))
    blocky = lk.pixelated() if lk else None
    if blocky:
        with blocky as br:
            draw_foes(br)
    else:
        draw_foes(r)
    for b in s["bolts"]:
        r.draw(gpu["ball"], scene.translate(*b["pos"]) @ scene.scale(0.07), None, (0.35, 0.6, 1.0), glow=1.0)
    for fl in s["flashes"]:
        r.draw(gpu["ball"], scene.translate(*fl["pos"]) @ scene.scale(0.3 * fl["t"] / 0.25 + 0.05), None,
               (0.45, 0.7, 1.0), glow=1.0)
    gpu["bubbles"].draw(r, s["ward"], scene.translate(*s["pos"]), visible=0.14)  # you stand inside it
    s["fx"].draw(r)
    if arms.out is None:       # the staff in your hands, in front of the camera and never inside a wall
        gpu["staff"].draw(r)
    r.end()
    arms.draw(cam, f, L)                                   # (or what's brought along from the hub)


def draw_foes(r):
    s = game
    for foe in s["foes"]:
        if np.linalg.norm(foe["pos"] - s["pos"]) > 26:
            continue
        clip = {"idle": "idle", "chase": "run" if foe["speed"] > 2.5 else "walk", "attack": "attack",
                "dead": "die"}["idle" if folk.how(foe) == "limb" else foe["state"]]
        tint = (1.0, 0.45, 0.45, 1) if foe["hit"] > 0 else (1, 1, 1, 1)
        foe_rig(foe["kind"]).draw(r, procgen.yaw_matrix(*foe["pos"], foe["yaw"]), clip=clip, time=foe["t"], tint=tint)


def hud(f):
    s = game
    w, h = f.width, f.height
    dl = pause.draw_list()
    if s["hurt"] > 0:
        dl.add_rect_filled((0, 0), (w, h), imgui.color_u32(0.8, 0, 0, s["hurt"]))
    cx, cy = scene.middle(w, h)
    look_yaw = s["yaw"] + 180  # the way you face, as a bearing
    hudkit.damage_arcs(dl, (cx, cy), min(w, h) * 0.28, s["arcs"].arcs(look_yaw))
    hudkit.crosshair(dl, (cx, cy), "cross_dot", s["spread"].value, alpha=0.85)
    if s["hit_t"] > 0:
        hudkit.hit_marker(dl, (cx, cy), s["hit_t"] / 0.25, s["kill"])
    hudkit.damage_numbers(dl, cam, f, s["numbers"])
    d = s["d"]
    stairs = []
    if d.exit in s["seen"]:  # once seen, the stairs down get a marker and a place on the compass
        spot = ((d.exit[0] + 0.5) * C, 0.8, (d.exit[1] + 0.5) * C)
        stairs = [{"pos": spot, "label": "STAIRS", "colour": (90, 240, 120)}]
        far = math.hypot(spot[0] - s["pos"][0], spot[2] - s["pos"][2])
        hudkit.marker(dl, cam, f, spot, "STAIRS", (90, 240, 120), far)
    half, top = (min(170.0, w * 0.2), 8) if w > h else (w * 0.3, 104)      # upright, it's under the gauges
    hudkit.compass(dl, (cx - half, top, cx + half, top + 24), look_yaw, stairs, (s["pos"][0], s["pos"][2]))
    ward = s["ward"]
    ward_label = "WARD" if ward.ready else ("UP" if ward.up else f"{ward.cooldown_left:.0f}s")
    buttons = (fire_btn, "FIRE"), (use_btn, "USE"), (jump_btn, "JUMP"), (ward_btn, ward_label), (
        low_btn, "UP" if posture.crouched(view) else "CROUCH")
    for btn, label in buttons if ctl.touch else ():
        x0, y0, x1, y1 = btn.rect()
        dl.add_circle_filled(((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.35,
                             imgui.color_u32(1, 1, 1, 0.25 if btn.held else 0.12))
        dl.add_text(((x0 + x1) / 2 - 16, (y0 + y1) / 2 - 7), imgui.color_u32(1, 1, 1, 0.8), label)
    # minimap: the cells you've seen
    k = max(3.0, min(w, h) * 0.22 / d.width)
    ox, oy = w - d.width * k - 12, 12
    dl.add_rect_filled((ox - 4, oy - 4), (ox + d.width * k + 4, oy + d.height * k + 4), imgui.color_u32(0, 0, 0, 0.45))
    for x, y in s["seen"]:
        if d.inside(x, y) and not solid(x, y):
            col = (0.55, 0.5, 0.45, 0.8) if (x, y) != d.exit else (0.3, 1.0, 0.4, 1)
            dl.add_rect_filled((ox + x * k, oy + y * k), (ox + (x + 1) * k, oy + (y + 1) * k), imgui.color_u32(*col))
    for foe in s["foes"]:
        if foe["state"] != "dead" and cell_of(foe["pos"]) in s["seen"]:
            dl.add_circle_filled((ox + foe["pos"][0] / C * k, oy + foe["pos"][2] / C * k), k * 0.4,
                                 imgui.color_u32(1, 0.3, 0.2, 1))
    px, pz = ox + s["pos"][0] / C * k, oy + s["pos"][2] / C * k
    yaw = math.radians(s["yaw"])
    dl.add_circle_filled((px, pz), k * 0.5, imgui.color_u32(0.4, 0.8, 1, 1))
    dl.add_line((px, pz), (px - math.sin(yaw) * k * 1.5, pz - math.cos(yaw) * k * 1.5), imgui.color_u32(0.4, 0.8, 1), 2)
    # status
    imgui.set_next_window_pos((10, 10))
    imgui.set_next_window_bg_alpha(0.45)
    imgui.begin("status", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                | imgui.WindowFlags_.no_inputs)
    left = sum(1 for foe in s["foes"] if foe["state"] != "dead")
    imgui.text(f"Depth {s['depth']}   Gold {s['gold']}   Foes left {left}")
    imgui.dummy((220, 18))  # the health bar, with a ghost that drains after a hit
    (x0, y0), (x1, y1) = imgui.get_item_rect_min(), imgui.get_item_rect_max()
    hudkit.bar(imgui.get_window_draw_list(), (x0 + 2, y0 + 2, x1 - 2, y1 - 2), s["ghost"].fraction,
               s["ghost"].ghost_fraction, segments=10, label=f"{max(0, int(s['hp']))} / 100")
    if ward.up:
        imgui.text(f"Ward {int(ward.value)}   {ward.left:.0f} s")
    else:
        imgui.text("Ward ready" + ("" if ctl.touch else f" ({ctl.prompt('@ward', 'R')})") if ward.ready
                   else f"Ward in {ward.cooldown_left:.0f} s")
    if s["msg_t"] > 0:
        imgui.text(s["msg"])
    if s.get("near_chest") is not None:
        imgui.text(ctl.prompt("@use", "Right click or F", "USE") + ": open the chest")
    imgui.end()


def centred_window(f, title, width=360):
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((width, 0))
    imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                | imgui.WindowFlags_.no_resize)


def draw(f):
    if not gpu:
        gpu["ball"] = scene.Mesh.sphere(1.0, 10, 6)
        gpu["bubbles"] = procgen.Shields()
    dt = min(f.dt, 0.05)
    if "tune" in music:
        music["tune"].update(dt if game.get("state") == "play" else 0.0)
    state = game["state"]
    ctl.update(playing=state == "play" and not pause.on)
    if state == "loading":
        if "loader" not in game:
            game["loader"] = procgen.Loader(new_level(*game["loading"]), "Generating the dungeon")
        if not game["loader"].run():
            variant, _, depth = game["loading"]
            game["loader"].screen(f, ui, (0.03, 0.025, 0.03, 1), f"Depth {depth}: {variant}")
            ctl.end_frame()
            return
        state = game["state"]
    if state == "play":
        if not pause.step():
            step(dt)
        draw_world(f)
    elif state in ("down", "dead"):
        draw_world(f)
    else:
        scene.clear((0.05, 0.04, 0.05, 1))
    ui.new_frame(f)
    if state in ("play", "down", "dead"):
        hud(f)
    if state == "play" and pause.window(f) == "leave":
        game.clear()
        game["state"] = "menu"
    elif state == "menu":
        centred_window(f, "Crypt Crawler")
        imgui.text_wrapped("Every level is generated: rooms, corridors, doors, traps, props and torches. "
                           "Find the stairs down; the deeper you go, the more foes.")
        _, menu["variant"] = imgui.combo("dungeon", menu["variant"], layouts.VARIANTS)
        _, menu["seed"] = imgui.input_int("seed", menu["seed"])
        _, menu["look"] = imgui.combo("look", menu["look"], LOOKS)
        if menu["look"]:
            _, menu["blocky"] = imgui.checkbox("blocky creatures", menu["blocky"])
        controls.option(ctl)
        for k, name in enumerate(HARD):
            if k:
                imgui.same_line()
            if imgui.radio_button(name, menu["hard"] == k):
                menu["hard"] = k
        imgui.text_wrapped(how_to_play())
        CUPS.menu()
        pick = saves.menu(slot, "Descend")
        if pick:
            old = slot.read() if pick == "continue" else None
            game.clear()
            if old:
                game.update(hp=old["hp"], gold=old["gold"], hard=old["hard"])
            game.setdefault("hard", menu["hard"])
            game.update(state="loading", loading=(old["variant"], old["seed"], old["depth"]) if old else
                        (layouts.VARIANTS[menu["variant"]], menu["seed"], 1))
        imgui.end()
    elif state == "down":
        centred_window(f, "The stairs")
        imgui.text(f"Depth {game['depth']} cleared. Gold: {game['gold']}")
        if imgui.button("Go deeper", (-1, 48)):
            variant = random.choice(layouts.VARIANTS)
            game.pop("loader", None)
            game.update(state="loading", loading=(variant, game["seed"] + 1, game["depth"] + 1))
        imgui.end()
    elif state == "dead":
        centred_window(f, "You died")
        imgui.text(f"You reached depth {game['depth']} with {game['gold']} gold.")
        if imgui.button("Try again", (-1, 48)):
            game.pop("loader", None)
            game.pop("ward", None)
            game.update(state="loading", loading=(game["variant"], game["seed"], game["depth"]), hp=100)
        if imgui.button("Menu", (-1, 40)):
            game.clear()
            game["state"] = "menu"
        imgui.end()
    ctl.hint(f)
    ui.render()
    ctl.end_frame()  # taps and clicks are for the frame they came in


gl.run(view, draw)
