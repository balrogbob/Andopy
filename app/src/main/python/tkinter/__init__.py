"""tkinter for Andopy.

A pure-Python tkinter that draws with Android widgets, so ordinary tkinter
programs (and turtle, which is built on tkinter) run in Andopy's window. It
follows tkinter's API: the same classes, methods, options and events. Most
programs need no changes; see the README for what isn't supported yet.

Sizes are in Tk's units (one unit is one Android "dp", about one desktop pixel),
so layouts keep their proportions on any screen. A touch acts as mouse button 1.
"""

import enum
import math
import os
import re
import sys
import time
import weakref

from tkinter.constants import *
from tkinter._colors import COLORS as _COLORS
from andopy_gui import _core

TkVersion = 8.6
TclVersion = 8.6
READABLE = 2
WRITABLE = 4
EXCEPTION = 8
wantobjects = 1

__all__ = [name for name in dir(sys.modules["tkinter.constants"]) if not name.startswith("_")]
__all__ += [
    "TclError", "NoDefaultRoot", "Variable", "StringVar", "IntVar", "DoubleVar", "BooleanVar",
    "mainloop", "getint", "getdouble", "getboolean", "Misc", "CallWrapper", "XView", "YView",
    "Wm", "Tk", "Tcl", "Pack", "Place", "Grid", "BaseWidget", "Widget", "Toplevel", "Button",
    "Canvas", "Checkbutton", "Entry", "Frame", "Label", "Listbox", "Menu", "Menubutton",
    "Message", "Radiobutton", "Scale", "Scrollbar", "Text", "OptionMenu", "Image",
    "PhotoImage", "BitmapImage", "image_names", "image_types", "Spinbox", "LabelFrame",
    "PanedWindow", "EventType", "Event", "TkVersion", "TclVersion",
]


class TclError(Exception):
    pass


_default_root = None
_support_default_root = True


def NoDefaultRoot():
    global _support_default_root, _default_root
    _support_default_root = False
    _default_root = None


def _get_default_root(what=None):
    if not _support_default_root:
        raise RuntimeError("No master specified and tkinter is configured to not support default root")
    if _default_root is None:
        if what:
            raise RuntimeError(f"Too early to {what}: no default root window")
        return Tk()
    return _default_root


# --------------------------------------------------------------------------- values


def getint(s):
    return int(s)


def getdouble(s):
    return float(s)


def getboolean(s):
    if isinstance(s, str):
        v = s.strip().lower()
        if v in ("1", "true", "yes", "on"):
            return True
        if v in ("0", "false", "no", "off"):
            return False
        raise ValueError(f'expected boolean value but got "{s}"')
    return bool(s)


_UNIT_SCALE = {"c": 96 / 2.54, "m": 96 / 25.4, "i": 96.0, "p": 96 / 72}


def _units(value):
    """A Tk distance ("2c", "10", 5) in Tk units (pixels)."""
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if s and s[-1] in _UNIT_SCALE:
        return float(s[:-1]) * _UNIT_SCALE[s[-1]]
    return float(s)


def _pad_pair(value):
    if value is None or value == "":
        return [0.0, 0.0]
    if isinstance(value, (tuple, list)):
        if len(value) == 1:
            return [_units(value[0])] * 2
        return [_units(value[0]), _units(value[1])]
    if isinstance(value, str) and " " in value.strip():
        a, b = value.split()[:2]
        return [_units(a), _units(b)]
    v = _units(value)
    return [v, v]


_SYSTEM_COLORS = {
    "systembuttonface": 0xF0F0F0, "systembuttontext": 0x000000, "systemwindow": 0xFFFFFF,
    "systemwindowtext": 0x000000, "systemhighlight": 0x0078D7, "systemhighlighttext": 0xFFFFFF,
    "systemwindowframe": 0x646464, "systemdisabledtext": 0x6D6D6D, "systemmenu": 0xF0F0F0,
    "systemmenutext": 0x000000, "systembuttonhighlight": 0xFFFFFF, "systembuttonshadow": 0xA0A0A0,
    "system3dlight": 0xE3E3E3, "systemactivecaption": 0x99B4D1, "systembackground": 0xFFFFFF,
}


def _rgb(color):
    """A Tk color as 0xRRGGBB, or TclError."""
    if isinstance(color, (tuple, list)) and len(color) == 3:
        r, g, b = (int(c) for c in color)
        return (r << 16) | (g << 8) | b
    s = str(color).strip()
    if s.startswith("#"):
        h = s[1:]
        try:
            if len(h) == 3:
                return int(h[0] * 2 + h[1] * 2 + h[2] * 2, 16)
            if len(h) == 6:
                return int(h, 16)
            if len(h) == 9:
                return (int(h[0:2], 16) << 16) | (int(h[3:5], 16) << 8) | int(h[6:8], 16)
            if len(h) == 12:
                return (int(h[0:2], 16) << 16) | (int(h[4:6], 16) << 8) | int(h[8:10], 16)
        except ValueError:
            pass
        raise TclError(f'invalid color name "{color}"')
    key = s.lower().replace(" ", "")
    if key in _COLORS:
        return _COLORS[key]
    if key in _SYSTEM_COLORS:
        return _SYSTEM_COLORS[key]
    raise TclError(f'unknown color name "{color}"')


def _argb(color):
    """A color as 0xAARRGGBB. Andopy also takes "#RRGGBBAA" and (r, g, b, a) for see-through colors."""
    if isinstance(color, (tuple, list)) and len(color) == 4:
        r, g, b, a = (max(0, min(255, int(c))) for c in color)
        return (a << 24) | (r << 16) | (g << 8) | b
    if isinstance(color, str):
        s = color.strip()
        if s.startswith("#") and len(s) == 9:
            try:
                v = int(s[1:], 16)
            except ValueError:
                raise TclError(f'invalid color name "{color}"') from None
            return ((v & 0xFF) << 24) | (v >> 8)
        if s.lower() == "transparent":
            return 0
    return 0xFF000000 | _rgb(color)


def _color(value):
    """A color for the wire: ARGB number, or None for "" (no color)."""
    if value is None or value == "":
        return None
    return _argb(value)


# Tk's stipple patterns, drawn as see-through fills instead.
_STIPPLE_ALPHA = {"gray75": 0.75, "gray50": 0.5, "gray25": 0.25, "gray12": 0.125}


# --------------------------------------------------------------------------- fonts

# Named fonts, as tkinter.font knows them: name -> options.
_named_fonts = {
    "TkDefaultFont": {"family": "sans-serif", "size": 11, "weight": "normal", "slant": "roman", "underline": 0, "overstrike": 0},
    "TkTextFont": {"family": "sans-serif", "size": 11, "weight": "normal", "slant": "roman", "underline": 0, "overstrike": 0},
    "TkFixedFont": {"family": "monospace", "size": 11, "weight": "normal", "slant": "roman", "underline": 0, "overstrike": 0},
    "TkMenuFont": {"family": "sans-serif", "size": 11, "weight": "normal", "slant": "roman", "underline": 0, "overstrike": 0},
    "TkHeadingFont": {"family": "sans-serif", "size": 11, "weight": "bold", "slant": "roman", "underline": 0, "overstrike": 0},
    "TkCaptionFont": {"family": "sans-serif", "size": 12, "weight": "bold", "slant": "roman", "underline": 0, "overstrike": 0},
    "TkSmallCaptionFont": {"family": "sans-serif", "size": 9, "weight": "normal", "slant": "roman", "underline": 0, "overstrike": 0},
    "TkIconFont": {"family": "sans-serif", "size": 11, "weight": "normal", "slant": "roman", "underline": 0, "overstrike": 0},
    "TkTooltipFont": {"family": "sans-serif", "size": 9, "weight": "normal", "slant": "roman", "underline": 0, "overstrike": 0},
}

_MONO = ("courier", "consolas", "monaco", "menlo", "fixed", "terminal", "lucida console", "monospace",
         "dejavu sans mono", "ubuntu mono", "source code pro", "fira code", "fira mono", "andale mono",
         "liberation mono", "courier new", "inconsolata", "roboto mono", "jetbrains mono", "tkfixedfont")
_SERIF = ("times", "times new roman", "georgia", "serif", "garamond", "palatino", "book antiqua",
          "cambria", "century", "liberation serif", "dejavu serif", "baskerville", "bookman")


def _family_class(family):
    f = str(family).lower().strip()
    if f in _MONO or "mono" in f or "courier" in f:
        return "monospace"
    if f in _SERIF or ("serif" in f and "sans" not in f) or f.startswith("times"):
        return "serif"
    if "comic" in f:
        return "casual"
    if "script" in f or "cursive" in f or "brush" in f:
        return "cursive"
    if f in ("sans-serif-condensed", "sans-serif-light", "sans-serif-medium", "sans-serif-black",
             "sans-serif-thin", "serif-monospace", "casual", "cursive", "sans-serif-smallcaps"):
        return f
    return "sans-serif"


def _tcl_split(s):
    """Splits a Tcl list such as '{Times New Roman} 12 bold'."""
    out = []
    i = 0
    s = str(s)
    while i < len(s):
        if s[i].isspace():
            i += 1
            continue
        if s[i] == "{":
            depth = 1
            j = i + 1
            while j < len(s) and depth:
                if s[j] == "{":
                    depth += 1
                elif s[j] == "}":
                    depth -= 1
                j += 1
            out.append(s[i + 1:j - 1])
            i = j
        elif s[i] == '"':
            j = s.find('"', i + 1)
            j = len(s) if j < 0 else j
            out.append(s[i + 1:j])
            i = j + 1
        else:
            j = i
            while j < len(s) and not s[j].isspace():
                j += 1
            out.append(s[i:j])
            i = j
    return out


def _font_options(spec):
    """Font options (family, size, weight, slant, underline, overstrike) for any Tk font description."""
    if spec is None or spec == "":
        return dict(_named_fonts["TkDefaultFont"])
    if hasattr(spec, "actual") and hasattr(spec, "name"):
        return dict(spec.actual())
    if isinstance(spec, str):
        if spec in _named_fonts:
            return dict(_named_fonts[spec])
        parts = _tcl_split(spec)
    else:
        parts = list(spec)
    opts = dict(_named_fonts["TkDefaultFont"])
    if not parts:
        return opts
    # Option-value form: ("-family", "Arial", "-size", 12)
    if isinstance(parts[0], str) and parts[0].startswith("-") and len(parts) % 2 == 0:
        for k, v in zip(parts[0::2], parts[1::2]):
            opts[k[1:]] = v
        return opts
    opts["family"] = str(parts[0])
    if len(parts) > 1:
        try:
            opts["size"] = int(float(parts[1]))
        except (TypeError, ValueError):
            parts = [parts[0], opts["size"]] + list(parts[1:])
    for style in parts[2:]:
        for word in str(style).split():
            w = word.lower()
            if w in ("bold", "normal"):
                opts["weight"] = w
            elif w in ("italic", "roman"):
                opts["slant"] = w
            elif w == "underline":
                opts["underline"] = 1
            elif w == "overstrike":
                opts["overstrike"] = 1
    return opts


def _font_size_units(size):
    size = int(float(size or 0))
    if size == 0:
        size = 11
    # Positive sizes are points, negative ones pixels (Tk's convention).
    return size * 96 / 72 if size > 0 else float(-size)


def _font_wire(spec):
    o = _font_options(spec)
    return {
        "f": _family_class(o.get("family", "")),
        "s": round(_font_size_units(o.get("size", 11)), 2),
        "b": str(o.get("weight", "normal")) == "bold",
        "i": str(o.get("slant", "roman")) == "italic",
        "u": bool(int(o.get("underline", 0) or 0)),
        "o": bool(int(o.get("overstrike", 0) or 0)),
    }


def _font_name(spec):
    """The named font a widget uses, if any (so it can follow font.configure())."""
    if isinstance(spec, str) and spec in _named_fonts:
        return spec
    if hasattr(spec, "name") and getattr(spec, "name", None) in _named_fonts:
        return spec.name
    return None


# --------------------------------------------------------------------------- keys

_KEYSYMS = {
    " ": "space", "!": "exclam", '"': "quotedbl", "#": "numbersign", "$": "dollar", "%": "percent",
    "&": "ampersand", "'": "apostrophe", "(": "parenleft", ")": "parenright", "*": "asterisk",
    "+": "plus", ",": "comma", "-": "minus", ".": "period", "/": "slash", ":": "colon",
    ";": "semicolon", "<": "less", "=": "equal", ">": "greater", "?": "question", "@": "at",
    "[": "bracketleft", "\\": "backslash", "]": "bracketright", "^": "asciicircum",
    "_": "underscore", "`": "grave", "{": "braceleft", "|": "bar", "}": "braceright",
    "~": "asciitilde", "\r": "Return", "\n": "Return", "\t": "Tab", "\b": "BackSpace",
    "\x1b": "Escape", "\x7f": "Delete",
}
_KEYSYM_CHARS = {v: k for k, v in _KEYSYMS.items() if v not in ("Return",)}
_KEYSYM_CHARS["Return"] = "\r"
_KEYCODES = {"Return": 13, "BackSpace": 8, "Tab": 9, "Escape": 27, "Delete": 46, "space": 32,
             "Left": 37, "Up": 38, "Right": 39, "Down": 40, "Prior": 33, "Next": 34, "Home": 36,
             "End": 35, "Insert": 45, "Shift_L": 16, "Shift_R": 16, "Control_L": 17, "Control_R": 17,
             "Alt_L": 18, "Alt_R": 18}


def _char_keysym(ch):
    if not ch:
        return "??"
    return _KEYSYMS.get(ch, ch)


class EventType(str, enum.Enum):
    KeyPress = "2"
    Key = KeyPress
    KeyRelease = "3"
    ButtonPress = "4"
    Button = ButtonPress
    ButtonRelease = "5"
    Motion = "6"
    Enter = "7"
    Leave = "8"
    FocusIn = "9"
    FocusOut = "10"
    Keymap = "11"
    Expose = "12"
    GraphicsExpose = "13"
    NoExpose = "14"
    Visibility = "15"
    Create = "16"
    Destroy = "17"
    Unmap = "18"
    Map = "19"
    MapRequest = "20"
    Reparent = "21"
    Configure = "22"
    ConfigureRequest = "23"
    Gravity = "24"
    ResizeRequest = "25"
    Circulate = "26"
    CirculateRequest = "27"
    Property = "28"
    SelectionClear = "29"
    SelectionRequest = "30"
    Selection = "31"
    Colormap = "32"
    ClientMessage = "33"
    Mapping = "34"
    VirtualEvent = "35"
    Activate = "36"
    Deactivate = "37"
    MouseWheel = "38"

    __str__ = str.__str__


class Event:
    """Like tkinter.Event: what happened, where and to which widget."""

    def __init__(self, **kw):
        self.serial = 0
        self.num = "??"
        self.focus = False
        self.height = "??"
        self.width = "??"
        self.keycode = "??"
        self.state = 0
        self.time = int(time.monotonic() * 1000) & 0x7FFFFFFF
        self.x = self.y = self.x_root = self.y_root = 0
        self.char = ""
        self.send_event = False
        self.keysym = "??"
        self.keysym_num = "??"
        self.type = EventType.VirtualEvent
        self.widget = None
        self.delta = 0
        self.pointer = 0  # which finger, for touches (Andopy addition; 0 = the first finger down)
        self.__dict__.update(kw)

    def __repr__(self):
        attrs = {k: v for k, v in self.__dict__.items() if v != "??"}
        return "<%s event %s>" % (getattr(self.type, "name", self.type), " ".join(f"{k}={v!r}" for k, v in attrs.items() if k not in ("type",)))


_EVENT_TYPES = {
    "Button": "ButtonPress", "ButtonPress": "ButtonPress", "ButtonRelease": "ButtonRelease",
    "Key": "KeyPress", "KeyPress": "KeyPress", "KeyRelease": "KeyRelease", "Motion": "Motion",
    "Configure": "Configure", "Enter": "Enter", "Leave": "Leave", "FocusIn": "FocusIn",
    "FocusOut": "FocusOut", "Destroy": "Destroy", "MouseWheel": "MouseWheel", "Map": "Map",
    "Unmap": "Unmap", "Expose": "Expose", "Visibility": "Visibility", "Activate": "Activate",
    "Deactivate": "Deactivate", "Property": "Property", "Colormap": "Colormap",
    "Gravity": "Gravity", "Reparent": "Reparent", "Circulate": "Circulate", "Create": "Create",
}
_MODIFIERS = {
    "Shift": 1, "Lock": 2, "Control": 4, "Alt": 8, "Mod1": 8, "Meta": 8, "Option": 8,
    "Command": 8, "Mod2": 16, "Mod3": 32, "Mod4": 64, "Mod5": 128,
    "B1": 256, "Button1": 256, "B2": 512, "Button2": 512, "B3": 1024, "Button3": 1024,
    "B4": 2048, "Button4": 2048, "B5": 4096, "Button5": 4096, "Any": 0,
}
_BUTTON_MASK = 256 | 512 | 1024 | 2048 | 4096
_BUTTON_STATE = {1: 256, 2: 512, 3: 1024}


def _parse_sequence(seq):
    """A binding sequence as (type, detail, modifier mask, click count)."""
    seq = str(seq).strip()
    if seq.startswith("<<") and seq.endswith(">>"):
        return ("virtual", seq, 0, 1)
    if not seq.startswith("<"):
        # A plain character such as "a" means <KeyPress-a>.
        return ("KeyPress", _char_keysym(seq[:1]), 0, 1)
    body = seq[1:-1]
    if body.endswith("--"):
        parts = body[:-2].split("-") + ["minus"]
    else:
        parts = body.split("-")
    mods = 0
    count = 1
    etype = None
    detail = None
    for part in parts:
        if not part:
            continue
        if etype is None and part in ("Double", "Triple", "Quadruple"):
            count = {"Double": 2, "Triple": 3, "Quadruple": 4}[part]
        elif etype is None and part in _MODIFIERS:
            mods |= _MODIFIERS[part]
        elif etype is None and part in _EVENT_TYPES:
            etype = _EVENT_TYPES[part]
        elif etype is None and part.isdigit() and len(part) == 1:
            etype, detail = "ButtonPress", int(part)
        elif etype in ("ButtonPress", "ButtonRelease") and part.isdigit():
            detail = int(part)
        elif etype is None:
            etype, detail = "KeyPress", part
        else:
            detail = part
    if etype is None:
        raise TclError(f'bad event type or keysym "{seq}"')
    return (etype, detail, mods, count)


def _bits(n):
    return bin(n).count("1")


# --------------------------------------------------------------------------- the application


