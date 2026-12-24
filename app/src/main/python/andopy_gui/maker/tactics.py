"""The tactics mode's rules (mode "tactics"), without a window: its battles, the band that fights them, and trying one
out. The fighting itself is procibattle's tactics module.

    from andopy_gui.maker import project, tactics
    st = project.tactics_settings(p)                  # the game.json's "tactics", defaults filled in
    band = tactics.Band.start(st)                     # who's with you, and what they've learned
    b = tactics.battle(st, 0, band)                   # a procibattle.tactics.Battle
    tactics.trial(st, 0)                              # the computer plays both sides: won, rounds, fallen
    tactics.check(st["battles"][0])                   # what's wrong with a map, in words

A battle's ground, and who stands on it, come from its theme, kind and seed, or are laid out by hand (bake() starts from
what the seed gave):

    ground    rows of letters, the furthest from you first: . grass , dirt _ stone s sand * snow m mud ~ shallow
              w deep = bridge i ice
    heights   rows of digits, in steps of half a metre (people climb two at a time, and drop four)
    things    rows: . nothing T tree R rock C crag # wall b brush c crate o oil barrel $ chest K cage E engine
    starts    [[x, y], ...]: where the band begins; exits: where captives are brought (None: to the starts)
    goal      [x, y]: the standard or the seat, for "hold" and "seize"
    foes      [{"kind", "at": [x, y], "level" (0: the battle's), "boss", "name", "awake"}, ...], or None: some of the
              gang, as many as suit the band

A cell is [x, y]: y grows away from you, and x to the left, as the battle is first seen. "waves" says who comes later:
[[round, {"wolf": 2}], ...], or None (as the kind of battle has it).
"""
import copy
import json
import random

from procibattle import tactics as T

FALLEN = {"back": "They're back for the next battle", "rest": "They sit one battle out",
          "gone": "They're gone for good"}
PAR = {"rout": 8, "rescue": 12, "seize": 9, "wreck": 10, "hunt": 9}         # rounds, for the third star
SIZES = ((10, 24), (10, 26))                                                # the least and most cells, each way
MOST, MOST_FOES = 9, 16                                                     # people who can start, and foes by hand
GROUNDS = {v: k for k, v in T.Field.LETTERS.items()}
LAYERS = ("ground", "heights", "things", "starts", "exits", "goal", "foes", "waves")
WORDS = ("name", "about", "intro", "lines", "after", "sky", "weather", "pay", "par")


def settings(project):
    from andopy_gui.maker.project import tactics_settings
    return tactics_settings(project)


def key(spec):
    """What a saved game has to match to be carried on: everything but the words and the sky."""
    return json.dumps({k: v for k, v in spec.items() if k not in WORDS}, sort_keys=True)


def gang(spec):
    """Who's on the other side, when nobody says."""
    if spec["gang"] != "auto":
        return spec["gang"]
    gangs = T.THEMES[spec["theme"]]["gangs"]
    return gangs[int(spec["seed"]) % len(gangs)]


def spoken(lines):
    """[(who, words)] from lines such as "Maud: Quiet, now." (who: "" if nobody says it)."""
    out = []
    for line in lines or []:
        who, colon, words = str(line).partition(":")
        if colon and words.strip() and len(who) < 24:
            out.append((who.strip(), words.strip()))
        elif str(line).strip():
            out.append(("", str(line).strip()))
    return out


# --------------------------------------------------------------------------- the ground


