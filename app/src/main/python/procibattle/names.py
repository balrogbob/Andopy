"""Names and short text: factions, maps, units, commanders, operations, briefings.

Standard library only. Invented words come from syllable "phonologies" (a
style), so one faction's names sound alike and different from another's.

    gen = Names(seed=4, style="hard")
    gen.faction()            # 'Krovag Directorate'
    gen.unit("tank", "heavy")   # 'KT-7 Bulwark'
    gen.briefing()           # a few sentences of mission text
"""

import random

STYLES = {
    # onsets, vowels, codas, typical syllables per word
    "hard": (["k", "kr", "g", "gr", "t", "tr", "d", "dr", "v", "z", "br", "st", "sk", "x"],
             ["a", "o", "u", "e", "ai"], ["k", "g", "r", "x", "th", "n", "z", "sk", "rd", ""], (2, 3)),
    "flowing": (["l", "m", "n", "s", "v", "el", "ar", "th", "f", "r", "sel", "y"],
                ["a", "e", "i", "ia", "ae", "io", "ou"], ["n", "l", "s", "r", "", "", "th"], (2, 3)),
    "clipped": (["b", "p", "t", "k", "d", "m", "n", "h"], ["a", "i", "o", "u"],
                ["", "", "n", "t", "k", "p"], (2, 3)),
    "grand": (["aur", "val", "cor", "mag", "ser", "tal", "or", "dom", "cass", "ven"],
              ["a", "e", "i", "o", "u", "ia"], ["s", "n", "x", "m", "r", "us", "on", "is"], (2, 2)),
    "frost": (["sk", "hj", "fr", "kj", "v", "br", "sv", "th", "r", "h"],
              ["a", "e", "o", "y", "ei", "au"], ["rn", "ld", "k", "r", "n", "st", "f", ""], (2, 3)),
}

POLITIES = ["Directorate", "Republic", "Dominion", "Union", "Compact", "Concord", "Hegemony", "League",
            "Federation", "Protectorate", "Collective", "Syndicate", "Mandate", "Commonwealth", "Accord"]
ORDERS = ["Covenant", "Legion", "Vanguard", "Front", "Guard", "Brotherhood", "Host", "Order", "Coalition",
          "Battalions", "Remnant", "Expedition", "Iron Corps", "Free Army"]
ADJECTIVES = ["Iron", "Crimson", "Silent", "Broken", "Golden", "Ashen", "Frozen", "Burning", "Hollow", "Grey",
              "Sundered", "Black", "Shattered", "Endless", "Pale", "Storm", "Copper", "Sunken", "Bitter", "Bright",
              "Last", "Scarlet", "Northern", "Thunder", "Steel", "Lonely", "Wild", "Red", "Twin", "Granite"]
NOUNS = ["Harvest", "Anvil", "Lantern", "Tempest", "Spear", "Horizon", "Citadel", "Ember", "Gambit", "Hammer",
         "Requiem", "Bastion", "Talon", "Dawn", "Rampart", "Viper", "Meridian", "Thunder", "Crown", "Tide",
         "Sentinel", "Avalanche", "Monsoon", "Compass", "Hydra", "Sabre", "Beacon", "Glacier", "Riptide"]
LANDFORMS = ["Ridge", "Pass", "Delta", "Basin", "Steppe", "Crossing", "Highlands", "Marsh", "Gorge", "Mesa",
             "Coast", "Fjord", "Plateau", "Valley", "Islands", "Dunes", "Wastes", "Canyon", "Lowlands", "Shelf",
             "Narrows", "Badlands", "Tundra", "Heights", "Bay", "Forest", "Flats", "Expanse"]
MAP_ADJ = ["Shattered", "Ashfall", "Frostbite", "Sunscorch", "Twin", "Broken", "Silent", "Copper", "Thornwood",
           "Saltwind", "Blackwater", "Highwind", "Ember", "Glass", "Bleak", "Verdant", "Rustwater", "Stormcrest"]

