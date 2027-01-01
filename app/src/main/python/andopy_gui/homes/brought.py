"""Buildings from other programs (.glb, .gltf, .fbx, .obj), and what's kept of them: a pack of the shell and of each
thing that was in it, to be used again in any building of yours.

    packs = Packs()                           # the "packs" folder in vrworlds/homes
    packs.names, packs.things("villa"), packs.open("villa", "chair")      # [(name, whether it's loose)]; a Building
    packs.keep(pack)                          # a procibattle.housein.Pack

    q = Bringer([folder], put, packs)         # the window's part of it: q.draw(size, wide), in an ImGui window
    q.start("/home/me/villa.glb", up="z")     # on a thread of its own; q.busy, q.pack, q.said
    q.put()                                   # keeps the pack, and calls put(a Building of all of it)

A file goes in the folder houses are kept in. How big one of its units is and which way is up are guessed; if they've
been guessed wrong, they can be put right, and it's read again.
"""
import json
import os
import threading
import time

from procibattle import housein

from andopy_gui import imgui
from andopy_gui.bringin import SOURCES
from andopy_gui.homes import shelf as shelves

NOTE, SHELL = "pack.json", "shell"
MOST = 200_000_000                                       # bytes of a file


class Packs:
    """See the module's doc."""

    def __init__(self, where=None):
        self.where, self.names = os.path.abspath(where or os.path.join(shelves.folder(), "packs")), []
        self._things = {}
        self.look()

    def _shelf(self, name):
        return shelves.Shelf(os.path.join(self.where, shelves._file(name)))

    def look(self):
        self._things = {}
        try:
            some = [n for n in os.listdir(self.where) if os.path.isdir(os.path.join(self.where, n)) and n[:1] != "."]
        except OSError:
            some = []
        self.names = sorted(n.replace("_", " ") for n in some)
        return self.names

    def things(self, name):
        """[(what it's called, whether it stands loose)]: the shell's the last."""
        if name not in self._things:
            s = self._shelf(name)
            try:
                with open(os.path.join(s.where, NOTE), encoding="utf-8") as f:
                    fixed = {str(q) for q in json.load(f)["fixed"]}
            except (OSError, ValueError, KeyError, TypeError):
                fixed = set()
            rows = [(n, n not in fixed) for n in sorted(s.names) if n != SHELL]
            self._things[name] = rows + [(n, False) for n in s.names if n == SHELL]
        return self._things[name]

    def open(self, name, thing):
        return self._shelf(name).open(thing)

    def keep(self, pack):
        """Its shell, and one of each thing that's in it. The folder."""
        s, seen, fixed = self._shelf(pack.name), set(), []
        s.keep(pack.shell.copy(SHELL))
        for q in pack.props:
            if id(q.building) in seen:
                continue
            seen.add(id(q.building))
            n, name = 2, q.name
            while name in seen or name == SHELL:
                name, n = f"{q.name} {n}", n + 1
            seen.add(name)
            s.keep(q.building.copy(name))
            if not q.loose:
                fixed.append(name)
        with open(os.path.join(s.where, NOTE), "w", encoding="utf-8") as f:
            json.dump({"fixed": fixed}, f)
        self.look()
        return s.where


