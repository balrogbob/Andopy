"""Thornbury: a small third-person role-playing game. A village of generated buildings, props and people sits
in a clearing among generated hills and forest; bandits have taken the village strongbox to their camp in the
woods, and wolves roam the trees. The sky, the passing weather, the pond, the tavern you can walk into, its
keeper and her talk, the fires, sounds and music are all generated too (procibattle, through andopy_gui.procgen).
Behind the chapel, steps lead down into an old crypt: a generated dungeon whose foes, boss, loot, keys and locked
doors are placed by procibattle.encounters.

Left thumb: walk (push further to run). Right thumb: turn the camera. ATTACK swings your weapon, TALK
speaks to whoever is near (or picks things up, or opens a door), WARD casts a shield spell: a bubble of blue
force that takes the blows (they burst on it in blue flame) until it breaks or fades, then needs a while to
come back. The bag opens your inventory. Keys: WASD to walk, Q/E to turn the camera, space to attack, F to
talk, R for the ward, I for the bag, J for the journal. With keyboard and mouse (on the menu: Chromebooks and
PCs) the mouse turns the camera, the left button attacks, the right button talks and the middle one casts the
ward. II (P or Esc; Start on a gamepad) pauses.

Talk to the guard by the well for the quest; the merchant sells potions, the smith sharpens your weapon,
the priest heals you (and has a task of his own, down in the crypt), and the innkeeper of the tavern north of
the well sells food and gossip. The quests and talk run on procibattle.story: a Journal of quests whose
objectives the game ticks off (journal.notify), talks written as scripts (story.parse) with conditions and
effects, played in andopy_gui.talk's dialogue box; the journal window lists what's under way. Thornbury's
folk speak a made-up tongue of their own (procibattle.voices) in voices that suit them, the priest older,
the merchant brighter, and their words type out in time with it; the menu can switch that to short chirps,
or to quiet.

There's honest work too (procibattle.work): the old quarry west of the square has copper, coal and stone to
mine with a pickaxe from the smith, who buys what you dig, and redleaf grows by the pond for the merchant's
potions. TALK by a rock or a patch works it, stroke by stroke; Mining and Herbalism level up as you go
(fewer strokes, more yield), and the bag shows them.

Sella the beastkeeper has her yard by the barn. Adopt one of her animals (a terrier, a shepherd dog, a cat, a
rabbit or a parrot) and it keeps at your heel: it sits when you stop, swims after you, follows you indoors, and
the dogs go for whatever comes for you. Hire her strider, a saddled dinosaur, to cover the ground faster. She has
lost a calf in the western hills, where the raptors hunt; bigger, gentler beasts graze the west meadow. The pond
is deep enough to swim in, and the lookout beside it has a ladder up and a long dive down.
TALK does it all: climb, dive, get on and off the strider, coax the calf, and make a fuss of your companion.
On the ladder, push forward to climb and back to come down.
"""
import math
import random

import numpy as np
from andopy_gui import awards, companion, controls, gl, imgui, pausing, prizes, procgen, rumble, saves, scene
from andopy_gui import ears, talk, touch, wayback
import andopy_texel as tx
from procibattle import encounters, rpg, shields, story, voices, work

CLASSES = {  # archetype, hit points, damage, seconds between swings, about
    "knight": (140, 12, 0.9, "Heavy armour and a sword: hard to kill."),
    "barbarian": (110, 17, 1.0, "A great axe that hits hardest."),
    "rogue": (90, 9, 0.55, "Quick blades: the fastest swings."),
}
CAMP = np.array([62.0, 0.0, -58.0])
STRONGBOX = CAMP + (0.0, 0.0, 3.0)
POND = np.array([-40.0, 0.0, 46.0])
POND_LEVEL, POND_DEPTH = -0.45, 3.4
SWIM_DEPTH = 1.2        # metres of water you swim in instead of wading
TAVERN_DOOR = np.array([0.0, 0.0, -14.0])  # just outside the tavern's door
CRYPT_GATE = np.array([24.0, 0.0, 38.0])  # the crypt's entrance, its mouth toward the village
CRYPT_MOUTH = CRYPT_GATE + (0.0, 0.0, -4.8)  # where you stand to go down
CRYPT_SEED, CRYPT_LEVEL = 3, 1
FOE_HP, FOE_DMG = 0.5, 0.7  # rpg stats are for a longer game: crypt foes take half the blows, hit a bit softer
LIT = ("sconce", "candles", "brazier", "torch")  # crypt features that give light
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
    ("Tam", "peasant", (-6.0, -6.0), "walk"), ("Sella the beastkeeper", "archer", (30.0, 6.0), "idle"),
    ("Wren", "child", (-13.0, 12.0), "skip"), ("Old Marrit", "elder", (-9.0, 10.0), "idle"),
]
FOLK = {"child": ("characters/children", "village"), "elder": ("characters/elders", "village_elder")}
STROLL = {"peasant": ("walk", 0.15, 1.4), "child": ("skip", 0.3, 2.4)}    # their clip, turns a second, metres a second
YARD = np.array([33.0, 0.0, 0.0])                         # the beastkeeper's yard, by the barn
PETS = {  # kind: name, seed, where in the yard, about
    "terrier": ("Pip", 2, (30.0, -3.0), "small, loud and afraid of nothing"),
    "shepherd": ("Bracken", 1, (32.5, -5.0), "a big, steady dog that bites hard"),
    "cat_longhair": ("Smudge", 3, (35.0, -5.5), "goes where you go, if it suits"),
    "rabbit": ("Clover", 1, (29.0, 1.0), "quick, and good company"),
    "parrot": ("Quill", 2, (37.0, -2.5), "keeps to the air by your shoulder"),
}
PET_COST, STRIDER_COST = 10, 25
STRIDER = np.array([36.0, 0.0, 2.0])                      # where the strider stands
CALF = np.array([-82.0, 0.0, 6.0])                        # the lost calf, up in the western hills
RAPTORS = [(-77.0, 1.0), (-79.0, 13.0)]
MEADOW = np.array([-46.0, 0.0, 14.0])                     # the grazers' meadow, west of the village
COMPIES = np.array([31.0, 0.0, -33.0])                    # a flock of tiny dinosaurs by the signpost
LOOKOUT = np.array([-27.5, 0.0, 46.0])                    # the tower by the pond, its ladder on the village side
DECK = 4.58                                               # its deck's height
LADDER = LOOKOUT + (1.95, 0.0, 0.0)                       # where you stand on the ladder
CLIMB, DIVE_TIME = 1.1, 1.25                              # metres a second up it; seconds the dive takes
MOVES = ("swim", "tread", "dive", "ladder_up", "ladder_down", "ladder_idle", "mantle", "ride", "ride_fast")
BEASTS = {"wolf": ("Wolves!", "The wolf falls still."), "raptor": ("Raptors!", "The raptor goes down.")}
BEAST_WORDS = {"calf": "COAX", "ride": "RIDE", "dismount": "GET DOWN", "climb": "CLIMB", "climb_down": "DOWN",
               "dive": "DIVE", "pat": "PAT"}              # what TALK says beside a beast, the ladder and the edge
CLEAR = [(LOOKOUT, 5.0), (MEADOW, 13.0), (CALF, 6.0)]     # no trees or rocks this close
QUARRY = [("copper_vein", -36.0, -30.0), ("copper_vein", -30.5, -35.0), ("coal_seam", -39.5, -35.5),
          ("boulder", -33.0, -26.5)]                      # work.SOURCES rocks, x, z: the old quarry
HERBS = [("redleaf_patch", -31.0, 40.0), ("redleaf_patch", -47.0, 35.0), ("redleaf_patch", -31.0, 52.0)]
STROKE = 0.8            # seconds a stroke of work takes
PICKAXE_COST = 20
POTION_HERBS = 3        # redleaf the merchant brews a potion from (and 5 gold)
PATRONS = [("farmer", "peasant"), ("hunter", "archer"), ("guard", "guard"), ("beggar", "peasant")]
WOLVES = [(-70.0, 62.0), (-78.0, -52.0), (74.0, 48.0), (30.0, 84.0)]
WEATHERS = ["clear", "autumn", "drizzle", "rain"]  # in turn, WEATHER_TIME seconds each
WEATHER_TIME = 75.0
LOOKS = ["Smooth", "Texel splats (96)", "Texel splats (128)", "Texel splats (192)", "Texel splats (256, PC)"]
LOOK_SIZES = [0, 96, 128, 192, 256]  # the menu's look: smooth, or texel splats (andopy_texel) this fine
VOICES = ["speak", "blip", "off"]  # the menu's choice: whole lines in Thornbury's tongue, chirps, or quiet
TONGUE = voices.Language(11, style="round")  # how Thornbury talks: the same words every visit
CAST = {"Guard Hal": ("man", "calm"), "Father Olin": ("elder", "calm"), "Mira": ("woman", "happy"),
        "Bram": ("man", "angry"), "Tam": ("man", "calm"),
        "Sella": ("woman", "calm"), "Wren": ("child", "happy"),
        "Old Marrit": ("elder", "calm")}  # speaker: kind of voice, and mood
SMALL_TALK = ["Fine day for it. Mind the woods to the north-east.", "The mill's been quiet since the bandits came.",
              "Mira's potions taste of turnip, but they work.", "Bram says a sharp blade beats a strong arm.",
              "Wolves in the hills again. Stay on the trail.", "Sella's strider ate my hat. It was a good hat.",
              "There's a fine view from the lookout by the pond, and a quick way down."]
CHATTER = {"child": ["Bet you can't catch me!", "I counted the ducks. There are nine. Or six.",
                     "Pip can bark the whole alphabet, nearly.", "I'm going to climb the lookout when I'm bigger."],
           "elder": ["I helped lay the first stones of that mill, you know.",
                     "My knees say rain. They're right more often than the sky is.",
                     "That child has run past me forty times today. I've been counting.",
                     "The crypt was shut for good reason. Mind who you tell."]}
# The talk of the people with something to say, as story.parse() reads it: lines ([if ...] only when the
# conditions hold, the first that does), options (> [if ...] [do ...] text -> next node) and effects; {boss}
# and {item} are filled in from the crypt's placement (State.vars). The quests themselves are in quests().
GUARD_TALK = """
@start
[if quest:strongbox=available] Bandits hit us last night and carried off the village strongbox.
[if quest:strongbox=ready] The strongbox! You've done Thornbury a great service. Here, as promised.
[if quest:strongbox=active] The camp is north-east, along the trail. Watch yourself out there.
Thornbury sleeps easier tonight. Thank you, friend.
> [if quest:strongbox=available] Where did they take it? -> camp
> [if quest:strongbox=ready] [do take:strongbox; done:strongbox] Take the reward -> paid
@camp
Their camp is out along the trail to the north-east. Bring the box back and it's 120 gold.
> [do start:strongbox] I'll get it back -> sworn
> Not today -> END
@sworn
Good. The trail starts past the barn. Mind the wolves in the trees.
@paid
120 gold, counted twice. If you've strength left, Father Olin has been asking for help too.
"""
PRIEST_TALK = """
@start
[if quest:crypt=available] The old crypt behind the chapel... the dead won't lie still.
[if quest:crypt=ready] The {item}! And the crypt is quiet at last. Bless you.
[if quest:crypt=active; step:crypt>=1] {boss} rests, I feel it. But is the {item} still down there?
[if quest:crypt=active] Mind yourself in the crypt. {boss} has not rested yet.
Peace be with you. A donation of 10 gold, and I'll tend your wounds.
> [if quest:crypt=available] What walks down there? -> crypt
> [if quest:crypt=ready] [do done:crypt] Take the reward -> blessed
> [if gold>=10] [do gold-10; event:heal] Tend my wounds (10 gold) -> healed
> [if gold<10] Tend my wounds (10 gold) -> poor
> Goodbye -> END
@crypt
They say {boss} walks again, and the {item} was carried down there.
-> offer
@offer
Put them to rest and bring it back, and there's 150 gold in the poor box for you.
> [do start:crypt] I'll go down -> blessing
> Not yet -> start
@blessing
The steps are behind the chapel. The light keeps them back; don't linger in the dark.
@healed
There. Go gently, and come back whole.
@poor
Ten gold for the poor box, friend. Come back when you have it.
-> start
@blessed
150 gold from the poor box, and my blessing with it.
"""
MERCHANT_TALK = """
@start
Potions! Good for what ails you. 15 gold each. | Mira's wares are the best between here and the river.
> [do shop] Let's trade
> Heard anything? -> news
> Goodbye -> END
@news
[if quest:strongbox=done] They say the bandits have scattered into the hills. Good riddance.
The bandits sell what they steal in the hill towns. If you find anything shiny, I'm buying.
-> start
"""
SMITH_TALK = """
@start
I can put a better edge on that. | Bram's the name. Iron's the trade.
> [do shop] Let's do business
> Where's there ore? -> quarry
> Goodbye -> END
@quarry
There's copper and coal in the old quarry west of here, if you've the arms for it. I'll buy what you dig.
-> start
"""
SELLA_TALK = """
@start
[if quest:calf=ready] There she is! Look at the size of her. I'd given her up.
[if quest:calf=available] Mind the parrot. You haven't seen a calf about? Three little horns, about so high?
[if quest:calf=active] She went west, up into the hills past the meadow. Go gently, she's shy.
Fed, brushed and bored, the lot of them. Take one for a walk.
> [if quest:calf=ready] [do done:calf] She followed me home -> home
> [if quest:calf=available] A calf with horns? -> calf
> [do shop] Let me see the animals
> Goodbye -> END
@calf
A young ceratopsian. She slipped the gate, and there are raptors in the western hills. Bring her home and
you'll ride my strider for nothing, and 60 gold besides.
> [do start:calf] I'll find her -> thanks
> Not today -> END
@thanks
Bless you. Walk up slowly and coax her. She'll follow a kind face anywhere.
@home
60 gold, and the strider's yours to ride whenever you like. He likes his neck scratched.
"""

