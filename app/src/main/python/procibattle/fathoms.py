"""Submarines and salvage: a sea made from a seed, from a sunny shelf down to a trench, with wrecks to find and strip,
animals to photograph, work to do and bases to dock at. Nothing is drawn here.

    from procibattle import fathoms
    sea = fathoms.Sea(seed=3)                              # docked at Tillet Reach, in the smallest boat
    sea.undock()
    sea.step(1 / 30, throttle=1.0, steer=0.2, rise=-0.5)   # steer: 1 is hard right; rise: -1 is straight down
    sea.ping()                                             # sonar: what's about goes on the chart
    sea.step(1 / 30, work=True)                            # the arms, on whatever sea.reach() says is in reach
    sea.snap()                                             # a photograph of the animal ahead
    if sea.berth():                                        # slow, and close to a dock
        sea.dock()
        sea.sell()
    for e in sea.pop_events():                             # ("took", find), ("log", n), ("creak", metres)...
        ...

Metres and kilograms. y is up and 0 is the surface, so everything has a negative y. A heading is in radians, 0 looks
along +z and more turns toward +x (the left, looking that way). It gets deeper toward +z. A boat's y is its keel's.

Every boat has a depth it was built for. Below that its hull suffers, more the deeper it goes. The motors, the lamps
and the sonar all use the battery, and the air goes with time; a dock or the surface puts both right. Nobody drowns:
a boat in trouble blows its tanks and a tender tows it home, for a fee.

A sea can also be to a plan of your own, with any of PLAN's parts:

    plan = {"wrecks": [{"title": "Old Tin Whistle", "kind": "tug", "at": [-60, -200], "letter": "Gone to lunch."}],
            "boats": ["drayhorse"], "coins": 400}
    fathoms.problems(plan)                                 # what's wrong with it: a list of lines
    sea = fathoms.Sea(3, plan)
"""

import base64
import math
import random
import zlib

import numpy as np

from . import noise

TAU = 2 * math.pi
HALF, CELL = 640.0, 4.0             # the sea is this far each way from the middle; a cell of its floor
N = int(2 * HALF / CELL)
DAY = 900.0                         # seconds of play to a day
CHART = 64                          # the chart is this many squares each way
AFLOAT = -1.6                       # a boat's keel at the surface
DARK = 110.0                        # below this you need lamps to see anything
FEE = 60


class Boat:
    """A kind of submarine: metres a second, the depth it's built for, seconds of battery and air, what it carries."""

    def __init__(self, title, variant, speed, climb, turn, depth, battery, air, hold, bags, arms, radius, price, note):
        self.title, self.variant, self.speed, self.climb, self.turn = title, variant, speed, climb, turn
        self.depth, self.battery, self.air, self.hold, self.bags = depth, battery, air, hold, bags
        self.arms, self.radius, self.price, self.note = arms, radius, price, note


BOATS = {
    "whelk": Boat("Whelk", "bubble", 7.0, 4.5, 0.75, 130, 420, 800, 160, 2, True, 1.6, 0,
                  "Small and round, with a pair of arms. Goes anywhere, slowly."),
    "skipjack": Boat("Skipjack", "glider", 13.0, 6.0, 0.80, 200, 520, 600, 45, 0, False, 2.2, 900,
                     "Fast and thin-skinned, with no arms. For carrying things, and looking at them."),
    "drayhorse": Boat("Drayhorse", "tug", 7.5, 4.0, 0.60, 240, 700, 1000, 700, 8, True, 1.9, 1700,
                      "Three screws and a deck for cargo. Carries four times what the Whelk does."),
    "plummet": Boat("Plummet", "deep_diver", 8.5, 6.5, 0.60, 400, 800, 1300, 320, 4, True, 1.9, 3800,
                    "A thick round hull inside a long one. Built for the trench.")}

GEAR = {                             # what each step up costs, and what it does
    "hull": ("Hull plating", (250, 600, 1400), "Every step takes your boats a quarter deeper."),
    "battery": ("Battery", (180, 420, 900), "Every step makes the charge last a third longer."),
    "lamps": ("Lamps", (150, 350, 800), "Every step lights the water further off."),
    "sonar": ("Sonar", (200, 450, 1000), "Every step hears echoes from further off."),
    "torch": ("Cutting torch", (320,), "Opens what's shut inside a wreck.")}
SONAR = (130.0, 190.0, 260.0, 340.0)
BAG = 30                             # what a lift bag costs


class Thing:
    """A kind of find: how it comes up is "arm" (into the hold), "lift" (it takes a lift bag, and the tender pays for
    it) or "cut" (the torch first, then the hold)."""

    def __init__(self, title, asset, variant, how, kg, value, sort, size=1.0):
        self.title, self.asset, self.variant, self.how = title, asset, variant, how
        self.kg, self.value, self.sort, self.size = kg, value, sort, size


THINGS = {
    "amphora": Thing("Old jar", "coast/wreck", "amphora", "arm", 18, 60, "old", 1.0),
    "lantern": Thing("Ship's lantern", "sail/prop", "lantern", "arm", 8, 45, "old", 1.6),
    "wheel": Thing("Ship's wheel", "sail/prop", "ships_wheel", "arm", 40, 130, "old", 1.0),
    "goblet": Thing("Silver goblet", "items/treasure", "goblet", "arm", 2, 85, "old", 4.0),
    "idol": Thing("Little stone idol", "items/treasure", "idol", "arm", 6, 150, "old", 4.0),
    "case": Thing("Sealed case", "items/diving", "sample_case", "arm", 10, 70, "metal", 2.0),
    "crate": Thing("Machine parts", "items/diving", "twin_tanks", "arm", 30, 65, "metal", 1.8),
    "strongbox": Thing("Strongbox", "coast/wreck", "chest", "cut", 45, 380, "old", 1.0),
    "cannon": Thing("Cannon", "coast/wreck", "cannon", "lift", 900, 220, "old", 1.0),
    "anchor": Thing("Anchor", "coast/wreck", "anchor", "lift", 1200, 190, "metal", 1.0),
    "engine": Thing("Engine", "ship/furniture", "engine_block", "lift", 1500, 280, "metal", 1.0),
    "container": Thing("Freight box", "undersea/equipment", "battery", "lift", 4000, 420, "metal", 1.0),
    "pearl": Thing("Pearl clam", "coast/seabed", "clam", "arm", 2, 40, "wild", 1.0),
    "nodule": Thing("Metal nodule", "items/resource", "copper_ore", "arm", 20, 38, "metal", 6.0),
    "spring": Thing("Vent water", "items/diving", "air_tank", "arm", 4, 75, "wild", 1.4),
    "canister": Thing("The Heron's canister", "items/diving", "sample_case", "arm", 3, 0, "log", 2.2),
    "probe": Thing("Lost probe", "undersea/sub", "rov", "arm", 35, 0, "job", 0.7)}
NATURAL = ("pearl", "nodule", "spring")


class Wreck:
    """A kind of wreck: its model, the half-size of its hull across, up and along, how far its model stands up out of
    the mud, and what lies about it."""

    def __init__(self, asset, variant, half, lift, finds):
        self.asset, self.variant, self.half, self.lift, self.finds = asset, variant, half, lift, finds


WRECKS = {
    "yacht": Wreck("boats/boat", "motor_yacht", (2.5, 2.4, 9.0), 1.3,
                   ("goblet", "case", "lantern", "goblet", "anchor")),
    "trawler": Wreck("boats/boat", "fishing", (2.2, 2.6, 6.0), 1.4, ("crate", "lantern", "case", "crate", "engine")),
    "longship": Wreck("norse/boat", "longship", (2.0, 1.6, 9.0), -0.3, ("idol", "goblet", "idol", "strongbox")),
    "flying_boat": Wreck("aircraft/plane", "flying_boat", (1.8, 2.6, 8.8), -0.7,
                         ("case", "crate", "case", "crate", "engine", "strongbox")),
    "jar_ship": Wreck("classical/ship", "merchant_ship", (4.6, 2.4, 9.0), 1.4,
                      ("amphora",) * 6 + ("idol", "strongbox")),
    "merchantman": Wreck("sail/ship", "merchantman", (5.4, 4.0, 15.5), 2.6,
                         ("lantern", "wheel", "goblet", "amphora", "cannon", "cannon", "anchor", "strongbox",
                          "strongbox")),
    "tug": Wreck("boats/boat", "tug", (5.0, 4.0, 13.2), 3.0,
                 ("crate", "case", "crate", "engine", "engine", "container", "strongbox")),
    "airship": Wreck("steampunk/airship", "sky_yacht", (3.0, 3.0, 7.0), -0.4,
                     ("wheel", "goblet", "case", "idol", "engine", "strongbox")),
    "ferry": Wreck("boats/boat", "ferry", (7.0, 6.0, 30.0), 4.2,
                   ("case", "goblet", "crate", "lantern", "case", "goblet", "engine", "engine", "container",
                    "container", "strongbox", "strongbox")),
    "brig": Wreck("sail/ship", "brig", (4.8, 3.6, 13.5), 2.0,
                  ("idol", "goblet", "wheel", "goblet", "cannon", "cannon", "cannon", "strongbox", "strongbox")),
    "heron": Wreck("undersea/sub", "deep_diver", (1.7, 3.0, 3.2), -0.3, ("case", "case", "crate", "strongbox"))}

