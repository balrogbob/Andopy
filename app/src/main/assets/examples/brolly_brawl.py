"""Brolly Brawl: a flying game of the arcade kind (andopy_gui.arcade). Up on the roofs the sweeps settle it with
umbrellas: open yours with a snap and up you go, and whoever's brolly is the higher when two of them meet has won.

Each press of A is one snap: many small ones keep you up, and none lets you down. The stick leans you left or right, and
off one side of the town is on at the other. Warm air comes up from the chimneys. Somebody who's lost their brolly sits
on the roof and sulks: get to them before they've mended it, or they're back, and better at it. Don't dawdle, or the
thundercloud comes to see what's keeping you; and don't fly low over the canal, there's a pike in it.

Every fourth round there's nobody, only hats blown off by the wind. Three goes, and one more at 20,000.

Keys: left and right (or A and D), Z or Space to snap. A gamepad's stick and A, or thumbs. In the hub's game room in a
headset it's one of the cabinets.
"""
import math
import random

from andopy_gui import arcade, awards, rumble

W, H = 320, 240
CANAL = 226                                              # where the water begins
CUPS = awards.Awards("brolly_brawl", [
    awards.Award("round", "Cleared the Air", "Win a round", icon="quest"),
    awards.Award("fourth", "Hatter", "Catch every hat in a hat round", icon="trophy"),
    awards.Award("cloud", "Silver Lining", "Pop the thundercloud", icon="xp"),
    awards.Award("sulk", "No Sulking", "Catch fifty of them on the roofs", icon="favourite", goal=50)])
# roofs: (left, right, height); the chimneys on them: (x, the roof)
ROOFS = [(96, 224, 208), (0, 62, 176), (264, 320, 170), (118, 208, 146), (0, 72, 104), (254, 320, 98), (136, 186, 80)]
CHIMNEYS = [(110, 0), (18, 1), (304, 2), (196, 3), (14, 4), (306, 5)]
HAZE = {"idle": 300, "hang": 295, "fall": 295, "sit": 295, "run": 295}
# who: (outfit, which, kit), its brolly's two colours, how fast, how high over you it likes to be, what it's worth
SWEEPS = [
    dict(name="Tansy", look=("gardener", 3, "characters/elders"), hues=((0.92, 0.24, 0.20), (1.0, 0.88, 0.62))),
    dict(name="Scuttle", look=("shopper", 5, "characters/everyday"), hues=((0.28, 0.60, 0.42), (0.16, 0.38, 0.30)),
         fast=52, over=-6, worth=500),
    dict(name="Flue", look=("commuter", 2, "characters/everyday"), hues=((0.86, 0.60, 0.16), (0.55, 0.34, 0.10)),
         fast=68, over=8, worth=750),
    dict(name="Lady Soot", look=("suit", 7, "characters/everyday"), hues=((0.52, 0.34, 0.80), (0.24, 0.14, 0.44)),
         fast=88, over=20, worth=1500)]
P = {"k": (24, 20, 34), "b": (62, 54, 84), "p": (120, 104, 150), "r": (206, 66, 56), "g": (96, 128, 92),
     "l": (150, 178, 124), "w": (238, 240, 220), "y": (250, 212, 96), "d": (58, 80, 66)}
HAT = "....kkkkk....|...kbbbbbk...|...kbpbbbk...|...kbpbbbk...|...kbpbbbk...|...krrrrrk...|kkkkkkkkkkkkk|.bbbbbbbbbbb."
PIKE = """.......kk.......|......kddk......|.....kdggdk.....|.....kgllgk.....|....kdglwkgk....|....kggllgdk....
          ....kgwwwwgk....|....kgwrrwgk....|....kwrrrrwk....|....kwrrrrwk....|....kgwrrwgk....|....kggwwggk....
          ...kdggllggdk...|...kdggllggdk...|..kkdggllggdkk..|.kddkggllggkddk.|kddkdggllggdkddk|.kk.dggllggd.kk."""

board = None                                             # (made at the end)


