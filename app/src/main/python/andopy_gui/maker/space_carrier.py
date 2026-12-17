"""Carriers in maker space games: a ship with docking ports (procibattle.shipyard stats "hangar" > 0, such as
the superfreighter) is a mobile base. maker/space_play.py's Flight keeps one Carrier (game.carrier) once the
player owns such a ship:

    bought      at a shipyard (or an industrial world) for its full price, it is delivered to orbit there
                and the player keeps flying their own ship; a carrier the game starts with is flown
    parked      where it was left: its turrets fire at whatever is hostile near it; at zero hull it is
                crippled (it won't fight) until repaired, never lost
    docking     fly a small ship up to it and USE: its window takes the helm (your ship lands in the bay),
                flies another ship from the bay, moves cargo between the holds, mends the hull at the
                mobile base's price, builds drones and walks aboard
    the helm    flying it, it can't dock at stations or planets (they're too small for it), only jump
                gates; B opens its bay window; its bay ships and its hold go with it
    drones      it carries stats "drones" of them and flies up to "drone_control" at once: G launches
                one, H calls them home; they fly with your ship (whichever it is) and attack what is
                hostile to it; lost drones are gone, the bay builds more; a jump calls them back aboard
    walking     its inside is a maker third-person level (walkable/spaceship, superfreighter): the crew
                to talk to, your ships on their pads; walk back to the hatch (or Esc) to return

Hooks for scripts: on_carrier(game, carrier) when one is bought, on_drone(game, drone) when one launches.
"""

import copy
import math
import random

import numpy as np

from andopy_gui import imgui, procgen

DRONE_COST = 600
DRONE_SCALE = 9.0          # the drone model (about 2 m across) in flight's world units
LEASH = 3500.0             # drones launch, and fly, within this of the carrier or your ship
PORT = 220.0               # how near (past the carrier's size) USE docks with it
REPAIR_RATE = 1.0          # credits a hull point at the mobile base (a station charges 2)


def _sy():
    from procibattle import shipyard
    return shipyard


def _np(v):
    return np.array(v, dtype=np.float32)


def _dist(a, b):
    return float(np.linalg.norm(np.asarray(a, dtype=np.float32) - np.asarray(b, dtype=np.float32)))


def is_carrier(design):
    """Whether a design is a mobile base: it has docking ports."""
    return bool(design) and _sy().stats(design).get("hangar", 0) > 0


def is_capital(design):
    """Whether a design is too big to dock at stations and planets (an L hull)."""
    return bool(design) and _sy().CLASS_SIZE.get(design.get("class"), "S") == "L"


class Dock:
    """The parked carrier as something to dock with (USE): a Place-like view of it."""
    kind, role = "carrier", "carrier"

    def __init__(self, carrier):
        self.carrier = carrier
        self.props = {"sells": [], "max_tier": 0, "refit": False}

    @property
    def name(self):
        return self.carrier.name

    @property
    def pos(self):
        return self.carrier.craft.pos

    @property
    def size(self):
        return self.carrier.craft.radius

    @property
    def reach(self):
        return self.carrier.craft.radius + PORT

    @property
    def alive(self):
        return True

    def draw(self, r):
        pass


