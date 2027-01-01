"""Apexridge Racing: arcade racing on tracks generated from a seed (procibattle's racetrack module and
racing kit, drawn with andopy_gui.procgen). Pick a style (a hilly circuit, a street track between walls,
a banked oval, a tight kart track or a dirt rally loop), the laps and how many rivals; the track, the land,
the stands, the pits, the cars, their AI drivers and every sound are generated.

Your race engineer talks to you over the team radio, in a made-up tongue (procibattle.voices barks through
andopy_gui.talk.Radio), with subtitles: lights out, places won and lost, laps, the fastest lap, knocks and
the flag. The menu turns the radio to voices, subtitles only or off.

Two can race side by side at one screen: a gamepad each, or one of them on the keyboard (arrows for the left, WASD for
the right), or a thumb each on a touch screen, where the gas looks after itself. "Race with friends" is for others on
the same Wi-Fi or over the internet (andopy_gui.net): each drives their own car, and the host's program the rest.

Touch: steer with the left thumb; GAS and BRAKE on the right (hold BRAKE when stopped to reverse), and DRIFT is
the handbrake.
VIEW changes the camera (behind, further back, the bumper, or the driver's seat, with the dials and the wheel
working), RESET puts you back on the track, II pauses.
Keys: arrows or WASD, C for the camera, Q and E to look aside from the seat, R to reset, P to pause.
The handbrake is Space, or either stick of a gamepad (or of a headset's hands) pressed in: turn into a bend and pull it,
and the tail comes round.
"""
import math
import random
import time

import numpy as np
from andopy_gui import awards, controls, ears, friends, gamepad, gl, imgui, net, procgen, rumble, scene, talk, touch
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
    awards.Award("company", "Good Company", "Finish a race with friends in a room", icon="party"),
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
drift_btn = pad.button((0.62, 0.45, 0.78, 0.66), name="drift")
view_btn = pad.button((0.88, 0.02, 1.0, 0.13), name="view")
reset_btn = pad.button((0.76, 0.02, 0.87, 0.13), name="reset")
pause_btn = pad.button((0.64, 0.02, 0.75, 0.13), name="pause")
steer_stick = pad.stick((0.0, 0.4, 0.45, 1.0), radius=80)
touched = []                                                    # a tap anywhere skips the track's intro
pad.on_touch(down=lambda finger: touched.append(finger.id), name="skip")
ctl = controls.Controls(view, lock=False)      # touch, or keyboard and mouse (the menu's choice)
keys, tapped = ctl.held, ctl.tapped
PADS = {"rt": ("@gas", "Gas"), "lt": ("@brake", "Brake"), "a": ("@gas", ""), "b": ("@brake", ""),
        "y": ("@view", "View"), "x": ("@reset", "Reset"), "start": ("@pause", "Pause"),       # a gamepad
        "ls": ("space", "Handbrake"), "rs": ("space", "")}
# two at one screen: a thumb each to steer and brake, on their own half (wide: left and right; tall: bottom and top)
halves = {wide: [[pad.button(a, name=f"{n}{k}{wide}") for n, a in zip(("left", "right", "brake", "drift"), areas)]
                 for k, areas in enumerate(both)] for wide, both in {
    True: [((x, 0.74, x + 0.12, 1.0), (x + 0.13, 0.74, x + 0.25, 1.0), (x + 0.38, 0.74, x + 0.49, 1.0),
            (x + 0.26, 0.74, x + 0.37, 1.0))
           for x in (0.0, 0.5)],
    False: [((0.0, y, 0.24, y + 0.13), (0.26, y, 0.50, y + 0.13), (0.76, y, 1.0, y + 0.13), (0.51, y, 0.75, y + 0.13))
            for y in (0.86, 0.36)]}.items()}
corner_btn = pad.button((0.44, 0.0, 0.56, 0.09), name="corner")                                # its pause


def split_controls(two, wide=True):
    """The on-screen buttons and the gamepad's, for one player or two."""
    for b in (gas_btn, brake_btn, drift_btn, view_btn, reset_btn, pause_btn, steer_stick):
        b.enabled = not two
    for w, both in halves.items():
        for b in both[0] + both[1]:
            b.enabled = two and w == wide
    corner_btn.enabled = two
    if two:                                                     # (each gamepad is read by itself: see hands)
        ctl.pads.bind({"start": ("@corner", "Pause")}, stick_keys=("F21", "F22", "F23", "F24"))
    else:
        ctl.pads.bind(PADS)


split_controls(False)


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


def quantities(xs, n, most):
    """Whether xs is n numbers, none of them silly (a NaN is none)."""
    return len(xs) == n and all(type(x) in (int, float) and -most < x < most for x in xs)


