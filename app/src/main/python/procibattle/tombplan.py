"""Pyramid and tomb plans: passages and chambers cut into solid stone, on the
plan core (procibattle.plan). A plan's rooms are the only open space; every
cell that is not a room is masonry or rock, so walls stand wherever a room
meets anything but itself (kits/tomb.py builds them).

The ways between storeys are sloping passages: a "ramp" link is three cells
long and rises one 3 m storey (about 27 degrees), from a level approach cell
to a level landing cell, its roof following its floor. Ramps chain through
one-cell landings, so a passage can climb or drop many storeys. A grand
gallery is a run of ramps with a tall corbelled roof.

    p = tombplan.generate("great", seed=2)
    print(p.ascii(p.base))              # the ground storey
    p.meta["chambers"]["burial"]         # the burial chamber's room id
    p.meta["traps"]                      # [{"kind", "floor", "cell", ...}]

Pyramids ("stepped", "smooth", "great"): an entrance in the front face (at
the foot of a stepped pyramid, raised on the smooth ones, up a stair) opens on
a descending passage that runs straight down into the bedrock to an
unfinished pit chamber and a blind passage past it. A hidden door on the way
down opens on the ascending passage, its first ramp stopped with granite
plugs; it climbs to the burial chamber behind an antechamber of dropping
stone slabs (in the great pyramid by way of the grand gallery), with a false
chamber off a side passage, a treasury behind a secret door and traps on the
way. Robbers may have cut a twisting tunnel from the face round the plugs.

Tombs ("rock_cut", "mastaba", "sunken"): a tomb cut into a cliff (passages
descending past a well shaft to a pillared hall, a turn, then an antechamber
and a pillared burial chamber with side rooms); a mastaba (a bench-shaped
chapel above ground with an offering room, a sealed statue room and a
stairway down to the burial chamber); a sunken tomb (a stair cut down from
the sand to sealed doors, an antechamber crowded with goods, an annex, the
burial chamber and its treasury).

p.meta holds the variant, the shape of the outside (footprint, height,
slope or tiers, the entrances), "clear" (each room's height inside, by id),
"ramp_clear" (each link's), "chambers" (role -> room id), "false" (decoy
chambers), "plugs", "traps", "dead_ends" and "seals". Standard library only.
"""

import heapq
import math
import random

from . import plan as P

C = P.C
H = 3.0          # a storey
RAMP = 3         # cells a ramp runs to rise one storey
PASSAGE = 2.4    # clear height of passages and ramps
GALLERY = 8.4    # a grand gallery's roof

CLEAR = {"passage": PASSAGE, "entrance": PASSAGE, "tunnel": PASSAGE, "gallery": GALLERY, "antechamber": 3.6,
         "burial": 5.4, "false_chamber": 4.2, "pit_chamber": 3.6, "treasury": 2.8, "pillared_hall": 3.6,
         "store": 2.8, "annex": 2.4, "chapel": 3.6, "serdab": 2.4, "well": PASSAGE, "stairway": PASSAGE,
         "hall": 3.6}
WALKS = {"passage", "entrance", "tunnel", "gallery", "well", "stairway"}   # rooms only for getting about
DOOR_KINDS = ["open", "slab", "portcullis", "secret", "plug", "sealed"]
TRAPS = ["pit", "spikes", "darts", "blade", "crusher", "boulder"]

PYRAMIDS = {
    "stepped": dict(base=(27, 31), shape="stepped", tiers=(5, 6), entry=(0, 0), deep=(2, 3), gallery=(0, 0),
                    robbers=0.0, traps=(2, 3)),
    "smooth": dict(base=(31, 35), shape="smooth", slope=1.25, entry=(2, 3), deep=(2, 3), gallery=(0, 0),
                   robbers=0.45, traps=(3, 4)),
    "great": dict(base=(41, 45), shape="smooth", slope=1.27, entry=(3, 4), deep=(3, 3), gallery=(3, 4),
                  robbers=0.75, traps=(4, 6)),
}
TOMBS = ["rock_cut", "mastaba", "sunken"]
KINDS = list(PYRAMIDS) + TOMBS


def storeys_of(clear):
    """How many storeys a space of this clear height reaches into (its own and those above)."""
    return max(1, math.ceil((clear - 1e-6) / H))


def _step(c, side, k=1):
    dx, dz = P.SIDES[side]
    return (c[0] + dx * k, c[1] + dz * k)


# --------------------------------------------------------------------------- the carver

