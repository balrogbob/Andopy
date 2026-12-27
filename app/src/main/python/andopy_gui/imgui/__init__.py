"""Dear ImGui (docking branch) for Andopy: immediate-mode GUIs drawn with OpenGL ES.

    from andopy_gui import imgui

    value = 0.5
    def gui():
        global value
        imgui.begin("Hello")
        imgui.text("Dear ImGui on Android")
        changed, value = imgui.slider_float("value", value, 0.0, 1.0)
        if imgui.button("Reset"):
            value = 0.5
        imgui.end()

    imgui.run(gui)

The API follows Dear ImGui's C++ API in snake_case, like imgui-bundle: ImGui::SliderFloat ->
imgui.slider_float, ImGuiWindowFlags_NoTitleBar -> imgui.WindowFlags_.no_title_bar (the C name
works too), io.DisplaySize -> imgui.get_io().display_size. Pointer arguments are passed in and
returned: `changed, v = imgui.slider_float("x", v, 0, 1)`, `changed, text = imgui.input_text("t", text)`.
Text functions take plain strings (no printf formats): imgui.text(f"{fps:.1f} FPS").
"""

import ctypes
from ctypes import CFUNCTYPE, POINTER, addressof, c_bool, c_char_p, c_int, c_size_t, c_void_p

from ._runtime import ImGuiError, ImVec2, ImVec4, lib, _fn, _s, _imvec2  # noqa: F401
from . import _bindings as _b
from ._bindings import *  # noqa: F401,F403
from ._bindings import InputTextCallbackData, InputTextFlags_

__version__ = "1.93.1-docking"

# ------------------------------------------------------------------ overloads in one name


def begin_child(id, size=(0, 0), child_flags=0, window_flags=0):
    """begin_child(str_id or int id, size=(0, 0), child_flags=0, window_flags=0) -> bool"""
    if isinstance(id, int):
        return _b.begin_child_id(id, size, child_flags, window_flags)
    return _b.begin_child(id, size, child_flags, window_flags)


def push_id(id, end=None):
    """push_id(str), push_id(int), or push_id(str_begin, str_end)."""
    if end is not None:
        return _b.push_id_str_str(id, end)
    if isinstance(id, int):
        return _b.push_id_int(id)
    return _b.push_id(str(id))


def get_id(id, end=None):
    if end is not None:
        return _b.get_id_str_str(id, end)
    if isinstance(id, int):
        return _b.get_id_int(id)
    return _b.get_id(str(id))


def open_popup(id, popup_flags=0):
    if isinstance(id, int):
        return _b.open_popup_id(id, popup_flags)
    return _b.open_popup(id, popup_flags)


def is_popup_open(id, flags=0):
    if isinstance(id, int):
        return _b.is_popup_open_id(id, flags)
    return _b.is_popup_open(id, flags)


def tree_node(label, text=None):
    """tree_node(label) or tree_node(str_id or int, text) -> bool (call tree_pop() when True)."""
    if text is None:
        return _b.tree_node(label)
    if isinstance(label, int):
        return _b.tree_node_ptr(label, text)
    return _b.tree_node_str_str(label, text)


def tree_node_ex(label, flags=0, text=None):
    if text is None:
        return _b.tree_node_ex(label, flags)
    if isinstance(label, int):
        return _b.tree_node_ex_ptr(label, flags, text)
    return _b.tree_node_ex_str_str(label, flags, text)


def tree_push(id):
    if isinstance(id, int):
        return _b.tree_push_ptr(id)
    return _b.tree_push(id)


def combo(label, current_item, items, popup_max_height_in_items=-1):
    """changed, current_item = combo(label, current_item, ["a", "b"]) (items may also be "a\\0b\\0")."""
    if isinstance(items, str):
        return _b.combo_str(label, current_item, items + "\0", popup_max_height_in_items)
    return _b.combo(label, current_item, items, popup_max_height_in_items)


