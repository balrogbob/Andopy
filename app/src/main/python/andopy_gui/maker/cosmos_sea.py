"""Your bases at sea in a space game (the rules: procibattle.seaholds): the sea floor and the pylons under one, as
they're drawn and held on to; the water in rooms that are open to it; and the page to begin one, hold it, and send it
deeper.

Bottom is what cosmos_rock.Stones has for a Mooring, Harbour a part of cosmos_game.Voyage. What's built on one, and
living in it, is cosmos_hideout's, as on an asteroid."""
import math

import numpy as np

from andopy_gui import imgui
from andopy_gui.maker import hifi_view
from procibattle import deepspace as ds, hideout, hullparts, seaholds
from procibattle.hifi.geo import Solid

CELL, SIDES = 4.0, 10                                    # metres: pieces of the sea floor; and a pylon's sides
THICK, FOOT = 0.55, 1.9                                  # metres: a pylon's radius, and its foot's
STEEL, BAND = ("metal", (0.42, 0.45, 0.48)), ("paint", (0.85, 0.62, 0.10))
WET = ("glass", (0.10, 0.34, 0.42))
GOLD, FINE = (1.0, 0.8, 0.4, 1.0), (0.62, 0.66, 0.68, 1.0)
KINDS = {
    "floating": ("A floating base", "A deck for ships of this size, and a cabin. Pylons can hold it to the sea floor"),
    "deep": ("A base in the water, at this depth", "A hangar whose field keeps the sea out, a cabin and an airlock"),
    "floor": ("A base on the sea floor, under you", "The same, on pylons of its own"),
}


class Bottom:
    """What's under one. work: a seaholds.Bed; version: another each time it isn't as it was."""

    def __init__(self, rock, work):
        self.rock, self.work, self.version = rock, work, 0
        self.legs, self.high, self.thing = None, rock.high, None

    def step(self, near):
        k = self.rock
        if k.legs is not self.legs or abs(k.high - self.high) > 0.25:
            self.version += 1
            if k.legs is not self.legs:
                self.delete()
            self.legs, self.high = k.legs, k.high

    def near(self, p, r):
        """Triangles of the sea floor and the pylons that may be within r of a place: (n, 3, 3)."""
        x, y, z = (float(v) for v in p)
        out, floor = [np.zeros((0, 3, 3))], self.work.floor
        mid = floor(x, z)
        if mid > -1e7 and y - mid < r * 2.5:
            n = math.ceil(r / CELL)
            i0, j0 = math.floor(x / CELL) - n, math.floor(z / CELL) - n
            m = 2 * n + 2
            xs, zs = (np.arange(m) + i0) * CELL, (np.arange(m) + j0) * CELL
            v = np.array([[(a, floor(a, b), b) for b in zs.tolist()] for a in xs.tolist()])
            if v[:, :, 1].max() > y - r:
                a, b, c, d = (q.reshape(-1, 3) for q in (v[:-1, :-1], v[:-1, 1:], v[1:, 1:], v[1:, :-1]))
                out += [np.stack([a, b, c], 1), np.stack([a, c, d], 1)]
        turn = np.arange(SIDES + 1) * 2 * math.pi / SIDES
        ring = np.stack([np.cos(turn), np.zeros(SIDES + 1), np.sin(turn)], 1) * THICK
        for lx, lz, low, top in self.rock.legs:
            a, b = max(low, y - r), min(top, y + r)
            if a < b and math.hypot(x - lx, z - lz) < r + THICK:
                lower, upper = ring + (lx, a, lz), ring + (lx, b, lz)
                out += [np.stack([lower[:-1], upper[:-1], upper[1:]], 1),
                        np.stack([lower[:-1], upper[1:], lower[1:]], 1)]
        return np.concatenate(out)

    def rows(self, M):
        """For the picture: its pylons."""
        if self.thing is None and self.rock.legs:
            self.thing = hifi_view.Thing(pylons(self.rock.legs).arrays())
        return [(self.thing, M)] if self.thing is not None else []

    def delete(self):
        if self.thing is not None:
            self.thing.delete()
        self.thing = None


def pylons(legs):
    """A Solid of them: (x, z, how low, how high) each."""
    s = Solid()
    for x, z, low, top in legs:
        m = np.eye(4)
        m[:3, 3] = x, low - 0.6, z
        long = top - low + 0.6
        edge = [(0.0, 0.0), (FOOT, 0.0), (FOOT, 0.9), (THICK + 0.25, 1.5), (THICK, 1.7)]
        for y in np.arange(12.0, long - 4.0, 12.0).tolist():             # (where it's been put together)
            edge += [(THICK, y), (THICK + 0.14, y + 0.05), (THICK + 0.14, y + 0.55), (THICK, y + 0.6)]
        s.lathe(edge + [(THICK, max(long, 1.8)), (0.0, max(long, 1.8))], STEEL, sides=SIDES + 2, matrix=m)
        if long > 6.0:
            m = m.copy()
            m[1, 3] = top - 3.2
            s.lathe([(THICK, 0.0), (THICK + 0.03, 0.0), (THICK + 0.03, 1.2), (THICK, 1.2)], BAND, sides=SIDES + 2,
                    matrix=m)
    return s


