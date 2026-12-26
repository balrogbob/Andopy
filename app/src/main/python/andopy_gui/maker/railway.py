"""The railway mode's rules (mode "railway"), over procibattle's railroad: each stage is a run, a piece of work on a
line of its own.

    st = railway.settings(project)              # the project's "railway" part, defaults filled in
    spec = st["runs"][0]                        # one run: project.DEFAULTS_RAILWAY_RUN says what it may have
    line = railway.line(spec)                   # a procibattle.railroad.Line
    shift = railway.shift(spec, line)           # and a railroad.Shift on it, with the train and the timetable
    railway.words(spec, line)                   # "Call at Hobwick and Larchmere"
    railway.stars(spec, shift)                  # 0 to 3, once shift.over

A run's goal is one of GOALS: "call" (stop at stations, on time), "goods" (fetch wagons from one works and leave them at
another), "sort" (put the yard's wagons in order) or "drive" (go so many kilometres). How it's driven is what the stars
are for: time, stopping at the mark, speed, whistling, and gentle hands; least is how many it takes to have won. ease
stretches the timetable (1: brisk, 2: twice as long), and limit is the minutes there are for all of it (0: no end).
"""

import json

from andopy_gui.maker import project as proj
from procibattle import railroad as R

GOALS = {"call": "Stop at stations", "goods": "Take wagons from one works to another", "sort": "Put a yard in order",
         "drive": "Drive so far"}
KINDS = {"call": "local", "goods": "goods", "sort": "sort", "drive": "free"}        # railroad.DUTIES
PLAN = ("title", "sites", "features", "hills", "speed")
WEATHERS = ("clear", "cloud", "rain", "snow")
MOST_STOPS, MOST_TAG, MOST_TIME = 12, 11, 240
FAULTS = ("fast", "rough", "silent", "spad", "missed", "overrun", "near", "bump", "crash")


def settings(project):
    return proj.railway_settings(project)


def plan(spec):
    """A run's plan of its line, as procibattle's railroad has it."""
    return {k: spec[k] for k in PLAN}


def line(spec):
    return R.Line(int(spec["seed"]), spec["theme"], plan(spec))


def engine(spec):
    """The engine's name: a yard has its own."""
    return "shunter" if spec["goal"] == "sort" else spec["engine"]


def coaches(spec):
    """How many coaches there's room for at a platform, behind the engine."""
    E = R.ENGINES[engine(spec)]
    long = R.STOCK["carriage" if spec["engine"] == "diesel" else "coach"][0]
    return int((R.PLATFORM - 14 - sum(c.length for c in E.cars())) / long)


def work(spec, made):
    """The run as a railroad.Duty."""
    kind = KINDS[spec["goal"]]
    own = dict(hour=float(spec["hour"]), weather=spec["weather"], crossing=bool(spec["crossing"]))
    if spec["goal"] in ("call", "drive"):
        own.update(start=int(spec["start"]), cars=int(spec["cars"]))
    if spec["goal"] == "call":
        own["stops"] = [int(k) for k in spec["stops"]]
    elif spec["goal"] == "goods":
        own.update(fetch=int(spec["fetch"]), leave=int(spec["leave"]), wagons=int(spec["wagons"]))
    elif spec["goal"] == "sort":
        own.update(sides=spec["sides"], want=spec["want"])
    d = R.duty(made, kind, int(spec["seed"]), spec["engine"], **own)
    d.due = [round(t * float(spec["ease"])) for t in d.due]
    d.title = spec["name"]
    if spec["goal"] == "drive":
        d.text = words(spec, made) + "."
    return d


def shift(spec, made):
    """The run about to begin."""
    s = R.Shift(made, work(spec, made), spec["engine"], spec["livery"] or None, int(spec["seed"]),
                int(spec["traffic"]), bool(spec["fireman"]))
    s.herds = bool(spec["herds"])
    return s


def key(spec):
    """What a saved run has to have in common with this one to be gone on with."""
    return json.dumps([spec[k] for k in ("seed", "theme", "goal", "engine", "livery", "start", "stops", "cars", "fetch",
                                         "leave", "wagons", "sides", "want", "traffic", "ease")] + [plan(spec)],
                      sort_keys=True)


def names(made, ks):
    """Stations by name, as you'd say them."""
    all_ = [made.stations[k]["name"] for k in ks]
    return ", ".join(all_[:-1]) + " and " * (len(all_) > 1) + all_[-1]


def words(spec, made):
    goal = spec["goal"]
    if goal == "call":
        return "Call at " + names(made, spec["stops"])
    if goal == "goods":
        a, b = made.works[spec["fetch"]], made.works[spec["leave"]]
        n = int(spec["wagons"])
        return f"Take {n} wagon{'s' * (n > 1)} of {a['goods']} from {a['name']} to {b['name']}"
    if goal == "sort":
        return "Stand the wagons " + ", ".join(map(str, spec["want"])) + " on the first road"
    return f"Drive {spec['count']:g} km"


