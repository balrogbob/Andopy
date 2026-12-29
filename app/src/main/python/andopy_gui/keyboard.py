"""A keyboard on the screen, for wherever there's none at hand: in a headset, or with a finger.

    board = keyboard.Keyboard()
    for what, ctrl in board.draw((x, y, wide, high)):         # in an ImGui frame, in a window or over everything
        ...                                                    # "a", "A", "?" and the like, or "enter", "up", "f5"...

Shift and Ctrl wait for the next key, and Shift pressed twice stays. A key that's held goes on by itself.
"""
from andopy_gui import imgui

__all__ = ["Keyboard", "NAMES", "ROWS"]

ROWS = (("Esc", "`~", "1!", "2@", "3#", "4$", "5%", "6^", "7&", "8*", "9(", "0)", "-_", "=+", ("Back", 2.0)),
        (("Tab", 1.5), *"qwertyuiop", "[{", "]}", ("\\|", 1.5), "Del"),
        (("Ctrl", 1.75), *"asdfghjkl", ";:", "'\"", ("Enter", 2.25), "Home"),
        (("Shift", 2.25), *"zxcvbnm", ",<", ".>", "/?", ("Shift", 1.75), "Up", "End"),
        (("F keys", 1.75), ("PgUp", 1.25), ("PgDn", 1.25), (" ", 8.75), "Left", "Down", "Right"))
NAMES = {"Esc": "escape", "Back": "backspace", "Tab": "tab", "Del": "delete", "Enter": "enter", "Home": "home",
         "End": "end", "Up": "up", "Left": "left", "Down": "down", "Right": "right", "PgUp": "pageup",
         "PgDn": "pagedown", " ": " "}
SIGNS = {"Up": "^", "Down": "v", "Left": "<", "Right": ">", " ": ""}
WAIT, AGAIN = 0.45, 0.07                                 # seconds till a key that's held goes on, and between two


class Keyboard:
    """See the module's doc. shape: how high it looks best, to how wide."""
    shape = 0.32

    def __init__(self):
        self.shift = self.ctrl = 0                       # 0; 1: for the next key; 2: till it's pressed again
        self.more, self._held = False, 0.0
        self.spots = {}                                  # {key: its middle}, as it was last drawn

    def draw(self, rect, name="keyboard"):
        """In (left, top, wide, high). What has been pressed: [(key, with Ctrl)]."""
        x, y, w, h = rect
        dl, out = imgui.get_window_draw_list(), []
        rows = [ROWS[0]] + list(ROWS[1:])
        if self.more:
            rows[0] = ("Esc", *(f"F{n}" for n in range(1, 13)), ("Back", 3.0))
        tall, dt = h / len(rows), imgui.get_io().delta_time
        size = min(tall * 0.46, w / 16 * 0.44)
        imgui.push_id(name)
        for r, row in enumerate(rows):
            at = x
            for i, k in enumerate(row):
                what, wide = k if isinstance(k, tuple) else (k, 1.0)
                kw, gap = w / 16 * wide, max(1.0, w * 0.0018)
                imgui.set_cursor_screen_pos((at, y + r * tall))
                imgui.invisible_button(f"{r}.{i}", (kw, tall))
                go, on = imgui.is_item_activated(), imgui.is_item_active()
                if go:
                    self._held = -WAIT
                elif on:
                    self._held += dt
                    if self._held >= 0 and what not in ("Shift", "Ctrl", "F keys"):
                        go, self._held = True, self._held - AGAIN
                stays = what == "Shift" and self.shift or what == "Ctrl" and self.ctrl or what == "F keys" and self.more
                c = (0.42, 0.52, 0.72, 1) if on else (0.30, 0.38, 0.55, 1) if stays else \
                    (0.24, 0.27, 0.34, 1) if imgui.is_item_hovered() else (0.155, 0.17, 0.21, 1)
                dl.add_rect_filled((at + gap, y + r * tall + gap), (at + kw - gap, y + (r + 1) * tall - gap),
                                   imgui.color_u32(*c), tall * 0.14)
                t, s = self._label(what), size if len(what) < 3 else size * 0.78
                f = imgui.get_font()
                k_ = s / imgui.get_font_size()
                tw, th = imgui.calc_text_size(t)
                dl.add_text_font_ptr(f, s, (at + (kw - tw * k_) / 2, y + r * tall + (tall - th * k_) / 2),
                                     imgui.color_u32(0.92, 0.94, 0.97, 1), t)
                self.spots[what] = at + kw / 2, y + (r + 0.5) * tall
                if go:
                    self._press(what, out)
                at += kw
        imgui.pop_id()
        return out

    def _label(self, what):
        if len(what) == 2 and what != "Up" and what[0] != "F":
            return what[1] if self.shift else what[0]
        if len(what) == 1 and what != " ":
            return what.upper() if self.shift else what
        return SIGNS.get(what, what)

    def _press(self, what, out):
        if what == "Shift":
            self.shift = (self.shift + 1) % 3
        elif what == "Ctrl":
            self.ctrl = 1 - self.ctrl
        elif what == "F keys":
            self.more = not self.more
        else:
            out.append((NAMES[what] if what in NAMES else what.lower() if what[0] == "F" else self._label(what),
                        bool(self.ctrl)))
            self.shift, self.ctrl = 2 if self.shift == 2 else 0, 0