view = gl.window("Thornbury")
ui = imgui.Renderer(view)
pad = touch.layer(view)
attack_btn = pad.button((0.8, 0.62, 1, 1), name="attack")
talk_btn = pad.button((0.8, 0.38, 1, 0.6), name="talk")
ward_btn = pad.button((0.62, 0.72, 0.8, 1), name="ward")
move = pad.stick((0, 0.3, 0.45, 1), radius=70)
look = pad.drag((0.45, 0.1, 1, 1))
cam = scene.Camera(fov=60, near=0.2, far=300)
treads = ears.Steps(cam)                         # everybody's footsteps
ctl = controls.Controls(view)  # touch, or keyboard and mouse (the mouse turns the camera, locked in play)
ctl.pads.bind({"rt": ("@attack", "Attack"), "x": ("@attack", ""), "a": ("@talk", "Talk"), "b": ("@ward", "Ward"),
               "y": ("i", "Bag"), "select": ("j", "Journal"), "start": ("@pause", "Pause")})     # a gamepad's buttons
keys, tapped = ctl.held, ctl.tapped  # keys held now; keys pressed since the last frame
pause = pausing.Pause(
    ctl, area=(0.91, 0.27, 1.0, 0.37), leave="Leave Thornbury",
    how=lambda: ("WASD moves, the mouse looks. Left button (or space) attacks, right button (or F) talks and uses, "
                 "middle button (or R) raises a ward. I opens the bag, J the journal, P or Esc pauses."
                 if ctl.mouse else
                 "Left thumb moves, right thumb looks. ATTACK, TALK and WARD are on the right; Bag and Journal are "
                 "at the top, II pauses.") + " The game is saved as you go.")
gpu = {}
way = wayback.Way(view)      # the portal by the square, if this was opened from the hub (andopy_gui.hub)
bubbles = procgen.Shields()  # draws the ward (its GL parts are made the first time it's drawn)
game = {"state": "menu", "choice": 0, "voices": 0, "look": 0, "blocky": False, "time": 0.0, "npcs": [], "bandits": [],
        "wolves": [], "carrying": False, "inside": None}  # inside: None (the village), "tavern" or "crypt"
CUPS = awards.Awards("thornbury", [
    awards.Award("quest", "Willing Hands", "Finish a quest", icon="quest"),
    awards.Award("quests", "Friend of Thornbury", "Finish ten quests", icon="like", goal=10),
    awards.Award("bandits", "Road Warden", "Fell 25 bandits", icon="sword", goal=25),
    awards.Award("boss", "Laid to Rest", "Fell the one who rules the crypt", icon="boss"),
    awards.Award("relic", "What Lay Below", "Lift the relic from the crypt", icon="amulet"),
    awards.Award("ride", "In the Saddle", "Ride", icon="speed"),
    awards.Award("pet", "Company on the Road", "Take one of Sella's animals along", icon="favourite"),
    awards.Award("edge", "Sharp Enough", "Have Bram sharpen your weapon five times", icon="smith", goal=5),
    awards.Award("work", "Honest Work", "Reach level 5 in mining or herbalism", icon="pickaxe", goal=5),
    awards.Award("gold", "Comfortable", "Have 500 gold", icon="gold", goal=500)])
slot, auto = saves.Slot("thornbury"), saves.Auto()  # the saved game, and when to save it again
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
    h -= POND_DEPTH * np.sqrt(np.clip(1 - np.hypot(x - POND[0], z - POND[2]) / 11.0, 0, 1))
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


def kept_clear(x, z):
    """Whether (x, z) is too near the lookout, the meadow or the lost calf for a tree or a rock."""
    return any(math.hypot(x - c[0], z - c[2]) < r for c, r in CLEAR)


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
    gate = procgen.build("interior/entrance", "crypt", seed=1)  # steps down, behind the chapel
    placed.append((gate, procgen.yaw_matrix(*CRYPT_GATE, 180)))
    boxes.append(collider(gate, CRYPT_GATE[0], CRYPT_GATE[2], 180, inset=1.4))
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
    tower = procgen.build("grassland/camp", "lookout", seed=1)
    placed.append((tower, procgen.yaw_matrix(*LOOKOUT, 90)))
    boxes.append(collider(tower, LOOKOUT[0], LOOKOUT[2], 90, inset=0.2))
    for kind, x, z, yaw in (("kennel", 34.0, -8.0, 0), ("water_bowl", 32.0, -2.5, 0), ("food_bowl", 32.6, -2.5, 0),
                            ("perch", 37.6, -3.4, 250), ("ball", 30.8, -1.6, 0)):
        placed.append((procgen.build("pets/gear", kind, seed=1), procgen.yaw_matrix(x, 0.04, z, yaw)))
    circles.append((34.0, -8.0, 0.8))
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
        placing = procgen.yaw_matrix(x, height(x, z) - 0.1, z, rng.uniform(0, 360), rng.uniform(0.8, 1.25))
        if kept_clear(x, z):
            continue
        trees.append((gpu[key], placing))
        if asset == "forest/tree":
            circles.append((x, z, 0.6))
    yield 0.66, "Scattering rocks"
    for kind in ("boulder", "mossy", "cluster"):
        for _ in range(12):
            x, z = rng.uniform(-110, 110), rng.uniform(-110, 110)
            if math.hypot(x, z) > 40 and math.hypot(x - CAMP[0], z - CAMP[2]) > 12 \
                    and math.hypot(x - POND[0], z - POND[2]) > 12:
                placing = procgen.yaw_matrix(x, height(x, z) - 0.2, z, rng.uniform(0, 360))
                if kept_clear(x, z):
                    continue
                trees.append((procgen.build("forest/rock", kind, seed=1), placing))
                circles.append((x, z, 1.4))
    yield 0.69, "Opening the quarry"
    for src, x, z in QUARRY + HERBS:
        circles.append((x, z, 0.9 if work.SOURCES[src]["kind"] == "rock" else 0.3))
        for stage in work_stages(src):
            work_model(src, stage)
    yield 0.7, "Merging the village and the forest"
    gpu["village"] = procgen.Static.merge(placed)
    gpu["forest"] = procgen.Static.merge(trees)
    gpu["chest"] = procgen.Rig(procgen.build("items/treasure", "chest", seed=3))
    game["boxes"], game["circles"] = boxes, circles
    yield 0.74, "Furnishing the tavern"
    tavern()
    yield 0.77, "Digging the crypt"
    crypt()
    yield 0.8, "Painting the item pictures"
    gpu["icons"] = icons()
    yield 0.84, "Waking the wolves"
    gpu["wolf"] = procgen.Rig(procgen.build("creatures/beast", "wolf", seed=4))
    yield 0.85, "Leading out the dinosaurs"
    gpu["raptor"] = procgen.Rig(procgen.build("dinosaurs/dino", "raptor", seed=1))
    gpu["strider"] = procgen.Rig(procgen.build("dinosaurs/dino", "ornithomimid", seed=1, saddle=True))
    gpu["calf"] = procgen.Rig(procgen.build("dinosaurs/dino", "ceratopsian", seed=1, age="juvenile"))
    gpu["grazer"] = procgen.Rig(procgen.build("dinosaurs/dino", "hadrosaur", seed=1))
    gpu["compy"] = procgen.Rig(procgen.build("dinosaurs/dino", "compy", seed=1))
    for kind, (name, seed, _, _) in PETS.items():
        yield 0.86, f"Feeding {name}"
        gpu["pet", kind] = procgen.Rig(procgen.build("pets/pet", kind, seed=seed))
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


def crypt():
    """The crypt: a generated dungeon, its walkable floor, and who and what waits down there, placed by
    procibattle.encounters (foes room by room, a boss by its hoard, loot in the coffins and urns, keys carried
    by foes, the doors and chests they open, and the quest's objectives)."""
    model = procgen.build("dungeon/dungeon", "crypt", seed=CRYPT_SEED, cutaway="low")
    gpu["crypt"] = procgen.Static(model)
    grid = gpu["crypt_nav"] = procgen.nav(model, cell=0.25, agent_radius=0.3)
    plan = gpu["crypt_plan"] = encounters.place(model, level=CRYPT_LEVEL, seed=CRYPT_SEED, setting="fantasy")
    m = model.meta["map"]
    ox, _, oz = model.meta["origin"]
    gpu["crypt_map"] = (m["grid"], ox, oz, m["cell"])
    x, z = m["start"]
    stairs = grid.nearest(ox + (x + 0.5) * m["cell"], 0.0, oz + (z + 0.5) * m["cell"])
    gpu["crypt_stairs"] = np.array(grid.centre(stairs))
    gpu["crypt_lights"] = [((ox + (f["cell"][0] + 0.5) * m["cell"], 1.9 if f["wall"] else 0.6,
                             oz + (f["cell"][1] + 0.5) * m["cell"]), (1.6, 0.9, 0.4), 6.0)
                           for f in m["features"] if f["kind"] in LIT]
    for e in plan["encounters"]:
        for spawn in e["spawns"]:
            foe_rig(spawn["enemy"]["model"])
    relic = next(o for o in plan["objectives"] if o["kind"] == "retrieve")["item"]
    gpu["relic"] = procgen.Rig(procgen.build(relic["asset"], relic["variant"], seed=2))
    gpu["crypt_decals"] = procgen.Decals(["blood_splat", "blood_pool"], seed=3)


def foe_rig(model):
    """The rig for a foe's model (rpg.enemy's "model": a creature, or a person from the characters kit)."""
    if model["asset"] == "characters/fantasy":
        return character(model["variant"], 30)
    key = ("foe",) + tuple(model.values())
    if key not in gpu:
        gpu[key] = procgen.Rig(procgen.build(model["asset"], model["variant"], seed=4))
    return gpu[key]


def stock_crypt():
    """The crypt's foes, loot and locks for a new game, from the placement."""
    plan, rng = gpu["crypt_plan"], random.Random(9)
    foes = []
    for e in plan["encounters"]:
        for k, spawn in enumerate(e["spawns"]):
            foe, home = spawn["enemy"], np.array(spawn["pos"], float)
            asset = foe["model"]["asset"]
            boss = e["kind"] == "boss" and k == 0
            foes.append({"kind": foe["variant"], "name": foe["name"], "pos": home.copy(), "home": home,
                         "yaw": math.degrees(spawn["yaw"]), "hp": max(6, round(foe["health"] * FOE_HP)),
                         "state": "idle", "t": rng.random(), "struck": False, "hit": 0.0, "cool": 0.0,
                         "rig": foe_rig(foe["model"]), "dmg": max(2, round(sum(foe["damage"]) / 2 * FOE_DMG)),
                         "speed": 2.6 if asset == "creatures/undead" else 3.8 if asset.startswith("char") else 4.6,
                         "sight": 4.0, "reach": 2.2, "enc": e["id"], "drops": spawn["drops"], "boss": boss,
                         "carries": spawn.get("carries"), "size": 1.35 if foe["elite"] else 1.0,
                         "patrol": e.get("patrol")})
    locked = {lk["key"]: lk for lk in plan["locks"]}
    game.update(crypt_foes=foes, opened=set(), keys=set(), awake=set(), crypt_locks=locked, relic=False,
                boss_dead=False, field=None, field_t=0.0)


def character(kind, seed=1, extra=()):
    if kind in CLASSES:
        extra = (*extra, "mine", "plant", *MOVES)    # the hero works, swims, climbs, dives and rides
    key = ("char", kind, seed)
    if key not in gpu:
        asset, variant = FOLK.get(kind, ("characters/fantasy", kind))
        model = procgen.build(asset, variant, seed=seed, style="stylized")
        gpu[key] = procgen.Rig(model, clips=procgen.clips(model, ["idle", "walk", "run", "attack", "hit", "die",
                                                                  *extra]))
    return gpu[key]


