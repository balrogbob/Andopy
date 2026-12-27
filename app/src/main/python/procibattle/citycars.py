"""The cars of cyber cities (procibattle.cybercity): what each is like, and where they're sold. On wheels, or on air.

    citycars.CARS["saloon"]                      # name, health, speeds, turn, how it gathers speed, height, price
    mechs.spec("saloon", "city")                 # the same, as a mech's Spec: a car of yours is one of u.mechs
    u.cars_for_sale(), u.buy_car("saloon", 2, [system, body, *way])
    u.sell_car(car, 0.7)                         # what it brought

hifi.traffic draws them. Standard library only.
"""
CARS = {
    "runabout": ("Runabout", 260, (17.0, 28.0), 2.5, 7.0, 1.55, 4200),
    "saloon": ("Saloon", 340, (21.0, 37.0), 2.2, 9.0, 1.45, 9800),
    "van": ("Van", 480, (16.0, 26.0), 1.8, 6.0, 2.2, 8600),
    "hauler": ("Hauler", 950, (13.0, 21.0), 1.3, 4.0, 3.2, 21000),
    "patrol": ("Patrol car", 520, (24.0, 46.0), 2.4, 12.0, 1.5, 0),
    "skimmer": ("Skimmer", 300, (26.0, 54.0), 2.5, 13.0, 1.35, 26000),
    "glider": ("Glider", 420, (31.0, 68.0), 2.3, 15.0, 1.4, 64000),
    "lifter": ("Lifter", 850, (18.0, 34.0), 1.6, 7.0, 2.6, 38000),
    "warden": ("Police glider", 900, (33.0, 76.0), 2.6, 17.0, 1.5, 0),
}
HOVER = ("skimmer", "glider", "lifter", "warden")
LAW = ("patrol", "warden")
PAINTS = 8
STREET = ("runabout", "saloon", "saloon", "runabout", "van", "hauler")  # what's met with, as often as it's here
STOLEN, SELL = 0.25, 0.6
CEILING = 420.0  # metres: no higher than this


class Dealers:
    """What a Universe has of them."""

    @staticmethod
    def cars_for_sale():
        """[(kind, name, price, whether it flies)]"""
        return [(k, v[0], v[6], k in HOVER) for k, v in CARS.items() if v[6]]

    @property
    def cars(self):
        return [m for m in self.mechs if m["kind"] in CARS]

    def buy_car(self, kind, paint, at, price=None):
        """A new one, standing at [system, body, x, y, z]. Gives it, or why not."""
        if kind not in CARS or not CARS[kind][6]:
            return "They haven't got one"
        price = CARS[kind][6] if price is None else price
        if price > self.you.money:
            return "You haven't the money"
        self.you.money -= price
        m = self.new_mech(kind, "city", {})
        m["paint"], m["at"] = int(paint) % PAINTS, list(at)
        self.note("car", kind)
        return m

    def car_worth(self, m, share=0.0):
        """What it would bring. share: what whoever buys stolen ones gives for them, of what they're worth."""
        price = CARS[m["kind"]][6] or 30000
        return price * (max(STOLEN, share) if m["stolen"] else SELL) * (0.3 + 0.7 * m["health"])

    def sell_car(self, m, share=0.0):
        got = self.car_worth(m, share)
        self.mechs.remove(m)
        self.you.money += got
        self.note("carsale", m["kind"])
        return got


__all__ = ["CARS", "HOVER", "LAW", "PAINTS", "Dealers"]
