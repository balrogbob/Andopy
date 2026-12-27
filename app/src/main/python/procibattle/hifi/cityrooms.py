"""What's behind the doors of a cyber city (procibattle.cybercity): shops, bars, hospitals, police stations, flats and
houses, and the floors of a megabuilding, in high detail. All Interiors, as hifi.rooms has them.

    inn = cityrooms.inside("guns", "league", seed=3)             # the door's at x 0, z 0, and the rooms go to -z
    inn = cityrooms.inside("home", "league", 3, home=home)       # with the walls and floors of a procibattle.homes home
    inn = cityrooms.inside("mega", "league", 3, level=2)         # a floor of one: cybercity.STOPS
    cityrooms.home_rooms("home", 0), .home_clear("home", 0)      # for procibattle.homes; None where nobody lives
    cityrooms.SHOWN                                              # [(x, z, yaw)]: where a dealer's cars stand

Its windows are clear and look out over the street, or from however high up it is: whoever draws it leaves out the
building it's in (city.block(..., without=i)).
"""
from ..cybercity import SHOPS, STOPS
from .arcology import Decks

FLAT = ((-6.4, -8.6, 2.4, -0.7), (2.8, -5.2, 7.6, -0.7), (2.8, -8.6, 7.6, -5.6))
HOUSE = ((-8.0, -10.4, 3.2, -0.7), (3.6, -5.4, 9.6, -0.7), (3.6, -10.4, 9.6, -5.8), (-8.0, -15.8, -1.4, -10.8),
         (-1.0, -15.8, 3.2, -10.8))
HIGH = ((-13.0, -11.0, 1.8, -0.7), (2.2, -7.4, 11.4, -0.7), (2.2, -11.0, 11.4, -7.8))  # (a megabuilding's)
SHOWN = ((-6.2, -4.6, 35.0), (0.0, -7.2, 0.0), (6.2, -4.6, -35.0))


class Rooms(Decks):
    deep = False  # (it has windows)


def homely(what, level=0):
    """Whether somebody could live behind such a door."""
    return what in ("home", "villa") or what == "mega" and STOPS[level][2] == "homes"


def home_rooms(what, level=0):
    """[(x0, z0, x1, z1)] of a home's rooms, the largest first; None if it isn't one."""
    return {"home": FLAT, "villa": HOUSE, "mega": HIGH}[what] if homely(what, level) else None


def home_clear(what, level=0):
    """[(x, z, r)] of what stays free in it: its doors."""
    return {"home": [(-2.0, -8.6, 1.3), (2.6, -3.0, 1.1), (5.2, -5.4, 1.0)],
            "villa": [(-2.4, -0.7, 1.4), (3.4, -3.0, 1.1), (6.6, -5.6, 1.0), (-4.7, -10.6, 1.1), (1.1, -10.6, 1.0)],
            "mega": [(-5.0, -11.0, 1.3), (2.0, -4.0, 1.1), (6.8, -7.6, 1.0)]}[what]


def _living(inn, rects, high, look):
    out = []
    for i, r in enumerate(rects):
        out.append(inn.room("home", *r, high, look[i], "home" if not i else f"home {i}"))
    return out


def _way_in(inn, r, wide=2.0, x=0.0):
    out = inn.room("bay", x - 3.0, 0.4, x + 3.0, 3.6, name="out")
    inn.door(out, r, wide, at=x, open_=True)


def _flat(inn):
    a, b, c = _living(inn, FLAT, 3.0, ("sw", "se", "e"))
    inn.door(a, b, 1.2, at=-3.0)
    inn.door(b, c, 1.1, at=5.2)
    hall = inn.room("corridor", -4.6, -12.4, 0.6, -9.0, 2.8, (), "out")
    inn.door(a, hall, 1.4, at=-2.0)


def _house(inn):
    a, b, c, d, e = _living(inn, HOUSE, 3.3, ("sw", "se", "e", "nw", "n"))
    _way_in(inn, a, 1.4, -2.4)
    inn.door(a, b, 1.2, at=-3.0)
    inn.door(b, c, 1.1, at=6.6)
    inn.door(a, d, 1.2, at=-4.7)
    inn.door(a, e, 1.1, at=1.1)


