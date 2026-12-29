"""GL views on a PC (Andopy for PC): GLFW windows behind the same API as Andopy's GLView.

    view = gl.window("Game")          # a desktop window (1280x720, or $ANDOPY_WINDOW: "1600x900", "fullscreen")
    view.master.bind("<KeyPress>", lambda e: print(e.keysym))
    gl.run(view, draw)

What programs written for Andopy see:

- gl.window() returns a GLView filling a window; view.master is that window, with the parts of tkinter's
  Tk that games use: title, geometry, bind, protocol("WM_DELETE_WINDOW", ...), after, update, destroy,
  attributes("-fullscreen", True).
- The mouse is finger 0: "<Button-1>", "<B1-Motion>" and "<ButtonRelease-1>" carry event.pointer = 0, so
  andopy_gui.touch (sticks, drags, buttons, Dear ImGui) works unchanged. Buttons 2 and 3, "<Motion>",
  "<MouseWheel>" (event.delta: 120 a notch), "<Key>"/"<KeyPress>"/"<KeyRelease>" with Tk's keysyms,
  "<Configure>", "<FocusIn>"/"<FocusOut>" and "<Destroy>" arrive too, through Tk's bindtags (the view,
  then its window, then "all"; "break" stops them).
- Event coordinates are in Tk units: pixels divided by frame.scale, the monitor's content scale (1 on
  most PCs, 2 on a Retina Mac; $ANDOPY_SCALE overrides it).
- OpenGL: an OpenGL ES 3.0 program runs on desktop OpenGL 3.3 (4.1 core on macOS). Shaders starting
  "#version 300 es" are compiled as "#version 330 core"; gl_PointSize, seamless cube maps and the
  default vertex array behave as on OpenGL ES. $ANDOPY_GL_API picks the context: "gl" (compatibility
  3.3, the default except on macOS), "core", or "es" (a real OpenGL ES 3.0 context, where the driver has
  one). gles.api() says which one is running.

Several windows can be open; they share textures, buffers and shaders (not vertex arrays or framebuffers,
which OpenGL keeps per context). tkinter itself is the real Tk on a PC: Tk windows keep working while
gl.run draws, but a GLView can't be put inside a Tk window.
"""

import atexit
import math
import os
import sys
import time

from andopy_gui import gamepad
from andopy_gui.gl._frame import Frame

try:
    import glfw
except ImportError:  # reported when a view is made, with how to get it
    glfw = None

__all__ = ["GLView", "OffscreenView", "Window", "available", "run", "window", "context", "default_root"]


class _Unavailable(RuntimeError):
    pass


def _error(msg):
    from andopy_gui.gl.gles import GLError
    return GLError(msg)


# --------------------------------------------------------------------------- the GL context

_ctx = None          # the _Context everything shares
_errors = []         # GLFW's error messages since the last check


class _Context:
    """The first GLFW window, hidden until a view claims it: its context is current from the start, so GL
    functions can be loaded (and textures made) before any window is shown."""

    def __init__(self, handle, api, version, glsl):
        self.handle = handle
        self.api = api              # "gl", "core" or "es"
        self.version = version      # (major, minor)
        self.glsl = glsl            # the #version line shaders are given
        self.claimed = False        # a Window uses handle now
        self.vaos = {}              # handle -> the vertex array bound by default in core contexts


def _on_glfw_error(code, desc):
    _errors.append(desc.decode("utf-8", "replace") if isinstance(desc, bytes) else str(desc))


def _attempts():
    want = os.environ.get("ANDOPY_GL_API", "").strip().lower()
    # 3.3 will do for drawing, but headsets' programs want 4.x, and some drivers give just what they're asked for
    gl_compat = [("gl", 4, 6), ("gl", 4, 5), ("gl", 4, 3), ("gl", 3, 3)]
    core = ("core", 4, 1) if sys.platform == "darwin" else ("core", 3, 3)
    es = ("es", 3, 0)
    order = {"gl": [*gl_compat, core, es], "core": [core, es], "es": [es, *gl_compat, core]}.get(want)
    if order is None:
        order = [core, ("core", 3, 2)] if sys.platform == "darwin" else [*gl_compat, core, es]
    return order


def _hints(api, major, minor, visible=False):
    glfw.default_window_hints()
    glfw.window_hint(glfw.VISIBLE, visible)
    glfw.window_hint(glfw.RED_BITS, 8)
    glfw.window_hint(glfw.GREEN_BITS, 8)
    glfw.window_hint(glfw.BLUE_BITS, 8)
    glfw.window_hint(glfw.ALPHA_BITS, 8)
    glfw.window_hint(glfw.DEPTH_BITS, 24)
    glfw.window_hint(glfw.STENCIL_BITS, 8)
    samples = os.environ.get("ANDOPY_MSAA", "")
    if samples.isdigit():
        glfw.window_hint(glfw.SAMPLES, int(samples))
    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, major)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, minor)
    if api == "es":
        glfw.window_hint(glfw.CLIENT_API, glfw.OPENGL_ES_API)
        if sys.platform.startswith("linux"):
            glfw.window_hint(glfw.CONTEXT_CREATION_API, glfw.EGL_CONTEXT_API)
    else:
        glfw.window_hint(glfw.CLIENT_API, glfw.OPENGL_API)
        if api == "core":
            glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
            glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, True)
        elif (major, minor) >= (3, 2):
            glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_COMPAT_PROFILE)
    if sys.platform == "darwin":
        glfw.window_hint(glfw.COCOA_RETINA_FRAMEBUFFER, True)


def context():
    """The shared context (made on first use). Raises GLError where no OpenGL window can be opened."""
    global _ctx
    if _ctx is not None:
        return _ctx
    if glfw is None:
        raise _error("OpenGL on a PC needs the glfw package: pip install glfw (or pip install andopy-pc)")
    glfw.set_error_callback(_on_glfw_error)
    if not glfw.init():
        raise _error("couldn't start GLFW (is there a display?): " + "; ".join(_errors[-3:]))
    atexit.register(_shutdown)
    tried = []
    for api, major, minor in _attempts():
        _hints(api, major, minor)
        del _errors[:]
        handle = glfw.create_window(64, 64, "Andopy", None, None)
        if not handle:
            tried.append(f"{api} {major}.{minor}: " + ("; ".join(_errors) or "refused"))
            continue
        glfw.make_context_current(handle)
        glsl = "#version 300 es" if api == "es" else (
            "#version 330 core" if (major, minor) >= (3, 3) else "#version 150 core")
        _ctx = _Context(handle, api, (major, minor), glsl)
        _prepare(handle)
        return _ctx
    raise _error("couldn't make an OpenGL context: " + " | ".join(tried))


