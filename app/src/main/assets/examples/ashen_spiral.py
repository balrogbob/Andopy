"""Ashen Spiral: a first-person roguelike. Each run goes down a spiral of generated dungeon floors, deeper
and harder, with a boss every third floor. Weapons are loot (procibattle.gear): crossbows, bows, staves and
blades of every rarity, with elements and, for legendaries, effects of their own. Kills give experience;
each level lets you pick one of three perks for the rest of the run.

Death ends the run, but not for nothing: kills, floors, bosses and ember shards earn embers, and you keep
them all. In the Sanctum, between runs, embers buy permanent upgrades: more health, harder hits, faster
shots, a better weapon to start with, flasks, fortune, a second wind... They are saved to ashen_spiral/ in
your workspace, so every run starts a little stronger.

Left thumb: move. Right thumb: look. FIRE attacks, USE picks up a weapon or opens a chest, FLASK drinks a
healing flask, WARD casts a shield spell: a bubble of blue force that takes the blows (they burst on it in
blue flame) until it breaks or fades, then needs a while to come back (the Sanctum's Warding makes it
stronger and quicker). Keys: WASD or arrows, Q/E to turn, space to fire, F to use, C to jump, R to reload, H
for a flask, G for the ward. With keyboard and mouse (the Sanctum's choice, for Chromebooks and PCs) the mouse
looks, the left button fires, the right button uses, space jumps, the middle one casts the ward; Esc frees the
mouse. In a headset, squeeze a grip on anything that juts out to hold on to it, and climb.
Between floors the stairs' shrine sells flasks and healing for gold. The II button (P or Esc; Start on a gamepad)
pauses. A run is kept at the top of each floor: leave it, or close the game, and the Sanctum lets you go on with it
or give it up for the embers it has earned.

Voices (procibattle.voices barks through andopy_gui.talk.Radio, with subtitles), in the spiral's own made-up
tongue: you call out when you level up, drink, find a fine weapon, run low or rise again; each boss taunts
you, rages when hurt and curses you as it falls; the shrine keeper and the Sanctum's keeper talk you through
the stairs and the upgrades. The Sanctum turns them to voices, subtitles only or off.
"""
import json
import math
import os
import random

import numpy as np
from andopy_gui import afoot, awards, belt, blows, carried, controls, gl, handling, imgui, pausing, prizes, procgen
from andopy_gui import handson, rumble, saves, scene
from andopy_gui import ears, posture, talk, touch, wayback
import andopy_texel as tx
from procibattle import dungeon as layouts
from procibattle import gear, shields, voices
from procibattle.kits import dungeon as kit
from procibattle.mesh import Mesh as PMesh
from procibattle.views import without_parts

C = layouts.CELL
EYE, RADIUS = 1.6, 0.3
ERA = "fantasy"
FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "ashen_spiral")
SAVE = os.path.join(FOLDER, "sanctum.json")
FOES = [  # asset, variant, health, speed, damage, what it bleeds, experience: tougher ones come deeper down
    ("creatures/slime", "slime", 20, 2.0, 6, "slime", 4),
    ("creatures/undead", "skeleton", 28, 3.0, 7, "crack", 6),
    ("creatures/humanoid", "goblin", 26, 3.4, 7, "blood_splat", 6),
    ("creatures/bug", "giant_spider", 34, 3.6, 9, "slime", 8),
    ("creatures/undead", "skeleton_warrior", 48, 2.6, 11, "crack", 10),
    ("creatures/humanoid", "orc", 60, 2.6, 13, "blood_splat", 12),
    ("creatures/beast", "dire_wolf", 46, 4.2, 12, "blood_splat", 12),
]
BOSSES = [  # asset, variant, title: one every third floor, in turn
    ("creatures/humanoid", "troll", "the Ashen Troll"), ("creatures/golem", "stone", "the Cinder Colossus"),
    ("creatures/humanoid", "ogre", "the Pit Ogre"), ("creatures/beast", "drake", "the Spiral Drake"),
]
FLOOR_MARKS = ["crack", "moss", "puddle", "dirt", "blood_pool", "claw_marks", "rune_circle"]
LIGHTS = {"candles": ((1.0, 0.75, 0.4), 5.0), "brazier": ((1.4, 0.8, 0.35), 10.0), "sconce": ((1.2, 0.7, 0.35), 8.0),
          "crystals": ((0.4, 0.6, 1.3), 6.0), "glowshrooms": ((0.3, 1.0, 1.0), 5.0), "rune": ((0.7, 0.4, 1.4), 6.0),
          "altar": ((1.0, 0.8, 0.5), 6.0), "lantern": ((1.1, 0.9, 0.5), 7.0)}
DYNAMIC = {"chest", "gold", "spikes"}
ROLES = ["pistol", "rifle", "shotgun", "smg", "sniper", "launcher", "melee"]
RARITIES = gear.RARITIES

CUPS = awards.Awards("ashen_spiral", [
    awards.Award("ember", "First Ember", "Come back to the Sanctum with embers", icon="torch"),
    awards.Award("boss", "Guardian Down", "Fell a floor's guardian", icon="boss"),
    awards.Award("bosses", "All Four", "Fell each of the spiral's four guardians", icon="trophy", goal=4),
    awards.Award("ten", "Ten Turns Down", "Reach floor 10", icon="down"),
    awards.Award("legend", "The Good Stuff", "Take up a legendary weapon", icon="treasure"),
    awards.Award("whole", "Smoke and Air", "Clear a floor without a scratch", icon="health"),
    awards.Award("dry", "Not Thirsty", "Reach floor 5 and never drink a flask", icon="potion"),
    awards.Award("level", "Eight Perks", "Reach level 9 in one run", icon="xp", goal=9),
    awards.Award("ranks", "Well Prepared", "Buy 20 ranks in the Sanctum", icon="level_up", goal=20),
    awards.Award("kills", "Ash to Ash", "Fell 1,000 foes", icon="attack", goal=1000)])
BOSS_VOICES = {"troll": "giant", "stone": "robot", "ogre": "giant", "drake": "beast"}
HERO = {  # what you say ({name} filled in)
    "level": ["I feel stronger.", "Power rises in me.", "Yes! I can do this."],
    "low": ["I need to heal!", "I can't take much more.", "Not good... not good."],
    "flask": ["Ahh. Better.", "That's the stuff.", "Back on my feet."],
    "loot": ["Now that's a weapon!", "This will do nicely.", "The {name}... beautiful."],
    "floor": ["Deeper we go.", "Another floor down.", "Quiet. Too quiet."],
    "revive": ["Not yet!", "I'm not done!"],
    "death": ["No... not like this...", "The spiral... wins..."],
}
BOSS = {  # what a boss says
    "taunt": ["You'll go no deeper!", "Another one for the spiral.", "Come closer, little ember."],
    "rage": ["You'll pay for that!", "Enough! Now you burn!", "You dare wound me?"],
    "dying": ["No... the spiral... endures...", "This isn't... the end...", "Others will come for you..."],
}
KEEPER = {  # the shrine keeper on the stairs, and the Sanctum's keeper
    "welcome": ["Rest a moment, traveller.", "The shrine keeps you. A flask, or rest?"],
    "buy": ["May it serve you.", "Go carefully."],
    "deeper": ["The spiral waits below.", "Mind the dark down there."],
    "home": ["Welcome back, ember-bearer.", "The spiral took you, but your embers came home."],
    "upgrade": ["Your strength grows.", "It is done. You will be stronger.", "The embers remember."],
}
TALK_MOODS = {"level": "happy", "low": "scared", "loot": "happy", "revive": "angry", "death": "sad",
              "taunt": "sly", "rage": "angry", "dying": "sad", "upgrade": "happy"}
TALK_PRIORITY = {"death": 5, "revive": 4, "dying": 4, "taunt": 3, "rage": 3, "low": 3, "level": 2, "loot": 2,
                 "flask": 1, "floor": 1, "welcome": 2, "buy": 2, "deeper": 2, "home": 2, "upgrade": 2}
TALK_MODES = {"voices": "speak", "subtitles": "text", "off": "off"}

# The Sanctum's upgrades: id: (name, what a rank does, ranks, cost of the first rank, more for each next)
UPGRADES = {
    "vitality": ("Vitality", "+15 health", 5, 8, 6),
    "might": ("Might", "+10% damage", 5, 10, 8),
    "focus": ("Focus", "+8% attack speed", 4, 10, 8),
    "haste": ("Haste", "+6% move speed", 3, 8, 6),
    "armoury": ("Armoury", "start with a rarer weapon", 4, 15, 15),
    "flasks": ("Flasks", "+1 healing flask to start", 3, 8, 8),
    "fortune": ("Fortune", "+20% gold and better loot", 3, 10, 10),
    "greed": ("Greed", "+15% embers", 3, 12, 12),
    "second_wind": ("Second Wind", "rise once a run at half health", 1, 60, 0),
    "warding": ("Warding", "+25% ward strength, ward back 1.5 s sooner", 4, 10, 8),
}
# Run perks, one of three offered at each level up: id: (name, text)
PERKS = {
    "tough": ("Tough", "+20 max health"), "brutal": ("Brutal", "+15% damage"), "quick": ("Quick Hands",
                                                                                       "+12% attack speed"),
    "fleet": ("Fleet", "+8% move speed"), "keen": ("Keen Eye", "+6% critical chance"),
    "leech": ("Leech", "heal 4% of the damage you do"), "ember": ("Ember Heart", "+25% embers this run"),
    "mend": ("Second Breath", "heal fully now, +10 max health"), "deep": ("Deep Pockets", "+50% magazine"),
}

