"""A relay: a small server that lets players in different homes find each other by a room code (andopy_gui.net).

Neither home router lets the other's games in, so both connect out to the relay, and it passes what one says to the
other. It keeps nothing, and doesn't look at what goes through. One file, only Python's standard library: copy it to
any computer the players can reach and run it there.

    python3 relay.py --password "between friends"               # port 47610; --port for another
    python3 relay.py --cert fullchain.pem --key privkey.pem     # encrypted: players type tls://the.address
    andopy relay --password "between friends"                   # the same, with Andopy on a PC

The computer needs a public address, and its firewall must let TCP port 47610 in. Give it a password unless anyone
at all may use it. Without --cert what's said, the password too, crosses the internet unencrypted.

Everything on the wire is a frame: the payload's length, a kind and a peer (`HEAD`), then the payload. The host of a
room has one connection for all its guests, so its frames say which guest they are to or from.
"""

import argparse
import collections
import hmac
import json
import secrets
import selectors
import signal
import socket
import ssl
import struct
import sys
import time

__all__ = ["Relay", "Wire", "serve", "PORT", "main"]

PORT = 47610
HEAD = struct.Struct("!IBI")
DATA, CAME, LEFT, DROP, ASK = range(5)      # a payload; a guest came; left; send one away; a word with the relay
BIGGEST = 256 * 1024                        # bytes a payload may have
BACKLOG = 2 * 1024 * 1024                   # bytes waiting to be sent before a connection counts as dead
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # a code's letters: none that look alike
CODE = 6


class Gone(Exception):
    """The other end hung up, or talks nonsense."""


class Wire:
    """Frames over a socket that never blocks. put() queues one, pump() sends what it can, take() reads what's there."""

    def __init__(self, sock, shake=False):
        sock.setblocking(False)
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sock, self.shaking = sock, shake   # shake: TLS still has its handshake to do
        self.got = bytearray()
        self.out = b""                          # part of a frame that's on its way
        self.queue = collections.deque()        # [key, frame]
        self.waiting = 0
        self.wants_write = False
        self.heard = time.monotonic()

    def fileno(self):
        return self.sock.fileno()

    def put(self, payload=b"", kind=DATA, peer=0, key=None):
        """Queues a frame. key: one still waiting under the same key is out of date, and is replaced."""
        if len(payload) > BIGGEST:
            raise ValueError(f"a message of {len(payload)} bytes: {BIGGEST} at most")
        frame = HEAD.pack(len(payload), kind, peer) + payload
        if key is not None:
            for q in self.queue:
                if q[0] == key:
                    self.waiting += len(frame) - len(q[1])
                    q[1] = frame
                    return
        self.queue.append([key, frame])
        self.waiting += len(frame)

    def _shake(self):
        try:
            self.sock.do_handshake()
            self.shaking = self.wants_write = False
        except ssl.SSLWantReadError:
            self.wants_write = False
        except ssl.SSLWantWriteError:
            self.wants_write = True
        except (OSError, ValueError) as e:
            raise Gone(str(e)) from e
        return not self.shaking

    def pump(self):
        """Sends what the socket takes now. Afterwards wants_write says whether some is left."""
        if self.shaking and not self._shake():
            return
        try:
            while self.out or self.queue:
                if not self.out:
                    self.out = self.queue.popleft()[1]
                n = self.sock.send(self.out)
                self.waiting -= n
                self.out = self.out[n:]
        except (BlockingIOError, ssl.SSLWantWriteError, ssl.SSLWantReadError):
            pass
        except OSError as e:
            raise Gone(str(e)) from e
        self.wants_write = bool(self.out or self.queue)
        if self.waiting > BACKLOG:
            raise Gone("too slow")

    def take(self):
        """The frames that have come in: a list of (kind, peer, payload). Raises Gone once the other end has hung up
        (the frames before that come first)."""
        if self.shaking and not self._shake():
            return []
        over = None
        try:
            for _ in range(16):                 # (not for ever, however fast they talk)
                data = self.sock.recv(65536)
                if not data:
                    over = "hung up"
                    break
                self.got += data
            else:                               # TLS may hold more that the socket won't wake us for
                while isinstance(self.sock, ssl.SSLSocket) and self.sock.pending():
                    self.got += self.sock.recv(65536)
        except (BlockingIOError, ssl.SSLWantReadError, ssl.SSLWantWriteError):
            pass
        except OSError as e:
            over = str(e) or "hung up"
        out, at = [], 0
        while len(self.got) - at >= HEAD.size:
            n, kind, peer = HEAD.unpack_from(self.got, at)
            if n > BIGGEST or kind > ASK:
                raise Gone("nonsense")
            if len(self.got) - at < HEAD.size + n:
                break
            out.append((kind, peer, bytes(self.got[at + HEAD.size:at + HEAD.size + n])))
            at += HEAD.size + n
        if at:
            del self.got[:at]
            self.heard = time.monotonic()
        if over and not out:
            raise Gone(over)
        return out

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def words(payload):
    """A payload's JSON as a dict; Gone for anything else. (Whatever it says still wants checking.)"""
    def no(x):
        raise ValueError(x)
    try:
        d = json.loads(payload.decode("utf-8"), parse_constant=no)
    except (ValueError, RecursionError) as e:
        raise Gone("nonsense") from e
    if not isinstance(d, dict):
        raise Gone("nonsense")
    return d


