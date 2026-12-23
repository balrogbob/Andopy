"""Aircraft and boats: what each kind is like, and how it moves (standard library only).

AIRCRAFT and BOATS describe every kind that the aircraft and boats kits build: size, mass, speeds, how
quickly it turns, how many it carries, what drives it, its engine sound. Flight flies any aircraft and
Boat sails any boat. They are arcade models, simple and stable, but with the right feel. A plane needs
speed to fly: it stalls and drops its nose when slow, and it turns by banking. A helicopter hovers on its
collective and moves by tilting. A balloon rises on its burner and drifts with the wind. A boat rides the
waves of a Sea (heaving, pitching and rolling), sails need the wind on the right side, a hydrofoil
lifts clear at speed, a hovercraft crosses onto land and a submarine dives.

    from procibattle import craft
    plane = craft.Flight("floatplane", pos=(0, 0, 0))
    for _ in range(600):
        plane.step(1 / 30, throttle=1.0, pitch=0.3 if plane.speed > 30 else 0.0)
    plane.pos, plane.speed, plane.altitude, plane.state     # ... "flying"

    sea = craft.Sea(seed=2, state=3, wind=(240, 9))          # moderate sea, wind from 240 at 9 m/s
    boat = craft.Boat("catamaran", sea, pos=(0, 0))
    boat.step(1 / 30, rudder=0.2)                            # sails trim themselves
    boat.y, boat.pitch, boat.roll, boat.speed

Headings are bearings in degrees: 0 along +z, 90 along +x (as in procibattle.hud). Pitch is nose up,
roll is right wing (or side) down. Units are metres, seconds, kilograms and newtons.
"""

import math
import random

G = 9.81
RHO = 1.225  # air density at sea level

# kind: cls, era, length m, span (or rotor) m, mass kg, top speed m/s, stall m/s (0: hovers), climb m/s,
# roll deg/s, pitch deg/s, turn deg/s (rudder or pedals), takeoff run m, seats, cargo kg, range km,
# lands on: ground/water/both/any, engine sound, about
_AIR = {
    "highwing": ("plane", "modern", 7.0, 10.7, 750, 55, 21, 4.0, 70, 35, 12, 200, 2, 80, 800, "ground",
                 "engine_prop", "a small high-wing plane with one propeller: forgiving, slow, lands anywhere"),
    "lowwing": ("plane", "modern", 7.6, 9.8, 1000, 70, 25, 5.5, 90, 40, 14, 300, 4, 120, 1100, "ground",
                "engine_prop", "a four-seat low-wing tourer, a little quicker"),
    "biplane": ("plane", "early", 7.3, 9.1, 820, 50, 19, 4.5, 110, 50, 20, 150, 2, 40, 500, "ground",
                "engine_prop", "two wings, wires between them, an open cockpit: nimble and slow"),
    "floatplane": ("plane", "modern", 10.0, 14.6, 2400, 62, 25, 4.0, 55, 30, 10, 350, 7, 600, 900, "water",
                   "engine_prop", "a bush plane on floats: takes off and lands on water"),
    "flying_boat": ("plane", "early", 18.0, 28.0, 11000, 75, 30, 3.0, 35, 20, 6, 700, 20, 3000, 2500, "water",
                    "engine_prop", "a boat-hulled airliner with twin engines high on the wing"),
    "glider": ("plane", "modern", 8.0, 16.0, 420, 60, 18, 0.0, 70, 35, 14, 120, 1, 0, 0, "ground",
               "", "no engine: it is towed or winched up and rides rising air down"),
    "fighter": ("plane", "modern", 15.0, 9.5, 12000, 400, 65, 150.0, 270, 90, 25, 450, 1, 2000, 3000, "ground",
                "engine_jet", "a single-seat jet: fast, agile, thirsty"),
    "airliner": ("plane", "modern", 38.0, 35.0, 65000, 240, 65, 12.0, 30, 15, 5, 2000, 180, 18000, 5500,
                 "ground", "engine_jet", "a twin-jet airliner"),
    "cargo": ("plane", "modern", 30.0, 40.0, 70000, 165, 50, 9.0, 25, 12, 4, 1100, 4, 20000, 4000, "ground",
              "engine_prop", "a four-engined high-wing freighter with a ramp at the back"),
    "light_heli": ("heli", "modern", 9.0, 8.4, 1100, 60, 0, 7.0, 90, 50, 90, 0, 4, 300, 550, "ground",
                   "engine_heli", "a small helicopter with skids"),
    "utility_heli": ("heli", "modern", 17.0, 16.4, 7000, 80, 0, 8.0, 60, 35, 60, 0, 14, 4000, 600, "ground",
                     "engine_heli", "a utility helicopter with wheels and big sliding doors"),
    "tandem_heli": ("heli", "modern", 30.0, 18.3, 15000, 80, 0, 7.5, 35, 25, 40, 0, 40, 10000, 700, "ground",
                    "engine_heli", "a twin-rotor heavy lifter, one rotor at each end"),
    "gyrocopter": ("gyro", "modern", 5.0, 8.4, 450, 45, 9, 3.0, 70, 40, 25, 40, 2, 20, 400, "ground",
                   "engine_prop", "an open autogyro: a pusher propeller and a free-spinning rotor"),
    "vtol": ("vtol", "scifi", 16.0, 12.0, 9000, 220, 55, 20.0, 120, 60, 60, 0, 8, 3000, 1500, "any",
             "engine_jet", "a tilt-thrust transport: hovers like a helicopter, flies like a plane"),
    "airship": ("lighter", "early", 120.0, 25.0, 30000, 30, 0, 2.0, 0, 8, 6, 0, 40, 8000, 4000, "ground",
                "engine_prop", "a rigid airship with a gondola under it and engines on outriggers"),
    "balloon": ("lighter", "early", 18.0, 16.0, 600, 0, 0, 3.0, 0, 0, 0, 0, 4, 100, 50, "ground",
                "", "a hot-air balloon: up and down on the burner, the wind does the rest"),
}

