"""The titan mode's rules (mode "titan"), without a window: its missions, and the fight in one.

    from andopy_gui.maker import project, titan
    st = project.titan_settings(p)                   # the game.json's "titan", defaults filled in
    b = titan.Battle(titan.mission(st, 0))           # the titan on its ground, the foes, the goal
    b.step(1 / 60, ahead=1.0, turn=0.0, fire=True)   # b.events says what happened; b.over at the end
    b.step(1 / 60, **b.helper())                     # or let the computer drive

A mission's goal is "waves" (beat them all), "defend" (and keep the place at base standing), "reach" (walk to each
mark in turn) or "destroy" (knock out the bunker on each mark). Where they are comes from the seed, or by hand:
"start": [x, z, heading], "base": [x, z] and "marks": [[x, z], ...] in metres. The ground is SIZE metres across,
its middle at 0, 0; +x is to the left of +z, headings grow to the left (turn is + to the right all the same).

The waves come from the seed ("waves": how many) or by hand ("wave_list": [{"tank": 4, "bomber": 1}, ...]).
Titan Command (titan_play.Command) plays an endless mission: endless=True.
"""

import json
import math
import random

GOALS = ("waves", "defend", "reach", "destroy")
GOAL_NAMES = {"waves": "Beat every wave", "defend": "Defend a place", "reach": "Walk to every mark",
              "destroy": "Destroy every bunker"}
LANDS = {"hills": 56.0, "plains": 14.0, "mountains": 190.0, "canyon": 110.0, "dunes": 26.0, "tundra": 40.0,
         "swamp": 8.0}                              # style: metres from its lowest to its highest point
LAND_NAMES = {"hills": "Hills", "plains": "Plains", "mountains": "Mountains", "canyon": "Canyon lands",
              "dunes": "Dunes", "tundra": "Tundra", "swamp": "Swamp"}
BASES = ("fort", "works", "power", "depot")
BASE_NAMES = {"fort": "a fort", "works": "a factory", "power": "a power station", "depot": "a depot"}
CELLS, CELL = 96, 50.0
SIZE = CELLS * CELL
EDGE = SIZE / 2 - 150.0                             # nobody walks past this
PACE = 2.5      # the walk clip played this much faster (and the titan as much faster): its feet stay planted

# height (m), walk (the clip's own m/s), turn (degrees a second), hull, damage and reload of the guns, stomp damage
TITANS = {
    "warden": dict(height=139.9, walk=5.586, turn=14.0, hull=100.0, damage=2.0, reload=2.2, stomp=4.0),
    "bastion": dict(height=250.8, walk=6.396, turn=10.0, hull=170.0, damage=4.0, reload=3.4, stomp=6.0),
    "paladin": dict(height=100.0, walk=4.561, turn=18.0, hull=110.0, damage=2.0, reload=2.0, stomp=7.0),
    "seraph": dict(height=109.2, walk=4.784, turn=22.0, hull=80.0, damage=1.5, reload=1.3, stomp=3.0),
    "ark": dict(height=137.4, walk=9.787, turn=11.0, hull=140.0, damage=2.0, reload=1.8, stomp=5.0),
    "drake": dict(height=70.8, walk=7.561, turn=24.0, hull=90.0, damage=2.0, reload=1.6, stomp=4.0),
}
# what comes for it: model, size (drawn this much bigger, to be seen from up there), health, speed (m/s), stand (it
# stops this far off), reach (and fires within this), damage, reload (seconds, from and to), fly (metres up)
FOES = {
    "striker": dict(model=("mech/walker", "striker"), size=3.0, health=3, speed=8, stand=260, reach=700, damage=4),
    "assault": dict(model=("mech/walker", "assault"), size=3.0, health=4, speed=6, stand=300, reach=700, damage=5),
    "raptor": dict(model=("mech/walker", "raptor"), size=3.0, health=3, speed=12, stand=220, reach=600, damage=4),
    "spider": dict(model=("mech/walker", "spider"), size=3.0, health=4, speed=8, stand=260, reach=650, damage=4),
    "crab": dict(model=("mech/walker", "crab"), size=3.0, health=5, speed=6, stand=240, reach=600, damage=4),
    "siege": dict(model=("mech/walker", "bombard"), size=4.5, health=9, speed=4.5, stand=620, reach=950, damage=8,
                  reload=(5.0, 8.0)),
    "tank": dict(model=("rts/tank", "heavy"), size=2.6, health=2, speed=11, stand=420, reach=750, damage=3,
                 reload=(3.5, 6.0)),
    "bomber": dict(model=("rts/plane", "bomber"), size=1.6, health=2, speed=55, stand=0, reach=130, damage=7,
                   fly=150.0),
    "rival": dict(model=("titan/colossus", "paladin"), size=1.0, health=45, speed=13, stand=300, reach=800, damage=9,
                  reload=(3.5, 5.0)),
    "bunker": dict(model=("military/building", "bunker"), size=5.0, health=10, speed=0, stand=0, reach=850, damage=5,
                   reload=(4.0, 7.0)),
}
FOE_NAMES = {"striker": "Strikers", "assault": "Assault walkers", "raptor": "Raptors", "spider": "Spiders",
             "crab": "Crabs", "siege": "Siege walkers", "tank": "Tanks", "bomber": "Bombers",
             "rival": "Rival titans", "bunker": "Bunkers"}