def _simple(inn, what):
    """One room to do business in and another behind it."""
    kind, w, d, h, back = {
        "guns": ("shop", 10.0, 9.0, 3.5, "guard"), "outfit": ("shop", 12.0, 8.0, 3.6, "quarters"),
        "food": ("market", 13.0, 11.0, 4.0, "cargo"), "parts": ("workshop", 14.0, 11.0, 5.0, "cargo"),
        "gear": ("workshop", 11.0, 9.0, 4.2, "cargo"), "bar": ("bar", 14.0, 12.0, 3.8, "cargo")
    }[what]
    r = inn.room(kind, -w / 2, -0.7 - d, w / 2, -0.7, h, "s", "front")
    _way_in(inn, r)
    b = inn.room(back, -w / 2, -6.1 - d, w / 2, -1.1 - d, min(h, 3.4), (), "back")
    inn.door(r, b, at=w * 0.25)
    if what == "bar":
        g = inn.room("lookout", w / 2 + 0.4, -0.7 - d, w / 2 + 7.0, -0.7, h, "se", "snug")
        inn.door(r, g, 2.4)


def _cars(inn):
    r = inn.room("home", -10.5, -11.0, 10.5, -0.7, 4.6, "sew", "showroom")
    _way_in(inn, r, 3.0)
    o = inn.room("workshop", -5.0, -18.4, 5.0, -11.4, 3.6, (), "bench")
    inn.door(r, o, 2.2, at=2.8)


def _office(inn):
    r = inn.room("hall", -8.0, -16.7, 8.0, -0.7, 6.6, "s", "front")
    _way_in(inn, r, 2.6)
    a = inn.room("office", -8.0, -25.1, -0.3, -17.1, 3.4, (), "desk")
    b = inn.room("office", 0.3, -25.1, 8.0, -17.1, 3.4, (), "other desk")
    inn.door(r, a)
    inn.door(r, b)
    c = inn.room("office", 8.4, -12.0, 17.0, -4.0, 3.4, "s", "corner")
    inn.door(r, c)


def _clinic(inn):
    r = inn.room("hall", -9.0, -14.7, 9.0, -0.7, 5.0, "s", "front")
    _way_in(inn, r, 2.6)
    way = inn.room("corridor", -20.0, -18.7, 20.0, -15.1, 3.2, (), "way")
    inn.door(r, way, 3.0, open_=True)
    for i, (x, kind) in enumerate(((-20.0, "medbay"), (-6.6, "medbay"), (6.8, "medbay"))):
        w = inn.room(kind, x, -27.1, x + 13.0, -19.1, 3.2, (), f"ward {i}")
        inn.door(way, w)
    a = inn.room("office", -20.0, -14.7, -9.4, -6.0, 3.3, "s", "desk")
    b = inn.room("garden", 9.4, -14.7, 20.0, -6.0, 4.2, "s", "garden")
    inn.door(r, a)
    inn.door(r, b, 2.4)


def _police(inn):
    r = inn.room("hall", -7.5, -12.7, 7.5, -0.7, 4.6, "s", "front")
    _way_in(inn, r, 2.4)
    a = inn.room("office", -17.0, -12.7, -7.9, -3.7, 3.3, "s", "desk")
    inn.door(r, a)
    way = inn.room("corridor", -17.0, -16.7, 17.0, -13.1, 3.0, (), "way")
    inn.door(r, way, 2.4)
    b = inn.room("guard", 7.9, -12.7, 17.0, -3.7, 3.3, "s", "ready room")
    inn.door(r, b)
    for i in range(4):  # cells
        x = -17.0 + i * 5.2
        c = inn.room("quarters", x, -21.9, x + 4.8, -17.1, 2.8, (), f"cell {i}")
        inn.door(way, c, 1.2)
    c = inn.room("bridge", 4.4, -26.7, 17.0, -17.1, 4.2, (), "control")
    inn.door(way, c)


