"""Working ships and the police in a space game: what hangs in clamps and lies in salvagers' docks, taking dead ships
in, the page for what's done with them, and the one for talking to the police.

Racks is a part of cosmos_view.Picture, Toil of cosmos_game.Voyage. The rules are procibattle.workships'."""
import random

from andopy_gui import imgui
from andopy_gui.maker.cosmos_art import matrix
from procibattle import deepspace as ds
from procibattle import workships as W
from procibattle.universe import FACTIONS, GOODS

add, sub, size = ds.add, ds.sub, ds.size
OFFERS = ((0.6, "Not much"), (1.0, "What it's worth to them"), (1.6, "More than that"))
LEVEL = (1.0, 0.0, 0.0, 0.0)


class Racks:
    """What a Picture has of it."""

    def _racked(self, m, M, far):
        """What somebody else's ship holds: four small ones, or a wreck."""
        if far > m.long * 220:
            return
        for i, e in enumerate(m.rack):
            if not e:
                continue
            kind, style, seed = e
            p, q = (W.dock_of(m.kind, kind), LEVEL) if W.salvages(m.kind) else W.hold_of(i)
            n = len(self.outs)
            self.ship_at(kind, style, seed, M @ matrix(q, p), far, 0.0, own=False, glow=False)
            if W.salvages(m.kind):
                self._char(n)

    def _in_dock(self, c, M, far):
        """What one of your salvagers has in hers; sparks fly while they're at it."""
        d = c.dock
        if not d or far > ds.spec_of(c.kind)["long"] * 220:
            return
        p = W.dock_of(c.kind, d["kind"])
        n = len(self.outs)
        self.ship_at(d["kind"], d["style"], d["seed"], M @ matrix(LEVEL, p), far, 0.0, own=False, glow=False)
        if not d["whole"] and not (d["work"] == "rebuild" and d["done"] > 0.6):
            self._char(n)
        if d["work"] and random.random() < 0.5 and self.game.sc is not None and not self.game.sc.docked:
            long = ds.spec_of(d["kind"])["long"]
            q = (random.uniform(-0.07, 0.07) * long, 0.03 * long, random.uniform(-0.35, 0.35) * long)
            at = (M @ (*add(p, q), 1.0))[:3]
            self.glow.dot(at, 0.02 * long + 0.5, (1.3, 0.9, 0.5) if d["work"] == "scrap" else (0.6, 0.9, 1.5))
            self.sparks.one(add(tuple(map(float, at)), self.E), self.game.sc.ship.vel, (1.0, 0.65, 0.25),
                            long * 0.004 + 0.1, 0.6, 1.0)


