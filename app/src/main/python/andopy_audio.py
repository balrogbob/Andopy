"""Sound for Andopy programs: sound effects, music and generated audio, mixed by miniaudio.

    import andopy_audio as audio

    boom = audio.Sound("boom.wav")          # WAV, MP3, FLAC or Ogg Vorbis, decoded once
    boom.play(volume=0.8, pan=-0.3, pitch=1.2)
    music = audio.play("theme.ogg", loop=True, volume=0.5)
    music.stop()

    audio.tone(440, 0.2)                    # a beep

    stream = audio.Stream(rate=22050)       # generated audio: keep writing samples
    stream.write(samples)                   # numpy array, array('f'), list of floats, float32 bytes

    boom.play(place=(2.0, 0.0, -3.0))       # two metres to the right and three ahead, for headphones

Every playing sound is a Voice: change its volume, pan and pitch while it plays, stop it, or wait for it.
Python never runs on the audio thread, so a busy game loop can't make the sound stutter; a Stream only
runs dry (plays silence) if you write too little, too late. Sound stops when the program ends.
"""

import array
import ctypes
import math
import os
import random
import sys
import threading
import time
import weakref

__all__ = ["AudioError", "Sound", "Voice", "Stream", "Ear", "play", "tone", "samples", "heard", "stop_all",
           "set_volume", "sample_rate", "shutdown"]


class AudioError(RuntimeError):
    """Sound couldn't be played: no audio device, an unreadable file, ..."""


_SET_VOLUME, _SET_PAN, _SET_PITCH, _SET_LOOPING = 0, 1, 2, 3
_STREAM_THRESHOLD = 2 * 1024 * 1024  # compressed files larger than this play streamed by default

_lock = threading.RLock()
_lib = None
_handles = weakref.WeakValueDictionary()  # every open _Handle, to free them at shutdown
_live = set()  # voices playing without the program holding them


def _load():
    global _lib
    if _lib is not None:
        return _lib
    from andopy_gui import _platform
    lib = _platform.load_library("andopy_audio", "ANDOPY_AUDIO_LIB", AudioError)
    P, I, F, D = ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_double
    IP = ctypes.POINTER(ctypes.c_int)
    sigs = {
        "aa_init": (I, [I, I]), "aa_shutdown": (None, []), "aa_ready": (I, []),
        "aa_error": (ctypes.c_char_p, [I]), "aa_sample_rate": (I, []),
        "aa_set_master_volume": (I, [F]), "aa_time": (D, []),
        "aa_sound_file": (P, [ctypes.c_char_p, I, IP]),
        "aa_sound_samples": (P, [P, ctypes.c_longlong, I, I, IP]),
        "aa_sound_copy": (P, [P, IP]),
        "aa_stream_new": (P, [I, I, I, IP]), "aa_stream_write": (I, [P, P, I]),
        "aa_stream_queued": (I, [P]), "aa_stream_clear": (None, [P]),
        "aa_free": (None, [P]), "aa_start": (I, [P]), "aa_stop": (I, [P]),
        "aa_place": (I, [P, F, F, F, F, I]), "aa_heard": (None, [P, P, I, I, P, I, I]),
        "aa_set": (None, [P, I, F]), "aa_fade": (None, [P, F, F, I]),
        "aa_playing": (I, [P]), "aa_at_end": (I, [P]), "aa_seek": (I, [P, D]),
        "aa_cursor": (D, [P]), "aa_length": (D, [P]),
        "aa_hear_new": (P, [I, ctypes.c_uint, I, I, IP]), "aa_hear_read": (I, [P, P, I]), "aa_hear_free": (None, [P]),
    }
    for name, (res, args) in sigs.items():
        fn = getattr(lib, name)
        fn.restype = res
        fn.argtypes = args
    _lib = lib
    return lib


def _error(code):
    msg = _lib.aa_error(code)
    return msg.decode("utf-8", "replace") if msg else f"error {code}"


def _engine():
    """The library, with the engine started."""
    with _lock:
        lib = _load()
        if not lib.aa_ready():
            null = os.environ.get("ANDOPY_AUDIO_BACKEND", "") == "null"
            code = lib.aa_init(1 if null else 0, 0)
            if code != 0:
                raise AudioError(f"No audio output: {_error(code)}")
        return lib


