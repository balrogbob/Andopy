"""Plays a project: maker.play(folder) runs it in a window of its own; Game(project, view, ui) runs it in a
view the caller draws (the editor's Play button does this).

    game = Game(project, view, ui)
    def draw(f):
        game.frame(f)            # False once the game asks to stop (Stop in the editor, or Quit)

What scripts can use (the game is self.game in a behaviour, and the argument of on_start/on_level/on_update):

    game.player          health, max_health, gold, keys (a set), items, pos, alive
    game.entities        every entity of the level (behaviours)
    game.level           the maker Level (its name, spec, floor and walk helpers)
    game.flags           a dict kept for the whole game: quest state and the like
    game.time            seconds since the level started
    game.say(text)       a message on screen        game.give(gold=, heal=, key=, item=)
    game.player.skills   work skills (procibattle.work.Skills)   game.player.pack  resources and tools
    game.play(sound)     a generated sound          game.effect(name, pos, size=1.0)
    game.spawn(kind, pos, **props)                  a new entity (an enemy, a pickup...)
    game.spawn_unit(name, team, near=None, count=1) commander mode: a unit from the army
    game.award(id, n=1)  gives one of the project's achievements, or n towards its goal (andopy_gui.awards)
    game.rumble("explosion", strength=1.0)  shakes the gamepad or the phone (andopy_gui.rumble.EFFECTS)
    game.next_level() / game.exit_to(name) / game.win(text) / game.lose(text)
"""

import importlib
import importlib.util
import json
import math
import os
import random
import sys
import traceback

import numpy as np

from andopy_gui import awards, carried, controls, ears, imgui, pausing, prizes, procgen, saves, scene, wayback
from procibattle import shields
from andopy_gui.maker import activities as work
from andopy_gui.maker import climate as clim
from andopy_gui.maker import factory as works_mod
from andopy_gui.maker import entities as ent
from andopy_gui.maker import loot
from andopy_gui.maker import project as proj
from andopy_gui.maker import seafloor
from andopy_gui.maker import ships as ships_mod
from andopy_gui.maker import texel as texel_mod
from andopy_gui.maker import things
from andopy_gui.maker import world

TEAM = "blue"
DART = 11.0                                              # metres a second, of what a foe shoots


def _rgba(colour):
    return (colour[0] / 255, colour[1] / 255, colour[2] / 255, 1.0)


def near_line(was, now, a, b):
    """How near something that went from was to now came to the line from a to b."""
    k = np.linspace(0.0, 1.0, 9)[:, None]
    p, along = was + (now - was) * k, b - a
    t = np.clip(((p - a) @ along) / max(1e-9, float(along @ along)), 0.0, 1.0)[:, None]
    return float(np.linalg.norm(p - a - along * t, axis=1).min())


def _np(v):
    return np.array(v, dtype=np.float32)


# --------------------------------------------------------------------------- models, made once

class Models:
    """GPU models of entity model specs ({asset, variant, seed}), made on first use and kept."""

    def __init__(self):
        self._models, self._gpu = {}, {}

    @staticmethod
    def key(spec):   # params count: two species of one world differ only by theirs
        return (spec.get("asset"), spec.get("variant"), int(spec.get("seed", 0) or 0),
                json.dumps(spec.get("params") or {}, sort_keys=True))

    def model(self, spec):
        k = self.key(spec)
        if k not in self._models:
            self._models[k] = procgen.build(k[0], k[1], seed=k[2], **(spec.get("params") or {}))
        return self._models[k]

    def get(self, spec, team=TEAM, animated=False):
        k = self.key(spec) + (team, animated)
        if k not in self._gpu:
            m = self.model(spec)
            self._gpu[k] = procgen.Rig(m, team=team) if animated else procgen.Static(m, team=team)
        return self._gpu[k]

    def wreck(self, spec, team=TEAM):
        k = ("wreck",) + self.key(spec) + (team,)
        if k not in self._gpu:
            self._gpu[k] = procgen.Static(procgen.wreck(self.model(spec), 1), team=team)
        return self._gpu[k]


# --------------------------------------------------------------------------- input: keys, once per view

class Keys(controls.Controls):
    """A view's keys, mouse and control mode (andopy_gui.controls): keys held (held) and pressed since the last
    frame (tapped) as lower-case Tk keysyms, mouse buttons, the wheel, and touch or keyboard and mouse. A game
    locks the mouse for its look (lock_wanted) in the first- and third-person modes."""

    def __init__(self, view):
        super().__init__(view, lock=False)

    def any(self, *names):
        return self.down(*names)


def keys_for(view):
    k = getattr(view, "_maker_keys", None)
    if k is None:
        k = view._maker_keys = Keys(view)
    return k


# --------------------------------------------------------------------------- the player

class Player:
    kind = "player"
    team = TEAM
    radius = 0.4
    solid = False

    def __init__(self, game, spec):
        self.game, self.spec = game, spec
        self.max_health = float(spec.get("health", 100))
        self.health = self.max_health
        w = spec.get("ward")   # a shield spell: {"capacity", "duration", "cooldown"}, or None for none
        self.ward = shields.Shield.spell(float(w.get("capacity", 40)), duration=float(w.get("duration", 8)),
                                         cooldown=float(w.get("cooldown", 12)), radii=(0.8, 1.1, 0.8),
                                         centre=(0.0, 1.0, 0.0)) if w else None
        self.gold, self.keys, self.items = 0, set(), []
        self.level = 1
        self.bonus = 0.0
        self.weapon, self.bag = None, []      # a procedural loot weapon in hand and in the bag (maker.loot)
        self.ammo, self.reload_t, self.frenzy, self.frenzy_t = 0, 0.0, 0, 0.0
        self.pos = np.zeros(3, dtype=np.float32)
        self.yaw, self.pitch = 0.0, 0.0       # heading (degrees, 0 facing +z) and look pitch
        self.hurt_t = 0.0
        self.alive = True
        self.name = "you"
        self.warmth, self.chill_t, self.chill_warned = 100.0, 0.0, False   # maker.climate's exposure
        self.vel = np.zeros(3, dtype=np.float32)                            # sliding on ice
        self.lift = 0.0                                                     # how far off the floor, in a jump
        self.head, self.quiet = np.zeros(3, dtype=np.float32), 1.0          # in a headset: andopy_gui.posture

    def hurt(self, amount, by=None):
        if not self.alive or self.game.state != "play" or self.game.time < self.game.spared:
            return
        if self.ward is not None and self.ward.up and getattr(by, "pos", None) is not None:
            amount = self.game.bubbles.strike(self.ward, scene.translate(*self.pos), amount,
                                              np.asarray(by.pos, dtype=np.float32) + (0, 1.0, 0))
            if amount <= 0:
                self.game.rumble("block")
                return
        amount *= carried.soak()
        self.game.rumble("hurt", min(1.0, 0.5 + 2.0 * amount / max(1.0, self.max_health)))
        self.health -= amount
        self.hurt_t = 0.35
        self.game.play("hurt", 0.7, random.uniform(0.95, 1.05))
        if self.health <= 0:
            self.health = 0
            self.alive = False
            if self.game.company.on:            # friends are still standing, perhaps
                self.game.company.fell(f"{getattr(by, 'name', 'Something')} got you.")
            else:
                self.game.lose(f"{getattr(by, 'name', 'Something')} killed you.")

    def distance(self, other):
        p = other.pos if hasattr(other, "pos") else other
        return float(math.hypot(p[0] - self.pos[0], p[2] - self.pos[2]))


# --------------------------------------------------------------------------- scripts

class Scripts:
    """A project's script files, loaded as modules: classes for entities, and the hooks on_start(game),
    on_level(game, level), on_update(game, dt), on_won(game), and on_save(game) and on_load(game, data) for what
    maker.saving can't see."""

    def __init__(self, project):
        self.modules, self.errors = {}, []
        for rel in project.data.get("scripts", []):
            self.load(project, rel)

    def load(self, project, rel):
        path = project.path(rel)
        name = os.path.basename(rel)
        try:
            spec = importlib.util.spec_from_file_location(f"maker_script_{os.path.splitext(name)[0]}", path)
            mod = importlib.util.module_from_spec(spec)
            folder = os.path.dirname(path)
            if folder not in sys.path:
                sys.path.insert(0, folder)
            spec.loader.exec_module(mod)
            self.modules[name] = mod
        except Exception:  # noqa: BLE001  a broken script is reported, and the game goes on without it
            self.errors.append(f"{rel}: " + traceback.format_exc(limit=3))

    def cls(self, ref):
        """The class for an entity's script ("file.py:ClassName"), or None."""
        if not ref or ":" not in ref:
            return None
        fname, cname = ref.split(":", 1)
        mod = self.modules.get(os.path.basename(fname))
        c = getattr(mod, cname, None) if mod else None
        if c is None:
            self.errors.append(f"{ref}: no such class")
        return c

    def known(self, ref):
        """Whether ref names one of the scripts' own classes of things."""
        fname, _, cname = ref.partition(":")
        c = getattr(self.modules.get(os.path.basename(fname)), cname, None)
        return isinstance(c, type) and issubclass(c, ent.Behaviour)

    def call(self, hook, *args):
        for name, mod in self.modules.items():
            if callable(getattr(mod, hook, None)):
                self.call_one(name, hook, *args)

    def call_one(self, name, hook, *args):
        """One script's hook: what it returns (None if it fails, which is reported)."""
        try:
            return getattr(self.modules[name], hook)(*args)
        except Exception:  # noqa: BLE001
            self.errors.append(f"{name}.{hook}: " + traceback.format_exc(limit=3))
            return None


