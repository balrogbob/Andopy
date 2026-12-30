"""Mechs at war: the machines, what they can carry, the battles and the company that lives by them. No drawing.

The art is the mech and armour kits' (kits/mechs.py, kits/powerarmour.py), the ground procibattle.mechfield's.
You lead one walker of a small company for hire, and can climb out of it in power armour to go where it can't:

    from procibattle import mechwar as W
    co = W.Company(seed=3)
    job = co.offers()[0]                            # what's to be done, where, for how much
    fight = co.battle(job)
    while not fight.over:
        fight.step(1 / 60, move=(right, ahead), look=(yaw, pitch), fire=(False, True, False))
        for e in fight.pop_events(): ...            # ("shot", unit, slot), ("down", unit), ("goal", goal)...
    report = co.settle(fight)                       # pay, repairs, salvage, stars

Space: x and z level, y up, headings in radians, 0 along +z, more toward +x (which is on your left as you look along
+z). Everything that moves or shoots is a Unit: fight.you is the one you're in (fight.mech, or fight.pilot on foot),
fight.units all of them, side 0 yours and 1 theirs.

A mech has a torso, two arms and legs, each with its own plating. An arm that goes takes its weapon along; without
its legs a mech can only limp; without its torso it's finished, and its pilot is out on foot. Guns make heat, and at
100 a mech shuts down until it has cooled: water, cold air and a flush of coolant help. A mech that is shut down or
lamed can be boarded by somebody on foot. Autopilot plays: good enough to win, for tests and title screens.
"""

import math
import random

from . import mechfield
from .mechfield import Field, THEMES

TAU = 2 * math.pi
GRAVITY = 16.0

# --------------------------------------------------------------------------- the machines

# h: height; r: how much room it needs; hip: where legs end and torso begins; arm: a shoulder's gun when raised (out,
# up, ahead); hp: torso, each arm, legs; v: m/s; turn: rad/s of the legs; tons: what it can carry; jets
CHASSIS = {
    "raptor": dict(title="Raptor", h=8.7, r=2.6, hip=5.1, arm=(1.73, 6.4, 4.3), eye=7.8, hp=(170, 70, 135), v=13.5,
                   turn=1.7, tons=17, jets=True, cool=9.0, price=0, right="gatling", left="beam", back="none",
                   note="Light, quick and jumps. Its armour is thin."),
    "strider": dict(title="Strider", h=11.0, r=2.6, hip=6.2, arm=(1.65, 7.8, 4.6), eye=9.1, hp=(190, 80, 160), v=12.5,
                    turn=1.5, tons=20, jets=False, cool=9.5, price=5200, right="rifle", left="shield", back="none",
                    note="Long legs and a long view."),
    "striker": dict(title="Striker", h=12.4, r=2.9, hip=6.3, arm=(1.9, 8.2, 4.4), eye=9.8, hp=(240, 105, 200), v=11.5,
                    turn=1.5, tons=24, jets=True, cool=10.5, price=11500, right="blade", left="rifle", back="none",
                    note="Made to close in: jets, and a reactor to spare."),
    "crawler": dict(title="Crawler", h=8.6, r=3.4, hip=2.9, arm=(1.8, 4.7, 4.5), eye=6.2, hp=(300, 110, 350), v=9.0,
                    turn=1.2, tons=27, jets=False, cool=10.0, price=9000, right="cannon", left="gatling", back="none",
                    note="Treads that are hard to stop."),
    "assault": dict(title="Assault", h=13.1, r=3.3, hip=6.2, arm=(2.14, 8.2, 6.0), eye=10.0, hp=(325, 135, 260), v=9.0,
                    turn=1.15, tons=33, jets=False, cool=11.5, price=19000, right="gatling", left="cannon",
                    back="pods", note="Thick plating and three good mounts."),
    "bombard": dict(title="Bombard", h=12.7, r=3.6, hip=5.9, arm=(2.3, 8.1, 7.3), eye=10.1, hp=(415, 160, 310), v=7.5,
                    turn=0.95, tons=42, jets=False, cool=13.0, price=31000, right="cannon", left="cannon",
                    back="cannon", note="The heaviest there is. Bring somebody to keep them off it."),
    # these carry their guns in the hull
    "crab": dict(title="Crab", h=8.6, r=5.0, hip=3.4, arm=(2.16, 6.5, 3.5), eye=5.6, hp=(350, 115, 375), v=9.5,
                 turn=1.3, tons=30, jets=False, cool=12.0, price=None, right="gatling", left="gatling", back="cannon",
                 fixed=True, note="Four legs and a gun on top."),
    "spider": dict(title="Spider", h=8.5, r=5.6, hip=3.6, arm=(1.8, 6.3, 3.6), eye=5.9, hp=(390, 125, 440), v=11.0,
                   turn=1.4, tons=34, jets=False, cool=14.0, price=None, right="gatling", left="gatling",
                   back="beam", fixed=True, note="Six legs: hard to lame."),
}
PLAYABLE = [k for k, c in CHASSIS.items() if not c.get("fixed")]

# tons; harm: a shot's; gap: seconds between shots; v: m/s (None: at once); far: m; heat a shot; ammo; blast: m;
# spread: radians; reach: for what strikes
WEAPONS = {
    "rifle": dict(title="Autocannon", tons=5, harm=6.0, gap=0.24, v=330.0, far=270.0, heat=1.5, ammo=260, spread=0.004,
                  price=1500, note="Steady at any range."),
    "gatling": dict(title="Gatling", tons=6, harm=2.5, gap=0.085, v=300.0, far=190.0, heat=0.62, ammo=900,
                    spread=0.014, price=1900, note="A hose of lead, close to."),
    "cannon": dict(title="Heavy cannon", tons=9, harm=46.0, gap=2.3, v=250.0, far=330.0, heat=11.0, ammo=36,
                   blast=6.0, spread=0.003, price=3200, note="Slow, and worth waiting for."),
    "beam": dict(title="Beam", tons=6, harm=25.0, gap=1.4, v=None, far=290.0, heat=14.0, ammo=None, spread=0.0,
                 price=2600, note="Never runs out, never misses what it points at, and it's hot."),
    "blade": dict(title="Arc blade", tons=4, harm=80.0, gap=1.1, reach=8.5, heat=5.0, ammo=None, price=2300,
                  note="Cuts whatever you can reach."),
    "fist": dict(title="Ram fist", tons=3, harm=52.0, gap=0.9, reach=7.0, heat=3.0, ammo=None, price=900,
                 note="Cheap, light and rude."),
    "shield": dict(title="Shield", tons=5, guard=260.0, heat=0.0, ammo=None, price=1700,
                   note="Hold it up to take the blows from in front."),
    "claw": dict(title="Loading claw", tons=2, harm=34.0, gap=1.0, reach=6.5, heat=2.0, ammo=None, price=300,
                 note="For crates, really."),
    "none": dict(title="Nothing", tons=0, price=0, note=""),
}
BACKS = {
    "pods": dict(title="Missile pods", tons=7, harm=14.0, gap=7.0, v=78.0, far=360.0, heat=16.0, ammo=72, salvo=6,
                 blast=5.0, spread=0.05, price=3400, note="Hold your sight on something until it locks."),
    "cannon": dict(title="Long gun", tons=11, harm=85.0, gap=4.6, v=420.0, far=460.0, heat=24.0, ammo=20, blast=4.0,
                   spread=0.0015, price=5200, note="Reaches across the valley."),
    "beam": dict(title="Turret beam", tons=9, harm=36.0, gap=2.2, v=None, far=320.0, heat=20.0, ammo=None, spread=0.0,
                 price=None, note=""),
    "none": dict(title="Nothing", tons=0, price=0, note=""),
}
SUITS = {  # power armour: right, left and back as for a mech, at a person's size
    "trooper": dict(title="Trooper", h=2.2, hp=70, v=6.4, jets=False, price=0, right="rifle", left="none",
                    back="rocket", note="A rifle and two dozen rockets."),
    "scout": dict(title="Scout", h=2.3, hp=55, v=8.0, jets=True, price=1400, right="smg", left="none", back="rocket",
                  note="Quick, and jumps walls."),
    "engineer": dict(title="Engineer", h=2.4, hp=75, v=6.2, jets=False, price=2200, right="drill", left="fist",
                     back="rocket", mends=0.055, note="Mends your mech when it stands by it."),
    "heavy": dict(title="Heavy", h=2.3, hp=120, v=5.2, jets=False, price=3200, right="gatling", left="fist",
                  back="rocket", note="A gatling on legs."),
    "stealth": dict(title="Stealth", h=2.4, hp=60, v=7.2, jets=False, price=3600, right="rifle", left="blade",
                    back="rocket", unseen=0.45, note="They have to be close to see you."),
}
SMALL = {
    "rifle": dict(title="Rifle", harm=4.0, gap=0.15, v=300.0, far=150.0, heat=0, ammo=400, spread=0.008),
    "smg": dict(title="Carbine", harm=2.8, gap=0.09, v=260.0, far=100.0, heat=0, ammo=500, spread=0.018),
    "gatling": dict(title="Rotary gun", harm=2.6, gap=0.06, v=280.0, far=130.0, heat=0, ammo=900, spread=0.016),
    "drill": dict(title="Drill", harm=9.0, gap=0.2, reach=3.4, heat=0, ammo=None),
    "fist": dict(title="Power fist", harm=30.0, gap=0.8, reach=3.2, heat=0, ammo=None),
    "blade": dict(title="Blade", harm=34.0, gap=0.7, reach=3.4, heat=0, ammo=None),
    "rocket": dict(title="Rockets", harm=26.0, gap=1.5, v=95.0, far=220.0, heat=0, ammo=24, blast=3.5, spread=0.004,
                   salvo=1),
    "none": dict(title="Nothing", tons=0),
    # what tanks and turrets have
    "tank": dict(title="Tank gun", harm=15.0, gap=3.0, v=230.0, far=230.0, heat=0, ammo=None, blast=3.0, spread=0.006),
    "turret": dict(title="Turret gun", harm=9.0, gap=1.2, v=260.0, far=250.0, heat=0, ammo=None, spread=0.006)}
OTHERS = {
    "tank": dict(title="Tank", h=2.8, r=2.6, hp=60, v=8.0, turn=1.2, gun="tank"),
    "turret": dict(title="Gun turret", h=2.7, r=2.0, hp=75, v=0.0, turn=1.6, gun="turret"),
    "truck": dict(title="Lorry", h=2.8, r=2.4, hp=150, v=6.2, turn=1.0, gun=None),
    "target": dict(title="Target", h=2.6, r=2.4, hp=45, v=0.0, turn=0.0, gun=None)}
PAINTS = ["olive", "sand", "grey", "white", "navy", "teal", "red", "orange", "yellow", "black", "camo", "snow", "gold"]
RIVALS = [("Kestrel Ridge Irregulars", "red"), ("the Tallow Street Guns", "black"), ("Oxbow Security", "navy"),
          ("the Marrowdale Levy", "grey"), ("Sons of the Kiln", "orange")]
ACES = ["Widow Tarrant", "Old Nettle", "Bram Oakhollow", "Sister Flint", "The Tinker", "Colonel Rook"]
LEVELS = {"easy": dict(harm=0.2, aim=1.6, many=0.8), "normal": dict(harm=0.35, aim=1.1, many=1.0),
          "hard": dict(harm=0.55, aim=0.8, many=1.2)}
MOUNT = 0.45                            # seconds to climb in or out
FLUSH = 45.0                            # heat a flush of coolant takes
DEEP_FOR = {False: mechfield.DEEP, True: 1.2}                   # the water a machine and a person can wade
# metres a full stride covers, from the kits' rigs
STRIDE = dict(assault=2.54, striker=2.55, bombard=2.38, raptor=2.32, strider=2.55, crab=2.25, spider=2.0, crawler=2.0)


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _turn(a):
    """An angle brought to -pi..pi."""
    return (a + math.pi) % TAU - math.pi


def ahead(yaw, pitch=0.0):
    """The unit vector a heading and a pitch point along."""
    c = math.cos(pitch)
    return (math.sin(yaw) * c, math.sin(pitch), math.cos(yaw) * c)


def new_mech(chassis, paint="olive", **fit):
    """A mech as the company keeps it: chassis, paint, what's fitted, and how worn each part is (0 whole, 1 gone)."""
    c = CHASSIS[chassis]
    m = dict(chassis=chassis, paint=paint, right=c["right"], left=c["left"], back=c["back"], sinks=0, plate=0,
             wear=dict(torso=0.0, right=0.0, left=0.0, legs=0.0))
    m.update(fit)
    return m


def weight(m):
    """What a mech's fittings weigh, tons."""
    return (WEAPONS[m["right"]]["tons"] + WEAPONS[m["left"]]["tons"] + BACKS[m["back"]]["tons"] + m["sinks"]
            + m["plate"])