class _Handle:
    """Owns one native voice and frees it once."""

    def __init__(self, ptr, owner=None):
        self.ptr = ptr
        self.owner = owner  # a copy keeps the sound whose data it shares alive
        _handles[id(self)] = self

    def free(self):
        with _lock:
            ptr, self.ptr = self.ptr, None
            if ptr and _lib is not None and _lib.aa_ready():
                _lib.aa_free(ptr)

    def __del__(self):
        try:
            self.free()
        except Exception:
            pass


def _make(fn, *args):
    code = ctypes.c_int(0)
    ptr = fn(*args, ctypes.byref(code))
    if not ptr:
        raise AudioError(_error(code.value))
    return ptr


def _floats(data, channels):
    """(buffer to pass, keep-alive object, frame count) for samples in any of the accepted forms."""
    mod = type(data).__module__
    if mod.startswith("numpy"):
        import numpy as np
        a = np.asarray(data)
        if a.dtype.kind in "iu":
            info = np.iinfo(a.dtype)
            a = (a.astype(np.float32) - (info.max + info.min + 1) / 2) / ((info.max - info.min + 1) / 2)
        a = np.ascontiguousarray(a, dtype=np.float32)
        if a.ndim == 2 and a.shape[1] != channels:
            raise ValueError(f"samples have {a.shape[1]} channels, expected {channels}")
        n = a.size
        return ctypes.c_void_p(a.ctypes.data), a, n // channels
    if isinstance(data, array.array):
        if data.typecode == "f":
            a = data
        elif data.typecode == "h":
            a = array.array("f", (v / 32768.0 for v in data))
        else:
            a = array.array("f", data)
    elif isinstance(data, (bytes, bytearray, memoryview)):
        a = array.array("f")
        a.frombytes(bytes(data)[: len(data) // 4 * 4])
    else:
        a = array.array("f", data)
    if not len(a):
        return None, a, 0
    buf = (ctypes.c_float * len(a)).from_buffer(a)
    return ctypes.cast(buf, ctypes.c_void_p), (a, buf), len(a) // channels


def _reap():
    """Forgets fire-and-forget voices that have finished."""
    with _lock:
        for v in [v for v in _live if not v._busy()]:
            _live.discard(v)


class Voice:
    """One playing (or paused, or finished) instance of a sound."""

    def __init__(self, handle, length=0.0):
        self._h = handle
        self._volume, self._pan, self._pitch, self._loop = 1.0, 0.0, 1.0, False
        self._length = length
        self._spot = None                # where it is, once it has a place
        self._ends = None                # when it has faded away

    def _call(self, name, *args):
        ptr = self._h.ptr
        if not ptr:
            return 0
        return getattr(_lib, name)(ptr, *args)

    def _busy(self):
        if self._ends is not None and time.monotonic() > self._ends:
            return False
        return bool(self._h.ptr) and (self._call("aa_playing") or self._loop and not self._call("aa_at_end"))

    def _start(self):
        with _lock:
            code = self._call("aa_start")
            if code:
                raise AudioError(_error(code))
            _live.add(self)
        return self

    def play(self):
        """Plays again from the start (or resumes a paused voice from where it was)."""
        if self._call("aa_at_end"):
            self._call("aa_seek", 0.0)
        return self._start()

    def pause(self):
        self._call("aa_stop")

    def resume(self):
        return self._start()

    def stop(self):
        """Stops and rewinds."""
        self._call("aa_stop")
        self._call("aa_seek", 0.0)
        with _lock:
            _live.discard(self)

    def fade(self, volume, seconds):
        """Fades to a volume over some seconds. A loop that's faded to nothing and that nobody holds is over."""
        self._ends = time.monotonic() + seconds + 0.1 if volume <= 0 else None
        self._call("aa_fade", ctypes.c_float(-1.0), ctypes.c_float(volume), int(seconds * 1000))
        self._volume = volume

    def place(self, x, y, z, gain=1.0, ears=True):
        """Where it is from the listener's head: metres to the right, up, and behind (z is negative ahead, as a
        camera has it). Move it as often as it or the head moves. gain goes with its volume: fading with distance is
        up to you. ears: heard with two ears, for headphones; else only louder on its side, for loudspeakers. It has
        one channel from now on, and pan does nothing."""
        self._spot = (float(x), float(y), float(z), float(gain), bool(ears))
        self._call("aa_place", *(ctypes.c_float(c) for c in self._spot[:4]), int(self._spot[4]))

    def wait(self, timeout=None):
        """Waits until it finishes (never for a looping voice). Returns False on timeout."""
        end = None if timeout is None else time.monotonic() + timeout
        while self.playing and not self._loop:
            if end is not None and time.monotonic() >= end:
                return False
            time.sleep(0.01)
        return not self.playing

    @property
    def playing(self):
        return bool(self._call("aa_playing"))

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, v):
        self._volume, self._ends = float(v), None
        self._call("aa_set", _SET_VOLUME, ctypes.c_float(self._volume))

    @property
    def pan(self):
        """-1 is left, 0 center, 1 right."""
        return self._pan

    @pan.setter
    def pan(self, v):
        self._pan = max(-1.0, min(1.0, float(v)))
        self._call("aa_set", _SET_PAN, ctypes.c_float(self._pan))

    @property
    def pitch(self):
        """Playback speed: 2 is an octave up (and twice as fast), 0.5 an octave down."""
        return self._pitch

    @pitch.setter
    def pitch(self, v):
        self._pitch = float(v)
        self._call("aa_set", _SET_PITCH, ctypes.c_float(self._pitch))

    @property
    def loop(self):
        return self._loop

    @loop.setter
    def loop(self, v):
        self._loop = bool(v)
        self._call("aa_set", _SET_LOOPING, ctypes.c_float(1.0 if self._loop else 0.0))

    @property
    def position(self):
        """Seconds from the start; set it to jump."""
        return self._call("aa_cursor") or 0.0

    @position.setter
    def position(self, seconds):
        self._call("aa_seek", float(seconds))

    @property
    def length(self):
        return self._length

    def close(self):
        """Stops it and frees its memory now instead of when it's garbage collected."""
        with _lock:
            _live.discard(self)
        self._h.free()

    def _apply(self, volume, pan, pitch, loop, place=None):
        if place is not None:
            self.place(*place)
        elif self._spot is not None:
            self.place(0.0, 0.0, 0.0, 1.0, False)
        if volume != 1.0:
            self.volume = volume
        if pan:
            self.pan = pan
        if pitch != 1.0:
            self.pitch = pitch
        if loop:
            self.loop = True
        return self


class Sound:
    """A sound loaded once and played as often as you like, overlapping itself if need be.

    Sound("file.wav") decodes the file into memory; stream=True plays it from the file instead
    (for long music: less memory, but only one Voice at a time). Sound.from_samples() makes one from
    generated samples."""

    def __init__(self, path, stream=None):
        lib = _engine()
        path = os.fspath(path)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"No such sound file: {path!r}")
        if stream is None:
            stream = (os.path.getsize(path) > _STREAM_THRESHOLD
                      and os.path.splitext(path)[1].lower() in (".mp3", ".ogg", ".oga", ".flac"))
        self.path = path
        self.streamed = bool(stream)
        with _lock:
            ptr = _make(lib.aa_sound_file, os.path.abspath(path).encode("utf-8"), 1 if stream else 0)
            self._h = _Handle(ptr)
        self.length = lib.aa_length(ptr)
        self._voice = None  # a streamed sound's only voice
        self._copies = weakref.WeakSet()

    @classmethod
    def from_samples(cls, data, rate=44100, channels=1):
        """A Sound from float samples in -1..1 (or int16), interleaved if there are 2 channels."""
        lib = _engine()
        ptr_data, keep, frames = _floats(data, channels)
        if not frames:
            raise ValueError("no samples")
        self = cls.__new__(cls)
        self.path = None
        self.streamed = False
        with _lock:
            ptr = _make(lib.aa_sound_samples, ptr_data, frames, int(channels), int(rate))
            self._h = _Handle(ptr)
        del keep
        self.length = frames / float(rate)
        self._voice = None
        self._copies = weakref.WeakSet()
        return self

    def voice(self):
        """A new, stopped Voice of this sound."""
        if not self._h.ptr:
            raise AudioError("this sound was closed")
        if self.streamed:
            if self._voice is None:
                self._voice = Voice(self._h, self.length)  # plays the sound itself
            return self._voice
        with _lock:
            ptr = _make(_lib.aa_sound_copy, self._h.ptr)
            h = _Handle(ptr, owner=self)
            self._copies.add(h)
            return Voice(h, self.length)

    def play(self, volume=1.0, pan=0.0, pitch=1.0, loop=False, place=None):
        """Starts a new Voice of this sound (a streamed sound restarts its one voice). place: what Voice.place()
        takes, for a sound that's somewhere: (x, y, z) or more."""
        _reap()
        v = self.voice()
        if self.streamed:
            v._call("aa_stop")
            v._call("aa_seek", 0.0)
        v._apply(volume, pan, pitch, loop, place)
        return v._start()

    def close(self):
        """Stops every voice of this sound and frees its memory."""
        with _lock:
            for v in [v for v in _live if v._h in self._copies or v._h is self._h]:
                _live.discard(v)
            for h in list(self._copies):  # copies share this sound's samples: free them first
                h.free()
            self._h.free()


