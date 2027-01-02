"""Plays a racing project (mode "racing"): its tracks in turn, against the same rivals all season.

    from andopy_gui.maker import racing_play
    game = racing_play.Racing(project, view, ui)
    gl.run(view, game.frame)

A flight round the track first (tap or press a key to skip it), five lights, then the race. Touch: steer with the
left thumb; GAS and BRAKE on the right (hold BRAKE when stopped to reverse), with DRIFT, the handbrake, above them;
VIEW changes the camera (chase, far, bumper, cockpit), RESET puts you back on the track. With a keyboard: arrows or
WASD, Space for the handbrake, C for the camera, Q and E to look aside in the cockpit, R to reset, P to pause, Esc for
the menu.

Scripts may have these hooks, called with this Racing (game.meet is the racing.Meet: me, racers, standings(),
laps, track; a car has pos, vel, speed, laps, place, name): on_start(game), on_track(game, track) as each race is
set up, on_go(game), on_lap(game, lap, seconds), on_place(game, place, was), on_hit(game, speed),
on_finish(game, place), on_update(game, dt), on_won(game) once every track is won, and on_save(game) and
on_load(game, data). game.say(text) puts up a line, game.flags is a dict of the script's own that's saved.
"""

import math

import numpy as np

from andopy_gui import ears, imgui, procgen, scene, talk
from andopy_gui.maker import racing, stages

VIEWS = ("chase", "far", "bumper", "cockpit")
SKY = {"circuit": "day", "street": "dusk", "oval": "dusk", "kart": "day", "rally": "overcast"}      # for "auto"
SOFT = ("dirt", "gravel", "lawn", "sand")
GEARS = 6
WHEELS = ("wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr")
PIT_WALL = {  # the race engineer on the team radio ({place}, {lap}, {time} and {who} filled in)
    "go": ["Lights out, go go go!", "Green light! Push now!", "Go! Clean start, clean start."],
    "gain": ["Nice move! P{place}.", "Up to P{place}!", "Good overtake. You're P{place}."],
    "lose": ["{who} got by. P{place} now.", "Lost a place, P{place}.", "Dropped to P{place}. Stay calm."],
    "lead": ["You're leading! Keep it clean.", "P1! Head down now."],
    "lap": ["Lap {lap}, {time}.", "That's lap {lap}. {time}.", "Lap {lap} done. Good pace."],
    "final": ["Final lap! Bring it home!", "Last lap, give it everything!"],
    "best": ["Fastest lap! Great job.", "That's the fastest lap of the race!"],
    "hit": ["Careful! Check the car.", "That was a big hit!", "Easy on the walls!"],
    "wrong": ["Wrong way! Turn around!", "You're going the wrong way!"],
    "finish": ["P{place}! Good race.", "Chequered flag. P{place}.", "That's P{place} at the flag."],
    "win": ["You won it! Fantastic driving!", "Victory! What a race!"],
}
PIT_MOODS = {"go": "happy", "gain": "happy", "lose": "sad", "lead": "happy", "best": "happy", "hit": "scared",
             "wrong": "angry", "win": "happy"}
PIT_PRIORITY = {"go": 3, "gain": 1, "lose": 1, "lead": 2, "lap": 2, "final": 3, "best": 3, "hit": 2, "wrong": 3,
                "finish": 5, "win": 5}


