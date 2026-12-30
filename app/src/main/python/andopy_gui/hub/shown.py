"""What's on the hub's two screens for friends to see: the TV (the host's), and the big one in the fun hall (whoever's
window it is). For meet.py.

    s = shown.Screens()
    s.enter(room); s.enter(None)              # a room's been gone into, or left
    s.show("hall", window), s.show("hall", None)         # one of your windows, for whoever's in s.to["hall"]
    s.to["hall"] = {1, 2}                     # who's near enough to see it: nobody else is sent it
    s.watch("tv", 0), s.watch("tv", None)     # whose picture goes on it: nobody else's is believed
    s.heard(who, data), s.seen(who, screen, n)           # bytes that have come, and word that some have been seen
    s.reels["tv"]                             # what there is to look at: Reel

Pictures are 800 by 480 at most and packed as a JPEG has them, at 55 of 100, and only where they've changed; sound is
one channel of four bits a sample (andopy_film). All that goes out is `most` bytes a second together, however many
there are, and less to somebody whose line answers slowly: the next picture waits until the last ones have been seen,
so nobody's line fills up with old ones. It's done on a thread of its own.
"""
import collections
import ctypes
import struct
import threading
import time

import andopy_film as film
import numpy as np

from andopy_gui import programs, scene
from andopy_gui.gl import gles as g

SCREENS = ("tv", "hall")
WIDE, HIGH = 800, 480
RATES = {"tv": 15.0, "hall": 5.0}                        # pictures a second, at most
MOST = 600_000                                           # bytes a second, to all of them together
RATE = 24000                                             # samples a second
CHUNK = 960                                              # samples in a message: 25 a second
FLYING = 3                                               # pictures on their way to somebody, at most
SLOW = 0.15                                              # seconds longer than the quickest answer: that's a full line
HEAD = struct.Struct("!BBH")                             # what it is, which screen's, and its number
PICTURE, SOUND = 1, 2


class Small(programs.Capture):
    """A window's picture made to fit as it's taken. rgb: the newest."""
    rgb = None

    def put(self, data, row, box):
        x0, y0, x1, y1 = box
        at = ctypes.cast(data, ctypes.c_void_p).value
        if at and x1 - x0 >= 16 and y1 - y0 >= 16:
            self.rgb = film.fit(at + y0 * row + x0 * 4, WIDE, HIGH, row, (x1 - x0, y1 - y0))
            self.count += 1


class Window:
    """One of this computer's windows, to be shown."""

    def __init__(self, window, rate):
        self.window, self.ear, self._closed = window, None, False
        self.small = Small(window.id, rate)
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):                                   # (it can take a moment)
        try:
            import andopy_audio as audio
            ear = audio.Ear(programs.program_of(self.window.id), RATE)
        except (ImportError, OSError, RuntimeError, ValueError, AttributeError):
            return                                       # (only Windows can tell one program's sound from another's)
        self.ear = ear
        if self._closed:
            ear.close()

    on = property(lambda self: self.small.running)

    def picture(self):
        """(how many there have been, the newest)."""
        return self.small.count, self.small.rgb

    def sound(self):
        return np.frombuffer(self.ear.read(), np.float32) if self.ear is not None else np.zeros(0, np.float32)

    def close(self):
        self._closed = True
        self.small.stop()
        if self.ear is not None:
            self.ear.close()


