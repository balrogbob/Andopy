"""Other programs' windows (andopy_gui.programs): seen, behind something and before it, and played. On Linux with X11
and on Windows: python tests/pc/test_programs.py  (it needs numpy and glfw, and no more)."""
import faulthandler
import math
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "app", "src", "main", "python", "andopy_gui"))
import programs  # noqa: E402  (by itself: the rest of andopy_gui isn't needed for it)

faulthandler.enable()            # (it's Windows' own code, called by hand: a crash there says nothing by itself)
failures = []


def check(name, cond, detail=""):
    print("ok  " if cond else "FAIL", name, "" if cond else detail, flush=True)
    if not cond:
        failures.append(name)


def until(when, most=10.0):
    end = time.time() + most
    while not when() and time.time() < end:
        time.sleep(0.02)
    return when()


def start(title):
    return subprocess.Popen([sys.executable, os.path.join(HERE, "other.py"), title], stdout=subprocess.PIPE, text=True)


def main():
    check("this computer can", programs.can() == "", programs.can())
    one = start("Four colours")
    one.stdout.readline()
    until(lambda: any(w.title == "Four colours" for w in programs.windows()))
    found = [w for w in programs.windows() if w.title == "Four colours"]
    check("it's in the list, once", len(found) == 1, programs.windows())
    print("    ", found)
    c, got = programs.Capture(found[0].id), []

    def new():
        a = c.take()
        if a is not None:
            got.append(a.copy())
        return len(got) > 3
    check("pictures of it", until(new), (len(got), c.state, c.why))
    print("    the way it's done:", "the older one " + c.why if c.why else "the first", "at", c.count)
    a = got[-1]
    check("what's inside its frame, and no more", a.shape == (360, 640, 4), a.shape)

    def colours(a):
        return [tuple(int(v > 127) for v in a[int(a.shape[0] * y), int(a.shape[1] * x), 2::-1])
                for y, x in ((0.25, 0.25), (0.25, 0.75), (0.75, 0.25), (0.75, 0.75))]
    want = [(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0)]
    check("its colours, the right way up", colours(a) == want, colours(a))
    corner = [tuple(int(v > 127) for v in a[y, x, 2::-1]) for y, x in ((2, 2), (2, -3), (-3, 2), (-3, -3))]
    check("to its corners", corner == want, corner)

    # played: only while it's in front
    p, two = programs.Player(found[0].id), start("Another")
    two.stdout.readline()
    other = programs.Player(next(w for w in programs.windows() if w.title == "Another").id)
    other.focus()
    check("another's in front", until(lambda: other.front and not p.front), (other.front, p.front))
    p.keys({"q"})
    check("nothing's sent to it", p.held == set())
    got.clear()
    check("it's still seen", until(new) and colours(got[-1]) == want)
    p.focus()
    check("it comes to the front", until(lambda: p.front))
    time.sleep(0.3)
    for held in ({"up", "z"}, {"z"}, set()):
        p.keys(held)
        time.sleep(0.1)
    p.point(0.75, 0.25)
    time.sleep(0.1)
    for n in (0, 1):
        p.button(n, True)
        time.sleep(0.1)
        p.button(n, False)
    p.keys({"space"})
    p.release()
    time.sleep(0.5)
    one.terminate()
    check("it's noticed when it closes", until(lambda: c.state == "closed"), c.state)
    c.stop()
    two.terminate()
    told = one.stdout.read().split("\n")
    keys = [q for q in told if q.startswith(("down", "up"))]
    check("the keys it was told", set(keys[:2]) == {"down 265", "down 90"} and keys[2:4] == ["up 265", "up 90"] and
          keys[4:] == ["down 32", "up 32"], told)
    clicks = [q.split() for q in told if q.startswith("press")]
    check("and the clicks, where they were pointed at", [q[1] for q in clicks] == ["0", "1"] and
          all(math.dist((int(q[2]), int(q[3])), (479, 89)) < 4 for q in clicks), told)

    # windows that come and go, each with somebody watching
    well = 0
    for n in range(6):
        title = f"Number {n}"
        one = start(title)
        one.stdout.readline()
        until(lambda: any(w.title == title for w in programs.windows()))
        c = programs.Capture(next(w for w in programs.windows() if w.title == title).id)
        seen = until(lambda: c.count > 0)
        one.terminate()
        well += seen and until(lambda: c.state == "closed")
        if n % 2:
            c.stop()
    check("and many of them, one after another", well == 6, well)


main()
print("FAILED: " + ", ".join(failures) if failures else "other programs' windows: all passed")
sys.exit(bool(failures))
