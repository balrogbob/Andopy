"""Buildings on disk: each a program that builds it (cottage.py), and what's sent to others (cottage.house: names of
steps and numbers, signed with the player's own key, andopy_gui.pieces). A .house alone is checked, and has its .py
written here: no code of anybody else's is ever run.

    shelf = Shelf()                           # the "homes" folder in vrworlds
    shelf.names, shelf.open("cottage"), shelf.keep(building)
    shelf.homes, shelf.hour                   # {a plot of the street: which of them stands there}, and what time it is
    shelf.note()                              # there: both are kept
    pack(building, "Robin"), unpack(parcel)   # bytes for a friend's program; (a Building, its card)
"""
import json
import os
import re
import zlib

from procibattle import joinery
from procibattle.joinery import Building, JoineryError

from andopy_gui import pieces

FOLDER = "ANDOPY_HOMES"                                  # set for what's opened from the hub, if it isn't the usual one
END, NOTE = ".house", "home.json"
MOST, SMALL = 8_000_000, 1_500_000                       # bytes of a parcel: unpacked, and as it's sent
COLOURS = {  # what a new one has to be built of
    "plaster": ("concrete", (0.86, 0.82, 0.72)), "white": ("paint", (0.86, 0.85, 0.82)),
    "brick": ("brick", (0.62, 0.30, 0.22)), "stone": ("blocks", (0.62, 0.60, 0.55)),
    "oak": ("boards", (0.46, 0.30, 0.16)), "pine": ("boards", (0.72, 0.55, 0.34)),
    "tiles": ("tiles", (0.62, 0.27, 0.17)), "slate": ("shingles", (0.27, 0.30, 0.36)),
    "door": ("paint", (0.10, 0.30, 0.22)), "glass": ("glass", (0.35, 0.50, 0.60)),
    "blue": ("paint", (0.16, 0.30, 0.52)), "red": ("paint", (0.60, 0.13, 0.10)),
    "yellow": ("paint", (0.85, 0.62, 0.16)), "black": ("paint", (0.05, 0.05, 0.06)),
    "steel": ("metal", (0.55, 0.57, 0.60)), "concrete": ("concrete", (0.55, 0.55, 0.53)),
    "cloth": ("cloth", (0.40, 0.18, 0.20)), "leaves": ("plant", (0.20, 0.36, 0.13)),
    "hull": ("plating", (0.50, 0.53, 0.58)), "inside": ("composite", (0.66, 0.69, 0.73)),
    "lamp": ("lit", (1.0, 0.80, 0.52), 3.0), "neon": ("lit", (0.35, 0.75, 1.0), 3.0)
}


def folder():
    return os.environ.get(FOLDER) or os.path.join(
        os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "vrworlds", "homes")


def cottage(name="cottage"):
    """What stands there the first time: one room, to be built on."""
    b = Building(name, COLOURS)
    b.floor((0, 0, 0), (6.4, 0.2, 5.4), "stone")
    b.floor((0, 0.2, 0), (6.0, 0.04, 5.0), "oak")
    b.walls([(-3, -2.5), (3, -2.5), (3, 2.5), (-3, 2.5)], 2.7, 0.2, "brick", base=0.2)
    b.roof((0, 2.9, 0), (6.2, 1.9, 5.2), "tiles", "plaster", kind="gable", over=0.4)
    b.door((-1.0, 0.2, 2.5), (1.0, 2.1, 0.2), "door", "white", kind="panelled")
    b.window((1.4, 1.0, 2.5), (1.4, 1.3, 0.2), "glass", "white", panes=(2, 2))
    b.window((3.0, 1.0, 0), (1.4, 1.3, 0.2), "glass", "white", panes=(2, 2), turn=90)
    b.window((-3.0, 1.0, 0), (1.0, 1.3, 0.2), "glass", "white", kind="arched", turn=270)
    b.box((-1.0, 0, 2.95), (1.6, 0.1, 0.7), "stone")
    b.box((1.7, 0.94, -1.2), (1.5, 0.05, 0.8), "oak", name="table")
    for x in (1.05, 2.35):
        for z in (-1.5, -0.9):
            b.box((x, 0.24, z), (0.07, 0.70, 0.07), "oak")
    b.can((1.7, 0.99, -1.2), (0.14, 0.05, 0.14), "steel")
    b.ball((1.7, 1.04, -1.2), (0.22, 0.22, 0.22), "lamp", name="lamp")
    b._did.clear()
    return b


def plot(name="house"):
    """Nothing but the land."""
    return Building(name, COLOURS)


# ------------------------------------------------------------------ to others, and from them

def pack(b, by=""):
    d = joinery.strip(b, by, pieces.me()[0])
    return zlib.compress(json.dumps(d, separators=(",", ":")).encode(), 9)


