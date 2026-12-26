"""The fishing mode's rules (mode "fishing"), over procibattle's fishing: each stage is an outing to a water of its own,
and something to do there.

    st = fish.settings(project)                 # the project's "fishing" part, defaults filled in
    spec = st["outings"][0]                     # one outing: project.DEFAULTS_FISHING_OUTING says what it may have
    water = fish.water(spec)                    # a procibattle.fishing.Water
    career = fish.make(spec)                    # and a fishing.Career, with the outing's tackle and money
    fish.progress(career, spec)                 # (so far, wanted)
    fish.words(spec)                            # "Catch 4 perch"

An outing's goal is one of GOALS: "catch" (so many, of the kind what names or of any), "weight" (so many kilograms in
all), "big" (one of so many kilograms, of what or of any), "kinds" (so many different ones), "legend" (the water's great
fish), "match" (come so high in one, or better), "coins" (have so many) or "ask" (bring so many people what they've
asked for). limit is the minutes there are for it (0: as long as it takes); par, the minutes for three stars (0: by the
goal), half as long again for two. A match has its own clock, and its stars are for the place.
"""

import json
import math

from andopy_gui.maker import project as proj
from procibattle import fishing as F

GOALS = {"catch": "Catch so many fish", "weight": "Catch so many kilograms", "big": "Catch a big one",
         "kinds": "Catch different kinds", "legend": "Catch the great fish", "match": "Do well in a match",
         "coins": "Have so many coins", "ask": "Bring people what they want"}
COUNTS = {"catch": 5, "weight": 10, "big": 2, "kinds": 3, "legend": 1, "match": 1, "coins": 200,
          "ask": 2}                             # what a new goal asks for
MOST = {"catch": 200, "weight": 5000, "big": 300, "kinds": len(F.SPECIES), "legend": 0, "match": 5, "coins": 10 ** 6,
        "ask": 50}                              # (0: there's nothing to count)
MOST_TIME = 600                                 # minutes
PLAN = ("title", "stock", "fish", "deep", "weeds", "lilies", "snags", "holes", "stands", "legend")
SPOTS = ("weeds", "lilies", "snags", "holes")
PLACES = ("first", "second", "third", "fourth", "fifth")
HOUR = 1 / 45                                   # hours of the day in a second of play, as fishing.Outing has it
HOLDS = 1.7                                     # how many times what a line's rated for a fish may pull, played well


def settings(project):
    return proj.fishing_settings(project)


def plan(spec):
    """An outing's plan of its water, as procibattle's fishing has it."""
    return {k: spec[k] for k in PLAN}


def water(spec):
    return F.Water(spec["water"], int(spec["seed"]), plan(spec))


def stock(spec):
    """What lives there: {species: how common}."""
    return dict(spec["stock"] or F.WATERS[spec["water"]]["stock"])


def great(spec):
    """The water's great fish, as (name, species, weight, hours), or None."""
    g = spec["legend"]
    if g is None:
        return F.LEGENDS[spec["water"]]
    return (g["name"], g["species"], g["weight"], tuple(g.get("hours", (0, 24)))) if g else None


def make(spec):
    """An angler with the outing's tackle and money."""
    c = F.Career(int(spec["seed"]), stock=sorted(stock(spec)))
    c.waters, c.hour, c.coins = [spec["water"]], float(spec["hour"]), int(spec["coins"])
    c.rods, c.lures = list(spec["rods"]), {k: int(n) for k, n in spec["lures"].items() if n > 0}
    c.rod, c.lure = c.rods[0], next(iter(c.lures))
    return c


def match(spec):
    """The match of a goal of "match"."""
    return F.Contest(spec["water"], int(spec["seed"]), float(spec["seconds"]), int(spec["rivals"]),
                     skill=float(spec["skill"]), stock=stock(spec))


def key(spec):
    """What a saved outing has to have in common with this one to be gone on with."""
    return json.dumps([spec["seed"], spec["water"], spec["goal"], plan(spec)], sort_keys=True)


