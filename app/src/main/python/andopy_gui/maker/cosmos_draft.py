"""Two more pages of a space game's menu (maker/cosmos_menu.py): what you can build, with a place to draw hulls of your
own, and research. The rules are procibattle.designing."""
from andopy_gui import imgui
from procibattle import deepspace as ds
from procibattle import designing as D
from procibattle.universe import FACTIONS, GOODS, SHIPS

GROUPS = {"shape": "Shape", "wings": "Wings and fins", "paint": "Paint", "fit": "What's fitted"}


def credits(n):
    return f"{n:,.0f}".replace(",", " ")


def builders(style):
    """Whose way of building it is."""
    return next((f["name"] for k, f in FACTIONS.items() if f["style"] == style and k != "you"), style.capitalize())


def slip_words(what, kind):
    """What a yard's at."""
    if kind == "genome":
        return "finding out how Genome Corp built a station"
    return {"study": "taking apart", "spy": "having drones look into"}.get(what, "building") + f" a {ds.called(kind)}"


def _off(on):
    imgui.begin_disabled(not on)


def _big(text):
    imgui.text_colored((1.0, 0.85, 0.5, 1.0), text)


def _stats(kind):
    q, (hold, _, guns, turrets) = ds.CLASSES[kind], SHIPS[kind]
    words = f"{q['long']:.0f} m, {q['fast']:.0f} m/s, shield {q['shield']:.0f}, hull {q['hull']:.0f}, hold {hold} t"
    return words + "".join(f", {n} {what}{'s' * (n != 1)}" for n, what in ((guns, "gun"), (turrets, "turret")) if n)


