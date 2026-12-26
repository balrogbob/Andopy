"""One more page of a space game's menu (maker/cosmos_menu.py): a people of your own, its systems, its fleets, its wars
and its friends. The rules are procibattle.realm."""
from andopy_gui import imgui
from andopy_gui.maker.cosmos_draft import _big, _off, builders, credits
from procibattle import realm as R
from procibattle.hifi.hulls import STYLES
from procibattle.universe import FACTIONS

MOODS = [(0.75, "content"), (0.5, "getting by"), (0.3, "grumbling"), (R.UNREST, "angry"), (0.0, "about to rise")]


class Reign:
    """The part of cosmos_menu.Pages that has to do with it. banner: what's being chosen for a people that isn't yet."""

    banner = None

    def _hues(self, now):
        """Colours to choose from: the one that's chosen, or None."""
        got = None
        for i, hue in enumerate(R.COLOURS):
            imgui.push_id(i)
            if i:
                imgui.same_line()
            same = max(abs(a - b) for a, b in zip(hue, now)) < 0.01
            if imgui.color_button("hue", (*hue, 1.0), 0, (34, 26) if same else (24, 24)):
                got = hue
            imgui.pop_id()
        return got

    def _banner(self, b):
        """Name, colours and builders, in a dict. Whether anything's changed."""
        was = dict(b)
        _, b["name"] = imgui.input_text("Name###people", b["name"])
        b["colour"] = self._hues(b["colour"]) or b["colour"]
        styles = list(STYLES)
        got, n = imgui.combo("Your ships are built as by", styles.index(b["style"]), [builders(s) for s in styles])
        b["style"] = styles[n]
        return b != was

    def page_realm(self, f):
        u = self.u
        r = u.realm
        if r is None:
            b = self.banner = self.banner or {"name": "", "colour": R.COLOURS[0], "style": u.ship.style}
            _big("A people of your own")
            imgui.text_wrapped("You've a station, and people who live by it. Give them a name, and they can hold systems, "
                               "raise taxes and fleets, and go to war or not.")
            if b["style"] not in STYLES:
                b["style"] = list(STYLES)[0]
            self._banner(b)
            _off(bool(b["name"].strip()))
            if imgui.button("Speak for them", (-1, 40)):
                self.declare()
            imgui.end_disabled()
            return
        _big(r["name"])
        money = u.accounts()
        imgui.text(f"{credits(sum(money.values()))} credits a minute: taxes {credits(money['taxes'])}, patrols "
                   f"{credits(money['patrols'])}, fleets {credits(money['fleets'])}")
        imgui.text("Taxes")
        for i, (name, *_) in enumerate(R.TAXES):
            imgui.same_line()
            if imgui.radio_button(name, r["tax"] == i):
                r["tax"] = i
        self._systems()
        self._fleets()
        self._others()
        if imgui.collapsing_header("Name and colours"):
            b = {k: r[k] for k in ("name", "colour", "style")}
            if self._banner(b):
                u.rename(**b)

    def declare(self):
        """The people that's been thought up is yours. Whether it is."""
        b = self.banner
        ok = self.u.declare(b["name"], b["colour"], b["style"])
        self.sound("ui_confirm" if ok else "ui_error", 0.4)
        if ok:
            self.banner = None
            self.did("realm")
            self.save()
        return ok

    def annex(self, s):
        """Makes a system yours. Whether it is."""
        ok = self.u.annex(s.id)
        self.sound("ui_confirm" if ok else "ui_error", 0.4)
        if ok:
            self.did("annex")
            self.save()
        return ok

    def held(self, s):
        """What there is to say, and do, about who holds a system."""
        u = self.u
        if u.realm is None:
            return
        if s.owner == "you":
            mood = u.realm["mood"].get(str(s.id), 0.5)
            imgui.text_disabled(f"Yours. People are {next(w for low, w in MOODS if mood >= low)}.")
            return
        why = u.may_annex(s.id)
        if not why:
            if imgui.button(f"Make {s.name} yours"):
                self.annex(s)
            if s.owner:
                imgui.same_line()
                imgui.text_disabled(f"It's war with {FACTIONS[s.owner]['name']}")
        elif any(p.owner == "you" and p.dock for p in u.spots(s.id)):
            imgui.text_disabled(why)

    def _systems(self):
        u = self.u
        _big("Systems")
        mine = u.domain()
        if not mine:
            imgui.text_wrapped("None yet. A system's yours for the asking once you've a station there and its old people "
                               "have none: take theirs with marines, or shoot them down and build.")
        for s in mine:
            imgui.push_id(s.id)
            seat = u.capital.get("you") == s.id
            mood = u.realm["mood"].get(str(s.id), 0.5)
            imgui.text(s.name + (", the capital" if seat else ""))
            imgui.same_line()
            imgui.text_disabled(next(w for low, w in MOODS if mood >= low))
            if s.by and s.by != "you":
                imgui.same_line()
                imgui.text_colored((1.0, 0.45, 0.35, 1.0), f"{FACTIONS[s.by]['name']} is taking it")
            if not seat:
                imgui.same_line()
                if imgui.small_button("Rule from here"):
                    u.set_capital(s.id)
            imgui.progress_bar(mood, (-1, 5), "")
            imgui.pop_id()
        for s in u.systems:
            if s.owner != "you" and any(p.owner == "you" and p.dock for p in u.spots(s.id)):
                imgui.push_id(s.id)
                imgui.text(s.name)
                self.held(s)
                imgui.pop_id()

    def _fleets(self):
        u = self.u
        r = u.realm
        _big("Fleets")
        out = [a for a in u.agents.values() if a.job == "fleet" and a.faction == "you"]
        seat = u.capital.get("you")
        if seat is None:
            imgui.text_disabled("They need a capital to come from.")
            return
        got, n = imgui.slider_int("How many to keep up", r["fleets"], 0, R.MOST)
        if got:
            r["fleets"] = n
        imgui.text_disabled(f"{credits(R.FLEET)} credits each, and {credits(R.KEEP)} a minute. {len(out)} about now.")
        if r["fleets"] > len(out) and not any(p.kind == "yard" and p.owner == "you" for p in u.spots(seat)):
            imgui.text_wrapped("There's no shipyard of yours at the capital to build them.")
        at = [s for s in u.systems if s.owner not in ("", "you") and u.at_war("you", s.owner)]
        ids = [-2, -1] + [s.id for s in at]
        words = ["Look after what's ours", "Whatever's nearest of an enemy's"] + [
            f"{s.name}, of {FACTIONS[s.owner]['name']}" for s in at]
        got, n = imgui.combo("What they're to do", ids.index(r["aim"]) if r["aim"] in ids else 1, words)
        if got:
            u.aim(ids[n])
        for a in out:
            imgui.text_disabled(f"{a.name}: {len(a.wing)} ships, at {u.systems[a.system].name}")

    def _others(self):
        u = self.u
        _big("The others")
        for p in u.capital:
            if p == "you" or p not in FACTIONS:
                continue
            imgui.push_id(p)
            imgui.text_colored((*FACTIONS[p]["colour"], 1.0), FACTIONS[p]["name"])
            imgui.same_line()
            if u.at_war("you", p):
                price = u.peace_price(p)
                imgui.text("at war with you")
                imgui.same_line()
                if price is None:
                    imgui.text_disabled("they won't hear of peace yet")
                else:
                    _off(price <= u.you.money)
                    if imgui.small_button(f"Peace, for {credits(price)}" if price else "Take their offer of peace"):
                        self.sound("ui_confirm" if u.make_peace(p) else "ui_error", 0.4)
                    imgui.end_disabled()
            elif p in u.realm["allies"]:
                imgui.text("your ally")
            else:
                imgui.text_disabled(u.standing(p))
                imgui.same_line()
                why = u.may_ally(p)
                _off(not why)
                if imgui.small_button("Make an alliance"):
                    self.sound("ui_confirm" if u.ally(p) else "ui_error", 0.4)
                imgui.end_disabled()
                imgui.same_line()
                if imgui.small_button("Go to war"):
                    imgui.open_popup("war")
                if imgui.begin_popup("war"):  # (not by a slip of the thumb)
                    imgui.text(f"War with {FACTIONS[p]['name']}: are you sure?")
                    if imgui.button("Yes, war"):
                        u.start_war(p)
                        self.sound("ui_confirm", 0.4)
                        imgui.close_current_popup()
                    imgui.same_line()
                    if imgui.button("No"):
                        imgui.close_current_popup()
                    imgui.end_popup()
            imgui.pop_id()
