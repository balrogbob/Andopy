"""Mechs for procibattle.universe and procibattle.outland: a light and a heavy one for each people, a tank, one that
builds, and power armour for whoever goes on foot. Rules only: procibattle.hifi.mechs has what they look like.

    from procibattle import mechs
    s = mechs.spec("heavy", "league")            # .name, .health, .speed, .mounts, .gift ...
    u.mechs_for_sale(place)                      # [(kind, people, price)]
    m = u.buy_mech("light", "aumbrel")           # a dict in u.you.more["mechs"]; aboard a ship there, or outside
    u.arm(m, "shoulder.r", "missiles")           # what each mount may have: mechs.fits(kind, who, mount)
    u.stow_mech(m, craft); u.mech_room(craft)    # they travel aboard ships

    land.climb(m)                                # in you get (land.near() offers it, too): land.mech
    land.step(dt, move=..., jump=True, fire=True, dig=True)     # jump: its jets; fire: arms and chest; dig: shoulders
    land.capacitor                               # 0 to 1: jets burn it faster than it fills
    land.drop(m, direction)                      # a heavy one, from orbit, with you inside
    land.order_mech(m, "follow")                 # with somebody of your crew at the controls ("hold": it stays)
    land.raise_work("tower")                     # in a builder: WORKS, ahead of you; it goes up while you're near

LIGHT ones are quick, have a shoulder and an arm to put weapons on, and jets that lift them to the edge of the air.
HEAVY ones have two shoulders, which take what ships carry, a chest and a hand; they're slow, can't jump, and take a
great deal of killing. Each people is good at something: GIFTS. Others have them as well: in towns, camps, and wherever
two peoples fight on the ground (outland.SITES "front"). One that's been left standing, or whose pilot has got out, can
be taken.

Power armour (ARMOUR) goes over the suit: land.f["armour"]. Standard library only.
"""
import math
import random
from dataclasses import dataclass, field
from functools import lru_cache

from . import deepspace as ds
from . import citycars, colossus, genome, spacecar

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
ZERO = (0.0, 0.0, 0.0)
PEOPLES = ("league", "combine", "aumbrel", "grown", "cut", "engine", "reavers")
KINDS = ("light", "heavy", "tank", "builder")
# what each is, before its people have had their way with it: health, speed walking and running (m/s), how quickly it
# turns (rad/s) and gets going, how tall, what it costs, how much room it takes aboard, and its mounts
BASE = {
    "light": dict(health=900, speed=(7.0, 15.0), turn=3.2, grip=4.0, tall=6.0, price=68000, bulk=1,
                  mounts={"shoulder.r": "missiles", "arm.r": "repeater"}),
    "heavy": dict(health=7000, speed=(3.6, 6.5), turn=1.0, grip=1.8, tall=10.5, price=290000, bulk=2,
                  mounts={"shoulder.l": "missiles", "shoulder.r": "naval gun", "chest": "repeater",
                          "hand.r": "cannon"}),
    "tank": dict(health=2600, speed=(9.0, 17.0), turn=1.5, grip=2.4, tall=3.4, price=46000, bulk=1,
                 mounts={"turret": "cannon", "roof": "repeater"}),
    "builder": dict(health=4200, speed=(2.4, 3.8), turn=0.8, grip=1.6, tall=8.4, price=120000, bulk=2, mounts={})
}
OURS = {  # Genome Corp's (procibattle.genome)
    "light": dict(health=3200, speed=(9.0, 20.0), turn=4.2, grip=5.0, tall=7.7, bulk=1, gift="flight",
                  mounts={"shoulder.l": "lance", "shoulder.r": "missiles"}),
    "heavy": dict(health=15000, speed=(5.0, 9.5), turn=1.5, grip=2.4, tall=12.6, bulk=2, gift="leap",
                  mounts={"hand.l": "lance", "hand.r": "cannon"}),
    "giant": dict(health=90000, speed=(16.0, 34.0), turn=0.9, grip=1.6, tall=109.0, bulk=99, gift="ship",
                  mounts={"shoulder.l": "naval missiles", "shoulder.r": "naval lance", "hand.r": "naval lance"}),
    "car": dict(health=4200, speed=(26.0, 74.0), turn=2.6, grip=1.8, tall=1.6, bulk=99, gift="hover",
                mounts={"nose": "lance"})  # (procibattle.spacecar)
}
COLOSSUS = dict(health=160000, speed=(11.0, 19.0), turn=0.35, grip=0.9, tall=262.0, bulk=99,
                mounts={"shoulder.l": "naval missiles", "shoulder.r": "naval gun", "chest": "naval lance",
                        "hand.r": "naval gun"})  # (procibattle.colossus)
MIGHT = {"colossus": 9.0, "giant": 6.0}  # how many times harder their weapons hit
# title, damage, shots a second, reach, spread, how fast it flies (0: at once), how wide it bursts, price; and who may
# carry it: "s" on small mounts, "h" a heavy's hand and chest, "S" a heavy's shoulders
WEAPONS = {
    "repeater": ("Repeater", 13, 9.0, 340, 0.008, 0, 0.0, 6000, "shS"),
    "cannon": ("Cannon", 130, 0.75, 620, 0.003, 420, 4.0, 11000, "shS"),
    "lance": ("Lance", 210, 0.42, 900, 0.0005, 0, 0.0, 19000, "shS"),
    "missiles": ("Missile rack", 75, 2.2, 800, 0.020, 170, 6.0, 15000, "sS"),
    "thrower": ("Flame thrower", 9, 16.0, 46, 0.060, 0, 0.0, 7000, "sh"),
    "naval gun": ("Naval gun", 420, 0.55, 1600, 0.002, 760, 9.0, 60000, "S"),
    "naval lance": ("Naval lance", 720, 0.22, 2400, 0.0003, 0, 3.0, 95000, "S"),
    "naval missiles": ("Naval missiles", 380, 0.7, 2200, 0.012, 260, 14.0, 80000, "S")
}
AGAIN = {"missiles": (8, 6.0), "naval missiles": (4, 9.0)}  # how many in a salvo, and seconds to load the next
# (people, kind): (its name, what it's good at, what that is in words)
GIFTS = {
    ("league", "light"): ("Heron", "coils", "Its jets' capacitor fills twice as fast"),
    ("league", "heavy"): ("Buttress", "bulwark", "Two fifths more armour than any other"),
    ("combine", "light"): ("Tumbler", "net", "Netting: while it stands still, nobody sees it further off than 30 m"),
    ("combine", "heavy"): ("Dray", "tracks", "It rides on tracks, twice as fast on the flat as anything with legs"),
    ("aumbrel", "light"): ("Swift", "wings", "Wings, to glide on for as long as there's height"),
    ("aumbrel", "heavy"): ("Lanternbearer", "domes", "Shields it raises in place of weapons on its shoulders"),
    ("grown", "light"): ("Burr", "skin", "Its hide takes on the colours of the ground, and closes over by itself"),
    ("grown", "heavy"): ("Old Oak", "heals", "What's shot off it grows back"),
    ("cut", "light"): ("Glint", "facets", "Its facets turn aside a third of whatever hits it, half when it's moving"),
    ("cut", "heavy"): ("Prism", "heart", "The weapon in its chest strikes three times as hard"),
    ("engine", "light"): ("Unit Four", "aim", "It doesn't miss, and fires a third faster"),
    ("engine", "heavy"): ("Unit Nine", "broad", "Four legs to stand on: what's on its shoulders fires twice as fast"),
    ("reavers", "light"): ("Whelp", "stripped", "Nothing on it that it can do without: a third faster, and thin"),
    ("reavers", "heavy"): ("Gallows", "claw", "A claw that takes other mechs to pieces"),
}
TANKS = {"league": "Badger", "combine": "Packhorse", "aumbrel": "Glider", "grown": "Beetle", "cut": "Slab",
         "engine": "Unit Two", "reavers": "Crusher"}
BUILDERS = {"league": "Mason", "combine": "Hod", "aumbrel": "Potter", "grown": "Mender", "cut": "Lapidary",
            "engine": "Unit Six", "reavers": "Scaffold"}
STYLE_OF = {"league": "league", "combine": "patched", "aumbrel": "aumbrel", "grown": "grown", "cut": "cut",
            "engine": "engine", "reavers": "patched"}
ROOM = {"S": 0, "M": 2, "L": 8, "XL": 16, "XXL": 32}  # how much of their bulk a ship has room for
SMALL = {"shuttle": 1, "bomber": 0}
BLOW = {"light": (90, 5.0), "heavy": (520, 8.0), "builder": (260, 9.0), "tank": (0, 0), "car": (0, 0),
        "colossus": (9000, 170.0), "giant": (5200, 75.0)}  # with its hand: damage, reach
SELL = 0.6
STOLEN = 0.35  # what one that wasn't bought brings
EMPTY = 0.24  # with less of its health than this left, a pilot thinks of getting out
BURN, FILL, FILL_UP = 26.0, 45.0, 75.0  # seconds of jets, and to fill the capacitor again standing, and in the air
FALL = 170.0  # metres a second, from orbit
SAFE = {"light": 24.0, "heavy": 12.0, "tank": 11.0, "builder": 11.0, "colossus": 30.0,
        "giant": 60.0, "car": 60.0}  # how fast it can land and be none the worse
SAFE.update({k: 22.0 for k in citycars.CARS})
BLOW.update({k: (0, 0) for k in citycars.CARS})
SEES = {"light": 420.0, "heavy": 520.0, "tank": 460.0, "builder": 0.0, "colossus": 1600.0,
        "giant": 1200.0, "car": 400.0}