view = gl.window("Ashen Spiral")
ui = imgui.Renderer(view)
pad = touch.layer(view)
fire_btn = pad.button((0.8, 0.6, 1, 1), name="fire")      # buttons first: they win over the look area
use_btn = pad.button((0.8, 0.35, 1, 0.58), name="use")
flask_btn = pad.button((0.62, 0.78, 0.8, 1), name="flask")
ward_btn = pad.button((0.62, 0.55, 0.8, 0.76), name="ward")
jump_btn = pad.button((0.62, 0.33, 0.8, 0.53), name="jump")
low_btn = pad.button((0.47, 0.8, 0.61, 1), name="crouch")
move = pad.stick((0, 0.3, 0.45, 1), radius=70)
look = pad.drag((0.45, 0.12, 1, 1))
cam = scene.Camera(fov=72, near=0.03, far=40)
steps = ears.Steps(cam)                          # the footsteps of what comes for you, behind you too
ctl = controls.Controls(view)  # touch, or keyboard and mouse (the mouse looks, locked to the view in play)
ctl.pads.bind({"rt": ("@fire", "Fire"), "a": ("c", "Jump"), "x": ("@use", "Use"), "rs": ("r", "Reload"),
               "y": ("@flask", "Flask"), "b": ("@ward", "Ward"), "ls": ("z", "Crouch"),
               "start": ("@pause", "Pause")})            # a gamepad
feet = afoot.Feet(view, lambda: gpu["solid"])  # jumping; and climbing by hand in a headset
folk = handson.Folk(view, feet)                # and hands on the foes, if the player likes
keys, tapped = ctl.held, ctl.tapped
slot = saves.Slot("ashen_spiral_run")
pause = pausing.Pause(
    ctl, area=(0.91, 0.235, 1.0, 0.335), leave="Leave for the Sanctum", awards=CUPS,
    lost="The run is kept: this floor will start again from its stairs when you go on with it.",
    how=lambda: ("WASD moves, the mouse looks. Left button fires, right button (or F) uses, Space (or C) jumps, Ctrl "
                 "(or Z) crouches, R reloads, H drinks a flask, middle button (or G) raises a ward. "
                 "P or Esc pauses." if ctl.mouse else
                 "Left thumb moves, right thumb looks. FIRE, USE, JUMP, CROUCH, FLASK and "
                     "WARD are on the right, II pauses."))

gpu = {}
bubbles = procgen.Shields()  # draws the ward (its GL parts are made the first time it's drawn)
music = {}
game = {"state": "sanctum"}
run = {}
speech = talk.Radio(gap=5.0, priority=TALK_PRIORITY)
talk_mode = ["voices"]
looks = {"pick": 0, "blocky": False}     # the Sanctum's look: smooth, or texel splats (andopy_texel)
LOOKS = ["Smooth", "Texel splats (96)", "Texel splats (128)", "Texel splats (192)", "Texel splats (256, PC)"]
LOOK_SIZES = [0, 96, 128, 192, 256]
TONGUE = voices.Language(13, style="harsh")
SPEAKERS = {"You": voices.Barks(voices.voice("woman", 5), TONGUE, HERO, moods=TALK_MOODS, seed=5),
            "Shrine keeper": voices.Barks(voices.voice("elder", 8), TONGUE, KEEPER, moods=TALK_MOODS, seed=8),
            "The Keeper": voices.Barks(voices.voice("ghost", 3), TONGUE, KEEPER, moods=TALK_MOODS, seed=3)}


def speak(who, event, answer=False, rest=None, **words):
    """Someone says one of their lines: You, Shrine keeper, The Keeper, or a boss (by its title)."""
    b = SPEAKERS.get(who)
    if b is None:                                   # a boss: a voice to suit it, first time it speaks
        variant = next((v for _, v, t in BOSSES if t == who), "troll")
        b = SPEAKERS[who] = voices.Barks(voices.voice(BOSS_VOICES.get(variant, "giant"), len(who)), TONGUE, BOSS,
                                         moods=TALK_MOODS, seed=len(who))
    return speech.say(b, event, upper(who), answer, rest=rest, **words)


# --------------------------------------------------------------------------- the Sanctum (kept between runs)

def load_sanctum():
    data = {"embers": 0, "ranks": {}, "runs": 0, "best": 0, "earned": 0}
    try:
        with open(SAVE, encoding="utf-8") as f:
            data.update(json.load(f))
    except (OSError, ValueError):
        pass
    return data


def save_sanctum():
    os.makedirs(FOLDER, exist_ok=True)
    with open(SAVE, "w", encoding="utf-8") as f:
        json.dump(sanctum, f, indent=1)


sanctum = load_sanctum()


def rank(u):
    return int(sanctum["ranks"].get(u, 0))


def cost(u):
    _, _, top, base, more = UPGRADES[u]
    return None if rank(u) >= top else base + more * rank(u)


def buy(u):
    """Buys the next rank of an upgrade with banked embers; True if bought."""
    c = cost(u)
    if c is None or sanctum["embers"] < c:
        return False
    sanctum["embers"] -= c
    sanctum["ranks"][u] = rank(u) + 1
    save_sanctum()
    procgen.play("skill_up", 0.7)
    CUPS.best("ranks", sum(sanctum["ranks"].values()))
    speak("The Keeper", "upgrade", True)
    return True


# --------------------------------------------------------------------------- a run

def perk(p):
    return run["perks"].get(p, 0)


def max_hp():
    return 100 + 15 * rank("vitality") + 20 * perk("tough") + 10 * perk("mend")


def mult(what):
    """The run's multiplier for damage, rate, speed, embers, gold."""
    return {"damage": 1 + 0.10 * rank("might") + 0.15 * perk("brutal"),
            "rate": 1 + 0.08 * rank("focus") + 0.12 * perk("quick"),
            "speed": 1 + 0.06 * rank("haste") + 0.08 * perk("fleet"),
            "embers": 1 + 0.15 * rank("greed") + 0.25 * perk("ember"),
            "gold": 1 + 0.20 * rank("fortune")}[what]


def luck():
    return 0.15 * rank("fortune")


def new_ward():
    return shields.Shield.spell(40 * (1 + 0.25 * rank("warding")), duration=8.0, cooldown=14.0 - 1.5 * rank("warding"),
                                radii=(0.8, 1.1, 0.8), centre=(0.0, 1.0, 0.0))


def keep_run():
    """Saves the run as it is at the top of a floor."""
    slot.write({"run": saves.plain(run, skip=("ward",)), "floor": game["variant"], "seed": game["seed"]},
               f"Floor {run['depth']}, level {run['level']}, {int(run['embers'])} embers")


def take_up_run():
    """The saved run in run again; what new_floor() needs for its floor, or None if there's none to be had."""
    old = slot.read()
    if not old:
        slot.clear()
        return None
    run.clear()
    run.update(old["run"], ward=new_ward())
    gpu.pop("hands", None)
    return old["floor"], old["seed"], run["depth"]


def start_run():
    """A new run, with the Sanctum's upgrades: its weapon, flasks and health."""
    seed = random.randrange(1 << 20)
    rarity = RARITIES[min(rank("armoury"), len(RARITIES) - 1)]
    run.clear()
    run.update(seed=seed, depth=1, level=1, xp=0, perks={}, gold=0, embers=0.0, kills=0, bosses=0,
               flasks=1 + rank("flasks"), revived=False, offer=None)
    run["hp"] = max_hp()
    run["ward"] = new_ward()
    equip(gear.roll("pistol", ERA, level=1, rarity=rarity, seed=seed))
    sanctum["runs"] += 1
    save_sanctum()
    game.clear()
    game.update(state="loading", loading=(random.choice(layouts.VARIANTS), seed, 1))


def end_run():
    """Death (or giving up): the run's embers go to the Sanctum."""
    slot.clear()
    got = int(run["embers"])
    if got:
        CUPS.unlock("ember")
    sanctum["embers"] += got
    sanctum["earned"] += got
    sanctum["best"] = max(sanctum["best"], run["depth"])
    save_sanctum()
    run["banked"] = got


def xp_needed():
    return 20 + 15 * (run["level"] - 1)


def gain_xp(n):
    run["xp"] += n
    if run["xp"] >= xp_needed() and run["offer"] is None:
        run["xp"] -= xp_needed()
        run["level"] += 1
        rng = random.Random(run["seed"] * 7 + run["level"])
        run["offer"] = rng.sample(sorted(PERKS), 3)
        procgen.play("level_up", 0.8)
        speak("You", "level", True)
        CUPS.best("level", run["level"])


def take_perk(p):
    run["perks"][p] = perk(p) + 1
    run["offer"] = None
    if p == "mend":
        run["hp"] = max_hp()
    elif p == "tough":
        run["hp"] += 20
    gain_xp(0)          # a second level waiting
    say(f"{PERKS[p][0]}: {PERKS[p][1]}")


