"""Tests andopy_gui.net and andopy_gui.relay over real sockets on this computer: rooms, messages, dropped
connections, what a hostile program might send, finding rooms, and the relay (with TLS too).

Run: python tests/net/test_net.py  (exits nonzero on failure)
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
WORK = tempfile.mkdtemp(prefix="andopy-net-")
os.environ["ANDOPY_WORKSPACE"] = WORK
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))

from andopy_gui import net, relay  # noqa: E402

failures = []
G = "test/1"


def check(name, cond, extra=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, extra)


class Heard:
    """A room with everything it has said so far."""

    def __init__(self, room):
        self.room, self.all = room, []

    def got(self):
        self.all += self.room.events()
        return self.all

    def msgs(self):
        return [(who, m) for what, who, m in self.got() if what == "msg"]

    def saw(self, what, who=None):
        return any(e[0] == what and (who is None or e[1] == who) for e in self.got())


def until(cond, seconds=6.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


def local(room):
    """Where to join a room from this computer."""
    until(lambda: room.state != "opening")
    a = room.addresses[0]
    return "127.0.0.1:" + (a.split(":")[1] if ":" in a else str(net.PORT))


def table(n=2, seats=4, **kw):
    """A host and n guests, all in."""
    h = net.host(G, "Ann", seats, port=0, find=False, **kw)
    guests = [net.join(G, "Ben", local(h)) for _ in range(n)]
    rooms = [Heard(r) for r in [h] + guests]
    check("everybody gets in", until(lambda: len(h.people) == n + 1 and all(r.state == "open" for r in guests)
                                     and all(len(r.people) == n + 1 for r in guests)), rooms)
    return sorted(rooms, key=lambda r: r.room.me)           # (they knock at once: whoever's let in first is 1)


def done(rooms):
    for r in reversed(rooms):
        r.room.close()


def raw(where, hello=None):
    """Somebody who talks the protocol by hand."""
    name, port = where.split(":")
    s = socket.create_connection((name, int(port)), timeout=5)
    if hello is not None:
        s.sendall(frame(json.dumps(hello).encode()))
    return s


def frame(payload, kind=0, peer=0):
    return relay.HEAD.pack(len(payload), kind, peer) + payload


def shut(s):
    """Whether the other end has hung up."""
    s.settimeout(5)
    try:
        while s.recv(65536):
            pass
        return True
    except (ConnectionError, BrokenPipeError):
        return True
    except TimeoutError:
        return False


def test_talk():
    rooms = table(2)
    h, a, b = rooms
    check("numbers", sorted([a.room.me, b.room.me]) == [1, 2] and h.room.me == 0)
    check("names are told apart", sorted(p.name for p in h.room.people.values()) == ["Ann", "Ben", "Ben 2"],
          h.room.people)
    check("the host hears them come", until(lambda: h.saw("came", 1) and h.saw("came", 2)))
    a.room.send({"all": "é😀"})
    h.room.send([1, 2.5, None])
    b.room.send("psst", to=0)
    h.room.send("only you", to=b.room.me)
    a.room.send("you", to=b.room.me)
    me, you = a.room.me, b.room.me
    ok = until(lambda: len(h.msgs()) == 2 and len(a.msgs()) == 1 and len(b.msgs()) == 4)
    check("everything arrives", ok, (h.msgs(), a.msgs(), b.msgs()))
    check("to the host", sorted(map(str, h.msgs())) == sorted(map(str, [(me, {"all": "é😀"}), (you, "psst")])),
          h.msgs())
    check("to one", (0, "only you") in b.msgs() and (me, "you") in b.msgs() and a.msgs() == [(0, [1, 2.5, None])],
          b.msgs())
    for i in range(300):
        a.room.send(i, to=0)
    check("in order", until(lambda: [m for w, m in h.msgs() if type(m) is int] == list(range(300))))
    big = "x" * 200000
    h.room.send(big)
    check("a big one", until(lambda: (0, big) in a.msgs() and (0, big) in b.msgs()))
    for bad in ("y" * 300000, {"nan": float("nan")}):
        try:
            h.room.send(bad)
            check("refused", False, str(bad)[:20])
        except ValueError:
            pass
    check("one clock", until(lambda: abs(a.room.now() - h.room.now()) < 0.05), (a.room.now(), h.room.now()))
    b.room.close()
    check("leaving is told", until(lambda: h.saw("left", you) and len(a.room.people) == 2), a.room.people)
    h.room.close()
    check("the host's end ends it", until(lambda: a.saw("closed")) and "closed" in a.room.why
          and a.room.state == "closed", a.room.why)
    a.room.send("into the air")
    check("closed by oneself says nothing", h.room.why == "")


def test_bytes():
    """Pictures and sound go as they are, to whoever's said they want them; the others hang up on it."""
    h, g1, g2 = rooms = table()
    for q in rooms:
        q.room.raw = True
    g1.room.send(b"\0to the host", to=0)
    g1.room.send(b"to all")
    g1.room.send(b"to the other", to=2)
    h.room.send(b"from the host", to=1)
    until(lambda: len(h.msgs()) == 2 and len(g2.msgs()) == 2 and len(g1.msgs()) == 1)
    check("bytes to the host", h.msgs() == [(1, b"\0to the host"), (1, b"to all")], h.msgs())
    check("and to each other", g2.msgs() == [(1, b"to all"), (1, b"to the other")], g2.msgs())
    check("and from the host", g1.msgs() == [(0, b"from the host")], g1.msgs())
    check("nothing's waiting", until(lambda: h.room.waiting(1) == 0 and g1.room.waiting() == 0))
    h.room.raw = False
    g2.room.send(b"unasked", to=0)
    check("where they aren't wanted, that's nonsense", until(lambda: h.room.people[2].away), h.room.people)
    done(rooms)


