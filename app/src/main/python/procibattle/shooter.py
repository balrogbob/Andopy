"""A scrolling shooter's rules, with no drawing: ships, shots, waves, bosses, power-ups and the score.

The shoot-em-up kit (kits/shmup.py) has the models; this plays them. A run flies one of the kit's four ships
over the sea, a forest, a city and out into space, with waves made from the seed and a boss at each end:

    from procibattle import shooter
    run = shooter.Run(seed=3, ship="striker", level="normal")
    while run.state == "play":
        run.step(1 / 60, move=(dx, dz), fire=True, bomb=False, focus=False)
        for e in run.pop_events(): ...              # ("kill", "drone", x, z, 50), ("boss", "battleship")...

The field is flat: x across the way you fly (-HALF_W to HALF_W), z along it (-HALF_L, behind, to HALF_L,
ahead), in metres. scroll is how far the ground has gone by. Things in it are plain objects with x and z:
run.player, run.foes (run.boss is one of them), run.shots (yours), run.orbs (theirs) and run.items. The same seed
and the same steps give the same run. Mode "campaign" ends with the fourth boss; "endless" goes round
again, harder each time. run.save() is a dict of the run as it stood when its stage began, and Run.load() goes on
from there.

Scoring: a kill is worth its score times the multiplier, which gems and near misses (a "graze") raise and losing
a ship halves. autopilot(run) is a player of sorts: good enough to finish on easy, for tests and title screens.
"""

import math

from . import registry
from .kits.shmup import ENEMY_STATS, SHIP_STATS, SHIPS
from .kits.nature import rng_for

HALF_W, HALF_L = 10.0, 17.0
STAGES = ["ocean", "forest", "city", "space"]
STAGE_NAMES = {"ocean": "The Glass Sea", "forest": "Greenmantle", "city": "Cinder Quarter", "space": "The High Dark"}
BOSS_OF = {"ocean": "battleship", "forest": "serpent", "city": "fortress", "space": "mothership"}
BOSS_NAMES = {"battleship": "Grey Leviathan", "serpent": "Coilwyrm", "fortress": "The Anvil",
              "mothership": "Mother Hollow"}
LEVELS = {"easy": 0.7, "normal": 1.0, "hard": 1.6}
POOLS = {"ocean": ["drone", "fighter", "bomber", "kamikaze"], "forest": ["drone", "fighter", "saucer", "mine"],
         "city": ["fighter", "kamikaze", "bomber", "saucer"], "space": ["drone", "saucer", "mine", "fighter"]}
WAVE_GAP = 3.4                  # seconds between waves
SCROLL = 5.0                    # metres a second
MAX_POWER, MAX_SHIELD, MAX_BOMBS, MAX_MULT = 5, 3, 6, 8.0
EXTRA_LIFE = (100_000, 500_000)  # the first, then every so many
SAVED = ("seed", "ship", "level", "mode", "stage", "loop", "score", "lives", "bombs", "power", "shield", "speed",
         "mult", "kills", "next_life")

# formations: offsets (across, behind) of a wave's craft
FORMATIONS = {"line": [(-6, 0), (-2, 0), (2, 0), (6, 0)], "vee": [(0, 0), (-2, 2), (2, 2), (-4, 4), (4, 4)],
              "column": [(0, 0), (0, 3), (0, 6), (0, 9), (0, 12)],
              "arc": [(-6, 2), (-3, 0.5), (0, 0), (3, 0.5), (6, 2)], "pair": [(-3.5, 0), (3.5, 0)]}
FORMS_OF = {"drone": ["vee", "column", "arc"], "fighter": ["pair", "vee", "column"], "bomber": ["pair"],
            "kamikaze": ["line", "vee"], "saucer": ["pair", "line"], "mine": ["line", "arc"], "carrier": [None]}

# what a boss does in each phase, in turn
BOSS_PLANS = {"battleship": [("aimed", "fan"), ("aimed", "rain", "fan"), ("spiral", "aimed", "drones")],
              "serpent": [("fan", "charge"), ("ring", "charge", "spiral")],
              "fortress": [("aimed", "ring"), ("fan", "aimed", "drones"), ("spiral", "rain")],
              "mothership": [("ring", "aimed"), ("drones", "spiral"), ("rain", "ring"), ("spiral", "fan", "ring")]}
BOSS_BODY = {"battleship": [(0, -7, 1.6), (0, -4, 2.6), (0, 0, 2.9), (0, 4, 2.9), (0, 7, 2.5)],
             "fortress": [(0, 0, 5.2), (-5, -5, 1.5), (5, -5, 1.5), (-5, 5, 1.5), (5, 5, 1.5)],
             "serpent": [(0, 0, 1.6)], "mothership": [(0, 0, 8.4)]}
BOSS_HOLD = {"battleship": 9.0, "fortress": 10.0, "serpent": 9.0, "mothership": 11.0}
BOSS_WEAK = {"battleship": (0.0, 3.25, 1.5), "fortress": (0.0, 0.6, 1.6), "serpent": (0.0, -0.2, 1.5),
             "mothership": (0.0, 0.0, 2.6)}         # x, z, radius: hits here count half as much again