class Drone:
    """A combat drone: a small, quick ship of the player's team that escorts their ship."""
    team, boss = "player", False

    def __init__(self, flight, carrier, pos):
        from andopy_gui.maker.space_play import SPEED
        self.flight, self.carrier = flight, carrier
        self.name = f"Drone {random.choice('ABCDEFGHJKLMNPRSTVWXZ')}-{random.randint(10, 99)}"
        self.pos, self.yaw, self.speed = _np(pos), random.uniform(0, 360), 0.0
        self.max_speed = 300 * SPEED
        self.turn, self.accel = 170.0, self.max_speed
        self.max_hull = self.hull = 90.0
        self.max_shield = self.shield = 60.0
        self.weapons = [{"kind": "turret", "damage": 4.0, "rate": 1.5, "range": 900.0, "damage_type": "energy",
                         "cool": random.uniform(0, 0.5)}]
        self.radius, self.alive, self.hit_t, self.flash = 9.0, True, 99.0, 0.0
        self.angry, self.target, self.home = False, None, self.pos.copy()
        self.stats = {"regen": 0.0}
        self.capacity, self.hold, self.worth = 0, {}, 0
        self.slot = random.uniform(0, 2 * math.pi)
        self.recalled = False
        self.design = {"class": "drone", "name": self.name}

    # flight's ship interface (space_play.Craft has the same)
    def forward(self):
        h = math.radians(self.yaw)
        return _np((math.sin(h), 0.0, math.cos(h)))

    def steer(self, turn, throttle, dt, cruise=False):
        from andopy_gui.maker.space_play import Craft
        Craft.steer(self, turn, throttle, dt, cruise)

    def recharge(self, dt):
        from andopy_gui.maker.space_play import Craft
        Craft.recharge(self, dt)

    def hurt(self, amount, by=None):
        from andopy_gui.maker.space_play import Craft
        Craft.hurt(self, amount, by)

    def fire(self, dt, target=None, trigger=True):
        from andopy_gui.maker.space_play import Craft
        Craft.fire(self, dt, target, trigger)

    @property
    def cargo(self):
        return 0

    def draw(self, r):
        static = self.carrier.drone_model()
        tint = (1.0, 0.5, 0.45, 1.0) if self.flash > 0 else (1, 1, 1, 1)
        static.draw(r, procgen.yaw_matrix(*self.pos, self.yaw, DRONE_SCALE), tint)


