"""tkinter.ttk for Andopy: the themed widgets, drawn with the same Android widgets as tkinter.

Styles set with ttk.Style().configure() apply their font, colors and padding.
Treeview isn't available yet.
"""

import tkinter
from tkinter import (TclError, Widget as _TkWidget, _norm, _var_text, _set_var_quiet, _variables,
                     Variable, StringVar, DoubleVar)

__all__ = ["Button", "Checkbutton", "Combobox", "Entry", "Frame", "Label", "Labelframe", "LabelFrame",
           "Menubutton", "Notebook", "Panedwindow", "PanedWindow", "Progressbar", "Radiobutton",
           "Scale", "Scrollbar", "Separator", "Sizegrip", "Spinbox", "Style", "Treeview",
           "LabeledScale", "OptionMenu", "tclobjs_to_py", "setup_master"]

__version__ = "0.3.1"

_styles = {".": {}}


def tclobjs_to_py(adict):
    return dict(adict)


def setup_master(master=None):
    if master is None:
        master = tkinter._get_default_root()
    return master


class Style:
    """Theme styles. configure() and lookup() work; layouts and elements are not supported."""

    _name = "ttk::style"

    def __init__(self, master=None):
        self.master = setup_master(master)
        self.tk = getattr(self.master, "tk", None)

    def configure(self, style, query_opt=None, **kw):
        opts = _styles.setdefault(style, {})
        if query_opt is not None:
            return opts.get(query_opt.lstrip("-"))
        if not kw:
            return dict(opts)
        opts.update({_norm(k): v for k, v in kw.items()})
        app = tkinter._app_instance
        if app is not None:
            for w in list(app.ttk_widgets):
                if w._alive:
                    w._restyle()
        return None

    def map(self, style, query_opt=None, **kw):
        return {} if query_opt is None else []

    def lookup(self, style, option, state=None, default=None):
        option = _norm(option)
        for name in (style, style.split(".")[-1], "."):
            if option in _styles.get(name, {}):
                return _styles[name][option]
        return default if default is not None else ""

    def layout(self, style, layoutspec=None):
        return []

    def element_create(self, elementname, etype, *args, **kw):
        pass

    def element_names(self):
        return ()

    def element_options(self, elementname):
        return ()

    def theme_create(self, themename, parent=None, settings=None):
        pass

    def theme_settings(self, themename, settings):
        pass

    def theme_names(self):
        return ("andopy", "default", "clam", "alt", "classic")

    def theme_use(self, themename=None):
        return "andopy" if themename is None else None


class _Themed:
    """Mixin for ttk widgets: style options and the state() / instate() methods."""

    _style_class = "TWidget"

    def _ttk_init(self):
        self._states = set()
        self._app.ttk_widgets.add(self)

    def _style_name(self):
        return str(self._opts.get("style", "") or self._style_class)

    def _style_opts(self):
        name = self._style_name()
        merged = dict(_styles.get(".", {}))
        base = name.split(".")[-1]
        merged.update(_styles.get(base, {}))
        merged.update(_styles.get(name, {}))
        out = {}
        for k in ("font", "foreground", "background", "padding", "relief", "borderwidth", "anchor", "justify"):
            if k in merged and k not in self._opts:
                out[k] = merged[k]
        if "padding" in out:
            pad = tkinter._pad_pair(out.pop("padding"))
            out["padx"], out["pady"] = pad[0], pad[1]
        return out

    def _restyle(self):
        wire = self._wire(self._style_opts())
        if wire:
            self._app.send({"op": "cfg", "id": self._id, "o": wire})

    def _initial_wire(self):
        return self._style_opts()

    def state(self, statespec=None):
        if statespec is None:
            return tuple(sorted(self._states))
        old = tuple(sorted(self._states))
        for s in ([statespec] if isinstance(statespec, str) else statespec):
            for word in str(s).split():
                if word.startswith("!"):
                    self._states.discard(word[1:])
                else:
                    self._states.add(word)
        if "disabled" in self._states:
            tkinter.Misc._apply(self, {"state": "disabled"})
        elif "readonly" in self._states:
            tkinter.Misc._apply(self, {"state": "readonly"})
        else:
            tkinter.Misc._apply(self, {"state": "normal"})
        return old

    def instate(self, statespec, callback=None, *args, **kw):
        want = statespec.split() if isinstance(statespec, str) else list(statespec)
        ok = all((w[1:] not in self._states) if w.startswith("!") else (w in self._states) for w in want)
        if ok and callback is not None:
            return callback(*args, **kw)
        return ok

    def identify(self, x, y):
        return ""

    def _options_changed(self, opts):
        super()._options_changed(opts)
        if "state" in opts:
            self._states.discard("disabled")
            self._states.discard("readonly")
            if str(opts["state"]) in ("disabled", "readonly"):
                self._states.add(str(opts["state"]))


