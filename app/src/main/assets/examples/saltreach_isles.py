"""Saltreach Isles: island-hopping deliveries by floatplane, helicopter or boat, on a sea generated from a
seed (procibattle's craft module, aircraft and boats kits and island landscapes, drawn with
andopy_gui.procgen). Pick a craft and the weather; carry each load to the island it's for: tie up at the
end of its jetty, set the helicopter down on its pad, or put the floatplane down on the water near the
jetty. Fishing boats, a tug and a mail plane go about their own business; storms knock up the sea.
The radio crackles with the islands' own tongue (procibattle.voices, through andopy_gui.talk.Radio):
Saltreach Control gives out the loads and calls your take-offs, landings and maydays, each island's harbour
talks you in, and the boats and the mail plane chatter as they go. The menu can make it subtitles only.

Touch: the left thumb is the stick (or the wheel, in a boat); UP and DOWN on the right are the throttle
(a helicopter's collective); the small arrows at the bottom turn (rudder pedals). AUTO steers for the next
island (touch the stick to take over again). VIEW changes the camera (the last one is from the craft's own
seat, its instruments and controls working), II pauses.
Keys: arrows for the stick (up climbs, down dives, left and right bank and turn), W and S for the throttle,
A and D for the pedals, T for AUTO, C for the camera, Q and E to look aside from the seat, P to pause.
A floatplane lifts off with the up arrow once it is fast enough; a held stick is eased so it can't stall
or roll the plane over.
"""
import math
import random

import numpy as np
from andopy_gui import awards, clouds, controls, gl, imgui, procgen, rumble, saves, scene, talk, touch
from procibattle import craft, voices
from procibattle.names import Names

CRAFTS = ["floatplane", "light_heli", "rib", "catamaran", "hydrofoil"]
CRAFT_NAMES = {"floatplane": "Floatplane", "light_heli": "Helicopter", "rib": "Rigid inflatable",
               "catamaran": "Sailing catamaran", "hydrofoil": "Hydrofoil"}
WEATHER = {"calm": (1, 4.0, "day"), "breezy": (2, 8.0, "day"), "squally": (4, 13.0, "overcast")}
VIEWS = ["chase", "far", "high", "cockpit"]
ISLANDS = 5
SEA = 1700.0                         # half the width of the sea drawn
GOODS = ["the post", "medicine", "fresh bread", "lamp oil", "fishing nets", "a wedding cake", "seed potatoes",
         "a new ship's bell", "the doctor", "spare sails", "library books", "a crate of oranges"]
TRAFFIC = [("fishing", 0), ("tug", 1), ("motor_yacht", 2)]
RADIO_MODES = {"voices": "speak", "subtitles": "text", "off": "off"}
CONTROL = {  # what Saltreach Control says over the radio ({what}, {island}, {pay} filled in)
    "job": ["Saltreach Control. {what} for {island}, when you're ready.", "Control here. We've {what} "
            "waiting, bound for {island}.", "Next load is {what}, for {island}. Safe trip."],
    "paid": ["{island} has it. {pay} shells to you, skipper.", "Thanks, skipper! That's {pay} shells."],
    "takeoff": ["Control has you airborne. Safe flying.", "Airborne, we see you. Mind the wind."],
    "touchdown": ["Down safely. Nicely done.", "Touchdown, we see you."],
    "stall": ["Watch your airspeed! Nose down!", "You're stalling! Nose down, now!"],
    "mayday": ["Mayday heard! A boat's on the way!", "We see you in the water. Hold on!"],
    "aground": ["You're on the rocks! Back her off, gently.", "Aground? Ease her astern."],
    "swamped": ["She's swamped! Stay with her, we're coming."],
}
HARBOUR = {  # each island's harbour master, as you come in
    "jetty": ["{island} harbour, we see you. Bring her in to the jetty's end.", "{island} here. Gently now, "
              "the jetty's clear."],
    "pad": ["{island} here, the pad is clear. Set her down.", "We hear your rotors, {island} pad is yours."],
    "water": ["{island} here. Put her down on the water by the jetty.", "{island}, the bay is calm. Land "
              "when ready."],
}
CHATTER = {  # the boats and the mail plane, now and then
    "fishing": ["Gull here, heading out past the point.", "Nets are full today, Gull coming home.",
                "Anyone seen the shoals off the lighthouse?"],
    "tug": ["Tug Stubborn, towing a barge. Keep clear.", "Stubborn here, slow ahead round the reef."],
    "motor_yacht": ["Motor yacht Bluebell, just cruising. Lovely day for it.", "Bluebell here. Is the cafe "
                    "on the big island open?"],
    "mail": ["Mail plane, overhead at one-sixty. All quiet up here.", "Mail run, the islands look fine "
             "from up here."],
}
CUPS = awards.Awards("saltreach_isles", [
    awards.Award("first", "Signed For", "Deliver a load", icon="bag"),
    awards.Award("round", "Regular Run", "Deliver ten loads in one outing", icon="harbour", goal=10),
    awards.Award("crafts", "Anything That Floats", "Deliver with every craft", icon="trophy", goal=len(CRAFTS)),
    awards.Award("squall", "Weather Eye", "Deliver in squally weather", icon="danger"),
    awards.Award("dry", "Bone Dry", "Five deliveries in a row with no crash and no rocks", icon="favourite", goal=5),
    awards.Award("hands", "Hands On", "Deliver without the autopilot", icon="gloves"),
    awards.Award("shells", "Shell Collector", "Earn 2,000 shells in all", icon="coin", goal=2000),
    awards.Award("swim", "Fished Out", "Need rescuing", icon="fish")])
