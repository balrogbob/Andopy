"""Rules and a computer player for classic board games, as plain data.

    from procibattle import boardgames as B
    g = B.Draughts()              # 8x8, men move forward, captures are forced and chain, kings fly one step
    g.moves()                     # [[(r, c), (r2, c2), ...], ...]: each a path (several squares for a chain)
    g.play(g.moves()[0])
    g.play(B.best(g, depth=4))    # the computer's move (minimax with alpha-beta)
    r = B.Reversi()               # discs flip when caught between yours
    f = B.FourRow()               # drop discs in 7 columns, four in a line wins

Every game has: board (rows of 0 empty, 1 / 2 the players' pieces; 3 / 4 for kings in draughts), turn
(1 or 2), moves(), play(move), copy(), winner() (None while playing, 0 for a draw), score(player) for the
computer player, and to_dict(). best(game, depth, seed) picks a move for whoever's turn it is.
"""

import random


class _Game:
    def copy(self):
        g = self.__class__.__new__(self.__class__)
        g.__dict__.update(self.__dict__)
        g.board = [row[:] for row in self.board]
        g.history = list(self.history)
        return g

    def to_dict(self):
        return {"game": type(self).__name__.lower(), "board": self.board, "turn": self.turn}


# --------------------------------------------------------------------------- draughts

class Draughts(_Game):
    """Draughts on the dark squares of an n x n board (n 8 or 10). Player 1 starts at the bottom (high
    rows) and moves up; player 2 the other way. A man reaching the far row is crowned (3 / 4). Captures are
    forced, and a capture carries on while it can (one move is the whole path); kings move and capture one
    step in any diagonal direction. A player who can't move loses; 50 moves without a capture is a draw."""

    def __init__(self, n=8, rows=None):
        self.n = n
        rows = rows or (3 if n == 8 else 4)
        self.board = [[0] * n for _ in range(n)]
        for r in range(n):
            for c in range(n):
                if (r + c) % 2 == 1:
                    if r < rows:
                        self.board[r][c] = 2
                    elif r >= n - rows:
                        self.board[r][c] = 1
        self.turn, self.quiet, self.history = 1, 0, []

    def owner(self, v):
        return 0 if v == 0 else (1 if v in (1, 3) else 2)

    def _dirs(self, v):
        if v in (3, 4):
            return [(-1, -1), (-1, 1), (1, -1), (1, 1)]
        return [(-1, -1), (-1, 1)] if v == 1 else [(1, -1), (1, 1)]

    def _jumps(self, r, c, v, board, taken):
        out = []
        for dr, dc in self._dirs(v):
            mr, mc, tr, tc = r + dr, c + dc, r + 2 * dr, c + 2 * dc
            if not (0 <= tr < self.n and 0 <= tc < self.n):
                continue
            mid = board[mr][mc]
            if mid and self.owner(mid) != self.owner(v) and (mr, mc) not in taken and board[tr][tc] == 0:
                crowned = (v == 1 and tr == 0) or (v == 2 and tr == self.n - 1)
                rest = [] if crowned else self._jumps(tr, tc, v, board, taken | {(mr, mc)})
                if rest:
                    out += [[(r, c)] + p for p in rest]
                else:
                    out.append([(r, c), (tr, tc)])
        return out

    def moves(self):
        jumps, steps = [], []
        for r in range(self.n):
            for c in range(self.n):
                v = self.board[r][c]
                if self.owner(v) != self.turn:
                    continue
                b = [row[:] for row in self.board]
                b[r][c] = 0                                    # the piece has left its square mid-chain
                jumps += self._jumps(r, c, v, b, frozenset())
                for dr, dc in self._dirs(v):
                    tr, tc = r + dr, c + dc
                    if 0 <= tr < self.n and 0 <= tc < self.n and self.board[tr][tc] == 0:
                        steps.append([(r, c), (tr, tc)])
        return jumps or steps

    def play(self, move):
        move = [tuple(p) for p in move]
        (r, c) = move[0]
        v = self.board[r][c]
        self.board[r][c] = 0
        captured = []
        for (a, b), (a2, b2) in zip(move, move[1:]):
            if abs(a2 - a) == 2:
                mr, mc = (a + a2) // 2, (b + b2) // 2
                captured.append((mr, mc, self.board[mr][mc]))
                self.board[mr][mc] = 0
        tr, tc = move[-1]
        if v == 1 and tr == 0:
            v = 3
        elif v == 2 and tr == self.n - 1:
            v = 4
        self.board[tr][tc] = v
        self.quiet = 0 if captured else self.quiet + 1
        self.history.append((move, captured))
        self.turn = 3 - self.turn
        return captured

    def winner(self):
        if self.quiet >= 50:
            return 0
        if not self.moves():
            return 3 - self.turn
        return None

    def score(self, player):
        s = 0.0
        for r in range(self.n):
            for c in range(self.n):
                v = self.board[r][c]
                if not v:
                    continue
                val = 3.0 if v > 2 else 1.0 + 0.04 * ((self.n - 1 - r) if v == 1 else r)
                if 2 <= c <= self.n - 3:
                    val += 0.02
                s += val if self.owner(v) == player else -val
        return s

    def to_dict(self):
        return dict(super().to_dict(), n=self.n)


