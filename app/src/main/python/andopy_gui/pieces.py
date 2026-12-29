"""What the player has made by hand, in the hub's workshop (andopy_gui.hub.workshop): kept, used, and passed on.

    from andopy_gui import pieces
    shelf = pieces.Shelf()                    # the "pieces" folder in vrworlds
    shelf.keep(piece)                         # mug.py, a program that builds it; and mug.clay, to give to others
    shelf.names, shelf.open("mug")            # what's there; one of them, a procibattle.clay.Piece again

    parcel = pieces.pack(piece, "Robin")      # bytes for a friend: names of steps and numbers, signed
    piece, card = pieces.unpack(parcel)       # and theirs: every number's checked, and no code of theirs is ever run

A .clay file that's put in the folder is a piece like any other as soon as somebody looks: its .py is written here, by
this Andopy. card says whose it is: {"by": a name, "key": theirs, or None, "known": whether that key's been seen with
that name before, "mine": whether it's your own}. A piece that was changed after it was signed isn't let in.

mug.py is the piece: change it, and that's what the workshop opens. In a Game Maker project it goes in "models", where
it's the asset "mine/mug" (the editor has a list of what's here).

weapon(piece, "pistol") makes one for the bag (andopy_gui.carried), body(piece, joints) one to be worn: each part goes
with the bones that it's named after, or is nearest to.
"""
import json
import os
import random
import re
import zlib

import numpy as np

from andopy_gui import gamepad

__all__ = ["Shelf", "arrays", "body", "folder", "known", "me", "model", "pack", "unpack", "weapon"]

FOLDER = "ANDOPY_PIECES"                                 # set for what's opened from the hub, if it isn't the usual one
MOST = 8_000_000                                         # bytes of a parcel, once it's unpacked
SMALL = 1_500_000                                        # and before
GROUPS = {  # what a part of something worn may be called, and the bones it goes with: (left, right) or the one
    "head": "head", "neck": "neck", "chest": "chest", "waist": "spine", "hips": "hips", "upper arms": "arm",
    "forearms": "fore", "hands": "hand", "thighs": "thigh", "shins": "shin", "feet": "foot"}
WEAPONS = {"blade": "knife", "pistol": "pistol", "rifle": "rifle", "thrown": "grenade"}       # (as strong as those)
FIRST = ("amber", "blue", "bright", "brave", "copper", "crooked", "gentle", "green", "hollow", "jolly", "little",
         "lucky", "mossy", "odd", "old", "plain", "quick", "quiet", "red", "round", "rusty", "silver", "sleepy",
         "small", "sunny", "tall", "tin", "wild", "wooden")
SECOND = {"part": ("bracket", "button", "cog", "crate", "hook", "knob", "lamp", "panel", "pebble", "pipe", "wheel"),
          "weapon": ("bolt", "fang", "hammer", "needle", "spark", "spike", "thorn", "wand"),
          "vehicle": ("beetle", "buggy", "cart", "glider", "hopper", "roller", "skiff", "wagon"),
          "outfit": ("apron", "cap", "cloak", "coat", "crown", "hat", "jacket", "vest"),
          "avatar": ("dancer", "friend", "giant", "robot", "sailor", "scarecrow", "stranger", "wanderer")}


def folder():
    """Where they are."""
    return os.environ.get(FOLDER) or os.path.join(
        os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "vrworlds", "pieces")


def new_name(use="part", taken=()):
    """A name that nothing has yet."""
    for _ in range(200):
        name = f"{random.choice(FIRST)} {random.choice(SECOND[use])}"
        if name not in taken:
            return name
    n = 2
    while f"{name} {n}" in taken:
        n += 1
    return f"{name} {n}"


# ------------------------------------------------------------------ who made it

def _where(name):
    return os.path.join(os.path.dirname(gamepad._path()), name)


def _key():
    """The player's own secret key: made the first time, and never sent anywhere."""
    from procibattle import signing
    path = _where("piece_key")
    try:
        with open(path, "rb") as f:
            key = f.read()
        if len(key) == 32:
            return key
    except OSError:
        pass
    key = signing.new_key()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(key)
    except OSError:                                      # (nowhere to keep it: this time it's this one)
        pass
    return key


_mine = []


def me():
    """(the player's secret key, their public one as it's written in what they send)."""
    from procibattle import signing
    if not _mine:
        k = _key()
        _mine[:] = k, signing.public_key(k).hex()
    return tuple(_mine)


