"""Paper Squadron: a shooting game of the arcade kind (andopy_gui.arcade), folded out of paper. It's a wet afternoon,
the desk by the window is yours, and the origami box has been left open. They come out in loops, line up across the
cutting mat, and then they dive: cranes, frogs that shoot ink, and swans.

You fly a paper dart that throws paper clips. A swan sometimes comes half-way down and lets out its string: if it
catches your dart, up it goes, and it's on their side. Fold up that swan while it dives and you get the dart back, right
beside yours, and throw two at a time. Fold it up while it's in line and the dart's gone with it.

Every third sheet they only fly by, forty of them, in five loops: get them all. Three darts, and one more at 20,000.

Keys: left and right (or A and D), Z or Space to throw. A gamepad's stick and A, or thumbs. In the hub's game room in a
headset it's one of the cabinets.
"""
import math

from andopy_gui import arcade, awards, rumble

W, H, DECK = 320, 240, 216
CUPS = awards.Awards("paper_squadron", [
    awards.Award("sheet", "Turn Over", "Clear a sheet", icon="quest"),
    awards.Award("two", "Two of a Kind", "Get your dart back from a swan", icon="xp"),
    awards.Award("fly", "Fly-past", "Hit all forty as they fly by", icon="trophy"),
    awards.Award("folds", "Recycling", "Fold up five hundred of them", icon="favourite", goal=500)])
# the kinds: what they're worth in line and diving, how many hits, their paper's two colours
KINDS = {"crane": (50, 100, 1, (0.95, 0.42, 0.44), (0.72, 0.22, 0.30)),
         "frog": (80, 160, 1, (0.72, 0.88, 0.30), (0.34, 0.56, 0.16)),
         "swan": (150, 400, 2, (0.98, 0.97, 0.92), (0.66, 0.70, 0.86))}
ROWS = ("....ssss....", "..ffffffff..", "..ffffffff..", ".cccccccccc.", ".cccccccccc.")

board = None                                             # (made at the end)


def path(kind, u, side):
    """The ways in: where they are, u from 0 to 1. side: 1, or -1 for the same from the other side."""
    if kind == 0:                                        # (down from the top, a loop, and up)
        if u < 0.4:
            x, y = 40 + 190 * u, -12 + 330 * u
        elif u < 0.8:
            a = (u - 0.4) / 0.4 * math.tau
            x, y = 116 + 34 * math.sin(a), 154 - 34 * math.cos(a)
        else:
            x, y = 116 + 110 * (u - 0.8), 120 - 200 * (u - 0.8)
    elif kind == 1:                                      # (in from the side, low, and a loop)
        if u < 0.4:
            x, y = -160 + 330 * u / 0.4 * 0.9 + 14, 178 - 20 * u
        elif u < 0.8:
            a = (u - 0.4) / 0.4 * math.tau
            x, y = 151 + 36 * math.sin(a), 134 + 36 * math.cos(a)
        else:
            x, y = 151 - 60 * (u - 0.8), 170 - 420 * (u - 0.8)
    else:                                                # (a long wave down the middle)
        x, y = 160 + 110 * math.sin(u * 8.5), -12 + 190 * math.sin(u * math.pi * 0.72)
    return (x - 160) * side + 160, y


class Paper:
    """One of them. slot: its place in the line; doing: "in", "line", "dive", "home", "string"."""

    def __init__(self, kind, slot, way, side, wait):
        self.kind, self.slot, self.way, self.side, self.wait = kind, slot, way, side, wait
        self.u, self.doing, self.t, self.left = 0.0, "in", 0.0, KINDS[kind][2]
        self.x, self.y, self.turn, self.shots, self.held = -40.0, -40.0, 180.0, 0, False
        self.x0 = self.y0 = self.aim = 0.0
        self.lead = None


