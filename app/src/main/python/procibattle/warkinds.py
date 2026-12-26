"""What fights in the 2D real-time strategy rules (procibattle.warfront): three peoples who play differently, their
units, buildings, studies and tricks. Data only.

  compact   the Meridian Compact: people, in armour and machines. Riggers build by hand, mend machines and buildings,
            and get three quarters back for what they pull down. Tanks anchor to shell from far off.
  skarn     the Skarn: a living brood. Units come two at a time where they're small; everything heals by itself, and
            is quicker on the mat that spreads round their buildings. Some dig in, and fight from under the ground.
  lattice   the Lattice: thinking machines, few and dear. Shields come back when they're left alone. Buildings are
            linked: one that no chain of links joins to a core works at half the pace, but units made at a linked one
            can come out at any beacon.

Distances are in cells, times in seconds. ROLES gives each people's kind for a role, for whatever has to deal with
any of them (the AI, an editor, a mission).
"""

# weapons: hits "ground", "air" or "both"; bonus is by tag; shot is how it looks, and how fast it flies (0: at once)
SHOTS = {
    "bullet": 0, "beam": 0, "blade": 0, "arc": 0, "bolt": 14.0, "rocket": 11.0, "shell": 13.0, "spit": 9.0,
    "spine": 13.0, "orb": 8.0
}


def _w(dmg, cool, reach, hits="both", shot="bullet", splash=0.0, bonus=None, least=0.0, title="Gun"):
    return dict(dmg=dmg, cool=cool, range=reach, hits=hits, shot=shot, splash=splash, bonus=bonus or {}, least=least,
                title=title)


def _u(title, about, ore, gas, supply, time, hp, armour, speed, size, sight, weapon, tags, at, needs=(), **kw):
    return dict(
        dict(title=title, about=about, ore=ore, gas=gas, supply=supply, time=time, hp=hp, armour=armour, speed=speed,
             size=size, sight=sight, weapon=weapon, tags=tuple(tags.split()), at=at, needs=tuple(needs), shield=0,
             energy=0, tricks=(), air=False, count=1, detects=0, unit=True), **kw)


def _b(title, about, ore, gas, time, hp, w, h, needs=(), **kw):
    return dict(
        dict(title=title, about=about, ore=ore, gas=gas, time=time, hp=hp, w=w, h=h, armour=1, sight=9,
             needs=tuple(needs), weapon=None, tags=("structure", "armoured"), shield=0, supply=0, makes=(), studies=(),
             air=False, detects=0, energy=0, tricks=(), size=max(w, h) / 2, speed=0.0, unit=False, home=False,
             taps=False, link=0.0), **kw)


