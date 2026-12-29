"""Achievements: things a game marks when the player manages them, kept whatever becomes of the saved game.

    from andopy_gui import awards

    cups = awards.Awards("my_game", [
        awards.Award("boss", "Giant Slayer", "Bring down the hill giant", icon="boss"),
        awards.Award("gems", "Magpie", "Pick up 100 gems", icon="gem", goal=100),      # counted
        awards.Award("moon", "Moonstruck", "Dance at midnight", secret=True),          # a riddle until it's done
    ])
    cups.unlock("boss")            # done (again: nothing happens, so call it freely)
    cups.add("gems", 3)            # three more; done at its goal
    cups.best("gems", 40)          # the most so far, for a record rather than a count
    cups.collect("ends", "sea")    # one more of different things (its goal is how many there are)
    cups.has("boss"), cups.count("gems"), cups.got, len(cups)

    cups.menu()                    # in a title screen's ImGui window: "Achievements  3 of 12", and the list

A new one is announced by itself, at the top of any view drawn with imgui.Renderer: a badge, its name, a chime and
a buzz. icon is one of procibattle.icons.ICONS ("sword", "gem", "boss", "trophy"...).

Rules are achievements a game gives by itself, from plain data (the game maker's, and jrpg2d's):

    cups = awards.Rules("my_game", [{"id": "hunter", "title": "Hunter", "goal": 10, "when": "kill", "what": "wolf"}])
    cups.event("kill", "wolf")     # something in WHEN happened; what: its name (or several it goes by)
    cups.watch(gold=120)           # each frame: what there's most of so far, and the flags

They are kept beside the saved games (saves.Slot "<name>_awards"), so New game doesn't lose them. keep=False only
announces them, for trying a game out.
"""

import atexit
import datetime
import math
import time
import weakref

__all__ = ["Award", "Awards", "Rules", "Host", "WHEN", "problems"]

# what can bring a Rules achievement, and what its "what" narrows it to
WHEN = {
    "script": "a script gives it (game.award)",
    "won": "the game is won",
    "level": "a level is won (what: its name)",
    "kill": "a foe falls (what: its name or kind)",
    "boss": "a boss falls (what: its name)",
    "battle": "a battle is won (2D role-playing games)",
    "item": "something is picked up (what: its name)",
    "quest": "a quest, mission or objective is done",
    "gold": "this much gold is held at once",
    "stars": "this many stars are won in all",
    "flag": "a flag is set (what: the flag)",
}

SHOWN = 4.6             # seconds each is announced for
GOLD, INK, PAPER, DIM = (250, 205, 90), (24, 28, 36), (244, 242, 234), (168, 174, 184)


class Award:
    """One achievement. goal: how many of whatever add() counts; secret: its words are hidden until it's done."""

    __slots__ = ("id", "title", "about", "icon", "goal", "secret")

    def __init__(self, id, title, about="", icon="trophy", goal=1, secret=False):  # noqa: A002
        self.id, self.title, self.about, self.icon = str(id), str(title), str(about), icon
        self.goal, self.secret = max(1, goal), bool(secret)

    def __repr__(self):
        return f"<Award {self.id}>"


_games = weakref.WeakSet()          # for what's counted but not yet written when the program ends
_queue = []                         # [Award, seconds shown], announced one at a time


