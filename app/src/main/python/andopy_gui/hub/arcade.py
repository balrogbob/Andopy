"""The arcade cabinets in the hub's game room, and up the stairs in its fun hall: a flat Andopy game on each, that you
play with its own stick and buttons.

    arcade = Arcade(shelf, sound)
    arcade.step(dt, eye, head, stage, keys, here)   # each frame. eye: the seat in the house; head: where theirs is
    arcade.rows(), arcade.glows(glow, back)   # to be drawn, by Place.draw
    arcade.play(cabinet), arcade.stop()       # by controller, or keys; and by hand again
    arcade.off()                              # every program ends

In a headset you take the stick with a grip and press the buttons with a finger. That's always so; and whoever would
rather can press A before a cabinet, and their own controllers are its stick and buttons, till Menu with X or Y. On a
screen it's a gamepad, or the arrows with Z X C, V, Q and E.

Each game is a program of its own (cabinet.py has how they talk), that begins when somebody touches its cabinet, waits
while nobody's near, and is on no more than two at a time. GAMES has the others: Andopy's own, and what you've written.
"""
import json
import math
import os
import tempfile
import textwrap
import time

import numpy as np
from procibattle import pngio
from procibattle.hifi.geo import place

from andopy_gui import cabinet, gamepad, scene
from andopy_gui.gl import gles as g
from andopy_gui.hub import house, playhall, upright, worlds
from andopy_gui.hub.place import lettered
from andopy_gui.maker import hifi_view

FIRST = ("mothfall", "hailguard", "ropewalk_rumble", "emberwing_sortie")         # what's on each, to begin with
UPSTAIRS = ("rindfall", "brolly_brawl", "bookworm_bop", "paper_squadron", "pier_pressure", "shardlight",
            "mossmere_leap", "apexridge_racing", "larkmoor_links", "mothfall")            # and on those in the fun hall
OURS = (*FIRST, *UPSTAIRS[:-1])
CARDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cards")        # how they look, till they're played
MOST = 2                                                 # programs at a time
NEAR, HEARD = 2.4, 4.2                                   # metres: it goes on while you're this near, and is heard
REACH, PULL = 0.095, 0.034                               # how near its ball a hand takes the stick; how far it goes
DOWN = 0.008                                             # how far a button goes
KEYS = {"a": ("z", "j", "space", "return"), "b": ("x", "k"), "x": ("c", "l"), "y": ("v",), "lb": ("q",), "rb": ("e",),
        "start": ("1", "p"), "games": ("g", "tab")}
CARD = 640, 480                                          # pixels of what a cabinet shows by itself
ROWS = 9                                                 # games on its screen at a time


def _path():
    return os.path.join(os.path.dirname(gamepad._path()), "hub_arcade.json")


class Cabinet:
    """One of them: at (its matrix in the house), world (the game that's on it), state (what its stick and buttons are),
    held and lean (what shows of that)."""

    def __init__(self, n, at, colour):
        self.n, self.at, self.colour, self.world = n, at, colour, None
        self.back = np.linalg.inv(at)
        self.run = self.link = self.texture = None
        self.state, self.held, self.was, self.lean = gamepad.State(), frozenset(), frozenset(), np.zeros(2)
        self.touched, self.wrong = -99.0, ""
        self.choosing, self.pick, self.pushed = False, 0, 0.0
        self.deaf = False                                # till what's pressed is let go of: it wasn't for the game
        self.card = self.sign = self.caps = None         # textures, with what they show; and the buttons' mesh
        self.fresh = False                               # whether a picture has come since it began

    @property
    def on(self):
        return self.run is not None


