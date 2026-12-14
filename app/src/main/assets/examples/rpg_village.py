"""Thornbury: a small third-person role-playing game. A village of generated buildings, props and people sits
in a clearing among generated hills and forest; bandits have taken the village strongbox to their camp in the
woods, and wolves roam the trees. The sky, the passing weather, the pond, the tavern you can walk into, its
keeper and her talk, the fires, sounds and music are all generated too (procibattle, through andopy_gui.procgen).

Left thumb: walk (push further to run). Right thumb: turn the camera. ATTACK swings your weapon, TALK
speaks to whoever is near (or picks things up, or opens a door), and the bag opens your inventory. Keys: WASD
to walk, Q/E to turn the camera, space to attack, F to talk, I for the bag.

Talk to the guard by the well for the quest; the merchant sells potions, the smith sharpens your weapon,
the priest heals you, and the innkeeper of the tavern north of the well sells food and gossip.
"""
import math
import random

import numpy as np
from andopy_gui import gl, imgui, procgen, scene, touch
from procibattle import rpg

CLASSES = {  # archetype, hit points, damage, seconds between swings, about
    "knight": (140, 12, 0.9, "Heavy armour and a sword: hard to kill."),
    "barbarian": (110, 17, 1.0, "A great axe that hits hardest."),
    "rogue": (90, 9, 0.55, "Quick blades: the fastest swings."),
}
CAMP = np.array([62.0, 0.0, -58.0])
STRONGBOX = CAMP + (0.0, 0.0, 3.0)
POND = np.array([-40.0, 0.0, 46.0])
POND_LEVEL = -0.45
TAVERN_DOOR = np.array([0.0, 0.0, -14.0])  # just outside the tavern's door
BUILDINGS = [  # kind, x, z, turned (degrees): round the square, doors toward it
    ("tavern", 0.0, -20.0, 0), ("market_hall", 20.0, -4.0, 270), ("smithy", -20.0, 2.0, 90),
    ("chapel", 2.0, 24.0, 180), ("cottage", -18.0, -22.0, 45), ("cottage", 20.0, 20.0, 225),
    ("townhouse", 18.0, -22.0, 315), ("cottage", -20.0, 22.0, 135), ("windmill", -42.0, -8.0, 90),
    ("barn", 40.0, 12.0, 270),
]
PROPS = [("well", 0.0, 0.0, 0), ("market_stall", 11.0, -8.0, 270), ("market_stall", 11.0, 1.0, 270),
         ("barrel", 7.0, -15.0, 0), ("crates", -7.0, -15.0, 20), ("haystack", 34.0, 18.0, 0),
         ("signpost", 26.0, -30.0, 135), ("brazier", -4.0, -12.0, 0), ("brazier", 4.0, -12.0, 0),
         ("trough", -12.0, 8.0, 90), ("woodpile", -13.0, -4.0, 90), ("beehives", -28.0, 26.0, 0)]
FIRES = [((-4.0, 1.45, -12.0), 0.8), ((4.0, 1.45, -12.0), 0.8), ((CAMP[0], 0.05, CAMP[2]), 1.5)]
NPCS = [  # name, archetype, where, clip
    ("Guard Hal", "guard", (4.0, 3.5), "idle"), ("Mira the merchant", "merchant", (8.5, -3.5), "wave"),
    ("Bram the smith", "blacksmith", (-14.0, 4.0), "work"), ("Father Olin", "cleric", (2.0, 16.0), "idle"),
    ("Tam", "peasant", (-6.0, -6.0), "walk"),
]
PATRONS = [("farmer", "peasant"), ("hunter", "archer"), ("guard", "guard"), ("beggar", "peasant")]
WOLVES = [(-70.0, 62.0), (-78.0, -52.0), (74.0, 48.0), (30.0, 84.0)]
WEATHERS = ["clear", "autumn", "drizzle", "rain"]  # in turn, WEATHER_TIME seconds each
WEATHER_TIME = 75.0
SMALL_TALK = ["Fine day for it. Mind the woods to the north-east.", "The mill's been quiet since the bandits came.",
              "Mira's potions taste of turnip, but they work.", "Bram says a sharp blade beats a strong arm.",
              "Wolves in the hills again. Stay on the trail."]

view = gl.window("Thornbury")
ui = imgui.Renderer(view)
pad = touch.layer(view)
attack_btn = pad.button((0.8, 0.62, 1, 1), name="attack")
talk_btn = pad.button((0.8, 0.38, 1, 0.6), name="talk")
move = pad.stick((0, 0.3, 0.45, 1), radius=70)
look = pad.drag((0.45, 0.1, 1, 1))
cam = scene.Camera(fov=60, near=0.2, far=300)
keys, tapped = set(), set()  # keys held now; keys pressed since the last frame (a quick tap can come and go in one)


def key_down(e):
    keys.add(e.keysym.lower())
    tapped.add(e.keysym.lower())


view.master.bind("<KeyPress>", key_down)
view.master.bind("<KeyRelease>", lambda e: keys.discard(e.keysym.lower()))
gpu = {}
game = {"state": "menu", "choice": 0, "time": 0.0, "npcs": [], "bandits": [], "wolves": [], "quest": 0,
        "carrying": False, "inside": False}
sounds = {}  # looping sounds playing now: the air, the weather


# --------------------------------------------------------------------------- the land

def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def clearing(x, z):
    """Metres from (x, z) to the nearest flat place: the village, the trail, the camp and the pond
    (negative inside them)."""
    t = np.clip((x * CAMP[0] + z * CAMP[2]) / (CAMP[0] ** 2 + CAMP[2] ** 2), 0, 1)
    return np.minimum.reduce([np.hypot(x, z) - 54, np.hypot(x - CAMP[0] * t, z - CAMP[2] * t) - 6,
                              np.hypot(x - CAMP[0], z - CAMP[2]) - 16, np.hypot(x - POND[0], z - POND[2]) - 14])


def make_land():
    """Generated hills, flattened where the village, the trail and the camp stand, with a dip for the pond."""
    land = procgen.landscape("hills", seed=4, size=60, cell=4.0, water=None)
    xs = np.arange(land.n + 1) * land.cell - land.half
    x, z = np.meshgrid(xs, xs)  # heights[j, i] is at (xs[i], xs[j])
    h = (land.heights - land.heights.min()) * smooth(clearing(x, z) / 26.0)
    h -= 2.0 * np.sqrt(np.clip(1 - np.hypot(x - POND[0], z - POND[2]) / 11.0, 0, 1))
    return type(land)(h, land.cell, None, None, land.palette, land.seed, land.style)