class _App:
    """Per-process GUI state: widgets by id, bindings, focus, timers."""

    def __init__(self):
        try:
            self.conn = _core.connection()
        except _core.GuiUnavailable as e:
            raise TclError(str(e)) from None
        self.conn.dispatch = self.dispatch
        self.conn.report = self.report
        self.widgets = {}
        self.bindings = {}          # tag -> {sequence key: [(funcid, func)]}
        self.focus = None
        self.touch_targets = {}  # pointer number -> widget it went down on (each finger is a "mouse")
        self.last_click = {}  # pointer number -> (time, x, y, widget, click count)
        self.touch_enabled = False
        self.pointer_lock = None    # the widget that asked for the mouse to be locked (GLView.pointer_lock)
        self.pads = {}              # gamepads, by Android's device id: {"name", "axes", "buttons"} (andopy_gui.gamepad)
        self.mouse_buttons = set()  # mouse buttons down (Andopy: a mouse's buttons 2 and 3, and 1 while locked)
        self.quit_requested = False
        self.afters = {}            # "after#n" -> timer id
        self.screen = None
        self.fonts_users = weakref.WeakSet()
        self.ttk_widgets = weakref.WeakSet()
        self.serial = 0

    def send(self, cmd):
        self.conn.send(cmd)

    def request(self, q):
        answer = self.conn.request(q)
        if isinstance(answer, dict) and answer.get("error"):
            raise TclError(answer["error"])
        return answer

    def report(self, exc, val, tb):
        root = _default_root
        if root is not None:
            root.report_callback_exception(exc, val, tb)
        else:
            Tk.report_callback_exception(None, exc, val, tb)

    def call(self, func, *args):
        return self.conn.run_callback(func, *args)

    # -- bindings

    def bind(self, tag, sequence, func, add):
        key = _parse_sequence(sequence)
        table = self.bindings.setdefault(tag, {})
        funcid = f"{id(func)}{getattr(func, '__name__', 'lambda')}"
        if add and str(add).startswith("+"):
            table.setdefault(key, []).append((funcid, func))
        else:
            table[key] = [(funcid, func)]
        if key[0] in ("ButtonPress", "ButtonRelease", "Motion") and not self.touch_enabled:
            self.touch_enabled = True
            self.send({"op": "touch", "on": True})
        if key[0] == "Configure":
            widget = self._widget_for_tag(tag)
            if widget is not None:
                widget._track()
        return funcid

    def unbind(self, tag, sequence, funcid=None):
        table = self.bindings.get(tag)
        if not table:
            return
        key = _parse_sequence(sequence)
        if funcid is None:
            table.pop(key, None)
        else:
            table[key] = [b for b in table.get(key, []) if b[0] != funcid]

    def bound(self, tag, sequence=None):
        table = self.bindings.get(tag, {})
        if sequence is None:
            return tuple(self._sequence_text(k) for k in table)
        key = _parse_sequence(sequence)
        return table[key][0][1] if table.get(key) else ""

    @staticmethod
    def _sequence_text(key):
        etype, detail, mods, count = key
        if etype == "virtual":
            return detail
        names = [n for n, m in (("Control", 4), ("Shift", 1), ("Alt", 8), ("B1", 256)) if mods & m]
        if count == 2:
            names.append("Double")
        names.append(etype)
        if detail is not None:
            names.append(str(detail))
        return "<" + "-".join(names) + ">"

    def _widget_for_tag(self, tag):
        for w in list(self.widgets.values()):
            if w._w == tag:
                return w
        return None

    def fire(self, widget, etype, detail, event, state=0, count=1):
        """Runs the bindings for an event on ``widget``, following its bind tags."""
        if widget is None:
            return
        event.widget = widget
        for tag in widget.bindtags():
            table = self.bindings.get(tag)
            if not table:
                continue
            best = None
            best_rank = None
            for key, funcs in table.items():
                ktype, kdetail, kmods, kcount = key
                if ktype != etype or not funcs:
                    continue
                if kdetail is not None and kdetail != detail:
                    continue
                if kmods & ~state & ~_BUTTON_MASK:
                    continue
                if kmods & _BUTTON_MASK and not (state & kmods & _BUTTON_MASK):
                    continue
                if kcount > count:
                    continue
                rank = (kcount, kdetail is not None, _bits(kmods))
                if best_rank is None or rank > best_rank:
                    best, best_rank = funcs, rank
            if best is None:
                continue
            stop = False
            for _, func in list(best):
                if self.call(func, event) == "break":
                    stop = True
            if stop or not widget._alive:
                break

    def fire_virtual(self, widget, name, **fields):
        event = Event(type=EventType.VirtualEvent, **fields)
        self.fire(widget, "virtual", name, event)

    # -- events from Android

    def dispatch(self, ev):
        kind = ev.get("t")
        w = self.widgets.get(ev.get("id"))
        if kind == "touch":
            self._touch(w, ev)
        elif kind == "mouse":
            self._mouse(w, ev)
        elif kind == "key":
            self._key(w, ev)
        elif kind == "pad":
            self._gamepad(w, ev)
        elif w is None:
            return
        elif kind == "conf":
            w._geom_cache = (int(ev.get("w", 1)), int(ev.get("h", 1)))
            w._on_configure()
            event = Event(type=EventType.Configure, width=w._geom_cache[0], height=w._geom_cache[1],
                          x=0, y=0)
            self.fire(w, "Configure", None, event)
        elif kind == "focus":
            if ev.get("v"):
                self.set_focus(w)
            elif self.focus is w:
                self.fire(w, "FocusOut", None, Event(type=EventType.FocusOut))
        elif kind == "close":
            w._wm_delete()
        else:
            handler = getattr(w, "_on_" + kind, None)
            if handler is not None:
                handler(ev.get("v"))

    def set_focus(self, w):
        old = self.focus
        if old is w:
            return
        self.focus = w
        if old is not None and old._alive:
            self.fire(old, "FocusOut", None, Event(type=EventType.FocusOut))
        if w is not None:
            self.fire(w, "FocusIn", None, Event(type=EventType.FocusIn))

    def _touch(self, w, ev):
        # Each finger is reported as its own mouse button 1, grabbed by the widget it went down on.
        # event.pointer tells fingers apart: 0 for the first finger down, then 1, 2... (an Andopy addition).
        action = ev.get("a")
        pointer = int(ev.get("p", 0))
        x = int(round(ev.get("x", 0)))
        y = int(round(ev.get("y", 0)))
        common = dict(x=x, y=y, x_root=int(round(ev.get("rx", 0))), y_root=int(round(ev.get("ry", 0))),
                      pointer=pointer, fx=float(ev.get("x", 0)), fy=float(ev.get("y", 0)),
                      ms=ev.get("ms"), cancelled=action == "cancel")
        if action == "down":
            self.touch_targets[pointer] = w
            if w is None:
                return
            now = time.monotonic()
            t0, x0, y0, w0, n = self.last_click.get(pointer, (0.0, 0, 0, None, 0))
            count = n + 1 if (w0 is w and now - t0 < 0.4 and abs(x - x0) < 12 and abs(y - y0) < 12) else 1
            self.last_click[pointer] = (now, x, y, w, count)
            event = Event(type=EventType.ButtonPress, num=1, state=0, **common)
            if isinstance(w, Canvas):
                w._item_event("ButtonPress", event, 0, count)
            self.fire(w, "ButtonPress", 1, event, 0, count)
        else:
            w = self.touch_targets.get(pointer)
            if action != "move":
                self.touch_targets.pop(pointer, None)
            if w is None or not w._alive:
                return
            if action == "move":
                event = Event(type=EventType.Motion, state=256, **common)
                if isinstance(w, Canvas):
                    w._item_event("Motion", event, 256, 1)
                self.fire(w, "Motion", None, event, 256)
            else:
                event = Event(type=EventType.ButtonRelease, num=1, state=256, **common)
                if isinstance(w, Canvas):
                    w._item_event("ButtonRelease", event, 256, 1)
                self.fire(w, "ButtonRelease", 1, event, 256)

    def _mouse(self, w, ev):
        # A mouse (ChromeOS, a mouse on a tablet): hovering is <Motion>, the wheel <MouseWheel>, buttons 2 and 3
        # <Button-2>/<Button-3> (button 1 stays a finger, see _touch). While a GLView holds the mouse locked
        # (pointer capture) every event goes to it, button 1 included, and motion carries dx and dy.
        action = ev.get("a")
        lock = self.pointer_lock if self.pointer_lock is not None and self.pointer_lock._alive else None
        if action == "lock":
            locked = bool(ev.get("v"))
            if lock is not None:
                lock._pointer_locked = locked
            if not locked:
                self.pointer_lock = None
                self.mouse_buttons.clear()
            return
        if ev.get("locked") or (lock is not None and getattr(lock, "_pointer_locked", False)):
            w = lock if lock is not None else w
        if w is None or not w._alive:
            return
        fx, fy = float(ev.get("x", 0)), float(ev.get("y", 0))
        common = dict(x=int(round(fx)), y=int(round(fy)), x_root=int(round(ev.get("rx", fx))),
                      y_root=int(round(ev.get("ry", fy))), fx=fx, fy=fy, pointer=0)
        state = sum(_BUTTON_STATE.get(b, 0) for b in self.mouse_buttons)
        if action == "motion":
            event = Event(type=EventType.Motion, state=state, dx=float(ev.get("dx", 0.0)),
                          dy=float(ev.get("dy", 0.0)), **common)
            self.fire(w, "Motion", None, event, state)
        elif action in ("press", "release"):
            b = int(ev.get("b", 1))
            if action == "press":
                self.mouse_buttons.add(b)
                event = Event(type=EventType.ButtonPress, num=b, **dict(common, state=state))
                self.fire(w, "ButtonPress", b, event, state)
            else:
                self.mouse_buttons.discard(b)
                event = Event(type=EventType.ButtonRelease, num=b, **dict(common, state=state))
                self.fire(w, "ButtonRelease", b, event, state)
        elif action == "wheel":
            event = Event(type=EventType.MouseWheel, delta=int(round(float(ev.get("d", 0.0)) * 120)),
                          state=state, **common)
            self.fire(w, "MouseWheel", None, event, state)

    def _gamepad(self, w, ev):
        # A gamepad: its buttons ("down", "up"), its sticks and triggers ("axes": all six), "gone" once unplugged.
        # GL views read self.pads each frame; other windows get the d-pad and A and B as keys.
        dev, action = ev.get("dev", 0), ev.get("a")
        if action == "gone":
            self.pads.pop(dev, None)
            return
        p = self.pads.setdefault(dev, {"name": "", "axes": {}, "buttons": set()})
        p["name"] = ev.get("name") or p["name"]
        if action == "axes":
            p["axes"] = {k: float(ev.get(k, 0.0)) for k in ("lx", "ly", "rx", "ry", "lt", "rt")}
            hat = {"left": ev.get("hx", 0) < -0.5, "right": ev.get("hx", 0) > 0.5, "up": ev.get("hy", 0) < -0.5,
                   "down": ev.get("hy", 0) > 0.5}
            was, p["hat"] = p.get("hat", {}), hat
            moved = [(b, on) for b, on in hat.items() if on != was.get(b, False)]
        else:
            moved = [(ev.get("b"), action == "down")]
        gl_view = any(getattr(x, "_kind", "") == "glview" for x in self.widgets.values())
        for b, on in moved:
            (p["buttons"].add if on else p["buttons"].discard)(b)
            sym = {"left": "Left", "right": "Right", "up": "Up", "down": "Down", "a": "Return", "b": "Escape"}.get(b)
            if sym and not gl_view:
                self._key(w, {"a": "down" if on else "up", "sym": sym})

    def _key(self, w, ev):
        target = self.focus if (self.focus is not None and self.focus._alive) else None
        if target is None:
            target = w if w is not None else _default_root
        if target is None:
            return
        ch = ev.get("ch") or ""
        keysym = ev.get("sym") or _char_keysym(ch)
        if ch == "\n":
            ch = "\r"
        if not ch:
            ch = _KEYSYM_CHARS.get(keysym, "")
        state = int(ev.get("state", 0))
        etype = "KeyPress" if ev.get("a") == "down" else "KeyRelease"
        keycode = _KEYCODES.get(keysym, ord(ch.upper()) if len(ch) == 1 else 0)
        event = Event(type=EventType.KeyPress if etype == "KeyPress" else EventType.KeyRelease,
                      keysym=keysym, char=ch, keycode=keycode,
                      keysym_num=ord(ch) if len(ch) == 1 else keycode, state=state)
        self.fire(target, etype, keysym, event, state)

    def typed(self, w, old, new):
        """Turns a text change typed into an entry into the key events Tk would have sent."""
        if len(new) == len(old) + 1 and new.startswith(old[:0]):
            i = next((k for k in range(len(old)) if old[k] != new[k]), len(old))
            ch = new[i]
            keysym = _char_keysym(ch)
        elif len(new) < len(old):
            ch, keysym = "\b", "BackSpace"
        else:
            ch, keysym = "", "??"
        for etype, et in (("KeyPress", EventType.KeyPress), ("KeyRelease", EventType.KeyRelease)):
            event = Event(type=et, keysym=keysym, char=ch,
                          keycode=_KEYCODES.get(keysym, ord(ch.upper()) if len(ch) == 1 else 0),
                          keysym_num=ord(ch) if len(ch) == 1 else 0, state=0)
            self.fire(w, etype, keysym, event, 0)

    # -- loop

    def alive_windows(self):
        return [w for w in self.widgets.values() if isinstance(w, (Tk, Toplevel))]

    def mainloop(self):
        self.quit_requested = False
        while not self.quit_requested and self.alive_windows():
            self.conn.process(0.25)
        self.quit_requested = False

    def update(self):
        self.conn.flush()
        self.request({"q": "sync"})
        self.conn.process_pending()

    def screen_size(self):
        if self.screen is None:
            a = self.request({"q": "screen"})
            self.screen = (int(a.get("w", 400)), int(a.get("h", 700)))
        return self.screen


_app_instance = None


def _app():
    global _app_instance
    if _app_instance is None:
        _app_instance = _App()
    return _app_instance


# --------------------------------------------------------------------------- variables

_varnum = 0
_variables = weakref.WeakValueDictionary()


class Variable:
    """A value widgets can share (StringVar, IntVar, DoubleVar, BooleanVar)."""

    _default = ""

    def __init__(self, master=None, value=None, name=None):
        global _varnum
        if name is not None and not isinstance(name, str):
            raise TypeError("name must be a string")
        if name is None:
            name = "PY_VAR" + repr(_varnum)
            _varnum += 1
        self._name = name
        self._root = master
        self._value = self._default
        self._traces = []           # (mode tuple, callback, cbname)
        self._widgets = weakref.WeakSet()
        self._writes = 0
        existing = _variables.get(name)
        if existing is not None and value is None:
            self._value = existing._value
        _variables[name] = self
        if value is not None:
            self.set(value)

    def __str__(self):
        return self._name

    def __repr__(self):
        return f"<{type(self).__name__} object {self._name!r}>"

    def __eq__(self, other):
        if not isinstance(other, Variable):
            return NotImplemented
        return self._name == other._name and type(self) is type(other)

    def __hash__(self):
        return hash(self._name)

    def set(self, value):
        self._value = self._convert_in(value)
        self._writes += 1
        for w in list(self._widgets):
            if w._alive:
                w._var_changed(self)
        self._notify("write")

    initialize = set

    def _convert_in(self, value):
        return value

    def _raw(self):
        return self._value

    def get(self):
        self._notify("read")
        return self._value

    def _notify(self, mode):
        for modes, callback, _ in list(self._traces):
            if mode in modes:
                callback(self._name, "", mode)

    def trace_add(self, mode, callback):
        if isinstance(mode, str):
            mode = (mode,)
        modes = tuple("write" if m == "w" else "read" if m == "r" else "unset" if m == "u" else m for m in mode)
        cbname = f"{id(callback)}{getattr(callback, '__name__', 'cb')}"
        self._traces.append((modes, callback, cbname))
        return cbname

    def trace_remove(self, mode, cbname):
        self._traces = [t for t in self._traces if t[2] != cbname]

    def trace_info(self):
        return [(t[0], t[2]) for t in self._traces]

    def trace_variable(self, mode, callback):
        return self.trace_add(tuple({"w": "write", "r": "read", "u": "unset"}.get(c, c) for c in mode), callback)

    trace = trace_variable

    def trace_vdelete(self, mode, cbname):
        self.trace_remove(mode, cbname)

    def trace_vinfo(self):
        return self.trace_info()


class StringVar(Variable):
    _default = ""

    def get(self):
        value = super().get()
        return value if isinstance(value, str) else str(value)


class IntVar(Variable):
    _default = 0

    def get(self):
        value = super().get()
        try:
            return int(value)
        except (TypeError, ValueError):
            try:
                return int(float(value))
            except (TypeError, ValueError):
                raise TclError(f'expected integer but got "{value}"') from None


class DoubleVar(Variable):
    _default = 0.0

    def get(self):
        value = super().get()
        try:
            return float(value)
        except (TypeError, ValueError):
            raise TclError(f'expected floating-point number but got "{value}"') from None


class BooleanVar(Variable):
    _default = False

    def _convert_in(self, value):
        return getboolean(value)

    def get(self):
        return getboolean(super().get())


def _var_text(var):
    value = var._raw()
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (tuple, list)):
        return " ".join("{%s}" % v if " " in str(v) else str(v) for v in value)
    return str(value)


def _set_var_quiet(var, value, skip_widget):
    """Sets a variable from a widget's own change, without echoing it back to that widget."""
    var._value = var._convert_in(value)
    var._writes += 1
    for w in list(var._widgets):
        if w is not skip_widget and w._alive:
            w._var_changed(var)
    var._notify("write")


def mainloop(n=0):
    _get_default_root("run the main loop").mainloop(n)


def image_names():
    return tuple(name for name, img in _images.items())


def image_types():
    return ("photo", "bitmap")


class CallWrapper:
    def __init__(self, func, subst, widget):
        self.func = func
        self.subst = subst
        self.widget = widget

    def __call__(self, *args):
        return self.func(*args)


# --------------------------------------------------------------------------- the Tcl interpreter stand-in


class _TclProxy:
    """What ``widget.tk`` is: a few of the Tcl interpreter's methods, as far as they make sense here."""

    def __init__(self, root):
        self._root = root

    def call(self, *args):
        if len(args) == 1 and isinstance(args[0], (tuple, list)):
            args = tuple(args[0])
        if args[:2] == ("tk", "scaling"):
            return 1.3333
        if args[:2] == ("wm", "attributes"):
            return ""
        if args and args[0] == "after" and len(args) > 1 and str(args[1]).isdigit():
            time.sleep(int(args[1]) / 1000)
            return ""
        if args and args[0] == "info" and len(args) > 1 and args[1] == "patchlevel":
            return "8.6.13"
        return ""

    def eval(self, script):
        if str(script).strip() == "info patchlevel":
            return "8.6.13"
        return ""

    def mainloop(self, n=0):
        _app().mainloop()

    def quit(self):
        _app().quit_requested = True

    def dooneevent(self, flags=0):
        return int(_app().conn.process(0))

    def getint(self, s):
        return int(s)

    def getdouble(self, s):
        return float(s)

    def getboolean(self, s):
        return getboolean(s)

    def splitlist(self, s):
        if isinstance(s, (tuple, list)):
            return tuple(s)
        return tuple(_tcl_split(s))

    split = splitlist

    def wantobjects(self):
        return 1

    def willdispatch(self):
        pass

    def globalsetvar(self, name, value):
        var = _variables.get(name)
        if var is not None:
            var.set(value)

    def globalgetvar(self, name):
        var = _variables.get(name)
        return var.get() if var is not None else ""

    setvar = globalsetvar
    getvar = globalgetvar

    def createcommand(self, name, func):
        pass

    def deletecommand(self, name):
        pass

    def interpaddr(self):
        return 0

    def exprstring(self, s):
        return str(eval(s, {}))


# --------------------------------------------------------------------------- Misc


_ALIASES = {"bg": "background", "fg": "foreground", "bd": "borderwidth", "vcmd": "validatecommand",
            "invcmd": "invalidcommand"}
_COLOR_OPTIONS = {"background", "foreground", "activebackground", "activeforeground",
                  "disabledforeground", "selectbackground", "selectforeground", "selectcolor",
                  "troughcolor", "highlightbackground", "highlightcolor", "insertbackground",
                  "readonlybackground", "disabledbackground"}
_PLAIN_OPTIONS = {"text", "relief", "anchor", "justify", "state", "compound", "show", "wrap",
                  "orient", "label", "selectmode", "mode", "labelanchor"}
_DISTANCE_OPTIONS = {"borderwidth", "padx", "pady", "wraplength", "highlightthickness", "length",
                     "sliderlength"}


def _norm(key):
    key = str(key)
    if key.startswith("-"):
        key = key[1:]
    key = key.rstrip("_")
    return _ALIASES.get(key, key)


