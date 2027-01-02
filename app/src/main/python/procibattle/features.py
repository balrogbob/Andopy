"""What a game built on procibattle.universe has in it, and what it leaves out. Everything's there unless it's switched
off, so a small story needn't have cities, races or things the size of a hill in it.

    u = Universe(1, plan={"off": ["cities", "racing"]})  # from the start: names from FEATURES
    u.allows("mechs")                          # whether it's there
    u.turn("caves", False)                     # later on. What you have already, you keep
    features.problems(["citys"])               # what's wrong with such a list, in lines

What's left out isn't sold, made, met or offered, and asking for it says so. Standard library only.
"""
FEATURES = {  # what: (its name, what goes with it)
    "cities": ("Cyber cities", "Great cities to live in, with their gangs, homes, shops and stories"),
    "cyber": ("Cybernetics and robots", "Implants, being made over altogether, robots for a crew, and those that turn"),
    "racing": ("Racing", "Tubes through asteroids and past stars, and tracks on the ground"),
    "demands": ("Your ship or your life", "Whoever's beating you asks for your ship, and lets you go for it"),
    "genome": ("Genome Corp's lost machines", "A hidden mech, two ships, a car and a station in each galaxy"),
    "prototypes": ("Prototype ships", "One of each class for each people, and the Reavers' colony ship"),
    "marauder": ("The Marauder", "The one ship that can storm a station from the inside"),
    "mechs": ("Mechs and tanks", "To buy, to steal and to meet, battlefields, and what a builder puts up"),
    "giants": ("Colossi", "Mechs as big as ships, what carries them, and bases made out of them"),
    "armour": ("Power armour", "To wear on foot"),
    "bombardment": ("Fire from above", "Ships over a planet firing at its ground, yours and theirs"),
    "craters": ("Craters", "Blasts and falls that leave a hole"),
    "caves": ("Caves and digging", "What's under the ground, and holes of your own"),
    "taming": ("Taming creatures", "Food for the wild ones, and pets"),
    "boarding": ("Boarding", "Marines sent over to ships and stations, with you or without"),
    "building": ("Stations of your own", "Construction ships that build, and the yards that come of it"),
    "outworks": ("Satellites, mines and platforms", "The small things a construction ship puts out"),
    "research": ("Research and ship design", "Technologies, plans, ships taken apart, and hulls of your own"),
    "realm": ("A people of your own", "Declaring one, taking systems, allies and wars"),
    "mercenaries": ("Ships for hire", "Pilots with a ship of their own, by the half hour"),
    "drones": ("Drones", "For the bays of ships that have them"),
    "works": ("Working ships", "Each people's own miners, freighters, salvagers and pocket carriers"),
    "police": ("Police", "Carriers on patrol, crimes and fines"),
    "bases": ("Bases on the ground", "Walls, machines and beds of your own on a planet"),
    "hollow": ("The hollow "
               "world", "One world in each galaxy that somebody built: its inside, its lance, and moving it"),
    "grey": ("The grey", "Who come for the hollow world once it's awake"),
    "prometheus": ("The Prometheus", "The one ship that's to be had for beating the grey"),
    "clans": ("Pirate clans", "Reavers with homes, that grow, build bases in asteroids and can be wiped out"),
    "radar": ("Radar", "What's about, round your ship and boxed on the glass"),
}
# (have one of their own)
FLAGS = {"cyber": "cyber", "racing": "racing", "genome": "genome", "prototypes": "prototypes"}
SAYS = {  # why something can't be done, when it's been left out
    "building": "Nobody builds stations here", "outworks": "Nobody makes those here",
    "realm": "The peoples there are will do", "research": "Nobody here would know how",
    "giants": "Nothing here is as big as that", "bases": "Nobody settles this ground",
    "mechs": "Nothing here is built like that", "boarding": "Nobody goes aboard uninvited here",
}


class Switches:
    """What a Universe has of it."""

    def allows(self, what):
        """Whether something of FEATURES is in this game."""
        if what not in FEATURES:
            raise KeyError(f"there's no feature {what!r}: use one of {', '.join(FEATURES)}")
        return not hasattr(self, "you") or what not in self.you.more.get("off", ())

    def turn(self, what, on=True):
        """Puts something of FEATURES in, or leaves it out from now on."""
        was = self.allows(what)
        off = [k for k in self.you.more.get("off", ()) if k != what] + [what] * (not on)
        if off:
            self.you.more["off"] = off
        else:
            self.you.more.pop("off", None)
        if what in FLAGS and (was != bool(on) or not on):
            self._flag(what, bool(on))

    def _flag(self, what, on):
        from . import cybernetics
        if what == "cyber":
            cybernetics.settings(self)["on"] = on
        elif what == "racing":
            self.racing()["on"] = on
        elif what == "prototypes":
            self._rare()["on"] = on
        else:
            self.you.more.setdefault("genome", {})["on"] = on


def problems(off):
    """What's wrong with a list of what to leave out."""
    if isinstance(off, str) or not isinstance(off, (list, tuple, set)):
        return ["off should be a list of features"]
    return [f"there's no feature called {k!r} to leave out" for k in off if k not in FEATURES]


__all__ = ["FEATURES", "SAYS", "Switches", "problems"]
