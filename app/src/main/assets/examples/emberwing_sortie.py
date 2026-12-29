"""Emberwing Sortie: a scrolling shooter over the sea, a forest, a city and out into space, with a boss at each
end (procibattle's shooter module for the rules and its shmup kit for the craft, drawn with andopy_gui.procgen).

Pick one of four ships: the Interceptor (quick, twin guns), the Striker (a fan of plasma), the Gunship (slow,
a wall of shells, a shield) or the Delta (a laser that goes through things). Clear a whole wave to get
what it carried: weapon power (from three up, homing missiles too), shields, bombs, speed, lives. Gems and near
misses raise the multiplier; losing a ship halves it. Four stages make a campaign; endless goes round again,
harder each time. The game saves as each stage begins, and keeps the best scores.

The ship flies to the right on a wide screen and up on a tall one.

Touch: drag anywhere to move (the ship moves as your finger does, wherever it is), BOMB clears the screen.
Mouse: the ship follows it, the left button fires, the right drops a bomb. Keys: arrows or WASD, Space fires,
B bombs, Shift goes slowly (and shows what can be hit), P pauses. A gamepad: left stick, A or RT fires, X or B bombs,
LT goes slowly.
"""
import math
import random

import numpy as np
from andopy_gui import awards, controls, gl, hud, imgui, prizes, procgen, rumble, saves, scene, talk, touch
from procibattle import shooter as S
from procibattle import voices

GROUND = -9.0                       # how far below you the land is
TILE = 8.0
SHIP_INFO = {"interceptor": ("Interceptor", "Quick, with twin guns that become a row of them.", (0.95, 0.5, 0.5, 0.4)),
             "striker": ("Striker", "A fan of plasma that covers the way ahead.", (0.75, 0.6, 0.95, 0.5)),
             "gunship": ("Gunship", "Slow, but a wall of shells, a shield and three bombs.", (0.5, 0.8, 0.7, 0.9)),
             "delta": ("Delta", "A laser that goes on through whatever it hits. A shield.", (0.8, 0.9, 0.3, 0.6))}
STATS = ("speed", "power", "width", "armour")
GROUNDS = {"ocean": ("ocean", "desert"), "forest": ("forest", "forest"), "city": ("city", "city"),
           "space": ("space", "station")}
LIGHT = {  # sun, ambient, the colour past the edge of the land
    "ocean": ((0.95, 0.9, 0.78), (0.42, 0.46, 0.52), (0.04, 0.14, 0.28)),
    "forest": ((0.95, 0.88, 0.7), (0.4, 0.44, 0.4), (0.06, 0.14, 0.05)),
    "city": ((1.0, 0.7, 0.5), (0.42, 0.36, 0.42), (0.12, 0.09, 0.1)),
    "space": ((0.95, 0.95, 1.0), (0.4, 0.4, 0.52), (0.01, 0.01, 0.03))}
CONTROL = {  # the voice on the radio
    "launch": ["Emberwing, you are clear to go.", "Good hunting, Emberwing.",
               "Control to Emberwing. The sky is yours."],
    "boss": ["Something big ahead. Hit what glows!", "Large contact, dead ahead!", "That's the one we came for."],
    "lost": ["We lost one! Sending the next.", "Ship down! Shake it off.", "Watch their fire, Emberwing!"],
    "phase": ["It's hurt! Keep at it!", "It's changing its attack, look out!"],
    "clear": ["Stage clear. Fine flying.", "That's the way through. On to the next."],
    "won": ["It's over! Come home, Emberwing!", "You did it! Everybody's cheering down here!"],
    "over": ["Emberwing? Emberwing, come in!", "We've lost contact..."],
    "extend": ["Another ship is yours. You earned it."]}
MOODS = {"boss": "scared", "lost": "scared", "won": "happy", "clear": "happy", "over": "sad", "extend": "happy"}
PRIORITY = {"launch": 1, "boss": 4, "lost": 3, "phase": 2, "clear": 4, "won": 5, "over": 5, "extend": 1}
CUPS = awards.Awards("emberwing_sortie", [
    awards.Award("sea", "Through the Gate", "Clear a stage", icon="quest"),
    awards.Award("whole", "Not a Feather Singed", "Clear a stage without losing a ship", icon="defence"),
    awards.Award("frugal", "Saved for Later", "Clear a stage without a bomb", icon="bomb"),
    awards.Award("home", "Home Again", "Finish the campaign", icon="home"),
    awards.Award("hard", "Ember in the Dark", "Finish the campaign on hard", icon="danger"),
    awards.Award("hangar", "Whole Hangar", "Clear a stage in each of the four ships", icon="favourite", goal=4),
    awards.Award("graze", "Close Enough to Touch", "50 near misses in one run", icon="speed", goal=50),
    awards.Award("bosses", "The Bigger They Are", "Bring down 10 bosses", icon="boss", goal=10),
    awards.Award("kills", "Clear Skies", "Bring down 1,000 foes", icon="attack", goal=1000),
    awards.Award("around", "Once More Around", "Go through the stages twice in an endless run", icon="refresh")])
KEYS_HELP = "Arrows or WASD fly, Space fires, B bombs, Shift goes slowly, P pauses."

view = gl.window("Emberwing Sortie")
ui = imgui.Renderer(view)
pad = touch.layer(view)
bomb_btn = pad.button((0.86, 0.72, 1.0, 1.0), name="bomb")       # buttons first: they win over the drag
pause_btn = pad.button((0.92, 0.0, 1.0, 0.13), name="pause")
fly = pad.drag((0.0, 0.0, 1.0, 1.0))
ctl = controls.Controls(view, lock=False)
ctl.pads.bind({"a": ("space", "Fire"), "rt": ("space", ""), "x": ("b", "Bomb"), "b": ("b", ""),
               "lt": ("shift_l", "Slowly"), "lb": ("shift_l", ""), "start": ("Escape", "Pause")})
