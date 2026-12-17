"""Ship designs: a hull of a ship class with parts in its slots (standard
designs), or a hull of voxels with parts stamped on it and voxels placed one
at a time (voxel designs). Both give game stats and a model, and both are
plain JSON, so a game can save them, sell upgrades and refit ships.

    from procibattle import shipyard as sy
    d = sy.stock("frigate", style="plated")            # the class's own loadout, Mk I
    sy.slots(d)                                        # [{"id": "engine1", "type": "engine", "size": "M"}, ...]
    picks = sy.choices(d, "engine1", era="space")       # parts that fit that slot
    d2 = sy.fit(d, "engine1", "afterburner_m2")         # a new design; d is unchanged
    sy.validate(d2)                                    # [] when it flies: slots, power, engines
    sy.stats(d2)["speed"], sy.compare(d, d2)            # numbers, and what changed
    m = sy.build(d2)                                   # a Model ("alien" atlas), parts at their slots
    credits = sy.refit_cost(d, d2)                     # what the refit costs (old parts sell back)

    v = sy.VoxelShip.stock("fighter", style="sleek")   # a voxel hull with stamped parts
    v.place((20, 12, 30), "armour"); v.erase((20, 12, 31))
    v.add_part("thruster_s1", (20, 10, 3), "aft")
    v.count(), v.cap                                   # voxels used, and the class's cap
    d3 = v.design()                                    # JSON; VoxelShip.load(d3) reads it back
    sy.stats(d3), sy.build(d3)                         # the same as for standard designs

Ship classes are procibattle.fleet's (SHIPS), in its styles (STYLES), sizes S
(fighter, scout, gunship, shuttle, courier), M (freighter, miner, frigate,
battleboat) and L (cruiser, carrier, colony, superfreighter). A standard hull has set slots (SLOTS): weapon
(fixed guns firing ahead), turret, engine, reactor, shield, armour, utility,
cargo and wings, each of the class's size; a slot takes a part of its type
and of its size or smaller. A voxel hull has no slots: any part can be stamped
anywhere on it, and what limits a design is its class's voxel cap
(VOXEL_CAPS: hull and stamps together).

Parts (PARTS, built from FAMILIES) come in sizes S, M and L and tiers Mk I to
Mk III: a bigger part does more and weighs more; a higher tier does more for
much more money (Mk III needs the "space" era). Reactors make power and
everything else draws it: a design flies when its power use is within its
supply, and it has an engine (validate).

Stats (stats) follow procibattle.fleet's: a class's stock design (stock) has
the class's fleet.BASE_STATS, and others scale from it: more armour, more
hull; more thrust for the mass, more speed and turn; and so on. Weapons give
damage a second (dps); stats["threat"] is fleet's measure.

Voxels (VOXEL_KINDS): hull, panel, armour, trim, glass, light, thruster,
reactor, cargo, weapon and emitter. Each weighs something and gives hull
points; thruster voxels with open space behind them push, reactor voxels make
power and cargo voxels hold cargo. A voxel design needs some glass (a
cockpit), and all of it in one piece.
"""

import base64
import copy
import math
import zlib

import numpy as np

from . import fleet
from .mesh import Mesh, box, cylinder, sphere, uv_density
from .noise import rng_for

LAYOUT = fleet.LAYOUT
TAU = 2 * math.pi
VERSION = 1

# --------------------------------------------------------------------------- sizes, slots

SIZES = ("S", "M", "L")
RANK = {"S": 0, "M": 1, "L": 2}
CLASS_SIZE = {"fighter": "S", "scout": "S", "gunship": "S", "shuttle": "S", "freighter": "M", "miner": "M",
              "frigate": "M", "cruiser": "L", "carrier": "L", "colony": "L", "courier": "S", "battleboat": "M",
              "superfreighter": "L"}
SLOT_TYPES = ("weapon", "turret", "engine", "reactor", "shield", "armour", "utility", "cargo", "wings")
ERAS = ("scifi", "space")

# how many of each slot a class has (weapon, turret and engine slots are fleet.SHIPS' guns, turrets, engines)
_EXTRA_SLOTS = {  # reactor, shield, armour, utility, cargo
    "fighter": (1, 1, 2, 1, 0), "scout": (1, 1, 1, 2, 0), "gunship": (2, 1, 2, 1, 0), "shuttle": (1, 1, 2, 1, 1),
    "freighter": (2, 2, 3, 1, 4), "miner": (2, 2, 3, 2, 2), "frigate": (2, 2, 3, 2, 1),
    "courier": (1, 1, 1, 1, 3), "battleboat": (2, 3, 3, 1, 2), "superfreighter": (3, 4, 4, 3, 6),
    "cruiser": (3, 3, 4, 3, 2), "carrier": (3, 3, 4, 3, 2), "colony": (3, 3, 4, 2, 4),
}


def _slot_table():
    out = {}
    for cls, c in fleet.SHIPS.items():
        size = CLASS_SIZE[cls]
        reactor, shield, armour, utility, cargo = _EXTRA_SLOTS[cls]
        counts = {"weapon": c["guns"], "turret": c["turrets"], "engine": c["engines"], "reactor": reactor,
                  "shield": shield, "armour": armour, "utility": utility, "cargo": cargo,
                  "wings": 1 if c["wings"] > 0 else 0}
        out[cls] = [{"id": f"{t}{k + 1}", "type": t, "size": size} for t in SLOT_TYPES for k in range(counts[t])]
    return out


SLOTS = _slot_table()
CLASSES = list(SLOTS)

# --------------------------------------------------------------------------- parts
#
# A family's numbers are for an S part of Mk I; SIZE_SCALE and TIER_SCALE scale
# them. stats: thrust, hull (armour points), shield, regen (shield a second),
# power (reactors: what they make), damage (a shot), rate (shots a second),
# range (m), cargo (t), sensor (m), repair (hull a second), tractor (t),
# mining (t a minute), hangar (craft), cloak, turn (wings: + turn), speed,
# drones (carried) and drone_control (flown at once).

FAMILIES = {
    "blaster": dict(slot="weapon", name="Blaster", mass=2, power=2, cost=75, era="scifi",
                    stats=dict(damage=4, rate=2.0, range=900), damage_type="style",
                    doc="the race's own energy gun (laser, plasma, acid...)"),
    "railgun": dict(slot="weapon", name="Railgun", mass=4, power=4, cost=112, era="scifi",
                    stats=dict(damage=14, rate=0.7, range=1600), damage_type="pierce", doc="slow, long-ranged slugs"),
    "missiles": dict(slot="weapon", name="Missile rack", mass=3, power=1, cost=125, era="scifi",
                     stats=dict(damage=20, rate=0.5, range=2200), damage_type="explosive",
                     doc="guided missiles: hard-hitting, slow to reload"),
    "turret": dict(slot="turret", name="Turret", mass=4, power=3, cost=150, era="scifi",
                   stats=dict(damage=5, rate=2.0, range=1000), damage_type="style", doc="a twin gun that turns"),
    "flak": dict(slot="turret", name="Flak turret", mass=3, power=2, cost=112, era="scifi",
                 stats=dict(damage=2, rate=4.0, range=600, point_defence=1), damage_type="explosive",
                 doc="short-ranged bursts that stop missiles and fighters"),
    "lance": dict(slot="turret", name="Lance", sizes=("M", "L"), mass=8, power=9, cost=375, era="space",
                  stats=dict(damage=30, rate=0.5, range=2500), damage_type="energy", doc="a heavy beam"),
    "thruster": dict(slot="engine", name="Thruster", mass=5, power=2, cost=100, era="scifi",
                     stats=dict(thrust=100), doc="a steady main drive"),
    "afterburner": dict(slot="engine", name="Afterburner", mass=6, power=5, cost=175, era="scifi",
                        stats=dict(thrust=150), doc="more push for much more power"),
    "ion_drive": dict(slot="engine", name="Ion drive", mass=3, power=1, cost=125, era="scifi",
                      stats=dict(thrust=70, range=1.5), doc="light and frugal, gentle push"),
    "fusion": dict(slot="reactor", name="Fusion reactor", mass=8, power=0, cost=150, era="scifi",
                   stats=dict(power=24), doc="the power everything else draws"),
    "antimatter": dict(slot="reactor", name="Antimatter core", mass=5, power=0, cost=400, era="space",
                       stats=dict(power=40), doc="more power, less weight, a fortune"),
    "deflector": dict(slot="shield", name="Deflector", mass=3, power=4, cost=125, era="scifi",
                      stats=dict(shield=40), doc="a shield that soaks up hits"),
    "regen_shield": dict(slot="shield", name="Regenerating shield", mass=3, power=5, cost=175, era="scifi",
                         stats=dict(shield=25, regen=2.0), doc="a weaker shield that comes back by itself"),
    "plating": dict(slot="armour", name="Plating", mass=10, power=0, cost=62, era="scifi",
                    stats=dict(hull=30), doc="heavy armour plates"),
    "ablative": dict(slot="armour", name="Ablative armour", mass=5, power=0, cost=80, era="scifi",
                     stats=dict(hull=20), doc="lighter plates that burn away"),
    "sensor": dict(slot="utility", name="Sensor array", mass=1, power=1, cost=75, era="scifi",
                   stats=dict(sensor=1000), doc="sees further"),
    "repair_bay": dict(slot="utility", name="Repair bay", mass=4, power=3, cost=200, era="scifi",
                       stats=dict(repair=0.5), doc="mends the hull in flight"),
    "tractor": dict(slot="utility", name="Tractor beam", mass=3, power=2, cost=125, era="scifi",
                    stats=dict(tractor=20), doc="pulls in salvage and cargo"),
    "cloak": dict(slot="utility", name="Cloak", mass=3, power=8, cost=625, era="space", stats=dict(cloak=1),
                  doc="hides the ship while it doesn't fire"),
    "drill": dict(slot="utility", name="Mining drill", mass=5, power=3, cost=175, era="scifi",
                  stats=dict(mining=2), doc="cuts ore from asteroids"),
    "hangar": dict(slot="utility", name="Hangar", sizes=("M", "L"), mass=20, power=3, cost=750, era="scifi",
                   stats=dict(hangar=1), doc="launches fighters; small ships land and dock in it"),
    "drone_bay": dict(slot="utility", name="Drone bay", sizes=("L",), mass=30, power=4, cost=900, era="scifi",
                      stats=dict(drones=8, drone_control=4),
                      doc="carries combat drones and flies some of them at once"),
    "cargo_pod": dict(slot="cargo", name="Cargo pod", mass=2, power=0, cost=37, era="scifi",
                      stats=dict(cargo=10), doc="holds cargo"),
    "wings": dict(slot="wings", name="Wings", mass=2, power=0, cost=50, era="scifi", stats=dict(turn=0.15),
                  doc="turn harder in a fight"),
}
FAMILY_NAMES = list(FAMILIES)
# per size: (effect, mass, cost); per tier: (effect, mass, power, cost)
SIZE_SCALE = {"S": (1.0, 1.0, 1.0), "M": (4.0, 4.0, 3.5), "L": (12.0, 12.0, 10.0)}
TIER_SCALE = {1: (1.0, 1.0, 1.0, 1.0), 2: (1.35, 0.95, 1.15, 2.2), 3: (1.8, 0.9, 1.3, 4.5)}
_FLAT = {"rate", "range", "turn", "cloak", "point_defence"}  # not scaled by size (turn and range by tier only)
_PER_SIZE_ONLY = {"hangar"}
TIER_NAMES = {1: "Mk I", 2: "Mk II", 3: "Mk III"}


