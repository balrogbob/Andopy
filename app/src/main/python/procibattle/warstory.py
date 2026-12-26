"""Nine missions for procibattle.warfront, three for each people: what happened on Skarnfall. Standard library only.

    from procibattle import warstory
    warstory.MISSIONS                       # [{"id", "people", "title", "brief", "hint", "theme"}, ...] in order
    w = warstory.build("boots", level="normal")     # a World, ready to step; the player is side 0

A mission is an ordinary World: a field made from a seed, some things put on it, goals for the screen, and a story (see
warfront.World._tell) that says things, sends troops and decides who has won. level ("easy", "normal", "hard") changes
how many come and how good the computer's side is. Each can be won: tests/test_warstory.py wins them.
"""
from . import warfield
from .warfront import World

LEVELS = {"easy": 0.7, "normal": 1.0, "hard": 1.35}
BELOW = {"easy": "easy", "normal": "easy", "hard": "normal"}
MISSIONS = [
    dict(
        id="boots", people="compact", title="First Boots", theme="rust",
        brief="Skarnfall was sold to the Compact as rust, ore and silence. Two survey teams have gone quiet in a week. "
        "Set up a post, get the ore moving, and find out what's in the canyon to the south.",
        hint="Riggers build. A barracks makes troopers, and each needs room: depots."),
    dict(
        id="convoy", people="compact", title="The Lost Shift", theme="ash",
        brief="Six riggers walked away from the wreck of their crawler and dug in across the ash. There's no base to "
        "help you, only the squad you have. Find them, and see them back to the lifter.",
        hint="Hold your medics behind the breachers. A trooper's surge gets everybody out of trouble, once."),
    dict(id="ridge", people="compact", title="Hold the Ridge", theme="rust",
         brief="The lifters are coming, and so is everything under the canyon. Keep the post standing until they land.",
         hint="Turrets see what burrows. Riggers mend them while they shoot."),
    dict(
        id="hatch", people="skarn", title="Hatching", theme="verdant",
        brief="Small warm things have put metal on the soft ground, and they sleep in it. We have a heart, a little "
        "ore, and hunger. Eat the metal.",
        hint="Nippers come two at a time. Everything of ours runs faster on the mat, and heals anywhere."),
    dict(
        id="feast", people="skarn", title="The Feast", theme="ash",
        brief="The brood below is starving. It needs four thousand of ore, and the metal ones want the same seams. "
        "Feed it before they learn where the heart is.",
        hint="A second heart feeds twice as fast. A tender makes a building and is gone."),
    dict(
        id="wall", people="skarn", title="Under the Wall", theme="deck",
        brief="Older machines keep a wall across the deck, and the wall drinks from three beacons. Few of us may go, "
        "but we go under. Put out the beacons and the big one can walk in.",
        hint="Lurches strike from under the ground, but spikes see them there: go round, or go together."),
    dict(
        id="core", people="lattice", title="Core Awake", theme="glacier",
        brief="Core restarted after eleven thousand years. Finding: the ice above it is infested. Sum what remains, "
        "and remove it.", hint="Buildings work at half pace out of reach of a beacon. Shields come back if you let them."),
    dict(
        id="truce", people="lattice", title="An Odd Term", theme="verdant",
        brief="The small warm ones offer terms: they hold the west, we hold the north, and nobody asks who was here "
        "first. The brood has two hearts and no terms at all.", hint="The Compact fight beside you. Go when they go."),
    dict(
        id="sum", people="lattice", title="The Last Sum", theme="rust",
        brief="Three hearts beat under the first canyon. While one of them does, it all grows back. This is the last "
        "sum. Show your working.",
        hint="Refractors sweep small ones away, anvils break big ones. Take one heart at a time."),
]
BY_ID = {m["id"]: m for m in MISSIONS}