#  name, its kind, how deep, whether one of the Heron's canisters is there (in order) and whether something guards it
SITES = (("Gilded Goose", "yacht", 46, 1, False), ("Hattie Brindle", "trawler", 74, 2, False),
         ("Oldest Oars", "longship", 96, 0, False), ("Dandelion Nine", "flying_boat", 118, 3, False),
         ("The Jar Ship", "jar_ship", 138, 0, False), ("Merry Widgeon", "merchantman", 172, 4, False),
         ("Stubborn Ned", "tug", 200, 0, False), ("Contessa of the Clouds", "airship", 232, 5, False),
         ("Duchess of Larkness", "ferry", 262, 0, True), ("Tamsin's Pride", "brig", 302, 6, True),
         ("Patient Heron", "heron", 372, 7, True))

LOGS = {
    1: ("First canister", "Survey boat Patient Heron, Captain Odalys Fenn writing. We leave a canister at every wreck "
        "we chart, so that whoever comes after can follow. The Goose sits upright, very smug. Next we follow the "
        "slope down to a little trawler. Bram swears he heard singing."),
    2: ("Second canister", "The Hattie Brindle, nets and all. Bram heard it again and this time so did I: one long "
        "note, a long way down. Juniper says it's the hull. Juniper has gone very quiet about it since. There's an "
        "old flying boat deeper along the slope, and we're going there next."),
    3: ("Third canister", "Dandelion Nine. Her crew got off, by the look of the empty raft racks. Good for them. The "
        "singing has a tune. It goes down when we go down. We've stopped pretending that we're only mapping."),
    4: ("Fourth canister", "The Merry Widgeon went down with a hold of toys and two brass bands' worth of trumpets. "
        "Juniper played the first four notes through the hull with a spanner, and something answered with the fifth."),
    5: ("Fifth canister", "An airship, down here! The Contessa must have come down in the storm of the year I was "
        "born. Our battery's poorly. We ought to turn round. We took a vote, and it was three to nothing."),
    6: ("Sixth canister", "Tamsin's Pride, and a very large octopus who thinks it's hers. It hates our lamps. Put them "
        "out, stop everything, and it loses interest. The singing is close enough to feel in your teeth."),
    7: ("Seventh canister", "If you're reading this in the Heron, don't fret: we aren't in her. The battery's gone. "
        "There are lights in the trench, and a dock. Harrow Deep, it says. We're going to walk over in the suits. "
        "Come and find us. Mind the step.")}
HARROW = (
    ("The commander's desk", "Harrow Deep was shut before the Heron ever found it. Whoever left last made the beds and "
     "watered the plants. Under it, in another hand: 'Thank you for the beds. O. Fenn, B. Tully, J. Marsh.'"),
    ("The galley wall", "Pencilled, floor to ceiling: 'Day 9, she sang at breakfast. Day 14, Bram sang back and she "
     "came right up to the glass. Day 31, she has a calf. Day 60, there are eleven of them.'"),
    ("The observation room", "'Day 212. A supply boat found us and is taking us home. We aren't going to say where "
     "we've been, because people would come with nets. If you followed all seven canisters then you're the careful "
     "sort. Sit here and put your lamps out. She'll come. We called her the Grey Lady.'"))


class Species:
    """An animal: its model, how deep it lives, how many go together, how big, how fast, and what a first photograph
    is worth. low: it keeps to the bottom. glow: it makes a light of its own."""

    def __init__(self, title, asset, variant, top, bottom, n, size, speed, pay, low=False, glow=None, groups=2):
        self.title, self.asset, self.variant, self.top, self.bottom = title, asset, variant, top, bottom
        self.n, self.size, self.speed, self.pay = n, size, speed, pay
        self.low, self.glow, self.groups = low, glow, groups


SPECIES = {
    "reef": Species("Painted wrasse", "coast/fish", "reef", 5, 70, 14, 1.6, 0.9, 15, groups=5),
    "clown": Species("Jester fish", "coast/fish", "clownfish", 5, 60, 8, 2.2, 0.5, 15, groups=3),
    "angel": Species("Lantern-tailed angel", "coast/fish", "angelfish", 8, 80, 7, 1.4, 0.5, 20, groups=3),
    "puffer": Species("Grumpy puffer", "coast/fish", "pufferfish", 10, 90, 2, 1.6, 0.4, 30),
    "bream": Species("Silver bream", "coast/fish", "bream", 15, 110, 16, 1.4, 1.2, 15, groups=4),
    "turtle": Species("Old man turtle", "coast/creature", "sea_turtle", 5, 60, 1, 1.3, 0.8, 60),
    "seal": Species("Harbour seal", "coast/creature", "seal", 5, 55, 3, 1.1, 2.4, 45),
    "dolphin": Species("Dolphin", "coast/creature", "dolphin", 5, 60, 5, 1.3, 4.5, 50),
    "ray": Species("Kite ray", "coast/creature", "ray", 25, 130, 2, 1.8, 1.2, 50, low=True),
    "crab": Species("Bookend crab", "coast/creature", "crab", 20, 200, 3, 1.6, 0.2, 25, low=True, groups=3),
    "lobster": Species("Blue lobster", "coast/creature", "lobster", 40, 180, 1, 1.4, 0.1, 40, low=True),
    "starfish": Species("Five-finger star", "coast/creature", "starfish", 10, 120, 5, 1.8, 0.0, 15, low=True),
    "flat": Species("Doormat fish", "coast/fish", "flatfish", 30, 220, 2, 1.8, 0.3, 30, low=True),
    "cod": Species("Whiskered cod", "coast/fish", "cod", 60, 220, 9, 1.5, 1.4, 20, groups=4),
    "tuna": Species("Bluefin", "coast/fish", "tuna", 30, 160, 8, 1.1, 5.0, 40),
    "sword": Species("Needle-nose", "coast/fish", "swordfish", 60, 240, 1, 1.1, 5.5, 80),
    "shark": Species("Slow shark", "coast/creature", "shark", 70, 300, 1, 1.6, 1.8, 90),
    "eel": Species("Ribbon eel", "coast/creature", "eel", 100, 320, 2, 1.8, 0.7, 60, low=True),
    "jelly": Species("Bell jelly", "coast/creature", "jellyfish", 20, 140, 7, 1.2, 0.25, 30, groups=3),
    "glow": Species("Candle jelly", "coast/creature", "jellyfish", 170, 420, 9, 1.0, 0.25, 70, groups=5,
                    glow=(0.35, 0.85, 1.0)),
    "ember": Species("Ember octopus", "coast/creature", "octopus", 210, 420, 1, 1.0, 0.4, 110, low=True,
                     glow=(1.0, 0.45, 0.25)),
    "whale": Species("Humpback", "coast/creature", "whale", 30, 160, 2, 1.6, 2.2, 120, groups=1),
    "lady": Species("The Grey Lady", "coast/creature", "whale", 340, 400, 1, 2.6, 1.6, 500, groups=0,
                    glow=(0.55, 0.70, 0.95))}


class Base:
    """A base on the bottom: the model it is (walkable/seabase), how deep, and what it pays well for. The boxes of its
    modules and its dock are where that model has them."""

    def __init__(self, title, kind, seed, depth, x, pays, dock, boxes, note):
        self.title, self.kind, self.seed, self.depth, self.x = title, kind, seed, depth, x
        self.pays, self.dock, self.boxes, self.note = pays, dock, boxes, note


#  (x, z, across, along, high) of each module, in the model's own space
BASES = {
    "reach": Base("Tillet Reach", "research", 1, 52, 20, {"old": 1.0, "wild": 1.4, "metal": 0.8}, (-29.5, 0.0), (
        (7, 0, 10.6, 10.6, 6.95), (-7, 0, 10.6, 10.6, 3.95), (7, 14, 10.6, 10.6, 3.95), (21, 0, 10.6, 10.6, 3.95),
        (7, -14, 10.6, 10.6, 3.95), (-7, -14, 10.6, 10.6, 3.95), (21, 14, 10.6, 10.6, 3.95),
        (21, -14, 6.6, 6.6, 3.95), (-21, 0, 6.6, 6.6, 3.95), (-7, 14, 6.6, 6.6, 3.95)),
        "Scientists, soup and the only shipyard. They pay well for anything alive."),
    "green": Base("Kelp Green", "colony", 1, 92, -330, {"old": 1.25, "wild": 1.0, "metal": 0.9}, (-36.5, 0.0), (
        (0, 0, 10.6, 10.6, 6.95), (-14, 0, 10.6, 10.6, 3.95), (0, -14, 10.6, 10.6, 3.95), (0, 14, 10.6, 10.6, 3.95),
        (14, 0, 10.6, 10.6, 3.95), (0, -28, 10.6, 10.6, 3.95), (28, 0, 10.6, 10.6, 3.95), (14, -14, 10.6, 10.6, 3.95),
        (0, 28, 10.6, 10.6, 3.95), (-14, -14, 10.6, 10.6, 3.95), (-14, 14, 6.6, 6.6, 3.95), (-28, 0, 6.6, 6.6, 3.95),
        (-14, 28, 6.6, 6.6, 3.95), (-28, -14, 6.6, 6.6, 3.95)),
        "Families, gardens and a museum with too many shelves. They pay well for old things."),
    "pit": Base("Pennywhistle Pit", "mine", 2, 152, 300, {"old": 0.9, "wild": 0.9, "metal": 1.35}, (-22.5, 14.0), (
        (0, 0, 10.6, 10.6, 6.95), (0, 14, 10.6, 10.6, 3.95), (14, 0, 10.6, 10.6, 3.95), (0, -14, 10.6, 10.6, 3.95),
        (-14, 0, 10.6, 10.6, 3.95), (14, -14, 10.6, 10.6, 3.95), (14, 14, 6.6, 6.6, 3.95), (-14, 14, 6.6, 6.6, 3.95)),
        "Miners, noise and very strong tea. They pay well for metal."),
    "harrow": Base("Harrow Deep", "derelict", 1, 425, -160, {}, (-29.5, 7.0), (
        (-7, -7, 10.6, 10.6, 6.95), (-21, -7, 10.6, 10.6, 3.95), (7, -7, 10.6, 10.6, 3.95),
        (-7, -21, 10.6, 10.6, 3.95), (-7, 7, 10.6, 10.6, 3.95), (7, 7, 10.6, 10.6, 3.95), (21, -7, 10.6, 10.6, 3.95),
        (7, -21, 6.6, 6.6, 3.95), (-21, 7, 6.6, 6.6, 3.95), (-7, 21, 6.6, 6.6, 3.95)),
        "Nobody has answered from here in thirty years.")}
