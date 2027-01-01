"""Loose things, the same for everybody who's over (company.py). Each program has its own physics: whoever has a thing
in their hand, or was the last to, says where it is until it lies still; for all the others the host does.

    m = Moving(company)
    m.step(dt)                                # each frame, before the world's own step
    m.heard(who, rows)                        # what somebody says of them: a ValueError if it's nonsense
    m.greet(who)                              # (the host's) what isn't where it was built, for somebody new

A place belongs to a house as it was built (its mark): in one that's been changed since, all is back where it was put.
A Game Maker level's things go the same way (maker/company.py: Lying).
"""
import math
import time

import numpy as np

from andopy_gui import physics

EVERY, QUIET = 1.0 / 12, 1.0                             # seconds between words of them; till it's nobody's any more
ROWS, MOST = 24, 2000                                    # things in one message, and that are remembered
FAR, FAST, WHIRL = 5_000_000, 60_000, 200_000            # mm, mm/s and a thousandth of a radian a second, at most
NEAR, TURNED = 0.004, 2e-5                               # what's no move at all
LIES, MOVES, HELD = 0, 1, 2
LONG = 160                                               # letters in a thing's name


def _whole(v, n, most):
    if type(v) is not list or len(v) != n or any(type(a) is not int or abs(a) > most for a in v):
        raise ValueError("no such numbers")
    return np.array(v, float)


class Moving:
    """See the module's doc."""

    def __init__(self, company):
        self.c = company
        self.known = {}                                  # {(plot, which building, label): (mark, place, quaternion)}
        self.off = set()                                 # those that aren't where they were built
        self._theirs, self._mine = {}, set()             # {thing: [who moves it, when they said so, where to]}; yours
        self._seen, self._said, self._t = {}, set(), 0.0

    @property
    def own(self):
        """Whether it's ours to say where all the rest is."""
        return self.c.own

    @property
    def me(self):
        return self.c.room.me

    def mark(self, n):
        return self.c.marks.get(n, "")

    def tells(self, key, held):
        """Whether it's ours to say where this one is."""
        return self.own or key in self._mine

    def _all(self):
        """(thing, its house's mark, whether it can be taken, site.Loose) of all that are near."""
        c = self.c
        for n, plot in c.home.plots.items():
            mark = self.mark(n)
            if c.own or c._have.get(n) == mark:
                for k, s in enumerate(plot.sites):
                    for name, q in s.loose.items():
                        if q.body is not None:
                            yield (n, k, name), mark, s.free, q

    def step(self, dt):
        now, seen, rows = time.monotonic(), {}, []
        self._t += dt
        say = self._t >= EVERY
        if say:
            self._t = 0.0
        for key, mark, free, q in self._all():
            b = q.body
            if not free:                                 # (it's being built: all of it is back)
                self._mine.discard(key)
                if key in self.off and key in self.known:
                    self.off.discard(key)
                    self._note(key, mark, q.home[:3, 3], physics.quaternion(q.home[:3, :3]))
                    rows.append(self._row(key, LIES))
                continue
            seen[key] = b, mark
            if self._seen.get(key) != seen[key]:
                was = self.known.get(key)
                if was is not None and was[0] == mark and key in self.off:
                    b.put(was[1:])
                    b.rest()
                else:
                    self.off.discard(key)
                    self._note(key, mark, b.p, b.q)
            held, by = bool(b.held), self._theirs.get(key)
            if held:
                self._theirs.pop(key, None)
                self._mine.add(key)
            elif by is not None and now - by[1] < QUIET:
                if by[2] is not None:
                    self._follow(b, by[2], dt)
                continue
            elif by is not None:
                del self._theirs[key]
            if not say or key not in self.known or not self.tells(key, held):
                continue
            p, turn = b.p, b.q
            _, was_p, was_q = self.known[key]
            if held or key in self._said or math.dist(p, was_p) > NEAR or 1 - abs(float(turn @ was_q)) > TURNED:
                how = HELD if held else LIES if b.asleep else MOVES
                self._note(key, mark, p, turn)
                self.off.add(key)
                rows.append(self._row(key, how, b.speed, b.turning))
                if how == LIES:
                    self._said.discard(key)
                    self._mine.discard(key)
                else:
                    self._said.add(key)
            elif b.asleep:
                self._mine.discard(key)
        self._seen = seen
        self._mine &= set(seen)
        self._said &= set(seen)
        self._send(rows)

    @staticmethod
    def _follow(b, to, dt):
        """What's in somebody's hand goes where that goes, and doesn't fall between two words of it."""
        share = 1.0 - math.exp(-16.0 * dt)
        p, q = b.p, b.q
        far = math.dist(p, to[0])
        p = p + (to[0] - p) * (share if far < 3.0 else 1.0)
        q = q * (1 - share) + to[1] * share * (1.0 if q @ to[1] >= 0 else -1.0)
        b.put((p, q / np.linalg.norm(q)))

    def _note(self, key, mark, p, q):
        if key in self.known or len(self.known) < MOST:
            self.known[key] = mark, np.array(p, float), np.array(q, float)

    def _row(self, key, how, speed=(0, 0, 0), turning=(0, 0, 0)):
        mark, p, q = self.known[key]
        v, w = (np.clip(np.nan_to_num(np.asarray(a, float)) * 1000, -m, m) for a, m in ((speed, FAST),
                                                                                       (turning, WHIRL)))
        return [*key, mark, *([int(round(float(a))) for a in s] for s in (p * 1000, q * 10000, v, w)), how]

    def _send(self, rows, to=None):
        c = self.c
        for i in range(0, len(rows), ROWS):
            for who in [to] if to is not None else c.let - {c.room.me} if c.own else (None, ):
                c.room.send(["lies", rows[i:i + ROWS]], to=who)

    def greet(self, who):
        self._send([self._row(k, LIES) for k in sorted(self.off) if k in self.known and
                    self.known[k][0] == self.mark(k[0])], to=who)

    def gone(self, who):
        """They've left: what they were moving is everybody's again."""
        self._theirs = {k: v for k, v in self._theirs.items() if v[0] != who}

    def heard(self, who, rows):
        if type(rows) is not list or len(rows) > ROWS:
            raise ValueError("no such things")
        bodies = {key: q.body for key, _, free, q in self._all() if free}
        for n, k, name, mark, p, q, v, w, how in rows:
            if type(n) is not int or type(k) is not int or type(name) is not str or len(name) > LONG or \
                    type(mark) is not str or how not in (LIES, MOVES, HELD):
                raise ValueError("no such thing")
            p, q = _whole(p, 3, FAR) / 1000, _whole(q, 4, 10001) / 10000
            v, w = _whole(v, 3, FAST) / 1000, _whole(w, 3, WHIRL) / 1000
            size = float(np.linalg.norm(q))
            if not 0.9 < size < 1.1:
                raise ValueError("no such way round")
            q /= size
            key = n, k, name
            if mark != self.mark(n):
                continue                                 # (of a house that's been changed since)
            b = bodies.get(key)
            if b is not None and b.held:
                if how != HELD or who > self.me:
                    continue
                for g in list(b.held):                   # (both have it: it's the one's who was here first)
                    g.drop()
                b.like(friction=0.6)
            self._note(key, mark, p, q)
            self.off.add(key)
            self._mine.discard(key)
            self._said.discard(key)
            if how == LIES:
                self._theirs.pop(key, None)
            else:
                self._theirs[key] = [who, time.monotonic(), (p, q) if how == HELD else None]
            if b is not None and how != HELD:
                b.put((p, q), v, w)
                if how == LIES:
                    b.rest()
