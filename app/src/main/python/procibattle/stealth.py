"""Creeping about at night: buildings to break into, the people and machines that watch them, and an agency that takes
back what was stolen. The rules only, with nothing drawn: a game shows the state and the events. Needs numpy.

    from procibattle import stealth
    ag = stealth.Agency(seed=3)                     # money, kit, and what's been done
    job = ag.offers()[0]                            # a job: where, what for, who's on duty
    m = ag.mission(job)                             # a Mission: m.site is the building, m.guards who's in it
    m.step(1 / 30, move=(0.0, 1.0), gait="sneak", use=False)        # as often as you like; move is in the world (x, z)
    m.target()                                      # what "use" would do here: (what, thing, words, seconds) or None
    m.throw("coin", (x, z))                         # a gadget
    for e in m.pop_events(): ...                    # what happened, in order: {"type": "spotted", ...}
    ag.settle(m)                                    # stars, pay, what's next

The buildings are procibattle.venueplan's (a pub, a church, storage units, offices, a gallery, a lab, a jail, a
depot, a hotel, a museum), their ground floor only, with side doors and air vents added so there's always another way
round. Site(...).model is the model to draw; the rest of a Site is what the rules need of it: what bars the way and
what blocks sight on a grid of 25 cm cells, doors, rooms, lamps, and things to use.

Sight. A guard sees in a cone, farther and quicker in the light than in the dark. Walls and shut doors stop it, glass
and bars don't; anything waist-high hides you if you're bent low behind it. Being seen fills a guard's `aware`: at
NOTICE they come and look, at 1 they're after you, and shout. Sound spreads through doorways, much less through shut
doors and walls: sneaking makes none, walking a little, running a lot. Whoever hears it comes to see.

Nobody is hurt. From behind, a pinch of drowse powder sends a guard to sleep; they wake after a while, or when
somebody finds them, so put them where nobody looks. If you're caught, the job's off; Mission.retry() goes back to the
last quiet moment (the start, or when you last did what you came for).

A job is a dict (see JOBS), and may say more, to lay a night out by hand: `door`, the id of the door to come in by;
`rounds`, for each guard None or the points [[x, z], ...] they go round; `lamps`, {room id: whether it's lit}; `dark`
and `side_doors`, how likely a room is to be unlit, and a side door to be there, 0..1; a list of room ids for `cameras`;
and a `room` for a task. problems(job) says what's wrong with one, and Mission.to_dict() and restore() keep a night.

Bot(mission) plays, for tests and demos.
"""

import copy
import heapq
import math
import random

import numpy as np

CELL = 0.25                                                     # the grid's cell, in metres
COVER = {"lobby": ("modern/furniture", "sofa_2", 1.75, 0.86), "museum": ("venues/furniture", "mineral_case", 1.6, 0.8),
         "warehouse": ("venues/furniture", "packing_table", 2.0, 0.8), "lab": ("modern/furniture", "desk", 1.6, 0.8)}
WAY_IN = 7.0                                                    # how far rounds keep from where you come in (m)
RADIUS = 0.24                                                   # how wide people are
TICK = 1 / 30
NOTICE = 0.4                                                    # `aware` at which a guard comes to look
SPEED = {"sneak": 1.55, "walk": 2.5, "run": 4.3}
LOUD = {"sneak": 0.0, "walk": 3.4, "run": 8.0}                  # how far a step carries, in metres
STRIDE = {"sneak": 0.6, "walk": 0.75, "run": 1.2}

LEVELS = {
    "easy": dict(title="Easy", sight=0.8, notice=0.65, chase=3.0, sleep=240.0, nose=0.7),
    "normal": dict(title="Normal", sight=1.0, notice=1.0, chase=3.6, sleep=120.0, nose=1.0),
    "hard": dict(title="Hard", sight=1.12, notice=1.35, chase=4.05, sleep=70.0, nose=1.2)}

# who might be about: how far they see (m) and how wide (degrees either side), how fast they walk
PEOPLE = {
    "watch": dict(title="Night watch", reach=9.0, half=34.0, walk=1.3, hears=1.0),
    "captain": dict(title="Captain", reach=11.0, half=40.0, walk=1.5, hears=1.25, tough=True),
    "clerk": dict(title="Late worker", reach=7.0, half=38.0, walk=1.1, hears=0.8, timid=True),
    "dog": dict(title="Guard dog", reach=6.0, half=45.0, walk=1.6, hears=1.7, dog=True)}

GADGETS = {
    "coin": dict(title="Lucky penny", about="Rings where it lands. Somebody will go and look.", price=15, most=6,
                 reach=11.0),
    "mouse": dict(title="Clockwork mouse", about="Runs off squeaking the way you point it, and takes them with it.",
                  price=60, most=3, reach=14.0),
    "dart": dict(title="Drowse dart", about="Puts one guard to sleep from a distance. Not a captain who's on to you.",
                 price=90, most=3, reach=9.0),
    "smoke": dict(title="Smoke pot", about="Nobody sees through it. If somebody grabs you, one goes off by itself.",
                  price=80, most=3, reach=7.0),
    "jammer": dict(title="Hum box", about="Cameras and light beams near it go to sleep for a while.", price=70, most=3,
                   reach=8.0),
    "biscuit": dict(title="Dog biscuit", about="A guard dog that gets one is your friend for life.", price=20, most=4,
                    reach=8.0)}

UPGRADES = {
    "shoes": dict(title="Felt soles", about="Your steps carry half as far.", price=220),
    "coat": dict(title="Midnight coat", about="Harder to see in the dark, and slower to be noticed.", price=300),
    "fingers": dict(title="Quick fingers", about="Locks, safes and cases take you half the time.", price=260),
    "ears": dict(title="Keen ears", about="You can tell where people are through a wall, near by.", price=240),
    "legs": dict(title="Long legs", about="You run and sneak a sixth faster.", price=280),
    "satchel": dict(title="Deep satchel", about="Room for two more of everything.", price=200),
    "powder": dict(title="Strong powder", about="Those you put to sleep sleep twice as long.", price=240)}

# the most of each a job may have
MOST = {"guards": 9, "tasks": 4, "loot": 6, "locks": 8, "cards": 1, "vents": 4, "lockers": 6, "cameras": 5, "beams": 3}

# rooms nobody patrols and nothing's put in
SHUT_ROOMS = ("stairwell", "lift", "utility")
SMALL = ("washroom", "lift", "utility", "stairwell", "airlock", "prison_cell")


def _smooth(a):
    return a * a * (3 - 2 * a)


def wrap(d):
    """An angle in degrees, brought between -180 and 180."""
    return (d + 180.0) % 360.0 - 180.0


def bearing(x0, z0, x1, z1):
    """The way from one point to another, in degrees (0 is +z, 90 is +x)."""
    return math.degrees(math.atan2(x1 - x0, z1 - z0))


# --------------------------------------------------------------------------- the building

class Door:
    """A door: `pos` its middle, `side` of the cell it's on ("n", "s", "e", "w"), `open` 0..1, `lock` None, "key" (it
    can be picked), "card" (it wants a card) or "shut" (nobody comes this way)."""

    def __init__(self, n, meta, joints):
        self.id, self.kind, self.rooms = n, meta["kind"], tuple(meta["rooms"])
        self.x, self.z, self.side = meta["pos"][0], meta["pos"][2], meta["side"]
        self.along = "x" if self.side in "ns" else "z"          # the way the wall runs
        self.parts = {p: joints[p] for p in (meta.get("parts") or []) if p in joints}
        self.clear = self.kind in ("glass", "bars")             # seen through while shut
        self.lock, self.open, self.hold, self.way_out = None, 0.0, 0.0, False
        self.inner = None                                       # the room a card keeps you out of (not in)

    @property
    def shut(self):
        return self.open < 0.5

    def gap(self, x, z):
        """(how far from the doorway's line, how far along it from its middle)."""
        return (abs(z - self.z), abs(x - self.x)) if self.along == "x" else (abs(x - self.x), abs(z - self.z))


class Thing:
    """Something to use, or that watches: `kind`, where it stands and which way it faces, and (ax, az), where to stand
    to use it. `on` for what can be on or off, `done` for what can be done once."""

    def __init__(self, n, kind, x, z, yaw=0.0, room=None, **kw):
        self.id, self.kind, self.x, self.z, self.yaw, self.room = n, kind, x, z, yaw, room
        self.ax, self.az, self.on, self.done, self.hold, self.got, self.y = x, z, True, False, 0.0, 0.0, 0.0
        self.asset = None
        self.__dict__.update(kw)


class Lamp:
    def __init__(self, x, z, room, circuit, power, reach):
        self.x, self.z, self.room, self.circuit, self.power, self.reach = x, z, room, circuit, power, reach
        self.field = None


