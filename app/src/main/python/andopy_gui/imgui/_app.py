"""Running Dear ImGui in a GLView: the platform layer (touch, keys, soft keyboard, screen density,
fonts) and the OpenGL ES renderer."""

import os
from ctypes import c_char_p, c_int, c_void_p

from andopy_gui import gl
from andopy_gui.gl import gles

from . import _bindings as b
from ._runtime import ImGuiError, lib

lib.aim_take_assert.restype = c_char_p
lib.aim_take_assert.argtypes = []
lib.aim_renderer_init.restype = c_int
for _name in ("aim_renderer_new_frame", "aim_renderer_draw", "aim_renderer_shutdown"):
    getattr(lib, _name).restype = None
    getattr(lib, _name).argtypes = []
lib.aim_create_context.restype = c_void_p
lib.aim_create_context.argtypes = []
lib.aim_destroy_context.restype = None
lib.aim_destroy_context.argtypes = [c_void_p]

FONTS = ("/system/fonts/Roboto-Regular.ttf", "/system/fonts/NotoSans-Regular.ttf", "/system/fonts/DroidSans.ttf")

_KEYS = {
    "Tab": "tab", "Left": "left_arrow", "Right": "right_arrow", "Up": "up_arrow", "Down": "down_arrow",
    "Prior": "page_up", "Next": "page_down", "Home": "home", "End": "end", "Insert": "insert",
    "Delete": "delete", "BackSpace": "backspace", "space": "space", "Return": "enter", "KP_Enter": "keypad_enter",
    "Escape": "escape", "minus": "minus", "equal": "equal", "comma": "comma", "period": "period",
    "slash": "slash", "semicolon": "semicolon", "apostrophe": "apostrophe", "bracketleft": "left_bracket",
    "bracketright": "right_bracket", "backslash": "backslash", "grave": "grave_accent",
}
_MODS = ((1, "ImGuiMod_Shift"), (4, "ImGuiMod_Ctrl"), (8, "ImGuiMod_Alt"))


def take_check_failure():
    """The first Dear ImGui check that failed since the last call (e.g. a Begin without End), or None."""
    m = lib.aim_take_assert()
    return None if m is None else m.decode("utf-8", "replace")


def _imgui_key(keysym):
    if keysym in _KEYS:
        return getattr(b.Key, _KEYS[keysym])
    if len(keysym) == 1 and keysym.isascii() and keysym.isalpha():
        return getattr(b.Key, keysym.lower())
    if len(keysym) == 1 and keysym.isdigit():
        return getattr(b.Key, "_" + keysym)
    if keysym.startswith("F") and keysym[1:].isdigit():
        return getattr(b.Key, "f" + keysym[1:], None)
    return None


