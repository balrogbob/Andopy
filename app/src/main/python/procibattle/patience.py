"""Patience of every sort, from a description: how the cards are dealt, how they build on the piles, and where they
go. No window, no numpy.

    from procibattle import patience as P
    g = P.Patience(P.LAYOUTS["klondike"], seed=4)     # or a dict of your own: see DEFAULTS
    g.moves()                                         # [(src, dst), ...]; "draw" is a move too
    g.move(("tab", 6, 6), ("home", 0))                # the seventh card of the seventh pile goes home
    g.draw(), g.undo(), g.hint(), g.won(), g.stuck()
    P.fair_seed(P.LAYOUTS["klondike"], 4)             # the first seed from 4 on whose deal can be won

Places: ("tab", pile, card), ("waste",), ("cell", k), ("home", k). As somewhere to go, a pile is ("tab", pile).
Cards are procibattle.cards.Card.
"""

import heapq
import random

from . import cards

BUILDS = ("alternate", "suit", "colour", "any")
HOMES = ("suits", "runs", "chain")

DEFAULTS = {
    "decks": 1, "suits": 4,                 # suits 1 or 2: the deck has only spades, or spades and hearts
    "deal": [1, 2, 3, 4, 5, 6, 7],          # cards in each pile
    "face_up": 1,                           # how many of each pile's cards lie face up (99: all of them)
    "build": "alternate",                   # what goes on the next card up: the other colour, the same suit, the
                                            # same colour, or any
    "move": "build",                        # what moves together: "build" (cards in order by the rule above), "suit"
                                            # (in order and of one suit), "any" (whatever lies on a face-up card) or
                                            # "one" (a card at a time, but as many as the free spaces would allow)
    "empty": "king",                        # an empty pile takes a "king", "any" card, or "none"
    "cells": 0,                             # spaces that hold a card each
    "stock": "waste",                       # the cards left over: turned to a "waste" pile, dealt on the "piles"
    "draw": 1, "passes": 0,                 # cards turned at a time; times through the stock (0: any number)
    "home": "suits",                        # "suits": aces up to kings; "runs": a king down to an ace in one suit
                                            # leaves by itself; "chain": one pile that takes a card one up or down
    "wrap": False,                          # chain: a king goes on an ace, and an ace on a king
}
LAYOUTS = {
    "klondike": {},
    "klondike_three": {"draw": 3},
    "cells": {"deal": [7, 7, 7, 7, 6, 6, 6, 6], "face_up": 99, "move": "one", "empty": "any", "cells": 4},
    "spider": {"decks": 2, "suits": 1, "deal": [6, 6, 6, 6, 5, 5, 5, 5, 5, 5], "build": "any", "move": "suit",
               "empty": "any", "stock": "piles", "home": "runs"},
    "yukon": {"deal": [1, 6, 7, 8, 9, 10, 11], "face_up": 5, "move": "any"},
    "golf": {"deal": [5] * 7, "face_up": 99, "move": "one", "empty": "none", "build": "none", "home": "chain",
             "wrap": True, "passes": 1},
    "forty": {"decks": 2, "deal": [4] * 10, "face_up": 99, "build": "suit", "move": "one", "empty": "any",
              "passes": 1},
}
LAYOUT_NAMES = {"klondike": "Klondike", "klondike_three": "Klondike, three at a time", "cells": "Free cells",
                "spider": "Spider", "yukon": "Yukon", "golf": "Golf (one up or down)", "forty": "Forty thieves"}


def full(rules):
    out = dict(DEFAULTS, **rules)
    out["deal"] = list(out["deal"])
    return out


