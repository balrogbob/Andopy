"""The climbing mode's rules (mode "climb"), over procibattle's crag: each stage is a cliff to climb by hand, with a
bell at the top of it. It's played in a headset only.

    st = climb.settings(project)                # the project's "climb" part, defaults filled in
    spec = st["climbs"][0]                      # one climb: project.DEFAULTS_CLIMB_CLIMB says what it may have
    c = climb.wall(spec)                        # a procibattle.crag.Crag
    run = climb.Run(spec, c)                    # how it's going: the clock, the hands, the last ledge, the crystals
    climb.stars(spec, run)                      # 1 to 3

There's a star for ringing the bell, one for doing it within par, and one for every crystal on the way (or for not
falling, where there are none). A climb may ask for more before the bell counts: crystals (need), no more than so many
falls (falls), or to be done in time (limit). A good hold can be held for ever; a small edge tires a hand (tires: how
fast, 1 as crag has it, 0 never), which gets its strength back on anything better. A fall ends at the last ledge.
"""
import json
import math

from andopy_gui.maker import project as proj
from procibattle import crag as C

PLAN = ("seed", "rock", "grade", "wide", "tall", "lean", "ledges", "bumps", "holds", "crystals")
HOURS = {"dawn": "Dawn", "day": "Day", "dusk": "Dusk", "overcast": "Under cloud", "night": "Night"}
MOST_TIME = 3600                                # seconds
REST = 2.5                                      # how much faster a hand rests than it tires
FALL = 2.6                                      # metres down before it's a fall
CRYSTAL = 0.24                                  # how near a hand has to come to one


def settings(project):
    return proj.climb_settings(project)


def plan(spec):
    """A climb's plan of its wall, as procibattle's crag has it."""
    return {k: spec[k] for k in PLAN}


def wall(spec):
    return C.Crag(plan(spec))


def key(spec):
    """What a saved climb has to have in common with this one to be gone on with."""
    return json.dumps(plan(spec), sort_keys=True)


def words(spec):
    n = int(spec["need"])
    out = f"Find {n} crystal{'s' if n > 1 else ''}, and ring the bell" if n else "Ring the bell at the top"
    if spec["limit"]:
        out += f" within {spec['limit'] // 60}:{spec['limit'] % 60:02d}"
    if spec["falls"]:
        out += f", falling {'twice' if spec['falls'] == 2 else 'once' if spec['falls'] == 1 else str(spec['falls'])}" \
               f"{' times' if spec['falls'] > 2 else ''} at the most"
    return out


def par(spec):
    """Seconds for the star."""
    usual = 25 + float(spec["tall"]) * (4.5 + 1.5 * int(spec["grade"]))
    return int(spec["par"]) or min(5 * round(usual / 5), int(spec["limit"]) or MOST_TIME)