def progress(career, spec):
    """(how much of the goal has been done, all of it); a match's is the place wanted, once it's been fished."""
    goal, n, records = spec["goal"], int(spec["count"]), career.records
    of = [records[k] for k in records if not spec["what"] or k == spec["what"]]
    if goal == "catch":
        return sum(r["count"] for r in of), n
    if goal == "big":
        return max((r["weight"] for r in of), default=0.0), n
    if goal == "legend":
        return len(career.legends), 1
    return {"weight": career.tally["kg"], "kinds": len(records), "coins": career.coins, "match": 0,
            "ask": career.tally["served"]}[goal], n


def words(spec):
    n, what = int(spec["count"]), spec["what"]
    legend = great(spec)
    return {"catch": f"Catch {n} {what or 'fish'}", "weight": f"Catch {n:,} kg of fish",
            "big": f"Catch {'a ' + what if what else 'a fish'} of {n} kg or more",
            "kinds": f"Catch {n} kinds of fish", "legend": f"Catch {legend[0] if legend else 'the great fish'}",
            "match": "Win the match" if n < 2 else f"Come {PLACES[min(n, 5) - 1]} or better in the match",
            "coins": f"Have {n:,} coins",
            "ask": f"Bring {n} {'people' if n > 1 else 'person'} what they've asked for"}[spec["goal"]]


def short(career, spec, took=0.0):
    """How it's going, in a few words, for a corner of the screen: took is the minutes it's been."""
    goal, (got, n) = spec["goal"], progress(career, spec)
    if goal == "match":
        return words(spec)
    left = f", {max(0, math.ceil(spec['limit'] - took))} min left" if spec["limit"] else ""
    if goal == "legend":
        a, b = great(spec)[3] if great(spec) else (0, 24)
        return words(spec) + (left or (f" ({a:.0f}:00 to {b:.0f}:00)" if (a, b) != (0, 24) else ""))
    if goal == "big":
        return (f"Best so far {got:.1f} of {n} kg" if got else words(spec)) + left
    got = f"{got:.1f}" if goal == "weight" else f"{got:,}"
    what = {"catch": spec["what"] or "fish", "weight": "kg", "kinds": "kinds", "coins": "coins", "ask": "served"}[goal]
    return f"{got} of {n:,} {what}{left}"


def par(spec):
    n = int(spec["count"])
    usual = {"catch": 1 + 1.5 * n, "weight": 10, "big": 10, "kinds": 1 + 3 * n, "legend": 10, "coins": 15,
             "ask": 1 + 4 * n, "match": spec["seconds"] / 60}[spec["goal"]]
    return int(spec["par"]) or min(round(usual), int(spec["limit"]) or MOST_TIME)


def stars(spec, took, place=None):
    """1 to 3, for so many minutes (or for a place in the match)."""
    if spec["goal"] == "match":
        return max(1, 4 - (place or 1))
    return 3 if took <= par(spec) else 2 if took <= 1.5 * par(spec) else 1


def problems(spec):
    """What's wrong with an outing: a list of lines."""
    if spec.get("goal") not in GOALS:
        return [f"goal should be one of {tuple(GOALS)}"]
    out, goal = [], spec["goal"]
    for name, lo, hi in (("count", 1, MOST[goal]), ("par", 0, MOST_TIME), ("limit", 0, MOST_TIME)):
        if hi and not lo <= int(spec[name] or 0) <= hi:
            out.append(f"{name} should be {lo} to {hi}")
    out += F.problems(spec["water"], plan(spec))
    if out:
        return out
    for name, have in (("rods", F.RODS), ("lures", F.LURES)):
        if not spec[name] or set(spec[name]) - set(have):
            out.append(f"{name} should have some of {tuple(have)}")
    if spec["lures"] and max(spec["lures"].values()) <= 0:
        out.append("there's nothing to put on the hook")
    if spec["weather"] and spec["weather"] not in F.WEATHERS:
        out.append(f"weather should be one of {tuple(F.WEATHERS)}, or \"\" for whatever comes")
    if not 0 <= spec["hour"] <= 24:
        out.append("hour should be 0 to 24")
    here = stock(spec)
    if goal in ("catch", "big") and spec["what"] and spec["what"] not in here and not (
            goal == "big" and great(spec) and great(spec)[1] == spec["what"]):
        out.append(f"there's no {spec['what']} in the water")
    if goal == "kinds" and int(spec["count"]) > len(here):
        out.append(f"there are only {len(here)} kinds in the water")
    if goal == "legend" and great(spec) is None:
        out.append("there's no great fish in the water")
    if goal == "match":
        if not 30 <= spec["seconds"] <= 3600 or not 1 <= spec["rivals"] <= len(F.RIVALS):
            out.append(f"a match should be 30 to 3600 seconds, with 1 to {len(F.RIVALS)} rivals")
        elif int(spec["count"]) > spec["rivals"]:
            out.append("the match can't be lost: ask for a better place, or more rivals")
    return out


