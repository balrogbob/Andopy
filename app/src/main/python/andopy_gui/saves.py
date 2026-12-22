"""Saved games: one small file for each game, kept between plays.

    from andopy_gui import saves

    slot = saves.Slot("my_game")                  # a game's own name
    if slot.exists(): state = slot.read()         # what write() was given, or None
    slot.write({"gold": 12, "pos": pos}, label="The old mill")
    slot.clear()                                  # the game's won, or over

    # on a title screen (inside an ImGui window): Continue and New game while there's a save, else Play
    pick = saves.menu(slot)                       # "continue", "new" or None
    auto = saves.Auto(30.0)                       # autosaving: if auto.due(dt): slot.write(...)

What's saved is plain data: numbers, text, lists, tuples, sets, dicts with any plain keys, bytes and numpy
arrays all come back as they were. plain(d) picks the entries of a dict (an object's vars(), say) that can be
saved and leaves out the rest (models, windows, other objects).

Files are JSON in saves/ in the workspace ($ANDOPY_WORKSPACE, or ~/.andopy; $ANDOPY_SAVES overrides the
folder). A file is written whole under another name and then swapped in, and the one before is kept, so a
phone that dies halfway through a save loses nothing. The game maker's games save themselves with this
(maker.saving).
"""

import base64
import datetime
import json
import os
import re
import zlib

import numpy as np

__all__ = ["Auto", "Slot", "Unsaveable", "decode", "encode", "folder", "menu", "plain"]

FORMAT = 1
BIG = 512             # bytes of an array from which it's packed instead of written out as numbers


class Unsaveable(TypeError):
    """Something that isn't plain data."""


def folder():
    """Where saved games live."""
    own = os.environ.get("ANDOPY_SAVES")
    if own:
        return own
    base = os.environ.get("ANDOPY_WORKSPACE") or os.path.join(os.path.expanduser("~"), ".andopy")
    return os.path.join(base, "saves")


# --------------------------------------------------------------------------- plain data to JSON and back

def _text(raw):
    return base64.b64encode(zlib.compress(raw, 1)).decode("ascii")


def _raw(text):
    return zlib.decompress(base64.b64decode(text))


def encode(v, _depth=0):
    """v as JSON can hold it (see the module doc); raises Unsaveable for anything else in it."""
    if v is None or isinstance(v, (bool, int, float, str)):
        return v.item() if isinstance(v, np.generic) else v
    if _depth > 40:
        raise Unsaveable("nested too deep (does it hold itself?)")
    d = _depth + 1
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, list):
        return [encode(x, d) for x in v]
    if isinstance(v, dict):
        if type(v) is dict and all(type(k) is str and not k.startswith("~") for k in v):
            return {k: encode(x, d) for k, x in v.items()}
        return {"~dict": [[encode(k, d), encode(x, d)] for k, x in v.items()]}
    if isinstance(v, tuple):
        return {"~tuple": [encode(x, d) for x in v]}
    if isinstance(v, (set, frozenset)):
        return {"~set": sorted((encode(x, d) for x in v), key=lambda x: (str(type(x)), str(x)))}
    if isinstance(v, (bytes, bytearray)):
        return {"~bytes": _text(bytes(v))}
    if isinstance(v, np.ndarray) and v.dtype.kind in "biuf":
        data = _text(np.ascontiguousarray(v).tobytes()) if v.nbytes >= BIG else v.reshape(-1).tolist()
        return {"~array": [v.dtype.str, list(v.shape), data]}
    raise Unsaveable(f"can't save a {type(v).__name__}")


def decode(v):
    """What encode() was given."""
    if isinstance(v, list):
        return [decode(x) for x in v]
    if not isinstance(v, dict):
        return v
    if len(v) == 1:
        (k, x), = v.items()
        if k == "~dict":
            return {decode(a): decode(b) for a, b in x}
        if k == "~tuple":
            return tuple(decode(y) for y in x)
        if k == "~set":
            return {decode(y) for y in x}
        if k == "~bytes":
            return _raw(x)
        if k == "~array":
            kind, shape, data = x
            a = np.frombuffer(_raw(data), dtype=kind).copy() if isinstance(data, str) else np.array(data, dtype=kind)
            return a.reshape(shape)
    return {k: decode(x) for k, x in v.items()}