class Flood:
    """The water there is in rooms that are open to the sea, for the picture."""

    def __init__(self):
        self.sheet = None

    def rows(self, base, back):
        """[(Thing, matrix)]: how high it stands in each. back: from the building's axes to the picture."""
        air, out = base.air, []
        for (i, _), full in zip(air.rooms, air.full):
            if not 0.02 < full < 0.98:
                continue
            s = base.building.steps[i]
            x, y, z = s["size"]
            if self.sheet is None:
                b = Solid()
                b.box((1.0, 1.0, 1.0), WET)
                self.sheet = hifi_view.Thing(b.arrays())
            m = np.eye(4)
            m[0, 0], m[1, 1], m[2, 2] = x - 2 * hullparts.WALL - 0.02, 0.03, z - 2 * hullparts.WALL - 0.02
            m[1, 3] = 0.2 + (y - 0.4) * (1.0 - full)
            out.append((self.sheet, back @ s.matrix @ m))
        return out

    def delete(self):
        if self.sheet is not None:
            self.sheet.delete()
        self.sheet = None


class Harbour:
    """What a Voyage has of them."""
    _deeper = None                                       # {a base's key: how deep it's to go} on the page

    def _sea_about(self):
        """Whether the page has anything to say of the sea here."""
        sc = self.sc
        if sc is None or self.mode != "fly" or sc.docked:
            return False
        s = sc.ship
        return bool(sc.moorings) or s.body is not None and s.height < seaholds.OVER * 3 and self.land is not None and \
            bool(self.land.sea) and self.land.ground.liquid != "lava"

    def moor(self, kind):
        """One's begun before your ship. Its Mooring, or None."""
        self._tall()
        why = self.sc.may_moor(kind)
        k = self.sc.moor(kind) if not why else None
        if k is None:
            self.say(why or "Not here")
            self.sound("ui_error", 0.3)
            return None
        self.did("moor")
        self.save()
        return k

    def _sea_event(self, e):
        """One of a Scene's events, if it's about this. Whether it was."""
        if e[0] == "moored":
            self.note(f"{e[1].capitalize()} is yours to build on: {hideout.COST} t of supplies went into it")
            self.sound("build_complete", 0.6, 0.7)
            self.sound("splash", 0.5, 0.5)
        elif e[0] == "pylons":
            self.note(f"Pylons hold {e[1].capitalize()}" if e[2] else f"{e[1].capitalize()} is let go of")
            self.sound("lever", 0.6, 0.4)
        elif e[0] == "sunk":
            self.note(f"{e[1].capitalize()} is at its depth")
            self.sound("lever", 0.35, 0.7)
        else:
            return False
        return True

    def _sea_page(self):
        """On the page of bases."""
        from andopy_gui.maker.cosmos_menu import big, off
        sc = self.sc
        big("At sea")
        if not (sc.suited or sc.podded):
            self._tall()
            for kind, (name, about) in KINDS.items():
                why = sc.may_moor(kind)
                off(not why)
                if imgui.button(f"{name}###moor{kind}"):
                    self.shut()
                    self.moor(kind)
                imgui.end_disabled()
                if why:
                    imgui.same_line()
                    imgui.text_colored(GOLD, why)
                imgui.push_style_color(imgui.Col_.text, FINE)
                imgui.text_wrapped(f"{about}. {hideout.COST} t of construction supplies")
                imgui.pop_style_color()
        wide = 200 * max(1.0, imgui.get_font_size() / 13.0)
        for k in sc.moorings:
            b = sc.base_on(k)
            if b is None:
                continue
            imgui.push_id(str(k.key))
            imgui.separator()
            far = ds.size(sc.rel(k.at))
            where = "floats" if k.floating else f"{-k.high:.0f} m down"
            whose = f", of {b.by}" if b.by else ""
            big(f"{b.name.capitalize()}{whose}: {where}, {far / 1000:.1f} km from here")
            if not b.by:
                if k.held:
                    if imgui.button("Let go of its pylons"):
                        sc.hold(k, False)
                else:
                    why = sc.may_hold(k)
                    off(not why)
                    if imgui.button(f"Pylons to the sea floor ({seaholds.HOLDS} t)"):
                        sc.hold(k)
                    imgui.end_disabled()
                    if why:
                        imgui.same_line()
                        imgui.text_colored(GOLD, why)
                if not k.floating and not sc.may_sink(k):
                    low, top = sc.depths(k)
                    self._deeper = self._deeper or {}
                    want = self._deeper.get(k.key, k.kept["to"])
                    imgui.set_next_item_width(wide)
                    moved, v = imgui.slider_float("###deep", -want, -top, -low, "%.0f m down")
                    if moved:
                        self._deeper[k.key] = -v
                    imgui.same_line()
                    off(abs(want - k.kept["to"]) > 0.5)
                    if imgui.button("Send it there"):
                        sc.sink(k, max(low, min(top, want)))
                        self._deeper.pop(k.key, None)
                    imgui.end_disabled()
                    if k.moves:
                        imgui.same_line()
                        imgui.text_disabled(f"{abs(k.kept['to'] - k.high) / seaholds.SPEED:.0f} s to go")
            imgui.pop_id()
        imgui.separator()


__all__ = ["Bottom", "Flood", "Harbour", "pylons"]
