"""Building Andopy's native libraries for a PC: Dear ImGui (libandopy_imgui), sound (libandopy_audio), voxels
(libandopy_voxel) and headsets (libandopy_xr),
from the same C/C++ sources as the Android app (app/src/main/cpp), with the platform's compiler (gcc or
clang on Linux and macOS, MSVC on Windows). setuptools finds the compiler where it's installed; without it (new
virtual environments don't have it, and Python 3.12 dropped distutils) gcc or clang are called directly.

Wheels built by setup.py carry them ready-made; from a checkout they are built on first use into
~/.cache/andopy_pc (or $ANDOPY_PC_CACHE), once per change of the sources.
"""

import hashlib
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

IMGUI_SOURCES = ["andopy_imgui.cpp", "cimgui/cimgui.cpp", "imgui/imgui.cpp", "imgui/imgui_draw.cpp",
                 "imgui/imgui_tables.cpp", "imgui/imgui_widgets.cpp", "imgui/imgui_demo.cpp",
                 "imgui/backends/imgui_impl_opengl3.cpp"]
AUDIO_SOURCES = ["andopy_audio.c"]
VOXEL_SOURCES = ["andopy_voxel.c", "andopy_voxel_model.c", "andopy_draw.c", "andopy_surface.c", "andopy_belts.c",
                 "andopy_texel.c", "andopy_noise.c", "andopy_phys.c", "andopy_film.c"]
XR_SOURCES = ["andopy_xr.c"]
LIBRARIES = {"andopy_imgui": IMGUI_SOURCES, "andopy_audio": AUDIO_SOURCES, "andopy_voxel": VOXEL_SOURCES,
             "andopy_xr": XR_SOURCES}
# what each source pulls in, for telling when a build is out of date
_DEPENDS = {"andopy_imgui": ["andopy_imconfig.h", "andopy_imgui_layout.inc", "imgui/imgui.h",
                             "imgui/backends/imgui_impl_opengl3_loader.h", "cimgui/cimgui.h"],
            "andopy_audio": ["miniaudio.h", "stb_vorbis.c"],
            "andopy_voxel": ["andopy_bits.h", "stb/stb_voxel_render.h", "stb/stb_perlin.h", "stb/stb_image.h"],
            "andopy_xr": ["andopy_xr_dx.h", "openxr/openxr.h", "openxr/openxr_loader_negotiation.h",
                          "openxr/openxr_platform_defines.h"]}


def file_name(name):
    """The library's file name on this platform."""
    if sys.platform == "win32":
        return name + ".dll"
    if sys.platform == "darwin":
        return "lib" + name + ".dylib"
    return "lib" + name + ".so"


def source_hash(cpp, name):
    h = hashlib.sha256(sys.platform.encode())
    for rel in LIBRARIES[name] + _DEPENDS.get(name, []):
        path = os.path.join(cpp, rel)
        if os.path.exists(path):
            with open(path, "rb") as f:
                h.update(rel.encode() + b"\0" + f.read())
    return h.hexdigest()[:16]


class _Direct:
    """gcc or clang called directly, with the few parts of a setuptools compiler that build() uses."""

    compiler_type = "unix"

    def __init__(self):
        self.compiler = self._program("CC", "cc", "gcc", "clang")
        self.compiler_cxx = self._program("CXX", "c++", "g++", "clang++")

    @staticmethod
    def _program(env, *names):
        return shlex.split(os.environ.get(env, "")) or [next((n for n in names if shutil.which(n)), names[0])]

    def compile(self, sources, output_dir, include_dirs=(), extra_postargs=()):
        objects = []
        for src in sources:
            obj = os.path.join(output_dir, os.path.basename(src) + ".o")
            cc = self.compiler_cxx if src.endswith(".cpp") else self.compiler
            subprocess.run([*cc, *("-I" + d for d in include_dirs), "-c", src, "-o", obj, *extra_postargs], check=True)
            objects.append(obj)
        return objects

    def link_shared_object(self, objects, out, libraries=(), extra_postargs=(), target_lang="c", build_temp=None):
        cc = self.compiler_cxx if target_lang == "c++" else self.compiler
        subprocess.run([*cc, "-shared", *objects, "-o", out, *("-l" + n for n in libraries), *extra_postargs],
                       check=True)


def _compiler():
    cc = _find_compiler()
    if cc.compiler_type == "unix":
        for command in (cc.compiler, cc.compiler_cxx):
            if not shutil.which(command[0]):
                how = ("xcode-select --install" if sys.platform == "darwin" else
                       "on Debian, Ubuntu and ChromeOS: sudo apt install build-essential")
                raise SystemExit(f"andopy: building the native libraries needs a C and C++ compiler, and "
                                 f"{command[0]!r} isn't installed ({how})")
    return cc


