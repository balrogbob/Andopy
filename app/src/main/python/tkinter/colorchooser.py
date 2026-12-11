"""tkinter.colorchooser for Andopy: pick a color from a list or type one."""

import tkinter
from tkinter import simpledialog

__all__ = ["Chooser", "askcolor"]

_CHOICES = ["black", "white", "red", "green", "blue", "yellow", "orange", "purple", "pink", "brown",
            "gray", "cyan", "magenta", "navy", "teal", "maroon", "olive", "lime", "gold", "skyblue"]


def askcolor(color=None, **options):
    app = tkinter._app()
    items = _CHOICES + ["Other (type a name or #rrggbb)…"]
    answer = app.request({"q": "dialog", "kind": "list", "title": options.get("title", "Color"), "items": items})
    i = answer.get("v")
    if i is None:
        return (None, None)
    if i == len(_CHOICES):
        name = simpledialog.askstring(options.get("title", "Color"), "Color name or #rrggbb",
                                      initialvalue=str(color or ""))
        if not name:
            return (None, None)
    else:
        name = _CHOICES[i]
    try:
        rgb = tkinter._rgb(name)
    except tkinter.TclError:
        return (None, None)
    r, g, b = (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255
    return ((r, g, b), "#%02x%02x%02x" % (r, g, b))


class Chooser:
    def __init__(self, master=None, **options):
        self.options = options

    def show(self, color=None, **options):
        return askcolor(color, **dict(self.options, **options))
