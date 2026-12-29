"""Pier Pressure: a fighting game of the arcade kind (andopy_gui.arcade), on the rules in andopy_gui.bout. Every summer
the seaside settles who's in charge of it: seven people, best of three, one after another along the front, from the pier
to the lighthouse. All above board, padded, and tea afterwards.

Left and right walk; holding away from them blocks. Up jumps, down ducks. A punches: once, twice, three times running;
towards them it's a cross, and away or down an uppercut, which lifts them off their feet, and there's time for another
before they land. B kicks; down, it sweeps their feet from under them, which only somebody ducking can block; towards
somebody who's right there it's a throw, and nobody can block that. X is your own special, whenever the blue bar's full.

Keys: the arrows or W A S D, Z (or Space), X and C. A gamepad's stick, A, B and X, or thumbs. In the hub's game room in
a headset it's one of the cabinets.
"""
import math
import random

from andopy_gui import arcade, awards, bout

W, H, FRONT = 320, 240, 208
BIG = 48.0                                               # pixels to a metre
CUPS = awards.Awards("pier_pressure", [
    awards.Award("match", "Seasoned", "Win a match", icon="quest"),
    awards.Award("neat", "Sunday Best", "Win a round without a scratch", icon="xp"),
    awards.Award("combo", "Rock Candy", "Land five blows running", icon="favourite"),
    awards.Award("all", "King of the Pier", "Beat everybody along the front", icon="trophy")])
F, M = bout.Fighter, bout.Move
WHO = [
    F("Jory", ("tracksuit", 3, "everyday"), 1.10, 0.95,
      M("dash", 0.12, 0.34, 0.26, 0.75, 15, push=3.0, lift=2.6, go=5.4, kind="dash"),
      "Runs the donkeys. Runs with them, too.", (0.25, 0.80, 0.75)),
    F("Ines", ("gym", 2, "everyday"), 1.15, 0.90,
      M("uppercut", 0.16, 0.30, 0.40, 0.80, 17, push=1.0, lift=5.0, go=0.8, kind="rise"),
      "Swims to the lighthouse before breakfast.", (0.95, 0.55, 0.45)),
    F("Moss", ("festival", 5, "everyday"), 1.0, 0.95,
      M("throw", 0.36, 0.1, 0.34, 3, 12, push=2.2, kind="shot", shot="rock"),
      "Sells sticks of rock. Has plenty.", (1.0, 0.50, 0.70)),
    F("Cob", ("dungarees", 6, "everyday"), 0.85, 1.20,
      M("slam", 0.38, 0.1, 0.40, 3, 16, high="low", push=1.4, lift=3.0, kind="wave", shot="wave"),
      "Puts up the deckchairs. All of them.", (0.95, 0.80, 0.35)),
    F("Nan Tuck", ("active", 2, "elders"), 0.95, 1.05,
      M("bat_swing", 0.24, 0.42, 0.24, 1.15, 8, push=1.0, kind="whirl"),
      "It's what's in the handbag.", (0.75, 0.60, 1.0)),
    F("Dot", ("courier", 4, "everyday"), 1.20, 0.85,
      M("blast", 0.34, 0.1, 0.34, 3, 12, push=2.6, kind="shot", shot="splash"),
      "Brings the post, and the weather.", (0.45, 0.75, 1.0)),
    F("Mr Marvo", ("dinner_jacket", 1, "everyday"), 1.05, 1.10,
      M("cross", 0.20, 0.30, 0.26, 1.0, 18, push=2.6, lift=2.6, kind="behind"),
      "Twice nightly at the Pavilion.", (1.0, 0.35, 0.35))]
CLIPS = ("guard", "advance", "jab", "cross", "high_kick", "uppercut", "kick", "flying_kick", "heave", "hit", "die",
         "jump", "crouch", "cheer")
P = {"w": (252, 250, 244), "r": (232, 74, 96), "p": (255, 170, 190), "b": (90, 170, 236), "c": (190, 230, 255),
     "k": (40, 34, 46), "l": (140, 92, 60), "t": (200, 150, 100)}
