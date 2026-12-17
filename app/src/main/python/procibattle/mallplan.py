"""Plans of shopping malls, procibattle.plan plans that kits/walkable.py (and
kits/mall.py) build. Cells are 2 m.

  strip      one storey: a row of shop units, each a sales floor (some with a
             stockroom behind), fronting a covered walkway (an open arcade on
             posts) along the car park, with an anchor store (a supermarket or
             a discount hall) at one end and maybe a smaller one at the other;
             back doors to the service yard
  indoor     two storeys, about 80 x 34 m: a concourse down the middle with a
             centre court (a fountain below, a void with rails above), shops
             either side, a service corridor behind each band of shops,
             anchor stores at both ends (a department store, a supermarket, a
             cinema upstairs), a food court upstairs, escalators, two fire
             stairs and lifts, toilets, a main entrance on the south and a
             loading dock on the north
  abandoned  the indoor mall gone to ruin: most shops vacant or shuttered,
             an anchor gutted (kits/mall.py adds the debris, the dead lights,
             the broken glass and the weeds)
  dead_strip the strip mall gone the same way, its empty units boarded

    p = mallplan.generate("indoor", seed=2)
    print(p.ascii(1))
    p.meta["shops"]           # [[room id, kind, floor], ...]

`decay` (0 to 1) runs any variant down (-1: the variant's own). Standard
library only.
"""

import random

from . import plan as P
from .megaplan import _cut, _Plate

VARIANTS = {
    "strip": dict(kind="strip", decay=0.0),
    "indoor": dict(kind="indoor", decay=0.0),
    "abandoned": dict(kind="indoor", decay=0.8),
    "dead_strip": dict(kind="strip", decay=0.7),
}
KINDS = list(VARIANTS)

# shops: their room kinds (each has a fill in kits/mall.py)
MALL_SHOPS = ["fashion", "shoe_shop", "electronics", "toy_shop", "book_shop", "jeweller", "sports_shop",
              "phone_shop", "cafe", "gift_shop", "salon", "game_arcade"]
STRIP_SHOPS = ["takeaway", "laundromat", "salon", "bargain_shop", "pharmacy", "cafe", "phone_shop", "nail_bar",
               "video_rental", "pet_shop"]
ANCHORS = ["department_store", "supermarket"]
STRIP_ANCHORS = ["supermarket", "discount_hall"]
SHOP_KINDS = set(MALL_SHOPS) | set(STRIP_SHOPS) | {"vacant", "shuttered", "boarded"}
ANCHOR_KINDS = {"department_store", "supermarket", "discount_hall", "cinema_lobby", "dead_anchor"}
PUBLIC = {"concourse", "centre_court", "upper_concourse", "court_gallery", "food_court", "mall_entrance", "arcade"}
STOCK = {"stockroom", "anchor_stock"}

H_STRIP, H_MALL = 4.5, (5.0, 4.5)
ESCALATOR = 4     # cells an escalator takes to climb a storey


# --------------------------------------------------------------------------- shops

def _shop(pl, i0, i1, j0, j1, front, back, kind, rng, door="glass", stock=None, back_door=True):
    """A shop unit from columns i0..i1, rows j0..j1, its front on side `front`
    ("s" or "n") and its back on `back`: a sales floor (and a stockroom at the
    back, `stock` rows deep). Returns the sales room."""
    depth = j1 - j0
    if stock is None:
        stock = 2 if depth >= 5 and rng.random() < 0.55 else 0
    if front == "s":
        sales = pl.room(kind, i0, j0 + stock, i1, j1)
    else:
        sales = pl.room(kind, i0, j0, i1, j1 - stock)
    row = j1 - 1 if front == "s" else j0
    span = sorted(range(i0, i1), key=lambda i: abs(i - (i0 + i1 - 1) / 2))
    count = 2 if door == "open" and i1 - i0 >= 4 else 1
    for i in span[:count]:     # the front doors first: the furniture faces the way in
        pl.door(sales, (i, row), front, door)
    st = None
    if stock:
        st = pl.room("stockroom", i0, j0, i1, j0 + stock) if front == "s" else \
            pl.room("stockroom", i0, j1 - stock, i1, j1)
        pl.join(sales, st, "door")
    if back_door:
        far = st or sales
        brow = j0 if front == "s" else j1 - 1
        pl.door(far, (span[-1], brow), back, "door")
    return sales


def _front_door(kind, rng):
    if kind in ("cafe", "takeaway", "game_arcade", "food_court"):
        return "open"
    return "arch" if rng.random() < 0.35 else "glass"


