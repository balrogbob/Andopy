"""Puzzles generated from a seed, each with its rules and a check that it can be solved.

    from procibattle import puzzles as Z
    p = Z.sudoku(seed=3, clues=30)          # one solution, always: p.grid (0 for a blank), p.solution
    n = Z.nonogram(seed=5, width=12)        # picture logic: n.rows / n.cols clues, solvable line by line
    j = Z.jigsaw(image, 6, 4, seed=1)       # pieces with knobs and holes: RGBA cut-outs and where they go
    s = Z.sliding(4, seed=2)                # the 15 puzzle: a shuffle that can be undone; s.move(tile)
    m = Z.match3(8, 8, kinds=6, seed=4)     # gems with no match yet and a move to make; m.swap(a, b)
    w = Z.wordsearch(["ember", "oak"], 12)  # words hidden in letters, across, down and diagonal
    g = Z.minesweeper(16, 12, 30, safe=(5, 5), seed=0)
    z = Z.maze(20, 14, seed=9)              # a perfect maze; z.solve() is the way through

Everything is plain data (lists of lists), deterministic for a seed, and has to_dict(). match3 also has
gem sprites (gem_images) and jigsaw a test image (picture) to cut. Needs numpy.
"""

import math
import random

import numpy as np

# --------------------------------------------------------------------------- sudoku

FULL = (1 << 9) - 1


