"""Plays a maker space game (mode "space"; maker/space.py has the format): the player flies their ship from
system to system of a generated galaxy.

Controls: the left thumb (WASD or arrows) steers and sets the throttle: up for more, down for less, left
and right to turn. FIRE (space) fires every gun: fixed guns straight ahead (they aim a little at a foe in
front), turrets at the nearest foe in range. CRUISE (shift) goes five times as fast while no pirate is near.
USE (F) docks at a station or jumps through a gate when you're close. MAP (M) shows the galaxy; TAB picks
the next target. Pinch or the mouse wheel zooms the camera.

Shields take hits first and come back a few seconds after the last one. Each ship's shield is an oval of
blue hex cells round it, unseen until a shot strikes it: then the cells light up and ripple where it hit, in
a flare of blue flame, and it bursts when the shield gives out. At zero hull the ship is lost and
you start again at the last station you docked at, without your cargo. Shooting asteroids breaks them into
ore (more with a mining drill fitted) while there's cargo room; stations buy it. Pirates drop credits, and
sometimes a blueprint that unlocks a part family. Docked, the station's menu repairs, buys ore, and by its
kind refits your ship and sells others (maker.ships' Hangar and the ship designer), sells blueprints or
can be salvaged.

With trade on (the "trade" settings), maker/space_trade.py adds markets and mission boards to inhabited
worlds (USE lands on them), stations and belt outposts, NPC traders and police, crime and piracy: see its
doc. Ore is then sold at the markets, industrial worlds sell ships as shipyards do, and only your own kills
of pirates pay credits.

    from andopy_gui.maker import space_play
    space_play.play(project)                       # a window of its own; the editor's Play uses Flight

Comms: station control clears you to dock and sees you off, pirates taunt you when they come for you and
cry out when they're hit for good, the police order you to stop, and your ship's computer warns of the
shields and the hull and calls the jumps, all in a made-up tongue over a radio, with subtitles
(procibattle.voices barks through andopy_gui.talk.Radio; game.comms). The HUD's Comms button turns them to
voices, subtitles only or off; the "comms" setting ("voices", "subtitles", "off") is where they start.

Scripts (the project's Python files) get hooks: on_start(game), on_system(game, system),
on_update(game, dt), on_dock(game, station), on_kill(game, ship), on_won(game), and maker.ships'
on_refit(game, design, cost) and on_ship(game, design, price). game is the Flight: game.say(text),
game.player.gold (credits), game.craft (your ship: hull, shield, cargo, pos...), game.system (what the
system holds: maker.space.system), game.pirates(), game.spawn_pirate(cls, near=None, name=None),
game.ships (the Hangar), game.flags (kept all game), game.jump(k), game.win(text), and with trade on
game.trade (space_trade.Trade) and its hooks on_trade(game, good, tonnes, credits) and on_mission(game,
mission). game.hail(who, kind, event, **words) says a COMMS line (who: a name, kind: control, pirate,
police or computer).
"""

import copy
import json
import math
import os
import random

import numpy as np

from andopy_gui import awards, controls, imgui, pausing, prizes, procgen, rumble, saves, scene, talk
from procibattle import shields
from andopy_gui.maker import runtime, saving
from andopy_gui.maker import ships as ships_mod
from andopy_gui.maker import space as sp
from andopy_gui.maker import space_carrier, space_trade

SPEED = 0.3          # world units a second for each m/s of the ship's stats
RANGE = 0.35         # world units for each metre of a weapon's range
BOLT_SPEED = 520.0
CRUISE = 5.0
SHIELD_DELAY, SHIELD_RATE = 3.0, 0.12     # seconds after a hit; fraction of the shield a second
AGGRO, CALM = 1300.0, 2600.0              # pirates notice you within AGGRO, give up beyond CALM
DOCK = 160.0                               # how near (past a station's or gate's size) USE works
COMMS = {  # who says what over the comms ({name} and {to} filled in): station control, pirates, police, the ship
    "control": {"dock": ["{name} control: you're cleared to dock.", "Welcome to {name}, pilot.",
                         "Docking clearance granted."],
                "undock": ["You're clear to depart. Safe travels.", "Fly safe out there.", "{name} control, out."],
                "refuse": ["Negative: wanted ships may not dock here.", "Clearance denied. Clean up your record."],
                "danger": ["Hostiles too close! We can't open the doors.", "Deal with those pirates first!"]},
    "pirate": {"taunt": ["Drop your cargo and nobody gets hurt!", "Easy pickings!",
                         "You picked the wrong lane, trader.", "That's a nice ship. It's ours now."],
               "dying": ["Argh! I'm going down!", "Mayday! Mayday!", "You'll pay for this!"]},
    "police": {"halt": ["Halt! Cut your engines!", "This is the police. Stand down!",
                        "You are wanted. Surrender your ship!"]},
    "computer": {"shields": ["Shields down.", "Warning: shields failing."],
                 "hull": ["Warning: hull integrity low.", "Hull damage critical."],
                 "jump": ["Jump drive engaged. Destination {to}.", "Jumping to {to}."]},
}
COMMS_KINDS = {"control": None, "pirate": "man", "police": "woman", "computer": "robot"}
COMMS_MOODS = {"taunt": "sly", "dying": "scared", "halt": "angry", "refuse": "angry", "danger": "scared"}
COMMS_PRIORITY = {"dock": 1, "undock": 1, "refuse": 2, "danger": 2, "taunt": 2, "dying": 2, "halt": 3,
                  "shields": 3, "hull": 4, "jump": 2}
COMMS_MODES = {"voices": "speak", "subtitles": "text", "off": "off"}
BOLT_COLOURS = {"energy": (0.4, 0.8, 1.0), "kinetic": (1.0, 0.85, 0.4), "explosive": (1.0, 0.5, 0.25),
                "style": (0.55, 1.0, 0.6)}


def _np(v):
    return np.array(v, dtype=np.float32)


def _sy():
    from procibattle import shipyard
    return shipyard


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def _bearing(frm, to):
    return math.degrees(math.atan2(float(to[0] - frm[0]), float(to[2] - frm[2])))


def _dist(a, b):
    return float(np.linalg.norm(np.asarray(a, dtype=np.float32) - np.asarray(b, dtype=np.float32)))


class _Pilot:
    """The player as the Hangar and scripts see them: gold (credits), and distance to things."""

    def __init__(self, flight, gold):
        self.flight, self.gold = flight, int(gold)

    @property
    def pos(self):
        return self.flight.craft.pos if self.flight.craft is not None else np.zeros(3, dtype=np.float32)

    def distance(self, other):
        return _dist(self.pos, getattr(other, "pos", other))