def push_style_color(idx, col):
    """push_style_color(Col_.x, (r, g, b, a)) or with a packed 0xAABBGGRR int."""
    if isinstance(col, int):
        return _b.push_style_color(idx, col)
    return _b.push_style_color_vec4(idx, col)


def push_style_var(idx, val):
    """push_style_var(StyleVar_.x, float) or with an (x, y) pair."""
    if isinstance(val, (int, float)):
        return _b.push_style_var(idx, val)
    return _b.push_style_var_vec2(idx, val)


def radio_button(label, active, v_button=None):
    """radio_button(label, active) -> pressed, or radio_button(label, v, v_button) -> (pressed, v)."""
    if v_button is None:
        return _b.radio_button(label, active)
    return _b.radio_button_int_ptr(label, active, v_button)


def collapsing_header(label, flags=0, p_visible=None):
    """collapsing_header(label, flags=0) -> open; with p_visible=True it has a close button and
    returns (open, visible)."""
    if p_visible is None:
        return _b.collapsing_header(label, flags)
    return _b.collapsing_header_bool_ptr(label, p_visible, flags)


def get_color_u32(col, alpha_mul=1.0):
    """get_color_u32(Col_.x, alpha_mul=1.0) or get_color_u32((r, g, b, a)) -> packed color."""
    if isinstance(col, int):
        return _b.get_color_u32(col, alpha_mul)
    return _b.get_color_u32_vec4(col)


def color_u32(r, g, b, a=1.0):
    """A packed color (what draw lists take) from 0..1 floats. Like IM_COL32 with floats."""
    c = lambda v: max(0, min(255, int(v * 255 + 0.5)))  # noqa: E731
    return c(r) | c(g) << 8 | c(b) << 16 | c(a) << 24


def value(prefix, v, float_format=None):
    if isinstance(v, bool):
        return _b.value(prefix, v)
    if isinstance(v, int):
        return _b.value_int(prefix, v)
    return _b.value_float(prefix, v, float_format)


def set_window_pos(pos_or_name, pos=None, cond=0):
    if isinstance(pos_or_name, str):
        return _b.set_window_pos_str(pos_or_name, pos, cond)
    return _b.set_window_pos(pos_or_name, cond if pos is None else pos)


def set_window_size(size_or_name, size=None, cond=0):
    if isinstance(size_or_name, str):
        return _b.set_window_size_str(size_or_name, size, cond)
    return _b.set_window_size(size_or_name, cond if size is None else size)


def set_window_collapsed(collapsed_or_name, collapsed=None, cond=0):
    if isinstance(collapsed_or_name, str):
        return _b.set_window_collapsed_str(collapsed_or_name, collapsed, cond)
    return _b.set_window_collapsed(collapsed_or_name, cond if collapsed is None else collapsed)


def set_window_focus(name=None):
    if name is None:
        return _b.set_window_focus()
    return _b.set_window_focus_str(name)


def dock_builder_split_node(node_id, split_dir, size_ratio_for_node_at_dir):
    """Splits a dock node in two: returns (id_at_dir, id_at_opposite_dir)."""
    _, at_dir, opposite = _b.dock_builder_split_node(node_id, split_dir, size_ratio_for_node_at_dir)
    return at_dir, opposite


# ------------------------------------------------------------------ text functions without formats

_igSetTooltip = _fn("igSetTooltip", None, [c_char_p, c_char_p])
_igSetItemTooltip = _fn("igSetItemTooltip", None, [c_char_p, c_char_p])
_igLogText = _fn("igLogText", None, [c_char_p, c_char_p])
_igSetNextWindowSizeConstraints = _fn("igSetNextWindowSizeConstraints", None, [ImVec2, ImVec2, c_void_p, c_void_p])


def set_tooltip(text):
    _igSetTooltip(b"%s", _s(text))