class Carrier:
    """The player's mobile base (see the module doc): design, craft (its ship in flight, kept between
    flights), system (where it is), bay ([{"design", "hull", "hold"}]: ships docked aboard), drones (aboard),
    active (drones out), crippled."""

    def __init__(self, flight, design, system, pos, yaw=0.0, craft=None):
        from andopy_gui.maker.space_play import Craft
        self.f = flight
        self.design = design
        self.name = design.get("name", "Carrier")
        self.system = int(system)
        self.craft = craft or Craft(flight, design, pos, yaw, "player", self.name)
        self.craft.carrier = self
        st = _sy().stats(design)
        self.ports = max(1, int(st.get("hangar", 1)))
        self.drone_cap = int(st.get("drones", 0))
        self.control = int(st.get("drone_control", 0))
        self.drones = self.drone_cap
        self.active = []
        self.bay = []
        self.crippled = False
        self.dock = Dock(self)
        self._drone_model = None

    # ------------------------------------------------------------------ where it is, who flies it
    @property
    def flown(self):
        return self.f.craft is self.craft

    def here(self):
        return self.system == self.f.index

    def parked_here(self):
        return self.here() and not self.flown

    def drone_model(self):
        if self._drone_model is None:
            self._drone_model = self.f.models.get({"asset": "spaceship/craft", "variant": "drone", "seed": 0,
                                                   "params": {}})
        return self._drone_model

    def board(self):
        """Takes the helm: the ship you fly lands in the bay, and you fly the carrier."""
        f = self.f
        if self.flown:
            return False
        if len(self.bay) >= self.ports:
            f.say(f"The {self.name}'s bay is full: fly one of its ships instead.")
            f.play("ui_error")
            return False
        c = f.craft
        self.bay.append({"design": f.ships.ship, "hull": c.hull / max(1.0, c.max_hull), "hold": dict(c.hold)})
        f.docked = None
        self._fly(self.design, self.craft)
        f.say(f"You take the helm of the {self.name}.")
        f.play("ui_confirm", 0.6)
        return True

    def launch(self, entry):
        """Flies a ship from the bay: out of the carrier's stern. The ship you flew docks in its place
        (unless you were flying the carrier, which stays here)."""
        from andopy_gui.maker.space_play import Craft
        f = self.f
        if entry not in self.bay:
            return False
        self.bay = [e for e in self.bay if e is not entry]
        if not self.flown:
            c = f.craft
            self.bay.append({"design": f.ships.ship, "hull": c.hull / max(1.0, c.max_hull), "hold": dict(c.hold)})
        self.system = f.index
        cr = self.craft
        back = -cr.forward()
        new = Craft(f, entry["design"], cr.pos + back * (cr.radius + 60.0), cr.yaw, "player",
                    entry["design"].get("name", "your ship"))
        new.hull = new.max_hull * float(entry.get("hull", 1.0))
        new.hold = dict(entry.get("hold") or {})
        f.docked = None
        self._fly(entry["design"], new)
        f.say(f"The {new.name} launches from the {self.name}.")
        f.play("magic_bolt", 0.5)
        return True

    def _fly(self, design, craft):
        f = self.f
        f.ships.ship = design             # (the same dict: the Hangar's ship is the one flown)
        f.ships._drop_model()
        f._ship_ref = design
        craft.speed = 0.0
        f.craft = craft
        f._throttle = 0.0
        f.target = None

    def deliver(self, near):
        """Where a bought carrier waits: by the place it was bought at."""
        out = near.pos / max(1.0, float(np.linalg.norm(near.pos)))
        self.craft.pos = (near.pos - out * (near.size + self.craft.radius + 250.0)).astype(np.float32)
        self.craft.yaw = math.degrees(math.atan2(float(-out[0]), float(-out[2])))
        self.system = self.f.index

    # ------------------------------------------------------------------ holds, repairs
    def move(self, good, n, to_carrier=True):
        """Moves up to n tonnes of a good between the docked ship's hold and the carrier's; tonnes moved."""
        a, b = (self.f.craft, self.craft) if to_carrier else (self.craft, self.f.craft)
        n = int(min(n, a.hold.get(good, 0), b.capacity - b.cargo))
        if n <= 0:
            return 0
        a.hold[good] -= n
        if a.hold[good] <= 0:
            del a.hold[good]
        b.hold[good] = b.hold.get(good, 0) + n
        return n

    def repair_cost(self):
        c = self.craft
        cost = (c.max_hull - c.hull) * REPAIR_RATE * 0.5
        if not self.flown:
            s = self.f.craft
            cost += (s.max_hull - s.hull) * REPAIR_RATE
        return int(cost)

    def repair(self):
        p, cost = self.f.player, self.repair_cost()
        if cost <= 0:
            return False
        if p.gold < cost:
            self.f.say("You can't afford the repairs.")
            self.f.play("ui_error")
            return False
        p.gold -= cost
        self.craft.hull = self.craft.max_hull
        self.f.craft.hull = self.f.craft.max_hull
        if self.crippled:
            self.crippled = False
            self.f.say(f"The {self.name} is whole again.")
        self.f.play("coin")
        return True

    def cripple(self):
        c = self.craft
        c.alive, c.hull, c.shield = True, 1.0, 0.0
        if not self.crippled:
            self.crippled = True
            self.f.say(f"The {self.name} is crippled: its turrets are silent until it's repaired.", 4.0)
            self.f.play("explosion", 0.8, at=c.pos)
            self.recall()

    # ------------------------------------------------------------------ drones
    def build_drone(self):
        p = self.f.player
        if self.drones + len(self.active) >= self.drone_cap:
            self.f.say("The drone bay is full.")
            return False
        if p.gold < DRONE_COST:
            self.f.say("You can't afford a drone.")
            self.f.play("ui_error")
            return False
        p.gold -= DRONE_COST
        self.drones += 1
        self.f.play("coin")
        return True

    def can_launch(self):
        f = self.f
        return (self.here() and not self.crippled and self.drones > 0 and len(self.active) < self.control
                and (self.flown or _dist(f.craft.pos, self.craft.pos) < LEASH))

    def launch_drone(self):
        if not self.can_launch():
            f = self.f
            if not self.here():
                f.say(f"The {self.name} isn't in this system.", 2.0)
            elif self.crippled:
                f.say(f"The {self.name} is crippled.", 2.0)
            elif self.drones <= 0:
                f.say("No drones aboard: the bay builds more.", 2.0)
            elif len(self.active) >= self.control:
                f.say(f"The {self.name} flies {self.control} drones at once.", 2.0)
            else:
                f.say(f"Too far from the {self.name} to launch drones.", 2.0)
            return None
        cr = self.craft
        d = Drone(self.f, self, cr.pos + cr.forward() * (cr.radius * 0.5) + _np((0, cr.radius * 0.3, 0)))
        d.yaw = cr.yaw
        self.drones -= 1
        self.active.append(d)
        self.f.play("magic_bolt", 0.4, 1.4)
        self.f.scripts.call("on_drone", self.f, d)
        return d

    def recall(self):
        for d in self.active:
            d.recalled = True

    def stow_all(self):
        """Every drone out comes aboard at once (a jump)."""
        self.drones += sum(1 for d in self.active if d.alive)
        self.active = []

    def step(self, dt):
        f = self.f
        if self.parked_here():
            c = self.craft
            c.speed = 0.0
            c.recharge(dt)
            if not self.crippled:
                foe = self.nearest_foe(c.pos, max([w.get("range", 1000) * 0.35 for w in c.weapons] or [350.0]))
                c.fire(dt, foe, foe is not None)
        for d in self.active:
            if d.alive:
                self._drone(d, dt)
        lost = [d for d in self.active if not d.alive]
        if lost:
            f.say(f"{len(lost)} drone{'s' if len(lost) > 1 else ''} lost.", 2.0)
        self.active = [d for d in self.active if d.alive and not getattr(d, "home_now", False)]

    def nearest_foe(self, pos, within):
        f = self.f
        foes = list(f.pirates())
        if f.trade is not None and f.trade.wanted():
            foes += [n for n in f.trade.npcs if n.alive and n.team == "police"]
        foes = [p for p in foes if p.alive and _dist(p.pos, pos) < within]
        return min(foes, key=lambda p: _dist(p.pos, pos)) if foes else None

    def _drone(self, d, dt):
        from andopy_gui.maker.space_play import _bearing, _wrap
        f = self.f
        lead = f.craft
        if d.recalled or not self.here():
            goal = self.craft.pos
            d.steer(-max(-1.0, min(1.0, _wrap(_bearing(d.pos, goal) - d.yaw) / 25.0)), 1.0, dt)
            if _dist(d.pos, goal) < self.craft.radius + 40.0:
                d.home_now = True
                self.drones += 1
            d.recharge(dt)
            return
        foe = f.target if f.target is not None and f.target.alive and getattr(f.target, "team", "") != "player" \
            and _dist(f.target.pos, lead.pos) < 2000 else None
        if foe is not None and f.target.team in ("trader",) or foe is not None and f.target.team == "police" \
                and not (f.trade is not None and f.trade.wanted()):
            foe = None                       # drones don't start crimes
        foe = foe or self.nearest_foe(lead.pos, 1500.0)
        if foe is not None:
            dd = _dist(d.pos, foe.pos)
            aim = _bearing(d.pos, foe.pos)
            err = _wrap(aim - d.yaw) if dd > 120 else _wrap(aim + 120.0 - d.yaw)
            d.steer(-max(-1.0, min(1.0, err / 20.0)), 1.0 if dd > 250 else 0.6, dt)
            d.fire(dt, foe, dd < 900 * 0.35)
        else:                                # in formation round your ship
            d.slot += dt * 0.4
            r = lead.radius + 60.0
            goal = lead.pos + _np((math.cos(d.slot) * r, 8.0, math.sin(d.slot) * r)) + lead.forward() * 40.0
            dd = _dist(d.pos, goal)
            err = _wrap(_bearing(d.pos, goal) - d.yaw)
            d.steer(-max(-1.0, min(1.0, err / 20.0)), min(1.0, dd / 120.0 + lead.speed / d.max_speed), dt)
        d.recharge(dt)
        if _dist(d.pos, lead.pos) > LEASH * 1.5:
            d.recalled = True

    # ------------------------------------------------------------------ drawing
    def draw(self, r, eye):
        if self.parked_here() and _dist(self.craft.pos, eye) < 12000:
            self.craft.draw(r)
        for d in self.active:
            if d.alive and _dist(d.pos, eye) < 5000:
                d.draw(r)

    def radar_dots(self):
        out = []
        if self.parked_here():
            out.append((self.craft.pos, (0.4, 1.0, 0.6, 1.0) if not self.crippled else (1.0, 0.6, 0.3, 1.0), 5.5))
        out += [(d.pos, (0.5, 1.0, 0.7, 1.0), 2.0) for d in self.active if d.alive]
        return out

    def hud(self):
        bits = []
        if self.drone_cap:
            bits.append(f"Drones {len(self.active)} out, {self.drones} aboard (G launch, H recall)")
        if self.flown:
            bits.append("B: the bay")
        elif not self.here():
            bits.append(f"The {self.name} waits in {self.f._galaxy().systems[self.system]['name']}")
        elif self.crippled:
            bits.append(f"The {self.name} is crippled")
        if bits:
            imgui.text_disabled("   ".join(bits))

    # ------------------------------------------------------------------ the window
    def window(self, f):
        """The bay's window: docked at the carrier, or (B) flying it."""
        fl, c, p = self.f, self.craft, self.f.player
        fl._centred(f, f"{self.name}##carrier", 520)
        imgui.text_disabled(f"Mobile base ({self.design['class']})" + ("  CRIPPLED" if self.crippled else ""))
        imgui.text(f"Credits {p.gold}   Hull {int(c.hull)} / {int(c.max_hull)}   Hold {c.cargo} / {c.capacity} t")
        cost = self.repair_cost()
        imgui.begin_disabled(cost <= 0)
        if imgui.button(f"Repair ({cost} credits)" if cost > 0 else "Nothing to repair", (-1, 0)):
            self.repair()
        imgui.end_disabled()
        imgui.separator_text(f"The bay ({len(self.bay)} / {self.ports})")
        if not self.flown:
            if imgui.button(f"Take the helm (the {fl.craft.name} lands in the bay)", (-1, 0)):
                self.board()
                imgui.end()
                return
        for k, e in enumerate(list(self.bay)):
            d = e["design"]
            if imgui.button(f"Fly the {d.get('name', 'ship')} ({d['class']}, hull {int(e['hull'] * 100)}%)##bay{k}",
                            (-1, 0)):
                self.launch(e)
                imgui.end()
                return
        if not self.bay:
            imgui.text_disabled("No ships in the bay.")
        if self.drone_cap:
            imgui.separator_text(f"Drones: {self.drones} aboard, {len(self.active)} out, room for {self.drone_cap}")
            imgui.begin_disabled(self.drones + len(self.active) >= self.drone_cap)
            if imgui.button(f"Build a drone ({DRONE_COST} credits)", (-1, 0)):
                self.build_drone()
            imgui.end_disabled()
        if not self.flown:
            imgui.separator_text("Cargo")
            ship = fl.craft
            goods = sorted(set(ship.hold) | set(c.hold))
            from andopy_gui.maker.space_trade import cargo_name
            for g in goods:
                if "#" in g:
                    continue
                imgui.text(f"{cargo_name(g)}: ship {ship.hold.get(g, 0)}, base {c.hold.get(g, 0)}")
                imgui.same_line()
                if imgui.small_button(f"to the base##to{g}"):
                    self.move(g, ship.hold.get(g, 0), True)
                imgui.same_line()
                if imgui.small_button(f"to the ship##from{g}"):
                    self.move(g, c.hold.get(g, 0), False)
            if not goods:
                imgui.text_disabled("Both holds are empty.")
        imgui.separator()
        if imgui.button("Walk aboard", (-1, 0)):
            fl.walk_aboard()
        if imgui.button("Leave (Esc)" if not self.flown else "Close (B)", (-1, 0)):
            if self.flown:
                fl.bay_open = False
            else:
                fl.undock()
        imgui.end()


