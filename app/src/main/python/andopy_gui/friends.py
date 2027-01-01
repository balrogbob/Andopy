"""The friends you're in the hub with (andopy_gui.hub), while you're in a game that was opened from there.

The hub's own program stays in the room with them, and tells the game's who's in the same world, what's said, and where
the host's copy of the game is. A game that has a lobby (net.Lobby, or maker.together's Party) needs little for it:

    if friends.wanted(lobby, playing):        # each frame that it isn't being played together
        save(); go_to_the_lobby()             # the host's here: into their copy of it
    lobby.draw(f)                             # opens a room for them by itself, or goes into the host's

So everybody runs a world on their own device, and once the host is in the same one, it's the host's that they're all
in. A guest who leaves the lobby isn't fetched again, till the host opens another room; the host is only taken to the
lobby from the title, never out of a game.

    friends.here()                            # the names of those in the same world, ()
    friends.say("Over here")                  # to all who are in the hub, wherever they've gone

What they say is shown over any game, and the window with F4 (or its button, while a game's paused) has what can be
said back, and the microphone. All of it does nothing in a game that wasn't opened from the hub with friends there.

The window has invitations to a friend's home, too, and while you're at your own, whom to ask over (homes.company).

The two programs pass each other a file each way: "hub.json" and "game.json" in $ANDOPY_FRIENDS.
"""
import json
import os
import time
import weakref

__all__ = ["active", "here", "say", "wanted", "Link", "PHRASES"]

EVERY = 0.25                                             # seconds between looks at what the other says
SOON, NOW = 5.0, 1.0                                     # ...before the host's fetches you: out of a game, or its title
STAYS = 7.0                                              # ...that words are shown
PHRASES = ("Hello!", "Over here", "Follow me", "Wait for me", "I need help", "Yes", "No", "Back soon")
MOST = 12                                                # words and wishes kept for the other to read

showing = False
_known = False                                           # whether the game has keys (controls.Controls)


def put(path, d):
    """Writes a file so that it's never read half done. Whether it could be."""
    try:
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(path + ".new", path)
        return True
    except OSError:                                      # (Windows, when it's being read just then)
        return False


