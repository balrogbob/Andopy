"""The story of a space game: stages one after another, each a job that's done by doing something. Data, so that a
project can have its own.

    tale = cosmos_tale.Tale(MERIDIAN)            # {"starts": {name: {...}}, "stages": [...], "end": {...}}
    tale.begin(game)                             # the first stage's job is put with the others
    tale.step(game)                              # each half second: a stage done brings the next

A stage: {"title", "text", "who", "say", "goal": (what, which, how many), "pay", "only": a start it's for,
"foes": (ships, name, side), "gift": {...}}. What can be asked (what, which):

    leave                    fly off                      visit  a place          call there
    scan   a planet          look at it from above        kill   a people         destroy their ships (or "")
    find   "" or a kind      come upon wrecks, signals    mine   a good           tonnes dug out of asteroids
    gather an item           cut and dug on foot          lore   ""               read old stones
    landmark "" or a kind    find places on foot          system a system         jump there
    ship   "" or a class     buy one                      work   ""               own a factory
    foes   ""                see off those the stage sends      build  "" or a piece    put up a base
    bring  a good            tonnes of it to where the stage began
    clear  ""                a camp or nest           craft  an item          make it
    tame   ""                a wild creature          cave, dig  ""           go under the ground, or make a hole
    hire   "" or a job       crew                     research  "" or a tech  see it through
    claim  "" or a class     take a ship              seize, built  "" or a kind     storm a station, or build one
    mech, steal  "" or a kind    have one, by any means    raised  "" or a kind      put up a work with a builder
    race   "" or a kind      finish one               won_race  "" or "0", "1", "2"  win one, in a league
    city, friend  ""         a cyber city, and somebody in one    augment  "" or a slot    have a machine put in you
    prototype, rebuilt, realm, stronghold  ""         genome  "", "mech", "ship", "car" or "station"
    annex  "" or a system    take it for your people  ally  "" or a people
    wake, warp  ""           the hollow world, or take it somewhere      lance  "", "ship" or "place"    fire it at one
    beat_grey  ""            see off all of those who come for it
    prometheus  ""           be given the ship there is for that
    beam       "" or a class  beam ships of yours into her, or out

(Whatever procibattle.universe notes can be asked for: its Universe.note.)

A place may be "@near" (the nearest harbour that isn't this one), "@town" (the nearest town), "@city" (a cyber city),
"@race" (the nearest with racing), "@people:aumbrel" (that
people's, nearest) or "@capital:cut", or be called by its name; a planet
"@town" (a town's) or "@near"; a system "@far" (three jumps off).
"""
from procibattle import cybercity
from procibattle.universe import FACTIONS, GOODS

WHAT = ("leave", "visit", "scan", "kill", "find", "mine", "gather", "lore", "landmark", "system", "ship", "work",
        "foes", "build", "bring", "clear", "craft", "tame", "cave", "dig", "hire", "research", "claim", "seize",
        "built", "mech", "steal", "raised", "race", "won_race", "city", "friend", "augment", "prototype", "genome",
        "rebuilt", "realm", "annex", "ally", "stronghold", "wake", "lance", "warp", "beat_grey", "prometheus",
        "beam")

