"""OpenGL ES 3.0 for Python: every function and constant, called straight into the driver with ctypes.

    from andopy_gui.gl.gles import *
    glClearColor(0.1, 0.2, 0.3, 1.0)
    glClear(GL_COLOR_BUFFER_BIT)

Names match the C API (as in PyOpenGL). Pointer arguments take numpy arrays, bytes, bytearray,
array.array, ctypes objects, an int (an offset, e.g. for glVertexAttribPointer with a bound buffer) or
None. A few functions that are awkward from Python also take friendlier arguments, like PyOpenGL:

    buf = glGenBuffers()                          # one name (or glGenBuffers(3) -> list)
    glBufferData(GL_ARRAY_BUFFER, vertices, GL_STATIC_DRAW)   # size taken from the array
    glShaderSource(shader, source_text)
    glGetShaderiv(shader, GL_COMPILE_STATUS)      # -> int
    glGetShaderInfoLog(shader)                    # -> str
    glGetUniformLocation(program, "u_mvp")
    glUniformMatrix4fv(loc, 1, GL_FALSE, matrix)  # numpy 4x4 float32 (row-major: pass GL_TRUE)
    glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE)        # -> bytes

GL calls need a current context: draw between a view's begin and end (andopy_gui.gl.GLView), on the
thread that owns the loop.
"""

import ctypes
import os
import sys

from andopy_gui import _platform
from andopy_gui.gl import _gles3

__all__ = []  # filled below with every gl* function and GL_* constant


class GLError(RuntimeError):
    """An OpenGL error reported by check_error(), or OpenGL not being available."""


_DESKTOP = _platform.desktop()   # GL from a GLFW context on a PC (andopy_gui.gl._desktop)


def _load():
    if _DESKTOP:
        from andopy_gui.gl import _desktop
        _desktop.context()
        return None
    names = []
    if os.environ.get("ANDOPY_GLES_LIB"):
        names.append(os.environ["ANDOPY_GLES_LIB"])
    names += ["libGLESv3.so", "libGLESv2.so.2", "libGLESv2.so"]
    errors = []
    for name in names:
        try:
            return ctypes.CDLL(name)
        except OSError as e:
            errors.append(str(e))
    raise ImportError("OpenGL ES isn't available: " + "; ".join(errors))


_lib = _load()


class _Pointer:
    """ctypes argument type for any pointer: arrays, buffers, offsets, None."""

    @classmethod
    def from_param(cls, value):
        if value is None:
            return None
        if isinstance(value, int):
            return ctypes.c_void_p(value)
        if isinstance(value, (ctypes.c_void_p, ctypes.c_char_p)):
            return value
        if isinstance(value, ctypes.Array):
            return ctypes.cast(value, ctypes.c_void_p)
        if isinstance(value, (ctypes._SimpleCData, ctypes.Structure)):
            return ctypes.byref(value)
        if isinstance(value, ctypes._Pointer) or type(value).__name__ == "CArgObject":
            return value
        if isinstance(value, str):
            return ctypes.c_char_p(value.encode("utf-8"))
        if isinstance(value, bytes):
            return ctypes.c_char_p(value)
        if type(value).__module__.startswith("numpy"):
            import numpy as np
            if not value.flags["C_CONTIGUOUS"]:
                raise ValueError("numpy arrays passed to GL must be contiguous (use np.ascontiguousarray)")
            return value.ctypes.data_as(ctypes.c_void_p)
        try:
            view = memoryview(value)
        except TypeError:
            raise TypeError(f"can't pass {type(value).__name__} as a GL pointer") from None
        if view.readonly:
            return ctypes.c_char_p(view.tobytes())
        return (ctypes.c_char * view.nbytes).from_buffer(value)


class _String:
    @classmethod
    def from_param(cls, value):
        if value is None or isinstance(value, bytes):
            return value
        return str(value).encode("utf-8")


_TYPES = {
    "u": ctypes.c_uint32, "i": ctypes.c_int32, "f": ctypes.c_float, "b": ctypes.c_ubyte,
    "B": ctypes.c_ubyte, "c": ctypes.c_byte, "h": ctypes.c_short, "H": ctypes.c_ushort,
    "l": ctypes.c_ssize_t, "q": ctypes.c_int64, "Q": ctypes.c_uint64, "y": ctypes.c_void_p,
    "p": _Pointer, "s": _String,
}
_RETURNS = dict(_TYPES, v=None, S=ctypes.c_char_p, p=ctypes.c_void_p, s=ctypes.c_char_p)

_g = globals()


