"""A small menu of pages in pages, written as plain text: what's on a player's wrist in a headset (andopy_gui.wrist),
or in a window on a screen.

    # Anything after a # is a note
    Gold: {gold}
    Bag:
        <- bag
        Drink a potion -> use potion
    Options:
        Torch = torch
        Loudness = volume 0 to 10
        Pace = pace slow / normal / fast
        Looks:
            "These words are shown just as they are -> see?"
    Save the game -> save

One line each, and what's further in belongs to the page above it:

    Words:                       a page, with what's further in under it
    Words -> name more words     a button: does["name"]("more words"), or does["name"]() with no more words
    Words = name                 a switch, on or off (True or False)
    Words = name 0 to 10 by 2    a slider ("by" can be left out)
    Words = name one / two       one of these
    <- name                      a part that the program fills: fills["name"]() gives (words, a function or None) rows
    anything else                words to read; {name} in them is a value's

    m = Menu(open("wrist.menu").read(), does={"save": self.save, "use": self.use}, values=self.settings,
             fills={"bag": lambda: [(i.name, lambda i=i: self.use(i)) for i in self.bag]})
    m.draw(width)                # in a Dear ImGui window

values: a dictionary, or any object: its keys, or its attributes, are the names. What can't be read raises Wrong, with
the line; problems(text) lists it all. Editor makes and changes one without any typing of signs, and
"python -m andopy_gui.wristmenu FILE" opens it on a file.
"""
import re

__all__ = ["Menu", "Node", "Wrong", "Editor", "parse", "dump", "problems", "KINDS"]

KINDS = {  # {kind: what it's called in the editor}
    "page": "A page", "do": "A button", "yes": "A switch", "range": "A slider", "choice": "One of several",
    "text": "Words", "fill": "Filled by the program", "note": "A note (not shown)"
}
STEP = 4
_NAME = r"[A-Za-z_][\w.]*"
_NUMBER = r"[-+]?\d+(?:\.\d+)?"
_RANGE = re.compile(rf"^({_NUMBER})\s+to\s+({_NUMBER})(?:\s+by\s+({_NUMBER}))?$")
_VALUE = re.compile(r"\{(" + _NAME + r")(?::([^{}]*))?\}")


class Wrong(ValueError):
    """A line that isn't a menu's. line: its number, from 1; why."""

    def __init__(self, line, why):
        super().__init__(f"line {line}: {why}")
        self.line, self.why = line, why


class Node:
    """One line. kind: see KINDS; words: what the player reads; name: the program's; more: a button's other words;
    low, high, by: a slider's; ways: what there is to choose from; rows: a page's lines; line: where it was read."""

    def __init__(self, kind, words="", name="", more="", low=0.0, high=1.0, by=0.0, ways=(), rows=(), line=0):
        self.kind, self.words, self.name, self.more, self.line = kind, words, name, more, line
        self.low, self.high, self.by, self.ways, self.rows = low, high, by, list(ways), list(rows)

    def text(self):
        """Its own line, without what's in it."""
        w = self.words.strip()
        if self.kind not in ("text", "note"):            # (signs of its own would make another line of it)
            w = re.sub(r"\s(->|=)(?=\s|$)", " ", " " + w).strip('#"< ')
        if self.kind == "page":
            return w + ":"
        if self.kind == "do":
            return f"{w} -> {self.name} {self.more}".rstrip()
        if self.kind == "fill":
            return f"<- {self.name}"
        if self.kind == "note":
            return f"# {w}".rstrip()
        if self.kind == "text":
            return w if w and _line(w, 0).kind == "text" and not w.startswith('"') else f'"{w}"'
        tail = {"yes": "", "choice": " / ".join(self.ways),
                "range": f"{self.low:g} to {self.high:g}" + (f" by {self.by:g}" if self.by else "")}[self.kind]
        return f"{w} = {self.name} {tail}".rstrip()

    def __repr__(self):
        return f"<{self.text()}>"


def _line(s, n):
    """The Node of one line's words, whatever's wrong with it: that's its second one, why (or "")."""
    node = _read(s, n)
    return node if isinstance(node, Node) else Node("wrong", node, line=n)


