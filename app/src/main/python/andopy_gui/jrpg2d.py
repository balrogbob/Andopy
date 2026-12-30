"""A whole 2D role-playing game, top-down or isometric, on procibattle.jrpg (the world) and
procibattle.battle (the fights), drawn with Dear ImGui's draw lists:

    from andopy_gui import jrpg2d
    game = jrpg2d.Game("Thistlewick Saga", view="topdown", seed=3, party=("knight", "mage", "cleric"))
    game.run()

Walk with the arrow keys or WASD, or tap (click) where to go; +/- or the mouse wheel zoom. Tap a person,
a chest or a barrel (or face it and press space) to talk to them or open it. Doors are the town's
services: the inn (rest), the shops, the smith, the chapel (healing). Monsters jump out in the wilds
and the dungeons: pick each hero's move from the battle menu and tap a foe to aim it. Beat the boss at
the bottom of every dungeon to win.

Everything is drawn in a background thread the first time and kept on disk (procgen.cache_dir()):
the ground of each map as one image, the buildings, trees, props and people as procibattle
sprites; the game goes on meanwhile, with stand-ins for what isn't drawn yet.

Game holds the state a game (or a test) can reach: world, map, pos, facing, party (hero dicts),
gold, bag ({item: count}), gear (unequipped items), journal ({quest id: state}), flags (a dict for
scripts), mode ("map", "talk", "shop", "service", "party", "battle", "over", "won") and fight (the
battle being shown).

The game maker's 2D RPG mode (andopy_gui.maker.rpg2d) runs a Game in its own window and view: it hands
in window and ui, a ready world (with its hand-placed people and things), and hooks, a function called
as hooks(event, *args) on "start", "map" (a map entered), "update" (dt), "talk" (a person), "use" (a
thing with a "place"), "battle" (the result, the foes) and "won". frame(f) returns False once the game
has stopped (stop(), or Esc in editor mode).
"""
import copy
import hashlib
import json
import math
import os
import random
import threading
import time

from andopy_gui import awards as _awards
from andopy_gui import gamepad, gl, imgui, prizes, procgen, rumble, saves, scene, touch
from procibattle import battle as B
from procibattle import jrpg, rpg, tiles

TILE = {"topdown": 32, "iso": 64}      # tile width in sheet pixels
STEP = 0.2                              # seconds a step takes
BATTLE_PPM = 46
HERO_SIZE = 1.3                         # heroes are drawn a little larger than life in battle
FACES = "swne"                          # the walker sheets' columns
KEYS = {"topdown": {"up": "n", "w": "n", "down": "s", "s": "s", "left": "w", "a": "w", "right": "e", "d": "e"},
        "iso": {"up": "n", "w": "n", "down": "s", "s": "s", "left": "w", "a": "w", "right": "e", "d": "e"}}
SKY = {"plains": (0.36, 0.52, 0.3), "forest": (0.2, 0.36, 0.2), "desert": (0.62, 0.52, 0.32),
       "marsh": (0.3, 0.36, 0.26), "snow": (0.7, 0.76, 0.82), "dungeon": (0.16, 0.14, 0.13),
       "crypt": (0.14, 0.13, 0.17), "cave": (0.15, 0.14, 0.12), "mine": (0.18, 0.15, 0.12),
       "sewer": (0.13, 0.16, 0.13), "prison": (0.15, 0.14, 0.14)}
KEEPER = {"inn": "innkeeper", "shop": "merchant", "smith": "blacksmith", "magic": "mage", "chapel": "priest"}
WEAPONS = ("melee", "ranged", "magic")


def col(r, g, b, a=1.0):
    return imgui.color_u32(r, g, b, a)


# --------------------------------------------------------------------------- art, made in the background

def _cached(key, make):
    """(image, info) for key, from procgen's cache, else made by make() and kept."""
    from procibattle import pngio
    name = "jrpg_" + hashlib.sha1(repr(key).encode()).hexdigest()[:16]
    path = os.path.join(procgen.cache_dir(), name)
    try:
        img = pngio.read_png(path + ".png")
        with open(path + ".json", encoding="utf-8") as fh:
            return img, json.load(fh)
    except (OSError, ValueError):
        pass
    img, info = make()
    try:
        pngio.write_png(path + ".png", img)
        with open(path + ".json", "w", encoding="utf-8") as fh:
            json.dump(info, fh)
    except OSError:
        pass
    return img, info


class Art:
    """Sprites and map ground for one view, rendered in a background thread: each getter returns the
    thing, or None while it's still being drawn (ask again next frame)."""

    def __init__(self, view, tile):
        self.view, self.tile = view, tile
        self.ready, self.failed = {}, {}
        self._queue, self._jobs = [], {}
        self._lock = threading.Lock()
        self._thread = None

    def _get(self, key, make):
        got = self.ready.get(key)
        if got is not None or key in self.failed:
            return got
        with self._lock:
            if key not in self._jobs:
                self._jobs[key] = make
                self._queue.append(key)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._work, name="jrpg-art", daemon=True)
                self._thread.start()
        return None

    def _work(self):
        while True:
            with self._lock:
                if not self._queue:
                    self._thread = None
                    return
                key = self._queue[0]
                make = self._jobs[key]
            try:
                self.ready[key] = make()
            except Exception as e:  # noqa: BLE001  (drawn as a stand-in)
                self.failed[key] = e
            with self._lock:
                self._queue.pop(0)

    @property
    def busy(self):
        return bool(self._queue)

    @property
    def progress(self):
        return len(self.ready) + len(self.failed), len(self._jobs)

    def wait(self, timeout=None):
        end = None if timeout is None else time.monotonic() + timeout
        while self._queue:
            if end is not None and time.monotonic() > end:
                return False
            time.sleep(0.01)
        return True

    # ---- what there is to draw
    def walker(self, model):
        p = tuple(sorted((model.get("params") or {}).items()))
        key = ("walker", self.view, self.tile, model["asset"], model["variant"], model.get("seed", 0), p)
        return self._get(key, lambda: procgen.Sheet2D(*_cached(key, lambda: jrpg.walker_sheet(
            model["variant"], self.view, self.tile, model["asset"], model.get("seed", 0), model.get("params")))))

    def object(self, o):
        key = ("object", self.view, self.tile, o["asset"], o["variant"], o["kind"])
        return self._get(key, lambda: procgen.Sheet2D(*_cached(key, lambda: jrpg.object_sheet(
            o["asset"], o["variant"], self.view, self.tile, o["kind"]))))

    def battler(self, model, side):
        p = tuple(sorted((model.get("params") or {}).items()))
        key = ("battler", model["asset"], model["variant"], model.get("seed", 0), p, side, BATTLE_PPM)
        return self._get(key, lambda: procgen.Sheet2D(*_cached(key, lambda: jrpg.battler_sheet(
            model, side, BATTLE_PPM))))

    def ground(self, m):
        """The map's ground as [(x, y, Sheet2D)] pieces (at most 1024 pixels a side, for small GPUs)."""
        sig = hashlib.sha1(("".join("".join(r) for r in m.ground) + repr(m.priority)).encode()).hexdigest()[:12]
        key = ("ground", self.view, self.tile, m.id, sig)

        def make():
            def draw():
                ts = jrpg.tileset(self.tile, self.view)
                img = tiles.render_layers(m.layers(ts), ts)
                return img, {"w": int(img.shape[1]), "h": int(img.shape[0])}
            img, _ = _cached(key, draw)
            out, n = [], 1024
            for y in range(0, img.shape[0], n):
                for x in range(0, img.shape[1], n):
                    part = img[y:y + n, x:x + n]
                    h, w = part.shape[:2]
                    info = {"cell": [w, h], "anchor": [0, 0], "animations": {"idle": {"row": 0, "frames": 1,
                                                                                       "fps": 1, "loop": True}}}
                    out.append((x, y, procgen.Sheet2D(part.copy(), info)))
            return out
        return self._get(key, make)