def plain(d, skip=()):
    """The entries of a dict that can be saved, without those named in skip."""
    out = {}
    for k, v in d.items():
        if k in skip:
            continue
        try:
            encode(k)
            encode(v)
        except Unsaveable:
            continue
        out[k] = v
    return out


# --------------------------------------------------------------------------- the files

class Slot:
    """A game's saved game. name: letters, digits, _ and - (anything else becomes _)."""

    def __init__(self, name):
        self.name = re.sub(r"[^A-Za-z0-9_-]+", "_", str(name)).strip("_") or "game"
        self.asking = False           # menu(): whether to start over is being asked
        self.error = ""               # why the last write failed
        self._head = None

    @property
    def path(self):
        return os.path.join(folder(), self.name + ".json")

    def _load(self):
        """The newest whole file there is, or None."""
        for p in (self.path, self.path + ".bak"):
            try:
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
                if d.get("format") == FORMAT and "data" in d:
                    return d
            except (OSError, ValueError, AttributeError):
                continue
        return None

    def head(self):
        """{"label", "when"} of the save, or None without one."""
        if self._head is None:
            d = self._load()
            self._head = {k: d.get(k, "") for k in ("label", "when")} if d else {}
        return self._head or None

    def exists(self):
        return self.head() is not None

    def read(self):
        """The saved data, or None (no save, or one that can't be read)."""
        d = self._load()
        try:
            return decode(d["data"]) if d else None
        except (ValueError, TypeError, zlib.error):
            return None

    def write(self, data, label=""):
        """Saves data. True if it was written (error says why not)."""
        when = datetime.datetime.now().isoformat(timespec="minutes")
        text = json.dumps({"format": FORMAT, "game": self.name, "label": str(label), "when": when,
                           "data": encode(data)}, separators=(",", ":"))
        tmp = self.path + ".new"
        try:
            os.makedirs(folder(), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            if os.path.exists(self.path):
                os.replace(self.path, self.path + ".bak")
            os.replace(tmp, self.path)
        except OSError as e:           # a full disk: the game goes on, unsaved
            self.error = str(e)
            return False
        self.error, self._head = "", {"label": str(label), "when": when}
        return True

    def clear(self):
        """Forgets the saved game."""
        for end in ("", ".bak", ".new"):
            try:
                os.remove(self.path + end)
            except OSError:
                pass
        self._head, self.asking = {}, False

    def about(self):
        """The save in a line: "The old mill, 22 December, 14:05"."""
        h = self.head()
        if h is None:
            return ""
        try:
            t = datetime.datetime.fromisoformat(h["when"])
            when = f"{t.day} {t.strftime('%B, %H:%M')}"
        except ValueError:
            when = ""
        return ", ".join(x for x in (h["label"], when) if x)


class Auto:
    """When to autosave: due(dt) is True once every so many seconds of play."""

    def __init__(self, every=30.0):
        self.every, self.t = float(every), 0.0

    def due(self, dt):
        self.t += dt
        if self.t < self.every:
            return False
        self.t = 0.0
        return True


def menu(slot, play="Play", height=48):
    """A title screen's buttons (in the ImGui window being drawn): Continue and New game while slot has a save
    (New game asks first), else just play. "continue", "new" or None."""
    from andopy_gui import imgui
    if slot is None or not slot.exists():
        go = imgui.button(play, (-1, height))
        imgui.set_item_default_focus()          # what a gamepad's A presses first
        return "new" if go else None
    if slot.asking:
        imgui.text_wrapped("Start again from the beginning? The saved game will be lost.")
        if imgui.button("Keep it", (-1, height)):
            slot.asking = False
        if imgui.button("Start again", (-1, height)):
            slot.asking = False
            return "new"
        return None
    pick = "continue" if imgui.button("Continue", (-1, height)) else None
    imgui.set_item_default_focus()
    imgui.text_wrapped(slot.about())
    if imgui.button("New game", (-1, height)):
        slot.asking = True
    return pick
