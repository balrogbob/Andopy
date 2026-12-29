"""Ropewalk Rumble: a side-scrolling beat-'em-up (andopy_gui.arcade). The dock gang has made off with the town's bell,
and Bess, who rings it, wants it back: through the ropewalk, along the quay, up the market steps and onto the barge.

Walk any way you like about the ground; the way on opens when everybody's down. A hits: again, as it lands, for three in
a row, and the third knocks them over. B jumps, and A in the air is a flying kick. X gets hold of somebody close, and
throws them behind you, into their friends if you can; with nobody close it's an uppercut, slow and hard. Barrels have
pies in them, and a pie's worth a good few punches. Three goes, and one more at 10,000.

Everybody is one of procibattle's people, drawn from the side: that takes a while the first time, and is then kept.

Keys: the arrows or W A S D, Z or Space to hit, X to jump, C to throw. A gamepad's stick, A, B and X. In the hub's game
room in a headset it's one of the cabinets.
"""
import math
import random

import numpy as np

from andopy_gui import arcade, awards, rumble

W, H = 320, 240
BACK, FRONT = 164, 230                                   # how far up and down the ground they can go
CUPS = awards.Awards("ropewalk_rumble", [
    awards.Award("ropewalk", "Out of the Shed", "Get through the ropewalk", icon="quest"),
    awards.Award("bell", "Ding Dong", "Get the bell back", icon="crown"),
    awards.Award("bowl", "Skittles", "Knock over two with one throw", icon="star"),
    awards.Award("pies", "Second Breakfast", "Eat ten pies", icon="food", goal=10)])

# who: (outfit, which of them, pixels high)
HERO = ("denim_jacket", 0, 66)
GANG = {
    "Tar": dict(look=("hoodie", 4, 66), health=26, pace=44, moves=("jab", "cross"), worth=100, wait=(0.7, 1.7)),
    "Swift": dict(look=("tracksuit", 6, 64), health=20, pace=78, moves=("jab", "high_kick"), worth=150,
                  wait=(0.4, 1.2)),
    "Plank": dict(look=("dungarees", 7, 71), health=46, pace=36, moves=("cross", "uppercut"), worth=250,
                  wait=(0.8, 1.7)),
    "Marlo": dict(look=("leather_jacket", 10, 67), health=34, pace=58, moves=("cross", "high_kick"), worth=200,
                  wait=(0.4, 1.0)),
    "Big Hawser": dict(look=("leather_jacket", 6, 86), health=170, pace=52, moves=("cross", "high_kick", "uppercut"),
                       worth=3000, wait=(0.25, 0.8), boss=True)}
# a blow: how far it reaches, what it takes, whether it knocks them down, and how quick it is
BLOWS = {"jab": (27, 5, False, 1.35), "cross": (29, 8, False, 1.2), "high_kick": (33, 11, True, 1.15),
         "uppercut": (26, 17, True, 1.0), "flying_kick": (29, 13, True, 1.0)}
LANDS = {"jab": 2, "cross": 3, "uppercut": 5, "high_kick": 4, "heave": 5}
CLIPS = ("guard", "advance", "jab", "cross", "hit", "die", "high_kick", "uppercut")
STAGES = [
    ("THE ROPEWALK", 940, [(150, ("Tar", "Tar")), (380, ("Tar", "Swift", "Tar")), (650, ("Plank", "Tar", "Swift"))],
     (240, 520, 700)),
    ("THE QUAY", 1040, [(140, ("Swift", "Swift", "Tar")), (400, ("Marlo", "Tar", "Tar")),
                        (720, ("Plank", "Marlo", "Swift"))], (300, 610, 640)),
    ("THE MARKET STEPS", 1040, [(140, ("Marlo", "Swift", "Tar")), (400, ("Plank", "Plank", "Tar")),
                                (720, ("Marlo", "Marlo", "Swift", "Tar"))], (260, 560, 800)),
    ("THE BELL BARGE", 860, [(160, ("Marlo", "Plank", "Swift")), (520, ("Big Hawser", "Tar", "Swift"))],
     (330, 380, 660))]

board = None                                             # (made at the end)


# --------------------------------------------------------------------------- the four places

class Canvas:
    """A picture to paint a place on: it goes round, side to side."""

    def __init__(self, wide, high, colour):
        self.a = np.empty((high, wide, 3), np.float32)
        self.a[:] = colour
        self.rng = np.random.default_rng(5)

    def box(self, x, y, w, h, colour, grain=0.0):
        x, y, w, h = int(x), int(y), int(w), int(h)
        t, b = max(0, y), min(self.a.shape[0], y + h)
        if b > t:
            cols = np.arange(x, x + w) % self.a.shape[1]
            hue = np.asarray(colour, np.float32) * (1 + grain * self.rng.uniform(-1, 1, (b - t, w, 1)))
            self.a[t:b, cols] = hue

    def shade(self, x, y, w, h, k):
        t, b = max(0, int(y)), min(self.a.shape[0], int(y + h))
        self.a[t:b, np.arange(int(x), int(x + w)) % self.a.shape[1]] *= k

    def lamp(self, x, y, r, colour):
        yy, xx = np.mgrid[:self.a.shape[0], :self.a.shape[1]]
        d = np.minimum(np.abs(xx - x), self.a.shape[1] - np.abs(xx - x))
        k = np.clip(1 - np.hypot(d, (yy - y) * 1.2) / r, 0, 1) ** 1.5
        self.a += k[..., None] * np.asarray(colour, np.float32)

    def done(self):
        """In few colours, as they were."""
        yy, xx = np.mgrid[:self.a.shape[0], :self.a.shape[1]]
        dots = (np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - 0.47)[yy % 4, xx % 4]
        return (np.clip(np.round(self.a / 12 + dots[..., None]) * 12, 0, 255)).astype(np.uint8)


