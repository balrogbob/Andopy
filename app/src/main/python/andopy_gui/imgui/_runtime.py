"""Loading Andopy's Dear ImGui library, and the helpers the generated bindings (_bindings.py) use."""

import ctypes
import os
import re
import sys
from ctypes import (POINTER, Structure, Union, byref, c_char_p, c_float, c_int, c_void_p, cast,
                    sizeof)


class ImGuiError(RuntimeError):
    """Dear ImGui reported a problem (usually a Begin/End mismatch), or isn't available."""


def _load():
    candidates = []
    if os.environ.get("ANDOPY_IMGUI_LIB"):
        candidates.append(os.environ["ANDOPY_IMGUI_LIB"])
    candidates.append("libandopy_imgui.so")
    if os.environ.get("ANDOPY_NATIVE_LIB_DIR"):
        candidates.append(os.path.join(os.environ["ANDOPY_NATIVE_LIB_DIR"], "libandopy_imgui.so"))
    errors = []
    for path in candidates:
        try:
            return ctypes.CDLL(path)
        except OSError as e:
            errors.append(str(e))
    raise ImGuiError("Andopy's Dear ImGui library isn't available: " + "; ".join(errors))


lib = _load()


def _missing(name):
    def f(*a):
        raise ImGuiError(f"{name} isn't in this build of Dear ImGui")
    return f


def _fn(name, restype, argtypes):
    f = getattr(lib, name, None)
    if f is None:
        return _missing(name)
    f.restype = restype
    f.argtypes = argtypes

    def call(*args):
        try:
            return f(*args)
        except ctypes.ArgumentError as e:
            raise _explain(name, argtypes, args, e, sys._getframe(1)) from None

    call.__name__ = name
    return call


_C_NAMES = {"c_float": "float", "c_double": "float", "c_int": "int", "c_uint": "int (ImU32: a color or flags)",
            "c_bool": "bool", "c_char_p": "str", "c_void_p": "an ImGui object or None", "c_size_t": "int",
            "c_short": "int", "c_ushort": "int", "c_byte": "int", "c_ubyte": "int"}


def _explain(name, argtypes, args, error, caller):
    """A TypeError that says which argument of which imgui function had the wrong type, and the signature."""
    m = re.match(r"argument (\d+): (.*)", str(error))
    n = int(m.group(1)) if m else 0
    want = got = ""
    if 0 < n <= len(argtypes):
        t = argtypes[n - 1]
        want = _C_NAMES.get(t.__name__, t.__name__)
    if 0 < n <= len(args):
        got = f"{type(args[n - 1]).__name__} {args[n - 1]!r}"
    func = caller.f_globals.get(caller.f_code.co_name)
    py = re.sub(r"^(Im[A-Za-z0-9]+)_", r"\1.", caller.f_code.co_name.lstrip("_"))
    sig = ""
    param = ""
    if callable(func):
        try:
            import inspect
            signature = inspect.signature(func)
            sig = str(signature)
            names = list(signature.parameters)
            if len(names) == len(argtypes) and 0 < n <= len(names):
                param = f" ({names[n - 1]})"
        except (TypeError, ValueError):
            pass
    doc = (getattr(func, "__doc__", None) or "").strip().splitlines()
    msg = f"{py}{sig}: argument {n}{param} should be {want or 'another type'}" + (f", got {got}" if got else "")
    if doc:
        msg += f"\nC++: {doc[0]}"
    if "flags" in sig:
        msg += "\n(Arguments follow Dear ImGui's current C++ order, which differs from old pyimgui in places.)"
    return TypeError(msg)


def _s(x):
    """str -> UTF-8 bytes for const char* arguments (None stays NULL)."""
    if x is None or isinstance(x, bytes):
        return x
    return str(x).encode("utf-8")


def _str(b):
    return None if b is None else b.decode("utf-8", "replace")


def _addr(x):
    """A struct (or None, or an int address) as a pointer argument."""
    if x is None:
        return None
    if isinstance(x, int):
        return x
    return ctypes.addressof(x)


def _contents(p):
    return p.contents if p else None


def _deref_property(raw):
    def get(self):
        p = getattr(self, raw)
        return p.contents if p else None

    def set_(self, value):
        setattr(self, raw, None if value is None else ctypes.pointer(value))
    return property(get, set_)


