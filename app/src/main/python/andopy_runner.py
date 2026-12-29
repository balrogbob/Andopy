"""Glue between the Andopy console and the embedded Python interpreter.

The console (ConsoleActivity.kt) passes in a ``bridge`` object, implemented in
Kotlin by ConsoleBridge, with two methods:

* ``write(text: str, is_err: bool)`` shows text in the console.
* ``readLine(timeout_ms: int) -> str | None`` returns one line typed by the
  user (ending in "\\n"), "" at end of input, or None if nothing arrived
  within the timeout.

Each program runs in its own Android process, so this module can freely
replace sys.stdin/stdout/stderr, sys.argv and the working directory.
"""

import contextlib
import ctypes
import io
import json
import os
import runpy
import site
import sys
import threading
import traceback

_main_ident = None


class _ConsoleOut(io.TextIOBase):
    def __init__(self, bridge, is_err):
        self._bridge = bridge
        self._is_err = is_err

    @property
    def encoding(self):
        return "utf-8"

    @property
    def errors(self):
        return "strict"

    def writable(self):
        return True

    def isatty(self):
        return False

    def write(self, s):
        if not isinstance(s, str):
            raise TypeError("write() argument must be str, not " + type(s).__name__)
        if s:
            self._bridge.write(s, self._is_err)
        return len(s)

    def flush(self):
        pass


class _ConsoleIn(io.TextIOBase):
    def __init__(self, bridge):
        self._bridge = bridge
        self._eof = False

    @property
    def encoding(self):
        return "utf-8"

    def readable(self):
        return True

    def isatty(self):
        return False

    def readline(self, size=-1):
        if self._eof:
            return ""
        while True:
            # Poll with a short timeout so KeyboardInterrupt from the
            # console's Interrupt button is delivered while we wait.
            line = self._bridge.readLine(200)
            if line is not None:
                break
        line = str(line)
        if line == "":
            self._eof = True
        return line

    def read(self, size=-1):
        parts = []
        total = 0
        while size is None or size < 0 or total < size:
            line = self.readline()
            if not line:
                break
            parts.append(line)
            total += len(line)
        data = "".join(parts)
        if size is not None and size >= 0:
            data = data[:size]
        return data

    def __iter__(self):
        return self

    def __next__(self):
        line = self.readline()
        if not line:
            raise StopIteration
        return line


def _setup(bridge, site_dir, home_dir):
    global _main_ident
    _main_ident = threading.get_ident()

    # Never cache bytecode for user code: a file rewritten within the same second
    # could otherwise be imported from a stale .pyc, and it keeps __pycache__
    # folders out of the user's workspace.
    sys.dont_write_bytecode = True

    # Our own tkinter and turtle must win over any stdlib copies.
    here = os.path.dirname(os.path.abspath(__file__))
    if here in sys.path:
        sys.path.remove(here)
    sys.path.insert(0, here)

    sys.stdout = _ConsoleOut(bridge, False)
    sys.stderr = _ConsoleOut(bridge, True)
    sys.stdin = _ConsoleIn(bridge)

    if home_dir:
        os.environ["HOME"] = home_dir
    if site_dir:
        os.makedirs(site_dir, exist_ok=True)
        # addsitedir also processes .pth files of packages installed by pip.
        site.addsitedir(site_dir)
        os.environ["PYTHONUSERBASE"] = site_dir
    # Let pip-installed packages (numpy, ...) find shared libraries in site-packages/chaquopy/lib.
    import andopy_native
    andopy_native.install()


def _print_exception(exc, script_path=None):
    tb = exc.__traceback__
    if isinstance(exc, SyntaxError):
        tb = None
    elif script_path:
        # Hide the runpy frames above the user's script.
        t = tb
        while t is not None and t.tb_frame.f_code.co_filename != script_path:
            t = t.tb_next
        if t is not None:
            tb = t
    traceback.print_exception(type(exc), exc, tb)


