"""The stealth mode's rules (mode "stealth"), over procibattle's stealth: each stage is a job, a night in a building
with something to fetch and people who'd rather you didn't.

    st = stealth.settings(project)              # the project's "stealth" part, defaults filled in
    spec = st["jobs"][0]                        # one job: project.DEFAULTS_STEALTH_JOB says what it may have
    stealth.check(spec)                         # what's wrong with it, or would stop it being done, in words
    m = stealth.mission(spec)                   # a procibattle.stealth.Mission: site, you, guards, tasks, loot
    stealth.words(spec)                         # "Take the cup, and get out"
    stealth.stars(m)                            # 1 to 3, once it's won: out, never seen, every little thing found

A job's tasks are things to do: "take" (off a stand), "crack" (a safe) or "copy" (at a desk), each with a label, and
maybe the room it's in, by its number; and friend is somebody to bring out with you. The building is one of PLACES, made
from its number (house). Rooms, doors and rounds are as the numbers have them unless they're said: door (the way in),
lamps ({"room": lit}), a guard's round ([[x, z], ...]) and cameras (how many, or a list of rooms).
"""

import json

from andopy_gui.maker import project as proj
from procibattle import stealth as S
from procibattle import venueplan

PLACES = {"pub": "A pub", "inn": "An inn", "parish": "A church", "chapel": "A chapel", "storage": "A storage firm",
          "distribution": "A depot", "office": "An office block", "hotel": "A hotel", "gallery": "An art gallery",
          "history": "A museum", "research": "A research house", "biolab": "A laboratory", "jail": "A lock-up",
          "prison": "A prison"}
KIND_OF = {v: k for k, vs in venueplan.KINDS.items() for v in vs}
DOING = {"take": "Take it", "crack": "Crack a safe for it", "copy": "Copy it at a desk"}
ITEMS = {"cup": S.CUP, "idol": (S.TREASURE, "idol", 1), "ring": S.RING, "crown": (S.TREASURE, "crown", 1),
         "coin": (S.TREASURE, "coin", 1), "violin": ("instruments/held", "violin", 1), "orb": ("items/magic", "orb", 1),
         "book": ("items/magic", "tome", 1), "papers": ("items/consumable", "scroll", 1),
         "purse": ("items/gear", "pouch", 1), "tortoise": ("pets/pet", "tortoise", 1),
         "ferret": ("pets/pet", "ferret", 1), "rabbit": ("pets/pet", "rabbit", 1)}
HOLDS = {"take": 1.5, "crack": 5.0, "copy": 5.0}
AT = {"take": "pedestal", "crack": "safe", "copy": "desk"}
ROOMS = {"take": S._ROOMS, "crack": S._ROOMS, "copy": S.OFFICES + S._ROOMS}
GUARDS = {k: v["title"] for k, v in S.PEOPLE.items()}
MOST = S.MOST
MOST_TIME, MOST_ROUND = 120, 8
WORDS = ("name", "called", "intro", "limit", "ghost", "second", "kit", "skills", "level", "pal")     # not the building


def settings(project):
    return proj.stealth_settings(project)


def job(spec):
    """A job as procibattle's stealth has it."""
    tasks = []
    for t in spec["tasks"]:
        do = t.get("do", "take")
        label = t.get("label") or "something"
        q = S._task({"take": f"Take {label}", "crack": f"Crack the safe: {label}", "copy": f"Copy {label}"}[do], label,
                    AT[do], ROOMS[do], HOLDS[do], None if do == "copy" else ITEMS[t.get("item") or "cup"])
        if t.get("room") is not None:
            q["room"] = int(t["room"])
        tasks.append(q)
    out = dict(key=None, title=spec["name"], place=spec["called"] or PLACES[spec["place"]].lower(), client="",
               pay=0, about=words(spec) + ".", venue=(KIND_OF[spec["place"]], spec["place"], int(spec["house"])),
               guards=[g["kind"] for g in spec["guards"]], rounds=[g.get("round") for g in spec["guards"]],
               tasks=tasks, loot=[S.LOOT[k] for k in spec["loot"]], seed=int(spec["seed"]),
               lamps={int(k): v for k, v in spec["lamps"].items()}, door=spec["door"])
    if spec["friend"]:
        out["friend"] = spec["friend"]
    for k in ("locks", "cards", "vents", "lockers", "cameras", "beams", "dark", "side_doors"):
        out[k] = spec[k]
    return out


