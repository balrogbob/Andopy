"""Playing together: rooms on the same Wi-Fi, or over the internet through a relay (andopy_gui.relay).

One player hosts a room and the others join it, on phones and PCs alike. The host's program is the referee: it keeps
the game's true state, and what guests say goes to it (or through it to the others). Everything happens on a thread
of its own, so nothing here ever waits; read what has come once a frame:

    from andopy_gui import net

    room = net.host("mygame/1", "Ann", seats=4)         # guests must ask for the same game, version and all
    room = net.join("mygame/1", "Ben", "192.168.1.20")  # or the "address:port" that room.addresses tells
    room = net.host("mygame/1", "Ann", 4, relay="relay.example.org", password="...")      # room.code: "K7QM2X"
    room = net.join("mygame/1", "Ben", "K7QM2X", relay="relay.example.org", password="...")

    for what, who, msg in room.events():                # once a frame
        if what == "msg":       # who sent it (0 is the host), msg what they said: anything JSON can say
        elif what == "came":    # somebody new (the host: room.send(state, to=who))
        elif what == "back":    # after a dropped connection: they've missed things, so the host tells them all again
        elif what == "away":    # their connection dropped; they've half a minute to come back
        elif what == "left":    # gone for good
        elif what == "closed":  # it's over, and room.why says why
    room.send({"move": [3, 4]})                         # to everybody else; to=0 only to the host
    room.send({"at": [x, z]}, key="at")                 # a newer one replaces an older still waiting to go

    room.me, room.hosting, room.state                   # my number; "opening", "open", "away" or "closed"
    room.people                                         # {number: Person(name, ping, away)}, the host first
    room.now()                                          # seconds on a clock all of them share
    room.lock()                                         # started: no newcomers (lock(False) lets them in again)
    room.let("afar", True), room.lets                   # what the host lets guests do, and everybody knows of
    room.kick(who), room.close()

What comes from other people's programs can be anything at all: check it before using it (its type, its range, and
whether it was their turn). Names are cleaned already, and messages are JSON of at most 256 KB, never code.

A game that sends pictures or sound says room.raw = True as soon as it has the room: then a message may be bytes as
well, and room.send(data, to=who) sends them as they are. Without it, somebody who sends any is hung up on.
room.waiting(who) says how many bytes haven't gone out to them yet: don't send more than the line takes.

Lobby is a window that does all of this for a game: a name, the games found on this Wi-Fi, an address to type, a
relay and its codes, who's in, and Start.

    lobby = net.Lobby("mygame/1", "My Game", seats=4)
    got = lobby.draw(f)                                 # between new_frame and render; "start" (the host pressed it),
    lobby.room                                          # "back", or None; and the room, once there is one

Two players on the same device need none of this: take turns, or split the screen.
"""

import collections
import ipaddress
import json
import os
import queue
import secrets
import selectors
import socket
import ssl
import struct
import sys
import threading
import time
import weakref

from andopy_gui import relay as _relay
from andopy_gui.relay import ASK, CAME, DATA, DROP, LEFT, Gone, Wire, said, words

__all__ = ["Room", "Person", "Finder", "Found", "Lobby", "host", "join", "settings", "save_settings", "clean",
           "addresses", "PORT"]

PORT = 47611                # TCP, where a room on the Wi-Fi listens (another if it's taken)
FIND = 47612                # UDP, where rooms answer "who's playing?"
SPEAKS = 1                  # this protocol's version
GRACE = 30.0                # seconds a dropped guest may take to come back
QUIET = 9.0                 # seconds without a word before a connection counts as dropped
RAW = struct.Struct("!BHB")  # before bytes: a nought (JSON has none), who they're to or from, whether for everybody
CHATTER = 400.0             # messages a second a guest may send (and twice that at once)


# --------------------------------------------------------------------------- the player's settings

def _path():
    base = os.environ.get("ANDOPY_WORKSPACE") or os.path.join(os.path.expanduser("~"), ".andopy")
    return os.path.join(base, "net.json")


_settings = {}


def settings():
    """{"name", "relay" (its address), "password" (the relay's), "address" (joined last), "pace" (the KB a second that
    the hub's big screens may take, in words: "" for as it comes)}, saved for every game."""
    if not _settings:
        _settings.update(name="Player", relay="", password="", address="", pace="")
        try:
            with open(_path(), encoding="utf-8") as f:
                got = json.load(f)
            for k in _settings:
                if isinstance(got.get(k), str):
                    _settings[k] = got[k][:200]
        except (OSError, ValueError, AttributeError):
            pass
        _settings["name"] = clean(_settings["name"])
    return _settings