def _note_missing(exc, path=None, folder=None):
    """Keeps what the program lacked, if that's what ended it, for the console to offer (see missing_packages)."""
    try:
        import andopy_missing
        andopy_missing.note(exc, path, folder)
    except Exception:
        pass  # (what went wrong has been said already)


def missing_packages():
    """What the program that ended needs from pip, separated by spaces: "" if that isn't what stopped it."""
    mod = sys.modules.get("andopy_missing")
    return " ".join(mod.packages()) if mod is not None else ""


def _exit_code(exc):
    code = exc.code
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    print(code, file=sys.stderr)
    return 1


def _stop_audio():
    """Stops a program's sound when it ends (the interpreter outlives it)."""
    mod = sys.modules.get("andopy_audio")
    if mod is not None:
        try:
            mod.shutdown()
        except Exception:
            pass


def run_script(path, bridge, site_dir, home_dir, args=(), work_dir=None):
    """Run the file at ``path`` as __main__. Returns the exit code.

    The working folder, also first on sys.path, is the script's own folder, or ``work_dir`` when
    given (the assistant's scratch scripts run there so the project's modules import).
    """
    _setup(bridge, site_dir, home_dir)
    path = os.path.abspath(str(path))
    script_dir = str(work_dir) if work_dir else os.path.dirname(path)
    sys.argv = [path] + [str(a) for a in args]
    sys.path.insert(0, script_dir)
    try:
        os.chdir(script_dir)
    except OSError:
        pass

    try:
        runpy.run_path(path, run_name="__main__")
        return 0
    except SystemExit as e:
        code = _exit_code(e)
        if code:
            _note_missing(e, path, script_dir)
        return code
    except BaseException as e:
        _print_exception(e, path)
        _note_missing(e, path, script_dir)
        return 1
    finally:
        _stop_audio()
        _flush_std()


def run_repl(bridge, site_dir, home_dir, work_dir=None):
    """Run an interactive Python console. Returns the exit code."""
    import code

    _setup(bridge, site_dir, home_dir)
    sys.argv = [""]
    if work_dir:
        sys.path.insert(0, str(work_dir))
        try:
            os.chdir(str(work_dir))
        except OSError:
            pass

    sys.ps1 = ">>> "
    sys.ps2 = "... "
    banner = "Python %s on Android\nType \"help\", \"copyright\", \"credits\" or \"license\" for more information." % sys.version
    namespace = {"__name__": "__main__", "__builtins__": __builtins__}
    try:
        console = code.InteractiveConsole(namespace)
        shown = console.showtraceback

        def showtraceback():
            exc = sys.exc_info()[1]
            shown()
            _note_missing(exc, None, work_dir and str(work_dir))

        console.showtraceback = showtraceback
        console.interact(banner=banner, exitmsg="")
        return 0
    except SystemExit as e:
        return _exit_code(e)
    except BaseException as e:
        _print_exception(e)
        return 1
    finally:
        _stop_audio()
        _flush_std()


