"""Tests Andopy for PC: the desktop backend (GLFW windows, Tk-like events, the gles loader on desktop
OpenGL and OpenGL ES), the native libraries built by andopy_pc, the three example games and
`andopy compile`.

Needs a display: on a headless Linux run it under Xvfb (Mesa's llvmpipe draws):

    xvfb-run -a -s "-screen 0 1280x800x24" python tests/pc/test_pc.py

Each GL API (gl, core, es) is tested in its own process, since a process keeps the context it starts with.
Exits nonzero on failure. An API the machine doesn't offer (often OpenGL ES) is skipped, unless
$ANDOPY_PC_TEST_ES=1. $ANDOPY_PC_TEST_QUICK=1 skips the slow parts (the games and compiling).
"""
import os
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PC = os.path.join(ROOT, "pc")
EXAMPLES = os.path.join(ROOT, "app", "src", "main", "assets", "examples")
QUICK = os.environ.get("ANDOPY_PC_TEST_QUICK") == "1"

failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


def near(a, b, tol=3):
    return all(abs(p - q) <= tol for p, q in zip(a, b))


def setup():
    sys.path.insert(0, PC)
    import andopy_pc
    andopy_pc.setup()


# ---------------------------------------------------------------- one GL API, in a child process

VS = """#version 300 es
in vec2 pos;
void main() { gl_Position = vec4(pos, 0.0, 1.0); }
"""
FS = """#version 300 es
precision mediump float;
uniform vec4 color;
out vec4 frag;
void main() { frag = color; }
"""
VS100 = """attribute vec2 pos;
void main() { gl_Position = vec4(pos, 0.0, 1.0); gl_PointSize = 1.0; }
"""
FS100 = """precision mediump float;
uniform vec4 color;
void main() { gl_FragColor = color; }
"""


def triangle(g, prog, color):
    import array
    g.glUseProgram(prog)
    g.glUniform4f(g.glGetUniformLocation(prog, "color"), *color)
    vbo = g.glGenBuffers()
    g.glBindBuffer(g.GL_ARRAY_BUFFER, vbo)
    g.glBufferData(g.GL_ARRAY_BUFFER, array.array("f", [-1, -1, 3, -1, -1, 3]), g.GL_STATIC_DRAW)
    loc = g.glGetAttribLocation(prog, "pos")
    g.glEnableVertexAttribArray(loc)
    g.glVertexAttribPointer(loc, 2, g.GL_FLOAT, False, 0, 0)
    g.glDrawArrays(g.GL_TRIANGLES, 0, 3)
    g.glDisableVertexAttribArray(loc)
    g.glDeleteBuffers([vbo])


