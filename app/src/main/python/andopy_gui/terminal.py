"""A terminal: what a console program prints, as it should look, and the keys that it's sent.

    child = terminal.start([sys.executable, "guess.py"])      # it thinks that it's in a terminal, where that can be had
    child.step()                                              # each frame: whether anything's new on child.screen
    child.type("42\\n"), child.press("up"), child.press("c", ctrl=True)
    child.over                                                # None while it runs, then what it ended with
    terminal.draw(imgui.get_window_draw_list(), child.screen, (x, y), size)   # in an ImGui frame: letters size high
    child.close()

Screen takes text by itself, too: screen.feed("\\x1b[31mred"), screen.rows(). It knows colours, moving about, wiping,
scrolling and the other page that full-screen programs use; what it doesn't know, it leaves out.

On Linux and macOS a program gets a real terminal of its own (a pty), and on Windows 10 (1809) or later a console of
its own (ConPTY). Where neither can be had it's pipes: print() and input() work as ever then.
"""
import codecs
import collections
import os
import re
import signal
import subprocess
import sys
import threading
import unicodedata

__all__ = ["Child", "Screen", "draw", "font", "start"]

COLS, ROWS, BACK = 80, 25, 2000                          # and how many lines that have gone by are kept
PLAIN = (None, None, 0)                                  # colour, colour behind, BOLD | DIM | UNDER | INVERSE
BOLD, DIM, UNDER, INVERSE = 1, 2, 4, 8
SIXTEEN = ((0x2A, 0x2A, 0x30), (0xE0, 0x5A, 0x50), (0x72, 0xBE, 0x5E), (0xD8, 0xB2, 0x50), (0x5C, 0x92, 0xE8),
           (0xC0, 0x78, 0xD8), (0x54, 0xBC, 0xC4), (0xCC, 0xCC, 0xD0), (0x78, 0x78, 0x82), (0xFF, 0x80, 0x74),
           (0x98, 0xE4, 0x82), (0xFA, 0xD8, 0x74), (0x84, 0xB4, 0xFF), (0xE2, 0x9C, 0xF6), (0x7C, 0xE2, 0xEA),
           (0xFF, 0xFF, 0xFF))
INK, PAPER = (0xDC, 0xDC, 0xE0), (0x12, 0x13, 0x18)
KEYS = {"enter": "\r", "backspace": "\x7f", "tab": "\t", "escape": "\x1b", "delete": "\x1b[3~", "insert": "\x1b[2~",
        "pageup": "\x1b[5~", "pagedown": "\x1b[6~", "f1": "\x1bOP", "f2": "\x1bOQ", "f3": "\x1bOR", "f4": "\x1bOS",
        "f5": "\x1b[15~", "f6": "\x1b[17~", "f7": "\x1b[18~", "f8": "\x1b[19~", "f9": "\x1b[20~", "f10": "\x1b[21~"}
MOVES = {"up": "A", "down": "B", "right": "C", "left": "D", "home": "H", "end": "F"}
LINES = dict(zip("jklmnqtuvwxa`f~", "┘┐┌└┼─├┤┴┬│▒◆°·"))          # the letters that stand for lines, after ESC ( 0
_PLAIN = re.compile("[ -~]+")
_CSI = re.compile(r"\x1b\[([0-?]*)([ -/]*)([@-~])")
_LONG = re.compile(r"\x1b[\]PX^_].*?(?:\x07|\x1b\\)", re.S)        # titles and the like
_PART = re.compile(r"\x1b(?:\[[0-?]*[ -/]*|[ ()*+#%]|[\]PX^_][^\x07]*)?\Z", re.S)     # one that isn't all there yet


def _wide(c):
    """How many cells a character takes: 0 for an accent that goes on the one before."""
    if c < "\u0300":
        return 1
    return 0 if unicodedata.combining(c) or c in "\u200b\u200d\ufe0f" else \
        2 if unicodedata.east_asian_width(c) in "WF" else 1


