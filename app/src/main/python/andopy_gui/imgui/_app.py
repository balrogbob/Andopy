"""Running Dear ImGui in a GLView: the platform layer (touch, keys, soft keyboard, screen density,
fonts) and the OpenGL ES renderer."""

import os
from ctypes import c_char_p, c_float, c_int, c_void_p

from andopy_gui import awards, carried, friends, gl, prizes, scene, touch
from andopy_gui.gl import gles

from . import _bindings as b
from ._runtime import ImGuiError, lib

lib.aim_take_assert.restype = c_char_p
lib.aim_take_assert.argtypes = []
lib.aim_renderer_init.restype = c_int
_init_glsl = getattr(lib, "aim_renderer_init_glsl", None)
if _init_glsl is not None:
    _init_glsl.restype = c_int
    _init_glsl.argtypes = [c_char_p]
for _name in ("aim_renderer_new_frame", "aim_renderer_draw", "aim_renderer_shutdown"):
    getattr(lib, _name).restype = None
    getattr(lib, _name).argtypes = []
lib.aim_create_context.restype = c_void_p
lib.aim_create_context.argtypes = []
lib.aim_destroy_context.restype = None
lib.aim_destroy_context.argtypes = [c_void_p]
lib.aim_nav_alive.restype = c_int
lib.aim_nav_alive.argtypes = []
lib.aim_nav_first.restype = None
lib.aim_nav_first.argtypes = []
lib.aim_hit_test.restype = c_int
lib.aim_hit_test.argtypes = [c_float, c_float]
lib.igSetCurrentContext.restype = None
lib.igSetCurrentContext.argtypes = [c_void_p]

FONTS = ("/system/fonts/Roboto-Regular.ttf", "/system/fonts/NotoSans-Regular.ttf", "/system/fonts/DroidSans.ttf",
         # Andopy for PC: Windows, macOS, Linux
         "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
         "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
         "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/noto/NotoSans-Regular.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf")

_KEYS = {
    "Tab": "tab", "Left": "left_arrow", "Right": "right_arrow", "Up": "up_arrow", "Down": "down_arrow",
    "Prior": "page_up", "Next": "page_down", "Home": "home", "End": "end", "Insert": "insert",
    "Delete": "delete", "BackSpace": "backspace", "space": "space", "Return": "enter", "KP_Enter": "keypad_enter",
    "Escape": "escape", "minus": "minus", "equal": "equal", "comma": "comma", "period": "period",
    "slash": "slash", "semicolon": "semicolon", "apostrophe": "apostrophe", "bracketleft": "left_bracket",
    "bracketright": "right_bracket", "backslash": "backslash", "grave": "grave_accent",
}
_MODS = ((1, "ImGuiMod_Shift"), (4, "ImGuiMod_Ctrl"), (8, "ImGuiMod_Alt"))