def test_doors():
    rooms = table(1, seats=2)
    h = rooms[0]
    full = Heard(net.join(G, "Cy", local(h.room)))
    other = Heard(net.join("chess/1", "Cy", local(h.room)))
    check("full", until(lambda: full.saw("closed")) and "full" in full.room.why, full.room.why)
    check("another game", until(lambda: other.saw("closed")) and "something else" in other.room.why, other.room.why)
    h.room.kick(1)
    check("kicked", until(lambda: rooms[1].saw("closed")) and "away" in rooms[1].room.why and h.saw("left", 1),
          rooms[1].room.why)
    h.room.lock()
    late = Heard(net.join(G, "Di", local(h.room)))
    check("locked", until(lambda: late.saw("closed")) and "started" in late.room.why, late.room.why)
    h.room.lock(False)
    d = Heard(net.join(G, "Di", local(h.room)))
    check("and open again", until(lambda: d.room.state == "open"))
    where = local(h.room)
    done(rooms)
    nobody = Heard(net.join(G, "Di", where))
    check("nobody there", until(lambda: nobody.saw("closed"), 8) and "Nobody" in nobody.room.why, nobody.room.why)
    odd = Heard(net.join(G, "Di", "not an address"))
    check("not an address", until(lambda: odd.saw("closed")) and "address" in odd.room.why, odd.room.why)


def test_dropped():
    """A connection that breaks is taken up again, with the same number."""
    rooms = table(2)
    h, a, b = rooms
    me = a.room.me
    a.room._wire.sock.shutdown(socket.SHUT_RDWR)
    check("away", until(lambda: h.saw("away", me) and a.saw("away")), h.all)
    check("back", until(lambda: h.saw("back", me) and a.saw("back"), 10) and a.room.me == me
          and not h.room.people[me].away, (h.all, a.all))
    a.room.send("here again")
    check("and talking", until(lambda: (me, "here again") in h.msgs()))
    old, net.GRACE = net.GRACE, 0.5
    try:
        b.room._stop = True                     # (as if its program had died)
        b.room._wire.sock.shutdown(socket.SHUT_RDWR)
        check("gone in the end", until(lambda: h.saw("left", b.room.me)), h.all)
    finally:
        net.GRACE = old
    done(rooms[:2])