keys, tapped = ctl.held, ctl.tapped


# --------------------------------------------------------------------------- pictures and sounds made here

def shot_sheet():
    """The shots: bright in the middle with a dark edge, so that they show on any ground."""
    n = 64
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    x, y = (x + 0.5) / n * 2 - 1, (y + 0.5) / n * 2 - 1
    d = np.sqrt(x * x + y * y)

    def ball(colour, core=0.42):
        out = np.zeros((n, n, 4), np.float32)
        k = np.clip((d - core) / 0.12, 0, 1)[..., None]
        out[..., :3] = (1 - k) * np.array((255, 255, 255)) + k * np.array(colour)
        dark = np.clip((d - 0.78) / 0.1, 0, 1)[..., None]
        out[..., :3] = out[..., :3] * (1 - dark) + np.array(colour) * 0.25 * dark
        out[..., 3] = np.clip((0.98 - d) / 0.08, 0, 1) * 255
        return out.clip(0, 255).astype(np.uint8)

    def glow(colour, power=1.6):
        out = np.zeros((n, n, 4), np.float32)
        a = np.clip(1 - d, 0, 1) ** power
        hot = np.clip(a * 2.2 - 0.9, 0, 1)[..., None]
        out[..., :3] = np.array(colour) * (1 - hot) + 255 * hot
        out[..., 3] = np.clip(a * 1.9, 0, 1) * 255
        return out.clip(0, 255).astype(np.uint8)

    soft = np.zeros((n, n, 4), np.uint8)
    soft[..., :3] = 255
    soft[..., 3] = (np.clip(1 - d, 0, 1) ** 1.3 * 255).astype(np.uint8)
    ring = np.zeros((n, n, 4), np.uint8)
    ring[..., :3] = 255
    ring[..., 3] = (np.clip(1 - np.abs(d - 0.85) / 0.1, 0, 1) * 255).astype(np.uint8)
    return procgen.SpriteSheet([glow((255, 200, 60)), glow((60, 255, 120)), glow((70, 210, 255)), glow((255, 130, 40)),
                                ball((255, 60, 150)), ball((255, 150, 30)), ball((170, 80, 255)), ball((255, 50, 50)),
                                soft, ring])


FRAMES = {"shot": 0, "plasma": 1, "laser": 2, "missile": 3, "orb": 4, "amber": 5, "violet": 6, "needle": 7}
SHAPES = {"shot": (0.26, 0.85), "plasma": (0.3, 0.7), "laser": (0.3, 1.9), "missile": (0.35, 0.8),
          "orb": (0.36, 0.36), "amber": (0.38, 0.38), "violet": (0.34, 0.34), "needle": (0.27, 0.6)}   # half sizes
SOFT, RING = 8, 9


def zap(top, low, seconds=0.09, buzz=0.0):
    """A shot's sound: a tone that falls from top to low (Hz)."""
    t = np.arange(int(22050 * seconds)) / 22050
    f = low + (top - low) * np.exp(-t / (seconds * 0.35))
    ph = 2 * np.pi * np.cumsum(f) / 22050
    x = np.sin(ph) + buzz * np.sign(np.sin(ph * 0.5))
    return (x / (1 + buzz) * np.exp(-t / (seconds * 0.4)) * 14000).astype(np.int16)


class Zaps:
    """The guns' sounds, made once (nothing without an audio device)."""

    def __init__(self):
        a = procgen.audio()
        mk = (lambda d: a.Sound.from_samples(d, rate=22050, channels=1)) if a is not None else lambda d: None
        self.sounds = {"interceptor": mk(zap(1500, 500)), "striker": mk(zap(900, 260, 0.11, 0.4)),
                       "gunship": mk(zap(520, 140, 0.12, 0.9)), "delta": mk(zap(2400, 1100, 0.12)),
                       "orb": mk(zap(700, 380, 0.08)), "hit": mk(zap(320, 120, 0.05, 1.0)),
                       "graze": mk(zap(2600, 3000, 0.04))}
        self.last = {}

    def play(self, name, volume, now, gap=0.07):
        s = self.sounds.get(name)
        if s is not None and now - self.last.get(name, -1.0) > gap:
            self.last[name] = now
            s.play(volume=volume)


# --------------------------------------------------------------------------- the game