class Drafts:
    """The part of cosmos_menu.Pages that has to do with them. draft: the hull that's being drawn, or None; sample: the
    ship that's shown beside the page: (kind, style), or None."""

    draft = sample = None

    # ------------------------------------------------------------------ designs
    def page_designs(self, f):
        if self.draft is not None:
            return self._drafting(f)
        u = self.u
        here = u.places.get(u.you.place)
        own = here if here is not None and u.is_yard(here, "study") and here.owner == "you" else None
        if imgui.button("Draw a hull of your own", (-1, 36)):
            self.new_draft()
        self._slips()
        _big("What you can build")
        imgui.text_disabled(
            "At a yard of your own, or aboard ships that can. Other peoples' yards build your own hulls too." if own is
            None else f"{own.name} builds them out of its stores, and what's in your hold.")
        for i, d in enumerate(list(u.you.designs)):
            self._design(i, d, own)
        sale = u.plans_for_sale(here)
        if sale:
            imgui.separator()
            _big(f"Plans for sale at {here.name}")
            for kind, price in sale:
                imgui.push_id("plan" + kind)
                _off(price <= u.you.money)
                if imgui.small_button(f"Buy: {credits(price)}"):
                    self.learn_plans(kind)
                imgui.end_disabled()
                imgui.same_line()
                self._look_at(kind, here.looks)
                imgui.text(kind.capitalize())
                imgui.same_line()
                imgui.text_disabled(_stats(kind))
                imgui.pop_id()
        apart = [c for c in u.you.ships if own is not None and c.place == own.id and
                 (c is not u.ship) and u.design(c.kind, c.style) is None]
        if apart:
            imgui.separator()
            _big("Take one to pieces, to see how she's made")
            for c in apart:
                imgui.push_id(f"apart{c.id}")
                why = u.may_take_apart(c)
                _off(not why)
                if imgui.small_button("Take her apart") and u.take_apart(c):
                    self.note(f"The {c.name} is in pieces")
                    self.sound("anvil", 0.4)
                    self.did("apart")
                imgui.end_disabled()
                imgui.same_line()
                imgui.text(f"The {c.name}, {ds.called(c.kind)}, {builders(c.style)}" + (f": {why}" if why else ""))
                imgui.pop_id()

    def _look_at(self, kind, style):
        """A button that shows a ship beside the page."""
        on = self.sample == (kind, style)
        if imgui.small_button("Hide" if on else "Look"):
            self.sample = None if on else (kind, style)
        imgui.same_line()

    def _design(self, i, d, own):
        u, kind, style = self.u, d["kind"], d["style"]
        imgui.push_id(f"design{i}")
        self._look_at(kind, style)
        if own is not None:
            why = u.may_lay_down(own, kind, style)
            _off(not why)
            if imgui.small_button("Build"):
                self.lay_down(own, kind, style)
            imgui.end_disabled()
            imgui.same_line()
        if D.is_own(kind):
            if imgui.small_button("Change"):
                self.new_draft(kind, style)
            imgui.same_line()
            if imgui.small_button("Throw away"):
                u.forget(d)
            imgui.same_line()
        imgui.text(ds.called(kind).capitalize() if not D.is_own(kind) else ds.called(kind))
        imgui.same_line()
        imgui.text_disabled(f"{ds.base(kind) + ', ' if D.is_own(kind) else ''}{builders(style)}. {_stats(kind)}")
        if own is not None:
            need = u.to_build(kind)
            lack = u.short(own, need)
            words = ", ".join(f"{GOODS[g][0].lower()} {n:g} t" for g, n in need.items())
            imgui.text_colored((1.0, 0.7, 0.4, 1.0) if lack else (0.6, 0.8, 0.65, 1.0), "    " + words)
        imgui.pop_id()

    def _slips(self):
        """What your yards are at."""
        for p in self.u.places.values():
            for n, (what, kind, _, left, whole, _) in enumerate(p.slips if p.owner == "you" else ()):
                doing = slip_words(what, kind)
                if n == 0:
                    imgui.text(f"{p.name}: {doing}, {left / 60:.1f} minutes")
                    imgui.progress_bar(1.0 - left / max(whole, 1e-6), (-1, 6), "")
                else:
                    imgui.text_disabled(f"    then {doing}")

    def lay_down(self, p, kind, style):
        if self.u.lay_down(p, kind, style):
            self.note(f"A {ds.called(kind)} is begun at {p.name}")
            self.sound("arc_weld", 0.4)
            self.did("laid")
            return True
        self.sound("ui_error", 0.3)
        return False

    def learn_plans(self, kind):
        if self.u.buy_plans(kind):
            self.note(f"You can build a {kind}")
            self.sound("ui_confirm", 0.4)
            return True
        return False

    # ------------------------------------------------------------------ a hull of your own
    def new_draft(self, kind=None, style=None):
        """Begins to draw one, from one there is if it's said."""
        u = self.u
        base = ds.base(kind) if kind else ds.base(u.ship.kind)
        if base not in u.bases():
            base = u.bases()[0]
        self.draft = {
            "base": base, "style": style or next((s for s in (u.ship.style, ) if s in u.styles()), u.styles()[0]),
            "name": ds.called(kind) if kind else "", "parts": dict(D.values(kind or D.code(base))), "was": kind
        }
        self.sample = self.drawn(), self.draft["style"]

    def drawn(self):
        """The kind that what's being drawn is."""
        q = self.draft
        return D.code(q["base"], q["parts"], q["name"])

    def keep_draft(self):
        """Puts it among your designs, in place of the one it was drawn from."""
        u, q, kind = self.u, self.draft, self.drawn()
        old = u.design(q["was"]) if q["was"] else None
        if old is not None and q["was"] != kind and ds.called(q["was"]) == ds.called(kind):
            u.forget(old)
        if not u.keep(kind, q["style"]):
            if old is not None and old not in u.you.designs:
                u.you.designs.append(old)
            self.sound("ui_error", 0.3)
            return False
        self.note(f"The {ds.called(kind)} is among your designs")
        self.sound("ui_confirm", 0.4)
        self.did("drawn")
        self.draft = self.sample = None
        return True

    def _drafting(self, f):
        u, q = self.u, self.draft
        kind = self.drawn()
        why = u.unsound(kind, q["style"])
        _off(not why)
        if imgui.button("Keep it", (110, 34)):
            imgui.end_disabled()
            if self.keep_draft():
                return
            _off(True)
        imgui.end_disabled()
        imgui.same_line()
        if imgui.button("Never mind", (110, 34)):
            self.draft = self.sample = None
            return
        imgui.same_line()
        if imgui.button("As it comes", (110, 34)):
            q["parts"] = dict(D.values(D.code(q["base"])))
        if why:
            imgui.text_colored((1.0, 0.7, 0.4, 1.0), why)
        wide = imgui.get_content_region_avail()[0]
        imgui.push_item_width(wide * 0.55)
        _, q["name"] = imgui.input_text("Name", q["name"])
        bases, styles = u.bases(), u.styles()
        got, n = imgui.combo("Class", bases.index(q["base"]), [b.capitalize() for b in bases])
        if got:
            q["base"] = bases[n]
        got, n = imgui.combo("Built as by", styles.index(q["style"]), [builders(s) for s in styles])
        if got:
            q["style"] = styles[n]
        imgui.text_wrapped(_stats(kind))
        imgui.text_wrapped(f"About {credits(SHIPS[kind][1])} credits, or " + ", ".join(
            f"{n:g} t {GOODS[g][0].lower()}" for g, n in u.to_build(kind).items()))
        for group, title in GROUPS.items():
            if group == "fit":
                title += f": {D.points(kind)} of {u.budget()} points"
            if imgui.collapsing_header(title + "###" + group, imgui.TreeNodeFlags_.default_open if group in
                                       ("shape", "fit") else 0):
                for k, p in D.PARTS.items():
                    if p[4] == group:
                        self._part(q["parts"], k, p)
        imgui.pop_item_width()
        if not imgui.is_any_item_active():  # (not at every step of a slider: each is a ship to make)
            self.sample = kind, q["style"]

    @staticmethod
    def _part(v, k, p):
        title, a, b, _, group, ends = p
        if group == "paint":
            imgui.text(title)
            for i, hue in enumerate(D.HUES):
                if i % 11:
                    imgui.same_line()
                imgui.push_id(f"{k}{i}")
                if i == 0:
                    if imgui.small_button("(as theirs)" if v[k] else "[as theirs]"):
                        v[k] = 0
                elif imgui.color_button("hue", (*hue, 1.0), 0, (26 if v[k] == i else 18, 18)):
                    v[k] = i
                imgui.pop_id()
        elif len(ends) == b - a + 1 and isinstance(ends, tuple):
            got, n = imgui.combo(title + "##" + k, v[k] - a, list(ends))
            if got:
                v[k] = a + n
        else:
            got, n = imgui.slider_int(f"{title}##{k}", v[k], a, b)
            if got:
                v[k] = n
            if ends:
                imgui.same_line()
                imgui.text_disabled(ends if isinstance(ends, str) else f"{ends[0]} to {ends[1]}")

    # ------------------------------------------------------------------ research
    def page_research(self, f):
        u = self.u
        _big(f"Know-how: {u.you.lore:.0f}")
        imgui.text_disabled("It comes of scans and finds, of ships taken to pieces, and slowly from stations of yours.")
        if u.you.study:
            tech, left, whole = u.you.study
            imgui.text(f"{D.TECHS[tech][0]}: {left / 60:.1f} minutes to go")
            imgui.progress_bar(1.0 - left / max(whole, 1e-6), (-1, 8), "")
        flags = imgui.TableFlags_.row_bg | imgui.TableFlags_.borders_inner_v
        if not imgui.begin_table("research", 4, flags):
            return
        for i, wide in enumerate((1.0, 0.5, 2.6, 2.0)):
            imgui.table_setup_column(f"##{i}", imgui.TableColumnFlags_.width_stretch, wide)
        for tech, (name, does, top, _, _) in D.TECHS.items():
            n, cost = u.you.tech.get(tech, 0), u.cost_of(tech)
            imgui.table_next_row()
            imgui.push_id(tech)
            imgui.table_next_column()
            imgui.text(name)
            imgui.table_next_column()
            imgui.text("I" * n + "." * (top - n))
            imgui.table_next_column()
            imgui.text_disabled(does)
            imgui.table_next_column()
            if cost is None:
                imgui.text_disabled("all there is to know")
            else:
                _off(not u.you.study and cost[0] <= u.you.lore and cost[1] <= u.you.money)
                if imgui.small_button(f"{cost[0]} know-how, {credits(cost[1])}, {cost[2] / 60:.0f} min"):
                    self.look_into(tech)
                imgui.end_disabled()
            imgui.pop_id()
        imgui.end_table()

    def look_into(self, tech):
        if self.u.begin(tech):
            self.sound("ui_confirm", 0.4)
            self.did("research")
            return True
        self.sound("ui_error", 0.3)
        return False
