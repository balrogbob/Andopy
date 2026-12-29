"""Bookworm Bop: a game of the arcade kind (andopy_gui.arcade) for the night shift at the town library. Things come out
of the returns chutes and walk along the shelves, and they eat books. Jump up under a shelf and the books on it hop:
whatever stood there is on its back, and somebody ought to kick it into the bin before it gets up again, crosser.

Bookworms need one bop. Silverfish need two, and the first makes them quick. Inkblots hop, and can only be caught when
they're down. The gong at the bottom says "Hush!", and everything everywhere falls over; it can be rung three times.
Whoever stands about gets a visit from a reading lamp that's come loose. What's walked off one side comes on at the
other, and what gets to the bottom goes up the chute again.

Every fourth night nobody's there, and the pages of a lost book fall from the ceiling: catch them. Three goes, and one
more at 20,000.

Keys: left and right (or A and D), Z or Space to jump. A gamepad's stick and A, or thumbs. In the hub's game room in a
headset it's one of the cabinets.
"""
import math

from andopy_gui import arcade, awards, rumble

W, H, FLOOR = 320, 240, 224
CUPS = awards.Awards("bookworm_bop", [
    awards.Award("night", "Lights Out", "Clear the library for a night", icon="quest"),
    awards.Award("pages", "Well Read", "Catch every page of a lost book", icon="book"),
    awards.Award("two", "Bookends", "Kick two of them out in one go", icon="xp"),
    awards.Award("bins", "Late Returns", "Kick out a hundred", icon="favourite", goal=100)])
# shelves: (left, right, the top of the books)
SHELVES = [(0, 124, 176), (196, 320, 176), (84, 236, 132), (0, 48, 136), (272, 320, 136), (0, 140, 88), (180, 320, 88)]
THICK = 11
P = {"g": (120, 200, 96), "d": (62, 128, 66), "l": (190, 240, 140), "k": (26, 22, 34), "w": (250, 250, 240),
     "s": (176, 190, 214), "t": (110, 124, 160), "h": (232, 240, 255), "r": (226, 92, 84), "i": (52, 60, 150),
     "j": (88, 104, 214), "p": (246, 238, 214), "q": (190, 170, 130), "o": (255, 190, 80), "b": (120, 74, 44)}
WORM = (["..........ggg..|.........ggwkg.|..gg.....ggwkgg|.gllg....gggggg|gglllg..gggrrg.|gd.glllggdggg..|"
         "d...gdlgd.dg...",
         "..........ggg..|.........ggwkg.|.........ggwkgg|...gggg..gggggg|.gglllllggggrg.|gdlgdgdlldggg..|"
         "dd.d.d.d.d.d..."],
        "...............|.d..d..d..d....|gdggdggdggdggg.|glllllllllggkkg|gglllllllgggwwg|.ggggggggggggg.|"
        ".......ggg.....")
FISH = (["t.............t.|.t..........t..|..ssss.....t...|.shhsssss.tt...|sshhhssssssskss|"
         "tssssssssssskss|.tttttttttttt..|.t..t..t..t....",
         "...........t...|t..........t...|.tssss.....tt..|.shhsssss..t...|sshhhssssssskss|tssssssssssskss|"
         ".tttttttttttt..|..t..t..t..t..."],
        "..t..t..t..t...|.t..t..t..t....|.tttttttttttt..|tssssssssssskks|sshhhssssssswss|.shhsssss......|"
        "..ssss.........")
BLOT = (["....iiiii....|..iijjjjjii..|.ijjwjjjjjji.|ijjwjjjjjjjji|ijjjwkjjwkjji|ijjjwkjjwkjji|ijjjjjjjjjjji|"
         "iijjjjrrjjjii|.iiijjjjjiii.",
         ".....iii.....|....ijjji....|...ijwjjji...|...ijjjjji...|..ijwkjwkji..|..ijwkjwkji..|..ijjjjjjji..|"
         "..ijjrrjjji..|...ijjjjji...|....ijjji....|.....iii....."],
        "..i..ii...i..|.ii.iiii.ii..|iijjjjjjjjii.|ijjjjjjjjjjji|ijkkjjkkjjjji|ijjwwjjwwjjji|.iijjjjjjjii.|"
        "...iiiiiii...")