def _decayed(kind, decay, rng, boarded="shuttered"):
    """A shop's kind once the mall has run down."""
    if decay <= 0:
        return kind
    roll = rng.random()
    if roll < decay * 0.55:
        return boarded
    if roll < decay * 0.95:
        return "vacant"
    return kind


# --------------------------------------------------------------------------- strip malls

def _strip(p, rng, decay):
    """One storey: units across the top rows, the arcade along the front (south)."""
    anchor = rng.choice(STRIP_ANCHORS)
    aw = rng.randint(9, 12)
    n_shops = rng.randint(5, 8)
    widths = [rng.randint(3, 5) for _ in range(n_shops)]
    small = rng.random() < 0.5
    sw = rng.randint(6, 7) if small else 0
    west = rng.random() < 0.5
    order = ([("anchor", aw)] + [("shop", w) for w in widths] + ([("small", sw)] if small else [])) if west else \
        (([("small", sw)] if small else []) + [("shop", w) for w in widths] + [("anchor", aw)])
    cols = sum(w for _, w in order)
    depth = 8                 # a service corridor (row 0) and the units (rows 1-7)
    rows = depth + 2
    pl = _Plate(p, 0)
    p.cols, p.rows = cols, rows
    walk = pl.room("arcade", 0, depth, cols, rows)
    mid = cols // 2
    pl.door(walk, (mid, rows - 1), "s", "open")     # the way in from the car park (the first door out)
    hall = pl.room("service_hall", 0, 0, cols, 1)
    shops, anchors = [], []
    at = 0
    for what, w in order:
        if what == "anchor":
            kind = "dead_anchor" if decay > 0.5 else anchor
            sales = pl.room(kind, at, 4, at + w, depth)
            for i in (at + w // 2 - 1, at + w // 2):
                pl.door(sales, (i, depth - 1), "s", "open" if kind == "dead_anchor" else "glass")
            back = pl.room("anchor_stock", at, 1, at + w, 4)
            pl.join(sales, back, "door", count=2)
            pl.door(back, (at + w // 2, 1), "n", "door")
            anchors.append(sales.id)
            shops.append([sales.id, kind, 0])
        else:
            kind = rng.choice(["pharmacy", "bargain_shop", "pet_shop"]) if what == "small" else \
                rng.choice(STRIP_SHOPS)
            kind = _decayed(kind, decay, rng, "boarded")
            door = "arch" if kind == "boarded" else _front_door(kind, rng)
            sales = _shop(pl, at, at + w, 1, depth, "s", "n", kind, rng, door, stock=2 if what == "small" else None)
            shops.append([sales.id, kind, 0])
        at += w
    for i in (0, cols - 1):     # the service corridor's doors out, at its ends
        pl.door(hall, (i, 0), "w" if i == 0 else "e", "door")
    pl.door(hall, (mid, 0), "n", "door")
    return {"shops": shops, "anchors": anchors, "walkway": walk.id, "anchor_side": "w" if west else "e"}


# --------------------------------------------------------------------------- indoor malls

def _core(pl, s):
    """A fire stair (two columns, rows 1-4), its lobby (row 5) and a lift
    beside it (row 5) with a plant room behind (rows 1-4), at column s."""
    stair = pl.room("stairwell", s, 1, s + 2, 5)
    lobby = pl.room("fire_lobby", s, 5, s + 2, 6)
    lift = pl.room("lift", s + 2, 5, s + 3, 6)
    plant = pl.room("utility", s + 2, 1, s + 3, 5)
    return stair, lobby, lift, plant


def _band(pl, i0, i1, j0, j1, front, back, f, rng, decay, pool, out, skip=()):
    """Shops along a band from i0 to i1 (but not over `skip` spans), each
    through the band's depth."""
    spans, at = [], i0
    for a, b in sorted(skip):
        if a > at:
            spans.append((at, a))
        at = max(at, b)
    if at < i1:
        spans.append((at, i1))
    for a0, a1 in spans:
        if a1 - a0 < 2:
            out.append(("utility", pl.room("utility", a0, j0, a1, j1)))
            continue
        for b0, b1 in _cut(a1 - a0, (3, 5) if a1 - a0 >= 3 else (2, 2), rng):
            kind = _decayed(rng.choice(pool), decay, rng)
            door = "arch" if kind == "shuttered" else "open" if kind == "vacant" and rng.random() < 0.5 else \
                _front_door(kind, rng)
            r = _shop(pl, a0 + b0, a0 + b1, j0, j1, front, back, kind, rng, door)
            out.append((kind, r))


def _indoor(p, rng, decay, tag):
    aw = rng.randint(8, 10)
    inner = 2 * rng.randint(11, 14)
    cols = 2 * aw + inner
    rows = 17
    cx = cols // 2
    p.cols, p.rows = cols, rows
    left, right = aw, cols - aw         # the concourse runs between the anchors
    cores = (left, right - 3)
    court = (cx - 4, cx + 4)
    west_anchor, east_anchor = rng.sample(ANCHORS, 2) if rng.random() < 0.5 else ("department_store",
                                                                                    "department_store")
    cinema_side = rng.choice("we")
    food = (cx - 4, cx + 4)
    meta = {"shops": [], "anchors": [], "court": [court[0], 6, court[1], 11], "cores": list(cores),
            "food_court": None, "escalators": [], "void": [court[0] + 1, 7, court[1] - 1, 10]}
    dead = rng.choice("we") if decay > 0.5 else None
    for f in range(2):
        pl = _Plate(p, f)
        frng = random.Random(f"mall-{tag}-{f}")   # each storey on its own
        # the concourse: west and east halves and the centre court between
        if f == 0:
            cw = pl.room("concourse", left, 6, court[0], 11)
            cc = pl.room("centre_court", court[0], 6, court[1], 11)
            ce = pl.room("concourse", court[1], 6, right, 11)
        else:
            cw = pl.room("upper_concourse", left, 6, court[0], 11)
            cc = pl.room("court_gallery", court[0], 6, court[1], 11)
            ce = pl.room("upper_concourse", court[1], 6, right, 11)
            p.voids[f] |= {(i, j) for i in range(court[0] + 1, court[1] - 1) for j in range(7, 10)}
        for a, b in ((cw, cc), (cc, ce)):
            for c, s in pl.edges(a, b):
                pl.door(a, c, s, "open")
        # the service corridors behind the shops (the south one split by the entrance downstairs)
        north = pl.room("service_hall", left, 0, right, 1)
        if f == 0:
            south = [pl.room("service_hall", left, 16, cx - 2, 17), pl.room("service_hall", cx + 2, 16, right, 17)]
        else:
            south = [pl.room("service_hall", left, 16, right, 17)]
        # the cores (fire stairs, lifts) at each end of the north band, toilets beside the west one
        for s in cores:
            stair, lobby, lift, plant = _core(pl, s)
            pl.door(lobby, (s, 5), "s", "door")
            pl.door(lobby, (s + 1, 5), "s", "door")
            for i in (s, s + 1):        # the stair opens on its lobby
                pl.door(lobby, (i, 5), "n", "open")
            pl.door(cw if s == cores[0] else ce, (s + 2, 6), "n", "lift")
            pl.door(plant, (s + 2, 1), "n", "door")
        toilets = pl.room("mall_toilets", cores[0] + 3, 1, cores[0] + 5, 6)
        pl.door(toilets, (cores[0] + 3, 5), "s", "door")
        pl.door(toilets, (cores[0] + 4, 1), "n", "door")
        out = []
        skip_n = [(cores[0], cores[0] + 5), (cores[1], cores[1] + 3)]
        if f == 1:   # the food court upstairs, over the middle of the north band
            fc = pl.room("food_court", food[0], 1, food[1], 6)
            for c, s in pl.edges(fc, cc):
                pl.door(fc, c, s, "open")
            pl.door(fc, (food[0] + 1, 1), "n", "door")
            skip_n.append(food)
            meta["food_court"] = fc.id
        _band(pl, left, right, 1, 6, "s", "n", f, frng, decay, MALL_SHOPS, out, skip_n)
        if f == 0:   # the main entrance in the middle of the south band
            hall = pl.room("mall_entrance", cx - 2, 11, cx + 2, 17)
            for i in (cx - 1, cx):
                pl.door(hall, (i, 16), "s", "glass")
            for c, s in pl.edges(hall, cc):
                pl.door(hall, c, s, "open")
            office = pl.room("security_office", cx + 2, 11, cx + 4, 16)
            pl.door(office, (cx + 2, 11), "n", "door")
            pl.door(office, (cx + 3, 15), "s", "door")
            _band(pl, left, right, 11, 16, "n", "s", f, frng, decay, MALL_SHOPS, out, [(cx - 2, cx + 4)])
        else:
            _band(pl, left, right, 11, 16, "n", "s", f, frng, decay, MALL_SHOPS, out)
        meta["shops"] += [[r.id, kind, f] for kind, r in out if kind != "utility"]
        # the service corridors' doors out (a fire exit at each end downstairs) and into the anchors
        if f == 0:
            pl.door(north, (cx, 0), "n", "door")
            for half in south:
                i = half.rect[0] + 1 if half.rect[0] == left else half.rect[2] - 2
                pl.door(half, (i, 16), "s", "door")
        # the anchors
        for side, kind in (("w", west_anchor), ("e", east_anchor)):
            i0, i1 = (0, aw) if side == "w" else (right, cols)
            edge = i1 - 1 if side == "w" else i0     # the anchor's column on the concourse
            if f == 1 and side == cinema_side:
                lobby = pl.room("cinema_lobby", i0, 5, i1, 12)
                screens = [pl.room("screen_room", i0, 0, i1, 5), pl.room("screen_room", i0, 12, i1, 17)]
                for sc in screens:
                    pl.join(lobby, sc, "door", count=2)
                for j in (7, 8, 9):
                    pl.door(lobby, (edge, j), "e" if side == "w" else "w", "open")
                meta["anchors"].append([lobby.id, "cinema_lobby", f])
                continue
            k = "dead_anchor" if dead == side else kind if f == 0 else "department_store"
            stock = pl.room("anchor_stock", i0, 0, i1, 3)
            sales = pl.room(k, i0, 3, i1, rows)
            pl.join(sales, stock, "door", count=2)
            toward = "e" if side == "w" else "w"
            for j in (7, 8, 9):
                pl.door(sales, (edge, j), toward, "open")
            pl.door(stock, (edge, 0), toward, "door")   # into the north service corridor
            meta["anchors"].append([sales.id, k, f])
            if f == 0:
                pl.door(stock, ((i0 + i1) // 2, 0), "n", "door")          # the dock doors
                for i in ((i0 + i1) // 2 - 1, (i0 + i1) // 2):
                    pl.door(sales, (i, rows - 1), "s", "glass")          # its own way in from the car park
                pl.door(sales, (edge, 16), toward, "door")
                outer = "w" if side == "w" else "e"
                pl.door(sales, (i0 if side == "w" else i1 - 1, 10), outer, "glass")
    # stairs and lifts: two fire stairs (switchbacks) and escalators either side of the court
    for s in cores:
        cells = [(i, j) for j in range(1, 5) for i in range(s, s + 2)]
        p.links.append(P.Link("switchback", 0, cells, cells, [(s, 5)], [(s + 1, 5)], "s", "s"))
        p.voids[1].add((s + 2, 5))
    for start, travel in (((left + 2, 8), "e"), ((right - 3, 8), "w")):   # four cells long: about 30 degrees
        p.links.append(P.straight_link(0, start, travel, ESCALATOR))
        meta["escalators"].append([list(start), travel])
    return meta


# --------------------------------------------------------------------------- windows

NO_WINDOWS = {"stairwell", "fire_lobby", "lift", "utility", "service_hall", "stockroom", "anchor_stock",
              "mall_toilets", "screen_room", "security_office", "arcade"}


def _windows(p):
    rng = random.Random(f"{p.name}-windows")
    doors = {(d["floor"], tuple(d["cell"]), d["side"]) for d in p.doors}
    out = []
    for f in range(len(p.floors)):
        for c, s in p.outer_edges():
            r = p.room_at(f, c)
            if (f, c, s) in doors or r is None or r.kind in NO_WINDOWS or s == "n":
                continue
            chance = 0.7 if r.kind in ANCHOR_KINDS and s == "s" else 0.25 if r.kind in ANCHOR_KINDS else \
                0.8 if r.kind in ("food_court", "cinema_lobby") else 0.35
            if rng.random() < chance:
                out.append((f, c, s))
    return out


def generate(variant="indoor", seed=0, decay=-1.0):
    """A plan of a mall (see the module docstring), the same for the same seed."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown mall {variant!r}: use one of {KINDS}")
    prog = VARIANTS[variant]
    decay = prog["decay"] if decay is None or decay < 0 else min(1.0, float(decay))
    rng = random.Random(f"mall-{variant}-{seed}")
    if prog["kind"] == "strip":
        p = P.Plan(1, 1, [H_STRIP], f"mall_{variant}", base=0)
        meta = _strip(p, rng, decay)
    else:
        p = P.Plan(1, 1, list(H_MALL), f"mall_{variant}", base=0)
        meta = _indoor(p, rng, decay, f"{variant}-{seed}")
    first = [d for d in p.doors if d["rooms"][1] is None and p.rooms[d["rooms"][0]].kind in PUBLIC]
    p.doors = first + [d for d in p.doors if d not in first]   # the main way in first
    p.windows = _windows(p)
    p.meta = dict(meta, variant=variant, kind=prog["kind"], decay=round(decay, 3), seed=seed)
    return p
