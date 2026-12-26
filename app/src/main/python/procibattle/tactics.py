"""Turn-based tactics on a grid: small battles on ground with real height, for a warband that grows from one to the
next. The rules only, with nothing drawn: a game shows the events it returns. Standard library only.

    from procibattle import tactics
    band = tactics.Warband(seed=3)                  # who's with you, what they know and wear, and the road ahead
    job = band.offers()[0]                          # a mission: kind, theme, level, seed
    b = band.battle(job)                            # a Battle, with the band's picks on the field
    u = b.heroes()[0]
    b.reach(u)                                      # {cell: steps}: where it can walk this turn
    b.move(u, cell)                                 # and b.undo(u) takes it back, if nothing came of it
    b.targets(u, "strike")                          # the cells a skill can be used on from here
    b.preview(u, "strike", cell)                    # exactly what it would do: a list of Effects
    b.use(u, "strike", cell)
    b.end_turn()                                    # then b.foe_step() until it returns False
    for e in b.pop_events(): ...                    # what happened, in order, to show
    band.settle(b)                                  # gold, experience, wounds; and on to the next stage

Nothing is rolled in a fight: what preview() says is what use() does. What decides a blow is where it comes from:
from behind is half as much again and can't be answered, from the side a fifth more, and each step of height is a
tenth, either way. A blow hand to hand is answered at half strength by whoever's still standing. Something solid or
leafy in front of you halves arrows and spells. Skills rest for some rounds after use.

The ground takes part. Fire lights grass, spreads through brush and trees and sets barrels off; cold freezes water
into ice you can walk on, for a while; lightning runs through everybody standing in the same water; a shove sends
people off ledges, into water, into walls and into each other. A unit on watch shoots the first foe that moves in
range of it.

Missions (KINDS): rout everybody, hold a standard for some rounds, rescue captives, seize a seat, wreck engines, hunt
a captain. Grounds (THEMES): meadow, wood, fell, marsh, crypt, made from a seed and checked so that everything that
matters can be reached. Two bands can fight each other, too: Battle(mission, company(...), field=Field.even(theme,
seed), rivals=company(...)), each ending its own turns. Bot(battle) plays the band's side too, for tests, demos and
"take this turn for me".
"""

import math
import random
from collections import deque

CELL, STEP = 1.6, 0.5                                           # a cell's width and a step's height, in metres
DIRS = ((0, 1), (1, 0), (0, -1), (-1, 0))                       # facing: 0 is away from you (+z), 1 is +x
JUMP, DROP = 2, 4                                               # steps up and down that people can walk
EYE = 3                                                         # how high eyes are, in steps

# what the ground is made of: steps it costs, and whether it's wet, can catch fire, or can't be stood on
GROUND = {
    "grass": dict(title="Grass", cost=1, burns=True), "dirt": dict(title="Bare earth", cost=1),
    "stone": dict(title="Stone", cost=1), "sand": dict(title="Sand", cost=1), "snow": dict(title="Snow", cost=1),
    "mud": dict(title="Mud", cost=2), "shallow": dict(title="Shallow water", cost=2, wet=True),
    "deep": dict(title="Deep water", cost=2, wet=True, bars=True), "ice": dict(title="Ice", cost=1),
    "bridge": dict(title="Bridge", cost=1)}
# what stands on it: whether it bars the way, hides what's behind, only covers it, burns, and what it takes to break
THINGS = {
    "tree": dict(title="Tree", bars=True, high=True, burns=True), "rock": dict(title="Rock", bars=True, cover=True),
    "crag": dict(title="Crag", bars=True, high=True), "wall": dict(title="Wall", bars=True, high=True),
    "brush": dict(title="Brush", cost=1, cover=True, burns=True),
    "crate": dict(title="Crate", bars=True, cover=True, burns=True, hp=10),
    "barrel": dict(title="Oil barrel", bars=True, cover=True, burns=True, hp=1, bursts=True),
    "chest": dict(title="Chest", bars=True, cover=True, opens=True),
    "cage": dict(title="Cage", bars=True, cover=True, opens=True),
    "engine": dict(title="Siege engine", bars=True, cover=True, hp=30, target=True)}


def _skill(title, about, lo=1, hi=1, power=0.0, cool=0, **kw):
    return dict(dict(title=title, about=about, lo=lo, hi=hi, power=power, cool=cool, shape="one", kind="blow", on="foe",
                     push=0, status=None, element=None), **kw)


# kind: blow (hand to hand), shot, spell, or aid; shape: one, burst (the cell and those beside it), arc (the cell and
# either side), line (from you, as far as it reaches), round (everybody within `hi`), self, cell (an empty one)
SKILLS = {
    "strike": _skill("Strike", "A plain blow, hand to hand.", power=1.0),
    "bash": _skill("Shield bash", "Shoves them two cells back. Mind what's behind them.", power=0.7, cool=2, push=2),
    "guard": _skill("Stand fast", "Tougher until your next turn but one, and answers blows in full.", 0, 0, cool=2,
                    shape="self", kind="aid", on="self", status=("guard", 2)),
    "challenge": _skill("Challenge", "Every foe within three cells has to come for you.", 0, 3, cool=3, shape="round",
                        kind="aid", status=("goaded", 1)),
    "cleave": _skill("Cleave", "One swing through three cells side by side.", power=0.85, cool=1, shape="arc"),
    "leap": _skill("Leap", "Jumps to a cell and comes down on everybody beside it.", 2, 4, power=0.7, cool=3,
                   shape="cell", lands=True),
    "rage": _skill("Rage", "Hits half as hard again, and feels it more, for two turns.", 0, 0, cool=4, shape="self",
                   kind="aid", on="self", status=("rage", 2), free=True),
    "hurl": _skill("Hurl", "Throws somebody three cells.", power=0.4, cool=2, push=3),
    "shoot": _skill("Shoot", "An arrow. It flies further from high ground.", 2, 5, power=0.9, kind="shot"),
    "aimed": _skill("Aimed shot", "One careful arrow, from a long way off.", 2, 7, power=1.5, cool=2, kind="shot"),
    "pin": _skill("Pinning shot", "Through the boot: they can hardly walk for two turns.", 2, 5, power=0.7, cool=2,
                  kind="shot", status=("slow", 2)),
    "volley": _skill("Volley", "Arrows from above on five cells. Nothing hides you from it.", 3, 6, power=0.7, cool=3,
                     kind="shot", shape="burst", lobs=True),
    "watch": _skill("Keep watch", "Shoots the first foe that moves where you can see it.", 0, 0, cool=1, shape="self",
                    kind="aid", on="self", status=("watch", 1)),
    "spark": _skill("Spark", "A small bolt that never tires.", 1, 4, power=0.8, kind="spell", element="shock"),
    "firebolt": _skill("Firebolt", "Burns them, and lights whatever will burn.", 1, 5, power=1.0, cool=1, kind="spell",
                       element="fire", status=("burning", 2)),
    "frost": _skill("Frost", "Five cells of cold: slows people, and freezes water to walk on.", 1, 5, power=0.6,
                    cool=2, kind="spell", shape="burst", element="cold", status=("slow", 1), lobs=True),
    "shock": _skill("Lightning", "Runs on through everybody in the same water.", 1, 5, power=1.3, cool=3, kind="spell",
                    element="shock", spreads=True),
    "gust": _skill("Gust", "Blows a whole line of people three cells back.", 1, 3, power=0.3, cool=2, kind="spell",
                   shape="line", push=3),
    "blink": _skill("Blink", "There, and then not there.", 2, 6, cool=3, kind="aid", shape="cell", free=True),
    "heal": _skill("Heal", "Closes wounds, up to three cells off.", 0, 3, power=1.5, cool=1, kind="aid", on="ally",
                   mends=True),
    "ward": _skill("Ward", "A bubble that soaks up blows until it bursts.", 0, 3, power=1.3, cool=3, kind="aid",
                   on="ally", wards=True),
    "smite": _skill("Smite", "Holy light. The dead can't bear it.", 1, 4, power=0.9, cool=1, kind="spell",
                    element="holy"),
    "mend": _skill("Mend all", "Heals everybody of yours within two cells.", 0, 2, power=0.9, cool=3, kind="aid",
                   on="ally", shape="round", mends=True),
    "knife": _skill("Throw a knife", "Hardly a weapon. Hardly expected, either.", 1, 4, power=0.7, cool=1,
                    kind="shot"),
    "venom": _skill("Venom", "A shallow cut that goes on hurting.", power=0.7, cool=2, status=("poison", 3)),
    "dash": _skill("Dash", "Walk again this turn.", 0, 0, cool=3, shape="self", kind="aid", on="self", again=True,
                   free=True),
    "smoke": _skill("Smoke", "You and those beside you can't be aimed at from afar.", 0, 1, cool=3, shape="round",
                    kind="aid", on="ally", status=("hidden", 1)),
    "rally": _skill("Rally", "An ally who's done for the turn isn't.", 1, 3, cool=3, kind="aid", on="ally",
                    rouses=True),
    "song": _skill("Marching song", "Everybody of yours within three cells hits harder for two turns.", 0, 3, cool=3,
                   shape="round", kind="aid", on="ally", status=("song", 2)),
    "jeer": _skill("Jeer", "Words that hurt, and slow their feet.", 1, 4, power=0.6, cool=1, kind="spell",
                   status=("slow", 1)),
    # the other side's own
    "bite": _skill("Bite", "Teeth.", power=1.0),
    "web": _skill("Web", "Sticky, and across the yard.", 1, 4, power=0.4, cool=2, kind="shot", status=("slow", 2)),
    "slam": _skill("Slam", "Everybody beside it, all at once.", 0, 1, power=0.8, cool=2, shape="round", kind="blow",
                   push=1),
    "breath": _skill("Fire breath", "A line of flame, three cells long.", 1, 3, power=0.9, cool=2, kind="spell",
                     shape="line", element="fire", status=("burning", 2)),
    "hex": _skill("Hex", "Cold fingers, from a distance.", 1, 4, power=0.9, kind="spell", element="cold"),
    "spit": _skill("Acid", "It burns, and goes on burning.", 1, 3, power=0.7, cool=1, kind="shot",
                   status=("poison", 2)),
    "open": _skill("Open", "Whatever's beside you: a chest, or a cage.", kind="aid", on="thing", opens=True)}
STATUS = dict(guard="Standing fast", goaded="Goaded", rage="Raging", slow="Slowed", watch="On watch",
              burning="Burning", poison="Poisoned", hidden="Hidden", song="Heartened", stun="Stunned")
BAD = ("goaded", "slow", "burning", "poison", "stun")
BURN, VENOM, BLAZE = 4, 3, 5                                    # what a turn of each does to you


def _class(title, about, hp, atk, dfn, res, move, starts, learns, **kw):
    return dict(title=title, about=about, hp=hp, atk=atk, dfn=dfn, res=res, move=move, starts=starts,
                learns=learns, **kw)


CLASSES = {
    "knight": _class("Knight", "Stands in the gap, and moves other people out of it.", 36, 11, 5, 2, 4,
                     ["strike", "bash"], ["guard", "challenge", "cleave"]),
    "barbarian": _class("Barbarian", "In the middle of them, and glad to be.", 38, 13, 2, 1, 5,
                        ["strike", "cleave"], ["leap", "rage", "hurl"]),
    "archer": _class("Archer", "Wants a hill, and a clear view from it.", 25, 11, 2, 2, 5,
                     ["shoot", "pin"], ["aimed", "watch", "volley"]),
    "rogue": _class("Rogue", "Twice as bad when you don't see it coming.", 26, 11, 2, 2, 6,
                    ["strike", "knife"], ["dash", "venom", "smoke"], sly=True),
    "mage": _class("Mage", "Fire, ice and weather. Keep out of the water.", 22, 12, 1, 5, 4,
                   ["spark", "firebolt"], ["frost", "shock", "gust", "blink"]),
    "cleric": _class("Cleric", "Everybody's favourite, in the end.", 28, 9, 3, 5, 4,
                     ["strike", "heal"], ["smite", "ward", "mend"]),
    "bard": _class("Bard", "Makes the rest of them better, and knows it.", 25, 9, 2, 4, 5,
                   ["jeer", "rally"], ["song", "heal", "smoke"])}
