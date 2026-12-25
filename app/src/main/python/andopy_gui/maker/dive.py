"""The submarine mode's rules (mode "dive"), over procibattle's fathoms: each stage is a sea to a plan of its own, and
something to do in it.

    st = dive.settings(project)                 # the project's "dive" part, defaults filled in
    spec = st["dives"][0]                       # one dive: project.DEFAULTS_DIVE_DIVE says what it may have
    sea = dive.make(spec)                       # a procibattle.fathoms.Sea
    dive.progress(sea, spec)                    # (so far, wanted)
    dive.words(spec)                            # "Read 4 letters"

A dive's goal is one of GOALS: "coins" (have so many), "strip" (bring up all there is at the wreck what names, or at
every one), "letters" (read what's in the canisters), "jobs" (do so many for the bases) or "photos" (of so many kinds of
animal). limit is the minutes there are for it (0: as long as it takes); par, the minutes for three stars (0: by the
goal), half as long again for two.
"""

import copy
import json
import math

from andopy_gui.maker import project as proj
from procibattle import fathoms as F

GOALS = {"coins": "Have so many coins", "strip": "Empty a wreck", "letters": "Read what's written down there",
         "jobs": "Do jobs for the bases", "photos": "Photograph the animals"}
COUNTS = {"coins": 1500, "strip": 0, "letters": 0, "jobs": 3, "photos": 6}          # what a new goal asks for
MOST = {"coins": 10 ** 6, "strip": 0, "letters": 0, "jobs": 30, "photos": sum(S.groups > 0 for S in F.SPECIES.values())}
PARS = {"coins": 20, "strip": 10, "letters": 15, "jobs": 15, "photos": 12}
MOST_TIME = 600                         # minutes
PLAN = ("wrecks", "story", "bases", "start", "boats", "gear", "bags", "coins", "hour", "work", "shop")


def settings(project):
    return proj.dive_settings(project)


def plan(spec):
    """A dive's plan, as fathoms has it."""
    return {k: copy.deepcopy(spec[k]) for k in PLAN}


def make(spec):
    return F.Sea(int(spec["seed"]), plan(spec))


def key(spec):
    """What a saved dive has to have in common with this one to be gone on with."""
    return json.dumps([spec["seed"], spec["wrecks"], spec["bases"], spec["story"]], sort_keys=True)


def goal_sites(sea, spec):
    """The wrecks a goal of "strip" is about."""
    return [s for s in sea.sites if not spec["what"] or s.name == spec["what"]]


def progress(sea, spec):
    """(how much of the goal has been done, all of it)."""
    goal, n = spec["goal"], int(spec["count"])
    if goal == "coins":
        return max(0, int(sea.coins)), n
    if goal == "strip":
        every = [f for s in goal_sites(sea, spec) for f in s.finds]
        return sum(f.got for f in every), len(every)
    if goal == "letters":
        return len(set(sea.logs)), sum(s.log > 0 for s in sea.sites)
    return (sea.tally["jobs"] if goal == "jobs" else len(sea.photos)), n


def words(spec):
    n = int(spec["count"])
    return {"coins": f"Have {n:,} coins",
            "strip": f"Bring up everything from the {spec['what'].replace('The ', '')}" if spec["what"] else
            "Bring up everything there is",
            "letters": "Read every letter in the wrecks", "jobs": f"Do {n} job{'s' * (n != 1)} for the bases",
            "photos": f"Photograph {n} kinds of animal"}[spec["goal"]]


def short(sea, spec):
    """How it's going, in a few words, for a corner of the screen."""
    got, n = progress(sea, spec)
    what = {"strip": "brought up", "photos": "kinds"}.get(spec["goal"], spec["goal"])
    left = f", {max(0, math.ceil(spec['limit'] - minutes(sea)))} min left" if spec["limit"] else ""
    return f"{got:,} of {n:,} {what}{left}"


def minutes(sea):
    """How long it's been, in minutes of play."""
    return (sea.t - sea.began) / 60


def par(spec):
    return int(spec["par"]) or min(PARS[spec["goal"]], int(spec["limit"]) or MOST_TIME)


def stars(spec, took):
    """1 to 3, for so many minutes."""
    return 3 if took <= par(spec) else 2 if took <= 1.5 * par(spec) else 1