def height(x, z):
    return float(gpu["land"].height_at(x, z)) if "land" in gpu else 0.0


def ground_texture():
    """The village ground: paving round the well, lanes, the trail and the camp's trampled dirt, on grass;
    clear (alpha 0) where the hills and the pond take over."""
    n, size = 512, 240.0
    rng = np.random.default_rng(7)
    y, x = (np.mgrid[0:n, 0:n] + 0.5) / n * size - size / 2
    noise = np.zeros((n, n))
    for k in range(5):  # octaves of smooth value noise
        cells = 8 * 2 ** k
        grid = rng.random((cells + 1, cells + 1))
        gx, gy = (x / size + 0.5) * cells, (y / size + 0.5) * cells
        i, j = gx.astype(int).clip(0, cells - 1), gy.astype(int).clip(0, cells - 1)
        fx, fy = gx - i, gy - j
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        top = grid[j, i] * (1 - fx) + grid[j, i + 1] * fx
        bottom = grid[j + 1, i] * (1 - fx) + grid[j + 1, i + 1] * fx
        noise += (top * (1 - fy) + bottom * fy) / 2 ** k
    noise = (noise - noise.min()) / np.ptp(noise)
    grass = np.array([0.35, 0.5, 0.22]) + (noise[..., None] - 0.5) * np.array([0.2, 0.22, 0.1])
    stone = np.array([0.58, 0.55, 0.5]) + (noise[..., None] - 0.5) * 0.15
    dirt = np.array([0.52, 0.42, 0.3]) + (noise[..., None] - 0.5) * 0.1
    square = np.clip(15 - np.hypot(x, y), 0, 1)
    t = np.clip((x * CAMP[0] + y * CAMP[2]) / (CAMP[0] ** 2 + CAMP[2] ** 2), 0, 1)  # the trail to the camp
    trail = np.clip(2.2 - np.hypot(x - CAMP[0] * t, y - CAMP[2] * t) - noise, 0, 1)
    lanes = np.clip(1.6 - np.minimum(np.abs(x), np.abs(y)) / 1.6, 0, 1) * (np.hypot(x, y) < 34)
    camp = np.clip(9 - np.hypot(x - CAMP[0], y - CAMP[2]) - noise * 2, 0, 1)
    dirt_k = np.maximum(np.maximum(trail, camp), lanes)[..., None]
    rgb = grass * (1 - dirt_k) + dirt * dirt_k
    rgb = rgb * (1 - square[..., None]) + stone * square[..., None]
    alpha = (clearing(x, y) + noise * 6 < 1.0) & (np.hypot(x - POND[0], y - POND[2]) > 11 + noise * 2)
    return np.concatenate([np.clip(rgb, 0, 1), alpha[..., None].astype(float)], axis=2)


# --------------------------------------------------------------------------- building the world

def collider(model, x, z, yaw, inset=0.0):
    """A turned box on the ground: (x, z, angle, x0, z0, x1, z1), the model's own bounds
    (shrunk by inset) about its centre (x, z), turned yaw degrees about y."""
    lo, hi = model.world_mesh().bounds()
    return (x, z, math.radians(yaw), lo[0] + inset, lo[2] + inset, hi[0] - inset, hi[2] - inset)


def build_world():
    """Builds everything a step at a time: a generator for procgen.Loader, yielding (progress, what's next)."""
    rng = random.Random(11)
    yield 0.02, "Raising the hills"
    gpu["land"] = make_land()
    gpu["terrain"] = procgen.Terrain(gpu["land"], chunks=6)
    yield 0.08, "Laying the village square"
    gpu["ground_tex"] = scene.Texture(ground_texture(), repeat=False)
    h = 120.0
    gpu["ground"] = scene.Mesh([(-h, 0.04, h), (h, 0.04, h), (h, 0.04, -h), (-h, 0.04, h), (h, 0.04, -h),
                                (-h, 0.04, -h)], [(0, 1, 0)] * 6,
                               [(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)])
    gpu["pond"] = procgen.Water(24.0, 24.0, POND_LEVEL, (POND[0], POND[2]), seed=3, tile=5.0, colour=(40, 82, 96))
    placed, boxes, circles = [], [], [(POND[0], POND[2], 8.5)]
    for k, (kind, x, z, yaw) in enumerate(BUILDINGS):
        yield 0.1 + 0.25 * k / len(BUILDINGS), f"Building the {kind.replace('_', ' ')}"
        m = procgen.build("medieval/building", kind, seed=len(placed))
        placed.append((m, procgen.yaw_matrix(x, 0, z, yaw)))
        boxes.append(collider(m, x, z, yaw, inset=0.3))
    yield 0.36, "Setting out the props"
    for kind, x, z, yaw in PROPS:
        m = procgen.build("medieval/prop", kind, seed=1)
        placed.append((m, procgen.yaw_matrix(x, 0, z, yaw)))
        lo, hi = m.world_mesh().bounds()
        circles.append((x, z, max(0.4, min(hi[0] - lo[0], hi[2] - lo[2]) / 2)))
    yield 0.4, "Pitching the bandits' camp"
    for kind, offset, yaw in (("tent", (-5, -4), 30), ("tent", (4, -6), -20), ("campfire", (0, 0), 0),
                              ("log_seat", (2.5, 1.5), 70), ("firewood", (-4, 3), 0)):
        m = procgen.build("forest/camp", kind, seed=2)
        x, z = CAMP[0] + offset[0], CAMP[2] + offset[1]
        placed.append((m, procgen.yaw_matrix(x, 0, z, yaw)))
        if kind == "tent":
            boxes.append(collider(m, x, z, yaw))
    trees = []
    for k in range(700):  # the forest: everywhere but the village, the trail, the camp and the pond
        if k % 100 == 0:
            yield 0.45 + 0.2 * k / 700, "Growing the forest"
        x, z = rng.uniform(-115, 115), rng.uniform(-115, 115)
        t = max(0.0, min(1.0, (x * CAMP[0] + z * CAMP[2]) / (CAMP[0] ** 2 + CAMP[2] ** 2)))
        if math.hypot(x, z) < 48 + rng.uniform(0, 10) or math.hypot(x - CAMP[0] * t, z - CAMP[2] * t) < 4 \
                or math.hypot(x - CAMP[0], z - CAMP[2]) < 14 or math.hypot(x - POND[0], z - POND[2]) < 13:
            continue
        kind = rng.choice(["oak", "oak", "pine", "birch", "spruce", "maple"]) if rng.random() < 0.75 else \
            rng.choice(["round", "fern", "berry"])
        asset = "forest/tree" if kind in ("oak", "pine", "birch", "spruce", "maple") else "forest/bush"
        key = (asset, kind, rng.randrange(2))
        if key not in gpu:
            gpu[key] = procgen.build(asset, kind, seed=key[2])
        trees.append((gpu[key], procgen.yaw_matrix(x, height(x, z) - 0.1, z, rng.uniform(0, 360),
                                                   rng.uniform(0.8, 1.25))))
        if asset == "forest/tree":
            circles.append((x, z, 0.6))
    yield 0.66, "Scattering rocks"
    for kind in ("boulder", "mossy", "cluster"):
        for _ in range(12):
            x, z = rng.uniform(-110, 110), rng.uniform(-110, 110)
            if math.hypot(x, z) > 40 and math.hypot(x - CAMP[0], z - CAMP[2]) > 12 \
                    and math.hypot(x - POND[0], z - POND[2]) > 12:
                rock = procgen.build("forest/rock", kind, seed=1)
                trees.append((rock, procgen.yaw_matrix(x, height(x, z) - 0.2, z, rng.uniform(0, 360))))
                circles.append((x, z, 1.4))
    yield 0.7, "Merging the village and the forest"
    gpu["village"] = procgen.Static.merge(placed)
    gpu["forest"] = procgen.Static.merge(trees)
    gpu["chest"] = procgen.Rig(procgen.build("items/treasure", "chest", seed=3))
    game["boxes"], game["circles"] = boxes, circles
    yield 0.74, "Furnishing the tavern"
    tavern()
    yield 0.8, "Painting the item pictures"
    gpu["icons"] = icons()
    yield 0.84, "Waking the wolves"
    gpu["wolf"] = procgen.Rig(procgen.build("creatures/beast", "wolf", seed=4))
    yield 0.87, "Painting the skies and the weather"
    gpu["weather"] = {w: procgen.Weather(w, 5, box=(40.0, 20.0, 40.0), limit=1200) for w in WEATHERS}
    gpu["skies"] = {p: procgen.Sky(p, 5, 512) for p in {gpu["weather"][w].preset["sky"] for w in WEATHERS}}
    yield 0.92, "Lighting the fires"
    gpu["fx"] = procgen.Effects()
    for pos, size in FIRES:
        gpu["fx"].spawn("fire", pos, size, hold=1e9, anchor=0.0)
    gpu["puddles"] = procgen.Decals(["puddle", "blood_splat", "blood_pool", "paw_prints", "footprints"], seed=2)
    for k in range(4):
        procgen.sound(["sword_swing", "sword_hit", "footstep_grass", "footstep_stone"][k])
    yield 0.96, "Tuning the fiddles"
    gpu["music"] = procgen.Music("village", 1, volume=0.35)
    yield 1.0, "Ready"


