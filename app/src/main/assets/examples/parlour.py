"""Lamplight Parlour: seven table games on generated art (procibattle's cards, puzzles and boardgames modules).

- Patience: Klondike with a deck drawn from scratch (portraits on the court cards). Drag cards, or tap one
  to send it where it can go; tap the stock to turn cards. Undo, a hint, or let the computer play it out.
- Gem Swap: swap neighbouring gems to make lines of three; cascades score more. Reach the target in the
  moves you have. Tap a gem then its neighbour, or swipe it.
- Sudoku: always one answer; three difficulties. Tap a square, then a number. Clashes show in red.
- Jigsaw: a landscape painted from the seed, cut into pieces with knobs and holes. Drag them into the frame;
  a piece snaps home when it's near its place.
- Draughts, Reversi and Four in a Row: against the computer (it thinks a few moves ahead), or a friend on the
  other side of the same screen. In draughts captures are forced, and carry on.

"Play with friends" does it over the same Wi-Fi, or the internet (andopy_gui.net): the board games against each
other, with up to two more watching, and jigsaws and sudokus together.
"""
import json
import math
import random

import numpy as np

from andopy_gui import awards, friends, gamepad, gl, imgui, net, procgen, rumble, scene, touch
from andopy_gui.jrpg2d import _cached
from procibattle import boardgames as B
from procibattle import cards as K
from procibattle import puzzles as Z

TABLES = ["patience", "gems", "sudoku", "jigsaw", "draughts", "reversi", "four"]
BOARDS = ["draughts", "reversi", "four"]
TOGETHER = BOARDS + ["jigsaw", "sudoku"]        # what can be played with others in a room
GAME = "parlour/1"
TITLES = {"patience": "Patience", "gems": "Gem Swap", "sudoku": "Sudoku", "jigsaw": "Jigsaw",
          "draughts": "Draughts", "reversi": "Reversi", "four": "Four in a Row"}
BLURB = {"patience": "Build the four suits up from the aces. Klondike, one card or three at a time.",
         "gems": "Line up three or more. Reach the target score before the moves run out.",
         "sudoku": "Every row, column and box holds 1 to 9. Always exactly one answer.",
         "jigsaw": "Drag the pieces into the frame. They snap home when they're close.",
         "draughts": "Take every piece the other side has, or leave it no move.",
         "reversi": "Shut a line of theirs between two of yours and it turns over. Most discs wins.",
         "four": "Drop your discs until four of them make a line, any way at all."}
SOUNDS = ("card_flip", "card_slide", "shuffle", "piece_tap", "match_chime", "coin", "gem", "level_up", "fail",
          "page_turn", "pickup")
CUPS = awards.Awards("parlour", [
    awards.Award("patience", "All Four Home", "Finish a game of patience", icon="favourite"),
    awards.Award("three", "Real Patience", "Finish patience turning three at a time", icon="time"),
    awards.Award("undo", "No Second Thoughts", "Finish patience without undo or a hint", icon="confirm"),
    awards.Award("cascade", "Chain Reaction", "Set off a cascade of five in Gem Swap", icon="gem", goal=5),
    awards.Award("gems", "Glittering", "Clear level 5 of Gem Swap", icon="treasure", goal=5),
    awards.Award("sudoku", "Eighty-one Squares", "Solve a sudoku", icon="book"),
    awards.Award("pure", "In Ink", "Solve a sudoku with no hints and no mistakes", icon="scroll"),
    awards.Award("jigsaw", "The Last Piece", "Finish a jigsaw", icon="map"),
    awards.Award("draughts", "Crowned", "Beat the computer at draughts", icon="trophy"),
    awards.Award("reversi", "Turncoats", "Beat the computer at reversi", icon="refresh"),
    awards.Award("four", "All in a Line", "Beat the computer at four in a row", icon="confirm"),
    awards.Award("company", "Good Company", "Finish a game with friends in a room", icon="party"),
    awards.Award("all", "House Favourite", "Win at five different tables", icon="home", goal=5)])
CARD_W = 78                      # pixels a card on the deck sheet
GEM = 64
FELT = (0.09, 0.27, 0.16, 1.0)

view = gl.window("Lamplight Parlour")
ui = imgui.Renderer(view)
pad = touch.layer(view)
keys, tapped = set(), set()


def key_down(e):
    keys.add(e.keysym.lower())
    tapped.add(e.keysym.lower())


view.master.bind("<KeyPress>", key_down)
pads = gamepad.layer(view)
pads.bind({"b": ("Escape", "Tables"), "start": ("Escape", "")}, pointer=True)     # a gamepad moves a pointer
view.master.bind("<KeyRelease>", lambda e: keys.discard(e.keysym.lower()))


def col(r, g, b, a=1.0):
    return imgui.color_u32(r, g, b, a)


def sound(name, vol=0.6, pitch=1.0):
    procgen.play(name, vol, pitch)


def fixed(m):
    """A move as it comes over the network, its lists as tuples (whether it's allowed is for the rules to say)."""
    return tuple(fixed(q) for q in m) if isinstance(m, (list, tuple)) else m


def ints(xs, *tops):
    """Whether xs is a list of whole numbers, each from 0 to below its top."""
    return isinstance(xs, list) and len(xs) == len(tops) and all(type(x) is int and 0 <= x < t
                                                                 for x, t in zip(xs, tops))


def win(table, own=True):
    """A table won: its achievement (own), and one of the five."""
    if own:
        CUPS.unlock(table)
    CUPS.collect("all", table)


def big_text(dl, pos, colour, text, size):
    try:
        dl.add_text_font_ptr(imgui.get_font(), size, pos, colour, text)
    except Exception:
        dl.add_text(pos, colour, text)


class Tex:
    """An image as a texture (made on first use); draw(dl, p0, p1, rect=(x, y, w, h) in image pixels)."""

    def __init__(self, img, smooth=True):
        self.img, self.smooth, self.tex = img, smooth, None

    def draw(self, dl, p0, p1, rect=None, tint=0xFFFFFFFF):
        if self.tex is None:
            self.tex = procgen.image_texture(self.img, smooth=self.smooth)
        h, w = self.img.shape[:2]
        x, y, rw, rh = rect or (0, 0, w, h)
        e = 0.5
        uv0 = ((x + e) / w, 1 - (y + e) / h)
        uv1 = ((x + rw - e) / w, 1 - (y + rh - e) / h)
        dl.add_image(self.tex.id, p0, p1, uv0, uv1, tint)


def inside(x, y, x0, y0, x1, y1):
    return x0 <= x <= x1 and y0 <= y <= y1


class Shared:
    """A table several can sit at. What anybody does goes through act(): alone it just happens; in a room the
    host's copy decides whether it may and in what order, and everybody then does the same."""

    def act(self, do):
        room = self.app.room
        if room is not None and not room.hosting:
            self.app.tell(do)                                   # (the host tells us, too, once it's done)
        elif self.apply(do, 0) and room is not None:
            self.app.tell(do)

    def told(self, who, do):
        """Somebody in the room did something."""
        if not self.app.room.hosting:
            self.apply(do, None)
        elif self.apply(do, who):
            self.app.tell(do)

    def apply(self, do, who):
        """Does it, if it's allowed (False if not). who: who asks, for the host to check; None: the host said so."""
        raise NotImplementedError

    def story(self):
        """Everything done so far, for somebody who has just come: replay(story) catches a new table up."""
        raise NotImplementedError

    def replay(self, story):
        raise NotImplementedError


# --------------------------------------------------------------------------- patience

