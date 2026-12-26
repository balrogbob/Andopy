"""Tests building C and C++ extensions with pip, AndoC as the compiler, the way the device does it.

* AndoC is built from app/src/main/cpp/andoc with cc, out of tree (the submodule is not written to).
* The resources are extracted from a fake APK (assets/andoc/VERSION and res-<abi>.zip), by the same
  andopy_cc.ensure_resources the app uses: extraction is idempotent and re-runs when VERSION changes.
* pip builds a tiny project with a C extension, under andopy_cc.inprocess_hooks (the build hooks run in
  this process, as on Android). Popen is patched: starting the Python interpreter as a subprocess fails
  the test, and AndoC must have been run.
* The wheel is installed to a temp folder and the extension is imported.
* If network access works, markupsafe 3.0.4 (a real sdist with an optional C speedups module) is built too.

Run: python tests/andoc/test_andoc_pip.py   (needs cc; setuptools and wheel are installed if missing)
"""
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ANDOC_SRC = os.path.join(ROOT, "app", "src", "main", "cpp", "andoc")
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import andopy_cc  # noqa: E402
import build_andoc_rt  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or not detail else ": " + detail))
    if not ok:
        failures.append(name)


def fake_apk(path, version, abi, res_files):
    """An APK-like zip with AndoC's assets. ``res_files`` maps paths in the resource zip to bytes."""
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(res_files.items()):
            z.writestr(name, data)
    with zipfile.ZipFile(path, "w") as apk:
        apk.writestr("AndroidManifest.xml", "x")
        apk.writestr("assets/andoc/VERSION", version + "\n")
        apk.writestr("assets/andoc/res-%s.zip" % abi, inner.getvalue())


def resource_files(rt):
    """AndoC's include/ tree and its runtime archives (tools/build_andoc_rt.py), enough for a glibc host (the
    system headers are used too)."""
    files = {}
    for dirpath, _, names in os.walk(os.path.join(rt, "lib")):
        for n in names:
            p = os.path.join(dirpath, n)
            with open(p, "rb") as f:
                files[os.path.relpath(p, rt).replace(os.sep, "/")] = f.read()
    inc = os.path.join(ANDOC_SRC, "include")
    for dirpath, _, names in os.walk(inc):
        for n in names:
            p = os.path.join(dirpath, n)
            with open(p, "rb") as f:
                files["include/" + os.path.relpath(p, inc).replace(os.sep, "/")] = f.read()
    return files


def test_resources(work, files):
    apk = os.path.join(work, "app.apk")
    files_dir = os.path.join(work, "files")
    fake_apk(apk, "test-1", "x86_64", files)
    res = andopy_cc.ensure_resources(apk, files_dir, "x86_64")
    check("resources extracted", os.path.isfile(os.path.join(res, "include", "stddef.h")), res)
    check("resources marked ok", os.path.isfile(os.path.join(res, andopy_cc.RESOURCE_MARKER)))
    marker = os.path.join(res, "include", "stddef.h")
    mtime = os.stat(marker).st_mtime_ns
    res2 = andopy_cc.ensure_resources(apk, files_dir, "x86_64")
    check("second call reuses the folder", res2 == res and os.stat(marker).st_mtime_ns == mtime)

    fake_apk(apk, "test-2", "x86_64", files)
    res3 = andopy_cc.ensure_resources(apk, files_dir, "x86_64")
    check("new VERSION re-extracts", res3 != res and os.path.isfile(os.path.join(res3, "include", "stddef.h")))
    check("old VERSION folder removed", not os.path.exists(res))
    try:
        andopy_cc.ensure_resources(apk, files_dir, "arm64-v8a")
        check("missing ABI is an error", False)
    except FileNotFoundError:
        check("missing ABI is an error", True)
    return res3


def write_project(root):
    os.makedirs(root)
    with open(os.path.join(root, "pyproject.toml"), "w") as f:
        f.write('[build-system]\nrequires = ["setuptools>=61"]\nbuild-backend = "setuptools.build_meta"\n\n'
                '[project]\nname = "fastadd"\nversion = "0.1"\n')
    with open(os.path.join(root, "setup.py"), "w") as f:
        f.write("from setuptools import Extension, setup\n"
                "setup(ext_modules=[Extension('fastadd', ['fastadd.c'])])\n")
    with open(os.path.join(root, "fastadd.c"), "w") as f:
        f.write(
            "#include <Python.h>\n"
            "static PyObject *add(PyObject *s, PyObject *a) {\n"
            "    long x, y;\n"
            "    if (!PyArg_ParseTuple(a, \"ll\", &x, &y)) return NULL;\n"
            "    return PyLong_FromLong(x + y);\n"
            "}\n"
            "static PyMethodDef methods[] = {{\"add\", add, METH_VARARGS, \"\"}, {NULL, NULL, 0, NULL}};\n"
            "static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, \"fastadd\", NULL, -1, methods};\n"
            "PyMODINIT_FUNC PyInit_fastadd(void) { return PyModule_Create(&module); }\n")