def known():
    """{key: name} of those whose pieces have been let in."""
    try:
        with open(_where("piece_makers.json"), encoding="utf-8") as f:
            d = json.load(f)
        return {str(k): str(v) for k, v in d.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def _know(key, name):
    rows = known()
    if key and name and rows.get(key) != name:
        rows[key] = name
        try:
            with open(_where("piece_makers.json"), "w", encoding="utf-8") as f:
                json.dump(rows, f, indent=1)
        except OSError:
            pass


# ------------------------------------------------------------------ to others, and from them

def pack(piece, by=""):
    """A piece as bytes to send, signed with the player's key. by: the name they go by."""
    from procibattle import clay
    d = clay.strip(piece, by, me()[0])
    return zlib.compress(json.dumps(d, separators=(",", ":")).encode(), 9)


def _open(d, card=None):
    """(the Piece, a card of whose it is) of what was sent, or a clay.ClayError."""
    from procibattle import clay
    key = clay.signed(d) if isinstance(d, dict) else None
    piece = clay.rebuild(d)
    by, seen = d.get("by", ""), known()
    return piece, {"by": by, "key": key, "known": key is not None and seen.get(key) == by, "mine": key == me()[1],
                   "borrowed": key is not None and any(n == by and k != key for k, n in seen.items())}


def unpack(parcel):
    """(the Piece, its card) of pack's bytes, from anybody. procibattle.clay.ClayError says what's wrong with one."""
    from procibattle.clay import ClayError
    if len(parcel) > SMALL:
        raise ClayError("that's too much to be a piece")
    try:
        z = zlib.decompressobj()
        text = z.decompress(parcel, MOST)
        if z.unconsumed_tail:
            raise ClayError("that's too much to be a piece")
        d = json.loads(text)
    except (zlib.error, ValueError, RecursionError) as e:
        raise e if isinstance(e, ClayError) else ClayError("that's no piece") from None
    return _open(d)


class Shelf:
    """The folder. names: what's in it, the newest first; cards: {name: whose it is}; wrong: {file: why it isn't in}."""

    def __init__(self, where=None):
        self.where = os.path.abspath(where or folder())
        self.names, self.cards, self.wrong, self._seen, self._made = [], {}, {}, None, {}
        self.look()

    def path(self, name, end=".py"):
        return os.path.join(self.where, _file(name) + end)

    def look(self):
        """What's there now. Whether that's any different from last time."""
        files = {}
        try:
            for n in os.listdir(self.where):
                p, (name, end) = os.path.join(self.where, n), os.path.splitext(n)
                if end in (".py", ".clay") and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name) and os.path.isfile(p):
                    files.setdefault(name, {})[end] = os.stat(p).st_mtime_ns
        except OSError:
            pass
        if files == self._seen:
            return False
        self._seen, self._made = files, {}
        self.names = [_said(n) for n in sorted(files, key=lambda n: -max(files[n].values()))]
        self.cards = {k: v for k, v in self.cards.items() if k in self.names}
        self.wrong = {}
        return True

    def keep(self, piece, by=""):
        """Writes it. Returns the .py's path."""
        from procibattle import clay
        os.makedirs(self.where, exist_ok=True)
        text = piece.text(by or None)
        for end, what in ((".py", text), (".clay", json.dumps(clay.strip(piece, by, me()[0])))):
            p = self.path(piece.name, end)
            with open(p + ".new", "w", encoding="utf-8") as f:
                f.write(what)
            os.replace(p + ".new", p)
        self.cards[piece.name] = {"by": by, "key": me()[1], "known": True, "mine": True, "borrowed": False}
        self.look()
        return self.path(piece.name)

    def take_in(self, parcel):
        """A friend's (pack's bytes): on the shelf, by a name of its own. Returns (that, its card)."""
        from procibattle.clay import ClayError
        piece, card = unpack(parcel)
        name, n = piece.name, 2
        while name in self.names and self.cards_of(name).get("key") != card["key"]:
            name, n = f"{piece.name[:28]} {n}", n + 1
        os.makedirs(self.where, exist_ok=True)
        try:
            with open(self.path(name, ".clay"), "wb") as f:
                f.write(zlib.decompress(parcel))
            with open(self.path(name), "w", encoding="utf-8") as f:
                f.write(piece.text(card["by"] or None))
        except OSError as e:
            raise ClayError(f"it couldn't be written: {e.strerror}") from None
        _know(card["key"], card["by"])
        self.look()
        self.cards[name] = card
        return name, card

    def cards_of(self, name):
        if name not in self.cards:
            try:
                self.open(name)
            except Exception:  # noqa: BLE001  (its .py is a program: anything may be the matter)
                return {}
        return self.cards.get(name, {})

    def open(self, name):
        """The Piece of that name. Its .py is run only if you've changed it, or there's nothing else: a .clay alone is
        checked, and has its .py written here."""
        from procibattle import clay, made
        code, sent = self.path(name), self.path(name, ".clay")
        piece = card = text = None
        if os.path.exists(code):
            with open(code, encoding="utf-8") as f:
                text = f.read()
        if os.path.exists(sent):
            try:
                if os.path.getsize(sent) > MOST:
                    raise clay.ClayError("it's too much to be a piece")
                with open(sent, encoding="utf-8") as f:
                    piece, card = _open(json.load(f))
            except (ValueError, OSError, RecursionError) as e:       # (a ClayError is one, too)
                self.wrong[name] = str(e)
                if text is None:
                    raise clay.ClayError(str(e)) from None
            else:
                if text is None:
                    with open(code, "w", encoding="utf-8") as f:
                        f.write(piece.text(card["by"] or None))
                    _know(card["key"], card["by"])
                    self.look()
                elif text != piece.text(card["by"] or None):
                    piece = None                         # (it's been changed by hand)
        if piece is None:
            if text is None:
                raise clay.ClayError(f"there's no {name!r}")
            m = made.load_text(text, code)
            piece = getattr(m, "piece", None)
            if piece is None:                            # a program of another kind: a model as it is
                piece = clay.Piece(m.name.replace("_", " "), {"grey": ("paint", (0.6, 0.6, 0.6))})
                piece.add_model(m, most=20000)
            card = {"by": "", "key": None, "known": False, "mine": True, "borrowed": False}
        self.cards[name] = card
        return piece

    def model(self, name):
        """arrays() of it, kept: for what's shown again and again. None if it can't be had."""
        if name not in self._made:
            try:
                self._made[name] = arrays(self.open(name))
            except Exception as e:  # noqa: BLE001
                self.wrong[name] = str(e)
                self._made[name] = None
        return self._made[name]

    def sources(self):
        """Files of other programs' models that are in the folder, to bring in."""
        from andopy_gui.bringin import SOURCES
        try:
            return sorted(n for n in os.listdir(self.where) if n.lower().endswith(SOURCES))
        except OSError:
            return []

    def throw_out(self, name):
        for end in (".py", ".clay"):
            if os.path.exists(self.path(name, end)):
                os.remove(self.path(name, end))
        self.look()


