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

import ctypes
import io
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


def _exit_code(exc):
    code = exc.code
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    print(code, file=sys.stderr)
    return 1


def run_script(path, bridge, site_dir, home_dir, args=()):
    """Run the file at ``path`` as __main__. Returns the exit code."""
    _setup(bridge, site_dir, home_dir)
    path = os.path.abspath(str(path))
    script_dir = os.path.dirname(path)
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
        return _exit_code(e)
    except BaseException as e:
        _print_exception(e, path)
        return 1
    finally:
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
        code.interact(banner=banner, local=namespace, exitmsg="")
        return 0
    except SystemExit as e:
        return _exit_code(e)
    except BaseException as e:
        _print_exception(e)
        return 1
    finally:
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

    if args and args[0] == "install" and "--target" not in args and "-t" not in args:
        args = ["install", "--target", site_dir, "--upgrade"] + args[1:]

    sys.argv = ["pip"] + args
    try:
        from pip._internal.cli.main import main as pip_main
        return int(pip_main(args) or 0)
    except SystemExit as e:
        return _exit_code(e)
    except BaseException as e:
        _print_exception(e)
        return 1
    finally:
        _flush_std()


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
