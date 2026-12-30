"""Procedural loot weapons (procibattle.gear) as models: gear/weapon builds the
weapon gear.roll() describes, from its era's family (bows, crossbows,
blowguns, an atlatl, staves, spears, swords, guns from flintlocks to
blasters), its parts (long or snub barrels, scopes, drums, stocks), its
maker's colours, a gem of its rarity's colour and, if it has one, a glowing
cell of its element. Folk atlas; the items kit's conventions: the grip at the
origin, the barrel along +Z, a "grip" socket for a character's hand.

    m = registry.build("gear/weapon", "shotgun", seed=3, era="western", rarity="epic", level=8)
    m.meta["weapon"]["name"]                  # the gear.roll() dict it was built from

Parts: "body" and, on guns with one, "mag" (the first-person arms drop it on a reload).
"""

import math

from .. import gear as G
from ..mesh import Mesh, apply, box, compose, cylinder, extrude, rot_y, rot_z, sphere, translate
from ..registry import Param, register
from . import items as I

LAYOUT = "folk"
TAU = 2 * math.pi
BORE = 0.085   # the barrel's height above the grip, as the items kit's guns (the viewmodel muzzle)

RARITY_GEM = {"common": None, "uncommon": "gem_green", "rare": "gem_blue", "epic": "gem_purple",
              "legendary": "gem_yellow"}
ELEMENT_GLOW = {"fire": "fire", "shock": "neon_cyan", "acid": "potion_green", "cryo": "ice", "void": "magic_purple"}
#  era looks for guns: frame, furniture (stock and grip), metal, trim, a glow strip
ERA_LOOK = {
    "fantasy": dict(frame="iron", furniture="dark_wood", metal="brass", trim="brass", strip=None),
    "western": dict(frame="gunmetal", furniture="oak", metal="iron", trim="brass", strip=None),
    "modern": dict(frame=None, furniture="polymer", metal="gunmetal", trim="paint_black", strip=None),
    "cyber": dict(frame="carbon", furniture="polymer", metal="panel_dark", trim="chrome", strip="neon_cyan"),
    "scifi": dict(frame="paint_white", furniture="panel_dark", metal="plastic_grey", trim="chrome", strip="glow"),
}
PRIMITIVE = ("tribal", "fantasy")


def _accent(w):
    spec = G.MAKERS[w["maker"]]
    return spec["accent"][1 if w["era"] in PRIMITIVE else 0]


def _wood(w):
    return G.MAKERS[w["maker"]]["body"][1]


def _gem(b, w, centre, r=0.012):
    mat = RARITY_GEM[w["rarity"]]
    if mat:
        b.merge(sphere(r, mat, 3, 6, center=centre))
        if w["rarity"] == "legendary":
            b.merge(I.hoop(r * 1.6, 0.003, "rune_glow", 0.0, 8, "x", centre=centre))


def _cell(b, w, centre, axis="z", r=0.014, length=0.06):
    el = w["stats"]["element"]
    if el:
        b.merge(cylinder(r, r, length, ELEMENT_GLOW[el["kind"]], 6, axis, centre))
        b.merge(cylinder(r * 1.25, r * 1.25, 0.008, "chrome" if w["era"] not in PRIMITIVE else "rope", 6, axis,
                         tuple(c + (length / 2 if a == axis else 0.0) for c, a in zip(centre, "xyz"))))


# --------------------------------------------------------------------------- guns (fantasy to sci-fi)

def _barrel_len(role, parts):
    base = {"pistol": 0.1, "smg": 0.16, "rifle": 0.4, "shotgun": 0.45, "sniper": 0.7, "launcher": 0.0}[role]
    return base * {"long": 1.35, "short": 0.65}.get(parts.get("barrel"), 1.0)