# --------------------------------------------------------------------------- the game

class Game(awards.Host):
    """One play of a project in view (see the module's doc). level: the level to start at; editor: started
    from the editor (no title screen; Stop returns to it)."""

    def __init__(self, project, view, ui, level=0, editor=False, prepared=None):
        from andopy_gui import touch
        from andopy_gui.maker import company, map2d, modes, onarm, saving
        self.project, self.view, self.ui, self.editor = project, view, ui, editor
        if hasattr(self, "map2d"):           # played again: the last play's touches, sounds and splats go
            self.map2d.leave()
            self.things.close()
            self.mode.leave()
            self.stop_sounds()
            if self._texel is not None:
                self._texel[2].delete()
        else:
            self.company = company.Company(self, alone=editor)      # friends playing together (maker.company)
        self.pad = touch.layer(view)
        self.keys = keys_for(view)
        self.cam = scene.Camera(fov=70, near=0.05, far=300)
        self.treads = ears.Steps(self.cam)              # everybody's footsteps
        self.models = Models()
        self.scripts = Scripts(project)
        self.flags = {}
        self.player = Player(self, project.player)
        self.bubbles = procgen.Shields()      # draws the player's ward, if the game gives one
        self.ships = ships_mod.Hangar(self)  # maker.ships: the player's ship, shipyards and blueprints
        self.player_team = TEAM
        self.mode = modes.make(project.mode, self)
        self.keys.lock_wanted = bool(getattr(self.mode, "locks_mouse", False))
        self.index, self.level, self.loader = level, None, None
        self.prepared = prepared or {}      # levels the editor has built already: {index: Level}
        self.state = "loading" if editor else "title"
        self.entities, self.objectives, self.key_names = [], [], {}
        self.time, self.msg, self.msg_t = 0.0, "", 0.0
        self.talking = None                  # (entity, text, options) or a conversation
        self.shop = None
        self.bag_open = False
        self.result = ""
        self.running = True
        self.on_seat = None                  # a function of a seat entity a game sets: taking the seat (USE)
        self.fx, self.bolts, self.flashes, self.shots = None, [], [], []
        self.darts = []                                  # what foes have shot at the player
        self.sky = self.weather = self.music = self.air = None
        self.climate = None                  # maker.climate: snow, ice and exposure outdoors
        self.works = None                    # maker.factory: the level's belts and machines
        self.map2d = map2d.Map2D(self)       # maker.map2d: the level from above, as sprites (M)
        self.spared = -1.0                    # till when nothing hurts (bought back with a nickel)
        if not editor:                        # (nor aboard a titan or a carrier, which play their own)
            prizes.levels(self._clears)
        self.way = wayback.Way(view)          # the portal to the hub, by where you begin, if it was opened from there
        self.things = things.Things(self)     # maker.things: in a headset, things to pick up and throw
        self.block_ice = None                # voxel_level.Ice: ice on a cold block world's water
        self.digging = None                  # maker.digging: the player digs a block world's blocks
        self.thunder = procgen.WeatherSounds(volume=0.7, warm=False)   # the weather's ambient plays as air
        self._flow = {}
        self.started = False
        self._texel = None                   # (level, look, maker.texel.TexelView) while the look is texel
        self.arm = onarm.Arm(self)           # maker.onarm: what's on the player's arm in a headset, and its menu
        self.cups = saving.awards_for(project, editor)   # the achievements
        self.saved = saving.Keeper(self)     # maker.saving: autosaves, and Continue on the title screen
        if getattr(self, "pause", None) is not None:
            self.pause.release()
        self.pause = None                    # andopy_gui.pausing: a game of its own can be paused (Esc, II, Start);
        if not editor:                       # in the editor and aboard ships, Esc stops it instead
            self.pause = pausing.Pause(
                self.keys, keys=("escape",), how=self._how, leave="Leave the game", awards=self.cups,
                lost=lambda: "" if self.saved.slot is not None else "It isn't saved: you'd start from the beginning.",
                more=self.company.pausing)

    def _how(self):
        return self.mode.mouse_help if self.keys.mouse and self.mode.mouse_help else self.mode.help

    @property
    def busy(self):
        """Whether a window has the player: talk, a shop, the bag, the map, a shipyard."""
        return (self.talking is not None or self.shop is not None or self.bag_open or self.map2d.on
                or self.ships.yard is not None or self.ships.designer is not None)

    @property
    def halted(self):
        """Whether play stands still: paused (friends playing together don't wait)."""
        return self.pause is not None and self.pause.on and not self.company.on

    def _pause_window(self, f):
        if self.pause is None or self.state != "play" or self.busy or not self.player.alive:
            return
        if self.pause.window(f) == "leave":
            self.saved.save()
            if self.company.party is not None:
                self.company.party.leave()
            self.again()

    @property
    def party(self):
        return self.company.party

    @property
    def together(self):
        """Whether friends are playing this together (maker.company); people() says who's up."""
        return self.company.on

    def people(self):
        """The players who are up: each has a name, pos, health and distance(thing)."""
        return self.company.people()

    def again(self):
        """Back to how it was before the first level."""
        self.__init__(self.project, self.view, self.ui, editor=self.editor, prepared=self.prepared)

    # ------------------------------------------------------------------ level flow
    @property
    def spec(self):
        return self.project.levels[self.index]

    def start_level(self, index):
        self.index = index
        self.level = None
        self.loader = None
        self.state = "loading"

    def _load_step(self, f):
        if self.loader is None:
            ready = self.prepared.get(self.index)
            if ready is not None and ready.key == world.level_key(self.spec):
                self.loader = procgen.Loader(iter(()), self.project.title)
                self.loader.done, self.loader.result = True, ready
            else:
                self.loader = procgen.Loader(world.build(self.spec, TEAM), self.project.title)
        if not self.loader.run():
            self.loader.screen(f, self.ui, (0.04, 0.04, 0.05, 1), self.spec["name"])
            return False
        self.level = self.loader.result
        self.prepared[self.index] = self.level
        self._enter_level()
        return True

    def _enter_level(self):
        lv, spec = self.level, self.spec
        lv.refresh(spec)
        self.level.name = spec["name"]
        self.time, self.bolts, self.flashes, self.shots, self.darts = 0.0, [], [], [], []
        self.spared = -1.0
        self.fx = procgen.Effects()
        self.talking = self.shop = None
        self._flow = {}
        for it in lv.movers.items:
            it["open"] = it["target"] = 0.0
        self.player.pos = lv.start[0].copy()
        self.player.yaw = lv.start[1]
        self.player.pitch = 0.0
        self.way.reset()
        self.entities = [self._make(e) for e in spec["entities"]]
        self.objectives = []
        self.key_names = {}
        if spec["encounters"].get("on", True):
            self._from_markers()
        self._safe(work.scatter, self)
        self.works = works_mod.Works(self)     # maker.factory: belts and machines (entities join it in start)
        if spec["goal"] == "exit" and not any(e.kind == "exit" for e in self.entities):
            reach = next((o for o in self.objectives if o["kind"] == "reach"), None)
            where = _np(reach["pos"]) if reach else None
            if where is None or self.player.distance(where) < 4.0:     # a building's way out is its way in:
                boss = next((o for o in self.objectives if o["kind"] == "slay"), None)
                where = _np(boss["pos"]) if boss else lv.far_point()   # behind its boss, or across the level
            if where is not None:
                self.entities.append(self._make(proj.new_entity("exit", where, name="Way out", model=None,
                                                                entity_id="auto_exit")))
        env = spec["environment"]
        sky = env.get("sky", "auto")
        if sky == "auto":
            w = env.get("weather", "none")
            sky = ((procgen.Weather.sky_for(w) if w and w != "none" else None) or "day") if lv.outdoor else None
        self.sky = procgen.Sky(sky, seed=spec["generator"].get("seed", 0)) if sky else None
        w = env.get("weather", "none")
        self.weather = procgen.Weather(w, seed=1) if w and w != "none" and lv.outdoor else None
        env = dict(env, sky=sky or "none")
        self.climate = clim.make(self, lv, env)
        from andopy_gui.maker import digging, voxel_level
        digging.restore(lv)                                    # a block world kept between plays: as it was
        self.block_ice = voxel_level.Ice.make(self, lv, env)   # a cold block world's ice (None elsewhere)
        self.digging = digging.Digging.make(self, lv) if self.project.mode != "commander" else None
        self.player.warmth, self.player.chill_warned = 100.0, False
        self.player.vel = np.zeros(3, dtype=np.float32)
        self._sounds(env)
        if not self.started:
            self._safe(loot.start, self)
            work.setup(self)
        self.player.job = None
        self.work_menu = None
        self.mode.enter_level()
        self.company.enter()
        for e in list(self.entities):
            with self.company.within(e):
                self._safe(e.start)
        self.map2d.enter_level()
        if self.map2d.available():
            self.map2d.preload()
        if not self.started:
            self.started = True
            self.scripts.call("on_start", self)
        self.scripts.call("on_level", self, lv)
        if self.project.mode in ("first_person", "third_person") and not self.editor:
            a = math.radians(lv.start[1])
            self.way.at(lv.start[0], (math.sin(a), 0.0, math.cos(a)), self._open_floor(lv.start[0]),
                        self.project.mode == "third_person")
        self.state = "play"
        self.saved.entered()
        self.company.ready()

    def _ahead(self):
        a = math.radians(self.player.yaw)
        return math.sin(a), 0.0, math.cos(a)

    def _open_floor(self, near):
        """floor(q), for the portal: how high the level's floor is at q, near a place; or None where there's none to
        stand on, or where it's inside a thing."""
        things = []
        for e in self.entities:
            if not e.solid or not e.visible or not e.model or np.linalg.norm(e.pos - near) > 14.0:
                continue
            lo, hi = getattr(self.models.get(e.model, e.team, e.animated), "bounds", (None, None))
            if lo is not None and e.kind == "prop":      # (what it fills; and a man's width about it)
                things.append((np.linalg.inv(np.asarray(e.matrix(), float)), lo, hi, 0.4 / max(0.05, e.scale)))
            else:
                things.append((np.linalg.inv(np.asarray(e.matrix(), float)), np.array((-1.0, 0.0, -1.0)),
                               np.array((1.0, 2.0, 1.0)), 0.0))

        def floor(q):
            n = self.level.grid.node_at(float(q[0]), float(q[1]), float(q[2]))
            if n is None:
                return None
            y = float(self.level.grid.node_y[n])
            for m, lo, hi, wide in things:
                a = m @ (q[0], y, q[2], 1.0)
                if lo[1] < a[1] + 1.8 and a[1] + 0.2 < hi[1] and \
                        all(lo[k] - wide < a[k] < hi[k] + wide for k in (0, 2)):
                    return None
            return y
        return floor

    def _sounds(self, env):
        mood = env.get("music", "auto")
        mood = self.level.data.get("music") if mood == "auto" else mood
        amb = env.get("ambient", "auto")
        amb = self.level.data.get("ambient") if amb == "auto" else amb
        if self.weather is not None and self.weather.preset.get("ambient"):
            amb = self.weather.preset["ambient"]
        if self.music is not None and getattr(self.music, "mood", None) != mood:
            self.music.stop()
            self.music = None
        if mood and mood != "none" and self.music is None:
            self.music = procgen.Music(mood, seed=self.index)
        if self.air is not None:
            self.air.fade(0.0, 1.0)
            self.air = None
        if amb and amb != "none":
            self.air = procgen.play(amb, 0.3, loop=True)

    def stop_sounds(self):
        self.thunder.stop()
        if self.music is not None:
            self.music.stop(0.5)
            self.music = None
        if self.air is not None:
            self.air.fade(0.0, 0.5)
            self.air = None

    def _make(self, spec):
        cls = self.scripts.cls(spec.get("script")) or ent.KINDS.get(spec["kind"], ent.Prop)
        pos = self.level.place(spec)
        try:
            return cls(self, spec, pos)
        except Exception:  # noqa: BLE001
            self.scripts.errors.append(f"{spec.get('script')}: " + traceback.format_exc(limit=3))
            return ent.KINDS.get(spec["kind"], ent.Prop)(self, spec, pos)

    def _from_markers(self):
        """Foes, loot, keys and objectives placed by procibattle.encounters, as entities."""
        data = self.level.data
        locks = {}
        for m in data["markers"]:
            d = m["data"]
            if m["kind"] == "lock" and d.get("what") == "loot":
                locks[d.get("loot")] = d.get("key")
            elif m["kind"] == "lock" and d.get("what") == "door":
                at = _np(d.get("pos") or m["pos"])
                doors = [it for it in self.level.movers.items if it["kind"] == "door" and
                         float(np.linalg.norm((it["pos"] - at)[[0, 2]])) < 2.5]
                if doors:
                    min(doors, key=lambda it: float(np.linalg.norm(it["pos"] - at)))["locked"] = d.get("key") or "key"
            elif m["kind"] == "enemy" and d.get("carries"):
                who = d["enemy"].get("name", "Foe")
                who = who[4:] if who.lower().startswith("the ") else who
                self.key_names[d["carries"]] = f"{who}'s key"
        boss_names = {}
        for m in data["markers"]:
            k, d, pos = m["kind"], m["data"], m["pos"]
            if k == "enemy":
                foe = d["enemy"]
                dmg = foe.get("damage", [5, 8])
                spec = proj.new_entity("enemy", pos, name=foe.get("name", "Foe"), model=dict(foe["model"], seed=7),
                                       yaw=math.degrees(m.get("yaw", 0.0)), entity_id=m["name"],
                                       health=foe.get("health", 30) * 0.5, damage=[v * 0.6 for v in dmg],
                                       speed=2.4 + 0.6 * random.random(), range=foe.get("attack_range", 1.5),
                                       aggro=foe.get("aggro_range", 12.0), gold=(d.get("drops") or {}).get("gold", 3),
                                       boss=d.get("boss", False), carries=d.get("carries") or "")
                spec["props"]["rate"] = foe.get("attack_rate", 1.0)
                spec["props"]["encounter"] = d.get("encounter")
                spec["scale"] = 1.25 if d.get("boss") else 1.0
                e = self._make(spec)
                if d.get("leader"):
                    boss_names[d.get("encounter")] = e
                self.entities.append(e)
            elif k == "loot":
                contents = d.get("contents") or {}
                spec = proj.new_entity("chest", pos, name=d.get("kind", "chest").replace("_", " ").capitalize(),
                                       yaw=math.degrees(m.get("yaw", 0.0)), entity_id=m["name"],
                                       gold=contents.get("gold", 0), key=locks.get(d.get("id")) or "")
                spec["props"]["items"] = contents.get("items", [])
                e = self._make(spec)
                lids = self.level.movers.near(e.pos, 1.6, "lid")
                if lids:
                    e.mover = min(lids, key=lambda it: float(np.linalg.norm(it["pos"] - e.pos)))
                elif d.get("source") == "feature":
                    e.model = None      # a coffin, an urn: part of the level already
                self.entities.append(e)
            elif k == "key":
                self.entities.append(self._make(proj.new_entity(
                    "pickup", pos, name="Key", model={"asset": "items/treasure", "variant": "key", "seed": 0},
                    entity_id=m["name"], gold=0, key=d.get("id", "key"))))
                if d.get("name"):
                    self.key_names[d.get("id", "key")] = d["name"]
            elif k == "objective":
                o = dict(d, done=False)
                if o["kind"] == "retrieve":
                    item = o.get("item") or {}
                    pk = self._make(proj.new_entity("pickup", o["pos"], name=item.get("name", "Relic"),
                                                    model={"asset": item.get("asset", "items/treasure"),
                                                           "variant": item.get("variant", "idol"), "seed": 0},
                                                    entity_id="objective_" + o["id"], gold=0,
                                                    item=item.get("name", "relic")))
                    o["entity"] = pk
                    self.entities.append(pk)
                elif o["kind"] == "rescue":
                    npc = self._make(proj.new_entity("npc", o["pos"], name=o.get("name", "Prisoner"),
                                                     model=dict(o.get("model") or {"asset": "characters/fantasy",
                                                                                   "variant": "peasant"}, seed=2),
                                                     entity_id="objective_rescue", generated=False,
                                                     lines=["You came for me! Thank you. I'll find my own way out."]))
                    o["entity"] = npc
                    self.entities.append(npc)
                self.objectives.append(o)
        for o in self.objectives:
            if o["kind"] == "slay":
                o["entity"] = boss_names.get(o.get("encounter"))

    # ------------------------------------------------------------------ what scripts and entities call
    def say(self, text, seconds=3.5):
        self.msg, self.msg_t = str(text), seconds

    def dialogue(self, who, text, options=None):
        self.talking = {"who": who, "text": text, "options": options or []}

    def converse(self, who, character):
        """A generated character's dialogue tree (procibattle.rpg.npc), from its start."""
        self.talking = {"who": who, "character": character, "node": "start"}

    def key_name(self, key):
        """What a key id is called on screen ("the Warden's key"); scripts can set game.key_names[id]."""
        name = self.key_names.get(key) or str(key).replace("_", " ")
        return name if name.lower().startswith(("the ", "a ")) else "the " + name

    def give(self, gold=0, heal=0, key=None, item=None, part=None):
        """Gives the player gold, health, a key, an item, or a ship part's blueprint (a part id or family).
        With friends, what one of them is given for something they did is given to all."""
        self.company.gave(gold=max(0, gold), heal=heal, key=key, item=item, part=part)
        self._give(gold, heal, key, item, part)

    def _give(self, gold=0, heal=0, key=None, item=None, part=None):
        p = self.player
        if part:
            self.ships.unlock(part)
        p.gold += int(gold)
        if heal and p.alive:
            p.health = min(p.max_health, p.health + float(heal))
        if key:
            p.keys.add(key)
        if item:
            p.items.append(item)
            self.happened("item", [str(item.get(k) or "") for k in ("name", "variant", "asset")]
                          if isinstance(item, dict) else str(item))

    def play(self, name, volume=0.8, pitch=1.0, at=None):
        try:
            return procgen.play(name, volume, pitch, at=at, camera=self.cam if at is not None else None)
        except Exception:  # noqa: BLE001  a missing sound is no reason to stop a game
            return None

    def effect(self, name, pos, size=1.0, color=(1, 1, 1, 1)):
        if self.fx is not None:
            self.fx.spawn(name, pos, size, color=color)

    def spawn(self, kind, pos, script="", **kw):
        spec = proj.new_entity(kind, pos, entity_id=f"spawned_{len(self.entities)}", **kw)
        spec["script"] = script
        return self._spawned(spec)

    def _spawned(self, spec):
        e = self._make(spec)
        e.own = bool(e.props.pop("own", False))
        self.entities.append(e)
        self.company.spawned(e, spec)
        with self.company.within(e):
            self._safe(e.start)
        return e

    def spawn_unit(self, name, team, near=None, count=1):
        """Commander mode: count units of the army type called name, beside near (a base) or the team's base."""
        kind = next((a for a in self.project.data.get("army", []) if a.get("name") == name), None)
        if kind is None:
            return []
        if near is None:
            near = next((e for e in self.entities if e.kind == "base" and e.team == team and e.alive), None)
        centre = near.pos if near is not None else self.level.start[0]
        out = []
        for k in range(count):
            a = random.uniform(0, 2 * math.pi)
            p = centre + _np((math.cos(a) * 9, 0, math.sin(a) * 9))
            spec = proj.new_entity("unit", p, name=("Enemy " if team != TEAM else "") + kind["name"],
                                   model=dict(kind["model"]), entity_id=f"unit_{len(self.entities)}",
                                   team=team, health=kind.get("health", 40), damage=kind.get("damage", 6),
                                   range=kind.get("range", 8.0), speed=kind.get("speed", 3.0))
            spec["props"]["rate"] = kind.get("rate", 1.0)
            out.append(self._spawned(spec))
        return out

    def drop_pickup(self, pos, name="Loot", **props):
        return self.spawn("pickup", pos, name=name, model={"asset": "items/treasure",
                                                            "variant": "key" if props.get("key") else "coin_pile",
                                                            "seed": 0}, **dict({"gold": 0}, **props))

    def exit_to(self, to="next"):
        if self.state != "play":
            return
        if self.project.data["levels"][self.index]["goal"] == "objectives" and not self.objectives_done():
            self.say("There's still something to do here.", 2.0)
            return
        if self.company.on:                  # everybody goes, as soon as they've heard
            self.company.once("exit", to)
        else:
            self._exit(to)

    def _exit(self, to):
        if to == "win":
            self.happened("level", self.spec["name"])
            self.win()
            return
        names = [lv["name"] for lv in self.project.levels]
        if to in names:
            self._next = names.index(to)
        else:
            self._next = self.index + 1
        self.play("level_up")
        self.happened("level", self.spec["name"])
        if self._next >= len(self.project.levels):
            self.win()
        else:
            self.state = "cleared"
            self.saved.save(self._next)

    def next_level(self):
        self.exit_to("next")

    def travel(self, to):
        """Goes to a level (by name or index) at once, as a lift does: no level complete screen; the player
        arrives at its start."""
        if isinstance(to, str):
            names = [lv["name"] for lv in self.project.levels]
            if to not in names:
                return
            to = names.index(to)
        self.talking = None
        if self.company.on:
            self.company.once("travel", int(to))
            return
        self.play("ui_confirm")
        self.start_level(int(to))

    def win(self, text="You win!"):
        if self.company.on:
            self.company.once("win", text)
        else:
            self._win(text)

    def _win(self, text="You win!"):
        if self.state != "won":
            self.happened("won")
        self.state, self.result = "won", text
        self.play("quest_complete")
        self.scripts.call("on_won", self)
        self.saved.over()

    def lose(self, text="You died.", spare=True):
        """spare: whether a nickel can buy the player back."""
        if self.company.on:
            self.company.once("lose", text)
        else:
            prizes.death(lambda: self._lose(text), self._spared, self.editor or not spare)

    def _spared(self):
        """A nickel (andopy_gui.prizes) has bought the player back: up again on the spot, and safe for a moment."""
        p = self.player
        p.health, p.alive, p.hurt_t = p.max_health, True, 0.0
        self.spared = self.time + 3.0
        self.effect("sparks", p.pos + _np((0, 1.0, 0)), 1.5)

    def _clears(self):
        """What the rainbow cube would do here: the level's done, if one's being played."""
        if self.state != "play" or self.level is None or self.company.on:
            return None
        return self._cube

    def _cube(self):
        if self.pause is not None:
            self.pause.close()
        self._exit("next")

    def _lose(self, text):
        self.state, self.result = "dead", text
        self.play("death_cry", 0.9, 0.8)
        self.rumble("fail")
        self.saved.save(self.index)            # Continue starts the level again, as Try again does

    def on_death(self, thing):
        self.effect("smoke", thing.pos + _np((0, 0.6, 0)), 1.6, color=(0.6, 0.6, 0.65, 0.8))
        if thing.kind == "enemy" or getattr(thing, "team", self.player_team) != self.player_team:
            model = thing.spec.get("model") or {}
            self.happened("kill", [thing.name, str(model.get("variant") or ""), thing.kind])
        self._boom_near(thing.pos, 0.8 if getattr(thing, "tank", False) or thing.kind == "base" else 0.0)
        if getattr(thing, "tank", False):
            self.effect("explosion", thing.pos + _np((0, 1, 0)), 4.0)
            self.play("explosion", at=thing.pos)

    def _boom_near(self, pos, strength):
        """An explosion shakes a player who's close by."""
        d = self.player.distance(pos)
        if strength > 0 and d < 30.0 and self.project.mode != "commander":
            self.rumble("explosion", strength * (1.0 - d / 30.0))

    def target_for(self, foe):
        """Who a foe goes for: the player (with friends, the nearest of them), or in commander mode the nearest of
        the other team's things."""
        if self.company.on:
            return self.company.nearest(foe)
        if self.project.mode != "commander":
            return self.player if self.player.alive else None
        return self.nearest_foe(foe, 1e9)

    def nearest_foe(self, me, within, bases=False):
        team = getattr(me, "team", "red")
        best, bd = None, within
        for e in self.entities:
            if not e.alive or e is me or e.kind not in ("unit", "base", "enemy") or getattr(e, "team", "red") == team:
                continue
            if e.kind == "enemy" and team == "red":
                continue
            if bases and e.kind != "base":
                continue
            d = me.distance(e) - getattr(e, "radius", 1.0)
            if d < bd:
                best, bd = e, d
        return best

    def sees(self, a, b):
        if self.level.clear_line(a.pos, b.pos) or a.distance(b) < 3.0:
            return True
        lean = getattr(b, "head", None)                  # (somebody who looks round a corner can be seen there)
        return lean is not None and math.hypot(lean[0], lean[2]) > 0.15 and \
            self.level.clear_line(a.pos, b.pos + lean * _np((1, 0, 1)))

    def shoot(self, shooter, target):
        """Commander mode: a shot from shooter at target (hits after a moment)."""
        big = getattr(shooter, "tank", False)
        start = shooter.pos + _np((0, 2.0 if big else 1.4, 0))
        self.shots.append({"pos": start, "to": target, "big": big, "by": shooter,
                           "speed": 60.0 if big else 90.0})
        self.play("cannon" if big else "gunshot", 0.5, random.uniform(0.9, 1.1), at=shooter.pos)

    def fling(self, shooter, target=None):
        """A foe's shot at the player (or at a friend: target), from afar: it flies, so that they can step out of its
        way, or stop it."""
        p, c = self.player, self.company
        at = None if target is None or target is p else target
        start = shooter.pos + _np((0, 1.2 * shooter.scale, 0))
        to = (p.pos + p.head if at is None else at.pos) + _np((0, 1.25, 0)) - start
        far = max(0.1, float(np.linalg.norm(to)))
        way = to / far
        self.darts.append({"pos": start + way * min(far * 0.5, 0.5 * shooter.scale), "vel": way * DART, "by": shooter,
                           "life": (shooter.attack_range + 6.0) / DART, "back": False, "at": at,
                           "harm": shooter.roll_damage()})
        if c.on:
            c.flung(self.darts[-1], c.party.me if at is None else at.who)
        self.play("magic_bolt", 0.5, random.uniform(0.75, 0.9), at=start)

    def route(self, who, goal):
        """The next point for who on its way to goal: straight there if the way is clear, else down a
        flow field over the level's floor."""
        goal = _np(goal)
        if who.distance(goal) < 4.0 or self.level.clear_line(who.pos, goal):
            return goal
        return self._flow_step(who.pos, goal)

    def _flow_step(self, pos, goal):
        g = self.level.grid
        coarse = max(1.0, g.cell * 4)

        def ckey(p):
            return int(math.floor(p[0] / coarse)), int(math.floor(p[2] / coarse))

        gk = ckey(goal)
        waters = self.climate or self.block_ice
        if waters is not None:                # the ice changed: the fields were made for the old ice
            stamp = waters.ice_stamp()
            if stamp != getattr(self, "_flow_ice", None):
                self._flow_ice = stamp
                self._flow.clear()
        field = self._flow.get(gk)
        if field is None:
            if len(self._flow) > 24:
                self._flow.clear()
            field = self._flow[gk] = self._make_flow(goal, coarse)
        here = ckey(pos)
        best, bd = None, field.get(here, 1e9)
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = (here[0] + dx, here[1] + dz)
                d = field.get(c)
                if d is not None and d < bd:
                    best, bd = c, d
        if best is None:
            return goal
        return _np(((best[0] + 0.5) * coarse, pos[1], (best[1] + 0.5) * coarse))

    def _make_flow(self, goal, coarse):
        """{coarse cell: distance to goal} over the level's walkable floor (all floors flattened)."""
        g = self.level.grid
        cells = getattr(self.level, "_coarse", None)
        if cells is None or self.level._coarse_size != coarse:
            walk = np.nonzero(g.walk)[0]
            xs = g.origin[0] + (g.node_ix[walk] + 0.5) * g.cell
            zs = g.origin[1] + (g.node_iz[walk] + 0.5) * g.cell
            cells = set(zip(np.floor(xs / coarse).astype(int).tolist(), np.floor(zs / coarse).astype(int).tolist()))
            self.level._coarse, self.level._coarse_size = cells, coarse
        waters = self.climate or self.block_ice
        if waters is not None:                # frozen rivers and lakes join the floor; open water leaves it
            ice, water = waters.water_cells(coarse)
            cells = (cells | ice) - water
        start = (int(math.floor(goal[0] / coarse)), int(math.floor(goal[2] / coarse)))
        dist = {start: 0.0}
        frontier = [start]
        while frontier:
            nxt = []
            for c in frontier:
                d = dist[c] + 1.0
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    n = (c[0] + dx, c[1] + dz)
                    if n in cells and n not in dist:
                        dist[n] = d
                        nxt.append(n)
            frontier = nxt
        return dist

    def objectives_done(self):
        return all(o["done"] for o in self.objectives if o["kind"] != "reach")

    def draw_beacon(self, r, pos, color):
        """A glowing column marking a place (exits, objectives)."""
        if not hasattr(self, "_beacon"):
            self._beacon = scene.Mesh.cube(1.0)
        h = 2.0 + 0.2 * math.sin(self.time * 3)
        r.draw(self._beacon, scene.translate(pos[0], pos[1] + h / 2, pos[2]) @ scene.scale(0.25, h, 0.25), None,
               color, glow=1.0)

    def _safe(self, fn, *args):
        try:
            return fn(*args)
        except Exception:  # noqa: BLE001  a script error is shown and that entity's hook skipped
            err = traceback.format_exc(limit=4)
            if err not in self.scripts.errors:
                self.scripts.errors.append(err)
            return None

    def harm(self, thing, amount, by=None):
        """A blow on a foe: it lands where the foe is looked after (with friends, on the host's device)."""
        if thing.puppet:
            self.company.hit(thing, amount)
        else:
            self._safe(thing.hurt, amount, by)

    # ------------------------------------------------------------------ one step
    def step(self, dt):
        self.time += dt
        self.msg_t -= dt
        p = self.player
        self.company.step(dt)
        voxels = getattr(self.level, "voxels", None)
        if voxels is not None and voxels._bits:       # (before a hand looks for something to climb by)
            voxels.bits.hands(self.view)
        p.hurt_t = max(0.0, p.hurt_t - dt)
        busy = self.ships.busy               # a shipyard's menu is open: the game waits
        if self.talking is None and not busy and self.keys.tap("m") and self.map2d.available():
            self.map2d.set(not self.map2d.on)
        if self.talking is None and self.shop is None and not busy:
            if self.map2d.on:
                self.map2d.step(dt)
            elif p.alive:
                self.mode.step(dt)
                self.way.step(p.pos, self._ahead())
        for e in list(self.entities):
            e._tick(dt)
            if e.grip is None and (e.alive or e.kind in ("enemy", "unit")) and (not e.puppet or e.kind == "animal"):
                with self.company.within(e):
                    self._safe(e.update, dt)
            if self.company.guest:
                self.company.follow(e, dt)
            if e.alive and e.clip in ("walk", "run") and self.project.mode != "commander":
                self.treads.step(id(e), e.pos, "footstep_grass" if self.level.outdoor else "footstep_stone",
                                 max(0.4, getattr(e, "scale", 1.0)))
        self.things.step(dt)
        self._touches()
        if self.talking is None and self.shop is None and not busy:
            if self.keys.tap("r"):
                loot.reload(self)
            if self.keys.tap("b"):
                self.bag_open = not self.bag_open
        loot.tick(self, dt)
        work.tick(self, dt)
        self.works.step(dt)
        self._bolts(dt)
        self._shots(dt)
        self._darts(dt)
        self.level.movers.step(dt)
        self._doors()
        self.fx.step(dt)
        ward = self.player.ward
        if ward is not None:
            ward.step(dt)
            self.bubbles.step(dt)
            self.bubbles.react(ward, scene.translate(*self.player.pos), self.fx)
        if self.weather is not None:
            self.weather.step(dt, self.cam.position)
            if self.weather.struck:      # thunder, later the further off the bolt
                self.thunder.thunder(random.uniform(300.0, 3500.0))
        self.thunder.update(dt)
        if self.climate is not None:
            self.climate.step(dt)
            if not self.company.guest:
                self.climate.foes_on_ice(self.entities, dt)
            if self.project.mode != "commander":
                self.climate.ice_under(p, dt)
                self.climate.expose(p, dt)
        if self.digging is not None:
            self._safe(self.digging.step, dt)
        if self.block_ice is not None:
            self.block_ice.step(dt)
            if self.project.mode != "commander":
                self.block_ice.ice_under(p, dt)
                self.block_ice.expose(p, dt)
        if voxels is not None:
            self._safe(self.level.crumbs, dt, self)
        if self.music is not None:
            self.music.update()
        self._objectives()
        with self.company.within("on_update"):
            self.scripts.call("on_update", self, dt)
        self.cups.watch(gold=self.player.gold, flags=self.flags)
        self._goal()

    def _touches(self):
        if self.project.mode == "commander":
            movers = [u for u in self.entities if u.kind == "unit" and u.alive and u.team == TEAM]
        else:
            movers = [self.player] if self.player.alive else []
        for e in self.entities:
            if not e.alive:
                continue
            inside = any(e.distance(m) < e.radius + 0.3 for m in movers)
            if inside and type(e).touched is not ent.Behaviour.touched:
                with self.company.acting(e):
                    self._safe(e.touched, movers[0] if self.project.mode != "commander" else
                               min(movers, key=e.distance))
            e._inside = inside

    def _doors(self):
        p, w = self.player, self.things.world
        hands = w is not None and w.hands is not None    # (they open doors: andopy_gui.maker.things)
        walkers = [(q.pos, 0.8 if hands and q is p else 2.6) for q in self.company.people()] + [
            (e.pos, 2.6) for e in self.entities if e.alive and e.kind in ("enemy", "unit", "npc")]
        for k, it in enumerate(self.level.movers.items):
            if it["kind"] != "door":
                continue
            if it["locked"]:
                if p.alive and float(np.linalg.norm(it["pos"][[0, 2]] - p.pos[[0, 2]])) < 2.0 \
                        and abs(float(it["pos"][1] - p.pos[1])) < 3:
                    if it["locked"] in p.keys:
                        self.say(f"You unlock the door with {self.key_name(it['locked'])}.")
                        it["locked"] = False
                        self.company.order("door", k)
                    elif self.msg_t <= 0:
                        self.play("gate_rattle", 0.6)
                        self.say(f"Locked. It needs {self.key_name(it['locked'])}.", 2.0)
                continue
            near = any(float(np.linalg.norm(it["pos"][[0, 2]] - q[[0, 2]])) < far
                       and abs(float(it["pos"][1] - q[1])) < 3
                       for q, far in walkers)
            if not near and it.get("by_hand"):
                continue                     # as they left it
            if near and it["target"] == 0.0:
                self.play("door_creak", 0.5, random.uniform(0.9, 1.1), at=it["pos"])
            it["target"] = 1.0 if near else 0.0

    def _bolts(self, dt):
        for b in list(self.bolts):
            loot.steer(self, b, dt)
            b["pos"] = b["pos"] + b["vel"] * dt
            b["life"] -= dt
            hit = None
            for e in self.entities:
                if e.alive and e.kind in ("enemy", "unit", "base") and getattr(e, "team", "red") != TEAM:
                    if float(np.linalg.norm(e.pos + _np((0, 0.9 * e.scale, 0)) - b["pos"])) < 0.7 * e.scale:
                        hit = e
                        break
            wall = not self.level.open_to(b["pos"])
            if hit is not None or wall or b["life"] <= 0:
                self.bolts = [x for x in self.bolts if x is not b]
                at = b["pos"] - b["vel"] * dt
                self.flashes.append({"pos": at, "t": 0.25})
                self.effect("sparks", at, 0.9, color=(0.6, 0.8, 1.0, 1.0))
                if b.get("ghost"):           # a friend's: what it does is done on their device
                    continue
                if b.get("weapon") is not None:
                    self._safe(loot.bolt_hit, self, b, hit, at)
                    if hit is None:
                        self.play("ricochet" if b["weapon"]["stats"]["projectile"] in ("bullet", "slug")
                                  else "arrow_hit", 0.3, random.uniform(0.9, 1.3), at=at)
                elif hit is not None:
                    self.harm(hit, b["damage"], self.player)
                else:
                    self.play("arrow_hit", 0.4, 1.4, at=at)
        for fl in list(self.flashes):
            fl["t"] -= dt
            if fl["t"] <= 0:
                self.flashes = [x for x in self.flashes if x is not fl]

    def _darts(self, dt):
        p = self.player
        for d in list(self.darts):
            was, d["pos"] = d["pos"], d["pos"] + d["vel"] * dt
            d["life"] -= dt
            now, by, end, at = d["pos"], d["by"], d["life"] <= 0, d["at"]
            if at is not None:                           # (a friend's: theirs says what comes of it)
                x = by if d["back"] else at
                end = end or near_line(was, now, x.pos, x.pos + _np((0, 1.7 * x.scale, 0))) < 0.5 * x.scale
            elif d["back"]:                                # (it's on its way to who shot it)
                if by.alive and near_line(was, now, by.pos, by.pos + _np((0, 1.7 * by.scale, 0))) < 0.5 * by.scale:
                    self.harm(by, d["harm"], p)
                    end = True
            elif p.alive:
                what = self.mode.stops(was, now)
                if what is not None:
                    self.effect("sparks", self.mode.blade.middle, 0.9 if what == "parry" else 0.5)
                    if what == "parry" and by.alive:
                        way = by.pos + _np((0, 1.0 * by.scale, 0)) - now
                        d.update(vel=way / max(0.1, float(np.linalg.norm(way))) * DART * 1.4, back=True, life=3.0)
                        self.company.flung(d)
                        continue
                    end = True
                elif near_line(was, now, p.pos + _np((p.head[0], 0.2, p.head[2])),
                               p.pos + p.head + _np((0, 1.65, 0))) < 0.3:
                    self._safe(p.hurt, d["harm"], by)
                    end = True
            if end or not self.level.open_to(now):
                self.darts = [x for x in self.darts if x is not d]
                self.effect("sparks", was, 0.6, color=(1.0, 0.6, 0.35, 1.0))

    def _shots(self, dt):
        for s in list(self.shots):
            to = s["to"].pos + _np((0, 1.0, 0))
            v = to - s["pos"]
            n = float(np.linalg.norm(v))
            if n < s["speed"] * dt or not s["to"].alive:
                self.shots = [x for x in self.shots if x is not s]
                if s["to"].alive:
                    self._safe(s["to"].hurt, s["by"].roll_damage(), s["by"])
                    self.effect("explosion" if s["big"] else "impact", to, 1.8 if s["big"] else 0.8)
                continue
            s["pos"] = s["pos"] + v / n * s["speed"] * dt

    def _objectives(self):
        for o in self.objectives:
            if o["done"]:
                continue
            e = o.get("entity")
            if o["kind"] == "slay" and e is not None and not e.alive:
                o["done"] = True
                self.say(f"{o.get('target', 'The boss')} is slain!")
            elif o["kind"] == "retrieve" and e is not None and not e.alive:
                o["done"] = True
            elif o["kind"] == "rescue" and e is not None and e.line > 0:
                o["done"] = True
            elif o["kind"] == "reach" and self.objectives_done() and self.player.distance(_np(o["pos"])) < 1.8:
                o["done"] = True
            if o["done"]:
                self.happened("quest", [o["kind"], str(o.get("target") or o.get("name") or "")])
                if o["kind"] == "slay":
                    self.happened("boss", str(o.get("target") or ""))

    def _goal(self):
        if self.state != "play":
            return
        goal = self.spec["goal"]
        if goal == "objectives" and self.objectives:
            if all(o["done"] for o in self.objectives) or (
                    self.objectives_done() and not any(o["kind"] == "reach" for o in self.objectives)):
                self.exit_to("next")
        elif goal == "work":
            if work.goal_met(self):
                self.exit_to("next")
        elif goal == "all_foes" and not self.company.guest:
            foes = [e for e in self.entities if e.alive and (e.kind == "enemy" or (
                e.kind in ("unit", "base") and e.team != TEAM))]
            if not foes:
                self.exit_to("next")
            elif self.project.mode == "commander" and not any(
                    e.alive and e.kind in ("unit", "base") and e.team == TEAM for e in self.entities):
                self.lose("Your forces are destroyed.", spare=False)

    def attack_cooldown(self, base):
        """Seconds until the player can attack again: their weapon's, else base (the project's rate)."""
        return loot.cooldown(self, base)

    def attack(self):
        """The player's attack (first and third person): their loot weapon's (maker.loot), else the
        project's: a bolt, or a swing at what's in front."""
        n = len(self.bolts)
        self._attack()
        self.company.shot(self.bolts[n:])

    def _attack(self):
        if loot.attack(self):
            return
        a = self.project.player["attack"]
        dmg = (float(a.get("damage", 10)) + self.player.bonus) * carried.strength()
        if a.get("kind") == "bolt":
            yaw, pitch = math.radians(self.player.yaw), math.radians(self.player.pitch)
            aim = _np((math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)))
            right = _np((-math.cos(yaw), 0, math.sin(yaw)))
            self.bolts.append({"pos": self.player.pos + _np((0, 1.45, 0)) + self.player.head + right * 0.15 + aim * 0.9,
                               "vel": aim * 18.0, "life": 2.0, "damage": dmg})
            self.play("magic_bolt", 0.7, random.uniform(0.95, 1.08))
            self.rumble("tap")
            return
        self.play("sword_swing", 0.7, random.uniform(0.9, 1.1))
        reach = float(a.get("range", 1.8))
        yaw = math.radians(self.player.yaw)
        fwd = _np((math.sin(yaw), 0, math.cos(yaw)))
        for e in self.entities:
            if not e.alive or e.kind not in ("enemy",) and not (e.kind in ("unit", "base") and e.team != TEAM):
                continue
            v = e.pos - self.player.pos
            d = float(math.hypot(v[0], v[2]))
            if d < reach + 0.4 * e.scale and (d < 0.6 or float(v[0] * fwd[0] + v[2] * fwd[2]) / d > 0.35):
                self.struck(e)

    def struck(self, e, power=1.0):
        """A blow of the player's own (the project's attack) lands on e."""
        a = self.project.player["attack"]
        self.harm(e, (float(a.get("damage", 10)) + self.player.bonus) * carried.strength() * power, self.player)
        self.play("sword_hit", 0.7, random.uniform(0.9, 1.1), at=e.pos)
        self.rumble("strike")

    def usable_near(self):
        best, bd = None, None
        for e in self.entities:
            if e.alive and e.usable:
                d = self.player.distance(e)
                if d < e.reach and (bd is None or d < bd):
                    best, bd = e, d
        return best

    def use(self):
        e = self.usable_near()
        if e is not None:
            with self.company.acting(e):
                self._safe(e.use, self.player)
        elif self.digging is not None:       # a block world: work the block in front (maker.digging)
            self._safe(self.digging.use)

    # ------------------------------------------------------------------ drawing
    def lights(self, eye):
        L = procgen.renderer().lights
        lv = self.level
        if self.sky is not None:
            self.sky.apply(L)
            L.fog_near, L.fog_far = max(L.fog_near, 60.0), max(L.fog_far, 200.0)
        elif lv.dark:
            L.sun_dir, L.sun, L.ambient = (0.2, -1.0, 0.3), (0.12, 0.11, 0.1), (0.16, 0.16, 0.19)
            L.fog, L.fog_near, L.fog_far = (0.02, 0.02, 0.03), 6.0, 28.0
        else:
            L.sun_dir, L.sun, L.ambient = (-0.3, -1.0, -0.4), (0.55, 0.53, 0.5), (0.42, 0.42, 0.45)
            L.fog, L.fog_near, L.fog_far = (0.08, 0.08, 0.1), 30.0, 90.0
            if lv.outside is not None:           # under the sea
                lv.outside.light(L)
        if self.project.mode == "commander":
            # seen from high above: brighter, and the fog pushed back past the camera's height
            if self.sky is None:
                L.sun_dir, L.sun, L.ambient = (-0.35, -1.0, -0.25), (0.75, 0.72, 0.68), (0.5, 0.5, 0.54)
            L.fog_near, L.fog_far = max(L.fog_near, 140.0), max(L.fog_far, 420.0)
        if self.weather is not None:
            self.weather.apply(L)
        extra = []
        if lv.dark and self.project.mode != "commander":
            extra.append((eye + _np((0, 0.3, 0)), (0.75, 0.6, 0.45), 8.0))
        extra += [(b["pos"], (0.5, 0.8, 1.6), 5.0) for b in self.bolts]
        extra += [(fl["pos"], (1.2, 1.4, 2.0), 6.0) for fl in self.flashes]
        extra = extra[:4]
        placed = lv.lights + [e.light() for e in self.entities if e.kind == "light" and e.alive]
        L.nearest(placed, eye, 8 - len(extra))
        L.points = extra + L.points
        return L

    def texel_view(self):
        """The level's maker.texel.TexelView when the game's look is texel splatting (None otherwise, or
        where it can't be: other modes, block worlds, no native library)."""
        if not texel_mod.wanted(self) or scene.through is not None:      # (its picture is for one eye)
            return None
        look = dict(self.project.data.get("look") or {})
        t = self._texel
        if t is None or t[0] is not self.level or t[1] != look:
            if t is not None:
                t[2].delete()
            try:
                self._texel = (self.level, look, texel_mod.TexelView(self.level, look))
            except Exception as e:           # no native library here: draw as standard, and say why once
                self.say(f"Texel splatting isn't available ({e}); drawing the standard way")
                self.project.data["look"]["style"] = "standard"
                self._texel = None
                return None
        return self._texel[2]

    def clear_colour(self):
        if self.sky is not None:
            return self.sky.clear_colour
        if self.level.outside is not None and not self.level.dark:
            return (*seafloor.BLUE, 1)
        return (0.02, 0.02, 0.03, 1) if self.level.dark else (0.08, 0.08, 0.1, 1)

    def draw_world(self, f):
        if self.map2d.on:                    # the 2D map is drawn with the HUD
            scene.clear(self.map2d.clear_colour())
            return
        self.mode.place_camera(f)
        L = self.lights(self.cam.position)
        far = 70.0 if self.project.mode != "commander" else 400.0
        shown = [e for e in self.entities if e.visible and float(np.linalg.norm(e.pos - self.cam.position)) < far]
        tv, blocky = self.texel_view(), None
        if tv is not None:                   # the level as texel splats; everything else drawn over them
            tv.render(self, f, L)
            shown = [e for e in shown if not tv.splatted(e)]    # still things are in the splats
            blocky = tv.pixelated(self, f)
            if blocky is not None:           # creatures and people at a fraction of the resolution
                with blocky as br:
                    for e in shown:
                        self._safe(e.draw, br)
                    if self.project.mode == "third_person":
                        self.mode.draw(br)   # the player's own figure, blocky as the rest
                shown = []
            r = tv.actors(self, f, L)
            self.level.movers.draw(r, TEAM)
            self._safe(tv.marks, r)
        else:
            r = procgen.renderer()
            scene.clear(self.clear_colour())
            r.begin(self.cam, f)
            if self.sky is not None:
                self.sky.draw(r)
            self.level.draw(r, TEAM)
        if self.level.outside is not None:
            self.level.outside.draw(r, self.time)
        if self.climate is not None:
            self.climate.draw(r)
        for e in shown:
            self._safe(e.draw, r)
        self.things.draw(r)
        self.way.draw(self.cam, f, L, first=self.project.mode == "first_person")
        self._safe(self.works.draw, r)
        self._safe(self.company.draw, r, self.cam.position, far)
        if not (tv is not None and blocky is not None and self.project.mode == "third_person"):
            self.mode.draw(r)
        if not hasattr(self, "_ball"):
            self._ball = scene.Mesh.sphere(1.0, 10, 6)
        for b in self.bolts:
            r.draw(self._ball, scene.translate(*b["pos"]) @ scene.scale(b.get("size", 0.07)), None,
                   b.get("colour", (0.35, 0.6, 1.0)), glow=1.0)
        for fl in self.flashes:
            r.draw(self._ball, scene.translate(*fl["pos"]) @ scene.scale(0.3 * fl["t"] / 0.25 + 0.05), None,
                   (0.45, 0.7, 1.0), glow=1.0)
        for s in self.shots:
            r.draw(self._ball, scene.translate(*s["pos"]) @ scene.scale(0.35 if s["big"] else 0.15), None,
                   (1.0, 0.85, 0.4), glow=1.5)
        for d in self.darts:
            r.draw(self._ball, scene.translate(*d["pos"]) @ scene.scale(0.08), None, (1.0, 0.5, 0.25), glow=1.6)
        for o in self.objectives:
            if not o["done"] and (o["kind"] != "reach" or self.objectives_done()) and \
                    self.project.levels[self.index]["goal"] == "objectives":
                self.draw_beacon(r, _np(o["pos"]), (1.0, 0.8, 0.3))
        if self.player.ward is not None and self.project.mode in ("first_person", "third_person"):
            self.bubbles.draw(r, self.player.ward, scene.translate(*self.player.pos),
                              visible=0.14 if self.project.mode == "first_person" else None)
        self.fx.draw(r)
        if self.weather is not None:
            self.weather.draw(r)
        self.mode.draw_overlay(r)
        r.end()
        arms = getattr(self.mode, "arms", None)              # (what's brought along from the hub)
        if arms is not None:
            arms.draw(self.cam, f, L)

    # ------------------------------------------------------------------ HUD and screens
    def _centred(self, f, title, width=380):
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(width, f.width * 0.9), 0))
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)

    def hud(self, f):
        p = self.player
        if self.map2d.on:
            self._safe(self.map2d.draw, f)
        dl = self.pause.draw_list() if self.pause is not None else imgui.get_foreground_draw_list()
        air = self.climate or self.block_ice
        if air is not None and self.project.mode != "commander":
            air.overlay(f, dl, imgui, p)
        if p.hurt_t > 0:
            dl.add_rect_filled((0, 0), (f.width, f.height), imgui.color_u32(0.8, 0, 0, p.hurt_t))
        imgui.set_next_window_pos((10, 10))
        imgui.set_next_window_bg_alpha(0.45)
        imgui.begin("##status", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        foes = sum(1 for e in self.entities if e.alive and (e.kind == "enemy" or (e.kind in ("unit", "base")
                                                                                and e.team != TEAM)))
        imgui.text(f"{self.spec['name']}   Gold {p.gold}   Foes {foes}")
        if self.ships.ship is not None:
            imgui.text(f"Ship: {self.ships.ship.get('name', 'ship')} ({self.ships.ship['class']})")
        if self.project.mode != "commander":
            imgui.push_style_color(imgui.Col_.plot_histogram, (0.8, 0.15, 0.15, 1))
            imgui.progress_bar(max(0.0, p.health) / max(1.0, p.max_health), (220, 0),
                               f"{max(0, int(p.health))} / {int(p.max_health)}")
            imgui.pop_style_color()
            w = p.ward
            if w is not None:
                key = "" if self.keys.touch else f" ({self.keys.prompt('g', 'G')})"
                imgui.text(f"Ward {int(w.value)}   {w.left:.0f} s" if w.up else
                           "Ward ready" + key if w.ready else
                           f"Ward in {w.cooldown_left:.0f} s")
            c = self.climate or self.block_ice
            if c is not None and c.hazards:
                hot = c.cause == "heat" and p.warmth < 100
                imgui.push_style_color(imgui.Col_.plot_histogram, (0.95, 0.5, 0.15, 1) if hot else (0.45, 0.7, 1.0, 1))
                imgui.progress_bar(p.warmth / 100.0, (220, 0),
                                   f"{'Heat' if hot else 'Warmth'} {int(p.warmth)}   {c.temp:+.0f} C")
                imgui.pop_style_color()
        if self.spec["goal"] == "objectives":
            for o in self.objectives:
                if o["kind"] == "reach" and not self.objectives_done():
                    continue
                label = {"slay": f"Slay {o.get('target', 'the boss')}",
                         "retrieve": f"Find the {(o.get('item') or {}).get('name', 'relic')}",
                         "rescue": f"Free {o.get('name', 'the prisoner')}",
                         "reach": "Get out"}.get(o["kind"], o["kind"])
                imgui.text(("[x] " if o["done"] else "[ ] ") + label)
        if p.keys:
            imgui.text("Keys: " + ", ".join(sorted(self.key_name(k).removeprefix("the ") for k in p.keys)))
        w = p.weapon
        if w is not None:
            imgui.text_colored(_rgba(w["colour"]), w["name"])
            if w["role"] != "melee":
                imgui.same_line()
                imgui.text("  reloading..." if p.reload_t > 0 else f"  {p.ammo} / {w['stats']['magazine']}")
            if p.frenzy:
                imgui.same_line()
                imgui.text(f"  frenzy x{p.frenzy}")
        if (w is not None or p.bag) and imgui.button(f"Bag {len(p.bag)}/{loot.BAG} (B)"):
            self.bag_open = not self.bag_open
        if self.arm.wrist.menu is not None and imgui.button("Menu" + ("" if self.keys.touch else " (Y)")):
            self.arm.wrist.toggle()
        work.hud_status(self)
        self.works.hud_status()
        self.map2d.hud_status()
        if self.msg_t > 0:
            imgui.text_wrapped(self.msg)
        near = self.usable_near() if self.project.mode != "commander" else None
        if near is not None and self.talking is None:
            imgui.text(f"USE ({self.keys.prompt('@use', 'F, right click' if self.keys.mouse else 'F')}): {near.name}")
        leave = self.company.status()
        if self.editor:
            if imgui.button("Stop (Esc)"):
                self.running = False
        imgui.end()
        self.company.tags(f)
        self.mode.hud(f, dl)
        self._bag_window(f)
        work.hud(self, f)
        self.works.hud(f)
        self._talk_window(f)
        self.ships.window(f)
        self._errors_window(f)
        if leave:
            self.company.party.to_lobby()

    def _errors_window(self, f):
        if not self.scripts.errors:
            return
        imgui.set_next_window_pos((10, f.height - 10), imgui.Cond_.always, (0.0, 1.0))
        imgui.set_next_window_size((min(640, f.width - 20), 0))
        imgui.begin("Script errors", None, imgui.WindowFlags_.no_saved_settings | imgui.WindowFlags_.no_collapse)
        for e in self.scripts.errors[-3:]:
            imgui.text_wrapped(e)
        if imgui.button("Dismiss"):
            self.scripts.errors.clear()
        imgui.end()

    def _talk_window(self, f):
        t = self.talking
        if t is None:
            return
        who = t["who"]
        imgui.set_next_window_pos((f.width / 2, f.height - 20), imgui.Cond_.always, (0.5, 1.0))
        imgui.set_next_window_size((min(560, f.width * 0.92), 0))
        imgui.begin(who.name + "##talk", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)
        close = False
        if "character" in t:
            ch = t["character"]
            node = ch["tree"].get(t["node"]) or {"text": "...", "options": []}
            imgui.text_wrapped(node["text"])
            if self.shop is not None:
                self._shop(ch)
            else:
                for k, opt in enumerate(node["options"]):
                    if imgui.button(f"{opt['text']}##o{k}", (-1, 0)):
                        act = opt.get("action") or ""
                        if act == "open_shop":
                            self.shop = ch
                        if opt.get("next"):
                            t["node"] = opt["next"]
                        else:
                            close = True
                if not node["options"] and imgui.button("Bye", (-1, 0)):
                    close = True
        else:
            imgui.text_wrapped(t["text"])
            for k, (label, fn) in enumerate(t["options"]):
                if imgui.button(f"{label}##o{k}", (-1, 0)):
                    close = True
                    if fn is not None:
                        with self.company.acting(who):
                            self._safe(fn)
            if not t["options"] and imgui.button("OK", (-1, 0)):
                close = True
        if self.keys.tap("escape"):
            close = True
        if close:
            if self.talking is t:
                self.talking = None
            self.shop = None
        imgui.end()

    def _weapon_card(self, w):
        """A loot weapon's card as a tooltip, with how it compares to the one in hand."""
        lines = loot.card_lines(w)
        held = self.player.weapon
        if held is not None and held is not w:
            up = loot.gear.better(w, held)
            lines.append(f"{'+' if up >= 0 else ''}{round(up * 100)}% DPS against your {held['name']}")
        imgui.set_tooltip("\n".join(lines))

    def _bag_window(self, f):
        p = self.player
        if not self.bag_open or (p.weapon is None and not p.bag):
            return
        imgui.set_next_window_pos((f.width - 10, 10), imgui.Cond_.always, (1.0, 0.0))
        imgui.set_next_window_size((min(420, f.width * 0.5), 0))
        imgui.begin("Weapons##bag", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_move
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_saved_settings)
        for k, w in enumerate([p.weapon] + p.bag if p.weapon is not None else list(p.bag)):
            imgui.text_colored(_rgba(w["colour"]), ("In hand: " if w is p.weapon else "") + w["name"])
            if imgui.is_item_hovered():
                self._weapon_card(w)
            imgui.text_disabled(f"{w['rarity']} {w['kind'].lower()}, {w['manufacturer']}, DPS {w['dps']:.0f}")
            if w is not p.weapon:
                if imgui.button(f"Equip##e{k}"):
                    loot.equip(self, w)
                imgui.same_line()
                if imgui.button(f"Drop##d{k}"):
                    loot.drop_from_bag(self, w)
            imgui.separator()
        if imgui.button("Close (B)", (-1, 0)):
            self.bag_open = False
        imgui.end()

    def _shop(self, ch):
        p = self.player
        imgui.text(f"You have {p.gold} gold.")
        for k, item in enumerate(ch.get("shop", [])[:10]):
            price = max(1, int(item.get("price", item.get("value", 10))))
            weapon = item.get("category") == "weapon"
            label = f"{item['name']} [{item['rarity']}]" if weapon else item["name"]
            if weapon:
                imgui.push_style_color(imgui.Col_.text, _rgba(item["colour"]))
            pressed = imgui.button(f"{label}  ({price} gold)##s{k}", (-1, 0))
            if weapon:
                imgui.pop_style_color()
                if imgui.is_item_hovered():
                    self._weapon_card(item)
            if pressed:
                if p.gold < price:
                    self.say("You can't afford that.")
                    self.play("ui_error")
                    continue
                stats = item.get("stats") or {}
                if weapon:
                    if item in p.bag or item is p.weapon:
                        self.say("You already have that one.")
                    elif loot.take(self, item):
                        p.gold -= price
                        self.play("coin")
                elif item.get("category") == "consumable":
                    p.gold -= price
                    heal = stats.get("amount", 35) if stats.get("effect", "heal") == "heal" else 0
                    p.health = min(p.max_health, p.health + float(heal or stats.get("heal", 0) or 0))
                    self.say(f"You {'drink' if 'potion' in item.get('variant', '') else 'take'} the "
                             f"{item['name'].lower()}.")
                    self.play("potion_drink")
                else:
                    p.gold -= price
                    dmg = stats.get("damage")
                    if dmg:
                        p.bonus = max(p.bonus, (sum(dmg) / 2) * 0.4)
                    p.items.append(item)
                    self.say(f"You buy the {item['name'].lower()}.")
                    self.play("coin")
        if p.bag:
            imgui.separator()
            imgui.text("Sell:")
            for k, w in enumerate(list(p.bag)):
                worth = max(1, int(w["value"]) // 2)
                if imgui.button(f"{w['name']}  (+{worth} gold)##sell{k}", (-1, 0)):
                    p.bag.remove(w)
                    p.gold += worth
                    self.play("coin")
                if imgui.is_item_hovered():
                    self._weapon_card(w)
        if imgui.button("Done", (-1, 0)):
            self.shop = None

    def _screens(self, f):
        st = self.state
        if st == "title":
            self._centred(f, self.project.title)
            if self.project.data.get("about"):
                imgui.text_wrapped(self.project.data["about"])
            imgui.text_wrapped(self._how())
            controls.option(self.keys)
            self.cups.menu()
            pick = saves.menu(self.saved.slot)
            if pick == "new" or pick == "continue" and not self.saved.load():
                self.start_level(0)
            if self.company.party is not None and imgui.button("Play with friends", (-1, 40 * self.pad.scale)):
                self.state = "lobby"
            imgui.end()
        elif st == "cleared":
            self._centred(f, "Level complete")
            imgui.text(f"{self.spec['name']} cleared. Gold: {self.player.gold}")
            if self.company.on:
                self.company.after(st)
            elif imgui.button("Go on", (-1, 48)):
                self.start_level(self._next)
            imgui.end()
        elif st in ("dead", "won"):
            self._centred(f, "You win!" if st == "won" else "Game over")
            imgui.text_wrapped(self.result)
            if self.company.on:
                self.company.after(st)
                imgui.end()
                return
            if st == "dead" and imgui.button("Try again", (-1, 48)):
                self.player.health = self.player.max_health
                self.player.alive = True
                self.start_level(self.index)
            if imgui.button("Back to the editor" if self.editor else "Play again", (-1, 40)):
                if self.editor:
                    self.running = False
                else:
                    self.again()
            imgui.end()

    # ------------------------------------------------------------------ a frame
    def frame(self, f):
        """Steps and draws one frame. False once the game should stop (Stop or Esc from the editor)."""
        if not self.running:
            return False
        self.company.listen()
        self.company.called()
        self.keys.pads.bind(self.mode.pad, pointer=self.mode.pad_pointer)
        playing = self.state == "play" and self.player.alive
        if self.pause is not None and self.pause.on and not playing:
            self.pause.close()                 # (a level's end, or a blow, while friends play on)
        self.keys.update(playing=playing and not self.busy and not (self.pause is not None and self.pause.on))
        if self.pause is not None and playing:
            self.pause.step(not self.busy)
        if self.map2d.on and self.state == "play" and self.talking is None and self.shop is None and not self.bag_open:
            self.keys.pads.playing = True      # walking the 2D map (which leaves the mouse free)
        if self.state == "lobby":
            scene.clear((0.05, 0.05, 0.06, 1))
            self.ui.new_frame(f)
            if self.company.party.draw(f) == "back":
                self.company.party.leave()
                self.state = "title"
            self.ui.render()
            self.keys.end_frame()
            return True
        if self.ships.designer is not None:  # a refit: the designer has the whole view until it's done
            if self.company.on and self.state == "play":        # (friends don't wait)
                self.step(min(f.dt, 0.05))
            return self.ships.frame(f)
        if self.state == "loading":
            if not self._load_step(f):
                self.keys.end_frame()
                return True
        dt = min(f.dt, 0.05)
        if self.state == "play" and not self.company.waiting and not self.halted:
            self.step(dt)
            self.saved.step(dt)
        if self.state == "title":
            scene.clear((0.05, 0.05, 0.06, 1))
        elif self.level is not None:
            if self.state != "play" and self.fx is not None:
                self.fx.step(dt)
            self.draw_world(f)
        self.ui.new_frame(f)
        if self.level is not None and self.state in ("play", "cleared", "dead", "won"):
            self.hud(f)
        self._screens(f)
        self.arm.frame(playing and not self.busy and not self.halted and self.project.mode != "commander")
        self._pause_window(f)
        self.keys.hint(f)
        self.ui.render()
        if self.ships.yard is not None and self.keys.tap("escape"):
            self.ships.close()
        elif self.keys.tap("escape") and self.bag_open and self.talking is None and self.shop is None:
            self.bag_open = False
        elif self.editor and self.keys.tap("escape") and self.talking is None:
            self.running = False
        self.keys.end_frame()
        if not self.running:
            self.finish()
        return self.running

    def finish(self):
        """Lets go of the touch regions and sounds (the editor calls this when play stops)."""
        self.mode.leave()
        self.map2d.leave()
        self.things.close()
        self.arm.wrist.menu, self.arm.wrist.open = None, False
        self.stop_sounds()
        if self.company.party is not None:
            self.company.party.leave()
        if self.pause is not None:
            self.pause.release()
        self.keys.pads.bind(None)
        self.keys.update(playing=False)        # frees a locked mouse (back to the editor)
        self.keys.lock_wanted = False
        self.running = False


# modes in stages: the module and class that plays each
STAGED = {"tower": ("tower_play", "Defence"), "racing": ("racing_play", "Racing"),
          "platformer": ("platformer_play", "Platformer"), "table": ("table_play", "Tables"),
          "titan": ("titan_war", "TitanWar"), "voyage": ("voyage_play", "Voyages"),
          "tactics": ("tactics_play", "Skirmishes"), "farm": ("farm_play", "Farms"),
          "dive": ("dive_play", "Dives"), "fishing": ("fishing_play", "Outings"),
          "railway": ("railway_play", "Runs"), "stealth": ("stealth_play", "Nights"),
          "strategy": ("strategy_play", "Battles"), "cosmos": ("cosmos_play", "Voyages"),
          "climb": ("climb_play", "Climbs"), "backrooms": ("backrooms_play", "Wanders")}


def play(folder_or_project, title=None):
    """Runs a project (a folder, a game.json, or a Project) in a window until it closes."""
    from andopy_gui import gl
    p = folder_or_project if isinstance(folder_or_project, proj.Project) else proj.load(folder_or_project)
    if p.mode == "rpg2d":
        from andopy_gui.maker import rpg2d
        rpg2d.play(p, title)
        return
    if p.mode == "space":
        from andopy_gui.maker import space_play
        space_play.play(p, title)
        return
    if p.mode in STAGED:
        importlib.import_module(f"andopy_gui.maker.{STAGED[p.mode][0]}").play(p, title)
        return
    view = gl.window(title or p.title)
    ui = imgui.Renderer(view)
    game = Game(p, view, ui)
    try:
        gl.run(view, game.frame)
    finally:
        game.saved.save()                      # the window closed in mid-play
        if game.company.party is not None:
            game.company.party.leave()