def icons():
    """Item pictures for the bag, drawn once into textures with a RenderTarget."""
    r = procgen.renderer()
    shots = {"potion": ("items/consumable", "health_potion"), "gold": ("items/treasure", "coin_pile"),
             "chest": ("items/treasure", "chest"), "knight": ("items/melee", "longsword"),
             "barbarian": ("items/melee", "battleaxe"), "rogue": ("items/melee", "dagger"),
             "key": ("items/treasure", "key"), "treasure": ("items/treasure", "goblet"),
             "relic": (relic()["item"]["asset"], relic()["item"]["variant"]),
             "pickaxe": ("items/tool", "pickaxe"), "ore": ("items/resource", "copper_ore")}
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
                carrying=False, pos=np.array([0.0, 0.0, 8.0]), yaw=180.0, inside=None,
                shop=False, cam_yaw=0.0, cam_pitch=20.0, attack=None, hurt=0.0, talking=None, bag=False, msg="",
                msg_t=0.0, journal=False, moving=0.0, t=0.0, bandits=[], wolves=[], kills=0, step_t=0.0, weather_t=0.0,
                finds=[], skills=work.Skills(), pack={}, pickaxe=False, job=None,
                works=[{"source": src, "pos": np.array([x, height(x, z), z]), "down": 0.0}
                       for src, x, z in QUARRY + HERBS],
                ward=shields.Shield.spell(50, duration=10.0, cooldown=14.0, radii=(0.9, 1.2, 0.9),
                                          centre=(0.0, 1.0, 0.0)))
    way.at(game["pos"], (0.0, 0.0, -1.0), wayback.clear(push_out, lambda p: height(p[0], p[2])), aside=True)
    stock_crypt()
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
    for x, z in RAPTORS:
        home = np.array([x, height(x, z), z])
        game["wolves"].append({"kind": "raptor", "pos": home.copy(), "home": home, "yaw": rng.uniform(0, 360),
                               "hp": 45, "state": "idle", "t": rng.random(), "struck": False, "hit": 0.0,
                               "cool": 0.0, "rig": gpu["raptor"], "speed": 5.8, "dmg": 8, "sight": 14, "reach": 2.6,
                               "size": 0.75})
    for b in game["bandits"] + game["wolves"]:
        b["max_hp"] = b["hp"]
    stock_yard()
    game["npcs"] = [{"name": n, "kind": k, "pos": np.array([x, 0.0, z]), "yaw": 0.0, "clip": c, "t": 0.0,
                     "home": np.array([x, 0.0, z])} for n, k, (x, z), c in NPCS]
    for npc in game["npcs"]:
        character(npc["kind"], 3, ["wave", "skip" if npc["kind"] == "child" else "work"])
    set_weather(0)
    st = story.State(story.Journal(quests()), gold=game["gold"], player=cls)
    st.vars.update(boss=slay_target(), item=relic()["item"]["name"])  # for {boss} and {item} in the talk
    st.journal.take_news()  # both quests opening is no news
    mode = VOICES[game["voices"]]
    tongue = talk.Voices(TONGUE, voice_cast(), mode) if mode != "off" else None
    if tongue is not None:
        tongue.where = mouth
    game.update(st=st, box=talk.Dialogue(speed=70, voices=tongue), talks={
        "Guard Hal": story.parse(GUARD_TALK, "guard", "Guard Hal"),
        "Father Olin": story.parse(PRIEST_TALK, "priest", "Father Olin"),
        "Mira the merchant": story.parse(MERCHANT_TALK, "merchant", "Mira"),
        "Bram the smith": story.parse(SMITH_TALK, "smith", "Bram"),
        "Sella the beastkeeper": story.parse(SELLA_TALK, "beastkeeper", "Sella")})
    say("Thornbury. The guard by the well looks worried.")


KEPT = ("cls", "hp", "max_hp", "dmg", "swing", "gold", "potions", "level", "carrying", "yaw", "cam_yaw", "cam_pitch",
        "kills", "finds", "pack", "pickaxe", "opened", "keys", "awake", "relic", "boss_dead", "calf_state", "hired",
        "pet", "weather", "inside")  # what a saved game keeps of game as it is
FOES = ("bandits", "wolves", "crypt_foes")


def save_game():
    """Saves the game, unless it's a bad moment (hurt to death, in the air, or up the tower)."""
    s = game
    if s["state"] != "play" or s["hp"] <= 0 or s["mode"] not in (None, "swim"):
        return
    auto.t = 0.0
    slot.write({**{k: s[k] for k in KEPT}, "pos": s["pos"], "skills": s["skills"].xp, "story": s["st"].to_dict(),
                "foes": {k: [saves.plain(b) for b in s[k]] for k in FOES}, "down": [w["down"] for w in s["works"]],
                "calf": s["calf"].pos, "strider": saves.plain(s["strider"])},
               f"{s['cls'].title()}, level {s['level']}")


def load_game():
    """Continues the saved game: a new one with what was kept laid over it. False if it can't be read."""
    s, d = game, slot.read()
    if d is None or d.get("cls") not in CLASSES:
        return False
    new_game(d["cls"])
    s.update({k: d[k] for k in KEPT if k != "inside"}, skills=work.Skills(d["skills"]),
             st=story.State.from_dict(d["story"]))
    s["st"].journal.take_news()
    for k in FOES:
        for b, was in zip(s[k], d["foes"][k]):
            b.update(was)
    for w, down in zip(s["works"], d["down"]):
        w["down"] = down
    s["calf"].place(d["calf"])
    s["calf"].staying = s["calf_state"] != "found"
    s["strider"].update(d["strider"])
    if s["pet"]:
        s["pets"][s["pet"]].staying = False
    set_weather(WEATHERS.index(s["weather"]))
    if d["inside"]:
        go_inside(d["inside"])
    s["pos"], s["yaw"], s["cam_yaw"] = d["pos"], d["yaw"], d["cam_yaw"]
    if s["pet"]:
        s["pets"][s["pet"]].place(s["pos"], s["yaw"])
    say("Welcome back to Thornbury.")
    return True


def stock_yard():
    """The beastkeeper's animals, the lost calf, the grazers and the little flock, for a new game. mode is how
    you're getting about: None (on foot), "swim", "ladder", "mantle", "deck", "dive" or "ride"."""
    s, rng = game, random.Random(12)
    s.update(mode=None, mode_t=0.0, rate=1.0, pet=None, hired=False, calf_state="lost",
             strider={"pos": STRIDER.copy(), "yaw": 250.0, "clip": "idle", "t": 0.0})
    s["pets"] = {}
    for kind, (name, seed, (x, z), _) in PETS.items():
        c = companion.Companion("pets/pet", kind, seed, name, (x, 0.0, z), rig=gpu["pet", kind])
        c.staying, c.yaw = True, rng.uniform(0, 360)
        s["pets"][kind] = c
    s["calf"] = companion.Companion("dinosaurs/dino", "ceratopsian", 1, "the calf",
                                    (CALF[0], height(CALF[0], CALF[2]), CALF[2]), rig=gpu["calf"])
    s["calf"].staying = True
    s["herd"] = [{"rig": gpu["grazer"], "size": size, "home": MEADOW, "roam": 6.0, "shy": 0.0, "wide": 1.7 * size,
                  "pos": MEADOW + (x, 0, z), "yaw": rng.uniform(0, 360), "clip": "eat", "t": rng.uniform(0, 3),
                  "wait": rng.uniform(2, 8), "goal": None, "near": False}
                 for size, x, z in ((1.0, -3.0, -4.0), (0.9, 4.0, 3.0), (0.5, 5.0, -3.0))]
    s["herd"] += [{"rig": gpu["compy"], "size": 1.2, "home": COMPIES, "roam": 4.0, "shy": 6.0, "wide": 0.0,
                   "pos": COMPIES + (rng.uniform(-3, 3), 0, rng.uniform(-3, 3)), "yaw": rng.uniform(0, 360),
                   "clip": "idle", "t": rng.uniform(0, 3), "wait": rng.uniform(1, 4), "goal": None, "near": False}
                  for _ in range(6)]


def voice_cast():
    """Everyone's voice, for talk.Voices: {speaker: (Voice, mood)}. The village folk from CAST; the innkeeper
    and the patrons by their role (procibattle.voices.ROLE_KINDS: a priest sounds older, the innkeeper is a
    woman) and their mood by their personality (a gruff one sounds cross). Each name keeps its own voice."""
    cast = {name: (voices.voice_for(name, kind), mood) for name, (kind, mood) in CAST.items()}
    for p in gpu["patrons"]:
        info = p["info"]
        cast[p["name"]] = (voices.voice_for(p["name"], voices.ROLE_KINDS.get(info["role"])),
                           voices.PERSONALITY_MOODS.get(info.get("personality"), "calm"))
    return cast


def quests():
    """Thornbury's quests for story.Journal: the guard's strongbox and Father Olin's crypt. The game ticks
    their objectives off with journal.notify (see catch_up); the talk starts and finishes them."""
    boss, item = slay_target(), relic()["item"]["name"]
    return [{"id": "strongbox", "title": "The stolen strongbox", "giver": "Guard Hal", "rewards": {"gold": 120},
             "objectives": [{"type": "find", "target": "strongbox", "label": "Recover the strongbox (north-east)"}]},
            {"id": "crypt", "title": "The restless dead", "giver": "Father Olin", "rewards": {"gold": 150},
             "objectives": [{"type": "kill", "target": "boss", "label": f"Lay {boss} to rest"},
                            {"type": "find", "target": "relic", "label": f"Find the {item}"}]},
            {"id": "calf", "title": "The lost calf", "giver": "Sella", "rewards": {"gold": 60},
             "objectives": [{"type": "find", "target": "calf", "label": "Coax the calf out of the western hills"},
                            {"type": "reach", "target": "yard", "label": "Lead her home to Sella's yard"}]}]


def quest(qid):
    """Where a quest stands: available, active, ready (go back to its giver) or done (available on the menu)."""
    return game["st"].journal.state_of(qid) if "st" in game else "available"


def catch_up():
    """Tells the journal what's been done: the strongbox on your back, the boss down, the relic found. Safe
    every frame (an objective already done, or a quest not under way, doesn't move); and since objectives go
    in order, a relic found before the boss falls counts once he does."""
    s, j = game, game["st"].journal
    if s["carrying"]:
        j.notify("find", "strongbox")
    if s["boss_dead"]:
        j.notify("kill", "boss")
    if s["relic"]:
        j.notify("find", "relic")
    if s["calf_state"] != "lost":
        j.notify("find", "calf")
    if s["calf_state"] == "home":
        j.notify("reach", "yard")
    if quest("calf") == "done":
        s["hired"] = True


def say(text):
    game["msg"], game["msg_t"] = text, 4.0


def sound(name, at=None, volume=0.8, pitch=1.0):
    """A sound in the world, from at (quieter and to one side the further off it is), or right here."""
    return procgen.play(name, volume, pitch * random.uniform(0.94, 1.06), at=at, camera=cam, reach=30)


def tread(who):
    """The footsteps of anybody who's walking."""
    treads.step(id(who), who["pos"], f"footstep_{ground_kind(who['pos'])}")


def mouth(speaker):
    """Where a speaker is, for their voice to come from (talk.Voices)."""
    for npc in people():
        if npc["name"] == speaker:
            return {"at": npc["pos"] + (0, 1.5, 0), "camera": cam, "reach": 40.0}
    return None


def loop_sound(slot, name, volume=0.3):
    """Keeps one looping sound per slot (the air, the weather), fading the old one out."""
    old = sounds.pop(slot, None)
    if old is not None:
        old.fade(0.0, 1.5)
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

def push_out(p, radius, pond=True):
    """p moved out of the walls, trees and rocks; and out of the pond, for those who don't swim."""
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
        if not pond and x == POND[0] and z == POND[2]:
            continue
        dx, dz = p[0] - x, p[2] - z
        d = math.hypot(dx, dz)
        if 1e-6 < d < r + radius:
            p[0] += dx / d * (r + radius - d)
            p[2] += dz / d * (r + radius - d)
    p[0] = min(max(p[0], -112), 112)
    p[2] = min(max(p[2], -112), 112)
    return p


def walk_outside(p, v, radius, pond=True):
    """p moved by v, kept out of walls and on the ground (and out of the pond, unless told otherwise)."""
    p = push_out(p + v, radius, pond)
    p[1] = height(p[0], p[2])
    return p


def deep(p, depth=SWIM_DEPTH):
    """The pond's level where it's deeper than depth at p, else None (somewhere to stand)."""
    if game["inside"] or math.hypot(p[0] - POND[0], p[2] - POND[2]) > 12:
        return None
    return POND_LEVEL if height(p[0], p[2]) < POND_LEVEL - depth else None


def follow_step(p, v):
    """How your companion gets about: the ground and the pond outside, the walkable floor indoors."""
    if game["inside"]:
        return walk_inside(p, v, gpu["crypt_nav"] if game["inside"] == "crypt" else None)
    return walk_outside(p, v, 0.25, pond=False)