class Paddock:
    """The others in a race over a network. The host's {"race", "field", "no"} has everybody build the same race;
    each says {"ready": no}, and the host {"start": when, "go": seconds after it} on the room's clock. From then on
    each sends {"cars": [[number in the field, *Racer.state()], ...], "t", "no"} for the cars it drives. The host's
    word alone is taken for {"lobby"} and for the cars of whoever has left, which it drives itself."""
    EVERY = 1 / 15

    def __init__(self, game):
        self.game = game
        self.no, self.ready, self.since = 0, set(), None
        self.liveries, self.told = {}, None                     # the paint and number everybody wants
        self.t0 = self.go = None
        self.sent = -1.0

    # -- before the race

    def livery(self):
        """Tells the host what my car should look like."""
        g = self.game
        mine = [g.paint, g.number]
        if g.room.hosting:
            self.liveries[0] = mine
        elif g.room.state == "open" and self.told != (g.room, mine):
            self.told = g.room, mine
            g.room.send({"livery": mine}, to=0, key="livery")

    def deal(self):
        """The host sets out a race for everybody."""
        g, room = self.game, self.game.room
        room.lock()
        self.no += 1
        rng = random.Random()
        people = [{"who": p.id, "name": p.name, "paint": self.liveries.get(p.id, [p.id, 0])[0],
                   "number": self.liveries.get(p.id, [0, 1 + p.id % 9])[1], "skill": None}
                  for p in room.people.values() if not p.away]
        rng.shuffle(people)
        field = g.make_field(min(g.rivals, MOST - len(people)), [])
        for q in field:
            q["who"] = 0
        msg = {"race": [g.style, g.seed, g.laps], "field": field + people, "no": self.no}
        room.send(msg)
        self.take(0, msg)

    def set_out(self, msg):
        """Takes part in the race the host has set out."""
        g = self.game
        style, seed, laps = msg["race"]
        field = [{"who": q["who"], "name": net.clean(q["name"]), "paint": q["paint"], "number": q["number"],
                  "skill": q["skill"]} for q in msg["field"]]
        if not (style in STYLES and type(seed) is int and abs(seed) < 1e9 and laps in range(1, 7)
                and type(msg["no"]) is int and 1 <= len(field) <= MOST and all(
                    type(q["who"]) is int and q["paint"] in range(len(RACE_PAINTS)) and q["number"] in range(1, 10)
                    and (q["skill"] is None or quantities([q["skill"]], 1, 1.01)) for q in field)
                and sum(q["who"] == g.room.me and q["skill"] is None for q in field) == 1):
            return
        self.no, self.ready, self.since, self.t0, self.sent = msg["no"], set(), None, None, -1.0
        g.asked, g.two = False, False
        g.style, g.laps, g.seed = style, laps, seed
        g.start(field=field)

    def built(self):
        """Our copy of the race is ready."""
        self.game.room.send({"ready": self.no}, to=0)
        self.ready.add(self.game.room.me)
        self.since = time.monotonic()

    def wait(self):
        """The host starts the race once everybody's there (or somebody has kept them waiting too long)."""
        room = self.game.room
        if room.hosting and self.t0 is None and self.since is not None and (
                self.ready >= {p.id for p in room.people.values() if not p.away}
                or time.monotonic() - self.since > 45.0):
            msg = {"start": room.now() + 0.4, "go": 4.5 + random.uniform(0.6, 1.6), "no": self.no}
            room.send(msg)
            self.take(0, msg)

    # -- in the race

    def ours(self, q):
        """Whether this program drives a car of the field."""
        room = self.game.room
        return q["who"] == room.me and (q["skill"] is None or room.hosting)

    def time(self):
        """Seconds since the start, for everybody the same."""
        return self.game.room.now() - self.t0 - self.go

    def report(self):
        """Where our cars are."""
        g, t = self.game, self.game.race.time
        if t - self.sent < self.EVERY:
            return
        self.sent = t
        g.room.send({"cars": [[k] + r.state() for k, r in enumerate(g.racers) if not r.far], "t": round(t, 3),
                     "no": self.no}, key="cars")

    def listen(self):
        g = self.game
        room = g.room
        if room is None:
            return
        for what, who, msg in room.events():
            name = room.people[who].name if who in room.people else "Somebody"
            if what == "msg":
                try:
                    self.take(who, msg)
                except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError):
                    pass                                        # (nonsense)
            elif what == "back" and room.hosting:
                room.send({"now": self.no if g.state in RACING else 0}, to=who)
            elif what == "away":
                g.say("The connection dropped. Trying again..." if who == room.me else f"{name} has dropped out", 4.0)
            elif what == "left" and room.hosting and g.state in RACING:
                self.drive_for(who)
            elif what == "closed" and g.state != "menu":
                g.leave("lobby")                                # (it says why)
                return
        if g.state in RACING:
            self.wait()

    def take(self, who, msg):
        g = self.game
        if who == 0 and "race" in msg:
            self.set_out(msg)
        elif who == 0 and ("lobby" in msg or msg.get("now", self.no) != self.no and g.state in RACING):
            g.leave("lobby")
        elif "livery" in msg and g.room.hosting:
            paint, number = msg["livery"]
            if paint in range(len(RACE_PAINTS)) and number in range(1, 10):
                self.liveries[who] = [paint, number]
        elif "ready" in msg and g.room.hosting and msg["ready"] == self.no:
            self.ready.add(who)
        elif msg.get("no") != self.no or g.state not in RACING:
            return
        elif who == 0 and "start" in msg and quantities([msg["start"], msg["go"]], 2, 1e9) and 3 < msg["go"] < 9:
            self.t0, self.go = msg["start"], msg["go"]
            g.to_the_lights()
        elif "cars" in msg and self.t0 is not None and quantities([msg["t"]], 1, 36000):
            for k, *state in msg["cars"]:
                car = g.racers[k]
                times = state[10:]
                if car.far and k >= 0 and who in (0, g.field[k]["who"]) and quantities(state[:8], 8, 5000.0) \
                        and state[8] in range(g.laps + 1) and state[9] in range(3) and len(times) == 3 \
                        and all(t is None or quantities([t], 1, 36000) for t in times):
                    car.tell(min(float(msg["t"]), g.race.time + 1.0), state)

    def drive_for(self, who):
        """Somebody has left for good: a computer brings their car home."""
        g = self.game
        for k, q in enumerate(g.field):
            if q["who"] == who and g.racers[k].far:
                old = g.racers[k]
                car = g.racers[k] = RT.take_over(old)
                car.spin, car.smoke_t = old.spin, old.smoke_t
                g.rigs[id(car)] = g.rigs[id(old)]
                g.race.racers = [car if r is old else r for r in g.race.racers]
                g.race.finished = [car if r is old else r for r in g.race.finished]
                q["who"], q["skill"] = 0, 0.85
                d = RT.Driver(g.track, car, skill=0.85, seed=k)
                d.others = g.racers
                g.drivers.append(d)
                g.say(f"{q['name']} has left. A computer drives on.", 4.0)


