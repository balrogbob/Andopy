"""The platformer mode's rules (mode "platformer"), without a window: its levels, and a run through one.

    from andopy_gui.maker import platformer, project
    st = project.platformer_settings(p)              # the game.json's "platformer", defaults filled in
    lv = platformer.level(st["levels"][0])           # a procibattle.platformer.Level, from the seed or by hand
    platformer.check(st["levels"][0])                # "" if the goal can be reached, else what's wrong
    run = platformer.Run(st, 0)
    run.step(1 / 60, move=1, jump=True)              # run.events says what happened; run.over at the end

A level is made from its theme and seed (proven playable), or by hand: "grid" is its rows of tiles (the
characters of procibattle.platformer's module doc) and "things" what stands in it, both filled in from the
seed by bake(). A thing is {"kind", "x", "y"} in tiles, y down: start, goal and checkpoint (feet), coin and gem
(the middle), spring, foe ("type" walker, hopper, flyer, shooter or spiker), platform ("axis" x or y, moving
between "a" and "b", "w" wide, "speed") and decor ("name").
"""

import copy
import hashlib
import json

from andopy_gui.maker.together import number
from procibattle import platformer as P

THEMES = tuple(P.THEMES)
PLACES = {"meadow": "Meadows", "cavern": "Hollows", "castle": "Keep", "frost": "Peaks", "desert": "Dunes"}
FOES = ("walker", "hopper", "flyer", "shooter", "spiker")
TILES = {"#": "Ground", "X": "Block", "B": "Brick", "$": "Bonus", "=": "Ledge", "H": "Ladder", "I": "Ice",
         "^": "Spikes", "w": "Liquid", ".": "Clear"}
INSIDE = ("coin", "heart", "shield")
KINDS = ("start", "goal", "checkpoint", "coin", "gem", "spring", "foe", "platform", "decor")
SAFE = 1.5                                 # seconds a hit makes you safe for
_levels = {}                               # built levels by key (a generated one takes seconds)


def settings(project):
    from andopy_gui.maker.project import platformer_settings
    return platformer_settings(project)


def heroes():
    """The characters there are to play as."""
    from procibattle import registry
    return list(registry.get("characters/fantasy").variants)


# --------------------------------------------------------------------------- levels

def level_key(spec):
    """What a level is made from, as a short string: the same for the same level."""
    keep = {k: spec.get(k) for k in ("theme", "seed", "length", "difficulty", "movers", "enemies", "grid", "things",
                                     "blocks")}
    if spec.get("grid"):
        for k in ("seed", "length", "difficulty", "movers", "enemies"):
            keep.pop(k)
    return hashlib.sha1(json.dumps(keep, sort_keys=True).encode()).hexdigest()[:12]


def foe_model(theme, kind):
    """(asset, variant) of a type of foe in a theme (a theme without archers borrows the castle's)."""
    ours = P.THEMES[theme]["enemies"]
    return ours.get(kind) or P.THEMES["castle"]["enemies"][kind]


def _by_hand(spec):
    rows = spec["grid"]
    if not rows or len({len(r) for r in rows}) != 1:
        raise ValueError("the grid's rows should all be the same length")
    bad = set("".join(rows)) - set(TILES) - {"~", "U"}
    if bad:
        raise ValueError(f"unknown tiles {''.join(sorted(bad))!r}: use {''.join(TILES)}")
    grid = [list(r) for r in rows]
    for r, row in enumerate(grid):                         # liquid: its surface where nothing's above it
        for c, t in enumerate(row):
            if t in "w~":
                row[c] = "w" if r and grid[r - 1][c] in "w~" else "~"
    blocks = {}
    for at, what in (spec.get("blocks") or {}).items():
        c, r = (int(v) for v in at.split(","))
        blocks[(c, r)] = what
    lv = P.Level(spec["theme"], int(spec["seed"]), grid, [], blocks)
    for e in spec["things"]:
        lv.entities.append(_thing(lv, spec, dict(e)))
    for kind in ("start", "goal"):
        if len(lv.find(kind)) != 1:
            raise ValueError(f"a level needs one {kind}, not {len(lv.find(kind))}")
    lv.difficulty = float(spec["difficulty"])
    return lv