class Misc:
    """Methods shared by all widgets and windows."""

    _w = "."
    _name = ""
    _kind = None
    _defaults = {}
    _size_in_chars = False
    _alive = True
    _geom_cache = None
    _class = "Widget"

    # -- options

    def configure(self, cnf=None, **kw):
        if cnf is None and not kw:
            keys = sorted(set(self._defaults) | set(self._opts))
            return {k: (k, k, k.capitalize(), self._defaults.get(k, ""), self.cget(k)) for k in keys}
        if isinstance(cnf, str) and not kw:
            k = _norm(cnf)
            return (k, k, k.capitalize(), self._defaults.get(k, ""), self.cget(k))
        opts = {}
        for source in (cnf or {}, kw):
            for k, v in source.items():
                if v is None:
                    continue
                opts[_norm(k)] = v
        if opts:
            self._apply(opts)

    config = configure

    def cget(self, key):
        key = _norm(key)
        if key in self._opts:
            return self._opts[key]
        if key in self._defaults:
            return self._defaults[key]
        return ""

    __getitem__ = cget

    def __setitem__(self, key, value):
        self.configure({key: value})

    def keys(self):
        return sorted(set(self._defaults) | set(self._opts))

    def _apply(self, opts):
        self._opts.update(opts)
        self._options_changed(opts)
        wire = self._wire(opts)
        if wire and self._id:
            self._app.send({"op": "cfg", "id": self._id, "o": wire})

    def _options_changed(self, opts):
        pass

    def _wire(self, opts):
        """Options as Android expects them: colors as numbers, fonts as dicts, sizes in units."""
        out = {}
        for k, v in opts.items():
            if k in _COLOR_OPTIONS:
                try:
                    out[k] = _color(v)
                except TclError:
                    raise
            elif k == "font":
                out[k] = _font_wire(v)
                if _font_name(v):
                    self._app.fonts_users.add(self)
            elif k in _DISTANCE_OPTIONS:
                out[k] = _units(v)
            elif k in ("width", "height"):
                out[k] = float(v) if self._size_in_chars else _units(v)
            elif k == "image":
                out[k] = _image_id(v)
            elif k in _PLAIN_OPTIONS:
                out[k] = str(v)
        return out

    def _font_changed(self, name):
        if _font_name(self._opts.get("font")) == name:
            self._app.send({"op": "cfg", "id": self._id, "o": {"font": _font_wire(self._opts["font"])}})

    def _var_changed(self, var):
        pass

    # -- naming and tree

    def __str__(self):
        return self._w

    def winfo_toplevel(self):
        w = self
        while w is not None and not isinstance(w, (Tk, Toplevel)):
            w = w.master
        return w

    def nametowidget(self, name):
        name = str(name)
        if name == ".":
            return self._root()
        w = self._root() if name.startswith(".") else self
        for part in name.lstrip(".").split("."):
            if not part:
                continue
            w = w.children[part]
        return w

    _nametowidget = nametowidget

    def _root(self):
        w = self
        while w.master is not None:
            w = w.master
        return w

    def winfo_children(self):
        return [c for c in self.children.values() if c._alive]

    def winfo_name(self):
        return self._name

    def winfo_parent(self):
        return str(self.master) if self.master is not None else ""

    def winfo_class(self):
        return self._class

    def winfo_exists(self):
        return 1 if self._alive else 0

    def winfo_id(self):
        return self._id

    def winfo_pathname(self, id, displayof=0):
        for w in self._app.widgets.values():
            if w._id == id:
                return w._w
        raise TclError(f"window id {id} not found")

    # -- geometry queries

    def _geometry(self):
        if not self._id:
            return {"w": 1, "h": 1, "x": 0, "y": 0, "rx": 0, "ry": 0, "reqw": 1, "reqh": 1}
        return self._app.request({"q": "geom", "id": self._id})

    def winfo_width(self):
        if self._geom_cache is not None:
            return self._geom_cache[0]
        return int(self._geometry().get("w", 1))

    def winfo_height(self):
        if self._geom_cache is not None:
            return self._geom_cache[1]
        return int(self._geometry().get("h", 1))

    def winfo_reqwidth(self):
        return int(self._geometry().get("reqw", self.winfo_width()))

    def winfo_reqheight(self):
        return int(self._geometry().get("reqh", self.winfo_height()))

    def winfo_x(self):
        return int(self._geometry().get("x", 0))

    def winfo_y(self):
        return int(self._geometry().get("y", 0))

    def winfo_rootx(self):
        return int(self._geometry().get("rx", 0))

    def winfo_rooty(self):
        return int(self._geometry().get("ry", 0))

    def winfo_geometry(self):
        g = self._geometry()
        return "%dx%d+%d+%d" % (g.get("w", 1), g.get("h", 1), g.get("x", 0), g.get("y", 0))

    def winfo_ismapped(self):
        return 1 if self._geometry().get("mapped") else 0

    def winfo_viewable(self):
        return self.winfo_ismapped()

    def winfo_screenwidth(self):
        return self._app.screen_size()[0]

    def winfo_screenheight(self):
        return self._app.screen_size()[1]

    def winfo_screenmmwidth(self):
        return int(self.winfo_screenwidth() * 25.4 / 96)

    def winfo_screenmmheight(self):
        return int(self.winfo_screenheight() * 25.4 / 96)

    def winfo_vrootwidth(self):
        return self.winfo_screenwidth()

    def winfo_vrootheight(self):
        return self.winfo_screenheight()

    def winfo_vrootx(self):
        return 0

    def winfo_vrooty(self):
        return 0

    def winfo_screendepth(self):
        return 24

    def winfo_depth(self):
        return 24

    def winfo_screen(self):
        return ":0"

    def winfo_server(self):
        return "Andopy"

    def winfo_visual(self):
        return "truecolor"

    def winfo_cells(self):
        return 256

    def winfo_pointerx(self):
        return 0

    def winfo_pointery(self):
        return 0

    def winfo_pointerxy(self):
        return (0, 0)

    def winfo_containing(self, rootX, rootY, displayof=0):
        return None

    def winfo_fpixels(self, number):
        return _units(number)

    def winfo_pixels(self, number):
        return int(round(_units(number)))

    def winfo_rgb(self, color):
        v = _rgb(color)
        r, g, b = (v >> 16) & 255, (v >> 8) & 255, v & 255
        return (r * 257, g * 257, b * 257)

    def winfo_atom(self, name, displayof=0):
        return 1

    def winfo_manager(self):
        return self._manager or ""

    # -- focus

    def focus_set(self):
        app = self._app
        app.set_focus(self)
        app.send({"op": "focus", "id": self._id})

    focus = focus_set

    def focus_force(self):
        self.focus_set()

    def focus_get(self):
        f = self._app.focus
        return f if f is not None and f._alive else None

    def focus_displayof(self):
        return self.focus_get()

    def focus_lastfor(self):
        return self.focus_get() or self.winfo_toplevel()

    def tk_focusNext(self):
        return None

    def tk_focusPrev(self):
        return None

    def tk_focusFollowsMouse(self):
        pass

    # -- grabs (all windows are already modal on a phone)

    def grab_set(self):
        pass

    def grab_set_global(self):
        pass

    def grab_release(self):
        pass

    def grab_current(self):
        return None

    def grab_status(self):
        return None

    # -- timers and the event loop

    def after(self, ms, func=None, *args):
        app = self._app
        if func is None:
            app.conn.flush()
            time.sleep(max(0, int(ms)) / 1000)
            return None
        if ms == "idle":
            ms = 0
        name = None

        def callit():
            app.afters.pop(name, None)
            func(*args)

        timer = app.conn.call_later(max(0, int(ms)) / 1000, callit)
        name = "after#%d" % timer
        app.afters[name] = timer
        return name

    def after_idle(self, func, *args):
        return self.after(0, func, *args)

    def after_cancel(self, id):
        if not id:
            raise ValueError("id must be a valid identifier returned from after or after_idle")
        timer = self._app.afters.pop(id, None)
        if timer is not None:
            self._app.conn.cancel(timer)

    def after_info(self, id=None):
        if id is None:
            return tuple(self._app.afters)
        return ("", "timer")

    def update(self):
        self._app.update()

    def update_idletasks(self):
        app = self._app
        app.conn.flush()
        app.request({"q": "sync"})

    def mainloop(self, n=0):
        self._app.mainloop()

    def quit(self):
        self._app.quit_requested = True

    def wait_window(self, window=None):
        window = window or self
        app = self._app
        while window._alive and app.alive_windows():
            app.conn.process(0.25)

    def wait_variable(self, name="PY_VAR"):
        var = name if isinstance(name, Variable) else _variables.get(str(name))
        if var is None:
            return
        start = var._writes
        app = self._app
        while var._writes == start and app.alive_windows():
            app.conn.process(0.25)

    waitvar = wait_variable

    def wait_visibility(self, window=None):
        self.update_idletasks()

    def event_generate(self, sequence, **kw):
        app = self._app
        key = _parse_sequence(sequence)
        etype, detail, mods, count = key
        if etype == "virtual":
            app.fire_virtual(self, detail, **kw)
            return
        kind = getattr(EventType, etype, EventType.VirtualEvent)
        fields = dict(kw)
        if etype in ("KeyPress", "KeyRelease"):
            fields.setdefault("keysym", detail or "??")
            fields.setdefault("char", _KEYSYM_CHARS.get(detail, detail if detail and len(detail) == 1 else ""))
        if etype in ("ButtonPress", "ButtonRelease"):
            fields.setdefault("num", detail or 1)
        event = Event(type=kind, state=mods, **fields)
        if isinstance(self, Canvas) and etype in ("ButtonPress", "ButtonRelease", "Motion"):
            self._item_event(etype, event, mods, count)
        app.fire(self, etype, detail, event, mods | fields.get("state", 0), count)

    def event_add(self, virtual, *sequences):
        pass

    def event_delete(self, virtual, *sequences):
        pass

    def event_info(self, virtual=None):
        return ()

    # -- bindings

    def bind(self, sequence=None, func=None, add=None):
        return self._bind_tag(self._w, sequence, func, add)

    def _bind_tag(self, tag, sequence, func, add):
        app = self._app
        if sequence is None:
            return app.bound(tag)
        if func is None:
            return app.bound(tag, sequence)
        if isinstance(func, str):
            return ""
        return app.bind(tag, sequence, func, add)

    def unbind(self, sequence, funcid=None):
        self._app.unbind(self._w, sequence, funcid)

    def bind_all(self, sequence=None, func=None, add=None):
        return self._bind_tag("all", sequence, func, add)

    def unbind_all(self, sequence):
        self._app.unbind("all", sequence)

    def bind_class(self, className, sequence=None, func=None, add=None):
        return self._bind_tag(className, sequence, func, add)

    def unbind_class(self, className, sequence):
        self._app.unbind(className, sequence)

    def bindtags(self, tagList=None):
        if tagList is not None:
            self._bindtags = tuple(tagList)
            return None
        if getattr(self, "_bindtags", None) is not None:
            return self._bindtags
        top = self.winfo_toplevel()
        if top is self or top is None:
            return (self._w, self._class, "all")
        return (self._w, self._class, top._w, "all")

    def _track(self):
        if self._id and not getattr(self, "_tracked", False):
            self._tracked = True
            self._app.send({"op": "track", "id": self._id, "on": True})

    def _on_configure(self):
        pass

    # -- variables by name

    def setvar(self, name="PY_VAR", value="1"):
        var = _variables.get(str(name))
        if var is None:
            var = StringVar(name=str(name))
        var.set(value)

    def getvar(self, name="PY_VAR"):
        var = _variables.get(str(name))
        if var is None:
            raise TclError(f'can\'t read "{name}": no such variable')
        return var.get()

    def getint(self, s):
        return int(s)

    def getdouble(self, s):
        return float(s)

    def getboolean(self, s):
        return getboolean(s)

    # -- clipboard

    def clipboard_clear(self, **kw):
        self._app._clipboard = ""
        self._app.send({"op": "clip", "text": ""})

    def clipboard_append(self, string, **kw):
        text = getattr(self._app, "_clipboard", "") + str(string)
        self._app._clipboard = text
        self._app.send({"op": "clip", "text": text})

    def clipboard_get(self, **kw):
        value = self._app.request({"q": "clipget"}).get("v")
        if value is None:
            raise TclError("CLIPBOARD selection doesn't exist or form \"STRING\" not defined")
        return value

    def selection_get(self, **kw):
        return self.clipboard_get()

    def selection_clear(self, **kw):
        pass

    def selection_handle(self, command, **kw):
        pass

    def selection_own(self, **kw):
        pass

    def selection_own_get(self, **kw):
        return None

    # -- other

    def bell(self, displayof=0):
        self._app.send({"op": "bell"})
        try:
            import andopy_audio
            andopy_audio.tone(880, 0.08, 0.3)
        except Exception:
            pass  # no audio: the buzz is enough

    def option_add(self, pattern, value, priority=None):
        pass

    def option_clear(self):
        pass

    def option_get(self, name, className):
        return ""

    def option_readfile(self, fileName, priority=None):
        pass

    def tk_setPalette(self, *args, **kw):
        if args and not kw:
            kw = {"background": args[0]}
        bg = kw.get("background")
        if bg:
            for w in self._app.widgets.values():
                if "background" not in w._opts and w._kind in ("window", "frame", "label", "labelframe"):
                    w.configure(background=bg)

    def tk_bisque(self):
        self.tk_setPalette("bisque")

    def tk_strictMotif(self, boolean=None):
        return 0

    def register(self, func, subst=None, needcleanup=1):
        name = f"{id(func)}{getattr(func, '__name__', 'cmd')}"
        _registered[name] = func
        return name

    _register = register

    def deletecommand(self, name):
        _registered.pop(name, None)

    def image_names(self):
        return image_names()

    def image_types(self):
        return image_types()

    def lift(self, aboveThis=None):
        if self._id:
            self._app.send({"op": "raise", "id": self._id})

    tkraise = lift

    def lower(self, belowThis=None):
        pass

    def winfo_interps(self, displayof=0):
        return ()

    def info_patchlevel(self):
        return sys.version_info[:0] or (8, 6, 13)

    def _report_exception(self):
        self._app.report(*sys.exc_info())

    def destroy(self):
        if not self._alive:
            return
        for child in list(self.children.values()):
            child.destroy()
        app = self._app
        app.fire(self, "Destroy", None, Event(type=EventType.Destroy))
        self._alive = False
        self._forget_manager()
        if self._id:
            app.send({"op": "del", "id": self._id})
            app.widgets.pop(self._id, None)
        if self.master is not None and self.master.children.get(self._name) is self:
            del self.master.children[self._name]
        if app.focus is self:
            app.focus = None

    def _forget_manager(self):
        pass


_registered = {}


# --------------------------------------------------------------------------- geometry managers


class Pack:
    def pack_configure(self, cnf={}, **kw):
        opts = {}
        for source in (cnf, kw):
            for k, v in source.items():
                if v is not None:
                    opts[_norm(k)] = v
        prev = dict(self._pack_opts) if self._manager == "pack" else {}
        master = opts.pop("in", None) or (prev.get("in") if prev else None) or self.master
        before = opts.pop("before", None)
        after = opts.pop("after", None)
        if self._manager and self._manager != "pack":
            self._forget_manager()
            prev = {}
        merged = {**{k: v for k, v in prev.items() if k != "in"}, **opts}
        self._pack_opts = dict(merged, **{"in": master})
        self._manager = "pack"
        old_master = getattr(self, "_mgr_master", None)
        if old_master is not None and old_master is not master and self in old_master._packlist:
            old_master._packlist.remove(self)
        self._mgr_master = master
        lst = master._packlist
        if before is not None or after is not None:
            if self in lst:
                lst.remove(self)
            ref = before if before is not None else after
            i = lst.index(ref) if ref in lst else len(lst) - (1 if after is None else 0)
            lst.insert(i if before is not None else i + 1, self)
        elif self not in lst:
            lst.append(self)
        expand = merged.get("expand", 0)
        spec = {
            "side": str(merged.get("side", "top")),
            "fill": str(merged.get("fill", "none")),
            "expand": bool(getboolean(expand) if isinstance(expand, str) else expand),
            "padx": _pad_pair(merged.get("padx", 0)),
            "pady": _pad_pair(merged.get("pady", 0)),
            "ipadx": _units(merged.get("ipadx", 0)),
            "ipady": _units(merged.get("ipady", 0)),
            "anchor": str(merged.get("anchor", "center")),
        }
        self._app.send({"op": "pack", "id": self._id, "in": master._id, "o": spec,
                        "order": [w._id for w in lst]})

    pack = configure_pack = pack_configure

    def pack_forget(self):
        if self._manager == "pack":
            self._forget_manager()

    forget = pack_forget

    def pack_info(self):
        if self._manager != "pack":
            raise TclError(f'window "{self._w}" isn\'t packed')
        info = {"in": self._mgr_master, "anchor": "center", "expand": 0, "fill": "none",
                "ipadx": 0, "ipady": 0, "padx": 0, "pady": 0, "side": "top"}
        info.update({k: v for k, v in self._pack_opts.items() if k != "in"})
        return info

    info = pack_info

    def pack_propagate(self, flag=None):
        if flag is None:
            return self._propagate
        self._propagate = bool(flag)
        self._app.send({"op": "propagate", "id": self._id, "on": self._propagate})

    propagate = pack_propagate

    def pack_slaves(self):
        return [w for w in self._packlist if w._alive]

    slaves = pack_slaves


class Place:
    def place_configure(self, cnf={}, **kw):
        opts = {}
        for source in (cnf, kw):
            for k, v in source.items():
                if v is not None:
                    opts[_norm(k)] = v
        prev = dict(self._place_opts) if self._manager == "place" else {}
        if self._manager and self._manager != "place":
            self._forget_manager()
        master = opts.pop("in", None) or prev.get("in") or self.master
        merged = {**prev, **opts}
        merged["in"] = master
        self._place_opts = merged
        self._manager = "place"
        self._mgr_master = master
        spec = {"anchor": str(merged.get("anchor", "nw"))}
        for k in ("x", "y", "width", "height"):
            if k in merged and merged[k] != "":
                spec[k] = _units(merged[k])
        for k in ("relx", "rely", "relwidth", "relheight"):
            if k in merged and merged[k] != "":
                spec[k] = float(merged[k])
        self._app.send({"op": "place", "id": self._id, "in": master._id, "o": spec})

    place = place_configure

    def place_forget(self):
        if self._manager == "place":
            self._forget_manager()

    def place_info(self):
        if self._manager != "place":
            return {}
        return dict(self._place_opts)

    def place_slaves(self):
        return [w for w in self.children.values() if w._manager == "place"]


