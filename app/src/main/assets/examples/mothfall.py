"""Mothfall: a little arcade game (andopy_gui.arcade). It's moth season, and they've come for the town's lamps: row on
row of giant glowing moths, marching down the sky a step at a time, faster the fewer there are.

You push the lamplighter's cart. Its lantern throws sparks: a moth that's hit goes home. They shake down dust that puts
the lantern out, so shelter behind the hedges, for as long as those last. Now and then the great moon moth crosses the
sky: catch it, and the lantern burns three wicks for a while. From the second night some moths leave the rows and swoop.
Three lanterns, one more at 5,000, and it's over if they get down to the lamps.

Keys: left and right (or A and D), Z or Space to throw a spark. A gamepad's stick and A, or thumbs. In the hub's game
room in a headset it's one of the cabinets.
"""
import math
import random

from andopy_gui import arcade, awards, rumble

W, H = 320, 240
FLOOR = 216                                              # where the cart stands
CUPS = awards.Awards("mothfall", [
    awards.Award("night", "Lights On", "Get through a night", icon="lantern"),
    awards.Award("moon", "By the Light of", "Catch the moon moth", icon="favourite"),
    awards.Award("five", "Night Shift", "Get through five nights", icon="star"),
    awards.Award("whole", "Good Hedges", "Finish a night without losing a lantern", icon="shield")])

P = {"a": (255, 214, 120), "b": (235, 140, 70), "c": (150, 78, 60), "k": (26, 22, 40), "w": (255, 250, 230),
     "v": (196, 150, 245), "u": (128, 88, 205), "g": (150, 235, 190), "t": (70, 160, 150), "r": (220, 70, 70),
     "s": (120, 130, 160), "d": (74, 80, 108), "o": (255, 176, 66), "y": (255, 236, 150), "n": (104, 70, 48),
     "m": (166, 112, 70), "j": (214, 160, 104), "q": (54, 46, 62),
     "l": (90, 170, 84), "e": (54, 116, 66), "f": (34, 78, 54)}

MOTHS = {
    # wings up, wings down
    "dusk": ("""....s......s....|.....s....s.....|.vvv..s..s..vvv.|vvuvv.dssd.vvuvv|vuwuvvdssdvvuwuv|vvuvvvrssrvvvuvv
                .vvvvvdssdvvvvv.|..vvu.dssd.uvv..|...uu.sdds.uu...|..uu...ss...uu..|.uu....dd....uu.""",
             """....s......s....|.....s....s.....|......s..s......|...vv.dssd.vv...|.vvvvvdssdvvvvv.|vvuuvvrssrvvuuvv
                vuwwuvdssdvuwwuv|vvuuv.dssd.vuuvv|.vvu..sdds..uvv.|..vv...ss...vv..|...v...dd...v..."""),
    "ember": ("""...n......n...|....n....n....|bb..n....n..bb|bab..nnnn..bab|baab.nmmn.baab|bakabrmmrbakab
                 .baabnmmnbaab.|..bbbnmmnbbb..|....cnmmnc....|...cc.nn.cc...|..cc..nn..cc..""",
              """...n......n...|....n....n....|....n....n....|..bb.nnnn.bb..|.baabnmmnbaab.|baaabrmmrbaaab
                 bakabnmmnbakab|baab.nmmn.baab|.bbc.nmmn.cbb.|..c...nn...c..|......nn......"""),
    "pale": ("""...t....t...|....t..t....|gg...tt...gg|gwg.gttg.gwg|gggggttggggg|.gggrttrggg.
                ..tgg..ggt..|...t.tt.t...|..tt.tt.tt..|.tt......tt.""",
             """...t....t...|....t..t....|.....tt.....|..gggttggg..|.gggrttrggg.|gwgggttgggwg
                ggg.gttg.ggg|.gg..tt..gg.|..tt.tt.tt..|....tttt....""")}