def _gun(w, act=None):
    """(body, mag) meshes for a gun-family weapon. act: a Mesh for what moves on it (see build), else that's in the
    body."""
    role, era, parts = w["role"], w["era"], w["parts"]
    look = ERA_LOOK[era]
    accent = _accent(w)
    frame = look["frame"] or G.MAKERS[w["maker"]]["body"][0]
    wood = look["furniture"] if era not in ("western", "fantasy") else _wood(w)
    metal = look["metal"]
    b, mag = Mesh(), Mesh()
    moves = b if act is None else act
    heavy = parts.get("barrel") == "heavy"
    r_bar = {"shotgun": 0.02, "sniper": 0.013, "launcher": 0.0}.get(role, 0.011) * (1.4 if heavy else 1.0)
    length = _barrel_len(role, parts)
    # the grip, raked back like the items kit's
    b.merge(box(0.03, 0.11, 0.042, wood, center=(0.0, 0.0, -0.01), shift=(0.0, -0.025)))
    if role == "launcher":
        return _launcher(w, b, mag, frame, metal, accent)
    if role == "pistol":
        if era == "western":   # a revolver: frame, cylinder, barrel
            b.merge(box(0.03, 0.05, 0.1, frame, center=(0.0, 0.075, 0.02)))
            b.merge(cylinder(0.024, 0.024, 0.045, metal, 7, "z", (0.0, 0.077, 0.04)))
            front = 0.07
        else:
            slide = 0.2 if era != "scifi" else 0.17
            moves.merge(box(0.032, 0.04, slide, frame, center=(0.0, 0.074, 0.05)))
            if act is not None:                          # (what it slides on)
                b.merge(box(0.024, 0.03, slide - 0.01, metal, center=(0.0, 0.074, 0.05)))
            b.merge(box(0.034, 0.012, slide * 0.7, accent, center=(0.0, 0.058, 0.05)))
            front = 0.05 + slide / 2
            if era == "scifi":
                b.merge(sphere(0.03, frame, 4, 8, center=(0.0, 0.08, -0.02), stretch=(0.9, 1.0, 1.4)))
                b.merge(I.hoop(0.02, 0.006, look["strip"], 0.0, 10, "z", centre=(0.0, BORE, front)))
            if look["strip"]:
                moves.merge(box(0.034, 0.006, slide * 0.8, look["strip"], center=(0.0, 0.09, 0.05)))
        b.merge(box(0.012, 0.025, 0.04, frame, center=(0.0, 0.035, 0.04)))   # trigger guard
        b.merge(I.bar_z(r_bar, front - 0.02, front + length, metal, y=BORE))
        if era != "western":
            mag.merge(box(0.022, 0.1, 0.03, metal, center=(0.0, -0.025, -0.012)))
        _gem(b, w, (0.017, 0.0, -0.01), 0.008)
        _cell(b, w, (0.0, 0.1, -0.03), "z", 0.01, 0.05)
        _sight(b, w, 0.11, 0.06, frame)
        return b, mag
    # long guns: receiver, barrel, stock, magazine
    rec = {"smg": 0.26, "rifle": 0.34, "shotgun": 0.3, "sniper": 0.36}[role]
    rec_h = 0.075 if role != "smg" else 0.07
    b.merge(box(0.046, rec_h, rec, frame, center=(0.0, 0.08, 0.06)))
    b.merge(box(0.048, 0.014, rec * 0.6, accent, center=(0.0, 0.06, 0.06)))
    if look["strip"]:
        b.merge(box(0.048, 0.006, rec * 0.8, look["strip"], center=(0.0, 0.1, 0.06)))
    front = 0.06 + rec / 2
    if role == "shotgun" and era == "fantasy":   # a blunderbuss: a flared bell on a wooden stock
        b.merge(cylinder(0.018, 0.045, length, metal, 8, "z", (0.0, BORE, front + length / 2)))
        b.merge(box(0.042, 0.035, length * 0.8, wood, center=(0.0, 0.06, front + length * 0.4)))
    else:
        twin = parts.get("barrel") == "twin"
        for x in ((-0.014, 0.014) if twin else (0.0,)):
            b.merge(I.bar_z(r_bar, front - 0.02, front + length, metal, y=BORE, x=x, sides=7))
        if parts.get("barrel") == "ported":
            for k in range(3):
                b.merge(cylinder(r_bar * 1.5, r_bar * 1.5, 0.012, frame, 7, "z",
                                 (0.0, BORE, front + length - 0.03 - k * 0.03)))
        if role == "shotgun":  # the pump under the barrel
            b.merge(I.bar_z(0.012, front - 0.02, front + length * 0.8, metal, y=BORE - 0.035))
            moves.merge(box(0.04, 0.035, 0.12, wood, center=(0.0, BORE - 0.035, front + length * 0.35)))
        elif era == "scifi":
            for k in range(3):
                b.merge(I.hoop(r_bar + 0.008, 0.005, look["strip"], 0.0, 8, "z",
                               centre=(0.0, BORE, front + length * (0.3 + 0.25 * k))))
        elif role != "smg":  # a handguard
            b.merge(box(0.044, 0.04, min(0.3, length * 0.7), wood if era == "western" else frame,
                        center=(0.0, BORE - 0.01, front + min(0.3, length * 0.7) / 2)))
    if act is not None and role != "shotgun":            # a handle to pull, on the other hand's side
        act.merge(box(0.03, 0.01, 0.012, metal, center=(0.036, 0.1, 0.06)))
        act.merge(sphere(0.009, metal, 4, 6, center=(0.054, 0.1, 0.06)))
    # the stock
    stock = parts.get("stock", "standard")
    s_len = {"smg": 0.18, "rifle": 0.3, "shotgun": 0.32, "sniper": 0.34}[role]
    back = 0.06 - rec / 2
    if stock == "light" or (role == "smg" and stock != "padded"):
        b.merge(I.bar_z(0.007, back - s_len, back, metal, y=0.1))
        b.merge(I.bar_z(0.007, back - s_len, back, metal, y=0.03))
        b.merge(box(0.03, 0.09, 0.02, metal, center=(0.0, 0.065, back - s_len)))
    else:
        b.merge(box(0.042, 0.09, s_len, wood, center=(0.0, 0.055, back - s_len / 2), top=(1.0, 0.85)))
        if stock == "padded":
            b.merge(box(0.046, 0.1, 0.025, "rubber", center=(0.0, 0.055, back - s_len - 0.01)))
    # the magazine (shotguns and old guns load by hand)
    m_kind = parts.get("magazine", "standard")
    if role in ("smg", "rifle", "sniper") and era not in ("fantasy",) and not (era == "western" and role != "smg"):
        mz = 0.12 if role != "smg" else 0.14
        if m_kind == "drum":
            mag.merge(cylinder(0.055, 0.055, 0.04, metal, 10, "x", (0.0, -0.01, mz)))
        else:
            h = {"extended": 0.17, "quick": 0.1}.get(m_kind, 0.13)
            mag.merge(box(0.026, h, 0.045, metal, center=(0.0, 0.05 - h / 2, mz), shift=(0.0, 0.02)))
            if m_kind == "quick":
                mag.merge(box(0.03, 0.012, 0.02, accent, center=(0.0, 0.05 - h, mz)))
    if role == "sniper" and parts.get("sight") != "scope":
        _scope(b, rec, frame)
    _sight(b, w, 0.12, 0.06, frame)
    _gem(b, w, (0.024, 0.08, 0.06 - rec * 0.3), 0.01)
    _cell(b, w, (0.026, 0.08, 0.06 + rec * 0.25), "z", 0.014, 0.07)
    return b, mag


