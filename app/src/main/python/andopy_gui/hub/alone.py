"""A console or tkinter program in a headset, without the hub: "andopy run --vr PROGRAM" shows it on a floating page.

    if not alone.immersive(path):
        sys.exit(alone.show(path, args))      # what it ended with
"""
import os
import re

from andopy_gui import gl, imgui, scene, vr
from andopy_gui.hub import pane, worlds

IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import\b|import\s+([\w., \t]+))", re.M)
MOST = 60


def immersive(path):
    """Whether a program, or one of its own modules beside it, draws with andopy_gui: then a headset can show it by
    itself. (Immersive.kt does the same for a Quest.)"""
    folder = os.path.dirname(os.path.abspath(path))
    todo, seen = [os.path.abspath(path)], set()
    while todo and len(seen) < MOST:
        file = todo.pop(0)
        if file in seen or not os.path.isfile(file):
            continue
        seen.add(file)
        for one, some in IMPORT.findall(worlds._read(file)):
            for name in (one or some).split(","):
                name = (name.split() or [""])[0].strip(".")
                if name.split(".")[0] == "andopy_gui":
                    return True
                if name:
                    at = os.path.join(folder, *name.split("."))
                    todo += [at + ".py", os.path.join(at, "__init__.py")]
    return False


class Alone:
    """The page, in a window of its own; code: what the program ended with, once it's over."""

    def __init__(self, view, path, args=()):
        world = worlds.World(path, True, worlds._read(path))
        self.view, self.ui, self.code = view, imgui.Renderer(view), None
        self.run = worlds.Run(world, True, args=args, page=True)
        self.pane = pane.Pane(self.run)
        self.wrong = None
        view.master.bind("<KeyPress>", self._key, add="+")

    def _key(self, e):
        if vr.stage(self.view) is None:
            self.pane.key(e)

    def frame(self, f):
        self.pane.step()
        scene.clear((0.03, 0.035, 0.05, 1))
        self.ui.new_frame(f)
        em = max(15.0, min(f.height / 36, f.width / 60))
        done = self.pane.window((0, 0, f.width, f.height), em, vr.stage(self.view) is not None)
        self.ui.render()
        return not done

    def close(self):
        self.pane.close()
        self.code = self.run.term.over
        self.run.close()


def show(path, args=()):
    """Runs it till whoever's reading is done with it."""
    page = Alone(gl.window(os.path.basename(path), size=(1100, 720)), os.path.abspath(path), args)
    try:
        gl.run(page.view, page.frame)
    finally:
        page.close()
    return page.code or 0