class Grid:
    def grid_configure(self, cnf={}, **kw):
        opts = {}
        for source in (cnf, kw):
            for k, v in source.items():
                if v is not None:
                    opts[_norm(k)] = v
        prev = dict(self._grid_opts) if self._manager in ("grid", "grid-removed") and self._grid_opts else {}
        if self._manager and self._manager not in ("grid", "grid-removed"):
            self._forget_manager()
        master = opts.pop("in", None) or prev.get("in") or self.master
        merged = {**prev, **opts}
        if "row" not in merged:
            rows = [w._grid_opts.get("row", 0) + int(w._grid_opts.get("rowspan", 1))
                    for w in master.grid_slaves() if w is not self]
            merged["row"] = max(rows) if rows else 0
        merged.setdefault("column", 0)
        merged["in"] = master
        self._grid_opts = merged
        self._manager = "grid"
        self._mgr_master = master
        if self not in master._gridlist:
            master._gridlist.append(self)
        spec = {
            "row": int(merged["row"]), "column": int(merged["column"]),
            "rowspan": int(merged.get("rowspan", 1)), "columnspan": int(merged.get("columnspan", 1)),
            "sticky": str(merged.get("sticky", "")).replace(" ", ""),
            "padx": _pad_pair(merged.get("padx", 0)), "pady": _pad_pair(merged.get("pady", 0)),
            "ipadx": _units(merged.get("ipadx", 0)), "ipady": _units(merged.get("ipady", 0)),
        }
        self._app.send({"op": "grid", "id": self._id, "in": master._id, "o": spec})

    grid = grid_configure

    def grid_forget(self):
        if self._manager in ("grid", "grid-removed"):
            self._forget_manager()
            self._grid_opts = {}

    def grid_remove(self):
        if self._manager == "grid":
            opts = dict(self._grid_opts)
            self._forget_manager()
            self._grid_opts = opts
            self._manager = "grid-removed"

    def grid_info(self):
        if self._manager != "grid":
            return {}
        return dict(self._grid_opts)

    def _grid_track(self, axis, index, cnf, kw):
        opts = {}
        for source in (cnf or {}, kw):
            for k, v in source.items():
                if v is not None:
                    opts[_norm(k)] = v
        table = self._gridrows if axis == "row" else self._gridcols
        if isinstance(index, (tuple, list)):
            indices = [int(i) if not isinstance(i, Misc) else i._grid_opts.get(axis if axis == "row" else "column", 0) for i in index]
        elif index == "all":
            size = self.grid_size()
            indices = list(range(size[1] if axis == "row" else size[0]))
        elif isinstance(index, Misc):
            indices = [index._grid_opts.get("row" if axis == "row" else "column", 0)]
        else:
            indices = [int(index)]
        if not opts:
            current = table.get(indices[0], {})
            return {"minsize": current.get("minsize", 0), "pad": current.get("pad", 0),
                    "uniform": current.get("uniform", None), "weight": current.get("weight", 0)}
        wire = {}
        if "weight" in opts:
            wire["weight"] = int(opts["weight"])
        if "minsize" in opts:
            wire["minsize"] = _units(opts["minsize"])
        if "pad" in opts:
            wire["pad"] = _units(opts["pad"])
        for i in indices:
            table.setdefault(i, {}).update(opts)
            self._app.send({"op": "rowcfg" if axis == "row" else "colcfg", "id": self._id, "index": i, "o": wire})
        return None

    def grid_columnconfigure(self, index, cnf={}, **kw):
        return self._grid_track("column", index, cnf, kw)

    columnconfigure = grid_columnconfigure

    def grid_rowconfigure(self, index, cnf={}, **kw):
        return self._grid_track("row", index, cnf, kw)

    rowconfigure = grid_rowconfigure

    def grid_size(self):
        cols = rows = 0
        for w in self.grid_slaves():
            o = w._grid_opts
            cols = max(cols, int(o.get("column", 0)) + int(o.get("columnspan", 1)))
            rows = max(rows, int(o.get("row", 0)) + int(o.get("rowspan", 1)))
        for i, t in self._gridcols.items():
            if t.get("weight") or t.get("minsize"):
                cols = max(cols, i + 1)
        for i, t in self._gridrows.items():
            if t.get("weight") or t.get("minsize"):
                rows = max(rows, i + 1)
        return (cols, rows)

    size = grid_size

    def grid_slaves(self, row=None, column=None):
        out = []
        for w in reversed(self._gridlist):
            if not w._alive or w._manager != "grid":
                continue
            o = w._grid_opts
            if row is not None and not (o.get("row", 0) <= row < o.get("row", 0) + int(o.get("rowspan", 1))):
                continue
            if column is not None and not (o.get("column", 0) <= column < o.get("column", 0) + int(o.get("columnspan", 1))):
                continue
            out.append(w)
        return out

    def grid_propagate(self, flag=None):
        return self.pack_propagate(flag)

    def grid_anchor(self, anchor=None):
        return "nw" if anchor is None else None

    anchor = grid_anchor

    def grid_bbox(self, column=None, row=None, col2=None, row2=None):
        g = self._geometry()
        return (0, 0, int(g.get("w", 0)), int(g.get("h", 0)))

    bbox = grid_bbox

    def grid_location(self, x, y):
        return (0, 0)


class _Base(Misc):
    """State every widget and window has."""

    def _setup_tree(self, master, name, kind_name):
        self.master = master
        self.children = {}
        self._opts = {}
        self._manager = None
        self._mgr_master = None
        self._pack_opts = {}
        self._grid_opts = {}
        self._place_opts = {}
        self._packlist = []
        self._gridlist = []
        self._gridrows = {}
        self._gridcols = {}
        self._propagate = True
        self._alive = True
        self._geom_cache = None
        self._tracked = False
        if master is None:
            self._name = ""
            self._w = "."
        else:
            if name is None:
                count = getattr(master, "_child_counts", None)
                if count is None:
                    count = master._child_counts = {}
                n = count.get(kind_name, 0) + 1
                count[kind_name] = n
                name = "!" + kind_name + (str(n) if n > 1 else "")
            self._name = str(name)
            self._w = ("." if master._w == "." else master._w + ".") + self._name
            old = master.children.get(self._name)
            if old is not None:
                old.destroy()
            master.children[self._name] = self

    def _forget_manager(self):
        if not self._manager:
            return
        m = self._mgr_master
        if m is not None:
            if self in m._packlist:
                m._packlist.remove(self)
            if self in m._gridlist:
                m._gridlist.remove(self)
        if self._alive and self._id:
            self._app.send({"op": "forget", "id": self._id})
        self._manager = None


class BaseWidget(_Base):
    """A widget: creates its Android counterpart and keeps its options."""

    def __init__(self, master=None, widgetName=None, cnf={}, kw={}, extra=()):
        if master is None:
            master = _get_default_root()
        cnf = dict(cnf or {})
        cnf.update(kw or {})
        name = cnf.pop("name", None)
        class_ = cnf.pop("class_", None) or cnf.pop("class", None)
        self._app = master._app
        self.tk = getattr(master, "tk", None)
        self.widgetName = widgetName
        self._setup_tree(master, name, (widgetName or type(self).__name__).lower().replace("ttk::", ""))
        if class_:
            self._class = str(class_)
        opts = {}
        for k, v in cnf.items():
            if v is not None:
                opts[_norm(k)] = v
        self._opts = {}
        self._id = self._app.conn.new_id() if self._kind else 0
        if self._id:
            self._app.widgets[self._id] = self
        self._create(opts)

    def _create(self, opts):
        self._opts.update(opts)
        self._options_changed(opts)
        if self._id:
            wire = self._wire(dict(self._initial_wire(), **self._opts))
            self._app.send({"op": "new", "id": self._id, "type": self._kind, "o": wire})
            self._after_create()

    def _initial_wire(self):
        return {}

    def _after_create(self):
        pass

    def _do(self, name, args=()):
        return ""


class Widget(BaseWidget, Pack, Place, Grid):
    pass


# --------------------------------------------------------------------------- windows


class Wm:
    """Window manager methods. Windows fill the screen on Android, so most are recorded only."""

    def wm_title(self, string=None):
        if string is None:
            return self._title
        self._title = str(string)
        self._app.send({"op": "title", "id": self._id, "text": self._title})

    title = wm_title

    def wm_geometry(self, newGeometry=None):
        if newGeometry is None:
            g = self._geometry()
            return "%dx%d+0+0" % (g.get("w", 1), g.get("h", 1))
        self._geometry_request = newGeometry
        return ""

    geometry = wm_geometry

    def wm_protocol(self, name=None, func=None):
        if name is None:
            return tuple(self._protocols)
        if func is None:
            return self._protocols.get(name, "")
        self._protocols[name] = func
        return ""

    protocol = wm_protocol

    def _wm_delete(self):
        handler = self._protocols.get("WM_DELETE_WINDOW")
        if handler:
            self._app.call(handler)
        else:
            self.destroy()

    def wm_withdraw(self):
        self._state = "withdrawn"
        self._app.send({"op": "hide", "id": self._id})

    withdraw = wm_withdraw

    def wm_iconify(self):
        self._state = "iconic"
        self._app.send({"op": "hide", "id": self._id})

    iconify = wm_iconify

    def wm_deiconify(self):
        self._state = "normal"
        self._app.send({"op": "show", "id": self._id})

    deiconify = wm_deiconify

    def wm_state(self, newstate=None):
        if newstate is None:
            return self._state
        if newstate in ("withdrawn",):
            self.wm_withdraw()
        elif newstate == "iconic":
            self.wm_iconify()
        else:
            self.wm_deiconify()
            self._state = newstate

    state = wm_state

    def lift(self, aboveThis=None):
        self._app.send({"op": "show", "id": self._id})

    tkraise = lift

    def wm_resizable(self, width=None, height=None):
        if width is None:
            return (1, 1)

    resizable = wm_resizable

    def wm_minsize(self, width=None, height=None):
        if width is None:
            return (1, 1)

    minsize = wm_minsize

    def wm_maxsize(self, width=None, height=None):
        if width is None:
            return self._app.screen_size()

    maxsize = wm_maxsize

    def wm_attributes(self, *args, return_python_dict=False, **kw):
        if not args and not kw:
            return {"alpha": 1.0, "fullscreen": 0, "topmost": 0} if return_python_dict else ("-alpha", 1.0, "-fullscreen", 0, "-topmost", 0)
        if len(args) == 1:
            return {"-alpha": 1.0, "alpha": 1.0}.get(args[0], 0)
        return ""

    attributes = wm_attributes

    def wm_overrideredirect(self, boolean=None):
        return 0 if boolean is None else None

    overrideredirect = wm_overrideredirect

    def wm_transient(self, master=None):
        return ""

    transient = wm_transient

    def wm_iconbitmap(self, bitmap=None, default=None):
        return ""

    iconbitmap = wm_iconbitmap

    def wm_iconphoto(self, default=False, *args):
        pass

    iconphoto = wm_iconphoto

    def wm_iconname(self, newName=None):
        return ""

    iconname = wm_iconname

    def wm_aspect(self, *args):
        return None

    aspect = wm_aspect

    def wm_frame(self):
        return hex(self._id)

    frame = wm_frame

    def wm_positionfrom(self, who=None):
        return ""

    positionfrom = wm_positionfrom

    def wm_sizefrom(self, who=None):
        return ""

    sizefrom = wm_sizefrom

    def wm_group(self, pathName=None):
        return ""

    group = wm_group

    def wm_client(self, name=None):
        return ""

    client = wm_client

    def wm_command(self, value=None):
        return ""

    command = wm_command

    def wm_focusmodel(self, model=None):
        return "passive"

    focusmodel = wm_focusmodel

    def wm_iconmask(self, bitmap=None):
        return ""

    iconmask = wm_iconmask

    def wm_iconposition(self, x=None, y=None):
        return ""

    iconposition = wm_iconposition

    def wm_iconwindow(self, pathName=None):
        return ""

    iconwindow = wm_iconwindow

    def wm_manage(self, widget):
        pass

    manage = wm_manage

    def wm_forget(self, window):
        pass

    def wm_colormapwindows(self, *wlist):
        return ()

    colormapwindows = wm_colormapwindows

    def wm_grid(self, *args):
        return None

    def _set_menu(self, menu):
        old = getattr(self, "_menubar", None)
        if old is not None:
            old._owners.discard(self)
        self._menubar = menu if isinstance(menu, Menu) else None
        if self._menubar is not None:
            self._menubar._owners.add(self)
        self._send_menubar()

    def _send_menubar(self):
        items = self._menubar._wire_items() if self._menubar is not None else None
        self._app.send({"op": "menubar", "id": self._id, "items": items})

    def _on_menu(self, path):
        if self._menubar is not None and path:
            self._menubar._invoke_path(list(path))


class _Window(_Base, Wm):
    _kind = "window"
    _defaults = {"background": "#f0f0f0", "borderwidth": 0, "relief": "flat", "highlightthickness": 0,
                 "width": 0, "height": 0, "padx": 0, "pady": 0, "menu": ""}

    def _init_window(self, opts):
        self._protocols = {}
        self._state = "normal"
        self._menubar = None
        self._title = "tk"
        self._id = self._app.conn.new_id()
        self._app.widgets[self._id] = self
        menu = opts.pop("menu", None)
        self._opts.update(opts)
        self._app.send({"op": "new", "id": self._id, "type": "window", "o": self._wire(self._opts)})
        self._track()
        if menu:
            self._opts["menu"] = menu
            self._set_menu(menu)

    def _options_changed(self, opts):
        if "menu" in opts:
            self._set_menu(opts["menu"])

    lift = tkraise = Wm.lift

    def destroy(self):
        if self._menubar is not None:
            self._menubar._owners.discard(self)
        super().destroy()


class Tk(_Window, Pack, Place, Grid):
    """The main window."""

    _class = "Tk"

    def __init__(self, screenName=None, baseName=None, className="Tk", useTk=True, sync=False, use=None):
        global _default_root
        self._app = _app()
        self._setup_tree(None, None, "tk")
        self.master = None
        self.tk = _TclProxy(self)
        self._class = className
        self._init_window({})
        if baseName is None:
            baseName = os.path.splitext(os.path.basename(sys.argv[0] if sys.argv and sys.argv[0] else ""))[0]
        title = baseName or className.lower()
        self.wm_title(title[:1].lower() + title[1:] if title else "tk")
        if _support_default_root and _default_root is None:
            _default_root = self
        self._app.set_focus(self)

    def readprofile(self, baseName, className):
        pass

    def report_callback_exception(self, exc, val, tb):
        import traceback
        print("Exception in Tkinter callback", file=sys.stderr)
        sys.last_exc = val
        sys.last_type = exc
        sys.last_value = val
        sys.last_traceback = tb
        traceback.print_exception(exc, val, tb)
        try:                                             # what's not installed is offered when the program ends
            import andopy_missing
            andopy_missing.note(val, getattr(sys.modules.get("__main__"), "__file__", None))
        except Exception:
            pass

    def destroy(self):
        global _default_root
        for child in list(self.children.values()):
            child.destroy()
        super().destroy()
        if _default_root is self:
            _default_root = None
        self._app.conn.flush()

    def loadtk(self):
        pass

    def __getattr__(self, attr):
        # Like tkinter: unknown attributes come from the Tcl interpreter object.
        tk = self.__dict__.get("tk")
        if attr.startswith("_") or tk is None:
            raise AttributeError(attr)
        return getattr(tk, attr)


def Tcl(screenName=None, baseName=None, className="Tk", useTk=False):
    return Tk(screenName, baseName, className, useTk)


class Toplevel(_Window, Pack, Place, Grid):
    """Another window. On Android it is shown over the main window until closed."""

    _class = "Toplevel"

    def __init__(self, master=None, cnf={}, **kw):
        if master is None:
            master = _get_default_root()
        opts = {}
        for source in (cnf or {}, kw):
            for k, v in source.items():
                if v is not None:
                    opts[_norm(k)] = v
        name = opts.pop("name", None)
        cls = opts.pop("class", None)
        opts.pop("screen", None)
        opts.pop("use", None)
        opts.pop("container", None)
        opts.pop("colormap", None)
        opts.pop("visual", None)
        self._app = master._app
        self._setup_tree(master, name, "toplevel")
        self.tk = master.tk
        if cls:
            self._class = str(cls)
        self._init_window(opts)
        root = self._root()
        self.wm_title(getattr(root, "_title", "tk"))


# --------------------------------------------------------------------------- basic widgets


class Frame(Widget):
    _kind = "frame"
    _class = "Frame"
    _defaults = {"background": "#f0f0f0", "borderwidth": 0, "relief": "flat", "width": 0, "height": 0,
                 "padx": 0, "pady": 0, "highlightthickness": 0, "cursor": "", "takefocus": 0}

    def __init__(self, master=None, cnf={}, **kw):
        Widget.__init__(self, master, "frame", cnf, kw)


class LabelFrame(Widget):
    _kind = "labelframe"
    _class = "Labelframe"
    _defaults = {"background": "#f0f0f0", "borderwidth": 2, "relief": "groove", "width": 0, "height": 0,
                 "padx": 0, "pady": 0, "text": "", "labelanchor": "nw", "font": "TkDefaultFont",
                 "foreground": "#000000"}

    def __init__(self, master=None, cnf={}, **kw):
        Widget.__init__(self, master, "labelframe", cnf, kw)


class _TextVariableMixin:
    """For widgets whose text can come from a textvariable."""

    def _options_changed(self, opts):
        if "textvariable" in opts:
            old = getattr(self, "_textvar", None)
            if isinstance(old, Variable):
                old._widgets.discard(self)
            var = opts["textvariable"]
            if isinstance(var, str) and var:
                var = _variables.get(var) or StringVar(name=var)
            self._textvar = var if isinstance(var, Variable) else None
            if self._textvar is not None:
                self._textvar._widgets.add(self)

    def _wire(self, opts):
        out = super()._wire(opts)
        if getattr(self, "_textvar", None) is not None and ("textvariable" in opts or "text" in opts):
            out["text"] = _var_text(self._textvar)
        return out

    def _var_changed(self, var):
        if var is getattr(self, "_textvar", None):
            self._app.send({"op": "cfg", "id": self._id, "o": {"text": _var_text(var)}})


class Label(_TextVariableMixin, Widget):
    _kind = "label"
    _class = "Label"
    _size_in_chars = True
    _defaults = {"background": "#f0f0f0", "foreground": "#000000", "borderwidth": 0, "relief": "flat",
                 "text": "", "font": "TkDefaultFont", "anchor": "center", "justify": "center",
                 "padx": 1, "pady": 1, "width": 0, "height": 0, "wraplength": 0, "state": "normal",
                 "image": "", "compound": "none", "textvariable": "", "underline": -1,
                 "activebackground": "#ececec", "activeforeground": "#000000",
                 "disabledforeground": "#a3a3a3", "highlightthickness": 0, "cursor": "", "takefocus": 0}

    def __init__(self, master=None, cnf={}, **kw):
        Widget.__init__(self, master, "label", cnf, kw)


class Message(Label):
    _class = "Message"
    _defaults = dict(Label._defaults, justify="left", aspect=150, width=0, anchor="center")

    def __init__(self, master=None, cnf={}, **kw):
        Widget.__init__(self, master, "message", cnf, kw)

    def _wire(self, opts):
        out = super()._wire({k: v for k, v in opts.items() if k != "width"})
        width = _units(self._opts.get("width", 0) or 0)
        out["wraplength"] = width if width > 0 else 220
        if "justify" not in self._opts:
            out["justify"] = "left"
        return out


class Button(Label):
    _kind = "button"
    _class = "Button"
    _defaults = dict(Label._defaults, background="#e1e1e1", relief="raised", borderwidth=1, padx=10, pady=5,
                     command="", default="disabled", overrelief="", repeatdelay=0, repeatinterval=0,
                     activebackground="#e5f1fb", takefocus=1)

    def __init__(self, master=None, cnf={}, **kw):
        Widget.__init__(self, master, "button", cnf, kw)

    def _on_cmd(self, value=None):
        self.invoke()

    def invoke(self):
        if str(self._opts.get("state", "normal")) == "disabled":
            return ""
        command = self._opts.get("command")
        if callable(command):
            return command()
        return ""

    def flash(self):
        pass


class _CheckBase(Widget):
    _kind = "checkbutton"
    _size_in_chars = True

    def _options_changed(self, opts):
        if "variable" in opts:
            old = getattr(self, "_var", None)
            if isinstance(old, Variable):
                old._widgets.discard(self)
            var = opts["variable"]
            if isinstance(var, str):
                var = _variables.get(var) or (IntVar(name=var) if self._kind == "checkbutton" else StringVar(name=var))
            self._var = var
            var._widgets.add(self)
        if "textvariable" in opts:
            var = opts["textvariable"]
            if isinstance(var, str) and var:
                var = _variables.get(var) or StringVar(name=var)
            self._textvar = var if isinstance(var, Variable) else None
            if self._textvar is not None:
                self._textvar._widgets.add(self)

    def _wire(self, opts):
        out = super()._wire(opts)
        out["checked"] = self._checked()
        if getattr(self, "_textvar", None) is not None:
            out["text"] = _var_text(self._textvar)
        return out

    def _var_changed(self, var):
        if var is getattr(self, "_textvar", None):
            self._app.send({"op": "cfg", "id": self._id, "o": {"text": _var_text(var)}})
        else:
            self._app.send({"op": "cfg", "id": self._id, "o": {"checked": self._checked()}})

    def _call_command(self):
        command = self._opts.get("command")
        if callable(command):
            command()