def _scope(b, length, frame, y=0.145, r=0.02):
    b.merge(cylinder(r, r, length * 0.7, frame, 8, "z", (0.0, y, 0.06)))
    b.merge(cylinder(r * 1.3, r * 1.3, 0.03, frame, 8, "z", (0.0, y, 0.06 + length * 0.35)))
    b.merge(cylinder(r * 0.95, r * 0.95, 0.004, "glass", 8, "z", (0.0, y, 0.06 + length * 0.37)))
    b.merge(box(0.012, y - 0.1, 0.02, frame, center=(0.0, (y + 0.1) / 2 - 0.005, 0.06)))


def _sight(b, w, y, z, frame):
    sight = w["parts"].get("sight")
    if sight == "scope":
        if w["role"] == "pistol":
            _scope(b, 0.14, frame, 0.112, 0.012)
        else:
            _scope(b, 0.24, frame)
    elif sight == "reflex":
        b.merge(box(0.03, 0.006, 0.03, frame, center=(0.0, y, z)))
        b.merge(box(0.004, 0.03, 0.004, frame, center=(0.013, y + 0.015, z + 0.01)))
        b.merge(box(0.004, 0.03, 0.004, frame, center=(-0.013, y + 0.015, z + 0.01)))
        b.merge(box(0.026, 0.024, 0.002, "glass", center=(0.0, y + 0.016, z + 0.01)))


