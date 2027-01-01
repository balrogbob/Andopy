"""The pages of a space game (maker/cosmos_game.py): the market, jobs, ships and what's fitted to them, your other ships
and works, the map, what you carry on foot and what can be made of it, the log, and the options."""
import math
import random

from andopy_gui import hud, imgui
from andopy_gui.maker.cosmos_assets import Assets
from andopy_gui.maker.cosmos_draft import Drafts
from andopy_gui.maker.cosmos_reign import Reign
from procibattle import deepspace as ds
from procibattle import crew as C
from procibattle import cybernetics
from procibattle import drones as D
from procibattle import fleets as FL
from procibattle import founding as F
from procibattle import genomeships as GS
from procibattle import outland as O
from procibattle import prototypes as PR
from procibattle import taming
from procibattle import workships as WS
from procibattle.universe import DRONES, FACTIONS, FITTINGS, GOODS, SHIPS, TOP, WORKS, work_name

ORDERS = {
    "stay": "Wait in harbour", "follow": "Come along", "trade": "Trade", "mine": "Mine", "patrol": "Patrol",
    "scout": "Scout", "explore": "Explore", "build": "Build"
}
ANSWERS = {
    "follow": "Falling in", "hold": "Holding here", "dock": "Going in", "salvage": "Seeing what there is",
    "attack": "Going for your target",
    "land": "Coming home", "protect": "Staying close to you", "intercept": "Going out to meet them",
    "screen": "Keeping their fighters off you", "missiles": "Watching for missiles", "hunt": "Going after all of them",
    "scout": "Having a look round", "explore": "Off to see what's out there"
}
KINDS = {
    "outpost": "Outpost", "refinery": "Refinery", "port": "Port", "yard": "Shipyard", "citadel": "Citadel",
    "factory": "Factory", "town": "Town", "gate": "Gate", "belt": "Asteroids",
    "site": "Being built", "ruin": "Ruin", "well": "Sealed ring", "razed": "Nothing left",
    "genome": "Genome station", "anchorage": "Asteroid station",
    "satellite": "Survey satellite", "mines": "Minefield", "platform": "Defence platform"
}
LARGE = {  # what a station's for, for whoever's building one
    "outpost": "Purifies, smelts or gathers sunlight. A roof over your head",
    "refinery": "Ore into metal, gas into fuel", "factory": "Makes up to four goods, of your choosing",
    "port": "Trade, people looking for work, and mercenaries", "yard": "Builds and sells every class of ship",
    "citadel": "Holds a system: heavy guns and thick walls",
    "genome": "Put together out of modules, whatever you like, and it can go to other systems"
}
WIDE, BOTH = imgui.TableColumnFlags_.width_stretch, imgui.TableFlags_.row_bg | imgui.TableFlags_.borders_inner_v


def credits(n):
    return f"{n:,.0f}".replace(",", " ")


def kind_of(p):
    """What a place is, in words."""
    if p.kind == "site":
        return f"{KINDS[p.was]}, being built, {p.built * 100:.0f}%"
    return f"Ruins of a {KINDS[p.was].lower()}" if p.kind == "ruin" else KINDS[p.kind]


def big(text, colour=(1.0, 0.85, 0.5, 1.0)):
    imgui.text_colored(colour, text)


def off(on):
    """Buttons that can't be pressed now are grey."""
    imgui.begin_disabled(not on)