_active = None  # the Renderer whose Dear ImGui context is alive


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
    screen's density); ini is where window layout is saved (None: not saved).

    As with Dear ImGui's own backends, the context exists (and is current) once the Renderer is made,
    so imgui.get_io() and get_style() work before the first frame, e.g. to set flags or add fonts.
    The OpenGL part starts with the first new_frame(), inside a frame, where GL is ready."""

    def __init__(self, view, font_size=16, font=None, theme="dark", docking=True, ini="imgui.ini",
                 scroll_with_two_fingers=True):
        self.view = view
        self.font_size = font_size
        self.font = font
        self.theme = theme
        self.docking = docking
        self.ini = ini
        self._ini_bytes = None  # kept alive: Dear ImGui holds the pointer
        self.ctx = lib.aim_create_context()
        lib.igSetCurrentContext(self.ctx)
        self.io = io = b.get_io()
        self._gl = False        # the OpenGL renderer has started (first new_frame)
        if docking:
            io.config_flags |= b.ConfigFlags_.docking_enable
        io.config_flags |= b.ConfigFlags_.nav_enable_keyboard | b.ConfigFlags_.nav_enable_gamepad
        io.backend_flags |= b.BackendFlags_.has_gamepad
        io.config_windows_move_from_title_bar_only = True
        if ini is None:
            io.ini_filename = None
        else:
            self._ini_bytes = os.path.abspath(ini).encode()
            io.ini_filename = self._ini_bytes
        {"dark": b.style_colors_dark, "light": b.style_colors_light,
         "classic": b.style_colors_classic}.get(theme, b.style_colors_dark)()
        self.scale = 1.0
        self.name = "imgui"
        self._mouse = None      # the finger acting as Dear ImGui's mouse
        self._scrollers = []    # extra fingers on ImGui windows: scroll
        self._wheel = None
        self._mods = {}
        self._keyboard = False
        self._two_finger = scroll_with_two_fingers
        view._imgui = self      # the view's gamepad finds the menus here
        if hasattr(view, "bind"):
            # Dear ImGui is asked first about each finger (touch.layer(view) shares it with the
            # program's own regions, sticks and cameras)
            self.touches = touch.layer(view)
            self.touches.add_owner(self, first=True)
            view.bind("<Key>", self._key_down, add=True)
            view.bind("<KeyRelease>", self._key_up, add=True)
            if gl.backend() == "desktop":
                # a mouse: hover and the wheel as well as the finger it stands in for
                view.bind("<Motion>", self._hover, add=True)
                view.bind("<MouseWheel>", self._wheel_event, add=True)

    # -- setup

    def _start(self, frame):
        global _active
        if _active is not None and _active is not self:
            _active.close()  # the renderer backend serves one Dear ImGui at a time
            lib.igSetCurrentContext(self.ctx)
        _active = self
        io = self.io
        self.scale = frame.scale
        style = b.get_style()
        style.scale_all_sizes(self.scale)
        style.touch_extra_padding = (4 * self.scale, 4 * self.scale)
        style.font_size_base = float(self.font_size)
        style.font_scale_dpi = self.scale
        if len(io.fonts.fonts) == 0:  # unless the program added its own before the first frame
            path = self.font or next((p for p in FONTS if os.path.exists(p)), None)
            if path:
                io.fonts.add_font_from_file_ttf(path, float(self.font_size))
            else:
                io.fonts.add_font_default()
        if gl.backend() == "desktop" and _init_glsl is not None:
            ok = _init_glsl(gles.shading_language().encode())
        else:
            ok = lib.aim_renderer_init()
        if not ok:
            raise ImGuiError("couldn't start Dear ImGui's OpenGL ES renderer")
        self._gl = True
        self._check()

    def close(self):
        """Frees Dear ImGui (run() does this when it ends)."""
        if getattr(self, "touches", None) is not None:
            self.touches.remove(self)
        global _active
        if _active is self:
            _active = None
        if getattr(self.view, "_imgui", None) is self:
            self.view._imgui = None
        if self.ctx:
            if self._gl:
                lib.igSetCurrentContext(self.ctx)
                lib.aim_renderer_shutdown()
                self._gl = False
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
            raise ImGuiError("this Renderer was closed")
        if not self._gl:
            self._start(frame)
        lib.igSetCurrentContext(self.ctx)
        io = self.io
        stage = getattr(self.view, "_vr", None)          # (in a headset there may be more beside it: vr.Stage.strip)
        self.shown = frame.width, frame.height
        io.display_size = (frame.width + (stage.beside if stage is not None else 0), frame.height)
        io.display_framebuffer_scale = (1.0, 1.0)
        io.delta_time = frame.dt if frame.dt > 1e-4 else 1 / 60
        lib.aim_renderer_new_frame()
        alive = lib.aim_nav_alive()
        b.new_frame()
        if scene.through is not None:                    # (marks may be beyond the HUD's edges: World.marks)
            for dl in (b.get_background_draw_list(), b.get_foreground_draw_list()):
                dl.push_clip_rect((-9000, -9000), (20000, 20000))
        pads = getattr(self.view, "_gamepad", None)
        if pads is not None and pads.active:    # show what A would press, as soon as a menu opens or changes
            menu = not pads.playing and pads.pointer is None
            b.set_nav_cursor_visible(menu)
            if menu and not alive:
                lib.aim_nav_first()

    def render(self):
        """Ends the ImGui frame and draws it over whatever is in the view."""
        pads = getattr(self.view, "_gamepad", None)
        if pads is not None:
            pads.draw()         # the pointer a gamepad moves
        awards.announce(self.io.delta_time)
        prizes.ask()                                     # (what was won in the hub's fun hall)
        carried.show(self.io.delta_time, prizes.playing)
        friends.show(self.io.delta_time, prizes.playing, self.view)
        stage = getattr(self.view, "_vr", None)
        arm = getattr(self.view, "_wrist", None)
        if arm is not None:
            arm.draw()          # (what's on the player's arm, and its menu)
        if stage is not None and stage.asking:
            stage.ask()         # (the way out of a headset)
        if stage is not None:
            stage.board.draw(stage)
            stage.trial(self.io.delta_time)
        b.render()
        if scene.through is not None:                    # (in a headset: it's for the glasses, not the world)
            scene.through.flat(lib.aim_renderer_draw)
            scene.through.marks(b.get_draw_data(), lib.aim_renderer_draw)
        else:
            lib.aim_renderer_draw()
        self._check()
        want = bool(self.io.want_text_input) and (stage is None or not stage.board.open)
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

    # -- touches (as an owner in the view's touch layer; positions in pixels)

    def hit_test(self, x, y):
        """Whether pixel (x, y) is on a Dear ImGui window (as of the last frame), or a popup is open."""
        return self._gl and bool(lib.aim_hit_test(x, y))

    def claim(self, f):
        if self.io is None or not self._gl:
            return False
        if self.hit_test(f.x, f.y):
            return self._mouse is None or self._two_finger
        if self.io.want_text_input and self._mouse is None:
            # a tap away from an edited text field ends the editing; the finger still goes on
            # to its owner
            io = self.io
            io.add_mouse_pos_event(f.x, f.y)
            io.add_mouse_button_event(0, True)
            io.add_mouse_button_event(0, False)
            io.add_mouse_pos_event(-3.4e38, -3.4e38)
        return False

    def finger_down(self, f):
        io = self.io
        if self._mouse is None and not self._scrollers:
            self._mouse = f
            io.add_mouse_source_event(b.MouseSource.mouse if gl.backend() == "desktop"
                                      else b.MouseSource.touch_screen)
            io.add_mouse_pos_event(f.x, f.y)
            io.add_mouse_button_event(0, True)
            return
        # another finger on ImGui: let go of what the first one holds, and scroll with both
        if self._mouse is not None:
            self._scrollers.append(self._mouse)
            self._mouse = None
            io.add_mouse_pos_event(-3.4e38, -3.4e38)
            io.add_mouse_button_event(0, False)
        self._scrollers.append(f)
        self._wheel = self._mid()

    def _mid(self):
        n = len(self._scrollers)
        return (sum(f.x for f in self._scrollers) / n, sum(f.y for f in self._scrollers) / n)

    def finger_move(self, f):
        if f is self._mouse:
            self.io.add_mouse_pos_event(f.x, f.y)
        elif f in self._scrollers and self._wheel is not None:
            x, y = self._mid()
            step = 5 * self.font_size * self.scale
            self.io.add_mouse_wheel_event((x - self._wheel[0]) / step, (y - self._wheel[1]) / step)
            self._wheel = (x, y)

    def finger_up(self, f):
        io = self.io
        if io is None:
            return
        if f is self._mouse:
            self._mouse = None
            io.add_mouse_pos_event(f.x, f.y)
            io.add_mouse_button_event(0, False)
            io.add_mouse_pos_event(-3.4e38, -3.4e38)  # no hover left behind once the finger lifts
        elif f in self._scrollers:
            self._scrollers.remove(f)
            self._wheel = self._mid() if self._scrollers else None

    # -- the mouse on a PC (Andopy for PC): hovering and the wheel

    def _hover(self, e):
        if self.io is None or not self._gl or self._mouse is not None or self._scrollers:
            return
        s = self.touches.scale
        self.hover(getattr(e, "fx", e.x) * s, getattr(e, "fy", e.y) * s)

    def hover(self, x, y):
        """The mouse is at pixel (x, y), pressing nothing."""
        if self.io is not None and self._gl:
            self.io.add_mouse_source_event(b.MouseSource.mouse)
            self.io.add_mouse_pos_event(x, y)

    def chosen(self):
        """Whether the keys or a gamepad have something chosen, and show it."""
        return self._gl and b.is_any_item_focused()

    def busy(self):
        """Whether Esc or B has something of Dear ImGui's own to close: a list, a slider being moved, text."""
        return self._gl and (b.is_popup_open("", b.PopupFlags_.any_popup) or b.is_any_item_active())

    def gamepad_key(self, name, down):
        """A gamepad button for Dear ImGui's navigation: a Key's name ("gamepad_face_down")."""
        if self.io is not None:
            self.io.add_key_event(getattr(b.Key, name), down)

    def _wheel_event(self, e):
        if self.io is None or not self._gl:
            return
        dy = getattr(e, "delta_y", e.delta / 120.0)
        dx = getattr(e, "delta_x", 0.0)
        self.io.add_mouse_wheel_event(-dx, dy)

    def _key_event(self, e, down):
        io = self.io
        if io is None or getattr(e, "from_pad", False):     # the gamepad has its own way through the menus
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
