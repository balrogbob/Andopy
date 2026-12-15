"""Settlements of the intelligent races: what their buildings look like in
each era, and how a procibattle.region lays out their towns.

Each race (procibattle.space.RACES: furrian, horror, cybernetic, robotic,
humanoid) builds in its own way, and differently as it comes along
(procibattle.civ.ERAS: tribal, modern, scifi, space):

  furrian     hide tents, log longhouses and thatched huts; timber and
              plaster houses under tiled roofs; white domes and round towers
              ringed with light
  horror      membrane pods over bone ribs, eye clusters; grown chitin
              houses; black biomechanical spires seeping ichor
  cybernetic  scrap shacks lashed with cable; industrial blocks with pipes
              and flesh vats; plated towers with grafted pods and optics
  robotic     cairns of stacked blocks; stacked modules; lattice towers
              hung with solar panels
  humanoid    stone roundhouses under thatch; whitewashed houses with arches
              and gold domes; pale crescent towers trimmed in gold

The kit (kits/settlement.py) builds them: settlement/building (dwelling,
hall, workshop, granary, shrine, tower, market, temple, landmark, port) and
settlement/prop, each with params race and era.

    region.generate("humanoid", era="tribal", race="humanoid", seed=2)
    settlement.footprint("tower", {"race": "robotic", "era": "space", "floors": 12})
    settlement.residents(r, world=0)      # the townsfolk of a region's settlements

Standard library only (residents() needs numpy, through the region).
"""

import math
import random

RACES = ["furrian", "horror", "cybernetic", "robotic", "humanoid"]
ERAS = ["tribal", "modern", "scifi", "space"]
REGION_ERA = {"tribal": "medieval", "modern": "modern", "scifi": "cyber", "space": "cyber"}  # roads, fields
KINDS = ["dwelling", "hall", "workshop", "granary", "shrine", "tower", "market", "temple", "landmark", "port"]
PROPS = ["lamp", "well", "totem", "stall", "crates", "fire_pit", "banner", "fence"]
STOREY = 3.2
MARGIN = 1.6     # metres round a building's body its trim, pods and steps may take

# ---------------------------------------------------------------------------- architecture
# Per race and era: materials (wall, roof, trim, glow, door, window, base) and,
# per kind, (shape, width, depth, floors lo, floors hi). Shapes (kits/settlement.py):
# tent, hut (round walls, a cone roof), house (a gable roof), flat (a flat roof),
# dome, tower, pod (an egg), spire, stack (offset blocks), pavilion (posts and a
# canopy), monument, pad (a landing pad and its control tower).
# ornaments: what each race hangs on its buildings.

_FUR_T = dict(wall="logs", roof="thatch", trim="dark_wood", glow=None, door="door_plank", window=None,
              base="fieldstone", tent="hide_brown", ornaments=["banners", "hide_flaps"],
              kinds=dict(dwelling=("tent", 6, 6, 1, 1), hall=("house", 16, 8, 1, 1), workshop=("hut", 8, 8, 1, 1),
                         granary=("hut", 5, 5, 1, 1), shrine=("hut", 7, 7, 1, 1), tower=("tower", 5, 5, 2, 3),
                         market=("pavilion", 10, 8, 1, 1), temple=("house", 18, 12, 1, 1),
                         landmark=("monument", 6, 6, 1, 1)))
_FUR_M = dict(wall="plaster", roof="roof_tile", trim="dark_wood", glow=None, door="door_plank",
              window="house_window", base="fieldstone", ornaments=["chimney", "shutters"],
              kinds=dict(dwelling=("house", 9, 8, 1, 2), hall=("house", 18, 12, 2, 2), workshop=("house", 10, 9, 1, 1),
                         granary=("hut", 6, 6, 2, 2), shrine=("dome", 9, 9, 1, 1), tower=("flat", 12, 12, 3, 6),
                         market=("pavilion", 12, 9, 1, 1), temple=("dome", 18, 18, 2, 2),
                         landmark=("monument", 8, 8, 1, 1)))