class Awards:
    """A game's achievements. name: the game's own name, as for saves.Slot; awards: [Award, ...]."""

    def __init__(self, name, awards, keep=True):
        from andopy_gui import saves
        _flush()                                # (a game played again reads what the last play counted)
        self.list = list(awards)
        self.by_id = {a.id: a for a in self.list}
        if len(self.by_id) != len(self.list):
            raise ValueError("two achievements have the same id")
        self.slot = saves.Slot(f"{name}_awards") if keep else None
        self.done, self.counts = {}, {}         # id -> when; id -> how many so far, or a list of what's collected
        self._dirty = None
        d = self.slot.read() if keep else None
        if isinstance(d, dict):                 # those of an older version of the game are kept, unseen
            self.done = dict(d.get("done") or {})
            self.counts = dict(d.get("counts") or {})
        _games.add(self)

    def __len__(self):
        return len(self.list)

    def __iter__(self):
        return iter(self.list)

    @property
    def got(self):
        """How many are done."""
        return sum(a.id in self.done for a in self.list)

    def has(self, id):  # noqa: A002
        return id in self.done

    def count(self, id):  # noqa: A002
        """How far a counted one has come."""
        a = self.by_id[id]
        n = self.counts.get(id, 0)
        return a.goal if id in self.done else len(n) if isinstance(n, list) else n

    def unlock(self, id):  # noqa: A002
        """Marks one as done, and announces it. True the first time."""
        a = self.by_id[id]
        if id in self.done:
            return False
        self.done[id] = datetime.datetime.now().isoformat(timespec="minutes")
        self.counts.pop(id, None)
        self.write()
        _queue.append([a, 0.0])
        from andopy_gui import carried
        carried.earned(a.title)                 # (a charm, in the hub's bag)
        return True

    def add(self, id, n=1):  # noqa: A002
        """Counts n more towards one's goal. True when that reaches it."""
        return self.best(id, self.count(id) + n)

    def collect(self, id, what):  # noqa: A002
        """One of several different things, by its name: each counts once. True when that reaches the goal."""
        a, had = self.by_id[id], self.counts.get(id)
        had = had if isinstance(had, list) else []
        if id in self.done or what in had:
            return False
        if len(had) + 1 >= a.goal:
            return self.unlock(id)
        self.counts[id] = had + [what]
        self.write()
        return False

    def best(self, id, n):  # noqa: A002
        """n, if it's more than the most so far. True when that reaches the goal."""
        a = self.by_id[id]
        if id in self.done or n <= self.count(id):
            return False
        if n >= a.goal:
            return self.unlock(id)
        self.counts[id] = n
        t = time.perf_counter()
        if self._dirty is None:
            self._dirty = t
        elif t - self._dirty > 10.0:            # counts change often: written now and then
            self.write()
        return False

    def write(self):
        """Writes them now (it's done for you when one is reached, and as the program ends)."""
        self._dirty = None
        if self.slot is not None:
            self.slot.write({"done": self.done, "counts": self.counts}, f"{self.got} of {len(self)}")

    # -- the list

    def menu(self, height=40, label="Achievements"):
        """A button in the ImGui window being drawn, and the list it opens."""
        from andopy_gui import imgui
        if not self.list:
            return
        if imgui.button(f"{label}  {self.got} of {len(self)}###awards", (-1, height)):
            imgui.open_popup("##awards_list")
        w, h = imgui.shown()
        em = imgui.get_font_size()
        imgui.set_next_window_pos((w / 2, h / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(em * 30, w * 0.94), h * 0.88))
        imgui.set_next_window_bg_alpha(1.0)
        if imgui.begin_popup("##awards_list", imgui.WindowFlags_.no_move):
            self._rows(em, label)
            imgui.end_popup()

    def _rows(self, em, label):
        from andopy_gui import hud, imgui
        imgui.text(f"{label}: {self.got} of {len(self)}")
        imgui.progress_bar(self.got / len(self), (-1, em * 0.5), "")
        done = [a for a in self.list if a.id in self.done]
        rows = done + [a for a in self.list if a.id not in self.done]
        if imgui.begin_child("rows", (0, -em * 3.2)):
            dl = imgui.get_window_draw_list()
            size = em * 2.9
            for a in rows:
                got = a.id in self.done
                hidden = a.secret and not got
                x, y = imgui.get_cursor_screen_pos()
                _picture(dl, "lock" if hidden else a.icon, (x + size / 2, y + size / 2), size, 1.0 if got else 0.3)
                left = x + size + em * 0.7
                room = imgui.get_content_region_avail()[0] - size - em * 0.7
                hud.text(dl, (left, y + em * 0.1), GOLD if got else PAPER, "?" * 5 if hidden else a.title, em * 1.05,
                         shadow=False)
                about = "A secret." if hidden else a.about
                lines = _wrap(about, room, em * 0.88)
                for k, line in enumerate(lines):
                    hud.text(dl, (left, y + em * (1.35 + 0.98 * k)), DIM, line, em * 0.88, shadow=False)
                bottom = 1.35 + 0.98 * len(lines)
                if a.goal > 1 and not hidden:
                    n = self.count(a.id)
                    y0 = y + em * (bottom + 0.25)
                    dl.add_rect_filled((left, y0), (left + room * 0.6, y0 + em * 0.35), hud.col((60, 66, 78)), 3)
                    dl.add_rect_filled((left, y0), (left + room * 0.6 * n / a.goal, y0 + em * 0.35),
                                       hud.col(GOLD if got else (110, 150, 210)), 3)
                    hud.text(dl, (left + room * 0.6 + em * 0.5, y0 - em * 0.25), DIM, f"{_number(n)} of "
                             f"{_number(a.goal)}", em * 0.8, shadow=False)
                    bottom += 0.8
                imgui.invisible_button(a.id, (size + room, max(size, em * bottom) + em * 0.5))
                if imgui.is_item_active():      # a finger drags the list; keys and gamepads go from row to row
                    imgui.set_scroll_y(imgui.get_scroll_y() - imgui.get_io().mouse_delta[1])
        imgui.end_child()
        if imgui.button("Close", (-1, em * 2.6)):
            imgui.close_current_popup()
        imgui.set_item_default_focus()