class Patience:
    name = "patience"

    def __init__(self, app, seed, three=False):
        self.app, self.seed, self.three = app, seed, three
        self.g = K.Klondike(seed, 3 if three else 1)
        self.helped = False
        self.drag = None                 # {"src", "cards", "x", "y", "dx", "dy"}
        self.auto, self.auto_t, self.stuck = False, 0.0, 0
        self.done = False
        self.geo = None
        self.flash = None
        sound("shuffle", 0.5)

    def status(self):
        g = self.g
        up = sum(len(f) for f in g.foundations)
        return f"{up} of 52 home   moves {g.moves_made}   passes {g.passes}"

    def layout(self, f):
        top = self.app.top
        W, H = f.width, f.height
        gap = max(6.0, W * 0.012)
        cw = min((W - gap * 8) / 7, (H - top - gap * 3) / (1.4 * 3.4))
        ch = cw * 1.4
        x0 = (W - (7 * cw + 6 * gap)) / 2
        self.geo = {"cw": cw, "ch": ch, "gap": gap, "xs": [x0 + i * (cw + gap) for i in range(7)],
                    "ytop": top + gap, "ytab": top + gap * 2.5 + ch, "H": H}

    def pile_ys(self, i):
        g, geo = self.g, self.geo
        pile = g.tableau[i]
        offs = [geo["ch"] * (0.26 if up else 0.11) for _, up in pile[:-1]]
        room = geo["H"] - geo["gap"] - geo["ytab"] - geo["ch"]
        k = min(1.0, room / max(1.0, sum(offs)))
        ys, y = [], geo["ytab"]
        for o in offs:
            ys.append(y)
            y += o * k
        if pile:
            ys.append(y)
        return ys

    def hit(self, x, y):
        """The place under (x, y): ("stock",), ("waste",), ("found", i) or ("tab", i, k) (k: the card; the
        pile's length below its last card), or None."""
        geo = self.geo
        cw, ch, xs = geo["cw"], geo["ch"], geo["xs"]
        for i, x0 in enumerate(xs):
            if not (x0 <= x <= x0 + cw):
                continue
            if geo["ytop"] <= y <= geo["ytop"] + ch:
                if i == 0:
                    return ("stock",)
                if i == 1:
                    return ("waste",)
                if i >= 3:
                    return ("found", i - 3)
                return None
            ys = self.pile_ys(i)
            if not ys:
                return ("tab", i, 0) if y >= geo["ytab"] else None
            for k in range(len(ys) - 1, -1, -1):
                if ys[k] <= y <= ys[k] + ch:
                    return ("tab", i, k)
            return ("tab", i, len(ys)) if y > ys[-1] else None
        return None

    def target(self, x, y):
        """Where a dragged card dropped with its middle at (x, y) would go."""
        geo = self.geo
        for i, x0 in enumerate(geo["xs"]):
            if x0 - geo["gap"] / 2 <= x <= x0 + geo["cw"] + geo["gap"] / 2:
                if y < geo["ytab"] - geo["gap"]:
                    return ("found", i - 3) if i >= 3 else None
                return ("tab", i)
        return None

    def press(self, x, y):
        if self.done:
            return
        self.auto = False
        h = self.hit(x, y)
        if h is None or h[0] == "stock":
            return
        src = h if h[0] != "tab" else ("tab", h[1], h[2])
        cards = self.g.cards_at(src)
        if not cards:
            return
        geo = self.geo
        if h[0] == "tab":
            sx, sy = geo["xs"][h[1]], self.pile_ys(h[1])[h[2]]
        elif h[0] == "waste":
            sx, sy = geo["xs"][1], geo["ytop"]
        else:
            sx, sy = geo["xs"][3 + h[1]], geo["ytop"]
        self.drag = {"src": src, "cards": cards, "x": sx, "y": sy, "dx": x - sx, "dy": y - sy, "moved": False}

    def move_to(self, x, y):
        d = self.drag
        if d:
            d["x"], d["y"] = x - d["dx"], y - d["dy"]
            d["moved"] = True

    def release(self, x, y, moved):
        d, self.drag = self.drag, None
        if self.done:
            return
        if not moved:
            self.tap(x, y)
            return
        if d is None:
            return
        dst = self.target(d["x"] + self.geo["cw"] / 2, d["y"] + self.geo["ch"] * 0.3)
        if dst and self.do(d["src"], dst):
            return
        sound("card_flip", 0.25, 0.8)

    def tap(self, x, y):
        h = self.hit(x, y)
        if h is None:
            return
        if h[0] == "stock":
            if self.g.draw():
                sound("card_flip" if self.g.waste else "shuffle", 0.5)
            return
        src = h if h[0] != "tab" else ("tab", h[1], h[2])
        cards = self.g.cards_at(src)
        if not cards:
            return
        if len(cards) == 1 and self.do(src, ("found", cards[0].suit)):
            return
        tabs = sorted(range(7), key=lambda j: (not self.g.tableau[j], j))
        for j in tabs:
            if self.do(src, ("tab", j)):
                return
        self.flash = (src, 0.3)
        sound("card_flip", 0.25, 0.7)

    def do(self, src, dst):
        if not self.g.move(src, dst):
            return False
        sound("card_slide" if dst[0] == "tab" else "card_flip", 0.6, 1.0 if dst[0] == "tab" else 1.2)
        if self.g.won():
            self.done = True
            self.app.say("All four suits home!")
            win("patience")
            if self.three:
                CUPS.unlock("three")
            if not self.helped:
                CUPS.unlock("undo")
            sound("level_up", 0.7)
        return True

    def undo(self):
        if self.g.undo():
            self.helped = True
            sound("card_flip", 0.4, 0.9)

    def hint(self):
        h = self.g.hint()
        self.helped = True
        if h == "draw":
            self.app.say("Turn a card from the stock")
        elif h:
            src, dst = h
            self.flash = (src, 1.0)
            where = "home" if dst[0] == "found" else f"onto pile {dst[1] + 1}"
            self.app.say(f"Move the {self.g.cards_at(src)[0].name()} {where}")
        else:
            self.app.say("No moves left: try a new deal")

    def update(self, dt):
        if self.flash:
            self.flash = (self.flash[0], self.flash[1] - dt) if self.flash[1] > dt else None
        if not self.auto or self.done:
            return
        self.auto_t -= dt
        if self.auto_t > 0:
            return
        self.auto_t = 0.12
        g = self.g
        h = g.hint()
        if h is None:
            self.auto = False
            return
        if h == "draw":
            before = g.moves_made
            if not g.stock:
                self.stuck = self.stuck + 1 if before == getattr(self, "_last", -1) else 0
                self._last = before
                if self.stuck >= 2:
                    self.auto = False
                    self.app.say("The computer is stuck too")
                    return
            g.draw()
            sound("card_flip", 0.3)
        else:
            self.do(*h)

    def draw_card(self, dl, card, x, y, up=True, tint=0xFFFFFFFF):
        cw, ch = self.geo["cw"], self.geo["ch"]
        deck = self.app.deck
        rect = deck.info["cards"][card.name()] if up else deck.info["back"]
        dl.add_rect_filled((x + 2, y + 3), (x + cw + 2, y + ch + 3), col(0, 0, 0, 0.25), cw * 0.07)
        deck.draw(dl, (x, y), (x + cw, y + ch), rect, tint)

    def slot(self, dl, x, y, label=""):
        cw, ch = self.geo["cw"], self.geo["ch"]
        dl.add_rect((x, y), (x + cw, y + ch), col(1, 1, 1, 0.25), cw * 0.07, thickness=2.0)
        if label:
            big_text(dl, (x + cw * 0.38, y + ch * 0.4), col(1, 1, 1, 0.3), label, cw * 0.3)

    def draw(self, dl, f, dt):
        self.layout(f)
        geo, g = self.geo, self.g
        xs, ytop, ch = geo["xs"], geo["ytop"], geo["ch"]
        d = self.drag if self.drag and self.drag["moved"] else None
        hidden = d["src"] if d else None
        flash = self.flash[0] if self.flash else None
        # stock and waste
        if g.stock:
            for k in range(min(3, len(g.stock))):
                self.draw_card(dl, g.stock[-1], xs[0] - k * 1.5, ytop - k * 1.5, up=False)
        else:
            self.slot(dl, xs[0], ytop, "O")
        show = g.waste[-3:] if self.three else g.waste[-1:]
        if hidden and hidden[0] == "waste":
            show = show[:-1]
        if not g.waste:
            self.slot(dl, xs[1], ytop)
        for k, c in enumerate(show):
            self.draw_card(dl, c, xs[1] + k * geo["cw"] * 0.22, ytop,
                           tint=col(1, 1, 0.6) if flash == ("waste",) and k == len(show) - 1 else 0xFFFFFFFF)
        for i in range(4):
            pile = g.foundations[i]
            if hidden == ("found", i):
                pile = pile[:-1]
            if pile:
                self.draw_card(dl, pile[-1], xs[3 + i], ytop)
            else:
                self.slot(dl, xs[3 + i], ytop, "A")
        for i in range(7):
            ys = self.pile_ys(i)
            if not ys:
                self.slot(dl, xs[i], geo["ytab"], "K")
            for k, ((c, up), y) in enumerate(zip(g.tableau[i], ys)):
                if hidden and hidden[0] == "tab" and hidden[1] == i and k >= hidden[2]:
                    break
                lit = flash and flash[0] == "tab" and flash[1] == i and k >= flash[2]
                self.draw_card(dl, c, xs[i], y, up, col(1, 1, 0.6) if lit else 0xFFFFFFFF)
        if d:
            for k, c in enumerate(d["cards"]):
                self.draw_card(dl, c, d["x"], d["y"] + k * ch * 0.26)

    def toolbar(self):
        if imgui.button("New deal"):
            self.app.start("patience")
        imgui.same_line()
        if imgui.button("Undo"):
            self.undo()
        imgui.same_line()
        if imgui.button("Hint"):
            self.hint()
        imgui.same_line()
        if imgui.button("Stop" if self.auto else "Auto-play"):
            self.auto = not self.auto
            self.stuck = 0


