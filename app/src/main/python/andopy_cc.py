"""Lets pip build C extensions on the device, with AndoC as the C compiler.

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
NO_CXX = "/system/bin/false"  # C++ is not supported: a C++ build fails at once instead of hanging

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

    ``LDSHARED`` links extensions as shared objects; the library folder holds libpython3.13.so, which
    Chaquopy's native libraries live next to. Paths are quoted because setuptools splits these
    variables with shlex.
    """
    q = shlex.quote
    return {
        "CC": q(andoc_path),
        "LDSHARED": "%s -shared -L%s" % (q(andoc_path), q(native_lib_dir)),
        "CXX": NO_CXX,
        "LDCXXSHARED": NO_CXX,
        "CFLAGS": "-I%s" % q(python_include),
        "ANDOC_RESOURCE_DIR": res_dir,
    }


def _android_app():
    """(native library folder, APK path, private files folder) of the running app."""
    from java import jclass  # Chaquopy's bridge to Android

    app = jclass("com.chaquo.python.Python").getPlatform().getApplication()
    info = app.getApplicationInfo()
    return str(info.nativeLibraryDir), str(info.sourceDir), str(app.getFilesDir().getAbsolutePath())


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
        native_dir, apk_path, files_dir = _android_app()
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


# ---- Building C for a program: andopy_cc.build() -----------------------------------------------

class CompileError(Exception):
    """The C code didn't compile or link; the message holds the compiler's errors."""


class Toolchain:
    """A C compiler that makes shared libraries, and where they are kept.

    cc: the compiler command (a list; empty: no compiler, only prebuilt libraries load). env: extra
    environment for it. cache: a folder libraries can be loaded from (on Android, private storage: the
    shared workspace can't hold loadable code). abi: the CPU type the libraries are for. version:
    changes when the compiler does (part of the cache key). kind: "command" (a gcc-style command line:
    AndoC, cc, gcc, clang) or "setuptools" (the platform's compiler through setuptools, MSVC on Windows).
    """

    def __init__(self, cc, env, cache, abi, version, kind="command"):
        self.cc = list(cc)
        self.env = dict(env)
        self.cache = cache
        self.abi = abi
        self.version = version
        self.kind = kind


_toolchain = None


def toolchain():
    """The C compiler here, or None (an exported app carries none). The result is remembered."""
    global _toolchain
    if _toolchain is None:
        _toolchain = _find_toolchain()
    return _toolchain or None


def _find_toolchain():
    if hasattr(sys, "getandroidapilevel"):
        abi = _ABI_OF_MACHINE.get(os.uname().machine, os.uname().machine)
        try:
            native_dir, apk_path, files_dir = _android_app()
        except Exception:
            return False
        cache = os.path.join(files_dir, "andoc-build")
        andoc = os.path.join(native_dir, COMPILER_LIB)
        if not os.path.isfile(andoc):
            return Toolchain([], {}, cache, abi, None)  # loads prebuilt libraries only
        try:
            res_dir = ensure_resources(apk_path, files_dir, abi)
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            raise CompileError("AndoC can't unpack its headers and libraries: %s" % e) from None
        tmp = os.path.join(cache, "tmp")
        os.makedirs(tmp, exist_ok=True)
        return Toolchain([andoc], {"ANDOC_RESOURCE_DIR": res_dir, "TMPDIR": tmp}, cache, abi,
                         "andoc-" + os.path.basename(res_dir))
    import platform

    abi = "%s-%s" % (sys.platform, platform.machine().lower())
    cache = os.environ.get("ANDOPY_CC_CACHE") or os.path.join(os.path.expanduser("~"), ".cache", "andopy", "cc")
    cmd = None
    if os.environ.get("ANDOPY_CC"):
        # Windows paths keep their backslashes; quotes around a path with spaces are dropped.
        windows = os.name == "nt"
        cmd = [a[1:-1] if windows and len(a) > 1 and a[0] == a[-1] == '"' else a
               for a in shlex.split(os.environ["ANDOPY_CC"], posix=not windows)]
        if (windows and os.path.basename(cmd[0]).lower().startswith("andoc")
                and not any(a.startswith("--target") for a in cmd)):
            cmd.append("--target=x86_64-windows")  # AndoC built for Windows still defaults to Linux output
    if cmd is None:
        # On a PC: the compiler Python's own extensions are built with (MSVC on Windows), through setuptools.
        try:
            cc = _setuptools_compiler()
            exe = getattr(cc, "compiler_so", None) or getattr(cc, "cc", None) or ""
            exe = exe[0] if isinstance(exe, (list, tuple)) and exe else exe
            return Toolchain(["setuptools"], {}, cache, abi, "%s-%s" % (cc.compiler_type, exe), kind="setuptools")
        except Exception:
            pass
        for name in ("cc", "gcc", "clang"):
            path = shutil.which(name)
            if path:
                cmd = [path]
                break
    if cmd is None:
        return Toolchain([], {}, cache, abi, None)
    try:
        st = os.stat(shutil.which(cmd[0]) or cmd[0])
        version = "%s-%d-%d" % (os.path.basename(cmd[0]), st.st_size, int(st.st_mtime))
    except OSError:
        version = cmd[0]
    return Toolchain(cmd, {}, cache, abi, version)


