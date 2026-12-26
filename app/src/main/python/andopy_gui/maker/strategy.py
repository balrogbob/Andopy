"""The strategy mode's rules (mode "strategy"), without a window: its battles, and trying one out. The fighting is
procibattle's warfront, and the ground its warfield.

    from andopy_gui.maker import project, strategy
    st = project.strategy_settings(p)                 # the game.json's "strategy", defaults filled in
    w = strategy.world(st, st["battles"][0])          # a procibattle.warfront.World, ready to step
    strategy.check(st["battles"][0])                  # what's wrong with a battle, in words
    strategy.trial(st, 0)                             # the computer plays every side: won, minutes, lost

A battle:

    map       None: made from "seed", "size" and "theme"; or one laid out by hand: a warfield Field's to_dict(), which
              bake() starts from the seed's and brush() draws on
    sides     2 to 4 of them: {"people": "compact", "skarn" or "lattice", "who": "you" (the first), "friend" (somebody
              who joins, or the computer) or "computer", "team", "name", "level" (easy, normal, hard, brutal, or still:
              it only does as it's told), "starts": "base" or "nothing", "ore", "gas", "allow": the kinds and studies it
              may make, or None}
    units     what stands there at the start: [{"side", "kind", "at": [x, y], "tag"}, ...]. Tags are names for some of
              them, for goals and events: "target" and "keep" mean something by themselves
    goal      raze (every building of the others), survive ("minutes" of it), gather ("ore"), reach ("place": [x, y, r],
              by anybody, or by those tagged "keep" if there are any) or hunt (everything tagged "target")
    events    what happens on the way: [{"when": {...}, "do": [[...], ...], "again": seconds or None}, ...], in the
              words of procibattle's warfront.World._tell: {"time": 60} and ["say", "Captain", "Here they come."],
              ["spawn", 1, "nipper", 6, 40, 40, ["attack", 12, 12]] and the rest

Whatever the goal, it's lost once you (and your friends) have no buildings left, or nobody at all where you had none; or
once anything tagged "keep" is.
"""
import copy
import json
import threading

from andopy_gui.maker import project as proj
from procibattle import warfield, warfront, warkinds
from procibattle.warfront import DT, FACTIONS, KINDS, STUDIES
from procibattle.warmind import LEVELS

GOALS = {
    "raze": ("Raze", "Leave the others no building standing."),
    "survive": ("Hold out", "Still be there when the time's up."),
    "gather": ("Gather", "Bring in so much ore."),
    "reach": ("Reach a place", "Get somebody there."),
    "hunt": ("Hunt", "Destroy everything tagged \"target\"."),
}
WHO = {"you": "You", "friend": "A friend, or the computer", "computer": "The computer"}
STARTS = {"base": "A base and workers", "nothing": "Only what's put there"}
SKILLS = dict({k: k.capitalize() for k in LEVELS}, still="Still (does as events say)")
THEMES = {k: v["title"] for k, v in warfield.THEMES.items()}
SIZES = (56, 120)
MOST = 160  # things put on a map
# what an event waits for and does, for the editor: (its words, what a new one has)
WHENS = {
    "time": ("After so long", 60),
    "has": ("A side has", {"barracks": 1}),
    "ore": ("Ore gathered", 500),
    "inside": ("Somebody's at a place", [20, 20, 5]),
    "gone": ("One tagged is lost", "target"),
    "razed": ("A side's buildings are gone", 1),
    "flag": ("A flag is up", "alarm"),
    "told": ("After another event", 0),
}
DOES = {
    "say": ("Somebody says", ["say", "Captain", "Here they come."]),
    "spawn": ("Troops come", ["spawn", 1, "nipper", 6, 20, 20, None, ""]),
    "give": ("Ore and gas for a side", ["give", 0, 200, 0]),
    "light": ("A place is lit", ["light", 0, 20, 20, 7, 20]),
    "order": ("Those tagged go", ["order", "target", ["attack", 20, 20]]),
    "flag": ("A flag goes up", ["flag", "alarm"]),
    "win": ("A team wins", ["win", 0]),
}

settings = proj.strategy_settings
TRYING = threading.Lock()  # held while a trial has the units changed: a battle for real waits for it


def words(spec):
    """What there is to do, in a line."""
    kind = spec["goal"]
    if kind == "survive":
        return f"Hold out for {spec['minutes']:g} minute{'s' * (spec['minutes'] != 1)}"
    if kind == "gather":
        return f"Gather {int(spec['ore'])} ore"
    if kind == "reach":
        return "Get " + ("them" if any(u.get("tag") == "keep" for u in spec["units"]) else "somebody") + " to the mark"
    return {"raze": "Destroy every enemy building", "hunt": "Destroy the target"}.get(kind, "")