class Checkbutton(_CheckBase):
    _class = "Checkbutton"
    _defaults = {"background": "#f0f0f0", "foreground": "#000000", "text": "", "font": "TkDefaultFont",
                 "onvalue": 1, "offvalue": 0, "variable": "", "command": "", "state": "normal",
                 "anchor": "center", "justify": "center", "indicatoron": 1, "selectcolor": "#ffffff",
                 "padx": 1, "pady": 1, "width": 0, "height": 0, "relief": "flat", "borderwidth": 2}

    def __init__(self, master=None, cnf={}, **kw):
        if "variable" not in kw and "variable" not in (cnf or {}):
            kw = dict(kw, variable=IntVar(value=0))
        Widget.__init__(self, master, "checkbutton", cnf, kw)

    def _checked(self):
        var = getattr(self, "_var", None)
        if var is None:
            return False
        return _var_text(var) == str(self._opts.get("onvalue", 1))

    def _on_check(self, checked):
        value = self._opts.get("onvalue", 1) if checked else self._opts.get("offvalue", 0)
        _set_var_quiet(self._var, value, self)
        self._call_command()

    def select(self):
        self._var.set(self._opts.get("onvalue", 1))

    def deselect(self):
        self._var.set(self._opts.get("offvalue", 0))

    def toggle(self):
        if self._checked():
            self.deselect()
        else:
            self.select()

    def invoke(self):
        self.toggle()
        self._call_command()

    def flash(self):
        pass


_radio_var = None


class Radiobutton(_CheckBase):
    _kind = "radiobutton"
    _class = "Radiobutton"
    _defaults = dict(Checkbutton._defaults, value="", variable="selectedButton")

    def __init__(self, master=None, cnf={}, **kw):
        global _radio_var
        if "variable" not in kw and "variable" not in (cnf or {}):
            if _radio_var is None:
                _radio_var = StringVar(name="selectedButton")
            kw = dict(kw, variable=_radio_var)
        Widget.__init__(self, master, "radiobutton", cnf, kw)

    def _checked(self):
        var = getattr(self, "_var", None)
        if var is None:
            return False
        return _var_text(var) == str(self._opts.get("value", ""))

    def _on_check(self, checked):
        if checked:
            _set_var_quiet(self._var, self._opts.get("value", ""), self)
            self._call_command()
        else:
            # A radio button can't be unchecked by tapping it again.
            self._app.send({"op": "cfg", "id": self._id, "o": {"checked": self._checked()}})

    def select(self):
        self._var.set(self._opts.get("value", ""))

    def deselect(self):
        if self._checked():
            self._var.set("")

    def invoke(self):
        self.select()
        self._call_command()

    def flash(self):
        pass


# --------------------------------------------------------------------------- text entry


class _EntryBase(_TextVariableMixin, Widget):
    """Shared by Entry, Spinbox and ttk.Combobox: a one-line text mirrored from Android."""

    _size_in_chars = True

    def _init_text(self):
        if not hasattr(self, "_text"):
            self._text = ""

    def _options_changed(self, opts):
        self._init_text()
        super()._options_changed(opts)
        if "textvariable" in opts and getattr(self, "_textvar", None) is not None:
            self._text = _var_text(self._textvar)

    def _wire(self, opts):
        out = super()._wire(opts)
        if "text" in out:
            self._text = out["text"]
        return out

    def _var_changed(self, var):
        if var is getattr(self, "_textvar", None):
            self._text = _var_text(var)
            self._app.send({"op": "cfg", "id": self._id, "o": {"text": self._text}})

    def _set_text(self, text):
        self._text = text
        if getattr(self, "_textvar", None) is not None:
            _set_var_quiet(self._textvar, text, self)
        self._app.send({"op": "cfg", "id": self._id, "o": {"text": text}})

    def _on_text(self, value):
        old = self._text
        self._text = value
        if getattr(self, "_textvar", None) is not None:
            _set_var_quiet(self._textvar, value, self)
        self._app.typed(self, old, value)

    def _index(self, index):
        if isinstance(index, int):
            return max(0, min(index, len(self._text)))
        s = str(index)
        if s in ("end", "insert", "anchor"):
            return len(self._text)
        if s.startswith("sel."):
            raise TclError("selection isn't in widget " + self._w)
        if s.startswith("@"):
            return len(self._text)
        return max(0, min(int(s), len(self._text)))

    def get(self):
        return self._text

    def insert(self, index, string):
        if str(self._opts.get("state", "normal")) == "disabled":
            return
        i = self._index(index)
        self._set_text(self._text[:i] + str(string) + self._text[i:])

    def delete(self, first, last=None):
        if str(self._opts.get("state", "normal")) == "disabled":
            return
        a = self._index(first)
        b = a + 1 if last is None else self._index(last)
        if b > a:
            self._set_text(self._text[:a] + self._text[b:])

    def index(self, index):
        return self._index(index)

    def icursor(self, index):
        pass

    def scan_mark(self, x):
        pass

    def scan_dragto(self, x):
        pass

    def selection_adjust(self, index):
        pass

    select_adjust = selection_adjust

    def selection_clear(self):
        pass

    select_clear = selection_clear

    def selection_from(self, index):
        pass

    select_from = selection_from

    def selection_present(self):
        return False

    select_present = selection_present

    def selection_range(self, start, end):
        pass

    select_range = selection_range

    def selection_to(self, index):
        pass

    select_to = selection_to

    def xview(self, *args):
        return (0.0, 1.0) if not args else None

    def xview_moveto(self, fraction):
        pass

    def xview_scroll(self, number, what):
        pass

    def validate(self):
        return True


class Entry(_EntryBase):
    _kind = "entry"
    _class = "Entry"
    _defaults = {"background": "#ffffff", "foreground": "#000000", "font": "TkTextFont", "width": 20,
                 "show": "", "state": "normal", "justify": "left", "textvariable": "", "relief": "sunken",
                 "borderwidth": 1, "validate": "none", "validatecommand": "", "invalidcommand": "",
                 "exportselection": 1, "insertbackground": "#000000", "selectbackground": "#0078d7",
                 "selectforeground": "#ffffff", "readonlybackground": "#f0f0f0", "highlightthickness": 1,
                 "disabledbackground": "#f0f0f0", "disabledforeground": "#6d6d6d", "takefocus": 1}

    def __init__(self, master=None, cnf={}, **kw):
        self._text = ""
        Widget.__init__(self, master, "entry", cnf, kw)


class Spinbox(_EntryBase):
    _kind = "spinbox"
    _class = "Spinbox"
    _defaults = dict(Entry._defaults, **{"from": 0.0, "to": 0.0, "increment": 1.0, "values": "",
                                         "wrap": 0, "format": "", "command": "", "buttonbackground": "#f0f0f0"})

    def __init__(self, master=None, cnf={}, **kw):
        self._text = ""
        Widget.__init__(self, master, "spinbox", cnf, kw)
        if not self._text:
            values = self._values()
            if values:
                self._set_text(str(values[0]))
            elif "from" in self._opts:
                self._set_text(self._format(float(self._opts["from"])))

    def _values(self):
        values = self._opts.get("values", "")
        if isinstance(values, str):
            return _tcl_split(values) if values else []
        return [str(v) for v in values]

    def _format(self, number):
        fmt = self._opts.get("format", "")
        if fmt:
            try:
                return fmt % number
            except (TypeError, ValueError):
                pass
        inc = float(self._opts.get("increment", 1.0))
        if float(number).is_integer() and float(inc).is_integer() and \
                float(self._opts.get("from", 0)).is_integer():
            return str(int(number))
        return str(round(number, 10))

    def _on_spin(self, direction):
        self._step(1 if direction > 0 else -1)

    def _step(self, direction):
        values = self._values()
        wrap = getboolean(self._opts.get("wrap", 0))
        if values:
            try:
                i = values.index(self._text)
            except ValueError:
                i = -1 if direction > 0 else len(values)
            i += direction
            if i >= len(values):
                i = 0 if wrap else len(values) - 1
            if i < 0:
                i = len(values) - 1 if wrap else 0
            self._set_text(values[i])
        else:
            lo = float(self._opts.get("from", 0))
            hi = float(self._opts.get("to", 0))
            inc = float(self._opts.get("increment", 1))
            try:
                value = float(self._text)
            except ValueError:
                value = lo
            value += direction * inc
            if value > hi:
                value = lo if wrap else hi
            if value < lo:
                value = hi if wrap else lo
            self._set_text(self._format(value))
        command = self._opts.get("command")
        if callable(command):
            command()

    def invoke(self, element):
        if element in ("buttonup", "up"):
            self._step(1)
        elif element in ("buttondown", "down"):
            self._step(-1)

    def _wire(self, opts):
        out = super()._wire(opts)
        if "values" in opts:
            out["values"] = self._values()
        return out

    def identify(self, x, y):
        return "entry"

    def scan(self, *args):
        pass

    def selection(self, *args):
        pass


class Text(Widget):
    """A multi-line text box. Tags (styling ranges) are accepted but not shown yet."""

    _kind = "text"
    _class = "Text"
    _size_in_chars = True
    _defaults = {"background": "#ffffff", "foreground": "#000000", "font": "TkFixedFont", "width": 80,
                 "height": 24, "wrap": "char", "state": "normal", "relief": "sunken", "borderwidth": 1,
                 "padx": 1, "pady": 1, "undo": 0, "insertbackground": "#000000",
                 "selectbackground": "#0078d7", "highlightthickness": 1, "spacing1": 0,
                 "spacing2": 0, "spacing3": 0, "tabs": "", "takefocus": 1, "autoseparators": 1,
                 "maxundo": 0, "exportselection": 1, "inactiveselectbackground": "#c3c3c3"}

    def __init__(self, master=None, cnf={}, **kw):
        self._text = ""
        self._marks = {"insert": 0, "current": 0}
        self._tags = {}
        self._modified = False
        Widget.__init__(self, master, "text", cnf, kw)

    def _on_text(self, value):
        old = self._text
        self._text = value
        self._marks["insert"] = len(value)
        self._set_modified()
        self._app.typed(self, old, value)

    def _set_modified(self):
        if not self._modified:
            self._modified = True
            self._app.fire_virtual(self, "<<Modified>>")
        self._app.fire_virtual(self, "<<Change>>")

    # -- indices: "line.char", "end", marks, plus modifiers such as "+1c" or " lineend"

    def _offset(self, index):
        text = self._text
        s = str(index).strip()
        m = re.match(r"(\d+)\.(\d+|end)", s)
        if m:
            rest = s[m.end():]
            line = int(m.group(1))
            lines = text.split("\n")
            if line < 1:
                pos = 0
            elif line > len(lines):
                pos = len(text) + 1
            else:
                start = sum(len(l) + 1 for l in lines[:line - 1])
                col = len(lines[line - 1]) if m.group(2) == "end" else min(int(m.group(2)), len(lines[line - 1]))
                pos = start + col
        elif s.startswith("end"):
            pos, rest = len(text) + 1, s[3:]
        elif s.startswith("@"):
            m = re.match(r"@-?\d+,-?\d+", s)
            pos, rest = len(text), s[m.end() if m else len(s):]
        else:
            m = re.match(r"[^\s+-]+", s)
            if not m:
                raise TclError(f'bad text index "{index}"')
            name, rest = m.group(0), s[m.end():]
            if name in self._marks:
                pos = min(self._marks[name], len(text))
            elif name.endswith((".first", ".last")):
                tag, which = name.rsplit(".", 1)
                ranges = self._tags.get(tag, {}).get("ranges", [])
                if not ranges:
                    raise TclError(f'text doesn\'t contain any characters tagged with "{tag}"')
                pos = ranges[0][0] if which == "first" else ranges[-1][1]
            else:
                raise TclError(f'bad text index "{index}"')
        for mod in re.findall(r"\s*([+-]\s*\d+\s*(?:c|chars?|l|lines?|i|indices)|linestart|lineend|wordstart|wordend)", rest):
            mod = mod.replace(" ", "")
            if mod == "linestart":
                pos = text.rfind("\n", 0, min(pos, len(text))) + 1
            elif mod == "lineend":
                end = text.find("\n", min(pos, len(text)))
                pos = len(text) if end < 0 else end
            elif mod == "wordstart":
                while pos > 0 and (text[pos - 1:pos].isalnum() or text[pos - 1:pos] == "_"):
                    pos -= 1
            elif mod == "wordend":
                while pos < len(text) and (text[pos].isalnum() or text[pos] == "_"):
                    pos += 1
            else:
                n = int(re.match(r"[+-]\d+", mod).group(0))
                if "l" in mod:
                    line_start = text.rfind("\n", 0, min(pos, len(text))) + 1
                    col = pos - line_start
                    target = line_start
                    if n > 0:
                        for _ in range(n):
                            nxt = text.find("\n", target)
                            if nxt < 0:
                                break
                            target = nxt + 1
                    else:
                        for _ in range(-n):
                            if target == 0:
                                break
                            target = text.rfind("\n", 0, target - 1) + 1
                    end = text.find("\n", target)
                    end = len(text) if end < 0 else end
                    pos = min(target + col, end)
                else:
                    pos += n
        return max(0, min(pos, len(text) + 1))

    def _index_str(self, pos):
        pos = min(pos, len(self._text) + 1)
        if pos > len(self._text):
            lines = self._text.split("\n")
            return f"{len(lines) + 1}.0"
        before = self._text[:pos]
        line = before.count("\n") + 1
        col = pos - (before.rfind("\n") + 1)
        return f"{line}.{col}"

    def index(self, index):
        return self._index_str(self._offset(index))

    def compare(self, index1, op, index2):
        a, b = self._offset(index1), self._offset(index2)
        return {"<": a < b, "<=": a <= b, "==": a == b, ">=": a >= b, ">": a > b, "!=": a != b}[op]

    def get(self, index1, index2=None):
        full = self._text + "\n"
        a = self._offset(index1)
        if index2 is None:
            return full[a:a + 1]
        b = self._offset(index2)
        return full[a:b] if b > a else ""

    def _disabled(self):
        return str(self._opts.get("state", "normal")) == "disabled"

    def insert(self, index, chars, *args):
        if self._disabled():
            return
        text = str(chars)
        for i in range(1, len(args), 2):
            text += str(args[i])
        if not text:
            return
        pos = min(self._offset(index), len(self._text))
        at_end = pos >= len(self._text)
        self._text = self._text[:pos] + text + self._text[pos:]
        for name, mark in self._marks.items():
            if mark > pos or (mark == pos and name == "insert"):
                self._marks[name] = mark + len(text)
        if at_end:
            self._app.send({"op": "tapp", "id": self._id, "text": text})
        else:
            self._send_text()
        self._set_modified()

    def delete(self, index1, index2=None):
        if self._disabled():
            return
        a = min(self._offset(index1), len(self._text))
        b = a + 1 if index2 is None else min(self._offset(index2), len(self._text))
        if b <= a:
            return
        self._text = self._text[:a] + self._text[b:]
        for name, mark in self._marks.items():
            if mark > a:
                self._marks[name] = max(a, mark - (b - a))
        self._send_text()
        self._set_modified()

    def replace(self, index1, index2, chars, *args):
        if self._disabled():
            return
        self.delete(index1, index2)
        self.insert(index1, chars, *args)

    def _send_text(self):
        self._app.send({"op": "cfg", "id": self._id, "o": {"text": self._text}})

    def _wire(self, opts):
        out = super()._wire(opts)
        if "state" in opts:
            out["state"] = str(opts["state"])
        return out

    def see(self, index):
        if self._offset(index) >= len(self._text):
            self._app.send({"op": "tsee", "id": self._id})

    def mark_set(self, markName, index):
        self._marks[markName] = self._offset(index)

    def mark_unset(self, *markNames):
        for name in markNames:
            if name not in ("insert", "current"):
                self._marks.pop(name, None)

    def mark_names(self):
        return tuple(self._marks)

    def mark_gravity(self, markName, direction=None):
        return "right" if direction is None else None

    def mark_next(self, index):
        return None

    def mark_previous(self, index):
        return None

    def tag_add(self, tagName, index1, *args):
        indices = (index1,) + args
        tag = self._tags.setdefault(tagName, {"options": {}, "ranges": []})
        for i in range(0, len(indices), 2):
            a = self._offset(indices[i])
            b = self._offset(indices[i + 1]) if i + 1 < len(indices) else a + 1
            tag["ranges"].append((a, b))

    def tag_remove(self, tagName, index1, index2=None):
        if tagName in self._tags:
            self._tags[tagName]["ranges"] = []

    def tag_delete(self, *tagNames):
        for t in tagNames:
            self._tags.pop(t, None)

    def tag_configure(self, tagName, cnf=None, **kw):
        tag = self._tags.setdefault(tagName, {"options": {}, "ranges": []})
        if cnf is None and not kw:
            return dict(tag["options"])
        tag["options"].update(cnf or {})
        tag["options"].update(kw)

    tag_config = tag_configure

    def tag_cget(self, tagName, option):
        return self._tags.get(tagName, {}).get("options", {}).get(_norm(option), "")

    def tag_names(self, index=None):
        return tuple(self._tags)

    def tag_ranges(self, tagName):
        out = []
        for a, b in self._tags.get(tagName, {}).get("ranges", []):
            out += [self._index_str(a), self._index_str(b)]
        return tuple(out)

    def tag_nextrange(self, tagName, index1, index2=None):
        return ()

    def tag_prevrange(self, tagName, index1, index2=None):
        return ()

    def tag_bind(self, tagName, sequence, func, add=None):
        return ""

    def tag_unbind(self, tagName, sequence, funcid=None):
        pass

    def tag_raise(self, tagName, aboveThis=None):
        pass

    def tag_lower(self, tagName, belowThis=None):
        pass

    def search(self, pattern, index, stopindex=None, forwards=None, backwards=None, exact=None,
               regexp=None, nocase=None, count=None, elide=None, *, nolinestop=None, strictlimits=None):
        start = self._offset(index)
        text = self._text
        flags = re.IGNORECASE if nocase else 0
        pat = pattern if regexp else re.escape(pattern)
        if backwards:
            stop = self._offset(stopindex) if stopindex else 0
            found = None
            for m in re.finditer(pat, text[stop:start], flags):
                found = m
            if found is None:
                return ""
            pos, length = stop + found.start(), len(found.group(0))
        else:
            stop = self._offset(stopindex) if stopindex else len(text)
            m = re.compile(pat, flags).search(text, start, stop)
            if m is None and not stopindex:
                m = re.compile(pat, flags).search(text, 0, start)
            if m is None:
                return ""
            pos, length = m.start(), len(m.group(0))
        if isinstance(count, Variable):
            count.set(length)
        return self._index_str(pos)

    def count(self, index1, index2, *options):
        return (abs(self._offset(index2) - self._offset(index1)),)

    def edit_modified(self, arg=None):
        if arg is None:
            return self._modified
        self._modified = bool(arg)

    def edit_reset(self):
        pass

    def edit_separator(self):
        pass

    def edit_undo(self):
        pass

    def edit_redo(self):
        pass

    def edit(self, *args):
        pass

    def bbox(self, index):
        return None

    def dlineinfo(self, index):
        return None

    def image_create(self, index, cnf={}, **kw):
        return ""

    def window_create(self, index, cnf={}, **kw):
        pass

    def dump(self, index1, index2=None, command=None, **kw):
        return [("text", self.get(index1, index2), self.index(index1))]

    def xview(self, *args):
        return (0.0, 1.0) if not args else None

    def yview(self, *args):
        if not args:
            return (0.0, 1.0)
        if args[0] == "moveto" and float(args[1]) >= 1.0 or args[0] == "end":
            self._app.send({"op": "tsee", "id": self._id})

    def yview_moveto(self, fraction):
        if float(fraction) >= 1.0:
            self._app.send({"op": "tsee", "id": self._id})

    def xview_moveto(self, fraction):
        pass

    def yview_scroll(self, number, what):
        pass

    def xview_scroll(self, number, what):
        pass

    def yview_pickplace(self, *what):
        pass

    def scan_mark(self, x, y):
        pass

    def scan_dragto(self, x, y, gain=10):
        pass

    def peer_create(self, newPathName, cnf={}, **kw):
        raise TclError("text peers are not supported")


# --------------------------------------------------------------------------- scale, listbox, scrollbar


