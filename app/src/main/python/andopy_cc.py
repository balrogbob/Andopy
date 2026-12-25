"""Lets pip build C and C++ extensions on the device, with AndoC as the compiler.

Andopy's APK carries AndoC (libandoc.so, the compiler driver, in the app's native library folder) and
its resources (headers, the NDK's C library stubs and start files, Python's headers): assets/andoc/
res-<abi>.zip, one per CPU type, with a VERSION file. This module extracts those resources once per
version, and gives pip the environment that makes setuptools call AndoC.

An Android app cannot start a new Python process, so pip's PEP 517 build hooks, which pip normally runs
as `python _in_process.py`, run inside this process instead (see inprocess_hooks). Nothing here imports
Android modules at import time, so the host tests can import it.
"""

import contextlib
import os
import runpy
import shlex
import shutil
import sys
import tempfile
import zipfile

ASSET_DIR = "assets/andoc/"  # inside the APK
RESOURCE_MARKER = "ok"  # written last into an extracted resource folder
COMPILER_LIB = "libandoc.so"  # the AndoC driver, packaged as a native library (see CMakeLists.txt)
CXX_MODE = "--driver-mode=g++"  # makes the driver andoc++: the app carries it under one name only

# os.uname().machine on Android -> Chaquopy/Android ABI name
_ABI_OF_MACHINE = {"aarch64": "arm64-v8a", "x86_64": "x86_64"}


def _python_include_dir(res_dir):
    """Python's headers for this interpreter, shipped inside the resources."""
    return os.path.join(res_dir, "python", "include", "python%d.%d" % sys.version_info[:2])


def ensure_resources(apk_path, files_dir, abi):
    """Extracts AndoC's resources for ``abi`` from the APK, once per VERSION. Returns the folder.

    The folder is files_dir/andoc/<VERSION>/. It is extracted into a temporary folder first and
    renamed into place, so an interrupted extraction never leaves a folder that looks complete
    (the "ok" marker is written last). Folders of other versions are deleted.
    """
    base = os.path.join(files_dir, "andoc")
    os.makedirs(base, exist_ok=True)
    with zipfile.ZipFile(apk_path) as apk:
        version = apk.read(ASSET_DIR + "VERSION").decode("ascii").strip()
        if not version or "/" in version or version.startswith("."):
            raise ValueError("bad AndoC resource version %r" % version)
        member = ASSET_DIR + "res-%s.zip" % abi
        try:
            apk.getinfo(member)
        except KeyError:
            raise FileNotFoundError("AndoC has no resources for %s in this app" % abi)
        res_dir = os.path.join(base, version)
        # The marker names the ABI too: a folder extracted for another CPU type is replaced.
        stamp = "%s %s\n" % (version, abi)
        try:
            with open(os.path.join(res_dir, RESOURCE_MARKER)) as f:
                if f.read() == stamp:
                    return _prune(base, version, res_dir)
        except OSError:
            pass

        tmp = tempfile.mkdtemp(prefix=".extract-", dir=base)
        try:
            # Extract the inner zip to a file first: ZipFile needs seeking, and it can be large.
            inner = apk.extract(member, path=tmp)
            with zipfile.ZipFile(inner) as res_zip:
                res_zip.extractall(os.path.join(tmp, "res"))
            os.remove(inner)
            tree = os.path.join(tmp, "res")
            with open(os.path.join(tree, RESOURCE_MARKER), "w") as f:
                f.write(stamp)
            if os.path.isdir(res_dir):
                shutil.rmtree(res_dir)
            os.rename(tree, res_dir)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return _prune(base, version, res_dir)


def _prune(base, keep, res_dir):
    """Deletes the resources of other AndoC versions. Returns ``res_dir``."""
    for name in os.listdir(base):
        path = os.path.join(base, name)
        if name != keep and not name.startswith(".") and os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
    return res_dir


def compiler_env(andoc_path, res_dir, native_lib_dir, python_include):
    """Environment variables that make setuptools/distutils compile with AndoC.

    ``CXX`` is the same program as ``CC``, as the C++ compiler (andoc++). ``LDSHARED`` and ``LDCXXSHARED`` link
    extensions as shared objects; the library folder holds libpython3.13.so, which
    Chaquopy's native libraries live next to. Paths are quoted because setuptools splits these
    variables with shlex.

    CYTHON_CCOMPLEX: Cython turns C's complex numbers off below Android 8 (API 26), where the C library lacks
    some of their functions. AndoC brings those itself.
    """
    q = shlex.quote
    cc = q(andoc_path)
    cxx = "%s %s" % (cc, CXX_MODE)
    link = " -shared -L" + q(native_lib_dir)
    return {
        "CC": cc,
        "LDSHARED": cc + link,
        "CXX": cxx,
        "LDCXXSHARED": cxx + link,
        "CFLAGS": "-I%s -DCYTHON_CCOMPLEX=1" % q(python_include),
        "ANDOC_RESOURCE_DIR": res_dir,
    }


