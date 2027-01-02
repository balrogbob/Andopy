"""The space simulation mode's rules (mode "cosmos"), over procibattle's universe: each stage is a voyage, a galaxy of
its own to live in with a story to it, or something to get done, or nothing at all.

    st = cosmos.settings(project)               # the project's "cosmos" part, defaults filled in
    spec = st["voyages"][0]                     # one voyage: project.DEFAULTS_COSMOS_VOYAGE says what it may have
    u = cosmos.make(spec)                       # a procibattle.universe.Universe
    cosmos.progress(u, spec)                    # (so far, wanted)
    cosmos.words(spec)                          # "Do 10 jobs"
    cosmos.check(spec)                          # what would stop it being done, in words

A voyage's goal is one of GOALS: "story" (its steps, one after another: STEPS says what each may ask for), "money",
"jobs", "kills", "systems", "species", "landmarks", "ships" (so many), or "free" (no end to it). limit is the minutes
there are (0: as long as it takes) and par the minutes for three stars (0: by the goal), twice as many for two. It
begins at the "ship"'s controls or on "foot", in the first system. off is what it does without, of
procibattle.features.FEATURES (cities, racing, mechs...), cyber changes to procibattle.cybernetics.SETTINGS, and
hollow to procibattle.hollow.SETTINGS (when the grey come for the hollow world, how many times, how fast they spread).
systems is the galaxy laid out by hand (None: made from the seed, size systems of it), links the gates in it; see
procibattle.universe's PLAN, SYSTEM, WORLD and STATION.

A step of a story: {"title", "who", "say", "text", "goal": [what, which, how many], "pay", "foes", "gift"}. foes, for a
goal of "foes": [[ships], what they're called, whose they are]. gift: {"money": 500, "items": {"filter": 1}}, given as
the step begins. {place} in say and text is wherever the goal turns out to be.
"""
import copy
import json

from andopy_gui.maker import cosmos_tale
from andopy_gui.maker import project as proj
from procibattle import crew, cybernetics, designing, features, founding, mechs
from procibattle import outland as O
from procibattle import raceways
from procibattle import universe as U
from procibattle import voices