def test_api(api):
    os.environ["ANDOPY_GL_API"] = api
    setup()
    from andopy_gui import gl
    from andopy_gui.gl import gles as g
    check(f"{api}: backend", gl.backend() == "desktop", gl.backend())
    check(f"{api}: available", gl.available())
    if g.api() != api and api != "gl" and os.environ.get("ANDOPY_PC_TEST_ES") != "1":
        print(f"SKIP: no {api} context here (got {g.api()})")
        sys.exit(3)
    check(f"{api}: api", g.api() == api, g.api())

    view = gl.OffscreenView(64, 48)
    for name, (vs, fs) in (("glsl300", (VS, FS)), ("glsl100", (VS100, FS100))):
        with view.frame():
            g.glClearColor(0, 0, 1, 1)
            g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
            prog = gl.program(vs, fs, attributes={"pos": 0})
            triangle(g, prog, (1.0, 0.5, 0.0, 1.0))
            px = view.read_pixels()
            check(f"{api}: {name} draws", g.glGetError() == 0)
        i = (24 * 64 + 32) * 4
        check(f"{api}: {name} pixel", near(tuple(px[i:i + 4]), (255, 128, 0, 255)), tuple(px[i:i + 4]))
    # vertex arrays: 0 is the default one (core contexts need one bound)
    with view.frame():
        vao = g.glGenVertexArrays()
        g.glBindVertexArray(vao)
        g.glBindVertexArray(0)
        g.glDeleteVertexArrays([vao])
        g.glClearDepthf(1.0)
        check(f"{api}: vao and doubles", g.glGetError() == 0)

    # the scene renderer on a procgen model
    from andopy_gui import scene, procgen
    view2 = gl.OffscreenView(120, 90)
    with view2.frame() as f:
        cam = scene.Camera(position=(7, 5, 9), target=(0, 1.5, 0), fov=50, far=100)
        r = procgen.renderer()
        scene.clear((0, 0, 0, 1))
        r.begin(cam, f)
        procgen.Static(procgen.build("rts/building", "barracks", seed=1)).draw(r)
        r.end()
        px = view2.read_pixels()
        check(f"{api}: scene draws", g.glGetError() == 0)
    lit = sum(1 for k in range(0, len(px), 4) if px[k] + px[k + 1] + px[k + 2] > 30) / (120 * 90)
    check(f"{api}: scene has a building", 0.05 < lit < 0.95, lit)

    # a block world at night: the voxel shaders, light from 3D textures, a torch's warm light
    import andopy_voxel as vx
    w = vx.World((32, 16, 32))
    w.fill((0, 0, 0), (31, 4, 31), "stone")
    w.set(16, 5, 14, "torch")
    w.step()
    w.daylight = 4
    view3 = gl.OffscreenView(96, 72)
    with view3.frame() as f:
        cam = scene.Camera(position=(16.5, 8.0, 22.0), target=(16.5, 5.0, 14.5), fov=60, far=60)
        vr = vx.Renderer(w.blocks)
        vr.build_all(w)
        scene.clear((0, 0, 0, 1))
        vr.begin(cam, f, daylight=0.0, time=1.0)
        vr.draw_sky(vx.Sky(0.75))
        vr.draw_world(w)
        px = view3.read_pixels()
        vr.draw_weather(vx.Sky(0.75, weather="snow"), w)
        vr.end()
        check(f"{api}: snow falls", vr.stats.get("falling", 0) > 50)
        check(f"{api}: voxel world and sky draw", g.glGetError() == 0)
        check(f"{api}: chunks drawn by native batching", vr.batched and vr.stats["quads"] > 0)
    top = [tuple(px[(k * 96 + x) * 4:(k * 96 + x) * 4 + 3]) for k in range(64, 72) for x in range(96)]
    check(f"{api}: a night sky above", all(sum(c) < 120 for c in top[:20]), top[:3])
    mid = (36 * 96 + 48) * 4
    check(f"{api}: torch light is warm", px[mid] > px[mid + 2] + 20 and px[mid] > 40, tuple(px[mid:mid + 4]))

    # a window: one frame, read back
    v = gl.window("test", width=200, height=150)
    frames = []

    def draw(frame):
        g.glClearColor(0, 1, 0, 1)
        g.glClear(g.GL_COLOR_BUFFER_BIT)
        frames.append((frame.width, frame.height,
                       tuple(g.glReadPixels(frame.width // 2, frame.height // 2, 1, 1, g.GL_RGBA,
                                            g.GL_UNSIGNED_BYTE))))
        return len(frames) < 3
    gl.run(v, draw)
    check(f"{api}: window frames", len(frames) == 3, frames)
    check(f"{api}: window pixel", frames and near(frames[-1][2], (0, 255, 0, 255)), frames[-1:])
    v.master.destroy()


# ---------------------------------------------------------------- events (the Tk-like layer)