def _mega(inn, level):
    kind = STOPS[level][2]
    if kind == "lobby":
        r = inn.room("hall", -17.0, -33.0, 17.0, -0.7, 12.0, "s", "front")
        _way_in(inn, r, 5.0)
        for x, k, n in ((17.4, "shop", "corner shop"), (17.4, "bar", "tea bar"), (-29.4, "office", "desk"),
                        (-29.4, "quarters", "porters")):
            z = -14.0 if n in ("corner shop", "desk") else -29.0
            q = inn.room(k, x, z - 5.5, x + 12.0, z + 5.5, 3.6, (), n)
            inn.door(r, q, 2.2)
        far = -33.0
    elif kind == "homes":
        a, b, c = _living(inn, HIGH, 3.4, ("sw", "se", "e"))
        inn.door(a, b, 1.3, at=-4.0)
        inn.door(b, c, 1.1, at=6.8)
        r = inn.room("corridor", -30.0, -15.0, 30.0, -11.4, 3.0, "we", "way")
        inn.door(a, r, 1.5, at=-5.0)
        for i, x in enumerate((-30.0, -22.0, 12.4, 20.4)):  # (the neighbours)
            q = inn.room("quarters", x, -11.0, x + 7.6, -0.7, 3.0, "s", f"flat {i}")
            inn.door(r, q, 1.4)
        for i, x in enumerate((-30.0, -18.0, 6.4, 18.4)):
            q = inn.room("quarters", x, -24.0, x + 11.6, -15.4, 3.0, (), f"flat {i + 4}")
            inn.door(r, q, 1.4)
        far = -15.0
    else:
        sort, w, d, h, sides = {
            "market": ("mall", 14.2, 28.4, 6.0, ("shop", "workshop")), "food": ("market", 16.0, 22.0, 5.0,
                                                                              ("bar", "garden")),
            "works": ("workshop", 13.0, 14.0, 5.0, ("workshop", "cargo")),
            "clinic": ("medbay", 13.0, 12.0, 3.6, ("medbay", "office")),
            "police": ("guard", 11.0, 12.0, 3.6, ("office", "quarters")),
            "office": ("bridge", 11.0, 14.0, 4.4, ("office", "office")), "garden": ("park", 14.2, 28.4, 9.0,
                                                                                  ("garden", "lookout")),
            "skybar": ("bar", 15.0, 14.0, 5.0, ("lookout", "lookout"))
        }[kind]
        front = inn.room(sort, -w, -0.7 - d, w, -0.7, h, "sew" if kind in ("skybar", "garden") else "s", "front")
        for q, k in zip((-1, 1), sides):
            s = inn.room(k, q * (w + 0.4), -0.7 - d, q * (w + 11.4), -0.7 - max(0.0, d - 14.0), min(h, 4.2),
                         "s" + ("w" if q < 0 else "e"), "desk" if k == "office" and q > 0 else f"side {q}")
            inn.door(front, s, 2.4)
        r = inn.room("corridor", -6.0, -6.7 - d, 6.0, -1.1 - d, 3.6, (), "landing")
        inn.door(front, r, 4.0, 3.2, open_=True)
        far = -6.7 - d
    lift = inn.room("lift", -4.5, far - 9.4, 4.5, far - 0.4, 3.8, (), "lift")
    inn.door(r, lift, 2.6, at=0.0, open_=True)


def inside(what, style="league", seed=0, detail=1.0, level=0, home=None):
    """An Interior, built (see the module doc). home: a procibattle.homes home, or its (wall, floor)."""
    if what not in SHOPS:
        raise ValueError(f"unknown door {what!r}: use one of {tuple(SHOPS)}")
    inn = Rooms(style, f"city-{what}-{seed}-{level}", detail)
    if homely(what, level):
        wall, floor = (home["wall"], home["floor"]) if isinstance(home, dict) else home or (seed % 8, seed * 3 % 8)
        inn.home = {"wall": wall, "floor": floor}
    if what == "mega":
        _mega(inn, level)
    else:
        {"home": _flat, "villa": _house, "cars": _cars, "office": _office, "clinic": _clinic,
         "police": _police}.get(what, lambda inn: _simple(inn, what))(inn)
    inn.build()
    if what == "police":
        inn._serve(inn.room_of("front"), "police", "e", 3.4, False)
    elif what == "clinic":
        inn._serve(inn.room_of("front"), "healing", "w", 3.4, False)
    elif what == "mega" and STOPS[level][2] == "police":
        inn._serve(inn.room_of("landing"), "police", "w", 2.6, False)
    elif what == "mega" and STOPS[level][2] == "lobby":
        inn._serve(inn.room_of("front"), "missions", "w", 4.0, False)
    return inn


__all__ = ["SHOWN", "Rooms", "home_clear", "home_rooms", "homely", "inside"]