class Rules(Awards):
    """Achievements that come by themselves. specs: dicts of an Award's fields, and "when" (one of WHEN) and
    "what" (which one: "" for any)."""

    def __init__(self, name, specs, keep=True):
        fields = Award.__slots__
        super().__init__(name, [Award(**{k: s[k] for k in fields if s.get(k) is not None}) for s in specs], keep)
        self.rules = {}
        for s in specs:
            self.rules.setdefault(s.get("when") or "script", []).append((str(s["id"]), _plain(s.get("what"))))

    def event(self, when, what="", n=1):
        """Something happened n times. what: its name, or a list of names it goes by. Levels count once each."""
        names = [what] if isinstance(what, str) or what is None else list(what)
        plain = [_plain(w) for w in names]
        for k, want in self.rules.get(when, ()):
            if want and want not in plain:
                continue
            if when == "level" and self.by_id[k].goal > 1:
                self.collect(k, plain[0])
            else:
                self.add(k, n)

    def watch(self, gold=None, stars=None, flags=None):
        """What the player has now."""
        for when, n in (("gold", gold), ("stars", stars)):
            if n is not None:
                for k, _want in self.rules.get(when, ()):
                    self.best(k, n)
        if flags:
            for k, want in self.rules.get("flag", ()):
                if k not in self.done and any(v and _plain(f) == want for f, v in flags.items()):
                    self.unlock(k)


def _plain(what):
    return str(what or "").strip().lower().replace("_", " ")


def problems(specs):
    """What's wrong with a list of Rules' dicts, as strings."""
    from procibattle import icons
    out, seen = [], set()
    if not isinstance(specs, list):
        return ["awards should be a list"]
    for i, s in enumerate(specs):
        at = f"award {i + 1}"
        if not isinstance(s, dict) or not s.get("id") or not s.get("title"):
            out.append(f"{at}: needs an id and a title")
            continue
        if s["id"] in seen:
            out.append(f"{at}: two awards have the id {s['id']!r}")
        seen.add(s["id"])
        if s.get("when", "script") not in WHEN:
            out.append(f"{at}: when should be one of {tuple(WHEN)}")
        if s.get("when") == "flag" and not s.get("what"):
            out.append(f"{at}: what should name the flag")
        if s.get("icon", "trophy") not in icons.ICONS:
            out.append(f"{at}: there's no icon {s['icon']!r}")
        if not isinstance(s.get("goal", 1), (int, float)) or s.get("goal", 1) < 1:
            out.append(f"{at}: goal should be 1 or more")
    return out


class Host:
    """What a game with Rules (its cups) offers its scripts: game.award(id) and game.rumble(name)."""

    cups = None

    def award(self, id, n=1):  # noqa: A002
        """Gives the player an achievement, or n towards its goal. True when that completes it."""
        return self.cups is not None and id in self.cups.by_id and self.cups.add(id, n)

    def rumble(self, effect="tap", strength=1.0):
        """Shakes the gamepad or the phone: one of andopy_gui.rumble.EFFECTS."""
        from andopy_gui import rumble
        rumble.play(effect, strength)

    def happened(self, when, what="", n=1):
        if self.cups is not None:
            self.cups.event(when, what, n)