def said(d):
    return json.dumps(d, separators=(",", ":"), allow_nan=False).encode("utf-8")


class _Client:
    def __init__(self, wire, ip):
        self.wire, self.ip = wire, ip
        self.room, self.peer = None, 0          # peer 0: the room's host
        self.since = time.monotonic()
        self.credit, self.at = None, self.since
        self.leaving = False                    # to be hung up on once it has heard why


class _Room:
    def __init__(self, code, host, seats):
        self.code, self.host, self.seats = code, host, seats
        self.guests, self.next = {}, 1


class Relay:
    """The server. step(wait) does what there is to do; serve() steps it for ever. port 0: any that's free."""

    def __init__(self, port=PORT, password="", host="", cert=None, key=None, rooms=200, each=24, rate=512 * 1024,
                 log=None):
        self.password, self.most, self.each, self.rate = str(password or ""), rooms, each, rate
        self.log = log or (lambda text: None)
        self.tls = None
        if cert:
            self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.tls.load_cert_chain(cert, key)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":             # (there it would share the port with another program)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.sock.listen(64)
        self.sock.setblocking(False)
        self.port = self.sock.getsockname()[1]
        self.clients, self.rooms = {}, {}
        self.wrong = {}                         # ip -> [bad codes and passwords, when they're forgotten]
        self.sel = selectors.DefaultSelector()
        self.sel.register(self.sock, selectors.EVENT_READ)
        self.swept = 0.0

    # -- the loop

    def step(self, wait=1.0):
        for k, what in self.sel.select(wait):
            if k.fileobj is self.sock:
                self._accept()
                continue
            c = self.clients.get(k.fd)
            if c is None:
                continue
            try:
                if what & selectors.EVENT_READ or c.wire.shaking:
                    for kind, peer, payload in c.wire.take():
                        self._heard(c, kind, peer, payload)
                        if c.wire.fileno() not in self.clients:
                            break
                if c.wire.fileno() in self.clients:
                    self._pump(c)
            except Gone:
                self._lost(c)
        now = time.monotonic()
        if now - self.swept > 1.0:
            self.swept = now
            self._sweep(now)

    def _accept(self):
        try:
            sock, addr = self.sock.accept()
        except OSError:
            return
        ip = addr[0]
        if sum(c.ip == ip for c in self.clients.values()) >= self.each or len(self.clients) > self.most * 8:
            sock.close()
            return
        try:
            if self.tls:
                sock = self.tls.wrap_socket(sock, server_side=True, do_handshake_on_connect=False)
            c = _Client(Wire(sock, shake=self.tls is not None), ip)
        except (OSError, ValueError):
            sock.close()
            return
        self.clients[c.wire.fileno()] = c
        self.sel.register(c.wire, selectors.EVENT_READ, c)

    def _sweep(self, now):
        for c in list(self.clients.values()):
            quiet = now - c.wire.heard
            if quiet > 40 or (c.room is None and now - c.since > 15):
                self._lost(c)
        self.wrong = {ip: q for ip, q in self.wrong.items() if q[1] > now}

    def _pump(self, c):
        try:
            c.wire.pump()
        except Gone:
            self._lost(c)
            return
        if c.leaving and not c.wire.wants_write:
            self._lost(c)
            return
        self.sel.modify(c.wire, selectors.EVENT_READ | (selectors.EVENT_WRITE if c.wire.wants_write else 0), c)

    def _tell(self, c, payload=b"", kind=DATA, peer=0):
        if c.wire.fileno() in self.clients:
            c.wire.put(payload, kind, peer)
            self._pump(c)

    def _lost(self, c):
        if self.clients.pop(c.wire.fileno(), None) is None:
            return
        self.sel.unregister(c.wire)
        c.wire.close()
        room = c.room
        if room is None:
            return
        c.room = None
        if room.host is c:
            self.rooms.pop(room.code, None)
            self.log(f"room {room.code} closed")
            for g in list(room.guests.values()):
                self._lost(g)
        elif room.guests.pop(c.peer, None) is not None:
            self._tell(room.host, b"", LEFT, c.peer)

    # -- what they say

    def _heard(self, c, kind, peer, payload):
        now = time.monotonic()
        most = self.rate * 4.0
        c.credit = most if c.credit is None else min(most, c.credit + (now - c.at) * self.rate)
        c.at = now
        c.credit -= len(payload) + 64
        if c.credit < 0:
            raise Gone("too much")
        if c.leaving:
            return
        room = c.room
        if room is None:
            if kind != ASK:
                raise Gone("nonsense")
            self._ask(c, words(payload))
        elif kind == ASK:                       # (still there)
            self._tell(c, b"", ASK)
        elif room.host is not c:
            if kind == DATA:
                self._tell(room.host, payload, DATA, c.peer)
        else:
            g = room.guests.get(peer)
            if g is not None and kind == DATA:
                self._tell(g, payload)
            elif g is not None and kind == DROP:
                room.guests.pop(peer)
                g.room, g.leaving = None, True
                self._pump(g)

    def _no(self, c, why):
        c.leaving = True
        self._tell(c, said({"no": why}), ASK)

    def _ask(self, c, d):
        bad = self.wrong.setdefault(c.ip, [0, time.monotonic() + 60])
        if bad[0] >= 12:
            return self._no(c, "Too many wrong tries. Wait a minute.")
        if self.password and not hmac.compare_digest(str(d.get("password", "")).encode(), self.password.encode()):
            bad[0] += 1
            return self._no(c, "The relay wants a password, and that isn't it.")
        if d.get("do") == "open":
            seats = d.get("seats")
            if len(self.rooms) >= self.most:
                return self._no(c, "The relay is full.")
            if type(seats) is not int or not 2 <= seats <= 32:
                return self._no(c, "A room has 2 to 32 seats.")
            code = next(q for q in iter(lambda: "".join(secrets.choice(LETTERS) for _ in range(CODE)), None)
                        if q not in self.rooms)
            c.room = self.rooms[code] = _Room(code, c, seats)
            self.log(f"room {code} opened")
            self._tell(c, said({"code": code}), ASK)
        elif d.get("do") == "join":
            room = self.rooms.get(str(d.get("code", "")).upper())
            if room is None:
                bad[0] += 1
                return self._no(c, "There's no room with that code.")
            if len(room.guests) >= room.seats + 4:      # (the host decides who sits; this only keeps crowds out)
                return self._no(c, "The room is full.")
            c.room, c.peer = room, room.next
            room.next += 1
            room.guests[c.peer] = c
            self._tell(c, said({"in": True}), ASK)
            self._tell(room.host, b"", CAME, c.peer)
        else:
            raise Gone("nonsense")

    def close(self):
        for c in list(self.clients.values()):
            self._lost(c)
        self.sel.unregister(self.sock)
        self.sock.close()
        self.sel.close()