def test_events():
    import glfw
    from andopy_gui.gl import _desktop as D
    from andopy_gui import gl
    v = gl.window("events", width=300, height=200)
    w = v.master
    w.update()
    got = []
    v.bind("<Button-1>", lambda e: got.append(("press", e.num, e.x, e.y)))
    v.bind("<B1-Motion>", lambda e: got.append(("drag", e.x, e.y)))
    v.bind("<ButtonRelease-1>", lambda e: got.append(("release", e.num)))
    v.bind("<MouseWheel>", lambda e: got.append(("wheel", e.delta)))
    v.bind("<KeyPress>", lambda e: got.append(("key", e.keysym, e.char)))
    v.bind("<KeyRelease>", lambda e: got.append(("up", e.keysym)))
    w.bind("<Key-Escape>", lambda e: got.append(("window-esc",)))
    v.bind("<Key-q>", lambda e: (got.append(("view-q",)), "break")[1])
    w.bind("<Key-q>", lambda e: got.append(("window-q",)))

    q = w._queue
    q.append(("motion", 10, 20))
    q.append(("button", glfw.MOUSE_BUTTON_LEFT, glfw.PRESS, 0))
    q.append(("motion", 30, 40))
    q.append(("button", glfw.MOUSE_BUTTON_LEFT, glfw.RELEASE, 0))
    q.append(("scroll", 0, -1.0))
    q.append(("key", glfw.KEY_A, 38, glfw.PRESS, 0))
    q.append(("char", ord("a")))
    q.append(("key", glfw.KEY_A, 38, glfw.RELEASE, 0))
    q.append(("key", glfw.KEY_ESCAPE, 9, glfw.PRESS, 0))
    q.append(("key", glfw.KEY_Q, 24, glfw.PRESS, 0))
    q.append(("key", glfw.KEY_W, 25, glfw.PRESS, 0))
    q.append(("focus", 0))
    w._handle_events()
    press = [e for e in got if e[0] == "press"]
    check("events: press", press and press[0][1] == 1, got)
    check("events: drag", any(e[0] == "drag" for e in got), got)
    check("events: release", ("release", 1) in got, got)
    check("events: wheel", ("wheel", -120) in got, got)
    check("events: key text", ("key", "a", "a") in got, got)
    check("events: key up", ("up", "a") in got, got)
    check("events: escape reaches the window", ("window-esc",) in got, got)
    check("events: break stops the window binding", ("view-q",) in got and ("window-q",) not in got, got)
    check("events: focus loss lets go of held keys", ("up", "w") in got and ("up", "q") in got, got)

    got.clear()
    v.event_generate("<Button-1>", x=5, y=6)
    check("events: event_generate", ("press", 1, 5, 6) in got, got)

    # a gamepad, as GLFW reports one: the left stick's keys and a bound button, and the menus' while not playing
    from types import SimpleNamespace
    from andopy_gui import gamepad
    buttons = [0] * 15
    axes = [0.0, -1.0, 0.0, 0.0, -1.0, 1.0]
    real = {n: getattr(glfw, n) for n in ("joystick_present", "joystick_is_gamepad", "get_gamepad_state",
                                          "get_gamepad_name")}
    glfw.joystick_present = glfw.joystick_is_gamepad = lambda j: j == 2
    glfw.get_gamepad_state = lambda j: SimpleNamespace(buttons=buttons, axes=axes)
    glfw.get_gamepad_name = lambda j: b"Test pad"
    gamepad._seen["at"] = -9.0
    try:
        got.clear()
        pads = gamepad.layer(v)
        pads.bind({"a": "space", "rt": "f"})
        pads.playing = True
        axes[1], axes[5] = 0.0, -1.0
        buttons[glfw.GAMEPAD_BUTTON_A] = 1
        v.begin()
        v.end()
        check("gamepad: a button held since the menu does nothing", not got, got)
        buttons[glfw.GAMEPAD_BUTTON_A] = 0
        v.begin()
        v.end()
        axes[1], axes[5] = -1.0, 1.0
        buttons[glfw.GAMEPAD_BUTTON_A] = 1
        v.begin()
        v.end()
        check("gamepad: its stick and buttons are keys", {e[1] for e in got if e[0] == "key"} == {"w", "space", "f"},
              got)
        check("gamepad: its name and trigger", pads.state.name == "Test pad" and pads.state.axes["rt"] == 1.0
              and pads.active, pads.state)
        pads.playing = False
        buttons[glfw.GAMEPAD_BUTTON_A] = 0
        axes[1], axes[5] = 0.0, -1.0
        v.begin()
        v.end()
        check("gamepad: letting go lets go", {e[1] for e in got if e[0] == "up"} == {"w", "space", "f"}, got)
        glfw.joystick_present = lambda j: False
        gamepad._seen["at"] = -9.0
        v.begin()
        v.end()
        check("gamepad: unplugged", not pads.connected and not pads.active)
    finally:
        for n, func in real.items():
            setattr(glfw, n, func)
        gamepad._seen.update(at=-9.0, ids=[])

    # timers
    fired = []
    w.after(1, lambda: fired.append(1))
    tid = w.after(1, lambda: fired.append(2))
    w.after_cancel(tid)
    import time
    t = time.monotonic()
    while not fired and time.monotonic() - t < 2:
        w.update()
    check("events: after/after_cancel", fired == [1], fired)
    check("events: keysym table", D._keysym(glfw.KEY_LEFT, 0, 0)[0] == "Left"
          and D._keysym(glfw.KEY_SPACE, 0, 0)[0] == "space"
          and D._keysym(glfw.KEY_ENTER, 0, 0)[0] == "Return")
    w.destroy()


