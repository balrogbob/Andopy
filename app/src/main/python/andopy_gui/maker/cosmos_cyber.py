"""Machines in people, in a space game: the surgeon's page, how your own body's doing, robots among the crew, and going
after one that's turned on them (or wasn't what it looked like).

Chrome is a part of cosmos_game.Voyage. The rules are procibattle.cybernetics, robots and automata; the looks are
procibattle.hifi.people's (made()).
"""
import math

import numpy as np

from andopy_gui import hud, imgui, rumble
from procibattle import cybercity, cybernetics as Y, outland as O, robots, rpg
from procibattle.hifi import people

GOLD, RED, BLUE, GREEN = (255, 214, 120), (255, 110, 84), (130, 200, 255), (140, 240, 170)
ENERGY = (250, 230, 110)
AGAIN = 5.0  # seconds to say it twice in
DOCTOR = "No names. Lie down, and tell me what you'd like to stop being bad at."


def credits(n):
    return f"{n:,.0f}".replace(",", " ")


def shade(p):
    """A part's colour, by how rare it is."""
    r, g, b = rpg.RARITIES[p["rarity"]]["colour"]
    return r / 255, g / 255, b / 255, 1.0


class Chrome:
    """For Voyage."""

    # ------------------------------------------------------------------ how you look, and are
    def _remade(self, looks):
        """Your looks, with what's been done to you."""
        make = "borg" if Y.borg(self.u) else "cyborg" if Y.is_cyborg(self.u) else ""
        return dict(looks, people=people.made(looks["people"], make)) if make else looks

    def body_bars(self):
        """Health, shield and (a borg's) energy, for a corner of the screen: (label, how full, colour)."""
        u, g = self.u, O.foot(self.u)
        out = [("Health", g["health"] / Y.most(u), (120, 230, 170)),
               ("Shield", g["shield"] / max(1.0, Y.shield(u)), BLUE)]
        if Y.trades(u):
            out.append(("Energy", Y.borg(u)["power"], ENERGY if Y.borg(u)["power"] > 0.15 else RED))
        return out

    def heal(self):
        """What you do about being hurt: a medkit, or (a borg's way) metal and scrap, and energy from cells."""
        u, pack = self.u, self.u.you.pack
        if Y.trades(u):
            got = Y.charge(u) if Y.borg(u)["power"] < 0.3 else Y.mend(u) or Y.charge(u)
            self.sound("craft_done" if got else "ui_error", 0.4)
            if not got:
                self.say("Metal or scrap to mend with, or cells to run on" if O.foot(u)["health"] < Y.most(u) * 0.98
                         else "You're whole", 1.6)
            return bool(got)
        ok = O.eat(u, "medkit")
        self.sound("heal" if ok else "ui_error", 0.4)
        if not ok:
            self.say("No medkits" if not pack.get("medkit") else "You're whole", 1.4)
        return ok

    def _body_event(self, e):
        """What a fight or a walk says of your body: whether it was one of these."""
        if e[0] == "power":
            self.say("Energy low: cells, a shelter or your ship" if e[1] == "low" else "You're out of energy", 3.0)
            self.sound("alarm", 0.3, 0.8 if e[1] == "low" else 0.6)
        elif e[0] == "spared":
            self.say("Your heart starts itself again", 3.0)
            self.sound("shield_up", 0.5, 0.7)
            rumble.pulse(0.4, 0.8)
        elif e[0] == "part":
            self.note(f"Salvaged: {e[1]['name']} ({Y.SLOTS[e[1]['slot']][0].lower()}). A surgeon could fit it")
            self.sound("discovery", 0.4)
        elif e[0] == "unmasked":
            self.say("That isn't a person", 4.0)
            self.sound("alarm", 0.5, 1.2)
            self.shake = max(self.shake, 0.4)
            rumble.pulse(0.3, 0.6)
        else:
            return False
        return True

    # ------------------------------------------------------------------ those who do it
    def surgeon_here(self):
        """The place with somebody to see about it, from where you are; or None."""
        u = self.u
        p = u.places.get(u.you.place)
        if self.land is not None and self.land.city is not None and self.mode in ("foot", "deck"):
            p = self.land.city.p if self.mode == "deck" and self.door is not None and (
                self.door.what == "clinic" or self.door.what == "mega" and
                cybercity.STOPS[self.level][2] == "clinic") else None
        how = u.surgeon(p)
        if how == "alley" and p.id not in Y.settings(u).get("seen", ()):
            return None  # (nobody'll tell you: you have to find them)
        return p if how else None

    def _doctor(self):
        """Somebody on this deck, if this is one of those stations."""
        u, d = self.u, self.deck
        p = u.places.get(u.you.place)
        d.doctor = None
        if self.house or self.arc_level or p is None or u.surgeon(p) != "alley":
            return
        some = [f for f in d.folk if not f.what and f.stays] or [f for f in d.folk if not f.what]
        if some:
            f = max(some, key=lambda f: (math.dist(f.at, d.at), f.name))
            f.what, f.stays, f.path, f.role = "alley", True, [], "civilian"
            f.clip = f.clip if f.clip in ("sit", "work") else "idle"
            d.doctor = f

    def _cyber_use(self, t):
        """For _use_inside: whether it was the doctor, or somebody who ought to have a pulse."""
        u = self.u
        if not isinstance(t, O.Folk):
            return False
        if t.what == "alley":
            seen = Y.settings(u).setdefault("seen", [])
            if u.you.place not in seen:
                seen.append(u.you.place)
                self.did("alley")
            self.talking = t
            self.said(t.name, DOCTOR)
            self.open("Body")
            return True
        wolf = getattr(self.deck, "wolf", None)
        if wolf and wolf[0] is t and u.suspects():
            self.talking = t
            self.said(t.name, O.chat(u, t.name, self.deck.faction))
            self.note("No pulse, no breath: that isn't a person. Get your gun ready", False)
            self.sound("alarm", 0.25, 1.5)
            wolf[1] = min(wolf[1], 5.0)
            return True
        return False

    def _suspect(self, t):
        """For somebody you talk to in a town."""
        m = self.land.mobs.get(t.more.get("mob", -1)) if self.land is not None else None
        if m is not None and "wolf" in m.look and self.u.suspects():
            self.note("No pulse, no breath: that isn't a person. Get your gun ready", False)
            self.sound("alarm", 0.25, 1.5)
            m.look["wolf"] = min(m.look["wolf"], 5.0)

    # ------------------------------------------------------------------ the one that's loose
    def _cyber_live(self, dt):
        """While you're about a deck, or your ship."""
        sc, d = self.sc, self.deck
        if d is None or self.then is not None or self.state != "play":
            return
        if self.mode == "deck":
            if not hasattr(d, "doctor"):
                self._doctor()
            if not self.house and self.door is None and not self.arc_level and self.seat is None and sc.watch(d, dt):
                p = self.u.places[sc.docked]
                self._loose(sc.unmask, self._station_model(p))

    def _loose(self, start, m):
        """A fight begins, in the rooms you're in."""
        if m is None or m.interior is None:
            return
        self.deck = start(m.interior, self.deck)
        self.rooms, self.mode, self.near, self.talking, self.seat = m, "raid", None, None, None
        self.tracers, self.dare = [], 0.0
        if self.state == "menu":
            self.shut()

    def hunt(self):
        """You go after the robot that's loose aboard your ship: whether there is one."""
        if self.mode != "aboard" or not self.sc.may_face():
            return False
        c = self.u.ship
        self._loose(self.sc.face, self.pic.store.get(("aboard", c.kind, c.style), 0.0))
        if self.mode == "raid":
            self.say(f"Find {self.deck.wolf.name}", 3.0)
            self.sound("alarm", 0.35, 0.9)
        return self.mode == "raid"

    def _loose_over(self):
        """Back to how things were, once it's been stopped, or you have."""
        d, sc = self.deck, self.sc
        lost, name = d.lost, d.wolf.name
        how, won, got = sc.quiet_again()
        f = O.foot(self.u)
        self.rooms, self.near, self.tracers = None, None, []
        if how == "mutiny":
            at, yaw = d.at, d.yaw
            self._aboard()
            if won and self.deck is not None:
                self.deck.at, self.deck.yaw, self.deck.y = at, yaw, d.y
        else:
            p = self.u.places[sc.docked]
            self.deck = O.Deck(d.inn, p.owner, p.seed + int(self.u.time // 900), at=d.at if won else None, yaw=d.yaw)
            self.deck.wolf, self.mode = (), "deck"
        if won:
            self.sound("quest_complete", 0.5)
            self.did("rogue" if how == "mutiny" else "impostor")
            if how == "impostor":
                p = self.u.places[sc.docked]
                self.say(f"It's down. {p.name} won't forget it", 4.0)
                self.note(f"{credits(robots.REWARD)} credits from the people of {p.name}")
                self._body_event(("part", got))
            else:
                self.say(f"{name} is down", 3.0)
        else:
            bill = min(self.u.you.money, 400.0)
            self.u.you.money -= bill
            f["health"], f["shield"] = Y.most(self.u) * 0.6, 0.0
            self.fade = 1.0
            self.reading, self.state = ["You wake", "Somebody carried you to the medic's bay. " + (
                f"The guards stopped it in the end, after {lost} had died." if lost > 1 else
                "The others stopped it in the end.") + (f" The bill is {credits(bill)} credits." if bill else ""),
                None], "read"
        self.save()

    def _hud_loose(self, dl, f, k):
        """In a Rampage: what's to be done, on the line where the marines are counted."""
        d = self.deck
        text = f"{d.wolf.name}: {max(0, d.wolf.hits)} hits left in it" if not d.over else "It's down"
        return text, RED if not d.over else GREEN

    def _hud_seen(self, dl, f, k, B):
        """Foes your eyes make out through walls."""
        d = self.deck
        if B is None or not Y.body(self.u)["sight"]:
            return
        for o in d.up("theirs"):
            if Y.reach(self.u, o.at, d.at) and not d.sees(d.at, o.at):
                x, y, ok = self.spot(f, (B @ np.array([o.at[0], o.y + 1.1, o.at[1], 1.0]))[:3])
                if ok:
                    dl.add_quad((x, y - 7 * k), (x + 5 * k, y), (x, y + 7 * k), (x - 5 * k, y), hud.col(RED, 0.7), 1.6)

    def _hud_mutiny(self, dl, f, k):
        """When there's trouble aboard, and you're not seeing to it yet."""
        q = self.u.mutiny
        if q is None or q["ship"] != self.u.ship.id or self.mode not in ("fly", "aboard"):
            return
        hacked = f" Her {' and '.join(q['hacked'])} are off." if q["hacked"] else ""
        text = f"{q['hand']['name']} is loose aboard.{hacked}"
        hud.text(dl, (f.width / 2, f.height * 0.17), RED, text, 16 * k, centre=True)
        if self.sc.may_face():
            text = (f"{self.press('p', 'P', 'HUNT')}: go after it" if self.mode == "aboard" else
                    "Leave the helm, and go after it" if self.ctl.touch and not self.ctl.pads.active else
                    f"{self.press('u', 'U', 'leave the helm')}: leave the helm, and go after it")
            hud.text(dl, (f.width / 2, f.height * 0.17 + 21 * k), GOLD, text, 14 * k, centre=True)

    # ------------------------------------------------------------------ pages
    def _cyber_pages(self):
        u = self.u
        if not Y.settings(u)["on"]:
            return []
        if self.surgeon_here() is not None or Y.augments(u) or Y.spares(u) or Y.borg(u):
            return [("Body", self.page_body)]
        return []

    def _part_line(self, q):
        imgui.text_colored(shade(q), f"{q['name']}{', badly fitted' if q.get('botched') else ''}")
        imgui.same_line()
        imgui.text_disabled(f"{q['rarity']}, level {q['level']}:  " + ",  ".join(Y.lines(q)[:4]))

    def page_body(self, f):
        """What's in you, what could be, and full conversion."""
        u, p, g = self.u, self.surgeon_here(), O.foot(self.u)
        gold = (1.0, 0.85, 0.5, 1.0)
        how, b = u.surgeon(p), Y.borg(u)
        imgui.text_colored(gold, f"Health {g['health']:.0f} of {Y.most(u):.0f},  shield {Y.shield(u):.0f}" + (
            f",  energy {b['power'] * 100:.0f}%" if Y.trades(u) else ""))
        if b is not None:
            imgui.text_wrapped("Full conversion. You need no air and no suit." + (
                " Medkits, meals and rest do nothing for you: metal or scrap mends you, and you run on energy, from "
                "cells, a shelter or your ship." if Y.trades(u) else ""))
            if Y.trades(u):
                if imgui.button("Mend: 2 metal or 4 scrap"):
                    self.sound("craft_done" if Y.mend(u) else "ui_error", 0.4)
                imgui.same_line()
                if imgui.button(f"Charge: {Y.CELLS} cells"):
                    self.sound("shield_up" if Y.charge(u) else "ui_error", 0.4)
        if how == "alley":
            imgui.text_wrapped("Cheaper here, and better parts than you'd think. But there's no licence on the wall: "
                               "one time in eight it goes wrong, and what's fitted does less than it should.")
        elif not how:
            imgui.text_disabled("A cyber city's clinics fit these. So, they say, does somebody on a station or two.")
        imgui.spacing()
        for slot, (name, does, _) in Y.SLOTS.items():
            q = Y.augments(u).get(slot)
            imgui.push_id("a" + slot)
            imgui.text(f"{name}:")
            imgui.same_line()
            if q is None:
                imgui.text_disabled(f"your own.  {does}")
            else:
                self._part_line(q)
                if how:
                    imgui.same_line()
                    if imgui.small_button(f"Out: {credits(u._asks(p, Y.FITTING))}"):
                        self.sound("equip" if u.take_out(p, slot) else "ui_error", 0.4)
            imgui.pop_id()
        if Y.spares(u):
            imgui.text_colored(gold, "Parts you have with you")
            for i, q in enumerate(list(Y.spares(u))):
                imgui.push_id(f"s{i}")
                if how:
                    self._fit_button(p, q)
                    if imgui.small_button(f"Sell: {credits(q['value'] * (0.2 if q.get('botched') else 0.33))}"):
                        u.sell_part(p, q)
                        self.sound("coin", 0.35)
                    imgui.same_line()
                imgui.text(f"{Y.SLOTS[q['slot']][0]}:")
                imgui.same_line()
                self._part_line(q)
                imgui.pop_id()
        if not how:
            return
        imgui.text_colored(gold, "To be had here, put in")
        for q in sorted(u.implants(p), key=lambda q: (list(Y.SLOTS).index(q["slot"]), q["value"])):
            imgui.push_id(f"i{q['slot']}{q['seed']}")
            self._fit_button(p, q)
            imgui.text(f"{Y.SLOTS[q['slot']][0]}:")
            imgui.same_line()
            self._part_line(q)
            imgui.pop_id()
        if b is None:
            self._conversion(p)
        self._crew_surgery(p)

    def _fit_button(self, p, q):
        u, cost = self.u, self.u.implant_cost(p, q)
        imgui.begin_disabled(cost > u.you.money)
        if imgui.small_button(f"Fit: {credits(cost)}"):
            self._fitted(u.implant(p, q), q["name"])
        imgui.end_disabled()
        imgui.same_line()

    def _fitted(self, how, name):
        if not how:
            self.sound("ui_error", 0.3)
            return
        self.sound("arc_weld", 0.4)
        self.note(f"{name}: " + ("you hardly felt it" if how == "well" else "something went wrong. It works, after a "
                                 "fashion"), how == "well")
        self.did("augment")
        if len(Y.augments(self.u)) == len(Y.SLOTS):
            self.did("chromed")

    def _conversion(self, p):
        u, cost = self.u, self.u.convert_cost(p)
        imgui.separator()
        imgui.text_colored((1.0, 0.85, 0.5, 1.0), "Full conversion")
        imgui.text_wrapped("Everything but the brain. 200 more health, a stronger shield, faster, higher, harder "
                           "hitting, and no need of air or a suit, in space or anywhere. Power armour still goes "
                           "on over it.")
        if Y.settings(u)["trade"]:
            imgui.text_wrapped("Medkits, meals and rest won't help you any more: you're mended with metal or scrap, "
                               "and run on energy. The Aumbrel, the Thicket and some of the League will think less of "
                               "you; "
                               "machines will think more. There's no way back.")
        imgui.begin_disabled(cost > u.you.money)
        sure = self.t < getattr(self, "convert_t", 0.0)
        if imgui.button(f"{'Quite sure? There is no way back. ' if sure else ''}Convert me: {credits(cost)}###convert"):
            if not sure:
                self.convert_t = self.t + AGAIN * 2
            else:
                self.convert_t = 0.0
                if how := u.convert(p):
                    self.fade = 1.0
                    self.sound("level_up", 0.5, 0.7)
                    self.did("borg")
                    self.note("You wake up, and nothing hurts" if how == "well" else
                              "You wake up. Nothing hurts, but you'll be thirsty for energy", how == "well")
                    self.save()
        imgui.end_disabled()

    def _crew_surgery(self, p):
        """The same for those who sail with you, if they're here."""
        u = self.u
        some = [(c, h) for c in u.you.ships if c.place == p.id and not c.hired for h in c.crew
                if h.make in ("", "cyborg")]
        if not some or not imgui.collapsing_header(f"Your crew: {len(some)} who'd have it done###crewcut"):
            return
        imgui.text_disabled("A cyborg marine is worth ten, a full conversion twenty. Their wages are 3 and 6 times as "
                            "much.")
        for c, h in sorted(some, key=lambda e: (e[1].job != "marine", -e[1].level))[:24]:
            imgui.push_id(h.id)
            imgui.text(f"{h.name}, {h.title.lower()}, {robots.MAKES[h.make][0].lower() or 'as they were born'}")
            for make in ("cyborg", "borg"):
                if h.make != make:
                    cost = u.refit_cost(p, h, make)
                    imgui.same_line()
                    imgui.begin_disabled(cost > u.you.money)
                    if imgui.small_button(f"{robots.MAKES[make][0]}: {credits(cost)}") and u.refit(p, c, h, make):
                        self.sound("arc_weld", 0.4)
                    imgui.end_disabled()
            imgui.pop_id()

    def _made_of(self, h):
        """For a crew list: words after somebody's name."""
        if not h.make:
            return ""
        mood = f", {robots.mood(h).lower()}" if h.make == "robot" else ""
        return f" ({robots.MAKES[h.make][0].lower()}{mood})"

    def _bonus(self, c):
        """A button: wages again, for everybody aboard."""
        cost = sum(h.wage for h in c.crew)
        if not cost or c.hired:
            return
        imgui.begin_disabled(cost > self.u.you.money)
        if imgui.small_button(f"A bonus all round: {credits(cost)}###bonus") and self.u.bonus(c):
            self.sound("coin", 0.4)
            self.note(f"They'll drink your health aboard the {c.name}")
        imgui.end_disabled()
        if any(h.make == "robot" for h in c.crew):
            imgui.same_line()
            imgui.text_disabled("Robots remember how they're treated.")


__all__ = ["Chrome"]
