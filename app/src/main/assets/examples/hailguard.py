"""Hailguard: a little arcade game (andopy_gui.arcade). The sky over the valley has gone bad: it's throwing down hail
the size of cottages, and six cottages is all there is.

Three bell towers stand between them. Move the cross with the stick and press: the nearest tower with a charge left
sends up a thunderclap, that bursts where the cross was and breaks all the ice that touches it. Broken ice bursts too,
so catch several in one. Aim ahead of them, and count: a tower has ten charges a storm. The second button's the great
bell: every tower gives one, all round the cross. Later storms bring hail that splits, storm crows that drop it, and
ice that swerves. What's left standing counts at the end, and a cottage is built again at every 8,000.

Keys: the arrows or W A S D (or the mouse, or a finger on the sky), Z or Space, and X for the great bell. A gamepad's
stick, A and B. In the hub's game room in a headset it's one of the cabinets.
"""
import math
import random

from andopy_gui import arcade, awards, rumble

W, H = 320, 240
GROUND = 218
TOWERS = (18, 160, 302)
HOMES = (50, 82, 114, 206, 238, 270)
CUPS = awards.Awards("hailguard", [
    awards.Award("storm", "Weathered It", "Get through a storm", icon="shield"),
    awards.Award("dry", "Not a Tile", "Get through a storm with every cottage you had", icon="home"),
    awards.Award("four", "One for All", "Break four with one clap", icon="xp"),
    awards.Award("six", "Storm Warden", "Get through six storms", icon="defence")])

P = {"w": (240, 248, 255), "c": (170, 215, 245), "b": (96, 150, 205), "k": (28, 26, 44), "g": (74, 78, 100),
     "s": (118, 122, 146), "t": (160, 164, 184), "o": (240, 170, 70), "y": (255, 226, 130), "r": (186, 78, 62),
     "n": (126, 52, 48), "h": (214, 192, 158), "m": (150, 126, 100), "d": (62, 50, 56), "l": (84, 160, 92)}
TOWER = """..........nn..........|.........nrrn.........|........nrrrrn........|.......nrrrrrrn.......
           ......nrrrrrrrrn......|.....nnnnnnnnnnnn.....|......tk......ks......|......tk..yy..ks......
           ......tk.yooy.ks......|......tk.yooy.ks......|......tkyoooyyks......|......tttttttsss......
           ......ttttttssss......|......ttkkttssss......|......ttkkttssss......|.....tttttttsssss.....
           .....ttttttssssss.....|.....tttkkttsssss.....|.....tttkkttsssss.....|....ttttttttssssss....
           ....tttttttsssssss....|...ttttttttssssssss...|..gggggggggggggggggg.."""
HOUSE = """.......g..........|.......g..rr......|......rrrrrrr.....|.....rrrrrrrrr....|....rrnrrrnrrrr...
           ...rrrrrrrrrrrrr..|..rrrnrrrnrrrnrrr.|.nnnnnnnnnnnnnnnnn|...hhhhhhhhhhhhm..|...hyyhhddhhyyhm..
           ...hyyhhddhhyyhm..|...hhhhhddhhhhhm..|...hhhhhddhhhhhm.."""
RUIN = """..................|..................|..................|..................|..................
           ..................|...g..............|...g........g.....|...gd......dg.....|..ggdd..d.ddg.....
           ..gdddgdddddgg....|.gddggddggddddg...|gddgddddddgddddgg."""
ICE = (".ccw.|cwwwc|cwwcb|bccbb|.bbb.", "..cw.|.cwwc|ccwwb|bccb.|.bb..")
CROW = ("""..................|....kk............|...kggkk..........|kkggggggkk...kk...|.kggggggggkkkgk...
           ..kkggggggggggkyy.|....kkkggggkkk....|.......kkkk.......""",
        """.......kkkk.......|......kggggk......|kk...kgggggk.kk...|.kkgggggggggkgk...|..kkggggggggggkyy.
           ....kkkkkkkkk.....|..................|..................""")