FOLK = _class("Captive", "Glad to see you.", 20, 5, 1, 1, 4, [], [])
TAKEN = 3                                                       # skills learned on top of the first two


def _foe(title, asset, hp, atk, dfn, res, move, skills, worth, **kw):
    return dict(title=title, asset=asset, hp=hp, atk=atk, dfn=dfn, res=res, move=move, skills=skills, worth=worth, **kw)


FOES = {
    "goblin": _foe("Goblin", ("creatures/humanoid", "goblin"), 16, 9, 1, 1, 5, ["strike"], 2),
    "goblin_archer": _foe("Goblin archer", ("creatures/humanoid", "goblin_archer"), 14, 9, 0, 1, 4, ["shoot"], 3),
    "wolf": _foe("Wolf", ("creatures/beast", "wolf"), 17, 9, 0, 0, 6, ["bite"], 2),
    "orc": _foe("Orc", ("creatures/humanoid", "orc"), 28, 11, 3, 1, 4, ["strike", "cleave"], 4),
    "brute": _foe("Orc brute", ("creatures/humanoid", "orc_brute"), 40, 13, 3, 0, 3, ["strike", "hurl"], 6),
    "ogre": _foe("Ogre", ("creatures/humanoid", "ogre"), 58, 15, 3, 1, 3, ["strike", "slam"], 9, heavy=True),
    "troll": _foe("Troll", ("creatures/humanoid", "troll"), 50, 13, 2, 1, 4, ["strike", "cleave"], 8, heavy=True,
                  knits=5),
    "outlaw": _foe("Outlaw", ("characters/fantasy", "rogue"), 22, 10, 2, 1, 5, ["strike", "knife"], 3, sly=True),
    "bowman": _foe("Bowman", ("characters/fantasy", "archer"), 20, 10, 1, 1, 4, ["shoot", "aimed"], 4),
    "sergeant": _foe("Sergeant", ("characters/fantasy", "guard"), 34, 11, 5, 2, 4, ["strike", "bash"], 5),
    "hedge_mage": _foe("Hedge mage", ("characters/fantasy", "mage"), 20, 11, 1, 4, 4, ["spark", "firebolt", "gust"], 5),
    "raider": _foe("Raider", ("characters/fantasy", "barbarian"), 34, 13, 1, 1, 5, ["strike", "leap"], 6),
    "skeleton": _foe("Skeleton", ("creatures/undead", "skeleton_warrior"), 22, 10, 3, 1, 4, ["strike"], 3, dead=True),
    "bone_archer": _foe("Bone archer", ("creatures/undead", "skeleton_archer"), 17, 10, 1, 1, 4, ["shoot", "pin"], 4,
                        dead=True),
    "zombie": _foe("Zombie", ("creatures/undead", "zombie"), 34, 10, 1, 0, 3, ["bite"], 3, dead=True),
    "ghost": _foe("Ghost", ("creatures/undead", "ghost"), 24, 11, 4, 3, 5, ["hex"], 5, dead=True, floats=True),
    "spider": _foe("Giant spider", ("creatures/bug", "giant_spider"), 24, 10, 1, 1, 5, ["bite", "web"], 4),
    "bat": _foe("Giant bat", ("creatures/flyer", "giant_bat"), 14, 9, 0, 1, 7, ["bite"], 2, floats=True),
    "ooze": _foe("Ooze", ("creatures/slime", "ooze"), 32, 9, 4, 0, 3, ["spit"], 4),
    "golem": _foe("Golem", ("creatures/golem", "stone"), 54, 14, 7, 0, 3, ["strike", "slam"], 9, heavy=True),
    "drake": _foe("Drake", ("creatures/beast", "drake"), 70, 14, 4, 3, 5, ["bite", "breath", "slam"], 12, heavy=True,
                  floats=True)}
GANGS = {"goblins": ["goblin", "goblin", "goblin_archer", "wolf", "orc", "brute", "ogre"],
         "outlaws": ["outlaw", "outlaw", "bowman", "sergeant", "hedge_mage", "raider"],
         "dead": ["skeleton", "skeleton", "bone_archer", "zombie", "ghost", "golem"],
         "wild": ["wolf", "wolf", "bat", "spider", "ooze", "troll"]}
CAPTAINS = {"goblins": ("ogre", "Grubnose the Loud"), "outlaws": ("raider", "Red Marl"),
            "dead": ("golem", "The Unquiet Warden"), "wild": ("troll", "Old Mossback")}
THEMES = {
    "meadow": dict(title="Harrow Meadows", gangs=("goblins", "outlaws"), ground="grass", bare="dirt", rise=3, trees=.05,
                   brush=.06, rocks=.03, river=0.7),
    "wood": dict(title="Tanglewood", gangs=("wild", "outlaws", "goblins"), ground="grass", bare="dirt", rise=3,
                 trees=.13, brush=.10, rocks=.03, river=0.3),
    "fell": dict(title="Whitefell", gangs=("wild", "goblins"), ground="snow", bare="stone", rise=6, trees=.05,
                 brush=0.0, rocks=.06, river=0.5),
    "marsh": dict(title="Lowmire", gangs=("wild", "dead", "goblins"), ground="grass", bare="mud", rise=2, trees=.05,
                  brush=.10, rocks=.01, river=0.0, pools=True),
    "crypt": dict(title="The Undercroft", gangs=("dead", "outlaws"), ground="stone", bare="dirt", rise=0, trees=0.0,
                  brush=0.0, rocks=.02, river=0.0, halls=True)}
KINDS = {
    "rout": dict(title="Rout", about="Drive every one of them from the field."),
    "hold": dict(title="Hold the standard", about="Keep them off the standard until help comes."),
    "rescue": dict(title="Rescue", about="Open the cages, and bring everybody back to where you came in."),
    "seize": dict(title="Seize the seat", about="Fight your way through, and end a turn on their captain's seat."),
    "wreck": dict(title="Wreck the engines", about="Break their siege engines. More of them are coming."),
    "hunt": dict(title="Hunt", about="Bring down the captain. The rest will run.")}


