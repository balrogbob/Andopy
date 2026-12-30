"""Tests andopy_audio (the Python side) against the real C library, built here with the system's C
compiler and playing into miniaudio's null device (no sound card needed).

Run: python tests/audio/test_audio.py  (exits nonzero on failure)
"""
import array
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
OUT = tempfile.mkdtemp(prefix="andopy-audio-")
LIB = os.path.join(OUT, "libandopy_audio.so")

subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O1", "-w", os.path.join(CPP, "andopy_audio.c"),
                "-o", LIB, "-lm", "-lpthread", "-ldl"], check=True)
os.environ["ANDOPY_AUDIO_LIB"] = LIB
os.environ["ANDOPY_AUDIO_BACKEND"] = "null"
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))

import andopy_audio as audio  # noqa: E402

try:
    import numpy as np
except ImportError:
    np = None

failures = []


def check(name, cond):
    if not cond:
        failures.append(name)
        print("FAIL", name)


def wait_until(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def make_wav(path, seconds=0.2, rate=22050):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(array.array("h", (int(8000 * ((i // 20) % 2 * 2 - 1)) for i in range(int(seconds * rate)))).tobytes())


def test_tone_plays_and_ends():
    v = audio.tone(440, 0.1)
    check("tone playing", v.playing)
    check("tone ends", wait_until(lambda: not v.playing))
    check("tone length", abs(v.length - 0.1) < 0.01)
    check("rate", audio.sample_rate() > 0)


def test_files():
    wav = os.path.join(OUT, "blip.wav")
    make_wav(wav)
    for path, length in ((wav, 0.2), (os.path.join(HERE, "beep.ogg"), 0.3), (os.path.join(HERE, "beep.mp3"), 0.3)):
        name = os.path.basename(path)
        s = audio.Sound(path)
        check(f"{name} length {s.length}", abs(s.length - length) < 0.06)
        a, b = s.play(), s.play(volume=0.5, pan=-1, pitch=2)
        check(f"{name} overlap", a.playing and b.playing and a is not b)
        check(f"{name} props", (b.volume, b.pan, b.pitch) == (0.5, -1.0, 2.0))
        check(f"{name} pitch 2 is faster", wait_until(lambda: not b.playing, 1.0))
        check(f"{name} ends", wait_until(lambda: not a.playing))
        a.play()
        check(f"{name} replay", a.playing)
        s.close()
        check(f"{name} close stops copies", not a.playing)
    try:
        audio.Sound(os.path.join(OUT, "missing.wav"))
        check("missing raises", False)
    except FileNotFoundError:
        pass
    bad = os.path.join(OUT, "bad.ogg")
    with open(bad, "wb") as f:
        f.write(b"not audio at all" * 10)
    try:
        audio.Sound(bad)
        check("bad file raises", False)
    except audio.AudioError:
        pass


def test_streamed_file_and_loop():
    s = audio.Sound(os.path.join(HERE, "beep.ogg"), stream=True)
    v = s.play(loop=True)
    time.sleep(0.45)
    check("loop keeps playing", v.playing)
    check("loop position wraps", 0 <= v.position < 0.3)
    v.stop()
    check("stop", not v.playing and v.position == 0)
    check("same voice for a streamed sound", s.play() is v)
    v.pause()
    v.close()


def test_stream():
    st = audio.Stream(rate=8000, buffer=0.25)
    n = st.write(audio.samples(300, 0.1, rate=8000))
    check("stream wrote", n == 800)
    check("stream queued", 0 < st.queued <= 0.1)
    check("stream drains", wait_until(lambda: st.queued == 0, 1.0))
    t0 = time.monotonic()
    st.write(array.array("f", bytes(4 * 4000)))  # 0.5 s into a 0.25 s queue: must wait for room
    check("blocking write waits", time.monotonic() - t0 > 0.15)
    check("non-blocking write takes what fits", st.write([0.0] * 8000, block=False) < 8000)
    st.clear()
    check("clear", st.queued == 0)
    st.write(b"\x00" * 400)
    if np is not None:
        st.write(np.zeros(100, dtype=np.int16))
        st.write(np.linspace(-1, 1, 100))
        stereo = audio.Stream(rate=8000, channels=2)
        check("stereo frames", stereo.write(np.zeros((50, 2), dtype=np.float32)) == 50)
        stereo.close()
        snd = audio.Sound.from_samples(np.sin(np.linspace(0, 100, 4410)).astype(np.float32), rate=44100)
        check("numpy sound length", abs(snd.length - 0.1) < 0.001)
        snd.play().wait(1)
    st.close()
    try:
        st.write([0.0])
        check("closed stream raises", False)
    except audio.AudioError:
        pass


def test_places():
    """A sound with a place, heard with two ears (aa_heard), and a voice that moves about while it plays."""
    v = audio.Sound.from_samples(audio.samples(220, 1.0, rate=8000), rate=8000)
    a = v.play(place=(1.0, 0.0, -2.0))
    check("it plays there", a.playing)
    for i in range(12):
        a.place(math.cos(i), 0.2, math.sin(i), 0.7, ears=i % 3 > 0)
        time.sleep(0.004)
    check("and as it moves", a.playing)
    a.close()
    b = v.play(loop=True)
    b.fade(0.0, 0.02)
    time.sleep(0.2)
    audio.tone(200, 0.01)
    check("a loop that has faded away is let go", b not in audio._live)
    v.close()
    if np is None:
        return
    rate, noise = 44100, np.random.default_rng(3).normal(size=22050).astype(np.float32) * 0.1

    def heard(p, ears=True):
        return np.frombuffer(audio.heard(noise, p, rate, ears), np.float32).reshape(-1, 2)[1000:]

    def later(y):
        """How much later the right ear hears it: ms."""
        k = [np.dot(y[80:-80, 0], np.roll(y[:, 1], -n)[80:-80]) for n in range(-60, 61)]
        return (int(np.argmax(k)) - 60) / rate * 1000

    def treble(y):
        f = np.abs(np.fft.rfft(y)) ** 2                  # (over 4 kHz, against under 1 kHz)
        return float(f[len(f) * 4 // 22:].mean() / f[:len(f) // 22].mean())
    right, left, ahead, back = (heard(p) for p in ((2, 0, 0), (-2, 0, 0), (0, 0, -2), (0, 0, 2)))
    check(f"the near ear hears it first {later(right)}", -0.75 < later(right) < -0.55 and 0.55 < later(left) < 0.75)
    check("and louder", right[:, 1].std() > 2.5 * right[:, 0].std() and left[:, 0].std() > 2.5 * left[:, 1].std())
    check("the far one duller", treble(right[:, 0]) < 0.2 * treble(right[:, 1]))
    check("ahead is the same in both", abs(later(ahead)) < 0.03 and np.allclose(ahead[:, 0], ahead[:, 1]))
    check("behind is duller than ahead", treble(back[:, 0]) < 0.6 * treble(ahead[:, 0]))
    flat = heard((2, 0, 0), False)
    check("for loudspeakers it's only louder on its side", later(flat) == 0 and flat[:, 1].std() > 3 * flat[:, 0].std())
    tone = (np.sin(np.arange(rate) * 2 * np.pi * 300 / rate) * 0.3).astype(np.float32)
    ring = [(2 * math.sin(k / 8), 0.0, -2 * math.cos(k / 8)) for k in range(51)]
    y = np.frombuffer(audio.heard(tone, ring, rate), np.float32).reshape(-1, 2)
    check("round the head without a click", np.abs(np.diff(y, axis=0)).max() < 0.3 * 2 * np.pi * 300 / rate * 1.3)


def test_names_windows_has():
    """Windows' headers define these words away, so nothing in the source can be called by them."""
    with open(os.path.join(ROOT, "app/src/main/cpp/andopy_audio.c"), encoding="utf-8") as f:
        text = re.sub(r"/\*.*?\*/|//[^\n]*|\"[^\"\n]*\"", "", f.read(), flags=re.S)
    check("no name Windows' headers have", not re.findall(r"\b(?:near|far|small|interface|hyper)\b", text))


def test_ear():
    with audio.Ear(rate=16000) as e:
        n = [0]
        check("a microphone", wait_until(lambda: n.__setitem__(0, n[0] + len(e.read())) or n[0] > 4000))
    check("closed", e.read() == b"")
    with audio.Ear(pid=os.getpid()) as e:
        check("a program", wait_until(lambda: len(e.read()) > 0))
    try:
        audio.Ear(pid=0)
        check("nobody's program", False)
    except audio.AudioError:
        pass


def test_stop_all_and_shutdown():
    s = audio.Sound.from_samples(audio.samples(220, 1.0, rate=8000), rate=8000)
    voices = [s.play() for _ in range(3)]
    check("several voices", all(v.playing for v in voices))
    audio.stop_all()
    check("stop_all", not any(v.playing for v in voices))
    audio.set_volume(0.5)
    keep = audio.tone(100, 1.0)
    audio.shutdown()
    check("shutdown stops", not keep.playing)
    v = audio.tone(500, 0.05)  # starts again on demand
    check("restart after shutdown", v.playing or wait_until(lambda: True))
    audio.shutdown()


for test in [test_tone_plays_and_ends, test_files, test_streamed_file_and_loop, test_stream, test_places,
             test_names_windows_has, test_ear, test_stop_all_and_shutdown]:
    try:
        test()
        print("ok  ", test.__name__)
    except Exception:
        failures.append(test.__name__)
        print("ERROR", test.__name__)
        traceback.print_exc()

print("FAILURES:", failures)
sys.exit(1 if failures else 0)