def run_pip(args, bridge, site_dir, home_dir, cache_dir):
    """Run pip with the given arguments. Returns the exit code.

    ``install`` is redirected into the app's own site-packages directory.
    """
    _setup(bridge, site_dir, home_dir)
    args = [str(a) for a in args]

    os.environ["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    os.environ["PIP_NO_INPUT"] = "1"
    os.environ["PIP_ROOT_USER_ACTION"] = "ignore"
    if cache_dir:
        os.environ["PIP_CACHE_DIR"] = str(cache_dir)
    import andopy_cc

    # Building from source runs the build in this process (andopy_cc.inprocess_hooks), with AndoC
    # as the C and C++ compiler. Without AndoC (or outside Android), install only wheels: pip then picks the
    # newest version that has a usable wheel, instead of trying to build the newest release.
    compiler = andopy_cc.android_setup()
    installing = bool(args) and args[0] in ("install", "download", "wheel")
    if compiler is None:
        os.environ.pop("PIP_PREFER_BINARY", None)
        os.environ["PIP_ONLY_BINARY"] = ":all:"
    else:
        os.environ.pop("PIP_ONLY_BINARY", None)
        os.environ["PIP_PREFER_BINARY"] = "1"  # ready wheels are still taken when they exist
        os.environ.update(compiler)
        if installing and "--no-build-isolation" not in args:
            # Isolation builds in a new environment, which needs a subprocess.
            args = [args[0], "--no-build-isolation"] + args[1:]

    if args and args[0] == "install" and "--target" not in args and "-t" not in args:
        args = ["install", "--target", site_dir, "--upgrade"] + args[1:]

    sys.argv = ["pip"] + args
    try:
        from pip._internal.cli.main import main as pip_main
        hooks = andopy_cc.inprocess_hooks() if compiler is not None else contextlib.nullcontext()
        if compiler is not None and installing:
            code = _ensure_build_tools(site_dir)
            if code != 0:
                raise SystemExit(code)
        with hooks:
            code = int(pip_main(args) or 0)
    except SystemExit as e:
        code = _exit_code(e)
    except BaseException as e:
        _print_exception(e)
        code = 1
    if code != 0 and installing:
        print(_PIP_HINT, file=sys.stderr)
    _flush_std()
    return code


_build_tools_checked = False
_MIN_SETUPTOOLS = (77,)


def _version_tuple(dist):
    """The installed version of a distribution as a tuple of its leading numbers, or () if unknown."""
    import importlib.metadata
    try:
        parts = importlib.metadata.version(dist).split(".")
    except Exception:
        return ()
    out = []
    for p in parts:
        digits = "".join(c for c in p if c.isdigit()) if p[:1].isdigit() else ""
        if not digits:
            break
        out.append(int(digits))
    return tuple(out)


def _ensure_build_tools(site_dir):
    """Installs setuptools and wheel into site_dir when they are missing: source builds need them.

    Done once per process. Returns pip's exit code (0 when nothing was needed or installing worked).
    """
    global _build_tools_checked
    if _build_tools_checked:
        return 0
    import importlib
    import importlib.util
    missing = [m for m in ("setuptools", "wheel") if importlib.util.find_spec(m) is None]
    # Current sdists need a recent setuptools (markupsafe needs 77+, for SPDX license fields).
    if "setuptools" not in missing and _version_tuple("setuptools") < _MIN_SETUPTOOLS:
        missing.append("setuptools")
    if missing:
        missing = ["setuptools>=%d" % _MIN_SETUPTOOLS[0] if m == "setuptools" else m for m in missing]
        print("Installing %s, needed to build C extensions..." % " and ".join(missing), file=sys.stderr)
        from pip._internal.cli.main import main as pip_main
        code = int(pip_main(["install", "--target", site_dir] + missing) or 0)
        importlib.invalidate_caches()
        if code != 0:
            return code
    _build_tools_checked = True
    return 0


_PIP_HINT = """
Note: Andopy installs ready-built packages (wheels) and, on Android, builds
packages written in C or C++ from source with AndoC (see the README, "Building C
and C++ extensions"). Pure Python packages work. Rust and Fortran code still need a
ready-built wheel: Chaquopy's package index has many popular ones (numpy, pandas,
pillow, ...), but not always for the latest version or for Python 3.13.
tkinter and Kivy cannot be installed: they need a desktop windowing system or
their own Android app bundle."""


def interrupt():
    """Raise KeyboardInterrupt in the thread running the user's program."""
    if _main_ident is None:
        return False
    ret = ctypes.pythonapi.PyThreadState_SetAsyncExc(
        ctypes.c_ulong(_main_ident), ctypes.py_object(KeyboardInterrupt))
    return ret == 1


def _flush_std():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass


# ---- Headless runs for the MCP server --------------------------------------------------------

_capture_lock = threading.Lock()


class _CaptureBridge:
    """A bridge that collects output in memory and reads stdin from a string."""

    def __init__(self, stdin_text, limit):
        self._stdin = io.StringIO(stdin_text or "")
        self._limit = limit
        self.out = []
        self.err = []
        self._sizes = [0, 0]
        self.truncated = False

    def write(self, text, is_err):
        i = 1 if is_err else 0
        room = self._limit - self._sizes[i]
        if room <= 0:
            self.truncated = True
            return
        if len(text) > room:
            text = text[:room]
            self.truncated = True
        (self.err if is_err else self.out).append(text)
        self._sizes[i] += len(text)

    def readLine(self, timeout_ms):
        return self._stdin.readline()  # "" means end of input


def _forget_modules(root_dir):
    """Unloads modules imported from the workspace, so edited files are re-imported."""
    if not root_dir:
        return
    root = os.path.realpath(str(root_dir)) + os.sep
    for name, module in list(sys.modules.items()):
        f = getattr(module, "__file__", None)
        if f and os.path.realpath(f).startswith(root):
            del sys.modules[name]


def run_capture(code, path, args, stdin_text, site_dir, home_dir, work_dir, root_dir, limit=200000):
    """Runs inline ``code`` or the script at ``path`` and returns a JSON string with
    exit_code, stdout, stderr and truncated. Runs are serialized because they share
    the interpreter's sys.stdout and working directory."""
    with _capture_lock:
        saved = (sys.stdout, sys.stderr, sys.stdin, list(sys.argv), list(sys.path), os.getcwd())
        bridge = _CaptureBridge(None if stdin_text is None else str(stdin_text), int(limit))
        exit_code = 0
        try:
            _setup(bridge, site_dir, home_dir)
            _forget_modules(root_dir)
            args = [str(a) for a in (args or [])]
            if path:
                path = os.path.abspath(str(path))
                exit_code = _exec(lambda: runpy.run_path(path, run_name="__main__"),
                                  [path] + args, os.path.dirname(path), path)
            else:
                source = str(code)
                filename = "<mcp>"
                def run_inline():
                    compiled = compile(source, filename, "exec")
                    namespace = {"__name__": "__main__", "__builtins__": __builtins__}
                    exec(compiled, namespace)
                exit_code = _exec(run_inline, ["-c"] + args, str(work_dir) if work_dir else None, filename)
        finally:
            _stop_audio()
            _flush_std()
            sys.stdout, sys.stderr, sys.stdin, sys.argv, sys.path[:], cwd = saved
            try:
                os.chdir(cwd)
            except OSError:
                pass
        return json.dumps({
            "exit_code": exit_code,
            "stdout": "".join(bridge.out),
            "stderr": "".join(bridge.err),
            "truncated": bridge.truncated,
        })


def _exec(run, argv, cwd, filename):
    sys.argv = argv
    if cwd:
        sys.path.insert(0, cwd)
        try:
            os.chdir(cwd)
        except OSError:
            pass
    try:
        run()
        return 0
    except SystemExit as e:
        return _exit_code(e)
    except BaseException as e:
        _print_exception(e, filename)
        return 1


def pip_capture(args, site_dir, home_dir, cache_dir, limit=200000):
    """Runs pip and returns JSON like run_capture."""
    with _capture_lock:
        saved = (sys.stdout, sys.stderr, sys.stdin, list(sys.argv))
        bridge = _CaptureBridge("", int(limit))
        try:
            exit_code = run_pip([str(a) for a in args], bridge, site_dir, home_dir, cache_dir)
        finally:
            sys.stdout, sys.stderr, sys.stdin, sys.argv = saved
        return json.dumps({
            "exit_code": exit_code,
            "stdout": "".join(bridge.out),
            "stderr": "".join(bridge.err),
            "truncated": bridge.truncated,
        })
