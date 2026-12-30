"""Fights between two, for games on an arcade.Board: the rules, the other one's wits, the rounds and the bars, for a
game drawn flat or one with depth.

    from andopy_gui import arcade, bout

    class Pier(bout.Bout):
        WHO = [bout.Fighter("Jory", special=bout.Move("dash", 0.2, 0.3, 0.3, 1.0, 14, kind="dash")), ...]
        def scene(self): ...                    # what's behind them
        def body(self, f): ...                  # one of them: f.x, f.y, f.side, f.clip, f.frame
        def portrait(self, who, x, y, chosen): ...

    board = arcade.Board("Pier Pressure", Pier, buttons={"a": "Punch", "b": "Kick", "x": "Special"})

Everything's in metres. a: a jab, and one after another a combination; towards them a cross; away from them (or down) an
uppercut, which lifts them. b: a kick; down, a sweep; towards somebody who's right there, a throw, and there's no
blocking that. x: their own special, when the bar under their name's full. Away from them blocks. With DEEP up and down
step round them, into the picture and out of it; without it up jumps and down ducks. Clips are procibattle's
(arcade.figure, arcade.facets). Nobody bleeds: they sit down, and see stars.

revive() and skip() are there, for the hub's prizes (andopy_gui.prizes). bot() plays it.
"""
import dataclasses
import math

from andopy_gui import arcade, rumble

__all__ = ["Move", "Fighter", "Bout", "MOVES"]


@dataclasses.dataclass
class Move:
    """clip; how long before it counts, while it does and after, in seconds; how far it reaches; what it does (of 100).
    high: "high", "low" or "throw". push, lift: what they're sent off with. go: how fast it carries whoever does it.
    kind, for a special: "shot" (something flies: shot is its name, for your drawing), "wave" (along the ground: jump
    it), "dash", "rise", "whirl" (three times) or "behind" (and there they are, behind you)."""
    clip: str
    start: float
    live: float
    rest: float
    reach: float
    hurt: float
    high: str = "high"
    push: float = 1.6
    lift: float = 0.0
    go: float = 0.0
    kind: str = ""
    shot: str = ""
    sound: str = "whoosh"
    pace: float = 18.0


MOVES = {"jab": Move("jab", 0.09, 0.09, 0.14, 0.92, 5, push=0.9),
         "cross": Move("cross", 0.16, 0.10, 0.24, 1.02, 9, push=2.2, go=0.8),
         "uppercut": Move("uppercut", 0.22, 0.12, 0.34, 0.82, 11, push=0.8, lift=4.3),
         "kick": Move("high_kick", 0.21, 0.10, 0.24, 1.12, 8, push=2.4),
         "sweep": Move("kick", 0.24, 0.10, 0.34, 1.08, 7, high="low", push=0.8, lift=1.6, pace=29.0),
         "air": Move("flying_kick", 0.08, 0.60, 0.05, 0.98, 9, push=2.4),
         "throw": Move("heave", 0.20, 0.08, 0.42, 0.80, 15, high="throw", push=3.2, lift=3.0)}
WEIGHT, LEAP, SPACE = 12.0, 5.0, 0.52                    # metres a second a second; ... ; how near two can be


@dataclasses.dataclass
class Fighter:
    """Somebody to choose. look: whatever your drawing wants to know. fast, strong: 1 is usual. say: one line."""
    name: str
    look: tuple = ()
    fast: float = 1.0
    strong: float = 1.0
    special: Move = None
    say: str = ""
    hue: tuple = (1.0, 0.8, 0.4)


