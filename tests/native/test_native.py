"""Tests andopy_native: pip-installed extensions find shared libraries in site-packages/chaquopy/lib.

Builds a tiny C extension that links against libopenblas.so, which in turn needs libgfortran.so,
with both libraries only in chaquopy/lib (as Chaquopy's wheels install them). Needs gcc.
Run: python tests/native/test_native.py
"""
import os
import subprocess
import sys
import sysconfig
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "app", "src", "main", "python"))
import andopy_native  # noqa: E402


def sh(*args):
    subprocess.run(args, check=True)


def build(root):
    lib = os.path.join(root, "chaquopy", "lib")
    pkg = os.path.join(root, "demo")
    os.makedirs(lib)
    os.makedirs(pkg)
    open(os.path.join(pkg, "__init__.py"), "w").close()
    src = {
        "gfort.c": "int fort_base(void) { return 40; }\nint nowhere(void) { return 0; }\n",
        "blas.c": "int fort_base(void);\nint blas_answer(void) { return fort_base() + 2; }\n",
        "ext.c": (
            "#include <Python.h>\nint blas_answer(void);\n"
            "static PyObject *answer(PyObject *s, PyObject *a) { return PyLong_FromLong(blas_answer()); }\n"
            'static PyMethodDef m[] = {{"answer", answer, METH_NOARGS, ""}, {0}};\n'
            'static struct PyModuleDef d = {PyModuleDef_HEAD_INIT, "_core", 0, -1, m};\n'
            "PyMODINIT_FUNC PyInit__core(void) { return PyModule_Create(&d); }\n"
        ),
        "broken.c": (
            "#include <Python.h>\nint nowhere(void);\n"
            'static struct PyModuleDef d = {PyModuleDef_HEAD_INIT, "_broken", 0, -1, 0};\n'
            "PyMODINIT_FUNC PyInit__broken(void) { nowhere(); return PyModule_Create(&d); }\n"
        ),
    }
    for name, code in src.items():
        with open(os.path.join(root, name), "w") as f:
            f.write(code)
    inc = sysconfig.get_paths()["include"]
    suffix = sysconfig.get_config_var("EXT_SUFFIX")
    j = os.path.join
    sh("gcc", "-shared", "-fPIC", "-o", j(lib, "libgfortran.so"), "-Wl,-soname,libgfortran.so", j(root, "gfort.c"))
    sh("gcc", "-shared", "-fPIC", "-o", j(lib, "libopenblas.so"), "-Wl,-soname,libopenblas.so", j(root, "blas.c"),
       "-L" + lib, "-lgfortran")
    sh("gcc", "-shared", "-fPIC", "-I" + inc, "-o", j(pkg, "_core" + suffix), j(root, "ext.c"), "-L" + lib, "-lopenblas")
    # An extension needing a library that exists nowhere: must still fail with the original error.
    nolib = os.path.join(root, "nolib")
    os.makedirs(nolib)
    sh("gcc", "-shared", "-fPIC", "-o", j(nolib, "libnowhere.so"), "-Wl,-soname,libnowhere.so", j(root, "gfort.c"))
    sh("gcc", "-shared", "-fPIC", "-I" + inc, "-o", j(pkg, "_broken" + suffix), j(root, "broken.c"),
       "-L" + nolib, "-lnowhere")


def main():
    failures = []
    msg = 'dlopen failed: library "libopenblas.so" not found: needed by /x/_multiarray_umath.so in namespace clns-4'
    if andopy_native._missing_library(msg) != "libopenblas.so":
        failures.append("Android message not parsed")
    with tempfile.TemporaryDirectory() as root:
        build(root)
        sys.path.insert(0, root)
        andopy_native.install()
        import demo._core
        if demo._core.answer() != 42:
            failures.append("wrong answer")
        if sorted(andopy_native._loaded) != ["libgfortran.so", "libopenblas.so"]:
            failures.append("loaded: %r" % sorted(andopy_native._loaded))
        try:
            import demo._broken  # noqa: F401
            failures.append("missing library did not raise")
        except ImportError as e:
            if "libnowhere.so" not in str(e):
                failures.append("wrong error: %s" % e)
    print("FAILURES:", failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