# ---------------------------------------------------------------- native libraries

def test_native():
    import andopy_audio
    from andopy_gui import imgui
    from andopy_gui import gl
    from andopy_gui.gl import gles as g
    # imgui: one frame into an offscreen view
    try:
        imgui._runtime._load()
        ok = True
    except Exception as e:  # noqa: BLE001
        ok = False
        print(e)
    check("native: imgui loads", ok)
    try:
        andopy_audio._load()
        ok = True
    except Exception as e:  # noqa: BLE001
        ok = False
        print(e)
    check("native: audio loads", ok)
    seen = []

    def gui():
        imgui.begin("Hello")
        imgui.text("PC")
        imgui.end()
        seen.append(1)
        return len(seen) < 3
    v = gl.window("imgui", width=320, height=240)
    try:
        imgui.run(gui, view=v)
    except TypeError:
        imgui.run(gui, title="imgui")
    check("native: imgui frames", len(seen) >= 3, seen)
    check("native: imgui GL clean", g.glGetError() == 0)


# ---------------------------------------------------------------- the games and the CLI

def test_built_twice(_out=None):
    """Two programs that need the same library at once, the first time: each gets it."""
    if sys.platform == "win32":
        return
    code = ("import os, sys, time; sys.path.insert(0, %r); move = os.replace\n"
            "os.replace = lambda a, b: (time.sleep(float(sys.argv[1])), move(a, b))\n"  # (one is first)
            "import andopy_pc, ctypes; from andopy_pc import native\n"
            "ctypes.CDLL(native.ensure('andopy_voxel', andopy_pc.cpp_dir(), quiet=True))") % os.path.join(ROOT, "pc")
    with tempfile.TemporaryDirectory(prefix="andopy-twice-") as cache:
        two = [subprocess.Popen([sys.executable, "-c", code, wait], env=dict(os.environ, ANDOPY_PC_CACHE=cache),
                                stderr=subprocess.PIPE, text=True) for wait in ("3", "6")]
        said = [p.communicate(timeout=600)[1] for p in two]
        check("built twice at once: both have it", [p.returncode for p in two] == [0, 0], said)
        left = [f for _, _, files in os.walk(cache) for f in files]
        check("built twice at once: nothing's left over", len(left) == 1, left)