def advice(sea, spec):
    """What's most worth doing next for the goal, and where: (text, (x, y, z) or None), as Sea.advice has it."""
    text, at = sea.advice()
    if sea.at or sea.charge < 0.25 or sea.air < 0.25 or sea.hull < 0.3 or text.startswith("The hold"):
        return text, at
    goal, here = spec["goal"], (sea.x, sea.z)
    if goal in ("strip", "letters"):
        if goal == "strip":
            left = [s for s in goal_sites(sea, spec) if s.left]
        else:
            left = [s for s in sea.sites if s.log and s.log not in sea.logs]
        near = [s for s in left if s.known]
        if near:
            s = min(near, key=lambda s: math.hypot(s.x - here[0], s.z - here[1]))
            name = s.name.replace("The ", "")
            if -s.y > sea.limit:
                return f"The {name} is {-s.y:.0f} m down: you need a deeper boat, or thicker plating", None
            return (f"See what's left at the {name}" if goal == "strip" else f"Find the canister at the {name}"), \
                (s.x, s.y + 3, s.z)
        if left:
            return "Ping the sonar, and follow the echoes", None
    if goal == "photos" and not sea.jobs:
        new = [s for s in sea.shoals if s.kind not in sea.photos and s.species.top + 6 < sea.limit and -s.y < sea.limit]
        if new:
            s = min(new, key=lambda s: math.dist((s.x, s.z), here))
            return "Photograph something you haven't: there's one here", (s.x, s.y, s.z)
    if goal == "jobs" and not sea.jobs:
        b = min((b for b in F.LIVE if -sea.bases[b][1] < sea.limit),
                key=lambda b: math.hypot(sea.bases[b][0] - here[0], sea.bases[b][2] - here[1]), default="reach")
        x, y, z, _ = sea.moor(b)
        return f"See what work there is at {F.BASES[b].title}", (x - 4, y + 2, z)
    return text, at


def problems(spec):
    """What's wrong with a dive: a list of lines."""
    if spec.get("goal") not in GOALS:
        return [f"goal should be one of {tuple(GOALS)}"]
    out, goal = [], spec["goal"]
    for name, lo, hi in (("count", min(1, MOST[goal]), max(1, MOST[goal])), ("par", 0, MOST_TIME),
                         ("limit", 0, MOST_TIME)):
        if not lo <= int(spec[name] or 0) <= hi:
            out.append(f"{name} should be {lo} to {hi}")
    out += F.problems(plan(spec))
    wrecks = spec["wrecks"]
    names = [w.get("title", "Wreck") for w in wrecks] if wrecks is not None else [s[0] for s in F.SITES]
    if goal == "strip" and (spec["what"] not in names if spec["what"] else not names):
        out.append(f"there's no wreck called {spec['what']!r}" if spec["what"] else "there are no wrecks to empty")
    if goal == "letters" and not (spec["story"] if wrecks is None else any(w.get("letter") for w in wrecks)):
        out.append("there's nothing to read: give a wreck a letter")
    if goal == "jobs" and not spec["work"]:
        out.append("there's no work of any sort")
    return out


def check(spec, sea=None):
    """What would stop a dive being won, once the lie of the sea is known: a list of lines. It makes the sea, which
    takes a moment (sea: one that's been made)."""
    out = problems(spec)
    if out:
        return out
    sea = sea or make(spec)
    deep = max(F.BOATS[b].depth for b in (F.BOATS if spec["shop"] else spec["boats"]))
    best = deep * (1 + 0.25 * (len(F.GEAR["hull"][1]) if spec["shop"] else sea.gear["hull"]))
    if -sea.bases[sea.at][1] > sea.limit:
        out.append(f"{F.BASES[sea.at].title} is too deep for the {sea.kind.title}")
    if spec["goal"] in ("strip", "letters"):
        sites = goal_sites(sea, spec) if spec["goal"] == "strip" else [s for s in sea.sites if s.log]
        out += [f"the {s.name.replace('The ', '')} is {-s.y:.0f} m down, too deep for any boat there is" for s in sites
                if -s.y > best]
        hows = {f.thing.how for s in sites for f in s.finds}
        if spec["goal"] == "strip" and "cut" in hows and not spec["shop"] and not sea.gear["torch"]:
            out.append("it wants a cutting torch, and the shop is shut")
        if not any(F.BOATS[b].arms for b in spec["boats"]) and not spec["shop"]:
            out.append("none of the boats has arms")
    return out


def layout(sea):
    """Where a sea has everything, as a plan's wrecks and bases, to move about by hand."""
    wrecks = [dict(F.WRECK, title=s.name, kind=s.kind, at=[round(s.x), round(s.z)], guard=bool(s.guard), known=s.known,
                   letter=sea.letters[s.log][1] if s.log else "") for s in sea.sites]
    return wrecks, {b: [round(x), round(z)] for b, (x, _, z) in sea.bases.items()
                    if b in F.LIVE}


def clear(spots, at, room):
    """Whether something needing room can be at a place: spots are [(x, z, room)] of the rest."""
    edge = F.HALF - F.SHORE
    return max(map(abs, at)) <= edge and all(math.hypot(at[0] - x, at[1] - z) >= room + more for x, z, more in spots)