class Stream:
    """Audio you generate as you go: write() float samples and they play after what's already queued.

    buffer is how many seconds can wait in the queue. Keep it topped up: queued tells how many
    seconds are waiting, so a loop can write when it drops below, say, 0.1 s. When it runs dry it plays
    silence until you write more."""

    def __init__(self, rate=44100, channels=1, buffer=0.5, volume=1.0, pan=0.0):
        lib = _engine()
        self.rate = int(rate)
        self.channels = int(channels)
        with _lock:
            ptr = _make(lib.aa_stream_new, self.channels, self.rate, max(64, int(self.rate * buffer)))
            self._h = _Handle(ptr)
        self._voice = Voice(self._h)
        self._voice._apply(volume, pan, 1.0, False)
        self.capacity = max(64, int(self.rate * buffer)) / self.rate
        self._started = False

    def write(self, data, block=True, timeout=None):
        """Queues samples (numpy array, array('f') or ('h'), list, or float32 bytes). Starts playing.

        With block=True it waits for room when the queue is full; otherwise it queues what fits.
        Returns the number of frames queued."""
        ptr, keep, frames = _floats(data, self.channels)
        if not frames:
            return 0
        done = 0
        end = None if timeout is None else time.monotonic() + timeout
        step = 4 * self.channels
        while True:
            if not self._h.ptr:
                raise AudioError("this stream was closed")
            n = _lib.aa_stream_write(self._h.ptr, ctypes.c_void_p(ptr.value + done * step), frames - done)
            done += n
            if not self._started:
                self._started = True
                self._voice._start()
            if done >= frames or not block or (end is not None and time.monotonic() >= end):
                break
            time.sleep(min(0.01, self.capacity / 4))
        del keep
        return done

    @property
    def queued(self):
        """Seconds of audio waiting to play."""
        return (_lib.aa_stream_queued(self._h.ptr) / self.rate) if self._h.ptr else 0.0

    @property
    def free(self):
        """Seconds of room left in the queue."""
        return max(0.0, self.capacity - self.queued)

    def pause(self):
        self._voice.pause()

    def resume(self):
        self._voice.resume()

    def clear(self):
        """Drops what's queued (stops the stream; the next write starts it again)."""
        self._voice.pause()
        if self._h.ptr:
            _lib.aa_stream_clear(self._h.ptr)
        self._started = False

    voice = property(lambda self: self._voice, doc="Its Voice: to give it a place, say.")
    volume = property(lambda self: self._voice.volume, lambda self, v: setattr(self._voice, "volume", v))
    pan = property(lambda self: self._voice.pan, lambda self, v: setattr(self._voice, "pan", v))

    def close(self):
        self._voice.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Ear:
    """Listens: to the microphone, or with pid to what that program plays, and those it has started (Windows 10 from
    version 2004 on, or 11; AudioError elsewhere). read() has what's come in since: float32 bytes, one channel. Half a
    second waits for you; then the rest is lost. close() it: a microphone that's open is somebody's room."""

    def __init__(self, pid=None, rate=24000):
        lib, self.rate = _load(), int(rate)
        null = os.environ.get("ANDOPY_AUDIO_BACKEND", "") == "null"
        self._ptr = None
        self._ptr = _make(lib.aa_hear_new, 0 if pid is None else 1, int(pid or 0), self.rate, int(null))
        self._room = (ctypes.c_float * self.rate)()

    def read(self):
        if self._ptr is None:
            return b""
        n = _lib.aa_hear_read(self._ptr, self._room, len(self._room))
        return ctypes.string_at(self._room, n * 4)

    def close(self):
        ptr, self._ptr = self._ptr, None
        if ptr is not None:
            _lib.aa_hear_free(ptr)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def __del__(self):
        try:
            self.close()
        except (AttributeError, TypeError):              # (Python's on its way out)
            pass


