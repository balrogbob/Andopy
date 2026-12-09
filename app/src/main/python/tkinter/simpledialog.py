"""tkinter.simpledialog for Andopy: ask for a string or number in an Android dialog."""

import tkinter
from tkinter import messagebox

__all__ = ["SimpleDialog", "Dialog", "askinteger", "askfloat", "askstring"]


def _ask(title, prompt, initial, kind, password=False):
    app = tkinter._app()
    answer = app.request({"q": "dialog", "kind": "input", "title": str(title or ""), "prompt": str(prompt or ""),
                          "initial": "" if initial is None else str(initial), "type": kind,
                          "password": bool(password)})
    return answer.get("v")


def _ask_number(title, prompt, convert, kind, initialvalue=None, minvalue=None, maxvalue=None, **kw):
    initial = initialvalue
    while True:
        text = _ask(title, prompt, initial, kind)
        if text is None:
            return None
        try:
            value = convert(text)
        except ValueError:
            messagebox.showwarning("Illegal value", "Not a valid number.\nPlease try again")
            initial = text
            continue
        if minvalue is not None and value < minvalue:
            messagebox.showwarning("Too small", "The allowed minimum value is %s. Please try again." % minvalue)
            initial = text
            continue
        if maxvalue is not None and value > maxvalue:
            messagebox.showwarning("Too large", "The allowed maximum value is %s. Please try again." % maxvalue)
            initial = text
            continue
        return value


def askinteger(title, prompt, **kw):
    return _ask_number(title, prompt, int, "int", **kw)


def askfloat(title, prompt, **kw):
    return _ask_number(title, prompt, float, "float", **kw)


def askstring(title, prompt, **kw):
    return _ask(title, prompt, kw.get("initialvalue"), "text", password=bool(kw.get("show")))


class SimpleDialog:
    """A message with a row of buttons; go() returns the index of the one pressed."""

    def __init__(self, master, text="", buttons=[], default=None, cancel=None, title=None, class_=None):
        self.text = text
        self.buttons = list(buttons)
        self.default = default
        self.cancel = cancel
        self.title = title

    def go(self):
        app = tkinter._app()
        if len(self.buttons) <= 3:
            answer = app.request({"q": "dialog", "kind": "message", "title": str(self.title or ""),
                                  "message": str(self.text), "buttons": [str(b) for b in self.buttons],
                                  "cancel": self.cancel if self.cancel is not None else -1})
        else:
            answer = app.request({"q": "dialog", "kind": "list", "title": str(self.text),
                                  "items": [str(b) for b in self.buttons]})
        v = answer.get("v")
        return self.cancel if v is None or v < 0 else v


class Dialog(tkinter.Toplevel):
    """Base class for custom dialogs: override body() and apply(), as in CPython."""

    def __init__(self, parent, title=None):
        master = parent or tkinter._get_default_root("create dialog window")
        tkinter.Toplevel.__init__(self, master)
        if title:
            self.title(title)
        self.parent = parent
        self.result = None
        body = tkinter.Frame(self)
        self.initial_focus = self.body(body)
        body.pack(padx=5, pady=5)
        self.buttonbox()
        if self.initial_focus is None:
            self.initial_focus = self
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.initial_focus.focus_set()
        self.wait_window(self)

    def destroy(self):
        self.initial_focus = None
        tkinter.Toplevel.destroy(self)

    def body(self, master):
        pass

    def buttonbox(self):
        box = tkinter.Frame(self)
        w = tkinter.Button(box, text="OK", width=10, command=self.ok, default=tkinter.ACTIVE)
        w.pack(side=tkinter.LEFT, padx=5, pady=5)
        w = tkinter.Button(box, text="Cancel", width=10, command=self.cancel)
        w.pack(side=tkinter.LEFT, padx=5, pady=5)
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)
        box.pack()

    def ok(self, event=None):
        if not self.validate():
            if self.initial_focus is not None:
                self.initial_focus.focus_set()
            return
        self.withdraw()
        try:
            self.apply()
        finally:
            self.cancel()

    def cancel(self, event=None):
        self.destroy()

    def validate(self):
        return 1

    def apply(self):
        pass
