"""Apexridge Racing: arcade racing on tracks generated from a seed (procibattle's racetrack module and
racing kit, drawn with andopy_gui.procgen). Pick a style (a hilly circuit, a street track between walls,
a banked oval, a tight kart track or a dirt rally loop), the laps and how many rivals; the track, the land,
the stands, the pits, the cars, their AI drivers and every sound are generated.

Your race engineer talks to you over the team radio, in a made-up tongue (procibattle.voices barks through
andopy_gui.talk.Radio), with subtitles: lights out, places won and lost, laps, the fastest lap, knocks and
the flag. The menu turns the radio to voices, subtitles only or off.

Touch: steer with the left thumb; GAS and BRAKE on the right (hold BRAKE when stopped to reverse).
VIEW changes the camera (behind, further back, the bumper, or the driver's seat, with the dials and the wheel
working), RESET puts you back on the track, II pauses.
Keys: arrows or WASD, C for the camera, Q and E to look aside from the seat, R to reset, P to pause.
"""
import math
import random

import numpy as np
from andopy_gui import awards, controls, gl, imgui, procgen, rumble, scene, talk, touch
from procibattle import cutscene
from procibattle import racetrack as RT
from procibattle import voices
from procibattle.names import Names
from procibattle.sportstex import RACE_PAINTS

STYLES = list(RT.STYLES)
STYLE_NAMES = {"circuit": "Grand circuit", "street": "Street track", "oval": "Banked oval", "kart": "Kart track",
               "rally": "Dirt rally"}
LEVELS = {"easy": (0.78, 0.86), "normal": (0.85, 0.93), "hard": (0.92, 0.99)}
VIEWS = ["chase", "far", "bumper", "cockpit"]
SKY = {"circuit": "day", "street": "dusk", "oval": "dusk", "kart": "day", "rally": "overcast"}
GEARS = 6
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
CUPS = awards.Awards("apexridge_racing", [
    awards.Award("flag", "Chequered Flag", "Finish a race", icon="quest"),
    awards.Award("win", "Top Step", "Win against three rivals or more"),
    awards.Award("hard", "Pace Setter", "Win against three hard rivals or more", icon="speed"),
    awards.Award("lap", "Quickest of All", "Set the fastest lap of a race", icon="time"),
    awards.Award("clean", "Not a Scratch", "Win without hitting anything hard", icon="defence"),
    awards.Award("alone", "My Own Two Feet", "Win with the braking help off", icon="boots"),
    awards.Award("tracks", "Any Road", "Win on all five kinds of track", icon="map", goal=5),
    awards.Award("laps", "Hundred Laps", "Drive a hundred laps", icon="refresh", goal=100)])
RADIO_MODES = {"voices": "speak", "subtitles": "text", "off": "off"}

view = gl.window("Apexridge Racing")
ui = imgui.Renderer(view)
pad = touch.layer(view)
gas_btn = pad.button((0.80, 0.55, 1.0, 1.0), name="gas")        # buttons first: they win over the stick
brake_btn = pad.button((0.60, 0.68, 0.79, 1.0), name="brake")
view_btn = pad.button((0.88, 0.02, 1.0, 0.13), name="view")
reset_btn = pad.button((0.76, 0.02, 0.87, 0.13), name="reset")
pause_btn = pad.button((0.64, 0.02, 0.75, 0.13), name="pause")
steer_stick = pad.stick((0.0, 0.4, 0.45, 1.0), radius=80)
touched = []                                                    # a tap anywhere skips the track's intro
pad.on_touch(down=lambda finger: touched.append(finger.id), name="skip")
ctl = controls.Controls(view, lock=False)      # touch, or keyboard and mouse (the menu's choice)
ctl.pads.bind({"rt": ("@gas", "Gas"), "lt": ("@brake", "Brake"), "a": ("@gas", ""), "b": ("@brake", ""),
               "y": ("@view", "View"), "x": ("@reset", "Reset"), "start": ("@pause", "Pause")})   # a gamepad
keys, tapped = ctl.held, ctl.tapped


