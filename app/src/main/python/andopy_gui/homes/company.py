"""Friends in your home, and you in theirs. Whoever's home it is hosts: their houses stand on the street, as they build
them, and the others walk about in there with their own heads and hands. It's got a room of its own (net.py), and the
hub's stays open beside it: that's where the voices, the words and the invitations go.

    c = Company(home)                         # your own: a room's opened once the hub says somebody has been asked over
    c = Company(home, visiting())             # or a friend's: what the hub has you go to, if it does
    c.step(dt)                                # each frame
    c.rows(back), c.tags(look, back, eye)     # whoever's there, to be drawn, and their names

    Invitation(name, row)                     # what a friend's hub says of their home: a ValueError if it's nonsense

Only those who know the invitation's key are let in. A house is sent as its steps (shelf.pack): numbers and names, and
nobody's program is ever run by it. Guests build nothing; doors open for everybody, and loose things are everybody's to
take (moving.py).
"""
import base64
import collections
import hashlib
import ipaddress
import json
import math
import os
import re
import secrets
import threading
import time

import numpy as np

from andopy_gui import friends, net, pieces, vr
from andopy_gui.homes import moving, shelf as shelves

GAME, SEATS = "andopy-home/1", 8
VISIT = "ANDOPY_HOME_VISIT"                              # set by the hub: whose home it is, and how to get there
EVERY, LOOK = 1.0 / 12, 0.4                              # seconds between words of where you are; looks at the houses
PACE, PART = 400_000, 120_000                            # bytes a second, to all of them; and in one message
KNOCK = 8.0                                              # seconds somebody has to show the key
FAR = 5_000_000                                          # millimetres: the street's long
MOST, REACH = 64, 2000                                   # houses of one player's, and the last plot's number
KEY, CODE, MARK = (re.compile(q) for q in (r"[0-9a-f]{16}", r"[A-Za-z0-9\-]{0,16}", r"[0-9a-f]{20}"))
NONSENSE = (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError, RecursionError)


class Invitation:
    """To a friend's home. row: [addresses, port, code, key], as details() has it."""

    def __init__(self, name, row):
        ats, port, code, key = row
        if type(ats) is not list or len(ats) > 4 or type(port) is not int or not 0 <= port < 65536 or \
                type(code) is not str or not CODE.fullmatch(code) or type(key) is not str or not KEY.fullmatch(key):
            raise ValueError("no invitation")
        self.name, self.ats, self.port, self.code, self.key = name, [], port, code, key
        for a in ats:
            if type(a) is not str or len(a) > 40:
                raise ValueError("no address")
            q = ipaddress.ip_address(a)
            if not (q.is_global or q.is_multicast or q.is_unspecified):      # (it's on a network of your own, or none)
                self.ats.append(a)

    def way(self, relay="", host=""):
        """What the home's program needs to know (VISIT). relay: the hub's room's; host: its host's address, if it's
        their home."""
        near = {a.rsplit(".", 1)[0] for a in net.addresses()}
        ats = sorted(self.ats, key=lambda a: a.rsplit(".", 1)[0] not in near)
        ats = ([host] if host else []) + [a for a in ats if a != host]
        to = [self.code] if relay else [f"[{a}]:{self.port}" if ":" in a else f"{a}:{self.port}" for a in ats]
        return {"name": self.name, "to": to, "relay": relay, "key": self.key}


def visiting():
    """Whose home the hub has you go to, or None: your own."""
    try:
        d = json.loads(os.environ.get(VISIT) or "null")
    except ValueError:
        return None
    return d if isinstance(d, dict) and isinstance(d.get("to"), list) else None


class Theirs:
    """A shelf.Shelf's place, in somebody else's home: nothing's kept."""

    def __init__(self):
        self.homes, self.hour, self.names, self.where = {}, 10.0, [], ""

    def new_name(self, base="house"):
        return base

    def note(self):
        pass


def _mark(data):
    return hashlib.sha256(data).hexdigest()[:20]


