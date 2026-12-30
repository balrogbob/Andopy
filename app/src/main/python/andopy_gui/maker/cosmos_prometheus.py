"""The Prometheus in a space sim's picture and pages (rules: procibattle.prometheus).

    Flagship      # for a cosmos_view.Picture: what stands on her deck, the captain's walls, beams and flak
    Captain       # for a cosmos_game.Voyage: her deck and rooms on foot, her two guns, the page "Prometheus", what a
                  # station's gate can send, and what's said when the grey are beaten
"""
import math

import numpy as np

from andopy_gui import imgui
from andopy_gui.maker.cosmos_arc import seats_of
from procibattle import deepspace as ds, homes, prometheus as P
from procibattle.hifi import flagship as looks
from procibattle.hifi.geo import place

add, sub, mul, size, unit = ds.add, ds.sub, ds.mul, ds.size, ds.unit
GOLD, RED, FINE = (1.0, 0.8, 0.4, 1.0), (1.0, 0.7, 0.4, 1.0), (0.6, 0.8, 0.65, 1.0)
EMBER = (1.7, 0.85, 0.32)
# what the quarters come with: kind, where (shares of the room), turn and colour
FIRST = (("rug", 0.42, 0.62, 90, 6), ("double bed", 0.70, 0.08, 0, 6), ("wardrobe", 0.32, 0.03, 0, 0),
         ("desk", 0.96, 0.62, 270, 0), ("sofa", 0.42, 0.95, 180, 6), ("low table", 0.42, 0.72, 0, 0),
         ("fire", 0.03, 0.88, 90, 0), ("lamp", 0.72, 0.95, 0, 0), ("fern", 0.95, 0.95, 0, 0))


def quarters(u):
    """The captain's: a homes home, with what came with it."""
    q = u.you.more.setdefault("prometheus", {"since": u.time, "made": u.time})
    home = q.get("home")
    if home is None:
        home = q["home"] = homes.new()
        rooms, clear = looks.home_rooms(), looks.home_clear()
        x0, z0, x1, z1 = rooms[0]
        for kind, a, b, turn, hue in FIRST:
            if kind not in homes.CATALOGUE:
                continue
            w, d = homes._sides(kind, turn)
            x = min(max(x0 + a * (x1 - x0), x0 + w + 0.05), x1 - w - 0.05)
            z = min(max(z0 + b * (z1 - z0), z0 + d + 0.05), z1 - d - 0.05)
            x, z, turn = homes.snap(kind, rooms, (x, z), turn)
            homes.put(home, rooms, kind, (x, z), turn, hue, clear)
    return home


def hers(m):
    """Whether a Model is her rooms."""
    return getattr(m, "key", ())[:2] == ("aboard", P.KIND)  # (a station's Floor has none)


# --------------------------------------------------------------------------- how it's drawn
class Flagship:
    """What a Picture has of it."""

    def _on_deck(self, o, M, far, own=False):
        """One that stands on one of her pads. M: hers."""
        p, _ = P.hold_of(o.pad - 1)
        m = self.store.ship(o.kind, o.style, o.paint, 1.0 if far < 300 else 0.5)
        foot = getattr(getattr(m, "made", None), "foot", None)
        if foot is None:
            return
        self.ship_at(o.kind, o.style, o.paint, M @ place((p[0], p[1] - foot, p[2])), far, gear=True, own=own,
                     glow=False)

    def _flag_rooms(self, game, m, B):
        """For _inside: what's in her rooms besides them, B being their matrix."""
        if not hers(m):
            return
        home = quarters(game.u)
        w = self.store.get(("cabin", home["wall"], home["floor"]), 0.4)
        if w is None or "inside" not in w.things:  # (as it was, while the painters are at it)
            w = self.store.models.get(getattr(self, "_cabin", None))
        else:
            self._cabin = w.key
        if w is not None and "inside" in w.things:
            w.used = self.store.now
            self.outs.append((w.things["inside"], B))
        M = B @ np.linalg.inv(m.interior.frame)
        for o in game.u.on_pads(game.u.ship):
            if o is not None:
                self._on_deck(o, M, 20.0)

    def pocketed(self, at, long):
        """Something goes into her pocket, or comes out of it."""
        c = self.game.sc.ship
        ring = ds.qturn(c.q, P.RING)
        for r, k in ((0.8, 1.0), (4.0, 0.25)):
            self.ray(ring, at, mul(EMBER, k), r, 1.1)
        self.ring(at, long * 1.6, EMBER, 0.9)
        self.ring(at, long * 0.9, mul(EMBER, 0.6), 1.3)
        self.ring(ring, 34.0, EMBER, 0.7)
        self.flash.append([at, long * 1.5, EMBER, 0.55, 0.55])
        self.sparks.burst(at, 46, long * 0.8, (1.0, 0.6, 0.25), long * 0.02 + 0.3, 1.3, (0.0, 0.0, 0.0), long * 0.4)

    def flak(self, a, at, r):
        """A shell of hers goes off."""
        self.ray(a, at, (1.1, 0.75, 0.35), 0.35, 0.10)
        self.flash.append([at, r * 0.5, (1.0, 0.72, 0.42), 0.28, 0.28])
        self.sparks.burst(at, 22, r * 1.6, (1.0, 0.6, 0.25), r * 0.02, 0.5)
        self.sparks.burst(at, 9, r * 0.25, (0.30, 0.26, 0.24), r * 0.14, 1.5, (0.0, 0.0, 0.0), r * 0.12)