def get(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


class Pipe:
    """One end of the two files. mine: what this end says, a dict of plain data; its: what the other end does. What's
    to be heard once each goes with send(), and comes out of heard()."""

    def __init__(self, folder, says, hears):
        self.out, self.into = os.path.join(folder, says), os.path.join(folder, hears)
        self.mine, self.its, self._n, self._had, self._t, self._sent = {}, {}, 0, 0, -9.0, None
        self._words, self._new = [], []

    def send(self, *what):
        self._n += 1
        self._words = self._words[1 - MOST:] + [[self._n, *what]]

    def heard(self):
        out, self._new = self._new, []
        return out

    def step(self, now_=False):
        """Looks, now and then; or this very moment."""
        now = time.monotonic()
        if now - self._t < EVERY and not now_:
            return
        self._t = now
        d = {**self.mine, "words": self._words}
        if d != self._sent and put(self.out, d):
            self._sent = json.loads(json.dumps(d))
        got = get(self.into)
        if got is not None:
            self.its = got
            for row in got.get("words") or ():
                if row[0] > self._had:
                    self._had = row[0]
                    self._new.append(row[1:])


class Link(Pipe):
    """A game's end."""

    def __init__(self, folder):
        super().__init__(folder, "game.json", "hub.json")
        self.lobby, self.said = None, []                 # the game's lobby; [words, how long they've been there]
        self._since, self._no, self._opened = None, None, False
        self.mine = {"game": None, "room": None}

    host = property(lambda self: bool(self.its.get("host")), doc="Whether the hub's yours.")
    here = property(lambda self: tuple(self.its.get("here") or ()))
    room = property(lambda self: self.its.get("room"), doc="The host's, if you can go in: {no, to, relay}; or None.")

    def names(self):
        some = self.here
        return some[0] if len(some) == 1 else ", ".join(some[:-1]) + " and " + some[-1] if some else ""

    def step(self, now_=False):
        lobby = self.lobby() if self.lobby is not None else None
        room = lobby.room if lobby is not None else None
        self.mine["room"] = None if room is None or not room.hosting or room.state != "open" or \
            not room.addresses and not room.code else {
                "port": _port(room), "code": room.code, "id": room._mark,
                "open": not room.locked and len(room.people) < room.seats}
        super().step(now_)
        for w in self.heard():
            self.note(str(w[0]))

    def note(self, words):
        self.said = self.said[-3:] + [[words, 0.0]]

    def wanted(self, lobby, playing):
        """See wanted()."""
        self.lobby, self.mine["game"] = weakref.ref(lobby), lobby.game
        go = lobby.room is None and (bool(self.here) and not self._opened and not playing if self.host else
                                     self.room is not None and self.room["no"] != self._no)
        if not go:
            self._since = None
            return False
        now = time.monotonic()
        if self._since is None:
            self._since = now
            if playing:
                self.note(f"{self.its.get('name')} is here: you're about to go into their game")
        return now - self._since > (SOON if playing else NOW)

    def enter(self, lobby):
        """The lobby's up, and in no room: into the one that's for you, once."""
        self.lobby, self.mine["game"] = weakref.ref(lobby), lobby.game
        if self.host:
            if self.here and not self._opened:
                self.invite(lobby)
        elif self.room is not None and self.room["no"] != self._no:
            self.follow(lobby)

    def invite(self, lobby):
        """(the host's) Opens a room for them."""
        self._opened = True
        self._named()
        lobby._go(self.its.get("relay") or None)

    def follow(self, lobby):
        """(a guest's) Into the host's."""
        self._no = self.room["no"]
        self._named()
        lobby._go(self.room.get("relay") or None, self.room["to"])

    def _named(self):
        """You go by the name you have in the hub."""
        from andopy_gui import net
        if self.its.get("me"):
            net.settings()["name"] = str(self.its["me"])[:40]

    def choose(self, im, lobby, tall):
        """What there is of this in the lobby's window, over the other ways."""
        if self.host and self.here:
            im.separator_text("From your hub")
            if im.button(f"Play with {self.names()}", tall):
                self.invite(lobby)
        elif self.room is not None:
            im.separator_text("From the hub")
            if im.button(f"Into {self.its.get('name')}'s game", tall):
                self.follow(lobby)


def _port(room):
    """Where a room of ours listens."""
    from andopy_gui import net
    at = room.addresses[0] if room.addresses else ""
    return int(at.rsplit(":", 1)[1]) if ":" in at else net.PORT


_link = []


def link():
    """The hub's Link, or None."""
    if not _link:
        folder = os.environ.get("ANDOPY_FRIENDS")
        _link.append(Link(folder) if folder and os.path.isdir(folder) else None)
    return _link[0]


def active():
    """Whether this game was opened from a hub with friends in it."""
    return link() is not None


def here():
    """The names of the friends who are in this world too."""
    return link().here if active() else ()


def say(words):
    """To everybody in the hub."""
    if active():
        link().send("say", str(words)[:80])
        link().note(f"You: {words}")


def wanted(lobby, playing=False):
    """Whether to go to the lobby (see the module): it's that a friend's waiting. playing: there's a game going on that
    would be left; it's a guest's only, and they're told a few seconds before."""
    return active() and link().wanted(lobby, playing)


# ------------------------------------------------------------------ over any game (controls, imgui.Renderer call these)

def keys(tapped):
    global showing, _known
    _known = True
    if active() and "f4" in tapped:
        showing = not showing


def show(dt, playing, view=None):
    """What they've said, over everything; and the window."""
    global showing
    if not active():
        return
    k = link()
    n = k.said[-1:] if k.said else None
    k.step()
    if view is not None and k.said and k.said[-1:] != n:
        from andopy_gui import wrist
        wrist.of(view).say(k.said[-1][0])
    for w in k.said:
        w[1] += dt
    k.said = [w for w in k.said if w[1] < STAYS]
    _lines(k)
    if k.its.get("mic"):
        microphone()
    if showing:
        _window(k, view)
    elif _known and not playing:
        from andopy_gui import carried, imgui, prizes
        if not prizes.asking() and not carried.showing:
            em = prizes._window("Friends###friendsbutton", 13, (0.985, 0.97), (1.0, 1.0))
            if imgui.button("Friends (F4)", (-1, em * 2.2)):
                showing = True
            imgui.end()


def microphone(talks=False):
    """The mark that you're to be heard: it's always to be seen while you are."""
    from andopy_gui import imgui
    w, _ = imgui.shown()
    em, dl = imgui.get_font_size(), imgui.get_foreground_draw_list()
    x, y = w * 0.5, em * 1.6
    dl.add_circle_filled((x - em * 2.6, y), em * (0.42 if talks else 0.3), imgui.color_u32(0.95, 0.2, 0.2, 0.95))
    dl.add_text((x - em * 1.9, y - em * 0.5), imgui.color_u32(1.0, 1.0, 1.0, 0.8), "Mic on")


def _lines(k):
    from andopy_gui import imgui
    w, h = imgui.shown()
    em, dl = imgui.get_font_size(), imgui.get_foreground_draw_list()
    for i, (words, age) in enumerate(reversed(k.said)):
        a = min(1.0, (STAYS - age) * 1.5)
        wide = imgui.calc_text_size(words)[0]
        x, y = (w - wide) / 2, h * 0.24 - i * em * 1.7
        dl.add_rect_filled((x - em * 0.7, y - em * 0.25), (x + wide + em * 0.7, y + em * 1.25),
                           imgui.color_u32(0.02, 0.02, 0.05, 0.6 * a), em * 0.4)
        dl.add_text((x, y), imgui.color_u32(1.0, 0.95, 0.86, a), words)


def _homes(k, em, view):
    """In the window: to a friend's home, if they've asked you, or a friend to yours, if that's where you are. Whether
    you're off."""
    from andopy_gui import imgui
    for who, name in k.its.get("invites") or ():
        if imgui.button(f"{name} asks you to their home: go there##{who}", (-1, em * 2.0)):
            k.send("visit", who)
            k.step(True)
            if view is not None:
                from andopy_gui import wayback
                wayback.leave(view)
            return True
    if k.mine.get("home") is not None:
        for who, name in k.its.get("guests") or ():
            if name in k.mine.get("with", ()):
                continue
            asked = who in (k.its.get("over") or ())
            imgui.begin_disabled(asked)
            if imgui.button(f"{name} is asked over##{who}" if asked else f"Ask {name} over##{who}", (-1, em * 2.0)):
                k.send("over", who)
            imgui.end_disabled()
    return False


def _window(k, view=None):
    global showing
    from andopy_gui import imgui, prizes
    em = prizes._window("Friends###friends", 30, (0.5, 0.5), (0.5, 0.5))
    for name, where in k.its.get("all") or ():
        imgui.text(name)
        imgui.same_line()
        imgui.text_disabled("here, too" if name in k.here or name in k.mine.get("with", ()) else where)
    if _homes(k, em, view):
        showing = False
    mic = k.its.get("mic")
    if mic is not None:
        changed, on = imgui.checkbox("My microphone is on: they hear me", bool(mic))
        if changed:
            k.send("mic", on)
            k.its["mic"] = on
    imgui.separator()
    half = (imgui.get_content_region_avail()[0] - imgui.get_style().item_spacing[0]) / 2
    for i, words in enumerate(PHRASES):
        if i % 2:
            imgui.same_line()
        if imgui.button(words, (half, em * 2.0)):
            say(words)
    if imgui.button("Close", (-1, em * 2.2)) or imgui.is_key_pressed(imgui.Key.escape, False):
        showing = False
    imgui.end()