def save_settings():
    """Remembers settings() for every game."""
    try:
        os.makedirs(os.path.dirname(_path()), exist_ok=True)
        with open(_path(), "w", encoding="utf-8") as f:
            json.dump(settings(), f)
    except OSError:
        pass


def clean(name, most=16):
    """A name fit to show: printable, on one line, not too long, never empty."""
    name = "".join(c if c.isprintable() else " " for c in str(name)[:200])
    return " ".join(name.split())[:most].strip() or "Player"


def addresses():
    """This device's addresses on its networks, likeliest first."""
    out = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))         # (sends nothing: it only asks which way out it would take)
            out.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        out += [a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    out = [a for k, a in enumerate(out) if a not in out[:k] and not a.startswith("127.") and a != "0.0.0.0"]
    return out or ["127.0.0.1"]


def _split(address, port):
    """("host", port, whether it's TLS) from "host", "host:port" or "tls://host:port"."""
    a = str(address).strip()
    tls = a.lower().startswith("tls://")
    a = a.split("://", 1)[-1].strip("/ ")
    name, colon, p = a.rpartition(":")
    if colon and p.isdigit() and 0 < int(p) < 65536:
        a, port = name, int(p)
    if not a or any(c.isspace() for c in a):
        raise ValueError("That isn't an address.")
    return a, port, tls


# --------------------------------------------------------------------------- a room

class Person:
    """Somebody in a room. ping: milliseconds there and back to the host; away: their connection has dropped."""

    __slots__ = ("id", "name", "ping", "away")

    def __init__(self, id, name, ping=0, away=False):
        self.id, self.name, self.ping, self.away = id, name, ping, away

    def __repr__(self):
        return f"<Person {self.id} {self.name!r}{' away' if self.away else ''}>"


class _Link:
    """The host's end of a guest's connection: a socket of its own, or a peer behind the relay's."""

    def __init__(self, wire, peer=None):
        self.wire, self.peer, self.who = wire, peer, None
        self.since = self.heard = self.at = time.monotonic()
        self.credit = CHATTER * 2
        self.rtt = 0.0


class _Seat:
    def __init__(self, person):
        self.person, self.token, self.link, self.until = person, secrets.token_hex(16), None, 0.0


_latest = [lambda: None]                                 # (a weak reference to the last Room made)


def current():
    """The Room this program's in, with others or waiting for them, or None."""
    room = _latest[0]()
    return room if room is not None and not room._stop and room.state in ("open", "away") else None


class Room:
    """A room, as its host or a guest (see the module). Made by host() and join()."""

    def __init__(self, game, name, seats=2, target=None, relay=None, password="", port=None, hosting=False,
                 find=True):
        self.game, self.name, self.seats, self.hosting = str(game), clean(name), int(seats), hosting
        self.state, self.why, self.code = "opening", "", ""
        self.me = 0 if hosting else None
        self.people = {0: Person(0, self.name)} if hosting else {}
        self.addresses, self.locked, self.lets = [], False, {}
        _latest[0] = weakref.ref(self)
        self.target, self.relay, self.password = target, (relay or "").strip(), password
        self._port, self._find = port, find
        self._events, self._todo = queue.SimpleQueue(), collections.deque()
        self._t0, self._ahead, self._best = time.monotonic(), 0.0, None      # the shared clock
        self._stop, self._token = False, None
        self.raw = False                        # whether bytes may be sent, too
        self._links, self._seats, self._ids = [], {}, 1
        self._relaying = self._wire = None
        self._mark = secrets.token_hex(8)       # (tells rooms of the same name apart, in the list of those found)
        self._sel = selectors.DefaultSelector()
        self._bell, self._ring = socket.socketpair()
        self._bell.setblocking(False)
        self._ring.setblocking(False)
        self._thread = threading.Thread(target=self._run, name="andopy-net", daemon=True)
        self._thread.start()

    def __repr__(self):
        return f"<Room {self.game} {self.state} {'host' if self.hosting else 'guest'} {list(self.people.values())}>"

    # -- for the game (its thread)

    def events(self):
        """What has happened since last time: a list of (what, who, msg)."""
        out = []
        while True:
            try:
                out.append(self._events.get_nowait())
            except queue.Empty:
                return out

    def send(self, msg, to=None, key=None):
        """Says something to everybody else in the room, or to one of them. key: newest only (see the module)."""
        if self.state == "closed":
            return
        if isinstance(msg, bytes):
            if len(msg) > _relay.BIGGEST - 64:
                raise ValueError(f"a message of {len(msg)} bytes is too big")
            return self._do(("send", RAW.pack(0, 0 if self.hosting or to is None else to,
                                              to is None and not self.hosting) + msg, to, key))
        payload = {"m": msg}
        if not self.hosting:
            payload.update({} if to is None else {"to": to}, **({} if key is None else {"k": key}))
        payload = said(payload)
        if len(payload) > _relay.BIGGEST - 64:
            raise ValueError(f"a message of {len(payload)} bytes is too big")
        self._do(("send", payload, to, key))

    def waiting(self, who=0):
        """Bytes that are still to go out to somebody (a guest's all go to the host)."""
        if not self.hosting:
            w = self._wire
            return w.waiting if w is not None else 0
        return next((q.wire.waiting for q in tuple(self._links) if q.who == who), 0)

    def now(self):
        """Seconds on the host's clock, the same for everybody to within a few hundredths."""
        return time.monotonic() - self._t0 + self._ahead

    def lock(self, on=True):
        """No newcomers (on), or let them in again. Those who drop out may come back all the same."""
        self.locked = bool(on)

    def let(self, what, on=True):
        """The host: whether guests may do something. They hear of it within a second or so."""
        if self.hosting:
            self.lets = {**self.lets, str(what): bool(on)}

    def kick(self, who, why="The host sent you away."):
        if self.hosting:
            self._do(("kick", who, why))

    def close(self, wait=0.5):
        """Leaves; a host's guests are told it's over."""
        self._stop = True
        self._do(None)
        if wait and threading.current_thread() is not self._thread:
            self._thread.join(wait)

    @property
    def others(self):
        """Everybody but me: a list of Persons."""
        return [p for k, p in sorted(self.people.items()) if k != self.me]

    def _do(self, what):
        self._todo.append(what)
        try:
            self._ring.send(b"!")
        except OSError:                         # (full, so it's ringing already; or shut)
            pass

    # -- the thread

    def _tell(self, what, who=None, msg=None):
        self._events.put((what, who, msg))

    def _run(self):
        why = ""
        try:
            self._sel.register(self._bell, selectors.EVENT_READ, None)
            (self._host if self.hosting else self._guest)()
        except Gone as e:
            why = str(e)
        except Exception as e:                  # a game shouldn't hang because its network thread died quietly
            why = f"The network failed: {e}"
            if not isinstance(e, OSError):
                sys.excepthook(*sys.exc_info())
        finally:
            for w in {id(q.wire): q.wire for q in self._links}.values():
                w.close()
            for w in (self._wire, self._relaying):
                if w is not None:
                    w.close()
            self._sel.close()
            self._bell.close()
            self._ring.close()
            self.why = "" if self._stop else why or "The connection was lost."
            self.state = "closed"
            self._tell("closed", None, self.why)

    def _hush(self):
        try:
            while self._bell.recv(4096):
                pass
        except OSError:
            pass

    def _watch(self, wire):
        """Sends what a wire can take now, and has the selector wait for the rest."""
        wire.pump()
        want = selectors.EVENT_READ | (selectors.EVENT_WRITE if wire.wants_write else 0)
        if self._sel.get_key(wire).events != want:
            self._sel.modify(wire, want, wire)

    def _dial(self, address, port):
        """A Wire to an address: connected, and encrypted if it's tls://."""
        name, port, tls = _split(address, port)
        try:
            sock = socket.create_connection((name, port), timeout=6.0)
        except (OSError, UnicodeError) as e:
            raise Gone(f"Nobody answers at {name}, port {port}.") from e
        try:
            if tls:
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=name)
            return Wire(sock)
        except (OSError, ValueError) as e:
            sock.close()
            raise Gone(f"{name} can't be trusted, or doesn't speak TLS: {e}") from e

    def _through(self, ask):
        """A Wire to the relay, and its answer."""
        w = self._dial(self.relay, _relay.PORT)
        try:
            w.put(said(dict(ask, password=self.password)), ASK)
            end = time.monotonic() + 8.0
            while time.monotonic() < end and not self._stop:
                w.pump()
                for kind, _, payload in w.take()[:1]:   # (it says nothing more until it has heard from us)
                    d = words(payload) if kind == ASK else {}
                    if "no" in d:
                        raise Gone(str(d["no"])[:200])
                    return w, d
                time.sleep(0.02)
            raise Gone("The relay doesn't answer.")
        except Gone as e:
            w.close()
            raise Gone("The relay hung up." if str(e) == "hung up" else str(e)) from e

    # -- hosting

    def _host(self):
        server = found = None
        try:
            for port in ((self._port,) if self._port is not None else (PORT, PORT + 10, PORT + 20, 0)):
                server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                if sys.platform != "win32":
                    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    server.bind(("", port))
                    server.listen(16)
                    break
                except OSError:
                    server.close()
                    server = None
            if server is None and not self.relay:
                raise Gone("This device won't let others connect to it.")
            if server is not None:
                server.setblocking(False)
                self._sel.register(server, selectors.EVENT_READ, server)
                port = server.getsockname()[1]
                self.addresses = [a if port == PORT else f"{a}:{port}" for a in addresses()]
                found = self._listen() if self._find else None
            if self.relay:
                self._relaying, d = self._through({"do": "open", "seats": self.seats})
                self.code = str(d.get("code", ""))[:12]
                self._sel.register(self._relaying, selectors.EVENT_READ, self._relaying)
            self.state = "open"
            self._tell("open", 0)
            self._hosting(server, found, port if server is not None else 0)
        finally:
            for s in (server, found):
                if s is not None:
                    s.close()

    def _listen(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT") and sys.platform == "darwin":
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            s.bind(("", FIND))
            s.setblocking(False)
        except OSError:
            s.close()
            return None
        self._sel.register(s, selectors.EVENT_READ, s)
        return s

    def _answer(self, s, port):
        """Somebody on the network asks who's playing."""
        for _ in range(20):
            try:
                data, who = s.recvfrom(1024)
            except OSError:
                return
            if data == b"andopy? " + self.game.encode() and self._near(who[0]):
                try:
                    s.sendto(said({"andopy": SPEAKS, "game": self.game, "name": self.name, "port": port,
                                   "mark": self._mark, "people": len(self.people), "seats": self.seats,
                                   "open": self._room_left()}), who)
                except OSError:
                    pass

    def _near(self, ip):
        """Whether an address is on a network of ours (nobody further off gets an answer)."""
        ours = {a.split(":")[0].rsplit(".", 2)[0] for a in self.addresses}
        try:
            return ip.rsplit(".", 2)[0] in ours or ipaddress.ip_address(ip).is_private
        except ValueError:
            return False

    def _room_left(self):
        return not self.locked and len(self._seats) + 1 < self.seats

    def _hosting(self, server, found, port):
        beat = 0.0
        while True:
            for k, _ in self._sel.select(0.25):
                if k.fileobj is self._bell:
                    self._hush()
                elif k.fileobj is server:
                    self._welcome(server)
                elif k.fileobj is found:
                    self._answer(found, port)
                elif k.fileobj is self._relaying:
                    self._from_relay()
                else:
                    self._from_guest(k.data)
            while self._todo:
                what = self._todo.popleft()
                if what is None:
                    continue
                if what[0] == "send":
                    self._pass_on(what[1], 0, what[2], what[3])
                elif what[0] == "kick" and what[1] in self._seats:
                    self._show_out(what[1], what[2])
            now = time.monotonic()
            if now - beat > 1.0:
                beat = now
                self._beat(now)
            for q in list(self._links):
                if q.peer is None:
                    try:
                        self._watch(q.wire)
                    except Gone:
                        self._dropped(q)
            if self._relaying is not None:
                self._watch(self._relaying)
            if self._stop:
                return self._goodbye()

    def _goodbye(self):
        for q in self._links:
            if q.who is not None:
                self._say(q, {"bye": "The host has closed the room."})
        end = time.monotonic() + 0.4
        wires = {id(q.wire): q.wire for q in self._links}.values()
        while time.monotonic() < end:
            busy = False
            for w in wires:
                try:
                    w.pump()
                    busy = busy or w.wants_write
                except Gone:
                    pass
            if not busy:
                return
            time.sleep(0.01)

    def _welcome(self, server):
        try:
            sock, _ = server.accept()
        except OSError:
            return
        if len(self._links) > self.seats + 8:
            sock.close()
            return
        q = _Link(Wire(sock))
        self._links.append(q)
        self._sel.register(q.wire, selectors.EVENT_READ, q.wire)

    def _from_guest(self, wire):
        q = next((q for q in self._links if q.wire is wire), None)
        if q is None:
            return
        try:
            for kind, _, payload in wire.take():
                self._heard(q, kind, payload)
                if q not in self._links:
                    return
        except Gone:
            self._dropped(q)

    def _from_relay(self):
        for kind, peer, payload in self._relaying.take():       # (Gone here ends the room: nobody could get in)
            q = next((q for q in self._links if q.peer == peer), None)
            if kind == CAME and q is None:
                self._links.append(_Link(self._relaying, peer))
            elif kind == LEFT and q is not None:
                self._dropped(q)
            elif kind == DATA and q is not None:
                try:
                    self._heard(q, kind, payload)
                except Gone:
                    self._dropped(q)

    def _say(self, q, d, key=None):
        q.wire.put(said(d), DATA, q.peer or 0, key=None if key is None else (q.peer, key))

    def _heard(self, q, kind, payload):
        now = q.heard = time.monotonic()
        q.credit = min(CHATTER * 2, q.credit + (now - q.at) * CHATTER) - 1
        q.at = now
        if kind != DATA or q.credit < 0:
            raise Gone("nonsense")
        if payload[:1] == b"\0" and q.who is not None and self.raw and len(payload) >= RAW.size:
            _, to, everybody = RAW.unpack_from(payload)
            if to == 0:
                self._tell("msg", q.who, payload[RAW.size:])
            if to or everybody:
                self._pass_on(RAW.pack(0, q.who, 0) + payload[RAW.size:], q.who, None if everybody else to, None)
            return
        d = words(payload)
        if q.who is None:
            self._hello(q, d)
        elif "m" in d:
            to = d.get("to")
            if to == 0 or to is None:
                self._tell("msg", q.who, d["m"])
            if to != 0:
                self._pass_on(said({"m": d["m"], "from": q.who}), q.who, to, d.get("k"))
        elif "pong" in d:
            t = d["pong"]
            if isinstance(t, float) and 0 <= now - self._t0 - t < 60:
                rtt = now - self._t0 - t
                q.rtt = rtt if not q.rtt else q.rtt * 0.7 + rtt * 0.3
                if q.who in self.people:
                    self.people[q.who].ping = int(q.rtt * 1000)
        elif "bye" in d:
            who = q.who
            self._hang_up(q)
            self._gone(who)

    def _hello(self, q, d):
        def no(why):
            self._say(q, {"no": why})
            self._hang_up(q, gently=True)
        if d.get("speaks") != SPEAKS or not isinstance(d.get("game"), str):
            return no("They play with another version of Andopy.")
        if d["game"] != self.game:
            return no("They're playing something else, or another version of it.")
        token = d.get("token")
        seat = next((s for s in self._seats.values() if isinstance(token, str)
                     and secrets.compare_digest(s.token.encode(), token.encode("utf-8", "replace"))), None)
        if seat is not None:                    # somebody whose connection had dropped
            if seat.link is not None:
                old, seat.link = seat.link, None
                old.who = None
                self._hang_up(old)
            seat.person.away, what = False, "back"
        else:
            if self.locked:
                return no("They've started already.")
            if not self._room_left():
                return no("The room is full.")
            name, taken = clean(d.get("name", "")), {p.name for p in self.people.values()}
            n, plain = 2, name
            while name in taken:
                name, n = f"{plain[:13]} {n}", n + 1
            seat = _Seat(Person(self._ids, name))
            self._ids += 1
            self._seats[seat.person.id] = seat
            self.people = {**self.people, seat.person.id: seat.person}
            what = "came"
        q.who, seat.link = seat.person.id, q
        self._say(q, {"in": q.who, "token": seat.token, "seats": self.seats, "people": self._list()})
        self._everyone()
        self._tell(what, q.who)

    def _list(self):
        return [[p.id, p.name, p.ping, p.away] for p in self.people.values()]

    def _everyone(self):
        for q in self._links:
            if q.who is not None:
                self._say(q, {"people": self._list(), "lets": self.lets}, key="people")

    def _pass_on(self, payload, sender, to, key):
        for q in self._links:
            if q.who is not None and q.who != sender and (to is None or q.who == to):
                k = key if isinstance(key, (str, int)) else None
                q.wire.put(payload, DATA, q.peer or 0, key=None if k is None else (q.peer, sender, k))

    def _beat(self, now):
        for q in list(self._links):
            if now - q.heard > QUIET or q.who is None and now - q.since > QUIET:
                self._dropped(q)
            elif q.who is not None:
                self._say(q, {"ping": now - self._t0, "rtt": q.rtt}, key="ping")
        self._everyone()
        for who, s in list(self._seats.items()):
            if s.link is None and now > s.until:
                self._gone(who)
        if self._relaying is not None:
            self._relaying.put(b"", ASK, key="here")
            if now - self._relaying.heard > QUIET * 2:
                raise Gone("The relay has gone quiet.")

    def _hang_up(self, q, gently=False):
        if q in self._links:
            self._links.remove(q)
        if q.peer is not None:
            q.wire.put(b"", DROP, q.peer)
            return
        if gently:                              # (what it was told should get there first)
            try:
                q.wire.pump()
                q.wire.sock.shutdown(socket.SHUT_WR)
            except (Gone, OSError):
                pass
        try:
            self._sel.unregister(q.wire)
        except (KeyError, ValueError):
            pass
        q.wire.close()

    def _dropped(self, q):
        who = q.who
        self._hang_up(q)
        s = self._seats.get(who)
        if s is not None and s.link is q:
            s.link, s.until, s.person.away = None, time.monotonic() + GRACE, True
            self._everyone()
            self._tell("away", who)

    def _gone(self, who):
        if self._seats.pop(who, None) is not None:
            self.people = {k: p for k, p in self.people.items() if k != who}
            self._everyone()
            self._tell("left", who)

    def _show_out(self, who, why):
        s = self._seats[who]
        if s.link is not None:
            self._say(s.link, {"bye": str(why)[:200]})
            q, s.link = s.link, None
            self._hang_up(q, gently=True)
        self._gone(who)

    # -- being a guest

    def _guest(self):
        until = None
        while True:
            try:
                self._visit()
                return
            except Gone as e:
                self._leave_wire()
                if self._stop:
                    return
                if getattr(e, "final", False) or self._token is None:
                    raise
                now = time.monotonic()
                if self.state == "open":
                    self.state, until = "away", now + GRACE - 3
                    self._tell("away", self.me)
                if now > until:
                    raise Gone("The connection was lost.") from e
            time.sleep(1.0)

    def _leave_wire(self):
        w, self._wire = self._wire, None
        if w is not None:
            try:
                self._sel.unregister(w)
            except (KeyError, ValueError):
                pass
            w.close()

    def _visit(self):
        """One connection to the host, from the first word until it's lost (Gone) or we leave."""
        if self.relay:
            self._wire, _ = self._through({"do": "join", "code": self.target})
        else:
            try:
                self._wire = self._dial(self.target, PORT)
            except ValueError as e:
                raise Gone(str(e)) from e
        w = self._wire
        self._sel.register(w, selectors.EVENT_READ, w)
        w.put(said({"speaks": SPEAKS, "game": self.game, "name": self.name, "token": self._token}))
        heard = time.monotonic()
        while True:
            for k, _ in self._sel.select(0.25):
                if k.fileobj is self._bell:
                    self._hush()
            for kind, _, payload in w.take():
                heard = time.monotonic()
                if kind == DATA and payload[:1] == b"\0" and self.raw and len(payload) >= RAW.size:
                    self._tell("msg", RAW.unpack_from(payload)[1], payload[RAW.size:])
                elif kind == DATA:
                    self._told(words(payload))
            while self._todo:
                what = self._todo.popleft()
                if what is None or self.state != "open":        # (lost: the host tells us all when we're back)
                    continue
                _, payload, _, key = what
                w.put(payload, key=key)
            if self._stop:
                w.put(said({"bye": True}))
                w.pump()
                return
            if time.monotonic() - heard > QUIET:
                raise Gone("The host has gone quiet.")
            self._watch(w)

    def _told(self, d):
        def over(why):
            e = Gone(str(why)[:200])
            e.final = True
            raise e
        if "no" in d:
            over(d["no"])
        if "bye" in d:
            over(d["bye"])
        try:
            if "people" in d:
                self.people = {int(i): Person(int(i), clean(n), int(ping), bool(away))
                               for i, n, ping, away in d["people"][:64]}
            if isinstance(d.get("lets"), dict):
                self.lets = {str(k)[:32]: v is True for k, v in list(d["lets"].items())[:32]}
            if "in" in d:
                self.me, self._token, self.seats = int(d["in"]), str(d["token"]), int(d["seats"])
                what = "back" if self.state == "away" else "open"
                self.state = "open"
                self._tell(what, self.me)
            elif "ping" in d:
                self._wire.put(said({"pong": d["ping"]}))
                rtt = min(2.0, max(0.0, float(d.get("rtt") or 0.0)))
                ahead = float(d["ping"]) + rtt / 2 - (time.monotonic() - self._t0)
                if rtt and (self._best is None or rtt <= self._best * 1.2):     # (the quickest trips tell it best)
                    self._ahead = ahead if self._best is None else self._ahead * 0.7 + ahead * 0.3
                    self._best = rtt if self._best is None else min(rtt, self._best)
                elif self._best is None:
                    self._ahead = ahead
                else:
                    self._best *= 1.05
            elif "m" in d:
                who = d.get("from", 0)
                if type(who) is int:
                    self._tell("msg", who, d["m"])
        except (TypeError, ValueError, KeyError, OverflowError) as e:
            raise Gone("nonsense") from e


def host(game, name=None, seats=2, relay=None, password=None, port=None, find=True):
    """Opens a room: on this network, and with relay an address, over the internet too (its code is room.code).
    seats: how many may be in it, the host counted. port: the one to listen on. find=False: it isn't announced."""
    s = settings()
    return Room(game, s["name"] if name is None else name, seats, None, relay,
                s["password"] if password is None else password, port, hosting=True, find=find)


def join(game, name=None, target="", relay=None, password=None):
    """Joins the room at an address on this network, or with relay, the one with that code."""
    s = settings()
    return Room(game, s["name"] if name is None else name, 2, str(target).strip(), relay,
                s["password"] if password is None else password)


# --------------------------------------------------------------------------- who's playing here?

class Found:
    """A room on this network: name (its host's), address (for join), people, seats, open (there's a place)."""

    __slots__ = ("name", "address", "people", "seats", "open", "seen")

    def __init__(self, name, address, people, seats, open, seen):
        self.name, self.address, self.people, self.seats, self.open = name, address, people, seats, open
        self.seen = seen


class Finder:
    """Looks for a game's rooms on this network. look() once a frame returns those there are."""

    def __init__(self, game):
        self.game, self.rooms, self._asked = str(game), {}, -9.0
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self.sock.setblocking(False)
        except OSError:
            self.sock = None

    def look(self):
        now = time.monotonic()
        if self.sock is None:
            return []
        if now - self._asked > 1.0:
            self._asked = now
            near = {a.rsplit(".", 1)[0] + ".255" for a in addresses()}
            for to in {"255.255.255.255", "127.0.0.1", "127.255.255.255"} | near:
                try:
                    self.sock.sendto(b"andopy? " + self.game.encode(), (to, FIND))
                except OSError:
                    pass
        for _ in range(50):
            try:
                data, who = self.sock.recvfrom(2048)
            except OSError:
                break
            try:
                d = words(data)
                if d.get("andopy") != SPEAKS or d.get("game") != self.game:
                    continue
                port = int(d["port"])
                key = str(d["mark"])[:32]
                at = self.rooms[key].address if key in self.rooms else f"{who[0]}:{port}"   # (it has several)
                if len(self.rooms) < 40 or key in self.rooms:
                    self.rooms[key] = Found(clean(d["name"]), at, int(d["people"]), int(d["seats"]), bool(d["open"]),
                                            now)
            except (Gone, TypeError, ValueError, KeyError):
                continue
        self.rooms = {k: q for k, q in self.rooms.items() if now - q.seen < 4.0}
        return sorted(self.rooms.values(), key=lambda q: (not q.open, q.name, q.address))

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock = None


# --------------------------------------------------------------------------- the lobby

class Lobby:
    """The window before a game together (see the module). options(room) draws what the host may choose (guests see
    it too: let them only read it); ready(room) says why it can't start yet, or None. least: how many it takes."""

    def __init__(self, game, title, seats=2, options=None, ready=None, least=2):
        self.game, self.title, self.seats, self.least = game, title, seats, least
        self.options, self.ready = options, ready
        self.room, self.finder, self.error, self.typed = None, None, "", ""

    def open(self, room):
        """Takes up a room (or None: back to choosing one)."""
        if self.room is not None and self.room is not room:
            self.room.close(0)
        self.room = room
        if room is not None:
            self.error = ""
            self._stop_looking()

    def _stop_looking(self):
        if self.finder is not None:
            self.finder.close()
            self.finder = None

    def leave(self):
        """Out of the room, if we're in one."""
        self.open(None)

    def draw(self, f):
        """The window. "start": the host starts it; "back": they've had enough; None otherwise."""
        from andopy_gui import friends, imgui, touch
        k = max(1.0, touch.layer(f.view).scale) if getattr(f, "view", None) is not None else 1.0
        if self.room is not None and self.room.state == "closed":
            self.error, self.room = self.room.why, None
        elif self.room is None and friends.active():     # (from the hub, with friends: they needn't look for you)
            friends.link().enter(self)
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(f.width - 16, 470 * k), 0))
        imgui.set_next_window_size_constraints((0, 0), (f.width, f.height - 16))
        imgui.begin(f"{self.title}: together###lobby", None, imgui.WindowFlags_.no_collapse
                    | imgui.WindowFlags_.no_move | imgui.WindowFlags_.no_resize)
        try:
            return self._choose(imgui, k) if self.room is None else self._wait(imgui, k)
        finally:
            imgui.end()

    def _choose(self, im, k):
        from andopy_gui import friends
        s = settings()
        if self.finder is None:
            self.finder = Finder(self.game)
        tall = (-1, 40 * k)
        if self.error:
            im.push_text_wrap_pos(0.0)
            im.text_colored((1.0, 0.55, 0.45, 1.0), self.error)
            im.pop_text_wrap_pos()
        if friends.active():
            friends.link().choose(im, self, tall)
        _, s["name"] = im.input_text("your name", s["name"][:40])
        im.separator_text("On this Wi-Fi")
        found = self.finder.look()
        for n, q in enumerate(found):
            label = f"Join {q.name}   ({q.people} of {q.seats})" if q.open else f"{q.name}: full, or playing"
            im.begin_disabled(not q.open)
            if im.button(f"{label}###found{n}", tall):
                self._go(None, q.address)
            im.end_disabled()
        if not found:
            im.text_disabled("Nobody's waiting yet." if self.finder.sock else "This device can't look for games.")
        if im.button("Host a game here", tall):
            self._go(None)
        _, s["address"] = im.input_text("address", s["address"])
        im.same_line()
        if im.button("Join##address") and s["address"].strip():
            self._go(None, s["address"])
        if im.collapsing_header("Over the internet"):
            im.text_wrapped("Needs a relay: a small program one of you runs on a computer everyone can reach "
                            "(\"andopy relay\"). All of you type the same address and password.")
            _, s["relay"] = im.input_text("relay", s["relay"])
            _, s["password"] = im.input_text("password", s["password"], im.InputTextFlags_.password)
            im.begin_disabled(not s["relay"].strip())
            if im.button("Open a room", tall):
                self._go(s["relay"])
            _, self.typed = im.input_text("room code", self.typed.upper()[:8])
            im.same_line()
            if im.button("Join##code") and self.typed.strip():
                self._go(s["relay"], self.typed)
            im.end_disabled()
        im.separator()
        if im.button("Back", tall):
            save_settings()
            self._stop_looking()
            self.error = ""
            return "back"
        return None

    def _go(self, relay, target=None):
        s = settings()
        s["name"] = clean(s["name"])
        save_settings()
        if target is None:
            self.open(host(self.game, seats=self.seats, relay=relay))
        else:
            self.open(join(self.game, target=target, relay=relay))

    def _wait(self, im, k):
        room, out, tall = self.room, None, (-1, 40 * k)
        if room.state != "open":
            im.text("Connecting..." if room.state == "opening" else "The connection dropped. Trying again...")
        elif room.hosting:
            if room.code:
                im.text("Room code:")
                im.same_line()
                im.text_colored((1.0, 0.85, 0.45, 1.0), room.code)
            if room.addresses:
                im.text_wrapped("Others on this Wi-Fi find you in their list, or type " + " or ".join(
                    room.addresses[:2]))
        else:
            im.text("You're in. The host starts the game.")
        im.separator_text(f"Here: {len(room.people)} of {room.seats}")
        for p in list(room.people.values()):
            note = "host" if p.id == 0 else "connection dropped" if p.away else f"{p.ping} ms"
            im.text(f"{p.name}{' (you)' if p.id == room.me else ''}")
            im.same_line()
            im.text_disabled(note)
            if room.hosting and p.id:
                im.same_line()
                if im.small_button(f"Send away##{p.id}"):
                    room.kick(p.id)
        if self.options is not None and room.state == "open":
            im.separator()
            self.options(room)
        im.separator()
        if room.hosting and room.state == "open":
            why = f"Waiting for {'another player' if self.least == 2 else 'more players'}" \
                if len(room.people) < self.least else self.ready(room) if self.ready else None
            im.begin_disabled(why is not None)
            if im.button(why or "Start", (-1, 46 * k)):
                out = "start"
            im.end_disabled()
        if im.button("Leave", tall):
            self.leave()
        return out
