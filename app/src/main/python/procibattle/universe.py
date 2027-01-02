"""A living universe for a space game: star systems joined by gates, peoples who trade, quarrel and go to war, places
that make things out of other things, ships that carry them, work to be had, and somebody (you) with a ship and a name
to make. Standard library only: a game draws it and flies in it (procibattle.skirmish is what happens close by).

    from procibattle import universe
    u = universe.Universe(seed=7)
    u.step(1.0)                                  # a second goes by, everywhere
    u.system.places, u.system.bodies             # where you are; u.systems for all, u.route(a, b) through the gates
    port = u.places[u.you.place]                 # where you're docked (None in flight)
    port.price("ore"), u.buy("ore", 10), u.sell("ore", 10)
    u.board(port), u.accept(job), u.note("scan", key)      # a job's done once its goal's noted often enough
    u.standing("league"), u.hostile("engine", "league")
    u.news                                       # what's happened, newest last
    d = u.to_dict(); u = universe.Universe.from_dict(d)    # JSON

You (u.you) own ships (Craft), one of which you fly and may lose; the others follow orders: "stay", "follow", "trade",
"mine", "patrol". Works can be bought, and earn by themselves. Everything that flies is an Agent on its way from place
to place; those a game has made real are in u.live, and their fights are its own to settle (u.lost).

Universe(seed, plan={...}) begins as you say: PLAN has what a plan may hold (its systems laid out by hand or not, your
ships, money and goods, who's at war), problems(plan) what's wrong with one in words, layout(u) a universe's systems as
a plan has them, to go on from, and adjust({"league": {"name": "..."}}) gives the peoples other names and tempers.

Ores are mined, energy's made of sunlight, and factories make supplies of those and everything else of the supplies
(LINES); ships and stations are built of them (build_cost).

Money is credits, cargo tonnes, places on a system's chart metres (procibattle.deepspace), times seconds.
"""
import math
import random
from copy import deepcopy
from dataclasses import asdict, dataclass, field

from . import (anchorage, arcology, bailing, boarding, colossus, crew, deepspace as ds, designing, emporium, fleets,
               founding, genome,
               genomeships, hollow, holdings, lodgings, mechs, prototypes, realm, strongholds, workships)
from . import clans, cybernetics, features, prometheus, raceways, robots
from .names import Names

# what's bought and sold: name, usual price a tonne, and what sort of thing it is
GOODS = {
    "ore": ("Iron ore", 42, "raw"), "copper": ("Copper ore", 54, "raw"), "nickel": ("Nickel ore", 58, "raw"),
    "rock": ("Space rock", 14, "raw"), "silica": ("Silicon", 48, "raw"), "ice": ("Ice", 22, "raw"),
    "gas": ("Gas", 34, "raw"), "energy": ("Energy modules", 30, "made"),
    "manufacture": ("Manufacturing supplies", 110, "made"), "construction": ("Construction supplies", 210, "made"),
    "biomass": ("Biomass", 26, "raw"), "water": ("Water", 45,
                                                 "made"), "food": ("Food", 64, "made"), "metal": ("Metal", 104, "made"),
    "fuel": ("Fuel", 82, "made"), "parts": ("Machine parts", 260, "fine"), "circuits": ("Circuits", 310, "fine"),
    "medicine": ("Medicine", 280, "fine"), "plates": ("Hull plates", 540, "fine"), "arms": ("Arms", 720, "fine"),
    "luxuries": ("Luxuries", 460, "fine"), "scrap": ("Scrap", 30, "raw"), "relics": ("Relics", 1500, "found")
}
RAW = ("ore", "copper", "nickel", "rock", "silica", "ice", "gas")  # what's mined, from belts and giants
ORES = ("ore", "copper", "nickel", "rock", "silica")  # what supplies are made of, with energy
# what works do: takes, gives, and seconds for a run of it
WORKS = {
    "smelter": ({"ore": 12, "fuel": 2}, {"metal": 10}, 55), "purifier": ({"ice": 12}, {"water": 15}, 45),
    "refinery": ({"gas": 12}, {"fuel": 13}, 45), "farm": ({"water": 5}, {"biomass": 14, "food": 5}, 60),
    "kitchen": ({"biomass": 10, "water": 3}, {"food": 8}, 50), "foundry": ({"metal": 8, "fuel": 2}, {"parts": 4}, 80),
    "fab": ({"silica": 10, "metal": 3}, {"circuits": 3}, 80), "lab": ({"biomass": 8, "water": 4}, {"medicine": 3}, 80),
    "press": ({"metal": 7, "parts": 2}, {"plates": 3}, 100), "armoury": ({"parts": 4, "circuits": 2}, {"arms": 3}, 110),
    "atelier": ({"circuits": 1, "biomass": 8}, {"luxuries": 3}, 90)
}
WORK_PRICE = {
    "smelter": 90000, "purifier": 60000, "refinery": 80000, "farm": 65000, "kitchen": 70000, "foundry": 160000,
    "fab": 190000, "lab": 170000, "press": 260000, "armoury": 340000, "atelier": 220000
}
# What factories do. Supplies are made of energy and some of each of the ORES (twice as much for construction as for
# manufacture), and everything else of energy and manufacturing supplies. A line is a work like any other.
LINES = {
    "line_energy": ({}, {"energy": 40}, 50),  # (it's sunlight)
    "line_manufacture": ({"energy": 6, **{g: 3 for g in ORES}}, {"manufacture": 12}, 60),
    "line_construction": ({"energy": 12, **{g: 6 for g in ORES}}, {"construction": 12}, 80)
}
for _g, _n in (("water", 14), ("biomass", 20), ("food", 12), ("metal", 10), ("fuel", 12), ("parts", 5), ("circuits", 4),
               ("medicine", 5), ("plates", 3), ("arms", 2), ("luxuries", 3)):
    _v = _n * GOODS[_g][1]
    LINES["line_" + _g] = ({"energy": max(1, round(_v * 0.10 / 30)), "manufacture": max(1, round(_v * 0.48 / 110))},
                           {_g: _n}, 45 + round(_v / 25))
WORKS.update(LINES)
ARMED = ("raid", "fleet", "patrol", "police", "mark", "den", "grey")  # those that are out for a fight, or ready for one
MOST_LINES = 4  # to a factory
FITS_OUT = ("plates", "arms", "circuits", "construction", "manufacture")  # what yards and citadels want
WORK_PRICE.update({k: 120000 + 40 * round(sum(n * GOODS[g][1] for g, n in v[1].items())) for k, v in LINES.items()})
# a town of size 1, tonnes a minute
EATS = {"energy": 0.6, "food": 1.0, "water": 0.8, "medicine": 0.12, "luxuries": 0.12, "fuel": 0.3}

# the peoples: how they build (hifi.hulls.STYLES), who they are (hifi.people.PEOPLES), names, colour, how they behave
FACTIONS = {
    "league": dict(name="Halden League", style="league", people="human", names="grand", colour=(0.36, 0.62, 1.0),
                   warlike=0.25, trade=1.0,
                   about="Miners' and haulers' towns that agreed on one set of laws, and argue about them."),
    "combine": dict(name="Vesper Combine", style="patched", people="human", names="clipped", colour=(0.95, 0.72, 0.25),
                    warlike=0.35, trade=1.4, about="Families of traders. They'll carry anything and forget who asked."),
    "aumbrel": dict(name="Aumbrel Concord", style="aumbrel", people="aumbrel", names="flowing",
                    colour=(0.45, 0.95, 0.9), warlike=0.15, trade=0.9,
                    about="Tall, patient, very old. They keep gardens in the dark between stars."),
    "grown": dict(name="The Thicket", style="grown", people="grown", names="frost", colour=(0.5, 0.95, 0.4),
                  warlike=0.55, trade=0.6, about="Their ships are planted, not built. They don't care to be crowded."),
    "cut": dict(name="The Facet Courts", style="cut", people="cut", names="flowing", colour=(0.8, 0.5, 1.0),
                warlike=0.45, trade=0.7,
                about="Minds in crystal who settle a quarrel by degrees, over centuries, or at once."),
    "engine": dict(name="The Ordinate", style="engine", people="engine", names="hard", colour=(1.0, 0.35, 0.25),
                   warlike=0.8, trade=0.4,
                   about="Machines still carrying out the last order they were given: make room."),
    "you": dict(name="Your Own", style="league", people="human", names="grand", colour=(0.55, 0.95, 0.66), warlike=0.0,
                trade=1.0, about="Whoever has thrown in their lot with you."),
    "reavers": dict(name="Reavers", style="patched", people="patched", names="hard", colour=(0.85, 0.3, 0.2),
                    warlike=1.0, trade=0.0, about="Whoever has a gun, a hold to fill and no harbour that wants them."),
    "grey": dict(name="The Grey", style="engine", people="engine", names="hard", colour=(0.62, 0.66, 0.70),
                 warlike=1.0, trade=0.0, about="Nobody who's met them has said much about it.")
}
NOBODYS = ("reavers", "grey")  # they've no homes, and no friends
PEOPLES = [f for f in FACTIONS if f != "you" and f not in NOBODYS]
# how they start out with each other
FEELINGS = {("league", "combine"): 0.45, ("league", "aumbrel"): 0.35, ("league", "grown"): -0.15,
            ("league", "cut"): 0.05, ("league", "engine"): -0.55, ("combine", "aumbrel"): 0.2,
            ("combine", "grown"): 0.0, ("combine", "cut"): 0.2, ("combine", "engine"): -0.25, ("aumbrel", "grown"): 0.3,
            ("aumbrel", "cut"): -0.3, ("aumbrel", "engine"): -0.5, ("grown", "cut"): -0.4, ("grown", "engine"): -0.45,
            ("cut", "engine"): -0.1}
WAR, PEACE = -0.5, -0.2
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII")
FOE = -0.35  # under this standing they shoot at you
RANKS = [(-1.0, "Hunted"), (-0.65, "Enemy"), (FOE, "Unwelcome"), (-0.1, "Stranger"), (0.1, "Known"), (0.3, "Trusted"),
         (0.55, "Friend"), (0.8, "Honoured")]

# what each class holds (tonnes), costs, and where its guns are: fixed ones, and turrets
SHIPS = {
    "scout": (12, 38000, 1, 0), "interceptor": (4, 62000, 3, 0), "shuttle": (30, 26000, 1, 0),
    "fighter": (8, 84000, 4, 0), "bomber": (14, 150000, 2, 1), "courier": (90, 190000, 2, 1),
    "corvette": (70, 520000, 4, 2), "gunship": (110, 900000, 4, 4), "freighter": (420, 480000, 1, 2),
    "miner": (320, 420000, 2, 1), "frigate": (320, 4200000, 2, 8), "destroyer": (700, 13500000, 4, 14),
    "hauler": (4200, 6800000, 0, 6), "cruiser": (1500, 38000000, 6, 22), "carrier": (2600, 62000000, 0, 26),
    "supercarrier": (5200, 150000000, 0, 44), "dreadnought": (3200, 190000000, 10, 60),
    "constructor": (5200, 14000000, 0, 10)
}
# (and hulls of your own, and what there's only one of)
SHIPS = ds.Rows(SHIPS, lambda k: (prototypes if "!" in k else designing).row(k), {
    "marauder": (60, 1450000, 4, 2), "colossus": (0, 24000000, 6, 6), "bearer": (400, 17000000, 0, 14),
    "chimera": (60, 90000000, 0, 6), "spacecar": (2, 60000000, 1, 0),
    "prospector": (46, 98000, 1, 0), "ore barge": (2600, 5200000, 0, 4), "strip miner": (9500, 21000000, 0, 10),
    "lighter": (74, 72000, 1, 0), "bulk hauler": (17000, 19000000, 0, 8), "wrecker": (30, 128000, 1, 0),
    "salvager": (260, 680000, 1, 2), "breaker": (1700, 8600000, 0, 6), "reclaimer": (4400, 27000000, 0, 14),
    "pocket carrier": (70, 1150000, 2, 3), "prometheus": (420, 95000000, 4, 12), "greyship": (1200, 90000000, 4, 16),
                                                                                  "greydart": (0, 400000, 3, 0),
})
NOTHING = (0, 0, 0, 0)  # (somebody in a suit)
BERTHS = {"carrier": 12, "supercarrier": 30}  # how many small ships travel aboard
# drones (procibattle.drones): what each holds (tonnes) and costs, its guns, and the job it's given to begin with; and
# how many a ship has bays for
DRONES = {
    "cargo drone": (4, 2600, 1, "collect"), "combat drone": (0, 4800, 2, "guard"),
    "freight drone": (30, 9500, 0, "trade"), "construction drone": (10, 8200, 0, "repair"),
    "salvage drone": (16, 9800, 0, "scrap")
}
BAYS = {"S": 0, "M": 4, "L": 12, "XL": 24, "XXL": 40}
# what can be fitted: each step up costs more of what the ship is worth
FITTINGS = {
    "engine": ("Engines", 0.10, "+12% push and speed"), "shield": ("Shields", 0.12, "+25% shields"),
    "hull": ("Armour", 0.10, "+20% hull"), "guns": ("Guns", 0.14, "+18% damage"), "hold": ("Hold", 0.08, "+25% cargo"),
    "drive": ("Stride drive", 0.10, "+30% stride"), "scanner": ("Scanner", 0.05, "Finds things from further off"),
    "drones": ("Drone control", 0.05, "+5 km of reach, and two more out at once")
}
TOP = 4  # steps of each
STARS = ["yellow", "orange", "red_dwarf", "white_star", "blue_white"]
STAR_COLOURS = {
    "yellow": (1.0, 0.95, 0.85), "orange": (1.0, 0.82, 0.62), "red_dwarf": (1.0, 0.62, 0.45),
    "white_star": (0.95, 0.97, 1.0), "blue_white": (0.78, 0.87, 1.0)
}
AIR = {
    "terran": 8500, "ocean": 9000, "jungle": 10500, "desert": 7500, "arid": 3200, "ice": 3000, "tundra": 7000,
    "lava": 6000, "toxic": 12000, "barren": 0, "crystal": 2600, "city": 8500
}
SAFE = ("terran", "ocean", "jungle", "tundra", "desert", "city")  # air that can be breathed
CLIMATE = {
    "terran": "earth", "ocean": "earth", "jungle": "earth", "desert": "desert", "arid": "desert", "ice": "ice",
    "tundra": "ice", "lava": "lava", "toxic": "strange", "barren": None, "crystal": "strange", "city": "earth"
}