class Company:
    """See the module's doc. on: whether there's a room; ready: whether all that's to be there is; lost: why a friend's
    home can't be gone to, or ""."""

    def __init__(self, home, visit=None):
        self.home, self.visit, self.own = home, visit, visit is None
        self.host = "" if self.own else net.clean(visit.get("name", ""))
        self.room, self.key, self.lost = None, secrets.token_hex(8), ""
        self.friends, self.let, self._knocked = {}, set(), {}
        self.marks, self._have, self._coming = {}, {}, {}        # {plot: its house's mark}: what's to be there; what is
        self._was, self._parcels, self._known, self._said = {}, {}, False, None
        self._out, self._can = collections.deque(), 0.0
        self._t = self._look_t = 0.0
        self._doors, self._doors_t = {}, 0.0
        self._mine, self._worn, self._packing = None, {}, None
        self._glow, self._tags = None, None
        self.things = moving.Moving(self)
        self._to = [] if self.own else [str(q) for q in visit["to"][:5]]
        if not self.own:
            self._next()

    on = property(lambda self: self.room is not None and self.room.state in ("open", "away"))
    ready = property(lambda self: self.own or self._said is not None and self._have == self.marks)
    there = property(lambda self: [q for q in self.friends.values() if q.head is not None and
                                   (p := self.room.people.get(q.id)) is not None and not p.away] if self.on else [],
                     doc="The friends who are about: meet.Friends.")

    # ------------------------------------------------------------------ the room
    def _next(self):
        """(a guest's) The next way there is to it."""
        if not self._to:
            self.lost = self.lost or f"{self.host} isn't at home any more"
            return
        relay = str(self.visit.get("relay") or "")
        self.room = net.join(GAME, self._name(), self._to.pop(0), relay=relay or None)

    def _name(self):
        k = friends.link()
        return str(k.its.get("me") or net.settings()["name"]) if k is not None else net.settings()["name"]

    def _open(self, link):
        self.room = net.host(GAME, self._name(), SEATS, relay=str(link.its.get("relay") or "") or None, find=False)
        self._known = False

    def details(self):
        """What an invitation says: [addresses, port, code, key]; or None, while there's no room."""
        r = self.room
        if r is None or not r.hosting or r.state != "open" or not (r.addresses or r.code):
            return None
        return [[a.split(":")[0] for a in r.addresses[:4]], friends._port(r) if r.addresses else 0, r.code, self.key]

    def step(self, dt):
        link = friends.link()
        if link is not None:
            if self.own and self.home.strays is None:
                link.mine["home"] = {"at": self.details()}
                if self.room is None and link.its.get("over"):
                    self._open(link)
            link.mine["with"] = [q.name for q in self.friends.values()]
        if self.room is None:
            return
        for what, who, msg in self.room.events():
            self._event(what, who, msg)
        if self.room is None:
            return
        if self.room.state == "closed":
            return self._closed()
        for q in self.friends.values():
            q.step(dt)
        if self.room.state != "open":
            return
        if self.own:
            self._look(dt)
            for who, since in list(self._knocked.items()):
                if time.monotonic() - since > KNOCK:
                    del self._knocked[who]
                    self.room.kick(who, "You haven't been asked over.")
        elif self.room.me is not None and self.room.me not in self.let:
            self.let = {0, self.room.me}
            self.room.send(["key", str(self.visit.get("key"))], to=0)
        self._introduce()
        self._t += dt
        if self._t >= EVERY:
            self._t = 0.0
            self.room.send(self._me(), key="at")
        self._tell_doors(dt)
        self.things.step(dt)
        self._can = min(PACE, self._can + PACE * dt)
        while self._out and self._can > 0:
            to, msg = self._out.popleft()
            if to in self.room.people:
                self.room.send(msg, to=to)
                self._can -= len(msg[-1]) + 60

    def _closed(self):
        why, was = self.room.why, self._said is not None
        self.room = None
        for q in self.friends.values():
            q.who.close()
        self.friends, self.let = {}, set()
        self._knocked.clear()
        self._out.clear()
        if self.own:                                     # (it's opened again, if somebody's still to come)
            self.home.say(why or "Your guests have gone")
        elif was:
            self.lost = f"{self.host} has gone, and their home with them"
        else:
            self.lost = f"{self.host}'s home can't be got to: {why}" if why else ""
            self._next()
            if self.room is not None:
                self.lost = ""

    def _me(self):
        """Where you are, to send."""
        from andopy_gui.hub import meet
        h, s, W = self.home, self.home.stage, None
        if s is not None and s.world.on:
            W = h._seat()
        return meet.here("street", h.walker.at, h.head(), s if W is not None else None, W, h.yaw, h.pitch)

    def _event(self, what, who, msg):
        if what == "msg":
            if self.own and who not in self.let:
                return self._knock(who, msg)
            try:
                self._heard(who, msg)
            except NONSENSE:
                pass
        elif what in ("came", "back"):
            if self.own and who not in self.let:
                self._knocked[who] = time.monotonic()
            elif self.own:
                self._greet(who)
            elif what == "back" and who == self.room.me:
                self._mine = None                        # (they may have missed who you are)
        elif what == "left":
            self.let.discard(who)
            self._knocked.pop(who, None)
            self.things.gone(who)
            q = self.friends.pop(who, None)
            if q is not None:
                q.who.close()
                self.home.say(f"{q.name} has gone")

    def _knock(self, who, msg):
        if type(msg) is list and len(msg) == 2 and msg[0] == "key" and type(msg[1]) is str and \
                secrets.compare_digest(msg[1].encode(), self.key.encode()):
            self._knocked.pop(who, None)
            self.let.add(who)
            return self._greet(who)
        if type(msg) is list and msg[:1] == ["key"]:
            self._knocked.pop(who, None)
            self.room.kick(who, "You haven't been asked over.")

    def _friend(self, who):
        q = self.friends.get(who)
        if q is None:
            from andopy_gui.hub import meet
            p = self.room.people.get(who)
            if p is None or who == self.room.me:
                raise ValueError("nobody")
            q = self.friends[who] = meet.Friend(who, p.name)
            q.far = FAR
            self._tell(who)
            self.home.say(f"{q.name} is here")
            self.home.sound("discovery", 0.3)
        return q

    # ------------------------------------------------------------------ what's said
    def _heard(self, who, m):
        what = m[0]
        if who == 0 and what == "street":
            return self._street(m[1], m[2])
        if who == 0 and what == "house":
            return self._house(*m[1:])
        if what == "door":
            return self._door(*m[1:])
        if what == "lies":
            return self.things.heard(who, m[1])
        q = self._friend(who)
        if what == "at":
            q.heard_at(*m[1:])
        elif what == "who":
            q.wear(m[1], m[2])
        elif what == "piece":
            q.worn(*m[1:])

    def _introduce(self):
        """Who you are, once that's known, and whenever it's something else."""
        from andopy_gui.hub import avatar
        said = vr.settings()
        now, names = said.get("avatar"), said.get("worn") if isinstance(said.get("worn"), dict) else {}
        now = {k: now.get(k, v) for k, v in avatar.FIRST.items()} if isinstance(now, dict) else dict(avatar.FIRST)
        if self._packing is None:                        # (what you've made to wear: that takes a moment)
            self._packing = {}

            def pack(names={u: names[u] for u in ("outfit", "avatar") if names.get(u)}, by=self._name()):
                got = {}
                for use, name in names.items():
                    try:
                        got[use] = pieces.pack(pieces.Shelf().open(name), by)
                    except Exception:  # noqa: BLE001  (it's been thrown out, or spoilt)
                        pass
                self._packing = got
            threading.Thread(target=pack, daemon=True).start()
        mine = now, self._packing
        if self._mine != mine:
            self._mine, self._worn = mine, dict(self._packing)
            for who in [p for p in self.room.people if p != self.room.me and (not self.own or p in self.let)]:
                self._tell(who)

    def _tell(self, who):
        if self._mine is not None:
            self.room.send(["who", self._mine[0], {u: _mark(p) for u, p in self._worn.items()}], to=who)
            for use, parcel in self._worn.items():
                self._send(who, ["piece", use, _mark(parcel)], parcel)

    def _send(self, who, head, data):
        n = max(1, math.ceil(len(data) / PART))
        self._out.extend((who, [*head, i, n, base64.b64encode(data[i * PART:(i + 1) * PART]).decode()])
                         for i in range(n))

    # ------------------------------------------------------------------ the houses
    def _greet(self, who):
        """(the host's) All there is, for somebody new; what's nearest first."""
        self._tell(who)
        if self._known:
            self.room.send(["street", *self._said], to=who)
            for n in sorted(self._parcels, key=abs):
                self._send(who, ["house", n, self.marks[n]], self._parcels[n])
        for (n, k, step, i), d in self._all_doors():
            if d.share > 0.02:
                self.room.send(["door", n, k, step, i, int(100 * d.share)], to=who)
        self.things.greet(who)

    def _look(self, dt):
        """(the host's) Whether anything's been built since: a house at a time."""
        self._look_t -= dt
        if self._look_t > 0 and self._known:
            return
        self._look_t, h = LOOK, self.home
        new = []
        for n in sorted({*h.shelf.homes, *h.houses}, key=abs)[:MOST]:
            if abs(n) > REACH or h.on == n and h.builder.busy:
                continue
            b = h._house(n)
            was = self._was.get(n)
            now = b, b.steps, len(b.steps), tuple(b.colours.items())
            if was is not None and was[0] is b and was[1] is b.steps and was[2:] == now[2:]:
                continue
            self._was[n] = now
            if b.steps:
                parcel = shelves.pack(b, self._name())
                if len(parcel) > shelves.SMALL:
                    h.say(f"{b.name} is too much to be sent: your guests can't see it")
                    continue
                self._parcels[n], self.marks[n] = parcel, _mark(parcel)
                new.append(n)
            else:
                self._parcels.pop(n, None)
                self.marks.pop(n, None)
            if not self._known:
                return                                   # (the rest in the next frames)
            break
        said = {str(n): m for n, m in self.marks.items()}, int(h.shelf.hour * 60) % 1440
        first, self._known = not self._known, True
        if said != self._said:
            self._said = said
            for who in self.let:
                self.room.send(["street", *said], to=who)
        for who in self.let:
            for n in sorted(self._parcels, key=abs) if first else new:
                self._send(who, ["house", n, self.marks[n]], self._parcels[n])

    def _street(self, marks, minutes):
        """(a guest's) What stands where, and what time it is there."""
        if type(marks) is not dict or len(marks) > MOST or type(minutes) is not int or not 0 <= minutes < 1440 or \
                any(type(m) is not str or not MARK.fullmatch(m) for m in marks.values()):
            raise ValueError("no such street")
        now = {int(n): m for n, m in marks.items()}
        if any(abs(n) > REACH for n in now):
            raise ValueError("nowhere on the street")
        self.marks, self._said = now, (marks, minutes)
        for n in [n for n in self._have if n not in now]:
            del self._have[n]
            self.home.arrive(n, shelves.plot())
        self._coming = {n: p for n, p in self._coming.items() if n in now and p.mark == now[n]}
        self.home.at_hour(minutes / 60)

    def _house(self, n, mark, i, of, text):
        from andopy_gui.hub import lent
        if type(n) is not int or self.marks.get(n) != mark or type(text) is not str or len(text) > PART * 2:
            return                                       # (there's a newer one on its way)
        if self._have.get(n) == mark:
            return
        if i == 0:
            self._coming[n] = lent.Parts(mark, PART)
        try:
            whole = self._coming[n].add(i, of, base64.b64decode(text, validate=True))
            if whole is None:
                return
            if _mark(whole) != mark:
                raise ValueError("it isn't what it says")
            b, _ = shelves.unpack(whole)
        except NONSENSE:                                 # (a plot without a house, then)
            self._have[n] = mark
            raise
        finally:
            if n in self._coming and i == of - 1:
                del self._coming[n]
        self._have[n] = mark
        self.home.arrive(n, b)

    # ------------------------------------------------------------------ doors
    def _all_doors(self):
        """((plot, which of its buildings, the door's step, which leaf), site.Door) of all that are near."""
        for n, q in self.home.plots.items():
            for k, s in enumerate(q.sites):
                seen = collections.Counter()
                for d in s.doors.values():
                    yield (n, k, d.step, seen[d.step]), d
                    seen[d.step] += 1

    def _tell_doors(self, dt):
        """Those you've opened, or have in your hand."""
        self._doors_t += dt
        for k, d in self._all_doors():
            held = any(h is not None for h in d.leaf.hold)
            if held and self._doors_t < EVERY or not held and d.want is None:
                continue
            v = int(100 * (d.share if held else d.want))
            if self._doors.get(k) != v:
                self._doors[k] = v
                for who in self.let - {self.room.me} if self.own else (None, ):
                    self.room.send(["door", *k, v], to=who)
        if self._doors_t >= EVERY:
            self._doors_t = 0.0

    def _door(self, n, k, step, i, share):
        if any(type(v) is not int for v in (n, k, step, i, share)) or not 0 <= share <= 100:
            raise ValueError("no such door")
        d = next((d for at, d in self._all_doors() if at == (n, k, step, i)), None)
        if d is not None and not any(h is not None for h in d.leaf.hold):
            self._doors[n, k, step, i] = share
            d.want = share / 100

    # ------------------------------------------------------------------ to be seen
    def rows(self, back):
        """[(Thing, matrix, pose)] of whoever's there."""
        return [(t, back @ m, pose) for q in self.there for t, m, pose in q.who.rows()]

    def tags(self, look, back, eye, talks=()):
        """Their names, over their heads. talks: the names of those who are being heard."""
        some = self.there
        if not some:
            return
        from andopy_gui.hub import meet, place
        if self._glow is None:
            self._glow, self._tags = place.Glow(), meet.Tags()
        self._glow.begin(look)
        self._tags.draw(some, self._glow, back, np.asarray(eye, float), lambda q: q.name in talks)

    def close(self):
        if self.room is not None:
            self.room.close()
            self.room = None
        for q in self.friends.values():
            q.who.close()
        self.friends = {}
        if self._tags is not None:
            self._tags.close()