board = None                                             # (made at the end)


def the_sky(clock, storm=1, flash=0.0):
    """Storm clouds, hills, and the valley's floor."""
    hues = ((0.10, 0.11, 0.20), (0.14, 0.09, 0.20), (0.07, 0.13, 0.17), (0.15, 0.10, 0.12), (0.08, 0.08, 0.20))
    r, g, b = hues[(storm - 1) % len(hues)]
    for i in range(14):
        k = 0.35 + i / 13 * 1.5
        board.rect(0, i * 16, W, 16, (r * k + flash * 0.3, g * k + flash * 0.3, b * k + flash * 0.34))
    rng = random.Random(3)
    for i in range(16):
        x = (rng.uniform(0, W + 120) + clock * rng.uniform(3, 8)) % (W + 120) - 60
        y, s, k = rng.uniform(2, 34), rng.uniform(16, 38), rng.uniform(0.7, 1.4)
        board.disc(x, y, s, (r * k + flash * 0.25, g * k + flash * 0.25, b * k + flash * 0.3, 0.8), high=s * 0.36)
    for x, s, k in ((30, 90, 0.62), (150, 120, 0.5), (280, 100, 0.68)):
        board.disc(x, GROUND + 12, s, (r * k, g * k * 1.2, b * k), high=s * 0.55)
    board.rect(0, GROUND, W, H - GROUND, (0.10, 0.17, 0.12))
    board.rect(0, GROUND, W, 2, (0.20, 0.34, 0.18))
    for i in range(70):
        board.rect(rng.randrange(W), rng.randrange(GROUND + 3, H), 2, 1, (0.15, 0.25, 0.15))


class Ice:
    """A hailstone: from where, to where, how far along."""
    __slots__ = ("x0", "y0", "x", "y", "vx", "vy", "splits", "swerves")

    def __init__(self, x, y, to, fast, splits=0.0, swerves=False):
        d = math.hypot(to - x, GROUND - y)
        self.x0, self.y0, self.x, self.y = x, y, x, y
        self.vx, self.vy = (to - x) / d * fast, (GROUND - y) / d * fast
        self.splits, self.swerves = splits, swerves