BOSS_HP = 3.2                                       # times what the kit's model says: a minute's fight or so
SEGMENTS = 10                                       # the serpent's


class Thing:
    """Something in the field: x, z and whatever else it was made with."""

    def __init__(self, x, z, **kw):
        self.x, self.z = float(x), float(z)
        self.__dict__.update(kw)


def segment_gap(k):
    """How far the serpent's segment k is from the one before it (the model's own spacing)."""
    return 1.4 if k == 0 else 1.75 * (1.0 - 0.06 * (k - 1))


def boss_model(kind):
    return registry.build("shmup/boss", kind)


def waves(stage, seed=0, loop=0):
    """The stage's waves: [{"at": seconds, "kind", "form": [(x, z), ...], "x", "drop"}, ...], then the boss's time."""
    rng = rng_for("shooter", stage, seed, loop)
    pool, out = POOLS[stage], []
    k = STAGES.index(stage)
    count = 16 + 2 * k
    for i in range(count):
        half = i == count // 2
        kind = "carrier" if half else pool[i] if i < 2 else rng.pick(pool)
        form = FORMATIONS.get(rng.pick(FORMS_OF[kind]), [(0, 0)])
        wide = max(abs(x) for x, _ in form)
        x = 0.0 if half else rng.uniform(-1.0, 1.0) * (HALF_W - 1.5 - wide)
        drop = "weapon" if i % 6 == 1 or half else rng.pick(["", "", "shield", "bomb", "speed", "coin"])
        if i == count - 2 and k in (1, 3):
            drop = "life"
        out.append({"at": round(2.0 + i * WAVE_GAP, 2), "kind": kind, "form": list(form), "x": x, "drop": drop})
    if stage != "space":                            # guns on the ground, carried past by it
        for _ in range(4 + 2 * k):
            out.append({"at": round(rng.uniform(6.0, count * WAVE_GAP - 6.0), 2), "kind": "turret_pod",
                        "form": [(0, 0)], "x": rng.uniform(-7.5, 7.5), "drop": ""})
    out.sort(key=lambda w: w["at"])
    return out, 2.0 + count * WAVE_GAP + 3.0