def tavern():
    """The tavern's inside: a generated room with its walkable floor, a keeper with her own talk, and patrons."""
    room = procgen.build("interior/room", "tavern", seed=3, cutaway="front")
    spots = room.meta["spots"]
    gpu["room"] = procgen.Static(room)
    gpu["room_nav"] = procgen.nav(room, cell=0.25, agent_radius=0.3)
    gpu["room_spots"] = spots
    town = "Thornbury"
    keeper = rpg.npc("innkeeper", 3, town_name=town)
    x, _, z, a = spots["keeper"]
    people = [{"name": keeper["name"], "kind": "innkeeper", "rig": "merchant", "pos": np.array([x, 0.0, z]),
               "yaw": 0.0, "clip": "idle", "t": 0.0, "info": keeper, "home": np.array([x, 0.0, z])}]
    seats = spots["seats"]
    for k, (role, rig) in enumerate(PATRONS):
        if k * 3 >= len(seats):
            break
        x, _, z, a = seats[k * 3]
        info = rpg.npc(role, 10 + k, town_name=town)
        people.append({"name": info["name"], "kind": "patron", "rig": rig, "pos": np.array([x, 0.0, z]),
                       "yaw": math.degrees(a), "clip": "idle", "t": k * 0.7, "info": info,
                       "home": np.array([x, 0.0, z])})
    gpu["patrons"] = people
    gpu["tavern_name"] = rpg.tavern(3)
    hx, _, hz, _ = spots["hearth"]
    gpu["hearth_fx"] = procgen.Effects()
    gpu["hearth_fx"].spawn("fire", (hx - 1.05, 0.15, hz), 0.9, hold=1e9, anchor=0.0)
    for p in people:
        character(p["rig"], 3, ["wave", "work"])


def character(kind, seed=1, extra=()):
    key = ("char", kind, seed)
    if key not in gpu:
        model = procgen.build("characters/fantasy", kind, seed=seed, style="stylized")
        gpu[key] = procgen.Rig(model, clips=procgen.clips(model, ["idle", "walk", "run", "attack", "hit", "die",
                                                                  *extra]))
    return gpu[key]


def icons():
    """Item pictures for the bag, drawn once into textures with a RenderTarget."""
    r = procgen.renderer()
    shots = {"potion": ("items/consumable", "health_potion"), "gold": ("items/treasure", "coin_pile"),
             "chest": ("items/treasure", "chest"), "knight": ("items/melee", "longsword"),
             "barbarian": ("items/melee", "battleaxe"), "rogue": ("items/melee", "dagger")}
    out = {}
    for name, (asset, variant) in shots.items():
        model = procgen.build(asset, variant, seed=1)
        mesh = procgen.Static(model)
        lo, hi = mesh.bounds
        size = float(np.max(hi - lo))
        centre = (lo + hi) / 2
        side = np.full(3, 0.35)
        side[int(np.argmin(hi - lo))] = 1.0  # look at its broad side: a blade face-on, not edge-on
        target = scene.RenderTarget(96, 96)
        icon_cam = scene.Camera(position=centre + scene.normalize(side) * size * 1.7, target=centre, fov=40,
                                near=0.01, far=size * 10)
        with target:
            scene.clear((0.16, 0.14, 0.12, 1))
            r.begin(icon_cam, target)
            mesh.draw(r)
            r.end()
        out[name] = target
    return out


