"""Playing a maker game with friends, over andopy_gui.net: the lobby, the start, and what's said during play.

A game (a maker/stages.py Stages, or a maker/runtime.py Game) has a Party. The host chooses a stage in the lobby and
starts it; everybody loads the same thing from their own copy of the game, and it begins when all are ready. What
happens then goes one of two ways, or both:

    party.order(cmd)         for games of turns. The host puts everybody's orders in a row, and all of them, the giver
                             too, take them with party.take() in that same order. As all have the same game, all come
                             to the same thing; an order that isn't allowed is so for everybody.
    party.say(msg, key=..)   for live ones: straight to the others' party_heard(who, msg). A newer msg with the same key
                             replaces an older one that's still waiting to go.

What the game has to have:

    party_options(im, choice, hosting)  draws what the host may choose; choice is a dict of plain data
    party_why(choice, people)           why it can't start with so many people, or None
    party_deal(choice, who)             (the host) what's to be played, as plain data; who: [id, ...]
    party_take(deal)                    begins to load it; raises (ValueError, KeyError...) for nonsense
    party_go()                          everybody's ready: party.time() starts at 0 a moment from now
    party_heard(who, msg)               somebody has said something (anything at all: check it)
    party_left(who)                     somebody is gone for good (their name is still in party.names); in a game of
                                        turns it comes in its place among the orders, out of party.take()
    party_turns                         True for a game of turns, that calls party.take()
    party_back(who)                     somebody is back after a dropped connection (me: so am I): tell them again
    party_out(why)                      it's over: back to the lobby
    party_mine(im)                      (if it's there) draws what everybody chooses for themselves in the lobby;
                                        party.wish(what) asks for it, and the host's
    party_wish(who, what)               puts it in party.choice, if it's something they may have
    party_brings()                      (if it's there) what a guest has in their own game of it, as plain data, that
                                        the host may let them have in this one: it comes to the host's party_wish(who,
                                        {"brings": it}) as they come into the room

Only the same game finds the same game: the room's name has a mark made from game.json and the scripts, so nobody ever
gets a level, a rule or a script from somebody else.
"""

import collections
import hashlib
import json
import time

from andopy_gui import net

SPEAKS = 1                                      # changes when what's said does
MODES = {"table": 4, "tactics": 4, "racing": 6, "platformer": 4, "tower": 4, "first_person": 4, "third_person": 4,
         "strategy": 4, "cosmos": 4}
COLOURS = ((0.35, 0.65, 1.0), (1.0, 0.55, 0.35), (0.45, 0.9, 0.45), (0.95, 0.8, 0.3), (0.85, 0.5, 0.95),
           (0.4, 0.9, 0.9))                     # the people's, in the order they sit
NONSENSE = (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError,
            StopIteration)
SLOW = 45.0                                     # seconds to wait for somebody who's still loading


def mark(project):
    """A short string that's the same for the same game: its game.json (but for the editor's own part) and scripts."""
    d = {k: v for k, v in project.data.items() if k not in ("editor", "about")}
    h = hashlib.sha1(json.dumps(d, sort_keys=True, default=str).encode())
    for path in project.script_paths():
        try:
            with open(path, "rb") as f:
                h.update(f.read().replace(b"\r\n", b"\n"))
        except OSError:
            h.update(b"?")
    return h.hexdigest()[:16]


def wanted(project):
    """Whether friends can play this game together: its type can be, and its maker lets them."""
    return bool(project.data.get("friends", True)) and project.mode in MODES


def number(v, lo, hi, whole=False):
    """v if it's a number from lo to hi (a whole one), else ValueError."""
    if type(v) not in ((int,) if whole else (int, float)) or not lo <= v <= hi:
        raise ValueError(f"{v!r} isn't from {lo} to {hi}")
    return v