# kind: era, length m, beam m, draft m, mass kg, top speed m/s, turn deg/s, drive (paddle, oars, sail, motor,
# jet, hover, foil, sub), worst sea state it takes (0 calm .. 6 storm), seats, cargo kg, engine sound, about
_SEA = {
    "raft": ("tribal", 4.0, 2.6, 0.25, 300, 1.2, 12, "paddle", 2, 4, 200, "", "logs lashed together"),
    "dugout": ("tribal", 6.0, 0.8, 0.25, 250, 2.4, 20, "paddle", 2, 3, 150, "", "a hollowed-out tree trunk"),
    "outrigger": ("tribal", 7.5, 3.2, 0.3, 350, 5.0, 16, "sail", 4, 4, 250, "",
                  "a canoe with a float on an outrigger and a crab-claw sail"),
    "longship": ("fantasy", 22.0, 5.0, 0.9, 9000, 6.0, 7, "sail", 4, 40, 4000, "",
                 "a long open warship with a square sail, shields along the side and oars"),
    "junk": ("fantasy", 25.0, 6.5, 2.0, 60000, 4.5, 5, "sail", 5, 25, 30000, "",
             "a high-sterned trader with battened sails on three masts"),
    "dhow": ("fantasy", 15.0, 4.0, 1.4, 15000, 4.5, 7, "sail", 4, 12, 8000, "", "a trader with one big lateen sail"),
    "kayak": ("modern", 4.5, 0.6, 0.15, 25, 2.5, 30, "paddle", 3, 1, 20, "", "a sit-in sea kayak"),
    "canoe": ("modern", 5.0, 0.9, 0.2, 35, 2.2, 22, "paddle", 2, 2, 150, "", "an open canoe for two"),
    "dinghy": ("modern", 4.2, 1.6, 0.6, 120, 5.0, 30, "sail", 3, 2, 50, "", "a small racing dinghy, one sail"),
    "catamaran": ("modern", 12.0, 6.5, 1.0, 8000, 9.0, 14, "sail", 5, 10, 1500, "",
                  "a twin-hulled cruising yacht"),
    "rib": ("modern", 6.5, 2.5, 0.4, 900, 18.0, 35, "motor", 4, 8, 300, "engine_outboard",
            "a rigid inflatable with a big outboard"),
    "fishing": ("modern", 11.0, 4.0, 1.4, 12000, 5.5, 12, "motor", 5, 4, 5000, "engine_boat",
                "a small fishing boat with a wheelhouse, a gantry and nets"),
    "tug": ("modern", 26.0, 10.0, 4.0, 400000, 7.0, 14, "motor", 6, 6, 0, "engine_boat",
            "a harbour tug: short, broad, very strong"),
    "ferry": ("modern", 60.0, 15.0, 3.0, 1500000, 8.0, 5, "motor", 5, 400, 200000, "engine_boat",
              "a car ferry with a bow door and a ramp aft"),
    "motor_yacht": ("modern", 18.0, 5.0, 1.3, 30000, 14.0, 12, "motor", 5, 10, 1000, "engine_boat",
                    "a sleek motor yacht with a flybridge"),
    "jetski": ("modern", 3.2, 1.2, 0.25, 350, 25.0, 60, "jet", 3, 2, 0, "engine_outboard", "a personal watercraft"),
    "hovercraft": ("modern", 12.0, 6.0, 0.0, 9000, 20.0, 18, "hover", 3, 20, 2000, "engine_prop",
                   "rides a cushion of air over water, sand, mud and grass"),
    "hydrofoil": ("scifi", 20.0, 6.0, 1.6, 40000, 22.0, 10, "foil", 5, 60, 2000, "engine_jet",
                  "lifts its hull clear on foils at speed and skims over the waves"),
    "skimmer": ("scifi", 9.0, 3.5, 0.0, 2500, 35.0, 40, "hover", 4, 4, 800, "engine_jet",
                "a ground-effect sled that flies a metre above the water"),
    "submarine": ("scifi", 14.0, 3.0, 2.0, 30000, 8.0, 10, "sub", 6, 6, 1000, "engine_boat",
                  "a small submersible: dives, cruises and surfaces"),
    "bioskiff": ("alien", 10.0, 3.0, 0.6, 3000, 7.0, 18, "sail", 4, 6, 800, "",
                 "a grown hull with a fin for a sail and ribs for a frame: an ocean world's own boat"),
    "reedboat": ("tribal", 8.0, 2.0, 0.4, 600, 3.0, 12, "sail", 3, 6, 600, "", "bundles of reeds, upturned ends"),
}