class Pages(Reign, Drafts, Assets):
    """What maker/cosmos_game.Voyage shows when its menu's open."""

    giver = at_bench = None
    amount, picked, whole = 10, None, False
    makes = ["construction", "manufacture", "energy"]

    def open(self, tab=None):
        self.sound("ui_click", 0.3)
        self.tab = tab
        if self.helm.seat and self.state == "play" and self.finale is None:     # (it's on the screen by the chair)
            return
        self.state = "menu"

    def shut(self):
        self.state, self.at_bench, self.sample = "play", None, None
        self.look.take()
        if self.mode != "foot":
            self.giver = None

    def window(self, f, title, width=460, where=0.5):
        if self.helm.paging:
            self.helm.window(title)
            return
        k, wide = max(1.0, imgui.get_font_size() / 13.0), f.width - 16
        if self.sample is not None:  # (with room for a ship beside it)
            imgui.set_next_window_pos((8, f.height * where), imgui.Cond_.always, (0.0, where))
            wide = f.width * 0.56
        else:
            imgui.set_next_window_pos((f.width / 2, f.height * where), imgui.Cond_.always, (0.5, where))
        imgui.set_next_window_size((min(width * k, wide), 0))
        imgui.set_next_window_size_constraints((100, 0), (f.width, f.height - 12))
        W = imgui.WindowFlags_
        imgui.begin(title, None, W.no_collapse | W.no_move | W.no_resize)

    def read(self, f):
        """Something to read, in state "read"."""
        title, text, more = self.reading
        self.window(f, title + "###read", 520, 0.42)
        imgui.text_wrapped(text)
        if more:
            imgui.spacing()
            big(more)
        imgui.spacing()
        go = imgui.button("Go on", (-1, 42))
        imgui.set_item_default_focus()
        imgui.end()
        if go or {"escape", "return", "e", "f"} & self.ctl.tapped:
            self.state, self.reading = "play", None
            self.look.take()

    def menu(self, f):
        """The pages, in state "menu"."""
        if self.finale is not None:
            self._finale_page(f)
            return
        u = self.u
        self.window(f, f"{self.where()}, {u.system.name}:  {credits(u.you.money)} credits###cosmos", 860)
        if not self.helm.paging:
            go = imgui.button("Back", (-1, 36))
            imgui.set_item_default_focus()
            if go or {"escape", "tab"} & self.ctl.tapped:
                self.shut()
        pages = []
        if self._market() is not None:
            pages.append(("Trade", self.page_trade))
        pages.append(("Jobs", self.page_jobs))
        pages.append(("Ships", self.page_ships))
        pages.append(("Crew", self.page_crew))
        if any(c.bays and (u.allows("drones") or c.drones) for c in u.you.ships):
            pages.append(("Drones", self.page_drones))
        if self._builders():
            pages.append(("Build", self.page_build))
        if u.allows("research") or u.allows("building"):
            pages.append(("Designs", self.page_designs))
        if u.allows("research"):
            pages.append(("Research", self.page_research))
        if u.realm or not u.may_declare():
            pages.append(("Realm", self.page_realm))
        if u.mechs or any(u.allows(k) for k in ("mechs", "giants", "armour", "genome")):
            pages.append(("Mechs", self.page_mechs))
        pages = self._city_pages() + pages + self._arc_pages() + self._anchor_pages() + self._base_pages()
        pages += self._toil_pages() + self._world_pages() + self._flag_pages()
        pages += self._cyber_pages() + self._clan_pages()
        pages = self._race_pages() if self.mode == "race" else pages + self._race_pages()
        if self.mates is not None:
            pages.append(("Friends", self.mates.page))
        if self.mode != "race":
            pages += [("Assets", self.page_assets), ("Fleet", self.page_fleet), ("Map", self.page_map),
                      ("Pack", self.page_pack), ("Log", self.page_log),
                      ("Options", self.page_options)]
        if imgui.begin_tab_bar("cosmos"):
            for name, page in pages:
                flags = imgui.TabItemFlags_.set_selected if self.tab == name else 0
                if imgui.begin_tab_item(name, None, flags):
                    if name != "Designs":
                        self.sample = None
                    imgui.begin_child("page", (0, max(140, min(f.height * 0.62, f.height - 150))))
                    page(f)
                    imgui.end_child()
                    imgui.end_tab_item()
            self.tab = None
            imgui.end_tab_bar()
        imgui.end()

    # ------------------------------------------------------------------ the market
    def _amounts(self):
        for n in (1, 10, 50, 250):
            if n != 1:
                imgui.same_line()
            if imgui.radio_button(f"{n} t", self.amount == n):
                self.amount = n
        imgui.same_line()
        if imgui.radio_button("All there's room for", self.amount == 100000):
            self.amount = 100000

    def _market(self):
        """Where trade can be done from here: where you're docked, or what your freight drones can reach."""
        u, sc = self.u, self.sc
        p = u.places.get(u.you.place)
        if p is not None:
            return p if p.market else None
        if sc is None or not u.ship.drones.get("freight drone") or self.mode not in ("fly", "aboard"):
            return None
        near = [(ds.size(sc.rel(q.at)), q) for q in sc.near if q.market and not u.hostile("you", q.owner)]
        far, p = min(near, key=lambda e: e[0], default=(math.inf, None))
        return p if far < sc.reach(u.ship) else None

    def page_trade(self, f):
        u = self.u
        p, c = self._market(), u.ship
        afar = p.id != u.you.place
        if afar:
            big(f"By drone: {len(self.sc.orders)} loads waiting to go" if self.sc.orders else
                "By drone: you needn't dock, only stay within reach")
        imgui.text(f"{p.name}: {KINDS[p.kind].lower()} of {FACTIONS[p.owner]['name']}. You're {u.standing(p.owner)}.")
        if p.hull < 0.9:
            imgui.text_colored((1.0, 0.6, 0.45, 1.0), f"It's been hit: {p.hull *
                                                                        100:.0f}% is standing, and less is made." +
                               (" With the fighting so near, mending is slow." if u.trouble(p) > 0.15 else ""))
        imgui.text(f"The {c.name}'s hold: {c.load + u.held():.0f} of {c.room:.0f} t")
        self._amounts()
        makes = [w for w in p.works if w[0].startswith("line_")]
        if makes and imgui.collapsing_header("What's made here"):
            for w in makes:
                imgui.text_wrapped(self._line(*WORKS[w[0]][:2]))
        goods = sorted(set(p.room) | {g for g in c.cargo if g in p.room}, key=lambda g: (g not in c.cargo, GOODS[g][0]))
        if not goods:
            imgui.text_disabled("Nothing's bought or sold here.")
        elif imgui.begin_table("goods", 6, BOTH):
            for n in ("Goods", "In store", "Aboard", "Buy at", "Sell at", "##do"):
                imgui.table_setup_column(n)
            imgui.table_headers_row()
            for g in goods:
                imgui.table_next_row()
                imgui.push_id(g)
                have = c.cargo.get(g, 0.0)
                full = p.fill(g)
                usual = p.price(g) / GOODS[g][1]
                imgui.table_next_column()
                imgui.text(GOODS[g][0])
                imgui.table_next_column()
                imgui.text(f"{p.stock[g]:.0f} t")
                if full < 0.2:
                    imgui.same_line()
                    imgui.text_colored((1.0, 0.7, 0.4, 1.0), "short")
                imgui.table_next_column()
                imgui.text(f"{have:.0f} t" if have else "")
                imgui.table_next_column()
                col = (0.55, 0.95, 0.65, 1) if usual < 0.85 else (1.0, 0.6, 0.5, 1) if usual > 1.2 else (0.85, 0.9,
                                                                                                         0.95, 1)
                imgui.text_colored(col, f"{p.price(g, 'buy'):.0f}")
                imgui.table_next_column()
                imgui.text(f"{p.price(g, 'sell'):.0f}")
                imgui.table_next_column()
                off(p.stock[g] >= 1 and c.room - c.load - u.held() >= 1)
                if imgui.small_button("Buy"):
                    n = min(self.amount, int(p.stock[g]), int(c.room - c.load - u.held()),
                            int(u.you.money / max(1.0, p.price(g, "buy"))))
                    while n > 0 and p.quote(g, n, "buy") > u.you.money:
                        n = int(n * 0.9)
                    got = 0 if n <= 0 else self.sc.trade("buy", p.id, g, n) if afar else u.buy(g, n)
                    self.sound("coin" if got else "ui_error", 0.35)
                imgui.end_disabled()
                imgui.same_line()
                off(have > 0)
                if imgui.small_button("Sell"):
                    n = min(self.amount, have)
                    got = self.sc.trade("sell", p.id, g, n) if afar else u.sell(g, n)
                    self.sound("coin" if got else "ui_error", 0.35)
                    if got and not afar:
                        self.did("sold", got)
                imgui.end_disabled()
                imgui.pop_id()
            imgui.end_table()
        best = self._tip(p, c)
        if best:
            imgui.text_wrapped(best)

    def _tip(self, p, c):
        """The harbour's word on what to carry (worked out now and then)."""
        u = self.u
        k = p.id, int(u.time // 60), round(c.load)
        if getattr(self, "_tipped", (None, ))[0] != k:
            got = u.deal(p, max(1.0, c.room - c.load), money=u.you.money)
            text = ""
            if got:
                g, n, to, gain = got
                q = u.places[to]
                text = f"They say: {GOODS[g][0].lower()} fetches more at {q.name}, in {u.systems[q.system].name}. " \
                       f"{n:.0f} t would make about {credits(gain)}."
            self._tipped = k, text
        return self._tipped[1]

    # ------------------------------------------------------------------ work
    def page_jobs(self, f):
        u = self.u
        p = u.places.get(u.you.place)
        here = self.giver if self.giver is not None else p
        if here is not None:
            big(f"To be had at {here.name}")
            jobs = list(u.board(p)) if p is not None else []
            foot = []
            town = here if getattr(here, "kind", "") in ("town", "homestead", "desk") else None
            if town is not None and self.land is not None:
                foot = self.land.board(town)
            if not jobs and not foot:
                imgui.text_disabled("Nothing just now. Come back in a while.")
            for j in foot + jobs:
                imgui.push_id(j["id"])
                imgui.text(j["title"])
                imgui.same_line()
                imgui.text_colored((0.6, 0.95, 0.7, 1.0),
                                   f"{credits(j['pay'])}" + ("   on foot" if j.get("foot") else ""))
                imgui.text_wrapped(j["text"])
                if imgui.small_button("Take it on"):
                    why = self.land.accept(j) if j.get("foot") else u.accept(j)
                    self.note(why or f"Taken on: {j['title']}", not why)
                    self.sound("ui_error" if why else "ui_confirm", 0.35)
                imgui.separator()
                imgui.pop_id()
        big("What you've taken on")
        if not u.you.jobs:
            imgui.text_disabled("Nothing. Harbours, towns and homesteads all have work.")
        for j in list(u.you.jobs):
            g = j["goal"]
            imgui.push_id("mine" + j["id"])
            got = f"  {g['got']:.0f}/{g['n']:.0f}" if g["n"] > 1 else ""
            imgui.text(j["title"] + got + ("  (done: go back for the money)" if j.get("ready") else ""))
            imgui.text_wrapped(j["text"])
            if j["until"]:
                left = j["until"] - u.time
                imgui.text_colored((1.0, 0.75, 0.45, 1.0), f"{max(0, left) / 60:.0f} minutes left")
            to = self.goal_of(j)
            if to:
                if imgui.small_button("Set a course"):
                    self.set_course(to)
                imgui.same_line()
            if g["type"] == "bring" and p is not None and g["key"].startswith(p.id):
                if imgui.small_button("Hand over what you have"):
                    self._bring()
                imgui.same_line()
            if not j.get("tale") and imgui.small_button("Give it up"):
                u.drop(j)
            else:
                imgui.new_line()
            imgui.separator()
            imgui.pop_id()

    # ------------------------------------------------------------------ ships
    def page_ships(self, f):
        u = self.u
        p, c = u.places.get(u.you.place), u.ship
        s = c.spec()
        base = ds.spec_of(c.kind)
        big(f"The {c.name}, {ds.called(c.kind)}")
        self._gift(c.kind)
        imgui.text(
            f"Hull {c.hull * 100:.0f}%    hold {c.load + u.held():.0f}/{c.room:.0f} t    missiles {c.missiles}    "
            f"worth {credits(c.worth())}")
        imgui.text_disabled(f"{base['long']:.0f} m long, {s.get('fast', base['fast']):.0f} m/s, stride "
                            f"{s.get('stride', base['stride']) / 1000:,.0f} km/s".replace(",", " ") +
                            ("" if base["lands"] else ", too big to land"))
        if p is None or not (p.dock or p.kind == "town"):
            imgui.text_disabled("Dock somewhere to mend and fit her out.")
            if not self.parked and self.mode in ("fly", "aboard") and not self.sc.suited:
                if imgui.button("Spacewalk"):
                    self.go_outside()
                if base["size"] not in "SM":
                    imgui.same_line()
                    if imgui.button("Take the yacht"):
                        self.get_out()
                imgui.text_disabled("She waits for you with everybody aboard, and she's still yours. Go into a harbour "
                                    "without her, and you can give her pilot orders from there")
            if self.mode == "aboard" and not self.parked:
                if imgui.button("Gravity on" if self.weightless else "Gravity off"):
                    self.weightless = not self.weightless
                    self.sound("lever", 0.5, 0.7 if self.weightless else 1.1)
                imgui.text_disabled("Jets go the way you look; jump kicks off from what's near. In a headset, pull "
                                    "yourself along by what you hold")
            self._cargo(c)
            return
        cost = u.mend(c)
        if cost and imgui.button(f"Mend her and fill the racks: {credits(cost)}"):
            u.pay_mend(c)
            self.sc.hull = c.hull
            self.sound("anvil", 0.35)
        if imgui.begin_table("fit", 4, BOTH):
            for what, (name, _, does) in FITTINGS.items():
                if what == "drones" and not c.bays:
                    continue
                imgui.table_next_row()
                imgui.push_id(what)
                imgui.table_next_column()
                imgui.text(name)
                imgui.table_next_column()
                imgui.text("I" * c.fit.get(what, 0) + "." * (TOP - c.fit.get(what, 0)))
                imgui.table_next_column()
                imgui.text_disabled(does)
                imgui.table_next_column()
                price = u.fitting(c, what)
                if price is None:
                    imgui.text_disabled("the best there is")
                else:
                    off(price <= u.you.money)
                    if imgui.small_button(f"Fit: {credits(price)}") and u.fit(c, what):
                        self._refit()
                        self.sound("anvil", 0.35)
                        self.did("fit")
                    imgui.end_disabled()
                imgui.pop_id()
            imgui.end_table()
        mine = [o for o in u.you.ships if o is not c and o.place == p.id]
        for o in mine:
            imgui.push_id(o.id)
            imgui.text(f"The {o.name}, {ds.called(o.kind)}, is here too")
            imgui.same_line()
            off(not o.hired)
            if imgui.small_button("Fly her"):
                self._take(o)
            imgui.end_disabled()
            imgui.same_line()
            off(o.yours)
            if imgui.small_button("Hired" if o.hired else "Lent to you" if o.lent else
                                  f"Sell her: {credits(o.worth() * 0.62 * (0.4 + 0.6 * o.hull))}"):
                got = u.sell_ship(o)
                self.note(f"Sold for {credits(got or 0)}")
            imgui.end_disabled()
            imgui.pop_id()
        sale = u.for_sale(p)
        only = u.marauder_at()
        if only is not None and only is not p:
            imgui.text_disabled(f"They say the Marauder's for sale: {only.name}, {u.systems[only.system].name}.")
        if sale:
            imgui.separator()
            big("For sale")
            for kind, price in sale:
                q = ds.CLASSES[kind]
                imgui.push_id("buy" + kind)
                lack = u.short(p, kind) if u.is_yard(p) and "!" not in kind else None  # (or she's built already)
                off(price <= u.you.money and not lack)
                if imgui.small_button("Buy"):
                    o = u.buy_ship(kind)
                    if o:
                        self.note(f"The {o.name} is yours")
                        self.sound("quest_complete", 0.4)
                        self.did("ship", len(u.you.ships))
                imgui.end_disabled()
                imgui.same_line()
                name = ds.called(kind).capitalize()
                if PR.is_one(kind):
                    name = f"The {PR.PROTOTYPES[kind]['name']}, {ds.called(kind)}"
                imgui.text(f"{name}: {credits(price)}")
                imgui.same_line()
                imgui.text_disabled(
                    f"{q['long']:.0f} m, {q['fast']:.0f} m/s, shield {q['shield']:.0f}, hull {q['hull']:.0f}" +
                    ("" if q["lands"] else ", can't land"))
                self._gift(kind)
                if kind == "marauder":
                    imgui.text_disabled("The only one there is. Room for 30 marines, "
                                        "and she boards stations from inside")
                if lack:
                    imgui.text_colored((1.0, 0.7, 0.4, 1.0), "    They need " + " and ".join(
                        f"{n} t more {GOODS[g][0].lower()}" for g, n in lack.items()) + " to build her")
                imgui.pop_id()
        self._cargo(c)

    @staticmethod
    def _gift(kind):
        """What a prototype can do."""
        if GS.is_one(kind):
            imgui.push_style_color(imgui.Col_.text, (1.0, 0.55, 0.75, 1.0))
            imgui.text_wrapped("Genome Corp's, and the only one there is. Nothing destroys it: what's left of it is "
                               "whole again after a day left alone. " + (
                                   "Its arms close round a ship of its own class, and it has the use of her guns, her "
                                   "thrusters and her shields besides its own two beams."
                                   if GS.suit(kind) else f"{GS.OUTSIDE} small ships dock outside, on its arms."))
            imgui.pop_style_color()
        if PR.is_one(kind):
            name, does, _, wait = PR.GIFTS[PR.gift(kind)]
            imgui.push_style_color(imgui.Col_.text, (0.55, 0.85, 1.0, 1.0))
            imgui.text_wrapped(f"The only one there is. {name}: {does[0].lower()}{does[1:]}." +
                               (" (Y uses it)" if wait else ""))
            imgui.pop_style_color()

    @staticmethod
    def _line(takes, gives):
        """What a work makes of what."""
        a, b = (", ".join(f"{n} {GOODS[g][0].lower()}" for g, n in e.items()) for e in (takes, gives))
        return f"{a} into {b}" if a else f"{b}, from sunlight"

    def _cargo(self, c):
        if c.cargo.get("construction") and c.hull < 0.995:
            if imgui.button("Mend her with what's in the hold"):
                got = self.u.patch(c)
                self.sc.hull = c.hull
                self.note(f"Mended, with {got:.1f} t of construction supplies")
                self.sound("anvil", 0.35)
        if c.cargo:
            imgui.separator()
            big("In the hold")
            for g, n in list(c.cargo.items()):
                imgui.push_id("drop" + g)
                imgui.text(f"{GOODS[g][0]}: {n:.0f} t")
                imgui.same_line()
                if imgui.small_button("Throw it out"):
                    del c.cargo[g]
                imgui.pop_id()

    def _refit(self):
        """The ship you fly has changed."""
        self.sc.new_ship()
        self._park()

    def _take(self, o):
        if self.u.take(o):
            self.pic.shapes.clear()
            self._refit()
            self.mode, self.deck, self.house = "fly", None, None
            self.sound("ui_confirm", 0.4)
        else:
            self.sound("ui_error", 0.3)

    # ------------------------------------------------------------------ your crews
    def page_crew(self, f):
        u, more = self.u, self.u.you.more
        p = u.places.get(u.you.place)
        bill = u.payroll()
        if bill:
            left = max(0.0, more.get("payday", u.time + C.PAYDAY) - u.time)
            big(f"Wages: {credits(bill)} every {C.PAYDAY / 60:.0f} minutes, next in {left / 60:.0f}")
        ready = u.risers()
        if ready:
            rise = sum(round(C.JOBS[h.job][1] * C.PAY[h.level]) - h.wage for h in ready)
            if imgui.button(f"Promote the {len(ready)} who've earned it: {credits(rise)} more a payday"):
                for h in ready:
                    u.promote(h)
                self._crew_changed()
                self.sound("quest_complete", 0.4)
        hit, on = imgui.checkbox("Promote them as they earn it", bool(more.get("promote")))
        if hit:
            more["promote"] = on
        if any(h.job == "marine" for c in u.you.ships for h in c.crew):
            hit, on = imgui.checkbox("Aim for engines, for the marines to take ships whole", self.sc.low)
            if hit:
                self.sc.low = on
            imgui.text_disabled("Shields down, engines out, then the pods. With a station its shields will do.")
        if self.sc.may_join():
            if imgui.button("Go over to your marines: if you die in there it's over"):
                self.go_along(True)
            imgui.text_disabled("You fly a pod over while they fight on, and join them.")
        if self.can_go_along():
            if imgui.button(f"Send the marines over ({len(self.sc.marines())})"):
                self.shut()
                self._ask()
            imgui.same_line()
            if imgui.button("Go with them: if you die in there it's over"):
                self.go_along(True)
            imgui.text_disabled("You fly a pod over yourself, and fight your way in with them.")
        if self.sc.may_storm() is not None:
            why = self.sc.may_storm()
            off(not why)
            if imgui.button(f"Board {p.name} from inside: if you die in there it's over"):
                self.storm_in(True)
            imgui.end_disabled()
            whose = FACTIONS[p.owner]["name"]
            imgui.text_disabled(why or f"Down the ramp with your marines, to find who commands. {whose} will be your "
                                "enemies from that moment.")
        if self.sc.raid is not None:
            r = self.sc.raid
            imgui.text(f"Boarding {r.name}: {len(r.men)} of yours, about {len(r.foes)} of theirs")
            imgui.same_line()
            if self.mode != "raid" and imgui.small_button("Call them back"):
                self.sc.recall_marines("Pulling out. Coming home.")
        there = u.recruits(p) if p is not None else []
        ships = [u.ship] + [c for c in u.you.ships if c is not u.ship and not c.hired]
        for c in ships:
            crew, bunks = C.BERTHS.get(ds.base(c.kind), (1, 0))
            marines = sum(h.job == "marine" for h in c.crew)
            you = int(c is u.ship)
            imgui.push_id(c.id)
            words = f"The {c.name}, {ds.called(c.kind)}: {len(c.crew) - marines + you} of {crew} berths"
            words += f", {marines} of {bunks} marines" * bool(bunks)
            if imgui.collapsing_header(f"{words}###ship", imgui.TreeNodeFlags_.default_open if you else 0):
                self._crew_of(c, p, there)
            imgui.pop_id()
        if there:
            self._recruits(there, p)
        elif p is None:
            imgui.text_disabled("Harbours and towns are where people look for work.")

    def _crew_of(self, c, p, there):
        u, want = self.u, C.wanted(c.kind)
        self._bonus(c)
        here = p is not None and c.place == p.id
        for job, (name, _, does) in C.JOBS.items():
            mine = [h for h in c.crew if h.job == job]
            if not want[job] and not mine:
                continue
            imgui.push_id(job)
            levels = [sum(h.level == n + 1 for h in mine) for n in range(C.TOP)]
            imgui.text(f"{name}: {len(mine)} of {want[job]}")
            imgui.same_line()
            what = "  ".join(f"{n} at level {i + 1}" for i, n in enumerate(levels) if n)
            imgui.text_disabled(f"{what}   {c.skill(job) * 100:.0f}% as good as can be" if mine else does)
            some = sorted((h for h in there if h.job == job), key=lambda h: h.fee) if here else []
            room = min(u.berths(c, job), max(0, want[job] - len(mine)), len(some))
            for n in sorted({min(1, room), min(10, room), room} - {0}):
                fee = sum(h.fee for h in some[:n])
                off(fee <= u.you.money)
                if imgui.small_button(f"Hire {n}: {credits(fee)}") and u.hire_many(job, n, c):
                    self._crew_changed()
                    self.sound("coin", 0.35)
                    self.did("crew", sum(len(o.crew) for o in u.you.ships))
                imgui.end_disabled()
                imgui.same_line()
            imgui.new_line() if room else None
            if mine and imgui.tree_node(f"Who they are###who{job}"):
                for h in sorted(mine, key=lambda h: (-h.level, -h.xp))[:40]:
                    self._hand(h, c, here)
                if len(mine) > 40:
                    imgui.text_disabled(f"and {len(mine) - 40} more")
                imgui.tree_pop()
            imgui.pop_id()

    def _hand(self, h, c, here):
        """One of your crew: what they are, and what can be done about them."""
        u = self.u
        imgui.push_id(h.id)
        imgui.text(f"{h.name}, {h.title.lower()}{self._made_of(h)}")
        imgui.same_line()
        so = f", {h.xp:.0f} of {C.RISE[h.level]} to the next" if h.level < C.TOP else ""
        imgui.text_disabled(f"level {h.level}{so}, paid {h.wage}" + f", owed {h.owed}" * bool(h.owed))
        if h.ready:
            imgui.same_line()
            if imgui.small_button("Promote"):
                u.promote(h)
                self._crew_changed()
        if here:
            for o in u.you.ships:
                if o is not c and o.place == c.place and u.berths(o, h.job):
                    imgui.same_line()
                    if imgui.small_button(f"To the {o.name}###to{o.id}") and u.move(h, c, o):
                        self._crew_changed()
            imgui.same_line()
            if imgui.small_button("Pay off") and u.dismiss(h, c):
                self._crew_changed()
        imgui.pop_id()

    def _recruits(self, there, p):
        """The best of those looking for work, to be picked by name."""
        u, c = self.u, self.u.ship
        big(f"Looking for work at {p.name}: {len(there)}")
        for h in sorted(there, key=lambda h: (-h.level, h.job))[:16]:
            imgui.push_id(h.id)
            for o in [o for o in u.you.ships if o.place == p.id]:
                off(h.fee <= u.you.money and u.berths(o, h.job))
                if imgui.small_button(("Hire" if o is c else f"For the {o.name}") + f"###{o.id}") and u.hire(h, o):
                    self._crew_changed()
                    self.sound("coin", 0.35)
                    self.did("crew", sum(len(o.crew) for o in u.you.ships))
                imgui.end_disabled()
                imgui.same_line()
            quick = ", quick to learn" if h.knack > 1.2 else ", slow to learn" if h.knack < 0.8 else ""
            imgui.text(f"{h.name}, {h.title.lower()}{self._made_of(h)}")
            imgui.same_line()
            imgui.text_disabled(f"level {h.level}{quick}: {credits(h.fee)} now, {h.wage} a payday")
            imgui.pop_id()

    def _crew_changed(self):
        """She handles as her pilots do."""
        if self.parked and self.u.you.place:
            self._refit()

    # ------------------------------------------------------------------ drones
    def page_drones(self, f):
        u, sc = self.u, self.sc
        p = u.places.get(u.you.place)
        shop = u.sells_drones(p)
        out = sc.drones_out
        if imgui.button("Call the drones home" if out else "Send the drones out", (-1, 34)):
            self.call_drones()
        imgui.text_disabled(f"They go when you're under way, keep within {sc.reach(u.ship) / 1000:.0f} km, and come "
                            "aboard by themselves when you dock, stride or jump.")
        for c in [c for c in u.you.ships if c.bays and (c is u.ship or c.order == "follow" or c.place == u.you.place)]:
            D.ready(c)
            imgui.push_id(c.id)
            n = sum(c.drones.values())
            big(f"The {c.name}: {n} of {c.bays} bays, {D.MOST[ds.spec_of(c.kind)['size']] + int(2 * c.step('drones'))} "
                "out at once")
            for kind, (hold, price, guns, _) in DRONES.items():
                have = c.drones.get(kind, 0)
                if not have and not (shop and c.place == u.you.place and (kind != WS.DRONE or WS.salvages(c.kind))):
                    continue
                imgui.push_id(kind)
                q = ds.DRONES[kind]
                imgui.text(f"{kind.capitalize()}: {have}")
                imgui.same_line()
                words = [f"hull {q['hull']}, {q['fast']} m/s"]
                if hold:
                    words.append(f"holds {hold} t")
                if guns:
                    words.append("a blaster" if guns == 1 else "twin blasters, and a turret that stops missiles")
                imgui.text_disabled(", ".join(words))
                if shop and c.place == u.you.place:
                    off(price <= u.you.money and n < c.bays)
                    if imgui.small_button(f"Buy: {credits(price)}") and u.buy_drone(kind, c):
                        self.sound("coin", 0.35)
                    imgui.end_disabled()
                    imgui.same_line()
                    off(have > 0)
                    if imgui.small_button(f"Sell: {credits(price * 0.6)}") and u.sell_drone(kind, c):
                        self.sound("coin", 0.35)
                    imgui.end_disabled()
                for job in D.CAN[kind] if have and kind != "freight drone" else ():
                    name, does = D.JOBS[job]
                    now = c.flights.get(f"{kind}:{job}", 0)
                    imgui.push_id(job)
                    if imgui.small_button(" - "):
                        D.assign(c, kind, job, now - 1)
                    imgui.same_line()
                    if imgui.small_button(" + "):
                        D.assign(c, kind, job, now + 1)
                    imgui.same_line()
                    imgui.text(f"{now}  {name}")
                    imgui.same_line()
                    imgui.text_disabled(does)
                    imgui.pop_id()
                if have and kind == "freight drone":
                    imgui.text_disabled("Near a market, the Trade page works from the ship: they carry it across.")
                imgui.pop_id()
            imgui.separator()
            imgui.pop_id()

    # ------------------------------------------------------------------ building
    def _builders(self):
        """Your ships that can build something, those that are here."""
        u = self.u
        here = [c for c in u.you.ships if c is u.ship or c.system == u.you.system and
                (c.order == "follow" or c.place and c.place == u.you.place)]
        return [c for c in here if u.can_make(c) and not c.hired and not c.agent]

    def page_build(self, f):
        u, sc = self.u, self.sc
        flying = not self.parked and self.mode in ("fly", "aboard")
        c = sc.builder() if flying else None
        for p in [p for p in u.places.values() if p.kind == "site" and p.owner == "you"]:
            who = next((o for o in u.you.ships if o.builds == p.id), None)
            big(f"{p.name}, {u.systems[p.system].name}: {p.built * 100:.0f}%")
            imgui.progress_bar(p.built, (-1, 6), "")
            if p.was == "anchorage":
                self._anchor_work(p)
            elif who is None:
                imgui.text_disabled("Nobody's working on it. A construction ship can go on with it.")
            else:
                a = u.agents.get(who.agent)
                lack = u.lacks(p, a.cargo if a is not None else who.cargo)
                imgui.text_disabled(f"The {who.name} is at it. " + (
                    "Still to come: " + ", ".join(f"{math.ceil(n)} t {GOODS[g][0].lower()}" for g, n in lack.items())
                    if lack else "She has all it takes."))
        if c is not None and u.allows("building"):
            self._stations_to_build(c)
        for o in self._builders():
            self._makes(o)

    def _stations_to_build(self, c):
        sc = self.sc
        p = sc.ruin_near()
        if p is not None:
            words = "Build up the ruins of" if p.kind == "ruin" else "Go on with"
            if imgui.button(f"{words} {p.name}"):
                self.rebuild(p)
        big(f"Stations, by the {c.name}")
        u = self.u
        why = sc.may_build()
        imgui.text_disabled(why or "It's begun ahead of you, and takes a while. Keep near, with supplies in the hold.")
        for kind, need in F.PLANS.items():
            if kind == "genome" and not u.knows_genome():
                continue
            imgui.push_id("found" + kind)
            off(not why and not sc.may_build(kind))
            if imgui.small_button(f"Build a {KINDS[kind].lower()}" if kind != "outpost" else "Build an outpost"):
                self.found(kind)
            imgui.end_disabled()
            imgui.same_line()
            imgui.text_disabled(f"{LARGE[kind]}. {need[3] / 60:.0f} minutes")
            self._needed(F.needs(kind), c)
            if kind == "factory":
                self._lines()
            imgui.pop_id()

    def _lines(self):
        """What a factory's to make."""
        lines = [k[5:] for k in WORKS if k.startswith("line_")]
        wide, x = imgui.get_content_region_avail()[0], 0.0
        for g in lines:
            name = GOODS[g][0]
            w = imgui.calc_text_size(name)[0] + 46
            if x and x + w < wide:
                imgui.same_line()
            else:
                x = 0.0
            x += w
            off(g in self.makes or len(self.makes) < 4)
            hit, on = imgui.checkbox(name, g in self.makes)
            imgui.end_disabled()
            if hit:
                self.makes = [*self.makes, g] if on else [q for q in self.makes if q != g]

    @staticmethod
    def _needed(need, c):
        """Tonnes a hold has, of what something takes."""
        ok = all(c.cargo.get(g, 0) >= n - 1e-6 for g, n in need.items())
        words = ", ".join(f"{GOODS[g][0].lower()} {c.cargo.get(g, 0):.0f}/{n:g} t" for g, n in need.items())
        imgui.text_colored((0.6, 0.8, 0.65, 1.0) if ok else (1.0, 0.7, 0.4, 1.0), "    " + words)

    def _makes(self, c):
        u = self.u
        imgui.push_id(f"makes{c.id}")
        big(f"Built aboard the {c.name}, {ds.called(c.kind)}")
        wait = u.wait_to_make(c)
        if wait > 0:
            imgui.text_disabled(f"Her workshop can put together another drone in {math.ceil(wait / 60)} minutes.")
        for kind in u.can_make(c):
            imgui.push_id(kind)
            why = u.may_make(c, kind)
            off(not why)
            if imgui.small_button("Build"):
                got = self.sc.make(c, kind)
                if got:
                    self.sound("build_complete", 0.4)
                    self.note(f"A new {kind}" if got is True else f"The {got.name}, {ds.called(kind)}, is ready")
                    self.did("made", u.you.tally.get("made", 0))
            imgui.end_disabled()
            imgui.same_line()
            hold = DRONES[kind][0] if kind in DRONES else SHIPS[kind][0]
            imgui.text(ds.called(kind).capitalize() + (f", holds {hold} t" if hold else "") +
                       (f"   ({c.drones.get(kind, 0)} aboard)" if kind in DRONES else ""))
            if why and not why.startswith("Short") and not wait:
                imgui.same_line()
                imgui.text_disabled(why)
            self._needed(u.to_build(kind), c)
            imgui.pop_id()
        imgui.pop_id()

    def found(self, kind):
        """Begins a station ahead."""
        p = self.sc.build(kind, makes=self.makes if kind == "factory" else ())
        if p is None:
            self.sound("ui_error", 0.3)
            return None
        self.shut()
        self.say(f"{p.name} is begun")
        self.sound("arc_weld", 0.4)
        return p

    def rebuild(self, p):
        if self.sc.rebuild(p):
            self.shut()
            self.say(f"Work on {p.name} begins")
            self.sound("arc_weld", 0.4)
        else:
            self.sound("ui_error", 0.3)

    # ------------------------------------------------------------------ your other ships, and your works
    def page_fleet(self, f):
        u, sc = self.u, self.sc
        others = [c for c in u.you.ships if c is not u.ship]
        flying = not self.parked and self.mode in ("fly", "aboard")
        if u.ship.builds and u.ship.builds in u.places:
            p = u.places[u.ship.builds]
            imgui.text(f"You're building {p.name}: {p.built * 100:.0f}%")
        if not others:
            big("Your other ships")
            imgui.text_disabled(
                "None yet. Buy one at a port or a shipyard, and send her to trade, mine or fight for you.")
        elif flying and u.followers():
            self._commands()
        n, most = u.hangar(u.ship)
        if most:
            big(f"The {u.ship.name}'s hangar: {n} of {most}")
            off(flying and n)
            if imgui.small_button("Launch them all"):
                self.note(f"{sc.launch()} to launch")
            imgui.end_disabled()
            imgui.same_line()
            off(flying and any(c.home for c in u.followers()))
            if imgui.small_button("Call them back aboard"):
                sc.recover()
            imgui.end_disabled()
        for wing, ships in u.wings().items():
            big(FL.NAMES[wing])
            if len(ships) > 1 or wing:
                for i, (form, words) in enumerate(FL.FORMS.items()):
                    if i:
                        imgui.same_line()
                    if imgui.radio_button(f"{words}###form{wing}{form}", u.form(wing) == form):
                        u.form(wing, form)
                        if flying:
                            sc._form_up()
            for c in ships:
                imgui.push_id(c.id)
                self._ship_of_yours(c, flying)
                imgui.separator()
                imgui.pop_id()
        self._for_hire()
        own = [p for p in u.places.values() if p.owner == "you"]
        if own:
            big("Your stations")
            for p in own:
                imgui.text(f"{p.name}, {kind_of(p).lower()}, {u.systems[p.system].name}. Hull {p.hull * 100:.0f}%")
            imgui.text_disabled(f"Traders have paid you {credits(u.you.tally.get('dues', 0))} in dues. "
                                "What's in their stores is yours.")
        big("Your works")
        any_ = False
        for p in u.places.values():
            for w in p.works:
                if w[2] == "you":
                    any_ = True
                    takes, gives, _ = WORKS[w[0]]
                    imgui.text_wrapped(f"{work_name(w[0])} at {p.name}: " + self._line(takes, gives))
        if not any_:
            imgui.text_disabled("None. A place whose people trust you will sell you one: it pays for itself in time.")
        p = u.places.get(u.you.place)
        if p is not None:
            for kind, price in u.works_for_sale(p):
                imgui.push_id("work" + kind)
                off(price <= u.you.money)
                name = work_name(kind)
                an = "an" if name[0] in "AEIOU" else "a"
                if imgui.small_button(f"Build {an} {name.lower()} here: {credits(price)}") and u.buy_work(kind):
                    self.sound("build_complete", 0.5)
                    self.did("work")
                imgui.end_disabled()
                imgui.pop_id()

    def _commands(self):
        """Orders to those with you: everybody, or a wing."""
        u = self.u
        wings = [w for w, q in u.wings().items() if any(c.order == "follow" and not c.aboard for c in q)]
        if self.wing not in wings:
            self.wing = None
        big("Orders for")
        for w in [None] + wings * (len(wings) > 1):
            imgui.same_line()
            if imgui.radio_button(f"{'Everybody' if w is None else FL.NAMES[w]}###to{w}", self.wing == w):
                self.wing = w
        some = [c for c in u.followers() if self.wing is None or c.wing == self.wing]
        wide, x = imgui.get_content_region_avail()[0], 0.0
        for task, (words, does, _) in FL.TASKS.items():
            can = sum(u.can(c, task) for c in some)
            if task in ("land", "salvage") and not can:
                continue
            w = imgui.calc_text_size(words)[0] + 24
            if x and x + w < wide:
                imgui.same_line()
            else:
                x = 0.0
            x += w
            off(can)
            if imgui.button(words):
                self.order_all(task, self.wing)
            imgui.end_disabled()
            if imgui.is_item_hovered():
                imgui.set_tooltip(does if can else does + ". It takes a pilot")
        if not any(u.piloted(c) for c in some):
            imgui.text_disabled("They're on their autopilots, which only know the simple things. Pilots know the rest.")

    def order_all(self, task, wing=None):
        """Tells a wing, or everybody, and has them answer."""
        got = self.sc.command(task, wing)
        words = FL.TASKS[task][0].lower()
        if not got:
            self.say("Nothing's marked to attack" if task == "attack" else f"Nobody can: {words}")
            self.sound("ui_error", 0.3)
            return
        c = got[0]
        h = next((h for h in c.crew if h.job == "pilot"), None)
        rest = f", and {len(got) - 1} more" if len(got) > 1 else ""
        if h:
            aye = random.choice(("Understood", "Aye, Captain", "Right you are"))
            self.said(h.name, f"{aye}. {ANSWERS[task]}{rest}.")
        else:
            self.said(f"The {c.name}'s autopilot", f"Order taken: {words}{rest}.")
        self.sound("ui_confirm", 0.35)

    def _ship_of_yours(self, c, flying):
        """One ship: how she is, which wing she's in, and what she's doing."""
        u, sc = self.u, self.sc
        host = u.craft(c.aboard) if c.aboard else None
        at = f"aboard the {host.name}" if host else u.places[c.place].name if c.place else "under way"
        pilot = max((h for h in c.crew if h.job == "pilot"), key=lambda h: h.level, default=None)
        words = f"The {c.name}, {ds.called(c.kind)}: {at}, {u.systems[c.system].name}. Hull {c.hull * 100:.0f}%"
        if c.earned:
            words += f", earned {credits(c.earned)}"
        imgui.text_wrapped(words)
        so = f"{pilot.name}, {pilot.title.lower()}, level {pilot.level}" if pilot else "on her autopilot"
        if c.hired:
            so += f"; hired for {max(0, c.hired - u.time) / 60:.0f} minutes more"
        if c.order == "follow" and flying:
            so += f"; {FL.TASKS[c.task or 'follow'][0].lower()}"
        imgui.text_disabled(so)
        for w in range(FL.WINGS + 1):
            if w:
                imgui.same_line()
            if imgui.radio_button(("None" if not w else str(w)) + f"###wing{w}", c.wing == w):
                u.put(c, w)
                if flying:
                    sc._form_up()
        imgui.same_line()
        imgui.text_disabled("wing")
        if host is not None:
            off(flying and host is u.ship)
            if imgui.small_button("Launch her"):
                sc.launch(c)
            imgui.same_line()
            if imgui.small_button("Fly her yourself"):
                self.switch_to(c)
            imgui.end_disabled()
            if host.place:
                imgui.same_line()
                if imgui.small_button("Take her off"):
                    u.unstow(c)
            return
        near = flying and next((m for m in sc.movers.values() if m.craft == c.id), None)
        if near and not c.hired and ds.size(near.last) < sc.landing(near) and imgui.small_button("Go over to her"):
            self.go_over(c)
        first = True
        for what, words in ORDERS.items():
            if what in ("patrol", *FL.AWAY) and not pilot or c.hired and what in ("stay", "trade", "mine"):
                continue
            if what == "build" and not c.builds:
                continue
            if not first:
                imgui.same_line()
            first = False
            if imgui.radio_button(words, c.order == what) and c.order != what:
                if u.order(c, what):
                    self.note(f"The {c.name}: {words.lower()}")
                else:
                    self.sound("ui_error", 0.3)
                if sc and not self.parked:
                    sc._follow()
        for o in u.you.ships:
            if o is not c and c.place and o.place == c.place and u.fits(c, o):
                if imgui.small_button(f"Put her aboard the {o.name}###in{o.id}") and not u.stow(c, o):
                    self.sound("ui_error", 0.3)

    def _for_hire(self):
        u = self.u
        p = u.places.get(u.you.place)
        some = u.mercenaries(p) if p is not None else []
        if not some:
            return
        big("Ships for hire")
        for m in some:
            imgui.push_id(f"merc{m['id']}")
            off(m["price"] <= u.you.money)
            if imgui.small_button(f"Hire: {credits(m['price'])}") and u.hire_ship(m):
                self.note(f"The {m['name']} is with you")
                self.sound("coin", 0.35)
            imgui.end_disabled()
            imgui.same_line()
            imgui.text(f"The {m['name']}, {m['kind']}, crew of level {m['level']}")
            imgui.same_line()
            imgui.text_disabled(f"for {FL.HIRED / 60:.0f} minutes")
            imgui.pop_id()

    def go_over(self, c):
        """You take over a ship of yours that's near, out in space."""
        if c is None or not self.sc.over(c):
            self.sound("ui_error", 0.3)
            return False
        self.shut()
        self._moved()
        self.say(f"Aboard the {c.name}")
        self.sound("lever", 0.4, 0.8)
        return True

    def switch_to(self, c):
        """You leave a ship for another, out in space."""
        if not self.sc.switch(c):
            self.sound("ui_error", 0.3)
            return False
        self.pic.shapes.clear()
        self.lag = None
        self.shut()
        self.mode, self.deck, self.house = "fly", None, None
        self.sound("ui_confirm", 0.4)
        return True

    # ------------------------------------------------------------------ the map
    def page_map(self, f):
        u = self.u
        if imgui.radio_button("This system", not self.whole):
            self.whole = False
        imgui.same_line()
        if imgui.radio_button("All the systems", self.whole):
            self.whole = True
        if self.course:
            imgui.same_line()
            if imgui.small_button(f"Forget the course to {self.course_name()}"):
                self.course = None
        wide = max(200.0, imgui.get_content_region_avail()[0])
        high = max(170.0, min(imgui.get_content_region_avail()[1] * 0.58, wide * 0.6))
        x0, y0 = imgui.get_cursor_screen_pos()
        dl = imgui.get_window_draw_list()
        dl.add_rect_filled((x0, y0), (x0 + wide, y0 + high), hud.col((6, 10, 18)), 6)
        imgui.invisible_button("chart", (wide, high))
        click = imgui.is_item_clicked()
        mx, my = imgui.get_mouse_pos()
        spots, near = [], None
        k = max(1.0, imgui.get_font_size() / 13.0)

        def put(x, y, r, colour, label, what):
            spots.append((x, y, what))
            dl.add_circle_filled((x, y), r, hud.col(colour))
            if label:
                hud.text(dl, (x + r + 3, y - 7 * k), colour, label, 11 * k)

        if self.whole:
            xs, ys = [s.xy[0] for s in u.systems], [s.xy[1] for s in u.systems]
            a, b, c, d = min(xs), max(xs), min(ys), max(ys)
            at = {
                s.id: (x0 + 40 + (s.xy[0] - a) / max(1e-6, b - a) * (wide - 130),
                       y0 + 24 + (s.xy[1] - c) / max(1e-6, d - c) * (high - 48)) for s in u.systems
            }
            for s in u.systems:
                for t in s.gates:
                    if t > s.id and (s.seen or u.systems[t].seen):
                        dl.add_line(at[s.id], at[t], hud.col((70, 90, 120)), 1.5)
            near = self.sc.jumps() if PR.has(u.ship.kind, "jump") else ()
            for s in u.systems:
                known = s.seen or s.id in near or any(u.systems[t].seen for t in s.gates)
                if not known:
                    continue
                colour = tuple(int(255 * v) for v in FACTIONS[s.owner]["colour"]) if s.owner else (150, 160, 170)
                if s.id == u.you.system:
                    dl.add_circle(at[s.id], 11 * k, hud.col((255, 255, 255)), 24, 1.5)
                put(*at[s.id], 6 * k if s.seen else 4 * k, colour, s.name, ("system", s.id))
            for n, (i, s, _) in enumerate(self.mates.marks() if self.mates is not None else ()):
                x, y = at[s]
                dl.add_circle_filled((x - 9 * k, y + (6 + 5 * n) * k), 3 * k, hud.col(self.mates.colour(i)))
                hud.text(dl, (x + 9 * k, y + (5 + 11 * n) * k), self.mates.colour(i), self.mates.name(i), 10 * k)
        else:
            far = max(math.hypot(p.at[0], p.at[2]) for p in u.spots())
            far = max(far, max(math.hypot(b["at"][0], b["at"][2]) for b in u.system.bodies))
            cx, cy, r = x0 + wide / 2, y0 + high / 2, high * 0.47

            def flat(at):  # (the middle's spread out, or it'd be a heap)
                n = math.hypot(at[0], at[2])
                m = (n / far)**0.55 * r / max(1e-6, n)
                return cx + at[0] * m * 1.55, cy + at[2] * m

            dl.add_circle_filled((cx, cy), 7 * k, hud.col((255, 236, 170)))
            for i, b in enumerate(u.system.bodies):
                x, y = flat(b["at"])
                put(x, y, (3 if b.get("moon") else 5) * k, (150, 160, 170), "" if b.get("moon") else b["name"],
                    ("body", u.you.system, i))
            for p in u.spots():
                if p.kind in ("town", "razed") or p.kind == "well" and not p.known:
                    continue
                x, y = flat(p.at)
                colour = tuple(int(255 * v) for v in FACTIONS[p.owner]["colour"]) if p.owner else (120, 135, 150)
                dl.add_rect_filled((x - 3 * k, y - 3 * k), (x + 3 * k, y + 3 * k), hud.col(colour))
                spots.append((x, y, ("place", p.id)))
            for d in self.sc.signals():
                put(*flat(d.at), 3 * k, (220, 160, 255), "", ("find", d.key))
            for i, s, there in self.mates.marks() if self.mates is not None else ():
                if s == u.you.system:
                    x, y = flat(there)
                    dl.add_circle_filled((x, y), 4 * k, hud.col(self.mates.colour(i)))
                    hud.text(dl, (x + 7 * k, y + 2 * k), self.mates.colour(i), self.mates.name(i), 10 * k)
            at = flat(self.sc.ship.at)
            dl.add_triangle_filled((at[0], at[1] - 6 * k), (at[0] - 5 * k, at[1] + 5 * k),
                                   (at[0] + 5 * k, at[1] + 5 * k), hud.col((255, 255, 255)))
            goal = self.course_at()
            if goal:
                dl.add_line(at, flat(goal), hud.col((255, 214, 120), 0.7), 1.5)
        if click:
            near = min(spots, key=lambda s: math.hypot(s[0] - mx, s[1] - my), default=None)
            if near and math.hypot(near[0] - mx, near[1] - my) < 24 * k:
                self.picked = near[2]
        self._picked()
        if self.whole:
            return
        for p in sorted(u.spots(), key=lambda p: (p.kind == "belt", p.kind == "town", p.name)):
            if p.kind == "razed" or p.kind == "well" and not p.known:
                continue
            imgui.push_id("at" + p.id)
            name = f"Gate to {u.systems[p.to].name}" if p.kind == "gate" else p.name
            if imgui.selectable(
                    f"{name}   {kind_of(p)}" + (f", {FACTIONS[p.owner]['name']}" if p.owner else "") +
                (f", on {u.system.bodies[p.body]['name']}" if p.kind == "town" else ""),
                    self.picked == ("place", p.id)):
                self.picked = "place", p.id
            imgui.pop_id()
        for d in self.sc.signals():
            if imgui.selectable(f"{d.name}   Signal###{d.key}", self.picked == ("find", d.key)):
                self.picked = "find", d.key

    def _picked(self):
        """What's chosen on the map, and the button to go there."""
        u, t = self.u, self.picked
        if t is None:
            imgui.text_disabled("Choose somewhere to set a course.")
            return
        go = None
        if t[0] == "system":
            s = u.systems[t[1]]
            way = u.route(u.you.system, s.id)
            imgui.text(f"{s.name}: {FACTIONS[s.owner]['name'] if s.owner else 'nobody owns it'}. " +
                       (f"{len(way) - 1} jumps. " if way and len(way) > 1 else "") +
                       ("Dangerous." if s.danger > 0.35 else "Watch yourself." if s.danger > 0.15 else "Quiet."))
            self.held(s)
            if way and len(way) > 1:
                p = next((q for q in u.spots(s.id) if q.dock), None) or u.spots(s.id)[0]
                go = "place", p.id
            if PR.has(u.ship.kind, "jump") and s.id in self.sc.jumps() and self.mode == "fly" and not self.parked:
                wait = self.sc.gift_wait()
                off(not wait)
                if imgui.button(f"Jump there in {wait:.0f} s" if wait else "Jump there now"):
                    self.shut()
                    self.trick(s.id)
                imgui.end_disabled()
                imgui.same_line()
        elif t[0] == "place" and t[1] in u.places:
            p = u.places[t[1]]
            imgui.text(f"{p.name}: {kind_of(p).lower()}" + (f" of {FACTIONS[p.owner]['name']}" if p.owner else ""))
            if p.known and p.wants:
                imgui.text_disabled("They want " + ", ".join(GOODS[g][0].lower() for g in p.wants[:5]))
            go = t
        elif t[0] == "body" and t[1] == u.you.system:
            b = u.system.bodies[t[2]]
            imgui.text(
                f"{b['name']}: {b['kind'].replace('_', ' ')}, {b['true'] / 1000:,.0f} km through its middle and out, "
                f"{b['gravity'] / 9.8:.1f} g")
            go = t
        elif t[0] == "find":
            go = t
        else:
            self.picked = None
        if go:
            if imgui.button("Set a course"):
                self.set_course(go)
            imgui.same_line()
            off(self.mode == "fly" and not self.parked or self.flown())
            if imgui.button("And go: your pilot has her" if self.flown() else "And go, on the autopilot"):
                self.set_course(go)
                self.sc.auto = None
                self.shut()
                self.go_there()
            imgui.end_disabled()
            if self.mode == "aboard" and not self.parked and not self.flown():
                imgui.text_disabled("With a pilot in the crew she'd go there while you sit back here.")

    # ------------------------------------------------------------------ on foot
    def page_pack(self, f):
        u, pack = self.u, self.u.you.pack
        g = O.foot(u)
        most = g["slots"] + 4 * g["gear"].get("pack", 0)
        kind = getattr(self.at_bench, "kind", "")
        p = u.places.get(u.you.place)
        what = getattr(self.talking, "what", "") if self.mode == "deck" else ""
        shop = p is not None and self.mode != "foot" or self.giver is not None
        big(f"Your pack: {O.slots(pack)} of {most} slots.   Health {g['health']:.0f}, suit {g['suit'] * 100:.0f}%")
        if cybernetics.trades(u) and imgui.small_button("Mend or charge yourself"):
            self.heal()
        if not pack:
            imgui.text_disabled("Empty.")
        for i, n in list(pack.items()):
            if n <= 0:
                continue
            imgui.push_id("p" + i)
            imgui.text(f"{O.ITEMS[i][0]}: {n:.0f}")
            if i in ("medkit", "meal", "filter"):
                imgui.same_line()
                if imgui.small_button("Use"):
                    self.sound("heal" if O.eat(u, i) else "ui_error", 0.35)
            if i == "grenade" and self.mode in ("foot", "raid"):
                imgui.same_line()
                if imgui.small_button("Throw one"):
                    self.shut()
                    self.kit.throw()
            if shop and O.ITEMS[i][1]:
                imgui.same_line()
                k = min(n, 10 if n >= 10 else 1)
                if imgui.small_button(f"Sell {k:.0f}: {credits(O.price(i, 'sell') * k)}"):
                    O.sell(u, i, k)
                    self.sound("coin", 0.3)
            if kind == "crate":
                imgui.same_line()
                if imgui.small_button("Put away"):
                    self._store(i, n)
            imgui.pop_id()
        if kind == "crate" and self.land is not None:
            b = self.land.base_near()
            if b:
                big("In your base's crates")
                for i, n in list(b.get("store", {}).items()):
                    if n > 0 and imgui.small_button(f"Take {n:.0f} {O.ITEMS[i][0].lower()}###t{i}"):
                        self.land.store(b, i, -n)
        big("Make" if kind == "bench" or what == "crafting" else "Make (at a bench)")
        bench = kind == "bench" or what == "crafting" or self.mode == "aboard"
        for i, (n, takes) in O.RECIPES.items():
            imgui.push_id("m" + i)
            can = bench and O.spend(u, takes, False)
            off(can)
            if imgui.small_button(f"{O.ITEMS[i][0]}" + (f" x{n}" if n > 1 else "")):
                got = O.craft(u, i)
                self.sound("craft_done" if got else "ui_error", 0.4)
                self.did("craft")
            imgui.end_disabled()
            imgui.same_line()
            imgui.text_disabled("  ".join(f"{pack.get(k, 0):.0f}/{v} {O.ITEMS[k][0].lower()}"
                                          for k, v in takes.items()))
            imgui.pop_id()
        big("Gear")
        for t, (name, does) in O.GEAR.items():
            imgui.push_id("g" + t)
            cost = O.upgrade_cost(u, t)
            imgui.text(f"{name} {'I' * g['gear'].get(t, 0)}")
            imgui.same_line()
            imgui.text_disabled(does)
            if cost:
                money, takes = cost
                imgui.same_line()
                off(bench and money <= u.you.money and O.spend(u, takes, False))
                if imgui.small_button(f"Better: {credits(money)}, " + ", ".join(f"{v} {O.ITEMS[k][0].lower()}"
                                                                                for k, v in takes.items())):
                    if O.upgrade(u, t):
                        self.sound("skill_up", 0.4)
                        self.did("gear")
                imgui.end_disabled()
            imgui.pop_id()
        if shop:
            big("To buy, for the ground")
            # (whoever you're talking to sells their own; from the ship, all the counters' together)
            for i in O.FOR_SALE.get(what) or dict.fromkeys(i for kinds in O.FOR_SALE.values() for i in kinds):
                imgui.push_id("b" + i)
                n = 20 if i == "cell" else 1
                if imgui.small_button(f"{O.ITEMS[i][0]}" + (f" x{n}" if n > 1 else "") +
                                      f": {credits(O.price(i) * n)}"):
                    self.sound("coin" if O.buy(u, i, n) else "ui_error", 0.3)
                imgui.pop_id()
                imgui.same_line()
            imgui.new_line()
            for i, spec in O.GUNS.items():
                if i not in g["guns"] and what in ("", "goods", "arms"):
                    if imgui.small_button(f"{i.capitalize()}: {credits(spec[-1])}") and O.buy_gun(u, i):
                        self.sound("equip", 0.4)
                    imgui.same_line()
            imgui.new_line()
        self._creatures()
        if self.land is not None and self.mode == "foot" and self.land.cave is None:
            if g["skiff"] is None:
                off(u.you.money >= O.SKIFF and self.giver is not None)
                if imgui.button(f"Buy a skiff, to ride: {credits(O.SKIFF)}"):
                    self.land.buy_skiff()
                imgui.end_disabled()
            elif not self.land.riding and imgui.button("Whistle for your skiff"):
                self.land.buy_skiff()
            if self.sc.ship.spec["lands"] and imgui.button(f"Call the {u.ship.name} down to you"):
                self._call()

    def _creatures(self):
        """Those that are yours."""
        L, pets = self.land, O.foot(self.u).get("pets", [])
        if not pets:
            return
        big("Your creatures")
        for p in list(pets):
            imgui.push_id(p["id"])
            _, p["name"] = imgui.input_text(f"a {p['of']}###name", p["name"][:20])
            wait = p["hurt"] - self.u.time
            imgui.text_disabled(f"Away, getting well: {wait:.0f} s" if wait > 0 else
                                f"{taming.WAYS[p['order']]}, {p['health'] * 100:.0f}% well")
            off(L is not None and self.mode == "foot")
            for order, word in (("follow", "Come along"), ("stay", "Wait here"), ("rest", "Go aboard")):
                imgui.same_line()
                off(p["order"] != order)
                if imgui.small_button(word):
                    ok = L.tell(p, order)
                    self.sound("ui_confirm" if ok else "ui_error", 0.3)
                imgui.end_disabled()
            imgui.same_line()
            if imgui.small_button("Let it go"):
                L.free(p)
            imgui.end_disabled()
            imgui.pop_id()

    def _store(self, i, n):
        b = self.land.base_near()
        if b:
            self.land.store(b, i, n)

    def _call(self):
        """Your ship flies itself to where you are."""
        L = self.land
        way = L.put_flat(L.up, 0.0, -(self.sc.ship.spec["long"] * 0.7 + 8.0))
        if L.built(way, 12.0) or L.sea and L.high(way) < 1.0:
            self.note("There's nowhere for her to stand here", False)
            return
        self.sc.set_down(L.body, way, L.high(way), self._tall())
        self.u.you.more["ship_way"] = [L.system, L.body, *map(float, way)]
        self.u.you.more.pop("orbit", None)
        self.sc.away = False
        self.sound("engine_jet", 0.5, 0.7)
        self.shut()

    # ------------------------------------------------------------------ the log
    def page_log(self, f):
        u = self.u
        s = self.tale.stage(u)
        if s:
            big(s["title"])
            j = self.tale.job(u)
            imgui.text_wrapped(j["text"] if j else s.get("text", ""))
            imgui.spacing()
        big("Who thinks what of you")
        for p, d in FACTIONS.items():
            if p == "you":
                continue
            if p not in u.capital:
                continue
            wars = [FACTIONS[o]["name"] for o in FACTIONS if o not in (p, "reavers") and u.at_war(p, o)]
            c = d["colour"]
            imgui.text_colored((*c, 1.0), d["name"])
            imgui.same_line()
            imgui.text(f"{u.standing(p)} ({u.you.likes.get(p, 0) * 100:+.0f})" +
                       (f"   at war with {', '.join(wars)}" if wars else ""))
            imgui.text_disabled("    " + d["about"])
        big("News")
        for _, text in u.news[-12:][::-1]:
            imgui.text_wrapped(text)
        if self.lines:
            big("Said to you")
            for who, text in self.lines[-10:][::-1]:
                imgui.text_wrapped(f"{who}: {text}" if who else text)
        t = u.you.tally
        big("So far")
        imgui.text_wrapped(
            f"{t.get('jobs', 0)} jobs, {t.get('kill', 0)} ships shot down, {len(u.you.found)} things found, "
            f"{sum(s.seen for s in u.systems)} of {len(u.systems)} systems seen.")

    def page_options(self, f):
        from andopy_gui.maker import cosmos_game
        cosmos_game.options(self)
        imgui.separator()
        imgui.text_disabled(f"This galaxy's number is {self.u.seed}")
        self.leaving()