def play(source, volume=1.0, pan=0.0, pitch=1.0, loop=False, rate=44100, channels=1, stream=None):
    """Plays a sound file or samples once (or looping) and returns its Voice."""
    if isinstance(source, Sound):
        return source.play(volume, pan, pitch, loop)
    if isinstance(source, (str, os.PathLike)):
        snd = Sound(source, stream=stream)
    else:
        snd = Sound.from_samples(source, rate, channels)
    if snd.streamed:
        v = snd.voice()
        v._apply(volume, pan, pitch, loop)
        return v._start()
    return snd.play(volume, pan, pitch, loop)


_WAVES = {
    "sine": lambda p: math.sin(2 * math.pi * p),
    "square": lambda p: 1.0 if p < 0.5 else -1.0,
    "saw": lambda p: 2.0 * p - 1.0,
    "triangle": lambda p: 4.0 * p - 1.0 if p < 0.5 else 3.0 - 4.0 * p,
    "noise": lambda p: random.uniform(-1.0, 1.0),
}


def samples(freq, duration, wave="sine", rate=44100, volume=1.0, fade=0.005):
    """Generates a tone as array('f') samples (to mix, or to play with play() or Sound.from_samples())."""
    fn = _WAVES.get(wave)
    if fn is None:
        raise ValueError(f"wave must be one of {', '.join(_WAVES)}")
    n = max(1, int(duration * rate))
    ramp = max(1, int(fade * rate))
    step = float(freq) / rate
    out = array.array("f", bytes(4 * n))
    phase = 0.0
    for i in range(n):
        env = min(1.0, i / ramp, (n - 1 - i) / ramp) if ramp > 1 else 1.0
        out[i] = fn(phase) * volume * env
        phase += step
        phase -= int(phase)
    return out