class Party:
    """See the module doc. on: whether something's being played together. names: {id: name} of those who began it,
    here: the ids of those still in it, in the order they sit. seat(who): 0, 1, 2...
    A game that isn't a project gives room, its ("name/version", "Title"), and seats."""

    def __init__(self, game, project, seats=None, room=None):
        self.game = game
        name, title = room or (f"maker{SPEAKS}/{mark(project)}", project.title)
        self.lobby = net.Lobby(name, title, seats or MODES[project.mode], self._options, self._why)
        self.choice, self.on = {}, False
        self.no, self.names, self.here = 0, {}, []
        self._reset()

    def _reset(self):
        self.log, self.orders = [], collections.deque()
        self.ready, self.since, self.t0, self.gone = set(), None, None, False

    # ------------------------------------------------------------------ who
    @property
    def room(self):
        return self.lobby.room

    @property
    def me(self):
        return self.room.me if self.room is not None else 0

    @property
    def hosting(self):
        return self.room is not None and self.room.hosting

    @property
    def order_of(self):
        """The ids of everybody who began, in the order they sit."""
        return list(self.names)

    def seat(self, who):
        return self.order_of.index(who)

    def colour(self, who):
        return COLOURS[self.seat(who) % len(COLOURS)]

    def name(self, who):
        return "You" if who == self.me else self.names.get(who, "Somebody")

    # ------------------------------------------------------------------ the lobby
    def draw(self, f):
        """The lobby's window. "back" when they've had enough of it."""
        got = self.lobby.draw(f)
        if got == "start":
            self.deal()
        return got

    def _options(self, room):
        from andopy_gui import imgui
        was = json.dumps(self.choice)
        imgui.begin_disabled(not room.hosting)
        self.game.party_options(imgui, self.choice, room.hosting)
        imgui.end_disabled()
        if room.hosting and json.dumps(self.choice) != was:
            room.send({"set": self.choice}, key="set")
        if hasattr(self.game, "party_mine"):
            self.game.party_mine(imgui)

    def wish(self, what):
        """Asks the host for something of one's own (its game's party_wish has it)."""
        self.room.send({"wish": what}, to=0) if not self.hosting else self._wish(0, what)

    def _wish(self, who, what):
        if not self.on and hasattr(self.game, "party_wish"):
            self.game.party_wish(who, what)
            self.room.send({"set": self.choice}, key="set")

    def _why(self, room):
        return self.game.party_why(self.choice, sum(not p.away for p in room.people.values()))

    def deal(self):
        """The host sets out what's to be played."""
        room = self.room
        room.lock()
        who = [[p.id, p.name] for p in room.people.values() if not p.away]
        msg = {"play": self.game.party_deal(self.choice, [w[0] for w in who]), "who": who, "no": self.no + 1}
        room.send(msg)
        self._take(0, json.loads(json.dumps(msg)))              # (as the others get it: lists for tuples and all)

    def to_lobby(self):
        """The host takes everybody back to the lobby; a guest leaves the room."""
        if self.hosting:
            self.room.send({"lobby": self.no})
            self._over("")
        else:
            self.leave()
            self._over("")

    def leave(self):
        self.lobby.leave()

    def _over(self, why):
        was, self.on = self.on, False
        self._reset()
        if self.hosting:
            self.room.lock(False)
        if was:
            self.game.party_out(why)

    # ------------------------------------------------------------------ the start
    def built(self):
        """What's to be played is loaded here."""
        if not self.on or self.since is not None:
            return
        self.since = time.monotonic()
        self.ready.add(self.me)
        if not self.hosting:
            self.room.send({"ready": self.no}, to=0)

    @property
    def waiting(self):
        """Whether it has yet to begin: somebody's still loading."""
        return self.on and (self.t0 is None or self.time() < 0)

    def time(self):
        """Seconds since it began, for everybody the same (below 0 until then)."""
        return self.room.now() - self.t0 if self.t0 is not None and self.room is not None else -1.0

    def _begin(self, t0):
        self.t0 = t0
        self.game.party_go()

    # ------------------------------------------------------------------ saying things
    def order(self, cmd):
        """Asks for something to be done: it comes back in orders, for everybody."""
        if not self.on or self.room is None:
            return
        if self.hosting:
            self._put(0, json.loads(json.dumps(cmd)))
        else:
            self.room.send({"ask": cmd, "no": self.no}, to=0)

    def _put(self, who, cmd):
        self.room.send({"did": [[who, cmd]], "n": len(self.log), "no": self.no})
        self._did(len(self.log), [[who, cmd]])

    def take(self):
        """The next order, (who, cmd), or None if there's none yet."""
        while self.orders:
            who, cmd = self.orders.popleft()
            if who == 0 and isinstance(cmd, dict) and "left" in cmd:
                self._left(cmd["left"])
                continue
            return who, cmd
        return None

    def _left(self, who):
        if who in self.here:
            self.here.remove(who)
            self.game.party_left(who)

    def _did(self, n, rows):
        for k, (who, cmd) in enumerate(rows, n):
            if k == len(self.log):                              # (those we have already are passed over)
                self.log.append((who, cmd))
                self.orders.append((who, cmd))

    def say(self, msg, to=None, key=None):
        if self.on and self.room is not None:
            self.room.send({"say": msg, "no": self.no}, to=to, key=key)

    # ------------------------------------------------------------------ hearing them
    def listen(self):
        """Once a frame: everything the others have said."""
        room = self.room
        if room is None:
            return
        for what, who, msg in room.events():
            if what == "msg":
                try:
                    self._take(who, msg)
                except NONSENSE:
                    pass
            elif what == "open" and not room.hosting and hasattr(self.game, "party_brings"):
                mine = self.game.party_brings()
                if mine:
                    room.send({"wish": {"brings": mine}}, to=0)
            elif what == "came" and room.hosting:
                room.send({"set": self.choice}, to=who)
            elif what == "back":
                if who == self.me:                              # what we missed, and what they may have
                    room.send({"have": len(self.log), "no": self.no if self.on else 0}, to=0)
                    if self.on and self.since is not None:
                        room.send({"ready": self.no}, to=0)
                if self.on:
                    self.game.party_back(who)
            elif what == "away" and self.on:
                self.game.say("The connection dropped. Trying again..." if who == self.me else
                              f"{self.names.get(who, 'Somebody')} has dropped out", 4.0)
            elif what == "left" and self.on and room.hosting and who in self.here:
                self._put(0, {"left": who})
            elif what == "closed":
                self._over(room.why)
                return
        while self.on and not getattr(self.game, "party_turns", False) and self.take() is not None:
            pass
        if self.on and room.hosting and self.t0 is None and self.since is not None and (
                self.ready >= {p for p in self.here if p in room.people and not room.people[p].away}
                or time.monotonic() - self.since > SLOW):
            t0 = room.now() + 0.4
            room.send({"start": t0, "no": self.no})
            self._begin(t0)

    def _take(self, who, msg):
        room = self.room
        if who == 0 and "play" in msg:
            names = {number(i, 0, 1 << 30, True): net.clean(n) for i, n in msg["who"][:self.lobby.seats]}
            if room.me not in names:
                return
            no = number(msg["no"], 1, 1 << 30, True)
            self.game.party_take(msg["play"])                   # (raises if it's nonsense, before anything's changed)
            self._reset()
            self.no, self.names, self.here, self.on = no, names, [i for i in names if i in room.people], True
        elif who == 0 and "set" in msg and not room.hosting:
            self.choice = {str(k)[:20]: v for k, v in list(msg["set"].items())[:20]
                           if type(v) in (int, bool, str) and len(str(v)) < 40}
        elif "wish" in msg and room.hosting:
            self._wish(who, msg["wish"])
        elif who == 0 and "lobby" in msg:
            if self.on:
                self._over("")
        elif "have" in msg and room.hosting:
            if not self.on or msg["no"] != self.no:
                if msg["no"]:
                    room.send({"lobby": msg["no"]}, to=who)
                return
            if self.t0 is not None:
                room.send({"start": self.t0, "no": self.no}, to=who)
            for k in range(number(msg["have"], 0, 1 << 30, True), len(self.log), 200):
                room.send({"did": self.log[k:k + 200], "n": k, "no": self.no}, to=who)
        elif not self.on or msg.get("no", msg.get("ready")) != self.no:
            return
        elif "ready" in msg:
            self.ready.add(who)
        elif who == 0 and "start" in msg:
            if self.t0 is None:
                self._begin(float(number(msg["start"], -1e9, 1e9)))
        elif who == 0 and "did" in msg:
            self._did(number(msg["n"], 0, 1 << 30, True), [(int(w), cmd) for w, cmd in msg["did"]])
        elif "ask" in msg and room.hosting and who in self.here:
            if len(json.dumps(msg["ask"])) < 4000:
                self._put(who, msg["ask"])
        elif "say" in msg and who in self.names:
            self.game.party_heard(who, msg["say"])


def name_tag(dl, at, text, colour, size=14.0):
    """Somebody's name over their head on a draw list, centred on at."""
    from andopy_gui import imgui
    w, h = imgui.calc_text_size(text)
    k = size / max(1.0, imgui.get_font_size())
    x, y = at[0] - w * k / 2, at[1] - h * k
    dl.add_rect_filled((x - 4, y - 1), (x + w * k + 4, y + h * k + 1), imgui.color_u32(0, 0, 0, 0.45), 4.0)
    dl.add_text_font_ptr(imgui.get_font(), size, (x, y), imgui.color_u32(*colour, 1.0), text)