def planks(c, y0, y1, colour, high=7):
    """Boards across the ground, nearer ones wider."""
    y, i = y0, 0
    while y < y1:
        h = max(3, round(high * (0.55 + 0.6 * (y - y0) / (y1 - y0))))
        for x in range((i * 53) % 70, c.a.shape[1] + 70, 70):
            k = 0.85 + 0.3 * c.rng.random()
            c.box(x, y, 70, h - 1, [q * k for q in colour], 0.06)
            c.box(x, y, 1, h, [q * 0.45 for q in colour])
        c.box(0, y + h - 1, c.a.shape[1], 1, [q * 0.45 for q in colour])
        y, i = y + h, i + 1


def the_ropewalk():
    c = Canvas(400, H, (40, 30, 36))
    for x in range(0, 400, 10):
        k = 0.8 + 0.4 * c.rng.random()
        c.box(x, 0, 9, BACK - 14, (74 * k, 52 * k, 46 * k), 0.07)
    for x in (30, 230):                                  # windows, and the moon in them
        c.box(x - 4, 44, 58, 48, (52, 36, 34))
        c.box(x, 48, 50, 40, (58, 84, 124))
        c.box(x + 6, 52, 14, 32, (92, 124, 164))
        c.box(x + 24, 48, 2, 40, (52, 36, 34))
        c.box(x, 67, 50, 2, (52, 36, 34))
    for x in (110, 310):                                 # posts, coils on pegs
        c.box(x, 0, 14, BACK, (98, 68, 52), 0.08)
        c.box(x, 0, 3, BACK, (126, 90, 66))
        for r in range(4):
            c.box(x + 34 + r, 66 + r * 5, 24 - 2 * r, 3, (190 - 14 * r, 156 - 12 * r, 104 - 8 * r), 0.1)
            c.box(x + 34, 66, 3, 24, (176, 142, 94), 0.1)
            c.box(x + 55, 66, 3, 24, (160, 128, 84), 0.1)
    for y, k in ((112, 1.0), (122, 0.85), (132, 0.7)):   # the rope that's being made, the length of the shed
        c.box(0, y, 400, 3, (196 * k, 160 * k, 108 * k))
        for x in range(0, 400, 5):
            c.box(x, y, 2, 3, (140 * k, 108 * k, 70 * k))
    for x in range(20, 400, 100):
        c.box(x, 104, 6, 46, (84, 58, 48))
    c.box(0, 0, 400, 10, (46, 32, 32))
    planks(c, BACK - 14, H, (112, 78, 58))
    for x in (110, 310):
        c.lamp(x + 7, 40, 90, (90, 56, 16))
        c.box(x + 3, 36, 8, 10, (255, 220, 130))
    return c.done()


def the_quay():
    c = Canvas(400, H, (20, 26, 52))
    for y in range(112):
        k = y / 112
        c.box(0, y, 400, 1, (34 + 176 * k * k, 34 + 78 * k * k, 76 + 26 * k))
    for x, h, w in ((40, 84, 74), (190, 98, 90), (330, 76, 62)):       # ships at anchor
        c.box(x, 112, w, 16, (28, 24, 40))
        c.box(x - 8, 106, w + 18, 7, (36, 30, 46))
        for m in (0.3, 0.7):
            q = x + w * m
            c.box(q, 112 - h, 2, h, (28, 24, 40))
            for i in range(3):
                c.box(q - 15 + 3 * i, 112 - h + 10 + 20 * i, 32 - 6 * i, 2, (28, 24, 40))
                c.box(q - 13 + 3 * i, 112 - h + 12 + 20 * i, 28 - 6 * i, 4, (92, 74, 84))
    for y in range(112, BACK - 14):                      # the water, and the evening on it
        k = (y - 112) / 40
        c.box(0, y, 400, 1, (112 - 70 * k, 74 - 26 * k, 92 - 14 * k))
        for _ in range(7):
            c.box(c.rng.integers(400), y, c.rng.integers(4, 22), 1, (200 - 90 * k, 132 - 50 * k, 112 - 20 * k))
    c.box(0, BACK - 14, 400, 5, (150, 138, 130), 0.05)
    c.box(0, BACK - 9, 400, 3, (70, 62, 70))
    for x in range(46, 400, 134):                        # bollards, and their ropes
        c.box(x, BACK - 28, 12, 20, (54, 50, 64))
        c.box(x - 2, BACK - 30, 16, 5, (84, 78, 94))
        c.box(x - 1, BACK - 18, 14, 3, (190, 156, 104))
    for r in range(8):                                   # setts
        y, h = BACK - 6 + r * 10 + r * r // 4, 10 + r // 2
        for x in range((r % 2) * 12, 424, 24):
            k = 0.85 + 0.3 * c.rng.random()
            c.box(x, y, 23, h - 1, (106 * k, 96 * k, 102 * k), 0.05)
            c.box(x + 23, y, 1, h, (56, 50, 60))
        c.box(0, y + h - 1, 400, 1, (56, 50, 60))
    return c.done()