MOON = """.......y........y.......|........y......y........|.yyy.....y....y.....yyy.|ywwwyy....yyyy....yywwwy
          ywggwwyyy.yoyo.yyywwggwy|ywgkgwwwyyyoyyywwwgkgwwy|.ywggwwwwyyoyywwwwggwwy.|..yywwwwyyyoyyyywwwwyy..
          ....yyyyy.yoyo.yyyyy....|......yy..yyyy..yy......|.....yy....yy....yy.....|....yy.....yy.....yy...."""
CART = """.........nn.........|........noon........|.......noyyon.......|.......oywwyo.......|.......oywwyo.......
          .......noyyon.......|........noon........|........jnnj........|.....jjjjjjjjjj.....|...jjjmmmmmmmmjjj...
          ..jmmmmmmmmmmmmmmj..|.jmmmqqmmmmmmqqmmmj.|...mqssqmmmmqssqm...|....qssq....qssq....|.....qq......qq....."""
GLOWS = {"dusk": (0.5, 0.25, 0.9), "ember": (0.9, 0.4, 0.1), "pale": (0.1, 0.8, 0.5)}
KINDS = [("dusk", 30), ("ember", 20), ("ember", 20), ("pale", 10), ("pale", 10)]
HEDGE = ["...eeeellllee...", "..eellleeellee..", ".eelleeeeeellee.", "eelleeeffeeelee.", "eleeefeeeefeelee",
         "eeeffeeeeeeffeee", "eefeeeffffeeefee", "eeeeef....feeeee", "eefee......eefee", "ffff........ffff"]

board = None                                             # (made at the end)


def pictures():
    out = {k: [arcade.paint(q, P) for q in v] for k, v in MOTHS.items()}
    out["moon"] = arcade.paint(MOON, P)
    out["cart"] = arcade.paint(CART, P)
    out["dust"] = [arcade.paint(q, P) for q in (".v.|vwv|.v.|..v|.v.", ".v.|vwv|.v.|v..|.v.")]
    return out