MERIDIAN = {
    "starts": {
        "pilot": {"title": "Pilot", "text": "A ship of your own, a berth in a port, and most of the money gone."},
        "settler": {
            "title": "Settler", "text": "A town at the edge of a wide country. There's a ship on the pad, if "
            "you ever want it: nobody will make you."
        }
    }, "voices": {
        "Ossa Tarrow": ("woman", 21), "Brother Quill": ("elder", 8), "Making Room": ("robot", 4),
        "Low Measure": ("ghost", 6)
    }, "stages": [{
        "title": "First light", "only": "settler", "who": "Ossa Tarrow", "goal": ("gather", "ore", 12), "pay": 300,
        "text": "Cut twelve ore out of the rocks near town. The cutter's in your hand already.",
        "say": "Morning. You'll be the new one. Everybody here starts with the rocks. Bring me a dozen ore's worth."
    }, {
        "title": "Older than the town", "only": "settler", "who": "Ossa Tarrow", "goal": ("lore", "", 1), "pay": 700,
        "text": "There are old stones out in the country, and bones, and walls. Find one, and read what's there.",
        "say": "My grandmother said there's a stone out there that hums. Go and see. Take a filter with you."
    }, {
        "title": "Shakedown", "only": "pilot", "who": "Ossa Tarrow", "goal": ("leave", "", 1), "pay": 400,
        "text": "Take the ship out of her berth. Hold forward and mind the walls.",
        "say": "She's yours, then. Ossa Tarrow, harbour desk. Take her out gently, and we'll both feel better."
    }, {
        "title": "A letter by hand", "who": "Ossa Tarrow", "goal": ("visit", "@near", 1), "pay": 1500,
        "text": "Some things aren't said over the air. Take Ossa's letter to {place}.",
        "say": "I've a letter that can't go over the air. Take it by hand, and wait while they read it."
    }, {
        "title": "A reading on the ground", "who": "Brother Quill", "goal": ("scan", "@town", 1), "pay": 1200,
        "text": "Quill's instruments jump whenever {place} comes round. Look at it from above, with the scanner.",
        "say": "So she still writes. Good. Something under {place} has begun to sing. Look at it for me, from above."
    }, {
        "title": "What the stones say", "who": "Brother Quill", "goal": ("lore", "", 2), "pay": 2600,
        "text": "Land, and read two of the old stones. Quill thinks they're a map, or a warning.",
        "say": "There. Hear it? They call them saltstars. Go down and read the stones. All of what they say, please."
    }, {
        "title": "Interested parties", "who": "Ossa Tarrow", "goal": ("foes", "", 3), "pay": 4200,
        "text": "Somebody has been listening. They'll come for you once you're out of the lanes.",
        "say": "I've had visitors asking where you are. I said I'd never heard of you. Keep your shields up.",
        "foes": (["fighter", "interceptor", "interceptor"], "Listener", "reavers")
    }, {
        "title": "People who remember", "who": "Brother Quill", "goal": ("visit", "@people:aumbrel", 1), "pay": 5200,
        "text": "The Aumbrel were old when the stones were cut. {place} will hear you, if you're patient.",
        "say": "The Aumbrel were there. Not their grandmothers: some of them. Go to {place}, and don't hurry them."
    }, {
        "title": "Three voices in the dark", "who": "Low Measure", "goal": ("find", "", 3), "pay": 7500,
        "text": "The road was marked with beacons. Sweep for signals, and go to three of them.",
        "say": "You have walked on it and not known. The Meridian is a road. Its lamps are out. Find where they stood."
    }, {
        "title": "Salt for the lamps", "who": "Low Measure", "goal": ("bring", "circuits", 8), "pay": 9000,
        "text": "The Aumbrel can light a lamp again. They want eight tonnes of circuits for it.",
        "say": "We will light one. It is not free: nothing that burns is. Bring us eight tonnes of thinking glass."
    }, {
        "title": "Further than the charts", "who": "Low Measure", "goal": ("system", "@far", 1), "pay": 6000,
        "text": "The lamp is lit, and points at {place}. Go and see what it's pointing at.",
        "say": "It burns. See where the light falls: {place}. Go and stand in it. We are too old to run."
    }, {
        "title": "Making Room", "who": "Making Room", "goal": ("foes", "", 3), "pay": 26000,
        "text": "A ship of the Ordinate stands across the road. It was told to make room, and it's been doing so "
        "since before there were people to tell it to stop.",
        "say": "THIS ROAD IS CLOSED. IT HAS BEEN CLOSED FOR ELEVEN THOUSAND YEARS. YOU ARE IN IT.",
        "foes": (["corvette", "fighter", "fighter"], "Making Room", "engine")
    }, {
        "title": "The Meridian", "who": "Low Measure", "goal": ("landmark", "", 1), "pay": 15000,
        "text": "The road ends on the ground, on some world of this system or the next. Land, and find a landmark "
        "nobody has written down.",
        "say": "The last lamp is on the ground. Any ground. That was always the joke of it. Go and find it."
    }], "end": {
        "title": "The Meridian is open",
        "text": "It hums when you put your hand to it, and then, one after another, the others answer. All along the "
        "road the lamps come up: a line of small stars that were never on any chart. Ossa hears it at her "
        "desk. Quill, who can't sleep, hears it. Somewhere the Aumbrel stop walking in their gardens.\n\n"
        "The road's yours to use, and so is everything it goes past. Where now?", "who": "Ossa Tarrow",
        "say": "Well. You've gone and done it. There's a queue at my desk already. Safe roads!", "money": 100000
    }
}