RADIO_PRIORITY = {"job": 2, "paid": 2, "jetty": 2, "pad": 2, "water": 2, "takeoff": 1, "touchdown": 1,
                  "stall": 4, "mayday": 4, "aground": 4, "swamped": 4, "chatter": 0}

view = gl.window("Saltreach Isles")
ui = imgui.Renderer(view)
pad = touch.layer(view)
up_btn = pad.button((0.86, 0.40, 1.0, 0.60), name="up")      # buttons first: they win over the stick
down_btn = pad.button((0.86, 0.62, 1.0, 0.82), name="down")
left_btn = pad.button((0.62, 0.86, 0.73, 1.0), name="left")
right_btn = pad.button((0.74, 0.86, 0.85, 1.0), name="right")
auto_btn = pad.button((0.88, 0.02, 1.0, 0.13), name="auto")
view_btn = pad.button((0.76, 0.02, 0.87, 0.13), name="view")
pause_btn = pad.button((0.64, 0.02, 0.75, 0.13), name="pause")
stick = pad.stick((0.0, 0.4, 0.45, 1.0), radius=80)
ctl = controls.Controls(view, lock=False)      # touch, or keyboard and mouse (the menu's choice)
ctl.pads.bind({"rt": ("@up", "Throttle up"), "lt": ("@down", "Throttle down"), "lb": ("@left", "Left pedal"),
               "rb": ("@right", "Right pedal"), "x": ("@auto", "Autopilot"), "y": ("@view", "View"),
               "start": ("@pause", "Pause")})        # a gamepad: its left stick is the stick
keys, tapped = ctl.held, ctl.tapped


def took(key):
    """Whether key was tapped since the last frame, once: a frame can run many steps."""
    if key in tapped:
        tapped.discard(key)
        return True
    return False


def guarded(plane, pitch, roll):
    """A held stick, eased so it can't stall or spin the plane: the nose comes up no further than the
    airspeed allows (5 degrees at the stall, 18 with half as much again), dives stop at 25 degrees, and the
    bank holds at about 40 degrees for a steady turn."""
    if plane.state in ("parked", "rolling", "landed"):
        return pitch, roll
    stall = plane.spec["stall"]
    allowed = 5.0 + 13.0 * max(0.0, min(1.0, (plane.speed - stall) / (0.5 * stall)))
    if pitch > 0:
        pitch = min(pitch, max(0.0, (allowed - plane.pitch) / 6.0))
    elif pitch < 0 and plane.pitch < -25:
        pitch = 0.0
    if roll * plane.roll > 0 and abs(plane.roll) > 40:
        roll = 0.0
    return pitch, roll


def bearing(dx, dz):
    """Compass bearing (degrees) of a direction on the sea: 0 is +z, 90 is +x."""
    return math.degrees(math.atan2(dx, dz)) % 360


def big_text(dl, pos, col, text, size):
    try:
        dl.add_text_font_ptr(imgui.get_font(), size, pos, col, text)
    except Exception:
        dl.add_text(pos, col, text)


class Island:
    """One island of the archipelago: its land (sea level at y = 0), its jetty and its helipad."""

    def __init__(self, k, name, land, ox, oz):
        self.k, self.name, self.land, self.ox, self.oz = k, name, land, ox, oz
        self.reach = land.extent * 0.5 - land.cell * 1.5

    def height(self, x, z):
        """Ground height above the sea (negative: under water) at world (x, z)."""
        lx, lz = x - self.ox, z - self.oz
        if abs(lx) > self.reach or abs(lz) > self.reach:
            return -5.0
        return float(self.land.height_at(lx, lz)) - self.land.water