# --------------------------------------------------------------------------- the game

def hero_model(h, i):
    return {"asset": "characters/fantasy", "variant": h["class"], "params": {"style": "chibi"}, "seed": i + 1}


class Game(_awards.Host):
    """See the module docstring. view: "topdown" or "iso"; party: hero classes; the world's shape:
    towns, dungeons, floors, size, style (see procibattle.jrpg.world)."""

    # the achievements of a game that isn't given its own (awards=...): see andopy_gui.awards.Rules
    AWARDS = [
        {"id": "first", "title": "Baptism of Fire", "about": "Win a battle", "icon": "attack", "when": "battle"},
        {"id": "battles", "title": "Seasoned", "about": "Win 50 battles", "icon": "sword", "goal": 50,
         "when": "battle"},
        {"id": "boss", "title": "Lord of Nothing Now", "about": "Beat the master of a dungeon", "icon": "boss",
         "when": "boss"},
        {"id": "quest", "title": "A Favour Done", "about": "Finish a quest", "icon": "quest", "when": "quest"},
        {"id": "quests", "title": "Everybody's Friend", "about": "Finish five quests", "icon": "like", "goal": 5,
         "when": "quest"},
        {"id": "gold", "title": "Well Heeled", "about": "Have 1,000 gold", "icon": "gold", "goal": 1000,
         "when": "gold"},
        {"id": "won", "title": "Peace Returns", "about": "Beat every dungeon's master", "icon": "trophy",
         "when": "won"}]

    def __init__(self, title, view="topdown", seed=0, party=("knight", "mage", "cleric"), towns=2, dungeons=2,
                 floors=2, size=56, style="temperate", intro="", zoom=None, gold=60, level=1, items=None,
                 goal="bosses", world=None, window=None, ui=None, hooks=None, editor=False, start=None, save=None,
                 awards=None):
        self.title, self.view, self.seed, self.intro = title, view, seed, intro
        self.classes, self.shape = list(party), dict(towns=towns, dungeons=dungeons, floors=floors, size=size,
                                                     style=style)
        self.start_level, self.goal, self.hooks, self.editor = max(1, int(level)), goal, hooks, editor
        self.tile = TILE[view]
        self.zoom = zoom or (1.5 if view == "topdown" else 1.0)
        self.win = window if window is not None else gl.window(title)
        self.ui = ui if ui is not None else imgui.Renderer(self.win)
        self.pad = touch.layer(self.win)
        self.running = True
        self.art = Art(view, self.tile)
        self.rng = random.Random(f"jrpg2d-{seed}")
        self.world = self.map = None
        self.pos, self.facing, self.move, self.path, self.then = [0, 0], "s", None, [], None
        self.party, self.gold, self.gear = [], gold, []
        self.bag = dict(items) if items is not None else {"health_potion": 3, "mana_potion": 1}
        self.journal, self.kills, self.bosses, self.flags = {}, {}, set(), {}
        self.given_world, self.start = world, start     # world: a World, or a function making one
        self.mode, self.talking, self.node, self.shop, self.service, self.fight = "map", None, None, None, None, None
        self.note, self.note_t, self.t, self.walkers = "", 0.0, 0.0, {}
        self.last_town = None
        self.keys, self.fingers = set(), {}
        self.loader = None
        self.won_shown, self.won_text = False, None
        # save: True (under the game's title), a name or a saves.Slot: it saves itself and offers Continue
        self.slot = save if isinstance(save, saves.Slot) or not save else saves.Slot(title if save is True else save)
        self.auto, self.saved, self._was, self._cast = saves.Auto(), None, "map", {}
        if awards is None:                      # an awards.Rules, or the usual ones
            awards = _awards.Rules(self.slot.name if self.slot is not None else title,
                                   self.AWARDS, keep=self.slot is not None)
        self.cups = awards
        self.keeps = None                       # (what else to save, what to do with it): two functions
        self.choosing = self.slot is not None and self.saved_here() is not None
        self.encounters = True          # random fights in the wilds and dungeons
        self.touch = self.pad.on_touch(down=self._down, move=self._drag, up=self._up, name="jrpg",
                                       claim=lambda f: self.running)
        self.pads = gamepad.layer(self.win)     # a gamepad walks (the stick or d-pad), A uses, Start is the party
        self.win.master.bind("<KeyPress>", self._key_down, add="+")
        self.win.master.bind("<KeyRelease>", lambda e: self.keys.discard(e.keysym.lower()), add="+")
        try:                                    # a mouse's wheel zooms (a view without one has no such event)
            self.win.master.bind("<MouseWheel>", self._wheel, add="+")
        except Exception:  # noqa: BLE001
            pass

    def run(self):
        try:
            gl.run(self.win, self.frame)
        finally:
            self.save()

    def stop(self):
        """Ends the game: frame() returns False from now on, and it lets go of touches and keys."""
        if self.touch is not None:
            self.pad.remove(self.touch)
            self.touch = None
        self.running = self.pads.playing = False
        self.pads.bind(None)
        self.keys.clear()

    def hook(self, event, *args):
        if self.hooks is not None:
            self.hooks(event, *args)

    def win_game(self, text=None):
        """The game is won (scripts can call this): the closing screen, with text if given."""
        if not self.won_shown:
            self.mode, self.won_shown, self.won_text = "won", True, text
            self.happened("won")
            self.hook("won")

    # ---- setting up
    def _setup(self):
        yield 0.05, "Shaping the land"
        w = self.given_world
        self.world = (w() if callable(w) else w) or jrpg.world(self.seed, **self.shape)
        self.party = B.party(self.classes, self.start_level, self.seed)
        self._cast = {k: [n["id"] for n in m.npcs] for k, m in self.world.maps.items()}
        yield 0.3, "Drawing the map"
        mid, x, y = self.start or (self.world.start_map, *self.world.maps[self.world.start_map].start)
        facing, d = "s", self.saved
        if d is not None and d["map"] in self.world.maps:
            self._resume(d)
            mid, (x, y), facing = d["map"], d["pos"], d["facing"]
        self.enter(self.world.maps[mid], x, y, facing)
        while self.art.ground(self.map) is None:
            yield 0.3 + 0.3 * (1 - len(self.art._queue) / max(1, len(self.art._jobs))), "Drawing the map"
            time.sleep(0.02)
        yield 0.7, "Drawing the party"
        while self.art.walker(hero_model(self.party[0], 0)) is None:
            yield 0.8, "Drawing the party"
            time.sleep(0.02)
        for i, h in enumerate(self.party):
            self.art.battler(hero_model(h, i), "party")
        self.say(self.intro or f"Welcome to {self.map.name}.")
        self.hook("start")
        if d is not None:                       # over what a script's start did
            self._resume(d)
            if self.keeps:
                self.keeps[1](d.get("extra"))
            self.say(f"Welcome back. {self.map.name}.")

    # ---- saved games
    def _world_id(self):
        return [self.seed, dict(self.shape)]

    def saved_here(self):
        """The slot's saved game if it's from this world (the same seed and shape), else None."""
        d = self.slot.read()
        return d if isinstance(d, dict) and d.get("world") == self._world_id() else None

    def capture(self):
        """The game as plain data (see andopy_gui.saves)."""
        maps = {}
        for k, m in self.world.maps.items():
            here = {n["id"] for n in m.npcs}
            maps[k] = {"opened": [i for i, o in enumerate(m.objects) if o.get("opened")],
                       "gone": [i for i in self._cast.get(k, []) if i not in here],
                       "given": [n["id"] for n in m.npcs if n.get("given")]}
        return {"world": self._world_id(), "map": self.map.id, "pos": list(self.pos), "facing": self.facing,
                "party": self.party, "gold": self.gold, "gear": self.gear, "bag": self.bag, "journal": self.journal,
                "kills": self.kills, "bosses": self.bosses, "flags": saves.plain(self.flags),
                "last_town": self.last_town, "won": self.won_shown, "maps": maps,
                "extra": self.keeps[0]() if self.keeps else None}

    def save(self):
        """Saves the game now, if it can be: walking about, not in a fight or a talk."""
        if self.slot is None or self.map is None or self.mode != "map":
            return False
        self.auto.t = 0.0
        return self.slot.write(self.capture(), self.map.name)

    def _resume(self, d):
        d = copy.deepcopy(d)
        for k in ("party", "gold", "gear", "bag", "journal", "kills", "bosses", "last_town"):
            setattr(self, k, d[k])
        self.flags.clear()
        self.flags.update(d["flags"])
        self.won_shown = d["won"]
        for k, was in d["maps"].items():
            m = self.world.maps.get(k)
            if m is None:
                continue
            for i in was["opened"]:
                if i < len(m.objects):
                    m.objects[i]["opened"] = True
            m.npcs[:] = [n for n in m.npcs if n["id"] not in was["gone"]]
            for n in m.npcs:
                if n["id"] in was["given"]:
                    n["given"] = True

    def _keep(self, dt):
        """Autosaves: every half minute of walking about, and after a fight, a talk, a shop or a new map."""
        if self.slot is None or self.mode != "map" or self.move is not None:
            return
        now = ("map", self.map.id)
        if self._was != now or self.auto.due(dt):
            self._was = now
            self.save()

    def choose_game(self, f):
        """Continue or a new game: only while there's a saved one."""
        scene.clear((0.08, 0.09, 0.1, 1))
        self.ui.new_frame(f)
        self._box(f, f"{self.title}###title", 380)
        rumble.option()
        self.cups.menu()
        pick = saves.menu(self.slot)
        imgui.end()
        self.ui.render()
        if pick:
            self.choosing = False
            self.saved = self.saved_here() if pick == "continue" else None

    def enter(self, m, x, y, facing="s"):
        """Puts the party on a map (and asks for everything on it to be drawn)."""
        self.map, self.pos, self.facing, self.move, self.path, self.then = m, [x, y], facing, None, [], None
        self.walkers = {}
        self.art.ground(m)
        for o in m.objects:
            self.art.object(o)
        for n in m.npcs:
            self.art.walker(n["model"])
        for z in m.zones.values():
            for v in z["foes"][:4]:
                self.art.battler(rpg.enemy(v)["model"], "foe")
        if m.kind == "town":
            self.last_town = (m.id, list(m.start))
        if m.kind == "dungeon" and getattr(m, "depth", 1) >= getattr(m, "floors", 1):
            self._found_deep(m)
        if self.party:
            self.hook("map", m)

    def say(self, text):
        self.note, self.note_t = text, 4.0

    # ---- screen space
    @property
    def scale(self):
        return self.zoom * self.pad.scale

    def _focus(self):
        """Where the party is drawn, in tiles (between tiles while stepping)."""
        x, y = self.pos
        if self.move:
            (ax, ay), (bx, by), k = self.move
            x, y = ax + (bx - ax) * k, ay + (by - ay) * k
        return x + 0.5, y + 0.5

    def to_screen(self, f, x, y):
        rows = self.map.height if self.view == "iso" else 0
        fx, fy = self._focus()
        cx, cy = jrpg.screen(self.view, fx, fy, self.tile, rows)
        px, py = jrpg.screen(self.view, x, y, self.tile, rows)
        return f.width / 2 + (px - cx) * self.scale, f.height / 2 + (py - cy) * self.scale

    def to_tile(self, f, sx, sy):
        rows = self.map.height if self.view == "iso" else 0
        fx, fy = self._focus()
        cx, cy = jrpg.screen(self.view, fx, fy, self.tile, rows)
        x, y = jrpg.to_tile(self.view, cx + (sx - f.width / 2) / self.scale, cy + (sy - f.height / 2) / self.scale,
                            self.tile, rows)
        return int(math.floor(x)), int(math.floor(y))

    # ---- input
    def _key_down(self, e):
        if not self.running or self.loader is None:
            return
        k = e.keysym.lower()
        self.keys.add(k)
        if k == "escape" and self.editor and self.mode in ("map", "won", "over"):
            self.stop()
        elif k in ("space", "return") and self.mode == "map":
            self.interact(*self.map.facing_tile(*self.pos, self.facing))
        elif k == "escape" and self.mode in ("talk", "shop", "service", "party"):
            self.close()
        elif k == "escape" and self.mode == "battle" and self.fight["phase"] == "target":
            self.fight["phase"] = "choose"
        elif k == "p" and self.mode in ("map", "party"):
            self.mode = "map" if self.mode == "party" else "party"
        elif k in ("plus", "equal"):
            self.zoom = min(3.0, self.zoom * 1.15)
        elif k == "minus":
            self.zoom = max(0.4, self.zoom / 1.15)

    def _wheel(self, e):
        if not self.running or self.loader is None or self.mode == "battle" or self.ui.wants_mouse:
            return
        self.zoom = max(0.4, min(3.0, self.zoom * 1.15 ** (float(getattr(e, "delta", 0) or 0) / 120.0)))

    def _down(self, f):
        self.fingers[f.id] = f

    def _drag(self, f):
        if len(self.fingers) == 2:
            a, b = list(self.fingers.values())
            d = math.hypot(a.x - b.x, a.y - b.y)
            prev = getattr(self, "_pinch", None)
            if prev:
                self.zoom = max(0.4, min(3.0, self.zoom * d / prev))
            self._pinch = d

    def _up(self, f):
        self.fingers.pop(f.id, None)
        if not self.fingers:
            self._pinch = None
        if math.hypot(f.dx, f.dy) <= 14 * self.pad.scale and self.frame_info is not None:
            self.tap(f.x, f.y)

    frame_info = None

    def tap(self, sx, sy):
        """A tap on the screen: in a battle, aims the chosen move at a foe; on the map, walks there
        (and talks to whoever, or opens whatever, is there)."""
        f = self.frame_info
        if self.mode == "battle":
            self._battle_tap(sx, sy)
            return
        if self.mode != "map" or self.map is None:
            return
        x, y = self.to_tile(f, sx, sy)
        self.go(x, y)

    def go(self, x, y):
        """Walk to a tile; if someone or something is there, walk up to it and use it."""
        m = self.map
        if not m.inside(x, y):
            return
        here = tuple(self.move[1]) if self.move else tuple(self.pos)   # where the step under way ends
        busy = m.npc_at(x, y) or (m.object_at(x, y) and m.solid[y][x])
        if busy:
            near = [(x + dx, y + dy) for dx, dy in jrpg.DIRS.values() if m.walkable(x + dx, y + dy)]
            if abs(here[0] - x) + abs(here[1] - y) == 1:
                near.append(here)
            best = None
            for c in near:
                if c == here:
                    p = [list(here)]
                else:
                    p = m.path(here, c, npcs=True)
                if p and (best is None or len(p) < len(best)):
                    best = p
            if best is None or abs(best[-1][0] - x) + abs(best[-1][1] - y) != 1:
                return
            self.path, self.then = [tuple(c) for c in best[1:]], (x, y)
            if not self.path and not self.move:
                self.facing = jrpg.facing_of(x - self.pos[0], y - self.pos[1])
                self.interact(x, y)
            return
        p = m.path(here, (x, y), npcs=True)
        if p:
            self.path, self.then = [tuple(c) for c in p[1:]], None

    # ---- the map
    def step_map(self, dt):
        m = self.map
        if self.move:
            a, b, k = self.move
            k += dt / STEP
            if k < 1:
                self.move = (a, b, k)
                return
            self.move = None
            self.pos = list(b)
            if self.arrived():
                return
        want = None
        for k, d in KEYS[self.view].items():
            if k in self.keys:
                want = d
        if want:
            self.path, self.then = [], None
            dx, dy = jrpg.DIRS[want]
            self.facing = want
            self.try_step(self.pos[0] + dx, self.pos[1] + dy)
        elif self.path:
            nx, ny = self.path[0]
            self.facing = jrpg.facing_of(nx - self.pos[0], ny - self.pos[1])
            if self.try_step(nx, ny):
                self.path.pop(0)
            else:
                self.path = []
        elif self.then:
            x, y = self.then
            self.then = None
            self.facing = jrpg.facing_of(x - self.pos[0], y - self.pos[1])
            self.interact(x, y)
        self.wander(dt)
        del m

    def try_step(self, x, y):
        if not self.map.walkable(x, y):
            return False
        self.move = (tuple(self.pos), (x, y), 0.0)
        return True

    def arrived(self):
        """After each step: exits, doors and random fights. True if the step led somewhere else."""
        m, (x, y) = self.map, self.pos
        e = m.exit_at(x, y)
        if e and e["kind"] == "door":
            self.open_service(e)
            return True
        if e and e.get("to"):
            if e["kind"] == "stairs_down" and e.get("last") and any(n["role"] == "boss" for n in m.npcs):
                self.say("Something guards the way. Defeat it first.")
                return False
            target, tx, ty, facing = self.world.arrive(e)
            self.enter(target, tx, ty, facing)
            self.say(target.name)
            return True
        foes = m.encounter(x, y, self.rng) if self.encounters else None
        if foes:
            self.start_battle(foes)
            return True
        return False

    def wander(self, dt):
        """People with somewhere to wander take a step now and then."""
        for n in self.map.npcs:
            w = self.walkers.setdefault(n["id"], {"t": self.rng.uniform(1, 4), "move": None})
            if w["move"]:
                a, b, k = w["move"]
                k += dt / (STEP * 1.6)
                w["move"] = (a, b, k) if k < 1 else None
                continue
            if not n.get("wander"):
                continue
            w["t"] -= dt
            if w["t"] > 0:
                continue
            w["t"] = self.rng.uniform(1.5, 5)
            d = self.rng.choice(FACES)
            dx, dy = jrpg.DIRS[d]
            x, y = n["cell"][0] + dx, n["cell"][1] + dy
            hx, hy = n.get("home", n["cell"])
            n["facing"] = d
            if (abs(x - hx) + abs(y - hy) <= n["wander"] and self.map.walkable(x, y)
                    and not self.map.exit_at(x, y) and [x, y] != list(self.pos)
                    and not (self.move and tuple(self.move[1]) == (x, y))):
                w["move"] = (tuple(n["cell"]), (x, y), 0.0)
                n["cell"] = [x, y]

    def interact(self, x, y):
        m = self.map
        n = m.npc_at(x, y)
        if n:
            n["facing"] = jrpg.facing_of(self.pos[0] - x, self.pos[1] - y)
            if n["role"] == "boss":
                self.start_battle([n["foe"]] + self._minions(n), boss=n)
            elif n.get("foes"):            # a fight placed by hand: its foes, once
                self.start_battle([dict(e) for e in n["foes"]], boss=n)
            else:
                self.talk(n)
            return
        o = m.object_at(x, y)
        if o and o.get("place"):
            self.hook("use", o)
        if o and o.get("text"):
            self.say(o["text"])
        elif o and ("gold" in o or "items" in o) and not o.get("opened"):
            o["opened"] = True
            self.gold += int(o.get("gold", 0))
            got = [f"{o['gold']} gold"] if o.get("gold") else []
            for v in o.get("items", []):
                it = rpg.item(v)
                self.take(it)
                got.append(it["name"])
            self.say(("Found " + ", ".join(got)) if got else "Nothing inside.")
        elif o and o.get("loot") and not o.get("opened"):
            o["opened"] = True
            drop = rpg.loot(o["loot"], o.get("level", max(1, m.level)), seed=self.rng.randrange(10 ** 6))
            self.gold += drop["gold"]
            got = [f"{drop['gold']} gold"] if drop["gold"] else []
            for it in drop["items"]:
                self.take(it)
                got.append(it["name"])
            self.say(("Found " + ", ".join(got)) if got else "Nothing inside.")
        elif o and o["kind"] == "chest":
            self.say("Empty.")

    def _minions(self, boss):
        z = self.map.zones.get("floor")
        if not z:
            return []
        return [rpg.enemy(self.rng.choice(z["foes"]), z["level"], seed=self.rng.randrange(1000)) for _ in range(2)]

    def take(self, item):
        if item["category"] == "consumable":
            self.bag[item["variant"]] = self.bag.get(item["variant"], 0) + 1
        else:
            self.gear.append(item)
        self.happened("item", [item["variant"], item.get("name", "")])

    # ---- people, shops, services
    def talk(self, n):
        self.mode, self.talking, self.node = "talk", n, "start"
        self.hook("talk", n)
        if self.mode != "talk":         # a hook took over (a fight, another screen)
            return
        q = self.quest_of(n)
        if q and self.journal.get(q["id"]) == "done":
            self.node = "complete"
            self.journal[q["id"]] = "rewarded"
            self.happened("quest", [q["title"], q["type"]])
            r = q["rewards"]
            self.gold += r.get("gold", 0)
            for h in self.party:
                h["xp"] = h.get("xp", 0) + r.get("xp", 0) // max(1, len(self.party))
            for it in r.get("items", []):
                self.take(it)
            self.say(f"Quest done: {q['title']}. +{r.get('gold', 0)} gold")
        elif q and self.journal.get(q["id"]) == "accepted":
            self.node = "progress"

    def quest_of(self, n):
        if not n.get("quest") or self.map.kind != "town":
            return None
        return next((q for q in self.map.village["quests"] if q["id"] == n["quest"]), None)

    def choose(self, opt):
        a = opt.get("action") or ""
        if a == "open_shop":
            self.shop = self.talking
            self.mode = "shop"
            return
        if a.startswith("accept_quest:"):
            qid = a.split(":", 1)[1]
            self.journal[qid] = "accepted"
            q = next((q for q in self.map.village["quests"] if q["id"] == qid), None)
            if q:
                self.say(f"New quest: {q['title']}")
        self.node = opt.get("next")
        if not self.node:
            self.close()

    def open_service(self, door):
        self.service = door
        self.mode = "service"

    def close(self):
        """Back to the map (stepping back out of a doorway)."""
        if self.mode == "service" and self.service:
            x, y = self.service["cell"]
            if self.map.walkable(x, y + 1):
                self.move = ((x, y), (x, y + 1), 0.0)
                self.facing = "s"
        self.mode, self.talking, self.shop, self.service = "map", None, None, None

    def keeper(self, role):
        r = KEEPER.get(role)
        return next((n for n in self.map.npcs if n["role"] == r), None)

    def rest_price(self):
        return 6 + 4 * max(h["level"] for h in self.party)

    def rest(self):
        """A night at the inn: everyone healed and rested, for rest_price() gold. False if too dear."""
        price = self.rest_price()
        if self.gold < price:
            return False
        self.gold -= price
        B.rest(self.party)
        self.say("Everyone wakes rested.")
        return True

    # ---- quests
    def _found_deep(self, m):
        for t in self.world.maps.values():
            if t.kind != "town":
                continue
            for q in t.village["quests"]:
                if self.journal.get(q["id"]) == "accepted" and q["type"] in ("fetch", "rescue", "explore", "deliver") \
                        and q.get("dungeon", "").rsplit("_", 1)[0] == m.id.rsplit("_", 1)[0]:
                    self.journal[q["id"]] = "done"
                    self.say(f"Quest: {q['summary']}: done. Go back to {q['giver']}.")

    def _count_kills(self, foes, boss=None):
        for f in foes:
            self.kills[f["variant"]] = self.kills.get(f["variant"], 0) + 1
        for t in self.world.maps.values():
            if t.kind != "town":
                continue
            for q in t.village["quests"]:
                if self.journal.get(q["id"]) != "accepted" or q["type"] not in ("slay", "boss"):
                    continue
                o = q["objectives"][0]
                if q["type"] == "boss" and boss is not None and boss["foe"]["variant"] == o["target"] \
                        or q["type"] == "slay" and self.kills.get(o["target"], 0) >= o["count"]:
                    self.journal[q["id"]] = "done"
                    self.say(f"Quest: {q['summary']}: done. Go back to {q['giver']}.")

    # ---- battles
    def start_battle(self, foes, boss=None):
        b = B.Battle(self.party, foes, seed=self.rng.randrange(10 ** 6), items=self.bag, can_run=boss is None)
        for f in foes:
            self.art.battler(f["model"], "foe")
        biome = (self.map.variant if self.map.kind == "dungeon" else
                 (self.map.zones.get(self.map.zone[self.pos[1]][self.pos[0]] or "", {}).get("biome", "plains")))
        self.fight = {"b": b, "foes": foes, "boss": boss, "events": [], "wait": 0.6, "phase": "events",
                      "actor": None, "action": None, "anim": {}, "floats": [], "log": [], "spoils": None,
                      "biome": biome, "t": 0.0, "ward_hits": {}, "flares": []}
        self.mode, self.path, self.then = "battle", [], None
        names = ", ".join(f.name for f in b.foes)
        self.fight["log"].append(f"{names} {'appears' if len(b.foes) == 1 else 'appear'}!")

    def step_battle(self, dt):
        F = self.fight
        b = F["b"]
        F["t"] += dt
        F["floats"] = [fl for fl in F["floats"] if F["t"] - fl[4] < 1.2]
        if F["wait"] > 0:
            F["wait"] -= dt
            return
        if F["events"]:
            self._show(F["events"].pop(0))
            return
        if F["phase"] in ("choose", "target", "end"):
            return
        if b.over:
            F["phase"] = "end"
            F["spoils"] = b.finish(self.rng.randrange(10 ** 6))
            if b.result == "won":
                self._count_kills(F["foes"], F["boss"])
                self.happened("battle")
                for foe in F["foes"]:
                    self.happened("kill", [foe["variant"], foe.get("name", "")])
                if F["boss"] is not None:
                    self.happened("boss", F["boss"]["name"])
                self.gold += F["spoils"]["gold"]
                for it in F["spoils"]["items"]:
                    self.take(it)
                if F["boss"] is not None:
                    if F["boss"] in self.map.npcs:
                        self.map.npcs.remove(F["boss"])
                    if F["boss"]["role"] == "boss":
                        self.bosses.add(self.map.id)
                    if F["boss"].get("flag"):
                        self.flags[F["boss"]["flag"]] = True
            self.hook("battle", b.result, F["foes"])
            return
        f = b.next_actor()
        pending, b.pending = list(b.pending), []
        F["events"] += pending
        if b.over:
            return
        F["actor"] = f
        if f.side == "foe":
            F["events"] += b.act(*b.ai(f))
        else:
            F["phase"] = "choose"

    def _show(self, e):
        F = self.fight
        b = F["b"]
        F["log"].append(B.describe(e, b))
        F["log"] = F["log"][-6:]
        t = e["type"]
        F["wait"] = 0.15 if t == "turn" else 0.45
        if t == "turn" and e["action"] not in ("guard", "run") and not e["action"].startswith("item:"):
            F["anim"][e["actor"]] = ("attack", F["t"])
        elif t == "damage":
            if b.get(e["target"]).side != "foe":
                self.rumble("block" if e.get("warded") else "hurt")
            elif e.get("crit"):
                self.rumble("strike")
            F["anim"][e["target"]] = ("hit", F["t"])
            x, y = self._spot(b.get(e["target"]))
            if e.get("warded"):   # the blow bursts on the ward in blue flame
                F["ward_hits"][e["target"]] = F["t"]
                F["flares"].append((e["target"], F["t"], "shield_flare"))
                procgen.play("ward_hit", 0.7)
                F["floats"].append((x - 0.03, y - 0.05, f"-{e['warded']}", (0.5, 0.8, 1), F["t"]))
            F["floats"].append((x, y, str(e["amount"]) + ("!" if e.get("crit") else ""),
                                (1, 0.9, 0.3) if e.get("weak") or e.get("crit") else (1, 1, 1), F["t"]))
        elif t in ("heal", "mana"):
            x, y = self._spot(b.get(e["target"]))
            F["floats"].append((x, y, "+" + str(e["amount"]), (0.4, 1, 0.5) if t == "heal" else (0.5, 0.7, 1), F["t"]))
        elif t == "poison":
            x, y = self._spot(b.get(e["target"]))
            F["floats"].append((x, y, str(e["amount"]), (0.7, 1, 0.3), F["t"]))
        elif t == "ko":
            F["anim"][e["target"]] = ("die", F["t"])
        elif t == "miss":
            x, y = self._spot(b.get(e["target"]))
            F["floats"].append((x, y, "miss", (0.8, 0.8, 0.8), F["t"]))
        elif t == "status" and e["status"] == "ward":
            if e["on"]:
                procgen.play("ward_cast", 0.6)
            elif e.get("broke"):
                F["flares"].append((e["target"], F["t"], "shield_break"))
                procgen.play("ward_break", 0.7)

    def _spot(self, fighter):
        """Where a fighter stands on the battle screen, as fractions of the screen."""
        b = self.fight["b"]
        if fighter.side == "foe":
            i, n = b.foes.index(fighter), len(b.foes)
            return 0.2 + 0.12 * (i % 2) + 0.03 * (i // 2), 0.3 + 0.42 * (i + 0.5) / n
        i, n = b.party.index(fighter), len(b.party)         # clear of the menu at the bottom right
        return 0.72 + 0.04 * i, 0.2 + 0.4 * (i + 0.5) / n

    def act(self, action, target=None):
        """The current hero's move (from the battle menu, or a test)."""
        F = self.fight
        f = F["actor"]
        F["events"] += F["b"].act(f, action, target)
        F["phase"], F["action"] = "events", None

    def pick(self, action):
        F = self.fight
        f = F["actor"]
        targets = F["b"].targets(f, action)
        mv = B.SKILLS.get(action)
        aims = action.startswith("item:") or (mv and mv[1] in ("foe", "ally", "fallen"))
        if aims and len(targets) > 1:
            F["phase"], F["action"] = "target", action
        else:
            self.act(action, targets[0] if targets else None)

    def _battle_tap(self, sx, sy):
        F = self.fight
        if F is None or F["phase"] != "target":
            return
        f = self.frame_info
        b = F["b"]
        best, d = None, 1e9
        for x in F["b"].targets(F["actor"], F["action"]):
            px, py = self._spot(x)
            dd = math.hypot(px * f.width - sx, py * f.height - sy)
            if dd < d:
                best, d = x, dd
        if best is not None and d < 120 * self.pad.scale:
            self.act(F["action"], best)
        del b

    def _beaten(self):
        self.fight, self.mode = None, "over"
        self.rumble("fail")

    def _spared(self):
        B.rest(self.party)
        self.fight, self.mode = None, "map"
        self.say("The party gets up again, as if nothing had happened.")

    def end_battle(self):
        F = self.fight
        result = F["b"].result
        if result == "lost":
            prizes.death(self._beaten, self._spared, self.editor)
            return
        self.fight = None
        self.mode = "map"
        if F["boss"] is not None:
            self.say(f"{F['boss']['name']} is defeated!")
            dungeons = {e["to"].rsplit("_", 1)[0] for e in self.world.maps[self.world.start_map].exits
                        if e["kind"] == "dungeon"}
            done = {b.rsplit("_", 1)[0] for b in self.bosses}
            if self.goal == "bosses" and dungeons <= done:
                self.win_game()

    def wake(self):
        """After a defeat: back at the last town's inn, with half the gold."""
        mid, cell = self.last_town or (self.world.start_map, self.world.maps[self.world.start_map].start)
        B.rest(self.party)
        self.gold //= 2
        self.enter(self.world.maps[mid], *cell, "n")
        self.mode = "map"
        self.say("You wake at the inn, a little poorer.")

    # ---- each frame
    def frame(self, f):
        """Steps and draws a frame; False once the game has stopped."""
        if not self.running:
            return False
        self.frame_info = f
        self.pads.bind({"a": ("space", "Use"), "b": ("space", ""), "x": ("space", ""), "y": ("p", "Party"),
                        "start": ("p", ""), "lb": ("minus", "Zoom out"), "rb": ("plus", "Zoom in"),
                        "select": ("escape" if self.editor else "p", "")})
        self.pads.playing = not self.choosing and self.loader is not None and self.mode == "map"
        if self.choosing:
            self.choose_game(f)
            return True
        if self.loader is None:
            self.loader = procgen.Loader(self._setup(), self.title)
        if not self.loader.run():
            self.loader.screen(f, self.ui, (0.08, 0.09, 0.1, 1), "Drawing the world (only the first time).")
            return True
        dt = min(f.dt, 0.05)
        self.t += dt
        self.note_t -= dt
        self.hook("update", dt)
        self.cups.watch(gold=self.gold, flags=self.flags)
        if self.mode != "map":
            self._was = self.mode
        self._keep(dt)
        if self.mode == "map":
            self.step_map(dt)
        elif self.mode == "battle":
            self.step_battle(dt)
        else:
            self.wander(dt)
        scene.clear((0.06, 0.07, 0.08, 1) if self.map.kind != "dungeon" else (0.04, 0.035, 0.03, 1))
        self.ui.new_frame(f)
        if self.mode == "battle":
            self.draw_battle(f)
            self.battle_menu(f)
        else:
            self.draw_map(f)
            self.hud(f)
            {"talk": self.talk_window, "shop": self.shop_window, "service": self.service_window,
             "party": self.party_window, "over": self.over_window, "won": self.won_window}.get(
                self.mode, lambda f: None)(f)
        self.ui.render()
        return self.running

    # ---- drawing the map
    def draw_map(self, f):
        dl = imgui.get_background_draw_list()
        m, s = self.map, self.scale
        ground = self.art.ground(m)
        rows = m.height if self.view == "iso" else 0
        ox, oy = self.to_screen(f, *jrpg.to_tile(self.view, 0, 0, self.tile, rows))
        if ground:
            for x, y, piece in ground:
                piece.draw(dl, "idle", ox + x * s, oy + y * s, s)
        fx, fy = self._focus()
        items = m.drawables(self.view) + [(jrpg.depth(self.view, fx, fy) + 0.001, "party", None)]
        items.sort(key=lambda t: t[0])
        margin = 260 * s
        for _, what, d in items:
            if what == "object":
                x, y = d["pos"]
                sx, sy = self.to_screen(f, x, y)
                if not (-margin < sx < f.width + margin and -margin < sy < f.height + margin * 2):
                    continue
                sh = self.art.object(d)
                tint = col(0.55, 0.55, 0.55) if d.get("opened") else 0xFFFFFFFF
                if sh:
                    sh.draw(dl, "idle", sx, sy, s, tint=tint)
            elif what == "npc":
                w = self.walkers.get(d["id"], {})
                x, y = d["cell"]
                moving = w.get("move")
                if moving:
                    (ax, ay), (bx, by), k = moving
                    x, y = ax + (bx - ax) * k, ay + (by - ay) * k
                sx, sy = self.to_screen(f, x + 0.5, y + 0.5)
                if not (-margin < sx < f.width + margin and -margin < sy < f.height + margin):
                    continue
                self._walker(dl, d["model"], sx, sy, d.get("facing", "s"), bool(moving), d["name"])
            else:
                sx, sy = self.to_screen(f, fx, fy)
                self._walker(dl, hero_model(self.party[0], 0), sx, sy, self.facing, bool(self.move), "")
        if self.path:
            tx, ty = self.path[-1]
            sx, sy = self.to_screen(f, tx + 0.5, ty + 0.5)
            dl.add_circle(( sx, sy), 6 * s, col(1, 1, 1, 0.7), 0, 2)

    def _walker(self, dl, model, sx, sy, facing, moving, name):
        sh = self.art.walker(model)
        s = self.scale
        if sh is None:
            dl.add_circle_filled((sx, sy - 12 * s), 9 * s, col(0.9, 0.85, 0.7, 0.9))
            return
        row = "walk" if moving else "idle"
        sh.draw(dl, row, sx, sy, s, FACES.index(facing), sh.frame_at(row, self.t * (1.6 if moving else 1)))

    def hud(self, f):
        s = self.pad.scale
        imgui.set_next_window_pos((8 * s, 8 * s), imgui.Cond_.always)
        imgui.set_next_window_bg_alpha(0.6)
        imgui.begin("##where", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                    | imgui.WindowFlags_.no_saved_settings)
        imgui.text(self.map.name)
        imgui.text_disabled(f"{self.gold} gold")
        for h in self.party:
            imgui.text(f"{h['name'][:10]:<10} Lv{h['level']}")
            imgui.same_line()
            imgui.progress_bar(max(0.0, h["hp"] / h["health"]), (70 * s, 0), f"{h['hp']}")
        if imgui.button("Party"):
            self.mode = "party"
        if self.art.busy:
            done, total = self.art.progress
            imgui.text_disabled(f"drawing {done}/{total}")
        imgui.end()
        if self.note and self.note_t > 0:
            imgui.set_next_window_pos((f.width / 2, f.height - 16 * s), imgui.Cond_.always, (0.5, 1))
            imgui.set_next_window_bg_alpha(0.7)
            imgui.begin("##note", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize
                        | imgui.WindowFlags_.no_saved_settings | imgui.WindowFlags_.no_inputs)
            imgui.text(self.note)
            imgui.end()

    def _box(self, f, title, width=440):
        s = self.pad.scale
        imgui.set_next_window_pos((f.width / 2, f.height - 12 * s), imgui.Cond_.always, (0.5, 1))
        imgui.set_next_window_size((min(width * s, f.width - 20 * s), 0), imgui.Cond_.always)
        imgui.begin(title, None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_saved_settings
                    | imgui.WindowFlags_.no_resize | imgui.WindowFlags_.no_move)

    def talk_window(self, f):
        n = self.talking
        tree = n.get("tree") or {}
        node = tree.get(self.node) or {"text": self.rng.choice(n["lines"].get("greeting") or ["..."]), "options": []}
        self._box(f, f"{n['name']} ({n['role']})###talk")
        imgui.text_wrapped(node["text"])
        imgui.separator()
        q = self.quest_of(n)
        for i, opt in enumerate(node.get("options", [])):
            if q and opt.get("next") == "quest" and self.journal.get(q["id"]) in ("accepted", "done", "rewarded"):
                continue
            if imgui.button(f"{opt['text']}##o{i}"):
                self.choose(opt)
        if not node.get("options") or self.node in ("progress", "complete", "accepted"):
            if self.node in ("progress", "complete", "accepted") and imgui.button("Anything else?"):
                self.node = "start"
            if imgui.button("Goodbye"):
                self.close()
        imgui.end()

    def shop_window(self, f):
        n = self.shop
        self._box(f, f"{n['name']}'s wares###shop", 480)
        imgui.text_disabled(f"You have {self.gold} gold")
        for i, it in enumerate(n.get("shop") or []):
            price = it.get("price", it.get("value", 10))
            imgui.text(f"{it['name']}")
            imgui.same_line(220 * self.pad.scale)
            imgui.text_disabled(f"{price} g")
            imgui.same_line(290 * self.pad.scale)
            if self.gold >= price:
                if imgui.small_button(f"Buy##b{i}"):
                    self.gold -= price
                    self.take(dict(it))
                    self.say(f"Bought {it['name']}")
            else:
                imgui.text_disabled("too dear")
        if imgui.button("Done"):
            self.close()
        imgui.end()

    def service_window(self, f):
        d = self.service
        role = d.get("role", "home")
        self._box(f, f"{d.get('name', 'House')}###service")
        keeper = self.keeper(role)
        if role == "inn":
            price = self.rest_price()
            imgui.text_wrapped(f"A warm bed and a hot meal: {price} gold for the whole party.")
            if self.gold >= price and imgui.button("Rest the night"):
                self.rest()
                self.close()
        elif role == "chapel":
            imgui.text_wrapped("Candles and quiet. The priest tends to the hurt and the fallen.")
            if imgui.button("Ask for healing"):
                B.rest(self.party)
                self.say("Your wounds close. The fallen rise.")
                self.close()
        elif role == "home":
            imgui.text_wrapped("A quiet house. Nobody answers the door.")
        if keeper and keeper.get("shop") and imgui.button(f"See {keeper['name']}'s wares"):
            self.shop, self.mode = keeper, "shop"
        if self.mode == "service" and imgui.button("Leave"):
            self.close()
        imgui.end()

    def party_window(self, f):
        s = self.pad.scale
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(520 * s, f.width - 20 * s), min(520 * s, f.height - 20 * s)),
                                   imgui.Cond_.always)
        imgui.begin("Party###party", None, imgui.WindowFlags_.no_collapse | imgui.WindowFlags_.no_saved_settings)
        for i, h in enumerate(self.party):
            imgui.separator_text(f"{h['name']}, level {h['level']} {h['class']}")
            imgui.text(f"HP {h['hp']}/{h['health']}  MP {h['mp']}/{h['mana']}  XP {h.get('xp', 0)}/"
                       f"{rpg.xp_to_next(h['level'])}")
            imgui.text_disabled("Skills: " + (", ".join(k.replace("_", " ") for k in h.get("skills", [])) or "none"))
            imgui.text_disabled("Kit: " + ", ".join(k["name"] for k in h.get("kit", [])))
            usable = [(v, k) for v, k in sorted(self.bag.items())
                      if k > 0 and rpg.CONSUMABLES.get(v, ("",))[0] in ("heal", "mana")]
            for j, (v, k) in enumerate(usable):
                if j:
                    imgui.same_line()
                if imgui.small_button(f"{v.replace('_', ' ')} ({k})##u{i}{v}"):
                    self.use(h, v)
        imgui.separator_text("Gear")
        for j, it in enumerate(list(self.gear)):
            imgui.text(it["name"])
            for i, h in enumerate(self.party):
                imgui.same_line()
                if imgui.small_button(f"{h['name'][:6]}##g{j}_{i}"):
                    self.equip(h, it)
        if not self.gear:
            imgui.text_disabled("Nothing spare.")
        self.cups.menu()
        imgui.separator_text("Quests")
        for t in self.world.maps.values():
            if t.kind == "town":
                for q in t.village["quests"]:
                    st = self.journal.get(q["id"])
                    if st:
                        imgui.bullet_text(f"{q['title']}: {q['summary']} ({st})")
        if imgui.button("Close"):
            self.close()
        imgui.end()

    def use(self, h, v):
        """Uses a healing or mana item from the bag on a hero, outside battle."""
        eff, amount = rpg.CONSUMABLES[v][:2]
        if self.bag.get(v, 0) <= 0:
            return
        if eff == "heal" and h["hp"] > 0:
            h["hp"] = min(h["health"], h["hp"] + amount)
        elif eff == "mana":
            h["mp"] = min(h["mana"], h["mp"] + amount)
        else:
            return
        self.bag[v] -= 1

    def equip(self, h, item):
        """Gives a hero an item, swapping out what they had in its place."""
        def slot(it):
            if it["category"] in WEAPONS:
                return "weapon"
            return it["category"]
        kit = h.setdefault("kit", [])
        old = next((k for k in kit if slot(k) == slot(item)), None)
        if old:
            kit.remove(old)
            self.gear.append(old)
        kit.append(item)
        self.gear.remove(item)
        self.say(f"{h['name']} takes the {item['name']}")

    def over_window(self, f):
        self._box(f, "The party has fallen###over", 360)
        imgui.text_wrapped("Darkness... then voices, and the smell of stew.")
        if imgui.button("Wake up"):
            self.wake()
        imgui.end()

    def won_window(self, f):
        self._box(f, "Peace returns###won", 400)
        imgui.text_wrapped(self.won_text or f"Every dungeon's master is beaten. "
                           f"{self.world.maps[self.world.start_map].name} can breathe again. "
                           "Wander on as long as you like.")
        if imgui.button("Onward"):
            self.mode = "map"
        imgui.end()

    # ---- drawing a battle
    def draw_battle(self, f):
        F = self.fight
        b = F["b"]
        dl = imgui.get_background_draw_list()
        sky = SKY.get(F["biome"], (0.3, 0.4, 0.3))
        top = col(sky[0] * 0.5, sky[1] * 0.5, sky[2] * 0.6)
        mid = col(*sky)
        dl.add_rect_filled_multi_color((0, 0), (f.width, f.height * 0.45), top, top, mid, mid)
        dl.add_rect_filled((0, f.height * 0.45), (f.width, f.height), col(sky[0] * 0.8, sky[1] * 0.8, sky[2] * 0.7))
        scale = f.height / 520.0
        order = sorted(b.fighters, key=lambda x: self._spot(x)[1])
        for x in order:
            px, py = self._spot(x)
            sx, sy = px * f.width, py * f.height
            model = x.source["model"] if x.side == "foe" else hero_model(x.source, b.party.index(x))
            sh = self.art.battler(model, x.side)
            row, t0 = F["anim"].get(x.id, ("idle", 0.0))
            if not x.alive:
                row = "die"
            if sh is None:
                dl.add_circle_filled((sx, sy - 20 * scale), 18 * scale,
                                     col(0.8, 0.3, 0.3, 0.8) if x.side == "foe" else col(0.3, 0.5, 0.9, 0.8))
            else:
                a = sh.info["animations"][row]
                k = int((F["t"] - t0) * a["fps"])
                if row != "idle" and k >= a["frames"]:
                    if row == "die":
                        k = a["frames"] - 1
                    else:
                        F["anim"].pop(x.id, None)
                        row, k = "idle", sh.frame_at("idle", F["t"])
                frame = k % sh.info["animations"][row]["frames"] if row == "idle" else min(k, a["frames"] - 1)
                tint = 0xFFFFFFFF
                if F["phase"] == "target" and x in b.targets(F["actor"], F["action"]):
                    tint = col(1, 1, 0.6) if int(F["t"] * 4) % 2 else 0xFFFFFFFF
                sh.draw(dl, row, sx, sy, scale * (HERO_SIZE if x.side == "party" else 1.0), 0, frame, tint)
            if x.side == "foe" and x.alive:
                w = 50 * scale
                dl.add_rect_filled((sx - w / 2, sy + 6 * scale), (sx + w / 2, sy + 10 * scale), col(0.2, 0.05, 0.05))
                dl.add_rect_filled((sx - w / 2, sy + 6 * scale), (sx - w / 2 + w * x.hp / x.max_hp, sy + 10 * scale),
                                   col(0.9, 0.25, 0.2))
                dl.add_text((sx - w / 2, sy + 12 * scale), col(1, 1, 1, 0.85), x.name)
            if F["actor"] is x and F["phase"] in ("choose", "target"):
                dl.add_triangle_filled((sx - 7 * scale, sy - 110 * scale), (sx + 7 * scale, sy - 110 * scale),
                                       (sx, sy - 100 * scale), col(1, 0.9, 0.3))
            if "ward" in x.status and x.alive:
                self._draw_ward(dl, x, sx, sy, scale)
        self._draw_flares(dl, f, scale)
        fg = imgui.get_foreground_draw_list()
        for px, py, text, c, t0 in F["floats"]:
            k = F["t"] - t0
            fg.add_text((px * f.width - 8, py * f.height - 70 * scale - k * 40 * scale), col(*c, 1 - k / 1.2), text)

    def _ward_art(self):
        """The ward's bubble (plain, and lit on the side blows come from) as textures: made once, in GL."""
        if getattr(self, "_ward", None) is None:
            from procibattle import shields
            self._ward = {"plain": procgen.image_texture(shields.bubble_sprite(128)),
                          "lit": procgen.image_texture(shields.bubble_sprite(128, hit=(-0.6, 0.0)))}
        return self._ward

    def _draw_ward(self, dl, x, sx, sy, scale):
        """A hex bubble round a warded fighter, faint while it waits and bright where a blow just landed."""
        F = self.fight
        art = self._ward_art()
        r = (56 if x.side == "party" else 48) * scale
        cy = sy - 36 * scale
        pulse = 0.75 + 0.1 * math.sin(F["t"] * 3.0)
        dl.add_image(art["plain"].id, (sx - r, cy - r), (sx + r, cy + r), (0, 1), (1, 0), col(1, 1, 1, pulse))
        hit = F["ward_hits"].get(x.id)
        if hit is not None and F["t"] - hit < 0.8:
            dl.add_image(art["lit"].id, (sx - r, cy - r), (sx + r, cy + r), (0, 1), (1, 0),
                         col(1, 1, 1, 1 - (F["t"] - hit) / 0.8))

    def _draw_flares(self, dl, f, scale):
        """Blue flame where blows strike a ward, and the burst when one shatters."""
        F = self.fight
        b = F["b"]
        keep = []
        for fid, t0, name in F["flares"]:
            sheet = procgen.effect(name)
            k = int((F["t"] - t0) * sheet.fps)
            if k >= sheet.count:
                continue
            keep.append((fid, t0, name))
            px, py = self._spot(b.get(fid))
            sx, sy = px * f.width, py * f.height - 36 * scale
            if name == "shield_flare":     # on the side facing the other team
                sx += (-44 if b.get(fid).side == "party" else 44) * scale
            r = (40 if name == "shield_flare" else 90) * scale
            u0, v0, u1, v1 = sheet.rects[k]
            dl.add_image(sheet.texture.id, (sx - r, sy - r), (sx + r, sy + r), (u0, v1), (u1, v0))
        F["flares"] = keep

    def battle_menu(self, f):
        F = self.fight
        b = F["b"]
        s = self.pad.scale
        imgui.set_next_window_pos((8 * s, f.height - 8 * s), imgui.Cond_.always, (0, 1))
        imgui.set_next_window_size((min(330 * s, f.width * 0.45), 0), imgui.Cond_.always)
        imgui.begin("##log", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_saved_settings)
        for line in F["log"][-5:]:
            imgui.text_wrapped(line)
        imgui.end()
        imgui.set_next_window_pos((f.width - 8 * s, f.height - 8 * s), imgui.Cond_.always, (1, 1))
        imgui.set_next_window_size((min(360 * s, f.width * 0.5), 0), imgui.Cond_.always)
        imgui.begin("##party", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_saved_settings)
        for h in b.party:
            mark = ">" if F["actor"] is h and F["phase"] in ("choose", "target") else " "
            imgui.text(f"{mark}{h.name[:10]:<10}")
            imgui.same_line()
            imgui.progress_bar(max(0.0, h.hp / h.max_hp), (100 * s, 0), f"{h.hp}/{h.max_hp}")
            imgui.same_line()
            imgui.text_disabled(f"MP {h.mp}")
        imgui.separator()
        if F["phase"] == "choose":
            h = F["actor"]
            imgui.text(f"{h.name}'s move:")
            for k, (action, label, ok) in enumerate(b.options(h)):
                if not ok:
                    imgui.begin_disabled()
                if imgui.button(f"{label}##a{k}"):
                    self.pick(action)
                if not ok:
                    imgui.end_disabled()
                if k % 3 != 2:
                    imgui.same_line()
            imgui.new_line()
        elif F["phase"] == "target":
            imgui.text_wrapped(f"{F['action'].replace('item:', '').replace('_', ' ')}: tap who, or")
            for k, x in enumerate(b.targets(F["actor"], F["action"])):
                if imgui.small_button(f"{x.name}##t{k}"):
                    self.act(F["action"], x)
                imgui.same_line()
            if imgui.small_button("back"):
                F["phase"] = "choose"
            imgui.new_line()
        elif F["phase"] == "end" and not F["events"]:
            sp = F["spoils"]
            if b.result == "won":
                imgui.text(f"Victory! {sp['xp']} xp, {sp['gold']} gold")
                for it in sp["items"]:
                    imgui.bullet_text(it["name"])
                for name, lv, new in sp["level_ups"]:
                    imgui.text_colored((1, 0.9, 0.4, 1), f"{name} reaches level {lv}!"
                                       + (f" Learns {', '.join(new)}." if new else ""))
            elif b.result == "fled":
                imgui.text("You got away.")
            else:
                imgui.text("The party falls...")
            if imgui.button("Continue"):
                self.end_battle()
        imgui.end()