def _read(s, n):
    if s.startswith("#"):
        return Node("note", s[1:].strip(), line=n)
    if s.startswith('"'):
        return Node("text", s[1:-1] if len(s) > 1 and s.endswith('"') else s[1:], line=n)
    if s.startswith("<-"):
        name = s[2:].strip()
        return Node("fill", name=name, line=n) if re.fullmatch(_NAME, name) else \
            "after <- comes one name, of what the program fills it with"
    if " -> " in s or s.endswith(" ->"):
        words, _, rest = s.partition(" ->")
        name, _, more = rest.strip().partition(" ")
        return Node("do", words.strip(), name, more.strip(), line=n) if re.fullmatch(_NAME, name) else \
            "after -> comes the name of what's done"
    if " = " in s or s.endswith(" ="):
        words, _, rest = s.partition(" =")
        name, _, tail = rest.strip().partition(" ")
        tail = tail.strip()
        if not re.fullmatch(_NAME, name):
            return "after = comes the name of a value"
        if not tail:
            return Node("yes", words.strip(), name, line=n)
        m = _RANGE.match(tail)
        if m:
            low, high, by = float(m[1]), float(m[2]), float(m[3] or 0)
            return Node("range", words.strip(), name, low=low, high=high, by=by, line=n) if low < high and by >= 0 \
                else "a slider goes from the smaller number to the larger one"
        ways = [w.strip() for w in tail.split("/")]
        return Node("choice", words.strip(), name, ways=ways, line=n) if len(ways) > 1 and all(ways) else \
            "after the value's name comes nothing, or 0 to 10, or one / two / three"
    if s.endswith(":"):
        return Node("page", s[:-1].strip(), line=n) if s[:-1].strip() else "a page needs a name before its :"
    return Node("text", s, line=n)


def _parse(text):
    """(the page it all is, [Wrong])."""
    top, wrong = Node("page", "Menu"), []
    open_ = [(-1, top)]                                  # the pages we're in: (how far in their own line is, page)
    for n, raw in enumerate(text.replace("\ufeff", "").splitlines(), 1):
        s = raw.expandtabs(STEP)
        if not s.strip():
            continue
        far, node = len(s) - len(s.lstrip()), _line(s.strip(), n)
        if node.kind == "wrong":
            wrong.append(Wrong(n, node.words))
            continue
        while far <= open_[-1][0]:
            open_.pop()
        page = open_[-1][1]
        first = next((r for r in page.rows if r.kind != "note"), None)
        if node.kind != "note" and first is not None and first.far != far:
            wrong.append(Wrong(n, "it's further in than the line above, which isn't a page (that ends in a :)"
                               if far > first.far else "it isn't as far in as the lines it goes with"))
        node.far = far
        page.rows.append(node)
        if node.kind == "page":
            open_.append((far, node))
    return top, wrong


def parse(text):
    """The page that a menu's text is: a Node, with rows. Wrong, at the first line that isn't right."""
    top, wrong = _parse(text)
    if wrong:
        raise wrong[0]
    return top


def problems(text):
    """What's wrong with a menu's text: [Wrong], none if it's all right."""
    return _parse(text)[1]


def dump(page, far=0):
    """The text of a page's rows: what parse() reads."""
    out = []
    for r in page.rows:
        out.append(" " * far + r.text())
        if r.kind == "page":
            out.append(dump(r, far + STEP))
    return "\n".join(x.rstrip("\n") for x in out if x) + ("\n" if out else "")


def every(page):
    """All the Nodes there are in a page, and in those in it."""
    for r in page.rows:
        yield r
        if r.kind == "page":
            yield from every(r)


