"""tkinter.font for Andopy: named and unnamed fonts, measured by Android."""

import itertools

import tkinter
from tkinter import _font_options, _font_wire, _named_fonts

__all__ = ["NORMAL", "ROMAN", "BOLD", "ITALIC", "nametofont", "Font", "families", "names"]

NORMAL = "normal"
ROMAN = "roman"
BOLD = "bold"
ITALIC = "italic"

_counter = itertools.count(1)


def nametofont(name, root=None):
    return Font(name=name, exists=True, root=root)


class Font:
    """A font. Named fonts (such as TkDefaultFont) change every widget using them when configured."""

    def __init__(self, root=None, font=None, name=None, exists=False, **options):
        if name is None:
            name = "font%d" % next(_counter)
        self.name = str(name)
        if exists:
            if self.name not in _named_fonts:
                raise tkinter.TclError(f'named font "{name}" doesn\'t exist')
        else:
            opts = _font_options(font) if font is not None else dict(_named_fonts["TkDefaultFont"])
            opts.update({k: v for k, v in options.items() if v is not None})
            _named_fonts[self.name] = opts
        self.delete_font = not exists

    def __str__(self):
        return self.name

    def __repr__(self):
        return f"<{type(self).__module__}.{type(self).__qualname__} object {self.name!r}>"

    def __eq__(self, other):
        return isinstance(other, Font) and self.name == other.name

    def __hash__(self):
        return hash(self.name)

    def __getitem__(self, key):
        return self.cget(key)

    def __setitem__(self, key, value):
        self.configure(**{key: value})

    def copy(self):
        return Font(**self.actual())

    def actual(self, option=None, displayof=None):
        opts = dict(_named_fonts.get(self.name, _named_fonts["TkDefaultFont"]))
        opts["size"] = int(opts.get("size", 11))
        if option:
            return opts.get(option)
        return opts

    def cget(self, option):
        return _named_fonts.get(self.name, {}).get(option)

    def config(self, **options):
        if not options:
            return self.actual()
        _named_fonts.setdefault(self.name, dict(_named_fonts["TkDefaultFont"])).update(options)
        app = tkinter._app_instance
        if app is not None:
            for w in list(app.fonts_users):
                if w._alive:
                    w._font_changed(self.name)

    configure = config

    def _wire(self):
        return _font_wire(self)

    def measure(self, text, displayof=None):
        app = tkinter._app()
        a = app.request({"q": "textsize", "text": str(text), "font": _font_wire(self)})
        return int(round(a.get("w", 0)))

    def metrics(self, *options, **kw):
        app = tkinter._app()
        a = app.request({"q": "textsize", "text": "Xg", "font": _font_wire(self)})
        m = {"ascent": int(round(a.get("ascent", 0))), "descent": int(round(a.get("descent", 0))),
             "linespace": int(round(a.get("linespace", 0))),
             "fixed": 1 if _font_wire(self)["f"] == "monospace" else 0}
        if options:
            return m.get(options[0].lstrip("-"))
        return m

    def __del__(self):
        pass


def families(root=None, displayof=None):
    return ("sans-serif", "serif", "monospace", "casual", "cursive", "sans-serif-condensed",
            "Helvetica", "Arial", "Times", "Courier")


def names(root=None):
    return tuple(_named_fonts)