KINDS = (*AIR, "gas_giant", "ice_giant")  # of worlds
STATIONS = ("port", "outpost", "refinery", "yard", "citadel", "factory", "genome")
BELTS = ("ore", "copper", "nickel", "silica", "ice", "rock")
MOST_SYSTEMS, MOST_WORLDS, MOST_STATIONS, MOST_TOWNS, MOST_MOONS = 40, 7, 8, 5, 3
# what a universe may be told of how it begins. A system, world or station by hand has these, and whatever is None or
# "" is made up. You begin in the first system. A people's capital is a system of theirs that says it is, or else their
# first. Links are pairs of systems with a gate between them. off: what this game does without (procibattle.features).
# cyber: changes to cybernetics.SETTINGS; hollow: to hollow.SETTINGS.
PLAN = {
    "systems": None, "links": [], "money": 6000, "ships": ["shuttle"], "ship": "Second Wind", "fit": {}, "cargo": {},
    "pack": {}, "likes": {}, "wars": [], "politics": True, "danger": 1.0, "off": [],
    "cyber": {}, "hollow": {}
}
SYSTEM = {
    "name": "", "at": [0.0, 0.0], "owner": "league", "star": "", "danger": None, "worlds": None, "stations": None,
    "belts": None, "capital": False
}
# moons: their kinds; towns: their
WORLD = {"name": "", "kind": "terran", "moons": [], "towns": [], "city": None, "hollow": False}
# names ("": any); city: a cyber city's (None: there's none); hollow: whether it's that one (procibattle.hollow)
STATION = {"name": "", "kind": "port", "world": 0, "makes": []}  # world: which it goes round; makes: a factory's goods
WERE = deepcopy(FACTIONS)  # (as they are without adjust)
YOURS = deepcopy(FACTIONS["you"])  # (and yours, before you've named them: procibattle.realm)
CAN_CHANGE = {"name": str, "about": str, "colour": tuple, "warlike": float, "trade": float}


def work_name(kind):
    """What a work's called."""
    return GOODS[kind[5:]][0] + " line" if kind.startswith("line_") else kind.capitalize()


def build_cost(kind):
    """What a ship or a drone is built of: tonnes of {"construction", "manufacture"}."""
    if kind in DRONES:
        n = DRONES[kind][1] / 1300.0
        return {"construction": round(n * 0.5, 1), "manufacture": round(n * 0.5, 1)}
    n = 4.0 * (SHIPS[kind][1] / 10000.0)**0.62
    return {"construction": max(4, round(n)), "manufacture": max(3, round(n * 0.6))}


def adjust(changes=None):
    """Changes what the peoples are called and how they are, for every universe there is: {"league": {"name": "The Tin
    League", "warlike": 0.1}}, from how they were, so adjust() puts it all back."""
    for f, was in WERE.items():
        FACTIONS[f].update(deepcopy(was))
        for k, v in ((changes or {}).get(f) or {}).items():
            if k in CAN_CHANGE and v not in (None, ""):
                FACTIONS[f][k] = tuple(map(float, v)) if k == "colour" else CAN_CHANGE[k](v)


def problems(plan):
    """What's wrong with a plan: a list of lines."""
    p, out = {**PLAN, **plan}, []

    def one_of(what, v, ok):
        if v not in ok:
            out.append(f"{what} should be one of {', '.join(ok)}, not {v!r}")

    def number(what, v, a, b):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not a <= v <= b:
            out.append(f"{what} should be {a} to {b}")

    out += features.problems(p["off"]) + cybernetics.problems(p["cyber"]) + hollow.problems(p["hollow"])
    number("money", p["money"], 0, 10**10)
    number("danger", p["danger"], 0, 3)
    if not p["ships"]:
        out.append("you need a ship, if only to sleep in")
    for k in p["ships"]:
        one_of("a ship", k, tuple(SHIPS))
    for k, n in p["fit"].items():
        one_of("a fitting", k, tuple(FITTINGS))
        number(k, n, 0, TOP)
    for k in p["cargo"]:
        one_of("cargo", k, tuple(GOODS))
    if not out and sum(p["cargo"].values()) > SHIPS[p["ships"][0]][0] * (1 + 0.25 * p["fit"].get("hold", 0)):
        out.append(f"there isn't room for the cargo in a {p['ships'][0]}")
    for k, v in p["likes"].items():
        one_of("a people", k, tuple(PEOPLES))
        number(f"what {k} think of you", v, -1, 1)
    for w in p["wars"]:
        for k in w:
            one_of("a side of a war", k, tuple(PEOPLES))
        if len(set(w)) != 2:
            out.append("a war is between two")
    if p["systems"] is None:
        return out
    n = len(p["systems"])
    if not 1 <= n <= MOST_SYSTEMS:
        return out + [f"there should be 1 to {MOST_SYSTEMS} systems"]
    if sum(bool(w.get("hollow")) for s in p["systems"] for w in s.get("worlds") or ()) > 1:
        out.append("only one world can be hollow")
    names = [s.get("name") for s in p["systems"] if s.get("name")]
    if len(set(names)) < len(names):
        out.append("two systems have the same name")
    for i, s in enumerate(p["systems"]):
        s = {**SYSTEM, **s}
        at = s["name"] or f"system {i + 1}"
        if s["owner"]:
            one_of(f"{at}: owner", s["owner"], tuple(PEOPLES))
        if s["star"]:
            one_of(f"{at}: star", s["star"], tuple(STARS))
        if s["danger"] is not None:
            number(f"{at}: danger", s["danger"], 0, 1)
        worlds = s["worlds"]
        if worlds is not None and not 1 <= len(worlds) <= MOST_WORLDS:
            out.append(f"{at}: it should have 1 to {MOST_WORLDS} worlds")
            continue
        for w in worlds or ():
            w = {**WORLD, **w}
            one_of(f"{at}: a world", w["kind"], KINDS)
            for m in w["moons"]:
                one_of(f"{at}: a moon", m, tuple(AIR))
            if len(w["moons"]) > MOST_MOONS or len(w["towns"]) > MOST_TOWNS:
                out.append(f"{at}: a world has at most {MOST_MOONS} moons and {MOST_TOWNS} towns")
            if (w["towns"] or w["city"] is not None) and "giant" in w["kind"]:
                out.append(f"{at}: there's nothing to build a town on, on a giant")
            if w["hollow"] and ("giant" in w["kind"] or w["moons"]):
                out.append(f"{at}: the hollow world's a world to walk on, without moons")
            if w["hollow"] and "hollow" in p["off"]:
                out.append(f"{at}: it has the hollow world, and that's left out of this game")
            if w["city"] is not None and "cities" in p["off"]:
                out.append(f"{at}: it has a cyber city, and they're left out of this game")
        for q in s["stations"] or ():
            q = {**STATION, **q}
            one_of(f"{at}: a station", q["kind"], STATIONS)
            for g in q["makes"]:
                one_of(f"{at}: what a factory makes", g, tuple(k[5:] for k in LINES))
            if len(q["makes"]) > MOST_LINES:
                out.append(f"{at}: a factory makes at most {MOST_LINES} things")
            if worlds is not None and not 0 <= q["world"] < len(worlds):
                out.append(f"{at}: {q['name'] or 'a station'} goes round a world that isn't there")
        if len(s["stations"] or ()) > MOST_STATIONS:
            out.append(f"{at}: at most {MOST_STATIONS} stations")
        for b in s["belts"] or ():
            one_of(f"{at}: a belt", b, BELTS)
        if i == 0 and s["stations"] == [] and worlds is not None and not any(w.get("towns") for w in worlds):
            out.append(f"{at}: there's nowhere to begin: give it a station or a town")
    seen, line = {0}, [0]
    for a, b in p["links"]:
        if not (0 <= a < n and 0 <= b < n) or a == b:
            out.append("a gate goes to a system that isn't there")
            return out
    for i in line:
        for e in p["links"]:
            if i in e:
                j = e[0] if e[1] == i else e[1]
                if j not in seen:
                    seen.add(j)
                    line.append(j)
    lost = [i for i in range(n) if i not in seen]
    if lost:
        out.append(f"no gates lead to {p['systems'][lost[0]].get('name') or f'system {lost[0] + 1}'}")
    return out


def layout(u):
    """A universe's systems and links, as a plan has them."""
    systems, links = [], set()
    for s in u.systems:
        if s.inside:  # (it's made when the hollow world wakes)
            continue
        worlds, which = [], {}
        for i, b in enumerate(s.bodies):
            if b["moon"] < 0:
                which[i] = len(worlds)
                worlds.append(dict(name=b["name"], kind=b["kind"], moons=[], towns=[], city=None))
                if b.get("hollow"):
                    worlds[-1]["hollow"] = True
            else:
                which[i] = which[b["moon"]]
                worlds[which[i]]["moons"].append(b["kind"])
        stations, belts = [], []
        for p in u.spots(s.id):
            if p.dock:
                stations.append(dict(name=p.name, kind=p.kind, world=which[p.body]))
                if p.kind == "factory":
                    stations[-1]["makes"] = [w[0][5:] for w in p.works]
            elif p.kind == "town" and s.bodies[p.body]["moon"] < 0:
                w = worlds[which[p.body]]
                if p.has.get("city") and w["city"] is None:
                    w["city"] = p.name
                elif len(w["towns"]) < MOST_TOWNS:
                    w["towns"].append(p.name)
            elif p.kind == "belt" and p.body < 0:
                belts.append(max(p.has, key=p.has.get))
        systems.append(dict(name=s.name, at=[round(v, 3) for v in s.xy], owner=s.owner, star=s.star,
                            danger=round(s.danger, 2), worlds=worlds, stations=stations, belts=belts,
                            capital=u.capital.get(s.owner) == s.id))
        links |= {(min(s.id, g), max(s.id, g)) for g in s.gates if not u.systems[g].inside}
    return systems, [list(e) for e in sorted(links)]


def clamp(x, a, b):
    return a if x < a else b if x > b else x


# ------------------------------------------------------------------------------------------------- where things are
@dataclass
class Place:
    """Somewhere to go: a station, a town on a planet, a gate, or a belt of asteroids."""
    id: str
    name: str
    kind: str  # outpost, refinery, port, yard, citadel, town, gate, belt
    system: int
    at: tuple  # on the chart
    owner: str = ""
    body: int = -1  # the one it's at (or stands on)
    way: tuple = ()  # a town's: from its planet's middle, the planet's own axes
    size: int = 1
    seed: int = 0
    to: int = -1  # a gate's: the system beyond
    has: dict = field(default_factory=dict)  # a belt's: what can be mined, and how much of it is that
    works: list = field(default_factory=list)  # [kind, how far on (s), whose]
    stock: dict = field(default_factory=dict)
    room: dict = field(default_factory=dict)
    wants: list = field(default_factory=list)
    hull: float = 1.0
    known: bool = False
    style: str = ""  # how it's built, if whoever has it didn't build it
    was: str = ""  # a ruin's or a site's (procibattle.founding): the kind it was, or is going to be
    built: float = 1.0  # and how much of it there is
    slips: list = field(default_factory=list)  # your yard's: ["build" or "study", kind, style, seconds left, of, 0]

    @property
    def looks(self):
        """How it's built (hifi.hulls.STYLES)."""
        if arcology.KIND in (self.kind, self.was):
            return arcology.STYLE
        return self.style or FACTIONS.get(self.owner, FACTIONS["league"])["style"]

    @property
    def market(self):
        return bool(self.room)

    @property
    def dock(self):
        return self.kind in STATIONS or self.kind == anchorage.KIND

    def fill(self, g):
        return clamp(self.stock.get(g, 0) / max(1.0, self.room.get(g, 1.0)), 0.0, 1.0)

    def price(self, g, side="mid", dn=0.0):
        """A tonne of it here; side "buy" is what you pay, "sell" what you're paid. dn: tonnes more or less there."""
        if g not in self.room:
            return 0.0
        f = clamp((self.stock.get(g, 0) + dn) / max(1.0, self.room[g]), 0.0, 1.0)
        base = GOODS[g][1] * (1.62 - 1.24 * f)
        return base * {"mid": 1.0, "buy": 1.035, "sell": 0.965}[side]

    def quote(self, g, n, side):
        """What n tonnes come to: the price moves as they go."""
        s = -1 if side == "buy" else 1
        return n * (self.price(g, side) + self.price(g, side, s * n)) / 2


@dataclass
class System:
    id: int
    name: str
    star: str
    xy: tuple
    owner: str
    danger: float
    bodies: list = field(default_factory=list)  # dicts: name, kind, seed, at, true, gravity, air, day, axis, moon
    gates: list = field(default_factory=list)  # the systems it's joined to
    places: list = field(default_factory=list)  # ids
    seen: bool = False
    held: float = 0.0  # how long somebody's fleet has stood here unopposed
    by: str = ""
    taken: bool = False  # in a war
    inside: bool = False  # it's the inside of a world (procibattle.hollow)

    def space(self):
        """Its deepspace.Space, the star first."""
        if self.inside:
            space = ds.Space([ds.Body(self.name, true=1.2e5, small=1.2e5, gravity=0.0, star=True)])
            space.wall = hollow.WALL
            return space
        out = [ds.Body(self.name, true=2.4e8, gravity=0.0, star=True)]
        for b in self.bodies:
            out.append(
                ds.Body(b["name"], b["at"], b["true"], gravity=b["gravity"], air=b["air"], day=b["day"], axis=b["axis"],
                        kind=b["kind"], seed=b["seed"]))
        return ds.Space(out)


# ------------------------------------------------------------------------------------------------- who's about
@dataclass
class Agent:
    """A ship, or several together, on its way somewhere or busy there."""
    id: int
    job: str  # trade, mine, patrol, fleet, raid, courier, mark (a job's quarry)
    faction: str
    wing: list  # the classes in it, the leader first
    name: str
    system: int
    here: str  # the place it left, or is at
    to: str = ""  # the place it's going to in this system
    t0: float = 0.0
    t1: float = 0.0
    goal: str = ""  # the place it's going to in the end
    cargo: dict = field(default_factory=dict)
    hold: float = 0.0
    hull: float = 1.0
    plan: dict = field(default_factory=dict)
    own: int = 0  # one of your ships' ids
    seed: int = 0

    @property
    def kind(self):
        return self.wing[0]

    def strength(self):
        return self.hull * sum((ds.CLASSES[k]["hull"] + ds.CLASSES[k]["shield"]) / 1000.0 for k in self.wing)


