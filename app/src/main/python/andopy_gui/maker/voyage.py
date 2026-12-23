"""The planes and boats mode's rules (mode "voyage"), without a window: its trips among islands, and one under way.

    from andopy_gui.maker import project, voyage
    st = project.voyage_settings(p)                   # the game.json's "voyage", defaults filled in
    t = voyage.Trip(st, 0)                            # the islands, the sea, your craft, the goal
    t.step(1 / 60, t.levers(1 / 60, stick=(0, 1), power=1))      # t.events says what happened; t.over at the end
    t.step(1 / 60, t.helper())                        # or let the computer take her there

A trip's goal is "deliver" (carry each load to the island it's for), "course" (through each ring or between each
pair of buoys in turn, against rivals if there are any) or "rescue" (pick up everyone adrift and bring them home).
The islands and gates come from the seed, or by hand: "places": [[x, z], ...] and "gates": [[x, z, height], ...] in
metres. Distances suit the craft: a course for a jet is a good deal longer than a kayak's.

Headings are craft's: degrees, 0 along +z, 90 along +x. On the screen +x is to the left of +z, so a turn to the
player's right makes the heading fall. levers() takes the player's right as +, and turns it round.
"""

import json
import math
import random

GOALS = ("deliver", "course", "rescue")
GOAL_NAMES = {"deliver": "Deliver the loads", "course": "Fly or sail a course", "rescue": "Rescue people adrift"}
COUNTS = {"deliver": 3, "course": 10, "rescue": 4}
FAST = ("fighter", "airliner", "cargo")             # these start in the air, and have a course only
LEFT_OUT = ("glider", "balloon", "airship", "raft", "submarine")       # nothing here suits them
PACES = {"easy": 0.72, "normal": 0.84, "hard": 0.96}
WINDS = (1.0, 4.0, 7.0, 9.0, 13.0, 17.0)            # metres a second, by the sea's state (0 to 5)
MOST_SEA, MOST_RIVALS, MOST_ISLANDS, MOST_COUNT = 5, 5, 8, 24
CELLS, CELL = 48, 4.0                               # an island's ground
REACH = CELLS * CELL * 0.5 - CELL * 1.5             # from its middle to its edge
EDGE = 9000.0                                       # places by hand stay within this
JETTY = 26.0
STRIP_WIDTH, STRIP_HIGH = 30.0, 3.0
MISSED = 5.0                                        # seconds added for a gate gone round
GOODS = ("the post", "medicine", "fresh bread", "lamp oil", "fishing nets", "a wedding cake", "seed potatoes",
         "a new ship's bell", "the doctor", "spare sails", "library books", "a crate of oranges", "a grandfather clock",
         "two goats", "roof slates", "the school's piano")


def _craft():
    from procibattle import craft
    return craft


def settings(project):
    from andopy_gui.maker.project import voyage_settings
    return voyage_settings(project)


def crafts():
    """Every kind of aircraft and boat a trip can be made in."""
    c = _craft()
    return [k for k in list(c.AIRCRAFT) + list(c.BOATS) if k not in LEFT_OUT]


def craft_name(kind):
    return {"rib": "Rigid inflatable", "light_heli": "Light helicopter", "utility_heli": "Utility helicopter",
            "tandem_heli": "Tandem helicopter", "highwing": "High-wing plane", "lowwing": "Low-wing plane",
            "vtol": "Tilt-thrust transport", "cargo": "Freighter plane", "fighter": "Jet fighter",
            "fishing": "Fishing boat"}.get(kind, kind.replace("_", " ").capitalize())


def is_air(kind):
    return kind in _craft().AIRCRAFT


def spec_of(kind):
    c = _craft()
    return c.AIRCRAFT.get(kind) or c.BOATS[kind]


def base_of(kind):
    """Where a craft berths at an island: "water", "pad" or "strip"."""
    if not is_air(kind):
        return "water"
    s = spec_of(kind)
    return "water" if s["lands_on"] == "water" else "strip" if s["cls"] in ("plane", "gyro") else "pad"


def goals_for(kind):
    """The goals a craft can be given."""
    if kind in FAST:
        return ("course",)
    return ("deliver", "course") if base_of(kind) == "strip" else GOALS


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def bearing(dx, dz):
    return math.degrees(math.atan2(dx, dz)) % 360.0


def _ahead(yaw):
    a = math.radians(yaw)
    return math.sin(a), math.cos(a)


def cruise(kind):
    """The speed (m/s) a craft is happy to be taken round a course at."""
    s = spec_of(kind)
    if not is_air(kind):
        return s["top"] * (0.6 if s["drive"] == "sail" else 0.9)
    if s["cls"] in ("plane", "gyro"):
        if s["stall"] < 15:
            return 0.6 * s["top"]
        return min(0.7 * s["top"], (2.2 if s["stall"] < 40 else 1.6) * s["stall"])
    return min(32.0, 0.5 * s["top"])


def bank_limit(kind):
    """How far the eased stick lets a plane bank."""
    return 66.0 if spec_of(kind).get("roll_rate", 0) >= 180 else 40.0


def spacing(kind):
    """From one of a course's gates to the next, about."""
    v, s = cruise(kind), spec_of(kind)
    if not is_air(kind):
        return _clamp(max(6.0 * v, 1.3 * v / math.radians(s["turn"])), 45.0, 260.0)
    if s["cls"] in ("plane", "gyro"):
        return max(4.5 * v, 0.95 * v * v / (9.81 * math.tan(math.radians(bank_limit(kind)))))
    return max(110.0, 5.0 * v)


def gate_size(kind):
    """How wide a course's rings (inside) or pairs of buoys are, in metres."""
    s, v = spec_of(kind), cruise(kind)
    if is_air(kind):
        return round(max(30.0, s["span"] * 2.8, v * 0.8), 1)
    return round(max(12.0, s["beam"] * 3.0, v * 0.8), 1)


def strip_length(kind):
    return max(360.0, math.ceil(1.5 * spec_of(kind)["takeoff"] / 60.0) * 60.0)


# --------------------------------------------------------------------------- where everything is