class Guard:
    """Patches subprocess.Popen: starting this interpreter (a hook in a new process) fails the test."""

    def __init__(self, andoc):
        self.andoc = os.path.realpath(andoc)
        self.andoc_runs = 0
        self.python_runs = 0
        self._real = subprocess.Popen
        outer = self

        class Popen(self._real):
            def __init__(self, args, *a, **k):
                argv0 = args[0] if isinstance(args, (list, tuple)) else str(args).split()[0]
                real = os.path.realpath(str(argv0))
                if real == os.path.realpath(sys.executable):
                    outer.python_runs += 1
                    raise AssertionError("a build hook started a new Python process: %r" % (args,))
                if real == outer.andoc:
                    outer.andoc_runs += 1
                super().__init__(args, *a, **k)

        self.popen = Popen

    def __enter__(self):
        subprocess.Popen = self.popen
        return self

    def __exit__(self, *exc):
        subprocess.Popen = self._real


def ensure_build_tools(target):
    """Makes a modern setuptools and wheel importable first (the host's Debian copies are too old for
    markupsafe 3.0.4's SPDX license field, and do not match each other). Falls back to what is installed."""
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", target,
                        "setuptools>=77", "wheel>=0.45"], capture_output=True, text=True)
    if r.returncode != 0:
        print("note: could not install setuptools>=77 (%s); using the installed copy"
              % (r.stderr.strip().splitlines() or ["?"])[-1])
        return
    sys.path.insert(0, target)
    importlib.invalidate_caches()