PAGE = ["ppppppp|pqqqqqp|ppppppp|pqqqqpp|ppppppp|pqqqqqp|ppppppp|pqqqppp|ppppppp",
        "..ppp..|..pqp..|..ppp..|..pqp..|..ppp..|..pqp..|..ppp..|..pqp..|..ppp..",
        "...p...|...p...|...p...|...q...|...p...|...p...|...q...|...p...|...p..."]
LAMP = (".....oo.....|....oooo....|...dddddd...|..dgggggdd..|.dggggggggd.|dddddddddddd|.oowwwwwwoo.|"
        "...owwwwo...|....owwo....")
KINDS = {"worm": dict(speed=30, hits=1, worth=800, looks=WORM), "fish": dict(speed=42, hits=2, worth=1000, looks=FISH),
         "blot": dict(speed=34, hits=1, worth=1200, looks=BLOT)}

board = None                                             # (made at the end)


def prepare(b):
    for k, q in KINDS.items():
        b.pictures({k: [arcade.paint(r, P) for r in q["looks"][0]], k + " over": arcade.paint(q["looks"][1], P)})
    b.pictures({"page": [arcade.paint(r, P) for r in PAGE], "lamp": arcade.paint(LAMP, P)})
    clips = (("idle", 295), ("run", 295), ("jump", 295), ("fall", 295), ("cheer", 270))
    for i, (c, turn) in enumerate(clips):
        b.pictures({f"Odile {c}": arcade.figure("cardigan", 4, c, 32, "characters/everyday", turn=turn)})
        yield (i + 1) / len(clips)


class Pest:
    def __init__(self, kind, side):
        self.kind, self.way = kind, 1 if side < 0 else -1
        self.x, self.y = 14 if side < 0 else W - 14, 52.0
        self.vx, self.vy, self.on, self.down, self.hits, self.cross = 0.0, 0.0, False, 0.0, 0, 0
        self.t, self.gone = 0.0, False

    @property
    def speed(self):
        return KINDS[self.kind]["speed"] * (1.0 + 0.45 * self.cross + (0.5 if self.kind == "fish" and self.hits else 0))


