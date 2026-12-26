"""Tactics battles with others: how orders go round, for whatever draws a battle with tactics_view.Fight.

    class Screen(tactics_together.Orders, tactics_view.Fight):
        party = ...             # a together.Party (its game has party_turns = True)
        together = ...          # whether it's being used just now

Everybody has the whole battle and does the same things to it in the same order: an order is sent to the host, comes
back to all, and is only then obeyed. Nothing is rolled in a battle, so nothing else need be sent.

Side by side, the band is shared out: everybody has every second (or third...) of it, and the turn ends when all have
finished. Against each other (a tactics.Battle with rivals), each has a side: captain(side) says who.
"""
from andopy_gui.maker import together


class Orders:
    party, together = None, False
    sent = 0.0

    @property
    def asked(self):
        """Whether an order of mine has yet to come back (if it was lost on the way, not for ever)."""
        return self.together and self.sent > self.t - 5.0

    def captain(self, side):
        """The id of whoever has a side, of two rivals."""
        return self.party.order_of[side]

    def commander(self, u):
        """The id of whoever commands u."""
        p = self.party
        if self.b.rivals:
            return self.captain(u.side)
        who = p.order_of[[q.id for q in self.b.units if q.side == 0].index(u.id) % len(p.order_of)]
        return who if who in p.here else p.order_of[0]

    def mine(self, u):
        return not self.together or self.commander(u) == self.party.me

    def owner(self, u):
        if not self.together or self.b.rivals:
            return None
        return tuple(int(v * 255) for v in self.party.colour(self.commander(u)))

    def order(self, *cmd):
        if not self.together:
            self.obey(cmd)
            return
        if cmd == ("end",) and not self.b.rivals:               # (mine are done: the turn ends when everybody's are)
            cmd = ("done",)
        self.sent = self.t
        self.party.order(cmd)

    def follow(self):
        """Does the next thing somebody has ordered. Whether there was one."""
        got = self.party.take()
        if got is None:
            return False
        who, cmd = got
        if who == self.party.me:
            self.sent = 0.0
        b = self.b
        try:
            if cmd[0] == "over":
                if who == 0 and not b.rivals:
                    self.obey(("end",))
            elif cmd[0] == "end":
                if b.rivals and self.captain(b.side) == who:
                    self.obey(("end",))
            elif cmd[0] == "give":
                if b.rivals:
                    b.give_up(0 if self.captain(0) == who else 1)
            elif cmd[0] == "done":
                if not b.rivals:
                    for u in [u for u in b.heroes() if self.commander(u) == who]:
                        self.obey(("rest", u.id))
            elif cmd[0] in ("act", "walk", "undo", "rest"):
                if any(u.id == cmd[1] and self.commander(u) == who for u in b.heroes(b.side)):
                    self.obey(cmd)
        except together.NONSENSE:
            pass
        return True

    def after(self):
        b = self.b
        if not self.together:
            super().after()
            return
        if b.over or b.side != 0 and not b.rivals or self.follow():
            return
        if b.rivals:
            if not self.asked:
                super().after()
        elif all(u.done for u in b.heroes()):
            if self.party.hosting and not self.asked:
                self.sent = self.t
                self.party.order(("over",))
        elif not self.asked and (self.me is None or self.me.done or not self.me.here or not self.mine(self.me)):
            self.next_one()
