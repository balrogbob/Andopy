"""procibattle's 3D noise in native code (andopy_noise.c, built into libandopy_voxel): planets, skies and the ground of
whole worlds are made several times as quickly, exactly the same, and on a thread of their own they leave the game its
time.

    import andopy_noise
    andopy_noise.use()          # from here on procibattle.space.Noise3 uses it (True), or can't here (False)

andopy_gui.maker.planet_view does this by itself.
"""
import ctypes

import numpy as np

_lib = None


class NoiseError(Exception):
    pass


def _load():
    global _lib
    if _lib is None:
        from andopy_gui import _platform
        lib = _platform.load_library("andopy_voxel", "ANDOPY_VOXEL_LIB", NoiseError)
        P = ctypes.c_void_p
        lib.an_noise3.restype, lib.an_noise3.argtypes = None, [P, P, P, ctypes.c_longlong, P]
        _lib = lib
    return _lib


def noise(perm, grad, p):
    """The noise at points p (..., 3), as procibattle.space.Noise3.noise."""
    p = np.ascontiguousarray(p, dtype=np.float64)
    out = np.empty(p.shape[:-1])
    _lib.an_noise3(perm.ctypes.data, grad.ctypes.data, p.ctypes.data, out.size, out.ctypes.data)
    return out if out.ndim else out[()]


def use(on=True):
    """Has procibattle use it (or, on=False, its own again); whether it does."""
    from procibattle.space import Noise3
    Noise3.native = None
    if on:
        try:
            _load()
            Noise3.native = staticmethod(noise)
        except (NoiseError, OSError, AttributeError):
            return False
    return on
