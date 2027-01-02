"""Plays a backrooms project (mode "backrooms"): its wanders in turn, seen from the eyes, on a screen or in a headset.

    from andopy_gui.maker import backrooms_play
    backrooms_play.play(project)                        # start="funrooms" (or ANDOPY_START=funrooms): by the playrooms
                                                        # ("poolrooms": by the poolrooms)
    game = backrooms_play.Wanders(project, view, ui)    # or a frame at a time, as every game in stages
    gl.run(view, game.frame)

W A S D walk, the mouse looks, Shift runs, C (or Ctrl) crouches. E uses what's before you: hold it to turn a wheel. F is
the torch, R puts new batteries in it, H drinks, Q throws what's in your hand, G sets a reality anchor down. In a
headset it's all done by hand (maker/backrooms_hands.py), and the buttons do it too. The rules are maker/backrooms.py,
the picture is maker/backrooms_view.py, and the levels are procibattle's backrooms.

    game.who            who you are, as the hub's mirror has them: {"people", "parts", "role", "looks"}. A headset shows
                        their hands. Set it before a wander begins; it's the project's "who" otherwise
    game.funrooms()     you've gone down the slide in the playrooms: it lets you out in the hub's fun hall
    game.beside(to)     you've left by another way than the way out: by the arch in the "playrooms" or the "pools", into
                        the hub's fun hall, or by the front door, into the "street" where homes are (andopy_gui.homes).
                        The slide's an end of the wander, and won; these aren't: it goes on from there another time
    game.clock          hours since 1970, as a function: which shift the levels are in. Give everybody the host's, and
                        they walk through the same rooms

Scripts may have these hooks, called with this Wanders (game.run is the backrooms.Run: bag, nerves, found, level,
world):
on_start(game), on_wander(game, spec) as each begins, on_level(game, name) on getting to one, on_took(game, kind),
on_note(game, text), on_worked(game, kind, n) (a wheel, a switch, a bell), on_lamps(game, on), on_lurker(game, kind,
state), on_caught(game, kind), on_anchor(game, at), on_funrooms(game),
on_aside(game, to), on_out(game, stars), on_lost(game),
on_update(game, dt), on_won(game) once every wander's done, and on_save(game) and on_load(game, data). game.say(text)
puts up a line, and game.flags is a dict that's saved.
"""
import math
import os
import random
import threading
import time

import numpy as np

from andopy_gui import _platform, ears, imgui, posture, prizes, procgen, scene, vr, wayback, wrist
from andopy_gui.maker import backrooms, backrooms_hands, backrooms_view, stages
from procibattle import backrooms as B

START = "ANDOPY_START"                          # set to "funrooms": one comes in by the playrooms ("poolrooms")
FIRST = {"people": "human", "parts": "", "role": "civilian", "looks": 7}
METAL = ("metal", (0.42, 0.44, 0.47), (0.16, 0.17, 0.19))      # the hands of those who are built
RESTS = {"battery": 0.034, "drink": 0.064, "anchor": 0.0, "loose": 0.045, "key": 0.006, "find": 0.10, "torch": 0.034}
FAR, SMALL = 26.0, 10.0                         # metres to which doors, and little things, are drawn
SMOOTH = {"lamps": 5.0, "dim": 2.6}
POPS = 14                                       # balls in the air about whoever's wading, at most
BRIGHT = (((0.80, 0.22, 0.17), (0.20, 0.62, 0.42), (0.86, 0.74, 0.34), (0.88, 0.46, 0.32), (0.26, 0.50, 0.64)),
          ((0.05, 0.08, 0.50), (0.26, 0.05, 0.42), (0.62, 0.04, 0.06), (0.72, 0.46, 0.04), (0.05, 0.34, 0.09)))


class Pops:
    """Balls that jump up about whoever struggles through them: a couple for each step, or for a hand that's swept
    through. They fall back in among the rest, and can be batted away."""

    ROUND = 0.075

    def __init__(self):
        self.all, self._hands = [], [None, None]        # all: [place, speed, which colour, seconds yet]

    def up(self, x, z, balls, many=2, hard=1.0):
        for _ in range(many):
            a, far = random.uniform(0, 2 * math.pi), random.uniform(0.28, 0.62)
            way = np.array((math.cos(a), 0.0, math.sin(a)))
            self.all.append([np.array((x, balls - 0.05, z)) + way * far,
                             way * random.uniform(0.1, 0.7) + (0.0, random.uniform(1.5, 2.6) * hard, 0.0),
                             random.randrange(5), 3.0])
        del self.all[:-POPS]

    def step(self, dt, world, balls, hands=()):
        """hands: where they are in the world, or None."""
        speeds = [None, None]
        for i, p in enumerate(hands):
            was, self._hands[i] = self._hands[i], None if p is None else np.array(p, float)
            if p is None or was is None or dt <= 0:
                continue
            speeds[i] = v = (self._hands[i] - was) / dt
            if abs(p[1] - balls) < 0.12 and 0.9 < np.linalg.norm(v) < 12.0 and random.random() < dt * 9 and \
                    world.floor(p[0], p[2]) < balls:
                self.up(p[0], p[2], balls, 1, 0.8)
        stay = []
        for q in self.all:
            p, v = q[0], q[1]
            q[3] -= dt
            v[1] -= 7.0 * dt
            for h, by in zip(self._hands, speeds):
                if h is not None and by is not None:
                    off = p - h
                    n = float(np.linalg.norm(off))
                    if 1e-6 < n < self.ROUND + 0.07:
                        off /= n
                        v += off * max(0.0, float((by - v) @ off)) * 1.2
            for a in (0, 2):
                to = p.copy()
                to[a] += v[a] * dt
                if world.solid(to[0], to[2], False) or world.floor(to[0], to[2]) > p[1]:
                    v[a] *= -0.5
                else:
                    p[a] = to[a]
            p[1] += v[1] * dt
            if q[3] > 0 and (v[1] > 0 or p[1] > balls - 2 * self.ROUND):     # (else it's one of them again)
                stay.append(q)
        self.all = stay


