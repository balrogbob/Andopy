"""The worlds behind the hub's portals: the programs in its folder ("vrworlds"), and running one.

    shelf = worlds.Shelf(folder)              # makes the folder, with Andopy's example games in it to begin with
    shelf.look()                              # [World]: your own first; again whenever you like: a new .py is a portal
    run = worlds.Run(shelf.worlds[0], vr=True)        # its program is begun, but waits outside the headset
    run.ready                                 # it's loaded, and wants the headset: let go of it, then
    run.go()
    run.over, run.error                       # it has ended; and what it said, if it went wrong

An example is a link to Andopy's own where the system lets us make one, and a copy elsewhere: a copy nobody has changed
is brought up to date when Andopy is. One that's deleted stays away. A world has a program of its own, so whatever it
does, the hub's still there when it's done. (See vr.start for how it waits: ANDOPY_VR_GATE.)
"""
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from andopy_gui import programs, terminal

LEFT_OUT = ("gl_triangle", "imgui_demo", "scene_cubes", "touch_walk", "your_home")       # examples that are nothing to
                                                         # visit, or have an arch of their own
KEPT = ".andopy.json"                                    # what the hub knows of its folder
VIEWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "views")      # the example games', as they come
PICTURES = ".pictures"                                   # what each world looked like, last time


def default_folder():
    return os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "vrworlds")


def examples_folder():
    """Where Andopy's example programs are here, or None."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    spots = [os.environ.get("ANDOPY_EXAMPLES"), os.path.join(os.path.dirname(here), "assets", "examples")]
    try:
        import andopy_pc
        spots.append(andopy_pc.examples_dir())
    except (ImportError, AttributeError):
        pass
    return next((p for p in spots if p and os.path.isdir(p)), None)


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _mark(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:20]


def describe(text, name):
    """(title, what it is) of a program: from its docstring's beginning, or its name."""
    try:
        doc = ast.get_docstring(ast.parse(text)) or ""
    except (SyntaxError, ValueError):                    # (it can still be on the shelf: running it says what's wrong)
        doc = ""
    usual = re.sub(r"[_\-]+", " ", name).strip().capitalize() or "A world"
    first = " ".join(doc.split("\n\n")[0].split())
    first = re.sub(r" \([^()]*\)", "", re.sub(r", made with the Game Maker's [\w ]+ mode", "", first))
    m = re.match(r"([^.:]{2,40}): +(.+)", first)
    title, about = (m[1], m[2]) if m else (usual, first)
    cut = re.match(r".{20,150}?[.:!?](?= |$)", about)
    about = cut[0].rstrip(":") if cut else about[:150]
    return title.strip(), about[:1].upper() + about[1:]


WORLD = re.compile(r"\bgl\.run\(|\bmaker\b.*\bplay\(|_app\.run\(|"
                   r"(?s:^\s*(?:import|from)\s+andopy_gui\b.*\.(?:run|play|edit|play_forever)\()", re.M)
WINDOWS = re.compile(r"mainloop\(|^\s*(?:import|from)\s+(?:tkinter|turtle|customtkinter|easygui|pygame|pyglet|"
                     r"arcade|glfw|wx|kivy|PyQt[56]|PySide[26]|matplotlib)\b", re.M)


class World:
    """A program behind a portal: name (its file's, without .py), path, title, about, own (whether it's the player's,
    not an example), kind: "world" (it's drawn with gl.run), "windows" (it opens some of its own: tkinter's, say) or
    "words" (it talks); draws: whether it shows more than text."""

    def __init__(self, path, own, text):
        self.path, self.own, self.env = path, own, {}    # env: what its program's told, beside the usual
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.title, self.about = describe(text, self.name)
        self.kind = "world" if WORLD.search(text) else "windows" if WINDOWS.search(text) else "words"
        self.draws = self.kind != "words"
        self.mark = _mark(text)
        self.picture = os.path.join(os.path.dirname(path), PICTURES, self.name + ".png")

    def seen(self):
        """The file of what's to be seen of it: as it was last time, or as Andopy's own are before they're played."""
        ours = os.path.join(VIEWS, self.name + ".png")
        return ours if not self.own and not os.path.exists(self.picture) and os.path.exists(ours) else self.picture

    def __repr__(self):
        return f"World({self.name!r}, {self.title!r})"