def pip_wheel(args, env):
    """Runs pip's wheel command in this process with the AndoC environment and in-process hooks."""
    from pip._internal.cli.main import main as pip_main
    saved = dict(os.environ)
    try:
        os.environ.update(env)
        os.environ["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        os.environ["PIP_NO_INPUT"] = "1"
        with andopy_cc.inprocess_hooks():
            return int(pip_main(["wheel", "--no-build-isolation", "--no-deps"] + args) or 0)
    finally:
        os.environ.clear()
        os.environ.update(saved)


def import_check(wheel, code, work):
    """Installs the wheel to a folder and runs ``code`` in a new interpreter (outside the guard)."""
    target = os.path.join(work, "installed")
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-deps", "--no-index",
                    "--target", target, wheel], check=True)
    r = subprocess.run([sys.executable, "-c", code], env=dict(os.environ, PYTHONPATH=target),
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def compile_env(andoc, res):
    return andopy_cc.compiler_env(
        andoc, res,
        native_lib_dir=sysconfig.get_config_var("LIBDIR") or "/usr/lib",
        python_include=sysconfig.get_paths()["include"],
    )


def test_pip_build(work, andoc, res):
    proj = os.path.join(work, "fastadd")
    write_project(proj)
    wheels = os.path.join(work, "wheels")
    env = compile_env(andoc, res)
    env["ANDOC_RESOURCE_DIR"] = res
    with Guard(andoc) as guard:
        rc = pip_wheel(["-w", wheels, proj], env)
    check("pip wheel builds with AndoC (in-process hooks)", rc == 0, "exit %d" % rc)
    check("no build hook started Python as a subprocess", guard.python_runs == 0)
    check("AndoC compiled the extension", guard.andoc_runs > 0, "AndoC was not run")
    found = [f for f in os.listdir(wheels) if f.startswith("fastadd") and f.endswith(".whl")] if os.path.isdir(wheels) else []
    if not found:
        check("wheel produced", False)
        return
    whl = os.path.join(wheels, found[0])
    with zipfile.ZipFile(whl) as z:
        check("wheel contains the compiled extension", any(n.endswith(".so") for n in z.namelist()))
    ok, out = import_check(whl, "import fastadd, sys; assert fastadd.add(2, 40) == 42; print('ok')", work)
    check("fastadd imports and works", ok, out)


C23 = r"""
#include <Python.h>
#include <stdckdint.h>
#include <stdbit.h>
constexpr int MASK = 0b1010'1010;
static_assert(MASK == 170);
static PyObject *factorial(PyObject *s, PyObject *a) {      /* n! modulo m, in 512 bits */
    int n;
    unsigned long long m;
    if (!PyArg_ParseTuple(a, "iK", &n, &m)) return nullptr;
    unsigned _BitInt(512) f = 1;
    for (int i = 2; i <= n; i++) f *= i;
    return PyLong_FromUnsignedLongLong((unsigned long long)(f % m));
}
static PyObject *bits(PyObject *s, PyObject *a) {
    char out[64];
    int r;
    bool over = ckd_add(&r, 2147483647, 1);
    snprintf(out, sizeof out, "%b %d %d", (unsigned)MASK, (int)over, (int)stdc_count_ones(0xF0F0u));
    return PyUnicode_FromString(out);
}
static PyMethodDef methods[] = {{"factorial", factorial, METH_VARARGS, ""}, {"bits", bits, METH_NOARGS, ""}, {}};
static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "modern", nullptr, -1, methods};
PyMODINIT_FUNC PyInit_modern(void) { return PyModule_Create(&module); }
"""


def test_c23(work, andoc, res):
    """A C23 extension: _BitInt and the checked and bit headers, with AndoC's archives linked in."""
    env = dict(os.environ, **compile_env(andoc, res))
    src, out = os.path.join(work, "modern.c"), os.path.join(work, "modern.so")
    with open(src, "w") as f:
        f.write(C23)
    r = subprocess.run([andoc, "-std=c23", "-O2", "-shared", "-fPIC", *env["CFLAGS"].split(), "-o", out, src],
                       env=env, capture_output=True, text=True)
    check("C23 extension builds", r.returncode == 0, r.stderr)
    r = subprocess.run([sys.executable, "-c", "import modern, math; assert modern.factorial(90, 10**18 + 9) == "
                        "math.factorial(90) % (10**18 + 9); assert modern.bits() == '10101010 1 8', modern.bits()"],
                       env=dict(os.environ, PYTHONPATH=work), capture_output=True, text=True)
    check("C23 extension works", r.returncode == 0, r.stderr)


NUMBERS = r"""
#include <Python.h>
#include <complex.h>
#if !CYTHON_CCOMPLEX
#error Cython would do without complex numbers
#endif
int asm_add(int a, int b);                 /* in numbers_asm.S */
static PyObject *root(PyObject *s, PyObject *a) {
    Py_complex v;
    if (!PyArg_ParseTuple(a, "D", &v)) return NULL;
    double _Complex r = csqrt(CMPLX(v.real, v.imag)) * 2.0;
    return PyComplex_FromDoubles(creal(r), cimag(r));
}
static PyObject *add(PyObject *s, PyObject *a) {
    int x, y;
    if (!PyArg_ParseTuple(a, "ii", &x, &y)) return NULL;
    x = asm_add(x, y);
#if defined __x86_64__
    __asm__("incl %0" : "+r"(x) : : "cc");
#else
    __asm__("add %w0, %w0, 1" : "+r"(x));
#endif
    return PyLong_FromLong(x);
}
static PyMethodDef methods[] = {{"root", root, METH_VARARGS, ""}, {"add", add, METH_VARARGS, ""}, {NULL}};
static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "numbers_ext", NULL, -1, methods};
PyMODINIT_FUNC PyInit_numbers_ext(void) { return PyModule_Create(&module); }
"""

NUMBERS_ASM = """
    .text
    .globl asm_add
    .hidden asm_add
    .type asm_add, %function
asm_add:
#ifdef __x86_64__
    leal (%rdi, %rsi), %eax
#else
    add w0, w0, w1
#endif
    ret
    .size asm_add, . - asm_add
"""


def test_complex_and_asm(work, andoc, res):
    """An extension with complex numbers, an asm statement and an assembly file."""
    env = dict(os.environ, **compile_env(andoc, res))
    out = os.path.join(work, "numbers_ext.so")
    srcs = [os.path.join(work, "numbers_ext.c"), os.path.join(work, "numbers_asm.S")]
    for path, text in zip(srcs, (NUMBERS, NUMBERS_ASM)):
        with open(path, "w") as f:
            f.write(text)
    r = subprocess.run([andoc, "-O2", "-shared", "-fPIC", *env["CFLAGS"].split(), "-o", out, *srcs, "-lm"],
                       env=env, capture_output=True, text=True)
    check("extension with complex numbers and assembly builds", r.returncode == 0, r.stderr)
    r = subprocess.run([sys.executable, "-c", "import numbers_ext as n; assert n.root(-4) == 4j, n.root(-4); "
                        "assert n.add(20, 21) == 42, n.add(20, 21)"],
                       env=dict(os.environ, PYTHONPATH=work), capture_output=True, text=True)
    check("extension with complex numbers and assembly works", r.returncode == 0, r.stderr)


SIMD = r"""
#ifdef __aarch64__
#include <arm_neon.h>
static float dot(const float *a, const float *b, int n) {
    float32x4_t s = vdupq_n_f32(0);
    for (int i = 0; i < n; i += 4) s = vfmaq_f32(s, vld1q_f32(a + i), vld1q_f32(b + i));
    return vaddvq_f32(s);
}
#else
#include <immintrin.h>
static float dot(const float *a, const float *b, int n) {
    __m128 s = _mm_setzero_ps();
    for (int i = 0; i < n; i += 4) s = _mm_add_ps(s, _mm_mul_ps(_mm_loadu_ps(a + i), _mm_loadu_ps(b + i)));
    float r[4];
    _mm_storeu_ps(r, s);
    return r[0] + r[1] + r[2] + r[3];
}
__attribute__((target("avx2"))) __m256i twice(__m256i a) { return _mm256_add_epi32(a, a); }
#endif
#ifdef EXTENSION
#include <Python.h>
static PyObject *run(PyObject *s, PyObject *a) {
    float x[8] = {1, 2, 3, 4, 5, 6, 7, 8};
    return PyFloat_FromDouble(dot(x, x, 8));
}
static PyMethodDef methods[] = {{"run", run, METH_NOARGS, 0}, {0}};
static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "simd_ext", 0, -1, methods};
PyMODINIT_FUNC PyInit_simd_ext(void) { return PyModule_Create(&module); }
#else
float f(const float *a, const float *b) { return dot(a, b, 16); }
#endif
"""


def test_simd(work, andoc, res):
    """An extension with vector intrinsics; and its NEON half compiled for arm64 phones."""
    env = dict(os.environ, **compile_env(andoc, res))
    src, out = os.path.join(work, "simd_ext.c"), os.path.join(work, "simd_ext.so")
    with open(src, "w") as f:
        f.write(SIMD)
    r = subprocess.run([andoc, "-O2", "-shared", "-fPIC", "-DEXTENSION", *env["CFLAGS"].split(), "-o", out, src],
                       env=env, capture_output=True, text=True)
    check("extension with vector intrinsics builds", r.returncode == 0, r.stderr)
    r = subprocess.run([sys.executable, "-c", "import simd_ext as s; assert s.run() == 204, s.run()"],
                       env=dict(os.environ, PYTHONPATH=work), capture_output=True, text=True)
    check("extension with vector intrinsics works", r.returncode == 0, r.stderr)
    r = subprocess.run([andoc, "--target=aarch64-linux-android%d" % build_andoc_rt.API, "-O2", "-fPIC", "-ffreestanding",
                        "-c", "-o", os.path.join(work, "simd.o"), src], env=env, capture_output=True, text=True)
    check("NEON intrinsics compile for arm64 phones", r.returncode == 0, r.stderr)


CXX = r"""
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <algorithm>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>
struct Tally {
    std::map<std::string, int> counts;
    void add(const std::string &word) { ++counts[word]; }
    std::vector<std::string> top(size_t n) const {
        if (n > counts.size()) throw std::out_of_range("only " + std::to_string(counts.size()));
        std::vector<std::string> words;
        for (auto &[word, count] : counts) words.push_back(word);
        std::stable_sort(words.begin(), words.end(), [&](auto &a, auto &b) { return counts.at(a) > counts.at(b); });
        words.resize(n);
        return words;
    }
};
PYBIND11_MODULE(tally, m) {
    pybind11::class_<Tally>(m, "Tally").def(pybind11::init<>()).def("add", &Tally::add).def("top", &Tally::top);
}
"""

CXX_CHECK = """
import tally
t = tally.Tally()
for w in "b a c a b a".split(): t.add(w)
assert t.top(2) == ["a", "b"], t.top(2)
try:
    t.top(9)
except IndexError as e:
    assert str(e) == "only 3", e
else:
    raise AssertionError("no exception")
"""


def test_cxx(work, andoc, res):
    """A C++ extension made with pybind11 (templates, the standard library, an exception), through pip."""
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--target", os.path.join(work, "tools"),
                        "pybind11==3.1.0"], capture_output=True, text=True)
    if r.returncode != 0:
        print("SKIP the C++ extension (no pybind11: %s)" % (r.stderr.strip().splitlines() or ["?"])[-1])
        return
    importlib.invalidate_caches()
    proj, wheels = os.path.join(work, "tally"), os.path.join(work, "wheels-cxx")
    os.makedirs(proj)
    for name, text in (
            ("pyproject.toml", '[build-system]\nrequires = ["setuptools", "pybind11"]\nbuild-backend = '
                               '"setuptools.build_meta"\n[project]\nname = "tally"\nversion = "1"\n'),
            ("setup.py", "import pybind11\nfrom setuptools import Extension, setup\nsetup(ext_modules=[Extension("
                         "'tally', ['tally.cpp'], include_dirs=[pybind11.get_include()], language='c++')])\n"),
            ("tally.cpp", CXX)):
        with open(os.path.join(proj, name), "w") as f:
            f.write(text)
    with Guard(andoc) as guard:
        rc = pip_wheel(["-w", wheels, proj], compile_env(andoc, res))
    check("C++ extension builds with AndoC", rc == 0 and guard.andoc_runs > 1, "exit %d" % rc)
    check("no build hook started Python as a subprocess", guard.python_runs == 0)
    if rc == 0:
        ok, out = import_check(os.path.join(wheels, os.listdir(wheels)[0]), CXX_CHECK, work)
        check("C++ extension works", ok, out)