def turned(a, b):
    """The way from one cell to another, as a facing."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) > abs(dy):
        return 1 if dx > 0 else 3
    return 0 if dy >= 0 else 2


def apart(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


# --------------------------------------------------------------------------- the ground


class Field:
    """A battlefield: w x d cells with a height in steps and a ground each, things on them ({cell: dict with
    "kind", "variant", "hp"}), fire ({cell: rounds left}) and ice over water ({cell: rounds left}). starts, posts
    (where the others stand), exits, and marks: the cells a mission is about. Made from a theme, a mission kind and
    a seed, or from rows of text with Field.parse."""

    def __init__(self, theme="meadow", kind="rout", seed=0, w=14, d=16):
        if theme not in THEMES:
            raise ValueError(f"unknown theme {theme!r}: use one of {sorted(THEMES)}")
        if kind not in KINDS:
            raise ValueError(f"unknown mission kind {kind!r}: use one of {sorted(KINDS)}")
        self.theme, self.kind, self.seed = theme, kind, seed
        for k in range(200):
            self.w, self.d = w, d
            self.height = [[0] * w for _ in range(d)]
            self.ground = [[THEMES[theme]["ground"]] * w for _ in range(d)]
            self.things, self.fire, self.ice = {}, {}, {}
            self.starts, self.posts, self.exits, self.marks, self._homes = [], [], [], [], None
            if self._make(random.Random(f"{theme}:{kind}:{seed}:{k}")):
                return
        raise RuntimeError("no ground could be made")           # (never seen: tests try hundreds)

    @classmethod
    def even(cls, theme="meadow", seed=0, w=14, d=16):
        """A field that's as good from either end, for two bands to fight over: the far half is the near half turned
        about, and posts are where the second band begins."""
        turn = lambda c: (w - 1 - c[0], d - 1 - c[1])           # noqa: E731
        for k in range(200):
            f = cls(theme, "rout", f"{seed}:{k}", w, d)
            f.things = {c: t for c, t in f.things.items() if c[1] < d // 2 and t["kind"] != "chest"}
            for c in f._cells():
                if c[1] >= (d + 1) // 2:
                    x, y = turn(c)
                    f.height[c[1]][c[0]], f.ground[c[1]][c[0]] = f.height[y][x], f.ground[y][x]
            f.things.update({turn(c): dict(t, turn=(t["turn"] + 2) % 4) for c, t in f.things.items()})
            f.posts, f.exits, f.seed, f._homes = [turn(c) for c in f.starts], list(f.starts), seed, None
            where = f.spread(f.starts[0])
            stand = [c for c in f._cells() if not f.bars(c)]
            if all(c in where for c in f.starts + f.posts) and all(c in where and f._back(c) for c in stand):
                return f
        raise RuntimeError("no ground could be made")           # (never seen: tests try hundreds)

    # -- asking about it

    def inside(self, c):
        return 0 <= c[0] < self.w and 0 <= c[1] < self.d

    def h(self, c):
        return self.height[c[1]][c[0]]

    def on(self, c):
        """The ground at a cell, as it is now (water under ice is ice)."""
        return "ice" if c in self.ice else self.ground[c[1]][c[0]]

    def wet(self, c):
        return bool(GROUND[self.on(c)].get("wet"))

    def bars(self, c, floats=False):
        t = self.things.get(c)
        if t is not None and THINGS[t["kind"]].get("bars"):
            return True
        return not floats and bool(GROUND[self.on(c)].get("bars"))

    def cost(self, c, floats=False):
        if floats:
            return 1
        t = self.things.get(c)
        return GROUND[self.on(c)]["cost"] + (THINGS[t["kind"]].get("cost", 0) if t else 0)

    def burns(self, c):
        t = self.things.get(c)
        return bool(t and THINGS[t["kind"]].get("burns")) or (
            self.on(c) == "grass" and (t is None or not THINGS[t["kind"]].get("bars")))

    def beside(self, c):
        for dx, dy in DIRS:
            q = c[0] + dx, c[1] + dy
            if self.inside(q):
                yield q

    def at(self, c):
        """The middle of a cell's top, in metres, the field's middle being the origin: (x, y, z)."""
        return ((c[0] - (self.w - 1) / 2) * CELL, self.h(c) * STEP, (c[1] - (self.d - 1) / 2) * CELL)

    def sees(self, a, b):
        """How well b can be shot at from a: 1 in the open, 0.5 with cover right in front of it, 0 if it's hidden."""
        n = max(abs(b[0] - a[0]), abs(b[1] - a[1])) * 2
        ya, yb = self.h(a) + EYE, self.h(b) + EYE - 1
        cover, last = 1.0, {a, b}
        for k in range(1, n):
            t = k / n
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            c = int(math.floor(x + 0.5 + 1e-9)), int(math.floor(y + 0.5 + 1e-9))
            if c in last or not self.inside(c):
                continue
            line = ya + (yb - ya) * t
            t_ = self.things.get(c)
            spec = THINGS[t_["kind"]] if t_ else {}
            top = self.h(c) + (7 if spec.get("high") else 0)
            if top > line:
                return 0.0
            if apart(c, b) == 1 and apart(c, a) > 1 and (spec.get("cover") and self.h(c) >= self.h(b)
                                                         or self.h(c) + 0.5 > self.h(b) + 1) and self.h(c) + 3 > line:
                cover = 0.5
        return cover

    def spread(self, start, floats=False, heavy=False, shut=(), limit=1e9):
        """{cell: (cost, the cell before)} walking from start, not through what's in shut."""
        out, todo = {start: (0, None)}, {0: [start]}
        n = 0
        while todo:
            for a in todo.pop(n, ()):
                if out[a][0] != n:
                    continue
                for b in self.beside(a):
                    if b in shut or self.bars(b, floats):
                        continue
                    up = self.h(b) - self.h(a)
                    if not floats and (up > JUMP or -up > DROP):
                        continue
                    cost = n + self.cost(b, floats)
                    if cost <= limit and (b not in out or cost < out[b][0]):
                        out[b] = cost, a
                        todo.setdefault(cost, []).append(b)
            n += 1
            if n > 4000:
                break
        return out

    # -- making one

    def _make(self, rng):
        w, d, look = self.w, self.d, THEMES[self.theme]
        hills = [(rng.uniform(0, w), rng.uniform(d * 0.25, d * 0.85), rng.uniform(2.0, 4.5),
                  rng.uniform(0.45, 1.0) * look["rise"]) for _ in range(4)] if look["rise"] else []
        bare = [(rng.uniform(0, w), rng.uniform(0, d), rng.uniform(1.2, 2.6)) for _ in range(4)]
        for y in range(d):
            for x in range(w):
                v = sum(t * max(0.0, 1 - math.hypot(x - hx, y - hy) / r) * 1.4 for hx, hy, r, t in hills)
                self.height[y][x] = max(0, min(look["rise"] + 1, int(round(v))))
                if any(math.hypot(x - bx, y - by) < r for bx, by, r in bare):
                    self.ground[y][x] = look["bare"]
        if rng.random() < look["river"]:
            self._river(rng)
        if look.get("pools"):
            for _ in range(rng.randint(3, 5)):
                px, py, r = rng.uniform(0, w), rng.uniform(3, d - 3), rng.uniform(1.2, 2.6)
                for c in self._cells():
                    q = math.hypot(c[0] - px, c[1] - py)
                    if q < r and self.h(c) == 0:
                        self.ground[c[1]][c[0]] = "deep" if q < r - 1.3 else "shallow"
        if look.get("halls"):
            self._halls(rng)
        # who begins where
        mid = rng.randint(4, w - 5)
        self.starts = [(x, y) for y in (0, 1) for x in range(mid - 2, mid + 3)][:9]
        self._level(self.starts)
        self.exits = list(self.starts)
        far = (rng.randint(3, w - 4), d - 3)
        if self.kind == "hold":
            far = (mid, rng.randint(4, 5))
            self.starts = [(far[0] + i, far[1] + j) for j in (-1, 0, 1) for i in (-2, -1, 0, 1, 2) if (i, j) != (0, 0)
                           and abs(i) + abs(j) < 4][:9]
            self._level(self.starts + [far])
            self.marks = [far]
        elif self.kind == "seize":
            self._level([far] + list(self.beside(far)), self.h(far) + (1 if look["rise"] else 0))
            self.marks = [far]
        self.posts = self._posts(rng, far)
        if self.kind in ("rescue", "wreck"):
            many = 2 if self.kind == "rescue" else 3
            spots = [c for c in self._cells() if c[1] > d * 0.45 and 0 < c[0] < w - 1 and c[1] < d - 1
                     and not GROUND[self.on(c)].get("wet") and c not in self.posts]
            rng.shuffle(spots)
            for c in spots:
                if len(self.marks) < many and all(apart(c, q) > 4 for q in self.marks):
                    self.marks.append(c)
            if len(self.marks) < many:
                return False
            for c in self.marks:
                self.things[c] = self._thing("cage" if self.kind == "rescue" else "engine", rng)
                self.ground[c[1]][c[0]] = look["bare"]
        self._scatter(rng, look)
        keep_clear = set(self.starts) | set(self.posts) | set(self.marks) | set(self.exits)
        # can it be fought over?
        where, shut = self.spread(self.starts[0]), []
        for c in self._cells():                                 # nowhere to be stuck: what can't be left is filled in
            if not self.bars(c) and (c not in where or not self._back(c)):
                shut.append(c)
        if len(shut) > 9 or any(c in keep_clear for c in shut):
            return False
        for c in shut:
            self.things[c] = self._thing("crag" if look["rise"] else "wall", rng)
        want = self.starts + self.posts + ([self.marks[0]] if self.kind in ("hold", "seize") else [])
        if any(c not in where for c in want) or len(where) < w * d * 0.55:
            return False
        return all(any(q in where for q in self.beside(c)) for c, t in self.things.items()
                   if t["kind"] in ("cage", "engine", "chest"))

    def _back(self, c):
        """Whether somebody at a cell can walk to where the band came in."""
        if not self._homes:                                     # (walked once, backwards)
            todo = deque([self.starts[0]])
            self._homes = {self.starts[0]}
            while todo:
                a = todo.popleft()
                for b in self.beside(a):
                    up = self.h(a) - self.h(b)
                    if b not in self._homes and not self.bars(b) and up <= JUMP and -up <= DROP:
                        self._homes.add(b)
                        todo.append(b)
        return c in self._homes

    def _cells(self):
        return [(x, y) for y in range(self.d) for x in range(self.w)]

    def _level(self, cells, h=None):
        """Makes some cells one height, dry and clear."""
        cells = [c for c in cells if self.inside(c)]
        h = sorted(self.h(c) for c in cells)[len(cells) // 2] if h is None else h
        for c in cells:
            self.height[c[1]][c[0]] = h
            if self.ground[c[1]][c[0]] in ("deep", "shallow"):
                self.ground[c[1]][c[0]] = THEMES[self.theme]["bare"]
            self.things.pop(c, None)

    def _river(self, rng):
        w, y = self.w, self.d * rng.uniform(0.38, 0.58)
        lean, bend, phase = rng.uniform(-0.15, 0.15), rng.uniform(0.5, 1.4), rng.uniform(0, 6)
        bridge, ford = rng.sample(range(1, w - 1), 2)
        for x in range(w):
            mid = y + lean * (x - w / 2) + bend * math.sin(x * 0.55 + phase)
            for j in (0, 1):
                c = x, int(mid) + j
                if not self.inside(c):
                    continue
                self.height[c[1]][x] = 0
                self.ground[c[1]][x] = "bridge" if x == bridge else "shallow" if abs(x - ford) < 2 else "deep"
            for j in (-1, 2):                                   # low banks, so that it can be got at
                c = x, int(mid) + j
                if self.inside(c):
                    self.height[c[1]][x] = min(self.h(c), 1)

    def _halls(self, rng):
        """Rooms: walls with gaps across the field, a raised end, dark water."""
        w, d = self.w, self.d
        for y in (rng.randint(4, 6), rng.randint(9, 11)):
            gaps = rng.sample(range(1, w - 1), 3)
            for x in range(w):
                if min(abs(x - q) for q in gaps) > 0 and rng.random() < 0.88:
                    self.things[x, y] = self._thing("wall", rng)
        for x in (rng.randint(3, 5), rng.randint(8, 10)):
            for y in range(rng.randint(5, 7), rng.randint(8, 11)):
                if (x, y) not in self.things and rng.random() < 0.55:
                    self.things[x, y] = self._thing("crag", rng)
        for c in self._cells():
            if c[1] >= d - 4:
                self.height[c[1]][c[0]] = 1 if c[1] == d - 4 else 2
        px, py = rng.randint(2, w - 3), rng.randint(6, 9)
        for c in self._cells():
            if max(abs(c[0] - px), abs(c[1] - py)) < 2 and c not in self.things:
                self.ground[c[1]][c[0]] = "deep" if c == (px, py) else "shallow"

    def _posts(self, rng, far):
        """Cells for the others: a few near what they're guarding, the rest about the far half."""
        near = (self.marks[0] if self.kind == "seize" else far) if self.kind != "hold" else (self.w // 2, self.d - 2)
        spots = [c for c in self._cells() if c[1] >= self.d * 0.55 and not self.bars(c) and c not in self.marks
                 and not self.wet(c)]
        spots.sort(key=lambda c: apart(c, near) + rng.uniform(0, 5))
        out = []
        for c in spots:
            if len(out) < 14 and all(apart(c, q) > 1 for q in out):
                out.append(c)
        return out

    @staticmethod
    def _thing(kind, rng):
        return dict(kind=kind, variant=rng.randrange(6), hp=THINGS[kind].get("hp", 0), turn=rng.randrange(4))

    def _scatter(self, rng, look):
        keep = set(self.starts) | set(self.posts) | set(self.marks) | set(self.exits)
        for c in list(keep):
            if c in self.marks:
                keep.update(self.beside(c))
        for c in self._cells():
            if c in keep or c in self.things or self.ground[c[1]][c[0]] in ("deep", "shallow", "bridge"):
                continue
            r = rng.random()
            for kind, share in (("tree", look["trees"]), ("brush", look["brush"]), ("rock", look["rocks"] * 0.6),
                                ("crag", look["rocks"] * 0.4), ("crate", 0.018), ("barrel", 0.018)):
                if r < share:
                    self.things[c] = self._thing(kind, rng)
                    break
                r -= share
        spots = [c for c in self._cells() if c not in keep and c not in self.things and c[1] > 4 and not self.wet(c)]
        for c in rng.sample(spots, min(2, len(spots))):
            self.things[c] = self._thing("chest", rng)

    # -- as text, and saved

    LETTERS = {".": "grass", ",": "dirt", "_": "stone", "s": "sand", "*": "snow", "m": "mud", "~": "shallow",
               "w": "deep", "=": "bridge", "i": "ice"}
    MARKS = {"T": "tree", "R": "rock", "C": "crag", "#": "wall", "b": "brush", "c": "crate", "o": "barrel",
             "$": "chest", "K": "cage", "E": "engine"}

    @classmethod
    def parse(cls, rows, heights=None, theme="meadow", kind="rout"):
        """A field from rows of text, the furthest row first (LETTERS for ground, MARKS for things on the theme's
        ground, @ where the band starts, x where the others stand, ! the cell the mission is about), and rows of
        digits for the heights."""
        f = cls.__new__(cls)
        rows = list(reversed([r for r in rows if r]))
        f.theme, f.kind, f.seed, f.w, f.d = theme, kind, 0, len(rows[0]), len(rows)
        if any(len(r) != f.w for r in rows):
            raise ValueError("every row of a field has to be as long as the first")
        high = list(reversed([r for r in heights if r])) if heights else ["0" * f.w] * f.d
        f.height = [[int(q) for q in r] for r in high]
        f.things, f.fire, f.ice, f.ground = {}, {}, {}, []
        f.starts, f.posts, f.exits, f.marks = [], [], [], []
        rng = random.Random(0)
        for y, r in enumerate(rows):
            f.ground.append([cls.LETTERS.get(q, THEMES[theme]["ground"]) for q in r])
            for x, q in enumerate(r):
                if q in cls.MARKS:
                    f.things[x, y] = cls._thing(cls.MARKS[q], rng)
                    if q in "KE":
                        f.marks.append((x, y))
                elif q == "@":
                    f.starts.append((x, y))
                elif q == "x":
                    f.posts.append((x, y))
                elif q == "!":
                    f.marks.append((x, y))
                elif q not in cls.LETTERS:
                    raise ValueError(f"{q!r} in a field's row means nothing: use {''.join(cls.LETTERS)}"
                                     f"{''.join(cls.MARKS)}@x!")
        f.exits = list(f.starts)
        return f

    def ascii(self):
        """The field as rows of text (the furthest first), as parse reads them."""
        ground, marks = {v: k for k, v in self.LETTERS.items()}, {v: k for k, v in self.MARKS.items()}
        rows = []
        for y in reversed(range(self.d)):
            rows.append("".join(marks[self.things[x, y]["kind"]] if (x, y) in self.things else "!" if (x, y) in
                                self.marks else ground[self.ground[y][x]] for x in range(self.w)))
        return "\n".join(rows)

    def to_dict(self):
        cells = lambda d: [[*c, v] for c, v in d.items()]  # noqa: E731
        return dict(theme=self.theme, kind=self.kind, seed=self.seed, w=self.w, d=self.d, height=self.height,
                    ground=self.ground, things=cells(self.things), fire=cells(self.fire), ice=cells(self.ice),
                    **{k: [list(c) for c in getattr(self, k)] for k in ("starts", "posts", "exits", "marks")})

    @classmethod
    def from_dict(cls, d):
        f = cls.__new__(cls)
        for k in ("theme", "kind", "seed", "w", "d"):
            setattr(f, k, d[k])
        f.height, f.ground = [list(r) for r in d["height"]], [list(r) for r in d["ground"]]
        for k in ("things", "fire", "ice"):
            setattr(f, k, {(x, y): dict(v) if isinstance(v, dict) else v for x, y, v in d[k]})
        for k in ("starts", "posts", "exits", "marks"):
            setattr(f, k, [tuple(c) for c in d[k]])
        return f


# --------------------------------------------------------------------------- who fights


class Unit:
    """Somebody on the field: side (0 yours, 1 theirs), kind (a class or a foe), at (its cell), face (0..3), hp and
    full, atk, dfn, res, walk, skills, cool ({skill: rounds}), status ({name: turns}), ward (what its bubble has
    left), moved, acted, down, awake (whether the others have noticed you), and gone (safely away)."""

    KEEPS = ("id", "side", "kind", "title", "level", "at", "face", "hp", "full", "atk", "dfn", "res", "walk", "skills",
             "cool", "status", "ward", "ward_full", "moved", "acted", "down", "gone", "awake", "boss", "traits", "hero",
             "kills", "variant")

    def __init__(self, side, kind, at, level=1, title=None, skills=None, hero=None, boss=False, variant=0):
        spec = CLASSES.get(kind) or (FOLK if kind == "folk" else FOES[kind])
        up = level - 1
        self.id, self.side, self.kind, self.title, self.level = 0, side, kind, title or spec["title"], level
        self.at, self.face = tuple(at), 0 if side == 0 else 2
        self.full = self.hp = int(round(spec["hp"] * (1 + 0.13 * up) * (1.9 if boss else 1.0)))
        self.atk = spec["atk"] * (1 + 0.09 * up) * (1.15 if boss else 1.0)
        self.dfn, self.res = spec["dfn"] + 0.5 * up, spec["res"] + 0.4 * up
        self.walk = spec["move"]
        self.skills = list(skills if skills is not None else spec.get("skills") or spec["starts"])
        self.cool, self.status, self.ward, self.ward_full = {}, {}, 0, 0
        self.moved = self.acted = self.down = self.gone = False
        self.awake, self.boss, self.hero, self.kills, self.variant = side == 0, boss, hero, 0, variant
        self.traits = [k for k in ("sly", "dead", "floats", "heavy") if spec.get(k)]
        if boss and "heavy" not in self.traits:
            self.traits.append("heavy")

    @property
    def here(self):
        return not self.down and not self.gone

    @property
    def done(self):
        """Nothing left to do this turn."""
        return self.acted or not self.here

    @property
    def steps(self):
        """How far it can walk this turn."""
        return max(1, self.walk // 2) if "slow" in self.status else self.walk

    def __repr__(self):
        return f"<{self.title} {self.hp}/{self.full} at {self.at}>"


class Effect:
    """What one use of a skill does to one unit (or to a thing: unit is None and cell says which): harm (or a
    negative one for healing), ward, push (the cells it's sent through), fall (harm from landing or being stopped,
    in harm already), status, and notes: words for why (behind, side, high, low, cover, weak, answered, falls...)."""

    __slots__ = ("unit", "cell", "harm", "ward", "push", "fall", "status", "notes", "kills", "back", "opens")

    def __init__(self, unit=None, cell=None, harm=0, ward=0, status=None, notes=(), back=False, opens=False):
        self.unit, self.cell, self.harm, self.ward, self.status = unit, cell, harm, ward, status
        self.push, self.fall, self.notes, self.kills = [], 0, list(notes), False
        self.back, self.opens = back, opens                     # back: it's the answer to a blow

    def __repr__(self):
        return f"<Effect {self.unit or self.cell} harm {self.harm} {self.notes}>"


# --------------------------------------------------------------------------- the battle


class Battle:
    """One mission being fought: a dict with kind, theme, level, gang and seed, as Warband.offers() has them. It can
    also have "foes" (who's on the field's posts, in order: kinds, or dicts of a kind, level, title, boss and awake),
    "waves" ([[round, [kind, ...]], ...]: who comes later) and "limit" (the rounds there are).
    rivals: another band, for a battle between two of them (Field.even makes ground that's fair to both): then nobody
    calls foe_step, and side says which band's turn it is.
    units, field, round (from 1), side (whose turn: 0 yours, 1 theirs), over, won, reason, limit (rounds, when a
    mission has them) and taken (gold from chests). See the module's doc."""

    LEVELS = {"easy": dict(harm=0.7, many=0.8), "normal": dict(harm=0.92, many=1.0), "hard": dict(harm=1.02, many=1.15)}

    def __init__(self, mission, band, level="normal", field=None, rivals=None):
        self.mission, self.level = dict(mission), level
        self.kind = mission["kind"]
        self.field = field or Field(mission["theme"], self.kind, mission["seed"], mission.get("w", 14),
                                    mission.get("d", 16))
        self.units, self.round, self.side = [], 1, 0
        self.over = self.won = False
        self.reason, self.taken, self.saved, self.lost = "", 0, 0, 0
        self.limit = int(mission.get("limit") or (6 + mission.get("level", 1) // 4 if self.kind == "hold" else 0))
        self.waves, self._events, self._undo, self._queue, self._next = [], [], {}, [], 0
        for u, c in zip(band, self.field.starts):
            u.at, u.face = c, 0
            self._add(u)
        self._purse, self.rivals = 0, rivals is not None
        if self.rivals:
            for u, c in zip(rivals, self.field.posts):
                u.side, u.at, u.face, u.awake = 1, c, 2, True
                self._add(u)
        elif mission.get("foes") is not None:                     # a mission can say just who's there
            for who, c in zip(mission["foes"], self.field.posts):
                self._add(self._named(who, c))
        else:
            self._muster(random.Random(f"foes:{mission['seed']}"))
        if mission.get("waves") is not None:                    # and who comes after them, and when
            self.waves = [[int(n), who if isinstance(who, float) else list(who)] for n, who in mission["waves"]]
        self._events.append(("round", 1, 0))

    def _add(self, u):
        self._next += 1
        u.id = self._next
        self.units.append(u)
        return u

    def _named(self, who, c):
        """One of the others as a mission has them: a kind, or a dict with "kind" and any of "level", "title", "boss",
        "awake", "skills" and "variant"."""
        who = {"kind": who} if isinstance(who, str) else who
        u = Unit(1, who["kind"], c, who.get("level") or self.mission.get("level", 1), who.get("title") or None,
                 who.get("skills") or None, boss=bool(who.get("boss")), variant=who.get("variant", 0))
        u.awake = bool(who.get("awake")) or self.kind == "hold"
        return u

    def join(self, who, c, side=1):
        """Somebody more, in the middle of a fight: a kind or a dict as in a mission's "foes", at a cell or as near it
        as there's room. Returns the Unit, or None if there's no room."""
        where = self.field.spread(c)
        c = min((q for q in where if self.who(q) is None and not self.field.bars(q)), key=lambda q: where[q][0],
                default=None)
        if c is None:
            return None
        u = self._add(self._named(who, c))
        u.side, u.awake, u.acted = side, True, True
        self._events.append(("wave", [u]))
        return u

    def _muster(self, rng):
        """Who's waiting, to suit the mission's level and how many of you there are."""
        m, lv = self.mission, self.mission["level"]
        gang = GANGS[m["gang"]]
        band = sum(u.side == 0 for u in self.units)
        purse = (3.1 * band + 0.55 * band * min(lv, 8) * 0.5) * self.LEVELS[self.level]["many"] * m.get("weight", 1.0)
        purse *= {"rout": 1.0, "hold": 0.55, "rescue": 0.85, "seize": 0.95, "wreck": 0.7, "hunt": 0.6}[self.kind]
        posts = list(self.field.posts)
        if self.kind == "hunt":
            name, title = CAPTAINS[m["gang"]] if not m.get("final") else ("drake", "Cinder, the Harrow Drake")
            boss = self._add(Unit(1, name, posts.pop(0), lv, title, boss=True))
            boss.skills += [s for s in ("slam",) if s not in boss.skills]
        for name in self.hire(gang, purse, lv, rng, len(posts) - 1):
            self._add(Unit(1, name, posts.pop(0), max(1, lv + rng.choice((-1, 0, 0))), variant=rng.randrange(4)))
        if self.kind == "hold":
            self.waves = [[2, 0.5], [3, 0.45], [5, 0.5]]
            for u in self.units:
                u.awake = True
        elif self.kind == "wreck":
            self.waves = [[4, 0.4], [6, 0.4], [8, 0.4]]
        self._purse = purse

    @staticmethod
    def hire(gang, purse, level, rng, most=9):
        """Names of foes from a gang worth about a purse."""
        out = []
        can = [n for n in gang if FOES[n]["worth"] <= 3 + level * 0.9] or gang[:1]
        while purse >= 1.6 and len(out) < most:
            fits = [n for n in can if FOES[n]["worth"] <= purse + 1.0 and (out.count(n) < 3)] or \
                [n for n in can if FOES[n]["worth"] <= purse + 1.0]
            if not fits:
                break
            out.append(rng.choice(fits))
            purse -= FOES[out[-1]]["worth"]
        return out or [gang[0]]

    # -- asking

    def heroes(self, side=0):
        """Yours, still on the field (or with side=1, the other band's)."""
        return [u for u in self.units if u.side == side and u.here]

    def foes(self, side=0):
        """Those against a side, still on the field."""
        return [u for u in self.units if u.side != side and u.here]

    def who(self, c):
        """Whoever stands at a cell, or None."""
        for u in self.units:
            if u.at == c and not u.down and not u.gone:
                return u
        return None

    @property
    def waiting(self):
        """Whether there are events nobody has asked for yet."""
        return bool(self._events)

    def may_undo(self, u):
        """Whether undo(u) would take a walk back."""
        return u.id in self._undo and not u.acted

    def pop_events(self):
        out, self._events = self._events, []
        return out

    def reach(self, u):
        """{cell: steps it takes} for where a unit can walk this turn, its own cell included."""
        return {c: v[0] for c, v in self._walk(u).items()}

    def _walk(self, u, limit=None):
        shut = {q.at for q in self.units if q.here and q.side != u.side}
        out = self.field.spread(u.at, "floats" in u.traits, shut=shut, limit=u.steps if limit is None else limit)
        held = {q.at for q in self.units if q.here and q is not u}
        return {c: v for c, v in out.items() if c not in held} if limit is None else out

    def path(self, u, c):
        """The cells from where a unit is to c, both included; [] if it can't get there."""
        shut = {q.at for q in self.units if q.here and q.side != u.side}
        way = self.field.spread(u.at, "floats" in u.traits, shut=shut, limit=u.steps)
        if c not in way:
            return []
        out = [c]
        while way[out[-1]][1] is not None:
            out.append(way[out[-1]][1])
        return out[::-1]

    def ready(self, u, skill):
        """Why a skill can't be used just now, or "" if it can."""
        if u.acted:
            return "done"
        if u.cool.get(skill, 0) > 0:
            return f"resting: {u.cool[skill]}"
        if skill == "dash" and not u.moved:
            return "walk first"
        return ""

    def skills(self, u):
        """A unit's skills, and "open" if there's something beside it to open."""
        out = list(u.skills)
        if u.side == 0 and u.kind != "folk" and self.targets(u, "open"):
            out.append("open")
        return out

    def span(self, u, skill, at=None):
        """(nearest, furthest) a skill reaches from a cell: shots carry further from high ground."""
        s = SKILLS[skill]
        return s["lo"], s["hi"]

    def _in_range(self, u, skill, a, c):
        s = SKILLS[skill]
        n, hi = apart(a, c), s["hi"]
        up = self.field.h(a) - self.field.h(c)
        if s["kind"] == "shot":
            hi += max(-1, min(2, up // 2))
        if not s["lo"] <= n <= hi:
            return False
        if s["kind"] == "blow" and s["shape"] != "cell" and abs(up) > 3 and "floats" not in u.traits:
            return False                                        # too far up the wall to hit
        return True

    def targets(self, u, skill, at=None):
        """The cells a skill can be used on from a cell (its own by default)."""
        s, a, f = SKILLS[skill], at or u.at, self.field
        if s["shape"] in ("self", "round"):
            return [a] if s["shape"] == "self" or self.preview(u, skill, a, at) else []
        out = []
        if s["shape"] == "cell":
            for c in self._around(a, s["hi"]):
                if s["lo"] <= apart(a, c) and not f.bars(c) and (self.who(c) is None or c == u.at) and \
                        c != a and (not s.get("lands") or abs(f.h(c) - f.h(a)) <= 4):
                    out.append(c)
            return out
        if s["on"] == "thing":
            return [c for c in f.beside(a) if c in f.things and THINGS[f.things[c]["kind"]].get("opens")]
        for q in self.units:
            if not q.here or (q.side == u.side) != (s["on"] == "ally"):
                continue
            c = a if q is u else q.at
            if self._can(u, skill, a, c, q):
                out.append(c)
        if s["on"] == "foe":                                    # things that can be broken
            for c, t in f.things.items():
                if t["hp"] > 0 and (u.side == 0 or not THINGS[t["kind"]].get("target")) and self._can(u, skill, a, c):
                    out.append(c)
        return out

    def _around(self, a, n):
        f = self.field
        return [(x, y) for y in range(max(0, a[1] - n), min(f.d, a[1] + n + 1))
                for x in range(max(0, a[0] - n), min(f.w, a[0] + n + 1)) if apart(a, (x, y)) <= n]

    def _can(self, u, skill, a, c, q=None):
        s = SKILLS[skill]
        if not self._in_range(u, skill, a, c):
            return False
        if s["shape"] == "line" and a[0] != c[0] and a[1] != c[1]:
            return False
        if q is not None and s["on"] == "foe":
            if "hidden" in q.status and apart(a, c) > 1:
                return False
        if s["kind"] in ("shot", "spell") and not s.get("lobs") and self.field.sees(a, c) <= 0:
            return False
        if s.get("rouses") and q is not None and (not q.acted or q is u or q.kind == "folk"):
            return False
        if s.get("mends") and q is not None and q.hp >= q.full and not {"poison", "burning"} & set(q.status):
            return False
        return True

    def cells(self, u, skill, c, at=None):
        """The cells a skill takes in when it's used on c."""
        s, a, f = SKILLS[skill], at or u.at, self.field
        if s["shape"] == "burst":
            return [c] + list(f.beside(c))
        if s["shape"] == "arc":
            dx, dy = c[0] - a[0], c[1] - a[1]
            return [q for q in (c, (c[0] + dy, c[1] - dx), (c[0] - dy, c[1] + dx)) if f.inside(q)]
        if s["shape"] == "line":
            dx, dy = DIRS[turned(a, c)]
            out = []
            for k in range(1, s["hi"] + 1):
                q = a[0] + dx * k, a[1] + dy * k
                t = f.things.get(q)
                if not f.inside(q) or t and THINGS[t["kind"]].get("high") or f.h(q) - f.h(a) > 3:
                    break
                out.append(q)
            return out
        if s["shape"] == "round":
            return self._around(a, s["hi"])
        if s["shape"] == "cell":
            return [c] + (list(f.beside(c)) if s.get("lands") else [])
        return [c]

    def _force(self, u, q, skill, a, c, share=1.0):
        """(harm, notes) of one blow, before what's behind them comes into it."""
        s, f = SKILLS[skill], self.field
        notes, k = [], s["power"] * u.atk * share
        up = f.h(a) - f.h(c)
        if up:
            k *= max(0.7, min(1.3, 1 + 0.1 * up))
            notes.append("high" if up > 0 else "low")
        if s["shape"] not in ("round", "burst") and "goaded" not in q.status:
            way = turned(a, c)
            if way == q.face:
                k *= 2.0 if "sly" in u.traits else 1.5
                notes.append("behind")
            elif way != (q.face + 2) % 4:
                k *= 1.2
                notes.append("side")
        if s["kind"] in ("shot", "spell") and not s.get("lobs") and f.sees(a, c) < 1:
            k *= 0.5
            notes.append("cover")
        if s["element"] == "holy" and "dead" in q.traits:
            k *= 1.7
            notes.append("weak")
        if "rage" in u.status:
            k *= 1.5
        if "song" in u.status:
            k *= 1.25
        armour = q.res if s["kind"] == "spell" else q.dfn
        armour += (4 if "guard" in q.status else 0) - (2 if "rage" in q.status else 0)
        if u.side == 1 and not self.rivals:
            k *= self.LEVELS[self.level]["harm"]
        return max(1, int(round(k - armour))), notes

    def _shove(self, q, way, n, held=()):
        """Where a shove sends somebody: (cells passed through, harm from it, notes, whoever it runs into)."""
        f, c, out = self.field, q.at, []
        n = max(0, n - 1) if "heavy" in q.traits else n
        for _ in range(n):
            b = c[0] + DIRS[way][0], c[1] + DIRS[way][1]
            if not f.inside(b):
                return out, 0, [], None                         # (the edge of the field stops them, softly)
            t = f.things.get(b)
            hit = self.who(b)
            if t is not None and THINGS[t["kind"]].get("bars") or f.h(b) - f.h(c) > 1:
                return out, 5, ["stopped"], None
            if hit is not None and hit is not q and b not in held:
                return out, 4, ["stopped"], hit
            drop = f.h(c) - f.h(b)
            out.append(b)
            c = b
            if f.on(b) == "deep" and "floats" not in q.traits:
                return out, 9, ["drenched"], None
            if drop >= 2 and "floats" not in q.traits:
                return out, 4 * drop - 2, ["falls"], None
        return out, 0, [], None

    def preview(self, u, skill, c, at=None):
        """What using a skill on a cell would do, exactly: a list of Effects."""
        s, a, f = SKILLS[skill], at or u.at, self.field
        out = []
        if s["on"] == "self":
            return [Effect(u, status=s["status"])]
        if s["on"] == "thing":
            return [Effect(cell=c, opens=True)]
        if s["shape"] == "cell" and not s.get("lands"):
            return [Effect(u, c)]
        cells = self.cells(u, skill, c, at)
        if s.get("spreads") and f.wet(c):
            cells = [c] + [q for q in self._pool(c) if q != c]
        origin = c if s.get("lands") else a
        for q in self.units:
            if not q.here:
                continue
            spot = a if q is u else q.at
            if spot not in cells or (s.get("lands") and spot == c):
                continue
            if s["on"] == "ally":
                if q.side != u.side or s.get("rouses") and q is u:
                    continue
                if s.get("mends"):
                    mend = min(int(round(s["power"] * u.atk)), q.full - q.hp)
                    if mend or any(k in q.status for k in ("poison", "burning")):
                        out.append(Effect(q, harm=-mend, notes=["cleansed"] if "poison" in q.status else ()))
                elif s.get("wards"):
                    out.append(Effect(q, ward=int(round(s["power"] * u.atk))))
                else:
                    out.append(Effect(q, status=s["status"], notes=["roused"] if s.get("rouses") else ()))
                continue
            if q is u or q.side == u.side and s["shape"] in ("round", "arc", "cell"):
                continue                                        # (you watch your swing; fire and arrows don't)
            if s["power"] <= 0:
                if s["status"] and q.side != u.side:
                    out.append(Effect(q, status=s["status"]))
                continue
            if s["shape"] in ("round", "arc") and abs(f.h(spot) - f.h(a)) > 3 and "floats" not in u.traits:
                continue
            harm, notes = self._force(u, q, skill, origin, spot)
            e = Effect(q, harm=harm, status=s["status"], notes=notes)
            if s["push"]:
                way = turned(origin, spot)
                e.push, e.fall, more, hit = self._shove(q, way, s["push"], cells)
                e.harm += e.fall
                e.notes += more
                if hit is not None:
                    out.append(Effect(hit, harm=4, notes=["struck"]))
            out.append(e)
        if s["on"] == "foe" and s["power"] > 0:
            for q in cells:
                t = f.things.get(q)
                if t is not None and t["hp"] > 0 and (u.side == 0 or not THINGS[t["kind"]].get("target")):
                    e = Effect(cell=q, harm=max(1, int(round(s["power"] * u.atk))))
                    e.kills = e.harm >= t["hp"]
                    out.append(e)
        for e in out:
            if e.unit is not None and e.harm > 0:
                e.kills = e.harm - e.unit.ward >= e.unit.hp
        # and what comes back
        if s["kind"] == "blow" and s["shape"] == "one":
            for e in list(out):
                q = e.unit
                if q is None or e.back or e.kills or q.side == u.side or "behind" in e.notes or s["push"] \
                        or "stun" in q.status or "struck" in e.notes:
                    continue
                own = next((k for k in q.skills if SKILLS[k]["kind"] == "blow" and SKILLS[k]["shape"] == "one"), None)
                if own is not None:
                    harm, _ = self._answer(q, u, own, q.at, a, 1.0 if "guard" in q.status else 0.5)
                    r = Effect(u, harm=harm, notes=["answered"], back=True)
                    r.kills = harm - u.ward >= u.hp
                    out.append(r)
        return out

    def _answer(self, q, u, skill, a, c, share):
        face, u.face = u.face, turned(c, a)                     # (you're looking at them by then)
        try:
            return self._force(q, u, skill, a, c, share / max(0.5, SKILLS[skill]["power"]))
        finally:
            u.face = face

    def _pool(self, c, most=60):
        """The water joined to a cell."""
        out, todo = {c}, deque([c])
        while todo and len(out) < most:
            for q in self.field.beside(todo.popleft()):
                if q not in out and self.field.wet(q):
                    out.add(q)
                    todo.append(q)
        return out

    def threat(self, side=1):
        """The cells a side could hurt somebody on in its next turn."""
        out = set()
        for u in self.units:
            if u.side != side or not u.here:
                continue
            spots = list(self._walk(u))
            far = max([SKILLS[k]["hi"] for k in u.skills if SKILLS[k]["power"] > 0 and SKILLS[k]["on"] == "foe"] or [0])
            for a in spots:
                for c in self._around(a, far):
                    out.add(c)
        return out

    # -- doing

    def move(self, u, c):
        """Walks a unit to a cell. Returns False if it can't. It can stop short, if somebody's watching."""
        way = self.path(u, c)
        if self.over or u.moved or u.acted or u.side != self.side or not way or self.who(c) not in (None, u):
            return False
        before = (u.at, u.face)
        plain = self._go(u, way)
        u.moved = True
        if plain and not self.over:
            self._undo[u.id] = before
        else:
            self._undo.clear()
        return True

    def _go(self, u, way):
        """Along a path, with what's waiting on it. Whether nothing happened."""
        plain, walked = True, [way[0]]
        for a, b in zip(way, way[1:]):
            u.at, u.face = b, turned(a, b)
            walked.append(b)
            held = self.who_else(u, b)
            seen = [] if held else self._watchers(u)
            if b in self.field.fire and "floats" not in u.traits or seen:
                self._events.append(("walk", u, walked))
                walked, plain = [b], False
                if b in self.field.fire and "floats" not in u.traits:
                    self._scorch(u)
                for q in seen:
                    if u.here:
                        self._snap(q, u)
                if not u.here:
                    return False
                if seen and not held:                           # an arrow stops you where you are
                    return False
        if len(walked) > 1:
            self._events.append(("walk", u, walked))
        self._wake()
        return plain

    def who_else(self, u, c):
        return next((q for q in self.units if q.at == c and q.here and q is not u), None)

    def _watchers(self, u):
        out = []
        for q in self.units:
            if q.side != u.side and q.here and "watch" in q.status:
                k = next((s for s in q.skills if SKILLS[s]["kind"] == "shot" and not SKILLS[s]["cool"]), None)
                if k and self._can(q, k, q.at, u.at, u):
                    out.append(q)
        return out

    def _snap(self, q, u):
        """Somebody on watch shoots."""
        q.status.pop("watch", None)
        k = next(s for s in q.skills if SKILLS[s]["kind"] == "shot" and not SKILLS[s]["cool"])
        q.face = turned(q.at, u.at)
        harm, notes = self._force(q, u, k, q.at, u.at)
        self._events.append(("act", q, k, u.at, True))
        self._hurt(u, harm, q, notes)

    def undo(self, u):
        """Takes a walk back, as long as nothing came of it. Returns whether it did."""
        if u.id not in self._undo or u.acted:
            return False
        u.at, u.face = self._undo.pop(u.id)
        u.moved = False
        self._events.append(("back", u, u.at))
        return True

    def turn(self, u, face):
        """Which way to look at the end of a turn: free, for somebody who hasn't acted."""
        if u.side == self.side and not u.acted and u.here:
            u.face = face % 4

    def wait(self, u):
        """Done for this turn."""
        u.acted = True

    def use(self, u, skill, c):
        """Uses a skill on a cell. Returns False if it can't be."""
        if self.over or u.side != self.side or not u.here or self.ready(u, skill) or c not in self.targets(u, skill):
            return False
        s = SKILLS[skill]
        effects = self.preview(u, skill, c)
        cells = self.cells(u, skill, c)
        self._undo.clear()
        if c != u.at:
            u.face = turned(u.at, c)
        self._events.append(("act", u, skill, c, False))
        if s["cool"]:
            u.cool[skill] = s["cool"] + 1
        if not s.get("free"):
            u.acted = True
        if s.get("again"):
            u.moved = False
        if s["shape"] == "cell":
            was, u.at = u.at, c
            self._events.append(("jump" if s.get("lands") else "blink", u, was, c))
        for e in effects:
            self._apply(u, s, e)
        if s["element"] == "fire":
            for q in cells:
                self._light(q)
        elif s["element"] == "cold":
            self._freeze(cells)
        self._wake(u, c)
        self._judge()
        return True

    def _apply(self, u, s, e):
        q = e.unit
        if q is None:
            if e.opens:
                self._open(u, e.cell)
            elif e.cell in self.field.things:
                self._break(e.cell, e.harm, u)
            return
        if e.back and not (u.here and any(a.here for a in self.units if a.side != u.side)):
            return
        if not q.here:
            return
        if "roused" in e.notes:
            q.acted = q.moved = False
            self._events.append(("status", q, "roused"))
            return
        if e.harm < 0 or "cleansed" in e.notes:
            q.hp = min(q.full, q.hp - e.harm)
            for k in ("poison", "burning"):
                q.status.pop(k, None)
            self._events.append(("heal", q, -e.harm, q.hp))
            return
        if e.ward:
            q.ward = q.ward_full = max(q.ward, e.ward)
            self._events.append(("ward", q, q.ward))
            return
        if e.push:
            was = q.at
            q.at = e.push[-1]
            self._events.append(("push", q, [was] + e.push, e.notes))
        elif "stopped" in e.notes:
            self._events.append(("push", q, [q.at], e.notes))
        if e.harm > 0:
            by = u if not e.back else next((a for a in self.units if a.side != u.side and a.here
                                            and apart(a.at, u.at) == 1), None)
            if e.back and by is not None:
                self._events.append(("answer", by, u))
            self._hurt(q, e.harm, by, e.notes)
        if q.here and e.status is not None:
            self._mark(q, *e.status)
        if q.here and e.push:
            self._settle(q)

    def _mark(self, q, name, turns):
        if name == "burning" and self.field.wet(q.at) and "floats" not in q.traits:
            return
        q.status[name] = max(q.status.get(name, 0), turns + (q.side == self.side and name not in ("rage", "song")))
        self._events.append(("status", q, name))

    def _settle(self, q):
        """What a cell does to somebody who's just landed on it."""
        if self.field.wet(q.at) and q.status.pop("burning", None):
            self._events.append(("status", q, "doused"))
        if q.at in self.field.fire and "floats" not in q.traits:
            self._scorch(q)

    def _scorch(self, q):
        self._hurt(q, BLAZE, None, ["fire"])
        if q.here:
            self._mark(q, "burning", 1)

    def _hurt(self, q, harm, by=None, notes=()):
        soaked = min(q.ward, harm)
        q.ward -= soaked
        q.hp = max(0, q.hp - (harm - soaked))
        self._events.append(("hurt", q, harm - soaked, q.hp, list(notes), soaked))
        q.awake = True
        if q.hp <= 0:
            q.down = True
            q.status.clear()
            if by is not None and by.side != q.side:
                by.kills += 1
            if q.side == 0:
                self.lost += 1
            self._events.append(("down", q, by))
            self._judge()

    def _light(self, c):
        """Fire, on whatever will burn there."""
        f = self.field
        if c in f.ice:
            del f.ice[c]
            self._events.append(("thaw", [c]))
            q = self.who(c)
            if q is not None and f.on(c) == "deep" and "floats" not in q.traits:
                self._hurt(q, 9, None, ["drenched"])
            return
        if f.wet(c) or c in f.fire or not f.burns(c):
            return
        t = f.things.get(c)
        if t is not None and THINGS[t["kind"]].get("bursts"):
            self._break(c, 99)
            return
        f.fire[c] = 3 if t is not None else 2
        self._events.append(("fire", c))

    def _freeze(self, cells):
        f = self.field
        made = [c for c in cells if f.on(c) in ("deep", "shallow")]
        for c in made:
            f.ice[c] = 3
        out = [c for c in cells if c in f.fire]
        for c in out:
            del f.fire[c]
        if made:
            self._events.append(("ice", made))
        if out:
            self._events.append(("quench", out))

    def _break(self, c, harm, by=None):
        """Harm to a thing: what has hit points can be broken, and oil goes up."""
        f = self.field
        t = f.things.get(c)
        if t is None:
            return
        t["hp"] -= harm
        if t["hp"] > 0:
            self._events.append(("dent", c, harm, t["hp"]))
            return
        del f.things[c]
        self._events.append(("broken", c, t["kind"]))
        if THINGS[t["kind"]].get("bursts"):
            self._events.append(("burst", c))
            for q in [c] + list(f.beside(c)):
                u = self.who(q)
                if u is not None:
                    self._hurt(u, 12, by, ["blast"])
                    if u.here:
                        self._mark(u, "burning", 1)
                if q in f.things and f.things[q]["hp"] > 0:
                    self._break(q, 12, by)
                self._light(q)
        self._judge()

    def _open(self, u, c):
        t = self.field.things.pop(c, None)
        if t is None:
            return
        if t["kind"] == "cage":
            q = self._add(Unit(0, "folk", c, self.mission.get("level", 1), variant=t["variant"]))
            q.face = turned(c, u.at)
            q.acted = True
            self._events.append(("freed", q, c))
        else:
            gold = 40 + 12 * self.mission.get("level", 1) + 7 * t["variant"]
            self.taken += gold
            self._events.append(("chest", c, gold))

    def _wake(self, u=None, c=None):
        """The others notice: whoever has you near, or was just near where something happened."""
        mine = [q.at for q in self.units if q.side == 0 and q.here]
        up = []
        for q in self.units:
            if q.side == 1 and q.here and not q.awake:
                near = min((apart(q.at, a) for a in mine), default=99)
                if near <= q.walk + 2 or c is not None and apart(q.at, c) <= 3:
                    up.append(q)
        for q in up:
            q.awake = True
            for o in self.units:
                if o.side == 1 and o.here and not o.awake and apart(o.at, q.at) <= 4:
                    o.awake = True
                    self._events.append(("spotted", o))
            self._events.append(("spotted", q))

    # -- turns

    def end_turn(self):
        """Hands over to the other side (from yours, call foe_step until it returns False)."""
        if self.over:
            return
        if self.side == 0:
            self._goals()
            if self.over:
                return
        self._undo.clear()
        for u in self.units:
            if u.side == self.side:
                self._wear(u)
        self.side = 1 - self.side
        if self.side == 0:
            self.round += 1
            self._elements()
            self._arrivals()
        self._events.append(("round", self.round, self.side))
        for u in list(self.units):
            if u.side == self.side and u.here:
                u.moved = u.acted = False
                for k in [k for k in u.cool]:
                    u.cool[k] -= 1
                    if u.cool[k] <= 0:
                        del u.cool[k]
                self._suffer(u)
        self._judge()
        if self.side == 1 and not self.over and not self.rivals:
            self._queue = [u.id for u in self.units if u.side == 1 and u.here]
        elif not self.over:
            self._clock()

    def _wear(self, u):
        for k in [k for k in u.status]:
            u.status[k] -= 1
            if u.status[k] <= 0:
                del u.status[k]

    def _suffer(self, u):
        """What's still hurting, as somebody's turn begins."""
        u.status.pop("watch", None)
        if u.at in self.field.fire and "floats" not in u.traits:
            self._scorch(u)
        if u.here and "burning" in u.status:
            self._hurt(u, BURN, None, ["burning"])
        if u.here and "poison" in u.status:
            self._hurt(u, VENOM, None, ["poison"])
        knits = FOES.get(u.kind, {}).get("knits") if u.side == 1 else None
        if u.here and knits and "burning" not in u.status and u.hp < u.full:
            u.hp = min(u.full, u.hp + knits)
            self._events.append(("heal", u, knits, u.hp))

    def _elements(self):
        """Fire spreads and dies down; ice goes."""
        f = self.field
        lit = [q for c in f.fire if f.fire[c] >= 2 and c in f.things for q in f.beside(c)
               if q in f.things and q not in f.fire and f.burns(q)]
        for c in list(f.fire):
            f.fire[c] -= 1
            if f.fire[c] <= 0:
                del f.fire[c]
                t = f.things.get(c)
                if t is not None and THINGS[t["kind"]].get("burns"):
                    del f.things[c]
                    self._events.append(("ashes", c, t["kind"]))
                elif f.ground[c[1]][c[0]] == "grass":
                    f.ground[c[1]][c[0]] = "dirt"
                self._events.append(("quench", [c]))
        for c in lit:
            self._light(c)
        thaw = []
        for c in list(f.ice):
            f.ice[c] -= 1
            if f.ice[c] <= 0 and self.who(c) is None:
                del f.ice[c]
                thaw.append(c)
        if thaw:
            self._events.append(("thaw", thaw))

    def _arrivals(self):
        m = self.mission
        for w in [w for w in self.waves if w[0] == self.round]:
            self.waves.remove(w)
            rng = random.Random(f"wave:{m['seed']}:{self.round}")
            spots = [(x, y) for y in (self.field.d - 1, self.field.d - 2) for x in range(self.field.w)]
            where = self.field.spread(self.field.starts[0])
            spots = [c for c in spots if c in where and self.who(c) is None]
            if not spots:                                       # (walled off: as far away as there is)
                spots = sorted((c for c in where if self.who(c) is None),
                               key=lambda c: -apart(c, self.field.starts[0]))[:8]
            rng.shuffle(spots)
            names = w[1] if isinstance(w[1], list) else self.hire(
                GANGS[m["gang"]], self._purse * w[1], m["level"], rng, min(5, len(spots)))
            new = []
            for name, c in zip(names, spots):
                u = self._add(self._named(name, c))
                u.awake = True
                new.append(u)
            self._events.append(("wave", new))

    def _clock(self):
        if self.limit and self.round > self.limit and self.rivals:
            left = [sum(u.hp / u.full for u in self.heroes(n)) for n in (0, 1)]
            self._finish(left[0] >= left[1], "Night falls, and one band's in better shape than the other.")
        elif self.limit and self.round > self.limit and self.kind == "hold":
            self._finish(True, "Help has come. The standard still stands.")
        elif self.limit and self.round > self.limit:
            self._finish(False, "There's no time left.")

    def _goals(self):
        """What the end of your turn settles: the way out, and the seat."""
        if self.kind == "rescue":
            for u in self.heroes():
                if u.kind == "folk" and u.at in self.field.exits:
                    u.gone = True
                    self.saved += 1
                    self._events.append(("away", u))
        elif self.kind == "seize" and any(u.at == self.field.marks[0] and u.kind != "folk" for u in self.heroes()):
            self._finish(True, "The seat is yours.")
        self._judge()

    def _judge(self):
        """Whether it's over."""
        if self.over:
            return
        mine = [u for u in self.units if u.side == 0 and u.here and u.kind != "folk"]
        theirs = [u for u in self.units if u.side == 1 and u.here]
        cages = sum(t["kind"] == "cage" for t in self.field.things.values())
        folk = [u for u in self.units if u.kind == "folk"]
        if self.rivals:
            if not mine or not theirs:                          # (all of them at once: it's whoever's turn it was)
                self._finish(self.side == 0 if not mine and not theirs else bool(mine), "The field's won.")
        elif not mine:
            self._finish(False, "Everybody's down.")
        elif self.kind == "rescue":
            if any(u.down for u in folk):
                self._finish(False, "One of the captives was killed.")
            elif not cages and all(u.gone for u in folk) and folk:
                self._finish(True, "Everybody's out.")
        elif self.kind == "wreck" and not any(t["kind"] == "engine" for t in self.field.things.values()):
            self._finish(True, "The engines are firewood.")
        elif self.kind == "hunt" and not any(u.boss for u in theirs):
            self._finish(True, "The captain's down, and the rest are running.")
        elif self.kind == "hold" and self.side == 0 and any(u.at == self.field.marks[0] for u in theirs):
            self._finish(False, "They have the standard.")
        elif not theirs and not self.waves and self.kind in ("rout", "hold", "seize"):
            self._finish(True, "The field is yours.")

    def _finish(self, won, reason):
        if not self.over:
            self.over, self.won, self.reason = True, won, reason
            self._events.append(("over", won, reason))

    def give_up(self, side=0):
        """A side has had enough."""
        self._finish(side == 1, "You called them back." if not self.rivals else "One band has left the field.")

    def foe_step(self):
        """The next of the others takes its turn. False when they've all been, and it's yours again."""
        while self._queue and not self.over:
            u = next((q for q in self.units if q.id == self._queue[0]), None)
            self._queue.pop(0)
            if u is None or not u.here or u.side != 1:
                continue
            if not u.awake:
                self._wake()
            if u.awake:
                Bot(self).play(u)
                return True
        if not self.over and self.side == 1:
            self.end_turn()
        return False

    # -- saved

    def to_dict(self):
        """Everything, as plain data: a fight can be saved in the middle."""
        plain = lambda v: list(v) if isinstance(v, tuple) else dict(v) if isinstance(v, dict) else \
            list(v) if isinstance(v, list) else v  # noqa: E731
        return dict(mission=self.mission, level=self.level, field=self.field.to_dict(), round=self.round,
                    side=self.side, over=self.over, won=self.won, reason=self.reason, taken=self.taken,
                    saved=self.saved, lost=self.lost, limit=self.limit, waves=[list(w) for w in self.waves],
                    queue=list(self._queue), next=self._next,
                    purse=getattr(self, "_purse", 0), rivals=self.rivals,
                    units=[{k: plain(getattr(u, k)) for k in Unit.KEEPS} for u in self.units])

    @classmethod
    def from_dict(cls, d):
        b = cls.__new__(cls)
        for k in ("mission", "level", "round", "side", "over", "won", "reason", "taken", "saved", "lost", "limit"):
            setattr(b, k, d[k])
        b.kind, b.field = d["mission"]["kind"], Field.from_dict(d["field"])
        b.waves, b._queue, b._next = [list(w) for w in d["waves"]], list(d["queue"]), d["next"]
        b._purse, b._events, b._undo, b.units = d["purse"], [], {}, []
        b.rivals = bool(d.get("rivals"))
        for q in d["units"]:
            u = Unit.__new__(Unit)
            for k in Unit.KEEPS:
                v = q[k]
                setattr(u, k, tuple(v) if k == "at" else dict(v) if isinstance(v, dict) else
                        list(v) if isinstance(v, list) else v)
            b.units.append(u)
        return b


# --------------------------------------------------------------------------- somebody to play it


class Bot:
    """Plays a unit's turn, for either side: weighs every cell it can walk to and everything it could do from there,
    by the same preview() you see. turn() plays the whole band's (of two rivals, the one whose turn it is)."""

    def __init__(self, battle):
        self.b = battle

    def turn(self):
        """Yours, all of them, then ends the turn."""
        b = self.b
        for _ in range(3):                                      # (a rally can put somebody back in it)
            for u in sorted(b.heroes(b.side if b.rivals else 0), key=lambda u: (u.kind in ("cleric", "bard"), u.id)):
                if not u.done and not b.over and u.here:
                    self.play(u)
        if not b.over:
            b.end_turn()

    def play(self, u):
        """One unit's turn."""
        b = self.b
        for _ in range(3):
            if b.over or not u.here or u.acted:
                return
            got = self.plan(u)
            if got is None:
                break
            cell, skill, c = got
            if cell != u.at and not b.move(u, cell):
                break
            if u.at != cell or not u.here or skill is None:     # (stopped on the way)
                break
            if not b.use(u, skill, c):
                break
            if not SKILLS[skill].get("free"):
                break
        if u.here and not u.acted and not b.over:
            foes = [q.at for q in b.foes(u.side)]
            if foes and not u.acted:
                near = min(foes, key=lambda c: apart(c, u.at))
                if near != u.at:
                    b.turn(u, turned(u.at, near))
            b.wait(u)

    def plan(self, u):
        """The best (cell to walk to, skill or None, cell to use it on)."""
        b, f = self.b, self.b.field
        spots = {u.at: 0} if u.moved else b.reach(u)
        pull = self._pull(u)
        foes = b.foes(u.side)
        goad = next((q for q in foes if q.kind == "knight"), None) if "goaded" in u.status else None
        reach = [k for k in u.skills if not b.ready(u, k)]
        if u.side == 0 and u.kind != "folk":
            reach.append("open")
        afar = any(SKILLS[k]["kind"] in ("shot", "spell") for k in u.skills) or u.kind in ("cleric", "bard")
        best, top = None, -1e9
        for a, steps in spots.items():
            base = -pull.get(a, 60) * 0.55 - steps * 0.01
            if u.kind != "folk" and any(apart(a, q.at) < 9 for q in foes):
                base += f.h(a) * 0.35                           # (a hill's worth having, with somebody to look down on)
            if a in f.fire and "floats" not in u.traits:
                base -= 9
            if f.wet(a):
                base -= 0.8
            if afar and foes:
                near = min(apart(a, q.at) for q in foes)
                base -= max(0, 3 - near) * 1.3
            if b.kind == "seize" and u.side == 0 and a == f.marks[0]:
                base += 60
            if b.kind == "rescue" and u.kind == "folk" and a in f.exits:
                base += 60
            if b.kind == "hold" and u.side == 1 and a == f.marks[0]:
                base += 25
            if base > top:
                best, top = (a, None, None), base
            for k in reach:
                far = SKILLS[k]["hi"] + 2
                if SKILLS[k]["power"] > 0 and not (u.side == 0 and b.kind == "wreck") and not any(
                        apart(a, q.at) <= far for q in foes):
                    continue
                for c in self._ideas(u, k, a):
                    v = self._worth(u, k, a, c, goad)
                    if v > 0 and base + v > top:
                        best, top = (a, k, c), base + v
        return best

    def _ideas(self, u, k, a):
        """The cells worth trying a skill on."""
        b, s = self.b, SKILLS[k]
        if k in ("blink", "dash"):
            return []                                           # (it walks well enough)
        if k == "leap":
            foes = [q.at for q in b.foes(u.side)]
            return [c for c in b.targets(u, k, a) if any(apart(c, q) == 1 for q in foes)]
        if s["on"] == "thing":
            return b.targets(u, k, a) if any(c in b.field.things for c in b.field.beside(a)) else []
        return b.targets(u, k, a)

    def _worth(self, u, k, a, c, goad):
        b, v = self.b, 0.0
        was, u.at = u.at, a                                     # (so that nobody counts you where you were)
        try:
            effects = b.preview(u, k, c)
        finally:
            u.at = was
        for e in effects:
            q = e.unit
            if q is None:
                if e.opens:
                    v += 14 if b.field.things[e.cell]["kind"] == "cage" else 7
                else:
                    t = THINGS[b.field.things[e.cell]["kind"]]
                    near = [b.who(x) for x in b.field.beside(e.cell)] if t.get("bursts") else []
                    v += (8 + min(e.harm, 30) * 0.8 if t.get("target") else 0.0) + sum(
                        10 if x.side != u.side else -14 for x in near if x is not None)
                continue
            mine = q.side == u.side
            if e.harm > 0:
                hit = min(e.harm, q.hp + q.ward)
                w = hit * (1.0 + 0.4 * (1 - q.hp / q.full)) + (14 if e.kills else 0) + (3 if q.boss else 0)
                if goad is not None and q is goad:
                    w += 25
                if e.back:
                    w = hit * 0.8 + (30 if e.kills else 0)
                v += -1.6 * w if mine else w
                if e.status and not mine and not e.kills:
                    v += {"slow": 2.5, "burning": 5, "poison": 6}.get(e.status[0], 1) * (
                        0.3 if e.status[0] in q.status else 1)
                continue
            if e.harm < 0:
                v += -e.harm * (0.9 if q.hp < q.full * 0.55 else 0.4)
            elif e.ward:
                near = min((apart(x.at, q.at) for x in b.foes(u.side)), default=9)
                v += max(0, 7 - near) * 1.4 if not q.ward else 0
            elif "roused" in e.notes:
                v += q.atk
            elif e.status:
                name, foes = e.status[0], b.foes(u.side)
                spot = a if q is u else q.at
                near = sum(apart(x.at, spot) <= 4 for x in foes)
                v += dict(guard=2.2 * min(3, near), goaded=2.5, rage=5.0 * bool(near), song=2.5 * bool(near),
                          watch=5.0 * (not near and any(apart(x.at, spot) < 10 for x in foes)),
                          hidden=1.5 * near).get(name, 0)
        return v

    def _pull(self, u):
        """How far each cell is from where this unit wants to be."""
        b, f = self.b, self.b.field
        floats = "floats" in u.traits
        foes = [q.at for q in b.foes(u.side)]
        aims = foes
        if u.kind == "folk":
            aims = f.exits
        elif u.side == 1:
            if b.kind == "hold":
                aims = [f.marks[0]] if u.id % 3 else foes
            loose = [q.at for q in b.foes(1) if q.kind == "folk"]
            if loose and u.id % 2:
                aims = loose
        elif b.kind == "seize":
            aims = [f.marks[0]] if len(foes) < 3 or u.kind in ("rogue", "knight") else foes
        elif b.kind in ("rescue", "wreck"):
            left = [c for c, t in f.things.items() if t["kind"] in ("cage", "engine")]
            folk = [q.at for q in b.heroes() if q.kind == "folk"]
            aims = (left or folk or foes) if u.kind != "archer" or not foes else foes + left
        elif b.kind == "hold":
            near = [c for c in foes if apart(c, f.marks[0]) < 7]
            aims = [f.marks[0]] + near
        elif b.kind == "hunt":
            aims = [q.at for q in b.foes(0) if q.boss] + [c for c in foes if apart(c, u.at) < 7]
        out, todo = {}, deque()
        for c in aims:
            out[c] = 0
            todo.append(c)
        while todo:                                             # steps, walking backwards from them
            a = todo.popleft()
            for c in f.beside(a):
                if c in out or f.bars(c, floats) and c not in aims:
                    continue
                up = f.h(a) - f.h(c)
                if a not in aims and not floats and (up > JUMP or -up > DROP):
                    continue
                out[c] = out[a] + 1
                todo.append(c)
        return out


# --------------------------------------------------------------------------- the band, between fights

STAGES = 12
ACTS = ("The Meadow Road", "The High Fells", "The Undercroft")
WEAPONS = ["Worn", "Honest", "Fine", "Masterwork", "Storied"]   # each worth 2 to atk
ARMOUR = ["Patched", "Sound", "Strong", "Knightly", "Storied"]  # each worth 1 to dfn and res, and 3 hp
CHARMS = {
    "boots": dict(title="Seven-mile boots", about="Walks one cell further.", price=220, walk=1),
    "heart": dict(title="Oak heart", about="Ten more health.", price=200, hp=10),
    "tooth": dict(title="Wolf's tooth", about="Hits a little harder.", price=240, atk=2),
    "veil": dict(title="Grey veil", about="Starts every fight behind a ward of ten.", price=260, ward=10),
    "bell": dict(title="Quiet bell", about="Spells slide off it: four more against them.", price=180, res=4),
    "feather": dict(title="Heron feather", about="Deep water and fire can't touch your feet.", price=300, floats=True)}
PRICES = (0, 90, 190, 340, 560)
ROSTER, HIRE = 8, 140
FIRST = ["Wren", "Tamsin", "Corvin", "Isolde", "Bram", "Hesper", "Aldous", "Merrin", "Osric", "Linnet", "Garrick",
         "Sorrel", "Edda", "Piers", "Rowan", "Maud", "Tobias", "Briony", "Jory", "Agnes"]


def due(level):
    """How many skills somebody of a level has learned."""
    return min(TAKEN, sum(level >= n for n in (2, 4, 6)))


def company(picks, level=4, seed=0):
    """A band for one battle, as Units: picks says who, [{"cls": "mage", "skills": ["frost"]}, ...], skills being what
    they've learned (as many as due(level); any left out are chosen for them). ValueError if there's no such thing."""
    if type(level) is not int or not 1 <= level <= 15 or not isinstance(picks, list) or not 1 <= len(picks) <= 8:
        raise ValueError("no band like that")
    rng, out = random.Random(f"company:{seed}"), []
    names = rng.sample(FIRST, len(picks))
    for p, name in zip(picks, names):
        cls, chosen = p["cls"], list(p.get("skills") or [])
        if not isinstance(cls, str) or cls not in CLASSES or len(set(chosen)) != len(chosen) or \
                len(chosen) > due(level) or any(k not in CLASSES[cls]["learns"] for k in chosen):
            raise ValueError("nobody like that")
        chosen += [k for k in CLASSES[cls]["learns"] if k not in chosen][:due(level) - len(chosen)]
        u = Unit(0, cls, (0, 0), level, name, CLASSES[cls]["starts"] + chosen, hero=name, variant=rng.randrange(1000))
        u.atk, u.dfn, u.res = u.atk + 2 * min(4, level // 3), u.dfn + min(4, level // 3), u.res + min(4, level // 3)
        u.full = u.hp = u.full + 3 * min(4, level // 3)         # (what a band has bought by then)
        out.append(u)
    return out


class Warband:
    """Who's with you between fights. heroes: dicts with name, cls, level, xp, skills, weapon, armour (0..4), charm,
    hurt (fights to sit out), kills, look (a seed for the model); picks: who goes next, by name; gold, stage (0 ..
    STAGES), wins, losses, renown."""

    def __init__(self, seed=0):
        self.seed, self.gold, self.stage, self.wins, self.losses, self.felled = seed, 120, 0, 0, 0, 0
        self.crowned = False
        self.charms, self.fallen, self.tries = [], [], 0
        self.mortal = False                                     # whether the fallen are gone for good
        rng = random.Random(f"band:{seed}")
        self.heroes = []
        for cls in ("knight", "archer", "mage", "cleric"):
            self.heroes.append(self._hero(cls, 1, rng))
        self.picks = [h["name"] for h in self.heroes]

    def _hero(self, cls, level, rng):
        used = {h["name"] for h in self.heroes} | set(self.fallen)
        name = rng.choice([n for n in FIRST if n not in used] or FIRST)
        return dict(name=name, cls=cls, level=level, xp=0, skills=list(CLASSES[cls]["starts"]), weapon=0, armour=0,
                    charm=None, hurt=0, kills=0, look=rng.randrange(1000))

    # -- the road

    @property
    def most(self):
        """How many can go at once."""
        return 4 if self.stage < 3 else 5 if self.stage < 8 else 6

    def act(self):
        return min(2, self.stage // 4)

    def offers(self):
        """What there is to do next: a few missions to choose from, or the one that ends an act."""
        if self.stage >= STAGES:
            rng = random.Random(f"more:{self.seed}:{self.stage}:{self.tries}")
            return [self._job(rng, rng.choice(list(KINDS)), 10 + (self.stage - STAGES) // 3) for _ in range(3)]
        rng = random.Random(f"road:{self.seed}:{self.stage}:{self.tries}")
        if self.stage % 4 == 3:
            job = self._job(rng, "hunt")
            if self.stage == STAGES - 1:
                job.update(final=True, title="The Harrow Drake", weight=0.8,
                           about="It's nested on the seat of the old kings. Nobody else is coming.")
            return [job]
        kinds = ["rout", "seize", "rescue", "hold", "wreck"]
        rng.shuffle(kinds)
        if self.stage == 0:
            kinds = ["rout"]
        return [self._job(rng, k) for k in kinds[:3 if self.stage > 1 else 2]]

    def _job(self, rng, kind, level=None):
        themes = (("meadow", "wood"), ("fell", "marsh", "wood"), ("crypt", "marsh", "crypt"))[self.act()]
        if self.stage >= STAGES:
            themes = tuple(THEMES)
        theme = rng.choice(themes)
        level = level or 1 + int(self.stage * 0.72)
        gang = rng.choice(THEMES[theme]["gangs"]) if self.stage else "goblins"
        pay = int(round((70 + 28 * level) * rng.uniform(0.9, 1.15) * dict(hunt=1.6, wreck=1.2).get(kind, 1.0), -1))
        return dict(kind=kind, theme=theme, level=level, gang=gang, seed=rng.randrange(10 ** 6), pay=pay,
                    title=KINDS[kind]["title"], about=KINDS[kind]["about"], place=THEMES[theme]["title"], final=False,
                    weight=0.72 if self.stage == 0 else 1.0)

    # -- who goes

    def fit(self):
        """Those who could go."""
        return [h for h in self.heroes if not h["hurt"]]

    def going(self):
        return [h for h in self.heroes if h["name"] in self.picks and not h["hurt"]][:self.most]

    def pick(self, name, on=True):
        """Puts somebody in or takes them out. Whether they are in now."""
        if not on:
            self.picks = [n for n in self.picks if n != name]
        elif name not in self.picks and len(self.going()) < self.most:
            self.picks.append(name)
        return name in self.picks

    def unit(self, h):
        """A hero as a Unit."""
        u = Unit(0, h["cls"], (0, 0), h["level"], h["name"], h["skills"], hero=h["name"], variant=h["look"])
        charm = CHARMS.get(h["charm"]) or {}
        u.atk += 2 * h["weapon"] + charm.get("atk", 0)
        u.dfn += h["armour"]
        u.res += h["armour"] + charm.get("res", 0)
        u.full += 3 * h["armour"] + charm.get("hp", 0)
        u.hp = u.full
        u.walk += charm.get("walk", 0)
        u.ward = u.ward_full = charm.get("ward", 0)
        if charm.get("floats"):
            u.traits.append("floats")
        return u

    def battle(self, job, level="normal"):
        team = self.going()
        if not team:
            raise ValueError("nobody is fit to go")
        return Battle(job, [self.unit(h) for h in team], level)

    def settle(self, b):
        """What a fight came to, applied: a report with won, reason, pay, chests, xp, levels (names), hurt (names),
        fallen, and what's open now."""
        went = {u.hero: u for u in b.units if u.hero}
        job, won = b.mission, b.won
        gain = 60 + 6 * job["level"] if won else 25
        out = dict(won=won, reason=b.reason, pay=job["pay"] if won else 0, chests=b.taken if won else 0, xp=gain,
                   levels=[], hurt=[], fallen=[], rounds=b.round, crowned=False)
        self.gold += out["pay"] + out["chests"]
        for h in list(self.heroes):
            u = went.get(h["name"])
            if u is None:
                h["hurt"] = max(0, h["hurt"] - 1)
                if not won:
                    continue
                gained = gain // 2                              # (they've been training, they say)
            else:
                gained = gain + 6 * u.kills
                h["kills"] += u.kills
                self.felled += u.kills
                if u.down:
                    if self.mortal:
                        self.heroes.remove(h)
                        self.fallen.append(h["name"])
                        out["fallen"].append(h["name"])
                        if h["charm"]:
                            self.charms.append(h["charm"])
                        continue
                    h["hurt"] = 1
                    out["hurt"].append(h["name"])
            h["xp"] += gained
            while h["xp"] >= self.need(h) and h["level"] < 15:
                h["xp"] -= self.need(h)
                h["level"] += 1
                out["levels"].append(h["name"])
        if won:
            self.wins += 1
            if job.get("final") and not self.crowned:
                self.crowned = out["crowned"] = True
            self.stage += 1
            self.tries = 0
        else:
            self.losses += 1
            self.tries += 1
        while len(self.fit()) < min(3, len(self.heroes)):       # nobody's band goes out alone
            min((h for h in self.heroes if h["hurt"]), key=lambda h: h["hurt"])["hurt"] = 0
        if not self.heroes:
            self.heroes.append(self._hero("knight", max(1, job["level"] - 1), random.Random(self.seed + self.losses)))
        self.picks = [n for n in self.picks if any(h["name"] == n for h in self.heroes)]
        for h in self.fit():                                    # keep the places full
            if len(self.going()) < self.most:
                self.pick(h["name"])
        return out

    @staticmethod
    def need(h):
        return 70 + 14 * h["level"]

    # -- the camp

    def hero(self, name):
        return next(h for h in self.heroes if h["name"] == name)

    def may_learn(self, h):
        """How many skills somebody has yet to choose."""
        return max(0, min(due(h["level"]), len(CLASSES[h["cls"]]["learns"])) - (len(h["skills"]) - 2))

    def learn(self, h, skill):
        if self.may_learn(h) and skill in CLASSES[h["cls"]]["learns"] and skill not in h["skills"]:
            h["skills"].append(skill)
            return True
        return False

    def price(self, h, what):
        """The next weapon or armour for somebody, or None if they have the best there is (or the best on sale)."""
        n = h[what] + 1
        return PRICES[n] if n < len(PRICES) and n <= 1 + self.stage // 3 else None

    def improve(self, h, what):
        price = self.price(h, what)
        if price is None or price > self.gold:
            return False
        self.gold -= price
        h[what] += 1
        return True

    def on_sale(self):
        """The charms at the pedlar's just now."""
        rng = random.Random(f"charms:{self.seed}:{self.stage}")
        return rng.sample(sorted(CHARMS), 3)

    def buy(self, charm):
        if charm not in self.on_sale() or CHARMS[charm]["price"] > self.gold:
            return False
        self.gold -= CHARMS[charm]["price"]
        self.charms.append(charm)
        return True

    def wear(self, h, charm):
        """Gives somebody a charm from the chest (None takes theirs off)."""
        if charm is not None and charm not in self.charms:
            return False
        if h["charm"]:
            self.charms.append(h["charm"])
        if charm is not None:
            self.charms.remove(charm)
        h["charm"] = charm
        return True

    def strangers(self):
        """Who's at the fire, looking for a band: heroes, for HIRE and a bit for each level."""
        rng = random.Random(f"fire:{self.seed}:{self.stage}")
        have = [h["cls"] for h in self.heroes]
        kinds = sorted(CLASSES, key=lambda c: have.count(c) + rng.random() * 0.9)[:2]
        lv = max(1, max(h["level"] for h in self.heroes) - 1)
        out = [self._hero(c, lv, rng) for c in kinds]
        return [h for h in out if h["name"] not in have]

    def fee(self, h):
        return HIRE + 35 * h["level"]

    def hire(self, h):
        if len(self.heroes) >= ROSTER or self.fee(h) > self.gold or any(q["name"] == h["name"] for q in self.heroes):
            return False
        self.gold -= self.fee(h)
        self.heroes.append(h)
        self.pick(h["name"])
        return True

    def ready_up(self, rng=None):
        """Spends what there is and chooses skills, sensibly: for bots and the impatient."""
        rng = rng or random.Random(self.stage)
        for h in self.heroes:
            while self.may_learn(h):
                self.learn(h, next(s for s in CLASSES[h["cls"]]["learns"] if s not in h["skills"]))
        if len(self.heroes) <= self.most:
            for h in self.strangers():
                self.hire(h)
        for what in ("weapon", "armour"):
            for h in self.going():
                self.improve(h, what)

    def to_dict(self):
        keep = {k: v for k, v in self.__dict__.items()}
        return dict(keep, heroes=[dict(h, skills=list(h["skills"])) for h in self.heroes], picks=list(self.picks),
                    charms=list(self.charms), fallen=list(self.fallen))

    @classmethod
    def from_dict(cls, d):
        w = cls(d["seed"])
        w.__dict__.update({k: v for k, v in d.items() if k in w.__dict__})
        w.heroes = [dict(h, skills=list(h["skills"])) for h in d["heroes"]]
        return w