GOALS = {
    "story": "Follow a story", "money": "Have so many credits", "jobs": "Do so many jobs",
    "kills": "See off so many ships", "systems": "See so many systems", "species": "Find so many kinds of creature",
    "landmarks": "Come upon so many landmarks", "ships": "Own so many ships", "races": "Win so many races",
    "pets": "Tame so many creatures", "stations": "Own so many stations", "territory": "Hold so many systems",
    "free": "Live there: there's no end to it"
}
COUNTS = {
    "story": 0, "money": 25000, "jobs": 5, "kills": 10, "systems": 5, "species": 6, "landmarks": 5, "ships": 3,
    "races": 3, "pets": 3, "stations": 2, "territory": 2, "free": 0
}  # what a new goal asks for
MOST = {
    "story": 0, "money": 10**9, "jobs": 200, "kills": 500, "systems": U.MOST_SYSTEMS, "species": 60, "landmarks": 200,
    "ships": 40, "races": 100, "pets": 60, "stations": 40, "territory": U.MOST_SYSTEMS, "free": 0
}
PARS = {
    "story": 45, "money": 40, "jobs": 45, "kills": 30, "systems": 40, "species": 30, "landmarks": 40, "ships": 60,
    "races": 30, "pets": 30, "stations": 90, "territory": 150, "free": 0
}
MOST_TIME, MOST_STEPS = 6000, 60  # minutes; steps of a story
BEGIN = {"ship": "At the controls, in harbour", "foot": "On foot, in a town"}
# what a step of a story may ask for, and in words with and without a place or a sort of it
STEPS = {
    "leave": "Take the ship out", "visit": "Go to a place", "scan": "Look at a planet from above",
    "find": "Come upon things adrift", "mine": "Cut ore out of asteroids", "foes": "See off who the step sends",
    "kill": "See off ships", "system": "Go to another system", "ship": "Buy a ship", "work": "Buy a factory",
    "bring": "Bring goods to where you were", "gather": "Collect on foot", "lore": "Read old stones",
    "landmark": "Come upon landmarks", "build": "Put up a base", "clear": "Clear a camp or a nest out",
    "craft": "Make something", "tame": "Tame a creature", "cave": "Go down into a cave", "dig": "Dig",
    "hire": "Hire crew", "research": "Finish some research", "claim": "Take a ship that was somebody's",
    "seize": "Take a station by storm", "built": "Build a station", "mech": "Have a mech or a tank of your own",
    "steal": "Drive off in somebody's mech", "raised": "Put up a work with a builder", "race": "Finish a race",
    "won_race": "Win a race", "city": "See a cyber city", "friend": "See a city person's story through",
    "augment": "Have a machine put in you", "prototype": "Have a prototype ship",
    "genome": "Find what Genome Corp lost",
    "rebuilt": "Make a wreck whole, in a ship's dock", "realm": "Declare a people of your own",
    "annex": "Take a system for your people", "ally": "Make an alliance", "stronghold": "Make a base of a colossus",
    "wake": "Wake the hollow world", "lance": "Fire its lance", "warp": "Take it to another system",
    "beat_grey": "See the grey off for good", "prometheus": "Be given the Prometheus",
    "beam": "Beam ships into her pocket, or out of it", "clan": "Get rid of a pirate clan"
}
NEEDS = {  # the feature a step is about: it can't be done where that's left out
    "tame": "taming", "cave": "caves", "dig": "caves", "research": "research", "seize": "boarding",
    "built": "building", "mech": "mechs", "steal": "mechs", "raised": "mechs", "race": "racing", "won_race": "racing",
    "city": "cities", "friend": "cities", "augment": "cyber", "prototype": "prototypes", "genome": "genome",
    "rebuilt": "works", "realm": "realm", "annex": "realm", "ally": "realm", "stronghold": "giants", "build": "bases",
    "wake": "hollow", "lance": "hollow", "warp": "hollow", "beat_grey": "grey",
    "prometheus": "prometheus", "beam": "prometheus",
    "clan": "clans", "stations": "building", "territory": "realm", "pets": "taming", "races": "racing"
}
ON_FOOT = ("gather", "lore", "landmark", "build", "clear", "tame", "cave", "dig", "steal", "raised")
ONCE = ("leave", "visit", "scan", "system", "ship", "work", "realm", "annex", "wake", "beat_grey",
        "prometheus")  # these are done once: n is 1
PLAN = ("systems", "links", "money", "ships", "ship", "fit", "cargo", "pack", "likes", "wars", "politics", "danger",
        "off", "cyber", "hollow")
WINGS = {
    "One pilot": ["interceptor"], "A pair": ["fighter", "interceptor"],
    "Three": ["fighter", "interceptor", "interceptor"], "A gunboat and two": ["corvette", "fighter", "fighter"],
    "A heavy gunboat and three": ["gunship", "fighter", "interceptor", "interceptor"],
    "A frigate and four": ["frigate", "fighter", "fighter", "interceptor", "interceptor"]
}
FINDS = {"wreck": "Wrecks", "beacon": "Beacons and probes", "lifeboat": "Lifeboats", "stone": "Old, strange things"}
VOICES = tuple(voices.KINDS)


def settings(project):
    return proj.cosmos_settings(project)


def plan(spec):
    """A voyage's plan, as universe has it."""
    return {k: copy.deepcopy(spec[k]) for k in PLAN}


def make(spec, peoples=None):
    """A voyage's Universe. peoples: the game's changes to them (they stay changed: universe.adjust() undoes it)."""
    U.adjust(peoples)
    return U.Universe(int(spec["seed"]), int(spec["size"]), start=spec["people"], plan=plan(spec))


def key(spec):
    """What a saved voyage has to have in common with this one to be gone on with."""
    return json.dumps([spec[k] for k in ("seed", "size", "people", "systems", "links", "begin", "story")])


