"""andopy_film: pictures and sound packed for a friend, and what strangers might send instead.

Run: python tests/film/test_film.py  (it builds the library with the system's C compiler, unless ANDOPY_VOXEL_LIB says where
one is)
"""
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

MAIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "app", "src", "main")
if not os.environ.get("ANDOPY_VOXEL_LIB"):
    LIB = os.path.join(tempfile.mkdtemp(prefix="andopy-film-"), "libandopy_voxel.so")
    subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-O2", "-fvisibility=hidden",
                    os.path.join(MAIN, "cpp", "andopy_film.c"), "-o", LIB, "-lm"], check=True)
    os.environ["ANDOPY_VOXEL_LIB"] = LIB
sys.path.insert(0, os.path.join(MAIN, "python"))
import andopy_film as film  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print("ok  " if cond else "FAIL", name, "" if cond else detail)
    if not cond:
        failures.append(name)


def scene(w, h, t=0.0):
    """Something like a window: soft colours, and hard edges."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.stack([128 + 100 * np.sin(x / 90 + 1), 128 + 90 * np.cos(y / 70), 90 + 60 * np.sin((x + y) / 120)], -1)
    a[h // 4:h // 4 + 20, w // 8:w // 2] = 250
    a[h // 4 + 6:h // 4 + 14:2, w // 8 + 5:w // 2 - 5:3] = 20
    x0 = int(20 + t * 60) % max(1, w - 40)
    a[h // 2:h // 2 + 30, x0:x0 + 30] = (230, 40, 30)
    return a.clip(0, 255).astype(np.uint8)


def off(a, b):
    return 10 * np.log10(255 ** 2 / max(1e-9, ((a.astype(float) - b) ** 2).mean()))


def pictures():
    for w, h in ((800, 480), (799, 451), (33, 17), (16, 16)):
        a, out, into = scene(w, h), film.Out(), film.In(800, 480)
        data = out.pack(a)
        into.unpack(data)
        check(f"{w} by {h} is itself again", into.rgb.shape == a.shape and off(a, into.rgb) > (29 if w > 40 else 20),
              off(a, into.rgb))
        check("and there's nothing more to say", out.pack(a) is None)
    a, out, into = scene(800, 480), film.Out(), film.In(800, 480)
    first = out.pack(a)
    into.unpack(first)
    b = scene(800, 480, 0.2)
    more = out.pack(b)
    into.unpack(more)
    check("only what's moved is sent", len(more) < len(first) / 8 and off(b, into.rgb) > 29, (len(first), len(more)))
    check("a little noise isn't", out.pack(np.clip(b.astype(int) + 3, 0, 255).astype(np.uint8)) is None)
    noise = np.random.default_rng(1).integers(0, 256, (480, 800, 3), np.uint8)
    n, big = 0, []
    while (data := out.pack(noise, 60_000)) is not None and n < 60:
        into.unpack(data)
        big.append(len(data))
        n += 1
    check("too much for one goes in several", 2 < n < 30 and max(big) <= 60_000 and np.abs(
        out.was.astype(int) - noise).max() <= 5, (n, big))
    flat, into = np.full((480, 800, 3), (200, 30, 90), np.uint8), film.In(800, 480)
    into.unpack(film.Out().pack(flat))
    check("a plain colour stays", np.abs(into.rgb.astype(int) - (200, 30, 90)).max() <= 5, into.rgb[0, 0])
    until = time.perf_counter()
    for i in range(20):
        film.Out().pack(b)
    spent = (time.perf_counter() - until) / 20
    data = film.Out().pack(b)
    until = time.perf_counter()
    for i in range(20):
        into.unpack(data)
    print(f"    a whole one, 800 by 480: {len(data)} bytes; packed in {spent * 1000:.1f} ms, "
          f"unpacked in {(time.perf_counter() - until) * 50:.1f} ms")


def nonsense():
    good, rng = film.Out().pack(scene(320, 200)), np.random.default_rng(7)
    into, said = film.In(800, 480), 0
    for data in (b"", b"\0" * 8, b"\xff" * 60, b"\0" * 5000, good[:40], b"\x20\x00\x20\x00" + good[4:]):
        try:
            into.unpack(data)
        except ValueError:
            said += 1
    check("what isn't a picture isn't taken for one", said == 6, said)
    for i in range(6000):
        if i % 3:
            a = np.frombuffer(good, np.uint8).copy()
            at = rng.integers(4, len(a), rng.integers(1, 6))
            a[at] = rng.integers(0, 256, len(at))
            data = a[:rng.integers(9, len(a))].tobytes()
        else:
            data = good[:4] + rng.integers(0, 256, rng.integers(5, 900), np.uint8).tobytes()
        try:
            into.unpack(data)
        except ValueError:
            pass
        try:
            film.unpack_sound(data[:rng.integers(0, 900)])
        except ValueError:
            pass
    check("and thousands that are nearly one do no harm", into.rgb.shape == (200, 320, 3))
    try:
        film.In(300, 200).unpack(good)
        check("one that's too big isn't taken", False)
    except ValueError:
        pass


def windows():
    a = np.zeros((1080, 1920, 4), np.uint8)
    a[:, :960, 0], a[:540, :, 2], a[..., 3] = 200, 100, 255
    b = film.fit(a, 800, 480)
    check("a window's made to fit", b.shape == (450, 800, 3), b.shape)
    check("red first, and the right way up", tuple(b[10, 10]) == (100, 0, 200) and tuple(b[440, 790]) == (0, 0, 0))
    row = np.zeros((50, 70, 4), np.uint8)
    row[:, :40] = 90
    c = film.fit(row.ctypes.data, 800, 480, 280, (40, 50))
    check("a small one stays as it is, from an address too", c.shape == (50, 40, 3) and (c == 90).all(), c.shape)
    y = np.arange(1000)[:, None, None] % 2 * 255
    d = film.fit(np.broadcast_to(y, (1000, 1000, 4)).astype(np.uint8), 100, 100)
    check("fine stripes are grey", np.abs(d.astype(int) - 128).max() <= 1, d[0, 0])


def sounds():
    t = np.arange(24000) / 24000
    a = (0.4 * np.sin(2 * np.pi * 440 * t) + 0.2 * np.sin(2 * np.pi * 1330 * t)).astype(np.float32)
    step, got, size = 0, [], 0
    for i in range(0, len(a), 961):
        data, step = film.pack_sound(a[i:i + 961], step)
        size += len(data)
        got.append(film.unpack_sound(data))
    b = np.concatenate(got)
    check("a sound is itself again", len(b) == len(a), (len(b), len(a)))
    check("and clean enough", 10 * np.log10((a ** 2).mean() / ((a - b) ** 2).mean()) > 25)
    check("in four bits a sample", size < 12200, size)
    data, _ = film.pack_sound(np.array([np.nan, 9.0, -9.0, np.inf], np.float32))
    check("whatever the samples are", np.isfinite(film.unpack_sound(data)).all())


if __name__ == "__main__":
    for f in (pictures, nonsense, windows, sounds):
        f()
    print(f"{len(failures)} failed" if failures else "all film tests passed")
    sys.exit(bool(failures))