SEAT = ("player", "helper", "cab", "steer", "view", "cam", "cam_eye", "revs", "gear", "glance", "finish_t", "msg",
        "msg_t", "last_place", "dented", "held")          # what each of two players at one screen has of their own
RACING = ("intro", "countdown", "race", "results", "paused")
MOST = 10                                        # cars on the grid


class Game:
    def __init__(self):
        self.two, self.seats, self.seat, self.held = False, [{}], 0, set()
        self.lobby = net.Lobby("apexridge/1", "Apexridge Racing", 6, self.house_rules)
        self.paddock = Paddock(self)
        self.asked = False                                      # the menu is up over a race that goes on
        self.field = []
        self.state = "menu"
        self.style, self.seed = "circuit", random.randrange(1000)
        self.laps, self.rivals, self.level = 3, 5, "normal"
        self.paint, self.number = 0, 7
        self.assist = True
        self.view = 0
        self.cam = scene.Camera(fov=68, near=0.2, far=900)
        self.frame = None
        self.loader = None
        self.voices, self.others = {}, None                     # (others: their engines, an ears.Hums)
        self.msg, self.msg_t = "", 0.0
        self.radio = talk.Radio(gap=5.0, priority=PIT_PRIORITY)
        self.radio_mode = 0
        self.engineer, self.last_place = None, 0

    # ----------------------------------------------------------------- making a race
    @property
    def room(self):
        return self.lobby.room

    def sit(self, k):
        """Takes player k's place: their car, camera and dials are the game's own until another sits down."""
        if k != self.seat:
            self.seats[self.seat] = {n: getattr(self, n) for n in SEAT}
            self.__dict__.update(self.seats[k])
            self.seat = k

    def each(self):
        """Every player at this screen in turn."""
        for k in range(len(self.seats)):
            self.sit(k)
            yield k
        self.sit(0)

    def make_field(self, rivals, people):
        """The cars, from the front of the grid: [{"who", "name", "paint", "number", "skill"}], the computer's and
        then people (those have no skill)."""
        rng = random.Random(f"apexridge-{self.seed}-{self.level}")
        namer = Names(self.seed, "flowing")
        taken = {q["paint"] for q in people}, {q["number"] for q in people}
        paints = [k for k in range(len(RACE_PAINTS)) if k not in taken[0]]
        rng.shuffle(paints)
        numbers = [k for k in range(1, 10) if k not in taken[1]]
        rng.shuffle(numbers)
        lo, hi = LEVELS[self.level]
        return [{"who": None, "name": namer.word().capitalize(), "paint": paints[k % len(paints)],
                 "number": numbers[k % len(numbers)], "skill": rng.uniform(lo, hi)} for k in range(rivals)] + people

    def start(self, style=None, seed=None, field=None):
        self.style = style or self.style
        self.seed = self.seed if seed is None else seed
        self.stop_sounds()
        if field is None:
            me = {"who": 0, "name": "You", "paint": self.paint, "number": self.number, "skill": None}
            if self.two:
                me = dict(me, name="Player 1")
            other = dict(me, who=1, name="Player 2", paint=(self.paint + 3) % len(RACE_PAINTS),
                         number=self.number % 9 + 1)
            field = self.make_field(self.rivals, [me, other] if self.two else [me])     # you start at the back
        self.field = field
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
        racers, drivers, rigs, mine = [], [], {}, []
        for k, ((x, y, z, yaw), q) in enumerate(zip(t.grid(len(self.field)), self.field)):
            far = self.room is not None and not self.paddock.ours(q)
            r = (RT.FarRacer if far else RT.Racer)(t, kind, x, y, z, yaw, name=q["name"])
            rigs[id(r)] = procgen.Rig(procgen.build("racing/car", kind, k, paint=RACE_PAINTS[q["paint"]],
                                                    number=q["number"]))
            r.spin, r.smoke_t = 0.0, 0.0
            racers.append(r)
            if q["skill"] is None and not far:
                mine.append(r)
            elif not far:
                drivers.append(RT.Driver(t, r, skill=q["skill"], seed=seed * 31 + k))
            yield 0.88 + 0.04 * k / len(self.field), "Building the cars"
        for d in drivers:
            d.others = racers
        yield 0.93, "Fitting the cockpit"
        out["cabs"] = [procgen.Cockpit(rigs[id(r)].model) for r in mine]
        out.update(racers=racers, drivers=drivers, rigs=rigs, mine=mine)
        yield 0.95, "Finding the racing line"
        t.racing_line(kind)
        out["helpers"] = [RT.Driver(t, r, skill=1.0, seed=seed) for r in mine]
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
        for k, r in enumerate(self.racers):                     # places on the grid until the race starts
            r.place = k + 1
        self.seats, self.seat = [{} for _ in self.mine], 0
        for k, car in enumerate(self.mine):
            self.seats[k] = dict(
                player=car, helper=self.helpers[k], cab=self.cabs[k], steer=0.0, view=self.view, cam_eye=None,
                revs=0.15, gear=1, glance=0.0, finish_t=None, msg="", msg_t=0.0,
                last_place=car.place, dented=False, held=set(),
                cam=self.cam if k == 0 else scene.Camera(fov=68, near=0.2, far=900))
        self.__dict__.update(self.seats[0])
        self.count_t, self.lights, self.go_at = 0.0, 0, None
        self.fx = procgen.Effects()
        self.marks = procgen.Decals(["tyre_tracks", "dirt"], seed=self.seed, limit=240)
        self.quickest = None                                    # the fastest lap's driver
        self.map_pts = [self.track.map_xy(p, 200) for p in self.track.xz[::max(1, self.track.n // 160)]]
        title = f"{STYLE_NAMES[self.style]}: {self.track.length / 1000:.2f} km, {plural(self.laps, 'lap')}"
        self.intro = procgen.Cutscene(cutscene.track_intro(self.track, self.seed, title), sounds=False)
        self.state = "intro"                                   # the flyover first, then the lights
        self.voices = {"engine": procgen.play("engine_race", 0.0, 0.6, loop=True),
                       "squeal": procgen.play("tyre_squeal", 0.0, loop=True)}
        self.others = ears.Hums(self.cam, reach=80.0, most=3)
        if len(self.mine) > 1:
            self.voices.update(engine1=procgen.play("engine_race", 0.0, 0.6, loop=True, seed=2),
                               squeal1=procgen.play("tyre_squeal", 0.0, loop=True))
        if self.style in ("circuit", "street", "oval"):
            self.voices["crowd"] = procgen.play("amb_crowd", 0.25, loop=True)
        self.radio.stop()
        self.radio.mode = list(RADIO_MODES.values())[self.radio_mode]
        if self.engineer is None:                               # the same engineer race after race
            self.engineer = voices.Barks(voices.voice("woman" if self.seed % 2 else "man", self.seed),
                                         voices.Language(self.seed, style="bright"), PIT_WALL, True, PIT_MOODS,
                                         self.seed)
        split_controls(len(self.mine) > 1, self.frame.width >= self.frame.height)
        if self.room is not None:
            self.paddock.built()

    def leave(self, to="menu"):
        """Out of the race: to the menu (and out of the room), or to its lobby."""
        self.sit(0)
        self.stop_sounds()
        split_controls(False)
        self.asked = False
        if to == "lobby" and self.room is not None:
            if self.room.hosting:
                self.room.send({"lobby": True})
                self.room.lock(False)
        elif to == "menu" and self.room is not None:
            self.lobby.leave()
        self.state = to

    def stop_sounds(self):
        for v in self.voices.values():
            if v is not None:
                v.stop()
        self.voices = {}
        if self.others is not None:
            self.others.stop()
        self.radio.stop()

    def pit(self, event, answer=False, rest=None, **words):
        """The race engineer says something on the team radio (player 1's, of two at one screen)."""
        if self.seat == 0 and self.engineer is not None:
            self.radio.say(self.engineer, event, "Pit wall", answer, rest=rest, **words)

    def say(self, text, seconds=3.0):
        self.msg, self.msg_t = text, seconds

    # ----------------------------------------------------------------- playing
    def controls(self, dt):
        """The player's throttle, brake and steering from the thumbs and the keys."""
        if self.asked:                                          # (at the menu, while the others race on)
            return 0.0, 0.0, self.steer * 0.8
        if len(self.seats) > 1:
            return self.hands(dt)
        if VIEWS[self.view] == "cockpit":                       # (a headset's player has the wheel in their hands)
            held = self.cab.by_hand(view).get("steer")
            if held is not None:
                self.steer = held
                return gas_btn.amount, brake_btn.amount, held
        up = "up" in keys or "w" in keys
        down = "down" in keys or "s" in keys
        throttle = 1.0 if up else gas_btn.amount     # (part of the way, with a gamepad's trigger)
        brake = 1.0 if down else brake_btn.amount
        sx, _ = steer_stick.value
        want = sx + (("right" in keys or "d" in keys) - ("left" in keys or "a" in keys))
        return throttle, brake, self.turn_wheel(dt, want)

    def handbrake(self):
        """Whether whoever sits here pulls it."""
        if self.asked:
            return False
        if len(self.seats) == 1:
            return "space" in keys or drift_btn.held
        s = self.pads_of()
        if s is None:
            return ctl.mode == "touch" and self.thumbs()[3].held
        return bool(s.buttons & {"ls", "rs"})

    def thumbs(self):
        """The on-screen buttons of whoever sits here, of two."""
        return next(both for both in halves.values() if both[0][0].enabled)[self.seat]

    def turn_wheel(self, dt, want):
        want = max(-1.0, min(1.0, want))
        rate = 5.0 if want else 7.0
        self.steer += max(-rate * dt, min(rate * dt, want - self.steer))
        return self.steer

    def pads_of(self):
        """The gamepad of whoever sits here, of two: the first pad is player 1's, but one alone is player 2's."""
        pads = gamepad.every(view)
        if len(pads) == 1:
            return pads[0] if self.seat == 1 else None
        return pads[self.seat] if len(pads) > self.seat else None

    def hands(self, dt):
        """The same for each of two at one screen: a gamepad, their own side of the keyboard, or a thumb."""
        up, left, down, right = (("up", "left", "down", "right"), ("w", "a", "s", "d"))[self.seat]
        throttle, brake = float(up in keys), float(down in keys)
        want = (right in keys) - (left in keys)
        s = self.pads_of()
        if s is not None:
            throttle = max(throttle, s.axes["rt"], float("a" in s.buttons))
            brake = max(brake, s.axes["lt"], float("b" in s.buttons))
            want += s.stick("l")[0] + ("right" in s.buttons) - ("left" in s.buttons)
        elif ctl.mode == "touch":
            lbtn, rbtn, bbtn, _ = self.thumbs()
            want += rbtn.held - lbtn.held
            brake = max(brake, float(bbtn.held))
            throttle = 1.0 if not brake else throttle           # (the gas looks after itself)
        return throttle, brake, self.turn_wheel(dt, want)

    def asks(self, what):
        """Whether the player here has just asked for the next "view", or for a "reset"."""
        if self.asked:
            return False
        if len(self.seats) == 1:
            key, btn = {"view": ("c", view_btn), "reset": ("r", reset_btn)}[what]
            return key in tapped or btn.pressed
        s, b = self.pads_of(), {"view": "y", "reset": "x"}[what]
        new = s is not None and b in s.buttons and b not in self.held
        self.held = self.held - {b} | ({b} & s.buttons if s is not None else set())
        return new or {"view": ("period", "c"), "reset": ("slash", "r")}[what][self.seat] in tapped

    def watch_intro(self):
        """The flyover before the start: any tap, button or key skips it; then the lights."""
        if tapped or touched or any(b.pressed for b in (gas_btn, brake_btn, drift_btn, view_btn, reset_btn, pause_btn)):
            self.intro.skip()
        if self.intro.done:
            self.to_the_lights()

    def to_the_lights(self):
        """The flyover is over: the cars on the grid."""
        if self.state == "intro":
            self.intro.skip()
            self.state, self.cam.fov = "countdown", 68
            self.cam.up = np.array((0.0, 1.0, 0.0), np.float32)      # (it may have been leaning)
            self.cam.rides = False
            self.say(self.intro.timeline.subtitles[0]["text"] if self.intro.timeline.subtitles else "", 3.0)

    def step(self, dt):
        for _ in self.each():
            self.msg_t -= dt
            if self.asks("view"):
                self.view = (self.view + 1) % len(VIEWS)
                self.cab.leave(self.cam)
        if ("p" in tapped or "escape" in tapped or pause_btn.pressed or corner_btn.pressed) and self.state != "results":
            if self.room is not None:                           # the others go on
                self.asked = not self.asked
            else:
                self.state, self.paused_from = "paused", self.state
                return
        if self.room is not None and self.state != "countdown":
            late = self.paddock.time() - self.race.time         # on by the clock everybody shares
            if late > 0.6:                                      # (we've been away: that's lost)
                self.race.time += late - 0.6
                late = 0.6
            n = max(1, math.ceil(late / 0.05))
            for _ in range(n if late > 0 else 0):
                self.go_on(late / n)
            self.paddock.report()
            return
        if self.state == "countdown":
            if self.room is not None:
                if self.paddock.t0 is None:                     # not everybody's ready
                    self.sounds(dt, self.controls(dt)[0])
                    return
                self.count_t, self.go_at = self.room.now() - self.paddock.t0, self.paddock.go
            self.count_t += dt if self.room is None else 0.0
            lit = min(5, int(self.count_t / 0.9))
            if lit > self.lights:
                self.lights = lit
                self.play("start_beep", 0.7)
                if lit == 5 and self.go_at is None:
                    self.go_at = self.count_t + random.uniform(0.6, 1.6)
            if self.go_at is not None and self.count_t >= self.go_at:
                self.lights, self.state = 0, "race"
                self.play("start_go", 0.8)
                for _ in self.each():
                    self.say("GO!", 1.5)
                    self.pit("go", True)
            for _ in self.each():
                self.sounds(dt, self.controls(dt)[0])
            return
        self.go_on(dt)

    def drive(self, dt):
        """The car of the player here, by their hands or, past the flag, by its own."""
        me = self.player
        throttle, brake, steer = self.controls(dt)
        hand = self.handbrake()
        if self.assist and self.finish_t is None:          # braking help: the AI's brakes, never its throttle
            t_ai, b_ai, _ = self.helper.drive()
            if b_ai > 0.2 and me.speed > 12:
                brake = max(brake, b_ai * 0.8)
                throttle = min(throttle, t_ai)
        if self.finish_t is not None:                        # past the flag the car drives itself
            throttle, brake, steer = self.helper.drive()
            hand = False
        if self.asks("reset"):
            self.reset_car(me)
        me.control(throttle, brake, steer, hand)

    def go_on(self, dt):
        """The race goes on by dt."""
        for _ in self.each():
            self.drive(dt)
        for r in self.racers:
            if r.far:
                r.clock = self.race.time
        for d in self.drivers:
            d.car.control(*d.drive())
        self.race.step(dt)
        for r in self.racers:
            r.spin = (r.spin + float(r.forward @ r.vel) / max(0.25, self.rigs[id(r)].model.meta["wheel_radius"])
                      * dt) % (2 * math.pi)
            self.tyres(r, dt)
        events = self.race.pop_events()
        for e in events:
            self.shared_event(e)
        for _ in self.each():
            for e in events:
                self.event(e)
            self.placed()
            self.sounds(dt, self.player.throttle)
            if self.finish_t is not None:
                self.finish_t += dt
        self.radio.update(dt)
        self.fx.step(dt)
        home = [s["finish_t"] for s in self.seats[1:]] + [self.finish_t]
        if all(t is not None for t in home) and (self.race.over or min(home) > 25.0):
            self.state = "results"

    def placed(self):
        """The pit wall's word on a place won or lost."""
        me = self.player
        if self.state == "race" and me.finished is None and me.place != self.last_place:
            ahead = next((r for r in self.racers if r.place == me.place - 1), None)
            if me.place == 1:
                self.pit("lead", rest=20.0)
            elif me.place < self.last_place:
                self.pit("gain", rest=4.0, place=me.place)
            else:
                self.pit("lose", rest=4.0, place=me.place, who=ahead.name if ahead is not None else "Someone")
            self.last_place = me.place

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

    def shared_event(self, e):
        """What happens to a race's cars, whoever watches."""
        if e[0] == "best":
            self.quickest = e[1]
        elif e[0] == "hit":
            self.play("car_crash", min(1.0, e[2] / 18.0), at=e[1].pos)
            self.fx.spawn("sparks", e[1].pos + (0, 0.6, 0), 0.9)

    def event(self, e):
        """What it means to the player here."""
        me, kind = self.player, e[0]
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
            if r is me and speed > 8.0:
                self.pit("hit", rest=10.0)
            if r is me and speed > 2.0:
                rumble.play("crash", speed / 16.0)
                self.dented = self.dented or speed > 5.0
        elif kind == "wrong_way" and e[1] is me:
            self.say("Wrong way! (RESET puts you back)")
            self.pit("wrong", rest=8.0)

    def trophies(self, won):
        """The achievements a finished race can bring."""
        CUPS.unlock("flag")
        if self.quickest is self.player:
            CUPS.unlock("lap")
        if self.room is not None and any(r.far for r in self.racers):
            CUPS.unlock("company")
        if won and len(self.racers) >= 4:
            CUPS.unlock("win")
            CUPS.collect("tracks", self.style)
            if self.level == "hard" and len(self.drivers) >= 3:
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
        v = self.voices if self.seat == 0 else {n: self.voices.get(n + "1") for n in ("engine", "squeal")}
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
        if self.seat == 0:
            self.others.update([(id(r), "engine_race", r, 0.4, 0.6 + 0.9 * min(1.0, r.speed / r.spec["vmax"]))
                                for r in self.racers if r is not me], dt)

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

    def panes(self, f):
        """The part of the screen each player has: all of it, or half (side by side if it's wide, else the first at
        the bottom)."""
        w, h = f.width, f.height
        if len(self.seats) == 1 or self.state == "intro":
            return [scene.Pane(f, 0, 0, w, h)]
        return [scene.Pane(f, 0, 0, w / 2 - 1, h), scene.Pane(f, w / 2 + 1, 0, w / 2 - 1, h)] if w >= h else \
            [scene.Pane(f, 0, h / 2 + 1, w, h / 2 - 1), scene.Pane(f, 0, 0, w, h / 2 - 1)]

    def draw_worlds(self, f, dt):
        """What every player at this screen sees."""
        split_controls(len(self.seats) > 1, f.width >= f.height)
        for k, pane in enumerate(self.panes(f)):
            self.sit(k)
            with pane:
                self.draw_world(pane, dt)
        self.sit(0)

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

    def names(self, f, dl):
        """Over the cars of the others in the room: who's in them."""
        for q, car in zip(self.field, self.racers):
            if car.far and q["skill"] is None and not car.lost:
                d = float(np.linalg.norm(car.pos - self.player.pos))
                at = procgen.project(self.cam, f, car.pos + (0, 2.1, 0)) if d < 120 else None
                if at is not None:
                    wide, high = imgui.calc_text_size(car.name)
                    x, y = at[0] + f.x - wide / 2, at[1] + f.y - high
                    dl.add_rect_filled((x - 5, y - 2), (x + wide + 5, y + high + 2), imgui.color_u32(0, 0, 0, 0.45), 5)
                    dl.add_text((x, y), imgui.color_u32(1, 1, 1, 0.95), car.name)

    def hud(self, f):
        """The dials of the player here, on their part of the screen."""
        w, h, x0, y0 = f.width, f.height, f.x, f.y
        dl = imgui.get_foreground_draw_list()
        me, race = self.player, self.race
        white = imgui.color_u32(1, 1, 1, 0.95)
        # the minimap, every car on it
        k = min(w, h) * 0.32 / 200.0
        self.names(f, dl)
        ox, oy = x0 + w - 200 * k - 14, y0 + 14 + h * 0.13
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
        imgui.set_next_window_pos((x0 + 10, y0 + 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin(f"race{self.seat}", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_inputs)
        lap = min(self.laps, me.laps + 1)
        imgui.text(f"P{me.place}/{len(self.racers)}    Lap {lap}/{self.laps}")
        now = race.time - me.lap_start if self.state == "race" and me.finished is None else (me.last_lap or 0.0)
        imgui.text(f"Time  {clock(now)}")
        imgui.text(f"Last  {clock(me.last_lap)}")
        imgui.text(f"Best  {clock(me.best_lap)}")
        imgui.separator()
        for car in race.standings()[:8 if len(self.seats) == 1 else 5]:
            col = (0.4, 0.9, 1.0, 1.0) if car is me else (0.9, 0.9, 0.9, 1.0)
            imgui.text_colored(col, f"{car.place}. {car.name}")
        imgui.end()
        # speed and gear
        kmh = me.speed * 3.6
        two = len(self.seats) > 1
        mid, low = x0 + w * 0.5, y0 + h
        if two and ctl.mode == "touch" and self.pads_of() is None:                  # (over the thumb that brakes)
            mid, low = x0 + w - 90, y0 + h * 0.76
        big_text(dl, (mid - 60, low - 92), white, f"{kmh:3.0f}", 56)
        dl.add_text((mid + 50, low - 58), white, "km/h")
        if self.seat == 0:                                      # the team radio, with its subtitle
            self.radio.draw(f, (x0 + w * 0.5, y0 + (h * 0.38 if two else 12)), min(w * (0.9 if two else 0.45), 480))
        waiting = self.state == "countdown" and self.room is not None and self.paddock.t0 is None
        if self.msg_t > 0 or waiting:
            msg = "Waiting for the others" if waiting else self.msg
            big_text(dl, (x0 + w * 0.5 - len(msg) * 7, y0 + h * 0.22), imgui.color_u32(1, 0.95, 0.6, 1), msg, 26)
        # the start lights
        if self.state == "countdown":
            for i in range(5):
                c = (x0 + w * 0.5 + (i - 2) * 46, y0 + h * 0.12)
                dl.add_circle_filled(c, 18, imgui.color_u32(0.1, 0.1, 0.1, 0.9))
                if i < self.lights:
                    dl.add_circle_filled(c, 15, imgui.color_u32(1, 0.1, 0.05, 1))
        # the thumbs
        if len(self.seats) > 1:
            return self.half_buttons(dl)
        if not ctl.touch:                       # keyboard and mouse: no thumbs
            return
        for btn, label, col in ((gas_btn, "GAS", (0.2, 0.8, 0.3)), (brake_btn, "BRAKE", (0.9, 0.25, 0.2)),
                                (drift_btn, "DRIFT", (0.9, 0.7, 0.25)),
                                (view_btn, "VIEW", (0.8, 0.8, 0.8)), (reset_btn, "RESET", (0.8, 0.8, 0.8)),
                                (pause_btn, "II", (0.8, 0.8, 0.8))):
            self.round_button(dl, btn, label, col)
        x0, y0, x1, y1 = steer_stick.rect()
        cx, cy = steer_stick.center or ((x0 + x1) / 2, y0 + (y1 - y0) * 0.6)   # where a thumb is, or a hint
        dl.add_circle((cx, cy), steer_stick.radius_px, imgui.color_u32(1, 1, 1, 0.25), 0, 3)
        dl.add_circle_filled((cx + self.steer * steer_stick.radius_px, cy), steer_stick.radius_px * 0.35,
                             imgui.color_u32(1, 1, 1, 0.3))

    def round_button(self, dl, btn, label, col):
        x0, y0, x1, y1 = btn.rect()
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        dl.add_circle_filled(c, min(x1 - x0, y1 - y0) * 0.4, imgui.color_u32(*col, 0.45 if btn.held else 0.2))
        dl.add_text((c[0] - len(label) * 3.5, c[1] - 7), imgui.color_u32(1, 1, 1, 0.95), label)

    def half_buttons(self, dl):
        """The thumbs of one of two at a touch screen."""
        if ctl.mode != "touch":
            return
        self.round_button(dl, corner_btn, "II", (0.8, 0.8, 0.8))
        if self.pads_of() is None:
            for btn, label in zip(self.thumbs(), ("<", ">", "BRAKE", "DRIFT")):
                self.round_button(dl, btn, label, (0.9, 0.25, 0.2) if label == "BRAKE" else (0.8, 0.8, 0.8))

    def results(self, f):
        centred_window(f, "Results", 420)
        imgui.text(f"{STYLE_NAMES[self.style]} (seed {self.seed}), {plural(self.laps, 'lap')}")
        imgui.separator()
        for car in self.race.standings():
            done = clock(car.finished) if car.finished is not None else "running"
            col = (0.4, 0.9, 1.0, 1.0) if car in self.mine else (0.92, 0.92, 0.92, 1.0)
            imgui.text_colored(col, f"{car.place}. {car.name:<10} {done:>10}   best {clock(car.best_lap)}")
        imgui.separator()
        shared = self.room is not None
        if shared and not self.room.hosting:
            imgui.text_disabled("The host starts the next race.")
        else:
            if imgui.button("Race again", (-1, 44)):
                self.paddock.deal() if shared else self.start()
            if imgui.button("Next track", (-1, 44)):
                self.seed += 1
                self.paddock.deal() if shared else self.start()
        if imgui.button("Lobby" if shared and self.room.hosting else "Leave" if shared else "Menu", (-1, 40)):
            self.leave("lobby" if shared and self.room.hosting else "menu")
        imgui.end()

    def track_menu(self, fewest=0):
        """Which track, how long and against whom."""
        i = STYLES.index(self.style)
        _, i = imgui.combo("track", i, [STYLE_NAMES[s] for s in STYLES])
        self.style = STYLES[i]
        _, self.seed = imgui.input_int("seed", self.seed)
        self.seed = max(-999999, min(999999, self.seed))
        _, self.laps = imgui.slider_int("laps", self.laps, 1, 6)
        _, self.rivals = imgui.slider_int("rivals", max(fewest, self.rivals), fewest, 8 if fewest == 0 else 9)
        levels = list(LEVELS)
        _, j = imgui.combo("rivals' pace", levels.index(self.level), levels)
        self.level = levels[j]

    def car_menu(self):
        _, self.paint = imgui.combo("paint", self.paint, [p.replace("race_", "").replace("car_", "")
                                                          for p in RACE_PAINTS])
        _, self.number = imgui.slider_int("number", self.number, 1, 9)

    def house_rules(self, room):
        """In the lobby: the host chooses the race, and everybody their car."""
        if room.hosting:
            self.track_menu()
        self.car_menu()
        self.paddock.livery()

    def menu(self, f):
        centred_window(f, "Apexridge Racing", 420)
        imgui.text_wrapped("Every track is generated from its seed: the layout, the land, the stands and the "
                           "pits. Your rivals' cars and drivers are generated too.")
        self.track_menu(0 if self.two else 1)
        self.car_menu()
        _, self.two = imgui.checkbox("two players at this screen", self.two)
        if self.two and imgui.is_item_hovered():
            imgui.set_tooltip("A gamepad each; or arrows and WASD; or a thumb each on a touch screen.")
        _, self.assist = imgui.checkbox("braking help", self.assist)
        _, self.radio_mode = imgui.combo("team radio", self.radio_mode, list(RADIO_MODES))
        imgui.text_wrapped("Left thumb steers; GAS, BRAKE and DRIFT (the handbrake) on the right. Keys: arrows or WASD, "
                           "C camera (Q and E look aside in the cockpit), Space handbrake, R reset, P pause.")
        controls.option(ctl)
        CUPS.menu()
        go = imgui.button("Race", (-1, 48))
        imgui.set_item_default_focus()        # (what a gamepad's A presses first)
        if imgui.button("Race with friends", (-1, 40)):
            self.state = "lobby"
        if go:
            self.start()
        imgui.end()

    def paused(self, f):
        if self.room is not None:                               # (P closes it again: see step)
            centred_window(f, "Still racing", 300)
            if imgui.button("Resume", (-1, 44)):
                self.asked = False
            if imgui.button("Everybody to the lobby" if self.room.hosting else "Leave the race", (-1, 40)):
                self.leave("lobby" if self.room.hosting else "menu")
            imgui.end()
            return
        centred_window(f, "Paused", 300)
        if imgui.button("Resume", (-1, 44)) or "p" in tapped or "escape" in tapped or corner_btn.pressed:
            self.state = self.paused_from
        if imgui.button("Restart", (-1, 44)):
            self.start()
        if imgui.button("Quit to the menu", (-1, 40)):
            self.leave()
        imgui.end()

    def draw(self, f):
        ctl.update(playing=self.state in ("intro", "countdown", "race") and not self.asked)
        self.frame, was = f, self.state
        dt = min(f.dt, 0.05)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.05, 0.06, 0.08, 1), STYLE_NAMES[self.style])
                ctl.end_frame()
                return
            self.begin(self.loader.result)
        self.paddock.listen()
        if self.room is None and self.state != "lobby" and friends.wanted(self.lobby, self.state != "menu"):
            self.leave()                                        # (a friend from the hub is waiting there)
            self.state = "lobby"
        if self.state == "intro":
            self.watch_intro()
        if self.state in ("countdown", "race") or self.state == "results" and self.room is not None:
            self.step(dt)
        elif self.state == "results":
            self.radio.update(dt)                               # the last word, over the results
        racing = self.state in RACING
        if racing:
            self.draw_worlds(f, dt if self.state != "paused" else 0.0)
        else:
            scene.clear((0.06, 0.07, 0.09, 1))
        ui.new_frame(f)
        if self.state == "intro":
            self.intro.overlay(f)
        elif racing and self.state != "results":
            for k, pane in enumerate(self.panes(f)):
                self.sit(k)
                self.hud(pane)
            self.sit(0)
            if self.asked:
                self.paused(f)
        if self.state == "menu":
            self.menu(f)
        elif self.state == "lobby":
            got = self.lobby.draw(f)
            if got == "start":
                self.paddock.deal()
            elif got == "back":
                self.state = "menu"
        elif self.state == "paused" and was == "paused":        # (the key that opens it doesn't shut it too)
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