def part_id(family, size="S", tier=1):
    return f"{family}_{size.lower()}{tier}"


def _make_part(family, size, tier):
    f = FAMILIES[family]
    se, sm, sc = SIZE_SCALE[size]
    te, tm, tp, tc = TIER_SCALE[tier]
    stats = {}
    for k, v in f["stats"].items():
        if k in ("rate", "cloak", "point_defence", "drones", "drone_control"):
            stats[k] = v
        elif k in ("range", "turn"):
            stats[k] = round(v * (1.0 + 0.15 * (tier - 1)), 3)
        elif k in _PER_SIZE_ONLY:
            stats[k] = int(v * (1 + RANK[size]) * (1 + (tier - 1) // 2))
        else:
            stats[k] = round(v * se * te, 2)
    return {"id": part_id(family, size, tier), "family": family, "slot": f["slot"], "size": size, "tier": tier,
            "name": f"{f['name']} {TIER_NAMES[tier]} ({size})", "mass": round(f["mass"] * sm * tm, 2),
            "power": round(f["power"] * se * tp, 2), "cost": int(round(f["cost"] * sc * tc, -1)),
            "era": "space" if tier == 3 else f["era"], "stats": stats,
            "damage_type": f.get("damage_type"), "doc": f["doc"]}


PARTS = {}
for _fam, _f in FAMILIES.items():
    for _size in _f.get("sizes", SIZES):
        for _tier in (1, 2, 3):
            _p = _make_part(_fam, _size, _tier)
            PARTS[_p["id"]] = _p


def part(pid):
    """A part's record (see the module doc); KeyError for an unknown id."""
    if pid not in PARTS:
        raise KeyError(f"unknown part {pid!r}")
    return PARTS[pid]


def upgrade(pid):
    """The next tier of a part (same family and size), or None at Mk III."""
    p = part(pid)
    nxt = part_id(p["family"], p["size"], p["tier"] + 1)
    return nxt if nxt in PARTS else None


def era_allows(era, needed):
    return ERAS.index(era) >= ERAS.index(needed)


def damage_type(p, style):
    t = p["damage_type"]
    if t == "style":
        return fleet.DAMAGE[fleet.STYLES[style]["weapon"]]
    return t


# --------------------------------------------------------------------------- designs

STOCK_UTILITY = {"sensor": "sensor", "drill": "drill", "hangar": "hangar", "drones": "drone_bay"}


def new(cls="fighter", style="plated", trim="armour_red", glow=None, seed=0, name=None):
    """An empty standard design: a hull with nothing in its slots."""
    if cls not in SLOTS:
        raise ValueError(f"unknown ship class {cls!r}: use one of {CLASSES}")
    fleet._st(style)
    return {"version": VERSION, "mode": "standard", "class": cls, "style": style, "trim": trim, "glow": glow,
            "seed": int(seed), "name": name or f"{cls.title()}", "parts": {}}


def stock(cls="fighter", style="plated", trim="armour_red", glow=None, seed=0, tier=1, name=None):
    """The class's own loadout (what procibattle.fleet's ships carry), all parts of tier `tier`."""
    d = new(cls, style, trim, glow, seed, name)
    size = CLASS_SIZE[cls]
    extras = fleet.SHIPS[cls]["extras"]
    utility = [STOCK_UTILITY[e] for e in extras if e in STOCK_UTILITY]
    base = {"weapon": "blaster", "turret": "turret", "engine": "thruster", "reactor": "fusion", "shield": "deflector",
            "armour": "plating", "cargo": "cargo_pod", "wings": "wings"}
    if style == "grown":  # grown hulls carry no shields of their own: they mend instead
        base["shield"] = "regen_shield"
    for s in SLOTS[cls]:
        if s["type"] == "utility":
            fam = utility.pop(0) if utility else "sensor"
        else:
            fam = base[s["type"]]
        sz = size if size in FAMILIES[fam].get("sizes", SIZES) else FAMILIES[fam].get("sizes", SIZES)[0]
        if RANK[sz] > RANK[size]:
            fam, sz = "sensor", size
        d["parts"][s["id"]] = part_id(fam, sz, tier)
    return d


def slots(design):
    """The slots of a standard design's hull, each with the part in it (or None)."""
    return [dict(s, part=design["parts"].get(s["id"])) for s in SLOTS[design["class"]]]


def _slot(design, sid):
    for s in SLOTS[design["class"]]:
        if s["id"] == sid:
            return s
    raise KeyError(f"{design['class']} has no slot {sid!r}")


def fits(slot, pid):
    p = part(pid)
    return p["slot"] == slot["type"] and RANK[p["size"]] <= RANK[slot["size"]]


def choices(design, sid, era="space", unlocked=None, max_tier=3):
    """The parts that fit a slot (its type, its size or smaller), that the era
    allows and, if given, that are unlocked: biggest and best first."""
    s = _slot(design, sid)
    out = [p for p in PARTS.values() if fits(s, p["id"]) and era_allows(era, p["era"]) and p["tier"] <= max_tier
           and (unlocked is None or p["id"] in unlocked)]
    return sorted(out, key=lambda p: (-RANK[p["size"]], -p["tier"], p["family"]))


def fit(design, sid, pid):
    """A copy of the design with part pid in slot sid (None empties it)."""
    d = copy.deepcopy(design)
    s = _slot(d, sid)
    if pid is None:
        d["parts"].pop(sid, None)
        return d
    if not fits(s, pid):
        raise ValueError(f"{pid} doesn't fit {sid} ({s['type']}, {s['size']})")
    d["parts"][sid] = pid
    return d


def installed(design):
    """[(where, part record)]: the slot id (standard) or the stamp's index (voxel)."""
    if design.get("mode") == "voxel":
        return [(k, part(p["part"])) for k, p in enumerate(design["parts"])]
    return [(sid, part(pid)) for sid, pid in design["parts"].items() if pid]


def validate(design, era=None, unlocked=None, credits=None, base=None):
    """What stops a design from flying (an empty list if nothing does): parts
    that don't fit, too little power, no engine; with era/unlocked, parts the
    game doesn't allow; with credits and base (the design it refits), a refit
    it can't afford. Voxel designs also: over the cap, no cockpit (glass), in
    more than one piece, stamps off the grid. Each problem is {"where", "problem"}."""
    out = []
    if design.get("mode") == "voxel":
        out += VoxelShip.load(design).problems()
    else:
        for sid, pid in design["parts"].items():
            if pid is None:
                continue
            try:
                s = _slot(design, sid)
            except KeyError:
                out.append({"where": sid, "problem": "no such slot"})
                continue
            if pid not in PARTS:
                out.append({"where": sid, "problem": f"unknown part {pid}"})
            elif not fits(s, pid):
                out.append({"where": sid, "problem": f"{part(pid)['name']} doesn't fit a {s['size']} {s['type']} slot"})
    if out:
        return out
    for where, p in installed(design):
        if era and not era_allows(era, p["era"]):
            out.append({"where": where, "problem": f"{p['name']} needs the {p['era']} era"})
        if unlocked is not None and p["id"] not in unlocked:
            out.append({"where": where, "problem": f"{p['name']} isn't unlocked"})
    raw = _raw(design)
    if raw["use"] > raw["supply"] + 1e-6:
        out.append({"where": "power", "problem": f"needs {raw['use']:.0f} power, reactors make {raw['supply']:.0f}"})
    if raw["thrust"] <= 0:
        out.append({"where": "engine", "problem": "no engine"})
    if credits is not None and base is not None and refit_cost(base, design) > credits:
        out.append({"where": "credits", "problem": f"the refit costs {refit_cost(base, design)}, you have {credits}"})
    return out


# --------------------------------------------------------------------------- stats

HULL_MASS = {"fighter": 20, "scout": 15, "gunship": 60, "shuttle": 40, "freighter": 400, "miner": 450,
             "frigate": 600, "cruiser": 2000, "carrier": 3000, "colony": 2500, "courier": 50, "battleboat": 260,
             "superfreighter": 2800}


def _raw_parts(parts, style):
    r = dict(mass=0.0, thrust=0.0, armour=0.0, shield=0.0, regen=0.0, supply=0.0, use=0.0, cargo=0.0,
             turn=0.0, sensor=0.0, repair=0.0, tractor=0.0, mining=0.0, hangar=0, cloak=0, point_defence=0,
             drones=0, drone_control=0, weapons=[])
    for where, p in parts:
        st = p["stats"]
        r["mass"] += p["mass"]
        r["use"] += p["power"]
        r["supply"] += st.get("power", 0.0)
        r["thrust"] += st.get("thrust", 0.0)
        r["armour"] += st.get("hull", 0.0)
        r["shield"] += st.get("shield", 0.0)
        r["regen"] += st.get("regen", 0.0)
        r["cargo"] += st.get("cargo", 0.0)
        r["turn"] += st.get("turn", 0.0)
        r["sensor"] = max(r["sensor"], st.get("sensor", 0.0))
        for k in ("repair", "tractor", "mining"):
            r[k] += st.get(k, 0.0)
        r["hangar"] += st.get("hangar", 0)
        r["cloak"] = max(r["cloak"], st.get("cloak", 0))
        r["point_defence"] += st.get("point_defence", 0)
        r["drones"] += st.get("drones", 0)
        r["drone_control"] = max(r["drone_control"], st.get("drone_control", 0))
        if "damage" in st:
            kind = "turret" if p["slot"] == "turret" else "fixed"
            r["weapons"].append({"where": where, "part": p["id"], "kind": kind,
                                 "damage": st["damage"], "rate": st["rate"], "range": st["range"],
                                 "dps": round(st["damage"] * st["rate"], 2), "damage_type": damage_type(p, style)})
    return r


def _raw(design):
    """The design's totals before calibration: mass, thrust, armour points, power..."""
    r = _raw_parts(installed(design), design["style"])
    cls = design["class"]
    if design.get("mode") == "voxel":
        v = VoxelShip.load(design)
        vr = v.raw()
        for k in ("mass", "armour", "thrust", "supply", "use", "cargo"):
            r[k] += vr[k]
        r["glass"] = vr["glass"]
    else:
        r["mass"] += HULL_MASS[cls]
        r["armour"] += _hull_points(cls)
    return r


_STOCK = {}


def _hull_points(cls):
    """A standard hull's own armour points: 1.5 times its stock plating (so stock plating is 40% of the hull)."""
    key = ("pts", cls)
    if key not in _STOCK:
        d = stock(cls)
        _STOCK[key] = 1.5 * sum(p["stats"].get("hull", 0.0) for _, p in installed(d))
    return _STOCK[key]


def _stock_raw(cls, style, mode):
    key = (cls, style, mode)
    if key not in _STOCK:
        d = stock(cls, style) if mode == "standard" else VoxelShip.stock(cls, style).design()
        _STOCK[key] = _raw(d)
    return _STOCK[key]


def stats(design):
    """Game numbers: hull, shield, regen (shield a second), speed (m/s), turn
    (deg/s), cargo (t), crew, mass (t), thrust, power (supply, use, spare), dps,
    weapons [{where, part, kind, damage, rate, range, dps, damage_type}],
    sensor (m), repair, tractor, mining, hangar, cloak, point_defence, drones
    (carried) and drone_control (flown at once), cost and threat. The class's stock design has its fleet.BASE_STATS."""
    cls, style = design["class"], design["style"]
    hull0, shield0, speed0, turn0, cargo0, crew, _ = fleet.BASE_STATS[cls]
    mods = fleet.STYLES[style]["mods"]
    r = _raw(design)
    s0 = _stock_raw(cls, style, design.get("mode", "standard"))
    accel = (r["thrust"] / max(r["mass"], 1e-6)) / max(s0["thrust"] / max(s0["mass"], 1e-6), 1e-9)
    accel = max(accel, 0.0)
    shield_share = r["shield"] / s0["shield"] if s0["shield"] else 0.0
    if s0["cargo"]:
        cargo = cargo0 * (0.3 + 0.7 * r["cargo"] / s0["cargo"])
    else:
        cargo = cargo0 + r["cargo"]
    out = {
        "hull": int(hull0 * r["armour"] / s0["armour"] * mods.get("hull", 1.0)),
        "shield": int(shield0 * shield_share * mods.get("shield", 1.0)),
        "regen": round(r["regen"] + mods.get("regen", 0.0) * hull0 * 0.01, 1),
        "speed": round(speed0 * min(accel, 2.5) ** 0.5 * mods.get("speed", 1.0)),
        "turn": round(turn0 * min(accel, 2.5) ** 0.5 * (1.0 + r["turn"] - s0["turn"]) * mods.get("turn", 1.0)),
        "cargo": int(cargo * mods.get("cargo", 1.0)), "crew": crew, "mass": round(r["mass"], 1),
        "thrust": round(r["thrust"], 1),
        "power": {"supply": round(r["supply"], 1), "use": round(r["use"], 1),
                  "spare": round(r["supply"] - r["use"], 1)},
        "weapons": r["weapons"], "dps": round(sum(w["dps"] for w in r["weapons"]), 1),
        "sensor": int(r["sensor"]), "repair": round(r["repair"], 2), "tractor": round(r["tractor"], 1),
        "mining": round(r["mining"], 1), "hangar": r["hangar"], "cloak": bool(r["cloak"]),
        "point_defence": r["point_defence"], "drones": int(r["drones"]), "drone_control": int(r["drone_control"]),
        "cost": price(design),
    }
    if design.get("mode") == "voxel":
        out["voxels"] = VoxelShip.load(design).count()
        out["cap"] = VOXEL_CAPS[cls]
    out["threat"] = round((out["hull"] + out["shield"]) / 100.0 * (1 + out["dps"] / 50.0), 1)
    return out


NUMBERS = ("hull", "shield", "regen", "speed", "turn", "cargo", "mass", "thrust", "dps", "sensor", "cost", "threat")


def compare(a, b):
    """{stat: (a's, b's, b - a)} for the numbers that differ, and power spare."""
    sa, sb = stats(a), stats(b)
    out = {}
    for k in NUMBERS:
        if sa[k] != sb[k]:
            out[k] = (sa[k], sb[k], round(sb[k] - sa[k], 2))
    if sa["power"]["spare"] != sb["power"]["spare"]:
        a, b = sa["power"]["spare"], sb["power"]["spare"]
        out["power"] = (a, b, round(b - a, 2))
    return out


# --------------------------------------------------------------------------- money

HULL_COST = {}  # filled below: what's left of fleet's price for the class after its stock parts (at least 30%)
RESALE = 0.6


def price(design):
    """What the ship costs new: its hull and every part (voxel hulls also pay per voxel past the stock hull)."""
    total = HULL_COST[design["class"]] + sum(p["cost"] for _, p in installed(design))
    if design.get("mode") == "voxel":
        total += VoxelShip.load(design).voxel_cost()
    return int(total)


def refit_cost(old, new_, resale=RESALE):
    """What turning `old` into `new_` costs: new parts at full price, removed parts
    sold back at `resale`; a new hull class pays the difference in hulls. Can be negative."""
    def bag(d):
        out = {}
        for _, p in installed(d):
            out[p["id"]] = out.get(p["id"], 0) + 1
        return out
    a, b = bag(old), bag(new_)
    cost = 0.0
    for pid in set(a) | set(b):
        n = b.get(pid, 0) - a.get(pid, 0)
        cost += n * PARTS[pid]["cost"] if n > 0 else n * PARTS[pid]["cost"] * resale
    if old["class"] != new_["class"]:
        cost += HULL_COST[new_["class"]] - HULL_COST[old["class"]] * resale
    if new_.get("mode") == "voxel" or old.get("mode") == "voxel":
        va = VoxelShip.load(old).voxel_cost() if old.get("mode") == "voxel" else 0
        vb = VoxelShip.load(new_).voxel_cost() if new_.get("mode") == "voxel" else 0
        cost += vb - va * (resale if vb < va else 1.0)
    return int(round(cost))


# --------------------------------------------------------------------------- geometry

def geometry(cls, style, seed=0):
    """The hull's measurements: L (length), r (radius / L), R (radius), sx, sy
    (the style's stretch), the profile and wing size."""
    c = fleet.SHIPS[cls]
    rng = rng_for("shipyard-hull", cls, style, seed)
    L = c["L"] * float(rng.uniform(0.9, 1.15))
    r = c["r"] * float(rng.uniform(0.9, 1.1))
    sx, sy = fleet.STYLES[style]["stretch"]
    return {"L": L, "r": r, "R": r * L, "sx": sx, "sy": sy, "profile": c["profile"], "wings": c["wings"]}


def slot_frames(cls, style, seed=0):
    """{slot id: (position (x, y, z), facing)} on a standard hull; facing is fore,
    aft, up, down, port or starboard (where a part points)."""
    g = geometry(cls, style, seed)
    L, R, sx, sy = g["L"], g["R"], g["sx"], g["sy"]
    out = {}
    by = {}
    for s in SLOTS[cls]:
        by.setdefault(s["type"], []).append(s["id"])
    eng = by.get("engine", [])
    for k, sid in enumerate(eng):
        n = len(eng)
        if n == 1:
            x, y = 0.0, 0.0
        else:
            a = TAU * k / n + (math.pi / 2 if n % 2 else math.pi / n)
            x, y = math.cos(a) * R * sx * 0.55, math.sin(a) * R * sy * 0.55
        out[sid] = ((x, y, -L / 2), "aft")
    guns = by.get("weapon", [])
    for k, sid in enumerate(guns):
        out[sid] = (((k - (len(guns) - 1) / 2) * R * 0.8, -R * sy * 0.4, L * 0.32), "fore")
    tur = by.get("turret", [])
    for k, sid in enumerate(tur):
        under = k % 2 == 1
        z = -L * 0.3 + L * 0.55 * (k // 2) / max(1, (len(tur) - 1) // 2)
        out[sid] = ((0.0, -R * sy * 0.9 if under else R * sy * 0.9, z), "down" if under else "up")
    for k, sid in enumerate(by.get("reactor", [])):
        out[sid] = ((0.0, R * sy * 0.85, -L * 0.36 + k * L * 0.07), "up")
    for k, sid in enumerate(by.get("shield", [])):
        out[sid] = ((0.0, -R * sy * 0.85, -L * 0.05 + k * L * 0.1), "down")
    arm = by.get("armour", [])
    for k, sid in enumerate(arm):
        out[sid] = ((0.0, 0.0, -L * 0.3 + L * 0.5 * k / max(1, len(arm) - 1)), "round")
    for k, sid in enumerate(by.get("utility", [])):
        out[sid] = ((0.0, R * sy * 0.9, L * 0.05 + k * L * 0.1), "up")
    for k, sid in enumerate(by.get("cargo", [])):
        side = 1 if k % 2 == 0 else -1
        out[sid] = ((side * R * sx * 1.3, 0.0, -L * 0.3 + L * 0.13 * (k // 2)), "starboard" if side > 0 else "port")
    for sid in by.get("wings", []):
        out[sid] = ((0.0, 0.0, -L * 0.25), "round")
    return out


# --------------------------------------------------------------------------- part meshes

def part_mesh(pid, style="plated", trim="armour_red", glow=None, at=(0.0, 0.0, 0.0), facing=None, scale=1.0,
              hull=None, rel=0):
    """A part's mesh at `at`, pointing `facing` (default: its slot's way), about `scale`
    metres across (build sizes it to the hull and slot); hull: the hull's geometry (for
    wings, armour bands and drills that follow it); rel: how many sizes smaller than the
    hull's the part is."""
    p = part(pid)
    st = fleet._st(style)
    glow = glow or st["glow"]
    fam = p["family"]
    k = scale * (1.0 + 0.06 * (p["tier"] - 1))
    x, y, z = at
    facing = facing or {"weapon": "fore", "engine": "aft", "turret": "up", "cargo": "starboard"}.get(p["slot"], "up")
    up = -1.0 if facing == "down" else 1.0
    fore = -1.0 if facing == "aft" else 1.0
    m = Mesh()
    if p["slot"] == "weapon":
        if fam == "missiles":
            m.merge(box(k * 0.5, k * 0.3, k * 0.7, st["dark"], center=(x, y, z)))
            for i in (-1, 1):
                for j in (-1, 1):
                    m.merge(cylinder(k * 0.07, k * 0.07, k * 0.1, "gunmetal", 6, "z",
                                     (x + i * k * 0.12, y + j * k * 0.07, z + fore * k * 0.36),
                                     cap_mats=(glow, "gunmetal")))
        else:
            long = 3.4 if fam == "railgun" else 2.4
            m.merge(cylinder(k * 0.1, k * 0.08, k * long, "gunmetal", 6, "z", (x, y, z + fore * k * long / 2)))
            if fam == "railgun":
                for i in (-1, 1):
                    m.merge(box(k * 0.04, k * 0.04, k * long, trim or st["dark"],
                                center=(x + i * k * 0.12, y, z + fore * k * long / 2)))
            m.merge(box(k * 0.3, k * 0.25, k * 0.4, st["dark"], center=(x, y, z)))
    elif p["slot"] == "turret":
        R = k * 0.45
        if fam == "flak":
            m.merge(cylinder(R, R * 0.85, R * 0.6, st["hull"][1], 8, "y", (x, y + up * R * 0.3, z)))
            for bx in (-0.35, -0.12, 0.12, 0.35):
                m.merge(cylinder(R * 0.08, R * 0.07, R * 1.4, "gunmetal", 5, "z",
                                 (x + bx * R, y + up * R * 0.6, z + R * 0.8)))
        elif fam == "lance":
            m.merge(cylinder(R * 1.1, R, R * 0.7, st["hull"][1], 10, "y", (x, y + up * R * 0.35, z)))
            m.merge(cylinder(R * 0.25, R * 0.18, R * 3.4, "gunmetal", 8, "z", (x, y + up * R * 0.75, z + R * 1.8),
                             cap_mats=("gunmetal", glow)))
        else:
            m.merge(fleet._turret(st, x, y, z, R, under=up < 0))
    elif p["slot"] == "engine":
        R = k
        if fam == "ion_drive":
            m.merge(cylinder(R * 0.8, R * 0.8, R * 1.4, st["hull"][1], 12, "z", (x, y, z - R * 0.5),
                             cap_mats=("energy_blue", st["hull"][1])))
            m.merge(fleet.hoop(z - R * 1.2, R * 1.05, R * 1.05, R * 0.12, "energy_blue", 12))
        else:
            m.merge(fleet._engine(st, x, y, z, R, glow))
            if fam == "afterburner":
                m.merge(fleet.hoop(z - R * 2.1, R * 0.95, R * 0.95, R * 0.14, glow, 10))
    elif p["slot"] == "reactor":
        if fam == "antimatter":
            m.merge(sphere(k * 0.35, st["dark"], 4, 8, center=(x, y + up * k * 0.15, z)))
            m.merge(sphere(k * 0.18, glow, 3, 7, center=(x, y + up * k * 0.42, z)))
        else:
            m.merge(box(k * 0.6, k * 0.25, k * 0.8, {"default": st["dark"], "top": st["hull"][1]},
                        center=(x, y + up * k * 0.12, z)))
            m.merge(box(k * 0.45, k * 0.05, k * 0.1, glow, center=(x, y + up * k * 0.26, z)))
    elif p["slot"] == "shield":
        m.merge(sphere(k * 0.3, st["hull"][1], 3, 8, center=(x, y, z), stretch=(1.0, 0.5, 1.0)))
        m.merge(sphere(k * 0.14, glow, 3, 6, center=(x, y + up * k * 0.15, z)))
        if fam == "regen_shield":
            m.merge(sphere(k * 0.1, glow, 3, 6, center=(x + k * 0.3, y + up * k * 0.05, z)))
            m.merge(sphere(k * 0.1, glow, 3, 6, center=(x - k * 0.3, y + up * k * 0.05, z)))
    elif p["slot"] == "armour":
        g = hull or {"R": k, "sx": 1.0, "sy": 1.0, "L": 4 * k, "profile": [(0, 1.0), (1, 1.0)]}
        t = (z + g["L"] / 2) / g["L"]
        f = fleet._radius_at(g["profile"], min(max(t, 0.0), 1.0))
        band = g["R"] * 0.06 * (1.0 - 0.25 * rel) * (1.0 + 0.2 * (p["tier"] - 1))
        mat = st["dark"] if fam == "plating" else (trim or st["hull"][1])
        for dz in (-1.0, 1.0):
            m.merge(fleet.hoop(z + dz * band * 1.6, f * g["R"] * g["sx"] * 1.05, f * g["R"] * g["sy"] * 1.05, band,
                               mat, max(st["sides"], 8)))
    elif p["slot"] == "utility":
        if fam == "sensor":
            m.merge(fleet._sensor(st, x, y, z, k * 0.5))
        elif fam == "repair_bay":
            m.merge(box(k * 0.7, k * 0.35, k * 0.9, st["hull"][1], center=(x, y + up * k * 0.17, z)))
            m.merge(box(k * 0.5, k * 0.12, k * 0.02, "window_lights", center=(x, y + up * k * 0.2, z + k * 0.46)))
        elif fam == "tractor":
            m.merge(cylinder(k * 0.12, k * 0.3, k * 0.5, "gunmetal", 8, "y", (x, y + up * k * 0.25, z),
                             cap_mats=("gunmetal", glow)))
        elif fam == "cloak":
            for i in (-1, 0, 1):
                m.merge(cylinder(k * 0.06, k * 0.01, k * (1.2 - 0.3 * abs(i)), "chrome", 5, "y",
                                 (x + i * k * 0.25, y + up * k * 0.6, z)))
        elif fam == "drill":
            g = hull or {"L": 4 * k}
            m.merge(cylinder(k * 0.35, k * 0.03, k * 1.2, "steel", 8, "z", (0.0, 0.0, g["L"] / 2 + k * 0.6)))
        elif fam == "hangar":
            m.merge(box(k * 1.6, k * 0.3, k * 2.4, {"default": st["dark"], "top": st["hull"][1]},
                        center=(x, y + up * k * 0.15, z)))
            m.merge(box(k * 0.9, k * 0.2, k * 0.04, "window_lights", center=(x, y + up * k * 0.15, z + k * 1.2)))
        elif fam == "drone_bay":        # a low bay with a launch slot and two drones on its rails
            m.merge(box(k * 1.4, k * 0.35, k * 1.8, {"default": st["dark"], "top": st["hull"][1]},
                        center=(x, y + up * k * 0.17, z)))
            m.merge(box(k * 0.7, k * 0.05, k * 0.3, "window_lights", center=(x, y + up * k * 0.36, z + k * 0.7)))
            for s_ in (-1, 1):
                m.merge(box(k * 0.3, k * 0.12, k * 0.3, "gunmetal", center=(x + s_ * k * 0.35, y + up * k * 0.42, z)))
    elif p["slot"] == "cargo":
        side = -1.0 if facing == "port" else 1.0
        crate = ["armour_red", "armour_blue", "hull_grey", "cloth_orange"][(p["tier"] + RANK[p["size"]]) % 4]
        m.merge(box(k * 0.8, k * 0.8, k * 1.6, crate, center=(x + side * k * 0.2, y, z)))
        m.merge(box(k * 0.5, k * 0.1, k * 0.12, "gunmetal", center=(x - side * k * 0.25, y, z)))
    elif p["slot"] == "wings":
        g = hull or {"L": 4 * k, "r": 0.1, "R": 0.4 * k}
        size = max(g.get("wings", 0.8), 0.4) * (1.0 - 0.2 * rel) * (1.0 + 0.1 * (p["tier"] - 1))
        m.merge(fleet._wings(st, g["L"], g["r"], size, trim, z))
    return m


def build(design, show_empty=False):
    """The design's Model: its hull with every part at its slot (standard) or its
    voxels (voxel). meta["ship"] has the stats and the design; meta["slots"] the slot
    frames (standard), for a designer to point at. show_empty marks empty slots."""
    if design.get("mode") == "voxel":
        return VoxelShip.load(design).model()
    from .kits import houses as H
    cls, style, seed = design["class"], design["style"], design.get("seed", 0)
    st = fleet._st(style)
    g = geometry(cls, style, seed)
    trim, glow = design.get("trim"), design.get("glow") or st["glow"]
    m = H.model(f"shipyard_{cls}_{style}_{seed}", "ship", LAYOUT)
    b = Mesh()
    L, r, R, sy = g["L"], g["r"], g["R"], g["sy"]
    frames = slot_frames(cls, style, seed)
    hs = RANK[CLASS_SIZE[cls]]
    with uv_density(0.5 if L > 40 else 2.0):
        b.merge(fleet._hull_body(L, r, g["profile"], st, trim))
        ex = fleet.SHIPS[cls]["extras"]
        if "canopy" in ex:
            mat = "eye_void" if style == "grown" else "glass" if style != "lattice" else "screen"
            b.merge(sphere(R * 0.55, mat, 4, 8, center=(0.0, R * sy * 0.55, L * 0.18), stretch=(0.8, 0.6, 1.8)))
        if "bridge" in ex:
            zb = -L * 0.22
            b.merge(box(R * 0.9, R * 0.6, R * 1.4, {"default": st["hull"][1], "top": st["hull"][0]},
                        center=(0.0, R * sy + R * 0.25, zb), top=(0.8, 0.8)))
            b.merge(box(R * 0.75, R * 0.12, R * 0.05, "screen", center=(0.0, R * sy + R * 0.38, zb + R * 0.72)))
        if "spine" in ex:
            b.merge(box(R * 0.3, R * 0.5, L * 0.6, st["dark"], center=(0.0, R * sy * 0.95, L * 0.05)))
        for s in SLOTS[cls]:
            pid = design["parts"].get(s["id"])
            at, facing = frames[s["id"]]
            if pid:
                rel = hs - RANK[part(pid)["size"]]
                b.merge(part_mesh(pid, style, trim, glow, at, facing, R * 0.5 * (1.0 - 0.25 * rel), g, rel))
            elif show_empty:
                b.merge(box(R * 0.15, R * 0.15, R * 0.15, trim or "screen", center=at))
    m.add("body", b)
    if "habring" in fleet.SHIPS[cls]["extras"]:
        ring = fleet.hoop(0.0, R * 4.0, R * 4.0, R * 0.55, "window_lights" if style != "grown" else "flesh_pale", 16)
        for k in range(4):
            a = TAU * k / 4
            from .beast import tube
            ring.merge(tube([(0.0, 0.0, 0.0), (math.cos(a) * R * 4.0, math.sin(a) * R * 4.0, 0.0)],
                            [R * 0.15, R * 0.15], "gunmetal", 5))
        m.add("ring", ring, offset=(0.0, 0.0, L * 0.1), parent="body")
        m.meta["spin"] = {"part": "ring", "axis": "z", "rpm": round(60.0 / max(20.0, R * 4.0), 2)}
        H.joint(m, "ring", "z", 0.0, TAU, spin=TAU)
    s = stats(design)
    m.meta["ship"] = {"class": cls, "style": style, "role": fleet.SHIPS[cls]["role"], "length": round(L, 1),
                      "stats": s, "design": copy.deepcopy(design), "trim": trim, "glow": glow,
                      "guns": [{"kind": w["kind"], "pos": [round(c, 2) for c in frames[w["where"]][0]]}
                               for w in s["weapons"]],
                      "engines": [[round(c, 2) for c in frames[sid][0]] for sid, p in installed(design)
                                  if p["slot"] == "engine"]}
    m.meta["slots"] = {sid: {"pos": [round(c, 3) for c in at], "facing": f, "type": _slot(design, sid)["type"],
                             "size": _slot(design, sid)["size"]} for sid, (at, f) in frames.items()}
    lo, hi = m.world_mesh().bounds()
    m.meta.update(size=[round(hi[i] - lo[i], 2) for i in range(3)])
    return m


def part_model(pid, style="plated", trim="armour_red", glow=None):
    """A part on its own (for a picker's icons), at the origin."""
    from .kits import houses as H
    p = part(pid)
    mesh_ = part_mesh(pid, style, trim, glow, scale=1.0 + 0.6 * RANK[p["size"]])
    m = H.one(f"shipyard_part_{pid}_{style}", mesh_, "ship_part", LAYOUT)
    m.meta["part"] = dict(p)
    return m


# --------------------------------------------------------------------------- voxel designs

VOXEL_KINDS = ["empty", "hull", "panel", "armour", "trim", "glass", "light", "thruster", "reactor", "cargo",
               "weapon", "emitter"]
KIND = {k: i for i, k in enumerate(VOXEL_KINDS)}
PAINT = [k for k in VOXEL_KINDS if k != "empty"]
# per voxel: mass, hull points; thruster, reactor and cargo voxels also push, power and hold (VOXEL_*)
VOXEL_MASS = {"hull": 1.0, "panel": 1.0, "armour": 2.5, "trim": 1.0, "glass": 0.6, "light": 0.6, "thruster": 1.5,
              "reactor": 2.0, "cargo": 0.5, "weapon": 1.2, "emitter": 0.8}
VOXEL_HULL = {"hull": 1.0, "panel": 1.0, "armour": 3.0, "trim": 1.0, "glass": 0.4, "light": 0.3, "thruster": 0.5,
              "reactor": 0.5, "cargo": 0.5, "weapon": 0.6, "emitter": 0.5}
VOXEL_THRUST, VOXEL_POWER, VOXEL_CARGO = 4.0, 2.0, 1.0   # a voxel's worth, times the class's size scale
VOXEL_PRICE = {"armour": 6, "thruster": 10, "reactor": 12, "glass": 3, "light": 2, "emitter": 4, "weapon": 4}
GRID_CELLS = {"S": 40, "M": 64, "L": 96}                 # along the ship (z)
VOXEL_CAPS = {"fighter": 1400, "scout": 1100, "gunship": 2600, "shuttle": 5000, "freighter": 10500,
              "miner": 14000, "frigate": 6000, "cruiser": 24000, "carrier": 30000, "colony": 33000,
              "courier": 3600, "battleboat": 14000, "superfreighter": 100000}
FACINGS = {"fore": (0, 0, 1), "aft": (0, 0, -1), "up": (0, 1, 0), "down": (0, -1, 0), "starboard": (1, 0, 0),
           "port": (-1, 0, 0)}


def kind_material(kind, style, trim=None, glow=None):
    """The "alien" atlas material a voxel kind is drawn with in a style."""
    st = fleet._st(style)
    glow = glow or st["glow"]
    armour = "armour_black" if style != "grown" else "biomech_bone"
    return {"hull": st["hull"][0], "panel": st["dark"], "armour": armour,
            "trim": trim or st["hull"][1], "glass": "glass" if style != "grown" else "eye_void", "light": glow,
            "thruster": "gunmetal", "reactor": glow, "cargo": "cloth_orange", "weapon": "gunmetal",
            "emitter": glow}[kind]


def kind_colour(kind, style, trim=None, glow=None):
    """(r, g, b) of a voxel kind (the material's colour in the "alien" atlas)."""
    from . import atlas
    return tuple(atlas.ALIEN_COLOURS.get(kind_material(kind, style, trim, glow), (128, 128, 128)))


def _cells(size):
    return GRID_CELLS[size]


def voxel_grid(cls, style, seed=0):
    """(grid shape (nx, ny, nz), voxel size in metres) of a class's voxel hull."""
    g = geometry(cls, style, seed)
    n = _cells(CLASS_SIZE[cls])
    vs = g["L"] * 1.3 / n
    return (n, int(n * 0.6) // 2 * 2, n), vs


def _centres(shape, vs):
    nx, ny, nz = shape
    xs = (np.arange(nx) - nx / 2 + 0.5) * vs
    ys = (np.arange(ny) - ny / 2 + 0.5) * vs
    zs = (np.arange(nz) - nz / 2 + 0.5) * vs
    return xs, ys, zs


_HULLS = {}


def _voxel_hull(cls, style, seed=0):
    """The kinds grid (uint8, x, y, z) of a class's bare voxel hull in a style (a copy)."""
    key = (cls, style, int(seed))
    if key not in _HULLS:
        if len(_HULLS) > 32:
            _HULLS.clear()
        _HULLS[key] = _make_hull(cls, style, seed)
    return _HULLS[key].copy()


def _make_hull(cls, style, seed):
    shape, vs = voxel_grid(cls, style, seed)
    g = geometry(cls, style, seed)
    st = fleet.STYLES[style]
    L, R, sx, sy = g["L"], g["R"], g["sx"], g["sy"]
    xs, ys, zs = _centres(shape, vs)
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    t = np.clip((Z + L / 2) / L, 0.0, 1.0)
    prof = np.array([fleet._radius_at(g["profile"], float(v)) for v in (np.clip((zs + L / 2) / L, 0, 1))])
    f = prof[None, None, :] * np.ones(X.shape)
    rx = np.maximum(f * R * sx, vs * 0.6)
    ry = np.maximum(f * R * sy, vs * 0.6)
    p = 6.0 if st["sides"] <= 4 else 3.0 if st["sides"] <= 8 else 2.0
    inside = (np.abs(X / rx) ** p + np.abs(Y / ry) ** p <= 1.0) & (np.abs(Z) <= L / 2)
    grid = np.zeros(shape, np.uint8)
    grid[inside] = KIND["hull"]
    grid[inside & (Y < -0.35 * ry)] = KIND["panel"]
    band = inside & (np.abs(t - 0.72) < 0.02 + vs / L)
    grid[band & (np.abs(X / rx) ** p + np.abs(Y / ry) ** p > 0.45)] = KIND["trim"]
    ex = fleet.SHIPS[cls]["extras"]
    if "canopy" in ex:
        c = (0.0, R * sy * 0.55, L * 0.18)
        e = ((X - c[0]) / (R * 0.55 * 0.8 + vs * 0.5)) ** 2 + ((Y - c[1]) / (R * 0.55 * 0.6 + vs * 0.5)) ** 2 + \
            ((Z - c[2]) / (R * 0.55 * 1.8 + vs * 0.5)) ** 2
        grid[e <= 1.0] = KIND["glass"]
    if "bridge" in ex:
        zb = -L * 0.22
        bx = (np.abs(X) <= R * 0.45 + vs * 0.5) & (Y >= R * sy * 0.6) & (Y <= R * sy + R * 0.55 + vs * 0.5) & \
             (np.abs(Z - zb) <= R * 0.7 + vs * 0.5)
        grid[bx] = KIND["hull"]
        front = bx & (Z >= zb + R * 0.7 - vs * 0.5) & (Y >= R * sy + R * 0.2)
        grid[front] = KIND["glass"]
    if "spine" in ex:
        sp = (np.abs(X) <= R * 0.15 + vs * 0.5) & (Y >= R * sy * 0.6) & (Y <= R * sy * 1.2 + vs * 0.5) & \
             (np.abs(Z - L * 0.05) <= L * 0.3)
        grid[sp] = KIND["panel"]
    if "habring" in ex:
        zr = L * 0.1
        rr = np.sqrt(X ** 2 + Y ** 2)
        ring = (np.abs(rr - R * 4.0) <= max(R * 0.55, vs * 0.75)) & (np.abs(Z - zr) <= max(R * 0.55, vs * 0.75))
        grid[ring] = KIND["hull"]
        rim = ring & (np.abs(rr - R * 4.0) >= max(R * 0.55, vs * 0.75) - vs) & (np.abs(Z - zr) <= vs)
        grid[rim] = KIND["light"]
        for a in range(4):
            ang = TAU * a / 4
            ux, uy = math.cos(ang), math.sin(ang)
            along = X * ux + Y * uy
            across = np.abs(-X * uy + Y * ux)
            spoke = (along > 0) & (along < R * 4.0) & (across <= max(R * 0.15, vs * 0.6)) & \
                    (np.abs(Z - zr) <= max(R * 0.15, vs * 0.6))
            grid[spoke & (grid == 0)] = KIND["hull"]
    if not (grid == KIND["glass"]).any():  # every hull gets a cockpit
        k = int(np.argmin(np.abs(zs - L * 0.3)))
        col = np.nonzero(grid[shape[0] // 2, :, k])[0]
        if len(col):
            grid[shape[0] // 2, col.max(), k] = KIND["glass"]
    return grid


# stamps: a part as voxels, in cells relative to where it's placed, pointing fore (+z), up (+y)
def _stamp_cells(p):
    """[(dx, dy, dz, kind)] of a part pointing fore, up being +y."""
    n = 1 + RANK[p["size"]]          # 1, 2, 3
    fam, slot = p["family"], p["slot"]
    out = []

    def blk(x0, x1, y0, y1, z0, z1, kind):
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for z in range(z0, z1 + 1):
                    out.append((x, y, z, kind))
    if slot == "engine":          # a block of thruster, glowing at its end (turned to face aft)
        blk(-n + 1, n - 1, -n + 1, n - 1, 0, 2 * n - 1, "thruster")
        blk(-n + 1, n - 1, -n + 1, n - 1, 2 * n, 2 * n, "light")
        if fam == "afterburner":
            blk(-n, n, -n, n, 2 * n - 1, 2 * n - 1, "trim")
    elif slot == "weapon":
        blk(0, 0, 0, 0, 0, 3 * n + (2 if fam == "railgun" else 0), "weapon")
        blk(-1 if n > 1 else 0, 1 if n > 1 else 0, -1 if n > 2 else 0, 0, -1, -1, "panel")
        if fam == "missiles":
            blk(-n, n, 0, n, 0, n, "panel")
            blk(-n, n, 0, n, n + 1, n + 1, "emitter")
    elif slot == "turret":
        blk(-n, n, 0, 0, -n, n, "panel")
        if fam == "lance":
            blk(0, 0, 1, 1, 0, 4 * n, "weapon")
            out.append((0, 1, 4 * n + 1, "emitter"))
        else:
            for bx in ((-1, 1) if fam != "flak" else (-1, 0, 1)):
                blk(bx * max(1, n // 2), bx * max(1, n // 2), 1, 1, 0, 2 * n + 1, "weapon")
    elif slot == "reactor":       # a housing with its core glowing through the top
        blk(-n, n, 0, n, -n, n, "panel")
        blk(-n + 1 if n > 1 else 0, n - 1 if n > 1 else 0, n, n, -n, n, "reactor")
        if fam == "antimatter":
            blk(0, 0, n + 1, n + 1, 0, 0, "emitter")
    elif slot == "shield":
        blk(-n, n, 0, 0, -n, n, "panel")
        blk(-n + 1, n - 1, 1, 1, -n + 1, n - 1, "emitter")
    elif slot == "armour":
        blk(-n - 1, n + 1, 0, 0, -n - 1, n + 1, "armour")
    elif slot == "utility":
        if fam == "sensor":
            blk(0, 0, 0, n + 1, 0, 0, "panel")
            blk(-n, n, n + 2, n + 2, -n, n, "panel")
        elif fam == "drill":
            for z in range(0, 3 * n + 1):
                r = max(0, n - z // 2)
                blk(-r, r, -r, r, z, z, "weapon")
        elif fam == "hangar":
            blk(-2 * n, 2 * n, 0, n, -3 * n, 3 * n, "panel")
            blk(-n, n, 0, n - 1 if n > 1 else 0, 3 * n, 3 * n, "light")
        elif fam == "drone_bay":
            blk(-2 * n, 2 * n, 0, n, -2 * n, 2 * n, "panel")
            blk(-n, n, n + 1, n + 1, 2 * n, 2 * n, "light")
        elif fam == "cloak":
            for bx in (-1, 0, 1):
                blk(bx * n, bx * n, 0, 2 * n, 0, 0, "trim")
        else:  # repair bay, tractor
            blk(-n, n, 0, n, -n, n, "panel")
            blk(-n + 1, n - 1, n + 1, n + 1, -n + 1, n - 1, "light" if fam == "repair_bay" else "emitter")
    elif slot == "cargo":
        blk(-n, n, -n, n, -2 * n, 2 * n, "cargo")
    elif slot == "wings":       # spans both sides of where it is placed (the hull's centre line)
        span = 6 + 5 * n + 2 * (p["tier"] - 1)
        for x in range(1, span + 1):
            chord = max(1, int(round((2 * n + 4) * (1.0 - x / (span + 1)))))
            for z in range(-chord, chord // 2 + 1):
                out.append((x, 0, z - x // 3, "trim" if x == span else "panel"))
                out.append((-x, 0, z - x // 3, "trim" if x == span else "panel"))
    return out


def _turn(cells, facing):
    """Turn stamp cells pointing fore/up to point `facing`."""
    out = []
    for x, y, z, k in cells:
        if facing == "fore":
            v = (x, y, z)
        elif facing == "aft":
            v = (-x, y, -z)
        elif facing == "down":
            v = (x, -y, z)
        elif facing == "starboard":
            v = (z, y, -x)
        elif facing == "port":
            v = (-z, y, x)
        else:
            v = (x, y, z)
        out.append((v[0], v[1], v[2], k))
    return out


def stamp(pid, at, facing=None):
    """[(i, j, k, kind)]: the cells part pid fills placed at cell `at`, pointing `facing`."""
    p = part(pid)
    facing = facing or {"engine": "aft"}.get(p["slot"], "fore")
    cells = _stamp_cells(p)
    if p["slot"] in ("turret", "reactor", "shield", "armour", "utility") and facing in ("down",):
        cells = [(x, -y, z, k) for x, y, z, k in cells]
    elif p["slot"] not in ("turret", "reactor", "shield", "armour", "utility", "wings"):
        cells = _turn(cells, facing)
    elif facing in ("starboard", "port"):
        cells = _turn(cells, facing)
    return [(at[0] + x, at[1] + y, at[2] + z, k) for x, y, z, k in cells]


def _encode(grid):
    return base64.b64encode(zlib.compress(grid.tobytes(), 9)).decode("ascii")


def _decode(text, shape):
    return np.frombuffer(zlib.decompress(base64.b64decode(text)), np.uint8).reshape(shape).copy()


class VoxelShip:
    """A voxel design being edited: `grid` (uint8 kinds, x, y, z; VOXEL_KINDS) holds
    the hull's own voxels, `parts` the stamped parts ({"part", "at", "facing"}), drawn
    over the hull. Cells are (i, j, k): x to starboard, y up, z to the bow.

    place / erase / paint change one voxel (or a list of them; mirror=True does the
    other side too); add_part / remove_part stamp parts; undo / redo step back and
    forth. count() is the voxels used (hull and stamps), cap the class's VOXEL_CAPS.
    design() gives the JSON, VoxelShip.load(design) reads it."""

    def __init__(self, cls="fighter", style="plated", trim="armour_red", glow=None, seed=0, name=None, grid=None,
                 parts=None):
        if cls not in SLOTS:
            raise ValueError(f"unknown ship class {cls!r}: use one of {CLASSES}")
        fleet._st(style)
        self.cls, self.style, self.trim, self.glow, self.seed = cls, style, trim, glow, int(seed)
        self.name = name or cls.title()
        self.shape, self.vs = voxel_grid(cls, style, seed)
        self.grid = _voxel_hull(cls, style, seed) if grid is None else np.asarray(grid, np.uint8).copy()
        self.parts = [dict(p) for p in (parts or [])]
        self.cap = VOXEL_CAPS[cls]
        self.size_scale = SIZE_SCALE[CLASS_SIZE[cls]][0]
        self._undo, self._redo = [], []

    # ---- making and saving
    @classmethod
    def stock(cls_, ship_class="fighter", style="plated", trim="armour_red", glow=None, seed=0, tier=1, name=None):
        """The voxel hull with the class's stock parts stamped where its slots are."""
        return cls_.from_design(stock(ship_class, style, trim, glow, seed, tier, name))

    @classmethod
    def from_design(cls_, d):
        """A standard design as voxels: its hull, with each part stamped where its slot is. Armour
        parts are left out: the voxel hull's own plating stands for them."""
        ship_class, seed = d["class"], d.get("seed", 0)
        v = cls_(ship_class, d["style"], d.get("trim"), d.get("glow"), seed, d.get("name"))
        frames = slot_frames(ship_class, d["style"], seed)
        for s in SLOTS[ship_class]:
            pid = d["parts"].get(s["id"])
            if not pid or s["type"] == "armour":
                continue
            at, facing = frames[s["id"]]
            cell = v.cell_at(at)
            if s["type"] in ("turret", "reactor", "shield", "utility"):
                cell = v._surface(cell, 1 if facing != "down" else -1)
                if s["type"] == "utility" and part(pid)["family"] == "drill":
                    cell, facing = v._bow(), "fore"
            elif s["type"] == "engine":
                cell = v._stern(cell)
            elif s["type"] == "weapon":
                cell = v._surface(cell, -1)
                facing = "fore"
            elif s["type"] == "wings":
                facing = "fore"
            elif s["type"] == "cargo":
                cell = v._side(cell, 1 if facing == "starboard" else -1)
            v.parts.append(v._attach({"part": pid, "at": [int(c) for c in cell], "facing": facing}))
        v._undo.clear()
        return v

    def ray(self, origin, direction):
        """The first filled cell a ray (model space, metres) meets, and the face it enters by:
        (cell, normal) with normal a unit step such as (0, 1, 0); None if it misses the ship."""
        g = self.voxels()
        o = np.array([origin[i] / self.vs + self.shape[i] / 2 for i in range(3)], dtype=float)
        d = np.array(direction, dtype=float)
        if not np.any(d):
            return None
        # into the grid's box first
        lo, hi = np.zeros(3), np.array(self.shape, dtype=float)
        with np.errstate(divide="ignore", invalid="ignore"):
            inv = 1.0 / np.where(np.abs(d) < 1e-12, 1e-12, d)
        t1, t2 = (lo - o) * inv, (hi - o) * inv
        near, far = float(np.max(np.minimum(t1, t2))), float(np.min(np.maximum(t1, t2)))
        if far < max(near, 0.0):
            return None
        t = max(near, 0.0)
        p = o + d * (t + 1e-6)
        cell = [int(min(max(math.floor(p[i]), 0), self.shape[i] - 1)) for i in range(3)]
        step = [1 if d[i] > 0 else -1 for i in range(3)]
        nxt = [((cell[i] + (step[i] > 0)) - o[i]) * inv[i] for i in range(3)]
        delta = [abs(inv[i]) for i in range(3)]
        normal = [0, 0, 0]
        axis = int(np.argmax(np.minimum(t1, t2)))
        normal[axis] = -step[axis]
        while all(0 <= cell[i] < self.shape[i] for i in range(3)):
            if g[cell[0], cell[1], cell[2]]:
                return tuple(cell), tuple(normal)
            axis = int(np.argmin(nxt))
            cell[axis] += step[axis]
            nxt[axis] += delta[axis]
            normal = [0, 0, 0]
            normal[axis] = -step[axis]
        return None

    @classmethod
    def load(cls_, design):
        shape = tuple(design["grid"])
        v = cls_(design["class"], design["style"], design.get("trim"), design.get("glow"), design.get("seed", 0),
                 design.get("name"), grid=_decode(design["voxels"], shape), parts=design.get("parts", []))
        return v

    def design(self):
        return {"version": VERSION, "mode": "voxel", "class": self.cls, "style": self.style, "trim": self.trim,
                "glow": self.glow, "seed": self.seed, "name": self.name, "grid": list(self.shape),
                "voxel_size": round(self.vs, 4), "voxels": _encode(self.grid),
                "parts": [dict(p) for p in self.parts]}

    # ---- cells
    def cell_at(self, pos):
        """The cell holding a point (metres, model space), clamped into the grid."""
        nx, ny, nz = self.shape
        c = [int(math.floor(pos[i] / self.vs + self.shape[i] / 2)) for i in range(3)]
        return tuple(int(min(max(c[i], 0), self.shape[i] - 1)) for i in range(3))

    def centre(self, cell):
        """A cell's centre in metres (model space)."""
        return tuple((cell[i] - self.shape[i] / 2 + 0.5) * self.vs for i in range(3))

    def inside(self, cell):
        return all(0 <= cell[i] < self.shape[i] for i in range(3))

    def _surface(self, cell, up):
        i, _, k = cell
        col = np.nonzero(self.grid[i, :, k])[0]
        if not len(col):
            return cell
        return (i, int(col.max()) + 1 if up > 0 else int(col.min()) - 1, k)

    def _stern(self, cell):
        i, j, _ = cell
        row = np.nonzero(self.grid[i, j, :])[0]
        return (i, j, int(row.min()) - 1) if len(row) else cell

    def _bow(self):
        i, j = self.shape[0] // 2, self.shape[1] // 2
        row = np.nonzero(self.grid[i, j, :])[0]
        return (i, j, int(row.max()) + 1) if len(row) else (i, j, self.shape[2] - 2)

    def _side(self, cell, side):
        _, j, k = cell
        row = np.nonzero(self.grid[:, j, k])[0]
        if not len(row):
            return cell
        return (int(row.max()) + 2 if side > 0 else int(row.min()) - 2, j, k)

    def touches(self, p, others=None):
        """Whether stamp p shares a face with the hull or another stamp (others: the voxels without p)."""
        g = self.voxels() if others is None else others
        cells = {(i, j, k) for i, j, k, _ in stamp(p["part"], p["at"], p["facing"])}
        for i, j, k in cells:
            for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                c = (i + dx, j + dy, k + dz)
                if c not in cells and self.inside(c) and g[c]:
                    return True
        return False

    def _attach(self, p, tries=8):
        """p moved toward the hull's middle (x first, then y) until it touches the ship."""
        g = self.voxels()
        mid = (self.shape[0] // 2, self.shape[1] // 2)
        for _ in range(tries):
            if self.touches(p, g):
                break
            at = list(p["at"])
            axis = 0 if at[0] != mid[0] else 1
            at[axis] += 1 if at[axis] < mid[axis] else -1
            p = dict(p, at=at)
        return p

    def skin(self, side="top"):
        """The empty cells just outside the ship on one side ("top", "bottom", "port",
        "starboard", "fore" or "aft"): one a column, for laying a coat of armour."""
        g = self.voxels() > 0
        axis, up = {"top": (1, 1), "bottom": (1, -1), "starboard": (0, 1), "port": (0, -1), "fore": (2, 1),
                    "aft": (2, -1)}[side]
        n = g.shape[axis]
        any_ = g.any(axis=axis)
        idx = np.arange(n).reshape([-1 if a == axis else 1 for a in range(3)])
        edge = (np.where(g, idx, -1).max(axis=axis) + 1) if up > 0 else (np.where(g, idx, n).min(axis=axis) - 1)
        ok = any_ & (edge >= 0) & (edge < n)
        out = []
        for u, v in zip(*np.nonzero(ok)):
            c = [int(u), int(v)]
            c.insert(axis, int(edge[u, v]))
            out.append(tuple(c))
        return out

    def mirror_cell(self, cell):
        return (self.shape[0] - 1 - cell[0], cell[1], cell[2])

    # ---- editing (each call is one undo step)
    def _remember(self):
        self._undo.append((self.grid.copy(), [dict(p) for p in self.parts]))
        if len(self._undo) > 200:
            self._undo.pop(0)
        self._redo.clear()

    def _cells_arg(self, cells, mirror):
        cells = [tuple(int(v) for v in c) for c in ([cells] if isinstance(cells[0], (int, np.integer)) else cells)]
        if mirror:
            cells += [self.mirror_cell(c) for c in cells]
        return [c for c in dict.fromkeys(cells) if self.inside(c)]

    def place(self, cells, kind="hull", mirror=False):
        """Fills empty cells with a kind (as far as the cap allows); returns how many it filled."""
        if kind not in KIND or kind == "empty":
            raise ValueError(f"unknown voxel kind {kind!r}: use one of {PAINT}")
        cells = self._cells_arg(cells, mirror)
        self._remember()
        room, n = self.cap - self.count(), 0
        for c in cells:
            if n >= room:
                break
            if self.grid[c] == 0:
                self.grid[c] = KIND[kind]
                n += 1
        return n

    def paint(self, cells, kind, mirror=False):
        """Changes the kind of filled cells; returns how many."""
        if kind not in KIND or kind == "empty":
            raise ValueError(f"unknown voxel kind {kind!r}: use one of {PAINT}")
        cells = self._cells_arg(cells, mirror)
        self._remember()
        n = 0
        for c in cells:
            if self.grid[c]:
                self.grid[c] = KIND[kind]
                n += 1
        return n

    def erase(self, cells, mirror=False):
        """Empties cells (the hull's; stamps go with remove_part); returns how many."""
        cells = self._cells_arg(cells, mirror)
        self._remember()
        n = 0
        for c in cells:
            if self.grid[c]:
                self.grid[c] = 0
                n += 1
        return n

    def add_part(self, pid, at, facing=None):
        """Stamps a part at a cell; returns its index (or raises ValueError past the cap)."""
        part(pid)
        facing = facing or {"engine": "aft"}.get(part(pid)["slot"], "fore")
        p = {"part": pid, "at": [int(c) for c in at], "facing": facing}
        extra = len(self._new_cells(p))
        if self.count() + extra > self.cap:
            raise ValueError(f"{part(pid)['name']} needs {extra} voxels: only {self.cap - self.count()} left")
        self._remember()
        self.parts.append(p)
        return len(self.parts) - 1

    def remove_part(self, index):
        self._remember()
        return self.parts.pop(index)

    def part_at(self, cell):
        """The index of the stamped part covering a cell, or None."""
        cell = tuple(cell)
        for n in range(len(self.parts) - 1, -1, -1):
            p = self.parts[n]
            if any((i, j, k) == cell for i, j, k, _ in stamp(p["part"], p["at"], p["facing"])):
                return n
        return None

    def undo(self):
        if not self._undo:
            return False
        self._redo.append((self.grid.copy(), [dict(p) for p in self.parts]))
        self.grid, self.parts = self._undo.pop()
        return True

    def redo(self):
        if not self._redo:
            return False
        self._undo.append((self.grid.copy(), [dict(p) for p in self.parts]))
        self.grid, self.parts = self._redo.pop()
        return True

    # ---- reading
    def _new_cells(self, p):
        cells = [(i, j, k) for i, j, k, _ in stamp(p["part"], p["at"], p["facing"]) if self.inside((i, j, k))]
        return {c for c in cells if not self.grid[c]}

    def voxels(self):
        """The kinds grid with every stamp drawn over the hull."""
        g = self.grid.copy()
        for p in self.parts:
            for i, j, k, kind in stamp(p["part"], p["at"], p["facing"]):
                if self.inside((i, j, k)):
                    g[i, j, k] = KIND[kind]
        return g

    def count(self):
        """Voxels used: the hull's and the stamps' (cells both fill count once)."""
        return int(np.count_nonzero(self.voxels()))

    def left(self):
        return self.cap - self.count()

    def kinds(self):
        """{kind: how many} over the whole ship."""
        g = self.voxels()
        counts = np.bincount(g.ravel(), minlength=len(VOXEL_KINDS))
        return {VOXEL_KINDS[i]: int(n) for i, n in enumerate(counts) if i and n}

    def raw(self):
        """The voxels' totals (scaled to a standard hull's units): mass, armour points,
        thrust, power supply and use, cargo, glass."""
        g = self.voxels()
        counts = np.bincount(g.ravel(), minlength=len(VOXEL_KINDS))
        base = _voxel_hull(self.cls, self.style, self.seed)
        bc = np.bincount(base.ravel(), minlength=len(VOXEL_KINDS))
        mass_unit = HULL_MASS[self.cls] / max(1e-6, sum(VOXEL_MASS[k] * bc[KIND[k]] for k in PAINT))
        pts_unit = _hull_points(self.cls) / max(1e-6, sum(VOXEL_HULL[k] * bc[KIND[k]] for k in PAINT))
        mass = sum(VOXEL_MASS[k] * counts[KIND[k]] for k in PAINT) * mass_unit
        pts = sum(VOXEL_HULL[k] * counts[KIND[k]] for k in PAINT) * pts_unit
        # thruster voxels push when the cell behind them is open (or glowing exhaust)
        th = g == KIND["thruster"]
        behind = np.zeros_like(th)
        behind[:, :, 1:] = (g[:, :, :-1] == 0) | (g[:, :, :-1] == KIND["light"])
        behind[:, :, 0] = True
        # stamped engines' thrust comes with the part: only free-placed thruster voxels count here
        stamped = np.zeros_like(th)
        for p in self.parts:
            for i, j, k, _ in stamp(p["part"], p["at"], p["facing"]):
                if self.inside((i, j, k)):
                    stamped[i, j, k] = True
        free_th = th & behind & ~stamped
        free_re = (g == KIND["reactor"]) & ~stamped
        free_ca = (g == KIND["cargo"]) & ~stamped
        s = self.size_scale
        return {"mass": mass, "armour": pts, "thrust": float(free_th.sum()) * VOXEL_THRUST * s,
                "supply": float(free_re.sum()) * VOXEL_POWER * s, "use": float(free_th.sum()) * 0.1 * s,
                "cargo": float(free_ca.sum()) * VOXEL_CARGO * s, "glass": int(counts[KIND["glass"]])}

    def voxel_cost(self):
        """What the voxels past the bare hull cost: special kinds by VOXEL_PRICE, others 1."""
        base = np.bincount(_voxel_hull(self.cls, self.style, self.seed).ravel(), minlength=len(VOXEL_KINDS))
        now = np.bincount(self.grid.ravel(), minlength=len(VOXEL_KINDS))
        cost = 0
        for k in PAINT:
            extra = int(now[KIND[k]]) - int(base[KIND[k]])
            if extra > 0:
                cost += extra * VOXEL_PRICE.get(k, 1) * int(self.size_scale)
        return cost

    def pieces(self):
        """How many separate pieces the ship is in (6-neighbour connected)."""
        from collections import deque
        g = self.voxels() > 0
        seen = np.zeros_like(g)
        n = 0
        for start in zip(*np.nonzero(g)):
            if seen[start]:
                continue
            n += 1
            q = deque([start])
            seen[start] = True
            while q:
                x, y, z = q.popleft()
                for dx, dy, dz in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
                    c = (x + dx, y + dy, z + dz)
                    if self.inside(c) and g[c] and not seen[c]:
                        seen[c] = True
                        q.append(c)
        return n

    def problems(self):
        """What breaks the voxel design itself (validate adds power and engines)."""
        out = []
        if self.count() > self.cap:
            out.append({"where": "voxels", "problem": f"{self.count()} voxels: the {self.cls} cap is {self.cap}"})
        for n, p in enumerate(self.parts):
            if p["part"] not in PARTS:
                out.append({"where": n, "problem": f"unknown part {p['part']}"})
                continue
            cells = stamp(p["part"], p["at"], p["facing"])
            if any(not self.inside((i, j, k)) for i, j, k, _ in cells):
                out.append({"where": n, "problem": f"{part(p['part'])['name']} sticks out of the grid"})
        if not out:
            if not (self.voxels() == KIND["glass"]).any():
                out.append({"where": "voxels", "problem": "no cockpit: place some glass"})
            if self.pieces() > 1:
                out.append({"where": "voxels", "problem": "the ship is in more than one piece"})
        return out

    # ---- output
    def model(self):
        """A Model of the voxels ("alien" atlas; faces merged), meta like build()'s."""
        from . import voxel as V
        from .kits import houses as H
        g = self.voxels()
        ijk = np.argwhere(g > 0).astype(np.int32)
        idx = g[g > 0].astype(np.uint8)
        m = H.model(f"shipyard_vox_{self.cls}_{self.style}_{self.seed}", "ship", LAYOUT)
        b = Mesh()
        off = np.array([-self.shape[i] / 2 * self.vs for i in range(3)])
        mats = {i: kind_material(k, self.style, self.trim, self.glow) for i, k in enumerate(VOXEL_KINDS) if i}
        with uv_density(max(self.vs * 2, 0.5)):
            for corners, col in V._faces(ijk, idx, 1.0 / self.vs):
                pts = [tuple(float(c) for c in (q + off)) for q in corners]
                b.poly(pts, mats[col])
        m.add("body", b)
        d = self.design()
        s = stats(d)
        m.meta["ship"] = {"class": self.cls, "style": self.style, "role": fleet.SHIPS[self.cls]["role"],
                          "length": round(self.shape[2] * self.vs, 1), "stats": s, "design": d, "trim": self.trim,
                          "glow": self.glow or fleet.STYLES[self.style]["glow"], "voxel_size": round(self.vs, 4),
                          "guns": [{"kind": w["kind"], "pos": [round(c, 2) for c in
                                                               self.centre(self.parts[w["where"]]["at"])]}
                                   for w in s["weapons"]],
                          "engines": [[round(c, 2) for c in self.centre(p["at"])] for p in self.parts
                                      if part(p["part"])["slot"] == "engine"]}
        if b.tris:
            lo, hi = m.world_mesh().bounds()
            m.meta.update(size=[round(hi[i] - lo[i], 2) for i in range(3)])
        return m

    def vox(self):
        """A procibattle.voxel.Voxels (one object, a palette of the kinds' colours) for write_vox."""
        from . import voxel as V
        g = self.voxels()
        ijk = np.argwhere(g > 0).astype(np.int32)
        kinds = g[g > 0]
        palette = np.zeros((256, 4), np.uint8)
        index = np.zeros(len(VOXEL_KINDS), np.uint8)
        emissive = iter(range(*V.RANGES[V.EMISSIVE]))
        glassy = iter(range(*V.RANGES[V.GLASS]))
        diffuse = iter(range(*V.RANGES[V.DIFFUSE]))
        for i, k in enumerate(VOXEL_KINDS):
            if not i:
                continue
            slot = next(glassy) if k == "glass" else next(emissive) if k in ("light", "reactor", "emitter") \
                else next(diffuse)
            index[i] = slot
            palette[slot] = (*kind_colour(k, self.style, self.trim, self.glow), 255)
        return V.Voxels([(self.name, ijk, index[kinds])], palette, 1.0 / self.vs, self.name)


def standard_from(design):
    """A voxel design's parts put into a standard hull's slots of the same class (biggest parts first,
    each into the first free slot it fits; empty armour slots get plain plating): (standard design,
    [part ids that found no slot])."""
    d = new(design["class"], design["style"], design.get("trim"), design.get("glow"), design.get("seed", 0),
            design.get("name"))
    left = []
    pids = sorted((p["part"] if isinstance(p, dict) else p for p in design.get("parts", [])),
                  key=lambda pid: (-RANK[part(pid)["size"]], -part(pid)["tier"]))
    for pid in pids:
        for s in SLOTS[d["class"]]:
            if s["id"] not in d["parts"] and fits(s, pid):
                d["parts"][s["id"]] = pid
                break
        else:
            left.append(pid)
    for s in SLOTS[d["class"]]:  # the voxel hull's own plating stood for the armour: plain plating
        if s["type"] == "armour" and s["id"] not in d["parts"]:
            d["parts"][s["id"]] = part_id("plating", s["size"], 1)
    return d, left


def voxel_stock(cls="fighter", style="plated", trim="armour_red", glow=None, seed=0, tier=1):
    """The stock voxel design (VoxelShip.stock(...).design())."""
    return VoxelShip.stock(cls, style, trim, glow, seed, tier).design()


for _cls in CLASSES:
    _full = fleet.BASE_STATS[_cls][6]
    HULL_COST[_cls] = int(round(max(_full - sum(p["cost"] for _, p in installed(stock(_cls))), _full * 0.3), -1))