ROCK = "..rr..ww..rr..|.prrwwwwrrrrw.|pprrwwwwrrrrww|pprrwwwwrrrrww|.prrwwwwrrrrw.|..rr..ww..rr.."
GULL = "ww.....ww|.ww...ww.|..wwkww..|...www...", ".........|..wwkww..|.wwwwwww.|ww.....ww"

board = None                                             # (made at the end)


def prepare(b):
    b.pictures({"rock": arcade.paint(ROCK, P), "gull": [arcade.paint(q, P) for q in GULL]})
    jobs = [(w, c) for w in WHO for c in dict.fromkeys((*CLIPS, w.special.clip))]
    for n, (w, clip) in enumerate(jobs):
        which, seed, kit = w.look
        b.pictures({f"{w.name} {clip}": arcade.figure(which, seed, clip, 84, "characters/" + kit)})
        yield (n + 1) / len(jobs)


class Pier(bout.Bout):
    """One go."""
    WHO = WHO
    END = "HOME FOR TEA"
    cam = 0.0

    def at(self, x, y=0.0):
        """Where that is on the screen."""
        return W / 2 + (x - self.cam) * BIG, FRONT - y * BIG

    def happened(self, what, f):
        if self.board.state != "play" or f is not self.me:
            return
        if what == "match":
            CUPS.unlock("match")
        elif what == "champion":
            CUPS.unlock("all")
        elif what == "ko" and self.me.life >= 100:
            CUPS.unlock("neat")
        elif what == "hit" and self.combo[0] >= 5:
            CUPS.unlock("combo")

    def scene(self):
        edge = self.WALL + 0.5 - W / 2 / BIG
        self.cam += (max(-edge, min(edge, (self.me.x + self.foe.x) / 2)) - self.cam) * 0.12
        PLACES[self.stage % len(PLACES)](self.board, self.cam * BIG + self.rng.uniform(-3, 3) * (self.shake > 0))

    def body(self, f):
        b, (x, y) = self.board, self.at(f.x, f.y)
        b.disc(x, FRONT + 2, 17 - 5 * min(1, f.y), (0.02, 0.02, 0.06, 0.40), high=4)
        if f.safe and f.doing == "stand" and int(b.clock * 16) % 2:
            return
        hue = (2.4, 2.2, 2.0, 1) if f.flash else (0.75, 0.85, 1.25, 1) if f.doing == "block" else (1.15, 1.15, 1.15, 1)
        if self.me.who is self.foe.who and f is self.foe:
            hue = (0.7, 0.9, 1.3, 1)
        frames, frame = b.frames(f"{f.who.name} {f.clip}"), f.frame
        if f.doing in ("move", "air", "down", "rise", "hurt", "jump"):
            frame = min(frames - 1, frame)
        m = f.move
        if f.doing == "move" and m.kind in ("dash", "rise", "whirl") and f.t > m.start:
            for i in range(1, 4):                        # (where they just were)
                b.sprite(f"{f.who.name} {f.clip}", x - f.ax * i * 9, y + i * 5 * (m.kind == "rise"), frame, f.side < 0,
                         (*f.who.hue, 0.34 - 0.08 * i))
        side = f.ax < 0 if f.doing == "move" else f.side < 0
        b.sprite(f"{f.who.name} {f.clip}", x, y, frame, side, hue)
        if f.doing == "move" and m.kind == "whirl" and m.start - 0.1 < f.t < m.start + m.live + 0.1:
            a = (f.t - m.start) / m.live * math.tau * 1.5
            hx, hy = x + f.ax * (20 + 26 * abs(math.cos(a))), y - 56 + 12 * math.sin(a)
            b.line(x + f.ax * 14, y - 60, hx, hy - 6, (0.35, 0.2, 0.2), 1.5)
            b.rect(hx - 8, hy - 5, 16, 11, (0.55, 0.16, 0.26))
            b.rect(hx - 8, hy - 5, 16, 3, (0.80, 0.30, 0.42))
            b.rect(hx - 1.5, hy - 3, 3, 3, (1.0, 0.85, 0.4))
        if f.doing == "down" and f.life <= 0:            # (seeing stars)
            for i in range(4):
                a = b.clock * 5 + i * math.pi / 2
                b.text(x - f.side * 24 + math.cos(a) * 13, y - 26 + math.sin(a) * 4, "*", (1.0, 0.95, 0.4), at="middle")

    def bodies(self):
        super().bodies()
        b = self.board
        for s in self.shots:
            x, y = self.at(s["x"], s["y"])
            way = 1 if s["vx"] > 0 else -1
            if s["move"].shot == "rock":
                b.sprite("rock", x, y, turn=s["t"] * 900 * way, grow=1.2)
            elif s["move"].shot == "splash":
                b.glow(x, y, 18, (0.4, 0.7, 1.0), 0.6)
                for i in range(5):
                    b.disc(x - way * i * 5, y + math.sin(s["t"] * 26 + i) * 3, 7 - i, (0.55 + 0.1 * i, 0.82, 1.0))
            else:                                        # (deckchairs, going over one after another)
                for i in range(3):
                    k = max(0.0, math.sin(s["t"] * 14 - i * 1.1))
                    q = x - way * i * 13
                    b.line(q - 7, y, q + 6, y - 20 * k - 3, (0.72, 0.52, 0.34), 2)
                    b.line(q + 7, y, q - 5, y - 17 * k - 3, (0.72, 0.52, 0.34), 2)
                    hue = (0.95, 0.35, 0.35) if i % 2 else (0.98, 0.95, 0.85)
                    b.line(q - 3, y - 5 * k - 2, q + 5, y - 17 * k - 3, hue, 3)
        for sx, sy, _, t, hue in self.stars:
            x, y = self.at(sx, sy)
            k = t / 0.28
            b.glow(x, y, 24 * (1 - k) + 5, hue, 0.9)
            for i in range(8):
                c, s = math.cos(i * math.pi / 4 + 0.3), math.sin(i * math.pi / 4 + 0.3)
                b.line(x + c * 20 * k, y + s * 20 * k, x + c * (8 + 22 * k), y + s * (8 + 22 * k), (*hue, 1 - k), 2)

    def portrait(self, who, x, y, chosen):
        b = self.board
        clip = "advance" if chosen else "guard"
        b.sprite(f"{who.name} {clip}", x, y, b.clock * (12 if chosen else 8), colour=(1, 1, 1, 1) if chosen
                 else (0.55, 0.55, 0.65, 1))