def _open(d):
    key = joinery.signed(d) if isinstance(d, dict) else None
    b = joinery.rebuild(d)
    by, seen = d.get("by", ""), pieces.known()
    return b, {"by": by, "key": key, "known": key is not None and seen.get(key) == by, "mine": key == pieces.me()[1]}


def unpack(parcel):
    """(the Building, its card) of pack's bytes, from anybody. A JoineryError says what's wrong with one."""
    if len(parcel) > SMALL:
        raise JoineryError("that's too much to be a house")
    try:
        z = zlib.decompressobj()
        text = z.decompress(parcel, MOST)
        if z.unconsumed_tail:
            raise JoineryError("that's too much to be a house")
        d = json.loads(text)
    except (zlib.error, ValueError, RecursionError) as e:
        raise e if isinstance(e, JoineryError) else JoineryError("that's no house") from None
    return _open(d)


# ------------------------------------------------------------------ the folder

def _file(name):
    return re.sub(r"[^a-z0-9-]+", "_", name.lower()).strip("_") or "house"


class Shelf:
    """See the module's doc."""

    def __init__(self, where=None):
        self.where = os.path.abspath(where or folder())
        self.homes, self.hour, self.names = {}, 10.0, []
        try:
            with open(os.path.join(self.where, NOTE), encoding="utf-8") as f:
                d = json.load(f)
            self.hour = float(d["hour"]) % 24.0
            self.homes = {int(k): str(v) for k, v in d["homes"].items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        self.look()

    def path(self, name, end=".py"):
        return os.path.join(self.where, _file(name) + end)

    def look(self):
        """The names of what's there, the newest first."""
        at = {}
        try:
            for n in os.listdir(self.where):
                name, end = os.path.splitext(n)
                if end in (".py", END) and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
                    at[name] = max(at.get(name, 0), os.stat(os.path.join(self.where, n)).st_mtime_ns)
        except OSError:
            pass
        self.names = [n.replace("_", " ") for n in sorted(at, key=lambda n: -at[n])]
        return self.names

    def note(self):
        """Remembers which stands where, and the time there."""
        try:
            os.makedirs(self.where, exist_ok=True)
            with open(os.path.join(self.where, NOTE), "w", encoding="utf-8") as f:
                json.dump({"homes": self.homes, "hour": round(self.hour, 2)}, f)
        except OSError:
            pass

    def keep(self, b, by=""):
        """Writes it. The .py's path."""
        os.makedirs(self.where, exist_ok=True)
        for end, what in ((".py", b.text(by or None)), (END, json.dumps(joinery.strip(b, by, pieces.me()[0])))):
            p = self.path(b.name, end)
            with open(p + ".new", "w", encoding="utf-8") as f:
                f.write(what)
            os.replace(p + ".new", p)
        self.look()
        return self.path(b.name)

    def open(self, name):
        """The Building of that name. Its .py is run only if you've changed it, or there's nothing else."""
        text = sent = by = None
        if os.path.exists(self.path(name)):
            with open(self.path(name), encoding="utf-8") as f:
                text = f.read()
        if os.path.exists(self.path(name, END)):
            try:
                if os.path.getsize(self.path(name, END)) > MOST:
                    raise JoineryError("it's too much to be a house")
                with open(self.path(name, END), encoding="utf-8") as f:
                    sent, card = _open(json.load(f))
                by = card["by"] or None
            except (ValueError, OSError, RecursionError) as e:       # (a JoineryError is one, too)
                if text is None:
                    raise JoineryError(str(e)) from None
        if text is None:
            if sent is None:
                raise JoineryError(f"there's no {name!r}")
            with open(self.path(name), "w", encoding="utf-8") as f:
                f.write(sent.text(by))
        elif sent is None or text != sent.text(by):
            return run(text, self.path(name))
        return sent

    def new_name(self, base="house"):
        n, name = 2, base
        while _file(name) in map(_file, self.names):
            name, n = f"{base} {n}", n + 1
        return name

    def throw_out(self, name):
        """Into .bin: it can be had back from there."""
        away = os.path.join(self.where, ".bin")
        os.makedirs(away, exist_ok=True)
        for end in (".py", END):
            if os.path.exists(self.path(name, end)):
                n = 1
                while os.path.exists(to := os.path.join(away, f"{n}-{_file(name)}{end}")):
                    n += 1
                os.replace(self.path(name, end), to)
        self.look()


def run(text, path="a house"):
    """The Building of a program of the player's own."""
    space = {"__name__": "andopy_home", "__file__": path}
    exec(compile(text, path, "exec"), space)
    b = space["build"]() if callable(space.get("build")) else None
    if not isinstance(b, Building):
        raise JoineryError("its build() returns no Building")
    b.things()
    b._did.clear()
    return b
