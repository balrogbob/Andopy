"""Crowds: who is about in a town, a station, a school or a frontier street,
picked from the characters kits (figure ages, everyday clothes, trades).

    from procibattle import people
    for p in people.crowd(12, seed=3, setting="station", weather="rain"):
        model = people.build(p)                 # an ordinary character
        clips = people.clips(p)[p["clip"]]      # what they are doing while they stand about

Every person is a plain dict, JSON-ready: "asset", "variant", "seed" and
"params" for registry.build, the "age" they come out at, a "clip" that suits
them (and that they have), "group" (those with the same number are out
together: a parent and children, friends) and "walks" (False for the few who
stay put). Groups of a family share a skin tone.

SETTINGS lists the places; WEATHERS dresses people for "clear", "hot",
"rain" or "snow" in today's settings. `young` and `old` change the share of
children and of elders (0 to 1). Nobody in a crowd is armed.

Standard library only.
"""

import random

from . import atlas, registry
from .kits import characters

WEATHERS = ("clear", "hot", "rain", "snow")

_TODAY = ["everyday/tshirt", "everyday/hoodie", "everyday/denim_jacket", "everyday/leather_jacket",
          "everyday/smart_casual",
          "everyday/blouse_and_skirt", "everyday/summer_dress", "everyday/cardigan", "everyday/dungarees",
          "everyday/headscarf", "everyday/turban", "everyday/shopper", "everyday/wheelchair", "everyday/white_cane",
          "everyday/prosthetic_arm", "everyday/student"]
_KIDS = ["children/playground", "children/stripes", "children/dungarees", "children/hoodie", "children/summer_dress",
         "children/wheelchair", "children/toddler", "children/teenager"]
_OLD = ["elders/cardigan", "elders/walking_stick", "elders/walking_frame", "elders/housecoat", "elders/best_suit",
        "elders/active", "elders/wheelchair"]

# setting: (grown-ups, children, elders, share of children, share of elders); everyone is "kit/variant"
SETTINGS = {
    "town": (_TODAY + ["everyday/courier", "everyday/barista", "everyday/cyclist"], _KIDS, _OLD, 0.2, 0.18),
    "station": (_TODAY + ["everyday/commuter", "everyday/commuter", "everyday/suit", "everyday/hiker", "modern/office"],
                _KIDS, _OLD + ["elders/overcoat"], 0.16, 0.18),
    "office": (["everyday/suit", "everyday/smart_casual", "everyday/commuter", "everyday/cardigan",
                "everyday/headscarf",
                "everyday/turban", "everyday/wheelchair", "everyday/blouse_and_skirt", "modern/office"], [],
                ["elders/best_suit"],
               0.0, 0.06),
    "park": (["everyday/tshirt", "everyday/summer_dress", "everyday/gym", "everyday/cyclist", "everyday/dungarees",
              "everyday/hiker", "everyday/prosthetic_leg", "everyday/wheelchair", "everyday/headscarf"],
             _KIDS + ["children/footballer"], _OLD, 0.35, 0.2),
    "beach": (["everyday/beach", "everyday/beach", "everyday/summer_dress", "everyday/tshirt"],
              ["children/stripes", "children/summer_dress", "children/toddler"], ["elders/active", "elders/angler"],
              0.3, 0.12),
    "school": (["everyday/teacher", "everyday/teacher", "everyday/smart_casual"],
               ["children/schoolchild"] * 4 + ["children/wheelchair", "children/hoodie", "children/playground"],
               ["elders/cardigan"], 0.85, 0.02),
    "gym": (["everyday/gym", "everyday/gym", "everyday/tracksuit", "everyday/wheelchair_athlete",
             "everyday/prosthetic_leg"],
            [], ["elders/active"], 0.0, 0.12),
    "festival": (["everyday/festival", "everyday/festival", "everyday/tshirt", "everyday/dungarees",
                  "everyday/denim_jacket",
                  "everyday/wheelchair"], ["children/teenager", "children/stripes"], ["elders/active"], 0.12, 0.06),
    "party": (["everyday/evening_dress", "everyday/dinner_jacket", "everyday/suit", "everyday/headscarf"],
              ["children/party"],
              ["elders/best_suit"], 0.1, 0.12),
    "garden": (["everyday/dungarees", "everyday/summer_dress", "everyday/cardigan", "everyday/tshirt"],
               ["children/raincoat", "children/dungarees", "children/toddler"],
               ["elders/gardener", "elders/gardener"] + _OLD,
               0.2, 0.4),
    "farm": (["farm/farmer", "farm/farmer", "farm/driver", "farm/farm_mechanic", "farm/dairy_worker", "farm/shepherd",
              "farm/picker", "farm/agronomist", "farm/beekeeper"], ["children/dungarees", "children/raincoat"],
             ["elders/gardener", "elders/walking_stick"], 0.08, 0.12),
    "undersea": (["undersea/crew", "undersea/crew", "undersea/engineer", "undersea/marine_scientist",
                  "undersea/sub_pilot", "undersea/commander", "undersea/cook", "undersea/diver"], [], [], 0.0, 0.0),
    "village": (["fantasy/peasant", "fantasy/peasant", "fantasy/merchant", "fantasy/farmer", "fantasy/blacksmith"],
                ["children/village"], ["elders/village_elder"], 0.25, 0.18),
    "frontier": (["western/townsfolk", "western/townsfolk", "western/rancher"], ["children/frontier"],
                 ["elders/frontier"],
                 0.18, 0.15),
    "neon": (["cyber/punk", "cyber/netrunner", "cyber/corpo", "cyber/medtech"], ["children/neon_city"],
             ["elders/active"],
             0.1, 0.08),
}
# what those in today's clothes change into: (grown-ups, children, elders)
_DRESSED = {
    "hot": (["everyday/tshirt", "everyday/beach", "everyday/summer_dress", "everyday/dungarees", "everyday/festival",
             "everyday/headscarf"], ["children/stripes", "children/summer_dress", "children/playground"],
            ["elders/active", "elders/housecoat"]),
    "rain": (["everyday/raincoat", "everyday/raincoat", "everyday/winter_coat", "everyday/commuter"],
             ["children/raincoat"],
             ["elders/overcoat"]),
    "snow": (["everyday/winter_coat", "everyday/puffer_jacket"], ["children/snow_day"], ["elders/overcoat"]),
}
_INDOORS = {"office", "gym", "party", "undersea"}       # the weather stays outside
_CHATTY = ["talk", "talk", "wave", "clap", "shrug", "think", "point", "cheer"]
_ALONE = ["idle", "idle", "read", "phone", "think", "idle"]
_YOUNG = ["skip", "cheer", "wave", "dance", "idle", "clap"]
_NEVER = {"walk", "run", "attack", "hit", "die", "sit", "sit_talk"}