def _thing(lv, spec, e):
    """A thing as the level keeps it: a foe gets its model, and the stretch it patrols if it has none."""
    if e.get("kind") not in KINDS + ("enemy",):
        raise ValueError(f"unknown thing {e.get('kind')!r}: use one of {KINDS}")
    if e["kind"] in ("foe", "enemy"):
        if e.get("type") not in FOES:
            raise ValueError(f"unknown foe {e.get('type')!r}: use one of {FOES}")
        e["kind"] = "enemy"
        e["asset"], e["variant"] = foe_model(spec["theme"], e["type"])
        if not e.get("range"):
            e["range"] = _patrol(lv, e)
    if e["kind"] == "decor" and e.get("name") not in P.THEMES[spec["theme"]]["decor"]:
        raise ValueError(f"the {spec['theme']} has no decor {e.get('name')!r}: "
                         f"use one of {P.THEMES[spec['theme']]['decor']}")
    if e["kind"] == "platform":
        e = dict({"axis": "x", "w": 3, "speed": 2.0}, **e)
        if abs(e["b"] - e["a"]) < 1:
            raise ValueError("a platform needs at least a tile to move over")
    return e


def _patrol(lv, e):
    """How far a foe walks each way: up to 6 tiles of flat ground (a flyer: of open air)."""
    c, r = int(e["x"]), int(round(e["y"]))
    ends = []
    for d in (-1, 1):
        k = c
        while abs(k + d - c) <= 6 and not lv.solid(k + d, r - 1) and (
                e["type"] == "flyer" or lv.solid(k + d, r) or lv.tile(k + d, r) == "="):
            k += d
        ends.append(k + 0.5)
    return ends


def level(spec):
    """A fresh Level of a spec (playing one changes its blocks). Raises ValueError for one that can't be made."""
    key = level_key(spec)
    if key not in _levels:
        if spec.get("grid"):
            _levels[key] = _by_hand(spec)
        else:
            _levels[key] = P.generate(spec["theme"], int(spec["seed"]), int(spec["length"]),
                                      float(spec["difficulty"]), bool(spec["movers"]), bool(spec["enemies"]))
        while len(_levels) > 12:
            _levels.pop(next(iter(_levels)))
    made = _levels[key]
    lv = P.Level(made.theme, made.seed, made.grid, copy.deepcopy(made.entities), made.blocks)
    lv.route, lv.difficulty = made.route, made.difficulty
    return lv


def bake(spec):
    """Turns a generated level into one laid out by hand, the same to start with."""
    if spec.get("grid"):
        return
    lv = level(spec)
    spec["grid"] = ["".join("w" if t == "~" else t for t in row) for row in lv.grid]
    spec["things"] = []
    for e in lv.entities:
        e = {k: v for k, v in e.items() if k not in ("asset", "variant")}
        if e["kind"] == "enemy":
            e["kind"] = "foe"
            e.pop("range", None)
        spec["things"].append(e)
    spec["blocks"] = {f"{c},{r}": what for (c, r), what in sorted(lv.blocks.items())}


def blank(spec, width=60, height=P.HEIGHT):
    """Makes a level an empty stretch of ground, with a start and a goal."""
    spec["grid"] = ["." * width] * (height - 4) + ["#" * width] * 4
    y = float(height - 4)
    spec["things"] = [{"kind": "start", "x": 2.5, "y": y}, {"kind": "goal", "x": width - 2.5, "y": y}]
    spec["blocks"] = {}


def resize(spec, width):
    """Makes a level by hand wider (its last column goes on) or narrower."""
    old = len(spec["grid"][0])
    spec["grid"] = [r[:width] + (r[-1] if r[-1] in "#w." else ".") * (width - old) for r in spec["grid"]]
    for e in spec["things"]:
        if e["kind"] == "goal" and (width > old or e["x"] > width - 0.5):
            e["x"] = width - 2.5
        elif e["kind"] == "start":
            e["x"] = min(e["x"], width - 4.5)
    spec["things"] = [e for e in spec["things"] if e["x"] < width
                      and (e["kind"] != "platform" or e["axis"] == "y" or e["b"] < width)]
    spec["blocks"] = {k: v for k, v in spec["blocks"].items() if int(k.split(",")[0]) < width}


def route(spec):
    """The way through a level, [(column, row)] of the places stood on, or None if the goal can't be reached.
    (Takes a second or so. A level needing a well-timed ride counts: platforms are bridges to it.)"""
    lv = level(spec)
    way = lv.route or P.solve(lv)[2]
    return [tuple(n) for n, _ in way] if way else None


def check(spec):
    """What's wrong with a level, or "" (see route)."""
    try:
        return "" if route(spec) else "the goal can't be reached from the start"
    except (ValueError, TypeError, KeyError) as e:
        return str(e)


# --------------------------------------------------------------------------- a run through a level