def tackle(spec):
    """(the rods, the lures) there could be on the outing: what's in the box, and what's in the shop."""
    if spec["shop"]:
        return list(F.RODS), list(F.LURES)
    return list(spec["rods"]), [k for k, n in spec["lures"].items() if n > 0]


def heaviest(spec, species):
    """The heaviest fish of a kind there's a line to hold (kg), or 0 if nothing in the box would tempt one."""
    kind, (rods, lures) = F.SPECIES[species], tackle(spec)
    if max(kind.likes.get(k, 0) for k in lures) < 0.15:
        return 0.0
    line = max(F.RODS[r].line for r in rods) * HOLDS
    return (line / ((0.35 + 0.9 * kind.fight) * 1.25)) ** (1 / 0.72)


def check(spec, made=None):
    """What would stop an outing being won, once the lie of the water is known: a list of lines. made: its water, if
    that's been made."""
    out = problems(spec)
    if out:
        return out
    made = made or water(spec)
    reach = max(F.RODS[r].reach for r in tackle(spec)[0]) * 0.85
    for s in made.stands:
        if s["kind"] != "hole" and max(made.depth(s["x"], s["z"] + d) for d in range(4, int(reach))) < 0.4:
            out.append(f"there's no water in reach of {s['name']}")
        elif s["kind"] == "hole" and made.depth(*s["hole"]) < 0.5:
            out.append(f"there's no water under {s['name']}")
    here, goal, n = stock(spec), spec["goal"], int(spec["count"])
    can = [k for k in here if heaviest(spec, k) > F.SPECIES[k].weight[0]]
    if goal in ("catch", "big") and spec["what"] in here and spec["what"] not in can:
        out.append(f"nothing in the box would land a {spec['what']}")
    if not can and goal != "legend":
        out.append("nothing in the box would land anything here")
    if goal == "kinds" and len(can) < n:
        out.append(f"with what's in the box, only {len(can)} kinds could be landed")
    legend = great(spec)
    held = legend is not None and heaviest(spec, legend[1]) >= legend[2]
    if goal == "big":
        best = max([min(heaviest(spec, k), F.SPECIES[k].weight[1]) for k in can if spec["what"] in ("", k)]
                   + [legend[2] if held and spec["what"] in ("", legend[1]) else 0.0], default=0.0)
        if best < n:
            out.append(f"nothing so big could be landed: {best:.1f} kg at the most")
    if goal == "legend":
        if not held:
            out.append(f"no rod there is would hold {legend[0]}, or nothing in the box would tempt it")
        a, b = legend[3]
        first = 0.0 if a <= spec["hour"] < b else (a - spec["hour"]) % 24
        if spec["limit"] and not spec["rest"] and first / HOUR / 60 >= spec["limit"]:
            out.append(f"{legend[0]} isn't about until {a:.0f}:00, after the time's up")
    return out


def layout(made, sort):
    """Where a water has its places to stand, or its weeds, lilies, snags or holes, as a plan has them, to move about
    by hand."""
    if sort != "stands":
        return [[round(float(x), 1), round(float(z), 1), round(float(r), 1)] for x, z, r in getattr(made, sort)]
    out = []
    for s in made.stands:
        kind = "dock" if s["kind"] in ("dock", "fishing_pier") else s["kind"]
        x, z = s["hole"] if kind == "hole" else (s["x"], s["foot"] + s["length"] if kind == "dock" else s["z"])
        out.append({"name": s["name"], "kind": kind, "at": [round(float(x), 1), round(float(z), 1)]})
    return out
