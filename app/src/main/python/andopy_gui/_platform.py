"""Where Andopy's Python libraries are running, and how their native libraries are found.

Andopy's libraries run in two places:

- "android": inside Andopy (or an app exported from it), where Kotlin draws the windows and GL views
  get their surfaces from Android through libandopy_gl (EGL). Tests on a desktop Linux use this backend
  too, with a stand-in for the Kotlin side and offscreen EGL surfaces (they set ANDOPY_GL_LIB).
- "desktop": a normal Python on Windows, macOS or Linux (Andopy for PC, the andopy-pc package), where GL
  views are GLFW windows and tkinter is the real Tk.

ANDOPY_BACKEND=android|desktop overrides the guess.
"""

import os
import sys

_backend = None


def on_android():
    """Whether this Python runs on Android."""
    return sys.platform == "android" or hasattr(sys, "getandroidapilevel")


def backend():
    """"android" or "desktop" (see the module docs)."""
    global _backend
    if _backend is None:
        forced = os.environ.get("ANDOPY_BACKEND", "").strip().lower()
        if forced in ("android", "desktop"):
            _backend = forced
        elif on_android() or os.environ.get("ANDOPY_GL_LIB"):
            _backend = "android"
        else:
            from andopy_gui import _core
            _backend = "android" if _core._test_bridge is not None else "desktop"
    return _backend


def desktop():
    return backend() == "desktop"


def _lib_names(name):
    if sys.platform == "win32":
        return [name + ".dll", "lib" + name + ".dll"]
    if sys.platform == "darwin":
        return ["lib" + name + ".dylib", "lib" + name + ".so"]
    return ["lib" + name + ".so"]


def library_dirs():
    """Folders searched for Andopy's native libraries on a desktop: $ANDOPY_NATIVE_LIB_DIR, then the
    andopy_pc package's (installed with pip, or built on first use from a checkout)."""
    dirs = []
    if os.environ.get("ANDOPY_NATIVE_LIB_DIR"):
        dirs.append(os.environ["ANDOPY_NATIVE_LIB_DIR"])
    if desktop():
        try:
            import andopy_pc
        except ImportError:
            pass
        else:
            dirs.extend(andopy_pc.native_dirs())
    return dirs


def library_candidates(name, env=None):
    """Paths or names to try, in order, for one of Andopy's native libraries (name without lib/.so):
    $<env>, then the name alone (already loaded, or on the linker's path), then library_dirs()."""
    out = []
    if env and os.environ.get(env):
        out.append(os.environ[env])
    if not desktop():
        out.append("lib" + name + ".so")
    for d in library_dirs():
        out.extend(os.path.join(d, n) for n in _lib_names(name))
    if desktop() and not any(os.path.exists(p) for p in out[1 if env and os.environ.get(env) else 0:]):
        # a checkout without built libraries: andopy_pc builds them now (needs a C/C++ compiler)
        try:
            import andopy_pc
        except ImportError:
            pass
        else:
            path = andopy_pc.ensure_library(name)
            if path:
                out.append(path)
    return out


def load_library(name, env=None, error=OSError):
    """ctypes.CDLL of one of Andopy's native libraries, or error(message) if none of the candidates load."""
    import ctypes
    errors = []
    for path in library_candidates(name, env):
        try:
            return ctypes.CDLL(path)
        except OSError as e:
            errors.append(str(e))
    raise error(f"Andopy's {name} library isn't available: " + ("; ".join(errors) or "not found"))