def serve(relay, stop=lambda: False):
    """Runs a relay until stop() says so (or Ctrl-C)."""
    try:
        while not stop():
            relay.step(1.0)
    except KeyboardInterrupt:
        pass
    finally:
        relay.close()


def main(argv=None):
    p = argparse.ArgumentParser(prog="relay", description="Lets players in different homes meet by a room code.")
    p.add_argument("--port", type=int, default=PORT, help=f"the TCP port to listen on (default {PORT})")
    p.add_argument("--host", default="", help="the address to listen on (default: all of them)")
    p.add_argument("--password", default="", help="only players who type this may use it")
    p.add_argument("--cert", help="a certificate (PEM), to talk TLS: players then type tls://ADDRESS")
    p.add_argument("--key", help="the certificate's private key (PEM)")
    p.add_argument("--rooms", type=int, default=200, help="rooms open at once (default 200)")
    a = p.parse_args(argv)
    r = Relay(a.port, a.password, a.host, a.cert, a.key, a.rooms,
              log=lambda text: print(time.strftime("%H:%M:%S"), text, flush=True))
    print(f"relay on port {r.port}" + (", encrypted" if r.tls else "")
          + ("" if a.password else ". No password: anyone who finds it can use it."), flush=True)
    halt = []
    try:
        signal.signal(signal.SIGTERM, lambda *_: halt.append(1))
    except ValueError:                          # (not the main thread)
        pass
    serve(r, lambda: bool(halt))


if __name__ == "__main__":
    main()