def _themed(base, style_class, kind_name=None, defaults=None):
    """Makes a ttk class from a tkinter class."""

    def __init__(self, master=None, **kw):
        self._states = set()
        base.__init__(self, master, {}, **kw)
        self._ttk_init()

    attrs = {"__init__": __init__, "_style_class": style_class}
    if defaults:
        attrs["_defaults"] = dict(base._defaults, **defaults)
    return type(kind_name or base.__name__, (_Themed, base), attrs)


Frame = _themed(tkinter.Frame, "TFrame")
Label = _themed(tkinter.Label, "TLabel", defaults={"background": "#f0f0f0"})
Button = _themed(tkinter.Button, "TButton", defaults={"width": 0})
Checkbutton = _themed(tkinter.Checkbutton, "TCheckbutton")
Radiobutton = _themed(tkinter.Radiobutton, "TRadiobutton")
Entry = _themed(tkinter.Entry, "TEntry")
Scale = _themed(tkinter.Scale, "TScale", defaults={"orient": "horizontal", "showvalue": 0})
Scrollbar = _themed(tkinter.Scrollbar, "TScrollbar")
Menubutton = _themed(tkinter.Menubutton, "TMenubutton")
Labelframe = LabelFrame = _themed(tkinter.LabelFrame, "TLabelframe", "Labelframe")
Panedwindow = PanedWindow = _themed(tkinter.PanedWindow, "TPanedwindow", "Panedwindow")
Spinbox = _themed(tkinter.Spinbox, "TSpinbox")


def _scale_init(self, master=None, **kw):
    kw.setdefault("orient", "horizontal")
    if "showvalue" not in kw:
        kw["showvalue"] = 0
    self._states = set()
    tkinter.Scale.__init__(self, master, {}, **kw)
    self._ttk_init()


Scale.__init__ = _scale_init


class Combobox(_Themed, tkinter._EntryBase):
    """An entry with a drop-down list of values."""

    _kind = "combobox"
    _class = "TCombobox"
    _style_class = "TCombobox"
    _defaults = dict(tkinter.Entry._defaults, values="", height=10, postcommand="", state="normal")

    def __init__(self, master=None, **kw):
        self._text = ""
        self._states = set()
        tkinter.Widget.__init__(self, master, "ttk::combobox", {}, kw)
        self._ttk_init()

    def _values(self):
        values = self._opts.get("values", "")
        if isinstance(values, str):
            return tkinter._tcl_split(values) if values else []
        return [str(v) for v in values]

    def _wire(self, opts):
        out = super()._wire(opts)
        if "values" in opts:
            out["values"] = self._values()
        return out

    def _on_combo(self, index):
        values = self._values()
        if 0 <= index < len(values):
            self._set_text(values[index])
            self._app.fire_virtual(self, "<<ComboboxSelected>>")

    def current(self, newindex=None):
        values = self._values()
        if newindex is None:
            try:
                return values.index(self._text)
            except ValueError:
                return -1
        self._set_text(values[int(newindex)])

    def set(self, value):
        self._set_text(str(value))