class Shelf:
    """The folder of worlds (see the module's doc)."""

    def __init__(self, folder=None, examples=None, fill=True):
        self.folder = os.path.abspath(folder or default_folder())
        self.examples = examples_folder() if examples is None else examples
        self.worlds, self._seen = [], None
        os.makedirs(os.path.join(self.folder, PICTURES), exist_ok=True)
        try:
            self.known = json.loads(_read(os.path.join(self.folder, KEPT)) or "{}").get("examples", {})
        except (ValueError, AttributeError):
            self.known = {}
        if fill and self.examples:
            self.fill()
        self.look()

    def fill(self):
        """Puts Andopy's example games in the folder: those that weren't there before, and copies that are out of date.
        What the player has changed or thrown out is left as it is."""
        for file in sorted(os.listdir(self.examples)):
            name, end = os.path.splitext(file)
            if end != ".py" or name in LEFT_OUT:
                continue
            source, dest = os.path.join(self.examples, file), os.path.join(self.folder, file)
            text = _read(source)
            if "gl.run(" not in text and name != "game_maker":
                continue
            mark, was = _mark(text), self.known.get(file)
            if os.path.lexists(dest):
                if was is None or os.path.islink(dest) or was == mark or _mark(_read(dest)) != was:
                    if os.path.islink(dest) and not os.path.exists(dest):        # (Andopy has moved)
                        os.remove(dest)
                    else:
                        continue
            elif was is not None:
                continue
            self._put(source, dest)
            self.known[file] = mark
        with open(os.path.join(self.folder, KEPT), "w", encoding="utf-8") as f:
            json.dump({"examples": self.known}, f, indent=1)

    @staticmethod
    def _put(source, dest):
        if os.path.exists(dest):
            os.remove(dest)
        try:
            os.symlink(source, dest)
        except (OSError, NotImplementedError, AttributeError):
            shutil.copyfile(source, dest)

    def look(self):
        """What's there now. Whether that's any different from last time."""
        files = []
        for file in os.listdir(self.folder):
            path = os.path.join(self.folder, file)
            if file.endswith(".py") and not file.startswith((".", "_")) and os.path.isfile(path):
                at = os.stat(path)
                files.append((file, at.st_mtime_ns, at.st_size))
        files.sort()
        if files == self._seen:
            return False
        self._seen, out = files, []
        for file, *_ in files:
            path = os.path.join(self.folder, file)
            text = _read(path)
            ours = file in self.known and (os.path.islink(path) or _mark(text) == self.known[file])
            out.append(World(path, not ours, text))
        self.worlds = sorted(out, key=lambda w: (not w.own, w.title.lower()))
        return True

    def write(self, name, text, keep=False):
        """Saves a program there (never through a link to Andopy's own). Its path. keep: what it was goes in .bin."""
        path = os.path.join(self.folder, os.path.basename(name))
        if os.path.islink(path):
            os.remove(path)
        elif keep and os.path.exists(path) and _read(path) != text:
            shutil.copyfile(path, self._away(name))
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def new_name(self, want="world"):
        """A name (with .py) that nothing there has."""
        base = re.sub(r"\W+", "_", want.lower()).strip("_") or "world"
        base = base if not base[0].isdigit() else "w" + base
        n, name = 2, base + ".py"
        while os.path.lexists(os.path.join(self.folder, name)):
            name, n = f"{base}_{n}.py", n + 1
        return name

    def by(self, name, title, env):
        """Another way into a world: one of the shelf's, or an example that's not on it; None if there's no such."""
        w = next((w for w in self.worlds if w.name == name), None)
        path = w.path if w is not None else os.path.join(self.examples or "", name + ".py")
        if not os.path.isfile(path):
            return None
        way = World(path, False, _read(path))
        way.picture = os.path.join(self.folder, PICTURES, name + ".png")
        way.title, way.env = title, env
        return way

    def remove(self, world):
        """Off the shelf, into .bin: it can be had back from there."""
        os.replace(world.path, self._away(world.path))

    def _away(self, name):
        """A place in .bin for a file."""
        away = os.path.join(self.folder, ".bin")
        os.makedirs(away, exist_ok=True)
        now, n = time.strftime("%Y%m%d-%H%M%S"), 1
        while os.path.exists(path := os.path.join(away, f"{now}-{n}-{os.path.basename(name)}")):
            n += 1
        return path