def the_market():
    c = Canvas(400, H, (30, 28, 50))
    x = 0
    for i, (w, hue) in enumerate(((104, (146, 112, 92)), (92, (112, 118, 132)), (112, (150, 128, 96)),
                                  (92, (128, 98, 104)))):
        c.box(x, 22 + 8 * (i % 2), w, BACK, hue, 0.05)
        c.box(x, 14 + 8 * (i % 2), w, 9, (88, 52, 52), 0.1)
        for q in (12, w - 36):                           # upstairs, somebody's in
            c.box(x + q - 2, 40, 28, 32, (66, 48, 48))
            c.box(x + q, 42, 24, 28, (240, 184, 96) if (i + q) % 3 else (60, 70, 100))
            c.box(x + q + 11, 42, 2, 28, (66, 48, 48))
        c.box(x + 10, 98, w - 20, 54, (52, 40, 46))
        stripe = ((190, 66, 60), (62, 122, 116), (206, 146, 58), (108, 86, 156))[i]
        for q in range(0, w - 8, 8):                     # a stall's awning, and what's on it
            c.box(x + 4 + q, 84, 8, 18, stripe if q // 8 % 2 else (226, 216, 196))
            c.box(x + 5 + q, 102, 6, 3, stripe if q // 8 % 2 else (226, 216, 196))
        c.box(x + 10, 128, w - 20, 24, (112, 80, 56), 0.08)
        for q in range(14, w - 20, 9):
            c.box(x + q, 121, 8, 8, ((206, 82, 58), (222, 172, 70), (112, 156, 74))[(q // 9 + i) % 3], 0.12)
        x += w
    for r in range(9):                                   # flags
        y, h = BACK - 14 + r * 9 + r * r // 5, 10 + r // 2
        for x in range((r % 2) * 20, 440, 40):
            k = 0.86 + 0.28 * c.rng.random()
            c.box(x, y, 39, h - 1, (134 * k, 122 * k, 112 * k), 0.04)
            c.box(x + 39, y, 1, h, (76, 68, 70))
        c.box(0, y + h - 1, 400, 1, (76, 68, 70))
    c.a *= (0.72, 0.70, 0.86)
    for x in (96, 296):
        c.box(x, 70, 3, 84, (40, 36, 48))
        c.box(x - 4, 58, 11, 13, (255, 226, 150))
        c.lamp(x + 1, 64, 110, (110, 74, 24))
    return c.done()


def the_barge():
    c = Canvas(400, H, (12, 14, 34))
    for y in range(110):
        c.box(0, y, 400, 1, (12 + 20 * y / 110, 14 + 22 * y / 110, 34 + 36 * y / 110))
    for _ in range(80):
        c.box(c.rng.integers(400), c.rng.integers(90), 1, 1, (190, 196, 220))
    for i in range(24):                                  # the town, over the water
        x, h = i * 17, 8 + c.rng.integers(16)
        c.box(x, 110 - h, 16, h, (18, 18, 38))
        c.box(x + 5, 113 - h, 2, 3, (240, 186, 96))
    for y in range(110, BACK - 14):
        c.box(0, y, 400, 1, (20, 30, 56))
        for _ in range(5):
            c.box(c.rng.integers(400), y, c.rng.integers(3, 16), 1, (44, 60, 92))
    c.box(0, BACK - 34, 400, 4, (150, 104, 66), 0.06)    # the rail
    for x in range(0, 400, 20):
        c.box(x, BACK - 34, 4, 24, (120, 82, 56), 0.06)
    c.box(0, BACK - 14, 400, 4, (92, 62, 48))
    planks(c, BACK - 10, H, (126, 90, 64), 8)
    for x in (60, 260):
        c.box(x, 40, 5, BACK - 50, (70, 50, 46))
        c.box(x + 5, 42, 12, 3, (70, 50, 46))
        c.box(x + 10, 46, 9, 12, (255, 220, 130))
        c.lamp(x + 14, 52, 120, (110, 72, 26))
    return c.done()


P = {"n": (74, 48, 38), "m": (128, 84, 54), "l": (170, 116, 70), "g": (90, 92, 106), "p": (226, 164, 84),
     "q": (180, 112, 56), "o": (250, 212, 140), "w": (250, 244, 224), "y": (255, 216, 96),
     "b": (214, 156, 56), "d": (140, 90, 40)}
BARREL = """....nnnnnnnnnn....|..nnllllllllllnn..|.nmmnnnnnnnnnnmmn.|.nlmmlllmmllmmmln.|.ggggggggggggggg..
            nlmmllmmmllmmmllmn|nlmmllmmmllmmmllmn|nlmmllmmmllmmmllmn|nlmmllmmmllmmmllmn|nlmmllmmmllmmmllmn
            nlmmllmmmllmmmllmn|nlmmllmmmllmmmllmn|nlmmllmmmllmmmllmn|nlmmllmmmllmmmllmn|.gggggggggggggggg.
            .nlmllmmmllmmmlln.|.nlmllmmmllmmmlln.|..nnnnnnnnnnnnnn.."""
PIE = """.....oo.oo.....|...ooppppppoo..|..opppoppoppppo.|.oppoppppppopppo
         qqqqqqqqqqqqqqqq|.wwwwwwwwwwwwww.|...wwwwwwwwww..."""
BELL = """..........yy..........|.........yddy.........|..........yy..........|........yyyybb........
          .......yywyyybb.......|......yywyyyyybb......|......ywwyyyyybb......|......ywyyyyyybb......
          .....yywyyyyyybbb.....|.....ywwyyyyyybbb.....|.....ywyyyyyyybbb.....|.....ywyyyyyyybbb.....
          ....yywyyyyyyybbbb....|....ywwyyyyyyybbbb....|...yywyyyyyyyybbbbb...|..yyywyyyyyyyybbbbbb..
          .dddddddddddddddddddd.|yyyyyyyyyyyyyybbbbbbbb|.........dddd.........|..........dd.........."""


def prepare(b):
    """Everybody, drawn from the side."""
    b.pictures({"barrel": arcade.paint(BARREL, P), "pie": arcade.paint(PIE, P), "bell": arcade.paint(BELL, P, 2)})
    for i, place in enumerate((the_ropewalk, the_quay, the_market, the_barge)):
        b.pictures({f"place{i}": place()})
        yield 0.02 * (i + 1)
    jobs = [("Bess", HERO, clip) for clip in (*CLIPS, "flying_kick", "grab", "heave")]
    for name, q in GANG.items():
        jobs += [(name, q["look"], clip) for clip in CLIPS if clip not in BLOWS or clip in q["moves"]]
    for i, (name, (outfit, seed, high), clip) in enumerate(jobs):
        b.pictures({f"{name} {clip}": arcade.figure(outfit, seed, clip, high)})
        yield 0.08 + 0.92 * (i + 1) / len(jobs)


# --------------------------------------------------------------------------- the fight

class Fighter:
    """Somebody in it. x along the way, y down the ground, z up off it. doing: "stand", "walk", a blow's name, "hurt",
    "down", "rise", "jump", "grab", "heave", "held", "gone"."""

    def __init__(self, name, x, y, health, pace):
        self.name, self.x, self.y, self.z = name, x, y, 0.0
        self.vx = self.vz = 0.0
        self.face, self.doing, self.t = 1, "stand", 0.0
        self.health = self.full = health
        self.pace, self.landed, self.hits, self.combo = pace, False, 0, 0
        self.safe, self.wait, self.side, self.thrown = 0.0, random.uniform(0.3, 1.2), 1, None
        self.flash = 0.0

    def do(self, what):
        self.doing, self.t, self.landed = what, 0.0, False

    @property
    def free(self):
        return self.doing in ("stand", "walk")

    def fall(self, vx, vz=95.0):
        self.do("down")
        self.vx, self.vz, self.z = vx, vz, max(self.z, 1.0)

    def picture(self, clock):
        """(which clip, which frame) it's in."""
        d, t = self.doing, self.t
        if d in ("stand", "walk"):
            return ("guard", clock * 7) if d == "stand" else ("advance", self.x * 0.16 * self.face + self.y * 0.1)
        if d in BLOWS and d != "flying_kick":
            return d, min(board.frames(f"{self.name} {d}") - 1, t * 18 * BLOWS[d][3])
        if d == "heave":
            return d, min(8, t * 16)
        if d == "grab":
            return d, min(3, t * 24)
        if d == "jump":
            return ("flying_kick", 0) if self.name == "Bess" else ("guard", 0)
        if d == "flying_kick":
            return d, min(3, t * 26)
        if d in ("hurt", "held"):
            return "hit", min(4, 1 + t * 9) if d == "hurt" else 1
        if d == "rise":
            return "die", max(0, 11 - t * 20)
        return "die", min(11, t * 17) if self.z > 0 or d == "gone" else 11


class Brawl:
    """One go."""

    def __init__(self, b):
        self.board, self.rng = b, random.Random(3 if b.state == "demo" else None)
        self.score, self.over, self.goes, self.more = 0, False, 3, 10000
        self.bess, self.round, self.stage = Fighter("Bess", 40, 200, 100, 78), 0, -1
        self.stop = self.shake = 0.0
        self.last, self.ended = None, 0.0
        self.next_stage()

    # ----------------------------------------------------------------- where they are
    def next_stage(self):
        self.stage += 1
        if self.stage >= len(STAGES):
            self.stage, self.round = 0, self.round + 1
        self.name, self.long, self.fights, barrels = STAGES[self.stage]
        self.fights = list(self.fights)
        self.gang, self.bits, self.words, self.pies, self.stars = [], [], [], [], []
        self.barrels = [[x, self.rng.uniform(BACK + 6, FRONT - 8), 2] for x in barrels]
        self.camera, self.locked, self.wait, self.clear = 0.0, False, 2.2, 0.0
        b = self.bess
        b.x, b.y, b.z, b.face, b.safe = 40, 198, 0.0, 1, 1.0
        b.do("stand")
        self.board.music(f"music{self.stage % 2}", 0.4)

    def revive(self):
        """Bought back with a nickel (andopy_gui.prizes): up again, where she fell."""
        b = self.bess
        self.over, self.ended, b.health = False, 0.0, b.full
        b.do("rise")
        b.safe = 2.5
        self.board.music(f"music{self.stage % 2}", 0.4)

    def skip(self):
        """What the rainbow cube does: on to the next stage."""
        self.next_stage()

    def won(self, n, x=None, y=None):
        self.score += n
        if x is not None:
            self.words.append([x, y, str(n), 0.9, (1.0, 0.95, 0.7)])
        if self.score >= self.more:
            self.more += 20000
            self.goes += 1
            self.words.append([self.camera + W / 2, 90, "ANOTHER GO", 1.8, (1.0, 0.9, 0.5)])
            self.board.play("pie")

    def step(self, dt):
        if self.stop > 0:                                # (a blow that lands stops everything for a moment)
            self.stop -= dt
            return
        b = self.bess
        self.shake, self.wait = max(0.0, self.shake - dt * 3), max(0.0, self.wait - dt)
        for q in self.bits:
            q[0], q[1], q[3], q[4] = q[0] + q[2] * dt, q[1] + q[3] * dt, q[3] + 260 * dt, q[4] - dt
        self.bits = [q for q in self.bits if q[4] > 0]
        for q in self.words:
            q[1], q[3] = q[1] - 14 * dt, q[3] - dt
        self.words = [q for q in self.words if q[3] > 0]
        for q in self.stars:
            q[2] += dt
        self.stars = [q for q in self.stars if q[2] < 0.16]
        if self.ended:
            self.ended += dt
            self.over = self.ended > 3.0
            self.moves(b, dt)
            return
        if not self.clear:
            self.mine(dt)
        for q in self.gang:
            self.theirs(q, dt)
        for q in [b, *self.gang]:
            self.moves(q, dt)
        self.gang = [q for q in self.gang if q.doing != "gone" or q.t < 1.3]
        for q in list(self.pies):
            if abs(q[0] - b.x) < 14 and abs(q[1] - b.y) < 10 and b.z < 8 and b.doing != "down":
                self.pies.remove(q)
                b.health = min(b.full, b.health + 45)
                self.won(50, b.x, b.y - 70)
                self.board.play("pie")
                if self.board.state == "play":
                    CUPS.add("pies")
        self.goes_on(dt)

    def goes_on(self, dt):
        """The way ahead: who's waiting there, and what's at the end."""
        b = self.bess
        standing = [q for q in self.gang if q.doing != "gone"]
        if not self.locked:
            self.camera = max(self.camera, min(self.long - W, b.x - 130))
            if self.fights and self.camera >= min(self.fights[0][0], self.long - W) - 1:
                _, who = self.fights.pop(0)
                self.locked = True
                more = ("Marlo",) * min(3, self.round)
                for i, name in enumerate((*who, *more)):
                    g, left = GANG[name], i % 3 == 2
                    health = round(g["health"] * (1 + 0.3 * self.round))
                    q = Fighter(name, self.camera + (-30 - 14 * i if left else W + 26 + 26 * i),
                                self.rng.uniform(BACK + 8, FRONT - 6), health, g["pace"])
                    q.side = -1 if left else 1
                    self.gang.append(q)
                if any(GANG[q.name].get("boss") for q in self.gang):
                    self.board.play("boss")
        elif not standing:
            self.locked = False
            if self.fights:
                self.board.play("go")
        if not self.fights and not self.locked and not standing:
            if not self.clear and b.x > self.long - 74 and b.z <= 0:
                self.clear = 0.001
                b.do("stand")
                self.won(1000 * (self.stage + 1), b.x, b.y - 76)
                self.board.music()
                self.board.play("bell" if self.stage == 3 else "clear")
                if self.board.state == "play":
                    if self.stage == 0:
                        CUPS.unlock("ropewalk")
                    elif self.stage == 3:
                        CUPS.unlock("bell")
            elif self.clear:
                self.clear += dt
                if self.clear > (5.5 if self.stage == 3 else 3.0):
                    b.health = min(b.full, b.health + 30)
                    self.next_stage()

    # ----------------------------------------------------------------- what Bess does
    def mine(self, dt):
        b, pad = self.bess, self.board
        x, y = pad.stick
        b.safe = max(0.0, b.safe - dt)
        if b.doing in BLOWS and b.doing != "flying_kick":
            if "a" in pad.pressed:
                b.combo = 2                              # (asked for: it comes when this one's done)
            return
        if b.doing == "jump":
            b.x += x * 96 * dt
            if "a" in pad.pressed:
                b.do("flying_kick")
                b.vx = b.face * 128
                pad.play("swing", 0.6, 0.8)
            return
        if b.doing == "grab":
            if not b.thrown or b.thrown.doing != "held":
                b.do("stand")
            elif "x" in pad.pressed or "a" in pad.pressed or b.t > 0.9:
                b.do("heave")
                pad.play("swing", 0.8, 0.6)
            return
        if not b.free:
            return
        if x or y:
            if abs(x) > 0.2:
                b.face = 1 if x > 0 else -1
            b.x, b.y = b.x + x * b.pace * dt, b.y + y * b.pace * 0.62 * dt
            if b.doing != "walk":
                b.do("walk")
        elif b.doing == "walk":
            b.do("stand")
        if "b" in pad.pressed:
            b.do("jump")
            b.vz = 205
            pad.play("jump", 0.5)
        elif "x" in pad.pressed:
            q = next((q for q in self.gang if q.free and 0 < (q.x - b.x) * b.face < 32 and abs(q.y - b.y) < 10
                      and not GANG[q.name].get("boss")), None)
            if q is not None:
                b.thrown = q
                b.do("grab")
                q.do("held")
                pad.play("grab", 0.7)
            else:
                b.do("uppercut")
                pad.play("swing", 0.7, 0.7)
        elif "a" in pad.pressed:
            b.do(("jab", "cross", "high_kick")[b.hits % 3])
            pad.play("swing", 0.6, 1.0 + 0.1 * b.hits)

    # ----------------------------------------------------------------- what they do
    def theirs(self, q, dt):
        b, g = self.bess, GANG[q.name]
        if q.doing == "held" and (b.doing not in ("grab", "heave") or b.thrown is not q):
            q.do("stand")                                # (let go: she was hit)
        if not q.free:
            return
        q.wait -= dt
        dx, dy = b.x - q.x, b.y - q.y
        if self.rng.random() < dt * 0.4:                 # round to her other side
            q.side = self.rng.choice((-1, 1))
        busy = sum(o is not q and o.doing in BLOWS for o in self.gang)
        reach = 24 if q.wait < 0.25 and busy < 1 + self.round and b.doing not in ("down", "rise") else 54 + 9 * (
            self.gang.index(q) % 3)
        if b.doing in ("down", "rise"):
            q.wait = max(q.wait, 0.5)
        about = 14 * math.sin(self.board.clock + self.gang.index(q) * 2)
        tx, ty = b.x + q.side * reach, b.y + (0 if reach < 30 else about)
        tx = min(self.camera + W - 14, max(self.camera + 14, tx))
        mx, my = tx - q.x, min(FRONT, max(BACK, ty)) - q.y
        far = math.hypot(mx, my)
        q.face = 1 if dx > 0 else -1
        if q.wait <= 0 and abs(dx) < 31 and abs(dy) < 7 and b.z < 30 and not b.safe and busy < 1 + self.round:
            q.do(self.rng.choice(g["moves"]))
            q.wait = self.rng.uniform(*g["wait"])
            self.board.play("swing", 0.35, 0.8)
        elif far > 4:
            v = q.pace * (1.0 + 0.1 * self.round) * min(1.0, far / 12)
            q.x, q.y = q.x + mx / far * v * dt, q.y + my / far * v * 0.7 * dt
            if q.doing != "walk":
                q.do("walk")
        elif q.doing == "walk":
            q.do("stand")

    # ----------------------------------------------------------------- what comes of it
    def moves(self, q, dt):
        """Blows, falls and jumps, whoever's they are."""
        q.t, q.flash, d = q.t + dt, max(0.0, q.flash - dt), q.doing
        mine = q is self.bess
        if d in BLOWS and d != "flying_kick":
            frame = q.t * 18 * BLOWS[d][3]
            if frame >= LANDS[d] and not q.landed:
                q.landed = True
                got = self.blow(q, d)
                if mine:
                    q.hits = q.hits + 1 if got else 0
            if frame >= self.board.frames(f"{q.name} {d}") - 1:
                again, q.combo = q.combo, 0
                q.do("stand")
                if mine:
                    if d in ("high_kick", "uppercut"):
                        q.hits = 0
                    elif again and q.hits:
                        q.do(("jab", "cross", "high_kick")[q.hits % 3])
                        self.board.play("swing", 0.6, 1.0 + 0.1 * q.hits)
        elif d == "stand" and mine and q.t > 0.45:
            q.hits = 0
        elif d == "heave":
            o = q.thrown
            k = min(1.0, q.t / 0.36)
            if o is not None and o.doing == "held":
                o.x, o.y, o.z = q.x + q.face * 22 * math.cos(k * math.pi * 0.7), q.y, 52 * math.sin(k * math.pi / 2)
                if q.t > 0.36:
                    o.fall(-q.face * 190, 70)
                    o.hits, o.thrown = 1, q              # (it hits whoever it meets)
                    self.hurt(o, 14, q, False)
                    q.thrown = None
            if q.t > 0.55:
                q.do("stand")
        elif d == "grab" and q.thrown is not None:
            q.thrown.x, q.thrown.y, q.thrown.face = q.x + q.face * 24, q.y - 0.5, -q.face
        elif d in ("jump", "flying_kick"):
            q.vz -= 520 * dt
            q.z += q.vz * dt
            if d == "flying_kick":
                q.x += q.vx * dt
                if not q.landed and self.blow(q, d):
                    q.landed, q.vx = True, q.vx * 0.3
            if q.z <= 0:
                q.z = 0.0
                q.do("stand")
        elif d == "hurt" and q.t > 0.36:
            q.do("stand")
            q.wait = max(q.wait, 0.15)
        elif d in ("down", "gone"):
            if q.z > 0:
                q.vz -= 420 * dt
                q.z, q.x = q.z + q.vz * dt, q.x + q.vx * dt
                if q.thrown is self.bess and not mine:
                    for o in self.gang:
                        if o is not q and o.doing not in ("down", "gone", "held") and abs(o.x - q.x) < 22 \
                                and abs(o.y - q.y) < 16:
                            self.hurt(o, 12, self.bess, True)
                            q.hits += 1
                            if q.hits >= 3 and self.board.state == "play":
                                CUPS.unlock("bowl")
                if q.z <= 0:
                    q.z, q.thrown = 0.0, None
                    self.shake = max(self.shake, 0.5)
                    self.board.play("thud", 0.7)
                    if q.vz < -70:                       # (once more, lower)
                        q.z, q.vz, q.vx = 0.1, 38.0, q.vx * 0.4
            elif d == "down" and q.t > (1.0 if mine else 1.35):
                if q.health > 0:
                    q.do("rise")
                elif not mine:
                    q.do("gone")
                    q.t = 0.7
                elif self.goes > 1:
                    if q.t > 1.7:
                        self.goes -= 1
                        q.health = q.full
                        q.do("rise")
                        q.safe = 2.5
                elif not self.ended:
                    self.ended = 0.001
                    self.board.music()
                    self.board.play("end")
        elif d == "rise" and q.t > 0.55:
            q.do("stand")
            q.safe = max(q.safe, 1.0) if mine else 0.0
        if mine or q.doing in ("down", "hurt", "held"):
            q.x = min(self.camera + W - 12, max(self.camera + 12, q.x))
        if mine:
            q.x = min(q.x, self.long - 14)
        q.y = min(FRONT, max(BACK, q.y))

    def blow(self, q, what):
        """Whether it lands, and what it does to whom."""
        reach, takes, over, _ = BLOWS[what]
        reach *= 1.25 if GANG.get(q.name, {}).get("boss") else 1.0
        got = False
        for o in (self.gang if q is self.bess else [self.bess]):
            if o.doing in ("down", "gone", "rise", "held") or o.safe > 0:
                continue
            if -6 < (o.x - q.x) * q.face < reach + 8 and abs(o.y - q.y) < 11 and abs(o.z - q.z) < 46:
                self.hurt(o, takes if q is self.bess else takes * (0.75 + 0.2 * self.round), q, over)
                got = True
        if q is self.bess:
            for c in list(self.barrels):
                if -8 < (c[0] - q.x) * q.face < reach + 10 and abs(c[1] - q.y) < 13:
                    c[2] -= 2 if over else 1
                    got = True
                    self.board.play("crack", 0.8)
                    self.splinters(c[0], c[1] - 10, 6)
                    if c[2] <= 0:
                        self.barrels.remove(c)
                        self.splinters(c[0], c[1] - 8, 16)
                        self.pies.append([c[0], c[1]])
                        self.won(20)
        return got

    def splinters(self, x, y, many, colour=(0.62, 0.42, 0.26)):
        for _ in range(many):
            self.bits.append([x, y, self.rng.uniform(-80, 80), self.rng.uniform(-130, -20), self.rng.uniform(0.3, 0.7),
                              colour])

    def hurt(self, o, takes, by, over):
        """o's been hit."""
        o.health, o.flash = max(0.0, o.health - takes), 0.10
        side = 1 if o.x >= by.x else -1
        o.face = -side
        boss = GANG.get(o.name, {}).get("boss")
        self.stars.append([o.x - side * 7, o.y - o.z - (44 if not boss else 54), 0.0])
        self.board.play("hit" if not over else "slam", 0.9, self.rng.uniform(0.92, 1.1))
        self.stop = 0.05 if not over else 0.085
        if o is not self.bess:
            self.last = o
            self.won(10)
        elif self.board.state == "play":
            rumble.play("hurt")
        if o.health <= 0:
            o.fall(side * 90, 120)
            if o is not self.bess:
                self.won(GANG[o.name]["worth"], o.x, o.y - 66)
                self.board.play("out", 0.8)
                if boss:
                    self.stop, self.shake = 0.4, 1.0
                    for q in self.gang:                  # (and they've all had enough)
                        if q is not o and q.doing != "gone":
                            q.health = 0
                            q.fall(-q.face * 60, 90)
        elif over and o.doing != "down":
            o.fall(side * 85, 105)
        elif o.doing != "down":
            if not (boss and o.doing in BLOWS and self.rng.random() < 0.6):
                o.do("hurt")
            o.x += side * 5

    # ----------------------------------------------------------------- how it plays by itself
    def bot(self):
        b, press = self.bess, self.board.clock % 0.24 < 0.12
        if self.clear or not b.free and b.doing not in BLOWS:
            return (0.0, 0.0), {"a"} if press and b.doing == "grab" else set()
        there = [q for q in self.gang if q.doing not in ("gone", "down", "rise") and -10 < q.x - self.camera < W + 10]
        if self.pies and b.health < 60:
            x, y, _ = *self.pies[0], 0
            return (max(-1.0, min(1.0, (x - b.x) / 8)), max(-1.0, min(1.0, (y - b.y) / 5))), set()
        if there:
            q = min(there, key=lambda q: math.hypot(q.x - b.x, (q.y - b.y) * 2))
            dx, dy = q.x - b.x, q.y - b.y
            if abs(dx) < 30 and abs(dy) < 8:
                face = (0.3 if dx > 0 else -0.3) if (dx > 0) != (b.face > 0) else 0.0
                trick = "x" if int(self.board.clock) % 5 == 0 and q.free else "a"
                return (face, 0.0), {trick} if press else set()
            return (max(-1.0, min(1.0, (dx - math.copysign(20, dx)) / 8)), max(-1.0, min(1.0, dy / 5))), set()
        return (1.0 if not self.locked else 0.0, 0.0), set()

    # ----------------------------------------------------------------- what's seen
    def person(self, q):
        b, (clip, frame) = self.board, q.picture(self.board.clock)
        x, y = q.x - self.camera, q.y
        gone = q.doing == "gone" and int(b.clock * 14) % 2
        if gone or q.safe > 0 and q is self.bess and int(b.clock * 16) % 2:
            return
        b.disc(x, y, 15 - min(6, q.z / 10), (0, 0, 0, 0.42), high=4)
        hue = (1.0, 0.45, 0.4, 1.0) if q.flash > 0 else (1, 1, 1, 1)
        b.sprite(f"{q.name} {clip}", x, y - q.z + (2 if clip == "die" and frame > 8 else 0), frame, q.face < 0, hue)

    def draw(self):
        b, cam = self.board, round(self.camera)
        dy = round(math.sin(b.clock * 80) * 3 * self.shake)
        for i in range(-1, 2):
            b.sprite(f"place{self.stage}", 200 - cam % 400 + 400 * i, H / 2 + dy)
        if self.stage == 3:                              # what they came for
            x = self.long - 46 - cam
            for a, w in ((x - 34, 5), (x + 29, 5)):
                b.rect(a, 78, w, 80, (0.30, 0.20, 0.16))
            b.rect(x - 38, 74, 76, 6, (0.38, 0.26, 0.19))
            b.glow(x, 104, 44, (0.9, 0.6, 0.2), 0.35)
            b.sprite("bell", x, 101, turn=22 * math.sin(self.clear * 7) * math.exp(-self.clear * 0.3))
        things = [(q.y, 0, q) for q in [self.bess, *self.gang]] + [(c[1], 1, c) for c in self.barrels] \
            + [(c[1] - 1, 2, c) for c in self.pies]
        for _, what, q in sorted(things, key=lambda q: q[:2]):
            if what == 0:
                self.person(q)
            else:
                b.disc(q[0] - cam, q[1], 10, (0, 0, 0, 0.4), high=3)
                name, grow = ("barrel", 1.5) if what == 1 else ("pie", 1)
                b.sprite(name, q[0] - cam, q[1] + 2, foot=True, grow=grow)
        for x, y, t in self.stars:
            k = 5 + t * 70
            for i in range(4):
                a = i * math.pi / 4 + 0.3
                c, s = math.cos(a) * k * (1 if i % 2 else 0.6), math.sin(a) * k * (1 if i % 2 else 0.6)
                b.line(x - cam - c, y - s, x - cam + c, y + s, (1.0, 0.95, 0.6), 2)
        for x, y, _, _, t, c in self.bits:
            b.rect(round(x) - cam, round(y), 2, 2, (*c, min(1.0, t * 3)))
        for x, y, text, t, c in self.words:
            b.text(x - cam, y, text, (*c, min(1.0, t * 3)), at="middle")
        self.bar(8, "BESS", self.bess)
        for i in range(self.goes - 1):
            b.disc(88 + i * 9, 24, 3, (1.0, 0.85, 0.4))
        b.text(8, 21, f"{self.score:,}")
        if self.last is not None and self.last in self.gang:
            self.bar(W - 128, self.last.name.upper(), self.last)
        if self.wait > 0:
            b.text(W / 2, 92, self.name, (1.0, 0.9, 0.5), 2, "middle")
        elif self.clear:
            b.text(W / 2, 62, "THE BELL'S BACK!" if self.stage == 3 else "ALL CLEAR", (1.0, 0.9, 0.5), 2, "middle")
        elif not self.locked and self.camera < self.long - W - 1 and b.clock % 0.8 < 0.5:
            b.text(W - 12, 108, "ON >", (1.0, 0.9, 0.5), 2, "right")
        if self.ended:
            b.text(W / 2, 92, "OUT FOR THE COUNT", (1.0, 0.7, 0.6), 2, "middle")

    def bar(self, x, name, q):
        b, k = self.board, q.health / q.full
        b.text(x, 4, name)
        b.rect(x, 13, 120, 6, (0, 0, 0, 0.8))
        b.rect(x + 1, 14, 118, 4, (0.42, 0.10, 0.10))
        b.rect(x + 1, 14, 118 * k, 4, (1.0, 0.82, 0.30) if k > 0.35 else (1.0, 0.45, 0.25))


def title(b):
    b.sprite("place0", 160, H / 2)
    b.rect(0, 0, W, H, (0.02, 0.0, 0.05, 0.42))
    for name, x, y, clip, left in (("Tar", 216, 206, "advance", True), ("Big Hawser", 262, 212, "guard", True),
                                   ("Bess", 92, 212, "guard", False)):
        b.disc(x, y, 15, (0, 0, 0, 0.42), high=4)
        b.sprite(f"{name} {clip}", x, y, b.clock * 7, left)


T = arcade.tone
board = arcade.Board("Ropewalk Rumble", Brawl, buttons={"a": "Hit", "b": "Jump", "x": "Throw"}, art=title,
                     name="ropewalk_rumble", prepare=prepare,
                     best=[(15000, "BES"), (10000, "HAW"), (6000, "MAR"), (3000, "TAR"), (1200, "OAK")],
                     about="They've taken the town's bell. Bess wants it back.")
board.sounds({
    "swing": arcade.crash(0.10, 2, 0.13, 1.0), "jump": T(220, 480, 0.14, volume=0.16),
    "grab": T(180, 120, 0.1, volume=0.3),
    "hit": arcade.mixed(arcade.crash(0.13, 5, 0.6), T(190, 70, 0.10, "triangle", 0.6)),
    "slam": arcade.mixed(arcade.crash(0.30, 6, 0.7, 2.0, 16), T(150, 45, 0.24, "triangle", 0.7)),
    "thud": arcade.mixed(arcade.crash(0.16, 18, 0.5), T(85, 45, 0.16, "triangle", 0.7)),
    "crack": arcade.mixed(arcade.crash(0.16, 2, 0.5), T(420, 160, 0.09, volume=0.25)),
    "out": T(420, 90, 0.42, "saw", 0.22, wobble=0.06), "go": arcade.tune(("e5 - e5 - a5 _", "square", 0.2), pace=0.08),
    "pie": arcade.tune(("c5 e5 g5 c6", "square", 0.2), pace=0.06),
    "clear": arcade.tune(("c4 e4 g4 c5 - g4 c5 _ _ _", "square", 0.2), ("c3 _ g2 _ c3 _ g2 c3 _ _", "triangle", 0.45),
                         pace=0.12),
    "bell": arcade.mixed(*((t, arcade.mixed(T(392, None, 2.6, "sine", 0.35), T(1050, None, 1.6, "sine", 0.18),
                                            T(1580, None, 0.9, "sine", 0.10))) for t in (0.0, 0.9, 1.8, 2.7))),
    "boss": arcade.tune(("e3 _ e3 _ g3 _ e3 _ a#3 _ a3 _", "saw", 0.2),
                        ("e2 _ _ _ e2 _ _ _ a#2 _ a2 _", "triangle", 0.5), pace=0.12),
    "end": arcade.tune(("a4 g4 f4 e4 d4 _ _ _", "square", 0.2), ("d3 _ a2 _ d2 _ _ _", "triangle", 0.5), pace=0.17),
    "music0": arcade.tune(
        ("a3 - c4 d4 - e4 - d4 c4 - a3 - g3 - a3 - a3 - c4 d4 - e4 - g4 e4 - d4 c4 a3 - - -", "square", 0.10),
        ("a2 - a2 a2 - a2 g2 - a2 - a2 a2 - a2 e2 - a2 - a2 a2 - a2 g2 - f2 - f2 g2 - g2 e2 -", "triangle", 0.42),
        ("- - x - - - x - - - x - - - x x - - x - - - x - - - x - - x x x", "square", 0.10), pace=0.13),
    "music1": arcade.tune(
        ("e4 - e4 g4 - a4 - g4 e4 - d4 - e4 - - - b3 - b3 d4 - e4 - d4 b3 - a3 - b3 - - -", "square", 0.10),
        ("e2 - e3 e2 - e2 e3 - e2 - e3 e2 - e2 d3 - b1 - b2 b1 - b1 b2 - a1 - a2 a1 - a1 b1 -", "triangle", 0.42),
        ("x - - - x - - x x - - - x - x - x - - - x - - x x - - - x x x x", "square", 0.10), pace=0.125)})
board.play_forever()