def android_setup():
    """The compiler environment for pip on this device, or None if AndoC is not available.

    None keeps pip to ready-built wheels only, as before. Errors are reported, not raised, so a
    broken resource never stops the app from installing wheels.
    """
    if not hasattr(sys, "getandroidapilevel"):
        return None
    abi = _ABI_OF_MACHINE.get(os.uname().machine)
    if abi is None:
        return None
    try:
        from java import jclass  # Chaquopy's bridge to Android

        app = jclass("com.chaquo.python.Python").getPlatform().getApplication()
        info = app.getApplicationInfo()
        native_dir = str(info.nativeLibraryDir)
        apk_path = str(info.sourceDir)
        files_dir = str(app.getFilesDir().getAbsolutePath())
    except Exception as e:
        print("AndoC: cannot find the app (%s)" % e, file=sys.stderr)
        return None

    andoc = os.path.join(native_dir, COMPILER_LIB)
    if not os.path.isfile(andoc):
        return None
    try:
        res_dir = ensure_resources(apk_path, files_dir, abi)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print("AndoC: cannot unpack its resources (%s); only wheels can be installed" % e, file=sys.stderr)
        return None
    python_include = _python_include_dir(res_dir)
    if not os.path.isdir(python_include):
        print("AndoC: this Python's headers are missing from the resources", file=sys.stderr)
        return None
    return compiler_env(andoc, res_dir, native_dir, python_include)


# ---- Running pip's build commands in this process ---------------------------------------------

def _run_hook(script, hook_args, cwd, extra_environ):
    """Runs pip's pyproject_hooks helper (_in_process.py) in this process.

    It is executed the way a subprocess would run it: its environment variables (the build backend
    name and path) are set for the call, the working folder is the project, and sys.argv holds its
    arguments. All of that is restored afterwards.
    """
    saved_env = dict(os.environ)
    saved_argv = list(sys.argv)
    saved_path = list(sys.path)
    saved_cwd = os.getcwd()
    try:
        os.environ.update(extra_environ or {})
        if cwd:
            os.chdir(cwd)
        sys.argv = [script] + list(hook_args)
        runpy.run_path(script, run_name="__main__")
    finally:
        sys.argv = saved_argv
        sys.path[:] = saved_path
        os.chdir(saved_cwd)
        os.environ.clear()
        os.environ.update(saved_env)


def _run_python(cmd, cwd, extra_environ):
    """Runs ``sys.executable -u -c CODE ...`` or ``sys.executable SCRIPT ...`` in this process.

    pip's legacy path (a project without pyproject.toml) runs setup.py this way.
    """
    args = list(cmd[1:])
    if args[:1] == ["-u"]:
        args = args[1:]
    saved = (dict(os.environ), list(sys.argv), list(sys.path), os.getcwd())
    try:
        os.environ.update(extra_environ or {})
        if cwd:
            os.chdir(cwd)
        if args[:1] == ["-c"]:
            code = args[1]
            sys.argv = ["-c"] + args[2:]
            exec(compile(code, "<string>", "exec"), {"__name__": "__main__", "__builtins__": __builtins__})
        elif args:
            sys.argv = args
            runpy.run_path(args[0], run_name="__main__")
        else:
            raise RuntimeError("no Python command to run")
    finally:
        sys.argv = saved[1]
        sys.path[:] = saved[2]
        os.chdir(saved[3])
        os.environ.clear()
        os.environ.update(saved[0])


@contextlib.contextmanager
def inprocess_hooks():
    """Makes pip run its build commands for Python in this process instead of a new one.

    pip's build calls go through pip._internal.utils.subprocess.call_subprocess, which runner_with_spinner_message
    looks up at call time, so replacing that one module attribute covers every build hook. Other commands
    (git, ...) still run as subprocesses. A failing build raises pip's InstallationSubprocessError, as
    a failed subprocess would.
    """
    from pip._internal.exceptions import InstallationSubprocessError
    from pip._internal.utils import subprocess as pip_subprocess

    original = pip_subprocess.call_subprocess

    def call(cmd, *args, **kwargs):
        cmd = [str(c) for c in cmd]
        if not cmd or cmd[0] != sys.executable:
            return original(cmd, *args, **kwargs)
        cwd = kwargs.get("cwd")
        extra = kwargs.get("extra_environ")
        desc = kwargs.get("command_desc", "build")
        try:
            if len(cmd) == 4 and os.path.basename(cmd[1]) == "_in_process.py":
                _run_hook(cmd[1], cmd[2:], cwd, extra)
            else:
                _run_python(cmd, cwd, extra)
            return None
        except SystemExit as e:
            if e.code in (None, 0):
                return None
            print(e.code, file=sys.stderr)
            code = 1
        except Exception:
            import traceback

            traceback.print_exc()
            code = 1
        raise InstallationSubprocessError(command_description=desc, exit_code=code, output_lines=None)

    pip_subprocess.call_subprocess = call
    try:
        yield
    finally:
        pip_subprocess.call_subprocess = original