def walk_inside(p, v, grid=None):
    """p moved by v over a walkable floor (the tavern's, or the crypt's): sliding along what blocks it, and
    stopped by the crypt's locked doors."""
    grid = grid or gpu["room_nav"]
    for d in (v, (v[0], 0, 0), (0, 0, v[2])):
        q = p + d
        n = grid.node_at(q[0], p[1], q[2])
        if n is not None and abs(grid.node_y[n] - p[1]) <= 0.4 and not (grid is gpu["crypt_nav"] and barred(q)):
            q[1] = grid.node_y[n]
            return q
    return p


def barred(q):
    """Whether q is in the doorway of a crypt door still locked."""
    return any(lk["what"] == "door" and key not in game["keys"] and flat(np.array(lk["pos"]) - q) < 1.1
               for key, lk in game["crypt_locks"].items())


def walk(b, v):
    """A foe moved by v where it is."""
    if game["inside"] == "crypt":
        return walk_inside(b["pos"], v, gpu["crypt_nav"])
    return walk_outside(b["pos"], v, 0.4)


def clear_line(a, b):
    """Whether a straight walk from a to b stays on the crypt's floor."""
    grid, n = gpu["crypt_nav"], max(1, int(flat(b - a) / 0.4))
    for k in range(1, n):
        q = a + (b - a) * k / n
        if grid.node_at(q[0], a[1], q[2]) is None or barred(q):
            return False
    return True


