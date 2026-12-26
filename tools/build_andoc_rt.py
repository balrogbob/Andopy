#!/usr/bin/env python3
"""Builds AndoC's runtime archives: python3 tools/build_andoc_rt.py [OUT] [--gnu]

AndoC (app/src/main/cpp/andoc) links archives of its own into what it builds: libandoc_rt.a (128-bit and
bit-precise integers, 128-bit floats, thread-local storage), libandoc_c23.a (the C23 library functions that
Android's C library lacks), libandocxx.a (the C++ runtime: exceptions, type information) and libandocstd.a (the
compiled part of the C++ library). The app's build packs them into the APK from OUT, app/build/andoc-rt by default,
as OUT/lib/<arch>/. Without them it falls back to the NDK's helpers, and programs that use _BitInt, a missing C23
function or most of C++ don't link on the device.

It needs a C compiler (CC, else cc) and ar on this computer. libandocstd.a also needs the Android NDK's headers
(ANDROID_NDK_ROOT, or the newest one in ANDROID_HOME/ndk); without the NDK it is left out, with a note. Nothing is
written into the submodule. --gnu also builds this computer's libandoc_c23_gnu.a and libandocstd_gnu.a (Linux, for
the tests).
"""

import concurrent.futures
import glob
import os
import platform
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANDOC = os.path.join(ROOT, "app", "src", "main", "cpp", "andoc")
API = 24                                    # as minSdk in app/build.gradle.kts
ARCHES = ("aarch64", "x86_64")


def sources(*folder, ext=".c"):
    d = os.path.join(ANDOC, *folder)
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(ext)]


def ndk_sysroot():
    """The C library headers and stubs of the Android NDK on this computer, or None."""
    ndks = [os.environ.get(v) for v in ("ANDROID_NDK_ROOT", "ANDROID_NDK_HOME")]
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if sdk and os.path.isdir(os.path.join(sdk, "ndk")):
        def number(name):
            return [int(n) if n.isdigit() else -1 for n in name.split(".")]
        installed = sorted(os.listdir(os.path.join(sdk, "ndk")), key=number, reverse=True)
        ndks += [os.path.join(sdk, "ndk", n) for n in installed]
    for ndk in filter(None, ndks):
        for sysroot in glob.glob(os.path.join(glob.escape(ndk), "toolchains", "llvm", "prebuilt", "*", "sysroot")):
            if os.path.isdir(os.path.join(sysroot, "usr", "include")):
                return sysroot
    return None


def android_resources(out, sysroot, arch):
    """A resource folder for AndoC, of links: its own headers, and the NDK's without other CPU types'."""
    res = os.path.join(out, "res-" + arch)
    shutil.rmtree(res, ignore_errors=True)
    triple = arch + "-linux-android"
    inc = os.path.join(res, "sysroot", triple, "usr", "include")
    os.makedirs(inc)
    os.symlink(os.path.join(ANDOC, "include"), os.path.join(res, "include"))
    ndk = os.path.join(sysroot, "usr", "include")
    for name in os.listdir(ndk):
        if "-linux-android" not in name or name == triple:
            os.symlink(os.path.join(ndk, name), os.path.join(inc, name))
    return res


def compiler(out):
    """AndoC itself, built for this computer."""
    exe = os.path.join(out, "andoc")
    subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-O1", "-w", "-I" + os.path.join(ANDOC, "src"), "-o", exe]
                   + sources("src") + ["-lm"], check=True)
    return exe


def archive(exe, target, srcs, flags, lib, pool, res=ANDOC):
    """Compiles srcs for target and puts them into the archive lib. AndoC finds the headers in res."""
    objs = lib + ".obj"
    shutil.rmtree(objs, ignore_errors=True)
    os.makedirs(objs)
    env = dict(os.environ, ANDOC_RESOURCE_DIR=res)

    def one(src):
        o = os.path.join(objs, os.path.splitext(os.path.basename(src))[0] + ".o")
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
    sysroot = ndk_sysroot()
    if not sysroot:
        print("no Android NDK here (ANDROID_NDK_ROOT, ANDROID_HOME): C++ code won't link on the device")
    hidden = ["-O2", "-fvisibility=hidden"]
    cxx = hidden + ["-std=c++17"]
    c23 = ["-nostdinc", "-I" + os.path.join(ANDOC, "include"), "-O2", "-ffp-contract=off"]   # as its Makefile
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        for arch in ARCHES:
            d = os.path.join(out, "lib", arch)
            os.makedirs(d, exist_ok=True)
            android = f"{arch}-linux-android{API}"
            archive(exe, android, sources("runtime"), ["-O1"], os.path.join(d, "libandoc_rt.a"), pool)
            archive(exe, android, sources("runtime", "c23"), c23, os.path.join(d, "libandoc_c23.a"), pool)
            archive(exe, android, sources("runtime", "cxx"), hidden + ["-fandoc-eh"],
                    os.path.join(d, "libandocxx.a"), pool)
            if sysroot:
                res = android_resources(out, sysroot, arch)
                archive(exe, android, sources("runtime", "cxx", ext=".cpp"), cxx,
                        os.path.join(d, "libandocstd.a"), pool, res)
                shutil.rmtree(res)
            if gnu and arch == platform.machine():
                archive(exe, arch + "-linux-gnu", sources("runtime", "c23"), c23,
                        os.path.join(d, "libandoc_c23_gnu.a"), pool)
                archive(exe, arch + "-linux-gnu", sources("runtime", "cxx", ext=".cpp"), cxx,
                        os.path.join(d, "libandocstd_gnu.a"), pool)
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    print("built", build(args[0] if args else os.path.join(ROOT, "app", "build", "andoc-rt"), "--gnu" in sys.argv))