def set_item_tooltip(text):
    _igSetItemTooltip(b"%s", _s(text))


def log_text(text):
    _igLogText(b"%s", _s(text))


def set_next_window_size_constraints(size_min, size_max):
    _igSetNextWindowSizeConstraints(_imvec2(size_min), _imvec2(size_max), None, None)


# ------------------------------------------------------------------ text input

_Callback = CFUNCTYPE(c_int, POINTER(InputTextCallbackData))
_buffers = []  # buffers made while one input_text call runs; the last holds the text


def _resize(p):
    d = p.contents
    if d.event_flag == InputTextFlags_.callback_resize:
        new = ctypes.create_string_buffer(d.buf_size + 1)
        ctypes.memmove(new, d.buf, d.buf_text_len)
        _buffers.append(new)
        d.buf = addressof(new)
    return 0


_resize_cb = _Callback(_resize)
_igInputText = _fn("igInputText", c_bool, [c_char_p, c_void_p, c_size_t, c_int, _Callback, c_void_p])
_igInputTextMultiline = _fn("igInputTextMultiline", c_bool,
                            [c_char_p, c_void_p, c_size_t, ImVec2, c_int, _Callback, c_void_p])
_igInputTextWithHint = _fn("igInputTextWithHint", c_bool,
                           [c_char_p, c_char_p, c_void_p, c_size_t, c_int, _Callback, c_void_p])


def _edit(call, text, flags):
    raw = ("" if text is None else str(text)).encode("utf-8")
    buf = ctypes.create_string_buffer(raw, len(raw) + 1)
    _buffers[:] = [buf]
    try:
        changed = call(addressof(buf), len(raw) + 1, int(flags) | InputTextFlags_.callback_resize)
        return changed, ctypes.string_at(addressof(_buffers[-1])).decode("utf-8", "replace")
    finally:
        _buffers.clear()


def input_text(label, text, flags=0):
    """changed, text = input_text(label, text, flags=0). Any length; the keyboard opens while editing."""
    return _edit(lambda buf, n, fl: _igInputText(_s(label), buf, n, fl, _resize_cb, None), text, flags)


def input_text_multiline(label, text, size=(0, 0), flags=0):
    """changed, text = input_text_multiline(label, text, size=(0, 0), flags=0)"""
    return _edit(lambda buf, n, fl: _igInputTextMultiline(_s(label), buf, n, _imvec2(size), fl, _resize_cb, None),
                 text, flags)


def input_text_with_hint(label, hint, text, flags=0):
    """changed, text = input_text_with_hint(label, hint, text, flags=0)"""
    return _edit(lambda buf, n, fl: _igInputTextWithHint(_s(label), _s(hint), buf, n, fl, _resize_cb, None),
                 text, flags)


# ------------------------------------------------------------------ no context, no crash

def _need_context(name):
    if not _b.get_current_context():
        raise ImGuiError(
            f"imgui.{name}() needs a Dear ImGui context: make an imgui.Renderer(view) first "
            "(imgui.run(gui) makes one for you)")


def _guarded(name):
    raw = getattr(_b, name)

    def call(*args, **kwargs):
        _need_context(name)
        return raw(*args, **kwargs)

    call.__name__ = name
    call.__doc__ = raw.__doc__
    return call


# The usual first calls: without a context Dear ImGui would crash the process instead of raising.
for _name in ("get_io", "get_style", "new_frame", "begin", "get_foreground_draw_list",
              "get_background_draw_list", "get_window_draw_list", "show_demo_window"):
    globals()[_name] = _guarded(_name)
del _name


# ------------------------------------------------------------------ running

from ._app import Renderer, run, take_check_failure  # noqa: E402,F401


def shown():
    """(width, height) of what there is to see, in pixels: the display's size, but for what a headset has beside it."""
    from . import _app
    ui = _app._active
    return getattr(ui, "shown", None) or tuple(_b.get_io().display_size)