class Arcade:
    """See the module's doc. playing: the Cabinet that has the controllers (or keys), or None."""

    def __init__(self, shelf, sound):
        self.shelf, self.sound, self.time = shelf, sound, 0.0
        self.all = [Cabinet(i, place(p, turn), c) 
                    for i, (p, turn, c) in enumerate((*house.ARCADES, *playhall.CABINETS))]
        self.head = np.zeros(3)
        self.playing = self.near = None
        self.holding, self.over = [None, None], [None, None]     # each hand: the stick it has; where it was, by a panel
        self._from = [None, None]                        # (and where on it)
        self.pressing = [None, None]                     # and the button that's under it
        self.ending, self._stage, self._lent, self._since = [], None, False, 0.0
        self._held, self._list, self._stick, self._meshes = False, None, None, {}
        try:
            with open(_path(), encoding="utf-8") as f:
                chosen = [str(n) for n in json.load(f)["on"]]
        except (OSError, ValueError, KeyError, TypeError):
            chosen = []                                  # (it's as it comes)
        first = FIRST + UPSTAIRS
        self.names = [(chosen + [""] * len(first))[i] or first[i] for i in range(len(self.all))]

    # ------------------------------------------------------------------ the games
    def games(self):
        """What there is to play: Andopy's, then the player's own. Worlds."""
        if self._list is not None and self._list[0] is self.shelf.worlds:
            return self._list[1]
        there = {w.name: w for w in self.shelf.worlds}
        out, examples = [], worlds.examples_folder()
        for name in OURS:
            w = there.get(name)
            if w is None and examples and os.path.exists(path := os.path.join(examples, name + ".py")):
                w = worlds.World(path, False, worlds._read(path))
                w.picture = os.path.join(self.shelf.folder, worlds.PICTURES, name + ".png")
            if w is not None:
                out.append(w)
        out += [w for w in self.shelf.worlds if w.own and w.draws and w not in out]
        self._list = self.shelf.worlds, out
        for c in self.all:                               # (the same games as they were, if they're still there)
            was = c.world.name if c.world is not None else self.names[c.n]
            new = next((w for w in out if w.name == was), out[c.n % len(out)] if out else None)
            if c.world is None or new is not c.world:
                c.world, c.card, c.sign = new, None, None
        return out

    def put(self, c, world):
        """Another game on a cabinet: remembered."""
        self._end(c)
        c.world, c.card, c.sign, c.wrong = world, None, None, ""
        self.names[c.n] = world.name
        try:
            os.makedirs(os.path.dirname(_path()), exist_ok=True)
            with open(_path(), "w", encoding="utf-8") as f:
                json.dump({"on": self.names}, f)
        except OSError:
            pass                                         # (it's as it came, next time)

    def begin(self, c):
        """Its program."""
        if c.on or c.world is None:
            return
        on = sorted((q for q in self.all if q.on), key=lambda q: q.touched)
        for q in on[:max(0, len(on) - MOST + 1)]:
            self._end(q)
        fd, path = tempfile.mkstemp(prefix="andopy-cabinet-")
        os.close(fd)
        c.link = cabinet.Link(path, make=True)
        c.link.put(live=True, volume=0.0)
        c.run = worlds.Run(c.world, False, cabinet.env(c.link))
        c.touched, c.fresh, c.wrong, c.card = self.time, False, "", None

    def _end(self, c, keep=True):
        """It's told to end: what it was showing is its picture from now on."""
        if not c.on:
            return
        if c.fresh and keep and not c.world.own:
            self._picture(c)
        c.link.put(over=True)
        self.ending.append((c.run, c.link, time.perf_counter()))
        c.run = c.link = c.card = None
        c.fresh = False

    @staticmethod
    def _picture(c):
        at = cabinet.PIXELS + c.link.frames % 3 * c.link.each
        w, h = cabinet.SIZE
        a = np.frombuffer(c.link.map, np.uint8, c.link.each, at).reshape(h, w, 4)[::-1, :, :3]
        try:
            os.makedirs(os.path.dirname(c.world.picture), exist_ok=True)
            pngio.write_png(c.world.picture, np.ascontiguousarray(a))
        except OSError:
            pass

    def _tidy(self, wait=0.0):
        """The programs that were told to end: whether they have. wait: how many seconds they're given, now."""
        till, left = time.perf_counter() + wait, []
        for run, link, told in self.ending:
            while not run.over and time.perf_counter() < till:
                time.sleep(0.01)
            if not run.over and not wait and time.perf_counter() - told < 4.0:
                left.append((run, link, told))
                continue
            run.close()
            link.close()
            try:
                os.remove(link.path)
            except OSError:
                pass
        self.ending = left

    def off(self):
        self.stop()
        for c in self.all:
            self._end(c)
        self._tidy(1.0)

    # ------------------------------------------------------------------ who plays
    def play(self, c):
        """The controllers (or the keys, on a screen) are the cabinet's."""
        self.playing, self._since, self._lent, self._held = c, self.time, False, True
        c.touched = self.time
        self.begin(c)
        self.sound("ui_click", 0.4)

    def stop(self):
        """They're the player's again."""
        if self.playing is not None:
            self.playing.choosing = False
            self.playing = None
            if self._stage is not None:
                self._stage.lend = False

    def before(self, p):
        """The cabinet that somebody at p stands before, or None."""
        best = None
        for c in self.all:
            x, _, z = (c.back @ (p[0], p[1], p[2], 1.0))[:3]
            here = c.at[1, 3] < p[1] < c.at[1, 3] + 2.6 and abs(x) < 0.48 and 0.2 < z < 1.35
            if here and (best is None or abs(x) < best[0]):
                best = abs(x), c
        return best and best[1]

    # ------------------------------------------------------------------ each frame
    def step(self, dt, eye, head, stage=None, keys=None, here=True):
        """here: whether they're in the room, with nothing in the way. keys: the hub's controls.Controls."""
        self.time, self._stage, self.head = self.time + dt, stage, np.array(head, float)
        self.games()
        self._tidy()
        self.near = self.before(head) if here else None
        got = {}
        if self.playing is not None:
            if not here or stage is not None and self.near is not self.playing:
                self.stop()
            else:
                s = self._lent_state(stage, keys)
                if s is not None:
                    got[self.playing] = s
        if stage is not None:
            self._hands(stage, eye, here, got)
        for c in self.all:
            self._one(c, dt, got.get(c), head, here)

    def _lent_state(self, stage, keys):
        """What the controllers do, for the cabinet that has them. (None: they've been given back.)"""
        pads = keys.pads.state
        if stage is not None:
            if not stage.lend and self._lent:            # (Menu with X or Y: vr.Stage gave them back)
                self.stop()
                return None
            stage.lend = self._lent = True
        s = gamepad.State(pads.axes, pads.buttons)
        if "select" in s.buttons:
            s.buttons.add("games")
        if s.axes["rt"] > 0.45:
            s.buttons.add("rt")
        if stage is None:
            x, y = keys.axis(("a", "left"), ("d", "right")), keys.axis(("w", "up"), ("s", "down"))
            if x or y:
                s.axes["lx"], s.axes["ly"] = x, y
            s.buttons |= {b for b, names in KEYS.items() if keys.down(*names)}
        if self._held:                                   # (the press that began it isn't the game's)
            self._held = bool(s.buttons)
            return gamepad.State()
        return s

    def _hands(self, stage, eye, here, got):
        """What hands do to the sticks and the buttons."""
        W = np.array(stage.world.origin, float)
        W[:3, 3] += eye                                  # from the seat to the house
        seat = np.linalg.inv(W)
        for i, h in enumerate(stage.hands):
            c, p, was = self.holding[i], None, self.over[i]
            self.over[i] = None
            if not here or not h.here or stage.lend or h.holds is not None:
                self.holding[i] = self.pressing[i] = None
                continue
            q = W @ (*h.grip.p, 1.0)
            if c is not None and "grip" in h.held:
                self._pull(c, h, q, got, W, seat, i)
                continue
            self.holding[i] = None
            for c in self.all:
                back = np.linalg.inv(c.at @ upright.PANEL)
                p = (back @ (W @ (*h.tip, 1.0)))[:3]
                if abs(p[0]) > 0.45 or abs(p[2]) > 0.26 or not -0.08 < p[1] < 0.22:
                    continue
                h.busy = True
                hand = (back @ q)[:3]
                ball = np.array((upright.STICK[0], upright.TALL, upright.STICK[1]))
                far = min(math.dist(hand, ball), math.dist(p, ball))
                if "grip" in h.pressed and far < REACH and not any(q is c for q in self.holding):
                    self.holding[i] = c
                    self._from[i] = hand
                    h.buzz(0.5, 0.03)
                    self._pull(c, h, q, got, W, seat, i)
                else:
                    self._press(c, h, p, was, got, i)
                self.over[i] = c, p
                break
            else:
                self.pressing[i] = None

    def _pull(self, c, h, q, got, W, seat, i):
        """A hand has its stick."""
        M = c.at @ upright.PANEL
        hand, start = (np.linalg.inv(M) @ q)[:3], self._from[i]
        if math.dist(hand, start) > 0.30:                # (it has gone off without it)
            self.holding[i] = None
            return
        d = (hand - start)[[0, 2]] / PULL
        d /= max(1.0, float(np.linalg.norm(d)))
        s = got.setdefault(c, gamepad.State())
        was = c.lean
        s.axes["lx"], s.axes["ly"] = (float(v) for v in d)
        for a, b in zip(was, d):                         # (its switches: a click each way)
            if (abs(a) > 0.5) != (abs(b) > 0.5):
                h.buzz(0.25, 0.012)
        h.busy = h.keeps = True
        h.shape = "fist"
        k = math.sin(math.radians(upright.LEAN)) * upright.TALL
        at = h.grip.matrix
        at[:3, :3] = h.aim.R
        to = start + (d[0] * k, 0.0, d[1] * k)
        at[:3, 3] = (seat @ (M @ (*to, 1.0)))[:3]
        h.at = at

    def _press(self, c, h, p, was, got, i):
        """A finger by the buttons, its end at p."""
        on = self.pressing[i]
        if on is not None:
            _, _, x, z, r = upright.BUTTONS[on]
            if p[1] > 0.013 or math.hypot(p[0] - x, p[2] - z) > r * 1.7:
                self.pressing[i] = on = None
        if on is None and was is not None and was[0] is c and p[1] < 0.010 and was[1][1] > p[1] and was[1][1] > -0.012:
            near = min(upright.BUTTONS.items(), key=lambda b: math.hypot(p[0] - b[1][2], p[2] - b[1][3]) - b[1][4])
            _, _, x, z, r = near[1]
            if math.hypot(p[0] - x, p[2] - z) < r * 1.35:
                self.pressing[i] = on = near[0]
                h.buzz(0.55, 0.018)
        if on is not None:
            s = got.setdefault(c, gamepad.State())
            s.buttons.add(on)
            if on == "rt":
                s.axes["rt"] = 1.0

    def _one(self, c, dt, state, head, here):
        """A cabinet: what's done to it, and what its program makes of that."""
        c.state = state = state or gamepad.State()
        c.held, c.was = frozenset(b for b in upright.BUTTONS if b in state.buttons), c.held
        new = c.held - c.was
        c.lean = np.array(state.stick("l")) if state.buttons or any(state.axes.values()) else c.lean * 0.6 ** (dt * 60)
        if new:
            self.sound("ui_click", 0.30, 1.25)
        if new or abs(c.lean).max() > 0.5:
            c.touched = self.time
        chose = c.choosing
        if "games" in new and self.games():
            c.choosing, c.card = not c.choosing, None
            c.pick = next((i for i, w in enumerate(self.games()) if w is c.world), 0)
        elif c.choosing:
            self._choose(c, state, new)
        elif new and not c.on:
            self.begin(c)
        c.deaf = bool(c.held) and (c.deaf or chose or c.choosing or not c.fresh)
        far = math.hypot(head[0] - c.at[0, 3], head[2] - c.at[2, 3], 0.0 if 0 < head[1] - c.at[1, 3] < 2.6 else 3.6)
        if not c.on:
            return
        if c.run.over:
            c.wrong = (c.run.error or "").strip().split("\n")[-1]
            if c.wrong and c.world.own:
                print(c.run.error)
            c.fresh = False
            self._end(c)
            if c is self.playing and not c.wrong:        # (it was left, the way its game has for that)
                self.stop()
            return
        live = here and far < NEAR and not c.choosing or not c.fresh
        quiet = gamepad.State() if c.choosing or c.deaf else state
        loud = max(0.0, min(1.0, (HEARD - far) / (HEARD - 1.0))) * (0.9 if c.fresh else 0.0)
        c.link.put(quiet, loud, live)
        a = c.link.take()
        if a is not None:
            self._show(c, a)
        felt = c.link.felt()
        if felt is not None and self._stage is not None and live:
            for h in self._stage.hands:
                if self.playing is c or c in self.holding:
                    h.buzz(*felt)

    def _choose(self, c, state, new):
        """The list of games on its screen."""
        games, y = self.games(), state.stick("l")[1]
        y = -1.0 if "up" in state.buttons else 1.0 if "down" in state.buttons else y
        if abs(y) < 0.4:
            c.pushed = 0.0
        elif self.time > c.pushed:
            c.pick = (c.pick + (1 if y > 0 else -1)) % len(games)
            c.pushed, c.card = self.time + (0.35 if c.pushed == 0.0 else 0.13), None
            self.sound("ui_click", 0.2, 1.6)
        if new & {"b", "x"}:
            c.choosing, c.card = False, None
        elif new & {"a", "start"}:
            c.choosing, c.card = False, None
            if games[c.pick] is not c.world:
                self.put(c, games[c.pick])
            self.begin(c)

    @staticmethod
    def _show(c, a):
        h, w = a.shape[:2]
        if c.texture is None:
            c.texture = scene.Texture(width=w, height=h, repeat=False)
            g.glBindTexture(g.GL_TEXTURE_2D, c.texture.id)
            g.glTexParameteri(g.GL_TEXTURE_2D, g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR_MIPMAP_LINEAR)
        g.glBindTexture(g.GL_TEXTURE_2D, c.texture.id)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexSubImage2D(g.GL_TEXTURE_2D, 0, 0, 0, w, h, g.GL_RGBA, g.GL_UNSIGNED_BYTE, a)
        g.glGenerateMipmap(g.GL_TEXTURE_2D)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        c.fresh = True

    # ------------------------------------------------------------------ what's written on them
    def words(self, headset, pad):
        """What to say to somebody who stands before one, or None."""
        c = self.near
        if self.playing is not None:
            if self.time - self._since > 5.0:
                return None
            return "Menu + X or Y: your controllers are yours again. Menu + A: other games" if headset else \
                "Esc: leave it" + ("" if pad else ".  Arrows, Z X C V Q E, 1 to start, G for other games")
        if headset or c is None or c.world is None:      # (in a headset, the cabinet says it itself)
            return None
        return f"{'A' if pad else 'E'}: play {c.world.title}"

    def _card(self, c):
        """What it shows while its game doesn't: a title, the list, or what went wrong. A texture."""
        what = ("list", c.pick) if c.choosing else ("wrong", c.wrong) if c.wrong else ("wait",) if c.on else \
            ("title", self._stage is None)
        if c.card is not None and c.card[0] == what:
            return c.card[1]
        w, h = CARD
        a = np.zeros((h, w, 4), np.uint8)
        a[..., 3] = 255

        def line(text, y, high, colour, x0=0, x1=w, style="pixel_bold"):
            part = lettered(text, x1 - x0, high, colour, style)
            at, k = a[y:y + high, x0:x1], part[..., 3:] / 255.0
            at[..., :3] = at[..., :3] * (1 - k) + part[..., :3] * k
        up = np.linspace(0, 1, h)[:, None]
        base = np.array(c.colour) * 255
        a[..., :3] = (base * (0.10 + 0.34 * up ** 2)[..., None]).astype(np.uint8)
        if what[0] == "list":
            games = self.games()
            line("GAMES", 14, 54, (255, 214, 90))
            top = max(0, min(c.pick - ROWS // 2, len(games) - ROWS))
            for i, world in enumerate(games[top:top + ROWS]):
                y, on = 84 + i * 38, top + i == c.pick
                if on:
                    a[y:y + 36, 40:w - 40, :3] = (250, 205, 80)
                name = world.title if len(world.title) < 25 else world.title[:23] + ".."
                line(name, y, 36, (20, 16, 30) if on else (225, 228, 240), 50, w - 50)
            line("A: PLAY   B: BACK", h - 42, 28, (170, 176, 200))
        elif what[0] == "wrong":
            line("OUT OF ORDER", 110, 74, (255, 90, 70))
            for i, part in enumerate(textwrap.wrap(c.wrong, 24)[:4]):
                line(part, 212 + i * 38, 32, (235, 225, 215))
            line("A BUTTON TRIES AGAIN", h - 90, 30, (170, 176, 200))
        else:
            self._backdrop(c, a)
            name = c.world.title.upper() if c.world is not None else "NO GAME"
            line(name, 150, 110 if len(name) > 24 else 84, (255, 236, 190))
            line("LOADING" if c.on else "PRESS A BUTTON", 268, 40, (255, 214, 90))
            if not c.on and self._stage is not None:
                line("GRIP TAKES THE STICK", h - 122, 28, (200, 206, 226))
                line("OR PRESS YOUR OWN A", h - 88, 28, (170, 176, 200))
                line("FOR YOUR CONTROLLERS", h - 58, 28, (170, 176, 200))
        tex = scene.Texture(np.ascontiguousarray(a), repeat=False)
        if c.card is not None:
            c.card[1].delete()
        c.card = what, tex
        return tex

    @staticmethod
    def _backdrop(c, a):
        """What the game looked like last time, darkened."""
        if c.world is None:
            return
        for path in (c.world.picture, os.path.join(CARDS, c.world.name + ".png")):
            try:
                pic = pngio.read_png(path)[..., :3]
                break
            except (OSError, ValueError, TypeError):
                pass
        else:
            return
        h, w = a.shape[:2]
        ys, xs = np.arange(h) * pic.shape[0] // h, np.arange(w) * pic.shape[1] // w
        a[..., :3] = pic[ys][:, xs] * 0.45

    def _sign(self, c):
        """Its name, over it."""
        name = c.world.title if c.world is not None else ""
        if c.sign is None or c.sign[0] != name:
            w, h = 640, 192
            up = 1.0 - abs(np.linspace(-1, 1, h))[:, None, None] ** 2.0
            a = np.full((h, w, 4), 255, np.uint8)
            a[..., :3] = np.clip(np.array(c.colour) * 255 * (0.55 + 1.05 * up) + 34 * up, 0, 255)
            part = lettered(name, w, h, (255, 240, 200), "slab", 88 if len(name) <= 24 else 120)
            dark = np.roll(part[..., 3:], (5, 5), (0, 1)) / 255.0 * 0.75
            k = part[..., 3:] / 255.0
            a[..., :3] = (a[..., :3] * (1 - dark)) * (1 - k) + part[..., :3] * k
            if c.sign is not None:
                c.sign[1].delete()
            c.sign = name, scene.Texture(a, repeat=False)
        return c.sign[1]

    # ------------------------------------------------------------------ to be drawn
    def seen(self):
        """The cabinets that can be seen from where they are: in the game room, or in the hall."""
        x = self.head[0]
        for c in self.all:
            hall = c.at[0, 3] > playhall.X0
            if (x > playhall.X0 - 0.3 if hall else x < playhall.WEST + 3.0) and \
                    math.dist(self.head, c.at[:3, 3]) < 24.0:
                yield c

    def ready(self, stage):
        """Their signs and pictures, one at a time, while the house is made. A generator."""
        self._stage = stage
        self.games()
        for c in self.all:
            self._sign(c)
            self._card(c)
            yield

    def _close(self, c):
        """Whether its buttons and its stick are worth drawing."""
        return math.dist(self.head, c.at[:3, 3]) < 8.0

    def rows(self):
        """[(Thing, matrix)]: the sticks."""
        if self._stick is None:
            self._stick = hifi_view.Thing(upright.stick().arrays())
        foot = place((upright.STICK[0], 0.0, upright.STICK[1]))
        k = upright.LEAN
        return [(self._stick, c.at @ upright.PANEL @ foot @ place(pitch=c.lean[1] * k, roll=-c.lean[0] * k))
                for c in self.seen() if self._close(c)]

    def glows(self, glow, back):
        if not self._meshes:
            self._make()
        m, new = self._meshes, 0
        for c in self.seen():
            if c.card is None and not c.on and c is not self.near:
                if new:                                  # (its picture takes a while: one at a time)
                    continue
                new = 1
            at = back @ c.at
            tex = c.texture if c.on and c.fresh and not c.choosing else self._card(c)
            flip = 0.0 if tex is c.texture else 1.0      # (its program's pictures have their foot first)
            glow.draw("crt", m["glass"], at @ upright.SCREEN @ place((0, 0, 0.004)), tex, time=self.time, seed=flip)
            glow.draw("picture", m["sign"], at @ upright.SIGN @ place((0, 0, 0.012)), self._sign(c))
            if not self._close(c):
                continue
            if c.held not in m:
                m[c.held] = self._caps(c.held)
            glow.draw("picture", m[c.held], at @ upright.PANEL, self._letters)
        for k in [k for k in m if isinstance(k, frozenset)][:-24]:           # (there are many ways to hold eight)
            m.pop(k).delete()

    def _make(self):
        def quad(w, h):
            w, h = w / 2, h / 2
            return scene.Mesh([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], None, [(0, 0), (1, 0), (1, 1), (0, 1)],
                              None, [0, 1, 2, 0, 2, 3])
        self._meshes.update(glass=quad(*upright.GLASS), sign=quad(*upright.BOARD))
        n = 128                                          # a square for each button's top; names are under them
        a = np.zeros((n * 2, n * 8, 4), np.uint8)
        a[..., 3] = 255
        y, x = (np.mgrid[0:n, 0:n] + 0.5) / n * 2 - 1
        r = np.hypot(x, y)
        for i, (name, colour, *_) in enumerate(upright.BUTTONS.values()):
            c = np.array(colour) * 255
            light = np.clip(0.88 - 0.25 * r + 0.18 * (y < -0.2) * (r > 0.80), 0, 1)
            a[:n, i * n:(i + 1) * n, :3] = np.clip(c * light[..., None], 0, 255)
            ink = lettered(name if len(name) < 3 else {"START": ">", "GAMES": "="}[name], n, n, (0, 0, 0), "slab", 76)
            k = ink[..., 3:] / 255.0
            a[:n, i * n:(i + 1) * n, :3] = a[:n, i * n:(i + 1) * n, :3] * (1 - k) + 18 * k
            if len(name) > 2:
                a[n:, i * n:(i + 1) * n] = 12
                k = lettered(name, n, 44, (255, 255, 255), "square", 30)[..., 3:] / 255.0
                a[n:n + 44, i * n:(i + 1) * n, :3] = 12 + 220 * k
        self._letters = scene.Texture(a, repeat=False)

    @staticmethod
    def _caps(held):
        """The buttons' tops and sides, those that are held further down; and what's written by the small ones."""
        pos, uv, idx = [], [], []
        ring = [(math.cos(t), math.sin(t)) for t in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
        for i, (b, (name, _, x, z, r)) in enumerate(upright.BUTTONS.items()):
            y = 0.012 - (DOWN if b in held else 0.0)
            at, u = len(pos), lambda k: (i + 0.5 + 0.49 * k) / 8
            pos.append((x, y + 0.0015, z))
            uv.append((u(0), 0.75))
            for q, (cx, cz) in enumerate(ring):
                pos += [(x + cx * r * 0.93, y, z + cz * r * 0.93), (x + cx * r, y - 0.002, z + cz * r),
                        (x + cx * r, -0.003, z + cz * r)]
                uv += [(u(cx * 0.93), 0.75 - cz * 0.93 * 0.245), (u(0.8 * cx), 0.75 - cz * 0.20), (u(0.95), 0.75)]
                p, n = at + 1 + 3 * q, at + 1 + 3 * ((q + 1) % len(ring))
                idx += [at, n, p, p, n, n + 1, p, n + 1, p + 1, p + 1, n + 1, n + 2, p + 1, n + 2, p + 2]
            if len(name) > 2:
                at, w, d = len(pos), 0.026, 0.009
                mid = z + r + 0.017
                pos += [(x - w, 0.0012, mid + d), (x + w, 0.0012, mid + d), (x + w, 0.0012, mid - d),
                        (x - w, 0.0012, mid - d)]
                uv += [(i / 8, 0.5 - 44 / 256), ((i + 1) / 8, 0.5 - 44 / 256), ((i + 1) / 8, 0.499), (i / 8, 0.499)]
                idx += [at, at + 1, at + 2, at, at + 2, at + 3]
        return scene.Mesh(pos, None, uv, None, idx)
