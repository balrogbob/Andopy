"""Friends in the hub: one of you hosts a room, and the others are in their house: walking about as they've made
themselves, with their own heads and hands if they're in headsets, before the host's portals.

    m = meet.Meet(shelf, pieces_shelf, sound)
    m.step(dt, me)                            # each frame, wherever the hub is. me: here(...), or None: nothing new
    m.doors                                   # the host's portals, for a guest: [Door], or None: your own
    m.rows("hall"), m.tags("hall", glow, back, eye)      # whoever's there too, to be drawn, and their names
    m.draw(f)                                 # the window: "back" when that's been read

All that comes from others is numbers, names and words, and each is checked. A portal is a title and a picture: it opens
if you have the very same world yourself. If you haven't, and the host lends theirs, you can ask for it; it's a program,
so it's kept and run only once you've said yes (hub/lent.py). Everybody runs a world on their own device, and once the
host's in the same one, theirs is the game that all of you are in (andopy_gui.friends: gone() and home() say where you
are, and _games() passes it on). What somebody's made is steps and numbers
(andopy_gui.pieces), and it's on your shelf only when you say so.

Whoever's here can be asked over to your own home: ask_over(). You go there, it opens a room of its own (homes.company),
and they've an invitation to it. This room stays as it is, for the voices, the words and more invitations.
"""
import base64
import collections
import hashlib
import math
import os
import queue
import re
import threading
import time
import zlib

import numpy as np
from procibattle import pngio
from procibattle.hifi.geo import place as put

from andopy_gui import friends, net, pieces, presence, programs, scene, vr
from andopy_gui.hub import avatar, house, lent, playhall, shown, voice
from andopy_gui.hub import place as P
from andopy_gui.homes import company

GAME = "andopy-hub/1"
SEATS = 8
EVERY = 1.0 / 12                                         # seconds between words of where you are
PACE = 400_000                                           # bytes a second for pictures and pieces, to all of them
PART = 120_000                                           # bytes of a piece in one message
PICTURE = 320, 200                                       # a portal's, at most
MOST_DOORS = 200
PHRASES = ("Hello!", "Over here", "Follow me", "Wait for me", "Look at this", "Yes", "No", "Back soon")
SPOKEN = 7.0                                             # seconds that words hang over somebody's head
USES = ("outfit", "avatar", "gift")
MARK = re.compile(r"[0-9a-f]{8,64}")


# --------------------------------------------------------------------------- what's sent, and what's believed of it

def here(where, feet, eyes, stage=None, world=None, yaw=0.0, pitch=0.0, sits=False):
    """Where you are, to send. where: which place; feet: (x, y, z), the floor under your eyes; eyes: (x, y, z); with a
    headset its stage, and world, the matrix from its room to the house."""
    feet = np.array((eyes[0], feet[1], eyes[2]), float)
    row = presence.tell(stage, feet, world) if stage is not None else None
    if row is None:
        m = put(eyes, yaw) @ put(pitch=-pitch)
        row = [presence._row(m, feet), None, None]
    return ["at", where, [int(round(v * 1000)) for v in feet], row, bool(sits)]


def looks(d):
    """What somebody says they look like, or a ValueError."""
    some = {"people": avatar.PEOPLES, "parts": avatar.PARTS, "role": avatar.CLOTHES}
    if type(d) is not dict or any(d.get(k) not in [n for n, _ in v] for k, v in some.items()) or \
            type(d.get("looks")) is not int or not 0 < d["looks"] < 1 << 31:
        raise ValueError("nobody looks like that")
    return {k: d[k] for k in avatar.FIRST}


def packed(path):
    """A picture file, as the end of a message: [wide, high, text]."""
    a = np.asarray(pngio.read_png(path))[..., :3]
    k = max(1, math.ceil(max(a.shape[1] / PICTURE[0], a.shape[0] / PICTURE[1])))
    h, w = a.shape[0] // k, a.shape[1] // k
    a = a[:h * k, :w * k].reshape(h, k, w, k, 3).astype(np.uint16).mean((1, 3)).astype(np.uint8) & 0xFC
    a = np.diff(a, axis=1, prepend=np.zeros((h, 1, 3), np.uint8))        # (what's next to it is much the same)
    return [w, h, base64.b64encode(zlib.compress(a.tobytes(), 9)).decode()]


def unpacked(w, h, text):
    """That as pixels again: (h, w, 3), or a ValueError."""
    if type(w) is not int or type(h) is not int or not (8 <= w <= PICTURE[0] and 8 <= h <= PICTURE[1]) or \
            type(text) is not str or len(text) > 250_000:
        raise ValueError("no picture of a portal's")
    z = zlib.decompressobj()
    try:
        raw = z.decompress(base64.b64decode(text, validate=True), w * h * 3 + 1)
    except zlib.error as e:
        raise ValueError(str(e)) from None
    if len(raw) != w * h * 3:
        raise ValueError("a picture of another size")
    return np.cumsum(np.frombuffer(raw, np.uint8).reshape(h, w, 3), axis=1, dtype=np.uint8)


class Door:
    """A portal of the host's. mine: your own World, if you have the very same; pixels: its picture, once it's come."""
    draws, own, env = True, False, {}

    def __init__(self, title, about, kind, mark):
        if kind not in ("world", "windows", "words") or type(mark) is not str or not MARK.fullmatch(mark) or \
                type(title) is not str or type(about) is not str:
            raise ValueError("no portal")
        self.title, self.about, self.kind, self.mark = net.clean(title, 40), net.clean(about, 160), kind, mark
        self.name, self.picture, self.path = "~" + mark, "", None
        self.mine, self.pixels = None, None


