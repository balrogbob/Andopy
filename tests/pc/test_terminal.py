"""A program's terminal (andopy_gui.terminal), and the windows of one we've started (programs.windows_of):
python tests/pc/test_terminal.py  (the windows need X11 or Windows)."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "app", "src", "main", "python", "andopy_gui"))
import programs  # noqa: E402  (these two by themselves: the rest of andopy_gui isn't needed for them)
import terminal  # noqa: E402

failures = []
ASKS = """
import os, sys
print("a terminal", sys.stdin.isatty(), sys.stdout.isatty())
name = input("Name? ")
print("Hello, " + name + "!")
print("\\x1b[31mred\\x1b[0m \\x1b[4;30Hthere")
n = os.get_terminal_size().columns if sys.stdout.isatty() else 0
print("\\nwide", n)
try:
    while True:
        input()
except KeyboardInterrupt:
    print("stopped by hand")
    sys.exit(3)
"""


def check(name, cond, detail=""):
    print("ok  " if cond else "FAIL", name, "" if cond else detail, flush=True)
    if not cond:
        failures.append(name)


def until(c, when, most=15.0):
    end = time.time() + most
    while time.time() < end:
        c.step()
        if when():
            return True
        time.sleep(0.02)
    return False


def screen():
    s = terminal.Screen(20, 4)

    def lines():
        return (s.text() + "\n" * 4).split("\n")
    s.feed("one\r\ntwo\rT\r\n\x1b[1;32mgreen\x1b[0m")
    check("lines, and back to a line's beginning", s.text().split("\n")[:3] == ["one", "Two", "green"], s.text())
    s.feed("\r\n4\r\n5")
    check("it scrolls", lines()[:5] == ["one", "Two", "green", "4", "5"], s.text())
    s.feed("\x1b[2J\x1b[H\x1b]0;A title\x07x\x1b[3Cy")
    check("cleared, a title, along", (lines()[1], s.title) == ("x   y", "A title"), (s.text(), s.title))
    for part in ("\x1b[", "2;", "2Hz"):                  # (in pieces, as it may come)
        s.feed(part)
    check("said in pieces", lines()[2] == " z", s.text())


def main():
    screen()
    if sys.platform == "win32":                          # (as it is for what some programs start)
        import ctypes
        ctypes.windll.kernel32.SetConsoleCtrlHandler(None, True)
    c = terminal.start([sys.executable, "-c", ASKS], 60, 12)
    print("     ", c.way)
    said = c.screen.text
    check("it asks", until(c, lambda: "Name?" in said()), said())
    check("a real terminal, unless there's none", ("a terminal True True" in said()) == (c.way != "pipe"), said())
    c.type("Bob")
    c.press("enter")
    check("it's answered", until(c, lambda: "Hello, Bob!" in said()), said())
    check("so many letters to a line", until(c, lambda: "wide 60" in said()) or c.way == "pipe", said())
    if c.way != "pipe":
        c.press("c", ctrl=True)
        check("Ctrl+C", until(c, lambda: "stopped by hand" in said()), said())
        check("and it's over", until(c, lambda: c.over is not None) and c.over == 3, c.over)
    c.close()
    if programs.can():
        print("     (no windows:", programs.can() + ")")
    else:
        before = programs.there()
        c = terminal.start([sys.executable, os.path.join(HERE, "other.py"), "Mine"])
        mine = []

        def shown():
            mine[:] = [w for w in programs.windows_of(c.pid, before) if w.title == "Mine"]
            return mine
        check("the window it has", until(c, shown), (programs.windows(), c.screen.text(), c.over))
        check("and nobody else's", not [w for w in programs.windows_of(os.getpid() + 1_000_000, programs.there())])
        c.close()
        check("it goes with it", until(c, lambda: not shown()), mine)
    print("terminals:", "all passed" if not failures else f"FAILED: {', '.join(failures)}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