class _Mission:
    """A mission being put together: steps of the story go by name here, and by number in the World."""

    def __init__(self, seed, size, theme, level, players=2):
        self.f = warfield.generate(seed, players, size, theme)
        self.k, self.level, self.seed = LEVELS[level], level, seed
        self.story, self.names, self.goals = [], {}, []

    def many(self, n):
        return max(1, int(n * self.k + 0.5))

    def then(self, name, when, *do, again=None):
        when = dict(when)
        if "told" in when:
            when["told"] = self.names[when["told"]]
        if "after" in when:
            when["after"] = [self.names[when["after"][0]], when["after"][1]]
        self.names[name] = len(self.story)
        self.story.append(dict(when=when, do=[list(d) for d in do], again=again))

    def goal(self, id, text, **more):
        self.goals.append(dict(id=id, text=text, **more))

    def world(self, sides, settle=(0, ), last=False):
        for s in sides:  # (nobody's told who the computer is but by name)
            s.setdefault("name", None)
        w = World(self.f, sides, self.seed, self.story, self.goals, bases=False, last=last)
        for i in settle:
            w._settle(w.sides[i])
        return w

    def way(self, a, b):
        """The cells of the shortest way on foot from one place to another."""
        f = self.f
        a, b = (int(a[0]), int(a[1])), (int(b[0]), int(b[1]))
        full = {(k["x"] + i, k["y"] + j) for k in f.nodes for i in range(k["w"]) for j in range(k["h"])}
        came, todo = {b: None}, [b]
        for x, y in todo:
            if (x, y) == a:
                break
            for c in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if c not in came and f.inside(*c) and not f.wall[c[1]][c[0]] and c not in full:
                    came[c] = (x, y)
                    todo.append(c)
        out = [a]
        while came.get(out[-1]) is not None:
            out.append(came[out[-1]])
        return out