class Body:
    """One of the two. x, z: where (z: into the picture), y: how high. side: 1 when towards the other's to the right.
    doing: "stand", "walk", "back", "step", "duck", "jump", "move", "block", "hurt", "air", "down", "rise", "won"."""

    def __init__(self, who, x, side):
        self.who, self.x, self.y, self.z, self.side = who, x, 0.0, 0.0, side
        self.vx = self.vy = self.vz = 0.0
        self.life, self.shown, self.full, self.wins = 100.0, 100.0, 0.4, 0
        self.doing, self.t, self.move, self.hits, self.stun = "stand", 0.0, None, 0, 0.0
        self.ax, self.az, self.juggled, self.chain, self.want, self.wait = side, 0.0, 0, 0, None, 0.0
        self.flash, self.safe, self.think = 0.0, 0.0, None

    def do(self, what):
        self.doing, self.t = what, 0.0

    @property
    def free(self):
        return self.doing in ("stand", "walk", "back", "step", "duck")

    @property
    def clip(self):
        d = self.doing
        if d == "move":
            return self.move.clip
        return {"walk": "advance", "back": "advance", "step": "advance", "hurt": "hit", "air": "die", "down": "die",
                "rise": "die", "won": "cheer", "duck": "crouch", "jump": "jump"}.get(d, "guard")

    @property
    def frame(self):
        d, t = self.doing, self.t
        if d == "move":                                  # (the clip's own contact, when it counts)
            return t * self.move.pace
        return {"walk": t * 15, "back": 800 - t * 15, "step": t * 18, "hurt": min(5, 1 + t * 12), "won": t * 12,
                "air": min(6, 2 + t * 9), "down": min(11, 6 + t * 14), "rise": max(0, 11 - t * 26),
                "jump": min(3, 1 + t * 4), "duck": 0, "block": 0}.get(d, t * 8)