UNITS = {
    # ------------------------------------------------------------------------------------------ the Meridian Compact
    "rigger": _u("Rigger", "Gathers, builds by hand, and mends machines and buildings.", 50, 0, 1, 12, 45, 0, 2.8, 0.36,
                 8, _w(5, 1.1, 0.2, "ground", "arc",
                       title="Torch"), "light living worker", "command", worker=True, mends=True),
    "trooper": _u("Trooper", "The line infantry: cheap, and shoots at anything.", 50, 0, 1, 18, 45, 0, 2.3, 0.36, 9,
                  _w(6, 0.62, 5.0, title="Carbine"), "light living", "barracks", tricks=("surge", )),
    "breacher": _u("Breacher", "Heavy armour and a scattergun: stands at the front.", 100, 25, 2, 21, 125, 1, 2.3, 0.5,
                   8, _w(12, 1.05, 3.0, "ground", "bullet", 0.0, {"light": 4},
                         title="Scattergun"), "armoured living", "barracks", ("armoury", )),
    "lancer": _u("Lancer", "Rockets for armour and for the air.", 75, 25, 1, 21, 50, 0, 2.2, 0.38, 9,
                 _w(12, 1.35, 6.0, "both", "rocket", 0.0, {"armoured": 7}, title="Rocket"), "light living", "barracks",
                 ("armoury", )),
    "medic": _u("Medic", "Heals the living beside them. Carries nothing to fight with.", 50, 50, 1, 22, 60, 0, 2.4,
                0.38, 9, None, "light living", "barracks", ("armoury", ), energy=100, tricks=("tend", )),
    "skiff": _u("Skiff", "A fast hover car: finds things out, and runs down the light-footed.", 75, 0, 1, 20, 80, 0,
                4.6, 0.5, 10, _w(9, 1.2, 4.5, "ground", "arc", 0.7, {"light": 6},
                                 title="Sweeper"), "light machine", "works", detects=0),
    "strider": _u("Strider", "A walking gun platform. Steady against everything.", 125, 50, 3, 28, 170, 1, 2.5, 0.7, 9,
                  _w(15, 0.95, 6.0, "both", "bullet", title="Twin cannon"), "armoured machine", "works"),
    "bastion": _u("Bastion", "A tank. Anchored, it shells the ground from far off.", 150, 125, 3, 34, 175, 1, 2.2, 0.8,
                  10, _w(17, 1.1, 6.5, "ground", "shell", 0.0, {"armoured": 9},
                         title="Cannon"), "armoured machine", "works", ("proving", ), tricks=("anchor", )),
    "warden": _u("Warden", "A drone that sees what's hidden, near the army.", 50, 50, 1, 20, 80, 0, 2.8, 0.45, 11, None,
                 "light machine", "airfield", air=True, detects=9),
    "kestrel": _u("Kestrel",
                  "A gunship: quick, and hits from the side nobody watches.", 125, 100, 2, 30, 140, 0, 3.8, 0.65, 10,
                  _w(11, 0.8, 5.0, "both", "rocket", title="Rocket pods"), "light machine", "airfield", air=True),
    "paragon": _u("Paragon", "A ship of the line. Its broadside breaks an army.", 350, 250, 6, 64, 480, 3, 1.8, 1.35,
                  12, _w(9, 0.28, 6.0, "both", "bullet", title="Batteries"), "armoured machine massive", "airfield",
                  ("proving", ), air=True, energy=150, tricks=("broadside", )),
    # ------------------------------------------------------------------------------------------------- the Skarn
    "tender": _u("Tender", "Gathers, and plants what grows into buildings.", 50, 0, 1, 12, 40, 0, 2.9, 0.36, 8,
                 _w(5, 1.1, 0.2, "ground", "blade", title="Nip"), "light living worker", "heart", worker=True),
    "nipper": _u("Nipper", "Two to a clutch. Fast, cheap, and all teeth.", 50, 0, 1, 17, 38, 0, 3.3, 0.33, 8,
                 _w(5, 0.52, 0.2, "ground", "blade", title="Jaws"), "light living", "clutch", count=2,
                 tricks=("burrow", )),
    "spitter": _u("Spitter", "Acid, thrown at whatever's nearest, up or down.", 75, 25, 1, 20, 85, 0, 2.5, 0.42, 9,
                  _w(9, 0.95, 5.2, "both", "spit", title="Acid"), "light living", "clutch", ("gland", )),
    "brute": _u("Brute", "Plates and tusks. Walks into gunfire and out of the other side.", 125, 50, 3, 27, 230, 2, 2.6,
                0.75, 8, _w(20, 1.15, 0.4, "ground", "blade", 0.0, {"armoured": 6},
                            title="Tusks"), "armoured living", "clutch", ("gland", )),
    "lurch": _u("Lurch", "Digs in, and drives spines up through everything in a line.", 100, 100, 2, 30, 130, 1, 2.4,
                0.6, 9, None, "armoured living", "warren", tricks=("burrow", ),
                digger=_w(18, 1.5, 7.5, "ground", "spine", 0.0, {"light": 6}, title="Spines")),
    "wisp": _u("Wisp", "Sees what's hidden. Slows a crowd with mire, and mends the brood.", 75, 100, 2, 28, 90, 0, 2.7,
               0.5, 11, None, "light living", "warren", energy=120, tricks=("mire", "mend"), air=True, detects=9),
    "gnat": _u("Gnat", "Darting wings, good against the slow and the undefended.", 75, 75, 2, 24, 105, 0, 4.4, 0.5, 9,
               _w(8, 0.85, 3.2, "both", "spit", title="Stinger"), "light living", "spire", air=True),
    "bloat": _u("Bloat", "Drifts over the ground and rains on it. Helpless against flyers.", 150, 125, 3, 34, 210, 1,
                2.0, 0.95, 9, _w(26, 1.9, 1.5, "ground", "orb", 1.6, {"structure": 14},
                                 title="Rain"), "armoured living", "spire", air=True),
    "leviathan": _u("Leviathan", "Old, vast and hungry. What it hits, it hits all round.", 300, 250, 6, 62, 560, 3, 2.3,
                    1.3, 10, _w(34, 1.0, 1.0, "ground", "blade", 1.7,
                                title="Scythes"), "armoured living massive", "warren", ("spire", )),
    # ----------------------------------------------------------------------------------------------- the Lattice
    "mote": _u("Mote",
               "Gathers, and lays the seed of a building, which finishes itself.", 50, 0, 1, 12, 22, 0, 2.8, 0.36, 8,
               _w(5, 1.1, 0.2, "ground", "arc", title="Spark"), "light machine worker", "core", worker=True, shield=22),
    "sentinel": _u("Sentinel", "Blades and a shield: slow to wear down.", 100, 0, 2, 23, 100, 1, 2.9, 0.45, 9,
                   _w(16, 0.95, 0.2, "ground", "blade", title="Blades"), "light machine", "forge", shield=60),
    "arcer": _u("Arcer", "Fires on anything, and can step through space, out of trouble or into it.",
                125, 50, 2, 27, 80, 1, 2.8, 0.55, 10,
                _w(13, 1.05, 6.0, "both", "bolt", 0.0, {"armoured": 5},
                   title="Bolt"), "armoured machine", "forge", ("prism", ), shield=80, tricks=("step", )),
    "mirror": _u("Mirror", "Lends its own strength to a friend's shield.", 50, 100, 2, 27, 45, 1, 2.6, 0.45, 10,
                 _w(6, 1.0, 5.0, "both", "beam", title="Ray"), "light machine", "forge", ("prism", ), shield=45,
                 energy=120, tricks=("aegis", )),
    "shade": _u("Shade", "Can't be seen, except by what sees the hidden. Strikes hard.", 125, 125, 2, 36, 40, 1, 2.8,
                0.45, 8, _w(42, 1.5, 0.3, "ground", "blade",
                            title="Edge"), "light machine", "forge", ("vault", ), shield=80, hides=True),
    "refractor": _u("Refractor", "A beam that sweeps across a crowd, from a long way back.", 200, 150, 4, 42, 110, 1,
                    2.1, 0.8, 10, _w(15, 1.2, 7.5, "ground", "beam", 1.3, {"light": 5},
                                     title="Sweep"), "armoured machine", "lathe", shield=100),
    "anvil": _u("Anvil", "A walking fort. Heavy shells mean little to it.", 250, 100, 4, 42, 190, 2, 2.2, 0.9, 10,
                _w(22, 1.1, 6.0, "ground", "bolt", 0.0, {"armoured": 20}, title="Hammers"), "armoured machine", "lathe",
                shield=120, guard=12),
    "eye": _u("Eye", "Watches, and sees the hidden. Very hard to see itself.", 25, 75, 1, 21, 35, 0, 2.7, 0.35, 11,
              None, "light machine", "lathe", air=True, shield=20, detects=9, hides=True),
    "shard": _u("Shard", "A fighter: clears the sky, and little else.", 125, 75, 2, 25, 100, 0, 4.2, 0.55, 10,
                _w(9, 0.62, 4.5, "air", "bolt", 0.0, {"armoured": 4}, title="Needles"), "light machine", "gate",
                air=True, shield=80),
    "monolith": _u("Monolith", "The end of an argument.", 350, 250, 6, 66, 280, 3, 1.7, 1.35, 12,
                   _w(26, 0.95, 6.5, "both", "beam", title="Verdict"), "armoured machine massive", "gate", ("vault", ),
                   air=True, shield=220, energy=150, tricks=("unmake", )),
}