class Run:
    """One go at the game (see the module's doc)."""

    def __init__(self, seed=0, ship="interceptor", level="normal", mode="campaign", stage=0):
        if ship not in SHIPS or level not in LEVELS or mode not in ("campaign", "endless"):
            raise ValueError((ship, level, mode))
        speed, hitbox, _, bombs, shield = SHIP_STATS[ship]
        self.seed, self.ship, self.level, self.mode = int(seed), ship, level, mode
        self.stage, self.loop = int(stage), 0
        self.top_speed, self.hitbox, self.bombs_full = speed, hitbox, bombs
        self.score, self.lives, self.bombs, self.power, self.shield = 0, 3, bombs, 1, shield
        self.speed, self.mult, self.kills, self.next_life = 0, 1.0, 0, EXTRA_LIFE[0]
        self.events = []
        self.begin()

    # -- stages

    def begin(self):
        """Starts the stage: nothing in the air but you."""
        self.theme = STAGES[self.stage]
        self.rng = rng_for("shooter run", self.seed, self.stage, self.loop)
        self.waves, self.boss_at = waves(self.theme, self.seed, self.loop)
        self.state = "play"                         # play, clear (the stage is), won or over
        self.t = self.scroll = 0.0
        self.player = Thing(0.0, -HALF_L - 3.0, safe=2.0, bank=0.0, cool=0.0, missiles=0.0, bombing=0.0, dead=0.0)
        self.foes, self.shots, self.orbs, self.items = [], [], [], []
        self.boss, self.next_wave, self.grazes, self.squads = None, 0, 0, {}
        self._saved = self.save()
        self.events.append(("stage", self.theme))

    def next_stage(self):
        """On to the next stage (once state is "clear")."""
        self.stage += 1
        if self.stage == len(STAGES):
            self.stage = 0
            self.loop += 1
        self.begin()

    def save(self):
        """The run as its stage began, for Run.load()."""
        if getattr(self, "t", 0.0) > 0.0:
            return dict(self._saved)
        return {k: getattr(self, k) for k in SAVED}

    @classmethod
    def load(cls, data):
        run = cls(data["seed"], data["ship"], data["level"], data["mode"], data["stage"])
        for k in SAVED:
            setattr(run, k, data[k])
        run.events.clear()
        run.begin()
        return run

    @property
    def rank(self):
        """How hard things are: 1 is the first stage on normal."""
        return LEVELS[self.level] * (1.0 + 0.1 * self.stage + 0.35 * self.loop)

    def pop_events(self):
        out, self.events = self.events, []
        return out

    # -- a step

    def step(self, dt, move=(0.0, 0.0), fire=True, bomb=False, focus=False, nudge=None):
        """Moves everything on by dt seconds. move: (x, z), each -1 to 1, at the ship's own speed; nudge: metres to go
        this step instead (a finger or a mouse), at up to twice that speed."""
        if self.state != "play":
            return
        n = max(1, int(math.ceil(dt * 45.0 - 1e-6)))
        for k in range(n):
            part = (nudge[0] / n, nudge[1] / n) if nudge is not None else None
            self._step(dt / n, move, fire, bomb and k == 0, focus, part)
            if self.state != "play":
                break

    def _step(self, dt, move, fire, bomb, focus, nudge):
        self.t += dt
        self.scroll += SCROLL * dt * (0.35 if self.boss is not None else 1.0)
        self._fly(dt, move, focus, nudge)
        if self.player.dead <= 0:
            self._guns(dt, fire, focus)
            if bomb and self.bombs > 0 and self.player.bombing <= 0:
                self._bomb()
        self._arrive()
        for f in list(self.foes):
            self._foe(f, dt)
        self._move_shots(dt)
        self._move_orbs(dt)
        self._move_items(dt)
        self._touch()
        self.foes = [f for f in self.foes if f.hp > 0 and not f.gone]
        if self.score >= self.next_life:
            self.lives += 1
            self.next_life = EXTRA_LIFE[1] * (1 + self.next_life // EXTRA_LIFE[1])
            self.events.append(("extend",))

    # -- you

    ask = staticmethod(lambda die, live: die())     # the last ship's gone: a game may put a way to go on here

    def _fallen(self):
        self.state = "over"
        self.events.append(("over",))

    def _spared(self):
        self.lives = 1                                              # (and it flies in as any new one does)

    def clear_stage(self):
        """The stage is won, whatever's left of it."""
        for other in self.foes:
            other.gone = True
        self._clear_orbs()
        last = self.mode == "campaign" and self.stage == len(STAGES) - 1
        self.state = "won" if last else "clear"
        self.events.append(("won",) if last else ("clear", self.theme))

    def _fly(self, dt, move, focus, nudge):
        p = self.player
        p.safe, p.bombing = max(0.0, p.safe - dt), max(0.0, p.bombing - dt)
        if p.dead > 0:
            p.dead -= dt
            if p.dead <= 0:
                if self.lives <= 0:
                    p.dead = 1e-3                                   # (till it's been said which)
                    self.ask(self._fallen, self._spared)
                    return
                p.x, p.z, p.safe = 0.0, -HALF_L - 3.0, 3.0
            return
        top = self.top_speed * (1.0 + 0.08 * self.speed)
        if nudge is not None:
            dx, dz = nudge
            far, reach = math.hypot(dx, dz), top * 2.0 * dt
            if far > reach:
                dx, dz = dx * reach / far, dz * reach / far
        else:
            mx, mz = move
            n = max(1.0, math.hypot(mx, mz))
            k = top * dt * (0.45 if focus else 1.0) / n
            dx, dz = mx * k, mz * k
        if self.t < 1.2 or p.z < -HALF_L + 1.0:                     # flying in
            dz = max(dz, 7.0 * dt)
        p.x = max(-HALF_W + 0.8, min(HALF_W - 0.8, p.x + dx))
        p.z = min(HALF_L - 2.0, p.z + dz)
        if p.z > -HALF_L + 1.2:
            p.z = max(-HALF_L + 1.2, p.z)
        lean = max(-1.0, min(1.0, dx / max(1e-6, top * dt)))
        p.bank += (lean - p.bank) * min(1.0, dt * 9.0)

    def _guns(self, dt, fire, focus):
        p = self.player
        p.cool -= dt
        p.missiles -= dt
        if not fire or p.safe > 2.6:
            return
        n = self.power
        if p.cool <= 0:
            add = lambda x, a, dmg, kind, speed=34.0, pierce=False: self.shots.append(  # noqa: E731
                Thing(p.x + x, p.z + 1.2, vx=math.sin(a) * speed, vz=math.cos(a) * speed, dmg=dmg, kind=kind,
                      pierce=pierce, hit=None))
            tight = 0.4 if focus else 1.0
            if self.ship == "interceptor":
                for k in range(n + 1):
                    add((k - n / 2) * 0.55 * tight, 0.0, 1.0, "shot")
                p.cool = 0.1
            elif self.ship == "striker":
                k = (3, 3, 5, 5, 7)[n - 1]
                for i in range(k):
                    add((i - (k - 1) / 2) * 0.3, (i - (k - 1) / 2) * 0.13 * tight, (0.9, 1.2, 1.0, 1.25, 1.1)[n - 1],
                        "plasma")
                p.cool = 0.12
            elif self.ship == "gunship":
                k = 3 + n
                for i in range(k):
                    add((i - (k - 1) / 2) * 0.8 * tight, 0.0, 1.1, "shot", 30.0)
                p.cool = 0.16
            else:
                add(0.0, 0.0, 1.6 + 0.7 * n, "laser", 44.0, True)
                p.cool = 0.13
            self.events.append(("shot", self.ship))
        if n >= 3 and p.missiles <= 0:
            for side in (-1, 1):
                self.shots.append(Thing(p.x + side * 1.1, p.z, vx=side * 6.0, vz=9.0, dmg=3.0 + n, kind="missile",
                                        pierce=False, hit=None))
            p.missiles = 1.5 - 0.2 * (n - 3)
            self.events.append(("missile",))

    def _bomb(self):
        p = self.player
        self.bombs -= 1
        p.bombing, p.safe = 1.0, max(p.safe, 2.0)
        self.events.append(("bomb", p.x, p.z))
        self._clear_orbs()
        for f in list(self.foes):
            if abs(f.z) < HALF_L + 1 and f.hp > 0:
                self._hurt(f, 30.0 if f is not self.boss else 45.0)

    def _clear_orbs(self):
        for o in self.orbs[::3]:
            self.items.append(Thing(o.x, o.z, kind="score_gem", vx=0.0, vz=0.0, t=0.0, near=True))
        self.orbs = []

    def _struck(self):
        """Something has hit you."""
        p = self.player
        if p.safe > 0 or p.dead > 0:
            return
        if self.shield > 0:
            self.shield -= 1
            p.safe = 1.2
            self.events.append(("shield", p.x, p.z))
            return
        self.lives -= 1
        self.power, self.mult = max(1, self.power - 1), max(1.0, self.mult / 2)
        self.bombs = max(self.bombs, self.bombs_full)
        p.dead = 1.3
        self.orbs = []
        self.events.append(("lost", p.x, p.z))

    # -- them

    def _arrive(self):
        while self.next_wave < len(self.waves) and self.waves[self.next_wave]["at"] <= self.t:
            w = self.waves[self.next_wave]
            squad = self.next_wave
            self.next_wave += 1
            side = 1 if self.rng.random() < 0.5 else -1
            for x, back in w["form"]:
                self._spawn(w["kind"], w["x"] + x, HALF_L + 3.0 + back, side, squad)
            self.squads[squad] = [len(w["form"]), 0, w["drop"]]
        if self.boss is None and self.t >= self.boss_at and self.next_wave == len(self.waves) \
                and not any(f.kind != "turret_pod" for f in self.foes):
            self._boss()

    def _spawn(self, kind, x, z, side=1, squad=None):
        hp, score, speed, _ = ENEMY_STATS[kind]
        f = Thing(x, z, kind=kind, hp=hp * (0.8 + 0.2 * self.rank), score=score, speed=speed, t=0.0, side=side,
                  x0=x, cool=self.rng.uniform(0.6, 1.8), squad=squad, gone=False, flash=0.0, yaw=0.0, vx=0.0,
                  vz=0.0, aim=None,
                  r={"drone": 0.8, "fighter": 0.95, "bomber": 1.6, "turret_pod": 1.0, "kamikaze": 0.55,
                     "carrier": 2.4, "saucer": 1.2, "mine": 0.7}[kind])
        self.foes.append(f)
        return f

    def _foe(self, f, dt):
        if f.hp <= 0:
            return
        f.t += dt
        f.flash = max(0.0, f.flash - dt * 6.0)
        f.cool -= dt * (0.7 + 0.3 * self.rank)
        if f is self.boss:
            self._boss_step(f, dt)
            return
        p, kind, t = self.player, f.kind, f.t
        x, z = f.x, f.z
        if kind == "drone":
            f.z -= f.speed * dt
            f.x = f.x0 + math.sin(t * 1.7) * 2.4 * f.side
        elif kind == "fighter":                                     # in, round and away again
            if t < 1.9:
                f.z -= f.speed * 1.35 * dt
            else:
                a = min(math.pi, (t - 1.9) * 1.5)
                f.z += -math.cos(a) * f.speed * dt * (1.0 if a < math.pi else 1.4)
                f.x += math.sin(a) * f.speed * dt * (-f.side)
        elif kind == "bomber":
            f.z -= f.speed * dt
        elif kind == "kamikaze":                                    # waits, then comes straight at you
            if f.aim is None:
                f.z -= f.speed * dt if f.z > 11.0 else 0.5 * dt
                if t > 1.9 + 0.12 * abs(f.x0):
                    d = math.hypot(p.x - f.x, p.z - f.z) or 1.0
                    f.aim = ((p.x - f.x) / d, (p.z - f.z) / d)
                    self.events.append(("dive", f.x, f.z))
            else:
                f.x += f.aim[0] * f.speed * 1.15 * self._pace() * dt
                f.z += f.aim[1] * f.speed * 1.15 * self._pace() * dt
        elif kind == "saucer":
            f.z -= f.speed * 0.55 * dt
            f.x = f.x0 + (abs((t * 0.35 * f.side) % 2.0 - 1.0) * 2.0 - 1.0) * 3.0
        elif kind == "mine":
            f.z -= (f.speed + 1.6) * dt
            d = math.hypot(p.x - f.x, p.z - f.z)
            if 0 < d < 7.0:
                f.x += (p.x - f.x) / d * 1.2 * dt
        elif kind == "carrier":
            f.z -= (4.0 if f.z > 10.0 else 0.15 if t < 22.0 else 3.0) * dt
            f.x = f.x0 + math.sin(t * 0.5) * 3.0
        elif kind == "turret_pod":
            f.z -= SCROLL * dt * (0.35 if self.boss is not None else 1.0)
            f.yaw = math.atan2(f.x - p.x, f.z - p.z)
        f.vx, f.vz = (f.x - x) / dt, (f.z - z) / dt
        if kind in ("fighter", "kamikaze") and math.hypot(f.vx, f.vz) > 1.0:
            f.yaw = math.atan2(-f.vx, -f.vz)
        if f.z < -HALF_L - 4 or (t > 3 and (abs(f.x) > HALF_W + 6 or f.z > HALF_L + 16)):
            f.gone = True
        if f.cool <= 0 and -HALF_L + 4 < f.z < HALF_L + 1 and abs(f.x) < HALF_W + 1:
            self._foe_fire(f)

    def _pace(self):
        return 0.75 + 0.25 * self.rank

    def _orb(self, x, z, a, speed=8.0, kind="orb"):
        """A shot of theirs, at an angle a from straight back at you (0: along -z)."""
        s = speed * self._pace()
        self.orbs.append(Thing(x, z, vx=-math.sin(a) * s, vz=-math.cos(a) * s, kind=kind, r=0.22, grazed=False))

    def _at_you(self, x, z):
        return math.atan2(x - self.player.x, z - self.player.z)

    def _foe_fire(self, f):
        a, kind, u = self._at_you(f.x, f.z), f.kind, self.rng.uniform
        hard = self.rank
        if f.z < self.player.z + 2.5 and kind != "turret_pod":      # nothing shoots you in the back
            f.cool = 0.5
            return
        if kind == "drone":
            self._orb(f.x, f.z - 0.5, a, 7.5)
            f.cool = u(2.4, 4.0)
        elif kind == "fighter":
            for x in (-0.8, 0.8):
                self._orb(f.x + x, f.z - 1.0, a, 9.5, "needle")
            f.cool = u(1.6, 2.4)
        elif kind == "bomber":
            n = 5 if hard < 1.3 else 7
            for k in range(n):
                self._orb(f.x, f.z - 1.6, a + (k - (n - 1) / 2) * 0.24, 6.5, "amber")
            f.cool = u(1.7, 2.3)
        elif kind == "turret_pod":
            f.aim = (f.aim or 0) + 1
            self._orb(f.x - math.sin(f.yaw) * 1.1, f.z - math.cos(f.yaw) * 1.1, a, 8.0)
            f.cool = 0.22 if f.aim % 3 else u(1.8, 2.6)
        elif kind == "saucer":
            n = 8 if hard < 1.3 else 12
            for k in range(n):
                self._orb(f.x, f.z, 2 * math.pi * k / n + f.t, 6.0, "violet")
            f.cool = u(2.2, 3.0)
        elif kind == "carrier":
            f.aim = (f.aim or 0) + 1
            if f.aim % 3 == 0 and sum(x.kind == "drone" for x in self.foes) < 6:
                for x in (-0.9, 0.9):
                    self._spawn("drone", f.x + x * 2, f.z - 3.2, 1 if x > 0 else -1)
            else:
                for k in range(7):
                    self._orb(f.x, f.z - 3.0, (k - 3) * 0.2 + (0.1 if f.aim % 2 else 0.0), 7.0, "amber")
            f.cool = 1.5
        else:
            f.cool = 9.0
        self.events.append(("orb", f.x, f.z))

    # -- bosses

    def _boss(self):
        kind = BOSS_OF[self.theme]
        model = boss_model(kind)
        meta = model.meta
        hp = meta["hp"] * BOSS_HP * (0.75 + 0.25 * self.rank)
        guns = [Thing(p.offset[0], p.offset[2], hp=60.0 * self._pace(), r=0.95, name=name, flash=0.0)
                for name, p in model.parts.items() if name.startswith("turret_")]
        self.boss = Thing(0.0, HALF_L + 14.0, kind=kind, hp=hp, full=hp, score=meta["score"], r=0.0, t=0.0, cool=0.0,
                          squad=None, gone=False, flash=0.0, yaw=0.0, vx=0.0, vz=0.0, guns=guns, phase=0, act=0,
                          act_t=0.0, tick=0, ready=False, bend=[0.0] * SEGMENTS, rush=0.0)
        self.foes.append(self.boss)
        self.events.append(("boss", kind))

    def segments(self):
        """Where the serpent's segments are: [(x, z, radius), ...], head first."""
        b, out = self.boss, []
        x, z, a = b.x, b.z, b.yaw
        for k in range(SEGMENTS):
            gap = segment_gap(k)
            x, z = x + math.sin(a) * gap, z + math.cos(a) * gap
            a += b.bend[k]
            r = 1.0 - 0.06 * k
            out.append((x + math.sin(a) * 0.9 * r, z + math.cos(a) * 0.9 * r, r))
        return out

    def boss_circles(self):
        """The boss's body as circles: [(x, z, radius), ...]."""
        b = self.boss
        out = [(b.x + x, b.z + z, r) for x, z, r in BOSS_BODY[b.kind]]
        return out + self.segments() if b.kind == "serpent" else out

    def _boss_step(self, b, dt):
        hold = BOSS_HOLD[b.kind]
        if not b.ready:
            b.z += (hold - b.z) * min(1.0, dt * 1.5)
            b.ready = b.z < hold + 0.6
        else:
            wide = {"battleship": 5.0, "serpent": 6.5, "fortress": 2.0, "mothership": 1.5}[b.kind]
            b.act_t += dt
            if b.rush > 0:                                          # the serpent's charge down the field and back
                b.rush -= dt
                b.z = hold - math.sin((1.0 - b.rush / 2.6) * math.pi) * 20.0
            else:
                b.x += (math.sin(b.t * 0.55) * wide - b.x) * min(1.0, dt * 1.2)
                b.z += (hold + math.sin(b.t * 0.9) * 0.8 - b.z) * min(1.0, dt * 2.0)
            self._boss_acts(b)
        if b.kind == "serpent":
            for k in range(SEGMENTS):
                b.bend[k] = math.sin(b.t * 2.2 - k * 0.7) * 0.22
        for g in b.guns:
            g.flash = max(0.0, g.flash - dt * 6.0)
        phases = len(BOSS_PLANS[b.kind])
        phase = min(phases - 1, int((1.0 - b.hp / b.full) * phases))
        if phase > b.phase:
            b.phase, b.act, b.act_t, b.tick = phase, 0, -1.2, 0
            self._clear_orbs()
            self.items.append(Thing(b.x, b.z - 3, kind="weapon" if phase % 2 else "bomb", vx=0.0, vz=0.0, t=0.0,
                                    near=False))
            self.events.append(("phase", phase, b.x, b.z))

    def _boss_acts(self, b):
        """The boss's attacks, one after another: each fires on its own beat for a few seconds."""
        plan = BOSS_PLANS[b.kind][b.phase]
        act = plan[b.act % len(plan)]
        beat, lasts = {"aimed": (0.42, 4.2), "fan": (0.95, 4.0), "ring": (1.15, 4.6), "spiral": (0.1, 4.0),
                       "rain": (0.13, 4.0), "drones": (2.0, 4.0), "charge": (0.3, 2.8)}[act]
        beat /= 0.6 + 0.4 * self.rank
        if b.act_t > lasts:
            b.act, b.act_t, b.tick = b.act + 1, -0.8, 0
            return
        front = {"battleship": 8.5, "fortress": 5.5, "serpent": 1.8, "mothership": 7.0}[b.kind]
        while b.act_t >= b.tick * beat:
            k = b.tick
            b.tick += 1
            guns = [g for g in b.guns if g.hp > 0]
            if act == "aimed":
                if guns:
                    g = guns[k % len(guns)]
                    x, z = b.x + g.x, b.z + g.z
                    a = self._at_you(x, z)
                    for side in (-0.06, 0.06):
                        self._orb(x - math.sin(a) * 1.3, z - math.cos(a) * 1.3, a + side, 9.0, "needle")
                else:
                    self._orb(b.x, b.z - front, self._at_you(b.x, b.z - front), 8.5)
            elif act == "fan":
                a = self._at_you(b.x, b.z - front)
                n = 9 + 2 * b.phase
                for i in range(n):
                    self._orb(b.x, b.z - front, a + (i - (n - 1) / 2) * 0.19 + (0.095 if k % 2 else 0.0), 7.0, "amber")
            elif act == "ring":
                n = 18
                for i in range(n):
                    self._orb(b.x, b.z, 2 * math.pi * (i + 0.5 * (k % 2)) / n, 6.5, "violet")
            elif act == "spiral":
                for i in range(3):
                    self._orb(b.x, b.z, k * 0.21 * (1 if b.act % 2 else -1) + 2 * math.pi * i / 3, 6.8, "orb")
            elif act == "rain":
                self._orb(self.rng.uniform(-HALF_W, HALF_W), HALF_L + 1.0, 0.0, 9.0, "needle")
            elif act == "drones":
                kind = "drone" if k % 2 == 0 else "kamikaze"
                for x in (-7.0, 7.0):
                    self._spawn(kind, x, HALF_L + 3.0, 1 if x < 0 else -1)
            elif act == "charge" and k == 0:
                b.rush = 2.6
                self.events.append(("dive", b.x, b.z))
        if act != "drones" and b.tick % 4 == 0:
            self.events.append(("orb", b.x, b.z))

    # -- what flies, and what it hits

    def _move_shots(self, dt):
        keep = []
        for s in self.shots:
            if s.kind == "missile":                                 # turns to the nearest thing ahead
                best, to = 1e9, None
                for f in self.foes:
                    d = (f.x - s.x) ** 2 + (f.z - s.z) ** 2
                    if d < best and f.hp > 0 and abs(f.z) < HALF_L + 1:
                        best, to = d, f
                if to is not None:
                    d = math.sqrt(best) or 1.0
                    s.vx += ((to.x - s.x) / d * 24.0 - s.vx) * min(1.0, dt * 5.0)
                    s.vz += ((to.z - s.z) / d * 24.0 - s.vz) * min(1.0, dt * 5.0)
                else:
                    s.vz += 40.0 * dt
            s.x += s.vx * dt
            s.z += s.vz * dt
            if s.z < HALF_L + 2 and abs(s.x) < HALF_W + 3 and s.z > -HALF_L - 3 and not self._shot_hits(s):
                keep.append(s)
        self.shots = keep

    def _shot_hits(self, s):
        """Whether the shot is spent on something."""
        for f in self.foes:
            if f.hp <= 0 or f is s.hit:
                continue
            if f is self.boss:
                if self._hits_boss(s):
                    return True
                continue
            dx, dz = f.x - s.x, f.z - s.z
            if dx * dx + dz * dz < (f.r + 0.25) ** 2 and f.z < HALF_L + 1.5:
                self._hurt(f, s.dmg)
                self.events.append(("hit", s.x, s.z))
                if not s.pierce:
                    return True
                s.hit = f
        return False

    def _hits_boss(self, s):
        b = self.boss
        if not b.ready:
            return False
        for g in b.guns:
            if g.hp > 0 and math.hypot(b.x + g.x - s.x, b.z + g.z - s.z) < g.r + 0.2:
                g.hp -= s.dmg
                g.flash = 1.0
                self._hurt(b, s.dmg * 0.5)
                self.events.append(("hit", s.x, s.z))
                if g.hp <= 0:
                    self._gain(500, b.x + g.x, b.z + g.z)
                    self.events.append(("gun", b.x + g.x, b.z + g.z))
                return True
        x, z, r = BOSS_WEAK[b.kind]
        if math.hypot(b.x + x - s.x, b.z + z - s.z) < r + 0.2:
            self._hurt(b, s.dmg * 1.5)
            self.events.append(("weak", s.x, s.z))
            return True
        for cx, cz, cr in self.boss_circles():
            if math.hypot(cx - s.x, cz - s.z) < cr:
                # past the middle of its hull a shot has nothing left to reach: the weak point is over it, so
                # shots fly on over the hull towards that, and count for less where they end
                wx = abs(b.x + x - s.x)
                if wx < r and s.z < b.z + z:
                    return False
                self._hurt(b, s.dmg)
                self.events.append(("hit", s.x, s.z))
                return True
        return False

    def _hurt(self, f, dmg):
        f.hp -= dmg
        f.flash = 1.0
        if f.hp > 0:
            return
        f.hp = 0
        self.kills += 1
        self._gain(f.score, f.x, f.z)
        if f is self.boss:
            self.events.append(("bossdown", f.kind, f.x, f.z))
            self.score += 5000 * self.bombs + 10_000 * self.lives
            self.clear_stage()
            return
        self.events.append(("kill", f.kind, f.x, f.z, f.score))
        self.items.append(Thing(f.x, f.z, kind="score_gem", vx=0.0, vz=0.0, t=0.0, near=False))
        if f.kind == "mine":
            for k in range(6):
                self._orb(f.x, f.z, 2 * math.pi * k / 6, 5.0, "violet")
        squad = self.squads.get(f.squad)
        if squad is not None:
            squad[1] += 1
            if squad[1] == squad[0]:                                # the whole wave: what it carried is yours
                if squad[0] > 1:
                    self._gain(100 * squad[0], f.x, f.z)
                    self.events.append(("wave", f.x, f.z, squad[0]))
                if squad[2]:
                    self.items.append(Thing(f.x, f.z, kind=squad[2], vx=self.rng.uniform(-1.5, 1.5), vz=1.5, t=0.0,
                                            near=False))

    def _gain(self, score, x, z):
        self.score += int(score * int(self.mult))

    def _move_orbs(self, dt):
        p, keep = self.player, []
        for o in self.orbs:
            o.x += o.vx * dt
            o.z += o.vz * dt
            if abs(o.x) > HALF_W + 2 or abs(o.z) > HALF_L + 2:
                continue
            if p.dead <= 0:
                d = math.hypot(o.x - p.x, o.z - p.z)
                if d < o.r + self.hitbox and p.safe <= 0:
                    self._struck()
                    if p.dead > 0:
                        return                                      # (they're all gone with the ship)
                    continue
                past = (o.x - p.x) * o.vx + (o.z - p.z) * o.vz > 0      # a miss once it's going away again
                if d < 1.3 and past and not o.grazed and p.safe <= 0:
                    o.grazed = True
                    self.grazes += 1
                    self.score += 10 * int(self.mult)
                    self.mult = min(MAX_MULT, self.mult + 0.01)
                    self.events.append(("graze", o.x, o.z))
            keep.append(o)
        self.orbs = keep

    def _move_items(self, dt):
        p, keep = self.player, []
        for i in self.items:
            i.t += dt
            d = math.hypot(p.x - i.x, p.z - i.z)
            if p.dead <= 0 and (i.near or d < 3.6):                 # they come to you
                i.near = True
                k = min(1.0, 18.0 * dt / max(d, 1e-6))
                i.x, i.z = i.x + (p.x - i.x) * k, i.z + (p.z - i.z) * k
                if d < 0.9:
                    self._take(i.kind)
                    continue
            else:
                i.vx *= 1.0 - min(1.0, dt)
                i.vz += (-3.2 - i.vz) * min(1.0, dt * 1.2)
                i.x = max(-HALF_W + 1, min(HALF_W - 1, i.x + i.vx * dt))
                i.z += i.vz * dt
            if i.z > -HALF_L - 2:
                keep.append(i)
        self.items = keep

    def _take(self, kind):
        if kind == "score_gem":
            self.score += 50 * int(self.mult)
            self.mult = min(MAX_MULT, self.mult + 0.025)
        elif kind == "coin":
            self._gain(1000, 0, 0)
        elif kind == "weapon" and self.power < MAX_POWER:
            self.power += 1
        elif kind == "shield" and self.shield < MAX_SHIELD:
            self.shield += 1
        elif kind == "bomb" and self.bombs < MAX_BOMBS:
            self.bombs += 1
        elif kind == "speed" and self.speed < 4:
            self.speed += 1
        elif kind == "life":
            self.lives += 1
        else:
            self._gain(2000, 0, 0)                                  # full up: points instead
        self.events.append(("take", kind))

    def _touch(self):
        """Flying into things."""
        p = self.player
        if p.dead > 0 or p.safe > 0:
            return
        for f in self.foes:
            if f.hp <= 0 or f.kind == "turret_pod":
                continue
            if f is self.boss:
                if any(math.hypot(x - p.x, z - p.z) < r * 0.9 + self.hitbox for x, z, r in self.boss_circles()):
                    self._struck()
                    return
            elif math.hypot(f.x - p.x, f.z - p.z) < f.r * 0.8 + self.hitbox:
                self._hurt(f, 15.0)
                self._struck()
                return


def autopilot(run):
    """What a careful player would do now: {"move", "fire", "bomb", "focus"} for run.step()."""
    p, best, go = run.player, -1e9, (0.0, 0.0)
    speed = run.top_speed
    goal = None
    for i in run.items:
        if i.kind != "score_gem" and i.z < 6:
            goal = (i.x, i.z)
    if goal is None:
        if run.boss is not None:
            wx = run.boss.x + BOSS_WEAK[run.boss.kind][0]
            goal = (wx, -10.0)
        else:
            ahead = [f for f in run.foes if f.hp > 0 and p.z + 3 < f.z < HALF_L]
            t = min(ahead, key=lambda f: abs(f.x - p.x) + 0.2 * f.z, default=None)
            goal = (t.x if t is not None else 0.0, -10.0)
    near = [(o.x, o.z, o.vx, o.vz, o.r) for o in run.orbs if abs(o.x - p.x) < 9 and abs(o.z - p.z) < 10]
    near += [(f.x, f.z, f.vx, f.vz, f.r) for f in run.foes
             if f is not run.boss and f.kind != "turret_pod" and abs(f.z - p.z) < 12]
    hulls = run.boss_circles() if run.boss is not None else []
    for k in range(17):
        a, s = 2 * math.pi * (k % 8) / 8, 0.0 if k == 16 else 1.0 if k < 8 else 0.45
        mx, mz = math.cos(a) * s, math.sin(a) * s
        score = 0.0
        for t in (0.12, 0.25, 0.4, 0.6, 0.85):
            x = max(-HALF_W + 0.8, min(HALF_W - 0.8, p.x + mx * speed * min(t, 0.4)))
            z = max(-HALF_L + 1.2, min(4.0, p.z + mz * speed * min(t, 0.4)))
            for ox, oz, vx, vz, r in near:
                d = math.hypot(ox + vx * t - x, oz + vz * t - z) - r - run.hitbox
                if d < 0.9:
                    score -= (0.9 - d) * (30.0 if d > 0.12 else 160.0) * (1.1 - t)
            for ox, oz, r in hulls:
                if math.hypot(ox - x, oz - z) < r + 1.5:
                    score -= 60.0
        score -= math.hypot(x - goal[0], z - goal[1]) * 0.5
        if score > best:
            best, go = score, (mx, mz)
    danger = sum(1 for ox, oz, _, _, r in near if math.hypot(ox - p.x, oz - p.z) < r + 1.4)
    return {"move": go, "fire": True, "bomb": best < -60.0 and danger >= 2 and p.safe <= 0, "focus": False}
