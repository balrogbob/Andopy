#!/usr/bin/env python3
"""Builds AndoC's runtime archives: python3 tools/build_andoc_rt.py [OUT] [--gnu]

AndoC (app/src/main/cpp/andoc) links two archives of its own into what it builds: libandoc_rt.a (128-bit and
bit-precise integers, 128-bit floats, thread-local storage) and libandoc_c23.a (the C23 library functions that
Android's C library lacks). The app's build packs them into the APK from OUT, app/build/andoc-rt by default, as
OUT/lib/<arch>/. Without them it falls back to the NDK's helpers, and programs that use _BitInt or a missing C23
function don't link on the device.

It needs a C compiler (CC, else cc) and ar on this computer; not the NDK. Nothing is written into the submodule.
--gnu also builds this computer's libandoc_c23_gnu.a (Linux, for the tests).
"""

import concurrent.futures
import os
import platform
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANDOC = os.path.join(ROOT, "app", "src", "main", "cpp", "andoc")
API = 24                                    # as minSdk in app/build.gradle.kts
ARCHES = ("aarch64", "x86_64")


def sources(*folder):
    d = os.path.join(ANDOC, *folder)
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".c")]


def compiler(out):
    """AndoC itself, built for this computer."""
    exe = os.path.join(out, "andoc")
    subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-O1", "-w", "-I" + os.path.join(ANDOC, "src"), "-o", exe]
                   + sources("src") + ["-lm"], check=True)
    return exe


def archive(exe, target, srcs, flags, lib, pool):
    """Compiles srcs for target and puts them into the archive lib."""
    objs = lib + ".obj"
    shutil.rmtree(objs, ignore_errors=True)
    os.makedirs(objs)
    env = dict(os.environ, ANDOC_RESOURCE_DIR=ANDOC)        # (it reads include/ there)

    def one(src):
        o = os.path.join(objs, os.path.basename(src)[:-2] + ".o")
        subprocess.run([exe, "--target=" + target, *flags, "-fPIC", "-c", src, "-o", o], check=True, env=env)
        return o

    members = list(pool.map(one, srcs))
    if os.path.exists(lib):
        os.remove(lib)
    subprocess.run([os.environ.get("AR", "ar"), "rcs", lib] + members, check=True)
    shutil.rmtree(objs)


def build(out, gnu=False, exe=None):
    """Builds the archives into out/lib/<arch>/; returns out."""
    if not os.path.isfile(os.path.join(ANDOC, "src", "main.c")):
        raise SystemExit("AndoC's sources aren't here; run: git submodule update --init")
    os.makedirs(out, exist_ok=True)
    exe = exe or compiler(out)
    c23 = ["-nostdinc", "-I" + os.path.join(ANDOC, "include"), "-O2"]
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        for arch in ARCHES:
            d = os.path.join(out, "lib", arch)
            os.makedirs(d, exist_ok=True)
            android = f"{arch}-linux-android{API}"
            archive(exe, android, sources("runtime"), ["-O1"], os.path.join(d, "libandoc_rt.a"), pool)
            archive(exe, android, sources("runtime", "c23"), c23, os.path.join(d, "libandoc_c23.a"), pool)
            if gnu and arch == platform.machine():
                archive(exe, arch + "-linux-gnu", sources("runtime", "c23"), c23,
                        os.path.join(d, "libandoc_c23_gnu.a"), pool)
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    print("built", build(args[0] if args else os.path.join(ROOT, "app", "build", "andoc-rt"), "--gnu" in sys.argv))