class _Carver:
    """Rooms, passages and ramps cut into a solid block: keeps which storey
    cells are open (or held for a roof above them) so nothing runs into
    anything else, and routes passages between places."""

    def __init__(self, p, rng, inside):
        self.p, self.rng, self.inside = p, rng, inside
        self.used = {}      # (f, cell) -> what has it
        self.clear = {}     # room id -> clear height
        self.ramp_clear = []

    # ---- space

    def free(self, f, c, clear=PASSAGE, margin=1):
        if not (0 <= f < len(self.p.floors)) or not self.p.inside(c):
            return False
        for k in range(storeys_of(clear)):
            if (f + k, c) in self.used or f + k >= len(self.p.floors):
                return False
        return self.inside(f, c, self.p.floors[f]["y"] + clear, margin)

    def rect_free(self, f, rect, clear, margin=1):
        i0, j0, i1, j1 = rect
        return all(self.free(f, (i, j), clear, margin) for i in range(i0, i1) for j in range(j0, j1))

    def hold(self, f, cells, clear, what):
        for c in cells:
            for k in range(storeys_of(clear)):
                self.used[(f + k, c)] = what

    # ---- pieces

    def room(self, f, kind, rect, clear=None):
        clear = CLEAR.get(kind, PASSAGE) if clear is None else clear
        r = P.Room(len(self.p.rooms), f, kind, rect)
        self.p.rooms.append(r)
        self.clear[r.id] = clear
        self.hold(f, r.cells, clear, r.id)
        return r

    def door(self, f, cell, side, kind="open"):
        a = self.p.room_at(f, cell)
        b = self.p.room_at(f, _step(cell, side))
        d = {"floor": f, "cell": tuple(cell), "side": side, "rooms": [a.id, b.id if b else None], "kind": kind}
        self.p.doors.append(d)
        return d

    def ramp(self, f, cells, approach, landing, up, clear=PASSAGE):
        """A ramp on storey f (its foot), rising toward side `up`."""
        k = P.Link("ramp", f, cells, cells, [approach], [landing], P.OPPOSITE[up], up)
        self.p.links.append(k)
        self.ramp_clear.append(clear)
        self.hold(f, cells, H + clear, ("ramp", len(self.p.links) - 1))
        return k

    def down_free(self, f, c, side, clear=PASSAGE, margin=1):
        """Can a ramp drop from level cell c on storey f (already open) toward
        side: its three cells and its foot on f - 1?"""
        cells = [_step(c, side, k) for k in range(1, RAMP + 1)]
        return all(self.free(f - 1, q, H + clear, margin) for q in cells) and \
            self.free(f - 1, _step(c, side, RAMP + 1), clear, margin)

    def ramp_free(self, f, c, side, clear=PASSAGE, margin=1):
        """Can a ramp start from level cell c on storey f toward side, going up
        (its foot on f) - its three cells and the landing on f + 1?"""
        cells = [_step(c, side, k) for k in range(1, RAMP + 1)]
        return all(self.free(f, q, H + clear, margin) for q in cells) and \
            self.free(f + 1, _step(c, side, RAMP + 1), clear, margin)

    # ---- routing

    def route(self, starts, goals, kind="passage", wiggle=0.0, limit=60000, margin=1, avoid=()):
        """The cheapest way of level runs and ramps from any start (f, cell)
        to a cell next to a goal (f, cell, side): a list of steps
        ("flat", f, cell) / ("up" | "down", f, cell, side), or None. Every
        start and every cell on the way must be free."""
        goal_at = {}
        for f, c, side in goals:
            goal_at.setdefault((f, _step(c, side)), []).append((c, P.OPPOSITE[side]))
        if not goal_at:
            return None
        tf = sum(g[0] for g in goal_at) / len(goal_at)
        tc = [g[1] for g in goal_at]

        def est(f, c):
            m = min(abs(c[0] - g[0]) + abs(c[1] - g[1]) for g in tc[:8])
            df = abs(f - tf)
            return max(m, (RAMP + 1) * df) + df

        noise = {}

        def jitter(f, c):
            if not wiggle:
                return 0.0
            key = (f, c)
            if key not in noise:
                noise[key] = self.rng.random() * wiggle
            return noise[key]

        clear = CLEAR.get(kind, PASSAGE)
        heap, best, back = [], {}, {}
        for f, c in starts:
            if self.free(f, c, clear, margin) and (f, c) not in avoid:
                st = (f, c, None)
                best[st] = 0.0
                heapq.heappush(heap, (est(f, c), 0.0, st))
        n = 0
        while heap and n < limit:
            _, g, st = heapq.heappop(heap)
            if g > best.get(st, 1e18) + 1e-9:
                continue
            n += 1
            f, c, h = st
            if (f, c) in goal_at:
                steps = []
                while st is not None:
                    prev, move = back.get(st, (None, None))
                    steps.append(move or ("flat", st[0], st[1]))
                    st = prev
                steps.reverse()
                return self._check(steps, clear, margin) and steps
            for side in P.SIDES:
                if h is not None and side == P.OPPOSITE[h]:
                    continue
                turn = 0.0 if h in (None, side) else 1.5
                n1 = _step(c, side)
                if self.free(f, n1, clear, margin) and (f, n1) not in avoid:
                    self._relax(heap, best, back, st, (f, n1, side), g + 1.0 + turn + jitter(f, n1),
                                ("flat", f, n1), est)
                if self.ramp_free(f, c, side, PASSAGE, margin):
                    land = _step(c, side, RAMP + 1)
                    self._relax(heap, best, back, st, (f + 1, land, side), g + 5.0 + turn + jitter(f + 1, land),
                                ("up", f, c, side), est)
                land = _step(c, side, RAMP + 1)
                if f > 0 and (f - 1, land) not in avoid and self.down_free(f, c, side, PASSAGE, margin):
                    self._relax(heap, best, back, st, (f - 1, land, side), g + 5.0 + turn + jitter(f - 1, land),
                                ("down", f, c, side), est)
        return None

    @staticmethod
    def _relax(heap, best, back, prev, st, g, move, est):
        if g < best.get(st, 1e18) - 1e-9:
            best[st] = g
            back[st] = (prev, move)
            heapq.heappush(heap, (g + est(st[0], st[1]), g, st))

    def _check(self, steps, clear, margin):
        """No step of a route may run into another step of it."""
        seen = set()
        for cells in self._footprints(steps):
            for q in cells:
                if q in seen:
                    return False
                seen.add(q)
        return True

    def _footprints(self, steps):
        for s in steps:
            if s[0] == "flat":
                yield [(s[1] + k, s[2]) for k in range(storeys_of(PASSAGE))]
            else:
                _, f, c, side = s
                foot = f if s[0] == "up" else f - 1
                cells = [_step(c, side, k) for k in range(1, RAMP + 1)]
                yield [(foot + k, q) for q in cells for k in range(storeys_of(H + PASSAGE))]

    def lay(self, steps, kind="passage"):
        """Cut a route: level runs become passage rooms (one per straight run),
        ramps join them. Returns the (f, cell) of every level cell in order and
        the links made."""
        cells, links = [], []
        for s in steps:
            if s[0] == "flat":
                cells.append((s[1], s[2]))
            else:
                _, f, c, side = s
                if s[0] == "up":
                    land = (f + 1, _step(c, side, RAMP + 1))
                    links.append(self.ramp(f, [_step(c, side, k) for k in range(1, RAMP + 1)], c, land[1], side))
                else:
                    land = (f - 1, _step(c, side, RAMP + 1))
                    links.append(self.ramp(f - 1, [_step(c, side, k) for k in range(1, RAMP + 1)],
                                           land[1], c, P.OPPOSITE[side]))
                cells.append(land)
        # runs: consecutive level cells on one storey in a line
        runs, cur = [], [cells[0]]
        for prev, nxt in zip(cells, cells[1:]):
            same = nxt[0] == prev[0] and abs(nxt[1][0] - prev[1][0]) + abs(nxt[1][1] - prev[1][1]) == 1
            straight = same and (len(cur) < 2 or (nxt[1][0] - prev[1][0], nxt[1][1] - prev[1][1]) ==
                                 (cur[-1][1][0] - cur[-2][1][0], cur[-1][1][1] - cur[-2][1][1]))
            if same and straight:
                cur.append(nxt)
            else:
                runs.append((cur, same))
                cur = [nxt]
        runs.append((cur, False))
        made = []
        for run, _ in runs:
            f = run[0][0]
            xs, zs = [q[1][0] for q in run], [q[1][1] for q in run]
            made.append(self.room(f, kind, (min(xs), min(zs), max(xs) + 1, max(zs) + 1)))
        for (run, joined), nxt in zip(runs, runs[1:]):
            if joined:  # a turn on one storey: a doorway between the runs
                a, b = run[-1], nxt[0][0]
                side = next(s for s in P.SIDES if _step(a[1], s) == b[1])
                self.door(a[0], a[1], side, "open")
        return cells, links, made

    def connect(self, a, b, kind="passage", door_a="open", door_b="open", wiggle=0.0, margin=1):
        """A passage from port a to port b; each port is a list of (f, cell,
        side): an open cell and the side the passage leaves it by."""
        starts = [(f, _step(c, s)) for f, c, s in a]
        side_of = {(f, _step(c, s)): (c, s) for f, c, s in a}
        steps = self.route(starts, b, kind, wiggle, margin=margin)
        if not steps:
            return None
        cells, links, made = self.lay(steps, kind)
        f0, c0 = cells[0]
        src, s = side_of[(f0, c0)]
        self.door(f0, src, s, door_a)
        f1, c1 = cells[-1]
        for f, c, side in b:
            if f == f1 and _step(c, side) == c1:
                self.door(f, c, side, door_b)
                break
        return cells, links, made