ARMOUR = {  # power armour: what it costs, and does
    "price": 24000, "plate": 220.0, "run": 1.5, "jump": 2.2, "jet": 2.6, "gun": 1.4, "suit": 0.3, "mend": 14.0
}
# big things a builder puts up: name, what it takes, seconds, how wide and high (m), and what it's for
WORKS = {
    "wall": ("Rampart", {"stone": 40}, 14, (16.0, 5.0), "Stops shots, and whoever's on foot"),
    "tower": ("Gun tower", {"stone": 40, "metal": 24, "circuit": 3}, 34, (7.0, 14.0), "Fires on whatever attacks you"),
    "bay": ("Mech bay", {"stone": 60, "metal": 36, "circuit": 4}, 44, (15.0, 15.0), "Mends mechs that stand in it"),
    "drill": ("Deep drill", {"stone": 20, "metal": 30, "circuit": 2}, 34, (9.0, 15.0), "Ore, silica and stone, for as "
              "long as it stands"),
    "dome": ("Shield dome", {"metal": 40, "crystal": 8, "circuit": 8}, 50, (8.0, 9.0), "No shell gets in within 60 m, "
             "whoever fired it"),
    "uplink": ("Uplink", {"metal": 24, "glass": 10, "circuit": 6}, 34, (9.0, 12.0), "Ships overhead aim by it: they "
               "fire twice as often, and nearer the mark")
}
SEES.update({k: 0.0 for k in citycars.CARS})
WORK_NEAR = 34.0  # metres a builder can be from what it's putting up


@dataclass(frozen=True)
class Spec:
    kind: str
    who: str
    name: str
    health: float
    speed: tuple
    turn: float
    grip: float
    tall: float
    price: float
    bulk: int
    mounts: dict = field(default_factory=dict)  # as it's sold
    gift: str = ""
    about: str = ""


@lru_cache(None)
def spec(kind, who="league"):
    """A Spec: what one people's mech of a kind is like."""
    if kind in citycars.CARS:
        name, health, speed, turn, grip, tall, price = citycars.CARS[kind]
        fly = kind in citycars.HOVER
        return Spec(kind, "city", name, health, speed, turn, grip, tall, price, 1, {}, "glide" if fly else "wheels",
                    "It leaves the ground, and most of the traffic with it" if fly else "It goes where the road does")
    if kind not in KINDS and kind not in MIGHT and kind not in OURS:
        raise ValueError(f"unknown mech {kind!r}: use one of {', '.join(KINDS)}")
    if who == "genome" and kind in OURS:
        b = dict(OURS[kind], mounts=dict(OURS[kind]["mounts"]))
        return Spec(kind, who, genome.NAMES[kind], price=0.0, about=genome.ABOUT[kind], **b)
    if kind == "colossus" and who in PEOPLES:
        style = STYLE_OF[who]
        k = colossus.trait(style)
        b = dict(COLOSSUS, mounts=dict(COLOSSUS["mounts"]))
        b["health"], b["speed"] = b["health"] * k[0] * (0.5 + 0.5 * k[1]), tuple(v * k[2] for v in b["speed"])
        return Spec(kind, who, colossus.NAMES[style], price=0.0, gift="mends" if style == "grown" else "",
                    about=colossus.TRAITS[style][1] + ". A planet's pull will break it before long", **b)
    if who not in PEOPLES:
        raise ValueError(f"unknown people {who!r}: use one of {', '.join(PEOPLES)}")
    b = dict(BASE[kind])
    b["mounts"] = dict(b["mounts"])
    if kind in ("tank", "builder"):
        name = (TANKS if kind == "tank" else BUILDERS)[who]
        about = "Quick over open ground, and it can be driven by anybody" if kind == "tank" else \
            "Slow, unarmed, and it puts up whole buildings"
        return Spec(kind, who, name, gift="tracks" if kind == "tank" else "", about=about, **b)
    name, gift, about = GIFTS[who, kind]
    if gift == "bulwark":
        b["health"] *= 1.4
    if gift == "tracks":
        b["speed"] = tuple(v * 2.0 for v in b["speed"])
        b["tall"] = 8.0
    if gift == "stripped":
        b["speed"], b["health"] = tuple(v * 1.35 for v in b["speed"]), b["health"] * 0.8
    if gift == "domes":
        b["mounts"].pop("shoulder.l"), b["mounts"].pop("shoulder.r")
        b["mounts"]["chest"] = "lance"
    if gift == "heart":
        b["mounts"]["chest"] = "lance"
    if gift == "broad":
        b["tall"] = 8.3
    if gift == "claw":
        b["mounts"]["hand.r"] = "thrower"
    return Spec(kind, who, name, gift=gift, about=about, **b)


def fits(kind, who, mount):
    """What may go on a mount: [weapon], or [] when there's no such mount on it."""
    s = spec(kind, who)
    if mount not in s.mounts:
        return []
    if who == "genome" and kind == "heavy":
        return list(WEAPONS)
    if kind in MIGHT:
        return [w for w in WEAPONS if "naval" in w]
    tag = "s" if kind in ("light", "tank") else "S" if mount.startswith("shoulder") else "h"
    return [w for w, v in WEAPONS.items() if tag in v[8]]


def worth(m):
    """What a mech and all that's on it cost."""
    s = spec(m["kind"], m["who"])
    return s.price + sum(max(0, WEAPONS[w][7] - WEAPONS[s.mounts[k]][7]) for k, w in m["arms"].items() if w)


def room_in(kind):
    """How much bulk of mechs a class of ship has room for."""
    k = ds.base(kind)
    return SMALL.get(k, ROOM[ds.spec_of(kind)["size"]])


# ------------------------------------------------------------------------------------------------- owning them
class Machines(genome.Vaulted, colossus.Giants, citycars.Dealers):
    """What a Universe has of them."""

    @property
    def mechs(self):
        return self.you.more.setdefault("mechs", [])

    def mech(self, i):
        return next((m for m in self.mechs if m["id"] == i), None)

    def new_mech(self, kind, who, arms=None, name="", stolen=False, health=1.0):
        """One of your own (for a game's own purposes: buy_mech is how it's had)."""
        s = spec(kind, who)
        n = self.you.more["next_mech"] = self.you.more.get("next_mech", 0) + 1
        m = dict(id=n, kind=kind, who=who, name=name or s.name, health=float(health),
                 arms=dict(s.mounts if arms is None else arms), ship=0, at=[], way=[], order="hold", stolen=stolen)
        self.mechs.append(m)
        self.note("mech", kind)
        return m

    def mechs_aboard(self, c):
        return [m for m in self.mechs if m["ship"] == c.id]

    def mech_room(self, c):
        """How much more bulk a ship has room for."""
        return room_in(c.kind) - sum(spec(m["kind"], m["who"]).bulk for m in self.mechs_aboard(c))

    def stow_mech(self, m, c):
        """Aboard a ship of yours: whether there was room."""
        if self.mech_room(c) < spec(m["kind"], m["who"]).bulk or c.hired or c.lent:
            return False
        m["ship"], m["at"], m["way"] = c.id, [], []
        return True

    def mechs_for_sale(self, p):
        """[(kind, people, price)] at a town, a yard or a citadel: the heavy ones only for those they know."""
        if p is None or p.owner not in PEOPLES or p.owner == "reavers" or self.regard(p.owner) < -0.1 or \
                not self.allows("mechs"):
            return []
        if not (p.kind == "town" and p.size >= 1 or p.kind in ("yard", "citadel", "port")):
            return []
        v = self.regard(p.owner)
        need = {"tank": -0.1, "builder": 0.0, "light": 0.0, "heavy": 0.15}
        return [(k, p.owner, spec(k, p.owner).price * (1 - 0.08 * max(0.0, v))) for k in KINDS if v >= need[k]]

    def buy_mech(self, kind, who, p=None, way=None, c=None):
        """One that's for sale where you are. In a harbour it goes aboard a ship of yours that's docked there and has
        room; in a town it stands at `way` on the ground. Gives it, or why not."""
        p = p or self.places.get(self.you.place)
        price = next((v for k, w, v in self.mechs_for_sale(p) if (k, w) == (kind, who)), None)
        if price is None:
            return "They won't sell you one"
        if price > self.you.money:
            return "You haven't the money"
        if way is None:
            bulk = spec(kind, who).bulk
            some = [c] if c else [self.ship] + [o for o in self.you.ships if o.place == p.id and o is not self.ship]
            c = next((o for o in some if o.place == p.id and not o.hired and not o.lent and self.mech_room(o) >= bulk),
                     None)
            if c is None:
                return "No ship of yours here has room for it"
        self.you.money -= price
        m = self.new_mech(kind, who)
        if way is None:
            m["ship"] = c.id
        else:
            m["at"] = [p.system, p.body, *way]
        return m

    def sell_mech(self, m, p=None):
        """What it brought."""
        p = p or self.places.get(self.you.place)
        if p is None or not self.mechs_for_sale(p) or m["who"] == "genome" or m["kind"] in MIGHT:
            return 0.0
        got = worth(m) * (STOLEN if m["stolen"] else SELL) * (0.3 + 0.7 * m["health"])
        self.mechs.remove(m)
        self.you.money += got
        return got

    def arm(self, m, mount, weapon):
        """Puts a weapon on a mount ("" takes it off), for its price less what the old one brings. "" or why not."""
        if weapon and weapon not in fits(m["kind"], m["who"], mount) or mount not in spec(m["kind"], m["who"]).mounts:
            return "It doesn't go there"
        old = m["arms"].get(mount, "")
        cost = (WEAPONS[weapon][7] if weapon else 0) - (WEAPONS[old][7] * SELL if old else 0)
        if cost > self.you.money:
            return "You haven't the money"
        self.you.money -= cost
        m["arms"][mount] = weapon
        return ""

    def mend_mech(self, m, pay=True):
        """What mending costs; and it's done, if pay and you've the money."""
        if m["who"] == "genome":  # (nobody knows how: it does it itself)
            return 0.0
        cost = (1 - m["health"]) * spec(m["kind"], m["who"]).price * 0.18
        if pay and cost <= self.you.money:
            self.you.money -= cost
            m["health"] = 1.0
        return cost

    def pilots(self):
        """How many of your crew could drive one for you: those with you in your ship who aren't at her helm."""
        busy = sum(m["order"] == "follow" for m in self.mechs)
        return max(0, sum(h.job in ("marine", "pilot") for h in self.ship.crew) - busy)