def _prepare(handle):
    """What an OpenGL ES program expects of a context, on desktop OpenGL: points sized by gl_PointSize,
    seamless cube maps, a vertex array always bound (core profiles have no default one)."""
    import ctypes
    ctx = _ctx
    if ctx.api == "es":
        return
    glEnable = _proc("glEnable", None, ctypes.c_uint32)
    glGetError = _proc("glGetError", ctypes.c_uint32)
    for cap in (0x8642, 0x884F) + ((0x8861,) if ctx.api == "gl" else ()):
        # GL_PROGRAM_POINT_SIZE, GL_TEXTURE_CUBE_MAP_SEAMLESS, GL_POINT_SPRITE (compatibility only)
        glEnable(cap)
    glGetError()
    if ctx.api == "core":
        gen = _proc("glGenVertexArrays", None, ctypes.c_int32, ctypes.c_void_p)
        bind = _proc("glBindVertexArray", None, ctypes.c_uint32)
        vao = ctypes.c_uint32(0)
        gen(1, ctypes.byref(vao))
        bind(vao.value)
        ctx.vaos[_key(handle)] = vao.value


def _key(handle):
    """A GLFW window handle as a dict key (they are ctypes pointers)."""
    import ctypes
    return ctypes.cast(handle, ctypes.c_void_p).value if handle else 0


def _proc(name, restype, *argtypes):
    import ctypes
    addr = proc_address(name)
    if not addr:
        raise _error(f"{name} isn't in this OpenGL driver")
    factory = ctypes.WINFUNCTYPE if sys.platform == "win32" else ctypes.CFUNCTYPE
    return factory(restype, *argtypes)(addr)


def proc_address(name):
    """The address of an OpenGL function in the shared context's driver (0 when there's none)."""
    context()
    return glfw.get_proc_address(name) or 0


def default_vao_for_current():
    """In a core context, the vertex array standing in for OpenGL ES's default one (0 elsewhere)."""
    if _ctx is None or _ctx.api != "core":
        return 0
    return _ctx.vaos.get(_key(glfw.get_current_context()), 0)


def api():
    """"gl", "core" or "es": the kind of context running (see the module docs)."""
    return context().api


def _shutdown():
    global _ctx
    for w in list(_windows):
        try:
            w._close_handle()
        except Exception:
            pass
    if glfw is not None:
        try:
            glfw.terminate()
        except Exception:
            pass
    _ctx = None


def available():
    """Whether OpenGL windows can be opened here."""
    try:
        context()
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------- events

_MOD_SHIFT, _MOD_LOCK, _MOD_CONTROL, _MOD_ALT = 1, 2, 4, 8
_BUTTON_BITS = {1: 256, 2: 512, 3: 1024, 4: 2048, 5: 4096}
_TYPES = {"KeyPress": "2", "KeyRelease": "3", "ButtonPress": "4", "ButtonRelease": "5", "Motion": "6",
          "Enter": "7", "Leave": "8", "FocusIn": "9", "FocusOut": "10", "Destroy": "17", "Configure": "22",
          "MouseWheel": "38"}
_TYPE_ALIASES = {"Key": "KeyPress", "Button": "ButtonPress", "Double": None}
_MODIFIERS = {"Shift": _MOD_SHIFT, "Lock": _MOD_LOCK, "Control": _MOD_CONTROL, "Alt": _MOD_ALT,
              "Mod1": _MOD_ALT, "Option": _MOD_ALT, "Meta": _MOD_ALT, "Command": 16, "Mod2": 16,
              "B1": 256, "B2": 512, "B3": 1024, "B4": 2048, "B5": 4096,
              "Button1": 256, "Button2": 512, "Button3": 1024}


class Event:
    """A tkinter-like event. x, y are Tk units in the widget; fx, fy the same as floats; ms a monotonic
    time in milliseconds; pointer 0 for the mouse (andopy_gui.touch's finger)."""

    def __init__(self, kind, widget, **kw):
        self.type = _TYPES.get(kind, kind)
        self.kind = kind
        self.widget = widget
        self.x = self.y = 0
        self.fx = self.fy = 0.0
        self.x_root = self.y_root = 0
        self.num = "??"
        self.delta = 0
        self.keysym = "??"
        self.keycode = 0
        self.keysym_num = 0
        self.char = ""
        self.state = 0
        self.width = self.height = 0
        self.pointer = 0
        self.serial = 0
        self.send_event = False
        self.ms = time.monotonic() * 1000.0
        self.time = int(self.ms) & 0x7FFFFFFF
        self.__dict__.update(kw)

    def __repr__(self):
        keys = ("x", "y", "keysym", "char", "num", "delta", "width", "height")
        parts = [f"{k}={getattr(self, k)!r}" for k in keys if getattr(self, k) not in (0, "", "??")]
        return f"<{self.kind} event {' '.join(parts)}>"


def _parse(sequence):
    """A Tk event sequence's last pattern -> (kind, detail or None, modifier mask, double)."""
    s = sequence.strip()
    if not (s.startswith("<") and s.endswith(">")):
        if len(s) == 1:
            return ("KeyPress", s, 0, False)
        raise ValueError(f"unsupported event sequence {sequence!r}")
    parts = s[1:-1].split("-")
    mods, double, kind, detail = 0, False, None, None
    for i, p in enumerate(parts):
        if p in ("Double", "Triple"):
            double = True
        elif p in _MODIFIERS and kind is None and i < len(parts) - 1:
            mods |= _MODIFIERS[p]
        elif kind is None and (p in _TYPES or p in _TYPE_ALIASES):
            kind = _TYPE_ALIASES.get(p) or p
        elif kind is None and p.isdigit():
            kind, detail = "ButtonPress", p
        elif kind is None and i == len(parts) - 1:
            kind, detail = "KeyPress", p      # <Escape>, <a>, <Control-s>
        elif detail is None:
            detail = p
        else:
            raise ValueError(f"unsupported event sequence {sequence!r}")
    if kind is None:
        raise ValueError(f"unsupported event sequence {sequence!r}")
    if kind == "MouseWheel":
        detail = None
    return (kind, detail, mods, double)