class Night(arcade.Go):
    """One go."""
    END = "THE BOOKS ARE EATEN"

    def __init__(self, b):
        super().__init__(b)
        self.round = 0
        self.next_night()

    def next_night(self):
        self.round += 1
        self.pests, self.pages, self.lamp, self.caught = [], [], None, 0
        self.hops, self.wait, self.done, self.late, self.kicks = [], 1.6, 0.0, 0.0, 0
        self.gongs, self.shake = 3, 0.0
        n = self.round - self.round // 4
        if self.round % 4 == 0:
            self.queue = []
            self.pages = [[self.rng.uniform(16, W - 16), -10 - 34.0 * i, i * 1.3] for i in range(20)]
        else:
            many = min(12, 3 + n)
            self.queue = ["fish" if n > 2 and i % 3 == 1 else "blot" if n > 4 and i % 4 == 2 else "worm"
                          for i in range(many)]
        self.next_in, self.side = 0.5, -1
        self.back()
        self.board.music("music", 0.32)

    def back(self):
        self.x, self.y, self.vx, self.vy, self.on = 160.0, float(FLOOR), 0.0, 0.0, True
        self.face, self.safe, self.t, self.dead = 1, 2.5, 0.0, 0.0
        self.lamp, self.late = None, 0.0

    def revive(self):
        self.bought()
        self.back()
        self.board.music("music", 0.32)

    def skip(self):
        """What the rainbow cube does: on to the next night."""
        self.next_night()

    # ----------------------------------------------------------------- 60 times a second
    def step(self, dt):
        over = self.tick(dt)
        self.t, self.shake = self.t + dt, max(0.0, self.shake - dt)
        self.wait = max(0.0, self.wait - dt)
        for q in self.hops:
            q[2] += dt
        self.hops = [q for q in self.hops if q[2] < 0.32]
        if self.dead:
            self.dead += dt
            self.vy += 420 * dt
            self.y += self.vy * dt if self.dead > 0.45 else 0
            if self.dead > 2.0 and not over and not self.spent():
                self.back()
        else:
            self.odile(dt)
        if not self.wait:
            self.comes(dt)
        for q in self.pests:
            self.crawl(q, dt)
        self.pests = [q for q in self.pests if not q.gone]
        self.falling(dt)
        if not self.dead and not over:
            self.meets()
            self.the_lamp(dt)
        if not self.done and not self.queue and not self.pages and not [q for q in self.pests if not q.gone]:
            self.done = 0.001
            self.board.music()
            self.board.play("clear")
            perfect = self.round % 4 == 0 and self.caught == 20
            if perfect:
                self.won(5000, W / 2, 96, (1.0, 0.9, 0.5))
            if self.board.state == "play" and (perfect or self.round % 4):
                CUPS.unlock("pages" if perfect else "night")
        elif self.done and not self.dead:
            self.done += dt
            if self.done > 2.0:
                self.next_night()

    def comes(self, dt):
        self.next_in -= dt
        if self.queue and self.next_in <= 0 and sum(not q.gone for q in self.pests) < 3 + self.round // 3:
            self.pests.append(Pest(self.queue.pop(0), self.side))
            self.side, self.next_in = -self.side, max(1.6, 3.4 - 0.15 * self.round)
            self.board.play("chute", 0.5)

    def shelf(self, x, y0, y1, half=0):
        """The top that's come down on at x, between those heights."""
        tops = [y for a, c, y in SHELVES if a - half <= x <= c + half and y0 - 0.01 <= y <= y1]
        return min(tops, default=FLOOR if y0 - 0.01 <= FLOOR <= y1 else None)

    def odile(self, dt):
        b = self.board
        sx = b.stick[0] if abs(b.stick[0]) > 0.25 else 0.0
        self.safe = max(0.0, self.safe - dt)
        if sx:
            self.face = 1 if sx > 0 else -1
        self.vx += (sx * 98 - self.vx) * min(1.0, dt * (9 if self.on else 3.5))
        self.x = (self.x + self.vx * dt) % W
        if self.on and "a" in b.pressed:
            self.vy, self.on, self.t = -232.0, False, 0.0
            b.play("jump", 0.5)
        elif self.on and self.shelf(self.x, self.y, self.y + 0.5, 4) is None:
            self.vy, self.on, self.t = 20.0, False, 0.2
        if self.on:
            return
        was = self.y
        self.vy = min(260.0, self.vy + (460 if self.vy > 0 or "a" in b.held else 900) * dt)
        self.y += self.vy * dt
        if self.vy > 0:
            y = self.shelf(self.x, was, self.y, 4)
            if y is not None:
                self.y, self.vy, self.on = y, 0.0, True
            return
        for a, c, y in SHELVES:                          # (her head, and the shelf over it)
            if a - 3 <= self.x <= c + 3 and was - 31 >= y + THICK >= self.y - 31:
                self.y, self.vy = y + THICK + 31, 40.0
                self.bop(self.x, y)
                return
        if self.gongs and not self.shake and abs(self.x - 160) < 15 and was - 31 >= 184 >= self.y - 31:
            self.y, self.vy = 215.0, 40.0
            self.gongs -= 1
            self.shake = 0.7
            b.play("gong")
            for q in self.pests:
                if q.on:
                    self.tips(q, 0)

    def bop(self, x, y):
        self.hops.append([x, y, 0.0])
        self.board.play("bop", 0.8)
        for q in self.pests:
            if abs(q.x - x) < 19 and abs(q.y - y) < 4 and q.on:
                self.tips(q, 1 if q.x >= x else -1)
        for p in self.pages:
            if abs(p[0] - x) < 16 and abs(p[1] - y) < 14:
                self.takes(p)

    def tips(self, q, way):
        """A pest gets a bop."""
        q.vy, q.on = -120.0, False
        q.vx = way * 26
        if q.down:                                       # (one that's down gets up again: mind that)
            q.down = 0.0
            return
        q.hits += 1
        if q.hits >= KINDS[q.kind]["hits"]:
            q.down = 0.001
            self.board.play("over", 0.6)
        else:
            self.board.play("cross", 0.6)
        self.won(10, q.x, q.y - 16)

    def crawl(self, q, dt):
        q.t += dt
        if q.gone is None or q.down < 0:                 # (on its way to the bin)
            q.vy += 380 * dt
            q.x, q.y = q.x + q.vx * dt, q.y + q.vy * dt
            q.gone = q.y > H + 20
            return
        last = len(self.pests) == 1 and not self.queue
        if q.down:
            q.down += dt
            if q.down > (9.0 if q.cross < 2 else 6.5):
                q.down, q.hits, q.cross, q.vy, q.on = 0.0, 0, min(3, q.cross + 1), -70.0, False
                self.board.play("cross", 0.6)
        if q.on and not q.down:
            v = q.way * q.speed * (1.6 if last else 1.0)
            if q.kind == "blot":
                q.vx = v
                if q.t % 1.0 < dt:
                    q.vy, q.on = -105.0, False
                v = 0.0
            q.x = (q.x + v * dt) % W
            for o in self.pests:
                if o is not q and o.on and not o.down and abs(o.y - q.y) < 3 and 0 < (o.x - q.x) * q.way < 15 \
                        and o.way != q.way:
                    q.way, o.way = -q.way, -o.way
        if q.on:
            if self.shelf(q.x, q.y, q.y + 0.5) is None:
                q.on, q.vy, q.vx = False, 0.0, 0.0 if q.down else q.way * 22
            elif q.y >= FLOOR and (q.x < 9 or q.x > W - 9) and not q.down:            # (up the chute again)
                q.x, q.y, q.way, q.on = 14 if q.way > 0 else W - 14, 52.0, q.way, False
                q.vx = q.vy = 0.0
                self.board.play("chute", 0.4)
        else:
            was = q.y
            q.vy = min(200.0, q.vy + 380 * dt)
            q.x, q.y = (q.x + q.vx * dt) % W, q.y + q.vy * dt
            if q.vy > 0:
                y = self.shelf(q.x, was, q.y)
                if y is not None:
                    q.y, q.vy, q.on, q.vx = y, 0.0, True, 0.0

    def falling(self, dt):
        """The pages of the lost book."""
        for p in self.pages:
            p[2] += dt
            if not self.wait:
                p[1] += (26 + 10 * math.sin(p[2] * 2.6)) * dt
                p[0] += math.cos(p[2] * 2.6) * 26 * dt
            if abs((p[0] - self.x + W / 2) % W - W / 2) < 12 and -34 < p[1] - self.y < 4 and not self.dead:
                self.takes(p)
        self.pages = [p for p in self.pages if p[1] < FLOOR]

    def takes(self, p):
        if p in self.pages:
            self.pages = [q for q in self.pages if q is not p]
            self.caught += 1
            self.won(100 * min(8, self.caught), p[0], p[1] - 8)
            self.board.play("page", 0.6, 1 + 0.04 * self.caught)

    def meets(self):
        b = self.board
        for q in self.pests:
            dx = (q.x - self.x + W / 2) % W - W / 2
            if q.gone or q.down < 0 or abs(dx) > 13 or not -30 < q.y - self.y < 9:
                continue
            if q.down:
                q.down, q.vy, q.vx = -1.0, -130.0, 90 * (1 if dx * self.face >= 0 else -1) * self.face
                self.kicks = self.kicks + 1 if self.late - getattr(self, "last", -9) < 0.9 else 1
                self.last = self.late
                self.won(KINDS[q.kind]["worth"] * self.kicks, q.x, q.y - 18)
                self.burst(q.x, q.y - 5, ((0.7, 0.9, 0.5), (1.0, 1.0, 0.8)), 10)
                b.play("kick", 0.8)
                if b.state == "play":
                    CUPS.add("bins")
                    if self.kicks >= 2:
                        CUPS.unlock("two")
            elif not self.safe:
                self.lost()
                return

    def the_lamp(self, dt):
        """What comes to see who's standing about."""
        self.late += dt
        if self.lamp is None:
            if self.late > max(16.0, 36.0 - 2 * self.round) and self.round % 4 and not self.done:
                left = self.x > W / 2
                self.lamp = [-10.0 if left else W + 10.0, self.y - 14, 1 if left else -1, 0.0]
                self.board.play("lamp", 0.7)
            return
        q = self.lamp
        q[3] += dt
        q[0] += q[2] * (46 + 5 * self.round) * dt
        q[1] += max(-26.0, min(26.0, self.y - 15 - q[1])) * dt
        y = q[1] + 9 * math.sin(q[3] * 5)
        if not -14 < q[0] < W + 14:
            self.lamp, self.late = None, 16.0
        elif not self.safe and abs(q[0] - self.x) < 12 and abs(y - self.y + 15) < 19:
            self.lost()

    def lost(self):
        self.dead, self.vy = 0.001, -170.0
        self.board.play("out")
        self.burst(self.x, self.y - 16, ((1.0, 0.8, 0.6), (1.0, 1.0, 1.0)), 16)
        if self.board.state == "play":
            rumble.play("crash")

    # ----------------------------------------------------------------- how it plays by itself
    def bot(self):
        if self.dead:
            return (0.0, 0.0), set()

        def away(x):
            return (x - self.x + W / 2) % W - W / 2
        up = [q for q in self.pests if not q.gone and q.down == 0 and q.y > 60]
        down = [q for q in self.pests if not q.gone and q.down > 0]
        level = [q for q in up if abs(q.y - self.y) < 20 and abs(away(q.x)) < 46]
        if level and self.on:                            # (over it, or away from it)
            q = min(level, key=lambda q: abs(away(q.x)))
            d = away(q.x)
            if abs(d) < 26:
                return (1.0 if d > 0 else -1.0, 0.0), {"a"}
            return (-1.0 if d > 0 else 1.0, 0.0), set()
        if self.pages:
            p = max(self.pages, key=lambda p: p[1] - abs(away(p[0])) * 0.5)
            return (max(-1.0, min(1.0, away(p[0]) / 10)), 0.0), set()
        for q in sorted(down, key=lambda q: abs(q.y - self.y) + abs(away(q.x))):
            d = away(q.x)
            if abs(q.y - self.y) < 6:
                return (1.0 if d > 0 else -1.0, 0.0), set()
            if q.y < self.y - 6:                         # (up to it, from beside it)
                a, c = next(((a, c) for a, c, y in SHELVES if y == q.y and a <= q.x <= c), (0, W))
                x = a - 12 if a > 4 else c + 12
                d = away(x)
                if abs(d) < 5 and self.on:
                    return (0.0, 0.0), {"a"} if self.y - q.y < 58 and self.board.clock % 0.4 < 0.3 else set()
                if not self.on and self.y < q.y + 6:
                    return (1.0 if away(q.x) > 0 else -1.0, 0.0), {"a"}
                return (max(-1.0, min(1.0, d / 8)), 0.0), {"a"} if not self.on else set()
        under = [q for q in up if q.on and 30 < self.y - q.y < 60]
        if under:
            q = min(under, key=lambda q: abs(away(q.x)))
            d = away(q.x + q.way * q.speed * 0.16)
            if abs(d) < 9 and self.on:
                return (0.0, 0.0), {"a"} if self.board.clock % 0.4 < 0.3 else set()
            return (max(-1.0, min(1.0, d / 14)), 0.0), {"a"} if not self.on and self.vy < 0 else set()
        return (max(-1.0, min(1.0, away(60 if self.board.clock % 12 < 6 else 260) / 14)), 0.0), set()

    # ----------------------------------------------------------------- what's seen
    def draw(self):
        b = self.board
        library(b, self.round)
        jolt = 3 * math.sin(self.shake * 40) * self.shake
        for a, c, y in SHELVES:
            books(b, a, c, y + jolt, [(x, 7 * math.sin(t / 0.32 * math.pi)) for x, sy, t in self.hops if sy == y])
        chutes(b)
        for i in range(self.gongs):                      # the gong, as much of it as there's left
            b.disc(160, 192, 14 - 4 * i, ((0.62, 0.42, 0.16), (0.86, 0.62, 0.22), (1.0, 0.82, 0.40))[i])
        if self.gongs:
            b.line(146, 182, 140, 174, (0.4, 0.3, 0.25))
            b.line(174, 182, 180, 174, (0.4, 0.3, 0.25))
        if self.shake:
            b.text(160, 150, "HUSH!", (1.0, 0.9, 0.5, min(1.0, self.shake * 3)), 2, "middle")
        for x, y, t in self.pages:
            b.sprite("page", x, y, (0, 1, 2, 1)[int(t * 5) % 4])
        for q in self.pests:
            hot = 0.35 * q.cross + (0.5 if q.kind == "fish" and q.hits and not q.down else 0)
            hue = (1.0, 1.0 - 0.45 * min(1, hot), 1.0 - 0.6 * min(1, hot), 1.0)
            if q.down:
                late = q.down > (7.0 if q.cross < 2 else 5.0) and int(q.t * 18) % 2
                b.sprite(q.kind + " over", q.x + late, q.y - 4, flip=q.way < 0, colour=hue,
                         turn=q.t * 500 if q.down < 0 else 0)
            else:
                f = int(q.t * (7 + 4 * q.cross)) if q.kind != "blot" else int(not q.on)
                high = b.extent(q.kind, f % b.frames(q.kind))[1]
                b.sprite(q.kind, q.x, q.y - high / 2, f, q.way < 0, colour=hue)
        self.who()
        if self.lamp is not None:
            x, y, way, t = self.lamp
            y += 9 * math.sin(t * 5)
            b.glow(x, y + 5, 26, (1.0, 0.8, 0.35), 0.8)
            b.sprite("lamp", x, y, turn=12 * math.sin(t * 9), flip=way < 0)
        for i in range(max(0, self.goes - 1)):           # (a library ticket for each)
            b.rect(6 + 12 * i, 16, 9, 6, (0.95, 0.90, 0.75))
            b.rect(7 + 12 * i, 18, 5, 1, (0.6, 0.3, 0.3))
        text = "A LOST BOOK!" if self.round % 4 == 0 else f"NIGHT {self.round}"
        if self.done and self.round % 4 == 0:
            text = f"{self.caught} OF 20 PAGES"
        self.over_all(f"NIGHT {self.round}", text if self.wait or self.done and self.round % 4 == 0 else
                      "SILENCE, PLEASE" if self.done else None)

    def who(self):
        b = self.board
        if self.safe and not self.dead and int(b.clock * 16) % 2:
            return
        if self.dead:
            clip, frame = "fall", self.dead * 10
        elif self.done and self.on:
            clip, frame = "cheer", self.t * 12
        elif not self.on:
            clip, frame = "jump", min(3, 1 + self.t * 5)
        else:
            clip, frame = ("run", self.t * 18) if abs(self.vx) > 8 else ("idle", b.clock * 8)
        for x in (self.x, self.x - W, self.x + W):
            if -14 < x < W + 14:
                b.sprite(f"Odile {clip}", x, self.y, frame, self.face < 0, (1.5, 1.5, 1.5, 1))