UNIT_NOUNS = {
    "tank": ["Warden", "Bulwark", "Hound", "Mastiff", "Rhino", "Juggernaut", "Badger", "Bison", "Ram", "Mammoth",
             "Grizzly", "Boar", "Paladin", "Bastion", "Wolverine", "Tortoise", "Goliath", "Ironclad"],
    "plane": ["Falcon", "Harrier", "Kestrel", "Swift", "Albatross", "Condor", "Raven", "Hornet", "Wasp",
              "Peregrine", "Shrike", "Gannet", "Stormcrow", "Osprey", "Vulture", "Sparrowhawk"],
    "boat": ["Marlin", "Barracuda", "Narwhal", "Orca", "Tarpon", "Pike", "Manta", "Leviathan", "Kraken",
             "Sturgeon", "Swordfish", "Grouper", "Moray", "Corsair", "Mariner", "Trident"],
    "soldier": ["Ranger", "Grenadier", "Rifleman", "Trooper", "Sapper", "Marksman", "Lancer", "Fusilier",
                "Pathfinder", "Guardsman", "Skirmisher", "Commando", "Picket", "Vanguard"],
    "building": ["Bastion", "Works", "Depot", "Foundry", "Outpost", "Station", "Yard", "Bunker", "Hall",
                 "Spire", "Keep", "Array", "Silo", "Forge"],
}
ROLE_WORDS = {
    "light": "Scout", "medium": "Battle", "heavy": "Assault", "artillery": "Siege", "apc": "Carrier",
    "fighter": "Interceptor", "prop": "Trainer", "bomber": "Bomber", "patrol": "Patrol", "destroyer": "Escort",
    "landing": "Lander", "submarine": "Hunter", "rifle": "Line", "rocket": "Anti-tank", "mg": "Support",
    "sniper": "Recon", "officer": "Command",
}
RANKS = ["Cmdr.", "Col.", "Gen.", "Maj.", "Capt.", "Adm.", "Marshal"]
CALLSIGNS = ["Viper", "Hammer", "Echo", "Raven", "Sabre", "Ghost", "Anvil", "Lancer", "Nomad", "Cobra",
             "Bulldog", "Zulu", "Talon", "Reaper", "Atlas", "Banshee", "Kodiak", "Mustang", "Warlock", "Jackal"]

OBJECTIVES = [
    "Destroy the {enemy} command centre before reinforcements arrive.",
    "Hold {place} for {minutes} minutes against the {enemy} counter-attack.",
    "Escort the convoy across {place} with at least {count} vehicles intact.",
    "Capture the {resource} fields north of {place} and build a refinery.",
    "Locate and rescue {commander}, last seen near {place}.",
    "Eliminate every {enemy} radar station within the operational area.",
    "Establish a beachhead on the {place} shoreline and secure the harbour.",
]
OPENERS = [
    "Intelligence reports {enemy} armour massing along {place}.",
    "{commander} has authorised {operation}.",
    "Our forward bases in {place} have gone silent.",
    "The {enemy} have broken the ceasefire at {place}.",
    "Supply lines through {place} are critical to the coming offensive.",
    "Satellite imagery confirms new {enemy} construction at {place}.",
]
CLOSERS = [
    "Expect heavy resistance.", "Air support will be limited.", "Do not let them regroup.",
    "Good luck, commander.", "Weather is closing in; move fast.", "Failure is not an option.",
    "Conserve your forces; there are no reinforcements.", "Strike hard and strike first.",
]


MAP_LANDFORMS = {  # landform words that suit each terrain style
    "temperate": ["Valley", "Fields", "Ridge", "Hills", "Woods", "Vale", "Crossing", "Heights"],
    "islands": ["Islands", "Atoll", "Archipelago", "Isles", "Straits", "Reefs", "Shoals", "Bay"],
    "desert": ["Dunes", "Wastes", "Flats", "Mesa", "Badlands", "Sands", "Oasis", "Expanse"],
    "arctic": ["Tundra", "Glacier", "Icefield", "Fjord", "Wastes", "Floes", "Peaks", "Frontier"],
    "highlands": ["Highlands", "Peaks", "Pass", "Canyon", "Plateau", "Crags", "Ridge", "Summit"],
    "river": ["Delta", "Basin", "Fork", "Crossing", "Marsh", "Ford", "Bend", "Rapids"],
}