# ---------------------------------------------------------------------------- walking aboard

CREW = [("Bay chief Orla", "keeper", 0, ["Pads are clear. Your ships are tied down and fuelled.",
                                         "Mind the drone rails, they bite."]),
        ("Quartermaster Ved", "keeper", 1, ["The holds take three thousand tonnes. Fill them.",
                                            "Anything you move off your ship lands here."]),
        ("Drone master Iskel", "work", 0, ["Eight cradles, four drones up at once. More than that and "
                                           "they start arguing with each other.",
                                           "Lose one and I'll build you another, for a price."]),
        ("First officer Thane", "keeper", 2, ["She's slow, captain, but nothing out there hits harder or "
                                              "takes a hit better.",
                                              "We can't put in at a station: send a small ship down instead."])]


def walk_project(carrier):
    """A maker project of one third-person level: the carrier's inside, its crew, and your ships on its
    pads."""
    from andopy_gui.maker import project as proj
    d = proj.default_data("third_person", f"Aboard the {carrier.name}")
    d["player"]["model"] = {"asset": "characters/modern", "variant": "worker", "seed": 2}
    d["player"]["attack"] = {"kind": "melee", "damage": 5, "rate": 0.6, "range": 1.5}
    d["loot"]["on"] = False
    lv = proj.new_level(carrier.name, "walkable/spaceship", "superfreighter", int(carrier.design.get("seed", 0)) % 4)
    lv["encounters"]["on"] = False
    lv["goal"] = "none"
    lv["environment"].update(sky="night", weather="none", temp=18, hazards="off", music="none")
    d["levels"] = [lv]
    ents = lv["entities"]
    start = proj.new_entity("start", (0.0, 0.0, 5.0), "Start")
    start["anchor"] = "spot:hatch"
    ents.append(start)
    out = proj.new_entity("exit", (0.0, 0.0, -0.4), "The hatch: back to the bridge view", model=None,
                          to="win")
    out["anchor"] = "spot:hatch"
    ents.append(out)
    for k, e in enumerate(carrier.bay + ([{"design": carrier.f.ships.ship}] if not carrier.flown else [])):
        des = e["design"]
        length = float(_sy().fleet.SHIPS[des["class"]]["L"])
        prop = proj.new_entity("prop", (0.0 if k % 2 == 0 else 0.0, 0.0, 10.0 + 10.0 * k),
                               des.get("name", "Ship"),
                               model={"asset": "shipyard/ship", "variant": des["class"], "seed": des.get("seed", 0),
                                      "params": {"style": des.get("style", "plated")}}, solid=False)
        prop["anchor"] = "spot:hatch"
        prop["scale"] = round(min(1.0, 7.0 / max(1.0, length)), 3)
        ents.append(prop)
    for k, (name, spot, i, lines) in enumerate(CREW):
        who = proj.new_entity("npc", (0.0, 0.0, 0.0), name,
                              model={"asset": "characters/modern", "variant": ("worker", "office", "medic",
                                                                               "soldier")[k], "seed": k},
                              role="crew", lines=list(lines), generated=False)
        who["anchor"] = f"spot:{spot}:{i}"
        ents.append(who)
    return proj.Project(d)


class Walk:
    """The player walking aboard the carrier: a maker runtime.Game of walk_project, played in the flight's
    view until they leave by the hatch (or Esc)."""

    def __init__(self, flight, carrier):
        from andopy_gui.maker import runtime
        self.flight = flight
        self.project = walk_project(carrier)
        prepared = getattr(flight, "_aboard_prepared", None)
        self.game = runtime.Game(self.project, flight.view, flight.ui, editor=True, prepared=prepared)
        flight._aboard_prepared = self.game.prepared

    def frame(self, f):
        """A frame aboard; False once the player has left."""
        g = self.game
        keep = g.frame(f)
        if not keep or g.state in ("won", "cleared"):
            g.finish()
            return False
        return True


def copy_design(d):
    return copy.deepcopy(d)
