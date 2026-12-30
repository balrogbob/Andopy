"""A game's program and the arcade cabinet it's on, in the hub's game room: a file both have open.

    link = cabinet.Link(path, make=True)      # the hub's end: then run the program with cabinet.env(link)
    link.put(state, volume=0.6, live=True)    # each frame: what the cabinet's stick and buttons are (a gamepad.State)
    a = link.take()                           # its newest picture, (h, w, 4), its foot first; or None if there's none
    link.felt()                               # (how hard, seconds), if it wants the player's hands to feel something

The game knows nothing of it. gl.run sees ANDOPY_CABINET, and then the window stays out of sight, what's drawn goes to
the cabinet, the gamepad is the cabinet's, and it waits, unheard, while nobody's there. Any gl.run game will do.
"""
import mmap
import os
import struct
import time

import numpy as np

from andopy_gui import gamepad

ASKED = "ANDOPY_CABINET"                                 # the file's path, for the program
SIZE = 800, 600                                          # its picture, in pixels
MARK = b"ANDOCAB1"
PLAYS, SHOWS, PIXELS = 16, 128, 4096                     # where in the file each part begins
_PLAYS = struct.Struct("<6fIfII")                        # axes, buttons, volume, live, over
_SHOWS = struct.Struct("<IIffI")                         # frames, which picture's whole, how hard, seconds, which shake
AXES = ("lx", "ly", "rx", "ry", "lt", "rt")
FPS = 60


def env(link):
    """What a program's environment needs, to be on the cabinet."""
    return {ASKED: link.path, "ANDOPY_WINDOW": "%dx%d" % SIZE, "ANDOPY_SCALE": "1", "ANDOPY_VSYNC": "0",
            "ANDOPY_UNSEEN": "1", "ANDOPY_VR": "", "ANDOPY_HUB": ""}


class Link:
    """See the module's doc."""

    def __init__(self, path, make=False):
        self.path, (w, h) = path, SIZE
        self.each = w * h * 4
        size = PIXELS + 3 * self.each
        if make:
            with open(path, "wb") as f:
                f.write(MARK)
                f.truncate(size)
        with open(path, "r+b", buffering=0) as f:        # (nothing read ahead: Windows rewinds a file that's mapped)
            if os.path.getsize(path) != size or f.read(8) != MARK:
                raise OSError("that's no cabinet's file: " + path)
            self.map = mmap.mmap(f.fileno(), size)       # (that has it open by itself from here on)
        self.frames = self.shook = 0                     # how many have been drawn, or seen; and shakes

    def close(self):
        self.map = None                                  # (a picture that's still in use keeps it open till it's done)

    # ------------------------------------------------------------------ the hub's end
    def put(self, state=None, volume=1.0, live=True, over=False):
        """What the player does, how loud it is, whether it goes on, and whether it's to end."""
        state = state or gamepad.State()
        held = sum(1 << i for i, b in enumerate(gamepad.BUTTONS) if b in state.buttons)
        _PLAYS.pack_into(self.map, PLAYS, *(state.axes[a] for a in AXES), held, volume, live, over)

    def take(self):
        frames, which, *_ = _SHOWS.unpack_from(self.map, SHOWS)
        if frames == self.frames:
            return None
        self.frames = frames
        return np.frombuffer(self.map, np.uint8, self.each, PIXELS + which % 3 * self.each).reshape(SIZE[1], SIZE[0], 4)

    def felt(self):
        *_, hard, seconds, n = _SHOWS.unpack_from(self.map, SHOWS)
        if n == self.shook:
            return None
        self.shook = n
        return hard, seconds

    # ------------------------------------------------------------------ the program's
    def read(self):
        """(a gamepad.State, volume, live, over)"""
        *axes, held, volume, live, over = _PLAYS.unpack_from(self.map, PLAYS)
        buttons = [b for i, b in enumerate(gamepad.BUTTONS) if held >> i & 1]
        return gamepad.State(dict(zip(AXES, axes)), buttons, "The cabinet"), volume, bool(live), bool(over)