def _number(n):
    return f"{int(n):,}" if n >= 1 else "0"


def _wrap(text, room, size):
    """text in lines no wider than room at this size."""
    from andopy_gui import imgui
    k = size / max(1.0, imgui.get_font_size())
    lines, line = [], ""
    for word in text.split():
        longer = f"{line} {word}".strip()
        if line and imgui.calc_text_size(longer)[0] * k > room:
            lines.append(line)
            line = word
        else:
            line = longer
    return lines + [line] if line else lines


@atexit.register
def _flush():
    for g in list(_games):
        if g._dirty is not None:
            g.write()


# --------------------------------------------------------------------------- announcing

_art = {}                           # the Renderer they were made under, and {icon: its texture}


def _picture(dl, icon, centre, size, alpha=1.0):
    from andopy_gui import hud, imgui, scene
    from andopy_gui.imgui import _app
    from procibattle import icons
    ui = _app._active
    if _art.get("ui") is None or _art["ui"]() is not ui:        # another window: its pictures are its own
        _art.clear()
        _art["ui"] = weakref.ref(ui)
    if icon not in _art:
        name = icon if icon in icons.ICONS else "trophy"
        _art[icon] = scene.Texture(icons.icon(name, 128, "badge"), repeat=False)
    (x, y), r = centre, size / 2
    dl.add_image(_art[icon].id, (x - r, y - r), (x + r, y + r), (0, 1), (1, 0),
                 hud.col((255, 255, 255), alpha) if alpha < 1 else imgui.color_u32(1, 1, 1))


def room(height):
    """How far down a window this high the announcement comes, in pixels: 0 if there's none. (For words up there.)"""
    if not _queue:
        return 0.0
    from andopy_gui import imgui
    return height * 0.03 + imgui.get_font_size() * 4.5


def announce(dt):
    """Draws the achievement being announced, over everything (imgui.Renderer.render does this)."""
    if not _queue:
        return
    from andopy_gui import hud, imgui
    a, t = _queue[0]
    if t == 0.0:
        from andopy_gui import procgen, rumble
        try:
            procgen.play("discovery", 0.6)
        except Exception:  # noqa: BLE001  no sound is no reason to stop a game
            pass
        rumble.play("success")
    _queue[0][1] = t = t + min(dt, 0.1)
    if t >= SHOWN:
        _queue.pop(0)
        return
    w, h = imgui.shown()
    em = imgui.get_font_size()
    big, small = em * 1.15, em * 0.82
    wide = max(imgui.calc_text_size(a.title)[0] * big / em, imgui.calc_text_size("Achievement")[0] * small / em)
    k = min(1.0, (w * 0.92 - em * 5.6) / max(1.0, wide))        # a long name on a narrow screen: smaller
    big, wide = big * k, wide * k
    bw, bh = wide + em * 5.6, em * 3.9
    show = min(1.0, t / 0.35, (SHOWN - t) / 0.35)
    show = 1 - (1 - show) ** 3
    x, y = (w - bw) / 2, h * 0.03 + em * 0.4 - (1 - show) * (bh + h * 0.06)
    dl = imgui.get_foreground_draw_list()
    dl.add_rect_filled((x, y), (x + bw, y + bh), hud.col(INK, 0.93), bh * 0.28)
    dl.add_rect((x, y), (x + bw, y + bh), hud.col(GOLD, 0.8), bh * 0.28, max(1.0, em * 0.1))
    pop = 1.0 + 0.25 * math.exp(-t * 5) * math.sin(t * 18)
    _picture(dl, a.icon, (x + em * 2.2, y + bh / 2), em * 3.0 * pop)
    hud.text(dl, (x + em * 4.2, y + em * 0.65), GOLD, "Achievement", small, shadow=False)
    hud.text(dl, (x + em * 4.2, y + em * 1.7), PAPER, a.title, big, shadow=False)