def _desktop_fn(name, ret, args):
    """A GL function from the desktop context's driver, or None if it has none."""
    from andopy_gui.gl import _desktop
    addr = _desktop.proc_address(name)
    if not addr:
        return None
    factory = ctypes.WINFUNCTYPE if sys.platform == "win32" else ctypes.CFUNCTYPE
    fn = factory(_RETURNS[ret], *[_TYPES[a] for a in args])(addr)
    fn.__name__ = name
    return fn


# OpenGL ES names whose desktop OpenGL 3.3 versions take doubles
_DESKTOP_DOUBLES = {"glClearDepthf": ("glClearDepth", "v", "d"), "glDepthRangef": ("glDepthRange", "v", "dd")}
_TYPES["d"] = ctypes.c_double

for _name, _ret, _args in _gles3.COMMANDS:
    if _DESKTOP:
        _fn = _desktop_fn(_name, _ret, _args)
        if _fn is None and _name in _DESKTOP_DOUBLES:
            _fn = _desktop_fn(*_DESKTOP_DOUBLES[_name])
        if _fn is None:
            continue  # not in this driver
        _g[_name] = _fn
        __all__.append(_name)
        continue
    try:
        _fn = getattr(_lib, _name)
    except AttributeError:
        continue  # not in this driver
    _fn.restype = _RETURNS[_ret]
    _fn.argtypes = [_TYPES[a] for a in _args]
    _g[_name] = _fn
    __all__.append(_name)
for _name, _value in _gles3.ENUMS.items():
    _g[_name] = _value
    __all__.append(_name)

_raw = {name: _g[name] for name in list(__all__) if name.startswith("gl")}


def _export(fn):
    _g[fn.__name__] = fn
    if fn.__name__ not in __all__:
        __all__.append(fn.__name__)
    return fn


# --------------------------------------------------------------------------- friendlier versions

def _gen(raw_name):
    raw = _raw[raw_name]

    def gen(n=1):
        ids = (ctypes.c_uint32 * n)()
        raw(n, ids)
        return ids[0] if n == 1 else list(ids)

    gen.__name__ = raw_name
    gen.__doc__ = f"{raw_name}(n=1): a new name, or a list of n names."
    return _export(gen)


def _delete(raw_name):
    raw = _raw[raw_name]

    def delete(n_or_ids, ids=None):
        if ids is None:
            ids = [n_or_ids] if isinstance(n_or_ids, int) else list(n_or_ids)
        elif isinstance(ids, int):
            ids = [ids]
        arr = (ctypes.c_uint32 * len(ids))(*ids)
        raw(len(ids), arr)

    delete.__name__ = raw_name
    delete.__doc__ = f"{raw_name}(ids) or {raw_name}(n, ids): deletes names (one int or a list)."
    return _export(delete)


for _kind in ("Buffers", "Textures", "Framebuffers", "Renderbuffers", "VertexArrays", "Queries",
              "Samplers", "TransformFeedbacks"):
    if "glGen" + _kind in _raw:
        _gen("glGen" + _kind)
        _delete("glDelete" + _kind)


def _nbytes(data):
    if data is None:
        return 0
    if hasattr(data, "nbytes"):
        return int(data.nbytes)
    if isinstance(data, ctypes.Array) or isinstance(data, ctypes._SimpleCData):
        return ctypes.sizeof(data)
    return memoryview(data).nbytes


@_export
def glBufferData(target, size_or_data, data=None, usage=None):
    """glBufferData(target, data, usage), size from data; or the C form (target, size, data, usage)."""
    if usage is None:
        usage, data = data, size_or_data
        size = _nbytes(data)
    else:
        size = size_or_data if size_or_data is not None else _nbytes(data)
    _raw["glBufferData"](target, size, data, usage)


@_export
def glBufferSubData(target, offset, size_or_data, data=None):
    """glBufferSubData(target, offset, data); or the C form (target, offset, size, data)."""
    if data is None:
        data, size = size_or_data, _nbytes(size_or_data)
    else:
        size = size_or_data
    _raw["glBufferSubData"](target, offset, size, data)


