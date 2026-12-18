"""Side-scrolling platformer levels: generated from a seed, proven playable with the game's own physics.

    from procibattle import platformer as P
    lv = P.generate("meadow", seed=4)            # themes: meadow, cavern, castle, frost, desert
    print(lv.ascii())
    body = P.Body(*lv.start)                     # the player: feet at (x, y), in tiles
    events = body.step(1 / 60, lv, move=1, jump=True)
    lv.hit_block(c, r)                           # a block bumped from below: what came out of it
    img, info = P.tileset("meadow", 32)          # the theme's tiles, items and props, painted
    layers = P.backdrop("meadow", 960, 540)      # parallax layers
    sheet, info = P.player_sheet("knight", 32)   # side-view sprites: idle, run, jump, fall, climb...

A level is a grid of tiles, `width` x `height`, x to the right and y down, one unit a tile (tile
(c, r) spans c..c+1, r..r+1). Tiles (Level.grid, one character each):

    .  empty            #  ground (autotiled)    I  ice (slippery ground)   X  stone block
    B  brick (breaks when bumped from below)     $  bonus block (gives coin, heart or shield; then U)
    U  used block       =  one-way ledge (jump up through it)               H  ladder
    ^  spikes           ~  liquid surface         w  liquid (water or lava: deadly)

Entities (Level.entities, dicts with "kind" and "x", "y" in tiles, feet or centre as noted): start,
goal, checkpoint, coin, gem, spring, platform (moving: "axis" x or y between "a" and "b", "w" wide),
enemy ("type" walker, hopper, flyer, shooter or spiker, the creature "asset" and "variant" for its
sprite, "range" it patrols) and decor (a prop's "name").

Every level is checked before it is returned: solve() walks a graph of the places a player can
stand, linked by walking, climbing and jumps simulated with Body itself (standing, running and
short jumps, drops off edges, springs; moving platforms count as bridges), and the goal must be
reachable from the start. Coins are laid along jumps that work, gems on the hardest ledges off the
main route. Bot plays a level with that plan, through the same physics (tests use it).

Physics (PHYS, tiles and seconds): run 7.5, gravity 58, jumps 3.4 tiles high and up to 5 across with
a run-up, coyote time and a jump buffer, short hops on an early release, ladders, ice, springs and
moving platforms that carry you. Needs numpy.
"""

import heapq
import math
import random

import numpy as np

from .noise import value_noise

THEMES = {
    "meadow": dict(ground=(122, 84, 52), top=(84, 172, 62), sky=((108, 170, 232), (196, 228, 250)),
                   liquid="water", roof=False, ice=False, block=(150, 130, 110), brick=(176, 96, 62),
                   far=(128, 176, 140), near=(86, 146, 92), decor=["bush", "flower", "rock", "fern"],
                   enemies={"walker": ("creatures/slime", "slime"), "hopper": ("creatures/beast", "fox"),
                            "flyer": ("creatures/flyer", "crow"), "spiker": ("creatures/bug", "beetle")}),
    "cavern": dict(ground=(92, 82, 100), top=(96, 132, 104), sky=((22, 20, 32), (48, 42, 60)),
                   liquid="water", roof=True, ice=False, block=(110, 104, 120), brick=(120, 92, 80),
                   far=(52, 46, 66), near=(70, 62, 84), decor=["crystal", "mushroom", "rock", "torch"],
                   enemies={"walker": ("creatures/bug", "spider"), "hopper": ("creatures/slime", "slime_purple"),
                            "flyer": ("creatures/flyer", "bat"), "spiker": ("creatures/bug", "scorpion")}),
    "castle": dict(ground=(112, 110, 122), top=(140, 138, 150), sky=((36, 30, 56), (74, 60, 92)),
                   liquid="lava", roof=True, ice=False, block=(96, 94, 106), brick=(150, 80, 64),
                   far=(58, 50, 80), near=(80, 72, 100), decor=["banner", "torch", "chain", "barrel"],
                   enemies={"walker": ("creatures/undead", "skeleton"), "hopper": ("creatures/beast", "giant_rat"),
                            "flyer": ("creatures/flyer", "giant_bat"),
                            "shooter": ("creatures/undead", "skeleton_archer"),
                            "spiker": ("creatures/humanoid", "goblin")}),
    "frost": dict(ground=(118, 140, 170), top=(238, 244, 252), sky=((150, 182, 218), (222, 234, 246)),
                  liquid="water", roof=False, ice=True, block=(160, 184, 210), brick=(130, 150, 178),
                  far=(178, 196, 222), near=(140, 164, 196), decor=["pine", "rock", "snowbank", "icicle"],
                  enemies={"walker": ("creatures/beast", "wolf"), "hopper": ("creatures/slime", "slime_blue"),
                           "flyer": ("creatures/flyer", "crow"), "spiker": ("creatures/golem", "ice")}),
    "desert": dict(ground=(196, 150, 92), top=(230, 198, 128), sky=((236, 176, 112), (252, 226, 170)),
                   liquid="water", roof=False, ice=False, block=(176, 140, 96), brick=(186, 110, 70),
                   far=(214, 160, 112), near=(178, 128, 84), decor=["cactus", "rock", "skull", "palm"],
                   enemies={"walker": ("creatures/beast", "lizard"), "hopper": ("creatures/beast", "giant_rat"),
                            "flyer": ("creatures/flyer", "crow"), "spiker": ("creatures/bug", "scorpion"),
                            "shooter": ("creatures/humanoid", "goblin_archer")}),
}

PHYS = dict(run=7.5, accel=60.0, decel=70.0, air=40.0, ice=0.22, gravity=58.0, jump=20.0, cut=6.0, fall=20.0,
            coyote=0.08, buffer=0.12, climb=4.5, spring=29.0, stomp=13.0, w=0.7, h=1.4)
SOLID = set("#IBUX$")
HAZARD = set("^~w")
DT = 1 / 60
HEIGHT = 18
BLOCK_ITEMS = ["coin", "coin", "coin", "coin", "heart", "shield"]


def _f(v):
    return math.floor(v)


# --------------------------------------------------------------------------- the level

class Level:
    """A generated level (see the module doc). tile(c, r) reads the grid (past the sides is solid,
    above the top is open, below the bottom is the void)."""

    def __init__(self, theme, seed, grid, entities, blocks=None):
        self.theme, self.seed = theme, seed
        self.grid = [list(row) for row in grid]
        self.height, self.width = len(self.grid), len(self.grid[0])
        self.entities = entities
        self.blocks = dict(blocks or {})          # (c, r) of a bonus block -> what's inside
        self.route, self.attempts, self.difficulty = [], 1, 0.0

    # ---- reading
    def tile(self, c, r):
        if c < 0 or c >= self.width:
            return "#"
        if r < 0:
            return "."
        if r >= self.height:
            return "."
        return self.grid[r][c]

    def solid(self, c, r):
        return self.tile(c, r) in SOLID

    def find(self, kind):
        return [e for e in self.entities if e["kind"] == kind]

    @property
    def start(self):
        e = self.find("start")[0]
        return e["x"], e["y"]

    @property
    def goal(self):
        e = self.find("goal")[0]
        return e["x"], e["y"]

    def spring_at(self, x, y):
        """The spring under feet at (x, y), or None."""
        for e in self.find("spring"):
            if abs(x - e["x"]) < 0.45 and abs(y - e["y"]) < 0.3:
                return e
        return None

    def platforms(self, t):
        """The moving platforms at time t: [Platform]."""
        return [Platform(e, t) for e in self.find("platform")]

    # ---- changing
    def hit_block(self, c, r):
        """A block bumped from below at (c, r): ("coin" | "heart" | "shield", (c, r)) from a bonus block,
        ("break", (c, r)) for a brick, or None."""
        t = self.tile(c, r)
        if t == "$":
            self.grid[r][c] = "U"
            return self.blocks.pop((c, r), "coin"), (c, r)
        if t == "B":
            self.grid[r][c] = "."
            return "break", (c, r)
        return None

    # ---- output
    def ascii(self, entities=True):
        rows = [r[:] for r in self.grid]
        if entities:
            marks = {"start": "S", "goal": "G", "checkpoint": "K", "coin": "o", "gem": "*", "spring": "s",
                     "enemy": "e", "platform": "_"}
            for e in self.entities:
                m = marks.get(e["kind"])
                c, r = int(e["x"]), int(e["y"] - (0.01 if e["kind"] in ("start", "goal", "checkpoint", "spring",
                                                                        "enemy") else 0))
                if m and 0 <= r < self.height and 0 <= c < self.width and rows[r][c] == ".":
                    rows[r][c] = m
        return "\n".join("".join(r) for r in rows)

    def to_dict(self):
        return {"theme": self.theme, "seed": self.seed, "width": self.width, "height": self.height,
                "grid": ["".join(r) for r in self.grid], "entities": self.entities,
                "blocks": [[c, r, v] for (c, r), v in sorted(self.blocks.items())],
                "route": self.route, "difficulty": self.difficulty}

    @classmethod
    def from_dict(cls, d):
        lv = cls(d["theme"], d["seed"], d["grid"], d["entities"], {(c, r): v for c, r, v in d.get("blocks", [])})
        lv.route, lv.difficulty = d.get("route", []), d.get("difficulty", 0.0)
        return lv


class Platform:
    """A moving platform at a time: x, y (its top-left corner), w, h, vx, vy. It goes back and forth
    between a and b along its axis at speed tiles a second."""

    def __init__(self, e, t):
        self.e = e
        span = abs(e["b"] - e["a"])
        period = 2 * span / e["speed"]
        ph = (t % period) / period if period > 0 else 0.0
        k = ph * 2 if ph < 0.5 else 2 - ph * 2
        v = e["speed"] * (1 if ph < 0.5 else -1) * (1 if e["b"] > e["a"] else -1)
        pos = e["a"] + (e["b"] - e["a"]) * k
        self.w, self.h = e["w"], 0.5
        if e["axis"] == "x":
            self.x, self.y, self.vx, self.vy = pos, e["y"], v, 0.0
        else:
            self.x, self.y, self.vx, self.vy = e["x"], pos, 0.0, v


# --------------------------------------------------------------------------- physics