WALKERS = ("striker", "assault", "raptor", "spider", "crab")
COMERS = tuple(k for k in FOES if k != "bunker")    # what a wave can be made of
GUN_RANGE, GUN_CONE = 1400.0, 35.0                  # the guns find the nearest foe this near and this far round
SALVO, SALVO_CONE, SALVO_WAIT, SALVO_DAMAGE, SALVO_SPEED = 4, 60.0, 14.0, 1.5, 320.0
STOMP_WAIT, LULL, DOWN = 5.0, 5.0, 8.0              # seconds: between stomps, between waves, off its feet
HEAT_SHOT, HEAT_COOL, HEAT_CLEAR = 20.0, 8.0, 40.0  # each salvo of the guns heats them; at 100 they stop until 40
NEAR_MARK = 110.0


def settings(project):
    from andopy_gui.maker.project import titan_settings
    return titan_settings(project)


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _turn(a):
    return (a + 180.0) % 360.0 - 180.0


def mission(st, k):
    """Mission k as it's played: its titan is the game's, unless it has its own."""
    m = st["missions"][k]
    return dict(m, titan=st["titan"]) if m["titan"] == "auto" else m


# --------------------------------------------------------------------------- a mission's ground

_lands = {}


def land(style="hills", seed=0, natural=False):
    """The ground of a mission: a procibattle Landscape, SIZE metres across (kept; natural: at the style's own
    relief, a low one)."""
    from procibattle import landscape
    key = (style, int(seed), natural)
    if key not in _lands:
        kw = {} if natural else {"relief": LANDS[style]}
        _lands[key] = landscape.generate(style, int(seed), CELLS, CELL, **kw)
        while len(_lands) > 6:
            _lands.pop(next(iter(_lands)))
    return _lands[key]


def layout(spec):
    """Where a mission's things are, from the seed or by hand: {"start": [x, z, heading], "base": [x, z],
    "marks": [[x, z], ...]}."""
    rng = random.Random(f"titan-layout-{spec['seed']}")
    a = rng.uniform(0.0, 360.0)
    f = (math.sin(math.radians(a)), math.cos(math.radians(a)))
    goal = spec["goal"]
    base = [round(v * 200.0) for v in f]
    first = [round(-f[0] * 1100.0), round(-f[1] * 1100.0), round(a)]       # looking over the middle of the ground
    if goal == "defend":
        first = [round(base[0] - f[0] * 330.0), round(base[1] - f[1] * 330.0), round(a)]
    start = list(spec.get("start") or first)
    base = list(spec.get("base") or base)
    marks = spec.get("marks")
    if marks is None:
        x, z, way = start[0], start[1], start[2]
        marks = []
        for k in range(int(spec.get("count", 3))):
            for _ in range(40):                     # each a walk from the last, turning a little, within the ground
                b = way + rng.uniform(-55.0, 55.0)
                r = rng.uniform(560.0, 760.0)
                nx, nz = x + math.sin(math.radians(b)) * r, z + math.cos(math.radians(b)) * r
                if max(abs(nx), abs(nz)) < EDGE - 150.0:
                    break
                way += 60.0
            else:
                nx, nz = x * 0.5, z * 0.5
            x, z, way = nx, nz, b
            marks.append([round(x), round(z)])
    return {"start": start, "base": base, "marks": [list(m) for m in marks]}