def short(spec, shift, km=0.0):
    """How it's going, in a few words, for a corner of the screen without a timetable."""
    if spec["goal"] == "drive":
        text = f"{km:.1f} of {spec['count']:g} km"
        return text if not spec["limit"] else text + f", {left(spec, shift)}"
    return left(spec, shift) if spec["limit"] else ""


def left(spec, shift):
    return f"{max(0, int(spec['limit'] - shift.t / 60) + 1)} min left"


def stars(spec, shift, helped=False):
    """0 to 3 for a run that's over; one at the most if the inspector drove."""
    n = shift.result()["stars"]
    return min(n, 1) if helped else n


def problems(spec):
    """What's wrong with a run: a list of lines."""
    if spec.get("goal") not in GOALS:
        return [f"goal should be one of {tuple(GOALS)}"]
    out = R.problems(spec["theme"], plan(spec))
    if out:
        return out
    goal = spec["goal"]
    kinds = [q["kind"] for q in spec["sites"]] if spec["sites"] else list(R.SITES)
    stations, works = kinds.count("station"), kinds.count("works")
    if spec["engine"] not in R.ENGINES:
        return [f"engine should be one of {tuple(R.ENGINES)}"]
    if spec["livery"] and spec["livery"] not in R.LIVERIES:
        out.append(f"livery should be one of {R.LIVERIES}, or \"\"")
    if spec["weather"] not in WEATHERS:
        out.append(f"weather should be one of {WEATHERS}")
    for name, lo, hi in (("hour", 0, 24), ("ease", 0.8, 4), ("limit", 0, MOST_TIME), ("least", 1, 3),
                         ("traffic", 0, 2)):
        if not lo <= spec[name] <= hi:
            out.append(f"{name} should be {lo} to {hi}")
    if spec["traffic"] >= stations:
        out.append("there are more trains than stations to pass them at")
    if goal in ("call", "drive"):
        if not 0 <= spec["start"] < stations:
            out.append(f"start should be a station's number, 0 to {stations - 1}")
        if not 1 - (goal == "drive") <= spec["cars"] <= coaches(spec):
            out.append(f"behind that engine there's room at a platform for {coaches(spec)} coaches")
    if goal == "call":
        stops = spec["stops"]
        if not 1 <= len(stops) <= MOST_STOPS or min(stops, default=0) < 0 or max(stops, default=0) >= stations:
            out.append(f"stops should be 1 to {MOST_STOPS} stations' numbers, 0 to {stations - 1}")
        elif any(a == b for a, b in zip([spec["start"], *stops], stops)):
            out.append("a stop should be somewhere other than the one before")
    elif goal == "goods":
        if works < 2:
            out.append("goods want two works, to go from one to the other")
        elif not (0 <= spec["fetch"] < works and 0 <= spec["leave"] < works) or spec["fetch"] == spec["leave"]:
            out.append(f"fetch and leave should be two works' numbers, 0 to {works - 1}")
        if spec["wagons"] < 1:
            out.append("there should be a wagon to fetch")
    elif goal == "sort":
        if "yard" not in kinds:
            out.append("there's no yard on the line")
        out += _yard_problems(spec)
    elif not 0.2 <= spec["count"] <= 100:
        out.append("count should be 0.2 to 100 kilometres")
    return out


def _yard_problems(spec):
    sides, want, holds = spec["sides"], spec["want"], (5, 3, 3)
    tags = [t for road in sides for t in road]
    if len(sides) != 3 or any(len(q) > room for q, room in zip(sides, holds)):
        return ["the roads hold {}, {} and {} wagons".format(*holds)]
    if not tags or len(set(tags)) < len(tags) or min(tags) < 1 or max(tags) > MOST_TAG:
        return [f"each wagon should have a number of its own, 1 to {MOST_TAG}"]
    if not want or len(set(want)) < len(want) or set(want) - set(tags) or len(want) > holds[0]:
        return [f"want should be 1 to {holds[0]} of the wagons there are"]
    if list(sides[0]) == list(want):
        return ["the wagons stand as they're wanted already"]
    return []


def check(spec, made=None):
    """What would stop a run being won, once the line is known: a list of lines. made: its line, if that's been
    made."""
    out = problems(spec)
    if out:
        return out
    made = made or line(spec)
    if spec["goal"] == "goods":
        most = R.most_wagons(made, spec["fetch"], spec["leave"])
        if spec["wagons"] > most:
            out.append(f"there's room in the sidings for {most} of those wagons")
    if spec["goal"] == "sort" and \
            R.sort_plan(spec["sides"], made.yard["holds"], made.yard["head"], spec["want"], quick=True) is None:
        out.append("there isn't room in the yard to put them in that order")
    if spec["limit"] and not out:
        need = least_time(spec, made) / 60
        if need > spec["limit"]:
            out.append(f"there isn't time: it takes about {need:.0f} minutes")
    return out


def least_time(spec, made):
    """About how many seconds a run takes a good driver."""
    d = work(dict(spec, ease=1.0), made)
    if d.due:
        return 0.85 * d.due[-1]
    if spec["goal"] == "drive":
        return spec["count"] * 1000 / (0.75 * made.limit.mean())
    return 40.0 * len(d.wagons)
