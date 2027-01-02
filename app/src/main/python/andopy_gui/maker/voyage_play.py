"""Plays a planes and boats project (mode "voyage"): its trips in turn, among islands made from a seed.

    from andopy_gui.maker import voyage_play
    game = voyage_play.Voyages(project, view, ui)
    gl.run(view, game.frame)

The arrows (or the left thumb) are the stick: in a plane up lifts the nose and left and right bank and turn; in a
helicopter up tips it forward; in a boat left and right are the wheel. W and S (UP and DOWN) are the throttle, or a
helicopter's collective; A and D (the small arrows) the pedals. T (AUTO) steers for the next place, not on a course.
V changes the view (behind, far, high, and from the craft's own seat, where Q and E look aside), P pauses, Esc opens
the menu. A plane on floats or wheels lifts off with the stick up once it's fast enough.

Scripts may have these hooks, called with this Voyages (game.trip is the voyage.Trip: me, the craft; islands, gates,
people, rivals, clock): on_start(game), on_trip(game, trip) as each begins, on_delivered(game, load, island),
on_aboard(game, left) when somebody's picked up, on_gate(game, number), on_missed(game, number), on_place(game, place)
as you pass a rival or one passes you, on_takeoff(game), on_landing(game), on_wreck(game, how) ("crash", "ditched" or
"swamped"), on_trip_won(game, stars), on_lost(game), on_update(game, dt), on_won(game) once every trip is made, and
on_save(game) and on_load(game, data). game.say(text) puts up a line, game.flags is a dict that's saved.
"""

import math
import random

import numpy as np

from andopy_gui import clouds, imgui, procgen, rumble, scene, talk
from andopy_gui.maker import stages, voyage

VIEWS = ("chase", "far", "high", "cockpit")
BACK = {"chase": (2.2, 0.7), "far": (4.5, 1.6), "high": (3.0, 4.0)}       # in the craft's lengths: behind, above
SKY = ("day", "day", "day", "overcast", "overcast", "storm")               # by the sea's state, for "auto"
KNOTS = 1.944
COUNT_IN = 3.0                                          # seconds before a course's start
TRAFFIC = ("fishing", "tug", "motor_yacht")
SOUNDS = ("splash", "small_explosion", "ui_confirm", "start_beep", "start_go", "level_up", "fail")
CONTROL = {  # what the harbour office says over the radio ({load}, {island}, {n}, {place}, {who} filled in)
    "job": ["Hello, skipper. {load} for {island}, please.", "Next is {load}, bound for {island}.",
            "We've {load} waiting, for {island}. Safe trip."],
    "paid": ["{island} has it. Thank you, skipper!", "Signed for at {island}. Nicely done."],
    "search": ["We've {n} in the water. Look for the orange smoke.", "We've {n} adrift out there. Go and find them."],
    "aboard": ["Got one! {n} still out there.", "Well done. {n} to go."],
    "all": ["That's everybody. Bring them home to {island}.", "All aboard! {island} has blankets and soup ready."],
    "home": ["They're ashore, safe and well. Good work!", "Everyone home. That was well done."],
    "go": ["Go, go, go!", "And you're off! Good luck.", "Clear water ahead. Go!"],
    "missed": ["You went by the marks on that one.", "Missed the gate! Keep going."],
    "gain": ["You're up to number {place}!", "Good pass! Number {place} now."],
    "lose": ["{who} is past you. Number {place}.", "You've lost a place. Number {place}."],
    "last": ["Last gate ahead!", "One more gate!"],
    "finish": ["That's the finish! Number {place}.", "Home, in number {place}. What a run!"],
    "takeoff": ["We have you airborne. Safe flying.", "Airborne, we see you. Mind the wind."],
    "touchdown": ["Down safely. Nicely done.", "Touchdown, we see you."],
    "stall": ["Watch your airspeed! Nose down!", "You're stalling! Nose down, now!"],
    "wreck": ["Mayday heard! A boat's on the way!", "We see you in the water. Hold on!"],
    "aground": ["You're on the rocks! Back her off, gently.", "Aground? Ease her astern."],
    "near": ["{island} harbour, we see you. Come on in.", "{island} here. All clear for you."],
    "late": ["Time's up, skipper. Come on home.", "That's too late, I'm afraid."],
}
MOODS = {"stall": "scared", "wreck": "scared", "aground": "angry", "finish": "happy", "home": "happy", "go": "happy",
         "gain": "happy", "late": "sad"}
PRIORITY = {"job": 2, "paid": 2, "search": 3, "aboard": 2, "all": 3, "home": 5, "go": 3, "missed": 2, "gain": 1,
            "lose": 1, "last": 2, "finish": 5, "takeoff": 1, "touchdown": 1, "stall": 4, "wreck": 4, "aground": 3,
            "near": 2, "late": 5}


def model_of(kind, seed=0):
    """The model of a craft."""
    from procibattle.kits import aircraft
    asset = "boats/boat" if not voyage.is_air(kind) else \
        "aircraft/plane" if kind in aircraft.PLANES else "aircraft/helicopter"
    return procgen.build(asset, kind, seed)


class Ship:
    """Something else afloat or in the air: its craft (me), rig and spinning parts."""

    def __init__(self, me, rig):
        self.me, self.rig, self.spin, self.going, self.back = me, rig, 0.0, 0, 0.0