def test_hostile():
    """Nonsense closes that connection and nothing else."""
    rooms = table(1)
    h, where = rooms[0], local(rooms[0].room)
    hello = {"speaks": net.SPEAKS, "game": G, "name": "x\n\x00" + "y" * 500}
    for name, junk in (("not a frame", b"GET / HTTP/1.1\r\n\r\n" * 4), ("too long", b"\xff" * 40),
                       ("not JSON", frame(b"{{{{")), ("not a dict", frame(b"[1]")), ("not text", frame(b"\xff\xfe")),
                       ("deep", frame(b"[" * 100000)), ("a number that isn't", frame(b'{"m":NaN}')),
                       ("another kind", frame(b"{}", 3))):
        s = raw(where)
        s.sendall(junk)
        check(f"hung up: {name}", shut(s))
        s.close()
    s = raw(where, hello)
    check("a name is cleaned", until(lambda: len(h.room.people) == 3)
          and h.room.people[2].name == "x " + "y" * 14, h.room.people)
    s.sendall(frame(b'{"m":1,"to":{"a":1},"k":[1]}') + frame(b'{"pong":"soon"}') + frame(b'{"pong":-1e99}')
              + frame(b'{"what":1}'))
    s.sendall(frame(b'{"m":"spam"}') * 3000)
    check("a flood is cut off", until(lambda: h.saw("away", 2)), h.all[-2:])
    check("the others play on", h.room.state == "open")
    rooms[1].room.send("fine")
    check("undisturbed", until(lambda: (1, "fine") in h.msgs()))
    s2 = raw(where, dict(hello, token="0" * 32))
    check("a made-up token is a new player", until(lambda: 3 in h.room.people))
    s.close()
    s2.close()
    done(rooms)


def test_newest_only():
    """With a key, what couldn't be sent yet is replaced by what's newer."""
    a, b = socket.socketpair()
    w, r = relay.Wire(a), relay.Wire(b)
    a.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
    for i in range(200):
        w.put(bytes([i]) * 3000, key="at")
        w.put(b"once" + bytes([i]) if i % 50 == 0 else b"", key=None if i % 50 == 0 else "e")
        w.pump()
    out = []
    for _ in range(300):
        w.pump()
        out += [p for _, _, p in r.take()]
    at = [p[0] for p in out if len(p) == 3000]
    check("the newest arrives", at[-1] == 199 and at == sorted(at) and len(at) < 199, at)
    once = [p for p in out if p[:4] == b"once"]
    check("the rest all does", once == [b"once" + bytes([i]) for i in (0, 50, 100, 150)], once)
    check("nothing waits", w.waiting == 0 and not w.wants_write, w.waiting)
    for q in (w, r):
        q.close()


def test_find():
    net.FIND = 20000 + os.getpid() % 20000      # (another copy of this test may be running)
    f = net.Finder(G)
    twin = net.host(G, "Ann", 2, port=0)
    h = net.host(G, "Ann", 3, port=0)
    both = until(lambda: len(f.look()) == 2)
    check("two of the same name are two", both, f.rooms)
    twin.close()
    until(lambda: len(f.look()) == 1)
    other = net.host("chess/1", "Zed", 3, port=0)
    check("found", until(lambda: [q.name for q in f.look()] == ["Ann"]), f.rooms)
    q = next(iter(f.rooms.values()))
    check("what's found", (q.people, q.seats, q.open) == (1, 3, True), (q.people, q.seats, q.open))
    g = net.join(G, "Ben", q.address)
    check("and joined", until(lambda: g.state == "open"), g.why)
    h.lock()
    check("shown as started", until(lambda: [q.open for q in f.look()] == [False]), f.rooms)
    for r in (g, h, other):
        r.close()
    check("gone from the list", until(lambda: not f.look()))
    f.close()


