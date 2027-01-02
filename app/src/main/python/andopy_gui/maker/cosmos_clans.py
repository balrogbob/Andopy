"""The pirate clans' page of a space game's menu: who they are, where they live, how big they've got, and what you'd like
for one you've got rid of. Outlaws is a part of cosmos_menu.Menu; the rules are procibattle.clans.
"""
from andopy_gui import imgui
from procibattle import clans as C

GOLD, RED, FINE = (1.0, 0.8, 0.4, 1.0), (1.0, 0.55, 0.4, 1.0), (0.6, 0.8, 0.65, 1.0)


def _money(n):
    return f"{n:,.0f}".replace(",", " ")


class Outlaws:
    """What a Voyage has of them."""
    _told_of = ()

    def _clan_pages(self):
        return [("Pirates", self.page_clans)] if self.u.clans else []

    def _clans_said(self):
        """For _now_and_then: one that's gone asks for your word once."""
        new = [i for i in self.u.rewards() if i not in self._told_of]
        beaten = len(self.u.you.more.get("clans_beaten", ()))
        if beaten > getattr(self, "_beaten", beaten):
            self.sound("level_up", 0.5)
            if not self.committed:
                self.save()
        self._beaten = beaten
        for i in new:
            self._told_of = (*self._told_of, i)
            self.note(f"The {self.u.clans[i]['name']} clan's base is empty. Have it, or the bounty: it's on the Pirates "
                      "page of the menu")

    def page_clans(self, f):
        from andopy_gui.maker.cosmos_menu import big
        u = self.u
        for i in u.rewards():
            imgui.push_id(f"won{i}")
            c, got = u.clans[i], u.reward(i)
            big(f"The {c['name']} clan is finished")
            imgui.text_wrapped(f"There's nobody left of them. {got['base'].name}, in {u.systems[c['home']].name}, is yours if "
                               "you want it, or there's the bounty.")
            if imgui.button(f"The bounty: {_money(got['bounty'])}", (-1, 36)):
                u.take_reward(i, "bounty")
                self.sound("coin", 0.5)
                self.save()
            elif imgui.button(f"{got['base'].name}, and all that's in it", (-1, 36)):
                u.take_reward(i, "base")
                self.sound("build_complete", 0.5)
                self.did("seize")
                self.save()
            imgui.pop_id()
            imgui.separator()
        big("Clans")
        imgui.text_disabled("They grow for as long as they're left alone, and rob whoever's within two jumps.")
        for i, c in sorted(u.clans.items(), key=lambda e: -e[1]["stage"]):
            if c.get("gone"):
                continue
            imgui.push_id(i)
            s, p = u.systems[c["home"]], u.clan_base(i)
            imgui.text_colored(RED if c["stage"] > 2 else GOLD, c["name"])
            imgui.same_line()
            imgui.text(f"in {s.name}: {C.CALLED[c['stage']]}")
            n = c["ships"]
            about = f"{n} ships" if n <= 12 else f"about {round(n, -1)} ships"
            imgui.text_disabled(f"    {about}" + (f", {c['yours']} shot down by you" if c["yours"] else ""))
            imgui.text_colored(FINE, f"    Bounty: {_money(u.bounty_on(i))}" + (", or their base" if p else ""))
            goal = p if p is not None and p.known else (u.spots(s.id, "belt") or u.spots(s.id))[0]
            if imgui.small_button("Set a course"):
                self.set_course(("place", goal.id))
            imgui.pop_id()
        if all(c.get("gone") for c in u.clans.values()):
            imgui.text("Nobody's left. It won't stay like that for ever.")
        done = u.you.more.get("clans_beaten")
        if done:
            big("Got rid of")
            imgui.text_wrapped(", ".join(done))


__all__ = ["Outlaws"]
