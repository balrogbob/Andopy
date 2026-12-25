"""Plays a project of card and board games (mode "table"): its tables in turn, each worth up to three stars.

    from andopy_gui.maker import table_play
    game = table_play.Tables(project, view, ui)
    gl.run(view, game.frame)

Touch or mouse: tap a piece and then where it goes, or drag it there; drag cards, or tap one to send it where it can
go; in a duel drag a card from your hand on to the table (or on to what it's aimed at), and a creature on to what it
attacks. Hold a card to read it. Keys: Space throws the dice, turns a card or ends the turn, U takes a move back, H
gives a hint, Esc opens the menu.

Scripts may have these hooks, called with this Tables (game.table is the table being played, game.table.g its rules:
a tablegames.BoardGame or TrackGame, a patience.Patience or a cardduel.Duel): on_start(game), on_table(game, table),
on_turn(game, player), on_move(game, player, move), on_take(game, player, piece), on_roll(game, player, total),
on_space(game, player, space), on_card(game, player, card), on_effect(game, name, card, player, target) for a card's
"script" effects, on_die(game, player, card), on_home(game, count), on_table_won(game, stars), on_lost(game),
on_update(game, dt), on_won(game) once every table is won, and on_save(game) and on_load(game, data). game.say(text)
puts up a line, game.flags is a dict of the script's own that's saved.
"""

import json
import math
import random
import threading

from andopy_gui import imgui, procgen, scene
from andopy_gui.jrpg2d import _cached
from andopy_gui.maker import stages, table, together
from procibattle import cardduel as D
from procibattle import patience as P
from procibattle import tablegames as T

SOUNDS = {"board": ("piece_tap", "match_chime", "shield_block"), "track": ("piece_tap", "dice_roll", "pickup", "hurt"),
          "patience": ("card_flip", "card_slide", "shuffle", "match_chime"),
          "duel": ("card_flip", "card_slide", "shuffle", "blunt_hit", "death_cry", "spell_cast", "pickup")}
WHITE = 0xFFFFFFFF
CLOTH = {"wood": (0.20, 0.13, 0.09), "marble": (0.16, 0.18, 0.22), "slate": (0.13, 0.15, 0.18),
         "felt": (0.08, 0.24, 0.15), "sand": (0.33, 0.25, 0.17)}
HOLD = 0.45                                     # seconds a finger rests on a card before it's shown large


def _col(r, g, b, a=1.0):
    return imgui.color_u32(r, g, b, a)


class Tex:
    """An image as a texture, made when it's first drawn; draw(dl, p0, p1, rect=(x, y, w, h) in its pixels)."""

    def __init__(self, img, smooth=True):
        self.img, self.smooth, self.tex = img, smooth, None
        self.h, self.w = img.shape[:2]

    def draw(self, dl, p0, p1, rect=None, tint=WHITE):
        if self.tex is None:
            self.tex = procgen.image_texture(self.img, smooth=self.smooth)
        x, y, w, h = rect or (0, 0, self.w, self.h)
        e = 0.5
        dl.add_image(self.tex.id, p0, p1, ((x + e) / self.w, 1 - (y + e) / self.h),
                     ((x + w - e) / self.w, 1 - (y + h - e) / self.h), tint)


def _text(dl, x, y, text, size, colour=WHITE, centre=True, shade=True):
    """A line of text of a size, centred on (x, y) or from it."""
    k = size / max(1.0, imgui.get_font_size())
    w, h = imgui.calc_text_size(str(text))
    if centre:
        x, y = x - w * k / 2, y - h * k / 2
    if shade:
        stages.big_text(dl, (x + max(1.0, size * 0.06), y + max(1.0, size * 0.06)), _col(0, 0, 0, 0.7), str(text), size)
    stages.big_text(dl, (x, y), colour, str(text), size)


class Table:
    """A table being played: the rules in g, and how they're shown and handled. fingers come in as press(x, y),
    drag(x, y) and release(x, y, tap); a kind of table has draw(dl, f) and step(dt) of its own."""

    player = 1                                  # the one at the screen
    hints = True

    def __init__(self, game, spec, made, state):
        self.game, self.spec, self.made = game, spec, made
        self.k = 1.0                            # the screen's scale
        self.undos, self.helped = 0, 0
        self.result = None                      # None, then (won, stars, words)
        self.t, self.wait = 0.0, 0.0
        self.friend = spec["rival"] == "friend" and spec["kind"] in ("board", "track")
        self.party, self.seats, self.asked = None, {}, None
        if game.together:                       # who sits where: {player: somebody's id, or None for the computer}
            self.party, self.hints, self.friend = game.party, False, False
            self.spec = spec = dict(spec, undo=False)
            self.seats = {p: who for p, who in enumerate(game.deal["seats"], 1)}
        self.area = (0, 0, 960, 540)
        self.finger = None                      # (x, y) while one is down
        self.start(state)
        if state is not None:
            self.undos, self.helped = int(state.get("undos", 0)), int(state.get("helped", 0))
        self.layout()

    def start(self, state):
        raise NotImplementedError

    def state(self):
        raise NotImplementedError

    def snapshot(self):
        return dict(self.state(), kind=self.spec["kind"], undos=self.undos, helped=self.helped)

    def note(self):
        """How it stands, for the top of the screen."""
        return ""

    # ---- with friends
    @property
    def seat(self):
        """The player I am, or 0 for somebody who's watching."""
        return next((p for p, who in self.seats.items() if who == self.party.me), 0)

    def runs(self, player):
        """Whether this program moves a player: mine, or (the host) the computer's."""
        who = self.seats.get(player)
        return who == self.party.me or who is None and self.party.hosting

    def ask(self, *cmd):
        """Asks for a move, once (and again if it's been lost on the way)."""
        if self.asked is None or self.asked[0] != cmd or self.t - self.asked[1] > 4.0:
            self.asked = cmd, self.t
            self.party.order(cmd)

    def follow(self):
        """Does the next thing that was ordered, if the table's ready for it."""
        got = self.party.take() if self.party is not None and self.result is None and self.settled() else None
        if got is not None:
            who, cmd = got
            try:
                self.obey(lambda p: self.seats[p] == who or self.seats[p] is None and who == 0, *cmd)
            except together.NONSENSE:
                pass

    def settled(self):
        """Whether what's been done has been seen."""
        return True

    def obey(self, may, what, *args):
        """Does what somebody has ordered, if they may: may(player) says whether they move for a player."""

    def beaten(self, w):
        """The end of a game with friends: w has won."""
        name = self.who(w)
        self.end(self.seat in (0, w), 3, "You win!" if name == "You" else f"{name} wins!")

    def who(self, player):
        if self.party is not None:
            who = self.seats.get(player)
            return self.party.name(who) if who is not None else "The computer"
        if self.friend:
            return f"Player {player}"
        return "You" if player == self.player else self.spec.get("foe") or "The computer"

    def end(self, won, stars, words):
        if self.result is None:
            self.result = (won, stars if won else 0, words)
            self.game.ended(won, stars)

    def press(self, x, y):
        pass

    def drag(self, x, y):
        pass

    def release(self, x, y, tap):
        pass

    def cancel(self):
        """The finger's touch was taken away."""

    def undo(self):
        pass

    def hint(self):
        pass

    def go(self):
        """Space: whatever comes next."""

    def buttons(self):
        """[(label, function, enabled), ...] for the row at the top."""
        return []

    def stopped(self):
        pass


# --------------------------------------------------------------------------- a board