BUILDINGS = {
    # the Compact: a rigger stays until it's done
    "command": _b("Command post", "Trains riggers, and takes in what they bring.", 400, 0, 71, 1400, 5, 5, home=True,
                  supply=15, makes=("rigger", ), sight=11),
    "depot": _b("Depot", "Supplies for 8 more.", 100, 0, 21, 400, 2, 2, supply=8),
    "pump": _b("Pump", "Draws gas from a vent.", 75, 0, 21, 500, 3, 3, taps=True),
    "barracks": _b("Barracks", "Trains infantry.", 150, 0, 40, 1000, 3, 3, ("command", ),
                   makes=("trooper", "breacher", "lancer", "medic")),
    "armoury": _b("Armoury", "Better weapons and armour, and what infantry need to use them.", 125, 0, 28, 850, 3, 2,
                  ("barracks", ), studies=("weapons", "plating", "surge")),
    "turret": _b("Turret", "Shoots at everything, and sees what's hidden.", 100, 0, 21, 300, 2, 2, ("barracks", ),
                 weapon=_w(12, 0.75, 7.0, "both", "bullet", title="Autocannon"), detects=9),
    "works": _b("Machine works", "Builds vehicles and walkers.", 150, 100, 43, 1200, 4, 3, ("barracks", ),
                makes=("skiff", "strider", "bastion")),
    "proving": _b("Proving ground", "Where the big guns are tried out.", 150, 100, 40, 900, 3, 3, ("works", ),
                  studies=("anchor", "servos")),
    "airfield": _b("Airfield", "Builds what flies.", 150, 100, 40, 1200, 4, 3, ("works", ),
                   makes=("warden", "kestrel", "paragon")),
    # the Skarn: planted, and grows by itself; all of them spread the mat
    "heart": _b("Heart", "Bears tenders, and takes in what they bring.", 375, 0, 71, 1500, 5, 5, home=True, supply=14,
                makes=("tender", ), sight=11, mat=11.0),
    "pod": _b("Brood pod", "Room for 8 more.", 100, 0, 20, 420, 2, 2, supply=8, mat=5.0),
    "siphon": _b("Siphon", "Drinks gas from a vent.", 50, 0, 21, 500, 3, 3, taps=True, mat=3.0),
    "clutch": _b("Clutch", "Bears nippers, and with a gland, spitters and brutes.", 175, 0, 40, 1000, 3, 3, ("heart", ),
                 makes=("nipper", "spitter", "brute"), mat=6.0),
    "gland": _b("Gland", "Sharper teeth, thicker hide.", 125, 0, 28, 800, 3, 2, ("clutch", ),
                studies=("weapons", "plating", "burrow"), mat=4.0),
    "maw": _b("Maw", "Spits at everything, and smells what's hidden.", 100, 0, 21, 330, 2, 2, ("clutch", ), mat=4.0,
              weapon=_w(15, 1.0, 7.0, "both", "spit", title="Bile"), detects=9),
    "warren": _b("Warren", "Bears lurches and wisps, and leviathans in the end.", 150, 100, 43, 1100, 4, 3, ("gland", ),
                 makes=("lurch", "wisp", "leviathan"), mat=6.0),
    "spire": _b("Spire", "Bears what flies.", 175, 125, 45, 950, 3, 3, ("gland", ), makes=("gnat", "bloat"),
                studies=("frenzy", ), mat=5.0),
    # the Lattice: a mote lays it and goes; linked to others, up to a core
    "core": _b("Core", "Makes motes, and takes in what they bring. Every link leads here.", 400, 0, 71, 750, 5, 5,
               home=True, supply=15, makes=("mote", ), sight=11, shield=750, link=10.0),
    "beacon": _b("Beacon", "Room for 8 more, a long link, and a place for new units to come out.", 100, 0, 18, 200, 2,
                 2, supply=8, shield=200, link=10.0),
    "well": _b("Well", "Draws gas from a vent.", 75, 0, 21, 300, 3, 3, taps=True, shield=300, link=6.0),
    "forge": _b("Forge", "Makes sentinels, and with a prism, much else.", 150, 0, 46, 500, 3, 3, ("beacon", ),
                shield=500, makes=("sentinel", "arcer", "mirror", "shade"), link=6.0),
    "prism": _b("Prism", "Sharper light, and thicker shields.", 150, 0, 34, 500, 3, 2, ("forge", ), shield=400,
                studies=("weapons", "plating", "step"), link=6.0),
    "spike": _b("Spike", "Fires on everything, and sees what's hidden.", 125, 0, 28, 150, 2, 2, ("forge", ), shield=170,
                weapon=_w(18, 1.0, 7.0, "both", "bolt", title="Lash"), detects=9, link=6.0),
    "lathe": _b("Lathe", "Makes refractors, anvils and eyes.", 175, 125, 46, 450, 4, 3, ("prism", ), shield=450,
                makes=("refractor", "anvil", "eye"), link=6.0),
    "vault": _b("Vault", "What the Lattice would rather not have needed.", 150, 150, 36, 450, 3, 3, ("prism", ),
                shield=450, studies=("lens", "flux"), link=6.0),
    "gate": _b("Gate", "Makes what flies.", 150, 150, 43, 550, 4, 3, ("prism", ), shield=550,
               makes=("shard", "monolith"), link=6.0),
}