def _desktop_glsl(parts):
    """GLSL ES 3.00 (and 1.00) shaders, as desktop OpenGL compiles them."""
    from andopy_gui.gl import _desktop
    ctx = _desktop.context()
    if ctx.api == "es":
        return parts
    text = "".join(p if isinstance(p, str) else bytes(p).decode("utf-8") for p in parts)
    lines = text.split("\n")
    glsl100 = ("#version 330 core\n#define attribute in\n#define texture2D texture\n"
               "#define textureCube texture\n#define ANDOPY_GLSL100")
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        if stripped.startswith("#version"):
            words = stripped.split()
            if len(words) >= 3 and words[2] == "es" and words[1] == "300":
                lines[i] = ctx.glsl
            elif words[1:2] == ["100"]:
                lines[i] = glsl100
        else:
            # no #version: GLSL ES 1.00 (desktop OpenGL would read it as GLSL 1.10, without precision)
            lines.insert(0, glsl100)
        break
    out = "\n".join(lines)
    if "ANDOPY_GLSL100" in out:
        # GLSL ES 1.00: varyings and gl_FragColor in today's terms
        if "gl_Position" in out:
            out = out.replace("varying ", "out ")
        else:
            out = out.replace("varying ", "in ").replace("gl_FragColor", "andopy_FragColor")
            first_nl = out.index("ANDOPY_GLSL100") + len("ANDOPY_GLSL100")
            out = out[:first_nl] + "\nout vec4 andopy_FragColor;" + out[first_nl:]
    return [out]


def _bind_default_vao():
    """In a desktop core context, binds the vertex array that stands in for OpenGL ES's default one."""
    if _DESKTOP:
        from andopy_gui.gl import _desktop
        vao = _desktop.default_vao_for_current()
        if vao:
            _raw["glBindVertexArray"](vao)


if _DESKTOP and "glBindVertexArray" in _raw:
    @_export
    def glBindVertexArray(array):
        """glBindVertexArray(name); 0 binds the default vertex array (a real one in core contexts)."""
        if not array:
            from andopy_gui.gl import _desktop
            array = _desktop.default_vao_for_current()
        _raw["glBindVertexArray"](array)


@_export
def glShaderSource(shader, source, *rest):
    """glShaderSource(shader, text) or (shader, [texts]); the C form (shader, count, strings, lengths) too."""
    if rest:
        if isinstance(rest[0], (list, tuple)) or isinstance(rest[0], str):
            source = rest[0]
        else:
            return _raw["glShaderSource"](shader, source, *rest)
    parts = [source] if isinstance(source, (str, bytes)) else list(source)
    if _DESKTOP:
        parts = _desktop_glsl(parts)
    enc = [p.encode("utf-8") if isinstance(p, str) else bytes(p) for p in parts]
    strings = (ctypes.c_char_p * len(enc))(*enc)
    lengths = (ctypes.c_int32 * len(enc))(*[len(e) for e in enc])
    _raw["glShaderSource"](shader, len(enc), strings, lengths)


def _getiv(raw_name):
    raw = _raw[raw_name]

    def get(obj, pname, params=None):
        if params is not None:
            return raw(obj, pname, params)
        out = ctypes.c_int32(0)
        raw(obj, pname, ctypes.byref(out))
        return out.value

    get.__name__ = raw_name
    get.__doc__ = f"{raw_name}(object, pname) -> int."
    return _export(get)


for _n in ("glGetShaderiv", "glGetProgramiv", "glGetBufferParameteriv", "glGetRenderbufferParameteriv",
           "glGetTexParameteriv", "glGetQueryObjectuiv", "glGetQueryiv"):
    if _n in _raw:
        _getiv(_n)


def _infolog(raw_name, length_fn):
    raw = _raw[raw_name]

    def log(obj):
        n = length_fn(obj)
        if n <= 0:
            return ""
        buf = ctypes.create_string_buffer(n)
        raw(obj, n, None, buf)
        return buf.value.decode("utf-8", "replace")

    log.__name__ = raw_name
    log.__doc__ = f"{raw_name}(object) -> str."
    return _export(log)


_infolog("glGetShaderInfoLog", lambda s: _g["glGetShaderiv"](s, GL_INFO_LOG_LENGTH))
_infolog("glGetProgramInfoLog", lambda p: _g["glGetProgramiv"](p, GL_INFO_LOG_LENGTH))


@_export
def glGetString(name):
    """glGetString(name) -> str (or None)."""
    v = _raw["glGetString"](name)
    return v.decode("utf-8", "replace") if v else None


@_export
def glGetIntegerv(pname, params=None):
    """glGetIntegerv(pname) -> int; pass params (an array) for values with several numbers."""
    if params is not None:
        return _raw["glGetIntegerv"](pname, params)
    out = (ctypes.c_int32 * 4)()
    _raw["glGetIntegerv"](pname, out)
    return out[0]


@_export
def glGetFloatv(pname, params=None):
    """glGetFloatv(pname) -> float; pass params (an array) for values with several numbers."""
    if params is not None:
        return _raw["glGetFloatv"](pname, params)
    out = (ctypes.c_float * 16)()
    _raw["glGetFloatv"](pname, out)
    return out[0]