def side_name(side, i):
    return side.get("name") or ("You" if i == 0 else FACTIONS[side["people"]]["title"])


def seats(spec):
    """The sides people can have: their numbers, yours first."""
    return [i for i, s in enumerate(spec["sides"]) if s.get("who") in ("you", "friend")]


# ---------------------------------------------------------------------------------------------------- the ground


def by_hand(spec):
    return spec.get("map") is not None


def key(spec):
    """What a battle's field depends on, as a string: saves are for a battle as it was."""
    if by_hand(spec):
        return json.dumps(spec["map"], sort_keys=True)
    return json.dumps([spec["seed"], spec["size"], spec["theme"], len(spec["sides"])])


_fields = {}


def field(spec):
    """A battle's warfield.Field, one of its own. Raises ValueError and the like if it can't be."""
    if by_hand(spec):
        return warfield.parse(dict(spec["map"], theme=spec["theme"]))
    k = key(spec)
    if k not in _fields:  # (one takes a moment to make)
        if len(_fields) > 12:
            _fields.clear()
        _fields[k] = warfield.generate(int(spec["seed"]), len(spec["sides"]), int(spec["size"]),
                                       spec["theme"]).to_dict()
    return warfield.parse(copy.deepcopy(_fields[k]))


def bake(spec):
    """Lays the ground out by hand, as it is now, to be drawn on."""
    if not by_hand(spec):
        spec["map"] = field(spec).to_dict()


def forget(spec):
    """Back to the seed's own ground."""
    spec["map"] = None


def blank(spec):
    """An empty field, to draw all of."""
    spec["map"] = warfield.blank(int(spec["size"]), spec["theme"]).to_dict()
    return field(spec)


def brush(f, what, points, r=2.0, mirror=1):
    """Draws on a field: what is low, middle, high, road, pool, rock, clear, start, site, ore, rich, vent or lift;
    points: [(x, y), ...], one for most and all of the way for a road. Why not, or ""."""
    b = warfield.Brush(f, mirror)
    x, y = points[-1]
    if what in ("low", "middle", "high"):
        b.ground(x, y, r, ("low", "middle", "high").index(what))
    elif what == "road":
        if len(points) < 2:
            return ""
        b.road(points, max(1.6, r))
    elif what in ("pool", "rock", "clear"):
        b.bar(x, y, r, "" if what == "clear" else what)
    elif what in ("start", "site"):
        if not b.base(x, y, what == "start"):
            return "A base needs room: 18 from the next one, 9 from the edge, and four starts at most."
    elif what in ("ore", "rich", "vent"):
        if not b.deposit(x, y, "vent" if what == "vent" else "ore", what == "rich"):
            return "It needs level ground with nothing on it."
    elif what == "lift":
        b.lift(x, y)
    else:
        raise ValueError(f"no such brush: {what!r}")
    return ""


# ---------------------------------------------------------------------------------------------------- what's wrong


def _num(v, lo, hi):
    return type(v) in (int, float) and lo <= v <= hi


