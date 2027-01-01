"""Builds the andopy-pc wheel from an Andopy checkout:

    pip install ./pc                 (or: python -m build pc  ->  a wheel for this platform and Python)

What goes in: Andopy's shared Python packages (app/src/main/python: those in andopy_pc.SHARED, such as andopy_gui
and the bundled procibattle; not its Android tkinter), the andopy_pc
package with Andopy's example programs and guides, the native libraries built from app/src/main/cpp (Dear ImGui, sound,
block worlds), and andopy_pc.cython.SHARED_MODULES compiled with Cython. Set ANDOPY_PC_NO_CYTHON=1 to leave
every module as Python.
"""

import os
import shutil
import sys

from setuptools import setup
from setuptools.command.build_ext import build_ext
from setuptools.dist import Distribution

PC = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(PC)
APP_PY = os.path.join(ROOT, "app", "src", "main", "python")
CPP = os.path.join(ROOT, "app", "src", "main", "cpp")
EXAMPLES = os.path.join(ROOT, "app", "src", "main", "assets", "examples")
SKILLS = os.path.join(ROOT, "app", "src", "main", "assets", "skills")
STAGE = os.path.join(PC, "build", "stage")

sys.path.insert(0, PC)
from andopy_pc import SHARED as EVERY, __version__, cython as cy, native  # noqa: E402

SHARED = [n for n in EVERY if os.path.isdir(os.path.join(APP_PY, n))]
SHARED_FILES = [n + ".py" for n in EVERY if n not in SHARED]


def _ignore(folder, names):
    return [n for n in names if n == "__pycache__" or n.endswith((".pyc", ".so", ".pyd", ".c"))]


def stage():
    """Copies everything that goes into the wheel into build/stage (Cython writes .c files there)."""
    if not os.path.isdir(APP_PY):
        sys.exit("andopy-pc is built from an Andopy checkout (app/src/main/python is missing)")
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE)
    for pkg in SHARED:
        shutil.copytree(os.path.join(APP_PY, pkg), os.path.join(STAGE, pkg), ignore=_ignore)
    for f in SHARED_FILES:
        shutil.copy2(os.path.join(APP_PY, f), STAGE)
    shutil.copytree(os.path.join(PC, "andopy_pc"), os.path.join(STAGE, "andopy_pc"), ignore=_ignore)
    os.makedirs(os.path.join(STAGE, "andopy_pc", "examples"))
    for name in os.listdir(EXAMPLES):
        if name.endswith(".py"):
            shutil.copy2(os.path.join(EXAMPLES, name), os.path.join(STAGE, "andopy_pc", "examples"))
    os.makedirs(os.path.join(STAGE, "andopy_pc", "skills"))         # (the hub's assistant reads them)
    for name in os.listdir(SKILLS):
        if name.endswith(".md"):
            shutil.copy2(os.path.join(SKILLS, name), os.path.join(STAGE, "andopy_pc", "skills"))
    # typed declarations for Cython's pure Python mode: pc/cython/<package>/<module>.pxd
    typed = os.path.join(PC, "cython")
    for folder, _, files in os.walk(typed):
        for name in files:
            if name.endswith(".pxd"):
                rel = os.path.relpath(os.path.join(folder, name), typed)
                dest = os.path.join(STAGE, rel)
                if os.path.isdir(os.path.dirname(dest)):
                    shutil.copy2(os.path.join(folder, name), dest)


def packages():
    out = []
    for folder, dirs, files in os.walk(STAGE):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        if "__init__.py" in files:
            out.append(os.path.relpath(folder, STAGE).replace(os.sep, "."))
    return sorted(out)


def extensions():
    if os.environ.get("ANDOPY_PC_NO_CYTHON") == "1":
        return []
    try:
        from Cython.Build import cythonize
    except ImportError:
        print("andopy-pc: Cython isn't installed, so every module stays Python", file=sys.stderr)
        return []
    from Cython.Compiler import Options
    from setuptools import Extension
    # gles.py defines its GL_* names through globals(): look such names up when the module runs
    Options.error_on_unknown_names = False
    exts = []
    for name in cy.SHARED_MODULES:
        path = os.path.join(STAGE, *name.split(".")) + ".py"
        if not os.path.exists(path):
            continue
        exts.append(Extension(name, [os.path.relpath(path, PC)]))
    out = []
    for ext in exts:
        # one at a time, so a module Cython can't compile stays Python instead of failing the build
        try:
            out.extend(cythonize([ext], language_level=3, quiet=True,
                                 compiler_directives={"binding": True, "embedsignature": True}))
        except Exception as e:
            print(f"andopy-pc: {ext.name} stays Python ({e})", file=sys.stderr)
    return out


class BuildExt(build_ext):
    """Builds the native libraries into andopy_pc/lib, then the Cython modules (each may fail alone)."""

    def run(self):
        lib_dir = os.path.join(self.build_lib, "andopy_pc", "lib")
        for name in native.LIBRARIES:
            print(f"andopy-pc: building {native.file_name(name)}")
            native.build(name, CPP, lib_dir)
        super().run()

    def build_extension(self, ext):
        try:
            super().build_extension(ext)
        except Exception as e:
            print(f"andopy-pc: {ext.name} stays Python (compiling failed: {e})", file=sys.stderr)


class PlatformDistribution(Distribution):
    """The wheel has native libraries even with no Cython modules: never a pure-Python wheel."""

    def has_ext_modules(self):
        return True


os.chdir(PC)
stage()
setup(
    version=__version__,
    package_dir={"": os.path.relpath(STAGE, PC)},
    packages=packages(),
    py_modules=[f[:-3] for f in SHARED_FILES],
    package_data={"procibattle": ["VERSION", "LICENSE"], "andopy_gui.hub": ["cards/*.png", "views/*.png"],
                  "andopy_pc": ["examples/*.py", "skills/*.md", "lib/*"]},
    ext_modules=extensions(),
    cmdclass={"build_ext": BuildExt},
    distclass=PlatformDistribution,
    zip_safe=False,
)