def mission(spec, level="normal"):
    """A job about to begin. level: how sharp the watch is, if the job doesn't say."""
    return S.Mission(job(spec), dict(spec["kit"]), spec["skills"], spec["level"] or level)


def key(spec):
    """What a saved night has to have in common with this one to be gone on with."""
    return json.dumps({k: v for k, v in spec.items() if k not in WORDS}, sort_keys=True)


def words(spec):
    """What's to be done, in words."""
    say = {"take": "take {}", "crack": "crack the safe for {}", "copy": "copy {}"}
    todo = [say[t.get("do", "take")].format(t.get("label") or "something") for t in spec["tasks"]]
    if spec["friend"]:
        todo.append(f"find {spec['friend']}")
    text = ", ".join(todo + ["and get out"])
    if spec["ghost"]:
        text += " without being seen"
    return text[:1].upper() + text[1:]


def unseen(m):
    return m.spotted == 0 and m.alarms == 0 and m.tries == 0


def stars(m):
    """1 to 3 for a night that's won: one for getting out, one for nobody ever knowing, one for every little thing."""
    return 1 + unseen(m) + (m.found >= len(m.loot))


def problems(spec):
    """What's wrong with a job: a list of lines."""
    if spec["place"] not in PLACES:
        return [f"place should be one of {tuple(PLACES)}"]
    out = []
    for n, t in enumerate(spec["tasks"]):
        if t.get("do", "take") not in DOING:
            return [f"task {n + 1}: do should be one of {tuple(DOING)}"]
        if (t.get("item") or "cup") not in ITEMS:
            return [f"task {n + 1}: item should be one of {tuple(ITEMS)}"]
    for k in spec["loot"]:
        if k not in S.LOOT:
            return [f"loot should be of {tuple(S.LOOT)}"]
    for k in spec["kit"]:
        if k not in S.GADGETS:
            out.append(f"kit should be of {tuple(S.GADGETS)}")
    for k in spec["skills"]:
        if k not in S.UPGRADES:
            out.append(f"skills should be of {tuple(S.UPGRADES)}")
    if spec["level"] and spec["level"] not in S.LEVELS:
        out.append(f"level should be one of {tuple(S.LEVELS)}, or \"\"")
    for name, hi in (("dark", 1), ("side_doors", 1), ("limit", MOST_TIME)):
        if not 0 <= spec[name] <= hi:
            out.append(f"{name} should be 0 to {hi}")
    if any(len(g.get("round") or ()) > MOST_ROUND for g in spec["guards"]):
        out.append(f"a round should have {MOST_ROUND} places in it at the most")
    if spec["cards"] and not any(g["kind"] in S.PEOPLE and g["kind"] != "dog" for g in spec["guards"]):
        out.append("a door wants a card, and there's nobody there to have one")
    return out + S.problems(job(spec))


def check(spec, m=None):
    """What would stop a job being done, once its building is known: a list of lines. m: its mission, if that's been
    made."""
    out = problems(spec)
    if out:
        return out
    try:
        m = m or mission(spec)
    except ValueError:                                  # (rooms too small, or too full)
        return ["there's no room there for everything: another house, or fewer things"]
    s = m.site
    for n, t in enumerate(spec["tasks"]):
        if t.get("room") is not None and m.tasks[n].room != int(t["room"]):
            out.append(f"there's no room for {t.get('label') or 'task ' + str(n + 1)} there")
    if spec["limit"]:
        need = least_time(m) / 60
        if need > spec["limit"]:
            out.append(f"there isn't time: it takes about {need:.0f} minutes")
    if spec["door"] is not None and s.way_in.id != spec["door"]:
        out.append("you can't come in by that door")
    return out


def least_time(m):
    """About how many seconds a night takes somebody who knows the way."""
    at, far, s = (m.you.x, m.you.z), 0.0, m.site
    for q in [(t.ax, t.az) for t in m.tasks] + [(m.you.x, m.you.z)]:
        way = s.path(*at, *q) or [q]
        for x, z in way:
            far += ((x - at[0]) ** 2 + (z - at[1]) ** 2) ** 0.5
            at = x, z
    return far / S.SPEED["sneak"] + sum(t.hold for t in m.tasks)