def _pick_who(rng, setting, weather, band):
    pool = SETTINGS[setting][band]
    who = rng.choice(pool)
    if weather in _DRESSED and setting not in _INDOORS and who.split("/")[0] in ("everyday", "children", "elders") \
            and setting not in ("village", "frontier", "neon") \
            and "wheelchair" not in who and "walking" not in who and rng.random() < 0.8:
        who = rng.choice(_DRESSED[weather][band])
    return who


def _person(rng, who, group, style, skin, clips):
    kit, variant = who.split("/")
    seed = rng.randrange(10000)
    params = {"style": style, "armed": False}
    if skin:
        params["skin"] = skin
    age = characters.age_of(kit, variant, seed)
    have = set(characters.clip_names(kit, variant, age)) - _NEVER
    fits = [c for c in (_YOUNG if age in ("toddler", "child") else clips) if c in have] or ["idle"]
    return {"asset": f"characters/{kit}", "variant": variant, "seed": seed, "params": params, "age": age,
            "clip": rng.choice(fits), "group": group, "walks": rng.random() > 0.2}


def crowd(n, seed=0, setting="town", weather="clear", style="stylized", young=None, old=None):
    """n people out in a place, as dicts (see the module's notes)."""
    if setting not in SETTINGS:
        raise ValueError(f"unknown setting {setting!r}; choose from {', '.join(SETTINGS)}")
    if weather not in WEATHERS:
        raise ValueError(f"unknown weather {weather!r}; choose from {', '.join(WEATHERS)}")
    rng = random.Random(f"crowd:{setting}:{weather}:{seed}")
    _, kids, elders, y, o = SETTINGS[setting]
    young = (y if young is None else young) if kids else 0.0
    old = (o if old is None else old) if elders else 0.0
    skins = list(atlas.SKINS)
    out, group = [], 0
    while len(out) < n:
        left, r = n - len(out), rng.random()
        if young > 0.0 and left > 1 and r < young:          # a grown-up (or a grandparent) with children, one tone
            skin = rng.choice(skins)
            band = 2 if elders and rng.random() < 0.3 else 0
            family = [_pick_who(rng, setting, weather, band)]
            few = max(1, round(young * 6)) if setting == "school" else rng.choice((1, 1, 2, 2, 3))
            family += [_pick_who(rng, setting, weather, 1) for _ in range(min(left - 1, few))]
            out += [_person(rng, who, group, style, skin, _CHATTY) for who in family]
        elif r < young + old:
            out.append(_person(rng, _pick_who(rng, setting, weather, 2), group, style, None, _ALONE))
        elif left > 1 and rng.random() < 0.35:              # friends
            for _ in range(min(left, rng.choice((2, 2, 3)))):
                out.append(_person(rng, _pick_who(rng, setting, weather, 0), group, style, None, _CHATTY))
        else:
            out.append(_person(rng, _pick_who(rng, setting, weather, 0), group, style, None, _ALONE))
        group += 1
    return out


def build(person):
    """The model of one of a crowd."""
    return registry.build(person["asset"], person["variant"], person["seed"], **person["params"])


def clips(person):
    """All the clips of one of a crowd; person["clip"] is one of them."""
    return registry.get(person["asset"]).clips(person["variant"], person["seed"], **person["params"])