def problems(spec):
    """What's wrong with a battle's settings: a list of strings. Whether its ground will do is check()'s to say."""
    out = []
    for k, ok in (("theme", THEMES), ("goal", GOALS)):
        if spec.get(k) not in ok:
            out.append(f"{k} should be one of {list(ok)}")
    if not _num(spec.get("size"), *SIZES) or spec["size"] % 2:
        out.append(f"size should be an even {SIZES[0]} to {SIZES[1]} cells")
    for k, lo, hi in (("minutes", 0.5, 60), ("ore", 50, 50000), ("par", 0, 120), ("spare", 0, 500)):
        if not _num(spec.get(k), lo, hi):
            out.append(f"{k} should be {lo} to {hi}")
    sides = spec.get("sides") or []
    if not 2 <= len(sides) <= 4:
        return out + ["it needs 2 to 4 sides"]
    for i, s in enumerate(sides):
        at = f"side {i + 1}"
        for k, ok in (("people", FACTIONS), ("who", WHO), ("level", SKILLS), ("starts", STARTS)):
            if s.get(k) not in ok:
                out.append(f"{at}: {k} should be one of {list(ok)}")
        if (s.get("who") == "you") != (i == 0):
            out.append(f"{at}: the first side is yours, and no other")
        if s.get("team") not in (0, 1, 2, 3):
            out.append(f"{at}: team should be 0 to 3")
        if not _num(s.get("ore"), 0, 50000) or not _num(s.get("gas"), 0, 50000):
            out.append(f"{at}: ore and gas should be 0 to 50000")
        if s.get("allow") is not None:
            out += [f"{at}: there's no {k!r} to allow" for k in s["allow"] if k not in KINDS and k not in STUDIES]
    if len({s.get("team") for s in sides}) < 2:
        out.append("somebody has to be against you: another team")
    units = spec.get("units") or []
    if len(units) > MOST:
        out.append(f"{MOST} things on a map are as many as there can be")
    for u in units:
        if u.get("kind") not in KINDS or u.get("side") not in range(len(sides)):
            out.append(f"there's no {u.get('kind')!r} for side {u.get('side')!r}")
        elif not _spot(u.get("at")):
            out.append(f"{u['kind']}: at should be [x, y]")
    if spec.get("goal") == "hunt" and not any(u.get("tag") == "target" for u in units) and \
            not any(d[0] == "spawn" and "target" in d for e in spec.get("events") or () for d in e.get("do") or ()
                    if d):
        out.append("nothing's tagged \"target\", so there's nothing to hunt")
    if spec.get("goal") == "reach" and not _spot(spec.get("place"), 3):
        out.append("there's no place to reach: put the mark somewhere")
    for i, e in enumerate(spec.get("events") or []):
        out += [f"event {i + 1}: {why}" for why in _event(e, i, sides)]
    return out


def _spot(v, n=2):
    return isinstance(v, (list, tuple)) and len(v) == n and all(_num(q, 0, 200) for q in v)


def _event(e, k, sides):
    """What's wrong with an event."""
    out, n = [], len(sides)
    when, do = e.get("when"), e.get("do")
    if not isinstance(when, dict) or not when:
        return ["it waits for nothing"]
    if not isinstance(do, list) or not do:
        return ["it does nothing"]
    if e.get("again") is not None and not _num(e["again"], 1, 3600):
        out.append("again should be seconds, or None")
    good = {
        "time": lambda v: _num(v, 0, 36000),
        "flag": lambda v: isinstance(v, str),
        "gone": lambda v: isinstance(v, str),
        "count": lambda v: _num(v, 1, 500),
        "side": lambda v: v in range(n),
        "ore": lambda v: _num(v, 0, 10**6),
        "inside": lambda v: _spot(v, 3),
        "tag": lambda v: isinstance(v, str),
        "told": lambda v: v in range(k),
        "after": lambda v: isinstance(v, list) and len(v) == 2 and v[0] in range(k) and _num(v[1], 0, 36000),
        "has": lambda v: isinstance(v, dict) and v and all(q in KINDS and _num(m, 1, 200) for q, m in v.items()),
        "lost": lambda v: all(q in range(n) for q in (v if isinstance(v, list) else [v])),
        "razed": lambda v: all(q in range(n) for q in (v if isinstance(v, list) else [v])),
    }
    for w, v in when.items():
        if w not in good:
            out.append(f"it can't wait for {w!r}")
        elif not good[w](v):
            out.append(f"{w} can't be {v!r}" +
                       (" (an event before it, counted from 0)" if w in ("told", "after") else ""))
    for d in do:
        why = _deed(d, n) if isinstance(d, (list, tuple)) and d else "that's nothing to do"
        if why:
            out.append(why)
    return out


def _order(o):
    return isinstance(o, (list, tuple)) and len(o) > 0 and (o[0] in ("hold", "stop") or
                                                            o[0] in ("move", "attack", "patrol") and _spot(o[1:]))


def _deed(d, n):
    what, v = d[0], list(d[1:])
    try:
        ok = {
            "say": lambda: len(v) == 2 and all(isinstance(q, str) and q for q in v),
            "spawn": lambda: v[0] in range(n) and v[1] in KINDS and _num(v[2], 1, 40) and _spot(v[3:5]) and
            (len(v) < 6 or not v[5] or _order(v[5])) and (len(v) < 7 or isinstance(v[6], str)),
            "give": lambda: v[0] in range(n) and _num(v[1], 0, 10**5) and _num(v[2], 0, 10**5),
            "light": lambda: v[0] in range(4) and _spot(v[1:3]) and _num(v[3], 1, 40) and _num(v[4], 1, 3600),
            "flag": lambda: isinstance(v[0], str),
            "order": lambda: isinstance(v[0], str) and _order(v[1]),
            "win": lambda: v[0] in range(4),
            "limit": lambda: v[0] in range(n) and (v[1] is None or isinstance(v[1], list)),
        }[what]()
    except KeyError:
        return f"it can't {what!r}"
    except (IndexError, TypeError):
        ok = False
    return "" if ok else f"{what}: {json.dumps(v)} won't do"