class _Bindable:
    """bind/unbind with Tk's rules: one binding (the most specific match) per bindtag runs."""

    def _bind_table(self):
        t = self.__dict__.get("_bindings")
        if t is None:
            t = self.__dict__["_bindings"] = {}
        return t

    def bind(self, sequence=None, func=None, add=None):
        table = self._bind_table()
        if sequence is None:
            return tuple(table)
        if func is None:
            return table.get(sequence, ([], None))[0] and sequence
        pattern = _parse(sequence)
        funcs = table[sequence][0] if (add and sequence in table) else []
        funcs.append(func)
        table[sequence] = (funcs, pattern)
        return f"{id(func)}{sequence}"

    def unbind(self, sequence, funcid=None):
        table = self._bind_table()
        if sequence not in table:
            return
        if funcid is None:
            del table[sequence]
            return
        funcs = [f for f in table[sequence][0] if f"{id(f)}{sequence}" != funcid]
        if funcs:
            table[sequence] = (funcs, table[sequence][1])
        else:
            del table[sequence]

    def bind_all(self, sequence=None, func=None, add=None):
        return _ALL.bind(sequence, func, add)

    def unbind_all(self, sequence):
        _ALL.unbind(sequence)

    def _match(self, ev):
        best, score = None, -1
        for funcs, (kind, detail, mods, double) in self.__dict__.get("_bindings", {}).values():
            if kind != ev.kind or (mods & ev.state) != mods:
                continue
            if double and getattr(ev, "clicks", 1) < 2:
                continue
            if detail is not None:
                if kind in ("ButtonPress", "ButtonRelease"):
                    if str(ev.num) != detail:
                        continue
                elif detail != ev.keysym:
                    continue
            s = (2 if detail is not None else 0) + bin(mods).count("1") * 4 + (8 if double else 0)
            if s > score:
                best, score = funcs, s
        return best


class _AllTag(_Bindable):
    pass


_ALL = _AllTag()


def _dispatch(ev, tags):
    for tag in tags:
        funcs = tag._match(ev)
        if not funcs:
            continue
        for fn in list(funcs):
            if _call(fn, ev) == "break":
                return "break"
    return None


def _call(fn, *args):
    try:
        return fn(*args)
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException:
        # Like Tk: report the error and keep going
        import traceback
        print("Exception in Tkinter callback", file=sys.stderr)
        traceback.print_exc()
        return None


# GLFW key -> Tk keysym
_KEYSYMS = {}


def _keysyms():
    if _KEYSYMS:
        return _KEYSYMS
    k = _KEYSYMS
    named = {
        "SPACE": "space", "APOSTROPHE": "apostrophe", "COMMA": "comma", "MINUS": "minus", "PERIOD": "period",
        "SLASH": "slash", "SEMICOLON": "semicolon", "EQUAL": "equal", "LEFT_BRACKET": "bracketleft",
        "BACKSLASH": "backslash", "RIGHT_BRACKET": "bracketright", "GRAVE_ACCENT": "grave",
        "ESCAPE": "Escape", "ENTER": "Return", "TAB": "Tab", "BACKSPACE": "BackSpace", "INSERT": "Insert",
        "DELETE": "Delete", "RIGHT": "Right", "LEFT": "Left", "DOWN": "Down", "UP": "Up", "PAGE_UP": "Prior",
        "PAGE_DOWN": "Next", "HOME": "Home", "END": "End", "CAPS_LOCK": "Caps_Lock",
        "SCROLL_LOCK": "Scroll_Lock", "NUM_LOCK": "Num_Lock", "PRINT_SCREEN": "Print", "PAUSE": "Pause",
        "KP_DECIMAL": "KP_Decimal", "KP_DIVIDE": "KP_Divide", "KP_MULTIPLY": "KP_Multiply",
        "KP_SUBTRACT": "KP_Subtract", "KP_ADD": "KP_Add", "KP_ENTER": "KP_Enter", "KP_EQUAL": "KP_Equal",
        "LEFT_SHIFT": "Shift_L", "LEFT_CONTROL": "Control_L", "LEFT_ALT": "Alt_L", "LEFT_SUPER": "Super_L",
        "RIGHT_SHIFT": "Shift_R", "RIGHT_CONTROL": "Control_R", "RIGHT_ALT": "Alt_R",
        "RIGHT_SUPER": "Super_R", "MENU": "Menu",
    }
    for name, sym in named.items():
        code = getattr(glfw, "KEY_" + name, None)
        if code is not None:
            k[code] = sym
    for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        k[getattr(glfw, "KEY_" + c)] = c.lower()
    for d in range(10):
        k[getattr(glfw, f"KEY_{d}")] = str(d)
        k[getattr(glfw, f"KEY_KP_{d}")] = f"KP_{d}"
    for n in range(1, 26):
        code = getattr(glfw, f"KEY_F{n}", None)
        if code is not None:
            k[code] = f"F{n}"
    return k


_CHAR_KEYSYMS = {" ": "space", "'": "apostrophe", ",": "comma", "-": "minus", ".": "period", "/": "slash",
                 ";": "semicolon", "=": "equal", "[": "bracketleft", "\\": "backslash", "]": "bracketright",
                 "`": "grave", "!": "exclam", "@": "at", "#": "numbersign", "$": "dollar", "%": "percent",
                 "^": "asciicircum", "&": "ampersand", "*": "asterisk", "(": "parenleft", ")": "parenright",
                 "_": "underscore", "+": "plus", "{": "braceleft", "}": "braceright", "|": "bar",
                 ":": "colon", '"': "quotedbl", "<": "less", ">": "greater", "?": "question",
                 "~": "asciitilde"}
_SHIFTED = dict(zip("1234567890-=[]\\;',./`", "!@#$%^&*()_+{}|:\"<>?~"))
_CONTROL_CHARS = {"Return": "\r", "KP_Enter": "\r", "Tab": "\t", "BackSpace": "\b", "Escape": "\x1b",
                  "Delete": "\x7f"}


def _keysym(key, scancode, mods):
    """Tk's keysym for a GLFW key, following the keyboard layout for printable keys."""
    table = _keysyms()
    name = None
    try:
        name = glfw.get_key_name(key, scancode)
    except Exception:
        pass
    if isinstance(name, bytes):
        name = name.decode("utf-8", "replace")
    if name and len(name) == 1 and not (glfw.KEY_KP_0 <= key <= glfw.KEY_KP_EQUAL):
        ch = name
        if mods & glfw.MOD_SHIFT:
            ch = ch.upper() if ch.isalpha() else _SHIFTED.get(ch, ch)
        elif ch.isalpha() and (mods & glfw.MOD_CAPS_LOCK):
            ch = ch.upper()
        return _CHAR_KEYSYMS.get(ch, ch), ch
    sym = table.get(key)
    if sym is None:
        return "??", ""
    if len(sym) == 1:
        ch = sym
        if mods & glfw.MOD_SHIFT:
            ch = ch.upper() if ch.isalpha() else _SHIFTED.get(ch, ch)
        return _CHAR_KEYSYMS.get(ch, ch), ch
    if sym in _CHAR_KEYSYMS.values():
        ch = next(c for c, s in _CHAR_KEYSYMS.items() if s == sym)
        if mods & glfw.MOD_SHIFT:
            ch = _SHIFTED.get(ch, ch)
        return _CHAR_KEYSYMS.get(ch, ch), ch
    return sym, _CONTROL_CHARS.get(sym, "")