class Body:
    """A side-scroller body: feet at (x, y) (y down, tiles), w wide and h tall. step() moves it one
    tick with the controls (move -1..1, jump held, climb -1 up .. 1 down) and returns its events:
    ("jump",), ("land", speed), ("bump", c, r) (its head hit a block), ("spring", entity), ("hurt",
    "spikes"), ("dead", "liquid" | "fell")."""

    def __init__(self, x, y, w=None, h=None, phys=None):
        self.p = dict(PHYS, **(phys or {}))
        self.x, self.y = float(x), float(y)
        self.w = self.p["w"] if w is None else w
        self.h = self.p["h"] if h is None else h
        self.vx = self.vy = 0.0
        self.on_ground, self.on_ice, self.climbing, self.riding = False, False, False, None
        self.coyote = self.buffer = 0.0
        self.held, self.cut = False, False
        self.facing = 1

    # ---- what's around
    def _cells(self, x0, y0, x1, y1):
        e = 1e-6
        for r in range(_f(y0 + e), _f(y1 - e) + 1):
            for c in range(_f(x0 + e), _f(x1 - e) + 1):
                yield c, r

    def _hits(self, lv):
        hw = self.w / 2
        return [(c, r) for c, r in self._cells(self.x - hw, self.y - self.h, self.x + hw, self.y) if lv.solid(c, r)]

    def _ladder(self, lv, dy=-0.05):
        c, r = _f(self.x), _f(self.y + dy)
        return lv.tile(c, r) == "H"

    def support(self, lv, platforms=()):
        """What the feet stand on: a tile (c, r), a Platform, or None."""
        hw = self.w / 2 - 0.02
        r = _f(self.y + 0.02)
        if abs(self.y - r) < 0.03:
            for c in range(_f(self.x - hw), _f(self.x + hw) + 1):
                t = lv.tile(c, r)
                if t in SOLID or t == "=" or (t == "H" and lv.tile(c, r - 1) != "H"):
                    return (c, r)
        for p in platforms:
            if p.x - hw < self.x < p.x + p.w + hw and abs(self.y - p.y) < 0.06:
                return p
        return None

    # ---- a tick
    def step(self, dt, lv, move=0.0, jump=False, climb=0, platforms=()):
        P = self.p
        ev = []
        pressed = jump and not self.held
        self.held = jump
        if pressed:
            self.buffer = P["buffer"]
        self.buffer = max(0.0, self.buffer - dt)
        if move:
            self.facing = 1 if move > 0 else -1
        # ladders
        if climb and not self.climbing:
            if (climb < 0 and self._ladder(lv)) or (climb > 0 and self._ladder(lv, 0.05)):
                self.climbing, self.riding = True, None
                self.x = _f(self.x) + 0.5
                self.vx = 0.0
                if climb > 0 and not self._ladder(lv):
                    self.y += 0.06
        if self.climbing:
            if self.buffer > 0:
                self.climbing, self.buffer = False, 0.0
                self.vy, self.cut = -P["jump"] * 0.75, False
                ev.append(("jump",))
            else:
                self.vy = climb * P["climb"]
                self.vx = 0.0
        # running
        if not self.climbing:
            target = move * P["run"]
            k = P["accel"] if self.on_ground else P["air"]
            if self.on_ground and not move:
                k = P["decel"]
            if self.on_ground and self.on_ice:
                k *= P["ice"]
            dv = target - self.vx
            self.vx += max(-k * dt, min(k * dt, dv))
            # jumping
            if self.buffer > 0 and (self.on_ground or self.coyote > 0):
                self.vy, self.buffer, self.coyote, self.cut = -P["jump"], 0.0, 0.0, False
                self.on_ground, self.riding = False, None
                ev.append(("jump",))
            if self.vy < -P["cut"] and not jump and not self.cut:
                self.vy, self.cut = -P["cut"], True
            if not self.on_ground:
                self.vy = min(P["fall"], self.vy + P["gravity"] * dt)
        # carried by a platform
        if self.riding is not None and self.on_ground:
            p = self.riding
            self.x += p.vx * dt
            self.y += p.vy * dt
        self._move(dt, lv, platforms, ev)
        # what happens where you end up
        if self.climbing and not self._ladder(lv) and not self._ladder(lv, 0.05):
            self.climbing = False
        if self.climbing and climb < 0 and not self._ladder(lv):    # off the top of the ladder
            self.climbing = False
            self.y, self.vy = float(round(self.y)), 0.0
        sup = None if (self.climbing or self.vy < 0) else self.support(lv, platforms)
        was = self.on_ground
        self.on_ground = sup is not None
        self.riding = sup if isinstance(sup, Platform) else None
        if self.on_ground:
            self.coyote = P["coyote"]
            self.on_ice = isinstance(sup, tuple) and lv.tile(*sup) == "I"
            self.vy = 0.0
            self.y = float(self.riding.y if self.riding is not None else sup[1])
            if not was:
                ev.append(("land",))
        else:
            self.coyote = max(0.0, self.coyote - dt)
        if self.on_ground or self.vy >= 0:
            s = lv.spring_at(self.x, self.y)
            if s is not None and self.on_ground:
                self.vy, self.on_ground, self.riding, self.cut = -P["spring"], False, None, True
                ev.append(("spring", s))
        ev.extend(self._hazards(lv))
        return ev

    def _move(self, dt, lv, platforms, ev):
        hw = self.w / 2
        n = max(1, int(math.ceil(max(abs(self.vx), abs(self.vy)) * dt / 0.3)))
        h = dt / n
        for _ in range(n):
            if self.vx:
                self.x += self.vx * h
                for c, r in self._hits(lv):
                    if self.vx > 0:
                        self.x = c - hw - 1e-4
                    else:
                        self.x = c + 1 + hw + 1e-4
                    self.vx = 0.0
                    break
            if self.vy:
                prev = self.y
                self.y += self.vy * h
                if self.vy > 0:
                    top = self._landing(lv, prev, platforms)
                    if top is not None:
                        self.y, self.vy = top, 0.0
                        if self.climbing:
                            self.climbing = False
                else:
                    hits = self._hits(lv)
                    if hits:
                        r = max(r for _, r in hits)
                        self.y = r + 1 + self.h + 1e-4
                        self.vy = 0.0
                        cs = sorted({c for c, rr in hits if rr == r}, key=lambda c: abs(c + 0.5 - self.x))
                        ev.append(("bump", cs[0], r))

    def _landing(self, lv, prev, platforms):
        """The top the feet came down onto between prev and y, or None."""
        hw = self.w / 2 - 1e-4
        r0, r1 = _f(prev - 1e-6) + 1, _f(self.y)
        for r in range(max(r0, -1), r1 + 1):
            if prev <= r + 1e-6 < self.y + 1e-9 or abs(self.y - r) < 1e-9:
                for c in range(_f(self.x - hw), _f(self.x + hw) + 1):
                    t = lv.tile(c, r)
                    oneway = t == "=" or (t == "H" and lv.tile(c, r - 1) != "H" and not self.climbing)
                    if t in SOLID or (oneway and prev <= r + 1e-6):
                        return float(r)
        for p in platforms:
            if p.x - hw < self.x < p.x + p.w + hw and prev <= p.y + 0.05 + abs(p.vy) * DT <= self.y + 0.05 + 1e-9:
                if self.vy >= 0:
                    return p.y
        return None

    def _hazards(self, lv):
        hw = self.w / 2 - 0.08
        if self.y > lv.height + 2:
            return [("dead", "fell")]
        for c, r in self._cells(self.x - hw, self.y - self.h + 0.1, self.x + hw, self.y - 0.02):
            t = lv.tile(c, r)
            if t in "~w" and self.y > r + 0.35:
                return [("dead", "liquid")]
            if t == "^" and self.y > r + 0.45:
                return [("hurt", "spikes")]
        return []

    def bounce(self, v=None):
        """Up off something (a stomped foe): vy = -v."""
        self.vy = -(self.p["stomp"] if v is None else v)
        self.on_ground, self.riding, self.cut = False, None, True


# --------------------------------------------------------------------------- moves, simulated once

class _Flat:
    """A test world for the move table: ground at row 0 under the columns given, a spring maybe."""

    def __init__(self, cols, spring=None):
        self.cols, self.spring, self.height, self.width = set(cols), spring, 40, 10 ** 6

    def tile(self, c, r):
        return "#" if (r == 0 and c in self.cols) else "."

    def solid(self, c, r):
        return self.tile(c, r) == "#"

    def spring_at(self, x, y):
        if self.spring is not None and abs(x - (self.spring + 0.5)) < 0.45 and abs(y) < 0.3:
            return {"kind": "spring"}
        return None


_MOVES = None


def moves():
    """The move table: each a dict with "name", "dir", "from" (cells the move starts behind the cell
    it leaves from: 2 for a run-up), "inputs" [(move, jump)] per tick, and the path "x", "y", "vy"
    (arrays per tick, relative to the start cell's middle and the feet) with "air", the first tick in
    the air. Simulated with Body at DT."""
    global _MOVES
    if _MOVES is not None:
        return _MOVES
    out = []

    def sim(name, d, ground, inputs_at, behind=0, spring=None, ticks=180):
        b = Body(0.5, 0.0)
        b.on_ground = True
        w = _Flat(ground, spring)
        xs, ys, vys, vxs, ins, air = [], [], [], [], [], None
        for k in range(ticks):
            mv, jp = inputs_at(k, b)
            ins.append((mv, jp))
            b.step(DT, w, mv, jp)
            xs.append(b.x - 0.5)
            ys.append(b.y)
            vys.append(b.vy)
            vxs.append(b.vx)
            if air is None and not b.on_ground:
                air = k
            if b.y > 24:
                break
        out.append({"name": name, "dir": d, "from": behind, "inputs": ins, "x": np.array(xs), "y": np.array(ys),
                    "vy": np.array(vys), "vx": np.array(vxs), "air": air if air is not None else len(xs)})

    for d in (-1, 1):
        for hold, tag in ((10 ** 6, "full"), (7, "short")):
            sim(f"jump_{tag}", d, [0], lambda k, b, d=d, hold=hold: (d, k < hold))
            state = {}

            def run(k, b, d=d, hold=hold, state=state):
                if "t" not in state and (b.x - 0.5) * d >= 2.0:
                    state["t"] = k
                t = state.get("t")
                return d, (t is not None and k - t < hold)
            sim(f"run_{tag}", d, [0, d, 2 * d], run, behind=2)
            for steer in (5, 10, 18, 28):                # aimed: push for a while, then let go
                sim(f"hop{steer}_{tag}", d, [0], lambda k, b, d=d, hold=hold, steer=steer: (d if k < steer else 0, k < hold))
        sim("drop", d, [0], lambda k, b, d=d: (d, False))
        for after, tag in ((d, "on"), (0, "still"), (-d, "back")):
            st = {}

            def spr(k, b, d=d, after=after, st=st):
                if not st and b.vy < -1:
                    st["t"] = k
                return (after if st else d), False
            sim(f"spring_{tag}", d, [0, d], spr, behind=1, spring=d)
    for hold, tag in ((10 ** 6, "full"), (7, "short")):
        sim(f"up_{tag}", 0, [0], lambda k, b, hold=hold: (0, k < hold))
    _MOVES = out
    return out