class Toil:
    """What a Voyage has of it, its two pages too."""
    share = 1  # which of OFFERS

    def _toil_pages(self):
        """[(name, page)] of those there's a use for."""
        u, out = self.u, []
        if any(W.salvages(c.kind) for c in u.you.ships):
            out.append(("Dock", self.page_dock))
        if self._fines() or self._police() is not None:
            out.append(("Police", self.page_police))
        return out

    def _fines(self):
        return [f for f in self.u.you.more.get("wanted", {}) if self.u.wanted(f)]

    def _police(self):
        sc = self.sc
        return sc.police() if sc is not None and self.mode in ("fly", "aboard") and not sc.docked else None

    # ------------------------------------------------------------------ in flight
    def _toil_use(self, prompt=False):
        """What the use key does about it, if anything: its words (prompt), or whether it did it."""
        sc = self.sc
        x = sc.salvage()
        if x is not None and x in sc.hulks and size(sc.rel(x.at)) < 2500 + sc.ship.spec["long"]:
            why = sc.may_take(x)
            if prompt:
                a = f"the wreck of the {ds.called(x.kind)}"
                return f"take {a} into the dock" if not why else f"{a}: {why.lower()}, to take it in"
            if why:
                self.say(why)
            else:
                self.take_in(x)
            return True
        m = self._police()
        if m is not None and (sc.target == m.id or not any(size(sc.rel(p.at)) < 60000 for p in sc.near if p.dock)):
            if prompt:
                return f"call the {m.name}, about the {ds.called(m.rack[W.CELL][0])} she's got"
            self.open("Police")
            return True
        return "" if prompt else False

    def take_in(self, x, c=None):
        """A dead ship goes into your salvager's dock."""
        if not self.sc.take_in(x, c):
            self.sound("ui_error", 0.3)
            return False
        self.save()
        return True

    def _toil_lines(self):
        """[(words, colour name)] for the corner, in flight."""
        u, out = self.u, []
        s = u.system
        if s.owner and u.wanted(s.owner):
            out.append((f"Wanted by {FACTIONS[s.owner]['name']}", "red"))
        d = u.ship.dock
        if d and d["work"]:
            word = "Cutting up" if d["work"] == "scrap" else "Rebuilding"
            full = d["work"] == "scrap" and u.ship.room - u.ship.load < 1
            word += f" the {ds.called(d['kind'])}: {d['done'] * 100:.0f}%" + ", the hold's full" * full
            out.append((word, "gold" if full else "green"))
        elif d:
            out.append((f"In the dock: {ds.called(d['kind'])}", "gold"))
        return out

    def _toil_event(self, e):
        """One of a Scene's events, if it's about this. Whether it was."""
        k = e[0]
        if k == "taken in":
            mine = any(c.name == e[1] and c.dock for c in self.u.you.ships)
            if mine:
                self.note(f"The wreck of the {ds.called(e[2])} is in the {e[1]}'s dock: the Dock page has what's next")
            self.sound("lever", 0.45 if mine else 0.2, 0.6, at=self.afar(e[3]))
        elif k == "raised":
            self.note(f"The {e[1]}, {ds.called(e[2])}, is out of the dock")
            self.sound("build_complete", 0.5)
            self.did("rebuilt")
            self.save()
        elif k == "unclamped":
            self.sound("lever", max(0.08, 0.3 - size(e[1]) / 20000), 1.3, at=self.afar(e[1]))
        elif k == "caught":
            self.note(f"The {e[2]} has a pirate's {ds.called(e[3])} in her clamps")
            self.sound("lever", 0.3, 0.8, at=self.afar(e[1]))
        elif k == "bribed":
            self.note(f"The {e[1]}, {ds.called(e[2])}, is yours. She needs a yard")
            self.sound("coin", 0.5)
            self.did("bribe")
            self.save()
        elif k == "crime":
            self.say(f"Wanted by {FACTIONS[e[1]]['name']}", 4.0)
            self.sound("alarm", 0.35)
            self.save()
        else:
            return False
        return True

    # ------------------------------------------------------------------ the pages
    def page_dock(self, f):
        from andopy_gui.maker.cosmos_menu import big, off
        u, sc = self.u, self.sc
        flying = not self.parked and self.mode in ("fly", "aboard")
        for c in [c for c in u.you.ships if W.salvages(c.kind)]:
            imgui.push_id(c.id)
            d = c.dock
            big(f"The {c.name}, {ds.called(c.kind)}")
            if not d:
                imgui.text_wrapped("Her dock's empty. It takes a wreck, or a ship that nobody's in, of her own size or "
                                   "smaller." + " Told to salvage, on the Fleet page, she finds them herself." *
                                   (c is not u.ship))
                x = sc.salvage() if flying and c is u.ship else None
                if x is not None:
                    why = sc.may_take(x)
                    dead = "wreck of a" if x in sc.hulks else "empty"
                    off(not why)
                    if imgui.button(f"Take in the {dead} {ds.called(x.kind)}"):
                        self.take_in(x)
                    imgui.end_disabled()
                    if why:
                        imgui.same_line()
                        imgui.text_disabled(f"{why} first")
                imgui.pop_id()
                continue
            what = ds.called(d["kind"])
            imgui.text(f"In her dock: {'a whole' if d['whole'] else 'the wreck of a'} {what}")
            if d["work"]:
                imgui.progress_bar(d["done"], (-1, 8), "")
                left = u.dock_time(c)
                imgui.text_disabled(f"{'Cutting it up' if d['work'] == 'scrap' else 'Rebuilding her'}: "
                                    f"{left / 60:.0f} minutes to go" if left > 90 else f"{left:.0f} seconds to go")
                if d["work"] == "scrap" and c.room - c.load < 1:
                    imgui.text_colored((1.0, 0.8, 0.4, 1.0), "They've stopped: there's no room in the hold.")
            else:
                need, lack = u.dock_needs(c), u.dock_lacks(c)
                off(not lack)
                if imgui.button("Make her good" if d["whole"] else "Rebuild her"):
                    self._set_to(c, "rebuild")
                imgui.end_disabled()
                imgui.same_line()
                words = ", ".join(f"{n} t of {GOODS[g][0].lower()}" for g, n in need.items())
                more = "" if d["whole"] else f" She'll be {W.REBUILT * 100:.0f}% of what she was."
                imgui.text_disabled(f"takes {words}.{more}")
                if lack:
                    imgui.text_colored((1.0, 0.8, 0.4, 1.0), "Still wanted in the hold: " + ", ".join(
                        f"{n} t of {GOODS[g][0].lower()}" for g, n in lack.items()))
                if imgui.button("Cut it up"):
                    self._set_to(c, "scrap")
                imgui.same_line()
                n = W.TONNES[ds.spec_of(d["kind"])["size"]] * (1.25 if d["whole"] else 1.0)
                imgui.text_disabled(f"gives {n:.0f} t: " + ", ".join(f"{n * s:.0f} of {GOODS[g][0].lower()}"
                                                                     for g, s in W.SORTS if n * s >= 0.5))
                if imgui.small_button("Push it out"):
                    u.dock_clear(c)
            imgui.separator()
            imgui.pop_id()

    def _set_to(self, c, what):
        if self.u.dock_work(c, what):
            self.sound("ui_error", 0.3)
        else:
            self.sound("arc_weld", 0.4)
            self.save()

    def page_police(self, f):
        from andopy_gui.maker.cosmos_menu import big, credits, off
        u, sc = self.u, self.sc
        for who in self._fines():
            n = u.fine(who)
            big(f"Wanted by {FACTIONS[who]['name']}")
            imgui.text_wrapped(f"Their police shoot at you on sight. They'll have forgotten in "
                               f"{(u.you.more['wanted'][who][0] - u.time) / ds.HOUR:.0f} hours, or for a fine.")
            off(n <= u.you.money)
            if imgui.button(f"Pay it: {credits(n)}###fine{who}") and sc.settle(who):
                self.sound("coin", 0.4)
                self.note(f"{FACTIONS[who]['name']} has nothing against you now")
            imgui.end_disabled()
            imgui.separator()
        m = self._police()
        if m is None:
            return
        kind = m.rack[W.CELL][0]
        big(f"The {m.name}")
        imgui.text_wrapped(f"One of her four clamps has a pirate's {ds.called(kind)} in it, shot about but in one "
                           "piece. It'll be broken up when she gets in. Her captain might be talked round. Or not: "
                           "offering is a crime, if it isn't taken.")
        for i, (share, words) in enumerate(OFFERS):
            if imgui.radio_button(f"{words}: {credits(sc.bribe_price(m, share))}###offer{i}", self.share == i):
                self.share = i
        share = OFFERS[self.share][0]
        odds = sc.bribe_chance(m, share)
        imgui.text_disabled("You'd say " + ("they'd never" if odds < 0.25 else "it isn't likely" if odds < 0.45 else
                                            "it could go either way" if odds < 0.6 else "they're listening"
                                            if odds < 0.8 else "that's as good as done") + ".")
        off(sc.bribe_price(m, share) <= u.you.money)
        if imgui.button("Make the offer"):
            sc.bribe(m, share)
            self.shut()
        imgui.end_disabled()


__all__ = ["Racks", "Toil"]