def room(m):
    """The tons still free (less than nothing: too heavy)."""
    return CHASSIS[m["chassis"]]["tons"] - weight(m)


# --------------------------------------------------------------------------- what fights

class Gun:
    """A weapon in its place: slot (right, left, back), name, spec, ammo, wait (seconds to its next shot)."""

    def __init__(self, slot, name, spec):
        self.slot, self.name, self.spec = slot, name, spec
        self.ammo, self.wait = spec.get("ammo"), 0.0
        self.kick = 0.0                                         # 1 as it fires, dying away: for drawing
        self.guard = spec.get("guard", 0.0)                     # what a shield has left

    @property
    def dry(self):
        return self.ammo is not None and self.ammo <= 0

    @property
    def ready(self):
        """0 just fired .. 1 ready."""
        return 1.0 - _clamp(self.wait / max(self.spec.get("gap", 1.0), 1e-6), 0.0, 1.0)

    @property
    def strikes(self):
        return "reach" in self.spec


class Unit:
    """Something on the field. kind: "mech", "suit", "tank", "turret", "truck" or "target"; name: its chassis or suit.

    x, y, z its feet; yaw the legs' heading; look and pitch where it's looking; face the torso's heading, which
    follows look; v its speed (backwards is negative); phase its walk cycle; up how far off the ground; hp and full
    {part: left}; heat 0..100; shut seconds of shutdown left; raise_ {slot: 0..1}, how far each arm is up."""

    _count = 0

    def __init__(self, kind, name, x, z, yaw=0.0, side=1, fit=None, field=None):
        Unit._count += 1
        self.id = Unit._count
        self.kind, self.name, self.side = kind, name, side
        self.x, self.z = float(x), float(z)
        self.y = field.ground(x, z) if field is not None else 0.0
        self.yaw = self.look = self.face = float(yaw)
        self.pitch, self.v, self.vy, self.up, self.phase, self.stride = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
        self.heat, self.shut, self.fuel, self.crouch = 0.0, 0.0, 1.0, 0.0
        self.aside = 0.0                                        # how fast it steps to its right
        self.dead, self.gone, self.hurt_at = False, 0.0, -99.0
        self.raise_ = dict(right=0.0, left=0.0, back=0.0)
        self.guns, self.lock, self.target = {}, 0.0, None
        self.fit = fit
        self.paint = (fit or {}).get("paint", "red")
        self.title = name
        self.role, self.mind = "", None
        self.guarding = False
        self.marked = False                                     # one the mission is about
        self.boss = False
        self.jets_on = False
        if kind == "mech":
            c = self.spec = CHASSIS[name]
            fit = self.fit = fit or new_mech(name)
            k = 1.0 + 0.05 * fit["plate"]
            t, a, lg = (v * k for v in c["hp"])
            self.full = dict(torso=t, right=a, left=a, legs=lg)
            self.hp = {p: self.full[p] * (1.0 - fit["wear"][p]) for p in self.full}
            self.h, self.r, self.title = c["h"], c["r"], c["title"]
            self.cool = c["cool"] + 1.5 * fit["sinks"]
            for slot in ("right", "left"):
                if fit[slot] != "none" and self.hp[slot] > 0:
                    self.guns[slot] = Gun(slot, fit[slot], WEAPONS[fit[slot]])
            if fit["back"] != "none":
                self.guns["back"] = Gun("back", fit["back"], BACKS[fit["back"]])
        elif kind == "suit":
            c = self.spec = SUITS[name]
            self.full = dict(torso=float(c["hp"]))
            self.hp, self.h, self.r, self.cool, self.title = dict(self.full), c["h"], 0.55, 0.0, c["title"]
            for slot in ("right", "left", "back"):
                if c[slot] != "none":
                    self.guns[slot] = Gun(slot, c[slot], SMALL[c[slot]])
        else:
            c = self.spec = OTHERS[kind]
            self.full = dict(torso=float(c["hp"]))
            self.hp, self.h, self.r, self.cool, self.title = dict(self.full), c["h"], c["r"], 0.0, c["title"]
            if c["gun"]:
                self.guns["right"] = Gun("right", c["gun"], SMALL[c["gun"]])

    # -- how it is

    @property
    def lame(self):
        return self.kind == "mech" and self.hp["legs"] <= 0

    @property
    def helpless(self):
        """Open to being boarded."""
        return self.kind == "mech" and not self.dead and (self.shut > 0.3 or self.lame)

    @property
    def whole(self):
        """0..1: how much of it is left, the torso counting most."""
        if self.kind != "mech":
            return max(0.0, self.hp["torso"] / self.full["torso"])
        part = {p: max(0.0, self.hp[p] / self.full[p]) for p in self.hp}
        return 0.55 * part["torso"] + 0.25 * part["legs"] + 0.1 * part["right"] + 0.1 * part["left"]

    @property
    def top_speed(self):
        v = self.spec["v"]
        if self.kind == "mech":
            v *= 1.0 - 0.12 * _clamp(weight(self.fit) / self.spec["tons"], 0.0, 1.0)
            if self.lame:
                v *= 0.28
        return v

    def eye(self):
        """Where it sees from."""
        if self.kind == "mech":
            up = self.spec["eye"] * (1.0 - 0.3 * self.crouch)
        else:
            up = self.h * 0.88
        return (self.x, self.y + up, self.z)

    def middle(self):
        """What to aim at."""
        up = (self.spec["hip"] + self.h) * 0.5 if self.kind == "mech" else self.h * 0.6
        return (self.x, self.y + up, self.z)

    def muzzle(self, slot):
        """Where a weapon's shots come out."""
        s, c = math.sin(self.face), math.cos(self.face)
        if self.kind == "mech":
            out, up, fore = self.spec["arm"]
            if slot == "back":
                out, up, fore = (0.0, self.h * 0.93, 1.5) if not self.spec.get("fixed") else (0.0, 7.0, 7.0)
        elif self.kind == "suit":
            out, up, fore = (0.38, 1.5, 1.0) if slot != "back" else (0.3, 2.0, 0.3)
        else:
            out, up, fore = 0.0, self.h * 0.72, 4.0
        out = -out if slot == "right" else 0.0 if slot == "back" and self.kind != "suit" else out
        rise = math.sin(self.pitch) * fore * 0.8
        return (self.x + s * fore + c * out, self.y + up + rise, self.z + c * fore - s * out)

    def part_at(self, x, y, z):
        """Which part something at a point has hit."""
        if self.kind != "mech":
            return "torso"
        if y - self.y < self.spec["hip"] * 0.92:
            return "legs"
        side = (x - self.x) * math.cos(self.face) - (z - self.z) * math.sin(self.face)
        if abs(side) > self.spec["arm"][0] * 0.72:
            return "left" if side > 0 else "right"
        return "torso"


class Shot:
    """Something in the air. what: the weapon's name; x, y, z; way (unit vector); left: metres it has yet to go."""

    __slots__ = ("what", "spec", "by", "side", "x", "y", "z", "way", "v", "left", "wall", "target", "age", "scale",
                 "slot")

    def __init__(self, what, spec, by, at, way, wall, target=None, scale=1.0, slot="right"):
        self.what, self.spec, self.by, self.side, self.slot = what, spec, by, by.side, slot
        self.x, self.y, self.z = at
        self.way, self.v, self.left, self.wall = way, spec["v"], spec["far"], wall
        self.target, self.age, self.scale = target, 0.0, scale


class Goal:
    """Something to be done: kind ("destroy", "use", "reach", "hold", "kill", "carry", "convoy"), label, x and z, and
    what it's about (box, unit). done, and got 0..1 of the way there."""

    def __init__(self, kind, label, x=0.0, z=0.0, box=None, unit=None, r=8.0):
        self.kind, self.label, self.x, self.z, self.box, self.unit, self.r = kind, label, x, z, box, unit, r
        self.done, self.got = False, 0.0

    def at(self):
        if self.unit is not None:
            return self.unit.x, self.unit.y + self.unit.h, self.unit.z
        if self.box is not None:
            return self.box.x, self.box.y + self.box.h, self.box.z
        return self.x, None, self.z


class Mind:
    """What somebody not at your keys is thinking."""

    def __init__(self, rng, post=None, aim=1.0):
        self.rng, self.post, self.aim = rng, post, aim
        self.wait = rng.random() * 0.4                          # to its next thought
        self.see, self.known, self.route, self.route_at = None, None, [], -99.0
        self.turn = 1 if rng.random() < 0.5 else -1             # which way round it circles
        self.turn_at = 0.0
        self.off = [rng.uniform(-1, 1), rng.uniform(-1, 1)]     # how far out its aim is, wandering
        self.burst, self.move, self.want = 0.0, (0.0, 0.0), None
        self.stuck, self.last = 0.0, None
        self.follow, self.want_at, self.target_box, self.route_to = None, None, None, None
        self.alert = False
        self.rest, self.nerve = 1.0, rng.uniform(78, 104)       # how near to boiling over it lets itself get


def _meets(q, o, way, far):
    """How far along a line (o, the unit vector way) it meets a unit, or None within far metres. Units are upright
    cylinders."""
    ox, oz = o[0] - q.x, o[2] - q.z
    a = way[0] * way[0] + way[2] * way[2]
    c = ox * ox + oz * oz - q.r * q.r
    lo, hi = q.y - 0.3, q.y + q.h * (1.0 - 0.3 * q.crouch)
    if a < 1e-9:
        if c > 0:
            return None
        t0, t1 = 0.0, far
    else:
        b = ox * way[0] + oz * way[2]
        if c > 0 and b > 0:
            return None
        k = b * b - a * c
        if k < 0:
            return None
        k = math.sqrt(k)
        t0, t1 = max(0.0, (-b - k) / a), min(far, (-b + k) / a)
    if abs(way[1]) > 1e-9:
        ta, tb = (lo - o[1]) / way[1], (hi - o[1]) / way[1]
        t0, t1 = max(t0, min(ta, tb)), min(t1, max(ta, tb))
    elif not lo <= o[1] <= hi:
        return None
    return t0 if t0 <= t1 and t0 <= far else None


# --------------------------------------------------------------------------- the battle

