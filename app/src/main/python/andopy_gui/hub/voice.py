"""Talking to friends in the hub, aloud: your microphone, once you've switched it on, and what theirs hear. For meet.py.

    v = voice.Voices(cam)                     # cam: whose ears it's heard with
    v.enter(room); v.enter(None)              # a room's been gone into, or left: the microphone's off again
    v.listen(True), v.listen(False)           # yours; v.mic: whether it's on; v.why: why it can't be
    v.heard(who, data)                        # bytes that have come (is_voice(data) tells them from pictures)
    v.step(where)                             # each frame. where(who): a point they talk from, or None: beside you
    v.mute(who, True); v.talks(who)           # who may be None: you

It's off until you say so, each time, and then only sent while there's something to hear: louder than the room has been
lately. That's 16000 samples a second of four bits (andopy_film), so 8 KB a second to each friend while you talk.
Nothing's kept. It's read on a thread of its own, so it goes on while a game has the computer.
"""
import collections
import struct
import threading
import time

import numpy as np

from andopy_gui import ears

VOICE = 3                                                # what the message is (shown.py has 1 and 2)
HEAD = struct.Struct("!BBH")
RATE = 16000
CHUNK = 640                                              # samples in a message: 25 a second
FLOOR, OVER = 0.004, 2.5                                 # how loud it is at least, and against the room, to be sent
STAYS = 0.5                                              # seconds that it's sent for after the last loud one
AHEAD = 0.08                                             # ...of silence before a word, so that the next is in time
BEHIND = 0.4                                             # ...waiting to be heard, at most
REACH = 24.0                                             # metres you can hear somebody across


def is_voice(data):
    return data[:1] == bytes([VOICE])


class Gate:
    """Which of what's heard is somebody talking."""

    def __init__(self):
        self.room, self.left, self._last = FLOOR, 0.0, None

    def let(self, a):
        """The chunks to send, now that a has been heard: none, or it, with the one before if it's just begun."""
        loud = float(np.sqrt(np.mean(a * a)))
        talks = loud > max(FLOOR, self.room * OVER)
        self.room += (min(loud, 0.1) - self.room) * (0.002 if loud > self.room else 0.1)
        was, before, self._last = self.left > 0, self._last, a
        self.left = STAYS if talks else self.left - CHUNK / RATE
        if self.left <= 0:
            return []
        return [a] if was or before is None else [before, a]


class _Place(ears.Place):
    """Where somebody is; or beside you, if they're not to be seen."""

    def now(self):
        at = self.at()
        if at is None:
            return 0.0, 0.0, -1.0, 0.8, False
        return super().now()


class Heard:
    """One friend's voice. speaker: an audio.Stream."""

    def __init__(self, cam):
        self.muted, self.last, self.speaker, self.at, self.cam = False, -9.0, None, None, cam
        self._have, self._t = 25.0, time.monotonic()

    def came(self, data):
        import andopy_film as film
        now = time.monotonic()
        self._have, self._t = min(50.0, self._have + (now - self._t) * 40.0), now
        if self._have < 1.0 or len(data) > CHUNK:        # (nobody talks as fast as that)
            return
        self._have -= 1.0
        a = film.unpack_sound(data)
        if self.muted:
            return
        self.last = now
        if self.speaker is None:
            from andopy_gui import procgen
            audio = procgen.audio()
            if audio is None:
                return
            self.speaker = audio.Stream(RATE, 1, 1.0)
            ears.follow(self.speaker.voice, _Place(lambda: self.at, self.cam, REACH))
        out = self.speaker
        if out.queued < BEHIND:
            if out.queued <= 0.0:
                out.write(np.zeros(int(RATE * AHEAD), np.float32), block=False)
            out.write(a, block=False)

    def close(self):
        out, self.speaker = self.speaker, None
        if out is not None:
            out.close()


class Voices:
    """See the module. ear: what makes an andopy_audio.Ear (for tests)."""

    def __init__(self, cam, ear=None):
        self.cam, self.room, self.people, self.why = cam, None, {}, ""
        self._make, self._on, self._last, self.sent = ear, None, -9.0, 0

    mic = property(lambda self: self._on is not None and not self._on.is_set(),
                   doc="Whether your microphone's on.")

    def enter(self, room):
        self.listen(False)
        for q in self.people.values():
            q.close()
        self.people, self.room, self.why = {}, room, ""

    def close(self):
        self.enter(None)

    def listen(self, on):
        if self._on is not None:
            self._on.set()                               # (that's its end)
            self._on = None
        self.why = ""
        if on and self.room is not None:
            self._on = threading.Event()
            threading.Thread(target=self._run, args=(self._on, self.room), name="microphone", daemon=True).start()

    def mute(self, who, on):
        self._of(who).muted = bool(on)

    def muted(self, who):
        return who in self.people and self.people[who].muted

    def talks(self, who=None):
        last = self._last if who is None else self.people[who].last if who in self.people else -9.0
        return time.monotonic() - last < 0.3

    def _of(self, who):
        if who not in self.people:
            self.people[who] = Heard(self.cam)
        return self.people[who]

    def heard(self, who, data):
        try:
            self._of(who).came(data[HEAD.size:])
        except (ValueError, RuntimeError, OSError):      # (what isn't sound; or there's nothing to hear it with)
            pass

    def left(self, who):
        q = self.people.pop(who, None)
        if q is not None:
            q.close()

    def step(self, where):
        for who, q in self.people.items():
            q.at = where(who)

    # ------------------------------------------------------------------ the thread
    def _run(self, over, room):
        import andopy_film as film
        ear = None
        try:
            if self._make is None:
                from andopy_audio import Ear
                ear = Ear(None, RATE)
            else:
                ear = self._make()
            gate, rest, step, n = Gate(), np.zeros(0, np.float32), 0, 0
            some = collections.deque()
            while not over.wait(0.01) and room.state in ("opening", "open", "away"):
                rest = np.concatenate([rest, np.frombuffer(ear.read(), np.float32)])
                while len(rest) >= CHUNK:
                    some.extend(gate.let(rest[:CHUNK]))
                    rest = rest[CHUNK:]
                while some:
                    a = some.popleft()
                    if room.state != "open" or room.waiting() > 30_000:      # (a line that's full: it'd come too late)
                        continue
                    data, step = film.pack_sound(np.clip(a, -1.0, 1.0), step)
                    n = (n + 1) & 0xffff
                    room.send(HEAD.pack(VOICE, 0, n) + data)
                    self._last, self.sent = time.monotonic(), self.sent + len(data)
        except (ImportError, OSError, RuntimeError, ValueError) as e:
            if not over.is_set():
                self.why = f"There's no microphone to be heard with: {e}"
        finally:
            if ear is not None:
                ear.close()
            over.set()