@dataclass
class Craft:
    """A ship of yours."""
    id: int
    kind: str
    style: str
    name: str
    system: int
    place: str = ""  # where it's docked, or ""
    at: tuple = ()  # else where it is
    hull: float = 1.0
    cargo: dict = field(default_factory=dict)
    fit: dict = field(default_factory=dict)  # FITTINGS: steps
    order: str = "stay"
    paint: int = 0
    agent: int = 0  # while it goes about by itself
    earned: float = 0.0
    missiles: int = 8
    drones: dict = field(default_factory=dict)  # DRONES: how many
    flights: dict = field(default_factory=dict)  # "kind:job": how many of them go and do it (procibattle.drones)
    crew: list = field(default_factory=list)  # procibattle.crew.Hand: whoever sails in her
    wing: int = 0  # 1 to 6, or 0: none, with you (procibattle.fleets)
    task: str = ""  # what she's been told, while she follows you (fleets.TASKS)
    to: object = None  # and whom, or where
    aboard: int = 0  # the carrier she's aboard
    home: int = 0  # and the one she flies from
    hired: float = 0.0  # a mercenary's, till then
    prize: bool = False  # claimed when nobody was in her: she fetches less
    left: list = field(default_factory=list)  # what was aboard her when you left her
    made: float = -1e9  # when she last built a drone
    pad: int = 0  # which of the Prometheus's pads she's on, aboard her; 0: in the pocket (procibattle.prometheus)
    held = None  # the ship a suit of Genome Corp's has in its arms (procibattle.genomeships)
    know = {}  # what research has found out (You.tech: the universe sees to it)
    hurt_at: float = 0.0  # when one of Genome Corp's was last hurt, and what its hull was (procibattle.colossus)
    seen: float = 1.0
    builds: str = ""  # a construction ship's: the site she's at work on
    habit: str = ""  # what she does when she's nothing else to do (procibattle.holdings)
    base: str = ""  # the station of yours she belongs to
    worn: float = 1.0  # what's left of everything she could do when she was new (procibattle.workships)
    dock: dict = field(default_factory=dict)  # what a salvager has in hers
    lent: bool = False  # the harbour's: a scout with no guns, that can't be sold, for whoever has nothing left

    def step(self, what):
        """How far a fitting's gone, and what's been learnt of it: three levels of that are worth a step."""
        return self.fit.get(what, 0) + self.know.get(what, 0) / 3

    @property
    def guns(self):
        """How many fixed guns and turrets she has."""
        return (0, 0) if self.lent else SHIPS.get(self.kind, NOTHING)[2:4]

    @property
    def room(self):
        return SHIPS.get(self.kind, NOTHING)[0] * (1 + 0.25 * self.step("hold")) * self.worn

    @property
    def bays(self):
        """How many drones she can carry."""
        n = BAYS[ds.spec_of(self.kind)["size"]] * (
            3 if ds.base(self.kind) in BERTHS else 1) if self.kind != prometheus.KIND else prometheus.BAYS
        return prototypes.bays(self.kind, n) if "!" in self.kind else designing.bays(self.kind, n)

    @property
    def load(self):
        return sum(self.cargo.values())

    def spec(self):
        """What its deepspace.Ship is made with."""
        s, hands = ds.spec_of(self.kind), self.skill("pilot")
        e, w = (1 + 0.12 * self.step("engine")) * (1 + 0.08 * hands) * self.worn, self.worn
        return genomeships.with_held(self, colossus.spec_with(
            self.kind, self.style, dict(push=tuple(p * e for p in s["push"]), fast=s["fast"] * e,
                    agile=s["agile"] * w * (1 + 0.06 * self.step("engine")) * (1 + 0.2 * hands),
                    stride=s["stride"] * (1 + 0.3 * self.step("drive")) * w,
                    hull=s["hull"] * (1 + 0.2 * self.step("hull")) * w,
                    shield=s["shield"] * (1 + 0.25 * self.step("shield")) * w)))

    @property
    def yours(self):
        """Whether she's yours to sell, fly and fit out."""
        return not self.lent and not self.hired

    def worth(self):
        if not self.yours:
            return 0.0
        fitted = 1 + sum(FITTINGS[f][1] * n * (n + 1) / 2 for f, n in self.fit.items())
        return SHIPS.get(self.kind, NOTHING)[1] * fitted * self.worn + sum(
            DRONES[k][1] * n for k, n in self.drones.items())

    def skill(self, job):
        """How well her crew do a job, 0 to 1."""
        return crew.skill(self, job) if self.crew else 0.0

    @property
    def hurts(self):
        """How many times what her guns would do bare."""
        by_hand = (1 + 0.18 * self.step("guns")) * (1 + 0.4 * self.skill("gunner"))
        return self.worn * by_hand * prototypes.hurts(self.kind) * (
            colossus.trait(self.style)[4] if self.kind == "colossus" else 1.0)


@dataclass
class You:
    name: str = "Captain"
    money: float = 6000.0
    system: int = 0
    place: str = ""  # docked at
    ship: int = 1  # the one you fly
    ships: list = field(default_factory=list)
    likes: dict = field(default_factory=dict)  # each people's opinion of you, -1 to 1
    jobs: list = field(default_factory=list)
    found: list = field(default_factory=list)  # keys of what's been scanned or discovered
    tally: dict = field(default_factory=dict)  # what you've done, how often
    pack: dict = field(default_factory=dict)  # what you carry on foot (procibattle.outland)
    looks: dict = field(default_factory=lambda: dict(people="human", role="pilot", seed=1))
    at: tuple = ()  # where, in flight
    more: dict = field(default_factory=dict)  # anything a game wants kept
    designs: list = field(default_factory=list)  # what you can build (procibattle.designing): [{"kind", "style"}]
    lore: float = 0.0  # know-how, for research
    tech: dict = field(default_factory=dict)  # designing.TECHS: levels
    study: list = field(default_factory=list)  # what's being looked into: [tech, seconds left, of how many]