@_export
def glReadPixels(x, y, width, height, format, type, pixels=None):
    """glReadPixels(x, y, w, h, format, type) -> bytes (rows bottom-up); or fills pixels, like C."""
    if pixels is not None:
        return _raw["glReadPixels"](x, y, width, height, format, type, pixels)
    per = {GL_RGBA: 4, GL_RGB: 3, GL_RG: 2, GL_RED: 1, GL_ALPHA: 1}.get(format, 4)
    size = {GL_UNSIGNED_BYTE: 1, GL_FLOAT: 4, GL_UNSIGNED_SHORT: 2, GL_INT: 4, GL_UNSIGNED_INT: 4}.get(type, 1)
    buf = ctypes.create_string_buffer(width * height * per * size)
    _raw["glReadPixels"](x, y, width, height, format, type, buf)
    return buf.raw


def _uniform_matrix(raw_name, n):
    raw = _raw[raw_name]

    def um(location, count, transpose, value):
        if type(value).__module__.startswith("numpy"):
            import numpy as np
            value = np.ascontiguousarray(value, dtype=np.float32)
        elif not isinstance(value, (ctypes.Array, bytes, bytearray, memoryview)) and value is not None:
            flat = []
            stack = [value]
            while stack:
                item = stack.pop()
                if isinstance(item, (list, tuple)):
                    stack.extend(reversed(item))
                else:
                    flat.append(float(item))
            value = (ctypes.c_float * len(flat))(*flat)
        raw(location, count, transpose, value)

    um.__name__ = raw_name
    um.__doc__ = f"{raw_name}(location, count, transpose, value): value as numpy, nested lists or ctypes."
    return _export(um)


for _n in ("glUniformMatrix2fv", "glUniformMatrix3fv", "glUniformMatrix4fv"):
    _uniform_matrix(_n, int(_n[-3]))


def _uniform_vec(raw_name, ctype):
    raw = _raw[raw_name]

    def uv(location, count, value):
        if type(value).__module__.startswith("numpy"):
            import numpy as np
            value = np.ascontiguousarray(value, dtype=np.float32 if ctype is ctypes.c_float else np.int32)
        elif isinstance(value, (list, tuple)):
            flat = [x for v in value for x in (v if isinstance(v, (list, tuple)) else [v])]
            value = (ctype * len(flat))(*flat)
        raw(location, count, value)

    uv.__name__ = raw_name
    uv.__doc__ = f"{raw_name}(location, count, value): value as numpy, a list or ctypes."
    return _export(uv)


for _n in ("glUniform1fv", "glUniform2fv", "glUniform3fv", "glUniform4fv"):
    _uniform_vec(_n, ctypes.c_float)
for _n in ("glUniform1iv", "glUniform2iv", "glUniform3iv", "glUniform4iv"):
    _uniform_vec(_n, ctypes.c_int32)


@_export
def glDrawBuffers(n, bufs=None):
    """glDrawBuffers([GL_COLOR_ATTACHMENT0, ...]) or the C form (n, bufs)."""
    if bufs is None:
        bufs = list(n)
        n = len(bufs)
    if isinstance(bufs, (list, tuple)):
        bufs = (ctypes.c_uint32 * len(bufs))(*bufs)
    _raw["glDrawBuffers"](n, bufs)


_ERRORS = {0x0500: "GL_INVALID_ENUM", 0x0501: "GL_INVALID_VALUE", 0x0502: "GL_INVALID_OPERATION",
           0x0505: "GL_OUT_OF_MEMORY", 0x0506: "GL_INVALID_FRAMEBUFFER_OPERATION"}


@_export
def check_error(where=""):
    """Raises GLError if OpenGL recorded an error (glGetError), naming it."""
    err = _raw["glGetError"]()
    if err:
        raise GLError(f"{_ERRORS.get(err, hex(err))}" + (f" after {where}" if where else ""))


__all__.append("GLError")


def api():
    """The kind of OpenGL running: "es" (OpenGL ES 3.0: Andopy, or a PC whose driver offers it), "gl"
    (desktop compatibility profile) or "core" (desktop core profile, as on macOS)."""
    if not _DESKTOP:
        return "es"
    from andopy_gui.gl import _desktop
    return _desktop.api()


def shading_language():
    """The #version line shaders are compiled with in this context ("#version 300 es" on Andopy)."""
    if not _DESKTOP:
        return "#version 300 es"
    from andopy_gui.gl import _desktop
    return _desktop.context().glsl
