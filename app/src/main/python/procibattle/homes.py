"""Rooms of your own, to paint and furnish: the rules of it. How it looks is hifi.furnish.

    home = homes.new()                                       # plain data, to keep with whatever it belongs to
    homes.fits(home, rooms, "sofa", (x, z), turn=90)         # "" or why not. rooms: hifi.rooms' Rooms, or (x0, z0,
    homes.put(home, rooms, "sofa", (x, z), 90, colour=2)     #   x1, z1); clear: [(x, z, r)] what stays free, the doors
    homes.at(home, (x, z)), homes.take(home, i)              # the thing there; and away with it
    homes.blocks(home), homes.seats(home)                    # what's in the way of feet; where one can sit, and lie
    homes.settle(home, rooms, clear)                         # something to begin with, if there's nothing in it

A home is {"wall", "floor": numbers into WALLS and FLOORS, "things": [[kind, x, z, turn, colour], ...]}. Turns are in
degrees, and 0 faces +z. Standard library only."""
import math

# (name, price, wide, deep, high, group, what one does with it: sit, lie, use, or "")
CATALOGUE = {
    "sofa": ("Sofa", 900, 2.1, 0.95, 0.85, "Seats", "sit"), "armchair": ("Armchair", 480, 0.9, 0.9, 0.95, "Seats",
                                                                         "sit"),
    "chair": ("Chair", 90, 0.5, 0.52, 0.95, "Seats", "sit"), "stool": ("Stool", 60, 0.42, 0.42, 0.7, "Seats", "sit"),
    "recliner": ("Recliner", 1200, 0.85, 1.6, 1.0, "Seats", "sit"), "bench": ("Bench", 260, 1.8, 0.5, 0.45, "Seats",
                                                                              "sit"),
    "bed": ("Single bed", 700, 1.05, 2.1, 0.9, "Beds", "lie"), "double bed": ("Double bed", 1600, 1.9, 2.2, 1.0, "Beds",
                                                                              "lie"),
    "bunk": ("Bunk beds", 900, 1.05, 2.1, 1.9, "Beds", "lie"),
    "table": ("Dining table", 420, 1.8, 0.95, 0.75, "Tables", ""),
    "round table": ("Round table", 380, 1.2, 1.2, 0.75, "Tables", ""),
    "low table": ("Low table", 220, 1.2, 0.7, 0.4, "Tables", ""), "desk": ("Desk", 540, 1.5, 0.75, 0.76, "Tables", ""),
    "bar": ("Bar", 1800, 2.4, 0.7, 1.1, "Tables", ""),
    "kitchen": ("Kitchen", 2600, 2.8, 0.65, 2.1, "Fittings", ""), "fridge": ("Cold store", 650, 0.75, 0.7, 1.9,
                                                                             "Fittings", ""),
    "wardrobe": ("Wardrobe", 760, 1.8, 0.62, 2.2, "Fittings", ""),
    "chest": ("Chest of drawers", 340, 1.1, 0.5, 0.95, "Fittings", ""),
    "bookcase": ("Bookcase", 420, 1.2, 0.34, 2.1, "Fittings", ""), "locker": ("Locker", 200, 0.6, 0.55, 1.9, "Fittings",
                                                                              ""),
    "shower": ("Shower", 900, 1.0, 1.0, 2.2, "Fittings", ""), "basin": ("Basin and mirror", 380, 0.9, 0.5, 1.9,
                                                                        "Fittings", ""),
    "terminal": ("Terminal", 2200, 1.4, 0.8, 1.35, "Machines", "use"),
    "screen": ("Wall screen", 1500, 2.2, 0.16, 1.9, "Machines", ""),
    "holo": ("Star table", 5200, 1.3, 1.3, 1.6, "Machines", "use"), "music": ("Music player", 800, 1.2, 0.45, 1.2,
                                                                              "Machines", ""),
    "runner": ("Running machine", 1100, 0.85, 1.8, 1.35, "Machines", ""), "weights": ("Weights", 600, 1.4, 1.5, 1.2,
                                                                                      "Machines", ""),
    "arcade": ("Games cabinet", 1700, 0.75, 0.85, 1.8, "Machines", ""),
    "lamp": ("Floor lamp", 140, 0.4, 0.4, 1.7, "Lights", ""), "globe": ("Globe light", 180, 0.45, 0.45, 0.45, "Lights",
                                                                        ""),
    "fire": ("Fireplace", 2400, 1.8, 0.5, 1.25, "Lights", ""),
    "fern": ("Fern", 80, 0.6, 0.6, 1.1, "Plants", ""), "tree": ("Tree in a tub", 320, 1.0, 1.0, 2.4, "Plants", ""),
    "planter": ("Planter", 210, 1.6, 0.45, 0.9, "Plants", ""), "tank": ("Fish tank", 2900, 1.6, 0.6, 1.5, "Plants", ""),
    "rug": ("Rug", 260, 3.0, 2.0, 0.02, "For show", ""), "round rug": ("Round rug", 240, 2.4, 2.4, 0.02, "For show",
                                                                       ""),
    "picture": ("Picture", 300, 1.3, 0.06, 2.0, "For show", ""), "statue": ("Statue", 3600, 0.7, 0.7, 1.9, "For show",
                                                                            ""),
    "model ship": ("Model ship", 1900, 1.1, 0.5, 1.5, "For show", ""), "relic": ("Relic in a case", 6400, 0.7, 0.7, 1.6,
                                                                                 "For show", ""),
    "aquarium wall": ("Wall of water", 14000, 3.6, 0.5, 2.6, "For show", ""),
}
GROUPS = tuple(dict.fromkeys(r[5] for r in CATALOGUE.values()))
FLAT = ("rug", "round rug")  # these lie under other things, and are no trouble to feet
HUNG = ("picture", "screen")  # and these are on a wall
WALLS = {"Ivory": (0.80, 0.77, 0.70), "Slate": (0.24, 0.27, 0.32), "Sea": (0.24, 0.42, 0.46),
         "Terracotta": (0.58, 0.31, 0.21),
         "Moss": (0.30, 0.37, 0.25), "Plum": (0.33, 0.20, 0.32), "Sand": (0.66, 0.55, 0.40),
         "Night": (0.09, 0.10, 0.15)}