# ------------------------------------------------------------------------------------------------- driving them
@dataclass
class Shell:
    """Something on its way through the air, that bursts where it comes down."""
    p: tuple
    vel: tuple
    what: str
    damage: float
    burst: float
    side: str  # whose: a people, or "you"
    by: int = -1  # the mob that fired it (0: you; -1: a ship)
    left: float = 6.0
    goal: tuple = ()
    heavy: float = 0.0  # how much it falls
    sham: bool = False  # it's a friend's, and only to be seen here


class Pilots(genome.Unbroken, colossus.Treads, spacecar.Hover):
    """What an Outland has of them."""

    mech = None  # the one you're in: one of u.mechs
    capacitor, dropping, shield_up, hips, gliding, stepped, swing = 1.0, False, False, None, False, 0.0, 0.0
    # driven with a stick for the legs and one for the body: how hard the legs are told to turn (-1 to 1, right); None:
    # they come round to where you look. (It's a car's wheel, too.) Then which side's weapons are to fire (left, right),
    # and which of arsenal()
    by_legs, sides, armed, marked = None, (False, False), "", 0

    def _mech_start(self):
        self.mech, self.shells, self.loads, self.cool, self.kicks = None, [], {}, {}, {}
        self.capacitor, self.dropping, self.shield_up, self.hips, self.gliding = 1.0, False, False, None, False
        self.stepped, self.swing, self.burnt, self.twist, self.raising = 0.0, 0.0, 0.0, 0.0, None
        self.gun, self.flying, self.guarded = 0.0, False, 0.0

    @property
    def works(self):
        return self.f.setdefault("works", [])

    def edge(self):
        """How high the air goes, as far as jets are concerned (metres)."""
        return max(2000.0, self.info["air"] * 1.2)

    # ------------------------------------------------------------------ yours that stand about
    def _mechs_about(self):
        """For _around: those you left on this planet stand where they were left, as mobs."""
        self._treads_about()
        there = {m.look["own"]: m for m in self.mobs.values() if m.look.get("own")}
        for q in self.u.mechs:
            m = there.pop(q["id"], None)
            here = self.cave is None and q["at"][:2] == [self.system, self.body] and q is not self.mech
            if m is not None and q["who"] == "genome":
                m.down = min(m.down, 5.0)  # (it stays)
                if m.mode == "down" and q["health"] > 0:  # (it's whole again)
                    del self.mobs[m.id]
                    m = None
            if here and m is None and math.dist(q["at"][2:], self.up) * self.R < 900 and (q["health"] > 0 or
                                                                                          q["who"] == "genome"):
                d = tuple(q["at"][2:])
                s = spec(q["kind"], q["who"])
                m = self._mob("mech", mul(d, self.R + self.high(d)), 1, s.health, size=s.tall, name=q["name"],
                              look=self.mech_look(q["kind"], q["who"], q["arms"], "you", own=q["id"],
                                                  lost=q.setdefault("lost", []), paint=q.get("paint", 0)))
                m.health = s.health * q["health"]
                if m.health <= 0:
                    m.mode, m.clip, m.down = "down", "down", 5.0
                if q["way"]:
                    m.way = tuple(q["way"])
            elif m is not None and here:
                q["health"], q["at"][2:], q["way"] = max(0.0, m.health / m.most), list(unit(m.p)), list(m.way)
                if math.dist(m.p, self.p) > 1100:
                    if q["order"] == "follow":
                        q["at"][2:] = list(self.put_flat(self.up, 14.0, 14.0))
                    del self.mobs[m.id]
            elif m is not None:
                del self.mobs[m.id]
        for m in there.values():
            del self.mobs[m.id]

    @staticmethod
    def mech_look(kind, who, arms, side, **more):
        return dict(mech=kind, who=who, arms=dict(arms), side=side, wait={}, load={}, kick={}, step=0.0, twist=0.0,
                    pitch=0.0, **more)

    def _mechs_near(self):
        """For near(): what can be climbed into, or taken."""
        from .outland import Thing
        out = []
        if self.riding or self.cave is not None:
            return out
        for m in self.mobs.values():
            if m.kind == "mech" and m.mode == "down" and m.look["who"] == "genome" and m.look.get("own"):
                if math.dist(m.p, self.p) < 6.0 + m.size * 0.45:
                    left = genome.back_in(self.u, self.u.mech(m.look["own"])) / ds.HOUR
                    out.append(Thing(f"mech{m.id}", "mech", m.p, f"leave the {m.name} be: whole again in {left:.0f} "
                                     f"hours", None, 1, 12.0, dict(mob=m.id)))
                continue
            if m.kind != "mech" or m.mode == "down" or not (m.look.get("own") or m.look.get("empty")):
                continue
            far = 3.0 + m.size * 0.45
            if math.dist(m.p, self.p) < far:
                own = m.look.get("own")
                text = f"climb into the {m.name}" if own else f"take the {m.name}"
                out.append(Thing(f"mech{m.id}", "mech", m.p, text, None, 1, far + 2.0, dict(mob=m.id)))
        return out

    def _use_mech(self, t):
        m = self.mobs.get(t.more["mob"])
        if m is None or m.mode == "down":
            return ""
        if m.whose >= 0 and not self.shared.take(m):
            return ""
        q = self.u.mech(m.look.get("own"))
        if q is None and m.look["mech"] == "giant":
            self._take_giant(m)
            return "mech"
        if q is None:  # somebody else's
            side = m.look["side"]
            q = self.u.new_mech(m.look["mech"], m.look["who"], m.look["arms"], stolen=True, health=m.health / m.most)
            q["at"], q["way"] = [self.system, self.body, *unit(m.p)], list(m.way)
            m.look.update(own=q["id"], side="you", empty=False)
            if q["kind"] == "colossus":
                q["ends"] = m.look.pop("ends", self.u.time + colossus.ENDS[0])
            if q["who"] == "genome":
                q["stolen"] = False
                self._took_vault()
                m.look["lost"] = q.setdefault("lost", [])
            self.events.append(("stolen", q, side))
            self.u.note("steal", q["kind"])
            if side in self.u.you.likes and not m.look.get("spoils"):
                self.u.liked(side, -0.12)
            for o in self.mobs.values():
                if o.site and o.site == m.site and o.mode != "down" and (o.kind in ("raider", "warden") or
                                                                        o.kind == "mech" and not o.look.get("own")):
                    o.mode, o.t = "fight", 0.0
                    o.look["angry"] = True
            m.site = ""
        return "mech" if self.climb(q) else ""

    def climb(self, q):
        """Into a mech of yours that stands here."""
        if self.cave is not None or q["at"][:2] != [self.system, self.body] or q["health"] <= 0:
            return False
        if self.riding:
            self.get_off()
        for m in [m for m in self.mobs.values() if m.look.get("own") == q["id"]]:
            q["health"], q["at"][2:], q["way"] = m.health / m.most, list(unit(m.p)), list(m.way)
            del self.mobs[m.id]
        d = tuple(q["at"][2:])
        self.riding, self.mount, self.mech, self.vel = True, None, q, ZERO
        self.burnt = 0.0
        self.up = unit(d)
        self.p = mul(self.up, self.R + self.high(self.up))
        self.ahead = self.hips = self._flat(tuple(q["way"]) if q["way"] else self.ahead)
        self.capacitor, self.dropping, self.pitch, self.stepped = 1.0, False, 0.0, 0.0
        self.gun, self.flying = 0.0, False
        self.by_legs, self.sides, self.armed, self.marked = None, (False, False), "", 0
        self.loads, self.cool, self.kicks = {}, {}, {}
        q["order"] = "hold"
        return True

    def _leave_mech(self):
        """For get_off(): you're out, beside it, and it stands there."""
        q = self.mech
        if q is None:
            return
        self.mech, self.dropping, self.shield_up, self.gliding, self.riding = None, False, False, False, False
        q["at"], q["way"] = [self.system, self.body, *self.up], list(self.hips or self.ahead)
        s = spec(q["kind"], q["who"])
        self.p = add(self.p, self.right(), 2.0 + s.tall * 0.35)
        self.up = unit(self.p)
        self.p = mul(self.up, max(size(self.p), self.R + self.high(self.up)))
        self.vel = ZERO
        self._mechs_about()

    def order_mech(self, q, order):
        """follow (somebody of your crew drives it) or hold. "" or why not."""
        if order == "follow" and q["order"] != "follow" and not self.u.pilots():
            return "Nobody of your crew's free to drive it"
        q["order"] = order
        for m in self.mobs.values():
            if m.look.get("own") == q["id"]:
                m.home, m.goal = m.p, ()
        return ""

    def set_down_mech(self, q, d=None):
        """Out of a ship that's landed by you (or anywhere: d), to stand on the ground."""
        q["ship"], q["order"] = 0, "hold"
        q["at"] = [self.system, self.body, *(d or self.put_flat(self.up, 9.0, 9.0))]
        q["way"] = list(self.ahead)
        self._mechs_about()

    def drop(self, q, d=None):
        """From orbit, with you inside: it falls, and comes down on its feet. A heavy one's jets last it just as far as
        the ground; the others would break. Whether it can."""
        if q["kind"] not in ("heavy", "colossus") or q["health"] <= 0:
            return False
        q["ship"] = 0
        self.go_to(d or self.up)
        q["at"] = [self.system, self.body, *self.up]
        if not self.climb(q):
            return False
        self.dropping, self.on = True, False
        self.p = mul(self.up, self.R + self.high(self.up) + max(1600.0, min(4200.0, self.edge() * 0.8)))
        self.vel = mul(self.up, -FALL)
        self.pitch = -0.9
        self.events.append(("drop", q))
        return True

    # ------------------------------------------------------------------ how it goes
    def _go_mech(self, dt, move, run, jump):
        """For _go: your mech's way of getting about."""
        q = self.mech
        s = spec(q["kind"], q["who"])
        if s.gift == "hover":
            return self._go_car(q, s, dt, move, run, jump)
        if s.gift in ("wheels", "glide"):
            return self._drive(q, s, dt, move, run, jump)
        self.up = unit(self.p)
        self.ahead = self._flat(self.ahead)
        self.hips = self._flat(self.hips or self.ahead)
        # the hips come round after the shoulders, which can't be turned further than so far
        side = cross(self.hips, self.up)
        a = math.atan2(-dot(self.ahead, side), dot(self.ahead, self.hips))
        turn = max(-s.turn * dt, min(s.turn * dt, a)) if self.by_legs is None else 0.0
        if self.by_legs:  # (all of it turns)
            round_ = ds.qabout(self.up, -s.turn * dt * max(-1.0, min(1.0, self.by_legs)))
            self.ahead, self.hips = ds.qturn(round_, self.ahead), ds.qturn(round_, self.hips)
        self.hips = unit(ds.qturn(ds.qabout(self.up, turn), self.hips))
        most = 1.9 if q["kind"] != "tank" else math.pi
        if abs(a - turn) > most:
            self.ahead = self._flat(ds.qturn(ds.qabout(self.up, math.copysign(most, a)), self.hips))
        self.twist = max(-most, min(most, a - turn))
        x, z = move
        n = math.hypot(x, z)
        if n > 1:
            x, z = x / n, z / n
        ground = self.R + self.high(self.up)
        off = size(self.p) - ground
        rise = dot(self.vel, self.up)
        flat = sub(self.vel, mul(self.up, rise))
        top = s.speed[1 if run else 0]
        deep = max(0.0, self.R - size(self.p)) if self.sea else 0.0
        self.water = 0.0  # (its pilot's dry)
        if deep > s.tall * 0.25:
            top *= 0.5
        light, high = q["kind"] == "light", off > 0.6
        ours = q["who"] == "genome"
        if ours:
            self._guard_step(q, dt)
            if any(p.startswith("leg") for p in q.get("lost", ())):
                top *= 0.3
        jet = light and jump and self.capacitor > 0.01 and not self.dropping
        leap = s.gift == "leap" and jump and self.capacitor > 0.01 and not self.dropping
        if s.gift in ("flight", "ship"):
            self.flying = not self.dropping and (jump or self.flying and off > 0.6)
        edge, drag = self.edge(), 18.0 if self.info["air"] else 4.0
        if self.flying:
            jet = True
        elif leap:  # so many metres, up and along together
            jet = True
            self.burnt += dt
            rise = min(42.0, rise + (self.gravity + 60.0) * dt)
            self.capacitor = max(0.0, self.capacitor - size(self.vel) * dt / genome.LEAP)
        elif s.gift == "leap":
            self.burnt, self.capacitor = 0.0, min(1.0, self.capacitor + dt / genome.AGAIN)
        elif jet:
            self.burnt += dt  # (it pushes harder the longer it's held)
            climb = min(700.0, math.sqrt(2.0 * (self.gravity + drag) * max(0.0, edge - off)))
            rise += max(-(self.gravity + drag) * dt, min((14.0 + 2.5 * self.burnt) * dt,
                                                         climb - rise)) + self.gravity * dt
            self.capacitor = max(0.0, self.capacitor - dt / BURN)
        else:
            self.burnt = 0.0
            k = 2.0 if s.gift == "coils" else 1.0
            self.capacitor = min(1.0, self.capacitor + dt * k / (FILL_UP if high else FILL))
        self.jetting = jet
        on = self.ahead if self.by_legs is None else self.hips
        want = add(mul(cross(on, self.up), x * top), on, z * top)
        grip = s.grip
        if high:
            grip = 0.5
            if light:
                want, grip = mul(want, 2.4), 0.9 if jet else 0.35
            elif s.gift == "leap":
                want, grip = mul(want, 5.5 if jet else 3.0), 1.4 if jet else 0.5
        self.gliding = bool(s.gift == "wings" and high and not jet and rise < 2.0 and off > 3.0)
        rise -= self.gravity * dt
        if self.flying:
            want, up_ = self._fly_genome(dt, x, z, run, jump, off)
            grip = 2.2
            rise += (up_ - rise) * min(1.0, dt * 3.0)
        if high and not jet and not self.dropping:  # (there's air to hold it back)
            rise = max(0.0, rise - drag * dt) if rise > 0 else rise + min(0.0, rise + 140.0) * -min(1.0, dt * 0.8)
        if self.gliding:  # height for distance, wherever it looks
            fast = 46.0 + 40.0 * max(0.0, -self.pitch)
            want, grip = mul(self.ahead, fast), 1.2
            rise = max(rise, -3.0 - 34.0 * max(0.0, -self.pitch))
        if self.dropping:
            want, grip = add(mul(self.right(), x * 40.0), self.ahead, z * 40.0), 1.0
            left = off - 14.0 * max(1.0, s.tall / 40.0)
            rise = -min(FALL, max(9.0, math.sqrt(max(0.0, 2 * 85.0 * left)) + 9.0))
        elif light and not ours and high and rise < -SAFE["light"] * 0.7 and not jet and self.capacitor > 0.004:
            stop = rise * rise / 50.0
            if off < stop + 6.0:  # it lands itself, while there's anything to do it with
                rise += (self.gravity + 30.0) * dt
                self.capacitor = max(0.0, self.capacitor - dt / BURN)
                self.jetting = True
        flat = add(flat, sub(want, flat), min(1.0, grip * dt))
        if off < 0.6 and not self.dropping:  # steep ground
            v = self.slope(self.up, 3.0)
            k = dot(unit(flat, self.ahead), sub(v, mul(self.up, dot(v, self.up)))) if size(flat) > 0.2 else 0.0
            flat = mul(flat, 1.0 + max(-0.6, min(0.1, k * 1.3)) * min(1.0, dt * 6))
        step = mul(flat, dt)
        if s.kind not in MIGHT:  # (those go straight through whatever's there)
            step = self._clear(self.p, step, 0.9 + s.tall * 0.12)
            step = self._works_clear(self.p, step, 0.9 + s.tall * 0.12)
        if self.sea:  # (no deeper than its chest)
            d = unit(add(self.p, step))
            if self.high(d) < -s.tall * 0.6 and self.high(d) < self.high(self.up) and not high:
                step, flat = ZERO, ZERO
        self.vel = add(flat, self.up, rise)
        self.p = add(add(self.p, step), self.up, rise * dt)
        self.up = unit(self.p)
        ground = self.R + self.high(self.up)
        h = size(self.p)
        self.on = False
        if h <= ground + (0.5 if rise <= 0.01 and off < 0.6 else 0.0):
            if self.dropping:
                self._crater(s)
                ground = self.R + self.high(self.up)
            elif ours:
                if rise < -24.0 and q["kind"] == "heavy":  # whatever it comes down on
                    self.events.append(("stomp", self.p, s.tall * 1.6))
                    self.burst(self.p, 420.0, 16.0, "you", 0, self_too=False)
                elif rise < -7.0:
                    self.events.append(("stomp", self.p, s.tall))
            elif -rise > SAFE[q["kind"]]:
                self.hurt((-rise - SAFE[q["kind"]]) * s.health * 0.012, "fall")
            elif rise < -7.0:
                self.events.append(("stomp", self.p, s.tall))
            self.p, self.on = mul(self.up, ground), True
            self.vel = sub(self.vel, mul(self.up, min(0.0, rise)))
        self.speed = size(sub(self.vel, mul(self.up, dot(self.vel, self.up))))
        if self.on:
            before = self.stepped
            self.stepped += self.speed * dt / (s.tall * 0.55) * (1 if dot(self.vel, self.hips) >= 0 else -1)
            if int(self.stepped * 2) != int(before * 2) and self.speed > 0.5 and s.gift != "tracks":
                self.events.append(("tread", self.p, s.tall))
                for m in list(self.mobs.values()):  # (small things ought to get out of the way)
                    if m.mode != "down" and m.kind in ("beast", "raider", "warden") and not m.pet and \
                            m.size < max(3.0, s.tall * 0.1) and \
                            math.dist(m.p, self.p) < s.tall * 0.16 + 0.6 and s.kind != "light":
                        self.strike(m, 400.0 * MIGHT.get(s.kind, 1.0))
        self.clip = "sit"
        if self.mech is not None:
            q["at"], q["way"] = [self.system, self.body, *self.up], list(self.hips)
        self.f["at"] = [self.system, self.body, *self.up]
        self._treads_step(q)

    def _crater(self, s):
        """It's down, from orbit, and whatever stood there knows it."""
        self.dropping = False
        self.vel = ZERO
        k = 1.0 if s.tall < 40 else 4.0
        hole = self.crater(self.up, 12.0, 3.0) if s.tall < 40 else self.crater(self.up, s.tall * 0.36, s.tall * 0.085)
        self.events.append(("crater", self.p, 18.0 * k, hole))
        self.burst(self.p, 900.0 * k * k, 24.0 * k, "you", 0, self_too=False, digs=False)
        self.pitch = 0.0

    # ------------------------------------------------------------------ what it does
    def _act_mech(self, dt, fire, dig):
        """For _act: fire for its arms and chest, dig for its shoulders (or the shields it has there)."""
        q = self.mech
        s = spec(q["kind"], q["who"])
        for k in list(self.kicks):
            self.kicks[k] = max(0.0, self.kicks[k] - dt * 4.0)
        for k in list(self.cool):
            self.cool[k] -= dt
        self._heal(q, s, dt)
        self.shield_up = s.gift == "domes" and dig and self.capacitor > 0.03
        if self.shield_up:
            self.capacitor = max(0.0, self.capacitor - dt / 16.0 - dt / FILL)
        if self.swing:
            before, self.swing = self.swing, self.swing + dt / {"light": 0.9, "giant": 1.6,
                                                                "colossus": 2.6}.get(q["kind"], 1.3)
            if before < 0.42 <= self.swing:
                self._lands_blow(s)
            if self.swing >= 1.0:
                self.swing = 0.0
        if s.gift == "leap":
            self._great_gun(q, dt, dig)
        if self.dropping:
            return
        if q["kind"] == "builder":
            self._dig_big(dt, fire or dig)
            return
        if q["kind"] == "giant":
            self._giant_guns(q, s, dt, fire, dig)
            return
        eye, aim = self.eye(), self.aim()
        if s.gift == "hover" and dot(aim, self.hips) < 0.86:  # (it's fixed in the nose)
            return
        m, d = self.ray(eye, aim, 2400.0)
        goal = add(eye, aim, d)
        at = self.mark_at() if m is None else None
        if at is not None and dot(unit(sub(at, eye)), aim) > 0.994:  # (near enough to it: they're trained on it)
            goal = at
        fired = False
        for mount, w in q["arms"].items():
            second = mount.startswith("shoulder") or mount == "roof"
            if s.gift == "flight":  # (it has nothing in its hands)
                second = mount == "shoulder.r"
            if genome.HOLDS.get(mount) in q.get("lost", ()):
                continue
            if self.by_legs is not None:
                pull = (self.armed in ("", self.arm_of(mount)) and
                        (self.sides[mount.endswith(".r")] if mount[-2:] in (".l", ".r") else any(self.sides)))
            else:
                pull = dig if second else fire
            if w and pull and self.cool.get(mount, 0.0) <= 0:
                self._fires(mount, w, s, self.mech_mount(mount), goal, m)
                fired = True
        if fired:
            self._startle(180.0)

    @staticmethod
    def arm_of(mount):
        """Which of arsenal() a mount's in."""
        return {"arm": "arms", "hand": "arms", "shoulder": "shoulders", "chest": "chest", "roof": "roof"}.get(
            mount.split(".")[0], "gun")

    def arsenal(self):
        """What the mech you're in has to choose from with a button: "" (all of it), then "arms", "shoulders", "chest",
        "gun" and "roof", if it has more than one of them, and what it's been given ("shields", "beam")."""
        q = self.mech
        if q is None or q["kind"] == "giant":            # (its shoulders and its arm go by the sides)
            return [""]
        has = []
        for mount, w in q["arms"].items():
            if w and genome.HOLDS.get(mount) not in q.get("lost", ()) and self.arm_of(mount) not in has:
                has.append(self.arm_of(mount))
        s = spec(q["kind"], q["who"])
        given = {"domes": ["shields"], "leap": ["beam"]}.get(s.gift, [])
        return ["", *(sorted(has) if len(has) > 1 else []), *given]

    def mark_at(self):
        """The middle of what's marked, or None."""
        m = self.mobs.get(self.marked)
        if m is None or m.mode == "down":
            self.marked = 0
            return None
        return add(m.p, unit(m.p), m.size * 0.5 + m.lift)

    def mark_next(self, far=1600.0):
        """Marks whoever's next of those out to get you, from the nearest to where you look. The Mob, or None."""
        eye, aim = self.eye(), self.aim()
        foes = [m for m in self.mobs.values() if m.mode != "down" and math.dist(m.p, self.p) < far and
                (self.foe_of_yours(m) or m.kind in ("raider", "beast", "warden") and m.mode == "fight" and not m.pet)]
        foes.sort(key=lambda m: -dot(unit(sub(m.p, eye), aim), aim))
        if not foes:
            self.marked = 0
            return None
        ids = [m.id for m in foes]
        if self.marked in ids:                           # (round them all, by where they are about you)
            right = cross(aim, self.up)
            foes.sort(key=lambda m: math.atan2(dot(sub(m.p, eye), right), dot(sub(m.p, eye), aim)))
            ids = [m.id for m in foes]
            self.marked = ids[(ids.index(self.marked) + 1) % len(ids)]
        else:
            self.marked = ids[0]
        return self.mobs[self.marked]

    def mech_mount(self, mount, m=None):
        """About where a weapon is: of the mech you're in, or a mob."""
        if m is None:
            p, up, ahead, tall = self.p, self.up, self.ahead, spec(self.mech["kind"], self.mech["who"]).tall
        else:
            p, up, ahead, tall = m.p, unit(m.p), m.way, m.size
            p = add(p, up, m.lift)
        right = cross(ahead, up)
        high, out, on = {"shoulder.l": (0.95, -0.22, 0.25), "shoulder.r": (0.95, 0.22, 0.25), "chest": (0.6, 0.0, 0.3),
                         "arm.r": (0.55, 0.3, 0.35), "hand.r": (0.5, 0.36, 0.35), "hand.l": (0.5, -0.36, 0.35),
                         "beam": (0.86, 0.06, 0.45), "nose": (0.30, 0.0, 1.95), "turret": (0.7, 0.0, 1.1),
                         "roof": (1.05, 0.12, 0.3)}[mount]
        return add(add(add(p, up, tall * high), right, tall * out), ahead, tall * on)

    def _pace(self, s, mount, w):
        """(seconds till it can fire again, how much more it hurts, how much it strays)."""
        _, _, rate, _, spread, *_ = WEAPONS[w]
        again, hurts = 1.0 / rate, 1.0
        if s.gift == "aim":
            again, spread = again / 1.33, spread * 0.1
        if s.gift == "broad" and mount.startswith("shoulder"):
            again /= 2.0
        if s.gift == "heart" and mount == "chest":
            hurts = 3.0
        return again, hurts, spread

    def _fires(self, mount, w, s, a, goal, m=None, by=None):
        """One shot from a mount, at a place. by: the mob whose it is."""
        _, damage, _, far, _, fast, burst, _, _ = WEAPONS[w]
        again, more, spread = self._pace(s, mount, w)
        r = self.rng
        cool, load = (self.cool, self.loads) if by is None else (by.look["wait"], by.look["load"])
        cool[mount] = again
        if w in AGAIN:
            n = load.get(mount, AGAIN[w][0]) - 1
            if n <= 0:
                cool[mount], n = AGAIN[w][1] * (0.5 if s.gift == "broad" else 1.0), AGAIN[w][0]
            load[mount] = n
        (self.kicks if by is None else by.look["kick"])[mount] = 1.0
        way = unit(add(unit(sub(goal, a), self.ahead), (r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)), spread))
        side, who = ("you", 0) if by is None else (by.look["side"], by.id)
        burst *= 2.5 if s.kind in MIGHT else 1.0
        damage *= MIGHT.get(s.kind, 1.0) * more * (1.25 if by is None and self.f.get("mech_guns") else 1.0)
        if fast:
            v = mul(way, fast)
            self._shell(Shell(a, v, w, damage, burst, side, who, far / fast, goal if "miss" in w else ()))
            self.events.append(("fired", a, add(a, way, 4.0), w, who))
            return
        hit, d, you = self._sees_along(a, way, far, by)
        b = add(a, way, d)
        self.events.append(("beam" if "lance" in w or w == "thrower" else "shot", a, b, w, hit.id if hit else -1 if you
                            else 0))
        if you:
            self.hurt(damage * (0.12 if self.mech is None else 1.0), by.name if by else "")
        elif hit is not None:
            self.strike(hit, damage, by=by)
        if burst and (hit or you or d < far - 1):
            self.burst(b, damage * 0.4, burst, side, who)

    def _sees_along(self, a, way, far, by):
        """(mob, how far, whether it's you) a shot meets."""
        old = self._skip
        self._skip = by.id if by is not None else 0
        m, d = self.ray(a, way, far)
        self._skip = old
        if by is None:
            return m, d, False
        tall, wide = (spec(self.mech["kind"], self.mech["who"]).tall, 0.24) if self.mech else (1.8, 0.25)
        c = add(self.p, self.up, tall * 0.5)
        v = sub(c, a)
        t = dot(v, way)
        if 0 < t < d + 2 and not self.dead:
            off = sub(v, mul(way, t))
            y = dot(off, self.up)
            if abs(y) < tall * 0.55 and dot(off, off) - y * y < (tall * wide)**2:
                return None, t, True
        return m, d, False

    _skip = 0

    def _startle(self, far):
        for m in self.mobs.values():  # everything hears it
            if m.kind == "beast" and not m.pet and m.mode != "fight" and math.dist(m.p, self.p) < far:
                m.mode, m.t = "flee", 7.0
            elif m.kind == "folk" and math.dist(m.p, self.p) < far * 0.4 and m.mode != "flee":
                m.mode, m.t = "flee", 7.0

    def blow(self):
        """A blow with its hand: whether it has one."""
        if self.mech is None or self.swing or not BLOW[self.mech["kind"]][0] or self.dropping:
            return False
        self.swing = 0.001
        return True

    def _lands_blow(self, s, by=None):
        hurt, reach = BLOW[s.kind]
        hurt *= 3.0 if s.gift == "claw" else 1.0
        p, up, way = (self.p, self.up, self.ahead) if by is None else (by.p, unit(by.p), by.way)
        c = add(p, way, reach * 0.6)
        for m in list(self.mobs.values()):
            if m is not by and m.mode != "down" and not m.pet and m.look.get("own") != (self.mech or {}).get("id",
                                                                                                             -1) and \
                    math.dist(m.p, c) < reach * 0.6 + m.size * 0.25:
                if by is None or self.against(by, m):
                    self.strike(m, hurt, by=by)
        self.events.append(("blow", add(add(p, up, s.tall * 0.4), way, reach * 0.7), s.tall))
        if by is not None and self.against(by, None) and math.dist(self.p, c) < reach * 0.7 + 2.0:
            self.hurt(hurt * (0.1 if self.mech is None else 1.0), by.name)

    def _heal(self, q, s, dt):
        rate = {"skin": 1 / 160.0, "heals": 1 / 200.0, "mends": 1 / 240.0}.get(s.gift, 0.0)
        for w in self.works_here():
            if w["kind"] == "bay" and w["done"] >= 1 and math.dist(self.work_at(w), self.p) < 14:
                rate += 1 / 40.0
        if rate and q["health"] < 1.0 and (self.calm > 3.0 or s.gift == "heals"):
            q["health"] = min(1.0, q["health"] + dt * rate)

    def _hurt_mech(self, n, by):
        """For hurt(): it's taken by the mech, not by you."""
        q = self.mech
        s = spec(q["kind"], q["who"])
        if q["who"] == "genome":
            self._hurt_genome(q, n * (0.2 if self.dropping else 1.0), by)
            return
        if self.shield_up:
            n *= 0.08
        if s.gift == "facets":
            n *= 0.5 if self.speed > 3 or not self.on else 0.67
        if self.dropping:
            n *= 0.2
        q["health"] = float(q["health"] - n / s.health)
        self.calm = 0.0
        self.events.append(("dented", by, n / s.health))
        if q["health"] <= 0:
            self._lose_mech(by)

    def _lose_mech(self, by):
        """It's done for, and throws you clear."""
        q = self.mech
        s = spec(q["kind"], q["who"])
        q["health"] = 0.0
        at, way = self.p, self.hips
        self._leave_mech()
        if q in self.u.mechs:
            self.u.mechs.remove(q)
        m = self._mob("mech", at, 1, s.health, size=s.tall, name=q["name"],
                      look=self.mech_look(q["kind"], q["who"], q["arms"], "you"))
        m.health, m.mode, m.clip, m.way = 0.0, "down", "down", way
        self._fell_here(q, m)
        self.vel = add(mul(self.up, 9.0), self.ahead, -4.0)
        self.events.append(("wrecked", q, by))
        self.events.append(("boom", add(at, self.up, s.tall * 0.4), s.tall * 0.8, "mech"))
        self.f["shield"] = max(self.f["shield"], 30.0)
        self.hurt(18.0, "the wreck")

    # ------------------------------------------------------------------ shells, and what bursts
    def _shell(self, s):
        self.shells.append(s)
        if self.shared is not None:
            self.shared.fired(s)

    def _fly_shells(self, dt):
        """Everything in the air goes on, and what's reached something bursts."""
        out = []
        for s in self.shells:
            s.left -= dt
            if s.goal and s.left > 0:  # it finds its way
                fast = size(s.vel)
                s.vel = mul(unit(add(unit(s.vel), unit(sub(s.goal, s.p), unit(s.vel)), min(1.0, 3.0 * dt))), fast)
            if s.heavy:
                s.vel = sub(s.vel, mul(unit(s.p), s.heavy * dt))
            step, fast = mul(s.vel, dt), size(s.vel)
            if s.sham:
                s.p = add(s.p, step)
                if s.left > 0 and size(s.p) > self.R + self.high(unit(s.p)):
                    out.append(s)
                continue
            by = self.mobs.get(s.by) if s.by > 0 else None
            way = unit(s.vel)
            if s.by == 0:  # (yours can't hit you on its way out)
                m, d = self.ray(s.p, way, fast * dt + 0.5)
                you = False
            else:
                m, d, you = self._sees_along(s.p, way, fast * dt + 0.5, by or _Nobody)
            under = self.shielded(s.p, add(s.p, step))
            if under:
                self.events.append(("boom", s.p, s.burst * 0.5, "dome"))
                continue
            low = size(add(s.p, step)) < self.R + self.high(unit(add(s.p, step)))
            if you:
                self.hurt(s.damage * (0.25 if self.mech is None else 1.0), by.name if by else "a shell")
            elif m is not None:
                self.strike(m, s.damage, by=by, whose=s.side)
            if you or m is not None or low or d < fast * dt or s.left <= 0:
                at = add(s.p, way, max(0.0, min(d, fast * dt)))
                if low and not (you or m):
                    u = unit(add(s.p, step))
                    at = mul(u, self.R + self.high(u))
                self.events.append(("boom", at, max(2.0, s.burst), s.what))
                if s.burst:
                    self.burst(at, s.damage * 0.55, s.burst, s.side, s.by)
                continue
            s.p = add(s.p, step)
            out.append(s)
        self.shells = out

    def burst(self, at, damage, wide, side, by, self_too=True, digs=True):
        """Whatever's near is hurt, by how near it is, whoever's side it's on (but a mob's own). On the ground it
        leaves a hole (digs)."""
        if digs:
            self.ploughed(at, damage, wide)
        for m in list(self.mobs.values()):
            if m.mode == "down" or m.id == by or m.pet:
                continue
            d = max(0.0, math.dist(add(m.p, unit(m.p), min(m.size * 0.4, size(sub(at, m.p)))), at) - m.size * 0.2)
            if d < wide:
                self.strike(m, damage * (1 - d / wide), by=self.mobs.get(by) if by > 0 else None, whose=side)
        if self_too:
            d = max(0.0, math.dist(add(self.p, self.up, 1.0), at) - 0.5)
            if self.mech is not None:
                d = max(0.0, d - spec(self.mech["kind"], self.mech["who"]).tall * 0.3)
            if d < wide:
                k = 1.0 if self.mech is not None else 0.30 if side != "you" or by == 0 else 0.6
                self.hurt(damage * (1 - d / wide) * k, "your own guns" if side == "you" else "a shell")
        for w in self.works_here():
            if math.dist(self.work_at(w), at) < wide + WORKS[w["kind"]][3][0] * 0.5 and w["done"] > 0:
                w["hurt"] = w.get("hurt", 0.0) + damage / 9000.0
                if w["hurt"] >= 1.0 and "by" not in w:
                    self.works.remove(w)
                    self.events.append(("boom", self.work_at(w), 12.0, "work"))

    # ------------------------------------------------------------------ the others'
    def against(self, a, b):
        """Whether a mech means harm to a mob (None: you)."""
        side = a.look.get("side", "")
        if b is None:
            return bool(a.look.get("angry")) or side != "you" and self.u.hostile("you", side)
        if b is a or b.mode == "down" or b.look.get("empty") or b.pet:
            return False
        other = b.look.get("side") or {"raider": "reavers", "warden": "wardens"}.get(b.kind, "")
        if not other or b.kind in ("beast", "folk"):
            return False
        if other == "wardens":
            return b.mode == "fight" and side == "you"
        if side == "you" and b.look.get("angry"):
            return True
        return side != other and self.u.hostile(side, other)

    def add_mech(self, kind, who, d, site="", side=None, empty=False, **more):
        """Somebody's, on the ground: a mob of kind "mech"."""
        side = side or who
        who = who if who in PEOPLES or who == "genome" else "league"
        s = spec(kind, who)
        m = self._mob("mech", mul(d, self.R + self.high(d)), self.rng.randrange(1, 7), s.health, size=s.tall,
                      name=s.name,
                      site=site, look=self.mech_look(kind, who, s.mounts, side, empty=empty, **more))
        return m

    def _be_mech(self, m, dt, d):
        """How the others' go about it: and yours, when somebody else is driving."""
        k, r = m.look, self.rng
        s = spec(k["mech"], k["who"])
        for v in (k["wait"], k["kick"]):
            for i in list(v):
                v[i] = max(-1.0, v[i] - dt * (1.0 if v is k["wait"] else 4.0))
        for i in list(k["kick"]):
            k["kick"][i] = max(0.0, k["kick"][i])
        own = self.u.mech(k.get("own"))
        if k.get("empty") or own is not None and own["order"] != "follow" or k["mech"] == "builder" and own is None:
            m.speed, m.clip = 0.0, "idle"
            if m.lift:
                m.lift = max(0.0, m.lift - 12.0 * dt)
            return
        if s.gift in ("skin", "heals"):
            m.health = min(m.most, m.health + m.most * dt / 220.0)
        if k.get("blow"):
            before, k["blow"] = k["blow"], k["blow"] + dt / 1.3
            if before < 0.42 <= k["blow"]:
                self._lands_blow(s, m)
            if k["blow"] >= 1.0:
                k["blow"] = 0.0
        sees = SEES[k["mech"]]
        k["look"] = k.get("look", 0.0) - dt
        if k["look"] <= 0:  # whom to go for
            k["look"] = r.uniform(0.7, 1.4)
            best, prey = sees, 0
            for o in self.mobs.values():
                far = math.dist(o.p, m.p)
                if far < best * (0.5 if o.kind != "mech" else 1.0) and self.against(m, o):
                    best, prey = far, o.id
            if self.against(m, None) and not self.dead and d < min(best, self.shows() * sees):
                prey = -1
            if prey and not k.get("prey"):
                self.events.append(("alarm", m.id))
            k["prey"] = prey
            m.mode = "fight" if prey else "idle"
        prey = k.get("prey", 0)
        o = self.mobs.get(prey) if prey > 0 else None
        if prey > 0 and (o is None or o.mode == "down") or prey < 0 and self.dead:
            k["prey"] = prey = 0
        if not prey:
            self._mech_idles(m, own, s, dt, d)
            return
        goal, tall = (self.p, spec(self.mech["kind"], self.mech["who"]).tall if self.mech else 1.7) if o is None else (
            o.p, o.size)
        far = math.dist(goal, m.p)
        # somewhere to stand: about so far off, and never still for long
        hold = {"light": 90.0, "heavy": 130.0, "tank": 170.0, "colossus": 300.0}.get(k["mech"], 80.0)
        if s.gift == "claw":
            hold = 6.0
        if m.t <= 0:
            m.t = r.uniform(2.0, 5.0)
            up = unit(goal)
            back = unit(sub(m.p, goal), m.way)
            back = unit(sub(back, mul(up, dot(back, up))), m.way)
            a = r.uniform(-0.7, 0.7)
            q = unit(add(goal, add(mul(back, math.cos(a)), cross(up, back), math.sin(a)), hold * r.uniform(0.6, 1.1)))
            m.goal = mul(q, self.R + self.high(q))
            if k["mech"] == "light" and r.random() < 0.4:
                k["hop"] = r.uniform(1.5, 3.0)
        before = m.p
        fast = s.speed[1] * 0.85
        self._mech_walks(m, m.goal or goal, fast, dt, s)
        m.clip = "walk" if math.dist(before, m.p) > 0.2 * dt else "idle"
        if k.get("hop", 0) > 0:
            k["hop"] -= dt
            m.lift = min(26.0, m.lift + 13.0 * dt)
        elif m.lift:
            m.lift = max(0.0, m.lift - 12.0 * dt)
        # its shoulders face whoever it is
        up = unit(m.p)
        eye = add(m.p, up, m.lift + m.size * 0.7)
        to = unit(sub(add(goal, unit(goal), tall * 0.55), eye), m.way)
        flat = unit(sub(to, mul(up, dot(to, up))), m.way)
        want = math.atan2(-dot(flat, cross(m.way, up)), dot(flat, m.way))
        k["twist"] += max(-1.6 * dt, min(1.6 * dt, want - k["twist"]))
        k["pitch"] = max(-0.8, min(1.2, math.asin(max(-1.0, min(1.0, dot(to, up))))))
        if abs(want - k["twist"]) > 0.35:
            return
        if far < BLOW[k["mech"]][1] + 2.0 and BLOW[k["mech"]][0] and not k.get("blow"):
            k["blow"] = 0.001
        if self.hidden(eye, add(goal, unit(goal), tall * 0.6)):
            return
        for mount, w in k["arms"].items():
            if not w or k["wait"].get(mount, 0.0) > 0 or far > WEAPONS[w][3]:
                continue
            miss = far * 0.012 * r.gauss(0, 1) + (0.6 + 0.05 * (self.speed if o is None else o.speed)) * r.gauss(0, 1)
            at = add(add(goal, unit(goal), tall * r.uniform(0.3, 0.8)), cross(up, flat), miss * (0.2 if s.gift == "aim"
                                                                                               else 1.0))
            self._fires(mount, w, s, self.mech_mount(mount, m), at, by=m)
            k["wait"][mount] *= r.uniform(1.5, 2.6)  # (they're no quicker than you are)

    def _mech_walks(self, m, to, speed, dt, s):
        """_walk, but it takes its time turning, and doesn't mind some water."""
        up = unit(m.p)
        v = sub(to, m.p)
        v = sub(v, mul(up, dot(v, up)))
        far = size(v)
        if far > 1.0:
            want = mul(v, 1 / far)
            side = cross(m.way, up)
            a = math.atan2(-dot(want, side), dot(want, m.way))
            turn = max(-s.turn * dt, min(s.turn * dt, a))
            m.way = unit(ds.qturn(ds.qabout(up, turn), m.way))
            m.look["twist"] -= turn
            speed *= max(0.0, math.cos(a)) if abs(a) > 0.3 else 1.0
        else:
            speed = 0.0
        q = unit(add(m.p, m.way, speed * dt))
        h = self.high(q)
        if self.sea and h < -s.tall * 0.4:
            m.speed, m.t = 0.0, 0.0
            return far
        m.p, m.speed = mul(q, self.R + h), speed
        m.look["step"] += speed * dt / (s.tall * 0.55)
        return far

    def _mech_idles(self, m, own, s, dt, d):
        k, r = m.look, self.rng
        k["twist"] *= max(0.0, 1.0 - dt * 1.5)
        k["pitch"] *= max(0.0, 1.0 - dt * 1.5)
        m.lift = max(0.0, m.lift - 12.0 * dt)
        if own is not None:
            if d > 24.0 + s.tall:
                self._mech_walks(m, self.p, s.speed[1] * (1.0 if d > 60 else 0.6), dt, s)
                m.clip = "walk"
            else:
                m.speed, m.clip = 0.0, "idle"
            return
        if m.t <= 0:
            m.t = r.uniform(6, 16)
            a, far = r.uniform(0, 2 * math.pi), k.get("round", 30.0)
            m.goal = self.put(unit(m.home), math.sin(a) * far, math.cos(a) * far)
        if m.goal and self._mech_walks(m, m.goal, s.speed[0] * 0.7, dt, s) > 2.0:
            m.clip = "walk"
        else:
            m.speed, m.clip = 0.0, "idle"

    def shows(self):
        """How far off you're seen: 1, or a part of that."""
        if self.mech is None:
            return 0.45
        s = spec(self.mech["kind"], self.mech["who"])
        if s.gift in ("net", "skin") and self.speed < 0.6 and self.on and self.calm > 1.5:
            return 30.0 / SEES["heavy"] if s.gift == "net" else 0.35
        return 1.0

    def _mech_struck(self, m, n, by, whose):
        """For strike(): how much of it tells, and whether its pilot has had enough."""
        k = m.look
        s = spec(k["mech"], k["who"])
        if s.gift == "facets":
            n *= 0.5 if m.speed > 3 else 0.67
        if s.gift == "domes":  # it holds a shield up while it can
            if self.u.time > k.get("up", 0.0) + 14.0:
                k["up"] = self.u.time
            if self.u.time < k["up"] + 6.0:
                n *= 0.12
        if by is None and whose == "you":
            k["angry"] = True
            if k["side"] in self.u.you.likes and not k.get("told") and not self.u.hostile("you", k["side"]):
                k["told"] = True
                self.u.liked(k["side"], -0.08)
            for o in self.mobs.values():
                if o.kind == "mech" and o.look.get("side") == k["side"] and k["side"] != "you":
                    o.look["angry"] = True
        m.health -= n
        own = self.u.mech(k.get("own")) if k["who"] == "genome" else None
        if own is not None:
            own["health"], own["hurt_at"] = max(0.0, m.health / m.most), self.u.time
            genome.loose(own)
        if m.health <= 0:
            return
        if m.health < m.most * EMPTY and not k.get("own") and not k.get("empty") and not k.get("brave"):
            if self.rng.random() < 0.45:
                k.update(empty=True, spoils=True, prey=0)
                m.mode, m.speed, m.clip = "idle", 0.0, "idle"
                side = cross(m.way, unit(m.p))
                from .universe import FACTIONS
                o = self._mob("raider" if k["side"] == "reavers" else "folk", add(m.p, side, m.size * 0.5), m.seed,
                              60.0,
                              name="Pilot", look=dict(people=FACTIONS[k["who"]]["people"], role="pilot",
                                                      style=FACTIONS[k["who"]]["style"]))
                o.mode, o.t = ("fight" if o.kind == "raider" else "flee"), 20.0
                self.events.append(("bailed", m.id))
            else:
                k["brave"] = True

    def _front_of(self, site, side, home=None):
        """Somebody's part of a battlefield."""
        r = random.Random(f"front-{site.seed}-{side}-{int(self.u.time // 7200)}")
        a = (site.seed % 628) / 100 + (math.pi if home else 0.0)
        some = ["light"] * r.randrange(1, 3) + ["tank"] * r.randrange(1, 3) + ["heavy"] * (r.random() < 0.6)
        if r.random() < 0.25 and self.u.allows("giants"):  # (a great one's been dropped on it, and hasn't long)
            d = self.put_flat(site.d, math.sin(a) * 520.0, math.cos(a) * 520.0)
            if not self.sea or self.high(d) > 0.5:
                m = self.add_mech("colossus", side, d, site.key, ends=self.u.time + r.uniform(300.0, 1200.0))
                m.way, m.home = self._flat(sub(site.p, m.p), unit(m.p)), add(site.p, sub(m.p, site.p), 0.4)
        for i, kind in enumerate([*some, r.choice(("light", "tank"))]):
            far, off = r.uniform(110, 170), (i - len(some) / 2) * 26.0 + r.uniform(-6, 6)
            d = self.put_flat(site.d, math.sin(a) * far + math.cos(a) * off, math.cos(a) * far - math.sin(a) * off)
            if self.sea and self.high(d) < 0.5:
                continue
            last = i == len(some)  # (nobody's in it)
            m = self.add_mech(kind, side, d, site.key, empty=last, spoils=last)
            m.way = self._flat(sub(site.p, m.p), unit(m.p))
            m.home = add(site.p, sub(m.p, site.p), 0.3)

    def _garrison(self, p, ids):
        """A town's: they walk its edge."""
        if p.owner in ("", "you") or not self.u.allows("mechs"):
            return
        r = random.Random(f"garrison-{p.seed}")
        for kind in (["light"] if p.size >= 2 else []) + (["heavy"] if p.size >= 3 else []) + ["tank"] * (p.size >= 2):
            a, far = r.uniform(0, 2 * math.pi), 65.0 + 42.0 * p.size
            for _ in range(8):
                d = self.put_flat(p.way, math.sin(a) * far, math.cos(a) * far)
                if not self.sea or self.high(d) > 1.0:
                    break
                a += 0.8
            m = self.add_mech(kind, p.owner, d, p.id, empty=kind == "tank", round=24.0)
            ids.append(m.id)

    def _mech_falls(self, m, yours):
        """For _falls: what's left of it."""
        k, r = m.look, self.rng
        s = self.sites.get(m.site)
        if yours and s is not None:
            k["yours"] = True
        if s is not None and s.kind == "front" and not any(
                o.site == s.key and o.look.get("side") == k["side"] and o.mode != "down" and not o.look.get("empty")
                for o in self.mobs.values()):  # that side's lost
            won = next((o.look["side"] for o in self.mobs.values() if o.site == s.key and o.mode != "down" and
                        o.kind == "mech" and not o.look.get("empty")), "")
            self.f["taken"][s.key + "!"] = self.u.time
            helped = any(o.site == s.key and o.look.get("yours") and o.look["side"] == k["side"]
                         for o in self.mobs.values())
            self.events.append(("won", s, won, helped))
            if helped:
                self.u.note("clear", s.key)
                if won in self.u.you.likes:
                    self.u.liked(won, 0.06)
                    self.u.you.money += 4000
        self.events.append(("boom", add(m.p, unit(m.p), m.size * 0.4), m.size * 0.8, "mech"))
        own = self.u.mech(k.get("own"))
        if own is not None and own["who"] == "genome":
            own["health"], own["hurt_at"], own["order"] = 0.0, self.u.time, "hold"
            genome.loose(own)
            k["lost"] = own["lost"]
            self.events.append(("disabled", own, ""))
            return
        if own is not None:
            self.u.mechs.remove(own)
            self._fell_here(own, m)
            self.events.append(("say", f"The {m.name} is lost"))
            return
        if yours:
            big = 3 if k["mech"] == "heavy" else 1
            self._get("scrap", r.randrange(4, 9) * big)
            self._get("metal", r.randrange(2, 6) * big)
            self._get("circuit", r.randrange(1, 3) * big)
            self.u.note("mech down", k["mech"])
            if k["side"] == "reavers":
                self.u.you.money += 900 * big

    # ------------------------------------------------------------------ big works
    def works_here(self):
        out = [w for w in self.works if w["on"] == self.key]
        return out if self.shared is None else out + [w for some in self.shared.works.values() for w in some]

    def work_at(self, w):
        d = tuple(w["way"])
        return mul(d, self.R + self.high(d))

    def work_spot(self, kind):
        """(direction, way it faces) of what a builder would put up from where it stands."""
        far = 10.0 + WORKS[kind][3][0] * 0.5
        d = unit(add(self.p, self.ahead, far))
        return d, self._flat(self.ahead, d)

    def may_raise(self, kind):
        """"" or why it can't go up there."""
        if self.mech is None or self.mech["kind"] != "builder":
            return "It takes a builder"
        d, _ = self.work_spot(kind)
        wide = WORKS[kind][3][0]
        if self.sea and self.high(d) < 0.8:
            return "Too wet"
        if self.built(d, wide * 0.5) and self.base_near(80) is None:
            return "This ground's somebody's"
        if dot(self.slope(d, wide * 0.4), d) < 0.86:
            return "Too steep"
        at = mul(d, self.R + self.high(d))
        for w in self.works_here():
            need = (wide + WORKS[w["kind"]][3][0]) * (0.5 if "wall" not in (kind, w["kind"]) else 0.30)
            if math.dist(self.work_at(w), at) < need:
                return "There's something there"
        if any(math.dist(s.p, at) < 40 for s in self.sites.values() if s.kind in ("homestead", "ruin", "wreck",
                                                                                  "cave")):
            return "Somebody else's place"
        from .outland import spend
        return "" if spend(self.u, WORKS[kind][1], False) else "You haven't got what it takes"

    def raise_work(self, kind):
        """Begins one. "" or why not."""
        why = self.may_raise(kind)
        if why:
            return why
        from .outland import spend
        d, way = self.work_spot(kind)
        spend(self.u, WORKS[kind][1])
        self.works.append(dict(kind=kind, on=self.key, way=list(d), face=list(way), done=0.0, t=self.u.time, store={}))
        self.u.note("raise", kind)
        self.events.append(("begun", kind))
        return ""

    def _dig_big(self, dt, on):
        """A builder's own way of digging: whatever's ahead of it, a great deal at a time."""
        self.beam = None
        if not on:
            return
        c = add(self.p, self.ahead, 7.0)
        some = [n for n in self.nodes.values() if math.dist(n.p, c) < 9.0]
        if not some:
            return
        n = min(some, key=lambda n: math.dist(n.p, c))
        self.beam = add(n.p, self.up, 0.7)
        self.dig_t += dt * 3.0
        if self.dig_t >= 1.0:
            self.dig_t = 0.0
            k = min(n.left, 6)
            n.left -= k
            for g, many in self._yield(n, k):
                self._get(g, many)
            if n.left <= 0.5:
                self.nodes.pop(n.key, None)
                self.f["taken"][n.key] = self.u.time
                self.events.append(("broke", n))

    def _works_step(self, dt):
        """What's going up goes up, towers fire, and drills fill their boxes."""
        here = self.works_here()
        if not here:
            return
        builders = [self.p] if self.mech is not None and self.mech["kind"] == "builder" else []
        builders += [m.p for m in self.mobs.values() if m.kind == "mech" and m.look["mech"] == "builder" and
                     m.look.get("own")]
        self.raising = None
        for w in here:
            if "by" in w:  # (it's a friend's: their program sees to it)
                continue
            if w["done"] < 1.0:
                p = self.work_at(w)
                n = sum(math.dist(p, b) < WORK_NEAR for b in builders)
                if n:
                    self.raising = w
                    w["done"] = min(1.0, w["done"] + dt * n / WORKS[w["kind"]][2] * self.peace(p))
                    if w["done"] >= 1.0:
                        w["t"] = self.u.time
                        self.events.append(("raised", w))
                        self.u.note("raised", w["kind"])
                continue
            if w.get("hurt"):  # (it's put right, a little at a time)
                w["hurt"] = max(0.0, w["hurt"] - dt / 900.0 * self.peace(self.work_at(w)))
            if w["kind"] == "tower":
                w["wait"] = w.get("wait", 0.0) - dt
                if w["wait"] <= 0:
                    w["wait"] = 0.9
                    a = add(self.work_at(w), unit(tuple(w["way"])), 13.0)
                    foes = [m for m in self.mobs.values() if m.mode == "fight" and not m.pet and
                            m.look.get("side") != "you"
                            and math.dist(m.p, a) < 260 and (m.kind != "mech" or self.against(m, None))]
                    if foes:
                        m = min(foes, key=lambda m: math.dist(m.p, a))
                        b = add(m.p, unit(m.p), m.lift + m.size * 0.5)
                        self.events.append(("beam", a, b, "lance", m.id))
                        w["aim"] = list(unit(sub(b, a)))
                        self.strike(m, 90.0, whose="tower")

    def _drills(self):
        """For _works: what drills have brought up since."""
        now = self.u.time
        for w in self.works:
            if w["kind"] == "drill" and w["done"] >= 1.0 and now - w["t"] > 10:
                gone, w["t"] = now - w["t"], now
                for g, n in (("ore", gone / 3.0), ("silica", gone / 8.0), ("stone", gone / 5.0),
                             ("crystal", gone / 240.0)):
                    w["store"][g] = min(600.0, w["store"].get(g, 0.0) + n)

    def _works_clear(self, p, step, r):
        """A step, kept out of what's been put up."""
        for w in self.works_here():
            c = self.work_at(w)
            if w["kind"] == "bay" or math.dist(c, p) > 24:
                continue
            if w["kind"] != "wall":
                step, _ = self._round(p, step, tuple(w["way"]), WORKS[w["kind"]][3][0] * 0.42 + r)
                continue
            z, up = self._flat(tuple(w["face"]), tuple(w["way"])), tuple(w["way"])
            x = cross(z, up)
            a, b = sub(p, c), sub(add(p, step), c)
            i, j = dot(b, z), dot(a, z)
            if abs(dot(b, x)) < 8.0 + r * 0.5 and abs(i) < 0.9 + r and dot(b, up) < 5.0:
                step = add(step, z, math.copysign(min(0.9 + r, abs(j)) if abs(j) > 0.2 else 0.9 + r, j) - i)
        return step

    def _walled(self, a, b):
        """Whether a rampart's in the way from a to b."""
        for w in self.works_here():
            if w["kind"] == "wall" and w["done"] > 0.5:
                up, c = tuple(w["way"]), self.work_at(w)
                z = self._flat(tuple(w["face"]), up)
                p, q = sub(a, c), sub(b, c)
                i, j = dot(p, z), dot(q, z)
                if i * j < 0:
                    v = add(p, sub(q, p), i / (i - j))
                    if abs(dot(v, cross(z, up))) < 8.0 and -1.0 < dot(v, up) < 5.0 * w["done"]:
                        return True
        return False

    def _works_near(self):
        from .outland import Thing
        out = []
        for i, w in enumerate(self.works_here()):
            if w["kind"] == "drill" and w["done"] >= 1 and not self.riding and math.dist(self.work_at(w), self.p) < 11:
                out.append(Thing(f"work{i}", "drill", self.work_at(w), "empty the drill's box", None, 0, 9.0,
                                 dict(work=w)))
        return out

    def _empty_drill(self, t):
        got = 0
        s = t.more["work"]["store"]
        for g in list(s):
            n = int(s[g])
            if n:
                k = self._get(g, n)
                s[g] -= k
                got += k
        return "drill" if got else ""

    def shielded(self, a, b):
        """Whether a shell on its way from a to b comes in under a dome."""
        for w in self.works_here():
            if w["kind"] == "dome" and w["done"] >= 1.0:
                c = self.work_at(w)
                if math.dist(a, c) > 60.0 >= math.dist(b, c):
                    return True
        return False

    # ------------------------------------------------------------------ power armour
    @property
    def armoured(self):
        """Whether you've power armour on."""
        a = self.f.get("armour")
        return bool(a and a["on"])

    def buy_armour(self):
        """Yours, for ARMOUR["price"]: whether you could."""
        if self.f.get("armour") or self.u.you.money < ARMOUR["price"] or not self.u.allows("armour"):
            return False
        self.u.you.money -= ARMOUR["price"]
        self.f["armour"] = {"on": True, "plate": 1.0}
        self.u.note("gear", "armour")
        return True


class _Nobody:
    """For shells that no mob fired."""
    id, name, look = 0, "a shell", {"side": ""}