LIVE = ("reach", "green", "pit")
STAND = 1.4                          # a base's floor inside, above the ground
BERTH = 1.1                          # and its dock's middle, above that floor
OUT = -math.pi / 2                   # a boat at a dock looks out to sea: every dock is on the -x side


WORK = ("carry", "photo", "sample", "mend", "survey", "probe")
PLAN = {
    # wrecks: a list of WRECK's, or None for the usual eleven, with the Heron's canisters if story is on (and Harrow
    # Deep, and who sings there). bases: {name: [x, z]} for any that aren't where the seed has them. start: which of
    # LIVE you begin at. boats: the first is the one you're in. gear: how many steps of each of GEAR are fitted. hour: of the
    # day. work: what sorts of job there are. shop: whether anything's for sale
    "wrecks": None, "story": True, "bases": {}, "start": "reach", "boats": ["whelk"], "gear": {}, "bags": 2,
    "coins": 250, "hour": 8.0, "work": list(WORK), "shop": True}
WRECK = {
    # at: [x, z], metres from the middle, deeper toward +z. guard: a big octopus lives there. known: it's on the chart
    # already. letter: what's written in a canister lying there, if there's one
    "title": "Wreck", "kind": "trawler", "at": [0, 0], "guard": False, "known": False, "letter": ""}
SHORE = 90.0                         # how near the edge of the sea a wreck or a base can be
BERTHS, HULKS = 90.0, 44.0           # the room a base takes, and a wreck
MOST_WRECKS = 16


def problems(plan):
    """What's wrong with a plan: a list of lines, empty if nothing is."""
    plan, out = dict(PLAN, **plan), []
    if plan["start"] not in LIVE:
        out.append(f"start should be one of {LIVE}")
    if not plan["boats"] or set(plan["boats"]) - set(BOATS):
        out.append(f"boats should be some of {tuple(BOATS)}")
    gear = plan["gear"]
    if set(gear) - set(GEAR) or any(not 0 <= gear.get(k, 0) <= len(g[1]) for k, g in GEAR.items()):
        out.append("gear should be steps of " + ", ".join(f"{k} (0 to {len(g[1])})" for k, g in GEAR.items()))
    for key, lo, hi in (("coins", 0, 10 ** 6), ("hour", 0, 24), ("bags", 0, 8)):
        if not lo <= plan[key] <= hi:
            out.append(f"{key} should be {lo} to {hi}")
    if set(plan["work"]) - set(WORK):
        out.append(f"work should be some of {WORK}")
    spots = []
    for name, at in plan["bases"].items():
        if name not in BASES:
            out.append(f"there's no base {name}: bases should be some of {tuple(BASES)}")
        else:
            spots.append((BASES[name].title, at, BERTHS))
    if plan["wrecks"] is not None:
        wrecks = [dict(WRECK, **w) for w in plan["wrecks"]]
        if len(wrecks) > MOST_WRECKS:
            out.append(f"there should be {MOST_WRECKS} wrecks at the most")
        if len({w["title"] for w in wrecks}) < len(wrecks):
            out.append("each wreck needs a name of its own")
        for w in wrecks:
            if w["kind"] not in WRECKS:
                out.append(f"{w['title']}: kind should be one of {tuple(WRECKS)}")
            spots.append((w["title"], w["at"], HULKS))
    for i, (name, (x, z), room) in enumerate(spots):
        if max(abs(x), abs(z)) > HALF - SHORE:
            out.append(f"{name} is too near the edge: it should be within {HALF - SHORE:.0f} m of the middle each way")
        out += [f"{name} is too near {other}" for other, (a, b), more in spots[:i]
                if math.hypot(x - a, z - b) < room + more]
    return out


def turned(a):
    """An angle as the nearest way round, -pi to pi."""
    return (a + math.pi) % TAU - math.pi


def _smooth(k):
    k = np.clip(k, 0.0, 1.0)
    return k * k * (3 - 2 * k)


class Find:
    """One thing to pick up."""

    def __init__(self, kind, x, y, z, yaw=0.0, site=None, log=0):
        self.kind, self.x, self.y, self.z, self.yaw, self.site, self.log = kind, x, y, z, yaw, site, log
        self.got, self.first = False, (x, z)       # (a lost cargo ends up somewhere else)

    thing = property(lambda self: THINGS[self.kind])


class Site:
    """A wreck where it lies."""

    def __init__(self, n, name, kind, x, y, z, yaw, log, guard):
        self.n, self.name, self.kind, self.x, self.y, self.z, self.yaw = n, name, kind, x, y, z, yaw
        self.log, self.guard = log, guard
        self.known = self.seen = False          # on the chart; and been to
        self.named = False                      # what it is was known from the start
        self.finds = []

    def at(self, across, along):
        """A place given across and along the wreck, in the sea: (x, z)."""
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        return self.x + across * c + along * s, self.z - across * s + along * c

    wreck = property(lambda self: WRECKS[self.kind])
    left = property(lambda self: sum(not f.got for f in self.finds))


class Shoal:
    """Some animals of one kind that keep to a place: where each of them is, is a sum, so they need no stepping."""

    def __init__(self, kind, x, y, z, ring, way, seed):
        self.kind, self.x, self.y, self.z, self.ring, self.way, self.seed = kind, x, y, z, ring, way, seed
        rng = random.Random(seed)
        self.each = [(rng.uniform(0, 0.9 if SPECIES[kind].n > 3 else TAU), rng.uniform(-0.16, 0.16),
                      rng.uniform(-1.4, 1.4), rng.random()) for _ in range(SPECIES[kind].n)]

    species = property(lambda self: SPECIES[self.kind])


class Guard:
    """The big octopus of a wreck. It hates light."""

    REACH, HEARS, SPEED = 42.0, 20.0, 5.2

    def __init__(self, site):
        self.site = site
        self.x, self.z, self.y, self.yaw = *site.home, site.yaw
        self.state, self.t = "home", 0.0        # home, coming, holding, sulking


class Job:
    """Some work from a base's board."""

    def __init__(self, kind, base, pay, text, to="", what="", n=1, spots=(), kg=0):
        self.kind, self.base, self.pay, self.text, self.to, self.what = kind, base, pay, text, to, what
        self.n, self.spots, self.kg, self.done = n, [list(s) for s in spots], kg, 0

    def to_list(self):
        return [self.kind, self.base, self.pay, self.text, self.to, self.what, self.n, self.spots, self.kg, self.done]

    @classmethod
    def from_list(cls, a):
        job = cls(*a[:-1])
        job.done = a[-1]
        return job