class Menu:
    """See the module's doc. page: the Node it's all in; at: the names of the pages that are open."""

    def __init__(self, text="", does=None, values=None, fills=None, title="Menu"):
        self.page = text if isinstance(text, Node) else parse(text)
        self.does, self.values, self.fills = does or {}, {} if values is None else values, fills or {}
        self.title, self.at = title, []
        self.wrong = ""                                  # the last thing that went wrong in what a row does

    def missing(self):
        """The names in it that the program hasn't got: [(the line, words)]."""
        out = []
        for r in every(self.page):
            if r.kind == "do" and r.name not in self.does:
                out.append((r.line, f"nothing is called {r.name!r} that a button could do"))
            elif r.kind == "fill" and r.name not in self.fills:
                out.append((r.line, f"nothing fills {r.name!r}"))
            elif r.kind in ("yes", "range", "choice") and not self._has(r.name):
                out.append((r.line, f"there's no value {r.name!r}"))
        return out

    def _has(self, name):
        return name in self.values if isinstance(self.values, dict) else hasattr(self.values, name)

    def get(self, name, other=None):
        if isinstance(self.values, dict):
            return self.values.get(name, other)
        return getattr(self.values, name, other)

    def set(self, name, value):
        if isinstance(self.values, dict):
            self.values[name] = value
        else:
            setattr(self.values, name, value)

    def words(self, s):
        """Words with the values in them."""
        def one(m):
            v = self.get(m[1], "?")
            try:
                return format(v, m[2]) if m[2] else f"{v:g}" if isinstance(v, float) else str(v)
            except (ValueError, TypeError):
                return str(v)
        return _VALUE.sub(one, s)

    @property
    def here(self):
        """The page that's open."""
        page, at = self.page, []
        for words in self.at:
            page_ = next((r for r in page.rows if r.kind == "page" and r.words == words), None)
            if page_ is None:                            # (it's another text by now)
                break
            page, at = page_, at + [words]
        self.at = at
        return page

    def back(self):
        """A page back. Whether there was one."""
        had = bool(self.at)
        self.at = self.at[:-1]
        return had

    def _try(self, fn, *args):
        try:
            return fn(*args)
        except Exception as e:  # noqa: BLE001  (a menu that fails is no reason to stop a game)
            import traceback
            traceback.print_exc()
            self.wrong = f"{type(e).__name__}: {e}"
            return None

    def draw(self, high=0.0):
        """The page that's open, in the Dear ImGui window that's begun. high: a row's height (0: as text is)."""
        from andopy_gui import imgui
        page, size = self.here, (-1, high)
        for i, r in enumerate(page.rows):
            imgui.push_id(f"{len(self.at)}/{i}")
            words = self.words(r.words)
            if r.kind == "page":
                if imgui.button(words + "  >", size):
                    self.at = self.at + [r.words]
            elif r.kind == "do":
                fn = self.does.get(r.name)
                imgui.begin_disabled(fn is None)
                if imgui.button(words, size) and fn is not None:
                    self.wrong = ""
                    self._try(fn, *([r.more] if r.more else []))
                imgui.end_disabled()
            elif r.kind == "yes":
                changed, on = imgui.checkbox(words, bool(self.get(r.name)))
                if changed:
                    self._try(self.set, r.name, on)
            elif r.kind == "range":
                self._slider(imgui, r, words)
            elif r.kind == "choice":
                imgui.text(words)
                now = str(self.get(r.name))
                for k, w in enumerate(r.ways):
                    if k and imgui.get_item_rect_max()[0] + 7 * len(w) + 60 < \
                            imgui.get_window_pos()[0] + imgui.get_window_width():
                        imgui.same_line()
                    if imgui.radio_button(w, now == w) and now != w:
                        self._try(self.set, r.name, w)
            elif r.kind == "text":
                imgui.text_wrapped(words)
            elif r.kind == "fill":
                rows = self._try(self.fills[r.name]) if r.name in self.fills else None
                for k, (w, fn) in enumerate(rows or ()):
                    if fn is None:
                        imgui.text_wrapped(str(w))
                    elif imgui.button(f"{w}##{k}", size):
                        self._try(fn)
            imgui.pop_id()
        if self.wrong:
            imgui.push_style_color(imgui.Col_.text, (1.0, 0.6, 0.45, 1.0))
            imgui.text_wrapped(self.wrong)
            imgui.pop_style_color()

    def _slider(self, imgui, r, words):
        v = self.get(r.name)
        v = float(v) if isinstance(v, (int, float)) else r.low
        whole = all(float(x).is_integer() for x in (r.low, r.high, r.by)) and (r.by or r.high - r.low > 2)
        imgui.text(words)
        imgui.set_next_item_width(-1)
        changed, new = imgui.slider_float(f"##{r.name}", v, r.low, r.high, "%.0f" if whole else "%.2f")
        if changed:
            by = r.by or (1.0 if whole else 0.0)
            if by:
                new = min(r.high, r.low + round((new - r.low) / by) * by)
            self._try(self.set, r.name, int(new) if whole else new)


# ---------------------------------------------------------------------- the editor