def _state(mods, buttons):
    s = 0
    if mods & glfw.MOD_SHIFT:
        s |= _MOD_SHIFT
    if mods & glfw.MOD_CAPS_LOCK:
        s |= _MOD_LOCK
    if mods & glfw.MOD_CONTROL:
        s |= _MOD_CONTROL
    if mods & glfw.MOD_ALT:
        s |= _MOD_ALT
    if mods & glfw.MOD_SUPER:
        s |= 16
    for b in buttons:
        s |= _BUTTON_BITS.get(b, 0)
    return s


# --------------------------------------------------------------------------- windows

_windows = []            # open Windows, oldest first
_default_root = None
_timers = []             # [due, seq, callback, args]
_timer_seq = [0]


def _parse_geometry(text):
    import re
    m = re.match(r"^\s*(?:(\d+)x(\d+))?(?:([+-]\d+)([+-]\d+))?\s*$", str(text))
    if not m:
        raise ValueError(f"bad geometry {text!r}")
    w, h, x, y = m.groups()
    return (int(w) if w else None, int(h) if h else None, int(x) if x else None, int(y) if y else None)


class Window(_Bindable):
    """A desktop window, standing in for tkinter's Tk/Toplevel as a GLView's master."""

    def __init__(self, title="Andopy", width=None, height=None):
        self._title = str(title)
        self._size = (width, height)      # Tk units, None until a view or geometry() sets them
        self._pos = None
        self._handle = None
        self._view = None
        self._alive = True
        self._protocols = {}
        self._fullscreen = os.environ.get("ANDOPY_WINDOW", "").strip().lower() == "fullscreen"
        self._windowed = None             # (x, y, w, h) to come back to from fullscreen
        self._buttons = set()
        self._mods = 0
        self._cursor = (0.0, 0.0)
        self._clicks = (0, 0.0, None)     # count, time, button: for <Double-Button-1>
        self._queue = []
        self._pressed = {}                # GLFW key -> keysym it was pressed as
        self._last_size = None
        self._shown = False
        self.master = None
        self.children = {}
        _windows.append(self)

    # -- the GLFW window

    def _ensure(self):
        """The GLFW window, made (or the shared context's hidden one claimed) on first use."""
        if self._handle is not None:
            return self._handle
        if not self._alive:
            raise _error("the window was destroyed")
        ctx = context()
        w, h = self._initial_size()
        if not ctx.claimed:
            ctx.claimed = True
            handle = ctx.handle
            glfw.set_window_title(handle, self._title)
            glfw.set_window_size(handle, w, h)
        else:
            api, major, minor = ctx.api, ctx.version[0], ctx.version[1]
            _hints(api, major, minor)
            handle = glfw.create_window(w, h, self._title, None, ctx.handle)
            if not handle:
                raise _error("couldn't open a window: " + "; ".join(_errors[-3:]))
            current = glfw.get_current_context()
            glfw.make_context_current(handle)
            _prepare(handle)
            if current:
                glfw.make_context_current(current)
        self._handle = handle
        if self._pos is not None:
            glfw.set_window_pos(handle, *self._pos)
        self._install_callbacks(handle)
        return handle

    def _initial_size(self):
        """The window's size in screen coordinates."""
        w, h = self._size
        env = os.environ.get("ANDOPY_WINDOW", "").strip().lower()
        if (w is None or h is None) and "x" in env:
            try:
                w, h = (int(v) for v in env.split("x", 1))
                return max(64, w), max(64, h)
            except ValueError:
                pass
        s = self._screen_scale()
        return (max(64, int(round((w or 1280 / s) * s))), max(64, int(round((h or 720 / s) * s))))

    def _screen_scale(self):
        """Screen coordinates per Tk unit (1 except on Windows/Linux with display scaling; 1 on a Mac too,
        where screen coordinates are already points)."""
        forced = os.environ.get("ANDOPY_SCALE")
        cs = 1.0
        try:
            mon = glfw.get_primary_monitor()
            if mon:
                cs = glfw.get_monitor_content_scale(mon)[0] or 1.0
        except Exception:
            pass
        if sys.platform == "darwin":
            return float(forced) / max(cs, 1.0) if forced else 1.0
        return float(forced) if forced else cs

    def _show(self):
        handle = self._ensure()
        if not self._shown and not os.environ.get("ANDOPY_UNSEEN"):          # (a program that's only being tried)
            self._shown = True
            glfw.show_window(handle)
            if self._fullscreen:
                self._fullscreen = False
                self.attributes("-fullscreen", True)
            glfw.focus_window(handle)

    def _install_callbacks(self, handle):
        q = self._queue
        glfw.set_cursor_pos_callback(handle, lambda h, x, y: q.append(("motion", x, y)))
        glfw.set_mouse_button_callback(handle, lambda h, b, a, m: q.append(("button", b, a, m)))
        glfw.set_scroll_callback(handle, lambda h, dx, dy: q.append(("scroll", dx, dy)))
        glfw.set_key_callback(handle, lambda h, k, s, a, m: q.append(("key", k, s, a, m)))
        glfw.set_char_callback(handle, lambda h, c: q.append(("char", c)))
        glfw.set_window_focus_callback(handle, lambda h, f: q.append(("focus", f)))
        glfw.set_cursor_enter_callback(handle, lambda h, e: q.append(("enter", e)))
        glfw.set_window_close_callback(handle, lambda h: q.append(("close",)))
        glfw.set_framebuffer_size_callback(handle, lambda h, w, ht: q.append(("size",)))

    # -- geometry

    def _pixel_scale(self):
        """Framebuffer pixels per Tk unit."""
        forced = os.environ.get("ANDOPY_SCALE")
        if forced:
            try:
                return max(0.1, float(forced))
            except ValueError:
                pass
        if self._handle is None:
            return 1.0
        try:
            cs = glfw.get_window_content_scale(self._handle)[0]
        except Exception:
            cs = 0.0
        if cs > 0:
            return float(cs)
        ww = glfw.get_window_size(self._handle)[0]
        fw = glfw.get_framebuffer_size(self._handle)[0]
        return fw / ww if ww else 1.0

    def _cursor_to_units(self, x, y):
        """Cursor (screen coordinates in the window) -> Tk units."""
        h = self._handle
        ww, wh = glfw.get_window_size(h)
        fw, fh = glfw.get_framebuffer_size(h)
        sx = fw / ww if ww else 1.0
        sy = fh / wh if wh else 1.0
        s = self._pixel_scale()
        return x * sx / s, y * sy / s

    def winfo_width(self):
        if self._handle is None:
            return int(self._size[0] or 1)
        fw, _ = glfw.get_framebuffer_size(self._handle)
        return max(1, int(round(fw / self._pixel_scale())))

    def winfo_height(self):
        if self._handle is None:
            return int(self._size[1] or 1)
        _, fh = glfw.get_framebuffer_size(self._handle)
        return max(1, int(round(fh / self._pixel_scale())))

    def winfo_reqwidth(self):
        return self.winfo_width()

    def winfo_reqheight(self):
        return self.winfo_height()

    def winfo_rootx(self):
        return glfw.get_window_pos(self._handle)[0] if self._handle else 0

    def winfo_rooty(self):
        return glfw.get_window_pos(self._handle)[1] if self._handle else 0

    def winfo_x(self):
        return self.winfo_rootx()

    def winfo_y(self):
        return self.winfo_rooty()

    def winfo_exists(self):
        return 1 if self._alive else 0

    def winfo_ismapped(self):
        return 1 if (self._alive and self._shown) else 0

    def winfo_toplevel(self):
        return self

    def _video_mode(self):
        context()
        mon = glfw.get_primary_monitor()
        return glfw.get_video_mode(mon) if mon else None

    def winfo_screenwidth(self):
        mode = self._video_mode()
        return int(mode.size.width) if mode else 1920

    def winfo_screenheight(self):
        mode = self._video_mode()
        return int(mode.size.height) if mode else 1080

    def winfo_fpixels(self, distance):
        return float(str(distance).rstrip("p") or 0)

    def geometry(self, text=None):
        if text is None:
            x, y = (glfw.get_window_pos(self._handle) if self._handle else (0, 0))
            return f"{self.winfo_width()}x{self.winfo_height()}+{x}+{y}"
        w, h, x, y = _parse_geometry(text)
        if w is not None:
            self._size = (w, h)
            if self._handle is not None:
                s = self._screen_scale()
                glfw.set_window_size(self._handle, int(w * s), int(h * s))
        if x is not None:
            self._pos = (x, y)
            if self._handle is not None:
                glfw.set_window_pos(self._handle, x, y)
        return ""

    wm_geometry = geometry

    def minsize(self, width=None, height=None):
        if self._handle is not None and width is not None:
            glfw.set_window_size_limits(self._handle, int(width), int(height or width),
                                        glfw.DONT_CARE, glfw.DONT_CARE)

    def maxsize(self, width=None, height=None):
        pass

    def resizable(self, width=None, height=None):
        if width is None:
            return (True, True)
        if self._handle is not None:
            glfw.set_window_attrib(self._handle, glfw.RESIZABLE, bool(width or height))
        return None

    # -- window manager

    def title(self, text=None):
        if text is None:
            return self._title
        self._title = str(text)
        if self._handle is not None:
            glfw.set_window_title(self._handle, self._title)
        return ""

    wm_title = title

    def protocol(self, name=None, func=None):
        if name is None:
            return tuple(self._protocols)
        if func is None:
            return self._protocols.get(name, "")
        self._protocols[name] = func
        return ""

    wm_protocol = protocol

    def attributes(self, *args):
        if len(args) == 1:
            if args[0] == "-fullscreen":
                return int(self._handle is not None and bool(glfw.get_window_monitor(self._handle)))
            return ""
        for name, value in zip(args[::2], args[1::2]):
            if name == "-fullscreen":
                self._set_fullscreen(bool(value))
            elif name == "-topmost" and self._handle is not None:
                glfw.set_window_attrib(self._handle, glfw.FLOATING, bool(value))
        return ""

    wm_attributes = attributes

    def _set_fullscreen(self, on):
        if self._handle is None or not self._shown:
            self._fullscreen = on
            return
        h = self._handle
        if on and not glfw.get_window_monitor(h):
            x, y = glfw.get_window_pos(h)
            w, ht = glfw.get_window_size(h)
            self._windowed = (x, y, w, ht)
            mon = glfw.get_primary_monitor()
            mode = glfw.get_video_mode(mon)
            glfw.set_window_monitor(h, mon, 0, 0, mode.size.width, mode.size.height, mode.refresh_rate)
        elif not on and glfw.get_window_monitor(h):
            x, y, w, ht = self._windowed or (100, 100, 1280, 720)
            glfw.set_window_monitor(h, None, x, y, w, ht, 0)
        if self._view is not None:
            self._view._vsync_set = False

    def focus_set(self):
        if self._handle is not None and self._shown:
            glfw.focus_window(self._handle)

    focus_force = focus_set
    focus = focus_set

    def iconify(self):
        if self._handle is not None:
            glfw.iconify_window(self._handle)

    def deiconify(self):
        self._show()
        glfw.restore_window(self._handle)

    def withdraw(self):
        if self._handle is not None:
            glfw.hide_window(self._handle)
            self._shown = False

    def configure(self, cnf=None, **kw):
        return None

    config = configure

    def cget(self, key):
        return ""

    def lift(self, *a):
        self.focus_set()

    tkraise = lift

    # -- timers and the loop

    def after(self, ms, func=None, *args):
        if func is None:
            time.sleep(max(0, ms) / 1000.0)
            return None
        _timer_seq[0] += 1
        tid = f"after#{_timer_seq[0]}"
        _timers.append([time.monotonic() + max(0, ms) / 1000.0, _timer_seq[0], tid, func, args])
        return tid

    def after_idle(self, func, *args):
        return self.after(0, func, *args)

    def after_cancel(self, tid):
        _timers[:] = [t for t in _timers if t[2] != tid]

    def update(self):
        _pump(0.0)

    def update_idletasks(self):
        _run_timers()

    def mainloop(self, n=0):
        """Handles events and timers until the window is destroyed (or quit() is called)."""
        self._quit = False
        self._show()
        while self._alive and not self._quit:
            due = _next_timer()
            _pump(0.05 if due is None else min(0.05, due))

    def quit(self):
        self._quit = True

    def wait_window(self, window=None):
        target = window or self
        while getattr(target, "_alive", False):
            _pump(0.05)

    # -- lifetime

    def destroy(self):
        global _default_root
        if not self._alive:
            return
        if self._view is not None:
            self._view.destroy()
        self._alive = False
        _dispatch(Event("Destroy", self), [self, _ALL])
        self._close_handle()
        if self in _windows:
            _windows.remove(self)
        if _default_root is self:
            _default_root = None

    def _close_handle(self):
        h, self._handle = self._handle, None
        if h is None:
            return
        if _ctx is not None and _key(h) == _key(_ctx.handle):
            # the shared context lives on (programs delete their textures after the loop): only hide it
            glfw.hide_window(h)
            for setter in (glfw.set_cursor_pos_callback, glfw.set_mouse_button_callback, glfw.set_scroll_callback,
                           glfw.set_key_callback, glfw.set_char_callback, glfw.set_window_focus_callback,
                           glfw.set_cursor_enter_callback, glfw.set_window_close_callback,
                           glfw.set_framebuffer_size_callback):
                setter(h, None)
            _ctx.claimed = False
        else:
            if _key(glfw.get_current_context()) == _key(h) and _ctx is not None:
                glfw.make_context_current(_ctx.handle)
            glfw.destroy_window(h)

    # -- events

    def _targets(self):
        return [self._view, self, _ALL] if self._view is not None else [self, _ALL]

    def _mouse_event(self, kind, **kw):
        x, y = self._cursor_to_units(*self._cursor)
        rx, ry = self.winfo_rootx(), self.winfo_rooty()
        widget = self._view or self
        return Event(kind, widget, x=int(math.floor(x)), y=int(math.floor(y)), fx=x, fy=y,
                     x_root=rx + int(x), y_root=ry + int(y),
                     state=_state(self._mods, self._buttons), **kw)

    def _handle_events(self):
        q, self._queue[:] = list(self._queue), []
        # a key's text comes in its own callback just after the key: give it to the key press
        events = []
        for item in q:
            if item[0] == "char":
                ch = chr(item[1])
                for e in reversed(events):
                    if e.kind == "KeyPress" and not getattr(e, "_text_done", False):
                        if not (e.state & (_MOD_CONTROL | _MOD_ALT)):
                            e.char = ch
                        e._text_done = True
                        break
                else:
                    sym = _CHAR_KEYSYMS.get(ch, ch)
                    events.append(Event("KeyPress", self._view or self, keysym=sym, char=ch,
                                        state=_state(self._mods, self._buttons), _text_done=True))
                continue
            ev = self._translate(item)
            if ev is not None:
                events.append(ev)
        for ev in events:
            if not self._alive:
                break
            if ev.kind == "_close":
                self._close_requested()
                continue
            _dispatch(ev, self._targets())

    def _translate(self, item):
        kind = item[0]
        if kind == "motion":
            (ox, oy), self._cursor = self._cursor_to_units(*self._cursor), (item[1], item[2])
            ev = self._mouse_event("Motion")
            ev.dx, ev.dy = ev.fx - ox, ev.fy - oy    # Andopy: how far it moved (a locked mouse's look)
            return ev
        if kind == "button":
            _, button, action, mods = item
            self._mods = mods
            num = {glfw.MOUSE_BUTTON_LEFT: 1, glfw.MOUSE_BUTTON_MIDDLE: 2, glfw.MOUSE_BUTTON_RIGHT: 3}.get(
                button, button + 1)
            if action == glfw.PRESS:
                ev = self._mouse_event("ButtonPress", num=num)
                count, t0, last = self._clicks
                now = time.monotonic()
                count = count + 1 if (last == num and now - t0 < 0.4) else 1
                self._clicks = (count, now, num)
                ev.clicks = count
                self._buttons.add(num)
                return ev
            self._buttons.discard(num)
            ev = self._mouse_event("ButtonRelease", num=num)
            ev.state |= _BUTTON_BITS.get(num, 0)  # Tk: the state before the release
            return ev
        if kind == "scroll":
            ev = self._mouse_event("MouseWheel", delta=int(round(item[2] * 120)))
            ev.delta_x = item[1]
            ev.delta_y = item[2]
            return ev
        if kind == "key":
            _, key, scancode, action, mods = item
            if action == glfw.RELEASE:
                sym = self._pressed.pop(key, None)
                if sym is None:
                    sym = _keysym(key, scancode, mods)[0]
                self._mods = mods
                return Event("KeyRelease", self._view or self, keysym=sym, keycode=scancode,
                             state=_state(mods, self._buttons))
            sym, ch = _keysym(key, scancode, mods)
            state = _state(self._mods, self._buttons)  # Tk: modifiers before this key
            self._mods = mods
            self._pressed[key] = sym
            # text arrives in the char callback; keys without text keep Tk's control characters
            ev = Event("KeyPress", self._view or self, keysym=sym, keycode=scancode, state=state,
                       char=_CONTROL_CHARS.get(sym, ""))
            if ev.char:
                ev._text_done = True
            ev.repeat = action == glfw.REPEAT
            return ev
        if kind == "focus":
            if not item[1]:
                # keys held when the window loses focus never come up: let go of them now
                ups = [Event("KeyRelease", self._view or self, keysym=sym) for sym in self._pressed.values()]
                self._pressed.clear()
                for ev in ups:
                    _dispatch(ev, self._targets())
            return Event("FocusIn" if item[1] else "FocusOut", self._view or self)
        if kind == "enter":
            return self._mouse_event("Enter" if item[1] else "Leave")
        if kind == "close":
            glfw.set_window_should_close(self._handle, False)
            return Event("_close", self)
        if kind == "size":
            return self._configure_event()
        return None

    def _configure_event(self):
        size = (self.winfo_width(), self.winfo_height())
        if size == self._last_size:
            return None
        self._last_size = size
        return Event("Configure", self._view or self, width=size[0], height=size[1])

    def _close_requested(self):
        handler = self._protocols.get("WM_DELETE_WINDOW")
        if handler:
            _call(handler)
        else:
            self.destroy()