def _file(name):
    return re.sub(r"[^a-z0-9-]+", "_", name.lower()).strip("_") or "piece"


def _said(file):
    return file.replace("_", " ")


# ------------------------------------------------------------------ as it's drawn

def arrays(piece, most=20000):
    """What maker.hifi_view.Thing takes, of a piece (a hifi Solid's arrays())."""
    return piece.made(most).solid().arrays()


_shelf = None


def model(name):
    """The arrays of a piece that's in the folder, for a world that wants it; or None."""
    global _shelf
    if _shelf is None or _shelf.where != os.path.abspath(folder()):
        _shelf = Shelf()
    _shelf.look()
    return _shelf.model(name) if name in _shelf.names else None


def weapon(piece, kind, shots=None):
    """It, as something for the bag (carried.give): kind is one of WEAPONS. It points along +z, its grip at 0."""
    from andopy_gui import carried
    it = carried.weapon(WEAPONS[kind], "league", shots)
    b = piece.bounds()
    long = b is not None and float(b[1][2] - b[0][2]) > 0.45
    glow = next((list(c[1]) for c in piece.colours.values() if len(c) > 2), [1.0, 0.8, 0.5])
    it.update(name=piece.name.capitalize(), look={"maker": "craft", "name": piece.name, "glow": glow},
              long=long or kind == "rifle", **{"from": "The workshop"})
    return it


def group(part, joints):
    """Which of GROUPS a part goes with: the one it's named after, or the nearest. joints: a Person's, by bone."""
    for g in sorted(GROUPS, key=len, reverse=True):
        if part.name.startswith(g) or part.name.startswith(g.rstrip("s")) and g not in ("hips", "chest"):
            return g
    b = part.bounds()
    if b is None:
        return "chest"
    mid = (b[0] + b[1]) / 2 + part.at
    mid[0] = abs(mid[0])
    best = {}
    for g, bone in GROUPS.items():
        a = joints[bone if bone in joints else bone + ".l"].copy()
        nxt = {"arm": "fore.l", "fore": "hand.l", "thigh": "shin.l", "shin": "foot.l", "spine": "chest",
               "chest": "neck", "neck": "head"}.get(bone)
        e = joints[nxt].copy() if nxt else a + ((0, 0.12, 0.02) if bone == "head" else (0, 0, 0.06))
        a[0], e[0] = abs(a[0]), abs(e[0])
        t = np.clip((mid - a) @ (e - a) / max(1e-9, (e - a) @ (e - a)), 0, 1)
        best[g] = float(np.linalg.norm(mid - a - t * (e - a)))
    return min(best, key=best.get)


def body(piece, who):
    """arrays() of a piece that's worn by a Person (hifi.people): each part goes with its bones, what's on their left
    with those on the left."""
    from procibattle.hifi.people import AT
    joints = {n: np.array(who.joints[i], float) for n, i in AT.items()}
    a = piece.made().arrays()
    names = [p.name for p in piece.parts]
    bone = [GROUPS[group(p, joints)] for p in piece.parts]
    side = 1.0 if joints["hand.l"][0] > 0 else -1.0
    left = a["pos"][:, 0] * side >= 0
    # a triangle isn't torn between two sides: it goes with where its middle is
    mid = left[a["idx"]].sum(1) >= 2
    left[a["idx"].ravel()] = np.repeat(mid, 3)
    out = np.zeros_like(a["bones"])
    for k in range(len(names)):
        on = a["bones"][:, 0] == k
        out[on, 0] = AT[bone[k]] if bone[k] in AT else np.where(left[on], AT[bone[k] + ".l"], AT[bone[k] + ".r"])
    w = np.zeros_like(a["weights"])
    w[:, 0] = 1.0
    return dict(a, bones=out, weights=w)