def _box(r, c):
    return (r // 3) * 3 + c // 3


def _solve_sudoku(grid, limit=2, rng=None):
    """Solutions of a 9x9 grid (0 blank), up to limit, each a list of lists. Bitmasks and the most
    constrained cell first: a few milliseconds for a puzzle."""
    rows, cols, boxes = [0] * 9, [0] * 9, [0] * 9
    blanks = []
    for r in range(9):
        for c in range(9):
            v = grid[r][c]
            if v:
                b = 1 << (v - 1)
                if rows[r] & b or cols[c] & b or boxes[_box(r, c)] & b:
                    return []
                rows[r] |= b
                cols[c] |= b
                boxes[_box(r, c)] |= b
            else:
                blanks.append((r, c))
    g = [row[:] for row in grid]
    out = []

    def go():
        if len(out) >= limit:
            return
        best, bm, bn = None, 0, 10
        for i, (r, c) in enumerate(blanks):
            if g[r][c]:
                continue
            m = FULL & ~(rows[r] | cols[c] | boxes[_box(r, c)])
            n = bin(m).count("1")
            if n < bn:
                best, bm, bn = (r, c), m, n
                if n <= 1:
                    break
        if best is None:
            out.append([row[:] for row in g])
            return
        if bn == 0:
            return
        r, c = best
        vals = [v for v in range(1, 10) if bm & (1 << (v - 1))]
        if rng is not None:
            rng.shuffle(vals)
        for v in vals:
            b = 1 << (v - 1)
            g[r][c] = v
            rows[r] |= b
            cols[c] |= b
            boxes[_box(r, c)] |= b
            go()
            g[r][c] = 0
            rows[r] &= ~b
            cols[c] &= ~b
            boxes[_box(r, c)] &= ~b
            if len(out) >= limit:
                return
    go()
    return out


class Sudoku:
    """grid: 9 rows of 9 (0 for a blank), solution: the one answer. check(grid) gives the cells that break a
    rule; solved(grid) says if it's finished and right."""

    def __init__(self, grid, solution, seed=0):
        self.grid, self.solution, self.seed = grid, solution, seed

    @property
    def clues(self):
        return sum(1 for row in self.grid for v in row if v)

    def check(self, grid):
        """Cells (r, c) whose number repeats in their row, column or box."""
        bad = set()
        for r in range(9):
            for c in range(9):
                v = grid[r][c]
                if not v:
                    continue
                for r2 in range(9):
                    for c2 in range(9):
                        if (r2, c2) != (r, c) and grid[r2][c2] == v and (
                                r2 == r or c2 == c or _box(r2, c2) == _box(r, c)):
                            bad.add((r, c))
        return bad

    def solved(self, grid):
        return grid == self.solution

    def hint(self, grid, rng=None):
        """A blank (or wrong) cell and its number: (r, c, v), or None when finished."""
        cells = [(r, c) for r in range(9) for c in range(9) if grid[r][c] != self.solution[r][c]]
        if not cells:
            return None
        r, c = (rng or random.Random(0)).choice(cells)
        return r, c, self.solution[r][c]

    def text(self, grid=None):
        g = grid or self.grid
        return "\n".join("".join(str(v) if v else "." for v in row) for row in g)

    def to_dict(self):
        return {"grid": self.grid, "solution": self.solution, "seed": self.seed}


def sudoku(seed=0, clues=30, symmetric=True):
    """A sudoku with one solution and about `clues` givens (fewer is harder; 17 is the least possible, and
    below about 24 it takes a while). It removes givens in pairs (symmetric about the middle) while the
    answer stays unique."""
    rng = random.Random(f"sudoku-{seed}")
    solution = _solve_sudoku([[0] * 9 for _ in range(9)], 1, rng)[0]
    grid = [row[:] for row in solution]
    cells = [(r, c) for r in range(9) for c in range(9)]
    rng.shuffle(cells)
    count = 81
    for r, c in cells:
        if count <= clues:
            break
        if not grid[r][c]:
            continue
        pair = {(r, c), (8 - r, 8 - c)} if symmetric else {(r, c)}
        keep = {p: grid[p[0]][p[1]] for p in pair}
        for pr, pc in pair:
            grid[pr][pc] = 0
        if len(_solve_sudoku(grid, 2)) != 1:
            for (pr, pc), v in keep.items():
                grid[pr][pc] = v
        else:
            count -= sum(1 for v in keep.values() if v)
    return Sudoku(grid, solution, seed)


# --------------------------------------------------------------------------- nonograms

def _runs(line):
    out, n = [], 0
    for v in line:
        if v:
            n += 1
        elif n:
            out.append(n)
            n = 0
    if n:
        out.append(n)
    return out or [0]


def _line_fits(clue, length):
    """Every way to place a clue's runs in a line: a list of tuples of 0/1."""
    clue = [k for k in clue if k]
    out = []

    def go(i, pos, cur):
        if i == len(clue):
            out.append(tuple(cur + [0] * (length - len(cur))))
            return
        rest = sum(clue[i + 1:]) + len(clue) - i - 1
        for s in range(pos, length - rest - clue[i] + 1):
            nxt = cur + [0] * (s - len(cur)) + [1] * clue[i]
            if i < len(clue) - 1:
                nxt = nxt + [0]
            go(i + 1, len(nxt), nxt)
    go(0, 0, [])
    return out


def solve_nonogram(rows, cols, max_steps=10000):
    """Solves by lines alone (what a person can do without guessing): a grid of 1 (filled), 0 (empty) and
    -1 (unknown) where the lines don't settle it."""
    h, w = len(rows), len(cols)
    g = [[-1] * w for _ in range(h)]
    fits_r = [_line_fits(c, w) for c in rows]
    fits_c = [_line_fits(c, h) for c in cols]
    changed, steps = True, 0
    while changed and steps < max_steps:
        changed = False
        steps += 1
        for r in range(h):
            fits_r[r] = [f for f in fits_r[r] if all(g[r][c] in (-1, f[c]) for c in range(w))]
            for c in range(w):
                vals = {f[c] for f in fits_r[r]}
                if len(vals) == 1 and g[r][c] == -1:
                    g[r][c] = vals.pop()
                    changed = True
        for c in range(w):
            fits_c[c] = [f for f in fits_c[c] if all(g[r][c] in (-1, f[r]) for r in range(h))]
            for r in range(h):
                vals = {f[r] for f in fits_c[c]}
                if len(vals) == 1 and g[r][c] == -1:
                    g[r][c] = vals.pop()
                    changed = True
    return g


class Nonogram:
    """picture: rows of 0/1; rows / cols: the clues (runs of filled cells, top to bottom and left to
    right). check(grid) says if a grid of 0/1 meets every clue."""

    def __init__(self, picture, seed=0):
        self.picture, self.seed = picture, seed
        self.rows = [_runs(r) for r in picture]
        self.cols = [_runs([picture[r][c] for r in range(len(picture))]) for c in range(len(picture[0]))]

    @property
    def width(self):
        return len(self.cols)

    @property
    def height(self):
        return len(self.rows)

    def check(self, grid):
        return ([_runs(r) for r in grid] == self.rows
                and [_runs([grid[r][c] for r in range(self.height)]) for c in range(self.width)] == self.cols)

    def text(self):
        return "\n".join("".join("#" if v else "." for v in r) for r in self.picture)

    def to_dict(self):
        return {"picture": self.picture, "rows": self.rows, "cols": self.cols, "seed": self.seed}


def nonogram(seed=0, width=10, height=None, fill=0.55, image=None):
    """A nonogram that can be solved line by line. With image (RGB/RGBA or grey array), its darker pixels at
    width x height make the picture; otherwise a blobby picture, mirrored left to right, is made from the
    seed (and remade until it solves)."""
    height = height or width
    rng = np.random.default_rng(abs(hash(("nonogram", seed))) % (2 ** 32))
    for attempt in range(200):
        if image is not None:
            pic = _image_bits(image, width, height, fill)
        else:
            from .noise import value_noise
            n = value_noise(max(width, height) * 4, 3, rng)[:height * 4:4, :width * 4:4]
            half = (width + 1) // 2
            n = np.concatenate([n[:, :half], n[:, :width - half][:, ::-1]], 1)
            yy, xx = np.mgrid[0:height, 0:width]
            n = n - 0.35 * (((xx - (width - 1) / 2) / width) ** 2 + ((yy - (height - 1) / 2) / height) ** 2)
            pic = (n > np.quantile(n, 1 - fill)).astype(int)
        pic = pic.tolist()
        if not any(any(r) for r in pic):
            continue
        p = Nonogram(pic, seed)
        sol = solve_nonogram(p.rows, p.cols)
        if all(v != -1 for r in sol for v in r):
            return p
        if image is not None:
            fill = fill * 0.97 + 0.015
    raise RuntimeError("no nonogram that solves line by line")


def _image_bits(image, w, h, fill):
    a = np.asarray(image, float)
    if a.ndim == 3:
        lum = a[..., :3].mean(2)
        if a.shape[2] == 4:
            lum = np.where(a[..., 3] < 128, 255, lum)
    else:
        lum = a
    H, W = lum.shape
    ys = (np.arange(h) + 0.5) * H / h
    xs = (np.arange(w) + 0.5) * W / w
    small = lum[ys.astype(int)][:, xs.astype(int)]
    return (small < np.quantile(small, fill)).astype(int)


# --------------------------------------------------------------------------- jigsaw

class Jigsaw:
    """A picture cut into cols x rows pieces. pieces: dicts with "id", "col", "row", "x", "y" (where the
    piece's image goes in the picture, pixels: its top-left, knobs included), "image" (RGBA, transparent
    outside the piece) and "edges" (top, right, bottom, left: 0 flat, 1 knob out, -1 hole). fits(a, b)
    says whether two pieces are neighbours; scatter() puts them about a table."""

    def __init__(self, picture, cols, rows, pieces, cell, seed):
        self.picture, self.cols, self.rows, self.pieces, self.cell, self.seed = picture, cols, rows, pieces, cell, seed

    def piece(self, col, row):
        return self.pieces[row * self.cols + col]

    def fits(self, a, b):
        """True if b is a's neighbour (they lock together)."""
        return abs(a["col"] - b["col"]) + abs(a["row"] - b["row"]) == 1

    def snap(self, a, ax, ay, b, bx, by, tolerance=12.0):
        """True if neighbours a at (ax, ay) and b at (bx, by) (their images' top-left on the table) sit the
        way they go in the picture, within tolerance pixels."""
        if not self.fits(a, b):
            return False
        return (abs((bx - ax) - (b["x"] - a["x"])) <= tolerance
                and abs((by - ay) - (b["y"] - a["y"])) <= tolerance)

    def scatter(self, width, height, seed=0):
        """Random table positions (top-left of each piece's image) inside width x height."""
        rng = random.Random(f"jigsaw-scatter-{self.seed}-{seed}")
        out = []
        for p in self.pieces:
            h, w = p["image"].shape[:2]
            out.append((rng.uniform(0, max(1, width - w)), rng.uniform(0, max(1, height - h))))
        return out

    def to_dict(self):
        return {"cols": self.cols, "rows": self.rows, "cell": self.cell, "seed": self.seed,
                "pieces": [{k: v for k, v in p.items() if k != "image"} for p in self.pieces]}


def _knob_mask(x, y, cw, ch, edges, knob):
    """Inside-the-piece mask for a piece whose cell is (0..cw, 0..ch), with knobs or holes on each side."""
    inside = (x >= 0) & (x < cw) & (y >= 0) & (y < ch)
    r = knob
    for side, e in enumerate(edges):
        if e == 0:
            continue
        if side == 0:
            cx, cy, nx, ny = cw / 2, 0.0, 0, -1
        elif side == 1:
            cx, cy, nx, ny = cw, ch / 2, 1, 0
        elif side == 2:
            cx, cy, nx, ny = cw / 2, ch, 0, 1
        else:
            cx, cy, nx, ny = 0.0, ch / 2, -1, 0
        # a round knob on a neck: its centre a little past the edge
        kx, ky = cx + nx * r * 0.8 * e, cy + ny * r * 0.8 * e
        knob_m = (x - kx) ** 2 + (y - ky) ** 2 <= r * r
        if nx == 0:
            neck = (np.abs(x - cx) < r * 0.55) & ((y - cy) * ny * e > -0.01) & ((y - cy) * ny * e < r * 0.8)
        else:
            neck = (np.abs(y - cy) < r * 0.55) & ((x - cx) * nx * e > -0.01) & ((x - cx) * nx * e < r * 0.8)
        if e > 0:
            inside = inside | knob_m | neck
        else:
            inside = inside & ~(knob_m | neck)
    return inside


def jigsaw(image, cols=6, rows=4, seed=0, outline=True):
    """Cuts an image (RGB or RGBA array) into cols x rows interlocking pieces (see Jigsaw)."""
    img = np.asarray(image)
    if img.shape[2] == 3:
        img = np.concatenate([img, np.full(img.shape[:2] + (1,), 255, img.dtype)], 2)
    img = img.astype(np.uint8)
    H, W = img.shape[:2]
    cw, ch = W // cols, H // rows
    img = img[:ch * rows, :cw * cols]
    H, W = img.shape[:2]
    rng = random.Random(f"jigsaw-{seed}")
    horiz = [[rng.choice((-1, 1)) for _ in range(cols - 1)] for _ in range(rows)]     # between c and c+1
    vert = [[rng.choice((-1, 1)) for _ in range(cols)] for _ in range(rows - 1)]      # between r and r+1
    knob = min(cw, ch) * 0.2
    m = int(math.ceil(knob * 1.85))
    pieces = []
    for r in range(rows):
        for c in range(cols):
            top = 0 if r == 0 else -vert[r - 1][c]
            bottom = 0 if r == rows - 1 else vert[r][c]
            left = 0 if c == 0 else -horiz[r][c - 1]
            right = 0 if c == cols - 1 else horiz[r][c]
            edges = (top, right, bottom, left)
            x0, y0 = c * cw - m, r * ch - m
            yy, xx = np.mgrid[0:ch + 2 * m, 0:cw + 2 * m] + 0.5
            mask = _knob_mask(xx - m, yy - m, cw, ch, edges, knob)
            piece = np.zeros((ch + 2 * m, cw + 2 * m, 4), np.uint8)
            sy0, sx0 = max(0, y0), max(0, x0)
            sy1, sx1 = min(H, y0 + ch + 2 * m), min(W, x0 + cw + 2 * m)
            piece[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = img[sy0:sy1, sx0:sx1]
            piece[..., 3] = np.where(mask, piece[..., 3], 0)
            if outline:
                edge = mask & ~(np.roll(mask, 1, 0) & np.roll(mask, -1, 0) & np.roll(mask, 1, 1)
                                & np.roll(mask, -1, 1))
                piece[edge, :3] = (piece[edge, :3] * 0.55).astype(np.uint8)
            pieces.append({"id": len(pieces), "col": c, "row": r, "x": x0, "y": y0, "edges": edges, "image": piece})
    return Jigsaw(img, cols, rows, pieces, (cw, ch), seed)


def picture(width=480, height=320, seed=0):
    """A test picture to cut: a landscape of hills under a sky with a sun, made from the seed."""
    rng = np.random.default_rng(seed + 101)
    yy, xx = np.mgrid[0:height, 0:width] / np.array([height, width])[:, None, None]
    sky0, sky1 = rng.uniform(60, 140, 3), rng.uniform(170, 250, 3)
    img = sky0[None, None] * (1 - yy[..., None]) + sky1[None, None] * yy[..., None]
    sx, sy = rng.uniform(0.15, 0.85), rng.uniform(0.15, 0.35)
    d = np.hypot((xx - sx) * width / height, yy - sy)
    img = np.where((d < 0.09)[..., None], np.array([255, 236, 170]), img)
    for k, (base, amp, col) in enumerate(((0.55, 0.12, (90, 120, 150)), (0.68, 0.1, (70, 130, 80)),
                                          (0.82, 0.08, (60, 100, 50)))):
        ph = rng.uniform(0, 6.28, 3)
        h = base + amp * (np.sin(xx[0] * 6 + ph[0]) * 0.6 + np.sin(xx[0] * 13 + ph[1]) * 0.3
                          + np.sin(xx[0] * 29 + ph[2]) * 0.1)
        shade = 1 - 0.25 * (yy - h[None, :]).clip(0, 1)
        img = np.where((yy > h[None, :])[..., None], np.array(col) * shade[..., None], img)
    for _ in range(18):                                   # a few trees on the near hill
        tx = rng.uniform(0, 1)
        ty = 0.82 + 0.08 * math.sin(tx * 6) + rng.uniform(0.0, 0.1)
        tree = ((xx - tx) * width / height) ** 2 / 0.0006 + (yy - ty + 0.04) ** 2 / 0.003 < 1
        img = np.where(tree[..., None], np.array([30, 80, 40]) * rng.uniform(0.8, 1.2), img)
    return np.clip(img, 0, 255).astype(np.uint8)


# --------------------------------------------------------------------------- sliding puzzle

class Sliding:
    """The n x n sliding puzzle. tiles: row-major, 0 the gap. move(tile) slides a tile next to the gap
    into it (False if it can't), solved() checks the order 1..n*n-1 then the gap."""

    def __init__(self, n, tiles, seed=0):
        self.n, self.tiles, self.seed = n, list(tiles), seed
        self.moves = 0

    def gap(self):
        i = self.tiles.index(0)
        return divmod(i, self.n)

    def movable(self):
        r, c = self.gap()
        out = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < self.n and 0 <= cc < self.n:
                out.append(self.tiles[rr * self.n + cc])
        return out

    def move(self, tile):
        if tile not in self.movable():
            return False
        i, j = self.tiles.index(tile), self.tiles.index(0)
        self.tiles[i], self.tiles[j] = 0, tile
        self.moves += 1
        return True

    def solved(self):
        return self.tiles == list(range(1, self.n * self.n)) + [0]

    def to_dict(self):
        return {"n": self.n, "tiles": self.tiles, "seed": self.seed}


def solvable(tiles, n):
    """Whether a sliding-puzzle position can reach the solved order (by the parity of its inversions)."""
    t = [v for v in tiles if v]
    inv = sum(1 for i in range(len(t)) for j in range(i + 1, len(t)) if t[i] > t[j])
    if n % 2:
        return inv % 2 == 0
    gap_row_from_bottom = n - tiles.index(0) // n
    return (inv + gap_row_from_bottom) % 2 == 1


def sliding(n=4, seed=0, shuffle=None):
    """A shuffled n x n sliding puzzle that can be solved: shuffle random moves from the solved order
    (default: plenty), never undoing the last one."""
    rng = random.Random(f"sliding-{n}-{seed}")
    s = Sliding(n, list(range(1, n * n)) + [0], seed)
    last = None
    for _ in range(shuffle or n * n * 25):
        opts = [t for t in s.movable() if t != last]
        last = rng.choice(opts)
        s.move(last)
    if s.solved():
        s.move(s.movable()[0])
    s.moves = 0
    return s


# --------------------------------------------------------------------------- match 3

class Match3:
    """A board of gem kinds (0..kinds-1), rows of cols. swap(a, b) swaps neighbours (cells (r, c)) and,
    if that makes a line of three or more, clears the lines, drops what's above and fills from the top,
    over and over: it returns the steps [{"cleared": cells, "fell": [(from, to)], "new": cells}] (empty if
    the swap made no match and was undone). moves() lists the swaps that would match; when there are none
    left, shuffle()."""

    def __init__(self, cols, rows, kinds, seed=0):
        self.cols, self.rows, self.kinds = cols, rows, kinds
        self.rng = random.Random(f"match3-{seed}")
        self.board = [[0] * cols for _ in range(rows)]
        self.score, self.combo = 0, 0
        self.fill()

    def _rand_ok(self, r, c):
        bad = set()
        b = self.board
        if c >= 2 and b[r][c - 1] == b[r][c - 2]:
            bad.add(b[r][c - 1])
        if r >= 2 and b[r - 1][c] == b[r - 2][c]:
            bad.add(b[r - 1][c])
        return self.rng.choice([k for k in range(self.kinds) if k not in bad])

    def fill(self):
        """A fresh board with no lines and at least one move."""
        while True:
            for r in range(self.rows):
                for c in range(self.cols):
                    self.board[r][c] = self._rand_ok(r, c)
            if self.moves():
                return

    def matches(self):
        """Cells in lines of three or more."""
        b, out = self.board, set()
        for r in range(self.rows):
            c = 0
            while c < self.cols:
                k = c
                while k + 1 < self.cols and b[r][k + 1] == b[r][c] and b[r][c] >= 0:
                    k += 1
                if k - c >= 2:
                    out.update((r, x) for x in range(c, k + 1))
                c = k + 1
        for c in range(self.cols):
            r = 0
            while r < self.rows:
                k = r
                while k + 1 < self.rows and b[k + 1][c] == b[r][c] and b[r][c] >= 0:
                    k += 1
                if k - r >= 2:
                    out.update((y, c) for y in range(r, k + 1))
                r = k + 1
        return out

    def _swap(self, a, b):
        (r1, c1), (r2, c2) = a, b
        self.board[r1][c1], self.board[r2][c2] = self.board[r2][c2], self.board[r1][c1]

    def moves(self):
        """Every swap [(a, b)] that would make a line."""
        out = []
        for r in range(self.rows):
            for c in range(self.cols):
                for dr, dc in ((0, 1), (1, 0)):
                    r2, c2 = r + dr, c + dc
                    if r2 < self.rows and c2 < self.cols and self.board[r][c] != self.board[r2][c2]:
                        self._swap((r, c), (r2, c2))
                        if self.matches():
                            out.append(((r, c), (r2, c2)))
                        self._swap((r, c), (r2, c2))
        return out

    def swap(self, a, b):
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1:
            return []
        self._swap(a, b)
        if not self.matches():
            self._swap(a, b)
            return []
        steps, self.combo = [], 0
        while True:
            hit = self.matches()
            if not hit:
                break
            self.combo += 1
            self.score += len(hit) * 10 * self.combo
            for r, c in hit:
                self.board[r][c] = -1
            fell, new = [], []
            for c in range(self.cols):
                write = self.rows - 1
                for r in range(self.rows - 1, -1, -1):
                    if self.board[r][c] >= 0:
                        if write != r:
                            self.board[write][c] = self.board[r][c]
                            self.board[r][c] = -1
                            fell.append(((r, c), (write, c)))
                        write -= 1
                for r in range(write, -1, -1):
                    self.board[r][c] = self.rng.randrange(self.kinds)
                    new.append((r, c))
            steps.append({"cleared": sorted(hit), "fell": fell, "new": new})
        return steps

    def shuffle(self):
        """Mixes the gems up until there's a move and no line (when moves() is empty)."""
        flat = [v for row in self.board for v in row]
        for _ in range(200):
            self.rng.shuffle(flat)
            for i, v in enumerate(flat):
                self.board[i // self.cols][i % self.cols] = v
            if not self.matches() and self.moves():
                return
        self.fill()

    def to_dict(self):
        return {"cols": self.cols, "rows": self.rows, "kinds": self.kinds, "board": self.board, "score": self.score}


def match3(cols=8, rows=8, kinds=6, seed=0):
    return Match3(cols, rows, kinds, seed)


GEM_COLOURS = [(220, 50, 60), (60, 120, 230), (60, 190, 90), (240, 200, 50), (170, 80, 220), (240, 130, 40),
               (230, 230, 240), (60, 210, 210)]


def gem_images(size=48, kinds=6):
    """A sprite for each gem kind (RGBA, size x size): a different cut and colour each, shaded."""
    out = []
    yy, xx = (np.mgrid[0:size, 0:size] + 0.5) / size - 0.5
    for k in range(kinds):
        col = np.array(GEM_COLOURS[k % len(GEM_COLOURS)], float)
        sides = [6, 4, 3, 8, 5, 0, 6, 4][k % 8]
        rot = [0.0, math.pi / 4, -math.pi / 2, math.pi / 8, -math.pi / 2, 0.0, math.pi / 6, 0.0][k % 8]
        a = np.arctan2(yy, xx) - rot
        rad = np.hypot(xx, yy)
        if sides:
            sector = 2 * math.pi / sides
            edge = 0.42 * math.cos(sector / 2) / np.cos((a % sector) - sector / 2)
        else:
            edge = np.full_like(rad, 0.42)
        inside = rad < edge
        t = (rad / np.maximum(edge, 1e-6)).clip(0, 1)
        facet = 0.85 + 0.25 * np.cos(np.floor(a / (2 * math.pi / max(sides, 8))) * 2.1)
        light = (1.25 - 0.6 * t) * facet * (1.1 - 0.5 * (yy + 0.5) * 0.6)
        img = np.zeros((size, size, 4), np.uint8)
        rgb = np.clip(col[None, None] * light[..., None], 0, 255)
        img[..., :3] = rgb.astype(np.uint8)
        img[..., 3] = np.where(inside, 255, 0)
        rim = inside & (t > 0.88)
        img[rim, :3] = (col * 0.5).astype(np.uint8)
        hl = ((xx + 0.13) ** 2 + (yy + 0.15) ** 2) < 0.006
        img[hl & inside, :3] = 255
        out.append(img)
    return out


# --------------------------------------------------------------------------- word search

class WordSearch:
    """grid: rows of letters; placed: {word: ((r, c), (dr, dc))}. find(a, b) gives the word on the line
    from cell a to cell b, if it's one of them."""

    def __init__(self, grid, placed, seed=0):
        self.grid, self.placed, self.seed = grid, placed, seed

    def cells(self, word):
        (r, c), (dr, dc) = self.placed[word]
        return [(r + dr * i, c + dc * i) for i in range(len(word))]

    def find(self, a, b):
        for w in self.placed:
            cells = self.cells(w)
            if (cells[0], cells[-1]) in ((a, b), (b, a)):
                return w
        return None

    def text(self):
        return "\n".join(" ".join(row) for row in self.grid)

    def to_dict(self):
        return {"grid": self.grid, "placed": {w: [list(p), list(d)] for w, (p, d) in self.placed.items()}}


def wordsearch(words, size=12, seed=0, diagonal=True, backwards=True):
    """Hides words (letters only, upper-cased) in a size x size grid, then fills the rest with letters.
    Words that don't fit are left out (WordSearch.placed has those that went in)."""
    rng = random.Random(f"wordsearch-{seed}")
    grid = [[""] * size for _ in range(size)]
    dirs = [(0, 1), (1, 0)] + ([(1, 1), (-1, 1)] if diagonal else [])
    if backwards:
        dirs += [(-dr, -dc) for dr, dc in dirs]
    placed = {}
    for word in sorted({"".join(ch for ch in w.upper() if ch.isalpha()) for w in words}, key=len, reverse=True):
        if not word or len(word) > size:
            continue
        spots = [(r, c, d) for r in range(size) for c in range(size) for d in dirs]
        rng.shuffle(spots)
        for r, c, (dr, dc) in spots:
            cells = [(r + dr * i, c + dc * i) for i in range(len(word))]
            if all(0 <= y < size and 0 <= x < size and grid[y][x] in ("", word[i])
                   for i, (y, x) in enumerate(cells)):
                for i, (y, x) in enumerate(cells):
                    grid[y][x] = word[i]
                placed[word] = ((r, c), (dr, dc))
                break
    common = "EEEEAAAIIOOTTNNSSRRLLHDCUMPGBFYWKV"
    for r in range(size):
        for c in range(size):
            if not grid[r][c]:
                grid[r][c] = rng.choice(common)
    return WordSearch(grid, placed, seed)


# --------------------------------------------------------------------------- minesweeper

class Minesweeper:
    """mines: rows of bools; numbers: mines around each cell. reveal(r, c) opens a cell (and the empty
    area round a 0); it returns the cells opened, or None on a mine. flag(r, c) toggles a flag. won()
    once every safe cell is open."""

    def __init__(self, mines, seed=0):
        self.mines, self.seed = mines, seed
        self.rows, self.cols = len(mines), len(mines[0])
        self.numbers = [[sum(1 for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                             if (dr or dc) and 0 <= r + dr < self.rows and 0 <= c + dc < self.cols
                             and mines[r + dr][c + dc]) for c in range(self.cols)] for r in range(self.rows)]
        self.open = [[False] * self.cols for _ in range(self.rows)]
        self.flags = [[False] * self.cols for _ in range(self.rows)]

    def reveal(self, r, c):
        if self.flags[r][c] or self.open[r][c]:
            return []
        if self.mines[r][c]:
            return None
        out, todo = [], [(r, c)]
        while todo:
            y, x = todo.pop()
            if self.open[y][x] or self.flags[y][x]:
                continue
            self.open[y][x] = True
            out.append((y, x))
            if self.numbers[y][x] == 0:
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        yy, xx = y + dr, x + dc
                        if 0 <= yy < self.rows and 0 <= xx < self.cols and not self.open[yy][xx]:
                            todo.append((yy, xx))
        return out

    def flag(self, r, c):
        if not self.open[r][c]:
            self.flags[r][c] = not self.flags[r][c]

    def won(self):
        return all(self.open[r][c] or self.mines[r][c] for r in range(self.rows) for c in range(self.cols))

    def to_dict(self):
        return {"mines": self.mines, "numbers": self.numbers, "seed": self.seed}


def minesweeper(cols=9, rows=9, mines=10, safe=None, seed=0):
    """A minefield; safe (r, c) and its neighbours have no mines, so the first click opens an area."""
    rng = random.Random(f"mines-{seed}")
    keep = set()
    if safe is not None:
        keep = {(safe[0] + dr, safe[1] + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
    cells = [(r, c) for r in range(rows) for c in range(cols) if (r, c) not in keep]
    chosen = set(rng.sample(cells, min(mines, len(cells))))
    return Minesweeper([[(r, c) in chosen for c in range(cols)] for r in range(rows)], seed)


# --------------------------------------------------------------------------- mazes

class Maze:
    """A perfect maze (one way between any two cells) of cols x rows cells. walls[r][c] is a set of the
    open sides ("n", "e", "s", "w"); solve(a, b) is the list of cells from a to b; grid() draws it as
    rows of "#" and "." (2n+1 across)."""

    STEP = {"n": (-1, 0), "s": (1, 0), "e": (0, 1), "w": (0, -1)}
    BACK = {"n": "s", "s": "n", "e": "w", "w": "e"}

    def __init__(self, cols, rows, open_, seed=0):
        self.cols, self.rows, self.open, self.seed = cols, rows, open_, seed

    def can(self, r, c, d):
        return d in self.open[r][c]

    def solve(self, a=(0, 0), b=None):
        b = b or (self.rows - 1, self.cols - 1)
        prev = {a: None}
        q = [a]
        for cell in q:
            if cell == b:
                break
            for d in self.open[cell[0]][cell[1]]:
                dr, dc = self.STEP[d]
                n = (cell[0] + dr, cell[1] + dc)
                if n not in prev:
                    prev[n] = cell
                    q.append(n)
        out, cell = [], b
        while cell is not None:
            out.append(cell)
            cell = prev[cell]
        return out[::-1]

    def grid(self):
        g = [["#"] * (2 * self.cols + 1) for _ in range(2 * self.rows + 1)]
        for r in range(self.rows):
            for c in range(self.cols):
                g[2 * r + 1][2 * c + 1] = "."
                if "e" in self.open[r][c]:
                    g[2 * r + 1][2 * c + 2] = "."
                if "s" in self.open[r][c]:
                    g[2 * r + 2][2 * c + 1] = "."
        return ["".join(row) for row in g]

    def to_dict(self):
        return {"cols": self.cols, "rows": self.rows, "open": [[sorted(s) for s in row] for row in self.open]}


def maze(cols=16, rows=12, seed=0, braid=0.0):
    """A maze carved by a random walk that backs up when stuck (long winding corridors). braid 0..1 knocks
    through that share of dead ends, making loops."""
    rng = random.Random(f"maze-{seed}")
    open_ = [[set() for _ in range(cols)] for _ in range(rows)]
    seen = {(0, 0)}
    stack = [(0, 0)]
    while stack:
        r, c = stack[-1]
        opts = [(d, r + dr, c + dc) for d, (dr, dc) in Maze.STEP.items()
                if 0 <= r + dr < rows and 0 <= c + dc < cols and (r + dr, c + dc) not in seen]
        if not opts:
            stack.pop()
            continue
        d, rr, cc = rng.choice(opts)
        open_[r][c].add(d)
        open_[rr][cc].add(Maze.BACK[d])
        seen.add((rr, cc))
        stack.append((rr, cc))
    if braid > 0:
        for r in range(rows):
            for c in range(cols):
                if len(open_[r][c]) == 1 and rng.random() < braid:
                    opts = [(d, r + dr, c + dc) for d, (dr, dc) in Maze.STEP.items()
                            if 0 <= r + dr < rows and 0 <= c + dc < cols and d not in open_[r][c]]
                    if opts:
                        d, rr, cc = rng.choice(opts)
                        open_[r][c].add(d)
                        open_[rr][cc].add(Maze.BACK[d])
    return Maze(cols, rows, open_, seed)
