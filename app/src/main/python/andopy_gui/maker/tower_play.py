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

from andopy_gui import imgui, procgen, saves, scene
from andopy_gui.maker import runtime, saving, tower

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


class Defence:
    """A tower defence game (see the module doc): frame(f) each frame, False once it stops. start: the map to
    go straight to (the editor's Play here)."""

    def __init__(self, project, view, ui, editor=False, start=None):
        from andopy_gui import touch
        self.project, self.view, self.ui, self.editor = project, view, ui, editor
        self.st = tower.settings(project)
        self.pad = touch.layer(view)
        self.keys = runtime.keys_for(view)
        self.scripts = runtime.Scripts(project)
        self.cam = scene.Camera(fov=42, near=1.0, far=700)
        self.models, self.creeps = runtime.Models(), Creeps()
        self.prepared = {}                      # (the editor keeps 3D levels a play has built: none here)
        self.flags, self.stars = {}, {}         # stars: map name -> the best so far
        self.battle, self.index = None, 0
        self.fx, self.corpses, self.beams, self.floats = procgen.Effects(), [], [], []
        self.sky = self.weather = self.level = self.music = None
        self.pick, self.spot, self.sel = None, None, None       # a kind to build, a pad chosen, a tower chosen
        self.speed, self.paused, self.menu_open = 1, False, False
        self.target, self.dist, self.shake = [0.0, 0.0], 50.0, 0.0
        self.msg, self.msg_t, self.running = "", 0.0, True
        self.time, self.started, self._quiet, self._icons = 0.0, False, {}, {}
        self._ring = self._ring_tex = self._ground = None
        self.frame_, self.fingers, self.pinch = None, {}, None
        self.touches = self.pad.on_touch(self._down, self._move, self._up, name="defence",
                                         claim=lambda f: self.state == "play")
        self.loader, self._resumed = None, None
        self.slot = None if editor else saving.slot_for(project)
        self.auto = saves.Auto()
        self.state = "title"
        if editor:
            self.go(int(start or 0))
        elif self.slot is None and len(self.st["maps"]) == 1 and not project.data.get("about"):
            self.go(0)

    # ------------------------------------------------------------------ words, sounds, hooks
    def play(self, name, volume=0.8, pitch=1.0, gap=0.05):
        """A sound, unless the same one began less than gap seconds ago (twenty arrows are one sound)."""
        if self.time - self._quiet.get(name, -9.0) < gap:
            return
        self._quiet[name] = self.time
        try:
            procgen.play(name, volume, pitch * random.uniform(0.95, 1.05))
        except Exception:  # noqa: BLE001  a missing sound is no reason to stop a game
            pass

    def say(self, text, seconds=4.0):
        self.msg, self.msg_t = str(text), seconds

    # ------------------------------------------------------------------ maps
    @property
    def maps(self):
        return self.st["maps"]

    def unlocked(self, k):
        """Whether map k can be played: the first, and those after a map that's been won."""
        return not self.st.get("unlock", True) or k == 0 or self.maps[k - 1]["name"] in self.stars

    def go(self, k, state=None):
        """Loads map k (the loading screen follows); state: a battle saved on it."""
        self.index = min(max(0, int(k)), len(self.maps) - 1)
        self._resumed = state
        self.loader = procgen.Loader(self._build(), self.project.title)
        self.state = "loading"

    def _build(self):
        spec = self.maps[self.index]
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

    def _enter(self, made):
        self.level, self.sky, self.weather = made
        self.loader = None
        self.battle = b = tower.Battle(self.st, self.index)
        b.muzzle = self.muzzle
        self.corpses, self.beams, self.floats, self.fx = [], [], [], procgen.Effects()
        self.pick = self.spot = self.sel = None
        self.paused = self.menu_open = False
        self.target, self.dist = [0.0, 0.0], 0.0             # 0: fitted to the window when it's drawn
        self.state = "play"
        if self.music is None:
            self.music = procgen.AdaptiveMusic("battle", 5, volume=0.25)
        spec = b.spec
        if not self.started:
            self.started = True
            self.scripts.call("on_start", self)
        if self._resumed is not None:
            d, self._resumed = self._resumed, None
            if b.load(d["battle"]):
                self.flags.clear()
                self.flags.update(d["flags"])
                saving.scripts_loaded(self.scripts, self, d["scripts"])
                self.say(f"Welcome back. {spec['name']}.")
                return
        self.say(spec.get("intro") or (self.st.get("intro") if self.index == 0 else "") or
                 f"{spec['name']}: hold off {len(b.waves)} waves.", 7.0)
        self.scripts.call("on_map", self, spec)
        self.save()

    def leave(self):
        """Back to the choice of maps (or the editor)."""
        if self.editor:
            self.running = False
            return
        self.save()
        self.state, self.menu_open = "maps", False

    # ------------------------------------------------------------------ saved games
    def save(self):
        """Saves now: the stars won, and the battle as it stands."""
        if self.slot is None or not self.started:
            return False
        self.auto.t = 0.0
        b = self.battle
        on = b is not None and not b.over
        return self.slot.write({"stars": self.stars, "map": self.maps[self.index]["name"],
                                "battle": b.state() if on else None, "flags": saves.plain(self.flags),
                                "scripts": saving.script_state(self.scripts, self)},
                               f"{b.spec['name']}, wave {b.wave}" if on else f"{len(self.stars)} maps won")

    def load(self):
        """Continues the saved game: into its battle, or the choice of maps."""
        d = self.slot.read() if self.slot is not None else None
        if not isinstance(d, dict) or "stars" not in d:
            return False
        self.stars = d["stars"]
        k = next((i for i, m in enumerate(self.maps) if m["name"] == d["map"]), None)
        if d["battle"] and k is not None and d["battle"].get("key") == tower.map_key(self.maps[k]):
            self.go(k, d)
        else:
            self.flags.update(d["flags"])
            self.state = "maps"
        return True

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
                self.look(self.target[0] - (p1[0] - p0[0]), self.target[1] - (p1[2] - p0[2]))

    def _up(self, f):
        one = len(self.fingers) == 1
        self.fingers.pop(f.id, None)
        self.pinch = None
        if one and not f.cancelled and self.frame_ is not None and math.hypot(f.dx, f.dy) <= 12 * self.pad.scale:
            self.tap(f.x, f.y)

    def look(self, x, z):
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
                self.build(self.pick, spot)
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
    def build(self, kind, spot):
        """Builds a kind at a spot, or says why not. The new tower, or None."""
        why = self.battle.can_build(kind, spot)
        if why:
            self.say(why, 2.0)
            self.play("ui_error", 0.5)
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
            if self.keys.mouse or self.pick == kind:
                self.build(kind, spot)
                self.pick = None
            else:
                self.pick = kind
            return
        self.sel = self.spot = None
        self.pick = None if self.pick == kind else kind
        self.play("ui_click", 0.4)

    def upgrade(self):
        if self.sel is not None and not self.battle.upgrade(self.sel):
            if tower.stats(self.sel["kind"], self.sel["level"])["upgrade"] is not None:
                self.say("Not enough gold", 2.0)
            self.play("ui_error", 0.5)

    def sell(self):
        if self.sel is not None:
            self.battle.sell(self.sel)
            self.sel = None

    def next_wave(self):
        return self.battle.next_wave()

    def _controls(self, dt):
        k, b = self.keys, self.battle
        if imgui.get_io().want_text_input:
            return
        pan = self.dist * 0.7 * dt
        self.look(self.target[0] + k.axis(("a", "left"), ("d", "right")) * pan,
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
            self.speed = SPEEDS[(SPEEDS.index(self.speed) + 1) % len(SPEEDS)]
        if k.tap("u"):
            self.upgrade()
        if k.tap("x"):
            self.sell()
        if k.tap(3):
            self.pick = self.sel = self.spot = None

    # ------------------------------------------------------------------ each frame's play
    def step(self, dt):
        b = self.battle
        if not self.paused and not self.menu_open:
            b.step(dt * self.speed)
            self.scripts.call("on_update", self, dt * self.speed)
            self.fx.step(dt * self.speed)
            for c in self.corpses:
                c["dead"] += dt * self.speed
        self.corpses = [c for c in self.corpses if c["dead"] < 2.2]
        self.beams = [(what, pts, t - dt) for what, pts, t in self.beams if t > dt]
        self.floats = [(p, text, col, t - dt) for p, text, col, t in self.floats if t > dt]
        self.shake = max(0.0, self.shake - dt * 2.0)
        events, b.events = b.events, []
        for what, d in events:
            getattr(self, "_on_" + what)(d)
        if self.weather is not None:
            self.weather.step(dt, _np((self.target[0], 12.0, self.target[1])))
        if self.music is not None:
            busy = len(b.creeps) + len(b.queue)
            boss = any(c["kind"] == "boss" for c in b.creeps)
            self.music.set(0.95 if boss else 0.35 + min(0.45, busy * 0.03) if busy else 0.12)
            self.music.update(dt)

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
        self.scripts.call("on_kill", self, c)

    def _on_leak(self, d):
        c = d["creep"]
        gx, gz = self.battle.track.points[-1]
        self.fx.spawn("shield_break", (gx, 2.0, gz), 4.0)
        self.floats.append(((gx, 4.5, gz), f"-{c['lives']}", (1.0, 0.35, 0.3), 1.2))
        self.shake = max(self.shake, 0.4)
        self.play("alarm", 0.5, gap=1.0)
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
        first = len(self.stars) < len(self.maps)
        name = self.battle.spec["name"]
        self.stars[name] = max(self.stars.get(name, 0), d["stars"])
        self.pick = self.sel = self.spot = None
        self.play("quest_complete", 0.8)
        gx, gz = self.battle.track.points[-1]
        for k in range(3):
            self.fx.spawn("firework_peony", (gx + (k - 1) * 4.0, 6.0 + k, gz), 6.0, seed=k)
        self.scripts.call("on_map_won", self, d["stars"])
        if first and all(m["name"] in self.stars for m in self.maps):
            self.scripts.call("on_won", self)
        self.save()

    def _on_lost(self, d):
        self.pick = self.sel = self.spot = None
        self.play("fail", 0.8)
        gx, gz = self.battle.track.points[-1]
        self.fx.spawn("explosion", (gx, 2.0, gz), 7.0)
        self.scripts.call("on_lost", self)
        self.save()

    # ------------------------------------------------------------------ drawing
    def place_camera(self, f):
        b = self.battle
        self.frame_ = f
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
        self.place_camera(f)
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
            if at is None and self.keys.mouse and self.keys.pointer and not self.ui.wants_mouse:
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
        if self.msg_t > 0 and self.msg:
            size = imgui.calc_text_size(self.msg, wrap_width=f.width * 0.7)
            x, y = (f.width - size[0]) / 2, self._top + 10
            dl.add_rect_filled((x - 12, y - 6), (x + size[0] + 12, y + size[1] + 6), imgui.color_u32(0, 0, 0, 0.6), 6.0)
            imgui.set_next_window_pos((x, y), imgui.Cond_.always)
            imgui.set_next_window_size((f.width * 0.7 + 8, 0))
            imgui.push_style_var(imgui.StyleVar_.window_padding, (0, 0))
            imgui.begin("##words", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_background
                        | imgui.WindowFlags_.no_inputs | imgui.WindowFlags_.no_saved_settings)
            imgui.text_wrapped(self.msg)
            imgui.end()
            imgui.pop_style_var()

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
            self.speed = SPEEDS[(SPEEDS.index(self.speed) + 1) % len(SPEEDS)]
        imgui.same_line()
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
            if imgui.is_item_hovered() and self.keys.mouse:
                about = kind
            imgui.text_colored((1.0, 0.85, 0.35, 1.0) if can else (0.6, 0.5, 0.4, 1.0), str(cost))
            imgui.end_group()
        about = about or self.pick
        if about is not None:
            i = kinds.index(about)
            key = f"  [{KEYS[i]}]" if self.keys.mouse and i < len(KEYS) else ""
            more = "" if self.spot is None or self.keys.mouse else "  Tap again to build."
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
                t["mode"] = tower.AIMS[(i + 1) % len(tower.AIMS)]
        if imgui.button(f"Sell (+{b.worth(t)})", wide):
            self.sell()
        imgui.end()

    # ------------------------------------------------------------------ screens
    def _centred(self, f, title, width=400):
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(width * self.pad.scale, f.width * 0.94), 0))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)

    def screens(self, f):
        """The menu, and the end of a battle."""
        b, k = self.battle, self.pad.scale
        tall = (-1, 40 * k)
        if self.menu_open:
            self._centred(f, f"{b.spec['name']}###menu", 300)
            if imgui.button("Back to it", tall):
                self.menu_open = False
            if imgui.button("Start this map again", tall):
                self.go(self.index)
            if imgui.button("Back to the editor" if self.editor else "Choose a map", tall):
                self.leave()
            imgui.end()
        elif b.over:
            won = b.over == "won"
            self._centred(f, ("The core is safe" if won else "The core has fallen") + "###end", 340)
            if won:
                imgui.text(f"{b.stars()} of 3 stars, with {b.lives} of {b.max_lives} lives left.")
                if all(m["name"] in self.stars for m in self.maps) and self.st.get("won_text"):
                    imgui.text_wrapped(self.st["won_text"])
            else:
                imgui.text_wrapped(f"They got through on wave {b.wave} of {len(b.waves)}.")
            if won and self.index + 1 < len(self.maps) and not self.editor:
                if imgui.button(f"On to {self.maps[self.index + 1]['name']}", tall):
                    self.go(self.index + 1)
            if imgui.button("Try again" if not won else "Play it again", tall):
                self.go(self.index)
            if imgui.button("Back to the editor" if self.editor else "Choose a map", tall):
                self.leave()
            imgui.end()

    def title_screen(self, f):
        """The title (Continue and New game), then the choice of maps."""
        k = self.pad.scale
        scene.clear((0.07, 0.09, 0.08, 1))
        self.ui.new_frame(f)
        self._centred(f, self.project.title + "###title", 440)
        if self.state == "title":
            if self.project.data.get("about"):
                imgui.text_wrapped(self.project.data["about"])
            pick = saves.menu(self.slot)
            if pick == "new" or pick == "continue" and not self.load():
                self.stars, self.battle = {}, None
                self.flags.clear()
                if self.slot is not None:
                    self.slot.clear()
                if len(self.maps) == 1:
                    self.go(0)
                else:
                    self.state = "maps"
        else:
            for i, m in enumerate(self.maps):
                n = self.stars.get(m["name"])
                note = f"{n} of 3 stars" if n else "" if self.unlocked(i) else "hold the one before first"
                imgui.begin_disabled(not self.unlocked(i))
                if imgui.button(f"{m['name']}" + (f"   ({note})" if note else "") + f"###map{i}", (-1, 42 * k)):
                    self.go(i)
                imgui.end_disabled()
        imgui.end()
        self.ui.render()
        self.keys.end_frame()
        return self.running

    def frame(self, f):
        """Steps and draws one frame; False once the game should stop."""
        if not self.running:
            return False
        dt = min(f.dt, 0.05)
        self.time += dt
        self.msg_t -= dt
        self.keys.update(playing=self.state == "play")
        if self.state in ("title", "maps"):
            return self.title_screen(f)
        if self.state == "loading":
            if not self.loader.run():
                self.loader.screen(f, self.ui, (0.07, 0.09, 0.08, 1), self.maps[self.index]["name"])
                self.keys.end_frame()
                return True
            self._enter(self.loader.result)
        self.place_camera(f)
        if not self.menu_open and not self.battle.over:
            self._controls(dt)
        self.step(dt)
        if self.slot is not None and not self.battle.over and self.auto.due(dt):
            self.save()
        self.draw_world(f)
        self.ui.new_frame(f)
        self.hud(f)
        self.screens(f)
        self.ui.render()
        if self.keys.tap("escape"):
            if self.pick is not None or self.sel is not None or self.spot is not None:
                self.pick = self.sel = self.spot = None
            elif self.editor:
                self.running = False
            else:
                self.menu_open = not self.menu_open
        self.keys.end_frame()
        if not self.running:
            self.finish()
        return self.running

    def finish(self):
        """Lets go of the touches and the music (the editor calls this when play stops)."""
        self.pad.remove(self.touches)
        if self.music is not None:
            self.music.stop()
            self.music = None
        self.running = False


def play(project, title=None):
    """Plays a tower defence project in a window of its own."""
    from andopy_gui import gl
    view = gl.window(title or project.title)
    ui = imgui.Renderer(view)
    game = Defence(project, view, ui)
    try:
        gl.run(view, game.frame)
    finally:
        game.save()                            # the window closed in mid-play
