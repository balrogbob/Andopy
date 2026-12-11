"""Lets packages installed with pip at runtime find their shared libraries.

Chaquopy's Android wheels put shared libraries that several packages use (libopenblas.so for numpy,
libgfortran.so, libjpeg.so for pillow, ...) in ``site-packages/chaquopy/lib``. Chaquopy loads them
itself for packages built into the APK, but not for packages pip installs into Andopy's own
site-packages, and the Android linker doesn't search that folder. So importing numpy fails with
``dlopen failed: library "libopenblas.so" not found``.

This module patches extension-module loading: when a library is missing, it loads it from a
``chaquopy/lib`` folder on sys.path (with its own missing dependencies, recursively) and tries again.
A library loaded by path satisfies later dependencies on the same name, on Android as on Linux.
"""

import ctypes
import os
import re
import sys
from importlib.machinery import ExtensionFileLoader

# Android: dlopen failed: library "libopenblas.so" not found
# glibc:   libopenblas.so: cannot open shared object file: No such file or directory
_MISSING = re.compile(r'library "([^"]+)" not found|([^\s:/]+\.so[^\s:]*): cannot open shared object file')

_loaded = {}  # library name -> ctypes handle, kept so they are never unloaded
_installed = False


def _missing_library(error):
    m = _MISSING.search(str(error))
    return (m.group(1) or m.group(2)) if m else None


def _find(name):
    for entry in sys.path:
        if not isinstance(entry, str) or not entry:
            continue
        path = os.path.join(entry, "chaquopy", "lib", name)
        if os.path.isfile(path):
            return path
    return None


def load_library(name, _depth=0):
    """Loads a shared library from a chaquopy/lib folder. Returns True if it is (now) loaded."""
    if name in _loaded:
        return True
    path = _find(name)
    if path is None or _depth > 32:
        return False
    while True:
        try:
            _loaded[name] = ctypes.CDLL(path, mode=getattr(ctypes, "RTLD_GLOBAL", 0))
            return True
        except OSError as e:
            dep = _missing_library(e)
            if not dep or dep == name or dep in _loaded or not load_library(dep, _depth + 1):
                raise


def install():
    """Patches extension-module loading. Safe to call more than once."""
    global _installed
    if _installed:
        return
    _installed = True
    original = ExtensionFileLoader.create_module

    def create_module(self, spec):
        tried = set()
        while True:
            try:
                return original(self, spec)
            except ImportError as e:
                name = _missing_library(e)
                if not name or name in tried:
                    raise
                tried.add(name)
                try:
                    if not load_library(name):
                        raise
                except OSError:
                    raise e from None

    ExtensionFileLoader.create_module = create_module