def earn(embers, why=""):
    got = embers * mult("embers")
    run["embers"] += got
    if why:
        say(f"{why}: +{got:.0f} embers")


def magazine(w):
    return max(1, int(w["stats"]["magazine"] * (1 + 0.5 * perk("deep")))) if w["stats"]["magazine"] else 0


def equip(w):
    run["weapon"], run["ammo"], run["reload"] = w, magazine(w), 0.0
    arms.away()
    gpu.pop("hands", None)


def hands():
    w = run["weapon"]
    if "hands" not in gpu:
        gpu["hands"] = procgen.Viewmodel("fps/gear", w["role"], seed=w["seed"], **w["params"])
        gpu["hands"].play("draw")
    return gpu["hands"]


def weapon_model(w):
    key = ("gun", w["role"], w["seed"], w["rarity"])
    if key not in gpu:
        gpu[key] = procgen.Static(procgen.build("gear/weapon", w["role"], w["seed"], **w["params"]))
    return gpu[key]


def roll_weapon(rng, boss=False):
    rarity = None
    if boss:
        rarity = "legendary" if rng.random() < 0.35 + 0.1 * rank("fortune") else "epic"
    return gear.roll(rng.choice(ROLES), ERA, level=run["depth"] + 1, rarity=rarity,
                     seed=rng.randrange(1 << 20), luck=luck() + 0.1 * run["depth"])


# --------------------------------------------------------------------------- building a floor

