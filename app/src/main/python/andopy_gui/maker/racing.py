"""The racing mode's rules (mode "racing"), without a window: its tracks, and a race on one.

    from andopy_gui.maker import project, racing
    st = project.racing_settings(p)                  # the game.json's "racing", defaults filled in
    t = racing.track(st["tracks"][0])                # a procibattle.racetrack.Track
    m = racing.Meet(st, 0)                           # the grid, the lights, the race
    m.step(1 / 60, throttle=1.0, brake=0.0, steer=0.0)        # m.events says what happened; m.over at the end

A track is made from its style and seed, or from corners by hand ("corners": [[x, z, radius], ...] in metres, in
driving order; bake() fills them in from the seed). A season adds up the points of every track's last race.
"""

import json
import random

from procibattle import racetrack as RT
from andopy_gui.maker.together import number
from procibattle.sportstex import RACE_PAINTS

STYLES = tuple(RT.STYLES)
STYLE_NAMES = {"circuit": "Grand circuit", "street": "Street track", "oval": "Banked oval", "kart": "Kart track",
               "rally": "Dirt rally"}
CLASSES = tuple(RT.CLASSES)
CLASS_NAMES = {"formula": "Formula", "gt": "GT", "touring": "Touring", "stock": "Stock car", "kart": "Kart",
               "rally": "Rally"}
PACES = {"gentle": (0.55, 0.72), "easy": (0.78, 0.86), "normal": (0.85, 0.93), "hard": (0.92, 0.99)}
PAINTS = tuple(RACE_PAINTS)
GRIP = {"drizzle": 0.9, "rain": 0.8, "storm": 0.72, "snow": 0.58, "blizzard": 0.5, "hail": 0.75, "sandstorm": 0.85,
        "ashfall": 0.85, "leaves": 0.95}           # of the dry grip
MAX_RIVALS = 11
LAMP = 0.9                                          # seconds between the start lights
_tracks = {}


def settings(project):
    from andopy_gui.maker.project import racing_settings
    return racing_settings(project)


# --------------------------------------------------------------------------- tracks

def track_key(spec):
    keep = {k: spec.get(k) for k in ("style", "seed", "length", "corners")}
    return json.dumps(keep, sort_keys=True)


def track(spec):
    """The Track of a spec (kept: it isn't changed by racing). Raises ValueError for a layout that can't be raced
    on, saying why."""
    key = track_key(spec)
    if key not in _tracks:
        corners = spec.get("corners") or None
        _tracks[key] = RT.Track(spec["style"], int(spec["seed"]), 0 if corners else int(spec["length"]), corners)
        while len(_tracks) > 12:
            _tracks.pop(next(iter(_tracks)))
    return _tracks[key]


def build_args(spec):
    """What racing/track and racing/ground are built with for a spec: (variant, seed, params)."""
    corners = spec.get("corners") or ()
    return spec["style"], int(spec["seed"]), {"length": 0 if corners else int(spec["length"]), "corners": corners}


def bake(spec):
    """Gives a generated track its corners, to lay out by hand from there."""
    if not spec.get("corners"):
        spec["corners"] = [list(c) for c in track(spec).corners]


def car_class(spec):
    return spec["car"] if spec["car"] in CLASSES else RT.STYLE_CLASS[spec["style"]]


# --------------------------------------------------------------------------- racing

def rivals(st, spec, seed):
    """The rivals of a race: [{"name", "paint", "number", "skill"}]: the same drivers at every track, as good as
    the track's pace says, give or take a little on the day."""
    from procibattle.names import Names
    rng = random.Random(f"rivals-{st['seed']}")
    names, out, used = Names(int(st["seed"]), "flowing"), [], {"You"}
    paints = [p for p in PAINTS if p != st["paint"]]
    numbers = [k for k in range(1, 10) if k != int(st["number"])]
    rng.shuffle(paints)
    rng.shuffle(numbers)
    for k in range(MAX_RIVALS):
        name = names.word().capitalize()
        while name in used:
            name = names.word().capitalize()
        used.add(name)
        out.append({"name": name, "paint": paints[k % len(paints)], "number": numbers[k % len(numbers)],
                    "rank": rng.random()})
    out = out[:int(spec["rivals"])]
    day = random.Random(f"day-{seed}")
    lo, hi = PACES[spec["pace"]]
    for d in out:
        d["skill"] = min(1.0, max(0.3, lo + (hi - lo) * min(1.0, max(0.0, d["rank"] + day.uniform(-0.2, 0.2)))))
    return out