FLOORS = {"Oak": (0.46, 0.31, 0.18), "Pale wood": (0.66, 0.54, 0.39), "Dark wood": (0.20, 0.13, 0.09),
          "Stone": (0.42, 0.42, 0.42),
          "White stone": (0.76, 0.75, 0.72), "Grey carpet": (0.30, 0.31, 0.34), "Red carpet": (0.42, 0.12, 0.11),
          "Blue carpet": (0.13, 0.21, 0.36)}
COLOURS = {"Grey": (0.36, 0.37, 0.40), "Cream": (0.78, 0.72, 0.60), "Rust": (0.60, 0.26, 0.13),
           "Teal": (0.12, 0.40, 0.42),
           "Navy": (0.11, 0.17, 0.32), "Olive": (0.34, 0.36, 0.17), "Wine": (0.40, 0.09, 0.14),
           "Black": (0.06, 0.06, 0.07)}
MOST = 120
BACK = 0.5  # of its price, when it's sold again
STEP = 0.1  # things stand on a grid this fine


def new():
    return {"wall": 0, "floor": 0, "things": []}


def price(kind):
    return CATALOGUE[kind][1]


def _box(r):
    return (r.x0, r.z0, r.x1, r.z1) if hasattr(r, "x0") else tuple(r)


def _sides(kind, turn):
    """Half as wide and as deep as it is, turned."""
    w, d = CATALOGUE[kind][2:4]
    a = math.radians(turn)
    c, s = abs(math.cos(a)), abs(math.sin(a))
    return (w * c + d * s) / 2, (w * s + d * c) / 2


def snap(kind, rooms, at, turn=0.0):
    """Where it would really go: on the grid, against a wall that's near, or on it if that's where it
    hangs. Gives (x, z, turn)."""
    x, z = at
    r = next((b for b in map(_box, rooms) if b[0] <= x <= b[2] and b[1] <= z <= b[3]), None)
    if r is None:
        return round(x / STEP) * STEP, round(z / STEP) * STEP, turn
    walls = [(x - r[0], 90.0), (r[2] - x, 270.0), (z - r[1], 0.0), (r[3] - z, 180.0)]
    if kind in HUNG:
        turn = min(walls)[1]
    w, d = _sides(kind, turn)
    x, z = round(x / STEP) * STEP, round(z / STEP) * STEP
    if kind not in FLAT:
        near = 1e9 if kind in HUNG else 0.35
        gap = 0.03 if kind in HUNG else 0.10
        side = min(walls)[1] if kind in HUNG else None
        if x - w - r[0] < near and side in (None, 90.0):
            x = r[0] + w + gap
        elif r[2] - x - w < near and side in (None, 270.0):
            x = r[2] - w - gap
        if z - d - r[1] < near and side in (None, 0.0):
            z = r[1] + d + gap
        elif r[3] - z - d < near and side in (None, 180.0):
            z = r[3] - d - gap
    return round(x, 3), round(z, 3), turn