class Scale(Widget):
    _kind = "scale"
    _class = "Scale"
    _defaults = {"from": 0.0, "to": 100.0, "resolution": 1.0, "orient": "vertical", "length": 100,
                 "width": 15, "sliderlength": 30, "showvalue": 1, "label": "", "variable": "",
                 "command": "", "background": "#f0f0f0", "foreground": "#000000",
                 "troughcolor": "#c3c3c3", "font": "TkDefaultFont", "state": "normal", "digits": 0,
                 "tickinterval": 0.0, "bigincrement": 0.0, "relief": "flat", "borderwidth": 1,
                 "highlightthickness": 0, "repeatdelay": 300, "repeatinterval": 100}

    def __init__(self, master=None, cnf={}, **kw):
        self._value = None
        Widget.__init__(self, master, "scale", cnf, kw)

    def _options_changed(self, opts):
        if "variable" in opts:
            old = getattr(self, "_var", None)
            if isinstance(old, Variable):
                old._widgets.discard(self)
            var = opts["variable"]
            if isinstance(var, str) and var:
                var = _variables.get(var) or DoubleVar(name=var)
            self._var = var if isinstance(var, Variable) else None
            if self._var is not None:
                self._var._widgets.add(self)
                try:
                    self._value = float(self._var._raw())
                except (TypeError, ValueError):
                    pass
        if self._value is None:
            self._value = float(self._opts.get("from", 0.0))
        if "from" in opts or "to" in opts:
            self._value = self._clamp(self._value)

    def _clamp(self, v):
        lo, hi = float(self._opts.get("from", 0.0)), float(self._opts.get("to", 100.0))
        if lo > hi:
            lo, hi = hi, lo
        v = min(max(float(v), lo), hi)
        res = float(self._opts.get("resolution", 1.0))
        if res > 0:
            v = round(v / res) * res
        return v

    def _wire(self, opts):
        out = super()._wire(opts)
        for k in ("from", "to", "resolution"):
            if k in opts:
                out[k] = float(opts[k])
        if "showvalue" in opts:
            out["showvalue"] = bool(getboolean(opts["showvalue"]) if isinstance(opts["showvalue"], str) else opts["showvalue"])
        if "digits" in opts:
            out["digits"] = int(opts["digits"])
        if "width" in opts:
            out["width"] = _units(opts["width"])
        out["value"] = self._value if self._value is not None else float(self._opts.get("from", 0.0))
        return out

    def _number(self):
        res = float(self._opts.get("resolution", 1.0))
        if res >= 1 and float(res).is_integer() and float(self._opts.get("from", 0)).is_integer():
            return int(round(self._value))
        return self._value

    def get(self):
        return self._number()

    def set(self, value):
        self._value = self._clamp(value)
        self._app.send({"op": "cfg", "id": self._id, "o": {"value": self._value}})
        if getattr(self, "_var", None) is not None:
            _set_var_quiet(self._var, self._number(), self)
        self._call()

    def _var_changed(self, var):
        try:
            self._value = self._clamp(float(var._raw()))
        except (TypeError, ValueError):
            return
        self._app.send({"op": "cfg", "id": self._id, "o": {"value": self._value}})

    def _on_value(self, value):
        self._value = self._clamp(value)
        if getattr(self, "_var", None) is not None:
            _set_var_quiet(self._var, self._number(), self)
        self._call()

    def _call(self):
        command = self._opts.get("command")
        if callable(command):
            command(str(self._number()))

    def coords(self, value=None):
        return (0, 0)

    def identify(self, x, y):
        return "trough1"


def _listvar_items(var):
    value = var._raw()
    if isinstance(value, (tuple, list)):
        return [str(v) for v in value]
    return _tcl_split(str(value)) if value else []


class Listbox(Widget):
    _kind = "listbox"
    _class = "Listbox"
    _size_in_chars = True
    _defaults = {"background": "#ffffff", "foreground": "#000000", "font": "TkDefaultFont", "width": 20,
                 "height": 10, "selectmode": "browse", "selectbackground": "#0078d7",
                 "selectforeground": "#ffffff", "listvariable": "", "relief": "sunken",
                 "borderwidth": 1, "activestyle": "dotbox", "exportselection": 1, "state": "normal",
                 "highlightthickness": 1, "justify": "left", "takefocus": 1}

    def __init__(self, master=None, cnf={}, **kw):
        self._items = []
        self._selected = set()
        self._active = 0
        Widget.__init__(self, master, "listbox", cnf, kw)

    def _options_changed(self, opts):
        if "listvariable" in opts:
            var = opts["listvariable"]
            if isinstance(var, str) and var:
                var = _variables.get(var) or StringVar(name=var)
            self._listvar = var if isinstance(var, Variable) else None
            if self._listvar is not None:
                self._listvar._widgets.add(self)
                self._items = _listvar_items(self._listvar)

    def _var_changed(self, var):
        self._items = _listvar_items(var)
        self._selected = {i for i in self._selected if i < len(self._items)}
        self._send()

    def _wire(self, opts):
        out = super()._wire(opts)
        out["items"] = list(self._items)
        out["selection"] = sorted(self._selected)
        return out

    def _send(self, **extra):
        o = {"items": list(self._items), "selection": sorted(self._selected)}
        o.update(extra)
        self._app.send({"op": "cfg", "id": self._id, "o": o})

    def _sync_var(self):
        if getattr(self, "_listvar", None) is not None:
            _set_var_quiet(self._listvar, tuple(self._items), self)

    def _on_sel(self, indices):
        self._selected = set(int(i) for i in indices)
        if self._selected:
            self._active = min(self._selected)
        self._app.fire_virtual(self, "<<ListboxSelect>>")

    def _i(self, index):
        if isinstance(index, int):
            return index
        s = str(index)
        if s == "end":
            return len(self._items)
        if s in ("active", "anchor"):
            return self._active
        if s.startswith("@"):
            y = int(s[1:].split(",")[1])
            return self.nearest(y)
        return int(s)

    def insert(self, index, *elements):
        i = min(self._i(index), len(self._items))
        for k, e in enumerate(elements):
            self._items.insert(i + k, str(e))
        self._selected = {s + len(elements) if s >= i else s for s in self._selected}
        self._sync_var()
        self._send()

    def delete(self, first, last=None):
        a = self._i(first)
        b = a if last is None else min(self._i(last), len(self._items) - 1)
        if a < 0 or a >= len(self._items) or b < a:
            return
        del self._items[a:b + 1]
        n = b - a + 1
        self._selected = {s - n if s > b else s for s in self._selected if not (a <= s <= b)}
        self._sync_var()
        self._send()

    def get(self, first, last=None):
        a = self._i(first)
        if last is None:
            return self._items[a] if 0 <= a < len(self._items) else ""
        b = self._i(last)
        if str(last) == "end":
            b = len(self._items) - 1
        return tuple(self._items[a:b + 1])

    def size(self):
        return len(self._items)

    def curselection(self):
        return tuple(sorted(self._selected))

    def selection_set(self, first, last=None):
        a = self._i(first)
        b = a if last is None else self._i(last)
        if str(last) == "end":
            b = len(self._items) - 1
        for i in range(a, b + 1):
            if 0 <= i < len(self._items):
                self._selected.add(i)
        self._send()

    select_set = selection_set

    def selection_clear(self, first, last=None):
        a = self._i(first)
        b = a if last is None else self._i(last)
        if str(last) == "end":
            b = len(self._items) - 1
        self._selected = {s for s in self._selected if not (a <= s <= b)}
        self._send()

    select_clear = selection_clear

    def selection_includes(self, index):
        return self._i(index) in self._selected

    select_includes = selection_includes

    def selection_anchor(self, index):
        pass

    select_anchor = selection_anchor

    def activate(self, index):
        self._active = self._i(index)

    def index(self, index):
        return self._i(index)

    def see(self, index):
        self._app.send({"op": "cfg", "id": self._id, "o": {"see": self._i(index)}})

    def nearest(self, y):
        return int(self._app.request({"q": "nearest", "id": self._id, "y": float(y)}).get("v", -1))

    def bbox(self, index):
        return None

    def itemconfigure(self, index, cnf=None, **kw):
        return {}

    itemconfig = itemconfigure

    def itemcget(self, index, option):
        return ""

    def xview(self, *args):
        return (0.0, 1.0) if not args else None

    def yview(self, *args):
        return (0.0, 1.0) if not args else None

    def xview_moveto(self, fraction):
        pass

    def yview_moveto(self, fraction):
        pass

    def xview_scroll(self, number, what):
        pass

    def yview_scroll(self, number, what):
        pass

    def scan_mark(self, x, y):
        pass

    def scan_dragto(self, x, y):
        pass


class Scrollbar(Widget):
    """Android widgets scroll by themselves, so a scrollbar takes no room and does nothing."""

    _kind = "scrollbar"
    _class = "Scrollbar"
    _defaults = {"orient": "vertical", "command": "", "width": 0, "background": "#f0f0f0",
                 "troughcolor": "#c3c3c3", "relief": "sunken", "borderwidth": 0, "jump": 0}

    def __init__(self, master=None, cnf={}, **kw):
        self._range = (0.0, 1.0)
        Widget.__init__(self, master, "scrollbar", cnf, kw)

    def _wire(self, opts):
        return {}

    def set(self, first, last):
        self._range = (float(first), float(last))

    def get(self):
        return self._range

    def activate(self, index=None):
        return None

    def delta(self, deltax, deltay):
        return 0.0

    def fraction(self, x, y):
        return 0.0

    def identify(self, x, y):
        return ""


# --------------------------------------------------------------------------- canvas


class _CanvasItem:
    __slots__ = ("id", "type", "coords", "opts", "tags")

    def __init__(self, item_id, kind, coords, opts, tags):
        self.id = item_id
        self.type = kind
        self.coords = coords
        self.opts = opts
        self.tags = tags


_ITEM_DEFAULTS = {
    "line": {"fill": "black", "width": 1.0, "capstyle": "butt", "joinstyle": "round", "smooth": 0,
             "arrow": "none", "dash": "", "state": "", "arrowshape": "8 10 3", "splinesteps": 12,
             "alpha": 1.0, "stipple": "", "activefill": "", "disabledfill": "", "tags": ""},
    "rectangle": {"fill": "", "outline": "black", "width": 1.0, "dash": "", "state": "", "alpha": 1.0, "stipple": "",
                  "activefill": "", "activeoutline": "", "tags": ""},
    "oval": {"fill": "", "outline": "black", "width": 1.0, "dash": "", "state": "", "alpha": 1.0, "stipple": "",
             "activefill": "", "activeoutline": "", "tags": ""},
    "arc": {"fill": "", "outline": "black", "width": 1.0, "start": 0.0, "extent": 90.0,
            "style": "pieslice", "dash": "", "state": "", "alpha": 1.0, "stipple": "", "tags": ""},
    "polygon": {"fill": "black", "outline": "", "width": 1.0, "smooth": 0, "joinstyle": "round",
                "dash": "", "state": "", "alpha": 1.0, "stipple": "", "splinesteps": 12, "tags": ""},
    "text": {"text": "", "fill": "black", "font": "TkDefaultFont", "anchor": "center",
             "justify": "left", "width": 0, "angle": 0.0, "state": "", "alpha": 1.0, "stipple": "", "tags": "",
             "underline": -1, "activefill": ""},
    "image": {"image": "", "alpha": 1.0, "anchor": "center", "state": "", "activeimage": "", "disabledimage": "", "tags": ""},
    "bitmap": {"bitmap": "", "anchor": "center", "state": "", "foreground": "black", "background": "", "tags": ""},
    "window": {"window": "", "anchor": "center", "width": 0, "height": 0, "state": "", "tags": ""},
}


def _flatten(args):
    out = []
    for a in args:
        if isinstance(a, (tuple, list)):
            out.extend(_flatten(a))
        elif isinstance(a, str) and " " in a.strip():
            out.extend(float(p) for p in a.split())
        else:
            out.append(float(a))
    return out


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _in_polygon(px, py, pts):
    inside = False
    n = len(pts) // 2
    j = n - 1
    for i in range(n):
        xi, yi, xj, yj = pts[2 * i], pts[2 * i + 1], pts[2 * j], pts[2 * j + 1]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


class XView:
    def xview(self, *args):
        return self._view("x", args)

    def xview_moveto(self, fraction):
        self._moveto("x", float(fraction))

    def xview_scroll(self, number, what):
        self._scroll("x", int(number), what)


class YView:
    def yview(self, *args):
        return self._view("y", args)

    def yview_moveto(self, fraction):
        self._moveto("y", float(fraction))

    def yview_scroll(self, number, what):
        self._scroll("y", int(number), what)