def waves(spec):
    """The waves of a mission: [{foe kind: how many}, ...], by hand or from the seed (each a little worse)."""
    if spec.get("wave_list"):
        return [{k: int(n) for k, n in w.items() if int(n) > 0} for w in spec["wave_list"]]
    out = []
    for k in range(int(spec["waves"])):
        out.append(wave(k + 1, random.Random(f"titan-wave-{spec['seed']}-{k}"), int(spec["waves"])))
    return out


def wave(k, rng, of=0):
    """Wave k (from 1), of so many (0: without end)."""
    out = {}
    for _ in range(2 + k):
        kind = rng.choice(WALKERS)
        if k > 1 and rng.random() < 0.25:
            kind = "tank"
        out[kind] = out.get(kind, 0) + 1
    if k >= 3 and k % 2 == 1:
        out["bomber"] = 1 + k // 4
    if k >= 4 and k % 2 == 0:
        out["siege"] = 1 + k // 6
    if of >= 5 and k == of or not of and k % 8 == 0:
        out = {"rival": 1, "tank": 2}
    return out


# --------------------------------------------------------------------------- the fight

class Foe:
    """Something that has come for the titan (or stands guard): kind (a key of FOES), x, z, y (how far off the
    ground), yaw, health, alive, aim ("titan" or "base")."""

    def __init__(self, kind, x, z, rng, toughness=1.0, aim="titan"):
        self.kind, self.x, self.z, self.aim = kind, float(x), float(z), aim
        self.spec = s = FOES[kind]
        self.y, self.size = float(s.get("fly", 0.0)), s["size"]
        self.yaw, self.alive = 0.0, True
        self.health = self.max_health = s["health"] * toughness
        self.t, self.dead_t = rng.random() * 4.0, 0.0
        self.reload = rng.uniform(2.0, 5.0)
        self.speed = s["speed"] * rng.uniform(0.85, 1.25)
        self.walking = False