class Editor:
    """Makes a menu, in a Dear ImGui window: its lines to choose from, what the chosen one is, the text it all is, and
    how it looks. text: what it is now; draw() says whether that has changed.

        e = Editor(text, does=("save", "use"), values=("volume",), fills=("bag",))      # (the names there are)
        if e.draw(): save(e.text)
    """

    def __init__(self, text="", does=(), values=(), fills=()):
        self.does, self.values, self.fills = list(does), list(values), list(fills)
        self.chosen, self.wrong = None, []
        self.show(text)

    def show(self, text):
        self.text = text
        self.page, self.wrong = _parse(text)
        self.chosen = None
        self._menu()

    def _menu(self):
        """How it looks, with values of its own to try it with."""
        at = self.menu.at if hasattr(self, "menu") else []
        start = {"yes": lambda r: False, "range": lambda r: r.low, "choice": lambda r: r.ways[0] if r.ways else ""}
        old = getattr(self, "_tried", {})
        self._tried = {r.name: old.get(r.name, start[r.kind](r)) for r in every(self.page) if r.kind in start}
        self.menu = Menu(self.page, {r.name: lambda *a: None for r in every(self.page) if r.kind == "do"}, self._tried,
                         {r.name: lambda n=r.name: [(f"({n})", None)] for r in every(self.page) if r.kind == "fill"})
        self.menu.at = at

    def _changed(self):
        self.text = dump(self.page)
        self.wrong = problems(self.text)
        self._menu()

    # what can be done to the lines: each says whether anything came of it
    def _holds(self, node, page=None):
        """The page a line's in."""
        page = page or self.page
        for r in page.rows:
            if r is node:
                return page
            found = self._holds(node, r) if r.kind == "page" else None
            if found is not None:
                return found
        return None

    def add(self, kind="do"):
        """A new line under the chosen one, or in it, if that's a page."""
        new = Node(kind, {"page": "A page", "do": "Do it", "text": "Words", "fill": ""}.get(kind, KINDS[kind]),
                   {"do": (self.does or ["save"])[0], "fill": (self.fills or ["rows"])[0], "page": "", "text": "",
                    "note": ""}.get(kind, (self.values or ["value"])[0]), high=10.0, ways=("one", "two"))
        at = self.chosen
        if at is None:
            self.page.rows.append(new)
        elif at.kind == "page":
            at.rows.append(new)
        else:
            rows = self._holds(at).rows
            rows.insert(rows.index(at) + 1, new)
        self.chosen = new
        self._changed()
        return True

    def remove(self):
        page = self._holds(self.chosen)
        k = page.rows.index(self.chosen)
        page.rows.pop(k)
        self.chosen = page.rows[min(k, len(page.rows) - 1)] if page.rows else None if page is self.page else page
        self._changed()
        return True

    def move(self, by):
        """Up (-1) or down (1), into and out of pages on the way."""
        page = self._holds(self.chosen)
        k = page.rows.index(self.chosen)
        if 0 <= k + by < len(page.rows):
            next_ = page.rows[k + by]
            page.rows.pop(k)
            if next_.kind == "page":
                next_.rows.insert(len(next_.rows) if by < 0 else 0, self.chosen)
            else:
                page.rows.insert(k + by, self.chosen)
        elif page is self.page:
            return False
        else:
            page.rows.pop(k)
            rows = self._holds(page).rows
            rows.insert(rows.index(page) + (by > 0), self.chosen)
        self._changed()
        return True

    # ------------------------------------------------------------------ drawing
    def _rows(self, imgui, page, far=0):
        for r in list(page.rows):
            if imgui.selectable("    " * far + (r.text() or " ") + f"##{id(r)}", r is self.chosen):
                self.chosen = None if r is self.chosen else r
            if r.kind == "page":
                self._rows(imgui, r, far + 1)

    def _name(self, imgui, label, now, known):
        changed, new = imgui.input_text(label, now)
        if known:
            imgui.same_line()
            if imgui.arrow_button(f"##{label}", imgui.Dir.down):
                imgui.open_popup(f"known{label}")
            if imgui.begin_popup(f"known{label}"):
                for n in known:
                    if imgui.selectable(n, n == now):
                        changed, new = True, n
                imgui.end_popup()
        new = re.sub(r"[^\w.]", "_", new.strip())
        return changed and bool(re.fullmatch(_NAME, new)), new

    def _fields(self, imgui, r):
        """What the chosen line is. Whether it's another now."""
        did = False
        imgui.text_disabled(KINDS[r.kind])
        if r.kind != "fill":
            changed, words = imgui.input_text("Words", r.words)
            words = words.replace("\n", " ")
            if changed and (r.kind in ("text", "note") or words.strip()):
                r.words, did = words, True
        if r.kind in ("do", "yes", "range", "choice", "fill"):
            label = {"do": "What it does", "fill": "What fills it"}.get(r.kind, "Which value")
            known = {"do": self.does, "fill": self.fills}.get(r.kind, self.values)
            changed, name = self._name(imgui, label, r.name, known)
            if changed:
                r.name, did = name, True
        if r.kind == "do":
            changed, more = imgui.input_text("And with", r.more)
            if changed:
                r.more, did = more.strip(), True
        elif r.kind == "range":
            for name, label in (("low", "From"), ("high", "To"), ("by", "In steps of")):
                changed, v = imgui.input_float(label, float(getattr(r, name)))
                if changed:
                    setattr(r, name, v)
                    did = True
            if r.high <= r.low:
                r.high = r.low + 1.0
            r.by = max(0.0, r.by)
        elif r.kind == "choice":
            changed, ways = imgui.input_text("Which there are", " / ".join(r.ways))
            ways = [w.strip() for w in ways.split("/") if w.strip()]
            if changed and len(ways) > 1:
                r.ways, did = ways, True
        return did

    def draw(self, high=0.0):
        """In the window that's begun. Whether the text has changed."""
        from andopy_gui import imgui
        was = self.text
        if imgui.begin_tab_bar("menu"):
            if imgui.begin_tab_item("Lines"):
                self._lines(imgui, high)
                imgui.end_tab_item()
            if imgui.begin_tab_item("As text"):
                changed, text = imgui.input_text_multiline("##text", self.text, (-1, high or 260),
                                                           imgui.InputTextFlags_.allow_tab_input)
                if changed:
                    self.show(text)
                imgui.end_tab_item()
            if imgui.begin_tab_item("How it looks"):
                imgui.begin_child("looks", (0, high or 260), imgui.ChildFlags_.borders)
                if self.menu.at and imgui.button("<  Back"):
                    self.menu.back()
                self.menu.draw()
                imgui.end_child()
                imgui.end_tab_item()
            imgui.end_tab_bar()
        for w in self.wrong[:4]:
            imgui.text_colored((1.0, 0.6, 0.4, 1.0), str(w))
        return self.text != was

    def _lines(self, imgui, high):
        if self.wrong:                                   # (it would lose what it can't read)
            imgui.text_wrapped("Put this right in the text first:")
            return
        imgui.begin_child("lines", (0, (high or 260) * 0.6), imgui.ChildFlags_.borders)
        self._rows(imgui, self.page)
        if not self.page.rows:
            imgui.text_disabled("Nothing yet: add a line")
        imgui.end_child()
        if imgui.button("Add..."):
            imgui.open_popup("add")
        if imgui.begin_popup("add"):
            for kind, words in KINDS.items():
                if imgui.menu_item(words):
                    self.add(kind)
            imgui.end_popup()
        if self.chosen is None:
            return
        for label, fn in (("Up", lambda: self.move(-1)), ("Down", lambda: self.move(1)), ("Remove", self.remove)):
            imgui.same_line()
            if imgui.button(label):
                fn()
        if self.chosen is not None:
            imgui.push_id(str(id(self.chosen)))
            if self._fields(imgui, self.chosen):
                self._changed()
            imgui.pop_id()