class Bout(arcade.Go):
    """One go: whom you've chosen against all the others, the best of three each time. See the module."""
    WHO = ()
    DEEP = False
    WALL = 4.6                                           # metres: how far it goes each way
    RING = None                                          # or a radius, and out of it's out
    TIME = 60
    END = "THAT'S THAT"

    def __init__(self, b):
        super().__init__(b)
        self.goes, self.more = 1, 1e12
        self.stage, self.pick, self.chosen = 0, 0, None
        self.me = self.foe = None
        self.mode, self.t, self.shots, self.stop, self.slow = "choose", 0.0, [], 0.0, 0.0
        self.said, self.clock, self.combo, self.shake, self.stars = "", 0.0, [0, 0.0], 0.0, []
        self.perfects = 0

    # ----------------------------------------------------------------- for yours
    def scene(self):
        """What's behind them."""

    def body(self, f):
        """One of them."""

    def bodies(self):
        """Both of them, and what's in the air: whoever's hit, first."""
        for f in sorted((self.me, self.foe), key=lambda f: f.doing == "move"):
            self.body(f)

    def portrait(self, who, x, y, chosen):
        """One of them, to choose."""

    def happened(self, what, f):
        """"hit", "block", "ko", "match", "champion": for awards."""

    # ----------------------------------------------------------------- rounds
    def choose(self, i):
        self.chosen = self.WHO[i]
        others = [w for w in self.WHO if w is not self.chosen]
        self.ladder = others[:-1] + others[-1:]
        self.match()

    @property
    def level(self):
        """How good the other one is, 0 to 1."""
        return min(1.0, 0.10 + 0.10 * self.stage)

    def match(self):
        self.me = Body(self.chosen, -1.1, 1)
        self.foe = Body(self.ladder[self.stage % len(self.ladder)], 1.1, -1)
        self.round = 0
        self.next_round()
        self.board.music(f"music{self.stage % 2}", 0.3)

    def next_round(self):
        self.round += 1
        for f, x in ((self.me, -1.1), (self.foe, 1.1)):
            wins, full = f.wins, f.full
            f.__init__(f.who, x, 1 if x < 0 else -1)
            f.wins, f.full = wins, full
        self.shots, self.clock, self.mode, self.t = [], float(self.TIME), "ready", 0.0
        self.said = f"ROUND {self.round}" if self.round < 3 else "LAST ROUND"
        self.board.play("round")

    def revive(self):
        """Bought back with a nickel (andopy_gui.prizes): the same one again."""
        self.bought()
        self.match()

    def skip(self):
        """What the rainbow cube does: on to the next one."""
        if self.chosen is None:
            self.choose(self.pick)
        self.stage += 1
        self.match()

    # ----------------------------------------------------------------- 60 times a second
    def step(self, dt):
        b = self.board
        if self.tick(dt):
            return
        self.t += dt
        self.shake = max(0.0, self.shake - dt)
        if self.mode == "choose":
            n = len(self.WHO)
            if self.t < 0.25:
                return
            if "right" in b.pressed or "left" in b.pressed:
                self.pick = (self.pick + (1 if "right" in b.pressed else -1)) % n
                b.play("pick")
            if "a" in b.pressed or "start" in b.pressed or self.t > 25:
                b.play("chosen")
                self.choose(self.pick)
            return
        if self.stop > 0:                                # (a blow that landed holds everything still a moment)
            self.stop -= dt
            return
        if self.slow > 0:
            self.slow -= dt
            dt *= 0.3
        me, foe = self.me, self.foe
        on = self.mode == "fight"
        stick, pressed = b.stick, b.pressed
        self.acts(me, foe, stick[0] if on else 0.0, stick[1] if on else 0.0, pressed if on else (), dt)
        (sx, sy), pressed = self.wits(foe, me, self.level, dt) if on else ((0.0, 0.0), ())
        self.acts(foe, me, sx, sy, pressed, dt)
        for f, o in ((me, foe), (foe, me)):
            self.goes_on(f, o, dt)
        self.apart(dt)
        self.fly(dt)
        self.combo[1] -= dt
        if self.mode == "ready" and self.t > 1.5:
            self.mode, self.said, self.t = "fight", "GO!", 0.0
            b.play("go")
        elif self.mode == "fight":
            if self.t > 0.7:
                self.said = ""
            self.clock -= dt
            if self.clock <= 0:
                self.clock = 0.0
                self.ends(None if abs(me.life - foe.life) < 0.5 else me if me.life > foe.life else foe, "TIME!")
            elif self.RING:
                for f, o in ((me, foe), (foe, me)):
                    if math.hypot(f.x, f.z) > self.RING and self.mode == "fight":
                        f.life = 0.0
                        self.ends(o, "OUT OF THE RING!")
        elif self.mode == "over" and self.t > 3.4:
            if me.wins >= 2:
                self.beaten()
            elif foe.wins >= 2:
                if not self.spent():                     # (somebody's bought another go in the middle of it)
                    self.match()
            else:
                self.next_round()

    def beaten(self):
        self.happened("match", self.me)
        self.stage += 1
        self.won(5000, self.board.size[0] / 2, 90, (1.0, 0.9, 0.5))
        if self.stage % len(self.ladder) == 0:
            self.happened("champion", self.me)
            self.won(25000, self.board.size[0] / 2, 78, (1.0, 0.9, 0.5))
        self.match()

    def ends(self, winner, said):
        """The end of a round. winner: whose it is, or None: both of them."""
        if self.mode != "fight":
            return
        me, b = self.me, self.board
        self.mode, self.t, self.said, self.slow, self.shots = "over", 0.0, said, 0.9, []
        b.play("bell")
        for f in (self.me, self.foe):
            if winner in (f, None):
                f.wins += 1
        if winner is None and self.me.wins >= 2 and self.foe.wins >= 2:
            self.foe.wins = 1                            # (the player's, then)
        self.happened("ko", winner)
        if winner is me:
            self.won(1000 + 20 * int(self.clock) + 10 * int(me.life), b.size[0] / 2, 90)
            if me.life >= 100:
                self.perfects += 1
                self.said = "NOT A SCRATCH!"
                self.won(3000, b.size[0] / 2, 78)

    # ----------------------------------------------------------------- what each of them does
    def acts(self, f, o, sx, sy, pressed, dt):
        """The stick and the buttons, for one of them."""
        toward = sx * f.side
        if pressed:
            hit = next((k for k in ("x", "a", "b") if k in pressed), None)
            if hit:
                f.want, f.wait = hit, 0.16
        f.wait -= dt
        if f.wait <= 0:
            f.want = None
        f.block = toward < -0.35 and (f.free or f.doing == "block")
        if f.doing == "jump":
            if f.want in ("a", "b") and f.y > 0.15:
                self.starts(f, o, MOVES["air"])
            return
        ready = f.free or f.doing == "move" and f.hits and f.t > f.move.start + f.move.live and f.chain < 3 \
            and f.y == 0
        if f.want and ready:
            near = math.hypot(o.x - f.x, o.z - f.z)
            down = sy > 0.5
            if f.want == "x":
                if f.full < 1.0 or f.who.special is None:
                    f.want = None
                    return
                f.full, move = 0.0, f.who.special
            elif f.want == "a":
                move = MOVES["uppercut" if (toward < -0.35 or down and not self.DEEP) else "cross" if toward > 0.35
                             or f.doing == "move" and f.chain == 2 else "jab"]
            elif toward > 0.35 and near < 0.72 and o.free:
                move = MOVES["throw"]
            else:
                move = MOVES["sweep" if (toward < -0.35 if self.DEEP else down) else "kick"]
            f.chain = f.chain + 1 if f.doing == "move" else 0
            self.starts(f, o, move)
            return
        if not f.free:
            return
        was = f.doing
        if self.DEEP:
            now = "step" if abs(sy) > 0.5 else None
        else:
            if sy < -0.5 and was != "duck" or "up" in pressed:
                f.vy, f.vx = LEAP, toward * f.side * 1.9 * f.who.fast
                f.do("jump")
                self.board.play("jump", 0.4)
                return
            now = "duck" if sy > 0.5 else None
        if now is None:
            now = "walk" if toward > 0.3 else "back" if toward < -0.3 else "stand"
        v = {"walk": 1.75, "back": -1.35}.get(now, 0.0) * f.who.fast
        if self.DEEP:                                    # (along the line between them, and across it)
            d = max(0.01, math.hypot(o.x - f.x, o.z - f.z))
            ax, az = (o.x - f.x) / d, (o.z - f.z) / d
            f.ax, f.az = ax, az
            step = math.copysign(1.9 * f.who.fast, -sy) * f.side if now == "step" else 0.0
            f.vx, f.vz = ax * v - az * step, az * v + ax * step
        else:
            f.vx = v * f.side
        if now != was:
            f.do(now)

    def starts(self, f, o, move):
        f.want = None
        f.move, f.hits = move, 0
        air = f.y > 0
        f.do("move")
        if not air:
            f.vx = f.vz = 0.0
        d = max(0.01, math.hypot(o.x - f.x, o.z - f.z))
        f.ax, f.az = (o.x - f.x) / d, (o.z - f.z) / d    # (where they were: that's how to step round it)
        self.board.play(move.sound, 0.5, self.rng.uniform(0.92, 1.1))
        if move.kind == "rise":
            f.vy = 4.0
            f.safe = move.start

    def goes_on(self, f, o, dt):
        """What one of them's in the middle of."""
        f.t, f.flash = f.t + dt, max(0.0, f.flash - dt)
        f.safe = max(0.0, f.safe - dt)
        f.full = min(1.0, f.full + dt / 4.0)
        f.shown += (f.life - f.shown) * min(1.0, dt * 3)
        off = self.RING and self.mode == "over" and math.hypot(f.x, f.z) > self.RING       # (off the edge, then)
        if off and f.doing != "air":
            f.do("air")
        if f.y > 0 or f.vy > 0 or off:
            f.vy -= WEIGHT * dt
            f.y += f.vy * dt
            if f.y <= 0 and not off:
                f.y, f.vy = 0.0, 0.0
                if f.doing == "air":
                    f.do("down")
                    self.board.play("thud", 0.8)
                    self.shake = 0.15
                elif f.doing == "jump" or f.doing == "move" and f.move is MOVES["air"]:
                    f.vx = 0.0
                    f.do("stand")
        if f.doing == "move":
            m = f.move
            u = f.t - m.start
            f.vx = f.ax * m.go if 0 <= u <= m.live and m.go else f.vx if f.y > 0 else 0.0
            f.vz = f.az * m.go if 0 <= u <= m.live and m.go else 0.0
            if u >= 0 and not f.hits:
                if m.kind in ("shot", "wave"):
                    f.hits = 1
                    high, v = (1.05, 3.6) if m.kind == "shot" else (0.0, 3.0)
                    self.shots.append(dict(x=f.x + f.ax * 0.45, z=f.z + f.az * 0.45, y=high, vx=f.ax * v, vz=f.az * v,
                                           move=m, by=f, t=0.0))
                    self.board.play("shot", 0.7)
                elif m.kind == "behind":
                    f.hits = -1
                    self.stars.append([f.x, f.y + 0.9, f.z, 0.0, f.who.hue])
                    f.x, f.z = o.x + f.ax * 0.7, o.z + f.az * 0.7
                    f.ax, f.az = -f.ax, -f.az
                    if not self.DEEP:
                        f.x = max(-self.WALL, min(self.WALL, f.x))
                    self.board.play("shot", 0.7, 1.5)
            if u >= 0 and m.kind not in ("shot", "wave"):
                times = 3 if m.kind == "whirl" else 1
                part = min(times - 1, int(u / m.live * times)) if u <= m.live else times
                if part < times and (f.hits <= part if m.kind == "whirl" else f.hits <= 0):
                    if self.reaches(f, o, m):
                        f.hits = part + 1
                        self.lands(f, o, m, f.ax, f.az)
            if f.t > m.start + m.live + m.rest and f.y == 0:
                f.do("stand")
        elif f.doing in ("hurt", "block") and f.t > f.stun:
            f.juggled = 0
            f.do("stand")
        elif f.doing == "down" and f.t > 0.75 and (f.life > 0 and self.mode != "over"):
            f.do("rise")
            f.safe = 0.9
        elif f.doing == "rise" and f.t > 0.42:
            f.juggled = 0
            f.do("stand")
        if self.mode == "over" and f.free and self.t > 1.2 and f.life >= o.life:
            f.do("won")
        if f.doing in ("hurt", "block", "down"):
            f.vx -= f.vx * min(1.0, 6 * dt)
            f.vz -= f.vz * min(1.0, 6 * dt)
        f.x, f.z = f.x + f.vx * dt, f.z + f.vz * dt
        if not self.RING:
            f.x = max(-self.WALL, min(self.WALL, f.x))
        if not self.DEEP and (f.free or f.doing == "block") and o.x != f.x:
            f.side = 1 if o.x > f.x else -1

    def reaches(self, f, o, m):
        if o.safe or o.doing in ("down", "rise", "won") or m.high == "throw" and (o.y > 0 or not o.free
                                                                                  and o.doing != "block"):
            return False
        dx, dz = o.x - f.x, o.z - f.z
        ahead, off = dx * f.ax + dz * f.az, abs(dz * f.ax - dx * f.az)
        if not self.DEEP:
            if abs(o.y - f.y) > (1.1 if m.high != "low" else 0.25):
                return False
            if o.doing == "duck" and m.high == "high" and f.y == 0 and m.clip in ("jab", "cross", "high_kick"):
                return False
        return -0.2 < ahead < m.reach + 0.12 and off < 0.34

    def lands(self, f, o, m, ax, az):
        """A blow gets there."""
        b = self.board
        low = m.high == "low" and not self.DEEP
        hurt = m.hurt * f.who.strong * (1.0 if f is self.me else 0.65 + 0.5 * self.level)
        at = (o.x - ax * 0.15, o.y + (0.35 if m.high == "low" else 1.15), o.z - az * 0.15)
        if o.block and o.y == 0 and m.high != "throw" and (not low or o.doing == "duck"):
            o.do("block")
            o.stun = 0.18 + hurt * 0.008
            o.vx, o.vz = ax * m.push * 0.9, az * m.push * 0.9
            if m.kind:
                o.life = max(1.0, o.life - hurt * 0.15)
            b.play("block", 0.7)
            self.stars.append([*at, 0.0, (0.6, 0.8, 1.0)])
            self.stop = 0.03
            self.happened("block", o)
            return
        o.juggled += 1
        o.life = max(0.0, o.life - hurt * max(0.35, 1.0 - 0.18 * (o.juggled - 1)))
        o.full = min(1.0, o.full + hurt * 0.012)
        o.flash = 0.1
        self.stars.append([*at, 0.0, (1.0, 0.85, 0.35)])
        b.play("hit" if hurt < 8.5 else "hard", 0.9, self.rng.uniform(0.92, 1.08))
        self.stop = 0.045 if hurt < 8.5 else 0.085
        self.shake = 0.0 if hurt < 8.5 else 0.12
        o.vx, o.vz = ax * m.push, az * m.push
        if m.lift or o.y > 0 or o.life <= 0:
            o.vy = max(2.4, m.lift * (1.0 if o.juggled < 4 else 0.5)) if o.life > 0 else 3.4
            o.y = max(o.y, 0.01)
            o.do("air")
            if o.juggled > 4:
                o.safe = 1.0
        else:
            o.stun = 0.20 + hurt * 0.014
            o.do("hurt")
        if f is self.me:
            self.combo = [self.combo[0] + 1 if self.combo[1] > 0 else 1, 1.1]
            n = self.combo[0]
            self.score += int(hurt * 10) * n
            if b.state == "play" and hurt > 8.5:
                rumble.play("crash", 0.4)
        elif b.state == "play":
            rumble.play("hurt")
        self.happened("hit", f)
        if o.life <= 0:
            self.ends(f, "OUT!")

    def apart(self, dt):
        """Nobody stands where somebody else is."""
        a, c = self.me, self.foe
        if a.y > 1.0 or c.y > 1.0 or "down" in (a.doing, c.doing):
            return
        dx, dz = c.x - a.x, c.z - a.z
        d = math.hypot(dx, dz)
        if d < SPACE:
            if d < 1e-3:
                dx, dz, d = a.side, 0.0, 1.0
            k = (SPACE - d) / 2
            for f, s in ((a, -1), (c, 1)):
                f.x, f.z = f.x + dx / d * k * s, f.z + dz / d * k * s
                if not self.RING:
                    f.x = max(-self.WALL, min(self.WALL, f.x))

    def fly(self, dt):
        for q in self.stars:
            q[3] += dt
        self.stars = [q for q in self.stars if q[3] < 0.28]
        for s in self.shots:
            s["t"] += dt
            s["x"], s["z"] = s["x"] + s["vx"] * dt, s["z"] + s["vz"] * dt
            f, o = s["by"], self.foe if s["by"] is self.me else self.me
            wave = s["move"].kind == "wave"
            if math.hypot(o.x - s["x"], o.z - s["z"]) < 0.36 and not o.safe and o.doing not in ("down", "rise") \
                    and (o.y < (0.3 if wave else 1.1)) and not (o.doing == "duck" and not wave):
                v = math.hypot(s["vx"], s["vz"])
                self.lands(f, o, s["move"], s["vx"] / v, s["vz"] / v)
                s["t"] = 99
        mine = [s for s in self.shots if s["by"] is self.me]
        for a in mine:                                   # (two that meet are both spent)
            for c in self.shots:
                if c["by"] is not self.me and math.hypot(a["x"] - c["x"], a["z"] - c["z"]) < 0.3:
                    a["t"] = c["t"] = 99
                    self.stars.append([a["x"], 1.0, a["z"], 0.0, (1.0, 1.0, 1.0)])
        self.shots = [s for s in self.shots if s["t"] < 2.6]

    # ----------------------------------------------------------------- how somebody plays by themselves
    def wits(self, f, o, level, dt):
        """What it does next, as a stick and buttons. level: 0 to 1."""
        rng = self.rng
        k = f.think = f.think or dict(t=0.0, stick=(0.0, 0.0), press=(), seen=None)
        k["t"] -= dt
        press, k["press"] = k["press"], ()
        dx, dz = o.x - f.x, o.z - f.z
        d = math.hypot(dx, dz)
        coming = o.doing == "move" and o.t < o.move.start + o.move.live and d < o.move.reach + 0.45
        shot = next((s for s in self.shots if s["by"] is o and math.hypot(s["x"] - f.x, s["z"] - f.z) < 1.3), None)
        if (coming or shot) and k["seen"] is not (o.move if coming else shot):
            k["seen"] = o.move if coming else shot
            if rng.random() < 0.10 + 0.72 * level:       # (sees it coming)
                if shot and not self.DEEP and rng.random() < 0.5:
                    k["stick"], k["t"] = (f.side * 1.0, -1.0), 0.1
                elif self.DEEP and rng.random() < 0.4:
                    k["stick"], k["t"] = (0.0, rng.choice((-1.0, 1.0))), 0.3
                elif self.RING and math.hypot(f.x, f.z) > self.RING * 0.8:
                    k["stick"], k["t"] = (0.0, rng.choice((-1.0, 1.0))), 0.3
                else:
                    low = coming and o.move.high == "low" and not self.DEEP
                    k["stick"], k["t"] = (-f.side * 1.0, 1.0 if low else 0.0), 0.34
                return k["stick"], ()
        elif not coming and not shot:
            k["seen"] = None
        if k["t"] > 0:
            return k["stick"], press
        k["t"] = rng.uniform(0.7, 1.3) * (0.42 - 0.24 * level)
        way = f.side * 1.0
        out = o.doing in ("down", "rise") or o.safe
        if self.RING and math.hypot(f.x, f.z) > self.RING * 0.72 and d > 0.9:
            k["stick"] = (way, 0.0)
        elif out:
            k["stick"] = (0.0, 0.0) if d > 1.2 or rng.random() < level else (-way, 0.0)
        elif d > 1.9:
            if f.full >= 1.0 and f.who.special.kind in ("shot", "wave", "behind", "dash") and rng.random() < 0.55:
                k["stick"], k["press"] = (0.0, 0.0), ("x",)
            elif not self.DEEP and rng.random() < 0.12:
                k["stick"] = (way, -1.0)
            else:
                k["stick"] = (way, 0.0)
        elif d > 1.15:
            r = rng.random()
            if r < 0.5 + 0.2 * level:
                k["stick"] = (way, 0.0)
            elif r < 0.7 and f.full >= 1.0:
                k["press"] = ("x",)
            elif r < 0.85:
                k["stick"] = (0.0, rng.choice((-1.0, 1.0))) if self.DEEP else (way, -1.0 * (rng.random() < 0.4))
            else:
                k["stick"] = (-way, 0.0) if rng.random() < 0.6 else (0.0, 0.0)
        elif rng.random() < 0.35 + 0.6 * level:          # (near enough to do something about)
            r = rng.random()
            if o.doing == "air" and r < 0.8:
                k["stick"], k["press"] = (0.0, 0.0), ("a",)
            elif o.doing in ("back", "block") and r < 0.45 and d < 0.8:
                k["stick"], k["press"] = (way, 0.0), ("b",)
            elif f.hits and f.doing == "move":           # (it's going well: go on)
                k["stick"], k["press"] = (-way if r < 0.3 else 0.0, 0.0), ("a",) if r < 0.7 else ("b",)
            elif r < 0.12 and f.full >= 1.0:
                k["press"] = ("x",)
            else:
                k["stick"] = ((0.0, 0.0), (way, 0.0), (0.0, 0.0), (0.0, 1.0), (-way, 0.0))[int(r * 5)]
                k["press"] = ("a",) if rng.random() < 0.6 else ("b",)
        else:
            k["stick"] = (-way, 0.0) if rng.random() < 0.6 else (0.0, 0.0)
        return k["stick"], ()                            # (the stick first, the button with it a moment after)

    def bot(self):
        if self.mode == "choose":
            return (0.0, 0.0), {"a"} if self.t > 1.6 and self.t % 0.4 < 0.2 else set()
        if self.mode != "fight":
            return (0.0, 0.0), set()
        stick, press = self.wits(self.me, self.foe, 0.75, 1 / 60)
        return stick, set(press)

    # ----------------------------------------------------------------- what's seen
    def draw(self):
        b = self.board
        if self.mode == "choose":
            self.choosing()
            return
        self.scene()
        self.bodies()
        if self.combo[1] > 0 and self.combo[0] > 1:
            b.text(10, 62, f"{self.combo[0]} HITS", (1.0, 0.85, 0.35, min(1.0, self.combo[1] * 2)), 2)
        self.bars()
        big = self.said
        if self.mode == "over" and self.t > 1.5:
            f = max((self.me, self.foe), key=lambda f: f.life)
            big = f"{f.who.name.upper()} WINS" if self.said != "TIME!" or self.me.life != self.foe.life else "A DRAW"
        elif self.mode == "ready" and self.round == 1 and self.t < 0.75:
            big = f"MATCH {self.stage + 1}"
        self.over_all(None, big or None)

    def bars(self):
        """What they've left, their names, and the rounds."""
        b, (w, _) = self.board, self.board.size
        wide = w / 2 - 24
        for f, x0, way in ((self.me, w / 2 - 14, -1), (self.foe, w / 2 + 14, 1)):
            def bar(y, high, a, c, hue, x0=x0, way=way):
                p, q = x0 + way * a, x0 + way * c
                b.rect(min(p, q), y, abs(q - p), high, hue)
            bar(17, 10, -1.5, wide + 1.5, (0.95, 0.93, 0.88))
            bar(18.5, 7, 0, wide, (0.32, 0.07, 0.10))
            bar(18.5, 7, 0, wide * f.shown / 100, (1.0, 0.95, 0.75))
            low = f.life < 25 and b.clock % 0.3 < 0.15
            bar(18.5, 7, 0, wide * f.life / 100, (1.0, 0.45, 0.25) if low else (0.98, 0.78, 0.22))
            bar(18.5, 2, 0, wide * f.life / 100, (1.0, 0.95, 0.55))
            bar(30, 3, 0, wide * 0.5, (0.10, 0.10, 0.18))
            full = f.full >= 1.0
            lit = full and b.clock % 0.4 < 0.25
            bar(30, 3, 0, wide * 0.5 * f.full, (0.45, 1.0, 1.0) if lit else (0.25, 0.60, 0.95))
            b.text(x0 + way * wide, 29, f.who.name.upper(), at="left" if way < 0 else "right")
            for i in range(2):
                b.disc(x0 + way * (4 + 9 * i), 40, 3.4, (0.95, 0.93, 0.88))
                b.disc(x0 + way * (4 + 9 * i), 40, 2.4, (1.0, 0.45, 0.20) if i < f.wins else (0.15, 0.13, 0.22))
        n = math.ceil(self.clock)
        b.text(w / 2, 17, f"{n:02d}", (1.0, 0.5, 0.4) if n <= 10 else (1.0, 1.0, 1.0), at="middle", grow=1)

    def choosing(self):
        b, (w, h) = self.board, self.board.size
        b.rect(0, 0, w, h, (0.07, 0.06, 0.12))
        for i in range(12):
            k = (b.clock * 12 + i * 40) % (w + 160) - 80
            b.line(k, h, k + 60, 0, (0.13, 0.10, 0.21), 16)
        b.text(w / 2, 12, "WHO WILL YOU BE?", (1.0, 0.9, 0.5), 2, "middle")
        n = len(self.WHO)
        wide = min(52, (w - 12) / n)
        x0 = w / 2 - wide * n / 2
        for i, who in enumerate(self.WHO):
            x, on = x0 + wide * (i + 0.5), i == self.pick
            b.rect(x - wide / 2 + 2, 48, wide - 4, 112, who.hue if on else (0.20, 0.17, 0.30))
            dark = tuple(v * 0.35 for v in who.hue) if on else (0.12, 0.10, 0.19)
            b.rect(x - wide / 2 + 3.5, 49.5, wide - 7, 109, dark)
            self.portrait(who, x, 153, on)
        who = self.WHO[self.pick]
        b.text(w / 2, 168, who.name.upper(), who.hue, 2, "middle")
        b.text(w / 2, 188, who.say, (0.9, 0.9, 1.0), 1, "middle")
        for j, (word, v) in enumerate((("SPEED", who.fast), ("POWER", who.strong))):
            y = 204 + 12 * j
            b.text(w / 2 - 8, y, word, (0.7, 0.7, 0.85), at="right")
            for i in range(5):
                on = i < round((v - 0.7) / 0.6 * 4) + 1
                b.rect(w / 2 + 8 * i, y + 1, 6, 5, who.hue if on else (0.22, 0.20, 0.32))
        if b.clock % 0.8 < 0.55:
            b.text(w / 2, 229, "LEFT, RIGHT, AND A", (0.75, 0.75, 0.9), at="middle")