class Bringer:
    """See the module's doc."""

    def __init__(self, folders, put, packs=None):
        self.folders, self._put, self.packs = folders, put, packs or Packs()
        self.path, self.how, self.pack, self.said = "", {}, None, ""
        self._typed, self._files, self._at, self._round, self._got = "", [], -99.0, 0, []

    busy = property(lambda self: self._round > len(self._got), doc="Whether it's being read.")

    @property
    def files(self):
        """What's there to be read: whole paths."""
        now = time.perf_counter()
        if now - self._at > 2.0:
            self._at, self._files = now, []
            for where in self.folders:
                try:
                    self._files += [os.path.join(where, n) for n in sorted(os.listdir(where), key=str.lower)
                                    if n.lower().endswith(SOURCES)]
                except OSError:
                    pass
        return self._files

    def start(self, path, **how):
        """how: housein.read's unit, up and height, where they're not to be guessed."""
        self.path, self.how, self.pack, self.said = path, how, None, ""
        self._round, self._new = self._round + 1, True
        threading.Thread(target=self._read, args=(self._round, path, dict(how)), daemon=True).start()

    def _read(self, n, path, how):
        try:
            if os.path.getsize(path) > MOST:
                raise ValueError("that file's too big")
            pack = housein.read(path, **how)
            whole = pack.whole()
            whole.things()
            got = pack, whole, ""
        except Exception as e:  # noqa: BLE001  (it's anybody's file: anything can be wrong with it)
            got = None, None, f"{os.path.basename(path)}: {e}"
        self._got.append((n, *got))

    def look(self):
        """Each frame: what's come of it."""
        if self._new and not self.busy:                  # (the last that was asked for: others are out of date)
            self._new = False
            self.pack, self.whole, self.said = next(q[1:] for q in self._got if q[0] == self._round)
            self._got = [(q[0], None, None, "") for q in self._got]

    def put(self):
        """All of it, where it's wanted. Whether there was anything."""
        if self.pack is None:
            return False
        try:
            self.packs.keep(self.pack)
        except OSError as e:
            self.said = f"Its things couldn't be kept: {e}"
        self._put(self.whole)
        self.pack, self.path = None, ""
        return True

    def draw(self, size, wide, typing=True):
        """typing: whether there's room to give the file's whole path, too."""
        self.look()
        if self.busy:
            imgui.text_wrapped(f"Taking {os.path.basename(self.path)} apart" + "." * (int(time.perf_counter() * 2) % 4))
            return
        if self.said:
            imgui.text_wrapped(self.said)
        if self.pack is not None:
            return self._came(size, wide)
        for p in self.files:
            if imgui.button(f"{os.path.basename(p)}##{p}", (-1, size * 1.9)):
                self.start(p)
        imgui.text_wrapped("A .glb, .gltf, .fbx or .obj of a building that's put in this folder is here to choose:")
        imgui.text_disabled("\n".join(self.folders))
        if typing:
            imgui.set_next_item_width(wide * 0.62)
            _, self._typed = imgui.input_text("Or its path", self._typed)
            if self._typed.strip() and imgui.button("Read it", (-1, size * 1.9)):
                self.start(os.path.expanduser(self._typed.strip().strip('"')))

    def _came(self, size, wide):
        q, how = self.pack, None
        imgui.text_wrapped(f"{q.name.capitalize()}: {q.size[0]:.1f} by {q.size[2]:.1f} m, {q.size[1]:.1f} m high")
        n = len(q.props)
        imgui.text_wrapped(f"{len(q.shell.steps)} parts" + (f", and {n} thing{'s' if n > 1 else ''} in and about it: " +
                           ", ".join(dict.fromkeys(p.name for p in q.props))[:160] if n else ""))
        for s in q.notes[:4]:
            imgui.text_wrapped(f"({s})")
        units = [k for k, _ in housein.UNITS]
        for sign, by in (("<", -1), (">", 1)):
            if imgui.button(f"{sign}##unit", (size * 2.2, size * 1.9)):
                i = units.index(q.unit) if q.unit in units else 0
                how = {**self.how, "unit": units[(i + by) % len(units)], "height": None}
            imgui.same_line()
        imgui.align_text_to_frame_padding()
        imgui.text(f"It's in {q.unit}")
        if imgui.button("It lies on its side: stand it up" if not self.how.get("up") else "Turn it back",
                        (-1, size * 1.9)):
            how = {**self.how, "up": "yz"[q.up == "y"]}
            if self.how.get("up"):
                how.pop("up")
        imgui.set_next_item_width(wide * 0.62)
        high = self._high if self._high is not None else q.size[1]
        changed, high = imgui.slider_float("High", high, 1.0, 60.0, "%.1f m", imgui.SliderFlags_.logarithmic)
        if changed:
            self._high = high
        if self._high is not None and not imgui.is_item_active():
            how, self._high = {**self.how, "height": round(self._high, 2)}, None
        if how is not None:
            return self.start(self.path, **how)
        half = (wide - size * 0.4) / 2
        if imgui.button("Put it there", (half, size * 2.0)):
            return self.put()
        imgui.same_line(0, size * 0.4)
        if imgui.button("Another one", (half, size * 2.0)):
            self.pack = None

    _high = whole = None
    _new = False