AIRCRAFT = {}
for _k, _v in _AIR.items():
    AIRCRAFT[_k] = dict(zip(("cls", "era", "length", "span", "mass", "top", "stall", "climb", "roll_rate",
                             "pitch_rate", "yaw_rate", "takeoff", "seats", "cargo", "range", "lands_on",
                             "sound", "about"), _v), kind=_k)
BOATS = {}
for _k, _v in _SEA.items():
    BOATS[_k] = dict(zip(("era", "length", "beam", "draft", "mass", "top", "turn", "drive", "sea_limit", "seats",
                          "cargo", "sound", "about"), _v), kind=_k)
del _k, _v

ERAS = ("tribal", "fantasy", "early", "modern", "scifi", "alien")
SEA_STATES = ["glassy", "calm", "slight", "moderate", "rough", "very rough", "storm"]


def _clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def forward(yaw, pitch=0.0):
    """The unit vector a heading (bearing) and pitch point along."""
    y, p = math.radians(yaw), math.radians(pitch)
    return (math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p))


def kinds(era=None, cls=None):
    """Aircraft and boat kinds, optionally of one era (and for aircraft one class: plane, heli, ...)."""
    air = [k for k, s in AIRCRAFT.items() if (era is None or s["era"] == era) and (cls is None or s["cls"] == cls)]
    sea = [k for k, s in BOATS.items() if era is None or s["era"] == era] if cls is None else []
    return air + sea


# --------------------------------------------------------------------------- the sea

class Sea:
    """Waves to ride: a few long travelling waves (the swell) plus shorter wind waves. state: 0 (glassy)
    to 6 (storm). wind: (from bearing degrees, metres a second). Deterministic for a seed."""

    def __init__(self, seed=0, state=2, wind=(220.0, 6.0), level=0.0):
        self.seed, self.state, self.level = seed, int(_clamp(state, 0, 6)), level
        self.wind_from, self.wind_speed = float(wind[0]), float(wind[1])
        r = random.Random(f"sea-{seed}")
        height = [0.0, 0.1, 0.4, 1.0, 2.2, 3.8, 6.0][self.state]  # significant wave height, metres
        to = self.wind_from + 180.0
        self.waves = []
        for k in range(6):
            swell = k < 2
            length = r.uniform(60, 120) if swell else r.uniform(8, 35) * (0.5 + self.state / 6)
            amp = height * (0.32 if swell else 0.2) * r.uniform(0.7, 1.1) * (0.5 if self.state < 2 and swell else 1)
            heading = to + (r.uniform(-50, 50) if swell else r.uniform(-30, 30))
            kx, kz = math.sin(math.radians(heading)), math.cos(math.radians(heading))
            w = 2 * math.pi / length
            c = math.sqrt(G / w)  # deep-water wave speed
            self.waves.append((amp, w, kx, kz, c, r.uniform(0, 2 * math.pi)))

    @property
    def wave_height(self):
        return [0.0, 0.1, 0.4, 1.0, 2.2, 3.8, 6.0][self.state]

    def height(self, x, z, t):
        """The sea's surface height at (x, z), t seconds in."""
        out = self.level
        for amp, w, kx, kz, c, ph in self.waves:
            out += amp * math.sin(w * (kx * x + kz * z - c * t) + ph)
        return out

    def slope(self, x, z, t, d=0.5):
        """(dh/dx, dh/dz) at a point."""
        return ((self.height(x + d, z, t) - self.height(x - d, z, t)) / (2 * d),
                (self.height(x, z + d, t) - self.height(x, z - d, t)) / (2 * d))

    def wind(self):
        """The wind as (x, z) metres a second, the way it blows."""
        to = math.radians(self.wind_from + 180.0)
        return (math.sin(to) * self.wind_speed, math.cos(to) * self.wind_speed)

    def describe(self):
        return {"state": self.state, "name": SEA_STATES[self.state], "wave_height": self.wave_height,
                "wind_from": self.wind_from, "wind_speed": self.wind_speed}


# --------------------------------------------------------------------------- flying