def default_root():
    """The program's first window (made on first use), like tkinter's default root."""
    global _default_root
    if _default_root is None or not _default_root._alive:
        _default_root = Window()
    return _default_root


def _run_timers():
    now = time.monotonic()
    due = sorted((t for t in _timers if t[0] <= now), key=lambda t: (t[0], t[1]))
    for t in due:
        if t in _timers:
            _timers.remove(t)
            _call(t[3], *t[4])
    return bool(due)


def _next_timer():
    if not _timers:
        return None
    return max(0.0, min(t[0] for t in _timers) - time.monotonic())


def _pump(timeout=0.0):
    """Collects window events (waiting up to timeout seconds for one), dispatches them, runs due timers,
    and lets real Tk windows (if the program has any) handle theirs."""
    if _ctx is not None:
        if timeout > 0 and not any(w._queue for w in _windows):
            glfw.wait_events_timeout(timeout)
        else:
            glfw.poll_events()
        for w in list(_windows):
            if w._queue:
                w._handle_events()
    elif timeout > 0:
        time.sleep(timeout)
    _run_timers()
    tk = sys.modules.get("tkinter")
    root = getattr(tk, "_default_root", None) if tk is not None else None
    if root is not None:
        try:
            root.update()
        except Exception:
            pass


# --------------------------------------------------------------------------- views