def _launcher(w, b, mag, frame, metal, accent):
    era = w["era"]
    if era == "western":   # a powder mortar: a short fat tube on a wooden stock
        b.merge(cylinder(0.05, 0.06, 0.42, "brass", 10, "z", (0.0, 0.14, 0.3)))
        b.merge(box(0.05, 0.07, 0.5, _wood(w), center=(0.0, 0.07, 0.0)))
        b.merge(I.hoop(0.062, 0.008, "iron", 0.0, 10, "z", centre=(0.0, 0.14, 0.48)))
    elif era == "cyber":   # a swarm pod: a box of tubes
        b.merge(box(0.12, 0.12, 0.6, frame, center=(0.0, 0.16, 0.3)))
        for k in range(4):
            x, y = (k % 2 - 0.5) * 0.055, 0.16 + (k // 2 - 0.5) * 0.055
            b.merge(cylinder(0.02, 0.02, 0.02, "panel_dark", 8, "z", (x, y, 0.605)))
        for x in (-0.063, 0.063):
            b.merge(box(0.004, 0.012, 0.5, ERA_LOOK["cyber"]["strip"], center=(x, 0.2, 0.3)))
    else:   # a tube with a front grip (sci-fi: coils that glow)
        r = 0.055 if era == "modern" else 0.065
        b.merge(cylinder(r, r, 1.0, frame, 10, "z", (0.0, 0.15, 0.3)))
        b.merge(cylinder(r * 1.2, r * 0.9, 0.12, frame, 10, "z", (0.0, 0.15, 0.83)))
        b.merge(box(0.03, 0.1, 0.04, frame, center=(0.0, 0.05, 0.35)))
        b.merge(box(0.03, 0.06, 0.08, accent, center=(0.0, 0.15 + r, 0.05)))
        if era == "scifi":
            for k in range(4):
                b.merge(I.hoop(r + 0.006, 0.008, "glow", 0.0, 10, "z", centre=(0.0, 0.15, 0.05 + 0.15 * k)))
        else:
            mag.merge(cylinder(0.04, 0.02, 0.2, "gunmetal", 8, "z", (0.0, 0.15, -0.27)))  # the rocket, loaded
    _sight(b, w, 0.23, 0.1, frame)
    _gem(b, w, (0.06, 0.15, 0.0), 0.012)
    _cell(b, w, (0.07, 0.12, 0.25), "z", 0.018, 0.1)
    return b, mag


# --------------------------------------------------------------------------- bows, crossbows and the rest

def _bow(w, half):
    b = Mesh()
    wood = _wood(w) if w["era"] != "tribal" else "wood_light"
    stave, lo, hi = I._stave(half, 0.16, 0.022 * (1.15 if w["parts"].get("barrel") == "heavy" else 1.0), wood)
    b.merge(stave)
    b.merge(I.tube([lo, hi], 0.003, "cloth_white", 3))
    b.merge(I.rod(0.027, 0.027, -0.07, 0.07, _accent(w), 6))
    if w["era"] == "tribal":  # bone tips and a feather tuft
        for end in (lo, hi):
            b.merge(sphere(0.015, "bone", 3, 5, center=end))
        b.merge(box(0.004, 0.06, 0.03, "feathers", center=(0.0, -0.1, -0.03)))
    else:
        b.merge(I.rod(0.024, 0.024, 0.07, 0.1, "brass", 6))
    _gem(b, w, (0.0, 0.0, 0.03), 0.01)
    _cell(b, w, (0.0, half * 0.5, -0.05), "y", 0.01, 0.05)
    return b


def _crossbow(w):
    b = Mesh()
    role = w["role"]
    size = {"pistol": 0.6, "smg": 1.0, "sniper": 1.3}.get(role, 1.0)
    wood, metal = _wood(w), "iron" if role != "sniper" else "steel"
    b.merge(box(0.05, 0.06, 0.65 * size, wood, center=(0.0, 0.07, 0.12 * size)))
    prod, lo, hi = I._stave(0.32 * size, 0.1 * size, 0.014 * size, metal)
    across = compose(translate(0.0, 0.08, 0.44 * size), rot_z(math.pi / 2))
    b.merge(prod.transformed(across))
    b.merge(I.tube([apply(across, lo), apply(across, hi)], 0.003, "cloth_white", 3))
    b.merge(box(0.03, 0.1, 0.04, wood, center=(0.0, 0.0, 0.0)))
    b.merge(box(0.052, 0.012, 0.2 * size, _accent(w), center=(0.0, 0.1, 0.1 * size)))
    if role == "smg":  # a repeating crossbow: the bolt box on top
        b.merge(box(0.05, 0.08, 0.2, wood, center=(0.0, 0.14, 0.2)))
        b.merge(box(0.012, 0.05, 0.012, "iron", center=(0.03, 0.12, 0.08)))
    if role == "sniper":  # an arbalest: a windlass at the back
        b.merge(cylinder(0.025, 0.025, 0.1, "iron", 8, "x", (0.0, 0.09, -0.22)))
        b.merge(box(0.12, 0.012, 0.012, "iron", center=(0.0, 0.09, -0.22)))
    _sight(b, w, 0.12, 0.05, "iron")
    _gem(b, w, (0.03, 0.07, 0.0), 0.01)
    _cell(b, w, (0.03, 0.07, 0.25 * size), "z", 0.012, 0.06)
    return b


def _blowgun(w):
    b = Mesh()
    length = 1.1 * {"long": 1.25, "short": 0.8}.get(w["parts"].get("barrel"), 1.0)
    b.merge(I.bar_z(0.014, -0.25, -0.25 + length, "wood_light", y=0.05, sides=6))
    b.merge(cylinder(0.02, 0.014, 0.05, "bone", 6, "z", (0.0, 0.05, -0.26)))
    for z in (0.0, 0.35):
        b.merge(cylinder(0.018, 0.018, 0.05, _accent(w), 6, "z", (0.0, 0.05, z)))
    b.merge(sphere(0.03, "leather", 3, 6, center=(0.0, -0.01, -0.02)))   # a dart pouch under the hand
    _gem(b, w, (0.0, 0.07, 0.35), 0.01)
    _cell(b, w, (0.0, 0.08, 0.15), "z", 0.01, 0.05)
    return b


def _spitter(w):
    """A gourd blowpipe that sprays seeds: a gourd at the back, a fan of short pipes ahead."""
    b = Mesh()
    b.merge(sphere(0.08, "wood_light", 4, 8, center=(0.0, 0.08, -0.08), stretch=(1.0, 1.0, 1.3)))
    for k in range(3):
        a = (k - 1) * 0.18
        pipe = I.bar_z(0.012, 0.0, 0.4, "wood_light", y=0.0, sides=5)
        b.merge(pipe.transformed(compose(translate(0.0, 0.08, 0.02), rot_y(a))))
    b.merge(cylinder(0.05, 0.05, 0.05, _accent(w), 8, "z", (0.0, 0.08, 0.02)))
    b.merge(box(0.03, 0.1, 0.04, "leather", center=(0.0, 0.0, 0.0)))
    _gem(b, w, (0.0, 0.16, -0.08), 0.012)
    _cell(b, w, (0.06, 0.08, -0.08), "y", 0.012, 0.06)
    return b


def _atlatl(w):
    """A spear-thrower: a grooved stick with a hook at the back, a javelin lying in it."""
    b = Mesh()
    b.merge(box(0.03, 0.025, 0.6, "dark_wood", center=(0.0, 0.05, 0.15)))
    b.merge(box(0.03, 0.05, 0.03, "bone", center=(0.0, 0.07, -0.14)))
    b.merge(box(0.03, 0.1, 0.04, _accent(w), center=(0.0, 0.0, 0.0)))
    b.merge(I.bar_z(0.008, -0.13, 1.1, "wood_light", y=0.08))
    b.merge(cylinder(0.018, 0.001, 0.09, "crystal" if w["rarity"] != "common" else "bone", 4, "z",
                     (0.0, 0.08, 1.14)))
    b.merge(box(0.002, 0.03, 0.08, "feathers", center=(0.0, 0.08, -0.08)))
    _gem(b, w, (0.0, 0.08, 0.4), 0.012)
    _cell(b, w, (0.0, 0.08, 1.0), "z", 0.012, 0.05)
    return b


def _staff(w):
    b = Mesh()
    top = 1.2
    b.merge(I.rod(0.018, 0.022, -0.6, top, _wood(w)))
    b.merge(cylinder(0.026, 0.026, 0.06, "trim_gold", 6, "y", (0.0, top - 0.1, 0.0)))
    el = w["stats"]["element"]
    b.merge(I.hoop(0.09, 0.014, "brass", 0.0, 10, "z", centre=(0.0, top + 0.1, 0.0)))
    b.merge(sphere(0.06, ELEMENT_GLOW[el["kind"]] if el else "fire", 4, 8, center=(0.0, top + 0.1, 0.0)))
    b.merge(I.rod(0.026, 0.026, 0.25, 0.32, _accent(w), 6))
    _gem(b, w, (0.0, top - 0.1, 0.03), 0.012)
    return b


# --------------------------------------------------------------------------- melee

def _melee(w):
    b = Mesh()
    era, parts, fam = w["era"], w["parts"], w["family"]
    longer = {"long": 1.25, "light": 0.9}.get(parts.get("blade"), 1.0)
    accent = _accent(w)
    if fam == "spear":
        top = 1.4 * longer
        b.merge(I.rod(0.018, 0.016, -0.5, top, "wood_light"))
        b.merge(I.edge_blade(top, top + 0.26, 0.07, 0.014, "crystal" if w["rarity"] in ("epic", "legendary")
                             else "rock", tip=0.5))
        b.merge(cylinder(0.022, 0.022, 0.07, "rope", 6, "y", (0.0, top - 0.02, 0.0)))
        b.merge(cylinder(0.022, 0.022, 0.12, accent, 6, "y", (0.0, 0.0, 0.0)))
        _gem(b, w, (0.0, top - 0.08, 0.02), 0.01)
        _cell(b, w, (0.0, top - 0.15, 0.0), "y", 0.02, 0.05)
        return b
    if fam == "sword":
        rng = I.rng_for("gear-hilt", w["seed"])
        y0 = I._hilt(b, rng, 0.15, 0.2, "steel" if w["rarity"] != "legendary" else "gold", "leather_dark")
        b.merge(I.edge_blade(y0, y0 + 0.75 * longer, 0.05 * (1.2 if parts.get("blade") == "weighted" else 1.0),
                             0.012, "blade", tip=0.12))
        b.merge(cylinder(0.019, 0.019, 0.05, accent, 6, "y", (0.0, 0.0, 0.0)))
        _gem(b, w, (0.0, y0 - 0.01, 0.02), 0.011)
        _cell(b, w, (0.0, y0 + 0.2, 0.0), "y", 0.008, 0.25)
        return b
    if era == "western":   # a hatchet
        top = 0.5 * longer
        b.merge(I.rod(0.019, 0.017, -0.15, top, _wood(w)))
        bit = [(0.02, top - 0.02), (0.02, top - 0.09), (0.12, top - 0.12), (0.14, top - 0.04), (0.12, top + 0.05)]
        b.merge(extrude(bit, 0.012, "blade"))
        b.merge(box(0.045, 0.09, 0.05, "iron", center=(0.0, top - 0.05, 0.0)))
        b.merge(cylinder(0.021, 0.021, 0.05, accent, 6, "y", (0.0, -0.08, 0.0)))
        _gem(b, w, (0.0, top - 0.05, -0.03), 0.01)
        _cell(b, w, (0.0, top - 0.25, 0.0), "y", 0.02, 0.06)
        return b
    grip_mat = {"modern": "polymer", "cyber": "carbon", "scifi": "panel_dark"}.get(era, "leather")
    b.merge(I.rod(0.018, 0.018, -0.12, 0.12, grip_mat, 8))
    b.merge(cylinder(0.022, 0.022, 0.04, accent, 8, "y", (0.0, -0.1, 0.0)))
    if era == "modern":   # a machete: a wide single edge
        b.merge(box(0.05, 0.02, 0.06, "gunmetal", center=(0.0, 0.13, 0.0)))
        b.merge(I.edge_blade(0.14, 0.14 + 0.55 * longer, 0.07, 0.008, "steel", tip=0.25, back=0.012))
    elif era == "cyber":  # a mono-blade: thin, its edge alight
        b.merge(cylinder(0.04, 0.04, 0.012, "chrome", 8, "y", (0.0, 0.13, 0.0)))
        b.merge(I.edge_blade(0.136, 0.136 + 0.75 * longer, 0.03, 0.007, "steel", tip=0.08, curve=0.03, back=0.006))
        b.merge(I.edge_blade(0.14, 0.13 + 0.74 * longer, 0.006, 0.008, "blade_glow", tip=0.08, curve=0.03))
    else:                 # an energy blade: an emitter, the blade light itself
        el = w["stats"]["element"]
        b.merge(I.rod(0.024, 0.024, 0.12, 0.16, "chrome", 8))
        b.merge(I.edge_blade(0.16, 0.16 + 0.8 * longer, 0.035, 0.012,
                             ELEMENT_GLOW[el["kind"]] if el else "blade_glow", tip=0.06))
    _gem(b, w, (0.0, 0.0, 0.02), 0.01)
    if era != "scifi":
        _cell(b, w, (0.0, 0.03, -0.022), "y", 0.008, 0.08)
    return b


# --------------------------------------------------------------------------- the asset

def scope(w):
    """The scope on a weapon, in its frame: (height, where its eyepiece is, where its front is, radius), or None."""
    role, has = w["role"], w["parts"].get("sight") == "scope"
    if w["family"] not in ("gun", "crossbow") or role == "launcher":
        return None
    if not has and (role, w["family"]) != ("sniper", "gun"):
        return None
    if w["family"] == "gun" and role == "pistol":
        y, r, length = 0.112, 0.012, 0.14
    else:
        y, r, length = 0.145, 0.02, 0.24 if has else 0.36
    return y, 0.06 - length * 0.35, 0.06 + length * 0.37, r


def build(w, act=None):
    """The model for a gear.roll() dict. act: a Mesh to have what's moved to load it (a slide, a bolt's handle, a
    pump) apart from the model."""
    fam = w["family"]
    mag = Mesh()
    if fam == "gun":
        body, mag = _gun(w, act)
    elif fam in ("bow", "longbow"):
        body = _bow(w, 0.55 if fam == "bow" else 0.85)
    elif fam == "crossbow":
        body = _crossbow(w)
    elif fam == "blowgun":
        body = _blowgun(w)
    elif fam == "spitter":
        body = _spitter(w)
    elif fam == "atlatl":
        body = _atlatl(w)
    elif fam == "staff":
        body = _staff(w)
    else:
        body = _melee(w)
    hold = ("bow" if fam in ("bow", "longbow") else "staff" if fam in ("staff", "spear") else
            "one_hand" if w["role"] == "melee" else "aim" if w["role"] == "pistol" else "rifle")
    m = I.model(f"gear_{w['role']}_{w['era']}_{w['seed']}", "weapon", hold=hold, weapon=w, family=fam,
                rarity=w["rarity"], colour=list(w["colour"]))
    m.add("body", body)
    if mag.tris:
        m.add("mag", mag)
    I.grip(m)
    I.base_side(m, x=0.025)
    return m


def weapon(variant="pistol", seed=0, era="modern", rarity="rare", level=1):
    return build(G.roll(variant, era, level, rarity, seed))


PARAMS = {"era": Param("modern", doc="the weapon's era", choices=G.ERAS),
          "rarity": Param("rare", doc="its rarity (sets its power, element chance and colour)", choices=G.RARITIES),
          "level": Param(1, 1, 60, doc="its level (scales its damage)")}
register("gear", "weapon", weapon, G.ROLES, ("item", "weapon", "loot", "procedural"), LAYOUT, params=PARAMS,
         doc="a procedural loot weapon (procibattle.gear): its role in an era, rolled parts, maker, rarity, element")