class Run:
    """A world's program (see the module's doc). said: all it has printed so far. page: there's one for a program that
    only talks, or has windows of its own, to be shown on (hub/pane.py): then it has a terminal, term."""

    def __init__(self, world, vr=True, env=None, args=(), page=False, friends=False):
        self.world, self.vr = world, vr
        self.folder = tempfile.mkdtemp(prefix="andopy-world-")
        self.gate = os.path.join(self.folder, "gate")
        self.term, self._out, self.before = None, None, set()
        if friends:                                      # (it's told of them: andopy_gui.friends)
            env = {**(env or {}), "ANDOPY_FRIENDS": self.folder}
        env = {**world.env, "ANDOPY_HUB_LAND": os.path.join(self.folder, "land.json"), **(env or {})}
        e = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "ANDOPY_HUB": "1",
             "PYTHONPATH": os.pathsep.join(p for p in sys.path if p), **env}
        for k in ("ANDOPY_VR_GATE", "ANDOPY_VR_PICTURE", "ANDOPY_HUB_PICTURE", "ANDOPY_FRAMES", "ANDOPY_SCREENSHOT",
                  "ANDOPY_START", "ANDOPY_FRIENDS", "ANDOPY_HOME_VISIT"):
            if k not in env:
                e.pop(k, None)
        if vr:
            e["ANDOPY_VR"] = os.environ.get("ANDOPY_VR") or "1"
            e["ANDOPY_VR_GATE"] = self.gate
            e["ANDOPY_VR_PICTURE"] = world.picture
        self.began = time.perf_counter()
        args = [sys.executable, os.path.join(os.path.dirname(__file__), "world_run.py"), world.path, *args]
        if page and (world.kind == "words" or vr and world.kind == "windows"):
            self.before = programs.there()
            self.term = terminal.start(args, env={**e, "ANDOPY_WORLD_WRONG": os.path.join(self.folder, "wrong.txt")})
        else:
            self._out = open(os.path.join(self.folder, "said.txt"), "wb")
            self.child = subprocess.Popen(args, env=e, stdin=subprocess.DEVNULL, stdout=self._out,
                                          stderr=subprocess.STDOUT)
        self.gone = False                                # whether it has been let in

    @property
    def ready(self):
        return not self.gone and os.path.exists(self.gate + ".ready")

    def go(self):
        """The headset's free: in it goes."""
        self.gone = True
        with open(self.gate + ".go", "w"):
            pass

    @property
    def over(self):
        if self.term is not None:
            self.term.step()
            return self.term.over is not None
        return self.child.poll() is not None

    @property
    def said(self):
        if self.term is not None:
            return self.term.screen.text()
        text = _read(os.path.join(self.folder, "said.txt"))
        return text.replace("\r\n", "\n")

    @property
    def landed(self):
        """Where in the hub it lets the player out, and who they are now (wayback.land), or None: where they went in."""
        try:
            d = json.loads(_read(os.path.join(self.folder, "land.json")) or "null")
        except ValueError:
            return None
        return d if isinstance(d, dict) else None

    @property
    def error(self):
        """Its traceback (or the last of what it said) if it ended badly, else ""."""
        code = (None if not self.over else self.child.returncode) if self.term is None else self.term.over
        if not self.over or code == 0:
            return ""
        text = _read(os.path.join(self.folder, "wrong.txt")) or self.said.strip()
        at = text.rfind("Traceback (most recent call last)")
        text = text[at:] if at >= 0 else "\n".join(text.split("\n")[-12:])
        return text or f"It stopped, with nothing said (code {code})."

    def stop(self):
        """Ends it, if it won't."""
        if self.term is not None:
            return self.term.close()
        if not self.over:
            self.child.terminate()
            try:
                self.child.wait(3)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait(3)

    def close(self):
        """Tidies up after it."""
        self.stop()
        if self._out is not None:
            self._out.close()
        shutil.rmtree(self.folder, ignore_errors=True)