class Craft:
    """A ship in flight: design (a procibattle.shipyard design) and its stats, pos, yaw (degrees, 0 facing
    +z), speed, hull, shield, hold ({good: tonnes}: ore, and with trade on what was bought), cargo (the
    tonnes in the hold; setting it sets the ore), team ("player", "pirate", and with trade on "trader" or
    "police")."""

    def __init__(self, flight, design, pos, yaw=0.0, team="pirate", name="", boss=False):
        sy = _sy()
        self.flight, self.design, self.name, self.team, self.boss = flight, design, name, team, boss
        self.stats = st = sy.stats(design)
        self.pos, self.yaw, self.speed = _np(pos), float(yaw), 0.0
        self.max_speed = max(25.0, st["speed"] * SPEED)
        self.turn = max(8.0, float(st["turn"]))
        self.accel = self.max_speed * 0.7
        self.max_hull, self.max_shield = float(st["hull"]), float(st["shield"])
        self.hull, self.shield = self.max_hull, self.max_shield
        self.capacity = int(st.get("cargo", 0))
        self.hold = {}
        self.mining = float(st.get("mining", 0.0))
        self.weapons = [dict(w, cool=random.uniform(0, 0.3)) for w in st.get("weapons", [])]
        self.static = flight.ship_model(design)
        lo, hi = self.static.bounds
        self.radius = max(4.0, float(np.max(np.asarray(hi) - np.asarray(lo))) * 0.5)
        self.alive, self.hit_t, self.flash = True, 99.0, 0.0
        self.home = self.pos.copy()
        self.angry, self.target = False, None
        self.worth = int(sy.price(design) * (0.08 if not boss else 0.25))

    @property
    def cargo(self):
        return int(sum(self.hold.values()))

    @cargo.setter
    def cargo(self, v):
        ore = max(0, int(v) - (self.cargo - self.hold.get("ore", 0)))
        if ore:
            self.hold["ore"] = ore
        else:
            self.hold.pop("ore", None)

    def forward(self):
        h = math.radians(self.yaw)
        return _np((math.sin(h), 0.0, math.cos(h)))

    def steer(self, turn, throttle, dt, cruise=False):
        """turn -1..1 (right is +), throttle 0..1."""
        self.yaw = (self.yaw - turn * self.turn * dt) % 360.0
        top = self.max_speed * (CRUISE if cruise else 1.0)
        want = top * max(0.0, min(1.0, throttle))
        rate = self.accel * (CRUISE if cruise or self.speed > self.max_speed else 1.0)
        self.speed += max(-rate * dt, min(rate * dt, want - self.speed))
        self.pos = self.pos + self.forward() * self.speed * dt
        self.pos[1] *= max(0.0, 1.0 - dt)                  # drift back to the flight plane

    def recharge(self, dt):
        self.hit_t += dt
        self.flash = max(0.0, self.flash - dt)
        if getattr(self, "bubble", None) is not None:   # its hits fade
            self.bubble.step(dt)
        if self.hit_t > SHIELD_DELAY and self.shield < self.max_shield:
            rate = SHIELD_RATE * self.max_shield + float(self.stats.get("regen", 0.0))
            self.shield = min(self.max_shield, self.shield + rate * dt)
        if self.stats.get("repair"):
            self.hull = min(self.max_hull, self.hull + float(self.stats["repair"]) * 0.05 * dt)

    def hurt(self, amount, by=None):
        if not self.alive:
            return
        self.hit_t, self.flash = 0.0, 0.15
        self.angry = True
        if self.shield > 0:
            took = min(self.shield, amount)
            self.shield -= took
            amount -= took
            if took > 0:
                self.flight.shield_hit(self, took, by)
        mine = self is self.flight.craft
        if mine:
            self.flight.rumble("block" if amount <= 0 else "hurt")
        self.hull -= amount
        if self.hull <= 0:
            self.hull = 0.0
            self.alive = False
            self.flight.destroyed(self, by)

    def fire(self, dt, target=None, trigger=True):
        """Fires the guns that are ready: fixed guns ahead (aimed a little at target if it's in front),
        turrets at target."""
        f = self.flight
        for w in self.weapons:
            w["cool"] -= dt
            if w["cool"] > 0 or not trigger:
                continue
            reach = float(w.get("range", 900.0)) * RANGE
            fwd = self.forward()
            aim = fwd
            turret = w.get("kind") == "turret"
            if target is not None and target.alive:
                to = target.pos + target.forward() * target.speed * (_dist(self.pos, target.pos) / BOLT_SPEED)
                v = to - self.pos
                d = float(np.linalg.norm(v))
                if 1e-3 < d < reach * 1.1:
                    v = v / d
                    if turret or float(np.dot(v, fwd)) > math.cos(math.radians(14)):
                        aim = v
                elif turret:
                    continue
            elif turret:
                continue
            w["cool"] = 1.0 / max(0.2, float(w.get("rate", 1.0)))
            colour = BOLT_COLOURS.get(w.get("damage_type") or "energy", (0.4, 0.8, 1.0))
            if self.team == "pirate":
                colour = (1.0, 0.35, 0.3)
            f.bolts.append({"pos": self.pos + fwd * self.radius * 0.8, "vel": aim * BOLT_SPEED + fwd * self.speed,
                            "life": reach / BOLT_SPEED, "damage": float(w.get("damage", 4.0)), "team": self.team,
                            "by": self, "colour": colour, "size": 1.2 + 0.08 * float(w.get("damage", 4.0)) ** 0.5})
            f.play("magic_bolt", 0.25 if self.team == "player" else 0.15, random.uniform(0.9, 1.15), at=self.pos)

    def draw(self, r):
        m = procgen.yaw_matrix(*self.pos, self.yaw)
        tint = (1.0, 0.5, 0.45, 1.0) if self.flash > 0 else (1, 1, 1, 1)
        self.static.draw(r, m, tint)


def bubble_of(ship):
    """The ship's shield bubble (made the first time it's struck): an oval round its model, or a sphere of its
    radius for one without a model. Only its look: the numbers are ship.shield and ship.max_shield."""
    b = getattr(ship, "bubble", None)
    if b is None:
        static = getattr(ship, "static", None)
        if static is not None and getattr(static, "bounds", None) is not None:
            centre, radii = shields.fit_box(*static.bounds)
        else:
            centre, radii = (0.0, 0.0, 0.0), (ship.radius * 1.2,) * 3
        b = ship.bubble = shields.Shield.ship(max(1.0, ship.max_shield), radii=radii, centre=centre)
    return b


class _Aim:
    """A still point to aim at (a rock, for mining)."""
    alive, speed = True, 0.0

    def __init__(self, pos):
        self.pos = pos

    @staticmethod
    def forward():
        return _np((0, 0, 1))


class Place:
    """A station, a gate or (with trade on) an inhabited planet to land at: name, kind ("station"/"gate"/
    "planet"), pos, size, and its plan dict. A planet's model is drawn with the other bodies (static None)."""

    def __init__(self, kind, plan, static, scale):
        self.kind, self.plan, self.static, self.scale = kind, plan, static, scale
        self.name, self.pos, self.size = plan["name"], _np(plan["pos"]), float(plan["size"])
        self.role = plan.get("role")
        self.reach = self.size + DOCK
        self.alive = True
        self.props = {"sells": ["*"], "max_tier": 0}         # as a shipyard (maker.ships.Hangar)
        self.yaw = _bearing(self.pos, (0, 0, 0))

    def draw(self, r):
        if self.static is not None:
            self.static.draw(r, procgen.yaw_matrix(*self.pos, self.yaw, self.scale))


class SpaceSky(procgen.Sky):
    """A procibattle.space sky (stars, the galaxy's band, nebulae) drawn behind everything."""

    def __init__(self, preset="deep", seed=0, width=1024):
        from procibattle import space as S
        path = os.path.join(procgen.cache_dir(), "space", f"sky_{preset}_{seed}_{width}.npy")
        try:
            pixels = np.load(path)
        except (OSError, ValueError):
            pixels = S.sky(preset, seed).panorama(width)
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                np.save(path, pixels)
            except OSError:
                pass
        self.preset, self.pixels, self.lighting = preset, pixels, None
        self.clear_colour = (0.0, 0.0, 0.01, 1.0)
        self._gpu = None


PAD = {"rt": ("@fire", "Fire"), "a": ("@use", "Use"), "lt": ("@cruise", "Cruise"), "rb": ("Tab", "Next target"),
       "x": ("@drones", "Drones"), "y": ("b", "Bay"), "select": ("m", "Map"),
       "start": ("Escape", "")}       # a gamepad's buttons in flight (andopy_gui.gamepad)


