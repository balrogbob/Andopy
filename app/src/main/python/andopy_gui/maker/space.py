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

The player's ship is the "ships" section's player design (a stock scout if there's none), and refits follow
its rules. Stations by their kind: shipyards and trade hubs refit ships and sell the game's designs, mining
stations pay more for ore, research stations sell blueprints (part families not yet unlocked), derelicts
can be salvaged once; every other station repairs and buys ore.

    from andopy_gui.maker import space
    st = space.settings(project)
    plan = space.system(st, 0)         # what's there: name, star, bodies, stations, gates, rocks, pirates
    space.jumps(st)                    # how many jumps each system is from the start
    space.flagship_system(st)          # where the flagship waits (goal "flagship")
"""

import copy
import functools
import json
import math
import random

from andopy_gui.maker.project import (DEFAULTS_SPACE as DEFAULTS, SPACE_GOALS as GOALS, SPACE_SHAPES as SHAPES,
                                      space_settings, validate_space as validate)

__all__ = ["DEFAULTS", "GOALS", "SHAPES", "SCALE", "ROLES", "settings", "validate", "galaxy", "jumps",
           "flagship_system", "system", "station_role", "pirate_classes"]

SCALE = 8.0            # a system's layout (about 1000 units across) times this: world units, about metres
STATION_SIZE, GATE_SIZE = 60.0, 55.0
# a station's kind -> what it does
ROLES = {"shipyard": "shipyard", "trade_hub": "shipyard", "mining": "mining", "research": "research",
         "derelict": "derelict", "ring": "port", "spindle": "port", "outpost": "port"}
ROLE_NAMES = {"shipyard": "shipyard: refits and ships", "mining": "mining station: buys ore dear",
              "research": "research station: blueprints", "derelict": "derelict: salvage",
              "port": "port: repairs and buys ore"}
ROCK_KINDS = ("rocky", "carbon", "metallic", "icy")


def settings(project_or_data):
    """The "space" settings of a project (or a game.json dict), filled in."""
    data = project_or_data.data if hasattr(project_or_data, "data") else project_or_data
    return space_settings(data)


def _key(st):
    return json.dumps({k: st.get(k) for k in ("galaxy", "start", "pirates", "danger", "style")}, sort_keys=True)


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
    # rocks: clumps along each belt, and one clump by the first station
    clumps = []
    for belt in plan["belts"]:
        for _ in range(4):
            a = rng.uniform(0, 2 * math.pi)
            clumps.append((belt["radius"] * math.cos(a), belt["radius"] * math.sin(a), belt["width"] * 0.3))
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


def system(st, k):
    """What system k holds (a dict; a copy, change it freely): name, star {variant, seed, size, colour}, sky
    {preset, seed}, bodies (planets and moons: name, kind, variant, seed, pos, size), stations (name,
    variant, seed, pos, size, role), gates (name, variant, seed, pos, size, to, to_name), belts (radius,
    width), rocks (variant, seed, size, pos, ore) and pirates (class, seed, tier, name, boss, pos); jumps
    is how far it is from the start. Positions are world units on the flight plane (y about 0)."""
    return copy.deepcopy(_system(_key(st), int(k)))