def the_town(clock, dark=0.0):
    """The sky, the hills and the lamps behind it all."""
    rng = random.Random(8)
    for i in range(12):
        k = i / 11
        board.rect(0, i * 18, W, 18, (0.03 + 0.10 * k * k, 0.035 + 0.05 * k * k, 0.12 + 0.14 * k))
    for i in range(60):
        x, y = rng.randrange(W), rng.randrange(150)
        k = 0.35 + 0.35 * math.sin(clock * rng.uniform(0.5, 2.0) + i)
        board.rect(x, y, 1, 1, (0.8, 0.85, 1.0, max(0.1, k)))
    board.disc(262, 34, 13, (0.95, 0.93, 0.82))
    board.disc(257, 31, 12, (0.045, 0.045, 0.135))
    for x, r, c in ((40, 80, 0.055), (170, 110, 0.05), (300, 90, 0.06)):
        board.disc(x, 236, r, (c, c * 1.1, c * 2.0), high=r * 0.45)
    x = -6
    while x < W:                                         # roofs, and windows with somebody up
        w, h = rng.randrange(22, 38), rng.randrange(14, 30)
        wall, roof = (0.075, 0.07, 0.13), (0.055, 0.045, 0.10)
        board.rect(x, FLOOR + 6 - h, w, h, wall)
        for i in range(w // 2 + 2):
            board.rect(x - 2 + i, FLOOR + 5 - h - i * 0.6, w + 4 - 2 * i, 1, roof)
        for j in range(2):
            if rng.random() < 0.7:
                lit = 1.0 - 0.8 * dark if rng.random() < 0.8 else 0.25
                board.rect(x + 5 + j * (w // 2 - 2), FLOOR + 11 - h, 5, 6, (0.95 * lit, 0.65 * lit, 0.28 * lit))
        x += w + rng.randrange(0, 7)
    board.rect(0, FLOOR + 6, W, H, (0.05, 0.055, 0.085))
    for x in range(4, W, 12):
        board.rect(x, FLOOR + 8 + x % 5, 6, 1, (0.09, 0.095, 0.14))


class Moth:
    __slots__ = ("kind", "worth", "x", "y", "dive", "t", "side")

    def __init__(self, kind, worth, x, y):
        self.kind, self.worth, self.x, self.y = kind, worth, x, y
        self.dive, self.t, self.side = None, 0.0, 1


class Night:
    """One go: night after night of them."""

    def __init__(self, b):
        self.board, self.rng = b, random.Random(4 if b.state == "demo" else None)
        self.score, self.over, self.lamps, self.night = 0, False, 3, 0
        self.x, self.dead, self.wicks, self.more = W / 2, 0.0, 0.0, 5000
        self.sparks, self.dust, self.bits, self.words = [], [], [], []
        self.shake = self.cool = 0.0
        self.dusk()

    # ----------------------------------------------------------------- a night
    def dusk(self):
        self.night += 1
        self.lost = False
        down = min(5, self.night - 1) * 8
        self.moths = [Moth(k, n, 48 + 22 * c, 44 + 17 * r + down) for r, (k, n) in enumerate(KINDS) for c in range(10)]
        self.many, self.way, self.beat, self.wing, self.drop = len(self.moths), 1, 0.0, 0, False
        self.moon, self.next_moon = None, self.rng.uniform(9, 16)
        self.hedges = [[[c for c in row] for row in HEDGE] for _ in range(4)]
        self.wait, self.dust, self.sparks = 1.6, [], []
        self.board.play("night")

    def hedge_at(self, x, y, wide=1):
        """Whether that's in a hedge: it's bitten if it is."""
        for i, h in enumerate(self.hedges):
            c, r = int((x - self.hedge_x(i)) // 2), int((y - 180) // 2)
            if 0 <= r < len(h) and 0 <= c < 16 and h[r][c] != ".":
                for dr in range(-1, 2):
                    for dc in range(-wide, wide + 1):
                        a, b = r + dr, c + dc
                        if 0 <= a < len(h) and 0 <= b < 16 and (not (dr and dc) or self.rng.random() < 0.5):
                            h[a][b] = "."
                return True
        return False

    @staticmethod
    def hedge_x(i):
        return 28 + i * 77

    def burst(self, x, y, colour, many=14, fast=70):
        for _ in range(many):
            a, v = self.rng.uniform(0, math.tau), self.rng.uniform(0.2, 1.0) * fast
            self.bits.append([x, y, math.cos(a) * v, math.sin(a) * v, self.rng.uniform(0.25, 0.7), colour])

    def won(self, n, x, y, colour=(1, 1, 1)):
        self.score += n
        self.words.append([x, y, str(n), 0.8, colour])
        if self.score >= self.more:
            self.more += 10000
            self.lamps += 1
            self.board.play("lamp")
            self.words.append([W / 2, 90, "ANOTHER LANTERN", 1.8, (1.0, 0.9, 0.5)])

    # ----------------------------------------------------------------- 60 times a second
    def step(self, dt):
        b = self.board
        self.shake = max(0.0, self.shake - dt * 3)
        for q in self.bits:
            q[0], q[1], q[3], q[4] = q[0] + q[2] * dt, q[1] + q[3] * dt, q[3] + 60 * dt, q[4] - dt
        self.bits = [q for q in self.bits if q[4] > 0]
        for q in self.words:
            q[1], q[3] = q[1] - 12 * dt, q[3] - dt
        self.words = [q for q in self.words if q[3] > 0]
        if self.dead > 0:
            self.dead -= dt
            if self.dead <= 0:
                if self.lamps <= 0:
                    self.over = True
                self.x, self.dust = W / 2, []
            return
        self.x = min(W - 12, max(12, self.x + b.stick[0] * 118 * dt))
        self.wicks, self.cool = max(0.0, self.wicks - dt), self.cool - dt
        most = 6 if self.wicks else 2
        if ("a" in b.pressed or "a" in b.held and self.cool < -0.14) and self.cool <= 0 \
                and len(self.sparks) <= most - (3 if self.wicks else 1):
            for turn in ((-34, 0, 34) if self.wicks else (0,)):
                self.sparks.append([self.x, FLOOR - 13, turn])
            self.cool = 0.16
            b.play("spark", 0.7)
        if self.wait > 0:
            self.wait -= dt
            return
        self.fly(dt)
        self.march(dt)
        self.fall(dt)

    def fly(self, dt):
        """The sparks, and what they hit."""
        b, left = self.board, []
        for s in self.sparks:
            hit = False
            for _ in range(2):                           # (by halves: they're quick)
                s[0], s[1] = s[0] + s[2] * dt / 2, s[1] - 235 * dt / 2
                m = next((m for m in self.moths if abs(m.x - s[0]) < 8 and abs(m.y - s[1]) < 7), None)
                if m is not None:
                    self.moths.remove(m)
                    colour = {"dusk": (0.77, 0.6, 0.96), "ember": (0.95, 0.6, 0.3), "pale": (0.6, 0.93, 0.75)}[m.kind]
                    self.burst(m.x, m.y, colour)
                    self.won(m.worth * (4 if m.dive else 1), m.x, m.y, colour)
                    b.play("moth", 0.8, self.rng.uniform(0.9, 1.15))
                    hit = True
                elif self.moon and abs(self.moon[0] - s[0]) < 13 and abs(self.moon[1] - s[1]) < 8:
                    self.burst(self.moon[0], self.moon[1], (1.0, 0.95, 0.6), 34, 110)
                    self.won(self.rng.choice((100, 150, 200, 300)), self.moon[0], self.moon[1], (1.0, 0.95, 0.6))
                    self.moon, self.wicks, hit = None, 8.0, True
                    b.play("moon")
                    if b.state == "play":
                        CUPS.unlock("moon")
                elif self.hedge_at(s[0], s[1], 0):
                    hit = True
                if hit:
                    break
            if not hit and s[1] > 14:
                left.append(s)
        self.sparks = left
        if not self.moths:
            if b.state == "play":
                CUPS.unlock("night")
                if self.night >= 5:
                    CUPS.unlock("five")
                if not self.lost:
                    CUPS.unlock("whole")
            self.won(100 * min(self.night, 10), W / 2, 100, (1.0, 0.9, 0.5))
            self.dusk()

    def march(self, dt):
        """Step by step across, down at the edge and back; and those that swoop."""
        b, rows = self.board, [m for m in self.moths if not m.dive]
        self.beat -= dt
        if self.beat <= 0 and rows:
            k = len(self.moths) / self.many
            self.beat = 0.045 + (0.56 - 0.025 * min(8, self.night)) * k ** 1.15
            self.wing += 1
            b.play("step", 0.5, (1.0, 0.89, 0.79, 0.67)[self.wing % 4])
            edge = max(m.x for m in rows) > W - 14 if self.way > 0 else min(m.x for m in rows) < 14
            if edge and not self.drop:
                self.way, self.drop = -self.way, True
                for m in rows:
                    m.y += 8
            else:
                self.drop = False
                for m in rows:
                    m.x += 4 * self.way
        if self.night > 1 and rows and self.rng.random() < dt * 0.10 * min(6, self.night):
            m = self.rng.choice(rows)
            m.dive, m.t, m.side = (m.x, m.y), 0.0, 1 if self.x > m.x else -1
            b.play("swoop", 0.6)
        for m in [m for m in self.moths if m.dive]:
            m.t += dt
            m.y += (52 + 8 * min(6, self.night)) * dt
            m.x += (math.sin(m.t * 3.4) * 62 * m.side + (self.x - m.x) * 0.5) * dt
            if self.rng.random() < dt * 0.8:
                self.dust.append([m.x, m.y + 6, 95.0])
            if abs(m.x - self.x) < 14 and abs(m.y - FLOOR) < 13:
                self.moths.remove(m)
                self.out()
            elif m.y > H + 10:                           # (round again, back to its row)
                m.y, m.dive = 20, None
                near = rows[0] if rows else m
                m.x = near.x + 22 * round((m.x - near.x) / 22)
        if any(m.y > 176 for m in rows):
            for m in rows:
                if m.y > 176:
                    self.hedge_at(m.x, m.y, 4)
            if any(m.y > FLOOR - 9 for m in rows):       # they've got to the lamps
                self.lamps = 0
                self.out()
        self.next_moon -= dt
        if self.moon is None and self.next_moon <= 0:
            side = self.rng.choice((-1, 1))
            self.moon, self.next_moon = [W / 2 - side * (W / 2 + 14), 25, side * 46, 0.0], self.rng.uniform(16, 26)
        if self.moon:
            self.moon[0] += self.moon[2] * dt
            self.moon[3] += dt
            if self.moon[3] > 0.22:
                self.moon[3] = 0.0
                b.play("flutter", 0.35)
            if not -20 < self.moon[0] < W + 20:
                self.moon = None

    def fall(self, dt):
        """The dust they shake down."""
        low = {}
        for m in self.moths:
            if not m.dive and m.y > low.get(round(m.x), m).y - 1:
                low[round(m.x)] = m
        many = min(3 + self.night, 8)
        if low and len(self.dust) < many and self.rng.random() < dt * (0.9 + 0.22 * min(self.night, 8)):
            under = sorted(low.values(), key=lambda m: abs(m.x - self.x))
            m = under[0] if self.rng.random() < 0.4 else self.rng.choice(under)
            self.dust.append([m.x, m.y + 8, 72.0 + 7 * min(self.night, 8)])
        left = []
        for d in self.dust:
            d[1] += d[2] * dt
            spark = next((s for s in self.sparks if abs(s[0] - d[0]) < 3 and abs(s[1] - d[1]) < 5), None)
            if spark is not None:
                self.sparks.remove(spark)
                self.burst(d[0], d[1], (0.8, 0.7, 1.0), 5, 40)
            elif abs(d[0] - self.x) < 9 and FLOOR - 9 < d[1] < FLOOR + 6 and self.dead <= 0:
                self.out()
                return
            elif d[1] < FLOOR + 6 and not self.hedge_at(d[0], d[1] + 2):
                left.append(d)
        self.dust = left

    def revive(self):
        """Bought back with a nickel (andopy_gui.prizes): a lantern more, and the moths up out of reach again."""
        self.lamps, self.over, self.dead, self.wait = 1, False, 0.0, 1.6
        up = max([m.y for m in self.moths if m.dive is None], default=0.0) - 110
        for m in self.moths:
            m.dive = None
            m.y -= max(0.0, up)

    def skip(self):
        """What the rainbow cube does: on to the next night."""
        self.dead = 0.0
        self.dusk()

    def out(self):
        """The lantern's out."""
        self.lamps = max(0, self.lamps - 1)
        self.lost, self.dead, self.shake, self.wicks = True, 1.7, 1.0, 0.0
        self.burst(self.x, FLOOR - 6, (1.0, 0.7, 0.3), 40, 120)
        self.board.play("out")
        rumble.play("crash")

    # ----------------------------------------------------------------- how it plays by itself
    def bot(self):
        away = 0.0
        for d in self.dust:
            if abs(d[0] - self.x) < 14 and d[1] > FLOOR - 70:
                away += 1.0 if self.x >= d[0] else -1.0
        if away:
            return (max(-1.0, min(1.0, away)), 0.0), {"a"} if self.board.clock % 0.4 < 0.2 else set()
        if not self.moths:
            return (0.0, 0.0), set()
        m = min(self.moths, key=lambda m: abs(m.x - self.x) - m.y * 0.4)
        aim = m.x + self.way * 7 - self.x
        return (max(-1.0, min(1.0, aim / 6)), 0.0), {"a"} if abs(aim) < 7 and self.board.clock % 0.3 < 0.15 else set()

    # ----------------------------------------------------------------- what's seen
    def draw(self):
        b = self.board
        dx = round(math.sin(b.clock * 70) * 2 * self.shake)
        the_town(b.clock, 1.0 if self.dead > 0 else 0.0)
        for i, h in enumerate(self.hedges):
            for r, row in enumerate(h):
                for c, q in enumerate(row):
                    if q != ".":
                        colour = P[q]
                        b.rect(self.hedge_x(i) + c * 2 + dx, 180 + r * 2, 2, 2, tuple(v / 255 for v in colour))
        for m in self.moths:
            b.glow(m.x + dx, m.y, 15, GLOWS[m.kind], 0.45)
            wing = int(b.clock * 10) if m.dive else self.wing
            b.sprite(m.kind, m.x + dx, m.y, wing, turn=math.sin(m.t * 3.4) * 24 * m.side if m.dive else 0)
        if self.moon:
            b.glow(self.moon[0], self.moon[1], 32, (1.0, 0.85, 0.4))
            b.sprite("moon", self.moon[0], self.moon[1] + math.sin(b.clock * 8),
                     wide=0.8 + 0.2 * math.sin(b.clock * 12))
        for d in self.dust:
            b.sprite("dust", d[0], d[1], int(b.clock * 10))
        for s in self.sparks:
            b.glow(s[0], s[1], 11, (1.0, 0.6, 0.2), 0.9)
            b.line(s[0], s[1] + 5, s[0] + s[2] * 0.02, s[1] - 3, (1.0, 0.95, 0.65), 2)
        if self.dead <= 0:
            b.glow(self.x, FLOOR - 7, 36 + 14 * bool(self.wicks) + 2 * math.sin(b.clock * 9), (1.0, 0.62, 0.22), 0.8)
            b.sprite("cart", self.x, FLOOR + 7, foot=True)
        for x, y, _, _, t, c in self.bits:
            b.rect(round(x), round(y), 2 if t > 0.3 else 1, 2 if t > 0.3 else 1, (*c, min(1.0, t * 3)))
        for x, y, text, t, c in self.words:
            b.text(x, y, text, (*c, min(1.0, t * 3)), at="middle")
        b.text(6, 4, f"{self.score:,}")
        b.text(W / 2, 4, f"NIGHT {self.night}", (0.75, 0.80, 0.95), at="middle")
        for i in range(max(0, self.lamps - 1)):
            b.disc(W - 10 - 10 * i, 7, 4, (0.5, 0.3, 0.1))
            b.disc(W - 10 - 10 * i, 7, 2, (1.0, 0.9, 0.55))
        if self.wait > 0 and self.dead <= 0:
            b.text(W / 2, 148, f"NIGHT {self.night}", (1.0, 0.9, 0.5), 2, "middle")


def title(b):
    the_town(b.clock)
    for i, (k, n) in enumerate((("dusk", 30), ("ember", 20), ("pale", 10))):
        b.sprite(k, 112, 118 + i * 16, int(b.clock * 2))
        b.text(130, 115 + i * 16, f"= {n} points", (0.85, 0.88, 1.0))
    b.sprite("moon", 214, 134, wide=0.9 + 0.1 * math.sin(b.clock * 6))
    b.text(214, 146, "= ?", (0.85, 0.88, 1.0), at="middle")


T = arcade.tone
board = arcade.Board("Mothfall", Night, buttons={"a": "Spark"}, art=title, name="mothfall",
                     best=[(6000, "WIK"), (4000, "LUM"), (2500, "TAL"), (1500, "EMB"), (800, "DIM")],
                     about="They've come for the town's lamps. Keep yours lit!")
board.pictures(pictures())
board.sounds({
    "spark": T(1500, 380, 0.13, volume=0.22, duty=0.25), "step": T(92, 70, 0.10, "triangle", 0.8),
    "moth": arcade.mixed(arcade.crash(0.22, 2, 0.25), T(700, 180, 0.18, volume=0.22)),
    "swoop": T(900, 260, 0.6, "triangle", 0.35, wobble=0.12), "flutter": T(620, 760, 0.09, volume=0.18, duty=0.25),
    "moon": arcade.mixed(*((0.07 * i, T(n, None, 0.2, volume=0.2, duty=0.25))
                           for i, n in enumerate((523, 659, 784, 1047, 1319)))),
    "out": arcade.mixed(arcade.crash(1.1, 5, 0.55, 1.6, 22), T(300, 40, 0.9, "saw", 0.25)),
    "lamp": arcade.mixed(*((0.1 * i, T(n, None, 0.18, volume=0.25)) for i, n in enumerate((784, 988, 1175, 1568)))),
    "night": arcade.tune(("a3 - e4 - c4 - e4 - a4 _ _ _", "square", 0.16), ("a2 _ _ _ e2 _ _ _ a2 _ _ _", "triangle",
                                                                            0.4), pace=0.11)})
board.play_forever()