# --------------------------------------------------------------------------- where you can go

E, S, O, Z, L, V = 0, 1, 2, 3, 4, 5      # cell codes: empty, solid, one-way, hazard, ladder, void


class Graph:
    """Standing places and the moves between them for a level (solve() makes it): nodes (c, r) are
    cells you can stand in (the feet on the cell's bottom), edges[node] = [(to, how)] where how is
    ("walk",), ("climb", -1 | 1) or ("move", index into moves(), the tick it lands on)."""

    def __init__(self, lv):
        self.lv = lv
        H, W = lv.height, lv.width
        k = np.zeros((H + 1, W + 2), np.int8)
        for r in range(H):
            for c in range(W):
                t = lv.grid[r][c]
                if t in SOLID:
                    k[r, c + 1] = S
                elif t == "=":
                    k[r, c + 1] = O
                elif t in HAZARD:
                    k[r, c + 1] = Z
                elif t == "H":
                    k[r, c + 1] = O if (r == 0 or lv.grid[r - 1][c] != "H") else L
        k[:, 0] = S
        k[:, W + 1] = S
        k[H, :] = V
        self.codes = k
        self.bridges = set()
        for e in lv.find("platform"):                  # moving platforms: a bridge along their path
            if e["axis"] == "x":
                r = int(e["y"])
                for c in range(int(min(e["a"], e["b"])), int(max(e["a"], e["b"]) + e["w"])):
                    self.bridges.add((c, r))
            else:
                c0 = int(e["x"])
                for r in range(int(min(e["a"], e["b"])), int(max(e["a"], e["b"])) + 1):
                    for c in range(c0, c0 + int(e["w"])):
                        self.bridges.add((c, r))
        for c, r in self.bridges:
            if 0 <= r < H and 0 <= c < W and k[r, c + 1] == E:
                k[r, c + 1] = O
        self.springs = {(int(e["x"]), int(round(e["y"])) - 1) for e in lv.find("spring")}
        self.edges = {}

    def code(self, c, r):
        if r < 0:
            return E
        if r >= self.lv.height:
            return V
        if c < 0 or c >= self.lv.width:
            return S
        return int(self.codes[r, c + 1])

    def node(self, c, r):
        """True if you can stand in cell (c, r): open there and above, ground (or a ledge) under it."""
        return (self.code(c, r) in (E, L) and self.code(c, r - 1) in (E, L, O)
                and self.code(c, r + 1) in (S, O))

    def _path(self, mv, c, r, shift):
        """Where a move from node (c, r) lands: the node, or None if it hits a wall, a hazard or falls."""
        a = mv["air"]
        X = mv["x"][a:] + c + 0.5 + shift
        Y = mv["y"][a:] + r + 1
        if len(X) < 2:
            return None
        hw, h, e = 0.35 - 0.01, 1.4, 1e-4
        px = np.stack([X - hw, X + hw, X], 1)
        cols = np.floor(px).astype(int) + 1
        cols = np.clip(cols, 0, self.lv.width + 1)
        feet = np.floor(Y - e).astype(int)
        upper = [np.floor(Y - h + e).astype(int), np.floor(Y - h / 2).astype(int)]
        H = self.lv.height

        def look(rows):
            rr = np.clip(rows, -1, H)
            cc = cols
            out = self.codes[np.clip(rr, 0, H)[:, None], cc]
            out = np.where((rr < 0)[:, None], E, out)
            return out
        fk = look(feet)
        uk = np.concatenate([look(u) for u in upper], 1)
        bad_up = np.any((uk == S) | (uk == Z) | (uk == V), 1)
        bad_feet = np.any((fk == Z) | (fk == V), 1)
        sup = np.any((fk == S) | (fk == O), 1)
        prev = np.concatenate([[mv["y"][a - 1] + r + 1 if a > 0 else Y[0]], Y[:-1]])
        landing = sup & (prev <= feet + 1e-6) & (mv["vy"][a:] >= 0)
        wall = np.any(fk == S, 1) & ~landing
        stop = bad_up | bad_feet | landing | wall
        idx = np.nonzero(stop)[0]
        if len(idx) == 0:
            return None
        i = idx[0]
        if not landing[i] or bad_up[i] or bad_feet[i]:
            return None
        rr = feet[i]
        x = X[i]
        # it slides on after landing: where it stops must still be over ground (ice: further)
        v = float(mv["vx"][a + i])
        under = [cc - 1 for cc in cols[i] if self.code(cc - 1, rr) in (S, O)]
        icy = any(self.lv.tile(q, rr) == "I" for q in under)
        k = PHYS["decel"] * (PHYS["ice"] if icy else 1.0)
        end = x + math.copysign(v * v / (2 * k) + 0.25, v) if abs(v) > 0.05 else x
        reach = hw - 0.12                    # it can stand with its middle this far past an edge
        for p in np.linspace(x, end, max(2, int(abs(end - x) * 4) + 2)):
            if not any(self.code(q, rr) in (S, O) for q in {_f(p - reach), _f(p), _f(p + reach)}):
                return None
        cands = [q for q in {_f(end - reach), _f(end), _f(end + reach)} if self.node(q, rr - 1)]
        if not cands:
            return None
        return (min(cands, key=lambda q: abs(q + 0.5 - end)), int(rr) - 1), a + int(i)

    def moves_from(self, n):
        if n in self.edges:
            return self.edges[n]
        c, r = n
        out = []
        for d in (-1, 1):
            if self.node(c + d, r):
                out.append(((c + d, r), ("walk",)))
        if self.code(c, r) == L or self.code(c, r + 1) in (O, L) and self.lv.tile(c, r + 1) == "H":
            up = r
            while self.lv.tile(c, up) == "H":
                up -= 1
            if up < r and self.node(c, up):
                out.append(((c, up), ("climb", -1)))
            down = r + 1
            while self.lv.tile(c, down) == "H":
                down += 1
            if down > r + 1 and self.node(c, down - 1):
                out.append(((c, down - 1), ("climb", 1)))
        if self.lv.tile(c, r) == "H" and self.code(c, r - 1) in (E, L):
            up = r
            while self.lv.tile(c, up) == "H":
                up -= 1
            if self.node(c, up):
                out.append(((c, up), ("climb", -1)))
        for i, mv in enumerate(moves()):
            d, behind = mv["dir"], mv["from"]
            name = mv["name"]
            if name.startswith("spring"):
                if (c + d, r) not in self.springs:
                    continue
            elif behind:                                 # a run-up: not on ice, where you can't get going
                if not all(self.node(c + k * d, r) and self.lv.tile(c + k * d, r + 1) != "I"
                           for k in range(0, behind + 1)):
                    continue
            elif name == "drop":
                if self.node(c + d, r):
                    continue
            ends = [self._path(mv, c, r, s * (d or 1)) for s in (-0.12, 0.0, 0.12)]
            if all(x is not None for x in ends) and ends[1][0] != n:
                out.append((ends[1][0], ("move", i, ends[1][1])))
        self.edges[n] = out
        return out

    def reach(self, start):
        """{node: (from node, how)} for every node reachable from start (breadth first)."""
        seen = {start: None}
        q = [start]
        for n in q:
            for to, how in self.moves_from(n):
                if to not in seen:
                    seen[to] = (n, how)
                    q.append(to)
        return seen

    def path(self, start, goal, seen=None):
        """[(node, how)] from start to goal, how being the move into node (None for the start): the
        cheapest way, walking and climbing a tile at a time costing least, so it only jumps when it
        has to (or it saves a long way round)."""
        if seen is not None and goal not in seen:
            return None
        best, back = {start: 0.0}, {start: None}
        q = [(0.0, start)]
        while q:
            cost, n = heapq.heappop(q)
            if n == goal:
                break
            if cost > best[n]:
                continue
            for to, how in self.moves_from(n):
                step = 1.0 if how[0] == "walk" else (abs(to[1] - n[1]) * 0.6 + 1 if how[0] == "climb"
                                                     else abs(to[0] - n[0]) + 3.0)
                if cost + step < best.get(to, 1e18):
                    best[to], back[to] = cost + step, (n, how)
                    heapq.heappush(q, (cost + step, to))
        if goal not in back:
            return None
        out, n = [], goal
        while back[n] is not None:
            out.append((n, back[n][1]))
            n = back[n][0]
        out.append((start, None))
        return out[::-1]


def node_at(x, y):
    return _f(x), _f(y - 1e-3)


def solve(lv):
    """The level's Graph, reach from the start and the route to the goal ([(node, how)], or None)."""
    g = Graph(lv)
    s, goal = node_at(*lv.start), node_at(*lv.goal)
    seen = g.reach(s)
    return g, seen, g.path(s, goal, seen)


# --------------------------------------------------------------------------- making a level