def drop(items, item):
    """Takes item out of a list by identity (list.remove compares, and numpy arrays can't be)."""
    items[:] = [x for x in items if x is not item]


def clock(t):
    """1:23.45"""
    if t is None:
        return "--:--.--"
    m, s = divmod(max(0.0, t), 60.0)
    return f"{int(m)}:{s:05.2f}"


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def big_text(dl, pos, col, text, size):
    """Text at a size of its own on a draw list (plain size where the font call isn't there)."""
    try:
        dl.add_text_font_ptr(imgui.get_font(), size, pos, col, text)
    except Exception:
        dl.add_text(pos, col, text)


class Game:
    def __init__(self):
        self.state = "menu"
        self.style, self.seed = "circuit", random.randrange(1000)
        self.laps, self.rivals, self.level = 3, 5, "normal"
        self.paint, self.number = 0, 7
        self.assist = True
        self.view = 0
        self.cam = scene.Camera(fov=68, near=0.2, far=900)
        self.frame = None
        self.loader = None
        self.voices = {}
        self.msg, self.msg_t = "", 0.0
        self.radio = talk.Radio(gap=5.0, priority=PIT_PRIORITY)
        self.radio_mode = 0
        self.engineer, self.last_place = None, 0

    # ----------------------------------------------------------------- making a race
    def start(self, style=None, seed=None):
        self.style = style or self.style
        self.seed = self.seed if seed is None else seed
        self.stop_sounds()
        self.loader = procgen.Loader(self.build(), f"Building the {STYLE_NAMES[self.style].lower()}")
        self.state = "loading"

    def build(self):
        """Makes a race a step at a time: a generator for procgen.Loader."""
        style, seed = self.style, self.seed
        out = {}
        yield 0.0, "Painting the track's textures"
        procgen.texture("sports")
        yield 0.08, "Painting the trees"
        procgen.texture("wilds")
        yield 0.15, "Laying out the track"
        t = RT.Track(style, seed)
        out["track"] = t
        yield 0.22, "Building the road, kerbs and barriers"
        out["road"] = procgen.Static(procgen.build("racing/track", style, seed))
        yield 0.42, "Shaping the land"
        out["land"] = procgen.Static(procgen.build("racing/ground", style, seed, cell=12.0, margin=140.0))
        yield 0.55, "Building the stands, the pits and the trees"
        placed, cache, start = [], {}, None
        places = t.scenery(seed)
        for k, p in enumerate(places):
            m = procgen.yaw_matrix(*p["pos"], math.degrees(p["yaw"]))
            if p["role"] == "start" and p["variant"] == "lights":
                start = (p, m)
                continue
            key = (p["asset"], p["variant"], p["seed"] % 3, tuple(sorted((p.get("params") or {}).items())))
            if key not in cache:
                cache[key] = procgen.build(p["asset"], p["variant"], p["seed"] % 3, **(p.get("params") or {}))
            placed.append((cache[key], m))
            if k % 12 == 0:
                yield 0.55 + 0.25 * k / max(1, len(places)), "Building the stands, the pits and the trees"
        yield 0.82, "Baking the scenery"
        out["scenery"] = procgen.Static.merge(placed) if placed else None
        out["gantry"] = None
        if start is not None:
            p, m = start
            span = (p.get("params") or {}).get("span", 16.0)
            out["gantry"] = ([procgen.Static(procgen.build("racing/gantry", "lights", 0, span=span, lit=k))
                              for k in range(6)], m)
        yield 0.88, "Building the cars"
        kind = RT.STYLE_CLASS[style]
        n = self.rivals + 1
        rng = random.Random(f"apexridge-{seed}-{self.level}")
        namer = Names(seed, "flowing")
        grid = t.grid(n)
        paints = [p for p in RACE_PAINTS if p != RACE_PAINTS[self.paint]]
        rng.shuffle(paints)
        numbers = [k for k in range(1, 10) if k != self.number]
        rng.shuffle(numbers)
        racers, drivers, rigs = [], [], {}
        lo, hi = LEVELS[self.level]
        for k in range(n):
            mine = k == n - 1                                   # you start at the back
            x, y, z, yaw = grid[k]
            name = "You" if mine else namer.word().capitalize()
            r = RT.Racer(t, kind, x, y, z, yaw, name=name)
            paint = RACE_PAINTS[self.paint] if mine else paints[k % len(paints)]
            number = self.number if mine else numbers[k % len(numbers)]
            rigs[id(r)] = procgen.Rig(procgen.build("racing/car", kind, k, paint=paint, number=number))
            r.spin, r.smoke_t = 0.0, 0.0
            racers.append(r)
            if not mine:
                drivers.append(RT.Driver(t, r, skill=rng.uniform(lo, hi), seed=seed * 31 + k))
        for d in drivers:
            d.others = racers
        yield 0.93, "Fitting the cockpit"
        out["cab"] = procgen.Cockpit(rigs[id(racers[-1])].model)
        out.update(racers=racers, drivers=drivers, rigs=rigs, player=racers[-1])
        yield 0.95, "Finding the racing line"
        t.racing_line(kind)
        out["helper"] = RT.Driver(t, racers[-1], skill=1.0, seed=seed)
        yield 0.97, "Tuning the engines"
        for name in ("engine_race", "tyre_squeal", "car_crash", "start_beep", "start_go", "crowd_cheer", "amb_crowd"):
            procgen.sound(name)
        out["sky"] = procgen.Sky(SKY[style], seed)
        yield 1.0, "Ready"
        return out

    def begin(self, out):
        """Starts the race made by build(): the grid, the lights, the sounds."""
        self.__dict__.update(out)
        self.race = RT.Race(self.track, self.racers, laps=self.laps)
        self.revs, self.gear, self.glance = 0.15, 1, 0.0
        for k, r in enumerate(self.racers):                     # places on the grid until the race starts
            r.place = k + 1
        self.state = "countdown"
        self.count_t, self.lights, self.go_at = 0.0, 0, None
        self.fx = procgen.Effects()
        self.marks = procgen.Decals(["tyre_tracks", "dirt"], seed=self.seed, limit=240)
        self.cam_eye = None
        self.steer = 0.0
        self.finish_t = None
        self.dented, self.quickest = False, None                # hit something hard, the fastest lap's driver
        self.map_pts = [self.track.map_xy(p, 200) for p in self.track.xz[::max(1, self.track.n // 160)]]
        title = f"{STYLE_NAMES[self.style]}: {self.track.length / 1000:.2f} km, {plural(self.laps, 'lap')}"
        self.intro = procgen.Cutscene(cutscene.track_intro(self.track, self.seed, title), sounds=False)
        self.state = "intro"                                   # the flyover first, then the lights
        self.voices = {"engine": procgen.play("engine_race", 0.0, 0.6, loop=True),
                       "squeal": procgen.play("tyre_squeal", 0.0, loop=True),
                       "rival": procgen.play("engine_race", 0.0, 0.7, loop=True, seed=1)}
        if self.style in ("circuit", "street", "oval"):
            self.voices["crowd"] = procgen.play("amb_crowd", 0.25, loop=True)
        self.radio.stop()
        self.radio.mode = list(RADIO_MODES.values())[self.radio_mode]
        if self.engineer is None:                               # the same engineer race after race
            self.engineer = voices.Barks(voices.voice("woman" if self.seed % 2 else "man", self.seed),
                                         voices.Language(self.seed, style="bright"), PIT_WALL, True, PIT_MOODS,
                                         self.seed)
        self.last_place = self.player.place

    def stop_sounds(self):
        for v in self.voices.values():
            if v is not None:
                v.stop()
        self.voices = {}
        self.radio.stop()

    def pit(self, event, answer=False, rest=None, **words):
        """The race engineer says something on the team radio."""
        if self.engineer is not None:
            self.radio.say(self.engineer, event, "Pit wall", answer, rest=rest, **words)

    def say(self, text, seconds=3.0):
        self.msg, self.msg_t = text, seconds

    # ----------------------------------------------------------------- playing
    def controls(self, dt):
        """The player's throttle, brake and steering from the thumbs and the keys."""
        up = "up" in keys or "w" in keys
        down = "down" in keys or "s" in keys
        throttle = 1.0 if up else gas_btn.amount     # (part of the way, with a gamepad's trigger)
        brake = 1.0 if down else brake_btn.amount
        sx, _ = steer_stick.value
        want = sx + (("right" in keys or "d" in keys) - ("left" in keys or "a" in keys))
        want = max(-1.0, min(1.0, want))
        rate = 5.0 if want else 7.0
        self.steer += max(-rate * dt, min(rate * dt, want - self.steer))
        return throttle, brake, self.steer

    def watch_intro(self):
        """The flyover before the start: any tap, button or key skips it; then the lights."""
        if tapped or touched or any(b.pressed for b in (gas_btn, brake_btn, view_btn, reset_btn, pause_btn)):
            self.intro.skip()
        if self.intro.done:
            self.state, self.cam.fov = "countdown", 68
            self.cam.up = np.array((0.0, 1.0, 0.0), np.float32)      # (it may have been leaning)
            self.say(self.intro.timeline.subtitles[0]["text"] if self.intro.timeline.subtitles else "", 3.0)

    def step(self, dt):
        self.msg_t -= dt
        if "c" in tapped or view_btn.pressed:
            self.view = (self.view + 1) % len(VIEWS)
            self.cab.leave(self.cam)
        if "p" in tapped or "escape" in tapped or pause_btn.pressed:
            self.state, self.paused_from = "paused", self.state
            return
        me = self.player
        throttle, brake, steer = self.controls(dt)
        if self.state == "countdown":
            self.count_t += dt
            lit = min(5, int(self.count_t / 0.9))
            if lit > self.lights:
                self.lights = lit
                self.play("start_beep", 0.7)
                if lit == 5:
                    self.go_at = self.count_t + random.uniform(0.6, 1.6)
            if self.go_at is not None and self.count_t >= self.go_at:
                self.lights, self.state = 0, "race"
                self.play("start_go", 0.8)
                self.say("GO!", 1.5)
                self.pit("go", True)
            self.sounds(dt, throttle)
            return
        if self.assist and self.finish_t is None:          # braking help: the AI's brakes, never its throttle
            t_ai, b_ai, _ = self.helper.drive()
            if b_ai > 0.2 and me.speed > 12:
                brake = max(brake, b_ai * 0.8)
                throttle = min(throttle, t_ai)
        if self.finish_t is not None:                        # past the flag the car drives itself
            throttle, brake, steer = self.helper.drive()
        if "r" in tapped or reset_btn.pressed:
            self.reset_car(me)
        me.control(throttle, brake, steer)
        for d in self.drivers:
            d.car.control(*d.drive())
        self.race.step(dt)
        for r in self.racers:
            r.spin = (r.spin + float(r.forward @ r.vel) / max(0.25, self.rigs[id(r)].model.meta["wheel_radius"])
                      * dt) % (2 * math.pi)
            self.tyres(r, dt)
        for e in self.race.pop_events():
            self.event(e)
        if self.state == "race" and me.finished is None and me.place != self.last_place:
            ahead = next((r for r in self.racers if r.place == me.place - 1), None)
            if me.place == 1:
                self.pit("lead", rest=20.0)
            elif me.place < self.last_place:
                self.pit("gain", rest=4.0, place=me.place)
            else:
                self.pit("lose", rest=4.0, place=me.place, who=ahead.name if ahead is not None else "Someone")
            self.last_place = me.place
        self.radio.update(dt)
        self.fx.step(dt)
        self.sounds(dt, throttle)
        if self.finish_t is not None:
            self.finish_t += dt
            if self.race.over or self.finish_t > 25.0:
                self.state = "results"

    def reset_car(self, r):
        """Back onto the middle of the track where you are, pointing the right way, stopped."""
        t = self.track
        x, y, z = t.point(r.s, 0.0)
        r.pos[:] = (x, y, z)
        r.yaw = t.yaw(r.s)
        r.vel[:] = 0.0
        r.index, r.s, r.lateral = t.locate((x, z), r.index)
        r.wrong = 0.0
        self.say("Back on the track")

    def tyres(self, r, dt):
        """Smoke, dust and skid marks from sliding tyres."""
        r.smoke_t -= dt
        dirt = r.on in ("dirt", "gravel", "lawn", "sand")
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
            self.marks.add("tyre_tracks", back[0], back[2], back[1] + 0.03, size=1.4,
                           yaw=-math.degrees(r.yaw))

    def event(self, e):
        me, kind = self.player, e[0]
        if kind == "best":
            self.quickest = e[1]
        if kind == "lap" and e[1] is me:
            lap, time = e[2], e[3]
            CUPS.add("laps")
            if lap < self.laps:
                self.say(f"Lap {lap}: {clock(time)}" + ("   Final lap!" if lap == self.laps - 1 else ""))
                if lap == self.laps - 1:
                    self.pit("final", True)
                else:
                    self.pit("lap", lap=lap, time=clock(time))
        elif kind == "best" and e[1] is me:
            self.say(f"Fastest lap! {clock(e[2])}")
            if e[1].laps > 1:                                   # the first lap is always the best yet
                self.pit("best", rest=20.0)
        elif kind == "finish" and e[1] is me:
            self.finish_t = 0.0
            self.say(f"Finished P{e[2]}!", 5.0)
            self.pit("win" if e[2] == 1 else "finish", True, place=e[2])
            self.play("crowd_cheer", 0.8)
            self.trophies(e[2] == 1)
        elif kind == "hit":
            r, speed = e[1], e[2]
            self.play("car_crash", min(1.0, speed / 18.0), at=r.pos)
            if r is me and speed > 8.0:
                self.pit("hit", rest=10.0)
            if r is me and speed > 2.0:
                rumble.play("crash", speed / 16.0)
                self.dented = self.dented or speed > 5.0
            self.fx.spawn("sparks", r.pos + (0, 0.6, 0), 0.9)
        elif kind == "wrong_way" and e[1] is me:
            self.say("Wrong way! (RESET puts you back)")
            self.pit("wrong", rest=8.0)

    def trophies(self, won):
        """The achievements a finished race can bring."""
        CUPS.unlock("flag")
        if self.quickest is self.player:
            CUPS.unlock("lap")
        if won and len(self.drivers) >= 3:
            CUPS.unlock("win")
            CUPS.collect("tracks", self.style)
            if self.level == "hard":
                CUPS.unlock("hard")
            if not self.dented:
                CUPS.unlock("clean")
            if not self.assist:
                CUPS.unlock("alone")

    def play(self, name, volume, at=None):
        if at is None:
            return procgen.play(name, volume)
        return procgen.play(name, volume, at=at, camera=self.cam, reach=90.0)

    def sounds(self, dt, throttle):
        me = self.player
        v = self.voices
        frac = min(1.0, me.speed / me.spec["vmax"])
        gear = min(GEARS - 1, int(frac * GEARS * 0.999))
        rev = frac * GEARS - gear                      # 0..1 through each gear
        if self.state == "countdown":
            rev, gear = 0.15 + 0.7 * throttle, 0
        self.revs, self.gear = rev, gear + 1
        if v.get("engine") is not None:
            v["engine"].pitch = 0.55 + rev * 0.75 + gear * 0.06
            v["engine"].volume = 0.25 + 0.3 * throttle
        if v.get("squeal") is not None:
            on_road = me.on not in ("dirt", "gravel", "lawn", "sand")
            v["squeal"].volume = min(0.6, max(0.0, (me.slip - 3.0) / 8.0)) if on_road else 0.0
        if v.get("rival") is not None:
            near = min((r for r in self.racers if r is not me),
                       key=lambda r: float(np.linalg.norm(r.pos - me.pos)), default=None)
            if near is not None:
                d = float(np.linalg.norm(near.pos - me.pos))
                v["rival"].volume = 0.3 * max(0.0, 1.0 - d / 60.0) ** 1.5
                v["rival"].pitch = 0.6 + 0.9 * min(1.0, near.speed / near.spec["vmax"])

    # ----------------------------------------------------------------- drawing
    def car_matrix(self, r):
        pitch, roll = r.pitch_roll()
        return (procgen.yaw_matrix(*r.pos, math.degrees(r.yaw)) @ scene.rotate_x(math.degrees(pitch))
                @ scene.rotate_z(math.degrees(roll)))

    def camera(self, dt):
        me = self.player
        f = np.array([math.sin(me.yaw), 0.0, math.cos(me.yaw)])
        mode = VIEWS[self.view]
        if mode == "bumper":
            eye = me.pos + f * (me.spec["half_l"] + 0.2) + (0, 0.95, 0)
            self.cam.position, self.cam.target = eye, eye + f * 12.0 + (0, -0.6, 0)
            self.cam_eye = None
            return
        if mode == "cockpit":                                  # Q and E glance to the sides
            glance = (("e" in keys) - ("q" in keys)) * 1.2
            self.glance += (glance - self.glance) * min(1.0, dt * 9.0)
            self.cab.seat(self.cam, self.car_matrix(me), turn=self.glance)
            self.cam_eye = None
            return
        back, high = (7.5, 2.6) if mode == "chase" else (13.0, 5.0)
        want = me.pos - f * back + (0, high, 0)
        if self.cam_eye is None:
            self.cam_eye = want
        k = min(1.0, dt * 6.0)
        self.cam_eye = self.cam_eye + (want - self.cam_eye) * k
        floor = self.track.ground([(self.cam_eye[0], self.cam_eye[2])])[0] + 1.0
        self.cam_eye[1] = max(self.cam_eye[1], floor, me.pos[1] + 1.0)
        self.cam.position = self.cam_eye
        self.cam.target = me.pos + f * 5.0 + (0, 1.1, 0)

    def draw_world(self, f, dt):
        r = procgen.renderer()
        wide = self.state == "intro"                           # the flyover sees the whole track
        inside = VIEWS[self.view] == "cockpit" and not wide
        if wide:
            self.intro.update(self.cam, dt)
        else:
            self.camera(dt)
        self.cam.far = 2600.0 if wide else 900.0
        self.sky.apply(r.lights)
        L = r.lights
        L.fog_near, L.fog_far = max(L.fog_near, 160.0), max(L.fog_far, 2200.0 if wide else 650.0)
        scene.clear(self.sky.clear_colour)
        r.begin(self.cam, f)
        self.sky.draw(r)
        self.land.draw(r)
        self.road.draw(r)
        if self.scenery is not None:
            self.scenery.draw(r)
        if self.gantry is not None:
            statics, m = self.gantry
            statics[self.lights if self.state == "countdown" else 0].draw(r, m)
        self.marks.draw(r)
        for car in self.racers:
            if car is self.player and (inside or VIEWS[self.view] == "bumper"):
                continue
            if float(np.linalg.norm(car.pos - self.cam.position)) > 400:
                continue
            wheels = {w: car.spin for w in ("wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr")}
            self.rigs[id(car)].draw(r, self.car_matrix(car), joints=wheels,
                                    turn={"wheel_fl": -car.wheel, "wheel_fr": -car.wheel})
        self.fx.draw(r)
        if inside:
            me = self.player
            self.cab.draw(r, speed=me.speed, rpm=0.12 + 0.85 * self.revs, gear=self.gear, steer=me.steer,
                          throttle=me.throttle, brake=me.brake, fuel=0.8 - 0.1 * me.laps, temp=0.5, pressure=0.6,
                          warn=me.wrong > 0.5)
        r.end()

    def hud(self, f):
        w, h = f.width, f.height
        dl = imgui.get_foreground_draw_list()
        me, race = self.player, self.race
        white = imgui.color_u32(1, 1, 1, 0.95)
        # the minimap, every car on it
        k = min(w, h) * 0.32 / 200.0
        ox, oy = w - 200 * k - 14, 14 + h * 0.13
        dl.add_rect_filled((ox - 6, oy - 6), (ox + 200 * k + 6, oy + 200 * k + 6), imgui.color_u32(0, 0, 0, 0.35), 8)
        pts = [(ox + x * k, oy + y * k) for x, y in self.map_pts]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            dl.add_line(a, b, imgui.color_u32(0.92, 0.92, 0.92, 0.9), max(2.0, 3 * k))
        sx, sy = self.track.map_xy(self.track.xz[0], 200)
        dl.add_circle_filled((ox + sx * k, oy + sy * k), 4, imgui.color_u32(1, 0.2, 0.2, 1))
        for car in self.racers:
            x, y = self.track.map_xy((car.pos[0], car.pos[2]), 200)
            mine = car is me
            dl.add_circle_filled((ox + x * k, oy + y * k), 6 if mine else 4,
                                 imgui.color_u32(0.3, 0.85, 1, 1) if mine else imgui.color_u32(1, 0.75, 0.2, 1))
        # place, lap, times
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("race", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs)
        lap = min(self.laps, me.laps + 1)
        imgui.text(f"P{me.place}/{len(self.racers)}    Lap {lap}/{self.laps}")
        now = race.time - me.lap_start if self.state == "race" and me.finished is None else (me.last_lap or 0.0)
        imgui.text(f"Time  {clock(now)}")
        imgui.text(f"Last  {clock(me.last_lap)}")
        imgui.text(f"Best  {clock(me.best_lap)}")
        imgui.separator()
        for car in race.standings()[:8]:
            col = (0.4, 0.9, 1.0, 1.0) if car is me else (0.9, 0.9, 0.9, 1.0)
            imgui.text_colored(col, f"{car.place}. {car.name}")
        imgui.end()
        # speed and gear
        kmh = me.speed * 3.6
        big_text(dl, (w * 0.5 - 60, h - 92), white, f"{kmh:3.0f}", 56)
        dl.add_text((w * 0.5 + 50, h - 58), white, "km/h")
        self.radio.draw(f, (w * 0.5, 12), min(w * 0.45, 480))  # the team radio, with its subtitle
        if self.msg_t > 0:
            big_text(dl, (w * 0.5 - len(self.msg) * 7, h * 0.22), imgui.color_u32(1, 0.95, 0.6, 1), self.msg, 26)
        # the start lights
        if self.state == "countdown":
            for i in range(5):
                c = (w * 0.5 + (i - 2) * 46, h * 0.12)
                dl.add_circle_filled(c, 18, imgui.color_u32(0.1, 0.1, 0.1, 0.9))
                if i < self.lights:
                    dl.add_circle_filled(c, 15, imgui.color_u32(1, 0.1, 0.05, 1))
        # the thumbs
        if not ctl.touch:                       # keyboard and mouse: no thumbs
            return
        for btn, label, col in ((gas_btn, "GAS", (0.2, 0.8, 0.3)), (brake_btn, "BRAKE", (0.9, 0.25, 0.2)),
                                (view_btn, "VIEW", (0.8, 0.8, 0.8)), (reset_btn, "RESET", (0.8, 0.8, 0.8)),
                                (pause_btn, "II", (0.8, 0.8, 0.8))):
            x0, y0, x1, y1 = btn.rect()
            c = ((x0 + x1) / 2, (y0 + y1) / 2)
            dl.add_circle_filled(c, min(x1 - x0, y1 - y0) * 0.4, imgui.color_u32(*col, 0.45 if btn.held else 0.2))
            dl.add_text((c[0] - len(label) * 3.5, c[1] - 7), white, label)
        x0, y0, x1, y1 = steer_stick.rect()
        cx, cy = steer_stick.center or ((x0 + x1) / 2, y0 + (y1 - y0) * 0.6)   # where a thumb is, or a hint
        dl.add_circle((cx, cy), steer_stick.radius_px, imgui.color_u32(1, 1, 1, 0.25), 0, 3)
        dl.add_circle_filled((cx + self.steer * steer_stick.radius_px, cy), steer_stick.radius_px * 0.35,
                             imgui.color_u32(1, 1, 1, 0.3))

    def results(self, f):
        centred_window(f, "Results", 420)
        me = self.player
        imgui.text(f"{STYLE_NAMES[self.style]} (seed {self.seed}), {plural(self.laps, 'lap')}")
        imgui.separator()
        for car in self.race.standings():
            done = clock(car.finished) if car.finished is not None else "running"
            col = (0.4, 0.9, 1.0, 1.0) if car is me else (0.92, 0.92, 0.92, 1.0)
            imgui.text_colored(col, f"{car.place}. {car.name:<10} {done:>10}   best {clock(car.best_lap)}")
        imgui.separator()
        if imgui.button("Race again", (-1, 44)):
            self.start()
        if imgui.button("Next track", (-1, 44)):
            self.start(seed=self.seed + 1)
        if imgui.button("Menu", (-1, 40)):
            self.stop_sounds()
            self.state = "menu"
        imgui.end()

    def menu(self, f):
        centred_window(f, "Apexridge Racing", 420)
        imgui.text_wrapped("Every track is generated from its seed: the layout, the land, the stands and the "
                           "pits. Your rivals' cars and drivers are generated too.")
        i = STYLES.index(self.style)
        _, i = imgui.combo("track", i, [STYLE_NAMES[s] for s in STYLES])
        self.style = STYLES[i]
        _, self.seed = imgui.input_int("seed", self.seed)
        _, self.laps = imgui.slider_int("laps", self.laps, 1, 6)
        _, self.rivals = imgui.slider_int("rivals", self.rivals, 1, 9)
        levels = list(LEVELS)
        _, j = imgui.combo("rivals' pace", levels.index(self.level), levels)
        self.level = levels[j]
        _, self.paint = imgui.combo("paint", self.paint, [p.replace("race_", "").replace("car_", "")
                                                          for p in RACE_PAINTS])
        _, self.number = imgui.slider_int("number", self.number, 1, 9)
        _, self.assist = imgui.checkbox("braking help", self.assist)
        _, self.radio_mode = imgui.combo("team radio", self.radio_mode, list(RADIO_MODES))
        imgui.text_wrapped("Left thumb steers; GAS and BRAKE on the right. Keys: arrows or WASD, C camera "
                           "(Q and E look aside in the cockpit), R reset, P pause.")
        controls.option(ctl)
        CUPS.menu()
        go = imgui.button("Race", (-1, 48))
        imgui.set_item_default_focus()        # (what a gamepad's A presses first)
        if go:
            self.start()
        imgui.end()

    def paused(self, f):
        centred_window(f, "Paused", 300)
        if imgui.button("Resume", (-1, 44)) or "p" in tapped or "escape" in tapped:
            self.state = self.paused_from
        if imgui.button("Restart", (-1, 44)):
            self.start()
        if imgui.button("Quit to the menu", (-1, 40)):
            self.stop_sounds()
            self.state = "menu"
        imgui.end()

    def draw(self, f):
        ctl.update(playing=self.state in ("intro", "countdown", "race"))
        self.frame = f
        dt = min(f.dt, 0.05)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.05, 0.06, 0.08, 1), STYLE_NAMES[self.style])
                ctl.end_frame()
                return
            self.begin(self.loader.result)
        if self.state == "intro":
            self.watch_intro()
        if self.state in ("countdown", "race"):
            self.step(dt)
        elif self.state == "results":
            self.radio.update(dt)                               # the last word, over the results
        racing = self.state in ("intro", "countdown", "race", "paused", "results")
        if racing:
            self.draw_world(f, dt if self.state != "paused" else 0.0)
        else:
            scene.clear((0.06, 0.07, 0.09, 1))
        ui.new_frame(f)
        if self.state == "intro":
            self.intro.overlay(f)
        elif racing and self.state != "results":
            self.hud(f)
        if self.state == "menu":
            self.menu(f)
        elif self.state == "paused":
            self.paused(f)
        elif self.state == "results":
            self.results(f)
        ui.render()
        ctl.end_frame()
        touched.clear()


def centred_window(f, title, width=360):
    imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
    imgui.set_next_window_size((width, 0))
    imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                | imgui.WindowFlags_.no_resize)


game = Game()
gl.run(view, game.draw)