_FUR_S = dict(wall="armour_white", roof="hull_light", trim="chrome", glow="energy_blue", door="hab_door",
              window="window_lights", base="concrete", ornaments=["rings", "antenna"],
              kinds=dict(dwelling=("dome", 10, 10, 1, 1), hall=("dome", 20, 20, 2, 2), workshop=("dome", 12, 12, 1, 1),
                         granary=("tower", 6, 6, 2, 3), shrine=("dome", 10, 10, 1, 1), tower=("tower", 12, 12, 6, 16),
                         market=("pavilion", 14, 10, 1, 1), temple=("dome", 22, 22, 3, 3),
                         landmark=("spire", 8, 8, 10, 14), port=("pad", 30, 30, 1, 1)))
_HOR_T = dict(wall="membrane_dark", roof="membrane", trim="biomech_bone", glow="ichor_green", door="maw",
              window=None, base="obsidian", tent="membrane_dark", ornaments=["ribs", "eyes"],
              kinds=dict(dwelling=("pod", 7, 7, 1, 1), hall=("pod", 16, 9, 1, 1), workshop=("pod", 9, 8, 1, 1),
                         granary=("pod", 5, 5, 1, 1), shrine=("spire", 6, 6, 2, 3), tower=("spire", 6, 6, 3, 4),
                         market=("pavilion", 10, 8, 1, 1), temple=("pod", 18, 14, 2, 2),
                         landmark=("monument", 6, 6, 1, 1)))
_HOR_M = dict(wall="ribbed_tube", roof="biomech_black", trim="biomech_bone", glow="ichor_green", door="maw",
              window="window_lights", base="obsidian", ornaments=["ribs", "eyes"],
              kinds=dict(dwelling=("pod", 9, 9, 1, 2), hall=("pod", 18, 12, 2, 2), workshop=("pod", 10, 9, 1, 1),
                         granary=("pod", 6, 6, 2, 2), shrine=("spire", 7, 7, 3, 4), tower=("spire", 12, 12, 5, 9),
                         market=("pavilion", 12, 9, 1, 1), temple=("pod", 20, 16, 3, 3),
                         landmark=("monument", 8, 8, 1, 1)))
_HOR_S = dict(wall="biomech_black", roof="biomech_oil", trim="biomech_bone", glow="ichor_violet", door="maw",
              window="window_lights", base="obsidian", ornaments=["ribs", "eyes", "veins"],
              kinds=dict(dwelling=("pod", 10, 10, 2, 2), hall=("pod", 20, 14, 3, 3), workshop=("pod", 12, 10, 1, 2),
                         granary=("spire", 6, 6, 3, 4), shrine=("spire", 8, 8, 5, 6), tower=("spire", 14, 14, 8, 20),
                         market=("pavilion", 14, 10, 1, 1), temple=("pod", 24, 18, 4, 4),
                         landmark=("spire", 10, 10, 12, 16), port=("pad", 30, 30, 1, 1)))
_CYB_T = dict(wall="iron", roof="roof_metal", trim="gunmetal", glow="energy_red", door="door_plank",
              window=None, base="concrete", tent="canvas", ornaments=["cables", "pods"],
              kinds=dict(dwelling=("flat", 7, 6, 1, 1), hall=("flat", 14, 9, 1, 1), workshop=("flat", 9, 8, 1, 1),
                         granary=("hut", 5, 5, 1, 1), shrine=("monument", 5, 5, 1, 1), tower=("tower", 5, 5, 2, 3),
                         market=("pavilion", 10, 8, 1, 1), temple=("flat", 16, 12, 2, 2),
                         landmark=("monument", 7, 7, 1, 1)))