class World:
    """A trip's picture: the sea, the islands and all that's on them, the course, the craft."""

    def __init__(self, trip):
        self.trip, self.spec = trip, trip.spec
        self.view_k, self.eye, self.glance, self.t = 0, None, 0.0, 0.0
        self.controls, self.joggle = {}, 0.0
        spots = [(i.x, i.z) for i in trip.islands] + [g[:2] for g in trip.gates] + [trip.begin]
        spots += [(p["x"], p["z"]) for p in trip.people]
        lo, hi = [min(p[i] for p in spots) for i in (0, 1)], [max(p[i] for p in spots) for i in (0, 1)]
        self.centre = ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2)
        self.half = max(hi[0] - lo[0], hi[1] - lo[1]) / 2 + 150.0       # the chart's reach
        self.sight = min(12000.0, max(3000.0, 6.0 * voyage.spacing(trip.kind)))
        self.cam = scene.Camera(fov=65, near=0.5, far=self.sight)

    # ------------------------------------------------------------------ making it
    def build(self):
        """A generator for procgen.Loader; returns this World."""
        from procibattle import craft
        trip, spec, seed = self.trip, self.spec, int(self.spec["seed"])
        yield 0.02, "Painting the islands"
        procgen.texture("wilds")
        yield 0.08, "Painting the boats and planes"
        procgen.texture("ship")
        yield 0.16, "Fitting out your craft"
        self.rig = procgen.Rig(model_of(trip.kind, seed))
        try:
            self.cab = procgen.Cockpit(self.rig.model)
        except ValueError:                              # a canoe has none
            self.cab = None
        yield from self._islands(spec, seed)
        yield 0.74, "Setting out the course" if trip.gates else "Launching the fishing fleet"
        self.ring = self.buoys = None
        if trip.gates and trip.air:
            self.ring = procgen.Static(procgen.build("aircraft/airfield", "ring", 0, size=trip.size))
        elif trip.gates:
            self.buoys = [procgen.Static(procgen.build("boats/harbour", "channel_buoy", k)) for k in (0, 1)]
        self.rivals = {r.k: Ship(r.me, procgen.Rig(model_of(trip.kind, seed + 1 + r.k))) for r in trip.rivals}
        self.person = None
        if trip.people:
            procgen.texture("folk")
            people = [procgen.build("characters/modern", v, seed + k) for k, v in enumerate(("civilian", "worker"))]
            self.person = [procgen.Rig(m, clips=procgen.clips(m, ("idle", "tread"))) for m in people]
        self.traffic, self.mail = [], None
        if spec["traffic"] and len(trip.islands) > 1:
            yield 0.8, "Launching the fishing fleet"
            for k, kind in enumerate(TRAFFIC[:len(trip.islands) - 1]):
                isl = trip.islands[k + 1]               # (home's berth is yours)
                me = craft.Boat(kind, trip.sea, pos=self.mooring(isl), heading=isl.jetty[2], land=trip.land_height)
                s = Ship(me, procgen.Rig(model_of(kind, seed + k)))
                s.going = (k + 2) % len(trip.islands)
                self.traffic.append(s)
            if not trip.gates or not trip.air:          # (nothing gets in the way of a flown course)
                self.mail = Ship(self._mail(), procgen.Rig(model_of("highwing", seed + 5)))
        yield 0.86, "Tuning the engines"
        for name in SOUNDS + ("amb_sea", "amb_wind") + ((trip.about["sound"],) if trip.about["sound"] else ()):
            procgen.sound(name)
        yield 0.93, "Letting the wind up"
        wx = spec["weather"]
        self.weather = procgen.Weather(wx, seed) if wx != "none" else None
        look = spec["sky"]
        if look == "auto":
            look = (self.weather.preset["sky"] if self.weather is not None else None) or SKY[int(spec["sea"])]
        self.sky = procgen.Sky(look, seed)
        self.clouds = clouds.Layer(420.0, 640.0, clouds.cover(look), seed)
        wide = 2.0 * (self.half + self.sight)
        self.water = procgen.Water(wide, wide, 0.0, centre=self.centre, seed=seed, tile=9.0 if not trip.air else 14.0)
        self.fx, self.wake = procgen.Effects(), procgen.effect("wake")
        self.puff = 0.0                                 # each one adrift has let off a flare: orange smoke
        self.spin = 0.0
        yield 1.0, "Ready"
        return self

    def _islands(self, spec, seed):
        trip = self.trip
        rng = random.Random(f"voyage-trees-{seed}")
        jetty = procgen.build("boats/harbour", "jetty", 0, length=voyage.JETTY)
        pad = procgen.build("aircraft/airfield", "helipad", 0) if trip.base == "pad" else None
        strip = procgen.build("aircraft/airfield", "strip", 0, length=voyage.strip_length(trip.kind)) \
            if trip.islands[0].strip else None
        palms = [procgen.build("desert/tree", v, s) for v in ("date_palm", "fan_palm") for s in range(2)]
        built, trees, n = [], [], len(trip.islands)
        self.grounds = []
        for i in trip.islands:
            yield 0.2 + 0.52 * i.k / n, f"Raising {i.name}"
            self.grounds.append((procgen.Static(i.land.model(4, water=False)),
                                 scene.translate(i.x, -i.land.water, i.z)))
            jx, jz, yaw = i.jetty
            built.append((jetty, procgen.yaw_matrix(jx, 0.0, jz, yaw)))
            px, py, pz = i.pad
            if pad is not None:
                built.append((pad, procgen.yaw_matrix(px, py - 0.3, pz, yaw)))
            if strip is not None:
                built.append((strip, procgen.yaw_matrix(i.strip[0], voyage.STRIP_HIGH, i.strip[1], i.strip[2])))
                sock = procgen.build("aircraft/airfield", "windsock", 0)
                a = math.radians(i.strip[2] + 90.0)
                wx, wz = i.strip[0] + math.sin(a) * 19.0, i.strip[1] + math.cos(a) * 19.0
                built.append((sock, procgen.yaw_matrix(wx, voyage.STRIP_HIGH, wz, trip.sea.wind_from)))
            for x, y, z in i.land.scatter(16, "grass", 9.0, seed=i.k):
                wx, wz = i.x + x, i.z + z
                if pad is not None and math.hypot(wx - px, wz - pz) < 16 or math.hypot(wx - jx, wz - jz) < 8:
                    continue
                trees.append((palms[len(trees) % len(palms)],
                              procgen.yaw_matrix(wx, y - i.land.water - 0.2, wz, rng.uniform(0, 360))))
        first = trip.islands[0]                         # home has the lighthouse, on its seaward side
        a = math.radians(first.jetty[2] + 180.0 + 35.0)
        d = voyage.REACH
        while d > 4.0 and first.height(first.x + math.sin(a) * d, first.z + math.cos(a) * d) < 1.0:
            d -= 3.0
        lx, lz = first.x + math.sin(a) * d, first.z + math.cos(a) * d
        built.append((procgen.build("boats/harbour", "lighthouse", 0),
                      procgen.yaw_matrix(lx, max(0.0, first.height(lx, lz)) - 0.5, lz)))
        self.built = procgen.Static.merge(built)
        self.trees = procgen.Static.merge(trees) if trees else None

    @staticmethod
    def mooring(isl):
        """Where the other boats wait at an island: further out than the berth, and to one side."""
        fx, fz = voyage._ahead(isl.jetty[2])
        return isl.berth[0] + fx * 30.0 + fz * 45.0, isl.berth[1] + fz * 30.0 - fx * 45.0

    def _mail(self):
        from procibattle import craft
        x, z = self.trip.middle
        return craft.Flight("highwing", pos=(x, 160.0, z), ground=self.trip.ground, wind=self.trip.sea.wind(),
                            airborne=True)

    def smoke(self):
        """Another puff from each flare, blown along by the wind."""
        wx, wz = self.trip.sea.wind()
        for p in self.trip.people:
            if not p["aboard"]:
                for high in (1.0, 6.0, 13.0, 22.0):     # the higher, the bigger, and the further downwind
                    k = high * 0.09 + random.uniform(-0.2, 0.2)
                    self.fx.spawn("smoke", (p["x"] + wx * k + 1.5, high, p["z"] + wz * k), size=3.0 + high * 0.45,
                                  rise=4.0, speed=0.8, color=(5.0, 1.9, 0.35, 0.95))

    # ------------------------------------------------------------------ each frame
    def step(self, dt):
        """The boats and the mail plane go about their business; the wake, the smoke and the weather."""
        from procibattle import craft
        trip = self.trip
        self.t += dt
        for s in self.traffic:
            b, to = s.me, self.mooring(trip.islands[s.going])
            if math.hypot(to[0] - b.x, to[1] - b.z) < 30.0:
                s.going = (s.going + (1 if len(trip.islands) < 3 else 2)) % len(trip.islands)
            if b.state == "aground":                    # back off and swing round, then carry on
                s.back = 5.0
            if s.back > 0:
                s.back -= dt
                b.step(dt, throttle=-0.5, rudder=1.0)
            else:
                x, z = trip.way_round((b.x, b.z), to)
                b.step(dt, **craft.helm(b, voyage.bearing(x - b.x, z - b.z), 0.7))
            s.spin = (s.spin + dt * 14.0) % math.tau
        if self.mail is not None:
            m = self.mail.me
            m.step(dt, **craft.autopilot(m, 160.0, (self.t * 4.0) % 360))
            self.mail.spin = (self.mail.spin + dt * 40.0) % math.tau
            if m.state in ("crashed", "ditched"):       # it never should; if it does, it starts again
                self.mail.me = self._mail()
        for r in trip.rivals:
            s = self.rivals[r.k]
            s.me, s.spin = r.me, (s.spin + dt * self.turning(r.me)) % math.tau
        self.spin = (self.spin + dt * self.turning(trip.me)) % math.tau
        self.puff -= dt
        if self.puff <= 0:
            self.puff = 0.45
            self.smoke()
        self.joggle = max(0.0, self.joggle - dt * 1.6)
        self.fx.step(dt)
        if self.weather is not None:
            self.weather.step(dt, np.asarray(self.cam.position, dtype=np.float32))

    def turning(self, me):
        power = me.lift if getattr(me, "cls", "") in ("heli", "vtol") else me.throttle
        return 6.0 + 50.0 * abs(power)

    @property
    def inside(self):
        """Seen from the craft's own seat (until it's a wreck)."""
        return VIEWS[self.view_k] == "cockpit" and self.trip.wreck_t is None and self.cab is not None

    def next_view(self):
        self.view_k = (self.view_k + 1) % (len(VIEWS) if self.cab is not None else len(VIEWS) - 1)
        self.eye = None

    # ------------------------------------------------------------------ the picture
    def matrix(self, me, model):
        """Where a craft's model stands: floating at its waterline, leaning as it does."""
        deep = model.meta.get("waterline", 0.0)
        if hasattr(me, "pos"):
            x, y, z = me.pos
            if me.state in ("parked", "landed", "rolling", "ditched") and self.trip.ground(x, z)[1]:
                y -= deep
            yaw = me.yaw
        else:
            x, y, z, yaw = me.x, me.y - deep, me.z, me.heading
        return procgen.yaw_matrix(x, y, z, yaw) @ scene.rotate_x(-me.pitch) @ scene.rotate_z(-me.roll)

    @staticmethod
    def joints(me, model, spin, controls=None):
        """Propellers and rotors turning, the rudder and the sails following the helm and the wind."""
        meta = model.meta
        j = {p: spin for p in meta.get("props", [])}
        j.update({p: spin * 0.6 for p in meta.get("rotors", [])})
        if not hasattr(me, "pos"):
            j["rudder"] = j["motor"] = -me.rudder * 0.5
            off = me._wind_angle()
            for s in meta.get("sails", []):
                j[s] = (1.0 if off < 0 else -1.0) * (0.25 + 0.6 * min(1.0, abs(off) / 120.0))
        elif controls:
            j["rudder"] = -controls.get("yaw", 0.0) * 0.4
            j["elevator"] = -controls.get("pitch", 0.0) * 0.3
        return j

    def dials(self):
        """What the cockpit shows. Its compass counts right turns up; headings here count left ones."""
        t, me, c = self.trip, self.trip.me, self.controls
        v = {"speed": abs(me.speed), "heading": -math.radians(t.heading()), "fuel": 0.7, "temp": 0.5, "pressure": 0.6,
             "spin": self.spin}
        if t.air:
            power = me.lift if t.hovers else me.throttle
            v.update(altitude=me.altitude, climb=float(me.vel[1]), pitch=math.radians(me.pitch),
                     roll=-math.radians(me.roll), roll_stick=-c.get("roll", 0.0), pitch_stick=c.get("pitch", 0.0),
                     pedals=-c.get("yaw", 0.0), throttle=power, collective=power, rpm=0.2 + 0.7 * power,
                     warn=me.state == "stalled")
        else:
            v.update(steer=-me.rudder, throttle=me.throttle, rpm=0.12 + 0.8 * abs(me.throttle), sail=me.sail,
                     wind=-math.radians(me._wind_angle()), warn=me.state == "aground")
        return v

    def camera(self, dt, glance):
        t, model = self.trip, self.rig.model
        size = max(6.0, t.about["length"])
        if self.inside:
            self.glance += (glance * 1.2 - self.glance) * min(1.0, dt * 6.0)
            high = self.cab.height + (model.meta.get("waterline", 0.0) if not t.air else 0.0)
            self.cam.near = 0.5
            self.cab.seat(self.cam, self.matrix(t.me, model), height=high, turn=self.glance)
            self.eye = None
            return
        if self.cab is not None:
            self.cab.leave(self.cam)
        self.cam.near = min(3.0, 0.12 * size)
        p, yaw = np.array(t.pos(), dtype=float), math.radians(t.heading())
        f = np.array([math.sin(yaw), 0.0, math.cos(yaw)])
        back, high = BACK.get(VIEWS[self.view_k], BACK["chase"])
        want = p - f * size * back + np.array([0.0, size * high + 2.0, 0.0])
        lag = abs(t.me.speed) * 0.25                    # a fast craft pulls away, but only so far
        if self.eye is None or float(np.linalg.norm(want - self.eye)) > 150.0 + lag:
            self.eye = want
        k = min(1.0, dt * (4.0 + abs(t.me.speed) / size * 0.8))
        self.eye = self.eye + (want - self.eye) * k
        self.eye[1] = max(self.eye[1], max(0.0, t.land_height(self.eye[0], self.eye[2])) + 1.5)
        shake = self.joggle * size * 0.02 * math.sin(self.t * 45.0)
        self.cam.position = self.eye + (0.0, shake, 0.0)
        self.cam.target = p + f * size + np.array([0.0, size * 0.25, 0.0])

    def draw(self, f, dt, glance=0.0):
        t, r = self.trip, procgen.renderer()
        self.camera(dt, glance)
        self.sky.apply(r.lights)
        L = r.lights
        if self.weather is not None:                    # a walker's fog, let out for a sailor's distances
            self.weather.apply(L)
            L.fog_near, L.fog_far = max(L.fog_near * 6.0, 150.0), max(L.fog_far * 6.0, 1500.0)
        else:
            L.fog_near, L.fog_far = max(L.fog_near, 0.16 * self.sight), max(L.fog_far, 0.8 * self.sight)
        self.clouds.step(dt)
        self.clouds.apply(L, self.cam.position)
        scene.clear(self.sky.clear_colour)
        r.begin(self.cam, f)
        self.sky.draw(r)
        self.water.draw(r, self.t)
        for ground, m in self.grounds:
            ground.draw(r, m)
        self.built.draw(r)
        if self.trees is not None:
            self.trees.draw(r)
        self._course(r)
        eye = np.asarray(self.cam.position, dtype=float)
        for s in self.traffic + ([self.mail] if self.mail is not None else []) + list(self.rivals.values()):
            if float(np.linalg.norm(np.array(self._at(s.me)) - eye)) < 1500.0:
                s.rig.draw(r, self.matrix(s.me, s.rig.model), joints=self.joints(s.me, s.rig.model, s.spin))
        if self.person:
            for k, p in enumerate(t.people):
                if not p["aboard"]:
                    y = t.sea.height(p["x"], p["z"], self.t)
                    self.person[k % len(self.person)].draw(r, procgen.yaw_matrix(p["x"], y, p["z"], 70.0 * k),
                                                           clip="tread", time=self.t + k * 0.4)
        if t.wreck_t is None and not self.inside:
            self.rig.draw(r, self.matrix(t.me, self.rig.model),
                          joints=self.joints(t.me, self.rig.model, self.spin, self.controls))
        self._wakes(r)
        self.clouds.draw(r)
        self.fx.draw(r)
        if self.weather is not None:
            self.weather.draw(r)
        if self.inside:
            self.cab.draw(r, self.dials())
        r.end()

    @staticmethod
    def _at(me):
        return tuple(me.pos) if hasattr(me, "pos") else (me.x, me.y, me.z)

    def _course(self, r):
        """The rings, or the pairs of buoys, still to go through: the next one bright."""
        t = self.trip
        for k in range(t.gate, len(t.gates)):
            x, z, y = t.gates[k]
            on = k == t.gate
            if self.ring is not None:
                shade = 1.0 if on else 0.6
                self.ring.draw(r, procgen.yaw_matrix(x, y, z, t.ways[k]), tint=(shade, shade, shade, 1))
                continue
            fx, fz = voyage._ahead(t.ways[k])
            for side, buoy in zip((1.0, -1.0), self.buoys):     # red on the left as you go through, green on the right
                bx, bz = x + fz * side * t.size * 0.5, z - fx * side * t.size * 0.5
                tall = 1.6 if on else 1.0
                buoy.draw(r, procgen.yaw_matrix(bx, t.sea.height(bx, bz, self.t), bz, 0.0, tall),
                          tint=(1, 1, 1, 1) if on else (0.6, 0.6, 0.6, 1))

    def _wakes(self, r):
        """The V of foam behind each boat under way."""
        corners, colours = [], []
        mine = [self.trip.me] if self.trip.wreck_t is None else []
        for me in mine + [s.me for s in self.traffic] + [s.me for s in self.rivals.values()]:
            on = not hasattr(me, "pos") or \
                me.state in ("rolling", "landed") and self.trip.ground(me.pos[0], me.pos[2])[1]
            speed = abs(me.speed)
            if not on or speed < 1.5:
                continue
            x, y, z = self._at(me)
            yaw = me.yaw if hasattr(me, "pos") else me.heading
            (fx, fz), n = voyage._ahead(yaw), me.spec["length"]
            wide = 0.9 * me.spec.get("beam", 0.35 * n) + 0.12 * speed + 1.0
            front, back = 0.5 * n, -0.5 * n - min(5.0 * n, 1.4 * speed + n)
            y = max(0.12, self.trip.sea.height(x, z, self.t) * 0.5 + 0.1)
            left, right = (fz * wide, -fx * wide), (-fz * wide, fx * wide)
            corners.append([(x + fx * back + left[0], y, z + fz * back + left[1]),
                            (x + fx * back + right[0], y, z + fz * back + right[1]),
                            (x + fx * front + right[0], y, z + fz * front + right[1]),
                            (x + fx * front + left[0], y, z + fz * front + left[1])])
            colours.append((1, 1, 1, min(0.85, speed / 9.0)))
        if corners:
            r.quads(self.wake, corners, int(self.t * 12.0), colours)

    # ------------------------------------------------------------------ over the picture
    def chart(self, f, scale):
        """The islands, the course and everyone on it, from above: north (+z) up, +x to the left."""
        t = self.trip
        dl = imgui.get_foreground_draw_list()
        size = min(f.width, f.height) * 0.28
        ox, oy = f.width - size - 12, f.height * 0.15
        k = size / 2.0 / self.half
        dl.add_rect_filled((ox, oy), (ox + size, oy + size), imgui.color_u32(0.05, 0.15, 0.25, 0.55), 8)

        def at(x, z):
            px, py = ox + size / 2 - (x - self.centre[0]) * k, oy + size / 2 - (z - self.centre[1]) * k
            return min(ox + size - 4, max(ox + 4, px)), min(oy + size - 4, max(oy + 4, py))
        to, gold = t.bound_for(), imgui.color_u32(1, 0.85, 0.3, 1)
        for i in t.islands:
            dl.add_circle_filled(at(i.x, i.z), max(3.0 * scale, 70 * k),
                                 gold if i is to else imgui.color_u32(0.45, 0.7, 0.35, 1))
        for g in range(t.gate, len(t.gates)):
            here = at(*t.gates[g][:2])
            if g > t.gate:
                dl.add_line(at(*t.gates[g - 1][:2]), here, imgui.color_u32(1, 1, 1, 0.35), 1.5)
            dl.add_circle_filled(here, (4 if g == t.gate else 2.5) * scale, gold if g == t.gate else
                                 imgui.color_u32(1, 1, 1, 0.7))
        for p in t.people:
            if not p["aboard"]:
                dl.add_circle_filled(at(p["x"], p["z"]), 4 * scale, imgui.color_u32(1, 0.5, 0.15, 1))
        for s in self.traffic:
            dl.add_circle_filled(at(s.me.x, s.me.z), 2 * scale, imgui.color_u32(0.9, 0.9, 0.9, 0.7))
        for q in t.rivals:
            x, _, z = t.pos(q.me)
            dl.add_circle_filled(at(x, z), 3.5 * scale, imgui.color_u32(1.0, 0.4, 0.35, 1))
        x, _, z = t.pos()
        (cx, cy), (fx, fz) = at(x, z), voyage._ahead(t.heading())
        dx, dy, n = -fx, -fz, 7 * scale                 # which way the nose is, on the chart
        bx, by, s = cx - dx * n * 0.7, cy - dy * n * 0.7, 0.7 * n
        dl.add_triangle_filled((cx + dx * n, cy + dy * n), (bx - dy * s, by + dx * s), (bx + dy * s, by - dx * s),
                               imgui.color_u32(0.3, 0.85, 1, 1))

    def pointer(self, f, scale):
        """An arrow at the top towards what's next, and a mark over it when it's in sight."""
        t = self.trip
        (x, y, z), _ = t.target()
        px, _, pz = t.pos()
        d = math.hypot(x - px, z - pz)
        rel = math.radians(voyage.bearing(x - px, z - pz) - t.heading())
        dl, gold = imgui.get_foreground_draw_list(), imgui.color_u32(1, 0.85, 0.3, 1)
        cx, cy, n = f.width * 0.5, f.height * 0.09, 24 * scale
        tip = (cx - math.sin(rel) * n, cy - math.cos(rel) * n)      # (bearings grow to the left on the screen)
        dl.add_circle_filled((cx, cy), n * 1.25, imgui.color_u32(0, 0, 0, 0.35))
        dl.add_line((cx, cy), tip, gold, 5)
        dl.add_circle_filled(tip, 6, gold)
        far = f"{d:.0f} m" if d < 3000 else f"{d / 1000:.1f} km"
        w, h = imgui.calc_text_size(far)
        dl.add_rect_filled((cx - w / 2 - 6, cy + n * 1.35 - 2), (cx + w / 2 + 6, cy + n * 1.35 + h + 2),
                           imgui.color_u32(0, 0, 0, 0.4), 5)
        dl.add_text((cx - w / 2, cy + n * 1.35), imgui.color_u32(1, 1, 1, 0.95), far)
        if d > 2.0 * t.about["length"]:
            up = 0.0 if t.goal == "course" and t.air else 8.0 if t.people or t.gates else 14.0
            at = procgen.project(self.cam, f, (x, y + up, z))
            if at is not None and scene.sights(f, self.cam.fov).seen(*at):
                (ax, ay), s = at, 7 * scale
                dl.add_triangle_filled((ax - s, ay - 1.6 * s), (ax + s, ay - 1.6 * s), (ax, ay), gold)


