"""Thornbury: a small third-person role-playing game. A village of generated buildings, props and people sits
in a generated forest; bandits have taken the village strongbox to their camp in the woods.

Left thumb: walk (push further to run). Right thumb: turn the camera. ATTACK swings your weapon, TALK
speaks to whoever is near (or picks things up), and the bag opens your inventory. Keys: WASD to walk,
Q/E to turn the camera, space to attack, F to talk, I for the bag.

Talk to the guard by the well for the quest; the merchant sells potions, the smith sharpens your weapon,
the priest heals you.
"""
import math
import random

import numpy as np
from andopy_gui import gl, imgui, procgen, scene, touch

CLASSES = {  # archetype, hit points, damage, seconds between swings, about
    "knight": (140, 12, 0.9, "Heavy armour and a sword: hard to kill."),
    "barbarian": (110, 17, 1.0, "A great axe that hits hardest."),
    "rogue": (90, 9, 0.55, "Quick blades: the fastest swings."),
}
CAMP = np.array([62.0, 0.0, -58.0])
STRONGBOX = CAMP + (0.0, 0.0, 3.0)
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
NPCS = [  # name, archetype, where, clip
    ("Guard Hal", "guard", (4.0, 3.5), "idle"), ("Mira the merchant", "merchant", (8.5, -3.5), "wave"),
    ("Bram the smith", "blacksmith", (-14.0, 4.0), "work"), ("Father Olin", "cleric", (2.0, 16.0), "idle"),
    ("Tam", "peasant", (-6.0, -6.0), "walk"),
]
SMALL_TALK = ["Fine day for it. Mind the woods to the north-east.", "The mill's been quiet since the bandits came.",
              "Mira's potions taste of turnip, but they work.", "Bram says a sharp blade beats a strong arm."]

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
game = {"state": "menu", "choice": 0, "time": 0.0, "npcs": [], "bandits": [], "quest": 0, "carrying": False}


# --------------------------------------------------------------------------- building the world

def ground_texture():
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
    return np.clip(rgb, 0, 1)


def collider(model, x, z, yaw, inset=0.0):
    """A turned box on the ground: (x, z, angle, x0, z0, x1, z1), the model's own bounds
    (shrunk by inset) about its centre (x, z), turned yaw degrees about y."""
    lo, hi = model.world_mesh().bounds()
    return (x, z, math.radians(yaw), lo[0] + inset, lo[2] + inset, hi[0] - inset, hi[2] - inset)


