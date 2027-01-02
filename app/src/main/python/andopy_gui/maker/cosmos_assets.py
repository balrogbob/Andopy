"""The page of a space game with all that's yours on it (maker/cosmos_menu.py), however far off: who belongs to whom,
what they do and what they're to do, their crews, what stations make and build, and what's to be built. And the pod that
takes you from one ship to another (maker/cosmos_game.Voyage), and a seat to sit in while somebody else flies.

The rules are procibattle.holdings'."""
import math

from andopy_gui import imgui
from andopy_gui.maker.cosmos_draft import slip_words
from procibattle import crew as C
from procibattle import deepspace as ds
from procibattle import fleets as FL
from procibattle import founding as F
from procibattle import holdings as H
from procibattle import strongholds
from procibattle.universe import GOODS, WORKS, work_name

ALL = {"": "Everything", "war": "Warships", "work": "Working ships", "stations": "Stations", "sites": "Being built",
       "outworks": "Satellites, mines, platforms", "mechs": "Mechs"}
SORTS = {"name": "Name", "class": "Size", "far": "How near", "hull": "Damage", "doing": "What they do"}
THEN = {"stay": "Wait there", "patrol": "Patrol there", "trade": "Trade from there", "mine": "Mine there"}
OUT, IN = 2.8, 3.0  # seconds of the pod's way that are seen
DIM = (0.55, 0.62, 0.68, 1.0)


def pick(label, now, choices):
    """A list to choose one of: {key: words}. Gives the key."""
    keys = list(choices)
    if not keys:
        return None
    if now not in choices:
        now = keys[0]
    got, n = imgui.combo(label, keys.index(now), list(choices.values()))
    return keys[n] if got else now


