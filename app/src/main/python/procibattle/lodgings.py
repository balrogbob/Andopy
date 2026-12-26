"""Homes to rent or buy in the cyber cities of a procibattle.universe (procibattle.cybercity): the terms of it.
What's in them is procibattle.homes. A part of every Universe.

    u.lodging(place, door, level=0)              # a Lodging: .key .name .price .rent (a day), and .home if it's yours
    u.rent_home(q), u.buy_home(q)                # "" or why not. Rent's taken each day; one unpaid for DAYS_GRACE is
    u.leave_home(q)                              #   lost, with half of what the furniture cost. Gives what you got
    u.lodgings()                                 # [Lodging]: all that are yours, wherever they are

Standard library only.
"""
from dataclasses import dataclass, field

from . import cybercity, homes
from .deepspace import DAY

PRICES = {"home": 38000.0, "villa": 240000.0, "mega": 62000.0}
DAYS_GRACE = 3.0
SHARE = 0.75  # of its price, when it's sold again


@dataclass
class Lodging:
    key: str
    name: str
    place: object
    door: cybercity.Door
    level: int
    price: float
    rent: float  # a day
    home: dict = field(default=None)  # as procibattle.homes has it, if it's yours
    owned: bool = False
    due: float = 0.0  # when the rent's next taken


class Lodgings:
    """What a Universe has of it."""

    @property
    def _kept(self):
        return self.you.more.setdefault("homes", {})

    def lodging(self, p, door, level=0):
        """What there is to be had behind a door of a city; None if nobody lives there."""
        if door.what not in PRICES or door.what == "mega" and cybercity.STOPS[level][2] != "homes":
            return None
        c = cybercity.plan(p.seed, p.has["city"]["km2"])
        door = c.main_door(door)
        key = f"{p.id}/{door.index}" + (f"/{level}" if level else "")
        cell = c.cells[door.cell]
        price = PRICES[door.what] * (0.85 + 0.06 * (door.index * 7 % 6)) * (1.25 if cell.district == "core" else 1.0)
        if door.what == "mega":
            price *= 0.8 + 0.6 * cybercity.STOPS[level][1]
        if "landlord" in self.you.more.get("foot", {}).get("cities", {}).get(p.id, {}).get("perks", ()):
            price *= 0.75
        price = round(price / 100) * 100.0
        up = cybercity.STOPS[level][0].lower().replace("homes, ", "")
        name = {"home": "Flat", "villa": "House", "mega": f"Flat, {up} of a megabuilding"}[door.what]
        q = Lodging(key, f"{name}, {cybercity.DISTRICTS[cell.district]}", p, door, level, price,
                    round(price / 100 / 10) * 10.0)
        k = self._kept.get(key)
        if k is not None:
            q.home, q.owned, q.due = k["home"], k["owned"], k["due"]
        return q

    def lodgings(self):
        out = []
        for key in self._kept:
            i, door, *level = key.split("/")
            p = self.places.get(i)
            if p is not None and cybercity.is_one(p):
                c = cybercity.plan(p.seed, p.has["city"]["km2"])
                out.append(self.lodging(p, c.doors[int(door)], int(level[0]) if level else 0))
        return out

    def rent_home(self, q):
        if q.home is not None:
            return "It's yours already"
        if self.you.money < q.rent:
            return "You haven't the first day's rent"
        self.you.money -= q.rent
        self._move_in(q, False)
        return ""

    def buy_home(self, q):
        if q.owned:
            return "It's yours already"
        if self.you.money < q.price:
            return "You haven't the money"
        self.you.money -= q.price
        self._move_in(q, True)
        return ""

    def _move_in(self, q, owned):
        if q.home is None:
            q.home = homes.new()
        q.owned, q.due = owned, self.time + DAY
        self._kept[q.key] = {"home": q.home, "owned": owned, "due": q.due}
        self.note("lodging", "bought" if owned else "rented")

    def leave_home(self, q):
        """You give it up, and sell it if you'd bought it. What you got for it, with the furniture."""
        if q.home is None:
            return 0.0
        got = homes.worth(q.home) * homes.BACK + (q.price * SHARE if q.owned else 0.0)
        self._kept.pop(q.key, None)
        self.you.money += got
        q.home, q.owned = None, False
        return got

    def _lodgings_step(self):
        """Now and then: the rent."""
        for key, k in list(self._kept.items()):
            if k["owned"] or self.time < k["due"]:
                continue
            q = next((q for q in self.lodgings() if q.key == key), None)
            if q is None:
                self._kept.pop(key)
            elif self.you.money >= q.rent:
                self.you.money -= q.rent
                k["due"] += DAY
            elif self.time - k["due"] > DAYS_GRACE * DAY:
                got = self.leave_home(q)
                self.say(f"You've been put out of the {q.name[0].lower()}{q.name[1:]}, for the rent. "
                         f"Your things fetched {got:,.0f}")


__all__ = ["Lodging", "Lodgings", "PRICES"]