class Names:
    def __init__(self, seed=0, style="hard"):
        if style not in STYLES:
            raise ValueError(f"unknown style {style!r}: use one of {sorted(STYLES)}")
        self.style = style
        self.seed = seed
        self.r = random.Random(f"names-{style}-{seed}")

    # ----------------------------------------------------------------- words
    def word(self, syllables=None, max_len=9):
        """An invented, pronounceable word in this generator's style."""
        for _ in range(50):
            w = self._raw_word(syllables)
            vowel_run = max(len(run) for run in "".join(c if c in "aeiouy" else " " for c in w.lower()).split(" "))
            if len(w) <= max_len and vowel_run <= 2:
                return w
        return w[:max_len]

    def _raw_word(self, syllables=None):
        onsets, vowels, codas, (lo, hi) = STYLES[self.style]
        n = syllables or self.r.randint(lo, hi)
        out = ""
        for i in range(n):
            onset = self.r.choice(onsets) if (i == 0 or self.r.random() < 0.7) else ""
            coda = self.r.choice(codas) if (i == n - 1 or self.r.random() < 0.3) else ""
            out += onset + self.r.choice(vowels) + coda
        # squash triple letters and awkward vowel runs
        cleaned = []
        for ch in out:
            if len(cleaned) >= 2 and cleaned[-1] == ch and cleaned[-2] == ch:
                continue
            cleaned.append(ch)
        return "".join(cleaned).capitalize()

    # ----------------------------------------------------------------- names
    def faction(self):
        r = self.r.random()
        if r < 0.45:
            return f"{self.word()} {self.r.choice(POLITIES)}"
        if r < 0.8:
            return f"The {self.r.choice(ADJECTIVES)} {self.r.choice(ORDERS)}"
        return f"{self.r.choice(POLITIES)} of {self.word()}"

    def map_name(self, landforms=None):
        """A map name; pass landforms (e.g. MAP_LANDFORMS["islands"]) to fit the terrain."""
        forms = landforms or LANDFORMS
        r = self.r.random()
        if r < 0.5:
            return f"{self.r.choice(MAP_ADJ)} {self.r.choice(forms)}"
        if r < 0.85:
            return f"{self.word()} {self.r.choice(forms)}"
        return f"The {self.r.choice(forms)} of {self.word()}"

    def place(self):
        """A town or region name."""
        w = self.word()
        return w if self.r.random() < 0.6 else f"{w} {self.r.choice(['Station', 'Point', 'Ford', 'Hill', 'Port', 'Gate', 'Junction'])}"

    def operation(self):
        return f"Operation {self.r.choice(ADJECTIVES)} {self.r.choice(NOUNS)}"

    def commander(self):
        return f"{self.r.choice(RANKS)} {self.word(2)} {self.word()}"

    def callsign(self):
        return f"{self.r.choice(CALLSIGNS)}-{self.r.randint(1, 9)}"

    def designation(self, kind):
        """A model code like 'KT-7' or 'Mk IV'."""
        letters = "".join(c for c in self.word(2).upper() if c.isalpha())[:2] or "XK"
        style = self.r.random()
        if style < 0.5:
            return f"{letters}-{self.r.randint(2, 99)}"
        if style < 0.8:
            return f"Mk {['I', 'II', 'III', 'IV', 'V', 'VI', 'VII'][self.r.randint(0, 6)]}"
        return f"{letters[0]}{self.r.randint(10, 400)}"

    def unit(self, kind, variant=None):
        """A unit name like 'KT-7 Bulwark' for any unit kind (or 'building')."""
        nouns = UNIT_NOUNS.get(kind, UNIT_NOUNS["tank"])
        return f"{self.designation(kind)} {self.r.choice(nouns)}"

    def unit_role(self, variant):
        """A short role label: 'Assault tank', 'Recon infantry'."""
        return ROLE_WORDS.get(variant, variant.capitalize())

    # ----------------------------------------------------------------- text
    def briefing(self, enemy=None, place=None, sentences=3):
        """A short mission briefing built from templates."""
        ctx = {
            "enemy": enemy or self.faction().replace("The ", ""),
            "place": place or self.map_name(),
            "operation": self.operation(),
            "commander": self.commander(),
            "minutes": self.r.choice([10, 15, 20, 30]),
            "count": self.r.choice([2, 3, 4, 5]),
            "resource": self.r.choice(["ore", "crystal", "oil"]),
        }
        parts = [self.r.choice(OPENERS), self.r.choice(OBJECTIVES)]
        while len(parts) < sentences:
            parts.append(self.r.choice(CLOSERS))
        return " ".join(p.format(**ctx) for p in parts[:max(sentences, 2)])

    def roster(self, units):
        """Names for a list of (kind, variant) pairs, no duplicates."""
        seen, out = set(), []
        for kind, variant in units:
            for _ in range(20):
                name = self.unit(kind, variant)
                if name not in seen:
                    break
            seen.add(name)
            out.append(name)
        return out