class Progressbar(_Themed, _TkWidget):
    """A progress bar (determinate or indeterminate)."""

    _kind = "progressbar"
    _class = "TProgressbar"
    _style_class = "Horizontal.TProgressbar"
    _defaults = {"orient": "horizontal", "length": 100, "mode": "determinate", "maximum": 100,
                 "value": 0.0, "variable": "", "phase": 0}

    def __init__(self, master=None, **kw):
        self._value = 0.0
        self._timer = None
        self._states = set()
        _TkWidget.__init__(self, master, "ttk::progressbar", {}, kw)
        self._ttk_init()

    def _options_changed(self, opts):
        super()._options_changed(opts)
        if "variable" in opts:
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
        if "value" in opts:
            self._value = float(opts["value"])

    def _wire(self, opts):
        out = super()._wire(opts)
        if "maximum" in opts:
            out["maximum"] = float(opts["maximum"])
        if "mode" in opts:
            out["mode"] = str(opts["mode"])
        out["value"] = self._value
        return out

    def _var_changed(self, var):
        try:
            self._value = float(var._raw())
        except (TypeError, ValueError):
            return
        self._app.send({"op": "cfg", "id": self._id, "o": {"value": self._value}})

    def cget(self, key):
        if _norm(key) == "value":
            return self._value
        return super().cget(key)

    __getitem__ = cget

    def step(self, amount=None):
        amount = 1.0 if amount is None else float(amount)
        maximum = float(self._opts.get("maximum", 100))
        self._value = (self._value + amount) % maximum if maximum else 0.0
        if getattr(self, "_var", None) is not None:
            _set_var_quiet(self._var, self._value, self)
        self._app.send({"op": "cfg", "id": self._id, "o": {"value": self._value}})

    def start(self, interval=None):
        if str(self._opts.get("mode", "determinate")) == "indeterminate":
            return
        self.stop()
        ms = int(interval or 50)

        def tick():
            self.step()
            self._timer = self.after(ms, tick)

        self._timer = self.after(ms, tick)

    def stop(self):
        if self._timer:
            self.after_cancel(self._timer)
            self._timer = None


class Separator(_Themed, _TkWidget):
    _kind = "separator"
    _class = "TSeparator"
    _style_class = "TSeparator"
    _defaults = {"orient": "horizontal"}

    def __init__(self, master=None, **kw):
        self._states = set()
        _TkWidget.__init__(self, master, "ttk::separator", {}, kw)
        self._ttk_init()


class Sizegrip(_Themed, _TkWidget):
    _kind = "scrollbar"
    _class = "TSizegrip"
    _defaults = {}

    def __init__(self, master=None, **kw):
        self._states = set()
        _TkWidget.__init__(self, master, "ttk::sizegrip", {}, kw)
        self._ttk_init()