# --------------------------------------------------------------------------- reversi

class Reversi(_Game):
    """Reversi on an n x n board (n even, 8 by default). Place a disc so it shuts a line of the other's
    discs between it and one of yours: they all turn. With no such square you pass (the move is None);
    when neither can, most discs wins."""

    DIRS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]

    def __init__(self, n=8):
        self.n = n
        self.board = [[0] * n for _ in range(n)]
        m = n // 2
        self.board[m - 1][m - 1] = self.board[m][m] = 2
        self.board[m - 1][m] = self.board[m][m - 1] = 1
        self.turn, self.history = 1, []

    def flips(self, r, c, player=None):
        p = player or self.turn
        if self.board[r][c]:
            return []
        out = []
        for dr, dc in self.DIRS:
            line, y, x = [], r + dr, c + dc
            while 0 <= y < self.n and 0 <= x < self.n and self.board[y][x] == 3 - p:
                line.append((y, x))
                y, x = y + dr, x + dc
            if line and 0 <= y < self.n and 0 <= x < self.n and self.board[y][x] == p:
                out += line
        return out

    def moves(self):
        out = [(r, c) for r in range(self.n) for c in range(self.n) if self.flips(r, c)]
        if out:
            return out
        if any(self.flips(r, c, 3 - self.turn) for r in range(self.n) for c in range(self.n)):
            return [None]                                     # pass
        return []

    def play(self, move):
        flipped = []
        if move is not None:
            r, c = move
            flipped = self.flips(r, c)
            self.board[r][c] = self.turn
            for y, x in flipped:
                self.board[y][x] = self.turn
        self.history.append((move, flipped))
        self.turn = 3 - self.turn
        return flipped

    def count(self, player):
        return sum(row.count(player) for row in self.board)

    def winner(self):
        if self.moves():
            return None
        a, b = self.count(1), self.count(2)
        return 0 if a == b else (1 if a > b else 2)

    def score(self, player):
        n, s = self.n, 0.0
        corners = {(0, 0), (0, n - 1), (n - 1, 0), (n - 1, n - 1)}
        for r in range(n):
            for c in range(n):
                v = self.board[r][c]
                if not v:
                    continue
                w = 1.0
                if (r, c) in corners:
                    w = 12.0
                elif r in (0, n - 1) or c in (0, n - 1):
                    w = 2.5
                elif r in (1, n - 2) and c in (1, n - 2):
                    w = -4.0
                s += w if v == player else -w
        empty = sum(row.count(0) for row in self.board)
        if empty > n * n // 3:                                 # mobility matters early
            t = self.turn
            self.turn = player
            mine = len(self.moves())
            self.turn = 3 - player
            theirs = len(self.moves())
            self.turn = t
            s += 0.8 * (mine - theirs)
        return s

    def to_dict(self):
        return dict(super().to_dict(), n=self.n)


