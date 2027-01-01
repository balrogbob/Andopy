"""andopy: run Andopy programs on a PC.

    andopy run GAME.py [ARGS...]     run a program (its folder becomes the working folder, as in Andopy)
    andopy examples [FOLDER]         copy Andopy's example programs (default ./andopy_examples)
    andopy info                      what is available: OpenGL, Dear ImGui, sound, Cython
    andopy build                     build the native libraries now (from a checkout)
    andopy compile GAME.py           compile a program with Cython (andopy_pc.cython): run it as usual
    andopy maker [FOLDER] [--preset NAME]
                                     the game maker's editor (no folder: pick or start a game first;
                                     presets: crypt, village, contact, skirmish, frontier, whiteout,
                                     homestead, delve, works, claim, bramble, hollowstar,
                                     farhaul, starling, larkspur,
                                     thistledown, lanternhook, stonewake, tamarisk,
                                     kettleford, lowlight, rookery, cuttlewick,
                                     pennywort, marlwick, lostproperty, wintergate,
                                     tallow, thrumble, underhum)
    andopy play FOLDER               play a game made with the game maker
    andopy hub [FOLDER] [--vr]       a house with a portal for every program in a folder (default ~/vrworlds), a
                                     computer to write more on, a mirror and an armoury
    andopy import MODEL.glb [-o OUT.py] [--height METRES] [--show]
                                     another program's model (.glb, .gltf, .fbx or .obj) made into Python that builds
                                     it, to change and to use in a game (andopy import --help for the rest)
    andopy relay [--port N] [--password WORD] [--cert PEM --key PEM]
                                     a relay, for playing together over the internet (andopy_gui.relay)
"""

import argparse
import os
import runpy
import shutil
import sys


VR = "in a headset (OpenXR: SteamVR, Virtual Desktop, Meta's link)"


def _setup():
    import andopy_pc
    andopy_pc.setup()
    return andopy_pc


def cmd_run(args):
    _setup()
    script = os.path.abspath(args.script)
    if not os.path.exists(script):
        sys.exit(f"andopy: no such program: {args.script}")
    if args.vr:
        from andopy_gui.hub import alone
        if not alone.immersive(script):                  # (a console's or tkinter's: it has a page that floats)
            sys.exit(alone.show(script, args.args))
    folder = os.path.dirname(script)
    os.chdir(folder)
    sys.path.insert(0, folder)
    sys.argv = [script] + list(args.args)
    from andopy_pc import cython as cy
    compiled = cy.compiled_module(script)
    if compiled is not None and not args.source:
        cy.run_compiled(compiled, script)
        return
    runpy.run_path(script, run_name="__main__")


def cmd_examples(args):
    pc = _setup()
    src = pc.examples_dir()
    dest = os.path.abspath(args.folder)
    if not os.path.isdir(src):
        sys.exit("andopy: the examples aren't in this installation")
    os.makedirs(dest, exist_ok=True)
    copied = []
    for name in sorted(os.listdir(src)):
        if name.endswith(".py"):
            shutil.copy2(os.path.join(src, name), os.path.join(dest, name))
            copied.append(name)
    print(f"copied {len(copied)} examples to {dest}:")
    for name in copied:
        print("  " + name)
    print("run one with:  andopy run " + os.path.join(args.folder, "rts_skirmish.py"))


def cmd_info(args):
    pc = _setup()
    print(f"andopy_pc {pc.__version__}  Python {sys.version.split()[0]}  {sys.platform}")
    print("checkout:", pc.checkout() or "(installed)")
    try:
        from andopy_gui import gl
        from andopy_gui.gl import gles
        print("OpenGL:", gles.api(), "|", gles.glGetString(gles.GL_VERSION), "|", gles.glGetString(gles.GL_RENDERER))
        print("  shaders compiled as:", gles.shading_language())
        print("  backend:", gl.backend())
    except Exception as e:
        print("OpenGL: not available:", e)
    try:
        from andopy_gui.imgui import _runtime
        print("Dear ImGui:", _runtime.lib._name)
    except Exception as e:
        print("Dear ImGui: not available:", e)
    try:
        import andopy_audio
        andopy_audio._load()
        print("sound:", andopy_audio._lib._name)
    except Exception as e:
        print("sound: not available:", e)
    try:
        from andopy_gui import vr
        print("headset (OpenXR):", vr.runtime()[0])
    except Exception as e:
        print("headset: not available:", e)
    from andopy_pc import cython as cy
    mods = cy.compiled_shared()
    print(f"Cython: {len(mods)} compiled modules" + (": " + ", ".join(mods) if mods else
                                                      " (pure Python; pip install ./pc compiles them)"))