FACTIONS = {
    "compact": dict(title="Meridian Compact", people="compact", about="People in armour and machines. Builds by hand, "
                    "mends what's broken, and holds ground.", builds="hand", salvage=0.75, heals=0.0,
                    colour=(70, 130, 210)),
    "skarn": dict(title="The Skarn", people="skarn", about="A living brood. Many and quick; everything heals, and runs "
                  "faster on its own mat.", builds="plant", salvage=0.5, heals=0.5, colour=(190, 70, 90)),
    "lattice": dict(
        title="The Lattice", people="lattice", about="Thinking machines, few and dear, behind shields that "
        "come back. Units come out at any beacon.", builds="plant", salvage=0.5, heals=0.0, colour=(80, 200, 180)),
}
ROLES = {
    "compact": dict(worker="rigger", home="command", supply="depot", tap="pump", first="barracks", study="armoury",
                    tower="turret", second="works", third="airfield", late="proving"),
    "skarn": dict(worker="tender", home="heart", supply="pod", tap="siphon", first="clutch", study="gland", tower="maw",
                  second="warren", third="spire", late="spire"),
    "lattice": dict(worker="mote", home="core", supply="beacon", tap="well", first="forge", study="prism",
                    tower="spike", second="lathe", third="gate", late="vault"),
}
for _f, _r in ROLES.items():
    for _k in list(_r.values()):
        (UNITS if _k in UNITS else BUILDINGS)[_k]["people"] = _f