class Screen:
    """The program's end: gl.run draws into it, in place of the window."""

    def __init__(self, path):
        from andopy_gui import rumble
        from andopy_gui.gl import gles as g
        self.g, self.link, self.size = g, Link(path), None
        self.volume, self.shake, self.n, self.due = None, (0.0, 0.0), 0, 0.0
        self.draws = self.whole = None                   # framebuffers: with many samples a pixel, and with one
        gamepad.set_source(lambda: self.link.read()[0])
        rumble.set_sink(self._shake)

    def _shake(self, where, pattern):
        self.shake = max((max(a, b) for _, a, b in pattern), default=0.0), sum(d for d, _, _ in pattern)
        self.n += 1

    def wait(self):
        """Till there's somebody there, and it's time for a frame. False: it's over."""
        while True:
            _, volume, live, over = self.link.read()
            self._loud(volume if live else 0.0)
            if over:
                return False
            if live:
                break
            time.sleep(0.05)
        now = time.perf_counter()
        if self.due > now:
            time.sleep(self.due - now)
        self.due = max(now, self.due) + 1 / FPS if self.due > now - 0.1 else now + 1 / FPS
        return True

    def _loud(self, volume):
        if volume != self.volume:
            self.volume = volume
            try:
                import andopy_audio
                andopy_audio.set_volume(volume)
            except Exception:  # noqa: BLE001  (there's no sound here at all)
                pass

    def _make(self, w, h):
        g = self.g
        self.size = w, h
        n = min(4, int(g.glGetIntegerv(g.GL_MAX_SAMPLES)))
        self.draws, self.whole = g.glGenFramebuffers(2)
        for fbo, many, (fw, fh) in ((self.draws, n, (w, h)), (self.whole, 0, SIZE)):
            colour, depth = g.glGenRenderbuffers(2)
            g.glBindFramebuffer(g.GL_FRAMEBUFFER, fbo)
            for buffer, kind, at in ((colour, g.GL_RGBA8, g.GL_COLOR_ATTACHMENT0),
                                     (depth, g.GL_DEPTH24_STENCIL8, g.GL_DEPTH_STENCIL_ATTACHMENT)):
                g.glBindRenderbuffer(g.GL_RENDERBUFFER, buffer)
                g.glRenderbufferStorageMultisample(g.GL_RENDERBUFFER, many, kind, fw, fh)
                g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, at, g.GL_RENDERBUFFER, buffer)

    def begin(self, w, h):
        """What's drawn from here on is the cabinet's: a window that's out of sight may keep nothing."""
        if self.size is None:                            # (nobody can pull at its corners: it stays this size)
            self._make(w, h)
        self.g.glBindFramebuffer(self.g.GL_FRAMEBUFFER, self.draws)

    def end(self):
        g, (w, h) = self.g, self.size
        g.glDisable(g.GL_SCISSOR_TEST)
        from_ = self.draws
        if (w, h) != SIZE:                               # (many samples can only be put together at their own size)
            from_ = self._even(w, h)
        g.glBindFramebuffer(g.GL_READ_FRAMEBUFFER, from_)
        g.glBindFramebuffer(g.GL_DRAW_FRAMEBUFFER, self.whole)
        g.glBlitFramebuffer(0, 0, w, h, 0, 0, *SIZE, g.GL_COLOR_BUFFER_BIT,
                            g.GL_NEAREST if (w, h) == SIZE else g.GL_LINEAR)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.whole)
        g.glPixelStorei(g.GL_PACK_ALIGNMENT, 1)
        raw, link = g.glReadPixels(0, 0, *SIZE, g.GL_RGBA, g.GL_UNSIGNED_BYTE), self.link
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
        link.frames += 1
        at = PIXELS + link.frames % 3 * link.each
        link.map[at:at + link.each] = raw
        _SHOWS.pack_into(link.map, SHOWS, link.frames, link.frames % 3, *self.shake, self.n)

    _one = None

    def _even(self, w, h):
        g = self.g
        if self._one is None:
            self._one, colour = g.glGenFramebuffers(1), g.glGenRenderbuffers(1)
            g.glBindRenderbuffer(g.GL_RENDERBUFFER, colour)
            g.glRenderbufferStorage(g.GL_RENDERBUFFER, g.GL_RGBA8, w, h)
            g.glBindFramebuffer(g.GL_FRAMEBUFFER, self._one)
            g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_RENDERBUFFER, colour)
        g.glBindFramebuffer(g.GL_READ_FRAMEBUFFER, self.draws)
        g.glBindFramebuffer(g.GL_DRAW_FRAMEBUFFER, self._one)
        g.glBlitFramebuffer(0, 0, w, h, 0, 0, w, h, g.GL_COLOR_BUFFER_BIT, g.GL_NEAREST)
        return self._one


_screen = None


def screen():
    """This program's Screen, if it's on a cabinet, or None."""
    global _screen
    path = os.environ.get(ASKED)
    if _screen is None and path:
        _screen = Screen(path)
    return _screen if path else None