# --------------------------------------------------------------------------- on foot, at her guns, and the pages
class Captain:
    """What a Voyage has of it. at_gun: (the Deck you left, the view you had) while you're at one of her guns."""
    at_gun, finale, _hers = None, None, None

    def flag_here(self):
        """Whether you're walking about in her."""
        return self.mode == "aboard" and self.u.ship.kind == P.KIND

    def _flag_step(self):
        """Each frame."""
        if self.at_gun is not None and (not self.sc.seat or self.mode != "fly"):
            self._gun_left()
        if not self.flag_here() or self.deck is None:
            return
        d, u = self.deck, self.u
        inn = d.inn
        if self._hers is None or self._hers[0] is not inn:
            self._hers = [inn, list(inn.blocks), None]
        home = quarters(u)
        some = [(o, looks.PAD_AT[i]) for i, o in enumerate(u.on_pads(u.ship)) if o is not None]
        sign = tuple(map(tuple, home["things"])), tuple(o.id for o, _ in some)
        if sign == self._hers[2]:
            return
        blocks = []
        for o, (x, z) in some:
            long = ds.spec_of(o.kind)["long"]
            w, e = long * 0.16 + 0.3, long * 0.40
            if abs(d.at[0] - x) < w + 0.4 and abs(d.at[1] - z) < e + 0.4:
                return  # (you're where she's to stand)
            blocks.append((x - w, z - e, x + w, z + e))
        self._hers[2] = sign
        inn.blocks[:] = self._hers[1] + homes.blocks(home) + blocks
        d.spots = [s for s in d.spots if s.room != "home"] + seats_of(home)

    def _flag_near(self):
        """A ship on her deck that you're standing by, or None."""
        if not self.flag_here() or self.parked:
            return None
        x, z = self.deck.at
        for i, o in enumerate(self.u.on_pads(self.u.ship)):
            if o is not None:
                a, b = looks.PAD_AT[i]
                long = ds.spec_of(o.kind)["long"]
                if abs(x - a) < long * 0.16 + 3.0 and abs(z - b) < long * 0.40 + 3.0:
                    return o
        return None

    def _flag_words(self, t):
        """What's by you, for the prompt, or None if it's none of this."""
        if not self.flag_here():
            return None
        if hasattr(t, "pad"):
            return f"take the {t.name} out"
        what = getattr(t, "what", "")
        if what.startswith("gun "):
            return f"take {P.SEATS[what[4:]].lower()}"
        return {"terminal": "sit down at the terminal", "crafting": "see to your things at the bench"}.get(what)

    def _flag_use(self, t):
        """Whether that was one of these, and has been seen to."""
        if self._flag_words(t) is None or getattr(t, "what", "") == "terminal":
            return False
        if hasattr(t, "pad"):
            self._dim(lambda: self.switch_to(t), f"Aboard the {t.name}")
        elif t.what == "crafting":
            self.open("Pack")
        else:
            self.man_gun(t.what[4:])
        return True

    # ------------------------------------------------------------------ her guns
    def man_gun(self, which):
        """You sit down at one of them, "port" or "starboard"."""
        why = self.sc.take_gun(which)
        if why:
            self.note(why, False)
            self.sound("ui_error", 0.3)
            return False
        if self.at_gun is None:
            self.at_gun = (self.deck if self.mode == "aboard" else None), self.view
        self.mode, self.deck, self.near, self.view = "fly", None, None, "chase"
        self.say(f"{P.SEATS[which]} is yours. {self._flag_key()}: get up", 3.0)
        if self.sc.auto and self.u.piloted(self.u.ship):
            self.said(self.pilot_name(), "I have the helm. Shoot straight.")
        self.sound("lever", 0.4, 1.2)
        return True

    def _gun_left(self):
        """Up again: to where you were."""
        (deck, view), self.at_gun = self.at_gun, None
        self.sc.take_gun("")
        if self.mode == "fly":
            self.view = view
            if deck is not None and self.u.ship.kind == P.KIND and not self.parked and self.sc.hull > 0:
                self.mode, self.deck, self.near = "aboard", deck, None

    def _flag_key(self):
        """What to press for her page, or to get up from a gun."""
        return "hold Scan, press Missile" if self.ctl.pads.active else self.press("y", "Y", "POWER")

    def _flag_trick(self):
        """Her key: up from the gun, or the page."""
        if self.sc.seat:
            self._gun_left()
            self.sound("lever", 0.4, 0.9)
        else:
            self.open("Prometheus")
        return True

    def _flag_lines(self):
        """For the corner of the screen."""
        if self.u.ship.kind != P.KIND or self.sc.suited:
            return []
        if self.sc.seat:
            return [(P.SEATS[self.sc.seat], "gold")]
        full, room = self.u.pocket(self.u.ship)
        near = len(self.sc.beamable()) if not self.parked else 0
        return [(f"Pocket {full} of {room}: {self._flag_key()}" +
                 (f", {near} near enough" if near else ""), "green")]

    def _flag_event(self, e):
        """One of a Scene's events, if it's about this. Whether it was."""
        if e[0] == "beam":
            self.pic.pocketed(e[1], e[2])
            self.sound("warp_in", 0.45, 1.5 if e[3] == "out" else 1.1, at=self.afar(e[1]))
            self.did("beam")
            return True
        if e[0] == "prize":
            for k in (0.8, 1.5, 2.6):
                self.pic.ring(e[1], e[2] * k, mul(EMBER, 1.2 / k), 0.8 + k)
            self.pic.flash.append([e[1], e[2] * 1.6, EMBER, 1.2, 1.2])
            self.sound("warp_in", 0.6, 0.6)
            return True
        if e[0] == "flak":
            self.pic.flak(e[1], e[2], e[3])
            far = size(e[2])
            if far < 5000:
                self.sound("explosion", 0.20 / (1 + far / 1500), 1.9, at=self.afar(e[2]))
            return True
        return False

    # ------------------------------------------------------------------ her page
    def _flag_pages(self):
        return [("Prometheus", self.page_prometheus)] if self.u.prometheus() is not None else []

    def _her_ship(self, o, words=""):
        """A line for a ship in there."""
        z = ds.spec_of(o.kind)
        imgui.text(f"The {o.name}, {ds.called(o.kind)}")
        imgui.same_line()
        imgui.text_disabled(f"hull {o.hull * 100:.0f}%, takes {P.weighs(o)}" +
                            ("" if self.u.piloted(o) else ", nobody to fly her") + words)
        return z

    def _got(self, why):
        if why:
            self.note(why, False)
        self.sound("ui_error" if why else "ui_confirm", 0.35)

    def page_prometheus(self, f):
        from andopy_gui.maker.cosmos_menu import big, off
        u, sc = self.u, self.sc
        c = u.prometheus()
        aboard = u.ship is c
        out = aboard and not sc.docked and not self.parked and not sc.suited
        full, room = u.pocket(c)
        big(f"The {c.name}, in {u.systems[c.system].name}" + (" (you're aboard her)" if aboard else ""))
        imgui.progress_bar(full / room, (-1, 16), f"The pocket: {full} of {room}")
        imgui.text_disabled("A small ship takes 1, a medium one 10. What's on the deck takes nothing.")
        # what's out there
        near = sc.beamable() if out else []
        if near:
            big("Near enough to be brought in")
            why = sc._beams()
            for m in near:
                o = u.craft(m.craft)
                imgui.push_id(f"near{o.id}")
                off(not why)
                if imgui.small_button("Beam her in"):
                    self._got(sc.beam_in(m))
                imgui.end_disabled()
                imgui.same_line()
                self._her_ship(o, f", {size(m.last) / 1000:.1f} km off")
                imgui.pop_id()
        big("On the deck")
        for i, o in enumerate(u.on_pads(c)):
            imgui.push_id(f"pad{i}")
            if o is None:
                imgui.text_disabled(f"Pad {i + 1}, for a {'medium' if P.PADS[i] == 'M' else 'small'} ship: empty")
            else:
                if imgui.small_button("Into the pocket"):
                    self._got(u.to_pocket(o))
                imgui.same_line()
                self._send_off(o, out, off)
                self._her_ship(o)
            imgui.pop_id()
        big("In the pocket")
        held = [o for o in u.aboard(c) if not o.pad]
        if not held:
            imgui.text_disabled("Nothing. Ships of yours within 5 km can be beamed in, and small and medium ones can "
                                "come aboard by themselves.")
        for o in held:
            imgui.push_id(f"in{o.id}")
            off(out and not sc._beams())
            if imgui.small_button("Beam her out"):
                self._got(sc.beam_out(o))
            imgui.end_disabled()
            imgui.same_line()
            off(u.free_pad(c, o) > 0)
            if imgui.small_button("Onto the deck"):
                self._got(u.to_pad(o))
            imgui.end_disabled()
            imgui.same_line()
            self._send_off(o, out, off)
            self._her_ship(o)
            imgui.pop_id()
        big("Drones")
        left = u.next_drone()
        have = sum(c.drones.values())
        so = "that's all she has room for" if left is None else \
            f"another in {left / 60:.0f} minutes" if left > 90 else f"another in {left:.0f} seconds"
        imgui.text(f"{have} of {c.bays}; {so}. {P.OUT} can be out at a time.")
        imgui.text_disabled("She makes them out of nothing, one every hour of the day out here.")
        if out:
            big("Her guns")
            for which, name in P.SEATS.items():
                if imgui.button(f"Take {name.lower()}"):
                    self.shut()
                    self.man_gun(which)
                    return
                imgui.same_line()
            imgui.text_disabled("The rest see to themselves")
        self._her_gates(off, big)

    def _send_off(self, o, out, off):
        """Buttons for one that's aboard: out by herself, or with you."""
        off(out and self.u.piloted(o))
        if imgui.small_button("Launch her"):
            self._got("" if self.sc.launch(o) else "Not now")
        imgui.end_disabled()
        imgui.same_line()
        off(out)
        if imgui.small_button("Fly her yourself"):
            self.switch_to(o)
        imgui.end_disabled()
        imgui.same_line()

    def _her_gates(self, off, big):
        """What stations with gates can do for her."""
        for p in self.u.places.values():
            if p.owner == "you" and p.kind == "genome" and self.u.has_module(p, "gate"):
                self._gate_of(p, off, big)

    def _gate_of(self, p, off, big):
        """A station's gate: what could go through it, either way."""
        u = self.u
        big(f"The gate at {p.name}, in {u.systems[p.system].name}")
        c = u.prometheus()
        if c is None:
            imgui.text_wrapped("It opens, on nothing. There's one ship at the other end of it, and whoever has her has "
                               "yet to be beaten.")
            return
        there = [o for o in u.you.ships if o.place == p.id and not o.aboard and o is not c and P.weighs(o) is not None]
        for o, back in [(o, False) for o in there] + [(o, True) for o in u.aboard(c)]:
            why = u.may_beam_back(p, o) if back else u.may_beam(p, o)
            imgui.push_id(f"gate{p.id}{o.id}")
            off(not why)
            if imgui.small_button("Bring her here" if back else "Send her through"):
                (u.beam_back if back else u.beam)(p, o)
                self.sound("warp_in", 0.45, 1.1 if back else 1.5)
                self.did("beam")
            imgui.end_disabled()
            imgui.same_line()
            self._her_ship(o, f": {why.lower()}" if why else "")
            imgui.pop_id()
        if not there:
            imgui.text_disabled("No small or medium ship of yours is docked there")

    # ------------------------------------------------------------------ the end, and what's after it
    def _finale_due(self):
        """Every so often: whether it's time to say that it's over."""
        u = self.u
        if (u.you.more.get("prometheus") or {}).get("waits"):  # (she's to be seen, then)
            return
        if not u.beaten() or u.you.more.get("ended") or self.state != "play" or self.then is not None or \
                self.mode not in ("fly", "aboard", "foot", "deck") or self.sc.combat or self.sc.seat:
            return
        u.you.more["ended"] = u.time
        self.begin_finale()

    def begin_finale(self):
        """It's over, and it goes on."""
        self.finale = {"t": self.t, "view": self.view}
        if self.mode == "fly" and not self.parked:
            self.view = "chase"
        self.open("Prometheus")
        self.sound("quest_complete", 0.6)

    def _finale_eye(self):
        """Round her, slowly, if she's to be seen from here; or None."""
        if self.finale is None or self.mode != "fly" or self.parked or self.sc.docked:
            return None
        sc, c = self.sc, self.u.prometheus()
        m = next((m for m in sc.movers.values() if c is not None and m.craft == c.id), None)
        if c is None or m is None and self.u.ship is not c:
            return None
        at, q = ((0.0, 0.0, 0.0), sc.ship.q) if m is None else (sc.rel(m.ship.at), m.ship.q)
        a = 0.5 + (self.t - self.finale["t"]) * 0.07
        off = ds.qturn(q, (math.sin(a) * 300.0, 95.0 + 25.0 * math.sin(a * 0.7), math.cos(a) * 300.0))
        top = ds.qturn(q, (0.0, 1.0, 0.0))
        return add(at, off), unit(add(mul(off, -1.0), top, -62.0)), top, 50.0

    def _finale_page(self, f):
        """What's said then. Whether it's still up."""
        from andopy_gui.maker.cosmos_menu import credits
        u = self.u
        c, t = u.prometheus(), u.you.tally
        self.window(f, "The last of the grey###finale", 620, 0.94)
        imgui.text_wrapped(
            "They came for people once before, and people won, and made a world with its own sky inside it so that "
            "some would be left if they ever came again. Then everybody forgot. You found it, and woke it, and stood "
            "in the door when they came back. There are none of them left.")
        if c is not None:
            imgui.spacing()
            imgui.text_colored(GOLD, "Whoever built the world left something for whoever kept it.")
            imgui.text_wrapped(f"The {c.name}: room in her for a fleet, in a pocket of nowhere; a deck open to the "
                               "stars; guns for whatever's small and quick; and a good bar. There's only one of her, "
                               "and she's yours.")
        imgui.separator()
        days = u.time / ds.DAY
        rows = [("Days out here", f"{days:.1f}"), ("Systems seen", sum(s.seen for s in u.systems)),
                ("Ships beaten", int(t.get("kill", 0))), ("Jobs done", int(t.get("work", 0))),
                ("Ships of your own", sum(o.yours for o in u.you.ships)),
                ("Stations and bases", sum(p.owner == "you" for p in u.places.values())),
                ("Credits", credits(u.you.money))]
        if imgui.begin_table("sums", 4):
            for name, n in rows:
                imgui.table_next_column()
                imgui.text_disabled(name)
                imgui.table_next_column()
                imgui.text(str(n))
            imgui.end_table()
        imgui.spacing()
        imgui.text_wrapped("That's the end of it, if you want one. It's a big galaxy, though, and it hasn't stopped.")
        go = imgui.button("Go on", (-1, 40))
        imgui.set_item_default_focus()
        imgui.end()
        if go or {"escape", "return"} & self.ctl.tapped and self.t - self.finale["t"] > 0.6:
            self._end_finale()

    def _end_finale(self):
        """On with it."""
        if self.mode == "fly":
            self.view = self.finale["view"]
        self.finale = None
        self.shut()
        c = self.u.prometheus()
        if c is not None and self.u.ship is not c:
            self.note(f"The {c.name} is with you, in {self.u.systems[c.system].name}. Go over to her: the Ships page, "
                      "or Assets")
        self.save()


__all__ = ["Captain", "Flagship", "hers", "quarters"]