class Flight:
    """One aircraft flying. kind: an AIRCRAFT key. ground(x, z) -> (height, is_water) tells it what is
    underneath (default: a flat sea at 0, so it lands on water if it can, or ditches). wind: (x, z) m/s.

    step(dt, throttle, pitch, roll, yaw, lift) with stick inputs -1..1 (lift: a helicopter's collective,
    a balloon's burner, a VTOL's hover thrust, 0..1). Read pos, vel, speed (airspeed along the nose),
    yaw/pitch/roll (degrees), altitude (above what is under it), state ("parked", "rolling", "flying",
    "landed", "stalled", "crashed", "ditched") and events (what happened this step: "takeoff",
    "touchdown", "stall", "crash", "splash")."""

    def __init__(self, kind, pos=(0.0, 0.0, 0.0), yaw=0.0, ground=None, wind=(0.0, 0.0), airborne=False):
        self.spec = s = AIRCRAFT[kind]
        self.kind, self.cls = kind, s["cls"]
        self.ground = ground or (lambda x, z: (0.0, True))
        self.wind = wind
        self.pos = list(pos)
        self.yaw, self.pitch, self.roll = float(yaw), 0.0, 0.0
        self.throttle, self.lift = 0.0, 0.0
        self.speed = 0.0        # along the nose (planes); horizontal speed for the rest
        self.vel = [0.0, 0.0, 0.0]
        self.sink = 0.0         # extra vertical speed (falling when slow, rising on the burner)
        self.heat = 0.0         # a balloon's envelope warmth, 0..1
        self.rotor = 0.0        # rotor/propeller turns a second, for spinning parts
        self.events = []
        self.time = 0.0
        h, _ = self.ground(self.pos[0], self.pos[2])
        if airborne:
            self.state = "flying"
            if self.cls in ("plane", "gyro"):
                self.speed = self._cruise()
                self.throttle = 0.7
            elif self.cls == "lighter":
                self.heat = 0.5 if kind == "balloon" else 0.0
            self.pos[1] = max(self.pos[1], h + 50.0)
        else:
            self.state = "parked"
            self.pos[1] = max(self.pos[1], h)

    def _cruise(self):
        s = self.spec
        return max(s["stall"] * 1.6, s["top"] * 0.7)

    @property
    def altitude(self):
        return self.pos[1] - self.ground(self.pos[0], self.pos[2])[0]

    @property
    def flying(self):
        return self.state in ("flying", "stalled")

    def _surface(self):
        h, water = self.ground(self.pos[0], self.pos[2])
        return h, water

    def _touch(self, h, water, vy):
        """Coming down onto the surface: land, crash or ditch."""
        s = self.spec
        ok_surface = s["lands_on"] in ("any", "both") or (s["lands_on"] == "water") == bool(water)
        hard = vy < -(4.0 if self.cls in ("plane", "gyro", "vtol") else 3.0 if self.cls == "heli" else 3.5)
        bad_attitude = abs(self.roll) > 25 or self.pitch < -12
        fast = self.cls == "heli" and self.speed > 15
        self.pos[1] = h
        if hard or bad_attitude or fast or not ok_surface:  # wheels on water, floats on land
            self.state = "ditched" if water else "crashed"
            self.events.append("splash" if water else "crash")
            self.speed, self.sink, self.vel = 0.0, 0.0, [0.0, 0.0, 0.0]
            return
        self.state = "landed" if self.speed > 2 else "parked"
        self.events.append("touchdown")
        self.sink = 0.0
        self.pitch = max(0.0, self.pitch) * 0.3
        self.roll = 0.0

    def step(self, dt, throttle=None, pitch=0.0, roll=0.0, yaw=0.0, lift=None, brake=False):
        """Moves on dt seconds. Returns events (also kept in .events)."""
        self.events = []
        self.time += dt
        if self.state in ("crashed", "ditched"):
            return self.events
        if throttle is not None:
            self.throttle = _clamp(throttle, 0.0, 1.0)
        if lift is not None:
            self.lift = _clamp(lift, 0.0, 1.0)
        pitch, roll, yaw = (_clamp(v, -1.0, 1.0) for v in (pitch, roll, yaw))
        {"plane": self._plane, "gyro": self._plane, "heli": self._heli, "vtol": self._vtol,
         "lighter": self._lighter}[self.cls](dt, pitch, roll, yaw, brake)
        self.rotor = (self.throttle if self.cls in ("plane", "gyro", "lighter") else max(self.lift, 0.3 * self.throttle)
                      ) * (5.0 if self.cls == "heli" else 30.0)
        if self.cls == "gyro":
            self.rotor = 2.0 + self.speed / 6
        return self.events

    # planes: speed from thrust and drag, lift from speed, turns from bank
    def _plane(self, dt, pitch, roll, yaw, brake):
        s = self.spec
        h, water = self._surface()
        on_surface = self.state in ("parked", "rolling", "landed")
        # full thrust is enough to reach flying speed in the takeoff run, and drag balances it at top speed
        push = 1.3 * (1.15 * s["stall"]) ** 2 / (2.0 * max(s["takeoff"], 50))
        thrust_acc = 0.0 if self.kind == "glider" else self.throttle * push
        drag = push * (self.speed / s["top"]) ** 2 * (1.0 + (0.6 if brake else 0.0) + 0.002 * abs(self.roll))
        if not on_surface:  # holding the plane up costs more the slower it goes
            drag += 0.25 * push * min(4.0, (s["stall"] / max(self.speed, 1.0)) ** 2)
        if on_surface:
            drag += (3.0 if brake else 0.15 * push)
            if water:  # the hull ploughs, then climbs onto the step and skims
                hump = self.speed / (0.4 * s["stall"])
                drag += 0.3 * push * hump * math.exp(1.0 - hump)
        # gravity along the flight path
        acc = thrust_acc - drag - G * math.sin(math.radians(self.pitch)) * (0.0 if on_surface else 1.0)
        self.speed = max(0.0, self.speed + acc * dt)
        lift = _clamp((self.speed / max(s["stall"], 1)) ** 2, 0.0, 1.6)
        authority = _clamp(self.speed / max(s["stall"], 1), 0.0, 1.2)
        if on_surface:
            self.yaw = (self.yaw + yaw * s["yaw_rate"] * 1.5 * dt * _clamp(self.speed / 5, 0.2, 1.0)) % 360
            self.roll = 0.0
            if self.speed > 1:
                self.state = "rolling" if self.state == "parked" else self.state
            want = pitch * 12 if lift > 0.9 else 0.0
            self.pitch += _clamp(want - self.pitch, -20 * dt, 20 * dt)
            if lift >= 1.0 and self.pitch > 3:
                self.state = "flying"
                self.events.append("takeoff")
            elif self.speed < 0.5 and self.state != "parked":
                self.state = "parked"
            self.pos[1] = h
            fx, _, fz = forward(self.yaw)
            self.pos[0] += fx * self.speed * dt
            self.pos[2] += fz * self.speed * dt
            self.vel = [fx * self.speed, 0.0, fz * self.speed]
            return
        # in the air
        self.roll += _clamp(roll * s["roll_rate"] * authority * dt, -s["roll_rate"] * dt, s["roll_rate"] * dt)
        if not roll:
            self.roll -= _clamp(self.roll, -15 * dt, 15 * dt)  # wings level themselves, slowly
        self.roll = _clamp(self.roll, -80, 80)
        self.pitch += pitch * s["pitch_rate"] * authority * dt
        stalled = lift < 0.8 and self.speed < s["stall"] * 0.9
        if stalled:
            if self.state != "stalled":
                self.events.append("stall")
            self.state = "stalled"
            self.pitch -= 25 * dt  # the nose drops
        else:
            self.state = "flying"
        self.pitch = _clamp(self.pitch, -70, 60)
        # coordinated turn: bank turns the heading
        v = max(self.speed, 1.0)
        turn = math.degrees(G * math.tan(math.radians(self.roll)) / v) * min(1.0, lift)
        self.yaw = (self.yaw + (turn + yaw * s["yaw_rate"] * authority) * dt) % 360
        # what lift can't hold up falls
        self.sink += (-G * (1.0 - min(1.0, lift * math.cos(math.radians(self.roll)) ** 0.5))) * dt
        self.sink *= math.exp(-dt * 1.5 * min(lift, 1.0))
        fx, fy, fz = forward(self.yaw, self.pitch)
        self.vel = [fx * self.speed + self.wind[0], fy * self.speed + self.sink, fz * self.speed + self.wind[1]]
        for i in range(3):
            self.pos[i] += self.vel[i] * dt
        if self.pos[1] <= h:
            self._touch(h, water, self.vel[1])

    # helicopters: collective lifts, the stick tilts the disc, pedals turn
    def _heli(self, dt, pitch, roll, yaw, brake, hover_scale=1.0):
        s = self.spec
        h, water = self._surface()
        on = self.state in ("parked", "landed")
        self.throttle = max(self.throttle, self.lift)
        target_pitch = -pitch * 20.0  # stick forward: nose down, move forward
        target_roll = roll * 25.0
        rate = s["pitch_rate"] * dt
        self.pitch += _clamp(target_pitch - self.pitch, -rate, rate)
        self.roll += _clamp(target_roll - self.roll, -s["roll_rate"] * dt, s["roll_rate"] * dt)
        self.yaw = (self.yaw + yaw * s["yaw_rate"] * dt) % 360
        # thrust along the tilted disc
        thrust = self.lift * 2.0 * G * hover_scale  # 0.5 collective hovers
        tilt_f = math.sin(math.radians(-self.pitch))
        tilt_r = math.sin(math.radians(self.roll))
        up = thrust * math.cos(math.radians(self.pitch)) * math.cos(math.radians(self.roll))
        fx, _, fz = forward(self.yaw)
        rx, rz = fz, -fx  # right of the nose
        ax = (fx * tilt_f + rx * tilt_r) * thrust
        az = (fz * tilt_f + rz * tilt_r) * thrust
        drag = G / max(s["top"], 1) ** 2
        vx, vy, vz = self.vel
        hs = math.hypot(vx, vz)
        vx += (ax - drag * vx * hs - (0.5 * vx if on else 0)) * dt
        vz += (az - drag * vz * hs - (0.5 * vz if on else 0)) * dt
        vy += (up - G - 0.8 * vy) * dt
        vy = _clamp(vy, -s["climb"] * 3, s["climb"])
        if on:
            if vy <= 0:
                vx = vz = vy = 0.0
                self.pitch = self.roll = 0.0
            else:
                self.state = "flying"
                self.events.append("takeoff")
        self.vel = [vx, vy, vz]
        self.speed = math.hypot(vx, vz)
        if not on or vy > 0:
            for i in range(3):
                self.pos[i] += self.vel[i] * dt
        if self.state == "flying" and self.pos[1] <= h:
            sp = self.speed
            self.speed = sp
            self._touch(h, water, vy)
            if self.state in ("landed", "parked"):
                self.vel = [0.0, 0.0, 0.0]
                self.speed = 0.0
                self.state = "parked"
        self.pos[1] = max(self.pos[1], h)

    def _vtol(self, dt, pitch, roll, yaw, brake):
        """A VTOL hovers like a helicopter until it is fast, then flies like a plane (lift 0 = wing-borne)."""
        s = self.spec
        if self.state in ("flying", "stalled") and self.speed > s["stall"] * 1.1 and self.lift < 0.2:
            self._plane(dt, pitch, roll, yaw, brake)
        else:
            if self.state == "stalled":
                self.state = "flying"
            throttle = self.throttle
            self._heli(dt, pitch, roll, yaw, brake, hover_scale=1.0)
            self.throttle = throttle
            fwd = throttle * 4.0  # the thrust swivelling aft
            fx, _, fz = forward(self.yaw)
            if self.state == "flying":
                self.vel[0] += fx * fwd * dt
                self.vel[2] += fz * fwd * dt

    # balloons and airships: buoyancy, drift with the wind
    def _lighter(self, dt, pitch, roll, yaw, brake):
        s = self.spec
        h, water = self._surface()
        if self.kind == "balloon":
            self.heat = _clamp(self.heat + (self.lift * 0.1 - 0.03 * self.heat) * dt * 2, 0.0, 1.0)  # 0.15 holds
            buoy = (self.heat - 0.5) * (4.0 if self.heat > 0.5 else 2.0) * s["climb"]  # 0.5 heat floats level
            wx, wz = self.wind
            gain = 1.0 + max(0.0, self.pos[1] - h) / 300.0  # stronger wind higher up
            target = (wx * gain, buoy, wz * gain)
        else:
            self.heat = 0.5 + self.lift * 0.5 - 0.25  # ballast and lift gas trim: 0.5 holds height
            self.yaw = (self.yaw + yaw * s["yaw_rate"] * dt) % 360
            fx, _, fz = forward(self.yaw)
            v = self.throttle * s["top"]
            buoy = (self.lift - 0.5) * 2.0 * s["climb"] + pitch * s["climb"]
            target = (fx * v + self.wind[0] * 0.6, buoy, fz * v + self.wind[1] * 0.6)
        k = 1.0 - math.exp(-dt * 0.6)
        self.vel = [a + (b - a) * k for a, b in zip(self.vel, target)]
        on = self.state in ("parked", "landed")
        if on and self.vel[1] <= 0:
            self.vel = [0.0, 0.0, 0.0]
        elif on:
            self.state = "flying"
            self.events.append("takeoff")
        for i in range(3):
            self.pos[i] += self.vel[i] * dt
        self.speed = math.hypot(self.vel[0], self.vel[2])
        self.pitch = pitch * 5.0
        if self.state == "flying" and self.pos[1] <= h:
            vy = self.vel[1]
            self.speed = min(self.speed, 2.0)  # a basket drags along; don't count the wind as a crash
            self._touch(h, water, vy)
            self.vel = [0.0, 0.0, 0.0]
        self.pos[1] = max(self.pos[1], h)

    def to_dict(self):
        return {"kind": self.kind, "pos": [round(v, 3) for v in self.pos], "yaw": round(self.yaw, 2),
                "pitch": round(self.pitch, 2), "roll": round(self.roll, 2), "speed": round(self.speed, 3),
                "state": self.state, "throttle": self.throttle, "lift": self.lift}