class Reel:
    """Somebody's picture as it comes, to be drawn, heard and passed on."""

    def __init__(self, who):
        self.who, self.film, self.on, self.why = who, film.In(WIDE, HIGH), True, ""
        self.count, self.size, self._front, self._rgb = 0, (16, 9), None, None
        self._texture, self._drawn, self._lock = None, 0, threading.Lock()
        self._waves, self.speaker = collections.deque(maxlen=50), None     # speaker: an audio.Stream, once it has one
        self.light = np.zeros(3)

    # -- its thread's
    def picture_came(self, data):
        self.film.unpack(data)
        rgb = self.film.rgb
        front = np.empty((*rgb.shape[:2], 4), np.uint8)              # (as a window's are: blue first)
        front[..., 0], front[..., 1], front[..., 2], front[..., 3] = rgb[..., 2], rgb[..., 1], rgb[..., 0], 255
        with self._lock:
            self._front, self._rgb, self.count = front, rgb.copy(), self.film.count

    def sound_came(self, data):
        a = film.unpack_sound(data)
        self._waves.append(a)
        out = self.speaker
        if out is not None and out.queued < 0.35:        # (more than that is behind the picture)
            if out.queued <= 0.0:
                out.write(np.zeros(RATE // 16, np.float32), block=False)
            out.write(a, block=False)

    def picture(self):
        with self._lock:
            return self.count, self._rgb

    def sound(self):
        got = []
        while self._waves:
            got.append(self._waves.popleft())
        return np.concatenate(got) if got else np.zeros(0, np.float32)

    # -- a frame's
    def texture(self):
        """The newest, to be drawn (blue first, the top first), or None before there's one."""
        with self._lock:
            a, n = self._front, self.count
        if a is None or n == self._drawn:
            return self._texture
        h, w = a.shape[:2]
        if self._texture is None or self.size != (w, h):
            if self._texture is not None:
                self._texture.delete()
            self.size, self._texture = (w, h), scene.Texture(width=w, height=h, repeat=False)
            g.glBindTexture(g.GL_TEXTURE_2D, self._texture.id)
            g.glTexParameteri(g.GL_TEXTURE_2D, g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR_MIPMAP_LINEAR)
        g.glBindTexture(g.GL_TEXTURE_2D, self._texture.id)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexSubImage2D(g.GL_TEXTURE_2D, 0, 0, 0, w, h, g.GL_RGBA, g.GL_UNSIGNED_BYTE, a)
        g.glGenerateMipmap(g.GL_TEXTURE_2D)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        few = a[::max(1, h // 18), ::max(1, w // 32), 2::-1].reshape(-1, 3).mean(0) / 255.0
        self.light, self._drawn = few * few ** 0.6, n
        return self._texture

    def close(self):
        self.on = False
        out, self.speaker = self.speaker, None
        if out is not None:
            out.close()
        if self._texture is not None:
            self._texture.delete()
            self._texture = None


class Viewer:
    """How it goes with one friend and one screen."""

    def __init__(self):
        self.out, self.n, self.flying = film.Out(), 0, {}
        self.count, self.next, self.rest = -1, 0.0, False
        self.have, self.much, self.best, self.step = 0.0, 0.5, None, 0

    def seen(self, n, now):
        at = self.flying.pop(n, None)
        if at is None:
            return
        for k in [k for k, t in self.flying.items() if t < at]:
            del self.flying[k]                           # (they come in turn)
        took = now - at
        self.best = took if self.best is None else min(took, self.best * 1.02)
        self.much = max(0.05, self.much * 0.75) if took > self.best + SLOW else min(1.0, self.much + 0.04)


class Screens:
    """See the module."""

    def __init__(self, most=MOST):
        self.most, self.room, self.sent = most, None, 0  # sent: bytes, so far
        self.shows, self.reels, self.to = {}, {}, {s: set() for s in SCREENS}
        self._views, self._waves, self._in = {}, {}, collections.deque(maxlen=400)
        self._go, self._thread, self._stop = threading.Event(), None, False
        self._lock = threading.RLock()                   # (what's shown and seen, and the thread that uses it)

    def enter(self, room):
        with self._lock:
            for s in SCREENS:
                self.show(s, None)
                self.watch(s, None)
                self.to[s] = set()
            self._views.clear()
            self._in.clear()
            self.room = room

    def show(self, screen, window):
        """One of this computer's windows (programs.Window); a Reel, to pass it on; or None. OSError: it can't be."""
        new = window if window is None or isinstance(window, Reel) else Window(window, RATES[screen])
        with self._lock:
            old = self.shows.pop(screen, None)
            for k in [k for k in self._views if k[0] == screen]:
                del self._views[k]
            self._waves.pop(screen, None)
            if new is not None:
                self.shows[screen] = new
                self._start()
        if isinstance(old, Window):                      # (its last picture may be a while yet)
            threading.Thread(target=old.close, daemon=True).start()

    def watch(self, screen, who):
        with self._lock:
            old = self.reels.pop(screen, None)
            if who is not None:
                self.reels[screen] = Reel(who)
                self._start()
            if old is not None:
                if self.shows.get(screen) is old:
                    self.show(screen, None)
                old.close()

    def again(self, who):
        """Somebody's been away, and has missed some: it's all sent again."""
        self._in.append((self._again, (who,)))

    def heard(self, who, data):
        self._in.append((self._came, (who, data)))
        self._go.set()

    def seen(self, who, screen, n):
        self._in.append((self._seen, (who, screen, n, time.monotonic())))

    def close(self):
        self.enter(None)
        self._stop = True
        self._go.set()
        if self._thread is not None:
            self._thread.join(1.0)

    # ------------------------------------------------------------------ the thread
    def _start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="screens", daemon=True)
            self._thread.start()
        self._go.set()

    def _run(self):
        was = time.monotonic()
        while not self._stop:
            self._go.wait(0.01 if self.shows else 1.0)
            self._go.clear()
            with self._lock:
                while self._in:
                    do, what = self._in.popleft()
                    do(*what)
                now = time.monotonic()
                dt, was = min(0.1, now - was), now
                for s, show in list(self.shows.items()):
                    self._out(s, show, now, dt)

    def _again(self, who):
        for k in [k for k in self._views if k[1] == who]:
            del self._views[k]

    def _seen(self, who, screen, n, at):
        v = self._views.get((screen, who))
        if v is not None:
            v.seen(n, at)

    def _came(self, who, data):
        """Bytes from somebody: whatever they are."""
        if len(data) <= HEAD.size:
            return
        what, s, n = HEAD.unpack_from(data)
        r = self.reels.get(SCREENS[s]) if s < len(SCREENS) else None
        if r is None or r.who != who:
            return
        try:
            if what == PICTURE:
                self.room.send(["seen", SCREENS[s], n], to=who)      # (one that's nonsense, too: it isn't on its way)
                r.picture_came(data[HEAD.size:])
            elif what == SOUND:
                r.sound_came(data[HEAD.size:])
        except (ValueError, RuntimeError, OSError):
            pass

    def _out(self, screen, show, now, dt):
        to, room = self.to[screen], self.room
        for k in [k for k in self._views if k[0] == screen and k[1] not in to]:
            del self._views[k]
        some = show.sound()
        if room is None or room.state != "open" or not to:
            self._waves.pop(screen, None)
            return
        waves = np.concatenate([self._waves.get(screen, some[:0]), some])
        chunks = [waves[i:i + CHUNK] for i in range(0, len(waves) - CHUNK + 1, CHUNK)][-12:]
        self._waves[screen] = waves[len(waves) // CHUNK * CHUNK:]
        count, rgb = show.picture()
        share = self.most / max(1, sum(len(self.to[s]) for s in self.shows))
        for who in tuple(to):
            v = self._views.get((screen, who))
            if v is None:
                v = self._views[(screen, who)] = Viewer()
            v.have = min(share * 0.3, v.have + share * v.much * dt)
            for a in chunks:
                data, v.step = film.pack_sound(a, v.step)
                self._send(room, who, v, HEAD.pack(SOUND, SCREENS.index(screen), 0) + data)
            if v.flying and now - next(iter(v.flying.values())) > 5.0:
                v.flying.clear()                         # (they never came: a line that broke. It's all sent again)
                v.out, v.much = film.Out(), max(0.05, v.much * 0.5)
                v.count = -1
            if rgb is None or now < v.next or v.have <= 0 or len(v.flying) >= (FLYING if v.much > 0.3 else 1) or \
                    (count == v.count and not v.rest) or room.waiting(who) > 100_000:
                continue
            v.count, v.next = count, max(v.next + 1 / RATES[screen], now)
            data = v.out.pack(rgb)
            v.rest = data is not None and v.out.rest
            if data is not None:
                v.n = (v.n + 1) & 0xffff
                v.flying[v.n] = now
                self._send(room, who, v, HEAD.pack(PICTURE, SCREENS.index(screen), v.n) + data)

    def _send(self, room, who, v, data):
        room.send(data, to=who)
        v.have -= len(data)
        self.sent += len(data)