# --------------------------------------------------------------------------- four in a row

class FourRow(_Game):
    """Drop discs into cols columns (rows tall); they fall to the lowest free row (row 0 is the top). Four
    (line) of yours in a row, column or diagonal wins; a full board is a draw. A move is the column."""

    def __init__(self, cols=7, rows=6, line=4):
        self.cols, self.rows, self.line = cols, rows, line
        self.board = [[0] * cols for _ in range(rows)]
        self.turn, self.history, self.last = 1, [], None

    def moves(self):
        if self.winner() is not None:
            return []
        order = sorted(range(self.cols), key=lambda c: abs(c - (self.cols - 1) / 2))
        return [c for c in order if self.board[0][c] == 0]

    def play(self, col):
        for r in range(self.rows - 1, -1, -1):
            if self.board[r][col] == 0:
                self.board[r][col] = self.turn
                self.last = (r, col)
                self.history.append((r, col))
                self.turn = 3 - self.turn
                return r
        raise ValueError("column is full")

    def lines(self):
        """Every run of `line` cells: lists of (r, c)."""
        out = []
        for r in range(self.rows):
            for c in range(self.cols):
                for dr, dc in ((0, 1), (1, 0), (1, 1), (-1, 1)):
                    cells = [(r + dr * i, c + dc * i) for i in range(self.line)]
                    if all(0 <= y < self.rows and 0 <= x < self.cols for y, x in cells):
                        out.append(cells)
        return out

    def winning(self):
        """The cells of a finished line, or []."""
        for cells in self._lines():
            v = self.board[cells[0][0]][cells[0][1]]
            if v and all(self.board[y][x] == v for y, x in cells):
                return cells
        return []

    def _lines(self):
        if not hasattr(self, "_line_cache"):
            self._line_cache = self.lines()
        return self._line_cache

    def winner(self):
        w = self.winning()
        if w:
            return self.board[w[0][0]][w[0][1]]
        if all(self.board[0][c] for c in range(self.cols)):
            return 0
        return None

    def score(self, player):
        s = 0.0
        for cells in self._lines():
            vals = [self.board[y][x] for y, x in cells]
            mine, theirs = vals.count(player), vals.count(3 - player)
            if mine and not theirs:
                s += (1, 4, 30, 1000)[min(mine, 4) - 1]
            elif theirs and not mine:
                s -= (1, 4, 30, 1000)[min(theirs, 4) - 1]
        return s


# --------------------------------------------------------------------------- the computer player

def _search(g, depth, alpha, beta, me):
    w = g.winner()
    if w is not None:
        return (1e6 + depth) if w == me else (-1e6 - depth if w else 0.0)
    if depth == 0:
        return g.score(me)
    moves = g.moves()
    if g.turn == me:
        v = -1e9
        for m in moves:
            h = g.copy()
            h.play(m)
            v = max(v, _search(h, depth - 1, alpha, beta, me))
            alpha = max(alpha, v)
            if alpha >= beta:
                break
        return v
    v = 1e9
    for m in moves:
        h = g.copy()
        h.play(m)
        v = min(v, _search(h, depth - 1, alpha, beta, me))
        beta = min(beta, v)
        if alpha >= beta:
            break
    return v


def best(game, depth=3, seed=None, blunder=0.0):
    """The move minimax (alpha-beta, depth plies) likes best for the player to move; ties are broken by
    the seed. blunder 0..1: the chance of playing a random legal move instead (an easier opponent)."""
    moves = game.moves()
    if not moves:
        return None
    rng = random.Random(seed)
    if blunder and rng.random() < blunder:
        return rng.choice(moves)
    me = game.turn
    scored = []
    for m in moves:
        h = game.copy()
        h.play(m)
        scored.append((_search(h, depth - 1, -1e9, 1e9, me), rng.random(), m))
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return scored[0][2]