def check(rules):
    """What's wrong with a description, or ""."""
    r = full(rules)
    n = 52 * int(r["decks"])
    if int(r["decks"]) not in (1, 2) or int(r["suits"]) not in (1, 2, 4):
        return "one deck or two, of 1, 2 or 4 suits"
    if not 1 <= len(r["deal"]) <= 12 or any(not 0 <= int(c) <= 20 for c in r["deal"]):
        return "1 to 12 piles of up to 20 cards"
    if sum(r["deal"]) > n:
        return f"the piles take {sum(r['deal'])} cards, and there are only {n}"
    for key, ok in (("build", BUILDS + ("none",)), ("move", ("build", "suit", "any", "one")),
                    ("empty", ("king", "any", "none")), ("stock", ("waste", "piles")), ("home", HOMES)):
        if r[key] not in ok:
            return f"{key} should be one of {ok}"
    if not 0 <= int(r["cells"]) <= 8 or not 1 <= int(r["draw"]) <= 5 or int(r["passes"]) < 0:
        return "0 to 8 free spaces, 1 to 5 cards turned at a time"
    if r["home"] == "runs" and r["build"] == "none":
        return "with runs leaving by themselves, cards have to build on the piles"
    return ""


class Patience:
    """A game of patience (see the module doc). piles: lists of [card, face up]; waste, stock: lists of cards (the
    last is on top); cells: a card or None each; home: lists of cards."""

    def __init__(self, rules, seed=0, _deal=True):
        why = check(rules)
        if why:
            raise ValueError(why)
        r = self.rules = full(rules)
        self.seed = seed
        self.homes = {"suits": 4 * r["decks"], "runs": 4 * r["decks"], "chain": 1}[r["home"]]
        self.piles, self.stock, self.waste = [[] for _ in r["deal"]], [], []
        self.cells, self.home = [None] * r["cells"], [[] for _ in range(self.homes)]
        self.passes, self.moves_made, self.undone, self.past = 0, 0, 0, []
        self.count = 52 * r["decks"]
        if not _deal:
            return
        suits = {1: (0, 0, 0, 0), 2: (0, 1, 0, 1), 4: (0, 1, 2, 3)}[r["suits"]]
        pack = [cards.Card(k, s) for _ in range(r["decks"]) for s in suits for k in range(1, 14)]
        random.Random(seed * 7919 + 17).shuffle(pack)
        for i, n in enumerate(r["deal"]):
            for k in range(n):
                self.piles[i].append([pack.pop(), k >= n - r["face_up"]])
        self.stock = pack
        if r["home"] == "chain":
            self.home[0].append(self.stock.pop() if self.stock else self.piles[0].pop()[0])

    # ---- looking
    def _follows(self, card, on, how):
        """Whether a card goes on another by a way of building."""
        if card.rank != on.rank - 1 or how == "none":
            return False
        return (how == "any" or how == "alternate" and card.red != on.red or how == "suit" and card.suit == on.suit
                or how == "colour" and card.red == on.red)

    def run(self, i, k):
        """The cards from the kth of pile i to its end, if they may be picked up together (however many), else []."""
        pile = self.piles[i]
        if not 0 <= k < len(pile) or not pile[k][1]:
            return []
        got = [c for c, _ in pile[k:]]
        how = {"build": self.rules["build"], "one": self.rules["build"], "suit": "suit", "any": None}[
            self.rules["move"]]
        if how is not None and any(not self._follows(b, a, how) for a, b in zip(got, got[1:])):
            return []
        return got

    def cards_at(self, src):
        """The cards that would be picked up from a place, or []."""
        kind = src[0]
        if kind == "tab":
            return self.run(src[1], src[2])
        if kind == "waste":
            return self.waste[-1:]
        if kind == "cell":
            return [self.cells[src[1]]] if self.cells[src[1]] is not None else []
        if kind == "home" and self.rules["home"] == "suits":
            return self.home[src[1]][-1:]
        return []

    def _room(self, dst):
        """How many cards can go at once a card at a time, by the free spaces (rules["move"] == "one")."""
        free = sum(1 for c in self.cells if c is None)
        gaps = 0
        if self.rules["empty"] == "any":
            gaps = sum(1 for i, p in enumerate(self.piles) if not p and dst != ("tab", i))
        return (free + 1) * 2 ** gaps

    def legal(self, src, dst):
        got = self.cards_at(src)
        if not got or src[0] == dst[0] and src[1:2] == dst[1:2]:
            return False
        c, kind, r = got[0], dst[0], self.rules
        if kind == "tab":
            pile = self.piles[dst[1]]
            if r["move"] == "one" and len(got) > 1 and len(got) > self._room(("tab", dst[1])):
                return False
            if not pile:
                return r["empty"] == "any" or r["empty"] == "king" and c.rank == 13
            return pile[-1][1] and self._follows(c, pile[-1][0], r["build"])
        if len(got) > 1:
            return False
        if kind == "cell":
            return self.cells[dst[1]] is None and src[0] != "home"
        if kind == "home":
            pile = self.home[dst[1]]
            if r["home"] == "suits":
                if not pile:
                    return c.rank == 1 and src[0] != "home"
                return pile[-1].suit == c.suit and c.rank == pile[-1].rank + 1
            if r["home"] == "chain":
                gap = abs(c.rank - pile[-1].rank)
                return gap == 1 or bool(r["wrap"]) and gap == 12
        return False

    def can_draw(self):
        if self.rules["stock"] == "piles":
            return bool(self.stock)
        return bool(self.stock) or bool(self.waste) and self.rules["home"] != "chain" and (
            not self.rules["passes"] or self.passes + 1 < self.rules["passes"])

    def moves(self):
        """Every move there is: [(src, dst), ...], and "draw". (Of empty places that come to the same, one.)"""
        out, places = [], [("waste",)] + [("cell", k) for k in range(len(self.cells))]
        for i, pile in enumerate(self.piles):
            places += [("tab", i, k) for k in range(len(pile)) if pile[k][1]]
        to = [("home", k) for k in range(self.homes)] if self.rules["home"] != "runs" else []
        gap = next((i for i, p in enumerate(self.piles) if not p), None)
        to += [("tab", i) for i, p in enumerate(self.piles) if p or i == gap]
        cell = next((k for k, c in enumerate(self.cells) if c is None), None)
        if cell is not None:
            to.append(("cell", cell))
        for src in places:
            got = self.cards_at(src)
            if not got:
                continue
            ace = False
            for dst in to:
                if dst[0] == "cell" and src[0] == "cell" or not self.legal(src, dst):
                    continue
                if dst[0] == "tab" and not self.piles[dst[1]] and (
                        src[0] == "tab" and src[2] == 0):
                    continue                    # a whole pile to another empty place: nothing's changed
                if dst[0] == "home" and not self.home[dst[1]]:
                    if ace:
                        continue
                    ace = True
                out.append((src, dst))
        if self.can_draw():
            out.append("draw")
        return out

    # ---- playing
    def _keep(self):
        self.past.append(self.state())
        if len(self.past) > 400:
            del self.past[0]
        self.moves_made += 1

    def move(self, src, dst):
        """Moves a card, or a run of them. True if it was allowed."""
        src, dst = tuple(src), tuple(dst)
        if not self.legal(src, dst):
            return False
        self._keep()
        self._move(src, dst)
        return True

    def _move(self, src, dst):
        got = self.cards_at(src)
        if src[0] == "tab":
            pile = self.piles[src[1]]
            del pile[src[2]:]
            if pile:
                pile[-1] = [pile[-1][0], True]
        elif src[0] == "waste":
            self.waste.pop()
        elif src[0] == "cell":
            self.cells[src[1]] = None
        else:
            self.home[src[1]].pop()
        if dst[0] == "tab":
            self.piles[dst[1]] += [[c, True] for c in got]
            self._runs(dst[1])
        elif dst[0] == "cell":
            self.cells[dst[1]] = got[0]
        else:
            self.home[dst[1]].append(got[0])

    def _runs(self, i):
        """A king down to an ace of one suit at the end of a pile leaves for home (home "runs")."""
        if self.rules["home"] != "runs":
            return
        pile = self.piles[i]
        if len(pile) < 13 or pile[-1][0].rank != 1 or not all(up for _, up in pile[-13:]):
            return
        got = [c for c, _ in pile[-13:]]
        if got[0].rank == 13 and all(self._follows(b, a, "suit") for a, b in zip(got, got[1:])):
            del pile[-13:]
            if pile:
                pile[-1] = [pile[-1][0], True]
            self.home[next(k for k, h in enumerate(self.home) if not h)] = got[::-1]

    def draw(self):
        """Turns cards from the stock (or the waste back over, or deals one on each pile). True if it did."""
        if not self.can_draw():
            return False
        self._keep()
        self._draw()
        return True

    def _draw(self):
        if self.rules["stock"] == "piles":
            for i in range(len(self.piles)):
                if self.stock:
                    self.piles[i].append([self.stock.pop(), True])
                    self._runs(i)
        elif self.rules["home"] == "chain":
            self.home[0].append(self.stock.pop())
        elif self.stock:
            for _ in range(min(self.rules["draw"], len(self.stock))):
                self.waste.append(self.stock.pop())
        else:
            self.stock, self.waste = self.waste[::-1], []
            self.passes += 1

    def undo(self):
        if not self.past:
            return False
        n = self.moves_made
        self._put(self.past.pop())
        self.moves_made = n + 1
        self.undone += 1
        return True

    # ---- the end
    @property
    def home_count(self):
        """How many cards are home."""
        return sum(len(h) for h in self.home)

    def won(self):
        if self.rules["home"] == "chain":
            return not any(self.piles)
        return self.home_count == self.count

    def stuck(self):
        """Whether there's nothing left to do."""
        return not self.won() and not self.moves()

    def way(self, nodes=250):
        """The moves that win from here, if solve's search finds any in so many positions, else None."""
        g = Patience.from_dict(self.rules, self.to_dict())
        return _search(g, nodes)

    def hint(self):
        """A sensible move: (src, dst), "draw", or None if there's nothing worth doing."""
        best = max(((self._merit(m), -i, m) for i, m in enumerate(self.moves())), default=None)
        return best[2] if best is not None and best[0] > 0 else None

    def _merit(self, m):
        """How promising a move looks, more than 0 if it gets anywhere."""
        if m == "draw":
            return 1.0
        src, dst = m
        c = self.cards_at(src)[0]
        if dst[0] == "home":
            low = min((h[-1].rank if h else 0) for h in self.home) if self.rules["home"] == "suits" else 0
            return 9.0 if c.rank <= low + 2 else 5.0
        if src[0] == "home":
            return -1.0
        v = 0.0
        if src[0] == "tab":
            pile, k = self.piles[src[1]], src[2]
            if k == 0:
                v += 3.0 if self.rules["empty"] != "none" else 0.5
            elif not pile[k - 1][1]:
                v += 6.0 - 0.1 * k
            elif dst[0] == "tab" and self._follows(c, pile[k - 1][0], self.rules["build"]):
                a, b = pile[k - 1][0], self.piles[dst[1]][-1][0] if self.piles[dst[1]] else None
                if b is None or not (b.suit == c.suit and a.suit != c.suit):
                    return -1.0                 # it lies on a card of its own already
                v += 2.0
        elif src[0] == "waste":
            v += 3.0
        elif src[0] == "cell":
            v += 4.0
        if dst[0] == "cell":
            return -0.5
        if dst[0] == "tab":
            on = self.piles[dst[1]]
            if on and on[-1][0].suit == c.suit:
                v += 1.5
            if not on and c.rank != 13:
                v -= 2.5
        return v

    # ---- as data
    def state(self):
        return (tuple(tuple((c.rank, c.suit, up) for c, up in p) for p in self.piles),
                tuple((c.rank, c.suit) for c in self.stock), tuple((c.rank, c.suit) for c in self.waste),
                tuple((c.rank, c.suit) if c else None for c in self.cells),
                tuple(tuple((c.rank, c.suit) for c in h) for h in self.home), self.passes, self.moves_made)

    def _put(self, s):
        def of(v):
            return cards.Card(int(v[0]), int(v[1]))
        self.piles = [[[of(c), bool(c[2])] for c in p] for p in s[0]]
        self.stock, self.waste = [of(c) for c in s[1]], [of(c) for c in s[2]]
        self.cells = [of(c) if c else None for c in s[3]]
        self.home = [[of(c) for c in h] for h in s[4]]
        self.passes, self.moves_made = int(s[5]), int(s[6])

    def to_dict(self):
        """The game as plain data (the undo list isn't kept)."""
        return {"seed": self.seed, "state": self.state(), "undone": self.undone}

    @classmethod
    def from_dict(cls, rules, d):
        g = cls(rules, d["seed"], _deal=False)
        g._put(d["state"])
        g.undone = int(d["undone"])
        if len(g.piles) != len(g.rules["deal"]) or len(g.cells) != g.rules["cells"] or len(g.home) != g.homes:
            raise ValueError("the saved game is of another layout")
        return g