def ports(p, room, sides=None, f=None):
    """(f, cell, side) for every edge of a room that faces out of it."""
    out = []
    i0, j0, i1, j1 = room.rect
    for c in room.cells:
        for side in (sides or P.SIDES):
            n = _step(c, side)
            if not (i0 <= n[0] < i1 and j0 <= n[1] < j1):
                out.append((room.floor if f is None else f, c, side))
    return out


# --------------------------------------------------------------------------- the outsides

def pyramid_half(shape, y):
    """Half the width of a pyramid at height y (m), from its shape dict."""
    hw = shape["half"]
    if y <= 0:
        return hw
    if shape["kind"] == "stepped":
        tier = int(y // shape["tier_h"])
        if tier >= shape["tiers"]:
            return 0.0
        return hw - tier * shape["inset"]
    return max(0.0, hw - y / shape["slope"])


def _pyramid_inside(p, shape):
    def inside(f, c, top, margin):
        x, z = p.x(c[0]), p.z(c[1])
        reach = max(abs(x), abs(z)) + C / 2 + margin * C
        if p.floors[f]["y"] < -0.01:   # in the bedrock: anywhere under the footprint, past a margin
            return reach <= shape["half"] - C and top <= -0.5 + 1e-6 or reach <= pyramid_half(shape, top)
        return reach <= pyramid_half(shape, top) + 1e-6
    return inside


# --------------------------------------------------------------------------- pyramids

def _pyramid(variant, seed, attempt):
    v = PYRAMIDS[variant]
    rng = random.Random(f"tombplan-{variant}-{seed}-{attempt}")
    n = rng.randint(*v["base"]) | 1        # odd, so a passage runs down the middle
    half = n * C / 2
    if v["shape"] == "stepped":
        tiers = rng.randint(*v["tiers"])
        shape = {"kind": "stepped", "half": half, "tiers": tiers, "tier_h": 2 * H, "inset": 2 * C,
                 "height": tiers * 2 * H}
    else:
        shape = {"kind": "smooth", "half": half, "slope": v["slope"], "height": round(half * v["slope"], 3)}
    deep = rng.randint(*v["deep"])
    base = deep + 1
    above = math.ceil(shape["height"] / H) + 1
    p = P.Plan(n, n, [H] * (base + above), f"pyramid_{variant}", base=base)
    cv = _Carver(p, rng, _pyramid_inside(p, shape))
    ic = n // 2
    meta = {"variant": variant, "kind": "pyramid", "shape": shape, "entrances": [], "chambers": {}, "false": [],
            "plugs": [], "traps": [], "dead_ends": [], "seals": []}

    # the entrance, on the axis of the front face, and the descending passage
    e = rng.randint(*v["entry"])
    fe = base + e
    je = next((j for j in range(n - 1, 0, -1) if cv.free(fe, (ic, j), PASSAGE, 0)), None)
    if je is None or cv.free(fe, (ic, je + 1), PASSAGE, 0):
        return None
    cv.room(fe, "entrance", (ic, je - 1, ic + 1, je + 1))
    cv.door(fe, (ic, je), "s", "open")
    meta["entrances"].append({"floor": fe, "cell": [ic, je], "side": "s", "kind": "main"})
    f, j = fe, je - 1
    landings = {}
    bottom = 1   # storey of the deepest passage (one above the lowest, which holds pits)
    while f > bottom:
        if not cv.down_free(f, (ic, j), "n"):
            return None
        cv.ramp(f - 1, [(ic, j - k) for k in range(1, RAMP + 1)], (ic, j - RAMP - 1), (ic, j), "s")
        f, j = f - 1, j - RAMP - 1
        if f > bottom:
            landings[f] = cv.room(f, "passage", (ic, j, ic + 1, j + 1))
    run = rng.randint(2, 3)
    if not cv.rect_free(f, (ic, j - run + 1, ic + 1, j + 1), PASSAGE):
        return None
    cv.room(f, "passage", (ic, j - run + 1, ic + 1, j + 1))
    j -= run
    # the pit chamber: unfinished, a pit in its floor, a blind passage beyond
    w, d = rng.choice([(4, 3), (5, 3), (4, 4)])
    i0 = ic - rng.randint(1, w - 2)
    rect = (i0, j - d + 1, i0 + w, j + 1)
    if not cv.rect_free(f, rect, CLEAR["pit_chamber"]):
        return None
    pit = cv.room(f, "pit_chamber", rect)
    cv.door(f, (ic, j + 1), "n", "open")
    meta["chambers"]["pit"] = pit.id
    meta["false"].append(pit.id)
    pit_cell = (rect[0] + rng.randrange(w), rect[1] + rng.randrange(d))
    pit_cell = pit_cell if pit_cell[0] != ic else (pit_cell[0] + 1, pit_cell[1])
    if cv.free(f - 1, pit_cell, PASSAGE, 0):
        cv.hold(f - 1, [pit_cell], PASSAGE, "pit")
        meta["pits"] = [{"floor": f, "cell": list(pit_cell)}]
    blind = rng.randint(3, 6)
    side = rng.choice(["n", "w", "e"])
    start = {"n": (ic, rect[1] - 1), "w": (rect[0] - 1, rect[1] + d // 2), "e": (rect[2], rect[1] + d // 2)}[side]
    cells = [_step(start, side, k) for k in range(blind)]
    if all(cv.free(f, q, PASSAGE) for q in cells):
        xs, zs = [q[0] for q in cells], [q[1] for q in cells]
        dead = cv.room(f, "passage", (min(xs), min(zs), max(xs) + 1, max(zs) + 1))
        cv.door(f, _step(start, P.OPPOSITE[side]), side, "open")
        meta["dead_ends"].append(dead.id)

    # the burial chamber high up, its antechamber of dropping slabs in front
    gal = rng.randint(*v["gallery"])
    bw, bd = rng.choice([(5, 3), (5, 3), (6, 3)]) if variant == "great" else rng.choice([(4, 3), (5, 3), (3, 3)])
    burial = ante = top = None
    want = max(base + 1, base + int(shape["height"] / H * (0.28 if variant == "great" else 0.18)) + 1)
    for kf in list(range(want, base, -1)) + list(range(want + 1, want + 4)):
        for jb in sorted(range(1, n - 1), key=lambda jj: abs(jj - (n // 2 - 1 if variant == "great" else n // 2))):
            bi0 = ic - bw // 2 - rng.randint(0, 1) if bw % 2 == 0 else ic - bw // 2
            brect = (bi0, jb - bd + 1, bi0 + bw, jb + 1)
            arect = (ic - 1, jb + 1, ic + 2, jb + 2)
            if not (cv.rect_free(kf, brect, CLEAR["burial"]) and cv.rect_free(kf, arect, CLEAR["antechamber"])):
                continue
            if gal:  # the gallery runs down toward the front from the step before the antechamber
                ok, f2, c2 = True, kf, (ic, jb + 2)
                if not cv.free(kf, c2, GALLERY):
                    continue
                cv.hold(kf, [c2], GALLERY, "probe")
                for _ in range(gal):
                    foot = (ic, c2[1] + RAMP + 1)
                    if not (all(cv.free(f2 - 1, (ic, c2[1] + k), H + GALLERY) for k in range(1, RAMP + 1)) and
                            cv.free(f2 - 1, foot, GALLERY)):
                        ok = False
                        break
                    f2, c2 = f2 - 1, foot
                for key in [q for q, w_ in cv.used.items() if w_ == "probe"]:
                    del cv.used[key]
                if not ok or f2 <= base - 1:
                    continue
            top = (kf, jb)
            break
        if top:
            break
    if top is None:
        return None
    kf, jb = top
    burial = cv.room(kf, "burial", brect)
    ante = cv.room(kf, "antechamber", arect)
    cv.door(kf, (ic, jb + 1), "n", "open")
    meta["chambers"].update(burial=burial.id, antechamber=ante.id)
    if gal:
        step = cv.room(kf, "gallery", (ic, jb + 2, ic + 1, jb + 3), GALLERY)
        cv.door(kf, (ic, jb + 2), "n", "portcullis")
        f2, c2 = kf, (ic, jb + 2)
        for _ in range(gal):
            foot = (ic, c2[1] + RAMP + 1)
            cv.ramp(f2 - 1, [(ic, c2[1] + k) for k in range(1, RAMP + 1)], foot, c2, "n", GALLERY)
            f2, c2 = f2 - 1, foot
            cv.room(f2, "gallery", (ic, c2[1], ic + 1, c2[1] + 1), GALLERY)
        junction = (f2, c2)
        meta["chambers"]["gallery"] = step.id
        target = [(f2, c2, s) for s in ("s", "w", "e")]
    else:
        target = [(kf, (ic, jb + 1), "s")]

    # the ascending passage: from a hidden door on the way down, plugged at its foot
    order = sorted(landings, key=lambda ff: abs(ff - base))
    up = None
    for lf in order:
        lroom = landings[lf]
        c0 = lroom.cells[0]
        sides = ["w", "e"]
        rng.shuffle(sides)
        for s in sides:
            got = cv.connect([(lf, c0, s)], target, "passage", door_a="secret",
                             door_b="portcullis" if not gal else "open")
            if got:
                up = got
                break
        if up:
            break
    if up is None:
        return None
    cells, links, made = up
    if links:
        meta["plugs"].append({"link": p.links.index(links[0]), "blocks": rng.randint(2, 3)})

    # the false chamber, off a level passage from the foot of the gallery (or the ascending passage)
    qw, qd = rng.choice([(3, 3), (4, 3), (3, 4)])
    src = [(junction[0], junction[1], s) for s in ("w", "e", "s")] if gal else \
        [(f_, c_, s) for f_, c_ in cells[len(cells) // 2:] for s in P.SIDES]
    placed = None
    for qf in sorted(({junction[0]} if gal else set()) | {f_ for f_, _ in cells}, key=lambda ff: -ff):
        cands = [(i, jj) for i in range(1, n - qw) for jj in range(qd, n - 1)]
        cands.sort(key=lambda q: abs(q[0] + qw / 2 - n / 2) + abs(q[1] - qd / 2 - n / 2))
        for i, jj in cands[:60]:
            rect = (i, jj - qd + 1, i + qw, jj + 1)
            if not cv.rect_free(qf, rect, CLEAR["false_chamber"]):
                continue
            q = cv.room(qf, "false_chamber", rect)
            got = cv.connect(src, ports(p, q), "passage", door_b="open")
            if got:
                placed = q
                break
            _unroom(cv, q)
        if placed:
            break
    if placed:
        meta["chambers"]["false"] = placed.id
        meta["false"].append(placed.id)

    _treasury(cv, meta, [r for r in p.rooms if r.kind == "passage" and p.floors[r.floor]["y"] >= 0])
    if rng.random() < v["robbers"] and links:
        _robbers(cv, meta, p, links[0], made, ic, base)
    _traps(cv, meta, rng.randint(*v["traps"]))
    return p, cv, meta


def _unroom(cv, room):
    cv.p.rooms.remove(room)
    for k in [q for q, w in cv.used.items() if w == room.id]:
        del cv.used[k]
    cv.clear.pop(room.id, None)


def _treasury(cv, meta, passages, kind="treasury", door="secret", tries=40):
    rng, p = cv.rng, cv.p
    if not passages:
        return None
    for _ in range(tries):
        r = rng.choice(passages)
        c = rng.choice(r.cells)
        side = rng.choice(list(P.SIDES))
        n1 = _step(c, side)
        if p.room_at(r.floor, n1) is not None:
            continue
        w, d = rng.choice([(3, 2), (2, 3), (3, 3)])
        dx, dz = P.SIDES[side]
        for off in range(-(w - 1), 1):
            if dx == 0:
                rect = (n1[0] + off, n1[1] if dz > 0 else n1[1] - d + 1,
                        n1[0] + off + w, (n1[1] + d) if dz > 0 else n1[1] + 1)
            else:
                rect = (n1[0] if dx > 0 else n1[0] - w + 1, n1[1] + off,
                        (n1[0] + w) if dx > 0 else n1[0] + 1, n1[1] + off + d)
            if cv.rect_free(r.floor, rect, CLEAR[kind]):
                t = cv.room(r.floor, kind, rect)
                cv.door(r.floor, c, side, door)
                meta["chambers"][kind] = t.id
                return t
    return None


def _robbers(cv, meta, p, plugged, made, ic, base):
    """A tunnel from low on the front face round the plugs to the passage above them."""
    rng = cv.rng
    above = [r for r in made if r.floor == plugged.floor + 1]
    if not above:
        return
    goal = ports(p, above[0])
    for col in sorted(range(1, p.cols - 1), key=lambda i: abs(i - ic - rng.choice([-4, 4]))):
        if abs(col - ic) < 3:
            continue
        for fl in (base, base + 1):
            jf = next((j for j in range(p.rows - 1, 0, -1) if cv.free(fl, (col, j), PASSAGE, 0)), None)
            if jf is None or cv.free(fl, (col, jf + 1), PASSAGE, 0) or \
                    cv.inside(fl, (col, jf + 1), p.floors[fl]["y"] + PASSAGE, 0):
                continue   # (the cell past it must be outside the face)
            steps = cv.route([(fl, (col, jf))], goal, "tunnel", wiggle=2.5, margin=0)
            if not steps:
                continue
            cells, links, made_t = cv.lay(steps, "tunnel")
            cv.door(fl, (col, jf), "s", "open")
            f1, c1 = cells[-1]
            for f, c, side in goal:
                if f == f1 and _step(c, side) == c1:
                    cv.door(f, c, side, "open")
                    break
            meta["entrances"].append({"floor": fl, "cell": [col, jf], "side": "s", "kind": "robbers"})
            meta["robbers"] = [r.id for r in made_t]
            return


def _traps(cv, meta, count):
    """Traps on level passage cells away from the doors, ramps' ends and each other."""
    rng, p = cv.rng, cv.p
    ends = set()
    for k in p.links:
        ends |= {(k.floor, c) for c in k.approach} | {(k.floor + 1, c) for c in k.landing}
    doors = {(d["floor"], tuple(d["cell"])) for d in p.doors} | \
        {(d["floor"], _step(tuple(d["cell"]), d["side"])) for d in p.doors}
    cands = [(r.floor, c, r) for r in p.rooms if r.kind in ("passage", "tunnel") and r.id not in meta["dead_ends"]
             for c in r.cells if (r.floor, c) not in ends and (r.floor, c) not in doors]
    rng.shuffle(cands)
    taken = []
    kinds = TRAPS[:]
    for f, c, r in cands:
        if len(meta["traps"]) >= count:
            break
        if any(f == tf and abs(c[0] - tc[0]) + abs(c[1] - tc[1]) < 4 for tf, tc in taken):
            continue
        along = "x" if r.rect[2] - r.rect[0] > 1 else "z"
        kind = rng.choice([k for k in kinds if k != "boulder"])
        if kind == "pit":
            if not cv.free(f - 1, c, PASSAGE, 0):
                kind = "spikes"
            else:
                cv.hold(f - 1, [c], PASSAGE, "pit")
        if kind == "blade" and cv.used.get((f + 1, c)) is None:
            cv.used[(f + 1, c)] = "blade"
        meta["traps"].append({"kind": kind, "floor": f, "cell": list(c), "along": along, "room": r.id})
        taken.append((f, c))
    # a boulder waits over the top of a ramp, to roll down it
    for li in rng.sample(range(len(p.links)), len(p.links)):
        k = p.links[li]
        if cv.ramp_clear[li] != PASSAGE:
            continue
        top = k.landing[0]
        if cv.free(k.floor + 2, top, PASSAGE, 0) and (k.floor + 1, top) not in doors:
            cv.hold(k.floor + 2, [top], PASSAGE, "boulder")
            meta["traps"].append({"kind": "boulder", "floor": k.floor + 1, "cell": list(top), "link": li,
                                  "along": "x" if k.exit in "we" else "z"})
            break


# --------------------------------------------------------------------------- tombs

def _box_inside(p, x0, z0, x1, z1, roof):
    """Rock or masonry everywhere in the footprint (x0..x1, z0..z1 in cells) up to `roof` metres."""
    def inside(f, c, top, margin):
        return x0 + margin <= c[0] < x1 - margin and z0 + margin <= c[1] < z1 - margin and top <= roof + 1e-6
    return inside


def _new_tomb(variant, rng, cols, rows, base, above, roof):
    p = P.Plan(cols, rows, [H] * (base + above), f"tomb_{variant}", base=base)
    cv = _Carver(p, rng, _box_inside(p, 0, 0, cols, rows, roof))
    meta = {"variant": variant, "kind": "tomb", "entrances": [], "chambers": {}, "false": [], "plugs": [],
            "traps": [], "dead_ends": [], "seals": []}
    return p, cv, meta


def _place(cv, f, kind, w, d, near, tries=60):
    """A room of kind w x d cells on storey f, as near `near` (a cell) as fits."""
    n = cv.p
    cands = [(i, j) for i in range(0, n.cols - w + 1) for j in range(0, n.rows - d + 1)]
    cands.sort(key=lambda q: abs(q[0] + w / 2 - near[0] - 0.5) + abs(q[1] + d / 2 - near[1] - 0.5))
    for i, j in cands[:tries]:
        rect = (i, j, i + w, j + d)
        if cv.rect_free(f, rect, CLEAR.get(kind, PASSAGE)):
            return cv.room(f, kind, rect)
    return None


def _join(cv, a, b, door_b="open", sides_a=None, sides_b=None, kind="passage", door_a="open"):
    return cv.connect(ports(cv.p, a, sides_a), ports(cv.p, b, sides_b), kind, door_a=door_a, door_b=door_b)


def _rock_cut(seed, attempt):
    rng = random.Random(f"tombplan-rock_cut-{seed}-{attempt}")
    cols, rows = rng.randint(21, 25) | 1, rng.randint(32, 36)
    base = rng.randint(4, 5)
    cliff = rng.choice([4, 5]) * H
    p, cv, meta = _new_tomb("rock_cut", rng, cols, rows, base, math.ceil(cliff / H) + 1, cliff - 1.0)
    meta["shape"] = {"kind": "cliff", "height": cliff}
    ic = cols // 2
    f0 = base
    cv.room(f0, "entrance", (ic, rows - 3, ic + 1, rows))
    cv.door(f0, (ic, rows - 1), "s", "open")
    meta["entrances"].append({"floor": f0, "cell": [ic, rows - 1], "side": "s", "kind": "main"})
    # down the axis: a ramp, a passage, the well, another ramp, the pillared hall
    j, f = rows - 3, f0
    for _ in range(rng.randint(1, 2)):
        if not cv.down_free(f, (ic, j), "n"):
            return None
        cv.ramp(f - 1, [(ic, j - k) for k in range(1, RAMP + 1)], (ic, j - RAMP - 1), (ic, j), "s")
        f, j = f - 1, j - RAMP - 1
        run = rng.randint(1, 2)
        cv.room(f, "passage", (ic, j - run + 1, ic + 1, j + 1))
        j -= run - 1
    # the well: a deep shaft across the way, a plank bridge over it
    if not cv.rect_free(f, (ic, j - 2, ic + 1, j), PASSAGE) or not cv.free(f - 2, (ic, j - 1), 2 * H, 0):
        return None
    well = cv.room(f, "well", (ic, j - 2, ic + 1, j))
    cv.door(f, (ic, j), "n", "open")
    cv.hold(f - 2, [(ic, j - 1)], 2 * H, "well")
    meta["wells"] = [{"floor": f, "cell": [ic, j - 1], "depth": 2 * H, "room": well.id}]
    j -= 2
    hw, hd = rng.choice([(4, 4), (5, 4), (4, 5)])
    hall_rect = (ic - hw // 2, j - hd, ic - hw // 2 + hw, j)
    if not cv.rect_free(f, hall_rect, CLEAR["pillared_hall"]):
        return None
    hall = cv.room(f, "pillared_hall", hall_rect)
    cv.door(f, (ic, j), "n", "open")
    meta["chambers"]["hall"] = hall.id
    # the axis turns: on through a side of the hall, down again, to the burial chamber
    turn = rng.choice(["w", "e"])
    fb = max(1, f - rng.randint(1, 2))
    near = (hall_rect[0] - 6, hall_rect[1] - 3) if turn == "w" else (hall_rect[2] + 5, hall_rect[1] - 3)
    bw, bd = rng.choice([(5, 4), (4, 4), (5, 5)])
    burial = _place(cv, fb, "burial", bw, bd, near)
    if burial is None:
        return None
    ante = None
    for side in ("s", "n", "e", "w"):
        ante_near = _step(burial.cells[len(burial.cells) // 2], side, 3)
        ante = _place(cv, fb, "antechamber", 3, 2, ante_near, tries=30)
        if ante and _join(cv, ante, burial, "sealed"):
            break
        if ante:
            _unroom(cv, ante)
            ante = None
    if ante is None or not _join(cv, hall, ante, "slab", sides_a=[turn, "n"]):
        return None
    meta["chambers"].update(burial=burial.id, antechamber=ante.id)
    meta["seals"].append({"rooms": [ante.id, burial.id]})
    # side rooms
    for kind, door in (("store", "open"), ("annex", "open"), ("treasury", "secret")):
        host = rng.choice([hall, burial])
        side = rng.choice(list(P.SIDES))
        got = _side_room(cv, host, kind, door, side)
        if got and kind == "treasury":
            meta["chambers"]["treasury"] = got.id
    _traps(cv, meta, rng.randint(2, 3))
    return p, cv, meta


def _side_room(cv, host, kind, door, prefer=None, tries=12, sizes=((2, 2), (3, 2), (2, 3))):
    rng, p = cv.rng, cv.p
    sides = [prefer] + [s for s in P.SIDES if s != prefer] if prefer else list(P.SIDES)
    for side in sides:
        for f_, c, s in [q for q in ports(p, host, [side])][:tries]:
            n1 = _step(c, s)
            if not cv.free(f_, n1, CLEAR.get(kind, PASSAGE)):
                continue
            w, d = rng.choice(list(sizes))
            dx, dz = P.SIDES[s]
            for off in range(-(w - 1), 1):
                if dx == 0:
                    rect = (n1[0] + off, n1[1] if dz > 0 else n1[1] - d + 1,
                            n1[0] + off + w, (n1[1] + d) if dz > 0 else n1[1] + 1)
                else:
                    rect = (n1[0] if dx > 0 else n1[0] - w + 1, n1[1] + off,
                            (n1[0] + w) if dx > 0 else n1[0] + 1, n1[1] + off + d)
                if cv.rect_free(f_, rect, CLEAR.get(kind, PASSAGE)):
                    r = cv.room(f_, kind, rect)
                    cv.door(f_, c, s, door)
                    return r
    return None


def _mastaba(seed, attempt):
    rng = random.Random(f"tombplan-mastaba-{seed}-{attempt}")
    cols, rows = rng.randint(13, 15) | 1, rng.randint(17, 21) | 1
    base = rng.randint(3, 4)
    p, cv, meta = _new_tomb("mastaba", rng, cols, rows, base, 3, 2 * H)
    # the bench above ground stands two cells in from the plan's edge all round
    inner = _box_inside(p, 2, 2, cols - 2, rows - 2, 5.0)
    rock = _box_inside(p, 0, 0, cols, rows, -0.5)

    def inside(f, c, top, margin):
        if p.floors[f]["y"] >= 0:
            return inner(f, c, top, 0)
        return inner(f, c, top, 0) or rock(f, c, top, margin)   # under the bench the masonry goes on up
    cv.inside = inside
    meta["shape"] = {"kind": "mastaba", "rect": [2, 2, cols - 2, rows - 2], "height": 5.0}
    ic = cols // 2
    f0 = base
    jf = rows - 3
    chapel = cv.room(f0, "chapel", (ic - 1, jf - 2, ic + 2, jf + 1))
    cv.door(f0, (ic, jf), "s", "open")
    meta["entrances"].append({"floor": f0, "cell": [ic, jf], "side": "s", "kind": "main"})
    meta["chambers"]["chapel"] = chapel.id
    serdab = _side_room(cv, chapel, "serdab", "sealed", rng.choice(["w", "e"]))
    if serdab:
        meta["chambers"]["serdab"] = serdab.id
        meta["seals"].append({"rooms": [chapel.id, serdab.id]})
    _side_room(cv, chapel, "store", "open", "n")
    # the stairway down from the back of the chapel
    burial = _place(cv, 1, "burial", rng.choice([3, 4]), 3, (ic, rows // 2 - 2))
    if burial is None:
        return None
    got = _join(cv, chapel, burial, "portcullis", sides_a=["n", "w", "e"], kind="stairway")
    if not got:
        return None
    meta["chambers"]["burial"] = burial.id
    meta["portcullis"] = [{"floor": burial.floor, "rooms": [got[2][-1].id, burial.id], "slabs": 1}]
    _side_room(cv, burial, "store", "open")
    _traps(cv, meta, rng.randint(1, 2))
    return p, cv, meta


def _sunken(seed, attempt):
    rng = random.Random(f"tombplan-sunken-{seed}-{attempt}")
    cols, rows = rng.randint(17, 21) | 1, rng.randint(21, 25) | 1
    base = 3
    p, cv, meta = _new_tomb("sunken", rng, cols, rows, base, 1, -0.5)
    meta["shape"] = {"kind": "sunken", "height": 0.0}
    ic = cols // 2
    # a stair cut down from the sand: its foot is the first room, below ground
    f1 = base - 1
    jt = rows - 2
    foot = cv.room(f1, "stairway", (ic, jt - 1, ic + 1, jt + 1))
    meta["entrances"].append({"floor": f1, "cell": [ic, jt], "side": "s", "kind": "stair"})
    cv.door(f1, (ic, jt), "s", "open")
    meta["shape"]["stair"] = {"floor": f1, "cell": [ic, jt], "rise": H, "side": "s"}
    ante = _place(cv, f1 - 1, "antechamber", rng.choice([4, 5]), 2, (ic, jt - 8))
    if ante is None:
        return None
    got = _join(cv, foot, ante, "sealed", sides_a=["n"], door_a="sealed")
    if not got:
        return None
    cells, _, made = got
    meta["seals"] += [{"rooms": [foot.id, made[0].id]}, {"rooms": [made[-1].id, ante.id]}]
    burial = None
    for side in ("n", "w", "e"):
        burial = _side_room_sized(cv, ante, "burial", "sealed", side, [(4, 3), (3, 4), (3, 3)])
        if burial:
            break
    if burial is None:
        return None
    meta["seals"].append({"rooms": [ante.id, burial.id]})
    meta["chambers"].update(antechamber=ante.id, burial=burial.id)
    annex = _side_room_sized(cv, ante, "annex", "open", rng.choice(["w", "e"]), [(3, 2), (2, 3)])
    if annex:
        meta["chambers"]["annex"] = annex.id
    tre = _side_room_sized(cv, burial, "treasury", "open", None, [(3, 2), (2, 3), (2, 2)])
    if tre:
        meta["chambers"]["treasury"] = tre.id
    _traps(cv, meta, rng.randint(1, 2))
    return p, cv, meta


def _side_room_sized(cv, host, kind, door, prefer, sizes):
    for size in sizes:
        r = _side_room(cv, host, kind, door, prefer, sizes=(size,))
        if r:
            return r
    return None


# --------------------------------------------------------------------------- the plan

def generate(variant="great", seed=0, tries=40):
    """The plan of a pyramid or tomb (see the module docstring), the same for the same seed."""
    if variant not in KINDS:
        raise ValueError(f"unknown tomb {variant!r}: use one of {KINDS}")
    for attempt in range(tries):
        if variant in PYRAMIDS:
            got = _pyramid(variant, seed, attempt)
        else:
            got = {"rock_cut": _rock_cut, "mastaba": _mastaba, "sunken": _sunken}[variant](seed, attempt)
        if not got:
            continue
        p, cv, meta = got
        if not p.all_reachable():
            continue
        meta["clear"] = {r.id: cv.clear[r.id] for r in p.rooms}
        meta["ramp_clear"] = list(cv.ramp_clear)
        meta["storeys"] = len(p.floors)
        meta["attempt"] = attempt
        p.meta = meta
        return p
    raise ValueError(f"no plan for tomb {variant!r} (seed {seed}) after {tries} tries")