class Battle:
    """A titan's fight (see the module doc): step(dt, ahead, turn, fire, salvo, stomp), then read events
    ([(what, details)]): wave, clear, shot, salvo, hit, kill, stomp, hurt, down, up, overheat, base_hit, mark.
    over is "won" or "lost" at the end. x, z, heading, hull, heat, foes, wave say how it stands."""

    def __init__(self, spec, endless=False):
        self.spec, self.endless = spec, endless
        self.kind = spec["titan"]
        self.stats = s = TITANS[self.kind]
        self.goal = "waves" if endless else spec["goal"]
        self.land = land(spec["land"], spec["seed"], natural=endless)
        self.rng = random.Random(f"titan-{spec['seed']}")
        where = {"start": [0.0, 0.0, 0.0], "base": [0.0, 0.0], "marks": []} if endless else layout(spec)
        self.x, self.z, self.heading = (float(v) for v in where["start"])
        self.base = tuple(where["base"]) if self.goal == "defend" else None
        self.marks = [tuple(m) for m in where["marks"]] if self.goal in ("reach", "destroy") else []
        self.mark = 0                                   # the next to walk to
        self.waves = None if endless else waves(spec)
        self.height, self.walk_speed = s["height"], s["walk"] * PACE
        self.max_hull = self.hull = s["hull"] * float(spec.get("hull", 1.0))
        self.max_base = self.base_health = 100.0
        self.toughness = float(spec.get("toughness", 1.0))
        self.lives = None if endless else int(spec.get("lives", 1))      # how often the crew can get it up again
        self.falls, self.kills, self.wave = 0, 0, 0
        self.unhurt, self.time, self.over = True, 0.0, None
        self.fire_t, self.salvo_t, self.stomp_t, self.down_t = 0.0, SALVO_WAIT, STOMP_WAIT, 0.0
        self.heat, self.hot = 0.0, False
        self.ahead = self.turning = 0.0
        self.foes, self.missiles, self.events = [], [], []
        self.wait = 0.0                                 # until the next wave
        if self.goal == "destroy":
            for x, z in self.marks:
                self.foes.append(Foe("bunker", x, z, self.rng, self.toughness))

    def event(self, what, **details):
        self.events.append((what, details))

    # -- where things are
    def ground(self, x, z):
        lim = self.land.extent * 0.5 - self.land.cell
        return float(self.land.height_at(_clamp(x, -lim, lim), _clamp(z, -lim, lim)))

    def forward(self):
        h = math.radians(self.heading)
        return math.sin(h), math.cos(h)

    def off(self, x, z):
        """(how far a place is, how many degrees off the bow: + to the left)."""
        dx, dz = x - self.x, z - self.z
        return math.hypot(dx, dz), _turn(math.degrees(math.atan2(dx, dz)) - self.heading)

    @property
    def reload(self):
        return self.stats["reload"]

    @property
    def stomp_reach(self):
        return 60.0 + self.height * 0.8

    def target(self):
        """The foe the guns are on: the nearest one ahead, or None."""
        best, bd = None, GUN_RANGE
        for e in self.foes:
            if e.alive:
                d, off = self.off(e.x, e.z)
                if d < bd and abs(off) < GUN_CONE:
                    best, bd = e, d
        return best

    def alive(self, kind=None):
        return [e for e in self.foes if e.alive and (kind is None or e.kind == kind)]

    @property
    def coming(self):
        """The foes still up that came in a wave."""
        return [e for e in self.foes if e.alive and e.kind != "bunker"]

    # -- the waves
    def spawn(self, kind, x=None, z=None, aim=None):
        """One more foe: at (x, z), or somewhere out over the hills."""
        if x is None:
            around = self.base or (self.x, self.z)
            k = len(self.foes)
            a = math.radians(self.heading + self.rng.uniform(-70, 70)) + (math.pi if k % 3 == 2 else 0.0)
            for _ in range(8):
                r = self.rng.uniform(700.0, 1000.0) * (1.25 if self.base else 1.0)
                x, z = around[0] + math.sin(a) * r, around[1] + math.cos(a) * r
                if max(abs(x), abs(z)) < EDGE:
                    break
                a += 0.8
            x, z = _clamp(x, -EDGE, EDGE), _clamp(z, -EDGE, EDGE)
        if aim is None:
            aim = "base" if self.base and self.rng.random() < 0.6 else "titan"
        e = Foe(kind, x, z, self.rng, self.toughness, aim)
        self.foes.append(e)
        return e

    def next_wave(self):
        self.wave += 1
        what = wave(self.wave, self.rng) if self.waves is None else self.waves[self.wave - 1]
        for kind, n in what.items():
            for _ in range(n):
                self.spawn(kind)
        self.wait = 0.0
        self.event("wave", wave=self.wave, count=sum(what.values()), foes=dict(what))

    @property
    def left(self):
        """How many waves are still to come (None: no end to them)."""
        return None if self.waves is None else len(self.waves) - self.wave

    # -- its weapons
    def fire(self):
        """The guns: at the nearest foe ahead, or the ground. False while they're loading or too hot."""
        if self.fire_t < self.reload or self.hot or self.down_t > 0 or self.over:
            return False
        self.fire_t = 0.0
        self.heat += HEAT_SHOT
        e = self.target()
        if e is not None:
            aim = (e.x, self.ground(e.x, e.z) + e.y + 6.0, e.z)
        else:
            fx, fz = self.forward()
            x, z = self.x + fx * 900.0, self.z + fz * 900.0
            aim = (x, self.ground(x, z), z)
        self.event("shot", aim=aim, foe=e)
        if e is not None:
            self.hit(e, self.stats["damage"], "guns")
        if self.heat >= 100.0:
            self.hot = True
            self.event("overheat")
        return True

    def salvo(self):
        """Missiles, at up to four foes ahead (or in the air, wherever they are)."""
        if self.salvo_t < SALVO_WAIT or self.down_t > 0 or self.over:
            return False
        seen = []
        for e in self.foes:
            if e.alive:
                d, off = self.off(e.x, e.z)
                if d < GUN_RANGE and (abs(off) < SALVO_CONE or e.y > 0):
                    seen.append((d, id(e), e))
        if not seen:
            return False
        self.salvo_t = 0.0
        seen.sort()
        for k in range(SALVO):
            d, _, e = seen[k % len(seen)]
            m = {"foe": e, "t": -0.15 * k, "time": 0.6 + d / SALVO_SPEED, "from": k}
            self.missiles.append(m)
        self.event("salvo", missiles=self.missiles[-SALVO:])
        return True

    def stomp(self):
        """Its foot comes down on whatever stands near."""
        if self.stomp_t < STOMP_WAIT or self.down_t > 0 or self.over:
            return False
        self.stomp_t = 0.0
        near = [e for e in self.foes if e.alive and not e.y and self.off(e.x, e.z)[0] < self.stomp_reach]
        self.event("stomp", foes=near)
        for e in near:
            self.hit(e, self.stats["stomp"], "stomp")
        return True

    def hit(self, e, damage, by):
        if not e.alive:
            return
        e.health -= damage
        self.event("hit", foe=e, by=by)
        if e.health <= 0:
            e.alive, e.dead_t = False, 0.0
            self.kills += 1
            self.event("kill", foe=e, by=by)

    def hurt(self, damage, foe=None):
        """The titan is hit."""
        if self.down_t > 0 or self.over:
            return
        self.hull -= damage
        self.unhurt = False
        self.event("hurt", damage=damage, foe=foe)
        if self.hull <= 0:
            self.hull, self.down_t = 0.0, 0.01
            self.falls += 1
            if self.lives is not None and self.falls > self.lives:
                self.ask(self._fallen, self._spared)
            else:
                self.event("down", last=False)

    ask = staticmethod(lambda die, live: die())          # the last of it: andopy_gui.prizes.death may be put here

    def _fallen(self):
        self.event("down", last=True)
        self.over = "lost"

    def _spared(self):
        """The crew get it up once more."""
        self.falls -= 1
        self.event("down", last=False)

    # -- each frame
    def step(self, dt, ahead=0.0, turn=0.0, fire=False, salvo=False, stomp=False):
        """dt seconds, with the pilot's levers: ahead and turn -1 to 1 (turn: + to the right)."""
        for e in self.foes:
            e.t += dt
            if not e.alive:
                e.dead_t += dt
        self.foes = [e for e in self.foes if e.alive or e.dead_t < 6.0]
        self.fire_t += dt
        self.ahead = self.turning = 0.0
        if self.over:
            return
        self.time += dt
        self.salvo_t += dt
        self.stomp_t += dt
        self.heat = max(0.0, self.heat - HEAT_COOL * dt)
        if self.hot and self.heat <= HEAT_CLEAR:
            self.hot = False
        if self.down_t > 0:                             # knocked down: the crew get it up again
            self.down_t += dt
            if self.down_t > DOWN:
                self.down_t, self.hull = 0.0, self.max_hull
                self.event("up")
        else:
            self._walk(dt, _clamp(ahead, -1.0, 1.0), _clamp(turn, -1.0, 1.0))
            if fire:
                self.fire()
            if salvo:
                self.salvo()
            if stomp:
                self.stomp()
        for m in self.missiles:
            m["t"] += dt
            if m["t"] >= m["time"]:
                self.hit(m["foe"], SALVO_DAMAGE, "missiles")
        self.missiles = [m for m in self.missiles if m["t"] < m["time"]]
        for e in self.foes:
            if e.alive and not self.over:
                self._foe(e, dt)
        if not self.over:
            self._goal(dt)

    def _walk(self, dt, ahead, turn):
        self.ahead, self.turning = ahead, turn
        self.heading = (self.heading - turn * self.stats["turn"] * dt) % 360.0   # right is +turn: headings fall
        if abs(ahead) > 0.15:
            v = self.walk_speed * (ahead if ahead > 0 else ahead * 0.5)
            fx, fz = self.forward()
            self.x = _clamp(self.x + fx * v * dt, -EDGE, EDGE)
            self.z = _clamp(self.z + fz * v * dt, -EDGE, EDGE)

    def _foe(self, e, dt):
        s = e.spec
        tx, tz = self.base if e.aim == "base" else (self.x, self.z)
        dx, dz = tx - e.x, tz - e.z
        dist = math.hypot(dx, dz) or 1e-3
        e.walking = False
        if e.y:                                         # flies over, bombs away, and comes round again
            want = math.degrees(math.atan2(dx, dz))
            off = _turn(want - e.yaw)
            if dist > 420.0 or abs(off) < 60.0:
                e.yaw += _clamp(off, -28.0 * dt, 28.0 * dt)
            h = math.radians(e.yaw)
            e.x += math.sin(h) * e.speed * dt
            e.z += math.cos(h) * e.speed * dt
            e.walking = True
        elif s["speed"]:
            e.yaw = math.degrees(math.atan2(dx, dz))
            if dist > s["stand"]:
                e.x += dx / dist * e.speed * dt
                e.z += dz / dist * e.speed * dt
                e.walking = True
        else:
            e.yaw += _clamp(_turn(math.degrees(math.atan2(dx, dz)) - e.yaw), -20.0 * dt, 20.0 * dt)
        e.reload -= dt
        if e.reload <= 0 and dist < s["reach"]:
            e.reload = self.rng.uniform(*s.get("reload", (3.0, 6.0)))
            if e.aim == "base":
                self.base_health = max(0.0, self.base_health - s["damage"] * 0.6)
                self.event("base_hit", foe=e, left=self.base_health / self.max_base)
                if self.base_health <= 0:
                    self.over = "lost"
            else:
                self.hurt(s["damage"], e)

    def _goal(self, dt):
        up, last = self.down_t <= 0, not self.endless and self.wave >= len(self.waves)
        if self.goal == "reach" and up and self.mark < len(self.marks):
            if self.off(*self.marks[self.mark])[0] < NEAR_MARK:
                self.mark += 1
                self.event("mark", mark=self.mark, left=len(self.marks) - self.mark)
                if self.mark >= len(self.marks):
                    self.over = "won"
                    return
                if not last:                            # each mark reached brings the next wave
                    self.next_wave()
                    return
        if self.goal == "destroy" and not self.alive("bunker"):
            self.over = "won"
            return
        if self.coming or not up:
            return
        if self.wave and self.wait <= 0.0:              # the wave's beaten: a lull, and the crew patch the hull
            self.wait = LULL
            self.event("clear", wave=self.wave, unhurt=self.unhurt, last=last)
            self.hull = min(self.max_hull, self.hull + 0.15 * self.max_hull)
            self.unhurt = True
            if last and self.goal in ("waves", "defend"):
                self.over = "won"
                return
        if last:
            return
        self.wait -= dt
        if self.wait <= 0.0:
            self.next_wave()

    def stars(self):
        """3 for never falling and keeping half the hull (and most of the place defended), 2 for never falling."""
        if self.over != "won":
            return 0
        if self.falls:
            return 1
        whole = self.hull >= 0.5 * self.max_hull and (self.base is None or self.base_health >= 0.6 * self.max_base)
        return 3 if whole else 2

    # -- the computer at the levers
    def helper(self):
        """The levers as a steady pilot would have them: step's arguments (tests, and trying a mission out)."""
        out = {"ahead": 0.0, "turn": 0.0, "fire": False, "salvo": False, "stomp": False}
        foes = sorted((self.off(e.x, e.z)[0] * (0.5 if e.aim == "base" else 1.0), id(e), e) for e in self.foes
                      if e.alive and not (e.kind == "bunker" and self.coming))
        goal = None
        if self.goal == "reach" and self.mark < len(self.marks):
            goal = self.marks[self.mark]
        if foes and (goal is None or foes[0][0] < 700.0):
            e = foes[0][2]
            d, off = self.off(e.x, e.z)
            out["turn"] = _clamp(-off / 12.0, -1.0, 1.0)
            out["fire"] = self.target() is not None and self.heat < 78.0
            out["salvo"] = len(foes) > 1 or e.max_health > 5
            out["stomp"] = d < self.stomp_reach and not e.y
            out["ahead"] = 1.0 if d > 600.0 and abs(off) < 40.0 else 0.0
        elif goal is not None:
            _, off = self.off(*goal)
            out["turn"] = _clamp(-off / 12.0, -1.0, 1.0)
            out["ahead"] = 1.0 if abs(off) < 50.0 else 0.0
        return out

    # -- saved games
    def snapshot(self):
        """Plain data to carry on from: the wave under way starts again."""
        under_way = bool(self.coming)
        bunkers = [[e.x, e.z, e.health] for e in self.alive("bunker")]
        return {"key": key(self.spec), "wave": self.wave - 1 if under_way else self.wave, "hull": round(self.hull, 1),
                "falls": self.falls, "kills": self.kills, "base": self.base_health, "mark": self.mark,
                "at": [round(self.x, 1), round(self.z, 1), round(self.heading, 1)], "bunkers": bunkers,
                "time": round(self.time, 1)}

    def restore(self, s):
        self.wave, self.falls, self.kills, self.mark = s["wave"], s["falls"], s["kills"], s["mark"]
        self.hull, self.base_health, self.time = max(s["hull"], 0.4 * self.max_hull), s["base"], s["time"]
        self.x, self.z, self.heading = s["at"]
        self.foes = [e for e in self.foes if e.kind != "bunker"]
        for x, z, health in s["bunkers"]:
            e = Foe("bunker", x, z, self.rng, self.toughness)
            e.health = health
            self.foes.append(e)
        self.wait = LULL if self.wave else 0.0


def key(spec):
    """What a saved game has to match to be carried on: everything but the words and the sky."""
    out = {k: v for k, v in spec.items() if k not in ("name", "intro", "sky", "weather", "decks")}
    return json.dumps(out, sort_keys=True)