def _setuptools_compiler():
    """setuptools' C compiler for this platform, set up (raises when there is none, or no setuptools)."""
    try:
        from setuptools._distutils.ccompiler import new_compiler
        from setuptools._distutils.sysconfig import customize_compiler
    except ImportError:
        from distutils.ccompiler import new_compiler
        from distutils.sysconfig import customize_compiler
    cc = new_compiler()
    customize_compiler(cc)
    if cc.compiler_type == "msvc" and not getattr(cc, "initialized", True):
        cc.initialize()  # finds Visual Studio; raises when it isn't installed
    return cc


_MSVC_OPT = {"-O0": "/Od", "-O1": "/O1", "-O2": "/O2", "-O3": "/O2", "-Os": "/O1"}


def _build_with_setuptools(base, opt, flags, defines, include_dirs, libs, srcs, out, scratch, verbose):
    """Compiles and links with setuptools' compiler, collecting its messages for CompileError."""
    import subprocess
    import tempfile

    cc = _setuptools_compiler()
    msvc = cc.compiler_type == "msvc"
    messages = []

    def spawn(cmd, **kwargs):
        env = dict(os.environ)
        if getattr(cc, "_paths", None):
            env["PATH"] = cc._paths  # MSVC's tools
        if verbose:
            print("$ " + " ".join(cmd), file=sys.stderr)
        try:
            r = subprocess.run(list(cmd), env=env, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            raise CompileError("compiling %s took over 10 minutes" % base) from None
        text = (r.stdout + r.stderr).strip()
        if text:
            messages.append(text)
            if verbose:
                print(text, file=sys.stderr)
        if r.returncode != 0:
            raise CompileError("%s didn't compile:\n%s" % (base, "\n".join(messages) or "(exit code %d)" % r.returncode))

    cc.spawn = spawn
    pre = [_MSVC_OPT.get(opt, "/O2") if msvc else opt] + [str(f) for f in flags]
    if not msvc and sys.platform != "win32":
        pre.append("-fPIC")
    macros = [(k, None if v is None else str(v)) for k, v in (defines or {}).items()]
    os.makedirs(scratch, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as objdir:
        objs = cc.compile(srcs, output_dir=objdir, macros=macros,
                          include_dirs=[os.path.abspath(os.fspath(d)) for d in include_dirs], extra_preargs=pre)
        cc.link_shared_object(objs, out, libraries=list(libs) + ([] if msvc else ["m"]))


def _key(sources, options, abi):
    """A hash of everything that decides the library: the sources, the headers next to them, the options."""
    import hashlib

    h = hashlib.sha256()
    folders = []
    for path in sources:
        with open(path, "rb") as f:
            h.update(b"src\0" + os.path.basename(path).encode() + b"\0" + f.read())
        folder = os.path.dirname(path)
        if folder not in folders:
            folders.append(folder)
    for folder in folders:
        for name in sorted(os.listdir(folder)):
            if name.endswith((".h", ".inc")):
                with open(os.path.join(folder, name), "rb") as f:
                    h.update(b"hdr\0" + name.encode() + b"\0" + f.read())
    h.update(("\0".join(options) + "\0" + abi).encode())
    return h.hexdigest()[:16]


def _replace(src, dest):
    """Copies src to dest through a temporary file, so a half-written library is never loaded."""
    tmp = dest + ".tmp%d" % os.getpid()
    shutil.copyfile(src, tmp)
    os.replace(tmp, dest)


def _forget_others(folder, base, abi, keep):
    """Deletes earlier builds of the same library for the same CPU type (a loaded one stays usable until
    the program ends). Builds for other CPU types, from other phones, are kept for exported apps."""
    import re

    pattern = re.compile(r"%s-[0-9a-f]{16}-%s\.so$" % (re.escape(base), re.escape(abi)))
    try:
        for name in os.listdir(folder):
            if pattern.match(name) and name != keep:
                os.remove(os.path.join(folder, name))
    except OSError:
        pass


def build(*sources, name=None, opt="-O2", flags=(), defines=None, include_dirs=(), libs=(),
          prebuilt=True, verbose=False, _prebuilt_dir=None):
    """Compiles C source files into a shared library and loads it with ctypes. Returns a ctypes.CDLL.

        lib = andopy_cc.build("fastmath.c")
        lib.dot.restype = ctypes.c_double
        lib.dot.argtypes = [ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double), ctypes.c_int]

    Paths are relative to the working folder (the script's folder when it runs). On Andopy the compiler is
    AndoC, inside the app. A build is kept and reused until a source, a header next to one (.h, .inc),
    an option or the compiler changes, so only the first run pays for compiling.

    name: the library's name (default: the first source's). opt: optimization ("-O0" … "-O3").
    flags: more compiler options. defines: {"NAME": value or None} for -D. include_dirs, libs: -I and
    -l (libm is always linked).

    prebuilt: also keep a copy beside the sources, in __andoc__/, so an exported app (which has no
    compiler) can load it; an exported app runs on the same CPU type as the phone that built it.

    On a PC the compiler is the one named by ANDOPY_CC, else the one Python builds extensions with
    (through setuptools: gcc or clang, MSVC on Windows), else cc. With MSVC, only functions marked
    ANDOPY_EXPORT (a macro build() defines, empty elsewhere) can be called: write
    `ANDOPY_EXPORT double dot(...)` for code meant to run on Windows too.

    Raises CompileError with the compiler's messages when the code doesn't compile.
    """
    import ctypes
    import subprocess

    if not sources:
        raise ValueError("build() needs at least one C source file")
    srcs = []
    for s in sources:
        path = os.path.abspath(os.fspath(s))
        if not os.path.isfile(path):
            raise FileNotFoundError("no C source file at %s" % path)
        srcs.append(path)
    base = name or os.path.splitext(os.path.basename(srcs[0]))[0]
    base = "".join(c if c.isalnum() or c in "_-" else "_" for c in base) or "lib"
    defines = dict(defines or {})
    # Functions marked ANDOPY_EXPORT are visible in a Windows DLL (MSVC exports nothing unmarked).
    defines.setdefault("ANDOPY_EXPORT", "__declspec(dllexport)" if sys.platform == "win32" else "")
    before = [opt] + [str(f) for f in flags]
    for k, v in defines.items():
        before.append("-D%s" % k if v is None else "-D%s=%s" % (k, v))
    before += ["-I" + os.path.abspath(os.fspath(d)) for d in include_dirs]
    after = ["-l" + str(lib) for lib in libs] + ["-lm"]
    options = before + after

    tc = toolchain()
    if tc is None:
        raise CompileError("andopy_cc.build: can't find the app's storage")
    key = _key(srcs, options, tc.abi)
    filename = "%s-%s-%s.so" % (base, key, tc.abi)
    shipped_dir = _prebuilt_dir or os.path.join(os.path.dirname(srcs[0]), "__andoc__")
    shipped = os.path.join(shipped_dir, filename)
    os.makedirs(tc.cache, exist_ok=True)

    if not tc.cc:
        # No compiler (an exported app): use the library the IDE kept beside the sources.
        if not (prebuilt and os.path.isfile(shipped)):
            raise CompileError(
                "no C compiler here, and no prebuilt %s for this CPU (%s) in %s. Run the program once in "
                "Andopy on a phone of the same CPU type before exporting it." % (base, tc.abi, shipped_dir))
        cached = os.path.join(tc.cache, filename)
        if not os.path.isfile(cached):
            _replace(shipped, cached)
        return ctypes.CDLL(cached)

    cached = os.path.join(tc.cache, "%s-%s-%s.so" % (base, _key_with(key, tc.version), tc.abi))
    if not os.path.isfile(cached) and tc.kind == "setuptools":
        tmp = cached + ".build%d" % os.getpid()
        try:
            _build_with_setuptools(base, opt, flags, defines, include_dirs, libs, srcs, tmp,
                                   os.path.join(tc.cache, "tmp"), verbose)
        except CompileError:
            raise
        except Exception as e:  # setuptools' own CompileError, LinkError…
            raise CompileError("%s didn't compile: %s" % (base, e)) from None
        os.replace(tmp, cached)
        _forget_others(tc.cache, base, tc.abi, os.path.basename(cached))
    if not os.path.isfile(cached):
        tmp = cached + ".build%d" % os.getpid()
        args = ["-shared", "-fPIC"] + before + srcs + ["-o", tmp] + after
        if os.name == "nt":
            # Windows takes / too, and some compilers (AndoC among them) only split paths on /.
            args = [a.replace("\\", "/") for a in args]
        cmd = tc.cc + args
        env = dict(os.environ)
        env.update(tc.env)
        if verbose:
            print("$ " + " ".join(shlex.quote(c) for c in cmd), file=sys.stderr)
        try:
            r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            raise CompileError("compiling %s took over 10 minutes" % base) from None
        except OSError as e:
            raise CompileError("couldn't start the C compiler: %s" % e) from None
        out = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or not os.path.isfile(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise CompileError("%s didn't compile:\n%s" % (base, out or "(no messages; exit code %d)" % r.returncode))
        if verbose and out:
            print(out, file=sys.stderr)
        os.replace(tmp, cached)
        _forget_others(tc.cache, base, tc.abi, os.path.basename(cached))
    if prebuilt:
        try:
            if not os.path.isfile(shipped):
                os.makedirs(shipped_dir, exist_ok=True)
                _replace(cached, shipped)
                _forget_others(shipped_dir, base, tc.abi, filename)
        except OSError:
            pass  # a read-only folder: the program still runs, only exporting it would lack the library
    return ctypes.CDLL(cached)


def _key_with(key, version):
    import hashlib

    return hashlib.sha256((key + "\0" + str(version)).encode()).hexdigest()[:16]


def build_string(code, name="inline", **options):
    """Like build(), for C code in a string: build_string("int twice(int x) { return 2 * x; }").

    The code is written to name + ".c" in the cache folder (a source of its own, so #include "..."
    finds only system headers). The prebuilt copy for exported apps goes into __andoc__/ in the
    working folder (the script's folder). Returns a ctypes.CDLL.
    """
    import hashlib

    tc = toolchain()
    if tc is None:
        raise CompileError("andopy_cc.build_string: can't find the app's storage")
    folder = os.path.join(tc.cache, "src", hashlib.sha256(code.encode()).hexdigest()[:16])
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name + ".c")
    if not os.path.isfile(path):
        with open(path + ".tmp", "w") as f:
            f.write(code)
        os.replace(path + ".tmp", path)
    options.setdefault("_prebuilt_dir", os.path.join(os.getcwd(), "__andoc__"))
    return build(path, name=name, **options)