class Ground:
    """The floor of the sea: a grid of heights, made from a seed, with level places for the bases and the wrecks."""

    def __init__(self, seed):
        self.seed = seed
        rng = np.random.default_rng(seed * 101 + 7)
        k = np.arange(N) * CELL - HALF
        X, Z = np.meshgrid(k, k)
        big, mid, fine = (np.asarray(noise.fbm(N, rng, period=p, octaves=o)) - 0.5
                          for p, o in ((2, 4), (8, 4), (32, 3)))
        u = (Z + HALF) / (2 * HALF) + 0.20 * big
        deep = np.interp(u, (0.0, 0.10, 0.22, 0.30, 0.42, 0.49, 0.62, 0.70, 0.82, 0.90, 1.0),
                         (22, 40, 58, 90, 106, 150, 178, 236, 300, 392, 442))
        rough = 0.4 + 0.6 * _smooth((deep - 40) / 120)
        ridge = 1 - np.abs(mid) * 4
        self.h = -(deep - 26 * mid * rough - 7 * np.clip(ridge, 0, 1) ** 2 * rough - 5 * fine * rough)
        self.h = np.minimum(self.h, -14.0)
        self.X, self.Z = X, Z

    def at(self, x, z):
        """The floor's height at a place, or at arrays of places."""
        h = self.h
        if isinstance(x, (int, float)):
            u, v = min(max((x + HALF) / CELL, 0.0), N - 1.001), min(max((z + HALF) / CELL, 0.0), N - 1.001)
            i, j = int(u), int(v)
            a, b = u - i, v - j
            return float((h[j, i] * (1 - a) + h[j, i + 1] * a) * (1 - b)
                         + (h[j + 1, i] * (1 - a) + h[j + 1, i + 1] * a) * b)
        u = np.clip((np.asarray(x, float) + HALF) / CELL, 0, N - 1.001)
        v = np.clip((np.asarray(z, float) + HALF) / CELL, 0, N - 1.001)
        i, j = u.astype(int), v.astype(int)
        a, b = u - i, v - j
        return (h[j, i] * (1 - a) + h[j, i + 1] * a) * (1 - b) + (h[j + 1, i] * (1 - a) + h[j + 1, i + 1] * a) * b

    def level(self, x, z, inner, outer):
        """Makes a level place, and says how high it is."""
        y = self.at(x, z)
        k = _smooth((np.hypot(self.X - x, self.Z - z) - inner) / (outer - inner))
        self.h = y + (self.h - y) * k
        return y

    def find(self, rng, depth, taken, x=None, room=60.0):
        """A place about so deep, not too steep and clear of what's taken [(x, z, radius)]."""
        best, most = (0.0, 0.0), 1e9
        for n in range(900):
            px = rng.uniform(-HALF + 90, HALF - 90) if x is None else x + rng.uniform(-90, 90)
            pz = rng.uniform(-HALF + 80, HALF - 80)
            if any(math.hypot(px - a, pz - b) < c + room for a, b, c in taken):
                continue
            y = self.at(px, pz)
            slope = abs(self.at(px + 12, pz) - self.at(px - 12, pz)) + abs(self.at(px, pz + 12) - self.at(px, pz - 12))
            bad = abs(-y - depth) + 0.35 * slope
            if bad < most:
                best, most = (px, pz), bad
                if bad < 3.0:
                    break
        return best if most < 12 or x is None else self.find(rng, depth, taken, None, room)