class Game:
    def __init__(self):
        self.state = "title"                # title, hangar, scores, loading, play, clear, end, paused
        self.slot = saves.Slot("emberwing_sortie")
        self.book = saves.Slot("emberwing_sortie_scores")
        self.scores = self.book.read() or {}
        self.ship, self.level, self.mode = "interceptor", "normal", "campaign"
        self.auto = True                    # fire without being asked
        self.radio = talk.Radio(gap=8.0, priority=PRIORITY)
        self.speak = True
        self.control = None
        self.cam = scene.Camera(fov=38, near=1.0, far=220)
        self.fit, self.wide = None, True
        self.t = 0.0
        self.models, self.rows = {}, {}
        self.loader = self.run = self.zaps = self.sheet = self.tune = None
        self.by_mouse, self.last_pointer = False, None
        self.owed = (0.0, 0.0)              # how far your finger is ahead of the ship
        self.metres = 0.06                  # a pixel, in the field (camera() measures it)
        self.place = None

    # -- starting

    def start(self, run):
        self.run = run
        run.ask = prizes.death
        self.radio.stop()
        if self.control is None:
            self.control = voices.Barks(voices.voice("woman", 5), voices.Language(5, style="bright"), CONTROL, True,
                                        MOODS, 5)
        self.load()

    def load(self):
        name = S.STAGE_NAMES[self.run.theme]
        self.loader = procgen.Loader(self.build(), f"Flying to {name}")
        self.state = "loading"

    def build(self):
        """Makes the stage's craft and land a step at a time: a generator for procgen.Loader."""
        theme = self.run.theme
        yield 0.0, "Painting the craft"
        procgen.texture("arcade")
        if self.sheet is None:
            self.sheet, self.zaps = shot_sheet(), Zaps()
        kinds = [("ship", self.run.ship)] + [("enemy", k) for k in S.POOLS[theme] + ["carrier", "drone", "kamikaze"]]
        kinds += [("enemy", "turret_pod"), ("boss", S.BOSS_OF[theme])]
        kinds += [("pickup", k) for k in ("weapon", "shield", "speed", "bomb", "life", "score_gem", "coin")]
        for n, (what, k) in enumerate(kinds):
            if (what, k) not in self.models:
                yield 0.1 + 0.5 * n / len(kinds), "Building the craft"
                self.models[what, k] = procgen.Rig(procgen.build(f"shmup/{what}", k))
        self.rows = {}
        for k in range(9):                                      # rows of land, seven squares wide
            yield 0.6 + 0.035 * k, "Laying out the land"
            kind = GROUNDS[theme][k >= 6]
            placed = []
            for c in range(7):
                rng = random.Random(f"{theme}-{k}-{c}")
                turn = 0.0 if kind == "station" else 90.0 * rng.randrange(4)
                placed.append((procgen.build("shmup/backdrop", kind, rng.randrange(5)),
                               procgen.yaw_matrix((c - 3) * TILE, 0.0, 0.0, turn)))
            self.rows[k] = procgen.Static.merge(placed)
        yield 0.95, "Checking the sounds"
        for k in range(3):
            procgen.effect("explosion", k)
        for name in ("explosion", "small_explosion", "missile_launch", "shield_hit", "shield_up", "gem", "coin",
                     "level_up", "alarm", "magic_explosion", "ricochet"):
            procgen.sound(name)
        yield 1.0, "Ready"

    def begin(self):
        """The stage starts: save, and off."""
        run = self.run
        self.fx = procgen.Effects()
        self.pops, self.msg, self.msg_t = [], "", 0.0
        self.shake, self.flash, self.wait, self.tally = 0.0, 0.0, 0.0, []
        self.whole, self.bombed = True, False       # no ship lost, no bomb dropped: for the achievements
        self.state = "play"
        self.slot.write(run.save(), f"{S.STAGE_NAMES[run.theme]}, {run.score:,} points")
        if self.tune is None:
            self.tune = procgen.AdaptiveMusic("battle", 7, volume=0.3, intensity=0.3)
        self.tune.set(0.3 + 0.1 * run.stage)
        loop = f" (round {run.loop + 1})" if run.loop else ""
        self.say(f"Stage {run.stage + 1}: {S.STAGE_NAMES[run.theme]}{loop}", 3.5)
        self.talk("launch")
        self.clouds = [(random.uniform(-26, 26), random.uniform(0, 70), random.uniform(5, 12), random.uniform(0.1, 0.3))
                       for _ in range(12)]
        fly.take()
        self.owed = (0.0, 0.0)

    def stop(self):
        self.radio.stop()
        if self.tune is not None:
            self.tune.stop()
            self.tune = None

    def say(self, text, seconds=2.5):
        self.msg, self.msg_t = text, seconds

    def talk(self, event):
        self.radio.mode = "speak" if self.speak else "text"
        self.radio.say(self.control, event, "Control", event in ("boss", "clear", "won", "over"))

    # -- playing

    def steer(self, f, dt):
        """What the player wants, as run.step()'s arguments."""
        pads = ctl.pads
        slow = "shift_l" in keys or "shift_r" in keys
        drag = fly.take()
        want = {"fire": self.auto or "space" in keys or "z" in keys, "focus": slow,
                "bomb": bomb_btn.pressed or "b" in tapped or "x" in tapped}
        if pads.active:
            sx, sy = pads.state.stick("l")
            held = pads.state.buttons
            sx += ("right" in held) - ("left" in held)
            sy += ("down" in held) - ("up" in held)
            want["move"] = self.field(sx, sy)
            return want
        sx = ("right" in keys or "d" in keys) - ("left" in keys or "a" in keys)
        sy = ("down" in keys or "s" in keys) - ("up" in keys or "w" in keys)
        if sx or sy:
            self.by_mouse = False
            want["move"] = self.field(sx, sy)
        elif ctl.touch:
            k = self.metres * 1.25
            dx, dz = self.field(drag[0] * k, drag[1] * k)
            want["nudge"] = self.owed = (self.owed[0] + dx, self.owed[1] + dz)
        else:
            at = ctl.pointer
            if at is not None and at != self.last_pointer:
                self.by_mouse, self.last_pointer = True, at
            want["fire"] = want["fire"] or ctl.down(1)
            want["bomb"] = want["bomb"] or ctl.tap(3)
            if self.by_mouse:
                hit = procgen.ray_plane(*procgen.screen_ray(self.cam, f, *at))
                if hit is not None:
                    p, k = self.run.player, min(1.0, dt * 14.0)
                    want["nudge"] = ((hit[0] - p.x) * k, (hit[2] - p.z) * k)
        return want

    def field(self, sx, sy):
        """A move on the screen (right, down) as one in the field (across, along)."""
        return (-sy, sx) if self.wide else (-sx, -sy)

    def play(self, f, dt):
        if "p" in tapped or "escape" in tapped or pause_btn.pressed:
            self.state = "paused"
            return
        run = self.run
        if self.state == "play":
            x, z = run.player.x, run.player.z
            want = self.steer(f, dt)
            run.step(dt, **want)
            # a finger faster than the ship: what's left of the way comes over the next frames
            left = [(o - went) * max(0.0, 1.0 - dt * 2.0) if (o - went) * o > 0 else 0.0
                    for o, went in zip(self.owed, (run.player.x - x, run.player.z - z))]
            self.owed = tuple(left) if ctl.touch and run.player.dead <= 0 and "nudge" in want else (0.0, 0.0)
        for e in run.pop_events():
            self.event(e)
        if run.state == "clear" or run.state in ("over", "won"):
            self.wait += dt
            if self.wait > (4.5 if run.state == "clear" else 3.0):
                if run.state == "clear":
                    run.next_stage()
                    self.load()
                else:
                    self.finish()

    def finish(self):
        """The run is over: into the book with it."""
        run = self.run
        table = self.scores.setdefault(f"{run.mode} {run.level}", [])
        entry = [run.score, run.ship, run.stage + 1 + len(S.STAGES) * run.loop]
        table.append(entry)
        table.sort(key=lambda e: -e[0])
        del table[8:]
        self.place = next((k + 1 for k, e in enumerate(table) if e is entry), None)
        self.book.write(self.scores)
        self.slot.clear()
        self.stop()
        self.state = "end"

    def best(self):
        table = self.scores.get(f"{self.run.mode} {self.run.level}")
        return max(self.run.score, table[0][0] if table else 0)

    def event(self, e):
        kind, fx, now = e[0], self.fx, self.t
        at = lambda x, z: np.array((x, 0.6, z), np.float32)  # noqa: E731
        if kind == "shot":
            self.zaps.play(e[1], 0.16, now)
        elif kind == "missile":
            self.sound("missile_launch", 0.12, 1.5)
        elif kind == "orb":
            self.zaps.play("orb", 0.12, now, 0.12)
        elif kind in ("hit", "weak"):
            fx.spawn("impact" if kind == "hit" else "sparks", at(*e[1:3]), 1.0 if kind == "hit" else 1.8, speed=1.8)
            self.zaps.play("hit", 0.1 if kind == "hit" else 0.2, now, 0.09)
        elif kind == "graze":
            CUPS.best("graze", self.run.grazes)
            self.zaps.play("graze", 0.1, now, 0.1)
        elif kind == "kill":
            big = {"bomber": 5.0, "carrier": 9.0, "saucer": 3.6, "turret_pod": 3.6}.get(e[1], 2.8)
            y = GROUND + 1 if e[1] == "turret_pod" else 0.0
            pos = self.ground(e[2], e[3]) + (0, 1, 0) if y else at(e[2], e[3])
            fx.spawn("explosion", pos, big, speed=1.3, seed=random.randrange(3))
            self.sound("explosion" if big > 4 else "small_explosion", 0.4 if big > 4 else 0.28)
            self.shake = max(self.shake, 0.06 * big)
            CUPS.add("kills")
            if big > 4:
                rumble.play("explosion", 0.5)
        elif kind == "gun":
            fx.spawn("explosion", at(*e[1:]), 4.0)
            self.sound("explosion", 0.4)
            self.shake = 0.3
        elif kind == "wave":
            self.pops.append([e[1], e[2], f"Wave! +{100 * e[3] * int(self.run.mult)}", 0.0])
        elif kind == "take":
            words = {"weapon": f"Weapon power {self.run.power}", "shield": "Shield", "speed": "Speed up",
                     "bomb": "Bomb", "life": "Another ship!", "coin": "Coin"}
            p = self.run.player
            if e[1] in words:
                self.pops.append([p.x, p.z + 1.5, words[e[1]], 0.0])
            name, vol = {"score_gem": ("gem", 0.12), "coin": ("coin", 0.4), "shield": ("shield_up", 0.4)}.get(
                e[1], ("level_up", 0.35))
            self.sound(name, vol)
        elif kind == "shield":
            fx.spawn("shield_flare", at(*e[1:]), 5.0)
            self.sound("shield_hit", 0.6)
            rumble.play("block")
            self.shake = 0.3
        elif kind == "lost":
            fx.spawn("explosion", at(*e[1:]), 6.0)
            fx.spawn("debris", at(*e[1:]), 4.0)
            self.sound("explosion", 0.7)
            self.shake, self.flash = 0.8, 0.5
            self.whole = False
            rumble.play("crash")
            if self.run.lives > 0:
                self.talk("lost")
        elif kind == "bomb":
            for k in range(14):
                a, r = k * 2.4, 2.0 + k * 1.1
                fx.spawn("explosion", at(math.sin(a) * r * 0.6, e[2] + 6 + math.cos(a) * r), random.uniform(5, 9),
                         speed=random.uniform(0.7, 1.5), seed=k % 3)
            self.sound("magic_explosion", 0.7)
            self.shake, self.flash = 1.0, 0.8
            self.bombed = True
            rumble.play("explosion", 0.9)
        elif kind == "boss":
            self.say(S.BOSS_NAMES[e[1]], 3.5)
            self.sound("alarm", 0.4)
            self.talk("boss")
            self.tune.set(1.0)
        elif kind == "phase":
            self.sound("explosion", 0.6)
            for _ in range(5):
                fx.spawn("explosion", at(e[2] + random.uniform(-3, 3), e[3] + random.uniform(-4, 4)), 4.5)
            self.shake = 0.6
            rumble.play("explosion", 0.5)
            self.talk("phase")
        elif kind == "bossdown":
            for k in range(16):
                fx.spawn("explosion", at(e[2] + random.uniform(-4, 4), e[3] + random.uniform(-7, 7)),
                         random.uniform(4, 9), speed=random.uniform(0.5, 1.2), seed=k % 3)
            fx.spawn("firework_ring", at(e[2], e[3]), 24.0)
            self.sound("explosion", 0.9)
            self.shake, self.flash = 1.6, 1.0
            rumble.play("explosion")
            CUPS.add("bosses")
        elif kind in ("clear", "won"):
            run = self.run
            self.trophies(run, kind)
            self.tally = [f"Bombs left  {run.bombs} x 5,000", f"Ships left  {run.lives} x 10,000",
                          f"Near misses  {run.grazes}", f"Score  {run.score:,}"]
            self.say("Stage clear!" if kind == "clear" else "The High Dark is quiet", 4.5)
            self.talk(kind)
            self.tune.stinger("victory")
            self.tune.set(0.2)
        elif kind == "extend":
            self.say("Another ship!")
            self.talk("extend")
        elif kind == "over":
            self.say("Game over", 4.0)
            self.talk("over")
            self.tune.stinger("defeat")
            self.tune.set(0.0)

    def trophies(self, run, kind):
        """The achievements a finished stage can bring."""
        CUPS.unlock("sea")
        CUPS.collect("hangar", run.ship)
        if self.whole:
            CUPS.unlock("whole")
        if not self.bombed:
            CUPS.unlock("frugal")
        if kind == "won":
            CUPS.unlock("home")
            if run.level == "hard":
                CUPS.unlock("hard")
        if run.loop >= 1 and run.stage + 1 == len(S.STAGES):
            CUPS.unlock("around")

    def sound(self, name, volume, pitch=1.0):
        procgen.play(name, volume, pitch * random.uniform(0.94, 1.06))

    # -- the camera and the land

    def camera(self, f):
        """Above the field, leaning back a little, as near as shows all of it whatever the window's shape."""
        shape = round(f.width / max(1, f.height), 3)
        if self.fit is None or self.fit[0] != shape:
            self.wide = shape > 1.0
            self.cam.up = np.array((1.0, 0.0, 0.0) if self.wide else (0.0, 0.0, 1.0), np.float32)
            back = np.array((-0.26, 0, 0) if self.wide else (0, 0, -0.26), np.float32)
            lo, hi = 10.0, 140.0
            w, n = S.HALF_W + 0.6, S.HALF_L + 0.5
            corners = [(x, 0.0, z) for x in (-w, w) for z in (-n, n)]
            for _ in range(18):
                h = (lo + hi) / 2
                self.cam.position, self.cam.target = back * h + (0, h, 0), np.zeros(3, np.float32)
                pts = [procgen.project(self.cam, f, c) for c in corners]
                ok = all(p is not None and 0 <= p[0] <= f.width and 0 <= p[1] <= f.height for p in pts)
                lo, hi = (lo, h) if ok else (h, hi)
            self.fit = (shape, back * hi + (0, hi, 0))
        eye = self.fit[1]
        s = self.shake
        jolt = np.array((random.uniform(-s, s), 0, random.uniform(-s, s)), np.float32) if s > 0.01 else np.zeros(3)
        self.cam.position, self.cam.target = eye + jolt, jolt
        a, b = (procgen.project(self.cam, f, (0, 0, z)) for z in (-4.0, 4.0))
        self.metres = 8.0 / max(1.0, math.hypot(b[0] - a[0], b[1] - a[1]))

    def ground(self, x, z):
        """The place on the land that shows just under (x, z) in the field, seen from the camera."""
        eye = self.fit[1]
        k = (eye[1] - GROUND) / eye[1]
        return eye + (np.array((x, 0.0, z), np.float32) - eye) * k

    def draw_world(self, f, dt):
        run, r = self.run, procgen.renderer()
        self.camera(f)
        sun, ambient, far = LIGHT[run.theme]
        r.lights = procgen.Lights((-0.45, -1.0, 0.35), sun, ambient)
        scene.clear(far + (1,))
        r.begin(self.cam, f)
        # the land goes by as fast, seen from here, as the guns standing on it do
        k = (self.fit[1][1] - GROUND) / self.fit[1][1]
        off = self.ground(0.0, 0.0)
        gone = run.scroll * k
        first = int((gone - 56.0) // TILE)
        late = run.t > run.boss_at - 14.0
        for n in range(first, first + 15):
            z = off[2] + n * TILE - gone
            if run.theme == "space":
                kind = 6 + n % 3 if 14 < n % 40 < 26 else n % 6
            else:
                kind = 6 + n % 3 if late and n - first > 12 or n in self.beach else n % 6
                if kind >= 6:
                    self.beach.add(n)
            self.rows[kind].draw(r, scene.translate(off[0], GROUND, z))
        self.shadows(r)
        flat = self.flat
        if run.theme != "space":                                # clouds, between you and the land
            cs = [(x, (z - run.scroll * 1.6) % 70 - 30, s, a) for x, z, s, a in self.clouds]
            flat(r, [(x, z) for x, z, _, _ in cs], [(s * 1.4, s) for _, _, s, _ in cs], SOFT,
                 [(1, 1, 1, a) for *_, a in cs], y=-4.0)
        for i in run.items:
            size = 0.6 if i.kind == "score_gem" else 1.35
            spin = self.t * 3.0 if i.kind == "score_gem" else math.sin(self.t * 3.0) * 0.5
            m = scene.translate(i.x, 0.3, i.z) @ self.face @ scene.scale(size) @ scene.translate(0, -0.8, 0)
            self.models["pickup", i.kind].draw(r, m, joints={"spinner": spin})
        for foe in run.foes:
            if foe is run.boss:
                self.draw_boss(r, foe)
            elif foe.hp > 0:
                self.draw_foe(r, foe)
        self.draw_ship(r)
        self.draw_shots(r)
        self.fx.draw(r)
        r.end()

    def shadows(self, r):
        run = self.run
        things = [(f.x, f.z, f.r * 1.6) for f in run.foes if f is not run.boss and f.kind != "turret_pod"]
        if run.boss is not None and run.boss.hp > 0:
            things += [(x, z, c * 1.3) for x, z, c in run.boss_circles()]
        if run.player.dead <= 0:
            things.append((run.player.x, run.player.z, 1.8))
        at = [self.ground(x, z) for x, z, _ in things]
        self.flat(r, [(p[0] - 3.0, p[2] + 2.0) for p in at], [(s, s) for *_, s in things], SOFT, (0, 0, 0, 0.5),
                  y=GROUND + (2.6 if run.theme == "city" else 0.2))

    def flat(self, r, at, sizes, frames, colours, y=0.35, ahead=None):
        """Pictures lying flat in the field: at [(x, z)], sizes [(half across, half along)], ahead: [(vx, vz)] the way
        each points."""
        if not at:
            return
        c = np.asarray(at, np.float32)
        s = np.asarray(sizes, np.float32)
        d = np.tile(np.array((0.0, 1.0), np.float32), (len(c), 1)) if ahead is None else np.asarray(ahead, np.float32)
        d = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
        long, side = d * s[:, 1:], np.stack([d[:, 1], -d[:, 0]], 1) * s[:, :1]
        q = np.stack([c - side - long, c + side - long, c + side + long, c - side + long], 1)
        corners = np.empty((len(c), 4, 3), np.float32)
        corners[..., 0], corners[..., 1], corners[..., 2] = q[..., 0], y, q[..., 1]
        r.quads(self.sheet, corners, frames, colours)

    def draw_foe(self, r, foe):
        rig = self.models["enemy", foe.kind]
        glow = 1.0 + foe.flash * 1.6
        tint = (glow, glow, glow, 1)
        if foe.kind == "turret_pod":
            p = self.ground(foe.x, foe.z)
            rig.draw(r, scene.translate(*p) @ scene.scale(1.25), turn={"turret": foe.yaw}, tint=tint)
            return
        m = procgen.yaw_matrix(foe.x, 0.0, foe.z, math.degrees(foe.yaw), 1.1)
        if foe.kind == "fighter":
            m = m @ scene.rotate_z(foe.side * (35.0 if foe.t > 1.9 and abs(foe.vx) > 2 else 0.0))
        elif foe.kind == "mine":
            m = m @ scene.rotate_x(foe.t * 40.0)
        spins = any(j["part"] == "spinner" for j in rig.model.meta.get("joints", []))
        rig.draw(r, m, joints={"spinner": foe.t * 5.0} if spins else None, tint=tint)

    def draw_boss(self, r, b):
        if b.hp <= 0:
            return
        rig = self.models["boss", b.kind]
        glow = 1.0 + b.flash * 0.35
        p = self.run.player
        turn = {g.name: math.atan2(b.x + g.x - p.x, b.z + g.z - p.z) for g in b.guns}
        joints = {f"seg_{k}": a for k, a in enumerate(b.bend)} if b.kind == "serpent" else None
        gone = [g.name for g in b.guns if g.hp <= 0]
        m = procgen.yaw_matrix(b.x, {"serpent": -0.3, "mothership": -1.6}.get(b.kind, -2.4), b.z, math.degrees(b.yaw))
        rig.draw(r, m, joints=joints, turn=turn, hide=gone, tint=(glow, glow, glow, 1))
        for g in b.guns:
            if g.hp <= 0 and random.random() < 0.08:
                self.fx.spawn("smoke", (b.x + g.x, 1.5, b.z + g.z), 2.2, color=(0.3, 0.3, 0.3, 0.7))
        x, z, size = S.BOSS_WEAK[b.kind]                        # where to aim
        if b.ready:
            beat = 0.5 + 0.5 * math.sin(self.t * 7.0)
            self.flat(r, [(b.x + x, b.z + z)], [(size * (1 + 0.12 * beat),) * 2], RING,
                      (1, 0.35, 0.2, 0.4 + 0.5 * beat), y=0.9)

    def draw_ship(self, r):
        run, p = self.run, self.run.player
        if p.dead > 0:
            return
        if p.safe <= 0 or int(self.t * 14) % 2 or p.bombing > 0:
            m = scene.translate(p.x, 0.0, p.z) @ scene.rotate_z(math.degrees(-p.bank * 0.65))
            self.models["ship", run.ship].draw(r, m)
        flick = random.uniform(0.75, 1.1)
        self.flat(r, [(p.x, p.z - 2.1)], [(0.32, 0.85 * flick)], FRAMES["laser"], (1, 1, 1, 0.9), y=0.0)
        if run.shield:
            self.flat(r, [(p.x, p.z)], [(2.0, 2.0)], RING, (0.4, 0.8, 1.0, 0.25 + 0.15 * run.shield))
        if "shift_l" in keys or "shift_r" in keys:              # going slowly: exactly what can be hit
            self.flat(r, [(p.x, p.z)], [(run.hitbox + 0.12,) * 2], FRAMES["orb"], (1, 1, 1, 1), y=0.8)

    def draw_shots(self, r):
        for things, y in ((self.run.shots, 0.2), (self.run.orbs, 0.5)):
            self.flat(r, [(s.x, s.z) for s in things], [SHAPES[s.kind] for s in things],
                      [FRAMES[s.kind] for s in things], (1, 1, 1, 1), y=y, ahead=[(s.vx, s.vz) for s in things])
        for s in self.run.shots:
            if s.kind == "missile" and random.random() < 0.3:
                self.fx.spawn("smoke", (s.x, 0.1, s.z), 0.7, color=(0.8, 0.8, 0.8, 0.5), speed=2.0)

    # -- what's on the screen

    def hud(self, f):
        run, w, h = self.run, f.width, f.height
        dl = imgui.get_foreground_draw_list()
        k = max(0.8, min(1.6, min(w, h) / 560))
        white = (240, 240, 235)
        hud.text(dl, (14, 10), white, f"{run.score:,}", 26 * k)
        hud.text(dl, (14, 10 + 30 * k), (180, 190, 200), f"best {self.best():,}", 14 * k)
        hud.text(dl, (14, 10 + 50 * k), (255, 215, 90), f"x{int(run.mult)}", 22 * k)
        hud.bar(dl, (14 + 34 * k, 10 + 58 * k, 14 + 110 * k, 10 + 66 * k),
                run.mult % 1.0 if run.mult < S.MAX_MULT else 1, colour=(250, 200, 70))
        y = h - 30 * k
        for label, n, colour in (("Ships", run.lives, (120, 200, 255)), ("Bombs", run.bombs, (255, 170, 80)),
                                 ("Power", run.power, (255, 110, 110)), ("Shield", run.shield, (110, 230, 255))):
            hud.text(dl, (14, y), (190, 195, 205), label, 14 * k)
            for i in range(min(n, 8)):
                c = (14 + (58 + i * 15) * k, y + 8 * k)
                dl.add_circle_filled(c, 5.5 * k, hud.col(colour))
            if n > 8:
                hud.text(dl, (14 + (58 + 8 * 15) * k, y), white, f"+{n - 8}", 14 * k)
            y -= 20 * k
        b = run.boss
        if b is not None and b.hp > 0:
            x0, x1 = w * 0.3, w * 0.7
            hud.text(dl, (w / 2, 16 * k), white, S.BOSS_NAMES[b.kind], 17 * k, centre=True)
            hud.bar(dl, (x0, 28 * k, x1, 40 * k), b.hp / b.full, colour=(200, 60, 200))
            n = len(S.BOSS_PLANS[b.kind])
            for i in range(1, n):
                x = x0 + (x1 - x0) * i / n
                dl.add_line((x, 28 * k), (x, 40 * k), hud.col(white, 0.7), 2)
        if self.msg_t > 0:
            hud.text(dl, (w / 2, h * 0.3), (255, 240, 170), self.msg, 32 * k, centre=True,
                     alpha=min(1.0, self.msg_t * 2))
        if run.state in ("clear", "won"):
            for i, line in enumerate(self.tally):
                if self.wait > 0.6 + 0.4 * i:
                    hud.text(dl, (w / 2, h * 0.42 + i * 26 * k), white, line, 19 * k, centre=True)
        for x, z, text, t in self.pops:
            at = procgen.project(self.cam, f, (x, 1.0, z))
            if at is not None:
                hud.text(dl, (at[0], at[1] - 30 * k * t), (255, 235, 140), text, 16 * k, centre=True,
                         alpha=min(1.0, 2.4 - t * 2))
        self.radio.draw(f, (w * 0.5, h - (66 if self.wide else 190) * k), min(w * 0.45, 460))
        if self.flash > 0.02:
            dl.add_rect_filled((0, 0), (w, h), imgui.color_u32(1, 1, 1, min(0.6, self.flash * 0.6)))
        if ctl.touch:
            for btn, label, colour in ((bomb_btn, "BOMB", (255, 150, 60)), (pause_btn, "II", (220, 220, 220))):
                x0, y0, x1, y1 = btn.rect()
                c = ((x0 + x1) / 2, (y0 + y1) / 2)
                dl.add_circle_filled(c, min(x1 - x0, y1 - y0) * 0.4, hud.col(colour, 0.5 if btn.held else 0.25))
                hud.text(dl, c, white, label, 15 * k, centre=True)

    # -- the menus

    def window(self, f, title, width=420, x=0.5):
        imgui.set_next_window_pos((f.width * x, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(width, f.width - 16), 0))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize)

    def title(self, f):
        self.window(f, "Emberwing Sortie")
        imgui.text_wrapped("Over the sea, the forest and the burning city, and out into the dark. "
                           "Something waits at the end of each.")
        pick = saves.menu(self.slot, "Fly")
        if pick == "continue":
            data = self.slot.read()
            if data is not None:
                self.start(S.Run.load(data))
        elif pick == "new":
            self.state = "hangar"
        CUPS.menu()
        if imgui.button("Best scores", (-1, 40)):
            self.state = "scores"
        _, self.auto = imgui.checkbox("fire by itself", self.auto)
        _, self.speak = imgui.checkbox("voices on the radio", self.speak)
        controls.option(ctl)
        imgui.text_wrapped("Drag anywhere to fly; BOMB clears the screen." if ctl.touch else
                           "The ship follows the mouse; the left button fires, the right bombs. " + KEYS_HELP)
        imgui.end()

    def hangar(self, f):
        self.window(f, "Choose your ship", 460, 0.5 if f.width < f.height else 0.3)
        for k in S.SHIPS:
            name, about, stats = SHIP_INFO[k]
            if imgui.radio_button(name, self.ship == k):
                self.ship = k
        name, about, stats = SHIP_INFO[self.ship]
        imgui.separator()
        imgui.text_wrapped(about)
        for label, v in zip(STATS, stats):
            imgui.progress_bar(v, (-1, 16), label)
        for label, field, options in (("level", "level", list(S.LEVELS)), ("mode", "mode", ["campaign", "endless"])):
            i = options.index(getattr(self, field))
            _, i = imgui.combo(label, i, options)
            setattr(self, field, options[i])
        go = imgui.button("Launch", (-1, 48))
        imgui.set_item_default_focus()
        if go:
            self.start(S.Run(random.randrange(10_000), self.ship, self.level, self.mode))
        if imgui.button("Back", (-1, 36)) or "escape" in tapped:
            self.state = "title"
        imgui.end()

    def show_ship(self, f):
        """The ship being chosen, turning beside the hangar's window."""
        key = ("ship", self.ship)
        if key not in self.models:
            self.models[key] = procgen.Rig(procgen.build("shmup/ship", self.ship))
        r = procgen.renderer()
        r.lights = procgen.Lights((-0.5, -1.0, -0.4), (1.0, 0.95, 0.85), (0.4, 0.42, 0.5))
        cam = scene.Camera(position=(0, 4.2, -7.0), target=(2.3, 0, 0), fov=40, near=0.1, far=50)
        r.begin(cam, f)
        self.models[key].draw(r, scene.rotate_y(self.t * 40.0) @ scene.rotate_z(math.sin(self.t) * 12.0))
        r.end()

    def table(self, name):
        rows = self.scores.get(name, [])
        if not rows:
            imgui.text_disabled("Nobody yet.")
        for k, (score, ship, stage) in enumerate(rows):
            imgui.text(f"{k + 1}.  {score:>10,}   {SHIP_INFO[ship][0]}, stage {stage}")

    def score_window(self, f):
        self.window(f, "Best scores")
        names = [f"{m} {lv}" for m in ("campaign", "endless") for lv in S.LEVELS]
        for name in [n for n in names if self.scores.get(n)] or names[1:2]:
            imgui.separator_text(name)
            self.table(name)
        if imgui.button("Back", (-1, 40)) or "escape" in tapped:
            self.state = "title"
        imgui.set_item_default_focus()
        imgui.end()

    def paused(self, f):
        self.window(f, "Paused", 320)
        go = imgui.button("Resume", (-1, 44))
        imgui.set_item_default_focus()
        if go or "p" in tapped or "escape" in tapped:
            self.state = "play"
        _, self.auto = imgui.checkbox("fire by itself", self.auto)
        controls.option(ctl)
        imgui.text_wrapped("The game is saved as each stage begins.")
        if imgui.button("Quit to the title", (-1, 40)):
            self.stop()
            self.state = "title"
        imgui.end()

    def end(self, f):
        run = self.run
        self.window(f, "Home again" if run.state == "won" else "Game over")
        imgui.text(f"Score  {run.score:,}")
        imgui.text(f"{run.kills} brought down")
        if self.place == 1:
            imgui.text_colored((1, 0.85, 0.35, 1), "The best yet!")
        imgui.separator_text(f"{run.mode} {run.level}")
        self.table(f"{run.mode} {run.level}")
        again = imgui.button("Again", (-1, 48))
        imgui.set_item_default_focus()
        if again:
            self.start(S.Run(random.randrange(10_000), run.ship, run.level, run.mode))
        if imgui.button("Title", (-1, 40)):
            self.state = "title"
        imgui.end()

    def draw(self, f):
        dt = min(f.dt, 0.05)
        self.t += dt
        self.frame = f
        ctl.update(playing=self.state == "play")
        self.face = scene.rotate_y(-90.0) @ scene.rotate_x(-75.0) if self.wide else \
            scene.rotate_y(180.0) @ scene.rotate_x(-75.0)       # pickups turn their badges up to you
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, ui, (0.03, 0.05, 0.1, 1), S.STAGE_NAMES[self.run.theme])
                ctl.end_frame()
                return
            self.beach = set()
            self.begin()
        was = self.state
        if self.state == "play":
            self.play(f, dt)
        if self.state == "play":
            self.fx.step(dt)
            self.msg_t -= dt
            self.shake *= max(0.0, 1.0 - dt * 5.0)
            self.flash *= max(0.0, 1.0 - dt * 4.0)
            self.pops = [[x, z, s, t + dt] for x, z, s, t in self.pops if t + dt < 1.2]
        self.radio.update(dt)
        if self.tune is not None:
            self.tune.update(dt)
        flying = self.run is not None and self.state in ("play", "paused", "end")
        if flying:
            self.draw_world(f, dt)
        else:
            scene.clear((0.03, 0.05, 0.1, 1))
            if self.state == "hangar" and f.width > f.height:
                self.show_ship(f)
        ui.new_frame(f)
        if flying and self.state != "end":
            self.hud(f)
        if was == self.state and self.state != "loading" or self.state == "end":     # (a key opens or shuts one menu)
            {"title": self.title, "hangar": self.hangar, "scores": self.score_window, "paused": self.paused,
             "end": self.end}.get(self.state, lambda f: None)(f)
        ui.render()
        ctl.end_frame()

    def cube(self):
        """What the rainbow cube (andopy_gui.prizes) does: this stage is won."""
        self.state = "play"
        self.run.clear_stage()


game = Game()
prizes.levels(lambda: game.cube if game.state in ("play", "paused") and game.run.state == "play" else None)
gl.run(view, game.draw)