# --------------------------------------------------------------------------- sailing

_POLAR = [(40, 0.0), (45, 0.4), (60, 0.75), (90, 0.95), (120, 1.0), (150, 0.85), (180, 0.7)]


def sail_speed(wind_angle, wind_speed, top):
    """How fast a sailing boat goes with the wind wind_angle degrees off its bow (0: head to wind):
    nothing inside 40 degrees, fastest on a broad reach, a bit slower dead downwind."""
    a = abs(_wrap(wind_angle))
    if a < 40:
        return 0.0
    for (a0, p0), (a1, p1) in zip(_POLAR, _POLAR[1:]):
        if a <= a1:
            polar = p0 + (p1 - p0) * (a - a0) / (a1 - a0)
            break
    return min(top, wind_speed * 0.9 * polar)


class Boat:
    """One boat on a Sea. kind: a BOATS key. land(x, z) -> height above the sea level there (negative or
    None: water) lets a boat run aground (and a hovercraft cross onto the land).

    step(dt, throttle, rudder, dive) with throttle -0.5..1 (paddles, oars and motors; sails trim
    themselves, and a throttle below 0 lets them fly, to slow and back off), rudder -1..1 (right is +), dive
    -1..1 (a submarine's planes). Read x, z, y (the deck's height at the middle), heading, speed, pitch,
    roll, depth (submarines), state ("afloat", "foiling", "hovering", "submerged", "aground", "swamped")
    and events ("aground", "swamped", "dive", "surface", "foiling")."""

    def __init__(self, kind, sea=None, pos=(0.0, 0.0), heading=0.0, land=None):
        self.spec = s = BOATS[kind]
        self.kind = kind
        self.sea = sea or Sea()
        self.land = land or (lambda x, z: None)
        self.x, self.z = float(pos[0]), float(pos[1])
        self.heading = float(heading)
        self.speed, self.throttle, self.rudder = 0.0, 0.0, 0.0
        self.y = self.sea.height(self.x, self.z, 0.0)
        self.vy = 0.0
        self.pitch, self.roll = 0.0, 0.0
        self.depth = 0.0
        self.time = 0.0
        self.state = "hovering" if s["drive"] == "hover" else "afloat"
        self.events = []
        self.sail = 0.0  # how full the sail is, 0..1 (for the model's sail and a luffing sound)
        self.water_in = 0.0

    def _wind_angle(self):
        """The wind's angle off the bow (0: it blows straight at the bow)."""
        return _wrap(self.sea.wind_from - self.heading)

    def step(self, dt, throttle=None, rudder=0.0, dive=0.0):
        self.events = []
        self.time += dt
        if self.state == "swamped":
            self.speed *= math.exp(-dt)
            return self.events
        s = self.spec
        if throttle is not None:
            self.throttle = _clamp(throttle, -0.5, 1.0)
        self.rudder = _clamp(rudder, -1.0, 1.0)
        sea = self.sea
        drive = s["drive"]
        if drive == "sail":
            want = sail_speed(self._wind_angle(), sea.wind_speed, s["top"])
            if self.throttle < 0:                       # the sheets let go: the sail flaps, and she slows
                want = 0.0
            self.sail = 0.0 if want <= 0 else _clamp(want / max(s["top"], 1) * 1.4, 0.2, 1.0)
            oars = self.throttle * min(1.5, s["top"] * 0.25)  # or a little motor: astern too, off a sandbank
            want = max(want, oars) if self.throttle >= 0 else oars
        else:
            want = self.throttle * s["top"]
            self.sail = 0.0
        if self.state == "aground" and want > 0:
            want = min(want, 0.5)
        # waves slow everything but hovercraft and foils
        rough = max(0, sea.state - (1 if drive in ("hover", "foil") else 0)) / 6
        want *= 1.0 - 0.4 * rough
        accel = (1.5 if s["mass"] < 2000 else 0.6 if s["mass"] < 50000 else 0.25)
        self.speed += _clamp(want - self.speed, -accel * 1.5 * dt, accel * dt)
        # turning needs way on (except paddles and hover fans)
        way = 1.0 if drive in ("paddle", "hover", "jet") else _clamp(abs(self.speed) / max(1.5, s["top"] * 0.2), 0, 1)
        self.heading = (self.heading + self.rudder * s["turn"] * way * dt * (1 if self.speed >= 0 else -1)) % 360
        fx, _, fz = forward(self.heading)
        nx, nz = self.x + fx * self.speed * dt, self.z + fz * self.speed * dt
        ground = self.land(nx, nz)
        if ground is not None and ground > sea.level - s["draft"] * 0.5:
            if drive == "hover" and ground < sea.level + 3.0:
                self.x, self.z = nx, nz  # up the beach
            else:
                if self.state != "aground":
                    self.events.append("aground")
                self.state = "aground"
                self.speed = 0.0
        else:
            self.x, self.z = nx, nz
            if self.state == "aground":
                self.state = "afloat"
        self._ride(dt, dive)
        return self.events

    def _ride(self, dt, dive):
        """Heave, pitch and roll from the waves under the bow, stern and sides."""
        s, sea, t = self.spec, self.sea, self.time
        fx, _, fz = forward(self.heading)
        rx, rz = fz, -fx
        half_l, half_b = s["length"] * 0.4, max(s["beam"], 0.6) * 0.5
        drive = s["drive"]
        land = self.land(self.x, self.z)
        over_land = land is not None and land > sea.level - 0.05

        def h(dx, dz):
            if over_land:
                return land
            return sea.height(self.x + dx, self.z + dz, t)
        bow, stern = h(fx * half_l, fz * half_l), h(-fx * half_l, -fz * half_l)
        port, stbd = h(-rx * half_b, -rz * half_b), h(rx * half_b, rz * half_b)
        mid = (bow + stern + port + stbd) / 4
        target_pitch = math.degrees(math.atan2(bow - stern, 2 * half_l))
        target_roll = math.degrees(math.atan2(port - stbd, 2 * half_b))
        # turning heels a boat (sailboats heel with the wind too)
        target_roll += self.rudder * min(1.0, self.speed / max(s["top"], 1)) * (8 if drive != "hover" else 3)
        if drive == "sail":
            target_roll += 12 * self.sail * (1 if self._wind_angle() < 0 else -1)  # heels away from the wind
        lag = 1.0 - math.exp(-dt * (8.0 / (1.0 + s["length"] / 10)))  # big boats ride slower
        target_y = mid
        if drive == "hover":
            target_y = mid + 0.6
            target_pitch *= 0.5
            target_roll *= 0.5
            self.state = "hovering"
        elif drive == "foil":
            foiling = self.speed > s["top"] * 0.55
            if foiling and self.state != "foiling":
                self.events.append("foiling")
            self.state = "foiling" if foiling else "afloat"
            if foiling:  # riding on the foils: high and steady, waves smoothed out
                target_y = sea.level + (mid - sea.level) * 0.25 + 1.5
                target_pitch *= 0.2
                target_roll = target_roll * 0.2 + self.rudder * 6
        elif drive == "sub":
            want = _clamp(self.depth + dive * 3.0 * dt, 0.0, 60.0)
            if want > 0.5 and self.depth <= 0.5:
                self.events.append("dive")
            if want <= 0.5 < self.depth:
                self.events.append("surface")
            self.depth = want
            self.state = "submerged" if self.depth > 0.5 else "afloat"
            if self.depth > 0.5:
                depth_fade = math.exp(-self.depth / 6)
                target_y = sea.level - self.depth + (mid - sea.level) * depth_fade
                target_pitch = target_pitch * depth_fade - dive * 8
                target_roll *= depth_fade
        elif self.state == "aground":
            target_roll += 6
        else:
            self.state = "afloat"
        self.y += (target_y - self.y) * lag
        self.pitch += (target_pitch - self.pitch) * lag
        self.roll += (target_roll - self.roll) * lag
        # a sea too big for the boat fills it, beam on to the waves worst of all
        over = sea.state - s["sea_limit"]
        if over > 0 and drive not in ("sub", "hover") and not over_land:
            beam_on = abs(math.sin(math.radians(_wrap(sea.wind_from - self.heading))))
            self.water_in += over * (0.3 + beam_on) * 0.02 * dt * 30 / max(1.0, s["length"] / 5)
        else:
            self.water_in = max(0.0, self.water_in - 0.01 * dt)
        if self.water_in >= 1.0 and self.state != "swamped":
            self.state = "swamped"
            self.events.append("swamped")

    def to_dict(self):
        return {"kind": self.kind, "x": round(self.x, 3), "z": round(self.z, 3), "y": round(self.y, 3),
                "heading": round(self.heading, 2), "speed": round(self.speed, 3), "pitch": round(self.pitch, 2),
                "roll": round(self.roll, 2), "state": self.state}


