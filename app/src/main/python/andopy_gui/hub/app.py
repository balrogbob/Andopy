"""What's on the hub's computer: Andopy as it is on a phone or tablet, for a finger, a mouse or a keyboard. The worlds
in the folder down the left, one of them open to be written in, a row of the signs that are far apart on a keyboard,
what it said when it last ran, and the assistant (assistant.py), that writes a world with you or for you.

    app = App(shelf, sound=play)
    app.draw((left, top, wide, high), size)   # in an ImGui frame: fills that part of it, letters size pixels high
    app.wants                                 # what the hub's to do, and then sets to None: ("run", path), "leave"
    app.open(path), app.told(text)            # shows a world's program; and what it said when it ran
"""
import os
import time

from andopy_gui import imgui
from andopy_gui.hub import assistant, lights, worlds

SIGNS = ("    ",
         "(", ")", ":", "=", '"', "'", "[", "]", "{", "}", ".", ",", "_", "#", "+", "-", "*", "/", "<", ">", "!",
         "%")
MONO = ("C:/Windows/Fonts/consola.ttf", "/System/Library/Fonts/Supplemental/Andale Mono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
        "/system/fonts/DroidSansMono.ttf")
PAUSE = 0.9                                              # seconds without a letter: what comes next is undone by itself
LOOKS = {"you": (0.62, 0.80, 1.0, 1.0), "it": (0.94, 0.94, 0.92, 1.0), "does": (0.62, 0.66, 0.70, 1.0),
         "wrong": (1.0, 0.62, 0.50, 1.0)}
START = '''"""{title}: a new world."""
from andopy_gui import controls, gl, imgui, scene

view = gl.window("{title}")
ui, ctl = imgui.Renderer(view), controls.Controls(view)
cam = scene.Camera((0, 1.6, 0), (0, 1.2, 3))
cam.kind = "inside"                       # in a headset, these are your own eyes
things = {{}}


def draw(f):
    ctl.update(playing=True)
    if not things:
        things["floor"] = scene.Mesh.plane(20, 20)
        things["cube"] = scene.Mesh.cube(0.6)
    scene.clear((0.45, 0.62, 0.82, 1))
    scene.draw(things["floor"], cam, f, color=(0.36, 0.48, 0.34))
    turn = scene.translate(0, 1.2, 3) @ scene.rotate_y(f.time * 40)
    scene.draw(things["cube"], cam, f, model=turn, color=(0.95, 0.55, 0.2))
    ui.new_frame(f)
    ui.render()
    ctl.end_frame()


gl.run(view, draw)
'''