class Battle:
    """One job, from the drop to the end of it. See the module's docstring; job is one of Company.offers()."""

    def __init__(self, job, mech=None, suit="trooper", level="normal", wing=None):
        self.job, self.kind, self.level = job, job["kind"], LEVELS[level]
        self.rank = job["rank"]
        self.rng = random.Random(job["seed"] * 7919 + 17)
        self.field = Field(job["theme"], job["kind"], job["seed"])
        self.t, self.over, self.won, self.reason = 0.0, False, False, ""
        self.units, self.shots, self.items, self.events, self.goals = [], [], [], [], []
        self._swings = []
        self.swung, self.marked = 0.0, None                     # (step()'s legs, and mark_next())
        self.flushes = 3
        self.kills, self.taken, self.salvage, self.lost_mech = {}, [], [], False
        self.carrying = None
        self.lorries = []
        self.beacon = None                                      # the building you're there to keep
        self._using, self._used, self._paths = 0.0, False, 0
        self._wave, self._empty = 0, 0.0
        self.boss = None
        self.assist = 0.0
        start = self.field.site("start")[0]
        other = self.field.sites[1]
        yaw = math.atan2(other.x - start.x, other.z - start.z)
        self.mech = self.add("mech", (mech or new_mech("raptor"))["chassis"], start.x, start.z, yaw, 0,
                             fit=mech or new_mech("raptor"))
        self.mech.role = "yours"
        self.mech.mind = Mind(self.rng, (start.x, start.z), 1.6)
        self.pilot = None
        self.suit = suit
        self.you = self.mech
        self.wing = None
        if wing:
            self.wing = self.add("mech", wing["chassis"], start.x + 14, start.z - 6, yaw, 0, fit=wing)
            self.wing.role, self.wing.title = "wing", wing.get("name", "Wing")
            self.wing.mind = Mind(self.rng, None, 1.1)
        self.plot = getattr(self, "_" + self.kind)()
        next(self.plot, None)

    # -- putting things on the field

    def add(self, kind, name, x, z, yaw=0.0, side=1, fit=None, role="", post=None, aim=1.0):
        r = CHASSIS[name]["r"] if kind == "mech" else 0.55 if kind == "suit" else OTHERS[kind]["r"]
        if kind != "turret":
            for _ in range(30):                                 # somewhere it can stand, clear of the others
                x, z = self.field.push(x, z, r + 0.5)
                if self.field.free(x, z, 3.0 if r > 1.5 else 0.6) \
                        and all(math.hypot(u.x - x, u.z - z) > u.r + r + 0.5 for u in self.units if not u.dead):
                    break
                x, z = x + self.rng.uniform(-9, 9), z + self.rng.uniform(-9, 9)
        u = Unit(kind, name, x, z, yaw, side, fit, self.field)
        u.role = role
        if side == 1 and kind != "target":
            u.mind = Mind(self.rng, post if post is not None else (x, z), aim)
        self.units.append(u)
        return u

    def _foe_mech(self, name, x, z, yaw=0.0, **kw):
        fit = new_mech(name, self.job["paint"])
        if not CHASSIS[name].get("fixed"):
            free = CHASSIS[name]["tons"]
            fit["back"] = self.rng.choice(["none", "pods", "cannon"]) if self.rank > 2 and free > 28 else \
                self.rng.choice(["none", "none", "pods"]) if self.rank > 1 and free > 22 else "none"
            for slot in ("right", "left"):
                fit[slot] = self.rng.choice(["gatling", "rifle", "beam", "cannon"])
            if name == "striker":
                fit["right"] = "blade"
            while room(fit) < 0:                                # too much: something lighter
                if fit["back"] != "none":
                    fit["back"] = "none"
                else:
                    heavy = max(("right", "left"), key=lambda s: WEAPONS[fit[s]]["tons"])
                    fit[heavy] = "gatling" if fit[heavy] == "cannon" else "fist"
        return self.add("mech", name, x, z, yaw, 1, fit=fit, **kw)

    COST = dict(tank=1.5, raptor=3.5, strider=4, crawler=4.5, striker=6, crab=6.5, assault=7.5, bombard=9, spider=10)
    FROM = dict(tank=1, raptor=1, strider=1, crawler=2, striker=3, crab=3, assault=4, bombard=6, spider=7)

    def squad(self, share, x, z, spread=30.0, role="", most=5):
        """Foes worth a share of what this job has, round a place."""
        left = share * (5.0 + 2.1 * self.rank) * self.level["many"]
        can = [k for k in self.COST if self.FROM[k] <= self.rank]
        out = []
        while left >= 1.2 and len(out) < most:
            fits = [k for k in can if self.COST[k] <= left + 0.6] or ["tank"]
            weights = [self.COST[k] ** 1.3 for k in fits]
            k = self.rng.choices(fits, weights)[0]
            left -= self.COST[k]
            a = self.rng.uniform(0, TAU)
            px, pz = x + math.sin(a) * spread * self.rng.random(), z + math.cos(a) * spread * self.rng.random()
            yaw = math.atan2(self.mech.x - px, self.mech.z - pz)
            u = self.add("tank", "tank", px, pz, yaw, role=role) if k == "tank" else \
                self._foe_mech(k, px, pz, yaw, role=role)
            out.append(u)
        return out

    def guards(self, site, n, r=8.0):
        """People in armour on foot."""
        names = ["trooper", "trooper", "heavy", "scout"]
        return [self.add("suit", names[k % 4], site.x + math.sin(k * TAU / n + 0.6) * r,
                         site.z + math.cos(k * TAU / n + 0.6) * r, self.rng.uniform(-3, 3), aim=1.3) for k in range(n)]

    def turrets(self, site, n, r):
        return [self.add("turret", "turret", site.x + math.sin(a) * r, site.z + math.cos(a) * r, a)
                for a in (math.pi + (k - (n - 1) / 2) * 0.9 for k in range(n))]

    def far_side(self, x, z, away=190.0):
        """Somewhere a good way off from a place, over the ground, for those who come to join in."""
        for _ in range(40):
            a = self.rng.uniform(0, TAU)
            px, pz = x + math.sin(a) * away, z + math.cos(a) * away
            if max(abs(px), abs(pz)) < mechfield.EDGE - 8 and self.field.free(px, pz) \
                    and math.hypot(px - self.you.x, pz - self.you.z) > 110:
                return px, pz
        return -x * 0.8, -z * 0.8

    def drop(self, x, z, kind=None):
        """Leaves something useful on the ground."""
        self.items.append(dict(kind=kind or self.rng.choice(["mend", "ammo"]), x=x, z=z, y=self.field.ground(x, z),
                               t=0.0))

    # -- the jobs: each a story told a step at a time

    def _until(self, *goals):
        """Sets the goals and waits for them all."""
        self.goals = list(goals)
        self.events.append(("goals", self.goals))
        while not all(g.done for g in self.goals):
            yield

    def _wait(self, seconds):
        end = self.t + seconds
        while self.t < end:
            yield

    def _shakedown(self):
        f, start = self.field, self.field.site("start")[0]
        butts, yard = f.site("range")[0], f.site("yard")[0]
        targets = [self.add("target", "target", butts.x + dx, butts.z + dz) for dx, dz in
                   ((-16, 8), (0, 22), (16, 6), (4, -8))]
        yield
        yaw = math.atan2(start.x - butts.x, start.z - butts.z)
        yield from self._until(Goal("reach", "Walk over to the range", butts.x + math.sin(yaw) * 45,
                                    butts.z + math.cos(yaw) * 45, r=16))
        yield from self._until(*[Goal("destroy", "Shoot the targets", unit=t) for t in targets])
        self.events.append(("say", "foot"))
        yield from self._until(Goal("use", "Go in on foot and throw the switch", yard.x, yard.z - 2.0, box=yard.panel,
                                    r=3.4))
        self.events.append(("say", "alarm"))
        x, z = self.far_side(yard.x, yard.z, 130)
        foes = [self.add("tank", "tank", x, z, role="raid"),
                self._foe_mech("raptor", x + 12, z + 8, role="raid", aim=1.5)]
        yield from self._until(*[Goal("kill", "See off the visitors", unit=u) for u in foes])

    def _raid(self):
        f = self.field
        depot, post = f.site("depot")[0], f.site("post")[0]
        marked = [b for b in f.boxes if b.site is depot and b.name in ("bunker", "radar", "silos")]
        self.squad(0.5, depot.x, depot.z - 45, 26)
        self.squad(0.15, post.x, post.z, 20, most=2)
        self.turrets(depot, min(4, 1 + self.rank // 2), depot.r - 4)
        self.guards(post, 3, 9)
        yield
        goals = [Goal("destroy", {"bunker": "Break the ammunition bunkers", "radar": "Break the radar",
                                  "silos": "Break the fuel silos"}[b.name], box=b) for b in marked]
        run = self._until(*goals)
        called = False
        for _ in run:
            if not called and sum(g.done for g in goals) >= 2:
                called = True
                self.events.append(("say", "more"))
                self.squad(0.4, *self.far_side(depot.x, depot.z), 16, role="raid", most=4)
            yield

    def _hold(self):
        relay = self.field.site("relay")[0]
        b = self.beacon = next(q for q in self.field.boxes if q.name == "command")
        b.side, b.hp, b.full = 0, 700.0, 700.0
        for q in self.field.boxes:
            q.side = 0
        yield
        waves = 3 + (self.rank > 3) + (self.rank > 6)
        self.goals = [Goal("hold", "Get ready: they're coming", relay.x, relay.z, box=b)]
        yield from self._wait(9.0)
        for k in range(waves):
            self._wave = k + 1
            self.events.append(("wave", k + 1, waves))
            foes = self.squad(0.28 + 0.07 * k, *self.far_side(relay.x, relay.z, 200), 18, role="raze", most=5)
            if self.rank > 2 and k:
                foes += self.squad(0.2, *self.far_side(relay.x, relay.z, 200), 12, role="raze", most=2)
            yield from self._until(*[Goal("kill", f"Wave {k + 1} of {waves}: keep them off the command post", unit=u)
                                     for u in foes])
            if k < waves - 1:
                for _ in range(2):
                    self.drop(relay.x + self.rng.uniform(-30, 30), relay.z - 34 + self.rng.uniform(-8, 8))
                self.goals = [Goal("hold", "A breather: see what they've left behind", relay.x, relay.z, box=b)]
                yield from self._wait(12.0)

    def _hunt(self):
        lair, post = self.field.site("lair")[0], self.field.site("post")[0]
        final = self.job.get("final")
        name = "spider" if final else self.rng.choice([k for k in ("raptor", "striker", "assault", "crab", "bombard")
                                                       if self.FROM[k] <= self.rank + 1])
        ace = self.boss = self._foe_mech(name, lair.x, lair.z - 8, math.pi, aim=0.55)
        ace.title, ace.boss, ace.marked = self.job["ace"], True, True
        k = 2.2 if final else 1.2 + 0.04 * self.rank
        for part in ace.hp:
            ace.full[part] *= k
            ace.hp[part] = ace.full[part]
        ace.cool *= 1.4
        self.squad(0.35, lair.x, lair.z - 30, 28, most=3)
        self.squad(0.25, post.x, post.z, 22, most=2)
        self.guards(post, 3, 9)
        yield
        run = self._until(Goal("kill", f"Bring down {ace.title}", unit=ace))
        called = False
        for _ in run:
            if not called and ace.whole < 0.55:
                called = True
                self.events.append(("say", "more"))
                self.squad(0.3 if not final else 0.5, *self.far_side(ace.x, ace.z), 16, role="raid", most=4)
            yield

    def _recover(self):
        f = self.field
        yards, post = f.site("yard"), f.site("post")[0]
        for s in yards:
            self.guards(s, 2 + min(3, self.rank // 2), 7.5)
            self.squad(0.22, s.x, s.z - 40, 20, most=2)
        self.squad(0.25, post.x, post.z, 22, most=2)
        yield
        goals = [Goal("carry", "Go in on foot and bring out the cases", s.x, s.z - 2.0, box=s.panel, r=3.4)
                 for s in yards]
        called = False
        for _ in self._until(*goals):
            if not called and any(g.done for g in goals):
                called = True
                self.events.append(("say", "more"))
                self.squad(0.35, *self.far_side(self.you.x, self.you.z), 16, role="raid", most=4)
            yield

    def _breach(self):
        f = self.field
        yards, works = f.site("yard"), f.site("works")[0]
        core = next(b for b in f.boxes if b.name == "works")
        core.guarded = True
        self.shell = core
        for s in yards:
            self.guards(s, 2 + min(3, self.rank // 2), 7.5)
            self.squad(0.16, s.x, s.z - 36, 16, most=2)
        self.squad(0.4, works.x, works.z - 44, 24, most=4)
        self.turrets(works, min(4, 2 + self.rank // 3), works.r - 6)
        yield
        yield from self._until(*[Goal("use", "Go in on foot and shut the field down", s.x, s.z - 2.0, box=s.panel,
                                      r=3.4)
                                 for s in yards])
        core.guarded = False
        self.events.append(("open", core))
        self.squad(0.25, *self.far_side(works.x, works.z), 16, role="raid", most=3)
        yield from self._until(Goal("destroy", "The field's down: break the works", box=core))

    def _convoy(self):
        f = self.field
        start, post = f.site("start")[0], f.site("post")[0]
        for k in range(3):
            u = self.add("truck", "truck", start.x + 10 - 9 * k, start.z + 12 - 7 * k, 0.8, 0)
            u.role, u.title, u.route = "convoy", f"Lorry {k + 1}", list(f.road)
            u.hp["torso"] = u.full["torso"] = 210.0 + 16 * self.rank
            self.lorries.append(u)
        self.squad(0.25, post.x, post.z, 20, most=2)
        self.guards(post, 3, 9)
        yield
        goal = Goal("convoy", "See the lorries across", f.road[-1][0], f.road[-1][1], r=16)
        along = sum(math.dist(a, b) for a, b in zip(f.road, f.road[1:])) + math.dist((start.x, start.z), f.road[0])
        called = 0
        for _ in self._until(goal):
            alive = [u for u in self.lorries if not u.dead]
            if alive:
                far = max(1.0 - self._to_go(u) / along for u in alive)
                goal.got = max(goal.got, _clamp(far, 0.0, 1.0))
                if called < 3 and far > 0.18 + 0.24 * called:
                    called += 1
                    lead = min(alive, key=self._to_go)
                    self.events.append(("say", "ambush"))
                    self.squad(0.3, *self.far_side(lead.x, lead.z, 150), 14, role="raid", most=3)
            yield

    def _to_go(self, u):
        pts = [(u.x, u.z)] + u.route
        return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))

    # -- what happened

    def pop_events(self):
        out, self.events = self.events, []
        return out

    def finish(self, won, reason):
        if not self.over:
            self.over, self.won, self.reason = True, won, reason
            self.events.append(("won" if won else "lost", reason))

    def foes(self, side=1):
        return [u for u in self.units if u.side == side and not u.dead]

    # -- a moment

    def step(self, dt, move=(0.0, 0.0), look=None, fire=(False, False, False), jump=False, use=False, flush=False,
             assist=0.0, aim_from=None, order=False, legs=None):
        """Goes on by dt seconds (0.05 at most is best). move: (to the right, ahead) of where you look, -1..1;
        look: (yaw, pitch) you want to face; fire: right arm, left arm, back; jump: jets, held; use: held, to climb
        in or out, throw a switch, pick up or board; flush: lets out coolant; assist: how far off (radians) your aim
        may be and still be helped; aim_from: where the picture is seen from, if not your eyes; order: your wing goes
        for what you're looking at, or on foot, your mech comes to you. legs: for a mech with a stick for its legs and
        one for its body, how hard all of it turns, -1 to 1 (right): move goes by its legs then, to step aside and to
        walk, and they don't come round after its body. `swung` is how far that has turned your look."""
        if self.over:
            return
        self.t += dt
        self._paths = 0
        if self.marked is not None and self.marked.dead:
            self.marked = None
        self.assist = assist
        you = self.you
        yaw, pitch = look if look is not None else (you.look, you.pitch)
        self.origin, self.swung = aim_from, 0.0
        for u in list(self.units):
            if u.dead:
                u.gone += dt
                continue
            if u is you:
                s, c = math.sin(yaw), math.cos(yaw)
                right, fore = move
                n = max(1.0, math.hypot(right, fore))
                way = ((s * fore - c * right) / n, (c * fore + s * right) / n)
                if legs is not None and u.kind == "mech":
                    if u.shut <= 0:
                        turn = -_clamp(legs, -1.0, 1.0) * u.spec.get("turn", 7.0) * dt
                        u.yaw, u.face = _turn(u.yaw + turn), _turn(u.face + turn)
                        most = u.yaw + _clamp(_turn(yaw + turn - u.yaw), -2.0, 2.0)
                        self.swung, yaw = _turn(most - yaw), _turn(most)
                    self._drive(u, dt, (0.0, 0.0), yaw, pitch, jump, (right / n, fore / n))
                else:
                    self._drive(u, dt, way, yaw, pitch, jump)
                self._sight(u, dt)
                self._shoot_yours(u, fire)
            elif u.role == "convoy":
                self._lorry(u, dt)
            elif u.mind is not None:
                self._think(u, dt)
        if flush and you is self.mech and self.flushes > 0 and (you.heat > 20 or you.shut > 0):
            self.flushes -= 1
            you.heat = max(0.0, you.heat - FLUSH)
            you.shut = min(you.shut, 0.4)
            self.events.append(("flush", you))
        if order:
            self._order()
        self._apart()
        self._fly(dt)
        self._hands(dt, use)
        self._tend(dt)
        for g in self.goals:
            if not g.done and self._met(g, dt):
                g.done = True
                self.events.append(("goal", g))
        try:
            next(self.plot)
        except StopIteration:
            self.finish(True, "The job's done.")
        if self.beacon is not None and self.beacon.down:
            self.finish(False, "The command post is gone.")
        if self.lorries and all(u.dead for u in self.lorries):
            self.finish(False, "None of the lorries got through.")

    # -- moving about

    def _drive(self, u, dt, way, look, pitch, jump=False, legs=None):
        """Legs, torso, jets and heat, for one moment. legs: (aside, ahead), by them; in place of way."""
        f, spec, mech = self.field, u.spec, u.kind == "mech"
        suit = u.kind == "suit"
        if u.shut > 0:
            u.shut -= dt
            way, jump, look, pitch = (0.0, 0.0), False, u.look, -0.35
            if u.shut <= 0:
                u.shut = 0.0
                self.events.append(("restart", u))
        u.look, u.pitch = _turn(look), u.pitch + (_clamp(pitch, -0.9, 0.9) - u.pitch) * min(1.0, dt * 12)
        top, go = u.top_speed, min(1.0, math.hypot(*way))
        turn = spec.get("turn", 7.0) if not suit else 8.0
        back = False
        aside = 0.0
        if legs is not None:
            aside, goal = (0.0, 0.0) if u.shut > 0 else (legs[0] * top * 0.5, legs[1] * top)
            goal *= 1.0 if goal > 0 else 0.65
        elif go > 0.05 and top > 0:
            want = math.atan2(way[0], way[1])
            if u.kind in ("tank", "truck"):
                back = False
            elif abs(_turn(want - look)) > 1.85:
                want, back = want + math.pi, True
            off = _turn(want - u.yaw)
            u.yaw = _turn(u.yaw + _clamp(off, -turn * dt, turn * dt))
            goal = top * go * max(0.0, math.cos(off)) * (-0.65 if back else 1.0)
        else:
            goal = 0.0
            off = _turn(u.look - u.yaw)
            if (mech or suit) and abs(off) > (1.1 if mech else 0.5):    # shuffles round after the torso
                u.yaw = _turn(u.yaw + _clamp(off, -turn * dt * 0.8, turn * dt * 0.8))
        # the torso
        rate = 2.8 if mech else 14.0 if suit else 1.4
        face = _turn(u.look - u.face)
        u.face = _turn(u.face + _clamp(face, -rate * dt, rate * dt))
        if mech:
            u.face = _turn(u.yaw + _clamp(_turn(u.face - u.yaw), -2.0, 2.0))
        # the ground
        u.v += _clamp(goal - u.v, -top * dt / (0.35 if suit else 0.9), top * dt / (0.2 if suit else 1.1))
        sx, sz = math.sin(u.yaw), math.cos(u.yaw)
        sign = 1.0 if u.v >= 0 else -1.0
        step = u.v * dt
        aloft = u.up > 0.05
        if abs(step) > 1e-6:
            deep = f.depth(u.x, u.z)
            px, pz = sx * sign, sz * sign
            if not aloft:
                g, most = f.grade(u.x, u.z, px, pz), mechfield.CLIMB if suit else mechfield.STEEP
                step *= _clamp(1.0 - 0.6 * max(0.0, g), 0.35, 1.0) * (1.0 - 0.45 * min(1.0, deep / DEEP_FOR[suit]))
                if g > most * 1.12 or f.depth(u.x + px * 2, u.z + pz * 2) > max(DEEP_FOR[suit], deep):
                    way, u.v = None, u.v * 0.95                 # too steep or too deep: round it, if there's a way
                    for a in (0.7, -0.7, 1.3, -1.3):
                        qx, qz = px * math.cos(a) + pz * math.sin(a), pz * math.cos(a) - px * math.sin(a)
                        if f.grade(u.x, u.z, qx, qz) <= most and \
                                f.depth(u.x + qx * 2, u.z + qz * 2) <= max(DEEP_FOR[suit], deep):
                            way = qx, qz
                            break
                    px, pz = way or (0.0, 0.0)
                    step *= 0.6
            x, z = u.x + px * abs(step), u.z + pz * abs(step)
            x, z = f.push(x, z, u.r, u.y, (u.x, u.z))
            u.x, u.z = x, z
        u.aside += _clamp(aside - u.aside, -top * dt / 0.5, top * dt / 0.5)
        if abs(u.aside) > 0.02:                                 # a step to the side
            px, pz = -sz * math.copysign(1.0, u.aside), sx * math.copysign(1.0, u.aside)
            if aloft or f.grade(u.x, u.z, px, pz) <= mechfield.STEEP and \
                    f.depth(u.x + px * 2, u.z + pz * 2) <= max(DEEP_FOR[suit], f.depth(u.x, u.z)):
                x, z = u.x + px * abs(u.aside) * dt, u.z + pz * abs(u.aside) * dt
                u.x, u.z = f.push(x, z, u.r, u.y, (u.x, u.z))
        floor = f.ground(u.x, u.z)
        # jets
        can = spec.get("jets") or suit
        u.jets_on = False
        if can and jump and u.shut <= 0:
            if spec.get("jets") and u.fuel > 0.02:
                u.vy = min(11.0 if mech else 8.5, u.vy + (GRAVITY + 15.0) * dt)
                u.fuel = max(0.0, u.fuel - dt * 0.42)
                u.jets_on = True
            elif suit and not aloft and u.vy <= 0:
                u.vy = 6.2
        if not u.jets_on:
            u.fuel = min(1.0, u.fuel + dt * (0.2 if not aloft else 0.04))
        if u.vy > 0 or u.y > floor + 0.05 and aloft:
            u.vy -= GRAVITY * dt if not u.jets_on else 0.0
            u.y += u.vy * dt
            if u.y <= floor:
                if u.vy < -5:
                    self.events.append(("land", u, -u.vy))
                    if mech and u.vy < -17:
                        self.hurt(u, (-u.vy - 17) * 3.0, "legs")
                u.y, u.vy = floor, 0.0
        else:
            u.y, u.vy = floor, 0.0
        u.up = max(0.0, u.y - floor)
        # the walk
        if mech or suit:
            pace = u.v if abs(u.v) >= abs(u.aside) else abs(u.aside)
            k = abs(pace) / max(top, 0.1)
            u.stride += ((sign * (0.45 + 1.1 * k) if abs(pace) > 0.25 else 0.0) - u.stride) * min(1.0, dt * 7)
            before = u.phase
            if abs(pace) > 0.05:
                u.phase = (u.phase + pace * dt / (2 * STRIDE.get(u.name, 0.42) * max(0.4, abs(u.stride)))) % 1.0
            if abs(pace) > 0.5 and u.up < 0.1 and int(before * 2) != int(u.phase * 2):
                self.events.append(("step", u))
        else:
            u.phase = (u.phase + u.v * dt) % 1000.0
        if mech:
            for k in f.fell(u.x, u.z, u.r * 0.85) if u.up < 6 else ():
                self.events.append(("tree", k, u.yaw))
            wet = f.depth(u.x, u.z) > 0.7
            was = u.heat
            u.heat = max(0.0, u.heat - u.cool * f.look["cool"] * (1.7 if wet else 1.0) * (1.6 if u.shut > 0 else 1.0)
                         * dt)
            if u.jets_on:
                u.heat = min(99.0, u.heat + 9.0 * dt)
            if was > 90 >= u.heat and u.shut <= 0:
                self.events.append(("cooler", u))
        for slot, g in u.guns.items():
            g.wait = max(g.wait - dt, 0.0)
            g.kick = max(0.0, g.kick - dt * (6.0 if g.spec.get("gap", 1) < 0.5 else 2.6))
            if g.spec.get("guard") and not u.guarding:
                g.guard = min(g.spec["guard"], g.guard + dt * 9.0)
        ready = u.shut <= 0 and (u.mind is None or u is self.you or u.mind.alert or u.guarding)
        for slot in u.raise_:
            u.raise_[slot] += _clamp((1.0 if ready else 0.0) - u.raise_[slot], -dt * 2.5, dt * 3.5)

    def _lorry(self, u, dt):
        """Keeps to the road, one behind another."""
        while u.route and math.hypot(u.route[0][0] - u.x, u.route[0][1] - u.z) < 7.0:
            u.route.pop(0)
        way = (0.0, 0.0)
        if u.route:
            dx, dz = u.route[0][0] - u.x, u.route[0][1] - u.z
            d = math.hypot(dx, dz) or 1.0
            k = 1.0
            for q in self.lorries:
                if q is not u and not q.dead and self._to_go(q) < self._to_go(u) \
                        and math.hypot(q.x - u.x, q.z - u.z) < 11:
                    k = 0.0
            way = (dx / d * k, dz / d * k)
        self._drive(u, dt, way, u.yaw, 0.0)

    def _apart(self):
        """Nobody stands in anybody else. What's small under what's big is trodden on."""
        live = [u for u in self.units if not u.dead]
        for i, a in enumerate(live):
            for b in live[i + 1:]:
                dx, dz = b.x - a.x, b.z - a.z
                r = a.r + b.r
                if abs(dx) >= r or abs(dz) >= r or dx * dx + dz * dz >= r * r:
                    continue
                if abs(a.y - b.y) > min(a.h, b.h):
                    continue
                big, small = (a, b) if a.r > b.r else (b, a)
                if big.kind == "mech" and small.kind == "suit":
                    if big.side != small.side and abs(big.v) > 2.0 and small is not self.you:
                        self.hurt(small, 200.0, "torso", by=big)
                        self.events.append(("trod", small))
                    if math.hypot(dx, dz) > big.r * 0.75:
                        continue                                # a person can stand by its feet
                    r = big.r * 0.75
                d = math.hypot(dx, dz)
                if d < 1e-6:
                    dx, dz, d = 1.0, 0.0, 1.0
                over = r - d
                ka = 0.0 if a.kind in ("turret", "target") else b.r / (a.r + b.r)
                kb = 0.0 if b.kind in ("turret", "target") else a.r / (a.r + b.r)
                if over > 0:
                    a.x, a.z = self.field.push(a.x - dx / d * over * ka, a.z - dz / d * over * ka, a.r, a.y,
                                               (a.x, a.z))
                    b.x, b.z = self.field.push(b.x + dx / d * over * kb, b.z + dz / d * over * kb, b.r, b.y,
                                               (b.x, b.z))

    # -- aiming and firing

    def _sight(self, u, dt):
        """What you're looking at, and how nearly your missiles have it."""
        way = ahead(u.look, u.pitch)
        eye = u.eye()
        best, who = 0.16, None
        for q in self.units:
            if q.side == u.side or q.dead:
                continue
            m = q.middle()
            d = (m[0] - eye[0], m[1] - eye[1], m[2] - eye[2])
            far = math.sqrt(sum(c * c for c in d)) or 1.0
            if far > 380:
                continue
            off = math.acos(_clamp(sum(a * b for a, b in zip(d, way)) / far, -1.0, 1.0))
            off -= math.atan2(q.h * 0.3, far)
            if q is u.target:
                off -= 0.03
            if q is self.marked and u is self.you:
                off -= 0.05
            if off < best and self.field.sees(eye, m):
                best, who = off, q
        if who is not u.target:
            u.target, u.lock = who, 0.0
        gun = u.guns.get("back")
        if who is not None and gun is not None and gun.spec.get("salvo", 0) > 1:
            m = who.middle()
            if math.dist(m, eye) < gun.spec["far"]:
                was = u.lock
                u.lock = min(1.0, u.lock + dt / 1.3)
                if was < 1.0 <= u.lock:
                    self.events.append(("lock", who))
        else:
            u.lock = 0.0

    def aim_point(self, u, v=None):
        """Where your sight rests: on somebody, something, or far off. v: a shot's speed, to lead a mover."""
        way = ahead(u.look, u.pitch)
        o = self.origin or u.eye()
        if u.target is not None and self.assist > 0:
            m = self._lead(u, u.target, v)
            d = tuple(a - b for a, b in zip(m, o))
            far = math.sqrt(sum(c * c for c in d)) or 1.0
            if math.acos(_clamp(sum(a * b for a, b in zip(d, way)) / far, -1.0, 1.0)) < self.assist + \
                    math.atan2(u.target.r, far):
                return m
        far, _ = self.field.ray(o, way, 480.0)
        for q in self.units:                                    # the nearest body on the line
            if q is u or q.dead or q.side == u.side:
                continue
            hit = _meets(q, o, way, far)
            if hit is not None:
                far = hit
        return tuple(a + b * far for a, b in zip(o, way))

    def _lead(self, u, q, v):
        m = q.middle()
        if v is None or not q.v:
            return m
        t = math.dist(m, u.eye()) / v
        return (m[0] + math.sin(q.yaw) * q.v * t, m[1], m[2] + math.cos(q.yaw) * q.v * t)

    def mark_next(self):
        """Marks whoever's next of the other side in sight, from the nearest to your sight on: it goes to them sooner,
        and is slower to leave them. The one it is, or None."""
        you = self.you
        eye, some = you.eye(), []
        for q in self.units:
            if q.side != you.side and not q.dead and self.field.sees(eye, q.middle()):
                off = _turn(math.atan2(q.x - you.x, q.z - you.z) - you.look)
                some.append((-off, q.id, q))                    # (from the left to the right)
        if not some:
            self.marked = None
            return None
        some.sort(key=lambda e: e[:2])
        at = next((i for i, e in enumerate(some) if e[2] is self.marked), None)
        self.marked = min(some, key=lambda e: abs(e[0]))[2] if at is None else some[(at + 1) % len(some)][2]
        return self.marked

    def _shoot_yours(self, u, fire):
        u.guarding = False
        for slot, on in zip(("right", "left", "back"), fire):
            g = u.guns.get(slot)
            if not on or g is None:
                continue
            if g.spec.get("guard"):
                u.guarding = u.shut <= 0
                continue
            if g.wait <= 0:
                self.fire(u, slot, self.aim_point(u, g.spec.get("v")))

    def fire(self, u, slot, at):
        """Fires one weapon at a point, if it can."""
        g = u.guns.get(slot)
        if g is None or u.shut > 0 or g.wait > 0 or g.spec.get("guard"):
            return False
        s = g.spec
        if g.dry:
            g.wait = 0.6
            self.events.append(("dry", u, slot))
            return False
        if abs(_turn(u.look - u.face)) > 0.5:                   # the torso isn't round yet
            return False
        g.wait, g.kick = s["gap"], 1.0
        u.heat += s["heat"]
        if g.strikes:
            self._swings.append([self.t + 0.22, u, slot])
            self.events.append(("swing", u, slot))
        else:
            m = u.muzzle(slot)
            n = s.get("salvo", 1)
            for k in range(n if g.ammo is None else min(n, g.ammo)):
                self._launch(u, g, m, at, k, n)
            if g.ammo is not None:
                g.ammo = max(0, g.ammo - n)
            self.events.append(("shot", u, slot))
        if u.kind == "mech" and u.heat >= 100.0:
            u.heat, u.shut = 100.0, 4.5
            self.events.append(("shut", u))
        return True

    def _launch(self, u, g, m, at, k, n):
        s = g.spec
        d = [a - b for a, b in zip(at, m)]
        far = math.sqrt(sum(c * c for c in d))
        way = ahead(u.look, u.pitch) if far < 4.0 else [c / far for c in d]
        wide = s["spread"]
        if u is not self.you:
            wide *= 1.5
        if wide:
            way = [c + self.rng.gauss(0, wide) for c in way]
        if n > 1:                                               # a salvo fans out before it comes together
            way[1] += 0.10 + 0.05 * (k // 3)
            side = ((k % 3) - 1) * 0.16
            way[0] += math.cos(u.face) * side
            way[2] -= math.sin(u.face) * side
        q = math.sqrt(sum(c * c for c in way))
        way = [c / q for c in way]
        shot_name = g.name
        if s["v"] is None:                                      # a beam: there at once
            far, what = self.field.ray(m, way, s["far"])
            who = None
            for q in self.units:
                if q.side != u.side and not q.dead:
                    hit = _meets(q, m, way, far)
                    if hit is not None:
                        far, who = hit, q
            end = tuple(a + b * far for a, b in zip(m, way))
            self.events.append(("beam", u, m, end))
            if who is not None:
                self.hurt(who, s["harm"], who.part_at(*end), way, u)
                self.events.append(("hit", *end, "metal", "beam"))
            elif what is not None:
                self._strike_wall(what, s["harm"], u, end, "beam")
            return
        wall, what = self.field.ray(m, way, s["far"], ground=n == 1)
        sh = Shot(shot_name, s, u, m, way, what if n == 1 else None, slot=g.slot)
        if n > 1:
            sh.target = u.target if u is not self.you or u.lock >= 1.0 else None
            sh.age = -0.04 * k
        elif u is self.you and shot_name == "rocket":
            sh.target = u.target
        sh.left = wall if n == 1 else s["far"] * 1.3
        self.shots.append(sh)

    def _fly(self, dt):
        """Shots go on their way, and blows land."""
        keep = []
        for w in self._swings:
            if w[0] > self.t:
                keep.append(w)
            elif not w[1].dead:
                self._blow(w[1], w[2])
        self._swings = keep
        keep = []
        for s in self.shots:
            s.age += dt
            if s.target is not None and not s.target.dead and s.age > 0.25:
                m = s.target.middle()
                d = (m[0] - s.x, m[1] - s.y, m[2] - s.z)
                far = math.sqrt(sum(c * c for c in d)) or 1.0
                k = min(1.0, dt * (3.4 if s.spec.get("salvo", 1) > 1 else 1.6))
                w = [a + (b / far - a) * k for a, b in zip(s.way, d)]
                n = math.sqrt(sum(c * c for c in w)) or 1.0
                s.way = [c / n for c in w]
            homing = s.spec.get("salvo", 1) > 1 or s.target is not None
            go = min(s.v * dt, s.left)
            end = go
            what = None
            if homing:
                end, what = self.field.ray((s.x, s.y, s.z), s.way, go)
            who = None
            for q in self.units:
                if q.side == s.side or q.dead:
                    continue
                hit = _meets(q, (s.x, s.y, s.z), s.way, end)
                if hit is not None:
                    end, who = hit, q
            s.x, s.y, s.z = s.x + s.way[0] * end, s.y + s.way[1] * end, s.z + s.way[2] * end
            s.left -= end
            if who is not None:
                self.hurt(who, s.spec["harm"], who.part_at(s.x, s.y, s.z), s.way, s.by)
                self.events.append(("hit", s.x, s.y, s.z, "metal", s.what))
                self._blast(s, who)
            elif what is not None or (s.left <= 0.01 and s.wall is not None):
                self._strike_wall(what if what is not None else s.wall, s.spec["harm"], s.by, (s.x, s.y, s.z), s.what)
                self._blast(s, None)
            elif s.left > 0.01:
                keep.append(s)
        self.shots = keep

    def _strike_wall(self, what, harm, by, at, name):
        kind = "ground"
        if isinstance(what, mechfield.Box):
            kind = "wall"
            self.hurt_box(what, harm * (0.35 if by.side == 1 and by.kind == "suit" else 1.0), by)
            if what.guarded and what.side != by.side:
                kind = "field"
        self.events.append(("hit", *at, kind, name))

    def _blast(self, s, direct):
        r = s.spec.get("blast")
        if not r:
            return
        self.events.append(("boom", s.x, s.y, s.z, r))
        for q in self.units:
            if q.dead or q is direct or q.side == s.side:
                continue
            m = q.middle()
            d = math.dist(m, (s.x, s.y, s.z)) - q.r
            if d < r:
                self.hurt(q, s.spec["harm"] * 0.5 * (1.0 - max(0.0, d) / r), "legs" if q.kind == "mech" else "torso",
                          s.way, s.by)

    def _blow(self, u, slot):
        """A blade or a fist comes down on whatever's in front."""
        g = u.guns.get(slot)
        if g is None:
            return
        s, reach = g.spec, g.spec["reach"]
        fx, fz = math.sin(u.face), math.cos(u.face)
        landed = False
        for q in self.units:
            if q.dead or q.side == u.side:
                continue
            dx, dz = q.x - u.x, q.z - u.z
            d = math.hypot(dx, dz) - q.r
            if d < reach and (dx * fx + dz * fz) > 0.5 * math.hypot(dx, dz) and abs(q.y - u.y) < u.h * 0.8:
                m = u.muzzle(slot)
                part = "torso" if q.kind != "mech" or u.kind == "mech" else "legs"
                if part == "torso" and self.rng.random() < 0.4:
                    part = self.rng.choice(["left", "right"])
                self.hurt(q, s["harm"], part if q.kind == "mech" else "torso", (fx, 0.0, fz), u)
                self.events.append(("hit", (m[0] + q.x) / 2, m[1], (m[2] + q.z) / 2, "metal", g.name))
                landed = True
        if not landed:
            m = u.muzzle(slot)
            far, what = self.field.ray((u.x, m[1], u.z), (fx, 0.0, fz), reach + u.r, ground=False)
            if what is not None:
                self._strike_wall(what, s["harm"], u, (u.x + fx * far, m[1], u.z + fz * far), g.name)

    # -- harm

    def hurt(self, u, harm, part="torso", way=None, by=None):
        """Harm to a part of a unit, from somebody, coming along way."""
        if u.dead or self.over:
            return
        if by is not None:
            harm *= self.level["harm"] if by.side == 1 else 1.0 if by is self.you else 0.7
        if u.kind == "suit" and u is self.you and by is not None:
            harm *= 0.6                                         # you're hard to hit, and hard to keep down
        yours = u.side == 0
        if way is not None and u.guarding:
            f = ahead(u.face)
            if way[0] * f[0] + way[2] * f[2] < -0.35:
                for g in u.guns.values():
                    if g.spec.get("guard") and g.guard > 0:
                        took = min(harm, g.guard)
                        g.guard -= took
                        harm -= took
                        self.events.append(("guard", u, g.guard <= 0))
                if harm <= 0:
                    return
        if u.kind != "mech":
            part = "torso"
        elif u.hp[part] <= 0:                                   # nothing left there to hit
            part, harm = "torso", harm * (0.5 if part != "legs" else 0.6)
        if part == "torso" and way is not None and u.kind == "mech":
            f = ahead(u.face)
            if way[0] * f[0] + way[2] * f[2] > 0.5:
                harm *= 1.35                                    # from behind
        u.hp[part] -= harm
        was, u.hurt_at = u.hurt_at, self.t
        if by is self.you:
            self.events.append(("struck", u, part, harm))
        if yours:
            self.events.append(("hurt", u, part, harm, way))
        if u.mind is not None and by is not None and not by.dead:
            u.mind.known, u.mind.alert = (by.x, by.z), True
            if self.t - was > 6:
                self._shout(u, (by.x, by.z))
        if u.hp[part] <= 0:
            u.hp[part] = 0.0
            if part == "torso":
                self._down(u, by)
            else:
                if part == "legs":
                    self.events.append(("lame", u))
                else:
                    u.guns.pop(part, None)
                    self.events.append(("part", u, part))

    def hurt_box(self, b, harm, by=None):
        if b.hp is None or b.down or b.guarded or (by is not None and by.side == b.side):
            return
        if by is not None and by.side == 1:
            harm *= self.level["harm"]
        b.hp -= harm
        if by is self.you:
            self.events.append(("struck", b, "", harm))
        if b is self.beacon:
            self.events.append(("beacon", b))
        if b.hp <= 0:
            self.field.wreck(b)
            self.events.append(("fell", b))
            for q in self.units:                                # what goes up with it
                if q.side == b.side and not q.dead and math.hypot(q.x - b.x, q.z - b.z) < max(b.hx, b.hz) + 6:
                    self.hurt(q, 45.0, "legs" if q.kind == "mech" else "torso")

    def _down(self, u, by):
        u.dead, u.v = True, 0.0
        self.events.append(("down", u, by))
        if u.side == 1:
            self.kills[u.kind] = self.kills.get(u.kind, 0) + 1
            if u.kind == "mech":
                for g in u.guns.values():
                    if self.rng.random() < 0.3 and g.name in (BACKS if g.slot == "back" else WEAPONS) \
                            and g.spec.get("price"):
                        self.salvage.append((g.slot, g.name))
            if u.kind in ("mech", "tank") and self.rng.random() < 0.45:
                self.drop(u.x, u.z)
        if u is self.mech:
            self.lost_mech = True
            if self.you is u:                                   # out you go
                self._climb_out(thrown=True)
        elif u is self.pilot:
            self.finish(False, "You're down.")

    def _shout(self, u, at):
        """Tells those near by where the trouble is."""
        for q in self.units:
            if q.side == u.side and q.mind is not None and not q.dead and q is not u \
                    and math.hypot(q.x - u.x, q.z - u.z) < 130 and q is not self.you:
                if not q.mind.alert:
                    q.mind.alert, q.mind.known = True, at

    # -- hands: climbing in and out, switches, cases, boarding

    def _climb_out(self, thrown=False):
        m = self.you
        c, s = math.cos(m.yaw), math.sin(m.yaw)
        x, z = self.field.push(m.x + c * (m.r + 1.6), m.z - s * (m.r + 1.6), 0.6)
        self.pilot = p = Unit("suit", self.suit, x, z, m.look, 0, None, self.field)
        p.role, p.pitch = "pilot", 0.0
        p.title = "You"
        self.units.append(p)
        self.you = p
        m.v, m.guarding = 0.0, False
        m.mind.post, m.mind.follow = (m.x, m.z), None
        if thrown:
            p.vy, p.y = 9.0, p.y + 2.5
            p.up = 2.5
        self.events.append(("eject" if thrown else "out", p, m))

    def _climb_in(self, m):
        """Into a mech: yours, or one of theirs that can't stop you."""
        taken = m.side == 1
        if taken:
            m.side, m.shut, m.heat = 0, 0.0, min(m.heat, 50.0)
            m.role, m.paint = "yours", m.paint
            m.mind = Mind(self.rng, (m.x, m.z), 1.6)
            self.taken.append(m)
            self.events.append(("took", m))
            self.mech.role = "left"
        self.units.remove(self.pilot)
        self.pilot = None
        self.mech = self.you = m
        m.mind.alert = False
        if self.carrying is not None:
            self.carrying.done = True
            self.events.append(("goal", self.carrying))
            self.carrying = None
        self.events.append(("in", m))

    def near_mech(self):
        """The mech somebody on foot could climb into just now."""
        p = self.pilot
        if p is None:
            return None
        best = None
        for m in self.units:
            if m.kind == "mech" and not m.dead and (m is self.mech or m.role in ("left", "yours") or m.helpless
                                                    and m.side == 1 and m.name in PLAYABLE):
                d = math.hypot(m.x - p.x, m.z - p.z) - m.r
                if d < 3.2 and abs(m.y - p.y) < 5 and (best is None or d < best[0]):
                    best = d, m
        return best[1] if best else None

    def hand(self):
        """What use would do now: (what, seconds it takes, about what), or None."""
        you = self.you
        if you is self.mech:
            if abs(you.v) < 3.0 and you.up < 0.1:
                return "out", MOUNT, you
            return None
        for g in self.goals:
            if g.kind in ("use", "carry") and not g.done and g is not self.carrying \
                    and math.hypot(you.x - g.x, you.z - g.z) < g.r + 0.6:
                return g.kind, 1.8, g
        m = self.near_mech()
        if m is not None:
            return ("take", 1.6, m) if m.side == 1 else ("in", MOUNT, m)
        return None

    def _hands(self, dt, use):
        if not use:
            self._using, self._used = 0.0, False
            return
        if self._used:
            return
        got = self.hand()
        if got is None:
            self._using = 0.0
            return
        what, seconds, about = got
        self._using += dt / seconds
        if self._using < 1.0:
            return
        self._using, self._used = 0.0, True
        if what == "out":
            self._climb_out()
        elif what in ("in", "take"):
            self._climb_in(about)
        elif what == "use":
            about.got = 1.0
        elif what == "carry":
            self.carrying = about
            about.label = "Take the case back to your mech"
            self.events.append(("case", about))

    @property
    def using(self):
        """0..1: how far on what your hands are at is."""
        return self._using

    def _order(self):
        if self.you is self.pilot and not self.mech.dead:
            m = self.mech.mind
            m.follow = None if m.follow is not None else self.pilot
            self.events.append(("order", "come" if m.follow is not None else "stay"))
        elif self.wing is not None and not self.wing.dead:
            t = self.you.target
            self.wing.mind.want = t
            self.events.append(("order", "attack" if t is not None else "follow"))

    def _tend(self, dt):
        """Mending, picking up, sitting quietly."""
        p, m = self.pilot, self.mech
        m.crouch += _clamp((1.0 if p is not None and m.mind.follow is None and not m.mind.alert else 0.0) - m.crouch,
                           -dt * 1.6, dt * 1.2)
        if p is not None:
            if self.t - p.hurt_at > 5:
                p.hp["torso"] = min(p.full["torso"], p.hp["torso"] + dt * 7.0)
            mends = p.spec.get("mends")
            if mends and not m.dead and math.hypot(p.x - m.x, p.z - m.z) < m.r + 6:
                for part in m.hp:
                    if 0 < m.hp[part] < 0.75 * m.full[part] or part == "legs" and m.hp[part] < 0.75 * m.full[part]:
                        m.hp[part] += m.full[part] * mends * dt
        you, keep = self.you, []
        guns = [g for g in you.guns.values() if g.ammo is not None]
        if guns and all(g.dry for g in guns) and not any(i["kind"] == "ammo" for i in self.items):
            self._empty += dt
            if self._empty > 4.0:                               # somebody at home has been counting
                self._empty = 0.0
                x, z = self.field.push(you.x + math.sin(you.look) * 16, you.z + math.cos(you.look) * 16, 3.0)
                if not self.field.free(x, z):
                    x, z = you.x, you.z
                self.drop(x, z, "ammo")
                self.events.append(("supply", x, z))
        for i in self.items:
            i["t"] += dt
            if math.hypot(i["x"] - you.x, i["z"] - you.z) < you.r + 2.5 and you.up < 3:
                if i["kind"] == "mend":
                    for part in you.hp:
                        if you.hp[part] > 0:
                            you.hp[part] = min(you.full[part], you.hp[part] + 0.25 * you.full[part])
                else:
                    for g in you.guns.values():
                        if g.ammo is not None:
                            g.ammo = min(g.spec["ammo"], g.ammo + max(1, int(0.4 * g.spec["ammo"])))
                self.events.append(("item", i["kind"]))
            else:
                keep.append(i)
        self.items = keep

    def _met(self, g, dt):
        """Whether a goal has been reached."""
        if g.kind == "destroy":
            if g.box is not None:
                g.got = 1.0 - max(0.0, g.box.hp) / g.box.full
                return g.box.down
            return g.unit.dead
        if g.kind == "kill":
            g.got = 1.0 - g.unit.whole
            return g.unit.dead or g.unit.side == 0
        if g.kind == "use":
            return g.got >= 1.0
        if g.kind == "carry":
            if g is self.carrying and self.mech.dead:           # nothing to put it in: back where you came in
                s = self.field.site("start")[0]
                if math.hypot(self.you.x - s.x, self.you.z - s.z) < s.r:
                    self.carrying = None
                    return True
            return False
        if g.kind == "reach":
            return math.hypot(self.you.x - g.x, self.you.z - g.z) < g.r
        if g.kind == "convoy":
            alive = [u for u in self.lorries if not u.dead]
            return bool(alive) and all(math.hypot(u.x - g.x, u.z - g.z) < g.r + 9 * k
                                       for k, u in enumerate(sorted(alive, key=self._to_go)))
        return False

    # -- those not at your keys

    def _pick(self, u):
        """Who u goes for: the nearest it can see, more or less."""
        m = u.mind
        best, who = 1e9, None
        reach = 270.0 if m.alert else 150.0
        eye = u.eye()
        for q in self.units:
            if q.side == u.side or q.dead or q.kind == "target":
                continue
            d = math.hypot(q.x - u.x, q.z - u.z)
            if q.kind == "suit":
                seen = q.spec.get("unseen", 1.0) if q is self.you else 1.0
                if d > reach * (0.55 if u.side else 0.7) * seen:
                    continue
            if d > reach:
                continue
            k = d
            if q is m.see:
                k *= 0.7
            if q is m.want:
                k *= 0.2
            if q is self.mech and self.pilot is not None:
                k = k * 1.7 + 30                                # an empty mech is no danger
            if q.role == "convoy" and u.role == "raid":
                k *= 0.75
            if k < best and self.field.sees(eye, q.middle()):
                best, who = k, q
        return who

    def _think(self, u, dt):
        m = u.mind
        m.wait -= dt
        see = m.see
        if see is not None and (see.dead or see.side == u.side):
            see = m.see = None
        if m.wait <= 0:
            m.wait = 0.28 + 0.2 * m.rng.random()
            see = m.see = self._pick(u)
            if see is not None:
                if not m.alert:
                    m.alert = True
                    self._shout(u, (see.x, see.z))
                    if u.side:
                        self.events.append(("spotted", u))
                m.known = (see.x, see.z)
            elif u.side == 0 and m.alert and self.t - u.hurt_at > 4:
                m.alert = False
            if m.rng.random() < 0.08:
                m.turn = -m.turn
            m.off[0] += (m.rng.uniform(-1, 1) - m.off[0]) * 0.5
            m.off[1] += (m.rng.uniform(-1, 1) - m.off[1]) * 0.5
            self._plan(u, see)
        way = (0.0, 0.0)
        jump = False
        if m.want_at is not None and u.spec["v"] > 0:
            way = self._follow(u, m.want_at)
            if way != (0.0, 0.0):                               # held up by something?
                if m.last is not None and abs(u.v) < 0.8:
                    m.stuck += dt
                else:
                    m.stuck = max(0.0, m.stuck - dt)
                m.last = (u.x, u.z)
                if m.stuck > 1.6:
                    m.stuck, m.route_at, m.turn = 0.0, -99.0, -m.turn
                jump = bool(u.spec.get("jets")) and m.stuck > 0.8 and u.heat < 60
        if see is not None:
            g = next((g for g in u.guns.values() if not g.strikes and not g.spec.get("guard")), None)
            at = self._lead(u, see, g.spec.get("v") if g else None)
            eye = u.eye()
            far = math.dist(at, eye)
            out = 0.020 * m.aim * self.level["aim"] * (1.0 if u.side else 0.8) * far * (
                1.0 + 0.05 * abs(see.v)) * (1.5 if see.kind == "suit" else 1.0)
            at = (at[0] + m.off[0] * out, at[1] + m.off[1] * out * 0.5, at[2] - m.off[0] * out)
            yaw = math.atan2(at[0] - eye[0], at[2] - eye[2])
            pitch = math.atan2(at[1] - eye[1], math.hypot(at[0] - eye[0], at[2] - eye[2]))
        elif m.target_box is not None:
            b = m.target_box
            at = (b.x, b.y + b.h * 0.5, b.z)
            eye = u.eye()
            yaw = math.atan2(at[0] - eye[0], at[2] - eye[2])
            pitch, far = 0.0, math.dist(at, eye)
        else:
            at, far, pitch = None, 0.0, 0.0
            yaw = math.atan2(*way) if way != (0.0, 0.0) else u.look
            if way == (0.0, 0.0) and m.alert and m.known is not None:
                yaw = math.atan2(m.known[0] - u.x, m.known[1] - u.z)
        k = (2.4 if u.kind == "mech" else 1.5 if u.kind == "turret" else 3.5) * dt
        look = u.look + _clamp(_turn(yaw - u.look), -k, k)
        m.burst -= dt
        if m.burst < -m.rest:                                   # shoots a while, then draws breath
            m.burst = m.rng.uniform(1.0, 2.4)
            m.rest = m.rng.uniform(0.5, 1.5) * (1.4 if u.side else 0.7)
        u.guarding = False
        for slot in ("right", "left"):
            g = u.guns.get(slot)
            if g is not None and g.spec.get("guard") and at is not None and m.burst < 0:
                u.guarding = True
        self._drive(u, dt, way, look, pitch, jump)
        if at is not None and m.burst > 0 and abs(_turn(yaw - u.look)) < 0.2:
            for slot, g in list(u.guns.items()):
                s = g.spec
                if g.wait > 0 or s.get("guard") or u.heat + s["heat"] > m.nerve:
                    continue
                if g.strikes and far - u.r - 2.0 > s["reach"] or not g.strikes and far > s["far"] * 0.95:
                    continue
                if slot == "back" and s.get("salvo", 1) > 1:
                    if m.see is None or m.rng.random() < 0.6:   # takes a while to lock
                        g.wait = 0.5
                        continue
                    self.events.append(("incoming", u, m.see))
                u.target = m.see
                self.fire(u, slot, at)

    def _plan(self, u, see):
        """Where to go next."""
        m = u.mind
        here = (u.x, u.z)
        m.target_box = None
        goal, stop = None, 0.0
        if u.role == "yours" or u.role == "left":
            if m.follow is not None:
                goal, stop = (m.follow.x, m.follow.z), 12.0
        elif u.role == "wing":
            lead = self.you
            goal, stop = (lead.x, lead.z), 26.0
            if m.want is not None and m.want.dead:
                m.want = None
            chase = m.want or see
            if chase is not None and math.hypot(lead.x - u.x, lead.z - u.z) < 130:
                goal, stop = self._stance(u, chase), 5.0
        elif see is not None and u.kind != "turret":
            goal, stop = self._stance(u, see), 5.0
            if u.role == "" and math.hypot(goal[0] - m.post[0], goal[1] - m.post[1]) > (
                    110 if u.kind != "suit" else 22):
                goal, stop = m.post, 8.0
        elif u.role == "raze" and self.beacon is not None:
            goal, stop = (self.beacon.x, self.beacon.z), 75.0
        elif u.role == "raid":
            lead = next((q for q in self.lorries if not q.dead), None) or self.you
            goal, stop = (lead.x, lead.z), 45.0
        elif m.alert and m.known is not None and math.dist(m.known, m.post) < (150 if u.kind != "suit" else 20):
            goal, stop = m.known, 20.0
        elif math.dist(here, m.post) > 12:
            goal, stop = m.post, 6.0
        if u.role == "raze" and see is None and self.beacon is not None and not self.beacon.down:
            b = self.beacon
            if math.hypot(b.x - u.x, b.z - u.z) < 150 and self.field.ray(
                    u.eye(), _unit(u.eye(), (b.x, b.y + b.h * 0.5, b.z)), 200.0)[1] is b:
                m.target_box = b
        if goal is None or math.hypot(goal[0] - u.x, goal[1] - u.z) < stop:
            m.want_at = None
        else:
            m.want_at = (float(goal[0]), float(goal[1]))

    def _stance(self, u, q):
        """Where to fight somebody from: closer or further, always sideways."""
        dx, dz = u.x - q.x, u.z - q.z
        d = math.hypot(dx, dz) or 1.0
        guns = [g for g in u.guns.values() if not g.spec.get("guard") and not g.dry]
        if any(g.strikes for g in guns) and u.kind == "mech" and u.whole > 0.4:
            near = u.r + q.r + 3.0
        elif guns:
            near = min(120.0, max(35.0, 0.42 * min(g.spec.get("far", 60) for g in guns)))
        else:
            near = 170.0
        if u.kind == "suit":
            near = 35.0
        a = math.atan2(dx, dz) + u.mind.turn * (0.5 if near > 20 else 0.05)
        k = near if d > near * 0.6 else near * 1.2
        return q.x + math.sin(a) * k, q.z + math.cos(a) * k

    def _follow(self, u, goal):
        """The way to walk now to get somewhere."""
        m = u.mind
        r = 3.0 if u.r > 1.5 else 0.6
        moved = m.route_to is None or math.dist(m.route_to, goal) > 14.0
        if (moved or self.t - m.route_at > 6.0) and self.t - m.route_at > 0.8 and self._paths < 2:
            self._paths += 1
            m.route, m.route_at, m.route_to = self.field.path((u.x, u.z), goal, r), self.t + m.rng.random(), goal
        while m.route and math.hypot(m.route[0][0] - u.x, m.route[0][1] - u.z) < (4.0 if r > 1.5 else 1.0):
            m.route.pop(0)
        to = m.route[0] if m.route else goal
        dx, dz = to[0] - u.x, to[1] - u.z
        d = math.hypot(dx, dz)
        return _round(self.units, u, dx / d, dz / d) if d > (2.0 if r > 1.5 else 0.5) else (0.0, 0.0)


def _round(units, u, dx, dz):
    """A direction (a unit vector) bent round whoever is standing just ahead."""
    for q in units:
        if q is u or q.dead or q.r < u.r * 0.6:
            continue
        ox, oz = q.x - u.x, q.z - u.z
        r = (q.r * 0.75 if u.kind == "suit" and q.kind == "mech" else q.r) + u.r + 1.0
        fore, side = ox * dx + oz * dz, ox * dz - oz * dx       # side > 0: it's to the right of the way
        if -0.3 * r < fore < r + 3.0 and abs(side) < r:
            k = 1.0 if side > 0 else -1.0
            a = 1.25 if fore < r else 0.7
            c, s = math.cos(a), math.sin(a) * -k
            dx, dz = dx * c + dz * s, dz * c - dx * s
            break
    return dx, dz


def _unit(a, b):
    d = [q - p for p, q in zip(a, b)]
    n = math.sqrt(sum(c * c for c in d)) or 1.0
    return [c / n for c in d]


# --------------------------------------------------------------------------- playing by itself

class Autopilot:
    """Plays a battle the way a person might, a sound one: fight.step(dt, **pilot.drive(dt)). For tests, and for
    something to watch behind a title."""

    def __init__(self, battle, skill=1.0):
        self.b, self.skill = battle, skill
        self.rng = random.Random(battle.job["seed"] + 5)
        self.t = self.wait = 0.0
        self.foe, self.side, self.route, self.route_at, self.route_to = None, 1, [], -99.0, None
        self.look = (battle.you.look, 0.0)
        self.stuck, self.was = 0.0, None

    def _walk(self, goal, stop):
        """The way to walk to a place, or None when near enough."""
        u, f = self.b.you, self.b.field
        d = math.hypot(goal[0] - u.x, goal[1] - u.z)
        if d < stop:
            self.stuck = 0.0
            return None
        r = 3.0 if u.r > 1.5 else 0.6
        if self.route_to is None or math.dist(goal, self.route_to) > 10 or self.t - self.route_at > 5:
            self.route, self.route_at, self.route_to = f.path((u.x, u.z), goal, r), self.t, goal
        while self.route and math.hypot(self.route[0][0] - u.x, self.route[0][1] - u.z) < (4.0 if r > 1.5 else 0.8):
            self.route.pop(0)
        to = self.route[0] if self.route else goal
        dx, dz = to[0] - u.x, to[1] - u.z
        d = math.hypot(dx, dz) or 1.0
        return _round(self.b.units, u, dx / d, dz / d) if math.dist((u.x, u.z), goal) > stop + 5 else (dx / d, dz / d)

    def drive(self, dt):
        b, u = self.b, self.b.you
        self.t += dt
        self.wait -= dt
        foot = u is b.pilot
        eye = u.eye()
        if self.wait <= 0:
            self.wait = 0.25
            best, self.foe = 1e9, None
            for q in b.units:
                if q.side == 0 or q.dead:
                    continue
                d = math.dist(q.middle(), eye)
                if d > (260 if not foot else 110):
                    continue
                k = d * (0.6 if q.mind is not None and q.mind.alert else 1.0) * (1.6 if q.kind == "suit" else 1.0)
                if k < best and b.field.sees(eye, q.middle()):
                    best, self.foe = k, q
            if self.rng.random() < 0.05:
                self.side = -self.side
        foe = self.foe if self.foe is not None and not self.foe.dead and self.foe.side else None
        goal, stop, box, use = self._errand(foot)
        way = None
        guns = [q for q in u.guns.values() if q.ammo is not None]
        crate = min((i for i in b.items if i["kind"] == "ammo"), default=None,
                    key=lambda i: math.hypot(i["x"] - u.x, i["z"] - u.z)) if guns and all(q.dry for q in guns) else None
        if crate is not None:
            way = self._walk((crate["x"], crate["z"]), 0.5)
        elif foe is not None:
            d = math.hypot(foe.x - u.x, foe.z - u.z)
            if foot and goal is not None and foe.kind != "suit":
                way = self._walk(goal, stop)                    # no use standing up to a mech
            else:
                near = 26.0 if foot else 95.0
                if goal is not None and not foot and d > 60 and b.kind in ("convoy", "hold") \
                        and math.hypot(goal[0] - u.x, goal[1] - u.z) > 90:
                    way = self._walk(goal, stop)
                else:
                    a = math.atan2(u.x - foe.x, u.z - foe.z) + self.side * 0.4
                    way = self._walk((foe.x + math.sin(a) * near, foe.z + math.cos(a) * near), 3.0)
        elif goal is not None:
            way = self._walk(goal, stop)
        at, v = None, None
        g = u.guns.get("right") or u.guns.get("left") or u.guns.get("back")
        if foe is not None:
            v = g.spec.get("v") if g else None
            at = b._lead(u, foe, v)
        elif box is not None:
            at = (box.x, box.y + box.h * 0.45, box.z)
        if at is not None:
            yaw = math.atan2(at[0] - eye[0], at[2] - eye[2])
            pitch = math.atan2(at[1] - eye[1], math.hypot(at[0] - eye[0], at[2] - eye[2]))
        elif way is not None:
            yaw, pitch = math.atan2(*way), 0.0
        else:
            yaw, pitch = self.look
        k = (3.0 if not foot else 6.0) * dt
        off = _turn(yaw - self.look[0])
        self.look = (_turn(self.look[0] + _clamp(off, -k, k)), self.look[1] + _clamp(pitch - self.look[1], -k, k))
        fire = [False, False, False]
        if at is not None and abs(off) < 0.12:
            far = math.dist(at, eye)
            for k, slot in enumerate(("right", "left", "back")):
                w = u.guns.get(slot)
                if w is None:
                    continue
                s = w.spec
                if s.get("guard"):
                    fire[k] = foe is not None and u.heat > 70
                elif w.strikes:
                    fire[k] = far < s["reach"] + 4
                elif far < s["far"] and u.heat + s["heat"] < 92:
                    fire[k] = s.get("salvo", 1) == 1 or u.lock >= 1.0
        move = (0.0, 0.0)
        jump = False
        if way is not None:
            s, c = math.sin(self.look[0]), math.cos(self.look[0])
            move = (s * way[1] - c * way[0], s * way[0] + c * way[1])
            if self.was is not None and math.hypot(u.x - self.was[0], u.z - self.was[1]) < 0.4 * dt:
                self.stuck += dt
            else:
                self.stuck = max(0.0, self.stuck - dt)
            if self.stuck > 1.5:
                self.stuck, self.route_at, self.side = 0.0, -99.0, -self.side
                jump = True
        self.was = (u.x, u.z)
        flush = u.kind == "mech" and (u.shut > 0 or u.heat > 88 and foe is not None)
        return dict(move=move, look=self.look, fire=tuple(fire), jump=jump, use=use, flush=flush, assist=0.03)

    def _errand(self, foot):
        """What it's about: (where, how near, a building to shoot at, whether to hold use)."""
        b, u = self.b, self.b.you
        todo = [g for g in b.goals if not g.done]
        if foot:
            got = b.hand()
            jobs = [g for g in todo if g.kind in ("use", "carry") and g is not b.carrying]
            if b.carrying is None and jobs and not (b.mech.dead and got and got[0] == "take"):
                g = min(jobs, key=lambda g: math.hypot(g.x - u.x, g.z - u.z))
                far = math.hypot(g.x - b.mech.x, g.z - b.mech.z)
                if b.mech.dead or far < 75:
                    return (g.x, g.z), 1.6, None, got is not None and got[0] == g.kind
            if not b.mech.dead:
                m = b.mech
                return (m.x, m.z), m.r + 1.0, None, got is not None and got[0] == "in"
            prey = [q for q in b.units if q.helpless and q.side == 1 and q.name in PLAYABLE]
            if prey:
                q = min(prey, key=lambda q: math.hypot(q.x - u.x, q.z - u.z))
                return (q.x, q.z), q.r + 1.0, None, got is not None and got[0] == "take"
            if b.carrying is not None:
                s = b.field.site("start")[0]
                return (s.x, s.z), 4.0, None, False
        if not todo:
            return None, 0.0, None, False
        g = min(todo, key=lambda g: math.hypot(g.at()[0] - u.x, g.at()[2] - u.z))
        x, _, z = g.at()
        if g.kind == "destroy":
            box = g.box
            if box is None:
                return (x, z), 60.0, None, False
            seen = b.field.ray(u.eye(), _unit(u.eye(), (box.x, box.y + box.h * 0.45, box.z)), 230.0)[1] is box
            return (x, z), (90.0 if seen else 14.0), box if seen else None, False
        if g.kind in ("use", "carry"):                          # walk up to the wall, and get out if it's quiet
            near = math.hypot(x - u.x, z - u.z) < 34
            quiet = self.foe is None
            return (x, z - 24.0), 8.0, None, near and quiet and not foot
        if g.kind == "convoy":
            lead = min((q for q in b.lorries if not q.dead), key=b._to_go, default=None)
            return ((lead.x, lead.z), 16.0, None, False) if lead else (None, 0.0, None, False)
        if g.kind == "hold":
            return (x, z - 36), 14.0, None, False
        if g.kind == "kill" and b.beacon is not None and math.hypot(x - b.beacon.x, z - b.beacon.z) > 170:
            return (b.beacon.x, b.beacon.z - 36), 14.0, None, False
        return (x, z), 50.0 if g.kind != "reach" else 4.0, None, False


# --------------------------------------------------------------------------- the company

KINDS = {
    "shakedown": dict(title="Shakedown", pay=1200, about="Walk the mech round, shoot the targets, and see that you can "
                      "still find the ladder down."),
    "raid": dict(title="Raid", pay=2600, about="Break the marked buildings. More of them come once you start."),
    "hold": dict(title="Hold the relay", pay=2800, about="They want the command post flat. They come in waves."),
    "hunt": dict(title="Hunt", pay=3000, about="One pilot has cost our client enough. Bring that mech down."),
    "recover": dict(title="Recovery", pay=2700, about="Two cases in walled yards. The gates are too narrow for a mech, "
                    "so you'll be going in on foot."),
    "breach": dict(title="Breach", pay=3200, about="A field covers the works. Shut it down from both yards, on foot, "
                   "then break what's inside."),
    "convoy": dict(title="Convoy", pay=2700, about="Three lorries have a long road to go. See that some of them "
                   "get there.")}
OPENS = {"moor": 1, "canyon": 2, "fell": 4, "ash": 6}           # the rank each country asks for
WINGS = [("Juniper Vail", "strider", 700, 1), ("Corin Ashdown", "striker", 1300, 3),
         ("Mother Pell", "assault", 2200, 5), ("Isolde Wren", "bombard", 3200, 7)]
SINK, PLATE = 450, 600                                          # what a ton of cooling and of armour cost
BAYS = 6


class Company:
    """What lasts between battles: money, name, the mechs in their bays, the store. All of it saves."""

    def __init__(self, seed=0, name="Brackmoor Company"):
        self.seed, self.name = int(seed), name
        self.money, self.renown, self.week = 2500, 0, 0
        self.garage = [new_mech("raptor", "olive")]
        self.active = 0
        self.store = {}                                         # {"arm:rifle": how many, "back:pods": ...}
        self.suits, self.suit = ["trooper"], "trooper"
        self.hired = None                                       # a wing's name, for the next job
        self.best, self.wins, self.losses = {}, 0, 0
        self.kills, self.taken, self.crowned = 0, 0, False

    # -- standing

    @property
    def rank(self):
        return min(9, 1 + self.renown // 5)

    @property
    def mech(self):
        return self.garage[self.active]

    def lands(self):
        return [t for t in THEMES if OPENS[t] <= self.rank]

    # -- work

    def offers(self):
        """The jobs going this week."""
        rng = random.Random(self.seed * 1009 + self.week * 17 + 3)
        if not self.wins and "shakedown" not in self.best:
            return [self._job("shakedown", "moor", 1, rng)]
        kinds = ["raid", "hold", "recover"] if self.rank < 2 else [k for k in KINDS if k != "shakedown"]
        rng.shuffle(kinds)
        out = [self._job(k, rng.choice(self.lands()), max(1, min(9, self.rank + d)), rng)
               for k, d in zip(kinds, (0, 0, 1) if self.rank > 1 else (0, 0, 0))]
        if self.rank >= 8 and not self.crowned:
            j = self._job("hunt", "ash", 9, rng)
            j.update(final=True, ace="the Iron Regent", title="The Iron Regent", pay=j["pay"] * 3,
                     about="Six legs, a turret beam, and every company in the Marches owes it money. So do we.")
            out[2] = j
        return out

    def _job(self, kind, theme, rank, rng):
        foe, paint = rng.choice(RIVALS)
        ace = rng.choice(ACES)
        pay = int(round(KINDS[kind]["pay"] * (0.75 + 0.3 * rank) * rng.uniform(0.92, 1.12), -1))
        title = KINDS[kind]["title"] if kind != "hunt" else f"Hunt: {ace}"
        return dict(kind=kind, theme=theme, rank=rank, seed=rng.randrange(10 ** 6), foe=foe, paint=paint, ace=ace,
                    pay=pay, title=title, about=KINDS[kind]["about"], place=THEMES[theme]["title"], final=False)

    def battle(self, job, level="normal"):
        wing = next((w for w in WINGS if w[0] == self.hired), None)
        if wing is not None:
            fit = new_mech(wing[1], "teal", name=wing[0])
            if fit["left"] == "shield":
                fit["left"] = "gatling"
            wing = fit
        return Battle(job, self.mech, self.suit, level, wing)

    def settle(self, fight):
        """Pays up (or doesn't), and takes everything home. Returns the report: won, stars, pay, salvage, taken..."""
        stars = 0
        if fight.won:
            stars = 1 + (not fight.lost_mech) + self._well(fight)
        pay = int(fight.job["pay"] * (0.8 + 0.2 * stars) if fight.won else 0.0)
        bounty = 90 * fight.kills.get("mech", 0) * fight.rank + 60 * fight.kills.get("tank", 0) \
            + 30 * fight.kills.get("turret", 0) + 20 * fight.kills.get("suit", 0)
        fee = 0
        wing = next((w for w in WINGS if w[0] == self.hired), None)
        if wing is not None:
            fee = wing[2] if fight.won else wing[2] // 2
        self.money += pay + bounty - fee
        mine = fight.units[0]                                   # yours, whatever you came home in
        if mine.dead:
            self.mech["wear"] = dict(torso=1.0, right=1.0, left=1.0, legs=1.0)
        else:
            self.mech["wear"] = {p: round(1.0 - mine.hp[p] / mine.full[p], 3) for p in mine.hp}
        found = fight.salvage if fight.won else []
        for slot, name in found:
            self._keep(("back:" if slot == "back" else "arm:") + name)
        brought = []
        for m in fight.taken:
            if m.dead or not (fight.won or m is fight.mech):
                continue
            if len(self.garage) >= BAYS:
                worth = self.worth(m.fit) // 3
                self.money += worth
            else:
                fit = dict(m.fit, wear={p: round(1.0 - m.hp[p] / m.full[p], 3) for p in m.hp})
                self.garage.append(fit)
            brought.append(m.name)
            self.taken += 1
        up = self.rank
        if fight.won:
            self.renown += stars + (2 if fight.job["rank"] > up else 0)
            self.wins += 1
            self.best[fight.kind] = max(stars, self.best.get(fight.kind, 0))
            if fight.job.get("final"):
                self.crowned = True
        else:
            self.losses += 1
        self.kills += sum(fight.kills.values())
        self.week += 1
        self.hired = None
        return dict(won=fight.won, reason=fight.reason, stars=stars, pay=pay, bounty=bounty, fee=fee, salvage=found,
                    taken=brought, rank_up=self.rank > up, rank=self.rank, time=fight.t, repair=self.repair_cost(),
                    crowned=fight.won and bool(fight.job.get("final")))

    @staticmethod
    def _well(fight):
        if fight.beacon is not None:
            return int(fight.beacon.hp > 0.5 * fight.beacon.full)
        if fight.lorries:
            return int(sum(not u.dead for u in fight.lorries) == len(fight.lorries))
        return int(not fight.lost_mech and fight.mech.whole > 0.5)

    # -- the bays

    def worth(self, m):
        """What a mech would cost with what's on it."""
        return ((CHASSIS[m["chassis"]]["price"] or 3000) + WEAPONS[m["right"]]["price"] + WEAPONS[m["left"]]["price"]
                + (BACKS[m["back"]]["price"] or 0) + m["sinks"] * SINK + m["plate"] * PLATE)

    def repair_cost(self, i=None):
        m = self.garage[self.active if i is None else i]
        w = m["wear"]
        base = 1400 + 0.13 * (CHASSIS[m["chassis"]]["price"] or 3000)
        return int(round(base * (0.45 * w["torso"] + 0.25 * w["legs"] + 0.15 * w["right"] + 0.15 * w["left"]), -1))

    def mend(self, i=None):
        """Makes a mech whole. The one thing you can owe for: nobody is left without a mech to earn with."""
        i = self.active if i is None else i
        self.money -= self.repair_cost(i)
        self.garage[i]["wear"] = dict(torso=0.0, right=0.0, left=0.0, legs=0.0)
        return True

    def fit_to_go(self, i=None):
        m = self.garage[self.active if i is None else i]
        return m["wear"]["torso"] < 0.9 and room(m) >= 0

    def _keep(self, key):
        self.store[key] = self.store.get(key, 0) + 1

    def _price(self, slot, name):
        return (BACKS if slot == "back" else WEAPONS)[name]["price"]

    def cost(self, slot, name):
        """What fitting something would take out of the till: nothing if it's none, or there's one in the store."""
        if name == "none" or self.store.get(("back:" if slot == "back" else "arm:") + name):
            return 0
        return self._price(slot, name)

    def can_fit(self, slot, name, i=None):
        """"" if a weapon could go there, or why not."""
        m = self.garage[self.active if i is None else i]
        if m[slot] == name:
            return "fitted"
        if self._price(slot, name) is None:
            return "not for sale"
        if room(dict(m, **{slot: name})) < 0:
            return "too heavy"
        if self.cost(slot, name) > self.money:
            return "too dear"
        return ""

    def fit(self, slot, name, i=None):
        """Puts a weapon (or "none") in a mech's right, left or back; the old one goes to the store."""
        i = self.active if i is None else i
        if self.can_fit(slot, name, i):
            return False
        m, kind = self.garage[i], "back:" if slot == "back" else "arm:"
        price = self.cost(slot, name)
        if name != "none" and self.store.get(kind + name):
            self.store[kind + name] -= 1
            if not self.store[kind + name]:
                del self.store[kind + name]
        self.money -= price
        if m[slot] != "none":
            self._keep(kind + m[slot])
        m[slot] = name
        return True

    def tune(self, what, by, i=None):
        """A ton more or less of "sinks" or "plate". Taking some off gives half back."""
        m = self.garage[self.active if i is None else i]
        price = SINK if what == "sinks" else PLATE
        if by > 0 and (room(m) < 1 or self.money < price or m[what] >= 8) or by < 0 and m[what] <= 0:
            return False
        m[what] += by
        self.money -= price if by > 0 else -price // 2
        return True

    def buy(self, chassis, paint="olive"):
        price = CHASSIS[chassis]["price"]
        if not price or price > self.money or len(self.garage) >= BAYS or not self.on_sale(chassis):
            return False
        self.money -= price
        self.garage.append(new_mech(chassis, paint))
        self.active = len(self.garage) - 1
        return True

    def on_sale(self, chassis):
        """Dealers don't show their best to strangers."""
        return self.rank >= dict(strider=1, crawler=2, striker=3, assault=4, bombard=6).get(chassis, 99)

    def sell(self, i):
        if len(self.garage) < 2:
            return False
        m = self.garage.pop(i)
        self.money += int(self.worth(m) * 0.4) - int(0.5 * m["wear"]["torso"] * self.worth(m) * 0.3)
        self.active = min(self.active - (i < self.active), len(self.garage) - 1)
        return True

    def sell_part(self, key):
        if not self.store.get(key):
            return False
        slot, name = key.split(":")
        self.store[key] -= 1
        if not self.store[key]:
            del self.store[key]
        self.money += int(self._price(slot, name) * 0.4)
        return True

    def get_suit(self, name):
        """Wears a suit, buying it first if need be."""
        if name not in self.suits:
            if SUITS[name]["price"] > self.money:
                return False
            self.money -= SUITS[name]["price"]
            self.suits.append(name)
        self.suit = name
        return True

    def hire(self, name):
        """Takes somebody along on the next job (None: nobody). Paid out of the pay."""
        w = next((w for w in WINGS if w[0] == name), None)
        if name is not None and (w is None or self.rank < w[3]):
            return False
        self.hired = name
        return True

    # -- keeping it

    KEEP = ("seed", "name", "money", "renown", "week", "garage", "active", "store", "suits", "suit", "hired", "best",
            "wins", "losses", "kills", "taken", "crowned")

    def to_dict(self):
        import copy
        return {k: copy.deepcopy(getattr(self, k)) for k in self.KEEP}

    @classmethod
    def from_dict(cls, d):
        import copy
        co = cls(d.get("seed", 0))
        for k in cls.KEEP:
            if k in d:
                setattr(co, k, copy.deepcopy(d[k]))
        co.active = min(co.active, len(co.garage) - 1)
        return co
