"""Worlds that friends lend each other: the program behind one of the host's portals, for a guest who hasn't got it.

    parcel = lent.pack(world, "Wren")         # bytes to send, signed with the player's own key (andopy_gui.pieces.me)
    got = lent.Lent(parcel, world_mark)       # a guest's: opened and checked. ValueError if it isn't what it says
    got.known                                 # they've said "always" to whoever signed it
    mine = lent.Box(shelf.folder)
    mine.put(got)                             # the player has said yes: a worlds.World, that can be run
    mine.find(mark)                           # ...and is there the next time, without being asked again

A program can do whatever its player can do on their computer, and nothing here makes one safe: that's why nothing's
run, or even written down, before the player has said yes. What the signature is for is "always": it goes with the key
that signed the first one, and not with a name, which anybody can give themselves. Only the program itself is sent, no
other files.
"""
import hashlib
import json
import os
import re
import zlib

from andopy_gui import pieces
from andopy_gui.hub import worlds

BIGGEST = 3_000_000                                      # bytes a program may have
PACKED = 1_500_000                                       # ...and as it's sent
FOLDER = ".friends"                                      # in the hub's own
TRUSTED = "world_friends.json"                           # {key: name}
SAYS = b"andopy world 1\n"                               # (so that a mark for something else is no good for this)
RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d) *")               # (names that Windows has for itself)
FIELDS = {"name", "by", "key", "text", "mark"}


def _signed(name, by, text):
    return SAYS + hashlib.sha256(json.dumps([name, by, text]).encode()).digest()


def pack(world, by=""):
    """A world as bytes for a friend. ValueError if it's not what's on the shelf any more, or too big."""
    from procibattle import signing
    text = worlds._read(world.path)
    if worlds._mark(text) != world.mark:
        raise ValueError(f"{world.title} has just been changed")
    if len(text.encode("utf-8", "replace")) > BIGGEST:
        raise ValueError(f"{world.title} is too big to send")
    secret, key = pieces.me()
    d = {"name": world.name, "by": by, "key": key, "text": text,
         "mark": signing.sign(secret, _signed(world.name, by, text)).hex()}
    out = zlib.compress(json.dumps(d).encode(), 9)
    if len(out) > PACKED:
        raise ValueError(f"{world.title} is too big to send")
    return out


def trusted():
    """{key: name} of those whose worlds the player always wants."""
    try:
        with open(pieces._where(TRUSTED), encoding="utf-8") as f:
            return {str(k): str(v) for k, v in json.load(f).items()}
    except (OSError, ValueError, AttributeError):
        return {}


def _keep(rows):
    path = pieces._where(TRUSTED)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1)


def trust(key, name):
    """From now on, whatever's signed with that key is taken without asking."""
    _keep({**trusted(), key: name})


def forget(key):
    _keep({k: v for k, v in trusted().items() if k != key})


class Lent:
    """What a friend has sent (see the module's doc): name, by, key, text, mark. other: somebody else of that name is
    trusted, so this may be somebody who only says they're them."""

    def __init__(self, parcel, mark):
        from procibattle import signing
        if len(parcel) > PACKED:
            raise ValueError("it's too big")
        z = zlib.decompressobj()
        try:
            raw = z.decompress(parcel, BIGGEST * 2 + 1000)
            d = json.loads(raw) if z.eof else None
        except (zlib.error, ValueError, RecursionError):
            d = None
        if type(d) is not dict or set(d) != FIELDS or any(type(v) is not str for v in d.values()):
            raise ValueError("it isn't a world")
        if not re.fullmatch(r"\w[\w \-]{0,79}", d["name"]) or len(d["by"]) > 40 or RESERVED.fullmatch(d["name"]):
            raise ValueError("it has no proper name")
        if worlds._mark(d["text"]) != mark:
            raise ValueError("it isn't the one that was asked for")
        if not re.fullmatch("[0-9a-f]{64}", d["key"]) or not re.fullmatch("[0-9a-f]{128}", d["mark"]) or \
                not signing.verify(bytes.fromhex(d["key"]), _signed(d["name"], d["by"], d["text"]),
                                   bytes.fromhex(d["mark"])):
            raise ValueError("it was changed on its way")
        self.name, self.by, self.key, self.text, self.mark = d["name"], d["by"], d["key"], d["text"], mark
        self.title, self.about = worlds.describe(self.text, self.name)

    @property
    def known(self):
        return self.key in trusted()

    @property
    def other(self):
        rows = trusted()
        return self.key not in rows and self.by in rows.values()


class Parts:
    """A parcel that comes in parts, in their order."""

    def __init__(self, mark, part):
        self.mark, self.part, self.n, self.got = mark, part, None, []

    def add(self, i, n, data):
        """All its bytes once the last is here, else None. ValueError for what doesn't fit."""
        if type(i) is not int or type(n) is not int or not 0 < n <= 1 + PACKED // self.part or i != len(self.got) or \
                i >= n or self.n not in (None, n) or len(data) > self.part:
            raise ValueError("no part of it")
        self.n = n
        self.got.append(data)
        return b"".join(self.got) if i + 1 == n else None


class Box:
    """The worlds that friends have lent the player, in the hub's folder: each has a folder of its own there."""

    def __init__(self, folder):
        self.folder, self._none = os.path.join(folder, FOLDER), None

    def find(self, mark):
        """The one with that mark, if the player has said yes to it, and it's still as it was; else None."""
        spot = os.path.join(self.folder, mark)
        if self._none is None:
            self._none = not os.path.isdir(self.folder)
        if self._none:                                   # (it's asked for every portal, now and then)
            return None
        try:
            files = [f for f in os.listdir(spot) if f.endswith(".py")]
        except OSError:
            return None
        for f in files:
            path = os.path.join(spot, f)
            w = worlds.World(path, False, worlds._read(path))
            if w.mark == mark:
                return w
        return None

    def put(self, got):
        """Writes one down: the player has said yes. Its World."""
        spot, self._none = os.path.join(self.folder, got.mark), False
        os.makedirs(os.path.join(spot, worlds.PICTURES), exist_ok=True)
        with open(os.path.join(spot, got.name + ".py"), "w", encoding="utf-8", newline="\n") as f:
            f.write(got.text)
        w = self.find(got.mark)
        if w is None:
            raise OSError(f"{got.title} couldn't be kept in {spot}")
        return w