def tale(spec, st=None):
    """A voyage's story, as cosmos_tale has it."""
    people = (st or {}).get("voices") or {}
    return {
        "starts": {}, "stages": copy.deepcopy(spec["story"]), "voices": {k: tuple(v) for k, v in people.items()},
        "end": copy.deepcopy(spec["end"])
    }


def progress(u, spec):
    """(how much of the goal has been done, all of it)."""
    goal, n, t = spec["goal"], int(spec["count"]), u.you.tally
    if goal == "free":
        return 0, 1
    if goal == "story":
        at = u.you.more.get("tale", {})
        return len(spec["story"]) if at.get("over") else max(0, at.get("at", 0)), max(1, len(spec["story"]))
    return {
        "money": int(u.you.money), "jobs": t.get("jobs", 0), "kills": t.get("kill", 0),
        "systems": sum(s.seen for s in u.systems), "species": t.get("species", 0), "landmarks": t.get("site", 0),
        "ships": len(u.you.ships), "races": t.get("won_race", 0), "pets": t.get("tame", 0),
        "stations": sum(p.owner == "you" and p.dock for p in u.places.values()),
        "territory": sum(s.owner == "you" for s in u.systems)
    }[goal], n


def words(spec):
    n = int(spec["count"])
    s = "s" * (n != 1)
    return {
        "story": f"A story in {len(spec['story'])} step{'s' * (len(spec['story']) != 1)}",
        "money": f"Have {n:,} credits".replace(",", " "), "jobs": f"Do {n} job{s}", "kills": f"See off {n} ship{s}",
        "systems": f"See {n} system{s}", "species": f"Find {n} kind{s} of creature",
        "landmarks": f"Come upon {n} landmark{s}", "ships": f"Own {n} ship{s}",
        "races": f"Win {n} race{s}", "pets": f"Tame {n} creature{s}", "stations": f"Own {n} station{s}",
        "territory": f"Hold {n} system{s}", "free": "Live there as you like"
    }[spec["goal"]]


def minutes(u):
    """How long it's been played, in minutes."""
    return u.you.more.get("played", 0.0) / 60


def short(u, spec, done=None):
    """How it's going, in a few words, for a corner of the screen ("" for a story: its step is there already).
    done: what progress() gives, if it's friends' together."""
    got, n = done or progress(u, spec)
    left = f", {max(0, int(spec['limit'] - minutes(u) + 0.99))} min left" if spec["limit"] else ""
    if spec["goal"] in ("story", "free"):
        return left[2:].capitalize()
    what = {"money": "credits", "kills": "seen off", "species": "kinds", "races": "races won",
            "pets": "tamed", "territory": "systems"}.get(spec["goal"], spec["goal"])
    return f"{min(got, n):,} of {n:,} {what}".replace(",", " ") + left


def par(spec):
    return int(spec["par"]) or min(PARS[spec["goal"]], int(spec["limit"]) or MOST_TIME)


def stars(spec, took):
    """1 to 3, for so many minutes."""
    return 3 if took <= par(spec) else 2 if took <= 2 * par(spec) else 1