class Served:
    """A relay on a thread."""

    def __init__(self, **kw):
        self.relay, self.halt = relay.Relay(0, host="127.0.0.1", **kw), False
        self.at = f"127.0.0.1:{self.relay.port}"
        self.thread = threading.Thread(target=relay.serve, args=(self.relay, lambda: self.halt), daemon=True)
        self.thread.start()

    def stop(self):
        self.halt = True
        self.thread.join(3)


def test_relay():
    s = Served(password="tea")
    h = Heard(net.host(G, "Ann", 3, relay=s.at, password="tea", port=0, find=False))
    check("a code", until(lambda: h.room.state == "open") and len(h.room.code) == 6, (h.room, h.room.why))
    a, b = (Heard(net.join(G, n, h.room.code.lower(), relay=s.at, password="tea")) for n in ("Ben", "Cy"))
    check("both in", until(lambda: len(h.room.people) == 3 and len(a.room.people) == len(b.room.people) == 3),
          (a.room, b.room, a.room.why))
    near = Heard(net.join(G, "Di", local(h.room)))
    check("the same room is on the Wi-Fi, and full", until(lambda: near.saw("closed")) and "full" in near.room.why)
    a.room.send("hello", to=None)
    h.room.send("one", to=b.room.me)
    check("words get through", until(lambda: h.msgs() == [(a.room.me, "hello")] and len(b.msgs()) == 2
                                     and a.msgs() == []), (h.msgs(), b.msgs(), a.msgs()))
    big = "z" * 200000
    h.room.send(big)
    check("big ones too", until(lambda: (0, big) in a.msgs() and (0, big) in b.msgs()))
    me = a.room.me
    a.room._wire.sock.shutdown(socket.SHUT_RDWR)
    check("back after a break", until(lambda: h.saw("back", me), 10), h.all[-3:])
    h.room.kick(b.room.me)
    check("kicked through it", until(lambda: b.saw("closed")) and "sent you away" in b.room.why, b.room.why)
    wrong = Heard(net.join(G, "Ed", h.room.code, relay=s.at, password="coffee"))
    check("wrong password", until(lambda: wrong.saw("closed")) and "password" in wrong.room.why, wrong.room.why)
    lost = Heard(net.join(G, "Ed", "ZZZZZZ", relay=s.at, password="tea"))
    check("wrong code", until(lambda: lost.saw("closed")) and "no room" in lost.room.why, lost.room.why)
    h.room.close()
    check("closed for all", until(lambda: a.saw("closed")) and "closed the room" in a.room.why, a.room.why)
    check("the relay forgets it", until(lambda: not s.relay.rooms and not s.relay.clients), s.relay.clients)
    for i in range(12):
        w = Heard(net.join(G, "Ed", "ZZZZZZ", relay=s.at, password="tea"))
        until(lambda: w.saw("closed"))
    check("no guessing codes", "Too many" in w.room.why, w.room.why)
    s.stop()
    h = Heard(net.host(G, "Ann", 3, relay=s.at, password="tea", port=0, find=False))
    check("no relay there", until(lambda: h.saw("closed"), 8) and "Nobody" in h.room.why, h.room.why)


def test_relay_hostile():
    s = Served(rate=20000)
    for name, junk in (("junk", b"\xff" * 64), ("no room yet", frame(b"{}")), ("not JSON", frame(b"no", relay.ASK)),
                       ("what?", frame(b'{"do":"dance"}', relay.ASK))):
        c = raw(s.at)
        c.sendall(junk)
        check(f"the relay hangs up: {name}", shut(c))
        c.close()
    h = Heard(net.host(G, "Ann", 3, relay=s.at, password="", port=0, find=False))
    until(lambda: h.room.state == "open")
    c = raw(s.at)
    c.sendall(frame(json.dumps({"do": "join", "code": h.room.code}).encode(), relay.ASK))
    try:
        for _ in range(40):
            c.sendall(frame(b"x" * 100000))
        cut = shut(c)
    except OSError:
        cut = True
    check("a flood ends that one", cut)
    check("and not the room", h.room.state == "open" and len(s.relay.rooms) == 1)
    c.close()
    h.room.close()
    s.stop()


