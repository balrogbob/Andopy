"""The game maker's space mode: the player flies their ship (maker.ships) through a galaxy of star systems that
procibattle.galaxy makes, fights pirates, mines asteroids, docks at stations to trade, repair and refit, and
jumps between systems through warp gates. maker/space_play.py plays it; this module makes what each system
holds and needs no GL.

game.json, mode "space", keeps the game in "space" (its levels are not used):

    galaxy        {"seed", "shape" (spiral, barred, elliptical, ring, irregular, cluster), "systems": 2-60}
    start         the system the player starts in (its index)
    credits       what the player starts with (spent on refits, repairs, ships and blueprints)
    pirates       how many pirates, times the usual (0: none); there are more the further out a system is
    danger        how tough they are near the start (1-5): a step tougher every two jumps out
    style         the pirates' ship style (procibattle.fleet.STYLES: plated, sleek, grown, augmented...)
    ore_price     credits a tonne of ore fetches at a station (mining stations pay half as much again)
    goal          "flagship" (destroy the pirate flagship in the system furthest from the start),
                  "credits" (have goal_credits) or "none"
    intro         the first line on screen; won_text is said when the game is won
    comms         how the comms start: "voices" (default), "subtitles" or "off" (maker/space_play.py)
    trade         {"on", "traders", "police", "systems"}: markets on inhabited worlds, stations and outposts
                  in the belts, mission boards, NPC traders and police (maker/space_trade.py plays them).
                  traders and police are how many, times the usual; systems hand-sets worlds by system
                  index: [{"planets": [{"name", "economy"}], "outposts": [{"name", "economy", "haven"}]}]
                  (None or missing: generated). Economies (ECONOMIES): agricultural, industrial, hightech,
                  mining, trade, haven (pirate hideouts: contraband, and no police)

The player's ship is the "ships" section's player design (a stock scout if there's none), and refits follow
its rules. Stations by their kind: shipyards and trade hubs refit ships and sell the game's designs, mining
stations pay more for ore, research stations sell blueprints (part families not yet unlocked), derelicts
can be salvaged once; every other station repairs and buys ore.

    from andopy_gui.maker import space
    st = space.settings(project)
    plan = space.system(st, 0)         # what's there: name, star, bodies, stations, gates, rocks, pirates
    space.jumps(st)                    # how many jumps each system is from the start
    space.flagship_system(st)          # where the flagship waits (goal "flagship")
    space.docks(plan), space.all_docks(st)   # with trade on: the market places of a system, of the galaxy
"""

import copy
import functools
import json
import math
import random

from andopy_gui.maker.project import (DEFAULTS_SPACE as DEFAULTS, SPACE_ECONOMIES as ECONOMIES,
                                      SPACE_GOALS as GOALS, SPACE_SHAPES as SHAPES, space_settings,
                                      validate_space as validate)

__all__ = ["DEFAULTS", "GOALS", "SHAPES", "ECONOMIES", "SCALE", "ROLES", "settings", "validate", "galaxy", "jumps",
           "flagship_system", "system", "station_role", "pirate_classes", "docks", "all_docks"]

SCALE = 8.0            # a system's layout (about 1000 units across) times this: world units, about metres
STATION_SIZE, GATE_SIZE = 60.0, 55.0
# a station's kind -> what it does
ROLES = {"shipyard": "shipyard", "trade_hub": "shipyard", "mining": "mining", "research": "research",
         "derelict": "derelict", "ring": "port", "spindle": "port", "outpost": "port"}
ROLE_NAMES = {"shipyard": "shipyard: refits and ships", "mining": "mining station: buys ore dear",
              "research": "research station: blueprints", "derelict": "derelict: salvage",
              "port": "port: repairs and buys ore", "outpost": "belt outpost"}
ROCK_KINDS = ("rocky", "carbon", "metallic", "icy")


def settings(project_or_data):
    """The "space" settings of a project (or a game.json dict), filled in."""
    data = project_or_data.data if hasattr(project_or_data, "data") else project_or_data
    return space_settings(data)


def _key(st):
    return json.dumps({k: st.get(k) for k in ("galaxy", "start", "pirates", "danger", "style", "trade")},
                      sort_keys=True)