class Tale:
    """See the module doc."""

    def __init__(self, data=None):
        self.data = data or {"starts": {}, "stages": []}
        self.stages = self.data.get("stages", [])

    def state(self, u):
        return u.you.more.setdefault("tale", {"at": -1, "job": "", "start": "pilot", "over": False})

    def stage(self, u):
        """The stage you're at, or None."""
        t = self.state(u)
        return self.stages[t["at"]] if 0 <= t["at"] < len(self.stages) and not t["over"] else None

    def job(self, u):
        k = self.state(u)["job"]
        return next((j for j in u.you.jobs if j["id"] == k), None) if k else None

    def begin(self, game, start="pilot"):
        self.state(game.u)["start"] = start
        self.next(game)

    def step(self, game):
        """Whether the stage is done, and the next one with it."""
        t = self.state(game.u)
        if self.stages and not t["over"] and t["at"] >= 0 and self.job(game.u) is None:
            self.next(game)
            return True
        return False

    def next(self, game):
        u, t = game.u, self.state(game.u)
        while True:
            t["at"] += 1
            if t["at"] >= len(self.stages):
                if self.stages and not t["over"]:
                    t["over"] = True
                    game.tale_over(self.data.get("end", {}))
                t["over"] = True
                return
            s = self.stages[t["at"]]
            if s.get("only") in (None, "", t["start"]):
                break
        what, which, n = s["goal"]
        key, where, more = self._which(u, what, which)
        words = {"place": where or "there"}
        text = s.get("text", "").replace("{place}", words["place"])
        if what == "bring":
            more["good"] = which
        j = u.add_job(s["title"], text, "tale", (what, key, n), s.get("pay", 0), owner=u.system.owner or "league",
                      tale=True, **more)
        t["job"] = j["id"]
        game.tale_said(s.get("who", ""), s.get("say", "").replace("{place}", words["place"]), s)

    @staticmethod
    def nearest(u, test):
        """The nearest place that passes, by jumps and then by how far off it is."""
        at, best = u.you.system, None
        here = u.places.get(u.you.place)
        spot = here.at if here is not None else u.you.at or (0.0, 0.0, 0.0)
        for p in u.places.values():
            if p.id == u.you.place or not test(p):
                continue
            way = u.route(at, p.system)
            if way is None:
                continue
            far = sum((a - b)**2 for a, b in zip(p.at, spot))**0.5 if p.system == at else 0.0
            k = len(way), far
            if best is None or k < best[0]:
                best = k, p
        return best[1] if best else None

    def _which(self, u, what, which):
        """(the goal's key, what it's called, more for the job) of what a stage asks for."""
        near = self.nearest
        if what in ("visit", "bring"):
            if what == "bring":
                here = u.places.get(u.you.place) or near(u, lambda p: p.dock)
                return f"{here.id}:{which}", here.name, {"place": here.id}
            kind, _, who = which.lstrip("@").partition(":")
            tests = {
                "near": lambda p: p.dock and not u.hostile("you", p.owner), "town": lambda p: p.kind == "town",
                "people": lambda p: p.dock and p.owner == who, "city": cybercity.is_one,
                "race": lambda p: bool(u.raceways(p)),
                "capital": lambda p: p.dock and p.system == u.capital.get(who)
            }
            p = self._called(u, which) or near(u, tests.get(kind, tests["near"])) or near(u, tests["near"])
            p = p or next(iter(u.places.values()))
            return p.id, p.name, {}
        if what == "scan" and ":" not in which:
            if which == "@town":
                p = near(u, lambda p: p.kind == "town") or u.places[u.system.places[0]]
                s, i = p.system, max(0, p.body)
            else:
                s, i = self._world(u, which) or (u.you.system, 0)
            return f"{s}:{i}", u.systems[s].bodies[i]["name"], {}
        if what == "system" and not which.isdigit():
            far = [s.id for s in u.systems if s.name == which]
            far = far or [s.id for s in u.systems if len(u.route(u.you.system, s.id) or ()) == 4]
            far = far or u.system.gates or [u.you.system]
            return str(far[u.seed % len(far)]), u.systems[far[u.seed % len(far)]].name, {}
        if what == "wake" and u.hollow:  # (whoever asks for it says where it is)
            u.hollow["told"], u.well().known = 3, True
        if what == "annex" and which and not which.isdigit():
            return next((str(s.id) for s in u.systems if s.name == which), ""), which, {}
        return which, "", {}

    @staticmethod
    def _called(u, which):
        return u.places.get(which) or next((p for p in u.places.values() if p.name == which), None)

    @staticmethod
    def _world(u, which):
        return next(((s.id, i) for s in u.systems for i, b in enumerate(s.bodies) if b["name"] == which), None)

    def find(self, u, what, which):
        """The key of the place, planet or system a stage would send you to, or None if there's nothing of the sort."""
        if what == "visit" and which[:1] == "@":
            kind, _, who = which[1:].partition(":")
            ok = [
                p for p in u.places.values() if (p.kind == "town" if kind == "town" else cybercity.is_one(p)
                                                 if kind == "city" else u.raceways(p) if kind == "race" else p.dock) and
                (kind not in ("people", "capital") or p.owner == who) and p.id != u.you.place
            ]
            return ok[0].id if ok else None
        if what == "visit":
            p = self._called(u, which)
            return p and p.id
        if what == "scan":
            if which == "@town":
                return next((p.id for p in u.places.values() if p.kind == "town"), None)
            return which if which == "@near" or self._world(u, which) else None
        return which if (len(u.systems) > 1 if which == "@far" else any(s.name == which for s in u.systems)) else None


def describe(goal):
    """What a stage asks, in words (for an editor)."""
    what, which, n = goal
    name = GOODS.get(which, (which, ))[0] if what in ("mine", "bring") else which
    name = FACTIONS[which]["name"] if which in FACTIONS else name
    return f"{what} {n} {name}".strip()