class Notebook(_Themed, _TkWidget):
    """Tabs, each showing one child widget."""

    _kind = "notebook"
    _class = "TNotebook"
    _style_class = "TNotebook"
    _defaults = {"width": 0, "height": 0, "padding": 0}

    def __init__(self, master=None, **kw):
        self._tabs = []          # dicts: widget, text, state, ...
        self._selected = None
        self._states = set()
        _TkWidget.__init__(self, master, "ttk::notebook", {}, kw)
        self._ttk_init()

    def _send_tabs(self):
        sel = self._index_of(self._selected) if self._selected is not None else 0
        self._app.send({"op": "cfg", "id": self._id, "o": {
            "tabs": [{"id": t["widget"]._id, "text": str(t.get("text", "")), "state": str(t.get("state", "normal"))}
                     for t in self._tabs],
            "sel": max(0, sel),
        }})

    def _index_of(self, tab_id):
        if isinstance(tab_id, int):
            return tab_id
        if tab_id == "end":
            return len(self._tabs)
        if tab_id == "current":
            return self._index_of(self._selected) if self._selected is not None else -1
        for i, t in enumerate(self._tabs):
            if t["widget"] is tab_id or str(t["widget"]) == str(tab_id):
                return i
        raise TclError(f'can\'t find tab "{tab_id}"')

    def add(self, child, **kw):
        for t in self._tabs:
            if t["widget"] is child:
                t.update(kw)
                self._send_tabs()
                return
        child._forget_manager()
        self._tabs.append(dict(kw, widget=child))
        if self._selected is None:
            self._selected = child
        self._send_tabs()

    def insert(self, pos, child, **kw):
        i = self._index_of(pos)
        self._tabs.insert(i, dict(kw, widget=child))
        if self._selected is None:
            self._selected = child
        self._send_tabs()

    def forget(self, tab_id):
        i = self._index_of(tab_id)
        t = self._tabs.pop(i)
        if self._selected is t["widget"]:
            self._selected = self._tabs[0]["widget"] if self._tabs else None
        self._send_tabs()

    def hide(self, tab_id):
        self._tabs[self._index_of(tab_id)]["state"] = "hidden"
        self._send_tabs()

    def select(self, tab_id=None):
        if tab_id is None:
            return str(self._selected) if self._selected is not None else ""
        i = self._index_of(tab_id)
        self._selected = self._tabs[i]["widget"]
        self._send_tabs()
        self._app.fire_virtual(self, "<<NotebookTabChanged>>")

    def _on_tab(self, index):
        if 0 <= index < len(self._tabs):
            self._selected = self._tabs[index]["widget"]
            self._send_tabs()
            self._app.fire_virtual(self, "<<NotebookTabChanged>>")

    def tab(self, tab_id, option=None, **kw):
        t = self._tabs[self._index_of(tab_id)]
        if option is not None:
            return t.get(option.lstrip("-"), "")
        if not kw:
            return {k: v for k, v in t.items() if k != "widget"}
        t.update(kw)
        self._send_tabs()

    def tabs(self):
        return tuple(str(t["widget"]) for t in self._tabs)

    def index(self, tab_id):
        return self._index_of(tab_id)

    def enable_traversal(self):
        pass


class Treeview(_TkWidget):
    def __init__(self, master=None, **kw):
        raise TclError("ttk.Treeview is not supported in Andopy yet")


class LabeledScale(Frame):
    """A scale with its value shown above it."""

    def __init__(self, master=None, variable=None, from_=0, to=10, **kw):
        Frame.__init__(self, master, **kw)
        self._variable = variable or tkinter.IntVar(value=from_)
        self.label = Label(self, textvariable=self._variable)
        self.label.pack(side="top")
        self.scale = Scale(self, variable=self._variable, from_=from_, to=to)
        self.scale.pack(side="top", fill="x")

    @property
    def value(self):
        return self._variable.get()

    @value.setter
    def value(self, val):
        self._variable.set(val)


class OptionMenu(Menubutton):
    """A menubutton listing values; ttk's version takes the default first."""

    def __init__(self, master, variable, default=None, *values, **kwargs):
        Menubutton.__init__(self, master, textvariable=variable)
        self._variable = variable
        self._callback = kwargs.pop("command", None)
        self._menu = tkinter.Menu(self, tearoff=False)
        self._opts["menu"] = self._menu
        self.set_menu(default, *values)

    def __getitem__(self, item):
        if item == "menu":
            return self._menu
        return Menubutton.cget(self, item)

    def set_menu(self, default=None, *values):
        self._menu.delete(0, "end")
        for val in values:
            self._menu.add_radiobutton(label=val, command=(
                None if self._callback is None else lambda val=val: self._callback(val)),
                variable=self._variable)
        if default:
            self._variable.set(default)

    def destroy(self):
        try:
            del self._variable
        except AttributeError:
            pass
        Menubutton.destroy(self)