def ceiling(d, height, material):
    m = kit.model("ceiling", "ceiling")
    mesh = PMesh()
    for x, y in d.open_cells():
        x0, z0 = x * C, y * C
        mesh.poly([(x0, height, z0), (x0 + C, height, z0), (x0 + C, height, z0 + C), (x0, height, z0 + C)],
                  material, outward=(x0 + 1, height + 1, z0 + 1), uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
    m.add("body", mesh)
    return m


def placed(inst):
    return scene.translate(*inst["pos"]) @ scene.rotate_y(math.degrees(inst["rot"][1]))


def rig_for(asset, variant):
    key = ("rig", asset, variant)
    if key not in gpu:
        gpu[key] = procgen.Rig(procgen.build(asset, variant, seed=7))
    return gpu[key]


def voice(foe, what):
    try:
        name, pitch = foe["rig"].model.meta["voice"][what]
    except (KeyError, TypeError):
        return
    procgen.play(name, 0.9, pitch * random.uniform(0.95, 1.05) * (0.7 if foe["boss"] else 1.0), at=foe["pos"],
                 camera=cam, reach=22)


def new_foe(kind, pos, depth, rng, boss=None):
    if boss is not None:
        asset, variant, title = boss
        hp = 260 * (1 + 0.45 * (depth - 1))
        return {"kind": -1, "name": title, "rig": rig_for(asset, variant), "hp": hp, "max": hp, "speed": 2.4,
                "dmg": 18 + 3 * depth, "bleed": "blood_pool", "xp": 60 + 10 * depth, "boss": True, "scale": 1.6,
                "pos": pos, "yaw": rng.uniform(0, 360), "state": "idle", "t": 0.0, "cool": 0.0, "hit": 0.0,
                "burn": 0.0, "burn_dps": 0.0, "slow": 0.0}
    asset, variant, hp, speed, dmg, bleed, xp = FOES[kind]
    hp = hp * (1 + 0.35 * (depth - 1))
    return {"kind": kind, "name": variant.replace("_", " "), "rig": rig_for(asset, variant), "hp": hp, "max": hp,
            "speed": speed, "dmg": dmg + depth, "bleed": bleed, "xp": xp + depth, "boss": False, "scale": 1.0,
            "pos": pos, "yaw": rng.uniform(0, 360), "state": "idle", "t": rng.random(), "cool": 0.0, "hit": 0.0,
            "burn": 0.0, "burn_dps": 0.0, "slow": 0.0}


def new_floor(variant, seed, depth):
    """Makes a floor a step at a time: a generator for procgen.Loader, yielding (progress, what's next)."""
    yield 0.0, "Painting the dungeon's textures"
    procgen.texture("dungeon")
    yield 0.15, "Painting the creatures' textures"
    procgen.texture("folk")
    yield 0.3, "Laying out the floor"
    d = layouts.generate(variant, seed, size=22 + 3 * min(depth, 5), traps=0.03 + 0.01 * depth)
    st = kit.STYLES[variant]
    yield 0.35, "Building walls, doors and props"
    full = kit.build(d, "level", cutaway="none", caps=False)
    yield 0.6, "Baking the floor"
    kinds = {f"{f['kind']}_{f['cell'][0]}_{f['cell'][1]}" + (f"_{f['wall']}" if f["wall"] else ""): f["kind"]
             for f in d.features}
    kinds.update({f"door_{dr['cell'][0]}_{dr['cell'][1]}": "door" for dr in d.doors if dr["kind"] != "arch"})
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
            color, rng_ = LIGHTS.get(kinds.get(name.split("/")[0]), ((1.0, 0.8, 0.5), 6.0))
            lights.append((pos, color, rng_))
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
    blockers = []
    for inst in full.meta["instances"]:
        if kinds.get(inst["name"]) in layouts.BLOCKING:
            blockers.append((inst["pos"][0], inst["pos"][2], 0.5))
        elif kinds.get(inst["name"]) == "stairs_up":
            blockers.append((inst["pos"][0], inst["pos"][2], 0.9))
    yield 0.75, "Waking the creatures"
    rng = random.Random(seed * 31 + depth)
    start_room = d.region[d.start[1]][d.start[0]]
    rooms = [r for r in d.rooms if r.id != start_room]
    blocked = d.blocked()
    foes = []

    def spot(room):
        cells = [c for c in room.cells if d.walkable(*c) and c not in blocked and c != d.exit]
        if not cells:
            return None
        cx, cy = rng.choice(cells)
        return np.array([(cx + 0.5) * C, 0.0, (cy + 0.5) * C])

    for k in range(min(3 + 2 * depth, 3 * len(rooms))):
        at = spot(rooms[k % len(rooms)])
        if at is not None:
            foes.append(new_foe(min(rng.randrange(2 + depth), len(FOES) - 1), at, depth, rng))
    boss = depth % 3 == 0
    if boss and rooms:                          # in the room by the stairs down
        exit_room = d.region[d.exit[1]][d.exit[0]]
        room = next((r for r in rooms if r.id == exit_room), rooms[-1])
        at = spot(room)
        if at is not None:
            foes.append(new_foe(0, at, depth, rng, BOSSES[(depth // 3 - 1) % len(BOSSES)]))
    yield 0.9, "Scattering shards, flasks and marks"
    open_floor = [c for c in d.open_cells() if d.at(*c) == layouts.FLOOR and c not in blocked
                  and c not in (d.start, d.exit) and d.region[c[1]][c[0]] >= 0]
    shards = [{"pos": np.array([(c[0] + 0.5) * C, 0.0, (c[1] + 0.5) * C])}
              for c in rng.sample(open_floor, min(len(open_floor), 2 + depth // 2))]
    gpu.setdefault("flask", procgen.Static(procgen.build("items/consumable", "health_potion", 0)))
    flasks = [{"pos": np.array([(c[0] + 0.5) * C, 0.0, (c[1] + 0.5) * C])}
              for c in rng.sample(open_floor, min(len(open_floor), 1))]
    gpu.setdefault("marks", procgen.Decals(FLOOR_MARKS + ["scorch", "blood_splat", "slime", "blood_pool"], seed=1))
    gpu["marks"].clear()
    for c in rng.sample(open_floor, min(len(open_floor), len(open_floor) // 6)):
        mark = rng.choice(FLOOR_MARKS)
        if mark != "rune_circle" or rng.random() < 0.2:
            gpu["marks"].add(mark, (c[0] + rng.uniform(0.3, 0.7)) * C, (c[1] + rng.uniform(0.3, 0.7)) * C)
    hands()
    yield 0.97, "Tuning the music"
    if not music:
        music["tune"] = procgen.Music("dungeon", seed)
        music["air"] = procgen.play("amb_dungeon", 0.35, loop=True)
    sx, sy = d.start
    ax, ay = next(((dx, dy) for dx, dy in layouts.DIRS.values()
                   if d.walkable(sx + dx, sy + dy) and (sx + dx, sy + dy) not in blocked), (0, 0))
    game.update(state="play", d=d, variant=variant, seed=seed, height=st["height"], lights=lights, doors=doors,
                chests=chests, gold_piles=gold, spikes=spikes, blockers=blockers, foes=foes, shards=shards,
                flasks=flasks, loot=[], bolts=[], flashes=[], boss_floor=boss,
                pos=np.array([(sx + ax + 0.5) * C, 0.0, (sy + ay + 0.5) * C]),
                yaw=math.degrees(math.atan2(-ax, -ay)), pitch=0.0, bob=0.0, seen=set(), flow={}, flow_from=None,
                hurt=0.0, cool=0.0, msg="", msg_t=0.0, time=0.0, fx=procgen.Effects(), step_t=0.0, near=None,
                scratched=False)
    feet.way.at(game["pos"], (ax, 0.0, ay), wayback.clear(push_out))      # (back to the hub, if opened from there)
    run["depth"] = depth
    say(f"Floor {depth}: {variant}." + (" Something huge waits by the stairs." if boss else " Find the stairs down."))
    speak("You", "floor")
    keep_run()


def drop(items, item):
    """Takes item out of a list by identity (== on dicts with numpy arrays would raise)."""
    items[:] = [x for x in items if x is not item]


def say(text):
    game["msg"], game["msg_t"] = text, 3.5


def upper(text):
    """The first letter in capitals, the rest as it is ("the Ashen Troll" -> "The Ashen Troll")."""
    return text[:1].upper() + text[1:]


# --------------------------------------------------------------------------- the grid

def cell_of(p):
    return int(p[0] // C), int(p[2] // C)


def solid(cx, cy):
    return not game["d"].walkable(cx, cy)


def push_out(p, radius):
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
                if dist < 1e-6:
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


# --------------------------------------------------------------------------- fighting

def aim_vectors():
    yaw, pitch = math.radians(game["yaw"]), math.radians(game["pitch"])
    aim = np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)])
    right = np.array([math.cos(yaw), 0, -math.sin(yaw)])
    return aim, right


def roll_damage(w):
    s = w["stats"]
    dmg = random.uniform(*s["damage"]) * mult("damage") * carried.strength()
    if random.random() < s["crit"] + 0.06 * perk("keen"):
        return dmg * s["crit_mult"], True
    return dmg, False


def attack():
    """Attacks with the weapon in hand (when it's ready): a swing, or bolts by its numbers."""
    s, w = game, run["weapon"]
    st = w["stats"]
    if run["reload"] > 0 or s["cool"] > 0:
        return
    by_hand = handling.of(view)
    if by_hand is not None and by_hand.on and w["role"] != "melee" and not (by_hand.loosed if by_hand.bow else
                                                                           by_hand.ready()):
        return
    rate = st["rate"] * mult("rate") * (1.3 if w["effect"] == "frenzy" else 1.0)
    s["cool"] = 1.0 / max(0.2, rate)
    aim, right = aim_vectors()
    hands().play("cast" if "cast" in hands().rig.clips else "attack" if "attack" in hands().rig.clips else "fire")
    if w["role"] == "melee":
        procgen.play("sword_swing", 0.7, random.uniform(0.9, 1.1))
        for foe in s["foes"]:
            v = foe["pos"] - s["pos"]
            d = float(math.hypot(v[0], v[2]))
            if foe["state"] != "dead" and d < st.get("reach", 2.0) + 0.5 * foe["scale"] and \
                    (d < 0.6 or float(v[0] * aim[0] + v[2] * aim[2]) / d > 0.35):
                dmg, crit = roll_damage(w)
                strike(foe, dmg, w, crit)
                procgen.play("sword_hit", 0.7, random.uniform(0.9, 1.1), at=foe["pos"], camera=cam)
                rumble.play("strike")
        return
    pulls = by_hand is not None and by_hand.manual
    if st["magazine"] and run["ammo"] <= 0:
        if not pulls:
            reload()
        return
    if not (w["effect"] == "endless" and random.random() < 1 / 3):
        run["ammo"] -= 1
    up = np.cross(right, aim)
    start = s["pos"] + (0, EYE + feet.lift - 0.15, 0) + posture.head(view) + right * 0.15 + aim * 0.9
    speed, drawn = max(8.0, st["speed"]), 1.0
    if by_hand is not None:
        by_hand.fired(run["ammo"])
        if by_hand.sighted is not None:                  # (through its scope: where the cross is)
            start = by_hand.sighted + aim * 0.4
        if by_hand.bow:
            drawn = by_hand.loosed
            speed *= 0.35 + 0.65 * drawn
    colour = tuple(c / 255 for c in (w["element_colour"] or (255, 225, 150)))
    for k in range(st["pellets"] * (3 if w["effect"] == "split" else 1)):
        cone = math.radians(st["spread"])
        a, rr = random.uniform(0, 2 * math.pi), cone * math.sqrt(random.random())
        d = aim + right * math.cos(a) * math.tan(rr) + up * math.sin(a) * math.tan(rr)
        d = d / float(np.linalg.norm(d))
        dmg, crit = roll_damage(w)
        s["bolts"].append({"pos": start.copy(), "vel": d * speed, "life": st["range"] / speed + 0.15,
                           "damage": dmg * (0.3 + 0.7 * drawn),
                           "crit": crit, "colour": colour, "splash": st["splash"],
                           "size": 0.12 if w["role"] == "launcher" else 0.06})
    shot = st["projectile"]
    procgen.play({"arrow": "bow_shot", "bolt": "bow_shot", "plasma": "magic_bolt"}.get(shot, "gunshot")
                 if w["role"] != "launcher" else "fireball", 0.65, random.uniform(0.92, 1.08))
    rumble.play("shot", {"launcher": 1.0, "shotgun": 1.0, "sniper": 1.0}.get(w["role"], 0.6))
    if st["magazine"] and run["ammo"] <= 0 and not pulls:
        reload()


def reload():
    w, by_hand = run["weapon"], handling.of(view)
    if by_hand is not None and by_hand.open and run["ammo"] > 0:         # (a button does what a pull would)
        by_hand.load(True)
        procgen.play("lever", 0.5, 1.7)
        return
    if w["stats"]["magazine"] and run["reload"] <= 0 and run["ammo"] < magazine(w):
        run["reload"] = w["stats"]["reload"]
        hands().play("reload")
        procgen.play("lever", 0.5, 1.3)


def strike(foe, dmg, w, crit=False, chain=True):
    """A hit on a foe: damage, its element, leech, and maybe its death."""
    if foe["state"] == "dead":
        return
    el = w["stats"]["element"]
    foe["hp"] -= dmg
    foe["hit"] = 0.2
    if crit:
        game["fx"].spawn("sparks", foe["pos"] + (0, 1.0 * foe["scale"], 0), 1.2, color=(1.0, 0.9, 0.3, 1.0))
    if el in ("fire", "acid"):
        foe["burn"], foe["burn_dps"] = 3.0, max(foe["burn_dps"], dmg * 0.25)
    elif el == "cryo":
        foe["slow"] = 2.0
    elif el == "shock" and chain:
        other = min((f for f in game["foes"] if f is not foe and f["state"] != "dead"),
                    key=lambda f: float(np.linalg.norm(f["pos"] - foe["pos"])), default=None)
        if other is not None and np.linalg.norm(other["pos"] - foe["pos"]) < 5:
            strike(other, dmg * 0.5, w, chain=False)
    elif el == "void":
        foe["hp"] -= dmg * 0.5
    heal = dmg * (0.04 * perk("leech") + (0.1 if w["effect"] == "vampire" else 0.0))
    run["hp"] = min(max_hp(), run["hp"] + heal)
    if foe["state"] == "idle":
        voice(foe, "alert")
    foe["state"] = "chase" if foe["state"] != "attack" else "attack"
    gpu["marks"].add(foe["bleed"], foe["pos"][0], foe["pos"][2], size=0.9 * foe["scale"])
    if foe["hp"] <= 0:
        killed(foe)
    else:
        voice(foe, "hurt")


def swung():
    """In a headset a blade hits what it's swung through (andopy_gui.blows)."""
    b, w = blows.of(view), run["weapon"]
    if b is None or w["role"] != "melee" or arms.out is not None:
        return
    b.hold(hands(), rate=w["stats"]["rate"] * mult("rate") * (1.3 if w["effect"] == "frenzy" else 1.0))
    for foe, place, power in b.hits([(f, f["pos"], 0.35 * f["scale"], 1.8 * f["scale"]) for f in game["foes"]
                                     if f["state"] != "dead"]):
        dmg, crit = roll_damage(w)
        game["fx"].spawn("sparks", place, 0.4)
        strike(foe, dmg * power, w, crit)
        procgen.play("sword_hit", 0.7, random.uniform(0.9, 1.1), at=foe["pos"], camera=cam)


def killed(foe):
    s = game
    foe["state"], foe["t"] = "dead", 0.0
    voice(foe, "die")
    s["fx"].spawn("smoke", foe["pos"] + (0, 0.6, 0), 1.6 * foe["scale"], color=(0.6, 0.6, 0.65, 0.8))
    run["kills"] += 1
    CUPS.add("kills")
    gold = int(random.randint(2, 6) * mult("gold"))
    run["gold"] += gold
    rng = random.Random(run["seed"] * 13 + run["kills"])
    if foe["boss"]:
        run["bosses"] += 1
        CUPS.unlock("boss")
        CUPS.collect("bosses", foe["name"])
        rumble.play("explosion", 0.8)
        speak(foe["name"], "dying", True)
        earn(25 + 5 * run["depth"], f"{upper(foe['name'])} falls")
        s["loot"].append({"w": roll_weapon(rng, boss=True), "pos": foe["pos"].copy()})
        procgen.play("quest_complete", 0.8)
    else:
        earn(1 + run["depth"] // 3)
        say(f"The {foe['name']} falls. +{gold} gold")
        if rng.random() < 0.12 + 0.04 * rank("fortune"):
            s["loot"].append({"w": roll_weapon(rng), "pos": foe["pos"].copy()})
    gain_xp(foe["xp"])


def hurt(amount, text, source=None):
    ward, amount = run["ward"], amount * carried.soak()
    if ward.up and source is not None:   # the ward takes the blow on the side it came from
        amount = bubbles.strike(ward, scene.translate(*game["pos"]), amount, source)
        rumble.play("block")
        if amount <= 0:
            return
    before = run["hp"]
    run["hp"] -= amount
    game["scratched"] = True
    if run["hp"] > 0 and run["hp"] < max_hp() * 0.3 <= before:
        speak("You", "low", rest=15.0)
    if amount >= 1 or game["hurt"] <= 0:
        procgen.play("hurt", 0.7, random.uniform(0.95, 1.05))
        rumble.play("hurt")
    game["hurt"] = 0.35
    if amount >= 1:
        say(text)


def drink():
    if run["flasks"] > 0 and run["hp"] < max_hp():
        run["flasks"] -= 1
        run["drank"] = True
        run["hp"] = min(max_hp(), run["hp"] + 45)
        procgen.play("potion_drink", 0.8)
        say("A healing flask: +45")
        speak("You", "flask", rest=8.0)


def standing():
    """The foes there still are, as carried.first has them."""
    for foe in game["foes"]:
        if foe["state"] != "dead":
            mid = foe["rig"].bounds[1][1] * 0.5 * foe["scale"]
            yield foe, foe["pos"] + (0, mid, 0), 0.35 + mid * 0.45


PLAIN = {"stats": {"element": None}, "effect": None}         # (what's from the hub has no magic of this place in it)


def shot(at, way, far, harm):
    """Something from the hub's bag flies: how far off it hits, or None."""
    d, foe = carried.first(at, way, far, lambda p: solid(*cell_of(p)) or not 0 < p[1] < game["height"], standing())
    if foe is not None:
        strike(foe, harm, PLAIN)
    return d


def burst(at, reach, harm):
    """And a grenade goes off."""
    game["fx"].spawn("explosion", at, reach * 0.6)
    rumble.play("explosion")
    for foe, middle, _ in list(standing()):
        if np.linalg.norm(middle - at) < reach and line_of_sight(at, middle):
            strike(foe, harm * (1.0 - 0.6 * float(np.linalg.norm(middle - at)) / reach), PLAIN)


arms = carried.Arms(view, shot, burst=burst)                 # what's brought along from the hub


def to_bag():
    """The weapon of a run that's over, for the hub's bag: it's good in other worlds too."""
    w, st = run["weapon"], run["weapon"]["stats"]
    melee, m = w["role"] == "melee", w["model"]
    harm = sum(st["damage"]) / 2 * (1 if melee else st["pellets"]) / arms.foe
    return carried.give({
        "kind": "weapon", "name": w["name"], "from": "The Ashen Spiral", "look": {
            "maker": "procgen", "asset": m["asset"], "variant": m.get("variant"), "seed": int(m.get("seed", 0)),
            "params": m.get("params", {})},
        "full": None if melee else max(12, 4 * int(st["magazine"] or 12)), "shots": 0 if melee else max(
            12, 4 * int(st["magazine"] or 12)), "harm": max(0.05, min(3.0, harm)), "every": 1.0 / max(0.2, st["rate"]),
        "speed": 0.0 if melee else max(8.0, float(st["speed"])), "blast": 0.0,
        "reach": float(st.get("reach", 2.0)) if melee else float(st["range"]),
        "long": w["role"] not in ("pistol", "smg", "melee")})


def wear():
    """In a headset the flasks are on your belt, and a clip: bring one to your chest, and the other to the gun."""
    b = belt.of(view)
    if b is None:
        return
    by_hand = handling.of(view)
    if by_hand is not None and arms.out is None:
        by_hand.hold(hands(), 0 if run["reload"] > 0 or by_hand.bow and game["cool"] > 0 else run["ammo"])
        by_hand.tell(say)
    for e in b.events:
        if e[0] == "use":
            drink()
        elif e[0] == "load":
            run["ammo"], run["reload"] = magazine(run["weapon"]), 0.0
            if by_hand is not None:
                by_hand.load()
            procgen.play("lever", 0.6, 1.5)
    worn = {}
    if run["flasks"] > 0:
        worn["pouch_1"] = belt.Item("flask", f"Flasks: {run['flasks']}", "use")
    if run["weapon"]["stats"].get("magazine") and not (by_hand is not None and by_hand.bow):
        worn["pouch_3"] = belt.Item("clip", "Reload", "load")
    b.wear(**worn)


def floor(p):
    """How high the floor is there: it's all at 0, where there's any."""
    return None if solid(*cell_of(p)) else 0.0


def grasped(dt):
    """In a headset: what comes of a hand on a foe, if the player's chosen that (andopy_gui.handson)."""
    s, about = game, []
    for foe in s["foes"]:
        if foe["state"] != "dead" and (folk.how(foe) or np.linalg.norm(foe["pos"] - s["pos"]) < 3.0):
            (x0, y0, z0), (x1, y1, z1) = foe["rig"].bounds
            small = y1 - y0 < 0.6 and not foe["boss"]
            size = np.array((x1 - x0, y1 - y0, z1 - z0)) * foe["scale"]
            about.append(handson.around(foe, foe["pos"], foe["yaw"], size,
                                        light=small, bites=small, grab=not foe["boss"]))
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
            hurt(foe["dmg"] * 0.5, f"{upper(foe['name'])} bites your hand")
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
    foe["pos"] = folk.place(foe, foe["pos"], dt, lambda p: push_out(p, 0.35 * foe["scale"]))
    return True


# --------------------------------------------------------------------------- one step of the game

def step(dt):
    s = game
    s["time"] += dt
    s["msg_t"] -= dt
    dx, dy = ctl.look(look)
    s["yaw"] -= dx / pad.scale * 0.3
    s["pitch"] = max(-70.0, min(70.0, s["pitch"] - dy / pad.scale * 0.3))
    s["yaw"] += (("q" in keys) - ("e" in keys)) * 120 * dt
    mx, my = move.value
    mx += ("d" in keys or "right" in keys) - ("a" in keys or "left" in keys)
    my += ("s" in keys or "down" in keys) - ("w" in keys or "up" in keys)
    wear()
    swung()
    yaw = math.radians(s["yaw"])
    fwd, right = np.array([-math.sin(yaw), 0, -math.cos(yaw)]), np.array([math.cos(yaw), 0, -math.sin(yaw)])
    speed = 4.2 * mult("speed") * min(1.0, math.hypot(mx, my)) * posture.keys(view, ctl, dt, tap=low_btn.pressed)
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
        if s["step_t"] > 2.2:
            s["step_t"] = 0.0
            procgen.play("footstep_stone", 0.35 * posture.quiet(view), random.uniform(0.9, 1.1))
    s["moving"] = speed > 0
    here = cell_of(s["pos"])
    for x in range(here[0] - 3, here[0] + 4):
        for y in range(here[1] - 3, here[1] + 4):
            if line_of_sight(s["pos"] + (0, 1, 0), np.array([(x + 0.5) * C, 1.0, (y + 0.5) * C])):
                s["seen"].add((x, y))
    # the weapon
    s["cool"] -= dt
    arms.foe = 40.0 * (1 + 0.35 * (run["depth"] - 1))
    if run["reload"] > 0:
        run["reload"] -= dt
        if run["reload"] <= 0:
            run["ammo"] = magazine(run["weapon"])
            if handling.of(view) is not None:
                handling.of(view).load(True)
    fire = fire_btn.held or ctl.down(1) or not ctl.mouse and ("space" in keys or "space" in tapped)
    if not arms.step(dt, s["pos"] + (0, EYE + feet.lift, 0) + posture.head(view), aim_vectors()[0], fire) and (
            fire or handling.of(view) is not None and handling.of(view).loosed):
        attack()
    if "r" in tapped:
        reload()
    if flask_btn.pressed or "h" in tapped:
        drink()
    ward = run["ward"]
    if (ward_btn.pressed or ctl.tap(2, "g")) and not ward.cast():
        say("The ward is up" if ward.up else f"The ward returns in {ward.cooldown_left:.0f} s")
    ward.step(dt)
    bubbles.step(dt)
    bubbles.react(ward, scene.translate(*s["pos"]), s["fx"])
    bolts(dt)
    s["fx"].step(dt)
    hands().update(dt, s["moving"])
    for fl in list(s["flashes"]):
        fl["t"] -= dt
        if fl["t"] <= 0:
            drop(s["flashes"], fl)
    foes_step(dt)
    # doors, spikes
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
    pick_up(dt)
    s["hurt"] = max(0.0, s["hurt"] - dt)
    ex, ey = s["d"].exit
    if math.hypot(s["pos"][0] - (ex + 0.5) * C, s["pos"][2] - (ey + 0.5) * C) < 0.9:
        if s["boss_floor"] and any(f["boss"] and f["state"] != "dead" for f in s["foes"]):
            say("The stairs are sealed while the guardian lives.")
        else:
            down()
    if run["hp"] <= 0:
        if rank("second_wind") and not run["revived"]:
            run["revived"] = True
            run["hp"] = max_hp() / 2
            procgen.play("magic_explosion", 0.8)
            rumble.play("explosion")
            say("Second Wind: you rise again!")
            speak("You", "revive", True)
            for f in s["foes"]:
                if f["state"] != "dead" and np.linalg.norm(f["pos"] - s["pos"]) < 4:
                    f["pos"] = push_out(f["pos"] + scene.normalize(f["pos"] - s["pos"]) * 2.5, 0.35)
        else:
            prizes.death(fallen, risen)


def bolts(dt):
    s = game
    for b in list(s["bolts"]):
        b["pos"] = b["pos"] + b["vel"] * dt
        b["life"] -= dt
        hit = None
        for foe in s["foes"]:
            mid = foe["rig"].bounds[1][1] * 0.5 * foe["scale"]
            if foe["state"] != "dead" and np.linalg.norm(foe["pos"] + (0, mid, 0) - b["pos"]) < 0.4 + mid * 0.45:
                hit = foe
        wall = solid(*cell_of(b["pos"])) or not 0 < b["pos"][1] < s["height"]
        if hit or wall or b["life"] <= 0:
            drop(s["bolts"], b)
            at = b["pos"] - b["vel"] * dt
            s["flashes"].append({"pos": at, "t": 0.2, "colour": b["colour"]})
            s["fx"].spawn("sparks", at, 0.8, color=b["colour"] + (1.0,))
            if b["splash"]:
                s["fx"].spawn("explosion", at, b["splash"])
                procgen.play("small_explosion", 0.6, at=at, camera=cam)
                rumble.play("explosion", max(0.0, 0.8 - float(np.linalg.norm(at - s["pos"])) / 12.0))
                for foe in s["foes"]:
                    if foe is not hit and foe["state"] != "dead" and np.linalg.norm(foe["pos"] - at) < b["splash"]:
                        strike(foe, b["damage"] * 0.6, run["weapon"])
            if hit:
                strike(hit, b["damage"], run["weapon"], b["crit"])
            elif wall:
                procgen.play("arrow_hit", 0.5, 1.3, at=at, camera=cam)


def foes_step(dt):
    b = blows.of(view)
    s = game
    flow = flow_to_player()
    for foe in s["foes"]:
        foe["t"] += dt
        foe["hit"] = max(0.0, foe["hit"] - dt)
        handled = led(foe, dt)
        if foe["state"] == "dead":
            continue
        if foe["burn"] > 0:
            foe["burn"] -= dt
            foe["hp"] -= foe["burn_dps"] * dt
            if foe["hp"] <= 0:
                killed(foe)
                continue
        foe["slow"] = max(0.0, foe["slow"] - dt)
        foe["reels"] = max(0.0, foe.get("reels", 0.0) - dt)
        if handled:
            continue
        if foe["reels"] > 0:                             # its blow was parried
            continue
        to = s["pos"] - foe["pos"]
        dist = float(np.hypot(to[0], to[2]))
        if foe["state"] == "idle" and dist < 12 * posture.quiet(view) and line_of_sight(
                foe["pos"] + (0, 1.5, 0), s["pos"] + (0, 1.5, 0) + posture.head(view)):
            foe["state"] = "chase"
            voice(foe, "alert")
        steps.step(id(foe), foe["pos"], "footstep_stone", foe["scale"])
        if foe["state"] not in ("chase", "attack"):
            continue
        if foe["boss"] and not foe.get("taunted"):            # a boss has words for you, and more when hurt
            foe["taunted"] = speak(foe["name"], "taunt", True)
        elif foe["boss"] and foe["hp"] < foe["max"] * 0.5 and not foe.get("raged"):
            foe["raged"] = speak(foe["name"], "rage", True)
        foe["yaw"] = math.degrees(math.atan2(to[0], to[2]))
        foe["cool"] -= dt
        reach = 1.4 * foe["scale"]
        if dist < reach:
            if foe["state"] != "attack" and foe["cool"] <= 0:
                foe["state"], foe["t"], foe["struck"] = "attack", 0.0, False
                voice(foe, "attack")
        elif foe["state"] == "chase":
            if dist < 2.5 or line_of_sight(foe["pos"] + (0, 1, 0), s["pos"] + (0, 1, 0)):
                goal = s["pos"]
            else:
                fx, fy = cell_of(foe["pos"])
                nxt = min(((fx + ax, fy + ay) for ax, ay in layouts.DIRS.values()), key=lambda c: flow.get(c, 1e9))
                goal = np.array([(nxt[0] + 0.5) * C, 0.0, (nxt[1] + 0.5) * C])
            v = goal - foe["pos"]
            v[1] = 0
            n = np.linalg.norm(v)
            if n > 1e-3:
                pace = foe["speed"] * (0.5 if foe["slow"] > 0 else 1.0)
                foe["pos"] = push_out(foe["pos"] + v / n * pace * dt, 0.35 * foe["scale"])
                foe["yaw"] = math.degrees(math.atan2(v[0], v[2]))
        if foe["state"] == "attack":
            length = foe["rig"].clip_length("attack")
            if foe["t"] > length * 0.5 and not foe["struck"]:
                foe["struck"] = True
                what = b.guard(foe["pos"] + (0, 1.2 * foe["scale"], 0)) if b is not None and b.on and \
                    dist < reach + 0.4 else None
                if what is not None:
                    s["fx"].spawn("sparks", b.middle, 0.9 if what == "parry" else 0.5)
                if what == "parry":
                    foe["reels"], foe["state"], foe["cool"] = blows.REELS, "chase", 0.6
                elif dist < reach + 0.4:
                    hurt(foe["dmg"] * blows.LEFT[what], f"{'The ' if not foe['boss'] else ''}{foe['name']} hits you",
                         foe["pos"] + (0, 1.0 * foe["scale"], 0))
            if foe["t"] >= length:
                foe["state"], foe["cool"] = "chase", 0.6
    live = [f for f in s["foes"] if f["state"] != "dead"]
    for a in live:
        for b in live:
            if a is not b:
                v = a["pos"] - b["pos"]
                n = float(np.hypot(v[0], v[2]))
                gap = 0.4 * (a["scale"] + b["scale"])
                if 1e-6 < n < gap:
                    a["pos"] = a["pos"] + v / n * (gap - n) * 0.5


def pick_up(dt):
    s = game
    for gp in list(s["gold_piles"]):
        if np.linalg.norm(gp["pos"] - s["pos"]) < 1.0:
            drop(s["gold_piles"], gp)
            got = int(12 * mult("gold"))
            run["gold"] += got
            procgen.play("coin", 0.8)
            say(f"+{got} gold")
    for sh in list(s["shards"]):
        if np.linalg.norm(sh["pos"] - s["pos"]) < 1.0:
            drop(s["shards"], sh)
            procgen.play("pickup", 0.8, 1.3)
            earn(3, "An ember shard")
    for fl in list(s["flasks"]):
        if np.linalg.norm(fl["pos"] - s["pos"]) < 1.0:
            drop(s["flasks"], fl)
            run["flasks"] += 1
            procgen.play("pickup", 0.7)
            say("A healing flask")
    s["near"] = None
    near = [(float(np.linalg.norm(lt["pos"] - s["pos"])), k, lt) for k, lt in enumerate(s["loot"])]
    near = [n for n in near if n[0] < 1.6]
    if near:
        s["near"] = ("loot", min(near, key=lambda n: n[0])[2])
    for ch in s["chests"]:
        if ch["opening"]:
            ch["open"] = min(1.0, ch["open"] + dt * 1.5)
        elif s["near"] is None and np.linalg.norm(ch["pos"] - s["pos"]) < 1.8:
            s["near"] = ("chest", ch)
    if s["near"] is not None and (use_btn.pressed or ctl.tap(3, "f")):
        use(*s["near"])


def use(what, thing):
    s = game
    if what == "chest":
        thing["opening"] = True
        found = int(random.randint(15, 40) * mult("gold"))
        run["gold"] += found
        procgen.play("chest_open", 0.8)
        rng = random.Random(run["seed"] * 17 + int(thing["pos"][0] * 10) + int(thing["pos"][2]))
        if rng.random() < 0.6:
            s["loot"].append({"w": roll_weapon(rng), "pos": thing["pos"] + (0, 0, 0)})
            say(f"The chest holds {found} gold and a weapon")
        else:
            say(f"The chest holds {found} gold")
    else:
        old = run["weapon"]
        drop(s["loot"], thing)
        equip(thing["w"])
        s["loot"].append({"w": old, "pos": s["pos"].copy()})
        procgen.play("pickup", 0.8)
        say(f"You take the {thing['w']['name']}")
        if thing["w"]["rarity"] == "legendary":
            CUPS.unlock("legend")
        if thing["w"]["rarity"] in ("epic", "legendary"):
            speak("You", "loot", name=thing["w"]["name"])


def fallen():
    game["state"] = "dead"
    procgen.play("death_cry", 0.9, 0.8)
    rumble.play("fail")
    speak("You", "death", True)
    end_run()


def risen():
    # bought back with a nickel (andopy_gui.prizes): on your feet, with some room about you
    s = game
    run["hp"] = max_hp()
    procgen.play("magic_explosion", 0.8)
    for f in s["foes"]:
        if f["state"] != "dead" and np.linalg.norm(f["pos"] - s["pos"]) < 4:
            f["pos"] = push_out(f["pos"] + scene.normalize(f["pos"] - s["pos"]) * 2.5, 0.35)


def cube():
    # what the rainbow cube does: this floor's done
    pause.close()
    down()


prizes.levels(lambda: cube if game.get("state") == "play" and run.get("offer") is None else None)


def down():
    s = game
    s["state"] = "down"
    earn(4 * run["depth"], f"Floor {run['depth']} cleared")
    if not s.get("scratched"):
        CUPS.unlock("whole")
    procgen.play("level_up", 0.8)
    speak("Shrine keeper", "welcome", True)


# --------------------------------------------------------------------------- drawing

def texel():
    """The texel-splat look for this floor (made once per floor), or None for the smooth look."""
    size = LOOK_SIZES[looks["pick"]]
    if not size:
        return None
    key = (id(gpu["level"]), size, looks["blocky"])
    if gpu.get("look_key") != key:
        if "look" in gpu:
            gpu["look"].delete()
        gpu["look"] = tx.Look(size, far=30.0, blocky=3 if looks["blocky"] else 0)
        gpu["look"].add(gpu["level"])
        gpu["look_key"] = key
    gpu["look"].decals(gpu["marks"])
    return gpu["look"]


def draw_foes(r):
    s = game
    for foe in s["foes"]:
        if np.linalg.norm(foe["pos"] - s["pos"]) > 26:
            continue
        clip = {"idle": "idle", "chase": "run" if foe["speed"] > 2.5 else "walk", "attack": "attack",
                "dead": "die"}["idle" if folk.how(foe) == "limb" else foe["state"]]
        tint = (1.0, 0.45, 0.45, 1) if foe["hit"] > 0 else (0.7, 0.85, 1.3, 1) if foe["slow"] > 0 else (1, 1, 1, 1)
        foe["rig"].draw(r, procgen.yaw_matrix(*foe["pos"], foe["yaw"], foe["scale"]), clip=clip, time=foe["t"],
                        tint=tint)


def draw_world(f):
    s = game
    r = procgen.renderer()
    eye = s["pos"] + (0, EYE + feet.lift - posture.sink(view) + math.sin(s["bob"]) * 0.04, 0)
    aim, _ = aim_vectors()
    cam.position, cam.target = eye, eye + aim
    L = r.lights
    L.sun_dir, L.sun, L.ambient = (0.2, -1.0, 0.3), (0.12, 0.11, 0.1), (0.17, 0.15, 0.17)
    L.fog, L.fog_near, L.fog_far = (0.03, 0.02, 0.02), 5.0, 26.0
    extra = [(eye + (0, 0.3, 0), (0.8, 0.6, 0.45), 7.0)]
    extra += [(sh["pos"] + (0, 0.6, 0), (1.6, 0.6, 0.2), 4.0) for sh in s["shards"]
              if np.linalg.norm(sh["pos"] - s["pos"]) < 12][:2]
    extra += [(fl["pos"], tuple(c * 1.6 for c in fl["colour"]), 5.0) for fl in s["flashes"]]
    L.nearest(s["lights"], eye, 8 - min(len(extra), 4))
    L.points = extra[:4] + L.points
    lk = texel()
    if lk:   # the floor and its marks as texel splats, lit by the torches and your own light
        r = lk.frame(cam, f, L, steady=s["lights"], lamp=((0.8, 0.6, 0.45), 7.0))
    else:
        scene.clear((0.03, 0.02, 0.02, 1))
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
    bob = 0.1 * math.sin(s["time"] * 3)
    for fl in s["flasks"]:
        gpu["flask"].draw(r, procgen.yaw_matrix(fl["pos"][0], 0.3 + bob, fl["pos"][2], s["time"] * 90, 2.0))
    for sh in s["shards"]:
        r.draw(gpu["ball"], scene.translate(sh["pos"][0], 0.6 + bob, sh["pos"][2]) @ scene.scale(0.16), None,
               (1.0, 0.45, 0.12), glow=1.0)
    for lt in s["loot"]:
        weapon_model(lt["w"]).draw(r, procgen.yaw_matrix(lt["pos"][0], 0.5 + bob, lt["pos"][2], s["time"] * 60, 1.0))
        col = tuple(c / 255 for c in lt["w"]["colour"])
        r.draw(gpu["ball"], scene.translate(lt["pos"][0], 0.05, lt["pos"][2]) @ scene.scale(0.35, 0.02, 0.35), None,
               col, glow=0.8)
    blocky = lk.pixelated() if lk else None
    if blocky:
        with blocky as br:
            draw_foes(br)
    else:
        draw_foes(r)
    for b in s["bolts"]:
        r.draw(gpu["ball"], scene.translate(*b["pos"]) @ scene.scale(b["size"]), None, b["colour"], glow=1.0)
    bubbles.draw(r, run["ward"], scene.translate(*s["pos"]), visible=0.14)  # you stand inside it
    s["fx"].draw(r)
    if (worn := belt.of(view)) is not None:
        worn.draw(r, lambda item: gpu["flask"] if item.key == "flask" else None)
    if arms.out is None:
        hands().draw(r)
    r.end()
    arms.draw(cam, f, L)                                   # (or what's brought along from the hub)


def use_word():
    return ctl.prompt("@use", "Right click or F", "USE")


def bar(frac, colour, size, text):
    imgui.push_style_color(imgui.Col_.plot_histogram, colour)
    imgui.progress_bar(max(0.0, min(1.0, frac)), size, text)
    imgui.pop_style_color()


def hud(f):
    s = game
    w, h = f.width, f.height
    dl = pause.draw_list()
    if s["hurt"] > 0:
        dl.add_rect_filled((0, 0), (w, h), imgui.color_u32(0.8, 0, 0, s["hurt"]))
    cx, cy = scene.middle(w, h)
    dl.add_line((cx - 10, cy), (cx + 10, cy), imgui.color_u32(1, 1, 1, 0.7), 2)
    dl.add_line((cx, cy - 10), (cx, cy + 10), imgui.color_u32(1, 1, 1, 0.7), 2)
    ward = run["ward"]
    ward_label = "WARD" if ward.ready else ("UP" if ward.up else f"{ward.cooldown_left:.0f}s")
    buttons = ((fire_btn, "FIRE"), (use_btn, "USE"), (jump_btn, "JUMP"),
               (low_btn, "UP" if posture.crouched(view) else "CROUCH"),
               (flask_btn, f"FLASK {run['flasks']}"),
               (ward_btn, ward_label)) if ctl.touch else ()
    for btn, label in buttons:
        x0, y0, x1, y1 = btn.rect()
        dl.add_circle_filled(((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.35,
                             imgui.color_u32(1, 1, 1, 0.25 if btn.held else 0.12))
        tw = imgui.calc_text_size(label)[0]
        dl.add_text(((x0 + x1) / 2 - tw / 2, (y0 + y1) / 2 - 7), imgui.color_u32(1, 1, 1, 0.8), label)
    d = s["d"]                                              # the minimap: cells seen
    k = max(3.0, min(w, h) * 0.2 / d.width)
    ox, oy = w - d.width * k - 12, 12
    dl.add_rect_filled((ox - 4, oy - 4), (ox + d.width * k + 4, oy + d.height * k + 4), imgui.color_u32(0, 0, 0, 0.45))
    for x, y in s["seen"]:
        if d.inside(x, y) and not solid(x, y):
            col = (0.55, 0.5, 0.45, 0.8) if (x, y) != d.exit else (0.3, 1.0, 0.4, 1)
            dl.add_rect_filled((ox + x * k, oy + y * k), (ox + (x + 1) * k, oy + (y + 1) * k), imgui.color_u32(*col))
    for foe in s["foes"]:
        if foe["state"] != "dead" and cell_of(foe["pos"]) in s["seen"]:
            dl.add_circle_filled((ox + foe["pos"][0] / C * k, oy + foe["pos"][2] / C * k),
                                 k * (0.8 if foe["boss"] else 0.4), imgui.color_u32(1, 0.3, 0.2, 1))
    px, pz = ox + s["pos"][0] / C * k, oy + s["pos"][2] / C * k
    yaw = math.radians(s["yaw"])
    dl.add_circle_filled((px, pz), k * 0.5, imgui.color_u32(0.4, 0.8, 1, 1))
    dl.add_line((px, pz), (px - math.sin(yaw) * k * 1.5, pz - math.cos(yaw) * k * 1.5), imgui.color_u32(0.4, 0.8, 1), 2)
    boss = next((f for f in s["foes"] if f["boss"] and f["state"] != "dead" and f["state"] != "idle"), None)
    if boss is not None:                                    # the boss's health across the top
        imgui.set_next_window_pos((w / 2, 10), imgui.Cond_.always, (0.5, 0.0))
        imgui.set_next_window_bg_alpha(0.5)
        imgui.begin("boss", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs)
        imgui.text(upper(boss["name"]))
        bar(boss["hp"] / boss["max"], (0.75, 0.25, 0.1, 1), (min(420, w * 0.4), 0), "")
        imgui.end()
    imgui.set_next_window_pos((10, 10))
    imgui.set_next_window_bg_alpha(0.45)
    imgui.begin("status", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                | imgui.WindowFlags_.no_inputs)
    imgui.text(f"Floor {run['depth']}   Level {run['level']}   Gold {run['gold']}   Embers {run['embers']:.0f}")
    bar(run["hp"] / max_hp(), (0.8, 0.15, 0.15, 1), (240, 0), f"{max(0, int(run['hp']))} / {max_hp()}")
    bar(run["xp"] / xp_needed(), (0.85, 0.55, 0.15, 1), (240, 6), "")
    wpn = run["weapon"]
    imgui.text_colored(tuple(c / 255 for c in wpn["colour"]) + (1,), wpn["name"])
    if wpn["stats"]["magazine"]:
        imgui.same_line()
        imgui.text("reloading" if run["reload"] > 0 else f"{run['ammo']}/{magazine(wpn)}")
    if not ctl.touch:   # no FLASK button on the screen: the count, and the key
        imgui.text(f"Flasks {run['flasks']} ({ctl.prompt('@flask', 'H')})")
    if ward.up:
        imgui.text(f"Ward {int(ward.value)}   {ward.left:.0f} s")
    else:
        imgui.text(("Ward ready" + ("" if ctl.touch else f" ({ctl.prompt('@ward', 'G')})")) if ward.ready else
                   f"Ward in {ward.cooldown_left:.0f} s")
    if s["msg_t"] > 0:
        imgui.text(s["msg"])
    imgui.end()
    if s["near"] is not None:
        what, thing = s["near"]
        imgui.set_next_window_pos((w / 2, h * 0.62), imgui.Cond_.always, (0.5, 0.0))
        imgui.set_next_window_bg_alpha(0.6)
        imgui.begin("near", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs)
        if what == "chest":
            imgui.text(f"{use_word()}: open the chest")
        else:
            nw = thing["w"]
            lines = gear.card(nw)
            imgui.text_colored(tuple(c / 255 for c in nw["colour"]) + (1,), lines[0])
            for line in lines[1:]:
                imgui.text(line)
            if nw.get("effect_text"):
                imgui.text_colored((1, 0.7, 0.3, 1), nw["effect_text"])
            diff = nw["dps"] - wpn["dps"]
            imgui.text_colored((0.4, 1, 0.4, 1) if diff >= 0 else (1, 0.45, 0.4, 1),
                               f"DPS {nw['dps']:.0f} ({diff:+.0f} on yours).  {use_word()}: take it")
        imgui.end()


def centred(f, title, width=380):
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((min(width, f.width * 0.92), 0))
    imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                | imgui.WindowFlags_.no_resize)


def sanctum_window(f):
    centred(f, "The Sanctum", 520)
    imgui.text_wrapped("Embers from every run gather here. Spend them on upgrades that last: every new run "
                       "starts with them.")
    imgui.text_colored((1.0, 0.6, 0.25, 1), f"Embers: {sanctum['embers']}")
    imgui.same_line()
    imgui.text_disabled(f"   runs {sanctum['runs']}, deepest floor {sanctum['best']}")
    imgui.separator()
    wide = imgui.get_window_width() > 500                  # held upright, what each does goes under its name
    for u, (name, text, top, _, _) in UPGRADES.items():
        c = cost(u)
        imgui.text(f"{name}  {'#' * rank(u)}{'-' * (top - rank(u))}")
        if wide:
            imgui.same_line(200)
            imgui.text_disabled(text)
        imgui.same_line(imgui.get_window_width() - 130)
        if c is None:
            imgui.text_disabled("all ranks")
        else:
            imgui.begin_disabled(sanctum["embers"] < c)
            if imgui.button(f"{c} embers##{u}", (110, 0)):
                buy(u)
            imgui.end_disabled()
        if not wide:
            imgui.text_disabled(f"   {text}")
    imgui.separator()
    imgui.text("Voices:")
    for name, mode in TALK_MODES.items():
        imgui.same_line()
        if imgui.radio_button(f"{name}##talk", talk_mode[0] == name):
            talk_mode[0], speech.mode = name, mode
    controls.option(ctl)
    CUPS.menu()
    imgui.set_next_item_width(220)
    _, looks["pick"] = imgui.combo("look", looks["pick"], LOOKS)
    if looks["pick"]:
        imgui.same_line()
        _, looks["blocky"] = imgui.checkbox("blocky foes", looks["blocky"])
    if slot.exists():
        go = imgui.button("Go on with the run", (-1, 48))
        imgui.set_item_default_focus()        # (what a gamepad's A presses first)
        imgui.text_wrapped(slot.about())
        if imgui.button("Give it up, and take its embers", (-1, 36)) and take_up_run():
            end_run()
            run.clear()
        floor = take_up_run() if go else None
        if floor:
            game.clear()
            game.update(state="loading", loading=floor)
    else:
        go = imgui.button("Descend", (-1, 48))
        imgui.set_item_default_focus()
        if go:
            start_run()
    imgui.end()


def perk_window(f):
    centred(f, f"Level {run['level']}: choose a perk", 420)
    for p in run["offer"]:
        name, text = PERKS[p]
        if imgui.button(f"{name}: {text}##{p}", (-1, 44)):
            take_perk(p)
    imgui.end()


def stairs_window(f):
    centred(f, "The shrine on the stairs", 400)
    imgui.text(f"Floor {run['depth']} cleared.  Gold {run['gold']}   Embers {run['embers']:.0f}")
    imgui.text(f"Health {int(run['hp'])} / {max_hp()}   Flasks {run['flasks']}")
    for label, price, act in (("Buy a healing flask", 25, "flask"), ("Rest: heal fully", 40, "heal")):
        imgui.begin_disabled(run["gold"] < price)
        if imgui.button(f"{label} ({price} gold)", (-1, 0)):
            shrine(act, price)
        imgui.end_disabled()
    if imgui.button("Go deeper", (-1, 48)):
        deeper()
    imgui.end()


def shrine(act, price):
    if run["gold"] < price:
        return False
    run["gold"] -= price
    if act == "flask":
        run["flasks"] += 1
    else:
        run["hp"] = max_hp()
    procgen.play("coin", 0.8)
    speak("Shrine keeper", "buy", True)
    return True


def deeper():
    speak("Shrine keeper", "deeper", True)
    game.pop("loader", None)
    if run["depth"] + 1 >= 5 and not run.get("drank"):
        CUPS.unlock("dry")
    if run["depth"] + 1 >= 10:
        CUPS.unlock("ten")
    game["state"] = "loading"
    game["loading"] = (random.choice(layouts.VARIANTS), run["seed"] + run["depth"], run["depth"] + 1)


def dead_window(f):
    centred(f, "The spiral claims you", 400)
    imgui.text(f"You fell on floor {run['depth']} at level {run['level']}, after {run['kills']} kills.")
    imgui.text_colored((1.0, 0.6, 0.25, 1), f"+{run.get('banked', 0)} embers go to the Sanctum "
                                             f"({sanctum['embers']} in all).")
    if carried.active() and not run.get("bagged") and imgui.button(f"Keep {run['weapon']['name']} for the hub",
                                                                   (-1, 40)):
        run["bagged"] = to_bag()
    if imgui.button("Return to the Sanctum", (-1, 48)):
        game.clear()
        game["state"] = "sanctum"
        speak("The Keeper", "home", True)
    imgui.end()


def draw(f):
    if "ball" not in gpu:
        gpu["ball"] = scene.Mesh.sphere(1.0, 10, 6)
    if "tune" in music:
        music["tune"].update()
    dt = min(f.dt, 0.05)
    speech.update(dt)
    state = game["state"]
    ctl.update(playing=state == "play" and run.get("offer") is None and not pause.on)
    if state == "loading":
        if "loader" not in game:
            game["loader"] = procgen.Loader(new_floor(*game["loading"]), "Descending the spiral")
        if not game["loader"].run():
            variant, _, depth = game["loading"]
            game["loader"].screen(f, ui, (0.04, 0.02, 0.02, 1), f"Floor {depth}: {variant}")
            ctl.end_frame()
            return
        state = game["state"]
    if state == "play" and not pause.step(run.get("offer") is None) and run.get("offer") is None:
        step(dt)
    if state in ("play", "down", "dead"):
        draw_world(f)
    else:
        scene.clear((0.06, 0.03, 0.03, 1))
    ui.new_frame(f)
    if state in ("play", "down", "dead"):
        hud(f)
    if state == "sanctum":
        sanctum_window(f)
    elif state == "play" and run.get("offer"):
        perk_window(f)
    elif state == "play":
        if pause.window(f) == "leave":
            game.clear()
            game["state"] = "sanctum"
    elif state == "down":
        stairs_window(f)
    elif state == "dead":
        dead_window(f)
    speech.draw(f, (f.width / 2, f.height * 0.68), min(f.width * 0.5, 520))   # who's talking, and what
    ctl.hint(f)
    ui.render()
    ctl.end_frame()


gl.run(view, draw)
