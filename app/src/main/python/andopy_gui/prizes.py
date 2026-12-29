"""The prizes from the hub's fun hall that work in every game: the nickel, which buys you back from a death, once, and
the rainbow cube of doom, which clears a level for each of the 27 little cubes it's made of.

    from andopy_gui import prizes

    if hp <= 0:
        prizes.death(die, live)               # die(): what happens anyhow. live(): up again, where you fell

    prizes.levels(lambda: clear if playing else None)     # once: what clears the level that's being played now

death() is for the end of it: the last life, the game over. With no nickel it calls die() at once, and nothing's any
different. With one the game stands still and the player's asked: yes spends it and calls live(), no keeps it and calls
die(). It may be called again each frame while they think. The cube is offered while a game with levels is paused.

A game played with friends doesn't ask: it can't stand still for one of them. What's owned is kept in a file beside the
hub's tickets, so the prizes are there in whatever's opened, from the hub or not. They're got for play
tickets, never for money.
"""
import json
import math
import os
import time

from andopy_gui import carried, gamepad

__all__ = ["Shelf", "shelf", "death", "levels", "asking", "frozen", "CUBES", "LEFT", "ORDER"]

CUBES = 27
# the little cubes in the order they go: (x, y, z), each -1 to 1. The hidden one in the middle is the last.
ORDER = tuple(sorted(((x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)),
                     key=lambda c: (c == (0, 0, 0), (c[0] * 7 + c[1] * 11 + c[2] * 5 + 40) * 17 % 29)))
COLOURS = ((1.00, 0.10, 0.14), (1.00, 0.46, 0.04), (1.00, 0.86, 0.06), (0.16, 0.86, 0.20), (0.05, 0.80, 0.95),
           (0.14, 0.30, 1.00), (0.62, 0.18, 0.98), (1.00, 0.22, 0.72), (0.95, 0.95, 0.98))


def LEFT(uses):
    """The little cubes there still are, with so many uses left."""
    return ORDER[CUBES - max(0, min(CUBES, int(uses))):]


def colour(c):
    """A little cube's own."""
    return COLOURS[(c[0] * 2 + c[1] * 3 + c[2] * 4 + 9) % len(COLOURS)]