# --------------------------------------------------------------------------- gem swap

class Gems:
    name = "gems"
    N, KINDS, MOVES = 8, 6, 25

    def __init__(self, app, seed, level=1):
        self.app, self.seed, self.level = app, seed, level
        self.m = Z.match3(self.N, self.N, self.KINDS, seed * 31 + level)
        self.moves = self.MOVES
        self.target = 1500 + 700 * level
        self.sel, self.press_at = None, None
        self.off = [[0.0] * self.N for _ in range(self.N)]
        self.pops, self.shake = [], 0.0
        self.done = None                  # "won" or "lost"

    def status(self):
        return f"level {self.level}   score {self.m.score:,} / {self.target:,}   moves {self.moves}"

    def layout(self, f):
        top = self.app.top
        self.cell = min((f.width - 30) / self.N, (f.height - top - 50) / self.N)
        self.bx = (f.width - self.N * self.cell) / 2
        self.by = top + 40 + (f.height - top - 50 - self.N * self.cell) / 2

    def cell_at(self, x, y):
        c, r = int((x - self.bx) // self.cell), int((y - self.by) // self.cell)
        return (r, c) if 0 <= r < self.N and 0 <= c < self.N else None

    def press(self, x, y):
        self.press_at = (x, y, self.cell_at(x, y))

    def move_to(self, x, y):
        pass

    def release(self, x, y, moved):
        if self.done or self.press_at is None:
            return
        x0, y0, a = self.press_at
        self.press_at = None
        if a is None:
            return
        if moved:                                 # a swipe: towards the neighbour it points at
            dx, dy = x - x0, y - y0
            b = (a[0], a[1] + (1 if dx > 0 else -1)) if abs(dx) > abs(dy) else (a[0] + (1 if dy > 0 else -1), a[1])
            if 0 <= b[0] < self.N and 0 <= b[1] < self.N:
                self.swap(a, b)
            self.sel = None
            return
        if self.sel and abs(self.sel[0] - a[0]) + abs(self.sel[1] - a[1]) == 1:
            self.swap(self.sel, a)
            self.sel = None
        else:
            self.sel = None if self.sel == a else a
            sound("pickup", 0.25, 1.4)

    def swap(self, a, b):
        steps = self.m.swap(a, b)
        if not steps:
            self.shake = 0.3
            sound("fail", 0.25, 1.5)
            return False
        self.moves -= 1
        cleared, low = {}, {}
        for s in steps:
            for r, c in s["cleared"]:
                cleared[c] = cleared.get(c, 0) + 1
                low[c] = max(low.get(c, 0), r)
                self.pops.append([r, c, 0.0])
        for c, n in cleared.items():
            for r in range(low[c] + 1):
                self.off[r][c] = -float(n)
        for k in range(min(len(steps), 4)):
            sound("match_chime", 0.5, 1.0 + 0.15 * k)
        CUPS.best("cascade", len(steps))
        rumble.play("tap", min(1.0, 0.4 + 0.2 * len(steps)))
        if len(steps) >= 3:
            self.app.say(f"Cascade x{len(steps)}!")
        if self.m.score >= self.target:
            self.done = "won"
            self.app.say(f"Level {self.level} cleared!")
            win("gems", False)
            CUPS.best("gems", self.level)
            sound("level_up", 0.7)
        elif self.moves <= 0:
            self.done = "lost"
            self.app.say("Out of moves")
            sound("fail", 0.6)
        elif not self.m.moves():
            self.m.shuffle()
            self.app.say("No moves left: shuffled")
            sound("shuffle", 0.5)
        return True

    def update(self, dt):
        for row in self.off:
            for c in range(self.N):
                if row[c] < 0:
                    row[c] = min(0.0, row[c] + dt * 9)
        for p in self.pops:
            p[2] += dt
        self.pops = [p for p in self.pops if p[2] < 0.4]
        self.shake = max(0.0, self.shake - dt)

    def draw(self, dl, f, dt):
        self.layout(f)
        cs, N = self.cell, self.N
        sx = math.sin(self.shake * 60) * 4 * (self.shake > 0)
        bx, by = self.bx + sx, self.by
        dl.add_rect_filled((bx - 6, by - 6), (bx + N * cs + 6, by + N * cs + 6), col(0.05, 0.08, 0.12, 0.85), 10)
        for r in range(N):
            for c in range(N):
                if (r + c) % 2:
                    dl.add_rect_filled((bx + c * cs, by + r * cs), (bx + (c + 1) * cs, by + (r + 1) * cs),
                                       col(1, 1, 1, 0.04))
        gems = self.app.gems
        dl.push_clip_rect((bx - 6, by - 6), (bx + N * cs + 6, by + N * cs + 6), True)
        for r in range(N):
            for c in range(N):
                k = self.m.board[r][c]
                y = by + (r + self.off[r][c]) * cs
                x = bx + c * cs
                pad_ = cs * 0.06
                if self.sel == (r, c):
                    dl.add_rect_filled((x, y), (x + cs, y + cs), col(1, 1, 1, 0.25), 6)
                    pad_ = cs * 0.02 - math.sin(self.app.t * 8) * cs * 0.03
                gems.draw(dl, (x + pad_, y + pad_), (x + cs - pad_, y + cs - pad_), (k * GEM, 0, GEM, GEM))
        dl.pop_clip_rect()
        for r, c, t in self.pops:
            cx, cy = bx + (c + 0.5) * cs, by + (r + 0.5) * cs
            for i in range(6):
                a = i * math.pi / 3 + r
                d = t * cs * 2.2
                dl.add_circle_filled((cx + math.cos(a) * d, cy + math.sin(a) * d), cs * 0.08 * (1 - t / 0.4),
                                     col(1, 0.95, 0.7, 1 - t / 0.4))
        frac = min(1.0, self.m.score / self.target)
        k = pad.scale
        dl.add_rect_filled((bx, by - 32 * k), (bx + N * cs, by - 18 * k), col(0, 0, 0, 0.4), 6)
        dl.add_rect_filled((bx, by - 32 * k), (bx + N * cs * frac, by - 18 * k), col(1, 0.8, 0.3, 0.95), 6)

    def toolbar(self):
        if self.done == "won" and imgui.button("Next level"):
            self.app.table = Gems(self.app, self.seed, self.level + 1)
            imgui.same_line()
        if imgui.button("Restart"):
            self.app.table = Gems(self.app, self.seed + 1, self.level)
        imgui.same_line()
        if imgui.button("Show a move"):
            mv = self.m.moves()
            if mv:
                self.sel = mv[0][0]


# --------------------------------------------------------------------------- sudoku

LEVELS = {"gentle": 38, "tricky": 31, "fiendish": 26}
COATS = [(0.9, 0.6, 0.1), (0.8, 0.2, 0.5), (0.1, 0.6, 0.5), (0.5, 0.3, 0.8)]   # whose square is whose


class Sudoku(Shared):
    name = "sudoku"

    def __init__(self, app, seed, level="gentle"):
        self.app, self.seed, self.level = app, seed, level
        self.p = Z.sudoku(seed, LEVELS[level])
        self.grid = [row[:] for row in self.p.grid]
        self.sel = None
        self.mistakes, self.hints = 0, 0
        self.done = False
        self.t = 0.0
        self.eyes, self.shown = {}, None  # in a room: the squares the others have chosen, and mine as they know it

    def status(self):
        filled = sum(1 for row in self.grid for v in row if v)
        m, s = divmod(int(self.t), 60)
        return f"{self.level}   {filled}/81   {m}:{s:02d}   hints {self.hints}"

    def layout(self, f):
        top = self.app.top
        W, H = f.width, f.height
        wide = W > H * 1.1
        if wide:
            self.size = min(H - top - 30, W * 0.6)
            self.bx, self.by = (W - self.size * 1.45) / 2, top + (H - top - self.size) / 2
            self.kx, self.ky = self.bx + self.size * 1.07, self.by + self.size * 0.12
        else:
            self.size = min(W - 30, (H - top) * 0.62)
            self.bx, self.by = (W - self.size) / 2, top + 20
            self.kx, self.ky = (W - self.size * 0.38) / 2, self.by + self.size + 20
        self.key = self.size * 0.12

    def key_rect(self, v):
        i = v - 1 if v else 9
        r, c = divmod(i, 3)
        x, y = self.kx + c * self.key * 1.06, self.ky + r * self.key * 1.06
        return x, y, x + self.key, y + self.key

    def press(self, x, y):
        pass

    def move_to(self, x, y):
        pass

    def release(self, x, y, moved):
        if self.done:
            return
        cs = self.size / 9
        if inside(x, y, self.bx, self.by, self.bx + self.size, self.by + self.size):
            self.sel = (int((y - self.by) // cs), int((x - self.bx) // cs))
            sound("pickup", 0.2, 1.6)
            return
        for v in range(10):
            if inside(x, y, *self.key_rect(v)):
                self.enter(v)
                return

    def enter(self, v):
        if self.sel is None:
            return
        r, c = self.sel
        if self.p.grid[r][c]:
            return
        self.act(["put", r, c, v])

    def apply(self, do, who):
        if self.done or not (isinstance(do, list) and do[:1] == ["put"] and ints(do[1:], 9, 9, 10)):
            return False
        r, c, v = do[1:]
        if self.p.grid[r][c]:
            return False
        self.grid[r][c] = v
        if v and v != self.p.solution[r][c]:
            self.mistakes += 1
        sound("piece_tap", 0.4, 1.3)
        if self.p.solved(self.grid):
            self.done = True
            self.app.say("Solved!")
            win("sudoku")
            if not self.hints and not self.mistakes and self.app.room is None:
                CUPS.unlock("pure")
            sound("level_up", 0.7)
            self.app.finished()
        return True

    def story(self):
        return self.grid

    def replay(self, story):
        for r, row in enumerate(story[:9]):
            for c, v in enumerate(row[:9]):
                if v != self.grid[r][c]:
                    self.apply(["put", r, c, v], None)

    def look(self, who, at):
        """Somebody else's chosen square."""
        if ints(at, 9, 9):
            self.eyes[who] = at

    def hint(self):
        h = self.p.hint(self.grid, random.Random(self.hints))
        if h:
            r, c, v = h
            self.sel = (r, c)
            self.hints += 1
            self.enter(v)

    def update(self, dt):
        if not self.done:
            self.t += dt
        if self.app.room is not None and self.sel != self.shown:
            self.shown = self.sel
            self.app.room.send({"look": list(self.sel)}, key="look")
        for k, v in (("1", 1), ("2", 2), ("3", 3), ("4", 4), ("5", 5), ("6", 6), ("7", 7), ("8", 8), ("9", 9),
                     ("0", 0), ("backspace", 0), ("delete", 0)):
            if k in tapped:
                self.enter(v)
        if self.sel:
            r, c = self.sel
            for k, (dr, dc) in (("up", (-1, 0)), ("down", (1, 0)), ("left", (0, -1)), ("right", (0, 1))):
                if k in tapped:
                    self.sel = ((r + dr) % 9, (c + dc) % 9)

    def draw(self, dl, f, dt):
        self.layout(f)
        bx, by, size = self.bx, self.by, self.size
        cs = size / 9
        dl.add_rect_filled((bx - 4, by - 4), (bx + size + 4, by + size + 4), col(0.96, 0.94, 0.88), 6)
        bad = self.p.check(self.grid)
        sel = self.sel
        same = self.grid[sel[0]][sel[1]] if sel else 0
        for r in range(9):
            for c in range(9):
                x, y = bx + c * cs, by + r * cs
                if sel and (r == sel[0] or c == sel[1] or (r // 3, c // 3) == (sel[0] // 3, sel[1] // 3)):
                    dl.add_rect_filled((x, y), (x + cs, y + cs), col(0.85, 0.9, 1.0))
                if sel == (r, c):
                    dl.add_rect_filled((x, y), (x + cs, y + cs), col(0.6, 0.75, 1.0))
                v = self.grid[r][c]
                if not v:
                    continue
                if same and v == same and sel != (r, c):
                    dl.add_rect_filled((x, y), (x + cs, y + cs), col(0.75, 0.85, 1.0))
                given = bool(self.p.grid[r][c])
                ink = col(0.85, 0.15, 0.15) if (r, c) in bad else (col(0.1, 0.1, 0.12) if given
                                                                     else col(0.15, 0.3, 0.75))
                big_text(dl, (x + cs * 0.32, y + cs * 0.14), ink, str(v), cs * 0.72)
        for who, (r, c) in self.eyes.items():
            if self.app.room is not None and who in self.app.room.people:
                x, y = bx + c * cs, by + r * cs
                dl.add_rect((x + 2, y + 2), (x + cs - 2, y + cs - 2), col(*COATS[who % len(COATS)]), 4, thickness=3.0)
        for i in range(10):
            w = 3 if i % 3 == 0 else 1
            dl.add_line((bx + i * cs, by), (bx + i * cs, by + size), col(0.2, 0.2, 0.25), w)
            dl.add_line((bx, by + i * cs), (bx + size, by + i * cs), col(0.2, 0.2, 0.25), w)
        counts = [sum(row.count(v) for row in self.grid) for v in range(10)]
        for v in range(10):
            x0, y0, x1, y1 = self.key_rect(v)
            full = v and counts[v] >= 9
            dl.add_rect_filled((x0, y0), (x1, y1), col(1, 1, 1, 0.3 if full else 0.85), 8)
            big_text(dl, (x0 + self.key * (0.3 if v else 0.12), y0 + self.key * 0.16), col(0.1, 0.1, 0.15),
                     str(v) if v else "del", self.key * (0.66 if v else 0.42))

    def toolbar(self):
        if imgui.button("Hint"):
            self.hint()
        imgui.same_line()
        if self.app.room is not None:
            return self.app.again()
        for name in LEVELS:
            if imgui.button(name.capitalize()):
                self.app.table = Sudoku(self.app, self.seed + 1, name)
            imgui.same_line()
        imgui.new_line()


# --------------------------------------------------------------------------- jigsaw

SIZES = {"12 pieces": (4, 3), "20 pieces": (5, 4), "35 pieces": (7, 5)}


class Jigsaw(Shared):
    name = "jigsaw"

    def __init__(self, app, seed, cols=5, rows=4):
        self.app, self.seed = app, seed
        self.pic = Z.picture(480, 320, seed)
        self.j = Z.jigsaw(self.pic, cols, rows, seed)
        self.texs = [Tex(p["image"]) for p in self.j.pieces]
        self.guide = Tex(self.pic)
        self.pos = None                   # screen top-left per piece (scaled image), set on first layout
        self.placed = [False] * len(self.j.pieces)
        self.order = list(range(len(self.j.pieces)))
        self.drag = None
        self.done = False
        self.peek = 0.0

    def status(self):
        return f"{sum(self.placed)} of {len(self.placed)} pieces in place"

    def layout(self, f):
        top = self.app.top
        W, H = f.width, f.height
        ih, iw = self.pic.shape[:2]
        wide = W > H
        if wide:
            self.s = min(W * 0.55 / iw, (H - top - 30) / ih)
            self.fx, self.fy = W - iw * self.s - 20, top + (H - top - ih * self.s) / 2
            tray = (10, top + 10, self.fx - 20, H - 10)
        else:
            self.s = min((W - 30) / iw, (H - top) * 0.45 / ih)
            self.fx, self.fy = (W - iw * self.s) / 2, top + 15
            tray = (10, self.fy + ih * self.s + 20, W - 10, H - 10)
        if self.pos is None:
            pw = self.j.pieces[0]["image"].shape[1] * self.s
            ph = self.j.pieces[0]["image"].shape[0] * self.s
            spots = self.j.scatter(max(1.0, tray[2] - tray[0] - pw), max(1.0, tray[3] - tray[1] - ph), 1)
            self.pos = [[tray[0] + x, tray[1] + y] for x, y in spots]
            for xy in self.pos:
                xy[0] = min(xy[0], tray[2] - pw)
                xy[1] = min(xy[1], tray[3] - ph)

    def home(self, i):
        p = self.j.pieces[i]
        return self.fx + p["x"] * self.s, self.fy + p["y"] * self.s

    def piece_at(self, x, y):
        for i in reversed(self.order):
            if self.placed[i]:
                continue
            img = self.j.pieces[i]["image"]
            px, py = (x - self.pos[i][0]) / self.s, (y - self.pos[i][1]) / self.s
            if 0 <= px < img.shape[1] and 0 <= py < img.shape[0] and img[int(py), int(px), 3] > 40:
                return i
        return None

    def press(self, x, y):
        i = self.piece_at(x, y)
        if i is None:
            return
        self.order.remove(i)
        self.order.append(i)
        self.drag = (i, x - self.pos[i][0], y - self.pos[i][1])
        sound("pickup", 0.2, 1.3)

    def move_to(self, x, y):
        if self.drag:
            i, dx, dy = self.drag
            self.pos[i] = [x - dx, y - dy]

    def release(self, x, y, moved):
        if not self.drag:
            return
        i = self.drag[0]
        self.drag = None
        self.drop(i)

    def drop(self, i):
        hx, hy = self.home(i)
        if math.hypot(self.pos[i][0] - hx, self.pos[i][1] - hy) <= 16 * max(1.0, pad.scale):
            self.pos[i] = [hx, hy]
            rumble.play("tick")
            self.act(["home", i])
        else:
            sound("card_slide", 0.25, 1.4)

    def apply(self, do, who):
        if not (isinstance(do, list) and do[:1] == ["home"] and ints(do[1:], len(self.placed))) or self.placed[do[1]]:
            return False
        i = do[1]
        if self.drag and self.drag[0] == i:                     # (somebody else was quicker)
            self.drag = None
        self.placed[i] = True
        self.order.remove(i)
        self.order.insert(0, i)
        sound("piece_tap", 0.6)
        if all(self.placed):
            self.done = True
            self.app.say("Complete!")
            win("jigsaw")
            sound("level_up", 0.7)
            self.app.finished()
        return True

    def story(self):
        return [i for i, home in enumerate(self.placed) if home]

    def replay(self, story):
        for i in story:
            self.apply(["home", i], None)

    def update(self, dt):
        self.peek = max(0.0, self.peek - dt)

    def draw(self, dl, f, dt):
        self.layout(f)
        ih, iw = self.pic.shape[:2]
        x0, y0 = self.fx, self.fy
        x1, y1 = x0 + iw * self.s, y0 + ih * self.s
        dl.add_rect_filled((x0 - 8, y0 - 8), (x1 + 8, y1 + 8), col(0.35, 0.22, 0.12), 6)
        dl.add_rect_filled((x0, y0), (x1, y1), col(0.12, 0.1, 0.08))
        a = 0.85 if self.peek > 0 else 0.18
        self.guide.draw(dl, (x0, y0), (x1, y1), tint=col(1, 1, 1, a))
        dl.push_clip_rect((x0, y0), (x1, y1), True)
        for i in self.order:
            if self.placed[i]:
                self.pos[i] = list(self.home(i))
                self.draw_piece(dl, i)
        dl.pop_clip_rect()
        for i in self.order:
            if not self.placed[i]:
                self.draw_piece(dl, i, shadow=True)

    def draw_piece(self, dl, i, shadow=False):
        img = self.j.pieces[i]["image"]
        x, y = self.pos[i]
        w, h = img.shape[1] * self.s, img.shape[0] * self.s
        if shadow:
            self.texs[i].draw(dl, (x + 3, y + 4), (x + w + 3, y + h + 4), tint=col(0, 0, 0, 0.35))
        self.texs[i].draw(dl, (x, y), (x + w, y + h))

    def toolbar(self):
        if imgui.button("Peek"):
            self.peek = 1.5
        imgui.same_line()
        if self.app.room is not None:
            return self.app.again()
        for label, (c, r) in SIZES.items():
            if imgui.button(label):
                self.app.table = Jigsaw(self.app, self.seed + 1, c, r)
            imgui.same_line()
        imgui.new_line()


# --------------------------------------------------------------------------- board games for two

FRIEND = "friend"


class Board(Shared):
    """A board game for two: against the computer (foe is a skill), a friend here (FRIEND), or in a room."""
    name = rules = None
    SKILL = {"easy": (1, 0.35), "steady": (3, 0.05), "sharp": (5, 0.0)}    # moves it looks ahead, how often it slips
    NAMES = ("Light", "Dark")
    ROWS = COLS = 8

    def __init__(self, app, seed, foe="steady"):
        self.app, self.seed, self.foe = app, seed, foe
        self.g = self.rules()
        self.sel, self.last = None, None
        self.wait, self.asked = 0.0, -1
        self.done = False
        self.t = 9.0                                            # since the last move
        app.msg_t = 0.0                                         # (whatever was said was of the last table)

    # -- whose move it is

    @property
    def side(self):
        """The side I play, as a number (0: I'm watching)."""
        if self.app.room is None:
            return self.g.turn if self.foe == FRIEND else 1
        return self.app.sides.index(self.app.room.me) + 1 if self.app.room.me in self.app.sides else 0

    @property
    def flip(self):
        """In a room, the second player sits on the far side of the board."""
        return self.app.room is not None and self.side == 2

    def mine(self):
        return not self.done and self.g.turn == self.side and self.asked != len(self.g.history)

    def who(self, side):
        if self.app.room is not None:
            p = self.app.room.people.get(self.app.sides[side - 1])
            return p.name if p else "Nobody"
        return self.NAMES[side - 1] if self.foe == FRIEND else ("You", "Computer")[side - 1]

    def count(self, side):
        """What a side has on the board, or None if it doesn't matter."""
        return None

    def status(self):
        n = [self.count(k) for k in (1, 2)]
        score = "   ".join(self.who(k) + (f" {n[k - 1]}" if n[0] is not None else "") for k in (1, 2))
        if self.done:
            return score
        turn = "your move" if self.app.room is None and self.foe != FRIEND and self.g.turn == 1 or \
            self.app.room is not None and self.g.turn == self.side else \
            "thinking..." if self.app.room is None and self.foe != FRIEND else f"{self.who(self.g.turn)}'s move"
        return f"{score}   {turn}"

    # -- where things are

    def layout(self, f):
        top = self.app.top
        self.sq = min((f.width - 30) / self.COLS, (f.height - top - 30) / self.ROWS)
        self.size, self.high = self.sq * self.COLS, self.sq * self.ROWS
        self.bx, self.by = (f.width - self.size) / 2, top + (f.height - top - self.high) / 2

    def square_at(self, x, y):
        c, r = int((x - self.bx) // self.sq), int((y - self.by) // self.sq)
        if not (0 <= r < self.ROWS and 0 <= c < self.COLS):
            return None
        return (self.ROWS - 1 - r, self.COLS - 1 - c) if self.flip else (r, c)

    def corner(self, r, c):
        """A square's top left on the screen."""
        if self.flip:
            r, c = self.ROWS - 1 - r, self.COLS - 1 - c
        return self.bx + c * self.sq, self.by + r * self.sq

    def press(self, x, y):
        pass

    def move_to(self, x, y):
        pass

    def release(self, x, y, moved):
        s = self.square_at(x, y)
        if s is not None and self.mine():
            self.choose(s)

    def choose(self, s):
        raise NotImplementedError

    # -- moves

    def play(self, m):
        """Our move: straight away here, by way of the host in a room."""
        self.sel = None
        if self.app.room is not None and not self.app.room.hosting:
            self.asked = len(self.g.history)                    # (one answer to one position)
        self.act({"move": m, "n": len(self.g.history)})

    def apply(self, do, who):
        g = self.g
        if self.done or not isinstance(do, dict) or type(do.get("n")) is not int or do["n"] != len(g.history):
            return False
        if self.app.room is not None and who is not None and who != self.app.sides[g.turn - 1]:
            return False                                        # (it isn't their turn, or they're only watching)
        m = next((q for q in g.moves() if fixed(q) == fixed(do.get("move"))), "no")
        if m == "no":
            return False
        by, out = g.turn, g.play(m)
        self.last, self.sel, self.t, self.wait = m, None, 0.0, 0.7
        self.noise(m, out)
        if m is None:
            self.app.say(f"{self.who(by)}: no move, and a pass")
        self.check()
        return True

    def noise(self, m, out):
        sound("piece_tap", 0.6, 1.0 if self.g.turn == 2 else 0.9)

    def story(self):
        return [q[0] if isinstance(q, tuple) and self.name != "four" else q[1] for q in self.g.history]

    def replay(self, story):
        for n, m in enumerate(story):
            self.apply({"move": m, "n": n}, None)
        self.t = 9.0

    def check(self):
        w = self.g.winner()
        if w is None:
            return
        self.done = True
        two = self.app.room is not None or self.foe == FRIEND
        ours = w == self.side if self.app.room is not None else w == 1 or two
        if w == 0:
            self.app.say("A draw")
        elif self.app.room is not None and ours or not two and w == 1:
            self.app.say("You win!")
        else:
            self.app.say(f"{self.who(w)} wins" if two else "The computer wins")
        if w == 1 and not two:
            win(self.name)
        sound("level_up" if w and ours else "fail", 0.7)
        self.app.finished()

    def update(self, dt):
        self.t += dt
        if self.done:
            return
        self.wait -= dt
        if self.wait > 0:
            return
        stuck = self.g.moves() == [None]
        if self.app.room is None and self.foe != FRIEND and self.g.turn == 2:
            depth, blunder = self.SKILL[self.foe]
            self.play(None if stuck else
                      B.best(self.g, depth, seed=len(self.g.history) + self.seed, blunder=blunder))
        elif stuck and self.mine():
            self.play(None)

    # -- on the screen

    def disc(self, dl, x, y, k, light, edge=None, size=0.4):
        """A piece with its middle at (x, y)."""
        body = col(0.93, 0.87, 0.72) if light else col(0.45, 0.12, 0.1)
        edge = edge or (col(0.6, 0.5, 0.35) if light else col(0.25, 0.05, 0.04))
        dl.add_circle_filled((x + 2, y + 4), k * size, col(0, 0, 0, 0.35))
        dl.add_circle_filled((x, y), k * size, edge)
        dl.add_circle_filled((x, y - 2), k * size * 0.9, body)
        dl.add_circle((x, y - 2), k * size * 0.6, edge, 0, 2)

    def toolbar(self):
        if self.app.room is not None:
            return self.app.again()
        for name in list(self.SKILL) + [FRIEND]:
            if imgui.button("Two of us" if name == FRIEND else name.capitalize()):
                self.app.table = type(self)(self.app, self.seed + 1, name)
            imgui.same_line()
        imgui.new_line()


class Draughts(Board):
    name, rules = "draughts", B.Draughts

    def count(self, side):
        return sum(1 for row in self.g.board for v in row if v and self.g.owner(v) == side)

    def choose(self, s):
        moves = self.g.moves()
        if self.sel:
            for m in moves:
                if tuple(m[0]) == self.sel and tuple(m[-1]) == s:
                    self.play(m)
                    return
        if any(tuple(m[0]) == s for m in moves):
            self.sel = s
            sound("pickup", 0.2, 1.4)
        elif self.g.owner(self.g.board[s[0]][s[1]]) == self.g.turn:
            self.app.say("That piece can't move" + (": you must capture" if any(len(m) > 2 or abs(m[0][0] -
                                                                              m[1][0]) == 2 for m in moves) else ""))
            sound("fail", 0.2, 1.5)

    def noise(self, m, taken):
        sound("piece_tap", 0.6, 1.0 if not taken else 0.8)
        if taken:
            sound("chips", 0.3)

    def draw(self, dl, f, dt):
        self.layout(f)
        bx, by, sq = self.bx, self.by, self.sq
        dl.add_rect_filled((bx - 10, by - 10), (bx + self.size + 10, by + self.size + 10), col(0.3, 0.18, 0.1), 6)
        moves = self.g.moves() if self.mine() else []
        targets = {tuple(m[-1]) for m in moves if self.sel and tuple(m[0]) == self.sel}
        movers = {tuple(m[0]) for m in moves}
        lastset = {tuple(p) for p in self.last} if self.last else set()
        for r in range(8):
            for c in range(8):
                x, y = self.corner(r, c)
                dark = (r + c) % 2 == 1
                dl.add_rect_filled((x, y), (x + sq, y + sq), col(0.25, 0.45, 0.28) if dark else col(0.92, 0.88, 0.76))
                if (r, c) in lastset:
                    dl.add_rect_filled((x, y), (x + sq, y + sq), col(1, 0.9, 0.3, 0.25))
                if (r, c) in targets:
                    dl.add_circle_filled((x + sq / 2, y + sq / 2), sq * 0.15, col(1, 1, 1, 0.6))
                v = self.g.board[r][c]
                if not v:
                    continue
                cx, cy = x + sq / 2, y + sq / 2
                self.disc(dl, cx, cy, sq, v in (1, 3))
                if v > 2:
                    dl.add_circle_filled((cx, cy - 2), sq * 0.13, col(0.95, 0.78, 0.25))
                if (r, c) == self.sel:
                    dl.add_circle((cx, cy - 2), sq * 0.44, col(1, 1, 0.4), 0, 3)
                elif (r, c) in movers and not self.sel:
                    dl.add_circle((cx, cy - 2), sq * 0.43, col(1, 1, 1, 0.35), 0, 2)


class Reversi(Board):
    name, rules = "reversi", B.Reversi
    SKILL = {"easy": (1, 0.4), "steady": (2, 0.08), "sharp": (3, 0.0)}

    def count(self, side):
        return self.g.count(side)

    def choose(self, s):
        if s in self.g.moves():
            self.play(s)
        elif not self.g.board[s[0]][s[1]]:
            self.app.say("That turns nothing over")
            sound("fail", 0.2, 1.5)

    def noise(self, m, turned):
        for k in range(min(4, len(turned) + 1)):
            sound("card_flip" if k else "piece_tap", 0.5, 1.0 + 0.12 * k)

    def draw(self, dl, f, dt):
        self.layout(f)
        bx, by, sq = self.bx, self.by, self.sq
        dl.add_rect_filled((bx - 10, by - 10), (bx + self.size + 10, by + self.size + 10), col(0.3, 0.18, 0.1), 6)
        dl.add_rect_filled((bx, by), (bx + self.size, by + self.size), col(0.14, 0.42, 0.26))
        for i in range(9):
            dl.add_line((bx + i * sq, by), (bx + i * sq, by + self.size), col(0.05, 0.2, 0.12), 2)
            dl.add_line((bx, by + i * sq), (bx + self.size, by + i * sq), col(0.05, 0.2, 0.12), 2)
        turned = set(self.g.history[-1][1]) if self.g.history else set()
        may = self.g.moves() if self.mine() else []
        for r in range(8):
            for c in range(8):
                x, y = self.corner(r, c)
                x, y, v = x + sq / 2, y + sq / 2, self.g.board[r][c]
                if (r, c) in may:
                    dl.add_circle_filled((x, y), sq * 0.1, col(1, 1, 1, 0.35))
                if not v:
                    continue
                k = min(1.0, self.t / 0.35) if (r, c) in turned else 1.0
                if k < 1.0:                                     # turning over: thin, then the other colour
                    wide = max(0.06, abs(math.cos(math.pi * k)))
                    light = (v == 1) == (k > 0.5)
                    dl.add_rect_filled((x - sq * 0.38 * wide, y - sq * 0.38), (x + sq * 0.38 * wide, y + sq * 0.38),
                                       col(0.93, 0.87, 0.72) if light else col(0.45, 0.12, 0.1), sq * 0.38 * wide)
                else:
                    self.disc(dl, x, y, sq, v == 1)
                if (r, c) == self.last:
                    dl.add_circle_filled((x, y - 2), sq * 0.07, col(1, 0.85, 0.3))


class Four(Board):
    name, rules = "four", B.FourRow
    SKILL = {"easy": (2, 0.3), "steady": (4, 0.05), "sharp": (5, 0.0)}
    ROWS, COLS = 6, 7
    flip = False                                                # (it stands up: both see it the same way round)

    def choose(self, s):
        if s[1] in self.g.moves():
            self.play(s[1])
        else:
            self.app.say("That column is full")
            sound("fail", 0.2, 1.5)

    def draw(self, dl, f, dt):
        self.layout(f)
        bx, by, sq = self.bx, self.by, self.sq
        dl.add_rect_filled((bx - 10, by - 10), (bx + self.size + 10, by + self.high + 10), col(0.2, 0.24, 0.42), 10)
        line = set(self.g.winning()) if self.done else set()
        last = self.g.last
        for r in range(6):
            for c in range(7):
                x, y = self.corner(r, c)
                x, y = x + sq / 2, y + sq / 2
                dl.add_circle_filled((x, y), sq * 0.42, col(0.07, 0.09, 0.17))
                v = self.g.board[r][c]
                if v and (r, c) != last:
                    self.disc(dl, x, y, sq, v == 1)
                if (r, c) in line:
                    dl.add_circle((x, y), sq * 0.44, col(1, 0.9, 0.3), 0, 4)
        if last:                                                # the last one falls to its place
            x, y = self.corner(*last)
            y = min(y, by - sq + 0.5 * 5200 * (sq / 80) * self.t ** 2)
            dl.push_clip_rect((bx - 10, by - 10), (bx + self.size + 10, by + self.high + 10), True)
            self.disc(dl, x + sq / 2, y + sq / 2, sq, self.g.board[last[0]][last[1]] == 1)
            dl.pop_clip_rect()


# --------------------------------------------------------------------------- the parlour

MAKERS = {"patience": Patience, "gems": Gems, "sudoku": Sudoku, "jigsaw": Jigsaw, "draughts": Draughts,
          "reversi": Reversi, "four": Four}


class Parlour:
    def __init__(self):
        self.state = "menu"
        self.seed = random.randrange(1000)
        self.table = None
        self.loader = None
        self.want = None
        self.deck = self.gems = None
        self.msg, self.msg_t = "", 0.0
        self.three = False
        self.t = 0.0
        self.top = 60
        self.fingers = {}
        self.lobby = net.Lobby(GAME, "Lamplight Parlour", 4, self.house_rules)
        self.choice = {"table": "draughts", "level": "gentle", "size": "20 pieces"}
        self.sides, self.game_no = [0, 1], 0                    # in a room: who plays, and which game this is
        self.dealt = None                                       # what the host said to lay
        pad.on_touch(down=self.finger_down, move=self.finger_move, up=self.finger_up, name="table")

    def build(self):
        yield 0.0, "Drawing the cards (the court cards sit for portraits, the first time)"
        img, info = _cached(("parlour-deck", CARD_W, 2), lambda: K.deck_sheet(CARD_W, "classic", True, back_seed=7))
        self.deck = Tex(img)
        self.deck.info = info
        yield 0.7, "Cutting the gems"
        gems = Z.gem_images(GEM, 6)
        self.gems = Tex(np.concatenate(gems, 1))
        yield 0.85, "Tuning the sounds"
        for name in SOUNDS:
            procgen.sound(name)
        yield 1.0, "Ready"
        return True

    def ready(self):
        """Whether the art is there (if not, it's on its way)."""
        if self.deck is None:
            self.loader = procgen.Loader(self.build(), "Setting up the parlour")
            self.state = "loading"
        return self.deck is not None

    def start(self, which):
        """Opens a table (loading the art the first time)."""
        self.want = which
        if not self.ready():
            return
        self.seed += 1
        self.table = MAKERS[which](self, self.seed, *((self.three,) if which == "patience" else ()))
        self.state = "play"

    def say(self, text):
        self.msg, self.msg_t = text, 2.5

    # in a room with friends
    @property
    def room(self):
        return self.lobby.room

    def house_rules(self, room):
        """What the lobby's host chooses."""
        if not room.hosting:
            return
        k = self.choice
        _, i = imgui.combo("game", TOGETHER.index(k["table"]), [TITLES[t] for t in TOGETHER])
        k["table"] = TOGETHER[i]
        for table, what, names in (("sudoku", "level", list(LEVELS)), ("jigsaw", "size", list(SIZES))):
            if k["table"] == table:
                _, i = imgui.combo(what, names.index(k[what]), names)
                k[what] = names[i]
        if k["table"] in BOARDS and len(room.people) > 2:
            imgui.text_wrapped("Two play, the others watch. The places change each game.")

    def lay(self):
        """The host lays a table for everybody."""
        self.game_no += 1
        here = [p.id for p in self.room.people.values() if not p.away] or [0]
        n = self.game_no - 1
        sides = [here[n % len(here)], here[(n + 1) % len(here)]]
        k = self.choice
        self.room.lock(False)
        msg = {"table": k["table"], "seed": random.randrange(1, 100000), "no": self.game_no, "sides": sides,
               "with": k["level"] if k["table"] == "sudoku" else k["size"] if k["table"] == "jigsaw" else FRIEND}
        self.room.send(msg)
        self.sit(msg)

    def sit(self, msg):
        """Takes a place at the table the host has laid."""
        self.dealt = msg
        if not self.ready():
            self.want = None
            return
        table, extra = msg["table"], msg["with"]
        self.sides, self.game_no = list(msg["sides"]), msg["no"]
        made = {"sudoku": (extra,), "jigsaw": SIZES.get(extra, (5, 4))}.get(table, (FRIEND,))
        self.table = MAKERS[table](self, msg["seed"], *made)
        self.table.replay(msg.get("story") or [])
        self.state = "play"

    def tell(self, do):
        """What was done at this table, to the others (a guest: to the host)."""
        self.room.send({"do": do, "no": self.game_no}, to=None if self.room.hosting else 0)

    def finished(self):
        if self.room is not None and len(self.room.people) > 1:
            CUPS.unlock("company")

    def again(self):
        """The buttons of a table in a room."""
        if self.room.hosting:
            if imgui.button("Another game"):
                self.lay()
        else:
            imgui.text_disabled("The host lays the next table.")

    def listen(self):
        """What the others say."""
        room = self.room
        if room is None:
            return
        for what, who, msg in room.events():
            name = room.people[who].name if who in room.people else "Somebody"
            if what == "msg":
                try:
                    self.heard(who, msg)
                except (KeyError, TypeError, ValueError, IndexError, AttributeError):
                    pass                                        # (nonsense: nothing we have to believe)
            elif what in ("came", "back") and room.hosting:
                self.say(f"{name} is {'here' if what == 'came' else 'back'}")
                if self.state == "play" and self.dealt:
                    room.send(dict(self.dealt, story=json.loads(json.dumps(self.table.story()))), to=who)
            elif what == "away":
                self.say("The connection dropped. Trying again..." if who == room.me else f"{name} has dropped out")
            elif what == "left":
                self.say("Somebody has left")
                if self.state == "play" and self.table.name in BOARDS and who in self.sides:
                    self.table.done = True
            elif what == "closed" and self.state != "menu":
                self.state = "lobby"                            # (it shows why)

    def heard(self, who, msg):
        if who == 0 and "table" in msg:
            if msg["table"] in TOGETHER and type(msg["seed"]) is int and type(msg["no"]) is int \
                    and len(msg["sides"]) == 2:
                self.sit(msg)
        elif who == 0 and "lobby" in msg:
            self.state = "lobby"
        elif self.state == "play" and "look" in msg and self.table.name == "sudoku":
            self.table.look(who, msg["look"])
        elif self.state == "play" and "do" in msg and msg["no"] == self.game_no:
            self.table.told(who, msg["do"])

    def leave_table(self):
        """Back to the tables; a host takes everybody along to the lobby."""
        if self.room is None:
            self.state = "menu"
        elif self.room.hosting:
            self.room.send({"lobby": True})
            self.state = "lobby"
        else:
            self.lobby.leave()
            self.state = "menu"

    # touch and mouse
    def finger_down(self, f):
        self.fingers[f.id] = f
        if self.state == "play" and self.table and not imgui.get_io().want_capture_mouse and len(self.fingers) == 1:
            self.held = self.table
            self.table.press(f.x, f.y)

    held = None                                                 # the table a finger came down on

    def finger_move(self, f):
        if self.state == "play" and self.table is self.held and self.table and len(self.fingers) == 1:
            self.table.move_to(f.x, f.y)

    def finger_up(self, f):
        self.fingers.pop(f.id, None)
        if self.state == "play" and self.table and self.table is self.held \
                and not imgui.get_io().want_capture_mouse:
            self.table.release(f.x, f.y, math.hypot(f.dx, f.dy) > 10 * max(1.0, pad.scale))

    def tap(self, x, y):
        """A press and release in one place (for tests and keys)."""
        self.table.press(x, y)
        self.table.release(x, y, False)

    def drag(self, x0, y0, x1, y1):
        self.table.press(x0, y0)
        self.table.move_to(x1, y1)
        self.table.release(x1, y1, True)

    # windows
    def menu(self, f):
        k = max(1.0, pad.scale)
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(f.width - 20, 520 * k), 0))
        imgui.begin("Lamplight Parlour", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)
        imgui.text_wrapped("Seven table games. The cards, gems, puzzles and pictures are all generated: no two "
                           "deals or pictures alike.")
        imgui.separator()
        for name in TABLES:
            if imgui.button(TITLES[name], (160 * k, 40 * k)):
                self.start(name)
            imgui.same_line()
            imgui.text_wrapped(BLURB[name])
        if imgui.button("Play with friends", (-1, 40 * k)):
            self.state = "lobby"
        imgui.separator()
        _, self.three = imgui.checkbox("patience: turn three cards at a time", self.three)
        _, self.seed = imgui.input_int("seed", self.seed)
        rumble.option()
        CUPS.menu()
        imgui.end()

    def toolbar(self, f):
        k = max(1.0, pad.scale)
        imgui.set_next_window_pos((0, 0), imgui.Cond_.always)
        imgui.set_next_window_size((f.width, 0))
        imgui.begin("##bar", None, imgui.WindowFlags_.no_title_bar | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_scrollbar)
        if imgui.button("< Tables" if self.room is None else "< Lobby" if self.room.hosting else "< Leave"):
            self.leave_table()
        imgui.same_line()
        imgui.text(f"{TITLES[self.table.name]}   {self.table.status()}")
        self.table.toolbar()
        self.top = imgui.get_window_height() + 4 * k
        imgui.end()

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.t += dt
        pads.playing = self.state == "play"
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.06, 0.12, 0.08, 1), "Setting up the parlour")
                tapped.clear()
                return
            self.state = "menu"
            if self.want is None:
                self.sit(self.dealt)
            else:
                self.start(self.want)
        self.listen()
        if self.room is None and self.state != "lobby" and friends.wanted(self.lobby, self.state == "play"):
            self.state = "lobby"                                # (a friend from the hub is waiting there)
        scene.clear(FELT)
        ui.new_frame(f)
        dl = imgui.get_background_draw_list()
        if self.state == "play":
            self.table.update(dt)
            self.toolbar(f)
            self.table.draw(dl, f, dt)
            if "escape" in tapped:
                self.leave_table()
            if self.msg_t > 0:
                self.msg_t -= dt
                k = max(1.0, pad.scale)
                w = len(self.msg) * 11 * k
                fg = imgui.get_foreground_draw_list()
                fg.add_rect_filled((f.width / 2 - w / 2 - 12, f.height - 64 * k), (f.width / 2 + w / 2 + 12,
                                   f.height - 24 * k), col(0, 0, 0, 0.6 * min(1.0, self.msg_t)), 8)
                big_text(fg, (f.width / 2 - w / 2, f.height - 58 * k), col(1, 1, 1, min(1.0, self.msg_t)),
                         self.msg, 24 * k)
        elif self.state == "lobby":
            got = self.lobby.draw(f)
            if got == "start":
                self.lay()
            elif got == "back":
                self.state = "menu"
        else:
            self.menu(f)
        ui.render()
        tapped.clear()


game = Parlour()
gl.run(view, game.draw)