class Sheet(arcade.Go):
    """One go."""
    END = "OUT OF PAPER"

    def __init__(self, b):
        super().__init__(b)
        self.round, self.double = 0, False
        self.x, self.dead, self.safe, self.caught = 160.0, 0.0, 0.0, None
        self.next_sheet()

    def next_sheet(self):
        self.round += 1
        self.clips, self.ink, self.t, self.done, self.wait = [], [], 0.0, 0.0, 1.8
        self.next_dive, self.hits, self.free = 2.5, 0, None
        self.show = self.round % 3 == 0
        self.papers = []
        if self.show:
            for g in range(5):
                for i in range(8):
                    kind = "swan" if g == 4 else ("crane", "frog")[g % 2]
                    side = 1 if (g + i % 2 * (g % 2)) % 2 == 0 else -1
                    p = Paper(kind, None, g % 3, side, 0.6 + g * 4.4 + 0.24 * i)
                    p.left = 1
                    self.papers.append(p)
        else:
            many = [(q, (r, c)) for r, row in enumerate(ROWS) for c, q in enumerate(row) if q != "."]
            names = {"s": "swan", "f": "frog", "c": "crane"}
            order = sorted(many, key=lambda m: (abs(m[1][1] - 5.5) // 2, m[1][0]))
            for i, (q, slot) in enumerate(order):
                g = i // 8
                self.papers.append(Paper(names[q], slot, g % 3, 1 if (g + (i % 2 if g % 3 == 2 else 0)) % 2 else -1,
                                         0.4 + g * 2.6 + 0.2 * (i % 8)))
        self.board.play("round")

    def revive(self):
        self.bought()
        self.dead, self.safe, self.double, self.caught = 0.0, 3.0, False, None

    def skip(self):
        """What the rainbow cube does: on to the next sheet."""
        self.next_sheet()

    def place(self, slot):
        r, c = slot
        wide = 1.0 + 0.055 * math.sin(self.t * 1.1)
        return 160 + (c - 5.5) * 20 * wide + 9 * math.sin(self.t * 0.5), 36 + r * 17 + 1.5 * math.sin(self.t * 1.1)

    # ----------------------------------------------------------------- 60 times a second
    def step(self, dt):
        over = self.tick(dt)
        b = self.board
        self.t, self.wait, self.safe = self.t + dt, max(0.0, self.wait - dt), max(0.0, self.safe - dt)
        if self.dead:
            self.dead += dt
            if self.dead > 2.0 and not over and not self.spent():
                self.dead, self.safe, self.x = 0.0, 2.0, 160.0
        elif self.caught is None and not over:
            sx = b.stick[0] if abs(b.stick[0]) > 0.2 else 0.0
            edge = 20 if self.double else 11
            self.x = max(edge, min(W - edge, self.x + sx * 132 * dt))
            if "a" in b.pressed and len(self.clips) < (4 if self.double else 2):
                self.clips += [[x, DECK - 12] for x in ((self.x - 9, self.x + 9) if self.double else (self.x,))]
                b.play("clip", 0.4, self.rng.uniform(0.96, 1.05))
        elif self.caught is not None:                    # (going up on a string)
            q = self.caught
            q[1] += (q[2].y + 14 - q[1]) * min(1.0, dt * 2.2)
            q[0] += (q[2].x - q[0]) * min(1.0, dt * 3)
            if q[1] < q[2].y + 20:
                q[2].held, q[2].doing, q[2].x0, q[2].t = True, "home", q[2].x, 0.0
                self.caught = None
                if not self.spent():
                    self.safe, self.x = 2.0, 160.0
        for q in self.clips:
            q[1] -= 300 * dt
        for q in self.ink:
            q[0], q[1] = q[0] + q[2] * dt, q[1] + q[3] * dt
        self.clips = [q for q in self.clips if q[1] > -6]
        self.ink = [q for q in self.ink if q[1] < H + 6]
        if self.free is not None:                        # (the dart that was got back comes down)
            q = self.free
            q[2] += dt
            q[0] += (self.x + 18 - q[0]) * min(1.0, dt * 3)
            q[1] = min(DECK, q[1] + 62 * dt)
            if q[1] >= DECK and abs(q[0] - self.x - 18) < 3 and not self.dead:
                self.double, self.free = True, None
                self.x = min(W - 20, self.x + 9)
                b.play("more")
                if b.state == "play":
                    CUPS.unlock("two")
        if not self.wait:
            for p in self.papers:
                self.flies(p, dt)
            self.dives(dt)
        self.hit()
        self.papers = [p for p in self.papers if p.left > 0]
        if not self.papers and not self.done:
            self.done = 0.001
            if self.show:
                self.won(10000 if self.hits == 40 else 100 * self.hits, 160, 130, (1.0, 0.9, 0.5))
            b.play("clear")
            if b.state == "play" and (not self.show or self.hits == 40):
                CUPS.unlock("fly" if self.show else "sheet")
        elif self.done and not self.dead and self.caught is None:
            self.done += dt
            if self.done > 2.4:
                self.next_sheet()

    def flies(self, p, dt):
        fast = 1.0 + 0.05 * min(8, self.round)
        x, y = p.x, p.y
        p.t += dt
        if p.doing == "in":
            if p.wait > 0:
                p.wait -= dt
                return
            p.u += dt * 0.42 * fast
            if p.u >= 1.0:
                if self.show:
                    p.left = 0
                    return
                p.doing, p.x0, p.t = "home", p.x, 0.0
            p.x, p.y = path(p.way, min(1.0, p.u), p.side)
            if self.show and p.u > 0.8:                  # (away over the top)
                p.y -= (p.u - 0.8) * 500
        elif p.doing == "home":                          # (to its place)
            hx, hy = self.place(p.slot)
            d = max(0.1, math.hypot(hx - p.x, hy - p.y))
            v = min(d, 150 * fast * dt)
            p.x, p.y = p.x + (hx - p.x) / d * v, p.y + (hy - p.y) / d * v
            if d < 2:
                p.doing = "line"
        elif p.doing == "line":
            p.x, p.y = self.place(p.slot)
        elif p.doing == "dive":
            v = 96 * fast
            if p.t < 0.9:                                # (over, in a small loop)
                a = p.t / 0.9 * math.pi * 1.1
                p.x += math.cos(a) * 70 * p.side * dt
                p.y += (-math.cos(a) * 20 + 50 * a / math.pi) * dt - math.sin(a) * 18 * dt
            else:
                want = max(-1.0, min(1.0, (p.aim - p.x) / 60)) + 0.75 * math.sin(p.t * 3.1) * p.side
                p.x += want * v * 0.85 * dt
                p.y += v * dt
                if p.y < 150 and self.rng.random() < dt * (0.5 + 0.12 * min(8, self.round)) and p.shots:
                    p.shots -= 1
                    self.ink.append([p.x, p.y + 8, (self.x - p.x) * 0.45, 112.0 + 5 * min(8, self.round)])
                    self.board.play("ink", 0.35)
            if p.y > H + 14:                             # (and in again at the top)
                p.y, p.doing, p.t = -12.0, "home", 0.0
                p.x = max(20, min(W - 20, p.x))
        elif p.doing == "string":
            to = 104.0
            if p.y < to and p.t < 3:
                p.x += (p.aim - p.x) * dt * 1.2
                p.y += 70 * dt
                p.u = 0.0
            else:
                was, p.u = p.u, p.u + dt
                if was == 0:
                    self.board.play("string", 0.7)
                if p.u > 0.8 and p.u < 3.2 and abs(p.x - self.x) < 20 and self.caught is None \
                        and not self.dead and not self.safe:
                    self.board.play("caught")
                    if self.double:                      # (only the one)
                        self.double = False
                        self.goes += 1
                    self.caught = [self.x, float(DECK), p]
                    self.clips = []
                if p.u > 3.6 and self.caught is None:
                    p.doing, p.t = "dive", 0.9
        dx, dy = p.x - x, p.y - y
        if p.doing in ("in", "dive", "home") and abs(dx) + abs(dy) > 0.2:
            to = math.degrees(math.atan2(dx, -dy))
            p.turn += ((to - p.turn + 180) % 360 - 180) * min(1.0, dt * 12)
        else:
            p.turn += ((0 - p.turn + 180) % 360 - 180) * min(1.0, dt * 6)

    def dives(self, dt):
        if self.show or any(p.doing == "in" for p in self.papers) and self.round < 4:
            return
        line = [p for p in self.papers if p.doing == "line"]
        self.next_dive -= dt * (1.6 if len(self.papers) < 10 else 1.0)
        if self.next_dive > 0 or not line or self.dead or self.caught is not None:
            return
        self.next_dive = max(0.7, 2.3 - 0.13 * self.round) * self.rng.uniform(0.7, 1.3)
        if sum(p.doing in ("dive", "string") for p in self.papers) >= 2 + min(5, self.round // 2):
            return
        p = self.rng.choice(sorted(line, key=lambda p: -abs(p.x - 160))[:9] + [q for q in line if q.kind == "swan"])
        p.side, p.t, p.aim = 1 if p.x > 160 else -1, 0.0, self.x + self.rng.uniform(-30, 30)
        p.shots, p.doing = 1 + (p.kind == "frog") + min(2, self.round // 4), "dive"
        self.board.play("dive", 0.45)
        if p.kind == "swan":
            if not p.held and not any(q.held or q.doing == "string" for q in self.papers) and not self.double \
                    and self.free is None and self.goes > 1 and self.rng.random() < 0.55:
                p.doing, p.aim, p.u = "string", max(30, min(W - 30, self.x)), 0.0
            else:                                        # (with two frogs, if they're there)
                for q in [q for q in line if q.kind == "frog" and abs(q.slot[1] - p.slot[1]) < 3][:2]:
                    q.side, q.t, q.aim, q.doing, q.shots = p.side, -0.1, p.aim + self.rng.uniform(-25, 25), "dive", 1

    def hit(self):
        b, darts = self.board, (self.x - 9, self.x + 9) if self.double else (self.x,)
        for c in list(self.clips):
            for p in self.papers:
                if p.left > 0 and abs(p.x - c[0]) < 10 and abs(p.y - c[1]) < 9:
                    self.clips.remove(c)
                    self.folded(p)
                    break
        if self.dead or self.caught is not None or self.safe or self.ended:
            return
        for x in darts:
            for q in self.ink:
                if abs(q[0] - x) < 6 and abs(q[1] - DECK) < 9:
                    q[1] = 999
                    b.play("splat")
                    self.lost(x)
                    return
            for p in self.papers:
                if p.left > 0 and abs(p.x - x) < 13 and abs(p.y - DECK) < 13:
                    p.left = 1
                    self.folded(p)
                    self.lost(x)
                    return

    def folded(self, p):
        b = self.board
        p.left -= 1
        if p.left > 0:
            b.play("tear", 0.6)
            self.burst(p.x, p.y, (KINDS[p.kind][3],), 5)
            return
        line, dive, _, a, c = KINDS[p.kind]
        moving = p.doing in ("dive", "string")
        self.won(100 if self.show else dive if moving else line, p.x, p.y - 6)
        self.hits += 1
        self.burst(p.x, p.y, (a, c, (1.0, 1.0, 1.0)), 18, 90, 40)
        b.play("fold", 0.7, self.rng.uniform(0.9, 1.15))
        if b.state == "play":
            CUPS.add("folds")
        if p.held:
            if moving or p.doing == "home":
                self.free = [p.x, p.y, 0.0]
                b.play("round")
            else:
                self.burst(p.x, p.y + 12, ((0.4, 0.7, 1.0), (1.0, 1.0, 1.0)), 14)
        if self.caught is not None and self.caught[2] is p:              # (shot down as it reeled you in)
            self.x, self.caught, self.safe = max(11, min(W - 11, self.caught[0])), None, 1.5

    def lost(self, x):
        b = self.board
        self.burst(x, DECK, ((0.45, 0.72, 1.0), (1.0, 1.0, 1.0)), 30, 110, 60)
        b.play("out")
        if b.state == "play":
            rumble.play("crash")
        if self.double:                                  # (there's still the other)
            self.double, self.safe = False, 1.0
            self.x += 9 if x < self.x else -9
        else:
            self.dead, self.clips = 0.001, []

    # ----------------------------------------------------------------- how it plays by itself
    def bot(self):
        if self.dead or self.caught is not None:
            return (0.0, 0.0), set()
        lean, near = 0.0, 1e9
        for x, y, vx, vy in [(q[0], q[1], q[2], q[3]) for q in self.ink] + [
                (p.x, p.y, 0.0, 96.0) for p in self.papers if p.doing == "dive"]:
            t = (DECK - y) / max(1.0, vy)
            if 0 < t < 0.75:
                d = x + vx * t - self.x
                if abs(d) < 24 and t < near:
                    near, lean = t, -1.0 if d > 0 else 1.0
                    if not 24 < self.x + lean * 20 < W - 24:
                        lean = -lean
        go = [p for p in self.papers if p.y > 0 and p.left > 0 and p.doing != "in" or self.show and p.y > 0]
        shoot = False
        if go:
            def lead(p):
                t = (DECK - p.y) / 300
                return p.x + (path(p.way, min(1, p.u + t * 0.42), p.side)[0] - p.x if p.doing == "in" else 0)
            p = min(go, key=lambda p: abs(lead(p) - self.x) - p.y * 0.35 - 80 * p.held * (p.doing == "dive"))
            d = lead(p) - self.x
            shoot = abs(d) < 9
            if not lean and p.doing != "string":
                lean = max(-1.0, min(1.0, d / 10))
            elif p.doing == "string" and not lean:
                lean = -1.0 if d > 0 else 1.0
        return (lean, 0.0), {"a"} if shoot and self.board.clock % 0.24 < 0.12 else set()

    # ----------------------------------------------------------------- what's seen
    def draw(self):
        b = self.board
        desk(b, self.t)
        for p in self.papers:
            if p.doing == "string" and p.u > 0:
                self.string(p)
        for x, y in self.clips:
            b.line(x, y - 4, x, y + 4, (0.30, 0.34, 0.44), 3.4)
            b.line(x, y - 4, x, y + 4, (0.86, 0.90, 1.0), 1.6)
        for q in self.ink:
            b.glow(q[0], q[1], 7, (0.6, 0.4, 1.0), 0.6)
            b.disc(q[0], q[1], 2.6, (0.74, 0.62, 1.0))
            b.disc(q[0] - q[2] * 0.03, q[1] - 5, 1.5, (0.60, 0.45, 0.95, 0.6))
        for p in self.papers:
            if p.wait <= 0 or p.doing != "in":
                flap = math.sin(b.clock * (15 if p.doing == "dive" else 6) + (p.slot or (0, 0))[1])
                paper(b, p.kind, p.x, p.y, p.turn, flap, p.left < KINDS[p.kind][2] and not self.show)
                if p.held:
                    dart(b, p.x, p.y + 15, 180, (1.0, 0.5, 0.45))
        if self.caught is not None:
            dart(b, self.caught[0], self.caught[1], b.clock * 500)
        if self.free is not None:
            dart(b, self.free[0], self.free[1], self.free[2] * 400 if self.free[1] < DECK else 0)
        if not self.dead and self.caught is None and not self.ended and not (self.safe and int(b.clock * 16) % 2):
            for x in (self.x - 9, self.x + 9) if self.double else (self.x,):
                dart(b, x, DECK, 0)
        for i in range(max(0, min(6, self.goes - 1))):
            dart(b, 10 + 14 * i, H - 9, 0, grow=0.6)
        text = None
        if self.wait:
            text = "THEY'RE ONLY FLYING BY" if self.show else f"SHEET {self.round}"
        elif self.done and self.show:
            text = "ALL FORTY!" if self.hits == 40 else f"{self.hits} OF 40"
        self.over_all(f"SHEET {self.round}", text)

    def string(self, p):
        """What a swan lets down: a cone of loops of string."""
        b, k = self.board, min(1.0, p.u / 0.8) * (1 if p.u < 3.0 else max(0.0, (3.6 - p.u) / 0.6))
        if self.caught is not None:
            k = 1.0
        n = int(12 * k)
        for i in range(n):
            y, r = p.y + 12 + i * 9, 3 + i * 1.7
            hue = ((1.0, 0.55, 0.50), (1.0, 0.90, 0.60), (0.60, 0.80, 1.0))[(i + int(self.t * 12)) % 3]
            for j in range(6):
                a0, a1 = j / 6 * math.tau, (j + 1) / 6 * math.tau
                b.line(p.x + math.cos(a0) * r, y + math.sin(a0) * 3, p.x + math.cos(a1) * r, y + math.sin(a1) * 3,
                       (*hue, 0.85), 1.1)


def facet(b, x, y, turn, corners, hue, grow=1.0):
    """A flat piece of paper: its corners (three or four), turned."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    q = [(x + (px * c - py * s) * grow, y + (px * s + py * c) * grow) for px, py in corners]
    b._quad((q[0], q[1], q[2], q[-1]), b._white * 2, hue)


def dart(b, x, y, turn, hue=(0.50, 0.76, 1.0), grow=1.0):
    dark = tuple(v * 0.55 for v in hue)
    facet(b, x, y, turn, ((0, -10), (-9, 7), (-2, 4)), hue, grow)
    facet(b, x, y, turn, ((0, -10), (9, 7), (2, 4)), tuple(v * 0.86 for v in hue), grow)
    facet(b, x, y, turn, ((0, -10), (-2, 4), (0, 9)), dark, grow)
    facet(b, x, y, turn, ((0, -10), (2, 4), (0, 9)), tuple(v * 0.8 for v in dark), grow)


def paper(b, kind, x, y, turn, flap, hurt=False, grow=1.0):
    """An origami one, its head up the way it's going."""
    a, d = KINDS[kind][3:]
    if hurt:
        a, d = (0.72, 0.76, 1.0), (0.44, 0.46, 0.80)
    m = tuple((p + q) / 2 for p, q in zip(a, d))
    if kind == "crane":
        w = 9 + 1.5 * flap
        for s in (-1, 1):
            facet(b, x, y, turn, ((0, -2), (s * w, -5 + 4 * flap), (s * 3, 4)), a if s < 0 else m, grow)
        facet(b, x, y, turn, ((-3, 1), (0, -3), (3, 1), (0, 9)), d, grow)
        facet(b, x, y, turn, ((-1.6, 0), (0, -10), (1.6, 0)), a, grow)
        facet(b, x, y, turn, ((0, -10), (1.6, -6), (3.6, -7)), d, grow)
    elif kind == "frog":
        k = 2 * flap
        for s in (-1, 1):
            facet(b, x, y, turn, ((s * 3, 3), (s * 9, 1 + k), (s * 7, 8 + k), (s * 4, 6)), d, grow)
            facet(b, x, y, turn, ((s * 3, -3), (s * 9, -7 - k), (s * 5, 0)), m, grow)
            facet(b, x, y, turn, ((0, -8), (s * 6, -3), (0, 7)), a if s < 0 else m, grow)
            facet(b, x, y, turn, ((s * 1.5, -7), (s * 4.5, -8), (s * 3.5, -4)), (0.12, 0.16, 0.16), grow)
    else:
        w = 11 + 1.5 * flap
        for s in (-1, 1):
            wing = (0, -3), (s * w, -7 + 4 * flap), (s * (w - 1), 0), (s * 3, 6)
            facet(b, x, y, turn, wing, a if s < 0 else m, grow)
            facet(b, x, y, turn, ((0, 0), (s * 5, 5), (0, 10)), d if s < 0 else m, grow)
        facet(b, x, y, turn, ((-1.8, 1), (-1, -11), (1.4, -11), (1.8, 1)), a, grow)
        facet(b, x, y, turn, ((-1, -11), (1.4, -12), (3.6, -8), (0.6, -8)), (1.0, 0.62, 0.25), grow)


def desk(b, t):
    """The cutting mat, going by, and the edge of the desk."""
    b.rect(0, 0, W, H, (0.035, 0.115, 0.135))
    y, n = t * 14 % 16, int(t * 14 // 16)
    for i in range(21):
        b.rect(i * 16, 0, 1, H, (0.30, 0.62, 0.62, 0.42 if i % 5 == 0 else 0.16))
    for i in range(-1, 16):
        b.rect(0, i * 16 + y, W, 1, (0.30, 0.62, 0.62, 0.42 if (i - n) % 5 == 0 else 0.16))
    for i in range(7):                                   # doodles, going by with it
        x, v = 50 + (i * 97) % 240, (i * 83 + t * 14) % 330 - 40
        hue = (0.75, 0.90, 0.88, 0.20)
        if i % 3 == 0:                                   # (a cloud)
            for dx, dy, r in ((-9, 0, 6), (0, -4, 8), (9, 0, 6)):
                ring(b, x + dx, v + dy, r, hue, math.pi, math.tau)
            b.line(x - 15, v, x + 15, v, hue, 1)
        elif i % 3 == 1:                                 # (a sun)
            ring(b, x, v, 7, hue)
            for j in range(8):
                c, s = math.cos(j * math.pi / 4), math.sin(j * math.pi / 4)
                b.line(x + c * 10, v + s * 10, x + c * 14, v + s * 14, hue, 1)
        else:                                            # (loops of a pencil)
            for j in range(4):
                ring(b, x + j * 7 - 10, v, 6, hue)
    b.rect(0, DECK + 12, W, H, (0.80, 0.60, 0.40))       # the edge of the desk
    b.rect(0, DECK + 12, W, 1, (0.98, 0.82, 0.60))
    for i in range(9):
        b.rect(i * 41 % W, DECK + 15 + i % 3 * 3, 30, 1, (0.68, 0.49, 0.32))


def ring(b, x, y, r, hue, a0=0.0, a1=math.tau):
    n = 9
    p = [(x + math.cos(a0 + (a1 - a0) * i / n) * r, y + math.sin(a0 + (a1 - a0) * i / n) * r) for i in range(n + 1)]
    for q, s in zip(p, p[1:]):
        b.line(*q, *s, hue, 1)


def title(b):
    desk(b, b.clock)
    for i in range(11):
        u = (b.clock * 0.16 + i * 0.045) % 1.0
        (x, y), (x1, y1) = path(2, u, 1), path(2, min(1.0, u + 0.01), 1)
        paper(b, ("crane", "frog", "crane", "swan")[i % 4], x, y + 60, math.degrees(math.atan2(x1 - x, y - y1)),
              math.sin(b.clock * 9 + i))
    dart(b, 160 + 60 * math.sin(b.clock * 0.9), DECK, 14 * math.cos(b.clock * 0.9), grow=1.6)


T = arcade.tone
board = arcade.Board("Paper Squadron", Sheet, buttons={"a": "Throw"}, art=title, name="paper_squadron",
                     best=[(30000, "ORI"), (20000, "GAM"), (13000, "KIT"), (8000, "ZED"), (4000, "PAD")],
                     about="They fold. You don't.")
board.sounds({
    "clip": T(1500, 700, 0.10, volume=0.16, duty=0.25), "ink": T(500, 180, 0.16, "sine", 0.4),
    "fold": arcade.mixed(arcade.crash(0.14, 1, 0.35), T(500, 1100, 0.12, volume=0.14)),
    "tear": arcade.crash(0.16, 2, 0.35, 0.8), "splat": arcade.crash(0.2, 8, 0.4),
    "dive": T(1100, 240, 0.8, "sine", 0.28, wobble=0.05),
    "string": arcade.mixed(*((0.11 * i, T(520 + 70 * (i % 4), None, 0.12, "triangle", 0.35)) for i in range(22))),
    "caught": arcade.mixed(*((0.09 * i, T(1000 - 55 * i, None, 0.10, volume=0.18)) for i in range(12))),
    "out": arcade.mixed(arcade.crash(0.7, 5, 0.5), T(420, 60, 0.7, "saw", 0.22)),
    "round": arcade.tune(("e4 g4 b4 e5 - b4 e5 _ _ _", "square", 0.16), ("e3 - b3 - e3 - e3 _ _ _", "triangle", 0.45),
                         pace=0.09),
    "clear": arcade.tune(("g4 b4 d5 g5 _ d5 g5 _ _", "square", 0.16), ("g2 - d3 - g2 - g2 _ _", "triangle", 0.45),
                         pace=0.1),
    "end": arcade.tune(("b4 _ g4 _ e4 _ d4 _ b3 _ _ _", "square", 0.2), ("e3 _ _ _ b2 _ _ _ e2 _ _ _", "triangle", 0.5),
                       pace=0.15),
    "more": arcade.mixed(*((0.1 * i, T(n, None, 0.18, volume=0.25)) for i, n in enumerate((784, 988, 1175, 1568))))})
board.play_forever()