FIRST = """# What's on the player's wrist. Any words, then -> and what they do.
Bag:
    <- bag
Save the game -> save
"""


def run(path):
    """The editor, on a file, in a window of its own."""
    import os

    from andopy_gui import gl, imgui, scene
    view = gl.window("A wrist menu", size=(720, 620))
    ui = imgui.Renderer(view, ini=None)
    text = FIRST
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
    e, kept = Editor(text), [text if os.path.exists(path) else None]

    def draw(f):
        scene.clear((0.08, 0.08, 0.1, 1))
        ui.new_frame(f)
        imgui.set_next_window_pos((0, 0))
        imgui.set_next_window_size((f.width, f.height))
        imgui.begin("##menu", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move)
        imgui.begin_disabled(kept[0] == e.text or bool(e.wrong))
        if imgui.button("Save"):
            with open(path, "w", encoding="utf-8") as file:
                file.write(e.text)
            kept[0] = e.text
        imgui.end_disabled()
        imgui.same_line()
        imgui.text(os.path.basename(path) + ("" if kept[0] == e.text else " *"))
        e.draw(f.height * 0.6)
        imgui.end()
        ui.render()

    gl.run(view, draw)


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        sys.exit("python -m andopy_gui.wristmenu FILE.menu")
    run(sys.argv[1])