class Canvas(Widget, XView, YView):
    """A drawing area. Items are kept here too, so coords(), bbox() and find_*() need no round trip."""

    _kind = "canvas"
    _class = "Canvas"
    _defaults = {"background": "#ffffff", "width": 378, "height": 265, "borderwidth": 0, "relief": "flat",
                 "highlightthickness": 1, "scrollregion": "", "xscrollcommand": "", "yscrollcommand": "",
                 "confine": 1, "xscrollincrement": 0, "yscrollincrement": 0, "cursor": "",
                 "closeenough": 1.0, "highlightbackground": "#f0f0f0", "highlightcolor": "#000000",
                 "selectbackground": "#c3c3c3", "insertbackground": "#000000", "state": "normal",
                 "takefocus": ""}

    def __init__(self, master=None, cnf={}, **kw):
        self._items = {}
        self._order = []
        self._next_item = 1
        self._origin = [0.0, 0.0]
        self._item_bindings = {}     # (tag or id) -> {key: [(funcid, func)]}
        self._current = None
        self._pressed_items = {}  # pointer number -> item that finger went down on
        self._text_sizes = {}
        Widget.__init__(self, master, "canvas", cnf, kw)

    def _after_create(self):
        self._created = True
        self._track()
        self._update_view()

    def _wire(self, opts):
        out = super()._wire(opts)
        if "scrollregion" in opts and getattr(self, "_created", False):
            self._update_view()
        return out

    def _on_configure(self):
        self._update_view()

    # -- scrolling

    def _region(self):
        sr = self._opts.get("scrollregion", "")
        if sr in ("", None, ()):
            return None
        vals = _flatten([sr])
        return vals[:4] if len(vals) >= 4 else None

    def _window_size(self):
        if self._geom_cache is not None:
            return self._geom_cache
        return (int(_units(self._opts.get("width", 378))), int(_units(self._opts.get("height", 265))))

    def _update_view(self):
        region = self._region()
        if region is not None:
            ww, wh = self._window_size()
            for axis, (lo, hi, size) in enumerate(((region[0], region[2], ww), (region[1], region[3], wh))):
                if size >= hi - lo:
                    # The window is bigger than the scroll region: center the region in it, like Tk.
                    self._origin[axis] = lo - (size - (hi - lo)) / 2
                else:
                    self._origin[axis] = min(max(self._origin[axis], lo), hi - size)
        self._app.send({"op": "cv", "id": self._id, "x": self._origin[0], "y": self._origin[1]})
        for axis, name in ((0, "xscrollcommand"), (1, "yscrollcommand")):
            cmd = self._opts.get(name)
            if callable(cmd):
                f0, f1 = self._view("x" if axis == 0 else "y", ())
                self._app.call(cmd, str(f0), str(f1))

    def _view(self, axis, args):
        i = 0 if axis == "x" else 1
        if not args:
            region = self._region()
            size = self._window_size()[i]
            if region is None:
                return (0.0, 1.0)
            lo, hi = region[i], region[i + 2]
            span = (hi - lo) or 1
            return (max(0.0, (self._origin[i] - lo) / span), min(1.0, (self._origin[i] + size - lo) / span))
        if args[0] == "moveto":
            self._moveto(axis, float(args[1]))
        elif args[0] == "scroll":
            self._scroll(axis, int(args[1]), args[2])
        return None

    def _moveto(self, axis, fraction):
        i = 0 if axis == "x" else 1
        region = self._region()
        if region is None:
            return
        lo, hi = region[i], region[i + 2]
        self._origin[i] = lo + fraction * (hi - lo)
        self._update_view()

    def _scroll(self, axis, number, what):
        i = 0 if axis == "x" else 1
        size = self._window_size()[i]
        if str(what).startswith("page"):
            step = 0.9 * size
        else:
            step = _units(self._opts.get("xscrollincrement" if i == 0 else "yscrollincrement", 0)) or size / 10
        self._origin[i] += number * step
        self._update_view()

    def canvasx(self, screenx, gridspacing=None):
        x = float(screenx) + self._origin[0]
        if gridspacing:
            x = round(x / gridspacing) * gridspacing
        return x

    def canvasy(self, screeny, gridspacing=None):
        y = float(screeny) + self._origin[1]
        if gridspacing:
            y = round(y / gridspacing) * gridspacing
        return y

    def scan_mark(self, x, y):
        self._scan = (x, y, list(self._origin))

    def scan_dragto(self, x, y, gain=10):
        if hasattr(self, "_scan"):
            x0, y0, origin = self._scan
            self._origin = [origin[0] - (x - x0) * gain, origin[1] - (y - y0) * gain]
            self._app.send({"op": "cv", "id": self._id, "x": self._origin[0], "y": self._origin[1]})

    # -- items

    def _create_item(self, kind, args, kw):
        args = list(args)
        opts = {}
        if args and isinstance(args[-1], dict):
            opts.update(args.pop())
        opts.update(kw)
        opts = {_norm(k): v for k, v in opts.items() if v is not None}
        coords = _flatten(args)
        item_id = self._next_item
        self._next_item += 1
        tags = opts.pop("tags", opts.pop("tag", ()))
        if isinstance(tags, str):
            tags = tuple(_tcl_split(tags))
        else:
            tags = tuple(str(t) for t in tags)
        item = _CanvasItem(item_id, kind, coords, opts, list(tags))
        self._items[item_id] = item
        self._order.append(item_id)
        self._app.send({"op": "ci", "id": self._id, "k": item_id, "t": kind, "c": coords,
                        "o": self._item_wire(kind, opts)})
        return item_id

    def _item_wire(self, kind, opts):
        out = {}
        for k, v in opts.items():
            if k in ("fill", "outline", "activefill", "activeoutline"):
                if k.startswith("active"):
                    continue
                out[k] = _color(v)
            elif k == "font":
                out[k] = _font_wire(v)
            elif k in ("width",):
                out[k] = _units(v)
            elif k == "dash":
                if isinstance(v, str):
                    pattern = {"-": (6, 4), ".": (2, 4), "-.": (6, 4, 2, 4), "-..": (6, 4, 2, 4, 2, 4)}.get(v.strip())
                    out[k] = list(pattern) if pattern else [float(p) for p in v.split()] if v.strip() else []
                elif isinstance(v, (int, float)):
                    out[k] = [float(v)]
                else:
                    out[k] = [float(p) for p in v]
            elif k == "arrowshape":
                out[k] = _flatten([v])
            elif k == "smooth":
                out[k] = bool(v) and str(v) not in ("0", "false", "no", "")
            elif k == "image":
                out[k] = _image_id(v)
            elif k in ("text",):
                out[k] = str(v)
            elif k in ("start", "extent", "angle"):
                out[k] = float(v)
            elif k in ("capstyle", "joinstyle", "arrow", "anchor", "justify", "style", "state"):
                out[k] = str(v)
        alpha = opts.get("alpha", "")
        if alpha in ("", None):
            stipple = str(opts.get("stipple", "") or "").strip().lstrip("@").lower()
            alpha = _STIPPLE_ALPHA.get(stipple, 1.0 if "alpha" in opts or "stipple" in opts else None)
        if alpha is not None:
            out["alpha"] = max(0.0, min(1.0, float(alpha)))
        if kind == "text" and "width" in out:
            out["width"] = _units(opts["width"])
        return out

    def create_line(self, *args, **kw):
        return self._create_item("line", args, kw)

    def create_rectangle(self, *args, **kw):
        return self._create_item("rectangle", args, kw)

    def create_oval(self, *args, **kw):
        return self._create_item("oval", args, kw)

    def create_arc(self, *args, **kw):
        return self._create_item("arc", args, kw)

    def create_polygon(self, *args, **kw):
        return self._create_item("polygon", args, kw)

    def create_text(self, *args, **kw):
        return self._create_item("text", args, kw)

    def create_image(self, *args, **kw):
        return self._create_item("image", args, kw)

    def create_bitmap(self, *args, **kw):
        return self._create_item("bitmap", args, kw)

    def create_window(self, *args, **kw):
        raise TclError("Canvas.create_window is not supported in Andopy yet")

    def _find(self, tagOrId):
        """Item ids matching a tag or id, in stacking order."""
        if tagOrId is None:
            return []
        if isinstance(tagOrId, int) or (isinstance(tagOrId, str) and tagOrId.isdigit()):
            i = int(tagOrId)
            return [i] if i in self._items else []
        if isinstance(tagOrId, (tuple, list)):
            out = []
            for t in tagOrId:
                out += [i for i in self._find(t) if i not in out]
            return out
        tag = str(tagOrId)
        if tag == "all":
            return list(self._order)
        if tag == "current":
            return [self._current] if self._current in self._items else []
        if "&&" in tag or "||" in tag or tag.startswith("!"):
            return [i for i in self._order if self._tag_expr(tag, self._items[i].tags)]
        return [i for i in self._order if tag in self._items[i].tags]

    @staticmethod
    def _tag_expr(expr, tags):
        if "||" in expr:
            return any(Canvas._tag_expr(p.strip(), tags) for p in expr.split("||"))
        if "&&" in expr:
            return all(Canvas._tag_expr(p.strip(), tags) for p in expr.split("&&"))
        if expr.startswith("!"):
            return expr[1:].strip() not in tags
        return expr in tags

    def coords(self, tagOrId, *args):
        ids = self._find(tagOrId)
        if not ids:
            return []
        if not args:
            return list(self._items[ids[0]].coords)
        coords = _flatten(args)
        item = self._items[ids[0]]
        item.coords = coords
        self._app.send({"op": "cc", "id": self._id, "k": item.id, "c": coords})

    def itemconfigure(self, tagOrId, cnf=None, **kw):
        ids = self._find(tagOrId)
        if not ids:
            return None
        if cnf is None and not kw:
            item = self._items[ids[0]]
            d = dict(_ITEM_DEFAULTS.get(item.type, {}), **item.opts)
            d["tags"] = " ".join(item.tags)
            return {k: (k, "", "", "", v) for k, v in d.items()}
        if isinstance(cnf, str) and not kw:
            return self.itemcget(tagOrId, cnf)
        opts = {}
        for source in (cnf or {}, kw):
            for k, v in source.items():
                if v is not None:
                    opts[_norm(k)] = v
        tags = opts.pop("tags", None)
        for i in ids:
            item = self._items[i]
            item.opts.update(opts)
            if tags is not None:
                item.tags = list(_tcl_split(tags)) if isinstance(tags, str) else [str(t) for t in tags]
            wire = self._item_wire(item.type, opts)
            if wire:
                self._app.send({"op": "co", "id": self._id, "k": i, "o": wire})

    itemconfig = itemconfigure

    def itemcget(self, tagOrId, option):
        ids = self._find(tagOrId)
        if not ids:
            return ""
        item = self._items[ids[0]]
        option = _norm(option)
        if option == "tags":
            return " ".join(item.tags)
        if option in item.opts:
            return item.opts[option]
        return _ITEM_DEFAULTS.get(item.type, {}).get(option, "")

    def type(self, tagOrId):
        ids = self._find(tagOrId)
        return self._items[ids[0]].type if ids else None

    def delete(self, *args):
        ids = []
        for a in args:
            ids += [i for i in self._find(a) if i not in ids]
        if not ids:
            return
        if len(ids) == len(self._order) and any(str(a) == "all" for a in args):
            self._items.clear()
            self._order.clear()
            self._app.send({"op": "cd", "id": self._id})
        else:
            for i in ids:
                self._items.pop(i, None)
                self._order.remove(i)
            self._app.send({"op": "cd", "id": self._id, "k": ids})
        for i in ids:
            self._item_bindings.pop(i, None)

    def move(self, tagOrId, xAmount, yAmount):
        dx, dy = float(xAmount), float(yAmount)
        for i in self._find(tagOrId):
            item = self._items[i]
            item.coords = [c + (dx if k % 2 == 0 else dy) for k, c in enumerate(item.coords)]
            self._app.send({"op": "cc", "id": self._id, "k": i, "c": item.coords})

    def moveto(self, tagOrId, x="", y=""):
        ids = self._find(tagOrId)
        if not ids:
            return
        bbox = self.bbox(*ids)
        if not bbox:
            return
        dx = float(x) - bbox[0] if x != "" else 0
        dy = float(y) - bbox[1] if y != "" else 0
        self.move(tagOrId, dx, dy)

    def scale(self, tagOrId, xOrigin, yOrigin, xScale, yScale):
        xo, yo, xs, ys = float(xOrigin), float(yOrigin), float(xScale), float(yScale)
        for i in self._find(tagOrId):
            item = self._items[i]
            item.coords = [(xo + (c - xo) * xs) if k % 2 == 0 else (yo + (c - yo) * ys)
                           for k, c in enumerate(item.coords)]
            self._app.send({"op": "cc", "id": self._id, "k": i, "c": item.coords})

    def _restacked(self, i):
        k = self._order.index(i)
        self._app.send({"op": "cr", "id": self._id, "k": i, "after": self._order[k - 1] if k > 0 else 0})

    def tag_raise(self, tagOrId, aboveThis=None):
        ids = self._find(tagOrId)
        refs = self._find(aboveThis) if aboveThis is not None else []
        ref = refs[-1] if refs else None
        if aboveThis is not None and ref is None:
            raise TclError(f'tagOrId "{aboveThis}" doesn\'t match any items')
        for i in ids:
            if i == ref:
                continue
            if ref is None and self._order[-1] == i:
                continue
            self._order.remove(i)
            if ref is None:
                self._order.append(i)
            else:
                self._order.insert(self._order.index(ref) + 1, i)
                ref = i
            self._restacked(i)

    lift = tkraise = tag_raise

    def tag_lower(self, tagOrId, belowThis=None):
        ids = self._find(tagOrId)
        refs = self._find(belowThis) if belowThis is not None else []
        ref = refs[0] if refs else None
        if belowThis is not None and ref is None:
            raise TclError(f'tagOrId "{belowThis}" doesn\'t match any items')
        for i in reversed(ids):
            if i == ref:
                continue
            self._order.remove(i)
            if ref is None:
                self._order.insert(0, i)
            else:
                self._order.insert(self._order.index(ref), i)
            self._restacked(i)
            ref = i

    lower = tag_lower

    def gettags(self, tagOrId):
        ids = self._find(tagOrId)
        tags = list(self._items[ids[0]].tags) if ids else []
        if ids and ids[0] == self._current:
            tags.append("current")
        return tuple(tags)

    def addtag(self, newtag, *args):
        how = args[0]
        if how == "withtag":
            self.addtag_withtag(newtag, args[1])
        elif how == "all":
            self.addtag_all(newtag)
        elif how == "above":
            self.addtag_above(newtag, args[1])
        elif how == "below":
            self.addtag_below(newtag, args[1])
        elif how == "closest":
            self.addtag_closest(newtag, *args[1:])
        elif how == "enclosed":
            self.addtag_enclosed(newtag, *args[1:])
        elif how == "overlapping":
            self.addtag_overlapping(newtag, *args[1:])

    def _add_tag(self, ids, tag):
        for i in ids:
            if tag not in self._items[i].tags:
                self._items[i].tags.append(tag)

    def addtag_withtag(self, newtag, tagOrId):
        self._add_tag(self._find(tagOrId), newtag)

    def addtag_all(self, newtag):
        self._add_tag(self._order, newtag)

    def addtag_above(self, newtag, tagOrId):
        self._add_tag(self.find_above(tagOrId), newtag)

    def addtag_below(self, newtag, tagOrId):
        self._add_tag(self.find_below(tagOrId), newtag)

    def addtag_closest(self, newtag, x, y, halo=None, start=None):
        self._add_tag(self.find_closest(x, y, halo, start), newtag)

    def addtag_enclosed(self, newtag, x1, y1, x2, y2):
        self._add_tag(self.find_enclosed(x1, y1, x2, y2), newtag)

    def addtag_overlapping(self, newtag, x1, y1, x2, y2):
        self._add_tag(self.find_overlapping(x1, y1, x2, y2), newtag)

    def dtag(self, *args):
        tagOrId = args[0]
        remove = args[1] if len(args) > 1 else tagOrId
        for i in self._find(tagOrId):
            if remove in self._items[i].tags:
                self._items[i].tags.remove(remove)

    def find(self, *args):
        how = args[0]
        return getattr(self, "find_" + how)(*args[1:])

    def find_all(self):
        return tuple(self._order)

    def find_withtag(self, tagOrId):
        return tuple(self._find(tagOrId))

    def find_above(self, tagOrId):
        ids = self._find(tagOrId)
        if not ids:
            return ()
        k = self._order.index(ids[-1])
        return tuple(self._order[k + 1:k + 2])

    def find_below(self, tagOrId):
        ids = self._find(tagOrId)
        if not ids:
            return ()
        k = self._order.index(ids[0])
        return tuple(self._order[k - 1:k]) if k > 0 else ()

    def find_overlapping(self, x1, y1, x2, y2):
        x1, y1, x2, y2 = min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
        out = []
        for i in self._order:
            b = self._item_bbox(self._items[i])
            if b and b[0] <= x2 and b[2] >= x1 and b[1] <= y2 and b[3] >= y1:
                out.append(i)
        return tuple(out)

    def find_enclosed(self, x1, y1, x2, y2):
        x1, y1, x2, y2 = min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
        out = []
        for i in self._order:
            b = self._item_bbox(self._items[i])
            if b and b[0] >= x1 and b[2] <= x2 and b[1] >= y1 and b[3] <= y2:
                out.append(i)
        return tuple(out)

    def find_closest(self, x, y, halo=None, start=None):
        best = None
        best_d = None
        for i in reversed(self._order):
            d = self._distance(self._items[i], float(x), float(y))
            if best_d is None or d < best_d:
                best, best_d = i, d
            if d == 0:
                break
        return (best,) if best is not None else ()

    def _item_bbox(self, item):
        c = item.coords
        if item.opts.get("state") == "hidden" or not c:
            return None
        if item.type == "text":
            w, h = self._text_size(item)
            anchor = str(item.opts.get("anchor", "center"))
            fx = 0.0 if anchor.endswith("w") else 1.0 if anchor.endswith("e") else 0.5
            fy = 0.0 if anchor.startswith("n") else 1.0 if anchor.startswith("s") else 0.5
            if anchor == "center":
                fx = fy = 0.5
            x0 = c[0] - fx * w
            y0 = c[1] - fy * h
            return [math.floor(x0), math.floor(y0), math.ceil(x0 + w) + 1, math.ceil(y0 + h) + 1]
        if item.type in ("image", "bitmap", "window"):
            img = _images.get(str(item.opts.get("image", ""))) if item.type == "image" else None
            w, h = (img._w, img._h) if img is not None else (0, 0)
            anchor = str(item.opts.get("anchor", "center"))
            fx = 0.0 if anchor.endswith("w") else 1.0 if anchor.endswith("e") else 0.5
            fy = 0.0 if anchor.startswith("n") else 1.0 if anchor.startswith("s") else 0.5
            if anchor == "center":
                fx = fy = 0.5
            return [math.floor(c[0] - fx * w), math.floor(c[1] - fy * h),
                    math.ceil(c[0] - fx * w + w), math.ceil(c[1] - fy * h + h)]
        xs, ys = c[0::2], c[1::2]
        if not xs or not ys:
            return None
        half = _units(item.opts.get("width", 1.0)) / 2 if item.type in ("line", "polygon") or \
            item.opts.get("outline", "black") != "" else 0
        return [math.floor(min(xs) - half), math.floor(min(ys) - half),
                math.ceil(max(xs) + half) + 1, math.ceil(max(ys) + half) + 1]

    def _text_size(self, item):
        text = str(item.opts.get("text", ""))
        font = item.opts.get("font", "TkDefaultFont")
        width = _units(item.opts.get("width", 0) or 0)
        key = (text, repr(_font_wire(font)), width)
        size = self._text_sizes.get(key)
        if size is None:
            a = self._app.request({"q": "textsize", "text": text, "font": _font_wire(font), "width": width})
            size = (float(a.get("w", 0)), float(a.get("h", 0)))
            if len(self._text_sizes) > 500:
                self._text_sizes.clear()
            self._text_sizes[key] = size
        return size

    def bbox(self, *args):
        boxes = []
        for a in args:
            for i in self._find(a):
                b = self._item_bbox(self._items[i])
                if b:
                    boxes.append(b)
        if not boxes:
            return None
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))

    def _distance(self, item, x, y):
        c = item.coords
        if item.opts.get("state") == "hidden" or not c:
            return float("inf")
        width = _units(item.opts.get("width", 1.0)) if item.type != "text" else 0
        if item.type == "line":
            if len(c) < 4:
                return math.hypot(x - c[0], y - c[1])
            d = min(_seg_dist(x, y, c[i], c[i + 1], c[i + 2], c[i + 3]) for i in range(0, len(c) - 3, 2))
            return max(0.0, d - width / 2)
        if item.type == "polygon":
            if len(c) >= 6 and item.opts.get("fill", "black") != "" and _in_polygon(x, y, c):
                return 0.0
            pts = c + c[:2]
            d = min(_seg_dist(x, y, pts[i], pts[i + 1], pts[i + 2], pts[i + 3]) for i in range(0, len(pts) - 3, 2))
            return max(0.0, d - width / 2)
        b = self._item_bbox(item)
        if not b:
            return float("inf")
        if item.type in ("rectangle", "oval", "arc") and item.opts.get("fill", "") == "":
            # Only the outline counts for an unfilled shape.
            inner = min(abs(x - b[0]), abs(x - b[2]), abs(y - b[1]), abs(y - b[3]))
            if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
                return max(0.0, inner - width / 2)
        if item.type == "oval" and item.opts.get("fill", "") != "":
            cx, cy = (c[0] + c[2]) / 2, (c[1] + c[3]) / 2
            rx, ry = abs(c[2] - c[0]) / 2 or 1, abs(c[3] - c[1]) / 2 or 1
            k = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
            return 0.0 if k <= 1 else (math.sqrt(k) - 1) * min(rx, ry)
        dx = max(b[0] - x, 0, x - b[2])
        dy = max(b[1] - y, 0, y - b[3])
        return math.hypot(dx, dy)

    # -- item bindings

    def tag_bind(self, tagOrId, sequence=None, func=None, add=None):
        key_tag = int(tagOrId) if isinstance(tagOrId, int) or str(tagOrId).isdigit() else str(tagOrId)
        table = self._item_bindings.setdefault(key_tag, {})
        if sequence is None:
            return tuple(self._app._sequence_text(k) for k in table)
        key = _parse_sequence(sequence)
        if func is None:
            return table[key][0][1] if table.get(key) else ""
        funcid = f"{id(func)}{getattr(func, '__name__', 'lambda')}"
        if add and str(add).startswith("+"):
            table.setdefault(key, []).append((funcid, func))
        else:
            table[key] = [(funcid, func)]
        if key[0] in ("ButtonPress", "ButtonRelease", "Motion") and not self._app.touch_enabled:
            self._app.touch_enabled = True
            self._app.send({"op": "touch", "on": True})
        return funcid

    def tag_unbind(self, tagOrId, sequence, funcid=None):
        key_tag = int(tagOrId) if isinstance(tagOrId, int) or str(tagOrId).isdigit() else str(tagOrId)
        table = self._item_bindings.get(key_tag)
        if not table:
            return
        key = _parse_sequence(sequence)
        if funcid is None:
            table.pop(key, None)
        else:
            table[key] = [b for b in table.get(key, []) if b[0] != funcid]

    def _item_at(self, x, y):
        halo = 8.0  # fingers are less precise than mice
        best = None
        for i in reversed(self._order):
            if self._items[i].opts.get("state") in ("hidden", "disabled"):
                continue
            if self._distance(self._items[i], x, y) <= halo:
                best = i
                break
        return best

    def _item_event(self, etype, event, state, count):
        x = self.canvasx(event.x)
        y = self.canvasy(event.y)
        pointer = getattr(event, "pointer", 0)
        if etype == "ButtonPress":
            self._current = self._item_at(x, y)
            self._pressed_items[pointer] = self._current
            item_id = self._current
        elif etype == "ButtonRelease":
            item_id = self._pressed_items.pop(pointer, None)
        else:
            item_id = self._pressed_items.get(pointer)
        if item_id is None or item_id not in self._items or not self._item_bindings:
            return
        detail = 1 if etype in ("ButtonPress", "ButtonRelease") else None
        item = self._items[item_id]
        event.widget = self
        for tag in [item_id] + list(item.tags) + ["all"]:
            table = self._item_bindings.get(tag)
            if not table:
                continue
            best = None
            best_rank = None
            for key, funcs in table.items():
                ktype, kdetail, kmods, kcount = key
                if ktype != etype or not funcs or (kdetail is not None and kdetail != detail) or kcount > count:
                    continue
                if kmods & ~state & ~_BUTTON_MASK:
                    continue
                if kmods & _BUTTON_MASK and not (state & kmods & _BUTTON_MASK):
                    continue
                rank = (kcount, kdetail is not None, _bits(kmods))
                if best_rank is None or rank > best_rank:
                    best, best_rank = funcs, rank
            if best:
                for _, func in list(best):
                    self._app.call(func, event)

    # -- text items

    def dchars(self, tagOrId, first, last=None):
        for i in self._find(tagOrId):
            item = self._items[i]
            if item.type == "text":
                text = str(item.opts.get("text", ""))
                a = len(text) if first == "end" else int(first)
                b = a if last is None else (len(text) - 1 if last == "end" else int(last))
                self.itemconfigure(i, text=text[:a] + text[b + 1:])

    def insert(self, tagOrId, beforeThis, string):
        for i in self._find(tagOrId):
            item = self._items[i]
            if item.type == "text":
                text = str(item.opts.get("text", ""))
                k = len(text) if beforeThis in ("end", "insert") else int(beforeThis)
                self.itemconfigure(i, text=text[:k] + str(string) + text[k:])

    def index(self, tagOrId, index):
        ids = self._find(tagOrId)
        if not ids:
            return 0
        text = str(self._items[ids[0]].opts.get("text", ""))
        return len(text) if index in ("end", "insert") else int(index)

    def icursor(self, *args):
        pass

    def focus(self, *args):
        return ""

    def select_adjust(self, tagOrId, index):
        pass

    def select_clear(self):
        pass

    def select_from(self, tagOrId, index):
        pass

    def select_item(self):
        return None

    def select_to(self, tagOrId, index):
        pass

    def postscript(self, cnf={}, **kw):
        raise TclError("Canvas.postscript is not supported in Andopy")

    def tag_has(self, tagName, tagOrId):
        return any(tagName in self._items[i].tags for i in self._find(tagOrId))


# --------------------------------------------------------------------------- menus