def _near_line(p, a, b):
    """How close the line from a to b comes to p."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dz * dz
    k = 0.0 if n < 1e-6 else _clamp(((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / n, 0.0, 1.0)
    return math.hypot(p[0] - a[0] - dx * k, p[1] - a[1] - dz * k)


def layout(spec):
    """Where a trip's islands and gates are, from the seed or by hand: {"places": [[x, z], ...], "gates":
    [[x, z, height], ...], "start": [x, z]} (gates, and where to start from, only for a course)."""
    kind = spec["craft"]
    rng = random.Random(f"voyage-layout-{spec['seed']}")
    places = spec.get("places")
    if places is None:
        n = int(spec["islands"])
        far = _clamp(cruise(kind) * 15.0, 330.0, 700.0)
        if n > 1:
            far = max(far, 310.0 / (2.0 * math.sin(math.pi / n)))
        turn = rng.uniform(0.0, 360.0)
        places = []
        for k in range(n):
            a = math.radians(turn + 360.0 * k / n + rng.uniform(-9.0, 9.0))
            r = far * rng.uniform(1.0, 1.15)
            places.append([round(r * math.sin(a)), round(r * math.cos(a))])
    places = [list(p) for p in places]
    out = {"places": places, "gates": [], "start": None}
    if spec["goal"] == "course" and spec.get("gates"):
        gates = out["gates"] = [list(g) for g in spec["gates"]]
        a, b = gates[0], gates[1] if len(gates) > 1 else [gates[0][0], gates[0][1] + 1.0, 0]
        d, back = math.dist(a[:2], b[:2]) or 1.0, 0.9 * spacing(kind)
        out["start"] = [round(a[0] - (b[0] - a[0]) / d * back), round(a[1] - (b[1] - a[1]) / d * back)]
    elif spec["goal"] == "course":
        out["gates"], out["start"] = _course(spec, places, rng)
    return out


def _course(spec, places, rng):
    """A course from the seed: (its gates, where it starts). Each gate is a turn on from the last that the craft can
    make; boats' keep to open water. If the islands leave no way on, it goes back a gate and tries another."""
    kind, n = spec["craft"], int(spec["count"])
    air, g = is_air(kind), spacing(kind)
    upwind = wind(spec)[0] if not air and spec_of(kind)["drive"] == "sail" else None      # no leg goes into the wind
    swing = 21.0 if air and spec_of(kind)["cls"] in ("plane", "gyro") else 46.0        # degrees from gate to gate
    best = []
    for _ in range(40):
        r, a = min(500.0, 0.6 * n * g / math.tau) * rng.uniform(0.3, 1.0), rng.uniform(0.0, 360.0)
        x, z = r * math.sin(math.radians(a)), r * math.cos(math.radians(a))
        if not air and any(math.hypot(x - p[0], z - p[1]) < REACH + 45.0 for p in places):
            continue
        first = a + rng.choice((90.0, -90.0)) if upwind is None else upwind + rng.uniform(90.0, 270.0)
        path, side = [(x, z, first)], rng.choice((1.0, -1.0))       # (x, z, the way there)
        for _step in range(12 * n):
            x, z, way = path[-1]
            found = None
            for tries in range(30):
                b = way + side * rng.uniform(-0.2, 1.0) * swing * (1.0 + (tries % 10) / 12.0)
                d = g * rng.uniform(0.85, 1.2)
                nx, nz = x + math.sin(math.radians(b)) * d, z + math.cos(math.radians(b)) * d
                clear = air or all(_near_line(p, (x, z), (nx, nz)) > REACH + 34.0 for p in places)
                if upwind is not None and abs(_wrap(b - upwind)) < 62.0:
                    clear = False
                if clear and all(math.hypot(nx - q[0], nz - q[1]) > g * 0.55 for q in path):
                    found = (nx, nz, b)
                    break
                if tries % 10 == 9:
                    side = -side
            if found is not None:
                path.append(found)
                if rng.random() < 0.3:
                    side = -side
            elif len(path) > 1:
                path.pop()
            if len(path) > len(best):
                best = list(path)
            if len(path) > n:
                break
        if len(best) > n:
            break
    if not best:                                        # nowhere at all: from well outside the islands
        best = [(900.0, 0.0, 90.0)]
    while len(best) <= n:                               # no way on found: straight out to sea
        x, z, way = best[-1]
        best.append((x + math.sin(math.radians(way)) * g, z + math.cos(math.radians(way)) * g, way))
    high, gates = 90.0, []
    for x, z, _ in best[1:]:
        high = _clamp(high + rng.uniform(-0.06, 0.06) * g, 65.0, 65.0 + max(60.0, g * 0.15))
        gates.append([round(x), round(z), round(high) if air else 0])
    return gates, [round(best[0][0]), round(best[0][1])]


_isles = {}


def isle(seed, k):
    """The ground of a trip's island k (kept)."""
    from procibattle import landscape
    key = (int(seed), int(k))
    if key not in _isles:
        _isles[key] = land = landscape.generate("island", int(seed) * 11 + int(k), CELLS, CELL)
        half = CELLS / 2.0                              # its edges go down into deep water
        for j, row in enumerate(land.heights):
            for i in range(len(row)):
                out = max(abs(i - half), abs(j - half)) - (half - 7.0)
                if out > 0:
                    row[i] = min(row[i], land.water + 1.2 - 0.9 * out)
        while len(_isles) > 24:
            _isles.pop(next(iter(_isles)))
    return _isles[key]


class Island:
    """An island: its name, land, middle (x, z), jetty (x, z, yaw: out into the water), berth (clear water off its
    end), pad (x, y, z) and, for a plane with wheels, strip (x, z, yaw) and its length."""

    def __init__(self, k, name, land, x, z, kind, middle):
        self.k, self.name, self.land, self.x, self.z = k, name, land, float(x), float(z)
        yaw = bearing(middle[0] - x, middle[1] - z) if math.hypot(middle[0] - x, middle[1] - z) > 1.0 else 0.0
        fx, fz = _ahead(yaw)
        d = 0.0                                         # the shore facing the middle of the islands
        while d < REACH and self.height(self.x + fx * d, self.z + fz * d) > 0.3:
            d += 2.0
        self.jetty = (self.x + fx * (d - 5.0), self.z + fz * (d - 5.0), yaw)
        about = spec_of(kind)
        need = 0.5 * about.get("draft", 0.8) + 0.4         # how much water the craft wants under it
        out = JETTY + 8.0 + 0.5 * about["length"]
        while out < 200.0 and any(self.height(self.jetty[0] + fx * (out + e), self.jetty[1] + fz * (out + e)) > -need
                                  for e in (-0.5 * about["length"], 0.0)):
            out += 4.0
        self.shoal = max((r for r in range(10, 128, 6) for a in range(0, 360, 20)     # no further out than this is it
                          if self.height(self.x + math.sin(math.radians(a)) * r,      # too shallow
                                         self.z + math.cos(math.radians(a)) * r) > -need), default=10) + 6.0
        self.berth = (self.jetty[0] + fx * out, self.jetty[1] + fz * out)
        spots = []                                      # the pad goes on the flattest dry ground near the middle
        for dx in range(-40, 41, 10):
            for dz in range(-40, 41, 10):
                hs = [self.height(self.x + dx + ex, self.z + dz + ez) for ex in (-10, 0, 10) for ez in (-10, 0, 10)]
                if min(hs) > 2.0:
                    spots.append((max(hs) - min(hs) + 0.01 * math.hypot(dx, dz), dx, dz, max(hs)))
        _, dx, dz, py = min(spots or [(0, 0, 0, max(1.0, self.height(self.x, self.z)))])
        self.pad = (self.x + dx, py + 0.3, self.z + dz)
        self.strip, self.strip_length = None, 0.0
        if base_of(kind) == "strip" and kind not in FAST:       # just off the island, on the side away from the others
            self.strip_length = strip_length(kind)
            self.strip = (self.x - fx * (REACH + 32.0), self.z - fz * (REACH + 32.0), (yaw + 90.0) % 360.0)

    def height(self, x, z):
        """The ground's height above the sea (below it: negative) at (x, z)."""
        lx, lz = x - self.x, z - self.z
        if abs(lx) > REACH or abs(lz) > REACH:
            return -5.0
        return float(self.land.height_at(lx, lz)) - self.land.water

    def on_strip(self, x, z, more=0.0):
        """How far along the strip (x, z) is, from its middle, or None off it."""
        if self.strip is None:
            return None
        sx, sz, yaw = self.strip
        fx, fz = _ahead(yaw)
        along, across = (x - sx) * fx + (z - sz) * fz, (x - sx) * fz - (z - sz) * fx
        if abs(along) > self.strip_length / 2 + 8.0 + more or abs(across) > STRIP_WIDTH / 2 + 5.0 + more:
            return None
        return along

    def start(self):
        """Where a plane stands ready on the strip: (x, z, yaw)."""
        sx, sz, yaw = self.strip
        fx, fz = _ahead(yaw)
        back = self.strip_length / 2 - 12.0
        return sx - fx * back, sz - fz * back, yaw