class _Builder:
    def __init__(self, theme, seed, length, difficulty, movers, enemies, attempt):
        self.t = THEMES[theme]
        self.theme = theme
        self.rng = random.Random(f"platformer-{theme}-{seed}-{attempt}")
        self.W, self.H = length, HEIGHT
        self.g = [["."] * length for _ in range(self.H)]
        self.ents, self.blocks = [], {}
        self.base, self.movers, self.enemies = difficulty, movers, enemies

    def put(self, c, r, ch):
        if 0 <= c < self.W and 0 <= r < self.H:
            self.g[r][c] = ch

    def ground(self, x0, x1, top, ch="#"):
        for c in range(x0, x1):
            for r in range(max(0, top), self.H):
                self.put(c, r, ch if r == top else "#")

    def ent(self, kind, x, y, **kw):
        e = dict(kind=kind, x=round(float(x), 3), y=round(float(y), 3), **kw)
        self.ents.append(e)
        return e

    def foe(self, c0, c1, top, kind=None):
        if not self.enemies:
            return
        kinds = [k for k in ("walker", "hopper", "spiker", "shooter") if k in self.t["enemies"]]
        if self.d < 0.35:
            kinds = ["walker"]
        kind = kind or self.rng.choice(kinds)
        asset, variant = self.t["enemies"][kind]
        c = self.rng.randint(c0, max(c0, c1 - 1))
        self.ent("enemy", c + 0.5, top, type=kind, asset=asset, variant=variant, range=[c0 + 0.5, c1 - 0.5])

    def flyer(self, c0, c1, y):
        if self.enemies and "flyer" in self.t["enemies"]:
            asset, variant = self.t["enemies"]["flyer"]
            self.ent("enemy", (c0 + c1) / 2, y, type="flyer", asset=asset, variant=variant, range=[c0 + 0.5, c1 - 0.5])

    def decor(self, c, top):
        if self.rng.random() < 0.5:
            self.ent("decor", c + 0.5, top, name=self.rng.choice(self.t["decor"]))

    # ---- pieces, left to right: each from column x with the ground's top at row top
    def flat(self, x, top, n, foes=True):
        ch = "I" if (self.t["ice"] and self.rng.random() < 0.35 and n >= 5) else "#"
        self.ground(x, x + n, top, ch)
        for c in range(x + 1, x + n - 1, 3):
            self.decor(c, top)
        if foes and n >= 5 and self.rng.random() < 0.3 + 0.7 * self.d:
            self.foe(x + 1, x + n - 1, top)
        return x + n, top

    def gap(self, x, top):
        n = self.rng.randint(2, 3 + int(self.d > 0.45))
        if self.rng.random() < 0.4:                     # liquid at the bottom
            for c in range(x, x + n):
                self.put(c, self.H - 2, "~")
                self.put(c, self.H - 1, "w")
        nt = max(5, min(self.H - 3, top + self.rng.choice([-1, 0, 0, 1])))
        if self.rng.random() < 0.15 + 0.5 * self.d and n >= 3:
            self.flyer(x - 1, x + n + 1, top - 3.5)
        return self.flat(x + n, nt, self.rng.randint(4, 6), foes=False)

    def step(self, x, top):
        nt = top - self.rng.randint(1, 3) if self.rng.random() < 0.55 else top + self.rng.randint(1, 4)
        nt = max(6, min(self.H - 3, nt))
        return self.flat(x, nt, self.rng.randint(4, 8))

    def stairs(self, x, top):
        k = self.rng.randint(2, 4)
        for i in range(k):
            self.ground(x + 2 * i, x + 2 * i + 2, max(6, top - i))
        return self.flat(x + 2 * k, max(6, top - k + 1), 4)

    def pillars(self, x, top):
        c = x
        for i in range(self.rng.randint(2, 4)):
            c += self.rng.randint(2, 3)
            w = self.rng.randint(1, 2)
            h = max(6, min(self.H - 3, top + self.rng.randint(-2, 1)))
            for q in range(c, c + w):
                for r in range(h, self.H):
                    self.put(q, r, "X" if r == h else "#")
            c += w
        c += self.rng.randint(2, 3)
        return self.flat(c, top, 5, foes=False)

    def floats(self, x, top):
        c = x
        rows = []
        for i in range(self.rng.randint(2, 4)):
            c += self.rng.randint(2, 3)
            w = self.rng.randint(2, 4)
            r = max(5, min(self.H - 4, top + self.rng.randint(-3, 1)))
            ch = "=" if self.rng.random() < 0.5 else "X"
            for q in range(c, c + w):
                self.put(q, r, ch)
            rows.append((c, w, r))
            c += w
        c += self.rng.randint(2, 3)
        if self.rng.random() < 0.5:
            for q in range(x, c):
                self.put(q, self.H - 2, "~")
                self.put(q, self.H - 1, "w")
        return self.flat(c, top, 5, foes=False)

    def blocks_row(self, x, top):
        x1, _ = self.flat(x, top, 9)
        r = top - 4
        n = self.rng.randint(3, 5)
        c0 = x + 2
        for i in range(n):
            ch = "$" if self.rng.random() < 0.45 else "B"
            self.put(c0 + i, r, ch)
            if ch == "$":
                self.blocks[(c0 + i, r)] = self.rng.choice(BLOCK_ITEMS)
        return x1, top

    def spikes(self, x, top):
        x1, _ = self.flat(x, top, 8, foes=False)
        n = self.rng.randint(1, 2 + int(self.d > 0.4))
        c0 = x + 3
        for c in range(c0, c0 + n):
            self.put(c, top - 1, "^")
        return x1, top

    def ladder(self, x, top):
        h = self.rng.randint(5, 7)
        nt = max(4, top - h)
        x1, _ = self.flat(x, top, 3, foes=False)
        for r in range(nt, top):
            self.put(x1, r, "H")
        self.ground(x1 + 1, x1 + 5, nt)
        return self.flat(x1 + 5, nt, 4)

    def spring_wall(self, x, top):
        h = self.rng.randint(5, 6)
        nt = max(4, top - h)
        x1, _ = self.flat(x, top, 4, foes=False)
        self.ent("spring", x1 - 1.5, top)
        self.ground(x1, x1 + 5, nt)
        return self.flat(x1 + 5, nt, 3)

    def mover(self, x, top):
        n = self.rng.randint(7, 10)
        w = 3
        self.ent("platform", x + 0.5, top, axis="x", a=x + 0.5, b=x + n - w - 0.5, w=w,
                 speed=round(self.rng.uniform(2.0, 3.0), 2))
        for q in range(x, x + n):
            self.put(q, self.H - 2, "~")
            self.put(q, self.H - 1, "w")
        return self.flat(x + n, top, 5, foes=False)

    def lift(self, x, top):
        h = self.rng.randint(6, 8)
        nt = max(4, top - h)
        x1, _ = self.flat(x, top, 3, foes=False)
        self.ent("platform", x1, top, axis="y", a=float(top), b=float(nt), w=2,
                 speed=round(self.rng.uniform(2.0, 2.8), 2))
        self.ground(x1 + 2, x1 + 6, nt)
        return self.flat(x1 + 6, nt, 3)

    def pool(self, x, top):
        n = self.rng.randint(8, 12)
        for q in range(x, x + n):
            self.put(q, top, "~")
            for r in range(top + 1, self.H):
                self.put(q, r, "w")
        c = x + self.rng.randint(1, 2)
        while c < x + n - 2:
            for r in range(top - 1, self.H):
                self.put(c, r, "X" if r == top - 1 else "#")
            c += self.rng.randint(3, 4)
        return self.flat(x + n, top - 1 if self.rng.random() < 0.5 else top, 5, foes=False)

    def tunnel(self, x, top):
        n = self.rng.randint(10, 14)
        x1, _ = self.flat(x, top, n, foes=False)
        for c in range(x, x1):
            for r in range(0, max(0, top - 5)):
                self.put(c, r, "#")
        self.foe(x + 1, x1 - 1, top, "walker")
        for c in range(x + 2, x1 - 2, 2):
            self.ent("coin", c + 0.5, top - 1.5)
        return x1, top

    def arena(self, x, top):
        n = self.rng.randint(10, 14)
        x1, _ = self.flat(x, top, n, foes=False)
        for _ in range(2 + int(self.d > 0.5)):
            self.foe(x + 1, x1 - 1, top)
        return x1, top

    PIECES = {"gap": (3, 0.0), "step": (2, 0.0), "stairs": (1, 0.0), "pillars": (2, 0.15), "floats": (2, 0.25),
              "blocks_row": (2, 0.0), "spikes": (2, 0.1), "ladder": (1, 0.1), "spring_wall": (1, 0.2),
              "mover": (1, 0.3), "lift": (1, 0.35), "pool": (1, 0.3), "tunnel": (1, 0.2), "arena": (1, 0.3)}

    def build(self):
        top = self.H - 5
        x, top = self.flat(0, top, 8, foes=False)
        self.ent("start", 2.5, top)
        end = self.W - 12
        marks = [end * 0.36, end * 0.68]
        last = None
        while x < end:
            self.d = min(1.0, self.base + 0.5 * x / self.W)
            if marks and x >= marks[0]:
                marks.pop(0)
                x, top = self.flat(x, top, 6, foes=False)
                self.ent("checkpoint", x - 3.5, top)
                continue
            names = [k for k, (w, dmin) in self.PIECES.items() if self.d >= dmin and k != last
                     and (self.movers or k not in ("mover", "lift"))
                     and (self.t["roof"] or k != "tunnel")]
            weights = [self.PIECES[k][0] for k in names]
            last = self.rng.choices(names, weights)[0]
            x, top = getattr(self, last)(x, top)
        x, top = self.flat(x, top, self.W - x, foes=False)
        self.ent("goal", self.W - 5.5, top)
        if self.t["roof"]:
            self.roof()
        return self

    def roof(self):
        """A ceiling, high enough over everything to jump under."""
        low = []
        for c in range(self.W):
            rows = [r for r in range(self.H) if self.g[r][c] != "."]
            low.append(min(rows) if rows else self.H)
        for c in range(self.W):
            near = min(low[max(0, c - 2):c + 3])
            depth = max(0, near - 6 - self.rng.randint(0, 1))
            for r in range(depth):
                if self.g[r][c] == ".":
                    self.g[r][c] = "#"


def generate(theme="meadow", seed=0, length=0, difficulty=0.3, movers=True, enemies=True, coins=True):
    """A playable level (see the module doc): length in tiles (0: by seed, 150 to 230), difficulty 0..1
    at the start (it rises along the level). Tries layouts until the goal is reachable."""
    if theme not in THEMES:
        raise ValueError(f"unknown theme {theme!r}: use one of {sorted(THEMES)}")
    rng = random.Random(f"platformer-length-{theme}-{seed}")
    length = int(length) or rng.randint(150, 230)
    for attempt in range(40):
        b = _Builder(theme, seed, length, difficulty, movers, enemies, attempt).build()
        lv = Level(theme, seed, b.g, b.ents, b.blocks)
        g, seen, route = solve(lv)
        if route is None:
            continue
        ok = all(node_at(e["x"], e["y"]) in seen for e in lv.find("checkpoint"))
        if not ok:
            continue
        lv.attempts, lv.difficulty = attempt + 1, difficulty
        lv.route = [[list(n), list(how) if how else None] for n, how in route]
        _strip_unreachable(lv, seen)
        if coins:
            _treasure(lv, g, seen, route, random.Random(f"platformer-coins-{theme}-{seed}"))
        return lv
    raise RuntimeError(f"no playable {theme} level for seed {seed}")