class Guest(avatar.Avatar):
    """How a friend looks: what they've chosen, and what they've made to wear."""

    def __init__(self):
        super().__init__(mine=False)
        self.parcels = {}                                # {"outfit" or "avatar": (its mark, the bytes)}

    def _clothes(self):
        return None, *(self.parcels[u][0] if u in self.parcels else "" for u in ("outfit", "avatar"))

    def _piece(self, use, name):
        return pieces.unpack(self.parcels[use][1])[0]


class Friend:
    """Somebody else in the room."""

    def __init__(self, id, name):
        self.id, self.name = id, name
        self.who, self.seen = Guest(), presence.Seen()
        self.where, self.sits, self.at, self.to = "", False, None, None
        self.words, self.age = "", 99.0                  # what they've said, and how long ago
        self.wants, self.parts = {}, {}                  # what they wear: {use: mark}; {use: [mark, n, the parts]}
        self.going, self.head = 0.0, None
        self.world = ""                                  # the mark of the one they're in, or ""
        self.far = 200_000                               # millimetres: they're no further from the middle than that

    def heard_at(self, where, feet, row, sits):
        if type(where) is not str or type(sits) is not bool or type(feet) is not list or len(feet) != 3 or \
                any(type(v) is not int or abs(v) > self.far for v in feet) or row is None:
            raise ValueError("nowhere in the hub")
        self.seen.heard(row)
        to = np.array(feet, float) / 1000
        where = net.clean(where, 60)
        if self.at is None or where != self.where or float(np.linalg.norm(to - self.at)) > 2.5:
            self.at = to.copy()
        self.to, self.where, self.sits = to, where, sits

    def step(self, dt):
        self.age += dt
        self.seen.step(dt)
        if self.at is None or self.seen.now[0] is None:
            return
        was = self.at
        self.at = was + (self.to - was) * min(1.0, dt * 10.0)
        fast = float(np.linalg.norm((self.at - was)[[0, 2]])) / max(dt, 1e-3)
        self.going += (min(5.0, fast) - self.going) * min(1.0, dt * 6.0)
        head = self.seen.head()
        yaw, pitch = self.seen.looks()
        shift = np.array((self.at[0], 0.0, self.at[2]))
        hands = []
        for i in range(2):
            h = self.seen.hand(i)
            if h is not None:
                h[:3, 3] += shift
            hands.append(None if h is None else (h, self.seen.shapes[i]))
        self.head = head[:3, 3] + self.at
        self.who.step(dt, (self.at[0], self.at[2]), head[:3, 3] + shift, yaw, pitch, self.going, hands,
                      sits=self.sits)
        if self.who.who is not None:                     # (they've been made)
            self.who.matrix[1, 3] += self.at[1]

    def wear(self, now, worn):
        """What they say they look like, and the marks of what they've made to wear."""
        now = looks(now)
        if type(worn) is not dict or any(u not in USES[:2] or not MARK.fullmatch(k) for u, k in worn.items()):
            raise ValueError("nothing anybody wears")
        self.who.choose(**now)
        self.wants = worn
        self.who.parcels = {u: p for u, p in self.who.parcels.items() if worn.get(u) == p[0]}

    def worn(self, use, mark, i, n, text):
        """A part of something they wear."""
        whole = self.part(use, mark, i, n, text)
        if whole is not None and self.wants.get(use) == mark:
            self.who.parcels = {**self.who.parcels, use: (mark, whole)}

    def part(self, use, mark, i, n, text):
        """A part of a piece. All its bytes, once they're all here."""
        if use not in USES or type(mark) is not str or not MARK.fullmatch(mark) or type(i) is not int or \
                type(n) is not int or not 0 <= i < n <= 1 + pieces.SMALL // PART or type(text) is not str:
            raise ValueError("no part of a piece")
        got = self.parts.get(use)
        if i == 0:
            got = self.parts[use] = [mark, n, []]
        if got is None or got[:2] != [mark, n] or len(got[2]) != i:
            raise ValueError("a part of something else")
        got[2].append(base64.b64decode(text, validate=True))
        if len(got[2][-1]) > PART:
            raise ValueError("too big a part")
        if i + 1 < n:
            return None
        del self.parts[use]
        whole = b"".join(got[2])
        if _mark(whole) != mark:
            raise ValueError("it isn't what it says")
        return whole


def _mark(data):
    return hashlib.sha256(data).hexdigest()[:20]


NONSENSE = (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError, RecursionError)


class Tags:
    """Friends' names, over their heads."""

    def __init__(self):
        self._boards, self._quads = {}, None

    def _board(self, words, wide, colour):
        k = words, wide, colour
        if k not in self._boards:
            while len(self._boards) > 40:                # (the oldest; it's hardly the one that's being shown)
                self._boards.pop(next(iter(self._boards))).delete()
            self._boards[k] = scene.Texture(plate(P.lettered(words, wide, 80, colour, "rounded")), repeat=False)
        return self._boards[k]

    def draw(self, some, glow, back, eye, talks=lambda q: False):
        """some: Friends; glow: a place.Glow that's begun; back: from the world to the eye's own axes; talks(q):
        whether they're heard just now."""
        eye = np.asarray(eye, float)
        for q in some:
            to = eye - q.head
            far = float(np.linalg.norm(to))
            if not 0.5 < far < 40.0:
                continue
            k = max(1.0, far / 5.0)                      # (one that's far off can be read, too)
            turn = math.degrees(math.atan2(to[0], to[2]))
            m = back @ put(q.head + (0, 0.27, 0), turn) @ np.diag([k, k, 1.0, 1.0])
            if self._quads is None:
                self._quads = P.quad(0.72, 0.12), P.quad(1.44, 0.12, 0.13)
            glow.draw("sign", self._quads[0], m, self._board(
                q.name, 480, (255, 255, 255) if talks(q) else _colour(q.id)), clear=True)
            if q.age < SPOKEN:
                glow.draw("sign", self._quads[1], m, self._board(q.words, 960, (240, 244, 250)), clear=True)

    def close(self):
        for t in self._boards.values():
            t.delete()
        self._boards = {}


