"""A program that has no world of its own, in the hub: the console it talks in, and the windows it opens (tkinter's, or
whatever draws them), on one floating page with a keyboard under it.

    pane = Pane(run)                          # a worlds.Run that has a terminal
    pane.step()                               # each frame
    done = pane.window((x, y, wide, high), em, headset)       # in the ImGui frame: whether it's to be over
    pane.key(event)                           # a key of the computer's own keyboard, as the view tells of it
    pane.close()

Its windows open on the computer's own screen, as ever; what's seen here are their pictures (andopy_gui.programs), and
a hand that points at one is the mouse there. Only its own windows are looked at, and nothing is sent to any other.
"""
import threading
import time

from andopy_gui import imgui, keyboard, programs, scene, terminal
from andopy_gui.gl import gles as g

LOOK = 0.3                                               # seconds between looks at which windows it has
NAMED = {"return": "enter", "kp_enter": "enter", "prior": "pageup", "next": "pagedown", "backspace": "backspace",
         "tab": "tab", "escape": "escape", "delete": "delete", "insert": "insert", "up": "up", "down": "down",
         "left": "left", "right": "right", "home": "home", "end": "end", **{f"f{n}": f"f{n}" for n in range(1, 13)}}


class _Seen:
    """One of its windows: its picture as a texture."""

    def __init__(self, window):
        self.window, self.capture, self.texture, self.size = window, programs.Capture(window.id, 30.0), None, (0, 0)

    def step(self):
        a = self.capture.take()
        if a is None:
            return
        h, w = a.shape[:2]
        if self.texture is None or self.size != (w, h):
            if self.texture is not None:
                self.texture.delete()
            self.size, self.texture = (w, h), scene.Texture(width=w, height=h, repeat=False)
        g.glBindTexture(g.GL_TEXTURE_2D, self.texture.id)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        a[..., 3] = 255                                  # (blue first, both here and there: see SWAP)
        a[..., [0, 2]] = a[..., [2, 0]]
        g.glTexSubImage2D(g.GL_TEXTURE_2D, 0, 0, 0, w, h, g.GL_RGBA, g.GL_UNSIGNED_BYTE, a)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)

    def close(self):
        self.capture.stop()
        if self.texture is not None:
            self.texture.delete()