class Racing(stages.Stages):
    """A racing game (see the module doc): frame(f) each frame, False once it stops."""

    KIND = "track"
    PAD = {"rt": ("@gas", "Gas"), "lt": ("@brake", "Brake"), "a": ("@gas", ""), "b": ("@brake", ""),
           "y": ("@view", "View"), "x": ("@reset", "Reset"), "select": ("p", "Pause"), "start": ("@menu", "Menu"),
           "ls": ("space", "Handbrake"), "rs": ("space", "")}
    BACK = (0.05, 0.06, 0.08, 1)

    def settings(self):
        return racing.settings(self.project)

    def list(self):
        return self.st["tracks"]

    def setup(self):
        self.gas = self.button((0.80, 0.55, 1.0, 1.0), "gas")          # buttons first: they win over the stick
        self.stop_btn = self.button((0.60, 0.68, 0.79, 1.0), "brake")
        self.drift_btn = self.button((0.62, 0.45, 0.78, 0.66), "drift")     # (the handbrake)
        self.view_btn = self.button((0.89, 0.10, 1.0, 0.22), "view")
        self.reset_btn = self.button((0.78, 0.10, 0.88, 0.22), "reset")
        self.menu_btn = self.button((0.67, 0.10, 0.77, 0.22), "menu")
        self.steering = self.stick((0.0, 0.4, 0.45, 1.0), 80, "steer")
        self.touched = False
        self.on_touch(self._touch, None, None, name="racing")
        self.cam = scene.Camera(fov=68, near=0.2, far=900)
        self.season, self.races = {}, 0                # season: {track: {driver: points}}
        self.meet, self.view_k, self.wheel = None, 0, 0.0
        self.voices, self.intro, self.sky, self.weather = {}, None, None, None
        self.others = None                               # (their engines: an ears.Hums)
        self.radio, self.engineer = talk.Radio(gap=5.0, priority=PIT_PRIORITY), None
        self.pedals, self.hand = (0.0, 0.0, 0.0), 0.0

    def _touch(self, finger):
        self.touched = True

    # ------------------------------------------------------------------ making a race
    def build(self):
        spec, st = self.list()[self.index], self.st
        out = {}
        yield 0.0, "Painting the track's textures"
        procgen.texture("sports")
        yield 0.08, "Painting the trees"
        procgen.texture("wilds")
        yield 0.15, "Laying out the track"
        t = racing.track(spec)
        style, seed, params = racing.build_args(spec)
        yield 0.22, "Building the road, kerbs and barriers"
        out["road"] = procgen.Static(procgen.build("racing/track", style, seed, **params))
        yield 0.42, "Shaping the land"
        out["land"] = procgen.Static(procgen.build("racing/ground", style, seed, cell=12.0, margin=140.0, **params))
        placed, cache, start = [], {}, None
        places = t.scenery(seed)
        for k, p in enumerate(places):
            if k % 12 == 0:
                yield 0.55 + 0.25 * k / max(1, len(places)), "Building the stands, the pits and the trees"
            m = procgen.yaw_matrix(*p["pos"], math.degrees(p["yaw"]))
            if p["role"] == "start" and p["variant"] == "lights":
                start = ((p.get("params") or {}).get("span", 16.0), m)
                continue
            extra = p.get("params") or {}
            key = (p["asset"], p["variant"], p["seed"] % 3, tuple(sorted(extra.items())))
            if key not in cache:
                cache[key] = procgen.build(p["asset"], p["variant"], p["seed"] % 3, **extra)
            placed.append((cache[key], m))
        yield 0.82, "Baking the scenery"
        out["scenery"] = procgen.Static.merge(placed) if placed else None
        out["gantry"] = None
        if start is not None:
            out["gantry"] = ([procgen.Static(procgen.build("racing/gantry", "lights", 0, span=start[0], lit=k))
                              for k in range(6)], start[1])
        yield 0.88, "Building the cars"
        if self.together:
            p = self.party
            meet = racing.Meet(st, self.index, self.deal["seed"], list(p.names.items()), p.me, p.hosting)
        else:
            meet = racing.Meet(st, self.index, seed=self.races * 7 + int(spec["seed"]))
        rigs = []
        for r in meet.racers:
            d = meet.info[id(r)]
            rigs.append(procgen.Rig(procgen.build("racing/car", meet.kind, 0, paint=d["paint"], number=d["number"])))
        out["meet"], out["rigs"] = meet, rigs
        yield 0.93, "Fitting the cockpit"
        out["cab"] = procgen.Cockpit(rigs[meet.racers.index(meet.me)].model)
        yield 0.95, "Choosing the weather"
        wx = spec["weather"]
        out["weather"] = procgen.Weather(wx, seed, box=(70.0, 26.0, 70.0), limit=600) if wx != "none" else None
        look = spec["sky"]
        if look == "auto":
            look = (out["weather"].preset["sky"] if out["weather"] is not None else None) or SKY[style]
        out["sky"] = procgen.Sky(look, seed)
        yield 0.97, "Tuning the engines"
        for name in ("engine_race", "tyre_squeal", "car_crash", "start_beep", "start_go", "crowd_cheer", "amb_crowd"):
            procgen.sound(name)
        yield 1.0, "Ready"
        return out

    def begin(self, made, state):
        from procibattle import cutscene, voices
        self.stopped()
        self.__dict__.update(made)
        self.revs, self.gear, self.glance = 0.15, 1, 0.0
        meet, spec = self.meet, self.list()[self.index]
        self.races += 1
        for r in meet.racers:
            r.spin, r.smoke_t = 0.0, 0.0
        self.fx = procgen.Effects()
        self.marks = procgen.Decals(["tyre_tracks", "dirt"], seed=int(spec["seed"]), limit=240)
        self.cam_eye, self.wheel, self.touched = None, 0.0, False
        t = meet.track
        self.map_pts = [t.map_xy(p, 200) for p in t.xz[::max(1, t.n // 160)]]
        self.intro = None
        laps = f"{meet.laps} lap" + ("" if meet.laps == 1 else "s")
        self.about = f"{spec['name']}: {t.length / 1000:.2f} km, {laps}"
        self.sent = -1.0
        if not self.editor and not self.together:               # the flyover first, then the lights
            self.intro = procgen.Cutscene(cutscene.track_intro(t, int(spec["seed"]), self.about), sounds=False)
        self.voices = {"engine": self._loop("engine_race", 0.6), "squeal": self._loop("tyre_squeal", 1.0)}
        self.others = ears.Hums(self.cam, reach=80.0, most=3)
        if spec["style"] in ("circuit", "street", "oval"):
            self.voices["crowd"] = self._loop("amb_crowd", 1.0, 0.25)
        self.radio.mode = "speak" if self.st.get("engineer", True) else "off"
        if self.engineer is None:                               # the same engineer race after race
            s = int(self.st["seed"])
            self.engineer = voices.Barks(voices.voice("woman" if s % 2 else "man", s),
                                         voices.Language(s, style="bright"), PIT_WALL, True, PIT_MOODS, s)

    @staticmethod
    def _loop(name, pitch, volume=0.0, **kw):
        try:
            return procgen.play(name, volume, pitch, loop=True, **kw)
        except Exception:  # noqa: BLE001  no sound here
            return None

    def begun(self, spec):
        self.opening(spec, self.about)
        self.scripts.call("on_track", self, spec)

    def stopped(self):
        for v in self.voices.values():
            if v is not None:
                v.stop()
        self.voices = {}
        if self.others is not None:
            self.others.stop()
        self.radio.stop()

    @property
    def over(self):
        return self.meet is not None and self.meet.over is not None

    @property
    def held(self):
        return super().held or self.intro is not None

    # ------------------------------------------------------------------ with friends
    def party_go(self):
        self.play("start_beep", 0.5)

    def party_out(self, why):
        super().party_out(why)
        self.new_game()

    def party_heard(self, who, msg):
        if self.state == "play" and "cars" in msg:
            self.meet.heard(who, msg["cars"], msg["t"])

    def party_left(self, who):
        for old, car in self.meet.take_over(who, self.party.hosting) if self.meet is not None else ():
            car.spin, car.smoke_t = old.spin, 0.0
        self.say(f"{self.party.names[who]} has left" + (". A computer drives on." if not self.over else ""), 4.0)

    def _drive(self, dt):
        """The meeting's time, with friends: the party's clock, however fast the frames come."""
        m, pedals = self.meet, (0.0, 0.0, self.wheel) if self.menu_open else self.pedals
        behind = self.party.time() - m.time
        if behind > 1.0:                                        # (the program stood still for a while)
            m.time += behind - 1.0
            m.race.time += (behind - 1.0) if m.started else 0.0
            behind = 1.0
        while behind > 0.0 and not m.over:
            m.step(min(behind, 1 / 30), *pedals, 0.0 if self.menu_open else self.hand)
            behind -= 1 / 30
        if m.started and m.race.time - self.sent > 1 / 15:
            self.sent = m.race.time
            self.party.say({"cars": m.report(), "t": round(self.sent, 3)}, key="cars")

    # ------------------------------------------------------------------ the season, saved
    def note(self):
        return f"{len(self.stars)} of {len(self.list())} tracks won"

    def keep(self):
        return {"season": self.season, "races": self.races}

    def kept(self, d):
        self.season, self.races = d.get("season") or {}, int(d.get("races") or 0)

    def new_game(self):
        self.season, self.races = {}, 0

    def table(self):
        """The season so far: [(driver, points)] over the tracks there still are."""
        names = {t["name"] for t in self.list()}
        return racing.season_table({k: v for k, v in self.season.items() if k in names})

    # ------------------------------------------------------------------ driving
    def pit(self, event, answer=False, rest=None, **words):
        """The race engineer says something on the team radio."""
        self.radio.say(self.engineer, event, "Pit wall", answer, rest=rest, **words)

    def controls(self, dt):
        k = self.keys
        if self.intro is not None:
            if self.touched or k.tapped or k.tap(1) or k.pads.pressed:
                self.intro.skip()
            self.touched = False
            return
        if k.tap("p"):
            self.paused = not self.paused
        if k.tap("c") or self.view_btn.pressed:
            self.view_k = (self.view_k + 1) % len(VIEWS)
            self.cab.leave(self.cam)
        if self.menu_btn.pressed:
            self.menu_open = True
        if (k.tap("r") or self.reset_btn.pressed) and self.meet.started:
            self.meet.reset()
            self.say("Back on the track", 2.0)
        want = self.steering.value[0] + k.axis(("a", "left"), ("d", "right"))
        want = max(-1.0, min(1.0, want))
        rate = (5.0 if want else 7.0) * dt
        self.wheel += max(-rate, min(rate, want - self.wheel))
        if VIEWS[self.view_k] == "cockpit":                     # (a headset's player has it in their hands)
            self.wheel = self.cab.by_hand(self.view).get("steer", self.wheel)
        self.pedals = (1.0 if k.down("w", "up") else self.gas.amount,
                       1.0 if k.down("s", "down") else self.stop_btn.amount, self.wheel)
        self.hand = float(k.down("space") or self.drift_btn.held)

    def step(self, dt):
        if self.intro is not None and self.intro.done:
            self.intro, self.cam.fov = None, 68
            self.cam.up = np.array((0.0, 1.0, 0.0), np.float32)      # (it may have been leaning)
            self.cam.rides = False
            self.touched = False
        m = self.meet
        if not self.held:
            if self.together:
                self._drive(dt)
            else:
                m.step(dt, *self.pedals, self.hand)
            for r, rig in zip(m.racers, self.rigs):
                r.spin = (r.spin + float(r.forward @ r.vel) / max(0.25, rig.model.meta["wheel_radius"]) * dt) % math.tau
                self._tyres(r, dt)
            events, m.events = m.events, []
            for what, d in events:
                getattr(self, "_on_" + what)(d)
            self.fx.step(dt)
            self.radio.update(dt)
            self.scripts.call("on_update", self, dt)
            if m.over and not getattr(m, "counted", False):
                m.counted = True
                self._ended()
        if self.weather is not None:
            self.weather.step(dt, np.asarray(self.cam.position, dtype=np.float32))
        self._engines(dt)

    def _tyres(self, r, dt):
        """Smoke, dust and skid marks from sliding tyres."""
        r.smoke_t -= dt
        dirt = r.on in SOFT
        if r.smoke_t > 0 or not ((r.slip > 4.5 and r.speed > 6) or (dirt and r.speed > 9)):
            return
        r.smoke_t = 0.09
        f = r.forward
        back = r.pos - np.array([f[0], 0.0, f[1]]) * r.spec["half_l"] * 0.8
        if dirt:
            self.fx.spawn("dust", back + (0, 0.3, 0), 1.6 + r.speed * 0.03, color=(0.62, 0.5, 0.36, 0.7))
            if r.slip > 3:
                self.marks.add("dirt", back[0], back[2], back[1] + 0.03, size=1.2)
        else:
            self.fx.spawn("smoke", back + (0, 0.3, 0), 1.2, color=(0.85, 0.85, 0.88, 0.55))
            self.marks.add("tyre_tracks", back[0], back[2], back[1] + 0.03, size=1.4, yaw=-math.degrees(r.yaw))

    def _engines(self, dt):
        """The loops' volume and pitch, by speed, gear and slide."""
        me, v = self.meet.me, self.voices
        quiet = self.held or self.over
        frac = min(1.0, me.speed / me.spec["vmax"])
        gear = min(GEARS - 1, int(frac * GEARS * 0.999))
        rev = frac * GEARS - gear                              # 0..1 through each gear
        if not self.meet.started:
            rev, gear = 0.15 + 0.7 * self.pedals[0], 0
        self.revs, self.gear = rev, gear + 1
        if v.get("engine") is not None:
            v["engine"].pitch = 0.55 + rev * 0.75 + gear * 0.06
            v["engine"].volume = 0.0 if quiet else 0.25 + 0.3 * self.pedals[0]
        if v.get("squeal") is not None:
            on = not quiet and me.on not in SOFT
            v["squeal"].volume = min(0.6, max(0.0, (me.slip - 3.0) / 8.0)) if on else 0.0
        self.others.update(() if quiet else [
            (id(r), "engine_race", r, 0.4, 0.6 + 0.9 * min(1.0, r.speed / r.spec["vmax"]))
            for r in self.meet.racers if r is not me], dt)

    # ---- what happened
    def _on_lamp(self, d):
        self.play("start_beep", 0.7)

    def _on_go(self, d):
        self.play("start_go", 0.8)
        self.say("GO!", 1.5)
        self.pit("go", True)
        self.scripts.call("on_go", self)

    def _on_lap(self, d):
        time = stages.clock(d["time"])
        if d["left"] > 0:
            self.say(f"Lap {d['lap']}: {time}" + ("   Final lap!" if d["left"] == 1 else ""))
            self.pit("final", True) if d["left"] == 1 else self.pit("lap", lap=d["lap"], time=time)
        self.scripts.call("on_lap", self, d["lap"], d["time"])

    def _on_best(self, d):
        if self.meet.me.laps > 1:                               # the first lap is always the best yet
            self.say(f"Fastest lap! {stages.clock(d['time'])}")
            self.pit("best", rest=20.0)

    def _on_sector(self, d):
        pass

    def _on_place(self, d):
        if d["place"] == 1:
            self.pit("lead", rest=20.0)
        elif d["place"] < d["was"]:
            self.pit("gain", rest=4.0, place=d["place"])
        else:
            self.pit("lose", rest=4.0, place=d["place"], who=d["ahead"] or "Someone")
        self.scripts.call("on_place", self, d["place"], d["was"])

    def _on_hit(self, d):
        r = d["car"]
        self.play("car_crash", min(1.0, d["speed"] / 18.0), at=r.pos, camera=self.cam, reach=90.0, gap=0.1)
        self.fx.spawn("sparks", r.pos + (0, 0.6, 0), 0.9)
        if d["mine"]:
            self.rumble("crash", min(1.0, 0.3 + d["speed"] / 18.0))
            if d["speed"] > 8.0:
                self.pit("hit", rest=10.0)
            self.scripts.call("on_hit", self, d["speed"])

    def _on_wrong_way(self, d):
        self.say("Wrong way! " + self.keys.prompt("@reset", "R" if self.keys.mouse else "RESET") + " puts you back")
        self.pit("wrong", rest=8.0)

    def _on_rival_finish(self, d):
        pass

    def _on_finish(self, d):
        self.say(f"Finished P{d['place']}!", 5.0)
        self.pit("win" if d["place"] == 1 else "finish", True, place=d["place"])
        self.play("crowd_cheer", 0.8)
        if d["place"] == 1:
            self.happened("quest", "first place")
        self.scripts.call("on_finish", self, d["place"])

    def _ended(self):
        """The race is over: the season's points, and the next track if you did well enough."""
        m = self.meet
        self.season[self.list()[self.index]["name"]] = m.points()
        if m.over == "won":
            self.won(m.stars())
        self.save()

    # ------------------------------------------------------------------ drawing
    def look(self, f):
        if self.intro is not None:
            return
        me, dt = self.meet.me, min(f.dt, 0.05)
        d = np.array([math.sin(me.yaw), 0.0, math.cos(me.yaw)])
        mode = VIEWS[self.view_k]
        if mode == "bumper":
            eye = me.pos + d * (me.spec["half_l"] + 0.2) + (0, 0.95, 0)
            self.cam.position, self.cam.target = eye, eye + d * 12.0 + (0, -0.6, 0)
            self.cam_eye = None
            return
        if mode == "cockpit":                                   # Q and E glance to the sides
            glance = self.keys.axis(("q",), ("e",)) * 1.2
            self.glance += (glance - self.glance) * min(1.0, dt * 9.0)
            self.cab.seat(self.cam, self._place(me), turn=self.glance)
            self.cam_eye = None
            return
        back, high = (7.5, 2.6) if mode == "chase" else (13.0, 5.0)
        want = me.pos - d * back + (0, high, 0)
        if self.cam_eye is None:
            self.cam_eye = want
        self.cam_eye = self.cam_eye + (want - self.cam_eye) * min(1.0, dt * 6.0)
        floor = self.meet.track.ground([(self.cam_eye[0], self.cam_eye[2])])[0] + 1.0
        self.cam_eye[1] = max(self.cam_eye[1], floor, me.pos[1] + 1.0)
        self.cam.position = self.cam_eye
        self.cam.target = me.pos + d * 5.0 + (0, 1.1, 0)

    @staticmethod
    def _place(car):
        pitch, roll = car.pitch_roll()
        return (procgen.yaw_matrix(*car.pos, math.degrees(car.yaw)) @ scene.rotate_x(math.degrees(pitch))
                @ scene.rotate_z(math.degrees(roll)))

    def draw_world(self, f):
        r, m = procgen.renderer(), self.meet
        wide = self.intro is not None                          # the flyover sees the whole track
        inside = VIEWS[self.view_k] == "cockpit" and not wide
        if wide:
            self.intro.update(self.cam, 0.0 if self.menu_open else min(f.dt, 0.05))
        self.cam.far = 2600.0 if wide else 900.0
        L = r.lights
        self.sky.apply(L)
        if self.weather is not None and not wide:
            self.weather.apply(L)
        else:
            L.fog_near, L.fog_far = max(L.fog_near, 160.0), max(L.fog_far, 2200.0 if wide else 650.0)
        scene.clear(self.sky.clear_colour)
        r.begin(self.cam, f)
        self.sky.draw(r)
        self.land.draw(r)
        self.road.draw(r)
        if self.scenery is not None:
            self.scenery.draw(r)
        if self.gantry is not None:
            statics, at = self.gantry
            statics[m.lights].draw(r, at)
        self.marks.draw(r)
        for car, rig in zip(m.racers, self.rigs):
            if car is m.me and not wide and VIEWS[self.view_k] in ("bumper", "cockpit"):
                continue
            if float(np.linalg.norm(car.pos - self.cam.position)) > 400:
                continue
            rig.draw(r, self._place(car), joints={w: car.spin for w in WHEELS},
                     turn={"wheel_fl": -car.wheel, "wheel_fr": -car.wheel})
        self.fx.draw(r)
        if self.weather is not None and not wide:
            self.weather.draw(r)
        if inside:
            me = m.me
            self.cab.draw(r, speed=me.speed, rpm=0.12 + 0.85 * self.revs, gear=self.gear, steer=me.steer,
                          throttle=me.throttle, brake=me.brake, fuel=0.8 - 0.1 * me.laps, temp=0.5, pressure=0.6,
                          warn=me.wrong > 0.5)
        r.end()

    def hud(self, f):
        if self.intro is not None:
            self.intro.overlay(f)
            return
        m, me, k = self.meet, self.meet.me, self.pad.scale
        w, h = f.width, f.height
        dl = imgui.get_background_draw_list()
        white = imgui.color_u32(1, 1, 1, 0.95)
        # the minimap, every car on it
        s = min(w, h) * 0.3 / 200.0
        ox, oy = w - 200 * s - 14, h * 0.24
        dl.add_rect_filled((ox - 6, oy - 6), (ox + 200 * s + 6, oy + 200 * s + 6), imgui.color_u32(0, 0, 0, 0.35), 8)
        pts = [(ox + x * s, oy + y * s) for x, y in self.map_pts]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            dl.add_line(a, b, imgui.color_u32(0.92, 0.92, 0.92, 0.9), max(2.0, 3 * s))
        dl.add_circle_filled(pts[0], 4, imgui.color_u32(1, 0.2, 0.2, 1))
        for car in m.racers:
            x, y = m.track.map_xy((car.pos[0], car.pos[2]), 200)
            mine = car is me
            dl.add_circle_filled((ox + x * s, oy + y * s), (6 if mine else 4) * k,
                                 imgui.color_u32(0.3, 0.85, 1, 1) if mine else imgui.color_u32(1, 0.75, 0.2, 1))
        # place, lap, times
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("##race", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs | imgui.WindowFlags_.no_saved_settings)
        imgui.text(f"P{me.place}/{len(m.racers)}    Lap {min(m.laps, me.laps + 1)}/{m.laps}")
        running = m.started and me.finished is None
        imgui.text(f"Time  {stages.clock(m.race.time - me.lap_start if running else me.last_lap or 0.0)}")
        imgui.text(f"Last  {stages.clock(me.last_lap)}")
        imgui.text(f"Best  {stages.clock(me.best_lap)}")
        imgui.separator()
        for car in m.standings()[:8]:
            imgui.text_colored((0.4, 0.9, 1.0, 1.0) if car is me else (0.9, 0.9, 0.9, 1.0), f"{car.place}. {car.name}")
        imgui.end()
        stages.big_text(dl, (w * 0.5 - 60 * k, h - 74 * k), white, f"{me.speed * 3.6:3.0f}", 48 * k)
        dl.add_text((w * 0.5 + 34 * k, h - 44 * k), white, "km/h")
        if self.together:                                               # who's who
            for r, who in zip(m.racers, m.owner):
                if r.far and "skill" not in m.info[id(r)]:
                    self.tag(f, r.pos + (0, 2.2, 0), who)
        self.radio.draw(f, (w * 0.5, 12), min(w * 0.42, 480 * k))        # the team radio, with its subtitle
        if not m.started:                                               # the start lights
            for i in range(5):
                c = (w * 0.5 + (i - 2) * 46 * k, h * 0.4)
                dl.add_circle_filled(c, 18 * k, imgui.color_u32(0.1, 0.1, 0.1, 0.9))
                if i < m.lights:
                    dl.add_circle_filled(c, 15 * k, imgui.color_u32(1, 0.1, 0.05, 1))
        self.words(f, h * 0.24)
        if self.paused:
            size = imgui.calc_text_size("Paused")
            stages.big_text(dl, (w / 2 - size[0], h * 0.42), white, "Paused", 30 * k)
        for btn, label, col in ((self.gas, "GAS", (0.2, 0.8, 0.3)), (self.stop_btn, "BRAKE", (0.9, 0.25, 0.2)),
                                (self.drift_btn, "DRIFT", (0.9, 0.7, 0.25)),
                                (self.view_btn, "VIEW", (0.8, 0.8, 0.8)), (self.reset_btn, "RESET", (0.8, 0.8, 0.8)),
                                (self.menu_btn, "MENU", (0.8, 0.8, 0.8))):
            self.thumb(btn, label, col)
        if self.keys.touch and not self.over:
            x0, y0, x1, y1 = self.steering.rect()
            cx, cy = self.steering.center or ((x0 + x1) / 2, y0 + (y1 - y0) * 0.6)   # where a thumb is, or a hint
            rad = self.steering.radius_px
            dl.add_circle((cx, cy), rad, imgui.color_u32(1, 1, 1, 0.25), 0, 3)
            dl.add_circle_filled((cx + self.wheel * rad, cy), rad * 0.35, imgui.color_u32(1, 1, 1, 0.3))

    def ending(self, f):
        m = self.meet
        won = m.over == "won"
        self.centred(f, (f"P{m.me.place}: well raced" if won else "Not this time") + "###end", 420)
        if won:
            stages.star_row(m.stars())
        else:
            imgui.text_wrapped(f"Finish P{self.st['qualify']} or better to go on.")
        pts = m.points()
        if imgui.begin_table("##order", 4, imgui.TableFlags_.sizing_stretch_prop):
            for car in m.standings():
                imgui.table_next_row()
                done = stages.clock(car.finished) if car.finished is not None else "running"
                cells = (f"{car.place}. {car.name}", done, stages.clock(car.best_lap),
                         f"+{pts[car.name]}" if self.st["season"] else "")
                for text in cells:
                    imgui.table_next_column()
                    imgui.text_colored((0.4, 0.9, 1.0, 1.0) if car is m.me else (0.92, 0.92, 0.92, 1.0), text)
            imgui.end_table()
        if self.st["season"] and len(self.list()) > 1 and not self.editor:
            table = self.table()
            k = [who for who, _ in table].index("You")
            imgui.text(f"The season: P{k + 1} with {table[k][1]} points. {table[0][0]} "
                       + ("lead" if table[0][0] == "You" else "leads") + f" with {table[0][1]}.")
        self.end_buttons(won, "Race again")
        imgui.end()

    def extras(self, f):
        table = self.table()
        if not self.st["season"] or not table:
            return
        done = sum(t["name"] in self.season for t in self.list())
        imgui.separator_text(f"The season after {done} of {len(self.list())}")
        for k, (who, n) in enumerate(table[:8]):
            imgui.text_colored((0.4, 0.9, 1.0, 1.0) if who == "You" else (0.9, 0.9, 0.9, 1.0), f"{k + 1}. {who}")
            imgui.same_line(200 * self.pad.scale)
            imgui.text(str(n))


def play(project, title=None):
    """Plays a racing project in a window of its own."""
    stages.play(Racing, project, title)