def sounds():
    """What Bout wants to play, for Board.sounds(): put your own over any of them."""
    t, crash, mixed = arcade.tone, arcade.crash, arcade.mixed
    return {
        "whoosh": crash(0.10, 1, 0.16, 1.0), "jump": t(260, 520, 0.12, "sine", 0.3),
        "hit": mixed(crash(0.08, 4, 0.5), t(260, 90, 0.10, "triangle", 0.8)),
        "hard": mixed(crash(0.16, 6, 0.6), t(190, 45, 0.24, "triangle", 0.9)),
        "block": mixed(crash(0.05, 2, 0.3), t(620, 420, 0.06, volume=0.15)),
        "thud": mixed(crash(0.16, 12, 0.5), t(90, 40, 0.2, "triangle", 0.9)),
        "shot": mixed(t(300, 900, 0.22, "saw", 0.2), crash(0.2, 2, 0.2)),
        "pick": t(700, None, 0.05, volume=0.18),
        "chosen": mixed(t(660, None, 0.08, volume=0.2), (0.07, t(990, None, 0.2, volume=0.2))),
        "round": arcade.tune(("g3 g3 c4 _ _ -", "square", 0.2), ("c3 - c3 _ _ -", "triangle", 0.5), pace=0.10),
        "go": mixed(t(1040, None, 0.35, volume=0.22), t(1560, None, 0.3, volume=0.12)),
        "bell": mixed(*((0.28 * i, t(1250, 1240, 0.6, "triangle", 0.5, fade=1.5)) for i in range(3))),
        "more": mixed(*((0.1 * i, t(n, None, 0.18, volume=0.25)) for i, n in enumerate((784, 988, 1175, 1568)))),
        "end": arcade.tune(("c4 _ a3 _ g3 _ e3 _ c3 _ _ _", "square", 0.2),
                           ("c3 _ _ _ g2 _ _ _ c2 _ _ _", "triangle", 0.5),
                           pace=0.15)}