for _k, _s in BUILDINGS.items():
    for _m in _s["makes"]:
        UNITS[_m]["people"] = _s["people"]

# tricks: what units do when they're told to. on: "self", "mode" (in and out of it), "ground", "foe" or "friend"
TRICKS = {
    "surge": dict(title="Surge", about="Faster on the feet and the trigger for 7 seconds, for 8 health.", on="self",
                  hurts=8, lasts=7.0, cool=7.0, study="surge"),
    "tend": dict(title="Tend", about="Heals one of the living. They do it by themselves.", on="friend", range=2.5,
                 energy=0, auto=True, heals=9.0),
    "anchor": dict(title="Anchor",
                   about="Digs in to shell the ground from far off. It can't move, or hit what's close.", on="mode",
                   takes=2.0, study="anchor", weapon=_w(38, 2.1, 11.0, "ground", "shell", 1.25, {"armoured": 22},
                                                        least=2.0, title="Siege gun")),
    "broadside": dict(title="Broadside", about="Shells a stretch of ground.", on="ground", range=8.0, energy=100,
                      dmg=90, splash=2.4, wait=0.8),
    "burrow": dict(title="Burrow", about="Under the ground, out of sight. A lurch fights from there; others wait.",
                   on="mode", takes=1.0, study="burrow", free=("lurch", )),
    "mire": dict(title="Mire", about="Slime that slows whoever's on the ground by half.", on="ground", range=8.0,
                 energy=60, splash=2.6, lasts=12.0),
    "mend": dict(title="Mend", about="Heals one of the brood by 90, over a few seconds.", on="friend", range=6.0,
                 energy=50, gives=90, lasts=6.0),
    "step": dict(title="Step", about="Through space, up to 7 cells, to a place that can be seen.", on="ground",
                 range=7.0, cool=9.0, study="step"),
    "aegis": dict(title="Aegis", about="60 more shield for a friend, for 12 seconds.", on="friend", range=7.0,
                  energy=50, gives=60, lasts=12.0),
    "unmake": dict(title="Unmake", about="One thing takes 220.", on="foe", range=8.0, energy=125, dmg=220),
}

