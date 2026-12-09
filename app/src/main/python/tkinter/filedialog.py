"""tkinter.filedialog for Andopy: pick files with a simple list dialog.

The dialogs browse the device's file system, starting in the program's folder.
"""

import fnmatch
import os

import tkinter
from tkinter import simpledialog

__all__ = ["askopenfilename", "asksaveasfilename", "askopenfilenames", "askopenfile",
           "asksaveasfile", "askopenfiles", "askdirectory", "FileDialog", "LoadFileDialog",
           "SaveFileDialog", "Open", "SaveAs", "Directory"]


def _patterns(filetypes):
    pats = []
    for item in filetypes or ():
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            spec = item[1]
            pats += list(spec) if isinstance(spec, (tuple, list)) else str(spec).split()
    pats = [p if p.startswith("*") or "*" in p else "*" + p for p in pats]
    return [p for p in pats if p not in ("*", "*.*")] or None


def _choose(title, start, patterns, want_dir=False):
    app = tkinter._app()
    folder = os.path.abspath(start or os.getcwd())
    while True:
        try:
            names = sorted(os.listdir(folder), key=str.lower)
        except OSError:
            names = []
        dirs = [n for n in names if os.path.isdir(os.path.join(folder, n)) and not n.startswith(".")]
        files = [] if want_dir else [
            n for n in names
            if os.path.isfile(os.path.join(folder, n)) and not n.startswith(".")
            and (patterns is None or any(fnmatch.fnmatch(n.lower(), p.lower()) for p in patterns))
        ]
        items = []
        if want_dir:
            items.append(("pick", "✓ Use this folder"))
        if os.path.dirname(folder) != folder:
            items.append(("up", "⬆ .."))
        items += [("dir", "📁 " + d) for d in dirs]
        items += [("file", f) for f in files]
        answer = app.request({"q": "dialog", "kind": "list", "title": (title or "Open") + "\n" + folder,
                              "items": [label for _, label in items]})
        i = answer.get("v")
        if i is None:
            return ""
        kind, label = items[int(i)]
        if kind == "pick":
            return folder
        if kind == "up":
            folder = os.path.dirname(folder)
        elif kind == "dir":
            folder = os.path.join(folder, label[2:])
        else:
            return os.path.join(folder, label)


def askopenfilename(**options):
    return _choose(options.get("title", "Open"), options.get("initialdir"), _patterns(options.get("filetypes")))


def askopenfilenames(**options):
    name = askopenfilename(**options)
    return (name,) if name else ()


def asksaveasfilename(**options):
    folder = os.path.abspath(options.get("initialdir") or os.getcwd())
    initial = options.get("initialfile") or ""
    ext = options.get("defaultextension") or ""
    name = simpledialog.askstring(options.get("title", "Save as"), "File name in " + folder,
                                  initialvalue=initial)
    if not name:
        return ""
    if ext and not os.path.splitext(name)[1]:
        name += ext if ext.startswith(".") else "." + ext
    return os.path.join(folder, name)


def askdirectory(**options):
    return _choose(options.get("title", "Choose folder"), options.get("initialdir"), None, want_dir=True)


def askopenfile(mode="r", **options):
    name = askopenfilename(**options)
    return open(name, mode) if name else None


def askopenfiles(mode="r", **options):
    return [open(n, mode) for n in askopenfilenames(**options)]


def asksaveasfile(mode="w", **options):
    name = asksaveasfilename(**options)
    return open(name, mode) if name else None


class _Dialog:
    def __init__(self, master=None, **options):
        self.options = options

    def show(self, **options):
        self.options.update(options)
        return self._show(**self.options)


class Open(_Dialog):
    def _show(self, **o):
        return askopenfilename(**o)


class SaveAs(_Dialog):
    def _show(self, **o):
        return asksaveasfilename(**o)


class Directory(_Dialog):
    def _show(self, **o):
        return askdirectory(**o)


class FileDialog:
    title = "File Selection Dialog"

    def __init__(self, master, title=None):
        if title is not None:
            self.title = title

    def go(self, dir_or_file=os.curdir, pattern="*", default="", key=None):
        return _choose(self.title, dir_or_file, [pattern] if pattern != "*" else None)


class LoadFileDialog(FileDialog):
    title = "Load File Selection Dialog"


class SaveFileDialog(FileDialog):
    title = "Save File Selection Dialog"

    def go(self, dir_or_file=os.curdir, pattern="*", default="", key=None):
        return asksaveasfilename(initialdir=dir_or_file, initialfile=default, title=self.title)
