"""Plays a tower defence project (mode "tower"): its maps in turn, with stars for how well each was held.

    from andopy_gui.maker import tower_play
    game = tower_play.Defence(project, view, ui)
    gl.run(view, game.frame)

Tap a pad and choose a tower, or choose one and tap where it goes (spikes go on the path); tap a tower to
upgrade it, sell it or say whom it should aim at. Drag to look round, pinch to zoom. With a keyboard and mouse:
1 to 9 and 0 choose, click builds, right click or Esc lets go, the wheel zooms, W/A/S/D look round, U upgrades,
X sells, N or Space calls the next wave, F changes the speed and P pauses.

Scripts (the project's scripts/) may have these hooks, called with this Defence (game.battle is the tower.Battle:
gold, lives, wave, towers, creeps, spawn(kind)): on_start(game), on_map(game, map), on_wave(game, number),
on_kill(game, creep), on_leak(game, creep), on_built(game, tower), on_update(game, dt), on_map_won(game, stars),
on_lost(game), on_won(game) once every map is won, and on_save(game) and on_load(game, data). game.say(text)
puts up a line, game.flags is a dict of the script's own that's saved.
"""

import math
import os
import random

import numpy as np

from andopy_gui import imgui, prizes, procgen, scene
from andopy_gui.maker import runtime, stages, together, tower

SKY = {"meadow": "day", "desert": "day", "frost": "overcast", "volcano": "dusk"}       # for "auto"
FAR = {"meadow": (0.36, 0.5, 0.2), "desert": (0.82, 0.7, 0.51), "frost": (0.82, 0.87, 0.93),
       "volcano": (0.24, 0.22, 0.22)}      # the ground beyond the scenery
ROUND = 5                                  # cells of scenery round a map
SPEEDS = (1, 2, 3)
SOUNDS = {"arrow": ("bow_shot", 0.35, 1.0), "cannon": ("cannon", 0.45, 1.1), "mage": ("magic_bolt", 0.35, 1.0),
          "frost": ("spell_cast", 0.3, 1.3), "tesla": ("shield_hit", 0.35, 1.2), "mortar": ("cannon", 0.5, 0.7),
          "laser": ("buzz", 0.12, 1.6), "missile": ("missile_launch", 0.4, 1.1)}
SEEDED = ("slime", "runner", "raptor")     # creeps that differ from one seed to the next
KEYS = "1234567890"


def _np(v):
    return np.asarray(v, dtype=np.float32)


def scenery(plan, theme, seed):
    """[(tile variant, seed, x, z, quarter turns)] for the ground round a map."""
    rng = random.Random(f"{theme}-{seed}-round")
    n, out = plan["n"], []
    half = n * 4.0 / 2
    for r in range(-ROUND, n + ROUND):
        for c in range(-ROUND, n + ROUND):
            if 0 <= c < n and 0 <= r < n:
                continue
            away = max(-c, c - n + 1, -r, r - n + 1)
            roll = rng.random()
            v = "trees" if roll < 0.16 + 0.09 * away else "rocks" if roll < 0.28 + 0.1 * away else "open"
            out.append((v, rng.randrange(4), -half + (c + 0.5) * 4, -half + (r + 0.5) * 4, rng.randrange(4)))
    return out


def towards(a, v, size=1.0, length=None):
    """The matrix of a thing flying along +z put at a and pointed along v (drawn length times as long)."""
    flat = math.hypot(v[0], v[2])
    yaw, pitch = math.degrees(math.atan2(v[0], v[2])), math.degrees(math.atan2(v[1], flat))
    return (scene.translate(*a) @ scene.rotate_y(yaw) @ scene.rotate_x(-pitch)
            @ scene.scale(size, size, size if length is None else length))


class Creeps:
    """The creeps' models: each frame of a clip baked into one mesh (made the first time it's shown), so a
    swarm is a draw call apiece."""

    def __init__(self):
        self._rigs, self._frames = {}, {}

    def rig(self, kind, seed):
        key = (kind, seed % 2 if kind in SEEDED else 0)
        if key not in self._rigs:
            self._rigs[key] = procgen.Rig(procgen.build("towerdefence/creep", kind, key[1]))
        return key, self._rigs[key]

    def draw(self, r, kind, seed, matrix, clip, t, tint=(1, 1, 1, 1)):
        key, rig = self.rig(kind, seed)
        c = rig.clips[clip]
        n = len(c["models"])
        k = int(t * c.get("fps", 8))
        k = k % n if c.get("loop", True) else min(k, n - 1)
        if (key, clip, k) not in self._frames:
            self._frames[(key, clip, k)] = procgen.Static(c["models"][k])
        self._frames[(key, clip, k)].draw(r, matrix, tint)