class Watch:
    """One go: storm after storm."""

    def __init__(self, b):
        self.board, self.rng = b, random.Random(6 if b.state == "demo" else None)
        self.score, self.over, self.storm, self.more = 0, False, 0, 8000
        self.homes, self.spare = [True] * 6, 0
        self.x, self.y, self.fast = W / 2, 110.0, 0.0
        self.claps, self.rings, self.bits, self.words, self.ice, self.crows = [], [], [], [], [], []
        self.shake = self.flash = self.ended = 0.0
        self.think, self.aim = 0.0, None
        self.gather()

    # ----------------------------------------------------------------- a storm
    def gather(self):
        self.storm += 1
        self.charges, self.up = [10, 10, 10], [True] * 3
        self.had, self.count, self.wait = sum(self.homes), None, 1.8
        self.left, self.next = 10 + 3 * min(self.storm, 9), 0.0
        self.speed = 21 + 4.6 * min(self.storm, 14)
        self.crow = self.rng.uniform(5, 10) if self.storm > 1 else 1e9
        self.board.play("storm")

    def revive(self):
        """Bought back with a nickel (andopy_gui.prizes): two homes stand again, and the storm starts over."""
        self.over, self.ended = False, 0.0
        self.homes[2] = self.homes[3] = True
        self.skip(0)

    def skip(self, on=1):
        """What the rainbow cube does: on to the next storm."""
        self.ice, self.crows, self.rings, self.claps = [], [], [], []
        self.storm += on - 1
        self.gather()

    @property
    def times(self):
        return min(6, (self.storm + 1) // 2)

    def won(self, n, x=None, y=None, colour=(1, 1, 1)):
        self.score += n
        if x is not None:
            self.words.append([x, y, str(n), 0.9, colour])
        if self.score >= self.more:
            self.more += 8000
            self.spare += 1

    def target(self):
        """Where the next one's going: a home or a tower that's still there, mostly."""
        there = [x for x, on in zip(HOMES, self.homes) if on] * 2 + [x for x, on in zip(TOWERS, self.up) if on]
        return self.rng.choice(there) if there and self.rng.random() < 0.85 else self.rng.uniform(10, W - 10)

    def drop(self, x=None, y=0.0):
        s, rng = self.storm, self.rng
        x = rng.uniform(8, W - 8) if x is None else x
        self.ice.append(Ice(x, y, self.target(), self.speed * rng.uniform(0.85, 1.2),
                            rng.uniform(60, 120) if s > 1 and rng.random() < min(0.4, 0.09 * s) else 0.0,
                            s > 4 and rng.random() < min(0.3, 0.05 * (s - 3))))

    def clap(self, i, x, y):
        self.charges[i] -= 1
        self.claps.append([TOWERS[i], GROUND - 21.0, x, y])
        self.board.play("send", 0.7, 0.92 + 0.08 * i, (i - 1) * 0.5)
        if self.charges[i] == 0:
            self.board.play("empty", 0.5)

    # ----------------------------------------------------------------- 60 times a second
    def step(self, dt):
        self.shake, self.flash = max(0.0, self.shake - dt * 2.5), max(0.0, self.flash - dt * 4)
        for q in self.bits:
            q[0], q[1], q[3], q[4] = q[0] + q[2] * dt, q[1] + q[3] * dt, q[3] + 90 * dt, q[4] - dt
        self.bits = [q for q in self.bits if q[4] > 0]
        for q in self.words:
            q[1], q[3] = q[1] - 12 * dt, q[3] - dt
        self.words = [q for q in self.words if q[3] > 0]
        if self.ended:
            self.ended += dt
            self.over = self.ended > 3.2
            self.burn(dt)
            return
        self.steer(dt)
        self.wait = max(0.0, self.wait - dt)
        if self.count is not None:
            self.reckon(dt)
            return
        self.fire()
        self.burn(dt)
        if self.wait <= 0:
            self.weather(dt)
        if not self.left and not self.ice and not self.crows and not self.rings and not self.claps:
            self.count = [0.7, 0, 0]

    def steer(self, dt):
        x, y = self.board.stick
        far = math.hypot(x, y)
        self.fast = min(1.0, self.fast + dt * 3.2) if far > 0.15 else 0.35
        v = 235 * far * self.fast
        point = self.board.pointer
        if far > 0.15:
            self.x, self.y = self.x + x / far * v * dt, self.y + y / far * v * dt
        elif point is not None:
            self.x, self.y = point
        self.x, self.y = min(W - 4, max(4, self.x)), min(GROUND - 26, max(8, self.y))

    def fire(self):
        b, have = self.board, [i for i in range(3) if self.up[i] and self.charges[i] > 0]
        if "a" in b.pressed:
            if have:
                self.clap(min(have, key=lambda i: abs(TOWERS[i] - self.x)), self.x, self.y)
            else:
                b.play("none", 0.6)
        if "b" in b.pressed and have:
            for k, i in enumerate(have):
                a = math.tau * k / 3 - math.pi / 2
                self.clap(i, self.x + math.cos(a) * 17, min(GROUND - 26, self.y + math.sin(a) * 17))

    def burn(self, dt):
        """The claps on their way up, and the rings they burst into."""
        left = []
        for c in self.claps:
            d = math.hypot(c[2] - c[0], c[3] - c[1])
            if d <= 330 * dt:
                self.rings.append([c[2], c[3], 0.0, 0])
                self.board.play("clap", 0.8, self.rng.uniform(0.9, 1.1), (c[2] / W - 0.5) * 0.8)
            else:
                c[0], c[1] = c[0] + (c[2] - c[0]) / d * 330 * dt, c[1] + (c[3] - c[1]) / d * 330 * dt
                left.append(c)
        self.claps = left
        for r in self.rings:
            r[2] += dt
        self.rings = [r for r in self.rings if r[2] < 1.25]

    @staticmethod
    def reach(r):
        """How big a ring is at its age."""
        return 21 * min(1.0, r[2] / 0.32, max(0.0, (1.25 - r[2]) / 0.45)) ** 0.7

    def weather(self, dt):
        rng, b = self.rng, self.board
        self.next -= dt
        if self.left and self.next <= 0:
            for _ in range(min(self.left, rng.choice((1, 2, 3, 3) if self.storm < 4 else (2, 3, 4)))):
                self.drop()
                self.left -= 1
            self.next = rng.uniform(1.4, 3.0) * (1.0 - 0.035 * min(12, self.storm))
        self.crow -= dt
        if self.crow <= 0 and self.left:
            side = rng.choice((-1, 1))
            self.crows.append([W / 2 - side * (W / 2 + 12), rng.uniform(40, 80), side * (34 + 3 * self.storm),
                               rng.uniform(1.0, 2.4)])
            self.crow = rng.uniform(7, 13)
            b.play("crow", 0.6)
        for c in self.crows:
            c[0], c[3] = c[0] + c[2] * dt, c[3] - dt
            if c[3] <= 0 and 20 < c[0] < W - 20:
                self.drop(c[0], c[1] + 4)
                c[3] = rng.uniform(1.2, 2.6)
        crows = []
        for c in self.crows:
            r = next((r for r in self.rings if math.hypot(r[0] - c[0], r[1] - c[1]) < self.reach(r) + 6), None)
            if r is not None:
                self.shatter(c[0], c[1], r, 100, (0.5, 0.5, 0.65))
            elif -16 < c[0] < W + 16:
                crows.append(c)
        self.crows = crows
        ice = []
        for q in self.ice:
            if q.swerves:
                for r in self.rings:
                    d = math.hypot(q.x - r[0], q.y - r[1])
                    if d < 38 and q.y < r[1]:
                        q.vx += (1 if q.x > r[0] else -1) * 60 * dt
            q.x, q.y = q.x + q.vx * dt, q.y + q.vy * dt
            if q.splits and q.y > q.splits:
                q.splits = 0.0
                for _ in range(rng.choice((1, 2))):
                    ice.append(Ice(q.x, q.y, self.target(), self.speed * rng.uniform(0.9, 1.1)))
            r = next((r for r in self.rings if math.hypot(r[0] - q.x, r[1] - q.y) < self.reach(r) + 2), None)
            if r is not None:
                self.shatter(q.x, q.y, r, 25, (0.75, 0.9, 1.0))
            elif q.y >= GROUND - 6:
                self.strike(q.x)
            elif -20 < q.x < W + 20:
                ice.append(q)
        self.ice = ice

    def shatter(self, x, y, ring, worth, colour):
        """It's broken: which breaks what's near it."""
        self.rings.append([x, y, 0.12, ring[3] + 1])
        ring[3] += 1
        self.won(worth * self.times * min(4, ring[3]), x, y, colour)
        self.board.play("ice", 0.6, self.rng.uniform(0.9, 1.3), (x / W - 0.5) * 0.8)
        for _ in range(7):
            a, v = self.rng.uniform(0, math.tau), self.rng.uniform(15, 70)
            self.bits.append([x, y, math.cos(a) * v, math.sin(a) * v, self.rng.uniform(0.3, 0.8), colour])
        if ring[3] >= 4 and self.board.state == "play":
            CUPS.unlock("four")

    def strike(self, x):
        """It's come down."""
        b, hit = self.board, False
        for i, h in enumerate(HOMES):
            if self.homes[i] and abs(h - x) < 13:
                self.homes[i], hit = False, True
        for i, t in enumerate(TOWERS):
            if self.up[i] and abs(t - x) < 13:
                self.up[i], self.charges[i], hit = False, 0, True
        for _ in range(26 if hit else 9):
            a, v = self.rng.uniform(math.pi, math.tau), self.rng.uniform(20, 130 if hit else 60)
            c = self.rng.choice(((0.75, 0.9, 1.0), (0.7, 0.3, 0.25), (0.85, 0.75, 0.6))) if hit else (0.75, 0.9, 1.0)
            self.bits.append([x, GROUND - 6, math.cos(a) * v, math.sin(a) * v, self.rng.uniform(0.4, 1.1), c])
        b.play("home" if hit else "thud", 1.0 if hit else 0.4, 1.0, (x / W - 0.5) * 0.8)
        if hit:
            self.shake, self.flash = 1.0, 0.7
            if b.state == "play":
                rumble.play("crash")
        if not any(self.homes) and not self.spare:
            self.ended = 0.001
            self.ice, self.crows, self.left = [], [], 0
            b.play("end")

    def reckon(self, dt):
        """What's left standing, counted up."""
        c, b = self.count, self.board
        c[0] -= dt
        if c[0] > 0:
            return
        if any(self.charges):
            i = max(range(3), key=lambda i: self.charges[i])
            self.charges[i] -= 1
            c[1] += 1
            self.won(5 * self.times)
            b.play("count", 0.5, 1.0 + 0.02 * c[1])
            c[0] = 0.05
        elif c[2] < sum(self.homes):
            c[2] += 1
            self.won(100 * self.times)
            b.play("home_left", 0.7, 1.0 + 0.1 * c[2])
            c[0] = 0.3 if c[2] < sum(self.homes) else 1.3
        else:
            if b.state == "play":
                CUPS.unlock("storm")
                if self.had == sum(self.homes):
                    CUPS.unlock("dry")
                if self.storm >= 6:
                    CUPS.unlock("six")
            while self.spare and not all(self.homes):
                self.homes[self.homes.index(False)] = True
                self.spare -= 1
                self.words.append([W / 2, 120, "A COTTAGE IS BUILT AGAIN", 2.2, (1.0, 0.9, 0.5)])
                b.play("built")
            self.gather()

    # ----------------------------------------------------------------- how it plays by itself
    def bot(self):
        self.think -= 1 / 60
        taken = [(r[0], r[1]) for r in self.rings if r[2] < 0.8] + [(c[2], c[3]) for c in self.claps]
        want = None
        for q in sorted([*self.ice, *self.crows], key=lambda q: -(q.y if isinstance(q, Ice) else 60)):
            x, y, vx, vy = (q.x, q.y, q.vx, q.vy) if isinstance(q, Ice) else (q[0], q[1], q[2], 0.0)
            t = 0.35 + math.hypot(x - self.x, y - self.y) / 260
            x, y = x + vx * t, y + vy * t
            if y > 34 and all(math.hypot(x - a, y - c) > 24 for a, c in taken):
                want = x, min(y, GROUND - 28)
                break
        if want is None or self.count is not None:
            return (0.0, 0.0), set()
        dx, dy = want[0] - self.x, want[1] - self.y
        d = math.hypot(dx, dy)
        if d < 8 and self.think <= 0:
            self.think = 0.28
            return (0.0, 0.0), {"a"}
        k = min(1.0, d / 26) / max(1.0, d)
        return (dx * k, dy * k), set()

    # ----------------------------------------------------------------- what's seen
    def draw(self):
        b = self.board
        dx = round(math.sin(b.clock * 66) * 3 * self.shake)
        the_sky(b.clock, self.storm, self.flash)
        for q in self.ice:
            n = 9
            for i in range(n):                           # where it's been
                k = (i + 1) / n
                x0, y0 = q.x + (q.x0 - q.x) * (1 - k), q.y + (q.y0 - q.y) * (1 - k)
                x1, y1 = q.x + (q.x0 - q.x) * (1 - k + 1 / n), q.y + (q.y0 - q.y) * (1 - k + 1 / n)
                b.line(x0, y0, x1, y1, (0.55, 0.75, 1.0, 0.05 + 0.5 * k * k), 1.5)
            b.glow(q.x, q.y, 11, (0.4, 0.7, 1.0), 0.8)
            b.sprite("ice", q.x, q.y, int(b.clock * 9 + q.x0), grow=1.4 if q.splits else 1.0,
                     colour=(1.0, 0.75, 0.9, 1) if q.swerves else (1, 1, 1, 1))
        for c in self.crows:
            b.sprite("crow", c[0], c[1], int(b.clock * 7), flip=c[2] < 0)
        for i, x in enumerate(HOMES):
            b.sprite("house" if self.homes[i] else "ruin", x + dx, GROUND + 3, foot=True)
        for i, x in enumerate(TOWERS):
            if self.up[i]:
                b.sprite("tower", x + dx, GROUND + 4, foot=True)
                if self.charges[i]:
                    b.glow(x + dx, GROUND - 12, 15, (1.0, 0.6, 0.2), 0.5)
            else:
                b.sprite("ruin", x + dx, GROUND + 4, foot=True)
            for k in range(self.charges[i]):
                b.rect(x - 14 + k % 5 * 6, GROUND + 8 + k // 5 * 5, 4, 3, (1.0, 0.78, 0.36))
        for c in self.claps:
            b.glow(c[0], c[1], 12, (1.0, 0.7, 0.3), 0.9)
            b.rect(c[0] - 1, c[1] - 1, 3, 3, (1.0, 0.95, 0.7))
            b.line(c[2] - 2, c[3] - 2, c[2] + 2, c[3] + 2, (1.0, 0.8, 0.4, 0.7))
            b.line(c[2] - 2, c[3] + 2, c[2] + 2, c[3] - 2, (1.0, 0.8, 0.4, 0.7))
        for r in self.rings:
            k, fade = self.reach(r), min(1.0, (1.25 - r[2]) / 0.6)
            b.glow(r[0], r[1], k * 1.9, (1.0, 0.75, 0.35), 0.5 * fade)
            hue = (1.0, 0.92, 0.65) if int(b.clock * 20) % 2 else (1.0, 0.74, 0.35)
            b.disc(r[0], r[1], k, (*hue, 0.35 + 0.45 * fade))
            b.disc(r[0], r[1], k * 0.6, (1.0, 1.0, 0.92, 0.75 * fade))
        for x, y, _, _, t, c in self.bits:
            b.rect(round(x), round(y), 2 if t > 0.3 else 1, 2 if t > 0.3 else 1, (*c, min(1.0, t * 3)))
        for x, y, text, t, c in self.words:
            b.text(x, y, text, (*c, min(1.0, t * 3)), at="middle")
        if not self.ended:
            x, y = round(self.x), round(self.y)
            for a, c, w, h in ((-7, 0, 5, 1), (3, 0, 5, 1), (0, -7, 1, 5), (0, 3, 1, 5)):
                b.rect(x + a, y + c, w + 1, h + 1, (0, 0, 0, 0.6))
                b.rect(x + a, y + c, w, h, (1, 1, 1))
            b.rect(x, y, 1, 1, (1.0, 0.4, 0.3))
        b.text(6, 4, f"{self.score:,}")
        b.text(W - 6, 4, f"STORM {self.storm}", (0.75, 0.80, 0.95), at="right")
        if self.times > 1:
            b.text(W / 2, 4, f"x{self.times}", (1.0, 0.85, 0.45), at="middle")
        if self.wait > 0 and self.count is None:
            b.text(W / 2, 92, f"STORM {self.storm}", (1.0, 0.9, 0.5), 2, "middle")
        elif self.count is not None:
            b.text(W / 2, 78, "THE STORM HAS PASSED", (1.0, 0.9, 0.5), at="middle")
            b.text(W / 2, 98, f"Charges: {self.count[1]} x {5 * self.times}", at="middle")
            b.text(W / 2, 112, f"Cottages: {self.count[2]} x {100 * self.times}", at="middle")
        elif self.ended:
            b.text(W / 2, 92, "THE VALLEY IS LOST", (1.0, 0.7, 0.6), min(2, 1 + int(self.ended * 2)), "middle")


def title(b):
    the_sky(b.clock)
    for x in HOMES:
        b.sprite("house", x, GROUND + 3, foot=True)
    for x in TOWERS:
        b.sprite("tower", x, GROUND + 4, foot=True)
    for i in range(5):
        t = (b.clock * 0.22 + i * 0.23) % 1.0
        x, y = 40 + i * 62 - t * 30, t * 190
        b.line(x + 9, y - 56, x, y, (0.55, 0.75, 1.0, 0.35), 1.5)
        b.glow(x, y, 11, (0.4, 0.7, 1.0), 0.8)
        b.sprite("ice", x, y, int(b.clock * 9))


T = arcade.tone
board = arcade.Board("Hailguard", Watch, buttons={"a": "Thunderclap", "b": "The great bell"}, art=title,
                     name="hailguard", best=[(8000, "ROW"), (6000, "ELD"), (4000, "TOM"), (2500, "IVY"), (1000, "PIP")],
                     about="The sky's throwing ice. Six cottages, three bell towers, ten charges in each.")
board.pictures({"tower": arcade.paint(TOWER, P), "house": arcade.paint(HOUSE, P), "ruin": arcade.paint(RUIN, P),
                "ice": [arcade.paint(q, P) for q in ICE], "crow": [arcade.paint(q, P) for q in CROW]})
board.sounds({
    "send": T(220, 1300, 0.22, volume=0.16, duty=0.3), "empty": T(200, 150, 0.2, volume=0.25),
    "clap": arcade.mixed(arcade.crash(0.7, 3, 0.4, 2.2, 14), T(150, 45, 0.5, "triangle", 0.5)),
    "none": T(120, 110, 0.09, volume=0.3), "count": T(990, None, 0.05, volume=0.25, duty=0.25),
    "ice": arcade.mixed(T(2100, 1500, 0.16, "triangle", 0.3), (0.03, T(2900, 2300, 0.14, "sine", 0.22)),
                        arcade.crash(0.10, 1, 0.18)),
    "thud": arcade.crash(0.25, 12, 0.5), "crow": arcade.mixed(T(520, 360, 0.16, "saw", 0.25, wobble=0.1),
                                                             (0.2, T(520, 330, 0.2, "saw", 0.25, wobble=0.1))),
    "home": arcade.mixed(arcade.crash(1.2, 6, 0.6, 1.7, 26), (0.1, T(1700, 300, 0.4, "triangle", 0.25))),
    "home_left": arcade.mixed(T(784, None, 0.12, volume=0.25), (0.09, T(1175, None, 0.2, volume=0.25))),
    "built": arcade.tune(("c5 e5 g5 c6 _ _", "square", 0.22), pace=0.09),
    "storm": arcade.mixed(arcade.crash(1.6, 16, 0.35, 1.0, 30),
                          arcade.tune(("d3 _ f3 _ a3 _ g#3 _ _ _", "square", 0.16),
                                      ("d2 _ _ _ _ _ g#2 _ _ _", "triangle", 0.45), pace=0.13)),
    "end": arcade.tune(("a4 _ g4 _ f4 _ e4 _ d4 _ _ _ _", "square", 0.2),
                       ("d3 _ _ _ a2 _ _ _ d2 _ _ _ _", "triangle", 0.5), pace=0.17)})
board.play_forever()
