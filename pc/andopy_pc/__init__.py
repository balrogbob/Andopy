"""Andopy for PC: Andopy's Python libraries (andopy_gui, andopy_audio, the bundled procibattle) on Windows,
macOS and Linux, so programs written in Andopy (the example games among them) run unchanged on a PC.

    pip install ./pc                      # from an Andopy checkout: builds the native libraries (and Cython)
    andopy run rts_skirmish.py            # or: python -m andopy_pc run rts_skirmish.py
    andopy examples                       # copies Andopy's example programs into ./andopy_examples

Without installing, from a checkout:  python pc/andopy.py run app/src/main/assets/examples/fps_crypt.py

What is different from Andopy on a phone:

- GL views are desktop windows (GLFW); the mouse is finger 0, keys and the wheel work, shaders written for
  OpenGL ES 3.0 run on desktop OpenGL (andopy_gui.gl._desktop).
- tkinter is the real Tk (Andopy's own tkinter, drawn with Android views, isn't used).
- The hot loops in procibattle and andopy_gui are compiled with Cython when the package is built
  (andopy_pc.cython lists them); the .py files stay the source, unchanged, on Android too.
"""

import importlib.machinery
import os
import sys

__version__ = "0.1.0"

HERE = os.path.dirname(os.path.abspath(__file__))
# the packages shared with Andopy's app (app/src/main/python; setup.py puts the same ones in the wheel)
SHARED = ("andopy_gui", "andopy_audio", "andopy_voxel", "andopy_surface", "andopy_belts", "andopy_texel",
          "andopy_noise", "andopy_film", "procibattle")


def checkout():
    """The Andopy checkout this package sits in (pc/andopy_pc), or None when it was installed."""
    root = os.path.dirname(os.path.dirname(HERE))
    if os.path.isdir(os.path.join(root, "app", "src", "main", "python", "andopy_gui")):
        return root
    return None


def python_dir():
    """Where the shared Python packages are: the checkout's app/src/main/python, or None (installed:
    they are next to this package in site-packages)."""
    root = checkout()
    return os.path.join(root, "app", "src", "main", "python") if root else None


def cpp_dir():
    root = checkout()
    return os.path.join(root, "app", "src", "main", "cpp") if root else None


def examples_dir():
    """Andopy's example programs (in the checkout, or shipped inside the package)."""
    root = checkout()
    if root:
        return os.path.join(root, "app", "src", "main", "assets", "examples")
    return os.path.join(HERE, "examples")


def native_dirs():
    """Folders holding ready-made native libraries: the package's own lib folder (in a wheel)."""
    lib = os.path.join(HERE, "lib")
    return [lib] if os.path.isdir(lib) else []


def ensure_library(name):
    """From a checkout: the native library name, built into the cache on first use. None when installed."""
    cpp = cpp_dir()
    if cpp is None:
        return None
    from andopy_pc import native
    return native.ensure(name, cpp)


class _SharedFinder:
    """Imports the shared packages from a checkout's app/src/main/python, and nothing else from there: its
    tkinter and turtle are Android's, and a PC has the real ones."""

    def __init__(self, path):
        self.path = path

    def find_spec(self, name, path=None, target=None):
        if name not in SHARED:
            return None
        return importlib.machinery.PathFinder.find_spec(name, [self.path])


def setup():
    """Makes the shared packages importable (from a checkout) and selects the desktop backend. Safe to call
    more than once. Installed packages need nothing: python game.py works as it is."""
    os.environ.setdefault("ANDOPY_BACKEND", "desktop")
    src = python_dir()
    if src and not any(isinstance(f, _SharedFinder) for f in sys.meta_path):
        sys.meta_path.insert(0, _SharedFinder(src))