# studies: levels, what each costs, and where. weapons and plating go to three
STUDIES = {
    "weapons": dict(title="Weapons", about="Every weapon hits a tenth harder, and at least one harder.", ore=100,
                    gas=100, more=75, time=90, levels=3),
    "plating": dict(title="Armour", about="Everybody's armour is one better.", ore=100, gas=100, more=75, time=90,
                    levels=3),
    "surge": dict(title="Surge", about="Troopers can surge.", ore=100, gas=100, time=70, levels=1),
    "anchor": dict(title="Anchors", about="Bastions can anchor.", ore=100, gas=100, time=60, levels=1),
    "servos": dict(title="Servos", about="Striders and bastions are a fifth quicker.", ore=100, gas=100, time=70,
                   levels=1, speeds=dict(strider=1.2, bastion=1.2)),
    "burrow": dict(title="Burrowing", about="Nippers can burrow, as lurches do.", ore=100, gas=50, time=55, levels=1),
    "frenzy": dict(title="Frenzy", about="Nippers and brutes are a quarter quicker.", ore=150, gas=150, time=80,
                   levels=1, speeds=dict(nipper=1.25, brute=1.25)),
    "step": dict(title="Stepping", about="Arcers can step.", ore=125, gas=125, time=85, levels=1),
    "lens": dict(title="Lenses", about="Refractors reach two cells further.", ore=150, gas=150, time=85, levels=1,
                 reaches=dict(refractor=2.0)),
    "flux": dict(title="Flux", about="Shields come back twice as fast.", ore=150, gas=150, time=85, levels=1),
}

# ------------------------------------------------------------------------------------------ a game's own changes

KINDS = {**UNITS, **BUILDINGS}
CAN_CHANGE = {              # what adjust() takes, with how far it goes (for dmg, cool and range: the weapon's)
    "title": None, "about": None, "ore": (0, 2000), "gas": (0, 2000), "supply": (0, 20), "time": (1, 400),
    "hp": (1, 9000), "shield": (0, 9000), "armour": (0, 20), "speed": (0.5, 9), "sight": (3, 16), "dmg": (1, 400),
    "cool": (0.1, 8), "range": (0.2, 16)
}
_WAS = {}


def wrong(changes):
    """What's the matter with some changes ({kind: {what: value}}), as a list of strings."""
    out = []
    for kind, d in changes.items():
        if kind not in KINDS:
            out.append(f"there's no {kind!r}")
            continue
        for k, v in d.items():
            if k not in CAN_CHANGE:
                out.append(f"{kind}: {k} can't be changed")
            elif CAN_CHANGE[k] is None:
                if not isinstance(v, str) or not v.strip():
                    out.append(f"{kind}: {k} needs some words")
            elif type(v) not in (int, float) or not CAN_CHANGE[k][0] <= v <= CAN_CHANGE[k][1]:
                out.append(f"{kind}: {k} should be {CAN_CHANGE[k][0]} to {CAN_CHANGE[k][1]}")
            elif k in ("dmg", "cool", "range") and not _spec(kind)["weapon"]:
                out.append(f"{kind} has no weapon")
            elif k == "speed" and not KINDS[kind]["unit"]:
                out.append(f"{kind} can't move")
    return out


def _spec(kind):
    return _WAS.get(kind, KINDS[kind])


def adjust(changes=None):
    """Changes some kinds, {kind: {what: value}} (see CAN_CHANGE), until the next call: everything not named is as it
    was, so adjust() puts it all back. For every battle there is, so a game does it before it makes its World."""
    changes = changes or {}
    why = wrong(changes)
    if why:
        raise ValueError(why[0])
    for kind, was in _WAS.items():
        KINDS[kind].clear()
        KINDS[kind].update(was)
    _WAS.clear()
    for kind, d in changes.items():
        spec = KINDS[kind]
        _WAS[kind] = dict(spec)
        gun = {k: v for k, v in d.items() if k in ("dmg", "cool", "range")}
        spec.update({k: v for k, v in d.items() if k not in gun})
        if gun:
            spec["weapon"] = dict(spec["weapon"], **gun)


__all__ = ["UNITS", "BUILDINGS", "KINDS", "CAN_CHANGE", "adjust", "wrong", "FACTIONS", "ROLES", "TRICKS",
           "STUDIES", "SHOTS"]