class Game:
    def __init__(self):
        self.state = "menu"
        self.kind, self.weather, self.seed = "floatplane", "breezy", random.randrange(1000)
        self.view = 0
        self.slot = saves.Slot("saltreach_isles")    # the outing so far
        self.resumed = None                  # a saved outing, while its islands are made
        self.radio_mode = "voices"
        self.radio = talk.Radio(gap=8.0, priority=RADIO_PRIORITY)
        self.cam = scene.Camera(fov=65, near=0.3, far=3200)
        self.cab = None                      # the craft's cockpit
        self.loader = None
        self.voices = {}
        self.msg, self.msg_t = "", 0.0
        self.time = 0.0

    # ----------------------------------------------------------------- making the islands
    def start(self, seed=None):
        self.seed = self.seed if seed is None else seed
        self.stop_sounds()
        self.loader = procgen.Loader(self.build(), "Raising the islands")
        self.state = "loading"

    def build(self):
        """Makes the archipelago a step at a time: a generator for procgen.Loader."""
        seed = self.seed
        out = {}
        yield 0.0, "Painting the islands"
        procgen.texture("wilds")
        yield 0.06, "Painting the boats and planes"
        procgen.texture("ship")
        rng = random.Random(f"saltreach-{seed}")
        namer = Names(seed, "flowing")
        islands, trees, harbour = [], [], []
        jetty = procgen.build("boats/harbour", "jetty", 0, length=26.0)
        helipad = procgen.build("aircraft/airfield", "helipad", 0)
        palms = [procgen.build("desert/tree", v, s) for v in ("date_palm", "fan_palm") for s in range(2)]
        turn0 = rng.uniform(0, 360)
        for k in range(ISLANDS):
            yield 0.1 + 0.6 * k / ISLANDS, f"Raising island {k + 1} of {ISLANDS}"
            a = math.radians(turn0 + 360.0 * k / ISLANDS + rng.uniform(-14, 14))
            r = rng.uniform(560, 680)
            land = procgen.landscape("island", seed * 11 + k, size=48, cell=4.0)
            isl = Island(k, namer.word().capitalize(), land, r * math.sin(a), r * math.cos(a))
            isl.ground = procgen.Static(land.model(4, water=False))
            isl.matrix = scene.translate(isl.ox, -land.water, isl.oz)
            # the jetty: from the shore facing the middle of the archipelago, out into the lagoon
            yaw = bearing(-isl.ox, -isl.oz)
            fx, fz = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
            d = 0.0
            while d < isl.reach and isl.height(isl.ox + fx * d, isl.oz + fz * d) > 0.3:
                d += 2.0
            sx, sz = isl.ox + fx * (d - 5.0), isl.oz + fz * (d - 5.0)
            isl.dock = (sx, sz, yaw)
            isl.dock_end = (sx + fx * 26.0, sz + fz * 26.0)
            isl.berth = (sx + fx * 40.0, sz + fz * 40.0)       # clear water off the jetty's end
            harbour.append((jetty, procgen.yaw_matrix(sx, 0.0, sz, yaw)))
            # the helipad on the top of the island
            spots = []                                       # the flattest dry spot near the middle
            for dx in range(-40, 41, 10):
                for dz in range(-40, 41, 10):
                    hs = [isl.height(isl.ox + dx + ex, isl.oz + dz + ez) for ex in (-10, 0, 10) for ez in (-10, 0, 10)]
                    if min(hs) > 2.0:
                        spots.append((max(hs) - min(hs) + 0.01 * math.hypot(dx, dz), dx, dz, max(hs)))
            _, dx, dz, py = min(spots or [(0, 0, 0, isl.height(isl.ox, isl.oz))])
            px, pz = isl.ox + dx, isl.oz + dz
            isl.pad = (px, py + 0.3, pz)
            harbour.append((helipad, procgen.yaw_matrix(px, py, pz, yaw)))
            for x, y, z in land.scatter(16, "grass", 9.0, seed=k):
                wx, wz = isl.ox + x, isl.oz + z
                if math.hypot(wx - px, wz - pz) < 16 or math.hypot(wx - sx, wz - sz) < 8:
                    continue
                trees.append((palms[len(trees) % len(palms)],
                              procgen.yaw_matrix(wx, y - land.water - 0.2, wz, rng.uniform(0, 360))))
            islands.append(isl)
        yield 0.72, "Building the jetties, pads and lighthouse"
        first = islands[0]
        lx, lz = first.ox - (first.dock_end[0] - first.ox) * 0.9, first.oz - (first.dock_end[1] - first.oz) * 0.9
        harbour.append((procgen.build("boats/harbour", "lighthouse", 0),
                        procgen.yaw_matrix(lx, max(0.0, first.height(lx, lz)) - 0.5, lz)))
        out["harbour"] = procgen.Static.merge(harbour)
        out["trees"] = procgen.Static.merge(trees) if trees else None
        out["islands"] = self.islands = islands             # the boats and planes below need the land
        yield 0.8, "Launching the fishing fleet"
        state, wind, sky = WEATHER[self.weather]
        sea = craft.Sea(seed, state, wind=(rng.uniform(0, 360), wind))
        out["sea"] = sea
        traffic = []
        for kind, k in TRAFFIC:
            isl = islands[k % ISLANDS]
            b = craft.Boat(kind, sea, pos=isl.berth, heading=bearing(-isl.ox, -isl.oz), land=self.land_height)
            b.going, b.rig, b.spin = (k + 1) % ISLANDS, procgen.Rig(procgen.build("boats/boat", kind, k)), 0.0
            b.backing = 0.0
            traffic.append(b)
        out["traffic"] = traffic
        mail = craft.Flight("highwing", pos=(0.0, 160.0, 0.0), yaw=rng.uniform(0, 360), ground=self.ground,
                            wind=sea.wind(), airborne=True)
        mail.rig, mail.spin = procgen.Rig(procgen.build("aircraft/plane", "highwing", 5)), 0.0
        out["mail"] = mail
        yield 0.88, "Tuning the engines"
        for name in ("engine_prop", "engine_heli", "engine_outboard", "engine_boat", "amb_sea", "amb_wind",
                     "splash", "small_explosion", "ui_confirm"):
            procgen.sound(name)
        out["sky"] = procgen.Sky(sky, seed)
        out["clouds"] = clouds.Layer(420.0, 640.0, clouds.cover(sky), seed)
        out["water"] = procgen.Water(SEA * 2, SEA * 2, 0.0, seed=seed, tile=9.0)
        yield 1.0, "Ready"
        return out

    def begin(self, out):
        self.__dict__.update(out)
        self.fx = procgen.Effects()
        self.home = 0
        self.delivered, self.earned, self.time = 0, 0, 0.0
        self.job = None
        self.auto = False
        self.clean, self.helped = 0, False      # deliveries since the last mishap; the autopilot flew this one
        self.voices = {"sea": procgen.play("amb_sea", 0.35, loop=True),
                       "wind": procgen.play("amb_wind", 0.0, loop=True)}
        if self.resumed:
            self.__dict__.update({k: self.resumed[k] for k in ("home", "delivered", "earned", "clean")})
            self.resumed = None
        self.cast()
        self.board(self.kind)
        self.new_job()
        self.state = "play"

    def cast(self):
        """Who's on the radio: Saltreach Control, each island's harbour master, the boats and the mail
        plane, all in the islands' own tongue and over a handset (procibattle.voices.Barks)."""
        lang = voices.Language(self.seed, style="sing")
        self.radio.stop()
        self.radio.mode = RADIO_MODES[self.radio_mode]
        moods = {"stall": "scared", "mayday": "scared", "aground": "angry", "swamped": "scared"}
        self.control = voices.Barks(voices.voice_for("Saltreach Control", "woman"), lang, CONTROL, True, moods,
                                    self.seed)
        self.harbours = [voices.Barks(voices.voice_for(isl.name, "man" if k % 2 else "elder"), lang, HARBOUR,
                                      True, {}, self.seed + k) for k, isl in enumerate(self.islands)]
        kinds = {"fishing": "elder", "tug": "man", "motor_yacht": "woman", "mail": "woman"}
        self.chatter = {who: voices.Barks(voices.voice_for(who, kind), lang, {"chatter": CHATTER[who]}, True, {},
                                          self.seed) for who, kind in kinds.items()}
        self.chatter_t, self.called_in = 12.0, False

    def call(self, event, **words):
        """Control on the radio about event, with the job's {what}, {island} and {pay} to hand."""
        if self.job:
            words = dict({"what": self.job["what"], "island": self.islands[self.job["to"]].name,
                          "pay": self.job["pay"]}, **words)
        self.radio.say(self.control, event, "Control", answer=event in ("job", "paid"), **words)

    # ----------------------------------------------------------------- the world
    def ground(self, x, z):
        """What is under (x, z) for an aircraft: (height, is_water)."""
        h = self.land_height(x, z)
        for isl in self.islands:
            px, py, pz = isl.pad
            if abs(x - px) < 10 and abs(z - pz) < 10:
                return max(py, h), False
        return (0.0, True) if h <= 0.0 else (h, False)

    def land_height(self, x, z):
        """The land's height above the sea at (x, z) (negative: under water), for boats."""
        return max((isl.height(x, z) for isl in self.islands), default=-5.0)

    def board(self, kind, at=None):
        """Puts you in a craft at an island: on its pad, or on the water off its jetty."""
        self.kind = kind
        isl = self.islands[self.home if at is None else at]
        yaw = isl.dock[2]
        if kind in craft.AIRCRAFT:
            if craft.AIRCRAFT[kind]["lands_on"] == "water":
                pos = (isl.berth[0], 0.0, isl.berth[1])
            else:
                pos = isl.pad
            self.me = craft.Flight(kind, pos=pos, yaw=yaw, ground=self.ground, wind=self.sea.wind())
            self.me.lift = 0.0
            model = procgen.build("aircraft/plane" if kind in ("floatplane",) else "aircraft/helicopter", kind, 1)
        else:
            self.me = craft.Boat(kind, self.sea, pos=isl.berth, heading=yaw, land=self.land_height)
            model = procgen.build("boats/boat", kind, 1)
        self.rig = procgen.Rig(model)
        if self.cab is not None:
            self.cab.leave(self.cam)
        self.cab, self.ctl, self.glance = procgen.Cockpit(model), {}, 0.0
        self.spin, self.cam_eye, self.wreck_t = 0.0, None, None
        engine = (craft.AIRCRAFT.get(kind) or craft.BOATS[kind])["sound"]
        old = self.voices.pop("engine", None)
        if old is not None:
            old.stop()
        if engine:
            self.voices["engine"] = procgen.play(engine, 0.0, 0.6, loop=True)

    def new_job(self):
        rng = random.Random(f"job-{self.seed}-{self.delivered}")
        to = rng.choice([i for i in range(ISLANDS) if i != self.home])
        here, there = self.islands[self.home], self.islands[to]
        dist = math.hypot(there.ox - here.ox, there.oz - here.oz)
        self.job = {"to": to, "what": rng.choice(GOODS), "pay": int(20 + dist / 12)}
        self.say(f"Take {self.job['what']} to {there.name}", 4.0)
        self.called_in = False
        self.call("job")
        self.keep()

    def keep(self):
        """Saves the outing: you'd set off again from the island you were last at."""
        self.slot.write({k: getattr(self, k) for k in ("seed", "kind", "weather", "home", "delivered", "earned",
                                                       "clean")},
                        f"{CRAFT_NAMES[self.kind]}, {self.delivered} delivered, {self.earned} shells")

    def go_on(self):
        """Takes up the saved outing."""
        self.resumed = d = self.slot.read()
        if d:
            self.seed, self.kind, self.weather = d["seed"], d["kind"], d["weather"]
        self.start()

    def target(self):
        """Where the job ends for this craft: (x, y, z) and how close counts."""
        isl = self.islands[self.job["to"]]
        if self.kind in craft.AIRCRAFT and craft.AIRCRAFT[self.kind]["lands_on"] != "water":
            return isl.pad, 18.0
        x, z = isl.dock_end
        return (x, 0.0, z), (60.0 if self.kind in craft.AIRCRAFT else 30.0)

    def pos(self):
        me = self.me
        if isinstance(me, craft.Flight):
            return np.array(me.pos, dtype=float)
        return np.array([me.x, me.y, me.z])

    def heading(self):
        return self.me.yaw if isinstance(self.me, craft.Flight) else self.me.heading

    def say(self, text, seconds=3.0):
        self.msg, self.msg_t = text, seconds

    # ----------------------------------------------------------------- flying and steering
    def controls(self, dt):
        """Stick, throttle and pedals from the thumbs and the keys; AUTO flies or steers for the target."""
        sx, sy = stick.value
        sx += ("right" in keys) - ("left" in keys)
        sy += ("down" in keys) - ("up" in keys)
        pedal = (right_btn.held or "d" in keys) - (left_btn.held or "a" in keys)
        more = (up_btn.held or "w" in keys) - (down_btn.held or "s" in keys)
        if took("t") or auto_btn.pressed:
            self.auto = not self.auto
            self.say("AUTO: steering for " + self.islands[self.job["to"]].name if self.auto else "AUTO off", 2.0)
        if self.auto and (abs(sx) > 0.3 or abs(sy) > 0.3 or pedal):
            self.auto = False
            self.say("You have control", 1.5)
        me = self.me
        (tx, ty, tz), near = self.target()
        p = self.pos()
        to = bearing(tx - p[0], tz - p[2])
        dist = math.hypot(tx - p[0], tz - p[2])
        if isinstance(me, craft.Flight):
            if self.auto:
                if dist < near * 2.5 and me.state == "flying":   # nearly there: a human puts it down
                    self.auto = False
                    self.say("Nearly there: take her down", 2.5)
                else:
                    if me.state in ("parked", "rolling", "landed") and me.spec["lands_on"] == "water":
                        to = bearing(-p[0], -p[2])               # take off across the open lagoon
                    return craft.autopilot(me, 90.0 if me.cls == "heli" else 120.0, to)
            # craft keeps compass bearings (a right turn adds to them); on screen +x is to the left of +z,
            # so right on the stick or the pedals is a negative roll and yaw here
            if me.cls == "heli":
                me.lift = max(0.0, min(1.0, me.lift + more * 0.45 * dt))
                return {"pitch": -sy, "roll": -sx, "yaw": -pedal, "lift": me.lift, "throttle": me.lift}
            me.throttle = max(0.0, min(1.0, me.throttle + more * 0.6 * dt))
            # stick up (or the up arrow) lifts the nose: climbs, and lifts off at take-off speed
            pitch, roll = guarded(me, -sy, -sx)
            return {"throttle": me.throttle, "pitch": pitch, "roll": roll,
                    "yaw": -(pedal + (sx if me.state != "flying" else 0.0))}
        if self.auto:                                        # full ahead, easing off to stop at the jetty
            me.throttle = 0.0 if dist < near * 0.5 else min(1.0, 0.25 + dist / 100.0)
            return craft.helm(me, to, me.throttle)
        me.throttle = max(-0.5, min(1.0, me.throttle + more * 0.6 * dt))
        return {"throttle": me.throttle, "rudder": -max(-1.0, min(1.0, sx + pedal))}

    def step(self, dt):
        self.msg_t -= dt
        self.time += dt
        if took("c") or view_btn.pressed:
            self.view = (self.view + 1) % len(VIEWS)
            self.cam_eye = None
        if took("p") or took("escape") or pause_btn.pressed:
            self.state = "paused"
            return
        me = self.me
        self.helped = self.helped or self.auto
        if self.wreck_t is not None:                          # wrecked: a moment, then back at the last island
            self.wreck_t -= dt
            if self.wreck_t <= 0:
                self.board(self.kind)
                self.say(f"Back at {self.islands[self.home].name}", 2.5)
            self.fx.step(dt)
            return
        self.ctl = self.controls(dt)
        events = me.step(dt, **self.ctl)
        if (isinstance(me, craft.Flight) and me.spec["lands_on"] == "water" and me.state in ("rolling", "landed")
                and not self.ground(me.pos[0], me.pos[2])[1]):
            me.state = "crashed"                             # floats on the rocks
            events.append("crash")
        for e in events:
            self.event(e)
        self.traffic_step(dt)
        self.check_job()
        self.radio_step(dt)
        self.fx.step(dt)
        self.sounds()

    def radio_step(self, dt):
        """The radio: the harbour talking you in as you near it, and the boats and the mail plane now and then."""
        self.radio.update(dt)
        (tx, ty, tz), near = self.target()
        p = self.pos()
        if not self.called_in and math.hypot(tx - p[0], tz - p[2]) < near * 5 + 60:
            self.called_in = True
            isl = self.islands[self.job["to"]]
            way = ("water" if craft.AIRCRAFT[self.kind]["lands_on"] == "water" else "pad") \
                if self.kind in craft.AIRCRAFT else "jetty"
            self.radio.say(self.harbours[isl.k], way, isl.name + " harbour", answer=True, island=isl.name)
        self.chatter_t -= dt
        if self.chatter_t <= 0:  # someone chats, unless the radio's busy: then they try again in a moment
            who = random.choice(list(self.chatter))
            name = {"fishing": "Gull", "tug": "Stubborn", "motor_yacht": "Bluebell", "mail": "Mail plane"}[who]
            said = self.radio.say(self.chatter[who], "chatter", name)
            self.chatter_t = random.uniform(25.0, 45.0) if said else 3.0

    def event(self, e):
        p = self.pos()
        if e == "takeoff":
            self.say("Airborne", 1.5)
            self.call("takeoff")
        elif e == "touchdown":
            self.say("Down safely", 1.5)
            rumble.play("jolt")
            self.call("touchdown")
        elif e == "stall":
            self.say("STALL! Nose down", 2.0)
            rumble.play("strike")
            self.call("stall")
        elif e in ("crash", "ditched", "splash") and self.me.state in ("crashed", "ditched"):
            self.say("Crashed! Fishing you out...", 3.0)
            self.call("mayday")
            rumble.play("crash")
            self.clean = 0
            CUPS.unlock("swim")
            procgen.play("small_explosion" if e == "crash" else "splash", 0.8)
            self.fx.spawn("explosion" if e == "crash" else "splash", p + (0, 1, 0), 6.0)
            self.wreck_t, self.auto = 3.0, False
        elif e == "aground":
            self.say("Aground! Back her off (DOWN)", 2.5)
            self.call("aground")
            rumble.play("crash", 0.7)
            self.clean = 0
        elif e == "swamped":
            self.say("Swamped! Too rough for her", 3.0)
            self.call("swamped")
            rumble.play("jolt")
            self.clean = 0
            CUPS.unlock("swim")
            procgen.play("splash", 0.8)
            self.wreck_t, self.auto = 3.0, False
        elif e == "foiling":
            self.say("Up on the foils", 1.5)

    def check_job(self):
        me = self.me
        (tx, ty, tz), near = self.target()
        p = self.pos()
        close = math.hypot(tx - p[0], tz - p[2]) < near
        if isinstance(me, craft.Flight):
            done = close and me.state in ("parked", "landed", "rolling") and me.speed < 4.0
        else:
            done = close and abs(me.speed) < 2.5 and me.state not in ("swamped", "aground")
        if done:
            j = self.job
            self.delivered += 1
            self.earned += j["pay"]
            self.clean += 1
            CUPS.unlock("first")
            CUPS.best("round", self.delivered)
            CUPS.collect("crafts", self.kind)
            CUPS.best("dry", self.clean)
            CUPS.add("shells", j["pay"])
            if self.weather == "squally":
                CUPS.unlock("squall")
            if not self.helped:
                CUPS.unlock("hands")
            self.helped = False
            self.home = j["to"]
            self.auto = False
            procgen.play("ui_confirm", 0.7)
            self.say(f"Delivered {j['what']} to {self.islands[j['to']].name}: {j['pay']} shells", 3.0)
            self.call("paid")
            self.new_job()

    def traffic_step(self, dt):
        """The fishing boats and the tug ply between the islands; the mail plane circles."""
        for b in self.traffic:
            isl = self.islands[b.going]
            tx, tz = isl.berth
            if math.hypot(tx - b.x, tz - b.z) < 30:
                b.going = (b.going + 2) % ISLANDS
            if b.state == "aground":                         # back off and swing round, then carry on
                b.backing = 5.0
            if b.backing > 0:
                b.backing -= dt
                b.step(dt, throttle=-0.5, rudder=1.0)
            else:
                b.step(dt, **craft.helm(b, bearing(tx - b.x, tz - b.z), 0.7))
            b.spin = (b.spin + dt * 14.0) % (2 * math.pi)
        m = self.mail
        m.step(dt, **craft.autopilot(m, 160.0, (self.time * 4.0) % 360))
        m.spin = (m.spin + dt * 40.0) % (2 * math.pi)
        if m.state in ("crashed", "ditched"):                # it never should; if it does, it starts again
            self.mail = craft.Flight("highwing", pos=(0.0, 160.0, 0.0), ground=self.ground, wind=self.sea.wind(),
                                     airborne=True)
            self.mail.rig, self.mail.spin = m.rig, 0.0

    def stop_sounds(self):
        self.radio.stop()
        for v in self.voices.values():
            if v is not None:
                v.stop()
        self.voices = {}

    def sounds(self):
        me = self.me
        v = self.voices
        if isinstance(me, craft.Flight):
            power = me.lift if me.cls == "heli" else me.throttle
            speed = me.speed / me.spec["top"]
        else:
            power = abs(me.throttle)
            speed = abs(me.speed) / me.spec["top"]
        if v.get("engine") is not None:
            v["engine"].volume = 0.15 + 0.4 * power
            v["engine"].pitch = 0.7 + 0.5 * power + 0.2 * speed
        if v.get("wind") is not None:
            v["wind"].volume = min(0.5, 0.05 + speed * 0.4 + self.sea.state * 0.04)
        if v.get("sea") is not None:
            high = me.altitude if isinstance(me, craft.Flight) else 0.0
            v["sea"].volume = 0.4 * max(0.1, 1.0 - high / 120.0)

    # ----------------------------------------------------------------- drawing
    def craft_matrix(self, c, model):
        if isinstance(c, craft.Flight):
            x, y, z = c.pos
            if c.state in ("parked", "landed", "rolling", "ditched") and self.ground(x, z)[1]:
                y -= model.meta.get("waterline", 0.0)
            yaw, pitch, roll = c.yaw, c.pitch, c.roll
        else:
            x, y, z = c.x, c.y - model.meta.get("waterline", 0.0), c.z
            yaw, pitch, roll = c.heading, c.pitch, c.roll
        return procgen.yaw_matrix(x, y, z, yaw) @ scene.rotate_x(-pitch) @ scene.rotate_z(-roll)

    def joints(self, c, rig, spin, controls=None):
        """Propellers and rotors turning, the rudder and the sails following the helm and the wind."""
        meta = rig.model.meta
        j = {p: spin for p in meta.get("props", [])}
        j.update({p: spin * 0.6 for p in meta.get("rotors", [])})
        if isinstance(c, craft.Boat):
            j["rudder"] = j["motor"] = -c.rudder * 0.5
            side = 1.0 if c._wind_angle() < 0 else -1.0
            for s in meta.get("sails", []):
                j[s] = side * (0.25 + 0.6 * min(1.0, abs(c._wind_angle()) / 120.0))
        elif controls:
            j["rudder"] = -controls.get("yaw", 0.0) * 0.4
            j["elevator"] = -controls.get("pitch", 0.0) * 0.3
        return j

    def inside(self):
        """Seen from the craft's own seat (until it's a wreck)."""
        return VIEWS[self.view] == "cockpit" and self.wreck_t is None

    def dials(self):
        """What the cockpit shows. The compass counts right turns up; headings here count left ones."""
        me, c = self.me, self.ctl
        v = {"speed": abs(me.speed), "heading": -math.radians(self.heading()), "fuel": 0.7, "temp": 0.5,
             "pressure": 0.6, "spin": self.spin}
        if isinstance(me, craft.Flight):
            power = me.lift if me.cls == "heli" else me.throttle
            v.update(altitude=me.altitude, climb=float(me.vel[1]), pitch=math.radians(me.pitch),
                     roll=-math.radians(me.roll), roll_stick=-c.get("roll", 0.0), pitch_stick=c.get("pitch", 0.0),
                     pedals=-c.get("yaw", 0.0), throttle=power, collective=power, rpm=0.2 + 0.7 * power,
                     warn=me.state == "stalled")
        else:
            v.update(steer=-me.rudder, throttle=me.throttle, rpm=0.12 + 0.8 * abs(me.throttle), sail=me.sail,
                     wind=-math.radians(me._wind_angle()), warn=me.state == "aground")
        return v

    def camera(self, dt):
        if self.inside():                                      # Q and E look to the sides
            glance = (("e" in keys) - ("q" in keys)) * 1.2
            self.glance += (glance - self.glance) * min(1.0, dt * 6.0)
            model = self.rig.model
            high = self.cab.height + (model.meta.get("waterline", 0.0) if isinstance(self.me, craft.Boat) else 0.0)
            self.cab.seat(self.cam, self.craft_matrix(self.me, model), height=high, turn=self.glance)
            self.cam_eye = None
            return
        self.cab.leave(self.cam)
        p = self.pos()
        yaw = math.radians(self.heading())
        f = np.array([math.sin(yaw), 0.0, math.cos(yaw)])
        size = max(6.0, self.rig.model.meta.get("craft", {}).get("length", 8.0))
        back, high = {"chase": (2.2, 0.7), "far": (4.5, 1.6), "high": (3.0, 4.0)}.get(VIEWS[self.view], (2.2, 0.7))
        want = p - f * size * back + np.array([0.0, size * high + 2.0, 0.0])
        if self.cam_eye is None or float(np.linalg.norm(want - self.cam_eye)) > 150.0:
            self.cam_eye = want
        self.cam_eye = self.cam_eye + (want - self.cam_eye) * min(1.0, dt * 4.0)
        floor = max(0.0, self.land_height(self.cam_eye[0], self.cam_eye[2])) + 1.5
        self.cam_eye[1] = max(self.cam_eye[1], floor)
        self.cam.position = self.cam_eye
        self.cam.target = p + f * size + np.array([0.0, size * 0.25, 0.0])

    def draw_world(self, f, dt):
        r = procgen.renderer()
        self.camera(dt)
        self.sky.apply(r.lights)
        L = r.lights
        L.fog_near, L.fog_far = max(L.fog_near, 400.0), max(L.fog_far, 2400.0)
        self.clouds.step(dt)
        self.clouds.apply(L, self.cam.position)
        scene.clear(self.sky.clear_colour)
        r.begin(self.cam, f)
        self.sky.draw(r)
        self.water.draw(r, self.time)
        for isl in self.islands:
            isl.ground.draw(r, isl.matrix)
        self.harbour.draw(r)
        if self.trees is not None:
            self.trees.draw(r)
        for b in self.traffic:
            if float(np.linalg.norm(np.array([b.x, b.y, b.z]) - self.cam.position)) < 900:
                b.rig.draw(r, self.craft_matrix(b, b.rig.model), joints=self.joints(b, b.rig, b.spin))
        m = self.mail
        m.rig.draw(r, self.craft_matrix(m, m.rig.model), joints=self.joints(m, m.rig, m.spin))
        if self.wreck_t is None:
            power = getattr(self.me, "lift", 0.0) if getattr(self.me, "cls", "") == "heli" else self.me.throttle
            self.spin = (self.spin + dt * (6.0 + 50.0 * abs(power))) % (2 * math.pi)
            if not self.inside():
                self.rig.draw(r, self.craft_matrix(self.me, self.rig.model),
                              joints=self.joints(self.me, self.rig, self.spin))
        self.clouds.draw(r)
        self.fx.draw(r)
        if self.inside():
            self.cab.draw(r, self.dials())
        r.end()

    def hud(self, f):
        w, h = f.width, f.height
        dl = imgui.get_foreground_draw_list()
        white = imgui.color_u32(1, 1, 1, 0.95)
        me = self.me
        p = self.pos()
        (tx, ty, tz), near = self.target()
        dist = math.hypot(tx - p[0], tz - p[2])
        to = bearing(tx - p[0], tz - p[2])
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("status", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs)
        imgui.text(f"{CRAFT_NAMES[self.kind]}: {me.state}")
        knots = abs(me.speed) * 1.944
        if isinstance(me, craft.Flight):
            power = me.lift if me.cls == "heli" else me.throttle
            imgui.text(f"{knots:4.0f} kn   {me.altitude:5.0f} m up   {'collective' if me.cls == 'heli' else 'throttle'}"
                       f" {power * 100:3.0f}%")
        else:
            extra = f"   sail {me.sail * 100:3.0f}%" if me.spec["drive"] == "sail" else ""
            imgui.text(f"{knots:4.1f} kn   throttle {me.throttle * 100:4.0f}%{extra}")
        d = self.sea.describe()
        imgui.text(f"Sea {d['name']}, wind {d['wind_speed']:.0f} m/s from {d['wind_from']:.0f}")
        imgui.separator()
        imgui.text(f"Load: {self.job['what']} for {self.islands[self.job['to']].name}")
        imgui.text(f"{dist:5.0f} m, bearing {to:3.0f}    Delivered {self.delivered}   {self.earned} shells")
        if self.auto:
            imgui.text_colored((0.4, 1.0, 0.5, 1.0), "AUTO")
        imgui.end()
        # an arrow at the top pointing to the island, relative to the nose
        rel = math.radians(to - self.heading())
        cx, cy = w * 0.5, h * 0.09
        tip = (cx - math.sin(rel) * 26, cy - math.cos(rel) * 26)     # bearings grow to the left on screen
        dl.add_circle_filled((cx, cy), 32, imgui.color_u32(0, 0, 0, 0.35))
        dl.add_line((cx, cy), tip, imgui.color_u32(1, 0.85, 0.3, 1), 5)
        dl.add_circle_filled(tip, 6, imgui.color_u32(1, 0.85, 0.3, 1))
        # the chart: islands, traffic, you
        size = min(w, h) * 0.3
        ox, oy = w - size - 14, 14 + h * 0.15
        k = size / 1700.0
        dl.add_rect_filled((ox, oy), (ox + size, oy + size), imgui.color_u32(0.05, 0.15, 0.25, 0.55), 8)

        def at(x, z):
            return ox + size / 2 - x * k, oy + size / 2 - z * k      # as seen from above: +x on the left
        for isl in self.islands:
            col = imgui.color_u32(1, 0.85, 0.3, 1) if isl.k == self.job["to"] else imgui.color_u32(0.45, 0.7, 0.35, 1)
            dl.add_circle_filled(at(isl.ox, isl.oz), max(4.0, 70 * k), col)
        for b in self.traffic:
            dl.add_circle_filled(at(b.x, b.z), 3, imgui.color_u32(0.9, 0.9, 0.9, 0.9))
        dl.add_circle_filled(at(self.mail.pos[0], self.mail.pos[2]), 3, imgui.color_u32(0.9, 0.9, 0.9, 0.9))
        dl.add_circle_filled(at(p[0], p[2]), 5, imgui.color_u32(0.3, 0.85, 1, 1))
        if self.msg_t > 0:
            big_text(dl, (w * 0.5 - len(self.msg) * 6.5, h * 0.2), imgui.color_u32(1, 0.95, 0.6, 1), self.msg, 24)
        if not ctl.touch:                       # keyboard and mouse: no thumbs
            return
        for btn, label in ((up_btn, "UP"), (down_btn, "DOWN"), (left_btn, "<"), (right_btn, ">"),
                           (auto_btn, "AUTO"), (view_btn, "VIEW"), (pause_btn, "II")):
            x0, y0, x1, y1 = btn.rect()
            c = ((x0 + x1) / 2, (y0 + y1) / 2)
            lit = btn.held or (btn is auto_btn and self.auto)
            dl.add_circle_filled(c, min(x1 - x0, y1 - y0) * 0.4, imgui.color_u32(0.8, 0.8, 0.8, 0.45 if lit else 0.2))
            dl.add_text((c[0] - len(label) * 3.5, c[1] - 7), white, label)
        x0, y0, x1, y1 = stick.rect()
        cx, cy = stick.center or ((x0 + x1) / 2, y0 + (y1 - y0) * 0.6)
        sx, sy = stick.value
        dl.add_circle((cx, cy), stick.radius_px, imgui.color_u32(1, 1, 1, 0.25), 0, 3)
        dl.add_circle_filled((cx + sx * stick.radius_px, cy + sy * stick.radius_px), stick.radius_px * 0.35,
                             imgui.color_u32(1, 1, 1, 0.3))

    def menu(self, f):
        centred_window(f, "Saltreach Isles", 440)
        imgui.text_wrapped("Five islands, generated from the seed, and loads to carry between them. Put a "
                           "plane down on the water by a jetty, a helicopter on a pad, or bring a boat in to "
                           "the jetty's end.")
        i = CRAFTS.index(self.kind)
        _, i = imgui.combo("craft", i, [CRAFT_NAMES[c] for c in CRAFTS])
        self.kind = CRAFTS[i]
        spec = craft.AIRCRAFT.get(self.kind) or craft.BOATS[self.kind]
        imgui.text_wrapped(spec["about"])
        names = list(WEATHER)
        _, j = imgui.combo("weather", names.index(self.weather), names)
        self.weather = names[j]
        names = list(RADIO_MODES)
        _, j = imgui.combo("radio", names.index(self.radio_mode), names)
        self.radio_mode = names[j]
        _, self.seed = imgui.input_int("seed", self.seed)
        imgui.text_wrapped("Left thumb: stick or wheel. UP and DOWN: throttle (a helicopter's collective). "
                           "AUTO heads for the next island. Keys: arrows, W/S, A/D, T, C, P, "
                           "and Q/E to look aside in the cockpit.")
        controls.option(ctl)
        CUPS.menu()
        pick = saves.menu(self.slot, "Set off")
        if pick:
            self.go_on() if pick == "continue" else self.start()
        imgui.end()

    def paused(self, f):
        centred_window(f, "Paused", 320)
        imgui.text(f"Delivered {self.delivered}, {self.earned} shells")
        if imgui.button("Resume", (-1, 44)) or took("p") or took("escape"):
            self.state = "play"
        imgui.text("Change craft (at the last island):")
        for c in CRAFTS:
            if c != self.kind and imgui.button(CRAFT_NAMES[c], (-1, 34)):
                self.board(c)
                self.keep()
                self.state = "play"
        if imgui.button("Quit to the menu", (-1, 40)):
            self.stop_sounds()
            self.state = "menu"
        imgui.end()

    def draw(self, f):
        ctl.update(playing=self.state == "play")
        dt = min(f.dt, 0.05)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.05, 0.08, 0.12, 1), "Saltreach Isles")
                ctl.end_frame()
                return
            self.begin(self.loader.result)
        if self.state == "play":
            self.step(dt)
        playing = self.state in ("play", "paused")
        if playing:
            self.draw_world(f, dt if self.state == "play" else 0.0)
        else:
            scene.clear((0.05, 0.08, 0.12, 1))
        ui.new_frame(f)
        if self.state == "play":
            self.hud(f)
            self.radio.draw(f, (f.width * 0.42, f.height * 0.8), min(f.width * 0.5, 520))
        elif self.state == "paused":
            self.paused(f)
        elif self.state == "menu":
            self.menu(f)
        ui.render()
        ctl.end_frame()


def centred_window(f, title, width=360):
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((width, 0))
    imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                | imgui.WindowFlags_.no_resize)


game = Game()
gl.run(view, game.draw)