class App:
    """See the module's doc."""

    def __init__(self, shelf, sound=None, helper=None):
        self.shelf, self.sound, self.wants = shelf, sound or (lambda *_: None), None
        self.it = helper or assistant.Assistant(shelf)
        self.lights = lights.Lights()
        self.path, self.text, self.saved = None, "", ""
        self.said, self.wrong = "", False                # what the world that's open said, when it last ran
        self.page, self.helps = "code", False            # "code", "new" (a name for one), "key", "throw", "lights"
        self.name = self.question = self._key = ""
        self._address = self._model = None               # (what's being typed there, or None)
        self._past, self._ahead, self._typed = [], [], 0.0
        self._gen, self._put, self._focus, self._mono = 0, [], False, None
        self._n = 0                                      # how much of the talk has been seen
        if shelf.worlds:
            self.open(shelf.worlds[0].path)

    # ------------------------------------------------------------------ the file
    @property
    def file(self):
        return os.path.basename(self.path) if self.path else ""

    @property
    def dirty(self):
        return self.path is not None and self.text != self.saved

    def open(self, path):
        """Opens a world's program: what's open is saved first."""
        if self.path is not None and path != self.path:
            self.save()
        if path != self.path:
            self.said, self.wrong, self._past, self._ahead = "", False, [], []
        self.path, self.page = path, "code"
        self.saved = worlds._read(path).replace("\r\n", "\n")
        self._show(self.saved)

    def _show(self, text):
        self.text, self._gen = text, self._gen + 1       # (another name for ImGui, that keeps its own copy of the text)

    def save(self):
        if self.dirty:
            if "\t" in self.text:
                self.text = self.text.expandtabs(4)
            self.shelf.write(self.file, self.text)
            self.saved = self.text
            self.shelf.look()

    def undo(self, back=True):
        """What was typed last, since the pause before it; back=False: again."""
        one, other = (self._past, self._ahead) if back else (self._ahead, self._past)
        if one:
            other.append(self.text)
            self._show(one.pop())
            self._typed = 0.0

    def _changed(self, text):
        now = time.perf_counter()
        if now - self._typed > PAUSE:
            self._past = self._past[-80:] + [self.text]
            self._ahead = []
        self._typed, self.text = now, text

    def make(self, title):
        """A new world, with a floor and a cube in it."""
        title = " ".join(title.replace('"', "").replace("\\", "").replace(":", "").split())[:40] or "My world"
        name = self.shelf.new_name(title)
        path = self.shelf.write(name, START.format(title=title))
        self.shelf.look()
        self.open(path)

    def run(self):
        self.save()
        if self.path:
            self.wants = "run", self.path

    def told(self, text, wrong=False):
        self.said, self.wrong = text.strip(), wrong

    def ask(self, text):
        self.save()
        if self.it.ready and self.it.ask(text, self.file or None):
            self.question = ""
        elif not self.it.ready:
            self.page = "key"

    def _follow(self):
        """What the assistant has written: it's what's open."""
        wrote, self.it.wrote[:] = list(self.it.wrote), []
        if wrote:
            self.shelf.look()
            path, was = os.path.join(self.shelf.folder, wrote[-1]), self.text
            same = path == self.path
            self.path = None if same else self.path
            past = self._past + [was]
            self.open(path)
            if same and was != self.text:                # (undo has it as it was)
                self._past = past

    # ------------------------------------------------------------------ on the screen
    def draw(self, at, size=20.0, leave="Stand up"):
        """Fills a part of the canvas: at: (left, top, wide, high), in pixels. leave: what the way out's called."""
        self._follow()
        F, C = imgui.WindowFlags_, imgui.Col_
        x, y, w, h = at
        style = imgui.get_style()
        if self._mono is None:
            path = next((p for p in MONO if os.path.exists(p)), None)
            fonts = imgui.get_io().fonts
            self._mono = fonts.add_font_from_file_ttf(path, 16.0) if path else fonts.add_font_default()
        imgui.push_font(imgui.get_font(), size / style.font_scale_dpi)
        for c, v in ((C.window_bg, (0.075, 0.085, 0.105, 1)), (C.child_bg, (0.055, 0.062, 0.078, 1)),
                     (C.frame_bg, (0.045, 0.05, 0.065, 1)), (C.button, (0.16, 0.19, 0.24, 1)),
                     (C.button_hovered, (0.23, 0.29, 0.37, 1)), (C.button_active, (0.30, 0.42, 0.56, 1)),
                     (C.header, (0.16, 0.25, 0.36, 1)), (C.header_hovered, (0.20, 0.31, 0.44, 1))):
            imgui.push_style_color(c, v)
        imgui.push_style_var(imgui.StyleVar_.window_rounding, 0.0)
        imgui.push_style_var(imgui.StyleVar_.frame_border_size, 1.0)
        imgui.set_next_window_pos((x, y), imgui.Cond_.always)
        imgui.set_next_window_size((w, h), imgui.Cond_.always)
        imgui.begin("Andopy###computer", None, F.no_title_bar | F.no_resize | F.no_move | F.no_collapse |
                    F.no_saved_settings | F.no_docking | F.no_nav | F.no_bring_to_front_on_focus)
        try:
            self._bar(size, leave)
            foot = size * 0.4
            self._files(size * 11.5, -foot)
            imgui.same_line()
            wide = imgui.get_content_region_avail()[0]
            if self.helps:
                wide -= max(size * 19, wide * 0.42)
            imgui.begin_child("middle", (wide, -foot))
            {"code": self._code, "new": self._new, "throw": self._throw, "key": self._keys,
             "lights": self._lights}[self.page](size)
            imgui.end_child()
            if self.helps:
                imgui.same_line()
                imgui.begin_child("assistant", (0, -foot), True)
                self._talk(size)
                imgui.end_child()
        finally:
            imgui.end()
            imgui.pop_style_var(2)
            imgui.pop_style_color(8)
            imgui.pop_font()

    def _button(self, words, high, on=True, colour=None):
        imgui.begin_disabled(not on)
        if colour:
            imgui.push_style_color(imgui.Col_.button, colour)
        got = imgui.button(words, (0, high))
        if colour:
            imgui.pop_style_color()
        imgui.end_disabled()
        if got:
            self.sound("ui_click", 0.3)
        return got

    def _bar(self, em, leave):
        """Along the top: what can be done."""
        io, K, high = imgui.get_io(), imgui.Key, em * 1.9
        ctrl = io.key_ctrl

        def chord(k):
            return ctrl and imgui.is_key_pressed(k, False)
        if self._button("Run", high, bool(self.path) and not self.it.busy, (0.12, 0.42, 0.26, 1)) or \
                imgui.is_key_pressed(K.f5, False) and self.path and not self.it.busy:
            self.run()
        imgui.same_line()
        if self._button("Save", high, self.dirty) or chord(K.s):
            self.save()
        imgui.same_line()
        if self._button("Undo", high, bool(self._past)):
            self.undo()
        imgui.same_line()
        if self._button("Redo", high, bool(self._ahead)):
            self.undo(False)
        imgui.same_line()
        if self._button("New", high):
            self.page, self.name, self._focus = "new", "", True
        imgui.same_line()
        if self._button("Bin", high, bool(self.path) and not self.it.busy):
            self.page = "throw"
        imgui.same_line()
        if self._button("Assistant", high, colour=(0.42, 0.27, 0.14, 1) if self.helps else None):
            self.helps = not self.helps
            if self.helps and not self.it.models:
                self.it.look()
        imgui.same_line()
        if self._button("Lights", high, colour=(0.30, 0.18, 0.42, 1) if self.page == "lights" else None):
            self.page = "code" if self.page == "lights" else "lights"
        imgui.same_line()
        name = self.file + (" *" if self.dirty else "")
        room = imgui.get_content_region_avail()[0]
        out = imgui.calc_text_size(leave)[0] + em * 1.2
        if imgui.calc_text_size(name)[0] < room - out - em:
            imgui.align_text_to_frame_padding()
            imgui.text_disabled(name)
            imgui.same_line()
            room = imgui.get_content_region_avail()[0]
        imgui.set_cursor_pos_x(imgui.get_cursor_pos()[0] + max(0.0, room - out))
        if self._button(leave, high):
            self.save()
            self.wants = "leave"

    def _files(self, wide, foot):
        if imgui.begin_child("files", (wide, foot), True):
            for title, own in (("Yours", True), ("Andopy's", False)):
                some = [w for w in self.shelf.worlds if w.own == own]
                if some:
                    imgui.separator_text(title)
                for w in some:
                    if imgui.selectable(f"{w.title}##{w.name}", w.path == self.path):
                        self.open(w.path)
        imgui.end_child()

    def _code(self, em):
        """What's open, the signs under it, and what it said."""
        if self.path is None:
            imgui.text_wrapped("Nothing's open. New makes a world, or choose one on the left.")
            return
        said = em * (9.0 if self.said else 0.0)
        imgui.push_font(self._mono, em * 0.92 / imgui.get_style().font_scale_dpi)
        if self._focus:
            imgui.set_keyboard_focus_here()
        io = imgui.get_io()
        if self._put and not self._focus and self._was_active:
            io.add_input_characters_utf8(self._put.pop(0))
        self._focus = False
        F = imgui.InputTextFlags_
        changed, text = imgui.input_text_multiline(
            f"##code{self.path}{self._gen}", self.text, (-1, -(em * 2.4 + said)),
            F.allow_tab_input | (F.read_only if self.it.busy else 0))
        self._was_active = imgui.is_item_active()
        if changed and text != self.text:
            self._changed(text)
        imgui.pop_font()
        n, room = len(SIGNS), imgui.get_content_region_avail()[0]
        gap = em * 0.18
        w = (room - gap * (n + 1)) / (n + 1)
        for i, s in enumerate(SIGNS):
            if i:
                imgui.same_line(0, gap)
            name = "Tab" if s == "    " else s + " " * (s == "#")
            if imgui.button(f"{name}##s{i}", (w * (2 if i == 0 else 1), em * 1.8)):
                self._put.append(s)                      # (it goes where the letters were going)
                self._focus = True
                self.sound("ui_click", 0.2)
        if self.said:
            if imgui.begin_child("said", (0, 0), True):
                imgui.text_colored(LOOKS["wrong" if self.wrong else "does"], "It went wrong. The last line says what:"
                                   if self.wrong else "What it said:")
                if self.wrong and self.it.ready:
                    imgui.same_line()
                    if imgui.small_button("Ask the assistant") and not self.it.busy:
                        self.helps = True
                        self.ask(f"{self.file} went wrong when I ran it. Can you put it right?\n\n{self.said[-3000:]}")
                imgui.text_wrapped(self.said[-5000:])
            imgui.end_child()

    _was_active = False

    def _new(self, em):
        imgui.separator_text("A new world")
        imgui.text_wrapped("What's it called? That's the sign over its portal.")
        if self._focus:
            imgui.set_keyboard_focus_here()
            self._focus = False
        imgui.set_next_item_width(-1)
        done, self.name = imgui.input_text("##name", self.name, imgui.InputTextFlags_.enter_returns_true)
        if self._button("Make it", em * 2) or done:
            self.make(self.name)
        imgui.same_line()
        if self._button("Never mind", em * 2):
            self.page = "code"

    def _lights(self, em):
        """The keyboard's, the mouse's and the tower's."""
        L = self.lights
        imgui.separator_text("The desk's lights")
        imgui.text_disabled("The keys, the mouse and the tower's fans all show the same.")
        imgui.spacing()
        for i, (k, name) in enumerate(lights.PROFILES.items()):
            if i % 2:
                imgui.same_line(em * 13)
            if imgui.radio_button(name, L.now == k):
                L.set(k)
        imgui.spacing()
        imgui.separator_text("One colour")
        for i, (k, c) in enumerate(lights.COLOURS.items()):
            if i:
                imgui.same_line()
            on = L.now == k
            imgui.push_style_color(imgui.Col_.border, (1, 1, 1, 1) if on else (0, 0, 0, 0.6))
            imgui.push_style_var(imgui.StyleVar_.frame_border_size, 3.0 if on else 1.0)
            if imgui.color_button(k.capitalize(), (*c, 1.0), imgui.ColorEditFlags_.no_alpha, (em * 2.6, em * 2.6)):
                L.set(k)
            imgui.pop_style_var()
            imgui.pop_style_color()
        imgui.spacing()
        if imgui.radio_button("Off", L.now == "off"):
            L.set("off")
        imgui.spacing()
        if self._button("Done", em * 2):
            self.page = "code"

    def _throw(self, em):
        imgui.separator_text("Into the bin")
        imgui.text_wrapped(f"{self.file} goes, and its portal with it. It's kept in .bin there, if you want it back.")
        if self._button("Throw it away", em * 2, colour=(0.45, 0.17, 0.14, 1)):
            w = next((w for w in self.shelf.worlds if w.path == self.path), None)
            self.path, self.page = None, "code"
            if w is not None:
                self.shelf.remove(w)
                self.shelf.look()
            if self.shelf.worlds:
                self.open(self.shelf.worlds[0].path)
        imgui.same_line()
        if self._button("Keep it", em * 2):
            self.page = "code"

    def _keys(self, em):
        """The assistant's key, and which model it is."""
        it = self.it
        imgui.separator_text("The assistant")
        for which, name in (("claude", "Claude"), ("open", "OpenAI-compatible server")):
            if imgui.radio_button(name, it.service == which) and it.service != which and not it.busy:
                it.service, self._key, self._address, self._model = which, "", None, None
                it.look()
            imgui.same_line()
        imgui.new_line()
        if it.service == "open":
            imgui.text_wrapped("Any server that's asked as OpenAI's is, on this computer, on your network or on the "
                               "internet. What you ask and the worlds it reads are sent to its address. One on this "
                               "computer mostly needs no key.")
            self._server(em)
        else:
            imgui.text_wrapped("The assistant is Claude, asked with an API key of your own, from "
                               "console.anthropic.com. What you ask and the worlds it reads are sent there, and it's "
                               "paid for by your account. If a model won't answer something, another of Anthropic's "
                               "may.")
        imgui.text_disabled("The key's kept here, for you alone to read:")
        imgui.text_wrapped(assistant._kept())
        imgui.set_next_item_width(-1)
        done, self._key = imgui.input_text("##key", self._key, imgui.InputTextFlags_.password |
                                           imgui.InputTextFlags_.enter_returns_true)
        if self._button("Paste", em * 2):
            self._key = (self.paste() or "").strip()
        imgui.same_line()
        if self._button("Keep it", em * 2, bool(self._key.strip())) or done and self._key.strip():
            it.key, self._key = self._key, ""
            it.look()
        imgui.same_line()
        if self._button("Forget it", em * 2, it.own_key):
            it.key = ""
            it.look()
        imgui.same_line()
        if self._button("Done", em * 2):
            self.page = "code"
        if it.why:
            imgui.text_colored(LOOKS["wrong"], "That didn't work:")
            imgui.text_wrapped(it.why)
        elif it.looking:
            imgui.text_disabled("Asking which models there are...")
        if it.service == "open" and not it.looking or it.models:
            imgui.separator_text("Which model")
            if it.service == "open":                     # (not every server says which it has)
                imgui.set_next_item_width(-em * 6)
                typed = it.model if self._model is None else self._model
                done, now = imgui.input_text("##model", typed, imgui.InputTextFlags_.enter_returns_true)
                self._model = now if now != typed or self._model is not None else None
                imgui.same_line()
                if self._button("Use it", em * 1.7, bool(now.strip()) and now != it.model) or done and now.strip():
                    it.model, self._model = now, None
            for i, name in it.models:
                if imgui.selectable(f"{name}##{i}", i == it.model):
                    it.model, self._model = i, None

    def _server(self, em):
        """Where a server of the user's own is."""
        it = self.it
        typed = it.address if self._address is None else self._address
        imgui.set_next_item_width(-em * 13)
        done, now = imgui.input_text("##address", typed, imgui.InputTextFlags_.enter_returns_true)
        self._address = now if now != typed or self._address is not None else None
        imgui.same_line()
        ready = bool(now.strip()) and not it.busy
        if self._button("Ask it", em * 1.7, ready) or done and ready:
            it.address, self._address, self._key, self._model = now, None, "", None
            it.look()
        imgui.same_line()
        if imgui.begin_combo("##servers", "Usual ones"):
            for name, url in assistant.SERVERS:
                if imgui.selectable(name, url == it.address) and not it.busy:
                    it.address, self._address, self._key, self._model = url, None, "", None
                    it.look()
            imgui.end_combo()

    @staticmethod
    def paste():
        """What's been copied, here or in another program."""
        try:
            import glfw
            return (glfw.get_clipboard_string(None) or b"").decode("utf-8", "replace") or imgui.get_clipboard_text()
        except Exception:  # noqa: BLE001  (it isn't a PC, or what's been copied isn't words)
            pass
        return imgui.get_clipboard_text()

    def _talk(self, em):
        """The assistant: what's been said, and what to say next."""
        it = self.it
        name = dict(it.models).get(it.model, it.model) if it.ready else ""
        if self._button("Key & model", em * 1.7):
            self.page = "code" if self.page == "key" else "key"
        imgui.same_line()
        if self._button("New talk", em * 1.7, bool(it.lines) and not it.busy):
            it.new()
        imgui.same_line()
        imgui.align_text_to_frame_padding()
        imgui.text_disabled(name)
        low = em * (8.2 + (4.4 if it.asks else 0.0))
        if imgui.begin_child("talk", (0, -low)):
            if not it.lines:
                imgui.text_wrapped("Say what world you'd like: \"a quiet pond at night, with fireflies I can catch\". "
                                   "Or ask for a change to the one that's open." if it.ready else
                                   "It writes worlds with you, once it has a key, or a server to ask: "
                                   "see Key & model.")
            for q in list(it.lines):
                imgui.push_style_color(imgui.Col_.text, LOOKS[q.who])
                imgui.text_wrapped(("> " if q.who == "you" else "") + q.text)
                imgui.pop_style_color()
                imgui.dummy((0, em * 0.2))
            if it.busy and not it.asks:
                imgui.text_disabled("." * (1 + int(time.perf_counter() * 2) % 3))
            n = sum(len(q.text) + 1 for q in it.lines)
            if n != self._n:
                self._n = n
                imgui.set_scroll_here_y(1.0)
        imgui.end_child()
        if it.asks:
            imgui.text_wrapped(it.asks)
            if self._button("Yes, run it", em * 1.9, colour=(0.12, 0.42, 0.26, 1)):
                it.answer(True)
            imgui.same_line()
            if self._button("No", em * 1.9):
                it.answer(False)
        F = imgui.InputTextFlags_
        send, self.question = imgui.input_text_multiline("##ask", self.question, (-1, em * 5.4), F.word_wrap |
                                                         F.ctrl_enter_for_new_line | F.enter_returns_true)
        if it.busy:
            if self._button("Stop", em * 1.9, colour=(0.45, 0.17, 0.14, 1)):
                it.stop()
        elif self._button("Send", em * 1.9, bool(self.question.strip())) or send and self.question.strip():
            self.ask(self.question)