class Rival:
    """Another craft on the course: me (its craft.Flight or Boat), gate (its next), done (its time, once home)."""

    def __init__(self, k, name, me, pace, lane):
        self.k, self.name, self.me, self.pace, self.lane = k, name, me, pace, lane
        self.gate, self.done, self.last = 0, None, None


class Trip:
    """A trip under way (see the module doc): step(dt, controls), then read events ([(what, details)]): job,
    delivered, aboard, gate, missed, finish, overtaken, near, and the craft's own (takeoff, touchdown, stall, crash,
    ditched, aground, swamped, foiling), wreck and back. over is "won" or "lost" at the end.
    me is the craft (a craft.Flight or craft.Boat), islands, gates, people, rivals what's out there."""

    def __init__(self, st, k):
        self.st, self.spec = st, (spec := st["trips"][k])
        self.kind, self.goal = spec["craft"], spec["goal"]
        self.air, self.about = is_air(self.kind), spec_of(self.kind)
        self.base = base_of(self.kind)
        self.wheels = self.base == "strip"
        self.hovers = self.air and self.about["cls"] in ("heli", "vtol")
        c = _craft()
        self.rng = random.Random(f"voyage-{spec['seed']}")
        self.sea = c.Sea(int(spec["seed"]), int(spec["sea"]), wind=wind(spec))
        at = layout(spec)
        self.middle = tuple(sum(p[i] for p in at["places"]) / len(at["places"]) for i in (0, 1))
        self.islands = [Island(i, name, isle(spec["seed"], i), p[0], p[1], self.kind, self.middle)
                        for i, (p, name) in enumerate(zip(at["places"], names(spec["seed"], len(at["places"]))))]
        self.gates = [tuple(float(v) for v in g) for g in at["gates"]]
        self.begin = tuple(at["start"] or (0.0, 0.0))
        self.ways = self._ways()
        self.size = gate_size(self.kind)
        self.events, self.over, self.time = [], None, 0.0
        self.penalty, self.missed, self.mishaps = 0.0, 0, 0
        self.home, self.done, self.gate, self.last = 0, 0, 0, None
        self.auto, self.helped, self.wreck_t = False, False, None
        self.jobs, self.people, self.aboard, self.hold_t = [], [], 0, 0.0
        if self.goal == "deliver":
            at_ = 0
            goods = random.Random(f"voyage-goods-{spec['seed']}").sample(GOODS, len(GOODS))
            for i in range(int(spec["count"])):
                at_ = self.rng.choice([j for j in range(len(self.islands)) if j != at_] or [0])
                self.jobs.append({"to": at_, "what": goods[i % len(goods)]})
        if self.goal == "rescue":
            self.people = [{"x": x, "z": z, "aboard": False} for x, z in self._adrift(int(spec["count"]))]
        self.rivals = []
        self.me = None
        self._rocks = -9.0                              # when it was last aground
        self._final = None                              # the computer pilot's landing, once it has begun
        self.place()
        if self.goal == "course":
            who = names(int(spec["seed"]) + 77, MOST_RIVALS)
            for i in range(int(spec["rivals"])):
                lane = (i + 1) // 2 * (1 if i % 2 else -1) if i else -1
                lane = (-1, 1, -2, 2, -3)[i]
                me = self._at_gate(-1, lane)
                pace = PACES[spec["pace"]] * (1.0 - 0.035 * i)
                self.rivals.append(Rival(i, who[i], me, pace, lane))
        self.par = self._par()
        self._place = self.standing

    def event(self, what, **details):
        self.events.append((what, details))

    # ------------------------------------------------------------------ the world
    def land_height(self, x, z):
        """The land's height above the sea (negative: under water), for boats."""
        return max((i.height(x, z) for i in self.islands), default=-5.0)

    def ground(self, x, z):
        """What's under (x, z) for an aircraft: (height, whether it's water)."""
        h = self.land_height(x, z)
        for i in self.islands:
            if i.on_strip(x, z) is not None:
                return STRIP_HIGH, False
            px, py, pz = i.pad
            if abs(x - px) < 10.0 and abs(z - pz) < 10.0:
                return max(py, h), False
        return (0.0, True) if h <= 0.0 else (h, False)

    def pos(self, me=None):
        me = me or self.me
        return tuple(me.pos) if self.air else (me.x, me.y, me.z)

    def heading(self, me=None):
        me = me or self.me
        return me.yaw if self.air else me.heading

    def _ways(self):
        """Which way each gate faces: from the one before to the one after."""
        out, g = [], self.gates
        for k in range(len(g)):
            a, b = g[k - 1] if k else self.begin, g[min(len(g) - 1, k + 1)]
            out.append(bearing(b[0] - a[0], b[1] - a[1]) if a[:2] != b[:2] else 0.0)
        return out

    def _adrift(self, n):
        """Where people are adrift: open water, away from the islands and each other."""
        out, far = [], max(math.hypot(i.x - self.middle[0], i.z - self.middle[1]) for i in self.islands) + 60.0
        far = max(far, 300.0)
        for k in range(n):
            for tries in range(200):
                a, r = self.rng.uniform(0, math.tau), far * math.sqrt(self.rng.random())
                x, z = self.middle[0] + math.sin(a) * r, self.middle[1] + math.cos(a) * r
                if all(math.hypot(x - i.x, z - i.z) > REACH + 50.0 for i in self.islands) and \
                        all(math.hypot(x - i.berth[0], z - i.berth[1]) > 60.0 for i in self.islands) and \
                        all(math.hypot(x - p[0], z - p[1]) > 90.0 - tries * 0.3 for p in out):
                    break
            out.append((round(x), round(z)))
        return out

    # ------------------------------------------------------------------ putting the craft somewhere
    def _new(self, x, y, z, yaw, airborne=False):
        c = _craft()
        if not self.air:
            return c.Boat(self.kind, self.sea, pos=(x, z), heading=yaw, land=self.land_height)
        me = c.Flight(self.kind, pos=(x, y, z), yaw=yaw, ground=self.ground, wind=self.sea.wind(), airborne=airborne)
        if airborne and self.hovers:
            me.lift = 0.5
        elif airborne:
            me.speed = cruise(self.kind)
        return me

    def _at_gate(self, k, lane=0):
        """The craft ready to go on to gate k + 1: before the first, or in gate k; lane: to one side of the line."""
        i = max(0, k)
        x, z, y = self.gates[i]
        yaw = self.ways[i]
        if k < 0:
            yaw = bearing(x - self.begin[0], z - self.begin[1])
            x, z = self.begin
        fx, fz = _ahead(yaw)
        wide = 2.6 * (self.about["span"] if self.air else self.about["beam"] + 1.0)
        behind = abs(lane) * 0.5 * self.about["length"]
        x, z = x - fx * behind + fz * lane * wide, z - fz * behind - fx * lane * wide
        if k < 0 and not self.air:                      # not on an island
            for _ in range(12):
                if self.land_height(x, z) < -1.0:
                    break
                x, z = x + fx * 10.0, z + fz * 10.0
        me = self._new(x, y, z, yaw, airborne=self.air)
        if self.air:
            me.pos[1] = max(y, self.ground(x, z)[0] + 40.0)
        return me

    def place(self):
        """Puts you ready to set off: at the island you were last at, or before a course's next gate."""
        if self.goal == "course":
            self.me = self._at_gate(self.gate - 1)
        else:
            isl = self.islands[self.home]
            if self.base == "strip":
                x, z, yaw = isl.start()
                self.me = self._new(x, STRIP_HIGH, z, yaw)
            elif self.base == "pad":
                self.me = self._new(*isl.pad, isl.jetty[2])
            else:
                self.me = self._new(isl.berth[0], 0.0, isl.berth[1], isl.jetty[2])
        self.last, self.wreck_t, self._final, self.hold_t = self.pos(), None, None, 0.0

    # ------------------------------------------------------------------ the goal
    def target(self):
        """What to make for next: ((x, y, z), how near counts)."""
        size = self.about["length"] * 0.5
        if self.goal == "course":
            x, z, y = self.gates[min(self.gate, len(self.gates) - 1)]
            return (x, y, z), self.size * 0.5
        if self.goal == "rescue":
            left = [p for p in self.people if not p["aboard"]]
            if left:
                x0, _, z0 = self.pos()
                p = min(left, key=lambda p: math.hypot(p["x"] - x0, p["z"] - z0))
                return (p["x"], 0.0, p["z"]), 9.0 + size + (6.0 if self.base == "water" and self.air else 0.0)
            isl = self.islands[0]
        else:
            isl = self.islands[self.jobs[min(self.done, len(self.jobs) - 1)]["to"]]
        if self.base == "pad":
            return isl.pad, 16.0
        if self.base == "strip":
            x, z, _ = isl.strip
            return (x, STRIP_HIGH, z), self.about["length"] + 0.5 * isl.strip_length
        return (isl.berth[0], 0.0, isl.berth[1]), (40.0 if self.air else 12.0) + size

    def bound_for(self):
        """The island the next load (or everyone picked up) is for, or None."""
        if self.goal == "deliver":
            return self.islands[self.jobs[min(self.done, len(self.jobs) - 1)]["to"]]
        if self.goal == "rescue" and all(p["aboard"] for p in self.people):
            return self.islands[0]
        return None

    @property
    def total(self):
        return {"deliver": len(self.jobs), "course": len(self.gates), "rescue": len(self.people)}[self.goal]

    @property
    def still(self):
        """Whether the craft has come to rest (or as good as)."""
        me = self.me
        if self.air:
            return me.state in ("parked", "landed", "rolling") and me.speed < 4.0
        return abs(me.speed) < 2.5 and me.state not in ("swamped", "aground")

    def _at_target(self):
        (x, _, z), near = self.target()
        px, _, pz = self.pos()
        if self.base == "strip" and self.goal == "deliver":
            return self.islands[self.jobs[self.done]["to"]].on_strip(px, pz) is not None
        return math.hypot(x - px, z - pz) < near

    @property
    def clock(self):
        """The time so far, with what missed gates have added."""
        return self.time + self.penalty

    @property
    def standing(self):
        """Your place on the course: 1 is in front."""
        def far(gate, me, done):
            if done is not None:
                return 1e9 - done
            p, g = self.pos(me), self.gates[min(gate, len(self.gates) - 1)]
            return gate * 1e5 - math.hypot(p[0] - g[0], p[2] - g[1])
        if not self.rivals:
            return 1
        mine = far(self.gate, self.me, self.clock if self.over else None)
        return 1 + sum(far(r.gate, r.me, r.done) > mine for r in self.rivals)

    def _par(self):
        """The time (seconds) three stars ask for."""
        v = cruise(self.kind)
        if self.goal == "course":
            spots = [self.begin] + [g[:2] for g in self.gates]
            d = sum(math.dist(a, b) for a, b in zip(spots, spots[1:]))
            return round(d / (v * (1.0 if self.air else 0.78)) + (5.0 if self.air else 12.0))
        spots, each = [], 0.0
        at = self.islands[0]
        if self.goal == "deliver":
            legs = [self.islands[j["to"]] for j in self.jobs]
            for b in legs:
                spots.append(math.hypot(b.x - at.x, b.z - at.z))
                at = b
            each = 100.0 if self.wheels else 60.0 if self.hovers else 0.0
        else:
            left, x, z = [(p["x"], p["z"]) for p in self.people], at.x, at.z
            while left:
                n = min(left, key=lambda p: math.hypot(p[0] - x, p[1] - z))
                left.remove(n)
                spots.append(math.hypot(n[0] - x, n[1] - z))
                x, z = n
            spots.append(math.hypot(x - at.x, z - at.z))
            each = 42.0 if self.hovers else 0.0
        if self.air and self.base == "water":           # the landing takes longest, and taxiing in
            each = 95.0 + 3.5 * self.about["stall"]
        elif not self.air:
            each = 18.0 + 0.5 * self.about["length"]
        pace = 0.75 if self.air else 0.65 if self.about["drive"] == "sail" else 0.85
        return round(sum(d / (v * pace) + each for d in spots))

    def stars(self):
        """On a course: 3 for within par with no gate missed (or for first place), 2 for within half as much again
        (or second). Else 3, less one for a mishap and one for taking longer than par."""
        if self.over != "won":
            return 0
        if self.goal == "course":
            if self.rivals:
                return 3 if self.standing == 1 and not self.missed else 2 if self.standing <= 2 else 1
            return 3 if self.clock <= self.par and not self.missed else 2 if self.clock <= 1.5 * self.par else 1
        return max(1, 3 - (self.mishaps > 0) - (self.clock > self.par))

    # ------------------------------------------------------------------ the player's hands
    def levers(self, dt, stick=(0.0, 0.0), pedal=0.0, power=0.0):
        """The craft's controls from the player's: stick (right, up: each -1 to 1), pedal (right is +) and power
        (more or less of it, held). For step()."""
        sx, sy = _clamp(stick[0], -1.0, 1.0), _clamp(stick[1], -1.0, 1.0)
        me = self.me
        if not self.air:
            me.throttle = _clamp(me.throttle + power * 0.6 * dt, -0.5, 1.0)
            return {"throttle": me.throttle, "rudder": -_clamp(sx + pedal, -1.0, 1.0)}
        if self.hovers:                                 # stick up tips the nose down: forward
            me.lift = _clamp(me.lift + power * 0.45 * dt, 0.0, 1.0)
            if power == 0.0 and self.st.get("steady", True) and me.state == "flying":
                me.lift += (0.5 - 0.06 * me.vel[1] - me.lift) * min(1.0, dt * 2.5)      # hands off, it holds its height
            out = {"pitch": sy, "roll": -sx, "yaw": -pedal, "lift": me.lift, "throttle": me.lift}
            if self.about["cls"] == "vtol":
                out["throttle"] = max(0.0, sy)
            return out
        me.throttle = _clamp(me.throttle + power * 0.6 * dt, 0.0, 1.0)
        pitch, roll = self.eased(sy, -sx) if self.st.get("steady", True) else (sy, -sx)
        on = me.state in ("parked", "rolling", "landed")
        return {"throttle": me.throttle, "pitch": pitch, "roll": roll,
                "yaw": -_clamp(pedal + (sx if on else 0.0), -1.0, 1.0), "brake": power < 0 and me.throttle <= 0.01}

    def eased(self, pitch, roll):
        """A held stick, eased so it can't stall or spin the plane: the nose comes up no further than the airspeed
        allows, dives stop at 25 degrees, and the bank holds for a steady turn."""
        me = self.me
        if me.state in ("parked", "rolling", "landed"):
            return pitch, roll
        stall = me.spec["stall"]
        allowed = 5.0 + 13.0 * _clamp((me.speed - stall) / (0.5 * stall), 0.0, 1.0)
        if pitch > 0:
            pitch = min(pitch, max(0.0, (allowed - me.pitch) / 6.0))
        elif pitch < 0 and me.pitch < -25.0:
            pitch = 0.0
        if roll * me.roll > 0 and abs(me.roll) > bank_limit(self.kind):
            roll = 0.0
        return pitch, roll

    # ------------------------------------------------------------------ each frame
    def step(self, dt, controls=None):
        """dt seconds, with the craft's controls (levers()' or helper()'s)."""
        if self.over:
            return
        self.time += dt
        if self.wreck_t is not None:                    # wrecked: a moment, then back where you set out from
            self.wreck_t -= dt
            if self.wreck_t <= 0:
                self.place()
                self.event("back")
        else:
            self._sail(dt, controls or {})
        for r in self.rivals:
            self._rival(r, dt)
        if not self.air and self.rivals:
            self._fend_off()
        if self.rivals and self.over is None:
            now = self.standing
            if now != self._place:
                self.event("overtaken" if now > self._place else "passed", place=now)
                self._place = now
        limit = float(self.spec.get("time") or 0)
        if limit and self.over is None and self.clock > limit:
            self.over = "lost"
            self.event("late")

    def _sail(self, dt, controls):
        me = self.me
        self.last = self.pos()
        self.helped = self.helped or self.auto
        happened = me.step(dt, **controls)
        if self.air and me.state in ("rolling", "landed", "parked"):
            over_water = self.ground(me.pos[0], me.pos[2])[1]
            if (me.spec["lands_on"] == "water" and not over_water or me.spec["lands_on"] == "ground" and over_water):
                me.state = "crashed" if not over_water else "ditched"       # floats on the rocks, wheels in the sea
                happened = happened + ["crash" if not over_water else "splash"]
        for e in happened:
            if e in ("crash", "ditched", "splash") and me.state in ("crashed", "ditched"):
                self._wreck("crash" if e == "crash" else "ditched")
            elif e == "swamped":
                self._wreck("swamped")
            elif e != "splash":
                if e == "aground":
                    if self.time - self._rocks < 4.0:       # still grinding on the same ones
                        self._rocks = self.time
                        continue
                    self._rocks = self.time
                    self.mishaps += 1
                self.event(e)
        if self.wreck_t is None:
            {"deliver": self._deliver, "course": self._gates, "rescue": self._rescue}[self.goal](dt)

    def _wreck(self, how):
        self.mishaps += 1
        self.wreck_t, self.auto = 3.0, False
        self.event("wreck", how=how)

    def _deliver(self, dt):
        if not (self.still and self._at_target()):
            return
        job = self.jobs[self.done]
        self.done += 1
        self.home, self.auto, self._final = job["to"], False, None
        self.event("delivered", load=job["what"], to=self.islands[job["to"]].name, left=len(self.jobs) - self.done)
        if self.done >= len(self.jobs):
            self.over = "won"
        elif self.wheels:                               # turned round on the strip, ready to go
            self.place()

    def _rescue(self, dt):
        left = [p for p in self.people if not p["aboard"]]
        if not left:
            if self.still and self._at_target():
                self.done, self.over = len(self.people), "won"
                self.event("home", count=len(self.people))
            return
        me, (px, py, pz) = self.me, self.pos()
        reach = 9.0 + self.about["length"] * 0.5 + (6.0 if self.air and not self.hovers else 0.0)
        near = next((p for p in left if math.hypot(p["x"] - px, p["z"] - pz) < reach), None)
        ready = near is not None and (py < 16.0 and me.speed < 5.0 if self.hovers else self.still)
        self.hold_t = self.hold_t + dt if ready else max(0.0, self.hold_t - dt)
        if self.hold_t > (2.0 if self.hovers else 0.8):
            self.hold_t, near["aboard"] = 0.0, True
            self.aboard += 1
            self.auto = False
            self.event("aboard", left=len(left) - 1)

    def through(self, k, a, b):
        """Whether going from a to b passes gate k: "in", "out" (past it, to one side) or None."""
        x, z, y = self.gates[k]
        fx, fz = _ahead(self.ways[k])
        s0, s1 = (a[0] - x) * fx + (a[2] - z) * fz, (b[0] - x) * fx + (b[2] - z) * fz
        if not (s0 < 0.0 <= s1):
            return None
        t = s0 / (s0 - s1)
        p = [a[i] + (b[i] - a[i]) * t for i in range(3)]
        side = abs((p[0] - x) * fz - (p[2] - z) * fx)
        off = math.hypot(side, p[1] - y) if self.air else side
        return "in" if off < self.size * 0.5 else "out" if off < max(140.0, 5.0 * self.size) else None

    def _gates(self, dt):
        how = self.through(self.gate, self.last, self.pos())
        if how is None:
            return
        if how == "out":
            self.missed += 1
            self.penalty += MISSED
            self.event("missed", gate=self.gate + 1)
        self.gate += 1
        self.done = self.gate
        if how == "in":
            self.event("gate", gate=self.gate, left=len(self.gates) - self.gate)
        if self.gate >= len(self.gates):
            self.over = "won"
            self.event("finish", place=self.standing, time=self.clock)

    def _rival(self, r, dt):
        if r.done is None:
            was = self.pos(r.me)
            x, z, y = self.gates[r.gate]
            fx, fz = _ahead(self.ways[r.gate])
            off = _clamp(r.lane * 0.12, -0.3, 0.3) * self.size
            r.me.step(dt, **self._steer(r.me, (x + fz * off, y, z - fx * off), r.pace))
            if self.through(r.gate, was, self.pos(r.me)) is not None:
                r.gate += 1
                if r.gate >= len(self.gates):
                    r.done = self.time
                    self.event("rival_home", name=r.name)
        else:                                           # home: carries on a little way, and stops
            x, z, y = self.gates[-1]
            fx, fz = _ahead(self.ways[-1])
            r.me.step(dt, **self._steer(r.me, (x + fx * 3000.0, y + 30.0, z + fz * 3000.0), 0.7 if self.air else 0.2))
        if r.me.state in ("crashed", "ditched", "swamped"):
            r.me = self._at_gate(r.gate - 1 if r.done is None else len(self.gates) - 1, r.lane)

    def _fend_off(self):
        """Boats don't go through each other: they're eased apart."""
        boats = [self.me] + [r.me for r in self.rivals]
        need = 0.6 * (self.about["beam"] + self.about["length"]) * 0.6
        for i, a in enumerate(boats):
            for b in boats[i + 1:]:
                dx, dz = b.x - a.x, b.z - a.z
                d = math.hypot(dx, dz) or 1e-3
                if d < need:
                    push = (need - d) * 0.25
                    a.x, a.z, b.x, b.z = (a.x - dx / d * push, a.z - dz / d * push, b.x + dx / d * push,
                                          b.z + dz / d * push)

    # ------------------------------------------------------------------ the computer at the controls
    def way_round(self, a, b):
        """Where to steer from a to reach b by sea: b, or a point beside an island in the way."""
        for _ in range(2):
            worst = None
            for i in self.islands:
                room = i.shoal + 8.0 + self.about.get("beam", 10.0)
                if math.dist(b, (i.x, i.z)) < room:
                    room = math.dist(b, (i.x, i.z)) - 4.0
                d = math.dist(a, (i.x, i.z))
                if _near_line((i.x, i.z), a, b) < min(room, d) - 2.0 and (worst is None or d < worst[0]):
                    worst = (d, i, room)
            if worst is None:
                return b
            _, i, room = worst
            to, isl = bearing(b[0] - a[0], b[1] - a[1]), bearing(i.x - a[0], i.z - a[1])
            side = 1.0 if _wrap(to - isl) >= 0 else -1.0
            d = max(room + 1.0, worst[0])
            way = isl + side * (math.degrees(math.asin(min(1.0, room / d))) if worst[0] > room else 105.0)
            r = math.sqrt(max(100.0, d * d - room * room))
            b = (a[0] + math.sin(math.radians(way)) * r, a[1] + math.cos(math.radians(way)) * r)
        return b

    def _steer(self, me, to, pace=1.0):
        """Controls to take a craft (yours or a rival's) towards a point."""
        c = _craft()
        x, y, z = to
        px, py, pz = self.pos(me)
        d = math.hypot(x - px, z - pz)
        if not self.air:
            way = self.way_round((px, pz), (x, z))
            to, tacking = bearing(way[0] - px, way[1] - pz), False
            if self.about["drive"] == "sail":           # no boat sails into the wind: tack, half a minute each way
                off = _wrap(to - self.sea.wind_from)
                if abs(off) < 56.0 and d > 40.0:
                    tacking = True
                    to = self.sea.wind_from + (56.0 if (int(me.time / 25.0) % 2) else -56.0)
            i = min(self.islands, key=lambda i: math.hypot(px - i.x, pz - i.z))
            if "aground" in me.events and getattr(me, "rocks", None) is None:
                me.rocks = (px, pz, me.time + 40.0)
            if getattr(me, "rocks", None) is not None:  # off the rocks: away from the island, ahead or astern
                if math.dist(me.rocks[:2], (px, pz)) > 12.0 + self.about["length"] or me.time > me.rocks[2]:
                    me.rocks = None
                away = _wrap(bearing(px - i.x, pz - i.z) - me.heading)
                if abs(away) < 90.0:
                    return {"throttle": 0.6, "rudder": _clamp(away / 25.0, -1.0, 1.0)}
                return {"throttle": -0.5, "rudder": -1.0 if _wrap(away + 180.0) > 0 else 1.0}
            room = i.shoal + self.about["length"] + self.about["top"] / math.radians(self.about["turn"])
            if not tacking and abs(_wrap(to - me.heading)) > 75.0 and math.hypot(px - i.x, pz - i.z) < room:
                shore = _wrap(bearing(i.x - px, i.z - pz) - me.heading)         # a big turn by the shore: seaward
                to = me.heading + (-80.0 if shore > 0 else 80.0)
            turn = abs(_wrap(to - me.heading))
            out = c.helm(me, to, pace)
            if turn > 25.0:                             # slow enough for her turning circle to reach it
                v = math.radians(self.about["turn"]) * d / (2.0 * math.sin(math.radians(min(turn, 90.0))))
                out["throttle"] = _clamp(0.9 * v / self.about["top"], 0.2, pace)
            return out
        if self.hovers:
            v = min(cruise(self.kind) * 1.25, 60.0) * pace
            return self._hover(me, x, z, y - self.ground(px, pz)[0], v, stop=False)
        to = self._made_good(me, bearing(x - px, z - pz))
        out = c.autopilot(me, y - self.ground(px, pz)[0], to, 1.0)
        want = cruise(self.kind) * 1.12 * pace          # a steady speed, so the turns fit the course
        out["throttle"] = _clamp(0.45 + (want - me.speed) * 0.12, 0.0, 1.0)
        turn = _wrap(to - me.yaw)
        bank = _clamp(turn * 2.2, -bank_limit(self.kind), bank_limit(self.kind))
        out["roll"] = _clamp((bank - me.roll) / 12.0, -1.0, 1.0)
        climb = math.degrees(math.atan2(y - py, max(60.0, d)))
        out["pitch"] = _clamp((_clamp(climb * 1.6, -12.0, 12.0) + abs(me.roll) * 0.07 - me.pitch) * 0.12, -1.0, 1.0)
        return out

    @staticmethod
    def _made_good(me, way):
        """The heading that takes a plane along a bearing: nose into the wind enough not to be blown off the line."""
        fx, fz = _ahead(way)
        across = me.wind[0] * fz - me.wind[1] * fx
        return way - math.degrees(math.asin(_clamp(across / max(10.0, me.speed), -0.8, 0.8)))

    def _hover(self, me, x, z, high, top, stop=True):
        """A helicopter's controls to go to a place (and stop over it), high metres above what's under it."""
        px, _, pz = me.pos
        dx, dz = x - px, z - pz
        d = math.hypot(dx, dz)
        c = _craft()
        out = c.autopilot(me, high, bearing(dx, dz) if d > 25.0 else None, 0.0)
        if me.state != "flying" or me.altitude < min(6.0, high * 0.7):
            return out
        v = min(top, d * 0.22) if stop else top
        fx, fz = _ahead(me.yaw)
        ex, ez = (dx / d * v if d > 0.1 else 0.0) - me.vel[0], (dz / d * v if d > 0.1 else 0.0) - me.vel[2]
        out["pitch"] = _clamp((ex * fx + ez * fz) * 0.16, -1.0, 1.0)
        out["roll"] = _clamp((ex * fz - ez * fx) * 0.12, -1.0, 1.0)
        return out

    def autopilot(self, dt):
        """The controls AUTO gives: towards the next place, handing back (auto off, a "near" event) close by."""
        (x, y, z), near = self.target()
        px, _, pz = self.pos()
        d = math.hypot(x - px, z - pz)
        me = self.me
        if self.goal == "course":
            return self._steer(me, (x, y, z))
        flying = self.air and me.state == "flying"
        if d < (260.0 + 6.0 * me.speed if self.wheels else 90.0 + 3.0 * me.speed if flying and not self.hovers else
                near * 2.5) and (flying or not self.air and d < near * 1.6):
            self.auto = False
            self.event("near")
        return self._cruise(x, z, d, near)

    def _cruise(self, x, z, d, near):
        me, c = self.me, _craft()
        px, _, pz = self.pos()
        to = bearing(x - px, z - pz)
        if not self.air:
            way = self._steer(me, (x, 0.0, z))
            if way["throttle"] < 0.0:
                return way
            mass = self.about["mass"]                   # no faster than she can stop from
            slows = 1.0 if mass < 2000 else 0.45 if mass < 50000 else 0.2
            v = math.sqrt(2.0 * slows * max(0.0, d - near * 0.55))
            way["throttle"] = min(way["throttle"], v / self.about["top"])
            if self.about["drive"] == "sail" and me.speed > max(1.0, v):
                way["throttle"] = -0.3                  # the sheets let go
            return way
        if self.hovers:
            return self._hover(me, x, z, 60.0, min(45.0, 0.7 * self.about["top"]))
        if me.state in ("parked", "rolling", "landed"):
            to = self.islands[self.home].strip[2] if self.wheels else \
                bearing(self.middle[0] - px, self.middle[1] - pz)       # across the open water, or along the strip
        else:
            to = self._made_good(me, to)
            if d < 45.0 * self.about["stall"]:          # coming in: lower, and slow enough to land from
                out = c.autopilot(me, 55.0, to)
                out["throttle"] = _clamp(0.45 + (1.6 * self.about["stall"] - me.speed) * 0.08, 0.0, 1.0)
                return out
        return c.autopilot(me, 110.0, to)

    def helper(self):
        """The whole trip as the computer would make it: step's controls (tests, and trying a trip out)."""
        (x, y, z), near = self.target()
        me, (px, _, pz) = self.me, self.pos()
        d = math.hypot(x - px, z - pz)
        if self.goal == "course":
            if self.air and self.gate < len(self.gates):
                return self._steer(me, self._line(x, y, z, d))
            return self._steer(me, (x, y, z))
        if self.hovers:
            if d > 25.0:
                return self._hover(me, x, z, 45.0, 34.0)
            person = self.goal == "rescue" and self.bound_for() is None
            low = 9.0 if person else 45.0 if d > 6.0 else max(-4.0, me.altitude - 4.0)
            out = self._hover(me, x, z, low, 6.0)
            if not person and d <= 6.0:
                out["lift"] = _clamp(0.5 + (-1.4 - me.vel[1]) * 0.12, 0.0, 1.0)
            return out
        if self.air:
            return self._land(x, z, d, near)
        return self._cruise(x, z, d, near)

    def _line(self, x, y, z, d):
        """A point to steer for that brings a plane through a gate the way it faces."""
        fx, fz = _ahead(self.ways[self.gate])
        px, _, pz = self.pos()
        along = (x - px) * fx + (z - pz) * fz
        back = _clamp(along * 0.45, 0.0, 0.5 * spacing(self.kind))
        return x - fx * back, y, z - fz * back

    def _land(self, x, z, d, near):
        """A plane's landing: round to a long final, down the slope, flare, and taxi in."""
        me, c = self.me, _craft()
        px, _, pz = self.pos()
        stall = self.about["stall"]
        on = me.state in ("parked", "rolling", "landed")
        if on:
            if self.wheels and self._at_target() and self._final:
                g = self._final                         # straighten up, and keep to the middle
                (ax, az), (fx, fz) = g["at"], _ahead(g["yaw"])
                side = (px - ax) * fz - (pz - az) * fx
                off = _wrap(g["yaw"] - _clamp(side * 2.0, -15.0, 15.0) - me.yaw)
                return {"throttle": 0.0, "brake": True, "yaw": _clamp(off / 6.0, -1.0, 1.0)}
            if not self.wheels and d < 25.0 * stall and me.speed < stall * 0.8 and (self._final or d < 200.0):
                turn = _wrap(bearing(x - px, z - pz) - me.yaw)
                v = 0.0 if d < near * 0.8 else min(14.0, d * 0.08)
                push = _clamp((v - me.speed) * 0.2 + 0.12 * (v > 0), 0.0, 0.5)
                return {"throttle": push if abs(turn) < 70 else 0.08 * (me.speed < 6.0),
                        "yaw": _clamp(turn / 20.0, -1.0, 1.0) if me.speed < 9.0 or abs(turn) < 20.0 else 0.0,
                        "brake": me.speed > v + 1.5}
            if self._final and me.speed > 0.8 * stall:      # just down: let her slow
                return {"throttle": 0.0, "pitch": 0.0, "brake": True}
            self._final = None
            return self._cruise(x, z, d, near)
        gale = math.hypot(*me.wind)
        out_at = 28.0 * stall + 350.0                   # how long the final is
        if self._final is None:                         # which way to come in: along the strip, or across the bay
            isl = self.bound_for()
            yaw = isl.strip[2] if self.wheels else (isl.jetty[2] + 90.0) % 360.0 if isl is not None else \
                bearing(x - px, z - pz)
            back = isl.strip_length / 2 - 60.0 if self.wheels else min(260.0, 6.0 * stall)
            ends = []
            for way in (yaw, (yaw + 180.0) % 360.0):    # into the wind, or if there's little from the nearer end
                fx, fz = _ahead(way)
                at = (x - fx * back, z - fz * back)
                astern = me.wind[0] * fx + me.wind[1] * fz
                ends.append((math.hypot(at[0] - fx * out_at - px, at[1] - fz * out_at - pz) + 600.0 * astern, way, at))
            _, yaw, at = min(ends)
            self._final = {"at": at, "yaw": yaw, "in": False}
        g = self._final
        (x, z), (fx, fz) = g["at"], _ahead(g["yaw"])
        along = (x - px) * fx + (z - pz) * fz           # still to go, along the line
        side = (px - x) * fz - (pz - z) * fx            # and how far off it: + on its right
        fast = 1.6 * stall + 0.5 * gale
        turn_r = (fast + 0.5 * gale) ** 2 / (9.81 * 0.62)       # the turn onto it
        if not g["in"]:
            s = 1.0 if side >= 0 else -1.0
            ax, az = x - fx * (out_at + turn_r) + fz * s * turn_r, z - fz * (out_at + turn_r) - fx * s * turn_r
            if math.hypot(ax - px, az - pz) < max(60.0, 0.5 * turn_r) or \
                    along > out_at * 0.8 and abs(side) < turn_r * 0.8 and abs(_wrap(g["yaw"] - me.yaw)) < 50.0:
                g["in"] = True
            else:
                out = c.autopilot(me, 65.0, self._made_good(me, bearing(ax - px, az - pz)))
                out["throttle"] = _clamp(0.5 + (fast - me.speed) * 0.1, 0.0, 1.0)
                return out
        if along < -300.0 or along < 200.0 and abs(side) > 40.0:       # missed it: round again
            self._final = None
            return c.autopilot(me, 65.0, me.yaw)
        off = _wrap(g["yaw"] - me.yaw)
        want = _clamp(_wrap(self._made_good(me, g["yaw"]) - _clamp(side * 0.3, -60.0, 60.0) - me.yaw), -60.0, 60.0)
        bank = _clamp(want * 1.5, -34.0, 34.0)
        if abs(off) > 30.0 or abs(side) > 90.0:         # still turning in: hold the height
            out = c.autopilot(me, 65.0, None)
            out["throttle"] = _clamp(0.5 + (fast - me.speed) * 0.1, 0.0, 1.0)
            out["roll"] = _clamp((bank - me.roll) / 12.0, -1.0, 1.0)
            return out
        floor = STRIP_HIGH if self.wheels else 0.0
        high = me.pos[1] - floor
        glide = max(0.0, along - 20.0) * 0.1
        if high < 7.0:                                  # the flare
            nose = -math.degrees((0.8 + 0.28 * max(0.0, high)) / max(10.0, me.speed))
            out = {"throttle": 0.0, "pitch": _clamp((nose - me.pitch) * 0.2, -1.0, 1.0)}
        else:
            nose = _clamp((glide - high) * 0.35 - 4.0, -9.0, 7.0)
            out = {"throttle": _clamp(0.3 + (1.35 * stall + 0.4 * gale - me.speed) * 0.12, 0.0, 1.0),
                   "pitch": _clamp((nose - me.pitch) * 0.12, -1.0, 1.0)}
        out["roll"] = _clamp((bank - me.roll) / 12.0, -1.0, 1.0)
        return out

    # ------------------------------------------------------------------ saved games
    def snapshot(self):
        """Plain data to carry on from: at the last island (or gate), with what's done."""
        return {"key": key(self.spec), "done": self.done, "home": self.home, "time": round(self.time, 1),
                "penalty": self.penalty, "missed": self.missed, "mishaps": self.mishaps, "gate": self.gate,
                "aboard": [p["aboard"] for p in self.people],
                "rivals": [[r.gate, r.done] for r in self.rivals]}

    def restore(self, s):
        self.done, self.home, self.time, self.gate = s["done"], s["home"], s["time"], s["gate"]
        self.penalty, self.missed, self.mishaps = s["penalty"], s["missed"], s["mishaps"]
        for p, up in zip(self.people, s["aboard"]):
            p["aboard"] = up
        self.aboard = sum(s["aboard"])
        for r, (gate, done) in zip(self.rivals, s["rivals"]):
            r.gate, r.done = gate, done
            r.me = self._at_gate(min(gate, len(self.gates)) - 1, r.lane)
        self.place()
        self._place = self.standing


def wind(spec):
    """(the bearing the wind comes from, metres a second): by hand, or from the seed and the sea."""
    if spec.get("wind"):
        return float(spec["wind"][0]) % 360.0, float(spec["wind"][1])
    return round(random.Random(f"voyage-wind-{spec['seed']}").uniform(0.0, 360.0)), WINDS[int(spec["sea"])]


def names(seed, n):
    """n names for islands (or rivals), no two alike."""
    from procibattle.names import Names
    namer, out = Names(int(seed), "flowing"), []
    while len(out) < n:
        w = namer.word().capitalize()
        if w not in out:
            out.append(w)
    return out


def key(spec):
    """What a saved game has to match to be carried on: everything but the words and the sky."""
    return json.dumps({k: v for k, v in spec.items() if k not in ("name", "intro", "sky", "weather", "traffic")},
                      sort_keys=True)
