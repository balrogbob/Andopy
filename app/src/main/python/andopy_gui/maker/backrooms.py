"""The backrooms mode's rules (mode "backrooms"), over procibattle's backrooms: each stage is a way down through levels
that have no end and shift behind your back, and a way out of the last of them.

    st = backrooms.settings(project)            # the project's "backrooms" part, defaults filled in
    spec = st["wanders"][0]                     # project.DEFAULTS_BACKROOMS_WANDER says what one may have
    run = backrooms.Run(spec, clock=hours)      # somebody in there: where they are, what they carry, what's after them
    run.step(dt, (dx, dz), fast=False)          # a moment of it; run.events then has what came of it
    run.aim(eye, way), run.press(it)            # what they could use, and using it
    run.kept()                                  # what's saved: the player and how far they've got, and their bases

It knows nothing of screens or headsets, so that all of it can be played by a test. Places are metres, +Y up; yaw and
pitch are radians, and nought looks along -Z.

THE CLOCK is one function that gives hours since 1970, UTC: a level is another place when so many of them have gone by,
whether or not anybody was playing. hours() reads the computer's; whoever plays with friends hands everyone the host's.
"""
import json
import math
import time

import numpy as np

from andopy_gui.maker import project as proj
from procibattle import backrooms as B
from procibattle.noise import rng_for

TALL, LOW = 1.62, 0.95                          # the eyes' height, standing and crouched
WIDE = 0.24                                     # how wide somebody is
WALK, FAST, CREEP = 2.1, 4.1, 1.05              # metres a second
WIND = 7.0                                      # seconds one can run for
NOISE = {"creep": 1.6, "walk": 5.0, "run": 11.0, "throw": 13.0, "work": 9.0, "door": 4.0, "drawers": 3.0, "swim": 5.0}
TORCH = 260.0                                   # seconds a battery lasts
HEAVE = 0.25                                    # how far over the water a brink may be to be got up on
BREATH = 28.0                                   # seconds under water
GOALS = {"escape": "Get out", "find": "Find things", "survive": "Last so long"}
EXITS = ("door", "lift", "front", "hatch", "stairs")
WORKS = ("valve", "switch", "bell")
WAYS = ("funrooms", "poolrooms", "street")
TAKEN = ("battery", "drink", "note", "loose", "anchor", "key", "find")
BAG = {"battery": 5, "drink": 4, "key": 3, "anchor": 3}
GONE = 1.3                                      # seconds in over one's head in the balls, and the playrooms have one
SECONDS = {"valve": 1.8, "switch": 0.35, "bell": 0.12, "door": 0.9, "lift": 1.1, "front": 1.0, "hatch": 1.2,
           "room_door": 0.55, "drawers": 0.45, "locker": 0.4, "gate": 0.8, "funrooms": 0.8, "poolrooms": 0.1,
           "street": 0.9}
WORDS = {"door": "open the door", "lift": "call the lift", "front": "open the doors", "hatch": "climb the ladder",
         "stairs": "climb the stairs", "valve": "hold to turn the wheel", "switch": "throw the switch",
         "bell": "ring the bell", "locker": "hide", "room_door": "open the door", "drawers": "open the drawer",
         "gate": "open the gate", "battery": "take the batteries", "drink": "take the drink", "note": "read the note",
         "anchor": "take the anchor", "key": "take the key", "find": "take it", "funrooms": "open the painted door",
         "poolrooms": "step through", "ladder": "climb out", "slide": "crawl into the slide",
         "street": "open the front door", "hub": "step through"}
SHORT = 3                                       # how many chunks off the way out of an unnumbered place is, at most
INSIDE = 1000                                   # added to a drawer's number: what was in it
PLACES = {"funrooms": "playrooms", "poolrooms": "pools"}     # which level a hidden way leads to: the street isn't one


def hours():
    """THE clock, unless a game's given another: hours since 1970, UTC."""
    return time.time() / 3600.0


def settings(project):
    return proj.backrooms_settings(project)


def key(spec):
    """What a saved game has to have in common with this one to be gone on with."""
    return json.dumps([spec[k] for k in ("seed", "levels", "goal", "count", "minutes")], sort_keys=True)


def levels(spec):
    return [n for n in spec["levels"] or B.ORDER if n in B.LEVELS]


def words(spec):
    """What there is to do, in a few words."""
    n = len(levels(spec))
    if spec["goal"] == "find":
        return f"Find {spec['count']} lost things, and then a way out"
    if spec["goal"] == "survive":
        return f"Last {spec['minutes']} minutes"
    return f"{n} levels down, and out" if n > 1 else "Find the way out"


def par(spec):
    """Minutes for the star."""
    if spec["par"]:
        return float(spec["par"])
    if spec["goal"] == "find":
        return 4.0 * spec["count"]
    return sum(3.0 + 1.6 * B.level(n).need for n in levels(spec)) * (0.55 + 0.15 * spec["size"])


class Thing:
    """Something that lies or flies about by itself: thrown, put down, or left."""

    def __init__(self, kind, p, v=(0.0, 0.0, 0.0), which=0):
        self.kind, self.p, self.v, self.which = kind, np.array(p, float), np.array(v, float), int(which)
        self.yaw, self.spin, self.still = 0.0, float(np.linalg.norm(self.v)) * 1.5, not np.any(self.v)
        self.anchor = None                      # an anchor's: the world's, that it holds still

    def kept(self):
        return {"kind": self.kind, "p": [round(float(q), 3) for q in self.p], "which": self.which}


class Use:
    """What a player could use now. what: "spot" or "thing"; kind; at: where a hand would take it; words."""

    def __init__(self, kind, at, words_, chunk=None, spot=None, thing=None, inside=False):
        self.kind, self.at, self.words = kind, np.array(at, float), words_
        self.chunk, self.spot, self.thing, self.inside = chunk, spot, thing, inside

    @property
    def id(self):
        return (self.chunk, self.spot["id"]) if self.spot is not None else None


def frame_of(world, chunk, spot):
    """A spot's own frame in the world: a 4x4 matrix."""
    m = B.things.frame(spot)
    s = B.N * world.cell
    m[:3, 3] += (chunk[0] * s, 0.0, chunk[1] * s)
    return m