class Wanders(stages.Stages):
    KIND = "wander"
    PAD = {"start": ("Escape", "Menu"), "a": ("e", "Use"), "b": ("c", "Crouch"), "x": ("f", "Torch"),
           "y": ("q", "Throw"), "ls": ("shift_l", "Run"), "rs": ("space", "Jump"), "up": ("h", "Drink"),
           "left": ("r", "New batteries"), "down": ("g", "Set an anchor")}     # (a squeeze is a hand's own business)
    HANDS = {**PAD, "a": ("space", "Jump"), "b": ("e", "Use"), "rs": ("space", "")}     # (in a headset one crouches)
    BACK = (0.045, 0.042, 0.03, 1)

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        return backrooms.settings(self.project)

    def list(self):
        return self.st["wanders"]

    def setup(self):
        self.who = {**FIRST, **(self.st.get("who") or {})}
        self.clock = backrooms.hours
        self.run = self.place = self.hum = None
        self.cam = scene.Camera(near=0.045, far=130.0, fov=74.0)
        self.cam.kind, self.cam.tall = "inside", backrooms.TALL
        self.keys.lock_wanted = True
        self.walk = self.stick((0.0, 0.42, 0.38, 1.0), 70, "move")
        self.area = self._own(self.pad.drag((0.38, 0.10, 1.0, 1.0), name="look"))
        self.buttons = {n: self.button(at, n) for n, at in {
            "use": (0.84, 0.66, 0.99, 0.90), "torch": (0.86, 0.42, 0.98, 0.62), "throw": (0.70, 0.78, 0.82, 0.98),
            "crouch": (0.40, 0.82, 0.51, 0.99), "run": (0.02, 0.20, 0.13, 0.39)}.items()}
        self.meshes, self.target, self.note_up, self.note_t = {}, None, "", 0.0
        self.dim, self.lamps, self.turning, self.ended = 1.0, 1.0, 0.0, 0.0
        self.crouch = self.runs = False
        self.title_t, self.beat, self.coming, self.arriving = 0.0, 0.0, None, None
        self.wear, self.worn, self.down = None, None, False
        self.hums = ears.Hums(self.cam, reach=16.0, most=3, doppler=0.0)
        self.hands = backrooms_hands.Hands(self)
        self.falling, self.hall = False, None   # the hub, once the slide has let one out in its fun hall
        self.sights, self.look_t, self.pops = [], 0.0, Pops()

    @property
    def spec(self):
        return self.list()[self.index]

    @property
    def stage(self):
        """The headset's stage, with the player in the picture, or None."""
        s = vr.stage(self.view)
        return s if s is not None and s.world.want else None

    @property
    def detail(self):
        """How fine it's drawn: less in a headset, which has two pictures to draw, and on a phone."""
        return 1.0 if self.stage is None and _platform.backend() == "desktop" else 0.6

    def arrive(self, start=None):
        """Where to begin, if it isn't the title: start "funrooms" (or ANDOPY_START, if it's None) goes straight in by
        the playrooms, and "poolrooms" by the poolrooms, on with the saved game, if there's one, or with a new one."""
        start = start or os.environ.get(START, "").strip().lower() or None
        if start is None:
            return self
        if start not in backrooms.PLACES:
            raise ValueError(f"no such way in: {start!r} (there's {' and '.join(map(repr, backrooms.PLACES))})")
        self.arriving = start
        if not (self.slot is not None and self.load() and self.state == "loading"):
            self.go(0)
        return self

    # ------------------------------------------------------------------ in, and from level to level
    def build(self):
        kept = self._resumed["state"] if self._resumed is not None else None
        start, self.arriving = self.arriving, None
        yield 0.05, "Finding a way in"
        run = backrooms.Run(self.spec, lambda: self.clock(), kept, start if kept is None else None, self.falls)
        home = backrooms.PLACES.get(start)
        if kept is not None and home in B.LEVELS and run.level.name != home:
            if run.level.number is not None:
                run.back = run.level.name, (run.x, run.z, run.yaw)
            run.enter(home)
        job = self._fetch(run.level.name)
        while job.is_alive():
            job.join(0.02)                               # (it gets on better if this one isn't busy waiting)
            yield 0.4, f"Hanging paper: {run.level.title}"
        yield 0.8, "Turning the lamps on"
        self._open(run)
        yield 0.95, "Shutting the door behind you"
        while not self.place.ready(run.x, run.z):
            self.place.update(run.x, run.z, wait=0, uploads=4)
            yield 0.95, "Shutting the door behind you"
            time.sleep(0.004)
        return run

    def _fetch(self, name):
        """A level's pictures, made (or read) in a thread; and whose hands these are."""
        size = 512 if self.detail > 0.6 else 256
        job = threading.Thread(target=self._fetched, args=(name, size, dict(self.who)), daemon=True)
        job.start()
        return job

    def _fetched(self, name, size, who):
        try:
            backrooms_view.pictures(B.level(name), size)
        except OSError:
            pass
        if self.worn != who:
            try:
                from procibattle.hifi import people
                name = who["people"] + ("*" + who["parts"] if who["parts"] and who["people"] not in people.MADE else "")
                palm = people.make(name, who["role"], int(who["looks"]), 1.0, hands="fine").palms.get("r")
                self.wear = (palm[0], palm[1], people.CLOTH[who["role"]][0]) if palm else METAL
            except Exception:  # noqa: BLE001  (a wrong word in the settings is no reason not to have hands)
                self.wear = None
            self.worn = who

    def _open(self, run):
        """The picture of the level the run's in."""
        if self.place is not None:
            self.place.delete()
        self.meshes, self.sights, self.seen, self.waited = {}, [], False, 0.0
        self.pops = Pops()
        self.place = backrooms_view.Place(run.world, self.detail)

    def begin(self, made, state):
        self.run, self.dim, self.ended, self.down = made, 1.0, 0.0, False
        if not self.editor:
            made.ask = prizes.death
        self.note_up, self.crouch, self.coming = "", False, None
        self.hands.reset()
        self.way = wayback.Way(self.view)       # (the portal back, if it was opened from the hub)
        w = made.world
        self.way.at((made.x, made.y, made.z), tuple(made.ahead()),
                    lambda p: None if w.solid(p[0], p[2]) else w.floor(p[0], p[2]))
        self.way_level = made.level.name
        self._sounds()
        self._dress()
        if state is None:
            self.opening(self.spec, backrooms.words(self.spec) + ".")
            self.scripts.call("on_wander", self, self.spec)

    def _dress(self):
        s = self.stage
        if s is not None and self.wear is not None:
            s.dress(self.wear[0], self.wear[1], sleeve=self.wear[2])

    def _sounds(self):
        if self.hum is not None:
            self.hum.fade(0.0, 0.5)
        L = self.run.level
        self.hum = procgen.play(L.hum, 0.0, loop=True)

    def stopped(self):
        if self.hum is not None:
            self.hum.stop()
            self.hum = None
        self.hums.stop()
        s = vr.stage(self.view)
        if s is not None:
            s.dress()

    def snapshot(self):
        r = self.run
        return r.kept() if r is not None and r.state in ("in", "funrooms", "aside") else None

    def fits(self, k, state):
        return state.get("key") == backrooms.key(self.list()[k])

    def note(self):
        r = self.run
        if r is None or self.state != "play" or r.state != "in":
            return super().note()
        n = r.level.number
        return f"{self.spec['name']}: " + (f"level {n}, " if n is not None else "") + r.level.title.lower()

    @property
    def over(self):
        return self.state == "play" and self.run is not None and self.run.state != "in" and self.ended > 1.6 and \
            not (self.falling or self.down and self.falls)

    @property
    def falls(self):
        """Whether the hub's there to come out in."""
        return not self.editor and _platform.desktop() and not _platform.on_android()

    # ------------------------------------------------------------------ each frame
    def look(self, f):
        r = self.run
        s = self.stage
        eye = np.array((r.x, r.y + (backrooms.TALL if s is not None else self._tall), r.z), float)
        self.cam.position = eye.astype(np.float32)
        self.cam.blinks = not r.swims
        a = r.ahead() if s is None else np.array((-math.sin(r.yaw), 0.0, -math.cos(r.yaw)))
        self.cam.target = (eye + a).astype(np.float32)

    _tall = backrooms.TALL

    def controls(self, dt):
        k, s, r = self.keys, self.pad.scale, self.run
        dx, dy = k.look(self.area)
        if r.hidden is not None:                # (through the slits one sees what's before the door)
            base = r.hidden[1]["yaw"] + math.pi
            r.yaw = base + max(-0.5, min(0.5, math.remainder(r.yaw - dx / s * 0.004 - base, 2 * math.pi)))
        else:
            r.yaw -= dx / s * 0.0052
        r.pitch = max(-1.45, min(1.45, r.pitch - dy / s * 0.0052))
        mx, my = self.walk.value
        mx, my = mx + k.axis(("a", "left"), ("d", "right")), my + k.axis(("w", "up"), ("s", "down"))
        c, n = math.cos(r.yaw), math.sin(r.yaw)
        want = (c * mx + n * my, -n * mx + c * my)
        b = self.buttons
        if self.stage is not None:              # (a crouch by a button couldn't be seen in there)
            self.crouch = False
        elif b["crouch"].pressed or k.tap("c") and k.pads.active:
            self.crouch = not self.crouch
        low = self.crouch or not k.pads.active and k.down("c", "control_l", "control_r")
        up = 0.0
        if r.swims or r.under:                  # (one swims the way one looks)
            up = (1.0 if k.down("space") else 0.0) - (1.0 if low else 0.0) - my * math.sin(r.pitch) * 1.2
            low = False
        if self.stage is not None:
            low = posture.crouched(self.view)
            if low:                             # (the stick's at half its speed for that already, and so's the run)
                want = (want[0] / posture.SLOW, want[1] / posture.SLOW)
                low = not k.tap("space")        # (whoever sits is low all the time: they can jump all the same)
        if b["run"].pressed:
            self.runs = not self.runs
        fast = k.down("shift_l", "shift_r") or self.runs and k.touch
        self.moves = {"want": want, "fast": fast, "crouch": low, "jump": k.tap("space"), "up": max(-1.0, min(1.0, up))}
        if self.dim > 0.7:
            return
        self._use(k, b, dt)
        if k.tap("f") or b["torch"].pressed:
            r.switch()
        if k.tap("q") or k.tap(3) or b["throw"].pressed:
            r.throw()
        if k.tap("r"):
            r.reload() or self.say("The torch is all right." if r.battery > 0.97 else "No batteries left.", 2.0)
        if k.tap("h"):
            r.drink() or self.say("Nothing left to drink.", 2.0)
        if k.tap("g"):
            r.set_anchor()

    moves = {}

    def _use(self, k, b, dt):
        """What's before you, and doing it."""
        r = self.run
        tapped = k.tap("e", 1) or b["use"].pressed
        held = k.down("e", 1) or b["use"].held
        if self.note_up:
            self.target = None
            if tapped or k.tap("escape"):
                self.note_up = ""
            return
        way = None
        if self.stage is not None:
            way = self.stage.world.origin[:3, :3] @ -self.stage.head.R[:, 2]
        was = self.target
        self.target = u = r.aim(None if way is None else self.eyes(), way)
        if u is None:
            self.turning = 0.0
            return
        if u.kind == "valve":
            if held and (was is None or was.id == u.id):
                r.turn(u, r.k.get(u.id, 0.0) + dt / backrooms.SECONDS["valve"])
        elif tapped:
            r.press(u)

    def eyes(self):
        """Where the player's eyes are in the world: in a headset, wherever they've their head."""
        r = self.run
        eye = np.array((r.x, r.y + (backrooms.TALL if self.stage is not None else self._tall), r.z), float)
        return eye + posture.head(self.view) if self.stage is not None else eye

    def step(self, dt):
        r = self.run
        if self.held:
            dt = 0.0
        self.title_t = max(0.0, self.title_t - dt)
        self.note_t = max(0.0, self.note_t - dt)
        if r.state != "in":
            self.ended += dt
            if self.down and self.falls and self.dim >= 0.99 and self.ended > 1.2:
                self.down, self.falling = False, True
        want = backrooms.LOW if r.crouched else backrooms.TALL
        self._tall += (want - self._tall) * min(1.0, dt * 9)
        if dt:
            head = np.zeros(3)
            m, self.moves = self.moves, {}
            if self.stage is not None:
                head = posture.head(self.view)
                m["quiet"] = posture.quiet(self.view)
                self.hands.step(dt)
            r.step(dt, head=(float(head[0]), float(head[2])), **m)
            if self.way_level == r.level.name and r.next is None:
                self.way.step((r.x, r.y, r.z), tuple(r.ahead()))
            self._heard()
            self._dim(dt)
            if r.level.balls is not None:
                hands = self.stage.hands if self.stage is not None else ()
                self.pops.step(dt, r.world, r.level.balls,
                               [self.hands.frame(h)[:3, 3] if h.here else None for h in hands])
            self._noises(dt)
            self.scripts.call("on_update", self, dt)
        if r.next is not None:
            self._on()

    def _dim(self, dt):
        """The eyes: shut on the way from one level to the next, and when one's been caught."""
        r = self.run
        want = 1.0 if r.next is not None or r.state != "in" or self.coming is not None else 0.0
        self.waited += dt
        if want == 0.0 and not self._there():
            want = 1.0
        if r.level.balls is not None and self.eyes()[1] < r.level.balls - 0.03 and self._in_balls():
            want = 1.0                          # (down among them there's nothing to be seen)
        rate = dt * SMOOTH["dim"] * (1.0 if want else 0.45)
        self.dim += max(-rate, min(rate, want - self.dim))
        lamps = r.lamps
        if lamps >= 0.5 and self.lamps <= 0.98:          # (they stutter as they come on)
            lamps *= 0.25 + 0.75 * backrooms_view.flicker(self.time, 3)
        self.lamps += (lamps - self.lamps) * min(1.0, dt * SMOOTH["lamps"])

    def _in_balls(self):
        eye, r = self.eyes(), self.run
        return r.world.floor(eye[0], eye[2]) < r.level.balls

    def _there(self):
        """Whether the rooms about the player can be seen yet: once they've been, those farther off may come later."""
        r = self.run
        self.seen = self.seen or self.place.ready(r.x, r.z) or self.waited > 6.0 and self.place.ready(r.x, r.z, 1)
        return self.seen and self.place.ready(r.x, r.z, 0)

    def _on(self):
        """On to the next level, once it's dark: its pictures are made in a thread, meanwhile."""
        r = self.run
        if self.coming is None:
            self.coming = self._fetch(r.next[0])
        if self.dim < 0.99 or self.coming.is_alive():
            return
        r.enter(*r.next)
        self._open(r)
        self.coming = None
        self.hands.reset()
        self._sounds()
        self._heard()
        self.save()

    def _heard(self):
        """What has come of it: sounds, words, and the scripts' hooks."""
        r, call = self.run, self.scripts.call
        events, r.events = r.events, []
        for e in events:
            kind = e[0]
            if kind == "sound":
                _, name, volume, at, pitch = e
                if at is None:
                    self.play(name, volume, pitch, 0.03)
                else:
                    self.play(name, volume, pitch, 0.03, at=tuple(float(q) for q in at), camera=self.cam, reach=30.0)
            elif kind == "say":
                self.say(e[1], 5.5)
            elif kind == "ring":
                self.place.ring(*e[1:])
                if r.level.balls is not None:
                    self.pops.up(e[1], e[2], r.level.balls, 2, 1.0 if r.running else 0.85)
            elif kind == "level":
                self.title_t = 6.0
                L = B.level(e[1])
                if L.first and (self.msg_t <= 0 or r.visits > 1 or L.number is None):
                    self.say(L.first, 7.0)
                self.happened("quest", "level " + e[1])
                call("on_level", self, e[1])
            elif kind == "note":
                self.note_up, self.note_t = e[1], 14.0
                self.happened("quest", "note")
                call("on_note", self, e[1])
            elif kind == "took":
                self.happened("item", e[1])
                call("on_took", self, e[1])
            elif kind == "worked":
                call("on_worked", self, e[1], e[2])
            elif kind == "lamps":
                call("on_lamps", self, e[1])
            elif kind == "lurker":
                if e[2] == "hunt":
                    self.hands.buzz(0.35, 0.12)
                elif e[2] == "lost":
                    self.happened("quest", "slipped")
                call("on_lurker", self, e[1], e[2])
            elif kind == "caught":
                self.dim, self.note_up = 1.0, ""
                self.hands.buzz(0.8, 0.25)
                self.hands.reset()
                call("on_caught", self, e[1])
            elif kind == "anchor":
                self.happened("quest", "anchor")
                call("on_anchor", self, e[1])
                self.save()
            elif kind == "funrooms":
                self.funrooms()
            elif kind == "aside":
                self.beside(e[1])
            elif kind in ("won", "lost"):
                self._finished(kind == "won")

    def _finished(self, out):
        n = backrooms.stars(self.spec, self.run)
        if out:
            self.play("quest_complete", 0.7)
            self.won(n)
            self.scripts.call("on_out", self, n)
        else:
            self.play("fail", 0.6)
            self.scripts.call("on_lost", self)
        self.save()

    def funrooms(self):
        """The player has gone down the slide in the playrooms: called once. At the bottom of it is the hub's fun hall
        (_out_of_it, once it's dark), and they're still who they were in here. The saved game stays by the slide, for
        whoever comes back by the hall's portal. Where there's no hub it's the end of the wander."""
        self.down = True
        self.happened("quest", "funrooms")
        self.won(backrooms.stars(self.spec, self.run))
        self.scripts.call("on_funrooms", self)
        self.save()

    def beside(self, to):
        """The player has left by an arch or by the front door: called once. It isn't won, or over."""
        self.down = True
        self.happened("quest", "aside " + to)
        self.scripts.call("on_aside", self, to)
        self.save()

    def _out_of_it(self):
        """In the hub: this program's over, if the hub has begun it; or it goes on as the hub. Or on the street where
        homes are, which has its own way to the hub."""
        self.falling = False
        self.save()
        to = self.run.to
        where, by = "pools" if to == "pools" else "fun", "arch" if to else None
        if to != "street" and wayback.from_hub():
            return wayback.land(self.view, where, self.who, by=by)
        try:
            from andopy_gui import hub
        except ImportError:                     # (a game of its own, without one: that was the end, then)
            return
        self.finish()
        self.place.delete()
        s = vr.stage(self.view)
        if s is not None:                       # (what one wore and had out in here isn't in the hub)
            s.holds, s.belt, s.more, s.strip = None, None, [], 0
        if to == "street":
            from andopy_gui.homes import home
            self.hall, self.running = home.Home(self.view, came="backrooms", who=self.who), True
        else:
            self.hall, self.running = hub.Hub(self.view, land={"where": where, "who": self.who, "by": by}), True

    def frame(self, f):
        if self.hall is None:
            self.PAD = type(self).PAD if self.stage is None else self.HANDS
            on = super().frame(f)
            if on and self.falling:
                self._out_of_it()
            return on
        on = self.hall.frame(f)
        if not on:
            self.hall.close()
        return on

    def save(self):
        if self.hall is not None:               # (it was saved on the way out; and the hub's to be closed)
            self.hall.close()
            return True
        return super().save()

    def _noises(self, dt):
        """What hums and hisses round the player."""
        r = self.run
        if self.hum is not None:
            deep = 0.35 if r.under else 1.0
            self.hum.volume = r.level.hum_volume * (0.25 + 0.75 * self.lamps) * (1 - self.dim) * deep
        if r.nerves < 0.34 and r.state == "in":
            self.beat -= dt
            if self.beat <= 0:
                self.beat = 0.55 + 1.6 * r.nerves
                self.play("heartbeat", 0.75 - r.nerves)
        on = [((c, s["id"]), "steam_jet", (at[0], 1.2, at[2]), 0.45, 1.0) for c, s, at in r.world.near(r.x, r.z, 14.0)
              if s["kind"] == "steam" and r.k.get((c, s["id"]), 0.0) < 0.5]
        on += [(id(t), "anchor_hum", tuple(t.p + (0, 0.3, 0)), 0.42, 1.0) for t in r.lying if t.anchor is not None]
        self.hums.update(on, dt)

    # ------------------------------------------------------------------ the picture
    def mesh(self, kind, which=0):
        """The mesh of something that isn't part of a chunk."""
        if (kind, which) not in self.meshes:
            s = self.place.shape()
            if kind == "pop":
                s.ball((0.0, 0.0, 0.0), Pops.ROUND, "plain", (1.0, 1.0, 1.0), rows=8, sides=12)
            elif kind in B.lurkers.KINDS:
                s = B.lurkers.body(kind, s.index)
            else:
                B.things.moving(kind, s, which)
            self.meshes[kind, which] = self.place.mesh(s) if len(s) else None
        return self.meshes[kind, which]

    def loose(self, which):
        """The mesh of a loose thing: a few of each kind are enough."""
        kinds = len(B.things.LOOSE)
        return self.mesh("loose", which % kinds + (kinds * 7 * (which // kinds % 5) if which % kinds == 0 else 0))

    def _sights(self, dt):
        """What's near enough to be drawn, and not behind a wall: looked at now and then."""
        self.look_t -= dt
        if self.look_t > 0:
            return
        self.look_t = 0.2
        r = self.run
        eye, w = self.eyes(), r.world
        out = []
        for c, s, at in w.near(r.x, r.z, FAR):
            kind, i = s["kind"], (c, s["id"])
            d = math.hypot(at[0] - eye[0], at[2] - eye[2])
            if s["id"] in r.taken.get(c, ()) or kind in backrooms.TAKEN and d > SMALL:
                continue
            f = (math.sin(s["yaw"]) * 0.45, math.cos(s["yaw"]) * 0.45)
            if d > 3.0 and not any(w.clear(eye[0], eye[2], at[0] + f[0] * k, at[2] + f[1] * k, 0.3) for k in (1, -1)):
                continue
            out.append((kind, c, s, i, backrooms.frame_of(w, c, s)))
        self.sights = out

    def _things(self):
        """All that moves, or can be taken."""
        r, p, pose, at = self.run, self.place, B.things.pose, B.shape.place
        for kind, c, s, i, m in self.sights:
            if c not in p.chunks or s["id"] in r.taken.get(c, ()):
                continue
            k = r.k.get(i, 0.0)
            if kind in backrooms.TAKEN:
                self._lies(kind, s.get("which", 0), m)
            elif kind == "steam":
                continue
            elif kind == "gate":
                for x, z in s["cells"]:
                    cell = r.world.cell
                    e = np.eye(4)
                    e[:3, 3] = (c[0] * B.N + x + 0.5) * cell, s["y"], (c[1] * B.N + z + 0.5) * cell
                    e[:3, :3] = m[:3, :3]
                    p.thing(self.mesh("gate"), e @ pose("gate", k))
            else:
                mesh = self.mesh(kind, s.get("which", 0) % 3 if kind == "locker" else 0)
                if mesh is None:
                    continue
                for side in (0, 1) if kind in ("lift", "front") else (0, ):
                    p.thing(mesh, m @ pose(kind, k, side))
                if (kind == "drawers" and k > 0.05 and s.get("holds")
                        and s["id"] + backrooms.INSIDE not in r.taken.get(c, ())):
                    self._lies(s["holds"], s.get("which", 0), m @ pose(kind, k) @ at((0, 0.19, 0.22)), True)
        colours = BRIGHT[0 if r.level.balls is None or self._great() else 1]
        for q in self.pops.all:
            p.thing(self.mesh("pop"), at(q[0]), tint=colours[q[2]])
        eye = self.cam.position
        for t in r.lying:
            if abs(t.p[0] - eye[0]) + abs(t.p[2] - eye[2]) < SMALL * 1.5:
                m = at(t.p - (0, 0.045 if t.kind == "loose" else 0, 0), t.yaw, 0.0 if t.still else t.yaw * 1.7)
                self._lies(t.kind, t.which, m)

    def _great(self):
        """Whether it's one of the halls with faded colours."""
        r = self.run
        plan = r.world.cell_at(r.x, r.z)[0]
        return plan is not None and bool(plan.data.get("great"))

    def _lies(self, kind, which, m, flat=False):
        """Something that can be taken, as it lies there."""
        at = B.shape.place
        if kind == "loose":
            mesh = self.loose(which)
        else:
            mesh = self.mesh(kind, 0)
        if mesh is None:
            return
        if kind == "note" and not flat:
            m = m @ at((0, 0.142, -0.02), 0, -0.22)     # (against the wall, where somebody will see it)
        elif kind == "note":
            m = m @ at((0, 0.02, 0), 0, -math.pi / 2)
        else:
            m = m @ at((0, RESTS.get(kind, 0.0), 0))
        self.place.thing(mesh, m, glow=0.05 if kind in ("note", "find") else 0.0)

    def draw_world(self, f):
        self.look(f)                            # (from where they are now: a headset turns them after their head, and
        r, p = self.run, self.place             # goes by what this shows; a frame behind, that never settles)
        dt = min(f.dt, 0.05)
        s = self.stage
        if r.next is None:
            p.update(r.x, r.z, wait=0, uploads=1 if self.seen else 4)
        self._sights(dt)
        eyes = self.eyes()
        out = 1.0
        if s is not None and r.world.solid(eyes[0], eyes[2], False) and r.hidden is None:
            out = 0.04                          # (their head's in a wall)
        p.bright = max(0.0, 1.0 - self.dim) * out
        p.grey = max(0.0, min(1.0, (0.42 - r.nerves) / 0.42)) * 0.85
        p.wink, p.power = backrooms_view.flicker(self.time), max(0.0, min(1.0, self.lamps))
        p.torch, p.beam = self._torch(), None
        for q in r.lurkers:
            b = q.beam()
            if b is not None and p.beam is None:
                p.beam = (b[0], b[1], (2.6, 1.9, 1.1), 15.0, 0.84)
        p.draw(self.cam, f, self.time)
        self._things()
        for q in r.lurkers:
            if (q.x - eyes[0]) ** 2 + (q.z - eyes[2]) ** 2 < 40 ** 2:
                p.thing(self.mesh(q.kind), q.matrix(), q.parts())
        if s is not None:
            self.hands.draw()
        else:
            self._carried()
        p.after()
        if self.way_level == r.level.name and self.dim < 0.9:
            self.way.draw(self.cam, f, 0.5)
        procgen.renderer().end()

    def _torch(self):
        r = self.run
        if not r.torch or r.battery <= 0:
            return None
        weak = min(1.0, 0.25 + r.battery * 4.0)
        if r.battery <= 0.08:
            weak *= backrooms_view.flicker(self.time * 1.3, 9)
        if self.stage is not None:
            at, way = self.hands.torch()
        else:
            a, eye = r.ahead(), np.asarray(self.cam.position, float)
            side = np.array((math.cos(r.yaw), 0.0, -math.sin(r.yaw)))
            at, way = eye + side * 0.17 - (0, 0.16, 0), a - side * 0.02 + (0, 0.02, 0)
        return at, way / np.linalg.norm(way), tuple(q * weak for q in (5.2, 4.7, 3.9)), 17.0, 0.88

    def _carried(self):
        """On a flat screen: what's in the hand, at the edge of the picture."""
        r = self.run
        if r.hand is None or r.hidden is not None:
            return
        eye = np.asarray(self.cam.position, float)
        a = r.ahead()
        side = np.array((math.cos(r.yaw), 0.0, -math.sin(r.yaw)))
        up = np.cross(side, a)
        m = B.shape.place(eye + a * 0.42 + side * 0.20 - up * 0.17, r.yaw + 0.5, r.pitch)
        self.place.thing(self.loose(r.hand), m)

    # ------------------------------------------------------------------ over it
    def hud(self, f):
        dl, s, r = imgui.get_background_draw_list(), self.pad.scale, self.run
        if self.dim < 0.7 and r.state == "in":
            if self.note_up:
                self._paper(f, dl, s)
            elif self.target is not None and not self.menu_open:
                self._prompt(f, dl, s)
            if self.stage is None and not self.note_up:
                dl.add_circle_filled((f.width / 2, f.height / 2), 2.0 * s, imgui.color_u32(1, 1, 1, 0.5))
            self._state(f, dl, s)
        if self.title_t > 0 and r.state == "in":
            a = min(1.0, self.title_t / 1.5) * min(1.0, max(0.0, 6.0 - self.title_t) / 0.8)
            n = r.level.number
            top = f"LEVEL {n}" if n is not None else "NO LEVEL AT ALL"
            size = 30 * s
            w = imgui.calc_text_size(r.level.title)[0] * size / imgui.get_font_size()
            w2 = imgui.calc_text_size(top)[0]
            y = f.height * 0.30
            dl.add_text(((f.width - w2) / 2, y - 24 * s), imgui.color_u32(0.92, 0.86, 0.62, 0.85 * a), top)
            for k, c in ((2, (0, 0, 0, 0.6 * a)), (0, (1, 1, 1, a))):
                stages.big_text(dl, ((f.width - w) / 2 + k, y + k), imgui.color_u32(*c), r.level.title, size)
        if self.stage is not None and r.state == "in" and not self.menu_open:
            wrist.of(self.view).show([("Nerves", r.nerves, (220, 214, 200) if r.nerves > 0.34 else (242, 90, 64)),
                                      ("Torch", r.battery, (250, 220, 115))], self.todo())     # (on an arm)
        if not self.note_up:
            self.words(f, f.height * 0.76)
        for n, label in (("use", "Use"), ("torch", "Torch"), ("throw", "Throw"), ("crouch", "Crouch"), ("run", "Run")):
            if n != "throw" or r.hand is not None:
                on = n == "crouch" and self.crouch or n == "run" and self.runs
                self.thumb(self.buttons[n], label, (1, 0.9, 0.5) if on else (1, 1, 1))

    def _prompt(self, f, dl, s):
        u, r = self.target, self.run
        text = u.words if self.keys.touch or self.stage is not None else f"{self.keys.prompt('@use', 'E')}  {u.words}"
        w, h = imgui.calc_text_size(text)
        x, y = (f.width - w) / 2, f.height * 0.56
        dl.add_rect_filled((x - 10 * s, y - 5 * s), (x + w + 10 * s, y + h + 5 * s), imgui.color_u32(0, 0, 0, 0.5), 5.0)
        dl.add_text((x, y), imgui.color_u32(1, 1, 1, 0.95), text)
        if u.kind == "valve":
            k, wide = r.k.get(u.id, 0.0), 120 * s
            dl.add_rect_filled((f.width / 2 - wide / 2, y + h + 9 * s), (f.width / 2 + wide / 2, y + h + 14 * s),
                               imgui.color_u32(0, 0, 0, 0.5), 2.0)
            x = f.width / 2 - wide / 2
            dl.add_rect_filled((x, y + h + 9 * s), (x + wide * k, y + h + 14 * s),
                               imgui.color_u32(0.95, 0.8, 0.4, 0.95), 2.0)

    def todo(self):
        """What there is to do now, in a few words."""
        r, spec = self.run, self.spec
        out = []
        if spec["goal"] == "find":
            out.append(f"Lost things  {r.found} of {spec['count']}")
        elif spec["goal"] == "survive":
            out.append(f"{stages.clock(max(0.0, spec['minutes'] * 60 - r.took), 0)} to go")
        L = r.level
        if L.work:
            one = {"valve": "Wheels", "switch": "Switches", "bell": "Bell"}[L.work]
            done = {"hatch": "The hatch is open", "lift": "The lift has power", "front": "The front doors are open"}
            out.append(f"{one}  {r.works} of {L.need}" if r.works < L.need else
                       done.get(L.exits, "The way out is open"))
        return out

    def _state(self, f, dl, s):
        """Nerves, the torch, and what's in the bag; only what there's something to say about."""
        r, k = self.run, self.keys
        x, y = 22 * s, f.height - 30 * s
        if self.stage is not None or k.touch:
            x, y = (f.width * 0.40, f.height * 0.94) if self.stage is not None else (f.width * 0.15, f.height * 0.30)
        bars = [(r.nerves, (0.86, 0.84, 0.78) if r.nerves > 0.34 else (0.95, 0.35, 0.25), "Nerves", r.nerves < 0.985),
                (r.battery, (0.98, 0.86, 0.45), "Torch", r.torch or r.battery < 0.985),
                (r.wind, (0.55, 0.80, 0.95), "Breath", r.wind < 0.98 or r.breath < 0.98)]
        if r.breath < r.wind:
            bars[2] = (r.breath, *bars[2][1:])
        wide = 116 * s
        for v, c, name, on in bars:
            if not on:
                continue
            w, h = imgui.calc_text_size(name)
            dl.add_rect_filled((x, y), (x + wide, y + 6 * s), imgui.color_u32(0, 0, 0, 0.45), 3.0)
            dl.add_rect_filled((x, y), (x + wide * max(0.0, v), y + 6 * s), imgui.color_u32(*c, 0.9), 3.0)
            dl.add_text((x + wide + 8 * s, y + 3 * s - h / 2), imgui.color_u32(1, 1, 1, 0.7), name)
            y -= 18 * s
        lines = self.todo()
        keys = not k.touch and self.stage is None
        for kind, key, one in (("battery", "R", "Batteries"), ("drink", "H", "Drinks"), ("anchor", "G", "Anchors"),
                               ("key", "", "Keys")):
            if r.bag[kind]:
                lines.append(f"{one}  {r.bag[kind]}" + (f"   [{key}]" if key and keys else ""))
        if r.hand is not None and self.stage is None:
            lines.append(f"In hand: {B.things.LOOSE[r.hand % 6]}   [Q]")
        y = 16 * s
        for q in lines:
            w, h = imgui.calc_text_size(q)
            x = f.width - w - 20 * s if self.stage is None else f.width * 0.64
            dl.add_text((x + 1, y + 1), imgui.color_u32(0, 0, 0, 0.7), q)
            dl.add_text((x, y), imgui.color_u32(1, 1, 1, 0.82), q)
            y += h * 1.3
        n = r.needle()
        if n is not None:                       # a needle, to the nearest anchor
            a, far = n
            c, long = (f.width / 2, 34 * s), 13 * s
            dl.add_circle_filled(c, 18 * s, imgui.color_u32(0, 0, 0, 0.45))
            tip = (c[0] - math.sin(a) * long, c[1] - math.cos(a) * long)
            back = (c[0] + math.sin(a) * long * 0.7, c[1] + math.cos(a) * long * 0.7)
            side = (math.cos(a) * 4 * s, -math.sin(a) * 4 * s)
            dl.add_triangle_filled(tip, (c[0] + side[0], c[1] + side[1]), (c[0] - side[0], c[1] - side[1]),
                                   imgui.color_u32(0.45, 0.80, 1.0, 0.95))
            dl.add_triangle_filled(back, (c[0] + side[0], c[1] + side[1]), (c[0] - side[0], c[1] - side[1]),
                                   imgui.color_u32(0.8, 0.8, 0.8, 0.6))
            text = "Held fast" if r.home else f"{far:.0f} m"
            w, h = imgui.calc_text_size(text)
            dl.add_text((c[0] - w / 2, c[1] + 21 * s), imgui.color_u32(0.8, 0.92, 1.0, 0.85), text)

    def _paper(self, f, dl, s):
        """A note, held up to read."""
        wide = min(f.width * 0.72, 440 * s)
        w, h = imgui.calc_text_size(self.note_up, wrap_width=wide - 60 * s)
        x, y = (f.width - wide) / 2, f.height * 0.42 - h / 2
        dl.add_rect_filled((x + 5 * s, y - 25 * s), (x + wide + 5 * s, y + h + 47 * s),
                           imgui.color_u32(0, 0, 0, 0.45), 3.0)
        dl.add_rect_filled((x, y - 30 * s), (x + wide, y + h + 42 * s), imgui.color_u32(0.88, 0.85, 0.74, 0.97), 3.0)
        for k in range(1, int((h + 60 * s) / (22 * s))):
            yy = y - 30 * s + 22 * s * k
            dl.add_line((x + 14 * s, yy), (x + wide - 14 * s, yy), imgui.color_u32(0.50, 0.58, 0.66, 0.25), 1.0)
        imgui.set_next_window_pos((x + 30 * s, y), imgui.Cond_.always)
        imgui.set_next_window_size((wide - 56 * s, 0))
        imgui.push_style_var(imgui.StyleVar_.window_padding, (0, 0))
        imgui.push_style_color(imgui.Col_.text, (0.10, 0.10, 0.16, 1.0))
        imgui.begin("##paper", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_background
                    | imgui.WindowFlags_.no_inputs | imgui.WindowFlags_.no_saved_settings)
        imgui.text_wrapped(self.note_up)
        imgui.end()
        imgui.pop_style_color()
        imgui.pop_style_var()
        text = "Tap Use to put it away" if self.keys.touch else f"{self.keys.prompt('@use', 'E')}  put it away"
        dl.add_text((x + 30 * s, y + h + 18 * s), imgui.color_u32(0.35, 0.33, 0.30, 0.9), text)
        if self.stage is not None and self.note_t <= 0:
            self.note_up = ""

    def let_go(self):
        if self.note_up:
            self.note_up = ""
            return True
        return False

    def menu_extras(self):
        r = self.run
        imgui.text_wrapped(backrooms.words(self.spec) 
                           + f". Within {round(backrooms.par(self.spec))} minutes is a star.")
        imgui.text_disabled(f"{stages.clock(r.took, 0)} so far. Chances left: {r.chances}")
        if r.read and imgui.tree_node(f"Notes you've read ({len(r.read)})###notes"):
            for t in r.read[-12:]:
                imgui.text_wrapped("-  " + t)
            imgui.tree_pop()

    def ending(self, f):
        r = self.run
        won = r.state in ("won", "funrooms")
        title = "Down the slide" if r.state == "funrooms" else "Out" if won else "Lost"
        self.centred(f, title + "###end", 420)
        if won:
            stages.star_row(backrooms.stars(self.spec, r), size=14 * self.pad.scale)
            for what, got in backrooms.feats(self.spec, r):
                (imgui.text if got else imgui.text_disabled)(("+  " if got else "-  ") + what)
        if r.state == "funrooms":
            imgui.text_wrapped("It goes round, and down, and round again, for longer than there's any room for. "
                               "There's music at the bottom, and it gets nearer. You're nearly sure you can hear "
                               "somebody laughing.")
        elif not won:
            imgui.text_wrapped(r.why)
        imgui.text_disabled(f"{stages.clock(r.took, 0)}, {len(r.read)} note{'s' * (len(r.read) != 1)} read")
        self.end_buttons(won)
        imgui.end()


def play(project, title=None, start=None):
    """Plays a backrooms project in a window of its own. start: "funrooms" to come in by the playrooms, or "poolrooms",
    as somebody does who has stepped through from the hub's fun hall; ANDOPY_START says it too."""
    stages.play(lambda *a: Wanders(*a).arrive(start), project, title)