class Flight(awards.Host):
    """A space game (see the module doc): frame(f) each frame, False once it stops."""

    def __init__(self, project, view, ui, editor=False, start=None):
        from andopy_gui import touch
        self.project, self.view, self.ui, self.editor = project, view, ui, editor
        self.st = sp.settings(project)
        self.pad = touch.layer(view)
        self.keys = runtime.keys_for(view)
        self.scripts = runtime.Scripts(project)
        self.cam = scene.Camera(fov=60, near=1.0, far=30000)
        self.player = _Pilot(self, self.st.get("credits", 400))
        self.ships = ships_mod.Hangar(self)
        if self.ships.ship is None:
            self.ships.set_ship(_sy().stock("scout", name="Scout"))
        self.flags, self.visited = {}, set()
        self.prepared = {}                     # (the editor keeps 3D levels a play has built: none here)
        self.models, self._ship_models = runtime.Models(), {}
        self.index = int(start if start is not None else self.st.get("start", 0)) % int(self.st["galaxy"]["systems"])
        self.system = None
        self.craft, self.foes, self.rocks, self.stations, self.gates = None, [], [], [], []
        self.worlds = []                       # planets to land at (trade)
        self.bolts, self.fx, self.sky = [], procgen.Effects(), None
        self.bubbles, self.struck = procgen.Shields(level=2), []     # ships' shields, seen when struck
        self.bodies = []                       # (Static, matrix) of the star, planets and moons
        self.docked, self.target, self.map_open = None, None, False
        self.state, self.result, self.running = "loading", "", True
        self.loader, self.arrive_from = None, None
        self.respawn = None                    # (system, station name) to come back at
        self.time, self.msg, self.msg_t = 0.0, "", 0.0
        self.dist, self.cruise, self._throttle = 1.0, False, 0.0
        self.started, self._ship_ref = False, None
        self.salvaged = set()
        self._ball = None
        self.carrier = None                    # maker.space_carrier: the player's mobile base, once they own one
        self.bay_open, self.walk = False, None
        self.owners = []
        self._buttons()
        self.fingers = {}
        self.comms = talk.Radio(gap=8.0, priority=COMMS_PRIORITY)
        self.comms_mode = self.st.get("comms", "voices") if self.st.get("comms") in COMMS_MODES else "voices"
        self.comms.mode = COMMS_MODES[self.comms_mode]
        self._callers, self._tongue, self._was = {}, None, (1.0, 1.0)
        self.trade = space_trade.Trade(self) if (self.st.get("trade") or {}).get("on") else None
        self.slot = None if editor else saving.slot_for(project)     # Continue, and autosaves
        self.auto, self._saved = saves.Auto(), None
        self.cups = saving.awards_for(project, editor)
        self.pause = None                      # andopy_gui.pausing; in the editor, Esc stops the game instead
        if not editor:
            self.pause = pausing.Pause(self.keys, area=(0.93, 0.25, 1.0, 0.345), keys=("escape",), how=self._how,
                                       leave="Leave the game" if self.slot is not None else None, awards=self.cups)
        if self.slot is not None and self.slot.exists():
            self.state = "title"
        else:
            self.goto(self.index)

    def _draw_list(self):
        return self.pause.draw_list() if self.pause is not None else imgui.get_foreground_draw_list()

    def _how(self):
        return ("W, S, A and D steer and set the throttle, the mouse looks round. Left click fires, F uses, Tab "
                "picks a target, shift cruises, M is the map, B the bay." if self.keys.mouse else
                "Left thumb: steer and throttle. Drag to look round. FIRE shoots, USE docks and jumps, CRUISE goes "
                "faster. Tap a ship to target it.")

    def _buttons(self):
        pad = self.pad
        for o in self.owners:
            pad.remove(o)
        self.stick = pad.stick((0, 0.3, 0.45, 1), radius=70)
        self.fire_btn = pad.button((0.8, 0.62, 1, 1), name="fire")
        self.use_btn = pad.button((0.8, 0.38, 1, 0.6), name="use")
        self.cruise_btn = pad.button((0.62, 0.72, 0.8, 1), name="cruise")
        self.drone_btn = pad.button((0.62, 0.5, 0.8, 0.7), name="drones")
        self.owners = [self.stick, self.fire_btn, self.use_btn, self.cruise_btn, self.drone_btn]

    # ------------------------------------------------------------------ sounds, words, hooks
    def play(self, name, volume=0.8, pitch=1.0, at=None):
        try:
            return procgen.play(name, volume, pitch, at=at, camera=self.cam if at is not None else None,
                                reach=2500.0)
        except Exception:  # noqa: BLE001  a missing sound is no reason to stop a game
            return None

    def say(self, text, seconds=4.0):
        self.msg, self.msg_t = str(text), seconds

    def hail(self, who, kind, event, answer=False, rest=None, **words):
        """Says a COMMS line on the comms: who (a name: the same voice every time), kind (control, pirate,
        police or computer), event (one of that kind's lines), words to fill in."""
        if kind not in COMMS or event not in COMMS[kind]:
            return False
        b = self._callers.get((who, kind))
        if b is None:
            from procibattle import voices
            if self._tongue is None:
                self._tongue = voices.Language(int(self.st["galaxy"].get("seed", 1)), style="sing")
            sort = COMMS_KINDS[kind] or ("woman", "man", "elder")[sum(map(ord, who)) % 3]  # control: by its name
            b = voices.Barks(voices.voice_for(f"{kind}:{who}", sort), self._tongue, COMMS[kind], True,
                             COMMS_MOODS, seed=len(self._callers))
            self._callers[(who, kind)] = b
        return self.comms.say(b, event, who, answer, rest=rest, **words)

    def _centred(self, f, title, width=380):
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(width, f.width * 0.9), 0))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)

    # ------------------------------------------------------------------ models
    def ship_model(self, design):
        key = json.dumps(design, sort_keys=True)
        if key not in self._ship_models:
            self._ship_models[key] = procgen.Static(_sy().build(design))
        return self._ship_models[key]

    def _model(self, asset, variant, seed, **params):
        return self.models.get({"asset": asset, "variant": variant, "seed": int(seed) % 8, "params": params})

    @staticmethod
    def _fit(static, size):
        lo, hi = static.bounds
        return size / max(1e-3, float(np.max(np.asarray(hi) - np.asarray(lo))) * 0.5)

    # ------------------------------------------------------------------ systems
    def goto(self, k, came_from=None):
        """Starts the jump to system k (the loading screen builds it)."""
        self.index = int(k) % int(self.st["galaxy"]["systems"])
        self.arrive_from = came_from
        if self.carrier is not None:
            self.carrier.stow_all()                 # drones come aboard for the jump
            if self.carrier.flown:
                self.carrier.system = self.index
        self.bay_open = False
        self.loader = procgen.Loader(self._build(), self.project.title)
        self.loading_name = self._galaxy().systems[self.index]["name"]
        self.state = "loading"
        self.docked = self.target = None

    def jump(self, k):
        """Jumps the player to system k at once (for scripts)."""
        self.goto(k, came_from=self.index)

    def _build(self):
        plan = sp.system(self.st, self.index)
        yield 0.05, f"Charting {plan['name']}"
        sky = SpaceSky(plan["sky"]["preset"], plan["sky"]["seed"])
        yield 0.3, "The star and its worlds"
        bodies = []
        sun = self._model("space/star", plan["star"]["variant"], plan["star"]["seed"])
        bodies.append((sun, procgen.yaw_matrix(0, 0, 0, 0, self._fit(sun, plan["star"]["size"]))))
        for b in plan["bodies"]:
            m = self._model("space/planet", b["variant"], b["seed"])
            bodies.append((m, procgen.yaw_matrix(*b["pos"], 0, self._fit(m, b["size"]))))
        yield 0.55, "Stations and gates"
        stations, gates = [], []
        for s in plan["stations"]:
            m = self._model("space/station", s["variant"], s["seed"])
            stations.append(Place("station", s, m, self._fit(m, s["size"])))
        for g in plan["gates"]:
            m = self._model("space/warp_gate", g["variant"], g["seed"])
            gates.append(Place("gate", g, m, self._fit(m, g["size"])))
        worlds = [Place("planet", b, None, 1.0) for b in plan["bodies"] if b.get("dock")]
        yield 0.7, "Asteroids"
        rocks = []
        for r in plan["rocks"]:
            m = self._model("space/asteroid", r["variant"], r["seed"])
            rocks.append({"pos": _np(r["pos"]), "size": r["size"], "ore": r["ore"], "hp": r["size"] * 3.0,
                          "static": m, "scale": self._fit(m, r["size"]), "spin": random.uniform(0, 360)})
        yield 0.8, "Ships"
        foes = []
        sy = _sy()
        for p in plan["pirates"]:
            d = sy.stock(p["class"], style=self.st.get("style", "augmented"), trim="armour_black", seed=p["seed"],
                         tier=p["tier"], name=p["name"])
            c = Craft(self, d, p["pos"], random.uniform(0, 360), "pirate", p["name"].capitalize(), p["boss"])
            foes.append(c)
        if self.craft is None or self._ship_ref is not self.ships.ship:
            self._new_craft()
        yield 1.0, "Ready"
        return plan, sky, bodies, stations, gates, worlds, rocks, foes

    def _new_craft(self):
        old = self.craft
        design = self.ships.ship
        if self.carrier is not None and design is self.carrier.design:   # back at the carrier's helm
            self.craft, self._ship_ref = self.carrier.craft, design
            return
        if self.carrier is None and space_carrier.is_carrier(design):   # the game starts in a carrier
            self.carrier = space_carrier.Carrier(self, design, self.index, old.pos if old is not None else (0, 0, 0))
            self.craft, self._ship_ref = self.carrier.craft, design
            return
        self.craft = Craft(self, design, old.pos if old is not None else (0, 0, 0), old.yaw if old else 0.0,
                           "player", design.get("name", "your ship"))
        if old is not None:            # keep the damage and the cargo (as far as it fits: ore goes first)
            new = self.craft
            new.hull = new.max_hull * (old.hull / max(1.0, old.max_hull))
            new.hold = dict(old.hold)
            over = new.cargo - new.capacity
            for k in sorted(new.hold, key=lambda k: (k != "ore", "#" in k)):
                if over <= 0:
                    break
                take = min(over, new.hold[k])
                new.hold[k] -= take
                over -= take
                if new.hold[k] <= 0:
                    del new.hold[k]
        self._ship_ref = design

    def _enter(self, result):
        plan, self.sky, self.bodies, self.stations, self.gates, self.worlds, self.rocks, self.foes = result
        self.system = plan
        self.bolts, self.fx, self.struck = [], procgen.Effects(), []
        c = self.craft
        back = next((g for g in self.gates if g.plan["to"] == self.arrive_from), None) \
            if self.arrive_from is not None else None
        if back is not None:            # out of the gate we came through, heading in
            out = back.pos / max(1.0, float(np.linalg.norm(back.pos)))
            c.pos = back.pos - out * (back.size + 160.0)
            c.yaw = _bearing(c.pos, (0, 0, 0))
        else:                           # by a station (the respawn one, or the first)
            at = self.stations[0]
            if self.respawn is not None and self.respawn[0] == self.index:
                at = next((s for s in self.stations if s.name == self.respawn[1]), at)
            c.pos = at.pos + _np((0, 0, -(at.size + 120.0)))
            c.yaw = _bearing(c.pos, (0, 0, 0))
        c.speed = 0.0
        self.state = "play"
        if self.trade is not None:
            self.trade.entered(plan)
        self.visited.add(self.index)
        if not self.started:
            self.started = True
            if self.st.get("intro"):
                self.say(self.st["intro"], 6.0)
            self.scripts.call("on_start", self)
        if self.msg_t <= 0 or self.time > 1.0:
            self.say(plan["name"], 3.0)
        self.scripts.call("on_system", self, plan)
        if self._saved is not None:
            d, self._saved = self._saved, None
            self._resume(d)
        self.save()

    # ------------------------------------------------------------------ saved games
    def save(self):
        """Saves the game now (it does so itself on arriving in a system and every half minute)."""
        if self.slot is None or self.state != "play":
            return False
        self.auto.t = 0.0
        return self.slot.write(self.capture(), self.system["name"])

    def capture(self):
        """The game as plain data (see andopy_gui.saves)."""
        def ship(c):
            return {"hull": c.hull, "shield": c.shield, "hold": dict(c.hold), "pos": c.pos, "yaw": c.yaw}
        k, t = self.carrier, self.trade
        return {"index": self.index, "gold": self.player.gold, "ship": self.ships.ship, "parts": self.ships.parts,
                "craft": ship(self.craft), "flags": saves.plain(self.flags), "visited": self.visited,
                "respawn": self.respawn, "salvaged": self.salvaged, "time": self.time,
                "scripts": saving.script_state(self.scripts, self),
                "carrier": None if k is None else dict(
                    ship(k.craft), design=k.design, system=k.system, bay=k.bay, drones=k.drones + len(k.active),
                    crippled=k.crippled, flown=k.flown),
                "trade": None if t is None else t.state()}

    def load(self):
        """Continues the saved game (the loading screen follows). False if it can't be read."""
        d = self.slot.read() if self.slot is not None else None
        if not isinstance(d, dict) or "craft" not in d or d["index"] >= int(self.st["galaxy"]["systems"]):
            return False
        self.ships.set_ship(d["ship"])
        self.ships.parts, self.respawn = d["parts"], d["respawn"]
        self.visited, self.salvaged, self.time = d["visited"], d["salvaged"], d["time"]
        self.index = d["index"]
        k = d["carrier"]
        if k is not None:
            self.carrier = c = space_carrier.Carrier(self, k["design"], k["system"], k["pos"], k["yaw"])
            c.bay, c.drones, c.crippled = k["bay"], k["drones"], k["crippled"]
            c.craft.hull, c.craft.shield, c.craft.hold = k["hull"], k["shield"], k["hold"]
            if k["flown"]:
                self.ships.ship = c.design
        if self.trade is not None and d["trade"] is not None:
            self.trade.load(d["trade"])
        self._saved = d
        self.goto(d["index"])
        return True

    def _resume(self, d):
        """What a new start (and the scripts' on_start) may have changed, once the system is there."""
        c, s = self.craft, d["craft"]
        c.hull, c.shield, c.hold = min(c.max_hull, s["hull"]), min(c.max_shield, s["shield"]), s["hold"]
        if all(_dist(f.pos, s["pos"]) > AGGRO for f in self.foes):      # else by the station: nobody's waiting
            c.pos, c.yaw = _np(s["pos"]), s["yaw"]
        self.player.gold = d["gold"]
        self.flags.clear()
        self.flags.update(d["flags"])
        saving.scripts_loaded(self.scripts, self, d["scripts"])
        self.say(f"Welcome back. {self.system['name']}.", 4.0)

    # ------------------------------------------------------------------ the world
    def pirates(self):
        return [f for f in self.foes if f.alive]

    def spawn_pirate(self, cls="fighter", near=None, name=None, tier=1):
        """A pirate of a hull class near a point (default: ahead of the player, out of sight)."""
        c = self.craft
        at = _np(near) if near is not None else c.pos + c.forward() * 900.0
        d = _sy().stock(cls, style=self.st.get("style", "augmented"), trim="armour_black", tier=tier,
                        seed=random.randrange(1 << 20), name=name or f"Pirate {cls}")
        p = Craft(self, d, at + _np((random.uniform(-80, 80), 0, random.uniform(-80, 80))), random.uniform(0, 360),
                  "pirate", name or f"Pirate {cls}")
        p.angry = True
        self.foes.append(p)
        return p

    def threats(self):
        """Pirates (and with trade on the police, while you're wanted) that are after you, or would be."""
        if self.trade is None:
            return self.pirates()
        friend = self.trade.pirate_friend()
        out = [p for p in self.pirates() if not friend or p.angry and getattr(p, "provoked", False)]
        if self.trade.wanted():
            out += [n for n in self.trade.npcs if n.alive and n.team == "police"]
        return out

    def shield_hit(self, ship, took, by=None):
        """A shot spent on a ship's shield: its oval lights up where it struck (on the side facing the shooter),
        a blue flare, a crackle, and a burst if that was the last of it."""
        b = bubble_of(ship)
        m = procgen.yaw_matrix(*ship.pos, ship.yaw)
        src = getattr(by, "pos", None)
        d = self.bubbles.local(b, m, src) if src is not None else (0.0, 0.0, 1.0)
        b.hit(d, 0.35 + 1.5 * took / max(1.0, ship.max_shield))
        at = self.bubbles.surface(b, m, d)
        self.fx.spawn("shield_flare", at, size=max(3.0, min(b.radii) * 0.9))
        self.play("shield_hit", 0.35, random.uniform(0.9, 1.1), at=at)
        if ship.shield <= 0:
            self.fx.spawn("shield_break", ship.pos, size=max(b.radii) * 2.6)
            self.play("shield_down", 0.6, at=ship.pos)
        if ship not in self.struck:
            self.struck.append(ship)

    def draw_shields(self, r):
        """The ovals of ships struck lately (the rest are unseen)."""
        self.struck = [s for s in self.struck if s.alive and getattr(s, "bubble", None) is not None
                       and s.bubble.hits]
        for s in self.struck:
            self.bubbles.draw(r, s.bubble, procgen.yaw_matrix(*s.pos, s.yaw))

    def _lost(self, ship):
        self.state = "dead"
        self.result = f"{ship.name} is lost."

    @staticmethod
    def _spared(ship):
        ship.alive, ship.hull, ship.shield = True, ship.max_hull, ship.max_shield

    def destroyed(self, ship, by):
        if ship.team == "player" and ship is not self.craft:       # the parked carrier, or a drone
            if self.carrier is not None and ship is self.carrier.craft:
                self.carrier.cripple()
                return
            self.fx.spawn("explosion", ship.pos, size=ship.radius * 2.5)
            self.play("small_explosion", 0.7, at=ship.pos)
            return
        self.fx.spawn("explosion", ship.pos, size=ship.radius * 2.5)
        self.fx.spawn("debris", ship.pos, size=ship.radius * 2.0)
        self.play("explosion" if ship.radius > 12 else "small_explosion", 0.9, at=ship.pos)
        near = _dist(ship.pos, self.craft.pos)
        if near < 260.0:
            self.rumble("explosion", 1.0 - 0.8 * near / 260.0)
        if ship is self.craft:
            prizes.death(lambda: self._lost(ship), lambda: self._spared(ship), self.editor)
            return
        if self.target is ship:
            self.target = None
        if ship.team == "pirate" and by is self.craft:
            self.hail(ship.name, "pirate", "dying", rest=5.0)
            self.happened("kill", [ship.name, "pirate"])
            if ship.boss:
                self.happened("boss", ship.name)
        if self.trade is not None:
            self.trade.destroyed(ship, by)
            if ship.team != "pirate" or by is not self.craft:     # only your own kills of pirates pay
                if by is self.craft:
                    self.scripts.call("on_kill", self, ship)
                return
        gold = ship.worth
        self.player.gold += gold
        bits = [f"+{gold} credits"]
        if random.random() < (1.0 if ship.boss else 0.2):
            fam = self.blueprint()
            if fam:
                bits.append(f"the blueprint for {fam}")
        self.say(f"{ship.name} destroyed: " + ", ".join(bits))
        self.scripts.call("on_kill", self, ship)
        if ship.boss and self.st.get("goal") == "flagship":
            self.win(self.st.get("won_text") or f"{ship.name.capitalize()} is destroyed. The lanes are safe.")

    def blueprint(self):
        """Unlocks a part family the player hasn't got (a random one); its name, or None."""
        sy, h = _sy(), self.ships
        if h.parts is None:
            return None
        have = {sy.PARTS[p]["family"] for p in h.parts}
        left = [f for f in sy.FAMILIES if f not in have and sy.FAMILIES[f].get("era", "scifi") == "scifi"]
        if not left:
            return None
        fam = random.choice(left)
        h.unlock(fam)
        return sy.FAMILIES[fam]["name"].lower() + " parts"

    def win(self, text="You win!"):
        if self.state in ("won", "dead"):
            return
        self.state, self.result = "won", text
        self.happened("won")
        self.play("ui_confirm")
        self.scripts.call("on_won", self)
        if self.slot is not None:
            self.slot.clear()

    def nearest(self, things, within):
        c = self.craft
        best, bd = None, within
        for t in things:
            d = _dist(c.pos, t.pos) - getattr(t, "size", 0.0)
            if d < bd:
                best, bd = t, d
        return best

    def usable(self):
        """The station, planet or gate USE would dock at, land on or jump through, or None."""
        c = self.craft
        docks = [self.carrier.dock] if self.carrier is not None and self.carrier.parked_here() else []
        for t in docks + self.stations + self.worlds + self.gates:
            if _dist(c.pos, t.pos) < t.reach:
                return t
        return None

    def use(self):
        t = self.usable()
        if t is None:
            self.say("Nothing to dock with here: fly up to a station or a gate.", 2.5)
            return
        if t.kind == "gate":
            self.play("magic_explosion", 0.7)
            self.say(f"Jumping to {t.plan['to_name']}...")
            self.hail(self.craft.name, "computer", "jump", True, to=t.plan["to_name"])
            self.goto(t.plan["to"], came_from=self.index)
            return
        if t.kind == "carrier":
            self.docked = t
            self.craft.speed = 0.0
            self.play("ui_confirm", 0.6)
            self.scripts.call("on_dock", self, t)
            return
        if space_carrier.is_capital(self.ships.ship):
            self.say(f"The {self.craft.name} is too big to dock at {t.name}: fly a smaller ship from the bay.", 3.5)
            self.play("ui_error")
            return
        if self.trade is not None and not self.trade.can_dock(t):
            self.say(f"{t.name} won't let a wanted ship dock. Lose the police, or find a haven.", 3.0)
            self.hail(t.name, "control", "refuse", True, rest=4.0)
            self.play("ui_error")
            return
        if any(_dist(p.pos, self.craft.pos) < AGGRO * 0.6 for p in self.threats()):
            self.say("Pirates are too close to dock.", 2.5)
            self.hail(t.name, "control", "danger", True, rest=4.0)
            self.play("ui_error")
            return
        self.docked = t
        self.craft.speed = 0.0
        self.respawn = (self.index, t.name)
        self.ships.yard = t
        self.play("ui_confirm", 0.6)
        if self.trade is not None:
            self.trade.docked_at(t)
        self.hail(t.name, "control", "dock", True, name=t.name)
        self.scripts.call("on_dock", self, t)

    def undock(self):
        t = self.docked
        if t is not None and t.kind != "carrier":
            self.hail(t.name, "control", "undock", True, name=t.name)
        self.docked = None
        self.ships.close()

    # what a docked station does (its window's buttons; scripts may call these too)
    def repair_cost(self):
        c = self.craft
        return int((c.max_hull - c.hull) * 2)

    def repair(self):
        """Mends the hull, as far as the credits go."""
        c, p, cost = self.craft, self.player, self.repair_cost()
        if cost <= 0:
            return
        if p.gold >= cost:
            p.gold -= cost
            c.hull = c.max_hull
            self.play("coin")
        else:
            pay = p.gold // 2
            c.hull = min(c.max_hull, c.hull + pay / 2)
            p.gold -= pay
            self.say("You can only pay for some of it.")

    def ore_price(self):
        """Credits a tonne of ore fetches here (half as much again at a mining station)."""
        role = self.docked.role if self.docked is not None else "port"
        return int(self.st.get("ore_price", 40) * (1.5 if role == "mining" else 1.0))

    def sell_ore(self):
        c = self.craft
        ore = c.hold.get("ore", 0)
        if ore > 0:
            self.player.gold += ore * self.ore_price()
            c.cargo -= ore
            self.play("coin")

    def salvage(self):
        """Strips the docked derelict, once: credits and maybe a blueprint."""
        t = self.docked
        if t is None or t.name in self.salvaged:
            return
        self.salvaged.add(t.name)
        gold = random.randint(150, 400)
        self.player.gold += gold
        fam = self.blueprint()
        self.say(f"Salvage: +{gold} credits" + (f" and the blueprint for {fam}" if fam else ""))
        self.play("coin")

    def offers(self):
        """The part families the docked research station sells blueprints for (up to four)."""
        t, h, sy = self.docked, self.ships, _sy()
        if t is None or h.parts is None:
            return []
        have = {sy.PARTS[q]["family"] for q in h.parts}
        rng = random.Random(f"{t.name}-{self.index}")
        offer = [fam for fam in sy.FAMILIES if fam not in have and sy.FAMILIES[fam].get("era") == "scifi"]
        rng.shuffle(offer)
        return offer[:4]

    def research(self, fam):
        """Buys a part family's blueprint (6 times its cost); True if bought."""
        sy, p = _sy(), self.player
        cost = int(sy.FAMILIES[fam]["cost"] * 6)
        if p.gold < cost:
            self.say("You can't afford that.")
            self.play("ui_error")
            return False
        p.gold -= cost
        self.ships.unlock(fam)
        self.say(f"You can fit {sy.FAMILIES[fam]['name'].lower()} parts now.")
        self.play("coin")
        return True

    def buy_carrier(self, design):
        """Buys a carrier at the docked shipyard for its full price: it waits in orbit there (you keep your
        ship); False if they can't afford it or own one already."""
        p, price = self.player, int(_sy().price(design))
        if self.carrier is not None:
            self.say("You have a mobile base already.")
            return False
        if p.gold < price:
            self.say("You can't afford that ship.")
            self.play("ui_error")
            return False
        p.gold -= price
        self.carrier = space_carrier.Carrier(self, copy.deepcopy(design), self.index, (0, 0, 0))
        if self.docked is not None:
            self.carrier.deliver(self.docked)
        self.say(f"The {self.carrier.name} is yours: she waits in orbit. Fly up to her and USE to dock.", 5.0)
        self.play("coin")
        self.scripts.call("on_carrier", self, self.carrier)
        return True

    def allies(self):
        """Your ships besides the one you fly: the parked carrier (unless crippled) and its drones out."""
        k = self.carrier
        if k is None:
            return []
        out = [k.craft] if k.parked_here() and not k.crippled else []
        return out + [d for d in k.active if d.alive]

    def walk_aboard(self):
        """Walks aboard the carrier (a third-person level of its inside) until the player comes back."""
        if self.carrier is None:
            return
        self.walk = space_carrier.Walk(self, self.carrier)
        for o in self.owners:
            self.pad.remove(o)
        self.owners = []

    def respawn_now(self):
        """After the ship is lost: back at the last station docked at (or the start), mended."""
        c = self.craft
        c.alive, c.hull, c.shield = True, c.max_hull, c.max_shield
        c.hold.clear()
        if self.trade is not None:
            self.trade.lost()
        self.goto(self.respawn[0] if self.respawn else int(self.st.get("start", 0)))

    # ------------------------------------------------------------------ each frame
    def controls(self):
        k = self.keys
        mx, my = self.stick.value
        mx += k.any("d", "right") - k.any("a", "left")
        my += k.any("s", "down") - k.any("w", "up")
        return max(-1.0, min(1.0, mx)), max(-1.0, min(1.0, my))

    def step(self, dt):
        c, k = self.craft, self.keys
        self.time += dt
        self.msg_t -= dt
        if self.ships.ship is not self._ship_ref:            # refitted or bought: fly the new one
            self._new_craft()
            c = self.craft
        if k.tap("m"):
            self.map_open = not self.map_open
        busy = self.docked is not None or self.map_open or self.bay_open
        mx, my = self.controls()
        if not busy:
            self._throttle = max(0.0, min(1.0, self._throttle - my * dt * 0.9))
            if abs(my) > 0.85 and my > 0:
                self._throttle = max(0.0, self._throttle - dt)
        near = [p for p in self.threats() if _dist(p.pos, c.pos) < AGGRO]
        want_cruise = (self.cruise_btn.held or k.any("shift_l", "shift_r")) and not busy
        self.cruise = want_cruise and not near
        if want_cruise and near and k.tap("shift_l", "shift_r"):
            self.say("Pirates nearby: no cruising.", 2.0)
        if busy:
            c.steer(0.0, 0.0, dt)
        else:
            c.steer(mx, self._throttle if not self.cruise else 1.0, dt, self.cruise)
        self._keep_clear(c)
        c.recharge(dt)
        self._ship_calls(c)
        self.comms.update(dt)
        if k.tap("tab"):
            ships = self.pirates() + ([n for n in self.trade.npcs if n.alive] if self.trade is not None else [])
            alive = sorted([p for p in ships if _dist(p.pos, c.pos) < CALM], key=lambda p: _dist(p.pos, c.pos))
            if alive:
                i = alive.index(self.target) + 1 if self.target in alive else 0
                self.target = alive[i % len(alive)]
        if self.target is None or not self.target.alive or _dist(self.target.pos, c.pos) > CALM:
            self.target = min(near, key=lambda p: _dist(p.pos, c.pos)) if near else None
        firing = (self.fire_btn.held or k.any("space") or (k.down(1) and not self.ui.wants_mouse)) and not busy
        c.fire(dt, self.target if self.target is not None else self._rock_ahead(), firing)
        if (self.use_btn.pressed or k.tap("f") or (k.tap(3) and not self.ui.wants_mouse)) and self.docked is None:
            self.use()
        kc = self.carrier
        if kc is not None and not busy:
            if k.tap("g"):
                kc.launch_drone()
            if k.tap("h"):
                kc.recall()
            if self.drone_btn.pressed:
                if kc.can_launch():
                    kc.launch_drone()
                else:
                    kc.recall()
        if kc is not None and kc.flown and k.tap("b"):
            self.bay_open = not self.bay_open
        for p in self.pirates():
            self._pirate(p, dt)
        if self.trade is not None:
            self.trade.step(dt)
        if self.carrier is not None:
            self.carrier.step(dt)
        self._bolts(dt)
        for r in self.rocks:
            r["spin"] += dt * 6.0
        self.fx.step(dt)
        if self.st.get("goal") == "credits" and self.player.gold >= int(self.st.get("goal_credits", 0) or 0):
            self.win(self.st.get("won_text") or f"You have {self.player.gold} credits. You're rich.")
        self.cups.watch(gold=self.player.gold, flags=self.flags)
        self.scripts.call("on_update", self, dt)

    def _ship_calls(self, c):
        """The ship's computer: shields gone, the hull low."""
        sh = c.shield / max(1.0, c.max_shield) if c.max_shield else 1.0
        hull = c.hull / max(1.0, c.max_hull)
        if c.max_shield and sh <= 0.0 < self._was[0]:
            self.hail(c.name, "computer", "shields", rest=15.0)
        if hull < 0.3 <= self._was[1]:
            self.hail(c.name, "computer", "hull", True, rest=20.0)
        self._was = (sh, hull)

    def _rock_ahead(self):
        """A rock in front, in range, for fixed guns to aim at when no pirate is targeted (mining)."""
        c = self.craft
        fwd = c.forward()
        for r in self.rocks:
            v = r["pos"] - c.pos
            d = float(np.linalg.norm(v))
            if d < 380 and float(np.dot(v / max(d, 1e-3), fwd)) > 0.96:
                return _Aim(r["pos"])
        return None

    def _keep_clear(self, ship):
        """Out of the star, planets, stations and rocks."""
        for static, m in self.bodies:
            centre = m[:3, 3]
            rad = float(np.max(np.asarray(static.bounds[1]) - np.asarray(static.bounds[0]))) * 0.5 * float(m[0, 0])
            v = ship.pos - centre
            d = float(np.linalg.norm(v))
            if d < rad + ship.radius:
                ship.pos = centre + v / max(d, 1e-3) * (rad + ship.radius)
                ship.speed *= 0.5
        for t in self.stations:
            v = ship.pos - t.pos
            d = float(np.linalg.norm(v))
            if d < t.size * 0.8 + ship.radius:
                ship.pos = t.pos + v / max(d, 1e-3) * (t.size * 0.8 + ship.radius)
        for r in self.rocks:
            v = ship.pos - r["pos"]
            d = float(np.linalg.norm(v))
            if d < r["size"] + ship.radius:
                ship.pos = r["pos"] + v / max(d, 1e-3) * (r["size"] + ship.radius)
                if ship.speed > ship.max_speed * 0.5:
                    ship.hurt(ship.speed * 0.05)
                ship.speed *= 0.4

    def _pirate(self, p, dt):
        if self.trade is not None:
            c = self.trade.pirate_target(p, CALM if p.angry else AGGRO)
        else:
            near = ([self.craft] if self.docked is None else []) + \
                [a for a in self.allies() if _dist(a.pos, p.pos) < (CALM if p.angry else AGGRO)]
            c = min(near, key=lambda a: _dist(a.pos, p.pos)) if near else None
        d = _dist(p.pos, c.pos) if c is not None else 1e9
        if c is not None and not p.angry and d < AGGRO:
            p.angry = True
            if c is self.craft:
                self.hail(p.name, "pirate", "taunt", rest=20.0)
        if p.angry and (c is None or d > CALM or self.state != "play"):
            p.angry = False
        if p.angry:
            reach = max([float(w.get("range", 900)) * RANGE for w in p.weapons] or [300.0])
            aim = _bearing(p.pos, c.pos)
            err = _wrap(aim - p.yaw)
            if d < reach * 0.35:            # too close: peel off
                err = _wrap(aim + 140.0 - p.yaw)
            p.steer(-max(-1.0, min(1.0, err / 25.0)), 1.0 if d > reach * 0.6 else 0.55, dt)
            p.fire(dt, c, abs(_wrap(aim - p.yaw)) < 12.0 and d < reach or
                   any(w.get("kind") == "turret" for w in p.weapons) and d < reach)
        else:                               # patrol round home
            aim = _bearing(p.pos, p.home) + 70.0
            err = _wrap(aim - p.yaw) if _dist(p.pos, p.home) > 200 else 20.0
            p.steer(-max(-1.0, min(1.0, err / 30.0)), 0.35, dt)
        self._keep_clear(p)
        p.recharge(dt)

    def _bolts(self, dt):
        keep = []
        for b in self.bolts:
            b["pos"] = b["pos"] + b["vel"] * dt
            b["life"] -= dt
            if b["life"] <= 0:
                continue
            hit = False
            if self.trade is None:
                ships = [self.craft] + self.allies() if b["team"] == "pirate" else self.pirates()
            else:
                ships = [s for s in [self.craft] + self.allies() + self.pirates() + self.trade.npcs
                         if self.trade.hostile(b["by"], s)]
            for s in ships:
                if s.alive and _dist(s.pos, b["pos"]) < s.radius:
                    if b["by"] is self.craft and s.team == "pirate":
                        s.provoked = True
                    if self.trade is not None:
                        self.trade.shot(s, b["by"])
                    s.hurt(b["damage"], b["by"])
                    self.fx.spawn("sparks", b["pos"], size=4.0)
                    hit = True
                    break
            if not hit and b["team"] == "player":
                for r in self.rocks:
                    if _dist(r["pos"], b["pos"]) < r["size"]:
                        hit = True
                        r["hp"] -= b["damage"]
                        self.fx.spawn("dust", b["pos"], size=5.0)
                        if r["hp"] <= 0:
                            self._broke(r)
                        break
            if not hit:
                keep.append(b)
        self.bolts = keep

    def _broke(self, r):
        c = self.craft
        self.rocks = [x for x in self.rocks if x is not r]   # (== on numpy positions would raise)
        self.fx.spawn("debris", r["pos"], size=r["size"] * 2)
        self.play("small_explosion", 0.6, at=r["pos"])
        ore = int(r["ore"] * (1.0 + c.mining / 4.0))
        room = c.capacity - c.cargo
        took = max(0, min(ore, room))
        c.cargo += took
        if took:
            self.play("pickup", 0.6)
            self.happened("item", "ore", took)
            self.say(f"+{took} t of ore ({c.cargo}/{c.capacity} t)", 2.5)
        elif c.capacity == 0:
            self.say("Your ship has no cargo hold to carry ore.", 2.5)
        else:
            self.say("The hold is full: sell the ore at a station.", 2.5)

    # ------------------------------------------------------------------ drawing
    def place_camera(self, f):
        c, cam = self.craft, self.cam
        if self.keys.wheel and not imgui.get_io().want_capture_mouse:
            self.dist = max(0.5, min(4.0, self.dist * (0.88 ** self.keys.wheel)))
        back = (c.radius * 3.2 + 22.0) * self.dist
        fwd = c.forward()
        cam.fov, cam.near, cam.far = 60, max(0.5, c.radius * 0.1), 30000
        cam.target = c.pos + fwd * c.radius * 2.0
        cam.position = c.pos - fwd * back + _np((0, back * 0.32, 0))

    def lights(self):
        L = procgen.renderer().lights
        c = self.craft
        to_star = -c.pos / max(1.0, float(np.linalg.norm(c.pos)))
        col = [v / 255.0 for v in self.system["star"]["colour"]]
        L.sun_dir = tuple(float(-v) for v in to_star)
        L.sun = tuple(1.4 * v for v in col)
        L.ambient = (0.34, 0.34, 0.4)
        L.fog, L.fog_near, L.fog_far = (0, 0, 0), 1e6, 2e6
        L.points = [(b["pos"], b["colour"], 30.0) for b in self.bolts[:4]]
        return L

    def draw_world(self, f):
        r = procgen.renderer()
        self.place_camera(f)
        self.lights()
        scene.clear((0.0, 0.0, 0.01, 1))
        r.begin(self.cam, f)
        if self.sky is not None:
            self.sky.draw(r)
        for static, m in self.bodies:
            static.draw(r, m)
        for t in self.stations + self.gates:
            t.draw(r)
        eye = self.cam.position
        for rk in self.rocks:
            if _dist(rk["pos"], eye) < 4000:
                rk["static"].draw(r, procgen.yaw_matrix(*rk["pos"], rk["spin"], rk["scale"]))
        for p in self.pirates():
            if _dist(p.pos, eye) < 6000:
                p.draw(r)
        if self.craft.alive:
            self.craft.draw(r)
        if self._ball is None:
            self._ball = scene.Mesh.sphere(1.0, 8, 5)
        if self.trade is not None:
            self.trade.draw(r, eye, self._ball)
        if self.carrier is not None:
            self.carrier.draw(r, eye)
        for b in self.bolts:
            v = b["vel"] / BOLT_SPEED
            for k in range(3):        # a short streak
                q = b["pos"] - v * k * 2.2
                r.draw(self._ball, scene.translate(*q) @ scene.scale(b["size"] * (1 - k * 0.25)), None,
                       b["colour"], glow=1.5)
        if self.target is not None and self.target.alive:     # a ring over the target
            q = self.target.pos + _np((0, self.target.radius * 1.4, 0))
            r.draw(self._ball, scene.translate(*q) @ scene.scale(2.5), None, (1.0, 0.3, 0.3), glow=1.5)
        self.draw_shields(r)
        self.fx.draw(r)
        r.end()

    def hud(self, f):
        c, p = self.craft, self.player
        s = self.pad.scale
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("##spacehud", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        imgui.text(f"{self.system['name']}   Credits {p.gold}   Pirates {len(self.pirates())}")
        imgui.text(f"{c.name} ({c.design['class']})   {c.speed:.0f} m/s" + ("  CRUISE" if self.cruise else ""))
        for label, v, top, col in (("Shield", c.shield, c.max_shield, (0.35, 0.65, 1.0, 1)),
                                   ("Hull", c.hull, c.max_hull, (0.85, 0.25, 0.2, 1))):
            imgui.push_style_color(imgui.Col_.plot_histogram, col)
            imgui.progress_bar(v / max(1.0, top), (220 * s, 0), f"{label} {int(v)} / {int(top)}")
            imgui.pop_style_color()
        imgui.progress_bar(getattr(self, "_throttle", 0.0), (220 * s, 0), "Throttle")
        if self.trade is not None:
            self.trade.hud()
        elif c.capacity:
            imgui.text(f"Ore {c.cargo} / {c.capacity} t")
        if self.carrier is not None:
            self.carrier.hud()
        t = self.target
        if t is not None and t.alive:
            imgui.text_colored((1, 0.5, 0.45, 1), f"Target: {t.name}  {int(_dist(t.pos, c.pos))} m  "
                                                  f"hull {int(t.hull)} shield {int(t.shield)}")
        if self.st.get("goal") == "flagship":
            k = sp.flagship_system(self.st)
            where = f" in {self._galaxy().systems[k]['name']}" if k in self.visited else ""
            imgui.text_disabled(f"Destroy the pirate flagship{where}")
        elif self.st.get("goal") == "credits":
            imgui.text_disabled(f"Goal: {int(self.st.get('goal_credits', 0))} credits")
        if self.msg_t > 0:
            imgui.text_wrapped(self.msg)
        self.comms.draw(f, (f.width / 2, 12), min(f.width * 0.45, 480 * s))  # who's on the comms, and what
        u = self.usable()
        if u is not None and self.docked is None:
            verb = dict(station="dock at", planet="land on", carrier="dock with").get(u.kind, "jump to")
            imgui.text(f"USE ({self.keys.prompt('@use', 'F, right click' if self.keys.mouse else 'F')}): {verb} "
                       f"{u.name if u.kind != 'gate' else u.plan['to_name']}")
        if imgui.button("Map (M)"):
            self.map_open = not self.map_open
        imgui.same_line()
        if imgui.button(f"Comms: {self.comms_mode}"):
            names = list(COMMS_MODES)
            self.comms_mode = names[(names.index(self.comms_mode) + 1) % len(names)]
            self.comms.mode = COMMS_MODES[self.comms_mode]
        imgui.same_line()
        if imgui.button(f"Controls: {controls.LABELS[self.keys.mode]}"):    # touch, or keyboard and mouse
            self.keys.set_mode("touch" if self.keys.mouse else "mouse")
        if self.editor:
            imgui.same_line()
            if imgui.button("Stop (Esc)"):
                self.running = False
        imgui.end()
        self.radar(f)
        dl = self._draw_list()
        windowed = self.docked is not None or self.bay_open or self.map_open
        for o in self.owners:                   # a window takes the taps: the controls step aside
            o.enabled = not windowed
        buttons = [] if windowed or not self.keys.touch else [(self.fire_btn, "FIRE"), (self.use_btn, "USE"),
                                                               (self.cruise_btn, "CRUISE")]
        if self.carrier is not None and self.carrier.drone_cap and buttons:
            buttons.append((self.drone_btn, "DRONES"))
        for btn, label in buttons:
            x0, y0, x1, y1 = btn.rect()
            dl.add_circle_filled(((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) * 0.35,
                                 imgui.color_u32(1, 1, 1, 0.25 if btn.held else 0.12))
            dl.add_text(((x0 + x1) / 2 - 4 * len(label), (y0 + y1) / 2 - 7), imgui.color_u32(1, 1, 1, 0.8), label)
        if self.map_open:
            self.galaxy_window(f)
        if self.docked is not None and self.docked.kind == "carrier":
            self.carrier.window(f)
        elif self.docked is not None:
            self.station_window(f)
        elif self.bay_open and self.carrier is not None and self.carrier.flown:
            self.carrier.window(f)
        self._errors(f)

    def radar(self, f):
        c = self.craft
        s = self.pad.scale
        R = 70 * s
        cx, cy = f.width - R - 12 * s, R + 12 * s
        dl = self._draw_list()
        dl.add_circle_filled((cx, cy), R, imgui.color_u32(0.02, 0.05, 0.08, 0.6))
        dl.add_circle((cx, cy), R, imgui.color_u32(0.4, 0.7, 0.9, 0.6), 0, 1.5)
        span = 3000.0
        h = math.radians(c.yaw)

        def dot(pos, col, size=3.0):
            v = _np(pos) - c.pos
            x, z = float(v[0]), float(v[2])
            rx, rz = -(x * math.cos(h) - z * math.sin(h)), x * math.sin(h) + z * math.cos(h)
            d = math.hypot(rx, rz)
            if d > span:
                rx, rz = rx / d * span, rz / d * span
            dl.add_circle_filled((cx + rx / span * R, cy - rz / span * R), size * s, imgui.color_u32(*col))
        dot((0, 0, 0), (1.0, 0.9, 0.4, 0.9), 4)
        for b in self.system["bodies"]:
            dot(b["pos"], (0.5, 0.55, 0.6, 0.5), 2)
        for r in self.rocks:
            dot(r["pos"], (0.6, 0.55, 0.5, 0.6), 1.5)
        for t in self.stations:
            dot(t.pos, (0.3, 0.9, 1.0, 1.0), 3.5)
        for t in self.worlds:
            dot(t.pos, (0.3, 0.9, 1.0, 1.0), 4.5)
        for g in self.gates:
            dot(g.pos, (0.4, 1.0, 0.5, 1.0), 3.5)
        if self.trade is not None:
            for pos, col, size in self.trade.radar_dots():
                dot(pos, col, size)
        if self.carrier is not None:
            for pos, col, size in self.carrier.radar_dots():
                dot(pos, col, size)
        for p in self.pirates():
            dot(p.pos, (1.0, 0.3, 0.25, 1.0), 3 if not p.boss else 5)
        dl.add_triangle_filled((cx, cy - 6 * s), (cx - 4 * s, cy + 4 * s), (cx + 4 * s, cy + 4 * s),
                               imgui.color_u32(1, 1, 1, 1))

    def _galaxy(self):
        return sp.galaxy(self.st)

    def galaxy_window(self, f):
        g = self._galaxy()
        s = self.pad.scale
        size = min(f.width, f.height) * 0.7
        self._centred(f, "Galaxy##map", size + 20 * s)
        x0, y0 = imgui.get_cursor_screen_pos()
        dl = imgui.get_window_draw_list()
        pts = np.array([[s_["pos"][0], s_["pos"][2]] for s_ in g.systems], dtype=float)
        lo, hi = pts.min(0), pts.max(0)
        span = max(1e-3, float(np.max(hi - lo)))

        def at(k):
            q = (pts[k] - lo) / span
            return x0 + 14 * s + q[0] * (size - 28 * s), y0 + 14 * s + q[1] * (size - 28 * s)
        dl.add_rect_filled((x0, y0), (x0 + size, y0 + size), imgui.color_u32(0.02, 0.02, 0.05, 1))
        for a, b in g.lanes:
            dl.add_line(at(a), at(b), imgui.color_u32(0.4, 0.5, 0.7, 0.6), 1.5)
        boss = sp.flagship_system(self.st) if self.st.get("goal") == "flagship" else None
        for k, sysd in enumerate(g.systems):
            x, y = at(k)
            col = (0.3, 1.0, 0.5, 1) if k == self.index else (0.85, 0.85, 0.9, 1) if k in self.visited \
                else (0.5, 0.5, 0.6, 1)
            dl.add_circle_filled((x, y), 5 * s if k == self.index else 3.5 * s, imgui.color_u32(*col))
            if k == boss and k in self.visited:
                dl.add_circle((x, y), 9 * s, imgui.color_u32(1, 0.3, 0.3, 1), 0, 2)
            dl.add_text((x + 7 * s, y - 7 * s), imgui.color_u32(*col), sysd["name"])
        imgui.dummy((size, size))
        imgui.text_disabled("Gates follow the lanes. Green: you are here.")
        rumble.option()
        self.cups.menu()
        if imgui.button("Close (M)", (-1, 0)):
            self.map_open = False
        imgui.end()

    def station_window(self, f):
        t, c, p, h = self.docked, self.craft, self.player, self.ships
        sy = _sy()
        info = self.trade.place_of(t) if self.trade is not None else None
        self._centred(f, f"{t.name}##station", 600 if info else 460)
        label = sp.ROLE_NAMES.get(t.role, t.role or "")
        if info:
            from procibattle import trade as T
            label = T.ECONOMIES[info["economy"]][2] + (f"; {label}" if label else "")
        imgui.text_disabled(label)
        imgui.text(f"Credits {p.gold}")
        if t.role == "derelict":
            if t.name in self.salvaged:
                imgui.text_disabled("Stripped bare.")
            elif imgui.button("Salvage", (-1, 0)):
                self.salvage()
        else:
            cost = self.repair_cost()
            imgui.begin_disabled(cost <= 0)
            if imgui.button(f"Repair the hull ({cost} credits)" if cost > 0 else "The hull is sound", (-1, 0)):
                self.repair()
            imgui.end_disabled()
            price, ore = self.ore_price(), c.hold.get("ore", 0)
            if info is None:                    # (with a market, ore is sold there)
                imgui.begin_disabled(ore <= 0)
                if imgui.button(f"Sell {ore} t of ore ({ore * price} credits)" if ore else
                                f"No ore to sell ({price} a tonne here)", (-1, 0)):
                    self.sell_ore()
                imgui.end_disabled()
        if t.role == "shipyard" or info and t.kind == "planet" and info["economy"] == "industrial":
            imgui.separator_text("Shipyard")
            if imgui.button("Refit your ship", (-1, 0)):
                h.refit()
            mine = h.ship.get("name") if h.ship else None
            for k, d in enumerate([d for d in ships_mod.sold(h.st, t.props) if d.get("name") != mine]):
                if space_carrier.is_carrier(d):          # a mobile base: bought outright, waits in orbit
                    if self.carrier is None:
                        price = int(sy.price(d))
                        if imgui.button(f"{d.get('name')} ({d['class']}, a mobile base)  {price} credits, "
                                        f"delivered to orbit##buy{k}", (-1, 0)):
                            self.buy_carrier(d)
                    continue
                pay = h.price_of(d)
                if imgui.button(f"{d.get('name')} ({d['class']})  " +
                                (f"{pay} credits" if pay >= 0 else f"you get {-pay}") + f"##buy{k}", (-1, 0)):
                    h.buy(d)
                if imgui.is_item_hovered():
                    s_ = sy.stats(d)
                    imgui.set_tooltip(f"hull {s_['hull']:.0f}  shield {s_['shield']:.0f}  speed {s_['speed']:.0f}  "
                                      f"damage/s {s_['dps']:.0f}  cargo {s_['cargo']:.0f}")
        if t.role == "research" and h.parts is not None:
            imgui.separator_text("Blueprints")
            for fam in self.offers():
                cost = int(sy.FAMILIES[fam]["cost"] * 6)
                if imgui.button(f"{sy.FAMILIES[fam]['name']} parts  ({cost} credits)##bp{fam}", (-1, 0)):
                    self.research(fam)
        if info:
            self.trade.window(t)
        if imgui.button("Undock (Esc)", (-1, 0)):
            self.undock()
        imgui.end()

    def _errors(self, f):
        if not self.scripts.errors:
            return
        imgui.set_next_window_pos((10, f.height - 10), imgui.Cond_.always, (0.0, 1.0))
        imgui.begin("Script errors##space", None, imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        for e in self.scripts.errors[-3:]:
            imgui.text_colored((1, 0.5, 0.4, 1), str(e)[:300])
        imgui.end()

    def screens(self, f):
        if self.state in ("dead", "won"):
            self._centred(f, "You win!##end" if self.state == "won" else "Ship lost##end")
            imgui.text_wrapped(self.result)
            if self.state == "dead" and imgui.button("Try again", (-1, 48)):
                self.respawn_now()
            if imgui.button("Back to the editor" if self.editor else "Play again", (-1, 40)):
                if self.editor:
                    self.running = False
                else:
                    self.finish()
                    self.__init__(self.project, self.view, self.ui)
            imgui.end()

    def title_screen(self, f):
        """Continue or a new game: only while there's a saved one."""
        scene.clear((0.0, 0.0, 0.02, 1))
        self.ui.new_frame(f)
        self._centred(f, self.project.title)
        if self.project.data.get("about"):
            imgui.text_wrapped(self.project.data["about"])
        rumble.option()
        self.cups.menu()
        pick = saves.menu(self.slot)
        imgui.end()
        self.ui.render()
        self.keys.end_frame()
        if pick == "new" or pick == "continue" and not self.load():
            self.goto(self.index)
        return self.running

    def frame(self, f):
        """Steps and draws one frame; False once the game should stop."""
        if not self.running:
            return False
        if self.walk is not None:                       # walking aboard the carrier
            if not self.walk.frame(f):
                self.walk = None
                self._buttons()
                self.keys.end_frame()
            return self.running
        self.keys.pads.bind(PAD)
        flying = (self.state == "play" and self.docked is None and not self.bay_open and not self.map_open
                  and self.ships.designer is None)
        self.keys.update(playing=flying and not (self.pause is not None and self.pause.on))
        halted = self.pause is not None and flying and self.pause.step()
        if self.ships.designer is not None:            # a refit: the designer has the view
            return self.ships.frame(f)
        if self.state == "title":
            return self.title_screen(f)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, self.ui, (0.0, 0.0, 0.02, 1), self.loading_name)
                self.keys.end_frame()
                return True
            self._enter(self.loader.result)
        dt = min(f.dt, 0.05)
        if halted:
            pass
        elif self.state == "play":
            self.step(dt)
            if self.slot is not None and self.auto.due(dt):
                self.save()
        else:
            self.fx.step(dt)
        if self.state == "loading":                     # a jump started this frame
            self.keys.end_frame()
            return True
        self.draw_world(f)
        self.ui.new_frame(f)
        self.hud(f)
        self.screens(f)
        left = self.pause is not None and flying and self.state == "play" and self.pause.window(f) == "leave"
        self.ui.render()
        if left:
            self.save()
            self.keys.end_frame()
            self.finish()
            self.__init__(self.project, self.view, self.ui)
            return True
        if self.keys.tap("escape"):
            if self.docked is not None:
                self.undock()
            elif self.bay_open:
                self.bay_open = False
            elif self.map_open:
                self.map_open = False
            elif self.editor:
                self.running = False
        self.keys.end_frame()
        if not self.running:
            self.finish()
        return self.running

    def finish(self):
        """Lets go of the touch controls (the editor calls this when play stops)."""
        if self.walk is not None:
            self.walk.game.finish()
            self.walk = None
        for o in self.owners:
            self.pad.remove(o)
        self.owners = []
        self.comms.stop()
        if self.pause is not None:
            self.pause.release()
        self.keys.pads.bind(None)
        self.keys.update(playing=False)
        self.running = False


def play(project, title=None):
    """Plays a space project in a window of its own."""
    from andopy_gui import gl
    view = gl.window(title or project.title)
    ui = imgui.Renderer(view)
    game = Flight(project, view, ui)
    try:
        gl.run(view, game.frame)
    finally:
        game.save()                            # the window closed in mid-play