def colour(n):
    """One of the 256: (r, g, b), 0 to 255."""
    if n < 16:
        return SIXTEEN[n]
    if n < 232:
        return tuple(0 if v == 0 else 55 + 40 * v for v in ((n - 16) // 36, (n - 16) // 6 % 6, (n - 16) % 6))
    return (8 + 10 * (n - 232), ) * 3


class Screen:
    """lines: rows of [character, look] cells (a wide one is followed by an empty one); x, y: the cursor; back: the
    lines that have gone off the top; answers: what the terminal itself has to say to the program."""

    def __init__(self, cols=COLS, rows=ROWS):
        self.cols, self.high, self.back = cols, rows, collections.deque(maxlen=BACK)
        self.answers, self.title, self.changed = "", "", 0
        self._rest = ""
        self.reset()

    def reset(self):
        self.lines = [self._blank() for _ in range(self.high)]
        self.x = self.y = 0
        self.look, self.cursor, self.arrows = PLAIN, True, "["    # (arrows: how a program wants those sent)
        self._drawn = False
        self.top, self.low, self._wrap, self._kept, self._other = 0, self.high - 1, False, (0, 0, PLAIN), None
        self.changed += 1

    def _blank(self, look=PLAIN):
        behind = (None, look[1], 0)
        return [[" ", behind] for _ in range(self.cols)]

    def rows(self):
        """What's on it, as text."""
        return ["".join(c for c, _ in r).rstrip() for r in self.lines]

    def text(self):
        """All that's been said, as far as it's kept."""
        return "\n".join(["".join(c for c, _ in r).rstrip() for r in self.back] + self.rows()).rstrip()

    def resize(self, cols, rows):
        for r in self.lines:
            del r[cols:]
            r.extend([" ", PLAIN] for _ in range(cols - len(r)))
        while len(self.lines) > rows:
            if self.y < rows and not any(c != " " for c, _ in self.lines[-1]):
                self.lines.pop()
            else:
                self.back.append(self.lines.pop(0))
                self.y -= 1
        self.cols, self.high = cols, rows
        self.lines += [self._blank() for _ in range(rows - len(self.lines))]
        self.x, self.y = min(self.x, cols - 1), max(0, min(self.y, rows - 1))
        self.top, self.low, self._other = 0, rows - 1, None
        self.changed += 1

    # ------------------------------------------------------------------ what's printed
    def feed(self, text):
        text, self._rest, i = self._rest + text, "", 0
        self.changed += 1
        while i < len(text):
            c = text[i]
            if c == "\x1b":
                m = _LONG.match(text, i)
                if m:
                    if text[i + 1] == "]" and text[i + 2:i + 4] in ("0;", "2;"):
                        self.title = re.sub(r"[\x00-\x1f\x7f]", "", text[i + 4:m.end()])[:80].rstrip("\\")
                    i = m.end()
                    continue
                m = _PART.match(text, i)
                if m and len(text) - i < 4096:           # (the rest of it is to come)
                    self._rest = text[i:]
                    return
                m = _CSI.match(text, i)
                if m:
                    self._csi(m[1], m[2], m[3])
                    i = m.end()
                    continue
                if text[i + 1] in " ()*+#%":             # (another alphabet: one more letter says which)
                    if text[i + 1] == "(":
                        self._drawn = text[i + 2] == "0"
                    i += 3
                else:
                    self._esc(text[i + 1])
                    i += 2
                continue
            if " " <= c <= "~" and not self._drawn:
                m = _PLAIN.match(text, i)
                self._run(m[0])
                i = m.end()
                continue
            i += 1
            if c in "\x0e\x0f":
                self._drawn = c == "\x0e"
            elif c >= " " and c != "\x7f":
                self._put(LINES.get(c, c) if self._drawn else c)
            elif c in "\n\v\f":
                self._down()
            elif c == "\r":
                self.x, self._wrap = 0, False
            elif c == "\b":
                self.x, self._wrap = max(0, self.x - 1), False
            elif c == "\t":
                self.x = min(self.cols - 1, (self.x // 8 + 1) * 8)

    def _run(self, text):
        """Letters that all take one cell."""
        i = 0
        while i < len(text):
            if self._wrap:
                self.x = 0
                self._down()
            part = text[i:i + self.cols - self.x]
            look = self.look
            self.lines[self.y][self.x:self.x + len(part)] = [[c, look] for c in part]
            i += len(part)
            self.x += len(part)
            if self.x >= self.cols:
                self.x, self._wrap = self.cols - 1, True

    def _put(self, c):
        w = _wide(c)
        if w == 0:
            if self.x:
                cell = self.lines[self.y][self.x if self._wrap else self.x - 1]
                if len(cell[0]) < 5:
                    cell[0] += c
            return
        if self._wrap or self.x + w > self.cols:
            self.x = 0
            self._down()
        row = self.lines[self.y]
        row[self.x] = [c, self.look]
        if w == 2:
            row[self.x + 1] = ["", self.look]
        if self.x + w >= self.cols:
            self._wrap = True
            self.x = self.cols - 1
        else:
            self.x += w

    def _down(self):
        if self.y == self.low:
            self._scroll(1)
        elif self.y < self.high - 1:
            self.y += 1
        self._wrap = False

    def _scroll(self, n, top=None):
        """n lines go off the top (or come in at it, below 0)."""
        a, b = self.top if top is None else top, self.low
        for _ in range(min(abs(n), b - a + 1)):
            if n > 0:
                gone = self.lines.pop(a)
                if a == 0 and self._other is None and top is None:
                    self.back.append(gone)
                self.lines.insert(b, self._blank(self.look))
            else:
                self.lines.pop(b)
                self.lines.insert(a, self._blank(self.look))

    def _esc(self, c):
        if c == "7":
            self._kept = self.x, self.y, self.look
        elif c == "8":
            self.x, self.y, self.look = self._kept
        elif c == "D":
            self._down()
        elif c == "E":
            self.x = 0
            self._down()
        elif c == "M":
            if self.y == self.top:
                self._scroll(-1)
            else:
                self.y = max(0, self.y - 1)
        elif c == "c":
            self.reset()

    def _csi(self, said, between, c):
        mark, n = said[:1] if said[:1] in "<=>?" and said else "", [int(q) if q.isdigit() else 0 for q in
                                                                  re.split("[;:]", said.lstrip("<=>?"))]
        n = [min(q, 9999) for q in n]
        k = max(1, n[0])
        if between:
            return
        if c == "m" and not mark:
            return self._sgr(n)
        if mark == "?" and c in "hl":
            for q in n:
                self._mode(q, c == "h")
            return
        if mark:
            return
        self._wrap = False
        if c == "A":
            self.y = max(self.top if self.y >= self.top else 0, self.y - k)
        elif c in "Be":
            self.y = min(self.low if self.y <= self.low else self.high - 1, self.y + k)
        elif c in "Ca":
            self.x = min(self.cols - 1, self.x + k)
        elif c == "D":
            self.x = max(0, self.x - k)
        elif c in "EF":
            self.x, self.y = 0, max(0, min(self.high - 1, self.y + (k if c == "E" else -k)))
        elif c in "G`":
            self.x = min(self.cols, k) - 1
        elif c == "d":
            self.y = min(self.high, k) - 1
        elif c in "Hf":
            self.y, self.x = min(self.high, k) - 1, min(self.cols, max(1, n[1] if len(n) > 1 else 1)) - 1
        elif c == "J":
            if n[0] in (0, 1):
                self._csi(str(n[0]), "", "K")
            for y in range(self.y + 1, self.high) if n[0] == 0 else range(self.y) if n[0] == 1 else range(self.high):
                self.lines[y] = self._blank(self.look)
            if n[0] == 3:
                self.back.clear()
        elif c == "K":
            a, b = ((self.x, self.cols), (0, self.x + 1), (0, self.cols))[min(n[0], 2)]
            self.lines[self.y][a:b] = self._blank(self.look)[a:b]
        elif c in "LM" and self.top <= self.y <= self.low:
            self._scroll(k if c == "M" else -k, self.y)
        elif c in "@PX":
            row, k = self.lines[self.y], min(k, self.cols - self.x)
            if c == "P":
                del row[self.x:self.x + k]
                row += self._blank(self.look)[:k]
            elif c == "@":
                row[self.x:self.x] = self._blank(self.look)[:k]
                del row[self.cols:]
            else:
                row[self.x:self.x + k] = self._blank(self.look)[:k]
        elif c in "ST":
            self._scroll(k if c == "S" else -k)
        elif c == "r":
            a, b = k - 1, min(self.high, n[1] if len(n) > 1 and n[1] else self.high) - 1
            if a < b:
                self.top, self.low, self.x, self.y = a, b, 0, 0
        elif c == "s":
            self._kept = self.x, self.y, self.look
        elif c == "u":
            self.x, self.y, self.look = self._kept
        elif c == "n" and n[0] == 6:
            self.answers += f"\x1b[{self.y + 1};{self.x + 1}R"
        elif c == "n" and n[0] == 5:
            self.answers += "\x1b[0n"
        elif c == "c":
            self.answers += "\x1b[?6c"

    def _mode(self, q, on):
        if q == 25:
            self.cursor = on
        elif q == 1:
            self.arrows = "O" if on else "["
        elif q in (47, 1047, 1049) and on != (self._other is not None):       # a page of its own, and back
            if on:
                self._other = self.lines, self.x, self.y, self.look
                self.lines = [self._blank() for _ in range(self.high)]
            else:
                self.lines, self.x, self.y, self.look = self._other
                self._other = None
            self.top, self.low = 0, self.high - 1

    def _sgr(self, n):
        ink, paper, how = self.look
        i = 0
        while i < len(n):
            q = n[i]
            i += 1
            if q == 0:
                ink, paper, how = PLAIN
            elif q in (1, 2, 4, 7):
                how |= {1: BOLD, 2: DIM, 4: UNDER, 7: INVERSE}[q]
            elif q in (22, 24, 27):
                how &= ~{22: BOLD | DIM, 24: UNDER, 27: INVERSE}[q]
            elif q in (38, 48):
                c = None
                if n[i:i + 1] == [5] and len(n) > i + 1:
                    c, i = colour(min(255, n[i + 1])), i + 2
                elif n[i:i + 1] == [2] and len(n) > i + 3:
                    c, i = tuple(min(255, v) for v in n[i + 1:i + 4]), i + 4
                if c is not None:
                    ink, paper = (c, paper) if q == 38 else (ink, c)
            elif 30 <= q <= 37 or 90 <= q <= 97:
                ink = SIXTEEN[q - 30 if q < 40 else q - 82]
            elif 40 <= q <= 47 or 100 <= q <= 107:
                paper = SIXTEEN[q - 40 if q < 50 else q - 92]
            elif q == 39:
                ink = None
            elif q == 49:
                paper = None
        self.look = ink, paper, how

    # ------------------------------------------------------------------ what's typed
    def key(self, name, ctrl=False):
        """What a key sends: "enter", "up", "f5", or a letter with ctrl."""
        if ctrl and len(name) == 1:
            return chr(ord(name.upper()) & 31) if "@" <= name.upper() <= "_" else ""
        if name in MOVES:
            return "\x1b" + ("[1;5" if ctrl else self.arrows) + MOVES[name]
        return KEYS.get(name, "")


# ------------------------------------------------------------------ programs in it

class Child:
    """A program with its screen (see the module's doc). way: "pty", "conpty" or "pipe"."""

    def __init__(self, way, screen, read, write, stop, poll, resize=None):
        self.way, self.screen, self.over = way, screen, None
        self._write, self._stop, self._poll, self._resize = write, stop, poll, resize
        self._came, self._lock, self._decode = [], threading.Lock(), codecs.getincrementaldecoder("utf-8")("replace")
        self._line, self._dry = "", False
        self._thread = threading.Thread(target=self._read, args=(read, ), daemon=True)
        self._thread.start()

    def _read(self, read):
        while True:
            try:
                got = read()
            except (OSError, ValueError):
                break
            if not got:
                break
            with self._lock:
                self._came.append(got)
            while sum(map(len, self._came)) > 1_000_000 and self.over is None:         # (it can wait to be seen)
                threading.Event().wait(0.01)
        self._dry = True

    def step(self, most=60_000):
        """What it has printed is on the screen. Whether there was any."""
        with self._lock:
            got = b"".join(self._came)
            self._came = [got[most:]] if len(got) > most else []
        if got:
            text = self._decode.decode(got[:most])
            self.screen.feed(text.replace("\n", "\r\n") if self.way == "pipe" else text)
            if self.screen.answers:
                if self.way != "pipe":
                    self._send(self.screen.answers)
                self.screen.answers = ""
        if self.over is None and (self._dry or self.way != "pty") and not self._came:
            self.over = self._poll()
        return bool(got)

    def _send(self, text):
        try:
            self._write(text.encode("utf-8", "replace"))
        except (OSError, ValueError):                    # (it's gone)
            pass

    def type(self, text):
        """Text, as it's typed: "\\n" is Enter."""
        if self.over is not None:
            return
        if self.way != "pipe":
            return self._send(text.replace("\n", "\r"))
        for c in text:                                   # (there's no terminal to do this for it)
            if c == "\n":
                self.screen.feed("\r\n")
                self._send(self._line + "\n")
                self._line = ""
            elif c >= " ":
                self._line += c
                self.screen.feed(c)

    def press(self, name, ctrl=False):
        """A key that isn't text: "enter", "backspace", "up"..., or a letter with ctrl."""
        if self.over is not None:
            return
        if self.way != "pipe":
            return self._send(self.screen.key(name, ctrl))
        if name == "enter":
            self.type("\n")
        elif name == "backspace" and self._line:
            self.screen.feed("\b \b" * _wide(self._line[-1]))
            self._line = self._line[:-1]
        elif ctrl and name.lower() == "c":
            self._stop(False)

    def resize(self, cols, rows):
        if (cols, rows) != (self.screen.cols, self.screen.high):
            self.screen.resize(cols, rows)
            if self._resize is not None:
                self._resize(cols, rows)

    def close(self):
        """Stops it, if it hasn't by itself."""
        if self._poll() is None:
            self._stop(True)
        self.over = self.over if self.over is not None else self._poll()


def start(args, cols=COLS, rows=ROWS, env=None, cwd=None):
    """Starts a program (a list, as subprocess has it) with a terminal of its own. OSError: it can't be."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "COLUMNS": str(cols),
           "LINES": str(rows), "TERM": "xterm-256color", "COLORTERM": "truecolor", **(env or {})}
    screen = Screen(cols, rows)
    for how in (_conpty, ) if sys.platform == "win32" else (_pty, ):
        try:
            return how(args, screen, env, cwd)
        except (ImportError, AttributeError, OSError) as e:
            if isinstance(e, FileNotFoundError):
                raise
    return _pipe(args, screen, env, cwd)


def _pipe(args, screen, env, cwd):
    env = {k: v for k, v in env.items() if k not in ("TERM", "COLORTERM")}
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                         cwd=cwd, bufsize=0, **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))

    def stop(hard):
        p.kill() if hard else p.terminate()
        if hard:
            p.wait(5)
    child = Child("pipe", screen, lambda: p.stdout.read(65536), p.stdin.write, stop, p.poll)
    child.pid = p.pid
    return child


def _pty(args, screen, env, cwd):
    import fcntl
    import pty
    import struct
    import termios
    ours, theirs = pty.openpty()

    def size(cols, rows):
        fcntl.ioctl(ours, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    size(screen.cols, screen.high)
    env = {k: v for k, v in env.items() if k not in ("COLUMNS", "LINES")}     # (it can ask, and that may change)
    try:
        # a session of its own, with that as its terminal: Ctrl+C goes to it, and to nobody else
        p = subprocess.Popen([sys.executable, "-c", _LEAD, *args], stdin=theirs, stdout=theirs, stderr=theirs, env=env,
                             cwd=cwd, start_new_session=True, close_fds=True)
    except OSError:
        os.close(ours)
        raise
    finally:
        os.close(theirs)

    def stop(hard):
        for s in (signal.SIGHUP, signal.SIGKILL):
            try:
                os.killpg(p.pid, s)
            except (OSError, ProcessLookupError):
                pass
            try:
                p.wait(1.0)
                break
            except subprocess.TimeoutExpired:
                pass

    def write(data):
        while data:
            data = data[os.write(ours, data[:1024]):]
    child = Child("pty", screen, lambda: os.read(ours, 65536), write, stop, p.poll, size)
    child._ours = ours
    child.pid = p.pid
    return child


_LEAD = """import fcntl, os, sys, termios
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
os.execvpe(sys.argv[1], sys.argv[1:], os.environ)"""


def _conpty(args, screen, env, cwd):
    """Windows' own: a console that's nowhere to be seen, and says what's on it."""
    import ctypes
    import msvcrt
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    if not hasattr(k, "CreatePseudoConsole"):
        raise OSError("this Windows has none")

    class Security(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("what", w.LPVOID), ("inherit", w.BOOL)]

    class Startup(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("r1", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR)] + \
            [(n, w.DWORD) for n in ("x", "y", "xs", "ys", "xc", "yc", "fill", "flags")] + \
            [("show", w.WORD), ("cb2", w.WORD), ("r2", w.LPVOID), ("i", w.HANDLE), ("o", w.HANDLE), ("e", w.HANDLE),
             ("some", w.LPVOID)]

    class Process(ctypes.Structure):
        _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]

    class Coord(ctypes.Structure):
        _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short)]
    k.CreatePseudoConsole.argtypes = [Coord, w.HANDLE, w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    k.CreatePseudoConsole.restype = k.ResizePseudoConsole.restype = ctypes.c_long
    k.ResizePseudoConsole.argtypes = [w.HANDLE, Coord]
    k.ClosePseudoConsole.argtypes = [w.HANDLE]
    k.ClosePseudoConsole.restype = None
    k.CreatePipe.argtypes = [ctypes.POINTER(w.HANDLE), ctypes.POINTER(w.HANDLE), w.LPVOID, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]
    k.InitializeProcThreadAttributeList.argtypes = [w.LPVOID, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    k.UpdateProcThreadAttribute.argtypes = [w.LPVOID, w.DWORD, ctypes.c_size_t, w.HANDLE, ctypes.c_size_t, w.LPVOID,
                                            w.LPVOID]
    k.DeleteProcThreadAttributeList.argtypes = [w.LPVOID]
    k.DeleteProcThreadAttributeList.restype = None
    k.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, w.LPVOID, w.LPVOID, w.BOOL, w.DWORD, w.LPVOID, w.LPCWSTR,
                                 w.LPVOID, w.LPVOID]
    k.SetConsoleCtrlHandler.argtypes = [w.LPVOID, w.BOOL]
    k.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    k.TerminateProcess.argtypes = [w.HANDLE, ctypes.c_uint]
    k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k.GetStdHandle.argtypes, k.GetStdHandle.restype, k.GetFileType.argtypes = [w.DWORD], w.HANDLE, [w.HANDLE]

    def ok(yes):
        if not yes:
            raise ctypes.WinError(ctypes.get_last_error())
    theirs_in, ours_in, ours_out, theirs_out, con = (w.HANDLE() for _ in range(5))
    ok(k.CreatePipe(theirs_in, ours_in, None, 0))
    ok(k.CreatePipe(ours_out, theirs_out, None, 0))
    made = k.CreatePseudoConsole(Coord(screen.cols, screen.high), theirs_in, theirs_out, 0, con)
    for h in (theirs_in, theirs_out):
        k.CloseHandle(h)
    if made < 0:
        for h in (ours_in, ours_out):
            k.CloseHandle(h)
        raise OSError(f"no console to be had ({made & 0xFFFFFFFF:#x})")
    size = ctypes.c_size_t()
    k.InitializeProcThreadAttributeList(None, 1, 0, size)
    room = ctypes.create_string_buffer(size.value)
    info, p = Startup(), Process()
    info.cb, info.some = ctypes.sizeof(Startup), ctypes.cast(room, w.LPVOID)
    if any(k.GetFileType(k.GetStdHandle(w.DWORD(-n & 0xFFFFFFFF))) in (1, 3) for n in (10, 11, 12)):
        info.flags = 0x100                               # (ours is a file or a pipe, which it would write to, too:
        #                                                   it's given nothing, and so has the console)
    try:
        ok(k.InitializeProcThreadAttributeList(room, 1, 0, size))
        ok(k.UpdateProcThreadAttribute(room, 0, 0x00020016, con, ctypes.sizeof(w.HANDLE), None, None))
        block = ctypes.create_unicode_buffer("".join(f"{a}={b}\0" for a, b in sorted(env.items())) + "\0")
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(args))
        k.SetConsoleCtrlHandler(None, False)             # (whoever started us may have had us ignore Ctrl+C: what we
        #                                                   start would, too, and couldn't be stopped with it)
        ok(k.CreateProcessW(None, line, None, None, False, 0x00080000 | 0x00000400, block, cwd, ctypes.byref(info),
                            ctypes.byref(p)))            # (its attributes, and its environment's in Unicode)
    except OSError:
        k.ClosePseudoConsole(con)
        for h in (ours_in, ours_out):
            k.CloseHandle(h)
        raise
    finally:
        k.DeleteProcThreadAttributeList(room)
    k.CloseHandle(p.thread)
    out, to = (msvcrt.open_osfhandle(h.value, f) for h, f in ((ours_out, os.O_RDONLY), (ours_in, 0)))
    shut = []

    def end():
        """Nothing more will come: what's reading is told so."""
        if not shut:
            shut.append(True)
            threading.Thread(target=k.ClosePseudoConsole, args=(con, ), daemon=True).start()

    def poll():
        n = w.DWORD()
        if k.WaitForSingleObject(p.process, 0) != 0:
            return None
        k.GetExitCodeProcess(p.process, n)
        end()
        return ctypes.c_long(n.value).value

    def stop(hard):
        k.TerminateProcess(p.process, 1)
        k.WaitForSingleObject(p.process, 2000)
        end()

    def write(data):
        while data:
            data = data[os.write(to, data):]
    child = Child("conpty", screen, lambda: os.read(out, 65536), write, stop, poll,
                  lambda cols, rows: None if shut else k.ResizePseudoConsole(con, Coord(cols, rows)))
    child.pid = p.pid
    return child


# ------------------------------------------------------------------ how it looks

MONO = ("C:/Windows/Fonts/consola.ttf", "/System/Library/Fonts/Supplemental/Andale Mono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
        "/system/fonts/DroidSansMono.ttf")
_fonts = {}


def font():
    """A font whose letters are all as wide, for draw()."""
    from andopy_gui import imgui
    here = imgui.get_current_context()
    here = getattr(here, "value", here) or 0
    if here not in _fonts:
        path, all_ = next((p for p in MONO if os.path.exists(p)), None), imgui.get_io().fonts
        _fonts[here] = all_.add_font_from_file_ttf(path, 16.0) if path else all_.add_font_default()
    return _fonts[here]


def cell(size, font=None):
    """How big a letter's place is, letters size high: (wide, high) in pixels."""
    from andopy_gui import imgui
    font = font or imgui.get_font()
    imgui.push_font(font, size / max(1e-6, imgui.get_style().font_scale_dpi))
    w = imgui.calc_text_size("M" * 20)[0] / 20
    imgui.pop_font()
    return max(1.0, w), size * 1.22


def draw(dl, screen, at, size, font=None, back=0, cursor=True):
    """Its picture in a draw list, from its top left. font: one whose letters are all as wide; back: how many lines
    further up it's looked at."""
    from andopy_gui import imgui
    font = font or imgui.get_font()
    w, h = cell(size, font)
    u32 = lambda c, a=1.0: imgui.color_u32(c[0] / 255, c[1] / 255, c[2] / 255, a)  # noqa: E731
    dl.add_rect_filled(at, (at[0] + w * screen.cols, at[1] + h * screen.high), u32(PAPER))
    back = max(0, min(int(back), len(screen.back)))
    gone = list(screen.back)[len(screen.back) - back:][:screen.high] if back else []
    for y, row in enumerate(gone + screen.lines[:screen.high - len(gone)]):
        top, x = at[1] + y * h, 0
        while x < len(row):                              # (as many as look alike, together)
            look, x0, text = row[x][1], x, ""
            while x < len(row) and row[x][1] == look:
                text += row[x][0]
                x += 1
            ink, paper, how = look
            ink, paper = ink or INK, paper
            if how & INVERSE:
                ink, paper = paper or PAPER, ink
            if paper is not None:
                dl.add_rect_filled((at[0] + x0 * w, top), (at[0] + x * w, top + h), u32(paper))
            if how & UNDER:
                dl.add_line((at[0] + x0 * w, top + h - 1), (at[0] + x * w, top + h - 1), u32(ink), 1.0)
            if not text.strip():
                continue
            colour_ = u32(ink, 0.6 if how & DIM else 1.0)
            if text.isascii():
                rows_ = [(x0, text)]
            else:                                        # (letters of another font may not be as wide)
                rows_ = [(x0 + i, row[x0 + i][0]) for i in range(x - x0) if row[x0 + i][0].strip()]
            for i, t in rows_:
                for off in (0.0, size * 0.04) if how & BOLD else (0.0, ):
                    dl.add_text_font_ptr(font, size, (at[0] + i * w + off, top + h * 0.06), colour_, t)
    if cursor and screen.cursor and not back:
        x, y = at[0] + screen.x * w, at[1] + screen.y * h
        dl.add_rect_filled((x, y + h * 0.86), (x + w, y + h), u32((0xFF, 0xD0, 0x80)))