def test_bare_build(_out=None):
    """The libraries build in a Python without setuptools or distutils (a new virtual environment), and with no
    compiler either it says what to install."""
    if sys.platform == "win32":
        return
    code = ("import os, sys; sys.path.insert(0, %r); sys.modules['setuptools'] = sys.modules['distutils'] = None\n"
            "import andopy_pc, ctypes; from andopy_pc import native\n"
            "for name in native.LIBRARIES: ctypes.CDLL(native.ensure(name, andopy_pc.cpp_dir(), quiet=True), "
            "os.RTLD_NOW)\n"
            "print(type(native._compiler()).__name__)") % os.path.join(ROOT, "pc")
    with tempfile.TemporaryDirectory(prefix="andopy-bare-") as cache:
        env = dict(os.environ, ANDOPY_PC_CACHE=cache)
        r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=1200)
        check("bare build: without setuptools", r.returncode == 0 and r.stdout.strip() == "_Direct", r.stderr[-800:])
        env.update(ANDOPY_PC_CACHE=os.path.join(cache, "none"), PATH=cache)
        env.pop("CC", None), env.pop("CXX", None)
        r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
        check("bare build: no compiler is said plainly", r.returncode == 1 and "compiler" in r.stderr
              and "Traceback" not in r.stderr, r.stderr[-800:])