_CYB_M = dict(wall="concrete", roof="roof_metal", trim="cyber_plate", glow="energy_red", door="door_plank",
              window="house_window", base="concrete", ornaments=["pipes", "cables", "pods"],
              kinds=dict(dwelling=("flat", 9, 8, 1, 2), hall=("flat", 18, 12, 2, 3), workshop=("flat", 12, 10, 1, 2),
                         granary=("hut", 6, 6, 3, 3), shrine=("flat", 8, 8, 2, 2), tower=("flat", 12, 12, 4, 8),
                         market=("pavilion", 12, 9, 1, 1), temple=("flat", 18, 14, 3, 3),
                         landmark=("monument", 8, 8, 1, 1)))
_CYB_S = dict(wall="cyber_plate", roof="hull_dark", trim="circuit", glow="energy_red", door="hab_door",
              window="window_lights", base="concrete", ornaments=["pods", "cables", "optics"],
              kinds=dict(dwelling=("tower", 9, 9, 2, 3), hall=("flat", 20, 14, 3, 4), workshop=("flat", 12, 10, 2, 2),
                         granary=("tower", 6, 6, 3, 4), shrine=("tower", 8, 8, 3, 4), tower=("tower", 14, 14, 8, 22),
                         market=("pavilion", 14, 10, 1, 1), temple=("tower", 18, 18, 5, 6),
                         landmark=("spire", 9, 9, 12, 16), port=("pad", 30, 30, 1, 1)))
_ROB_T = dict(wall="rock_grey", roof="rock_dark", trim="iron", glow="energy_green", door="door_plank",
              window=None, base="rock_dark", tent="canvas", ornaments=["notches"],
              kinds=dict(dwelling=("stack", 7, 7, 1, 2), hall=("stack", 14, 10, 1, 2), workshop=("stack", 9, 8, 1, 1),
                         granary=("stack", 5, 5, 1, 2), shrine=("monument", 5, 5, 1, 1), tower=("stack", 6, 6, 3, 4),
                         market=("pavilion", 10, 8, 1, 1), temple=("stack", 16, 14, 2, 3),
                         landmark=("monument", 7, 7, 1, 1)))
_ROB_M = dict(wall="robo_white", roof="robo_black", trim="robo_yellow", glow="energy_green", door="hab_door",
              window="window_lights", base="concrete", ornaments=["lattice", "solar"],
              kinds=dict(dwelling=("stack", 9, 9, 2, 3), hall=("stack", 18, 12, 2, 3), workshop=("stack", 12, 10, 1, 2),
                         granary=("tower", 6, 6, 3, 3), shrine=("stack", 8, 8, 2, 3), tower=("stack", 12, 12, 5, 9),
                         market=("pavilion", 12, 9, 1, 1), temple=("stack", 18, 16, 3, 4),
                         landmark=("monument", 8, 8, 1, 1)))
_ROB_S = dict(wall="robo_white", roof="hull_grey", trim="robo_black", glow="energy_green", door="hab_door",
              window="window_lights", base="concrete", ornaments=["lattice", "solar", "antenna"],
              kinds=dict(dwelling=("stack", 10, 10, 3, 4), hall=("stack", 20, 14, 3, 4),
                         workshop=("stack", 12, 10, 2, 2),
                         granary=("tower", 6, 6, 4, 5), shrine=("tower", 8, 8, 4, 5), tower=("tower", 14, 14, 8, 22),
                         market=("pavilion", 14, 10, 1, 1), temple=("stack", 22, 18, 4, 5),
                         landmark=("spire", 9, 9, 12, 16), port=("pad", 30, 30, 1, 1)))
_HUM_T = dict(wall="fieldstone", roof="thatch", trim="wood_light", glow=None, door="door_plank", window=None,
              base="fieldstone", tent="hide_ochre", ornaments=["banners"],
              kinds=dict(dwelling=("hut", 7, 7, 1, 1), hall=("house", 16, 9, 1, 1), workshop=("hut", 8, 8, 1, 1),
                         granary=("hut", 5, 5, 1, 1), shrine=("monument", 6, 6, 1, 1), tower=("tower", 5, 5, 2, 3),
                         market=("pavilion", 10, 8, 1, 1), temple=("house", 18, 12, 2, 2),
                         landmark=("monument", 7, 7, 1, 1)))