def _strip_unreachable(lv, seen):
    """Drop the coins, springs and foes standing where nobody can get."""
    keep = []
    for e in lv.entities:
        if e["kind"] == "coin" and node_at(e["x"], e["y"] + 0.9) not in seen:
            continue
        keep.append(e)
    lv.entities = keep


def _treasure(lv, g, seen, route, rng):
    """Coins along jumps on the route and over blocks; gems on the hardest ledges off it."""
    on_route = {n for n, _ in route}
    M = moves()
    used = set()
    for (n, how), (m, _) in zip(route[1:], route[:-1]):
        if not how or how[0] != "move" or rng.random() < 0.5:
            continue
        mv = M[how[1]]
        a = mv["air"]
        c, r = m
        for i in range(a + 6, how[2] - 3, 8):
            x, y = mv["x"][i] + c + 0.5, mv["y"][i] + r + 1 - 0.7
            cell = (_f(x), _f(y))
            if cell in used or lv.tile(*cell) != "." or lv.tile(cell[0], cell[1] + 1) in HAZARD:
                continue
            used.add(cell)
            lv.entities.append({"kind": "coin", "x": round(cell[0] + 0.5, 3), "y": round(cell[1] + 0.5, 3)})
    for (c, r) in list(lv.blocks) + [k for k in _brick_cells(lv)]:
        if lv.tile(c, r - 1) == "." and (c, r - 1) not in used and rng.random() < 0.5:
            used.add((c, r - 1))
            lv.entities.append({"kind": "coin", "x": c + 0.5, "y": r - 0.5})
    off = [n for n in seen if n not in on_route]
    off.sort(key=lambda n: (n[1], rng.random()))
    gems = []
    for n in off:
        if all(abs(n[0] - q[0]) > 20 for q in gems):
            gems.append(n)
        if len(gems) == 3:
            break
    for c, r in gems:
        lv.entities.append({"kind": "gem", "x": c + 0.5, "y": r + 0.5})


def _brick_cells(lv):
    return [(c, r) for r in range(lv.height) for c in range(lv.width) if lv.grid[r][c] == "B"]


# --------------------------------------------------------------------------- foes

class Foe:
    """A foe from a level's enemy entity: walker (patrols, turns at walls and edges), hopper (hops
    along), flyer (bobs along its range), shooter (stands and shoots at you: shots()), spiker (a
    walker you mustn't land on). step(dt, lv, player) moves it; stompable says whether landing on it
    kills it."""

    SPEED = {"walker": 1.6, "hopper": 2.2, "flyer": 2.0, "shooter": 0.0, "spiker": 1.2}

    def __init__(self, e, seed=0):
        self.e, self.type = e, e["type"]
        self.body = Body(e["x"], e["y"], w=0.8, h=0.9 if e["type"] != "spiker" else 1.0)
        self.dir = -1
        self.alive, self.t, self.cool = True, random.Random(seed).random() * 2, 1.0
        self.home = e["y"]
        self.stompable = self.type != "spiker"
        self.shots = []

    @property
    def x(self):
        return self.body.x

    @property
    def y(self):
        return self.body.y

    def step(self, dt, lv, player=None):
        if not self.alive:
            return []
        self.t += dt
        b = self.body
        lo, hi = self.e["range"]
        if self.type == "flyer":
            b.x += self.dir * self.SPEED["flyer"] * dt
            b.y = self.home + math.sin(self.t * 2.2) * 1.2
            if (b.x < lo and self.dir < 0) or (b.x > hi and self.dir > 0):
                self.dir = -self.dir
            return []
        mv = self.dir * self.SPEED[self.type] / PHYS["run"]
        jump = False
        if self.type == "hopper":
            jump = b.on_ground and (self.t % 1.6) < 0.1
            b.p = dict(b.p, jump=12.0)
        if self.type == "shooter":
            mv = 0.0
            if player is not None:
                self.dir = 1 if player.x > b.x else -1
                self.cool -= dt
                if self.cool <= 0 and abs(player.x - b.x) < 11 and abs(player.y - b.y) < 4:
                    self.cool = 2.2
                    self.shots.append({"x": b.x + self.dir * 0.5, "y": b.y - 0.6, "vx": self.dir * 6.0, "life": 3.0})
        ev = b.step(dt, lv, mv, jump)
        if self.type != "shooter" and b.on_ground:      # turn at walls, edges and the ends of the range
            ahead = b.x + self.dir * 0.6
            wall = lv.solid(_f(ahead), _f(b.y - 0.5))
            edge = not (lv.solid(_f(ahead), _f(b.y + 0.1)) or lv.tile(_f(ahead), _f(b.y + 0.1)) == "=")
            if wall or edge or (b.x < lo and self.dir < 0) or (b.x > hi and self.dir > 0):
                self.dir = -self.dir
        for s in self.shots:
            s["x"] += s["vx"] * dt
            s["life"] -= dt
        self.shots = [s for s in self.shots if s["life"] > 0 and not lv.solid(_f(s["x"]), _f(s["y"]))]
        if any(e[0] == "dead" for e in ev):
            self.alive = False
        return ev

    def touch(self, player):
        """How the player meets this foe: "stomp", "hurt" or None."""
        if not self.alive:
            return None
        p, b = player, self.body
        if abs(p.x - b.x) > (p.w + b.w) / 2 or p.y < b.y - b.h - 0.05 or p.y - p.h > b.y:
            return None
        if p.vy > 0 and p.y < b.y - b.h * 0.45:
            return "stomp" if self.stompable else "hurt"
        return "hurt"


# --------------------------------------------------------------------------- a bot that plays it

class Bot:
    """Plays a level along solve()'s plan with Body: each tick, controls() gives (move, jump, climb)
    for the body. It stands still on a node, then replays a move's inputs, walks or climbs; when it
    lands it plans again from where it is. For tests and attract modes (no moving platforms)."""

    def __init__(self, lv, body):
        self.lv, self.b = lv, body
        self.g = Graph(lv)
        self.goal = node_at(*lv.goal)
        self.plan, self.doing, self.k, self.target = None, None, 0, None
        self.at = node_at(body.x, body.y)

    def _where(self):
        """The node it stands on: the one it was heading for if it's there, else under its middle."""
        b, t = self.b, self.target
        if t is not None and t[1] == node_at(b.x, b.y)[1] and abs(t[0] + 0.5 - b.x) < 0.9 and self.g.node(*t):
            return t
        here = node_at(b.x, b.y)
        for c in (here[0], _f(b.x - 0.3), _f(b.x + 0.3)):
            if self.g.node(c, here[1]):
                return (c, here[1])
        return here

    def controls(self, dt=DT):
        b = self.b
        if self.doing is None:
            if not (b.on_ground or b.climbing):
                return 0, False, 0
            if not self.plan:
                self.at = self._where()
                p = self.g.path(self.at, self.goal)
                self.plan = p[1:] if p else []
                if not self.plan:
                    return 0, False, 0
            to, how = self.plan[0]
            if how[0] == "move":                              # settle on the middle of the cell first
                d = self.at[0] + 0.5 - b.x
                if abs(d) > 0.06 or abs(b.vx) > 0.05:
                    return (self._toward(d) if abs(d) > 0.06 else 0.0), False, 0
            self.plan.pop(0)
            while how[0] == "walk" and self.plan and self.plan[0][1][0] == "walk" \
                    and (self.plan[0][0][0] - to[0]) * (to[0] - self.at[0]) > 0:
                to = self.plan.pop(0)[0]                          # one walk along the whole stretch
            self.doing, self.k, self.target = how, 0, to
        how = self.doing
        if how[0] == "walk":
            d = self.target[0] + 0.5 - b.x
            if abs(d) < 0.1:
                self.doing, self.at = None, self.target
                return 0, False, 0
            return self._toward(d), False, 0
        if how[0] == "climb":
            if node_at(b.x, b.y) == self.target and b.on_ground and not b.climbing:
                self.doing, self.at = None, self.target
                return 0, False, 0
            return 0, False, how[1]
        mv = moves()[how[1]]
        if self.k < len(mv["inputs"]) and not (self.k > mv["air"] + 1 and b.on_ground):
            m, j = mv["inputs"][self.k]
            self.k += 1
            return m, j, 0
        self.doing, self.plan = None, None                    # landed: plan again from here
        return 0, False, 0

    def _toward(self, d):
        """The input that heads d tiles away without overshooting (gently on ice)."""
        b = self.b
        v = max(-1.0, min(1.0, d * 4 / PHYS["run"])) * PHYS["run"] * (0.35 if b.on_ice else 1.0)
        return max(-1.0, min(1.0, (v - b.vx) / PHYS["run"] * 3 + v / PHYS["run"]))


# --------------------------------------------------------------------------- painting: tiles, items, backdrop

def _noise(size, seed, scale=4.0):
    return value_noise(size, scale, np.random.default_rng(seed))


def _shade(rgb, k):
    return tuple(int(max(0, min(255, v * k))) for v in rgb)


def _fill(t, rgb, a=255):
    out = np.zeros((t, t, 4), np.uint8)
    out[..., :3] = rgb
    out[..., 3] = a
    return out


def _textured(t, rgb, seed, amount=0.18, scale=3.0):
    n = _noise(t, seed, scale)
    img = np.zeros((t, t, 4), np.uint8)
    k = 1.0 + (n - 0.5) * 2 * amount
    img[..., :3] = np.clip(np.array(rgb)[None, None, :] * k[..., None], 0, 255)
    img[..., 3] = 255
    return img