class Assets:
    """What Pages has of it."""
    asset = seat = trip = None  # what's chosen; where you sit; the way to another ship
    which, words, sorted_by, whose, whole_wing = "", "", "name", None, False
    plans = dict(system=None, place=None, then="stay", what="satellite", at=None, by=None)
    folk = dict(job="pilot", to=None, port=None)

    # ------------------------------------------------------------------ the page
    def page_assets(self, f):
        u = self.u
        k = max(1.0, imgui.get_font_size() / 13.0)
        self.plans, self.folk = dict(self.plans), dict(self.folk)
        every = u.holdings()
        n, most = [0, 0], set()

        def count(some):
            for o in some:
                n[o.what == "place"] += 1
                most.add(o.system)
                count(o.under)

        count(every)
        machines = u.machines()
        most |= {s for _, s, _ in machines}
        if machines:
            n.append(f"{len(machines)} mech{'s' * (len(machines) != 1)}, ")
        coming = u.coming()
        more = f" {len(coming)} on their way by pod." if coming else ""
        imgui.text(f"{n[0]} ships, {''.join(n[2:])}{n[1]} stations and works, in {len(most)} system{'s' *
                                                                                                    (len(most) != 1)}. "
                   f"{credits(u.payroll())} credits a payday.{more}")
        imgui.push_item_width(150 * k)
        self.which = pick("##which", self.which, ALL)
        imgui.same_line()
        where = {None: "Everywhere", **{i: u.systems[i].name for i in sorted(most, key=lambda i: u.systems[i].name)}}
        self.whose = pick("##whose", self.whose, where)
        imgui.same_line()
        self.sorted_by = pick("##sort", self.sorted_by, SORTS)
        imgui.same_line()
        _, self.words = imgui.input_text("Find", self.words)
        imgui.pop_item_width()
        some = u.holdings(self.whose, self.which, self.words, self.sorted_by) if self.which != "mechs" else []
        walk = u.machines(self.whose, self.words) if self.which in ("", "mechs") else []
        wide, high = imgui.get_content_region_avail()
        beside = wide > 620 * k
        imgui.begin_child("tree", (wide * 0.46, max(high - 4, 160 * k)) if beside else (0, max(high * 0.45, 120 * k)))
        if not some and not walk:
            imgui.text_disabled("Nothing of yours is like that.")
        for o in some:
            self._own(o)
        if walk and some:
            imgui.separator()
        for q, s, where in walk:
            me = "mech", q["id"]
            if imgui.selectable(f"{q['name']}, {self._mech_kind(q)}###mech{q['id']}", self.asset == me):
                self.asset = me
            imgui.text_disabled(f"  {where[0].upper()}{where[1:]}. {u.systems[s].name}" +
                                (f". {q['health'] * 100:.0f}%" if q["health"] < 0.95 else ""))
        imgui.end_child()
        if beside:
            imgui.same_line()
        imgui.begin_child("one", (0, max(high - 4, 160 * k) if beside else max(high * 0.52, 140 * k)))
        self._one()
        imgui.separator()
        if self.u.lodgings() and imgui.collapsing_header("Homes"):
            self.homes_line()
        if (self.u.allows("building") or self.u.allows("outworks")) and imgui.collapsing_header(
                "Have something built"):
            self._commission()
        if imgui.collapsing_header("New ships"):
            now = u.you.more.get("habit", "")
            imgui.text_disabled("What a ship from your yards does, unless you say otherwise.")
            got = self._habits(now, "Nothing till told")
            if got != now:
                u.you.more["habit"] = got
        imgui.end_child()

    def _own(self, o):
        """One line of the tree, and what's under it."""
        u, it, T = self.u, o.it, imgui.TreeNodeFlags_
        me = o.what, it.id
        flags = T.default_open | T.open_on_arrow | T.span_avail_width
        if not o.under:
            flags |= T.leaf
        if self.asset == me:
            flags |= T.selected
        if o.what == "ship":
            words = f"{it.name}, {ds.called(it.kind)}"
        else:
            words = f"{it.name}, {self._kind(it)}"
            if it.kind in H.OUTWORKS or it.was in H.OUTWORKS and it.kind == "site":  # (it's in the name)
                words = it.name + (f", {it.built * 100:.0f}%" if it.kind == "site" else "")
        if not o.hit:
            imgui.push_style_color(imgui.Col_.text, DIM)
        elif o.what == "place":
            imgui.push_style_color(imgui.Col_.text, (1.0, 0.85, 0.5, 1.0))
        open_ = imgui.tree_node_ex(f"{words}###{o.what}{it.id}", flags)
        if not o.hit or o.what == "place":
            imgui.pop_style_color()
        if imgui.is_item_clicked():
            self.asset = me
        so = u.systems[o.system].name
        if it.hull < 0.95 and not (o.what == "place" and it.kind == "site"):
            imgui.same_line()
            imgui.text_colored((1.0, 0.6, 0.45, 1.0), f"{it.hull * 100:.0f}%")
        if imgui.is_item_hovered() and o.what == "ship":
            imgui.set_tooltip(f"{u.doing(it)}. {so}")
        if open_:
            if o.hit:
                imgui.text_disabled(f"  {u.doing(it)}. {so}" if o.what == "ship" else f"  {so}")
            for q in o.under:
                self._own(q)
            imgui.tree_pop()

    def _kind(self, p):
        from andopy_gui.maker.cosmos_menu import kind_of
        return kind_of(p).lower()

    def _one(self):
        """What's chosen, and what can be done about it."""
        u = self.u
        what, i = self.asset or ("ship", u.you.ship)
        q = u.mech(i) if what == "mech" else None
        if q is not None:
            imgui.push_id(f"mech{i}")
            self._mech_line(q, self.land if self.mode == "foot" else None, self.may_go_down())
            imgui.pop_id()
            return
        it = u.craft(i) if what == "ship" else u.places.get(i)
        if it is None or what == "place" and it.owner != "you":
            self.asset = None
            it, what = u.ship, "ship"
        imgui.push_id(f"{what}{it.id}")
        self._a_ship(it) if what == "ship" else self._a_place(it)
        imgui.pop_id()

    # ------------------------------------------------------------------ a ship
    def _a_ship(self, c):
        u = self.u
        flown = c is u.ship
        s = u.systems[u.system_of(c)]
        imgui.text_colored((1.0, 0.85, 0.5, 1.0), f"The {c.name}, {ds.called(c.kind)}")
        imgui.text_wrapped(f"{u.doing(c)}. {s.name}.")
        a = u.agents.get(c.agent) if c.agent else None
        hull, load = (a.hull, sum(a.cargo.values())) if a is not None else (c.hull, c.load)
        imgui.text_disabled(f"Hull {hull * 100:.0f}%, {load:.0f} of {c.room:.0f} t, {len(c.crew)} aboard" +
                            (f", earned {credits(c.earned)}" if c.earned else ""))
        if not flown:
            why = u.may_change(c) or self.sc.may_leave()
            if self.mode in ("foot", "raid"):
                why = "Get back to your ship first"
            imgui.begin_disabled(bool(why))
            if imgui.button("Go and fly her", (-1, 34)):
                self.change_to(c)
            imgui.end_disabled()
            imgui.text_disabled(why or f"A pod takes you there in {u.pod_time(u.you.system, s.id):.0f} seconds.")
            if imgui.collapsing_header("Orders", imgui.TreeNodeFlags_.default_open):
                self._orders(c)
        if not c.hired and imgui.collapsing_header("Crew"):
            self._people(c)
        self._belongs(c)

    def _row(self, choices, now, tag):
        """Radio buttons that go on to the next line when there's no more room: what's pressed, or None."""
        wide, x, got = imgui.get_content_region_avail()[0], 0.0, None
        for key, words in choices.items():
            w = imgui.calc_text_size(words)[0] + 2.4 * imgui.get_font_size()
            if x and x + w < wide:
                imgui.same_line()
            else:
                x = 0.0
            x += w
            if imgui.radio_button(f"{words}###{tag}{key}", now == key):
                got = key
        return got

    def _orders(self, c):
        from andopy_gui.maker.cosmos_menu import ORDERS
        u = self.u
        wing = [o for o in u.you.ships if c.wing and o.wing == c.wing and o.id != u.you.ship and not o.aboard]
        if len(wing) > 1:
            _, self.whole_wing = imgui.checkbox(f"All {len(wing)} of {FL.NAMES[c.wing].lower()}", self.whole_wing)
        every = len(wing) > 1 and self.whole_wing
        if c.aboard and not c.place:
            imgui.text_disabled("She's aboard another: launch her first.")
            return
        can = {w: t for w, t in ORDERS.items() if not (
            w in ("patrol", *FL.AWAY) and not u.piloted(c) or c.hired and w in ("stay", "trade", "mine")
            or w in ("trade", "mine") and c.room < 10 or w == "build" and not c.builds)}
        can["follow"] = "Come to me"
        got = self._row(can, c.order, "order")
        if got and got != c.order:
            n = u.order_wing(c.wing, got) if every else int(u.order(c, got))
            self._told(c, n, can[got].lower())
        if not u.piloted(c):
            imgui.text_disabled("She has no pilot: her autopilot knows only the simple things.")
        if not c.hired:
            g = self.plans
            imgui.push_item_width(imgui.get_content_region_avail()[0] * 0.45)
            g["system"], g["place"] = self._somewhere(g["system"], g["place"], "send")
            imgui.pop_item_width()
            then = {w: t for w, t in THEN.items() if not (w == "patrol" and not u.piloted(c) or
                                                         w in ("trade", "mine") and c.room < 10)}
            g["then"] = self._row(then, g["then"], "then") or (g["then"] if g["then"] in then else "stay")
            if imgui.button("Send her" if not every else "Send them") and g["place"]:
                some = wing if every else [c]
                n = sum(u.send(o, g["place"], g["then"]) for o in some)
                self._told(c, n, f"to {u.places[g['place']].name}")
            imgui.spacing()
            imgui.text_disabled("When she has nothing else to do, or you leave her:")
            got = self._habits(c.habit, "As all new ships")
            if got != c.habit:
                for o in wing if every else [c]:
                    o.habit = got

    def _habits(self, now, none):
        got = self._row({"": none, **H.HABITS}, now, "habit")
        return now if got is None else got

    def _told(self, c, n, words):
        """They've been given an order, and answer."""
        if self.sc is not None and not self.parked:
            self.sc._follow()
        if not n:
            self.sound("ui_error", 0.3)
            self.note(f"The {c.name} can't", False)
            return
        self.note(f"The {c.name}{f', and {n - 1} more' if n > 1 else ''}: {words}")
        self.sound("ui_confirm", 0.35)

    def _somewhere(self, system, place, tag, all_=True):
        """A system you've seen, and a place in it."""
        u = self.u
        seen = {s.id: s.name + (" (here)" if s.id == u.you.system else "") for s in u.systems if s.seen}
        system = pick(f"##sys{tag}", system if system is not None else u.you.system, seen)
        imgui.same_line()
        spots = {p.id: (f"Gate to {u.systems[p.to].name}" if p.kind == "gate" else p.name) for p in u.spots(system)
                 if all_ or p.kind != "site" and p.kind != "ruin" and p.kind not in H.OUTWORKS}
        return system, pick(f"##place{tag}", place, spots)

    def _belongs(self, c):
        """Which wing she's in, and which station she's of."""
        u = self.u
        if c is u.ship:
            return
        got = self._row({w: "No wing" if not w else str(w) for w in range(FL.WINGS + 1)}, c.wing, "wing")
        if got is not None:
            u.put(c, got)
        own = {p.id: p.name for p in u.places.values() if p.owner == "you" and p.dock}
        if own and not c.hired:
            c.base = pick("Her station", c.base, {"": "None", **own})

    # ------------------------------------------------------------------ people
    def _people(self, b):
        """Those aboard a ship or at a station: who they are, where they could go, and who could come."""
        u, q = self.u, self.folk
        ship = hasattr(b, "crew")
        here = b.crew if ship else u.posted(b)
        want = C.wanted(b.kind) if ship else {}
        for job, (name, _, _) in C.JOBS.items():
            n, w = sum(h.job == job for h in here), want.get(job, 0)
            if n or w:
                imgui.text(f"{name}: {n}" + (f" of {w}" if w else ""))
        coming = u.coming(b if ship else None, None if ship else b)
        if coming:
            imgui.text_disabled(f"{len(coming)} more by pod, the first in {min(t for _, t, _ in coming):.0f} s")
        if not ship:
            imgui.text_disabled(f"Room for {u.beds(b)}. Engineers make a yard quicker, "
                                "and marines keep a station yours.")
        got = self._row({j: v[0] for j, v in C.JOBS.items()}, q["job"], "job")
        q["job"] = got or q["job"]
        mine = sorted((h for h in here if h.job == q["job"]), key=lambda h: h.level)
        to = {("ship", o.id): f"The {o.name}" for o in u.you.ships
              if o is not b and not o.hired and u.beds(o, q["job"]) and o.kind not in ("suit", "boarding pod")}
        to.update({("place", p.id): p.name for p in u.places.values() if p is not b and u.beds(p)})
        if to and mine:
            q["to"] = pick("##to", q["to"], to)
            what, i = q["to"]
            o = u.craft(i) if what == "ship" else u.places[i]
            most = min(len(mine), u.beds(o, q["job"]))
            for n in sorted({1, min(5, most), most}):
                if imgui.small_button(f"Send {n}"):
                    n = u.transfer(mine[:n], b, o)
                    self.note(f"{n} on their way to {to[q['to']]}", bool(n))
                    self.sound("ui_confirm" if n else "ui_error", 0.35)
                imgui.same_line()
            imgui.new_line()
        ports = {p.id: f"{p.name}, {u.systems[p.system].name}" for p in u.agencies()[:40]}
        if ports and u.beds(b, q["job"]):
            q["port"] = pick("Hire from", q["port"], ports)
            p = u.places[q["port"]]
            some = sorted((h for h in u.recruits(p) if h.job == q["job"]), key=lambda h: h.fee)
            if not some:
                imgui.text_disabled("Nobody like that there just now.")
                return
            most = min(len(some), u.beds(b, q["job"]))
            for n in sorted({1, min(5, most), most}):
                fee = sum(h.fee for h in some[:n])
                imgui.begin_disabled(fee > u.you.money)
                if imgui.small_button(f"Hire {n}: {credits(fee)}"):
                    n = u.hire_some(p, q["job"], n, b)
                    self.note(f"{n} signed on at {p.name}", bool(n))
                    self.sound("coin" if n else "ui_error", 0.35)
                    self.did("crew", sum(len(o.crew) for o in u.you.ships))
                imgui.end_disabled()
                imgui.same_line()
            imgui.new_line()

    # ------------------------------------------------------------------ a station
    def _a_place(self, p):
        u = self.u
        imgui.text_colored((1.0, 0.85, 0.5, 1.0), f"{p.name}, {self._kind(p)}")
        s = u.systems[p.system]
        imgui.text(f"{s.name}. Hull {p.hull * 100:.0f}%")
        if u.trouble(p) > 0.15:
            imgui.text_colored((1.0, 0.6, 0.45, 1.0), "There's been fighting here: building and mending are slow.")
        if imgui.small_button("Set a course"):
            self.set_course(("place", p.id))
        if p.was == "anchorage" and p.kind == "site":
            self._anchor_work(p)
            return
        if p.kind == "site":
            who = next((o for o in u.you.ships if o.builds == p.id), None)
            imgui.progress_bar(p.built, (-1, 6), "")
            imgui.text_disabled(f"The {who.name} is at it." if who else "Nobody's at it: a construction ship can be.")
            idle = {o.id: f"The {o.name}" for o in u.workers() if not o.builds}
            if who is None and idle:
                for i, words in idle.items():
                    if imgui.small_button(f"Send {words}###go{i}"):
                        o = u.craft(i)
                        o.builds = p.id
                        self._told(o, u.order(o, "build"), f"to {p.name}")
            if imgui.small_button("Give it up"):
                u.call_off(p)
            return
        if p.kind in H.OUTWORKS:
            says = {"satellite": "All that goes on in the system is told you.", "platform": "Its guns are on watch.",
                    "mines": f"{len(self.sc.mines_of(p))} of {H.MINES} mines left."}
            imgui.text_wrapped(says[p.kind])
            return
        if p.stock:
            some = sorted(p.stock.items(), key=lambda e: -e[1])
            words = ", ".join(f"{GOODS[g][0].lower()} {n:.0f} t" for g, n in some[:8] if n >= 1)
            imgui.text_wrapped(f"In store: {words or 'nothing'}")
        if u.most_lines(p):
            if imgui.collapsing_header("What it makes", imgui.TreeNodeFlags_.default_open):
                self._lines_of(p)
        elif p.works:
            imgui.text_wrapped("Works: " + ", ".join(work_name(w[0]).lower() for w in p.works))
        if p.kind == "genome" and imgui.button("Its modules, docks and yard", (-1, 32)):
            self._arc_state()["id"] = p.id
            self.tab = "Station"
        if p.kind == "anchorage" and imgui.button("Its parts, and more of them", (-1, 32)):
            self._anchor_state()["id"] = p.id
            self.tab = "Asteroid station"
        if u.is_yard(p) and imgui.collapsing_header("Ships", imgui.TreeNodeFlags_.default_open):
            self._yard_of(p)
        if strongholds.is_one(p):
            self._base_works(p)
        if imgui.collapsing_header("People"):
            self._people(p)

    def _lines_of(self, p):
        """What a factory makes: ticked, up to four."""
        now = [w[0][5:] for w in p.works if w[0].startswith("line_")]
        goods = {k[5:]: GOODS[k[5:]][0] for k in WORKS if k.startswith("line_")}
        wide, x = imgui.get_content_region_avail()[0], 0.0
        for g, name in goods.items():
            w = imgui.calc_text_size(name)[0] + 3.4 * imgui.get_font_size()
            if x and x + w < wide:
                imgui.same_line()
            else:
                x = 0.0
            x += w
            imgui.begin_disabled(g not in now and len(now) >= self.u.most_lines(p) or now == [g])
            hit, on = imgui.checkbox(name, g in now)
            imgui.end_disabled()
            if hit and self.u.set_lines(p, [*now, g] if on else [q for q in now if q != g]):
                self.sound("lever", 0.3)

    def _yard_of(self, p):
        """What a yard's at, and what it could begin."""
        u = self.u
        for n, (what, kind, _, left, whole, _) in enumerate(p.slips):
            words = slip_words(what, kind)
            imgui.text(words[0].upper() + words[1:] + (f": {left / 60:.1f} minutes" if n == 0 else ", next"))
            if n == 0:
                imgui.progress_bar(1.0 - left / max(whole, 1e-6), (-1, 6), "")
        for i, d in enumerate(u.you.designs):
            why = u.may_lay_down(p, d["kind"], d["style"])
            imgui.push_id(i)
            imgui.begin_disabled(bool(why))
            if imgui.small_button("Build"):
                self.lay_down(p, d["kind"], d["style"])
            imgui.end_disabled()
            imgui.same_line()
            imgui.text(ds.called(d["kind"]).capitalize())
            if why:
                imgui.same_line()
                imgui.text_disabled(why)
            imgui.pop_id()

    # ------------------------------------------------------------------ to be built
    def _commission(self):
        """A station or an outwork, anywhere you've been."""
        u, g = self.u, self.plans
        kinds = {k: v[5] for k, v in H.OUTWORKS.items()}
        kinds.update({k: k.capitalize() if k != "yard" else "Shipyard" for k in F.PLANS
                      if k != "genome"})
        if u.knows_genome():
            kinds["genome"] = "Genome station"
        kinds = {k: v for k, v in kinds.items() if u.allows("outworks" if k in H.OUTWORKS else "building")}
        if not kinds:
            return
        if g["what"] not in kinds:
            g["what"] = next(iter(kinds))
        g["what"] = kind = pick("What", g["what"], kinds)
        imgui.push_item_width(imgui.get_content_region_avail()[0] * 0.45)
        small = kind in H.OUTWORKS
        if small:
            g["at"], g["by"] = self._somewhere(g["at"], g["by"], "by", False)
        else:
            seen = {s.id: s.name for s in u.systems if s.seen}
            g["at"], g["by"] = pick("Where", g["at"] if g["at"] is not None else u.you.system, seen), None
        imgui.pop_item_width()
        need = F.needs(kind)
        imgui.text_disabled(", ".join(f"{GOODS[q][0].lower()} {n:g} t" for q, n in need.items()) +
                            f". {u.plan_of(kind)[3] / 60:.0f} minutes")
        if kind == "factory":
            self._lines()
        why = u.may_commission(kind, g["at"], g["by"] or "")
        imgui.begin_disabled(bool(why))
        if imgui.button("Have it built", (-1, 32)):
            p = u.commission(kind, g["at"], g["by"] or "", makes=self.makes if kind == "factory" else ())
            if p is None:
                self.sound("ui_error", 0.3)
                self.note("There's no room for it there", False)
            else:
                self.asset = "place", p.id
                self.sound("ui_confirm", 0.4)
                self.did("ordered")
        imgui.end_disabled()
        imgui.text_disabled(why or "She buys what it takes on her way, out of your money.")

    # ------------------------------------------------------------------ by pod to another ship
    def change_to(self, c):
        """You go to a ship of yours, wherever she is."""
        u, sc = self.u, self.sc
        if u.may_change(c) or sc.may_leave() or self.trip is not None or self.then is not None:
            self.sound("ui_error", 0.3)
            return False
        self.shut()
        old = u.ship
        if u._same(old, c):
            self._dim(lambda: self._arrives(c, False), f"To the {c.name}")
            return True
        self.stand()
        self.trip = {"to": c.id, "t": 0.0, "stage": "out", "view": self.view, "way": self._pod_way(c)}
        if self.parked:  # (nothing's seen of it from in a harbour)
            self._dim(self._goes_over, f"A pod, to the {c.name}")
            return True
        self.mode, self.deck, self.view = "fly", None, "chase"
        self.stride, sc.auto = False, ("hold", None)
        self.sound("warp_in", 0.3, 1.5)
        self.say(f"To the {c.name}", 2.5)
        return True

    def _pod_way(self, c):
        """The way a pod goes off: toward her, if she's in the system, and clear of the hull."""
        u, sc = self.u, self.sc
        s = sc.ship
        x, y, z = s.right, s.top, s.ahead
        if u.system_of(c) == u.you.system:
            at = u.where(u.agents[c.agent]) if c.agent in u.agents else c.at
            m = next((m for m in sc.movers.values() if m.craft == c.id), None)
            at = m.ship.at if m is not None else at
            if at:
                to = ds.unit(sc.rel(at))
                return ds.unit(ds.add(to, y, 0.15))
        return ds.unit(ds.add(ds.add(z, y, 0.25), x, 0.5))

    def pod_at(self):
        """(where the pod is, from your ship; the way it goes), or None if there isn't one to be seen."""
        t = self.trip
        if t is None or self.parked:
            return None
        s = self.sc.ship
        long, side = s.spec["long"], s.right
        door = ds.add(ds.mul(side, long * 0.17 + 4.0), s.top, long * 0.03)
        k = t["t"]
        if t["stage"] == "out":
            clear = ds.mul(side, 5.0 * min(k, 1.2))
            return ds.add(ds.add(door, clear), t["way"], 2.5 * k + 26.0 * max(0.0, k - 0.7)**3), t["way"]
        k = max(0.0, 1.0 - k / IN)
        way = ds.unit(ds.add(ds.mul(side, -0.55), s.ahead, 0.8))
        return ds.add(ds.add(door, side, 3.0), way, -(420.0 + 2.0 * long) * k * k * k), way

    def trip_eye(self):
        """Where it's seen from: (eye, ahead, up, field of view), or None."""
        got = self.pod_at()
        if got is None:
            return None
        at, way = got
        s, t = self.sc.ship, self.trip
        if t["stage"] == "out":
            k = min(t["t"], 1.5)
            eye = ds.add(ds.add(ds.mul(s.right, s.spec["long"] * 0.17 + 21.0), t["way"], -13.0 + 2.0 * k), s.top,
                         s.spec["long"] * 0.03 + 5.0)
            look = ds.sub(at, eye)
        else:
            eye = ds.add(ds.add(at, way, -17.0), s.top, 4.5)
            look = ds.add(ds.sub(ds.mul(at, 0.45), eye), way, 6.0)
        return eye, ds.unit(look, s.ahead), s.top, 62.0

    def _travel(self, dt):
        """The pod's on its way: any key and it's there."""
        t = self.trip
        t["t"] += dt
        c = self.ctl
        skip = t["t"] > 0.3 and (c.tap("e", "f", "space", "return", "escape") or c.tap(1) or {"a", "i"} & self.hits)
        if t["stage"] == "out" and (skip or t["t"] > OUT):
            self._dim(self._goes_over, "On your way")
        elif t["stage"] == "in" and (skip or t["t"] > IN):
            self._dim(self._sits)

    def _goes_over(self):
        """In the dark: you're in the other ship's system, and the pod comes in."""
        t = self.trip
        if "began" not in t:
            c = self.u.craft(t["to"])
            if c is None or not self._arrives(c):
                self.view, self.trip = t["view"], None
                return None
            t["began"] = self.t
        if self.pic.store.need(self.pic.wanted(self)) < 0.985 and self.t - t["began"] < 12.0:
            return False
        if self.parked:  # (or in a harbour)
            return self._sits()
        t["stage"], t["t"] = "in", 0.0
        self.view = "chase"
        return None

    def _arrives(self, c, far=True):
        """You're in another ship of yours. Whether you could go."""
        u, came, long = self.u, self.u.you.system, self.sc.change(c)
        if long is None:
            self.sound("ui_error", 0.3)
            return False
        self._moved()
        self.course, self.parked = None, False
        if u.you.system != came:
            self.pic.arrive(self.sc)
            self.land, self.grounds = None, {}
        if u.you.place:
            self._park()
        if not far:
            self.say(f"Aboard the {c.name}")
            self.sound("lever", 0.4, 0.8)
        self.did("pod")
        self.save()
        return True

    def _sits(self):
        t, self.trip = self.trip, None
        self.view = "cockpit" if t["view"] in ("cockpit", "eyes") else "chase"
        self.say(f"Aboard the {self.u.ship.name}")
        self.sound("lever", 0.4, 0.8)

    # ------------------------------------------------------------------ a seat of your own
    def sit(self, spot):
        """Down in a free seat; aboard your own ship the overview's to hand."""
        d = self.deck
        self.seat = d.at, spot
        d.at, d.yaw, d.pitch, d.speed = tuple(spot.at), math.radians(spot.yaw), 0.0, 0.0
        self.near = None
        self.sound("lever", 0.15, 1.4)
        if self.mode == "aboard":
            self.open("Assets")

    def stand(self):
        """Up again, to where you were."""
        if self.seat is not None and self.deck is not None:
            self.deck.at = self.seat[0]
        self.seat = None

    def flown(self):
        """Whether somebody can fly her while you're about the ship."""
        return self.mode == "aboard" and not self.parked and self.u.piloted(self.u.ship)


def credits(n):
    return f"{n:,.0f}".replace(",", " ")


__all__ = ["Assets", "pick"]