HUES = ((0.62, 0.22, 0.20), (0.22, 0.40, 0.52), (0.72, 0.54, 0.24), (0.28, 0.46, 0.30), (0.46, 0.28, 0.48),
        (0.80, 0.74, 0.60), (0.24, 0.26, 0.44))


def books(b, a, c, y, hops):
    """A shelf of them, spines out, and those that hop."""
    x, i = a, int(a) // 7
    while x < c:
        wide = min(c - x, 4 + (i * 5 + int(a)) % 4)
        up = sum(high * max(0.0, 1 - abs(x + wide / 2 - at) / 19) for at, high in hops)
        k, short = 0.86 + 0.28 * (i * 11 % 7) / 6, i * 3 % 5 == 0
        r, g, bl = HUES[(i * 5 + int(y) // 9) % len(HUES)]
        b.rect(x, y - up, wide - 0.6, 9, (r * k, g * k, bl * k))
        b.rect(x, y - up, wide - 0.6, 1, (min(1, r * 1.7), min(1, g * 1.7), min(1, bl * 1.7)))
        if not short:
            b.rect(x + 0.6, y - up + 3, wide - 1.8, 1, (0.92, 0.80, 0.45))
            b.rect(x + 0.6, y - up + 6, wide - 1.8, 1, (0.92, 0.80, 0.45, 0.6))
        x, i = x + wide, i + 1
    b.rect(a, y + 9, c - a, 2, (0.50, 0.32, 0.20))
    b.rect(a, y + 11, c - a, 1, (0.20, 0.12, 0.10))


def library(b, night=1):
    """After hours."""
    wall = ((0.085, 0.10, 0.17), (0.13, 0.085, 0.12), (0.075, 0.12, 0.12), (0.12, 0.10, 0.075))[(night - 1) % 4]
    for i in range(12):
        b.rect(0, i * 20, W, 20, tuple(v * (1.25 - 0.05 * i) for v in wall))
    for x in (30, 160, 290):                             # tall windows, and the moon in them
        b.rect(x - 16, 34, 32, 66, tuple(v * 0.6 for v in wall))
        b.disc(x, 34, 16, tuple(v * 0.6 for v in wall))
        b.rect(x - 13, 34, 26, 63, (0.20, 0.28, 0.46))
        b.disc(x, 34, 13, (0.20, 0.28, 0.46))
        if x == 160:
            b.disc(164, 42, 7, (0.90, 0.90, 0.80))
        b.rect(x - 1, 21, 2, 76, tuple(v * 0.8 for v in wall))
        for y in (44, 66):
            b.rect(x - 13, y, 26, 2, tuple(v * 0.8 for v in wall))
        for i in range(5):                               # its light on the floor
            b.line(x + 4 * i - 8, 100, x + 7 * i - 44, FLOOR, (0.35, 0.45, 0.70, 0.045), 9)
    for x in (95, 225):                                  # pillars
        b.rect(x - 7, 0, 14, FLOOR, tuple(v * 1.5 for v in wall))
        b.rect(x - 7, 0, 4, FLOOR, tuple(v * 1.9 for v in wall))
        b.rect(x + 4, 0, 3, FLOOR, tuple(v * 1.1 for v in wall))
        b.rect(x - 10, 14, 20, 5, tuple(v * 1.8 for v in wall))
    b.rect(0, FLOOR, W, H, (0.32, 0.20, 0.15))
    b.rect(0, FLOOR, W, 1, (0.72, 0.48, 0.32))
    for i in range(-1, 21):                              # parquet
        k = 0.85 + 0.3 * (i * 7 % 5) / 4
        b._quad(((i * 16 + 8, FLOOR + 1), (i * 16 + 24, FLOOR + 1), (i * 16 + 16, H), (i * 16, H)), b._white * 2,
                (0.34 * k, 0.21 * k, 0.15 * k))


def chutes(b):
    """The brass returns chutes: out at the top, in at the bottom."""
    for side in (0, 1):
        for y, high in ((36, 20), (FLOOR - 19, 19)):
            x = 0 if not side else W - 13
            b.rect(x, y, 13, high, (0.72, 0.52, 0.22))
            b.rect(x, y, 13, 3, (1.0, 0.82, 0.46))
            b.rect(x + (0 if side else 3), y + 5, 10, high - 5, (0.05, 0.04, 0.06))
            b.rect(x + (0 if side else 11), y + 3, 2, high - 3, (0.95, 0.72, 0.34))


def title(b):
    library(b)
    hop = max(0.0, math.sin(b.clock * 2.4)) ** 4
    books(b, 60, 260, 150, [(120, 8 * hop)])
    b.sprite("Odile jump" if hop > 0.05 else "Odile idle", 120, FLOOR - 20 * hop, 2 if hop > 0.05 else b.clock * 8)
    for i, (k, x) in enumerate((("worm", 122), ("fish", 170), ("blot", 214))):
        over = i == 0 and math.sin(b.clock * 2.4 - 0.7) > 0
        b.sprite(k + (" over" if over else ""), x, 144 - (18 * hop if not i else 0), b.clock * 6 if k != "blot" else 0,
                 flip=i == 0)


T = arcade.tone
board = arcade.Board("Bookworm Bop", Night, buttons={"a": "Jump"}, art=title, name="bookworm_bop", prepare=prepare,
                     best=[(40000, "ODI"), (26000, "PGE"), (15000, "INK"), (8000, "TOM"), (4000, "SHH")],
                     about="Bop the shelf, then kick them out. Quietly.")
board.sounds({
    "jump": T(300, 760, 0.16, volume=0.18, duty=0.25),
    "bop": arcade.mixed(arcade.crash(0.08, 4, 0.4), T(180, 90, 0.12, "triangle", 0.7)),
    "over": T(700, 320, 0.16, volume=0.2), "cross": T(200, 520, 0.18, "saw", 0.2),
    "kick": arcade.mixed(arcade.crash(0.07, 2, 0.3), (0.02, T(520, 1400, 0.2, volume=0.2))),
    "chute": arcade.mixed(arcade.crash(0.12, 9, 0.3), (0.1, T(240, 190, 0.1, "triangle", 0.5))),
    "gong": arcade.mixed(T(196, 190, 1.4, "triangle", 0.6, fade=1.5), T(293, 285, 1.1, "sine", 0.3),
                         T(523, 515, 0.7, "sine", 0.2)),
    "page": arcade.mixed(T(1319, None, 0.05, volume=0.16), (0.05, T(1760, None, 0.09, volume=0.16))),
    "lamp": T(900, 1300, 0.7, "sine", 0.3, wobble=0.12),
    "out": T(900, 120, 0.9, volume=0.25, wobble=0.1),
    "clear": arcade.tune(("g4 c5 e5 g5 - e5 g5 _ _", "square", 0.18), ("c3 - g3 - c3 - c3 _ _", "triangle", 0.45),
                         pace=0.1),
    "end": arcade.tune(("a4 _ g4 _ e4 _ c4 _ a3 _ _ _", "square", 0.2), ("a2 _ _ _ e2 _ _ _ a2 _ _ _", "triangle", 0.5),
                       pace=0.15),
    "more": arcade.mixed(*((0.1 * i, T(n, None, 0.18, volume=0.25)) for i, n in enumerate((784, 988, 1175, 1568)))),
    "music": arcade.tune(
        ("c3 - e3 - g3 - e3 - a2 - c3 - e3 - c3 - f2 - a2 - c3 - a2 - g2 - b2 - d3 - f3 -", "triangle", 0.45),
        ("- - g4 - - e4 g4 - - - a4 - - e4 a4 - - - c5 - a4 - f4 - g4 - - f4 d4 - b3 -", "square", 0.08),
        ("x - - - x - - x x - - - x - - x x - - - x - - x x - - - x - x -", "square", 0.06), pace=0.12)})
board.play_forever()
