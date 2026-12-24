"""Board games from a description: say how big the board is, what the pieces are and how they move, and what wins;
get the legal moves, the winner and a computer to play against. No window, no numpy.

    from procibattle import tablegames as T
    g = T.BoardGame(T.RULES["chess"])         # or a dict of your own: see DEFAULTS
    g.play(g.moves()[0])                      # a Move: src, dst, taken (cells), extra
    g.play(T.think(g, "steady"))              # the computer's move
    g.winner()                                # None, 0 (a draw), 1 or 2

Two families, by "rules":

- "move": pieces stand on the board and move. "pieces" is {letter: {...}}, "setup" the rows of the board from the
  far side, player 1's pieces in capitals (at the bottom, moving up) and player 2's in small letters, "." for
  empty squares and "#" for holes. A piece has "steps", each a dict:
      dirs     a name from DIRS, or [[right, forward], ...] of your own (a knight's leap is [1, 2] and so on)
      range    how many times over it may go that way: 1, 2, 3..., or 0 for as far as it's clear
      take     "yes" (may take what it lands on), "never", "only" (moves there only to take), "jump" (hops over an
               enemy next to it, or further on with a range, and takes it)
      first    a longer range for the piece's first move
      passing  takes a piece that has just gone past on such a first move
  and "royal" (lose it and lose the game), "promote" (the letter it becomes on the far row), "castles" (on the
  royal: "king"; on what it castles with: "rook"), "value" (worked out from its moves if it isn't given).
- "place": players put a stone down in turn: "line" (so many in a row wins), "flip" (stones caught between two of
  yours turn over; most wins), "gravity" (stones fall to the bottom).

TrackGame is the other sort: a path of spaces, dice, and tokens racing home (see DEFAULTS_TRACK).
"""

import random
import time
from collections import namedtuple

Move = namedtuple("Move", "src dst taken extra")
PASS = Move(None, None, (), None)

_STRAIGHT = [[1, 0], [-1, 0], [0, 1], [0, -1]]
_DIAGONAL = [[1, 1], [-1, 1], [1, -1], [-1, -1]]
DIRS = {"straight": _STRAIGHT, "diagonal": _DIAGONAL, "all": _STRAIGHT + _DIAGONAL, "forward": [[0, 1]],
        "backward": [[0, -1]], "sideways": [[1, 0], [-1, 0]], "diagonal_forward": [[1, 1], [-1, 1]],
        "diagonal_back": [[1, -1], [-1, -1]],
        "knight": [[1, 2], [2, 1], [2, -1], [1, -2], [-1, -2], [-2, -1], [-2, 1], [-1, 2]]}
TAKES = ("yes", "never", "only", "jump")
GOALS = ("take", "reach")
SKILLS = {"easy": (1, 0.35), "steady": (2, 0.06), "sharp": (4, 0.0)}      # how far it looks, how often it slips
ROYAL = 100000

DEFAULTS = {
    "rules": "move", "cols": 8, "rows": 8, "holes": [],         # holes: [[column, row from the top], ...]
    # move:
    "pieces": {}, "setup": [], "goal": "take",                  # goal: take them all (or the royal), or reach
    "marks": [],                                # cells to reach ([[column, row], ...]); none: the far row
    "forced": False, "most": False,             # taking is compulsory; and it must be the move that takes most
    "chain": True,                              # a jump may carry on into another
    "sandwich": False,                          # a piece caught between two enemies, along or across, is taken (a
                                                # royal only with an enemy, a hole or the edge on every side)
    "check": False,                             # a royal may not be left where it can be taken (mate wins)
    "stuck": "lose",                            # with no move: "lose" or "draw"
    # place:
    "line": 0, "flip": False, "gravity": False,
}


def _step(dirs, reach=1, take="yes", **kw):
    return dict({"dirs": dirs, "range": reach, "take": take}, **kw)


CHESS_PIECES = {
    "P": {"name": "Pawn", "art": "pawn", "promote": "Q",
          "steps": [_step("forward", 1, "never", first=2), _step("diagonal_forward", 1, "only", passing=True)]},
    "R": {"name": "Rook", "art": "rook", "castles": "rook", "steps": [_step("straight", 0)]},
    "N": {"name": "Knight", "art": "knight", "steps": [_step("knight")]},
    "B": {"name": "Bishop", "art": "bishop", "steps": [_step("diagonal", 0)]},
    "Q": {"name": "Queen", "art": "queen", "steps": [_step("all", 0)]},
    "K": {"name": "King", "art": "king", "royal": True, "castles": "king", "steps": [_step("all")]},
}


def _men(rows, cols, deep):
    """Draughtsmen on the dark squares, deep rows a side."""
    out = []
    for r in range(rows):
        ch = "m" if r < deep else "M" if r >= rows - deep else "."
        out.append("".join(ch if (r + c) % 2 else "." for c in range(cols)))
    return out


def _draughts(n, flying):
    far = 0 if flying else 1
    men = [_step("diagonal_forward", 1, "never"), _step("diagonal" if flying else "diagonal_forward", 1, "jump")]
    return {"cols": n, "rows": n, "setup": _men(n, n, n // 2 - 1), "forced": True, "most": flying, "pieces": {
        "M": {"name": "Man", "art": "man", "promote": "K", "steps": men},
        "K": {"name": "King", "art": "crowned",
              "steps": [_step("diagonal", far, "never"), _step("diagonal", far, "jump")]}}}


RULES = {
    "chess": {"pieces": CHESS_PIECES, "check": True, "stuck": "draw",
              "setup": ["rnbqkbnr", "pppppppp"] + ["........"] * 4 + ["PPPPPPPP", "RNBQKBNR"]},
    "small_chess": {"cols": 5, "rows": 6, "pieces": CHESS_PIECES, "check": True, "stuck": "draw",
                    "setup": ["kqbnr", "ppppp", ".....", ".....", "PPPPP", "RNBQK"]},
    "draughts": _draughts(8, False),
    "long_draughts": _draughts(10, True),
    "breakthrough": {"goal": "reach", "setup": ["pppppppp"] * 2 + ["........"] * 4 + ["PPPPPPPP"] * 2, "pieces": {
        "P": {"name": "Runner", "art": "man",
              "steps": [_step("forward", 1, "never"), _step("diagonal_forward")]}}},
    # the king starts in the middle with his guard, and runs for a corner; everyone moves like a rook
    "kings_table": {"cols": 9, "rows": 9, "goal": "reach", "sandwich": True,
                    "marks": [[0, 0], [8, 0], [0, 8], [8, 8]], "setup": [
                        "...ppp...", "....p....", "....G....", "p...G...p", "ppGGKGGpp", "p...G...p", "....G....",
                        "....p....", "...ppp..."], "pieces": {
                        "K": {"name": "King", "art": "king", "royal": True, "steps": [_step("straight", 0, "never")]},
                        "G": {"name": "Guard", "art": "pawn", "steps": [_step("straight", 0, "never")]},
                        "P": {"name": "Raider", "art": "pawn", "steps": [_step("straight", 0, "never")]}}},
    "reversi": {"rules": "place", "flip": True},
    "four": {"rules": "place", "cols": 7, "rows": 6, "line": 4, "gravity": True},
    "five": {"rules": "place", "cols": 13, "rows": 13, "line": 5},
    "noughts": {"rules": "place", "cols": 3, "rows": 3, "line": 3},
}
RULE_NAMES = {"chess": "Chess", "small_chess": "Small chess", "draughts": "Draughts",
              "long_draughts": "Long draughts (10 x 10, flying kings)", "breakthrough": "Breakthrough",
              "kings_table": "King's table", "reversi": "Reversi", "four": "Four in a row", "five": "Five in a row",
              "noughts": "Noughts and crosses"}