def _ground(t, th, mask, seed):
    """A ground tile for a mask of open sides (1 N, 2 E, 4 S, 8 W): earth, a cap on top, rims."""
    img = _textured(t, th["ground"], seed, 0.2, 3.0)
    rng = np.random.default_rng(seed)
    for _ in range(t // 4):                                   # pebbles
        x, y = rng.integers(1, t - 2, 2)
        img[y:y + 2, x:x + 2, :3] = _shade(th["ground"], rng.uniform(0.6, 0.8))
    e = max(1, t // 16)
    if mask & 1:
        cap = int(t * 0.28)
        wave = (np.sin(np.arange(t) * 2 * math.pi / t * 2 + seed) * t * 0.05 + cap).astype(int)
        top = _textured(t, th["top"], seed + 7, 0.12, 4.0)
        for x in range(t):
            img[:wave[x], x, :3] = top[:wave[x], x, :3]
            img[wave[x]:wave[x] + e, x, :3] = _shade(th["top"], 0.62)
        img[:e, :, :3] = _shade(th["top"], 1.15)
    if mask & 2:
        img[:, t - e:, :3] = _shade(th["ground"], 0.55)
    if mask & 8:
        img[:, :e, :3] = _shade(th["ground"], 0.55)
    if mask & 4:
        img[t - e:, :, :3] = _shade(th["ground"], 0.5)
    return img


def _brick(t, rgb, seed):
    img = _textured(t, rgb, seed, 0.12)
    m = _shade(rgb, 0.55)
    e = max(1, t // 16)
    half = t // 2
    img[half - e // 2:half + (e + 1) // 2, :, :3] = m
    img[:e, :, :3] = m
    img[:half, t // 2 - e // 2:t // 2 + (e + 1) // 2, :3] = m
    img[half:, :e, :3] = m
    img[e:half - e, e:, :3] = np.minimum(255, img[e:half - e, e:, :3].astype(int) + 14)
    return img


def _block(t, rgb, seed, mark=None, glint=0.0):
    img = _textured(t, rgb, seed, 0.08)
    e = max(1, t // 12)
    img[:e, :, :3] = _shade(rgb, 1.3)
    img[:, :e, :3] = _shade(rgb, 1.2)
    img[t - e:, :, :3] = _shade(rgb, 0.55)
    img[:, t - e:, :3] = _shade(rgb, 0.6)
    for x, y in ((2 * e, 2 * e), (t - 3 * e, 2 * e), (2 * e, t - 3 * e), (t - 3 * e, t - 3 * e)):
        img[y:y + e, x:x + e, :3] = _shade(rgb, 0.5)
    if mark:                                                   # a diamond, the bonus block's sign
        yy, xx = np.mgrid[0:t, 0:t]
        d = np.abs(xx - t / 2 + 0.5) + np.abs(yy - t / 2 + 0.5)
        img[d < t * 0.26, :3] = mark
        img[(d < t * 0.26) & (d > t * 0.17), :3] = _shade(mark, 0.7)
        if glint:
            img[(d < t * 0.1), :3] = (255, 255, 240)
    return img


def _sprite(t):
    return np.zeros((t, t, 4), np.uint8)


def _disc(img, cx, cy, rx, ry, rgb, a=255):
    t = img.shape[0]
    yy, xx = np.mgrid[0:t, 0:t]
    m = ((xx + 0.5 - cx) / max(rx, 0.5)) ** 2 + ((yy + 0.5 - cy) / max(ry, 0.5)) ** 2 <= 1
    img[m, :3] = rgb
    img[m, 3] = a
    return m


def _poly(img, pts, rgb, a=255):
    """Fill a convex polygon (pixel coordinates, either winding)."""
    t = img.shape[0]
    yy, xx = np.mgrid[0:t, 0:t] + 0.5
    pos = np.ones((t, t), bool)
    neg = np.ones((t, t), bool)
    for i in range(len(pts)):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % len(pts)]
        cr = (x1 - x0) * (yy - y0) - (y1 - y0) * (xx - x0)
        pos &= cr >= 0
        neg &= cr <= 0
    inside = pos | neg
    img[inside, :3] = rgb
    img[inside, 3] = a
    return inside


def _rect(img, x0, y0, x1, y1, rgb, a=255):
    img[int(y0):int(y1), int(x0):int(x1), :3] = rgb
    img[int(y0):int(y1), int(x0):int(x1), 3] = a


def _decor(name, t, th, seed):
    img = _sprite(t)
    rng = random.Random(seed)
    if name in ("bush", "fern", "snowbank"):
        col = {"bush": (60, 140, 56), "fern": (72, 150, 70), "snowbank": (236, 242, 250)}[name]
        for k in range(4):
            _disc(img, t * (0.25 + 0.17 * k), t * (0.72 - 0.08 * (k % 2)), t * 0.2, t * 0.22, _shade(col, 0.85 + 0.1 * k))
        _rect(img, 0, t * 0.92, t, t, (0, 0, 0), 0)
    elif name == "flower":
        _rect(img, t * 0.47, t * 0.45, t * 0.53, t, (60, 130, 50))
        c = rng.choice([(236, 80, 80), (246, 200, 60), (180, 110, 230)])
        for a in range(5):
            _disc(img, t / 2 + math.cos(a * 1.256) * t * 0.1, t * 0.4 + math.sin(a * 1.256) * t * 0.1,
                  t * 0.08, t * 0.08, c)
        _disc(img, t / 2, t * 0.4, t * 0.06, t * 0.06, (250, 230, 120))
    elif name in ("rock", "skull"):
        col = (130, 126, 120) if name == "rock" else (232, 224, 204)
        _disc(img, t / 2, t * 0.78, t * 0.32, t * 0.22, col)
        _disc(img, t * 0.42, t * 0.72, t * 0.12, t * 0.08, _shade(col, 1.2))
        if name == "skull":
            _disc(img, t * 0.4, t * 0.76, t * 0.05, t * 0.05, (30, 30, 30))
            _disc(img, t * 0.6, t * 0.76, t * 0.05, t * 0.05, (30, 30, 30))
    elif name in ("crystal", "icicle"):
        col = (150, 110, 230) if name == "crystal" else (200, 230, 250)
        for k, (x, h) in enumerate(((0.35, 0.5), (0.55, 0.7), (0.72, 0.4))):
            _poly(img, [(t * (x - 0.09), t), (t * x, t * (1 - h)), (t * (x + 0.09), t)], _shade(col, 0.8 + 0.15 * k))
        if name == "icicle":
            img[:] = img[::-1]
    elif name == "mushroom":
        _rect(img, t * 0.44, t * 0.6, t * 0.56, t, (230, 220, 200))
        _disc(img, t / 2, t * 0.6, t * 0.26, t * 0.16, (200, 70, 60))
        _rect(img, 0, t * 0.6, t, t * 0.62, (0, 0, 0), 0)
    elif name == "torch":
        _rect(img, t * 0.45, t * 0.45, t * 0.55, t * 0.9, (110, 76, 46))
        _disc(img, t / 2, t * 0.38, t * 0.12, t * 0.16, (250, 170, 60))
        _disc(img, t / 2, t * 0.42, t * 0.06, t * 0.08, (255, 240, 170))
    elif name == "banner":
        _rect(img, t * 0.3, t * 0.05, t * 0.7, t * 0.75, (150, 40, 50))
        _poly(img, [(t * 0.3, t * 0.74), (t * 0.5, t * 0.9), (t * 0.7, t * 0.74)], (150, 40, 50))
        _disc(img, t / 2, t * 0.35, t * 0.1, t * 0.1, (230, 190, 80))
    elif name == "chain":
        for k in range(5):
            _disc(img, t / 2, t * (0.1 + 0.18 * k), t * 0.06, t * 0.09, (90, 90, 96))
    elif name == "barrel":
        _rect(img, t * 0.25, t * 0.4, t * 0.75, t, (130, 86, 50))
        _rect(img, t * 0.25, t * 0.55, t * 0.75, t * 0.6, (70, 70, 76))
        _rect(img, t * 0.25, t * 0.82, t * 0.75, t * 0.87, (70, 70, 76))
    elif name in ("pine", "palm", "cactus"):
        if name == "pine":
            _rect(img, t * 0.46, t * 0.7, t * 0.54, t, (100, 70, 44))
            for k in range(3):
                _poly(img, [(t * (0.18 + 0.06 * k), t * (0.75 - 0.2 * k)), (t / 2, t * (0.35 - 0.12 * k)),
                            (t * (0.82 - 0.06 * k), t * (0.75 - 0.2 * k))], _shade((40, 110, 70), 0.9 + 0.1 * k))
            img[:int(t * 0.3), :, :3] = np.where(img[:int(t * 0.3), :, 3:4] > 0, 236, img[:int(t * 0.3), :, :3])
        elif name == "palm":
            _rect(img, t * 0.46, t * 0.3, t * 0.54, t, (140, 100, 60))
            for a in (-0.9, -0.3, 0.3, 0.9):
                _disc(img, t / 2 + a * t * 0.3, t * 0.3 + abs(a) * t * 0.08, t * 0.18, t * 0.06, (70, 150, 70))
        else:
            _rect(img, t * 0.42, t * 0.3, t * 0.58, t, (70, 140, 70))
            _rect(img, t * 0.22, t * 0.5, t * 0.32, t * 0.75, (70, 140, 70))
            _rect(img, t * 0.22, t * 0.68, t * 0.42, t * 0.75, (70, 140, 70))
            _rect(img, t * 0.68, t * 0.42, t * 0.78, t * 0.65, (70, 140, 70))
            _rect(img, t * 0.58, t * 0.6, t * 0.78, t * 0.66, (70, 140, 70))
    return img


def _items(t, th, liquid):
    out = {}
    for k in range(4):                                        # a coin turning
        img = _sprite(t)
        w = abs(math.cos(k * math.pi / 4)) * 0.3 + 0.04
        _disc(img, t / 2, t / 2, t * w, t * 0.32, (236, 190, 50))
        _disc(img, t / 2, t / 2, t * w * 0.6, t * 0.22, (252, 222, 100))
        out[f"coin_{k}"] = img
    for k in range(2):
        img = _sprite(t)
        _poly(img, [(t * 0.5, t * 0.15), (t * 0.82, t * 0.42), (t * 0.5, t * 0.86), (t * 0.18, t * 0.42)],
              (90, 200, 230) if k == 0 else (140, 230, 250))
        _poly(img, [(t * 0.5, t * 0.2), (t * 0.66, t * 0.42), (t * 0.5, t * 0.5), (t * 0.34, t * 0.42)],
              (200, 250, 255))
        out[f"gem_{k}"] = img
    img = _sprite(t)
    _disc(img, t * 0.37, t * 0.4, t * 0.17, t * 0.17, (220, 50, 60))
    _disc(img, t * 0.63, t * 0.4, t * 0.17, t * 0.17, (220, 50, 60))
    _poly(img, [(t * 0.21, t * 0.46), (t * 0.79, t * 0.46), (t * 0.5, t * 0.84)], (220, 50, 60))
    _disc(img, t * 0.34, t * 0.36, t * 0.05, t * 0.05, (255, 170, 170))
    out["heart"] = img
    img = _sprite(t)
    _poly(img, [(t * 0.2, t * 0.18), (t * 0.8, t * 0.18), (t * 0.8, t * 0.5), (t * 0.5, t * 0.88),
                (t * 0.2, t * 0.5)], (70, 120, 210))
    _poly(img, [(t * 0.3, t * 0.26), (t * 0.7, t * 0.26), (t * 0.7, t * 0.48), (t * 0.5, t * 0.76),
                (t * 0.3, t * 0.48)], (230, 200, 90))
    out["shield"] = img
    for k, up in enumerate((False, True)):                    # checkpoint: a flag down, then up
        img = _sprite(t)
        _rect(img, t * 0.2, t * 0.08, t * 0.27, t, (200, 200, 206))
        y = 0.1 if up else 0.62
        _poly(img, [(t * 0.27, t * y), (t * 0.85, t * (y + 0.14)), (t * 0.27, t * (y + 0.28))],
              (70, 200, 90) if up else (150, 150, 150))
        out[f"checkpoint_{k}"] = img
    for k in range(2):                                         # the goal: a banner that waves
        img = _sprite(t)
        _rect(img, t * 0.12, t * 0.02, t * 0.2, t, (220, 200, 120))
        for x in range(int(t * 0.2), int(t * 0.92)):
            yo = math.sin((x / t) * 6 + k * 2.5) * t * 0.04
            for y in range(int(t * 0.08 + yo), int(t * 0.5 + yo)):
                chk = ((x * 6 // t) + (int(y - yo) * 6 // t)) % 2
                img[y, x, :3] = (250, 250, 250) if chk else (30, 30, 36)
                img[y, x, 3] = 255
        out[f"goal_{k}"] = img
    for k, h in enumerate((0.45, 0.25)):                       # a spring, set and sprung
        img = _sprite(t)
        _rect(img, t * 0.15, t * 0.85, t * 0.85, t, (90, 90, 100))
        y0 = t * (0.85 - h)
        for i in range(4):
            yy = y0 + (t * 0.85 - y0) * i / 4
            _rect(img, t * 0.28, yy, t * 0.72, yy + max(1, t // 16), (180, 180, 190))
        _rect(img, t * 0.12, y0 - t * 0.1, t * 0.88, y0, (220, 70, 60))
        out[f"spring_{k}"] = img
    for name, x0, x1 in (("platform_l", 0.0, 1.0), ("platform_m", 0.0, 1.0), ("platform_r", 0.0, 1.0)):
        img = _sprite(t)
        _rect(img, 0, 0, t, t * 0.5, (150, 112, 70))
        _rect(img, 0, 0, t, t * 0.1, (190, 150, 100))
        _rect(img, 0, t * 0.42, t, t * 0.5, (90, 64, 40))
        if name == "platform_l":
            _rect(img, 0, 0, t * 0.08, t * 0.5, (90, 64, 40))
        if name == "platform_r":
            _rect(img, t * 0.92, 0, t, t * 0.5, (90, 64, 40))
        out[name] = img
    img = _sprite(t)                                           # a shot (an arrow, a bolt)
    _rect(img, t * 0.15, t * 0.46, t * 0.8, t * 0.54, (120, 90, 60))
    _poly(img, [(t * 0.8, t * 0.36), (t * 0.95, t * 0.5), (t * 0.8, t * 0.64)], (200, 200, 210))
    out["shot"] = img
    img = _sprite(t)                                           # a bit of broken brick
    _rect(img, t * 0.3, t * 0.3, t * 0.7, t * 0.6, th["brick"])
    out["debris"] = img
    return out


def tileset(theme="meadow", tile=32, seed=0):
    """The theme's tiles, painted: an RGBA image of tile-square cells, COLUMNS wide, and info
    {"tile", "columns", "index": {name: cell}, "animations": {name: {"frames": [cells], "fps"}}}.
    Names: ground_0..ground_15 (by the mask of open sides: 1 N, 2 E, 4 S, 8 W), ice, block, brick,
    bonus_0/1, used, ledge, ladder, spikes, liquid_top_0..3, liquid, the items (coin_0..3, gem_0/1,
    heart, shield, checkpoint_0/1, goal_0/1, spring_0/1, platform_l/m/r, shot, debris) and decor."""
    th = THEMES[theme]
    t = tile
    names = {}
    for m in range(16):
        names[f"ground_{m}"] = _ground(t, th, m, seed * 31 + m)
    ice = _block(t, (176, 214, 240), seed + 3)
    ice[: t // 3, :, :3] = np.minimum(255, ice[: t // 3, :, :3].astype(int) + 30)
    names["ice"] = ice
    names["block"] = _block(t, th["block"], seed + 5)
    names["brick"] = _brick(t, th["brick"], seed + 6)
    names["bonus_0"] = _block(t, (226, 170, 60), seed + 7, mark=(250, 246, 220))
    names["bonus_1"] = _block(t, (226, 170, 60), seed + 7, mark=(250, 246, 220), glint=1.0)
    names["used"] = _block(t, _shade(th["block"], 0.7), seed + 8)
    ledge = _sprite(t)
    _rect(ledge, 0, 0, t, t * 0.35, _shade(th["block"], 1.1))
    _rect(ledge, 0, 0, t, t * 0.08, _shade(th["block"], 1.35))
    _rect(ledge, 0, t * 0.3, t, t * 0.35, _shade(th["block"], 0.6))
    for x in (0.15, 0.85):
        _poly(ledge, [(t * (x - 0.08), t * 0.35), (t * (x + 0.08), t * 0.35), (t * x, t * 0.6)],
              _shade(th["block"], 0.8))
    names["ledge"] = ledge
    lad = _sprite(t)
    wood = (150, 108, 64)
    _rect(lad, t * 0.18, 0, t * 0.28, t, wood)
    _rect(lad, t * 0.72, 0, t * 0.82, t, wood)
    for y in (0.15, 0.48, 0.81):
        _rect(lad, t * 0.18, t * y, t * 0.82, t * y + max(2, t // 10), _shade(wood, 1.15))
    names["ladder"] = lad
    sp = _sprite(t)
    for k in range(4):
        x = t * (k + 0.5) / 4
        _poly(sp, [(x - t * 0.12, t), (x, t * 0.45), (x + t * 0.12, t)], (200, 200, 210))
        _poly(sp, [(x - t * 0.02, t), (x, t * 0.5), (x + t * 0.12, t)], (140, 140, 152))
    names["spikes"] = sp
    lq = (52, 110, 200) if th["liquid"] == "water" else (236, 96, 36)
    lq2 = (110, 170, 240) if th["liquid"] == "water" else (255, 200, 80)
    body = _textured(t, lq, seed + 9, 0.1, 2.0)
    body[..., 3] = 220 if th["liquid"] == "water" else 255
    names["liquid"] = body
    for k in range(4):
        img = body.copy()
        for x in range(t):
            y = int(t * 0.3 + math.sin((x / t + k / 4) * 2 * math.pi) * t * 0.06)
            img[:y, x, 3] = 0
            img[y:y + max(1, t // 10), x, :3] = lq2
        names[f"liquid_top_{k}"] = img
    names.update(_items(t, th, th["liquid"]))
    for i, d in enumerate(sorted(set(th["decor"]))):
        names[f"decor_{d}"] = _decor(d, t, th, seed + i)
    cols = 8
    order = list(names)
    rows = (len(order) + cols - 1) // cols
    img = np.zeros((rows * t, cols * t, 4), np.uint8)
    index = {}
    for i, n in enumerate(order):
        r, c = divmod(i, cols)
        img[r * t:(r + 1) * t, c * t:(c + 1) * t] = names[n]
        index[n] = i
    anim = {"coin": {"frames": [index[f"coin_{k}"] for k in range(4)], "fps": 8},
            "gem": {"frames": [index["gem_0"], index["gem_1"]], "fps": 3},
            "bonus": {"frames": [index["bonus_0"], index["bonus_1"]], "fps": 2},
            "liquid_top": {"frames": [index[f"liquid_top_{k}"] for k in range(4)], "fps": 4},
            "goal": {"frames": [index["goal_0"], index["goal_1"]], "fps": 3}}
    return img, {"tile": t, "columns": cols, "index": index, "animations": anim, "theme": theme}


def tile_name(lv, c, r):
    """The tileset cell name to draw grid tile (c, r) with, or None for nothing (liquid_top and bonus
    animate: add the frame)."""
    t = lv.tile(c, r)
    if t == "#":
        m = 0
        for bit, (dc, dr) in ((1, (0, -1)), (2, (1, 0)), (4, (0, 1)), (8, (-1, 0))):
            q = lv.tile(c + dc, r + dr) if 0 <= c + dc < lv.width and r + dr < lv.height else "#"
            if q not in SOLID or q in "B$U":
                m |= bit
        return f"ground_{m}"
    return {"I": "ice", "X": "block", "B": "brick", "$": "bonus_0", "U": "used", "=": "ledge", "H": "ladder",
            "^": "spikes", "~": "liquid_top_0", "w": "liquid"}.get(t)


def _blit(out, img, x, y):
    h, w = img.shape[:2]
    H, W = out.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x0 >= x1 or y0 >= y1:
        return
    src = img[y0 - y:y1 - y, x0 - x:x1 - x].astype(float)
    a = src[..., 3:4] / 255.0
    dst = out[y0:y1, x0:x1].astype(float)
    dst[..., :3] = src[..., :3] * a + dst[..., :3] * (1 - a)
    dst[..., 3:4] = np.maximum(dst[..., 3:4], src[..., 3:4])
    out[y0:y1, x0:x1] = dst.astype(np.uint8)


def _cell(img, info, name):
    t, cols = info["tile"], info["columns"]
    r, c = divmod(info["index"][name], cols)
    return img[r * t:(r + 1) * t, c * t:(c + 1) * t]


def render_tiles(lv, ts=None, tile=32):
    """The level's tiles as one RGBA image (transparent where empty), width x height tiles."""
    img, info = ts or tileset(lv.theme, tile)
    t = info["tile"]
    out = np.zeros((lv.height * t, lv.width * t, 4), np.uint8)
    for r in range(lv.height):
        for c in range(lv.width):
            n = tile_name(lv, c, r)
            if n:
                _blit(out, _cell(img, info, n), c * t, r * t)
    return out


def backdrop(theme="meadow", width=960, height=540, seed=0):
    """Parallax layers behind a level: [{"image": RGBA (height x width, it tiles sideways), "speed"}],
    farthest first (speed: how far it moves for a pixel of camera; the sky doesn't move)."""
    th = THEMES[theme]
    a, b = np.array(th["sky"][0], float), np.array(th["sky"][1], float)
    k = np.linspace(0, 1, height)[:, None, None]
    sky = np.zeros((height, width, 4), np.uint8)
    sky[..., :3] = (a * (1 - k) + b * k).astype(np.uint8)
    sky[..., 3] = 255
    rng = np.random.default_rng(seed + 11)
    if th["roof"]:
        for _ in range(width * height // 4000):
            x, y = rng.integers(0, width), rng.integers(0, height)
            sky[y, x, :3] = np.minimum(255, sky[y, x, :3].astype(int) + 40)
    layers = [{"image": sky, "speed": 0.0}]
    for i, (col, speed, base, amp) in enumerate(((th["far"], 0.15, 0.55, 0.18), (th["near"], 0.35, 0.7, 0.14))):
        img = np.zeros((height, width, 4), np.uint8)
        x = np.arange(width)
        h = np.zeros(width)
        for f, w in ((1, 1.0), (2, 0.5), (5, 0.2), (11, 0.08)):
            ph = rng.uniform(0, 2 * math.pi)
            h += w * np.sin(2 * math.pi * f * x / width + ph)
        h = h / 1.78
        if theme == "castle":                                   # towers and battlements
            h = np.round(h * 3) / 3
            towers = (x // (width // 8)) % 2 == 0
            h = np.where(towers, h + 0.6, h)
            h = np.where(((x // max(4, width // 120)) % 2 == 0) & towers, h + 0.06, h)
        if theme == "desert" and i == 0:                        # mesas
            h = np.clip(h * 2.2, -0.3, 0.4)
        top = (height * (base - amp * h)).astype(int)
        for xx in range(width):
            img[top[xx]:, xx, :3] = col
            img[top[xx]:, xx, 3] = 255
        if theme == "frost":                                    # snowy peaks
            for xx in range(width):
                img[top[xx]:top[xx] + height // 40, xx, :3] = (244, 248, 255)
        if theme in ("cavern", "castle") and i == 1:            # hanging rock over the near layer
            ceil = (height * (0.12 + 0.08 * np.sin(2 * math.pi * 3 * x / width + 1.3))).astype(int)
            for xx in range(width):
                img[:ceil[xx], xx, :3] = _shade(col, 0.8)
                img[:ceil[xx], xx, 3] = 255
        if theme == "castle" and i == 0:                        # lit windows
            for _ in range(width // 30):
                wx, wy = int(rng.integers(0, width - 4)), int(rng.integers(height * 0.45, height * 0.8))
                if img[wy, wx, 3]:
                    img[wy:wy + 6, wx:wx + 3, :3] = (250, 210, 120)
        layers.append({"image": img, "speed": speed})
    return layers


def preview(lv, tile=16, ts=None, sprites=True):
    """The whole level drawn: the backdrop, the tiles, the items, and foes as markers."""
    img, info = ts or tileset(lv.theme, tile)
    t = info["tile"]
    W, H = lv.width * t, lv.height * t
    out = np.zeros((H, W, 4), np.uint8)
    for layer in backdrop(lv.theme, min(W, 2048), H, lv.seed):
        im = layer["image"]
        for x in range(0, W, im.shape[1]):
            _blit(out, im, x, 0)
    _blit(out, render_tiles(lv, (img, info)), 0, 0)
    for e in lv.entities:
        k = e["kind"]
        name = {"coin": "coin_0", "gem": "gem_0", "checkpoint": "checkpoint_0", "goal": "goal_0",
                "spring": "spring_0"}.get(k)
        if k == "decor":
            name = f"decor_{e['name']}"
        if name:
            feet = k in ("checkpoint", "goal", "spring", "decor")
            _blit(out, _cell(img, info, name), int((e["x"] - 0.5) * t), int((e["y"] - (1.0 if feet else 0.5)) * t))
        elif k == "platform":
            x, y = (e["a"], e["y"]) if e["axis"] == "x" else (e["x"], e["a"])
            for q in range(int(e["w"])):
                part = "platform_l" if q == 0 else ("platform_r" if q == e["w"] - 1 else "platform_m")
                _blit(out, _cell(img, info, part), int((x + q) * t), int(y * t))
        elif k == "enemy" and sprites:
            col = {"walker": (220, 60, 60), "hopper": (230, 140, 40), "flyer": (160, 80, 200),
                   "shooter": (60, 60, 200), "spiker": (40, 40, 40)}[e["type"]]
            m = _sprite(t)
            _disc(m, t / 2, t * 0.55, t * 0.4, t * 0.38, col)
            _disc(m, t * 0.38, t * 0.45, t * 0.08, t * 0.1, (255, 255, 255))
            _disc(m, t * 0.62, t * 0.45, t * 0.08, t * 0.1, (255, 255, 255))
            _blit(out, m, int((e["x"] - 0.5) * t), int((e["y"] - 1) * t))
        elif k == "start" and sprites:
            m = _sprite(t)
            _disc(m, t / 2, t / 2, t * 0.35, t * 0.45, (60, 170, 240))
            _blit(out, m, int((e["x"] - 0.5) * t), int((e["y"] - 1.4) * t))
    return out


# --------------------------------------------------------------------------- sprites

PLAYER_CLIPS = ["idle", "run", "jump", "fall", "climb", "crouch", "hit", "die"]


def player_sheet(variant="knight", tile=32, asset="characters/fantasy", seed=0, style="stylized", height=1.45):
    """A side-view sprite sheet of a character for the player: rows idle, run, jump, fall, climb,
    crouch, hit, die; columns e (facing right) and w. It stands height tiles tall at tile pixels a
    tile; the anchor is between its feet."""
    from . import figure, registry, texgen, views
    m = registry.build(asset, variant, seed, style=style)
    clips = figure.clips(m, PLAYER_CLIPS)
    lo, hi = m.world_mesh().bounds()
    ppm = tile * height / max(0.5, hi[1] - lo[1])
    atlas = texgen.atlas_image("woodland", "blue", 64, layout=registry.get(asset).layout)
    img, info = views.sheet(clips, atlas, "side", ppm, supersample=2)
    info["tile"] = tile
    return img, info


def enemy_sheet(asset, variant, tile=32, seed=0, height=1.0):
    """A side-view sheet of a creature for a foe: rows idle, walk, attack, die (those it has); columns e
    and w; height tiles tall (long beasts: by their length too; flyers: across the wings, seen from
    three-quarters on so the wings show). info["middle"]: pixels
    from the anchor up to its middle (a flyer hangs above its anchor: draw it that much lower)."""
    from . import registry, texgen, views
    a = registry.get(asset)
    clips = a.clips(variant, seed)
    keep = {k: clips[k] for k in ("idle", "walk", "attack", "die") if k in clips}
    flyer = "flyer" in asset
    los, his = [], []
    for k, c in keep.items():                       # all the frames: a flapping wing reaches further
        for m in c["models"][::2]:
            if k != "die" or not flyer:
                lo, hi = m.world_mesh().bounds()
                los.append(lo)
                his.append(hi)
    lo, hi = np.min(los, 0), np.max(his, 0)
    if flyer:                                       # by the wingspan, seen three-quarters on
        size = max(hi[0] - lo[0], hi[2] - lo[2]) * 0.8
        dirs = [("e", 235.0), ("w", 125.0)]
    else:
        size = max(hi[1] - lo[1], (hi[2] - lo[2]) * 0.55)
        dirs = None
    ppm = tile * height / max(0.3, size)
    atlas = texgen.atlas_image("woodland", "red", 64, layout=a.layout)
    img, info = views.sheet(keep, atlas, "side", ppm, directions=dirs, supersample=2)
    info["tile"] = tile
    info["middle"] = float((lo[1] + hi[1]) / 2 * ppm)   # pixels from the anchor up to its middle (flyers)
    return img, info


def foe_sizes(e):
    """How tall a foe of an entity is drawn, in tiles."""
    return {"walker": 1.0, "hopper": 1.0, "flyer": 1.1, "shooter": 1.45, "spiker": 1.2}[e["type"]]


def to_tiled(lv, tile=32, image="tileset.png"):
    """The level as a Tiled map (JSON-ready dict): a tile layer (gids into the tileset image, 1-based)
    and an object layer of the entities (in pixels)."""
    _, info = tileset(lv.theme, tile)
    data = []
    for r in range(lv.height):
        for c in range(lv.width):
            n = tile_name(lv, c, r)
            data.append(info["index"][n] + 1 if n else 0)
    n_cells = max(info["index"].values()) + 1
    objects = []
    for i, e in enumerate(lv.entities):
        props = [{"name": k, "type": "string", "value": str(v)} for k, v in e.items() if k not in ("x", "y", "kind")]
        objects.append({"id": i + 1, "name": e["kind"], "type": e["kind"], "x": e["x"] * tile, "y": e["y"] * tile,
                        "width": 0, "height": 0, "point": True, "rotation": 0, "visible": True,
                        "properties": props})
    return {"type": "map", "version": "1.10", "orientation": "orthogonal", "renderorder": "right-down",
            "width": lv.width, "height": lv.height, "tilewidth": tile, "tileheight": tile, "infinite": False,
            "nextlayerid": 3, "nextobjectid": len(objects) + 1,
            "layers": [{"id": 1, "name": "tiles", "type": "tilelayer", "width": lv.width, "height": lv.height,
                        "x": 0, "y": 0, "opacity": 1, "visible": True, "data": data},
                       {"id": 2, "name": "entities", "type": "objectgroup", "x": 0, "y": 0, "opacity": 1,
                        "visible": True, "draworder": "topdown", "objects": objects}],
            "tilesets": [{"firstgid": 1, "name": lv.theme, "image": image, "tilewidth": tile, "tileheight": tile,
                          "columns": info["columns"], "tilecount": n_cells,
                          "imagewidth": info["columns"] * tile,
                          "imageheight": ((n_cells + info["columns"] - 1) // info["columns"]) * tile,
                          "margin": 0, "spacing": 0}]}