_HUM_M = dict(wall="plaster", roof="plaster", trim="gold", glow=None, door="door_plank", window="house_window",
              base="ashlar", ornaments=["arches", "crescent"],
              kinds=dict(dwelling=("flat", 9, 8, 1, 2), hall=("flat", 18, 12, 2, 2), workshop=("flat", 10, 9, 1, 1),
                         granary=("hut", 6, 6, 2, 2), shrine=("dome", 9, 9, 1, 1), tower=("tower", 8, 8, 4, 6),
                         market=("pavilion", 12, 9, 1, 1), temple=("dome", 20, 20, 2, 2),
                         landmark=("monument", 8, 8, 1, 1)))
_HUM_S = dict(wall="armour_white", roof="hull_light", trim="gold", glow="energy_violet", door="hab_door",
              window="window_lights", base="ashlar", ornaments=["crescent", "rings"],
              kinds=dict(dwelling=("dome", 10, 10, 1, 1), hall=("dome", 20, 20, 2, 2), workshop=("flat", 12, 10, 1, 2),
                         granary=("tower", 6, 6, 3, 3), shrine=("dome", 10, 10, 1, 1), tower=("tower", 12, 12, 8, 20),
                         market=("pavilion", 14, 10, 1, 1), temple=("dome", 24, 24, 3, 3),
                         landmark=("spire", 9, 9, 12, 16), port=("pad", 30, 30, 1, 1)))


def _space(rec, scale=1.4):
    """The space era: the scifi era's look, its towers taller."""
    out = dict(rec, kinds=dict(rec["kinds"]))
    s, w, d, lo, hi = out["kinds"]["tower"]
    out["kinds"]["tower"] = (s, w, d, int(lo * scale), int(hi * scale))
    return out


ARCH = {
    "furrian": {"tribal": _FUR_T, "modern": _FUR_M, "scifi": _FUR_S, "space": _space(_FUR_S)},
    "horror": {"tribal": _HOR_T, "modern": _HOR_M, "scifi": _HOR_S, "space": _space(_HOR_S)},
    "cybernetic": {"tribal": _CYB_T, "modern": _CYB_M, "scifi": _CYB_S, "space": _space(_CYB_S)},
    "robotic": {"tribal": _ROB_T, "modern": _ROB_M, "scifi": _ROB_S, "space": _space(_ROB_S)},
    "humanoid": {"tribal": _HUM_T, "modern": _HUM_M, "scifi": _HUM_S, "space": _space(_HUM_S)},
}
NAME_STYLES = {"furrian": "flowing", "horror": "hard", "cybernetic": "clipped", "robotic": "clipped",
               "humanoid": "grand"}
FLORA = {  # what grows in their yards and parks: (asset, variants)
    "furrian": ("forest/tree", ["oak", "birch", "maple", "willow"]),
    "horror": ("horror/plant", ["vein_tree", "pod_cluster", "eye_stalk"]),
    "cybernetic": ("cybernetic/plant", ["wire_tree", "graft_tree", "lamp_pod"]),
    "robotic": ("robotic/plant", ["solar_tree", "dish_flower", "beacon"]),
    "humanoid": ("humanoid/plant", ["parasol_tree", "spiral_tree", "lantern_reed"]),
}


def check(race, era):
    if race not in ARCH:
        raise ValueError(f"unknown race {race!r}: use one of {RACES}")
    if era not in ERAS:
        raise ValueError(f"unknown era {era!r}: use one of {ERAS}")


def kinds(race, era):
    """The building kinds a race builds in an era (port only once it flies)."""
    check(race, era)
    return [k for k in KINDS if k in ARCH[race][era]["kinds"]]