class _Drawable:
    _started = None
    _last = None
    _frames = 0
    _open = False
    _cabinet = None                                    # the andopy_gui.cabinet.Screen it's on, if it is

    def _frame(self, w, h):
        now = time.perf_counter()
        if self._started is None:
            self._started = now
        dt = 0.0 if self._last is None else now - self._last
        self._last = now
        self._frames += 1
        self._open = True
        self.size_px = (w, h)
        return Frame(self, w, h, self._scale(), now - self._started, dt, self._frames)

    def frame(self):
        """`with view.frame() as f:` draws one frame if f isn't None, and always ends it."""
        view = self

        class _Ctx:
            def __enter__(self):
                self.f = view.begin()
                return self.f

            def __exit__(self, *exc):
                if self.f is not None:
                    view.end()
                return False

        return _Ctx()

    def _scale(self):
        return 1.0


class GLView(_Drawable, _Bindable):
    """A view you draw on with OpenGL ES 3.0 calls: on a PC, the drawing area of a desktop window (its
    master). width and height (Tk units) size the window."""

    def __init__(self, master=None, cnf={}, **kw):
        kw = dict(cnf, **kw)
        if master is not None and not isinstance(master, Window):
            raise _error("on a PC a GLView is its own window: use gl.window() (it can't go inside a Tk "
                         "widget)")
        master = master if master is not None else default_root()
        if master._view is not None:
            raise _error("this window already has a GLView: make another with gl.window(master=gl.Window())")
        context()  # fail early, with a clear message, where OpenGL isn't available
        self.master = master
        self._gl_id = id(self)
        self._alive = True
        self._kw = {"width": kw.get("width"), "height": kw.get("height"), "cursor": kw.get("cursor", "")}
        if kw.get("width") and kw.get("height") and master._size == (None, None):
            master._size = (int(kw["width"]), int(kw["height"]))
        master._view = self
        self._vsync_set = False
        master._ensure()

    # -- tkinter widget odds and ends

    def pack(self, *a, **kw):
        return None

    grid = place = pack_configure = grid_configure = pack

    def pack_forget(self):
        return None

    def configure(self, cnf=None, **kw):
        kw = dict(cnf or {}, **kw)
        self._kw.update(kw)
        if "cursor" in kw and self.master._handle is not None:
            shape = {"": glfw.ARROW_CURSOR, "arrow": glfw.ARROW_CURSOR, "xterm": glfw.IBEAM_CURSOR,
                     "crosshair": glfw.CROSSHAIR_CURSOR, "hand2": glfw.HAND_CURSOR}.get(kw["cursor"])
            if kw["cursor"] == "none":
                glfw.set_input_mode(self.master._handle, glfw.CURSOR, glfw.CURSOR_HIDDEN)
            elif shape is not None:
                glfw.set_input_mode(self.master._handle, glfw.CURSOR, glfw.CURSOR_NORMAL)
                glfw.set_cursor(self.master._handle, glfw.create_standard_cursor(shape))
        return None

    config = configure

    def pointer_lock(self, on=True):
        """Locks the mouse to the view (hidden, moving without limits: <Motion> events' dx and dy are the
        look), or lets it go. pointer_locked says whether it holds."""
        h = self.master._handle
        self._pointer_locked = bool(on) and h is not None
        if h is None:
            return
        glfw.set_input_mode(h, glfw.CURSOR, glfw.CURSOR_DISABLED if on else glfw.CURSOR_NORMAL)
        try:
            if glfw.raw_mouse_motion_supported():
                glfw.set_input_mode(h, glfw.RAW_MOUSE_MOTION, bool(on))
        except Exception:  # noqa: BLE001  (older GLFW)
            pass

    @property
    def pointer_locked(self):
        return getattr(self, "_pointer_locked", False)

    def cget(self, key):
        return self._kw.get(key, "")

    def __getitem__(self, key):
        return self.cget(key)

    def __setitem__(self, key, value):
        self.configure(**{key: value})

    def focus_set(self):
        self.master.focus_set()

    focus_force = focus = focus_set

    def after(self, ms, func=None, *args):
        return self.master.after(ms, func, *args)

    def after_cancel(self, tid):
        self.master.after_cancel(tid)

    def update(self):
        self.master.update()

    def update_idletasks(self):
        self.master.update_idletasks()

    def winfo_width(self):
        return self.master.winfo_width()

    def winfo_height(self):
        return self.master.winfo_height()

    winfo_reqwidth = winfo_width
    winfo_reqheight = winfo_height

    def winfo_rootx(self):
        return self.master.winfo_rootx()

    def winfo_rooty(self):
        return self.master.winfo_rooty()

    def winfo_toplevel(self):
        return self.master

    def winfo_exists(self):
        return 1 if (self._alive and self.master._alive) else 0

    def winfo_ismapped(self):
        return self.master.winfo_ismapped()

    def event_generate(self, sequence, **kw):
        kind, detail, mods, _ = _parse(sequence)
        ev = Event(kind, self, state=mods, **kw)
        if detail is not None:
            if kind in ("ButtonPress", "ButtonRelease"):
                ev.num = int(detail)
            else:
                ev.keysym = detail
        if "x" in kw:
            ev.fx = float(kw["x"])
        if "y" in kw:
            ev.fy = float(kw["y"])
        _dispatch(ev, [self, self.master, _ALL])

    # -- drawing

    def _scale(self):
        return self.master._pixel_scale()

    @property
    def ready(self):
        """Whether the window is open with a size to draw at."""
        h = self.master._handle
        return bool(self._alive and h is not None and glfw.get_framebuffer_size(h)[0] > 0)

    def begin(self):
        """Starts a frame. Returns a Frame (draw now, then end()) or None (minimised: nothing to draw)."""
        if not (self._alive and self.master._alive):
            return None
        self.master._show()
        h = self.master._handle
        glfw.make_context_current(h)
        if not self._vsync_set:
            self._vsync_set = True
            glfw.swap_interval(0 if os.environ.get("ANDOPY_VSYNC", "1") == "0" else 1)
        w, ht = glfw.get_framebuffer_size(h)
        if w <= 0 or ht <= 0:
            return None
        from andopy_gui.gl import gles
        gles._bind_default_vao()
        gles.glBindFramebuffer(gles.GL_FRAMEBUFFER, 0)
        if os.environ.get("ANDOPY_CABINET"):           # (it's on one in the hub's game room)
            from andopy_gui import cabinet
            self._cabinet = cabinet.screen()
            self._cabinet.begin(w, ht)
        gles.glViewport(0, 0, w, ht)
        f = self._frame(w, ht)
        gamepad.layer(self).frame()
        return f

    def end(self):
        """Shows the frame begun with begin()."""
        if not self._open:
            return
        self._open = False
        if self._cabinet is not None:
            self._cabinet.end()
        if self.master._handle is not None:
            glfw.swap_buffers(self.master._handle)

    def destroy(self):
        if not self._alive:
            return
        if self._open:
            self.end()
        self._alive = False
        _dispatch(Event("Destroy", self), [self, _ALL])
        if self.master._view is self:
            self.master._view = None