class Site:
    """A building's ground floor, for creeping about in: `model` to draw (its parts "f0_ceiling" left out), `doors`,
    `rooms` (dicts with id, kind and rect x0, z0, x1, z1), `lamps`, `things`, and grids indexed [iz, ix]: `tall` what
    stops people and sight, `low` what stops people and hides those bent low, `room_of` the room's id or -1."""

    def __init__(self, kind, variant, seed=0, side_doors=0.6, locks=2, cards=0, lockers=4, vents=2, dark=0.15,
                 not_by=(), door=None, lamps=None):
        self.kind, self.variant, self.seed, self.not_by = kind, variant, seed, not_by
        self.rng = random.Random(f"site:{kind}:{variant}:{seed}")
        self._plan(side_doors)
        self._grid()
        self._doors()
        self._reach(door)
        self.things = []
        self._lamps(dark)
        self.on.update({k: bool(v) for k, v in (lamps or {}).items() if k in self.on})
        self._fittings(vents, lockers)
        self._locks(locks, cards)
        self.light_up()

    # -- making it

    def _plan(self, chance):
        from . import venueplan as VP
        from .floorplan import _Plate
        from .kits import venues
        from .kits import walkable as W
        p = copy.deepcopy(VP.generate(self.kind, self.variant, self.seed))
        plate, rng = _Plate(p, 0), self.rng
        rooms = p.rooms_on(0)
        self.side = []
        for a in rooms:                                         # side doors: another way round
            for b in rooms:
                if b.id <= a.id or a.kind in SMALL or b.kind in SMALL or a.kind in SHUT_ROOMS or b.kind in SHUT_ROOMS:
                    continue
                if any(set(d["rooms"]) == {a.id, b.id} for d in p.doors_on(0)):
                    continue
                edges = [e for e in plate.shared(a, b)]
                if len(edges) >= 2 and rng.random() < chance:
                    c, s = edges[0] if rng.random() < 0.6 else edges[-1]
                    plate.door(a, c, s, "door")
                    self.side.append((a.id, b.id))
        self.plan = p
        st = venues.style_for(self.kind, self.variant, self.seed, p.meta["decay"])
        m = W.build(p, st, self.seed, floors=[0], furnished=True, roof=False,
                    name=f"site_{self.kind}_{self.variant}_{self.seed}")
        W._to_layout(m, venues.LAYOUT)
        self.model = m
        self.rooms = {r["id"]: r for r in m.meta["rooms"] if r["floor"] == 0}

    def _grid(self):
        rects = [r["rect"] for r in self.rooms.values()]
        pad = 1.5
        self.x0, self.z0 = min(r[0] for r in rects) - pad, min(r[1] for r in rects) - pad
        self.w = int(round((max(r[2] for r in rects) + pad - self.x0) / CELL))
        self.h = int(round((max(r[3] for r in rects) + pad - self.z0) / CELL))
        self.tall = np.zeros((self.h, self.w), bool)
        self.low = np.zeros((self.h, self.w), bool)
        self.wall = np.zeros((self.h, self.w), bool)
        self.room_of = np.full((self.h, self.w), -1, np.int16)
        for i, r in self.rooms.items():
            self.room_of[self._box(*r["rect"])] = i
        self.tall[self.room_of < 0] = True                      # (outside)
        self.wall |= self.tall
        for c in self.model.meta["colliders"]:
            part = c["part"]
            if part in ("foundation",) or part.endswith("_floor"):
                continue
            (cx, cy, cz), (sx, sy, sz) = c["center"], c["size"]
            if part == "f0_walls":
                lo, hi = (cx - sx / 2, cy - sy / 2, cz - sz / 2), (cx + sx / 2, cy + sy / 2, cz + sz / 2)
            else:
                mat = np.asarray(self.model.world_matrix(part), dtype=float)
                q = np.array([[cx + a * sx / 2, cy + b * sy / 2, cz + e * sz / 2, 1.0]
                              for a in (-1, 1) for b in (-1, 1) for e in (-1, 1)]) @ mat.T
                lo, hi = q[:, :3].min(0), q[:, :3].max(0)
            if lo[1] > 1.5 or hi[1] < 0.3:                      # hung up high, or stepped over
                continue
            where = self._box(lo[0], lo[2], hi[0], hi[2], 0.3)
            (self.tall if hi[1] >= 1.4 else self.low)[where] = True
            if part == "f0_walls":
                self.wall[where] = True
        self.smoke = []

    def _box(self, x0, z0, x1, z1, need=0.5):
        """The slices of the cells a box covers (at least `need` of each, or the one it's in)."""
        def span(a, b, o, n):
            i, j = math.ceil((a - o) / CELL - 1 + need), math.floor((b - o) / CELL + 1 - need)
            if j <= i:
                i = int(((a + b) / 2 - o) / CELL)
                j = i + 1
            return slice(max(0, i), min(n, j))
        return span(z0, z1, self.z0, self.h), span(x0, x1, self.x0, self.w)

    def _doors(self):
        joints = {j["part"]: j["range"][1] for j in self.model.meta["joints"]}
        self.doors, self.arches = [], []
        for d in self.model.meta["doors"]:
            if d["floor"] != 0:
                continue
            (x, _, z), kind = d["pos"], d["kind"]
            half, thick = 1.0, 0.2
            flat = d["side"] in "ns"
            # the jambs either side of an opening 1.2 m wide
            if kind != "open":
                for s in (-1, 1):
                    a, b = sorted((s * 0.62, s * half))
                    where = self._box(x + a, z - thick, x + b, z + thick) if flat else \
                        self._box(x - thick, z + a, x + thick, z + b)
                    self.tall[where] = self.wall[where] = True
            gap = self._box(x - 0.62, z - thick, x + 0.62, z + thick) if flat else \
                self._box(x - thick, z - 0.62, x + thick, z + 0.62)
            if kind in ("arch", "open") and d["rooms"][1] is not None:
                self.arches.append((x, z, flat))
                continue
            if kind == "lift" or d["rooms"][1] is None and kind == "open":
                wide = self._box(x - half, z - thick, x + half, z + thick) if flat else \
                    self._box(x - thick, z - half, x + thick, z + half)
                self.tall[wide] = self.wall[wide] = True
                if kind == "open":                              # a loading door, shut for the night
                    self.arches.append((x, z, flat, "shutter"))
                continue
            door = Door(len(self.doors), d, joints)
            door.cells = gap
            if d["rooms"][1] is None:
                door.lock = "shut"
            self.tall[gap] = self.low[gap] = False
            self.doors.append(door)

    def _reach(self, door=None):
        """Where people fit, and what can be walked to from the way in."""
        outs = [d for d in self.doors if d.rooms[1] is None]
        outs = [d for d in outs if self.rooms[d.rooms[0]]["kind"] not in self.not_by] or outs
        ends = [d for d in outs if d.kind == "door"] or outs
        self.way_in = next((d for d in outs if d.id == door), self.rng.choice(ends))
        for d in self.doors:                                    # any way out will do, once it's done
            d.way_out = d.rooms[1] is None
        self._free()
        x, z = self.inside(self.way_in)
        self.start = self.nearest(x, z)
        self.main = self._flood(self.start)

    def _free(self):
        """Cells somebody's middle can be in: nothing solid in them or beside them."""
        b = self.tall | self.low
        for d in self.doors:
            if d.lock == "shut":
                b[d.cells] = True
        f = ~b
        for dz, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            f &= ~np.roll(b, (dz, dx), (0, 1))
        self.free = f

    def _flood(self, at):
        seen = np.zeros_like(self.free)
        i, j = self.cell(*at)
        todo, seen[j, i] = [(j, i)], True
        free = self.free
        while todo:
            j, i = todo.pop()
            for q in ((j + 1, i), (j - 1, i), (j, i + 1), (j, i - 1)):
                if free[q] and not seen[q]:
                    seen[q] = True
                    todo.append(q)
        return seen

    def inside(self, door, by=0.7):
        """The point just inside a door that leads out."""
        dx, dz = {"n": (0, 1), "s": (0, -1), "e": (-1, 0), "w": (1, 0)}[door.side]
        return door.x + dx * by, door.z + dz * by

    def cell(self, x, z):
        return (min(self.w - 1, max(0, int((x - self.x0) / CELL))), min(self.h - 1, max(0, int((z - self.z0) / CELL))))

    def at(self, i, j):
        return self.x0 + (i + 0.5) * CELL, self.z0 + (j + 0.5) * CELL

    def nearest(self, x, z, mask=None, reach=6.0):
        """The middle of the nearest cell people fit in (and `mask` allows)."""
        f = self.free if mask is None else mask
        i, j = self.cell(x, z)
        if f[j, i]:
            return self.at(i, j)
        r = int(reach / CELL)
        j0, i0 = max(0, j - r), max(0, i - r)
        js, is_ = np.nonzero(f[j0:j + r + 1, i0:i + r + 1])
        if not len(js):
            return self.at(i, j)
        k = int(np.argmin((js + j0 - j) ** 2 + (is_ + i0 - i) ** 2))
        return self.at(int(is_[k]) + i0, int(js[k]) + j0)

    # -- light

    def _lamps(self, dark):
        rng = self.rng
        self.lamps, self.on = [], {}
        for r in self.rooms.values():
            if r["kind"] in SHUT_ROOMS:
                continue
            x0, z0, x1, z1 = r["rect"]
            w, d = x1 - x0, z1 - z0
            area = w * d
            nx, nz = max(1, round(w / 7.0)), max(1, round(d / 7.0))
            hall = area > 90 or r["kind"].endswith("hall") and max(w, d) > 16
            for i in range(nx):
                for j in range(nz):
                    if hall and max(w, d) > 30 and (i + j) % 2:     # at night a long hall has every other lamp on
                        continue
                    x, z = x0 + w * (i + 0.5) / nx, z0 + d * (j + 0.5) / nz
                    reach = max(4.5, math.hypot(w / nx, d / nz) * 0.62)
                    self.lamps.append(Lamp(x, z, r["id"], r["id"], 0.95 if not hall else 0.8, reach))
            self.on[r["id"]] = hall or rng.random() >= dark

        def size(r):
            x0, z0, x1, z1 = r["rect"]
            return r["kind"].endswith("hall") or r["kind"] == "bar_room", (x1 - x0) * (z1 - z0)
        self.hall = max(self.rooms.values(), key=size)["id"]

    def light_up(self):
        """Works out what each lamp lights (nothing moves that would change it but its switch)."""
        solid = self.tall.copy()
        for d in self.doors:
            if not d.clear:
                solid[d.cells] = True
        jj, ii = np.mgrid[0:self.h, 0:self.w]
        for q in self.lamps:
            seen = self.view(q.x, q.z, q.reach, solid=solid, rays=200)
            x, z = self.x0 + (ii + 0.5) * CELL, self.z0 + (jj + 0.5) * CELL
            d2 = ((x - q.x) ** 2 + (z - q.z) ** 2) / (q.reach * q.reach)
            q.field = np.where(seen, q.power * np.clip(1.15 - d2, 0, 1), 0).astype(np.float32)
        self.relight()

    def relight(self):
        """The light on every cell, 0..1, as the switches are."""
        out = np.full((self.h, self.w), 0.08, np.float32)
        for q in self.lamps:
            if self.on.get(q.circuit):
                out += q.field
        self.light = np.minimum(out, 1.0)
        return self.light

    # -- sight

    def solid(self):
        """What stops sight now: what's tall, and shut doors that can't be seen through."""
        s = self.tall.copy()
        for d in self.doors:
            if d.shut and not d.clear:
                s[d.cells] = True
        for x, z, r in self.smoke:
            i, j = self.cell(x, z)
            n = int(r / CELL)
            jj, ii = np.ogrid[-n:n + 1, -n:n + 1]
            disc = jj * jj + ii * ii <= n * n
            j0, i0 = max(0, j - n), max(0, i - n)
            j1, i1 = min(self.h, j + n + 1), min(self.w, i + n + 1)
            s[j0:j1, i0:i1] |= disc[j0 - j + n:j1 - j + n, i0 - i + n:i1 - i + n]
        return s

    def view(self, x, z, reach, solid=None, rays=180, a0=0.0, a1=360.0):
        """The cells seen from a point: a grid of bools (the nearest solid ones too, so that walls show)."""
        solid = self.solid() if solid is None else solid
        a = np.radians(np.linspace(a0, a1, rays, endpoint=False))
        t = np.arange(0.0, reach, CELL * 0.8)
        i = ((x + np.sin(a)[:, None] * t - self.x0) / CELL).astype(int)
        j = ((z + np.cos(a)[:, None] * t - self.z0) / CELL).astype(int)
        np.clip(i, 0, self.w - 1, i)
        np.clip(j, 0, self.h - 1, j)
        hit = np.cumsum(solid[j, i], axis=1)
        ok = np.ones_like(hit, bool)
        ok[:, 1:] = hit[:, :-1] < 1
        out = np.zeros((self.h, self.w), bool)
        out[j[ok], i[ok]] = True
        return out

    def fan(self, x, z, yaw, half, reach, rays=25, solid=None):
        """A cone of sight along the floor, for drawing: arrays (angles in radians, how far each ray gets, where along
        it somebody bent low is hidden: from, to (equal where nowhere))."""
        solid = self.solid() if solid is None else solid
        a = np.radians(yaw + np.linspace(-half, half, rays))
        t = np.arange(0.1, max(reach, 0.2), CELL * 0.5)
        i = np.clip(((x + np.sin(a)[:, None] * t - self.x0) / CELL).astype(int), 0, self.w - 1)
        j = np.clip(((z + np.cos(a)[:, None] * t - self.z0) / CELL).astype(int), 0, self.h - 1)
        hit = solid[j, i]
        far = np.where(hit.any(1), t[hit.argmax(1)], reach)
        cover = self.low[j, i] & (t > 0.8)
        b = np.where(cover.any(1), t[cover.argmax(1)], reach)
        b = np.minimum(b, far)
        return a, far, b, np.minimum(b + 1.7, far)

    def clear(self, x0, z0, x1, z1, solid=None, low=False):
        """Whether one point sees another. low: the other's bent low, and hides behind what's waist-high near them."""
        d = math.hypot(x1 - x0, z1 - z0)
        n = max(1, int(d / (CELL * 0.6)))
        grid = self.tall if solid is None else solid
        lows, w, h = self.low, self.w, self.h
        dx, dz = (x1 - x0) / n, (z1 - z0) / n
        x, z = (x0 - self.x0) / CELL, (z0 - self.z0) / CELL
        dx, dz = dx / CELL, dz / CELL
        near = d - 1.6
        for k in range(1, n):
            i, j = int(x + dx * k), int(z + dz * k)
            if not (0 <= i < w and 0 <= j < h) or grid[j, i]:
                return False
            if low and lows[j, i] and d * k / n > near and d * k / n > 0.8:
                return False
        return True

    # -- walking

    def straight(self, x0, z0, x1, z1):
        """Whether somebody can walk straight from one point to another."""
        n = max(1, int(math.hypot(x1 - x0, z1 - z0) / (CELL * 0.6)))
        f = self.free
        for k in range(n + 1):
            i, j = self.cell(x0 + (x1 - x0) * k / n, z0 + (z1 - z0) * k / n)
            if not f[j, i]:
                return False
        return True

    def path(self, x0, z0, x1, z1, cost=None, limit=20000, bar=()):
        """A way to walk, as points (ending there), or None. cost: a grid of extra cost for each cell; bar: doors to
        keep away from."""
        a, b = self.cell(*self.nearest(x0, z0)), self.cell(*self.nearest(x1, z1))
        free, w = self.free, self.w
        if bar:
            free = free.copy()
            for d in bar:
                free[d.cells] = False
        flat, start, goal = free.ravel(), a[1] * w + a[0], b[1] * w + b[0]
        extra = None if cost is None else cost.ravel()
        gi, gj = b
        best, came, heap, count = {start: 0.0}, {start: None}, [(0.0, start)], 0
        moves = ((1, 1.0), (-1, 1.0), (w, 1.0), (-w, 1.0), (w + 1, 1.414), (w - 1, 1.414), (1 - w, 1.414),
                 (-w - 1, 1.414))
        done = set()
        while heap:
            _, n = heapq.heappop(heap)
            if n == goal:
                break
            if n in done:
                continue
            done.add(n)
            count += 1
            if count > limit:
                return None
            c = best[n]
            for dn, step in moves:
                q = n + dn
                if not flat[q] or q in done:
                    continue
                if step > 1 and not (flat[n + (1 if dn in (w + 1, 1 - w) else -1)] and flat[n + (w if dn > 1 else -w)]):
                    continue
                k = c + step + (0.0 if extra is None else float(extra[q]))
                if k < best.get(q, 1e18):
                    best[q], came[q] = k, n
                    i, j = q % w, q // w
                    dx, dz = abs(i - gi), abs(j - gj)
                    heapq.heappush(heap, (k + (max(dx, dz) + 0.414 * min(dx, dz)) * 1.02, q))
        else:
            return None
        cells, n = [], goal
        while n is not None:
            cells.append(self.at(n % w, n // w))
            n = came[n]
        cells.reverse()
        if cost is not None:
            return cells[1:] or cells
        out, k = [], 0                                          # cut the corners that can be cut
        while k < len(cells) - 1:
            far = k + 1
            hop = min(len(cells) - 1, k + 40)
            while hop > far:
                if self.straight(*cells[k], *cells[hop]):
                    far = hop
                    break
                hop -= max(1, (hop - far) // 3)
            out.append(cells[far])
            k = far
        return out or cells[-1:]

    # -- sound

    def spread(self, x, z, reach):
        """How far sound has to go to each half-metre cell round a point, as (grid, x0, z0): through open air, muffled
        by shut doors and more by walls."""
        i, j = self.cell(x, z)
        n = int(reach / CELL) + 2
        i0, j0 = max(0, i - n) // 2 * 2, max(0, j - n) // 2 * 2
        i1, j1 = min(self.w, i + n), min(self.h, j + n)
        i1, j1 = i0 + (i1 - i0) // 2 * 2, j0 + (j1 - j0) // 2 * 2

        def half(g):
            g = g[j0:j1, i0:i1]
            return g[::2, ::2] | g[1::2, ::2] | g[::2, 1::2] | g[1::2, 1::2]
        doors = np.zeros_like(self.wall)
        for d in self.doors:
            if d.shut:
                doors[d.cells] = True
        walls, shut = half(self.wall & ~doors), half(doors)
        cost = np.where(walls, 5.0, np.where(shut, 2.2, 0.0)) + 0.5
        cost = np.where(walls & shut, 2.7, cost)
        out = np.full(cost.shape, 1e9)
        out[min(cost.shape[0] - 1, (j - j0) // 2), min(cost.shape[1] - 1, (i - i0) // 2)] = 0.0
        for _ in range(int(reach / 0.5) + 2):
            was = out
            q = np.pad(out, 1, constant_values=1e9)
            side = np.minimum(np.minimum(q[1:-1, :-2], q[1:-1, 2:]), np.minimum(q[:-2, 1:-1], q[2:, 1:-1])) + cost
            diag = np.minimum(np.minimum(q[:-2, :-2], q[2:, 2:]), np.minimum(q[:-2, 2:], q[2:, :-2])) + cost * 1.41
            out = np.minimum(out, np.minimum(side, diag))
            if np.array_equal(was, out):
                break
        return out, self.x0 + i0 * CELL, self.z0 + j0 * CELL

    @staticmethod
    def hears(field, x, z):
        g, x0, z0 = field
        i, j = int((x - x0) / (2 * CELL)), int((z - z0) / (2 * CELL))
        return float(g[j, i]) if 0 <= j < g.shape[0] and 0 <= i < g.shape[1] else 1e9

    # -- things to use

    def add(self, kind, x, z, yaw=0.0, room=None, **kw):
        t = Thing(len(self.things), kind, x, z, yaw, room, **kw)
        self.things.append(t)
        return t

    def of(self, kind):
        return [t for t in self.things if t.kind == kind]

    def wall_spot(self, room, w, d, rng=None, deep=True, near=None, front=0.6, y=0.0):
        """A place in a room with its back to a wall: (x, z, yaw, standing x, z), or None. deep: it stands on the
        floor (so nothing else may); near: prefer places near a point."""
        rng = rng or self.rng
        x0, z0, x1, z1 = self.rooms[room]["rect"]
        solid = self.tall | self.low
        got = []
        for side, yaw in (("n", 0.0), ("s", 180.0), ("w", 90.0), ("e", 270.0)):
            along = x1 - x0 if side in "ns" else z1 - z0
            steps = int(along / CELL)
            for k in range(2, steps - 1):
                t = (k + 0.5) * CELL if int(round(w / CELL)) % 2 else k * CELL
                if t - w / 2 < 0.2 or t + w / 2 > along - 0.2:
                    continue
                inset = 0.13
                if side == "n":
                    bx, bz, ux, uz = x0 + t, z0 + inset, 0, 1
                elif side == "s":
                    bx, bz, ux, uz = x0 + t, z1 - inset, 0, -1
                elif side == "w":
                    bx, bz, ux, uz = x0 + inset, z0 + t, 1, 0
                else:
                    bx, bz, ux, uz = x1 - inset, z0 + t, -1, 0

                def box(a, b, half):
                    xs, zs = sorted((bx + ux * a, bx + ux * b)), sorted((bz + uz * a, bz + uz * b))
                    if ux:
                        zs = [bz - half, bz + half]
                    else:
                        xs = [bx - half, bx + half]
                    return self._box(xs[0], zs[0], xs[1], zs[1], 0.5)
                back = self.wall[box(-0.3, -0.02, w / 2 + 0.1)]
                if not back.size or not back.all():             # a doorway, or an open side
                    continue
                if solid[box(0.14, d if deep else 0.4, w / 2)].any():
                    continue
                sx, sz = bx + ux * (d + front if deep else front), bz + uz * (d + front if deep else front)
                i, j = self.cell(sx, sz)
                if not self.main[j, i] or self.room_of[j, i] != room:
                    continue
                if any(math.hypot(o.x - bx, o.z - bz) < (w + getattr(o, "wide", 0.4)) / 2 + 0.15 for o in self.things):
                    continue
                if any(math.hypot(o.ax - sx, o.az - sz) < 0.9 for o in self.things):
                    continue
                if deep and any(max(g) < 1.35 for g in (q.gap(bx, bz) for q in self.doors)):
                    continue
                score = rng.random() if near is None else math.hypot(bx - near[0], bz - near[1]) + rng.random() * 0.3
                got.append((score, bx, bz, yaw, sx, sz))
        if not got:
            return None
        return min(got)[1:]

    def put(self, kind, room, w, d, high=1.0, hold=0.0, deep=True, near=None, rng=None, **kw):
        """Stands a thing against a wall of a room, and makes sure everywhere can still be got to."""
        spot = self.wall_spot(room, w, d, rng, deep, near)
        if spot is None:
            return None
        x, z, yaw, ax, az = spot
        if deep:
            ux, uz = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
            xs = sorted((x - abs(uz) * w / 2, x + abs(uz) * w / 2)) if not round(ux) else sorted((x, x + ux * d))
            zs = sorted((z - abs(ux) * w / 2, z + abs(ux) * w / 2)) if not round(uz) else sorted((z, z + uz * d))
            grid = self.tall if high >= 1.4 else self.low
            where = self._box(xs[0], zs[0], xs[1], zs[1], 0.4)
            was, before = grid[where].copy(), self.main
            grid[where] = True
            self._free()
            now = self._flood(self.start)
            if not self._joined(before, now) or not now[self.cell(ax, az)[::-1]] or \
                    not all(now[self.cell(o.ax, o.az)[::-1]] for o in self.things):
                grid[where] = was
                self._free()
                return None
            self.main = now
        t = self.add(kind, x, z, yaw, room, ax=ax, az=az, hold=hold, wide=w, **kw)
        return t

    def _joined(self, before, now):
        """Whether each room that could be got to still can."""
        a = np.bincount(self.room_of[before & (self.room_of >= 0)], minlength=1)
        b = np.bincount(self.room_of[now & (self.room_of >= 0)], minlength=len(a))
        return bool(np.all(b[:len(a)] >= a * 0.6))

    def stand(self, x, z, r=0.3, kind="pedestal", **kw):
        """Stands a thing on open floor, or None if that would shut something off."""
        where = self._box(x - r, z - r, x + r, z + r, 0.4)
        if (self.tall | self.low)[where].any():
            return None
        before = self.main
        self.low[where] = True
        self._free()
        now = self._flood(self.start)
        ax, az = self.nearest(x, z, now, 1.6)
        if not self._joined(before, now) or math.hypot(ax - x, az - z) > 1.5 or \
                not all(now[self.cell(o.ax, o.az)[::-1]] for o in self.things):
            self.low[where] = False
            self._free()
            return None
        self.main = now
        i, j = self.cell(x, z)
        return self.add(kind, x, z, 0.0, int(self.room_of[j, i]), ax=ax, az=az, **kw)

    def reached(self, room):
        return bool((self.main & (self.room_of == room)).any())

    def usable(self, small=False):
        """Rooms that can be got to, biggest first."""
        got = [r for r in self.rooms.values() if r["kind"] not in SHUT_ROOMS and self.reached(r["id"])
               and (small or r["kind"] not in SMALL)]
        return sorted(got, key=lambda r: ((r["rect"][0] - r["rect"][2]) * (r["rect"][3] - r["rect"][1]), r["id"]))

    def middle(self, room):
        """Somewhere near the middle of a room that can be walked to."""
        x0, z0, x1, z1 = self.rooms[room]["rect"]
        return self.nearest((x0 + x1) / 2, (z0 + z1) / 2, self.main & (self.room_of == room), 12.0)

    def _fittings(self, vents, lockers):
        rng = self.rng
        rooms = self.usable()
        for r in rooms:                                         # a switch by a door of every room
            ds = [d for d in self.doors if r["id"] in d.rooms and d.lock != "shut"]
            near = (ds[0].x, ds[0].z) if ds else None
            self.put("switch", r["id"], 0.25, 0.1, deep=False, near=near, asset=("security/prop", "light_switch", 1))
        back = [r for r in rooms if r["id"] != self.hall and not self._way(r["id"])]
        rng.shuffle(back)
        first = sorted(back, key=lambda r: r["kind"] not in ("storeroom", "kitchen", "cellar", "laundry", "dock_office",
                                                             "break_room", "vestry", "storage_unit", "mail_room"))
        for r in first:
            if self.put("fuse", r["id"], 0.75, 0.3, hold=1.2, deep=False, asset=("security/prop", "fuse_box", 1)):
                break
        # vents: from one room to another that no door joins
        pairs = []
        for a in back:
            for b in rooms:
                if a["id"] == b["id"] or any(set(d.rooms) == {a["id"], b["id"]} for d in self.doors):
                    continue
                (ax, az), (bx, bz) = self.middle(a["id"]), self.middle(b["id"])
                far = math.hypot(ax - bx, az - bz)
                if 5 < far < 22:
                    pairs.append((rng.random() + (0.6 if b["id"] == self.hall else 0.0), a["id"], b["id"]))
        used = {}
        for _, a, b in sorted(pairs):
            if vents <= 0:
                break
            if used.get(a, 0) or used.get(b, 0):
                continue
            look = ("security/prop", "vent", 1)
            p = self.put("vent", a, 0.85, 0.12, deep=False, asset=look, hold=0.5)
            q = p and self.put("vent", b, 0.85, 0.12, deep=False, asset=look, hold=0.5, near=(p.x, p.z))
            if p and not q:
                self.things.pop()
            if p and q:
                p.other, q.other = q.id, p.id
                used[a] = used[b] = 1
                vents -= 1
        order = rooms[:1] + back
        for r in order[:lockers + 3]:
            if len(self.of("locker")) >= lockers:
                break
            self.put("locker", r["id"], 0.8, 0.62, high=1.9, asset=("security/prop", "locker", 1), full=None)

    def _way(self, room):
        """Whether a room is the one you come in by."""
        return room in self.way_in.rooms

    def _locks(self, keys, cards):
        """Locks some doors: none that is the only way to somewhere you'd need, unless it can be opened."""
        rng = self.rng
        doors = [d for d in self.doors if d.lock is None and not d.clear and None not in d.rooms
                 and not self._way(d.rooms[0]) and not (self._way(d.rooms[1]) and len(self.rooms) < 7)]
        rng.shuffle(doors)
        for d in doors[:keys]:
            d.lock = "key"
        self.spare = doors[keys:]
        self.cards = cards


# --------------------------------------------------------------------------- who's about

class Guard:
    """Somebody on duty. `state`: walk (the round), pause, look (something's caught their eye), search, chase, tell (a
    late worker off to fetch somebody), sleep, eat (a dog with a biscuit) or fuss (a dog that likes you). `aware` 0..1
    is how sure they are that you're there; `yaw` where they face, `eyes` where they look."""

    def __init__(self, n, kind, route, seed=0):
        self.id, self.kind, self.spec = n, kind, PEOPLE[kind]
        self.route, self.leg = route, 0                         # [(x, z, seconds to stay, yaw or None), ...]
        self.x, self.z = route[0][:2]
        self.yaw = self.eyes = 0.0
        self.state, self.t, self.aware, self.seen, self.since = "pause", 1.0, 0.0, None, 99.0
        self.path, self.goal, self.speed, self.wary, self.asleep, self.stowed = [], None, 0.0, False, 0.0, False
        self.friend, self.dragged, self.sees, self.look, self.spots, self.lost = False, False, False, 0.0, [], 0.0
        self.plan, self.moved, self.phase, self.why, self.stuck = 0.0, 0.0, seed * 1.7, None, 0.0
        self.card = False

    @property
    def up(self):
        return self.asleep <= 0

    @property
    def calm(self):
        return self.up and self.state in ("walk", "pause", "eat", "fuss")


def _face(yaw, want, most):
    return yaw + max(-most, min(most, wrap(want - yaw)))


class You:
    def __init__(self, x, z):
        self.x, self.z, self.yaw, self.gait, self.moving = x, z, 0.0, "sneak", False
        self.place = None                                       # the locker or vent you're in
        self.crawl = 0.0                                        # how far along a vent
        self.drag = None                                        # who you're dragging
        self.stride, self.light, self.seen = 0.0, 0.0, 0.0
        self.busy = None                                        # [what, thing, how long so far, how long]


# --------------------------------------------------------------------------- a job

class Mission:
    """A night's work. After each step: `you`, `guards`, `site`, `tasks` (what to do), `over` with `won` and `reason`,
    and pop_events(). `kit` is what's left in the satchel."""

    def __init__(self, job, kit=None, upgrades=(), level="normal", site=None):
        self.job, self.level, self.has = job, LEVELS[level], set(upgrades)
        self.level_name = level
        self.kit = dict(kit or {})
        self.site = site or make_site(job)
        s = self.site
        self.rng = random.Random(f"mission:{job['seed']}")
        self.you = You(*s.start)
        self.you.yaw = bearing(s.way_in.x, s.way_in.z, *s.start)
        self.events, self.t, self.over, self.won, self.reason = [], 0.0, False, False, ""
        self.spotted = self.slept = self.alarms = self.found = self.tries = 0
        self.alarm, self.cards, self.tense = 0.0, 0, 0.0
        self.toys, self.cams_off, self.beams_off, self.left = [], False, False, 0.0
        self.friend, self.trail = None, []
        self.want_use = False
        self._place_things()
        self._place_guards()
        self._solid = s.solid()
        self._mark()
        self.first = self.marked

    # -- setting it up

    def _place_things(self):
        s, job, rng = self.site, self.job, self.rng
        self.tasks = []
        sx, sz = s.start

        def far(r):
            x, z = s.middle(r["id"])
            return math.hypot(x - sx, z - sz)
        rooms = [r for r in s.usable() if not s._way(r["id"]) and r["id"] != s.hall] or s.usable()
        goals = []
        for want in job["tasks"]:
            # its own kind of room, or failing that another, or one that has a task already; the furthest first
            fit = sorted(rooms, key=lambda r: (r["id"] in goals, r["kind"] not in want["rooms"], -far(r)))
            if want.get("room") in s.rooms:                     # (or just where it's said to be)
                fit = [s.rooms[want["room"]]] + fit
            for r in fit + [r for r in s.usable() if r not in fit]:
                t = self._goal(want, r["id"])
                if t is not None:
                    goals.append(r["id"])
                    self.tasks.append(t)
                    break
            else:
                raise ValueError(f"nowhere in {job['venue']} for {want['label']}")
        self.goals = goals
        if job.get("friend"):                                   # somebody to let out
            cells = [r for r in s.rooms.values() if r["kind"] == "prison_cell" and s.reached(r["id"])]
            r = rng.choice(cells) if cells else rooms[-1]
            x, z = s.middle(r["id"])
            t = s.add("friend", x, z, rng.uniform(0, 360), r["id"], hold=1.0, label=job["friend"])
            t.ax, t.az = x, z
            self.tasks.append(t)
            goals.append(r["id"])
            for d in s.doors:
                if r["id"] in d.rooms:
                    d.lock = "key"
        # the best way in to what you came for wants a card, if there is one to be had
        if s.cards and goals:
            shut = [d for d in s.doors if goals[0] in d.rooms and d.lock != "shut"]
            for d in shut:
                d.lock, d.inner = "card", goals[0]
        # little things that belong to somebody else
        self.loot = []
        pool = [r for r in s.usable(True) if r["id"] not in goals and r["kind"] not in ("stairwell", "lift")]
        rng.shuffle(pool)
        pool.sort(key=lambda r: s._way(r["id"]))
        for name in job.get("loot", ()):
            while pool:
                r = pool.pop(0)
                t = s.put("loot", r["id"], 0.6, 0.42, high=0.8, rng=rng, label=name[0], asset=name[1], price=name[2],
                          hold=0.35)
                if t is not None:
                    self.loot.append(t)
                    break
        # what watches by itself
        halls = [r for r in s.usable() if (r["rect"][2] - r["rect"][0]) * (r["rect"][3] - r["rect"][1]) >= 40]
        watch = [g for g in goals if g in s.rooms] + [s.hall] * 3 + [r["id"] for r in halls] + [s.hall] * 12
        n = 0
        many = job.get("cameras", 0)
        chosen = not isinstance(many, int)
        if chosen:
            watch, many = [k for k in many if k in s.rooms], len(many)
        for room in watch:
            if n >= many:
                break
            x0, z0, x1, z1 = s.rooms[room]["rect"]
            near = (rng.uniform(x0, x1), rng.uniform(z0, z1)) if n else ((x0 + x1) / 2, z0)
            if math.hypot(near[0] - sx, near[1] - sz) < 11 and not chosen:
                near = (x0 + x1 - near[0], near[1])
            t = s.put("camera", room, 0.3, 0.3, deep=False, near=near, rng=rng, asset=("security/prop", "camera", 1),
                      y=1.72, turn=0.0, aware=0.0, off=0.0, sees=False, live=True, half=22.0, reach=8.5,
                      phase=rng.uniform(0, 6), sweep=42.0)
            if t is not None and (chosen or math.hypot(t.x - sx, t.z - sz) > 7):
                n += 1
            elif t is not None:
                s.things.remove(t)
                for k, q in enumerate(s.things):
                    q.id = k
        self._beams(job.get("beams", 0), goals)
        if s.of("camera") or s.of("beam"):
            desks = [r for r in s.usable() if r["kind"] in ("guard_office", "dock_office", "office", "storage_office",
                                                            "control_room", "gift_shop", "mail_room", "vestry")
                     and r["id"] not in goals]
            for r in desks + [r for r in rooms if r["id"] not in goals]:
                if s.put("console", r["id"], 1.6, 0.8, high=1.2, hold=2.0, rng=rng,
                         asset=("modern/furniture", "desk", 1)):
                    break
        self._cover()
        s.light_up()

    def _cover(self):
        """Waist-high things along the walls of a long hall, one side and then the other: somewhere to crouch."""
        s = self.site
        for r in s.usable(True):
            x0, z0, x1, z1 = r["rect"]
            long = max(x1 - x0, z1 - z0)
            if not s._way(r["id"]) and r["id"] != s.hall or long < 14:
                continue
            asset, name, w, d = COVER.get(s.kind, ("modern/furniture", "tv_unit", 1.6, 0.45))
            for k in range(int(long // 5)):
                at = (k + 0.7) * 5
                near = (x0 + at, (z0, z1)[k % 2]) if x1 - x0 >= z1 - z0 else ((x0, x1)[k % 2], z0 + at)
                spot = s.wall_spot(r["id"], w, d, self.rng, True, near)
                if spot and math.hypot(spot[0] - near[0], spot[1] - near[1]) < 2.5 and \
                        math.hypot(spot[0] - s.start[0], spot[1] - s.start[1]) > 2.5:
                    s.put("cover", r["id"], w, d, high=1.0, near=near, rng=self.rng, asset=(asset, name, k % 3 + 1))

    def _goal(self, want, room):
        """What a task is done at: a pedestal, a safe, a desk with a screen, or a case."""
        s, rng = self.site, self.rng
        kw = dict(hold=want["hold"], label=want["label"], what=want["what"], item=want.get("item"), task=True)
        if want["at"] == "pedestal":
            x0, z0, x1, z1 = s.rooms[room]["rect"]
            spots = []
            for _ in range(60):
                x, z = rng.uniform(x0 + 1.0, x1 - 1.0), rng.uniform(z0 + 1.0, z1 - 1.0)
                away = math.hypot(x - (x0 + x1) / 2, z - (z0 + z1) / 2)
                spots.append((away, x, z))
            for _, x, z in sorted(spots):
                t = s.stand(x, z, 0.3, "pedestal", asset=("security/prop", "pedestal", 1), **kw)
                if t is not None:
                    return t
            return None
        if want["at"] == "safe":
            return s.put("safe", room, 0.8, 0.65, high=1.0, asset=("security/prop", "safe", 1), rng=rng, **kw)
        return s.put("desk", room, 1.65, 0.8, high=1.2, asset=("modern/furniture", "desk", 2), rng=rng, **kw)

    def _beams(self, n, goals):
        """Light beams across doorways that aren't the only way."""
        s, rng = self.site, self.rng
        ways = [(d.x, d.z, d.along == "x", d.rooms) for d in s.doors if d.lock != "shut" and set(d.rooms) & set(goals)]
        ways += [(a[0], a[1], a[2], ()) for a in s.arches if len(a) == 3
                 and any(self._by(a, g) for g in goals)]
        rng.shuffle(ways)
        for x, z, flat, _ in ways:
            if n <= 0:
                break
            i, j = s.cell(x, z)
            for side in (-1, 1):                                # on the goal's side of it
                k = 0.45 * side
                a = (x - 0.75, z + k, x + 0.75, z + k) if flat else (x + k, z - 0.75, x + k, z + 0.75)
                mx, mz = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2
                i, j = s.cell(mx, mz)
                if s.room_of[j, i] in goals and s.main[j, i]:
                    s.add("beam", mx, mz, 0.0, int(s.room_of[j, i]), line=a, off=0.0, phase=rng.uniform(0, 4),
                          lit=True, cool=0.0)
                    n -= 1
                    break

    def _by(self, arch, room):
        x0, z0, x1, z1 = self.site.rooms[room]["rect"]
        return x0 - 0.1 <= arch[0] <= x1 + 0.1 and z0 - 0.1 <= arch[1] <= z1 + 0.1

    def _place_guards(self):
        s, rng = self.site, self.rng
        sx, sz = s.start
        self.guards = []
        rooms = [r for r in s.usable() if not s._way(r["id"]) or r["id"] == s.hall]
        goals = [g for g in self.goals if s.reached(g)]
        hall = s.rooms[s.hall]["rect"]
        wide = hall[2] - hall[0] >= hall[3] - hall[1]
        crew = list(self.job["guards"])
        rounds = list(self.job.get("rounds") or ())
        for n, kind in enumerate(crew):
            stops = []
            share = (n + 0.5) / len(crew)                       # everybody has their own stretch of the hall
            span = 0.36 + 0.3 / len(crew)
            for a in (share - span / 2, share + span / 2):
                a = min(0.95, max(0.05, a))
                x = hall[0] + (hall[2] - hall[0]) * (a if wide else 0.5)
                z = hall[1] + (hall[3] - hall[1]) * (0.5 if wide else a)
                x, z = s.nearest(x + rng.uniform(-0.6, 0.6), z + rng.uniform(-0.6, 0.6), s.main, 12.0)
                stops.append((x, z, rng.uniform(1.2, 2.6), None))

            def near(r, stops=stops):
                x, z = s.middle(r["id"])
                return min(math.hypot(x - q[0], z - q[1]) for q in stops) + rng.uniform(0, 5)
            for r in sorted(rooms, key=near)[:2 if kind != "clerk" else 3]:
                if r["id"] != s.hall:
                    stops.insert(rng.randint(1, len(stops)), (*s.middle(r["id"]), rng.uniform(2.0, 4.5), None))
            if n < len(goals) and kind != "dog":                # the first ones look in on what matters
                stops.insert(1, (*s.middle(goals[n]), rng.uniform(3.0, 5.0), None))
            clear = [q for q in stops if math.hypot(q[0] - sx, q[1] - sz) >= WAY_IN]
            if len(clear) > 1:                                  # nobody's round goes by the way in
                stops = clear
            start = max(range(len(stops)), key=lambda k: math.hypot(stops[k][0] - sx, stops[k][1] - sz))
            stops = stops[start:] + stops[:start]
            if n < len(rounds) and rounds[n]:                   # laid out by hand
                stops = [(*s.nearest(x, z, s.main, 12.0), 2.0, None) for x, z in rounds[n]]
            g = Guard(n, kind, stops, n)
            g.yaw = g.eyes = rng.uniform(0, 360)
            self.guards.append(g)
        for g in [g for g in self.guards if g.kind != "dog"][:s.cards]:
            g.card = True

    # -- for the game

    def _event(self, kind, **kw):
        self.events.append(dict(type=kind, **kw))

    def pop_events(self):
        got, self.events = self.events, []
        return got

    @property
    def ready(self):
        """Whether everything's done but getting out."""
        return all(t.done for t in self.tasks)

    @property
    def hidden(self):
        return self.you.place is not None

    def gait_speed(self, gait):
        return SPEED[gait] * (1.17 if "legs" in self.has and gait != "walk" else 1.0)

    def ways_out(self):
        return [d for d in self.site.doors if d.way_out]

    def knows(self, g):
        """Whether you can tell where a guard is: in sight, or near enough to hear."""
        y = self.you
        d = math.hypot(g.x - y.x, g.z - y.z)
        if d < (11.0 if "ears" in self.has else 0.0):
            return True
        return d < 26 and self.site.clear(y.x, y.z, g.x, g.z, self._solid)

    # -- keeping and going back

    def _mark(self):
        keep = {k: v for k, v in vars(self).items() if k not in ("site", "job", "level", "events", "marked", "first",
                                                                 "_solid", "tries")}
        s = self.site
        self.kept = self.t
        self.marked = copy.deepcopy((keep, s.things, s.doors, s.on), {id(PEOPLE): PEOPLE})

    def retry(self, start=False):
        """Back to the last quiet moment, or to the start."""
        if start:
            self.marked = self.first
        keep, things, doors, on = copy.deepcopy(self.marked)
        tries = self.tries + 1
        vars(self).update(keep)
        s = self.site
        s.things, s.doors, s.on, s.smoke = things, doors, on, []
        by = {t.id: t for t in things}                          # (one copy of each, whoever holds it)
        self.tasks, self.loot = [by[t.id] for t in self.tasks], [by[t.id] for t in self.loot]
        if self.you.place is not None:
            self.you.place = by[self.you.place.id]
        s.way_in = min(doors, key=lambda d: math.hypot(d.x - s.way_in.x, d.z - s.way_in.z))
        s.relight()
        self.tries, self.events = tries, []
        self._solid = s.solid()

    def to_dict(self):
        """The night as it is, to be gone on with: everybody's back on their round when it is. restore(d) on a Mission
        of the same job puts it back."""
        y, s = self.you, self.site
        num = {k: getattr(self, k) for k in ("t", "spotted", "slept", "alarms", "found", "tries", "cards")}
        return dict(num, kit=dict(self.kit), cams_off=self.cams_off, beams_off=self.beams_off,
                    you=[y.x, y.z, y.yaw], on=[[k, bool(v)] for k, v in s.on.items()],
                    friend=[self.friend.x, self.friend.z] if self.friend else None,
                    doors=[d.lock for d in s.doors],
                    things=[[t.done, t.on, getattr(t, "full", None)] for t in s.things],
                    guards=[dict(at=[g.x, g.z, g.yaw], leg=g.leg, asleep=min(g.asleep, 1e9), stowed=g.stowed,
                                 friend=g.friend, card=g.card, wary=g.wary) for g in self.guards])

    def restore(self, d):
        """Puts back what to_dict() kept. Whoever was hiding is standing beside where they hid."""
        y, s = self.you, self.site
        for k in ("t", "spotted", "slept", "alarms", "found", "tries", "cards", "cams_off", "beams_off"):
            setattr(self, k, d[k])
        self.kit = dict(d["kit"])
        for q, lock in zip(s.doors, d["doors"]):
            q.lock = lock
        for t, (done, on, full) in zip(s.things, d["things"]):
            t.done, t.on = done, on
            if t.kind == "locker":
                t.full = full
        s.on.update({k: v for k, v in d["on"]})
        for g, q in zip(self.guards, d["guards"]):
            (g.x, g.z, g.yaw), g.eyes = q["at"], q["at"][2]
            g.asleep, g.stowed, g.friend, g.card, g.wary = (q[k] for k in ("asleep", "stowed", "friend", "card",
                                                                           "wary"))
            g.leg, g.state, g.t = q["leg"] % len(g.route), "sleep" if g.asleep > 0 else "pause", 0.5
        (y.x, y.z), y.yaw = s.nearest(*d["you"][:2], s.main), d["you"][2]
        if d["friend"]:
            self.friend, self.trail = You(*d["friend"]), [(y.x, y.z)]
        s.relight()
        self._solid = s.solid()
        self._mark()
        return self

    # -- a step

    def step(self, dt, move=(0.0, 0.0), gait="sneak", use=False):
        self.left = min(self.left + dt, 0.2)
        while self.left >= TICK and not self.over:
            self.left -= TICK
            self._tick(TICK, move, gait, use)

    def _tick(self, dt, move, gait, use):
        self.t += dt
        s = self.site
        self._doors(dt)
        s.smoke = [(q["x"], q["z"], 2.3 * min(1.0, q["age"] * 3)) for q in self.toys if q["kind"] == "smoke"]
        self._solid = s.solid()
        self._you(dt, move, gait, use)
        if self.over:
            return
        self._toys(dt)
        self._watchers(dt)
        for g in self.guards:
            self._guard(g, dt)
            if self.over:
                return
        self._friend(dt)
        self.alarm = max(0.0, self.alarm - dt)
        hot = any(g.up and g.state in ("chase", "tell") for g in self.guards)
        warm = max([g.aware for g in self.guards if g.up] + [0.0])
        want = 1.0 if hot else 0.65 if self.alarm > 0 else 0.55 * warm
        self.tense += (want - self.tense) * min(1.0, dt * (3 if want > self.tense else 0.5))

    # doors

    def _doors(self, dt):
        for d in self.site.doors:
            was = d.open
            d.hold -= dt
            if d.hold <= 0 and d.open > 0 and any(max(d.gap(q.x, q.z)) < 0.75 for q in self._everybody()):
                d.hold = 0.1                                    # (somebody's in the way)
            d.open = min(1.0, d.open + dt * 4) if d.hold > 0 else max(0.0, d.open - dt * 2.5)
            if was == 0 and d.open > 0:
                self._event("door", x=d.x, z=d.z, open=True, door=d)
            elif was > 0 and d.open == 0:
                self._event("door", x=d.x, z=d.z, open=False, door=d)

    def _everybody(self):
        return [self.you] + self.guards + ([self.friend] if self.friend else [])

    def _open(self, d, seconds=1.0):
        d.hold = max(d.hold, seconds)

    # you

    def _bars(self, x, z):
        """Whether you can't stand there."""
        s = self.site
        i, j = s.cell(x, z)
        if not s.free[j, i]:
            return True
        for d in s.doors:
            if d.shut:
                off, along = d.gap(x, z)
                if off < 0.42 and along < 0.9:
                    return True
        return False

    def _you(self, dt, move, gait, use):
        y, s = self.you, self.site
        i, j = s.cell(y.x, y.z)
        y.light = float(s.light[j, i])
        for d in s.doors:                                       # (nobody's ever stuck in a door)
            if d.shut and max(d.gap(y.x, y.z)) < 0.5 and d.open > 0:
                d.open, d.hold = 1.0, 0.6
        fresh = use and not self.want_use
        self.want_use = use
        if y.place is not None:
            self._in_place(dt, move, fresh)
            return
        mx, mz = move
        n = math.hypot(mx, mz)
        busy = self._busy(dt, use, fresh)
        if y.drag is not None and gait == "run":
            gait = "walk"
        y.gait = gait
        y.moving = n > 0.12 and not busy
        if not y.moving:
            return
        k = min(1.0, n)
        speed = self.gait_speed(gait) * (0.55 if y.drag is not None else 1.0) * max(0.35, k)
        y.yaw = _face(y.yaw, math.degrees(math.atan2(mx, mz)), 900 * dt)
        dx, dz = mx / n * speed * dt, mz / n * speed * dt
        was = y.x, y.z
        for tx, tz in ((y.x + dx, y.z + dz), (y.x + dx, y.z), (y.x, y.z + dz)):
            if (tx, tz) != was and not self._bars(tx, tz):
                y.x, y.z = tx, tz
                break
        else:
            self._slide(mx / n, mz / n, speed * dt)
        went = math.hypot(y.x - was[0], y.z - was[1])
        if went < 1e-4:
            y.moving = False
        if went < speed * dt * 0.6:
            self._push(mx / n, mz / n)
        y.stride += went
        if y.stride > STRIDE[gait]:
            y.stride = 0.0
            loud = LOUD[gait] * (0.5 if "shoes" in self.has else 1.0) * (1.0 if y.drag is None else 1.3)
            self._event("step", x=y.x, z=y.z, gait=gait, loud=loud)
            if loud > 0:
                self.noise(y.x, y.z, loud, "step")
        if y.drag is not None:
            g = y.drag
            a = math.radians(y.yaw)
            tx, tz = y.x - math.sin(a) * 0.95, y.z - math.cos(a) * 0.95
            if not s.free[s.cell(tx, tz)[::-1]]:
                tx, tz = was
            g.x += (tx - g.x) * min(1.0, dt * 6)
            g.z += (tz - g.z) * min(1.0, dt * 6)
            g.yaw = bearing(g.x, g.z, y.x, y.z)
        self._pick_up()
        if self.ready:
            for d in s.doors:
                if d.way_out and d.gap(y.x, y.z)[0] < 0.95 and d.gap(y.x, y.z)[1] < 0.8:
                    if self.friend and math.hypot(self.friend.x - y.x, self.friend.z - y.z) > 5:
                        self._event("wait")
                        break
                    self._open(d)
                    self._finish(True, "Out, and nobody the wiser." if not self.spotted else "Out by a whisker.")
                    return

    def _slide(self, ux, uz, step):
        """Round a corner you've caught on: a step to one side, if that helps."""
        y = self.you
        for a in (0.6, -0.6, 1.1, -1.1):
            c, q = math.cos(a), math.sin(a)
            tx, tz = y.x + (ux * c - uz * q) * step, y.z + (ux * q + uz * c) * step
            if not self._bars(tx, tz):
                ox, oz = y.x + ux * 0.4 + (ux * c - uz * q) * 0.3, y.z + uz * 0.4 + (ux * q + uz * c) * 0.3
                if not self._bars(ox, oz):
                    y.x, y.z = tx, tz
                    return

    def _push(self, ux, uz):
        """A door opens when you walk into it."""
        y = self.you
        for d in self.site.doors:
            off, along = d.gap(y.x, y.z)
            if off > 0.85 or along > 0.62 or d.open > 0:
                continue
            into = (d.z - y.z) * uz if d.along == "x" else (d.x - y.x) * ux
            if into <= 0:
                continue
            if d.lock is None:
                self._open(d, 1.1)
            elif self.lets(d):
                self._open(d, 1.1)
                self._event("card", door=d, x=d.x, z=d.z)
            elif self.t - getattr(d, "tried", -9) > 2.5:
                d.tried = self.t
                self._event("locked", door=d, x=d.x, z=d.z, lock=d.lock)

    def lets(self, d):
        """Whether a door opens for you: it isn't locked, or you've a card for it, or it's the way out of there."""
        y, s = self.you, self.site
        i, j = s.cell(y.x, y.z)
        return d.lock is None or d.lock == "card" and (self.cards > 0 or int(s.room_of[j, i]) == d.inner)

    def _pick_up(self):
        y = self.you
        for g in self.guards:
            if g.card and not g.up and math.hypot(g.x - y.x, g.z - y.z) < 1.1:
                g.card = False
                self.cards += 1
                self._event("gotcard", x=g.x, z=g.z)

    def behind(self, g):
        """Whether you're at a guard's back, near enough to reach."""
        y = self.you
        d = math.hypot(g.x - y.x, g.z - y.z)
        if d > 1.15 or not g.up or g.state in ("chase", "fuss") or g.kind == "dog":
            return False
        return abs(wrap(bearing(g.x, g.z, y.x, y.z) - g.yaw)) > 100 and self.site.clear(y.x, y.z, g.x, g.z, self._solid)

    def pocket(self, g):
        return g.card and self.behind(g)

    def target(self):
        """What "use" does here: (what, thing, words, seconds to hold it), or None."""
        y, s = self.you, self.site
        if y.place is not None:
            return ("leave", y.place, "Climb out" if y.place.kind == "locker" else "Out of the vent", 0.0)
        quick = 0.5 if "fingers" in self.has else 1.0
        if y.drag is not None:
            for t in s.of("locker"):
                if t.full is None and math.hypot(t.ax - y.x, t.az - y.z) < 1.0:
                    return ("stow", t, "Tuck them away in there", 0.6)
            return ("drop", y.drag, "Put them down", 0.0)
        for g in self.guards:
            if self.behind(g) and not (g.spec.get("tough") and g.aware >= NOTICE):
                return ("sleep", g, "Drowse powder", 0.55)
        best = None

        def offer(d, *what):
            nonlocal best
            if best is None or d < best[0]:
                best = (d, what)
        for t in s.things:
            if t.kind in ("camera", "beam"):
                continue
            d = math.hypot(t.ax - y.x, t.az - y.z)
            if d > (1.0 if t.kind != "friend" else 1.6) or not self.site.clear(y.x, y.z, t.ax, t.az, self._solid):
                continue
            if t.kind == "friend":
                if not t.done:
                    offer(d - 1, "task", t, f"Let {t.label} know you're here", t.hold)
            elif getattr(t, "task", False):
                if not t.done:
                    offer(d - 1, "task", t, t.what, t.hold * quick)
            elif t.kind == "loot":
                if not t.done:
                    offer(d - 0.5, "loot", t, f"Take {t.label}", t.hold)
            elif t.kind == "switch":
                offer(d + 0.3, "switch", t, "Lights off" if s.on.get(t.room) else "Lights on", 0.0)
            elif t.kind == "fuse":
                offer(d, "fuse", t, "Pull the lever" if t.on else "Put the power back", t.hold)
            elif t.kind == "console":
                if t.on:
                    offer(d, "console", t, "Switch the cameras off", t.hold * quick)
            elif t.kind == "vent":
                offer(d, "vent", t, "Into the vent", t.hold)
            elif t.kind == "locker":
                if t.full is None:
                    offer(d, "hide", t, "Hide in here", 0.25)
        for d in s.doors:
            off, along = d.gap(y.x, y.z)
            if d.lock == "key" and d.shut and off < 1.0 and along < 0.8:
                offer(off - 0.4, "pick", d, "Pick the lock", 2.6 * quick)
        for g in self.guards:
            if not g.up and not g.stowed and g.kind != "dog":
                d = math.hypot(g.x - y.x, g.z - y.z)
                if d < 1.3:
                    offer(d + 0.2, "drag", g, "Drag them off", 0.2)
        return best and best[1]

    def _busy(self, dt, use, fresh):
        """Goes on with what's being held down; True while it is."""
        y = self.you
        if y.busy is None:
            if not fresh:
                return False
            got = self.target()
            if got is None:
                self._event("nothing")
                return False
            y.busy = [got[0], got[1], 0.0, got[3]]
            if isinstance(got[1], Thing) and got[0] == "task":
                y.busy[2] = got[1].got
        what, thing, t, need = y.busy
        now = self.target()
        if not use or now is None or now[0] != what or now[1] is not thing:
            if need > 0:
                self._event("letgo")
            y.busy = None
            return False
        t += dt
        y.busy[2] = t
        if what == "task":
            thing.got = t
        if hasattr(thing, "x") and what not in ("drop", "leave"):
            y.yaw = _face(y.yaw, bearing(y.x, y.z, thing.x, thing.z), 600 * dt)
        if what in ("task", "pick") and int(t * 1.6) != int((t - dt) * 1.6):
            self._event("fiddle", what=what, x=y.x, z=y.z)
            self.noise(y.x, y.z, 1.8, "fiddle")
        if t >= need:
            y.busy = None
            self._do(what, thing)
        return True

    def _do(self, what, t):
        y, s = self.you, self.site
        if what == "sleep":
            self._sleep(t)
            if t.card:
                t.card = False
                self.cards += 1
                self._event("gotcard", x=t.x, z=t.z)
        elif what == "drag":
            y.drag, t.dragged = t, True
            self._event("drag", guard=t)
        elif what == "drop":
            t.dragged, y.drag = False, None
            self._event("drop", guard=t)
        elif what == "stow":
            g = y.drag
            g.dragged, g.stowed, y.drag, t.full = False, True, None, g.id
            g.x, g.z = t.x, t.z
            self._event("stow", guard=g, thing=t, x=t.x, z=t.z)
        elif what == "task":
            t.done = True
            self._event("task", thing=t, x=t.x, z=t.z, left=sum(not q.done for q in self.tasks))
            if t.kind == "friend":
                self.friend = You(t.x, t.z)
                self.trail = [(y.x, y.z)]
            if not any(g.up and (g.aware > 0.15 or not g.calm) for g in self.guards):
                self._mark()
        elif what == "loot":
            t.done = True
            self.found += 1
            self._event("loot", thing=t, x=t.x, z=t.z)
        elif what == "switch":
            s.on[t.room] = not s.on.get(t.room)
            s.relight()
            self._event("switch", thing=t, x=t.x, z=t.z, on=s.on[t.room])
            self.noise(t.x, t.z, 1.5, "click")
            self._dark(t.room, t)
        elif what == "fuse":
            t.on = not t.on
            s.on[s.hall] = t.on
            self.beams_off = not t.on
            s.relight()
            self._event("fuse", thing=t, x=t.x, z=t.z, on=t.on)
            self.noise(t.x, t.z, 3.0, "click")
            if not t.on:
                self._dark(s.hall, t)
        elif what == "console":
            t.on, self.cams_off = False, True
            self._event("console", thing=t, x=t.x, z=t.z)
        elif what == "pick":
            t.lock = None
            self._open(t, 1.2)
            self._event("picked", door=t, x=t.x, z=t.z)
        elif what in ("hide", "vent"):
            y.place, y.moving, y.crawl = t, False, 0.0
            y.x, y.z = t.x, t.z
            t.watched = any(g.up and g.sees and g.state in ("chase", "tell") for g in self.guards)
            self._event("hide" if what == "hide" else "vent", thing=t, x=t.x, z=t.z)

    def _dark(self, room, thing):
        """Somebody who sees a light go on or off goes to put it right."""
        s = self.site
        if s.on.get(room):
            return
        there = []
        for g in self.guards:
            if not g.calm or g.kind == "dog":
                continue
            i, j = s.cell(g.x, g.z)
            if s.room_of[j, i] == room or math.hypot(g.x - thing.x, g.z - thing.z) < 6:
                there.append((math.hypot(g.x - thing.x, g.z - thing.z), g.id, g))
        if there:
            g = min(there)[2]
            self._go_look(g, thing.ax, thing.az, "dark")
            g.fix = thing.id

    def _in_place(self, dt, move, fresh):
        """In a locker, or crawling along a vent."""
        y, s = self.you, self.site
        t = y.place
        if t.kind == "locker":
            if fresh or math.hypot(*move) > 0.75 and self.t - getattr(y, "inside", self.t) > 0.5:
                self._climb_out(t)
            y.inside = getattr(y, "inside", None) or self.t
            return
        o = s.things[t.other]
        far = math.hypot(o.x - t.x, o.z - t.z)
        ux, uz = (o.x - t.x) / max(far, 1e-6), (o.z - t.z) / max(far, 1e-6)
        if y.crawl < far:                                       # along to the other end
            y.crawl += dt * 2.4
            k = min(y.crawl, far)
            y.x, y.z, y.yaw = t.x + ux * k, t.z + uz * k, bearing(0, 0, ux, uz)
            if y.crawl >= far:                                  # and wait there, looking out
                y.place, y.crawl, o.watched = o, 1e9, False
                y.yaw = o.yaw
                self._event("peek", thing=o, x=o.x, z=o.z)
            return
        push = (ux * move[0] + uz * move[1]) if math.hypot(*move) > 0.5 else 0.0
        if fresh and push > 0.5:                                # back the way you came
            y.crawl = 0.0
        elif fresh or math.hypot(*move) > 0.75:
            self._climb_out(t)

    def _climb_out(self, t):
        y = self.you
        y.place, y.busy, y.inside = None, None, None
        y.x, y.z = self.site.nearest(t.ax, t.az, self.site.main)
        y.yaw = t.yaw
        self._event("out", thing=t, x=y.x, z=y.z)

    def _finish(self, won, reason):
        self.over, self.won, self.reason = True, won, reason
        self._event("won" if won else "lost", reason=reason)

    # gadgets

    def lands(self, name, to):
        """Where a gadget thrown toward a point would come down: within its reach, this side of the first wall."""
        y, s = self.you, self.site
        d = math.hypot(to[0] - y.x, to[1] - y.z)
        if d < 1e-6:
            return y.x, y.z
        ux, uz, far, t = (to[0] - y.x) / d, (to[1] - y.z) / d, min(d, GADGETS[name]["reach"]), 0.0
        while t < far:
            i, j = s.cell(y.x + ux * (t + 0.2), y.z + uz * (t + 0.2))
            if self._solid[j, i]:
                break
            t = min(t + 0.15, far)
        return y.x + ux * t, y.z + uz * t

    def throw(self, name, to):
        """Uses a gadget toward a point. Returns whether anything came of it."""
        y, s = self.you, self.site
        if self.kit.get(name, 0) <= 0 or self.over or y.place is not None:
            return False
        spec = GADGETS[name]
        dx, dz = to[0] - y.x, to[1] - y.z
        d = math.hypot(dx, dz)
        if d < 0.3:
            dx, dz, d = math.sin(math.radians(y.yaw)), math.cos(math.radians(y.yaw)), 1.0
            to = (y.x + dx * 4, y.z + dz * 4)
            d = 4.0
        ux, uz = dx / max(d, 1e-6), dz / max(d, 1e-6)
        if name == "dart":
            best = None
            for g in self.guards:
                gd = math.hypot(g.x - y.x, g.z - y.z)
                off = abs(wrap(bearing(y.x, y.z, g.x, g.z) - bearing(0, 0, dx, dz)))
                near = math.hypot(g.x - to[0], g.z - to[1])
                if not g.up or gd > spec["reach"] or (off > 14 and near > 1.2):
                    continue
                if not s.clear(y.x, y.z, g.x, g.z, self._solid) or g.spec.get("tough") and g.aware >= NOTICE:
                    continue
                if best is None or (near, gd) < best[:2]:
                    best = (near, gd, g)
            if best is None:
                self._event("nothing")
                return False
            self.kit[name] -= 1
            y.yaw = bearing(y.x, y.z, best[2].x, best[2].z)
            self._event("dart", x=y.x, z=y.z, guard=best[2])
            self._sleep(best[2], 0.7)
            return True
        x, z = self.lands(name, to)
        t = math.hypot(x - y.x, z - y.z)
        self.kit[name] -= 1
        y.yaw = bearing(0, 0, ux, uz)
        life = {"coin": 1.4, "mouse": 7.0, "smoke": 9.0, "jammer": 16.0, "biscuit": 60.0}[name]
        toy = dict(kind=name, x0=y.x, z0=y.z, x=x, z=z, age=0.0, fly=0.15 + t * 0.055, life=life, yaw=y.yaw)
        if name == "mouse":
            toy.update(x=y.x + ux * 0.5, z=y.z + uz * 0.5, fly=0.0, squeak=0.0)
        self.toys.append(toy)
        self._event("throw", gadget=name, x=y.x, z=y.z, to=(x, z))
        return True

    def _toys(self, dt):
        s = self.site
        for q in self.toys:
            if q["fly"] > 0:
                q["fly"] -= dt
                if q["fly"] <= 0:
                    self._event("land", gadget=q["kind"], x=q["x"], z=q["z"])
                    if q["kind"] == "coin":
                        self.noise(q["x"], q["z"], 9.0, "coin")
                    elif q["kind"] == "smoke":
                        self.noise(q["x"], q["z"], 4.0, "coin")
                else:
                    continue
            q["age"] += dt
            if q["kind"] == "mouse":
                a = math.radians(q["yaw"])
                x, z = q["x"] + math.sin(a) * dt * 2.2, q["z"] + math.cos(a) * dt * 2.2
                if self._bars(x, z):
                    for turn in (50, -50, 100, -100, 160):      # it turns when it bumps into something
                        a = math.radians(q["yaw"] + turn)
                        if not self._bars(q["x"] + math.sin(a) * 0.5, q["z"] + math.cos(a) * 0.5):
                            q["yaw"] += turn
                            break
                else:
                    q["x"], q["z"] = x, z
                q["squeak"] -= dt
                if q["squeak"] <= 0:
                    q["squeak"] = 0.9
                    self._event("squeak", x=q["x"], z=q["z"])
                    self.noise(q["x"], q["z"], 8.0, "coin")
            elif q["kind"] == "jammer":
                for t in s.things:
                    if t.kind in ("camera", "beam") and math.hypot(t.x - q["x"], t.z - q["z"]) < 7:
                        t.off = max(t.off, 0.3)
            elif q["kind"] == "biscuit":
                for g in self.guards:
                    if g.kind == "dog" and g.up and not g.friend and math.hypot(g.x - q["x"], g.z - q["z"]) < 9 \
                            and g.state != "eat" and s.clear(g.x, g.z, q["x"], q["z"], self._solid):
                        g.state, g.t, g.aware = "eat", 9.0, 0.0
                        self._walk_to(g, q["x"], q["z"])
                        q["dog"] = g.id
                        self._event("sniff", guard=g, x=g.x, z=g.z)
        self.toys = [q for q in self.toys if q["age"] < q["life"]]

    def _sleep(self, g, k=1.0):
        g.asleep = self.level["sleep"] * k * (2.0 if "powder" in self.has else 1.0)
        g.state, g.aware, g.path, g.sees, g.speed = "sleep", 0.0, [], False, 0.0
        g.found = False
        self.slept += 1
        self._event("asleep", guard=g, x=g.x, z=g.z)

    # sound

    def noise(self, x, z, reach, why):
        """A sound. Whoever hears it thinks about it; a step or a coin brings them over."""
        s = self.site
        if not any(g.up and math.hypot(g.x - x, g.z - z) < reach * g.spec["hears"] for g in self.guards):
            return
        field = s.spread(x, z, reach * 1.8)
        for g in self.guards:
            if not g.up or g.friend and why != "shout":
                continue
            d = s.hears(field, g.x, g.z)
            if d > reach * g.spec["hears"]:
                continue
            if why == "shout":
                if g.state not in ("chase", "tell") and not g.spec.get("timid"):
                    self._search(g, x, z)
            elif g.state in ("chase", "tell", "eat"):
                continue
            elif why == "click":
                g.look = 1.2
                g.why_yaw = bearing(g.x, g.z, x, z)
            else:
                near = 1.0 - d / (reach * g.spec["hears"])
                g.aware = min(0.92, max(g.aware, NOTICE * 0.8) + (0.1 + 0.25 * near) * (0.3 if why == "coin" else 1.0))
                if g.aware >= NOTICE or why == "coin":
                    self._go_look(g, x, z, "heard")

    # what watches by itself

    def _watchers(self, dt):
        y, s = self.you, self.site
        for t in s.things:
            if t.kind == "camera":
                t.off = max(0.0, t.off - dt)
                t.sees = False
                live = not self.cams_off and t.off <= 0
                t.live = live
                if not live:
                    t.aware = max(0.0, t.aware - dt)
                    continue
                if t.aware < 0.15:
                    t.turn = t.sweep * math.sin(self.t * 0.55 + t.phase)
                got = 0.0
                for who in self._yours():
                    got = max(got, self._strength(t.x, t.z, t.yaw + t.turn, t.half, t.reach, who, s.light))
                if got > 0:
                    t.sees = True
                    t.aware = min(1.0, t.aware + got * dt * 1.5 * self.level["notice"])
                    if t.aware >= 1.0:
                        t.aware = 0.0
                        self.spotted += 1
                        self._event("camera", thing=t, x=t.x, z=t.z)
                        self._raise(y.x, y.z)
                        t.off = 6.0
                else:
                    t.aware = max(0.0, t.aware - dt * 0.35)
            elif t.kind == "beam":
                t.off, t.cool = max(0.0, t.off - dt), max(0.0, t.cool - dt)
                t.lit = not self.beams_off and t.off <= 0 and (self.t + t.phase) % 5.2 < 3.4
                if t.lit and t.cool <= 0 and y.place is None:
                    x0, z0, x1, z1 = t.line
                    for who in self._yours():
                        off = abs(who.z - z0) if abs(x1 - x0) > abs(z1 - z0) else abs(who.x - x0)
                        if off < 0.2 and min(x0, x1) - 0.1 < who.x < max(x0, x1) + 0.1 + (0 if x1 - x0 else 0.2) \
                                and min(z0, z1) - 0.2 < who.z < max(z0, z1) + 0.2:
                            t.cool = 4.0
                            self._event("beam", thing=t, x=t.x, z=t.z)
                            self._raise(t.x, t.z)
                            break

    def _yours(self):
        return [self.you] + ([self.friend] if self.friend else [])

    def _raise(self, x, z, count=3):
        """The alarm: whoever's nearest comes running."""
        if self.alarm <= 0:
            self.alarms += 1
            self._event("alarm", x=x, z=z)
        self.alarm = 14.0
        near = sorted((g for g in self.guards if g.up and g.state not in ("chase", "tell") and not g.friend
                       and not g.spec.get("timid")), key=lambda g: math.hypot(g.x - x, g.z - z))
        for g in near[:count]:
            self._search(g, x, z)

    # sight

    def _strength(self, x, z, yaw, half, reach, who, light, close=0.0):
        """How plainly somebody at (x, z) looking along yaw sees one of you: 0 not at all, 1 as plain as can be."""
        if getattr(who, "place", None) is not None:
            return 0.0
        d = math.hypot(who.x - x, who.z - z)
        low = who.gait == "sneak"
        if d < close and (not low or who.moving):
            return 0.55 if self.site.clear(x, z, who.x, who.z, self._solid) else 0.0
        if d > reach:
            return 0.0
        off = abs(wrap(bearing(x, z, who.x, who.z) - yaw))
        side = 1.0 if off <= half else 0.35 if off <= half + 26 and d < reach * 0.5 else 0.0
        if side == 0.0 or any(math.hypot(x - q[0], z - q[1]) < q[2] for q in self.site.smoke):
            return 0.0
        if not self.site.clear(x, z, who.x, who.z, self._solid, low):
            return 0.0
        i, j = self.site.cell(who.x, who.z)
        lit = float(light[j, i])
        dark = 0.16 if "coat" in self.has else 0.28
        k = (1.0 - 0.75 * d / reach) * (dark + (1 - dark) * lit)
        k *= 0.62 if low else 1.0 if who.gait == "walk" else 1.25
        if d > reach * (0.45 + 0.55 * lit):                     # in the dark they don't see so far
            k *= 0.15
        if not who.moving:
            k *= 0.7
        return k * side * (0.8 if "coat" in self.has else 1.0)

    # guards

    def _walk_to(self, g, x, z):
        g.goal = (x, z)
        bar = [d for d in self.site.doors if d.lock == "shut"]
        g.path = self.site.path(g.x, g.z, x, z, bar=bar) or []
        g.plan = 0.6

    def _go_look(self, g, x, z, why):
        if g.state == "look" and g.why == why and g.goal and math.hypot(g.goal[0] - x, g.goal[1] - z) < 1.0:
            return
        if g.state != "look":
            self._event("huh", guard=g, x=g.x, z=g.z, why=why)
            g.t = 0.7                                           # they stop and stare first
        else:
            g.t = min(g.t, 0.2)
        g.state, g.why, g.fix, g.look = "look", why, None, 0.0
        gx, gz = self.site.nearest(x, z, self.site.main)
        self._walk_to(g, gx, gz)
        g.stare = bearing(g.x, g.z, x, z)

    def _search(self, g, x, z):
        s, rng = self.site, self.rng
        if g.state != "search":
            self._event("search", guard=g, x=g.x, z=g.z)
        g.state, g.t, g.wary, g.lost = "search", 20.0, True, 0.0
        g.aware = max(g.aware, 0.5)
        spots = [s.nearest(x, z, s.main)]
        i, j = s.cell(*spots[0])
        room = s.room_of[j, i]
        for k in range(12):
            a, r = rng.uniform(0, math.tau), rng.uniform(2.0, 6.0)
            q = s.nearest(x + math.sin(a) * r, z + math.cos(a) * r, s.main)
            i, j = s.cell(*q)
            if (k > 5 or s.room_of[j, i] == room or s.room_of[j, i] == s.hall) and len(spots) < 5 \
                    and all(math.hypot(q[0] - o[0], q[1] - o[1]) > 1.6 for o in spots):
                spots.append(q)
        g.spots = spots[1:]
        self._walk_to(g, *spots[0])

    def _go(self, g, dt, speed):
        """A step along the path. Returns whether they've got there."""
        while g.path and math.hypot(g.path[0][0] - g.x, g.path[0][1] - g.z) < 0.18:
            g.path.pop(0)
        if not g.path:
            g.speed = 0.0
            return True
        tx, tz = g.path[0]
        want = bearing(g.x, g.z, tx, tz)
        g.yaw = _face(g.yaw, want, dt * (420 if speed > 2 else 230))
        turn = abs(wrap(want - g.yaw))
        step = speed * dt * (1.0 if turn < 40 else 0.25)
        d = math.hypot(tx - g.x, tz - g.z)
        ux, uz = (tx - g.x) / d, (tz - g.z) / d
        if any(math.hypot(g.x - q[0], g.z - q[1]) < q[2] + 0.3 for q in self.site.smoke):
            step *= 0.3                                         # (coughing, and feeling their way)
        step = min(step, d)
        for q in self.site.doors:                               # doors open for them, with their keys
            off, along = q.gap(g.x, g.z)
            if off < 1.05 and along < 0.75 and q.lock != "shut":
                into = (q.z - g.z) * uz if q.along == "x" else (q.x - g.x) * ux
                if into > 0.05 or off < 0.4:
                    self._open(q, 0.8)
                    if q.shut and off < 0.55:
                        g.speed = 0.0
                        return False
        g.x, g.z = g.x + ux * step, g.z + uz * step
        g.speed = step / dt
        g.moved += step
        if g.moved > 0.8:
            g.moved = 0.0
            self._event("tread", guard=g, x=g.x, z=g.z)
        return False

    def _guard(self, g, dt):
        y, s, spec, lv = self.you, self.site, g.spec, self.level
        if g.asleep > 0:
            g.asleep -= dt * (0.0 if g.stowed or g.dragged else 1.0)
            if g.asleep <= 0:
                g.state, g.t, g.wary = "pause", 1.0, True
                self._event("woke", guard=g, x=g.x, z=g.z)
                self._search(g, g.x, g.z)
            return
        if g.state == "eat":
            if self._go(g, dt, 2.4):
                g.t -= dt
                if g.t <= 0:
                    g.state, g.friend = "fuss", True
                    self.toys = [q for q in self.toys if q.get("dog") != g.id]
                    self._event("friend", guard=g, x=g.x, z=g.z)
            g.eyes, g.sees = g.yaw, False
            return
        if g.friend:                                            # trots after you, and wags
            g.sees, g.aware, g.state = False, 0.0, "fuss"
            if math.hypot(g.x - y.x, g.z - y.z) > 2.2 and y.place is None:
                g.plan -= dt
                if g.plan <= 0:
                    self._walk_to(g, y.x, y.z)
                self._go(g, dt, 2.4)
            else:
                g.speed = 0.0
                g.yaw = _face(g.yaw, bearing(g.x, g.z, y.x, y.z), 200 * dt)
            g.eyes = g.yaw
            return
        # what they see
        reach = spec["reach"] * lv["sight"] * (1.15 if g.wary else 1.0)
        got, who = 0.0, y
        for q in self._yours():
            k = self._strength(g.x, g.z, g.eyes, spec["half"], reach, q, s.light, 1.1)
            if k > got:
                got, who = k, q
        if g.kind == "dog" and y.place is None:                 # a dog has a nose
            d = math.hypot(y.x - g.x, y.z - g.z)
            if d < 3.0 * lv["nose"] and s.clear(g.x, g.z, y.x, y.z, self._solid):
                got = max(got, 0.35)
        g.sees = got > 0
        if g.sees:
            g.seen, g.since = (who.x, who.z), 0.0
            was = g.aware
            g.aware = min(1.0, g.aware + got * dt * 1.7 * lv["notice"] * (1.3 if g.wary else 1.0))
            if g.state != "chase" and g.state != "tell" and g.aware >= 1.0:
                self._spot(g)
            elif was < NOTICE <= g.aware and g.state in ("walk", "pause"):
                self._go_look(g, who.x, who.z, "saw")
            elif g.state == "look" and g.aware > 0.55 and g.why != "saw":
                self._go_look(g, who.x, who.z, "saw")
        else:
            g.since += dt
            if g.since > 1.0 and g.state != "chase":
                g.aware = max(0.0, g.aware - dt * (0.05 if g.state in ("search", "look") else 0.14))
        self._find(g)
        getattr(self, "_g_" + g.state)(g, dt)
        if g.state == "chase" and not self.over:
            self._grab(g)

    def _spot(self, g):
        self._event("spotted", guard=g, x=g.x, z=g.z)
        self.spotted += 1
        g.wary, g.plan, g.lost = True, 0.0, 0.0
        if g.spec.get("timid"):
            g.state, g.t = "tell", 12.0
            near = [q for q in self.guards if q.up and q is not g and not q.spec.get("timid") and q.kind != "dog"]
            if near:
                q = min(near, key=lambda q: math.hypot(q.x - g.x, q.z - g.z))
                g.mate = q.id
            else:
                g.mate = None
            return
        g.state, g.t = "chase", 0.7                             # (a shout, and then they run)
        self.noise(g.x, g.z, 14.0 if g.kind == "dog" else 10.0, "shout")

    def _find(self, g):
        """Somebody asleep on the floor is shaken awake."""
        if g.kind == "dog" or g.state in ("chase", "tell"):
            return
        for q in self.guards:
            if q.up or q.stowed or q.dragged or getattr(q, "found", False):
                continue
            d = math.hypot(q.x - g.x, q.z - g.z)
            if d > g.spec["reach"] * 0.8 or abs(wrap(bearing(g.x, g.z, q.x, q.z) - g.eyes)) > g.spec["half"]:
                continue
            i, j = self.site.cell(q.x, q.z)
            if d > 1.5 + 7.0 * float(self.site.light[j, i]) or \
                    not self.site.clear(g.x, g.z, q.x, q.z, self._solid, True):
                continue
            q.found = True
            q.asleep = min(q.asleep, d / 1.9 + 2.5)
            self._event("found", guard=g, other=q, x=g.x, z=g.z)
            self._raise(q.x, q.z, 2)
            self._search(g, q.x, q.z)
            return

    def _grab(self, g):
        y = self.you
        for q in self._yours():
            d = math.hypot(g.x - q.x, g.z - q.z)
            if q is y and y.place is not None:
                if d < 1.3 and getattr(y.place, "watched", False) and y.crawl < 1.5:
                    self._climb_out(y.place)
                    d = 0.5
                else:
                    continue
            if d < 0.75 and g.sees | (d < 0.5):
                if self.kit.get("smoke", 0) > 0:
                    self.kit["smoke"] -= 1
                    self.toys.append(dict(kind="smoke", x0=y.x, z0=y.z, x=y.x, z=y.z, age=0.0, fly=0.0, life=6.0,
                                          yaw=0.0))
                    self._event("slip", x=y.x, z=y.z, guard=g)
                    for o in self.guards:
                        if o.up and math.hypot(o.x - y.x, o.z - y.z) < 3.5:
                            o.state, o.t, o.aware, o.path = "daze", 3.4, 0.5, []
                    return
                if g.kind == "dog":                             # a dog only holds on until somebody comes
                    if self.t - getattr(g, "woof", -9) > 1.5:
                        g.woof = self.t
                        self._event("bark", guard=g, x=g.x, z=g.z)
                        self.noise(g.x, g.z, 15.0, "shout")
                    continue
                y.busy = None
                self._event("caught", guard=g, x=y.x, z=y.z)
                self._finish(False, "Caught red-handed." if q is y else "They caught your friend.")
                return

    # what they do

    def _g_walk(self, g, dt):
        if g.look > 0:                                          # a click, or a light: a glance that way
            g.look -= dt
            g.speed = 0.0
            g.yaw = _face(g.yaw, getattr(g, "why_yaw", g.yaw), 200 * dt)
            g.eyes = g.yaw
            return
        if self._go(g, dt, g.spec["walk"] * (1.15 if g.wary else 1.0)):
            stop = g.route[g.leg % len(g.route)]
            g.state, g.t = "pause", stop[2]
        g.eyes = g.yaw + 16 * math.sin(self.t * 1.1 + g.phase)

    def _g_pause(self, g, dt):
        g.speed = 0.0
        g.t -= dt
        g.eyes = g.yaw + 58 * math.sin(self.t * 0.9 + g.phase)
        self._lights(g)
        if g.t <= 0:
            g.leg = (g.leg + 1) % len(g.route)
            self._walk_to(g, *g.route[g.leg][:2])
            g.state = "walk"

    def _lights(self, g):
        """Somebody on their round who finds the lights out in the hall goes to put them on again."""
        s = self.site
        if g.kind in ("dog", "clerk") or getattr(g, "fix", None) is not None:
            return
        i, j = s.cell(g.x, g.z)
        room = int(s.room_of[j, i])
        if room == s.hall and not s.on.get(room):
            for t in s.of("fuse"):
                if not t.on and not any(getattr(q, "fix", None) == t.id for q in self.guards if q.up):
                    self._go_look(g, t.ax, t.az, "dark")
                    g.fix = t.id
                    return

    def _g_look(self, g, dt):
        g.t -= dt
        if g.t > 0:
            g.speed = 0.0
            g.yaw = _face(g.yaw, g.stare, 260 * dt)
            g.eyes = g.yaw
            return
        if self._go(g, dt, g.spec["walk"] * 1.25):
            if g.t < -900:                                      # there already, having a look round
                g.eyes = g.yaw + 75 * math.sin((self.t + g.phase) * 1.4)
                g.lost += dt
                if g.lost > 3.2:
                    self._back(g)
            else:
                self._mend(g)
                g.t, g.lost = -1000.0, 0.0
        else:
            g.eyes = g.yaw + 20 * math.sin(self.t * 2 + g.phase)
            if g.t < -900:
                g.t = -1.0

    def _mend(self, g):
        """Puts back on what they came to put back on."""
        s = self.site
        fix = getattr(g, "fix", None)
        if fix is None:
            return
        t = s.things[fix]
        g.fix = None
        if t.kind == "fuse" and not t.on:
            t.on, s.on[s.hall], self.beams_off = True, True, False
        elif t.kind == "switch" and not s.on.get(t.room):
            s.on[t.room] = True
        else:
            return
        s.relight()
        self._event("switch", thing=t, x=t.x, z=t.z, on=True, guard=g)

    def _back(self, g):
        self._event("calm", guard=g, x=g.x, z=g.z)
        g.fix, g.aware = None, min(g.aware, 0.2)
        g.state = "walk"
        near = min(range(len(g.route)), key=lambda k: math.hypot(g.route[k][0] - g.x, g.route[k][1] - g.z))
        g.leg = near
        self._walk_to(g, *g.route[near][:2])

    def _g_search(self, g, dt):
        g.t -= dt
        if self._go(g, dt, g.spec["walk"] * 1.65):
            g.lost += dt
            g.eyes = g.yaw + 85 * math.sin((self.t + g.phase) * 1.9)
            if g.lost > 1.9:
                g.lost = 0.0
                if g.spots and g.t > 0:
                    self._walk_to(g, *g.spots.pop(0))
                else:
                    self._back(g)
        else:
            g.eyes = g.yaw + 26 * math.sin(self.t * 2.4 + g.phase)

    def _g_daze(self, g, dt):
        g.speed = 0.0
        g.t -= dt
        g.eyes = g.yaw = g.yaw + 90 * dt
        if g.t <= 0:
            self._search(g, *(g.seen or (g.x, g.z)))

    def _g_chase(self, g, dt):
        y, s = self.you, self.site
        g.plan -= dt
        speed = self.level["chase"] * (1.12 if g.kind == "dog" else 1.06 if g.kind == "captain" else 1.0)
        if g.sees or g.since < 0.6:
            g.lost = 0.0
            x, z = (y.x, y.z) if g.since < 0.6 and y.place is None else g.seen
            g.seen = (x, z)
            if s.straight(g.x, g.z, x, z):
                g.path = [(x, z)]
            elif g.plan <= 0:
                self._walk_to(g, x, z)
        else:
            g.lost += dt
            if g.plan <= 0 and not g.path and math.hypot(g.seen[0] - g.x, g.seen[1] - g.z) > 0.6 and g.lost < 4:
                self._walk_to(g, *g.seen)
        near = math.hypot(g.x - y.x, g.z - y.z)
        g.t -= dt
        if g.t > 0:
            g.speed = 0.0
        elif not (g.kind == "dog" and near < 0.9):
            self._go(g, dt, speed)
        if g.sees:
            g.yaw = _face(g.yaw, bearing(g.x, g.z, *g.seen), 300 * dt)
        g.eyes = g.yaw
        if g.lost > 1.2 and not g.path or g.lost > 5:
            self._event("lostyou", guard=g, x=g.x, z=g.z)
            self._search(g, *g.seen)

    def _g_tell(self, g, dt):
        """A late worker runs for somebody whose job it is."""
        g.t -= dt
        g.plan -= dt
        mate = self.guards[g.mate] if getattr(g, "mate", None) is not None else None
        if mate is not None and not mate.up:
            mate = None
        if mate is not None and g.plan <= 0:
            self._walk_to(g, mate.x, mate.z)
        got = self._go(g, dt, 2.9)
        g.eyes = g.yaw
        if g.t <= 0 or mate is not None and math.hypot(mate.x - g.x, mate.z - g.z) < 2.0 or mate is None and got:
            self._raise(*(g.seen or (g.x, g.z)))
            self._event("told", guard=g, x=g.x, z=g.z)
            g.aware = 0.3
            self._back(g)

    # the one who comes with you

    def _friend(self, dt):
        f, y = self.friend, self.you
        if f is None:
            return
        if y.place is None and math.hypot(self.trail[-1][0] - y.x, self.trail[-1][1] - y.z) > 0.35:
            self.trail.append((y.x, y.z))
        f.gait = "sneak" if y.gait == "sneak" else "walk"
        f.moving = False
        gone = math.hypot(f.x - y.x, f.z - y.z)
        if y.place is not None and gone < 2.5:                  # they tuck in beside you
            f.place = y.place
            return
        f.place = None
        if gone < 1.3 or not self.trail:
            return
        tx, tz = self.trail[0]
        d = math.hypot(tx - f.x, tz - f.z)
        if d < 0.15 and len(self.trail) > 1:
            self.trail.pop(0)
            return
        speed = SPEED[y.gait] * (1.1 if gone < 3 else 1.5)
        step = min(d, speed * dt)
        if d > 1e-4:
            nx, nz = f.x + (tx - f.x) / d * step, f.z + (tz - f.z) / d * step
            for q in self.site.doors:
                off, along = q.gap(nx, nz)
                if off < 0.8 and along < 0.8 and q.lock is None:
                    self._open(q, 0.8)
            f.yaw = _face(f.yaw, bearing(f.x, f.z, tx, tz), 600 * dt)
            f.x, f.z, f.moving = nx, nz, True


# --------------------------------------------------------------------------- the jobs

def _task(what, label, at, rooms, hold, item=None):
    return dict(what=what, label=label, at=at, rooms=rooms, hold=hold, item=item)


TREASURE, OFFICES = "items/treasure", ("office", "dock_office", "storage_office", "meeting_room", "mail_room")
RING, CUP = (TREASURE, "ring", 1), (TREASURE, "goblet", 1)
# the agency's jobs, in the order they come: each where, who's on duty, what's to be done, and what else is lying about
JOBS = [
    dict(key="pub", title="The Landlady's Cup", place="The Leaning Heron", venue=("tavern", "pub", 3),
         client="Marta Pell, who used to run the place", pay=160, guards=["watch"], locks=0, vents=1, lockers=2,
         about="The new owner says the silver cup came with the pub. It didn't. It's Marta's, and she'd like it back "
               "before Sunday.",
         tasks=[_task("Take the cup", "Marta's cup", "pedestal", ("snug", "storeroom"), 1.2, CUP)],
         loot=["watch"]),
    dict(key="church", title="A Bell for the Organist", place="St Osric's", venue=("church", "parish", 2),
         client="The organist", pay=220, guards=["watch", "clerk"], locks=1, vents=1, lockers=2,
         about="Somebody has been selling the church's silver a piece at a time and writing it down. The book is in "
               "the vestry safe.",
         tasks=[_task("Crack the safe", "the vestry book", "safe", ("vestry",), 5.0, ("items/magic", "tome", 1))],
         loot=["ring", "watch"]),
    dict(key="units", title="Unit Nineteen", place="Keep & Sons Storage", venue=("warehouse", "storage", 4),
         client="A violinist with no violin", pay=280, guards=["watch", "watch"], locks=4, vents=2, lockers=3,
         about="It was borrowed for one evening, eleven months ago. It's behind one of these doors, and it's a good "
               "deal older than the building.",
         tasks=[_task("Take the violin", "the violin", "pedestal", ("storage_unit",), 1.5,
                      ("instruments/held", "violin", 1))],
         loot=["watch", "letters"]),
    dict(key="office", title="Second Set of Books", place="Crake Holdings", venue=("lobby", "office", 2),
         client="Forty-one people who were never paid", pay=360, guards=["watch", "watch", "clerk"], locks=3, vents=2,
         lockers=3, cameras=1,
         about="Ambrose Crake keeps two sets of books. Copy the one he doesn't show anybody. This is the first time "
               "you'll hear his name, and not the last.",
         tasks=[_task("Copy the books", "Crake's other books", "desk", ("office", "meeting_room"), 6.0)],
         loot=["watch", "letters", "ring"]),
    dict(key="gallery", title="Not By His Hand", place="The Linden Gallery", venue=("museum", "gallery", 5),
         client="The painter's granddaughter", pay=450, guards=["watch", "watch", "watch"], locks=1, vents=2, lockers=3,
         cameras=2, beams=1,
         about="The gallery won't say who really made the little gold figure in the end room. The proof is in the "
               "office, and the figure belongs on a mantelpiece in Quill Street.",
         tasks=[_task("Take the figure", "the gold figure", "pedestal", ("sculpture_hall", "art_gallery"), 1.5,
                      (TREASURE, "idol", 1)),
                _task("Take the letter", "the letter that proves it", "safe", ("print_room", "storeroom", "gift_shop"),
                      5.0, ("items/consumable", "scroll", 1))],
         loot=["watch", "ring", "purse"]),
    dict(key="lab", title="Subject Eleven", place="Halloway Biologics", venue=("lab", "biolab", 3),
         client="A boy of nine", pay=520, guards=["watch", "watch", "clerk", "dog"], locks=2, cards=1, vents=2,
         lockers=3, cameras=2,
         about="Subject Eleven is a ferret called Biscuits. He was taken from a garden, and he'd like to go home.",
         tasks=[_task("Fetch Biscuits", "Biscuits", "pedestal", ("wet_lab", "specimen_store", "clean_room"), 2.0,
                      ("pets/pet", "ferret", 1)),
                _task("Wipe the notes", "their notes on him", "desk", ("office",), 5.0)],
         loot=["watch", "letters", "purse"]),
    dict(key="jail", title="The Wrong Man", place="Gull Rock Lock-up", venue=("prison", "jail", 2),
         client="Odile Quietfoot", pay=600, guards=["watch", "watch", "watch", "captain"], locks=2, vents=2, lockers=3,
         cameras=2, friend="your father",
         about="They've arrested Father for the one job this year that wasn't ours. Go in, get him, and come out with "
               "one more than you went in with. He'll walk where you walk.",
         tasks=[], loot=["watch", "purse"]),
    dict(key="depot", title="Forty Crates of Somebody Else's", place="Crake's depot",
         venue=("warehouse", "distribution", 2), client="A town with no library", pay=680,
         guards=["watch", "watch", "watch", "dog"], locks=1, vents=1, lockers=3, cameras=2,
         about="Crake bought the library to have the books. We need the shipping papers, and the ledger they came out "
               "of, before the lorries go at dawn.",
         tasks=[_task("Take the papers", "the shipping papers", "desk", ("dock_office",), 3.0,
                      ("items/consumable", "scroll", 1)),
                _task("Crack the safe", "the library's ledger", "safe", ("break_room", "washroom"), 5.0,
                      ("items/magic", "tome", 1))],
         loot=["watch", "letters", "purse"]),
    dict(key="hotel", title="Room Service", place="The Grand Meridian", venue=("lobby", "hotel", 3),
         client="An opera singer", pay=760, guards=["watch", "watch", "captain"], locks=2, cards=1, vents=3,
         lockers=4, cameras=2, beams=1,
         about="Crake is showing off tonight. The singer's necklace is in the hotel's safe, his own diary is on a "
               "desk, and he's still at dinner.",
         tasks=[_task("Crack the safe", "the necklace", "safe", ("office", "luggage_room"), 6.0, RING),
                _task("Copy the diary", "Crake's diary", "desk", ("meeting_room", "kitchen"), 5.0)],
         loot=["watch", "ring", "purse", "letters"]),
    dict(key="museum", title="Everything He Ever Took", place="The Crake Museum", venue=("museum", "history", 2),
         client="Everybody", pay=1200, guards=["watch", "watch", "watch", "captain", "dog"], locks=3, cards=1, vents=3,
         lockers=4, cameras=3, beams=2,
         about="He has built a museum to keep it all in, and it opens tomorrow. The Osric crown is the oldest thing he "
               "stole. Take that, and the book that says where everything else came from, and he's finished.",
         tasks=[_task("Take the crown", "the Osric crown", "pedestal", ("artefact_room", "mineral_room"), 2.5,
                      (TREASURE, "crown", 1)),
                _task("Crack the safe", "the book of where it all came from", "safe",
                      ("storeroom", "gift_shop", "cafe"), 7.0, ("items/magic", "tome", 1))],
         loot=["watch", "ring", "purse", "letters"])]

# what else turns up, with an owner of its own: what it's called, its model and what its owner gives you for it
LOOT = {"watch": ("a pocket watch", (TREASURE, "coin", 1), 40), "ring": ("a wedding ring", RING, 55),
        "purse": ("somebody's purse", ("items/gear", "pouch", 1), 60),
        "letters": ("a bundle of letters", ("items/consumable", "scroll", 1), 45)}

_WHO = ("A retired sea captain", "Two sisters", "A piano teacher", "The baker on Quill Street", "A widow in Tarn Row",
        "A clockmaker", "The night nurse", "A man with a very old dog", "The botanical society", "A lighthouse keeper")
_WHAT = (("a silver cup", CUP), ("a gold figure", (TREASURE, "idol", 1)), ("a family ring", RING),
         ("a violin", ("instruments/held", "violin", 1)), ("a glass globe", ("items/magic", "orb", 1)),
         ("a book of songs", ("items/magic", "tome", 1)), ("a little crown", (TREASURE, "crown", 1)),
         ("a tortoise", ("pets/pet", "tortoise", 1)))
_WHERE = {("tavern", "pub"): "a pub", ("church", "parish"): "a chapel that's been sold",
          ("church", "chapel"): "a chapel", ("warehouse", "storage"): "a storage firm",
          ("lobby", "office"): "an office block", ("museum", "gallery"): "a private gallery",
          ("lab", "biolab"): "a laboratory", ("lobby", "hotel"): "a hotel", ("warehouse", "distribution"): "a depot",
          ("museum", "history"): "a museum", ("tavern", "inn"): "an inn", ("lab", "research"): "a research house"}
_ROOMS = ("office", "storeroom", "storage_unit", "art_gallery", "artefact_room", "wet_lab", "vestry", "snug", "kitchen",
          "meeting_room", "mineral_room", "cafe", "restaurant", "dock_office", "break_room", "side_chapel")


def contract(seed, rank):
    """A job from anybody at all: harder as `rank` goes from 1 to 10."""
    rng = random.Random(f"contract:{seed}")
    small = [("tavern", "pub"), ("tavern", "inn"), ("church", "parish"), ("church", "chapel"), ("warehouse", "storage")]
    big = [k for k in _WHERE if k not in small]
    where = rng.choice(small if rank < 3 or rng.random() < 0.15 else big)
    tight = where[0] in ("tavern", "church")
    n = min(2 if tight else 5, 1 + rank // 2 + rng.randint(0, 1))
    crew = ["watch"] * n
    if rank >= 4 and rng.random() < 0.6 and n > 1:
        crew[-1] = "captain"
    if rank >= 3 and rng.random() < 0.45:
        crew.append("dog")
    if rng.random() < 0.4:
        crew.append("clerk")
    name, item = rng.choice(_WHAT)
    tasks = [_task(f"Take {name}", name, "pedestal", _ROOMS, 1.5, item) if rng.random() < 0.6 else
             _task("Crack the safe", name, "safe", _ROOMS, 5.0, item)]
    if rank >= 4 and not tight and rng.random() < 0.6:
        tasks.append(_task("Copy the papers", "the papers", "desk", OFFICES + _ROOMS, 5.0))
    who = rng.choice(_WHO)
    cams = 0 if tight else min(3, rank // 3 + rng.randint(0, 1))
    return dict(key=None, title=name[0].upper() + name[1:], place=_WHERE[where], venue=(*where, rng.randint(1, 60)),
                client=who, pay=130 + 60 * rank + 40 * len(crew), guards=crew, locks=rng.randint(0, 3),
                cards=int(rank >= 5 and rng.random() < 0.4), vents=rng.randint(1, 3), lockers=rng.randint(2, 4),
                cameras=cams, beams=int(rank >= 5 and rng.random() < 0.5),
                about=f"{who} would like {name} back. It was last seen in {_WHERE[where]}.",
                tasks=tasks, loot=rng.sample(sorted(LOOT), rng.randint(1, 3)), seed=seed)


def make_site(job):
    """The building a job is in, ready to be broken into."""
    kind, variant, seed = job["venue"]
    return Site(kind, variant, seed, locks=job.get("locks", 2), cards=job.get("cards", 0),
                lockers=job.get("lockers", 3), vents=job.get("vents", 2), dark=job.get("dark", 0.15),
                side_doors=job.get("side_doors", 0.6), door=job.get("door"), lamps=job.get("lamps"),
                not_by=[k for t in job["tasks"][:1] for k in t["rooms"][:1]])


def problems(job):
    """What's wrong with a job made by hand: a list of lines. (That it can be built, only building it says.)"""
    from . import venueplan as VP
    out = []
    kind, variant = job["venue"][:2]
    if variant not in VP.KINDS.get(kind, ()):
        return [f"no such place: {kind} {variant}"]
    for name, most in MOST.items():
        n = job.get(name, 0)
        n = n if isinstance(n, (int, float)) else len(n)
        if not 0 <= n <= most:
            out.append(f"{name} should be 0 to {most}")
    for g in job["guards"]:
        if g not in PEOPLE:
            out.append(f"no such guard: {g} (there are {', '.join(PEOPLE)})")
    for n, way in enumerate(job.get("rounds") or ()):
        if way and any(len(q) != 2 for q in way):
            out.append(f"guard {n + 1}'s round should be points, [[x, z], ...]")
    if not job["tasks"] and not job.get("friend"):
        out.append("there's nothing to do there")
    for t in job["tasks"]:
        if t["at"] not in ("pedestal", "safe", "desk"):
            out.append(f"a task is at a pedestal, a safe or a desk, not {t['at']}")
    return out


# --------------------------------------------------------------------------- the agency

class Agency:
    """The business: `money`, `kit` ({gadget: how many}), `upgrades`, and `stars` for each job done."""

    def __init__(self, seed=0):
        self.seed, self.money, self.kit = seed, 60, {"coin": 3, "smoke": 1}
        self.upgrades, self.stars, self.nights, self.level = [], {}, 0, "normal"
        self.count = {"jobs": 0, "ghosts": 0, "returned": 0, "slept": 0, "gentle": 0}

    @property
    def rank(self):
        return min(10, 1 + len(self.stars))

    @property
    def finished(self):
        return len(self.stars) >= len(JOBS)

    def _job(self, spec, seed):
        job = dict(spec, seed=spec.get("seed", seed))
        job["loot"] = [LOOT[k] if isinstance(k, str) else k for k in job.get("loot", ())]
        return job

    def offers(self):
        """Tonight's jobs: the next of the agency's own, and two from anybody."""
        out = [self._job(q, 10 + k) for k, q in enumerate(JOBS) if q["key"] not in self.stars][:1]
        for k in range(2):
            seed = self.seed * 1000 + self.nights * 7 + k + 1
            out.append(self._job(contract(seed, max(1, self.rank - 1 + k)), seed))
        return out

    def again(self):
        """The agency's jobs that are done, to do better."""
        return [self._job(q, 10 + k) for k, q in enumerate(JOBS) if q["key"] in self.stars]

    def mission(self, job, level=None):
        return Mission(job, self.kit, self.upgrades, level or self.level)

    def room(self, gadget):
        """How many of a gadget the satchel holds."""
        return GADGETS[gadget]["most"] + (2 if "satchel" in self.upgrades else 0)

    def buy(self, name):
        """Buys a gadget or an upgrade. Returns whether you did."""
        if name in GADGETS:
            if self.money < GADGETS[name]["price"] or self.kit.get(name, 0) >= self.room(name):
                return False
            self.money -= GADGETS[name]["price"]
            self.kit[name] = self.kit.get(name, 0) + 1
            return True
        if name in self.upgrades or self.money < UPGRADES[name]["price"]:
            return False
        self.money -= UPGRADES[name]["price"]
        self.upgrades.append(name)
        return True

    def settle(self, m):
        """After a job: what's in it for you, as a dict (won, stars, unseen, all, pay, extra, first...)."""
        self.kit = {k: n for k, n in m.kit.items() if n > 0}
        if not m.won:
            return dict(won=False, reason=m.reason, stars=0, pay=0, extra=0, unseen=False, all=False)
        unseen = m.spotted == 0 and m.alarms == 0 and m.tries == 0
        whole = m.found >= len(m.loot)
        stars = 1 + int(unseen) + int(whole)
        key, was = m.job.get("key"), self.stars.get(m.job.get("key"), 0)
        extra = sum(t.price for t in m.loot if t.done)
        pay = m.job["pay"] if not was else m.job["pay"] // 4
        bonus = m.job["pay"] // 2 if unseen and was < 2 else 0
        self.money += pay + bonus + extra
        done = self.finished
        if key:
            self.stars[key] = max(was, stars)
        self.nights += 1
        self.count["jobs"] += 1
        self.count["ghosts"] += int(unseen)
        self.count["gentle"] += int(m.slept == 0)
        self.count["returned"] += len(m.tasks) + m.found
        self.count["slept"] += m.slept
        return dict(won=True, reason=m.reason, stars=stars, unseen=unseen, all=whole, pay=pay, bonus=bonus, extra=extra,
                    gentle=m.slept == 0, time=m.t, first=bool(key) and not was, crowned=self.finished and not done)

    def to_dict(self):
        return {k: copy.deepcopy(v) for k, v in vars(self).items()}

    @classmethod
    def from_dict(cls, d):
        a = cls(d.get("seed", 0))
        a.__dict__.update({k: copy.deepcopy(v) for k, v in d.items() if k in vars(a)})
        a.kit = {k: n for k, n in a.kit.items() if k in GADGETS}
        a.upgrades = [u for u in a.upgrades if u in UPGRADES]
        return a


# --------------------------------------------------------------------------- somebody to play it

class Bot:
    """Plays a Mission: step(dt) moves the mission on. It goes round people's cones where it can, waits where it can't,
    puts to sleep whoever stands in the way for long, and hides or runs when it's seen."""

    def __init__(self, mission, gentle=False):
        self.m, self.gentle = mission, gentle
        self.path, self.plan, self.waited, self.hold, self.aim = [], 0.0, 0.0, 0.0, None
        self.goal, self.release, self.away, self.stalking = None, 0.0, False, False

    def danger(self):
        """Extra cost for each cell: high where somebody's looking, some near them, a little in the light."""
        m, s = self.m, self.m.site
        cost = s.light * 0.8
        eyes = [(g.x, g.z, g.eyes, g.spec["half"] + 12, g.spec["reach"] * m.level["sight"]) for g in m.guards
                if g.up and not g.friend]
        eyes += [(t.x, t.z, t.yaw + t.turn, t.half + 14, t.reach) for t in s.of("camera") if t.live]
        solid = m._solid
        for x, z, yaw, half, reach in eyes:
            seen = s.view(x, z, reach, solid, 60, yaw - half, yaw + half)
            cost = cost + seen * 14.0
            i, j = s.cell(x, z)
            n = 9
            cost[max(0, j - n):j + n, max(0, i - n):i + n] += 5.0
        for g in m.guards:                                      # and where they're about to be
            if not g.up or g.friend:
                continue
            x, z, left = g.x, g.z, 6.0
            for q in g.path[:4]:
                d = math.hypot(q[0] - x, q[1] - z)
                for k in range(1, int(min(d, left) / 0.8) + 1):
                    i, j = s.cell(x + (q[0] - x) * k * 0.8 / d, z + (q[1] - z) * k * 0.8 / d)
                    cost[max(0, j - 4):j + 5, max(0, i - 4):i + 5] += 2.0
                x, z, left = *q, left - d
                if left <= 0:
                    break
        for t in s.of("beam"):
            if not m.beams_off:
                i, j = s.cell(t.x, t.z)
                cost[max(0, j - 2):j + 3, max(0, i - 2):i + 3] += 6.0
        return cost

    def _where(self):
        """What to do next: (x, z, thing)."""
        m, y = self.m, self.m.you
        s = m.site
        todo = [t for t in m.tasks if not t.done]
        if m.t < 240:
            todo += [t for t in m.loot if not t.done]
        if not [t for t in m.tasks if not t.done] and (m.t > 240 or not todo):
            d = min(m.ways_out(), key=lambda d: math.hypot(d.x - y.x, d.z - y.z))
            return (*s.inside(d, 0.6), d)
        t = min(todo, key=lambda t: math.hypot(t.ax - y.x, t.az - y.z))
        return t.ax, t.az, t

    def step(self, dt):
        m, y = self.m, self.m.you
        s = m.site
        chased = any(g.up and g.state == "chase" for g in m.guards)
        near = min([math.hypot(g.x - y.x, g.z - y.z) for g in m.guards if g.up and not g.friend] + [99.0])
        # held down until it's done
        if y.busy is not None and not chased:
            m.step(dt, use=True)
            return
        if y.place is not None:
            self.hold -= dt
            calm = not any(g.up and g.state in ("chase", "search", "look", "tell") for g in m.guards) and near > 4
            out = self.hold <= 0 and calm or self.hold < -40
            m.step(dt, use=out and int(m.t * 4) % 2 == 0)
            return
        got = m.target()
        if chased:
            if m.kit.get("smoke") and near < 2.5:
                g = min((g for g in m.guards if g.up), key=lambda g: math.hypot(g.x - y.x, g.z - y.z))
                m.throw("smoke", (g.x, g.z))
            elif m.kit.get("dart") and near < 7:
                g = min((g for g in m.guards if g.up), key=lambda g: math.hypot(g.x - y.x, g.z - y.z))
                m.throw("dart", (g.x, g.z))
        elif got and self.release <= 0:
            what, thing = got[0], got[1]
            if what in ("task", "loot") or what == "sleep" and not self.gentle or \
                    what == "pick" and (self.goal is None or self.waited > 1 or thing in self.locked()):
                m.step(dt, use=True)
                return
        chased = chased and any(g.up and g.state == "chase" for g in m.guards)     # (that dart may have done it)
        self.release -= dt
        dogs = [g for g in m.guards if g.kind == "dog" and g.up and not g.friend and g.state != "eat"]
        if dogs and m.kit.get("biscuit") and any(math.hypot(g.x - y.x, g.z - y.z) < 7 and
                                                 s.clear(y.x, y.z, g.x, g.z, m._solid) for g in dogs):
            m.throw("biscuit", (dogs[0].x, dogs[0].z))
        self.plan -= dt
        if self.plan <= 0:
            self.plan = 0.35
            self._decide(chased)
        self._walk(dt, chased, near)

    def locked(self):
        """Locked doors on the way to where it's going."""
        return [d for d in self.m.site.doors if d.lock == "key" and any(max(d.gap(*p)) < 0.8 for p in self.path[:14])]

    def _decide(self, chased):
        m, y, s = self.m, self.m.you, self.m.site
        x, z, self.goal = self._where()
        self.cost, self.away, self.stalking = self.danger(), False, False
        for d in s.doors:
            if d.lock == "key":
                self.cost[d.cells] += 12
        bar = [d for d in s.doors if d.lock == "card" and not m.lets(d)]
        if bar and not s.path(y.x, y.z, x, z, bar=bar):         # it wants a card: whoever has it, from behind
            who = [g for g in m.guards if g.card]
            if who:
                g = min(who, key=lambda g: math.hypot(g.x - y.x, g.z - y.z))
                a = math.radians(g.yaw)
                x, z = (g.x, g.z) if not g.up else (g.x - math.sin(a) * 0.8, g.z - math.cos(a) * 0.8)
                self.goal = g
        if chased:                                              # away from them, and into something if there's time
            g = min((g for g in m.guards if g.up and g.state == "chase"),
                    key=lambda g: math.hypot(g.x - y.x, g.z - y.z))
            spots = [(t.ax, t.az) for t in s.of("locker") + s.of("vent")] + [s.middle(r) for r in s.rooms
                                                                              if s.reached(r)]
            x, z = max(spots, key=lambda p: math.hypot(p[0] - g.x, p[1] - g.z) - 0.8 * math.hypot(p[0] - y.x,
                                                                                                 p[1] - y.z))
        elif not self.gentle and self.waited > 5:               # somebody's in the way: go round behind them
            who = [g for g in m.guards if g.up and g.kind != "dog" and math.hypot(g.x - y.x, g.z - y.z) < 9
                   and g.aware < NOTICE]
            if who:
                g = min(who, key=lambda g: math.hypot(g.x - y.x, g.z - y.z))
                a = math.radians(g.yaw)
                x, z = s.nearest(g.x - math.sin(a) * 0.8, g.z - math.cos(a) * 0.8, s.main)
                self.stalking = True
        elif self.cost[s.cell(y.x, y.z)[::-1]] > 13 and not self.stalking:      # in somebody's sight: out of it
            jj, ii = np.nonzero(s.main & (self.cost < 7))
            if len(jj):
                i, j = s.cell(y.x, y.z)
                near = np.argsort((ii - i) ** 2 + (jj - j) ** 2)[:240:12]
                ways = [s.path(y.x, y.z, *s.at(int(ii[k]), int(jj[k])), cost=self.cost, bar=bar, limit=900)
                        for k in near[:12]]
                ways = [w for w in ways if w]
                if ways:
                    self.path, self.away = min(ways, key=len), True
                    return
        self.path = s.path(y.x, y.z, x, z, cost=self.cost, bar=bar) or s.path(y.x, y.z, x, z, cost=self.cost) or []

    def _walk(self, dt, chased, near):
        m, y, s = self.m, self.m.you, self.m.site
        while len(self.path) > 1 and math.hypot(self.path[0][0] - y.x, self.path[0][1] - y.z) < 0.3:
            self.path.pop(0)
        if not self.path:
            m.step(dt)
            return
        k = min(2, len(self.path) - 1)
        if not all(s.straight(y.x, y.z, *p) for p in self.path[:k + 1]):
            k = 0
        x, z = self.path[k]
        ahead = max((self.cost[s.cell(*p)[::-1]] for p in self.path[:7]), default=0)
        here = self.cost[s.cell(y.x, y.z)[::-1]]
        d = math.hypot(x - y.x, z - y.z)
        move = ((x - y.x) / max(d, 1e-6), (z - y.z) / max(d, 1e-6))
        if chased:
            got = m.target()
            if got and got[0] in ("hide", "vent") and not any(g.sees and g.up for g in m.guards):
                self.hold = 9.0
                m.step(dt, use=True)
                return
            m.step(dt, move, "run")
            return
        stalk = isinstance(self.goal, Guard) or self.stalking
        if ahead > 11 and here < 11 and not stalk and self.waited < 20:     # not into somebody's sight: wait
            self.waited += dt
            got = m.target()
            if got and got[0] == "hide" and near < 6:
                self.hold = 4.0
                m.step(dt, use=True)
                return
            m.step(dt)
            return
        self.waited = max(0.0, self.waited - dt * 0.4)
        beam = next((t for t in s.of("beam") if t.lit and t.cool <= 0 and math.hypot(t.x - y.x, t.z - y.z) < 0.95
                     and (t.x - y.x) * move[0] + (t.z - y.z) * move[1] > 0), None)
        if beam is not None:
            m.step(dt)
            return
        m.step(dt, move, "walk" if near > 11 and here < 13 and not m.site.of("camera") else "sneak")