def recipe(race, era, kind):
    """How a building is built: the materials and ornaments of the race in the
    era, and the kind's (shape, w, d, floors lo, hi)."""
    check(race, era)
    a = ARCH[race][era]
    if kind not in a["kinds"]:
        raise ValueError(f"{race} {era} builds no {kind!r}: use one of {kinds(race, era)}")
    out = {k: v for k, v in a.items() if k != "kinds"}
    out["shape"], out["w"], out["d"], out["lo"], out["hi"] = a["kinds"][kind]
    return out


def era_for(race, era, kind):
    """The era a kind is built in: era itself, or (a port before they fly) the first era that builds it."""
    check(race, era)
    if kind in ARCH[race][era]["kinds"]:
        return era
    for e in ERAS:
        if kind in ARCH[race][e]["kinds"]:
            return e
    raise ValueError(f"unknown settlement building {kind!r}: use one of {KINDS}")


def floors_for(rec, floors=0):
    return max(rec["lo"], min(rec["hi"], floors)) if floors else rec["lo"]


def footprint(kind, params=None):
    """(x0, z0, x1, z1) metres a settlement/building takes, front at +z: the most
    any seed builds."""
    params = params or {}
    race = params.get("race", "humanoid")
    rec = recipe(race, era_for(race, params.get("era", "tribal"), kind), kind)
    hw, hd = rec["w"] * 0.55 + MARGIN, rec["d"] * 0.55 + MARGIN
    return (-hw, -hd, hw, hd + 0.6)


# ---------------------------------------------------------------------------- towns (procibattle.region)

def _b(kind, weight, race, era, once=False, tall=None):
    def params(rng, room_w, room_d):
        p = {"race": race, "era": era}
        rec = recipe(race, era, kind)
        lo, hi = rec["lo"], rec["hi"]
        if tall is not None:
            lo, hi = max(lo, int(lo + (hi - lo) * tall[0])), max(lo, int(lo + (hi - lo) * tall[1]))
        p["floors"] = rng.randint(lo, hi)
        return p
    return {"asset": "settlement/building", "variant": kind, "weight": weight, "params": params, "once": once}


def catalogue(race, era):
    """region.CATALOGUE for a race in an era: role -> entries."""
    check(race, era)
    k = set(kinds(race, era))
    out = {"house": [_b("dwelling", 4, race, era), _b("granary", 1, race, era), _b("workshop", 1, race, era)],
           "main": [_b("market", 2, race, era), _b("workshop", 2, race, era), _b("dwelling", 2, race, era),
                    _b("hall", 1, race, era, once=True), _b("shrine", 1, race, era, once=True)]}
    if era == "tribal":
        out["main"].append(_b("tower", 0.5, race, era, once=True))
    else:
        out["main"].append(_b("tower", 1, race, era, tall=(0.0, 0.3)))
        out["downtown"] = [_b("tower", 4, race, era, tall=(0.3, 1.0)), _b("hall", 1, race, era),
                           _b("market", 1, race, era)]
        out["midtown"] = [_b("tower", 2, race, era, tall=(0.0, 0.5)), _b("dwelling", 2, race, era),
                          _b("workshop", 1, race, era)]
        out["terrace"] = [_b("dwelling", 3, race, era), _b("tower", 1, race, era, tall=(0.0, 0.2))]
    for role in out:
        out[role] = [e for e in out[role] if e["variant"] in k]
    out.setdefault("downtown", out["main"])
    out.setdefault("midtown", out["main"])
    out.setdefault("terrace", out["house"])
    return out


def landmarks(race, era, kind, rng):
    """The big sites of a race's town or city, most wanted first: (asset, variant, params)."""
    p = {"race": race, "era": era}
    rec = recipe(race, era, "temple")
    out = [("settlement/building", "temple", dict(p, floors=rec["hi"]))]
    if kind == "city":
        out.append(("settlement/building", "landmark", dict(p, floors=recipe(race, era, "landmark")["hi"])))
        out.append(("settlement/building", "hall", dict(p, floors=recipe(race, era, "hall")["hi"])))
    if "port" in kinds(race, era) and (kind == "city" or rng.random() < 0.6):
        out.insert(0, ("settlement/building", "port", dict(p, floors=1)))
    return out