class Pane:
    """See the module's doc. seen: its windows, the main one first; tab: "words" or a window's id."""

    def __init__(self, run):
        self.run, self.term, self.board = run, run.term, keyboard.Keyboard()
        self.seen, self.tab, self.typing, self.said = [], "words", None, programs.can()
        self.player, self._list, self._mono, self._up = None, [], None, 0
        self._down, self._rolled, self._going = None, 0.0, True
        self._thread, self.shown = None, []
        if not self.said:
            self._thread = threading.Thread(target=self._look, daemon=True)
            self._thread.start()

    def _look(self):
        """(a thread) Which windows it has now."""
        while self._going and self.term.over is None:
            try:
                self._list = programs.windows_of(self.term.pid, self.run.before)
            except OSError:
                pass
            time.sleep(LOOK)
        self._list = []

    # ------------------------------------------------------------------ each frame
    def step(self):
        self.term.step()
        now = self._list
        ids = {w.id for w in now}
        for s in [s for s in self.seen if s.window.id not in ids or not s.capture.running]:
            self.seen.remove(s)
            s.close()
        for w in now:
            old = next((s for s in self.seen if s.window.id == w.id), None)
            if old is not None:
                old.window = w
                continue
            try:
                self.seen.append(_Seen(w))
            except OSError as e:
                self.said = str(e)
                continue
            if not w.menu:
                self.tab = w.id                          # (what has just opened is what it's about)
        mains = [s for s in self.seen if not s.window.menu]
        if self.tab != "words" and all(s.window.id != self.tab for s in mains):
            self.tab = mains[-1].window.id if mains else "words"
        if mains and self.player is None:
            self.player = programs.Own(mains[0].window.id)
        if self.player is not None:
            self.player.ids = [s.window.id for s in self.seen]
        for s in self.seen:
            s.step()

    def close(self):
        self._going = False
        if self.player is not None:
            self.player.release()
        for s in self.seen:
            s.close()
        self.seen = []

    # ------------------------------------------------------------------ keys
    def press(self, what, ctrl=False):
        """A key, as keyboard.Keyboard has them, for what's being looked at."""
        self._up = 0
        if self.tab == "words":
            if len(what) == 1 and not ctrl:
                self.term.type(what)
            else:
                self.term.press("space" if what == " " else what, ctrl)
            return
        if self.player is None:
            return
        self._front()
        if len(what) == 1 and not ctrl:
            self.player.type(what)
        else:
            self.player.tap("space" if what == " " else what.lower(), ctrl)

    def key(self, e):
        """One of the computer's own, while the page is up and its console's on it."""
        if self.tab != "words":
            return                                       # (its window has them itself)
        name, ctrl = NAMED.get(e.keysym.lower()), bool(e.state & 4)
        if name is not None:
            self.press(name, ctrl)
        elif ctrl and len(e.keysym) == 1:
            self.press(e.keysym, True)
        elif e.char and e.char >= " ":
            self.press(e.char)

    def _front(self):
        if not self.player.front:
            self.player._way.focus(self.tab)

    # ------------------------------------------------------------------ the page
    def window(self, rect, em, headset):
        """Whether whoever's reading it is done with it."""
        x, y, w, h = rect
        if self.typing is None:
            self.typing = headset
        F, over, done = imgui.WindowFlags_, self.term.over, False
        imgui.set_next_window_pos((x, y))
        imgui.set_next_window_size((w, h))
        imgui.push_font(imgui.get_font(), em / imgui.get_style().font_scale_dpi)
        imgui.begin(f"{self.run.world.title}###hubpane", None, F.no_collapse | F.no_move | F.no_resize |
                    F.no_saved_settings | F.no_nav | F.no_scrollbar | F.no_scroll_with_mouse)
        mains = [s for s in self.seen if not s.window.menu]
        for n, (id_, title) in enumerate([("words", "What it says")] + [(s.window.id, s.window.title) for s in mains]):
            if n:
                imgui.same_line()
            on = id_ == self.tab
            if on:
                imgui.push_style_color(imgui.Col_.button, (0.24, 0.36, 0.55, 1.0))
            if imgui.button(f"{title[:26]}##t{id_}", (0, em * 1.7)):
                self.tab = id_
            if on:
                imgui.pop_style_color()
        imgui.same_line()
        wide = em * 7.5
        imgui.set_cursor_pos_x(max(imgui.get_cursor_pos_x(), w - 2 * wide - em))
        if imgui.button("No keyboard" if self.typing else "Keyboard", (wide, em * 1.7)):
            self.typing = not self.typing
        imgui.same_line()
        if imgui.button("Stop it" if over is None else "Go on", (wide, em * 1.7)):
            done = True
        x0, y0 = imgui.get_cursor_screen_pos()
        aw, ah = imgui.get_content_region_avail()
        board = min(ah * 0.42, aw * self.board.shape) if self.typing and over is None else 0.0
        room = (x0, y0, aw, ah - board - (em * 0.4 if board else 0))
        if self.tab == "words":
            self._words(room, em)
        else:
            self._picture(room, next((s for s in mains if s.window.id == self.tab), None))
        if board:
            for what, ctrl in self.board.draw((x0, y0 + ah - board, aw, board)):
                self.press(what, ctrl)
        imgui.end()
        imgui.pop_font()
        return done

    def _words(self, room, em):
        """Its console."""
        x, y, w, h = room
        screen = self.term.screen
        if self._mono is None:
            self._mono = terminal.font()
        imgui.set_cursor_screen_pos((x, y))
        imgui.invisible_button("console", (max(1, w), max(1, h)))
        cw, ch = terminal.cell(100.0, self._mono)
        size = min(em * 1.1, 100.0 * w / (cw * screen.cols), 100.0 * h / (ch * 12))
        cw, ch = terminal.cell(size, self._mono)
        rows = max(6, min(60, int(h / ch)))
        if self.term.over is None and rows != screen.high:
            self.term.resize(screen.cols, rows)
        if imgui.is_item_hovered():
            turn = imgui.get_io().mouse_wheel
            self._up = max(0, min(len(screen.back), self._up + (turn * 3 if abs(turn) >= 0.05 else 0)))
        dl = imgui.get_window_draw_list()
        dl.push_clip_rect((x, y), (x + w, y + h), True)
        dl.add_rect_filled((x, y), (x + w, y + h), imgui.color_u32(*(c / 255 for c in terminal.PAPER), 1.0), em * 0.2)
        terminal.draw(dl, screen, (x, y), size, self._mono, int(self._up), self.term.over is None)
        if self.term.over is not None:
            words = "It's done" if self.term.over == 0 else f"It stopped ({self.term.over})"
            tw, th = imgui.calc_text_size(words)
            dl.add_rect_filled((x + w - tw - em, y + h - th - em * 0.6), (x + w, y + h), imgui.color_u32(
                0.2, 0.3, 0.45, 0.95), em * 0.2)
            dl.add_text((x + w - tw - em * 0.5, y + h - th - em * 0.3), imgui.color_u32(1, 1, 1, 1), words)
        dl.pop_clip_rect()

    def _picture(self, room, main):
        """One of its windows, with any menus over it: what points at it is its mouse."""
        x, y, w, h = room
        if main is None or main.texture is None:
            return
        k = min(w / main.size[0], h / main.size[1], 2.6)
        x, y = x + (w - main.size[0] * k) / 2, y + (h - main.size[1] * k) / 2
        dl, way = imgui.get_window_draw_list(), self.player._way
        base = way.client(main.window.id)
        shown = [(main, (x, y, x + main.size[0] * k, y + main.size[1] * k))]
        for s in self.seen:
            if s.window.menu and s.texture is not None:
                a, b, *_ = way.client(s.window.id)
                a, b = x + (a - base[0]) * k, y + (b - base[1]) * k
                shown.append((s, (a, b, a + s.size[0] * k, b + s.size[1] * k)))
        imgui.set_cursor_screen_pos((x, y))
        imgui.invisible_button("picture", (max(1, w), max(1, h)))
        self.shown = shown
        for s, (a, b, c, d) in shown:
            dl.add_image(s.texture.id, (a, b), (c, d))
        io, at = imgui.get_io(), imgui.get_mouse_pos()
        over = next(((s, r) for s, r in reversed(shown) if r[0] <= at[0] < r[2] and r[1] <= at[1] < r[3]), None)
        free = not imgui.is_any_item_active() or imgui.is_item_active()
        if over is not None and free and imgui.is_window_hovered(imgui.HoveredFlags_.allow_when_blocked_by_active_item):
            s, r = over
            u, v = (at[0] - r[0]) / (r[2] - r[0]), (at[1] - r[1]) / (r[3] - r[1])
            press = imgui.is_mouse_clicked(0)
            if press:
                self._front()
            if (s.window.id, u, v) != self._down:
                self._down = s.window.id, u, v
                self.player.point(s.window.id, u, v)
            if press or 0 in self.player.down:
                self.player.button(0, imgui.is_mouse_down(0))
            self._rolled += io.mouse_wheel
            if abs(self._rolled) >= 1:
                self.player.wheel(1 if self._rolled > 0 else -1)
                self._rolled = 0.0
        elif 0 in self.player.down and not imgui.is_mouse_down(0):
            self.player.button(0, False)