# ------------------------------------------------------------------------------------------------ what a step may ask
def choices(what, u=None):
    """[(which, in words)] of what a step of one sort may ask for. u: the voyage's universe, for places by name."""
    people = [(f, U.FACTIONS[f]["name"]) for f in U.PEOPLES if u is None or f in u.capital]
    if what == "visit":
        out = [("@near", "The nearest harbour"), ("@town", "The nearest town")]
        out += [("@race", "The nearest with racing"), ("@city", "The nearest cyber city")]
        out += [(f"@people:{f}", f"A harbour of {n}") for f, n in people]
        return out + [(p.name, f"{p.name} ({u.systems[p.system].name})") for p in u.places.values()
                      if p.dock or p.kind == "town"] if u else out
    if what == "scan":
        out = [("@town", "The nearest with a town"), ("@near", "The first of this system")]
        return out + [(b["name"], b["name"]) for s in u.systems for b in s.bodies] if u else out
    if what == "system":
        return [("@far", "One three jumps off")] + ([(s.name, s.name) for s in u.systems] if u else [])
    if what == "kill":
        return [("", "Anybody's"), ("reavers", "Reavers")] + people
    if what in ("mine", "bring"):
        return [(g, U.GOODS[g][0]) for g in (U.RAW if what == "mine" else U.GOODS)]
    if what == "gather":
        return [(i, O.ITEMS[i][0]) for i in GATHER]
    if what == "find":
        return [("", "Anything"), *FINDS.items()]
    if what == "landmark":
        return [("", "Any")] + [(k, v[0][0]) for k, v in O.SITES.items()]
    if what == "ship":
        return [("", "Any")] + [(k, k.capitalize()) for k in (*U.SHIPS, *U.SHIPS.only)]
    if what == "work":
        return [("", "Any")] + [(k, U.work_name(k)) for k in U.WORKS]
    if what == "build":
        return [("", "Anything")] + [(k, v[0]) for k, v in O.PIECES.items()]
    if what in MORE:
        return MORE[what]()
    if what == "annex":
        return [("", "Any")] + [(s.name, s.name) for s in (u.systems if u else ())]
    return [("", "")]


MORE = {
    "craft": lambda: [("", "Anything")] + [(k, O.ITEMS[k][0]) for k in O.RECIPES],
    "hire": lambda: [("", "Anybody")] + [(k, v[0]) for k, v in crew.JOBS.items()],
    "research": lambda: [("", "Anything")] + [(k, v[0]) for k, v in designing.TECHS.items()],
    "claim": lambda: [("", "Any")] + [(k, k.capitalize()) for k in U.SHIPS],
    "seize": lambda: [("", "Any")] + [(k, k.capitalize()) for k in U.STATIONS],
    "built": lambda: [("", "Any")] + [(k, k.capitalize()) for k in founding.PLANS if k != "genome"],
    "mech": lambda: [("", "Any")] + [(k, k.capitalize()) for k in mechs.KINDS],
    "steal": lambda: [("", "Any")] + [(k, k.capitalize()) for k in ("light", "heavy", "tank")],
    "raised": lambda: [("", "Any")] + [(k, v[0]) for k, v in mechs.WORKS.items()],
    "race": lambda: [("", "Any")] + list(raceways.TITLES.items()),
    "won_race": lambda: [("", "In any league")] + [(str(i), v[0]) for i, v in enumerate(raceways.LEAGUES)],
    "augment": lambda: [("", "Any")] + [(k, v[0]) for k, v in cybernetics.SLOTS.items()],
    "genome": lambda: [("", "Any of it"), ("mech", "The mech"), ("ship", "A ship"), ("car", "The car"),
                       ("station", "The station")],
    "lance": lambda: [("", "At anything"), ("ship", "At a ship"), ("place", "At a station or a town")],
    "ally": lambda: [("", "Anybody")] + [(f, U.FACTIONS[f]["name"]) for f in U.PEOPLES if f != "reavers"],
}


GATHER = ("stone", "ore", "silica", "ice", "timber", "fibre", "resin", "crystal", "scrap", "meat", "pelt")


def step(what="visit", **kw):
    """A new step of a story."""
    which = choices(what)[0][0]
    n = {"gather": 10, "mine": 5, "bring": 5, "foes": 2, "kill": 3}.get(what, 1)
    out = dict(proj.DEFAULTS_COSMOS_STEP, title=STEPS[what], goal=[what, which, n])
    if what == "foes":
        out["foes"] = [["fighter", "interceptor"], "Stranger", "reavers"]
    return dict(copy.deepcopy(out), **kw)