class Renderer:
    """Dear ImGui in a GLView, for programs with their own GL loop (3D under an ImGui overlay):

        r = imgui.Renderer(view)
        def draw(f):
            ... your GL drawing ...
            r.new_frame(f)
            imgui.begin("Tools"); ...; imgui.end()
            r.render()
        gl.run(view, draw)

    Touch, keys and the soft keyboard are handled for you. font_size is in Tk units (scaled by the
    screen's density); ini is where window layout is saved (None: not saved)."""

    def __init__(self, view, font_size=16, font=None, theme="dark", docking=True, ini="imgui.ini",
                 scroll_with_two_fingers=True):
        self.view = view
        self.font_size = font_size
        self.font = font
        self.theme = theme
        self.docking = docking
        self.ini = ini
        self.ctx = None
        self.io = None
        self.scale = 1.0
        self._ini_bytes = None
        self._fingers = {}
        self._mods = {}
        self._keyboard = False
        self._two_finger = scroll_with_two_fingers
        self._wheel_y = None
        if hasattr(view, "bind"):
            view.bind("<Button-1>", self._down, add=True)
            view.bind("<B1-Motion>", self._move, add=True)
            view.bind("<ButtonRelease-1>", self._up, add=True)
            view.bind("<Key>", self._key_down, add=True)
            view.bind("<KeyRelease>", self._key_up, add=True)

    # -- setup

    def _start(self, frame):
        self.ctx = lib.aim_create_context()
        io = self.io = b.get_io()
        self.scale = frame.scale
        if self.docking:
            io.config_flags |= b.ConfigFlags_.docking_enable
        io.config_flags |= b.ConfigFlags_.nav_enable_keyboard
        io.config_windows_move_from_title_bar_only = True
        if self.ini is None:
            io.ini_filename = None
        else:
            self._ini_bytes = os.path.abspath(self.ini).encode()
            io.ini_filename = self._ini_bytes
        {"dark": b.style_colors_dark, "light": b.style_colors_light,
         "classic": b.style_colors_classic}.get(self.theme, b.style_colors_dark)()
        style = b.get_style()
        style.scale_all_sizes(self.scale)
        style.touch_extra_padding = (4 * self.scale, 4 * self.scale)
        style.font_size_base = float(self.font_size)
        style.font_scale_dpi = self.scale
        path = self.font or next((p for p in FONTS if os.path.exists(p)), None)
        if path:
            io.fonts.add_font_from_file_ttf(path, float(self.font_size))
        else:
            io.fonts.add_font_default()
        if not lib.aim_renderer_init():
            raise ImGuiError("couldn't start Dear ImGui's OpenGL ES renderer")
        self._check()

    def close(self):
        """Frees Dear ImGui (run() does this when it ends)."""
        if self.ctx:
            lib.aim_renderer_shutdown()
            lib.aim_destroy_context(self.ctx)
            self.ctx = None
            self.io = None
        if self._keyboard:
            self._show_keyboard(False)

    @property
    def wants_mouse(self):
        """Whether Dear ImGui is using the current touch (it's on one of its windows)."""
        return bool(self.io is not None and self.io.want_capture_mouse)

    @property
    def wants_keyboard(self):
        return bool(self.io is not None and self.io.want_capture_keyboard)

    # -- frames

    def new_frame(self, frame):
        """Starts an ImGui frame inside a GL frame (frame from view.begin() or gl.run)."""
        if self.ctx is None:
            self._start(frame)
        io = self.io
        io.display_size = (frame.width, frame.height)
        io.display_framebuffer_scale = (1.0, 1.0)
        io.delta_time = frame.dt if frame.dt > 0 else 1 / 60
        lib.aim_renderer_new_frame()
        b.new_frame()

    def render(self):
        """Ends the ImGui frame and draws it over whatever is in the view."""
        b.render()
        lib.aim_renderer_draw()
        self._check()
        want = bool(self.io.want_text_input)
        if want != self._keyboard:
            self._show_keyboard(want)

    def _check(self):
        msg = take_check_failure()
        if msg:
            raise ImGuiError("Dear ImGui check failed: " + msg)

    def _show_keyboard(self, show):
        self._keyboard = show
        app = getattr(self.view, "_app", None)
        if app is not None:
            if show:
                self.view.focus_set()
            app.send({"op": "kbd", "show": bool(show)})

    # -- input (tkinter events on the view; positions in Tk units -> pixels)

    def _pos(self, e):
        return getattr(e, "fx", e.x) * self.scale, getattr(e, "fy", e.y) * self.scale

    def _down(self, e):
        if self.io is None:
            return
        self._fingers[e.pointer] = self._pos(e)
        io = self.io
        if len(self._fingers) == 1:
            io.add_mouse_source_event(b.MouseSource.touch_screen)
            io.add_mouse_pos_event(*self._pos(e))
            io.add_mouse_button_event(0, True)
        elif len(self._fingers) == 2 and self._two_finger:
            # a second finger: let go of what the first one holds, and scroll instead
            io.add_mouse_pos_event(-3.4e38, -3.4e38)
            io.add_mouse_button_event(0, False)
            self._wheel_y = self._mid()

    def _mid(self):
        pts = list(self._fingers.values())[:2]
        return sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts)

    def _move(self, e):
        if self.io is None or e.pointer not in self._fingers:
            return
        self._fingers[e.pointer] = self._pos(e)
        if self._wheel_y is not None:
            y, x = self._mid()
            step = 5 * self.font_size * self.scale
            dy, dx = y - self._wheel_y[0], x - self._wheel_y[1]
            self._wheel_y = (y, x)
            self.io.add_mouse_wheel_event(dx / step, dy / step)
        elif len(self._fingers) == 1:
            self.io.add_mouse_pos_event(*self._pos(e))

    def _up(self, e):
        if self.io is None:
            return
        self._fingers.pop(e.pointer, None)
        if self._wheel_y is not None:
            if not self._fingers:
                self._wheel_y = None
            return
        if not self._fingers:
            self.io.add_mouse_pos_event(*self._pos(e))
            self.io.add_mouse_button_event(0, False)

    def _key_event(self, e, down):
        io = self.io
        if io is None:
            return
        state = e.state if isinstance(e.state, int) else 0
        for bit, name in _MODS:
            on = bool(state & bit)
            if self._mods.get(name) != on:  # only changes: each key event costs Dear ImGui a frame
                self._mods[name] = on
                io.add_key_event(getattr(b, name), on)
        ch = e.char if isinstance(e.char, str) else ""
        if len(ch) == 1 and ord(ch) >= 32 and ord(ch) != 127 and not state & 12:
            if down:  # plain typing is text, so a whole word goes in at once
                io.add_input_characters_utf8(ch)
            return
        key = _imgui_key(e.keysym)
        if key is not None:
            io.add_key_event(key, down)

    def _key_down(self, e):
        self._key_event(e, True)

    def _key_up(self, e):
        self._key_event(e, False)


def run(gui, title="Dear ImGui", view=None, clear_color=(0.1, 0.1, 0.12, 1.0), dockspace=False,
        fps=None, **options):
    """Shows gui() every frame until the window closes. gui is a function that calls imgui functions.

    view: a GLView to draw in (default: a new window filled with one). dockspace=True makes the whole
    view a dock space windows can be docked into. Other options (font_size=16, font=path,
    theme="dark"/"light"/"classic", docking=True, ini="imgui.ini") go to Renderer."""
    if view is None:
        view = gl.window(title)
    r = Renderer(view, **options)

    def draw(f):
        gles.glClearColor(*clear_color)
        gles.glClear(gles.GL_COLOR_BUFFER_BIT)
        r.new_frame(f)
        try:
            if dockspace:
                b.dock_space_over_viewport(0, None, b.DockNodeFlags_.passthru_central_node)
            keep = gui()
        except BaseException:
            b.end_frame()
            take_check_failure()
            raise
        r.render()
        return keep

    try:
        gl.run(view, draw, fps=fps)
    finally:
        r.close()