class Run:
    """A run through one of the game's levels: step(dt, move, jump, climb), then read events ([(what, details)]):
    jump, spring, bump, break, coin, gem, item, heart, shield, blocked, hurt, stomp, shot, splash, die, back,
    checkpoint, won, lost. bot: the planner plays it (it never gets hurt).

    With friends (maker/together.py) share(what, ...) tells everybody what this hero has done, and shared(what, ...,
    mine) is done here with what anybody has, in the same order for all: the coins, the gems, the blocks, the foes, the
    checkpoints and the lives are everybody's. In a race (race) there's only who's home first. home: {id: seconds}."""

    def __init__(self, st, index, bot=False, share=None, race=False, lives=0):
        self.st, self.spec = st, st["levels"][index]
        self.key = level_key(self.spec)
        self.level = lv = level(self.spec)
        self.max_hearts, self.lives = int(st["hearts"]), int(st["lives"])
        self.coins, self.gems = [dict(e) for e in lv.find("coin")], [dict(e) for e in lv.find("gem")]
        for k, e in enumerate(self.coins + self.gems):
            e["id"] = k
        self._all = self.coins + self.gems
        self.checkpoints = [dict(e, reached=False) for e in lv.find("checkpoint")]
        self.foes = [P.Foe(e, seed=i) for i, e in enumerate(lv.find("enemy"))]
        for k, foe in enumerate(self.foes):
            foe.id, foe.died = k, None
        self.items = []                                    # hearts and shields out of bonus blocks
        self.got = {"coins": 0, "gems": 0, "foes": 0}
        self.total = {"coins": len(self.coins) + sum(v == "coin" for v in lv.blocks.values()), "gems": len(self.gems),
                      "foes": len(self.foes)}
        self.score, self.time, self.falls, self._acc = 0, 0.0, 0, 0.0
        self.respawn, self.over, self.events = lv.start, None, []
        self.autoplay = bot
        self.share, self.race, self.home, self.arrived = share, race, {}, False
        self.lives += lives
        self._done, self._blocks = set(), {}
        self.spawn()

    # ---- with friends
    def shared(self, who, what, *args, mine=False):
        """Something somebody has done, for everybody. Raises for nonsense."""
        if self.over:
            return
        if what == "home":
            at = float(number(args[0], 0.0, 36000.0))
            if who not in self.home:
                self.home[who] = at
                self.event("home", who=who, place=len(self.home))
            return
        if self.race:
            return
        if what == "life":
            self.lives -= 1
            if not mine:
                self.event("fell", who=who, lives=self.lives)
            if self.lives <= 0:
                self.over = "lost"
                self.event("lost", why="lives")
            return
        key = (what, *[number(a, 0, 10 ** 6, True) for a in args])
        if key in self._done:
            return
        if what == "coin":
            e = self._all[key[1]]
            self.coins = [x for x in self.coins if x["id"] != key[1]]
            self._coin((e["x"], e["y"]), mine)
        elif what == "gem":
            e = self._all[key[1]]
            self.gems = [x for x in self.gems if x["id"] != key[1]]
            self._gem((e["x"], e["y"]), mine)
        elif what == "stomp":
            foe = next(f for f in self.foes if f.id == key[1])
            if foe.died is None:
                foe.alive, foe.died = False, 0.0
            self.got["foes"] += 1
            self.score += 200
        elif what == "checkpoint":
            cp = self.checkpoints[key[1]]
            if not cp["reached"]:
                self.event("checkpoint", at=(cp["x"], cp["y"]))
            cp["reached"], self.respawn = True, (cp["x"], cp["y"])
        elif what == "block":
            c, r = key[1:]
            if (c, r) not in self._blocks:
                if self.level.grid[r][c] not in "$B":
                    return
                self._bump(c, r)
            if self._blocks.get((c, r)) == "coin":
                self._coin((c + 0.5, r - 0.5), mine)
            self.score += 10
        else:
            return
        self._done.add(key)

    def _tell(self, what, *args):
        """With friends: tells them, and whether there are any to tell."""
        if self.share is None:
            return False
        if not self.race:
            self.share(what, *args)
        return not self.race

    def finish(self):
        """Everybody's home, or has had time enough (the game with friends says when)."""
        if self.over is None:
            self.over = "won"
            self.event("won", stars=self.stars())

    # ---- the hero
    def spawn(self):
        """The hero at the last checkpoint reached (or the start), with every heart."""
        self.body = P.Body(*self.respawn)
        self.hearts, self.shield = self.max_hearts, False
        self.safe, self.hit, self.dying = 1.0, 0.0, 0.0
        self.held = (0, False, 0)
        self.bot = P.Bot(self.level, self.body) if self.autoplay else None

    def event(self, what, **details):
        self.events.append((what, details))

    def hurt(self, by="something"):
        """A knock: the shield takes it, else a heart (the last one is a life)."""
        if self.safe > 0 or self.autoplay or self.dying > 0 or self.over:
            return
        b = self.body
        if self.shield:
            self.shield = False
            self.event("blocked", by=by)
        else:
            self.hearts -= 1
            self.event("hurt", by=by)
            if self.hearts <= 0:
                self.die(by)
                return
        self.safe, self.hit = SAFE, 0.3
        b.vx, b.vy, b.on_ground = -b.facing * 5.0, -9.0, False

    def die(self, by="something"):
        if self.dying > 0 or self.over:
            return
        if self.autoplay:                                  # the planner never means to: that bit again
            self.spawn()
            return
        self.falls += 1
        self.dying, self.body.vy = 1.2, -14.0
        self.event("die", by=by)

    ask = staticmethod(lambda die, live: die())          # the last of it: andopy_gui.prizes.death may be put here

    def _fallen(self):
        self.lives, self.dying, self.over = 0, 0.0, "lost"
        self.event("lost", why="lives")

    def _spared(self):
        self.spawn()
        self.event("back", lives=self.lives)

    # ---- time
    def step(self, dt, move=0, jump=False, climb=0):
        """dt seconds of play, in fixed ticks of the physics."""
        self._acc = min(self._acc + dt, 6 * P.DT)
        while self._acc >= P.DT - 1e-9 and not self.over:
            self._acc -= P.DT
            self._tick(P.DT, move, jump, climb)

    def _tick(self, dt, move, jump, climb):
        lv, b = self.level, self.body
        self.time += dt
        limit = float(self.spec.get("time", 0) or 0)
        if limit and self.time >= limit and not self.autoplay:
            self.over = "lost"
            self.event("lost", why="time")
            return
        if self.arrived:                                   # home before the others
            for foe in self.foes:
                foe.died = None if foe.died is None else foe.died + dt
            return
        if self.dying > 0:
            self.dying -= dt
            b.vy = min(P.PHYS["fall"], b.vy + P.PHYS["gravity"] * dt * 0.6)
            b.y += b.vy * dt
            if self.dying <= 0:
                if self.share is None and self.lives <= 1:
                    self.dying = 1e-3                      # (till it's been said which)
                    self.ask(self._fallen, self._spared)
                    return
                if self.share is None:
                    self.lives -= 1
                else:
                    self._tell("life")
                if self.lives <= 0:
                    self.over = "lost"
                    self.event("lost", why="lives")
                else:
                    self.spawn()
                    self.event("back", lives=self.lives - (self.share is not None))
            return
        self.safe, self.hit = max(0.0, self.safe - dt), max(0.0, self.hit - dt)
        if self.bot is not None:
            move, jump, climb = self.bot.controls()
        self.held = (move, jump, climb)
        for e in b.step(dt, lv, move, jump, climb, lv.platforms(self.time)):
            self._body_event(e)
            if self.dying > 0 or self.body is not b:
                return
        self._pick_up(b)
        self._fight(dt, b)
        if self.dying > 0 or self.body is not b:
            return
        for cp in self.checkpoints:
            if not cp["reached"] and b.x >= cp["x"] - 0.3 and abs(b.y - cp["y"]) < 3:
                cp["reached"], self.respawn = True, (cp["x"], cp["y"])
                self.event("checkpoint", at=self.respawn)
                self._tell("checkpoint", self.checkpoints.index(cp))
        for it in self.items:                              # things out of blocks rise, then hang there
            it["t"] += dt
            it["y"] -= max(0.0, 3.0 - it["t"] * 6) * dt
        gx, gy = lv.goal
        if abs(b.x - gx) < 0.8 and abs(b.y - gy) < 1.2:
            self.score += 500 + max(0, int(300 - self.time)) * 10
            if self.share is not None:
                self.arrived = True
                self.share("home", round(self.time, 3))
                return
            self.over = "won"
            self.event("won", stars=self.stars())

    def _body_event(self, e):
        kind = e[0]
        if kind == "jump":
            self.event("jump")
        elif kind == "spring":
            self.event("spring", thing=e[1])
        elif kind == "hurt":
            self.hurt(e[1])
        elif kind == "dead":
            if e[1] == "liquid":
                self.event("splash", at=(self.body.x, self.body.y))
            self.die(e[1])
        elif kind == "bump":
            got = self._bump(e[1], e[2])
            if got is not None and not self._tell("block", *got[1]):
                self.score += 10
                if got[0] == "coin":
                    self._coin((got[1][0] + 0.5, got[1][1] - 0.5))

    def _bump(self, c, r):
        """A block struck from under: what level.hit_block gives, and what comes out of it."""
        got = self.level.hit_block(c, r)
        if got is None:
            self.event("bump")
            return None
        what, (c, r) = got
        self._blocks[(c, r)] = what
        if what == "break":
            self.event("break", at=(c, r))
        elif what != "coin":
            self.items.append({"kind": what, "x": c + 0.5, "y": r - 0.1, "t": 0.0})
            self.event("bump")
        return got

    def _coin(self, at, mine=True):
        self.got["coins"] += 1
        self.score += 100
        self.event("coin", at=at, mine=mine)

    def _gem(self, at, mine=True):
        self.got["gems"] += 1
        self.score += 1000
        self.event("gem", at=at, mine=mine)

    def _pick_up(self, b):
        cx, cy = b.x, b.y - b.h / 2

        def near(e, dy=1.0):
            return abs(e["x"] - cx) < 0.78 and abs(e["y"] - cy) < dy
        for e in [e for e in self.coins if near(e)]:
            self.coins = [x for x in self.coins if x is not e]
            if not self._tell("coin", e["id"]):
                self._coin((e["x"], e["y"]))
        for e in [e for e in self.gems if near(e)]:
            self.gems = [x for x in self.gems if x is not e]
            if not self._tell("gem", e["id"]):
                self._gem((e["x"], e["y"]))
        for e in [e for e in self.items if near(e, 1.1)]:
            self.items = [x for x in self.items if x is not e]
            if e["kind"] == "heart":
                self.hearts = min(self.max_hearts, self.hearts + 1)
            else:
                self.shield = True
            self.event("item", item=e["kind"], at=(e["x"], e["y"]))

    def _fight(self, dt, b):
        for foe in self.foes:
            if foe.died is not None:
                foe.died += dt
                continue
            before = len(foe.shots)
            foe.step(dt, self.level, b)
            if not foe.alive:                              # it fell
                foe.died = 0.0
                continue
            if len(foe.shots) > before:
                self.event("shot", foe=foe)
            for s in [s for s in foe.shots if abs(s["x"] - b.x) < 0.45 and b.y - b.h < s["y"] < b.y]:
                foe.shots = [x for x in foe.shots if x is not s]
                self.hurt("arrow")
            touch = foe.touch(b)
            if touch == "stomp":
                foe.alive, foe.died = False, 0.0
                if not self._tell("stomp", foe.id):
                    self.got["foes"] += 1
                    self.score += 200
                b.bounce(13.0 if self.held[1] else 9.0)
                self.event("stomp", foe=foe)
            elif touch == "hurt":
                self.hurt(foe.type)
            if self.dying > 0:
                return

    def stars(self):
        """1 to 3 for reaching the goal: one more for every gem, one more for most of the coins."""
        if self.over != "won":
            return 0
        return 1 + (self.got["gems"] >= self.total["gems"]) + (self.got["coins"] >= 0.7 * self.total["coins"])

    # ---- saved games
    def state(self):
        """The run as plain data (it carries on from the last checkpoint)."""
        lv = self.level
        return {"key": self.key, "respawn": list(self.respawn), "lives": self.lives, "hearts": self.hearts,
                "shield": self.shield, "score": self.score, "time": self.time, "falls": self.falls,
                "got": dict(self.got), "left": [e["id"] for e in self.coins + self.gems],
                "foes": [f.id for f in self.foes if f.died is None],
                "reached": [bool(c["reached"]) for c in self.checkpoints],
                "grid": ["".join(r) for r in lv.grid], "blocks": [[c, r, v] for (c, r), v in lv.blocks.items()]}

    def load(self, d):
        """Carries on from state(); False if the level has been changed since."""
        if d.get("key") != self.key:
            return False
        lv, left, foes = self.level, set(d["left"]), set(d["foes"])
        self.respawn = tuple(d["respawn"])
        self.lives, self.score, self.time, self.falls = d["lives"], d["score"], d["time"], d["falls"]
        self.got = dict(d["got"])
        self.coins, self.gems = ([e for e in es if e["id"] in left] for es in (self.coins, self.gems))
        self.foes = [f for f in self.foes if f.id in foes]
        for cp, on in zip(self.checkpoints, d["reached"]):
            cp["reached"] = on
        lv.grid = [list(r) for r in d["grid"]]
        lv.blocks = {(c, r): v for c, r, v in d["blocks"]}
        self.spawn()
        self.hearts, self.shield = d["hearts"], d["shield"]
        return True


def name_for(theme, seed):
    """A name for a level: "Osmere Meadows"."""
    from procibattle.names import Names
    return f"{Names(int(seed), 'flowing').word().capitalize()} {PLACES[theme]}"