def _put(w, side, kinds, x, y, tag="", wide=1.0):
    """A crowd of {kind: how many} round a place."""
    i = 0
    for kind, n in kinds.items():
        for _ in range(n):
            w.add(side, kind, x + (i % 5 - 2) * wide, y + (i // 5 - 1) * wide, tag)
            i += 1


def _nest(w, side, x, y, kinds, tag="nest"):
    """A heart's worth of ground: some buildings with a tag, as near to a place as they'll go."""
    out = []
    for kind in kinds:
        best = None
        for j in range(-9, 10):
            for i in range(-9, 10):
                if best is not None and i * i + j * j >= best[0]:
                    continue
                spec = w_spec(kind)
                bx, by = w.spot(kind, x + i, y + j)
                cells = [(a, b) for a in range(bx - 1, bx + spec["w"] + 1) for b in range(by - 1, by + spec["h"] + 1)]
                if all(1 < a < w.n - 2 and 1 < b < w.n -
                       2 and not w.bar[b][a] and w.field.h[b][a] == int(w.field.h[b][a]) and w.lv[b][a] == w.lv[by][bx]
                       for a, b in cells):
                    best = (i * i + j * j, x + i, y + j)
        if best is not None:
            out.append(w.add(side, kind, best[1], best[2], tag))
    return out


def w_spec(kind):
    from .warkinds import BUILDINGS
    return BUILDINGS[kind]


FEW = ["rigger", "trooper", "command", "depot", "pump", "barracks", "turret"]


def _boots(level):
    m = _Mission(31, 56, "rust", level)
    home, far = m.f.starts
    way = m.way(home, far)
    mid, near = way[len(way) // 2], way[int(len(way) * 0.8)]
    m.goal("barracks", "Build a barracks")
    m.then("hello", {"time": 1},
           ["say", "Captain Oduya", "Post is yours. Riggers to the ore first; nothing moves here "
            "without it."])
    m.then("teach", {"time": 14}, ["say", "Captain Oduya", "Then a barracks. I want rifles on the ground before dark."])
    m.then("built", {"has": {"barracks": 1}}, ["goal", "barracks", True],
           ["add", dict(id="squad", text="Train six troopers")],
           ["say", "Sergeant Bray", "Barracks is up. Give me six troopers and I'll go and have a look at that canyon."])
    m.then("squad", {"told": "built", "has": {"trooper": 6}}, ["goal", "squad", True],
           ["add", dict(id="nest", text="Find the survey teams", gone="nest", count=2)],
           ["say", "Sergeant Bray", "That'll do. South and east, both teams went in there. Eyes open."],
           ["light", 0, mid[0], mid[1], 6, 25])
    m.then("sight", {"inside": [mid[0], mid[1], 9]},
           ["say", "Sergeant Bray", "Contact! What in... it's got too many legs. Shoot it!"])
    m.then("raid", {"after": ["built", 120]},
           ["spawn", 1, "nipper", m.many(5), near[0], near[1], ["attack", *home]],
           ["say", "Captain Oduya", "Something's coming up the canyon. Get your people home!"])
    m.then("raid2", {"after": ["built", 300]}, ["spawn", 1, "nipper", m.many(8), near[0], near[1], ["attack", *home]])
    m.then("raid3", {"after": ["built", 480]},
           ["spawn", 1, "nipper", m.many(12), near[0], near[1], ["attack", *home]], again=200)
    m.then("half", {"gone": "nest", "count": 1}, [
        "say", "Doctor Kell", "Those aren't burrows, they're one animal. The "
        "teams' tags are inside it. I'm sorry."
    ])
    m.then("won", {"gone": "nest", "count": 2}, ["goal", "nest", True],
           ["say", "Sergeant Bray", "It's down. Captain... there's more of it. It goes down for miles."])
    m.then("end", {"after": ["won", 5]}, ["win", 0])
    m.then("lost", {"razed": 0}, ["win", 1])
    w = m.world([dict(people="compact", ore=200, limit=FEW), dict(people="skarn")])
    _nest(w, 1, far[0], far[1], ["heart", "pod"], "nest")
    _put(w, 1, {"nipper": m.many(5)}, far[0] - 3, far[1] - 4)
    _put(w, 1, {"nipper": m.many(3)}, *mid)
    return w


def _convoy(level):
    m = _Mission(47, 104, "ash", level)
    a, b = m.f.starts
    way = m.way(a, b)
    at = lambda k: way[min(len(way) - 1, int(len(way) * k))]  # noqa: E731
    m.goal("find", "Find the riggers")
    m.then("hello", {"time": 1}, [
        "say", "Sergeant Bray", "Lifter's down and staying down. No reinforcements, no ore, no "
        "arguments. We walk."
    ])
    for i, (k, kinds) in enumerate(((0.2, {"nipper": 5}), (0.36, {"nipper": 5, "spitter": 2}), (0.52, {"nipper": 9}),
                                    (0.68, {"spitter": 5}), (0.82, {"nipper": 7, "brute": 1}))):
        x, y = at(k)
        m.then(f"ambush{i}", {"inside": [x, y, 7]},
               *[["spawn", 1, kind, m.many(n), *at(k + 0.12), ["attack", x, y]] for kind, n in kinds.items()],
               *([["say", "Sergeant Bray", "They're coming up out of the ground! Backs together!"]] if i == 0 else []))
    x, y = b
    m.then("found", {"inside": [x, y, 8]}, ["goal", "find", True],
           ["add", dict(id="back", text="Bring a rigger back to the lifter")],
           ["spawn", 0, "rigger", 6, x, y, None, "shift"], ["spawn", 0, "medic", 2, x, y + 2, None, ""],
           ["spawn", 0, "trooper", 6, x, y + 2, None, ""],
           ["say", "Rigger Pell", "You came! Nobody said anybody was coming. Tell me the lifter's still there."],
           ["light", 0, a[0], a[1], 7, 60])
    m.then("chase", {"after": ["found", 10]},
           ["spawn", 1, "nipper", m.many(10), b[0], b[1], ["attack", *at(0.7)]],
           ["say", "Sergeant Bray", "Move! It's behind us!"])
    m.then("block", {"after": ["found", 40]},
           ["spawn", 1, "brute", m.many(2), *at(0.35), ["attack", *at(0.6)]],
           ["spawn", 1, "spitter", m.many(3), *at(0.35), ["attack", *at(0.6)]])
    m.then("home", {"told": "found", "inside": [a[0], a[1], 6], "tag": "shift"}, ["goal", "back", True],
           ["say", "Rigger Pell", "I'm never complaining about the canteen again."])
    m.then("end", {"after": ["home", 4]}, ["win", 0])
    m.then("none", {"told": "found", "gone": "shift", "count": 6}, ["goal", "back", False], ["win", 1])
    m.then("lost", {"lost": 0, "time": 1}, ["win", 1])
    w = m.world([dict(people="compact"), dict(people="skarn")], settle=())
    _put(w, 0, {"breacher": 3, "trooper": 10, "lancer": 2, "medic": 2}, a[0], a[1])
    _put(w, 1, {"nipper": m.many(3)}, *at(0.45))
    return w


def _ridge(level):
    m = _Mission(12, 72, "rust", level)
    home, far = m.f.starts
    way = m.way(home, far)
    near = way[int(len(way) * 0.62)]
    until = 720
    m.goal("hold", "Hold until the lifters land", until=until)
    m.then("hello", {"time": 1}, ["say", "Captain Oduya", "Twelve minutes to the lifters. Dig in, and don't be brave."])
    waves = [(120, {"nipper": 4}), (200, {"nipper": 7}), (290, {"nipper": 8, "spitter": 2}),
             (370, {"gnat": 3, "nipper": 8}), (450, {"brute": 2, "nipper": 10, "spitter": 4}),
             (530, {"gnat": 5, "spitter": 6}), (600, {"brute": 4, "nipper": 14, "spitter": 5}),
             (660, {"leviathan": 1, "nipper": 12, "spitter": 6})]
    for i, (t, kinds) in enumerate(waves):
        do = [["spawn", 1, k, m.many(n), *near, ["attack", *home]] for k, n in kinds.items()]
        if i == 3:
            do.append(["say", "Sergeant Bray", "They fly. Of course they fly."])
        if i == 7:
            do.append(
                ["say", "Doctor Kell", "That one's bigger than the crawler. Captain, that one's bigger than the post!"])
        m.then(f"wave{i}", {"time": t}, *do)
    m.then("warn", {"time": 112}, ["say", "Sergeant Bray", "Ground's shaking. Here's the first of them."])
    m.then("soon", {"time": until - 60}, ["say", "Captain Oduya", "One minute! Burn everything you have!"])
    m.then("won", {"time": until}, ["goal", "hold", True], ["win", 0])
    m.then("lost", {"razed": 0}, ["win", 1])
    limit = [
        "rigger", "trooper", "breacher", "lancer", "medic", "skiff", "strider", "command", "depot", "pump", "barracks",
        "armoury", "turret", "works", "weapons", "plating", "surge"
    ]
    w = m.world([dict(people="compact", ore=350, gas=100, limit=limit), dict(people="skarn")])
    _nest(w, 0, home[0], home[1], ["barracks"], "")
    _put(w, 0, {"trooper": 5, "medic": 1}, home[0] + 4, home[1] + 5)
    return w


def _hatch(level):
    m = _Mission(8, 56, "verdant", level)
    home, far = m.f.starts
    m.goal("eat", "Eat all of the metal")
    m.then("hello", {"time": 1}, ["say", "The brood", "We are few. Grow a clutch. Grow teeth."])
    m.then("teeth", {"has": {"clutch": 1}}, ["say", "The brood", "Good. Now pods, and many small ones. Many."])
    m.then("smell", {"time": 90}, ["say", "The brood", "We smell them. South and east. They hum."],
           ["light", 0, far[0], far[1], 8, 20])
    m.then("won", {"razed": 1}, ["goal", "eat", True], ["say", "The brood", "Bitter. But there was a lot of it."])
    m.then("end", {"after": ["won", 4]}, ["win", 0])
    m.then("lost", {"razed": 0}, ["win", 1])
    limit = [
        "tender", "nipper", "spitter", "brute", "heart", "pod", "siphon", "clutch", "gland", "maw", "weapons", "plating"
    ]
    w = m.world([
        dict(people="skarn", ore=150, limit=limit),
        dict(people="compact", ai=BELOW[level], limit=FEW, name="Survey post")
    ], settle=(0, 1))
    return w


def _feast(level):
    m = _Mission(19, 72, "ash", level)
    home, far = m.f.starts
    much = int(4000 * (0.85 if level == "easy" else 1.0))
    m.goal("feed", f"Bring home {much} ore", ore=1, count=much)
    m.then("hello", {"time": 1}, ["say", "The brood", "Below, they are thin. Bring ore. Bring all of it."])
    m.then("half", {"ore": much // 2}, ["say", "The brood", "They stir. They want more. They always want more."])
    m.then("won", {"ore": much}, ["goal", "feed", True], ["say", "The brood", "Listen. All of them are awake."])
    m.then("end", {"after": ["won", 4]}, ["win", 0])
    m.then("lost", {"razed": 0}, ["win", 1])
    limit = [
        "tender", "nipper", "spitter", "brute", "lurch", "gnat", "heart", "pod", "siphon", "clutch", "gland", "maw",
        "warren", "spire", "weapons", "plating", "burrow", "frenzy"
    ]
    return m.world([dict(people="skarn", ore=100, limit=limit),
                    dict(people="compact", ai=level, name="Mining post")], settle=(0, 1))


def _wall(level):
    m = _Mission(25, 96, "deck", level)
    a, b = m.f.starts
    way = m.way(a, b)
    at = lambda k: way[min(len(way) - 1, int(len(way) * k))]  # noqa: E731
    m.goal("beacons", "Put out three beacons", gone="beacon", count=3)
    m.then("hello", {"time": 1}, ["say", "The brood", "Under. Always under. Their eyes are in the tall ones."])
    for i in (1, 2):
        m.then(f"out{i}", {"gone": "beacon", "count": i}, ["spawn", 0, "nipper", 6, *a, ["attack", *at(0.2 + 0.2 * i)]],
               ["spawn", 0, "lurch", 2, *a, ["move", *at(0.2 + 0.2 * i)]],
               ["say", "The brood", ("One is dark. More of us come.", "Two are dark. They are afraid now.")[i - 1]])
    m.then("open", {"gone": "beacon", "count": 3}, ["goal", "beacons", True],
           ["add", dict(id="vault", text="Break the vault", gone="vault", count=1)],
           ["spawn", 0, "leviathan", 1, *a, ["attack", *at(0.6)]], ["spawn", 0, "spitter", 6, *a, ["attack", *at(0.6)]],
           ["say", "The brood", "The wall sleeps. The big one walks."], ["light", 0, b[0], b[1], 6, 30])
    m.then("won", {"gone": "vault"}, ["goal", "vault", True],
           ["say", "The brood", "Inside, a cold light. It is waking up."])
    m.then("end", {"after": ["won", 4]}, ["win", 0])
    m.then("lost", {"lost": 0, "time": 1}, ["win", 1])
    w = m.world([dict(people="skarn", limit=[]), dict(people="lattice", name="The wall")], settle=())
    w.sides[0].known["burrow"] = 1
    _put(w, 0, {"nipper": 8, "lurch": 5, "spitter": 4}, *a)
    for k, guard in ((0.36, {"sentinel": 2}), (0.58, {"sentinel": 2, "arcer": 1}), (0.78, {"sentinel": 4, "arcer": 2})):
        x, y = at(k)
        _nest(w, 1, x, y, ["beacon"], "beacon")
        _nest(w, 1, x + 1, y + 1, ["spike"] * (1 if k < 0.5 else m.many(1.5)), "")
        _put(w, 1, {n: m.many(v) for n, v in guard.items()}, x, y)
    _nest(w, 1, b[0], b[1], ["vault", "spike", "spike"], "vault")
    for t in w.of(1, "spike"):
        t.tag = ""
    _put(w, 1, {"sentinel": m.many(3), "arcer": m.many(2), "anvil": 1}, *b)
    for k in (0.25, 0.47, 0.68):  # and those that walk about between them
        _put(w, 1, {"sentinel": m.many(2)}, *at(k))
        w.order(1, [u.id for u in w.units(1)][-m.many(2):], ["patrol", *at(k + 0.1)])
    return w


def _core(level):
    m = _Mission(6, 56, "glacier", level)
    home, far = m.f.starts
    m.goal("sum", "Remove the brood from the ice")
    m.then("hello", {"time": 1}, ["say", "The core", "Eleven thousand years. Eight motes. It is sufficient."])
    m.then("beacon", {"has": {"beacon": 1}},
           ["say", "The core", "Beacon linked. Build within its reach, and leave by any "
            "beacon you choose."])
    m.then("noise", {"time": 150}, ["say", "The core", "Movement below the ice. They have noticed the light."])
    m.then("won", {"razed": 1}, ["goal", "sum", True],
           ["say", "The core", "Remainder: zero. Surface: occupied. By whom?"])
    m.then("end", {"after": ["won", 4]}, ["win", 0])
    m.then("lost", {"razed": 0}, ["win", 1])
    limit = [
        "mote", "sentinel", "arcer", "mirror", "core", "beacon", "well", "forge", "prism", "spike", "weapons",
        "plating", "step", "lathe", "refractor", "eye", "anvil"
    ]
    return m.world(
        [dict(people="lattice", ore=150, limit=limit),
         dict(people="skarn", ai=BELOW[level], name="The brood")], settle=(0, 1))


def _truce(level):
    m = _Mission(14, 80, "verdant", level, 4)
    m.goal("hearts", "Leave the brood nothing")
    m.goal("keep", "The Compact must not be lost")
    m.then("hello", {"time": 1}, ["say", "Captain Oduya", "I never thought I'd say this to a building. Good luck."],
           ["say", "The core", "Luck is a rounding error. Proceed."])
    m.then("won", {"razed": 1, "time": 5}, ["say", "Captain Oduya", "One down."])
    m.then("both", {"told": "won", "razed": 2}, ["goal", "hearts", True], ["goal", "keep", True],
           ["say", "Captain Oduya", "That's both. So. What happens to the terms now?"])
    m.then("end", {"after": ["both", 4]}, ["win", 0])
    m.then("friend", {"razed": 3}, ["goal", "keep", False], ["win", 1])
    m.then("lost", {"razed": 0}, ["win", 1])
    foe = BELOW[level]
    return m.world([
        dict(people="lattice", team=0, start=0),
        dict(people="skarn", ai=foe, team=1, start=1, name="First heart"),
        dict(people="skarn", ai=foe, team=1, start=2, name="Second heart"),
        dict(people="compact", ai="hard", team=0, start=3, name="Captain Oduya")
    ], settle=(0, 1, 2, 3))


def _sum(level):
    m = _Mission(33, 80, "rust", level, 4)
    f = m.f
    home, others = f.starts[0], f.starts[1:]
    m.goal("hearts", "Stop three hearts", gone="heart", count=3)
    m.then("hello", {"time": 1}, ["say", "The core", "Three hearts. Three terms. Begin with the nearest."])
    for i, (x, y) in enumerate(others):
        m.then(f"grow{i}", {"time": 200 + 45 * i},
               ["spawn", 1, "nipper", m.many(5), x, y + 4, ["attack", *home]], again=210)
        m.then(f"grow{i}b", {"time": 420 + 50 * i},
               ["spawn", 1, "spitter", m.many(3), x, y + 4, ["attack", *home]],
               ["spawn", 1, "brute", m.many(1), x, y + 4, ["attack", *home]], again=260)
    m.then("one", {"gone": "heart", "count": 1}, ["say", "The core", "One. The others beat faster."])
    m.then(
        "two", {"gone": "heart", "count": 2},
        ["say", "The brood", "Cold light. We remember you. We were here when you "
         "went out."],
        ["spawn", 1, "leviathan", m.many(1), others[1][0], others[1][1] - 4, ["attack", *home]])
    m.then("won", {"gone": "heart", "count": 3}, ["goal", "hearts", True],
           ["say", "The core", "Sum complete. It is quiet. Query: is this what was wanted?"])
    m.then("end", {"after": ["won", 6]}, ["win", 0])
    m.then("lost", {"razed": 0}, ["win", 1])
    w = m.world([dict(people="lattice", ore=400, gas=100), dict(people="skarn", name="The hearts")])
    for i, (x, y) in enumerate(others):
        _nest(w, 1, x, y, ["heart"], "heart")
        _nest(w, 1, x, y, ["maw"] * m.many(2) + ["pod", "clutch"], "")
        _put(w, 1, {"nipper": m.many(5), "spitter": m.many(3), "brute": 1 + i // 2}, x, y + 4)
    return w


_MAKERS = dict(boots=_boots, convoy=_convoy, ridge=_ridge, hatch=_hatch, feast=_feast, wall=_wall, core=_core,
               truce=_truce, sum=_sum)


def build(id, level="normal"):
    """A mission as a World."""
    if id not in _MAKERS or level not in LEVELS:
        raise ValueError(f"no mission {id!r} at level {level!r}")
    w = _MAKERS[id](level)
    w._joined()                                         # (what's been put there sees, and links up)
    w._look()
    w._sum()
    return w