class Meet:
    """A race of the game: the grid (you start at the back), the five lights, then the race. step(dt, throttle,
    brake, steer, handbrake), then read events ([(what, details)]): lamp, go, lap, best, sector, place, hit, wrong_way,
    finish, rival_finish. me is the player's racetrack.Racer, racers every car, standings() the order.

    With friends (maker/together.py) people is [(id, name)], mine my id and hosting whether this program drives the
    computers' cars. owner[k] is then who drives racers[k], and cars of others are racetrack.FarRacers: report() is
    what to tell them about ours, heard(who, cars, time) what they say of theirs, and take_over(who) for a leaver."""

    def __init__(self, st, index, seed=0, people=None, mine=0, hosting=True):
        self.st, self.spec = st, st["tracks"][index]
        self.track = t = track(self.spec)
        self.kind, self.laps = car_class(self.spec), int(self.spec["laps"])
        self.grip = GRIP.get(self.spec["weather"], 1.0)
        rng = random.Random(f"meet-{seed}-{index}")
        field = rivals(st, self.spec, seed)
        you = {"name": "You", "paint": st["paint"], "number": int(st["number"])}
        self.owner = [0] * len(field) + [mine]
        if people is not None:
            field = field[:max(0, len(field) + 1 - len(people))]
            people = list(people)
            rng.shuffle(people)
            seats, names = sorted(who for who, _ in people), {d["name"] for d in field} | {"You"}
            self.owner = [0] * len(field)
            for who, name in people:
                k = seats.index(who)
                while name in names:                            # (two of a name)
                    name += "'"
                names.add(name)
                d = {"name": name, "paint": PAINTS[(PAINTS.index(you["paint"]) + k) % len(PAINTS)], "number": 1 + k}
                if who == mine:
                    you = dict(d, name="You")
                field.append(you if who == mine else d)
                self.owner.append(who)
            field.remove(you)
        n = len(self.owner)
        seat = n - 1 if people is None else [w for w, _ in people].index(mine) + n - len(people)
        field.insert(seat, you)
        self.racers, self.drivers, self.info, self.friends = [], [], {}, people is not None
        for k, (x, y, z, yaw) in enumerate(t.grid(n)):
            mine, d = k == seat, field[k]
            far = self.friends and not mine and ("skill" not in d or not hosting)
            r = (RT.FarRacer if far else RT.Racer)(t, self.kind, x, y, z, yaw, name=d["name"])
            r.spec = dict(r.spec, grip=r.spec["grip"] * self.grip)
            r.place = k + 1
            self.racers.append(r)
            self.info[id(r)] = d
            if not mine and not far:
                self.drivers.append(RT.Driver(t, r, skill=self._skill(d["skill"]), seed=seed * 31 + k))
        for d in self.drivers:
            d.others = self.racers
        self.me = self.racers[seat]
        self.helper = RT.Driver(t, self.me, skill=self._skill(1.0), seed=seed)
        self.race = RT.Race(t, self.racers, laps=self.laps)
        self.time, self.lights, self.started, self.finished, self.over = 0.0, 0, False, None, None
        self._go = 5 * LAMP + rng.uniform(0.6, 1.6)
        self.autoplay = False                         # the helper drives (tests, and past the flag)
        self.place, self.events = n, []

    def _skill(self, skill):
        """A driver's skill for the day's grip: the line's speeds are for the dry."""
        return max(0.0, ((0.62 + 0.38 * skill) * self.grip ** 0.5 - 0.62) / 0.38) if self.grip < 1 else skill

    def event(self, what, **details):
        self.events.append((what, details))

    def step(self, dt, throttle=0.0, brake=0.0, steer=0.0, hand=0.0):
        """dt seconds of the meeting, with the player's pedals, wheel and handbrake."""
        if self.over:
            return
        self.time += dt
        me = self.me
        if not self.started:
            lit = min(5, int(self.time / LAMP))
            if lit > self.lights:
                self.lights = lit
                self.event("lamp", lit=lit)
            if self.time >= self._go:
                self.lights, self.started = 0, True
                self.event("go")
            return
        if self.finished is not None or self.autoplay:
            throttle, brake, steer = self.helper.drive()
            hand = 0.0
        elif self.st.get("assist", True):               # braking help: the driver's brakes, never the throttle
            t_ai, b_ai, _ = self.helper.drive()
            if b_ai > 0.2 and me.speed > 12:
                brake, throttle = max(brake, b_ai * 0.8), min(throttle, t_ai)
        me.control(throttle, brake, steer, hand)
        for d in self.drivers:
            d.car.control(*d.drive())
        for r in self.racers:
            if r.far:                                           # (a pause here, or there, doesn't put it out)
                r.clock = self.race.time
        self.race.step(dt)
        for e in self.race.pop_events():
            self._race_event(e)
        if me.finished is None and me.place != self.place:
            ahead = next((r.name for r in self.racers if r.place == me.place - 1), "")
            self.event("place", place=me.place, was=self.place, ahead=ahead)
            self.place = me.place
        if self.finished is not None:
            self.finished += dt
            people = [r for r in self.racers if "skill" not in self.info[id(r)]]
            if self.race.over or (all(r.finished is not None for r in people) if self.friends
                                  else self.finished > 20.0):
                self.end()
        elif self.friends and self.race.over:                   # everybody else has been home a good while
            self.end()

    # ---- with friends
    def report(self):
        """The cars this program drives, for the others."""
        return [[k] + r.state() for k, r in enumerate(self.racers) if not r.far]

    def heard(self, who, cars, time):
        """What somebody says of the cars they drive. Raises for nonsense."""
        time = min(float(number(time, 0, 36000)), self.race.time + 1.0)
        for k, *state in cars[:len(self.racers)]:
            car = self.racers[number(k, 0, len(self.racers) - 1, True)]
            if not car.far or who not in (0, self.owner[k]) or len(state) != 13:
                continue
            for v in state[:8]:
                number(v, -5000, 5000)
            number(state[8], 0, self.laps, True)
            number(state[9], 0, 2, True)
            for v in state[10:]:
                if v is not None:
                    number(v, 0, 36000)
            car.tell(time, state)

    def take_over(self, who, hosting):
        """Somebody has left: the host's computer drives their car home. Returns the cars that have changed."""
        out = []
        for k, old in enumerate(self.racers):
            if self.owner[k] != who or old is self.me:
                continue
            self.owner[k] = 0
            self.info[id(old)].setdefault("skill", 0.8)
            if hosting and old.far:
                car = self.racers[k] = RT.take_over(old)
                car.spec = old.spec
                self.info[id(car)] = self.info[id(old)]
                self.race.racers = [car if r is old else r for r in self.race.racers]
                self.race.finished = [car if r is old else r for r in self.race.finished]
                d = RT.Driver(self.track, car, skill=self._skill(0.8), seed=k)
                self.drivers.append(d)
                out.append((old, car))
        for d in self.drivers:
            d.others = self.racers
        return out

    def _race_event(self, e):
        what, r = e[0], e[1]
        mine = r is self.me
        if what == "hit":
            self.event("hit", car=r, speed=e[2], mine=mine)
        elif what == "finish":
            if mine:
                self.finished = 0.0
            self.event("finish" if mine else "rival_finish", place=e[2], car=r)
        elif mine and what == "lap":
            self.event("lap", lap=e[2], time=e[3], left=self.laps - e[2])
        elif mine and what == "best":
            self.event("best", time=e[2])
        elif mine and what == "sector":
            self.event("sector", sector=e[2], time=e[3])
        elif mine and what == "wrong_way":
            self.event("wrong_way")

    def end(self):
        """The result is final: "won" if you finished high enough to go on."""
        if self.over is None:
            self.over = "won" if self.me.finished is not None and self.me.place <= int(self.st["qualify"]) else "lost"

    def standings(self):
        return self.race.standings() if self.started else sorted(self.racers, key=lambda r: r.place)

    def stars(self):
        """3 for winning, 2 for second, 1 for finishing high enough to go on."""
        return 0 if self.over != "won" else max(1, 4 - self.me.place)

    def points(self):
        """{driver: points} for the race's order."""
        pts = [int(v) for v in self.st["points"]]
        return {r.name: pts[k] if k < len(pts) else 0 for k, r in enumerate(self.standings())}

    def reset(self):
        """The player back on the middle of the track where they are, pointing the right way, stopped."""
        t, r = self.track, self.me
        x, y, z = t.point(r.s, 0.0)
        r.pos[:] = (x, y, z)
        r.yaw, r.vel[:], r.wrong = t.yaw(r.s), 0.0, 0.0
        r.index, r.s, r.lateral = t.locate((x, z), r.index)


def season_table(season):
    """[(driver, points)] of a season ({track: {driver: points}}), the leader first."""
    total = {}
    for pts in season.values():
        for who, n in pts.items():
            total[who] = total.get(who, 0) + n
    return sorted(total.items(), key=lambda kv: (-kv[1], kv[0] != "You", kv[0]))