def problems(spec):
    """What's wrong with a voyage: a list of lines. It makes nothing, so it's quick."""
    goal = spec.get("goal")
    if goal not in GOALS:
        return [f"goal should be one of {tuple(GOALS)}"]
    out = []
    for name, lo, hi in (("count", 1, MOST[goal]), ("par", 0, MOST_TIME), ("limit", 0, MOST_TIME),
                         ("size", 4, U.MOST_SYSTEMS)):
        if hi and not lo <= int(spec[name] or 0) <= hi:
            out.append(f"{name} should be {lo} to {hi}")
    if spec["begin"] not in BEGIN:
        out.append(f"begin should be one of {tuple(BEGIN)}")
    if spec["people"] not in U.PEOPLES:
        out.append(f"people should be one of {tuple(U.PEOPLES)}")
    out += [f"there's nothing called {i} to carry" for i in spec["pack"] if i not in O.ITEMS]
    out += U.problems(plan(spec))
    if goal == "story" and not spec["story"]:
        out.append("the story has no steps yet")
    off = spec["off"] if isinstance(spec["off"], (list, tuple)) else ()
    asked = [(f"step {i + 1}", s["goal"][0]) for i, s in enumerate(spec["story"]) if s.get("goal")
             and goal == "story"] + [("its goal", goal)]
    out += [f"{who}: {features.FEATURES[NEEDS[what]][0].lower()} {'are' if NEEDS[what][-1] == 's' else 'is'} left out "
            "of this voyage" for who, what in asked if NEEDS.get(what) in off]
    if len(spec["story"]) > MOST_STEPS:
        out.append(f"a story has at most {MOST_STEPS} steps")
    for i, s in enumerate(spec["story"]):
        out += [f"step {i + 1}: {p}" for p in _step_wrong(s)]
    return out


def _step_wrong(s):
    s = dict(proj.DEFAULTS_COSMOS_STEP, **s)
    try:
        what, which, n = s["goal"]
    except (TypeError, ValueError):
        return ["goal should be [what, which, how many]"]
    if what not in STEPS:
        return [f"it should ask for one of {tuple(STEPS)}, not {what!r}"]
    out = [] if s["title"] else ["it needs a title"]
    if isinstance(n, bool) or not isinstance(n, (int, float)) or not 1 <= n <= 1000:
        out.append("how many should be 1 to 1000")
    if what not in ("visit", "scan", "system", "annex") and which not in {k for k, _ in choices(what)}:
        out.append(f"there's nothing called {which!r} to {what}")
    if what == "foes":
        try:
            wing, name, side = s["foes"]
            bad = [k for k in wing if k not in U.SHIPS]
        except (TypeError, ValueError):
            return out + ["foes should be [[ships], what they're called, whose they are]"]
        if bad or not 1 <= len(wing) <= 8:
            out.append(f"there are no ships called {bad[0]}" if bad else "it should send 1 to 8 ships")
        if side not in U.FACTIONS or side == "you" or not name:
            out.append("who it sends need a name, and to be somebody's")
        if len(wing) < n:
            out.append(f"it asks for {n} to be seen off, and sends {len(wing)}")
    gift = s["gift"] or {}
    out += [f"there's nothing called {i} to give" for i in gift.get("items", {}) if i not in O.ITEMS]
    return out