def test_relay_tls():
    cert, key = os.path.join(WORK, "cert.pem"), os.path.join(WORK, "key.pem")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", cert, "-days",
                    "2", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"], check=True,
                   capture_output=True)
    s = Served(cert=cert, key=key)
    at = f"tls://localhost:{s.relay.port}"
    h = Heard(net.host(G, "Ann", 2, relay=at, password="", port=0, find=False))
    check("a stranger's certificate is refused", until(lambda: h.saw("closed")) and "trusted" in h.room.why, h.room.why)
    os.environ["SSL_CERT_FILE"] = cert
    try:
        h = Heard(net.host(G, "Ann", 2, relay=at, password="", port=0, find=False))
        check("encrypted", until(lambda: h.room.state == "open"), h.room.why)
        a = Heard(net.join(G, "Ben", h.room.code, relay=at, password=""))
        check("in, encrypted", until(lambda: a.room.state == "open"), a.room.why)
        big = "s" * 200000
        h.room.send(big)
        a.room.send(big)
        check("both ways", until(lambda: h.msgs() == [(1, big)] and a.msgs() == [(0, big)]))
        a.room.close()
        h.room.close()
    finally:
        del os.environ["SSL_CERT_FILE"]
        s.stop()


def test_words():
    check("clean", [net.clean(q) for q in ("  a \n b\t", "", "\x00\u202e", "é" * 40)]
          == ["a b", "Player", "Player", "é" * 16])
    check("addresses", net._split("a.b", 5) == ("a.b", 5, False)
          and net._split(" tls://a.b:77/ ", 5) == ("a.b", 77, True)
          and net._split("1.2.3.4:99999", 5)[1] == 5)
    s = net.settings()
    s.update(name="Zoë", relay="r.example")
    net.save_settings()
    net._settings.clear()
    check("settings are kept", net.settings()["name"] == "Zoë" and net.settings()["relay"] == "r.example")
    with open(net._path(), "w") as f:
        f.write('{"name": 3, "relay": ["x"]}')
    net._settings.clear()
    check("a spoilt file does no harm", net.settings()["name"] == "Player" and net.settings()["relay"] == "")


def test_program():
    """relay.py runs by itself, away from everything else, and stops when asked."""
    alone = os.path.join(WORK, "relay.py")
    shutil.copy(relay.__file__, alone)
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    p = subprocess.Popen([sys.executable, "-u", alone, "--port", "0", "--host", "127.0.0.1", "--password", "q"],
                         stdout=subprocess.PIPE, text=True, env=env, cwd=WORK)
    try:
        line = p.stdout.readline()
        check("it says where", line.startswith("relay on port "), line)
        h = net.host(G, "Ann", 2, relay="127.0.0.1:" + line.split()[3], password="q", port=0, find=False)
        check("it works", until(lambda: h.state == "open") and h.code, h.why)
        h.close()
    finally:
        p.terminate()
        p.wait(5)
        p.stdout.close()


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    if len(sys.argv) > 1:
        tests = [t for t in tests if t.__name__ in sys.argv[1:]]
    for t in tests:
        try:
            t0 = time.monotonic()
            t()
            print("ok", t.__name__, f"{time.monotonic() - t0:.1f}s")
        except Exception:
            failures.append(t.__name__)
            traceback.print_exc()
    shutil.rmtree(WORK, ignore_errors=True)
    if failures:
        print(f"{len(failures)} failure(s)")
        sys.exit(1)
    print("all net tests passed")


if __name__ == "__main__":
    main()
