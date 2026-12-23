"""Tests andopy_cc.build(): a program compiling its own C code and loading it with ctypes.

The suite runs three times: with AndoC (built from app/src/main/cpp/andoc with cc, out of tree) and with
the host's cc, both through ANDOPY_CC, and with the platform's compiler through setuptools, the way
Andopy for PC builds by default.

* a source with a header beside it builds, loads and computes the right answers;
* a second build() of the same code doesn't run the compiler, and changing the header does;
* -D defines and -O levels reach the compiler;
* a compile error raises CompileError with the compiler's message;
* a copy is kept in __andoc__/ beside the sources, and with no compiler (an exported app) build() loads it;
* build_string() compiles C held in a string.

Run: python tests/andoc/test_andoc_build.py   (needs cc)
"""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ANDOC_SRC = os.path.join(ROOT, "app", "src", "main", "cpp", "andoc")
sys.path.insert(0, os.path.join(ROOT, "app", "src", "main", "python"))
import andopy_cc  # noqa: E402

failures = []

SOURCE = r"""
#include "vec.h"
ANDOPY_EXPORT double dot(const double *a, const double *b, int n) {
    double s = 0;
    for (int i = 0; i < n; i++) s += a[i] * b[i];
    return s;
}
ANDOPY_EXPORT int scaled(int x) { return x * SCALE; }
#ifdef EXTRA
ANDOPY_EXPORT int extra(void) { return EXTRA; }
#endif
"""


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or not detail else ": " + detail))
    if not ok:
        failures.append(name)


def build_andoc(out):
    srcs = sorted(os.path.join(ANDOC_SRC, "src", f) for f in os.listdir(os.path.join(ANDOC_SRC, "src")) if f.endswith(".c"))
    if not srcs:
        raise SystemExit("FAIL: AndoC sources not found; run: git submodule update --init")
    exe = os.path.join(out, "andoc")
    subprocess.run(["cc", "-std=c11", "-O1", "-w", "-I" + os.path.join(ANDOC_SRC, "src"), "-o", exe] + srcs, check=True)
    return exe


class CountRuns:
    """Counts compiler runs (subprocess.run calls made by build())."""

    def __init__(self):
        self.runs = 0
        self.original = subprocess.run

    def __enter__(self):
        def run(*a, **k):
            self.runs += 1
            return self.original(*a, **k)

        subprocess.run = run
        return self

    def __exit__(self, *exc):
        subprocess.run = self.original


def suite(label, cc, work):
    if cc is None:
        os.environ.pop("ANDOPY_CC", None)  # the platform's compiler through setuptools
    else:
        os.environ["ANDOPY_CC"] = cc
    os.environ["ANDOPY_CC_CACHE"] = os.path.join(work, "cache")
    andopy_cc._toolchain = None
    project = os.path.join(work, "project")
    os.makedirs(project)
    src = os.path.join(project, "vec.c")
    with open(src, "w") as f:
        f.write(SOURCE)
    with open(os.path.join(project, "vec.h"), "w") as f:
        f.write("#define SCALE 3\n")

    with CountRuns() as c:
        lib = andopy_cc.build(src, defines={"EXTRA": 42})
    if label == "setuptools":
        check(label + ": uses setuptools' compiler", andopy_cc.toolchain().kind == "setuptools")
        check(label + ": compiled and linked", c.runs == 2, str(c.runs))  # compile, then link
    else:
        check(label + ": built once", c.runs == 1, str(c.runs))
    lib.dot.restype = ctypes.c_double
    lib.dot.argtypes = [ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double), ctypes.c_int]
    a = (ctypes.c_double * 4)(1, 2, 3, 4)
    b = (ctypes.c_double * 4)(5, 6, 7, 8)
    check(label + ": dot", lib.dot(a, b, 4) == 70.0)
    check(label + ": header used", lib.scaled(5) == 15)
    check(label + ": define used", lib.extra() == 42)

    with CountRuns() as c:
        andopy_cc.build(src, defines={"EXTRA": 42})
    check(label + ": second build reuses the library", c.runs == 0, str(c.runs))

    with open(os.path.join(project, "vec.h"), "w") as f:
        f.write("#define SCALE 4\n")
    with CountRuns() as c:
        lib2 = andopy_cc.build(src, defines={"EXTRA": 42})
    check(label + ": a changed header rebuilds", c.runs >= 1 and lib2.scaled(5) == 20, str(c.runs))

    shipped = sorted(os.listdir(os.path.join(project, "__andoc__")))
    check(label + ": one prebuilt copy beside the sources", len(shipped) == 1 and shipped[0].startswith("vec-"), str(shipped))

    with CountRuns():
        lib0 = andopy_cc.build(src, opt="-O0", defines={"EXTRA": 42})
    check(label + ": -O0 build works", lib0.scaled(2) == 8)

    bad = os.path.join(project, "bad.c")
    with open(bad, "w") as f:
        f.write("int f(void) { return undefined_thing; }\n")
    try:
        andopy_cc.build(bad)
        check(label + ": compile error raises", False)
    except andopy_cc.CompileError as e:
        check(label + ": compile error explains", "undefined_thing" in str(e), str(e))

    cwd = os.getcwd()
    os.chdir(project)
    try:
        inline = andopy_cc.build_string("ANDOPY_EXPORT int twice(int x) { return 2 * x; }", name="twice")
        check(label + ": build_string", inline.twice(21) == 42)
    finally:
        os.chdir(cwd)

    # An exported app: no compiler, a fresh private cache, the project's __andoc__/ copy.
    tc = andopy_cc.toolchain()
    andopy_cc._toolchain = andopy_cc.Toolchain([], {}, os.path.join(work, "app-cache"), tc.abi, None)
    with CountRuns() as c:
        exported = andopy_cc.build(src, opt="-O0", defines={"EXTRA": 42})
    check(label + ": without a compiler the prebuilt copy loads", c.runs == 0 and exported.scaled(5) == 20)
    try:
        andopy_cc.build(src, defines={"EXTRA": 7})
        check(label + ": without a compiler, unbuilt code raises", False)
    except andopy_cc.CompileError as e:
        check(label + ": without a compiler, unbuilt code raises", "no C compiler here" in str(e), str(e))
    andopy_cc._toolchain = None


def main():
    work = tempfile.mkdtemp(prefix="andoc-build-")
    try:
        if sys.platform == "win32":
            # Windows: a prebuilt andoc.exe (with include/ and lib/ beside it) named by ANDOPY_TEST_ANDOC,
            # and MSVC through setuptools when it is installed.
            runs = []
            if os.environ.get("ANDOPY_TEST_ANDOC"):
                runs.append(("andoc", '"%s"' % os.environ["ANDOPY_TEST_ANDOC"]))
            try:
                andopy_cc._setuptools_compiler()
                runs.append(("setuptools", None))
            except Exception as e:
                print("SKIP setuptools: no compiler (%s)" % str(e).splitlines()[0])
            if not runs:
                print("SKIP: set ANDOPY_TEST_ANDOC to andoc.exe, or install MSVC")
                return 0
        else:
            os.environ["ANDOC_RESOURCE_DIR"] = ANDOC_SRC
            runs = [("andoc", build_andoc(work)), ("cc", "cc"), ("setuptools", None)]
        for label, cc in runs:
            sub = os.path.join(work, "run-" + label)
            os.makedirs(sub)
            suite(label, cc, sub)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if failures:
        print("FAILED: %s" % ", ".join(failures))
        return 1
    print("All andopy_cc.build tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