# --------------------------------------------------------------------------- the room

class Meet(net.Lobby):
    """See the module's doc."""

    def __init__(self, shelf, made, sound=lambda *a: None, cam=None):
        super().__init__(GAME, "Friends in the hub", SEATS)
        self.shelf, self.made, self.sound = shelf, made, sound       # the hub's worlds.Shelf, and its pieces.Shelf
        self.friends, self.doors, self.changed = {}, None, False     # changed: the portals have (the hub clears it)
        self.notes = collections.deque(maxlen=4)         # [words, how long they've been there]
        self.gifts = []                                  # [(from whom, what it's called, its bytes)]
        self.line, self.to, self.piece = "", None, 0
        self._out, self._told, self._room = collections.deque(), set(), None
        self._t, self._look_t, self._have = 0.0, 0.0, 0.0
        self._mine, self._sent, self._last = None, {}, None    # what you look like; {a world's mark: when}
        self._worn, self._pics, self._waving = {}, {}, None
        self._jobs, self._done = queue.SimpleQueue(), queue.SimpleQueue()
        self._worker = None
        self._tags = Tags()
        self.box, self.lends = lent.Box(shelf.folder), False     # worlds lent to you; whether the host lends any
        self.offer = None                                # (the Door, its lent.Lent) to say yes or no to
        self.enter = None                                # a Door to go in
        self._asked, self._coming, self._read, self._ask_t = None, None, False, ("", -9.0)
        self.world, self.link = "", None                 # the mark of the one you're in, and the friends.Pipe to it
        self.play, self._game, self._said_in = None, None, ""     # the host's room, for the game; what was said of it
        self.screens, self.voices = shown.Screens(), voice.Voices(cam or scene.Camera())
        self.asks, self.sharer = [], None                # who'd like the big screen, and who has it
        self.wish, self._list = None, None               # the window you'd like to show there, and those there are
        self.over, self._asked_over = set(), {}          # who's asked to your home; {who: what they've been told of it}
        self.invites, self.visit = {}, None              # {who: a company.Invitation}; the way to one's home, to go to
        self.homeward = False                            # whether you're to go to your own (the hub sees to both)

    on = property(lambda self: self.room is not None and self.room.state in ("open", "away"),
                  doc="Whether you're in a room.")
    host = property(lambda self: self.friends[0].name if 0 in self.friends else "your host")

    def open(self, room):
        super().open(room)
        if room is not None and room.hosting:            # (at what you let out last time)
            try:
                self.screens.most = max(50, min(2000, int(net.settings().get("pace") or shown.MOST // 1000))) * 1000
            except ValueError:
                self.screens.most = shown.MOST

    def note(self, words, sound="ui_click"):
        """Says something to the player, for a while."""
        if not any(n[0] == words for n in self.notes):
            self.notes.append([words, 0.0])
            self.sound(sound, 0.35)
            if self.link is not None:
                self.link.send(words)

    # ------------------------------------------------------------------ work that would hold a frame up
    def _do(self, what, then):
        """what() on a thread of its own; then(what came of it) in a frame. Nothing comes of what goes wrong."""
        if self._worker is None:
            self._worker = threading.Thread(target=self._work, daemon=True)
            self._worker.start()
        self._jobs.put((self.room, what, then))

    def _work(self):
        while True:
            room, what, then = self._jobs.get()
            if what is None:
                return
            try:
                self._done.put((room, then, what()))
            except Exception:  # noqa: BLE001  (a picture that isn't one, a piece that's been thrown out)
                pass

    # ------------------------------------------------------------------ each frame
    def step(self, dt, me=None):
        for n in self.notes:
            n[1] += dt
        while self.notes and self.notes[0][1] > 6.0:
            self.notes.popleft()
        if self.room is not self._room:                  # another one, or none
            self._begin()
        if self.room is None:
            return self._games()
        for what, who, msg in self.room.events():
            self._event(what, who, msg)
        if self.room is None or self.room.state == "closed":
            self.error = self.room.why if self.room is not None else ""
            self.note(self.error or "You're on your own again")
            self.room = None
            return self._begin()
        while not self._done.empty():
            room, then, got = self._done.get()
            if room is self.room:
                then(got)
        for q in self.friends.values():
            q.step(dt)
        self.voices.step(self._mouth)
        if self.voices.why:
            self.note(self.voices.why)
            self.voices.why = ""
        self._games()
        if self.room.state != "open":
            return
        self._screens()
        self._t += dt
        if me is not None:
            self._last = me
        if self._t >= EVERY and self._last is not None:
            self._t = 0.0
            self.room.send(self._last, key="at")
        self._look_t -= dt
        if self._look_t <= 0:
            self._look_t = 1.0
            self._look()
        for id, p in list(self.room.people.items()):
            if id != self.room.me and id not in self._told and not p.away:
                self._told.add(id)
                self._tell(id)
        self._have = min(PACE, self._have + PACE * dt)
        while self._out and self._have > 0:
            to, msg = self._out.popleft()
            if to in self.room.people:
                self.room.send(msg, to=to)
                self._have -= len(msg[-1]) + 60

    def _mouth(self, who):
        """Where somebody talks from, if they're in the same room; or None."""
        q = self.friends.get(who)
        here = self.link is None and not self.world
        same = here and q is not None and self._last is not None and q.where == self._last[1]
        return tuple(float(v) for v in q.head) if same else None

    def _begin(self):
        """A room's just been gone into, or left."""
        self._room = self.room
        for q in self.friends.values():
            q.who.close()
        self.friends, self.changed = {}, self.changed or self.doors is not None
        self.doors, self._mine, self._sent, self._worn = None, None, {}, {}
        self._out.clear()
        self._told.clear()
        self.screens.enter(self.room)
        self.voices.enter(self.room)
        self.asks, self.sharer, self.wish, self._list = [], None, None, None
        self.lends, self.offer, self.enter, self._asked, self._coming = False, None, None, None, None
        self.play, self._game, self._said_in = None, None, ""
        self.over, self._asked_over, self.invites, self.homeward = set(), {}, {}, False
        if self.room is not None:
            self.room.raw = True
        self._t = self._look_t = 0.0

    def _event(self, what, who, msg):
        people = self.room.people
        if what == "msg" and isinstance(msg, bytes):
            if not voice.is_voice(msg):
                self.screens.heard(who, msg)
            elif who in self.friends:
                self.voices.heard(who, msg)
        elif what == "msg":
            try:
                self._heard(who, msg)
            except NONSENSE:                             # (somebody else's program can say anything)
                pass
        elif what in ("came", "back"):
            self._told.discard(who)
            self.screens.again(0 if who == self.room.me else who)
            if who in people and who != self.room.me:
                if who in self.friends and what == "came":
                    self.friends.pop(who).who.close()
                self._friend(who)
                self.note(f"{people[who].name} is here" if what == "came" else f"{people[who].name} is back",
                          "discovery")
        elif what == "left":
            self._told.discard(who)
            self.asks = [a for a in self.asks if a != who]
            if who == self.sharer and self.room.hosting:
                self.clear()
            self.voices.left(who)
            q = self.friends.pop(who, None)
            if q is not None:
                q.who.close()
                self.note(f"{q.name} has gone home")

    def _friend(self, who):
        if who not in self.friends:
            self.friends[who] = Friend(who, self.room.people[who].name)
        return self.friends[who]

    # ------------------------------------------------------------------ telling
    def _look(self):
        """Whether anything's new that the others should know of."""
        said = vr.settings()
        now = said.get("avatar")
        now = {k: now.get(k, v) for k, v in avatar.FIRST.items()} if isinstance(now, dict) else dict(avatar.FIRST)
        names = said.get("worn") if isinstance(said.get("worn"), dict) else {}
        names = {u: names[u] for u in USES[:2] if names.get(u)}
        mine = now, names, said.get("worn_times")
        if mine != self._mine:
            self._mine, self._worn, name = mine, {}, net.settings()["name"]
            self._introduce(None)
            for use, piece in names.items():
                def then(parcel, use=use, mine=mine):
                    if self._mine is mine:
                        self._worn[use] = parcel
                        self._introduce(None)
                        for id in self._told:
                            self._give(id, use, parcel)
                self._do(lambda piece=piece: pieces.pack(self.made.open(piece), name), then)
        if self.room.hosting:
            doors = [[w.title, w.about, w.kind, w.mark] for w in self.shelf.worlds[:MOST_DOORS]]
            if doors != self._sent.get("doors"):
                self._sent["doors"] = doors
                self.room.send(["doors", doors])
            for w in self.shelf.worlds[:MOST_DOORS]:
                file = w.seen()
                try:
                    at = file, os.stat(file).st_mtime_ns
                except OSError:
                    continue
                if self._sent.get(w.mark) != at:
                    self._sent[w.mark] = at

                    def then(msg, mark=w.mark):
                        self._pics[mark] = msg
                        self._out.extend((id, msg) for id in self._told)
                    self._do(lambda w=w, file=file: ["picture", w.mark, *packed(file)], then)
        elif self.doors is not None:                     # (what you've come by since then opens some)
            self._match()

    def _introduce(self, to):
        self.room.send(["who", self._mine[0], {u: _mark(p) for u, p in self._worn.items()}], to=to)

    def _tell(self, to):
        """All there is to know, for somebody new."""
        self._introduce(to)
        self.room.send(["in", self.world], to=to)
        if self._game is not None:
            self.room.send(["game", self.world, *self._game], to=to)
        for use, parcel in self._worn.items():
            self._give(to, use, parcel)
        if self.room.hosting:
            for s in shown.SCREENS:
                if self._on(s) and not (s == "hall" and self.sharer == to):
                    self.room.send(["on", s, True], to=to)
            self.room.send(["doors", self._sent.get("doors", [])], to=to)
            self.room.send(["lends", self.lending], to=to)
            now = {w.mark for w in self.shelf.worlds}
            self._out.extend((to, msg) for mark, msg in self._pics.items() if mark in now)

    def _give(self, to, use, parcel):
        n = max(1, math.ceil(len(parcel) / PART))
        for i in range(n):
            self._out.append((to, ["piece", use, _mark(parcel), i, n,
                                   base64.b64encode(parcel[i * PART:(i + 1) * PART]).decode()]))

    def say(self, words):
        """To everybody: it hangs over your head, and they've it to read."""
        words = net.clean(words, 80)
        if self.on:
            self.room.send(["say", words])
            self.notes.append([f"You: {words}", 0.0])      # (in a game, it says so there)

    # ------------------------------------------------------------------ in the same world
    def gone(self, world, folder, home=False):
        """You're off to a world: its program finds what it's to know of friends in this folder. home: it's somebody's,
        and no two of those are the same."""
        self.world, self.link = "" if home else world.mark, friends.Pipe(folder, "hub.json", "game.json")
        self._games()

    def home(self):
        """You're back."""
        self.world, self.link = "", None
        for who, at in self._asked_over.items():
            if at is not None and self.on:
                self.room.send(["home", None], to=who)
        self.over, self._asked_over = set(), {}

    # ------------------------------------------------------------------ to each other's homes
    def ask_over(self, who):
        """To your own home: it's you who hosts there, so you go first."""
        if who not in self.friends:
            return
        self.over.add(who)
        if self.link is None:
            self.homeward = True
        self.note(f"{self.friends[who].name} is asked over, as soon as you're at home")

    def visit_them(self, who):
        """Yes to an invitation."""
        q = self.invites.pop(who, None)
        if q is not None and self.on:
            host = "" if self.room.hosting or who else net._split(self.room.target or "", 0)[0]
            self.visit = q.way(self.room.relay, "" if self.room.relay else host)

    def _over(self):
        """Each frame: those who are asked over know where your home is, once it's open."""
        d = self.link.its.get("home") if self.link is not None else None
        at = d.get("at") if isinstance(d, dict) else None
        for who in list(self.over):
            if who not in self.friends:
                self.over.discard(who)
                self._asked_over.pop(who, None)
            elif self._asked_over.get(who) != at:
                self._asked_over[who] = at
                self.room.send(["home", at], to=who)

    def _told_game(self, mark, port, code, id, room):
        """The host has opened a room in the game they're in, and there's a place in it (room), or there isn't now."""
        if type(mark) is not str or type(port) is not int or not 0 <= port < 65536 or type(code) is not str or \
                not re.fullmatch(r"[A-Za-z0-9\-]{0,16}", code) or type(room) is not bool or \
                type(id) is not str or len(id) > 40:
            raise ValueError("no such game")
        self.play = (mark, port, code, id) if room else None

    def _games(self):
        """Each frame: what your game and the others should know of each other."""
        on, link = self.on, self.link
        if on and self._said_in != self.world:
            self._said_in = self.world
            self.room.send(["in", self.world])
        if on and self.room.hosting:                     # (where yours is)
            d = link.its.get("room") if link is not None else None
            now = (int(d["port"]), str(d["code"]), str(d["id"]), True) if d and d.get("open") else None
            if now != self._game:
                self._game = now
                self.room.send(["game", self.world, *(now or (0, "", "", False))])
        if on:
            self._over()
        if link is None:
            return
        same = [q.name for q in self.friends.values() if q.world and q.world == self.world] if on else []
        me = self.room.people.get(self.room.me) if on else None
        d = {"host": on and self.room.hosting, "mic": self.voices.mic if on else None,
             "name": self.host, "me": me.name if me is not None else "",
             "here": same, "room": None,
             "relay": self.room.relay if on else "",
             "guests": [[q.id, q.name] for q in self.friends.values()] if on else [], "over": sorted(self.over),
             "invites": [[who, q.name] for who, q in self.invites.items()],
             "talks": [q.name for q in self.friends.values() if self.voices.talks(q.id)] if on else [],
             "all": [[q.name, WHERE.get(q.where, q.where) + (", talking" if self.voices.talks(q.id) else "")]
                     for q in self.friends.values()] if on else []}
        if on and self.play is not None and self.play[0] == self.world and 0 in self.friends and \
                self.friends[0].world == self.world:
            _, port, code, id = self.play
            to = code if self.room.relay else f"{net._split(self.room.target, 0)[0]}:{port}"
            d["room"] = {"no": id, "to": to, "relay": self.room.relay}
        link.mine = d
        link.step()
        for what in link.heard():
            if what[0] == "say" and len(what) > 1:
                self.say(str(what[1]))
            elif what[0] == "mic" and len(what) > 1:
                self.voices.listen(what[1] is True)
            elif what[0] == "over" and len(what) > 1:
                self.ask_over(what[1])
            elif what[0] == "visit" and len(what) > 1:
                self.visit_them(what[1])

    # ------------------------------------------------------------------ worlds that are lent
    lending = property(lambda self: vr.settings().get("lends") is True,
                       doc="(the host's) Whether friends may have your worlds.")

    def lend(self, on):
        """(the host's) Friends may have your worlds, or not any more."""
        vr.keep(lends=bool(on))
        if self.on and self.room.hosting:
            self.room.send(["lends", bool(on)])

    def ask(self, door):
        """(a guest's) For a world that only the host has."""
        if not self.lends:
            return self.note(f"Only {self.host} has {door.title}: you'd need it in your own folder")
        if self._asked is not None and self._asked.mark == door.mark:
            return self.note(f"{door.title} is on its way")
        if door.mark == self._ask_t[0] and time.monotonic() - self._ask_t[1] < 2.0:
            return                                       # (you're still standing in it)
        self._ask_t = door.mark, time.monotonic()
        self._asked, self._coming, self.offer = door, lent.Parts(door.mark, PART), None
        self.room.send(["world?", door.mark], to=0)
        self.note(f"Asking {self.host} for {door.title}")

    def _lend(self, who, mark):
        w = next((w for w in self.shelf.worlds if w.mark == mark), None)
        if w is None or not self.lending:
            return self.room.send(["no world", mark], to=who)
        if any(to == who and m[0] == "world" for to, m in self._out):
            return                                       # (one at a time)
        name = net.settings()["name"]

        def pack():
            try:
                return lent.pack(w, name)
            except (OSError, ValueError):
                return b""

        def then(parcel):
            if not parcel:
                return self.room.send(["no world", mark], to=who)
            n = math.ceil(len(parcel) / PART)
            self._out.extend((who, ["world", mark, i, n, base64.b64encode(parcel[i * PART:(i + 1) * PART]).decode()])
                             for i in range(n))
        self._do(pack, then)

    def _lent(self, mark, i, n, text):
        """A part of the one that was asked for."""
        door = self._asked
        if door is None or mark != door.mark or type(text) is not str or len(text) > PART * 2:
            raise ValueError("nobody asked for it")
        try:
            whole = self._coming.add(i, n, base64.b64decode(text, validate=True))
        except ValueError:
            self._asked = None
            self.note(f"{door.title} didn't come through")
            raise
        if whole is None:
            return

        def look():
            try:
                return lent.Lent(whole, mark)
            except ValueError as e:
                return str(e)

        def then(got):
            if self._asked is not door:
                return
            self._asked = None
            if isinstance(got, str):
                return self.note(f"{door.title} is no good: {got}")
            self.offer, self._read = (door, got), False
            if got.known:
                self.take()
            else:
                self.note(f"{door.title} is here, if you want it", "discovery")
        self._do(look, then)

    def take(self, always=False):
        """You'd like the world that's offered: it's kept, and to be gone into. always: that friend's, from now on."""
        (door, got), self.offer = self.offer, None
        try:
            door.mine = self.box.put(got)
            if always:
                lent.trust(got.key, net.clean(got.by))
        except OSError as e:
            return self.note(str(e))
        self.enter = door

    def draw_offer(self, im, em):
        """What to know of a world that's offered, and yes or no."""
        door, got = self.offer
        by = net.clean(got.by)
        im.text_wrapped(f"{got.title}: {got.about}" if got.about else got.title)
        im.separator()
        im.text_wrapped(f"This is a program from {self.host}'s computer, and it would run on yours. It can do whatever "
                        "you can do there: open your files, or send them somewhere. Nothing checks that it's harmless, "
                        "so say yes only if you trust whoever it's from.")
        if by != self.host:
            im.text_wrapped(f"It's signed as {by}'s.")
        if got.other:
            im.text_colored((1.0, 0.55, 0.45, 1.0), f"You trust somebody called {by}, but this isn't signed with their "
                            "key.\nIt may be somebody else, or their Andopy is new.")
        if self._read:
            if im.begin_child("program", (0, em * 14), True):
                for line in got.text[:60000].split("\n"):
                    im.text_unformatted(line[:300])
            im.end_child()
        elif im.button("Let me read it first", (-1, em * 1.9)):
            self._read = True
        if im.button("Yes, this one", (-1, em * 2.1)):
            return self.take()
        if im.button(f"Yes, and always {by}'s, without asking", (-1, em * 2.1)):
            return self.take(True)
        if im.button("No, thanks", (-1, em * 2.1)):
            self.offer = None

    def give(self, to, name):
        """One of your pieces for a friend, who's asked whether they want it."""
        by = net.settings()["name"]

        def then(parcel):
            self._give(to, "gift", parcel)
            if to in self.friends:
                self.note(f"The {name} is on its way to {self.friends[to].name}")
        self._do(lambda: pieces.pack(self.made.open(name), by), then)

    # ------------------------------------------------------------------ hearing
    def _heard(self, who, m):
        q, what = self._friend(who), m[0]
        if what == "at":
            q.heard_at(*m[1:])
        elif what == "who":
            q.wear(m[1], m[2])
        elif what == "say":
            if type(m[1]) is not str:
                raise ValueError("no words")
            q.words, q.age = net.clean(m[1], 80), 0.0
            self.note(f"{q.name}: {q.words}", "discovery")
        elif what == "piece" and m[1] != "gift":
            q.worn(*m[1:])
        elif what == "piece":
            whole = q.part(*m[1:])
            if whole is not None and len(self.gifts) < 8:
                def then(name, by=q.name):
                    self.gifts.append((by, name, whole))
                    self.note(f"{by} would like you to have a {name}: it's in Friends, in the menu", "discovery")
                self._do(lambda: net.clean(pieces.unpack(whole)[0].name, 32), then)
        elif what == "seen":
            if m[1] in shown.SCREENS and type(m[2]) is int:
                self.screens.seen(who, m[1], m[2])
        elif what == "show?" and self.room.hosting:      # (may I?)
            if who not in self.asks and who != self.sharer:
                self.asks.append(who)
                self.note(f"{q.name} would like to use the big screen: say so in Friends, in the menu", "discovery")
        elif what == "done" and self.room.hosting:
            self.asks = [a for a in self.asks if a != who]
            if who == self.sharer:
                self.clear()
        elif what == "home":                             # (they ask you over; or it's no use going any more)
            was = self.invites.pop(who, None)
            if m[1] is not None:
                self.invites[who] = company.Invitation(q.name, m[1])
                if was is None:
                    self.note(f"{q.name} asks you to their home: it's in Friends, in the menu", "discovery")
        elif what == "in":
            if type(m[1]) is not str or m[1] and not MARK.fullmatch(m[1]):
                raise ValueError("no such world")
            q.world = m[1]
        elif who == 0 and what == "game":                # (where the host's copy of a world is)
            self._told_game(*m[1:])
        elif what == "world?" and self.room.hosting:
            if type(m[1]) is str:
                self._lend(who, m[1])
        elif who == 0 and what == "lends":
            self.lends = m[1] is True
        elif who == 0 and what == "world":
            self._lent(*m[1:])
        elif who == 0 and what == "no world":
            if self._asked is not None and m[1] == self._asked.mark:
                self.note(f"{self.host} can't lend you {self._asked.title}")
                self._asked = None
        elif who == 0 and what == "on":
            if m[1] in shown.SCREENS and not (m[1] == "hall" and self.sharer == self.room.me):
                self.screens.watch(m[1], 0 if m[2] is True else None)
        elif who == 0 and what == "yours":               # (the big screen, and so many bytes a second)
            if type(m[1]) is not int or not 0 <= m[1] <= 1 << 24:
                raise ValueError("no such speed")
            self._yours(m[1])
        elif who == 0 and what == "doors":
            if type(m[1]) is not list or len(m[1]) > MOST_DOORS:
                raise ValueError("no portals")
            was = {d.mark: d for d in self.doors or ()}
            doors = [Door(*d) for d in m[1]]
            for d in doors:
                d.pixels = was[d.mark].pixels if d.mark in was else None
            self.doors, self.changed = doors, True
            self._match()
        elif who == 0 and what == "picture":
            for d in self.doors or ():
                if d.mark == m[1]:
                    d.pixels, self.changed = unpacked(*m[2:]), True

    # ------------------------------------------------------------------ the TV, and the big screen
    def _on(self, screen):
        """(the host's) Whether there's something on it."""
        return screen in self.screens.shows

    def _tell_on(self, screen):
        for id in self._told:
            if not (screen == "hall" and id == self.sharer):
                self.room.send(["on", screen, self._on(screen)], to=id)

    def share(self, window):
        """(the host's) Your TV, for your friends: what's on it, or None."""
        if self.on and self.room.hosting:
            try:
                self.screens.show("tv", window)
            except OSError as e:
                self.note(str(e))
            self._tell_on("tv")

    def put_up(self, window):
        """A window of yours on the big screen: the host says whether a guest's may be."""
        self.wish = window
        if not self.room.hosting:
            self.room.send(["show?"], to=0)
            return self.note(f"{self.host} has been asked")
        self.clear()
        try:
            self.screens.show("hall", window)
            self.sharer = 0
        except OSError as e:
            self.note(str(e))
        self._tell_on("hall")

    def allow(self, who):
        """(the host's) The big screen is theirs."""
        self.clear()
        self.asks = [a for a in self.asks if a != who]
        if who in self.room.people:
            self.sharer = who
            self.screens.watch("hall", who)
            self.screens.show("hall", self.screens.reels["hall"])
            self.room.send(["yours", int(self.screens.most)], to=who)
            self._tell_on("hall")

    def clear(self):
        """(the host's) Nothing's on the big screen any more."""
        was, self.sharer = self.sharer, None
        self.screens.show("hall", None)
        self.screens.watch("hall", None)
        if was:
            self.room.send(["yours", 0], to=was)
        if was is not None:
            self._tell_on("hall")

    def _yours(self, most):
        if not most:
            if self.sharer is not None or self.wish is not None:
                self.note(f"{self.host} has the big screen back")
            self.sharer = self.wish = None
            return self.screens.show("hall", None)
        if self.wish is None:                            # (you've thought better of it)
            return self.room.send(["done"], to=0)
        self.screens.most = min(most, shown.MOST * 4)
        if self.sharer != self.room.me:
            self.screens.watch("hall", None)
            try:
                self.screens.show("hall", self.wish)
            except OSError as e:
                self.wish = None
                self.note(str(e))
                return self.room.send(["done"], to=0)
            self.sharer = self.room.me
            self.note(f"{self.wish.title} is on the big screen")

    def take_down(self):
        """(whoever has it) Your window isn't to be there any more."""
        self.wish = None
        if self.room.hosting:
            return self.clear()
        self.sharer = None
        self.screens.show("hall", None)
        self.room.send(["done"], to=0)

    def _screens(self):
        """Each frame: who's near which, and whether what's shown is still there."""
        near = {"tv": set(), "hall": set()}
        if self.room.hosting:
            for q in self.there("hall"):
                near["tv"] |= {q.id} if math.dist(q.at, TV) < 14.0 else set()
                near["hall"] |= {q.id} if q.at[0] > playhall.X0 - 3.0 and q.id != self.sharer else set()
        else:
            near["hall"] = {0}
        self.screens.to.update(near)
        for s, show in list(self.screens.shows.items()):
            if not show.on:
                self.note(getattr(show.small, "why", "") or f"{show.window.title} has closed")
                if s == "hall":
                    self.take_down()
                else:
                    self.share(None)

    def film(self, screen):
        """What's to be seen on it that's a friend's, or None."""
        return self.screens.reels.get(screen)

    def _match(self):
        mine = {w.mark: w for w in self.shelf.worlds}
        for d in self.doors:
            d.mine = mine.get(d.mark) or self.box.find(d.mark)

    # ------------------------------------------------------------------ seeing them
    def there(self, where):
        """The friends who are in a place, too."""
        if not self.on:
            return []
        return [q for q in self.friends.values() if q.where == where and q.head is not None and
                (p := self.room.people.get(q.id)) is not None and not p.away]

    def rows(self, where):
        return [r for q in self.there(where) for r in q.who.rows()]

    def tags(self, where, glow, back, eye):
        """Their names, over their heads, and what they've just said. (In a picture that shines: Place.draw's glows.)"""
        self._tags.draw(self.there(where), glow, back, eye, lambda q: self.voices.talks(q.id))

    # ------------------------------------------------------------------ the window
    def _wait(self, im, k):
        """In a room: who's there, what to say and what to give."""
        room, tall = self.room, (-1, 36 * k)
        if room.state != "open":
            im.text("Connecting..." if room.state == "opening" else "The connection dropped. Trying again...")
        elif room.hosting:
            if room.code:
                im.text(f"Room code: {room.code}")
            im.text_wrapped("They're in your house now: whoever comes sees your portals. On this Wi-Fi they find you "
                            "in their list" + (", or type " if room.addresses else "") + " or ".join(
                                room.addresses[:2]))
        else:
            im.text_wrapped(f"You're in {self.host}'s house: these are their portals.")
        im.separator_text(f"Here: {len(room.people)} of {room.seats}")
        for p in list(room.people.values()):
            q = self.friends.get(p.id)
            im.text(f"{p.name}{' (you)' if p.id == room.me else ''}")
            im.same_line()
            im.text_disabled("connection dropped" if p.away else "" if q is None else
                             f"{WHERE.get(q.where, q.where)}   {p.ping} ms{'   talking' * self.voices.talks(p.id)}")
            if q is not None:
                im.same_line()
                quiet = self.voices.muted(p.id)
                if im.small_button(f"{'Hear them' if quiet else 'Mute'}##{p.id}"):
                    self.voices.mute(p.id, not quiet)
            if room.hosting and p.id:
                im.same_line()
                if im.small_button(f"Send away##{p.id}"):
                    room.kick(p.id)
            if q is not None and q.id not in self.over:
                im.same_line()
                if im.small_button(f"Ask them to my home##{q.id}"):
                    self.ask_over(q.id)
        for who, q in list(self.invites.items()):
            im.text(f"{q.name} asks you to their home")
            im.same_line()
            if im.small_button(f"Go there##home{who}"):
                self.visit_them(who)
                return "back"
            im.same_line()
            if im.small_button(f"Not now##home{who}"):
                del self.invites[who]
        if self.homeward:
            return "back"
        self._gifts(im)
        if room.hosting:
            changed, on = im.checkbox("They may have copies of my worlds, to go through my portals", self.lending)
            if changed:
                self.lend(on)
        self._big(im)
        im.separator_text("Say")
        changed, on = im.checkbox("My microphone is on: they hear me", self.voices.mic)
        if changed:
            self.voices.listen(on)
        if self.voices.mic:
            im.same_line()
            im.text_disabled("(they do now)" if self.voices.talks() else "(quiet)")
        enter, self.line = im.input_text("##say", self.line[:80], im.InputTextFlags_.enter_returns_true)
        im.same_line()
        if (im.button("Say it") or enter) and self.line.strip():
            self.say(self.line)
            self.line = ""
        for i, words in enumerate(PHRASES):
            if i % 4:
                im.same_line()
            if im.button(words):
                self.say(words)
        self._giving(im)
        im.separator()
        if im.button("Go on", tall):
            return "back"
        if im.button("Send them all home" if room.hosting else "Go home", tall):
            self.leave()
        return None

    def _gifts(self, im):
        for i, (by, name, parcel) in enumerate(list(self.gifts)):
            im.text(f"{by} would like you to have: {name}")
            im.same_line()
            keep = im.small_button(f"Keep it##{i}")
            im.same_line()
            if im.small_button(f"No, thanks##{i}") or keep:
                self.gifts.remove((by, name, parcel))
                if keep:
                    try:
                        name, _ = self.made.take_in(parcel)
                        self.note(f"The {name} is in your workshop", "discovery")
                    except ValueError as e:              # (a ClayError)
                        self.note(f"That won't do: {e}")

    def _big(self, im):
        """Who has the big screen in the fun hall, and who'd like it."""
        room = self.room
        im.separator_text("The big screen in the fun hall")
        for who in list(self.asks):
            p = room.people.get(who)
            if p is None:
                self.asks.remove(who)
                continue
            im.text(f"{p.name} would like to show a window of theirs")
            im.same_line()
            yes = im.small_button(f"Let them##{who}")
            im.same_line()
            if im.small_button(f"No##{who}"):
                self.asks.remove(who)
                room.send(["yours", 0], to=who)
            elif yes:
                self.allow(who)
        if self.wish is not None or self.sharer is not None:
            p = room.people.get(self.sharer)
            im.text(f"Asked for: {self.wish.title[:40]}" if self.sharer is None else f"Yours: {self.wish.title[:40]}"
                    if self.sharer == room.me and self.wish is not None else f"{p.name}'s" if p is not None else "")
            im.same_line()
            if im.small_button("Take it down"):
                self.clear() if room.hosting else self.take_down()
        elif self._list is None:
            if im.button("Show a window of yours there"):
                self._list = programs.windows()
                if programs.can():
                    self.note(programs.can())
                    self._list = None
        else:
            chosen = None
            for i, w in enumerate(self._list):
                if im.button(f"{w.title[:60]}##window{i}"):
                    chosen = w
            if im.small_button("None of them") or chosen is not None:
                self._list = None
            if chosen is not None:
                self.put_up(chosen)
        if room.hosting:
            changed, most = im.slider_int("##most", int(self.screens.most / 1000), 50, 2000, "%d KB a second at most")
            if changed:
                self.throttle(most * 1000)
            if im.is_item_deactivated_after_edit():
                net.settings()["pace"] = str(most)
                net.save_settings()

    def throttle(self, most):
        """(the host's) What goes out to friends for both screens, in bytes a second; and what may come in for one."""
        self.screens.most = most
        if self.sharer:
            self.room.send(["yours", int(most)], to=self.sharer, key="yours")

    def _giving(self, im):
        some, others = self.made.names, list(self.friends.values())
        if not some or not others:
            return
        im.separator_text("Give something you've made")
        self.piece = min(self.piece, len(some) - 1)
        if im.button("<##piece"):
            self.piece = (self.piece - 1) % len(some)
        im.same_line()
        im.text(some[self.piece])
        im.same_line()
        if im.button(">##piece"):
            self.piece = (self.piece + 1) % len(some)
        for q in others:
            im.same_line()
            if im.button(f"To {q.name}##give{q.id}"):
                self.give(q.id, some[self.piece])

    def close(self):
        self.voices.close()
        self.leave()
        self._begin()
        self.screens.close()
        self._jobs.put((None, None, None))


def plate(a):
    """Words with something dark behind them, so that they can be read before anything."""
    used = np.flatnonzero(a[..., 3].any(0))
    if len(used):
        x, y = np.arange(a.shape[1])[None], np.abs(np.arange(a.shape[0]) - a.shape[0] / 2 + 0.5)[:, None]
        r = a.shape[0] / 2 - 1
        over = np.maximum(0, np.maximum(used[0] - x, x - used[-1]))
        behind = np.clip(r - np.hypot(over, y * (over > 0)) - np.maximum(0, y - r), 0, 1) * 0.62
        t = a[..., 3] / 255.0
        alpha = t + behind * (1 - t)
        a[..., :3] = a[..., :3] * (t / np.maximum(alpha, 1e-6))[..., None]
        a[..., 3] = alpha * 255
    return a


WHERE = {"hall": "in the house", "armoury": "in the armoury", "workshop": "in the workshop", "": ""}


TV = (house.GAME[0] + house.GAME[1]) / 2, house.TV[1], house.GAME[3]


def _colour(id):
    """A friend's own, 0 to 255."""
    return ((255, 214, 130), (130, 210, 255), (255, 160, 140), (160, 240, 160), (225, 170, 255), (255, 240, 130),
            (140, 240, 225), (255, 180, 215))[id % 8]