def new_game(cls):
    hp, dmg, cool, _ = CLASSES[cls]
    game.update(state="play", cls=cls, hp=hp, max_hp=hp, dmg=dmg, swing=cool, gold=20, potions=1, level=1,
                quest=0, carrying=False, pos=np.array([0.0, 0.0, 8.0]), yaw=180.0, inside=False, node="start",
                shop=False, cam_yaw=0.0, cam_pitch=20.0, attack=None, hurt=0.0, talking=None, bag=False, msg="",
                msg_t=0.0, moving=0.0, t=0.0, bandits=[], wolves=[], kills=0, step_t=0.0, weather_t=0.0)
    rng = random.Random(5)
    for k in range(5):
        kind = "barbarian" if k % 2 else "rogue"
        a = k / 5 * math.tau
        home = CAMP + (math.cos(a) * 6, 0, math.sin(a) * 6)
        game["bandits"].append({"kind": kind, "seed": 20 + k % 2, "pos": home.copy(), "home": home,
                                "yaw": rng.uniform(0, 360), "hp": 40, "state": "idle", "t": rng.random(),
                                "struck": False, "hit": 0.0, "cool": 0.0, "rig": character(kind, 20 + k % 2),
                                "speed": 4.2, "dmg": 9, "sight": 15, "reach": 2.3})
    for x, z in WOLVES:
        home = np.array([x, height(x, z), z])
        game["wolves"].append({"kind": "wolf", "pos": home.copy(), "home": home, "yaw": rng.uniform(0, 360),
                               "hp": 30, "state": "idle", "t": rng.random(), "struck": False, "hit": 0.0,
                               "cool": 0.0, "rig": gpu["wolf"], "speed": 5.6, "dmg": 6, "sight": 13, "reach": 2.0})
    game["npcs"] = [{"name": n, "kind": k, "pos": np.array([x, 0.0, z]), "yaw": 0.0, "clip": c, "t": 0.0,
                     "home": np.array([x, 0.0, z])} for n, k, (x, z), c in NPCS]
    for npc in game["npcs"]:
        character(npc["kind"], 3, ["wave", "work"])
    set_weather(0)
    say("Thornbury. The guard by the well looks worried.")


def say(text):
    game["msg"], game["msg_t"] = text, 4.0


def sound(name, at=None, volume=0.8, pitch=1.0):
    """A sound in the world, from at (quieter and to one side the further off it is), or right here."""
    return procgen.play(name, volume, pitch * random.uniform(0.94, 1.06), at=at, camera=cam, reach=30)


def loop_sound(slot, name, volume=0.3):
    """Keeps one looping sound per slot (the air, the weather), fading the old one out."""
    old = sounds.pop(slot, None)
    if old is not None:
        old.fade(1.5)
    if name:
        sounds[slot] = procgen.play(name, volume, loop=True)


def set_weather(k):
    """Moves the weather on to WEATHERS[k]: its particles, sky, sounds and, when wet, puddles."""
    name = WEATHERS[k % len(WEATHERS)]
    game["weather"] = name
    w = gpu["weather"][name]
    puddles = gpu["puddles"]
    puddles.clear()
    if w.preset["wet"]:
        rng = random.Random(k)
        for _ in range(int(30 * w.preset["wet"])):
            a, d = rng.uniform(0, math.tau), rng.uniform(2, 30)
            x, z = math.cos(a) * d, math.sin(a) * d
            if all(push_out(np.array([x, 0.0, z]), 0.8)[[0, 2]] == (x, z)):  # not under a house
                puddles.add("puddle", x, z, 0.04, size=rng.uniform(1.2, 2.6), color=(1, 1, 1, w.preset["wet"]))
    if not game["inside"]:
        loop_sound("air", "amb_forest", 0.25)
        loop_sound("weather", w.preset["ambient"], 0.35)


# --------------------------------------------------------------------------- moving about

def push_out(p, radius):
    for cx, cz, angle, x0, z0, x1, z1 in game["boxes"]:
        c, s = math.cos(angle), math.sin(angle)
        wx, wz = p[0] - cx, p[2] - cz
        lx, lz = wx * c - wz * s, wx * s + wz * c  # into the box's own frame
        qx, qz = min(max(lx, x0), x1), min(max(lz, z0), z1)
        dx, dz = lx - qx, lz - qz
        d = math.hypot(dx, dz)
        if d >= radius:
            continue
        if d < 1e-6:  # inside: out the nearest side
            exits = [(lx - x0, -1, 0), (x1 - lx, 1, 0), (lz - z0, 0, -1), (z1 - lz, 0, 1)]
            depth, ex, ez = min(exits)
            mx, mz = ex * (depth + radius), ez * (depth + radius)
        else:
            mx, mz = dx / d * (radius - d), dz / d * (radius - d)
        p[0] += mx * c + mz * s  # the correction, back into the world
        p[2] += -mx * s + mz * c
    for x, z, r in game["circles"]:
        dx, dz = p[0] - x, p[2] - z
        d = math.hypot(dx, dz)
        if 1e-6 < d < r + radius:
            p[0] += dx / d * (r + radius - d)
            p[2] += dz / d * (r + radius - d)
    p[0] = min(max(p[0], -112), 112)
    p[2] = min(max(p[2], -112), 112)
    return p


def walk_outside(p, v, radius):
    """p moved by v, kept out of walls and on the ground."""
    p = push_out(p + v, radius)
    p[1] = height(p[0], p[2])
    return p


def walk_inside(p, v):
    """p moved by v over the tavern's walkable floor: sliding along what blocks it."""
    grid = gpu["room_nav"]
    for d in (v, (v[0], 0, 0), (0, 0, v[2])):
        q = p + d
        n = grid.node_at(q[0], p[1], q[2])
        if n is not None and abs(grid.node_y[n] - p[1]) <= 0.4:
            q[1] = grid.node_y[n]
            return q
    return p


def heading(v):
    return math.degrees(math.atan2(v[0], v[2]))


def turn_toward(a, b, step):
    d = (b - a + 180) % 360 - 180
    return a + max(-step, min(step, d))


def flat(v):
    return float(math.hypot(v[0], v[2]))


def people():
    return gpu["patrons"] if game["inside"] else game["npcs"]


def nearest_npc():
    near = [(flat(n["pos"] - game["pos"]), n) for n in people()]
    d, npc = min(near, key=lambda n: n[0])
    return npc if d < (2.4 if game["inside"] else 3.2) else None


def ground_kind(p):
    if game["inside"]:
        return "wood"
    d = math.hypot(p[0], p[2])
    return "stone" if d < 15 else "gravel" if clearing(p[0], p[2]) < -2 and d > 48 else "grass"