def test_real_sdist(work, andoc, res):
    dl = os.path.join(work, "dl")
    r = subprocess.run([sys.executable, "-m", "pip", "download", "--quiet", "--no-binary", ":all:", "--no-deps",
                        "-d", dl, "markupsafe==3.0.4"], capture_output=True, text=True, timeout=300)
    sdists = [f for f in os.listdir(dl)] if os.path.isdir(dl) else []
    if r.returncode != 0 or not sdists:
        print("SKIP markupsafe sdist (no network: %s)" % (r.stderr.strip().splitlines() or ["?"])[-1])
        return
    wheels = os.path.join(work, "wheels-real")
    env = compile_env(andoc, res)
    env["ANDOC_RESOURCE_DIR"] = res
    with Guard(andoc) as guard:
        rc = pip_wheel(["-w", wheels, os.path.join(dl, sdists[0])], env)
    check("markupsafe sdist builds with AndoC", rc == 0, "exit %d" % rc)
    found = [f for f in os.listdir(wheels) if f.startswith("markupsafe")] if os.path.isdir(wheels) else []
    if found:
        whl = os.path.join(wheels, found[0])
        with zipfile.ZipFile(whl) as z:
            check("markupsafe speedups extension built", any("_speedups" in n and n.endswith(".so") for n in z.namelist()))
        ok, out = import_check(whl, "import markupsafe, markupsafe._speedups as s; "
                               "assert str(markupsafe.escape('<a&\"b>')) == '&lt;a&amp;&#34;b&gt;'; print('ok')", work)
        check("markupsafe C speedups import and work", ok, out)
    check("no build hook started Python as a subprocess", guard.python_runs == 0)


def main():
    if sys.platform.startswith("win"):
        print("SKIP: host test needs a Unix host")
        return 0
    work = tempfile.mkdtemp(prefix="andoc-pip-")
    try:
        ensure_build_tools(os.path.join(work, "tools"))
        andoc = build_andoc_rt.compiler(work)
        rt = build_andoc_rt.build(os.path.join(work, "rt"), gnu=True, exe=andoc)
        for arch in build_andoc_rt.ARCHES:
            check("runtime archives for " + arch, all(os.path.getsize(os.path.join(rt, "lib", arch, f)) > 10000
                                                      for f in ("libandoc_rt.a", "libandoc_c23.a", "libandocxx.a")))
        res = test_resources(work, resource_files(rt))
        test_pip_build(work, andoc, res)
        test_c23(work, andoc, res)
        test_complex_and_asm(work, andoc, res)
        test_simd(work, andoc, res)
        test_cxx(work, andoc, res)
        test_real_sdist(work, andoc, res)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if failures:
        print("FAILED: %s" % ", ".join(failures))
        return 1
    print("All AndoC pip tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
