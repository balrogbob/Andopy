"""Rindfall: a climbing game of the arcade kind (andopy_gui.arcade). A goat the size of a haycart has got to the top of
the cheese cellar, and it's kicking the cheeses down. Wren, who works in the dairy, goes up to ring the bell for help.

Three cellars, then round again, quicker. In the first the cheeses roll down the shelves: jump over them, or be on a
ladder when they come by. In the second two hoists go up and down, and the cheeses bounce. In the third the goat's own
shelf hangs on eight wedges: walk over a wedge to knock it out, and mind the hole it leaves. The butter paddle, for as
long as you have it, flattens whatever's before you. A long fall hurts. Three goes, and one more at 15,000.

Keys: the arrows or W A S D, Z or Space to jump. A gamepad's stick and A, or thumbs. In the hub's game room in a headset
it's one of the cabinets.
"""
import math
import random

from andopy_gui import arcade, awards, rumble

W, H = 320, 240
WALK, CLIMB, JUMP, DOWN = 66.0, 46.0, 132.0, 430.0       # pixels a second
FALL = 27                                                # pixels: a fall that's longer than that hurts
CUPS = awards.Awards("rindfall", [
    awards.Award("bell", "Rung", "Ring the first bell", icon="quest"),
    awards.Award("goat", "Got Your Goat", "Bring the goat's shelf down", icon="trophy"),
    awards.Award("three", "Cheese Course", "Jump three cheeses at once", icon="xp"),
    awards.Award("flat", "Fondue", "Flatten fifty cheeses", icon="apple", goal=50)])

# a shelf: (left, its height there, right, its height there). A ladder: (x, the shelf it stands on, the one it goes to);
# with True after that it's broken in the middle: a cheese can take it, and nobody else
STAGES = [
    dict(name="THE LONG SHELVES", kind="roll", start=(24, 0), goat=(282, 4), pats=((236, 1), (90, 3), (286, 2)),
         shelves=[(0, 230, 320, 224), (0, 188, 286, 196), (34, 162, 320, 154), (0, 120, 286, 128), (34, 92, 320, 84),
                  (120, 56, 206, 56)],
         ladders=[(268, 0, 1), (112, 0, 1, True), (56, 1, 2), (150, 1, 2), (264, 2, 3), (196, 2, 3, True), (58, 3, 4),
                  (170, 3, 4), (184, 4, 5)], paddles=[(20, 1), (206, 3)]),
    dict(name="THE HOISTS", kind="bounce", start=(20, 0), goat=(40, 3), pats=((168, 5), (300, 8), (24, 2)),
         shelves=[(0, 228, 92, 228), (0, 186, 70, 186), (0, 144, 70, 144), (0, 92, 84, 92), (136, 214, 194, 214),
                  (136, 166, 194, 166), (136, 122, 194, 122), (246, 228, 320, 228), (246, 186, 320, 186),
                  (246, 140, 320, 140), (236, 96, 320, 96), (120, 56, 262, 56)],
         ladders=[(20, 0, 1), (54, 1, 2), (152, 4, 5), (180, 5, 6), (300, 7, 8), (262, 8, 9), (304, 9, 10),
                  (250, 10, 11)], paddles=[], hoists=((114, -26), (220, 26))),
    dict(name="THE EIGHT WEDGES", kind="wedges", start=(160, 0), goat=(160, 4), pats=((160, 1), (60, 3), (264, 2)),
         shelves=[(0, 230, 320, 230), (12, 192, 308, 192), (24, 154, 296, 154), (36, 116, 284, 116),
                  (48, 78, 272, 78)],
         ladders=[(28, 0, 1), (160, 0, 1), (292, 0, 1), (44, 1, 2), (276, 1, 2), (112, 1, 2), (208, 1, 2), (56, 2, 3),
                  (264, 2, 3), (160, 2, 3), (72, 3, 4), (248, 3, 4)],
         paddles=[(134, 2), (186, 3)],
         wedges=[(78, 1), (242, 1), (78, 2), (242, 2), (96, 3), (224, 3), (100, 4), (220, 4)])]

P = {"y": (244, 196, 84), "o": (206, 142, 46), "d": (150, 92, 34), "w": (255, 238, 176), "r": (192, 58, 48),
     "b": (118, 76, 46), "l": (170, 116, 70), "k": (38, 26, 30), "g": (168, 174, 186), "h": (226, 230, 238),
     "p": (212, 130, 140), "m": (120, 112, 122), "n": (84, 78, 90)}
CHEESE = ("....rrrrr....|..rryyyyyrr..|.ryywyyyyyyr.|.rywyyyoyyyr.|ryyyyyyyyyyyr|ryyoyyyyyyyyr|ryyyyyyywyyyr"
          "|ryyyyyyyyyoyr|ryyyoyyyyyyyr|.ryyyyyyyoyr.|.ryyyyyyyyyr.|..rryyyyyrr..|....rrrrr....",
          "....rrrrr....|..rryyyyyrr..|.ryyyyyyyyyr.|.ryyyyyyoyyr.|ryoyyyyyyyyyr|ryyyyyyywyyyr|ryyyyyyyyyyyr"
          "|ryyyoyyyyyyyr|ryyyyyyyyyoyr|.rywyyyyyyyr.|.ryyyyoyyyyr.|..rryyyyyrr..|....rrrrr....")