def check(spec, f=None):
    """Everything that's wrong with a battle, its ground as well."""
    out = problems(spec)
    if out:
        return out
    try:
        f = f or field(spec)
    except (ValueError, KeyError, TypeError, IndexError, RuntimeError) as e:
        return [str(e)]
    need = [i for i, s in enumerate(spec["sides"]) if s["starts"] == "base"]
    if need and max(need) >= len(f.starts):
        out.append(f"side {max(need) + 1} has nowhere to start: there {'is' if len(f.starts) == 1 else 'are'} "
                   f"{len(f.starts)} start{'s' * (len(f.starts) != 1)}")
    if len(f.starts) > 1:
        out += [w for w in f.problems() if not need and "start" not in w or need]
    mine = [i for i in range(len(spec["sides"])) if spec["sides"][i]["team"] == spec["sides"][0]["team"]]
    if not any(i in need for i in mine) and not any(u["side"] == 0 for u in spec["units"]):
        out.append("you have neither a base nor anybody")
    if spec["goal"] == "raze":
        foes = [i for i in range(len(spec["sides"])) if i not in mine]
        if not any(i in need for i in foes) and not any(u["side"] in foes and not KINDS[u["kind"]]["unit"]
                                                        for u in spec["units"]):
            out.append("the others have no buildings to raze")
    if spec["goal"] == "gather" and not f.nodes:
        out.append("there's no ore to gather")
    for u in spec["units"]:
        if not (1 <= u["at"][0] < f.n - 1 and 1 <= u["at"][1] < f.n - 1):
            out.append(f"{KINDS[u['kind']]['title']}: it's off the map")
    if spec["goal"] == "reach":
        x, y, r = spec["place"]
        if not (0 <= x < f.n and 0 <= y < f.n) or not any(not f.wall[b][a]
                                                          for b in range(max(0, int(y - r)), min(f.n,
                                                                                                 int(y + r) + 1))
                                                          for a in range(max(0, int(x - r)), min(f.n,
                                                                                                 int(x + r) + 1))):
            out.append("nobody can stand at the mark")
        else:
            first = next(((int(u["at"][0]), int(u["at"][1]))
                          for u in spec["units"] if u["side"] == 0 and KINDS[u["kind"]]["unit"]),
                         f.starts[0] if need and f.starts else None)
            ground = f.reach(first) if first and not f.wall[first[1]][first[0]] else ()
            if ground and not any((a - x)**2 + (b - y)**2 < r * r for a, b in ground):
                out.append("the mark can't be walked to")
    return out


# ---------------------------------------------------------------------------------------------------- the battle


def adjust(st):
    """Makes the game's units and buildings what its "kinds" say (before world(); None: as they were)."""
    warkinds.adjust(st["kinds"] if st else None)


def world(st, spec, people=1, names=(), bots=None):
    """A battle, ready to step. people: how many are playing (the first of seats()), called names; bots: a level for
    their sides too, to watch or to try it."""
    adjust(st)
    f = field(spec)
    taken = seats(spec)[:max(1, people)]
    sides = []
    for i, s in enumerate(spec["sides"]):
        ai = None if s["level"] == "still" else s["level"]
        name = side_name(s, i)
        if i in taken:
            ai = bots
            k = taken.index(i)
            name = names[k] if k < len(names) else name
        sides.append(
            dict(people=s["people"], team=s["team"], name=name, ai=ai, ore=s["ore"], gas=s["gas"],
                 start=min(i, max(0,
                                  len(f.starts) - 1)), limit=s["allow"]))
    story, goals = _story(spec)
    w = warfront.World(f, sides, int(spec["seed"]), story, goals, bases=False, last=spec["goal"] == "raze")
    for i, s in enumerate(spec["sides"]):
        if s["starts"] == "base":
            w._settle(w.sides[i])
    for u in sorted(spec["units"], key=lambda u: KINDS[u["kind"]]["unit"]):  # (buildings first: people stand clear)
        w.add(u["side"], u["kind"], float(u["at"][0]), float(u["at"][1]), u.get("tag") or "")
    w._joined()
    w._look()
    w._sum()
    return w