def check(spec, u=None):
    """What would stop a voyage being done, once its galaxy's known: a list of lines. It makes the universe, which takes
    a moment (u: one that's been made)."""
    out = problems(spec)
    if out:
        return out
    u = u or make(spec)
    home = u.system
    towns = [p for p in u.places.values() if p.kind == "town"]
    if spec["begin"] == "foot" and not any(p.system == 0 for p in towns):
        out.append(f"there's no town in {home.name} to begin in on foot")
    solid = any("giant" not in b["kind"] for s in u.systems for b in s.bodies)
    goal, n = spec["goal"], int(spec["count"])
    if goal == "systems" and n > len(u.systems):
        out.append(f"there are only {len(u.systems)} systems")
    if goal in ("species", "landmarks", "pets") and not solid:
        out.append("there's no world to walk on")
    if goal == "races" and not _raced(u):
        out.append("nobody races anywhere here")
    if goal == "territory" and n > len(u.systems):
        out.append(f"there are only {len(u.systems)} systems")
    belts = {g for p in u.places.values() if p.kind == "belt" for g in p.has}
    t = cosmos_tale.Tale(tale(spec))
    for i, s in enumerate(spec["story"] if goal == "story" else ()):
        what, which, _ = s["goal"]
        why = ""
        if what in ("visit", "scan", "system") or what == "annex" and which:
            if t.find(u, "system" if what == "annex" else what, which) is None:
                why = f"there's nowhere to {'go' if what != 'scan' else 'look at'} called {which!r}" \
                    if which[:1] != "@" else "there's nowhere like that"
        elif what == "mine" and which not in belts:
            why = f"no belt has any {U.GOODS[which][0].lower()}"
        elif what in ON_FOOT and not solid:
            why = "there's no world to walk on"
        elif what == "kill" and which not in ("", "reavers") and which not in u.capital:
            why = f"nobody of {U.FACTIONS[which]['name']} is about"
        elif what in ("city", "friend") and not u.cities():
            why = "there's no cyber city"
        elif what in ("race", "won_race") and not _raced(u, which if what == "race" else ""):
            why = "nobody races like that here" if what == "race" and which else "nobody races anywhere here"
        elif what == "augment" and not (u.cities() or u.alleys):
            why = "there's nobody to do it"
        elif what in ("wake", "lance", "warp", "beat_grey", "prometheus", "beam") and u.hollow is None:
            why = "there's no hollow world"
        elif what == "warp" and not (u.allows("genome") and len(u.systems) > 1):
            why = "there's nothing to move it with" if len(u.systems) > 1 else "there's nowhere to take it"
        elif what in ("beat_grey", "prometheus", "beam") and not (u.allows("grey") and u.hollow_set("waves")):
            why = "they never come"
        elif what == "genome" and not _lost(u, which):
            why = "there's nowhere for it to be hidden"
        elif what == "seize" and not any(p.dock and which in ("", p.kind) and p.owner != "you"
                                         for p in u.places.values()):
            why = "there's no such station to take"
        elif what == "clan" and not u.clans:
            why = "there are no pirate clans"
        elif what == "ally" and which and which not in u.capital:
            why = f"nobody of {U.FACTIONS[which]['name']} is about"
        elif what in ("mech", "prototype") and not any(p.kind in ("yard", "citadel") or p.kind == "town"
                                                       and what == "mech" for p in u.places.values()):
            why = "there's nobody to sell one"
        if why:
            out.append(f"step {i + 1}: {why}")
    return out


def _raced(u, kind=""):
    """Whether there's a race to be had somewhere."""
    return any(kind in ("", w["kind"]) for p in u.places.values() for w in u.raceways(p))


def _lost(u, which):
    """Whether what Genome Corp lost is there to be found."""
    adrift = [k for k, *_ in u.strays()]
    return which in ("", "mech") and u.vault_at() is not None or which in ("", "ship") and any(
        "!genome" in k for k in adrift) or which in ("", "car") and "spacecar" in adrift or which in (
            "", "station") and "genome" in adrift


def by_hand(spec, u=None):
    """Has a voyage's galaxy laid out by hand, just as it is."""
    if spec["systems"] is None:
        spec["systems"], spec["links"] = U.layout(u or make(spec))
    return spec["systems"]


def first(spec, k):
    """Has a voyage by hand begin in system k."""
    systems = spec["systems"]
    systems[0], systems[k] = systems[k], systems[0]
    swap = {0: k, k: 0}
    spec["links"] = [sorted(swap.get(i, i) for i in e) for e in spec["links"]]


def take_out(spec, k):
    """Takes a system, and its gates, out of a voyage by hand."""
    spec["systems"].pop(k)
    spec["links"] = [[i - (i > k) for i in e] for e in spec["links"] if k not in e]


def gate(spec, a, b):
    """Joins two systems of a voyage by hand with a gate, or parts them. Whether they're joined now."""
    e = sorted((a, b))
    if e in spec["links"]:
        spec["links"].remove(e)
        return False
    spec["links"].append(e)
    return True
