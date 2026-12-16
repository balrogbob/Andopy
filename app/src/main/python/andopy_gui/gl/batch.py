"""Draw batching in native code: one call from Python draws a whole list of meshes, or every part of a model,
where a Python loop would make several ctypes calls per mesh (the cost that made busy scenes sluggish on a
phone).

    from andopy_gui.gl import batch
    if batch.available():
        batch.draw_list(vaos, indices, transforms, transform_loc)        # chunk meshes
        batch.draw_parts(vaos, indices, base, poses, locals_, pv, eye, ambient, transforms, locs)

The loops live in libandopy_voxel (andopy_draw.c), which links no GL: it is handed the addresses of the GL
functions andopy_gui.gl.gles already has, on Android and on a PC alike. available() is False when that library
can't be loaded; callers keep a Python loop for that case.
"""

import ctypes

import numpy as np

_lib = None
_tried = False
_GL = ("glUniform3fv", "glUniform4fv", "glUniformMatrix4fv", "glBindVertexArray", "glDrawElements")


def _load():
    global _lib, _tried
    if _tried:
        return _lib
    _tried = True
    try:
        from andopy_gui import _platform
        from andopy_gui.gl import gles
        lib = _platform.load_library("andopy_voxel", "ANDOPY_VOXEL_LIB")
        P, I = ctypes.c_void_p, ctypes.c_int
        lib.adr_init.restype, lib.adr_init.argtypes = I, [ctypes.POINTER(P), I]
        lib.adr_draw_list.restype, lib.adr_draw_list.argtypes = I, [I, P, P, P, I]
        lib.adr_draw_parts.restype, lib.adr_draw_parts.argtypes = I, [I, P, P, P, P, P, P, P, P, P, P]
        procs = (P * len(_GL))(*[ctypes.cast(gles._raw[n], P).value for n in _GL])
        if lib.adr_init(procs, len(_GL)):
            _lib = lib
    except (OSError, AttributeError, KeyError, ImportError):
        _lib = None
    return _lib


def available():
    """Whether native batching can be used (the library loaded and has the GL functions)."""
    return _load() is not None


def _p(a, dtype):
    """A pointer to a as a contiguous array of dtype; keeps the array alive in _keep."""
    a = np.ascontiguousarray(a, dtype=dtype)
    _keep.append(a)
    return a.ctypes.data


_keep = []


def draw_list(vaos, indices, transforms=None, transform_loc=-1):
    """Draws meshes: for each, sets the vec3[3] uniform at transform_loc to its 9 floats (if transform_loc >= 0),
    binds its vertex array and draws indices[i] unsigned-int indices as triangles. Returns how many it drew."""
    lib = _load()
    n = len(vaos)
    if not n:
        return 0
    try:
        return lib.adr_draw_list(n, _p(vaos, np.uint32), _p(indices, np.int32),
                                 _p(transforms, np.float32) if transforms is not None else None, int(transform_loc))
    finally:
        _keep.clear()


def draw_parts(vaos, indices, base, poses, locals_, pv, eye, ambient, transforms, locs):
    """Draws a model's parts: part i placed by base @ poses[i] @ locals_[i] (4 x 4 matrices), with model_view
    = pv @ that and the camera (eye), sun and fog (ambient, 4 x 4) moved into the part's own space, as
    stb_voxel_render's model shaders want them. locs: uniform locations of model_view, camera_pos, ambient and
    transform (-1 skips). Parts with vao 0 are skipped. Returns how many it drew."""
    lib = _load()
    n = len(vaos)
    if not n:
        return 0
    try:
        return lib.adr_draw_parts(n, _p(vaos, np.uint32), _p(indices, np.int32), _p(base, np.float32),
                                  _p(poses, np.float32), _p(locals_, np.float32), _p(pv, np.float32),
                                  _p(np.asarray(eye, np.float32)[:3], np.float32), _p(ambient, np.float32),
                                  _p(transforms, np.float32), _p(locs, np.int32))
    finally:
        _keep.clear()