MOUSE = ("......mm....|.....mppm...|...mmmmmmm..|.mmmmmmmmkm.|mmmmmmmmmmmp|mmmmmmmmmmm.|p.mm..mm....|.pp.........",
         "......mm....|.....mppm...|...mmmmmmm..|.mmmmmmmmkm.|mmmmmmmmmmmp|pmmmmmmmmmm.|.p.mm..mm...|............")
PADDLE = ".llll.|llwlll|llwlll|llwlll|llllll|.llll.|..bb..|..bb..|..bb..|..bb.."
PAT = "..wwwwww..|.wwyywyyw.|wwyyyyyyww|wyyyyyyyyw|hhhhhhhhhh|.gggggggg."
BELL = ("......yy......|.....y..y.....|......yy......|....wyyyyo....|...wyyyyyoo...|...wyyyyyoo...|..wyyyyyyyoo.."
        "|..wyyyyyyyoo..|..wyyyyyyyoo..|.wyyyyyyyyooo.|dddddddddddddd|yyyyyyyyyyoooo|......dd......")
HOLD = "rrrrrrrrrrrrrrrrrrrrrrrr|llllllllllllllllllllllll|bbbbbbbbbbbbbbbbbbbbbbbb"

board = None                                             # (made at the end)


def prepare(b):
    b.pictures({"cheese": [arcade.paint(q, P) for q in CHEESE], "mouse": [arcade.paint(q, P) for q in MOUSE],
                "paddle": arcade.paint(PADDLE, P), "pat": arcade.paint(PAT, P), "bell": arcade.paint(BELL, P, 2),
                "hold": arcade.paint(HOLD, P)})
    jobs = [("Wren", ("dairy_worker", 1), c, 31, "characters/farm", t) for c, t in (
        ("idle", 295), ("walk", 295), ("jump", 295), ("ladder_up", 180), ("hammer", 295), ("die", 295), ("cheer", 270))]
    jobs += [("goat", ("goat", 0), c, 108, "mountain/animal", 295) for c in ("idle", "attack", "die")]
    for i, (name, (which, seed), clip, high, kit, turn) in enumerate(jobs):
        b.pictures({f"{name} {clip}": arcade.figure(which, seed, clip, high, kit, turn=turn)})
        yield (i + 1) / len(jobs)


class Cheese:
    """One that rolls, bounces or (kind "mouse") has legs. on: the shelf it's on, None while it falls."""

    def __init__(self, x, y, vx, on=None, kind="cheese"):
        self.x, self.y, self.vx, self.vy, self.on, self.kind = x, y, vx, 0.0, on, kind
        self.ladder, self.jumped, self.turn, self.think = None, False, 0.0, 0.0