def full(rules):
    """A copy of a description with everything it leaves out filled in."""
    out = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)
           for k, v in DEFAULTS.items()}
    out.update(rules)
    return out


def _dirs(d):
    if isinstance(d, str):
        if d not in DIRS:
            raise ValueError(f"no way of moving called {d!r}: use one of {sorted(DIRS)}, or [[right, forward], ...]")
        return [tuple(v) for v in DIRS[d]]
    out = [(int(a), int(b)) for a, b in d]
    if (0, 0) in out or not out:
        raise ValueError("a step has to go somewhere: [0, 0] doesn't")
    return out


class _Table:
    """A description worked out once and shared by every position of its game: where each piece could go from each
    cell of an empty board, what the cells are worth, and the lines through them."""

    def __init__(self, rules):
        self.rules = r = full(rules)
        self.cols, self.rows = int(r["cols"]), int(r["rows"])
        if not 3 <= self.cols <= 20 or not 3 <= self.rows <= 20:
            raise ValueError("a board is 3 to 20 cells each way")
        if r["rules"] not in ("move", "place"):
            raise ValueError("rules should be move or place")
        self.n = self.cols * self.rows
        self.hole = [False] * self.n
        for c, w in r["holes"]:
            if self.inside(c, w):
                self.hole[w * self.cols + c] = True
        self.start = [0] * self.n
        (self._moving if r["rules"] == "move" else self._placing)(r)

    def inside(self, c, r):
        return 0 <= c < self.cols and 0 <= r < self.rows

    def _ray(self, cell, d, reach):
        """The cells one after another from a cell, going d, until the edge or a hole."""
        out, (c, r) = [], (cell % self.cols, cell // self.cols)
        while reach == 0 or len(out) < reach:
            c, r = c + d[0], r + d[1]
            if not self.inside(c, r) or self.hole[r * self.cols + c]:
                break
            out.append(r * self.cols + c)
        return tuple(out)

    # ---- moving
    def _moving(self, r):
        if not r["pieces"]:
            raise ValueError("a game of moving needs pieces")
        if r["goal"] not in GOALS or r["stuck"] not in ("lose", "draw"):
            raise ValueError(f"goal should be one of {GOALS}, and stuck lose or draw")
        self.letters = [None] + list(r["pieces"])
        self.code = {k: i for i, k in enumerate(self.letters) if k}
        for k, p in r["pieces"].items():
            if len(k) != 1 or k != k.upper() or not k.isalpha():
                raise ValueError(f"a piece's letter is one capital, not {k!r}")
            if not p.get("steps"):
                raise ValueError(f"{p.get('name', k)} has no steps: it could never move")
            if p.get("promote") and p["promote"] not in r["pieces"]:
                raise ValueError(f"{p.get('name', k)} is to become {p['promote']!r}, which isn't a piece")
        if len(r["setup"]) != self.rows or any(len(row) != self.cols for row in r["setup"]):
            raise ValueError(f"the setup should be {self.rows} rows of {self.cols}")
        for y, row in enumerate(r["setup"]):
            for x, ch in enumerate(row):
                if ch == "#":
                    self.hole[y * self.cols + x] = True
                elif ch != ".":
                    if ch.upper() not in self.code:
                        raise ValueError(f"{ch!r} in the setup isn't a piece")
                    if self.hole[y * self.cols + x]:
                        raise ValueError(f"a piece stands in a hole at column {x + 1}, row {y + 1}")
                    self.start[y * self.cols + x] = self.code[ch.upper()] * (1 if ch.isupper() else -1)
        for side in (1, -1):
            if not any(v * side > 0 for v in self.start):
                raise ValueError(f"player {1 if side > 0 else 2} has no pieces")
        k = len(self.letters)
        ps = [None] + [r["pieces"][x] for x in self.letters[1:]]
        self.royal = [False] + [bool(p.get("royal")) for p in ps[1:]]
        self.promote = [0] + [self.code.get(p.get("promote"), 0) for p in ps[1:]]
        self.king = [False] + [p.get("castles") == "king" for p in ps[1:]]
        self.rook = [False] + [p.get("castles") == "rook" for p in ps[1:]]
        self.castling = any(self.king) and any(self.rook)
        self.level = ROYAL * sum((v > 0) - (v < 0) for v in self.start if self.royal[abs(v)])
        self.royals = {s: any(v * s > 0 and self.royal[abs(v)] for v in self.start) for s in (1, -1)}
        self.jumps = any(s.get("take") == "jump" for p in ps[1:] for s in p["steps"])
        # go[side][piece][cell]: (rays, rays only if fresh, rays only to take, jumping rays, passing rays)
        self.go = {}
        for side in (1, -1):
            table = [None]
            for i in range(1, k):
                table.append([self._from(ps[i]["steps"], cell, side) for cell in range(self.n)])
            self.go[side] = table
        self.far = {1: frozenset(range(self.cols)), -1: frozenset(range(self.n - self.cols, self.n))}
        self.home = {s: self.far[s] for s in (1, -1)}
        if r["marks"]:
            cells = frozenset(y * self.cols + x for x, y in r["marks"] if self.inside(x, y))
            self.home = {1: cells, -1: cells}
        self.reach = r["goal"] == "reach"
        self._values(ps)

    def _from(self, steps, cell, side):
        both, take, never, first, jump = [], [], [], [], []
        passing = []
        for s in steps:
            kind = s.get("take", "yes")
            if kind not in TAKES:
                raise ValueError(f"take should be one of {TAKES}, not {kind!r}")
            reach, longer = int(s.get("range", 1)), int(s.get("first", 0) or 0)
            for a, b in _dirs(s["dirs"]):
                d = (a, -b * side) if side > 0 else (-a, b)
                if kind == "jump":
                    ray = self._ray(cell, d, 0)
                    if len(ray) > 1:
                        jump.append((ray, reach))
                    continue
                ray = self._ray(cell, d, reach)
                if ray:
                    {"yes": both, "only": take, "never": never}[kind].append(ray)
                    if s.get("passing"):
                        passing += ray
                if longer > reach > 0:
                    more = self._ray(cell, d, longer)
                    if len(more) > len(ray):
                        first.append((more, len(ray), kind))
        return tuple(both), tuple(take), tuple(never), tuple(first), tuple(jump), frozenset(passing)

    def _values(self, ps):
        """What a piece is worth (from how far it goes on an empty board, if nobody says), and where it's best."""
        cells = [c for c in range(self.n) if not self.hole[c]]
        own = [0.0]
        for i, p in enumerate(ps[1:], 1):
            if p.get("value"):
                own.append(float(p["value"]) * 100)
                continue
            total = 0.0
            for c in cells:
                both, take, never, _, jump, _ = self.go[1][i][c]
                total += sum(len(r) for r in both) + 0.6 * sum(len(r) for r in take)
                total += 0.4 * sum(len(r) for r in never)
                total += sum(0.8 * (min(len(r), n) if n else len(r)) for r, n in jump)
            own.append(100 * (0.35 + 0.36 * total / max(1, len(cells))))
        for i, to in enumerate(self.promote):           # what it may become is worth something already
            if to and not ps[i].get("value"):
                own[i] = min(own[i] + 0.04 * own[to], 0.9 * own[to])
        self.worth = [0.0] + [ROYAL if self.royal[i] else own[i] for i in range(1, len(own))]
        self.point = {1: [None], -1: [None]}            # a piece's worth on each cell
        mx, my = (self.cols - 1) / 2, (self.rows - 1) / 2
        guarded = self.rules["check"] or not self.reach
        for i in range(1, len(own)):
            for side in (1, -1):
                table = []
                for c in range(self.n):
                    x, y = c % self.cols, c // self.cols
                    mid = 1.0 - (abs(x - mx) / max(1, mx) + abs(y - my) / max(1, my)) / 2
                    up = (self.rows - 1 - y if side > 0 else y) / (self.rows - 1)
                    v = self.worth[i]
                    if self.royal[i] and guarded:
                        v -= 30 * up + 12 * mid         # a king stays at home
                    elif self.reach and (not self.royals[side] or self.royal[i]) and not self.rules["marks"]:
                        v += 60 * up * up + 6 * mid
                    else:
                        v += 0.12 * own[i] ** 0.5 * 10 * mid
                        v += (14 if self.jumps else 30) * up * up if self.promote[i] else 0
                    table.append(v)
                self.point[side].append(table)

    # ---- placing
    def _placing(self, r):
        self.line, self.flip, self.gravity = int(r["line"]), bool(r["flip"]), bool(r["gravity"])
        if not self.line and not self.flip:
            raise ValueError("a game of placing stones is won by a line, or by flipping")
        if self.line and self.flip:
            raise ValueError("a game of placing stones is won by a line or by flipping, not both")
        if self.line and not 3 <= self.line <= max(self.cols, self.rows):
            raise ValueError("a line is 3 or more, and has to fit on the board")
        cells = [c for c in range(self.n) if not self.hole[c]]
        if self.flip:
            if self.gravity:
                raise ValueError("stones can't both fall and flip")
            c, w = self.cols // 2, self.rows // 2
            four = [(w - 1) * self.cols + c - 1, (w - 1) * self.cols + c, w * self.cols + c - 1, w * self.cols + c]
            if any(self.hole[k] for k in four):
                raise ValueError("the four cells in the middle hold the first stones: no holes there")
            self.start[four[1]] = self.start[four[2]] = 1
            self.start[four[0]] = self.start[four[3]] = -1
            around = _dirs("all")
            self.rays = [[t for t in (self._ray(k, d, 0) for d in around) if len(t) > 1] if not self.hole[k] else []
                         for k in range(self.n)]
            self.weight = [0.0] * self.n
            corners = []
            for k in cells:
                loose = sum(1 for d in ((1, 0), (0, 1), (1, 1), (1, -1))
                            if self._ray(k, d, 1) and self._ray(k, (-d[0], -d[1]), 1))
                self.weight[k] = (30.0, 6.0, 3.0, 1.5, 1.0)[loose]
                if loose == 0:
                    corners.append(k)
            for k in corners:
                for d in around:
                    for t in self._ray(k, d, 1):
                        self.weight[t] = -9.0 if d[0] and d[1] else -4.0
            return
        self.windows, self.through = [], [[] for _ in range(self.n)]
        for k in cells:
            for d in ((1, 0), (0, 1), (1, 1), (1, -1)):
                ray = (k,) + self._ray(k, d, self.line - 1)
                if len(ray) == self.line:
                    for c in ray:
                        self.through[c].append(len(self.windows))
                    self.windows.append(ray)
        if not self.windows:
            raise ValueError("no line of that length fits between the holes")
        # near[cell]: the cells within two (on a big board only those next to the stones are worth a thought)
        self.near = [[b * self.cols + a for b in range(k // self.cols - 2, k // self.cols + 3)
                      for a in range(k % self.cols - 2, k % self.cols + 3)
                      if self.inside(a, b) and not self.hole[b * self.cols + a]] for k in range(self.n)]
        self.price = [0.0] + [float(4 ** (i - 1)) for i in range(1, self.line)] + [ROYAL * 1.0]


class BoardGame:
    """A game on a board, from a description (see the module doc). turn is 1 or 2; board a list of cells row by row
    from the far side: 0 for empty, else a piece's number, negative for player 2 (piece(cell) names it)."""

    def __init__(self, rules, _table=None):
        t = self.t = _table or _Table(rules)
        self.board, self.turn = list(t.start), 1
        self.fresh = sum(1 << c for c, v in enumerate(t.start) if v)       # cells nothing has moved from or to
        self.passed = None                     # (cell gone past, cell of the piece that did) on a long first move
        self.quiet, self.last, self.moves_made = 0, None, 0
        self.seen = {}                         # positions met, for a draw by going round in circles
        self._over, self._legal = None, None
        self.count = None
        if t.rules["rules"] == "place" and t.line:
            self.count = [0] * len(t.windows)  # +n: n of player 1's and none of 2's; None: both
            self.score_ = 0.0
        elif t.rules["rules"] == "move":
            self.score_ = self._score()
        else:
            self.score_ = 0.0
        self._note()

    def _score(self):
        """Player 1's pieces' worth less player 2's; about nothing at the start, whoever has the royals."""
        t = self.t
        return sum(t.point[1 if v > 0 else -1][abs(v)][c] * (1 if v > 0 else -1)
                   for c, v in enumerate(self.board) if v) - t.level

    # ---- looking
    @property
    def rules(self):
        return self.t.rules

    @property
    def cols(self):
        return self.t.cols

    @property
    def rows(self):
        return self.t.rows

    def cell(self, c, r):
        """The number of a cell from its column and row, or None off the board or in a hole."""
        if not self.t.inside(c, r) or self.t.hole[r * self.t.cols + c]:
            return None
        return r * self.t.cols + c

    def piece(self, cell):
        """(player, letter) of what's on a cell (letter "" for a stone), or None."""
        v = self.board[cell]
        if not v:
            return None
        return (1 if v > 0 else 2, self.t.letters[abs(v)] if self.t.rules["rules"] == "move" else "")

    def left(self, player):
        """How many pieces a player has on the board."""
        s = 1 if player == 1 else -1
        return sum(1 for v in self.board if v * s > 0)

    def copy(self):
        g = self._bare()
        g.seen, g._over, g._legal = dict(self.seen), self._over, self._legal
        return g

    def _bare(self):
        """A copy for looking ahead: positions met aren't kept."""
        g = BoardGame.__new__(BoardGame)
        g.t, g.board, g.turn, g.fresh, g.passed = self.t, self.board[:], self.turn, self.fresh, self.passed
        g.quiet, g.last, g.moves_made, g.score_ = self.quiet, self.last, self.moves_made, self.score_
        g.count = self.count[:] if self.count is not None else None
        g.seen, g._over, g._legal = None, None, None
        return g

    # ---- moves
    def moves(self):
        """The legal moves of the player whose turn it is ([PASS] where there's nothing to flip)."""
        if self._legal is not None:
            return self._legal
        if self.winner() is not None:
            return []
        return self._legal

    def _find(self):
        t = self.t
        if t.rules["rules"] == "place":
            return self._places()
        out = self._steps()
        if t.rules["check"]:
            out = [m for m in out if not self._leaves_open(m)]
        return out

    def _places(self):
        t, b = self.t, self.board
        if t.flip:
            me = 1 if self.turn == 1 else -1
            out = []
            for k in range(t.n):
                if b[k] or t.hole[k]:
                    continue
                turned = []
                for ray in t.rays[k]:
                    if b[ray[0]] != -me:
                        continue
                    for i, c in enumerate(ray):
                        if b[c] != -me:
                            if b[c] == me:
                                turned.extend(ray[:i])
                            break
                if turned:
                    out.append(Move(None, k, tuple(turned), None))
            return out or [PASS]
        if t.gravity:
            low = t.n - t.cols
            return [Move(None, k, (), None) for k in range(t.n) if not b[k] and not t.hole[k]
                    and (k >= low or b[k + t.cols] or t.hole[k + t.cols])]
        return [Move(None, k, (), None) for k in range(t.n) if not b[k] and not t.hole[k]]

    def _steps(self, only_taking=False):
        """Every move by the pieces' steps (a royal may be left open to be taken)."""
        t, b, r = self.t, self.board, self.t.rules
        me = 1 if self.turn == 1 else -1
        go = t.go[me]
        quiet, taking = [], []
        for src, v in enumerate(b):
            if v * me <= 0:
                continue
            kind = v * me
            both, take, never, first, jump, passing = go[kind][src]
            for ray in both:
                for c in ray:
                    w = b[c]
                    if w:
                        if w * me < 0:
                            taking.append(Move(src, c, (c,), None))
                        break
                    quiet.append(Move(src, c, (), None))
            for ray in take:
                for c in ray:
                    if b[c]:
                        if b[c] * me < 0:
                            taking.append(Move(src, c, (c,), None))
                        break
            for ray in never:
                for c in ray:
                    if b[c]:
                        break
                    quiet.append(Move(src, c, (), None))
            if first and self.fresh >> src & 1:
                for ray, had, how in first:
                    for i, c in enumerate(ray):
                        if b[c]:
                            if i >= had and how != "never" and b[c] * me < 0:
                                taking.append(Move(src, c, (c,), None))
                            break
                        if i >= had and how != "only":
                            quiet.append(Move(src, c, (), ("past", ray[i - 1])))
            if passing and self.passed is not None and self.passed[0] in passing:
                c, stands = self.passed
                if not b[c] and b[stands] * me < 0:
                    taking.append(Move(src, c, (stands,), None))
            if jump:
                self._jumps(src, src, kind, me, (), (), taking)
            if t.castling and t.king[kind] and self.fresh >> src & 1 and not only_taking:
                self._castles(src, me, quiet)
        if only_taking or r["forced"] and taking:
            if r["most"] and taking:
                n = max(len(m.taken) for m in taking)
                taking = [m for m in taking if len(m.taken) == n]
            return taking
        return taking + quiet

    def _jumps(self, src, at, kind, me, taken, path, out):
        """The hops from a cell, each carried on as far as it goes."""
        t, b = self.t, self.board
        more = False
        for ray, reach in t.go[me][kind][at][4]:
            i, n = 0, len(ray)
            while i < n - 1 and (not b[ray[i]] or ray[i] == src) and (reach == 0 or i < reach - 1):
                i += 1
            over = ray[i]
            if b[over] * me >= 0 or over in taken:
                continue
            for k in range(i + 1, n if reach == 0 else min(n, i + 2)):
                c = ray[k]
                if b[c] and c != src:
                    break
                more = True
                got = taken + (over,)
                if not t.rules["chain"] or not self._jumps(src, c, kind, me, got, path + (c,), out):
                    out.append(Move(src, c, got, ("path",) + path + (c,)))
        return more

    def _castles(self, src, me, out):
        t, b = self.t, self.board
        for d in (1, -1):
            c, gap = src + d, 0
            row = src // t.cols
            while c // t.cols == row and 0 <= c < t.n and not b[c] and not t.hole[c]:
                c, gap = c + d, gap + 1
            if (gap < 2 or c // t.cols != row or not 0 <= c < t.n or b[c] * me <= 0 or not t.rook[b[c] * me]
                    or not self.fresh >> c & 1):
                continue
            if t.rules["check"] and self.seen is not None:
                if any(self._open_at(src, x) for x in (src, src + d)):
                    continue
            out.append(Move(src, src + 2 * d, (), ("castle", c, src + d)))

    def _open_at(self, src, c):
        """Whether the royal on src could be taken if it stood on c."""
        g = self._bare()
        if c != src:
            g.board[c], g.board[src] = g.board[src], 0
        g.turn, g.passed = 3 - g.turn, None
        return any(c in m.taken for m in g._steps(True))

    def _leaves_open(self, m):
        g = self._bare()
        g._do(m)
        return g._royal_taken_by_mover()

    def _royal_taken_by_mover(self):
        t, me = self.t, 1 if self.turn == 1 else -1
        royal = {c for c, v in enumerate(self.board) if v * me < 0 and t.royal[abs(v)]}
        return bool(royal) and any(not royal.isdisjoint(m.taken) for m in self._steps(True))

    def in_check(self):
        """Whether the player to move has a royal that could be taken now."""
        if self.t.rules["rules"] != "move":
            return False
        g = self._bare()
        g.turn, g.passed = 3 - g.turn, None
        return g._royal_taken_by_mover()

    # ---- playing
    def play(self, move):
        """Makes a move (one of moves(), or its list from to_list). Returns it."""
        m = self.find(move)
        if m is None:
            raise ValueError(f"not a legal move: {move!r}")
        self._do(m)
        self._note()
        return m

    def find(self, move):
        """The legal move equal to one given as a Move, a list, or (src, dst); None if there's none."""
        if not isinstance(move, Move):
            move = tuple(move)
            if len(move) == 2:
                return next((m for m in self.moves() if (m.src, m.dst) == move), None)
            move = Move(move[0], move[1], tuple(move[2]), tuple(move[3]) if move[3] else None)
        return move if move in self.moves() else None

    def _do(self, m):
        t, b = self.t, self.board
        me = 1 if self.turn == 1 else -1
        self.last, self.moves_made = m, self.moves_made + 1
        self.turn = 3 - self.turn
        self._legal = self._over = None
        if t.rules["rules"] == "place":
            if m.dst is None:
                return
            b[m.dst] = me
            for c in m.taken:
                b[c] = me
            if t.line:
                self._count(m.dst, me)
            return
        v = b[m.src]
        kind, point, other = v * me, t.point[me], t.point[-me]
        self.score_ -= me * point[kind][m.src]
        b[m.src] = 0
        for c in m.taken:
            self.score_ += me * other[-b[c] * me][c]
            b[c] = 0
        if t.promote[kind] and m.dst in t.far[me]:
            kind = t.promote[kind]
            v = kind * me
        b[m.dst] = v
        self.score_ += me * point[kind][m.dst]
        self.fresh &= ~(1 << m.src | 1 << m.dst)
        self.passed = None
        if m.extra is not None:
            if m.extra[0] == "castle":
                _, a, z = m.extra
                self.score_ += me * (point[b[a] * me][z] - point[b[a] * me][a])
                b[z], b[a] = b[a], 0
                self.fresh &= ~(1 << a | 1 << z)
            elif m.extra[0] == "past":
                self.passed = (m.extra[1], m.dst)
        if t.rules["sandwich"]:
            caught = self._caught(m.dst, me)
            if caught:
                for c in caught:
                    self.score_ += me * other[-b[c] * me][c]
                    b[c] = 0
                m = self.last = m._replace(taken=m.taken + tuple(caught))
        # a draw comes from going on and on with nothing taken and no man moved up
        self.quiet = 0 if m.taken or t.promote[abs(kind)] else self.quiet + 1

    def _caught(self, at, me):
        """Enemies between the piece just moved and another of its side, along a row or a column."""
        t, b, out = self.t, self.board, []
        for dx, dy in _STRAIGHT:
            ray = t._ray(at, (dx, dy), 2)
            if not ray or b[ray[0]] * me >= 0:
                continue
            if t.royal[abs(b[ray[0]])]:
                if all(b[k[0]] * me > 0 for k in (t._ray(ray[0], d, 1) for d in _STRAIGHT) if k):
                    out.append(ray[0])
            elif len(ray) == 2 and b[ray[1]] * me > 0:
                out.append(ray[0])
        return out

    def _count(self, cell, me):
        """Counts a stone in the lines through its cell."""
        t, n, price = self.t, self.count, self.t.price
        for w in t.through[cell]:
            v = n[w]
            if v is None:
                continue
            if v * me < 0:
                self.score_ += me * price[abs(v)]
                n[w] = None
                continue
            n[w] = v + me
            self.score_ += me * (price[abs(v) + 1] - price[abs(v)])

    def _note(self):
        """Counts the position as met."""
        if self.t.rules["rules"] == "move":
            key = self.key()
            self.seen[key] = self.seen.get(key, 0) + 1

    def key(self):
        t = self.t
        fresh = tuple(c for c, v in enumerate(self.board) if v and self.fresh >> c & 1
                      and (t.king[abs(v)] or t.rook[abs(v)])) if t.castling else ()
        return hash((tuple(self.board), self.turn, self.passed, fresh))

    # ---- the end
    def winner(self):
        """None while it goes on, 0 for a draw, else the player who won."""
        if self._over is None:
            self._over = (self._end(),)
        return self._over[0]

    def _end(self):
        t, b = self.t, self.board
        if t.rules["rules"] == "place":
            if t.line:
                if abs(self.score_) >= ROYAL / 2 or self._line() is not None:
                    return 3 - self.turn
                self._legal = self._find()
                return None if self._legal else 0
            self._legal = self._find()
            if self._legal == [PASS]:
                g = self._bare()
                g.turn = 3 - g.turn
                if g._places() == [PASS]:
                    one, two = self.left(1), self.left(2)
                    return 0 if one == two else 1 if one > two else 2
            return None
        him = 3 - self.turn                     # who has just moved
        for s, p in ((1, 1), (-1, 2)):
            mine = [abs(v) for v in b if v * s > 0]
            if not mine or t.royals[s] and not any(t.royal[k] for k in mine):
                return 3 - p
        if t.reach:
            for s, p in ((1, 1), (-1, 2)):
                if any(b[c] * s > 0 and (not t.royals[s] or t.royal[abs(b[c])]) and self._may_reach(s)
                       for c in t.home[s]):
                    return p
        self._legal = self._find()
        if not self._legal:
            if t.rules["check"]:
                return him if self.in_check() else 0 if t.rules["stuck"] == "draw" else him
            return 0 if t.rules["stuck"] == "draw" else him
        if self.quiet >= 100 or self.seen is not None and self.seen.get(self.key(), 0) >= 3:
            return 0
        return None

    def _may_reach(self, side):
        """Whether a side wins by getting there: both do, unless only the other has a royal to bring home."""
        r = self.t.royals
        return r[side] or not r[-side]

    def _line(self):
        """The winning line's cells, or None."""
        for w, v in enumerate(self.count or ()):
            if v is not None and abs(v) == self.t.line:
                return self.t.windows[w]
        return None

    def line(self):
        """The cells of the line that won, or ()."""
        return self._line() or () if self.t.rules["rules"] == "place" and self.t.line else ()

    # ---- for the computer
    def value(self):
        """How good the position is for the player to move, in hundredths of a pawn or so."""
        me, t = 1 if self.turn == 1 else -1, self.t
        if t.rules["rules"] == "place" and t.flip:
            b, w = self.board, t.weight
            full_ = sum(1 for v in b if v) / max(1, t.n - sum(t.hole))
            edge = sum(w[c] * v for c, v in enumerate(b) if v)
            v = edge * 4 + (sum(b) * 60 * (full_ - 0.6) if full_ > 0.6 else -sum(b) * 2)
            return v * me + 3 * sum(1 for m in self._places() if m.dst is not None)
        v = self.score_ * me
        if t.rules["rules"] == "move" and t.reach and t.rules["marks"]:
            v += me * (self._to_marks(1) - self._to_marks(-1))
        return v

    def _to_marks(self, side):
        """How near a side is to a marked cell it wins by reaching."""
        t = self.t
        if not self._may_reach(side):
            return 0.0
        best = 0.0
        for c, v in enumerate(self.board):
            if v * side > 0 and (not t.royals[side] or t.royal[abs(v)]):
                x, y = c % t.cols, c // t.cols
                d = min(abs(x - h % t.cols) + abs(y - h // t.cols) for h in t.home[side])
                roads = 0
                if t.royal[abs(v)]:             # the open roads round a royal count for more than the distance
                    for ray in t.go[side][abs(v)][c][2] + t.go[side][abs(v)][c][0]:
                        n = next((i for i, k in enumerate(ray) if self.board[k]), len(ray))
                        roads += n > 0
                        if n and ray[n - 1] in t.home[side]:
                            roads += 4
                best = max(best, 90.0 - 6 * d + 18 * roads)
        return best

    def to_dict(self):
        """The game as plain data, for a save (from_dict carries on)."""
        return {"board": list(self.board), "turn": self.turn, "fresh": str(self.fresh),
                "passed": list(self.passed) if self.passed else None, "quiet": self.quiet,
                "moves_made": self.moves_made, "last": to_list(self.last)}

    @classmethod
    def from_dict(cls, rules, d):
        g = cls(rules)
        if len(d["board"]) != g.t.n:
            raise ValueError("the saved board is another size")
        g.board, g.turn, g.fresh = [int(v) for v in d["board"]], int(d["turn"]), int(d["fresh"])
        g.passed = tuple(d["passed"]) if d["passed"] else None
        g.quiet, g.moves_made = int(d["quiet"]), int(d["moves_made"])
        m = d.get("last")
        g.last = Move(m[0], m[1], tuple(m[2]), tuple(m[3]) if m[3] else None) if m else None
        if g.count is not None:
            g.count, g.score_ = [0] * len(g.t.windows), 0.0
            for c, v in enumerate(g.board):
                if v:
                    g._count(c, v)
        elif g.t.rules["rules"] == "move":
            g.score_ = g._score()
        g._over = g._legal = None
        g.seen = {}
        g._note()
        return g


def to_list(m):
    """A move as plain data (play() takes it back)."""
    return [m.src, m.dst, list(m.taken), list(m.extra) if m.extra else None] if m is not None else None


# --------------------------------------------------------------------------- the computer

class _Late(Exception):
    pass


def _order(g, ms):
    """Moves with the likely best first, so more of the rest can be skipped."""
    t, b = g.t, g.board
    if t.rules["rules"] == "place":
        if t.line:
            return sorted(ms, key=lambda m: -_urge(g, m.dst))
        return sorted(ms, key=lambda m: -(t.weight[m.dst] if m.dst is not None else 0))
    me = 1 if g.turn == 1 else -1
    point = t.point[me]

    def gain(m):
        k = b[m.src] * me
        v = point[k][m.dst] - point[k][m.src]
        if m.taken:
            v += sum(t.worth[abs(b[c])] for c in m.taken) * 10 - t.worth[k] * 0.1
        return -v
    return sorted(ms, key=gain)


def _urge(g, c):
    """How much a stone on a cell would make or spoil."""
    v, price = 0.0, g.t.price
    for w in g.t.through[c]:
        n = g.count[w]
        if n is not None:
            v += price[min(abs(n) + 1, g.t.line)]
    return v


def _worth_trying(g, wide=12):
    """The moves worth looking at: all of them, but on a board of lines only the most pressing cells by the stones."""
    t = g.t
    if t.rules["rules"] == "place":
        ms = g._places()
        if t.line and not t.gravity and len(ms) > wide:
            near = {c for k, v in enumerate(g.board) if v for c in t.near[k]}
            if not near:
                mid = t.n // 2 if t.rows % 2 else t.n // 2 + t.cols // 2
                return [min(ms, key=lambda m: abs(m.dst - mid))]
            ms = sorted((m for m in ms if m.dst in near), key=lambda m: -_urge(g, m.dst))[:wide]
        return ms
    return g._steps()


def _ended(g):
    """The value of a finished position for the player to move, or None: what's cheap to tell while looking ahead."""
    t = g.t
    if t.rules["rules"] == "place":
        if t.line and abs(g.score_) >= ROYAL / 2:
            return -ROYAL
        return None
    me = 1 if g.turn == 1 else -1
    if t.royals[me] and g.score_ * me < -ROYAL / 2:
        return -ROYAL                           # the royal is gone
    if t.reach:
        for s in (-me, me):
            if g._may_reach(s) and any(g.board[c] * s > 0 and (not t.royals[s] or t.royal[abs(g.board[c])])
                                       for c in t.home[s]):
                return ROYAL if s == me else -ROYAL
    return None


def _look(g, depth, a, z, end, ply):
    """The value of a position for the player to move, looking depth moves ahead (and on while pieces are taken)."""
    if time.perf_counter() > end:
        raise _Late()
    v = _ended(g)
    if v is not None:
        return v + ply if v < 0 else v - ply    # sooner is better to win, and worse to lose
    moving = g.t.rules["rules"] == "move"
    if depth <= 0:
        v = g.value()
        if not moving or depth <= (-12 if g.t.rules["forced"] else -4):
            return v
        ms = g._steps(True)
        if not ms:
            return v
        if not (g.t.rules["forced"]):           # nobody has to take: standing still is a choice too
            if v >= z:
                return v
            a = max(a, v)
            best = v
        else:
            best = -ROYAL * 2
    else:
        ms, best = _worth_trying(g), -ROYAL * 2
        if not ms:
            if not moving or g.t.rules["stuck"] == "draw":
                return 0.0
            return -ROYAL + ply
        if ms == [PASS] and g.last == PASS:
            n = sum(g.board) * (1 if g.turn == 1 else -1)
            return ROYAL / 2 * ((n > 0) - (n < 0)) + n
    for m in _order(g, ms):
        n = g._bare()
        n._do(m)
        v = -_look(n, depth - 1, -z, -a, end, ply + 1)
        if v > best:
            best = v
            if v > a:
                a = v
                if a >= z:
                    break
    return best


def think(g, skill="steady", seed=0, seconds=1.5):
    """The computer's move for whoever's turn it is, or None once the game is over. skill: one of SKILLS, or
    (moves to look ahead, the chance of an off move). It stops looking when the seconds are up, with the best it
    has found."""
    depth, slip = SKILLS[skill] if isinstance(skill, str) else skill
    ms = g.moves()
    if not ms:
        return None
    if len(ms) == 1:
        return ms[0]
    rng = random.Random(seed * 7919 + g.moves_made * 104729 + g.turn)
    if rng.random() < slip:
        return ms[rng.randrange(len(ms))]
    if g.t.rules["rules"] == "place" and g.t.line:
        some = set(_worth_trying(g))
        ms = [m for m in ms if m in some] or ms
        if not g.moves_made:
            return ms[0] if len(ms) == 1 else ms[len(ms) // 2]
    end = time.perf_counter() + seconds
    ms = _order(g, ms)
    nudge = {m: rng.random() * 6 for m in ms}           # so that it doesn't play the same game every time
    best = ms[0]
    for d in range(1, depth + 1):
        found, a = [], -ROYAL * 3
        try:
            for m in ms:
                n = g.copy()
                n._do(m)
                n._note()
                if n.t.rules["rules"] == "move" and n.seen.get(n.key(), 0) >= 2:
                    v = -20.0                  # round in circles
                elif n.t.rules["check"] and n.winner() is not None:
                    v = 0.0 if n.winner() == 0 else ROYAL
                else:
                    v = -_look(n, d - 1, -ROYAL * 3, -a + 8, end, 1)
                v += nudge[m]
                found.append((v, m))
                a = max(a, v)
        except _Late:
            if found and found[0][1] == best:           # the last best was looked at again: anything better counts
                best = max(found, key=lambda x: x[0])[1]
            break
        found.sort(key=lambda x: -x[0])
        ms, best = [m for _, m in found], found[0][1]
        if found[0][0] > ROYAL / 2:
            break
    return best


# --------------------------------------------------------------------------- a track of spaces

SPACES = {                                      # what a space may do, and whether it takes a number
    "on": ("Go on", True), "back": ("Go back", True), "to": ("Go to a space", True), "again": ("Roll again", False),
    "miss": ("Miss a turn", False), "start": ("Back to the start", False), "swap": ("Swap with the leader", False),
    "safe": ("Safe: can't be sent back", False), "card": ("Take a card", False),
}
DEFAULTS_TRACK = {
    "path": [],                                 # the spaces in order, as cells of a grid: [[column, row], ...]
    "spaces": {},                               # {"5": {"do": "on", "n": 3, "text": "A short cut!"}}: see SPACES
    "cards": [],                                # what "card" spaces draw: [{"text": "...", "do": "back", "n": 2}]
    "players": 2, "tokens": 1, "dice": 1, "sides": 6,
    "enter": 0,                                 # the throw a token needs to come on to the first space (0: any)
    "exact": True,                              # the last space needs the exact number
    "knock": True,                              # landing on somebody sends them back to the start
}


def winding(cols, rows, start_low=True):
    """A path over every cell of a grid, back and forth, from the bottom row (or the top) to the other."""
    out = []
    for i in range(rows):
        r = rows - 1 - i if start_low else i
        out += [[c, r] for c in (range(cols) if i % 2 == 0 else range(cols - 1, -1, -1))]
    return out


def ring(cols, rows):
    """A path round the edge of a grid, clockwise from the bottom left."""
    return ([[0, r] for r in range(rows - 1, 0, -1)] + [[c, 0] for c in range(cols - 1)]
            + [[cols - 1, r] for r in range(rows - 1)] + [[c, rows - 1] for c in range(cols - 1, 0, -1)])


def check_track(rules):
    """What's wrong with a track's description, or ""."""
    r = dict(DEFAULTS_TRACK, **rules)
    n = len(r["path"])
    if n < 6:
        return "the path needs at least six spaces"
    if len({tuple(p) for p in r["path"]}) != n:
        return "the path goes over the same cell twice"
    if not 2 <= int(r["players"]) <= 4 or not 1 <= int(r["tokens"]) <= 4:
        return "a track has 2 to 4 players with 1 to 4 tokens each"
    if not 1 <= int(r["dice"]) <= 3 or not 2 <= int(r["sides"]) <= 20:
        return "1 to 3 dice of 2 to 20 sides"
    if int(r["enter"]) and not int(r["dice"]) <= int(r["enter"]) <= int(r["dice"]) * int(r["sides"]):
        return "no throw of these dice brings a token on"
    if r["exact"] and int(r["dice"]) > 1 and int(r["tokens"]) == 1:
        return "with an exact finish and more than one die, nobody could move the last space: one die, or not exact"
    for k, s in list(r["spaces"].items()) + [("card", c) for c in r["cards"]]:
        if s.get("do") and s["do"] not in SPACES:
            return f"a space does one of {sorted(SPACES)}, not {s['do']!r}"
        if k != "card" and not 0 < int(k) < n - 1:
            return "the first and last spaces are the start and the goal: they do nothing else"
        if s.get("do") == "to" and not 0 <= int(s.get("n", 0)) < n:
            return f"space {k} sends a token to space {s.get('n')}, which isn't there"
        if k == "card" and s.get("do") == "card":
            return "a card can't draw another card"
    if any(s.get("do") == "card" for s in r["spaces"].values()) and not r["cards"]:
        return "a space draws a card, but there are none"
    return ""


class TrackGame:
    """Tokens race along a path by the dice. at[player - 1] has where each token is: -1 waiting to start, else a
    space, the last of which is home. roll() throws; moves() then says which tokens can go; play(token) moves one
    and does what its space says. events collects what happened, for whoever shows it: ("move", player, token, from,
    to), ("knock", player, token, from), ("space", player, token, do, n, text), ("again"/"miss", player),
    ("home", player, token)."""

    def __init__(self, rules, seed=0):
        why = check_track(rules)
        if why:
            raise ValueError(why)
        self.rules = dict(DEFAULTS_TRACK, **rules)
        r = self.rules
        self.end = len(r["path"]) - 1
        self.players, self.tokens = int(r["players"]), int(r["tokens"])
        self.first = -1 if int(r["enter"]) or self.tokens > 1 else 0
        self.at = [[self.first] * self.tokens for _ in range(self.players)]
        self.turn, self.dice, self.again = 1, None, False
        self.missing, self.places = [0] * self.players, []
        self.rng, self.events, self.turns = random.Random(seed * 65537 + 11), [], 0
        self.cards = []

    @property
    def total(self):
        return sum(self.dice) if self.dice else 0

    def roll(self, dice=None):
        """Throws the dice (or takes the ones given). With nothing that can move, the turn passes at once."""
        if self.dice is not None or self.winner() is not None:
            raise ValueError("it isn't time to throw")
        r = self.rules
        self.dice = tuple(dice or (self.rng.randint(1, int(r["sides"])) for _ in range(int(r["dice"]))))
        thrown = self.dice
        if not self.moves():
            self.events.append(("stuck", self.turn))
            self._next()
        return thrown

    def landing(self, player, token):
        """The space a token would reach with the dice thrown, or None if it can't move."""
        p, n = self.at[player - 1][token], self.total
        if not n or p == self.end:
            return None
        if p < 0:
            need = int(self.rules["enter"])
            return 0 if need == n else None if need else min(n - 1, self.end)
        to = p + n
        if to > self.end:
            return None if self.rules["exact"] else self.end
        return to

    def moves(self):
        """The tokens the player to move may move with the dice thrown."""
        if self.dice is None:
            return []
        seen, out = set(), []
        for k in range(self.tokens):
            to = self.landing(self.turn, k)
            p = self.at[self.turn - 1][k]
            if to is not None and p not in seen:        # two on the same space are the same choice
                seen.add(p)
                out.append(k)
        return out

    def play(self, token):
        if token not in self.moves():
            raise ValueError(f"token {token} can't move")
        me, to = self.turn, self.landing(self.turn, token)
        self._go(me, token, to)
        done = 0                                # a space may send it to another: only so many times
        while done < 4 and self.at[me - 1][token] not in (self.end, -1):
            s = self.rules["spaces"].get(str(self.at[me - 1][token]))
            if not s or not s.get("do") or not self._space(me, token, s):
                break
            done += 1
        if all(p == self.end for p in self.at[me - 1]) and me not in self.places:
            self.places.append(me)
        self._next()

    def _go(self, me, token, to):
        was, to = self.at[me - 1][token], max(0, min(to, self.end))
        self.at[me - 1][token] = to
        self.events.append(("move", me, token, was, to))
        if to == self.end:
            self.events.append(("home", me, token))
        elif self.rules["knock"] and to != 0 and self.rules["spaces"].get(str(to), {}).get("do") != "safe":
            for q in range(self.players):
                for k, p in enumerate(self.at[q]):
                    if q != me - 1 and p == to:
                        self.at[q][k] = self.first
                        self.events.append(("knock", q + 1, k, to))

    def _space(self, me, token, s):
        """Does what a space (or a card) says; True if the token moved because of it."""
        do, n, at = s["do"], int(s.get("n", 0) or 0), self.at[me - 1][token]
        self.events.append(("space", me, token, do, n, s.get("text", "")))
        if do in ("on", "back"):
            self._go(me, token, at + (n if do == "on" else -n))
        elif do == "to":
            self._go(me, token, n)
        elif do == "start":
            self.at[me - 1][token] = self.first
            self.events.append(("move", me, token, at, self.first))
            return False
        elif do == "again":
            self.again = True
        elif do == "miss":
            self.missing[me - 1] += 1
        elif do == "swap":
            q, k = max(((q, k) for q in range(self.players) for k in range(self.tokens)
                        if q != me - 1 and self.at[q][k] != self.end), key=lambda x: self.at[x[0]][x[1]],
                       default=(None, None))
            if q is not None and self.at[q][k] > at:
                self.at[me - 1][token], self.at[q][k] = self.at[q][k], at
                self.events += [("move", me, token, at, self.at[me - 1][token]),
                                ("move", q + 1, k, self.at[me - 1][token], at)]
            return False
        elif do == "card":
            if not self.cards:
                self.cards = list(range(len(self.rules["cards"])))
                self.rng.shuffle(self.cards)
            c = self.rules["cards"][self.cards.pop()]
            if c.get("do"):
                return self._space(me, token, c)
            self.events.append(("space", me, token, "", 0, c.get("text", "")))
        return do in ("on", "back", "to")

    def _next(self):
        self.dice = None
        self.turns += 1
        if self.winner() is not None:
            return
        if self.again:
            self.again = False
            self.events.append(("again", self.turn))
            return
        for _ in range(self.players * 8):
            self.turn = self.turn % self.players + 1
            if not self.missing[self.turn - 1]:
                return
            self.missing[self.turn - 1] -= 1
            self.events.append(("miss", self.turn))

    def winner(self):
        """The player whose tokens are all home first, or None."""
        return self.places[0] if self.places else None

    def progress(self, player):
        """How far along a player's tokens are, 0 to 1."""
        return sum(max(0, p) for p in self.at[player - 1]) / (self.end * self.tokens)

    def choose(self):
        """The computer's choice of token: the one that ends up best off."""
        def worth(k):
            g = self.copy()
            g.events, g.rng = [], random.Random(1)      # it mustn't know what card is next
            g.play(k)
            me = self.turn
            return g.progress(me) - 0.5 * sum(g.progress(q) for q in range(1, self.players + 1) if q != me)
        ms = self.moves()
        return max(ms, key=worth) if ms else None

    def copy(self):
        g = TrackGame.__new__(TrackGame)
        g.__dict__.update(self.__dict__)
        g.at, g.missing, g.places = [list(a) for a in self.at], list(self.missing), list(self.places)
        g.cards, g.events = list(self.cards), []
        return g

    def to_dict(self):
        a, b, c = self.rng.getstate()
        return {"at": self.at, "turn": self.turn, "dice": list(self.dice) if self.dice else None, "again": self.again,
                "missing": self.missing, "places": self.places, "turns": self.turns, "cards": self.cards,
                "rng": [a, list(b), c]}

    @classmethod
    def from_dict(cls, rules, d):
        g = cls(rules)
        if len(d["at"]) != g.players or any(len(a) != g.tokens or max(a) > g.end for a in d["at"]):
            raise ValueError("the saved game is of another track")
        g.at, g.turn, g.again = [list(a) for a in d["at"]], int(d["turn"]), bool(d["again"])
        g.dice = tuple(d["dice"]) if d["dice"] else None
        g.missing, g.places, g.turns = list(d["missing"]), list(d["places"]), int(d["turns"])
        g.cards = [c for c in d["cards"] if c < len(g.rules["cards"])]
        a, b, c = d["rng"]
        g.rng.setstate((a, tuple(b), c))
        return g