# ----------------------------------------------------------------- along the front. x: how far along, in pixels
def sky(b, top, low, sea=None, line=150):
    n = 12
    for i in range(n):
        k = i / (n - 1)
        b.rect(0, i * line / n, W, line / n + 1, tuple(p + (q - p) * k for p, q in zip(top, low)))
    if sea:
        b.rect(0, line, W, FRONT - line, sea)
        for i in range(26):
            y = line + 2 + (i * 7) % (FRONT - line - 4)
            x = (i * 61 + b.clock * (4 + i % 4) * (1 if i % 2 else -1)) % (W + 40) - 40
            b.rect(x, y, 10 + i * 7 % 22, 1, tuple(min(1, v * 1.5 + 0.06) for v in sea))


def gulls(b, x, many=4, y=50):
    for i in range(many):
        u = (i * 97 + b.clock * (12 + 3 * i) - x * 0.2) % (W + 60) - 30
        b.sprite("gull", u, y + 13 * (i % 3) + 5 * math.sin(b.clock * 1.4 + i), int(b.clock * 4 + i))


def boards(b, x, a=(0.60, 0.43, 0.30), wide=17):
    """The planks they stand on, going away from you."""
    b.rect(0, FRONT - 12, W, H, tuple(v * 0.5 for v in a))
    n = int(x // wide) - 12
    for i in range(n, n + 26):
        k = 0.86 + 0.28 * ((i * 7) % 5) / 4
        q = i * wide - x + W / 2
        far = W / 2 + (q - W / 2) * 0.82
        w1, w2 = wide * 0.82 - 0.8, wide - 1
        near = q + (q - W / 2) * 0.35
        b._quad(((far, FRONT - 12), (far + w1, FRONT - 12), (near + w2, H), (near, H)), b._white * 2,
                tuple(v * k for v in a))
    b.rect(0, FRONT - 12, W, 1.5, tuple(min(1, v * 1.5) for v in a))


def rail(b, x, hue=(0.92, 0.94, 0.96), y=FRONT - 12, high=34, gap=46):
    for i in range(-1, W // gap + 3):
        q = i * gap - (x * 0.82) % gap
        b.rect(q, y - high, 4, high, hue)
        b.rect(q - 1, y - high - 3, 6, 4, hue)
        b.rect(q + 3, y - high, 1, high, tuple(v * 0.7 for v in hue))
    for k in (0.96, 0.5):
        b.rect(0, y - high * k, W, 2.5, hue)
        b.rect(0, y - high * k + 2.5, W, 0.8, tuple(v * 0.65 for v in hue))


def bulbs(b, x, y, hues=((1.0, 0.8, 0.4), (1.0, 0.5, 0.5), (0.5, 0.85, 1.0), (0.7, 1.0, 0.6)), span=80):
    for i in range(-1, W // span + 2):
        q = i * span - (x * 0.6) % span
        for j in range(8):
            u = j / 8
            hue = hues[(i * 8 + j) % len(hues)]
            px, py = q + u * span, y + 15 * (1 - (2 * u - 1) ** 2)
            on = 0.6 + 0.4 * math.sin(b.clock * 4 + j * 1.3 + i)
            b.glow(px, py, 6, hue, 0.5 * on)
            b.disc(px, py, 1.6, tuple(v * (0.6 + 0.4 * on) for v in hue))


def wheel(b, x, y, r):
    """The big wheel, a long way off."""
    a0 = b.clock * 0.18
    p = [(x + math.cos(a0 + i * math.tau / 14) * r, y + math.sin(a0 + i * math.tau / 14) * r) for i in range(14)]
    b.line(x, y, x - r * 0.5, y + r * 1.4, (0.75, 0.72, 0.82), 2.5)
    b.line(x, y, x + r * 0.5, y + r * 1.4, (0.75, 0.72, 0.82), 2.5)
    for i, (u, v) in enumerate(p):
        b.line(x, y, u, v, (0.80, 0.78, 0.88, 0.7), 1)
        b.line(u, v, *p[(i + 1) % 14], (0.88, 0.86, 0.94), 1.5)
        b.rect(u - 3, v, 6, 6, ((0.95, 0.40, 0.40), (0.98, 0.80, 0.35), (0.40, 0.72, 0.90))[i % 3])


def the_pier(b, x):
    sky(b, (0.22, 0.44, 0.70), (0.58, 0.68, 0.70), (0.10, 0.34, 0.46), 140)
    b.disc(250 - x * 0.05, 40, 15, (1.0, 0.98, 0.85))
    for i in range(4):                                   # clouds
        u = (i * 120 - x * 0.1 + b.clock * 2) % (W + 120) - 60
        for dx, r in ((-16, 9), (0, 13), (15, 10)):
            b.disc(u + dx, 58 + i * 11 % 30, r, (1, 1, 1, 0.7), high=r * 0.6)
    wheel(b, 90 - x * 0.25, 92, 40)
    u = 236 - x * 0.35                                   # the pavilion at the end of it
    b.rect(u - 40, 112, 80, 30, (0.92, 0.90, 0.84))
    for i in range(5):
        b.rect(u - 34 + i * 15, 118, 8, 16, (0.35, 0.50, 0.62))
    for dx, r in ((0, 20), (-32, 9), (32, 9)):
        b.disc(u + dx, 112, r, (0.30, 0.62, 0.62), high=r * 1.15)
        b.rect(u + dx - 0.5, 112 - r * 1.15 - 9, 1.5, 9, (0.9, 0.85, 0.7))
    b.rect(u - 41, 112, 82, 3, (0.98, 0.96, 0.92))
    b.rect(u - 60, 141, 120, 4, (0.45, 0.32, 0.26))
    for i in range(9):
        b.rect(u - 56 + i * 14, 144, 2, 26, (0.36, 0.26, 0.22))
    gulls(b, x)
    boards(b, x)
    rail(b, x)
    bulbs(b, x, 104)


def the_bandstand(b, x):
    sky(b, (0.42, 0.30, 0.52), (0.98, 0.66, 0.44), None, 160)
    b.rect(0, 150, W, 60, (0.26, 0.42, 0.28))
    for i in range(9):                                   # trees in the gardens
        u = (i * 53 - x * 0.3) % (W + 80) - 40
        b.rect(u - 2, 118, 4, 36, (0.30, 0.20, 0.18))
        b.disc(u, 108, 19 + i * 5 % 8, (0.20 + 0.03 * (i % 3), 0.36, 0.24))
        b.disc(u - 5, 102, 11, (0.34, 0.48, 0.28))
    u = 160 - x * 0.55
    for q in (-74, -40, 40, 74):
        b.rect(u + q - 2, 78, 5, 92, (0.95, 0.93, 0.90))
    b._quad(((u - 12, 34), (u + 12, 34), (u + 92, 78), (u - 92, 78)), b._white * 2, (0.70, 0.24, 0.28))
    b._quad(((u - 4, 34), (u + 4, 34), (u + 28, 78), (u - 28, 78)), b._white * 2, (0.88, 0.36, 0.36))
    b.rect(u - 94, 76, 188, 6, (0.98, 0.95, 0.88))
    b.disc(u, 32, 6, (0.95, 0.80, 0.40))
    b.rect(u - 90, 150, 180, 30, (0.86, 0.82, 0.78))
    for i in range(12):
        b.rect(u - 86 + i * 15, 154, 9, 22, (0.70, 0.64, 0.64))
    for i in range(5):                                   # the band
        q, k = u - 56 + i * 28, abs(math.sin(b.clock * 5 + i))
        b.disc(q, 124 - 2 * k, 5, (0.80, 0.60, 0.48))
        b.rect(q - 6, 129 - 2 * k, 12, 21, (0.75, 0.16, 0.20))
        b.rect(q - 5, 117 - 2 * k, 10, 3, (0.16, 0.14, 0.24))
        b.disc(q + 8, 134 - 2 * k, 4, (1.0, 0.82, 0.38))
    boards(b, x, (0.70, 0.64, 0.58), 26)
    bulbs(b, x, 84, span=96)


def the_harbour(b, x):
    sky(b, (0.06, 0.08, 0.20), (0.22, 0.26, 0.46), (0.07, 0.12, 0.25), 128)
    rng = random.Random(2)
    for _ in range(40):
        b.rect(rng.randrange(W), rng.randrange(90), 1, 1, (1, 1, 1, 0.6))
    b.disc(70, 34, 12, (0.95, 0.94, 0.84))
    b.disc(75, 31, 11, (0.09, 0.11, 0.24))
    for i in range(9):                                   # houses across the water
        u, h = (i * 46 - x * 0.2) % (W + 90) - 46, 26 + i * 13 % 24
        hue = ((0.30, 0.22, 0.34), (0.22, 0.26, 0.40), (0.34, 0.26, 0.30))[i % 3]
        b.rect(u, 130 - h, 40, h, hue)
        b._quad(((u + 18, 116 - h), (u + 22, 116 - h), (u + 43, 130 - h), (u - 3, 130 - h)), b._white * 2,
                (0.16, 0.13, 0.22))
        for j in range(4):
            if (i * 3 + j) % 4:
                b.rect(u + 6 + j % 2 * 18, 136 - h + j // 2 * 13, 7, 8, (1.0, 0.80, 0.42))
                b.rect(u + 6 + j % 2 * 18, 134 + i * 5 % 9 + j * 5, 7, 1, (1.0, 0.75, 0.4, 0.4))
    for i in range(3):                                   # boats
        u, d = (i * 150 + 40 - x * 0.5) % (W + 160) - 80, 2 * math.sin(b.clock * 1.6 + i)
        hue = ((0.85, 0.30, 0.28), (0.95, 0.90, 0.80), (0.25, 0.52, 0.66))[i]
        b._quad(((u - 34, 158 + d), (u + 38, 154 + d), (u + 26, 178 + d), (u - 26, 178 + d)), b._white * 2, hue)
        b.rect(u - 14, 142 + d, 22, 16, (0.92, 0.90, 0.86))
        b.rect(u - 10, 146 + d, 6, 6, (1.0, 0.82, 0.45))
        b.rect(u + 12, 104 + d, 2, 52, (0.45, 0.34, 0.28))
        b.line(u + 13, 106 + d, u - 30, 156 + d, (0.6, 0.6, 0.7, 0.6), 1)
        b.glow(u + 13, 104 + d, 9, (0.5, 1.0, 0.6), 0.6)
    boards(b, x, (0.40, 0.42, 0.50), 30)
    for i in range(5):                                   # bollards
        u = i * 96 - (x * 0.85) % 96
        b.rect(u, 178, 12, 19, (0.16, 0.16, 0.20))
        b.disc(u + 6, 178, 8, (0.24, 0.24, 0.30), high=5)
    bulbs(b, x, 70)


def the_ballroom(b, x):
    b.rect(0, 0, W, H, (0.36, 0.12, 0.18))
    for i in range(-1, 6):                               # pillars, and mirrors between them
        u = i * 78 - (x * 0.6) % 78
        b.rect(u + 14, 44, 52, 116, (0.72, 0.56, 0.30))
        b.disc(u + 40, 46, 26, (0.72, 0.56, 0.30))
        b.rect(u + 18, 46, 44, 112, (0.28, 0.24, 0.40))
        b.disc(u + 40, 46, 22, (0.28, 0.24, 0.40))
        for j in range(3):
            b.line(u + 24 + 10 * j, 156, u + 40 + 8 * j, 40, (0.55, 0.55, 0.75, 0.20), 5)
        b.rect(u - 4, 0, 13, 200, (0.94, 0.88, 0.78))
        b.rect(u - 4, 0, 3, 200, (1.0, 0.98, 0.92))
        b.rect(u + 6, 0, 3, 200, (0.70, 0.62, 0.55))
        b.rect(u - 8, 20, 21, 8, (0.92, 0.76, 0.40))
    for i in range(-1, 4):                               # chandeliers
        u = i * 140 + 50 - (x * 0.75) % 140
        b.rect(u, 0, 1, 30, (0.9, 0.75, 0.4))
        for j in range(7):
            q = u + (j - 3) * 8
            v = 38 + 8 * math.cos((j - 3) / 3 * 1.4)
            b.glow(q, v, 9, (1.0, 0.85, 0.5), 0.5)
            b.rect(q - 1, v, 2, 5, (1.0, 0.95, 0.8))
        b.rect(u - 24, 43, 49, 2, (0.95, 0.78, 0.40))
    for i in range(16):                                  # dancers who've stopped to look
        u, k = (i * 27 - x * 0.7) % (W + 40) - 20, math.sin(b.clock * 3 + i * 2) * 1.5
        hue = ((0.26, 0.20, 0.36), (0.48, 0.24, 0.40), (0.22, 0.30, 0.42))[i % 3]
        b.disc(u, 158 + k, 5, (0.42, 0.28, 0.26))
        b.disc(u, 182 + k, 11, hue, high=20)
    boards(b, x, (0.78, 0.50, 0.28), 14)


def the_lighthouse(b, x):
    sky(b, (0.10, 0.12, 0.20), (0.34, 0.38, 0.48), (0.10, 0.18, 0.26), 150)
    a = b.clock * 0.9
    u = 70 - x * 0.35
    c = math.cos(a)                                      # the beam, going round
    reach = 420 * c
    if abs(c) > 0.05:
        b._quad(((u, 38), (u, 42), (u + reach, 40 + 60 * abs(c)), (u + reach, 40 - 60 * abs(c))), b._white * 2,
                (1.0, 0.95, 0.7, 0.16))
    b._quad(((u - 12, 52), (u + 12, 52), (u + 22, 168), (u - 22, 168)), b._white * 2, (0.92, 0.90, 0.88))
    for i in range(3):
        y = 62 + i * 36
        w0, w1 = 13 + i * 3.1, 14.4 + i * 3.1
        b._quad(((u - w0, y), (u + w0, y), (u + w1, y + 17), (u - w1, y + 17)), b._white * 2, (0.82, 0.24, 0.24))
    b.rect(u - 15, 48, 30, 5, (0.20, 0.20, 0.26))
    b.rect(u - 8, 32, 16, 16, (0.95, 0.88, 0.55))
    b.disc(u, 32, 10, (0.82, 0.24, 0.24), high=9)
    b.glow(u, 40, 16 + 26 * max(0.0, math.sin(a)) ** 6, (1.0, 0.95, 0.7), 0.9)
    for i in range(6):                                   # rocks, and the sea on them
        q = (i * 71 - x * 0.55) % (W + 100) - 50
        k = max(0.0, math.sin(b.clock * 1.7 + i * 1.9))
        b.disc(q, 182, 30, (0.17, 0.18, 0.22), high=22)
        b.disc(q - 6, 176, 18, (0.25, 0.26, 0.31), high=12)
        for j in range(5):
            b.disc(q - 24 + j * 12, 176 - k * (18 - 6 * abs(j - 2)), 4 + 2 * k, (0.85, 0.92, 1.0, 0.5 * k))
    for i in range(50):                                  # rain
        q = (i * 47 - b.clock * 120 - x) % (W + 20)
        y = (i * 83 + b.clock * 420) % H
        b.line(q, y, q - 4, y + 11, (0.7, 0.8, 1.0, 0.28), 1)
    boards(b, x, (0.42, 0.44, 0.48), 34)
    rail(b, x, (0.80, 0.26, 0.26))


PLACES = (the_pier, the_bandstand, the_harbour, the_ballroom, the_pier, the_lighthouse)


def title(b):
    the_pier(b, 20 * math.sin(b.clock * 0.3))
    t = b.clock % 2.4
    a, c = WHO[int(b.clock / 2.4) % 6], WHO[int(b.clock / 2.4 + 3) % 6]
    swing = t > 1.2
    b.sprite(f"{a.name} {'high_kick' if swing else 'guard'}", 116, FRONT, min(8, (t - 1.2) * 14) if swing else t * 8)
    late = swing and 0.25 < t - 1.2 < 0.6
    frame = min(5, (t - 1.45) * 14) if late else t * 8
    b.sprite(f"{c.name} {'hit' if late else 'guard'}", 178 + 5 * late, FRONT, frame, flip=True)


board = arcade.Board("Pier Pressure", Pier, buttons={"a": "Punch", "b": "Kick", "x": "Special"}, art=title,
                     name="pier_pressure", prepare=prepare,
                     best=[(60000, "NAN"), (42000, "MRM"), (26000, "COB"), (14000, "DOT"), (6000, "MOS")],
                     about="Best of three. Then tea.")
board.sounds({**bout.sounds(),
              "music0": arcade.tune(
    ("a2 a2 - a2 c3 - a2 - f2 f2 - f2 g2 - e2 - a2 a2 - a2 c3 - d3 - e3 - d3 - b2 - g2 -", "triangle", 0.5),
    ("a4 _ c5 - e5 _ d5 c5 a4 _ - - g4 a4 - - a4 _ c5 - e5 _ g5 e5 d5 _ c5 _ b4 _ - -", "square", 0.10),
    ("x - x x x - x - x - x x x - x x x - x x x - x - x - x x x x x x", "square", 0.08), pace=0.115),
              "music1": arcade.tune(
    ("d3 - d3 a2 - a2 d3 - c3 - c3 g2 - g2 c3 - a#2 - a#2 f2 - f2 a#2 - a2 - a2 e3 - c#3 a2 -", "triangle", 0.5),
    ("d5 - a4 - f4 - a4 d5 c5 - g4 - e4 - g4 c5 a#4 - f4 - d4 - f4 a#4 a4 _ _ e4 g4 _ a4 _", "square", 0.10),
    ("x - - x x - - x x - - x x - - x x - - x x - - x x x - x x - x x", "square", 0.08), pace=0.11)})
board.play_forever()