class Run:
    """See the module's doc. state: "in", "won", "lost", "funrooms" (down the slide) or "aside" (out of it all by
    another way than the way out: to says which, "playrooms" or "pools" by the arch there, or "street"). hub: whether
    there's a hub, and a street of houses, for those ways to lead to. start: "funrooms" or "poolrooms", if it's
    to begin there."""

    def __init__(self, spec, clock=None, kept=None, start=None, hub=False):
        self.hub, self.to, self._clear = bool(hub and spec["hub"]), None, False
        self.spec, self.clock = spec, clock or hours
        self.ask = lambda die, live: die()      # (a game's: whether a nickel's spent on it: andopy_gui.prizes)
        self.order = levels(spec)
        self.state, self.why, self.events, self.noises = "in", "", [], []
        self.took, self.chances, self.caught = 0.0, int(spec["chances"]), 0
        self.bag = {"battery": 1, "drink": 0, "key": 0, "anchor": 1 if spec["anchor_first"] else 0}
        self.hand = None                        # a loose thing one's carrying: which
        self.battery, self.torch = 1.0, False
        self.nerves, self.wind, self.breath = 1.0, 1.0, 1.0
        self.found, self.read = 0, []
        self.bases, self.left = {}, {}          # a level's name -> the bases there; where one was in it
        self.index, self.visits, self.back = 0, 0, None
        self.level = self.world = None
        self.next = None                        # the level one's on the way to, till enter() is called
        if kept is not None:
            self._load(kept)
        else:
            self.enter(PLACES[start] if PLACES.get(start) in B.LEVELS else self.order[0])

    # -- getting about between levels ---------------------------------------------------------------------------------
    def say(self, text):
        self.events.append(("say", text))

    def sound(self, name, volume=0.8, at=None, pitch=1.0):
        self.events.append(("sound", name, volume, at, pitch))

    def noise(self, kind, at=None):
        """A noise that whoever lives there may hear."""
        x, z = (self.x, self.z) if at is None else at
        self.noises.append((x, z, NOISE[kind]))

    def _world(self, name):
        spec = self.spec
        ways = [w for w in WAYS if (self.hub if w == "street" else PLACES[w] in B.LEVELS and (
            w != "funrooms" or spec["funrooms"]))]
        level = B.level(name)
        return B.World(
            name, seed=int(spec["seed"]),
            clock=self.clock, period=float(spec["hours"]),
            cell=float(spec["cell"]),
            luck=float(spec["luck"]) / 100.0 if level.number is not None else 0.0,
                       size=int(spec["size"]) if level.number is not None else min(SHORT, int(spec["size"])),
            ways=ways, light=float(spec["light"]),
            items=float(spec["items"]),
            anchors=float(spec["anchors"]))

    def enter(self, name, spot=None):
        """Into a level. spot: (x, z, yaw) to come out at, or as near as there's floor."""
        if self.world is not None:
            self._put_by()
        self.level, self.world, self.next = B.level(name), self._world(name), None
        self.visits += 1
        if name in self.order:
            self.index = self.order.index(name)
        self.rng = rng_for("backrooms-run", self.spec["seed"], name, self.visits)
        self.k, self.going, self.taken, self.lying = {}, {}, {}, []
        self.lurkers, self.wait = [], self.rng.uniform(18, 35)
        self.works, self.power, self.lamps, self.outage = 0, False, 1.0, self.rng.uniform(60, 130)
        self.age, self.hidden, self.shut = 0.0, None, 0.0
        self.crouched, self.y, self.rise, self.swims, self.under = False, 0.0, 0.0, False, False
        self.stride, self.light, self._look, self.since = 0.0, 0.5, 0.0, 0.0
        self.pitch = 0.0
        for b in self.bases.pop(name, []):
            self._rebuild(b)
        w = self.world
        w.walk([(spot[0], spot[1])] if spot is not None else [(0.1, 0.1)])
        if spot is None:
            self.x, self.z, self.yaw = B.start(w)
        else:
            self.x, self.z = self._free(spot[0], spot[1])
            self.yaw = spot[2]
        if spot is not None:
            self.x, self.z = self._dry(self.x, self.z)
        self.y, self.buried = w.floor(self.x, self.z), 0.0
        self.safe, self._clear = (self.x, self.z), False
        self._ask()
        self.events.append(("level", name))

    def _free(self, x, z):
        """The nearest floor to a place that one can stand on."""
        c, w = self.world.cell, self.world
        i, j = math.floor(x / c), math.floor(z / c)
        for r in range(0, B.N):
            best = None
            for a in range(-r, r + 1):
                for b in range(-r, r + 1):
                    if max(abs(a), abs(b)) == r and not w.solid((i + a + 0.5) * c, (j + b + 0.5) * c):
                        q = ((i + a + 0.5) * c, (j + b + 0.5) * c)
                        d = math.hypot(q[0] - x, q[1] - z)
                        if best is None or d < best[0]:
                            best = (d, q)
            if best is not None:
                return (x, z) if r == 0 else best[1]
        return x, z

    def _dry(self, x, z):
        """The nearest place to one that isn't in among the balls, where there are any: nobody comes to in those."""
        w, balls = self.world, self.level.balls
        if balls is None or w.floor(x, z) > balls:
            return x, z
        c = w.cell
        i, j = math.floor(x / c), math.floor(z / c)
        spots = [((i + a + 0.5) * c, (j + b + 0.5) * c) for a in range(-B.N, B.N + 1) for b in range(-B.N, B.N + 1)]
        for q in sorted(spots, key=lambda q: math.hypot(q[0] - x, q[1] - z)):
            if not w.solid(*q) and w.floor(*q) > balls:
                return q
        return x, z

    def _ask(self):
        """Sees that what's needed next is somewhere to be found."""
        w, L = self.world, self.level
        want = ["work"] if L.work and self.works < L.need else ["exit"]
        if self.spec["goal"] == "find" and self.found < self.spec["count"] and L.number is not None:
            want.append("find")
        if self.hub and L.name in PLACES.values():
            want.append("hub")
        have = {g["kind"] for g in w.goals}
        for kind in want:
            if kind not in have:
                self._want(kind, max(1, w.size - (1 if kind == "work" and self.works else 0)))
                self.age = 0.0

    def _want(self, kind, far):
        """Has something put somewhere. (The chunk's made again for it: what had been done there is no more.)"""
        self._forget(self.world.ask(kind, far, self._stay()))

    def _forget(self, c):
        self.taken.pop(c, None)
        self.k = {i: k for i, k in self.k.items() if i[0] != c}
        self.going = {i: k for i, k in self.going.items() if i[0] != c}

    def _stay(self):
        """The chunks near enough to be seen: nothing is changed there."""
        x, z = self.world.at(self.x, self.z)
        return [c for c in self.world.recipes if max(abs(c[0] - x), abs(c[1] - z)) <= 2]

    def leave(self, to, spot=None):
        """Out of this level: into another, when the eyes have shut."""
        if self.next is None:
            self.next, self.shut = (to, spot), 1.0
            self.lurkers = []

    def out(self):
        """The way on is open, and taken."""
        L = self.level
        if self.next is not None or self.state != "in":
            return
        self.sound("quest_complete" if L.number is not None and self._last() else "discovery", 0.5)
        if L.exit_words:
            self.say(L.exit_words)
        if L.number is None and L.name not in self.order:            # back to where one came from, or a level on
            name, spot = self.back or (self.order[self.index], None)
            self.leave(name, spot)
        elif self._last():
            self.state, self.shut = "won", 1.0
            self.events.append(("won", ))
        else:
            self.leave(self.order[(self.index + 1) % len(self.order)])

    def _last(self):
        """Whether the next way out is the way out."""
        g = self.spec["goal"]
        if g == "find":
            return self.found >= self.spec["count"]
        return g == "escape" and self.index + 1 >= len(self.order)

    def aside(self, way):
        """Through a hidden way, into a place that has no number."""
        back = self.level.name, (self.x, self.z, self.yaw + math.pi)
        self.back = back
        self.leave(PLACES[way])

    def through(self, chunk, spot, to):
        """Out of all this, for now, by an arch or the front door: whoever comes back to it stands before that again,
        with their back to it."""
        if self.state != "in" or self.next is not None or not self.hub:
            return
        m = frame_of(self.world, chunk, spot)
        self.x, self.z = (float(q) for q in (m[:3, :3] @ (0.0, 0.0, 1.5) + m[:3, 3])[[0, 2]])
        self.y, self.yaw, self.pitch = self.world.floor(self.x, self.z), spot["yaw"] + math.pi, 0.0
        self.k.pop((chunk, spot["id"]), None)
        self.state, self.to, self.shut = "aside", to, 1.0
        self.sound("discovery", 0.5)
        self.events.append(("aside", to))

    def _arches(self, head):
        """Whether one has walked into an arch, having stood before it."""
        x, z = self.x + head[0], self.z + head[1]
        for chunk, spot, _ in self.world.near(x, z, 1.3):
            if spot["kind"] == "hub":
                q = np.linalg.inv(frame_of(self.world, chunk, spot)) @ (x, self.y, z, 1.0)
                if abs(q[0]) < 0.72 and q[2] < 0.42:
                    if self._clear:
                        self.through(chunk, spot, self.level.name)
                    return
        self._clear = True

    # -- what's kept --------------------------------------------------------------------------------------------------
    def _bases(self):
        """The bases in this level as plain numbers, with what's lying about in them."""
        out = []
        for a in self.world.anchors:
            mine = self.world.pinned(a)
            b = self.world.base(a)
            b["taken"] = [[*c, sorted(self.taken[c])] for c in sorted(mine) if self.taken.get(c)]
            b["open"] = [[*c, i, round(k, 3)] for (c, i), k in sorted(self.k.items()) if c in mine and k > 0]
            b["lying"] = [t.kept() for t in self.lying if self.world.at(t.p[0], t.p[2]) in mine and t.anchor is None]
            b["y"] = next((float(t.p[1]) for t in self.lying if t.anchor is a), 0.0)
            out.append(b)
        return out

    def _rebuild(self, b):
        a = self.world.rebuild(b)
        t = Thing("anchor", (a["x"], b.get("y", 0.0), a["z"]))
        t.anchor = a
        self.lying.append(t)
        self._as_left(b)

    def _as_left(self, b):
        for x, z, ids in b.get("taken", ()):
            self.taken.setdefault((x, z), set()).update(ids)
        for x, z, i, k in b.get("open", ()):
            self.k[(x, z), i] = k
            p = self.world.plan(x, z)
            if p is not None and k > 0.5 and i < len(p.spots):
                self._bar(p, p.spots[i], False)
        for q in b.get("lying", ()):
            self.lying.append(Thing(q["kind"], q["p"], which=q["which"]))

    def _put_by(self):
        got = self._bases()
        if got:
            self.bases[self.level.name] = got

    def kept(self):
        """Plain data to go on from. Of the level itself there's only which shift each of the nearest chunks was made
        in, for whoever's back before it shifts again."""
        w = self.world
        x, z = w.at(self.x, self.z)
        near = [c for c in sorted(w.recipes) if max(abs(c[0] - x), abs(c[1] - z)) <= 2]
        here = {"chunks": [[*c, dict(w.recipes[c])] for c in near],
                "taken": [[*c, sorted(self.taken[c])] for c in near if self.taken.get(c)],
                "open": [[*c, i, round(k, 3)] for (c, i), k in sorted(self.k.items()) if c in near and k > 0],
                "lying": [t.kept() for t in self.lying if w.at(t.p[0], t.p[2]) in near and t.anchor is None]}
        level, spot = self.level.name, [round(self.x, 3), round(self.z, 3), round(self.yaw, 4)]
        if self.next is not None and self.next[0] != level:          # on the way: there already, as good as
            level, spot, here = self.next[0], self.next[1], None
        return {"key": key(self.spec), "level": level, "spot": list(spot) if spot is not None else None,
                "shift": w.shift, "here": here, "index": self.index, "visits": self.visits,
                "back": [self.back[0], list(self.back[1])] if self.back else None, "bag": dict(self.bag),
                "hand": self.hand, "battery": self.battery, "torch": self.torch, "nerves": self.nerves,
                "took": self.took, "chances": self.chances, "caught": self.caught, "found": self.found,
                "read": list(self.read), "works": self.works if here else 0, "power": self.power and bool(here),
                "goals": [[g["kind"], *g["at"]] for g in w.goals] if here else [],
                "bases": {**self.bases, **({self.level.name: self._bases()} if w.anchors else {})}}

    def _load(self, d):
        for k in ("index", "visits", "hand", "battery", "torch", "nerves", "took", "chances", "caught", "found"):
            setattr(self, k, d[k])
        self.bag.update(d["bag"])
        self.read = list(d["read"])
        self.back = (d["back"][0], tuple(d["back"][1])) if d["back"] else None
        self.bases = {k: list(v) for k, v in d["bases"].items()}
        name, here = d["level"] if d["level"] in B.LEVELS else self.order[0], d["here"]
        same = here is not None and d["shift"] == int(self.clock() // float(self.spec["hours"]))
        ask, self._ask = self._ask, lambda: None         # (what's been asked for is known already)
        world = self._world
        if here is not None:
            def with_goals(n):
                w = world(n)
                w.goals = [{"kind": g[0], "at": (g[1], g[2])} for g in d["goals"]]
                if same:                                 # it hasn't shifted: just as it was left
                    for x, z, r in here["chunks"]:
                        w.accept((x, z), dict(r))
                return w
            self._world = with_goals
        try:
            self.enter(name, tuple(d["spot"]) if d["spot"] else None)
        finally:
            self._ask, self._world = ask, world
        self.works, self.power = d["works"], d["power"]
        if same:
            pinned = self.world.pinned()
            self._as_left({"taken": here["taken"], "open": here["open"],
                           "lying": [q for q in here["lying"] if self.world.at(q["p"][0], q["p"][2]) not in pinned]})
        self._ask()

    # -- what can be used ---------------------------------------------------------------------------------------------
    @property
    def eye(self):
        """Where one's eyes are."""
        return np.array((self.x, self.y + (LOW if self.crouched else TALL), self.z))

    def ahead(self):
        c = math.cos(self.pitch)
        return np.array((-math.sin(self.yaw) * c, math.sin(self.pitch), -math.cos(self.yaw) * c))

    def usable(self, x, z, far=2.4):
        """[Use] of everything near a place."""
        out = []
        for chunk, spot, at in self.world.near(x, z, far):
            kind, i = spot["kind"], (chunk, spot["id"])
            if spot["id"] in self.taken.get(chunk, ()):
                continue
            k = self.k.get(i, 0.0)
            if kind in TAKEN:
                out.append(Use(kind, (at[0], at[1] + 0.05, at[2]),
                           self._words(kind, spot.get("which", 0)), chunk, spot))
                continue
            if kind == "ladder" and self.world.depth(self.x, self.z) < 0.5:
                continue                                 # (one's out already)
            hold = B.things.HOLD.get(kind)
            if hold is None or kind in WORKS and k >= 1 or kind == "ghost":
                continue
            m = frame_of(self.world, chunk, spot)
            if kind == "drawers" and k > 0.8:
                holds = spot.get("holds")
                if holds and spot["id"] + INSIDE not in self.taken.get(chunk, ()):
                    out.append(Use(holds, m[:3, :3] @ (0.0, 0.80, 0.30) + m[:3, 3],
                                   self._words(holds, spot.get("which", 0)), chunk, spot, inside=True))
                else:
                    out.append(Use(kind, m[:3, :3] @ hold + m[:3, 3], "shut the drawer", chunk, spot))
                continue
            said = "shut the door" if kind == "room_door" and k > 0.5 else WORDS[kind]
            out.append(Use(kind, m[:3, :3] @ self.handle(kind, k, hold) + m[:3, 3], said, chunk, spot))
        for t in self.lying:
            if t.still and (t.p[0] - x) ** 2 + (t.p[2] - z) ** 2 < far * far:
                out.append(Use(t.kind, t.p + (0, 0.05, 0), self._words(t.kind, t.which), thing=t))
        return out

    @staticmethod
    def handle(kind, k, hold=None):
        """Where a hand has hold of something that's open (or turned) so far, in the spot's own frame."""
        hold = np.array(B.things.HOLD[kind] if hold is None else hold, float)
        if kind in ("valve", "bell") or k <= 0:
            return hold
        a, b = B.things.pose(kind, 0.0), B.things.pose(kind, k)
        return (b @ np.linalg.inv(a) @ np.append(hold, 1.0))[:3]

    def _words(self, kind, which):
        return f"pick up the {B.things.LOOSE[which % len(B.things.LOOSE)]}" if kind == "loose" else WORDS[kind]

    def aim(self, eye=None, way=None, reach=2.1):
        """What's looked at and within reach, as a Use, or None."""
        if self.hidden is not None:
            return Use("locker", self.eye, "come out", *self.hidden)
        eye = self.eye if eye is None else np.asarray(eye, float)
        way = self.ahead() if way is None else np.asarray(way, float)
        best = None
        for u in self.usable(float(eye[0]), float(eye[2]), reach + 0.4):
            d = u.at - eye
            far = float(np.linalg.norm(d))
            on = float(d @ way) / max(far, 1e-6)
            flat = math.hypot(d[0], d[2])
            if flat > reach or on < (0.80 if u.kind in TAKEN else 0.70) and far > 0.5:
                continue
            if u.kind in TAKEN and not self.world.clear(eye[0], eye[2], u.at[0], u.at[2]):
                continue
            got = far * 0.35 + (1 - on) * 6
            if best is None or got < best[0]:
                best = (got, u)
        return best[1] if best else None

    def press(self, u):
        """Uses something, once. (A wheel's turned with turn(), for as long as it's held.)"""
        kind = u.kind
        if self.next is not None or self.state != "in":
            return
        if kind == "locker":
            self.hide(None if self.hidden is not None else u)
        elif u.thing is not None or kind in TAKEN:
            self.take(u)
        elif kind == "ladder":
            self.climb_out(u)
        elif kind == "slide":
            self.slide()
        elif kind == "hub":
            self.through(u.chunk, u.spot, self.level.name)
        elif kind == "valve" or not self.may(u, True):
            return
        else:
            k = self.k.get(u.id, 0.0)
            self.going[u.id] = (0.0 if k > 0.5 else 1.0, SECONDS.get(kind, 0.6))
            self.sound(
                {"room_door": "door_creak", "door": "door_creak", "front": "door_creak", "drawers": "drawer_slam",
                 "gate": "gate_rattle", "switch": "lever", "bell": "desk_bell", "lift": "keys_jangle",
                 "funrooms": "door_creak"}.get(kind, "lever"),
                0.45, u.at)

    def may(self, u, tell=False):
        """Whether something can be opened now; tell: says why not."""
        kind = u.kind
        if kind in EXITS and not self.ready:
            if tell:
                n = self.level.need - self.works
                one, more = {"valve": ("wheel", "wheels"), "switch": ("switch", "switches"),
                             "bell": ("", "")}[self.level.work]
                self.say(f"It won't move. {n} more {more if n > 1 else one} first." if one else
                         "It's locked. There's a bell on a desk, somewhere.")
                self.sound("gate_rattle", 0.35, u.at)
            return False
        if kind == "gate" and not self.power and self.k.get(u.id, 0.0) <= 0:
            if self.bag["key"] > 0:
                if tell:
                    self.bag["key"] -= 1
                    self.say("The key turns, and stays in the lock.")
                return True
            if tell:
                self.say("Locked. It wants a key, or the power back on.")
                self.sound("gate_rattle", 0.5, u.at)
            return False
        return True

    @property
    def ready(self):
        """Whether the way on can be opened."""
        return not self.level.work or self.works >= self.level.need

    def turn(self, u, to):
        """Something's turned or pulled so far by hand: to, 0 to 1."""
        if self.next is not None or self.state != "in" or u.kind not in ("valve", "locker") and not self.may(u):
            return
        was, to = self.k.get(u.id, 0.0), max(0.0, min(1.0, float(to)))
        if u.kind in WORKS and to < was:                 # (what's been turned stays turned)
            return
        self.k[u.id] = to
        self.going.pop(u.id, None)
        if u.kind == "valve" and int(to * 6) != int(was * 6):
            self.sound("valve_turn", 0.5, u.at)
        self._moved(u.chunk, u.spot, was, to)

    def _moved(self, chunk, spot, was, now):
        """Something has come from `was` to `now`: what that does."""
        kind, p = spot["kind"], self.world.plan(*chunk)
        if p is None:
            return
        at = frame_of(self.world, chunk, spot)[:3, 3]
        if (was > 0.5) != (now > 0.5):
            self._bar(p, spot, now <= 0.5)
            if kind in ("room_door", "gate", "drawers"):
                self.noise("drawers" if kind == "drawers" else "door", (at[0], at[2]))
        if was < 0.97 <= now:
            if kind in WORKS:
                self.k[chunk, spot["id"]] = 1.0
                self._worked(chunk, spot, at)
            elif kind in EXITS:
                self.out()
            elif kind == "street":
                self.through(chunk, spot, kind)
            elif kind in WAYS:
                self.aside(kind)

    @staticmethod
    def _bar(p, spot, shut):
        for i, j in spot.get("cells", ()):
            p.shut[i, j] = shut

    def _worked(self, chunk, spot, at):
        """A wheel has been turned, a switch thrown, a bell rung."""
        L, w = self.level, self.world
        self.noise("work", (at[0], at[2]))
        w.done("work", chunk)
        self.works += 1
        left = L.need - self.works
        if spot["kind"] == "valve":
            for c, s, _ in w.near(at[0], at[2], 45.0):
                if s["kind"] == "steam":
                    self.k[c, s["id"]] = 1.0
                    self._bar(w.plan(*c), s, False)
            self.say(f"The wheel's round. {left} more, and there'll be pressure enough for the hatch." if left > 0 else
                     "That's pressure enough. Somewhere, a hatch has come loose.")
        elif spot["kind"] == "switch":
            self.power = True
            self.say(
                f"The current's on, as far as it goes, and the bars will open. {left} more for the lift."
                if left > 0 else "Far off, a lift wakes up.")
        else:
            self.say("It rings a good deal longer than a bell should. Somewhere, a lock turns.")
        self.sound("discovery", 0.4)
        self.events.append(("worked", spot["kind"], self.works))
        self._ask()

    # -- what's carried -----------------------------------------------------------------------------------------------
    def take(self, u):
        """Picks something up. Whether it could."""
        kind = u.kind
        which = u.thing.which if u.thing is not None else u.spot.get("which", 0)
        if kind in BAG and self.bag[kind] >= BAG[kind]:
            self.say("There's no more room for those.")
            return False
        if kind == "loose" and self.hand is not None:
            self.put_down(self.hand_at())
        if u.thing is not None:
            self.lying.remove(u.thing)
            if u.thing.anchor is not None:
                self.world.lift(u.thing.anchor)
                self.say("The weight in the hoops begins to swing again. This place may go where it likes.")
        else:
            self.taken.setdefault(u.chunk, set()).add(u.spot["id"] + (INSIDE if u.inside else 0))
        self.sound("page_turn" if kind == "note" else "pickup", 0.5)
        if kind == "loose":
            self.hand = which
        elif kind == "note":
            text = self.note(which)
            if text not in self.read:
                self.read.append(text)
            self.events.append(("note", text))
        elif kind == "find":
            self.found += 1
            self.world.done("find", u.chunk)
            left = self.spec["count"] - self.found
            self.say(f"That's {self.found} of {self.spec['count']}." if left > 0 else
                     "That's all of them. The next way out is the way out.")
            self._ask()
        else:
            self.bag[kind] += 1
            if kind == "anchor":
                self.say("An anchor. Where you set it down, the rooms stay as they are.")
        self.events.append(("took", kind))
        return True

    def note(self, which):
        """A note's words: the author's own first, then those that come with the level."""
        own = [t for t in self.spec["notes"] if t not in self.read]
        return own[which % len(own)] if own else B.notes.text(self.level.name, which)

    def hand_at(self):
        a = self.ahead()
        return self.eye + a * 0.35 + (0, -0.25, 0)

    def throw(self, p=None, v=None):
        """What's in the hand, thrown the way one looks, or from p at v metres a second."""
        if self.hand is None:
            return False
        way = self.ahead()
        self.lying.append(Thing("loose", self.hand_at() if p is None else p,
                                way * 9.5 + (0, 1.6, 0) if v is None else v, self.hand))
        self.hand = None
        self.sound("sword_swing", 0.25)
        return True

    def put_down(self, p=None):
        if self.hand is not None:
            self.lying.append(Thing("loose", self.hand_at() if p is None else p, (0.0, -0.1, 0.0), self.hand))
            self.hand = None

    def reload(self):
        """New batteries in the torch."""
        if self.bag["battery"] <= 0 or self.battery > 0.97:
            return False
        self.bag["battery"] -= 1
        self.battery, self.torch = 1.0, True
        self.sound("torch_click", 0.7)
        return True

    def drink(self):
        if self.bag["drink"] <= 0:
            return False
        self.bag["drink"] -= 1
        self.nerves, self.wind = min(1.0, self.nerves + 0.45), 1.0
        self.sound("potion_drink", 0.6)
        return True

    def switch(self, on=None):
        """The torch."""
        self.torch = (not self.torch if on is None else bool(on)) and self.battery > 0
        self.sound("torch_click", 0.5)

    def set_anchor(self, x=None, z=None):
        """Sets a reality anchor down: what's round it stays as it is, and is kept."""
        most = int(self.spec["anchor_most"])
        if self.bag["anchor"] <= 0:
            return False
        if len(self.world.anchors) + sum(map(len, self.bases.values())) >= most:
            self.say(f"No more than {most} hold at a time. Take one up first.")
            return False
        a = self.ahead()
        if x is None:
            x, z = self.x + a[0] * 0.7, self.z + a[2] * 0.7
        x, z = self.world.push(x, z, 0.16)
        self.bag["anchor"] -= 1
        t = Thing("anchor", (x, self.world.floor(x, z), z))
        t.anchor = self.world.anchor(x, z, int(self.spec["anchor_reach"]))
        self.lying.append(t)
        self.sound("anchor_set", 0.7, t.p)
        self.say("The weight stops swinging. Whatever else moves, this won't.")
        self.events.append(("anchor", (x, z)))
        return True

    def needle(self):
        """Which way the nearest anchor is: (radians to the left of ahead, metres), or None."""
        best = None
        for a in self.world.anchors:
            dx, dz = a["x"] - self.x, a["z"] - self.z
            d = math.hypot(dx, dz)
            if best is None or d < best[1]:
                best = ((math.atan2(-dx, -dz) - self.yaw + math.pi) % (2 * math.pi) - math.pi, d)
        return best

    @property
    def home(self):
        """Whether one's in a place that an anchor holds."""
        return bool(self.world.anchors) and self.world.at(self.x, self.z) in self.world.pinned()

    def hide(self, u):
        """Into a locker (u), or out of it (None)."""
        if u is None:
            c, s = self.hidden
            m = frame_of(self.world, c, s)
            self.hidden = None
            self.x, self.z = self.world.push(*(m[:3, :3] @ (0.0, 0.0, 0.75) + m[:3, 3])[[0, 2]], WIDE)
            self.y = self.world.floor(self.x, self.z)
        else:
            m = frame_of(self.world, u.chunk, u.spot)
            self.hidden = u.chunk, u.spot
            self.x, self.z = (float(q) for q in (m[:3, :3] @ (0.0, 0.0, 0.02) + m[:3, 3])[[0, 2]])
            self.yaw, self.pitch = u.spot["yaw"] + math.pi, 0.0
            self.crouched = False
        self.sound("drawer_slam", 0.25, pitch=1.3)
        self.noise("drawers")

    def climb_out(self, u):
        """Up a ladder, out of the water."""
        m = frame_of(self.world, u.chunk, u.spot)
        self.x, self.z = self._free(*(m[:3, :3] @ (0.0, 0.0, -0.7) + m[:3, 3])[[0, 2]])
        self.y, self.rise, self.swims = self.world.floor(self.x, self.z), 0.0, False
        self.sound("footstep_wet", 0.5)

    def slide(self):
        """Down the slide in the playrooms: what's at the bottom isn't this module's to say."""
        if self.state == "in":
            self.state, self.shut = "funrooms", 1.0
            self.events.append(("funrooms", ))

    # -- a moment of it -----------------------------------------------------------------------------------------------
    def step(self, dt, want=(0.0, 0.0), fast=False, crouch=False, jump=False, up=0.0, quiet=1.0, head=(0.0, 0.0)):
        """dt seconds more. want: which way one walks in the world, (x, z), no longer than 1; up: swimming, 1 up to -1
        down; quiet: how much of the usual noise one makes; head: how far the head is from the body, (x, z)."""
        if self.state != "in":
            self.shut = min(1.0, self.shut + dt * 1.2)
            return
        self.took += dt
        self.age += dt
        self.since += dt
        if self.next is not None:
            return
        self.shut = max(0.0, self.shut - dt / 1.4)
        w = self.world
        self._walk(dt, want, fast, crouch, jump, up, quiet)
        self._arches(head)
        if self.state != "in":
            return
        new, gone = w.walk([(self.x, self.z)])
        for c in gone:
            self._forget(c)
        if gone:
            self.lying = [t for t in self.lying if w.at(t.p[0], t.p[2]) in w.recipes]
        self._goals()
        for i, (to, long) in list(self.going.items()):
            was = self.k.get(i, 0.0)
            now = min(to, was + dt / long) if to > was else max(to, was - dt / long)
            self.k[i] = now
            p = w.plan(*i[0])
            if now == to:
                self.going.pop(i)
            if p is not None:
                self._moved(i[0], p.spots[i[1]], was, now)
            if self.next is not None or self.state != "in":
                return
        for t in self.lying:
            if not t.still:
                self._fly(t, dt)
        self._lamps(dt)
        self._mind(dt)
        self._lurk(dt, head)
        if self.spec["goal"] == "survive" and self.took >= self.spec["minutes"] * 60 and self.state == "in":
            self.say("And then it lets you go.")
            self.state = "won"
            self.events.append(("won", ))

    def _goals(self):
        """What's asked for is asked for again if it's been left behind, or not found for a long time."""
        w = self.world
        if w.lost():
            self._ask()
        if self.age > 60 * float(self.spec["patience"]) and w.goals:
            x, z = w.at(self.x, self.z)
            for g in list(w.goals):
                if max(abs(g["at"][0] - x), abs(g["at"][1] - z)) > 2:
                    w.done(g["kind"], g["at"])
                    self._want(g["kind"], 3)
            self.age = 0.0

    def _walk(self, dt, want, fast, crouch, jump, up, quiet):
        w, L = self.world, self.level
        if self.hidden is not None:
            self.wind = min(1.0, self.wind + dt / 9)
            return
        long = math.hypot(*want)
        if long > 1:
            want, long = (want[0] / long, want[1] / long), 1.0
        ground = w.floor(self.x, self.z)
        depth = 0.0 if L.water is None else max(0.0, L.water - self.y)
        self.swims = depth > (1.18 if self.swims else 1.32) and L.water - ground > 1.32
        self.crouched = bool(crouch) and not self.swims
        fast = fast and long > 0.5 and not self.crouched and self.wind > (0.0 if self.running else 0.25)
        self.running = fast
        self.wind = max(0.0, self.wind - dt / WIND) if fast else min(1.0, self.wind + dt / (11 if long else 6))
        pace = FAST if fast else CREEP if self.crouched else WALK
        if self.swims:
            pace = 2.0 if fast else 1.35
        elif depth > 0.1:
            pace *= max(0.42, 1 - 0.5 * depth)
        sunk = 1.0 if L.balls is None else max(0.0, min(1.0, (L.balls - self.y) / 0.5))
        if L.balls is not None and sunk > 0.2:           # (one wades as fast as one can, however low one's head is)
            pace = max(pace, WALK)
        pace *= 1 - 0.55 * L.mire * sunk
        if L.over is not None:                           # (and it's harder the deeper it gets)
            pace *= 1 - 0.35 * max(0.0, min(1.0, (L.balls - 0.63 - self.y) / 1.0))
        self.push = self.push * math.exp(-dt * (0.9 if self.swims else 8.0))
        x = self.x + (want[0] * pace + self.push[0]) * dt
        z = self.z + (want[1] * pace + self.push[2]) * dt
        was = self.x, self.z
        climb, steep = 0.36, 2.6 if L.balls is None else 1.2     # (what's under balls can't be seen: no jolts)
        if depth > 0.4:                                  # water carries one over what's under it; and out, with a heave
            climb = max(climb, L.water + (HEAVE if jump or up > 0.5 or self.push[1] > 0.7 else -0.10) - self.y)
        self.x, self.z = w.push(x, z, WIDE + L.skin, self.y, climb)
        gone = math.hypot(self.x - was[0], self.z - was[1])
        ground = w.floor(self.x, self.z)
        if self.swims:                                   # one floats, unless one means not to
            top = L.water - TALL + 0.13
            if ground > L.water:                         # (they've heaved themselves out)
                self.swims, self.y = False, ground
                self.sound("footstep_wet", 0.5)
            up = up * 1.3 + self.push[1]
            rise = up if abs(up) > 0.12 else max(-0.5, min(0.6, (top - self.y) * 1.4))
            self.y = max(ground, min(top, self.y + rise * dt))
            self.rise = 0.0
        elif self.hanging:
            self.hanging, self.rise = False, 0.0         # (by their hands, on a ladder)
        elif self.y > ground + 1e-4 or self.rise > 0:
            if self.y - ground < (0.37 if L.balls is None else 0.72) and self.rise <= 0 and depth < 0.3:
                self.y = max(ground, self.y - dt * steep)        # (down a stair, or in among the balls)
            else:
                pull = 9.8 if depth < 0.2 else 2.5
                self.rise -= pull * dt
                self.y += self.rise * dt
                if self.y <= ground:
                    self.y = ground
                    if self.rise < -2.5:
                        self._trod(1.0, "run")
                    self.rise = 0.0
        else:
            self.y = min(ground, self.y + dt * steep) if ground > self.y else ground
            self.rise = 3.3 if jump and not self.crouched else 0.0
            if self.rise:
                self.y += 0.01
        under = L.water is not None and self.eye[1] < L.water - 0.02
        if under != self.under:
            self.under = under
            self.sound("pool_splash", 0.35, pitch=1.2 if under else 1.4)
        self.breath = max(0.0, self.breath - dt / BREATH) if under else min(1.0, self.breath + dt / 3)
        self.stride += gone
        if self.stride > (1.6 if self.swims else 0.95 if fast else 0.72 if not self.crouched else 0.62):
            self.stride = 0.0
            how = "swim" if self.swims else "run" if fast else "creep" if self.crouched else "walk"
            self._trod({"run": 0.7, "walk": 0.42, "creep": 0.14, "swim": 0.4}[how], how, depth, quiet, sunk)
            if depth > 0.1 or L.balls is not None and sunk > 0.1:
                self.events.append(("ring", self.x, self.z, {"run": 0.30, "creep": 0.08}.get(how, 0.18)))
        p, i, j = w.cell_at(self.x, self.z)
        if p is not None and p.what[i, j] == B.world.GHOST:
            self.out()
        if L.over is not None:
            self._sink(dt)

    def _sink(self, dt):
        """In among the balls where there's less and less of a floor: in over one's head, the playrooms have one."""
        L = self.level
        if self.y < L.over + 0.55 and not self.told:
            self.told = True
            self.say("There's less of a floor here with every step.")
        elif self.y > L.over + 0.9:
            self.told = False
        if self.y >= L.over:
            self.buried = max(0.0, self.buried - dt * 2.0)
            return
        self.buried += dt
        if self.buried > GONE:
            self.buried = 0.0
            self.taken_by("balls")

    told, buried = False, 0.0                            # (said so; and for how long they've been in over their head)

    running = hanging = False                            # hanging: whoever moves them by their hands says so each time
    push = np.zeros(3)                                   # how fast their arms carry them through water

    def _trod(self, volume, how, depth=0.0, quiet=1.0, sunk=0.0):
        L = self.level
        name = "swim_stroke" if how == "swim" else "footstep_water" if depth > 0.12 else \
            "balls_wade" if L.balls is not None and sunk > 0.1 else L.step
        self.sound(name, volume * (0.5 + 0.5 * quiet))
        carry = NOISE["run" if how == "run" else how] * quiet * (1.5 if depth > 0.12 and how != "swim" else 1.0)
        self.noises.append((self.x, self.z, carry * (1.25 if L.wet else 1.0)))

    def _rest(self, p):
        """How high a thing comes to rest at a place: on the floor, or on the balls."""
        floor, balls = self.world.floor(p[0], p[2]), self.level.balls
        return floor if balls is None else max(floor, balls)

    def _fly(self, t, dt):
        """A thing in the air: off the walls, and louder the harder it lands."""
        w = self.world
        water = w.level.water
        t.v[1] -= 9.8 * dt
        n = max(1, int(np.linalg.norm(t.v) * dt / 0.12) + 1)
        for _ in range(n):
            q = t.p + t.v * dt / n
            hard = 0.0
            for a in (0, 2):
                r = t.p.copy()
                r[a] = q[a]
                p, i, j = w.cell_at(r[0], r[2])
                if p is None or p.what[i, j] == B.world.WALL or p.shut[i, j] or w.floor(r[0], r[2]) > t.p[1] + 0.02:
                    hard = max(hard, abs(t.v[a]))
                    t.v[a] *= -0.38
                else:
                    t.p[a] = q[a]
            if water is not None and t.p[1] > water >= q[1]:
                self.sound("pool_splash", 0.6, t.p.copy(), 1.3)
                self.events.append(("ring", t.p[0], t.p[2], 0.4))
                self.noise("throw", (t.p[0], t.p[2]))
                t.v *= 0.25
            floor, top = self._rest(t.p) + 0.045, w.top(t.p[0], t.p[2]) - 0.05
            t.p[1] = q[1]
            if t.p[1] > top:
                t.p[1], t.v[1] = top, -abs(t.v[1]) * 0.3
            if t.p[1] <= floor:
                t.p[1] = floor
                hard = max(hard, abs(t.v[1]))
                t.v[1] = abs(t.v[1]) * 0.36 if t.v[1] < -1.2 else 0.0
                t.v[[0, 2]] *= 0.66
            if hard > 1.0:
                self.sound("piece_tap" if hard < 3 else "blunt_hit", min(0.9, 0.12 * hard), t.p.copy(), 1.2)
                self.noises.append((t.p[0], t.p[2], min(NOISE["throw"], 2.6 * hard)))
        t.yaw += t.spin * dt
        t.spin *= 1 - min(1.0, dt * 1.5)
        if t.p[1] <= self._rest(t.p) + 0.05 and np.linalg.norm(t.v) < 0.35:
            t.v[:], t.still = 0.0, True

    def _lamps(self, dt):
        """Lamps go out for a while, in a level where they do; and how light it is here."""
        L = self.level
        if L.outages and self.spec["outages"]:
            self.outage -= dt
            if self.outage <= 0:
                out = self.lamps > 0.5
                self.lamps = 0.0 if out else 1.0
                self.outage = self.rng.uniform(22, 42) if out else self.rng.uniform(70, 150) / L.outages
                self.sound("lamps_out" if out else "buzz", 0.7)
                self.events.append(("lamps", not out))
        self._look -= dt
        if self._look <= 0:
            self._look = 0.3
            self.light = self.world.bright(self.x, self.z, self.y + 1.2, self.lamps)
        if self.torch:
            self.battery = max(0.0, self.battery - dt / (TORCH * max(0.05, float(self.spec["batteries"]))))
            if self.battery <= 0:
                self.torch = False
                self.sound("torch_click", 0.6, pitch=0.8)
                self.say("The torch is dead." + (" There's a battery in the bag." if self.bag["battery"] else ""))

    def _mind(self, dt):
        """Nerves: they go in the dark and near what lives there, and mend in the light."""
        near = min((math.hypot(q.x - self.x, q.z - self.z) for q in self.lurkers), default=99.0)
        lit = min(1.0, self.light * 1.6 + (0.45 if self.torch else 0.0))
        d = 0.012 if lit > 0.45 else -0.011 * (1 - lit)
        if self.home:
            d = 0.05
        elif near < 9:
            d -= 0.045 * (1 - near / 9) * (1.6 if any(q.state == "hunt" for q in self.lurkers) else 1.0)
        if self.under and self.breath <= 0:
            d -= 0.25
        d = d * (float(self.spec["fear"]) if d < 0 else 1.0)
        was, self.nerves = self.nerves, max(0.0, min(1.0, self.nerves + d * dt))
        if was > 0.3 >= self.nerves:
            self.say("Breathe. Find some light.")
        if self.nerves <= 0:
            self.taken_by(None)
        dry = self.level.balls is None or self.y > self.level.balls
        if self.light > 0.35 and near > 14 and self.nerves > 0.4 and not self.swims and dry:
            self.safe = (self.x, self.z)

    def _lurk(self, dt, head):
        """Who's about."""
        L, w = self.level, self.world
        kind, many = L.lurker, min(int(self.spec["creatures"]), 4)
        if kind is None or not many:
            self.noises = []
            return
        for q in [q for q in self.lurkers if math.hypot(q.x - self.x, q.z - self.z) > 48 or
                  w.at(q.x, q.z) not in w.recipes]:
            self.lurkers.remove(q)
            self.wait = max(self.wait, 8.0)
        self.wait -= dt
        if len(self.lurkers) < many and self.wait <= 0:
            self.wait = 6.0
            at = self._away(15.0, 34.0, B.lurkers.KINDS[kind].get("swims", 0.0))
            if at is not None:
                self.lurkers.append(B.lurkers.Lurker(w, kind, *at, self.rng, float(self.spec["sharp"])))
        seen = (0.35 + 0.65 * min(1.0, self.light * 1.4)) * (0.65 if self.crouched else 1.0)
        prey = {"x": self.x + head[0], "z": self.z + head[1], "seen": min(1.0, seen + (0.4 if self.torch else 0.0)),
                "hidden": self.hidden is not None or self.under and "swims" not in B.lurkers.KINDS[kind]}
        if self.next is not None or self.shut > 0.5:
            prey["hidden"] = True
        noises, self.noises = self.noises, []
        pinned = w.pinned() if w.anchors else ()
        for q in list(self.lurkers):
            was = q.x, q.z
            words_ = q.step(dt, prey, noises)
            if pinned and w.at(q.x, q.z) in pinned and w.at(*was) not in pinned:
                q.x, q.z = was                           # what an anchor holds, they can't get into
                q.go(None)
                q.sure = 0.0
                q.state, q.wait = "drift", 3.0
                continue
            for m in words_:
                if m[0] == "sound":
                    self.sound(m[1], m[2], (q.x, q.floor + 0.8, q.z))
                    if q.swims:
                        self.events.append(("ring", q.x, q.z, 0.16))
                elif m[0] == "state":
                    self.events.append(("lurker", q.kind, m[1]))
                elif m[0] == "caught" and not self.home:
                    self.taken_by(q)
                    return

    def _away(self, least, most, deep=0.0):
        """Somewhere that far off, out of sight (deep: and in water that deep)."""
        w = self.world
        for _ in range(12):
            a, d = self.rng.uniform(0, 2 * math.pi), self.rng.uniform(least, most)
            x, z = self.x + math.cos(a) * d, self.z + math.sin(a) * d
            if w.solid(x, z) or w.depth(x, z) < deep or w.clear(self.x, self.z, x, z):
                continue
            if w.anchors and w.at(x, z) in w.pinned():
                continue
            c = w.cell
            return (math.floor(x / c) + 0.5) * c, (math.floor(z / c) + 0.5) * c
        return None

    def taken_by(self, q):
        """Caught (q: by whom; or "balls", for what one waded into), or one's nerves have gone: it goes dark, and one
        wakes somewhere light."""
        if self.shut > 0.6 or self.state != "in":
            return
        self.caught += 1
        self.chances -= 1
        self.lurkers, self.wait = [], 45.0
        self.hidden, self.shut = None, 1.0
        self.sound("heartbeat", 0.9)
        balls = q == "balls"
        self.events.append(("caught", "dark" if q is None else q if balls else q.kind))
        if self.chances > 0:
            return self._wake(q)

        def die():
            self.state = "lost"
            name = "" if q is None else "the playrooms" if balls else B.lurkers.KINDS[q.kind]["name"]
            self.why = f"{name[0].upper()}{name[1:]} {'have' if balls else 'has'} you." if name else \
                "The dark was enough."
            self.events.append(("lost", ))

        def live():
            self.chances = 1
            self._wake(q)
        self.ask(die, live)

    def _wake(self, q):
        """Somewhere light, or by an anchor."""
        x, z = self.safe
        near = [a for a in self.world.anchors if math.hypot(a["x"] - self.x, a["z"] - self.z) < 90]
        if near:
            x, z = near[0]["x"] + 0.5, near[0]["z"]
        self.world.walk([(x, z)])
        self.x, self.z = self._dry(*self._free(x, z))
        self.y, self.rise, self.swims, self.under = self.world.floor(self.x, self.z), 0.0, False, False
        self.nerves, self.torch, self.breath = 0.75, False, 1.0
        left = f"{self.chances} more time{'s' * (self.chances > 1)}"
        self.say(("The balls closed over you, and something let you go. " if q == "balls" else
                  "Its hands were quite gentle. " if q is not None else "You must have fallen. ") +
                 f"You wake where it's light. That can happen {left}.")


def feats(spec, run):
    """[(what a star's for, whether it's got)]"""
    won, most = run.state in ("won", "funrooms"), par(spec)
    first = ("Out again" if spec["goal"] != "survive" else f"{spec['minutes']} minutes", won)
    if spec["goal"] == "survive":
        second = (f"{SURVIVE_NOTES} notes read", won and len(run.read) >= SURVIVE_NOTES)
    else:
        second = (f"Within {round(most)} minutes", won and run.took <= most * 60)
    return [first, second, ("Never caught", won and run.caught == 0)]


SURVIVE_NOTES = 3


def stars(spec, run):
    return sum(got for _, got in feats(spec, run))


def problems(spec):
    """What's wrong with a stage: a list of lines."""
    out = []
    for n in spec["levels"]:
        if n not in B.LEVELS:
            out.append(f"no level {n!r}: one of {', '.join(B.LEVELS)}")
    if spec["goal"] not in GOALS:
        out.append(f"goal should be one of {tuple(GOALS)}")
    for name, lo, hi in LIMITS:
        v = spec[name]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            out.append(f"{name} should be {lo} to {hi}")
    if not isinstance(spec["notes"], list) or not all(isinstance(t, str) and len(t) <= 400 for t in spec["notes"]):
        out.append("notes should be a list of texts, of 400 letters at the most")
    return out


LIMITS = (
    ("seed", 0, 10 ** 9),
    ("size", 1, 12),
    ("cell", 0.5, 0.8),
    ("light", 0.1, 3),
    ("creatures", 0, 4),
    ("sharp", 0.3, 3),
    ("fear", 0, 4),
    ("items", 0, 4),
    ("batteries", 0.1, 10),
    ("chances", 1, 99),
    ("count", 1, 30),
    ("minutes", 1, 240),
    ("par", 0, 600),
    ("luck", 0, 100),
    ("hours", 0.01, 1000),
    ("anchors", 0, 30),
    ("anchor_reach", 0, 2),
    ("anchor_most", 0, 6),
    ("patience", 0.5, 60))