def build_world():
    rng = random.Random(11)
    placed, boxes, circles = [], [], []
    for kind, x, z, yaw in BUILDINGS:
        m = procgen.build("medieval/building", kind, seed=len(placed))
        placed.append((m, procgen.yaw_matrix(x, 0, z, yaw)))
        boxes.append(collider(m, x, z, yaw, inset=0.3))
    for kind, x, z, yaw in PROPS:
        m = procgen.build("medieval/prop", kind, seed=1)
        placed.append((m, procgen.yaw_matrix(x, 0, z, yaw)))
        lo, hi = m.world_mesh().bounds()
        circles.append((x, z, max(0.4, min(hi[0] - lo[0], hi[2] - lo[2]) / 2)))
    for kind, offset, yaw in (("tent", (-5, -4), 30), ("tent", (4, -6), -20), ("campfire", (0, 0), 0),
                              ("log_seat", (2.5, 1.5), 70), ("firewood", (-4, 3), 0)):
        m = procgen.build("forest/camp", kind, seed=2)
        x, z = CAMP[0] + offset[0], CAMP[2] + offset[1]
        placed.append((m, procgen.yaw_matrix(x, 0, z, yaw)))
        if kind == "tent":
            boxes.append(collider(m, x, z, yaw))
    trees = []
    for _ in range(700):  # the forest: everywhere but the village, the trail and the camp
        x, z = rng.uniform(-115, 115), rng.uniform(-115, 115)
        t = max(0.0, min(1.0, (x * CAMP[0] + z * CAMP[2]) / (CAMP[0] ** 2 + CAMP[2] ** 2)))
        if math.hypot(x, z) < 48 + rng.uniform(0, 10) or math.hypot(x - CAMP[0] * t, z - CAMP[2] * t) < 4 \
                or math.hypot(x - CAMP[0], z - CAMP[2]) < 14:
            continue
        kind = rng.choice(["oak", "oak", "pine", "birch", "spruce", "maple"]) if rng.random() < 0.75 else \
            rng.choice(["round", "fern", "berry"])
        asset = "forest/tree" if kind in ("oak", "pine", "birch", "spruce", "maple") else "forest/bush"
        key = (asset, kind, rng.randrange(2))
        if key not in gpu:
            gpu[key] = procgen.build(asset, kind, seed=key[2])
        trees.append((gpu[key], procgen.yaw_matrix(x, 0, z, rng.uniform(0, 360), rng.uniform(0.8, 1.25))))
        if asset == "forest/tree":
            circles.append((x, z, 0.6))
    for kind in ("boulder", "mossy", "cluster"):
        for _ in range(12):
            x, z = rng.uniform(-110, 110), rng.uniform(-110, 110)
            if math.hypot(x, z) > 40 and math.hypot(x - CAMP[0], z - CAMP[2]) > 12:
                rock = procgen.build("forest/rock", kind, seed=1)
                trees.append((rock, procgen.yaw_matrix(x, 0, z, rng.uniform(0, 360))))
                circles.append((x, z, 1.4))
    gpu["village"] = procgen.Static.merge(placed)
    gpu["forest"] = procgen.Static.merge(trees)
    gpu["ground_tex"] = scene.Texture(ground_texture(), repeat=False)
    h = 120.0
    gpu["ground"] = scene.Mesh([(-h, 0, h), (h, 0, h), (h, 0, -h), (-h, 0, h), (h, 0, -h), (-h, 0, -h)],
                               [(0, 1, 0)] * 6, [(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)])
    gpu["chest"] = procgen.Rig(procgen.build("items/treasure", "chest", seed=3))
    gpu["ball"] = scene.Mesh.sphere(1.0, 10, 6)
    game["boxes"], game["circles"] = boxes, circles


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
                quest=0, carrying=False, pos=np.array([0.0, 0.0, 8.0]), yaw=180.0,
                cam_yaw=0.0, cam_pitch=20.0, attack=None, hurt=0.0, talking=None, bag=False, msg="", msg_t=0.0,
                moving=0.0, t=0.0, bandits=[], kills=0)
    rng = random.Random(5)
    for k in range(5):
        kind = "barbarian" if k % 2 else "rogue"
        a = k / 5 * math.tau
        home = CAMP + (math.cos(a) * 6, 0, math.sin(a) * 6)
        game["bandits"].append({"kind": kind, "seed": 20 + k % 2, "pos": home.copy(), "home": home,
                                "yaw": rng.uniform(0, 360), "hp": 40, "state": "idle", "t": rng.random(),
                                "struck": False, "hit": 0.0, "cool": 0.0})
        character(kind, 20 + k % 2)
    game["npcs"] = [{"name": n, "kind": k, "pos": np.array([x, 0.0, z]), "yaw": 0.0, "clip": c, "t": 0.0,
                     "home": np.array([x, 0.0, z])} for n, k, (x, z), c in NPCS]
    for npc in game["npcs"]:
        character(npc["kind"], 3, ["wave", "work"])
    say("Thornbury. The guard by the well looks worried.")


def say(text):
    game["msg"], game["msg_t"] = text, 4.0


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


def heading(v):
    return math.degrees(math.atan2(v[0], v[2]))


def turn_toward(a, b, step):
    d = (b - a + 180) % 360 - 180
    return a + max(-step, min(step, d))


def flat(v):
    return float(math.hypot(v[0], v[2]))


def nearest_npc():
    near = [(flat(n["pos"] - game["pos"]), n) for n in game["npcs"]]
    d, npc = min(near, key=lambda n: n[0])
    return npc if d < 3.2 else None