def go_inside(inside):
    s = game
    s["inside"], s["talking"], s["shop"] = inside, None, False
    sound("door_creak", volume=0.7)
    if inside:
        x, _, z, _ = gpu["room_spots"]["door"]
        n = gpu["room_nav"].nearest(x, 0.0, z)
        s["pos"], s["yaw"], s["cam_yaw"] = np.array(gpu["room_nav"].centre(n)), 180.0, 0.0
        for b in s["bandits"] + s["wolves"]:
            if b["state"] in ("chase", "attack"):
                b["state"] = "home"
        loop_sound("air", "amb_tavern", 0.35)
        loop_sound("weather", None)
        switch_music("tavern")
        say(f"{gpu['tavern_name']}. Warm, loud, and smelling of stew.")
    else:
        s["pos"], s["yaw"], s["cam_yaw"] = TAVERN_DOOR + (0, 0, 1.5), 0.0, 0.0
        set_weather(WEATHERS.index(s["weather"]))
        switch_music("village")


def switch_music(mood):
    old = gpu.get("music")
    if old is not None:
        old.stop()
    gpu["music"] = procgen.Music(mood, 1, volume=0.35)


def strike(foe, damage):
    """The hero's blow lands on a bandit or a wolf."""
    s = game
    foe["hp"] -= damage
    foe["hit"], foe["state"] = 0.25, "chase"
    sound("sword_hit", foe["pos"], 0.9)
    gpu["puddles"].add("blood_splat", foe["pos"][0], foe["pos"][2], foe["pos"][1] + 0.05,
                       size=random.uniform(0.6, 1.0))
    if foe["kind"] == "wolf":
        voice(foe, "hurt" if foe["hp"] > 0 else "die")
    if foe["hp"] > 0:
        return
    foe["state"], foe["t"] = "dead", 0.0
    s["kills"] += 1
    gpu["puddles"].add("blood_pool", foe["pos"][0], foe["pos"][2], foe["pos"][1] + 0.05)
    if foe["kind"] == "wolf":
        say("The wolf falls still.")
    else:
        sound("death_cry", foe["pos"])
        loot = random.randint(8, 18)
        s["gold"] += loot
        sound("coin", volume=0.6)
        say(f"The bandit falls. You find {loot} gold.")


def voice(foe, what):
    name, pitch = foe["rig"].model.meta["voice"][what]
    sound(name, foe["pos"], 0.9, pitch)


def step_foes(dt):
    s = game
    for b in s["bandits"] + s["wolves"]:
        b["t"] += dt
        b["hit"] = max(0.0, b["hit"] - dt)
        b["cool"] -= dt
        if b["state"] == "dead" or s["inside"]:
            continue
        to = s["pos"] - b["pos"]
        d = flat(to)
        if b["state"] == "idle" and d < b["sight"]:
            b["state"] = "chase"
            if b["kind"] == "wolf":
                voice(b, "alert")
                say("Wolves!")
            else:
                sound("grunt", b["pos"])
                say("Bandits!")
        if b["state"] == "chase" and flat(b["pos"] - b["home"]) > 32:
            b["state"] = "home"
        if b["state"] == "home":
            v = b["home"] - b["pos"]
            if flat(v) < 1.0:
                b["state"], b["hp"] = "idle", max(b["hp"], 40 if b["kind"] != "wolf" else 30)
            else:
                b["pos"] = walk_outside(b["pos"], scene.normalize(v * (1, 0, 1)) * 3.5 * dt, 0.4)
                b["yaw"] = heading(v)
        elif b["state"] == "chase":
            b["yaw"] = heading(to)
            if d > 1.7:
                b["pos"] = walk_outside(b["pos"], to * (1, 0, 1) / max(d, 1e-6) * b["speed"] * dt, 0.4)
            elif b["cool"] <= 0:
                b["state"], b["t"], b["struck"] = "attack", 0.0, False
                if b["kind"] == "wolf":
                    voice(b, "attack")
                else:
                    sound("sword_swing", b["pos"], 0.6)
        elif b["state"] == "attack":
            length = b["rig"].clip_length("attack")
            if b["t"] > length * 0.5 and not b["struck"]:
                b["struck"] = True
                if d < b["reach"]:
                    s["hp"] -= b["dmg"]
                    s["hurt"] = 0.3
                    sound("hurt", volume=0.7)
            if b["t"] >= length:
                b["state"], b["cool"] = "chase", 0.8