class Shelf:
    """What the player's won: nickels, how many uses the cube has left, and toys {name: how many}. It's read again
    whenever it's asked, as the hub and a game may both be running."""

    def __init__(self, path=None):
        self.path = path or os.path.join(os.path.dirname(gamepad._path()), "hub_prizes.json")
        self.nickels, self.cube, self.toys = 0, 0, {}
        self.read()

    def read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            self.nickels, self.cube = max(0, int(d["nickels"])), max(0, min(CUBES, int(d["cube"])))
            self.toys = {str(k): max(0, int(v)) for k, v in d.get("toys", {}).items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.nickels, self.cube, self.toys = 0, 0, {}    # (there's none yet, or it's not ours)
        return self

    def keep(self):
        """Whether it could be saved."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".new", "w", encoding="utf-8") as f:
                json.dump({"nickels": self.nickels, "cube": self.cube, "toys": self.toys}, f)
            os.replace(self.path + ".new", self.path)
            return True
        except OSError:
            return False

    def win(self, what):
        """One more of it: "nickel", "cube" (whole again), or a toy."""
        self.read()
        if what == "nickel":
            self.nickels += 1
        elif what == "cube":
            self.cube = CUBES
        else:
            self.toys[what] = self.toys.get(what, 0) + 1
        return self.keep()

    def spend(self, what):
        """One nickel, or one of the cube's: whether there was one."""
        self.read()
        n = self.nickels if what == "nickel" else self.cube
        if n < 1:
            return False
        if what == "nickel":
            self.nickels -= 1
        else:
            self.cube -= 1
        return self.keep()


_shelf = None
_death = None                                            # (die, live) while the player's asked
_levels = None
_sure = False                                            # the cube's button was pressed once
_since = 0.0                                             # when they were asked
playing = False                                          # whether a game's being played (controls.Controls.update)


def shelf():
    """The player's own."""
    global _shelf
    if _shelf is None:
        _shelf = Shelf()
    return _shelf


def asking():
    """Whether the player's being asked about their nickel."""
    return _death is not None


def frozen():
    """Whether the game stands still, for that or for the player's bag (andopy_gui.carried): then a frame takes next to
    no time (gl._frame)."""
    return _death is not None or carried.showing


def death(die, live, not_now=False):
    """The end of it, for this player: see the module's doc. not_now: don't ask
    (they're with friends, or trying out a game they're making). Whether they're asked."""
    global _death, _since
    if _death is not None:
        return True
    if not_now or shelf().read().nickels < 1:
        die()
        return False
    _death, _since = (die, live), time.perf_counter()
    return True


def answer(yes):
    """What they said (for a game that asks in its own way too)."""
    global _death
    if _death is None:
        return
    (die, live), _death = _death, None
    if yes and shelf().spend("nickel"):
        _sound("coin")
        live()
    else:
        die()


def levels(func):
    """func(): what clears the level being played (a function), or None. The newest game's is used."""
    global _levels, _sure
    _levels, _sure = func, False


def clears():
    """What the cube would do now: a function, or None (no level, no cube)."""
    if _levels is None or _death is not None or shelf().cube < 1:
        return None
    return _levels()


def use_cube():
    """Clears the level being played, for one little cube. Whether it did."""
    clear = clears()
    if clear is None or not shelf().spend("cube"):
        return False
    _sound("level_up")
    clear()
    return True


def _sound(name):
    from andopy_gui import procgen
    try:
        procgen.play(name, 0.7)
    except Exception:  # noqa: BLE001  no sound is no reason to stop a game
        pass


# ------------------------------------------------------------------ what's drawn (imgui.Renderer.render does this)

def ask():
    """The question about the nickel, or the cube's button while a game's paused: over whatever there is."""
    global _sure
    if _death is not None:
        _ask_nickel()
        return
    if playing or _levels is None:
        _sure = False
        return
    if shelf().cube > 0 and _levels() is not None:
        _offer_cube()


def _window(title, wide, at, pivot):
    from andopy_gui import imgui
    F, em = imgui.WindowFlags_, imgui.get_font_size()
    w, h = imgui.shown()
    imgui.set_next_window_pos((w * at[0], h * at[1]), imgui.Cond_.always, pivot)
    imgui.set_next_window_size((min(w * 0.94, em * wide), 0))
    imgui.begin(title, None, F.no_collapse | F.no_move | F.no_resize | F.no_saved_settings)
    return em


def _ask_nickel():
    from andopy_gui import imgui
    t = time.perf_counter() - _since
    imgui.set_next_window_focus()
    em = _window("One more go?###nickel", 22, (0.5, 0.5), (0.5, 0.5))
    x, y = imgui.get_cursor_screen_pos()
    wide = imgui.get_content_region_avail()[0]
    nickel(imgui.get_window_draw_list(), (x + wide / 2, y + em * 2.6), em * 2.3, t)
    imgui.dummy((wide, em * 5.2))
    n = shelf().nickels
    imgui.text_wrapped("That would be the end of it. Your nickel buys you back, this once."
                       + (f" You have {n} of them." if n > 1 else ""))
    ready = t > 0.5                                     # (not by a button that was still being fired with)
    imgui.begin_disabled(not ready)
    yes = imgui.button("Use the nickel", (-1, em * 2.6))
    no = imgui.button("Keep it, and let it end", (-1, em * 2.2))
    imgui.end_disabled()
    imgui.end()
    if yes or no:
        answer(yes)


def _offer_cube():
    global _sure
    from andopy_gui import imgui
    em = _window("The rainbow cube of doom###cube", 15, (0.985, 0.97), (1.0, 1.0))
    x, y = imgui.get_cursor_screen_pos()
    wide, n = imgui.get_content_region_avail()[0], shelf().cube
    cube(imgui.get_window_draw_list(), (x + wide / 2, y + em * 2.4), em * 0.95, n)
    imgui.dummy((wide, em * 4.8))
    if not _sure:
        _sure = imgui.button(f"Clear this level ({n} left)", (-1, em * 2.2))
    else:
        imgui.text_wrapped("One little cube goes, for good.")
        yes = imgui.button("Do it", (-1, em * 2.2))
        if imgui.button("No, leave it", (-1, em * 1.8)):
            _sure = False
        if yes:
            _sure = False
            imgui.end()
            use_cube()
            return
    imgui.end()


def _col(c):
    from andopy_gui import imgui
    return imgui.color_u32(c[0], c[1], c[2], 1.0)


def nickel(dl, at, r, t=0.0):
    """The coin, turning, on a draw list."""
    from andopy_gui import imgui
    k = math.cos(t * 1.6)
    w = max(0.06, abs(k)) * r
    for grow, c in ((1.0, (0.40, 0.42, 0.46)), (0.93, (0.80, 0.82, 0.86)), (0.80, (0.62, 0.64, 0.69))):
        dl.add_ellipse_filled(at, (w * grow, r * grow), _col(c), 0.0, 40)
    if abs(k) > 0.35:
        text = "1UP"
        s = r * 0.80
        a = imgui.calc_text_size(text)[0] * s / imgui.get_font_size()
        dl.add_text_font_ptr(imgui.get_font(), s, (at[0] - a / 2, at[1] - s * 0.52), _col((0.97, 0.98, 1.0)), text)


def cube(dl, at, size, uses):
    """The cube as it is with so many uses left, from a corner, on a draw list. size: a little cube's side."""
    c30, s30 = math.cos(math.pi / 6), 0.5

    def flat(p):
        return at[0] + (p[0] - p[2]) * c30 * size, at[1] + ((p[0] + p[2]) * s30 - p[1]) * size

    g = 0.46
    for c in sorted(LEFT(uses), key=sum):
        x, y, z = c
        col = colour(c)
        for dark, corners in ((1.0, ((-g, g, -g), (g, g, -g), (g, g, g), (-g, g, g))),
                              (0.74, ((-g, g, g), (g, g, g), (g, -g, g), (-g, -g, g))),
                              (0.52, ((g, g, g), (g, g, -g), (g, -g, -g), (g, -g, g)))):
            q = [flat((x + a, y + b, z + d)) for a, b, d in corners]
            dl.add_quad_filled(*q, _col(tuple(v * dark for v in col)))