def prepare(b):
    b.pictures({"hat": arcade.paint(HAT, P), "pike": arcade.paint(PIKE, P)})
    jobs = [(q["name"], q["look"], c) for q in SWEEPS for c in HAZE]
    for i, (name, (which, seed, kit), clip) in enumerate(jobs):
        b.pictures({f"{name} {clip}": arcade.figure(which, seed, clip, 27, kit, turn=HAZE[clip])})
        yield (i + 1) / len(jobs)


class Sweep:
    """Somebody up there. x, y: their feet. doing: "fly", "stand", "fall" (without a brolly), "sulk", "gone"."""

    def __init__(self, kind, x, y):
        self.kind, self.x, self.y, self.vx, self.vy = kind, x, y, 0.0, 0.0
        self.face, self.doing, self.t, self.snap, self.safe = 1, "fly", 0.0, 9.0, 1.5
        self.wait, self.lean = 0.0, 0.0

    @property
    def name(self):
        return SWEEPS[self.kind]["name"]


class Brawl:
    """One go."""

    def __init__(self, b):
        self.board, self.rng = b, random.Random(6 if b.state == "demo" else None)
        self.score, self.over, self.goes, self.more, self.round = 0, False, 3, 20000, 0
        self.words, self.bits, self.ended = [], [], 0.0
        self.me = Sweep(0, 160, 200)
        self.next_round()

    # ----------------------------------------------------------------- a round
    def next_round(self):
        self.round += 1
        self.hats, self.caught, self.foes, self.late, self.cloud = [], 0, [], 0.0, None
        self.pike, self.wait, self.done = None, 1.8, 0.0
        if self.round % 4 == 0:
            self.hats = [[x, y - 5, 0.0] for a, b, y in ROOFS for x in (a * 0.7 + b * 0.3, a * 0.3 + b * 0.7)][:12]
        else:
            n = self.round - self.round // 4
            many = min(8, 2 + (n + 1) // 2 + (n > 5))
            for i in range(many):
                kind = 1 + min(2, max(0, (n - 1 + i) // 4 + (self.rng.random() < 0.04 * n)))
                q = Sweep(kind, (40, 280, 160, 20, 300, 90, 230, 160)[i], -10 - 16 * i)
                self.foes.append(q)
        self.me.safe = max(self.me.safe, 2.0)
        self.board.play("round")

    def revive(self):
        """Bought back with a nickel (andopy_gui.prizes)."""
        self.goes, self.over, self.ended = 1, False, 0.0
        self.back()

    def skip(self):
        """What the rainbow cube does: on to the next round."""
        self.next_round()

    def back(self):
        self.me = Sweep(0, 160, 205)
        self.me.safe, self.late, self.cloud = 3.0, 0.0, None

    def won(self, n, x, y, colour=(1.0, 0.95, 0.7)):
        self.score += n
        self.words.append([x, y, str(n), 0.9, colour])
        if self.score >= self.more:
            self.more += 30000
            self.goes += 1
            self.words.append([W / 2, 112, "ANOTHER GO", 1.8, (1.0, 0.9, 0.5)])
            self.board.play("more")

    def scraps(self, x, y, hues, many=16):
        for i in range(many):
            a, v = self.rng.uniform(0, math.tau), self.rng.uniform(15, 80)
            self.bits.append([x, y, math.cos(a) * v, math.sin(a) * v - 20, self.rng.uniform(0.3, 0.9), hues[i % 2]])

    # ----------------------------------------------------------------- 60 times a second
    def step(self, dt):
        b, me = self.board, self.me
        for q in self.bits:
            q[0], q[1], q[3], q[4] = q[0] + q[2] * dt, q[1] + q[3] * dt, q[3] + 90 * dt, q[4] - dt
        self.bits = [q for q in self.bits if q[4] > 0]
        for q in self.words:
            q[1], q[3] = q[1] - 12 * dt, q[3] - dt
        self.words = [q for q in self.words if q[3] > 0]
        if self.ended:
            self.ended += dt
            self.over = self.ended > 2.6
        self.wait = max(0.0, self.wait - dt)
        if me.doing in ("fly", "stand"):
            self.moves(me, b.stick[0] if abs(b.stick[0]) > 0.2 else 0.0, "a" in b.pressed, dt, 112)
        elif not self.ended:
            self.tumbles(me, dt)
            if me.t > 1.8:
                self.goes -= 1
                if self.goes <= 0:
                    self.ended = 0.001
                    b.play("end")
                else:
                    self.back()
        for q in list(self.foes):
            if self.wait > 0 and q.y < 0:
                continue
            self.foe(q, dt)
        self.foes = [q for q in self.foes if q.doing != "gone"]
        if me.doing in ("fly", "stand"):
            self.meets(me)
            self.weather(me, dt)
        for h in list(self.hats):
            h[2] += dt
            if abs(h[0] - me.x) < 12 and -8 < me.y - h[1] < 26 and me.doing in ("fly", "stand"):
                self.hats.remove(h)
                self.caught += 1
                self.won(100 * self.caught, h[0], h[1] - 10)
                b.play("hat", 0.7, 1.0 + 0.05 * self.caught)
        if not self.done and (not self.foes if self.round % 4 else not self.hats or self.late > 14.0):
            self.done = 0.001
            if self.round % 4 == 0 and not self.hats:
                self.won(3000, W / 2, 96, (1.0, 0.9, 0.5))
            if b.state == "play" and not self.hats:
                CUPS.unlock("round" if self.round % 4 else "fourth")
        elif self.done:
            self.done += dt
            if self.done > 1.6 and me.doing in ("fly", "stand"):
                self.next_round()

    def moves(self, q, lean, snap, dt, fast):
        """Somebody with a brolly."""
        q.t, q.snap, q.safe = q.t + dt, q.snap + dt, max(0.0, q.safe - dt)
        if lean:
            q.face = 1 if lean > 0 else -1
        q.lean += (lean - q.lean) * min(1.0, dt * 6)
        if q.doing == "stand":
            q.vx += (lean * fast * 0.62 - q.vx) * min(1.0, dt * 10)
        else:
            q.vx += lean * fast * 1.5 * dt
            q.vx -= q.vx * 0.35 * dt
            q.vx = max(-fast, min(fast, q.vx))
            q.vy = min(96.0, q.vy + (152 + 3.2 * max(0, 100 - q.y)) * dt)        # (there's a wind up there)
            for x, r in CHIMNEYS:                        # (warm air)
                if abs(q.x - x) < 11 and -74 < q.y - ROOFS[r][2] < 0:
                    q.vy -= 210 * dt
        if snap:
            q.vy, q.snap = max(-104.0, q.vy - 66), 0.0
            if q.doing == "stand":
                q.doing, q.y = "fly", q.y - 1
            if q is self.me:
                self.board.play("snap", 0.55, self.rng.uniform(0.95, 1.08))
        was = q.y
        q.x = (q.x + q.vx * dt) % W
        if q.doing == "stand":
            if not any(a - 4 <= q.x <= c + 4 and y == q.y for a, c, y in ROOFS):
                q.doing, q.vy = "fly", 10.0
            return
        q.y += q.vy * dt
        if q.y < 58:
            q.y, q.vy = 58, abs(q.vy) * 0.4
        for a, c, y in ROOFS:
            if a - 4 <= q.x <= c + 4:
                if was <= y <= q.y and q.vy >= 0:
                    q.y, q.vy, q.doing = y, 0.0, "stand"
                elif was - 42 >= y + 9 >= q.y - 42 and q.vy < 0:         # (its brolly's under the eaves)
                    q.y, q.vy = y + 51, abs(q.vy) * 0.5
            elif a - 9 < q.x < c + 9 and q.y - 40 < y + 7 and q.y > y + 1:
                q.vx = abs(q.vx) * (-0.7 if q.x < a else 0.7)
        if q.y > CANAL:
            if q is self.me:
                self.lost(wet=True)
            else:
                q.y, q.vy = CANAL, -110

    def tumbles(self, q, dt):
        """Somebody without."""
        q.t += dt
        q.vy = min(150.0, q.vy + 230 * dt)
        was, q.x, q.y = q.y, (q.x + q.vx * dt) % W, q.y + q.vy * dt
        if q is not self.me and q.doing == "fall":
            for a, c, y in ROOFS:
                if a <= q.x <= c and was <= y <= q.y:
                    q.y, q.vx, q.vy, q.doing, q.t = y, 0.0, 0.0, "sulk", 0.0
                    return
        if q.y > CANAL + 4 and was <= CANAL + 4:
            self.scraps(q.x, CANAL, ((0.6, 0.75, 0.9), (0.35, 0.5, 0.75)), 18)
            self.board.play("splash", 0.7)
        if q.y > H + 30 and q is not self.me:
            q.doing = "gone"

    def foe(self, q, dt):
        me, look = self.me, SWEEPS[q.kind]
        if q.doing == "fall":
            self.tumbles(q, dt)
            return
        if q.doing == "sulk":
            q.t += dt
            if q.t > 14.0 - min(7, self.round):                                # (mended)
                q.kind, q.doing, q.safe = min(3, q.kind + 1), "stand", 0.8
                self.scraps(q.x, q.y - 20, SWEEPS[q.kind]["hues"], 10)
                self.board.play("mended", 0.6)
            return
        q.wait -= dt
        dx = (me.x - q.x + W / 2) % W - W / 2
        to = me.y - look["over"] if me.doing in ("fly", "stand") else 100 + 40 * math.sin(self.board.clock + q.kind)
        if abs(dx) > 60 or me.safe:                      # (about their own business)
            to = 118 + 34 * math.sin(self.board.clock * 0.5 + q.kind * 2 + self.foes.index(q) * 1.3)
        to = 150 if q.y > 196 else max(96 - 11 * q.kind, to)
        lean = 1.0 if dx > 0 else -1.0
        for o in self.foes:                              # (not all in a heap)
            if o is not q and o.doing == "fly" and abs(o.x - q.x) < 20 and abs(o.y - q.y) < 40:
                q.vx += (1 if (q.x, id(q)) > (o.x, id(o)) else -1) * 130 * dt
        if me.safe or abs(dx) > 120 and q.kind < 3:      # (they fly about till there's something to be done)
            lean = q.face
        if q.y > me.y + 10 and abs(dx) < 34:             # (out from under you)
            lean = -lean
        snap = False
        if q.wait <= 0 and q.y + q.vy * 0.22 > to:
            snap, q.wait = True, self.rng.uniform(0.15, 0.30) - 0.03 * q.kind
        for a, c, y in ROOFS:                            # (not up into the eaves)
            if a - 8 < q.x < c + 8 and 40 < q.y - y < 74:
                snap = snap and q.y - y > 60
                lean = 1.0 if q.x > (a + c) / 2 and c < W - 1 or a < 1 else -1.0
        self.moves(q, lean, snap, dt, look["fast"] * (1 + 0.02 * min(10, self.round)))

    # ----------------------------------------------------------------- who meets whom
    def meets(self, me):
        for q in self.foes:
            dx = (q.x - me.x + W / 2) % W - W / 2
            if q.doing == "sulk":
                if abs(dx) < 12 and -10 < me.y - q.y < 24:
                    q.doing = "gone"
                    self.won(250 + 250 * q.kind, q.x, q.y - 24)
                    self.board.play("caught")
                    self.scraps(q.x, q.y - 10, ((0.9, 0.9, 1.0), (0.6, 0.6, 0.8)), 8)
                    if self.board.state == "play":
                        CUPS.add("sulk")
            elif q.doing in ("fly", "stand") and abs(dx) < 17 and abs(q.y - me.y) < 24 and not q.safe:
                if me.y < q.y - 3:
                    q.doing, q.t, q.vy = "fall", 0.0, -30
                    self.scraps(q.x, q.y - 32, SWEEPS[q.kind]["hues"])
                    self.won(SWEEPS[q.kind]["worth"], q.x, q.y - 40)
                    self.board.play("pop", 0.9)
                    me.vy = min(me.vy, -58)
                elif q.y < me.y - 3 and not me.safe:
                    q.vy = -58
                    self.lost()
                    return
                else:                                    # (a draw: off they bounce)
                    way = 1 if dx > 0 else -1
                    q.vx, me.vx = way * 70, -way * 80
                    self.board.play("clash", 0.7)

    def weather(self, me, dt):
        """The pike, and the thundercloud that comes for those who dawdle."""
        self.late += dt
        if self.pike is None and me.y > CANAL - 24 and me.doing == "fly" and self.rng.random() < dt * 1.6:
            self.pike = [me.x, 0.0]
            self.board.play("splash")
        if self.pike is not None:
            self.pike[1] += dt * 1.5
            top = CANAL + 26 - 52 * math.sin(min(1.0, self.pike[1]) * math.pi)
            if abs(self.pike[0] - me.x) < 11 and me.y > top - 6 and not me.safe:
                self.lost(wet=True)
            if self.pike[1] >= 1.0:
                self.pike = None
        if self.cloud is None and self.late > (34 if self.round % 4 else 99):
            self.cloud, self.late = [-30 if me.x > W / 2 else W + 30, 70.0, 0.0], 0.0
            self.board.play("thunder")
        if self.cloud is not None:
            c = self.cloud
            c[2] += dt
            dx, dy = (me.x - c[0] + W / 2) % W - W / 2, me.y - 16 - c[1]
            d = max(1.0, math.hypot(dx, dy))
            v = 58 + 2.4 * c[2]
            c[0], c[1] = (c[0] + dx / d * v * dt) % W, c[1] + dy / d * v * dt
            if d < 21:
                if me.y < c[1] - 9 and me.vy > 0:        # (from above, feet first)
                    self.scraps(c[0], c[1], ((0.9, 0.9, 1.0), (1.0, 0.9, 0.4)), 40)
                    self.won(2000, c[0], c[1] - 12, (1.0, 0.95, 0.5))
                    self.board.play("thunder", 0.6, 1.5)
                    me.vy, self.cloud = -90, None
                    if self.board.state == "play":
                        CUPS.unlock("cloud")
                elif not me.safe:
                    self.lost()

    def lost(self, wet=False):
        me = self.me
        if me.doing not in ("fly", "stand"):
            return
        self.scraps(me.x, me.y - 32, SWEEPS[0]["hues"], 24)
        me.doing, me.t, me.vy = "fall", 0.0, -70 if not wet else 40
        self.board.play("out")
        if self.board.state == "play":
            rumble.play("crash")

    # ----------------------------------------------------------------- how it plays by itself
    def bot(self):
        me = self.me
        if me.doing not in ("fly", "stand"):
            return (0.0, 0.0), set()

        def away(x):
            return (x - me.x + W / 2) % W - W / 2
        up = [q for q in self.foes if q.doing in ("fly", "stand") and q.y > 0]
        near = min(up, key=lambda q: abs(away(q.x)) + abs(q.y - me.y), default=None)
        sulk = min((q for q in self.foes if q.doing == "sulk"), key=lambda q: abs(away(q.x)), default=None)
        x, to = me.x, 110
        if near is not None and near.y < me.y + 4 and abs(away(near.x)) < 70:            # (out of there, and up)
            x, to = me.x - math.copysign(40, away(near.x)), 74
        elif self.hats:
            h = min(self.hats, key=lambda h: abs(away(h[0])) + abs(h[1] - me.y))
            x, to = h[0], h[1] - 2
        elif sulk is not None and (near is None or abs(away(near.x)) > 45):
            x, to = sulk.x, sulk.y - 6
        elif near is not None:                           # (from above, or not at all)
            x, to = near.x, near.y - 16
            if me.y > to + 4:
                x = me.x
        lean = max(-1.0, min(1.0, (away(x) - me.vx * 0.25) / 12))
        for a, c, y in ROOFS:
            if a - 8 < me.x < c + 8 and 26 < me.y - y < 76 and to < y + 30:
                lean = 1.0 if (me.x > (a + c) / 2 and c < W - 1) or a < 1 else -1.0
        snap = me.y + me.vy * 0.25 > min(to, 200) and self.board.clock % 0.16 < 0.08
        return (lean, 0.0), {"a"} if snap else set()

    # ----------------------------------------------------------------- what's seen
    def draw(self):
        b = self.board
        the_roofs(b)
        for h in self.hats:
            b.sprite("hat", h[0], h[1] - abs(math.sin(h[2] * 2 + h[0])) * 3)
        for q in [*self.foes, self.me]:
            for x in (q.x, q.x - W, q.x + W):
                if -24 < x < W + 24:
                    self.sweep(q, x)
        if self.pike is not None:
            y = CANAL + 26 - 52 * math.sin(min(1.0, self.pike[1]) * math.pi)
            b.sprite("pike", self.pike[0], y + 9, turn=0 if self.pike[1] < 0.5 else 180)
        canal(b)
        if self.cloud is not None:
            x, y, t = self.cloud
            for dx, dy, r in ((-13, 3, 9), (12, 3, 10), (0, -3, 13), (-6, 6, 9), (6, 7, 9)):
                b.disc(x + dx, y + dy + math.sin(t * 5 + dx), r, (0.24, 0.23, 0.34))
            for dx, dy, r in ((-12, 0, 7), (11, 0, 7), (0, -6, 10)):
                b.disc(x + dx, y + dy + math.sin(t * 5 + dx), r, (0.42, 0.42, 0.56))
            for e in (-5, 5):
                b.rect(x + e - 1, y - 2, 3, 3, (1.0, 0.9, 0.3))
            if t % 0.7 < 0.18:
                b.glow(x, y + 16, 34, (0.8, 0.85, 1.0), 0.8)
                p = [(x, y + 12), (x - 5, y + 20), (x + 3, y + 22), (x - 3, y + 33)]
                for (x0, y0), (x1, y1) in zip(p, p[1:]):
                    b.line(x0, y0, x1, y1, (1.0, 1.0, 0.75), 2)
        for x, y, _, _, t, c in self.bits:
            b.rect(round(x) % W, round(y), 2 if t > 0.3 else 1, 2, (*c, min(1.0, t * 3)))
        for x, y, text, t, c in self.words:
            b.text(min(W - 18, max(18, x)), y, text, (*c, min(1.0, t * 3)), at="middle")
        b.text(6, 4, f"{self.score:,}")
        b.text(W - 6, 4, f"ROUND {self.round}", (0.78, 0.80, 0.95), at="right")
        for i in range(max(0, self.goes - 1)):
            b.disc(11 + 11 * i, 24, 5, SWEEPS[0]["hues"][0], high=4)
            b.rect(10 + 11 * i, 19, 3, 9, SWEEPS[0]["hues"][1])
        if self.wait > 0.2:
            b.text(W / 2, 108, "HATS!" if self.round % 4 == 0 else f"ROUND {self.round}", (1.0, 0.9, 0.5), 2, "middle")
        elif self.ended:
            b.text(W / 2, 108, "BLOWN AWAY", (1.0, 0.7, 0.6), 2, "middle")

    def sweep(self, q, x):
        b, d = self.board, q.doing
        if q.safe > 0 and int(b.clock * 16) % 2 and q is self.me:
            return
        if d == "fly":
            b.sprite(f"{q.name} hang", x, q.y - 32, q.t * 4, q.face < 0, turn=q.lean * -9)
            brolly(b, x + q.lean * 5, q.y - 45, SWEEPS[q.kind]["hues"], min(1.0, 0.25 + q.snap * 5), q.lean * 0.18)
        elif d == "stand":
            go = abs(q.vx) > 6
            b.sprite(f"{q.name} {'run' if go else 'idle'}", x, q.y, b.clock * (14 if go else 8), q.face < 0)
            brolly(b, x + q.face * 4, q.y - 41, SWEEPS[q.kind]["hues"], 1.0)
        elif d == "sulk":
            shake = math.sin(q.t * 40) if q.t > 12.0 - min(7, self.round) else 0
            b.sprite(f"{q.name} sit", x + shake, q.y, b.clock * 6, q.face < 0)
            if q.t % 1.6 < 1.0:
                b.text(x, q.y - 34 - q.t % 1.6 * 4, "HMPH", (0.8, 0.82, 1.0, 0.9), at="middle")
        elif d == "fall":
            b.sprite(f"{q.name} fall", x, q.y, q.t * 12, q.face < 0, turn=q.t * 260 if q is self.me else 0)


def brolly(b, x, y, hues, open_=1.0, tilt=0.0):
    """An umbrella, its middle at (x, y): how far it's open, and how it leans."""
    r, n = 13 * (0.35 + 0.65 * open_), 6
    high = 8 * (1.5 - 0.5 * open_)
    c, s = math.cos(tilt), math.sin(tilt)

    def at(px, py):
        return x + px * c - py * s, y + px * s + py * c
    b.line(*at(0, -high), *at(0, 14), (0.55, 0.42, 0.30), 1.2)
    for i in range(n):
        a0, a1 = math.pi * i / n, math.pi * (i + 1) / n
        for j in range(3):                               # (each of its panels, in three)
            k0, k1 = a0 + (a1 - a0) * j / 3, a0 + (a1 - a0) * (j + 1) / 3
            ax, ay = at(-math.cos(k0) * r, -math.sin(k0) * high)
            cx, cy = at(-math.cos(k1) * r, -math.sin(k1) * high)
            tx, ty = at(0, -high)
            ex, ey = at(-math.cos(k0) * r * 0.96, 1.5 - (j == 1))
            fx, fy = at(-math.cos(k1) * r * 0.96, 1.5 - (j == 1))
            hue = tuple(v * (1.12 - 0.35 * (i / n)) for v in hues[i % 2])
            b._quad(((ax, ay), (cx, cy), (fx, fy), (ex, ey)), b._white * 2, hue)
            b._quad(((tx, ty), (tx, ty), (cx, cy), (ax, ay)), b._white * 2, hue)
    b.line(*at(0, -high), *at(0, -high - 3), (0.9, 0.85, 0.7), 1.2)


def the_roofs(b):
    """The town from above its roofs, about bedtime."""
    for i in range(14):
        k = i / 13
        b.rect(0, i * 17, W, 17, (0.10 + 0.42 * k ** 2, 0.09 + 0.20 * k ** 1.6, 0.24 + 0.12 * k))
    rng = random.Random(4)
    for i in range(40):
        x, y = rng.randrange(W), rng.randrange(110)
        b.rect(x, y, 1, 1, (1, 1, 1, 0.25 + 0.35 * math.sin(b.clock * rng.uniform(0.6, 2) + i) ** 2))
    b.disc(238, 40, 15, (0.98, 0.93, 0.78))
    b.disc(233, 36, 3, (0.90, 0.84, 0.70))
    b.disc(243, 45, 4, (0.90, 0.84, 0.70))
    for layer, (shade, base) in enumerate((((0.20, 0.14, 0.28), 168), ((0.145, 0.10, 0.215), 194))):
        x = -10
        while x < W:                                     # roofs beyond roofs
            w, h = rng.randrange(24, 44), rng.randrange(8, 34)
            b.rect(x, base - h, w, H, shade)
            for i in range(w // 2):
                b.rect(x + i, base - h - i * 0.7, w - 2 * i, 1, shade)
            if rng.random() < 0.6:
                b.rect(x + w * 0.25, base - h - 20, 5, 20, shade)
            for j in range(2):
                if rng.random() < 0.5:
                    b.rect(x + 7 + 13 * j, base - h + 8, 4, 5, (0.95, 0.68, 0.30, 0.75))
            x += w + rng.randrange(0, 5)
    for x, r in CHIMNEYS:
        y = ROOFS[r][2]
        for i in range(5):                               # what comes up from them
            k = (b.clock * 0.35 + i / 5 + x * 0.013) % 1.0
            b.disc(x + math.sin(k * 6 + x) * 4, y - 20 - 62 * k, 3 + 6 * k, (0.75, 0.70, 0.80, 0.20 * (1 - k)))
        b.rect(x - 5, y - 16, 10, 16, (0.42, 0.22, 0.22))
        b.rect(x + 2, y - 16, 3, 16, (0.30, 0.15, 0.18))
        for i in range(4):
            b.rect(x - 5, y - 13 + i * 4, 10, 1, (0.28, 0.14, 0.17))
        b.rect(x - 7, y - 19, 14, 4, (0.55, 0.32, 0.28))
        b.glow(x, y - 20, 11, (0.9, 0.4, 0.15), 0.30 + 0.1 * math.sin(b.clock * 8 + x))
    for i, (a, c, y) in enumerate(ROOFS):
        b.rect(a, y, c - a, 3, (0.62, 0.40, 0.42))
        b.rect(a, y, c - a, 1, (0.86, 0.60, 0.54))
        for r in range(2):
            for x in range(int(a) - (r % 2) * 4, int(c), 8):         # slates
                k = 0.85 + 0.3 * ((x * 7 + r * 5 + i) % 5) / 4
                x0, x1 = max(a, x), min(c, x + 7)
                if x1 > x0:
                    b.rect(x0, y + 3 + r * 4, x1 - x0, 4, (0.36 * k, 0.24 * k, 0.34 * k))
        b.rect(a, y + 11, c - a, 2, (0.16, 0.10, 0.17))
        if i == 0:
            b.rect(a + 6, y + 13, c - a - 12, H, (0.27, 0.19, 0.25))
            for x in range(int(a) + 18, int(c) - 14, 22):
                b.rect(x, y + 17, 8, 9, (0.98, 0.76, 0.38))
                b.rect(x + 4, y + 17, 1, 9, (0.30, 0.20, 0.22))


def canal(b):
    b.rect(0, CANAL, W, H, (0.10, 0.11, 0.24, 0.92))
    for i in range(24):
        x = (i * 41 + b.clock * (6 + i % 5)) % (W + 30) - 30
        hue = (0.55, 0.45, 0.60, 0.5) if i % 3 else (1.0, 0.8, 0.5, 0.5)
        b.rect(x, CANAL + 1 + i * 5 % 13, 9 + i * 7 % 18, 1, hue)


def title(b):
    the_roofs(b)
    canal(b)
    for i, (k, x) in enumerate(((0, 116), (1, 172), (2, 204), (3, 236))):
        y = 128 + 7 * math.sin(b.clock * 2 + i * 1.7) + (0 if k else -8)
        n = SWEEPS[k]["name"]
        b.sprite(f"{n} hang", x, y - 32, b.clock * 4, flip=k > 0)
        brolly(b, x, y - 45, SWEEPS[k]["hues"], 0.7 + 0.3 * math.sin(b.clock * 4 + i))


T = arcade.tone
board = arcade.Board("Brolly Brawl", Brawl, buttons={"a": "Snap"}, art=title, name="brolly_brawl", prepare=prepare,
                     best=[(30000, "TAN"), (20000, "FLU"), (12000, "SUT"), (7000, "ASH"), (3000, "MOP")],
                     about="Whoever's higher wins. Mind the pike!")
board.sounds({
    "snap": arcade.mixed(arcade.crash(0.07, 2, 0.35), T(260, 420, 0.09, "triangle", 0.5)),
    "pop": arcade.mixed(arcade.crash(0.16, 3, 0.45), T(900, 160, 0.25, volume=0.22)),
    "clash": arcade.mixed(T(700, 500, 0.08, volume=0.2), (0.04, T(500, 700, 0.08, volume=0.2))),
    "caught": arcade.mixed(*((0.05 * i, T(n, None, 0.10, volume=0.2)) for i, n in enumerate((784, 988, 1319)))),
    "hat": arcade.mixed(T(988, None, 0.06, volume=0.2), (0.05, T(1319, None, 0.14, volume=0.2))),
    "mended": T(300, 620, 0.3, "saw", 0.2, wobble=0.1),
    "splash": arcade.crash(0.5, 3, 0.4, 1.6, 14),
    "thunder": arcade.mixed(arcade.crash(1.4, 8, 0.6, 1.3, 34), T(70, 34, 1.2, "triangle", 0.6)),
    "out": arcade.mixed(arcade.crash(0.2, 3, 0.4), T(880, 110, 0.9, volume=0.25, wobble=0.12)),
    "end": arcade.tune(("g4 _ e4 _ d4 _ c4 _ g3 _ _ _", "square", 0.2), ("c3 _ _ _ g2 _ _ _ c2 _ _ _", "triangle", 0.5),
                       pace=0.16),
    "more": arcade.mixed(*((0.1 * i, T(n, None, 0.18, volume=0.25)) for i, n in enumerate((784, 988, 1175, 1568)))),
    "round": arcade.tune(("c4 e4 g4 c5 - g4 c5 _ _", "square", 0.17), ("c3 - g2 - c3 - c3 _ _", "triangle", 0.45),
                         pace=0.09)})
board.play_forever()