class OffscreenView(_Drawable):
    """A view drawn into memory (a framebuffer in the shared context): for tests, or pictures without a
    window."""

    def __init__(self, width, height):
        from andopy_gui.gl import gles as g
        self.width = int(width)
        self.height = int(height)
        ctx = context()
        self._handle = glfw.get_current_context() or ctx.handle
        glfw.make_context_current(self._handle)
        self._fbo = g.glGenFramebuffers()
        self._rbos = g.glGenRenderbuffers(2)
        g.glBindRenderbuffer(g.GL_RENDERBUFFER, self._rbos[0])
        g.glRenderbufferStorage(g.GL_RENDERBUFFER, g.GL_RGBA8, self.width, self.height)
        g.glBindRenderbuffer(g.GL_RENDERBUFFER, self._rbos[1])
        g.glRenderbufferStorage(g.GL_RENDERBUFFER, g.GL_DEPTH24_STENCIL8, self.width, self.height)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self._fbo)
        g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_RENDERBUFFER, self._rbos[0])
        g.glFramebufferRenderbuffer(g.GL_FRAMEBUFFER, g.GL_DEPTH_STENCIL_ATTACHMENT, g.GL_RENDERBUFFER,
                                    self._rbos[1])
        status = g.glCheckFramebufferStatus(g.GL_FRAMEBUFFER)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)
        if status != g.GL_FRAMEBUFFER_COMPLETE:
            raise _error(f"couldn't make an offscreen view (framebuffer status {status:#x})")

    def begin(self):
        from andopy_gui.gl import gles as g
        glfw.make_context_current(self._handle)
        g._bind_default_vao()
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self._fbo)
        g.glViewport(0, 0, self.width, self.height)
        return self._frame(self.width, self.height)

    def end(self):
        from andopy_gui.gl import gles as g
        if not self._open:
            return
        self._open = False
        g.glFinish()
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, 0)

    def read_pixels(self):
        """The current frame's pixels as RGBA bytes, top row first. Call between begin() and end()."""
        from andopy_gui.gl import gles as g
        raw = g.glReadPixels(0, 0, self.width, self.height, g.GL_RGBA, g.GL_UNSIGNED_BYTE)
        row = self.width * 4
        return b"".join(raw[r * row:(r + 1) * row] for r in range(self.height - 1, -1, -1))

    def close(self):
        from andopy_gui.gl import gles as g
        if self._fbo:
            glfw.make_context_current(self._handle)
            g.glDeleteFramebuffers([self._fbo])
            g.glDeleteRenderbuffers(self._rbos)
            self._fbo = 0


