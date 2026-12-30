"""Moving pictures and sound small enough to send to a friend (andopy_film.c, built into libandopy_voxel).

    import andopy_film as film
    out = film.Out()                             # what one friend has seen so far
    data = out.pack(rgb)                         # a picture, uint8 (height, width, 3): bytes, or None if it's the same
    into = film.In(800, 480)                     # the friend's end, for pictures no bigger than that
    into.unpack(data); into.rgb                  # the picture as it is now; ValueError for what isn't one

    small = film.fit(bgra, 800, 480)             # a window's picture, made to fit
    text, step = film.pack_sound(samples, step)  # float32, one channel: four bits each
    samples = film.unpack_sound(data)

Only the squares of 16 by 16 pixels that have changed are sent, packed as a JPEG has them. What comes from somebody
else may be anything: it's a picture, a sound, or a ValueError. It all runs outside Python, so threads can share it.
"""
import ctypes

import numpy as np

BIGGEST = 200_000                                        # bytes of one packed picture
LONGEST = 24_000                                         # samples of one packed sound

_lib = None


class FilmError(Exception):
    """It can't be done here: there's no library for it."""


def _load():
    global _lib
    if _lib is None:
        from andopy_gui import _platform
        lib = _platform.load_library("andopy_voxel", "ANDOPY_VOXEL_LIB", FilmError)
        P, I = ctypes.c_void_p, ctypes.c_int
        for name, result, takes in (("af_pack", I, [P, P, I, I, I, I, P, P, I]), ("af_size", I, [P, I]),
                                    ("af_unpack", I, [P, I, P, I, I]), ("af_fit", None, [P, I, I, I, P, I, I]),
                                    ("af_pack_sound", I, [P, I, P, P]), ("af_unpack_sound", I, [P, I, P, I])):
            f = getattr(lib, name)
            f.restype, f.argtypes = result, takes
        _lib = lib
    return _lib


class Out:
    """What's sent to one friend. quality: as a JPEG's, 1 to 100; near: how far off a colour may be and not be sent."""

    def __init__(self, quality=55, near=5):
        self.quality, self.near, self.was, self._from = quality, near, None, ctypes.c_int(0)
        self.rest, self._room = False, np.empty(BIGGEST, np.uint8)

    def pack(self, rgb, most=BIGGEST):
        """What's changed, as bytes, `most` of them: when that's not all of it, the rest is in the next. None: nothing
        has."""
        rgb = np.ascontiguousarray(rgb, np.uint8)
        h, w = rgb.shape[:2]
        whole = self.was is None or self.was.shape != rgb.shape
        if whole:                                        # (as far from the picture as can be: it's all to be sent)
            self.was, self._from.value = (rgb ^ 0x80), 0
        n = _load().af_pack(rgb.ctypes.data, self.was.ctypes.data, w, h, self.quality, self.near,
                            ctypes.byref(self._from), self._room.ctypes.data, min(most, BIGGEST))
        self.rest = bool(n) and self._from.value != 0    # (there may be more of it)
        return self._room[:n].tobytes() if n else None


class In:
    """A friend's pictures as they come. rgb: the picture, or None before the first; count: how many there have been."""

    def __init__(self, wide, high):
        self.wide, self.high, self.rgb, self.count = wide, high, None, 0

    def unpack(self, data):
        lib, n = _load(), len(data)
        size = lib.af_size(data, n)
        w, h = size & 0xffff, size >> 16
        if size < 0 or not (16 <= w <= self.wide and 16 <= h <= self.high):
            raise ValueError("no picture")
        if self.rgb is None or self.rgb.shape != (h, w, 3):
            self.rgb = np.zeros((h, w, 3), np.uint8)
        if lib.af_unpack(data, n, self.rgb.ctypes.data, w, h) < 0:
            raise ValueError("no picture")
        self.count += 1


def fits(w, h, wide, high):
    """How big a picture is when it's made to fit: never bigger than it is."""
    k = min(1.0, wide / w, high / h)
    return max(1, int(w * k + 0.5)), max(1, int(h * k + 0.5))


def fit(bgra, wide, high, row=None, size=None):
    """A window's picture (height, width, 4), blue first, as (h, w, 3), red first, no bigger than that. Or bgra is the
    address of one, with its row's bytes and its size, (width, height)."""
    if size is None:
        bgra = np.ascontiguousarray(bgra, np.uint8)
        size, row, at = (bgra.shape[1], bgra.shape[0]), bgra.shape[1] * 4, bgra.ctypes.data
    else:
        at = bgra
    w, h = fits(*size, wide, high)
    out = np.empty((h, w, 3), np.uint8)
    _load().af_fit(at, size[0], size[1], row, out.ctypes.data, w, h)
    return out


def pack_sound(samples, step=0):
    """float32 samples as (bytes, step): step's for the next."""
    a, k = np.ascontiguousarray(samples, np.float32), ctypes.c_int(step)
    out = np.empty(4 + (len(a) + 1) // 2, np.uint8)
    n = _load().af_pack_sound(a.ctypes.data, len(a), ctypes.byref(k), out.ctypes.data)
    return out[:n].tobytes(), k.value


def unpack_sound(data):
    """Those as float32 samples again."""
    out = np.empty(LONGEST, np.float32)
    n = _load().af_unpack_sound(data, len(data), out.ctypes.data, LONGEST)
    if n < 0:
        raise ValueError("no sound")
    return out[:n]