# --------------------------------------------------------------------------- can it be won?

def _far(g):
    """How far from won a position looks: the fewer cards buried, the better."""
    how = "suit" if g.rules["home"] == "runs" else g.rules["build"]
    v = 0.0
    for p in g.piles:
        if not p:
            v -= 3.0 if g.rules["empty"] != "none" else 0.0
            continue
        low, on = 99, None
        for c, up in p:
            if not up:
                v += 3.0
            if c.rank > low:
                v += 1.0                        # it lies on a lower card, which has to leave first
            low = min(low, c.rank)
            if on is not None and up and not g._follows(c, on, how):
                v += 1.5
            on = c if up else None
    v += 1.2 * sum(1 for c in g.cells if c is not None)
    if g.rules["home"] == "chain":
        return 4.0 * sum(len(p) for p in g.piles) - 2.5 * len(g.stock)
    return v + 2.0 * (g.count - g.home_count) + 0.6 * (len(g.stock) + len(g.waste))


def solve(rules, seed=0, nodes=400):
    """Tries to win a deal, knowing where every card is: the list of moves that does it, or None if it found none
    in so many positions (which doesn't mean there isn't one)."""
    return _search(Patience(rules, seed), nodes)


def _search(g, nodes):
    start = g.state()[:6]
    if g.won():
        return []
    came, heap, n = {start: (None, None)}, [(0.0, 0, start, 0)], 0
    looked, deep = 0, g.rules["home"] == "runs"         # (a run takes long to build: one line at a time, all the way)
    while heap and looked < nodes:
        _, _, here, depth = heapq.heappop(heap)
        looked += 1
        g._put(here + (0,))
        for m in g.moves():
            v = g._merit(m) if deep else 0.0
            if m == "draw":
                g._draw()
            else:
                if m[0][0] == "home":
                    continue
                g._move(*m)
            now = g.state()[:6]
            if now not in came:
                came[now] = (here, m)
                if g.won():
                    path = []
                    while came[now][0] is not None:
                        now, m = came[now]
                        path.append(m)
                    return path[::-1]
                n += 1
                heapq.heappush(heap, (-9 * depth - v if deep else _far(g) + 0.12 * depth, n, now, depth + 1))
            g._put(here + (0,))
    return None


def fair_seed(rules, seed=0, tries=40, nodes=400):
    """The first seed from one on whose deal solve() can win, or None if there's none among so many. A second or two
    for most layouts; the hardest ("forty") can be searched for minutes without an answer."""
    return next((seed + k for k in range(tries) if solve(rules, seed + k, nodes) is not None), None)