class Sea:
    """The whole game: the place, your boat, what you've found and who's paying."""

    def __init__(self, seed=1, plan=None):
        """plan: PLAN's parts, those that aren't as usual."""
        self.plan, full = plan, dict(PLAN, **(plan or {}))
        self.seed, self.began, self.coins = seed, full["hour"] / 24 * DAY, full["coins"]
        self.t, self.work, self.shop = self.began, list(full["work"]), full["shop"]
        self.wanted, self.placed = full["wrecks"], full["bases"]
        self.story = bool(full["story"] and self.wanted is None)
        self.letters = dict(LOGS) if self.story else {}     # what's in each canister: (title, words)
        self.ground = Ground(seed)
        self._settle(random.Random(f"fathoms {seed}"))
        self.boats, self.boat = list(full["boats"]), full["boats"][0]
        self.gear = {k: int(full["gear"].get(k, 0)) for k in GEAR}
        self.bags = min(full["bags"], self.kind.bags)
        self.hold, self.photos, self.logs, self.harrow = [], {}, [], []
        self.jobs, self.offers, self.asked = [], {}, 0
        self.chart = np.zeros((CHART, CHART), bool)
        self.known = {"reach", "green", "pit"}
        self.at = self.last = full["start"]                 # the base we're docked at (or ""), and the last one
        self.hull, self.charge, self.air = 1.0, 1.0, 1.0
        self.lamps = True
        self.v = self.vy = self.turn = 0.0
        self.x, self.y, self.z, self.heading = self.moor(self.at)
        self.cool, self.contacts, self.busy, self.job_t = 0.0, [], None, 0.0
        self.blowing, self.warned, self.tally = False, {}, {"found": 0, "lifted": 0, "jobs": 0, "earned": 0, "deep": 0}
        self.events = []
        for b in LIVE:
            self._offer(b)

    # -- the place

    def _settle(self, rng):
        G, taken = self.ground, []
        self.bases = {}
        for name, B in BASES.items():
            if name == "harrow" and not self.story:
                continue
            x, z = self.placed.get(name) or G.find(rng, B.depth, taken, B.x, 120.0)
            taken.append((x, z, 90.0))
            self.bases[name] = [x, 0.0, z]
        spots, near, wrecks = [], self.bases["reach"][0], []
        for w in self.wanted or ():
            w = dict(WRECK, **w)
            log = len(self.letters) + 1 if w["letter"] else 0
            if log:
                self.letters[log] = w["title"], w["letter"]
            wrecks.append((w["title"], w["kind"], 0, log, w["guard"], w["known"]))
            spots.append(tuple(w["at"]))
            taken.append((*w["at"], 44.0))
        for name, kind, depth, log, guard in SITES if self.wanted is None else ():
            about = None
            if log:                                            # the Heron's trail doesn't cross the whole sea each time
                about = max(-HALF + 190, min(HALF - 190, near + rng.choice((-1, 1)) * rng.uniform(120, 260)))
            x, z = G.find(rng, depth, taken, about, 44.0)
            near = x if log else near
            taken.append((x, z, 44.0))
            spots.append((x, z))
            wrecks.append((name, kind, depth, log if self.story else 0, guard, False))
        for name, (x, _, z) in self.bases.items():
            self.bases[name][1] = G.level(x - 8, z, 46.0, 88.0) + STAND
        self.sites = []
        for n, ((x, z), (name, kind, depth, log, guard, known)) in enumerate(zip(spots, wrecks)):
            W = WRECKS[kind]
            y = G.level(x, z, max(W.half) + 7, max(W.half) + 34)
            s = Site(n, name, kind, x, y, z, rng.uniform(0, TAU), log, guard)
            s.known = s.named = known
            self._strew(s, rng)
            self.sites.append(s)
        self.solids = [(x + a, y - STAND, z + b, w / 2 + 0.7, d / 2 + 0.7, h + STAND, 0.0)
                       for name, (x, y, z) in self.bases.items() for a, b, w, d, h in BASES[name].boxes]
        self.solids += [(s.x, s.y, s.z, s.wreck.half[0], s.wreck.half[2], 1.7 * s.wreck.half[1], s.yaw)
                        for s in self.sites]
        clear = lambda x, z, r: all(math.hypot(x - a, z - b) > c + r for a, b, c in taken)  # noqa: E731
        self.vents, tries = [], 0
        while len(self.vents) < 14 and tries < 4000:
            tries += 1
            x, z = rng.uniform(-HALF + 60, HALF - 60), rng.uniform(-100, HALF - 60)
            if G.at(x, z) < -165 and clear(x, z, -10) and all(math.hypot(x - a, z - b) > 16 for a, b in self.vents):
                self.vents.append((x, z))
        self.wild = []
        for kind, top, bottom, n in (("pearl", 15, 112, 46), ("nodule", 140, 345, 60)):
            for _ in range(n * 40):
                if sum(f.kind == kind for f in self.wild) >= n:
                    break
                x, z = rng.uniform(-HALF + 40, HALF - 40), rng.uniform(-HALF + 40, HALF - 40)
                if top < -G.at(x, z) < bottom and clear(x, z, -22):
                    for _ in range(rng.randint(2, 4)):       # they lie a few together
                        a, b = x + rng.uniform(-4, 4), z + rng.uniform(-4, 4)
                        self.wild.append(Find(kind, a, G.at(a, b), b, rng.uniform(0, TAU)))
        for x, z in self.vents:
            a = rng.uniform(0, TAU)
            x, z = x + 5.5 * math.sin(a), z + 5.5 * math.cos(a)
            self.wild.append(Find("spring", x, G.at(x, z), z))
        self.shoals = []
        for kind, S in SPECIES.items():
            for n in range(S.groups):
                for _ in range(300):
                    x, z = rng.uniform(-HALF + 70, HALF - 70), rng.uniform(-HALF + 70, HALF - 70)
                    d = -G.at(x, z)
                    if S.low and S.top < d < S.bottom or not S.low and d > S.top + 8 and d - 40 < S.bottom:
                        break
                y = -d if S.low else -rng.uniform(max(S.top, d - 34), max(S.top + 1, min(S.bottom, d - 5)))
                ring = rng.uniform(4, 9) if S.low else rng.uniform(9, 26) * (1.5 if S.speed > 2 else 0.7)
                self.shoals.append(Shoal(kind, x, y, z, ring, rng.choice((-1, 1)), rng.randrange(1 << 30)))
        for where, kinds in ((self.bases["reach"], ("reef", "clown", "seal")), (self.bases["green"], ("angel", "ray")),
                             (self.bases["pit"], ("cod", "crab"))):       # there's always something by the windows
            for k, kind in enumerate(kinds):
                x, z = where[0] - 40 - 9 * k, where[2] + rng.uniform(-26, 26)
                y = G.at(x, z) + (0 if SPECIES[kind].low else 5 + 2 * k)
                self.shoals.append(Shoal(kind, x, y, z, 6.0 + 2 * k, 1, rng.randrange(1 << 30)))
        x, y, z = self.bases["harrow"] if self.story else (0.0, -400.0, 0.0)
        self.lady = Shoal("lady", x - 10, y + 26, z + 34, 34.0, 1, 5)
        self.guards = [Guard(s) for s in self.sites if s.guard]

    def _strew(self, s, rng):
        """What a wreck has, put round it."""
        W, G = s.wreck, self.ground
        kinds = list(W.finds) + (["canister"] if s.log else [])
        rng.shuffle(kinds)
        a = rng.uniform(0, TAU)
        for n, kind in enumerate(kinds):
            b = a + n * TAU / len(kinds) + rng.uniform(-0.15, 0.15)
            su, cu = math.sin(b), math.cos(b)                # out from the middle to just clear of the hull
            wide, long = W.half[0] + 2.6, W.half[2] + 2.6
            far = 1 / math.sqrt((su / wide) ** 2 + (cu / long) ** 2) + (rng.uniform(0.0, 2.5) if kind != "strongbox"
                                                                        else -0.2)
            x, z = s.at(su * far, cu * far)
            s.finds.append(Find(kind, x, G.at(x, z), z, rng.uniform(0, TAU), s.n, s.log if kind == "canister" else 0))
        far = max(W.half) + 5
        s.home = s.at(far * 0.8, -far * 0.6)
        s.home = (*s.home, G.at(*s.home))

    def moor(self, base):
        """Where a boat lies at a base's dock, and its heading: (x, y, z, heading)."""
        x, y, z = self.bases[base]
        dx, dz = BASES[base].dock
        return x + dx - self.kind.radius * 1.35, y + BERTH - 1.5, z + dz, OUT

    kind = property(lambda self: BOATS[self.boat])
    depth = property(lambda self: max(0.0, AFLOAT - self.y))
    limit = property(lambda self: self.kind.depth * (1 + 0.25 * self.gear["hull"]))
    clock = property(lambda self: self.t % DAY / DAY * 24.0)       # hours
    day = property(lambda self: int(self.t // DAY) + 1)
    trail = property(lambda self: max(self.logs, default=0))       # how far along the Heron's canisters we are

    def sun(self):
        """How bright the day is at the surface, 0.12 (night) to 1."""
        return float(0.12 + 0.88 * _smooth((math.sin((self.clock - 6) / 24 * TAU) + 0.25) / 0.6))

    def weight(self):
        return sum(f.thing.kg for f in self.hold) + sum(j.kg for j in self.jobs)

    def finds(self):
        """Every find still lying there."""
        for s in self.sites:
            for f in s.finds:
                if not f.got:
                    yield f
        for f in self.wild:
            if not f.got:
                yield f

    # -- the animals

    def animals(self, shoal, t=None):
        """Where a shoal's animals are: [(x, y, z, heading)]."""
        t, S, out = self.t if t is None else t, shoal.species, []
        w = S.speed / shoal.ring * shoal.way
        for lag, wide, up, own in shoal.each:
            a = w * t + lag * -shoal.way + own * 0.2
            ring = shoal.ring * (1 + wide)
            x, z = shoal.x + ring * math.sin(a), shoal.z + ring * math.cos(a)
            low = self.ground.at(x, z)
            y = low + 0.05 if S.low else max(low + 1.0, shoal.y + up * min(1.6, S.size)
                                             + 0.5 * math.sin(0.5 * t + 6 * own))
            out.append((x, y, z, a + (math.pi / 2 if shoal.way > 0 else -math.pi / 2)))
        return out

    def about(self):
        """The shoals there are now."""
        return self.shoals + [self.lady] if "singing" in self.warned else self.shoals

    def snap(self):
        """A photograph of what's ahead. Gives its kind, or None if there's nothing in the picture."""
        fx, fz = math.sin(self.heading), math.cos(self.heading)
        best, most = None, 0.0
        for s in self.about():
            S = s.species
            if math.hypot(s.x - self.x, s.z - self.z) > 40 + 2 * s.ring:
                continue
            if self.depth > DARK and not self.lamps and not S.glow:
                continue
            for x, y, z, _ in self.animals(s):
                dx, dy, dz = x - self.x, y - self.y - 1.2, z - self.z
                far = math.sqrt(dx * dx + dy * dy + dz * dz)
                room = 26 + 9 * (S.size > 1.5) + 25 * (s.kind in ("whale", "lady"))
                if far > room or dx * fx + dz * fz < 0.72 * far:
                    continue
                score = (2.0 if s.kind not in self.photos else 1.0) * (1 - 0.6 * far / room)
                if score > most:
                    best, most = s.kind, score
        if best is None:
            self.events.append(("blurred",))
            return None
        first = best not in self.photos
        self.photos[best] = self.photos.get(best, 0) + 1
        pay = SPECIES[best].pay if first else 0
        self._earn(pay)
        self.events.append(("photo", best, first, pay))
        for j in list(self.jobs):
            if j.kind == "photo" and j.what == best:
                self._finish(j)
        return best

    # -- the sonar

    def ping(self):
        """Sends one out. What it finds goes into contacts [(what, x, y, z, how far, when it's heard)]."""
        if self.cool > 0 or self.at or self.charge <= 0:
            return False
        reach = SONAR[self.gear["sonar"]]
        self.cool, self.charge = 3.0, self.charge - 1.5 / self._battery()
        got = []
        for s in self.sites:
            got.append(("wreck", s.x, s.y + 2, s.z, s))
        for name, (x, y, z) in self.bases.items():
            got.append(("base", x, y + 2, z, name))
        for f in self.finds():
            got.append(("find", f.x, f.y, f.z, f))
        for g in self.guards:
            got.append(("guard", g.x, g.y, g.z, g))
        for s in self.about():
            if s.species.size * (3 if s.kind in ("whale", "lady", "shark") else 1) > 2 or s.species.n > 6:
                got.append(("life", s.x, s.y, s.z, s))
        self.contacts = []
        for what, x, y, z, it in got:
            far = math.sqrt((x - self.x) ** 2 + (y - self.y) ** 2 + (z - self.z) ** 2)
            if far > reach * (0.45 if what == "find" else 1.0):
                continue
            self.contacts.append([what, x, y, z, far, self.t + 0.4 + far / 160.0])
            if what == "wreck" and not it.known:
                it.known = True
                self.events.append(("echo", it))
            elif what == "base" and it not in self.known:
                self.known.add(it)
                self.events.append(("base", it))
        self._see(reach * 0.5)
        for j in list(self.jobs):
            if j.kind == "survey":
                for spot in j.spots:
                    if not spot[2] and math.hypot(spot[0] - self.x, spot[1] - self.z) < 30:
                        spot[2] = 1
                        j.done += 1
                        self.events.append(("surveyed", j))
                        if j.done >= len(j.spots):
                            self._finish(j)
                        break
        self.events.append(("ping", len(self.contacts)))
        return True

    def _see(self, far):
        k = 2 * HALF / CHART
        i = (np.arange(CHART) + 0.5) * k - HALF
        self.chart |= np.hypot(i[None, :] - self.x, i[:, None] - self.z) < far

    # -- the arms

    def claw(self):
        """Where the arms get to: a point ahead of the nose, down low."""
        far = self.kind.radius + 1.3
        return self.x + far * math.sin(self.heading), self.y + 0.5, self.z + far * math.cos(self.heading)

    def reach(self):
        """What the arms could get hold of from here: a Find, a Job whose thing wants mending, or None."""
        if not self.kind.arms or self.at:
            return None
        x, y, z = self.claw()
        best, most = None, 3.4
        for f in self.finds():
            if abs(f.x - x) < 4 and abs(f.z - z) < 4:
                far = math.hypot(f.x - x, f.z - z) + 0.6 * max(0.0, abs(f.y - y) - 1.0)
                if far < most:
                    best, most = f, far
        for j in self.jobs:
            if j.kind in ("mend", "probe") and not j.done:
                a, b = j.spots[0][:2]
                far = math.hypot(a - x, b - z) + 0.6 * max(0.0, abs(self.ground.at(a, b) - y) - 2.0) - 1.0
                if far < most:
                    best, most = j, far
        return best

    def refuses(self, it):
        """Why the arms can't do it, or ""."""
        if isinstance(it, Job):
            return "full" if it.kind == "probe" and self.weight() + THINGS["probe"].kg > self.kind.hold else ""
        T = it.thing
        if T.how == "cut" and not self.gear["torch"]:
            return "torch"
        if T.how == "lift" and self.bags < 1:
            return "bags"
        if T.how != "lift" and self.weight() + T.kg > self.kind.hold:
            return "full"
        return ""

    def _work(self, dt, on):
        it = self.reach() if on and abs(self.v) < 2.2 and not self.blowing else None
        if it is None:
            self.busy, self.job_t = None, 0.0
            return
        if it is not self.busy:
            self.busy, self.job_t = it, 0.0
            why = self.refuses(it)
            if why:
                self.events.append(("cannot", why, it))
        if self.refuses(it):
            return
        self.job_t += dt / self.takes(it)
        if self.job_t < 1.0:
            return
        self.busy, self.job_t = None, 0.0
        if isinstance(it, Job):
            it.done = 1
            if it.kind == "mend":
                self._finish(it)
            else:
                it.kg = THINGS["probe"].kg
                self.events.append(("probe", it))
            return
        it.got = True
        T = it.thing
        self.tally["found"] += 1
        if it.kind == "canister":
            self.logs.append(it.log)
            nxt = next((s for s in self.sites if s.log == it.log + 1), None)
            if nxt is not None:
                nxt.known = True
            elif self.story:
                self.known.add("harrow")
            self.events.append(("log", it.log))
        elif T.how == "lift":
            self.bags -= 1
            self.tally["lifted"] += 1
            self._earn(T.value)
            self.events.append(("lifted", it, T.value))
        else:
            self.hold.append(it)
            self.events.append(("took", it))
        if it.site is not None and self.sites[it.site].left == 0:
            self.events.append(("cleared", self.sites[it.site]))

    @staticmethod
    def takes(it):
        """How many seconds the arms need."""
        if isinstance(it, Job):
            return 5.0 if it.kind == "mend" else 3.0
        return {"arm": 1.6, "lift": 3.5, "cut": 5.0}[it.thing.how]

    # -- going about

    def _battery(self):
        return self.kind.battery * (1 + self.gear["battery"] / 3)

    def step(self, dt, throttle=0.0, steer=0.0, rise=0.0, work=False):
        """Time goes by. throttle, steer (1: right) and rise (1: up) are -1 to 1; work: the arms are at it."""
        self.t += dt
        self.cool = max(0.0, self.cool - dt)
        if self.at:
            return
        B = self.kind
        throttle, steer, rise = (max(-1.0, min(1.0, q)) for q in (throttle, steer, rise))
        held = any(g.state == "holding" for g in self.guards)
        if self.charge <= 0:
            throttle = steer = 0.0
        if self.blowing:
            throttle, rise = throttle * 0.4, 1.6
        slow = 0.12 if held else 1.0 - 0.25 * min(1.0, self.weight() / B.hold)
        top = B.speed * slow * (1.0 if throttle >= 0 else 0.5)
        self.v += (throttle * top - self.v) * min(1.0, dt * (0.9 if throttle else 0.55))
        self.vy += (rise * B.climb * (0.2 if held else 1.0) - self.vy) * min(1.0, dt * 1.3)
        self.turn += (-steer * B.turn * (0.3 if held else 1.0) - self.turn) * min(1.0, dt * 3.0)
        self.heading = turned(self.heading + self.turn * dt)
        lift = 0.0
        for x, z in self.vents:                                   # hot water, going up
            if abs(x - self.x) < 9 and abs(z - self.z) < 9:
                far, up = math.hypot(x - self.x, z - self.z), self.y - self.ground.at(x, z)
                if far < 7 and up < 45:
                    lift += 3.0 * (1 - far / 7)
                    if far < 2.6 and up < 24:
                        self._hurt(0.035 * dt, "hot")
        self.x += math.sin(self.heading) * self.v * dt
        self.z += math.cos(self.heading) * self.v * dt
        self.y += (self.vy + lift) * dt
        self._bounds(dt)
        self._drain(dt, throttle, rise)
        self._press(dt)
        self._work(dt, work)
        self._guards(dt, throttle, steer)
        self._look()

    def _bounds(self, dt):
        r = self.kind.radius
        for k in ("x", "z"):
            q = getattr(self, k)
            if abs(q) > HALF - 14:
                setattr(self, k, math.copysign(HALF - 14, q))
                self._warn("edge", 12.0)
        if self.y > AFLOAT:
            self.y, self.vy = AFLOAT, min(0.0, self.vy)
        for sx, sy, sz, w, d, h, yaw in self.solids:
            dx, dz = self.x - sx, self.z - sz
            if abs(dx) > w + d + r or abs(dz) > w + d + r or not sy - 2.4 < self.y < sy + h:
                continue
            c, s = math.cos(yaw), math.sin(yaw)
            a, b = dx * c - dz * s, dx * s + dz * c                # in the box's own space
            over_a, over_b = w + r - abs(a), d + r - abs(b)
            if over_a <= 0 or over_b <= 0:
                continue
            top = sy + h - self.y
            if top < min(over_a, over_b) and self.vy <= 0.1:       # onto its roof
                self.y, self.vy = sy + h, 0.0
                continue
            if over_a < over_b:
                a += math.copysign(over_a, a)
            else:
                b += math.copysign(over_b, b)
            self.x, self.z = sx + a * c + b * s, sz - a * s + b * c
            if abs(self.v) > 1.5:
                self._bump(abs(self.v))
            self.v *= 1 - min(1.0, 6 * dt)
        low = max(self.ground.at(self.x, self.z), self.ground.at(self.x + 1.5 * math.sin(self.heading),
                                                                 self.z + 1.5 * math.cos(self.heading))) + 0.15
        if self.y < low:
            hit = (low - self.y) / max(dt, 1e-6)
            self.y = low
            if hit > 3.4:
                self._bump(hit)
                self.v *= 0.6
            self.vy = max(self.vy, 0.0)

    def _bump(self, speed):
        if self._warn("knock", 1.2, None):
            self.events.append(("bump", speed))
            self._hurt(max(0.0, speed - 3.0) * 0.009, "bump")

    def _hurt(self, much, why):
        self.hull -= much
        self._warn(why, 6.0)
        if self.hull <= 0:
            self.rescue("hull")

    def _warn(self, what, gap, event=""):
        """Says something is so, but not over and over."""
        if self.t < self.warned.get(what, -1e9) + gap:
            return False
        self.warned[what] = self.t
        if event is not None:
            self.events.append((event or what,))
        return True

    def _drain(self, dt, throttle, rise):
        if self.y > AFLOAT - 0.6:
            if self.air < 1 or self.charge < 1:
                self.air, self.charge = min(1.0, self.air + dt / 5), min(1.0, self.charge + dt / 25)
            if self.blowing and self._warn("surfaced", 30.0):
                self.blowing = False
            return
        use = 0.12 + 0.75 * abs(throttle) + 0.18 * min(1.0, abs(rise)) + (0.14 if self.lamps else 0.0)
        was = self.charge, self.air
        self.charge -= dt * use / self._battery()
        self.air -= dt / self.kind.air
        for k, name in enumerate(("charge", "air")):
            now = (self.charge, self.air)[k]
            if was[k] > 0.25 >= now:
                self.events.append(("low", name))
        if (self.charge <= 0 or self.air <= 0) and not self.blowing:
            self.charge, self.air = max(0.0, self.charge), max(0.0, self.air)
            self.lamps = self.lamps and self.charge > 0
            self.events.append(("out", "charge" if self.charge <= 0 else "air"))
            self.blow()
        self.charge, self.air = max(0.0, self.charge), max(0.0, self.air)

    def blow(self):
        """Blows the tanks: straight up, whatever's wrong. Doing it again lets the water back in."""
        if self.at:
            return
        self.blowing = not self.blowing or self.charge <= 0 or self.air <= 0
        self.events.append(("blow", self.blowing))

    def _press(self, dt):
        over = self.depth - self.limit
        self.tally["deep"] = max(self.tally["deep"], int(self.depth))
        if over > -6 and self._warn("creak", 7.0, None):
            self.events.append(("creak", over))
        if over > 0:
            self._hurt(dt * (0.008 + 0.0016 * over), "press")

    def rescue(self, why):
        """The tender brings the boat home. What was in the hold is left where it sank."""
        for n, f in enumerate(self.hold if why == "hull" else ()):
            f.got, f.x, f.z = False, self.x + 1.5 * math.sin(2.4 * n), self.z + 1.5 * math.cos(2.4 * n)
            f.y = self.ground.at(f.x, f.z)
        if why == "hull":
            self.hold = []
        fee = min(self.coins, FEE * (2 if why == "hull" else 1))
        self.coins -= fee
        self.hull = max(self.hull, 0.5)
        self._moored(self.last if self.last in LIVE else "reach")
        self.events.append(("rescued", why, fee))

    def _look(self):
        self._see(46.0 if self.depth < DARK or self.lamps else 26.0)
        for s in self.sites:
            if not s.seen and math.hypot(s.x - self.x, s.z - self.z) < 34 and self.y - s.y < 30:
                s.known = s.seen = True
                self.events.append(("wreck", s))
        if self.story and "harrow" not in self.known:
            x, y, z = self.bases["harrow"]
            if math.hypot(x - self.x, z - self.z) < 60 and self.y - y < 40:
                self.known.add("harrow")
                self.events.append(("base", "harrow"))

    # -- the big octopuses

    def _guards(self, dt, throttle, steer):
        for g in self.guards:
            hx, hz, hy = g.site.home
            far = math.sqrt((g.x - self.x) ** 2 + (g.y - self.y) ** 2 + (g.z - self.z) ** 2)
            if far > 150 and g.state == "home":
                continue
            sees = far < (g.REACH if self.lamps else 0.0) or far < g.HEARS * abs(throttle) * (abs(self.v) > 3)
            g.t += dt
            goal = None
            if g.state == "home":
                if sees:
                    g.state, g.t = "coming", 0.0
                    self.events.append(("stirs", g))
                elif math.dist((g.x, g.z), (hx, hz)) > 1:
                    goal = hx, hy, hz
            elif g.state == "coming":
                goal = self.x, self.y - 0.4, self.z
                if far < 3.4:
                    g.state, g.t, g.calm = "holding", 0.0, 0.0
                    self.events.append(("grabbed", g))
                elif not sees and g.t > 4 or math.dist((self.x, self.z), (hx, hz)) > 85:
                    g.state, g.t = "sulking", 0.0
                    self.events.append(("lost", g))
            elif g.state == "holding":
                k = min(1.0, dt * 6)
                g.x += (self.x + 1.4 * math.sin(self.heading) - g.x) * k
                g.z += (self.z + 1.4 * math.cos(self.heading) - g.z) * k
                g.y += (self.y - g.y) * k
                g.yaw = self.heading + math.pi
                g.calm = 0.0 if self.lamps or abs(throttle) > 0.1 else g.calm + dt
                self._hurt(0.018 * dt, "squeeze")
                if g.state != "holding":
                    continue
                if g.calm > 3.0 or self.y > -20:
                    g.state, g.t = "sulking", 0.0
                    self.events.append(("free", g))
            elif g.t > 25:
                g.state = "home"
            else:
                goal = hx, hy, hz
            if goal is not None:
                dx, dy, dz = goal[0] - g.x, goal[1] - g.y, goal[2] - g.z
                d = max(0.01, math.sqrt(dx * dx + dy * dy + dz * dz))
                go = min(d, g.SPEED * (1.0 if g.state == "coming" else 0.5) * dt)
                g.x, g.y, g.z = g.x + dx / d * go, g.y + dy / d * go, g.z + dz / d * go
                g.y = max(g.y, self.ground.at(g.x, g.z))
                g.yaw += turned(math.atan2(dx, dz) - g.yaw) * min(1.0, dt * 3)

    # -- the bases

    def berth(self):
        """The base whose dock is close enough to tie up at, or ""."""
        if self.at or abs(self.v) > 4.5 or self.blowing:
            return ""
        for name in self.bases:
            x, y, z, _ = self.moor(name)
            if math.hypot(x - self.x, z - self.z) < 13 and abs(y - self.y) < 7:
                return name
        return ""

    def _moored(self, base):
        self.at = base
        self.v = self.vy = self.turn = 0.0
        self.blowing, self.busy = False, None
        self.x, self.y, self.z, self.heading = self.moor(base)
        self.known.add(base)
        for g in self.guards:
            if g.state in ("coming", "holding"):
                g.state, g.t = "sulking", 0.0
        if base in LIVE:
            self.last = base
            self.air = self.charge = 1.0

    def dock(self):
        """Ties up, if there's a dock close by. The base puts the air and the charge right."""
        base = self.berth()
        if not base:
            return ""
        self._moored(base)
        self.events.append(("docked", base))
        if base in LIVE:
            if len(self.offers.get(base, ())) < 3:
                self._offer(base)
            for j in list(self.jobs):
                if j.kind == "carry" and j.to == base or j.kind == "probe" and j.done and j.base == base:
                    self._finish(j)
                elif j.kind == "sample" and j.base == base:
                    mine = [f for f in self.hold if f.kind == j.what][:j.n]
                    if len(mine) >= j.n:
                        for f in mine:
                            self.hold.remove(f)
                        self._finish(j)
        else:
            self.air = max(self.air, 0.6)                      # there's still some in its tanks
            self.charge = max(self.charge, 0.6)
        return base

    def undock(self):
        self.at = ""
        self.v, self.lamps = 1.0, True
        self.events.append(("undocked", self.last))

    def read(self, n):
        """One of the three things written at Harrow Deep. After the last of them, the Grey Lady comes."""
        if n not in self.harrow:
            self.harrow.append(n)
        if len(self.harrow) == len(HARROW) and "singing" not in self.warned:
            self.warned["singing"] = self.t
            self.events.append(("singing",))
        return HARROW[n]

    def _earn(self, n):
        self.coins += n
        self.tally["earned"] += n

    def price(self, f, base=None):
        """What a base pays for a find."""
        T = THINGS[f] if isinstance(f, str) else f.thing
        return round(T.value * BASES[base or self.at or "reach"].pays.get(T.sort, 0.0))

    def sell(self, f=None):
        """Sells a find from the hold, or all of them but what's promised. Gives the coins."""
        if self.at not in LIVE:
            return 0
        keep = {}
        for j in self.jobs:
            if j.kind == "sample":
                keep[j.what] = keep.get(j.what, 0) + j.n
        got = 0
        for q in [f] if f is not None else list(self.hold):
            if f is None and keep.get(q.kind, 0) > 0:
                keep[q.kind] -= 1
                continue
            self.hold.remove(q)
            got += self.price(q)
        self._earn(got)
        return got

    def buy(self, what):
        """A boat, a step of gear or a lift bag. Says whether it was to be had."""
        if self.at not in LIVE or not self.shop and what != "bag":
            return False
        if what == "bag":
            if self.coins < BAG or self.bags >= self.kind.bags:
                return False
            self.coins, self.bags = self.coins - BAG, self.bags + 1
        elif what in BOATS:
            if what in self.boats or self.at != "reach" or self.coins < BOATS[what].price:
                return False
            self.coins -= BOATS[what].price
            self.boats.append(what)
            self.take(what)
        else:
            step, prices = self.gear[what], GEAR[what][1]
            if step >= len(prices) or self.coins < prices[step]:
                return False
            self.coins, self.gear[what] = self.coins - prices[step], step + 1
        return True

    def take(self, boat):
        """Into another of your boats, if everything fits. (They follow you from base to base.)"""
        if boat not in self.boats or not self.at or self.weight() > BOATS[boat].hold:
            return False
        self.boat = boat
        self.bags = min(self.bags, self.kind.bags)
        self.x, self.y, self.z, self.heading = self.moor(self.at)
        return True

    def bill(self):
        """What making the hull good would cost."""
        return math.ceil((1 - self.hull) * 100)

    def repair(self):
        """Mends the hull, as much as there's money for."""
        if self.at not in LIVE:
            return False
        cost = self.bill()
        pay = min(cost, self.coins)
        if cost:
            self.hull += (1 - self.hull) * pay / cost
        if self.hull < 0.5:                                    # nobody's sent out in a sieve
            self.hull = 0.5
        self.coins -= pay
        return True

    # -- work

    def _offer(self, base):
        """Three jobs for a base's board."""
        rng = random.Random(f"{self.seed} jobs {self.asked}")
        self.asked += 1
        here, deep = self.bases[base], self.limit
        kinds = [k for k in WORK if k in self.work]
        rng.shuffle(kinds)
        out = []
        for kind in kinds:
            job = self._job(kind, base, here, deep, rng)
            if job is not None:
                out.append(job)
            if len(out) == 3:
                break
        self.offers[base] = out

    def _place(self, here, deep, rng, near=90, far=300):
        for _ in range(200):
            a, d = rng.uniform(0, TAU), rng.uniform(near, far)
            x, z = here[0] + d * math.sin(a), here[2] + d * math.cos(a)
            if max(abs(x), abs(z)) < HALF - 60 and -self.ground.at(x, z) < deep - 8 \
                    and all(math.hypot(x - s.x, z - s.z) > 45 for s in self.sites) \
                    and all(math.hypot(x - b[0], z - b[2]) > 70 for b in self.bases.values()):
                return x, z
        return None

    def _job(self, kind, base, here, deep, rng):
        if kind == "carry":
            to = rng.choice([b for b in LIVE if b != base and -self.bases[b][1] < deep - 3] or [""])
            if not to:
                return None
            what, kg = rng.choice((("seedlings", 30), ("a crate of tea", 40), ("library books", 35),
                                   ("machine oil", 40), ("birthday cake", 15), ("clean laundry", 25)))
            far = math.hypot(self.bases[to][0] - here[0], self.bases[to][2] - here[2])
            return Job(kind, base, round(50 + 0.2 * far, -1), f"Take {what} to {BASES[to].title}", to=to, kg=kg)
        if kind == "photo":
            can = [k for k, S in SPECIES.items() if S.groups and S.top + 10 < deep]
            new = [k for k in can if k not in self.photos] or can
            k = rng.choice(new)
            return Job(kind, base, 40 + SPECIES[k].pay, f"Photograph a {SPECIES[k].title.lower()}", what=k)
        if kind == "sample":
            k = rng.choice([k for k, top in (("pearl", 0), ("nodule", 175), ("spring", 215)) if deep > top])
            left = sum(1 for f in self.wild if f.kind == k and not f.got)
            n = {"pearl": 4, "nodule": 5, "spring": 2}[k]
            if left < n:
                return None
            word = {"pearl": "pearl clams", "nodule": "metal nodules", "spring": "bottles of vent water"}[k]
            return Job(kind, base, round(THINGS[k].value * n * 1.7, -1), f"Bring {n} {word}", what=k, n=n)
        n = 3 if kind == "survey" else 1
        spots = [self._place(here, deep, rng) for _ in range(n)]
        if None in spots:
            return None
        down = max(-self.ground.at(*s) for s in spots)
        pay = round(70 + 0.6 * down + 25 * (n - 1), -1)
        if kind == "mend":
            what = rng.choice(("beacon", "sonar", "floodlight"))
            name = {"beacon": "beacon", "sonar": "listening post", "floodlight": "floodlight"}[what]
            return Job(kind, base, pay, f"Mend a {name}", what=what, spots=[(*s, 0) for s in spots])
        if kind == "probe":
            return Job(kind, base, pay, "Bring back a lost probe", spots=[(*s, 0) for s in spots])
        return Job(kind, base, pay, "Ping the sonar at three places", spots=[(*s, 0) for s in spots])

    def accept(self, job):
        """Takes a job from the board here. Three at a time are enough for anybody."""
        if job not in self.offers.get(self.at, ()) or len(self.jobs) >= 3:
            return False
        if self.weight() + job.kg > self.kind.hold:
            return False
        self.offers[self.at].remove(job)
        self.jobs.append(job)
        if not self.offers[self.at]:
            self._offer(self.at)
        return True

    def drop(self, job):
        """Gives a job up."""
        self.jobs.remove(job)

    def _finish(self, job):
        self.jobs.remove(job)
        self.tally["jobs"] += 1
        self._earn(int(job.pay))
        self.events.append(("job", job))
        if len(self.offers.get(job.base, ())) < 3:
            self._offer(job.base)

    def advice(self):
        """What's most worth doing next, and where: (text, (x, y, z) or None)."""
        dock = lambda b: (self.moor(b)[0] - 4, self.moor(b)[1] + 2, self.moor(b)[2])  # noqa: E731
        home = min((b for b in LIVE if -self.bases[b][1] < self.limit),
                   key=lambda b: math.hypot(self.bases[b][0] - self.x, self.bases[b][2] - self.z), default=self.last)
        if self.at:
            if self.at == "harrow" and len(self.harrow) < len(HARROW):
                return "Look round Harrow Deep for anything they wrote", None
            return "", None
        if self.charge < 0.25 or self.air < 0.25 or self.hull < 0.3:
            return f"Get to the dock at {BASES[home].title}, or go up to the surface", dock(home)
        if self.weight() > 0.85 * self.kind.hold and self.hold:
            return f"The hold's full: sell it at {BASES[home].title}", dock(home)
        if "singing" in self.warned and "lady" not in self.photos:
            return "Lamps out, and photograph the Grey Lady", (self.lady.x, self.lady.y, self.lady.z)
        for j in self.jobs:
            if j.kind == "carry":
                return j.text, dock(j.to)
            if j.kind == "probe" and j.done:
                return f"Take the probe back to {BASES[j.base].title}", dock(j.base)
            if j.kind == "sample" and sum(f.kind == j.what for f in self.hold) >= j.n:
                return f"Take them to {BASES[j.base].title}", dock(j.base)
            for a, b, done in j.spots:
                if not done and not (j.kind == "probe" and j.done):
                    return j.text, (a, self.ground.at(a, b) + 2, b)
            if j.kind == "photo" and all(q.kind == "photo" for q in self.jobs):
                near = [s for s in self.shoals if s.kind == j.what]
                s = min(near, key=lambda s: math.hypot(s.x - self.x, s.z - self.z))
                return f"{j.text}: they've been seen here", (s.x, s.y, s.z)
        if self.trail < 7 and self.story:
            s = next(s for s in self.sites if s.log == self.trail + 1)
            if -s.y > self.limit:
                return f"The next canister is {-s.y:.0f} m down: you need a deeper boat, or thicker plating", None
            return f"Find a canister at the {s.name.replace('The ', '')}", (s.x, s.y + 3, s.z)
        if self.story and len(self.harrow) < len(HARROW):
            if -self.bases["harrow"][1] > self.limit:
                return "Harrow Deep is too far down for this hull: thicker plating would do it", None
            return "Dock at Harrow Deep", dock("harrow")
        if not self.story:
            return self.next_wreck()
        return "", None

    def next_wreck(self):
        """The nearest wreck that has something left and isn't too deep: (text, place), as advice() has it."""
        left = [s for s in self.sites if s.left and s.known and -s.y < self.limit]
        if not left:
            more = any(s.left and not s.known for s in self.sites)
            return ("Ping the sonar, and follow the echoes" if more else ""), None
        s = min(left, key=lambda s: math.hypot(s.x - self.x, s.z - self.z))
        return f"See what's left at the {s.name.replace('The ', '')}", (s.x, s.y + 3, s.z)

    def pop_events(self):
        out, self.events = self.events, []
        return out

    # -- saving

    def to_dict(self):
        """Everything that isn't made from the seed, as plain numbers and strings."""
        finds = [f for s in self.sites for f in s.finds] + self.wild
        at = {id(f): n for n, f in enumerate(finds)}
        return dict(seed=self.seed, t=self.t, coins=self.coins, boats=self.boats, boat=self.boat, gear=self.gear,
                    bags=self.bags, got=[n for n, f in enumerate(finds) if f.got], hold=[at[id(f)] for f in self.hold],
                    moved=[[n, f.x, f.z] for n, f in enumerate(finds) if (f.x, f.z) != f.first],
                    photos=self.photos, logs=self.logs,
                    harrow=self.harrow, jobs=[j.to_list() for j in self.jobs], asked=self.asked,
                    offers={b: [j.to_list() for j in js] for b, js in self.offers.items()},
                    chart=base64.b64encode(zlib.compress(np.packbits(self.chart).tobytes())).decode(),
                    known=sorted(self.known), sites=[[s.known, s.seen] for s in self.sites], at=self.at,
                    last=self.last, hull=self.hull, charge=self.charge, air=self.air, lamps=self.lamps,
                    where=[self.x, self.y, self.z, self.heading], singing="singing" in self.warned, tally=self.tally,
                    **({} if self.plan is None else {"plan": self.plan}))

    @classmethod
    def from_dict(cls, d):
        sea = cls(d["seed"], d.get("plan"))
        finds = [f for s in sea.sites for f in s.finds] + sea.wild
        for n in d["got"]:
            finds[n].got = True
        for n, x, z in d["moved"]:
            f = finds[n]
            f.x, f.z = x, z
            f.y = sea.ground.at(x, z)
        sea.hold = [finds[n] for n in d["hold"]]
        for k in ("t", "coins", "boats", "boat", "gear", "bags", "photos", "logs", "harrow", "asked", "at", "last",
                  "hull", "charge", "air", "lamps", "tally"):
            setattr(sea, k, d[k])
        sea.jobs = [Job.from_list(a) for a in d["jobs"]]
        sea.offers = {b: [Job.from_list(a) for a in js] for b, js in d["offers"].items()}
        sea.chart = np.unpackbits(np.frombuffer(zlib.decompress(base64.b64decode(d["chart"])), np.uint8))[
            :CHART * CHART].reshape(CHART, CHART).astype(bool)
        sea.known = set(d["known"])
        for s, (known, seen) in zip(sea.sites, d["sites"]):
            s.known, s.seen = known, seen
        sea.x, sea.y, sea.z, sea.heading = d["where"]
        if d["singing"]:
            sea.warned["singing"] = -1e9
        return sea


class Pilot:
    """Steers a boat to a place by itself: over the hills, no deeper than the hull will bear. step(dt) gives what
    Sea.step takes, and says it's there once it is.

        pilot = fathoms.Pilot(sea, x, z, y)            # or Pilot.home(sea, "reach"), to a dock
        while not pilot.there:
            sea.step(dt, *pilot.hands(dt))
    """

    def __init__(self, sea, x, z, y=None, stop=4.0, over=12.0, dock=""):
        self.sea, self.x, self.z, self.y, self.stop, self.over, self.dock = sea, x, z, y, stop, over, dock
        self.there, self.via = False, None

    @classmethod
    def home(cls, sea, base):
        x, y, z, _ = sea.moor(base)
        me = cls(sea, x, z, y + 0.5, 6.0, 14.0, base)
        me.via = x - 24, z                                      # in from the open water
        return me

    def hands(self, dt=0.0):
        """(throttle, steer, rise) for now."""
        sea = self.sea
        tx, tz = self.via or (self.x, self.z)
        far = math.hypot(tx - sea.x, tz - sea.z)
        if self.via and far < 9:
            self.via = None
            return self.hands(dt)
        off = turned(math.atan2(tx - sea.x, tz - sea.z) - sea.heading)
        near = far < 26 and not self.via
        want = sea.ground.at(sea.x, sea.z) + (self.over if far > 26 or self.via else 2.0)
        way = (tx - sea.x) / max(far, 1.0), (tz - sea.z) / max(far, 1.0)
        for d in (12, 24, 40, 60):
            if d < far + 6 and not (near and d > 12):
                low = sea.ground.at(sea.x + way[0] * d, sea.z + way[1] * d)
                want = max(want, low + (1.5 if near else self.over))
        if near and self.y is not None:
            want = max(self.y, sea.ground.at(sea.x, sea.z) + 0.6)
        if self.y is not None and self.y > want:
            want = self.y
        want = max(want, AFLOAT - sea.limit + 3)
        up = want - sea.y
        rise = max(-1.0, min(1.0, up * 0.5))
        go = 1.0 if abs(off) < 0.5 else 0.25 if abs(off) < 1.3 else 0.0
        if not self.via:
            go = min(go, max(0.12, (far - self.stop * 0.5) / 22))
        if up > 6 and far > 12:                                 # let it climb first
            go *= 0.3
        if near and abs(up) > 5 and far < 12:
            go *= 0.2
        if not self.via and far < self.stop and (abs(up) < 3 or self.y is None and abs(up) < 9):
            self.there = True
            go = 0.0
        return go, max(-1.0, min(1.0, -2.2 * off)), rise