def window(title=None, master=None, **kw):
    """A window filled by one GLView, which is returned (its window is view.master)."""
    root = master if master is not None else default_root()
    if root._view is not None:
        root = Window()
    if title is not None:
        root.title(title)
    view = GLView(root, **kw)
    root._show()
    return view


def run(view, draw, fps=None):
    """Calls draw(frame) for every frame of view until its window closes (or draw returns False).

    Window events and after() timers are handled between frames. Frames are paced by the screen's
    refresh rate (vsync; $ANDOPY_VSYNC=0 turns it off); fps caps it lower. Exceptions from draw stop the
    loop and propagate."""
    min_dt = 1.0 / fps if fps else 0.0
    # for scripted runs (tests, CI): stop after $ANDOPY_FRAMES frames, saving the last to $ANDOPY_SCREENSHOT
    limit = int(os.environ.get("ANDOPY_FRAMES") or 0)
    shot = os.environ.get("ANDOPY_SCREENSHOT")
    frames = 0
    while view._alive and view.master._alive:
        start = time.perf_counter()
        _pump(0.0)
        if not (view._alive and view.master._alive):
            break
        stage = _headset(view)
        if stage is not None:                          # (the headset says when the next frame is)
            last = limit and stage.frames + 1 >= limit
            keep = stage.step(draw, shot if last else None)
            last = limit and stage.frames >= limit
            if keep is False or last:
                break
            continue
        if view._cabinet is not None and not view._cabinet.wait():
            break
        f = view.begin()
        if f is None:
            _pump(0.05)
            continue
        frames += 1
        last = limit and frames >= limit
        try:
            keep = draw(f)
            if last and shot:
                _save_frame(f, shot)
        finally:
            view.end()
        if keep is False or last:
            break
        if min_dt:
            left = min_dt - (time.perf_counter() - start)
            if left > 0:
                time.sleep(left)


def _headset(view):
    """The view's vr.Stage, if it's shown in a headset (or was asked to be: ANDOPY_VR)."""
    if getattr(view, "_vr", None) is None and not os.environ.get("ANDOPY_VR"):
        return None
    from andopy_gui import vr
    if view.master._handle is None:
        view.master._show()
    glfw.make_context_current(view.master._handle)
    return vr._maybe(view)


def _save_frame(frame, path):
    """Writes the frame being drawn to a PNG file."""
    import numpy as np
    from andopy_gui.gl import gles as g
    from procibattle import pngio
    raw = g.glReadPixels(0, 0, frame.width, frame.height, g.GL_RGBA, g.GL_UNSIGNED_BYTE)
    img = np.frombuffer(raw, np.uint8).reshape(frame.height, frame.width, 4)[::-1, :, :3]
    pngio.write_png(path, np.ascontiguousarray(img))