def crypt_field():
    """Steps from your map cell to every open cell of the crypt (2 m cells, so it's quick): the way foes
    find you round corners. Refreshed when you move to another cell."""
    rows, ox, oz, cell = gpu["crypt_map"]
    here = (int((game["pos"][0] - ox) // cell), int((game["pos"][2] - oz) // cell))
    if game["field"] and game["field"][0] == here:
        return game["field"][1]
    dist, todo = {here: 0}, [here]
    for x, z in todo:
        for nx, nz in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
            if (nx, nz) in dist or not (0 <= nz < len(rows) and 0 <= nx < len(rows[nz])) or rows[nz][nx] == "#":
                continue
            if barred(np.array([ox + (nx + 0.5) * cell, 0.0, oz + (nz + 0.5) * cell])):
                continue
            dist[(nx, nz)] = dist[(x, z)] + 1
            todo.append((nx, nz))
    game["field"] = (here, dist)
    return dist


def toward(b, goal):
    """Which way a foe heads for goal: straight there if it can, else to the next cell nearer you."""
    if game["inside"] != "crypt" or clear_line(b["pos"], goal):
        return goal - b["pos"]
    rows, ox, oz, cell = gpu["crypt_map"]
    dist = crypt_field()
    x, z = int((b["pos"][0] - ox) // cell), int((b["pos"][2] - oz) // cell)
    best = min(((nx, nz) for nx, nz in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1), (x, z)) if (nx, nz) in dist),
               key=lambda c: dist[c], default=None)
    if best is None:
        return goal - b["pos"]
    return np.array([ox + (best[0] + 0.5) * cell, b["pos"][1], oz + (best[1] + 0.5) * cell]) - b["pos"]


def heading(v):
    return math.degrees(math.atan2(v[0], v[2]))


def turn_toward(a, b, step):
    d = (b - a + 180) % 360 - 180
    return a + max(-step, min(step, d))


def flat(v):
    return float(math.hypot(v[0], v[2]))


def people():
    return {None: game["npcs"], "tavern": gpu["patrons"], "crypt": []}[game["inside"]]


def foes():
    """The foes where you are: the bandits and wolves outside, the crypt's dead below, nobody in the tavern."""
    return {None: game["bandits"] + game["wolves"], "tavern": [], "crypt": game["crypt_foes"]}[game["inside"]]


def nearest_npc():
    near = [(flat(n["pos"] - game["pos"]), n) for n in people()]
    if not near:
        return None
    d, npc = min(near, key=lambda n: n[0])
    return npc if d < (2.4 if game["inside"] else 3.2) else None


def ground_kind(p):
    if game["inside"]:
        return "wood" if game["inside"] == "tavern" else "stone"
    d = math.hypot(p[0], p[2])
    return "stone" if d < 15 else "gravel" if clearing(p[0], p[2]) < -2 and d > 48 else "grass"


def go_inside(place):
    """Through the tavern's door or down the crypt's steps (place "tavern" or "crypt"), or back out (None)."""
    s = game
    was = s["inside"]
    for b in foes():  # whoever was after you gives up at the door
        if b["state"] in ("chase", "attack"):
            b["state"] = "home"
    s["inside"], s["talking"], s["shop"], s["attack"] = place, None, False, None
    s["box"].close()
    if place == "tavern":
        sound("door_creak", volume=0.7)
        x, _, z, _ = gpu["room_spots"]["door"]
        n = gpu["room_nav"].nearest(x, 0.0, z)
        s["pos"], s["yaw"], s["cam_yaw"] = np.array(gpu["room_nav"].centre(n)), 180.0, 0.0
        loop_sound("air", "amb_tavern", 0.35)
        loop_sound("weather", None)
        switch_music("tavern")
        say(f"{gpu['tavern_name']}. Warm, loud, and smelling of stew.")
    elif place == "crypt":
        sound("gate_rattle", volume=0.7)
        s["pos"], s["yaw"], s["cam_yaw"], s["field"] = gpu["crypt_stairs"].copy(), 180.0, 0.0, None
        loop_sound("air", "amb_dungeon", 0.4)
        loop_sound("weather", None)
        switch_music("dungeon")
        say("Cold air, old bones, and something moving in the dark.")
    else:
        sound("door_creak", volume=0.7)
        out = CRYPT_MOUTH if was == "crypt" else TAVERN_DOOR + (0, 0, 1.5)
        s["pos"], s["yaw"], s["cam_yaw"] = out.copy(), 0.0, 0.0
        s["pos"][1] = height(out[0], out[2])
        set_weather(WEATHERS.index(s["weather"]))
        switch_music("village")
    if s["pet"]:                                     # your companion comes in and out with you
        s["pets"][s["pet"]].place(s["pos"], s["yaw"])


def switch_music(mood):
    old = gpu.get("music")
    if old is not None:
        old.stop()
    gpu["music"] = procgen.Music(mood, 1, volume=0.35)


def strike(foe, damage):
    """A blow (the hero's, or a dog's bite) lands on a bandit, a wolf, a raptor or one of the crypt's foes."""
    s = game
    foe["hp"] -= damage
    foe["hit"], foe["state"] = 0.25, "chase"
    sound("sword_hit", foe["pos"], 0.9)
    rumble.play("strike")
    decals = gpu["crypt_decals"] if s["inside"] == "crypt" else gpu["puddles"]
    bleeds = foe["rig"].model.meta.get("kit") != "creatures" or foe["rig"].model.meta.get("asset") != "undead"
    if bleeds:
        decals.add("blood_splat", foe["pos"][0], foe["pos"][2], foe["pos"][1] + 0.05, size=random.uniform(0.6, 1.0))
    if "voice" in foe["rig"].model.meta:
        voice(foe, "hurt" if foe["hp"] > 0 else "die")
    if "enc" in foe:
        s["awake"].add(foe["enc"])  # its friends hear it
    if foe["hp"] > 0:
        return
    foe["state"], foe["t"] = "dead", 0.0
    s["kills"] += 1
    if bleeds:
        decals.add("blood_pool", foe["pos"][0], foe["pos"][2], foe["pos"][1] + 0.05)
    if "enc" in foe:
        fallen(foe)
    elif foe["kind"] in BEASTS:
        say(BEASTS[foe["kind"]][1])
    else:
        sound("death_cry", foe["pos"])
        CUPS.add("bandits")
        loot = random.randint(8, 18)
        s["gold"] += loot
        sound("coin", volume=0.6)
        say(f"The bandit falls. You find {loot} gold.")


def fallen(foe):
    """A crypt foe falls: what it drops, the key it carried, and whether that was the boss."""
    s = game
    got = take(foe["drops"]) if foe["drops"] else []
    if foe["carries"]:
        key = next(k for k in gpu["crypt_plan"]["keys"] if k["id"] == foe["carries"])
        s["keys"].add(key["id"])
        sound("pickup")
        got.append(f"the {key['name']}")
    if foe["boss"]:
        s["boss_dead"] = True
        CUPS.unlock("boss")
        rumble.play("explosion", 0.8)
        sound("quest_complete")
        say(f"{slay_target()} is laid to rest." + (f" You take {', '.join(got)}." if got else ""))
    else:
        say(f"The {foe['name'].lower()} falls." + (f" You take {', '.join(got)}." if got else ""))


def take(contents):
    """Gold and items found (loot or a foe's drops) into your purse and bag: names of what you got."""
    s, got = game, []
    if contents["gold"]:
        s["gold"] += contents["gold"]
        sound("coin", volume=0.6)
        got.append(f"{contents['gold']} gold")
    for item in contents["items"]:
        if item["variant"] == "health_potion":
            s["potions"] += 1
        elif item["category"] == "consumable":  # food: eaten on the spot
            s["hp"] = min(s["max_hp"], s["hp"] + item["stats"].get("amount", 10))
        else:
            s["finds"].append(item)
        got.append(item["name"])
    return got


def slay_target():
    return next(o for o in gpu["crypt_plan"]["objectives"] if o["kind"] == "slay")["target"]


def relic():
    return next(o for o in gpu["crypt_plan"]["objectives"] if o["kind"] == "retrieve")


def voice(foe, what):
    name, pitch = foe["rig"].model.meta["voice"][what]
    sound(name, foe["pos"], 0.9, pitch)


def wake_crypt():
    """The crypt's encounters wake as placed: when you walk into their room (trigger "enter"), come near
    ("near"), or one of them is struck; and any foe sees you close by."""
    s = game
    for e in gpu["crypt_plan"]["encounters"]:
        if e["id"] in s["awake"]:
            continue
        t, (x, _, z) = e["trigger"], s["pos"]
        if t["kind"] == "enter":
            x0, z0, x1, z1 = t["rect"]
            hit = x0 - 0.5 <= x <= x1 + 0.5 and z0 - 0.5 <= z <= z1 + 0.5
        else:
            hit = flat(np.array(t["pos"]) - s["pos"]) < t["radius"]
        if hit:
            s["awake"].add(e["id"])
            say(f"{slay_target()} stirs!" if e["kind"] == "boss" else "Something moves in the dark!")
    for b in s["crypt_foes"]:
        if b["state"] == "idle" and (b["enc"] in s["awake"] or flat(s["pos"] - b["pos"]) < b["sight"]):
            s["awake"].add(b["enc"])
            b["state"] = "chase"
            if "voice" in b["rig"].model.meta:
                voice(b, "alert")


def step_foes(dt):
    s = game
    crypt = s["inside"] == "crypt"
    if crypt:
        wake_crypt()
    for b in foes():
        b["t"] += dt
        b["hit"] = max(0.0, b["hit"] - dt)
        b["cool"] -= dt
        if b["state"] == "dead":
            continue
        to = s["pos"] - b["pos"]
        d = flat(to)
        tread(b)
        if b["state"] == "idle" and not crypt and d < b["sight"]:
            b["state"] = "chase"
            if b["kind"] in BEASTS:
                voice(b, "alert")
                say(BEASTS[b["kind"]][0])
            else:
                sound("grunt", b["pos"])
                say("Bandits!")
        if b["state"] == "idle" and b.get("patrol"):  # walk the beat between its two ends
            end = np.array(b["patrol"][int(b["t"] / 9) % 2], float) + (b["home"] - b["patrol"][0]) * 0.3
            v = end - b["pos"]
            if flat(v) > 0.6:
                b["pos"] = walk(b, scene.normalize(v * (1, 0, 1)) * 1.4 * dt)
                b["yaw"] = turn_toward(b["yaw"], heading(v), 240 * dt)
        if b["state"] == "chase" and flat(b["pos"] - b["home"]) > (60 if crypt else 32):
            b["state"] = "home"
        if b["state"] == "home":
            v = b["home"] - b["pos"]
            if flat(v) < 1.0 or b.get("homing", 0.0) > 10:  # back, or stuck on the way
                b["state"], b["homing"] = "idle", 0.0
                if not crypt:
                    b["hp"] = max(b["hp"], b["max_hp"])
            else:
                b["pos"] = walk(b, scene.normalize(v * (1, 0, 1)) * 3.5 * dt)
                b["yaw"], b["homing"] = heading(v), b.get("homing", 0.0) + dt
        elif b["state"] == "chase":
            way = toward(b, s["pos"])
            b["yaw"] = turn_toward(b["yaw"], heading(way), 540 * dt)
            if d > 1.7:
                b["pos"] = walk(b, way * (1, 0, 1) / max(flat(way), 1e-6) * b["speed"] * dt)
            elif b["cool"] <= 0:
                b["state"], b["t"], b["struck"] = "attack", 0.0, False
                if b["kind"] in BEASTS:
                    voice(b, "attack")
                else:
                    sound("sword_swing", b["pos"], 0.6)
        elif b["state"] == "attack":
            length = b["rig"].clip_length("attack")
            if b["t"] > length * 0.5 and not b["struck"]:
                b["struck"] = True
                if d < b["reach"] and abs(to[1]) < 1.9:      # out of reach up the lookout
                    dmg = b["dmg"]
                    if s["ward"].up:  # the ward takes it on the side the blow came from
                        dmg = bubbles.strike(s["ward"], scene.translate(*s["pos"]), dmg, b["pos"] + (0, 1.0, 0))
                        rumble.play("block")
                    if dmg > 0:
                        s["hp"] -= dmg
                        s["hurt"] = 0.3
                        sound("hurt", volume=0.7)
                        rumble.play("hurt")
            if b["t"] >= length:
                b["state"], b["cool"] = "chase", 0.8


# --------------------------------------------------------------------------- beasts, water and the lookout

def set_mode(mode):
    game["mode"], game["mode_t"] = mode, 0.0
    if mode == "ride":
        CUPS.unlock("ride")


def splash(at):
    for k in range(3):
        sound("footstep_water", at, 0.9, 0.6 + 0.15 * k)


def step_animals(dt):
    """Your companion, the calf, the yard's other animals, the grazers and the little flock."""
    s = game
    fighting = [b for b in foes() if b["state"] in ("chase", "attack")]
    for kind, c in s["pets"].items():
        mine = kind == s["pet"]
        if not mine and s["inside"]:
            continue
        up = s["mode"] in ("ladder", "mantle", "deck", "dive")       # it waits for you at the foot of the tower
        lead = np.array([LADDER[0], 0.0, LADDER[2]]) if mine and up else s["pos"]
        for event, what in c.step(dt, lead, follow_step, fighting if mine else (), lambda p: deep(p, 0.4)):
            if event == "bite":
                strike(what, c.damage)
            else:
                sound(what[0], c.pos, 0.7, what[1])
    if s["inside"]:
        return
    calf = s["calf"]
    for _, what in calf.step(dt, s["pos"], lambda p, v: walk_outside(p, v, 0.6)):
        sound(what[0], calf.pos, 0.7, what[1])
    if s["calf_state"] == "found" and flat(calf.pos - YARD) < 9:
        s["calf_state"], calf.staying = "home", True
        sound(*calf.sounds["alert"][:1], calf.pos, 0.8, calf.sounds["alert"][1])
        say("The calf trots into the yard as if she'd never left.")
    for b in s["herd"]:
        step_grazer(b, dt)


def step_grazer(b, dt):
    """One of the wild herd: eats, ambles about its patch, and (the little ones) scatters when you come near."""
    s = game
    b["t"] += dt * b.get("rate", 1.0)
    b["wait"] -= dt
    away = b["pos"] - s["pos"]
    d = flat(away)
    if b["wide"] and d < 7 and not b["near"]:
        name, pitch = b["rig"].model.meta["voice"]["alert"]
        sound(name, b["pos"], 0.6, pitch)
    b["near"] = d < (9 if b["near"] else 7)
    speed = 0.0
    if d < b["shy"]:
        b["goal"], speed = b["pos"] + away / max(d, 1e-3) * 5.0, 6.5
        if b["clip"] != "run":
            name, pitch = b["rig"].model.meta["voice"]["alert"]
            sound(name, b["pos"], 0.4, pitch)
    elif b["goal"] is None and b["wait"] <= 0:
        a = random.uniform(0, math.tau)
        b["goal"] = b["home"] + np.array([math.cos(a), 0, math.sin(a)]) * random.uniform(0, b["roam"])
    if b["goal"] is not None:
        v = b["goal"] - b["pos"]
        speed = speed or (1.2 if b["wide"] else 1.6)
        b["pos"] = walk_outside(b["pos"], v / max(flat(v), 1e-3) * (1, 0, 1) * min(speed * dt, flat(v)), 0.3)
        b["yaw"] = turn_toward(b["yaw"], heading(v), (60 if b["wide"] else 500) * dt)
        b["wait"] -= dt
        if flat(v) < 0.4 or b["wait"] < -14:
            b["goal"], b["wait"] = None, random.uniform(4, 12)
    clip = "run" if speed > 4 else "walk" if speed else ("eat" if int(b["t"] / 6) % 3 else "idle")
    pace = b["rig"].model.meta["run_speed" if clip == "run" else "walk_speed"] * b["size"]
    b["rate"] = max(0.7, min(2.4, speed / pace)) if speed else 1.0
    b["clip"] = clip


def keep_off(p):
    """p kept out of the big grazers."""
    for b in game["herd"]:
        v = p - b["pos"]
        d, wide = flat(v), b["wide"] + 0.4
        if b["wide"] and 1e-6 < d < wide:
            p[0] += v[0] / d * (wide - d)
            p[2] += v[2] / d * (wide - d)
    return p


def on_the_lookout(dt, ahead, direction):
    """Up the ladder, over the edge, about on the deck and down in a dive. ahead: the stick, forward (1) to
    back (-1); direction: which way it points in the world, or None."""
    s = game
    s["mode_t"] += dt
    s["moving"], s["rate"] = 0.0, 1.0
    if s["mode"] == "ladder":
        s["yaw"] = 270.0
        s["rate"] = 2.2 if abs(ahead) > 0.2 else 1.0
        s["climbing"] = 0 if abs(ahead) <= 0.2 else 1 if ahead > 0 else -1
        s["pos"] = LADDER + (0.0, s["pos"][1] + CLIMB * dt * s["climbing"], 0.0)
        s["step_t"] -= dt * abs(s["climbing"])
        if s["step_t"] <= 0:
            s["step_t"] = 0.4
            sound("footstep_wood", volume=0.3)
        if s["pos"][1] > DECK - 1.95:
            s["pos"] = LOOKOUT + (1.3, DECK, 0.0)
            set_mode("mantle")
        elif s["pos"][1] < 0.0:
            s["pos"][1] = height(s["pos"][0], s["pos"][2])
            set_mode(None)
    elif s["mode"] == "mantle":
        if s["mode_t"] >= character(s["cls"]).clip_length("mantle"):
            s["pos"] = LOOKOUT + (0.75, DECK, 0.0)
            set_mode("deck")
    elif s["mode"] == "deck":
        if direction is not None:
            off = s["pos"] + direction * 2.0 * dt - LOOKOUT
            s["pos"] = LOOKOUT + (max(-0.75, min(0.75, off[0])), DECK, max(-0.75, min(0.75, off[2])))
            s["yaw"], s["moving"] = turn_toward(s["yaw"], heading(direction), 600 * dt), 2.0
    elif s["mode_t"] >= DIVE_TIME:                       # the dive ends in the water
        s["pos"] = np.array([LOOKOUT[0] - 6.2, POND_LEVEL, LOOKOUT[2]])
        set_mode("swim")
        splash(s["pos"])
        say("Cold!")


def hero_pose():
    """(clip, time, matrix or None) for how you're getting about: the matrix when it isn't just where you are."""
    s, t = game, game["mode_t"]
    if s["mode"] == "ladder":
        clip = {1: "ladder_up", -1: "ladder_down", 0: "ladder_idle"}[s.get("climbing", 0)]
        return clip, s["clip_t"], None
    if s["mode"] == "mantle":
        return "mantle", t, None
    if s["mode"] == "dive":       # the clip springs out and tips over; the rest of the way down is falling
        u = min(1.0, t / DIVE_TIME)
        fall = max(0.0, (u - 0.45) / 0.55)
        at = s["pos"] + (-3.0 * fall, -4.7 * fall * fall, 0.0)
        return "dive", u * character(s["cls"]).clip_length("dive") * 0.999, procgen.yaw_matrix(*at, s["yaw"])
    if s["mode"] == "swim":
        return ("swim" if s["moving"] else "tread"), s["clip_t"], None
    if s["mode"] == "ride":       # in the saddle, moving with the strider's back
        rig, st = gpu["strider"], s["strider"]
        seat = rig.model.meta["sockets"]["rider"]
        back = rig.matrices(rig.frame(st["clip"], st["t"]))[seat["part"]]
        return ("ride_fast" if s["moving"] > 5 else "ride"), s["clip_t"], \
            procgen.yaw_matrix(*s["pos"], s["yaw"]) @ back @ scene.translate(*seat["pos"])
    return None


def near_beasts():
    """What TALK does out here with the beasts, the ladder and the deck: (what, which), or None."""
    s = game
    if s["mode"] == "ride":
        return ("dismount", None)
    if s["mode"] == "deck":
        return ("dive", None) if s["pos"][0] < LOOKOUT[0] else ("climb_down", None)
    if s["mode"] is not None:
        return None
    if s["calf_state"] == "lost" and flat(s["calf"].pos - s["pos"]) < 3.4:
        return ("calf", None)
    if flat(s["strider"]["pos"] - s["pos"]) < 2.4:
        return ("ride", None)
    if flat(LADDER - s["pos"]) < 1.5:
        return ("climb", None)
    return None


def near_pet():
    """Your companion, when you're both standing still beside each other."""
    s = game
    c = s["pets"].get(s["pet"])
    if c is None or s["moving"] or c.speed or s["mode"] not in (None, "deck"):
        return None
    return ("pat", None) if flat(c.pos - s["pos"]) < c.follow + 0.9 else None


def handle(what):
    """TALK on a beast, the ladder or the deck's edge."""
    s, st = game, game["strider"]
    if what == "pat":
        c = s["pets"][s["pet"]]
        for _, (name, pitch) in c.pat():
            sound(name, c.pos, 0.8, pitch)
        s["yaw"] = heading(c.pos - s["pos"])
        say(f"You make a fuss of {c.name}.")
    elif what == "calf":
        s["calf_state"], s["calf"].staying = "found", False
        for _, (name, pitch) in s["calf"].pat():
            sound(name, s["calf"].pos, 0.8, pitch)
        say("She sniffs your hand, and decides she's yours. Lead her home.")
    elif what == "ride":
        if not s["hired"]:
            say(f"Sella hires the strider out for {STRIDER_COST} gold. Ask her.")
            return
        s["pos"], s["yaw"] = st["pos"].copy(), st["yaw"]
        set_mode("ride")
        sound("grunt", st["pos"], 0.5, 1.4)
    elif what == "dismount":
        dismount()
    elif what == "climb":
        s["pos"], s["climbing"] = LADDER.copy(), 0
        set_mode("ladder")
    elif what == "climb_down":
        s["pos"], s["climbing"] = LADDER + (0.0, DECK - 2.0, 0.0), 0
        set_mode("ladder")
    elif what == "dive":
        s["pos"], s["yaw"] = LOOKOUT + (-1.25, DECK, 0.0), 270.0
        set_mode("dive")


def dismount():
    """Off the strider, to its left; it waits where you leave it."""
    s = game
    a = math.radians(s["yaw"])
    s["strider"].update(pos=s["pos"].copy(), yaw=s["yaw"], clip="idle")
    set_mode(None)
    s["pos"] = walk_outside(s["pos"], np.array([math.cos(a), 0.0, -math.sin(a)]) * 1.3, 0.45, pond=False)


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
    dx, dy = ctl.look(look)
    s["cam_yaw"] -= dx / pad.scale * 0.35 + (("e" in keys) - ("q" in keys)) * 100 * dt
    if s["inside"] == "tavern":  # the tavern is seen through its missing front wall
        s["cam_yaw"] = max(-40.0, min(40.0, s["cam_yaw"]))
    s["cam_pitch"] = max(5.0, min(60.0, s["cam_pitch"] + dy / pad.scale * 0.25))
    mx, my = move.value
    mx += ("d" in keys) - ("a" in keys)
    my += ("s" in keys) - ("w" in keys)
    push = min(1.0, math.hypot(mx, my))
    talking = s["talking"] is not None or s["bag"]
    walking = push > 0.1 and s["attack"] is None and not talking
    direction = None
    if walking:
        s["job"] = None                                   # walking off stops work
        yc = math.radians(s["cam_yaw"])
        fwd, right = np.array([-math.sin(yc), 0, -math.cos(yc)]), np.array([math.cos(yc), 0, -math.sin(yc)])
        direction = scene.normalize(fwd * -my + right * mx)
    s["rate"] = 1.0
    if s["mode"] in ("ladder", "mantle", "deck", "dive"):
        on_the_lookout(dt, -my if walking else 0.0, direction)
    elif walking:
        speed = {None: 6.5, "tavern": 3.2, "crypt": 5.0}[s["inside"]] if push > 0.75 else 2.6
        riding, swimming = s["mode"] == "ride", s["mode"] == "swim"
        speed = (11.0 if push > 0.75 else 4.0) if riding else 2.2 if swimming else speed
        v = direction * speed * push * dt
        if s["inside"]:
            s["pos"] = walk_inside(s["pos"], v, gpu["crypt_nav"] if s["inside"] == "crypt" else None)
        else:
            s["pos"] = keep_off(walk_outside(s["pos"], v, 0.8 if riding else 0.45, pond=riding))
        s["yaw"] = turn_toward(s["yaw"], heading(direction), (260 if riding else 600) * dt)
        s["moving"] = speed * push
        s["rate"] = 1.7 if swimming else 1.0
        s["step_t"] -= dt * (0.7 if swimming else min(speed, 7.0) / 2.6)
        if s["step_t"] <= 0:
            s["step_t"] = 0.5
            wet = swimming or (not s["inside"] and s["pos"][1] < POND_LEVEL)
            sound("footstep_water" if wet else f"footstep_{ground_kind(s['pos'])}", volume=0.35)
    else:
        s["moving"] = 0.0
    if s["mode"] in (None, "swim") and not s["inside"]:   # out of your depth, or back in it
        level = deep(s["pos"])
        if (level is not None) != (s["mode"] == "swim"):
            set_mode("swim" if level is not None else None)
        s["pos"][1] = height(s["pos"][0], s["pos"][2]) if level is None else level
    s["clip_t"] = s.get("clip_t", 0.0) + dt * s["rate"]
    if s["mode"] == "ride":
        st = s["strider"]
        clip = "run" if s["moving"] > 5 else "walk" if s["moving"] else "idle"
        pace = gpu["strider"].model.meta["run_speed" if clip == "run" else "walk_speed"]
        st.update(pos=s["pos"], yaw=s["yaw"], clip=clip)
        st["t"] += dt * (max(0.8, min(2.4, s["moving"] / pace)) if s["moving"] else 1.0)
    else:
        s["strider"]["t"] += dt
    # the ward
    ward = s["ward"]
    if (ward_btn.pressed or ctl.tap(2, "r")) and not talking and s["inside"] != "tavern" and not ward.cast():
        say("The ward is up" if ward.up else f"The ward returns in {ward.cooldown_left:.0f} s")
    ward.step(dt)
    bubbles.step(dt)
    bubbles.react(ward, scene.translate(*s["pos"]), gpu["fx"])
    # attacking
    rig = character(s["cls"])
    swing = attack_btn.pressed or ctl.down(1) or "space" in keys or "space" in tapped
    if swing and s["mode"] == "ride" and not talking:
        dismount()                                       # you fight on foot
    if swing and s["attack"] is None and not talking and s["inside"] != "tavern" and s["mode"] is None:
        s["attack"], s["struck"] = 0.0, False
        sound("sword_swing", volume=0.6)
        close = [(flat(b["pos"] - s["pos"]), b) for b in foes() if b["hp"] > 0]
        d, b = min(close, key=lambda c: c[0], default=(9.0, None))
        if d < 3.0:  # swing at the nearest foe in reach, whichever way you were facing
            s["yaw"] = heading(b["pos"] - s["pos"])
    if s["attack"] is not None:
        length = rig.clip_length("attack")
        s["attack"] += dt * length / s["swing"]  # the swing plays out in the class's swing time
        if s["attack"] > length * 0.45 and not s["struck"]:
            s["struck"] = True
            for b in foes():
                v = b["pos"] - s["pos"]
                angle = abs((heading(v) - s["yaw"] + 180) % 360 - 180)
                if b["hp"] > 0 and flat(v) < 2.6 and angle < 75:
                    strike(b, s["dmg"] + 4 * (s["level"] - 1))
        if s["attack"] >= length:
            s["attack"] = None
    step_foes(dt)
    step_animals(dt)
    # villagers: Tam strolls and Wren skips about; everyone faces you when you're near
    for npc in people():
        npc["t"] += dt
        tread(npc)
        v = s["pos"] - npc["pos"]
        if npc["kind"] in STROLL and flat(v) > 4:
            clip, turn, pace = STROLL[npc["kind"]]
            a = npc["t"] * turn
            goal = npc["home"] + (math.cos(a) * 7, 0, math.sin(a) * 4)
            w = goal - npc["pos"]
            if flat(w) > 0.1:
                npc["pos"] = push_out(npc["pos"] + w / flat(w) * min(flat(w), pace * dt), 0.4)
                npc["yaw"], npc["clip"] = heading(w), clip
        elif flat(v) < 6 and npc["kind"] != "patron":
            npc["yaw"] = turn_toward(npc["yaw"], heading(v), 200 * dt)
            if npc["kind"] in STROLL:
                npc["clip"] = "idle"
    # doors and steps, the strongbox, the crypt's loot, then talking
    s["near"] = None
    door = np.array(gpu["room_spots"]["door"][:3])
    if s["inside"] == "tavern" and flat(door - s["pos"]) < 1.4:
        s["near"] = "out"
    elif s["inside"] == "crypt":
        s["near"] = near_in_crypt()
    elif not s["inside"] and s["mode"] is not None:
        s["near"] = near_beasts()
    elif not s["inside"] and flat(TAVERN_DOOR - s["pos"]) < 2.2:
        s["near"] = "in"
    elif not s["inside"] and flat(CRYPT_MOUTH - s["pos"]) < 2.2:
        s["near"] = "down"
    elif quest("strongbox") == "active" and not s["carrying"] and not s["inside"] \
            and flat(STRONGBOX - s["pos"]) < 2.2:
        s["near"] = "chest"
    elif not s["inside"] and near_work() is not None:
        s["near"] = ("work", near_work())
    elif not s["inside"] and near_beasts() is not None:
        s["near"] = near_beasts()
    elif nearest_npc() is not None:
        s["near"] = nearest_npc()["name"]
    if s["near"] is None:
        s["near"] = near_pet()
    step_work(dt)
    if (talk_btn.pressed or ctl.tap(3, "f")) and s["near"] and s["talking"] is None:
        if s["near"][0] == "work":
            start_work(s["near"][1])
        elif s["near"] == "chest":
            s["st"].apply("give:strongbox")
            sound("pickup")
            say("You heave the strongbox onto your back.")
        elif s["near"] in ("in", "out", "down"):
            go_inside({"in": "tavern", "down": "crypt", "out": None}[s["near"]])
        elif s["near"][0] in BEAST_WORDS:
            handle(s["near"][0])
        elif isinstance(s["near"], tuple):
            use(s["near"])
        else:
            speak(nearest_npc())
    CUPS.best("gold", s["gold"])
    s["carrying"] = s["st"].items.get("strongbox", 0) > 0  # the talk takes it from you
    catch_up()
    if "i" in tapped:
        s["bag"] = not s["bag"]
    if "j" in tapped:
        s["journal"] = not s["journal"]
    if "escape" in tapped:
        s["bag"] = s["journal"] = s["shop"] = False
    if s["hp"] <= 0:
        prizes.death(brought_in, risen)


def risen():
    # bought back with a nickel (andopy_gui.prizes): up again, where you fell
    game["hp"] = game["max_hp"]


def brought_in():
    # you wake up at the chapel, a little poorer
    s = game
    lost = s["gold"] // 2
    sound("death_cry")
    rumble.play("fail")
    if s["inside"]:
        go_inside(None)
    if s["mode"] == "ride":
        dismount()
    set_mode(None)
    s.update(hp=s["max_hp"] // 2, gold=s["gold"] - lost, pos=np.array([2.0, 0.0, 14.0]), attack=None)
    say(f"You wake in the chapel. Father Olin found you, but {lost} gold didn't make it.")
    for b in s["bandits"] + s["wolves"] + s["crypt_foes"]:
        if b["state"] != "dead":
            b["state"] = "home"
    s["awake"].clear()


def near_in_crypt():
    """What's at hand in the crypt: the steps up, a locked door, loot not yet opened, the relic."""
    s, plan = game, gpu["crypt_plan"]
    if flat(gpu["crypt_stairs"] - s["pos"]) < 1.6:
        return "out"
    for key, lk in s["crypt_locks"].items():
        if lk["what"] == "door" and key not in s["keys"] and flat(np.array(lk["pos"]) - s["pos"]) < 2.2:
            return ("door", key)
    goal = relic()
    if not s["relic"] and flat(np.array(goal["pos"]) - s["pos"]) < 1.8:
        return ("relic", None)
    spots = [(flat(np.array(l["pos"]) - s["pos"]), l["id"]) for l in plan["loot"] if l["id"] not in s["opened"]]
    d, k = min(spots, default=(9.0, None))
    return ("loot", k) if d < 1.8 else None


def use(what):
    """TALK on something in the crypt: open loot (if its key is in hand), pick up the relic, try a door."""
    s, (kind, k) = game, what
    if kind == "door":
        name = next(key["name"] for key in gpu["crypt_plan"]["keys"] if key["id"] == k)
        sound("gate_rattle", volume=0.6)
        say(f"Locked fast. Somewhere down here is the {name}.")
    elif kind == "relic":
        s["relic"] = True
        CUPS.unlock("relic")
        sound("discovery")
        say(f"You lift the {relic()['item']['name']}. Father Olin will want this.")
    else:
        loot = next(lt for lt in gpu["crypt_plan"]["loot"] if lt["id"] == k)
        if loot["locked"] and loot["key"] not in s["keys"]:
            sound("ui_error", volume=0.5)
            say(f"The {loot['kind']} is locked.")
            return
        s["opened"].add(k)
        sound("chest_open")
        got = take(loot["contents"])
        say(f"In the {loot['kind']}: {', '.join(got)}." if got else f"The {loot['kind']} holds only dust.")


# --------------------------------------------------------------------------- work: the quarry and the herbs

def work_stages(src):
    return ("whole", "cracked", "rubble") if work.SOURCES[src]["kind"] == "rock" else ("whole", "rubble")


def work_model(src, stage):
    """The work kit's model of a rock or herb patch at a stage (rubble: mined out, or picked)."""
    key = ("work", src, stage)
    if key not in gpu:
        asset, variant = work.world_asset(src)
        params = {"stage": stage} if asset == "work/rock" else {"picked": stage == "rubble"}
        gpu[key] = procgen.Static(procgen.build(asset, variant, seed=1, **params))
    return gpu[key]


def near_work():
    """The index of the rock or herb patch within reach that isn't worked out, or None."""
    best, bd = None, 2.4
    for k, w in enumerate(game["works"]):
        d = flat(w["pos"] - game["pos"])
        if w["down"] <= 0 and d < bd:
            best, bd = k, d
    return best


def start_work(k):
    """TALK by a rock or patch: starts mining or picking it, a stroke every STROKE seconds."""
    s, w = game, game["works"][k]
    src = work.SOURCES[w["source"]]
    if src["tool"] == "pickaxe" and not s["pickaxe"]:
        sound("ui_error", volume=0.5)
        say(f"You need a pickaxe. Bram the smith sells them ({PICKAXE_COST} gold).")
        return
    if s["skills"].level(src["skill"]) < src["level"]:
        say(f"You need {work.label(src['skill'])} level {src['level']}.")
        return
    act = work.activity(w["source"])
    s["job"] = {"k": k, "n": work.hits(w["source"], s["skills"]), "done": 0, "t": 0.0, "clip": act["clip"],
                "sound": act["sound"], "end": act["done"]}
    s["yaw"] = heading(w["pos"] - s["pos"])


def step_work(dt):
    """The job's strokes, then what it gives; worked-out rocks and patches come back in time."""
    s = game
    for w in s["works"]:
        w["down"] = max(0.0, w["down"] - dt)
    job = s["job"]
    if job is None:
        return
    job["t"] += dt
    if job["t"] < STROKE:
        return
    job["t"] = 0.0
    job["done"] += 1
    w = s["works"][job["k"]]
    sound(job["sound"], at=w["pos"], volume=0.6)
    rumble.play("tap")
    if job["done"] < job["n"]:
        return
    s["job"] = None
    src = work.SOURCES[w["source"]]
    before = s["skills"].level(src["skill"])
    got = work.gather(w["source"], s["skills"], random.Random(hash((job["k"], s["t"]))), src["tool"])
    for name, n in got.items():
        s["pack"][name] = s["pack"].get(name, 0) + n
    w["down"] = src["regrow"]
    if job["end"]:
        sound(job["end"], at=w["pos"], volume=0.7)
    say(("You mine " if src["kind"] == "rock" else "You pick ")
        + ", ".join(f"{n} {work.label(name).lower()}" for name, n in got.items()) + ".")
    after = s["skills"].level(src["skill"])
    CUPS.best("work", after)
    if after > before:
        sound("skill_up", volume=0.8)
        say(f"{work.label(src['skill'])} is now level {after}!")


def sell(kinds, who):
    """Sells everything in the pack of these resource kinds; returns the gold."""
    s = game
    worth = sum(work.RESOURCES[k]["value"] * n for k, n in s["pack"].items() if work.RESOURCES[k]["kind"] in kinds)
    if worth:
        for k in [k for k in s["pack"] if work.RESOURCES[k]["kind"] in kinds]:
            del s["pack"][k]
        s["gold"] += worth
        sound("coin", volume=0.7)
        say(f"{who} pays {worth} gold.")
    return worth


def worth_of(kinds):
    return sum(work.RESOURCES[k]["value"] * n for k, n in game["pack"].items() if work.RESOURCES[k]["kind"] in kinds)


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


def talk_for(npc):
    """The talk for someone: a script of the guard's, the priest's, the merchant's or the smith's; the
    innkeeper's generated tree (rpg.npc) as a story talk; a patron's gossip, or a villager's small talk."""
    if npc["name"] in game["talks"]:
        return game["talks"][npc["name"]]
    if npc["kind"] == "innkeeper":
        nodes = {}
        for nid, node in npc["info"]["tree"].items():
            opts = [dict({"text": o["text"], "next": o.get("next")},
                         **({"do": ["shop"]} if o.get("action") == "open_shop" else {})) for o in node["options"]]
            nodes[nid] = dict({"text": node["text"]}, **({"options": opts} if opts else {}))
        return {"id": "innkeeper", "speaker": npc["name"], "start": "start", "nodes": nodes}
    lines = npc["info"]["lines"]["rumours"] + npc["info"]["lines"]["idle"] if npc.get("info") else \
        CHATTER.get(npc["kind"], SMALL_TALK)
    return {"id": npc["name"], "speaker": npc["name"], "start": "start", "nodes": {"start": {"text": list(lines)}}}


def speak(npc):
    """Opens the talk box on someone's talk (a story.Conversation over the game's story.State)."""
    s = game
    s["talking"], s["shop"] = npc["name"], False
    s["st"].gold = s["gold"]
    s["box"].open(story.Conversation(talk_for(npc), s["st"], seed=random.randrange(10 ** 6)))
    s["gold"] = s["st"].gold


def todo(qid):
    """What a quest wants next: its first objective not yet done, or going back to whoever gave it."""
    q = game["st"].journal.quests[qid]
    left = [o["label"] for o, p in zip(q["objectives"], q["progress"]) if p < o.get("count", 1)]
    return left[0] if left else f"Return to {q['giver']}"


def say_more(text):
    """Adds to what was just said this frame, or says it."""
    if game["msg_t"] >= 4.0 and game["msg"]:
        game["msg"] += " " + text
    else:
        say(text)


def talk_box(f, dt):
    """The talk box (andopy_gui.talk.Dialogue), what the talk hands the game (the shop, the priest's healing)
    and the journal's news (quests started, objectives done, quests ready and complete)."""
    s, st, box = game, game["st"], game["box"]
    st.gold = s["gold"]  # the talk spends and rewards gold: State's, kept in step with the game's
    box.draw(f, dt, tapped)
    s["gold"] = st.gold
    for e in box.take_events():
        if e == "shop":
            box.close()
            s["shop"] = True
        elif e == "event:heal":
            s["hp"] = s["max_hp"]
            sound("coin", volume=0.6)
            sound("heal")
            say("You feel whole again.")
    if s["talking"] and not box.open_now and not s["shop"]:
        s["talking"] = None
    for kind, qid, detail in talk.news(st.journal):
        if kind == "started":
            sound("page_turn", volume=0.6)
            say(f"Quest: {detail}. {todo(qid)}.")
        elif kind == "objective":
            say_more(f"Done: {detail}.")
        elif kind == "ready":
            say_more(f"{todo(qid)}.")
        elif kind == "done":
            sound("quest_complete")
            CUPS.unlock("quest")
            CUPS.add("quests")
            say(f"Quest complete: {detail}. +{st.journal.quests[qid]['rewards']['gold']} gold.")


def adopt(kind):
    """Takes one of Sella's animals along (None: nobody); whoever was with you goes back to the yard."""
    s = game
    if s["pet"]:
        old, (x, z) = s["pets"][s["pet"]], PETS[s["pet"]][2]
        old.place((x, 0.0, z))
        old.staying = True
    s["pet"] = kind
    if kind:
        c = s["pets"][kind]
        CUPS.unlock("pet")
        c.staying = False
        for _, (name, pitch) in c.pat():
            sound(name, c.pos, 0.8, pitch)


def shop(f):
    """Trading with whoever handed you their shop from the talk: Mira's potions and buying, Bram's edge,
    pickaxe and buying, Sella's animals, or the innkeeper's kitchen."""
    s = game
    npc = next(n for n in people() if n["name"] == s["talking"])
    imgui.set_next_window_pos((f.width / 2, f.height - 20), imgui.Cond_.always, (0.5, 1.0))
    imgui.set_next_window_size((min(f.width - 40, 560), 0))
    imgui.begin(npc["name"], None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_resize
                | imgui.WindowFlags_.no_move | imgui.WindowFlags_.always_auto_resize)
    kind = npc["kind"]
    imgui.text(f"You have {s['gold']} gold.")
    if kind == "merchant":
        if imgui.button("Buy a health potion (15)", (-1, 40)) and pay(15, "You buy a potion."):
            s["potions"] += 1
        worth = sum(item["value"] for item in s["finds"]) // 2
        if s["finds"] and imgui.button(f"Sell what you found ({len(s['finds'])} things, {worth} gold)", (-1, 40)):
            s["gold"] += worth
            s["finds"] = []
            sound("coin", volume=0.7)
            say(f"Mira counts out {worth} gold, and asks no questions.")
        herbs = worth_of(("herb",))
        if herbs and imgui.button(f"Sell your herbs ({herbs} gold)", (-1, 40)):
            sell(("herb",), "Mira")
        red = s["pack"].get("redleaf", 0)
        if red >= POTION_HERBS and imgui.button(f"Brew a potion from {POTION_HERBS} redleaf (5)", (-1, 40)) \
                and pay(5, "Mira brews you a potion from your redleaf."):
            s["pack"]["redleaf"] = red - POTION_HERBS
            s["potions"] += 1
    elif kind == "blacksmith":
        cost = 40 * s["level"]
        imgui.text(f"Sharpened {s['level'] - 1} times.")
        if imgui.button(f"Sharpen my weapon ({cost})", (-1, 40)) and pay(cost, "Your weapon gleams: +4 damage."):
            s["level"] += 1
            CUPS.best("edge", s["level"] - 1)
            sound("sword_hit", volume=0.5)
        if not s["pickaxe"] and imgui.button(f"Buy a pickaxe ({PICKAXE_COST})", (-1, 40)) \
                and pay(PICKAXE_COST, "Bram hands you a pickaxe. The quarry's west."):
            s["pickaxe"] = True
        dug = worth_of(("ore", "fuel", "stone"))
        if dug and imgui.button(f"Sell your ore, coal and stone ({dug} gold)", (-1, 40)):
            sell(("ore", "fuel", "stone"), "Bram")
    elif npc["name"].startswith("Sella"):
        for k, (name, _, _, about) in PETS.items():
            if k == s["pet"]:
                imgui.text(f"{name} is with you.")
            elif imgui.button(f"{name}, {k.split('_')[0]}: {about} ({PET_COST} gold)", (-1, 40)) \
                    and pay(PET_COST, f"{name} looks you over, and falls in at your heel."):
                adopt(k)
        if s["pet"] and imgui.button(f"Leave {PETS[s['pet']][0]} here for now", (-1, 36)):
            adopt(None)
        if s["hired"]:
            imgui.text("The strider is yours to ride: he's by the barn.")
        elif imgui.button(f"Hire the strider ({STRIDER_COST} gold)", (-1, 40)) \
                and pay(STRIDER_COST, "Sella hands you the reins. The strider's by the barn."):
            s["hired"] = True
    elif kind == "innkeeper":
        for item in npc["info"]["shop"][:5]:
            heal = item["stats"].get("amount", 0)
            if imgui.button(f"{item['name']}: {item['price']} gold, heals {heal}", (-1, 36)):
                if pay(item["price"], f"You eat the {item['name'].lower()}. +{heal} health."):
                    s["hp"] = min(s["max_hp"], s["hp"] + heal)
    if imgui.button("That's all", (-1, 36)):
        s["talking"], s["shop"] = None, False
    imgui.end()


def bag(f):
    s = game
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.begin("Bag", None, imgui.WindowFlags_.always_auto_resize | imgui.WindowFlags_.no_collapse)
    rows = [(s["cls"], f"{s['cls'].title()}'s weapon, sharpened {s['level'] - 1} times"),
            ("gold", f"{s['gold']} gold"), ("potion", f"{s['potions']} health potions")]
    if s["carrying"]:
        rows.append(("chest", "Thornbury's strongbox"))
    if s["relic"]:
        rows.append(("relic", relic()["item"]["name"]))
    for key in gpu["crypt_plan"]["keys"]:
        if key["id"] in s["keys"]:
            rows.append(("key", key["name"]))
    if s["finds"]:
        worth = sum(item["value"] for item in s["finds"])
        rows.append(("treasure", f"{len(s['finds'])} find{'s' * (len(s['finds']) > 1)}, worth {worth} gold: "
                     + ", ".join(item["name"] for item in s["finds"][:3]) + (" ..." if len(s["finds"]) > 3 else "")))
    if s["pickaxe"]:
        rows.append(("pickaxe", "A pickaxe"))
    if s["pack"]:
        rows.append(("ore", ", ".join(f"{n} {work.label(k).lower()}" for k, n in sorted(s["pack"].items()) if n)))
    for icon, label in rows:
        tex = gpu["icons"][icon].texture
        imgui.image(tex.id, (64 * pad.scale, 64 * pad.scale), (0, 1), (1, 0))
        imgui.same_line()
        imgui.text(label)
    for skill in ("mining", "herbalism"):
        imgui.text(f"{work.label(skill)} {s['skills'].level(skill)}")
        imgui.same_line(120 * pad.scale)
        imgui.progress_bar(s["skills"].progress(skill), (-1, 0), f"{s['skills'].xp[skill]} xp")
    if imgui.button("Drink a potion", (-1, 40)) and s["potions"] > 0 and s["hp"] < s["max_hp"]:
        s["potions"] -= 1
        s["hp"] = min(s["max_hp"], s["hp"] + 50)
        sound("potion_drink")
    if imgui.button("Close", (-1, 36)):
        s["bag"] = False
    imgui.end()


# --------------------------------------------------------------------------- drawing

def texel(place):
    """The texel-splat look for place (None: the village, "tavern" or "crypt"), made the first time it's
    seen with the menu's look; None for the smooth look."""
    size = LOOK_SIZES[game["look"]]
    if not size:
        return None
    looks = gpu.setdefault("looks", {})
    if gpu.get("look_key") != (size, game["blocky"]):     # the menu changed the look: start again
        for lk in looks.values():
            lk.delete()
        looks.clear()
        gpu["look_key"] = (size, game["blocky"])
    if place not in looks:
        blocky = 3 if game["blocky"] else 0
        if place == "tavern":
            lk = tx.Look(size, far=30.0, blocky=blocky)
            lk.add(gpu["room"])
        elif place == "crypt":
            lk = tx.Look(size, far=40.0, blocky=blocky)
            lk.add(gpu["crypt"])
        else:                   # the hills, the village square, its houses and the forest; the sky is the game's
            lk = tx.Look(size, far=110.0, blocky=blocky)
            hills = lk.add(gpu["terrain"].ground)
            lk.add(gpu["ground"], texture=gpu["ground_tex"], same_as=hills)
            lk.add(gpu["village"])
            lk.add(gpu["forest"])
        looks[place] = lk
    lk = looks[place]
    marks = {"crypt": "crypt_decals", "tavern": None}.get(place, "puddles")
    if marks:
        lk.decals(gpu[marks])
    return lk


def characters(lk, r, draw):
    """draw(r) draws the people and creatures: blocky when the menu says so."""
    blocky = lk.pixelated() if lk else None
    if blocky:
        with blocky as br:
            draw(br)
    else:
        draw(r)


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


def draw_animals(r):
    """The beasts out of doors: the yard's, the calf, the strider and the wild ones near enough to see."""
    s = game
    if "pets" not in s:                      # behind the menu, before a game has begun
        return
    for c in [*s["pets"].values(), s["calf"]]:
        if flat(c.pos - s["pos"]) < 70:
            c.draw(r)
    st = s["strider"]
    gpu["strider"].draw(r, procgen.yaw_matrix(*st["pos"], st["yaw"]), clip=st["clip"], time=st["t"])
    for b in s["herd"]:
        if flat(b["pos"] - s["pos"]) < 80:
            b["rig"].draw(r, procgen.yaw_matrix(*b["pos"], b["yaw"], b["size"]), clip=b["clip"], time=b["t"])


def draw_pet(r):
    """Your companion indoors."""
    if game.get("pet"):
        game["pets"][game["pet"]].draw(r)


def draw_hero(r, hero):
    cls, pos, yaw, clip, t, carrying = hero[:6]
    m = hero[6] if len(hero) > 6 and hero[6] is not None else procgen.yaw_matrix(*pos, yaw)
    stowed = ("hand_r/", "hand_l/", "arm_l/") if clip in MOVES[:7] else ()    # both hands free to swim and climb
    character(cls).draw(r, m, clip=clip, time=t, hide=stowed)
    if carrying:
        gpu["chest"].draw(r, m @ scene.translate(0, 1.05, -0.35) @ scene.scale(1.6))


def draw_tavern(f, hero):
    r = procgen.renderer()
    L = r.lights
    L.sun_dir, L.sun, L.ambient = (-0.3, -1.0, -0.5), (0.25, 0.22, 0.2), (0.32, 0.26, 0.2)
    L.fog, L.fog_near, L.fog_far = (0.08, 0.06, 0.05), 40.0, 90.0
    hx, _, hz, _ = gpu["room_spots"]["hearth"]
    flicker = 1.0 + 0.12 * math.sin(game["time"] * 13) * math.sin(game["time"] * 7.3)
    lamps = [((0.0, 2.6, -1.0), (1.4, 1.0, 0.6), 8.0), ((2.0, 2.4, 2.0), (1.2, 0.9, 0.55), 7.0)]
    L.points = [((hx - 1.0, 0.8, hz), (2.4 * flicker, 1.3 * flicker, 0.5), 8.0)] + lamps
    lk = texel("tavern")
    if lk:   # the probes get the hearth without its flicker: they'd be captured again every frame
        r = lk.frame(cam, f, L, steady=[((hx - 1.0, 0.8, hz), (2.4, 1.3, 0.5), 8.0)] + lamps)
    else:
        scene.clear((0.06, 0.045, 0.035, 1))
        r.begin(cam, f)
        gpu["room"].draw(r)
    characters(lk, r, lambda r: (draw_people(r, gpu["patrons"]), draw_pet(r), draw_hero(r, hero)))
    gpu["hearth_fx"].draw(r)
    r.end()


def draw_foes(r, crowd):
    for b in crowd:
        moving = b["state"] == "idle" and b.get("patrol")
        clip = {"idle": "walk" if moving else "idle", "chase": "run", "home": "walk", "attack": "attack",
                "dead": "die"}[b["state"]]
        tint = (1, 0.5, 0.5, 1) if b["hit"] > 0 else (1, 1, 1, 1)
        b["rig"].draw(r, procgen.yaw_matrix(*b["pos"], b["yaw"], b.get("size", 1.0)), clip=clip, time=b["t"],
                      tint=tint)


def draw_crypt(f, hero):
    """The crypt by torchlight: yours, and the sconces' and candles' nearest you."""
    s, plan = game, gpu["crypt_plan"]
    r = procgen.renderer()
    L = r.lights
    L.sun_dir, L.sun, L.ambient = (-0.2, -1.0, -0.4), (0.1, 0.1, 0.14), (0.16, 0.16, 0.22)
    L.fog, L.fog_near, L.fog_far = (0.02, 0.02, 0.03), 14.0, 36.0
    flicker = 1.0 + 0.1 * math.sin(s["time"] * 12) * math.sin(s["time"] * 5.3)
    torch = (s["pos"] + (0, 2.2, 0), (1.9 * flicker, 1.3 * flicker, 0.7), 10.0)
    L.nearest([torch] + gpu["crypt_lights"], s["pos"], 6)
    lk = texel("crypt")
    if lk:   # your torch goes with the probe: it isn't captured again at every step
        r = lk.frame(cam, f, L, steady=gpu["crypt_lights"], lamp=((1.9, 1.3, 0.7), 12.0))
    else:
        scene.clear((0.02, 0.02, 0.03, 1))
        r.begin(cam, f)
        gpu["crypt"].draw(r)
        gpu["crypt_decals"].draw(r)
    for loot in plan["loot"]:  # coffins and urns are in the crypt already; the hoards and caches are chests
        if loot["source"] != "feature" and loot["id"] not in s["opened"]:
            gpu["chest"].draw(r, procgen.yaw_matrix(*loot["pos"], math.degrees(loot["yaw"]), 1.8))
    if not s["relic"]:
        x, y, z = relic()["pos"]
        gpu["relic"].draw(r, procgen.yaw_matrix(x, y + 0.8 + 0.08 * math.sin(s["time"] * 2), z, s["time"] * 50, 1.6))
    characters(lk, r, lambda r: (draw_foes(r, s["crypt_foes"]), draw_pet(r), draw_hero(r, hero)))
    bubbles.draw(r, s["ward"], scene.translate(*s["pos"]))
    gpu["fx"].draw(r)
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
    fires = [(np.array(p) + (0, 0.6, 0), (2.2, 1.3, 0.5), 9.0 * size) for p, size in FIRES]
    L.nearest([(p, (c[0] * flicker, c[1] * flicker, c[2]), rng) for p, c, rng in fires], cam.target, 4)
    lk = texel(None)
    if lk:   # the game's own sky behind the splats; the fires go into the probes without their flicker
        r = lk.frame(cam, f, L, steady=fires, backdrop=sky.draw)
    else:
        scene.clear(sky.clear_colour)
        r.begin(cam, f)
        sky.draw(r)
        gpu["terrain"].draw(r)
        r.draw(gpu["ground"], None, gpu["ground_tex"])
        gpu["village"].draw(r)
        gpu["forest"].draw(r)
        gpu["puddles"].draw(r)
    gpu["pond"].draw(r, s["time"])
    job = s.get("job")
    for spot in s.get("works", ()):     # the quarry and herb patches (none yet behind the menu)
        stage = "rubble" if spot["down"] > 0 else "whole"
        if stage == "whole" and job is not None and s["works"][job["k"]] is spot and job["done"] * 2 >= job["n"] \
                and work.SOURCES[spot["source"]]["kind"] == "rock":
            stage = "cracked"
        work_model(spot["source"], stage).draw(r, procgen.yaw_matrix(*spot["pos"], 0.0))
    if quest("strongbox") != "done" and not s["carrying"]:
        gpu["chest"].draw(r, procgen.yaw_matrix(*STRONGBOX, 200, 2.2))
    characters(lk, r, lambda r: (draw_people(r, s["npcs"]), draw_foes(r, s["bandits"] + s["wolves"]),
                                 draw_animals(r), draw_hero(r, hero)))
    if s["state"] != "menu":
        way.draw(cam, f, L, first=False)
        bubbles.draw(r, s["ward"], scene.translate(*s["pos"]))
    gpu["fx"].draw(r)
    w.draw(r)
    r.end()


def hud(f):
    s = game
    dl = pause.draw_list()
    if s["hurt"] > 0:
        dl.add_rect_filled((0, 0), (f.width, f.height), imgui.color_u32(0.8, 0, 0, s["hurt"]))
    near = s["near"][0] if isinstance(s["near"], tuple) else s["near"]
    talk = {"chest": "TAKE", "in": "ENTER", "down": "DESCEND", "out": "LEAVE", "loot": "OPEN", "relic": "TAKE",
            "door": "LOCKED", **BEAST_WORDS}.get(near, "TALK")
    ward = s["ward"]
    ward_label = "WARD" if ward.ready else ("UP" if ward.up else f"{ward.cooldown_left:.0f}s")
    for btn, label, show in ((attack_btn, "ATTACK", s["inside"] != "tavern" and s["mode"] in (None, "ride")),
                             (talk_btn, talk, near is not None),
                             (ward_btn, ward_label, s["inside"] != "tavern")):
        if show and not ctl.touch and btn is talk_btn:      # no buttons on the screen: say what the right one does
            dl.add_text((f.width / 2 - 70, f.height * 0.8), imgui.color_u32(1, 1, 1, 0.9),
                        f"{ctl.prompt('@talk', 'Right click')}: {label}")
        elif show and ctl.touch:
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
        if quest("strongbox") != "available":
            dl.add_circle_filled((cx + CAMP[0] * k, cy + CAMP[2] * k), 8 * k, imgui.color_u32(1, 0.3, 0.2, 1))
        if quest("crypt") != "available":
            dl.add_circle_filled((cx + CRYPT_MOUTH[0] * k, cy + CRYPT_MOUTH[2] * k), 6 * k,
                                 imgui.color_u32(0.7, 0.5, 1, 1))
        dl.add_circle_filled((cx + YARD[0] * k, cy + YARD[2] * k), 5 * k, imgui.color_u32(1, 0.75, 0.3, 1))
        if s["calf_state"] != "home" and quest("calf") == "active":
            at = s["calf"].pos
            dl.add_circle_filled((cx + at[0] * k, cy + at[2] * k), 6 * k, imgui.color_u32(0.5, 1, 0.5, 1))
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
    if ward.up:
        imgui.text(f"Ward {int(ward.value)}   {ward.left:.0f} s")
    elif not ward.ready:
        imgui.text(f"Ward in {ward.cooldown_left:.0f} s")
    under_way = s["st"].journal.ids("active", "ready")
    for qid in under_way:  # what each quest wants next (the journal, J, has the rest)
        imgui.text(todo(qid))
    if quest("strongbox") == "available":
        imgui.text("Talk to the guard by the well")
    elif not under_way:
        imgui.text("Thornbury is safe")
    place = {None: f"Weather: {s['weather']}", "tavern": gpu["tavern_name"], "crypt": "The old crypt"}
    imgui.text(place[s["inside"]])
    if s["msg_t"] > 0:
        imgui.text(s["msg"])
    if imgui.button("Bag", (90 * pad.scale, 0)):
        s["bag"] = not s["bag"]
    imgui.same_line()
    if imgui.button("Journal", (90 * pad.scale, 0)):
        s["journal"] = not s["journal"]
    imgui.end()


def menu(f):
    s = game
    names = list(CLASSES)
    cls = names[s["choice"]]
    imgui.set_next_window_pos((20, f.height / 2), imgui.Cond_.always, (0, 0.5))
    imgui.set_next_window_size((min(360.0, f.width * (0.45 if f.width > f.height else 0.9)), 0))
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
    imgui.text("Voices:")
    for k, mode in enumerate(VOICES):
        imgui.same_line()
        if imgui.radio_button(f"{mode}##v{k}", s["voices"] == k):
            s["voices"] = k
    controls.option(ctl)
    CUPS.menu(36)
    _, s["look"] = imgui.combo("look", s["look"], LOOKS)
    if s["look"]:
        _, s["blocky"] = imgui.checkbox("blocky people and beasts", s["blocky"])
    pick = saves.menu(slot, "Begin")
    if pick:
        sound("ui_confirm", volume=0.6)
        if pick == "new" or not load_game():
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
    s = game
    free = (s["state"] != "menu" and s.get("talking") is None and not s.get("shop") and not s.get("bag")
            and not s.get("journal") and not s["box"].open_now)
    ctl.update(playing=free and not pause.on)
    gpu["music"].update()
    gpu["fx"].step(dt)
    s = game
    if s["state"] == "menu":  # the chosen hero in the square, the camera drifting round them
        place_camera(np.array([-1.2, 1.1, 6.0]), 20 + math.sin(s["time"] * 0.3) * 25, 8, 4.5)
        draw_world(f, (list(CLASSES)[s["choice"]], (0.0, 0.0, 6.0), 0.0, "idle", s["time"], False))
    else:
        if not pause.step(free):
            step(dt)
            if not s["inside"]:
                way.step(s["pos"])
        if auto.due(dt):
            save_game()
        if s["attack"] is not None:
            clip, t = "attack", s["attack"]
        elif s["job"] is not None:                       # at work: the mining or picking clip
            clip, t = s["job"]["clip"], s["t"]
        else:
            clip, t = ("run" if s["moving"] > 4 else "walk" if s["moving"] else "idle"), s["t"]
        pose = hero_pose()
        clip, t, at = pose or (clip, t, None)
        hero = (s["cls"], s["pos"], s["yaw"], clip, t, s["carrying"], at)
        if s["inside"] == "crypt":
            place_camera(s["pos"] + (0, 1.2, 0), s["cam_yaw"], max(40.0, s["cam_pitch"] + 25), 8.0)
            draw_crypt(f, hero)
        elif s["inside"]:
            place_camera(s["pos"] + (0, 1.2, 0), s["cam_yaw"], 48.0, 6.0)
            gpu["hearth_fx"].step(dt)
            draw_tavern(f, hero)
        else:
            gpu["weather"][s["weather"]].step(dt, cam.position)
            up = {"ride": 2.6, "swim": 1.6 - SWIM_DEPTH}.get(s["mode"], 1.6)      # the camera rides up with you
            if s["mode"] == "dive":              # and follows the dive down to the water
                up -= (DECK - POND_LEVEL) * min(1.0, s["mode_t"] / DIVE_TIME) ** 2
            place_camera(s["pos"] + (0, up, 0), s["cam_yaw"], s["cam_pitch"], 8.0 if s["mode"] == "ride" else 6.5)
            draw_world(f, hero)
    ui.new_frame(f)
    if game["state"] == "menu":
        menu(f)
    else:
        hud(f)
        talk_box(f, 0.0 if pause.on else dt)
        if game["shop"]:
            shop(f)
        if game["journal"]:  # the quests under way and done, objectives ticked off (andopy_gui.talk)
            w = min(320.0, f.width * 0.4)
            talk.journal(game["st"].journal, (f.width - w - 10, min(f.width, f.height) * 0.27 + 20), w, done=True)
        if game["bag"]:
            bag(f)
        if free and pause.window(f) == "leave":
            save_game()
            if s["inside"]:
                go_inside(None)
            s["state"] = "menu"
    ctl.hint(f)
    ui.render()
    ctl.end_frame()  # taps and clicks are for the frame they came in


try:
    gl.run(view, draw)
finally:
    save_game()  # the window closed
