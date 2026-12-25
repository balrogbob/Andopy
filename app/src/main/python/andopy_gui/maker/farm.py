"""The farming mode's rules (mode "farm"), over procibattle's farmland: each stage is a farm to a plan of its own, and
something to do with it.

    st = farm.settings(project)                 # the project's "farm" part, defaults filled in
    spec = st["farms"][0]                       # one farm: project.DEFAULTS_FARM_FARM says what it may have
    land = farm.make(spec)                      # a procibattle.farmland.Farm
    farm.progress(land, spec)                   # (so far, wanted)
    farm.words(spec)                            # "Have 5,000 coins"

A farm's goal is one of GOALS: "coins" (have so many), "sell" (so many tonnes of a crop, or bales), "fields" (own all
there are), "orders" (bring people what they asked for so many times) or "herd" (keep so many cows). limit is the days
there are for it (0: as many as it takes); par, the days for three stars (0: by the goal), half as long again for two.
"""

import copy
import json

from andopy_gui.maker import project as proj
from procibattle import farmland as F

GOALS = {"coins": "Have so many coins", "sell": "Sell so much of something", "fields": "Own every field",
         "orders": "Bring people what they ask for", "herd": "Keep so many cows"}
COUNTS = {"coins": 5000, "sell": 20, "fields": 0, "orders": 3, "herd": 6}           # what a new goal asks for
MOST = {"coins": 10 ** 6, "sell": 5000, "fields": 0, "orders": 50, "herd": 12}
PARS = {"coins": 9, "sell": 9, "fields": 15, "orders": 9, "herd": 9}
PACES = {"unhurried": 45.0, "usual": F.HOUR, "brisk": 18.0}                         # seconds of play to an hour
GOODS = [*[c for c in F.CROPS if c != "grass"], "hay", "straw"]
MOST_DAYS = 200


def settings(project):
    return proj.farm_settings(project)


def plan(spec):
    """A farm's plan, as farmland has it."""
    out = {k: copy.deepcopy(spec[k]) for k in ("fields", "coins", "season", "machines", "herd", "weather", "crops")}
    return dict(out, pace=PACES[spec["pace"]])


def make(spec):
    return F.Farm(int(spec["seed"]), plan(spec))


def key(spec):
    """What a saved farm has to have in common with this one to be gone on with."""
    return json.dumps([spec["seed"], spec["fields"]], sort_keys=True)


def fields(spec):
    """The fields as FIELD's, the usual ones included, to draw or to change by hand."""
    if spec["fields"] is not None:
        return [dict(F.FIELD, **f) for f in spec["fields"]]
    return [dict(F.FIELD, title=title, side="yard" if x > 0 else "far", at=z, across=w, along=long, price=price,
                 start=start) for _, title, x, z, w, long, price, start in F.PLOTS]


def goods(what):
    return F.CROPS[what].title.lower() if what in F.CROPS else what


def progress(land, spec):
    """(how much of the goal has been done, all of it)."""
    goal, n = spec["goal"], int(spec["count"])
    if goal == "coins":
        return max(0, int(land.coins)), n
    if goal == "sell":
        return land.tally["sold"].get(spec["what"], 0), n
    if goal == "fields":
        return sum(f.owned for f in land.fields), len(land.fields)
    return (land.tally["orders"] if goal == "orders" else land.herd), n


def words(spec):
    n = int(spec["count"])
    return {"coins": f"Have {n:,} coins",
            "sell": f"Sell {n} {'tonnes' if spec['what'] in F.CROPS else 'bales'} of {goods(spec['what'])}",
            "fields": "Own every field", "orders": f"Bring people what they've asked for, {n} times",
            "herd": f"Keep {n} cow{'s' * (n != 1)}"}[spec["goal"]]


def short(land, spec):
    """How it's going, in a few words, for a corner of the screen."""
    got, n = progress(land, spec)
    what = {"coins": "coins", "fields": "fields", "orders": "orders", "herd": "cows",
            "sell": f"{'t' if spec['what'] in F.CROPS else 'bales'} of {goods(spec['what'])} sold"}[spec["goal"]]
    left = f", {spec['limit'] - land.days} days left" if spec["limit"] else ""
    return f"{int(got):,} of {n:,} {what}{left}"


def par(spec):
    return int(spec["par"]) or min(PARS[spec["goal"]], int(spec["limit"]) or MOST_DAYS)


def stars(spec, days):
    return 3 if days <= par(spec) else 2 if days <= 1.5 * par(spec) else 1


def problems(spec):
    """What's wrong with a farm: a list of lines."""
    out = []
    for name, ok in (("goal", tuple(GOALS)), ("pace", tuple(PACES)), ("what", tuple(GOODS))):
        if spec.get(name) not in ok:
            out.append(f"{name} should be one of {ok}")
    if out:
        return out
    for name, lo, hi in (("count", 0 if spec["goal"] == "fields" else 1, max(1, MOST[spec["goal"]])),
                         ("par", 0, MOST_DAYS), ("limit", 0, MOST_DAYS)):
        if not lo <= int(spec[name] or 0) <= hi:
            out.append(f"{name} should be {lo} to {hi}")
    out += F.problems(plan(spec))
    what, crops = spec["what"], spec["crops"]
    if spec["goal"] == "sell" and what in F.CROPS and crops is not None and what not in crops:
        out.append(f"nobody can sell {goods(what)} where it isn't grown")
    if not spec["shop"]:
        have = set(spec["machines"])
        if spec["goal"] in ("fields", "herd") and progress_at_start(spec) < 1:
            out.append("its goal needs the shop open, to buy with")
        elif spec["goal"] == "sell" and what in F.CROPS and F.CROPS[what].cut not in have:
            out.append(f"with the shop shut, there should be a {F.MACHINES[F.CROPS[what].cut].title.lower()} to cut "
                       f"the {goods(what)}")
    return out


def progress_at_start(spec):
    """How much of a goal of fields or cows is there to begin with: 1 for all of it."""
    if spec["goal"] == "herd":
        return spec["herd"] / max(1, spec["count"])
    every = fields(spec)
    return sum(f["price"] == 0 for f in every) / max(1, len(every))


def room(every, k, side, at, along):
    """Where field k of every (a list of FIELD's), this long, fits on a side of the lane: the place nearest at, or None
    if there isn't one."""
    def cut(spans, a, b):
        return [(p, q) for lo, hi in spans for p, q in ((lo, min(hi, a)), (max(lo, b), hi)) if q >= p]
    half = along / 2
    spans = [(lo + half, hi - half) for lo, hi in F.REACH[side] if hi - lo >= along]
    for i, f in enumerate(every):
        if i != k and f["side"] == side:
            r = f["along"] / 2 + F.APART + half
            spans = cut(spans, f["at"] - r, f["at"] + r)
    return min((min(q, max(p, at)) for p, q in spans), key=lambda a: abs(a - at), default=None)


def another(every):
    """One more field, where there's room for it, or None."""
    names = {f["title"] for f in every}
    title = next(f"Field {i}" for i in range(1, 99) if f"Field {i}" not in names)
    if len(every) >= F.MOST_FIELDS:
        return None
    for along in (40, 24, 16):
        for side in F.REACH:
            at = room(every, None, side, 60, along)
            if at is not None:
                return dict(F.FIELD, title=title, side=side, at=round(at, 1), along=along, across=30)
    return None