def cmd_build(args):
    pc = _setup()
    if pc.cpp_dir() is None:
        sys.exit("andopy: build works in a checkout; an installed andopy-pc has its libraries already")
    from andopy_pc import native
    for name in native.LIBRARIES:
        print(native.ensure(name, pc.cpp_dir()))


def cmd_compile(args):
    _setup()
    from andopy_pc import cython as cy
    for script in args.scripts:
        print(cy.compile_script(os.path.abspath(script), annotate=args.annotate))


def cmd_maker(args):
    _setup()
    from andopy_gui.maker import editor, presets
    if args.preset and args.preset not in presets.NAMES:
        sys.exit(f"andopy: no preset {args.preset!r}: use one of {', '.join(presets.NAMES)}")
    editor.run(os.path.abspath(args.folder) if args.folder else None, args.preset)


def cmd_play(args):
    _setup()
    folder = os.path.abspath(args.folder)
    if not os.path.exists(os.path.join(folder, "game.json")) and not folder.endswith(".json"):
        sys.exit(f"andopy: no game.json in {args.folder}")
    from andopy_gui import maker
    maker.play(folder)


def cmd_hub(args):
    _setup()
    from andopy_gui import hub
    hub.play(args.folder)


def cmd_import(args):
    from procibattle import convert
    written = convert.run(args)
    if args.show:
        from andopy_gui import bringin
        bringin.show(bringin.load(written[0]))


def cmd_relay(args):
    _setup()
    from andopy_gui import relay
    relay.main(args.args)


def main(argv=None):
    p = argparse.ArgumentParser(prog="andopy", description="Run Andopy programs on a PC.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run a program")
    r.add_argument("script")
    r.add_argument("args", nargs=argparse.REMAINDER)
    r.add_argument("--vr", action="store_true", help=VR)
    r.add_argument("--source", action="store_true", help="run the .py even if a compiled version exists")
    r.set_defaults(fn=cmd_run)
    e = sub.add_parser("examples", help="copy Andopy's example programs")
    e.add_argument("folder", nargs="?", default="andopy_examples")
    e.set_defaults(fn=cmd_examples)
    sub.add_parser("info", help="what is available").set_defaults(fn=cmd_info)
    sub.add_parser("build", help="build the native libraries (checkout)").set_defaults(fn=cmd_build)
    c = sub.add_parser("compile", help="compile programs with Cython")
    c.add_argument("scripts", nargs="+")
    c.add_argument("--annotate", action="store_true", help="also write Cython's HTML report")
    c.set_defaults(fn=cmd_compile)
    m = sub.add_parser("maker", help="the game maker's editor")
    m.add_argument("folder", nargs="?", help="a game's folder (made if it's new)")
    m.add_argument("--vr", action="store_true", help=VR)
    m.add_argument("--preset", help="start a new game from a preset (see andopy maker --help)")
    m.set_defaults(fn=cmd_maker)
    q = sub.add_parser("relay", help="a relay, for playing together over the internet", add_help=False,
                       prefix_chars="\0")
    q.add_argument("args", nargs="*")
    q.set_defaults(fn=cmd_relay)
    pl = sub.add_parser("play", help="play a game made with the game maker")
    pl.add_argument("--vr", action="store_true", help=VR)
    pl.add_argument("folder")
    pl.set_defaults(fn=cmd_play)
    h = sub.add_parser("hub", help="a house with a portal for every program in a folder")
    h.add_argument("folder", nargs="?", help="where the programs are (default: vrworlds, in your home)")
    h.add_argument("--vr", action="store_true", help=VR)
    h.set_defaults(fn=cmd_hub)
    if (argv or sys.argv[1:])[:1] == ["import"]:         # (its options are procibattle's)
        _setup()
        from procibattle import convert
        i = sub.add_parser("import", help="make code of another program's model (.glb, .gltf, .fbx, .obj)")
        convert.arguments(i)
        i.add_argument("--show", action="store_true", help="and look at it")
        i.set_defaults(fn=cmd_import)
    else:
        sub.add_parser("import", help="make code of another program's model (.glb, .gltf, .fbx, .obj)")
    args = p.parse_args(argv)
    if getattr(args, "vr", False):
        os.environ.setdefault("ANDOPY_VR", "1")
    args.fn(args)


if __name__ == "__main__":
    main()