class Universe(crew.Crews, fleets.Wings, bailing.Lifeboats, founding.Founders,
               designing.Designers, prototypes.Provers, realm.Realms, holdings.Holdings, mechs.Machines,
               genomeships.Lineage, workships.Workers, strongholds.Founded, arcology.Arcologies, emporium.Emporia,
               lodgings.Lodgings, cybernetics.Surgeons, robots.Robots, raceways.Racing, features.Switches,
               hollow.Hollows, prometheus.Flagship, anchorage.Anchorages, clans.Clans):
    """See the module doc. size: how many systems."""
    _watched = 0.0
    heard = None  # a game's own: called with whatever's noted, (kind, key, how many)
    ask = None  # ask(die, live): when you'd die, a game may offer a way out of it (else die() is called at once)
    shared = None  # the procibattle.convoy.Convoy, when friends are in it too
    _public = False  # whether what's said is everybody's news

    def __init__(self, seed=0, size=14, name="Captain", start="league", plan=None):
        plan = {**PLAN, **(plan or {})}
        self.seed, self.time, self.news, self.live = seed, 0.0, [], set()
        self.rng = random.Random(f"universe-{seed}")
        self.systems, self.places, self.agents = [], {}, {}
        self.next, self.boards, self.wars = 1, {}, []
        self.feel = {}
        sides = [f for f in FACTIONS if f != "you"]
        for a in sides:
            for b in sides:
                if a < b:
                    v = -1.0 if a in NOBODYS or b in NOBODYS else FEELINGS.get((a, b), FEELINGS.get((b, a), 0.0))
                    self.feel[f"{a}|{b}"] = v
        self._due = {"make": 0.0, "think": 0.0, "politics": 45.0, "crew": 0.0}
        self.purse = {f: 4.0e6 for f in PEOPLES}
        self.politics, self.grows = bool(plan["politics"]), plan["systems"] is None
        if plan["systems"] is not None:
            self._by_hand(plan["systems"], plan["links"])
            start = self.systems[0].owner or start
        else:
            self._lay_out(max(4, size), start)
        for s in self.systems:
            s.danger = min(1.0, s.danger * plan["danger"])
        home = [self.places[p] for p in self.systems[0].places]
        port = next((p.id for test in (lambda p: p.kind == "port", lambda p: p.dock, lambda p: p.kind == "town")
                     for p in home if test(p)))
        self.you = You(name=name, place=port, likes={f: 0.0 for f in sides})
        self._wear()
        cybernetics.settings(self).update(plan["cyber"])
        for what in plan["off"]:
            self.turn(what, False)
        self.you.likes.update({start: 0.15, "reavers": -1.0, "grey": -1.0, "engine": -0.2 if start != "engine"
                               else 0.15})
        for k, v in plan["likes"].items():
            self.you.likes[k] = float(v)
        self.you.money, self.next = float(plan["money"]), 1
        for kind in plan["ships"]:
            c = Craft(self.next, kind, FACTIONS[start]["style"], plan["ship"], 0, port)
            if self.next > 1:
                c.name = Names(self.rng.randrange(1 << 30), "grand").word()
            else:
                c.fit, c.cargo = dict(plan["fit"]), {g: float(n) for g, n in plan["cargo"].items()}
            self.you.ships.append(c)
            self.next += 1
        self.you.pack.update(plan["pack"])
        self.you.designs = self.first_designs(FACTIONS[start]["style"], plan["ships"])
        for a, b in plan["wars"]:
            k = "|".join(sorted((a, b)))
            self.wars.append(k)
            self.feel[k] = -0.8
        self._know(0)
        if self.grows and len(self.systems) >= 4:
            self._first_clans()
        for _ in range(len(self.systems) * 9):
            self._crew()
        if self.allows("cities") and self.grows:
            self._raise_cities()
        for s, h in zip(self.systems, plan["systems"] or ()):  # (or those you said)
            tops = [i for i, b in enumerate(s.bodies) if b["moon"] < 0]
            for i, w in zip(tops, h.get("worlds") or ()):
                if w.get("city") is not None:
                    self.raise_city(s, i, name=w["city"])
        for _ in range(30):  # (so that there's traffic about from the start)
            self._agents(20.0)
            self.time += 20.0
            self._make(20.0)
        if plan["systems"] is None:
            if len(self.systems) >= 4:
                self._hide_hollow()
        else:
            for s, h in zip(self.systems, plan["systems"]):
                tops = [i for i, b in enumerate(s.bodies) if b["moon"] < 0]
                for i, w in zip(tops, h.get("worlds") or ()):
                    if w.get("hollow"):
                        self._hide_hollow((s.id, i))
        if self.hollow:
            self.hollow["set"].update(plan["hollow"])
        self.news = [(self.time, "You have a ship, a berth and a little money.")]

    # ------------------------------------------------------------------ making it
    def _by_hand(self, systems, links):
        """The systems of a plan."""
        r, fresh = self.rng, self._namer()
        self.capital, hands = {}, [{**SYSTEM, **deepcopy(h)} for h in systems]
        for i, h in sorted(enumerate(hands), key=lambda e: not e[1]["capital"]):  # (or the first there is)
            if h["owner"]:
                self.capital.setdefault(h["owner"], i)
        for i, h in enumerate(hands):
            owner = h["owner"]
            danger = (0.05 if i == 0 else 0.15 if self.capital.get(owner) == i else 0.4 if owner else 0.9)
            s = System(i, h["name"] or fresh(FACTIONS[owner]["names"] if owner else "hard"),
                       h["star"] or r.choice(STARS), tuple(map(float, h["at"])), owner,
                       danger if h["danger"] is None else float(h["danger"]))
            s.gates = sorted({b if a == i else a for a, b in links if i in (a, b)})
            self.systems.append(s)
        for s, h in zip(self.systems, hands):
            self._furnish(s, fresh, self.capital.get(s.owner) == s.id, h)
        self._factories([s for s, h in zip(self.systems, hands) if h["stations"] is None], fresh)
        if any(h["belts"] is None for h in hands):
            self._sources()
        for s in self.systems:
            for q in s.places:
                self._fit_out(self.places[q])

    def _worlds(self, s, worlds):
        """A system's worlds and moons, as a plan has them."""
        r, turn, far = self.rng, self.rng.uniform(0, 6.28), 6.5e7
        for i, w in enumerate(worlds):
            w = {**WORLD, **w}
            turn += 2.4 + r.uniform(-0.5, 0.5)
            far = far * (r.uniform(1.18, 1.42) if i else 1.0) + (2.2e7 if "giant" in w["kind"] else 0.0)
            at = (math.sin(turn) * far, r.uniform(-0.05, 0.05) * far, math.cos(turn) * far)
            name, k = w["name"] or f"{s.name} {ROMAN[i]}", len(s.bodies)
            s.bodies.append(self._body(name, w["kind"], at))
            for m, kind in enumerate(w["moons"]):
                a, d = r.uniform(0, 6.28), (1.5e7 + 1.1e7 * m) * (2.0 if "giant" in w["kind"] else 1.0)
                mat = ds.add(at, (math.sin(a) * d, r.uniform(-0.2, 0.2) * d, math.cos(a) * d))
                s.bodies.append(self._body(f"{name} {'abc'[m]}", kind, mat, k))

    def _namer(self):
        r = self.rng
        names, used = Names(r.randrange(1 << 30), "grand"), set()

        def fresh(style=None):
            src = names if style is None else Names(r.randrange(1 << 30), style)
            for _ in range(40):
                w = src.word()
                if w not in used and 3 < len(w) < 10:
                    used.add(w)
                    return w
            used.add(w := f"{src.word()} {len(used)}")
            return w

        return fresh

    def _lay_out(self, n, start):
        r = self.rng
        fresh, pts = self._namer(), []
        for i in range(n):
            best = None
            for _ in range(60):
                p = (r.uniform(-1, 1) * (1 + n * 0.03), r.uniform(-1, 1) * (0.7 + n * 0.02)) if i else (0.0, 0.0)
                d = min((math.dist(p, q) for q in pts), default=9)
                if best is None or d > best[0] and d < 0.62 or best[0] > 0.62 > d > 0.3:
                    best = d, p
            pts.append(best[1])
        links = set()
        joined = {0}
        while len(joined) < n:  # near ones first, so that all can be reached
            a, b = min(((a, b) for a in joined for b in range(n) if b not in joined),
                       key=lambda e: math.dist(pts[e[0]], pts[e[1]]))
            links.add((min(a, b), max(a, b)))
            joined.add(b)
        for a in range(n):
            for b in sorted(range(n), key=lambda b: math.dist(pts[a], pts[b]))[1:3]:
                if sum(a in e for e in links) < 4 and sum(b in e for e in links) < 4:
                    links.add((min(a, b), max(a, b)))
        # who lives where: capitals far from each other, then whoever's nearest
        order = [start] + [f for f in PEOPLES if f != start]
        caps = {start: 0}
        for f in order[1:]:
            left = [i for i in range(n) if i not in caps.values()]
            if not left:
                break
            caps[f] = max(
                left, key=lambda i: min(math.dist(pts[i], pts[c]) for c in caps.values()) + r.uniform(0, 0.25) -
                (0.35
                 if FEELINGS.get((start, f), FEELINGS.get((f, start), 0)) > 0.3 else 0) * math.dist(pts[i], pts[0]))
        self.capital = caps
        for i in range(n):
            mine = next((f for f, c in caps.items() if c == i), None)
            near = min(caps, key=lambda f: math.dist(pts[i], pts[caps[f]]) + r.uniform(0, 0.2))
            owner = mine or (near if r.random() < 0.86 else "")
            danger = 0.05 if i == 0 else 0.15 if mine else r.uniform(0.2, 0.9) if owner else 0.95
            s = System(i, fresh(FACTIONS[owner]["names"] if owner else "hard"),
                       r.choice(STARS[:3] if i else STARS[:1]) if r.random() < 0.8 else r.choice(STARS), pts[i], owner,
                       danger)
            s.gates = [b if a == i else a for a, b in sorted(links) if i in (a, b)]
            self.systems.append(s)
        for s in self.systems:
            self._furnish(s, fresh, s.id in caps.values())
        self._factories(self.systems, fresh)
        self._sources()
        for s in self.systems:
            for q in s.places:
                self._fit_out(self.places[q])

    def _factories(self, systems, fresh):
        """Factories among some systems, so that everything there is to make is made somewhere."""
        homes = [s for s in systems if s.owner]
        if not homes:
            return
        r, goods = self.rng, [k[5:] for k in LINES]
        r.shuffle(goods)
        n = max(math.ceil(len(goods) / MOST_LINES), round(len(homes) * 0.6))
        order = sorted(homes, key=lambda s: (s.id not in self.capital.values(), r.random()))
        for i in range(n):
            q = [goods[(i * MOST_LINES + j) % len(goods)] for j in range(MOST_LINES)]
            self._station(order[i % len(order)], "factory", fresh, makes=list(dict.fromkeys(q)))

    def _sources(self):
        """Every ore's in some belt, if there are any belts."""
        belts = [p for p in self.places.values() if p.kind == "belt" and p.body < 0]
        for g in (*ORES, "ice") if belts else ():
            if not any(p.has.get(g, 0) >= 0.1 for p in belts):
                min(belts, key=lambda p: (p.has.get(g, 0) > 0, len(p.has))).has[g] = 0.2

    def _station(self, s, kind, fresh, name="", i=None, owner=None, at=None, makes=()):
        """A new station in a system, round one of its bodies (or anywhere: at)."""
        r = self.rng
        i = r.randrange(len(s.bodies)) if i is None else i
        if at is None:
            b, j = s.bodies[i], sum(self.places[q].dock for q in s.places)
            w = ds.unit((r.uniform(-1, 1), r.uniform(-0.3, 0.3), r.uniform(-1, 1)))
            at = ds.add(b["at"], w, b["true"] / ds.SHRINK + r.uniform(1.1e6, 2.4e6) + j * 2.0e5)
        word = founding.WORD[kind]
        owner = s.owner or "combine" if owner is None else owner
        nm = fresh(FACTIONS[owner]["names"] if owner in FACTIONS else "hard")
        p = self._place(s, kind, name or (f"{word} {nm}" if kind == "port" else f"{nm} {word}"), at, owner, i)
        if makes:
            p.works = [["line_" + g, r.uniform(0, 40), ""] for g in makes[:MOST_LINES]]
        return p

    def _furnish(self, s, fresh, capital, hand=None):
        """A system's planets, moons, belts, stations, towns and gates. hand: what a plan says of it."""
        r, hand = self.rng, hand or SYSTEM
        home, worlds = s.id == 0, hand["worlds"]
        n = 4 if home else r.randrange(3, 6)
        roman, far, turn = ROMAN, 6.5e7, r.uniform(0, 6.28)
        if worlds is not None:
            self._worlds(s, worlds)
            n = 0
        inner, outer = ["lava", "desert", "arid", "barren", "toxic",
                        "crystal"], ["ice", "barren", "crystal", "gas_giant", "ice_giant", "tundra"]
        warm = ["terran", "ocean", "jungle", "desert", "tundra", "toxic"]
        for i in range(n):
            t = i / max(1, n - 1)
            kind = "terran" if home and i == 1 else "gas_giant" if home and i == 3 else r.choice(
                inner if t < 0.3 else warm if t < 0.65 else outer)
            if capital and i == 1:
                kind = {"grown": "jungle", "cut": "crystal", "engine": "lava",
                        "aumbrel": "ocean"}.get(s.owner, "terran")
            turn += 2.4 + r.uniform(-0.5, 0.5)
            far *= r.uniform(1.18, 1.42) if i else 1.0
            far += 2.2e7 if "giant" in kind else 0.0
            at = (math.sin(turn) * far, r.uniform(-0.05, 0.05) * far, math.cos(turn) * far)
            b = self._body(f"{s.name} {roman[i]}", kind, at)
            s.bodies.append(b)
            k = len(s.bodies) - 1
            for m in range(r.choice([0, 1, 1]) if "giant" not in kind else r.randrange(1, 4)) if not (
                    home and i == 1) else range(1):
                a, d = r.uniform(0, 6.28), (1.5e7 + 1.1e7 * m) * (2.0 if "giant" in kind else 1.0)
                mat = ds.add(at, (math.sin(a) * d, r.uniform(-0.2, 0.2) * d, math.cos(a) * d))
                s.bodies.append(
                    self._body(f"{b['name']} {'abc'[m]}", r.choice(["barren", "ice", "barren", "arid", "crystal"]), mat,
                               k))
        solid = [i for i, b in enumerate(s.bodies) if b["true"] < 2e7]
        # stations
        kinds = (["port", "yard", "refinery", "outpost"] + (["citadel"] if s.owner not in ("combine", ) else ["port"])
                 if capital else r.sample(["port", "refinery", "outpost", "outpost", "refinery"], r.randrange(2, 4))
                 if s.owner else ["outpost"] * r.randrange(0, 2))
        names, mains = [""] * len(kinds), [i for i, b in enumerate(s.bodies) if b["moon"] < 0]
        if hand["stations"] is not None:
            stations = [{**STATION, **q} for q in hand["stations"]]
            kinds, names = [q["kind"] for q in stations], [q["name"] for q in stations]
        for j, kind in enumerate(kinds):
            i = (mains[min(stations[j]["world"], len(mains) - 1)] if hand["stations"] is not None else
                 min(1, len(s.bodies) - 1) if home and kind == "port" and j == 0 else r.randrange(len(s.bodies)))
            self._station(s, kind, fresh, names[j], i,
                          makes=stations[j]["makes"] if hand["stations"] is not None else ())
        # towns
        for i, w in zip(mains, worlds or ()):
            for q, name in enumerate({**WORLD, **w}["towns"]):
                self._town(s, i, 4 if capital and q == 0 else r.choice([1, 2, 2, 3]), fresh, name)
        for i in solid if worlds is None else ():
            b = s.bodies[i]
            nice = b["kind"] in SAFE
            m = (3 if home and i == 1 else r.randrange(2, 4) if capital and nice else
                 r.randrange(0, 3) if nice else r.randrange(0, 2)) if (s.owner) else int(r.random() < 0.3)
            for q in range(m):
                self._town(s, i, 4 if capital and i == 1 and q == 0 else 3 if home and q == 1 else 0, fresh)
        # belts, and clouds of gas at the giants
        m = 1 + (r.random() < 0.6) if not home else 2
        for q in range(m if hand["belts"] is None else len(hand["belts"])):
            a, d = r.uniform(0, 6.28), r.uniform(7.0e7, 1.6e8)
            main = (hand["belts"][q] if hand["belts"] is not None else
                    "ore" if home and q == 0 else r.choice(["ore", "ore", "copper", "nickel", "silica", "ice"]))
            has = {main: 0.5}
            for g in r.sample([g for g in BELTS if g not in (main, "rock")], 3):
                has[g] = r.choice([0.1, 0.15, 0.25])
            has.setdefault("rock", 0.2)
            word = {"ore": "Shoals", "ice": "Drift", "silica": "Glitter", "copper": "Embers", "nickel": "Reef",
                    "rock": "Rubble"}[main]
            self._place(s, "belt", f"{fresh()} {word}", (math.sin(a) * d, r.uniform(-1, 1) * 1.5e7, math.cos(a) * d),
                        "", -1, has=has)
        for i, b in enumerate(s.bodies):
            if "giant" in b["kind"]:
                at = ds.add(b["at"], (1.0, 0.1, 0.0), b["true"] / ds.SHRINK + 3.0e6)
                self._place(s, "belt", f"{b['name']} Skim", at, "", i, has={"gas": 0.8, "ice": 0.2})
        edge = max(ds.size(b["at"]) for b in s.bodies) * 1.12
        for g in s.gates:
            o = self.systems[g]
            a = math.atan2(o.xy[0] - s.xy[0], o.xy[1] - s.xy[1])
            self._place(s, "gate", f"{o.name} Gate", (math.sin(a) * edge, 0.0, math.cos(a) * edge), "", -1, to=g)

    def _town(self, s, i, size, fresh, name=""):
        """A town somewhere on a world. size 0: any."""
        r, b = self.rng, s.bodies[i]
        a, y = r.uniform(0, 6.28), r.uniform(-0.55, 0.55)
        w = (math.sin(a) * math.sqrt(1 - y * y), y, math.cos(a) * math.sqrt(1 - y * y))
        size = size or r.choice([1, 1, 2, 2, 3])
        self._place(s, "town", name or fresh(FACTIONS[s.owner]["names"] if s.owner else "clipped"),
                    ds.add(b["at"], w, b["true"] / ds.SHRINK), s.owner or "combine", i, way=w, size=size)

    def _body(self, name, kind, at, moon=-1):
        r = self.rng
        if "giant" in kind:
            true, g, air = (r.uniform(4.5e7, 6.5e7) if kind == "gas_giant" else r.uniform(2.0e7, 3.0e7)), 14.0, 0.0
        else:
            true = r.uniform(4.6e6, 7.2e6) if moon < 0 else r.uniform(0.9e6, 2.6e6)
            g = 9.6 * (true / 6.3e6) * r.uniform(0.9, 1.1) if moon < 0 else r.uniform(1.4, 4.2)
            air = float(AIR.get(kind, 0)) * (1.0 if moon < 0 else 0.5)
        return dict(name=name, kind=kind, seed=r.randrange(1, 10000), at=tuple(at), true=true, gravity=g, air=air,
                    day=r.uniform(2700, 6000), axis=ds.unit((r.uniform(-0.3, 0.3), 1.0, r.uniform(-0.3,
                                                                                                  0.3))), moon=moon)

    def _place(self, s, kind, name, at, owner, body, **more):
        n = len(s.places)
        tail = self.shared.tail if self.shared is not None else ""
        while (i := f"{s.id}.{n}{tail}") in self.places:  # (one may have gone, or come from elsewhere)
            n += 1
        self.places[i] = Place(i, name, kind, s.id, tuple(at), owner, body, seed=self.rng.randrange(1, 9999), **more)
        s.places.append(i)
        return self.places[i]

    def _fit_out(self, p):
        """What a place makes, stores and wants."""
        r = self.rng
        kinds = {
            "outpost": ["purifier", "smelter", "line_energy"],
            "refinery": ["refinery", "smelter", "purifier", "line_energy"],
            "port": ["foundry", "fab", "lab", "kitchen", "atelier"], "yard": ["press", "foundry", "press"],
            "citadel": ["armoury", "press"], "factory": list(LINES),
            "genome": ["line_construction"], "town": ["farm", "farm", "kitchen", "lab", "atelier", "foundry", "fab"]
        }.get(p.kind)
        if p.kind == anchorage.KIND:
            self._anchor_works(p)
            self._stores(p)
            for g in p.room:
                p.stock[g] = p.room[g] * r.uniform(0.2, 0.6)
        if kinds is None:
            return
        if p.kind == arcology.KIND:
            if p.owner != "you" and not p.has.get("modules"):
                p.has["modules"] = arcology.some_modules(p.seed)
            self._arc_opens(p)
            self._lines_there(p)
        n = {"genome": 1, "outpost": 1, "refinery": 2, "port": 2, "yard": 2, "citadel": 2, "factory": 3,
             "town": p.size}[p.kind]
        if not p.works and p.kind != arcology.KIND:
            p.works = [[k, r.uniform(0, 40), ""] for k in r.sample(kinds, min(n, len(kinds)))]
        if p.kind == "town" and not any(w[0] == "farm" for w in p.works):
            p.works[0][0] = "farm"
        self._stores(p)
        for g in p.room:
            p.stock[g] = p.room[g] * r.uniform(0.2, 0.75)

    def _stores(self, p):
        big = {"outpost": 260, "refinery": 520, "port": 700, "yard": 700,
               "citadel": 900, "factory": 900}.get(p.kind, 160 + 150 * p.size)
        if p.kind == arcology.KIND:
            big = 900 + 500 * self.has_module(p, "stores")
        if p.kind == anchorage.KIND:
            big = 400 + 600 * anchorage.count(p, "stores")
        keep = {}
        for k, _, _ in p.works:
            for g in (*WORKS[k][0], *WORKS[k][1]):
                keep[g] = big
        for g in EATS:
            keep.setdefault(g, big * 0.5)
        if p.kind in ("yard", "citadel", "genome", anchorage.KIND):
            for g in FITS_OUT:
                keep.setdefault(g, big * (2.2 if g in ("construction", "manufacture") else 0.6))
        if p.kind in ("port", "town"):
            keep.setdefault("relics", 40)
        if p.dock:
            keep.setdefault("scrap", big * 0.3)
        if p.kind in ("outpost", "refinery", anchorage.KIND):  # (whatever miners bring in)
            for g in ORES:
                keep.setdefault(g, big * 0.6)
        takes = {g for k, _, _ in p.works for g in WORKS[k][0]}
        gives = {g for k, _, _ in p.works for g in WORKS[k][1]}
        p.wants = sorted((takes | set(EATS)
                          | (set(FITS_OUT) if p.kind in ("yard", "citadel", "genome") else set())) - gives)
        for g, v in keep.items():
            fine = {"raw": 1.4, "made": 1.0, "fine": 0.5, "found": 0.3}[GOODS[g][2]]
            p.room[g] = round(v * fine)
            p.stock.setdefault(g, 0.0)

    # ------------------------------------------------------------------ finding things out
    system = property(lambda self: self.systems[self.you.system])
    ship = property(lambda self: next(c for c in self.you.ships if c.id == self.you.ship))

    def craft(self, i):
        return next((c for c in self.you.ships if c.id == i), None)

    def feeling(self, a, b):
        return 1.0 if a == b else self.feel.get(f"{min(a, b)}|{max(a, b)}", 0.0)

    def _shift(self, a, b, d):
        if a != b and a in FACTIONS and b in FACTIONS and a not in NOBODYS and b not in NOBODYS:
            k = f"{min(a, b)}|{max(a, b)}"
            if k in self.feel:
                self.feel[k] = clamp(self.feel[k] + d, -1.0, 1.0)

    def at_war(self, a, b):
        return "|".join(sorted((a, b))) in self.wars

    def hostile(self, a, b):
        """Whether two would fight on sight ("you" is you)."""
        if a == b:
            return False
        if "you" in (a, b):
            return self.you.likes.get(b if a == "you" else a, 0.0) < FOE or self.at_war(a, b) or "grey" in (a, b)
        return a in NOBODYS or b in NOBODYS or self.at_war(a, b)

    def regard(self, f):
        """What a people thinks of you, -1 to 1 (your own think the world of you)."""
        return 1.0 if f == "you" else self.you.likes.get(f, 0.0)

    def seize(self, p, told=False):
        """A station is yours, by force. told: its people have thought what they think of you already."""
        old = p.owner
        if old == "you":
            return
        p.style, p.owner, p.known, p.hull = p.looks, "you", True, max(0.1, p.hull)
        if not told:
            self.liked(old, -0.25)
        self.boards.pop(p.id, None)
        self.say(f"{p.name} is yours.")
        self.note("seize", p.kind)

    def standing(self, f):
        """What a people calls you."""
        if f == "you":
            return "in charge"
        v = self.you.likes.get(f, 0.0)
        return [name for low, name in RANKS if v >= low][-1]

    def liked(self, f, d):
        """A people's opinion of you changes; those they're at odds with see it the other way, a little."""
        if f not in self.you.likes or f in NOBODYS:
            return
        d *= 1.0 if d < 0 else 1.0 - 0.6 * max(0.0, self.you.likes[f])
        self.you.likes[f] = clamp(self.you.likes[f] + d, -1.0, 1.0)
        for g in PEOPLES:
            if g != f and self.feeling(f, g) < -0.3:
                self.you.likes[g] = clamp(self.you.likes[g] - d * 0.3, -1.0, 1.0)

    def route(self, a, b, who=None):
        """The systems from a to b, both included, or None. who: not through where they'd be shot at."""
        back, line = {a: None}, [a]
        for i in line:
            if i == b:
                break
            for g in self.systems[i].gates:
                o = self.systems[g].owner
                if g not in back and not (who and g != b and o and self.hostile(who, o)):
                    back[g] = i
                    line.append(g)
        if b not in back:
            return self.route(a, b) if who else None
        out = [b]
        while back[out[-1]] is not None:
            out.append(back[out[-1]])
        return out[::-1]

    def gate(self, a, b):
        """The gate in system a that leads to b."""
        return next(p for p in (self.places[i] for i in self.systems[a].places) if p.kind == "gate" and p.to == b)

    def spots(self, system=None, *kinds):
        """The places of a system (yours, unless it's said), of some kinds."""
        s = self.systems[self.you.system if system is None else system]
        return [self.places[i] for i in s.places if not kinds or self.places[i].kind in kinds]

    def markets(self, near=None, hops=2, who=None):
        """Markets within some jumps of a system, that would have somebody's ship in."""
        ok, line = {near: 0}, [near]
        for i in line:
            if ok[i] < hops:
                for g in self.systems[i].gates:
                    if g not in ok:
                        ok[g] = ok[i] + 1
                        line.append(g)
        return [p for i in line for p in self.spots(i) if p.market and not (who and self.hostile(who, p.owner))]

    def where(self, a):
        """Where an agent is on the chart just now."""
        p = self.places[a.here].at
        if not a.to or self.time >= a.t1:
            return self.places[a.to].at if a.to else p
        q = self.places[a.to].at
        k = clamp((self.time - a.t0) / max(1.0, a.t1 - a.t0), 0.0, 1.0)
        k = k * k * (3 - 2 * k)
        side = ds.cross(ds.unit(ds.sub(q, p)), (0.0, 1.0, 0.0))  # (a bow in it: not through what's between)
        return ds.add(ds.add(p, ds.sub(q, p), k), side, math.sin(k * math.pi) * (4.0e6 + 1.0e6 * (a.id % 7)))

    def about(self, at, reach, system=None):
        """The agents within reach of a place in a system: [(how far, agent)]."""
        s = self.you.system if system is None else system
        out = [(math.dist(self.where(a), at), a) for a in self.agents.values() if a.system == s]
        return sorted([e for e in out if e[0] < reach], key=lambda e: e[0])

    @property
    def leads(self):
        """Whether what goes on by itself in the galaxy goes on in this program (and isn't told by a friend's)."""
        return self.shared is None or self.shared.hosting

    def _comes_in(self, n):
        """Money from what's everybody's: each has a share."""
        if self.shared is not None:
            n *= self.shared.share
            self.shared.owe(n)
        self.you.money = max(0.0, self.you.money + n)

    def say(self, text):
        self.news.append((self.time, text))
        if self._public and self.shared is not None:
            self.shared.tell(text)
        del self.news[:-120]

    def _know(self, i):
        s = self.systems[i]
        if not s.seen:
            s.seen = True
            if i:
                self.note("system", str(i))
        for p in self.spots(i):
            if p.kind != "town" or p.owner == s.owner:
                p.known = True

    # ------------------------------------------------------------------ time
    def step(self, dt):
        """Time goes by: works work, ships go about, peoples think. Any dt; big ones are cut up."""
        while dt > 0:
            d = min(dt, 5.0)
            dt -= d
            self.time += d
            for c in self.you.ships:
                c.know = self.you.tech
            due = self._due
            due["think"] += d
            due["make"] += d
            due["politics"] += d
            due["crew"] += d
            if due["think"] >= 1.0:
                self._agents(due["think"])
                due["think"] = 0.0
            if due["make"] >= 10.0:
                self._public = self.leads
                self._make(due["make"])
                self._public = False
                self._research(due["make"])
                due["make"] = 0.0
            if due["crew"] >= 6.0:
                if self.leads:
                    self._crew()
                due["crew"] = 0.0
            if due["politics"] >= 60.0:
                if self.leads:
                    self._public = True
                    self._politics()
                    self._rule(due["politics"])
                    self._public = False
                due["politics"] = 0.0
            self._watched += d
            if self._watched >= 5.0:
                self._watch(self._watched)
                self._fleet_watch(self._watched)
                self._prove(self._watched)
                self._parcels_step()
                self._lodgings_step()
                self._robots_step(self._watched)
                self._holdings_step(self._watched)
                self._docks_step(self._watched)
                if self.leads:
                    self._public = True
                    self._strongholds_step(self._watched)
                    self._arcology_step(self._watched)
                    self._anchorages_step(self._watched)
                    self._clans_step(self._watched)
                    self._hollow_step(self._watched)
                    self._public = False
                self._regrow()
                self._watched = 0.0
            for j in [j for j in self.you.jobs if j.get("until") and self.time > j["until"]]:
                self.drop(j, "Too late")

    def _make(self, dt):
        for p in self.places.values():
            if not p.room:
                continue
            if not self.leads:  # (all but what you've had laid down there yourself)
                if p.slips:
                    self._slips(p, dt)
                continue
            for w in p.works:
                takes, gives, long = WORKS[w[0]]
                if any(p.stock.get(g, 0) < n
                       for g, n in takes.items()) or all(p.stock.get(g, 0) >= p.room[g] for g in gives):
                    continue
                w[1] += dt * min(1.0, 0.5 + 0.6 * p.hull) * arcology.quality(p)
                while w[1] >= long and all(p.stock.get(g, 0) >= n for g, n in takes.items()):
                    w[1] -= long
                    gain = sum(n * p.price(g) for g, n in gives.items()) - sum(n * p.price(g) for g, n in takes.items())
                    for g, n in takes.items():
                        p.stock[g] -= n
                    for g, n in gives.items():
                        p.stock[g] = min(p.room[g], p.stock.get(g, 0) + n)
                    if w[2] == "you" and p.owner != "you":  # (at your own places the goods are yours)
                        self.you.money += max(40.0, gain * 1.5)
                        self.you.tally["works"] = self.you.tally.get("works", 0) + max(40.0, gain * 1.5)
                    elif w[2][:1] == "#" and p.owner != "you" and self.shared is not None:  # (a friend's)
                        self.shared.owe(max(40.0, gain * 1.5), w[2])
            size = p.size if p.kind == "town" else 1.2
            for g, n in EATS.items():
                p.stock[g] = max(0.0, p.stock[g] - n * size * dt / 60.0)
            for g, room in p.room.items():  # and what goes by without being seen
                level = 0.62 if g not in p.wants else 0.30
                if p.owner == "you":  # (what your places have was made there, or brought)
                    break
                p.stock[g] += (level * room - p.stock[g]) * min(1.0, dt / 2400.0)
            p.hull = min(1.0, p.hull + dt / 1800.0 * self.peace(p))
            if p.slips:
                self._slips(p, dt)

    def fought(self, p, n):
        """There's fighting by a place (n of 1 is a fierce battle): it's slow to build and to mend for some time."""
        some = self.you.more.setdefault("fought", {})
        some[p.id] = [min(1.0, self.trouble(p) + n), self.time]
        if len(some) > 60:
            del some[min(some, key=lambda k: some[k][1])]

    def trouble(self, p):
        """How bad it has been there of late, 0 to 1."""
        n, t = self.you.more.get("fought", {}).get(p.id, (0.0, 0.0))
        return n * math.exp((t - self.time) / 900.0)

    def peace(self, p):
        """How fast a place is built and mended, for what it would be in peace."""
        return 1.0 - 0.8 * self.trouble(p)

    # ------------------------------------------------------------------ what flies
    def _new(self, job, faction, wing, here, **more):
        r = self.rng
        i, self.next = self.next, self.next + 1
        word = Names(r.randrange(1 << 30), FACTIONS[faction]["names"]).word()
        a = Agent(i, job, faction, list(wing), more.pop("name", word), self.places[here].system, here,
                  seed=r.randrange(1, 9999), **more)
        a.hold = min(sum(SHIPS[k][0] for k in wing), workships.MOST_HOLD.get(job, 1e9))
        self.agents[i] = a
        return a

    def _crew(self):
        """New ships, where there are fewer than there should be."""
        r = self.rng
        s = r.choice(self.systems)
        if s.owner == "grey":
            return
        here = [a for a in self.agents.values() if a.plan.get("home") == s.id]
        marks = [p for p in self.spots(s.id) if p.market]
        if s.owner and marks:
            jobs = [a.job for a in here]
            rich = FACTIONS[s.owner]["trade"]
            capital = self.capital.get(s.owner) == s.id
            most = self.realm["fleets"] if s.owner == "you" else 1 + round(2 * FACTIONS[s.owner]["warlike"])
            at = r.choice(marks).id
            home, was = {"home": s.id}, len(self.agents)
            if self._builders(s, jobs, at):
                pass
            elif self._police(s, jobs, at):
                pass
            elif jobs.count("trade") < round(3 + 2 * rich + 2 * capital):
                self._new("trade", s.owner, self._work_wing(s, "trade"), at, plan=home)
            elif jobs.count("mine") < 2 + capital:
                self._new("mine", s.owner, self._work_wing(s, "mine"), at, plan=home)
            elif jobs.count("patrol") < 1 + round(2 * capital + FACTIONS[s.owner]["warlike"]):
                self._new(
                    "patrol", s.owner,
                    r.choice([["corvette", "fighter", "fighter"], ["fighter", "fighter", "interceptor"],
                              ["gunship", "interceptor", "interceptor"], ["frigate", "fighter"]]), at, plan=home)
            elif self._workers(s, jobs, at):
                pass
            elif capital and jobs.count("fleet") < most:
                yard = next((p for p in marks if self.is_yard(p)), marks[0])
                if s.owner == "you" and (not self.is_yard(yard) or self.you.money < realm.FLEET):
                    pass
                elif yard.stock.get("plates", 0) > 30 and yard.stock.get("arms", 0) > 12:
                    if s.owner == "you":
                        self.you.money -= realm.FLEET
                        self.say(f"A fleet of yours has left {yard.name}.")
                    yard.stock["plates"] -= 30
                    yard.stock["arms"] -= 12
                    self._new(
                        "fleet", s.owner,
                        r.choice([["cruiser", "destroyer", "frigate", "fighter", "fighter", "fighter"],
                                  ["carrier", "frigate", "frigate"] + ["fighter"] * 4 + ["bomber"] * 2,
                                  ["destroyer", "destroyer", "frigate", "corvette", "corvette"],
                                  ["dreadnought", "destroyer", "frigate", "frigate", "gunship"]] +
                                 [["bearer", "colossus", "destroyer", "frigate", "fighter", "fighter"]] *
                                 (0 if not self.allows("giants") else
                                  2 if any(self.at_war(s.owner, f) for f in PEOPLES) else 1)), yard.id, plan=home)
            if len(self.agents) > was:  # (built somewhere, out of something)
                yard = next((p for p in self.places.values() if p.kind == "yard" and p.owner == s.owner), None)
                for g, n in build_cost(next(reversed(self.agents.values())).kind).items() if yard else ():
                    yard.stock[g] = max(0.0, yard.stock.get(g, 0.0) - n * 0.4)
        if self.has_clans:
            return self._clans_crew(s)
        raiders = [a for a in self.agents.values() if a.job == "raid" and a.system == s.id]
        reach = self.reaving(s)
        if r.random() < s.danger * 0.8 * reach and len(raiders) < 1 + round(3 * s.danger * reach):
            spots = self.spots(s.id, "belt", "gate")
            if spots:
                self._new(
                    "raid", "reavers",
                    r.choice([["interceptor", "interceptor"], ["fighter", "interceptor"], ["corvette", "fighter"],
                              ["fighter", "fighter", "bomber"], ["gunship", "fighter", "fighter"]] +
                             [[workships.POCKET]] * (s.danger > 0.5 and self.allows("works"))),
                    r.choice(spots).id, plan={"home": s.id})

    def _send(self, a, place):
        """Off to a place, through the gates if it's in another system."""
        a.goal = place
        p = self.places[place]
        if p.system == a.system:
            a.to = place
        else:
            way = self.route(a.system, p.system, "you" if a.own else a.faction)
            if not way or len(way) < 2:
                a.goal = a.to = ""
                return False
            a.to = self.gate(a.system, way[1]).id
        far = math.dist(self.places[a.here].at, self.places[a.to].at)
        slow = max(ds.CLASSES[k]["stride"] for k in a.wing[:1])
        a.t0, a.t1 = self.time, self.time + 40.0 + far / (slow * 0.55)
        return True

    def _agents(self, dt):
        for a in list(self.agents.values()):
            if a.id not in self.agents or a.id in self.live and a.plan.get("busy"):
                continue
            if self.shared is not None:
                if not self.shared.runs(a):
                    continue
                self._public = not a.own
            if a.to:
                if self.time < a.t1:
                    continue
                if a.id in self.live and not a.plan.get("there"):  # (a real one gets there when it gets there)
                    if self.time < a.t1 + 240:
                        continue
                a.plan.pop("there", None)
                a.here, a.to = a.to, ""
                g = self.places[a.here]
                if g.kind == "gate" and a.goal != g.id:  # through it
                    came = a.system
                    a.system = g.to
                    a.here = self.gate(g.to, came).id
                    self.live.discard(a.id)
                    self._send(a, a.goal)
                    continue
            if a.goal and a.here != a.goal:
                self._send(a, a.goal)
                continue
            a.goal = ""
            if a.plan.get("clan") and self._clan_home(a):
                continue
            if self.time < a.plan.get("until", 0.0):
                self._stay(a, dt)
                continue
            getattr(self, "_job_" + a.job, self._job_wait)(a)
        if self.leads:
            self._public = True
            self._battles(dt)
        self._public = False

    def _wait(self, a, s):
        a.plan["until"] = self.time + s

    def _job_wait(self, a):
        c = self.craft(a.own) if a.own else None
        if c is not None and self.places[a.here].dock:  # (one of yours is in: she can be had there)
            return self.recall(c)
        self._wait(a, 60.0)

    def _stay(self, a, dt):
        if a.job == "mine" and a.plan.get("dig"):
            room = a.hold - sum(a.cargo.values())
            g = a.plan["dig"]
            a.cargo[g] = a.cargo.get(g, 0) + min(room, dt * a.hold / 110.0)
            if room <= 0.5:
                a.plan["until"] = 0.0

    def _unload(self, a):
        """Sells what it brought, as far as there's room; gives what it came to."""
        p, got, sold = self.places[a.here], 0.0, {}
        for g, n in list(a.cargo.items()):
            if g not in p.room:
                continue
            m = min(n, max(0.0, p.room[g] - p.stock[g]))
            if m > 0:
                got += p.quote(g, m, "sell")
                p.stock[g] += m
                a.cargo[g], sold[g] = n - m, m
            if a.cargo[g] < 0.01:
                del a.cargo[g]
        if got and a.own:
            c = self.craft(a.own)
            if c:
                fee = 0.3 * (1 + 0.5 * c.skill("purser"))  # (and a haulier's fee)
                got += sum(fee * GOODS[g][1] * n for g, n in sold.items())
                self.learn(c, "purser", min(20.0, got / 2000))
                c.earned += got
                self.you.money += got
        elif got and p.owner == "you":  # (and they pay you for the use of it)
            self.you.money += got * boarding.DUES
            self.you.tally["dues"] = self.you.tally.get("dues", 0) + got * boarding.DUES
        elif got and p.owner in self.purse:
            self.purse[p.owner] += got * 0.02
        return got

    def _job_trade(self, a):
        p = self.places[a.here]
        if a.cargo:
            if p.market:
                self._unload(a)
            if a.cargo:  # somewhere that wants it
                g = max(a.cargo, key=a.cargo.get)
                best = [
                    q for q in self.markets(a.system, 2, "you" if a.own else a.faction)
                    if g in q.room and q.fill(g) < 0.9 and q.id != a.here
                ]
                if best:
                    self._send(a, max(best, key=lambda q: q.price(g)).id)
                else:
                    a.cargo.clear()
                return self._wait(a, 20.0)
        if not p.market:
            near = self.markets(a.system, 1, "you" if a.own else a.faction)
            if near:
                self._send(a, self.rng.choice(near).id)
            return self._wait(a, 25.0)
        best = self.deal(p, a.hold, "you" if a.own else a.faction, self.you.money if a.own else 1e9, 2,
                         0.3 if a.own else 0.0)
        if best is None:
            near = [q for q in self.markets(a.system, 1, "you" if a.own else a.faction) if q.id != p.id]
            if near and self.rng.random() < 0.6:
                self._send(a, self.rng.choice(near).id)
            return self._wait(a, 40.0)
        g, n, q, _ = best
        cost = p.quote(g, n, "buy")
        p.stock[g] -= n
        a.cargo[g] = a.cargo.get(g, 0) + n
        if a.own:
            self.you.money -= cost
            self.craft(a.own).earned -= cost
        self._send(a, q)
        self._wait(a, 25.0)

    def deal(self, p, hold, who="you", money=1e9, hops=2, fee=0.0):
        """The best thing to buy at a place and sell somewhere near: (good, tonnes, place id, gain), or None."""
        best = None
        near = [q for q in self.markets(p.system, hops, who) if q.id != p.id]
        if len(near) > 14:
            near = self.rng.sample(near, 14)
        for g in p.room:
            have = p.stock[g] - (0.25 * p.room[g] if g in p.wants else 0.0)
            if have < 2 or g in arcology.PLAN_OF and p.owner == "you" and (
                    strongholds.is_one(p) or p.kind in (arcology.KIND, anchorage.KIND)):  # (it builds with those)
                continue
            for q in near:
                if g not in q.room:
                    continue
                n = min(hold, have, (q.room[g] - q.stock[g]) * 0.7, money * 0.8 / max(1.0, p.price(g, "buy")))
                if n < 2:
                    continue
                gain = q.quote(g, n, "sell") - p.quote(g, n, "buy") + fee * GOODS[g][1] * n
                gain *= 1.0 if q.system == p.system else 0.6
                if gain > 60 and (best is None or gain > best[3]):
                    best = g, n, q.id, gain
        return best

    def _job_mine(self, a):
        p = self.places[a.here]
        if sum(a.cargo.values()) > a.hold * 0.6:
            if p.market and self._unload(a) and sum(a.cargo.values()) < a.hold * 0.5:
                return self._wait(a, 20.0)
            g = max(a.cargo, key=a.cargo.get)
            best = [
                q for q in self.markets(a.system, 1, "you" if a.own else a.faction)
                if g in q.room and q.fill(g) < 0.95 and q.id != a.here
            ]
            if best:
                self._send(a, max(best, key=lambda q: q.price(g) * (1.0 if q.system == a.system else 0.8)).id)
            else:
                a.cargo.clear()
            return self._wait(a, 15.0)
        if p.kind == "belt":
            r = self.rng.random() * sum(p.has.values())
            for g, w in p.has.items():
                r -= w
                if r <= 0:
                    break
            a.plan["dig"] = g
            return self._wait(a, 120.0)
        a.plan.pop("dig", None)
        belts = [q for i in [a.system] + self.systems[a.system].gates for q in self.spots(i, "belt")]
        here = [q for q in belts if q.system == a.system]
        if belts:
            self._send(a, self.rng.choice(here if here and self.rng.random() < 0.85 else belts).id)
        self._wait(a, 10.0)

    def _job_patrol(self, a):
        """Round the places of its system, and to where there's trouble."""
        side = "you" if a.own else a.faction
        foes = [
            b for b in self.agents.values()
            if b.system == a.system and self.hostile(side, "you" if b.own else b.faction)
        ]
        if foes and self.rng.random() < 0.6:
            b = self.rng.choice(foes)
            self._send(a, b.to or b.here)
        elif a.plan.get("home", a.system) != a.system:
            self._send(a, self.rng.choice(self.spots(a.plan["home"])).id)
        else:
            self._send(a, self.rng.choice(self.spots(a.system)).id)
        self._wait(a, 45.0)
        a.hull = min(1.0, a.hull + 0.15)

    def _lurks(self, system):
        """Where there's somebody to be robbed: belts and gates, or anywhere there is if there's neither."""
        return self.spots(system, "belt", "gate") or self.spots(system) or list(self.places.values())

    def _job_raid(self, a):
        r = self.rng
        prey = [b for b in self.agents.values() if b.system == a.system and b.job in ("trade", "mine", "courier")]
        if prey and r.random() < 0.65:
            b = r.choice(prey)
            self._send(a, b.to or b.here)
        elif r.random() < 0.12:  # (a galaxy of one system has nowhere else to go)
            self._send(a, r.choice(self._lurks(r.choice(self.systems[a.system].gates or [a.system]))).id)
        else:
            self._send(a, r.choice(self._lurks(a.system)).id)
        self._wait(a, 60.0)

    def _job_mark(self, a):
        """Somebody's looking for this one: it keeps about where it is."""
        near = self.spots(a.system, "belt", "gate") or self.spots(a.system)
        if self.rng.random() < 0.3 and not a.plan.get("sit"):
            self._send(a, self.rng.choice(near).id)
        self._wait(a, 150.0)

    def _job_fleet(self, a):
        foes = [f for f in PEOPLES if self.at_war(f, a.faction)]
        if a.faction != "you" and self.at_war("you", a.faction):
            foes.append("you")
        a.hull = min(1.0, a.hull + 0.08)
        spot = self._fleet_goal(a) if a.hull > 0.5 else None
        if spot is not None:
            if a.here != spot.id:
                self._send(a, spot.id)
                return self._wait(a, 20.0)
            return self._wait(a, 40.0)
        if a.faction == "you":  # (they go where they're sent, and nowhere else)
            foes = []
        if foes and a.hull > 0.5:
            goals = [s for s in self.systems if s.owner in foes and s.id not in self.capital.values() and not s.inside]
            mine = [s for s in self.systems if s.owner == a.faction and s.by and s.by != a.faction]
            goals = mine or goals
            if goals:
                goals.sort(key=lambda s: len(self.route(a.system, s.id) or range(99)))
                s = goals[0]
                spot = next((p for p in self.spots(s.id) if p.dock), None) or self._lurks(s.id)[0]
                if a.here != spot.id:
                    self._send(a, spot.id)
                    return self._wait(a, 20.0)
                return self._wait(a, 40.0)
        home = self.capital.get(a.faction, a.system)
        if a.system != home:
            self._send(a, (self.spots(home, "yard", "citadel", "port") or self.spots(home))[0].id)
        else:
            self._send(a, self.rng.choice([p for p in self.spots(home) if p.kind != "belt"] or self._lurks(home)).id)
        self._wait(a, 120.0)

    # ------------------------------------------------------------------ fights nobody's there to see
    def _battles(self, dt):
        at = {}
        for a in self.agents.values():
            if a.id not in self.live:
                at.setdefault(a.to if a.to and self.time > a.t1 - 30 else a.here if not a.to else "", []).append(a)
        at.pop("", None)
        for spot, who in at.items():
            if len(who) < 2 and self.places[spot].owner == "" or not any(b.job in ARMED for b in who):
                continue
            armed = {a.id: a.strength() * (1.0 if a.job in ARMED else 0.12) for a in who}
            for a in who:
                foes = [b for b in who if self.hostile("you" if a.own else a.faction, "you" if b.own else b.faction)]
                if foes:
                    b = min(foes, key=lambda b: b.strength())
                    k = 1.0 if a.own else self.dents(b)
                    b.hull -= dt * k * armed[a.id] / max(0.3, b.strength() / max(0.05, b.hull)) / 60.0 / 4.0
                    b.plan["hit"] = "you" if a.own else a.faction
            p = self.places[spot]
            if p.dock or p.kind == "town":  # the place's own guns
                for b in who:
                    if self.hostile(p.owner, "you" if b.own else b.faction) and p.hull > 0.3:
                        k = 1.0 if p.owner == "you" else self.dents(b)
                        b.hull -= dt * k * (6.0 if p.kind != "citadel" else 60.0) * self.battery(p) / max(
                            0.3,
                            b.strength() / max(0.05, b.hull)) / 240.0
                        b.plan["hit"] = p.owner
                        p.hull = max(0.2, p.hull - dt * b.strength() / 60000.0 * self.shot_at(p))
                        self.fought(p, dt / 1500.0)
                if p.dock and p.hull <= 0.3:
                    self._shelled(p, who, dt)
            for a in who:
                if a.hull <= 0:
                    self.lost(a, a.plan.get("hit", ""))

    def lost(self, a, by=""):
        """An agent (or its number) is destroyed. by: whose doing it was ("you", a people)."""
        a = self.agents.pop(a if isinstance(a, int) else a.id, None)
        if a is None:
            return
        self.live.discard(a.id)
        self._was_lost(a)
        if a.plan.get("clan"):
            self.clan_lost(a.plan["clan"], len(a.wing), by)
        elif by == "reavers" and self.has_clans:
            self.clan_robs(a)
        if a.own:
            c = self.craft(a.own)
            if c is not None:
                self._gone(c)
        elif a.job == "fleet" and by:
            who = "you" if by == "you" else FACTIONS[by]["name"] if by in FACTIONS else by
            whose = FACTIONS[a.faction]["name"]
            self.say(f"A fleet of {whose} is destroyed in {self.systems[a.system].name}, by {who}.")
        elif by == "reavers" and a.system == self.you.system:
            self.say(f"Reavers have taken the {a.name}, near {self.places[a.here].name}.")
        if by in PEOPLES and a.faction in PEOPLES:
            self._shift(by, a.faction, -0.01)
        return a

    # ------------------------------------------------------------------ peoples
    def _politics(self):
        r = self.rng
        here = [f for f in PEOPLES if f in self.capital]
        pairs = [(a, b) for i, a in enumerate(here) for b in here[i + 1:]] if self.politics else []
        for a, b in pairs:
            k = f"{min(a, b)}|{max(a, b)}"
            start = FEELINGS.get((a, b), FEELINGS.get((b, a), 0.0))
            heat = (FACTIONS[a]["warlike"] + FACTIONS[b]["warlike"]) / 2
            touch = any(self.systems[g].owner == b for s in self.systems if s.owner == a for g in s.gates)
            at_war = k in self.wars
            d = r.gauss(0, 0.024) + (start - self.feel[k]) * 0.03 - (0.012 * heat
                                                                     if touch else 0.0) + (0.014 if at_war else 0.0)
            self.feel[k] = clamp(self.feel[k] + d, -1.0, 1.0)
            if not at_war and self.feel[k] < WAR and (touch or r.random() < 0.3) and \
                    sum("you" not in w.split("|") for w in self.wars) < 3:
                self.wars.append(k)
                self.feel[k] = min(self.feel[k], -0.7)
                self.say(f"War: {FACTIONS[a]['name']} and {FACTIONS[b]['name']}.")
            elif at_war and self.feel[k] > PEACE:
                self.wars.remove(k)
                self.feel[k] = -0.05
                self.say(f"Peace between {FACTIONS[a]['name']} and {FACTIONS[b]['name']}.")
        for s in self.systems:  # whose is it now?
            fleets = [a for a in self.agents.values() if a.system == s.id and a.job == "fleet"]
            sides = {a.faction for a in fleets}
            foes = {f for f in sides if s.owner and self.at_war(f, s.owner)}
            safe = s.owner in sides or s.id in self.capital.values() or s.owner == "you" and self._yours_there(s)
            if foes and not safe:
                f = sorted(foes)[0]
                s.held = s.held + 60.0 if s.by == f else 60.0
                s.by = f
                if s.held == 60.0:
                    self.say(f"{FACTIONS[f]['name']} fleets have entered {s.name}.")
                if s.held >= 900.0:
                    self.say(f"{s.name} has fallen to {FACTIONS[f]['name']}.")
                    self._falls(s, f)
                    self.note("annex" if f == "you" else "fell", str(s.id))
            else:
                s.held, s.by = max(0.0, s.held - 60.0), s.by if s.held > 60 else ""
        for f, v in self.you.likes.items():  # old quarrels fade, down to a shrug
            if f not in NOBODYS and v < -0.05:
                self.you.likes[f] = v + 0.002

    # ------------------------------------------------------------------ you: trade
    def buy(self, g, n):
        """Tonnes bought, where you're docked."""
        p, c = self.places.get(self.you.place), self.ship
        if p is None or g not in p.room or g not in p.stock:
            return 0
        n, _ = self.take_on(p, g, min(n, c.room - c.load))
        if n:
            c.cargo[g] = c.cargo.get(g, 0) + n
        return n

    def sell(self, g, n):
        """Credits got for some of what's in your hold."""
        p, c = self.places.get(self.you.place), self.ship
        if p is None or g not in p.room:
            return 0.0
        n, got = self.hand_over(p, g, min(n, c.cargo.get(g, 0)))
        if n > 0:
            c.cargo[g] -= n
            if c.cargo[g] < 0.01:
                del c.cargo[g]
        return got

    @property
    def haggle(self):
        """What your pursers get you: a share off what you buy, and on what you sell."""
        return 0.03 * self.ship.skill("purser")

    def hand_over(self, p, g, n):
        """Goods sold to a place by whoever brings them: (tonnes, credits)."""
        n = min(n, max(0, p.room.get(g, 0) - p.stock.get(g, 0)))
        got = p.quote(g, n, "sell") * (1 + self.haggle) if n > 0 and p.owner != "you" else 0.0  # (it's your store)
        self.learn(self.ship, "purser", min(20.0, got / 2000))
        if n > 0:
            p.stock[g] += n
            self.you.money += got
            self.you.tally["traded"] = self.you.tally.get("traded", 0) + got
            self.liked(p.owner, min(0.01, got / 4.0e6))
        return n, got

    def take_on(self, p, g, n):
        """Goods bought from a place, as far as they and your money go: (tonnes, credits)."""
        n = min(n, p.stock.get(g, 0))
        less = 1 - self.haggle if p.owner != "you" else 0.0
        while n > 0 and p.quote(g, n, "buy") * less > self.you.money:
            n -= max(1, n // 12)
        n = int(max(0, n))
        cost = p.quote(g, n, "buy") * less if n else 0.0
        self.you.money -= cost
        if n:
            p.stock[g] -= n
        return n, cost

    def gain(self, g, n, craft=None):
        """Something taken aboard (mined, found, picked up): what there was room for."""
        c = craft or self.ship
        n = min(n, c.room - c.load)
        if n > 0:
            c.cargo[g] = c.cargo.get(g, 0) + n
        return max(0.0, n)

    # ------------------------------------------------------------------ you: ships and works
    def for_sale(self, p):
        """[(class, price)] at a yard, a port or a town with one: what's sold to somebody they know that well."""
        v = self.regard(p.owner)
        if v < -0.1 or p.owner == "you":  # (your own yards build: procibattle.designing)
            return []
        yours = [d["kind"] for d in self.you.designs if designing.is_own(d["kind"])] if p.kind == "yard" else []
        sells = {"yard": list(SHIPS) + yours, "citadel": ["corvette", "gunship", "frigate", "destroyer"]
                 }.get(p.kind, ["scout", "shuttle", "interceptor", "fighter", "courier", "miner", "freighter"]
                       if p.kind == "port" or p.size >= 2 else ["scout", "shuttle"])
        need = {"S": -0.1, "M": 0.05, "L": 0.3, "XL": 0.5, "XXL": 0.7}
        low = {"constructor": 0.3}  # (it isn't a warship)
        rare = self.prototype_for_sale(p)
        only = [("marauder", SHIPS["marauder"][1])] if self.marauder_at() is p else []
        if p.kind == "yard" and v >= 0.3 and p.owner in PEOPLES and self.allows("giants"):  # (each its own)
            only += [(k, SHIPS[k][1] * (1.0 - 0.08 * v)) for k in ("bearer", "colossus")]
        if p.kind == "yard" and self.allows("works"):  # (and what it works with)
            theirs = workships.WORKS.get(p.owner, ())
            only += [(k, SHIPS[k][1] * (1.0 - 0.08 * max(0.0, v))) for k in dict.fromkeys((*theirs, workships.POCKET))
                     if k not in list(SHIPS) and v >= need[ds.CLASSES[k]["size"]] - 0.1]
        return only + ([rare] if rare else []) + [
            (k, SHIPS[k][1] * (1.0 - 0.08 * max(0.0, v)) * (designing.EXTRA if k in yours else 1.0)) for k in sells
            if v >= low.get(k, need[ds.CLASSES[k]["size"]])]

    def marauder_at(self):
        """The port or yard where the Marauder is for sale: her owner's own business, so it's nobody's stock. None while
        she's yours."""
        if any(c.kind == "marauder" for c in self.you.ships) or not self.allows("marauder"):
            return None
        some = [p for p in self.places.values() if p.kind in ("port", "yard") and p.owner not in ("you", *NOBODYS)]
        n = self.you.more.get("marauders", 0)  # (when she's lost, she turns up somewhere else)
        return min(some, key=lambda p: random.Random(f"marauder-{self.seed}-{n}-{p.id}").random(), default=None)

    def short(self, p, what):
        """What a place hasn't enough of to build something (build_cost's names, or tonnes of goods), counting what's in
        your own hold there: {goods: tonnes}."""
        need = build_cost(what) if isinstance(what, str) else what
        mine = self.ship.cargo if self.you.place == p.id else {}
        lack = {g: n - p.stock.get(g, 0.0) - mine.get(g, 0.0) for g, n in need.items()}
        return {g: math.ceil(n) for g, n in lack.items() if n > 0}

    def _use(self, p, need):
        """Takes what's needed from a place's stores, and what they haven't got from your hold."""
        for g, n in need.items():
            here = min(n, p.stock.get(g, 0.0))
            if here:
                p.stock[g] -= here
            if n > here:
                left = self.ship.cargo.get(g, 0.0) - (n - here)
                self.ship.cargo[g] = left
                if left < 0.01:
                    del self.ship.cargo[g]

    def buy_ship(self, kind, name=None):
        """A new ship, waiting at the place you're docked at, if they've the supplies to build one (see short())."""
        p = self.places.get(self.you.place)
        price = dict(self.for_sale(p)).get(kind) if p else None
        rare = prototypes.is_one(kind) or kind == "marauder"  # (it's built already)
        if price is None or price > self.you.money or p.kind == "yard" and not rare and self.short(p, kind):
            return None
        self.you.money -= price
        if kind == "marauder":
            self.you.more["marauders"] = self.you.more.get("marauders", 0) + 1
            c = self._craft(kind, "patched", "Marauder")
            c.system, c.place, c.missiles = p.system, p.id, 4
            return c
        if rare:
            return self.grant(kind)
        if p.kind == "yard":
            self._use(p, build_cost(kind))
        i, self.next = self.next, self.next + 1
        word = name or Names(self.rng.randrange(1 << 30), "grand").word()
        own = self.design(kind) if designing.is_own(kind) else None
        c = Craft(i, kind, own["style"] if own else FACTIONS[p.owner]["style"], word, p.system, p.id)
        self.you.ships.append(c)
        self.note("ship", kind)
        return c

    def sell_ship(self, c):
        """A ship of yours that's docked with you, and isn't the one you came in."""
        if c.id == self.you.ship or c.place != self.you.place or not c.place or c.agent or not c.yours or \
                genome.is_ship(c.kind):
            return 0.0
        for o in self.aboard(c):
            self.unstow(o)
        got = c.worth() * (bailing.PRIZE if c.prize else 0.62) * (0.4 + 0.6 * c.hull)
        self.you.ships.remove(c)
        for h in list(c.crew):  # (those there's room for come to yours; the rest are paid off)
            if self.berths(self.ship, h.job):
                self.ship.crew.append(h)
        self.you.money += got
        return got

    def fitting(self, c, what):
        """What the next step of a fitting costs, or None when there's none."""
        n = c.fit.get(what, 0)
        if what == "drones" and not c.bays:
            return None
        return SHIPS[c.kind][1] * FITTINGS[what][1] * (n + 1) if n < TOP else None

    def fit(self, c, what):
        cost = self.fitting(c, what)
        if cost is None or cost > self.you.money or not c.place:
            return False
        self.you.money -= cost
        c.fit[what] = c.fit.get(what, 0) + 1
        return True

    def sells_drones(self, p):
        """Whether drones can be bought and sold at a place."""
        return p is not None and p.dock and self.regard(p.owner) >= -0.1 and self.allows("drones")

    def buy_drone(self, kind, c=None):
        """A drone for a ship docked where you are (yours, or another of yours), if she has a bay for it."""
        c = c or self.ship
        if not self.sells_drones(self.places.get(self.you.place)) or c.place != self.you.place or \
                sum(c.drones.values()) >= c.bays or self.you.money < DRONES[kind][1] or \
                kind == workships.DRONE and not workships.salvages(c.kind):
            return False
        self.you.money -= DRONES[kind][1]
        self._new_drone(c, kind)
        return True

    @staticmethod
    def _new_drone(c, kind):
        c.drones[kind] = c.drones.get(kind, 0) + 1
        k = f"{kind}:{DRONES[kind][3]}"
        c.flights[k] = c.flights.get(k, 0) + 1

    def sell_drone(self, kind, c=None):
        c = c or self.ship
        if not c.drones.get(kind) or not self.sells_drones(self.places.get(self.you.place)):
            return 0.0
        c.drones[kind] -= 1
        if not c.drones[kind]:
            del c.drones[kind]
        self.you.money += DRONES[kind][1] * 0.6
        return DRONES[kind][1] * 0.6

    def mend(self, c):
        """What repairs and new missiles cost; pay() does it."""
        whole = 0.0 if genome.is_ship(c.kind) else 1 - c.hull  # (those mend themselves, and nobody else can)
        return whole * SHIPS.get(c.kind, NOTHING)[1] * 0.12 + (self.missiles(c) - c.missiles) * 90

    @staticmethod
    def missiles(c):
        if c.lent:
            return 0
        n = {"S": 8, "M": 24, "L": 60, "XL": 120, "XXL": 200}[ds.spec_of(c.kind)["size"]]
        return designing.racks(c.kind, n * (2 if ds.base(c.kind) == "bomber" else 1))

    def pay_mend(self, c):
        cost = self.mend(c)
        if cost > self.you.money:
            return False
        self.you.money -= cost
        c.hull, c.missiles = c.hull if genome.is_ship(c.kind) else 1.0, self.missiles(c)
        return True

    def patch(self, c, most=1e9):
        """Mends a ship with construction supplies from her own hold, up to so many tonnes: what's used."""
        if genome.is_ship(c.kind):
            return 0.0
        whole = max(1.0, build_cost(c.kind)["construction"] * 0.5)  # (for a hull that's all but gone)
        n = min(most, c.cargo.get("construction", 0.0), (1.0 - c.hull) * whole)
        if n > 0:
            c.hull = min(1.0, c.hull + n / whole)
            c.cargo["construction"] -= n
            if c.cargo["construction"] < 0.01:
                del c.cargo["construction"]
        return max(0.0, n)

    def take(self, c):
        """Fly another of your ships: it must be docked where you are."""
        if c.place and c.place == self.you.place and not c.hired and not genome.laid(c):
            c.aboard = c.home = 0
            self.recall(c)
            old, self.you.ship = self.ship, c.id
            old.order = "stay"
            self._change_over(old, c)
            return True
        return False

    def works_for_sale(self, p):
        """[(work, price)] that could be built at a place by somebody its people trust."""
        most = MOST_LINES if p.kind == "factory" else 6
        yours = sum(w[2] == "you" for w in p.works) if p.owner != "you" else 0
        if not p.market or p.kind == anchorage.KIND or self.regard(p.owner) < 0.1 or yours >= 2 or len(p.works) >= most:
            return []
        have = {w[0] for w in p.works}
        kinds = [k for k in WORKS if k not in have and (k != "farm" or p.kind == "town")
                 and k.startswith("line_") == (p.kind == "factory")]
        return [(k, WORK_PRICE[k]) for k in kinds]

    def buy_work(self, kind):
        p = self.places.get(self.you.place)
        price = dict(self.works_for_sale(p)).get(kind) if p else None
        if price is None or price > self.you.money:
            return False
        self.you.money -= price
        p.works.append([kind, 0.0, "you"])
        self._stores(p)
        self.note("work", kind)
        return True

    # ------------------------------------------------------------------ you: orders
    def order(self, c, what):
        """What a ship you aren't flying does: stay, follow, trade, mine, and, with a pilot, patrol, scout, explore.
        One that's to follow you from another system comes to you first."""
        if c.id == self.you.ship or c.hired and what in ("trade", "mine", "stay"):
            return False
        if what in ("patrol", *fleets.AWAY) and not self.piloted(c):
            return False
        if c.aboard:
            if not c.place:
                return False
            self.unstow(c)
        come = what == "follow" and self.system_of(c) != self.you.system
        if come and not self.route(self.system_of(c), self.you.system):
            return False
        c.task, c.to = "", None
        if what in ("trade", "mine") and SHIPS[c.kind][0] < 10:
            return False
        c.order = what
        if what == "build" and not self.places.get(c.builds):
            return False
        if come or what in ("trade", "mine", "patrol", "stay", "build", "go", *fleets.AWAY):
            a = self.agents.get(c.agent)
            if what == "stay" and a is None and c.place:
                return True
            if a is None:
                here = c.place or min(self.spots(c.system), key=lambda p: math.dist(p.at, c.at or p.at)).id
                a = self._new("wait", "league", [c.kind], here, name=c.name, own=c.id, plan={"home": c.system})
                a.cargo, c.cargo = c.cargo, {}
                a.hull, c.agent, c.place = c.hull, a.id, ""
            a.hold = c.room
            a.job = "wait" if what == "stay" else "come" if come else what
            if a.job == "come":
                a.goal = ""
            a.plan["until"] = 0.0
            if what == "stay":
                self._berth(a)
        elif what == "follow":
            self.recall(c)
        return True

    def recall(self, c):
        """It stops going about by itself, wherever it is."""
        a = self.agents.pop(c.agent, None)
        if a is not None:
            c.system, c.at, c.hull = a.system, self.where(a), max(0.05, a.hull)
            p = self.places[a.here]
            c.place = p.id if not a.to and p.dock else ""
            for g, n in a.cargo.items():
                c.cargo[g] = c.cargo.get(g, 0) + n
            self.live.discard(a.id)
        c.agent = 0
        self._with_her(c)

    def followers(self):
        """Your ships that go where you go, and are in your system."""
        return [
            c for c in self.you.ships
            if c.order == "follow" and c.id != self.you.ship and not c.agent and c.system == self.you.system
        ]

    # ------------------------------------------------------------------ you: coming and going
    def docked(self, place):
        """You've come in at a station or a town. What had to be brought there has been."""
        p = self.places[place]
        if self.ship.kind in ("suit", "boarding pod"):
            self.doff(p)
        self.you.place, p.known = p.id, True
        self.ship.place, self.ship.system = p.id, p.system
        for c in self.followers():
            c.place = p.id
            if c.home and self.craft(c.home) is not None:
                self.stow(c, self.craft(c.home))
        for c in [self.ship, *self.followers()]:
            self._with_her(c)
        self._walk_off()
        self.note("visit", p.id)

    def undocked(self):
        for c in [self.ship, *self.followers()]:
            c.place = ""
            self._with_her(c)
        self.you.place = ""

    def jump(self, to):
        """Through a gate, with whoever follows."""
        came = self.you.system
        with_you = self.followers()
        self.you.system = to
        for c in [self.ship, *with_you]:
            c.system = to
            self._with_her(c)
        self.live.clear()
        self._know(to)
        return self.gate(to, came)

    def end(self, die, live, where):
        """You'd die here. die(): what happens then; live(): what does if ask() finds a way out of it. where: whoever
        says so, whose doomed is True for as long as it's not settled."""
        if where.doomed:
            return
        if self.ask is None:
            die()
            return

        def settled(what):
            where.doomed = False
            what()

        where.doomed = True
        self.ask(lambda: settled(die), lambda: settled(live))

    def die(self):
        """Your ship is gone, and what was in her; you're picked up, with less money than you had. You wake where the
        nearest other ship of yours can be had, or are lent a scout if there's none. Gives the place."""
        c = self.ship
        self.you.money -= min(self.you.money * 0.15, 0.1 * SHIPS.get(c.kind, NOTHING)[1])
        self._gone(c)
        for j in [j for j in self.you.jobs if j["goal"]["type"] == "escort" or j.get("cargo")]:
            self.drop(j, "Lost")
        return self.wake()

    def lend(self, p):
        """A harbour lends you a scout."""
        i, self.next = self.next, self.next + 1
        o = Craft(i, "scout", FACTIONS[p.owner or "league"]["style"], "Borrowed Light", p.system, p.id, missiles=0,
                  lent=True)
        self.you.ships.append(o)
        return o

    def wake(self):
        """You come to in a harbour, with the nearest of your ships or one that's lent: gives the place."""
        far = {}
        mine = [o for o in self.you.ships if not o.hired and not genome.laid(o)]
        for o in mine:
            a = self.agents.get(o.agent)
            far[o.id] = len(self.route(self.you.system, a.system if a else o.system) or range(99)), not o.place, o.id
        o = min(mine, key=lambda o: far[o.id], default=None)
        p = self.refuge(self.you.system)
        if o is None:
            o = self.lend(p)
        else:
            self.recall(o)
            home = self.places.get(o.place)
            if home is not None and not self.hostile("you", home.owner):
                p = home
        o.aboard = o.home = 0
        o.order, self.you.ship, self.you.system = "stay", o.id, p.system
        self._know(p.system)
        self.live.clear()
        self.docked(p.id)
        return p

    # ------------------------------------------------------------------ work
    def board(self, p):
        """The jobs to be had at a place: new ones every few minutes."""
        if p.owner == "you":
            return []
        turn = int((self.time + p.seed) // 600)
        old = self.boards.get(p.id)
        if old is None or old["turn"] != turn:
            r = random.Random(f"{self.seed}-{p.id}-{turn}")
            jobs = [
                self._job(p, r, i)
                for i in range(3 + (p.kind in ("port", "citadel")) + (p.kind == "town" and p.size > 1))
            ]
            old = self.boards[p.id] = {"turn": turn, "jobs": [j for j in jobs if j]}
            if len(self.boards) > 40:
                self.boards.pop(next(iter(self.boards)))
        return old["jobs"]

    def _job(self, p, r, i):
        """One: {id, kind, title, text, from, owner, goal {type, key, n, got}, pay, like, until, back, ...}. `back`:
        it's paid when you come back with the news."""
        here, near = self.systems[p.system], self.markets(p.system, 2, p.owner)
        other = [q for q in near if q.id != p.id]
        danger, name = here.danger, FACTIONS[p.owner]["name"]
        kinds = ["deliver", "deliver", "supply", "hunt", "patrol", "scan", "carry"
                 ] + (["mark", "hunt"] if danger > 0.1 else [])
        if any(self.at_war(p.owner, f) for f in PEOPLES):
            kinds += ["war", "war"]
        kind = r.choice(kinds)
        j = dict(id=f"{p.id}-{int(self.time)}-{i}", kind=kind, owner=p.owner, back=False, until=0.0, like=0.03,
                 **{"from": p.id})
        if kind in ("deliver", "carry") and other:
            q = r.choice(other)
            hops = len(self.route(p.system, q.system) or [0]) - 1
            if kind == "deliver":
                n = r.choice([4, 6, 10, 16, 24, 60, 120])
                g = r.choice(["food", "medicine", "parts", "circuits", "luxuries", "water", "arms"])
                j.update(title=f"Take {n} t of {GOODS[g][0].lower()} to {q.name}", cargo=n,
                         goal=self._goal("visit",
                                         q.id), text=f"It's packed and waiting. {q.name} is {self._way(p, q)}.",
                         pay=500 + n * GOODS[g][1] * 0.25 + 900 * hops)
            else:
                m = r.randrange(1, 5)
                who = r.choice([
                    "a surveyor", "a cook", "two engineers", "somebody's grandmother", "a quiet clerk",
                    "a singer and a trunk", "a botanist", "three students"
                ])
                j.update(title=f"Passage to {q.name} for {who}", cargo=m, goal=self._goal("visit", q.id),
                         text=f"They'd like to be there soon, and in one piece. {q.name} is {self._way(p, q)}.",
                         pay=900 + 1300 * hops, until=self.time + 1200 + 600 * hops)
        elif kind == "supply" and p.wants:
            g = min(p.wants, key=lambda g: p.fill(g) + r.uniform(0, 0.4))
            n = r.choice([5, 10, 20, 40])
            j.update(title=f"{p.name} is short of {GOODS[g][0].lower()}",
                     text=f"Bring {n} t, from anywhere, and they'll pay over the price.",
                     goal=self._goal("bring", f"{p.id}:{g}", n), pay=n * GOODS[g][1] * 2.1, good=g)
        elif kind == "hunt":
            n = r.randrange(2, 6)
            j.update(title=f"Reavers in {here.name}",
                     text=f"{name} will pay for {n} of their ships, once they're gone.",
                     goal=self._goal("kill", "reavers", n), pay=1600 * n * (1 + danger), like=0.05)
        elif kind == "patrol":
            spots = r.sample(self.spots(p.system), min(3, len(here.places)))
            j.update(title=f"Look in at {len(spots)} places round {here.name}",
                     text="Fly by " + ", ".join(q.name for q in spots) + ". Within a hundred kilometres will do.",
                     goal=self._goal("pass", [q.id for q in spots], len(spots)), pay=1500 + 700 * len(spots))
        elif kind == "scan":
            s = self.systems[r.choice([p.system, *here.gates])]
            k = r.randrange(len(s.bodies))
            b = s.bodies[k]
            j.update(title=f"Survey {b['name']}", text=f"Scan it from no more than 3 000 km. It's in {s.name}.",
                     goal=self._goal("scan", f"{s.id}:{k}"), pay=1200 + 1000 * (s.id != p.system), back=True)
        elif kind == "mark":
            who = Names(r.randrange(1 << 30), "hard").word()
            wing = r.choice([["corvette", "interceptor"], ["gunship"], ["fighter", "fighter", "interceptor"],
                             ["frigate", "fighter"]])
            j.update(
                title=f"Wanted: {who}",
                text=f"Last seen near {here.name}'s belts, with {len(wing) - 1 or 'no'} others. "
                f"{name} doesn't need them back.", goal=self._goal("mark", who),
                pay=5200 * len(wing) + (16000 if wing[0] == "frigate" else 0), like=0.07, wing=wing)
        elif kind == "war":
            f = next(f for f in PEOPLES if self.at_war(p.owner, f))
            n = r.randrange(3, 8)
            j.update(title=f"Fight for {name}", text=f"{n} ships of {FACTIONS[f]['name']}, wherever you find them.",
                     goal=self._goal("kill", f, n), pay=3200 * n, like=0.08)
        else:
            return None
        j["pay"] = max(300.0, j["pay"])
        j["pay"] = float(round(j["pay"] * (1 + 0.25 * max(0, self.regard(p.owner))) / 10) * 10)
        return j

    @staticmethod
    def _goal(kind, key, n=1):
        return {"type": kind, "key": key, "n": n, "got": 0}

    def _way(self, p, q):
        n = len(self.route(p.system, q.system) or [0]) - 1
        return f"in {self.systems[q.system].name}, {n} jump{'s' * (n != 1)} from here" if n else "in this system"

    def accept(self, j):
        """Take a job on. Gives "" or why it can't be."""
        if len(self.you.jobs) >= 12:
            return "You have enough to do"
        if j.get("cargo"):
            if self.ship.room - self.ship.load - self.held() < j["cargo"]:
                return f"There isn't room for {j['cargo']} t"
        j = dict(
            j, goal=dict(j["goal"],
                         key=list(j["goal"]["key"]) if isinstance(j["goal"]["key"], list) else j["goal"]["key"]))
        if j["kind"] == "mark":
            home = self.places[j["from"]].system
            spots = self.spots(home, "belt") or self._lurks(home)
            a = self._new("mark", "reavers", j["wing"],
                          self.rng.choice(spots).id, name=j["goal"]["key"], plan={"home": -1})
            j["agent"] = a.id
        self.you.jobs.append(j)
        for b in self.boards.values():
            b["jobs"] = [o for o in b["jobs"] if o["id"] != j["id"]]
        return ""

    def held(self):
        """Room taken by what's sealed for others."""
        return sum(j.get("cargo", 0) for j in self.you.jobs)

    def drop(self, j, why=""):
        if j in self.you.jobs:
            self.you.jobs.remove(j)
            self.agents.pop(j.get("agent", -1), None)
            self.liked(j["owner"], -0.03)
            self.say(f"{why or 'Given up'}: {j['title']}.")

    def add_job(self, title, text, kind, goal, pay, owner="league", place="", **more):
        """A job of a game's own: goal is (type, key, how many)."""
        j = dict(id=f"x{self.next}", kind=kind, title=title, text=text, owner=owner, goal=self._goal(*goal),
                 pay=float(pay), back=False, until=0.0, like=0.03)
        j.update(more, **{"from": place or self.you.place})
        self.next += 1
        self.you.jobs.append(j)
        return j

    def note(self, kind, key="", n=1):
        """Something's been done; the jobs it finishes are paid and given back. Kinds the module notes itself: visit,
        kill, mark, ship, work, system; a game's to note: scan, pass, bring (deliver() does) and its own."""
        t = self.you.tally if hasattr(self, "you") else {}
        if kind in designing.KNOWING and hasattr(self, "you"):
            self.you.lore += designing.KNOWING[kind]
        t[kind] = t.get(kind, 0) + n
        if self.heard is not None:
            self.heard(kind, key, n)
        out = []
        if not hasattr(self, "you"):
            return out
        for j in list(self.you.jobs):
            g = j["goal"]
            if j.get("ready"):
                if kind == "visit" and key == j["from"]:
                    out.append(self._paid(j))
                continue
            if g["type"] != kind:
                continue
            if isinstance(g["key"], list):
                if key not in g["key"]:
                    continue
                g["key"].remove(key)
            elif g["key"] not in ("", key):
                continue
            g["got"] = min(g["n"], g["got"] + n)
            if g["got"] >= g["n"]:
                if j["back"]:
                    j["ready"] = True
                    self.say(f"Done: {j['title']}. {self.places[j['from']].name} will pay.")
                else:
                    out.append(self._paid(j))
        return out

    def _paid(self, j):
        if j in self.you.jobs:
            self.you.jobs.remove(j)
        self.you.money += j["pay"]
        self.liked(j["owner"], j["like"])
        self.you.tally["jobs"] = self.you.tally.get("jobs", 0) + 1
        self.learn(self.ship, "", 8)
        self.say(f"Paid {j['pay']:,.0f} for: {j['title']}.")
        return j

    def deliver(self, j):
        """Hand over what a "bring" job asked for: what's in the hold of it, up to what's wanted."""
        g, c = j["goal"], self.ship
        if g["type"] != "bring" or not g["key"].startswith(self.you.place + ":"):
            return 0
        n = min(g["n"] - g["got"], int(c.cargo.get(j["good"], 0)))
        if n > 0:
            c.cargo[j["good"]] -= n
            if c.cargo[j["good"]] < 0.01:
                del c.cargo[j["good"]]
            self.note("bring", g["key"], n)
        return n

    def shot(self, faction, kind, agent=None, died=True):
        """You've hit (or destroyed) somebody's ship: what everyone thinks of it."""
        if not died:
            self.liked(faction, -0.02)
            return []
        size = {"S": 1.0, "M": 1.6, "L": 3.0, "XL": 5.0, "XXL": 8.0}[ds.CLASSES[kind]["size"]]
        out = self.note("kill", faction)
        self._fought(kind)
        if faction == "reavers":
            s = self.system
            if s.owner:
                self.liked(s.owner, 0.006 * size)
            self.you.money += 250 * size
        else:
            if not self.at_war("you", faction):
                self.crime(faction, workships.FINES[ds.CLASSES[kind]["size"]])
            self.liked(faction, -0.04 * size)
            for f in PEOPLES:
                if self.at_war(f, faction):
                    self.liked(f, 0.01 * size)
        a = self.agents.get(agent) if isinstance(agent, int) else agent
        if a is not None and a.job == "mark" and kind == a.wing[0]:
            out += self.note("mark", a.name)
        return out

    # ------------------------------------------------------------------ keeping it
    def to_dict(self):
        return {
            "v": 2, "seed": self.seed, "time": self.time, "next": self.next, "news": [list(n)
                                                                              for n in self.news], "feel": self.feel,
            "politics": self.politics, "grows": self.grows,
            "wars": self.wars, "purse": self.purse, "due": self._due, "capital": self.capital, "boards": self.boards,
            "systems": [asdict(s) for s in self.systems], "places": [asdict(p) for p in self.places.values()],
            "agents": [asdict(a) for a in self.agents.values()], "you": asdict(self.you)
        }

    @classmethod
    def from_dict(cls, d):
        u = cls.__new__(cls)
        u.seed, u.time, u.next, u.live = d["seed"], d["time"], d["next"], set()
        u.news, u.feel, u.wars = [tuple(n) for n in d["news"]], dict(d["feel"]), list(d["wars"])
        u.purse, u._due, u.capital, u.boards = dict(d["purse"]), dict(d["due"]), dict(d["capital"]), dict(d["boards"])
        u.rng, u.politics = random.Random(f"universe-{u.seed}-{u.time}"), d.get("politics", True)
        u.grows = d.get("grows", True)

        def back(kind, e, *points):
            e = dict(e)
            for p in points:
                e[p] = tuple(e[p])
            return kind(**e)

        u.systems = [back(System, s, "xy") for s in d["systems"]]
        for s in u.systems:
            s.bodies = [dict(b, at=tuple(b["at"]), axis=tuple(b["axis"])) for b in s.bodies]
        u.places = {p["id"]: back(Place, p, "at", "way") for p in d["places"]}
        u.agents = {a["id"]: Agent(**a) for a in d["agents"]}
        y = dict(d["you"])
        y["ships"] = [back(Craft, c, "at") for c in y["ships"]]
        for c in y["ships"]:
            c.crew = [crew.Hand(**h) for h in c.crew]
        u.you = back(You, y, "at")
        u._wear()
        if not u.you.designs:  # (from before there were any)
            u.you.designs = u.first_designs(u.you.ships[0].style if u.you.ships else "league")
        if d.get("v", 1) < 2:
            u._more_goods()
        if "cities" not in u.you.more and u.allows("cities") and u.grows and len(u.systems) >= 4:  # (from before)
            u._raise_cities()
        u.you.likes.setdefault("grey", -1.0)
        if "clans" not in u.you.more and u.grows and len(u.systems) >= 4:
            u._first_clans()
        if u.grows and len(u.systems) >= 4:
            u._hide_hollow()
        return u

    def _more_goods(self):
        """A universe from before there were supplies, energy and factories gets them."""
        for p in self.places.values():
            if p.kind == "belt" and p.body < 0:
                for g, w in (("rock", 0.2), ("copper", 0.2), ("nickel", 0.15)):
                    p.has.setdefault(g, w)
        if len(self.systems) >= 4:
            self._factories(self.systems, self._namer())
        for p in list(self.places.values()):
            if p.kind == "factory":
                self._fit_out(p)
            elif p.room:
                was = set(p.stock)
                self._stores(p)
                for g in set(p.room) - was:
                    p.stock[g] = p.room[g] * 0.4
