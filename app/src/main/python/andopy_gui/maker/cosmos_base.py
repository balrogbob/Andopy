"""Bases made of colossi in a space game: making one, its page, its works, and the ships that stand in its docks.

Standing is a part of cosmos_view.Picture, Footing of cosmos_game.Voyage. The rules are procibattle.strongholds.
"""
import numpy as np

from andopy_gui import imgui
from andopy_gui.maker.cosmos_mech import KIND
from procibattle import deepspace as ds
from procibattle import mechs as R
from procibattle import strongholds as H
from procibattle.hifi.geo import place
from procibattle.universe import GOODS

GOLD, RED, FINE = (1.0, 0.8, 0.4, 1.0), (1.0, 0.7, 0.4, 1.0), (0.6, 0.8, 0.65, 1.0)
LUMPS = 10  # tonnes put in at a time


def _tonnes(need):
    return ", ".join(f"{n:g} t of {GOODS[g][0].lower()}" for g, n in need.items())


class Standing:
    """What a Picture has of them."""

    def _berthed(self, game, p, P, far):
        """For _town: your ships that stand on its pads."""
        if not H.is_one(p) or far > 6000:
            return
        for b, c in game.land.berths(p):
            m = self.store.ship(c.kind, c.style, c.paint, 1.0)
            foot = getattr(getattr(m, "made", None), "foot", None)
            tall = -float(foot) + 0.02 if foot else ds.spec_of(c.kind)["long"] * 0.13 + 0.8
            M = P @ place((b.at[0], tall + H.PAD, b.at[1]))
            self.ship_at(c.kind, c.style, c.paint, M, float(np.linalg.norm(M[:3, 3])), 0.0, gear=True, glow=False)


class Footing:
    """What a Voyage has of them."""

    def _base_pages(self):
        L = self.land if self.mode == "foot" else None
        near = L is not None and L.cave is None and (L.mech is not None and L.mech["kind"] == "colossus" or
                                                     L.mech is None and L.fallen_near() is not None)
        return [("Bases", self.page_bases)] if near or self.u.strongholds() or self._may_cut() or \
            self._sea_about() else []

    def make_base(self):
        """The colossus you're in, or the one that fell by you, stays there for good. The Place, or None."""
        L = self.land
        why = L.may_settle()
        if why:
            self.say(why)
            self.sound("ui_error", 0.3)
            return None
        p = L.settle_giant()
        self.building = None
        self.save()
        return p

    def _base_event(self, e):
        """One of an Outland's events, if it's about this. Whether it was."""
        if e[0] != "stronghold":
            return False
        self.note(f"{e[1].name} is begun. She'll be up in {H.RAISING / 60:.0f} minutes")
        self.sound("build_complete", 0.6, 0.7)
        self.sound("lever", 0.6, 0.4)
        self.did("base")
        return True

    # ------------------------------------------------------------------ the page
    def page_bases(self, f):
        from andopy_gui.maker.cosmos_menu import big, off
        u, L = self.u, self.land if self.mode == "foot" else None
        if self._may_cut():
            self._rooms_page()
        if self._sea_about():
            self._sea_page()
        q = L.mech if L is not None else None
        fallen = L.fallen_near() if L is not None and q is None else None
        if fallen or q is not None and q["kind"] == "colossus":
            big(f"The {(fallen or q)['name']}: here for good")
            imgui.text_wrapped("It'll never leave this planet. But it can kneel where it is and be built"
                               "onto: a dock for "
                               "a ship of medium size, two pads for small ones, two shops, and works"
                               "that make vehicles "
                               "and small ships.")
            why = L.may_settle()
            off(not why)
            if imgui.button("Make a base of it"):
                self.shut()
                self._dim(self.make_base, "A while later")
            imgui.end_disabled()
            imgui.same_line()
            imgui.text_disabled(f"takes {_tonnes(H.COST)}, out of any holds of yours in this system")
            if why:
                imgui.text_colored(GOLD, why)
            imgui.separator()
        for p in u.strongholds():
            imgui.push_id(p.id)
            big(p.name)
            s = u.systems[p.system]
            imgui.set_next_item_width(200 * max(1.0, imgui.get_font_size() / 13.0))
            _, name = imgui.input_text(f"on {s.bodies[p.body]['name']}, {s.name}###called", p.name)
            p.name = name[:28] or p.name
            if imgui.small_button("Set a course"):
                self.set_course(("place", p.id))
            self._base_works(p)
            imgui.separator()
            imgui.pop_id()

    def _base_works(self, p):
        """What it's at, what it could begin, and what's in its stores: here, and on the assets page."""
        from andopy_gui.maker.cosmos_menu import off
        u = self.u
        if p.built < 1.0:
            imgui.progress_bar(p.built, (-1, 8), "")
            imgui.text_disabled("Going up. Her docks and works open when she's done.")
            return
        for n, (what, kind, _, left, whole, _) in enumerate(p.slips):
            name = R.spec(kind, p.has["frame"]).name if what == "vehicle" else ds.called(kind)
            imgui.text(f"Building a {name}" + (f": {left:.0f} seconds" if n == 0 else ", next"))
            if n == 0:
                imgui.progress_bar(1.0 - left / max(whole, 1e-6), (-1, 6), "")
        here = u.you.place == p.id and u.ship.place == p.id
        for g in H.COST:
            have, mine = p.stock.get(g, 0.0), int(u.ship.cargo.get(g, 0.0)) if here else 0
            imgui.text(f"{GOODS[g][0]}: {have:.0f} t in store")
            if mine:
                imgui.same_line()
                n = min(LUMPS, mine, int(p.room[g] - have))
                off(n > 0)
                if imgui.small_button(f"Put in {max(n, 0)} t###in{g}"):
                    u.sell(g, n)
                    self.sound("pickup", 0.35)
                imgui.end_disabled()
        for i, (what, style) in enumerate(u.can_make_there(p)):
            why = u.may_make_there(p, what, style)
            imgui.push_id(i)
            off(not why)
            if imgui.small_button("Build"):
                self.make_there(p, what, style)
            imgui.end_disabled()
            imgui.same_line()
            name = ds.called(what).capitalize()
            if what in H.VEHICLES:
                name = f"{KIND[what]}, the {R.spec(what, p.has['frame']).name}"
            imgui.text(name)
            imgui.same_line()
            need = u.takes_there(what)
            imgui.text_colored(RED if why else FINE, why or _tonnes(need))
            imgui.pop_id()

    def make_there(self, p, what, style=None):
        if not self.u.make_there(p, what, style):
            self.sound("ui_error", 0.3)
            return False
        name = R.spec(what, p.has["frame"]).name if what in H.VEHICLES else ds.called(what)
        self.note(f"A {name} is begun at {p.name}")
        self.sound("arc_weld", 0.4)
        return True


__all__ = ["Footing", "Standing"]