def cli(*args, env=None, timeout=1200):
    e = dict(os.environ)
    e.update(env or {})
    return subprocess.run([sys.executable, os.path.join(PC, "andopy.py"), *args], env=e, timeout=timeout,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def test_import(_out=None):
    """andopy import makes a program of a model, which makes the model again; what's wrong with a file is said."""
    with tempfile.TemporaryDirectory(prefix="andopy-import-") as d:
        obj = os.path.join(d, "Crate.obj")
        with open(obj, "w") as f:
            f.write("".join(f"v {x} {y} {z}\n" for x in (0, 2) for y in (0, 1) for z in (0, 3))
                    + "f 1 2 4 3\nf 5 7 8 6\nf 1 5 6 2\nf 3 4 8 7\nf 1 3 7 5\nf 2 6 8 4\n")
        r = cli("import", obj, "--height", "0.5")
        made = os.path.join(d, "crate.py")
        check("import: a program", r.returncode == 0 and "box 1" in r.stdout and os.path.exists(made), r.stdout[-800:])
        r = cli("run", made, os.path.join(d, "again.glb"))
        check("import: which builds it", r.returncode == 0 and os.path.exists(os.path.join(d, "again.glb")),
              r.stdout[-800:])
        with open(os.path.join(d, "Slab.fbx"), "w") as f:
            f.write("""; FBX 7.4.0 project file
FBXHeaderExtension:  {
    FBXVersion: 7400
}
GlobalSettings:  {
    Properties70:  {
        P: "UnitScaleFactor", "double", "Number", "",100
    }
}
Objects:  {
    Geometry: 1, "Geometry::", "Mesh" {
        Vertices: *24 {
            a: 0,0,0, 0,0,3, 0,1,0, 0,1,3, 2,0,0, 2,0,3, 2,1,0, 2,1,3
        }
        PolygonVertexIndex: *24 {
            a: 0,1,3,-3, 4,6,7,-6, 0,4,5,-2, 2,3,7,-7, 0,2,6,-5, 1,5,7,-4
        }
    }
    Model: 2, "Model::slab", "Mesh" {
    }
}
Connections:  {
    C: "OO",1,2
    C: "OO",2,0
}
""")
        r = cli("import", os.path.join(d, "Slab.fbx"))
        check("import: an .fbx too", r.returncode == 0 and "box 1" in r.stdout and "2 x 1 x 3 m" in r.stdout,
              r.stdout[-800:])
        with open(os.path.join(d, "old.fbx"), "wb") as f:
            f.write(b"Kaydara FBX Binary  \0")
        r = cli("import", os.path.join(d, "old.fbx"))
        check("import: one that can't be read is told what to do", r.returncode != 0 and "Blender" in r.stdout
              and "Traceback" not in r.stdout, r.stdout[-800:])
    r = cli("--help")
    check("import: is in the help", "import" in r.stdout and r.returncode == 0, r.stdout[-800:])


def test_info_without_a_display(_out=None):
    """andopy info says what isn't there, on a computer with no screen, and goes on."""
    if not sys.platform.startswith("linux"):
        return
    r = cli("info", env={"DISPLAY": "", "WAYLAND_DISPLAY": ""}, timeout=300)
    check("info: without a display", r.returncode == 0 and "OpenGL: not available" in r.stdout
          and "headset: not available" in r.stdout and "Cython:" in r.stdout, r.stdout[-2000:])


def test_shared_modules(_out=None):
    """Every module of Andopy's that its libraries use is there on a PC, from a checkout and in the wheel."""
    sys.path.insert(0, PC)
    import andopy_pc
    app = os.path.join(ROOT, "app", "src", "main", "python")
    only = {"andopy_cc", "andopy_missing", "andopy_native", "andopy_runner"}      # the Android app's own
    mine = {f[:-3] for f in os.listdir(app) if f.startswith("andopy_") and f.endswith(".py")} - only
    check("pc: every shared module can be imported", mine <= set(andopy_pc.SHARED), mine - set(andopy_pc.SHARED))
    program = os.path.join(tempfile.mkdtemp(), "space.py")
    with open(program, "w") as f:
        f.write("from andopy_gui.maker import cosmos_game, cosmos_make\nimport andopy_noise\n"
                "print('native noise', andopy_noise.use())\n")
    r = cli("run", program)
    check("pc: a space game's libraries", r.returncode == 0 and "native noise True" in r.stdout, r.stdout[-800:])


def test_games(out):
    for game in ("rts_skirmish", "fps_crypt", "rpg_village"):
        shot = os.path.join(out, game + ".png")
        r = cli("run", os.path.join(EXAMPLES, game + ".py"),
                env={"ANDOPY_FRAMES": "120", "ANDOPY_SCREENSHOT": shot, "ANDOPY_WINDOW": "640x400"})
        check(f"game {game}: runs", r.returncode == 0, r.stdout[-2000:])
        check(f"game {game}: screenshot", os.path.exists(shot) and png_size(shot)[0] > 100)


def test_headset(out):
    """andopy run --vr, in a window of its own, with a runtime made for the tests and with none."""
    if not sys.platform.startswith("linux"):
        return
    lib, about = os.path.join(out, "libfake_runtime.so"), os.path.join(out, "fake.json")
    subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-I" + os.path.join(ROOT, "app/src/main/cpp"),
                    os.path.join(ROOT, "tests", "xr", "fake_runtime.c"), "-o", lib, "-ldl"], check=True)
    with open(about, "w") as f:
        f.write('{"runtime": {"library_path": "%s"}}' % lib)
    game = os.path.join(out, "turning.py")
    with open(game, "w") as f:
        f.write("""
from andopy_gui import gl, vr
from andopy_gui.gl import gles as g
view, n = gl.window("Turning"), []
def draw(f):
    n.append(f.width)
    g.glClearColor(0.9, 0.3, 0.1, 1.0)
    g.glClear(g.GL_COLOR_BUFFER_BIT)
gl.run(view, draw)
print("frames", len(n), "headset", vr.stage(view) is not None and vr.stage(view).headset.name)
""")
    shot = os.path.join(out, "headset.png")
    env = {"ANDOPY_FRAMES": "30", "ANDOPY_SCREENSHOT": shot, "ANDOPY_WINDOW": "640x400", "XR_RUNTIME_JSON": about}
    r = cli("run", "--vr", game, env=env)
    check("headset: the game runs in it", r.returncode == 0 and "headset Fake headset" in r.stdout, r.stdout[-2000:])
    check("headset: the window shows what it sees", os.path.exists(shot) and png_size(shot)[0] > 100)
    r = cli("run", "--vr", game, env=dict(env, XR_RUNTIME_JSON=os.path.join(out, "none.json")))
    check("headset: with none, the window it is", r.returncode == 0 and "no OpenXR runtime" in r.stdout and
          "headset False" in r.stdout, r.stdout[-2000:])


