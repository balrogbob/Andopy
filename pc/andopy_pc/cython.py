"""Cython in Andopy for PC: C speed for hot loops, written in Python.

Two kinds of code are compiled, and both stay plain Python files that Andopy runs on a phone as they are:

1. Andopy's own hot loops (SHARED_MODULES): pose matrices, level-of-detail clustering, GL call wrappers,
   cameras and touch handling. setup.py compiles them when the andopy-pc wheel is built. A typed .pxd
   file in pc/cython/ (same dotted path as the module) adds C types in Cython's "pure Python mode"
   without touching the .py; a module that Cython can't compile is left as Python.

2. Your own program: `andopy compile game.py` compiles it into __andopy_build__/ next to it, and
   `andopy run game.py` then runs the compiled version (until game.py changes). Plain Python gets faster
   by being compiled; for real C speed in a hot loop, give it types in pure Python mode:

       import cython                                  # on Andopy a stand-in: the code runs as Python

       @cython.cfunc
       @cython.locals(i=cython.int, total=cython.double)
       def separation(xs: list, ys: list) -> cython.double:
           total = 0.0
           for i in range(len(xs)):
               ...

   cython.compiled is True when it runs compiled.
"""

import hashlib
import json
import os
import shutil
import sys
import sysconfig
import tempfile

# Andopy's own modules compiled into wheels: the hot loops a profile of the three example games finds,
# plus procibattle's geometry core that every generator and level of detail goes through.
SHARED_MODULES = [
    "procibattle.mesh",          # matrices for every part of every pose, every frame; all geometry
    "procibattle.lod",           # vertex clustering for levels of detail (loading)
    "procibattle.noise",         # noise for terrain and textures
    "procibattle.nav",           # nav grids and paths
    "andopy_gui.procgen",        # Rig.matrices, drawing, effects, decals, weather
    "andopy_gui.touch",          # every finger event
    "andopy_gui.gl.gles",        # the wrappers around every GL call
]

BUILD_DIR = "__andopy_build__"


def _ext_suffix():
    return sysconfig.get_config_var("EXT_SUFFIX") or (".pyd" if sys.platform == "win32" else ".so")


def _source_hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read() + sys.version.encode()).hexdigest()


def compiled_shared():
    """The SHARED_MODULES that run compiled in this installation (found by file: importing them would
    start OpenGL, for andopy_gui.gl)."""
    import importlib.util
    out = []
    for name in SHARED_MODULES:
        top, *rest = name.split(".")
        try:
            spec = importlib.util.find_spec(top)
        except (ImportError, ValueError):
            continue
        if spec is None or not spec.submodule_search_locations:
            continue
        for folder in spec.submodule_search_locations:
            path = os.path.join(folder, *rest[:-1], rest[-1] + _ext_suffix()) if rest else None
            if path and os.path.exists(path):
                out.append(name)
                break
    return out


def _paths(script):
    folder = os.path.join(os.path.dirname(script), BUILD_DIR)
    stem = os.path.splitext(os.path.basename(script))[0]
    return folder, os.path.join(folder, stem + _ext_suffix()), os.path.join(folder, stem + ".json")


def compiled_module(script):
    """The compiled version of script, if `andopy compile` made one from its current source; else None."""
    _, lib, stamp = _paths(script)
    if not (os.path.exists(lib) and os.path.exists(stamp)):
        return None
    try:
        with open(stamp) as f:
            if json.load(f).get("source") != _source_hash(script):
                return None
    except (OSError, ValueError):
        return None
    return lib


_TUPLE = "_andopy_tuple"


def cython_friendly(source):
    """source with the Python that Cython rejects written another way, line for line (tracebacks keep
    their line numbers). Today one thing: a conditional expression choosing between tuple literals of
    different number types, `(1, 1, 1, 1) if hit else (0.6, 0.55, 0.5, 1)`, which Cython types as two
    incompatible C tuples; each such literal is passed through an untyped tuple() (the same value)."""
    import ast
    tree = ast.parse(source)
    spans = []
    for node in ast.walk(tree):
        if isinstance(node, ast.IfExp):
            for branch in (node.body, node.orelse):
                if isinstance(branch, ast.Tuple) and branch.elts:
                    spans.append((branch.lineno, branch.col_offset, branch.end_lineno, branch.end_col_offset))
    if not spans:
        return source
    lines = [line.encode("utf-8") for line in source.splitlines(keepends=True)]
    # from the end, so earlier offsets stay right (offsets are UTF-8 byte columns)
    edits = []
    for l0, c0, l1, c1 in spans:
        edits.append((l1, c1, b")"))
        edits.append((l0, c0, (_TUPLE + "(").encode()))
    for line, col, text in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        b = lines[line - 1]
        lines[line - 1] = b[:col] + text + b[col:]
    # declared at the very end (no line moves); run_compiled sets it before the program starts
    return b"".join(lines).decode("utf-8") + "\n%s = tuple\n" % _TUPLE


def compile_script(script, annotate=False):
    """Compiles a program with Cython into __andopy_build__/ next to it (as module __main__, so its
    `if __name__ == "__main__":` still runs). Returns the compiled file's path."""
    try:
        from Cython.Build import cythonize
    except ImportError:
        raise SystemExit("andopy compile needs Cython: pip install cython") from None
    try:
        from setuptools import Extension
    except ImportError:
        raise SystemExit("andopy compile needs setuptools: pip install setuptools") from None
    from setuptools.command.build_ext import build_ext
    from setuptools.dist import Distribution

    from Cython.Compiler import Options

    folder, lib, stamp = _paths(script)
    os.makedirs(folder, exist_ok=True)
    # the source Cython compiles: beside the build, line for line the program's own
    with open(script, encoding="utf-8") as f:
        source = cython_friendly(f.read())
    copy = os.path.join(folder, os.path.basename(script))
    with open(copy, "w", encoding="utf-8") as f:
        f.write(source)
    Options.error_on_unknown_names = False  # names a program makes through globals()
    tmp = tempfile.mkdtemp(prefix="andopy-compile-")
    try:
        ext = cythonize([Extension("__main__", [copy])], language_level=3, quiet=True,
                        build_dir=os.path.join(tmp, "c"), annotate=annotate,
                        compiler_directives={"binding": True})
        dist = Distribution({"ext_modules": ext})
        cmd = build_ext(dist)
        cmd.build_lib = os.path.join(tmp, "lib")
        cmd.build_temp = os.path.join(tmp, "obj")
        cmd.ensure_finalized()
        cmd.run()
        shutil.copy2(os.path.join(tmp, "lib", "__main__" + _ext_suffix()), lib)
        if annotate:
            for root, _, files in os.walk(os.path.join(tmp, "c")):
                for name in files:
                    if name.endswith(".html"):
                        shutil.copy2(os.path.join(root, name), os.path.splitext(lib)[0] + ".html")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    with open(stamp, "w") as f:
        json.dump({"source": _source_hash(script), "python": sys.version.split()[0]}, f)
    return lib


def run_compiled(lib, script):
    """Runs a compiled program as __main__ (its __file__ stays the .py, for finding files beside it)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("__main__", lib)
    module = importlib.util.module_from_spec(spec)
    module.__file__ = script
    module.__dict__[_TUPLE] = tuple
    sys.modules["__main__"] = module
    spec.loader.exec_module(module)