class Board(Table):
    """A game on a board, against the computer (thinking off to the side) or a friend."""

    def start(self, state):
        self.rules, self.img, self.margin, self.art = (self.made[k] for k in ("rules", "board", "margin", "art"))
        self.g = T.BoardGame(self.rules) if state is None else T.BoardGame.from_dict(self.rules, state["game"])
        self.player = 1 if self.spec.get("first", True) or self.friend else 2
        if self.party is not None:
            self.player = self.seat or 1
        self.chosen, self.held, self.told = None, None, None
        self.past = [T.BoardGame(self.rules).to_dict()] if state is None else list(state["past"])
        self.going, self.fading, self.mind, self.check = [], [], None, False
        self.taken = {1: 0, 2: 0} if state is None else {int(k): v for k, v in state["taken"].items()}
        self.wait = 0.5

    def state(self):
        return {"game": self.g.to_dict(), "past": self.past[-60:], "taken": {str(k): v for k, v in self.taken.items()}}

    def mine(self):
        """Whether whoever is at the screen has the move."""
        if self.party is not None:
            return self.result is None and self.seats[self.g.turn] == self.party.me and self.asked is None
        return self.result is None and (self.friend or self.g.turn == self.player)

    def note(self):
        g = self.g
        if self.rules["rules"] == "place" and self.rules["flip"]:
            return f"{g.left(1)} dark, {g.left(2)} light"
        if self.rules["rules"] == "place":
            return f"{self.rules['line']} in a row wins"
        return f"{g.left(self.player)} left against {g.left(3 - self.player)}"

    # ---- the board on the screen
    def layout(self):
        x0, y0, x1, y1 = self.area
        r = self.rules
        cell = min((x1 - x0) / (r["cols"] + 0.7), (y1 - y0) / (r["rows"] + 0.7))
        self.cell = cell
        self.x0 = (x0 + x1 - cell * r["cols"]) / 2
        self.y0 = (y0 + y1 - cell * r["rows"]) / 2

    def middle(self, c):
        """The middle of a cell on the screen (from player 2's side of the board if that's the player's)."""
        x, y = c % self.g.cols, c // self.g.cols
        if self.player == 2 and self.rules["rules"] == "move":
            x, y = self.g.cols - 1 - x, self.g.rows - 1 - y
        return self.x0 + (x + 0.5) * self.cell, self.y0 + (y + 0.5) * self.cell

    def at(self, x, y):
        """The cell under a point, or None."""
        c, r = int((x - self.x0) // self.cell), int((y - self.y0) // self.cell)
        if not (0 <= c < self.g.cols and 0 <= r < self.g.rows):
            return None
        if self.player == 2 and self.rules["rules"] == "move":
            c, r = self.g.cols - 1 - c, self.g.rows - 1 - r
        return self.g.cell(c, r)

    # ---- handling
    def to(self, src):
        """{cell: the move there} for a piece, the longest where two end alike."""
        out = {}
        for m in self.g.moves():
            if m.src == src and (m.dst not in out or len(m.taken) > len(out[m.dst].taken)):
                out[m.dst] = m
        return out

    def press(self, x, y):
        self.held = None
        c = self.at(x, y)
        if not self.mine() or self.going or c is None:
            return
        if self.rules["rules"] == "move" and any(m.src == c for m in self.g.moves()):
            self.held = [c, x, y, self.chosen == c]
            if self.chosen != c:
                self.chosen = c
                self.game.play("piece_tap", 0.25, 1.3)

    def drag(self, x, y):
        if self.held is not None:
            self.held[1:3] = [x, y]

    def cancel(self):
        self.held = None

    def release(self, x, y, tap):
        held, self.held = self.held, None
        if not self.mine() or self.going:
            return
        c = self.at(x, y)
        if self.rules["rules"] == "place":
            if tap and c is not None:
                if self.rules["gravity"]:       # anywhere in the column will do
                    c = next((m.dst for m in self.g.moves() if m.dst % self.g.cols == c % self.g.cols), None)
                m = next((m for m in self.g.moves() if m.dst == c), None)
                if m is not None:
                    self.choose(m)
            return
        if self.chosen is None or c is None:
            return
        m = self.to(self.chosen).get(c)
        if m is not None:
            self.choose(m, dropped=(x, y) if held is not None and not tap else None)
        elif held is None or tap and held[3]:
            if not any(m.src == c for m in self.g.moves()) or held is not None:
                self.chosen = None
        if m is None and tap and held is None and c is not None and self.g.board[c]:
            self._why(c)

    def _why(self, c):
        """Why a piece that was tapped can't move, if the rules say so."""
        if self.g.piece(c)[0] != self.g.turn:
            return
        if self.rules["forced"] and self.g.moves() and self.g.moves()[0].taken:
            self.game.say("Taking is compulsory: another piece has something to take", 3.0)
        elif self.g.in_check():
            self.game.say("Check: that doesn't help", 2.0)

    @staticmethod
    def _plain(m):
        return json.loads(json.dumps([m.src, m.dst, list(m.taken), m.extra]))

    def choose(self, m, dropped=None):
        """The player's move (or the computer's): made at once, or with friends when all have heard of it."""
        if self.party is None:
            self.play(m, dropped)
            return
        self.chosen = None
        self.ask("move", len(self.past), self._plain(m))

    def settled(self):
        return not self.going

    def obey(self, may, what, *args):
        n, move = args
        if what == "move" and n == len(self.past) and may(self.g.turn):
            m = next((m for m in self.g.moves() if self._plain(m) == move), None)
            if m is not None:
                self.mind = self.asked = None
                self.play(m)

    def play(self, m, dropped=None):
        """Makes a move: the rules at once, and the pieces glide after."""
        g, me = self.g, self.g.turn
        self.past.append(g.to_dict())
        was = {c: g.board[c] for c in ([m.src] if m.src is not None else []) + list(m.taken)}
        before = list(g.board)
        g.play(m)
        done = g.last
        self.chosen = self.told = None
        if m.dst is not None:
            if self.rules["rules"] == "move":
                road = [m.src] + (list(m.extra[1:]) if m.extra and m.extra[0] == "path" else [m.dst])
                points = [self.middle(c) for c in road]
                if dropped is not None:
                    points = [dropped, self.middle(m.dst)]
                self._glide(m.dst, was[m.src], points)
                if m.extra and m.extra[0] == "castle":
                    self._glide(m.extra[2], g.board[m.extra[2]], [self.middle(m.extra[1]), self.middle(m.extra[2])])
                for k, c in enumerate(done.taken):
                    self.fading.append([c, before[c], -0.12 * (k + 1)])
            else:
                x, y = self.middle(m.dst)
                self._glide(m.dst, g.board[m.dst], [(x, self.y0 - self.cell), (x, y)] if self.rules["gravity"]
                            else [(x, y - self.cell * 0.5), (x, y)])
        self.game.play("piece_tap", 0.6, 1.0)
        name = self.piece_name(before[done.taken[0]]) if done.taken and self.rules["rules"] == "move" else ""
        if done.taken:
            self.game.rumble("strike" if me == self.player else "block")
            self.game.play("match_chime" if self.rules["rules"] == "place" else "shield_block", 0.35, 0.9)
        if self.rules["rules"] == "move":
            self.taken[me] += len(done.taken)
            for c in done.taken:
                name = self.piece_name(before[c])
                if me == self.player:
                    self.game.happened("kill", name)
                self.game.call("on_take", me, name)
        self.game.call("on_move", me, done)
        if m == T.PASS:
            self.game.say(f"{self.who(me)} can't go: the turn passes", 2.5)
        self.wait = 0.35
        self._after()

    def _after(self):
        g, w = self.g, self.g.winner()
        self.check = w is None and self.rules["rules"] == "move" and self.rules["check"] and g.in_check()
        if w is None:
            if self.check:
                self.game.say("Check!", 2.0)
            self.game.call("on_turn", g.turn)
            return
        if w == 0:
            self.end(True, 1, "A draw. Honours even.")
        elif self.party is not None:
            self.beaten(w)
        elif self.friend:
            self.end(True, 3, f"Player {w} wins!")
        elif w == self.player:
            clean = self.undos + self.helped
            self.end(True, 3 if not clean else 2 if clean <= 3 else 1, "You win!")
        else:
            self.end(False, 0, f"{self.who(w)} wins this one.")

    def _glide(self, cell, value, points):
        length = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
        self.going.append({"cell": cell, "value": value, "points": points, "t": 0.0,
                           "last": min(0.9, max(0.12, length / max(1.0, self.cell) * 0.09))})

    def piece_name(self, v):
        letter = self.g.t.letters[abs(v)]
        return self.rules["pieces"][letter].get("name", letter)

    def step(self, dt):
        self.t += dt
        for a in self.going:
            a["t"] += dt
        self.going = [a for a in self.going if a["t"] < a["last"]]
        for a in self.fading:
            a[2] += dt
        self.fading = [a for a in self.fading if a[2] < 0.35]
        self.follow()
        if self.result is not None or self.going:
            return
        if self.mine():
            if self.g.moves() == [T.PASS]:
                self.wait -= dt
                if self.wait <= 0:
                    self.choose(T.PASS)
            return
        if self.asked is not None and self.t - self.asked[1] > 5.0:
            self.asked = None                   # (lost on the way: choose again)
        if self.party is not None and (self.seats[self.g.turn] is not None or not self.party.hosting):
            return
        self.wait -= dt
        if self.mind is None:
            self.mind = Mind(self.g.copy(), self.spec["skill"], int(self.made["seed"]))
        if self.mind.done and self.wait <= 0:
            m = self.mind.move
            if self.party is None:
                self.mind = None
            if m is not None:
                self.choose(m)

    def undo(self):
        """Back to before the player's last move (a friend's: before the last move of all)."""
        if not self.spec["undo"] or self.result is not None:
            return
        k = len(self.past) - 1
        while k > 0 and not self.friend and self.past[k]["turn"] != self.player:
            k -= 1
        if k < 1:
            return
        self.g = T.BoardGame.from_dict(self.rules, self.past[k])
        del self.past[k:]
        self.mind, self.chosen, self.told, self.going, self.fading = None, None, None, [], []
        self.check = False
        self.undos += 1
        self.game.play("piece_tap", 0.4, 0.8)

    def hint(self):
        if self.mine() and not self.going:
            m = T.think(self.g, "sharp", int(self.made["seed"]), 0.6)
            if m is not None:
                self.told, self.chosen = m, m.src
                self.helped += 1

    def buttons(self):
        out = []
        if self.spec["undo"]:
            out.append(("Undo", self.undo, self.result is None and len(self.past) > 1))
        if self.hints and self.spec["undo"]:
            out.append(("Hint", self.hint, self.mine()))
        return out

    # ---- drawing
    def draw(self, dl, f):
        self.layout()
        r, s, g = self.rules, self.cell, self.g
        k = s / self.made["cell"]
        m = self.margin * k
        a, b = (self.x0 - m, self.y0 - m), (self.x0 + s * r["cols"] + m, self.y0 + s * r["rows"] + m)
        dl.add_rect_filled((a[0] + 5, a[1] + 7), (b[0] + 5, b[1] + 7), _col(0, 0, 0, 0.35), 6)
        if self.player == 2 and r["rules"] == "move":           # the board seen from the other side
            h, w = self.img.h, self.img.w
            self.img.draw(dl, a, b, (w, h, -w, -h))
        else:
            self.img.draw(dl, a, b)
        moves = g.moves() if self.mine() and not self.going else []
        last = g.last
        if last is not None and last.dst is not None:
            for c in (last.src, last.dst):
                if c is not None:
                    self._square(dl, c, _col(1, 0.9, 0.3, 0.22))
        if self.chosen is not None:
            self._square(dl, self.chosen, _col(0.4, 1, 0.5, 0.45))
        elif r["rules"] == "move" and r["forced"] and moves and moves[0].taken:
            for c in {m.src for m in moves}:
                self._square(dl, c, _col(0.4, 1, 0.5, 0.25))
        if self.check:
            me = 1 if g.turn == 1 else -1
            for c, v in enumerate(g.board):
                if v * me > 0 and g.t.royal[abs(v)]:
                    self._square(dl, c, _col(1, 0.2, 0.15, 0.5))
        going = {a["cell"] for a in self.going}
        order = sorted((c for c, v in enumerate(g.board) if v and c not in going), key=lambda c: self.middle(c)[1])
        for c in order:
            if self.held is not None and self.held[0] == c:
                continue
            self._piece(dl, g.board[c], *self.middle(c))
        targets = self.to(self.chosen) if self.chosen is not None and moves else {}
        if r["rules"] == "place" and moves and (r["flip"] or self.told is not None):
            targets = {m.dst: m for m in moves if m.dst is not None and (r["flip"] or m == self.told)}
        for c, m in targets.items():
            x, y = self.middle(c)
            strong = m == self.told
            if g.board[c]:
                dl.add_circle((x, y), s * 0.44, _col(1, 0.35, 0.25, 0.95), 0, max(2.0, s * 0.06))
            else:
                dl.add_circle_filled((x, y), s * (0.24 if strong else 0.13), _col(1, 0.85, 0.2, 0.9) if strong
                                     else _col(0.3, 0.9, 0.4, 0.7))
        for c, v, t in self.fading:
            self._piece(dl, v, *self.middle(c), fade=1.0 - max(0.0, t) / 0.35)
        for a in self.going:
            self._piece(dl, a["value"], *_along(a["points"], a["t"] / a["last"]),
                        lift=0.0 if r["rules"] == "place" else math.sin(min(1.0, a["t"] / a["last"]) * math.pi) * 0.12)
        if self.held is not None:
            self._piece(dl, g.board[self.held[0]], self.held[1], self.held[2], lift=0.15)
        won = g.line() if self.result is not None else ()
        if won:
            pulse = 0.6 + 0.4 * math.sin(self.t * 5)
            for c in won:
                dl.add_circle(self.middle(c), s * 0.45, _col(1, 0.85, 0.2, pulse), 0, max(3.0, s * 0.09))

    def _square(self, dl, c, colour):
        x, y = self.middle(c)
        h = self.cell / 2
        dl.add_rect_filled((x - h, y - h), (x + h, y + h), colour)

    def _piece(self, dl, v, x, y, fade=1.0, lift=0.0):
        s, player = self.cell, 1 if v > 0 else 2
        moving = self.rules["rules"] == "move"
        tex = self.art[(self.g.t.letters[abs(v)] if moving else "", player)]
        flat = tex.flat
        size = s * (0.86 if flat else 0.98)
        k = size / max(tex.w, tex.h)
        w, h = tex.w * k, tex.h * k
        foot = y + (h / 2 if flat else s * 0.42)
        if tex.badge is not None and fade > 0:              # whose it is, for a model that doesn't say
            dl.add_circle_filled((x, y + s * 0.02), s * 0.44, _col(*tex.badge, 0.85 * fade))
            dl.add_circle((x, y + s * 0.02), s * 0.44, _col(0, 0, 0, 0.5 * fade), 0, 1.5)
        else:
            dl.add_circle_filled((x + s * 0.04, foot - (h / 2 if flat else s * 0.08) + s * 0.05 + lift * s),
                                 s * (0.40 if flat else 0.24), _col(0, 0, 0, 0.28 * fade))
        foot -= lift * s
        tex.draw(dl, (x - w / 2, foot - h), (x + w / 2, foot), tint=_col(1, 1, 1, max(0.0, min(1.0, fade))))


def _along(points, u):
    """The point a way (0 to 1) along a line of points."""
    u = min(1.0, max(0.0, u))
    u = u * u * (3 - 2 * u)
    x = u * (len(points) - 1)
    i = min(int(x), len(points) - 2)
    a, b, q = points[i], points[i + 1], x - i
    return a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q


class Mind(threading.Thread):
    """The computer thinking about a move, off to the side: done, then move."""

    def __init__(self, g, skill, seed):
        super().__init__(daemon=True, name="maker-table")
        self.g, self.skill, self.seed, self.move, self.done = g, skill, seed, None, False
        self.start()

    def run(self):
        try:
            self.move = T.think(self.g, self.skill, self.seed)
        finally:
            self.done = True


# --------------------------------------------------------------------------- a track

SPACE_COLOURS = {"": (0.93, 0.88, 0.76), "on": (0.52, 0.78, 0.45), "back": (0.90, 0.52, 0.42), "to": (0.98, 0.76, 0.35),
                 "again": (0.45, 0.72, 0.92), "miss": (0.62, 0.60, 0.66), "start": (0.80, 0.30, 0.34),
                 "swap": (0.78, 0.56, 0.90), "safe": (0.70, 0.88, 0.86), "card": (0.96, 0.62, 0.78)}


def space_label(s, words=False):
    """What's written on a space."""
    do, n = s.get("do") or "", s.get("n", 0)
    if words:
        if s.get("text"):
            return s["text"]
        if do in ("on", "back"):
            return f"{T.SPACES[do][0]} {n}"
        return f"To space {n + 1}" if do == "to" else T.SPACES[do][0] if do else ""
    return {"on": f"+{n}", "back": f"-{n}", "to": f"> {n + 1}", "again": "again", "miss": "miss", "start": "start",
            "swap": "swap", "safe": "safe", "card": "card"}.get(do, "")


def draw_track(dl, rules, middle, s, look, chosen=None):
    """A track's spaces: middle(k) is the middle of space k on the screen, s a cell's size. For play and the editor."""
    n = len(rules["path"])
    light, dark, frame, line = (tuple(v / 255 for v in c) for c in table.LOOK_COLOURS[look])
    for k in range(n - 1):
        a, b = middle(k), middle(k + 1)
        dl.add_line(a, b, _col(*frame), s * 0.34)
    for k in range(n):
        x, y = middle(k)
        sp = rules["spaces"].get(str(k)) or {}
        c = SPACE_COLOURS[sp.get("do") or ""]
        if k in (0, n - 1):
            c = (0.98, 0.85, 0.35)
        h = s * 0.44
        dl.add_rect_filled((x - h + 2, y - h + 3), (x + h + 2, y + h + 3), _col(0, 0, 0, 0.35), s * 0.12)
        dl.add_rect_filled((x - h, y - h), (x + h, y + h), _col(*c), s * 0.12)
        dl.add_rect((x - h, y - h), (x + h, y + h), _col(1, 1, 1) if k == chosen else _col(*line), s * 0.12,
                    thickness=4.0 if k == chosen else 1.5)
        text = "START" if k == 0 else "HOME" if k == n - 1 else space_label(sp)
        if text:
            _text(dl, x, y + s * 0.27, text, max(9.0, s * 0.19), _col(0.12, 0.09, 0.07), shade=False)
        if k:
            stages.big_text(dl, (x - h + s * 0.06, y - h + s * 0.03), _col(0.2, 0.16, 0.12, 0.75), str(k + 1),
                            max(8.0, s * 0.16))
    for k, sp in rules["spaces"].items():                    # an arrow to wherever a space sends you
        if sp.get("do") == "to" and 0 <= int(sp.get("n", 0)) < n and int(k) < n:
            a, b = middle(int(k)), middle(int(sp["n"]))
            d = math.dist(a, b) or 1.0
            ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
            a, b = (a[0] + ux * s * 0.3, a[1] + uy * s * 0.3), (b[0] - ux * s * 0.25, b[1] - uy * s * 0.25)
            up = int(sp["n"]) > int(k)
            c = _col(0.25, 0.6, 0.25, 0.75) if up else _col(0.75, 0.22, 0.2, 0.75)
            dl.add_line(a, b, c, max(3.0, s * 0.08))
            r = s * 0.16
            dl.add_triangle_filled((b[0] + ux * r, b[1] + uy * r), (b[0] - uy * r, b[1] + ux * r),
                                   (b[0] + uy * r, b[1] - ux * r), c)


PIPS = {1: [(0, 0)], 2: [(-1, -1), (1, 1)], 3: [(-1, -1), (0, 0), (1, 1)], 4: [(-1, -1), (1, -1), (-1, 1), (1, 1)],
        5: [(-1, -1), (1, -1), (0, 0), (-1, 1), (1, 1)], 6: [(-1, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (1, 1)]}


def draw_die(dl, x, y, s, n, sides, tint=(0.97, 0.95, 0.88)):
    dl.add_rect_filled((x - s / 2 + 2, y - s / 2 + 3), (x + s / 2 + 2, y + s / 2 + 3), _col(0, 0, 0, 0.4), s * 0.18)
    dl.add_rect_filled((x - s / 2, y - s / 2), (x + s / 2, y + s / 2), _col(*tint), s * 0.18)
    if sides <= 6:
        for a, b in PIPS[n]:
            dl.add_circle_filled((x + a * s * 0.26, y + b * s * 0.26), s * 0.09, _col(0.12, 0.1, 0.1))
    else:
        _text(dl, x, y, n, s * 0.6, _col(0.12, 0.1, 0.1), shade=False)


class Track(Table):
    """A race along a track, against the computer or friends."""

    hints = False

    def start(self, state):
        self.rules, self.art = self.made["rules"], self.made["art"]
        self.g = T.TrackGame(self.rules, self.made["seed"]) if state is None else T.TrackGame.from_dict(
            self.rules, state["game"])
        self.shown = [list(a) for a in self.g.at]           # where the tokens are drawn, a step behind the rules
        self.queue, self.now, self.dice, self.rolling = [], None, self.g.dice, 0.0
        self.places, self.wait, self.card = {}, 0.6, None
        xs, ys = [p[0] for p in self.rules["path"]], [p[1] for p in self.rules["path"]]
        self.box = (min(xs), min(ys), max(xs), max(ys))

    def state(self):
        return {"game": self.g.to_dict()}

    def mine(self):
        if self.party is not None:
            return self.seats[self.g.turn] == self.party.me
        return self.friend or self.g.turn == 1

    def who(self, player):
        if self.party is not None:
            return super().who(player) if self.seats[player] is not None else table.COLOURS[player - 1].capitalize()
        if self.friend:
            return f"Player {player}"
        if player == 1:
            return "You"
        return self.spec.get("foe") if self.g.players == 2 and self.spec.get("foe") else \
            f"{table.COLOURS[player - 1].capitalize()}"

    def note(self):
        need = int(self.rules["enter"])
        return f"throw {need} to start" if need and max(self.g.at[self.g.turn - 1]) < 0 else ""

    def layout(self):
        x0, y0, x1, y1 = self.area
        a, b, c, d = self.box
        tall = y1 - y0 > x1 - x0
        side = 0 if tall else min(170 * self.k, (x1 - x0) * 0.22)       # room for the dice
        below = min(130 * self.k, (y1 - y0) * 0.2) if tall else 0
        self.cell = min((x1 - x0 - side) / (c - a + 1.4), (y1 - y0 - below) / (d - b + 1.4))
        self.x0 = x0 + (x1 - x0 - side - self.cell * (c - a + 1)) / 2
        self.y0 = y0 + (y1 - y0 - below - self.cell * (d - b + 1)) / 2
        self.tray = (x1 - side / 2, y0 + (y1 - y0) * 0.45) if side else ((x0 + x1) / 2, y1 - below / 2)

    def middle(self, k):
        c, r = self.rules["path"][k]
        return self.x0 + (c - self.box[0] + 0.5) * self.cell, self.y0 + (r - self.box[1] + 0.5) * self.cell

    def spot(self, player, token, p):
        """Where a token stands: in its corner of a space, or waiting by the start."""
        s = self.cell
        i = (player - 1) * self.g.tokens + token
        if p < 0:
            x, y = self.middle(0)
            return x + (((i % 6) - 2.5) * 0.13) * s, y + (0.10 + 0.16 * (i // 6)) * s
        x, y = self.middle(p)
        return x + (-0.17 if (player - 1) % 2 == 0 else 0.17) * s, y + (0.02 if player < 3 else 0.2) * s

    def can(self):
        """Whether the player at the screen may throw, or choose, now."""
        return self.result is None and self.mine() and self.settled()

    def settled(self):
        return not self.queue and self.now is None and self.rolling <= 0

    def obey(self, may, what, *args):
        g = self.g
        if args[0] != g.turns or not may(g.turn):
            return
        if what == "roll" and g.dice is None:
            self.asked = None
            self.throw()
        elif what == "pick" and g.dice is not None and args[1] in g.moves():
            self.asked = None
            self.move(args[1])

    def roll(self):
        """Throws (with friends: asks to)."""
        if self.party is None:
            self.throw()
        elif self.g.dice is None and self.result is None:
            self.ask("roll", self.g.turns)

    def pick(self, token):
        if self.party is None:
            self.move(token)
        else:
            self.ask("pick", self.g.turns, token)

    def throw(self):
        g, me = self.g, self.g.turn
        if self.result is not None or g.dice is not None or self.queue or self.now is not None or self.rolling > 0:
            return
        self.dice = g.roll()
        self.rolling, self.wait = 0.55, 0.45
        self.game.play("dice_roll", 0.7)
        self.game.rumble("tap")
        self.game.call("on_roll", me, sum(self.dice))
        self._gather()

    def move(self, token):
        me = self.g.turn
        self.g.play(token)
        self.game.call("on_move", me, token)
        self._gather()

    def _gather(self):
        self.queue += self.g.events
        self.g.events = []

    def go(self):
        if self.can():
            if self.g.dice is None:
                self.roll()
            elif len(self.g.moves()) == 1:
                self.pick(self.g.moves()[0])

    def release(self, x, y, tap):
        if not tap or not self.can():
            return
        if self.g.dice is None:
            self.roll()
            return
        ms = self.g.moves()
        near = min(ms, key=lambda k: math.dist(self.spot(self.g.turn, k, self.g.at[self.g.turn - 1][k]), (x, y)))
        if len(ms) == 1 or math.dist(self.spot(self.g.turn, near, self.g.at[self.g.turn - 1][near]),
                                     (x, y)) < self.cell * 0.7:
            self.pick(near)

    def step(self, dt):
        self.t += dt
        if self.rolling > 0:
            self.rolling -= dt
            return
        if self.now is not None:
            self.now["t"] += dt
            if self.now["t"] < self.now["last"]:
                return
            self.shown[self.now["player"] - 1][self.now["token"]] = self.now["to"]
            self.now = None
        while self.queue and self.now is None:
            self._show(self.queue.pop(0))
        if self.now is not None:
            return
        if self.g.winner() is not None:
            self._finish()
            return
        self.follow()
        if not self.settled():
            return
        self.wait -= dt
        if self.wait > 0 or self.result is not None:
            return
        if not self.mine():
            if self.party is not None and not self.runs(self.g.turn):
                return
            if self.g.dice is None:
                self.roll()
            elif self.g.moves():
                self.pick(self.g.choose())
        elif self.g.dice is not None and len(self.g.moves()) == 1:
            self.pick(self.g.moves()[0])        # nothing to choose

    def _show(self, e):
        """One thing that happened: said, sounded, and a token set going."""
        what, player = e[0], e[1]
        name = self.who(player)
        if what in ("move", "knock"):
            token, was = e[2], self.shown[player - 1][e[2]]
            to = e[4] if what == "move" else self.g.first
            along = 0 <= was <= to and to - was <= 24
            road = [self.spot(player, token, p) for p in (range(was, to + 1) if along else (was, to))]
            if len(road) < 2:
                road = road * 2
            self.now = {"player": player, "token": token, "to": to, "road": road, "t": 0.0,
                        "last": 0.15 * (len(road) - 1) if along else 0.45}
            self.wait = 0.4
            if what == "knock":
                self.game.say(f"{name}: sent back to the start!", 2.0)
                self.game.play("hurt", 0.4)
                me = self.seat if self.party is not None else 0 if self.friend else 1
                self.game.rumble("hurt" if player == me else "strike")
                if me and player != me:
                    self.game.happened("kill", "token")
            else:
                self.game.play("piece_tap", 0.5)
        elif what == "space":
            _, _, _, do, n, text = e
            words = space_label({"do": do, "n": n, "text": text}, True)
            if do == "card":
                words = "You take a card" if name == "You" else f"{name} takes a card"
            self.game.say(f"{name}: {words}" if do != "card" else words, 2.2)
            self.game.play("pickup", 0.4)
            self.wait = 0.9
            self.game.call("on_space", player, {"do": do, "n": n, "text": text})
        elif what == "stuck":
            self.game.say(f"{name}: nothing can move", 1.6)
            self.wait = 0.8
        elif what in ("again", "miss"):
            self.game.say(f"{name}: " + ("another throw!" if what == "again" else "a turn missed"), 1.6)
            self.wait = 0.6

    def _finish(self):
        w = self.g.winner()
        if self.party is not None:
            self.beaten(w)
        elif self.friend:
            self.end(True, 3, f"Player {w} is home first!")
        elif w == 1:
            near = max(self.g.progress(p) for p in range(2, self.g.players + 1))
            self.end(True, 3 if near < 0.75 else 2 if near < 0.92 else 1, "You're home first!")
        else:
            self.end(False, 0, f"{self.who(w)} got home first.")

    def buttons(self):
        return []

    def draw(self, dl, f):
        self.layout()
        s, g = self.cell, self.g
        draw_track(dl, self.rules, self.middle, s, table.look_of(self.spec))
        choose = self.can() and g.dice is not None
        for p in range(g.players, 0, -1):
            for k in range(g.tokens):
                if self.now is not None and self.now["player"] == p and self.now["token"] == k:
                    x, y = _along(self.now["road"], self.now["t"] / self.now["last"])
                    y -= abs(math.sin(self.now["t"] / 0.15 * math.pi)) * s * 0.12
                else:
                    x, y = self.spot(p, k, self.shown[p - 1][k])
                if choose and p == g.turn and k in g.moves():
                    dl.add_circle((x, y - s * 0.12), s * (0.27 + 0.03 * math.sin(self.t * 6)), _col(1, 1, 1, 0.95), 0,
                                  4)
                tex = self.art[p]
                h = s * 0.46
                w = h * tex.w / tex.h
                dl.add_circle_filled((x + 2, y + s * 0.06), s * 0.16, _col(0, 0, 0, 0.3))
                tex.draw(dl, (x - w / 2, y + s * 0.1 - h), (x + w / 2, y + s * 0.1))
        x, y = self.tray
        size = min(52 * self.k, self.cell * 0.9)
        turn = table.TINTS[table.COLOURS[g.turn - 1]]
        for i in range(int(self.rules["dice"])):
            n = random.randint(1, int(self.rules["sides"])) if self.rolling > 0 else (self.dice or (1,) * 3)[i]
            draw_die(dl, x + (i - (int(self.rules["dice"]) - 1) / 2) * size * 1.2, y, size, n, int(self.rules["sides"]))
        words = "" if self.result is not None else ("Tap to throw" if g.dice is None else "Choose a token") if \
            self.can() else ""
        if words:
            _text(dl, x, y + size * 0.95, words, 17 * self.k)
        _text(dl, x, y - size * 0.95, f"{self.who(g.turn)}" + (" to go" if self.result is None else ""), 17 * self.k,
              _col(*(0.5 + 0.5 * v for v in turn)))


# --------------------------------------------------------------------------- patience

class Patience(Table):
    """A game of patience: the piles below, the stock, waste, free spaces and home along the top."""

    def start(self, state):
        self.rules, self.deck, self.info = self.made["rules"], self.made["deck"], self.made["info"]
        self.g = P.Patience(self.rules, self.made["seed"]) if state is None else P.Patience.from_dict(
            self.rules, state["game"])
        self.held, self.flash, self.auto = None, None, False
        self.style, self.stuck, self.way = self.info["style"], False, None
        if state is None:
            self.game.play("shuffle", 0.5)

    def state(self):
        return {"game": self.g.to_dict()}

    def note(self):
        g = self.g
        if self.rules["home"] == "chain":
            return f"{sum(len(p) for p in g.piles)} cards to clear, {len(g.stock)} in the stock"
        return f"{g.home_count} of {g.count} home, {g.moves_made} moves"

    def layout(self):
        x0, y0, x1, y1 = self.area
        g, W, H = self.g, x1 - x0, y1 - y0
        n = len(g.piles)
        top = self._top_row()
        across = max(n, len(top))
        gap = max(4.0, W * 0.008)
        cw = min((W - gap * (across + 1)) / across, H / (1.4 * 3.5))
        self.cw, self.ch, self.gap = cw, cw * 1.4, gap
        self.xs = [x0 + (W - n * cw - (n - 1) * gap) / 2 + i * (cw + gap) for i in range(n)]
        self.ytab = y0 + self.ch + gap * 2.5
        left = x0 + (W - len(top) * cw - (len(top) - 1) * gap) / 2
        self.top = {p: (left + i * (cw + gap), y0 + gap) for i, p in enumerate(top) if p is not None}
        self.bottom = y1

    def _top_row(self):
        """The places along the top, None for a gap."""
        r, g = self.rules, self.g
        out = []
        if g.stock or r["stock"] == "waste" and sum(r["deal"]) < g.count:
            out.append(("stock",))
            if r["stock"] == "waste" and r["home"] != "chain":
                out += [("waste",)] + [None] * (r["draw"] > 1)
        out += [("cell", k) for k in range(r["cells"])]
        home = [("home", k) for k in range(g.homes)]
        gap = max(1, len(g.piles) - len(out) - len(home)) if out else 0
        return out + [None] * min(gap, 3) + home

    def pile_ys(self, i):
        pile = self.g.piles[i]
        wide = 0.40 if self.bottom - self.ytab > 6 * self.ch else 0.27      # (upright, there's room to spread out)
        steps = [self.ch * (wide if up else 0.12) for _, up in pile[:-1]]
        room = self.bottom - self.gap - self.ytab - self.ch
        k = min(1.0, room / max(1.0, sum(steps)))
        ys, y = [], self.ytab
        for s in steps:
            ys.append(y)
            y += s * k
        return ys + [y] if pile else []

    def hit(self, x, y):
        """The place under a point: ("stock",), ("waste",), ("cell", k), ("home", k) or ("tab", pile, card)."""
        for p, (a, b) in self.top.items():
            wide = self.cw * (1.0 if p != ("waste",) else 1.0 + 0.3 * (min(self.rules["draw"], 3) - 1))
            if a <= x <= a + wide and b <= y <= b + self.ch:
                return p
        for i, a in enumerate(self.xs):
            if a - self.gap / 2 <= x <= a + self.cw + self.gap / 2 and y >= self.ytab:
                ys = self.pile_ys(i)
                for k in range(len(ys) - 1, -1, -1):
                    if ys[k] <= y:
                        return ("tab", i, k)
                return ("tab", i, 0)
        return None

    def press(self, x, y):
        self.auto = False
        h = self.hit(x, y) if self.result is None else None
        if h is None or h == ("stock",):
            return
        got = self.g.cards_at(h)
        if not got:
            return
        if h[0] == "tab":
            sx, sy = self.xs[h[1]], self.pile_ys(h[1])[h[2]]
        else:
            sx, sy = self.top[h]
            if h == ("waste",):
                sx += self._fan() * self.cw * 0.28
        self.held = {"src": h, "cards": got, "x": sx, "y": sy, "dx": x - sx, "dy": y - sy, "moved": False}

    def _fan(self):
        """How many cards of the waste show beside the top one."""
        return max(0, min(self.rules["draw"], 3, len(self.g.waste)) - 1)

    def drag(self, x, y):
        h = self.held
        if h is not None:
            h["moved"] |= math.hypot(x - h["dx"] - h["x"], y - h["dy"] - h["y"]) > 8 * self.k
            if h["moved"]:
                h["x"], h["y"] = x - h["dx"], y - h["dy"]

    def cancel(self):
        self.held = None

    def release(self, x, y, tap):
        h, self.held = self.held, None
        if self.result is not None:
            return
        if tap:
            self.tap(x, y)
        elif h is not None:
            cx, cy = h["x"] + self.cw / 2, h["y"] + self.ch * 0.4
            dst = self.hit(cx, cy) or self.hit(x, y)
            if dst is None or not self.do(h["src"], dst[:2]):
                self.game.play("card_flip", 0.25, 0.8)

    def tap(self, x, y):
        h = self.hit(x, y)
        if h is None:
            return
        if h == ("stock",):
            self.turn()
            return
        if not self.g.cards_at(h):
            return
        places = [("home", k) for k in range(self.g.homes)]
        tabs = sorted(range(len(self.g.piles)), key=lambda i: not self.g.piles[i])
        places += [("tab", i) for i in tabs]
        if h[0] == "tab" and h[2] == 0:                      # a whole pile gains nothing by an empty place
            places = [p for p in places if p[0] != "tab" or self.g.piles[p[1]]]
        places += [("cell", k) for k in range(len(self.g.cells))] if h[0] != "cell" else []
        for dst in places:
            if h[0] == "home" and dst[0] == "home":
                continue
            if self.do(h, dst):
                return
        self.flash = [h, 0.3]
        self.game.play("card_flip", 0.25, 0.7)

    def turn(self):
        if self.result is None and self.g.draw():
            self.game.play("card_flip" if self.g.waste or self.rules["stock"] == "piles" else "shuffle", 0.5)
            self.game.call("on_move", 1, "draw")
            self._after()

    def go(self):
        self.turn()

    def do(self, src, dst):
        was = self.g.home_count
        if not self.g.move(src, dst):
            return False
        self.game.play("card_slide" if dst[0] == "tab" else "card_flip", 0.6, 1.0 if dst[0] == "tab" else 1.2)
        self.game.call("on_move", 1, (src, dst))
        now = self.g.home_count
        if now > was:
            self.game.happened("item", "card home", now - was)
            self.game.call("on_home", now)
        self._after()
        return True

    def _after(self):
        g = self.g
        if g.won():
            spent = self.undos + self.helped
            self.end(True, 3 if not spent else 2 if spent <= 6 else 1, "Every card is home." if
                     self.rules["home"] != "chain" else "Cleared!")
        elif g.stuck() and not self.stuck:
            self.game.say("Nothing is left to play: undo, or start again from the menu", 5.0)
        self.stuck = g.stuck()

    def undo(self):
        if self.spec["undo"] and self.result is None and self.g.undo():
            self.undos += 1
            self.stuck = False
            self.game.play("card_flip", 0.4, 0.9)

    def hint(self):
        if self.result is not None:
            return
        if self.way is None or self.way[0] != self.g.state()[:6]:
            self.way = (self.g.state()[:6], self.g.way())           # (a winning line, if one is soon found)
        h = self.way[1][0] if self.way[1] else self.g.hint()
        self.helped += 1
        if h is None:
            self.game.say("Nothing useful is left: undo a few, or deal again", 3.0)
        elif h == "draw":
            self.flash = [("stock",), 1.2]
        else:
            self.flash = [h[0], 1.2, h[1]]

    def buttons(self):
        out = []
        if self.spec["undo"]:
            out += [("Undo", self.undo, self.result is None and bool(self.g.past)), ("Hint", self.hint,
                                                                                    self.result is None)]
        if self.rules["home"] == "suits" and self.result is None and not self.g.stock and not self.g.waste and all(
                a[1] and a[0].rank >= b[0].rank for p in self.g.piles for a, b in zip(p, p[1:])):
            out.append(("Finish", self._finish, True))
        return out

    def _finish(self):
        self.auto = not self.auto

    def step(self, dt):
        self.t += dt
        if self.flash is not None:
            self.flash[1] -= dt
            if self.flash[1] <= 0:
                self.flash = None
        if self.auto and self.result is None:
            self.wait -= dt
            if self.wait <= 0:
                self.wait = 0.09
                m = next((m for m in self.g.moves() if m != "draw" and m[1][0] == "home"), None) or self.g.hint()
                if m is None or m == "draw" or not self.do(*m):
                    self.auto = False

    def draw(self, dl, f):
        self.layout()
        g, held = self.g, self.held if self.held is not None and self.held["moved"] else None
        gone = held["src"] if held else None
        lit = self.flash[0] if self.flash else None
        goal = self.flash[2] if self.flash and len(self.flash) > 2 else None
        for p, (x, y) in self.top.items():
            if p == ("stock",):
                if g.stock:
                    for k in range(min(3, 1 + len(g.stock) // 12)):
                        self._card(dl, None, x - k * 1.5, y - k * 1.5, lit == p)
                else:
                    self._slot(dl, x, y, "turn" if g.can_draw() else "", lit == p)
            elif p == ("waste",):
                shown = g.waste[-(self._fan() + 1):]
                if gone == p:
                    shown = shown[:-1]
                if not shown:
                    self._slot(dl, x, y)
                for k, c in enumerate(shown):
                    self._card(dl, c, x + k * self.cw * 0.28, y, lit == p and k == len(shown) - 1)
            else:
                pile = g.home[p[1]] if p[0] == "home" else [c for c in [g.cells[p[1]]] if c is not None]
                if gone == p:
                    pile = pile[:-1]
                if pile:
                    self._card(dl, pile[-1], x, y, lit == p or goal == p)
                else:
                    self._slot(dl, x, y, "A" if p[0] == "home" and self.rules["home"] == "suits" else "", goal == p)
        for i, x in enumerate(self.xs):
            ys = self.pile_ys(i)
            if not ys or gone is not None and gone[:2] == ("tab", i) and gone[2] == 0:
                self._slot(dl, x, self.ytab, "K" if self.rules["empty"] == "king" else "", goal == ("tab", i))
            for k, ((c, up), y) in enumerate(zip(g.piles[i], ys)):
                if gone is not None and gone[:2] == ("tab", i) and k >= gone[2]:
                    break
                on = lit is not None and lit[:2] == ("tab", i) and k >= lit[2]
                on |= goal == ("tab", i) and k == len(ys) - 1
                self._card(dl, c if up else None, x, y, on)
        if held:
            for k, c in enumerate(held["cards"]):
                self._card(dl, c, held["x"], held["y"] + k * self.ch * 0.27)

    def _card(self, dl, c, x, y, lit=False):
        rect = self.info["back"] if c is None else self.info["cards"][c.name(self.style)]
        dl.add_rect_filled((x + 2, y + 3), (x + self.cw + 2, y + self.ch + 3), _col(0, 0, 0, 0.25), self.cw * 0.07)
        self.deck.draw(dl, (x, y), (x + self.cw, y + self.ch), rect, _col(1, 1, 0.55) if lit else WHITE)

    def _slot(self, dl, x, y, label="", lit=False):
        dl.add_rect((x, y), (x + self.cw, y + self.ch), _col(1, 1, 0.4, 0.9) if lit else _col(1, 1, 1, 0.25),
                    self.cw * 0.07, thickness=2.0)
        if label:
            _text(dl, x + self.cw / 2, y + self.ch / 2, label, self.cw * 0.28, _col(1, 1, 1, 0.35), shade=False)


# --------------------------------------------------------------------------- a duel

class Duel(Table):
    """A duel of the project's own cards against the computer. Your hand is along the bottom, your row above it."""

    hints = False

    def start(self, state):
        m = self.made
        self.lib, self.art, self.back = m["lib"], m["art"], m["back"]
        self.names = table.names(self.lib)
        self.rules = table.duel_rules(self.spec)
        if self.party is not None:              # (as strong as each other)
            self.rules["foe_health"] = self.rules["health"]
        if state is None:
            self.g = D.Duel(self.lib, D.deck_list(m["deck"]), D.deck_list(m["foe_deck"]), self.rules, m["seed"])
            self.game.play("shuffle", 0.5)
        else:
            self.g = D.Duel.from_dict(self.lib, self.rules, state["game"])
        self.g.events, self.done = [], 0
        self.turned = self.party is not None and self.seat == 2
        if self.turned:                         # you always sit at the bottom: the table turned round
            d = self.g.to_dict()
            self.g = D.Duel.from_dict(self.lib, self.rules, dict(d, turn=3 - d["turn"], sides=d["sides"][::-1]))
        self.held, self.reading, self.rest = None, None, 0.0
        self.pops, self.shake, self.lunge = [], {}, {}      # numbers that float up; units hit; units attacking
        self.ghosts, self.where = [], {}                    # the dead, fading; where each unit was last drawn
        self.wait, self.banner = 0.8, 0.0
        self.chosen = None                                  # a unit or ("card", i) tapped, to be aimed by another tap

    def state(self):
        return {"game": self.g.to_dict()}

    def mine(self):
        if self.party is not None and (self.asked is not None or self.seats[self.of(1)] != self.party.me):
            return False
        return self.result is None and self.g.turn == 1

    # ---- with friends: sides as they are here, and as they're said
    def of(self, side):
        """The player on a side of this screen (1 the bottom)."""
        return 3 - side if self.turned else side

    def who(self, player):
        return super().who(player if self.party is None else self.of(player))

    def _said(self, action):
        """An action the other way round, for somebody who sits at the top (its targets 0 and -1 are the players)."""
        a = list(action)
        if self.turned and len(a) > 2 and a[2] in (0, -1):
            a[2] = -1 - a[2]
        return a

    def choose(self, action):
        """The player's action (or the computer's): done at once, or with friends when all have heard of it."""
        if self.party is None:
            self.do(action)
        else:
            self.ask("do", self.done, self._said(action))

    def settled(self):
        return not self.busy()

    def obey(self, may, what, *args):
        n, action = args
        g, a = self.g, tuple(self._said(action))
        if what != "do" or n != self.done or not may(self.of(g.turn)):
            return
        if a[0] == "play":
            fine = together.number(a[1], 0, len(g.me.hand) - 1, True) >= 0 and g.may_play(a[1]) and \
                a[2] in g.targets(self.lib[g.me.hand[a[1]]])
        elif a[0] == "attack":
            u = g.unit(a[1])
            fine = u is not None and g.owner(a[1]) == g.turn and a[2] in g.prey(u)
        else:
            fine = a == ("end",)
        if fine:
            self.done, self.asked = self.done + 1, None
            self.do(a)

    def note(self):
        return f"{len(self.g.sides[0].deck)} cards left in your deck"

    # ---- where things are
    def layout(self):
        x0, y0, x1, y1 = self.area
        W, H = x1 - x0, y1 - y0
        n = int(self.rules["row"])
        self.hh = min(H * 0.30, W * (0.21 if W > H else 0.36))                   # a card in the hand
        self.hw = self.hh / 1.4
        rows = H - self.hh - 14 * self.k
        self.uw = min((W * 0.80) / n - 8, rows * 0.40 / 0.92)
        self.uh = self.uw * 0.92
        mid = x0 + W * 0.5
        self.ys = {2: y0 + rows * 0.27, 1: y0 + rows * 0.76}
        self.mid = mid
        self.faces = {1: (x0 + W * 0.06, self.ys[1]), 2: (x0 + W * 0.06, self.ys[2])}
        self.face_r = min(W * 0.05, self.uh * 0.42)
        self.end_box = (x1 - W * 0.125, y0 + rows * 0.52 - 21 * self.k, x1 - 6 * self.k, y0 + rows * 0.52 + 21 * self.k)
        for p in (1, 2):
            row = self.g.sides[p - 1].row
            for i, u in enumerate(row):
                x = mid + (i - (len(row) - 1) / 2) * (self.uw + 8)
                was = self.where.get(u.uid)
                self.where[u.uid] = (x, self.ys[p]) if was is None else (was[0] + (x - was[0]) * 0.25, self.ys[p])
        hand = self.g.sides[0].hand
        step = min(self.hw + 6, (W * 0.80 - self.hw) / max(1, len(hand) - 1)) if len(hand) > 1 else 0
        self.hand_xs = [mid - step * (len(hand) - 1) / 2 + i * step for i in range(len(hand))]
        self.hand_y = y1 - self.hh / 2 - 4

    def at(self, x, y):
        """What is under a point: ("card", i), ("unit", uid), ("face", player), ("end",) or None."""
        a, b, c, d = self.end_box
        if a <= x <= c and b <= y <= d:
            return ("end",)
        for p, (fx, fy) in self.faces.items():
            if math.hypot(x - fx, y - fy) <= self.face_r * 1.25:
                return ("face", p)
        for p in (1, 2):
            for u in self.g.sides[p - 1].row:
                ux, uy = self.where[u.uid]
                if abs(x - ux) <= self.uw / 2 and abs(y - uy) <= self.uh / 2:
                    return ("unit", u.uid)
        for i in range(len(self.hand_xs) - 1, -1, -1):
            if abs(x - self.hand_xs[i]) <= self.hw / 2 and abs(y - self.hand_y) <= self.hh / 2:
                return ("card", i)
        return None

    def target(self, x, y):
        """A point as an action's target: a unit's number, or a player's."""
        h = self.at(x, y)
        return h[1] if h and h[0] == "unit" else D.Duel.FACE[h[1]] if h and h[0] == "face" else None

    # ---- handling
    def press(self, x, y):
        self.held, self.reading, self.rest = None, None, 0.0
        h = self.at(x, y)
        if h is not None and h[0] in ("card", "unit"):
            self.held = {"what": h, "x": x, "y": y, "x0": x, "y0": y, "moved": False}

    def drag(self, x, y):
        h = self.held
        if h is not None:
            h["x"], h["y"] = x, y
            if math.hypot(x - h["x0"], y - h["y0"]) > 10 * self.k:
                h["moved"], self.reading = True, None

    def cancel(self):
        self.held = self.reading = None

    def release(self, x, y, tap):
        h, self.held = self.held, None
        read, self.reading = self.reading, None
        if read is not None or not self.mine() or self.busy():
            return
        what = self.at(x, y)
        if h is not None and h["moved"]:
            self.chosen = None
            self._drop(h["what"], x, y)
            return
        if what == ("end",):
            self.end_turn()
            return
        if self.chosen is not None:
            chosen, self.chosen = self.chosen, None
            t = self.target(x, y)
            if t is not None and self._use(chosen, t):
                return
            if what == chosen:
                return
        if what is None or what[0] == "face":
            return
        if what[0] == "card":
            if not self.g.may_play(what[1]):
                self._cant(what[1])
            elif self.g.targets(self.lib[self.g.me.hand[what[1]]]) == [None]:
                self._use(what, None)
            else:
                self.chosen = what
        elif self.g.prey(self.g.unit(what[1])) and self.g.owner(what[1]) == 1:
            self.chosen = what

    def _cant(self, i):
        c = self.lib[self.g.me.hand[i]]
        self.game.say("Not enough energy" if c["cost"] > self.g.me.energy else "No room on the table" if
                      c["kind"] != "spell" and len(self.g.me.row) >= int(self.rules["row"]) else
                      "There's nothing to aim it at", 1.6)

    def _drop(self, what, x, y):
        t = self.target(x, y)
        if what[0] == "card":
            if what[1] >= len(self.g.me.hand):
                return
            if not self.g.may_play(what[1]):
                self._cant(what[1])
            elif y < self.hand_y - self.hh * 0.45 or t is not None:
                want = self.g.targets(self.lib[self.g.me.hand[what[1]]])
                if want == [None]:
                    self._use(what, None)
                elif t in want:
                    self._use(what, t)
                else:
                    self.game.say("Drop it on what it's meant for", 1.8)
        elif t is not None and t != what[1]:
            self._use(what, t)

    def _use(self, what, t):
        g = self.g
        if what[0] == "card":
            if what[1] < len(g.me.hand) and g.may_play(what[1]) and t in g.targets(self.lib[g.me.hand[what[1]]]):
                self.choose(("play", what[1], t))
                return True
            return False
        u = g.unit(what[1])
        if u is None or g.owner(what[1]) != 1:
            return False
        prey = g.prey(u)
        if t in prey:
            self.choose(("attack", u.uid, t))
            return True
        if t is not None and g.owner(t) != 1 and prey and t != D.Duel.FACE[1]:
            self.game.say("A guard stands in the way", 1.8)
        elif u.kind == "creature" and not prey:
            self.game.say("It's frozen" if u.frozen else "It needs a turn before it attacks", 1.6)
        return False

    def end_turn(self):
        if self.mine() and not self.busy():
            self.choose(("end",))

    def go(self):
        self.end_turn()

    def busy(self):
        return any(v > 0 for v in self.lunge.values())

    def do(self, action):
        g = self.g
        g.do(action)
        events, g.events = g.events, []
        self.layout()
        self.wait = 0.75
        for e in events:
            self._happen(e)
        w = g.winner()
        if w is not None:
            me = g.sides[0]
            part = me.health / max(1, me.most)
            if self.party is not None:
                self.end(True, 1, "Both fall. Nobody wins.") if w == 0 else self.beaten(w)
            elif w == 1:
                self.end(True, 3 if part >= 0.6 else 2 if part >= 0.3 else 1, "You win the duel!")
            else:
                self.end(False, 0, "Both fall. Nobody wins." if w == 0 else f"{self.who(2)} wins the duel.")

    def spot(self, t):
        if t > 0:
            return self.where.get(t, (self.mid, (self.ys[1] + self.ys[2]) / 2))
        return self.faces[1 if t == 0 else 2]

    def _pop(self, t, text, colour):
        n = sum(1 for p in self.pops if p["at"] == t and p["t"] < 0.3)
        self.pops.append({"at": t, "xy": self.spot(t), "text": text, "colour": colour, "t": -0.12 * n})

    def _happen(self, e):
        what, game = e[0], self.game
        if what == "draw":
            game.play("card_flip", 0.35, gap=0.15)
        elif what == "burn":
            game.say(f"{self.who(e[1])}: no room in the hand, and {self.lib[e[2]]['name']} is lost", 2.5)
        elif what == "tired":
            self._pop(D.Duel.FACE[e[1]], f"-{e[2]}", (1, 0.4, 0.3))
            game.say(f"{self.who(e[1])}: no cards left, and it hurts", 2.0)
        elif what == "play":
            c = self.lib[e[2]]
            game.play("spell_cast" if c["kind"] == "spell" else "card_slide", 0.6)
            if e[1] == 2:
                game.say(f"{self.who(2)}: {c['name']}", 1.8)
            else:
                game.happened("item", "card")
            if c["kind"] == "spell":
                self.pops.append({"at": None, "card": e[2], "t": 0.0, "xy": (self.mid, (self.ys[1] + self.ys[2]) / 2),
                                  "text": "", "colour": (1, 1, 1)})
            game.call("on_card", e[1], c)
        elif what == "attack":
            self.lunge[e[1]] = 0.32
            self.where.setdefault(e[1], self.spot(e[2]))
            self.aimed = e[2]
        elif what == "hurt":
            self._pop(e[1], f"-{e[2]}", (1, 0.4, 0.3))
            self.shake[e[1]] = 0.3
            game.play("blunt_hit", 0.45)
            game.rumble("hurt" if e[1] == 0 else "strike")
        elif what == "heal":
            self._pop(e[1], f"+{e[2]}", (0.4, 1, 0.45))
            game.play("pickup", 0.4)
        elif what == "ward":
            self._pop(e[1], "ward", (0.5, 0.8, 1))
        elif what == "buff":
            self._pop(e[1], "stronger", (1, 0.9, 0.4))
        elif what == "freeze":
            self._pop(e[1], "frozen", (0.6, 0.85, 1))
        elif what == "die":
            self.ghosts.append([e[2], self.where.get(e[1], (self.mid, self.ys[e[3]])), 0.0])
            game.play("death_cry", 0.35, 1.1, gap=0.2)
            if e[3] == 2:
                game.happened("kill", self.lib[e[2]]["name"])
            game.call("on_die", e[3], self.lib[e[2]])
        elif what == "turn":
            self.banner = 1.0
            self.chosen = None
            game.call("on_turn", e[1])
        elif what == "script":
            game.call("on_effect", e[2], self.lib[e[1]], e[3], e[4])

    def step(self, dt):
        self.t += dt
        self.banner -= dt
        for d in (self.shake, self.lunge):
            for k in list(d):
                d[k] -= dt
                if d[k] <= 0:
                    del d[k]
        for p in self.pops:
            p["t"] += dt
        self.pops = [p for p in self.pops if p["t"] < 1.1]
        for g in self.ghosts:
            g[2] += dt
        self.ghosts = [g for g in self.ghosts if g[2] < 0.5]
        if self.held is not None and not self.held["moved"]:
            self.rest += dt
            w = self.held["what"]
            if self.rest > HOLD and (w[0] == "unit" or self.party is None or self.seat):
                hand = self.g.sides[0].hand
                u = self.g.unit(w[1]) if w[0] == "unit" else None
                self.reading = hand[w[1]] if w[0] == "card" and w[1] < len(hand) else u.id if u is not None else None
        self.follow()
        if self.asked is not None and self.t - self.asked[1] > 5.0:
            self.asked = None                   # (lost on the way: choose again)
        if self.result is not None or self.g.turn == 1 and (self.party is None or self.asked is not None) or \
                self.party is not None and (not self.party.hosting or self.seats[self.of(self.g.turn)] is not None):
            return
        self.wait -= dt
        if self.wait <= 0 and not self.busy():
            self.choose(D.think(self.g, self.spec["skill"], int(self.made["seed"])))

    # ---- drawing
    def draw(self, dl, f):
        self.layout()
        g, k = self.g, self.k
        x0, y0, x1, y1 = self.area
        mid = (self.ys[1] + self.ys[2]) / 2
        dl.add_line((x0 + 8, mid), (x1 - 8, mid), _col(1, 1, 1, 0.12), 2.0)
        for p in (2, 1):
            self._face(dl, p)
        n = len(g.sides[1].hand)
        w, back = min(self.hw * 0.42, 40 * k), self.back
        for i in range(n):                                  # the rival's hand, from behind
            x = self.mid + (i - (n - 1) / 2) * w * 0.7
            back.draw(dl, (x - w / 2, y0 - 3), (x + w / 2, y0 - 3 + w * 0.7), (0, back.h / 2, back.w, back.h / 2))
        for card, (x, y), t in self.ghosts:
            self._unit(dl, None, card, x, y, 1 - t / 0.5)
        aims = self._aims()
        for p in (2, 1):
            for u in g.sides[p - 1].row:
                x, y = self.where[u.uid]
                if u.uid in self.lunge:
                    tx, ty = self.spot(getattr(self, "aimed", 0))
                    q = math.sin(min(1.0, self.lunge[u.uid] / 0.32) * math.pi) * 0.55
                    x, y = x + (tx - x) * q, y + (ty - y) * q
                if u.uid in self.shake:
                    x += math.sin(self.t * 70) * 5 * k
                ready = p == 1 and self.mine() and bool(g.prey(u))
                self._unit(dl, u, u.id, x, y, 1.0, ready, u.uid in aims, self.chosen == ("unit", u.uid))
        a, b, c, d = self.end_box
        on = self.mine() and not self.busy()
        idle = on and not any(x[0] != "end" for x in g.actions())
        dl.add_rect_filled((a, b), (c, d), _col(0.9, 0.62, 0.15) if idle else _col(0.25, 0.45, 0.3) if on
                           else _col(0.25, 0.25, 0.27), 8 * k)
        _text(dl, (a + c) / 2, (b + d) / 2, "End turn" if on else "Their turn" if self.result is None else "",
              min(16 * k, (c - a) * 0.19))
        hand = g.sides[0].hand
        for i, card in enumerate(hand):
            if self.held is not None and self.held["moved"] and self.held["what"] == ("card", i):
                continue
            if self.party is not None and not self.seat:            # (watching: nobody's cards are shown)
                x, y, w2, h2 = self.hand_xs[i], self.hand_y, self.hw / 2, self.hh / 2
                back.draw(dl, (x - w2, y - h2), (x + w2, y + h2))
                continue
            can = self.mine() and g.may_play(i)
            up = self.hh * 0.12 if self.chosen == ("card", i) else 0
            self._card(dl, card, self.hand_xs[i], self.hand_y - up, self.hw, can)
        h = self.held
        if h is not None and h["moved"] and self.mine():
            if h["what"][0] == "card" and h["what"][1] < len(hand):
                self._card(dl, hand[h["what"][1]], h["x"], h["y"], self.hw, True)
            elif h["what"][0] == "unit" and h["what"][1] in self.where:
                self._arrow(dl, self.where[h["what"][1]], (h["x"], h["y"]))
        for p in self.pops:
            if p["t"] < 0:
                continue
            x, y = p["xy"]
            if p.get("card"):
                s = self.hw * 1.5
                self._card(dl, p["card"], x, y, s, False, max(0.0, min(1.0, 2.2 - p["t"] * 2)))
                continue
            _text(dl, x, y - 40 * k * p["t"], p["text"], (26 if p["text"][0] in "+-" else 18) * k,
                  _col(*p["colour"], min(1.0, 2.2 - 2 * p["t"])))
        if self.banner > 0 and self.result is None:
            _text(dl, self.mid, mid, "Your turn" if self.who(g.turn) == "You" else
                  f"{self.who(g.turn)}'s turn", 30 * k,
                  _col(1, 0.92, 0.6, min(1.0, self.banner * 2)))
        if self.reading is not None:
            self._read(f)

    def _aims(self):
        """What the card or creature in hand could be used on, to be ringed."""
        if not self.mine():
            return ()
        what = self.held["what"] if self.held is not None and self.held["moved"] else self.chosen
        if what is None:
            return ()
        if what[0] == "card":
            if what[1] >= len(self.g.me.hand) or not self.g.may_play(what[1]):
                return ()
            return [t for t in self.g.targets(self.lib[self.g.me.hand[what[1]]]) if t is not None]
        u = self.g.unit(what[1])
        return self.g.prey(u) if u is not None and self.g.owner(what[1]) == 1 else ()

    def _face(self, dl, p):
        s, (x, y), r = self.g.sides[p - 1], self.faces[p], self.face_r
        k = self.k
        if D.Duel.FACE[p] in self.shake:
            x += math.sin(self.t * 70) * 5 * k
        c = (0.25, 0.42, 0.75) if p == 1 else (0.68, 0.26, 0.24)
        if D.Duel.FACE[p] in self._aims():
            dl.add_circle((x, y), r * 1.16, _col(1, 0.85, 0.25), 0, 4 * k)
        dl.add_circle_filled((x + 2, y + 3), r, _col(0, 0, 0, 0.4))
        dl.add_circle_filled((x, y), r, _col(*c))
        dl.add_circle((x, y), r, _col(0.95, 0.9, 0.75), 0, 2.5)
        _text(dl, x, y, max(0, s.health), r * 0.95)
        _text(dl, x, y - r * 1.32 if p == 2 else y - r * 1.32, self.who(p), min(15 * k, r * 0.42))
        text = f"{s.energy}/{s.pool}" if self.g.turn == p else f"{s.pool}"
        dl.add_circle_filled((x, y + r * 1.36), r * 0.36, _col(0.16, 0.38, 0.8))
        _text(dl, x, y + r * 1.36, text, r * (0.30 if "/" in text else 0.42))

    def _unit(self, dl, u, card, x, y, fade=1.0, ready=False, aim=False, chosen=False):
        c, w, h = self.lib[card], self.uw / 2, self.uh / 2
        words = u.words if u is not None else c["words"]
        r = self.uw * 0.09
        if ready or chosen or aim:
            colour = _col(1, 0.85, 0.25) if aim or chosen else _col(0.35, 1, 0.5, 0.75 + 0.25 * math.sin(self.t * 4))
            dl.add_rect_filled((x - w - 4, y - h - 4), (x + w + 4, y + h + 4), colour, r + 4)
        if "guard" in words:
            dl.add_rect_filled((x - w - 2, y - h - 2), (x + w + 2, y + h + 6), _col(0.72, 0.74, 0.8, fade), r + 2)
        dl.add_rect_filled((x - w, y - h), (x + w, y + h), _col(0.12, 0.1, 0.1, fade), r)
        self.art[card].draw(dl, (x - w + 3, y - h + 3), (x + w - 3, y + h * 0.42), tint=_col(1, 1, 1, fade))
        if u is not None and u.frozen:
            dl.add_rect_filled((x - w + 3, y - h + 3), (x + w - 3, y + h * 0.42), _col(0.55, 0.8, 1, 0.45), r * 0.5)
        if "ward" in words:
            dl.add_rect((x - w + 1, y - h + 1), (x + w - 1, y + h - 1), _col(0.55, 0.85, 1, 0.9 * fade), r, thickness=4)
        size = self.uw * 0.12
        name = c["name"]
        while len(name) > 3 and imgui.calc_text_size(name)[0] * size / imgui.get_font_size() > self.uw * 0.94:
            name = name[:-2].rstrip() + "."
        _text(dl, x, y + h * 0.56, name, size, _col(1, 1, 1, fade))
        if c["kind"] == "creature":
            if u is None:
                return
            q = self.uw * 0.15
            for sx, v, base, colour in ((-1, u.attack, c["attack"], (0.80, 0.58, 0.14)),
                                        (1, u.health, u.most, (0.75, 0.16, 0.16))):
                bx, by = x + sx * (w - q * 0.75), y + h - q * 0.55
                dl.add_circle_filled((bx, by), q, _col(0, 0, 0))
                dl.add_circle_filled((bx, by), q * 0.88, _col(*colour))
                tint = _col(1, 0.75, 0.7) if v < base else _col(0.7, 1, 0.7) if v > base else WHITE
                _text(dl, bx, by, v, q * 1.25, tint)
        marks = [m for m in ("drain", "venom", "swift") if m in words]
        if marks:
            _text(dl, x, y + h * 0.82, ", ".join(marks), size * 0.85, _col(0.85, 0.95, 0.8, fade))

    def _card(self, dl, card, x, y, w, can, fade=1.0):
        h = w * 1.4
        a, b = (x - w / 2, y - h / 2), (x + w / 2, y + h / 2)
        dl.add_rect_filled((a[0] + 3, a[1] + 4), (b[0] + 3, b[1] + 4), _col(0, 0, 0, 0.35 * fade), w * 0.05)
        if can:
            dl.add_rect_filled((a[0] - 3, a[1] - 3), (b[0] + 3, b[1] + 3), _col(0.35, 1, 0.5, 0.9), w * 0.07)
        dim = 1.0 if can or not self.mine() or fade < 1 else 0.62
        draw_card(dl, self.lib[card], self.art[card], x, y, w, self.names, dim, fade)

    def _arrow(self, dl, a, b):
        d = math.dist(a, b)
        if d < 8:
            return
        ux, uy, r = (b[0] - a[0]) / d, (b[1] - a[1]) / d, 14 * self.k
        dl.add_line(a, (b[0] - ux * r, b[1] - uy * r), _col(1, 0.75, 0.2, 0.9), 7 * self.k)
        dl.add_triangle_filled(b, (b[0] - ux * r * 1.8 - uy * r, b[1] - uy * r * 1.8 + ux * r),
                               (b[0] - ux * r * 1.8 + uy * r, b[1] - uy * r * 1.8 - ux * r), _col(1, 0.75, 0.2, 0.95))

    def _read(self, f):
        """A card large, with its words explained."""
        dl = imgui.get_foreground_draw_list()
        w = min(f.width * 0.3, f.height * 0.5)
        read_card(dl, self.lib, self.art[self.reading], self.reading, f.width * 0.5, f.height * 0.42, w, self.k)


def _wrap(text, room, size):
    """text in lines no wider than room at a size."""
    k = size / max(1.0, imgui.get_font_size())
    lines, line = [], ""
    for word in text.split():
        if line and imgui.calc_text_size(f"{line} {word}")[0] * k > room:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + [line] if line else lines


def _fit(text, room, size):
    """The size at which a line of text is no wider than room."""
    wide = imgui.calc_text_size(text)[0] * size / max(1.0, imgui.get_font_size())
    return size if wide <= room else size * room / wide


FRAMES = {"creature": (0.47, 0.32, 0.20), "spell": (0.24, 0.28, 0.56), "relic": (0.44, 0.44, 0.48)}
EDGES = {"common": (0.62, 0.62, 0.65), "uncommon": (0.30, 0.66, 0.38), "rare": (0.28, 0.48, 0.90),
         "epic": (0.62, 0.32, 0.84), "legend": (0.95, 0.68, 0.18)}


def draw_card(dl, c, art, x, y, w, called=None, bright=1.0, fade=1.0):
    """A card of the game centred on (x, y), w wide, readable at any size: its colour by kind, its edge by rarity.
    art: its picture's Tex. called: the cards' names (for "summon")."""
    h = w * 1.4
    x0, y0, x1, y1, m, r = x - w / 2, y - h / 2, x + w / 2, y + h / 2, w * 0.05, w * 0.06

    def ink(rgb, a=1.0):
        return _col(*(v * bright for v in rgb), a * fade)
    dl.add_rect_filled((x0, y0), (x1, y1), ink((0.08, 0.07, 0.08)), r)
    dl.add_rect_filled((x0 + w * 0.012, y0 + w * 0.012), (x1 - w * 0.012, y1 - w * 0.012), ink(EDGES[c["rarity"]]), r)
    dl.add_rect_filled((x0 + w * 0.035, y0 + w * 0.035), (x1 - w * 0.035, y1 - w * 0.035), ink(FRAMES[c["kind"]]),
                       r * 0.8)
    cream, dark = ink((0.93, 0.90, 0.82)), ink((0.12, 0.09, 0.08))
    ty = y0 + m + h * 0.05
    dl.add_rect_filled((x0 + m, y0 + m), (x1 - m, y0 + m + h * 0.10), cream, w * 0.03)
    name = c["name"] or c["id"]
    _text(dl, x + w * 0.07, ty, name, _fit(name, w * 0.70, w * 0.105), dark, shade=False)
    ay0, ay1 = y0 + m + h * 0.115, y0 + h * 0.555
    art.draw(dl, (x0 + m, ay0), (x1 - m, ay1), _middle(art, (w - 2 * m) / (ay1 - ay0)), ink((1, 1, 1)))
    creature = c["kind"] == "creature"
    by0, by1 = ay1 + h * 0.015, y1 - m - (h * 0.055 if creature else 0)
    dl.add_rect_filled((x0 + m, by0), (x1 - m, by1), cream, w * 0.03)
    text = D.card_text(c, called)
    size = w * 0.092
    lines = _wrap(text, w * 0.82, size)
    while len(lines) * size * 1.12 > by1 - by0 - w * 0.03 and size > w * 0.05:
        size *= 0.92
        lines = _wrap(text, w * 0.82, size)
    top = (by0 + by1 - (h * 0.02 if creature else 0)) / 2 - (len(lines) - 1) * size * 0.56
    for i, line in enumerate(lines):
        _text(dl, x, top + i * size * 1.12, line, size, dark, shade=False)
    q = w * 0.115
    spots = [(x0 + q * 0.95, ty, c["cost"], (0.16, 0.36, 0.80))]
    if creature:
        spots += [(x0 + q * 0.95, y1 - q * 0.95, c["attack"], (0.80, 0.58, 0.14)),
                  (x1 - q * 0.95, y1 - q * 0.95, c["health"], (0.75, 0.16, 0.16))]
    for sx, sy, v, colour in spots:
        dl.add_circle_filled((sx, sy), q, ink((0.05, 0.05, 0.06)))
        dl.add_circle_filled((sx, sy), q * 0.86, ink(colour))
        _text(dl, sx, sy, v, q * 1.35, ink((1, 1, 1)))


def _middle(tex, shape):
    """The middle of a picture, cut to a shape (width over height)."""
    w = min(tex.w, tex.h * shape)
    h = w / shape
    return ((tex.w - w) / 2, tex.h - h, w, h)


def read_card(dl, lib, art, card, x, y, w, k):
    """A card drawn large, its words explained beneath."""
    c, h = lib[card], w * 1.4
    lines = [D.WORDS[m] for m in c["words"]]
    dl.add_rect_filled((x - w / 2 - 8, y - h / 2 - 8), (x + w / 2 + 8, y + h / 2 + 8 + 22 * k * len(lines)),
                       _col(0, 0, 0, 0.8), 10)
    draw_card(dl, c, art, x, y, w, table.names(lib))
    for i, line in enumerate(lines):
        _text(dl, x, y + h / 2 + (12 + 22 * i) * k, line, _fit(line, w, 15 * k))


# --------------------------------------------------------------------------- the game

TABLES = {"board": Board, "track": Track, "patience": Patience, "duel": Duel}


class Tables(stages.Stages):
    """A game of card and board games (see the module doc): frame(f) each frame, False once it stops."""

    KIND = "table"
    PAD, PAD_POINTER = {"x": ("u", "Undo"), "y": ("h", "Hint"), "b": ("space", "Throw, turn or end"),
                        "start": ("Escape", "Menu")}, True
    BACK = (0.10, 0.09, 0.08, 1)

    def settings(self):
        return table.settings(self.project)

    def list(self):
        return self.st["tables"]

    def setup(self):
        self.table = None
        self.lib = table.library(self.st)
        self.decking, self.pictures, self.read, self.queue = False, {}, None, []
        self.new_game()
        self.on_touch(self._down, self._move, self._up, name="table")
        self.touching = None

    # ------------------------------------------------------------------ the player's cards
    def new_game(self):
        """The first deck, and the spare cards."""
        self.deck = {k: int(n) for k, n in table.start_deck(self.st).items() if k in self.lib and int(n) > 0}
        self.have = dict(self.deck)
        for k, n in (self.st.get("spare") or {}).items():
            if k in self.lib:
                self.have[k] = self.have.get(k, 0) + int(n)
        self.prized = []

    @property
    def deck_least(self):
        """The fewest cards the player's deck may have."""
        return min(int(self.st["deck_size"]), sum(self.have.values()))

    def swap(self, card, by):
        """Puts a card in the deck (by 1) or takes one out (by -1). True if that's allowed."""
        n = self.deck.get(card, 0) + by
        if not 0 <= n <= self.have.get(card, 0) or by < 0 and sum(self.deck.values()) <= self.deck_least:
            return False
        self.deck[card] = n
        if not n:
            del self.deck[card]
        return True

    def keep(self):
        return {"deck": self.deck, "have": self.have, "prized": self.prized}

    def kept(self, d):
        self.new_game()
        for key in ("deck", "have"):
            got = {k: int(n) for k, n in (d.get(key) or {}).items() if k in self.lib}
            if got:
                setattr(self, key, got)
        self.prized = list(d.get("prized") or [])

    def _prize(self, spec):
        """The cards a duel is won for, the first time."""
        prize = [k for k in (spec.get("duel") or {}).get("prize") or [] if k in self.lib]
        if not prize or spec["name"] in self.prized:
            return
        self.prized.append(spec["name"])
        for k in prize:
            self.have[k] = self.have.get(k, 0) + 1
        what = ", ".join(self.lib[k]["name"] for k in prize)
        self.prize_text = f"New cards: {what}"

    # ------------------------------------------------------------------ making a table
    def build(self):
        spec = self.list()[self.index]
        kind, seed = spec["kind"], int(spec["seed"])
        out = {"spec": spec, "seed": seed or random.randint(1, 10 ** 6)}
        state = (self._resumed or {}).get("state")
        if state is not None:
            out["seed"] = int(state.get("seed", out["seed"]))
        if self.together:
            out["seed"] = int(self.deal["seed"])
        why = table.check(self.st, spec)
        if why:
            raise ValueError(f"{spec['name']}: {why}")
        yield 0.0, "Laying the table"
        yield from getattr(self, "_make_" + kind)(spec, out, state)
        yield 0.95, "Making the sounds"
        for name in SOUNDS[kind]:
            procgen.sound(name)
        yield 1.0, "Ready"
        return out

    def _make_board(self, spec, out, state):
        rules = out["rules"] = table.board_rules(spec)
        look = table.look_of(spec)
        img, out["margin"] = table.board_image(rules, look)
        out["board"], out["cell"] = Tex(img), (img.shape[1] - 2 * out["margin"]) / rules["cols"]
        art, out["art"] = {}, {}
        if rules["rules"] == "move":
            for k, p in rules["pieces"].items():
                art[k] = p.get("art") or ("crowned" if p.get("royal") else "man")
        else:
            art[""] = "stone" if not rules["gravity"] else "disc"
        jobs = [(k, a, p) for k, a in art.items() for p in (1, 2)]
        for i, (k, a, p) in enumerate(jobs):
            yield 0.05 + 0.85 * i / len(jobs), "Carving the pieces (only the first time)"
            tex = out["art"][(k, p)] = Tex(table.kept_piece(a, p, look))
            tex.flat, tex.badge = table.is_flat(a), table.badge(a, p)

    def _make_track(self, spec, out, state):
        out["rules"], out["art"] = table.track_rules(spec), {}
        for p in range(1, int(out["rules"]["players"]) + 1):
            yield 0.2 * p, "Carving the tokens (only the first time)"
            out["art"][p] = Tex(table.kept_piece("meeple", p))

    def _make_patience(self, spec, out, state):
        from procibattle import cards
        rules = out["rules"] = table.patience_rules(spec)
        if state is None and not int(spec["seed"]) and (spec.get("patience") or {}).get("fair", True):
            first = out["seed"]
            for k in range(24):                 # a deal that's known to come out, if one is soon found
                yield 0.02 + 0.4 * k / 24, "Shuffling until it can be won"
                if P.solve(rules, first + k) is not None:
                    out["seed"] = first + k
                    break
        yield 0.45, "Painting the cards (only the first time)"
        style, back = self.st["suits"], int(self.st["back"])
        img, out["info"] = _cached(("table-deck", style, back, 96), lambda: cards.deck_sheet(
            96, style, figures=True, back_seed=back))
        out["deck"] = Tex(img)

    def _make_duel(self, spec, out, state):
        part = spec.get("duel") or {}
        out["lib"], out["art"] = self.lib, {}
        own = table.start_deck(self.st) if self.together else self.deck
        out["deck"], out["foe_deck"] = dict(part.get("deck") or own), table.foe_deck(self.st, spec)
        need = self._needed(list(out["deck"]) + list(out["foe_deck"]))
        for i, k in enumerate(need):
            yield 0.05 + 0.85 * i / len(need), f"Painting {self.lib[k]['name']} (only the first time)"
            out["art"][k] = self.picture(k)
        out["back"] = self.picture(None)

    def _needed(self, ids):
        """Cards, and those that they summon, and so on."""
        out = []
        for k in ids:
            if k not in out:
                out.append(k)
        for k in out:                           # (it grows as it goes)
            for e in self.lib[k]["effects"]:
                if e.get("do") == "summon" and e["card"] not in out:
                    out.append(e["card"])
        return out

    def picture(self, k):
        """A card's picture. k None: the back of them all."""
        if k in self.pictures:
            return self.pictures[k]
        if k is None:
            from procibattle import cards
            back = int(self.st["back"])
            img, _ = _cached(("table-back", back), lambda: (cards.card_back(back, 120, 168), {}))
            self.pictures[k] = Tex(img)
            return self.pictures[k]
        self.pictures[k] = Tex(table.kept_card(self.lib[k]))
        return self.pictures[k]

    # ------------------------------------------------------------------ a table begins, is saved, ends
    def begin(self, made, state):
        self.made, self.queue, self.prize_text, self.touching = made, [], "", None
        self.table = TABLES[made["spec"]["kind"]](self, made["spec"], made, state)

    def begun(self, spec):
        words = {"board": "", "track": "First home wins. Throw the dice.", "patience": "",
                 "duel": "Play cards with your energy, then attack. Hold a card to read it."}[spec["kind"]]
        self.opening(spec, words or spec["name"])
        self.scripts.call("on_table", self, spec)

    def call(self, hook, *args):
        """Calls a script's hook once the rules have settled (a hook may change them)."""
        self.queue.append((hook, args))

    @property
    def over(self):
        return self.table is not None and self.table.result is not None and self.after <= 0

    after = 0.0                                 # a moment to see how it ended

    def ended(self, won, stars):
        self.after = 1.4
        if won:
            self.play("level_up", 0.7)
            self.rumble("success")
            if not self.together:
                self._prize(self.table.spec)
            self.scripts.call("on_table_won", self, stars)
            self.won(stars)
        else:
            self.play("fail", 0.7)
            self.rumble("fail")
            self.scripts.call("on_lost", self)
        self.save()

    def snapshot(self):
        if self.table is None or self.table.result is not None:
            return None
        return dict(self.table.snapshot(), seed=self.made["seed"], key=self._key(self.index))

    def _key(self, k):
        """What a saved table depends on: it's no use once the table's rules are changed."""
        spec = self.list()[k]
        return f"{spec['kind']} {sorted((spec.get(spec['kind']) or {}).items(), key=str)}"

    def fits(self, k, state):
        return state.get("key") == self._key(k)

    def note(self):
        if self.table is not None and self.table.result is None and self.state == "play":
            return self.list()[self.index]["name"]
        return f"{len(self.stars)} of {len(self.list())} tables won"

    # ------------------------------------------------------------------ with friends
    party_turns = True

    def party_stages(self):
        return [k for k, m in enumerate(self.list()) if m["kind"] != "patience"]

    def party_set(self, choice, who):
        """Who sits where: the next one begins each time, and whoever there's no room for watches."""
        spec = self.list()[choice["stage"]]
        n = int(table.track_rules(spec)["players"]) if spec["kind"] == "track" else 2
        first = self.party.no % len(who)
        sit = (who[first:] + who[:first])[:n]
        return {"seats": sit + [None] * (n - len(sit))}

    def party_check(self, deal):
        spec = self.list()[deal["stage"]]
        n = int(table.track_rules(spec)["players"]) if spec["kind"] == "track" else 2
        if len(deal["seats"]) != n or any(w is not None and type(w) is not int for w in deal["seats"]):
            raise ValueError("nobody can sit like that")

    def party_left(self, who):
        super().party_left(who)
        t = self.table
        if t is not None:
            for p in [p for p, w in t.seats.items() if w == who]:
                t.seats[p] = None
                self.say(f"{self.party.names[who]} has left. The computer plays on.", 4.0)

    def party_back(self, who):
        if self.table is not None and who == self.party.me:
            self.table.asked = None

    # ------------------------------------------------------------------ playing
    def _down(self, f):
        if self.touching is None and self.table is not None:
            self.touching = f.id
            self.table.press(f.x, f.y)

    def _move(self, f):
        if f.id == self.touching:
            self.table.drag(f.x, f.y)

    def _up(self, f):
        if f.id != self.touching:
            return
        self.touching = None
        if getattr(f, "cancelled", False):
            self.table.cancel()
            return
        tap = math.hypot(f.dx, f.dy) < 10 * self.pad.scale
        self.table.release(f.x, f.y, tap)

    def controls(self, dt):
        k = self.keys
        if k.tap("u"):
            self.table.undo()
        if k.tap("h") and self.table.hints:
            self.table.hint()
        if k.tap("space"):
            self.table.go()

    def step(self, dt):
        self.after -= dt
        if self.held:
            return
        self.table.step(dt)
        while self.queue:
            hook, args = self.queue.pop(0)
            self.scripts.call(hook, self, *args)
        self.scripts.call("on_update", self, dt)

    def let_go(self):
        t = self.table
        if t is not None and getattr(t, "chosen", None) is not None:
            t.chosen = None
            return True
        return False

    # ------------------------------------------------------------------ drawing
    def draw_world(self, f):
        scene.clear(CLOTH[table.look_of(self.table.spec)] + (1,))

    def hud(self, f):
        t, k = self.table, max(1.0, self.pad.scale)
        dl = imgui.get_background_draw_list()
        r, g, b = CLOTH[table.look_of(t.spec)]
        dl.add_rect_filled((0, 0), (f.width, f.height), _col(r, g, b))
        dl.add_rect_filled_multi_color((0, 0), (f.width, f.height * 0.5), _col(0, 0, 0, 0.35), _col(0, 0, 0, 0.35),
                                       _col(0, 0, 0, 0), _col(0, 0, 0, 0))
        top = self._bar(f, k)
        self._top = top
        t.k = k
        t.area = (6 * k, top + 4 * k, f.width - 6 * k, f.height - 6 * k)
        t.draw(dl, f)
        self.words(f, None if t.spec["kind"] != "duel" else top + (f.height - top) * 0.02)

    def _bar(self, f, k):
        """The row along the top: the menu, the table's buttons and how it stands. How far down it goes."""
        t = self.table
        imgui.set_next_window_pos((0, 0), imgui.Cond_.always)
        imgui.set_next_window_size((f.width, 0))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("##tablebar", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_saved_settings | imgui.WindowFlags_.no_bring_to_front_on_focus)
        if imgui.button("Menu"):
            self.menu_open = True
        for label, what, on in t.buttons():
            imgui.same_line()
            imgui.begin_disabled(not on or self.menu_open or self.over)
            if imgui.button(label):
                what()
            imgui.end_disabled()
        note = t.note()
        text = t.spec["name"] + (f"   {note}" if note else "")
        if t.spec["kind"] == "board" and t.result is None:
            whose = t.who(t.g.turn)
            text += "   " + ("Your move" if whose == "You" else f"{whose} is thinking" if not t.mine() and
                             (t.party is None or t.seats[t.g.turn] is None)
                             else f"{whose} to move")
        imgui.same_line()
        imgui.align_text_to_frame_padding()
        room = f.width - imgui.get_cursor_pos_x() - 8
        while len(text) > 4 and imgui.calc_text_size(text)[0] > room:
            text = text[:-1]
        imgui.text_unformatted(text)
        h = imgui.get_window_height()
        imgui.end()
        return h

    def ending(self, f):
        won, stars, words = self.table.result
        self.centred(f, ("Well played" if won else "Not this time") + "###end", 360)
        if won:
            stages.star_row(stars, size=14 * self.pad.scale)
        imgui.text_wrapped(words)
        if self.prize_text:
            imgui.text_colored((1, 0.85, 0.4, 1), self.prize_text)
        self.end_buttons(won)
        imgui.end()

    # ------------------------------------------------------------------ the deck
    @property
    def builds(self):
        """Whether the player has a deck to change: a duel's to be played with it, and the project lets them."""
        return bool(self.st["build"]) and sum(self.have.values()) > 0 and any(
            m["kind"] == "duel" and not (m.get("duel") or {}).get("deck") for m in self.list())

    def extras(self, f):
        if self.builds:
            imgui.separator()
            if imgui.button(f"Your deck ({sum(self.deck.values())} cards)", (-1, 42 * self.pad.scale)):
                self.decking = True

    def title_screen(self, f):
        if self.decking and self.state == "stages":
            self.deck_screen(f)
        else:
            super().title_screen(f)

    def deck_screen(self, f):
        """The player's cards: what's in the deck, and what could be."""
        scene.clear(self.BACK)
        self.ui.new_frame(f)
        k = self.pad.scale
        wide = f.width > f.height
        w = f.width * (0.62 if wide else 0.96)
        h = f.height * (0.92 if wide else 0.6)
        imgui.set_next_window_pos((f.width * 0.03 if wide else f.width * 0.02, f.height * 0.04))
        imgui.set_next_window_size((w, h))
        imgui.begin("Your deck###deck", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)
        n = sum(self.deck.values())
        imgui.text(f"{n} cards, and no fewer than {self.deck_least}")
        imgui.same_line(w - 110 * k)
        if imgui.button("Done", (90 * k, 0)) or self.keys.tap("escape"):
            self.decking = False
            self.save()
        imgui.separator()
        imgui.begin_child("##cards", (0, 0))
        order = sorted(self.have, key=lambda c: (self.lib[c]["cost"], self.lib[c]["name"]))
        if self.read not in order:
            self.read = order[0] if order else None
        for c in order:
            card, got = self.lib[c], self.deck.get(c, 0)
            imgui.begin_disabled(not got or n <= self.deck_least)
            if imgui.button(f"-##{c}", (30 * k, 0)):
                self.swap(c, -1)
                self.read = c
                self.play("card_flip", 0.4, 0.9)
            imgui.end_disabled()
            imgui.same_line()
            imgui.begin_disabled(got >= self.have[c])
            if imgui.button(f"+##{c}", (30 * k, 0)):
                self.swap(c, 1)
                self.read = c
                self.play("card_flip", 0.4, 1.1)
            imgui.end_disabled()
            imgui.same_line()
            stats = f"  {card['attack']}/{card['health']}" if card["kind"] == "creature" else f"  {card['kind']}"
            if imgui.selectable(f"{got} of {self.have[c]}   ({card['cost']}) {card['name']}{stats}##row{c}",
                                self.read == c):
                self.read = c
        imgui.end_child()
        imgui.end()
        if self.read is not None:
            size = min(f.width * 0.28, f.height * 0.52) if wide else min(f.width * 0.42, f.height * 0.24)
            at = (f.width * 0.825, f.height * 0.45) if wide else (f.width * 0.5, f.height * 0.82)
            read_card(imgui.get_background_draw_list(), self.lib, self.picture(self.read), self.read, *at, size, k)
        self.ui.render()

    def stopped(self):
        if self.table is not None:
            self.table.stopped()


def play(project, title=None):
    """Runs a card and board game project in a window until it closes."""
    stages.play(Tables, project, title)