class Voyages(stages.Stages):
    """A planes and boats game (see the module doc): frame(f) each frame, False once it stops."""

    KIND = "trip"
    PAD = {"rt": ("@up", "Throttle up"), "lt": ("@down", "Throttle down"), "lb": ("@left", "Left pedal"),
           "rb": ("@right", "Right pedal"), "x": ("@auto", "Autopilot"), "y": ("@view", "View"),
           "select": ("p", "Pause"), "start": ("Escape", "Menu")}
    BACK = (0.05, 0.08, 0.12, 1)

    def settings(self):
        return voyage.settings(self.project)

    def list(self):
        return self.st["trips"]

    def setup(self):
        self.up_btn = self.button((0.86, 0.46, 1.0, 0.66), "up")        # buttons first: they win over the stick
        self.down_btn = self.button((0.86, 0.68, 1.0, 0.88), "down")
        self.left_btn = self.button((0.62, 0.84, 0.73, 1.0), "left")
        self.right_btn = self.button((0.74, 0.84, 0.85, 1.0), "right")
        self.auto_btn = self.button((0.88, 0.0, 1.0, 0.13), "auto")
        self.view_btn = self.button((0.76, 0.0, 0.87, 0.13), "view")
        self.menu_btn = self.button((0.64, 0.0, 0.75, 0.13), "menu")
        self.hand = self.stick((0.0, 0.4, 0.45, 1.0), 80, "stick")
        self.trip = self.world = None
        self.radio, self.office = talk.Radio(gap=9.0, priority=PRIORITY), None
        self.voices, self.view_k, self.count, self.called, self.ended = {}, 0, 0.0, False, False

    # ------------------------------------------------------------------ making a trip
    def build(self):
        yield 0.0, "Finding the islands"
        return (yield from World(voyage.Trip(self.st, self.index)).build())

    def begin(self, made, state):
        from procibattle import voices
        self.stopped()
        self.world, self.trip = made, made.trip
        self.called, self.ended, self.count = False, False, 0.0
        if state is not None:
            self.trip.restore(state)
        elif self.trip.goal == "course":
            self.count = COUNT_IN + 0.5
        made.view_k = min(self.view_k, len(VIEWS) - (1 if made.cab is not None else 2))     # the last trip's view
        self.radio.mode = "speak" if self.st.get("radio", True) else "off"
        if self.office is None:
            s = int(self.st["seed"])
            self.office = voices.Barks(voices.voice("elder" if s % 3 == 0 else "woman" if s % 2 else "man", s),
                                       voices.Language(s, style="sing"), CONTROL, True, MOODS, s)
        self.voices = {"sea": self.loop("amb_sea", 0.35), "wind": self.loop("amb_wind", 0.0)}
        if self.trip.about["sound"]:
            self.voices["engine"] = self.loop(self.trip.about["sound"], 0.0, 0.6)

    @staticmethod
    def loop(name, volume, pitch=1.0):
        try:
            return procgen.play(name, volume, pitch, loop=True)
        except Exception:  # noqa: BLE001  no sound here
            return None

    def begun(self, spec):
        t = self.trip
        first = {"deliver": lambda: f"{spec['name']}: take {t.jobs[0]['what']} to {t.bound_for().name}.",
                 "course": lambda: f"{spec['name']}: " + (f"{len(t.rivals)} rivals, " if t.rivals else "") +
                 f"{len(t.gates)} {'rings' if t.air else 'gates'}.",
                 "rescue": lambda: f"{spec['name']}: {len(t.people)} people are adrift. Look for orange smoke."}
        self.opening(spec, first[t.goal]())
        self.scripts.call("on_trip", self, spec)
        if t.goal == "deliver":
            self.job()
        elif t.goal == "rescue":
            self.call("search", n=len(t.people))

    def stopped(self):
        for v in self.voices.values():
            if v is not None:
                v.stop()
        self.voices = {}
        self.radio.stop()

    @property
    def over(self):
        return self.trip is not None and self.trip.over is not None and self.ended

    def note(self):
        return f"{len(self.stars)} of {len(self.list())} trips made"

    def snapshot(self):
        return None if self.trip is None or self.trip.over else self.trip.snapshot()

    def fits(self, k, state):
        return state.get("key") == voyage.key(self.list()[k])

    # ------------------------------------------------------------------ at the controls
    def call(self, event, answer=True, rest=None, **words):
        """The harbour office on the radio about event."""
        self.radio.say(self.office, event, "Harbour office", answer, rest=rest, **words)

    def job(self):
        t = self.trip
        j = t.jobs[t.done]
        self.called = False
        self.call("job", load=j["what"], island=t.islands[j["to"]].name)

    @property
    def can_auto(self):
        return bool(self.st["autopilot"]) and self.trip.goal != "course"

    def controls(self, dt):
        k, t = self.keys, self.trip
        if k.tap("p"):
            self.paused = not self.paused
        if k.tap("v", "c") or self.view_btn.pressed:
            self.world.next_view()
            self.view_k = self.world.view_k
        if self.menu_btn.pressed:
            self.menu_open = True
        if self.can_auto and t.wreck_t is None and (k.tap("t") or self.auto_btn.pressed):
            t.auto = not t.auto
            self.say("AUTO: steering for the next place" if t.auto else "AUTO off: you have control", 2.0)

    def levers(self, dt):
        """The craft's controls, from the thumbs and the keys or from AUTO."""
        k, t = self.keys, self.trip
        sx, sy = self.hand.value
        sx, sy = sx + k.axis(("left",), ("right",)), k.axis(("down",), ("up",)) - sy
        pedal = k.axis(("a",), ("d",)) + self.right_btn.held - self.left_btn.held
        power = k.axis(("s",), ("w",)) + self.up_btn.held - self.down_btn.held
        if t.auto and (abs(sx) > 0.3 or abs(sy) > 0.3 or pedal):
            t.auto = False
            self.say("You have control", 1.5)
        if t.auto and t.wreck_t is None:
            out = t.autopilot(dt)
            t.me.throttle = out.get("throttle", t.me.throttle)      # so it carries on as AUTO leaves it
            if t.hovers:
                t.me.lift = out.get("lift", t.me.lift)
            return out
        return t.levers(dt, (sx, sy), pedal, power)

    def step(self, dt):
        t, w = self.trip, self.world
        if self.held:
            self.sounds(True)
            return
        if self.count > 0:
            was, self.count = self.count, self.count - dt
            if math.ceil(was) != math.ceil(self.count) and self.count > 0:
                self.play("start_beep", 0.6)
            elif self.count <= 0:
                self.play("start_go", 0.7)
                self.call("go")
                rumble.play("tap")
        else:
            w.controls = self.levers(dt)
            t.step(dt, w.controls)
            for what, d in self.trip.events:
                fn = getattr(self, "_on_" + what, None)
                if fn is not None:
                    fn(d)
            t.events.clear()
            self._near()
            self.scripts.call("on_update", self, dt)
            if t.over and not self.ended:
                self._end()
        w.step(dt)
        self.radio.update(dt)
        self.sounds(False)

    def _near(self):
        """The harbour hails you as you come in."""
        t = self.trip
        isl = t.bound_for()
        if isl is None or self.called:
            return
        px, _, pz = t.pos()
        if math.hypot(isl.berth[0] - px, isl.berth[1] - pz) < 120.0 + 5.0 * abs(t.me.speed):
            self.called = True
            self.call("near", island=isl.name)

    def _end(self):
        t = self.trip
        self.ended = True
        if self.world.inside:
            self.world.next_view()                      # seen from outside at the end
        if t.over == "won":
            n = t.stars()
            self.won(n)
            self.scripts.call("on_trip_won", self, n)
            self.play("level_up", 0.7)
            rumble.play("tap")
        else:
            self.scripts.call("on_lost", self)
            self.play("fail", 0.7)
        self.save()

    def sounds(self, still):
        t, v = self.trip, self.voices
        me = t.me
        power = me.lift if t.hovers else abs(me.throttle)
        speed = abs(me.speed) / t.about["top"]
        k = 0.0 if still or t.wreck_t is not None else 1.0
        if v.get("engine") is not None:
            v["engine"].volume = k * (0.15 + 0.4 * power)
            v["engine"].pitch = 0.7 + 0.5 * power + 0.2 * speed
        if v.get("wind") is not None:
            v["wind"].volume = k * min(0.5, 0.05 + speed * 0.35 + t.sea.state * 0.04)
        if v.get("sea") is not None:
            v["sea"].volume = (not still) * 0.4 * max(0.1, 1.0 - (me.altitude if t.air else 0.0) / 120.0)

    # what happens on the way
    def _on_delivered(self, d):
        self.happened("quest", "delivered")
        self.play("ui_confirm", 0.7)
        self.call("paid", island=d["to"])
        self.scripts.call("on_delivered", self, d["load"], d["to"])
        if d["left"]:
            j = self.trip.jobs[self.trip.done]
            self.say(f"{d['to']} has {d['load']}. Next: {j['what']} for {self.trip.bound_for().name}.", 5.0)
            self.job()
            self.save()

    def _on_aboard(self, d):
        self.happened("quest", "rescued")
        self.play("ui_confirm", 0.7)
        home = self.trip.islands[0].name
        self.say(f"Aboard! {d['left']} still out there." if d["left"] else f"That's everybody. Home to {home}!", 4.0)
        self.call("aboard" if d["left"] else "all", n=d["left"], island=home)
        self.scripts.call("on_aboard", self, d["left"])
        self.save()

    def _on_home(self, d):
        self.call("home")

    def _on_gate(self, d):
        self.happened("quest", "gate")
        self.play("ui_confirm", 0.6, 1.0 + 0.02 * d["gate"])
        rumble.play("tick")
        if d["left"] == 1:
            self.call("last")
        self.scripts.call("on_gate", self, d["gate"])

    def _on_missed(self, d):
        self.say(f"Missed gate {d['gate']}: {voyage.MISSED:.0f} seconds more", 2.5)
        self.call("missed", False)
        self.scripts.call("on_missed", self, d["gate"])

    def _on_finish(self, d):
        self.call("finish", place=d["place"])

    def _on_passed(self, d):
        self.call("gain", False, place=d["place"])
        self.scripts.call("on_place", self, d["place"])

    def _on_overtaken(self, d):
        t = self.trip
        near = min(t.rivals, key=lambda r: math.dist(t.pos(r.me), t.pos()))
        self.call("lose", False, place=d["place"], who=near.name)
        self.scripts.call("on_place", self, d["place"])

    def _on_takeoff(self, d):
        self.say("Airborne", 1.5)
        self.call("takeoff", False)
        self.scripts.call("on_takeoff", self)

    def _on_touchdown(self, d):
        self.say("Down safely", 1.5)
        rumble.play("jolt")
        if self.trip.base == "water":
            self.play("splash", 0.4)
        self.call("touchdown", False)
        self.scripts.call("on_landing", self)

    def _on_stall(self, d):
        self.say("STALL! Nose down", 2.0)
        rumble.play("strike")
        self.call("stall")

    def _on_aground(self, d):
        self.say("Aground! Back her off" + (" (DOWN)" if self.keys.touch else " (S)"), 2.5)
        self.call("aground")
        rumble.play("crash", 0.7)
        self.world.joggle = 0.6

    def _on_foiling(self, d):
        self.say("Up on the foils", 1.5)

    def _on_near(self, d):
        self.say("Nearly there: bring her in", 2.5)

    def _on_wreck(self, d):
        t = self.trip
        crash = d["how"] == "crash"
        self.say("Swamped! Too rough for her" if d["how"] == "swamped" else "Crashed! They're fishing you out...", 3.0)
        self.call("wreck")
        rumble.play("crash")
        self.play("small_explosion" if crash else "splash", 0.8)
        self.world.fx.spawn("explosion" if crash else "splash", np.array(t.pos()) + (0, 1, 0), 6.0)
        self.world.joggle = 1.0
        self.scripts.call("on_wreck", self, d["how"])

    def _on_back(self, d):
        t = self.trip
        self.world.eye = None
        self.say("Off you go again" if t.goal == "course" else f"Back at {t.islands[t.home].name}", 2.5)

    def _on_late(self, d):
        self.call("late")

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        self.world.draw(f, 0.0 if self.held else min(f.dt, 0.05), self.keys.axis(("q",), ("e",)))

    def goal_words(self):
        """The goal as it stands, a line or two."""
        t = self.trip
        if t.goal == "deliver":
            j = t.jobs[min(t.done, len(t.jobs) - 1)]
            return f"{j['what'].capitalize()} for {t.bound_for().name}\nDelivered {t.done} of {len(t.jobs)}"
        if t.goal == "rescue":
            left = len(t.people) - t.aboard
            return f"{left} still adrift" if left else f"Everyone's aboard: home to {t.islands[0].name}"
        place = f"   {t.standing} of {len(t.rivals) + 1}" if t.rivals else ""
        return f"Gate {min(t.gate + 1, len(t.gates))} of {len(t.gates)}{place}"

    def panel(self):
        """The words in the corner: the craft, the sea and the goal."""
        t, me = self.trip, self.trip.me
        imgui.text(f"{self.list()[self.index]['name']}   {stages.clock(t.clock, 1)}")
        knots, name = abs(me.speed) * KNOTS, "collective" if t.hovers else "throttle"
        if t.air:
            imgui.text(f"{knots:4.0f} kn   {me.altitude:4.0f} m up   {name} "
                       f"{(me.lift if t.hovers else me.throttle) * 100:3.0f}%")
        else:
            sail = f"   sail {me.sail * 100:.0f}%" if t.about["drive"] == "sail" else ""
            imgui.text(f"{knots:4.1f} kn   throttle {me.throttle * 100:3.0f}%{sail}")
        d = t.sea.describe()
        imgui.text_colored((0.8, 0.88, 0.95, 1.0), f"Sea {d['name']}, wind {d['wind_speed']:.0f} m/s")
        imgui.text(self.goal_words())
        limit = float(t.spec.get("time") or 0)
        if limit:
            left = limit - t.clock
            imgui.text_colored((1.0, 0.5, 0.4, 1.0) if left < 30 else (1.0, 1.0, 1.0, 1.0),
                               f"{stages.clock(left, 0)} left")
        if t.auto:
            imgui.text_colored((0.4, 1.0, 0.5, 1.0), "AUTO")

    def hud(self, f):
        t, keys, scale = self.trip, self.keys, self.pad.scale
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("##voyage", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs | imgui.WindowFlags_.no_saved_settings)
        self.panel()
        if not keys.touch and t.time < 25.0:
            if keys.pads.active:
                words = "   ".join(f"{k}: {what.lower()}" for k, what in keys.pads.help())
            else:
                words = "left/right steer  W/S throttle" if not t.air else \
                    f"arrows: stick  W/S {'up and down' if t.hovers else 'throttle'}  A/D pedals"
                words += "\nV view" + ("  T autopilot" if self.can_auto else "") + "  P pause"
            imgui.text_colored((0.8, 0.88, 0.95, 1.0), words)
        imgui.end()
        if not self.over:
            self.world.pointer(f, scale)
            self.world.chart(f, scale)
        self.radio.draw(f, (f.width * 0.44, f.height * 0.82), min(f.width * 0.34, 440 * scale))
        self.words(f, f.height * 0.2)
        shout = "Paused" if self.paused else str(math.ceil(self.count)) if 0 < self.count <= COUNT_IN else ""
        if shout:
            size = 34 * scale
            stages.big_text(imgui.get_foreground_draw_list(), (f.width / 2 - 0.28 * size * len(shout), f.height * 0.4),
                            imgui.color_u32(1, 1, 1, 0.95), shout, size)
        if keys.touch and not self.over and not self.menu_open:
            for btn, label in ((self.up_btn, "UP"), (self.down_btn, "DOWN"), (self.left_btn, "<"),
                               (self.right_btn, ">"), (self.view_btn, "VIEW"), (self.menu_btn, "MENU")):
                self.thumb(btn, label)
            if self.can_auto:
                self.thumb(self.auto_btn, "AUTO", (0.4, 1.0, 0.5) if t.auto else (1, 1, 1))
            self._stick()

    def _stick(self):
        dl = imgui.get_foreground_draw_list()
        x0, y0, x1, y1 = self.hand.rect()
        cx, cy = self.hand.center or ((x0 + x1) / 2, y0 + (y1 - y0) * 0.6)
        (sx, sy), n = self.hand.value, self.hand.radius_px
        dl.add_circle((cx, cy), n, imgui.color_u32(1, 1, 1, 0.25), 0, 3)
        dl.add_circle_filled((cx + sx * n, cy + sy * n), n * 0.35, imgui.color_u32(1, 1, 1, 0.3))

    def ending(self, f):
        t, won = self.trip, self.trip.over == "won"
        title = "Too late" if not won else "Across the line" if t.goal == "course" else \
            "All delivered" if t.goal == "deliver" else "Everyone's home"
        self.centred(f, title + "###end", 420)
        if won:
            stages.star_row(t.stars())
        else:
            imgui.text_wrapped("The time ran out. Full throttle on the long legs, and slow down only at the last.")
        if t.goal == "course" and t.rivals:
            homes = [("You", t.clock if won else None)] + [(r.name, r.done) for r in t.rivals]
            for i, (who, at) in enumerate(sorted(homes, key=lambda h: (h[1] is None, h[1] or 0.0))):
                line = f"{i + 1}   {who}   {stages.clock(at) if at is not None else 'still out there'}"
                imgui.text(line) if who == "You" else imgui.text_disabled(line)
        else:
            imgui.text(f"Time {stages.clock(t.clock)}" + (f", for three stars {stages.clock(t.par)}" if won else ""))
        if t.missed:
            imgui.text(f"Gates missed: {t.missed}")
        if won and t.stars() < 3:
            imgui.text_disabled("Three stars: " + ("first home, with no gate missed." if t.rivals else
                                                   "within the time, with no gate missed." if t.goal == "course" else
                                                   "within the time, and no mishaps."))
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a planes and boats project in a window of its own."""
    stages.play(Voyages, project, title)