def _story(spec):
    """The events, then what the goal and losing need: (story, goals)."""
    story = [dict(when=dict(e["when"]), do=[list(d) for d in e["do"]], again=e.get("again")) for e in spec["events"]]
    us = spec["sides"][0]["team"]
    ours = [i for i, s in enumerate(spec["sides"]) if s["team"] == us]
    foe = next(s["team"] for s in spec["sides"] if s["team"] != us)
    kind, goals = spec["goal"], [dict(id="goal", text=words(spec))]
    done = [["goal", "goal", True], ["win", us]]
    if kind == "survive":
        goals[0]["until"] = float(spec["minutes"]) * 60
        story.append(dict(when={"time": float(spec["minutes"]) * 60}, do=done))
    elif kind == "gather":
        goals[0].update(ore=True, count=int(spec["ore"]))
        story += [dict(when={"ore": int(spec["ore"]), "side": i}, do=done) for i in ours]
    elif kind == "reach":
        when = {"inside": [float(v) for v in spec["place"]]}
        if any(u.get("tag") == "keep" for u in spec["units"]):
            when["tag"] = "keep"
        story += [dict(when=dict(when, side=i), do=done) for i in ours]
        story.append(dict(when={"time": 0}, do=[["light", us, *(float(v) for v in spec["place"][:2]), 4.0, 36000]]))
    elif kind == "hunt":
        n = sum(u.get("tag") == "target" for u in spec["units"])
        n += sum(
            int(d[3]) for e in spec["events"] for d in e["do"] if d[0] == "spawn" and len(d) > 7 and d[7] == "target")
        if n > 1:
            goals[0].update(gone="target", count=n)
        story.append(dict(when={"gone": "target", "count": n}, do=done))
    lost = [["goal", "goal", False], ["win", foe]]
    built = any(spec["sides"][i]["starts"] == "base"
                for i in ours) or any(u["side"] in ours and not KINDS[u["kind"]]["unit"] for u in spec["units"])
    if kind != "raze" or not built:
        story.append(dict(when={"razed" if built else "lost": ours}, do=lost))
    if any(u.get("tag") == "keep" for u in spec["units"]):
        goals.append(dict(id="keep", text="Lose none of those you're looking after"))
        story.append(dict(when={"gone": "keep"}, do=[["goal", "keep", False]] + lost[1:]))
    return story, goals


def stars(spec, w, me=0):
    """1 for winning, one for being quick, and one for losing few."""
    if not w.over or w.won != w.sides[me].team:
        return 0
    quick = spec["goal"] == "survive" or not spec["par"] or w.time <= spec["par"] * 60
    return 1 + bool(quick) + (w.sides[me].tally["lost"] <= spec["spare"])


def for_stars(spec):
    """What the other two stars are for, in words."""
    out = [] if spec["goal"] == "survive" or not spec["par"] else [f"within {spec['par']:g} minutes"]
    out.append(f"lose no more than {spec['spare']}" if spec["spare"] else "lose nobody")
    return ", ".join(out)


def _lead(w, spec):
    """Orders for a squad with no base, which the computer's side wouldn't know what to do with: on to the goal, those
    who are looked after behind the rest."""
    us = w.units(0)
    kept, rest = [u for u in us if u.tag == "keep"], [u for u in us if u.tag != "keep"]
    foes = [t for t in w.things.values() if not w.ally(0, t.owner)]
    for u in rest or kept:
        if u.orders:
            continue
        if spec["goal"] == "reach":
            x, y = spec["place"][:2]
        else:
            marked = [t for t in foes if t.tag == "target"] or foes
            if not marked:
                return
            t = min(marked, key=lambda t: (t.x - u.x)**2 + (t.y - u.y)**2)
            x, y = t.x, t.y
        w.order(0, [u.id], ["attack", x, y])
    if rest and kept:
        x = sum(u.x for u in rest) / len(rest)
        y = sum(u.y for u in rest) / len(rest)
        near = min(rest, key=lambda u: (u.x - x)**2 + (u.y - y)**2)
        w.order(0, [u.id for u in kept], ["move", near.x, near.y])


def trial(st, k, minutes=15.0, level="hard", stop=lambda: False):
    """The computer plays every side of battle k: dict(over, won, minutes, lost, stars)."""
    spec = st["battles"][k]
    with TRYING:
        try:
            w = world(st, spec, bots=level)
            while not w.over and w.t < minutes * 60 / DT and not stop():
                if w.t % 20 == 0 and spec["sides"][0]["starts"] != "base":
                    _lead(w, spec)
                w.step()
                w.pop_events()
        finally:
            adjust(None)
    return dict(over=w.over, won=w.over and w.won == w.sides[0].team, minutes=w.time / 60,
                lost=w.sides[0].tally["lost"], stars=stars(spec, w))