def fits(home, rooms, kind, at, turn=0.0, clear=(), but=None):
    """Why it can't stand there, or "". but: the number of a thing that's about to be moved."""
    if kind not in CATALOGUE:
        return "There's no such thing"
    if len(home["things"]) >= MOST and but is None:
        return "There's enough in here"
    w, d = _sides(kind, turn)
    x, z = at
    if not any(b[0] - 0.01 <= x - w and x + w <= b[2] + 0.01 and b[1] - 0.01 <= z - d and z + d <= b[3] + 0.01
               for b in map(_box, rooms)):
        return "There isn't the room"
    if kind in FLAT:
        return ""
    if kind not in HUNG:
        for cx, cz, r in clear:
            if abs(cx - x) < w + r and abs(cz - z) < d + r:
                return "That's in the way of the door"
    for i, (k, x2, z2, t2, _) in enumerate(home["things"]):
        if i == but or k in FLAT:
            continue
        if (k in HUNG) != (kind in HUNG) and min(CATALOGUE[k][4], CATALOGUE[kind][4]) < 1.0:  # (it hangs over it)
            continue
        w2, d2 = _sides(k, t2)
        if abs(x2 - x) < w + w2 - 0.005 and abs(z2 - z) < d + d2 - 0.005:
            return f"The {CATALOGUE[k][0].lower()} is there"
    return ""


def put(home, rooms, kind, at, turn=0.0, colour=0, clear=()):
    """It's there from now on, if it fits: whether it did. (Who pays is for others to say.)"""
    if fits(home, rooms, kind, at, turn, clear):
        return False
    home["things"].append([kind, round(float(at[0]), 3), round(float(at[1]), 3), float(turn) % 360, int(colour)])
    return True


def move(home, rooms, i, at, turn, clear=()):
    if fits(home, rooms, home["things"][i][0], at, turn, clear, i):
        return False
    home["things"][i][1:4] = [round(float(at[0]), 3), round(float(at[1]), 3), float(turn) % 360]
    return True


def take(home, i):
    """Away with it: the kind it was."""
    return home["things"].pop(i)[0]


def at(home, spot, far=0.35):
    """The number of the thing at a place, or None; what lies flat only if there's nothing else."""
    best = None
    for i, (k, x, z, t, _) in enumerate(home["things"]):
        w, d = _sides(k, t)
        q = max(abs(spot[0] - x) - w, abs(spot[1] - z) - d, 0.0) + (10.0 if k in FLAT else 0.0)
        if q < far or 10.0 <= q < 10.0 + 1e-6:
            if best is None or q < best[0]:
                best = q, i
    return best[1] if best else None


def blocks(home):
    """[(x0, z0, x1, z1)] of what feet can't go through."""
    out = []
    for k, x, z, t, _ in home["things"]:
        if k in FLAT or k in HUNG:
            continue
        w, d = _sides(k, t)
        out.append((x - w, z - d, x + w, z + d))
    return out


def seats(home):
    """[(what: sit, lie or use; (x, z); the way one faces, degrees; kind)]."""
    out = []
    for k, x, z, t, _ in home["things"]:
        what = CATALOGUE[k][6]
        if what:
            out.append((what, (x, z), t, k))
    return out


def worth(home):
    return sum(price(t[0]) for t in home["things"])


# what's there to begin with: kind, where in its room (shares of it), turn and colour, for the biggest room and the next
_FIRST = (
    (("rug", 0.5, 0.5, 90, 3), ("sofa", 0.5, 0.86, 180, 0), ("low table", 0.5, 0.62, 0, 0), ("fern", 0.05, 0.05, 0, 0),
     ("kitchen", 0.98, 0.5, 270, 1), ("lamp", 0.2, 0.95, 0, 0)),
    (("bed", 0.5, 0.05, 0, 4), ("chest", 0.98, 0.7, 270, 0)),
)


def settle(home, rooms, clear=()):
    """Furnishes an empty one with the little that comes with it. Whether there was anything to do."""
    if home["things"] or home.get("begun"):
        return False
    home["begun"] = 1
    some = sorted(map(_box, rooms), key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    for r, things in zip(some, _FIRST):
        for kind, u, v, turn, colour in things:
            w, d = _sides(kind, turn)
            x = min(max(r[0] + u * (r[2] - r[0]), r[0] + w + 0.05), r[2] - w - 0.05)
            z = min(max(r[1] + v * (r[3] - r[1]), r[1] + d + 0.05), r[3] - d - 0.05)
            x, z, turn = snap(kind, [r], (x, z), turn)
            put(home, rooms, kind, (x, z), turn, colour, clear)
    return True


__all__ = ["BACK", "CATALOGUE", "COLOURS", "FLAT", "FLOORS", "GROUPS", "HUNG", "MOST", "WALLS", "at", "blocks", "fits",
           "move", "new", "price", "put", "seats", "settle", "snap", "take", "worth"]