class Run:
    """One go at a climb. took: seconds; got: which crystals; ledge: the last one stood on (0: the ground), and at:
    where; tired: how much each hand has left to lose, 0 to 1; state: "climbing", "won" or "lost" (why)."""

    def __init__(self, spec, crag, kept=None):
        self.spec, self.crag = spec, crag
        self.took, self.falls, self.got, self.ledge, self.high = 0.0, 0, set(), 0, 0.0
        self.tired, self.state, self.why = [0.0, 0.0], "climbing", ""
        self.started = False                    # (the clock's waiting for a hand on the rock)
        first = min(crag.holds, key=lambda h: h[1])[0] if crag.holds else 0.0
        edge = crag.p["wide"] / 2 - 0.4
        self.at = (max(-edge, min(edge, first)), 0.0, crag.out(first, 0.5) + 0.75)
        if kept is not None:
            self.took, self.falls, self.got = kept["took"], kept["falls"], set(kept["got"])
            self.ledge, self.at, self.high = kept["ledge"], tuple(kept["at"]), kept["high"]
            self.started = True

    def kept(self):
        return {"took": self.took, "falls": self.falls, "got": sorted(self.got), "ledge": self.ledge,
                "at": list(self.at), "high": self.high, "key": key(self.spec)}

    def step(self, dt, long=(None, None)):
        """dt seconds more; long: how long each hand could hang from what it holds, or None. The hands that have to
        let go."""
        if self.state != "climbing":
            return []
        self.started = self.started or any(q is not None for q in long)
        if self.started:
            self.took += dt
        if self.spec["limit"] and self.took >= self.spec["limit"]:
            self.state, self.why = "lost", "Out of time."
        out = []
        for i, q in enumerate(long):
            if q is None or math.isinf(q) or not self.spec["tires"]:
                self.tired[i] = max(0.0, self.tired[i] - dt * REST / C.LONG[1])
                continue
            other = long[1 - i]                 # (the other hand takes some of the weight)
            share = 1.0 if other is None else 0.6 if other <= q else 0.35
            self.tired[i] += dt * share * float(self.spec["tires"]) / q
            if self.tired[i] >= 1.0:
                self.tired[i] = 1.0
                out.append(i)
        return out

    def stood(self, p):
        """Standing at p: which ledge that is, if it's a new one, or None."""
        self.high = max(self.high, float(p[1]))
        n = 0
        for k, (y, _) in enumerate(self.crag.shelves):
            if abs(p[1] - y) < 0.12:
                n = k + 1
        if n < self.ledge or n == 0 and p[1] > 0.3:
            return None                         # (lower down than you've been, or on some knob of rock)
        new = n > self.ledge
        if new or n == 0 or abs(p[1] - self.crag.shelves[n - 1][0]) < 0.03:      # (not a foot already over the lip)
            self.at = tuple(float(q) for q in p)
        self.ledge = n
        return n if new else None

    def fell(self):
        """It was a fall: where it puts you."""
        self.falls += 1
        self.tired = [0.0, 0.0]
        if self.spec["falls"] and self.falls > self.spec["falls"] and self.state == "climbing":
            self.ask(self._fallen, self._spared)
        return self.at

    ask = staticmethod(lambda die, live: die())          # the last of it: andopy_gui.prizes.death may be put here

    def _fallen(self):
        self.state, self.why = "lost", "That was one fall too many."

    def _spared(self):
        self.falls -= 1

    def gem(self, k):
        """Where the crystal is."""
        x, y = self.crag.crystals[k]
        return x, y, self.crag.out(x, y) + 0.22

    def touch(self, p):
        """A hand is at p: the crystals it's just come to."""
        new = [k for k in range(len(self.crag.crystals)) if k not in self.got and math.dist(p, self.gem(k)) < CRYSTAL]
        self.got.update(new)
        return new

    def ring(self):
        """The bell's rung: whether that's the climb done."""
        if self.state == "climbing" and len(self.got) >= int(self.spec["need"]):
            self.state = "won"
        return self.state == "won"


def feats(spec, run):
    """[(what a star's for, whether it's got)]"""
    n, t = len(run.crag.crystals), par(spec)
    return [("The bell", run.state == "won"), (f"Within {t // 60}:{t % 60:02d}", run.state == "won" and run.took <= t),
            ("Every crystal" if n else "Never falling",
             run.state == "won" and (len(run.got) >= n if n else run.falls == 0))]


def stars(spec, run):
    return sum(got for _, got in feats(spec, run))


def problems(spec):
    """What's wrong with a climb: a list of lines."""
    out = C.problems(plan(spec))
    if spec["hour"] not in HOURS:
        out.append(f"hour should be one of {tuple(HOURS)}")
    for name, lo, hi in (("par", 0, MOST_TIME), ("limit", 0, MOST_TIME), ("falls", 0, 99), ("need", 0, 30),
                         ("tires", 0, 5)):
        if not isinstance(spec[name], (int, float)) or not lo <= spec[name] <= hi:
            out.append(f"{name} should be {lo} to {hi}")
    if not out and spec["crystals"] is not None and spec["need"] > len(spec["crystals"]):
        out.append(f"it needs {spec['need']} crystals, and there are {len(spec['crystals'])}")
    return out


def check(spec, made=None):
    """What would stop a climb being won, once the wall's made: a list of lines. made: its crag, if that's been made."""
    out = problems(spec)
    if out:
        return out
    c = made or wall(spec)
    high = c.climb()
    if high < c.top:
        out.append(f"there's no way up past {high:.1f} m: the next hold is out of reach")
    if spec["need"] > len(c.crystals):
        out.append(f"it needs {spec['need']} crystals, and there are {len(c.crystals)}")
    return out