def farm(race, era):
    """A farmstead's buildings, the house first: [(asset, variant, params)]."""
    p = {"race": race, "era": era}
    return [("settlement/building", "dwelling", p), ("settlement/building", "granary", p),
            ("settlement/building", "workshop", p), ("settlement/building", "granary", p)]


def prop(variant, race, era):
    return ("settlement/prop", variant, {"race": race, "era": era})


def flora(race, rng):
    asset, variants = FLORA[race]
    return asset, rng.choice(variants)


def counts(era, km2, density, rng):
    """How many settlements of each kind a race's region gets."""
    f = density * km2
    c = {"city": int(rng.random() < f / 5.0) + int(f / 9.0), "town": int(f / 2.2 + rng.random()),
         "village": int(f / 1.1 + rng.random()), "farm": int(f / 0.45 + rng.random())}
    if era == "tribal":   # villages and farms, a town at most
        c = {"city": 0, "town": min(1, c["town"]), "village": c["village"] + 1, "farm": c["farm"]}
    if not c["city"] + c["town"] + c["village"]:
        c["village"] = 1     # a small region still has its village
    return c


def place_name(race, rng):
    from .names import Names
    return Names(rng.randrange(1 << 30), NAME_STYLES[race]).place()


# ---------------------------------------------------------------------------- townsfolk

def residents(region, world=0, seed=0, density=1.0):
    """The people of a region's race settlements: [{"species", "name", "caste",
    "settlement", "model" (an alien/species ref), "pos", "yaw", "role"}]:
    folk in front of the buildings, traders at the markets, guards at the
    edges of towns. Empty for a region that is not a race's."""
    if not getattr(region, "race", None):
        return []
    from . import alien, civ
    race, era = region.race
    folk = [sp for sp in alien.roster(race, world, era=era) if sp.get("culture")]
    if not folk:
        return []
    rng = random.Random(f"residents-{race}-{era}-{world}-{region.seed}-{seed}")
    out = []
    for s in region.settlements:
        for p in s.lots:
            if not p["asset"].startswith("settlement/building") or rng.random() > 0.55 * density:
                continue
            sp = folk[0] if rng.random() < 0.8 else rng.choice(folk)
            variant = p["variant"]
            caste = ("worker" if variant in ("market", "workshop", "granary") else
                     "elder" if variant in ("shrine", "temple") else civ.pick_caste(rng))
            yaw = p["rot"][1]
            fx, fz = math.sin(yaw), math.cos(yaw)       # the building's front
            ex = p.get("extent") or [p["pos"][0] - 4, p["pos"][2] - 4, p["pos"][0] + 4, p["pos"][2] + 4]
            reach = max(ex[2] - ex[0], ex[3] - ex[1]) / 2 + 1.5
            x = p["pos"][0] + fx * reach + rng.uniform(-1.5, 1.5)
            z = p["pos"][2] + fz * reach + rng.uniform(-1.5, 1.5)
            out.append({"species": sp["id"], "name": sp["name"], "caste": caste, "settlement": s.name,
                        "model": alien.model_ref(sp, world, caste=caste),
                        "pos": [round(x, 2), round(s.level, 2), round(z, 2)],
                        "yaw": round(math.degrees(yaw) + 180 + rng.uniform(-40, 40), 1),
                        "role": "trader" if variant == "market" else "townsfolk"})
        if s.kind in ("town", "city"):   # guards where the roads come in
            for g in s.gates[:4]:
                x, z = region.cell_xz(*g)
                caste = "warrior"
                sp = folk[0]
                out.append({"species": sp["id"], "name": sp["name"], "caste": caste, "settlement": s.name,
                            "model": alien.model_ref(sp, world, caste=caste),
                            "pos": [round(x + 3.0, 2), round(s.level, 2), round(z, 2)],
                            "yaw": round(rng.uniform(0, 360), 1), "role": "guard"})
    return out