def test_maker(out):
    folder = os.path.join(out, "maker_game")
    shot = os.path.join(out, "maker.png")
    r = cli("maker", folder, "--preset", "crypt",
            env={"ANDOPY_FRAMES": "90", "ANDOPY_SCREENSHOT": shot, "ANDOPY_WINDOW": "800x500"})
    check("maker: the editor runs", r.returncode == 0, r.stdout[-2000:])
    check("maker: makes the project", os.path.exists(os.path.join(folder, "game.json"))
          and os.path.exists(os.path.join(folder, "scripts", "crypt.py")))
    check("maker: screenshot", os.path.exists(shot) and png_size(shot)[0] > 100)
    shot = os.path.join(out, "maker_play.png")
    r = cli("play", folder, env={"ANDOPY_FRAMES": "60", "ANDOPY_SCREENSHOT": shot, "ANDOPY_WINDOW": "640x400"})
    check("maker: play runs the game", r.returncode == 0 and os.path.exists(shot), r.stdout[-2000:])
    r = cli("maker", folder, "--preset", "nothing")
    check("maker: an unknown preset is refused", r.returncode != 0 and "no preset" in r.stdout, r.stdout[-500:])


def test_compile(out):
    script = os.path.join(out, "prog.py")
    with open(script, "w") as f:
        f.write("import sys\n"
                "def tint(hit):\n"
                "    return (1, 1, 1, 1) if hit else (0.6, 0.55, 0.5, 1)\n"
                "def total(n):\n"
                "    s = 0\n"
                "    for i in range(n):\n"
                "        s += i * i\n"
                "    return s\n"
                "if __name__ == '__main__':\n"
                "    print(tint(True), tint(False), total(10), __file__.endswith('prog.py'))\n")
    r = cli("compile", script, timeout=900)
    check("compile: builds", r.returncode == 0, r.stdout[-3000:])
    check("compile: no warnings", "warning" not in r.stdout.lower(), r.stdout[-2000:])
    built = os.path.join(out, "__andopy_build__")
    libs = [n for n in os.listdir(built) if n.endswith((".so", ".pyd"))] if os.path.isdir(built) else []
    check("compile: extension", len(libs) == 1, libs)
    r = cli("run", script)
    check("compile: runs", r.returncode == 0 and "(1, 1, 1, 1) (0.6, 0.55, 0.5, 1) 285 True" in r.stdout,
          r.stdout[-2000:])
    sys.path.insert(0, PC)
    from andopy_pc import cython as cy
    check("compile: used", cy.compiled_module(script) is not None)
    with open(script, "a") as f:
        f.write("# changed\n")
    check("compile: stale after a change", cy.compiled_module(script) is None)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--api":
        try:
            test_api(sys.argv[2])
        except Exception:
            traceback.print_exc()
            failures.append("api " + sys.argv[2])
        sys.exit(1 if failures else 0)
    if len(sys.argv) > 1 and sys.argv[1] == "--window":
        setup()
        for t in (test_events, test_native):
            try:
                t()
            except Exception:
                traceback.print_exc()
                failures.append(t.__name__)
        sys.exit(1 if failures else 0)

    for api in ("gl", "core", "es"):
        r = subprocess.run([sys.executable, __file__, "--api", api], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, timeout=600)
        if r.returncode == 3:
            print(f"[{api}] skipped:", r.stdout.strip().splitlines()[-1])
            continue
        print(f"[{api}]", "ok" if r.returncode == 0 else "FAILED")
        if r.returncode:
            print(r.stdout[-4000:])
            failures.append("api " + api)
    r = subprocess.run([sys.executable, __file__, "--window"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, timeout=600)
    print("[events, native]", "ok" if r.returncode == 0 else "FAILED")
    if r.returncode:
        print(r.stdout[-4000:])
        failures.append("events/native")
    if not QUICK:
        out = tempfile.mkdtemp(prefix="andopy-pc-")
        for t in (test_info_without_a_display, test_shared_modules, test_import, test_games, test_headset, test_maker,
                  test_compile, test_built_twice, test_bare_build):
            try:
                t(out)
            except Exception:
                traceback.print_exc()
                failures.append(t.__name__)
    if failures:
        print(f"{len(failures)} failure(s):", ", ".join(failures))
        sys.exit(1)
    print("all PC tests passed")


if __name__ == "__main__":
    main()