class Menu(Widget):
    """A menu: shown as the window's menu bar (config(menu=...)) or as a popup."""

    _kind = None
    _class = "Menu"
    _defaults = {"tearoff": 1, "background": "#ffffff", "foreground": "#000000", "font": "TkMenuFont",
                 "activebackground": "#0078d7", "activeforeground": "#ffffff", "postcommand": "",
                 "tearoffcommand": "", "title": "", "type": "normal", "selectcolor": "#000000",
                 "relief": "flat", "borderwidth": 1}

    def __init__(self, master=None, cnf={}, **kw):
        self._entries = []
        self._owners = weakref.WeakSet()
        self._parents = weakref.WeakSet()
        Widget.__init__(self, master, "menu", cnf, kw)
        tearoff = self._opts.get("tearoff", 1)
        if getboolean(tearoff) if isinstance(tearoff, str) else tearoff:
            self._entries.append({"type": "tearoff"})

    def _wire(self, opts):
        return {}

    def _changed(self):
        for owner in list(self._owners):
            if owner._alive:
                owner._send_menubar()
        for parent in list(self._parents):
            parent._changed()

    def _wire_items(self):
        out = []
        for e in self._entries:
            kind = e["type"]
            if kind == "tearoff":
                continue
            item = {"k": kind, "l": str(e.get("label", "")), "e": str(e.get("state", "normal")) != "disabled"}
            if kind == "cascade" and isinstance(e.get("menu"), Menu):
                item["m"] = e["menu"]._wire_items_with_tearoff()
            if kind in ("checkbutton", "radiobutton"):
                item["c"] = self._entry_checked(e)
            out.append(item)
        return out

    def _wire_items_with_tearoff(self):
        # Keep Tk's indices (a tearoff entry is index 0) so paths map straight back to entries.
        return [{"k": "tearoff"} if e["type"] == "tearoff" else item
                for e, item in zip(self._entries, self._wire_all())]

    def _wire_all(self):
        out = []
        for e in self._entries:
            kind = e["type"]
            item = {"k": kind, "l": str(e.get("label", "")), "e": str(e.get("state", "normal")) != "disabled"}
            if kind == "cascade" and isinstance(e.get("menu"), Menu):
                item["m"] = e["menu"]._wire_items_with_tearoff()
            if kind in ("checkbutton", "radiobutton"):
                item["c"] = self._entry_checked(e)
            out.append(item)
        return out

    def _entry_checked(self, e):
        var = e.get("variable")
        if isinstance(var, str):
            var = _variables.get(var)
        if not isinstance(var, Variable):
            return False
        if e["type"] == "checkbutton":
            return _var_text(var) == str(e.get("onvalue", 1))
        return _var_text(var) == str(e.get("value", e.get("label", "")))

    def _invoke_path(self, path):
        # Menu bar paths skip tearoff entries at the top level; nested paths keep Tk's indices.
        entries = [e for e in self._entries if e["type"] != "tearoff"]
        if not path or path[0] >= len(entries):
            return
        e = entries[path[0]]
        if len(path) > 1 and isinstance(e.get("menu"), Menu):
            e["menu"]._invoke_index_path(path[1:])
        else:
            self._invoke_entry(e)

    def _invoke_index_path(self, path):
        if not path or path[0] >= len(self._entries):
            return
        e = self._entries[path[0]]
        if len(path) > 1 and isinstance(e.get("menu"), Menu):
            e["menu"]._invoke_index_path(path[1:])
        else:
            self._invoke_entry(e)

    def _invoke_entry(self, e):
        if str(e.get("state", "normal")) == "disabled":
            return None
        var = e.get("variable")
        if isinstance(var, str):
            var = _variables.get(var)
        if e["type"] == "checkbutton" and isinstance(var, Variable):
            on = str(e.get("onvalue", 1))
            var.set(e.get("offvalue", 0) if _var_text(var) == on else e.get("onvalue", 1))
            self._changed()
        elif e["type"] == "radiobutton" and isinstance(var, Variable):
            var.set(e.get("value", e.get("label", "")))
            self._changed()
        command = e.get("command")
        if callable(command):
            return self._app.call(command)
        return None

    def _entry_index(self, index):
        if isinstance(index, int):
            return index
        s = str(index)
        if s in ("end", "last"):
            return len(self._entries) - 1
        if s in ("active", "none"):
            return None
        if s.isdigit():
            return int(s)
        if s.startswith("@"):
            return None
        for i, e in enumerate(self._entries):
            if str(e.get("label", "")) == s:
                return i
        for i, e in enumerate(self._entries):
            if re.fullmatch(s.replace("*", ".*"), str(e.get("label", ""))):
                return i
        raise TclError(f'bad menu entry index "{index}"')

    def _make_entry(self, itemType, cnf, kw):
        e = {"type": itemType}
        for source in (cnf or {}, kw):
            for k, v in source.items():
                e[_norm(k)] = v
        if itemType == "cascade" and isinstance(e.get("menu"), Menu):
            e["menu"]._parents.add(self)
        var = e.get("variable")
        if itemType == "checkbutton" and var is None:
            e["variable"] = var = IntVar()
        if isinstance(var, Variable):
            var._widgets.add(self)
        return e

    def _var_changed(self, var):
        self._changed()

    def add(self, itemType, cnf={}, **kw):
        self._entries.append(self._make_entry(itemType, cnf, kw))
        self._changed()

    def add_cascade(self, cnf={}, **kw):
        self.add("cascade", cnf or {}, **kw)

    def add_checkbutton(self, cnf={}, **kw):
        self.add("checkbutton", cnf or {}, **kw)

    def add_command(self, cnf={}, **kw):
        self.add("command", cnf or {}, **kw)

    def add_radiobutton(self, cnf={}, **kw):
        self.add("radiobutton", cnf or {}, **kw)

    def add_separator(self, cnf={}, **kw):
        self.add("separator", cnf or {}, **kw)

    def insert(self, index, itemType, cnf={}, **kw):
        i = self._entry_index(index)
        i = len(self._entries) if i is None else i
        self._entries.insert(i, self._make_entry(itemType, cnf, kw))
        self._changed()

    def insert_cascade(self, index, cnf={}, **kw):
        self.insert(index, "cascade", cnf, **kw)

    def insert_checkbutton(self, index, cnf={}, **kw):
        self.insert(index, "checkbutton", cnf, **kw)

    def insert_command(self, index, cnf={}, **kw):
        self.insert(index, "command", cnf, **kw)

    def insert_radiobutton(self, index, cnf={}, **kw):
        self.insert(index, "radiobutton", cnf, **kw)

    def insert_separator(self, index, cnf={}, **kw):
        self.insert(index, "separator", cnf, **kw)

    def delete(self, index1, index2=None):
        a = self._entry_index(index1)
        b = a if index2 is None else self._entry_index(index2)
        if a is None or b is None:
            return
        del self._entries[a:b + 1]
        self._changed()

    def entrycget(self, index, option):
        i = self._entry_index(index)
        return self._entries[i].get(_norm(option), "") if i is not None else ""

    def entryconfigure(self, index, cnf=None, **kw):
        i = self._entry_index(index)
        if i is None:
            return None
        if cnf is None and not kw:
            return {k: (k, "", "", "", v) for k, v in self._entries[i].items()}
        for source in (cnf or {}, kw):
            for k, v in source.items():
                self._entries[i][_norm(k)] = v
        self._changed()

    entryconfig = entryconfigure

    def index(self, index):
        i = self._entry_index(index)
        return i if i is not None and i >= 0 else None

    def invoke(self, index):
        i = self._entry_index(index)
        if i is None:
            return ""
        return self._invoke_entry(self._entries[i])

    def type(self, index):
        i = self._entry_index(index)
        return self._entries[i]["type"] if i is not None else None

    def post(self, x, y):
        self._popup(x, y)

    def tk_popup(self, x, y, entry=""):
        self._popup(x, y)

    def _popup(self, x, y):
        post = self._opts.get("postcommand")
        if callable(post):
            post()
        answer = self._app.request({"q": "popup", "x": float(x), "y": float(y),
                                    "items": self._wire_items_with_tearoff()})
        path = answer.get("v")
        if path:
            self._invoke_index_path(list(path))

    def unpost(self):
        pass

    def activate(self, index):
        pass

    def xposition(self, index):
        return 0

    def yposition(self, index):
        return 0

    def tk_bindForTraversal(self):
        pass


class Menubutton(Label):
    _kind = "button"
    _class = "Menubutton"
    _defaults = dict(Button._defaults, menu="", direction="below", indicatoron=0)

    def __init__(self, master=None, cnf={}, **kw):
        Widget.__init__(self, master, "menubutton", cnf, kw)

    def _on_cmd(self, value=None):
        menu = self._opts.get("menu")
        if isinstance(menu, str) and menu:
            menu = self.nametowidget(menu)
        if isinstance(menu, Menu):
            g = self._geometry()
            menu._popup(g.get("rx", 0), g.get("ry", 0) + g.get("h", 0))


class _setit:
    """Internal class. It wraps the command in the widget OptionMenu."""

    def __init__(self, var, value, callback=None):
        self.__value = value
        self.__var = var
        self.__callback = callback

    def __call__(self, *args):
        self.__var.set(self.__value)
        if self.__callback is not None:
            self.__callback(self.__value, *args)


class OptionMenu(Menubutton):
    """A button that shows a variable's value and lets the user pick another from a menu."""

    def __init__(self, master, variable, value, *values, **kwargs):
        kw = {"textvariable": variable, "indicatoron": 1, "anchor": "c"}
        Widget.__init__(self, master, "menubutton", kw)
        self.widgetName = "tk_optionMenu"
        menu = self.__menu = Menu(self, name="menu", tearoff=0)
        self.menuname = menu._w
        callback = kwargs.get("command")
        if "command" in kwargs:
            del kwargs["command"]
        if kwargs:
            raise TclError("unknown option -" + next(iter(kwargs)))
        menu.add_command(label=value, command=_setit(variable, value, callback))
        for v in values:
            menu.add_command(label=v, command=_setit(variable, v, callback))
        self._opts["menu"] = menu

    def __getitem__(self, name):
        if name == "menu":
            return self.__menu
        return Widget.cget(self, name)

    def destroy(self):
        Menubutton.destroy(self)
        self.__menu = None


class PanedWindow(Widget):
    """Panes side by side (or stacked). The sashes can't be dragged yet."""

    _kind = "frame"
    _class = "Panedwindow"
    _defaults = {"orient": "horizontal", "background": "#f0f0f0", "borderwidth": 0, "relief": "flat",
                 "sashwidth": 3, "showhandle": 0, "width": 0, "height": 0, "sashrelief": "flat",
                 "handlesize": 8, "opaqueresize": 1, "proxybackground": "", "sashpad": 0}

    def __init__(self, master=None, cnf={}, **kw):
        self._panes = []
        Widget.__init__(self, master, "panedwindow", cnf, kw)

    def add(self, child, **kw):
        self._panes.append(child)
        side = "left" if str(self._opts.get("orient", "horizontal")) == "horizontal" else "top"
        child.pack(in_=self, side=side, fill="both", expand=1)

    def remove(self, child):
        if child in self._panes:
            self._panes.remove(child)
        child.pack_forget()

    forget = remove

    def panes(self):
        return tuple(self._panes)

    def paneconfigure(self, tagOrId, cnf=None, **kw):
        return {}

    paneconfig = paneconfigure

    def panecget(self, child, option):
        return ""

    def sash_coord(self, index):
        return (0, 0)

    def sash_place(self, index, x, y):
        pass

    def identify(self, x, y):
        return ""

    def proxy_coord(self):
        return (0, 0)

    def proxy_forget(self):
        pass

    def proxy_place(self, x, y):
        pass


# --------------------------------------------------------------------------- images

_images = weakref.WeakValueDictionary()
_image_count = 0


def _image_id(value):
    if value is None or value == "":
        return 0
    if isinstance(value, Image):
        return value._id
    if isinstance(value, (tuple, list)):
        return _image_id(value[0]) if value else 0
    img = _images.get(str(value))
    if img is None:
        raise TclError(f'image "{value}" doesn\'t exist')
    return img._id


class Image:
    """Base class for images."""

    _last_id = 0

    def __init__(self, imgtype, name=None, cnf={}, master=None, **kw):
        global _image_count
        if master is None:
            master = _get_default_root("create image")
        self._app = master._app
        self.tk = getattr(master, "tk", None)
        if not name:
            _image_count += 1
            name = "pyimage%r" % _image_count
        self.name = name
        self._id = self._app.conn.new_id()
        self._w = self._h = 0
        self._options = {}
        _images[name] = self

    def __str__(self):
        return self.name

    def __del__(self):
        try:
            if self._id and _app_instance is not None:
                _app_instance.send({"op": "imgdel", "id": self._id})
        except Exception:
            pass

    def __setitem__(self, key, value):
        self.configure(**{key: value})

    def __getitem__(self, key):
        return self.cget(key)

    def configure(self, **kw):
        self._options.update(kw)

    config = configure

    def cget(self, option):
        return self._options.get(option, "")

    def height(self):
        return self._h

    def width(self):
        return self._w

    def type(self):
        return "image"


def _image_size(head):
    """(width, height) from the first bytes of a PPM/PGM/PAM or PNG image, or None."""
    if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
        return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    if head[:1] != b"P" or head[1:2] not in (b"2", b"3", b"5", b"6", b"7"):
        return None
    tokens = []
    for line in head[2:].split(b"\n"):
        line = line.split(b"#", 1)[0]
        if head[1:2] == b"7":
            parts = line.split()
            if len(parts) >= 2 and parts[0] in (b"WIDTH", b"HEIGHT"):
                tokens.append((parts[0], int(parts[1])))
            if parts[:1] == [b"ENDHDR"]:
                break
        else:
            tokens.extend(line.split())
            if len(tokens) >= 2:
                break
    try:
        if head[1:2] == b"7":
            d = dict(tokens)
            return d[b"WIDTH"], d[b"HEIGHT"]
        return int(tokens[0]), int(tokens[1])
    except (KeyError, IndexError, ValueError):
        return None


class PhotoImage(Image):
    """A picture: loaded from a PNG, GIF, JPEG or PPM/PGM/PAM file or data, or drawn pixel by pixel.

    Andopy additions: ``configure(data=...)`` swaps the picture in place, cheaply enough for
    animation frames; ``chroma_key(color)`` makes one color see-through; pixels can carry alpha
    ("#RRGGBBAA", (r, g, b, a), or a PAM image with an alpha channel)."""

    def __init__(self, name=None, cnf={}, master=None, **kw):
        Image.__init__(self, "photo", name, cnf, master)
        opts = dict(cnf or {})
        opts.update(kw)
        self._options = opts
        q = {"q": "imgnew", "id": self._id}
        if not self._source(q, opts.get("file"), opts.get("data")):
            q["w"] = int(opts.get("width", 0) or 0)
            q["h"] = int(opts.get("height", 0) or 0)
        answer = self._app.request(q)
        if "error" in answer:
            raise TclError(answer["error"])
        self._w = int(answer.get("w", 0))
        self._h = int(answer.get("h", 0))

    @staticmethod
    def _source(q, file, data):
        """Put file= or data= into a message; returns the first bytes of the picture, or None."""
        import base64
        if file:
            path = os.path.abspath(os.fspath(file))
            if not os.path.exists(path):
                raise TclError(f'couldn\'t open "{file}": no such file or directory')
            q["file"] = path
            with open(path, "rb") as f:
                return f.read(512) or b" "
        if data is not None and len(data):
            if isinstance(data, str):
                q["data"] = data
                try:
                    return base64.b64decode(data[:684] + "=" * (-len(data[:684]) % 4)) or b" "
                except Exception:
                    return b" "
            raw = bytes(data)
            q["data"] = base64.b64encode(raw).decode("ascii")
            return raw[:512] or b" "
        return None

    def configure(self, **kw):
        """Change options; file= or data= replaces the picture in place (items showing it update)."""
        file, data = kw.get("file"), kw.get("data")
        self._options.update(kw)
        if not file and data is None:
            return
        msg = {"op": "imgload", "id": self._id}
        head = self._source(msg, file, data)
        size = _image_size(head) if head else None
        if size is None:
            msg["q"] = msg.pop("op")
            answer = self._app.request(msg)
            if "error" in answer:
                raise TclError(answer["error"])
            size = (int(answer.get("w", 0)), int(answer.get("h", 0)))
        else:
            self._app.send(msg)
        self._w, self._h = size

    config = configure

    def chroma_key(self, color=None, tolerance=0):
        """Andopy extension: make every pixel of this color see-through, now and after each reload.

        tolerance (0-255) also clears colors that close on each channel. chroma_key(None) turns it off
        for later loads."""
        self._app.send({"op": "imgchroma", "id": self._id, "c": None if color in (None, "") else _rgb(color),
                        "tol": int(tolerance)})

    def type(self):
        return "photo"

    def blank(self):
        self._app.send({"op": "imgblank", "id": self._id})

    def _copy(self, zx=1, zy=1, sx=1, sy=1):
        img = PhotoImage.__new__(PhotoImage)
        Image.__init__(img, "photo", None, {}, _default_root or self._app_root())
        answer = self._app.request({"q": "imgcopy", "id": img._id, "src": self._id,
                                    "zx": zx, "zy": zy, "sx": sx, "sy": sy})
        img._w = int(answer.get("w", 0))
        img._h = int(answer.get("h", 0))
        img._options = {}
        return img

    def _app_root(self):
        return _get_default_root()

    def copy(self, *, from_coords=None, zoom=None, subsample=None):
        return self._copy()

    def zoom(self, x, y=""):
        y = x if y == "" else y
        return self._copy(zx=int(x), zy=int(y))

    def subsample(self, x, y=""):
        y = x if y == "" else y
        return self._copy(sx=int(x), sy=int(y))

    def _pixel(self, x, y):
        answer = self._app.request({"q": "imgget", "id": self._id, "x": int(x), "y": int(y)})
        if "error" in answer:
            raise TclError(answer["error"])
        return int(answer.get("c", 0)) & 0xFFFFFFFF

    def get(self, x, y):
        c = self._pixel(x, y)
        return ((c >> 16) & 255, (c >> 8) & 255, c & 255)

    def put(self, data, to=None):
        rows = self._parse_rows(data)
        if not rows:
            return
        if to is None:
            x, y = 0, 0
            region = None
        else:
            to = _flatten([to])
            x, y = int(to[0]), int(to[1])
            region = (int(to[2]), int(to[3])) if len(to) >= 4 else None
        if region is not None and len(rows) == 1 and len(rows[0]) == 1:
            self._app.send({"op": "imgput", "id": self._id, "x": x, "y": y, "rows": rows,
                            "fw": region[0] - x, "fh": region[1] - y})
            self._w = max(self._w, region[0])
            self._h = max(self._h, region[1])
            return
        if region is not None:
            # Tile the data over the region.
            w, h = region[0] - x, region[1] - y
            rows = [[rows[r % len(rows)][c % len(rows[r % len(rows)])] for c in range(w)] for r in range(h)]
        self._app.send({"op": "imgput", "id": self._id, "x": x, "y": y, "rows": rows})
        self._w = max(self._w, x + max(len(r) for r in rows))
        self._h = max(self._h, y + len(rows))

    @staticmethod
    def _parse_rows(data):
        if isinstance(data, str):
            s = data.strip()
            if s.startswith("{"):
                rows = [_tcl_split(r) for r in _tcl_split(s)]
            else:
                rows = [s.split()]
        else:
            rows = []
            for row in data:
                if isinstance(row, str):
                    r = row.strip()
                    rows.append(_tcl_split(r[1:-1]) if r.startswith("{") else r.split())
                else:
                    rows.append([c if isinstance(c, (tuple, list)) else str(c) for c in row])
        return [[_argb(c) if c not in ("", "{}") else 0 for c in row] for row in rows if row]

    def write(self, filename, format=None, from_coords=None):
        self._app.request({"q": "imgwrite", "id": self._id, "path": os.path.abspath(os.fspath(filename)),
                           "format": str(format or os.path.splitext(str(filename))[1])})

    def data(self, format=None, *, from_coords=None, zoom=None, subsample=None, background=None,
             grayscale=False):
        raise TclError("PhotoImage.data() is not supported in Andopy yet")

    def transparency_get(self, x, y):
        return (self._pixel(x, y) >> 24) == 0

    def transparency_set(self, x, y, boolean):
        self._app.send({"op": "imgtrans", "id": self._id, "x": int(x), "y": int(y), "on": bool(boolean)})

    def read(self, filename, format=None, *, from_coords=None, to=None, shrink=False):
        raise TclError("PhotoImage.read() is not supported in Andopy yet")


class BitmapImage(Image):
    """X11 bitmaps aren't supported; this image stays empty."""

    def __init__(self, name=None, cnf={}, master=None, **kw):
        Image.__init__(self, "bitmap", name, cnf, master)

    def type(self):
        return "bitmap"


def _test():
    root = Tk()
    text = "This is Tcl/Tk %s" % TclVersion
    text += "\nThis should be a cedilla: \xe7"
    label = Label(root, text=text)
    label.pack()
    test = Button(root, text="Click me!", command=lambda root=root: root.test.configure(text="[%s]" % root.test["text"]))
    test.pack()
    root.test = test
    quit = Button(root, text="QUIT", command=root.destroy)
    quit.pack()
    root.mainloop()


if __name__ == "__main__":
    _test()