def tone(freq=880, duration=0.15, volume=0.5, wave="sine", pan=0.0):
    """Plays a beep: wave is sine, square, saw, triangle or noise. Returns its Voice."""
    rate = 22050
    return play(samples(freq, duration, wave, rate, volume), pan=pan, rate=rate)


def heard(data, path, rate=44100, ears=True):
    """What a listener hears of mono samples: array('f') of two channels, left and right by turns. path: where the
    sound is, as Voice.place() has it, or a list of such places that it passes through evenly from start to end."""
    lib = _load()
    ptr, keep, frames = _floats(data, 1)
    spots = [path] if not hasattr(path[0], "__len__") else path
    where = array.array("f", (float(c) for p in spots for c in p[:3]))
    out = array.array("f", bytes(8 * frames))
    if frames:
        a, b = ((ctypes.c_float * len(x)).from_buffer(x) for x in (where, out))
        lib.aa_heard(ptr, b, frames, int(rate), a, len(spots), int(ears))
    del keep
    return out


def stop_all():
    """Stops every voice that's playing."""
    with _lock:
        for v in list(_live):
            v.stop()
        _live.clear()


def set_volume(volume):
    """The master volume, 0 to 1 (and above, to amplify)."""
    _engine().aa_set_master_volume(ctypes.c_float(volume))


def sample_rate():
    """The output's sample rate."""
    return _engine().aa_sample_rate()


def shutdown():
    """Stops all sound and the audio engine (Andopy does this when the program ends)."""
    with _lock:
        _live.clear()
        if _lib is None:
            return
        # Copies first: they share data with the sound they were made from.
        handles = sorted(list(_handles.values()), key=lambda h: h.owner is None)
        for h in handles:
            h.free()
        _lib.aa_shutdown()