class Climb:
    """One go."""

    def __init__(self, b):
        self.board, self.rng = b, random.Random(5 if b.state == "demo" else None)
        self.score, self.over, self.goes, self.more = 0, False, 3, 15000
        self.round, self.stage = 0, -1
        self.words, self.bits, self.ended = [], [], 0.0
        self.next_stage()

    # ----------------------------------------------------------------- where they are
    def next_stage(self):
        self.stage += 1
        if self.stage >= len(STAGES):
            self.stage, self.round = 0, self.round + 1
        self.plan = STAGES[self.stage]
        self.wedges, self.pats = list(self.plan.get("wedges", ())), list(self.plan["pats"])
        self.time = 5000
        self.again()
        self.board.music(f"music{self.stage % 2}", 0.35)

    def again(self):
        """From the bottom of the same one."""
        self.shelves = [list(s) for s in self.plan["shelves"]]
        self.holes = [(x, s) for x, s in self.plan.get("wedges", ()) if (x, s) not in self.wedges]
        self.hoists = [[x, 240 / 3 * i + 30, v] for x, v in self.plan.get("hoists", ()) for i in range(3)]
        x, s = self.plan["start"]
        self.x, self.y, self.vx, self.vy, self.on = x, self.height(s, x), 0.0, 0.0, s
        self.face, self.doing, self.t, self.top = 1, "stand", 0.0, self.y
        self.ladder, self.paddle, self.paddles = None, 0.0, list(self.plan["paddles"])
        self.cheeses, self.wait, self.kick, self.kicked, self.won_ = [], 1.6, 1.4, 9.0, 0.0
        self.tick = 0.0

    def height(self, s, x):
        a, ya, b, yb = self.shelves[s]
        return ya + (yb - ya) * (x - a) / (b - a)

    def shelf(self, x, y0, y1):
        """The shelf that's crossed at x on the way down from y0 to y1, or None."""
        out = None
        for i, (a, _, b, _) in enumerate(self.shelves):
            if a <= x <= b and not any(s == i and abs(x - h) < 7 for h, s in self.holes):
                y = self.height(i, x)
                if y0 - 2.5 <= y <= y1 + 0.5 and (out is None or y < self.height(out, x)):
                    out = i
        return out

    def hoist(self, x, y0, y1):
        return next((h for h in self.hoists if abs(h[0] - x) < 15 and y0 - 3 <= h[1] <= y1 + 2), None)

    def won(self, n, x, y, colour=(1.0, 0.95, 0.7)):
        self.score += n
        self.words.append([x, y, str(n), 0.9, colour])
        if self.score >= self.more:
            self.more += 25000
            self.goes += 1
            self.words.append([W / 2, 104, "ANOTHER GO", 1.8, (1.0, 0.9, 0.5)])
            self.board.play("more")

    def crumbs(self, x, y, many=14, colour=(0.96, 0.78, 0.34)):
        for _ in range(many):
            a, v = self.rng.uniform(0, math.tau), self.rng.uniform(15, 85)
            self.bits.append([x, y, math.cos(a) * v, math.sin(a) * v - 40, self.rng.uniform(0.25, 0.7), colour])

    def revive(self):
        """Bought back with a nickel (andopy_gui.prizes)."""
        self.goes, self.over, self.ended = 1, False, 0.0
        self.again()
        self.board.music(f"music{self.stage % 2}", 0.35)

    def skip(self):
        """What the rainbow cube does: on to the next cellar."""
        self.next_stage()

    # ----------------------------------------------------------------- 60 times a second
    def step(self, dt):
        for q in self.bits:
            q[0], q[1], q[3], q[4] = q[0] + q[2] * dt, q[1] + q[3] * dt, q[3] + 240 * dt, q[4] - dt
        self.bits = [q for q in self.bits if q[4] > 0]
        for q in self.words:
            q[1], q[3] = q[1] - 12 * dt, q[3] - dt
        self.words = [q for q in self.words if q[3] > 0]
        self.t += dt
        if self.ended:
            self.ended += dt
            self.over = self.ended > 2.5
            return
        if self.wait > 0:
            self.wait -= dt
            return
        if self.won_:
            self.won_ += dt
            if self.won_ > 3.2:
                self.next_stage()
            return
        if self.doing == "die":
            if self.t > 1.9:
                self.goes -= 1
                if self.goes <= 0:
                    self.ended = 0.001
                    self.board.play("end")
                else:
                    self.again()
                    self.board.music(f"music{self.stage % 2}", 0.35)
            return
        self.tick += dt
        if self.tick > 1.7:
            self.tick, self.time = 0.0, max(0, self.time - 100)
            if self.time == 0:
                self.lost()
                return
        for h in self.hoists:
            h[1] = (h[1] + h[2] * dt) % 240
        self.goat(dt)
        self.roll(dt)
        self.wren(dt)

    # ----------------------------------------------------------------- the goat, and what it sends down
    def goat(self, dt):
        self.kicked += dt
        self.kick -= dt * (1.0 + 0.18 * self.round)
        if self.kick > 0:
            return
        kind, (x, s) = self.plan["kind"], self.plan["goat"]
        y = self.height(s, x)
        self.kicked = 0.0
        self.board.play("kick", 0.6)
        if kind == "roll":
            self.kick = self.rng.uniform(1.9, 3.2)
            self.cheeses.append(Cheese(x - 34, y - 6, -1, s))
        elif kind == "bounce":
            self.kick = self.rng.uniform(2.1, 3.3)
            c = Cheese(x + 30, y - 12, 74)
            c.vy = -90
            self.cheeses.append(c)
        else:
            self.kick = self.rng.uniform(2.5, 4.0)
            if len(self.cheeses) < 3 + min(3, self.round):
                side = self.rng.choice((-1, 1))
                self.cheeses.append(Cheese(x + side * 26, y - 5, side * 34, s, "mouse"))

    def roll(self, dt):
        fast = 1.0 + 0.10 * min(5, self.round)
        for c in self.cheeses:
            c.turn += dt
            if c.kind == "mouse":
                self.scurry(c, dt * fast)
            elif self.plan["kind"] == "bounce":
                c.vy += 330 * dt
                c.x, c.y = c.x + c.vx * dt * fast, c.y + c.vy * dt
                if c.x < 232 and c.vy > 0 and c.y > 86:
                    c.y, c.vy = 86, -128
                    self.board.play("bounce", 0.3)
                elif c.x >= 232:
                    c.vx = max(0.0, c.vx - 90 * dt) if c.x > 288 else c.vx
            elif c.ladder is not None:
                c.y += 58 * dt * fast
                if c.y >= self.height(c.ladder, c.x) - 6:
                    c.on, c.y = c.ladder, self.height(c.ladder, c.x) - 6
                    c.ladder, c.vx = None, self.downhill(c.on)
            elif c.on is None:
                c.vy += 380 * dt
                c.x, c.y = c.x + c.vx * 26 * dt, c.y + c.vy * dt
                s = self.shelf(c.x, c.y + 6 - c.vy * dt, c.y + 6)
                if s is not None:
                    c.on, c.y, c.vx = s, self.height(s, c.x) - 6, self.downhill(s)
                    c.vy, c.jumped = 0.0, False
                    self.board.play("bounce", 0.2, 0.8)
            else:
                was, c.x = c.x, c.x + c.vx * 82 * dt * fast
                a, _, b, _ = self.shelves[c.on]
                if not a <= c.x <= b:
                    c.on = None
                    continue
                c.y = self.height(c.on, c.x) - 6
                for q in self.plan["ladders"]:           # (some of them take a ladder, if you're further down)
                    if q[2] == c.on and (was - q[0]) * (c.x - q[0]) <= 0 and self.y > c.y + 14 \
                            and self.rng.random() < 0.24 + 0.05 * self.round:
                        c.ladder, c.x, c.on = q[1], q[0], None
                        break
        self.cheeses = [c for c in self.cheeses if c.y < H + 12 and -14 < c.x < W + 14]

    def downhill(self, s):
        _, ya, _, yb = self.shelves[s]
        return 1 if yb > ya else -1

    def scurry(self, c, dt):
        """A mouse: along the shelf, and now and then up or down a ladder."""
        if c.ladder is not None:
            to, way = c.ladder
            c.y += way * 30 * dt
            y = self.height(to, c.x) - 5
            if (c.y - y) * way >= 0:
                c.on, c.y, c.ladder = to, y, None
                c.vx = abs(c.vx) * (1 if self.x > c.x else -1)
            return
        was, c.x = c.x, c.x + c.vx * dt
        a, _, b, _ = self.shelves[c.on]
        ahead = c.x + (8 if c.vx > 0 else -8)
        if not a <= ahead <= b or any(s == c.on and abs(ahead - x) < 8 for x, s in self.holes):
            c.vx, c.x = -c.vx, was
        for x, low, high, *broken in self.plan["ladders"]:
            if (was - x) * (c.x - x) <= 0 and not broken and c.on in (low, high) and self.rng.random() < 0.45:
                up = c.on == low
                if up == (self.y < c.y) or self.rng.random() < 0.2:
                    c.ladder, c.x = (high if up else low, -1 if up else 1), x
                    break

    # ----------------------------------------------------------------- Wren
    def do(self, what):
        if what != self.doing:
            self.doing, self.t = what, 0.0

    def wren(self, dt):
        b, (sx, sy) = self.board, self.board.stick
        self.paddle = max(0.0, self.paddle - dt)
        if self.doing == "climb":
            x, low, high = self.ladder
            top, foot = self.height(high, x), self.height(low, x)
            self.y += sy * CLIMB * dt if abs(sy) > 0.3 else 0.0
            self.t -= dt * (1 if abs(sy) <= 0.3 else 0)   # (she stands still on it)
            if self.y <= top or self.y >= foot:
                self.y = min(foot, max(top, self.y))
                self.on = high if self.y <= top else low
                self.do("stand")
                if self.plan["kind"] != "wedges" and self.on == len(self.shelves) - 1:
                    self.rung()
                    return
        elif self.doing == "jump":
            was = self.y
            self.vy += DOWN * dt
            self.x = min(W - 5, max(5, self.x + self.vx * dt))
            self.y += self.vy * dt
            self.top = min(self.top, self.y)
            if self.vy > 0:
                h, s = self.hoist(self.x, was, self.y), self.shelf(self.x, was, self.y)
                if s is not None or h is not None:
                    self.y = h[1] if h is not None else self.height(s, self.x)
                    self.on = h if h is not None else s
                    if self.y - self.top > FALL + 14:
                        self.lost()
                        return
                    self.do("stand")
            if self.y > H + 20:
                self.lost()
                return
        else:
            self.on_foot(sx, sy, dt)
            if self.doing == "climb":
                return
        if self.doing == "die":
            return
        self.meets(b)

    def on_foot(self, sx, sy, dt):
        b = self.board
        self.vx = sx * WALK if abs(sx) > 0.25 else 0.0
        if self.vx:
            self.face = 1 if sx > 0 else -1
        self.do("walk" if self.vx else "stand")
        self.x = min(W - 5, max(5, self.x + self.vx * dt))
        hoist = isinstance(self.on, list)
        if hoist:
            self.y = self.on[1]
            if abs(self.on[0] - self.x) >= 15 or self.y < 34 or self.y > H - 2:
                self.falls(0.0)
                return
        else:
            a, _, c, _ = self.shelves[self.on]
            if not a <= self.x <= c or any(s == self.on and abs(self.x - x) < 5 for x, s in self.holes):
                s = self.shelf(self.x, self.y - 3, self.y + 4)
                if s is None:
                    self.falls(0.0)
                    return
                self.on = s
            self.y = self.height(self.on, self.x)
            for q in self.wedges:
                if q[1] == self.on and abs(q[0] - self.x) < 5:
                    self.wedges.remove(q)
                    self.won(100, q[0], self.y - 34)
                    b.play("wedge")
                    self.crumbs(q[0], self.y, 10, (0.66, 0.45, 0.27))
                    self.falls(-60.0)                    # (she hops clear of it)
                    self.holes.append(q)
                    if not self.wedges:
                        self.rung()
                    return
        if "a" in b.pressed and not self.paddle:
            self.falls(-JUMP)
            b.play("jump", 0.6)
            return
        if not hoist and abs(sy) > 0.5 and not self.paddle:
            for x, low, high, *broken in self.plan["ladders"]:
                if abs(x - self.x) < 7 and not broken and self.on == (low if sy < 0 else high):
                    self.ladder, self.x = (x, low, high), x
                    self.y += -2 if sy < 0 else 2
                    self.doing = ""
                    self.do("climb")
                    return

    def falls(self, vy):
        self.do("jump")
        self.vy, self.top, self.on = vy, self.y, None
        for c in self.cheeses:
            c.jumped = False

    def meets(self, b):
        """What she runs into."""
        for q in list(self.pats):
            if abs(q[0] - self.x) < 10 and -4 < self.height(q[1], q[0]) - self.y + 4 < 24:
                self.pats.remove(q)
                self.won(300 + 200 * min(2, self.round), q[0], self.y - 34)
                b.play("pat")
        for q in list(self.paddles):
            if abs(q[0] - self.x) < 9 and -6 < self.y - self.height(q[1], q[0]) + 22 < 30 and not self.paddle:
                self.paddles.remove(q)
                self.paddle = 8.0
                b.play("paddle")
        over = 0
        for c in list(self.cheeses):
            dx, dy = c.x - self.x, c.y - (self.y - 13)
            flat = self.paddle and self.doing != "climb" and -4 < dx * self.face < 24 and -22 < dy < 16
            if flat:
                self.cheeses.remove(c)
                self.crumbs(c.x, c.y, 20, (0.96, 0.78, 0.34) if c.kind == "cheese" else (0.7, 0.68, 0.74))
                self.won(self.rng.choice((300, 300, 500, 800)), c.x, c.y - 12)
                b.play("flat", 0.9)
                if b.state == "play":
                    CUPS.add("flat")
            elif math.hypot(dx / 9.0, dy / 16.0) < 1.0:
                self.lost()
                return
            elif self.doing == "jump" and abs(dx) < 5 and 8 < dy < 40 and not c.jumped:
                c.jumped = True
                over += 1
        if over:
            self.cleared = getattr(self, "cleared", 0) + over if self.t < 0.5 else over
            self.won(100 * over * over, self.x, self.y - 38)
            b.play("over", 0.6)
            if over >= 3 and b.state == "play":
                CUPS.unlock("three")
        if self.plan["kind"] == "wedges":
            x, s = self.plan["goat"]
            if abs(self.x - x) < 28 and abs(self.y - self.height(s, x)) < 26:
                self.lost()

    def rung(self):
        """Up at the bell; or the last of the wedges is out."""
        b = self.board
        self.won_ = 0.001
        self.do("cheer")
        self.won(self.time, self.x, self.y - 44, (1.0, 0.9, 0.5))
        self.cheeses, self.paddle = [], 0.0
        b.music()
        b.play("bell" if self.plan["kind"] != "wedges" else "down")
        if b.state == "play":
            CUPS.unlock("bell" if self.plan["kind"] != "wedges" else "goat")

    def lost(self):
        self.do("die")
        self.paddle = 0.0
        self.crumbs(self.x, self.y - 14, 18, (1.0, 0.8, 0.6))
        self.board.music()
        self.board.play("out")
        if self.board.state == "play":
            rumble.play("crash")

    # ----------------------------------------------------------------- how it plays by itself
    def bot(self):
        if self.doing == "climb":
            above = [c for c in self.cheeses if abs(c.x - self.x) < 16 and 4 < self.y - 20 - c.y < 34]
            return (0.0, 0.0 if above and self.plan["kind"] == "roll" and above[0].ladder is None else -1.0), set()
        if self.doing not in ("stand", "walk") or self.wait > 0:
            return (self.face * 1.0 if self.doing == "jump" and self.vx else 0.0, 0.0), set()
        if self.plan["kind"] == "bounce" and (isinstance(self.on, list) or self.on in (2, 6)):
            return self.hop()
        near = [c for c in self.cheeses if abs(c.y - self.y + 7) < 15 and abs(c.x - self.x) < 44]
        ups = [q for q in self.plan["ladders"] if q[1] == self.on and len(q) == 3]
        if not ups:
            return (0.0, 0.0), set()
        want = self.wedges and next((q for q in self.wedges if q[1] == self.on), None)
        to = want[0] if want else min((q[0] for q in ups), key=lambda x: abs(x - self.x))
        way = 1.0 if to > self.x else -1.0
        for c in near:
            dx, comes = c.x - self.x, (c.vx > 0) != (c.x > self.x)
            if comes and abs(dx) < 25 and not self.paddle:
                return (way, 0.0), {"a"}
            if comes and not self.paddle and abs(dx) < 44:
                return (0.0, 0.0), set()
        if self.paddle:
            return ((1.0 if near[0].x > self.x else -1.0) if near else way if abs(to - self.x) > 6 else 0.0, 0.0), set()
        if abs(to - self.x) < 4 and not want:
            return (0.0, -1.0), set()
        return (way, 0.0), set()

    def hop(self):
        """By the hoists: up on the first, down on the second."""
        if isinstance(self.on, list):
            x, y, v = self.on
            if abs(self.x - x) > 3:
                return (0.4 if self.x < x else -0.4, 0.0), set()
            return ((1.0, 0.0), {"a"}) if 106 < y < 122 and v < 0 or 124 < y < 140 and v > 0 else ((0.0, 0.0), set())
        edge = 67 if self.on == 2 else 191
        if self.x < edge:
            return (1.0, 0.0), set()
        h = next((h for h in self.hoists if 0 < h[0] - self.x < 60
                  and -4 < h[1] + h[2] * 0.55 - self.y < 12), None)
        return ((1.0, 0.0), {"a"}) if h is not None else ((0.0, 0.0), set())

    # ----------------------------------------------------------------- what's seen
    def draw(self):
        b = self.board
        cellar(b, self.stage)
        down = self.won_ if self.plan["kind"] == "wedges" else 0.0
        for x, low, high, *broken in self.plan["ladders"]:
            y0, y1 = self.height(high, x), self.height(low, x)
            gap = ((y0 + y1) / 2 - 6, (y0 + y1) / 2 + 7) if broken else (0, 0)
            y = y0 + 4
            for q in (-5, 4):
                for a, c in ((y0, gap[0]), (gap[1], y1)) if broken else ((y0, y1),):
                    b.rect(x + q, a, 2, c - a, (0.44, 0.50, 0.62))
            while y < y1 - 1:
                if not gap[0] < y < gap[1]:
                    b.rect(x - 4, y, 8, 1, (0.62, 0.68, 0.78))
                y += 5
        for x in sorted({h[0] for h in self.hoists}):
            b.rect(x - 1, 30, 1, H, (0.32, 0.30, 0.36))
            b.rect(x + 1, 30, 1, H, (0.20, 0.19, 0.24))
            b.disc(x, 30, 7, (0.35, 0.33, 0.40))
            b.disc(x, 30, 3, (0.62, 0.60, 0.68))
        for h in self.hoists:
            b.sprite("hold", h[0], h[1] + 1.5)
        for i, (x0, y0, x1, y1) in enumerate(self.shelves):
            if down and i == len(self.shelves) - 1:
                y0 = y1 = min(228, y0 + 190 * down * down)
            self.plank(i, x0, y0, x1, y1)
        for x, s in self.wedges:
            y = self.height(s, x)
            b.rect(x - 5, y - 1, 10, 9, (0.80, 0.30, 0.22))
            b.rect(x - 5, y - 1, 10, 2, (1.0, 0.55, 0.38))
        if self.plan["kind"] != "wedges":
            a, y, c, _ = self.shelves[-1]
            b.rect((a + c) / 2 - 24, y - 40, 3, 40, (0.36, 0.25, 0.20))
            b.rect((a + c) / 2 + 2, y - 40, 3, 40, (0.36, 0.25, 0.20))
            b.rect((a + c) / 2 - 28, y - 42, 37, 4, (0.46, 0.32, 0.24))
            swing = 24 * math.sin(self.won_ * 13) * math.exp(-self.won_ * 0.5) if self.won_ else 0
            b.sprite("bell", (a + c) / 2 - 9, y - 25, turn=swing)
        for x, s in self.pats:
            b.sprite("pat", x, self.height(s, x) - 4 - abs(math.sin(b.clock * 3)))
        for x, s in self.paddles:
            b.sprite("paddle", x, self.height(s, x) - 22)
        self.the_goat(down)
        for c in self.cheeses:
            if c.kind == "mouse":
                b.sprite("mouse", c.x, c.y, int(c.turn * 8), c.vx < 0)
            else:
                turn = 0 if c.ladder is not None else round(c.turn * 3.6) * (90 if c.vx >= 0 else -90)
                b.sprite("cheese", c.x, c.y, turn=turn, frame=int(c.turn * 6) if c.ladder is not None else 0)
        self.who()
        for x, y, _, _, t, c in self.bits:
            b.rect(round(x), round(y), 2, 2, (*c, min(1.0, t * 3)))
        for x, y, text, t, c in self.words:
            b.text(min(W - 16, max(16, x)), y, text, (*c, min(1.0, t * 3)), at="middle")
        b.text(6, 4, f"{self.score:,}")
        b.text(W - 6, 4, f"{self.time}", (1.0, 0.5, 0.4) if self.time <= 1000 else (0.8, 0.85, 1.0), at="right")
        b.text(W - 6, 14, f"CELLAR {self.round * 3 + self.stage + 1}", (0.75, 0.72, 0.80), at="right")
        for i in range(max(0, self.goes - 1)):
            b.sprite("cheese", 11 + 12 * i, 20, grow=0.7)
        if self.wait > 0:
            b.text(W / 2, 100, self.plan["name"], (1.0, 0.9, 0.5), 2, "middle")
        elif self.won_ > 1.0:
            b.text(W / 2, 100, "DOWN IT COMES!" if down else "RUNG!", (1.0, 0.9, 0.5), 2, "middle")
        elif self.ended:
            b.text(W / 2, 100, "THE GOAT KEEPS THE CHEESE", (1.0, 0.7, 0.6), 2, "middle")

    def plank(self, i, x0, y0, x1, y1):
        """A shelf: boards, their ends, and the bolts."""
        b, n = self.board, max(1, round((x1 - x0) / 32))
        hue = ((0.62, 0.40, 0.24), (0.46, 0.44, 0.52), (0.56, 0.34, 0.26))[self.stage]
        for j in range(n):
            a, c = x0 + (x1 - x0) * j / n, x0 + (x1 - x0) * (j + 1) / n
            ya, yc = y0 + (y1 - y0) * j / n, y0 + (y1 - y0) * (j + 1) / n
            k = 0.9 + 0.2 * ((j * 7 + i * 3) % 5) / 4
            b.line(a, ya + 3.5, c, yc + 3.5, tuple(v * k for v in hue), 7)
            b.line(a, ya + 0.7, c, yc + 0.7, tuple(min(1.0, v * 1.45) for v in hue), 1.4)
            b.line(a, ya + 6.6, c, yc + 6.6, tuple(v * 0.45 for v in hue), 1.4)
            b.rect(a + 2, ya + 3, 1, 1, (0.85, 0.85, 0.9))
            b.rect(c - 1, yc + 1, 1, 5, tuple(v * 0.4 for v in hue))
        for x, s in self.holes:
            if s == i:
                b.rect(x - 6, self.height(s, x) - 1, 12, 9, (0.07, 0.06, 0.09))

    def the_goat(self, down):
        b, (x, s) = self.board, self.plan["goat"]
        y = self.height(s, x)
        if down:
            y = min(228, y + 190 * down * down)
            clip, frame = ("die", min(b.frames("goat die") - 1, down * 9))
        elif self.kicked < 0.55:
            clip, frame = "attack", self.kicked * 18
        else:
            clip, frame = "idle", b.clock * 8
        b.sprite(f"goat {clip}", x, y + 1, frame, flip=self.plan["kind"] == "roll")

    def who(self):
        b, d = self.board, self.doing
        if d == "climb":
            b.sprite("Wren ladder_up", self.x, self.y, abs(self.y) * 0.32)
            return
        clip, frame = {"stand": ("idle", b.clock * 8), "walk": ("walk", self.t * 20), "jump": ("jump", 1 + self.t * 6),
                       "die": ("die", min(11, self.t * 12)), "cheer": ("cheer", self.t * 12)}[d]
        if d == "jump":
            frame = min(3, frame)
        if self.paddle and d != "die":
            k = self.paddle * 3.2 % 1.0                  # (it flashes when there's not much left of it)
            hue = (1.0, 0.75, 0.6, 1.0) if self.paddle < 2.0 and self.paddle % 0.3 < 0.15 else (1, 1, 1, 1)
            b.sprite("Wren walk" if d == "walk" else "Wren idle", self.x, self.y, frame, self.face < 0)
            a = -20 + 115 * (1 - k)
            c = math.cos(math.radians(a)), math.sin(math.radians(a))
            b.sprite("paddle", self.x + self.face * (4 + 13 * c[1]), self.y - 15 - 13 * c[0], turn=self.face * a,
                     colour=hue, grow=1.4)
            return
        b.sprite(f"Wren {clip}", self.x, self.y, frame, self.face < 0)