@functools.lru_cache(maxsize=8)
def _galaxy(seed, shape, count):
    from procibattle import galaxy as G
    return G.generate(shape, seed=seed, count=count)


def galaxy(st):
    """The procibattle Galaxy of these settings (kept: the same settings give the same one)."""
    g = st["galaxy"]
    return _galaxy(int(g.get("seed", 1)), g.get("shape", "cluster"), int(g.get("systems", 8)))


def jumps(st, start=None):
    """How many jumps each system is from start (default the settings' start): a list (None: unreachable)."""
    g = galaxy(st)
    n = len(g.systems)
    start = int(st.get("start", 0)) if start is None else start
    out = [None] * n
    out[start % n] = 0
    todo = [start % n]
    links = {k: [] for k in range(n)}
    for a, b in g.lanes:
        links[a].append(b)
        links[b].append(a)
    while todo:
        k = todo.pop(0)
        for j in links[k]:
            if out[j] is None:
                out[j] = out[k] + 1
                todo.append(j)
    return out


def flagship_system(st):
    """The system furthest (in jumps) from the start: where the pirate flagship waits."""
    d = jumps(st)
    return max(range(len(d)), key=lambda k: (d[k] if d[k] is not None else -1, k))


def station_role(variant):
    return ROLES.get(variant, "port")


def pirate_classes(level):
    """The hull classes pirates fly at a danger level."""
    if level <= 1:
        return ["fighter"]
    if level == 2:
        return ["fighter", "scout", "fighter"]
    if level == 3:
        return ["fighter", "gunship", "scout"]
    if level == 4:
        return ["gunship", "fighter", "gunship", "frigate"]
    return ["gunship", "frigate", "gunship", "frigate", "cruiser"]


def _scaled(p):
    return [round(float(v) * SCALE, 2) for v in p]