def step(dt):
    s = game
    s["t"] += dt
    s["msg_t"] -= dt
    s["hurt"] = max(0.0, s["hurt"] - dt)
    dx, dy = look.take()
    s["cam_yaw"] -= dx / pad.scale * 0.35 + (("e" in keys) - ("q" in keys)) * 100 * dt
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
        speed = 6.5 if push > 0.75 else 2.6
        s["pos"] = push_out(s["pos"] + direction * speed * push * dt, 0.45)
        s["yaw"] = turn_toward(s["yaw"], heading(direction), 600 * dt)
        s["moving"] = speed * push
    else:
        s["moving"] = 0.0
    # attacking
    rig = character(s["cls"])
    if (attack_btn.pressed or "space" in keys or "space" in tapped) and s["attack"] is None and not talking:
        s["attack"], s["struck"] = 0.0, False
    if s["attack"] is not None:
        length = rig.clip_length("attack")
        s["attack"] += dt * length / s["swing"]  # the swing plays out in the class's swing time
        if s["attack"] > length * 0.45 and not s["struck"]:
            s["struck"] = True
            for b in s["bandits"]:
                v = b["pos"] - s["pos"]
                angle = abs((heading(v) - s["yaw"] + 180) % 360 - 180)
                if b["hp"] > 0 and flat(v) < 2.6 and angle < 75:
                    b["hp"] -= s["dmg"] + 4 * (s["level"] - 1)
                    b["hit"], b["state"] = 0.25, "chase"
                    if b["hp"] <= 0:
                        b["state"], b["t"] = "dead", 0.0
                        loot = random.randint(8, 18)
                        s["gold"] += loot
                        s["kills"] += 1
                        say(f"The bandit falls. You find {loot} gold.")
        if s["attack"] >= length:
            s["attack"] = None
    # bandits
    for b in s["bandits"]:
        b["t"] += dt
        b["hit"] = max(0.0, b["hit"] - dt)
        b["cool"] -= dt
        if b["state"] == "dead":
            continue
        to = s["pos"] - b["pos"]
        d = flat(to)
        if b["state"] == "idle" and d < 15:
            b["state"] = "chase"
            say("Bandits!")
        if b["state"] == "chase" and flat(b["pos"] - b["home"]) > 32:
            b["state"] = "home"
        if b["state"] == "home":
            v = b["home"] - b["pos"]
            if flat(v) < 1.0:
                b["state"], b["hp"] = "idle", max(b["hp"], 40)
            else:
                b["pos"] = push_out(b["pos"] + scene.normalize(v) * 3.5 * dt, 0.4)
                b["yaw"] = heading(v)
        elif b["state"] == "chase":
            b["yaw"] = heading(to)
            if d > 1.7:
                b["pos"] = push_out(b["pos"] + to / max(d, 1e-6) * 4.2 * dt, 0.4)
            elif b["cool"] <= 0:
                b["state"], b["t"], b["struck"] = "attack", 0.0, False
        elif b["state"] == "attack":
            length = character(b["kind"], b["seed"]).clip_length("attack")
            if b["t"] > length * 0.5 and not b["struck"]:
                b["struck"] = True
                if d < 2.3:
                    s["hp"] -= 9
                    s["hurt"] = 0.3
            if b["t"] >= length:
                b["state"], b["cool"] = "chase", 0.8
    # villagers: the peasant strolls; everyone faces you when you're near
    for npc in s["npcs"]:
        npc["t"] += dt
        v = s["pos"] - npc["pos"]
        if npc["kind"] == "peasant" and flat(v) > 4:
            a = npc["t"] * 0.15
            goal = npc["home"] + (math.cos(a) * 7, 0, math.sin(a) * 4)
            w = goal - npc["pos"]
            if flat(w) > 0.1:
                npc["pos"] = push_out(npc["pos"] + w / flat(w) * min(flat(w), 1.4 * dt), 0.4)
                npc["yaw"], npc["clip"] = heading(w), "walk"
        elif flat(v) < 6:
            npc["yaw"] = turn_toward(npc["yaw"], heading(v), 200 * dt)
            if npc["kind"] == "peasant":
                npc["clip"] = "idle"
    # the strongbox, then talking
    s["near"] = None
    if s["quest"] == 1 and not s["carrying"] and flat(STRONGBOX - s["pos"]) < 2.2:
        s["near"] = "chest"
    elif nearest_npc() is not None:
        s["near"] = nearest_npc()["name"]
    if (talk_btn.pressed or "f" in tapped) and s["near"] and s["talking"] is None:
        if s["near"] == "chest":
            s["carrying"] = True
            say("You heave the strongbox onto your back. Back to the guard!")
        else:
            s["talking"] = s["near"]
    if "i" in tapped:
        s["bag"] = not s["bag"]
    if s["hp"] <= 0:  # wake up at the chapel, a little poorer
        lost = s["gold"] // 2
        s.update(hp=s["max_hp"] // 2, gold=s["gold"] - lost, pos=np.array([2.0, 0.0, 14.0]), attack=None)
        say(f"You wake in the chapel. Father Olin found you, but {lost} gold didn't make it.")
        for b in s["bandits"]:
            if b["state"] != "dead":
                b["state"] = "home"


# --------------------------------------------------------------------------- talking

def dialogue(f):
    s = game
    npc = next(n for n in s["npcs"] if n["name"] == s["talking"])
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
                say("Quest: recover the strongbox from the bandit camp (north-east).")
        elif s["quest"] == 1 and s["carrying"]:
            imgui.text_wrapped("The strongbox! You've done Thornbury a great service. Here, as promised.")
            if imgui.button("Take the reward", (-1, 40)):
                s.update(quest=2, carrying=False, gold=s["gold"] + 120, talking=None)
                say("Quest complete: +120 gold.")
        elif s["quest"] == 1:
            imgui.text_wrapped("The camp is north-east, along the trail. Watch yourself out there.")
        else:
            imgui.text_wrapped("Thornbury sleeps easier tonight. Thank you, friend.")
    elif kind == "merchant":
        imgui.text_wrapped(f"Potions! Good for what ails you. 15 gold each. (You have {s['gold']} gold.)")
        if imgui.button("Buy a health potion (15)", (-1, 40)):
            if s["gold"] >= 15:
                s["gold"] -= 15
                s["potions"] += 1
                say("You buy a potion.")
            else:
                say("Not enough gold.")
    elif kind == "blacksmith":
        cost = 40 * s["level"]
        imgui.text_wrapped(f"I can put a better edge on that. {cost} gold. (Sharpened {s['level'] - 1} times.)")
        if imgui.button(f"Sharpen my weapon ({cost})", (-1, 40)):
            if s["gold"] >= cost:
                s["gold"] -= cost
                s["level"] += 1
                say("Your weapon gleams: +4 damage.")
            else:
                say("Not enough gold.")
    elif kind == "cleric":
        imgui.text_wrapped("Peace be with you. A donation of 10 gold, and I'll tend your wounds.")
        if imgui.button("Heal me (10)", (-1, 40)):
            if s["gold"] >= 10:
                s["gold"] -= 10
                s["hp"] = s["max_hp"]
                say("You feel whole again.")
            else:
                say("Not enough gold.")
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
    if imgui.button("Close", (-1, 36)):
        s["bag"] = False
    imgui.end()


# --------------------------------------------------------------------------- drawing

def place_camera(target, yaw, pitch, distance):
    yc, pc = math.radians(yaw), math.radians(pitch)
    cam.target = target
    back = np.array([math.sin(yc) * math.cos(pc), math.sin(pc), math.cos(yc) * math.cos(pc)])
    cam.position = target + back * distance


def draw_world(f, hero):
    """The world from cam, with hero: (archetype, position, facing, clip, clip time, carrying the box)."""
    s = game
    r = procgen.renderer()
    L = r.lights
    L.sun_dir, L.sun, L.ambient = (-0.45, -1.0, -0.3), (1.0, 0.92, 0.8), (0.4, 0.43, 0.5)
    L.fog, L.fog_near, L.fog_far = (0.66, 0.76, 0.86), 60.0, 160.0
    L.points = []
    scene.clear((0.66, 0.76, 0.86, 1))
    r.begin(cam, f)
    r.draw(gpu["ground"], None, gpu["ground_tex"])
    gpu["village"].draw(r)
    gpu["forest"].draw(r)
    for npc in s["npcs"]:
        character(npc["kind"], 3).draw(r, procgen.yaw_matrix(*npc["pos"], npc["yaw"]), clip=npc["clip"], time=npc["t"])
    for b in s["bandits"]:
        clip = {"idle": "idle", "chase": "run", "home": "walk", "attack": "attack", "dead": "die"}[b["state"]]
        tint = (1, 0.5, 0.5, 1) if b["hit"] > 0 else (1, 1, 1, 1)
        character(b["kind"], b["seed"]).draw(r, procgen.yaw_matrix(*b["pos"], b["yaw"]), clip=clip, time=b["t"],
                                             tint=tint)
    if s["quest"] < 2 and not s["carrying"]:
        gpu["chest"].draw(r, procgen.yaw_matrix(*STRONGBOX, 200, 2.2))
    cls, pos, yaw, clip, t, carrying = hero
    m = procgen.yaw_matrix(*pos, yaw)
    character(cls).draw(r, m, clip=clip, time=t)
    if carrying:
        gpu["chest"].draw(r, m @ scene.translate(0, 1.05, -0.35) @ scene.scale(1.6))
    r.end()


def hud(f):
    s = game
    dl = imgui.get_foreground_draw_list()
    if s["hurt"] > 0:
        dl.add_rect_filled((0, 0), (f.width, f.height), imgui.color_u32(0.8, 0, 0, s["hurt"]))
    for btn, label, show in ((attack_btn, "ATTACK", True), (talk_btn, "TALK" if s["near"] != "chest" else "TAKE",
                                                             s["near"] is not None)):
        if show:
            x0, y0, x1, y1 = btn.rect()
            dl.add_circle_filled(((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.36,
                                 imgui.color_u32(1, 1, 1, 0.3 if btn.held else 0.15))
            dl.add_text(((x0 + x1) / 2 - 24, (y0 + y1) / 2 - 7), imgui.color_u32(1, 1, 1, 0.9), label)
    # map: the village, the camp once you know of it, and you
    k = min(f.width, f.height) * 0.0011
    cx, cy = f.width - 120 * k - 12, 12 + 120 * k
    dl.add_circle_filled((cx, cy), 115 * k, imgui.color_u32(0.15, 0.25, 0.12, 0.8))
    dl.add_circle_filled((cx, cy), 34 * k, imgui.color_u32(0.6, 0.55, 0.45, 0.9))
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
        new_game(cls)
    imgui.end()


def draw(f):
    if not gpu:
        build_world()
        gpu["icons"] = icons()
    dt = min(f.dt, 0.05)
    game["time"] += dt
    s = game
    if s["state"] == "menu":  # the chosen hero in the square, the camera drifting round them
        place_camera(np.array([-1.2, 1.1, 6.0]), 20 + math.sin(s["time"] * 0.3) * 25, 8, 4.5)
        draw_world(f, (list(CLASSES)[s["choice"]], (0.0, 0.0, 6.0), 0.0, "idle", s["time"], False))
    else:
        step(dt)
        place_camera(s["pos"] + (0, 1.6, 0), s["cam_yaw"], s["cam_pitch"], 6.5)
        if s["attack"] is not None:
            clip, t = "attack", s["attack"]
        else:
            clip, t = ("run" if s["moving"] > 4 else "walk" if s["moving"] else "idle"), s["t"]
        draw_world(f, (s["cls"], s["pos"], s["yaw"], clip, t, s["carrying"]))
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