def step(dt):
    s = game
    s["t"] += dt
    s["msg_t"] -= dt
    s["hurt"] = max(0.0, s["hurt"] - dt)
    s["weather_t"] += dt
    if s["weather_t"] > WEATHER_TIME:
        s["weather_t"] = 0.0
        set_weather(WEATHERS.index(s["weather"]) + 1)
        say({"clear": "The clouds part.", "autumn": "The wind picks up; leaves blow across the square.",
             "drizzle": "It starts to drizzle.", "rain": "The heavens open."}[s["weather"]])
    dx, dy = look.take()
    s["cam_yaw"] -= dx / pad.scale * 0.35 + (("e" in keys) - ("q" in keys)) * 100 * dt
    if s["inside"]:  # the tavern is seen through its missing front wall
        s["cam_yaw"] = max(-40.0, min(40.0, s["cam_yaw"]))
    s["cam_pitch"] = max(5.0, min(60.0, s["cam_pitch"] + dy / pad.scale * 0.25))
    mx, my = move.value
    mx += ("d" in keys) - ("a" in keys)
    my += ("s" in keys) - ("w" in keys)
    push = min(1.0, math.hypot(mx, my))
    talking = s["talking"] is not None or s["bag"]
    if push > 0.1 and s["attack"] is None and not talking:
        yc = math.radians(s["cam_yaw"])
        fwd, right = np.array([-math.sin(yc), 0, -math.cos(yc)]), np.array([math.cos(yc), 0, -math.sin(yc)])
        direction = scene.normalize(fwd * -my + right * mx)
        speed = (3.2 if s["inside"] else 6.5) if push > 0.75 else 2.6
        v = direction * speed * push * dt
        s["pos"] = walk_inside(s["pos"], v) if s["inside"] else walk_outside(s["pos"], v, 0.45)
        s["yaw"] = turn_toward(s["yaw"], heading(direction), 600 * dt)
        s["moving"] = speed * push
        s["step_t"] -= dt * speed / 2.6
        if s["step_t"] <= 0:
            s["step_t"] = 0.5
            sound(f"footstep_{ground_kind(s['pos'])}", volume=0.35)
    else:
        s["moving"] = 0.0
    # attacking
    rig = character(s["cls"])
    if (attack_btn.pressed or "space" in keys or "space" in tapped) and s["attack"] is None and not talking \
            and not s["inside"]:
        s["attack"], s["struck"] = 0.0, False
        sound("sword_swing", volume=0.6)
    if s["attack"] is not None:
        length = rig.clip_length("attack")
        s["attack"] += dt * length / s["swing"]  # the swing plays out in the class's swing time
        if s["attack"] > length * 0.45 and not s["struck"]:
            s["struck"] = True
            for b in s["bandits"] + s["wolves"]:
                v = b["pos"] - s["pos"]
                angle = abs((heading(v) - s["yaw"] + 180) % 360 - 180)
                if b["hp"] > 0 and flat(v) < 2.6 and angle < 75:
                    strike(b, s["dmg"] + 4 * (s["level"] - 1))
        if s["attack"] >= length:
            s["attack"] = None
    step_foes(dt)
    # villagers: the peasant strolls; everyone faces you when you're near
    for npc in people():
        npc["t"] += dt
        v = s["pos"] - npc["pos"]
        if npc["kind"] == "peasant" and flat(v) > 4:
            a = npc["t"] * 0.15
            goal = npc["home"] + (math.cos(a) * 7, 0, math.sin(a) * 4)
            w = goal - npc["pos"]
            if flat(w) > 0.1:
                npc["pos"] = push_out(npc["pos"] + w / flat(w) * min(flat(w), 1.4 * dt), 0.4)
                npc["yaw"], npc["clip"] = heading(w), "walk"
        elif flat(v) < 6 and npc["kind"] != "patron":
            npc["yaw"] = turn_toward(npc["yaw"], heading(v), 200 * dt)
            if npc["kind"] == "peasant":
                npc["clip"] = "idle"
    # the strongbox, the tavern's door, then talking
    s["near"] = None
    door = np.array(gpu["room_spots"]["door"][:3])
    if s["inside"] and flat(door - s["pos"]) < 1.4:
        s["near"] = "out"
    elif not s["inside"] and flat(TAVERN_DOOR - s["pos"]) < 2.2:
        s["near"] = "in"
    elif s["quest"] == 1 and not s["carrying"] and not s["inside"] and flat(STRONGBOX - s["pos"]) < 2.2:
        s["near"] = "chest"
    elif nearest_npc() is not None:
        s["near"] = nearest_npc()["name"]
    if (talk_btn.pressed or "f" in tapped) and s["near"] and s["talking"] is None:
        if s["near"] == "chest":
            s["carrying"] = True
            sound("pickup")
            say("You heave the strongbox onto your back. Back to the guard!")
        elif s["near"] in ("in", "out"):
            go_inside(s["near"] == "in")
        else:
            s["talking"], s["node"], s["shop"] = s["near"], "start", False
            npc = nearest_npc()
            if npc.get("info"):
                s["line"] = random.choice(npc["info"]["lines"]["rumours"] + npc["info"]["lines"]["idle"])
    if "i" in tapped:
        s["bag"] = not s["bag"]
    if s["hp"] <= 0:  # wake up at the chapel, a little poorer
        lost = s["gold"] // 2
        sound("death_cry")
        if s["inside"]:
            go_inside(False)
        s.update(hp=s["max_hp"] // 2, gold=s["gold"] - lost, pos=np.array([2.0, 0.0, 14.0]), attack=None)
        say(f"You wake in the chapel. Father Olin found you, but {lost} gold didn't make it.")
        for b in s["bandits"] + s["wolves"]:
            if b["state"] != "dead":
                b["state"] = "home"


# --------------------------------------------------------------------------- talking

def pay(cost, what):
    s = game
    if s["gold"] < cost:
        sound("ui_error", volume=0.5)
        say("Not enough gold.")
        return False
    s["gold"] -= cost
    sound("coin", volume=0.6)
    say(what)
    return True


def innkeeper(npc):
    """The innkeeper's generated talk: a tree of lines and answers, and a shop of food."""
    s = game
    tree, shop = npc["info"]["tree"], npc["info"]["shop"]
    if s["shop"]:
        imgui.text_wrapped(f"Here's what's in the kitchen. (You have {s['gold']} gold.)")
        for item in shop[:5]:
            heal = item["stats"].get("amount", 0)
            if imgui.button(f"{item['name']}: {item['price']} gold, heals {heal}", (-1, 36)):
                if pay(item["price"], f"You eat the {item['name'].lower()}. +{heal} health."):
                    s["hp"] = min(s["max_hp"], s["hp"] + heal)
        if imgui.button("That's all", (-1, 36)):
            s["shop"] = False
        return
    node = tree[s["node"]]
    imgui.text_wrapped(node["text"])
    for k, option in enumerate(node["options"]):
        if imgui.button(f"{option['text']}##{k}", (-1, 36)):
            if option.get("action") == "open_shop":
                s["shop"] = True
            s["node"] = option.get("next", "start")


def dialogue(f):
    s = game
    npc = next(n for n in people() if n["name"] == s["talking"])
    imgui.set_next_window_pos((f.width / 2, f.height - 20), imgui.Cond_.always, (0.5, 1.0))
    imgui.set_next_window_size((min(f.width - 40, 560), 0))
    imgui.begin(npc["name"], None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_resize
                | imgui.WindowFlags_.no_move | imgui.WindowFlags_.always_auto_resize)
    kind = npc["kind"]
    if kind == "guard":
        if s["quest"] == 0:
            imgui.text_wrapped("Bandits raided us last night and carried off the village strongbox. Their camp "
                               "is out along the trail to the north-east. Bring the box back and it's 120 gold.")
            if imgui.button("I'll get it back", (-1, 40)):
                s["quest"], s["talking"] = 1, None
                sound("page_turn", volume=0.6)
                say("Quest: recover the strongbox from the bandit camp (north-east).")
        elif s["quest"] == 1 and s["carrying"]:
            imgui.text_wrapped("The strongbox! You've done Thornbury a great service. Here, as promised.")
            if imgui.button("Take the reward", (-1, 40)):
                s.update(quest=2, carrying=False, gold=s["gold"] + 120, talking=None)
                sound("quest_complete")
                say("Quest complete: +120 gold.")
        elif s["quest"] == 1:
            imgui.text_wrapped("The camp is north-east, along the trail. Watch yourself out there.")
        else:
            imgui.text_wrapped("Thornbury sleeps easier tonight. Thank you, friend.")
    elif kind == "merchant":
        imgui.text_wrapped(f"Potions! Good for what ails you. 15 gold each. (You have {s['gold']} gold.)")
        if imgui.button("Buy a health potion (15)", (-1, 40)) and pay(15, "You buy a potion."):
            s["potions"] += 1
    elif kind == "blacksmith":
        cost = 40 * s["level"]
        imgui.text_wrapped(f"I can put a better edge on that. {cost} gold. (Sharpened {s['level'] - 1} times.)")
        if imgui.button(f"Sharpen my weapon ({cost})", (-1, 40)) and pay(cost, "Your weapon gleams: +4 damage."):
            s["level"] += 1
            sound("sword_hit", volume=0.5)
    elif kind == "cleric":
        imgui.text_wrapped("Peace be with you. A donation of 10 gold, and I'll tend your wounds.")
        if imgui.button("Heal me (10)", (-1, 40)) and pay(10, "You feel whole again."):
            s["hp"] = s["max_hp"]
            sound("heal")
    elif kind == "innkeeper":
        innkeeper(npc)
    elif kind == "patron":
        imgui.text_wrapped(s.get("line", ""))
    else:
        imgui.text_wrapped(SMALL_TALK[int(s["t"] / 5) % len(SMALL_TALK)])
    if imgui.button("Goodbye", (-1, 36)):
        s["talking"] = None
    imgui.end()


def bag(f):
    s = game
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.begin("Bag", None, imgui.WindowFlags_.always_auto_resize | imgui.WindowFlags_.no_collapse)
    rows = [(s["cls"], f"{s['cls'].title()}'s weapon, sharpened {s['level'] - 1} times"),
            ("gold", f"{s['gold']} gold"), ("potion", f"{s['potions']} health potions")]
    if s["carrying"]:
        rows.append(("chest", "Thornbury's strongbox"))
    for icon, label in rows:
        tex = gpu["icons"][icon].texture
        imgui.image(tex.id, (64 * pad.scale, 64 * pad.scale), (0, 1), (1, 0))
        imgui.same_line()
        imgui.text(label)
    if imgui.button("Drink a potion", (-1, 40)) and s["potions"] > 0 and s["hp"] < s["max_hp"]:
        s["potions"] -= 1
        s["hp"] = min(s["max_hp"], s["hp"] + 50)
        sound("potion_drink")
    if imgui.button("Close", (-1, 36)):
        s["bag"] = False
    imgui.end()


# --------------------------------------------------------------------------- drawing

def place_camera(target, yaw, pitch, distance):
    yc, pc = math.radians(yaw), math.radians(pitch)
    cam.target = target
    back = np.array([math.sin(yc) * math.cos(pc), math.sin(pc), math.cos(yc) * math.cos(pc)])
    cam.position = target + back * distance
    if not game["inside"]:  # never inside a hill
        cam.position[1] = max(cam.position[1], height(cam.position[0], cam.position[2]) + 0.6)


def draw_people(r, crowd):
    for npc in crowd:
        character(npc.get("rig", npc["kind"]), 3).draw(r, procgen.yaw_matrix(*npc["pos"], npc["yaw"]),
                                                      clip=npc["clip"], time=npc["t"])


def draw_hero(r, hero):
    cls, pos, yaw, clip, t, carrying = hero
    m = procgen.yaw_matrix(*pos, yaw)
    character(cls).draw(r, m, clip=clip, time=t)
    if carrying:
        gpu["chest"].draw(r, m @ scene.translate(0, 1.05, -0.35) @ scene.scale(1.6))


def draw_tavern(f, hero):
    r = procgen.renderer()
    L = r.lights
    L.sun_dir, L.sun, L.ambient = (-0.3, -1.0, -0.5), (0.25, 0.22, 0.2), (0.32, 0.26, 0.2)
    L.fog, L.fog_near, L.fog_far = (0.08, 0.06, 0.05), 40.0, 90.0
    hx, _, hz, _ = gpu["room_spots"]["hearth"]
    flicker = 1.0 + 0.12 * math.sin(game["time"] * 13) * math.sin(game["time"] * 7.3)
    L.points = [((hx - 1.0, 0.8, hz), (2.4 * flicker, 1.3 * flicker, 0.5), 8.0),
                ((0.0, 2.6, -1.0), (1.4, 1.0, 0.6), 8.0), ((2.0, 2.4, 2.0), (1.2, 0.9, 0.55), 7.0)]
    scene.clear((0.06, 0.045, 0.035, 1))
    r.begin(cam, f)
    gpu["room"].draw(r)
    draw_people(r, gpu["patrons"])
    draw_hero(r, hero)
    gpu["hearth_fx"].draw(r)
    r.end()


def draw_world(f, hero):
    """The world from cam, with hero: (archetype, position, facing, clip, clip time, carrying the box)."""
    s = game
    r = procgen.renderer()
    L = r.lights
    w = gpu["weather"][s.get("weather", "clear")]
    sky = gpu["skies"][w.preset["sky"]]
    sky.apply(L)
    L.fog_near, L.fog_far = max(L.fog_near, 60.0), max(L.fog_far, 170.0)
    w.apply(L)
    L.fog_near, L.fog_far = max(L.fog_near, 25.0), max(L.fog_far, 90.0)
    flicker = 1.0 + 0.15 * math.sin(s["time"] * 11) * math.sin(s["time"] * 6.1)
    L.nearest([(np.array(p) + (0, 0.6, 0), (2.2 * flicker, 1.3 * flicker, 0.5), 9.0 * size) for p, size in FIRES],
              cam.target, 4)
    scene.clear(sky.clear_colour)
    r.begin(cam, f)
    sky.draw(r)
    gpu["terrain"].draw(r)
    r.draw(gpu["ground"], None, gpu["ground_tex"])
    gpu["pond"].draw(r, s["time"])
    gpu["village"].draw(r)
    gpu["forest"].draw(r)
    gpu["puddles"].draw(r)
    draw_people(r, s["npcs"])
    for b in s["bandits"] + s["wolves"]:
        clip = {"idle": "idle", "chase": "run", "home": "walk", "attack": "attack", "dead": "die"}[b["state"]]
        tint = (1, 0.5, 0.5, 1) if b["hit"] > 0 else (1, 1, 1, 1)
        b["rig"].draw(r, procgen.yaw_matrix(*b["pos"], b["yaw"]), clip=clip, time=b["t"], tint=tint)
    if s["quest"] < 2 and not s["carrying"]:
        gpu["chest"].draw(r, procgen.yaw_matrix(*STRONGBOX, 200, 2.2))
    draw_hero(r, hero)
    gpu["fx"].draw(r)
    w.draw(r)
    r.end()


def hud(f):
    s = game
    dl = imgui.get_foreground_draw_list()
    if s["hurt"] > 0:
        dl.add_rect_filled((0, 0), (f.width, f.height), imgui.color_u32(0.8, 0, 0, s["hurt"]))
    talk = {"chest": "TAKE", "in": "ENTER", "out": "LEAVE"}.get(s["near"], "TALK")
    for btn, label, show in ((attack_btn, "ATTACK", not s["inside"]), (talk_btn, talk, s["near"] is not None)):
        if show:
            x0, y0, x1, y1 = btn.rect()
            dl.add_circle_filled(((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.36,
                                 imgui.color_u32(1, 1, 1, 0.3 if btn.held else 0.15))
            dl.add_text(((x0 + x1) / 2 - 24, (y0 + y1) / 2 - 7), imgui.color_u32(1, 1, 1, 0.9), label)
    if not s["inside"]:  # map: the village, the pond, the camp once you know of it, and you
        k = min(f.width, f.height) * 0.0011
        cx, cy = f.width - 120 * k - 12, 12 + 120 * k
        dl.add_circle_filled((cx, cy), 115 * k, imgui.color_u32(0.15, 0.25, 0.12, 0.8))
        dl.add_circle_filled((cx, cy), 34 * k, imgui.color_u32(0.6, 0.55, 0.45, 0.9))
        dl.add_circle_filled((cx + POND[0] * k, cy + POND[2] * k), 9 * k, imgui.color_u32(0.25, 0.45, 0.6, 0.9))
        if s["quest"] >= 1:
            dl.add_circle_filled((cx + CAMP[0] * k, cy + CAMP[2] * k), 8 * k, imgui.color_u32(1, 0.3, 0.2, 1))
        px, pz = cx + s["pos"][0] * k, cy + s["pos"][2] * k
        a = math.radians(s["yaw"])
        dl.add_circle_filled((px, pz), 4 * pad.scale, imgui.color_u32(1, 1, 1))
        tip = (px + math.sin(a) * 10 * pad.scale, pz + math.cos(a) * 10 * pad.scale)
        dl.add_line((px, pz), tip, imgui.color_u32(1, 1, 1), 2)
    imgui.set_next_window_pos((10, 10))
    imgui.set_next_window_bg_alpha(0.5)
    imgui.begin("status", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize)
    imgui.push_style_color(imgui.Col_.plot_histogram, (0.8, 0.15, 0.15, 1))
    imgui.progress_bar(max(0, s["hp"]) / s["max_hp"], (200 * pad.scale, 0), f"{max(0, int(s['hp']))} / {s['max_hp']}")
    imgui.pop_style_color()
    imgui.text(f"Gold {s['gold']}   Potions {s['potions']}")
    quest = ["Talk to the guard by the well", "Recover the strongbox (north-east)" if not s["carrying"]
             else "Take the strongbox to the guard", "Thornbury is safe"][s["quest"]]
    imgui.text(quest)
    imgui.text(gpu["tavern_name"] if s["inside"] else f"Weather: {s['weather']}")
    if s["msg_t"] > 0:
        imgui.text(s["msg"])
    if imgui.button("Bag", (90 * pad.scale, 0)):
        s["bag"] = not s["bag"]
    imgui.end()


def menu(f):
    s = game
    names = list(CLASSES)
    cls = names[s["choice"]]
    imgui.set_next_window_pos((20, f.height / 2), imgui.Cond_.always, (0, 0.5))
    imgui.set_next_window_size((min(360.0, f.width * 0.45), 0))
    imgui.begin("Thornbury", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_resize
                | imgui.WindowFlags_.no_move)
    imgui.text_wrapped("Bandits have robbed the village of Thornbury. Who will help?")
    for k, name in enumerate(names):
        if imgui.radio_button(name.title(), s["choice"] == k):
            s["choice"] = k
        if k < len(names) - 1:
            imgui.same_line()
    hp, dmg, cool, about = CLASSES[cls]
    imgui.text_wrapped(about)
    imgui.text(f"Health {hp}   Damage {dmg}   Swing {cool:.2f}s")
    if imgui.button("Begin", (-1, 48)):
        sound("ui_confirm", volume=0.6)
        new_game(cls)
    imgui.end()


def draw(f):
    if "loader" not in game:
        game["loader"] = procgen.Loader(build_world(), "Generating Thornbury")
    if not game["loader"].run():
        game["loader"].screen(f, ui, (0.07, 0.09, 0.06, 1), "The village, the hills and forest, the tavern, "
                                                             "the people, the sky and the weather")
        return
    dt = min(f.dt, 0.05)
    game["time"] += dt
    gpu["music"].update()
    gpu["fx"].step(dt)
    s = game
    if s["state"] == "menu":  # the chosen hero in the square, the camera drifting round them
        place_camera(np.array([-1.2, 1.1, 6.0]), 20 + math.sin(s["time"] * 0.3) * 25, 8, 4.5)
        draw_world(f, (list(CLASSES)[s["choice"]], (0.0, 0.0, 6.0), 0.0, "idle", s["time"], False))
    else:
        step(dt)
        if s["attack"] is not None:
            clip, t = "attack", s["attack"]
        else:
            clip, t = ("run" if s["moving"] > 4 else "walk" if s["moving"] else "idle"), s["t"]
        hero = (s["cls"], s["pos"], s["yaw"], clip, t, s["carrying"])
        if s["inside"]:
            place_camera(s["pos"] + (0, 1.2, 0), s["cam_yaw"], 48.0, 6.0)
            gpu["hearth_fx"].step(dt)
            draw_tavern(f, hero)
        else:
            gpu["weather"][s["weather"]].step(dt, cam.position)
            place_camera(s["pos"] + (0, 1.6, 0), s["cam_yaw"], s["cam_pitch"], 6.5)
            draw_world(f, hero)
    ui.new_frame(f)
    if game["state"] == "menu":
        menu(f)
    else:
        hud(f)
        if game["talking"]:
            dialogue(f)
        if game["bag"]:
            bag(f)
    ui.render()
    tapped.clear()  # taps are for the frame they came in


gl.run(view, draw)