def _find_compiler():
    try:
        from setuptools._distutils.ccompiler import new_compiler
        from setuptools._distutils.sysconfig import customize_compiler
    except ImportError:  # an older setuptools, or Python <3.12 with distutils
        try:
            from distutils.ccompiler import new_compiler
            from distutils.sysconfig import customize_compiler
        except ImportError:
            if sys.platform == "win32":  # where MSVC is takes setuptools to find
                raise SystemExit("andopy: building the native libraries needs setuptools: "
                                 f"{sys.executable} -m pip install setuptools") from None
            return _Direct()
    cc = new_compiler()
    customize_compiler(cc)
    if cc.compiler_type == "msvc" and not getattr(cc, "initialized", True):
        cc.initialize()
    return cc


def build(name, cpp, out_dir, verbose=False):
    """Compiles library name (one of LIBRARIES) from the sources in cpp into out_dir.
    Returns the library's path."""
    sources = LIBRARIES[name]
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, file_name(name))
    cc = _compiler()
    msvc = cc.compiler_type == "msvc"
    tmp = tempfile.mkdtemp(prefix=f"{name}-build-")
    if not verbose:
        cc.verbose = 0
    # Each source goes through a small wrapper that sets the configuration, so no quoted -D options
    # have to survive the command line of every compiler.
    wrappers = []
    for src in sources:
        path = os.path.join(cpp, src).replace("\\", "/")
        ext = os.path.splitext(src)[1]
        wrapper = os.path.join(tmp, "w_" + src.replace("/", "_").replace(".", "_") + ext)
        with open(wrapper, "w") as f:
            f.write("/* generated by andopy_pc.native */\n")
            if name == "andopy_imgui":
                f.write("#define ANDOPY_DESKTOP_GL 1\n#define IMGUI_USER_CONFIG \"andopy_imconfig.h\"\n")
            f.write(f'#include "{path}"\n')
        wrappers.append(wrapper)
    include = [cpp, os.path.join(cpp, "imgui")]
    if msvc:
        args = ["/O2", "/EHsc", "/MD", "/utf-8", "/W0"]
    else:
        args = ["-O2", "-fPIC", "-w", "-fvisibility=hidden"]

    def one(src):
        extra = list(args)
        if src.endswith(".cpp") and not msvc:
            extra.append("-std=c++14")
        return cc.compile([src], output_dir=tmp, include_dirs=include, extra_postargs=extra)[0]

    with ThreadPoolExecutor(max_workers=max(1, min(8, os.cpu_count() or 2))) as pool:
        objects = list(pool.map(one, wrappers))
    libs, link_args = [], []
    if sys.platform.startswith("linux"):
        libs = ["dl", "m", "pthread"]
    elif sys.platform == "darwin":
        if name == "andopy_audio":
            link_args = ["-framework", "CoreFoundation", "-framework", "CoreAudio", "-framework",
                         "AudioToolbox"]
        link_args += ["-undefined", "dynamic_lookup"]
    elif msvc and name == "andopy_imgui":
        libs = ["user32", "imm32"]
    lang = "c++" if any(s.endswith(".cpp") for s in sources) else "c"
    part = f"{out}.{os.getpid()}.part"  # (two programs may be building it at once)
    cc.link_shared_object(objects, part, libraries=libs, extra_postargs=link_args, target_lang=lang,
                          build_temp=tmp)
    try:
        os.replace(part, out)
    except PermissionError:  # Windows: another program was first, and has it loaded
        if not os.path.exists(out):
            raise
        os.remove(part)
    for extra in (".exp", ".lib"):  # MSVC's import library and exports file: nothing loads them
        for base in (part, os.path.splitext(part)[0], out, os.path.splitext(out)[0]):
            if os.path.exists(base + extra):
                os.remove(base + extra)
    return out


def cache_dir():
    base = os.environ.get("ANDOPY_PC_CACHE")
    if not base:
        if sys.platform == "win32":
            base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "andopy_pc", "cache")
        else:
            base = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"),
                                "andopy_pc")
    return base


def ensure(name, cpp, quiet=False):
    """The library built from cpp's sources, building it into the cache if this version isn't there."""
    if name not in LIBRARIES or not os.path.isdir(cpp):
        return None
    folder = os.path.join(cache_dir(), f"{name}-{source_hash(cpp, name)}")
    path = os.path.join(folder, file_name(name))
    if os.path.exists(path):
        return path
    if not quiet:
        print(f"andopy_pc: building {file_name(name)} (once; it needs a C/C++ compiler)...", file=sys.stderr)
    return build(name, cpp, folder)