def field(spec):
    """A battle's procibattle.tactics.Field."""
    if spec["ground"] is None:
        w, d = spec["size"]
        return T.Field(spec["theme"], spec["kind"], int(spec["seed"]), int(w), int(d))
    f = T.Field.parse(spec["ground"], spec["heights"], spec["theme"], spec["kind"])
    f.seed = int(spec["seed"])
    for r, row in enumerate(spec["things"] or []):
        y = f.d - 1 - r
        for x, letter in enumerate(row):
            if letter != ".":
                kind = T.Field.MARKS[letter]
                n = random.Random(f"{x}:{y}:{kind}")            # (each looks as it did when others come and go)
                f.things[x, y] = dict(kind=kind, variant=n.randrange(6), hp=T.THINGS[kind].get("hp", 0),
                                      turn=n.randrange(4))
    f.starts = [tuple(c) for c in spec["starts"] or []]
    f.exits = [tuple(c) for c in spec["exits"] or spec["starts"] or []]
    want = {"rescue": "cage", "wreck": "engine"}.get(spec["kind"])
    f.marks = sorted(c for c, t in f.things.items() if t["kind"] == want)
    if spec["kind"] in ("hold", "seize") and spec["goal"]:
        f.marks = [tuple(spec["goal"])]
    if spec["foes"] is None and f.starts:                       # somewhere for a gang to stand
        near = f.marks[0] if f.marks else (f.w // 2, f.d - 3)
        where = f.spread(f.starts[0])
        f.posts = [c for c in f._posts(random.Random(f"posts:{f.seed}"), near) if c in where]
    return f


def by_hand(spec):
    return spec["ground"] is not None


def bake(spec):
    """Lays a battle out by hand, as its seed has it: ground, things, places and foes. In place."""
    if by_hand(spec):
        return
    f = field(spec)
    b = T.Battle(job(spec), [T.Unit(0, "knight", (0, 0)) for _ in range(min(int(spec["most"]), len(f.starts)))],
                 field=f)
    rows = range(f.d - 1, -1, -1)
    things = {v: k for k, v in T.Field.MARKS.items()}
    spec["ground"] = ["".join(GROUNDS[g] for g in f.ground[y]) for y in rows]
    spec["heights"] = ["".join(str(min(9, h)) for h in f.height[y]) for y in rows]
    spec["things"] = ["".join(things[f.things[x, y]["kind"]] if (x, y) in f.things else "." for x in range(f.w))
                      for y in rows]
    spec["starts"], spec["exits"] = [list(c) for c in f.starts], None
    spec["goal"] = list(f.marks[0]) if spec["kind"] in ("hold", "seize") else None
    spec["size"] = [f.w, f.d]
    if spec["foes"] is None:
        spec["foes"] = [foe(u.kind, u.at, 0 if u.level == spec["level"] else u.level, u.boss,
                            u.title if u.boss else "") for u in b.foes(0)]
        waves = []
        for n, share in b.waves:
            if isinstance(share, float):
                names = b.hire(T.GANGS[b.mission["gang"]], b._purse * share, spec["level"],
                               random.Random(f"wave:{b.mission['seed']}:{n}"), 5)
                waves.append([n, {k: names.count(k) for k in dict.fromkeys(names)}])
        if spec["waves"] is None:
            spec["waves"] = waves


def foe(kind, at, level=0, boss=False, name=""):
    return {"kind": kind, "at": [int(at[0]), int(at[1])], "level": int(level), "boss": bool(boss), "name": name,
            "awake": False}


def forget(spec):
    """Back to what the seed gives."""
    for k in LAYERS:
        spec[k] = None


def blank(spec):
    """Flat, open ground, with the band on this side and one foe on the other. In place."""
    w, d = (int(n) for n in spec["size"])
    forget(spec)
    spec["ground"] = [GROUNDS[T.THEMES[spec["theme"]]["ground"]] * w] * d
    spec["heights"], spec["things"] = ["0" * w] * d, ["." * w] * d
    m = w // 2
    spec["starts"] = [[x, y] for y in (0, 1) for x in (m, m - 1, m + 1, m - 2, m + 2)][:MOST]
    spec["foes"], spec["waves"] = [foe("goblin", (m, d - 3))], []
    suit(spec)


def suit(spec):
    """Sees that a battle laid out by hand has what its kind needs: a goal, cages, engines, a captain. In place."""
    if not by_hand(spec):
        return
    kind, f = spec["kind"], field(spec)
    used = {tuple(q["at"]) for q in spec["foes"] or []} | set(f.starts) | set(f.things)
    room = sorted((c for c in (f.spread(f.starts[0]) if f.starts else f._cells()) if c not in used
                   and not f.bars(c)), key=lambda c: abs(c[0] - f.w // 2) + abs(c[1] - (f.d - 4)))
    if kind in ("hold", "seize"):
        at = spec["goal"]
        if at is None or not f.inside(tuple(at)):
            spec["goal"] = list(room[0]) if room else None
    else:
        spec["goal"] = None
    want = {"rescue": "K", "wreck": "E"}.get(kind)
    if want and room and not f.marks:
        put(spec, "things", room[0], want)
    if kind == "hunt" and spec["foes"] and not any(q["boss"] for q in spec["foes"]):
        spec["foes"][-1]["boss"] = True


def put(spec, layer, c, letter):
    """Changes a letter in one of the rows. In place."""
    rows = spec[layer]
    r = len(rows) - 1 - c[1]
    rows[r] = rows[r][:c[0]] + letter + rows[r][c[0] + 1:]


def got(spec, layer, c):
    return spec[layer][len(spec[layer]) - 1 - c[1]][c[0]]


def resize(spec, w, d):
    """Another size: laid out by hand, ground is added or taken at the far side and the left, and foes come in to stay
    inside. In place."""
    (w0, w1), (d0, d1) = SIZES
    w, d = max(w0, min(w1, int(w))), max(d0, min(d1, int(d)))
    spec["size"] = [w, d]
    if not by_hand(spec):
        return
    for layer, new in (("ground", GROUNDS[T.THEMES[spec["theme"]]["ground"]]), ("heights", None), ("things", ".")):
        rows = [r[:w] + (new or r[-1]) * (w - len(r)) for r in spec[layer]][-d:]
        spec[layer] = [rows[0] if new is None else new * w] * (d - len(rows)) + rows
    inside = lambda c: c[0] < w and c[1] < d  # noqa: E731
    spec["starts"] = [c for c in spec["starts"] or [] if inside(c)]
    spec["exits"] = [c for c in spec["exits"] or [] if inside(c)] or None
    if spec["foes"]:                                            # (those left outside come in to the nearest room)
        f = field(dict(spec, foes=[]))
        used = {tuple(q["at"]) for q in spec["foes"] if inside(q["at"])} | set(f.starts) | set(f.marks)
        where = f.spread(f.starts[0]) if f.starts else f._cells()
        for q in list(spec["foes"]):
            if inside(q["at"]):
                continue
            room = [c for c in where if c not in used and not f.bars(c)]
            if not room:
                spec["foes"].remove(q)
                continue
            at = min(room, key=lambda c: (abs(c[0] - q["at"][0]) + abs(c[1] - q["at"][1]), c))
            q["at"] = list(at)
            used.add(at)
    suit(spec)


def check(spec, field_=None):
    """What's wrong with a battle, as strings (empty: it can be fought)."""
    try:
        f = field_ or field(spec)
    except (ValueError, KeyError, IndexError, RuntimeError) as e:
        return [str(e)]
    out, kind = [], spec["kind"]
    if not f.starts:
        return ["Nobody has a place to start."]
    if any(not f.inside(c) or f.bars(c) for c in f.starts):
        out.append("Somebody would start where nobody can stand.")
    elif len(f.starts) < int(spec["most"]):
        out.append(f"There are {len(f.starts)} places to start, for {spec['most']}.")
    if out and not f.inside(f.starts[0]):
        return out
    where = f.spread(f.starts[0])
    if any(c not in where for c in f.starts):
        out.append("The band can't all get together.")
    if kind in ("hold", "seize"):
        if not f.marks or not f.inside(f.marks[0]):
            out.append("There's no goal: put it somewhere.")
        elif f.marks[0] not in where:
            out.append("The goal can't be reached.")
    elif kind in ("rescue", "wreck"):
        what = "cage" if kind == "rescue" else "engine"
        if not f.marks:
            out.append(f"There's no {what} on the field.")
        for c in f.marks:
            near = [q for q in f.beside(c) if q in where]
            if not near:
                out.append(f"The {what} at {c[0]}, {c[1]} can't be reached.")
            elif kind == "rescue" and not any(q in f.spread(near[0]) for q in f.exits):
                out.append(f"Nobody could get back from the cage at {c[0]}, {c[1]}.")
    foes = spec["foes"]
    if foes is None:
        if not f.posts:
            out.append("There's nowhere for foes to stand.")
        return out
    if kind == "hunt" and not any(q["boss"] for q in foes):
        out.append("One of the foes has to be the captain.")
    if not foes and kind != "hold":
        out.append("There are no foes.")
    seen = set(f.starts)
    for q in foes:
        c, name = tuple(q["at"]), (q["name"] or T.FOES[q["kind"]]["title"])
        floats = bool(T.FOES[q["kind"]].get("floats"))
        if not f.inside(c) or f.bars(c, floats):
            out.append(f"{name} can't stand at {c[0]}, {c[1]}.")
        elif c in seen:
            out.append(f"{name} stands on somebody at {c[0]}, {c[1]}.")
        elif not floats and c not in where and (kind == "rout" or q["boss"]):
            out.append(f"{name} at {c[0]}, {c[1]} can't be got at.")
        seen.add(c)
    return out


# --------------------------------------------------------------------------- the battle


def job(spec):
    """A battle as procibattle.tactics.Battle takes it."""
    kind = spec["kind"]
    out = dict(kind=kind, theme=spec["theme"], level=int(spec["level"]), gang=gang(spec), seed=int(spec["seed"]),
               pay=int(spec["pay"]), title=spec["name"], about=spec["about"] or T.KINDS[kind]["about"],
               place=T.THEMES[spec["theme"]]["title"], weight=float(spec["many"]), limit=int(spec["limit"]),
               w=int(spec["size"][0]), d=int(spec["size"][1]))
    if spec["foes"] is not None:
        out["foes"] = [dict(kind=q["kind"], level=int(q["level"]), boss=bool(q["boss"]), title=q["name"],
                            awake=bool(q["awake"])) for q in spec["foes"]]
    if spec["waves"] is not None:
        out["waves"] = [[int(n), [k for k, many in who.items() for _ in range(int(many))]]
                        for n, who in spec["waves"]]
    return out


def battle(st, k, band, level="normal"):
    """Battle k, with those of the band who are going."""
    spec = st["battles"][k]
    f = field(spec)
    if spec["foes"] is not None:                                # (each to their own cell)
        f.posts = [tuple(q["at"]) for q in spec["foes"]]
    band.places = min(int(spec["most"]), len(f.starts))
    team = band.going() or band.fit()[:band.places]
    if not team:
        raise ValueError("nobody is fit to go")
    return T.Battle(job(spec), [band.unit(h) for h in team], level, field=f)


def par(spec):
    return int(spec["par"]) or PAR.get(spec["kind"], 0)


def stars(b, spec):
    """1 to 3 for a battle won: one for winning, one if nobody fell, one for being quick (or, holding a standard, for
    ending with more than half the band's health)."""
    ours = [u for u in b.units if u.hero]
    if spec["kind"] == "hold":
        well = sum(u.hp for u in ours) * 2 > sum(u.full for u in ours)
    else:
        well = b.round <= par(spec)
    return 1 + all(not u.down for u in ours) + well


def third_star(spec):
    """What the third star is for, in words."""
    return "with more than half your health" if spec["kind"] == "hold" else f"in {par(spec)} rounds"


# --------------------------------------------------------------------------- the band


class Band(T.Warband):
    """The people a game's battles are fought with: a Warband whose heroes are the project's. places: how many can go
    to the next battle; met: the names of those who have joined."""

    def __init__(self, seed=0):
        super().__init__(seed)
        self.heroes, self.picks, self.met, self.places = [], [], [], 4

    most = property(lambda self: self.places)

    @classmethod
    def start(cls, st, k=0):
        """The band as a game begins (or as it would be for battle k)."""
        band = cls(int(st["seed"]))
        band.gold = int(st["gold"])
        band.join(st, k)
        return band

    def join(self, st, k):
        """Takes in whoever joins by battle k: their names."""
        new = []
        for h in st["heroes"]:
            if int(h["joins"]) > k + 1 or h["name"] in self.met:
                continue
            self.met.append(h["name"])
            spec, level = T.CLASSES[h["cls"]], max(1, int(h["level"]))
            q = dict(name=h["name"], cls=h["cls"], level=level, xp=0, skills=list(h["skills"] or spec["starts"]),
                     weapon=0, armour=0, charm=None, hurt=0, kills=0, look=int(h["look"]))
            if not st["grow"]:
                self.teach(q)
            self.heroes.append(q)
            self.picks.append(q["name"])
            new.append(q["name"])
        return new

    def teach(self, h):
        """What somebody of their level would have learned, chosen for them."""
        while self.may_learn(h):
            self.learn(h, next(s for s in T.CLASSES[h["cls"]]["learns"] if s not in h["skills"]))

    def finish(self, b, st, won):
        """What a battle came to, applied (see Warband.settle). won: how many different battles have been won now."""
        self.mortal = st["fallen"] == "gone"
        was = {h["name"]: (h["level"], h["xp"]) for h in self.heroes}
        out = self.settle(b)
        self.stage = won
        out["hurt"] = [h["name"] for h in self.heroes if h["hurt"] and h["name"] in out["hurt"]]
        if st["fallen"] == "back":
            out["hurt"] = []
            for h in self.heroes:
                h["hurt"] = 0
            for h in self.heroes:
                self.pick(h["name"])
        if not st["grow"]:
            out["xp"], out["levels"] = 0, []
            for h in self.heroes:
                h["level"], h["xp"] = was.get(h["name"], (h["level"], h["xp"]))
        return out


def party(st, k):
    """A band as it might be by battle k: those who've joined, up to its level, with something learned."""
    band = Band.start(st, k)
    if not band.heroes:
        band.join(st, 99)
    for h in band.heroes:
        if st["grow"]:
            h["level"] = max(h["level"], int(st["battles"][k]["level"]))
        band.teach(h)
        if st["shop"]:
            h["weapon"] = h["armour"] = min(len(T.WEAPONS) - 1, k // 3)
    return band


def trial(st, k, level="normal", most=30):
    """Battle k with the computer on both sides: dict(won, rounds, fallen, reason)."""
    st = copy.deepcopy(st)
    b = battle(st, k, party(st, k), level)
    bot = T.Bot(b)
    while not b.over and b.round <= most:
        bot.turn()
        while not b.over and b.foe_step():
            pass
        b.pop_events()
    return dict(won=b.won, rounds=b.round, fallen=sum(u.down for u in b.units if u.hero),
                reason=b.reason or "It goes on and on.", stars=stars(b, st["battles"][k]) if b.won else 0)