class Defence(stages.Stages):
    """A tower defence game (see the module doc): frame(f) each frame, False once it stops. start: the map to
    go straight to (the editor's Play here)."""

    KIND = "map"
    PAD = {"y": ("n", "Next wave"), "x": ("u", "Upgrade"), "b": ("mouse3", "Let go"), "lb": ("x", "Sell"),
           "rb": ("f", "Speed"), "select": ("p", "Pause"), "start": ("Escape", "Menu")}
    PAD_POINTER = True

    def settings(self):
        return tower.settings(self.project)

    def list(self):
        return self.st["maps"]

    def setup(self):
        self.cam = scene.Camera(fov=42, near=1.0, far=700)
        self.models, self.creeps = runtime.Models(), Creeps()
        self.battle = None
        self.fx, self.corpses, self.beams, self.floats = procgen.Effects(), [], [], []
        self.sky = self.weather = self.level = self.music = None
        self.pick, self.spot, self.sel = None, None, None       # a kind to build, a pad chosen, a tower chosen
        self.speed, self.mended = 1, -9.0
        self.target, self.dist, self.shake = [0.0, 0.0], 50.0, 0.0
        self._icons = {}
        self._ring = self._ring_tex = self._ground = None
        self.fingers, self.pinch = {}, None
        self.on_touch(self._down, self._move, self._up, name="defence")

    # ------------------------------------------------------------------ maps
    def build(self):
        spec = self.list()[self.index]
        theme, seed = spec["theme"], int(spec["seed"])
        yield 0.05, "Painting the ground"
        procgen.texture("arcade")
        procgen.texture("folk")
        yield 0.3, "Laying the path"
        plan = tower.plan(spec)
        model = tower.kit().map_(theme, seed, float(spec["size"]), int(spec["waves"]), spec.get("path"),
                                 tower.ground_of(spec))
        for name in [n for n in model.parts if n.split("/")[0] in ("portal", "core")]:
            del model.parts[name]                                       # these move: drawn on their own
        level = [procgen.Static(model)]
        yield 0.45, "Growing the woods"
        tiles = {}
        placed = []
        for v, s, x, z, turn in scenery(plan, theme, seed):
            if (v, s) not in tiles:
                tiles[(v, s)] = procgen.build("towerdefence/tile", v, s, theme=theme)
            placed.append((tiles[(v, s)], procgen.yaw_matrix(x, 0.0, z, 90.0 * turn)))
        level.append(procgen.Static.merge(placed))
        yield 0.6, "Choosing the weather"
        wx = spec.get("weather", "none")
        weather = procgen.Weather(wx, seed, box=(60.0, 34.0, 60.0), limit=700) if wx != "none" else None
        look = spec.get("sky", "auto")
        if look == "auto":
            look = (weather.preset["sky"] if weather is not None else None) or SKY[theme]
        sky = procgen.Sky(look, seed, 512)
        yield 0.7, "Raising the towers"
        for kind in tower.allowed(self.st, spec):
            self.icon(kind)
            for lv in (1, 2, 3):
                self.rig(kind, lv)
        for kind in tower.SHOTS.values():
            self.shot_model(kind[0])
        yield 0.9, "Waking the creeps"
        for kind in {k for w in tower.waves(spec) for k in w["creeps"]}:
            self.creeps.rig(kind, 0)
        yield 1.0, "Ready"
        return level, sky, weather

    def begin(self, made, state):
        self.level, self.sky, self.weather = made
        self.battle = b = tower.Battle(self.st, self.index)
        if not self.together and not self.editor:
            b.ask = prizes.death
        b.muzzle = self.muzzle
        self.corpses, self.beams, self.floats, self.fx = [], [], [], procgen.Effects()
        self.pick = self.spot = self.sel = None
        self.target, self.dist = [0.0, 0.0], 0.0             # 0: fitted to the window when it's drawn
        if self.music is None:
            self.music = procgen.AdaptiveMusic("battle", 5, volume=0.25)
        self.owed, self.ticks, self.due, self.run = 0.0, 0, 0, 0.0
        if state is not None:
            b.load(state)

    def begun(self, spec):
        self.opening(spec, f"{spec['name']}: hold off {len(self.battle.waves)} waves.")
        self.scripts.call("on_map", self, spec)

    @property
    def over(self):
        return bool(self.battle.over)

    def stopped(self):
        if self.music is not None:
            self.music.stop()
            self.music = None

    # ------------------------------------------------------------------ saved games
    def snapshot(self):
        return self.battle.state() if self.battle is not None and not self.battle.over else None

    def fits(self, k, state):
        return state.get("key") == tower.map_key(self.list()[k])

    def note(self):
        b = self.battle
        on = b is not None and not b.over
        return f"{b.spec['name']}, wave {b.wave}" if on else f"{len(self.stars)} maps won"

    # ------------------------------------------------------------------ with friends
    # Everybody's battle is stepped by the same orders: the host's ["t", n] is n ticks more, and what anybody builds
    # comes in its place among them. Now and then the host says how its battle stands ("sum"); if somebody's has come
    # out otherwise (another kind of machine, a script with luck of its own) they ask, and get all of it ("state").
    party_turns = True
    TICK = 1 / 30

    def _drive(self, dt):
        p = self.party
        if p.hosting and not self.over:
            self.owed += min(dt, 0.25) * self.speed
            n = int(self.owed / self.TICK)
            if n and self.owed >= 0.09:
                self.owed -= n * self.TICK
                p.order(["t", n])
                self.ticks += n
                if self.ticks >= 90:
                    self.ticks = 0
                    self._follow()
                    p.order(["sum", self._sum(), self.speed])
        waiting = self.due + sum(o[1][1] for o in p.orders if o[0] == 0 and isinstance(o[1], list) and o[1][0] == "t")
        self.run += dt * self.speed / self.TICK * (1.0 if waiting < 8 * self.speed else 1.4)
        behind = waiting - int(45 * self.speed)              # a device too slow to keep up skips ahead, and stays close
        self._follow(max(int(self.run), behind // 3))
        self.run %= 1.0

    def _follow(self, ticks=None):
        """Carries on by so many ticks, if the host has given as many, or by all there are; and does what else has
        been ordered on the way."""
        while True:
            while self.due and (ticks is None or ticks > 0):
                self.due, ticks = self.due - 1, None if ticks is None else ticks - 1
                self.battle.step(self.TICK)
                self.scripts.call("on_update", self, self.TICK)
                self._happen()
            got = self.party.take() if not self.due else None
            if got is None:
                return
            try:
                self._obey(got[0], *got[1])
            except together.NONSENSE:
                pass

    def _sum(self):
        b = self.battle
        return [b.gold, b.lives, b.wave, len(b.towers), len(b.creeps), round(sum(c["d"] + c["hp"] for c in b.creeps))]

    def _obey(self, who, what, *args):
        b = self.battle
        if what == "t" and who == 0:
            self.due += together.number(args[0], 1, 600, True)
        elif what == "sum" and who == 0:
            self.speed = args[1] if args[1] in SPEEDS else 1
            mine = self._sum()
            if mine[:5] != args[0][:5] or abs(mine[5] - args[0][5]) > 2:
                self.party.say({"astray": True}, to=0, key="astray")
        elif what == "state" and who == 0:
            sel = self.sel and self.sel["id"]
            b.load(dict(args[0], key=b.key))
            for t in b.towers:
                t["pos"] = tuple(t["pos"])
            b.rng.seed(args[1])
            self.sel = next((t for t in b.towers if t["id"] == sel), None)
        elif what == "build":
            kind, spot = args[0], tuple(args[1])
            why = b.can_build(kind, spot)
            if not why:
                t = b.build(kind, spot)
                if who != self.party.me:
                    self.floats.append(((spot[0], 5.0, spot[1]), self.party.names[who], self.party.colour(who), 1.6))
                return t
            if who == self.party.me:
                self.say(why, 2.0)
        elif what == "call":
            b.next_wave()
        elif what in ("upgrade", "sell", "aim"):
            t = next(t for t in b.towers if t["id"] == args[0])
            if what == "upgrade":
                b.upgrade(t)
            elif what == "sell":
                b.sell(t)
                self.sel = None if self.sel is t else self.sel
            elif args[1] in tower.AIMS:
                t["mode"] = args[1]

    def party_heard(self, who, msg):
        if "astray" in msg and self.party.hosting and self.battle is not None and self.state == "play" \
                and self.time - self.mended > 4.0:
            self.mended = self.time
            self._follow()
            self.party.order(["state", {k: v for k, v in self.battle.state().items() if k != "key"},
                              random.randrange(10 ** 6)])

    def _aim(self, t, mode):
        if self.together:
            self.party.order(["aim", t["id"], mode])
        else:
            t["mode"] = mode

    # ------------------------------------------------------------------ models
    def rig(self, kind, level):
        if kind in tower.EXTRAS:
            asset = {"asset": "towerdefence/prop", "variant": {"spikes": "spike_trap", "mine": "gold_mine"}[kind]}
        else:
            asset = {"asset": "towerdefence/tower", "variant": kind, "params": {"level": level}}
        return self.models.get(asset, animated=True)

    def prop(self, variant, animated=False):
        seed = int(self.battle.spec["seed"])
        return self.models.get({"asset": "towerdefence/prop", "variant": variant, "seed": seed}, animated=animated)

    def shot_model(self, what):
        return self.models.get({"asset": "towerdefence/projectile", "variant": what})

    def muzzle(self, t):
        """Where a tower's shots start."""
        rig = self.rig(t["kind"], t["level"])
        s = rig.model.meta["sockets"]["muzzle"]
        m = rig.matrices(turn={"head": self._turn(t)})[s["part"]]
        p = m @ np.array([*s["pos"], 1.0], dtype=np.float32)
        return p[0] + t["pos"][0], p[1] + 0.05, p[2] + t["pos"][1]

    def _turn(self, t):
        if t["kind"] in ("mage", "frost"):                    # these float round instead of aiming
            return self.battle.time * math.tau / (4 if t["kind"] == "mage" else 5)
        return t["aim"]

    def icon(self, kind):
        """A picture of a tower for its button (painted once, then kept on disk)."""
        if kind not in self._icons:
            path = os.path.join(procgen.cache_dir(), f"tower_icon_{kind}.npy")
            try:
                img = np.load(path)
            except (OSError, ValueError):
                from procibattle import render
                model = self.rig(kind, 1).model
                if kind == "spikes":                         # up, or there's nothing to see
                    model = procgen.build("towerdefence/prop", "spike_trap")
                    model.parts["spikes"].offset = (0.0, 0.45, 0.0)
                img = render.render(model, procgen.atlas_pixels("arcade"), 80, 35, 12 if kind == "spikes" else 28,
                                    supersample=1)
                try:
                    np.save(path, img)
                except OSError:
                    pass
            self._icons[kind] = procgen.image_texture(img)
        return self._icons[kind]

    # ------------------------------------------------------------------ touch and mouse
    def _ground_at(self, x, y):
        o, d = procgen.screen_ray(self.cam, self.frame_, x, y)
        return procgen.ray_plane(o, d, 0.2)

    def _down(self, f):
        self.fingers[f.id] = f
        self.pinch = None

    def _move(self, f):
        if self.frame_ is None:
            return
        if len(self.fingers) >= 2:
            a, b = list(self.fingers.values())[:2]
            far = math.hypot(a.x - b.x, a.y - b.y)
            if self.pinch and far > 1:
                self.zoom(self.pinch / far)
            self.pinch = far
        elif math.hypot(f.dx, f.dy) > 10 * self.pad.scale:
            p0, p1 = self._ground_at(f._px, f._py), self._ground_at(f.x, f.y)
            if p0 is not None and p1 is not None:
                self.pan(self.target[0] - (p1[0] - p0[0]), self.target[1] - (p1[2] - p0[2]))

    def _up(self, f):
        one = len(self.fingers) == 1
        self.fingers.pop(f.id, None)
        self.pinch = None
        if one and not f.cancelled and self.frame_ is not None and math.hypot(f.dx, f.dy) <= 12 * self.pad.scale:
            self.tap(f.x, f.y)

    def pan(self, x, z):
        k = self.battle.half
        self.target = [min(max(x, -k), k), min(max(z, -k), k)]

    def zoom(self, by):
        self.dist = min(self.battle.half * 5.0, max(16.0, self.dist * by))

    def tap(self, x, y):
        """A tap on the map: builds what's chosen there, or chooses the tower or the empty pad under it."""
        b = self.battle
        p = self._ground_at(x, y)
        if p is None or b.over:
            return
        spot, where = b.spot_near(p[0], p[2])
        there = b.tower_at(spot) if spot is not None else None
        if self.pick is not None and there is None:
            if spot is not None and spot in b.spots(self.pick):
                self.place(self.pick, spot)
            else:
                self.pick = None if spot is None else self.pick
                if spot is not None:
                    self.say(b.can_build(self.pick, spot), 2.0)
            return
        self.pick, self.sel = None, there
        self.spot = spot if there is None and where == "pad" and spot != self.spot else None
        if there is not None or self.spot is not None:
            self.play("ui_click", 0.4)

    # ------------------------------------------------------------------ what the player does
    def place(self, kind, spot):
        """Builds a kind at a spot, or says why not. The new tower, or None."""
        why = self.battle.can_build(kind, spot)
        if why:
            self.say(why, 2.0)
            self.play("ui_error", 0.5)
            return None
        if self.together:
            self.party.order(["build", kind, list(spot)])
            self.spot = self.pick = None
            return None
        t = self.battle.build(kind, spot)
        self.spot = None
        if self.battle.gold < tower.stats(kind)["cost"]:
            self.pick = None
        return t

    def choose(self, kind):
        """A tower's button: builds on the chosen pad (a second tap, on a touch screen: the first shows its
        reach), or holds it to be put where the next tap is."""
        spot = self.spot
        if spot is not None and spot in self.battle.spots(kind):
            if self.hovers() or self.pick == kind:
                self.place(kind, spot)
                self.pick = None
            else:
                self.pick = kind
            return
        self.sel = self.spot = None
        self.pick = None if self.pick == kind else kind
        self.play("ui_click", 0.4)

    def upgrade(self):
        if self.sel is not None and self.together:
            self.party.order(["upgrade", self.sel["id"]])
            return
        if self.sel is not None and not self.battle.upgrade(self.sel):
            if tower.stats(self.sel["kind"], self.sel["level"])["upgrade"] is not None:
                self.say("Not enough gold", 2.0)
            self.play("ui_error", 0.5)

    def sell(self):
        if self.sel is not None:
            if self.together:
                self.party.order(["sell", self.sel["id"]])
            else:
                self.battle.sell(self.sel)
            self.sel = None

    def next_wave(self):
        if self.together:
            if self.battle.can_call():
                self.party.order(["call"])
            return True
        return self.battle.next_wave()

    def faster(self):
        """The next speed (with friends it's the host's to choose)."""
        if not self.together or self.party.hosting:
            self.speed = SPEEDS[(SPEEDS.index(self.speed) + 1) % len(SPEEDS)]
        else:
            self.say("The host sets the speed", 2.0)

    def controls(self, dt):
        k, b = self.keys, self.battle
        if imgui.get_io().want_text_input:
            return
        pan = self.dist * 0.7 * dt
        self.pan(self.target[0] + k.axis(("a", "left"), ("d", "right")) * pan,
                 self.target[1] + k.axis(("w", "up"), ("s", "down")) * pan)
        if k.wheel and not self.ui.wants_mouse:
            self.zoom(0.88 ** k.wheel)
        for i, kind in enumerate(b.allowed[:len(KEYS)]):
            if k.tap(KEYS[i]):
                self.choose(kind)
        if k.tap("n", "space"):
            self.next_wave()
        if k.tap("p"):
            self.paused = not self.paused
        if k.tap("f"):
            self.faster()
        if k.tap("u"):
            self.upgrade()
        if k.tap("x"):
            self.sell()
        if k.tap(3):
            self.pick = self.sel = self.spot = None

    # ------------------------------------------------------------------ each frame's play
    def step(self, dt):
        b = self.battle
        if not self.held:
            if self.together:
                self._drive(dt)
            else:
                b.step(dt * self.speed)
                self.scripts.call("on_update", self, dt * self.speed)
            self.fx.step(dt * self.speed)
            for c in self.corpses:
                c["dead"] += dt * self.speed
        self.corpses = [c for c in self.corpses if c["dead"] < 2.2]
        self.beams = [(what, pts, t - dt) for what, pts, t in self.beams if t > dt]
        self.floats = [(p, text, col, t - dt) for p, text, col, t in self.floats if t > dt]
        self.shake = max(0.0, self.shake - dt * 2.0)
        self._happen()
        if self.weather is not None:
            self.weather.step(dt, _np((self.target[0], 12.0, self.target[1])))
        if self.music is not None:
            busy = len(b.creeps) + len(b.queue)
            boss = any(c["kind"] == "boss" for c in b.creeps)
            self.music.set(0.95 if boss else 0.35 + min(0.45, busy * 0.03) if busy else 0.12)
            self.music.update(dt)

    def _happen(self):
        events, self.battle.events = self.battle.events, []
        for what, d in events:
            getattr(self, "_on_" + what)(d)

    def _on_shot(self, d):
        self.play(*SOUNDS[d["tower"]["kind"]], gap=0.12)
        if d["tower"]["kind"] in ("cannon", "mortar"):
            self.fx.spawn("muzzle_flash", d["at"], 1.4)

    def _on_beam(self, d):
        self.beams.append((d["of"], d["points"], 0.09 if d["of"] == "laser" else 0.16))
        for p in d["points"][1:]:
            self.fx.spawn("sparks", p, 0.8, speed=1.6)

    def _on_hit(self, d):
        if d["of"] == "frost":
            self.fx.spawn("dust", d["at"], d["size"] * 1.4, color=(0.75, 0.92, 1.0, 0.8))
        else:
            self.fx.spawn("impact", d["at"], 0.9, color=(0.85, 0.6, 1.0, 1.0) if d["of"] == "mage" else (1, 1, 1, 1))
        if d["of"] == "arrow":
            self.play("arrow_hit", 0.2, gap=0.1)

    def _on_boom(self, d):
        self.fx.spawn("explosion", _np(d["at"]) + (0, 0.5, 0), d["size"] * 1.4)
        self.play("small_explosion", 0.4, gap=0.1)

    def _on_kill(self, d):
        c = d["creep"]
        c["dead"] = 0.0
        self.corpses.append(c)
        self.floats.append(((c["x"], self.battle.height(c) + 1.0, c["z"]), f"+{c['bounty']}", (1.0, 0.85, 0.3), 0.9))
        self.play("roar" if c["kind"] == "boss" else "squelch", 0.7 if c["kind"] == "boss" else 0.25, gap=0.1)
        if c["kind"] == "boss":
            self.fx.spawn("explosion", (c["x"], 1.5, c["z"]), 6.0)
            self.shake = 0.6
            self.rumble("explosion", 0.8)
            self.happened("boss", tower.CREEP_NAMES["boss"])
        self.happened("kill", [c["kind"], tower.CREEP_NAMES.get(c["kind"], "")])
        self.scripts.call("on_kill", self, c)

    def _on_leak(self, d):
        c = d["creep"]
        gx, gz = self.battle.track.points[-1]
        self.fx.spawn("shield_break", (gx, 2.0, gz), 4.0)
        self.floats.append(((gx, 4.5, gz), f"-{c['lives']}", (1.0, 0.35, 0.3), 1.2))
        self.shake = max(self.shake, 0.4)
        self.play("alarm", 0.5, gap=1.0)
        self.rumble("hurt", 0.8)
        self.scripts.call("on_leak", self, c)

    def _on_wave(self, d):
        what = " and ".join(tower.CREEP_NAMES[k].lower() for k in d["creeps"])
        self.say(f"Wave {d['wave']}: {what}." + (f" +{d['bonus']} gold for not waiting." if d["bonus"] else ""))
        self.play("roar" if "boss" in d["creeps"] else "start_go", 0.6)
        if self.music is not None and "boss" in d["creeps"]:
            self.music.stinger("rise")
        self.scripts.call("on_wave", self, d["wave"])

    def _on_cleared(self, d):
        self.say(f"Wave {d['wave']} is done: +{d['pay']} gold.", 3.0)
        self.play("coin", 0.6)
        if not self.battle.over:
            self.save()

    def _on_built(self, d):
        x, z = d["tower"]["pos"]
        self.fx.spawn("dust", (x, 0.8, z), 4.0)
        self.play("build_complete", 0.5)
        self.scripts.call("on_built", self, d["tower"])

    def _on_upgraded(self, d):
        x, z = d["tower"]["pos"]
        self.fx.spawn("sparks", (x, 3.0, z), 3.0)
        self.play("level_up", 0.5)

    def _on_sold(self, d):
        x, z = d["tower"]["pos"]
        self.fx.spawn("dust", (x, 0.8, z), 4.0)
        self.play("coin", 0.6)

    def _on_spikes(self, d):
        self.play("trap_spikes", 0.35, gap=0.15)

    def _on_won(self, d):
        self.pick = self.sel = self.spot = None
        self.play("quest_complete", 0.8)
        gx, gz = self.battle.track.points[-1]
        for k in range(3):
            self.fx.spawn("firework_peony", (gx + (k - 1) * 4.0, 6.0 + k, gz), 6.0, seed=k)
        self.scripts.call("on_map_won", self, d["stars"])
        self.won(d["stars"])
        self.save()

    def _on_lost(self, d):
        self.pick = self.sel = self.spot = None
        self.play("fail", 0.8)
        gx, gz = self.battle.track.points[-1]
        self.fx.spawn("explosion", (gx, 2.0, gz), 7.0)
        self.scripts.call("on_lost", self)
        self.save()

    # ------------------------------------------------------------------ drawing
    def look(self, f):
        b = self.battle
        if self.dist <= 0:                                    # the whole map, whichever way up the window is
            half = math.tan(math.radians(self.cam.fov) / 2)
            self.dist = max(b.half * 0.98 / (half * f.aspect) + b.half * 0.56, b.half * 3.2)
            self.target = [0.0, b.half * 0.13]
        pitch = math.radians(56)
        k = self.shake * 0.35
        tx, tz = (v + (random.uniform(-k, k) if k else 0.0) for v in self.target)
        self.cam.target = _np((tx, 0.0, tz))
        self.cam.position = _np((tx, self.dist * math.sin(pitch), tz + self.dist * math.cos(pitch)))

    def draw_world(self, f):
        b, r = self.battle, procgen.renderer()
        self.look(f)
        L = r.lights
        self.sky.apply(L)
        if self.weather is not None:
            self.weather.apply(L)
        dark = 1.45 if b.spec["theme"] == "volcano" else 1.0         # black ground gives little back
        for part, least in (("ambient", 0.52 * dark), ("sun", 0.7 * dark)):      # a dark sky, a board to read
            now = getattr(L, part)
            if max(now) < least:
                setattr(L, part, tuple(v * least / max(1e-3, max(now)) * 0.7 + least * 0.3 for v in now))
        L.fog_near, L.fog_far = max(L.fog_near, self.dist * 1.3), max(L.fog_far, self.dist * 3.2)
        lights = [((c["x"], 1.5, c["z"]), (0.25, 0.5, 0.9), 4.0) for c in b.creeps if c["slow_t"] > 0][:3]
        gx, gz = b.track.points[-1]
        lights += [(s["pos"], (1.2, 0.7, 0.3), 5.0) for s in b.shots if s["of"] in ("missile", "mortar")]
        L.nearest([((gx, 2.5, gz), (0.35, 0.6, 1.1), 8.0)] + lights, (gx, 0, gz), 8)
        scene.clear(self.sky.clear_colour)
        r.begin(self.cam, f)
        self.sky.draw(r)
        if self._ground is None:
            self._ground, self._ring = procgen.quad(1.0), procgen.quad(1.0)
            from procibattle import ui as art
            self._ring_tex = procgen.image_texture(art.selection_circle(96, (255, 255, 255), "ring"))
        r.draw(self._ground, scene.translate(0, -0.35, 0) @ scene.scale(900, 1, 900), None, FAR[b.spec["theme"]])
        for s in self.level:
            s.draw(r)
        sx, sz, yaw = b.track.at(0.0)
        sx, sz = b.track.points[0]
        dx, dz = math.sin(yaw), math.cos(yaw)
        self.prop("spawn_portal", True).draw(
            r, procgen.yaw_matrix(sx - 1.2 * dx, 0.05, sz - 1.2 * dz, math.degrees(yaw)), clip="run", time=self.time)
        self.prop("crystal_core", True).draw(r, procgen.yaw_matrix(gx, 0.3, gz), clip="run", time=self.time)
        self._draw_spots(r)
        for t in b.towers:
            self._draw_tower(r, t)
        for c in b.creeps:
            self._draw_creep(r, c)
        for c in self.corpses:
            m = procgen.yaw_matrix(c["x"], -max(0.0, c["dead"] - 1.2) * 1.2, c["z"], math.degrees(c["yaw"]),
                                   tower.CREEP_SIZE[c["kind"]])
            self.creeps.draw(r, c["kind"], c["seed"], m, "die", c["dead"])
        for s in b.shots:
            k = min(1.0, s["t"] / s["wait"])
            v = [(q - p) / s["wait"] for p, q in zip(s["start"], s["to"])]
            v[1] += s["arc"] * 4 * (1 - 2 * k) / s["wait"]
            self.shot_model(s["what"]).draw(r, towards(s["pos"], v, 1.5))
        for what, pts, _ in self.beams:
            static = self.shot_model("laser" if what == "laser" else "lightning")
            for p, q in zip(pts, pts[1:]):
                v = [y - x for x, y in zip(p, q)]
                static.draw(r, towards([(x + y) / 2 for x, y in zip(p, q)], v, 1.0 if what == "laser" else 2.0,
                                       math.dist(p, q)))
        self.fx.draw(r)
        if self.weather is not None:
            self.weather.draw(r)
        r.end()

    def _ring_at(self, r, x, z, size, colour, y=0.32):
        r.draw(self._ring, scene.translate(x, y, z) @ scene.scale(size, 1, size), self._ring_tex, colour, glow=1.0)

    def _draw_spots(self, r):
        """Where the chosen thing can go, the chosen pad, and how far the tower in hand (or chosen) reaches."""
        b = self.battle
        if self.pick is not None and self.spot is None:
            free = [p for p in b.spots(self.pick) if b.tower_at(p) is None]
            pulse = 3.0 + 0.3 * math.sin(self.time * 5)
            for x, z in free:
                self._ring_at(r, x, z, pulse, (0.4, 1.0, 0.5))
        if self.spot is not None:
            self._ring_at(r, *self.spot, 3.8, (1.0, 0.9, 0.4))
        reach, at = None, None
        if self.sel is not None:
            reach, at = tower.stats(self.sel["kind"], self.sel["level"]).get("range"), self.sel["pos"]
            self._ring_at(r, *at, 4.0, (0.4, 0.9, 1.0))
        elif self.pick is not None:
            reach, at = tower.stats(self.pick).get("range"), self.spot
            if at is None and self.hovers() and self.keys.pointer and not self.ui.wants_mouse:
                p = self._ground_at(*self.keys.pointer)
                spot = b.spot_near(p[0], p[2])[0] if p is not None else None
                at = spot if spot is not None and spot in b.spots(self.pick) else None
            if at is not None and b.tower_at(at) is None:       # what it would look like
                self.rig(self.pick, 1).draw(r, procgen.yaw_matrix(at[0], 0.05, at[1]), tint=(0.6, 1.0, 0.7, 1.0))
        if reach and at is not None:
            self.prop("range_ring").draw(r, scene.translate(at[0], 0.45, at[1]) @ scene.scale(reach * 2, 1, reach * 2))

    def _draw_tower(self, r, t):
        rig = self.rig(t["kind"], t["level"])
        size = 1.0 + 0.06 * (t["level"] - 1) if t["kind"] in tower.EXTRAS else 1.0
        m = procgen.yaw_matrix(t["pos"][0], 0.05, t["pos"][1], 0.0, size)
        if t["kind"] == "spikes":
            j = rig.model.meta["joints"][0]
            lo, hi = j["range"]
            up = min(1.0, t["spin"] * 4)
            rig.draw(r, m, joints={j["part"]: lo + (hi - lo) * up})
        elif t["kind"] == "mine":
            rig.draw(r, m)
        else:
            rig.draw(r, m, turn={"head": self._turn(t)})

    def _draw_creep(self, r, c):
        tint = (1.7, 0.8, 0.7, 1.0) if c["hurt"] > 0 else (0.6, 0.85, 1.35, 1.0) if c["slow_t"] > 0 else (1, 1, 1, 1)
        m = procgen.yaw_matrix(c["x"], 0.12, c["z"], math.degrees(c["yaw"]), tower.CREEP_SIZE[c["kind"]])
        self.creeps.draw(r, c["kind"], c["seed"], m, "walk", c["t"], tint)

    # ------------------------------------------------------------------ the HUD
    def hud(self, f):
        b, dl = self.battle, imgui.get_background_draw_list()
        k = self.pad.scale
        for c in b.creeps:
            if c["hp"] < c["max"]:
                p = procgen.project(self.cam, f, (c["x"], b.height(c) + 1.2 * tower.CREEP_SIZE[c["kind"]], c["z"]))
                if p:
                    w, h = (46 if c["kind"] == "boss" else 22) * k, 4 * k
                    x0, y0, frac = p[0] - w / 2, p[1], max(0.0, c["hp"] / c["max"])
                    dl.add_rect_filled((x0 - 1, y0 - 1), (x0 + w + 1, y0 + h + 1), imgui.color_u32(0, 0, 0, 0.65))
                    dl.add_rect_filled((x0, y0), (x0 + w * frac, y0 + h),
                                       imgui.color_u32(1.0 - 0.7 * frac, 0.25 + 0.65 * frac, 0.25))
        for p, text, col, t in self.floats:
            at = procgen.project(self.cam, f, (p[0], p[1] + (1.2 - t) * 1.5, p[2]))
            if at:
                dl.add_text((at[0] + 1, at[1] + 1), imgui.color_u32(0, 0, 0, min(1.0, t * 2)), text)
                dl.add_text(at, imgui.color_u32(*col, min(1.0, t * 2)), text)
        self._top_bar(f)
        if not b.over:
            self._build_bar(f)
            if self.sel is not None:
                self._tower_panel(f)
        self.words(f)

    def _bar(self, name, f, pos, pivot, size=(0, 0)):
        imgui.set_next_window_pos(pos, imgui.Cond_.always, pivot)
        if size[0]:
            imgui.set_next_window_size(size)
        imgui.set_next_window_bg_alpha(0.72)
        imgui.begin(name, None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.always_auto_resize | imgui.WindowFlags_.no_saved_settings)

    def _top_bar(self, f):
        b, k = self.battle, self.pad.scale
        self._bar("##defence", f, (0, 0), (0, 0), (f.width, 0))
        tall = (0, 34 * k)
        imgui.align_text_to_frame_padding()
        imgui.text_colored((1.0, 0.5, 0.5, 1.0) if b.lives <= b.max_lives * 0.3 else (0.7, 0.9, 1.0, 1.0),
                           f"Lives {b.lives}")
        imgui.same_line(0, 18 * k)
        imgui.text_colored((1.0, 0.85, 0.35, 1.0), f"Gold {b.gold}")
        imgui.same_line(0, 18 * k)
        imgui.text(f"Wave {b.wave} of {len(b.waves)}")
        if b.can_call():
            nxt = b.waves[b.wave]["creeps"]
            bonus = b.early_bonus()
            if f.width > 620 * k:
                imgui.same_line(0, 18 * k)
            label = "First wave" if b.wave == 0 else "Next wave" + (f" +{bonus}" if bonus else "")
            if b.left is not None:
                label += f" ({int(math.ceil(b.left))})"
            if imgui.button(label + "###next", tall):
                self.next_wave()
            if f.width > 760 * k:
                imgui.same_line()
                imgui.text_disabled("Next: " + ", ".join(f"{n} {kind}" for kind, n in nxt.items()))
            elif f.width <= 620 * k:
                imgui.same_line()
        if f.width > 620 * k:                                  # else (a phone held upright) on a row of their own
            imgui.same_line(f.width - 176 * k)
        if imgui.button(f"x{self.speed}###speed", (44 * k, tall[1])):
            self.faster()
        imgui.same_line()
        if not self.together:
            if imgui.button("Go###pause" if self.paused else "Hold###pause", (52 * k, tall[1])):
                self.paused = not self.paused
            imgui.same_line()
        if imgui.button("Menu", (56 * k, tall[1])):
            self.menu_open = True
        self._top = imgui.get_window_height()
        imgui.end()

    def _build_bar(self, f):
        b, k = self.battle, self.pad.scale
        self._bar("##build", f, (f.width / 2, f.height), (0.5, 1.0))
        kinds = b.allowed
        size = min(52 * k, (f.width - 24 * k) / max(1, len(kinds)) - 16 * k)
        about = None
        for i, kind in enumerate(kinds):
            if i:
                imgui.same_line()
            cost = tower.stats(kind)["cost"]
            can = b.gold >= cost
            imgui.begin_group()
            back = (0.25, 0.55, 0.35, 1.0) if self.pick == kind else (0, 0, 0, 0)
            if imgui.image_button(f"##{kind}", self.icon(kind).id, (size, size), (0, 1), (1, 0), back,
                                  (1, 1, 1, 1) if can else (0.45, 0.45, 0.45, 1)):
                self.choose(kind)
            if imgui.is_item_hovered() and self.hovers():
                about = kind
            imgui.text_colored((1.0, 0.85, 0.35, 1.0) if can else (0.6, 0.5, 0.4, 1.0), str(cost))
            imgui.end_group()
        about = about or self.pick
        if about is not None:
            i = kinds.index(about)
            key = f"  [{KEYS[i]}]" if self.keys.mouse and i < len(KEYS) else ""
            more = "" if self.spot is None or self.hovers() else "  Tap again to build."
            imgui.text(f"{tower.NAMES[about]}{key}: {tower.ABOUT[about]}{more}")
        elif self.spot is not None:
            imgui.text("Choose what to build here.")
        imgui.end()

    def _tower_panel(self, f):
        b, t, k = self.battle, self.sel, self.pad.scale
        s = tower.stats(t["kind"], t["level"])
        self._bar("##tower", f, (f.width - 6, self._top + 6), (1.0, 0.0))
        imgui.text(f"{tower.NAMES[t['kind']]}, level {t['level']}")
        better = tower.stats(t["kind"], t["level"] + 1) if s["upgrade"] is not None else None
        for key, label in (("damage", "Damage"), ("rate", "Shots a second"), ("range", "Reach"), ("splash", "Blast"),
                           ("slow", "Slows"), ("chain", "Leaps to"), ("pays", "Pays a wave")):
            if s.get(key):
                now = f"{s[key] * 100:.0f}%" if key == "slow" else f"{s[key]:g}"
                imgui.text(f"{label}: {now}")
                if better is not None and better[key] != s[key]:
                    imgui.same_line()
                    then = f"{better[key] * 100:.0f}%" if key == "slow" else f"{better[key]:g}"
                    imgui.text_colored((0.5, 1.0, 0.6, 1.0), f"> {then}")
        if t["kind"] != "mine":
            imgui.text(f"Felled: {t['kills']}")
        wide = (170 * k, 34 * k)
        if s["upgrade"] is not None:
            imgui.begin_disabled(b.gold < s["upgrade"])
            if imgui.button(f"Upgrade ({s['upgrade']})", wide):
                self.upgrade()
            imgui.end_disabled()
        if t["kind"] not in tower.EXTRAS:
            i = tower.AIMS.index(t["mode"])
            if imgui.button(f"Aim: {tower.AIM_NAMES[i].lower()}###aim", wide):
                self._aim(t, tower.AIMS[(i + 1) % len(tower.AIMS)])
        if imgui.button(f"Sell (+{b.worth(t)})", wide):
            self.sell()
        imgui.end()

    # ------------------------------------------------------------------ screens
    def ending(self, f):
        b = self.battle
        won = b.over == "won"
        self.centred(f, ("The core is safe" if won else "The core has fallen") + "###end", 340)
        if won:
            stages.star_row(b.stars())
            imgui.text(f"{b.lives} of {b.max_lives} lives left.")
        else:
            imgui.text_wrapped(f"They got through on wave {b.wave} of {len(b.waves)}.")
        self.end_buttons(won)
        imgui.end()

    def hovers(self):
        """Whether the player has a pointer that shows where it is before it presses: a mouse, or a gamepad's."""
        return self.keys.mouse or self.keys.pads.active

    def let_go(self):
        if self.pick is None and self.sel is None and self.spot is None:
            return False
        self.pick = self.sel = self.spot = None
        return True


def play(project, title=None):
    """Plays a tower defence project in a window of its own."""
    stages.play(Defence, project, title)