def cellar(b, stage=0):
    """Vaults, and what's ripening in them."""
    wall = ((0.115, 0.085, 0.105), (0.075, 0.085, 0.125), (0.125, 0.075, 0.085))[stage]
    b.rect(0, 0, W, H, wall)
    rng = random.Random(stage + 3)
    for y in range(0, H, 12):                            # bricks
        for x in range(-(y // 12 % 2) * 14, W, 28):
            k = 0.88 + 0.30 * rng.random()
            b.rect(x + 1, y + 1, 26, 10, tuple(v * k * 1.12 for v in wall))
    for i in range(3):
        x = 54 + 106 * i
        b.disc(x, 104, 44, tuple(v * 0.5 for v in wall), high=60)
        b.rect(x - 44, 104, 88, H, tuple(v * 0.5 for v in wall))
        for j in range(4):                               # racks of it, in the dark
            y = 88 + 38 * j
            b.rect(x - 38, y + 13, 76, 3, (0.15, 0.105, 0.08))
            for q in range(4):
                k = 0.7 + 0.3 * rng.random()
                b.disc(x - 28 + 19 * q, y + 6, 8, (0.26 * k, 0.18 * k, 0.075 * k), high=7)
        b.glow(x + 53, 70, 40 + 2 * math.sin(b.clock * 7 + i), (0.8, 0.45, 0.15), 0.35)
        if i < 2:
            b.rect(x + 52, 66, 3, 8, (1.0, 0.85, 0.5))
            b.rect(x + 50, 74, 7, 2, (0.40, 0.30, 0.22))


def title(b):
    cellar(b)
    b.line(0, 206, W, 196, (0.62, 0.40, 0.24), 7)
    b.line(0, 202, W, 192, (0.9, 0.6, 0.36), 1.4)
    b.sprite("goat idle", 264, 196, b.clock * 8, flip=True)
    x = 210 - b.clock * 60 % 250
    b.sprite("cheese", x, 194 + (210 - x) * 0.031, turn=-b.clock * 260)
    jump = abs(x - 70) < 26
    high = 20 * math.cos((x - 70) / 26 * math.pi / 2) if jump else 0
    b.sprite("Wren jump" if jump else "Wren idle", 70, 204 - high, 2 if jump else b.clock * 8)


T = arcade.tone
board = arcade.Board("Rindfall", Climb, buttons={"a": "Jump"}, art=title, name="rindfall", prepare=prepare,
                     best=[(20000, "BRI"), (14000, "EDA"), (9000, "FET"), (6000, "GOU"), (3000, "CUR")],
                     about="There's a goat in the cellar, and it's found the cheese.")
board.sounds({
    "kick": arcade.mixed(arcade.crash(0.12, 6, 0.4), T(160, 60, 0.16, "triangle", 0.8)),
    "bounce": T(190, 120, 0.10, "triangle", 0.7), "jump": T(320, 700, 0.17, volume=0.2, duty=0.25),
    "over": arcade.mixed(T(784, None, 0.08, volume=0.2), (0.07, T(1175, None, 0.12, volume=0.2))),
    "pat": arcade.mixed(*((0.05 * i, T(n, None, 0.1, volume=0.2, duty=0.25)) for i, n in enumerate((659, 880, 1319)))),
    "paddle": arcade.mixed(*((0.07 * i, T(n, None, 0.12, volume=0.22)) for i, n in enumerate((523, 659, 784, 1047)))),
    "flat": arcade.mixed(arcade.crash(0.20, 3, 0.45), T(420, 80, 0.2, "saw", 0.25)),
    "wedge": arcade.mixed(arcade.crash(0.10, 2, 0.35), T(900, 1500, 0.10, volume=0.2)),
    "bell": arcade.mixed(*((0.42 * i, T(1047, 1040, 0.9, "triangle", 0.5, fade=1.5)) for i in range(5)),
                         *((0.42 * i, T(2637, 2620, 0.5, "sine", 0.2)) for i in range(5))),
    "down": arcade.mixed(arcade.crash(1.3, 4, 0.5, 1.2, 26), T(700, 60, 1.2, "saw", 0.22, wobble=0.1),
                         (1.25, arcade.crash(0.5, 14, 0.7))),
    "out": arcade.mixed(*((0.11 * i, T(n, n * 0.9, 0.14, volume=0.25)) for i, n in enumerate((784, 698, 587, 494,
                                                                                              392, 294)))),
    "end": arcade.tune(("e4 _ d4 _ c4 _ a3 _ _ _", "square", 0.22), ("a2 _ _ _ f2 _ a2 _ _ _", "triangle", 0.5),
                       pace=0.16),
    "more": arcade.mixed(*((0.1 * i, T(n, None, 0.18, volume=0.25)) for i, n in enumerate((784, 988, 1175, 1568)))),
    "music0": arcade.tune(
        ("d3 - a3 - d3 - a3 - e3 - a3 - e3 - g3 - d3 - a3 - d3 - a3 - c3 - g3 - a2 - e3 -", "triangle", 0.45),
        ("d4 _ f4 a4 _ _ g4 f4 e4 _ _ c4 e4 _ _ - f4 _ a4 d5 _ _ c5 a4 g4 _ e4 c4 d4 _ _ -", "square", 0.10),
        ("x - - - x - x - x - - - x - x - x - - - x - x - x - - - x - x x", "square", 0.10), pace=0.125),
    "music1": arcade.tune(
        ("a2 - e3 a3 a2 - e3 a3 g2 - d3 g3 g2 - d3 g3 f2 - c3 f3 f2 - c3 f3 e2 - b2 e3 e2 - g#2 b2", "triangle", 0.45),
        ("a4 _ - e4 a4 b4 c5 _ b4 _ - g4 b4 _ _ - a4 _ - f4 a4 c5 a4 _ g#4 _ - e4 b4 _ _ -", "square", 0.09),
        pace=0.115)})
board.play_forever()