@functools.lru_cache(maxsize=32)
def _system(key, k):
    st = json.loads(key)
    g = galaxy(st)
    k %= len(g.systems)
    s = g.system(k)
    rng = random.Random(f"space-system-{st['galaxy']['seed']}-{k}")
    lay = s.layout()
    star = lay[0]
    plan = {"index": k, "name": s.name, "star": {"variant": star["variant"], "seed": star["seed"],
                                                  "size": star["size"] * SCALE, "colour": list(s.star.colour)},
            "sky": {"preset": rng.choice(["deep", "nebula", "dust", "deep", "cluster"]), "seed": s.seed},
            "bodies": [], "stations": [], "gates": [], "belts": [], "rocks": [], "pirates": [],
            "jumps": jumps(st)[k]}
    for b in lay[1:]:
        pos = _scaled(b["pos"])
        pos[1] = round(pos[1] * 0.2, 2)                    # a flatter system: the flight plane is y = 0
        if b["kind"] in ("planet", "moon"):
            plan["bodies"].append({"name": b["name"], "kind": b["kind"], "variant": b["variant"], "seed": b["seed"],
                                   "pos": pos, "size": round(b["size"] * SCALE * 0.6, 2)})
        elif b["kind"] == "station":
            plan["stations"].append({"name": b["name"].replace(" Station", "") + " Station"
                                     if "station" not in b["name"].lower() else b["name"],
                                     "variant": b["variant"], "seed": b["seed"], "pos": [pos[0], 0.0, pos[2]],
                                     "size": STATION_SIZE, "role": station_role(b["variant"])})
        elif b["kind"] == "gate":
            plan["gates"].append({"name": b["name"], "variant": b["variant"], "seed": b["seed"],
                                  "pos": [pos[0], 0.0, pos[2]], "size": GATE_SIZE, "to": b["to"],
                                  "to_name": g.systems[b["to"]]["name"]})
        elif b["kind"] == "belt":
            plan["belts"].append({"radius": round(b["size"]["radius"] * SCALE, 1),
                                  "width": round(b["size"]["width"] * SCALE, 1)})
    if not plan["stations"]:          # somewhere to dock in every system: an outpost by the first gate
        at = plan["gates"][0]["pos"] if plan["gates"] else [600.0, 0.0, 0.0]
        d = math.hypot(at[0], at[2]) or 1.0
        plan["stations"].append({"name": f"{s.name} Outpost", "variant": "outpost", "seed": s.seed,
                                 "pos": [round(at[0] * (d - 700) / d, 1), 0.0, round(at[2] * (d - 700) / d, 1)],
                                 "size": STATION_SIZE, "role": "port"})
    if (st.get("trade") or {}).get("on"):
        _trade(st, plan, s, rng, k)
    # rocks: clumps along each belt, and one clump by the first station
    clumps = []
    for belt in plan["belts"]:
        for _ in range(4):
            a = rng.uniform(0, 2 * math.pi)
            clumps.append((belt["radius"] * math.cos(a), belt["radius"] * math.sin(a), belt["width"] * 0.3))
    for o in plan["stations"]:
        if o["role"] == "outpost":                       # an outpost sits in its belt's rocks
            clumps.append((o["pos"][0] * 1.06, o["pos"][2] * 1.06, 140.0))
    st0 = plan["stations"][0]["pos"]
    d0 = math.hypot(st0[0], st0[2]) or 1.0
    clumps.insert(0, (st0[0] + st0[0] / d0 * 450, st0[2] + st0[2] / d0 * 450, 160.0))
    for cx, cz, spread in clumps:
        kind = rng.choice(ROCK_KINDS)
        for _ in range(7):
            r = rng.uniform(6.0, 16.0)
            plan["rocks"].append({"variant": kind, "seed": rng.randrange(4), "size": round(r, 1),
                                  "pos": [round(cx + rng.uniform(-spread, spread), 1), round(rng.uniform(-20, 20), 1),
                                          round(cz + rng.uniform(-spread, spread), 1)],
                                  "ore": rng.randint(2, 5) + (2 if kind == "metallic" else 0)})
    # pirates: more and tougher the further out
    hops = plan["jumps"] or 0
    count = st.get("pirates", 1.0) or 0.0
    n = 0 if count <= 0 else (1 if hops == 0 else int(round(count * min(7.0, 1.0 + hops * 1.3))))
    level = max(1, min(5, int(st.get("danger", 1)) + hops // 2))
    homes = [b["pos"] for b in plan["bodies"] if b["kind"] == "planet"] + \
            [[c[0], 0.0, c[1]] for c in clumps[1:]] or [[0.0, 0.0, 1500.0]]
    for i in range(n):
        cls = pirate_classes(level)[i % len(pirate_classes(level))]
        home = homes[rng.randrange(len(homes))]
        a = rng.uniform(0, 2 * math.pi)
        dist = rng.uniform(250, 600)
        plan["pirates"].append({"class": cls, "seed": rng.randrange(1 << 20), "tier": min(3, 1 + (level - 1) // 2),
                                "name": f"Pirate {cls}", "boss": False,
                                "pos": [round(home[0] + dist * math.cos(a), 1), 0.0,
                                        round(home[2] + dist * math.sin(a), 1)]})
    if k == flagship_system(st) and (st.get("pirates", 1.0) or 0) > 0:
        from procibattle.names import Names
        nm = Names(s.seed, "hard").word().capitalize()
        at = plan["stations"][-1]["pos"]
        plan["pirates"].append({"class": "cruiser", "seed": s.seed % 9973, "tier": min(3, level), "boss": True,
                                "name": f"the {nm}", "pos": [round(at[0] * 0.8 + 300, 1), 0.0, round(at[2] * 0.8, 1)]})
    return plan


STATION_ECONOMY = {"shipyard": "industrial", "mining": "mining", "research": "hightech", "port": "trade"}
WORLD_ECONOMIES = ("agricultural", "industrial", "hightech")


def _trade(st, plan, s, rng, k):
    """Markets: economies for stations, inhabited planets, outposts in the belts; NPC traders and police."""
    tr = st["trade"]
    hand = (tr.get("systems") or [])
    hand = hand[k] if k < len(hand) and hand[k] else None
    for o in plan["stations"]:
        o["economy"] = STATION_ECONOMY.get(o["role"])
    planets = sorted([b for b in plan["bodies"] if b["kind"] == "planet"],
                     key=lambda b: math.hypot(b["pos"][0], b["pos"][2]))
    want = hand["planets"] if hand and "planets" in hand else \
        [{"economy": rng.choice(WORLD_ECONOMIES)} for _ in range(min(len(planets), rng.choice((1, 2, 2))))]
    picks = planets[::max(1, len(planets) // max(1, len(want)))][:len(want)] if planets else []
    for b, w in zip(picks, want):
        b["economy"] = w.get("economy", "agricultural")
        if w.get("name"):
            b["name"] = w["name"]
        b["dock"] = True
    outposts = hand["outposts"] if hand and "outposts" in hand else \
        ([{"economy": "haven" if (plan["jumps"] or 0) >= 2 and rng.random() < 0.4 else "mining"}]
         if plan["belts"] else [])
    if outposts and not plan["belts"]:            # a belt for them, between the worlds
        far = max([math.hypot(b["pos"][0], b["pos"][2]) for b in plan["bodies"]] or [4000.0])
        plan["belts"].append({"radius": round(far * 0.55, 1), "width": 300.0})
    from procibattle.names import Names
    words = Names(s.seed + 77, "hard")
    a = rng.uniform(0, 2 * math.pi)
    for i, o in enumerate(outposts):
        belt = plan["belts"][i % len(plan["belts"])]
        if i:
            a += math.pi * (0.6 + 0.4 * rng.random())       # round the belt from the one before
        r = belt["radius"]
        haven = o.get("economy") == "haven" or bool(o.get("haven"))
        plan["stations"].append({"name": o.get("name") or f"{words.word().capitalize()} "
                                 + ("Hideout" if haven else "Outpost"),
                                 "variant": "outpost", "seed": rng.randrange(1 << 16), "size": STATION_SIZE * 0.8,
                                 "pos": [round(r * math.cos(a), 1), 0.0, round(r * math.sin(a), 1)],
                                 "role": "outpost", "economy": "haven" if haven else o.get("economy", "mining"),
                                 "haven": haven})
    docks = sum(1 for o in plan["stations"] if o.get("economy")) + sum(1 for b in plan["bodies"] if b.get("dock"))
    lawless = all(o.get("haven") for o in plan["stations"] if o.get("economy"))
    n = int(round(float(tr.get("traders", 1.0) or 0) * (2 + docks / 2)))
    plan["traders"] = [{"class": rng.choice(["courier", "freighter", "shuttle", "courier", "miner"]),
                        "seed": rng.randrange(1 << 20)} for _ in range(n)]
    n = 0 if lawless else int(round(float(tr.get("police", 1.0) or 0) * (1 + max(0, 2 - (plan["jumps"] or 0)))))
    plan["police"] = [{"class": "gunship" if i % 2 else "fighter", "seed": rng.randrange(1 << 20)} for i in range(n)]


def docks(plan):
    """The places in a system plan with a market: [{"key", "name", "kind" ("station"/"planet"), "economy",
    "haven", "pos", "size", "system", "system_name"}]."""
    out = []
    for o in plan["stations"]:
        if o.get("economy"):
            out.append({"key": f"{plan['index']}:{o['name']}", "name": o["name"], "kind": "station",
                        "economy": o["economy"], "haven": bool(o.get("haven")), "pos": o["pos"], "size": o["size"],
                        "system": plan["index"], "system_name": plan["name"]})
    for b in plan["bodies"]:
        if b.get("dock"):
            out.append({"key": f"{plan['index']}:{b['name']}", "name": b["name"], "kind": "planet",
                        "economy": b["economy"], "haven": False, "pos": b["pos"], "size": b["size"],
                        "system": plan["index"], "system_name": plan["name"]})
    return out


def all_docks(st):
    """Every market place in the galaxy (docks of each system), with "jumps" from the start."""
    out, hops = [], jumps(st)
    for k in range(len(galaxy(st).systems)):
        for d in docks(system(st, k)):
            d["jumps"] = hops[k] or 0
            out.append(d)
    return out


def system(st, k):
    """What system k holds (a dict; a copy, change it freely): name, star {variant, seed, size, colour}, sky
    {preset, seed}, bodies (planets and moons: name, kind, variant, seed, pos, size), stations (name,
    variant, seed, pos, size, role), gates (name, variant, seed, pos, size, to, to_name), belts (radius,
    width), rocks (variant, seed, size, pos, ore) and pirates (class, seed, tier, name, boss, pos); jumps
    is how far it is from the start. Positions are world units on the flight plane (y about 0)."""
    return copy.deepcopy(_system(_key(st), int(k)))