def snake(name):
    """A C++ name in snake_case, as the bindings name things: DisplaySize -> display_size."""
    name = name.replace("RGBto", "RgbTo").replace("HSVto", "HsvTo").replace("TTF", "Ttf")
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    return s.lower()


class _Struct(Structure):
    """Dear ImGui structs: snake_case fields; CamelCase (C++) names work too."""

    def __getattr__(self, name):
        if name[:1].isupper():
            return getattr(self, snake(name))
        raise AttributeError(f"{type(self).__name__} has no field {name!r}")

    def __setattr__(self, name, value):
        if name[:1].isupper():
            name = snake(name)
        elif not hasattr(type(self), name) and not name.startswith("_"):
            raise AttributeError(f"{type(self).__name__} has no field {name!r}")
        super().__setattr__(name, value)

    def __repr__(self):
        return f"<{type(self).__name__} at {ctypes.addressof(self):#x}>"


class ImVec2(Structure):
    _fields_ = [("x", c_float), ("y", c_float)]

    def __iter__(self):
        yield self.x
        yield self.y

    def __len__(self):
        return 2

    def __getitem__(self, i):
        return (self.x, self.y)[i]

    def __eq__(self, other):
        try:
            return tuple(self) == tuple(other)
        except TypeError:
            return NotImplemented

    def __add__(self, o):
        return ImVec2(self.x + o[0], self.y + o[1])

    def __sub__(self, o):
        return ImVec2(self.x - o[0], self.y - o[1])

    def __mul__(self, k):
        if isinstance(k, (int, float)):
            return ImVec2(self.x * k, self.y * k)
        return ImVec2(self.x * k[0], self.y * k[1])

    __rmul__ = __mul__

    def __repr__(self):
        return f"ImVec2({self.x:g}, {self.y:g})"


class ImVec4(Structure):
    _fields_ = [("x", c_float), ("y", c_float), ("z", c_float), ("w", c_float)]

    def __iter__(self):
        yield from (self.x, self.y, self.z, self.w)

    def __len__(self):
        return 4

    def __getitem__(self, i):
        return (self.x, self.y, self.z, self.w)[i]

    def __eq__(self, other):
        try:
            return tuple(self) == tuple(other)
        except TypeError:
            return NotImplemented

    def __repr__(self):
        return f"ImVec4({self.x:g}, {self.y:g}, {self.z:g}, {self.w:g})"


class ImVector(Structure):
    _fields_ = [("size", c_int), ("capacity", c_int), ("data", c_void_p)]

    def __len__(self):
        return self.size


class _StorageValue(Union):
    _fields_ = [("val_i", c_int), ("val_f", c_float), ("val_p", c_void_p)]


def _imvec2(v):
    if isinstance(v, ImVec2):
        return v
    x, y = v
    return ImVec2(x, y)


def _imvec4(v):
    if isinstance(v, ImVec4):
        return v
    x, y, z, w = v
    return ImVec4(x, y, z, w)


def _strlist(items):
    if items is None:
        return None, 0
    items = [_s(i) for i in items]
    arr = (c_char_p * max(1, len(items)))(*items)
    return arr, len(items)


def _in_array(values, ctype):
    """A sequence or numpy array as a C array of ctype (a numpy array of that type isn't copied)."""
    if values is None:
        return None, 0
    try:
        import numpy as np
        if isinstance(values, np.ndarray):
            want = {c_float: np.float32, ctypes.c_double: np.float64, c_int: np.int32}.get(ctype)
            if want is not None:
                a = np.ascontiguousarray(values, dtype=want).ravel()
                if not a.flags.writeable:
                    a = a.copy()
                if len(a) == 0:
                    return (ctype * 1)(), 0
                return (ctype * len(a)).from_buffer(a), len(a)
    except ImportError:
        pass
    values = list(values)
    return (ctype * max(1, len(values)))(*values), len(values)


def _vec_array(points, vec):
    """Points (sequence of pairs, or a numpy (n, 2) array) as a C array of ImVec2/ImVec4."""
    k = 2 if vec == "ImVec2" else 4
    if points is None:
        return None, 0
    try:
        import numpy as np
        if isinstance(points, np.ndarray):
            a = np.ascontiguousarray(points, dtype=np.float32).reshape(-1, k)
            buf = (c_float * a.size).from_buffer_copy(a.tobytes())
            return buf, len(a)
    except ImportError:
        pass
    flat = [float(c) for p in points for c in p]
    return (c_float * max(1, len(flat)))(*flat), len(flat) // k