# --------------------------------------------------------------------------- a summary

def handling(kind):
    """A short description of how a kind handles, for a picker: name, about, and 0..1 ratings."""
    if kind in AIRCRAFT:
        s = AIRCRAFT[kind]
        return {"kind": kind, "about": s["about"], "speed": min(1.0, s["top"] / 250),
                "agility": min(1.0, s["roll_rate"] / 180 + s["yaw_rate"] / 180),
                "carries": min(1.0, (s["seats"] * 90 + s["cargo"]) / 20000), "hovers": s["stall"] == 0}
    s = BOATS[kind]
    return {"kind": kind, "about": s["about"], "speed": min(1.0, s["top"] / 30), "agility": min(1.0, s["turn"] / 50),
            "carries": min(1.0, (s["seats"] * 90 + s["cargo"]) / 40000), "seaworthy": s["sea_limit"] / 6}


# --------------------------------------------------------------------------- autopilots

def autopilot(f, altitude=150.0, heading=None, throttle=1.0):
    """Stick and collective for a Flight to climb or descend to `altitude` (above the ground) on `heading`
    (None: hold it): f.step(dt, **autopilot(f, 200, 90)). Good enough for AI traffic and a game's
    "hold" button; it takes off from a runway or pad too (planes need the run's length)."""
    s = f.spec
    turn = 0.0 if heading is None else _wrap(heading - f.yaw)
    out = {"throttle": throttle, "pitch": 0.0, "roll": 0.0, "yaw": 0.0}
    if f.cls in ("plane", "gyro") or (f.cls == "vtol" and f.speed > s["stall"] * 1.1 and f.lift < 0.2):
        if f.state in ("parked", "rolling", "landed"):
            want = 10.0 if f.speed > s["stall"] * 1.1 else 0.0
            out["yaw"] = _clamp(turn / 30.0, -1.0, 1.0) if f.speed < s["stall"] * 0.5 else 0.0
        else:
            want = _clamp((altitude - f.altitude) * 0.2, -6.0, 10.0)
            if f.speed < s["stall"] * 1.25:
                want = min(want, 0.0)
            bank = _clamp(turn * 1.0, -30.0, 30.0)
            out["roll"] = _clamp((bank - f.roll) / 15.0, -1.0, 1.0)
            want += abs(f.roll) * 0.08  # a little back pressure in the turn
        out["pitch"] = _clamp((want - f.pitch) * 0.1, -1.0, 1.0)
        if f.cls == "vtol":
            out["lift"] = 0.0
        return out
    if f.cls == "lighter":
        climb = _clamp((altitude - f.altitude) * 0.02, -1.0, 1.0)
        if f.kind == "balloon":
            want_heat = 0.5 + climb * 0.08
            out["lift"] = _clamp(want_heat * 0.3 + (want_heat - f.heat) * 4.0, 0.0, 1.0)
        else:
            out["lift"] = _clamp(0.5 + climb * 0.5, 0.0, 1.0)
            out["yaw"] = _clamp(turn / 20.0, -1.0, 1.0)
        return out
    # helicopters (and a VTOL in the hover): collective holds height; nose down to go, pedals to turn
    vy = f.vel[1] if f.state == "flying" else 0.0
    out["lift"] = _clamp(0.5 + (altitude - f.altitude) * 0.03 - vy * 0.08, 0.0, 1.0)
    out["yaw"] = _clamp(turn / 20.0, -1.0, 1.0)
    if f.state == "flying" and f.altitude > min(altitude * 0.5, 10.0):
        out["pitch"] = _clamp(throttle * 0.6 * (1.0 - min(1.0, abs(turn) / 60.0)), 0.0, 1.0)
    if f.cls == "vtol":
        out["throttle"] = throttle * (1.0 if f.altitude > min(altitude * 0.5, 10.0) else 0.0)
    return out


def helm(boat, heading, throttle=1.0, depth=None):
    """Rudder (and dive planes) for a Boat to come round to `heading`: boat.step(dt, **helm(boat, 270))."""
    out = {"throttle": throttle, "rudder": _clamp(_wrap(heading - boat.heading) / 25.0, -1.0, 1.0)}
    if depth is not None and boat.spec["drive"] == "sub":
        out["dive"] = _clamp((depth - boat.depth) * 0.2, -1.0, 1.0)
    return out
