"""Tests the game maker (andopy_gui.maker) offscreen on Mesa: the project format, the presets, building
levels, playing each preset (first person, third person, commander) with scripted checks of what happens,
the editor (its chooser, selecting and moving things, rebuilding, play and stop) and export.

Run: python tests/maker/test_maker.py  (exits nonzero on failure; needs numpy, g++, libegl-dev, Mesa)
Saves the frames it checks in $ANDOPY_TEST_SHOTS if set.
"""
import json
import math
import os
import shutil
import sys
import tempfile
import time
import traceback
import types

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "games"))
sys.path.insert(1, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import harness  # noqa: E402  (sets up GL, ImGui and the fake GUI first)
import parts  # noqa: E402

from andopy_gui import procgen  # noqa: E402
from andopy_gui.maker import export, presets, runtime, space_carrier, world  # noqa: E402
from andopy_gui.maker import project as proj  # noqa: E402
from procibattle import pngio  # noqa: E402

SHOTS = os.environ.get("ANDOPY_TEST_SHOTS") or harness.OUT
os.makedirs(SHOTS, exist_ok=True)
WORK = tempfile.mkdtemp(prefix="andopy-maker-")
failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


def shot(name):
    return os.path.join(SHOTS, name)


def busy(path):
    return float(np.asarray(pngio.read_png(path), dtype=float)[..., :3].std())


# each harness run has a GL context of its own: procgen's textures, kept for the process, start afresh
FRESH = "from andopy_gui import procgen as _procgen\n_procgen._textures.clear()\n"


def program(name, text):
    """A program file for harness.run."""
    path = os.path.join(WORK, name)
    with open(path, "w") as f:
        f.write(FRESH + text)
    return path


def busy_view(path, left):
    """busy() of the part of a frame right of x = left (the editor's 3D view)."""
    return float(np.asarray(pngio.read_png(path), dtype=float)[:, left:, :3].std())


# --------------------------------------------------------------------------- the format

def test_guides():
    """The guides in the app are as its own unit test wants them (SkillsTest.kt), which only runs with the Android
    build: named after the file, with a summary of 40 to 400 characters."""
    folder = os.path.join(os.path.dirname(harness.EXAMPLES), "skills")
    names = sorted(n[:-3] for n in os.listdir(folder) if n.endswith(".md"))
    check("guides: they're there", len(names) >= 4, names)
    for name in names:
        with open(os.path.join(folder, name + ".md"), encoding="utf-8") as f:
            lines = f.read().split("\n")
        summary = lines[2].removeprefix("summary: ")
        check(f"guides: {name}", lines[0] == lines[3] == "---" and lines[1] == "name: " + name
              and lines[2] != summary and 40 <= len(summary) <= 400, (lines[:2], len(summary)))


def test_project():
    for name in presets.NAMES:
        p = presets.make(name)
        check(f"preset {name} is valid", not proj.validate(p.data), proj.validate(p.data))
        check(f"preset {name} has its scripts", set(os.path.basename(s) for s in p.data["scripts"])
              == set(presets.scripts(name)))
    folder = os.path.join(WORK, "format")
    p = proj.new(folder, preset="crypt")
    check("new writes game.json and scripts", os.path.exists(p.path("game.json"))
          and os.path.exists(p.path("scripts", "crypt.py")))
    lv = p.levels[0]
    e = p.add_entity(lv, "chest", (1, 0, 2), name="Box", gold=40)
    check("add_entity gives a unique id", e["id"] and len({x["id"] for x in lv["entities"]}) == len(lv["entities"]))
    p.save()
    q = proj.load(folder)
    check("save and load round trip", q.data == p.data)
    bad = json.loads(json.dumps(p.data))
    bad["mode"] = "sideways"
    bad["levels"][0]["entities"].append(dict(e))
    probs = proj.validate(bad)
    check("validate finds a bad mode", any("mode" in s for s in probs), probs)
    check("validate finds a repeated id", any("two entities" in s for s in probs), probs)
    old = {"format": proj.FORMAT, "title": "Old", "mode": "third_person",
           "levels": [{"name": "A", "generator": {"asset": "dungeon/dungeon"}, "entities": [{"kind": "enemy",
                                                                                          "id": "x"}]}]}
    proj.fill_defaults(old)
    check("fill_defaults completes an old game.json", not proj.validate(old) and
          old["levels"][0]["entities"][0]["props"]["health"] == 30, proj.validate(old))


IDLE = """
from andopy_gui import gl
view = gl.window("idle")
gl.run(view, lambda f: True)
"""


def test_world():
    """Level checks, run inside a window: GL textures and meshes need a context (and procgen keeps them)."""
    harness.run(program("idle.py", IDLE), frames=2, size=(320, 200), script={1: [lambda view, g: _world()]})


def _world():
    spec = presets.make("crypt").levels[0]
    gen = world.build(spec)
    try:
        while True:
            next(gen)
    except StopIteration as s:
        lv = s.value
    check("level: built", lv is not None and len(lv.markers) > 5)
    start = lv.start[0]
    check("level: the start is on the floor", lv.can_stand(start))
    check("level: walking moves along the floor", float(np.linalg.norm(
        lv.walk(start, np.array([0.3, 0, 0], dtype=np.float32)) - start)) > 0 or
        float(np.linalg.norm(lv.walk(start, np.array([0, 0, 0.3], dtype=np.float32)) - start)) > 0)
    check("level: anchors", np.allclose(lv.anchor("start"), start) and lv.anchor("far") is not None)
    g = lv.grid
    low = [g.centre(n) for n in range(len(g.node_y)) if not g.walk[n]]      # (beside walls, and on what stands about)
    check("level: shots go over what can't be walked on", low and all(
        lv.open_to((x, y + 1.2, z)) for x, y, z in low), len(low))
    far = [next((k for k in range(1, 400) if not lv.open_to(start + np.array([dx * k * 0.2, 1.2, dz * k * 0.2]))), None)
           for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    check("level: but not through walls", all(far) and min(far) * 0.2 < 15.0, far)
    check("level: nor through the floor", not lv.open_to(start - (0, 0.5, 0)))
    doors = [it for it in lv.movers.items if it["kind"] == "door"]
    check("level: doors and lids move", doors and any(it["kind"] == "lid" for it in lv.movers.items))
    if doors:
        d = doors[0]
        d["locked"] = "key_x"
        check("level: a locked door bars the way", lv.barred(float(d["pos"][0]), float(d["pos"][1]),
                                                             float(d["pos"][2])))
        lv.refresh(spec)
        check("level: refresh unlocks and shuts", not d["locked"] and d["open"] == 0.0)
    reach = lv.camera_reach(start + np.array([0, 1.5, 0], dtype=np.float32), np.array([0, 0.3, 0.95], dtype=np.float32),
                            40.0)
    check("level: the camera stops at walls", reach < 40.0, reach)
    check("level: same spec, same key", world.level_key(spec) == lv.key)
    _voxel_world()


def _voxel_world():
    spec = presets.make("frontier").levels[0]
    gen = world.build(spec)
    try:
        while True:
            next(gen)
    except StopIteration as s:
        lv = s.value
    check("voxel level: built, with foes and chests", lv is not None and
          sum(m["kind"] == "enemy" for m in lv.markers) >= 3 and any(m["kind"] == "loot" for m in lv.markers))
    start = lv.start[0]
    check("voxel level: the start is on a block", lv.can_stand(start) and float(start[1]) == int(start[1]), start)
    moved = [lv.walk(start, np.array(d, dtype=np.float32)) for d in ((0.6, 0, 0), (-0.6, 0, 0), (0, 0, 0.6))]
    check("voxel level: walking moves over the blocks", any(float(np.linalg.norm(m - start)) > 0.3 for m in moved))
    path = lv.path(start, lv.anchor("far"))
    check("voxel level: a path to the far point", path is not None and len(path) > 3)
    down = lv.camera_reach(start + np.array([0, 1.0, 0], dtype=np.float32), np.array([0, -1, 0], dtype=np.float32),
                           20.0)
    check("voxel level: the camera stops at the ground", down < 2.0, down)


# --------------------------------------------------------------------------- playing the presets

PLAY = '''
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, runtime
p = project.new(os.path.join(%(work)r, %(name)r), preset=%(name)r)
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = runtime.Game(p, view, ui, editor=True)
gl.run(view, game.frame)
'''


def play(name, frames, script, save):
    return harness.run(program(f"play_{name}.py", PLAY % {"work": WORK, "name": name}), frames=frames,
                       size=(800, 500), save=save, script=script)


def test_crypt():
    seen = {}

    def first(view, g):
        game = g["game"]
        seen["state"] = game.state
        foes = [e for e in game.entities if e.kind == "enemy"]
        seen["foes"] = len(foes)
        placed = next((e for e in game.entities if e.name == "Old hand crossbow"), None)
        pw = placed.props.get("gear") if placed is not None else None
        seen["placed"] = pw and (pw["era"], pw["rarity"], pw["role"]) == ("fantasy", "uncommon", "pistol")
        for e in game.entities:
            if e.kind == "enemy":
                e.aggro = 0.0
        foe = min(foes, key=lambda e: e.health)
        game.player.pos = foe.pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.player.yaw = -90.0
        seen["gold0"] = game.player.gold
        game.project.data["loot"]["drop_chance"] = 1.0
        foe.hurt(9999, game.player)
        seen["dead"] = not foe.alive
        drops = [e for e in game.entities
                 if e.kind == "pickup" and e.props.get("gear") and not e.props.get("weapon")]
        seen["drop"] = drops[0] if drops else None
        chest = next(e for e in game.entities if e.kind == "chest" and not e.props.get("key"))
        game.player.pos = chest.pos + np.array([1.0, 0, 0], dtype=np.float32)
        game.use()
        seen["opened"] = chest.opened
        seen["gold1"] = game.player.gold

    def grab(view, g):
        game = g["game"]
        if seen.get("drop") is not None:
            game.player.pos = seen["drop"].pos.copy()

    def fire(view, g):
        game = g["game"]
        p = game.player
        w = p.weapon
        seen["held"] = (w or {}).get("era"), not seen["drop"].alive if seen.get("drop") else None
        hands = game.mode.hands
        seen["hands"] = hands is not None and (hands.model.meta.get("weapon") or {}).get("name") == (w or {}).get(
            "name")
        game.player.reload_t = 0.0
        ammo, n = p.ammo, len(game.bolts)
        game.attack()
        seen["fired"] = w is not None and (w["role"] == "melee" or (
            len(game.bolts) > n and game.bolts[-1].get("weapon") is w and (p.ammo < ammo or w["effect"] == "endless")))
        seen["cool"] = game.attack_cooldown(0.5) == 1.0 / w["stats"]["rate"] if w else False

    def leave(view, g):
        game = g["game"]
        ex = next(e for e in game.entities if e.kind == "exit")
        game.player.pos = ex.pos.copy()

    def after(view, g):
        game = g["game"]
        seen["cleared"] = game.state
        if game.state == "cleared":
            game.start_level(game._next)

    def last(view, g):
        seen["next"] = (g["game"].state, g["game"].index, g["game"].scripts.errors)

    r = play("crypt", 150, {30: [first], 33: [grab], 37: [fire], 40: [("keydown", "w")], 70: [("keyup", "w")],
                            72: [leave], 76: [after], 150: [last]}, {60: shot("maker_crypt.png")})
    check("crypt: playing", seen.get("state") == "play", seen)
    check("crypt: foes placed", seen.get("foes", 0) >= 5, seen)
    check("crypt: a foe dies and pays", seen.get("dead") and seen.get("gold1", 0) > seen.get("gold0", 0), seen)
    check("crypt: a chest opens", seen.get("opened"), seen)
    check("crypt: a crossbow lies by the start", seen.get("placed"), seen)
    check("crypt: a foe drops a weapon of the level's era", seen.get("drop") is not None
          and seen["drop"].props["gear"]["era"] == "fantasy", seen)
    check("crypt: walking over it takes it up", seen.get("held", (None, None)) == ("fantasy", True), seen)
    check("crypt: the first-person arms hold it", seen.get("hands"), seen)
    check("crypt: it fires with its own numbers", seen.get("fired") and seen.get("cool"), seen)
    check("crypt: the exit clears the level", seen.get("cleared") == "cleared", seen)
    check("crypt: the next level plays", seen.get("next", ("",))[:2] == ("play", 1), seen)
    check("crypt: no script errors", not seen.get("next", ("", 0, ["?"]))[2], seen)
    check("crypt: draws", busy(shot("maker_crypt.png")) > 8, r.frames)


def test_way_back():
    """A made game that was opened from the hub has a portal back by where you begin, in first person and third; and one
    played in the editor hasn't."""
    for name, editor in (("crypt", False), ("village", False), ("crypt", True)):
        seen = {}

        def begin(view, g):
            game = g["game"]
            if game.state == "title":
                game.start_level(0)

        def turn(view, g):
            game = g["game"]
            way = game.way
            seen["state"], seen["stands"] = game.state, way.matrix is not None
            if way.matrix is None:
                return
            for e in game.entities:
                if e.kind == "enemy":
                    e.alive = False
            m, p = way.matrix, game.player
            seen["near"] = math.hypot(m[0, 3] - p.pos[0], m[2, 3] - p.pos[2])
            seen["floor"] = abs(m[1, 3] - p.pos[1]) < 0.6

        def walk(view, g):
            game = g["game"]
            m = game.way.matrix
            if m is None or game.way.gone:
                seen["gone"] = game.way.gone
                return
            to = m[:3, 3] - m[:3, 2] * 0.5 - game.player.pos
            yaw = math.degrees(math.atan2(to[0], to[2]))
            if game.project.mode == "first_person":
                game.player.yaw, game.player.pitch = yaw, 0.0
            to = np.array((to[0], 0.0, to[2])) / max(1e-6, math.hypot(to[0], to[2]))
            game.player.yaw = yaw
            game.player.pos = game.player.pos + np.asarray(to * 0.08, np.float32)

        text = (PLAY if editor else PLAY.replace(", editor=True", "")) % {"work": WORK, "name": name}
        os.environ["ANDOPY_HUB"] = "1"
        try:
            harness.run(program(f"way_{name}.py", text), frames=150, size=(800, 500),
                        save={} if editor else {48: shot(f"maker_way_{name}.png")},
                        script={20: [begin], 45: [turn], **{k: [walk] for k in range(46, 149)}})
        finally:
            del os.environ["ANDOPY_HUB"]
        if editor:
            check("way back: none in the editor", seen.get("stands") is False, seen)
            continue
        check(f"way back: {name} has a portal near its start", seen.get("stands") and 1.0 < seen["near"] < 9.0 and
              seen["floor"], seen)
        check(f"way back: {name}: through it", seen.get("gone"), seen)


def test_ward():
    """The crypt preset's ward: G raises it, a foe's blow bursts on it and the player takes nothing."""
    seen = {}

    def struck(view, g):
        game = g["game"]
        p = game.player
        seen["has"] = p.ward is not None and game.project.player["ward"]["capacity"] == 45
        seen["up"] = p.ward is not None and p.ward.up
        foe = next(e for e in game.entities if e.kind == "enemy")
        foe.pos = p.pos + np.array([0, 0, -1.5], dtype=np.float32)
        hp = p.health
        p.hurt(10, foe)
        seen["soaked"] = p.health == hp and p.ward.value == 35

    def after(view, g):
        game = g["game"]
        seen["flare"] = bool(game.fx.live)
        seen["hud"] = game.mode.ward_btn is not None

    play("crypt", 46, {30: [("keydown", "g")], 32: [("keyup", "g")], 36: [struck], 40: [after]},
         {44: shot("maker_ward.png")})
    check("ward: the crypt preset gives a ward", seen.get("has"), seen)
    check("ward: G raises it", seen.get("up"), seen)
    check("ward: it takes the blow", seen.get("soaked"), seen)
    check("ward: the blow bursts on it", seen.get("flare") and seen.get("hud"), seen)
    check("ward: draws", busy(shot("maker_ward.png")) > 8)


TEXEL = '''
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, runtime
p = project.new(os.path.join(%(work)r, "texel_" + %(name)r), preset=%(name)r)
p.data["look"].update(style="texel", pixels=%(pixels)d, blocky=%(blocky)d)
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = runtime.Game(p, view, ui, editor=True)
gl.run(view, game.frame)
'''


def test_texel_look():
    """The game's look set to texel splatting (maker.texel): levels drawn as texel splats, actors over them."""
    data = proj.default_data("first_person")
    check("look: on by default as standard", data["look"]["style"] == "standard" and not proj.validate(data))
    old = proj.default_data("first_person")
    del old["look"]
    check("look: filled in for older games", proj.fill_defaults(old)["look"]["pixels"] == 128)
    data["look"].update(pixels=384)
    check("look: 256 and 384 texels for PCs", not proj.validate(data), proj.validate(data))
    data["look"].update(style="pretty", pixels=100)
    check("look: bad settings are reported", sum("look." in m for m in proj.validate(data)) == 2,
          proj.validate(data))
    for name, mode, blocky, pixels in (("crypt", "first_person", 0, 384), ("village", "third_person", 3, 96)):
        seen = {}

        def playing(view, g):
            game = g["game"]
            tv = game.texel_view()
            seen["view"] = tv is not None and game.project.mode == mode
            if tv is not None:
                st = tv.splatter.stats
                seen["splats"] = st["grid"] > 5000 and st["captures"] > 0 and tv.splatter.size == pixels
                seen["grid"] = st["grid"]
                seen["lights"] = len(tv.scene.lights.points) > 0 if game.level.lights else True
                foe = next((e for e in game.entities if e.kind == "enemy" and e.alive), None)
                if foe is not None:                       # a foe in front of the camera
                    yaw = math.radians(game.player.yaw)
                    foe.pos = game.player.pos + np.array([math.sin(yaw), 0, math.cos(yaw)], np.float32) * 3.0
                    foe.aggro = 0.0

        def later(view, g):
            game = g["game"]
            seen["state"] = game.state
            old = game._texel[2]
            props = [e for e in game.entities if e.kind in ("prop", "exit") and e.model and e.visible]
            people = [e for e in game.entities if e.kind in ("npc", "enemy")]
            seen["props"] = all(old.splatted(e) for e in props) and not any(old.splatted(e) for e in people)
            if props:                                   # a prop that keeps moving is drawn as an actor instead
                e, items = props[0], len(old.scene.items)
                for i in range(old.CHANGES + 1):
                    e.pos = e.pos + np.array([0.01, 0, 0], np.float32)
                    old.sync_props(game)
                    seen.setdefault("moved", len(old.scene.items) == items)     # taken out and put back
                seen["mover"] = not old.splatted(e) and len(old.scene.items) < items
            seen["same"] = game.texel_view() is old              # kept between frames
            game.project.data["look"]["outlines"] = False        # a changed look makes a new view
            seen["remade"] = game.texel_view() is not old

        def hit(view, g):                               # hit flashes tint splatted props' splats red
            game = g["game"]
            for e in game.entities:
                if game.texel_view().splatted(e):
                    e.flash = 5.0

        text = TEXEL % {"work": WORK, "name": name, "blocky": blocky, "pixels": pixels}
        harness.run(program(f"play_texel_{name}.py", text),
                    frames=60, size=(800, 500), script={30: [playing], 45: [later], 53: [hit]},
                    save={44: shot(f"maker_texel_{name}.png"), 52: shot(f"maker_texel_{name}_calm.png"),
                          55: shot(f"maker_texel_{name}_hit.png")})
        check(f"texel {name}: drawn as texel splats in {mode}", seen.get("view") and seen.get("splats"), seen)
        check(f"texel {name}: the level's lights go into the probes", seen.get("lights"), seen)
        check(f"texel {name}: still playing", seen.get("state") == "play" and seen.get("same"), seen)
        check(f"texel {name}: a changed look makes a new view", seen.get("remade"), seen)
        check(f"texel {name}: still props and exits are splatted, people aren't", seen.get("props"), seen)
        if name == "village":
            check("texel village: a moved prop is splatted again where it went", seen.get("moved"), seen)
            check("texel village: one that keeps moving becomes an actor", seen.get("mover"), seen)
        check(f"texel {name}: draws", busy(shot(f"maker_texel_{name}.png")) > 8)
        calm, hurt = (np.asarray(pngio.read_png(shot(f"maker_texel_{name}_{k}.png")), dtype=float)[..., :3]
                      for k in ("calm", "hit"))
        redder = ((hurt[..., 0] - hurt[..., 1]) - (calm[..., 0] - calm[..., 1]) > 30).sum()
        check(f"texel {name}: a hit flash reddens a splatted prop", redder > 200, redder)


def test_village():
    seen = {}

    def talk(view, g):
        game = g["game"]
        by = {e.name: e for e in game.entities}
        cap = by["Captain Hale"]
        game.player.pos = cap.pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.use()
        seen["quest"] = game.flags.get("quest") and game.talking is not None
        game.talking = None
        game.player.pos = by["Crypt steps"].pos.copy()

    def gate(view, g):
        game = g["game"]
        seen["gated"] = game.state
        for e in game.entities:
            if e.props.get("pack") == "wolves":
                e.hurt(9999, game.player)
        by = {e.name: e for e in game.entities}
        game.player.pos = by["Captain Hale"].pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.use()
        game.talking = None
        seen["paid"] = (game.flags.get("paid"), game.player.gold)
        w = game.player.weapon or (game.player.bag or [{}])[-1]
        seen["blade"] = (w.get("role"), w.get("rarity"), w.get("era"))
        m = by["Merchant"]
        game.player.pos = m.pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.use()
        ch = (game.talking or {}).get("character") or {}
        seen["shop"] = bool(ch.get("shop"))
        game.talking = None
        game.player.pos = by["Smith"].pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.use()
        ch = (game.talking or {}).get("character") or {}
        arms = [it for it in ch.get("shop") or [] if it.get("category") == "weapon" and it.get("seed") is not None]
        seen["smith"] = len(arms), all(it.get("era") == "fantasy" for it in arms)
        game.talking = None
        game.player.pos = by["Crypt steps"].pos.copy()

    def down(view, g):
        seen["down"] = g["game"].state
        seen["errors"] = g["game"].scripts.errors

    from andopy_gui.maker import entities
    kid = {"asset": "characters/children", "variant": "village", "seed": 3}
    check("village: whoever fights is grown up", entities.grown(kid).get("params") == {"age": "adult"})
    guard = {"asset": "characters/fantasy", "variant": "guard", "seed": 3}
    check("village: and grown-ups stay as they are", entities.grown(guard) is guard)
    play("village", 90, {20: [talk], 24: [gate], 28: [down]}, {80: shot("maker_village.png")})
    check("village: the captain gives the quest", seen.get("quest"), seen)
    check("village: the steps are barred until paid", seen.get("gated") == "play", seen)
    check("village: the captain pays for the wolves", seen.get("paid", (0, 0))[0] and seen["paid"][1] >= 50, seen)
    check("village: the merchant has a shop", seen.get("shop"), seen)
    check("village: the captain's reward is a rare blade", seen.get("blade") == ("melee", "rare", "fantasy"), seen)
    check("village: the smith sells weapons of the village's era", seen.get("smith", (0, False))[0] >= 2
          and seen["smith"][1], seen)
    check("village: then the steps go down", seen.get("down") == "cleared", seen)
    check("village: no script errors", not seen.get("errors"), seen)
    check("village: draws", busy(shot("maker_village.png")) > 8)


def test_contact():
    seen = {}

    def talk(view, g):
        game = g["game"]
        by = {e.name: e for e in game.entities}
        elder = by["The elder"]
        seen["people"] = sum(1 for e in game.entities if e.kind == "npc"
                             and (e.model or {}).get("asset") == "alien/species")
        seen["beasts"] = sum(1 for e in game.entities if e.kind == "enemy"
                             and (e.model or {}).get("asset") == "alien/species")
        seen["kinds"] = len({runtime_key(e.model) for e in game.entities if e.model})
        trader = by["Trader"]
        game.player.pos = trader.pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.use()
        ch = (game.talking or {}).get("character") or {}
        race = game.project.data["contact"]["race"]
        seen["trader"] = (ch.get("race") == race, ch.get("tree", {}).get("start", {}).get("text"),
                          [(i["name"], i.get("era")) for i in ch.get("shop", [])])
        w = game.player.weapon or {}
        seen["sidearm"] = (w.get("era"), w.get("role"))
        game.talking = None
        game.player.pos = elder.pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.use()
        seen["asked"] = game.flags.get("asked") and game.talking is not None
        game.talking = None
        game.player.pos = by["Your shuttle"].pos.copy()

    def gate(view, g):
        game = g["game"]
        seen["grounded"] = game.state
        for e in game.entities:
            if e.props.get("pack") == "beasts":
                e.hurt(9999, game.player)
        by = {e.name: e for e in game.entities}
        game.player.pos = by["The elder"].pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.use()
        game.talking = None
        seen["stone"] = (game.flags.get("stone"), game.player.gold)
        game.player.pos = by["Your shuttle"].pos.copy()

    def up(view, g):
        seen["up"] = g["game"].state
        seen["errors"] = g["game"].scripts.errors

    play("contact", 90, {20: [talk], 24: [gate], 28: [up]}, {16: shot("maker_contact.png")})
    check("contact: the village's folk are their species", seen.get("people", 0) >= 3, seen)
    check("contact: beasts of their world", seen.get("beasts", 0) >= 3, seen)
    check("contact: species with different params are different models", seen.get("kinds", 0) >= 4, seen)
    check("contact: the elder gives the quest", seen.get("asked"), seen)
    from procibattle import rpg
    race = presets.CONTACT["race"]
    ok, hello, wares = seen.get("trader", (False, "", []))
    check("contact: the trader is one of the race, in their words", ok and hello and any(
        hello.startswith(t.split("{")[0]) for t in rpg.ALIEN_FOLK[race]["greet"]), seen)
    check("contact: the trader sells weapons of their era", sum(1 for _, e in wares if e == "tribal") >= 3, seen)
    check("contact: you land with your own sidearm", seen.get("sidearm") == ("scifi", "pistol"), seen)
    check("contact: the shuttle waits for the stone", seen.get("grounded") == "play", seen)
    check("contact: the elder gives the stone", seen.get("stone", (0, 0))[0] and seen["stone"][1] >= 40, seen)
    check("contact: then the shuttle takes off", seen.get("up") == "cleared", seen)
    check("contact: no script errors", not seen.get("errors"), seen)
    check("contact: draws", busy(shot("maker_contact.png")) > 8)


FROZEN = '''
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, runtime
p = project.new(os.path.join(%(work)r, "frozen"), title="Frozen landing")
lv = project.new_level("Ice moon", "landing/site", "ice", 3, {"size": 64})
lv["environment"]["weather"] = "blizzard"
lv["encounters"]["on"] = False
p.data["levels"] = [lv]
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = runtime.Game(p, view, ui, editor=True)
gl.run(view, game.frame)
'''


def test_frozen():
    """A planet landing on an ice world in a blizzard: snow lies, it slows and slips, the cold bites."""
    seen = {}

    def first(view, g):
        game = g["game"]
        c = game.climate
        seen["state"] = game.state
        seen["climate"] = c is not None and c.surface is not None
        if not seen["climate"]:
            return
        p = game.player
        seen["temp"], seen["hazards"] = c.temp, c.hazards
        d = c.surface.depth()
        seen["snow"] = float(np.nanmax(d)), int((d > 0.05).sum())
        # find open snowy ground and a node to compare: drag from the snow, grip from glaze or ice
        spot = c.at(p.pos)
        seen["footing"] = c.footing(p.pos)
        seen["spot"] = spot
        c.surface.glaze[...] = 0.005           # glaze everything: slippery
        c.surface.swe[...] = 0.0
        c.surface.version += 1
        c._cache.clear()
        p.warmth = 100.0
        seen["w0"] = p.warmth
        seen["feels"] = c.feels(p.pos)

    def slip(view, g):
        game = g["game"]
        p = game.player
        seen["vel_held"] = float(np.linalg.norm(p.vel))

    def released(view, g):
        game = g["game"]
        p = game.player
        seen["vel_after"] = float(np.linalg.norm(p.vel))     # still sliding after letting go
        seen["w1"] = p.warmth
        p.warmth = 0.0
        p.chill_t = 0.9
        seen["h0"] = p.health

    def last(view, g):
        game = g["game"]
        seen["h1"] = game.player.health
        seen["errors"] = game.scripts.errors

    r = harness.run(program("play_frozen.py", FROZEN % {"work": WORK}), frames=110, size=(800, 500),
                    save={28: shot("maker_frozen_snow.png"), 60: shot("maker_frozen.png")},
                    script={30: [first], 32: [("keydown", "w")], 50: [slip], 52: [("keyup", "w")],
                            54: [released], 110: [last]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("frozen: playing with a climate", seen.get("state") == "play" and seen.get("climate"), seen)
    check("frozen: an ice world is cold, with hazards", seen.get("temp", 0) < -10 and seen.get("hazards"), seen)
    check("frozen: snow already lies", seen.get("snow", (0, 0))[0] > 0.1 and seen["snow"][1] > 200, seen)
    check("frozen: deep snow slows", seen.get("footing", (1, 1))[0] < 0.95, seen)
    check("frozen: a blizzard feels colder", seen.get("feels", 0) < seen.get("temp", 0) + 15, seen)
    check("frozen: walking on glaze builds speed", seen.get("vel_held", 0) > 1.0, seen)
    check("frozen: and slides on after letting go", seen.get("vel_after", 0) > 0.3, seen)
    check("frozen: the cold drains warmth", seen.get("w1", 100) < seen.get("w0", 0), seen)
    check("frozen: at no warmth it hurts", seen.get("h1", 1e9) < seen.get("h0", 0), seen)
    check("frozen: no script errors", not seen.get("errors"), seen)
    check("frozen: draws", busy(shot("maker_frozen.png")) > 8, r.frames)


COAST = '''
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, runtime
p = project.new(os.path.join(%(work)r, "coast"), title="Frozen coast")
lv = project.new_level("The coast", "region/medieval", "coast", 3, {"size": 96})
lv["environment"].update(temp=-14.0, weather="none", sky="day")
lv["encounters"]["on"] = False
p.data["levels"] = [lv]
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = runtime.Game(p, view, ui, editor=True)
gl.run(view, game.frame)
'''


def test_ice_walk():
    """Frozen water in a maker level: open water stops a walker, thick ice holds, thin ice gives way."""
    seen = {}

    def first(view, g):
        game = g["game"]
        c, lv, p = game.climate, game.level, game.player
        seen["liquid"] = lv.liquid is not None
        if not seen["liquid"]:
            return
        s = c.surface
        seen["frozen"] = float(s.ice[s.water > s.ground].max())
        # a water node well out from the shore, with no bridge or ford under it
        wet = (s.water > s.ground)
        js, is_ = np.nonzero(wet)
        best = None
        for j, i in zip(js, is_):
            if wet[max(0, j - 2):j + 3, max(0, i - 2):i + 3].all():
                x, z = s.origin[0] + i * s.cell, s.origin[1] + j * s.cell
                best = (x, z, float(s.water[j, i]), j, i)
                break
        seen["spot"] = best
        if best is None:
            return
        x, z, level, j, i = best
        box = (slice(max(0, j - 2), j + 3), slice(max(0, i - 2), i + 3))
        s.ice[box] = 0.0
        c._cache.clear()
        seen["open"] = lv.step_to(x, level + 0.03, z)
        s.ice[box] = 0.12
        c._cache.clear()
        seen["thick"] = lv.step_to(x, level + 0.03, z)
        p.pos = np.array([x, level + 0.03, z], dtype=np.float32)
        p.vel[:] = 0.0
        seen["start"] = p.pos.copy()

    def walked(view, g):
        game = g["game"]
        p, c = game.player, game.climate
        seen["walked"] = p.pos.copy()
        if not seen.get("spot"):
            return
        x, z, level, j, i = seen["spot"]
        s = c.surface
        s.ice[max(0, j - 2):j + 3, max(0, i - 2):i + 3] = 0.03        # thin
        c._cache.clear()
        p.pos = np.array([x, level + 0.03, z], dtype=np.float32)
        p.vel[:] = 0.0
        seen["thin"] = c.liquid(x, z)
        seen["w0"] = p.warmth

    def fell(view, g):
        game = g["game"]
        p, c = game.player, game.climate
        seen["fell"] = (float(p.pos[1]), game.level.swimming(p.pos), c.swimming)
        seen["hole"] = c.liquid(float(p.pos[0]), float(p.pos[2]))
        seen["w1"] = p.warmth
        seen["errors"] = game.scripts.errors

    harness.run(program("play_coast.py", COAST % {"work": WORK}), frames=150, size=(800, 500),
                save={148: shot("maker_ice_walk.png")},
                script={30: [first], 31: [("keydown", "w")], 50: [("keyup", "w")], 56: [walked], 140: [fell]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("ice walk: a coast at -14 C knows its water", seen.get("liquid"), seen)
    check("ice walk: the water froze over", seen.get("frozen", 0) > 0.02, seen)
    check("ice walk: water out from the shore", seen.get("spot") is not None, seen)
    lvl = (seen.get("spot") or (0, 0, 0))[2]
    check("ice walk: open water stops a walker", seen.get("open", 0) is None, seen)
    check("ice walk: thick ice holds one", seen.get("thick") is not None and abs(seen["thick"] - lvl - 0.03) < 1e-4,
          seen)
    st, wk = seen.get("start"), seen.get("walked")
    check("ice walk: walking across the ice", st is not None and wk is not None
          and float(np.hypot(*(wk - st)[[0, 2]])) > 1.5, seen)
    check("ice walk: thin ice", (seen.get("thin") or ("",))[0] == "thin", seen)
    fell_ = seen.get("fell", (0, False, False))
    check("ice walk: thin ice gives way: swimming", fell_[0] < lvl - 0.2 and fell_[1] and fell_[2], seen)
    check("ice walk: a hole in the ice", (seen.get("hole") or ("",))[0] == "water", seen)
    check("ice walk: icy water chills fast", seen.get("w1", 100) < seen.get("w0", 0) - 5, seen)
    check("ice walk: no script errors", not seen.get("errors"), seen)


def runtime_key(model):
    from andopy_gui.maker import runtime
    return runtime.Models.key(model)


def test_lowlight():
    seen = {}

    def stand(game, e, dx=0.9):
        game.player.pos = e.pos + np.array([dx, 0, 0], dtype=np.float32)

    def work(view, g):
        game = g["game"]
        by = {e.name: e for e in game.entities if e.kind != "prop"}
        out = game.level.outside
        a, b = out.fish(0.0), out.fish(2.0)
        seen["sea"] = (out.count, len(a), max(float(np.linalg.norm(p[1][:3, 3] - q[1][:3, 3])) for p, q in zip(a, b)))
        rooms = [r["rect"] for r in game.level.model.meta["rooms"]]
        seen["dry"] = not any(x0 < m[0, 3] < x1 and z0 < m[2, 3] < z1 for t in range(0, 90, 5)
                              for _, m, _ in out.fish(float(t)) for x0, z0, x1, z1 in rooms )
        seen["crew"] = sum(1 for e in game.entities if e.kind == "npc" and e.model["asset"] == "characters/undersea")
        stand(game, by["Submarine hatch"], 0.0)

    def breakers(view, g):
        game = g["game"]
        seen["flat"] = game.state
        for e in [e for e in game.entities if e.name == "Breaker"]:
            seen.setdefault("reached", []).append(game.level.path(game.level.start[0], e.pos + (0.9, 0, 0)) is not None)
            e.use(game.player)
            e.use(game.player)
        seen["set"] = game.flags.get("breakers")
        stand(game, next(e for e in game.entities if e.name == "Commander Marrow"))
        game.use()
        seen["asked"] = game.talking is not None and game.flags.get("sub")
        game.talking = None
        stand(game, next(e for e in game.entities if e.name == "Submarine hatch"), 0.0)

    def up(view, g):
        seen["up"] = g["game"].state
        seen["errors"] = g["game"].scripts.errors

    play("lowlight", 60, {20: [work], 24: [breakers], 28: [up]}, {16: shot("maker_lowlight.png")})
    check("lowlight: things grow outside, and the fish move", seen["sea"][0] > 60 and seen["sea"][1] > 12
          and seen["sea"][2] > 0.1, seen)
    check("lowlight: the fish keep out of the rooms", seen["dry"], seen)
    check("lowlight: the crew are there", seen["crew"] == 4, seen)
    check("lowlight: the submarine waits for the breakers", seen["flat"] == "play", seen)
    check("lowlight: each breaker can be reached, and counts once", seen["reached"] == [True] * 3 and seen["set"] == 3,
          seen)
    check("lowlight: the commander opens the hatch", seen["asked"] and seen["up"] == "cleared", seen)
    check("lowlight: no script errors", not seen["errors"], seen)
    check("lowlight: draws", busy(shot("maker_lowlight.png")) > 8)


def test_skirmish():
    seen = {}

    def order(view, g):
        game = g["game"]
        m = game.mode
        mine = [u for u in game.entities if u.kind == "unit" and u.team == "blue"]
        seen["army"] = len(mine)
        m.select_all()
        m.target = game.level.centre.copy()

    def tap(view, g):
        m = g["game"].mode
        m.tap(m.frame.width / 2, m.frame.height / 2)
        seen["orders"] = sum(1 for u in m.selected if u.order is not None)

    def wipe(view, g):
        game = g["game"]
        seen["moved"] = any(u.clip == "walk" for u in game.entities if u.kind == "unit" and u.team == "blue")
        for e in game.entities:
            if e.kind in ("unit", "base") and e.team != "blue":
                e.hurt(99999, None)

    def last(view, g):
        seen["state"] = g["game"].state
        seen["errors"] = g["game"].scripts.errors

    play("skirmish", 80, {20: [order], 22: [tap], 40: [wipe], 46: [last]}, {38: shot("maker_skirmish.png")})
    check("skirmish: the army is there", seen.get("army", 0) >= 5, seen)
    check("skirmish: tap the ground to move", seen.get("orders", 0) >= 5, seen)
    check("skirmish: units go", seen.get("moved"), seen)
    check("skirmish: wiping out the enemy wins", seen.get("state") == "won", seen)
    check("skirmish: no script errors", not seen.get("errors"), seen)
    check("skirmish: draws", busy(shot("maker_skirmish.png")) > 8)


def test_maker_mouse():
    """Maker games with keyboard and mouse: first person locks the mouse in play and looks with it, the left
    button attacks, Esc frees the mouse and the next Esc stops (from the editor); commander's right click
    orders the selection."""
    seen = {}

    def pick(view, g):
        g["game"].keys.set_mode("mouse", save_it=False)

    def playing(view, g):
        game = g["game"]
        for e in game.entities:
            if e.kind == "enemy":
                e.aggro = 0.0
        seen["state"] = game.state
        seen["locked"] = view.pointer_locked and not game.pad.regions_on
        seen["yaw"] = game.player.yaw
        game.player.reload_t = 0.0

    def looked(view, g):
        game = g["game"]
        seen["turned"] = game.player.yaw < seen["yaw"] - 3
        seen["cool"] = game.mode.cool

    def attacked(view, g):
        seen["attacked"] = g["game"].mode.cool > seen["cool"] or g["game"].mode.swing > 0

    def freed(view, g):
        seen["freed"] = not view.pointer_locked and g["game"].running

    r = play("crypt", 70, {2: [pick], 40: [playing], 41: [("mouse", "motion", {"dx": 50.0})], 43: [looked],
                       44: [("mouse", "press", {"b": 1})], 46: [attacked, ("mouse", "release", {"b": 1})],
                       50: [("key", "Escape")], 52: [freed], 54: [("key", "Escape")]},
             {48: shot("maker_mouse.png")})
    seen["stopped"] = not r.globals["game"].running and not r.globals["view"].pointer_locked
    check("maker mouse: first person locks the mouse in play", seen.get("state") == "play" and seen.get("locked"),
          seen)
    check("maker mouse: the mouse looks", seen.get("turned"), seen)
    check("maker mouse: the left button attacks", seen.get("attacked"), seen)
    check("maker mouse: Esc frees the mouse, then stops play", seen.get("freed") and seen.get("stopped"), seen)

    def command(view, g):
        game = g["game"]
        game.keys.set_mode("mouse", save_it=False)
        m = game.mode
        m.select_all()
        m.target = game.level.centre.copy()

    def right(view, g):
        m = g["game"].mode
        x, y = m.frame.width / 2, m.frame.height / 2
        harness.mouse(view, "motion", x, y)
        harness.mouse(view, "press", x, y, b=3)
        harness.mouse(view, "release", x, y, b=3)

    def ordered(view, g):
        m = g["game"].mode
        seen["orders"] = sum(1 for u in m.selected if u.order is not None)
        seen["free"] = not view.pointer_locked

    play("skirmish", 30, {20: [command], 22: [right], 25: [ordered]}, {})
    check("maker mouse: commander's right click orders, the mouse stays free", seen.get("orders", 0) >= 5
          and seen.get("free"), seen)


# --------------------------------------------------------------------------- the editor and export

EDIT = '''
from andopy_gui import gl, imgui
from andopy_gui.maker import editor
view = gl.window("Game maker")
ui = imgui.Renderer(view)
app = editor.Chooser(view, ui, %(games)r)
gl.run(view, app.frame)
'''


def test_editor():
    games = os.path.join(WORK, "games")
    seen = {}

    def start(view, g):
        g["app"].open("crypt", "crypt")

    def select(view, g):
        from andopy_gui import procgen, touch
        ed = g["app"].editor
        seen["built"] = ed.level is not None
        e = ed.spec["entities"][0]
        x, y = procgen.project(ed.cam, ed.frame_, ed.where(e) + np.array([0, 0.8, 0], dtype=np.float32))
        f = touch.Finger(7, x, y, 0.0)
        ed._down(f)
        f.down = False
        ed._up(f)
        seen["selected"] = ed.sel == 0 and ed.tab == "Things"
        before = list(e["pos"])
        f = touch.Finger(8, x, y, 0.0)
        ed._down(f)
        for k in range(1, 8):
            f._px, f._py = f.x, f.y
            f.x, f.y = x + 5 * k, y + 2 * k
            ed._move(f)
        f.down = False
        ed._up(f)
        seen["moved"] = e["pos"] != before
        seen["off"] = ed.project.data["editor"]["keep_height"] is False  # off by default
        ed.project.data["editor"].update(keep_height=True, max_jump=-1.0)  # any height at all is a jump
        held = list(e["pos"])
        x, y = procgen.project(ed.cam, ed.frame_, ed.where(e) + np.array([0, 0.8, 0], dtype=np.float32))
        f = touch.Finger(9, x, y, 0.0)
        ed._down(f)
        seen["grabbed"] = ed.drag == 9
        for k in range(1, 6):
            f._px, f._py = f.x, f.y
            f.x, f.y = f.x - 5, f.y - 2
            ed._move(f)
        f.down = False
        ed._up(f)
        seen["held"] = e["pos"] == held
        ed.project.data["editor"].update(keep_height=False, max_jump=1.5)
        n = len(ed.spec["entities"])
        ed.add_entity("pickup")
        seen["added"] = len(ed.spec["entities"]) == n + 1
        ed.spec["generator"]["seed"] = 21
        ed.edited()
        seen["stale"] = ed.level is None

    def rebuilt(view, g):
        ed = g["app"].editor
        seen["rebuilt"] = ed.level is not None
        ed.play(0)
        seen["playing"] = ed.game is not None and not ed.region.enabled

    def stop(view, g):
        ed = g["app"].editor
        seen["game"] = ed.game.state if ed.game else None
        seen["reused"] = ed.game is not None and ed.game.prepared.get(0) is ed.built.get(0)
        ed.game.running = False

    def back(view, g):
        ed = g["app"].editor
        seen["back"] = ed.game is None and ed.region.enabled
        seen["saved"] = proj.load(ed.project.folder).levels[0]["generator"]["seed"] == 21

    r = harness.run(program("edit.py", EDIT % {"games": games}), frames=320, size=(1000, 620),
                    save={3: shot("maker_chooser.png"), 60: shot("maker_editor.png"), 300: shot("maker_editor2.png")},
                    script={5: [start], 70: [select], 250: [rebuilt], 290: [stop], 296: [back]})
    check("editor: the chooser draws", busy(shot("maker_chooser.png")) > 5)
    check("editor: a preset opens and builds", seen.get("built"), seen)
    check("editor: tap selects", seen.get("selected"), seen)
    check("editor: drag moves", seen.get("moved"), seen)
    check("editor: keep height is an option, off by default", seen.get("off"), seen)
    check("editor: keep height holds a drag that would jump", seen.get("grabbed") and seen.get("held"), seen)
    check("editor: add", seen.get("added"), seen)
    check("editor: a new seed rebuilds", seen.get("stale") and seen.get("rebuilt"), seen)
    check("editor: play", seen.get("playing") and seen.get("game") == "play", seen)
    check("editor: play reuses the built level", seen.get("reused"), seen)
    check("editor: stop comes back", seen.get("back"), seen)
    check("editor: play saves", seen.get("saved"), seen)
    check("editor: draws the level", busy_view(shot("maker_editor.png"), 400) > 20, r.frames)
    check("editor: draws it after play", busy_view(shot("maker_editor2.png"), 400) > 20)


def test_editor_wrist():
    """The Game tab's menu for the wrist: made, saved beside the game, played, exported and done without."""
    from andopy_gui.maker import export, onarm
    games = os.path.join(WORK, "games_wrist")
    seen = {}

    def start(view, g):
        g["app"].open("crypt", "crypt")

    def make(view, g):
        from andopy_gui.maker import editor
        ed = g["app"].editor
        seen["none"] = ed.wristed is None and onarm.read(ed.project) is None
        ed.tab, ed._jump = "Game", True
        ed._wrist_editor(editor.FIRST_MENU)
        ed.wrist_dirty = True
        seen["sound"] = ed.wristed.wrong() if callable(getattr(ed.wristed, "wrong", None)) else []

    def play(view, g):
        ed = g["app"].editor
        ed.play(0)
        seen["saved"] = onarm.read(ed.project) == ed.wristed.text and not ed.wrist_dirty

    def look(view, g):
        game = g["app"].editor.game
        seen["menu"] = game.arm.wrist.menu is not None, list(game.scripts.errors)
        game.arm.wrist.toggle(True)

    def stop(view, g):
        ed = g["app"].editor
        seen["open"] = ed.game.arm.wrist.open
        ed.game.finish()

    def out(view, g):
        ed = g["app"].editor
        seen["gone"] = ed.game is None and getattr(view, "_wrist").menu is None
        to = os.path.join(WORK, "wrist_out")
        export.standalone(ed.project, to)
        seen["out"] = os.path.exists(os.path.join(to, onarm.FILE))

    harness.run(program("edit_wrist.py", EDIT % {"games": games}), frames=200, size=(1000, 620),
                save={90: shot("maker_wrist_tab.png"), 170: shot("maker_wrist.png")},
                script={5: [start], 70: [make], 100: [play], 150: [look], 180: [stop], 186: [out]})
    check("editor wrist: none to begin with", seen.get("none"), seen)
    check("editor wrist: saved with the game", seen.get("saved"), seen)
    check("editor wrist: there in play, nothing missing", seen.get("menu") == (True, []), seen)
    check("editor wrist: comes up, and goes with the game", seen.get("open") and seen.get("gone"), seen)
    check("editor wrist: exported too", seen.get("out"), seen)


def test_guide():
    """The first-run guide: from the first screen to a game that's been played, each step done and seen to be."""
    games, seen = os.path.join(WORK, "guided"), {"steps": [], "marks": {}, "tabs": {}}

    def start(view, g):
        g["app"].first()

    def go(view, g):
        ed = g["app"].editor
        gd = ed.guide
        if ed.game is not None:                                 # a try of the game: a moment of it, then back
            seen["tries"] = seen.get("tries", 0) + 1
            if seen["tries"] % 6 == 0:
                ed.game.running = False
            return
        if gd is None:
            seen.setdefault("over", True)
            return
        if gd.steps is None or gd.t > 0 or ed.level is None:
            return
        title = gd.step.title
        if title not in seen["steps"]:
            seen["steps"].append(title)
            if gd.step.mark == "lines":
                ed.sel = None
                gd.show()
            seen["wait"] = 3
            seen["early"] = seen.get("early") or gd.done()      # nothing counts as done before it is
        elif seen["wait"]:
            seen["wait"] -= 1
            seen["marks"][title] = seen["marks"].get(title) or gd.seen
            seen["tabs"][title] = ed.tab
        elif gd.step.do is not None:
            gd.step.do(ed)
            seen["game"] = seen.get("game") or ed.game is not None
        elif gd.k == len(gd.steps) - 1:
            seen["data"] = json.loads(json.dumps(ed.project.data))
            seen["kept"] = proj.load(ed.project.folder).data["editor"].get("guide")
            steps = len(ed.history.back)
            gd.finish()
            seen["undo"] = (steps, len(ed.history.back))
            ed.save()

    r = harness.run(program("guide.py", EDIT % {"games": games}), frames=1000, size=(1100, 660),
                    save={3: shot("maker_first.png"), 60: shot("maker_guide1.png")},
                    script={5: [start], **{n: [go] for n in range(8, 990, 3)}})
    from andopy_gui.maker import guide
    check("guide: every step in turn", seen["steps"] == [s.title for s in guide.LEVELS], seen["steps"])
    check("guide: none is done before it's done", not seen.get("early"), seen)
    check("guide: it's shown where", all(seen["marks"].get(s.title) for s in guide.LEVELS if s.mark), seen["marks"])
    check("guide: on the right tab", all(seen["tabs"].get(s.title) == s.tab for s in guide.LEVELS if s.tab),
          seen["tabs"])
    check("guide: over, and forgotten", seen.get("over") and seen.get("kept") is True
          and "guide" not in proj.load(os.path.join(games, "first_game")).data["editor"], seen)
    d = seen.get("data") or proj.default_data()
    folk = [e for lv in d["levels"] for e in lv["entities"] if e["kind"] == "npc"]
    check("guide: leaves a game", len(d["levels"]) == 2 and d["title"] != "first_game" and len(folk) == 1
          and folk[0]["props"]["lines"] == [guide.HELLO] and not proj.validate(d), d)
    check("guide: ran", r is not None)


def test_guide_wanders():
    """Somebody who runs ahead, stops half way or makes another sort of game isn't lost."""
    games, seen = os.path.join(WORK, "wander"), {}

    def start(view, g):
        g["app"].first()

    def ahead(view, g):                                         # the last things first
        ed = g["app"].editor
        ed.add_entity("npc")
        ed.project.data["title"] = "Out of Order"
        ed.guide.next()                                         # looking round, skipped
        ed.spec["generator"]["seed"] = 5
        ed.edited()

    def later(view, g):
        ed = g["app"].editor
        seen["step"] = ed.guide.step.title
        ed.guide.next()
        ed.guide.played()

    def jumped(view, g):
        ed = g["app"].editor
        seen["jumped"] = ed.guide.step.title
        ed.save()
        g["app"].editor = None
        g["app"].open("first_game")

    def again(view, g):
        ed = g["app"].editor
        seen["again"] = ed.guide is not None and ed.guide.step.title
        ed.guide.finish()
        ed.save()
        g["app"].editor = None
        g["app"].open("first_game")
        seen["gone"] = g["app"].editor.guide is None
        g["app"].open("rookery", "rookery")
        from andopy_gui.maker import guide
        g["app"].editor.guide = guide.Guide(g["app"].editor)

    def other(view, g):
        ed = g["app"].editor
        seen["other"] = (ed.guide.tab, len(ed.guide.steps), ed.guide.words(ed.guide.step.words))
        ed.guide.show()

    def change(view, g):
        ed = g["app"].editor
        seen["shown"] = (ed.tab, ed.guide.step.title)
        ed.project.data[ed.project.mode]["outings" if ed.project.mode == "fishing" else "farms"][0]["about"] = "New."

    def turn(view, g):
        ed = g["app"].editor
        seen["changed"] = ed.guide.step.title
        ed.project.data["mode"] = "third_person"

    def turned(view, g):
        seen["turned"] = len(g["app"].editor.guide.steps)

    harness.run(program("wander.py", EDIT % {"games": games}), frames=430, size=(700, 560),
                save={250: shot("maker_guide2.png")},
                script={5: [start], 40: [ahead], 130: [later], 180: [jumped], 210: [again], 230: [other],
                        275: [change], 325: [turn], 420: [turned]})
    from andopy_gui.maker import guide
    names = [s.title for s in guide.LEVELS]
    check("guide: goes on when a thing's done", seen.get("step") == names[2], seen)
    check("guide: passes what's been done already", seen.get("jumped") == names[5], seen)
    check("guide: takes up where it was left", seen.get("again") == names[5], seen)
    check("guide: closed, it stays closed", seen.get("gone") is True, seen)
    check("guide: another sort of game has its own", seen.get("other", [0, 0, ""])[1] == len(guide.OTHERS)
          and "{" not in seen["other"][2], seen)
    check("guide: and its own tab", seen.get("shown") == (seen["other"][0], guide.OTHERS[1].title), seen)
    check("guide: a change is seen", seen.get("changed") == guide.OTHERS[2].title, seen)
    check("guide: a change of mode begins again", seen.get("turned") == len(guide.LEVELS), seen)


def test_editor_buildings():
    """The Buildings tab: one's made on the bench, stands in a level as part of it, and is walked into."""
    games = os.path.join(WORK, "games_buildings")
    seen = {}

    def start(view, g):
        g["app"].open("crypt", "crypt")
        ed = g["app"].editor
        ed.spec["generator"].update(asset="region/western", variant=None, seed=3, params={})
        ed.spec["encounters"]["on"] = False
        ed.spec["entities"].clear()
        ed.project.data["mode"] = "first_person"

    def finger(bench, f0, *way):
        """Draws from a place on the land to another."""
        from andopy_gui import procgen, touch
        eye = bench.eye()

        def px(p):
            q = procgen.project(bench.cam, bench.frame_, np.asarray(np.array(p) - eye, np.float32))
            return q[0], q[1]
        x, y = px(way[0])
        f = touch.Finger(f0, x, y, 0.0)
        bench._down(f)
        for p in way[1:]:
            f._px, f._py = f.x, f.y
            f.x, f.y = px(p)
            bench._move(f)
        f.down = False
        bench._up(f)

    def bench(view, g):
        ed = g["app"].editor
        ed.tab = "Buildings"
        seen["none"] = ed.buildings.all() == {}
        ed.add_entity("building")
        seen["asked"] = not any(e["kind"] == "building" for e in ed.spec["entities"])
        name = ed.buildings.new()
        ed.buildings.edit(name)
        seen["name"] = name

    def draw(view, g):
        b = g["app"].editor.buildings.bench
        b.builder.pick_kind("floor")
        finger(b, 3, (-3, 0, -3), (0, 0, 0), (3, 0, 3))
        b.builder.pick_kind("wall")
        for i, (p, q) in enumerate((((-3, 0.2, -3), (3, 0.2, -3)), ((-3, 0.2, 3), (3, 0.2, 3)),
                                    ((-3, 0.2, -3), (-3, 0.2, 3)))):
            finger(b, 4 + i, p, q)
        seen["steps"] = [s.name for s in b.b.steps]
        yaw = b.yaw
        from andopy_gui import touch
        a, c = touch.Finger(20, 300, 300, 0.0), touch.Finger(21, 340, 300, 0.0)
        b._down(a)
        b._down(c)
        c.x += 6
        b._move(c)
        b._up(a)
        b._up(c)
        seen["two fingers"] = b.yaw != yaw and [s.name for s in b.b.steps] == seen["steps"]

    def house(view, g):
        """The rest of it isn't drawn: it's the cottage."""
        from andopy_gui.homes import shelf
        ed = g["app"].editor
        b = ed.buildings.bench
        b.b.all(shelf.cottage().steps)
        b.b.colours.update(shelf.cottage().colours)

    def done(view, g):
        ed = g["app"].editor
        b = ed.buildings.bench
        b.close()
        b.done(b.b)
        seen["kept"] = ed.buildings.bench is None and os.path.exists(ed.buildings.path(seen["name"])) and \
            len(ed.buildings.all()[seen["name"]].made.building.steps) == len(b.b.steps)
        seen["renamed"] = ed.buildings.rename(seen["name"], "Mill House") and list(ed.buildings.all()) == ["mill_house"]
        ed.buildings.copy("mill_house")
        seen["copied"] = sorted(ed.buildings.all()) == ["mill_house", "mill_house_2"]
        ed.buildings.delete("mill_house_2")
        seen["deleted"] = list(ed.buildings.all()) == ["mill_house"] and not os.path.exists(
            ed.buildings.path("mill_house_2"))
        brought(ed)
        lv = ed.built[ed.k]
        seen["bare"] = lv.placed == [] and lv.standing == set()
        # where it's flat: the start, a house's length off
        ed.target = lv.start[0].copy()
        e = ed.buildings.place("mill_house")
        e["yaw"] = 90.0
        seen["stale"] = ed.level is None
        x, z = float(e["pos"][0]), float(e["pos"][2])
        seen["ground"] = abs(e["pos"][1] - float(lv.start[0][1])) < 0.3
        ed.move_building(e, x + 0.5, z)

    def brought(ed):
        """One from another program, by its .obj."""
        from andopy_gui.homes import brought as from_
        path, out, n = os.path.join(games, "Old Barn.obj"), [], 1
        for name, mat, (x, y, z), (a, b, c) in (("Wall", "Brick", (4, 3, 0.2), (0, 1.5, 0)),
                                                ("Floor", "Oak", (4, 0.2, 4), (0, -0.1, 2)),
                                                ("Crate", "Pine", (0.6, 0.6, 0.6), (1, 0.3, 2))):
            out += [f"o {name}", f"usemtl {mat}"]
            out += [f"v {a + i * x / 2} {b + j * y / 2} {c + k * z / 2}" for i in (-1, 1) for j in (-1, 1)
                    for k in (-1, 1)]
            out += ["f " + " ".join(str(q + n) for q in f) for f in (
                (0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))]
            n += 8
        with open(path, "w") as f:
            f.write("\n".join(out))
        q, end = ed.buildings.bringer, time.time() + 30
        q.packs = from_.Packs(os.path.join(games, "packs"))
        q.start(path)
        while q.busy and time.time() < end:
            time.sleep(0.02)
        q.look()
        put = q.put()
        b = ed.buildings.all().get("old_barn")
        seen["brought"] = put and b is not None and b.made.building.props == {"crate"} and \
            q.packs.things("old barn") == [("crate", True), ("shell", False)]
        if b is not None:
            ed.buildings.delete("old_barn")

    def stands(view, g):
        ed = g["app"].editor
        lv = ed.level
        seen["built"] = lv is not None
        if lv is None:
            return
        e = ed.spec["entities"][0]
        seen["part of it"] = e["id"] in lv.standing and np.allclose(ed.where(e), e["pos"])
        doors = [it for it in lv.movers.items if it["part"].startswith("building 1/door")]
        seen["doors"] = len(doors)
        b = ed.buildings.all()["mill_house"].made.building
        at = np.array(lv.model.world_matrix("building 1"))
        door = b.steps[next(i for i, s in enumerate(b.steps) if s.name == "door")]
        inside, out = ((at @ door.matrix @ (0, 0, z, 1))[:3] for z in (-1.0, 1.6))
        a, c = lv.floor(inside, 1.0), lv.floor(out, 1.5)
        seen["floor"] = a is not None and abs(a[1] - inside[1]) < 0.4
        way = lv.path(c, a) if a is not None and c is not None else None
        seen["way in"] = way is not None and len(way) > 0
        seen["reached from the start"] = a is not None and bool(lv.path(lv.start[0], a))
        n = lv.grid.nearest(*(at @ (0, b.bounds[1][1], 0, 1))[:3], radius=0.4)       # (over the ridge)
        seen["not the roof"] = n is not None and lv.grid.node_y[n] < e["pos"][1] + 1.0
        seen["ground under it"] = abs(lv.ground(e["pos"][0], e["pos"][2], e["pos"][1]) - e["pos"][1]) < 0.6
        seen["layouts"] = len({k for k, _ in lv.static.meshes})
        ed.target, ed.dist, ed.yaw, ed.pitch = np.array(e["pos"], np.float32) + (0, 1.5, 0), 17.0, 60.0, 25.0
        seen["in"], seen["out"] = a, c

    def play(view, g):
        g["app"].editor.play(0)

    def walk(view, g):
        gm = g["app"].editor.game
        seen["playing"] = gm.state
        e = next(e for e in gm.entities if e.kind == "building")
        seen["unseen"] = not e.visible and not e.solid
        gm.player.pos = np.array(seen["out"], np.float32)
        d = np.array(seen["in"]) - seen["out"]
        gm.player.yaw = math.degrees(math.atan2(d[0], d[2]))
        seen["open"] = 0.0

    def inside(view, g):
        gm = g["app"].editor.game
        to = np.array(seen["in"], np.float32) - gm.player.pos
        if np.linalg.norm(to[[0, 2]]) > 0.15:
            gm.player.pos = gm.level.walk(gm.player.pos, to / np.linalg.norm(to) * 0.05)
        seen["open"] = max(seen["open"], max(it["open"] for it in gm.level.movers.items))
        seen["left"] = float(np.linalg.norm(to[[0, 2]]))

    def back(view, g):
        g["app"].editor.game.running = False

    def exported(view, g):
        ed = g["app"].editor
        out = os.path.join(WORK, "with_house")
        list(export.levels(ed.project, out))
        d = next(n for n in sorted(os.listdir(out)) if n.startswith("01"))
        with open(os.path.join(out, d, "level.json")) as f:
            data = json.load(f)
        seen["exported"] = any(j["part"].startswith("building 1/door") for j in data["doors"])
        ed.save()
        kept = proj.load(ed.project.folder)
        seen["saved"] = world.level_key(kept.levels[0]) == ed.level.key

    r = harness.run(program("edit_buildings.py", EDIT % {"games": games}), frames=262, size=(1000, 620),
                    save={60: shot("maker_bench.png"), 70: shot("maker_bench_house.png"),
                          150: shot("maker_building_placed.png"), 172: shot("maker_building_door.png"),
                          248: shot("maker_building_inside.png")},
                    script={5: [start], 50: [bench], 55: [draw], 63: [house], 75: [done], 145: [stands], 155: [play],
                            168: [walk], **{k: [inside] for k in range(170, 250)}, 250: [back], 258: [exported]})
    del r
    print("  ", {k: v for k, v in seen.items() if k not in ("in", "out")})
    check("buildings: none to begin with, and one's asked for", seen.get("none") and seen.get("asked"), seen)
    check("buildings: drawn on the bench", seen.get("steps") == ["floor", "wall", "wall", "wall"], seen.get("steps"))
    for k, words in (("two fingers", "two fingers look about"), ("kept", "it's a program among the game's models"),
                     ("renamed", "renamed"), ("copied", "copied"), ("deleted", "deleted"),
                     ("bare", "none in the level"), ("brought", "one from another program"),
                     ("stale", "a level with one is another level"), ("ground", "it stands on the ground"),
                     ("built", "the level's built with it"), ("part of it", "it's part of the level"),
                     ("doors", "its doors open"), ("floor", "it has a floor"), ("way in", "there's a way in"),
                     ("reached from the start", "from where the player starts too"),
                     ("not the roof", "nobody's put on the roof"), ("ground under it", "the ground's still known"),
                     ("unseen", "its entity draws nothing"), ("exported", "it's in what's exported"),
                     ("saved", "it's saved")):
        check("buildings: " + words, seen.get(k), (k, seen.get(k)))
    check("buildings: its colours are its own", seen.get("layouts", 0) > 1, seen.get("layouts"))
    check("buildings: played", seen.get("playing") == "play", seen.get("playing"))
    check("buildings: walked in through its door", seen.get("left", 9) < 0.5 and seen.get("open", 0) > 0.5,
          (seen.get("left"), seen.get("open")))
    for n in ("maker_bench", "maker_building_placed", "maker_building_inside"):
        check(f"buildings: {n} shows something", busy(shot(n + ".png")) > 8)


def test_editor_map():
    games = os.path.join(WORK, "games2d")
    seen = {}

    def start(view, g):
        g["app"].open("works", "works")

    def flat(view, g):
        ed = g["app"].editor
        seen["built"] = ed.level is not None
        ed.set_view2d(True)

    def ready(view, g):
        ed = g["app"].editor
        pv = ed.preview
        seen["ready"] = pv.painter.sheets.wait(900)
        kinds = {}
        for q in pv.fac.pieces:
            kinds[q.kind] = kinds.get(q.kind, 0) + 1
        seen["kinds"], seen["carts"] = kinds, len(pv.fac.carts)
        seen["things"] = sorted({t.kind for t in pv.things})

    def pick(view, g):
        from andopy_gui import touch
        ed = g["app"].editor
        pv = ed.preview
        i = next(k for k, e in enumerate(ed.spec["entities"]) if e["kind"] == "npc")
        p = ed.where(ed.spec["entities"][i])
        x, y = pv.painter.to_screen(float(p[0]), float(p[2]))
        f = touch.Finger(7, x, y, 0.0)
        ed._down(f)
        f.down = False
        ed._up(f)
        seen["picked"] = ed.sel == i and ed.tab == "Things"
        before = [float(v) for v in ed.where(ed.spec["entities"][i])]
        f = touch.Finger(8, x, y, 0.0)
        ed._down(f)
        seen["grabbed"] = ed.drag == 8
        t = pv.painter.tile_px()
        for k in range(1, 7):
            f._px, f._py = f.x, f.y
            f.x, f.y = x + t * 0.5 * k, y
            ed._move(f)
        f.down = False
        ed._up(f)
        after = [float(v) for v in ed.where(ed.spec["entities"][i])]
        seen["moved"] = after[0] - before[0]
        centre = list(pv.centre)
        f = touch.Finger(9, ed.panel_w + 40, 300, 0.0)     # a drag on the ground pans
        ed._down(f)
        f._px, f._py, f.x = f.x, f.y, f.x + 60
        ed._move(f)
        f.down = False
        ed._up(f)
        seen["panned"] = pv.centre[0] < centre[0]
        zoom = pv.zoom                                       # two fingers apart: a pinch zooms in
        a, b = touch.Finger(10, ed.panel_w + 200, 300, 0.0), touch.Finger(11, ed.panel_w + 260, 300, 0.0)
        ed._down(a)
        ed._down(b)
        b._px, b._py, b.x = b.x, b.y, b.x + 60
        ed._move(b)
        for q in (a, b):
            q.down = False
            ed._up(q)
        seen["zoomed"] = pv.zoom > zoom * 1.5
        pv.zoom = zoom
        n = len(ed.spec["entities"])
        ed.add_entity("prop")
        e = ed.spec["entities"][-1]
        p = ed.where(e)
        seen["added"] = len(ed.spec["entities"]) == n + 1 and \
            math.hypot(float(p[0]) - pv.centre[0], float(p[2]) - pv.centre[1]) < 8.0

    def back(view, g):
        ed = g["app"].editor
        ed.set_view2d(False)
        seen["3d"] = not ed.view2d

    r = harness.run(program("edit2d.py", EDIT % {"games": games}), frames=150, size=(1000, 620),
                    save={110: shot("maker_editor_2d.png"), 140: shot("maker_editor_3d.png")},
                    script={5: [start], 60: [flat], 64: [ready], 70: [pick], 130: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor 2d: ran", r.frames == 150)
    check("editor 2d: the level built", seen.get("built"), seen)
    check("editor 2d: sprites drawn", seen.get("ready"), seen)
    k = seen.get("kinds", {})
    check("editor 2d: the factory as it will be played", (k.get("drill"), k.get("furnace"), k.get("crate"),
                                                         k.get("belt"), k.get("rail"), seen.get("carts")) ==
          (3, 1, 1, 6, 8, 1), seen)
    check("editor 2d: rocks and people shown", {"rock", "npc"} <= set(seen.get("things", [])), seen)
    check("editor 2d: a tap picks a thing", seen.get("picked"), seen)
    check("editor 2d: dragging it moves it", seen.get("grabbed") and seen.get("moved", 0) > 1.0, seen)
    check("editor 2d: a drag on the ground pans, a pinch zooms", seen.get("panned") and seen.get("zoomed"), seen)
    check("editor 2d: things are added in the middle of the map", seen.get("added"), seen)
    check("editor 2d: back to 3D", seen.get("3d"), seen)
    check("editor 2d: the map is drawn", busy_view(shot("maker_editor_2d.png"), 400) > 15)


def test_ice_route():
    """Foes and units route across frozen water (flow fields) and around it again once it thaws."""
    seen = {}

    class Who:
        def __init__(self, pos):
            self.pos = np.array(pos, dtype=np.float32)

        def distance(self, p):
            return float(np.linalg.norm(self.pos - np.asarray(p, dtype=np.float32)))

    def go(view, g):
        game = g["game"]
        c, lv = game.climate, game.level
        if lv.liquid is None:
            return
        s = c.surface
        wet = s.water > s.ground
        s.ice[wet] = 0.12                       # frozen hard
        c._cache.clear()
        c._stamp = None
        # the water node deepest in from the shore (biggest all-water box round it)
        js, is_ = np.nonzero(wet)
        best, br = None, 0
        for j, i in zip(js[::3], is_[::3]):
            r = 1
            while r < 12 and wet[max(0, j - r):j + r + 1, max(0, i - r):i + r + 1].all():
                r += 1
            if r > br:
                best, br = (j, i), r
        j, i = best
        level = float(s.water[j, i])
        goal = np.array([s.origin[0] + i * s.cell, level + 0.03, s.origin[1] + j * s.cell], dtype=np.float32)
        seen["goal"], seen["box"] = goal, br
        # a start on dry land some way off: the nearest dry floor node at least 8 m away
        gr = lv.grid
        walk = np.nonzero(gr.walk)[0]
        xs = gr.origin[0] + (gr.node_ix[walk] + 0.5) * gr.cell
        zs = gr.origin[1] + (gr.node_iz[walk] + 0.5) * gr.cell
        far = np.hypot(xs - goal[0], zs - goal[2])
        start = None
        for k in np.argsort(far):
            if far[k] < 8.0:
                continue
            pos = np.array([xs[k], gr.node_y[walk[k]], zs[k]], dtype=np.float32)
            if c.liquid(float(pos[0]), float(pos[2])) is None and lv.can_stand(pos):
                start = pos
                break
        seen["start"] = start
        if start is None:
            return
        coarse = max(1.0, gr.cell * 4)
        ck = (int(np.floor(goal[0] / coarse)), int(np.floor(goal[2] / coarse)))
        sk = (int(np.floor(start[0] / coarse)), int(np.floor(start[2] / coarse)))
        ice, water = c.water_cells(coarse)
        seen["ice_cells"] = len(ice)
        field = game._make_flow(goal, coarse)
        seen["frozen_reach"] = sk in field
        who = Who(start)
        for _ in range(800):                    # a foe walking there: route, then step along the floor
            tgt = game.route(who, goal)
            v = np.asarray(tgt, dtype=np.float32) - who.pos
            d = float(np.hypot(v[0], v[2]))
            if d < 0.05:
                break
            mv = np.array([v[0] / d, 0.0, v[2] / d], dtype=np.float32) * min(0.4, d)
            who.pos = np.asarray(lv.walk(who.pos, mv), dtype=np.float32)
            if who.distance(goal) < 1.5:
                break
        seen["got"] = float(np.hypot(*(who.pos - goal)[[0, 2]]))
        game._flow_step(start, goal)
        old = game._flow.get(ck)
        # the thaw: open water leaves the floor and the old fields go
        s.ice[wet] = 0.0
        c._cache.clear()
        c._stamp = None
        game._flow_step(start, goal)
        new = game._flow.get(ck)
        seen["remade"] = old is not None and new is not None and new is not old and sk in old
        ice, water = c.water_cells(coarse)
        seen["water_cells"] = ck in water
        seen["open_reach"] = sk in game._make_flow(goal, coarse)

    harness.run(program("play_coast_route.py", COAST % {"work": WORK}), frames=34, size=(640, 400),
                script={30: [go]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("ice route: water out from the shore and land beside it", seen.get("start") is not None, seen)
    check("ice route: frozen water joins the route floor", seen.get("ice_cells", 0) > 0, seen)
    check("ice route: the flow field reaches the ice from the land", seen.get("frozen_reach"), seen)
    check("ice route: a foe walks out onto the ice to its goal", seen.get("got", 1e9) < 1.5, seen)
    check("ice route: thawed, the fields are made again", seen.get("remade"), seen)
    check("ice route: open water leaves the floor", seen.get("water_cells"), seen)
    check("ice route: and routes no longer cross it", seen.get("open_reach") is False, seen)


def test_ice_foes():
    """Thin ice gives way under foes too (bigger ones sooner); thick ice holds them; icy water hurts them."""
    seen = {}

    def place(view, g):
        game = g["game"]
        c, lv = game.climate, game.level
        if lv.liquid is None:
            return
        s = c.surface
        wet = s.water > s.ground
        s.ice[wet] = 0.12
        js, is_ = np.nonzero(wet)
        spots = []
        for j, i in zip(js, is_):
            if wet[max(0, j - 1):j + 2, max(0, i - 1):i + 2].all() and all(
                    abs(j - a) > 7 or abs(i - b) > 7 for a, b in spots):
                spots.append((j, i))
            if len(spots) == 3:
                break
        seen["spots"] = len(spots)
        if len(spots) < 3:
            return
        foes = []
        for k, (j, i) in enumerate(spots):
            if k < 2:
                s.ice[max(0, j - 1):j + 2, max(0, i - 1):i + 2] = 0.03        # thin
            x, z = s.origin[0] + i * s.cell, s.origin[1] + j * s.cell
            e = game.spawn("enemy", (x, float(s.water[j, i]) + 0.03, z), health=100)
            e.scale = 2.0 if k == 1 else 1.0
            foes.append(e)
        c._cache.clear()
        seen["foes"] = foes

    def early(view, g):
        f = seen.get("foes")
        if f:
            lv = g["game"].level
            seen["early"] = [lv.swimming(e.pos) for e in f]

    def mid(view, g):
        f = seen.get("foes")
        if f:
            game = g["game"]
            seen["mid"] = [game.level.swimming(e.pos) for e in f]
            seen["hole"] = game.climate.liquid(float(f[0].pos[0]), float(f[0].pos[2]))

    def later(view, g):
        f = seen.get("foes")
        if f:
            game = g["game"]
            seen["health"] = [e.health for e in f]
            seen["errors"] = game.scripts.errors

    harness.run(program("play_coast_foes.py", COAST % {"work": WORK}), frames=200, size=(640, 400),
                save={198: shot("maker_ice_foes.png")}, script={30: [place], 52: [early], 76: [mid], 196: [later]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print({k: v for k, v in seen.items() if k != "foes"})
    check("ice foes: three spots out on the water", seen.get("spots") == 3, seen)
    check("ice foes: a big foe breaks thin ice sooner", seen.get("early") == [False, True, False], seen)
    check("ice foes: thin ice gives way under a foe", seen.get("mid", [0])[0] is True, seen)
    check("ice foes: thick ice holds one", seen.get("mid", [0, 0, True])[2] is False, seen)
    check("ice foes: a hole in the ice where it went in", (seen.get("hole") or ("",))[0] == "water", seen)
    hp = seen.get("health", [100, 100, 100])
    check("ice foes: icy water hurts foes, not those on the ice", hp[0] < 100 and hp[1] < 100 and hp[2] == 100,
          seen)
    check("ice foes: no script errors", not seen.get("errors"), seen)


FROZEN_BLOCKS = '''
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, runtime
p = project.new(os.path.join(%(work)r, "frozen_blocks"), title="Frozen blocks")
p.data["mode"] = "third_person"
lv = project.new_level("The frozen isles", "voxel/world", "islands", 4, {"size": "small"})
lv["environment"].update(temp=-10.0)
lv["encounters"]["on"] = False
p.data["levels"] = [lv]
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = runtime.Game(p, view, ui, editor=True)
gl.run(view, game.frame)
'''


def test_block_ice():
    """A cold voxel level: its water freezes into ice blocks that walkers cross; foes crack through them."""
    seen = {}

    def place(view, g):
        game = g["game"]
        ice, lv = game.block_ice, game.level
        seen["ice"] = ice is not None
        if ice is None:
            return
        k = ice.kind
        seen["n_ice"] = int((k == 1).sum())
        js, is_ = np.nonzero(k == 1)
        spot = next(((i, j) for i, j in zip(js, is_) if (k[max(0, i - 1):i + 2, max(0, j - 1):j + 2] == 1).all()
                     and 2 < i < k.shape[0] - 3 and 2 < j < k.shape[1] - 3), None)
        seen["spot"] = spot
        if spot is None:
            return
        x, z = spot[0] + 0.5, spot[1] + 0.5
        y = float(ice.top[spot]) + 0.03
        seen["block"] = lv.voxels.block(spot[0], int(round(y)) - 1, spot[1]).name
        seen["stand"] = lv.step_to(x, y, z)
        seen["cells"] = len(ice.water_cells(4.0)[0])
        e = game.spawn("enemy", (x, y, z), health=100)
        seen["foe"], seen["y"] = e, y
        # the player, standing still on ice well away from the foe
        far = next(((i, j) for i, j in zip(js, is_) if (k[max(0, i - 1):i + 2, max(0, j - 1):j + 2] == 1).all()
                    and max(abs(i - spot[0]), abs(j - spot[1])) >= 4), None)
        seen["far"] = far
        p = game.player
        if far is not None:
            p.pos = np.array([far[0] + 0.5, float(ice.top[far]) + 0.03, far[1] + 0.5], dtype=np.float32)
            p.vel[:] = 0.0
        # the cold: warmer under a roof and by a torch than out in the open
        w = lv.voxels
        cols = [(a, b) for a in range(8, w.size[0] - 8, 3) for b in range(8, w.size[2] - 8, 3) if k[a, b] == 0]
        a, b = cols[len(cols) // 2]
        top = w.top(a, b)
        spot_open = (a + 0.5, float(top), b + 0.5)
        seen["open_t"] = ice.feels(spot_open)
        w.set(a, top + 2, b, "stone")
        w.step(None)
        seen["roof_t"] = ice.feels(spot_open)
        w.set(a + 1, top, b, "torch")
        w.step(None)
        seen["torch_t"] = ice.feels(spot_open)
        seen["temp"] = ice.temp

    def mid(view, g):
        e = seen.get("foe")
        if e is not None:
            game = g["game"]
            seen["swim"] = game.level.swimming(e.pos)
            i, j = int(np.floor(e.pos[0])), int(np.floor(e.pos[2]))         # where it went in
            seen["water"] = game.block_ice.liquid(i + 0.5, j + 0.5)
            if seen["water"] is not None:
                seen["now"] = game.level.voxels.block(i, int(round(seen["water"][1] - 0.9)), j).name
            seen["dry"] = game.level.step_to(i + 0.5, seen["y"], j + 0.5)
            p = game.player
            seen["p_swim"] = game.level.swimming(p.pos) and game.block_ice.swimming
            seen["w0"] = p.warmth

    def later(view, g):
        e = seen.get("foe")
        if e is not None:
            seen["health"] = e.health
            seen["w1"] = g["game"].player.warmth
            seen["errors"] = g["game"].scripts.errors

    harness.run(program("play_frozen_blocks.py", FROZEN_BLOCKS % {"work": WORK}), frames=190, size=(640, 400),
                save={188: shot("maker_block_ice.png")}, script={30: [place], 110: [mid], 186: [later]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print({k: v for k, v in seen.items() if k != "foe"})
    check("block ice: a cold block world has ice", seen.get("ice") and seen.get("n_ice", 0) > 20, seen)
    check("block ice: ice out on the water", seen.get("spot") is not None and seen.get("block") == "ice", seen)
    check("block ice: walkers stand on it", seen.get("stand") is not None and abs(seen["stand"] - seen["y"]) < 1e-3,
          seen)
    check("block ice: foes route over it", seen.get("cells", 0) > 0, seen)
    check("block ice: it cracks through under a foe", seen.get("swim") and seen.get("now") == "water", seen)
    check("block ice: open water where it went in, and no floor", (seen.get("water") or ("",))[0] == "water"
          and seen.get("dry") is None, seen)
    check("block ice: icy water hurts the foe", seen.get("health", 100) < 100, seen)
    check("block ice: and it gives way under a player who stands still", seen.get("p_swim"), seen)
    check("block ice: icy water chills the player fast", seen.get("w1", 100) < seen.get("w0", 0) - 10, seen)
    check("block ice: a roof keeps the wind off", seen.get("roof_t", -99) >= seen.get("open_t", 0) + 10, seen)
    check("block ice: a torch warms the air", seen.get("torch_t", -99) >= seen.get("roof_t", 0) + 20, seen)
    check("block ice: no script errors", not seen.get("errors"), seen)


def test_frontier():
    seen = {}

    def look(view, g):
        game = g["game"]
        seen["state"] = game.state
        seen["foes"] = sum(1 for e in game.entities if e.kind == "enemy")
        seen["voxels"] = hasattr(game.level, "voxels")
        foe = next(e for e in game.entities if e.kind == "enemy")
        foe.hurt(9999, game.player)
        seen["killed"] = not foe.alive
        seen["errors"] = game.scripts.errors

    def walk(view, g):
        seen["start"] = g["game"].player.pos.copy()

    def walked(view, g):
        seen["walked"] = float(np.linalg.norm(g["game"].player.pos - seen["start"]))

    play("frontier", 70, {20: [look, walk, ("keydown", "w")], 50: [("keyup", "w"), walked]},
         {18: shot("maker_frontier.png")})
    check("frontier: plays on a voxel world", seen.get("state") == "play" and seen.get("voxels"), seen)
    check("frontier: monsters roam it", seen.get("foes", 0) >= 3 and seen.get("killed"), seen)
    check("frontier: you walk over the blocks", seen.get("walked", 0) > 0.5, seen)
    check("frontier: the world is drawn", busy(shot("maker_frontier.png")) > 20)
    check("frontier: no script errors", not seen.get("errors"), seen.get("errors"))


# --------------------------------------------------------------------------- work: farming, mining, crafting

def _work_through(game, most=200):
    """Runs the player's job to its end (as if the frames went by)."""
    from andopy_gui.maker import activities
    for _ in range(most):
        if game.player.job is None:
            return True
        activities.tick(game, 0.25)
    return game.player.job is None


def _beside(game, e, d=1.2):
    """Puts the player d metres from e, on the floor, facing it."""
    for a in range(0, 360, 30):
        q = e.pos + np.array([math.sin(math.radians(a)) * d, 1.0, math.cos(math.radians(a)) * d], np.float32)
        f = game.level.floor(q, 2.0)
        if f is not None:
            game.player.pos = f
            game.player.vel[:] = 0
            return f
    game.player.pos = e.pos.copy()
    return e.pos


def test_homestead():
    seen = {}

    def farm(view, g):
        from andopy_gui.maker import activities
        game = g["game"]
        p = game.player
        seen["state"] = game.state
        seen["tools"] = sorted(k for k in p.pack.items if k in ("hoe", "watering_can", "milk_pail", "shears"))
        by = {e.name: e for e in game.entities}
        seen["kinds"] = sorted({e.kind for e in game.entities})
        seen["herbs"] = sum(1 for e in game.entities if e.kind == "herb")
        field = by["Wheat field"]
        game.player.pos = field.pos.copy()
        seeds = p.pack.count("wheat_seed")
        field.use(p)
        seen["sow_clip"] = (activities.job_clip(game) or ("",))[0]
        _work_through(game)
        seen["sown"] = sum(1 for c in field.cells if c["crop"] == "wheat")
        seen["seeds"] = (seeds, p.pack.count("wheat_seed"))
        field.update(30.0)
        seen["dry_growth"] = field.cells[0]["grown"]
        field.use(p)                   # dry and sown: waters it
        _work_through(game)
        seen["wet"] = field.wet
        field.wet_t = 1e9
        field.update(100.0)            # 200 s of growth at the farm's speed 2: ripe
        seen["stage"] = field.stage(next(c for c in field.cells if c["crop"]))
        before = p.skills.xp["farming"]
        field.use(p)
        _work_through(game)
        seen["wheat"] = p.pack.count("wheat")
        seen["farm_xp"] = p.skills.xp["farming"] - before
        bare = by["Field"]
        game.player.pos = bare.pos.copy()
        bare.use(p)
        _work_through(game)
        bare.wet_t = 0.0
        bare.update(65.0)
        seen["wilted"] = bare.stage(next(c for c in bare.cells if c["crop"]))
        bare.use(p)
        _work_through(game)
        seen["cleared"] = all(c["crop"] is None for c in bare.cells)
        seen["carrots"] = by["Carrot bed"].stage(by["Carrot bed"].cells[0])
        cow = by["Dappled cow"]
        _beside(game, cow, 1.4)
        cow.use(p)
        seen["milk_clip"] = (activities.job_clip(game) or ("",))[0]
        seen["worker_clips"] = "milk" in activities.worker_rig(game, game.project.player["model"]).clips
        _work_through(game)
        seen["milk"] = p.pack.count("milk")
        seen["cow_after"] = (cow.ready, cow.fed)
        cow.use(p)
        _work_through(game)
        seen["fed"] = cow.fed
        cow.use(p)
        seen["not_ready"] = game.msg
        cow.update(50.0)
        seen["ready_again"] = cow.ready
        sheep = by["Woolback sheep"]
        _beside(game, sheep, 1.4)
        sheep.use(p)
        seen["too_green"] = game.msg
        p.skills.add("husbandry", 40)      # level 2: sheep
        sheep.use(p)
        _work_through(game)
        seen["wool"] = p.pack.count("wool")
        seen["shorn"] = (sheep.shorn, sheep.look["params"]["shorn"])
        hen = next(e for e in game.entities if e.kind == "animal" and e.animal == "speckled_hen")
        _beside(game, hen, 1.0)
        hen.use(p)
        _work_through(game)
        seen["egg"] = p.pack.count("egg")
        mill = by["Mill"]
        _beside(game, mill, 1.6)
        activities.give(game, "wheat", 3)
        mill.use(p)
        seen["menu"] = game.work_menu is not None and game.work_menu.get("station") is mill
        seen["made"] = mill.make("mill_flour")
        seen["busy"] = mill.update(0.0) or mill.clip
        _work_through(game)
        seen["flour"] = p.pack.count("flour")
        maren = by["Maren the farmer"]
        _beside(game, maren, 1.5)
        maren.use(p)
        menu = game.work_menu or {}
        seen["trade"] = "shop" in menu
        gold = p.gold
        wheat = p.pack.count("wheat")
        sold = activities.sell(game, menu["shop"], "wheat", wheat) if "shop" in menu else 0
        seen["sold"] = (sold, p.gold - gold)
        gold = p.gold
        got = activities.buy(game, menu["shop"], "carrot_seed") if "shop" in menu else 0
        seen["bought"] = (got, gold - p.gold)
        seen["goal_lines"] = activities.goal_lines(game)
        seen["errors"] = list(game.scripts.errors)

    def pay(view, g):
        game = g["game"]
        seen["goal_before"] = game.state
        game.player.gold = 130
        game.work_menu = None

    def after(view, g):
        seen["end"] = g["game"].state

    play("homestead", 70, {24: [farm], 30: [pay], 60: [after]}, {22: shot("maker_homestead.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("homestead: plays with its tools", seen.get("state") == "play" and len(seen.get("tools", [])) == 4, seen)
    check("homestead: plots, animals, stations and herbs", {"plot", "animal", "station", "herb"} <= set(
        seen.get("kinds", [])) and seen.get("herbs", 0) >= 2, seen)
    check("homestead: sowing takes a seed", seen.get("sown") == 1 and seen.get("seeds", (0, 0))[1] ==
          seen.get("seeds", (0, 0))[0] - 1 and seen.get("sow_clip") == "plant", seen)
    check("homestead: dry soil grows nothing; watering wets it", seen.get("dry_growth") == 0.0 and seen.get("wet"),
          seen)
    check("homestead: wheat ripens and is harvested", seen.get("stage") == "ripe" and seen.get("wheat", 0) >= 2
          and seen.get("farm_xp", 0) > 0, seen)
    check("homestead: left dry it wilts, and is cleared", seen.get("wilted") == "wilted" and seen.get("cleared"),
          seen)
    check("homestead: the carrot bed was sown and watered", seen.get("carrots") not in (None, "wilted"), seen)
    check("homestead: milking the cow", seen.get("milk", 0) >= 1 and seen.get("cow_after") == (False, False)
          and seen.get("milk_clip") == "milk" and seen.get("worker_clips"), seen)
    check("homestead: fed, it's ready again in time", seen.get("fed") and "Not ready" in str(seen.get("not_ready"))
          and seen.get("ready_again"), seen)
    check("homestead: sheep need husbandry 2", "Husbandry level 2" in str(seen.get("too_green")), seen)
    check("homestead: shearing and eggs", seen.get("wool", 0) >= 1 and seen.get("shorn") == (True, True)
          and seen.get("egg") == 1, seen)
    check("homestead: the mill makes flour", seen.get("menu") and seen.get("made") and seen.get("flour") == 1
          and seen.get("busy") == "work", seen)
    check("homestead: trading with the farmer", seen.get("trade") and seen.get("sold", (0, 0))[1] > 0
          and seen.get("bought", (0, 0))[0] == 1 and seen["bought"][1] > 0, seen)
    check("homestead: the rent pays out the level", seen.get("goal_before") == "play"
          and seen.get("end") == "won", seen)
    check("homestead: the farm is drawn", busy(shot("maker_homestead.png")) > 20)
    check("homestead: no script errors", not seen.get("errors"), seen.get("errors"))


def test_delve():
    seen = {}

    def start(view, g):
        from andopy_gui.maker import activities
        game = g["game"]
        p = game.player
        seen["state"] = game.state
        seen["rocks"] = sum(1 for e in game.entities if e.kind == "rock")
        seen["scattered"] = sum(1 for e in game.entities if e.id.startswith("res_rock"))
        rock = next(e for e in game.entities if e.kind == "rock" and e.source == "copper_vein" and e.alive)
        seen["rock"] = rock
        _beside(game, rock, 1.3)
        for e in game.entities:      # nothing to interrupt
            if e.kind == "enemy":
                e.remove()
        rock.use(p)
        seen["job"] = p.job is not None and p.job["clip"] == "mine"
        from andopy_gui.maker import project as proj
        spec = proj.new_entity("rock", list(rock.pos), source="iron_vein",
                               model={"asset": "work/rock", "variant": "iron_vein", "seed": 0})
        seen["blocked"] = activities.Rock(game, spec, rock.pos).blocked()

    def mid(view, g):
        seen["cracked"] = seen["rock"].stage

    def done(view, g):
        from andopy_gui.maker import activities
        game = g["game"]
        p = game.player
        rock = seen["rock"]
        seen["mined"] = (p.pack.count("copper_ore"), p.skills.xp["mining"], rock.stage, rock.solid)
        rock.update(1000.0)
        seen["back"] = rock.stage if game.player.distance(rock) > 1.2 else "whole"
        smelter = next(e for e in game.entities if e.kind == "station" and e.station == "smelter")
        _beside(game, smelter, 1.6)
        activities.give(game, "copper_ore", 6)
        activities.give(game, "coal", 3)
        for _ in range(3):
            smelter.make("smelt_copper")
            _work_through(game)
        seen["bars"] = p.pack.count("copper_bar")
        seen["smith"] = p.skills.level("smithing"), p.skills.xp["smithing"]
        seen["goal"] = activities.goal_met(game)
        seen["errors"] = list(game.scripts.errors)

    def after(view, g):
        seen["end"] = g["game"].state

    play("delve", 150, {22: [start], 70: [mid], 130: [done], 146: [after]}, {60: shot("maker_delve.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print({k: v for k, v in seen.items() if k != "rock"})
    check("delve: plays in the mine", seen.get("state") == "play", seen)
    check("delve: rocks scattered through it", seen.get("scattered", 0) >= 8 and seen.get("rocks", 0) >= 10, seen)
    check("delve: mining is a job with the mine clip", seen.get("job"), seen)
    check("delve: a vein too hard for a beginner", "level 6" in str(seen.get("blocked")), seen)
    check("delve: the rock cracks as you work", seen.get("cracked") in ("cracked", "rubble"), seen)
    m = seen.get("mined", (0, 0, "", True))
    check("delve: it breaks into ore and mining xp", m[0] >= 1 and m[1] > 0 and m[2] == "rubble" and not m[3], m)
    check("delve: it comes back", seen.get("back") == "whole", seen)
    check("delve: smelting copper bars", seen.get("bars") == 3 and seen.get("smith", (0, 0))[1] > 0, seen)
    check("delve: the guild's order ends the level", seen.get("goal") and seen.get("end") == "won", seen)
    check("delve: the mine is drawn", busy(shot("maker_delve.png")) > 10)
    check("delve: no script errors", not seen.get("errors"), seen.get("errors"))


def test_works():
    seen = {}

    def start(view, g):
        from andopy_gui.maker import activities
        from procibattle import factory as F
        game = g["game"]
        w, p = game.works, game.player
        seen["state"] = game.state
        kinds = {}
        for q in w.factory.pieces:
            kinds[q.kind] = kinds.get(q.kind, 0) + 1
        seen["kinds"] = kinds
        drills = [q for q in w.factory.pieces if q.kind == "drill"]
        seen["ore"] = sorted(w.factory.deposits.get(q.tiles()[0]) or "" for q in drills)
        seen["covered"] = all(not e.visible for q in drills for e in w.covered.get(q, []))
        seen["machines"] = sum(1 for e in game.entities if e.kind == "machine")
        seen["native"] = w.native
        seen["rails"] = sum(1 for q in w.factory.pieces if q.kind == "rail")
        seen["carts"] = [e for e in game.entities if e.kind == "cart" and e.cart is not None]
        seen["corner"] = sorted(w.factory.rail_shape(q)[0] for q in w.factory.pieces if q.kind == "rail")[0]
        # link the coal drill to the furnace: one belt with the builder, the rest placed
        coal = next(q for q in drills if w.factory.deposits.get(q.tiles()[0]) == "coal_seam")
        furnace = next(q for q in w.factory.pieces if q.kind == "furnace")
        fx, fz = next((x, z) for x, z in coal.front()
                      if any(w.factory.at(*F.ahead(x, z, coal.dir, k)) is furnace for k in range(1, 4)))
        activities.ready(game)
        stone = p.pack.count("stone")
        y = w.height(fx, fz)
        p.pos = np.array([fx + 0.5, y, fz + 0.5 + 1.6], np.float32)
        p.yaw = 180.0
        w.building, w.choice, w.turn = True, "belt", 0
        seen["target"] = w.target() == (fx, fz, F.SOUTH)
        seen["built"] = w.build() is not None
        seen["paid"] = stone - p.pack.count("stone")
        z = fz - 1
        while w.factory.at(fx, z) is None:
            w.place("belt", fx, z, F.SOUTH)
            z -= 1
        # build a crate and take it up again: its cost comes back
        p.pos = np.array([fx + 0.5 + 4.0, y, fz + 0.5 + 1.6], np.float32)
        w.choice = "crate"
        before = p.pack.count("stone")
        seen["crate"] = w.build() is not None and p.pack.count("stone") == before - 2
        seen["unbuilt"] = w.unbuild() == "crate" and p.pack.count("stone") == before
        w.choice = "belt"
        # a belt carries the player
        b = next(q for q in w.factory.pieces if q.belt and q.dir == F.EAST)
        p.pos = np.array([b.x + 0.5, w.height(b.x, b.z), b.z + 0.5], np.float32)
        x0 = float(p.pos[0])
        w._carry(0.5)
        seen["carried"] = float(p.pos[0]) - x0
        # look at the line for the picture: the furnace's window open, building on
        m = next(e for e in game.entities if e.kind == "machine" and e.machine == "furnace")
        p.pos = game.level.floor(np.array([float(m.pos[0]) - 1.0, float(m.pos[1]) + 0.5, float(m.pos[2]) - 3.4],
                                          np.float32), 1.0)
        p.yaw = game.mode.cam_yaw = 20.0
        seen["furnace"] = m

    def ride(view, g):
        game = g["game"]
        w, p = game.works, game.player
        w.building = False
        cart = seen["carts"][0]
        p.pos = cart.pos.copy()
        w.get_on(cart)
        seen["aboard"] = w.riding is cart and cart.cart.moving and cart.cart.rider
        seen["ride_from"] = float(p.pos[0])
        game.mode.cam_yaw = 20.0

    def mid(view, g):
        game = g["game"]
        w, p = game.works, game.player
        cart = seen["carts"][0]
        seen["rode"] = seen["ride_from"] - float(p.pos[0])
        seen["with_cart"] = abs(float(p.pos[0]) - float(cart.pos[0])) < 0.3
        game.use()                                  # USE gets out
        seen["off"] = w.riding is None and not cart.cart.rider
        game.works.menu = seen["furnace"]

    def done(view, g):
        from andopy_gui.maker import activities
        from andopy_gui.maker import factory as works_mod
        game = g["game"]
        w, p = game.works, game.player
        w.menu = None
        cart = seen["carts"][0].cart
        tiles = set()
        for _ in range(1200):         # two minutes of the works running
            w.factory.step(0.1)
            tiles.add((cart.x, cart.z))
        seen["cart_tiles"] = len(tiles)
        seen["made"] = dict(w.factory.made)
        crate = next(q for q in w.factory.pieces if q.kind == "crate")
        seen["crate_bars"] = crate.store.get("copper_bar", 0)
        seen["goal"] = activities.goal_met(game)
        bars = p.pack.count("copper_bar")
        got = works_mod.take_all(game, crate)
        seen["took"] = got.get("copper_bar", 0) and p.pack.count("copper_bar") == bars + got["copper_bar"]
        activities.give(game, "copper_ore", 2)
        seen["furnace"].piece.inbox.pop("copper_ore", None)     # the cart keeps it full of ore: make room
        seen["put"] = works_mod.put_in(game, seen["furnace"].piece).get("copper_ore", 0)
        seen["errors"] = list(game.scripts.errors)

    def after(view, g):
        seen["end"] = g["game"].state

    play("works", 150, {22: [start], 32: [ride], 60: [mid], 120: [done], 146: [after]},
         {30: shot("maker_works_build.png"), 58: shot("maker_works_ride.png"), 70: shot("maker_works.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print({k: v for k, v in seen.items() if k not in ("furnace", "carts")})
    check("works: plays in the yard", seen.get("state") == "play", seen)
    k = seen.get("kinds", {})
    check("works: three drills, a furnace, a crate and belts", (k.get("drill"), k.get("furnace"), k.get("crate"),
                                                                k.get("belt")) == (3, 1, 1, 6), k)
    check("works: machines are entities", seen.get("machines") == 5, seen)
    check("works: belts run natively", seen.get("native"), seen)
    check("works: a track with a corner and a cart", seen.get("rails") == 8 and seen.get("corner") == "corner"
          and len(seen.get("carts", [])) == 1, seen)
    check("works: getting in a cart sets it off", seen.get("aboard"), seen)
    check("works: riding along with it", seen.get("rode", 0) > 1.0 and seen.get("with_cart"), seen)
    check("works: USE gets out", seen.get("off"), seen)
    check("works: the cart shuttles along its track", seen.get("cart_tiles", 0) >= 8, seen)
    check("works: the drills stand on copper and coal", seen.get("ore") == ["coal_seam", "copper_vein",
                                                                          "copper_vein"], seen)
    check("works: the rocks under them are covered", seen.get("covered"), seen)
    check("works: the builder lays belt where you face, for a stone",
          seen.get("target") and seen.get("built") and seen.get("paid") == 1, seen)
    check("works: taking up a piece gives its cost back", seen.get("crate") and seen.get("unbuilt"), seen)
    check("works: belts carry you", 0.3 < seen.get("carried", 0) < 1.5, seen.get("carried"))
    check("works: the linked line makes copper bars", seen.get("made", {}).get("copper_bar", 0) >= 6, seen)
    check("works: bars reach the crate", seen.get("crate_bars", 0) >= 3, seen)
    check("works: the order is met", seen.get("goal") and seen.get("end") == "won", seen)
    check("works: taking bars from the crate", seen.get("took"), seen)
    check("works: putting ore in the furnace", seen.get("put", 0) >= 1, seen)
    check("works: the yard is drawn", busy(shot("maker_works.png")) > 10)
    check("works: no script errors", not seen.get("errors"), seen.get("errors"))


def test_claim():
    """A block world: the player digs and mines its blocks, and drills stand on its ore seams."""
    seen = {}

    def start(view, g):
        from andopy_gui.maker import activities, digging
        from procibattle import factory as F
        game = g["game"]
        lv, w, p, dg = game.level, game.works, game.player, game.digging
        world = lv.voxels
        seen["state"] = game.state
        seen["digging"] = dg is not None
        seen["veins"] = int((world.ids == world.blocks.id("copper_ore")).sum())
        ore = digging.deposits(world)
        seen["seams"] = sorted(set(ore.values()))
        seen["drill_ore"] = sorted(set(w.factory.deposits.values()))
        activities.ready(game)
        # mine a copper seam block: stand two tiles south of it, facing it
        x, z = next(t for t, s in sorted(ore.items()) if s == "copper_vein" and
                    ore.get((t[0], t[1] + 1)) == "copper_vein" and ore.get((t[0], t[1] - 1)) == "copper_vein")
        top = world.top(x, z)
        f = lv.floor(np.array([x + 0.5, top + 0.5, z + 2.5], np.float32), 1.0)
        p.pos = f if f is not None else np.array([x + 0.5, top, z + 2.5], np.float32)
        p.yaw = 180.0
        h = dg.aim()
        seen["aim"] = h is not None and world.blocks[h.id].name
        seen["aim_cell"] = h is not None and tuple(h.block)
        node0 = lv.grid.node_at(x + 0.5, top, z + 0.5)
        y0 = None if node0 is None else float(lv.grid.node_y[node0])
        ore0 = p.pack.count("copper_ore")
        xp0 = p.skills.xp.get("mining", 0) if hasattr(p.skills, "xp") else None
        seen["used"] = dg.use()
        seen["job"] = p.job is not None and p.job["what"]
        seen["done"] = _work_through(game)
        bx, by, bz = h.block
        seen["gone"] = world.get(bx, by, bz) == 0
        seen["ore"] = p.pack.count("copper_ore") - ore0
        node1 = lv.grid.node_at(bx + 0.5, by, bz + 0.5)
        seen["floor"] = (y0, None if node1 is None else float(lv.grid.node_y[node1]))
        seen["still_ore"] = w.factory.deposits.get((bx, bz))
        seen["xp"] = (xp0, p.skills.xp.get("mining", 0) if xp0 is not None else None)
        # dig a soft block by hand: a grass top far from the seams
        gx, gz = next((i, k) for i in range(4, world.size[0] - 4) for k in range(4, world.size[2] - 4)
                      if world.block(i, world.top(i, k) - 1, k).name == "grass")
        stone0 = p.pack.count("stone")
        got = dg.dig(gx, world.top(gx, gz) - 1, gz)
        seen["bits"] = len(world.bits), world.bits.awake
        seen["grass"] = got == {}
        # stone with the pickaxe gives a stone
        sx, sz, sy = (int(v) for v in np.argwhere(world.ids == world.blocks.id("stone"))[0])
        dg.dig(sx, sy, sz)
        seen["stone"] = p.pack.count("stone") - stone0
        # bedrock won't budge
        seen["bedrock"] = dg.dig(x, 0, z) is None
        # a drill on another copper seam mines it
        cx, cz = next(t for t, s in sorted(ore.items()) if s == "copper_vein" and
                      ore.get((t[0] + 1, t[1])) == "copper_vein" and ore.get((t[0], t[1] + 1)) == "copper_vein"
                      and ore.get((t[0] + 1, t[1] + 1)) == "copper_vein" and (bx, bz) not in
                      ((t[0], t[1]), (t[0] + 1, t[1]), (t[0], t[1] + 1), (t[0] + 1, t[1] + 1)))
        drill = w.place("drill", cx, cz, F.NORTH)
        seen["drill"] = drill is not None
        if drill is not None:
            for _ in range(400):
                w.factory.step(0.1)
            seen["mined"] = len(drill.outbox)
            seen["guarded"] = dg.rule("copper_ore") is not None and dg.under_piece(cx, world.top(cx, cz) - 1, cz)
        seen["errors"] = game.scripts.errors

    def look(view, g):
        game = g["game"]
        seen["highlight"] = game.level.highlight

    play("claim", 60, {20: [start], 40: [look]}, {58: shot("maker_claim.png")})
    check("claim: plays on a voxel world with digging", seen.get("state") == "play" and seen.get("digging"), seen)
    check("claim: copper runs through the stone", seen.get("veins", 0) > 100, seen.get("veins"))
    check("claim: copper, coal and tin seams for drills",
          {"copper_vein", "coal_seam"} <= set(seen.get("seams", [])) and
          set(seen.get("seams", [])) <= set(seen.get("drill_ore", [])), seen)
    check("claim: the player aims at the seam", seen.get("aim") == "copper_ore", seen)
    check("claim: USE mines it stroke by stroke", seen.get("used") and str(seen.get("job")).startswith("Mining")
          and seen.get("done"), seen)
    check("claim: the block is gone and its ore in the pack", seen.get("gone") and seen.get("ore", 0) >= 1, seen)
    check("claim: the walk grid goes down into the hole",
          seen["floor"][1] is not None and seen["floor"][0] is not None and seen["floor"][1] < seen["floor"][0],
          seen.get("floor"))
    check("claim: the ore below is still a seam", seen.get("still_ore") == "copper_vein", seen)
    check("claim: what's dug up bursts", seen.get("bits", (0, 0))[0] > 200, seen.get("bits"))
    check("claim: grass digs up to nothing, stone gives stone", seen.get("grass") and seen.get("stone", 0) >= 1,
          seen)
    check("claim: bedrock won't budge", seen.get("bedrock"), seen)
    check("claim: a drill on a seam mines it", seen.get("drill") and seen.get("mined", 0) >= 2, seen)
    check("claim: no digging under a machine", seen.get("guarded"), seen)
    check("claim: the block in front is outlined", seen.get("highlight") is not None, seen)
    check("claim: the world is drawn", busy(shot("maker_claim.png")) > 20)
    check("claim: no script errors", not seen.get("errors"), seen.get("errors"))


PLAY2D = '''
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, rpg2d
p = project.new(os.path.join(%(work)r, "bramble"), preset="bramble")
view = gl.window(p.title)
ui = imgui.Renderer(view)
play = rpg2d.Play(p, view, ui, editor=True)
game = play.game
gl.run(view, play.frame)
'''


def _rpg_ready(view, g):
    game = g["game"]
    while not game.loader.run():
        pass
    game.art.wait(600)


def _rpg_fight(game):
    F = game.fight
    for _ in range(4000):
        if game.mode != "battle":
            return None
        if F["phase"] == "choose":
            game.act("attack", F["b"].targets(F["actor"], "attack")[0])
        elif F["phase"] == "end":
            result = F["b"].result
            game.end_battle()
            return result
        game.step_battle(0.5)


def test_rpg2d():
    """Bramblereach (the 2D RPG preset): its signpost, wolf pack, Old Wenna, the chest, and its script."""
    seen = {}

    def start(view, g):
        game = g["game"]
        seen["map"] = game.map.id
        seen["said"] = game.note
        game.encounters = False
        sign = next(o for o in game.map.objects if o.get("place") and o["kind"] == "prop")
        game.interact(*sign["footprint"][:2])
        seen["sign"] = game.note

    def pack(view, g):
        game = g["game"]
        n = next(n for n in game.map.npcs if n["name"] == "Wolf pack")
        for h in game.party:
            h.update(level=8, strength=h["strength"] * 3, health=h["health"] * 4, hp=h["health"] * 4)
        near = game.map.path(game.pos, n["cell"])
        if near and len(near) > 4:
            game.pos = list(near[-4])              # a few steps off
        game.go(*n["cell"])
        seen["going"] = bool(game.path) or game.mode == "battle"

    def fought(view, g):
        game = g["game"]
        seen["battle"] = game.mode == "battle" and game.fight["boss"]["name"] == "Wolf pack"
        game.art.wait(600)

    def won(view, g):
        game = g["game"]
        seen["result"] = _rpg_fight(game)
        seen["flag"] = game.flags.get("wolves")
        seen["gone"] = not any(n["name"] == "Wolf pack" for n in game.map.npcs)

    def town(view, g):
        game = g["game"]
        t = game.world.maps["town0"]
        game.enter(t, *t.start, "n")
        game.art.wait(600)
        wenna = next(n for n in t.npcs if n["name"] == "Old Wenna")
        bag, gold = dict(game.bag), game.gold
        game.talk(wenna)
        seen["talk"] = game.mode == "talk" and game.talking is wenna
        seen["gift"] = game.bag.get("health_potion", 0) == bag.get("health_potion", 0) + 1
        seen["thanked"] = game.flags.get("wenna_thanked") and game.gold == gold + 50 and game.bag.get("elixir")
        seen["met"] = game.flags.get("met_wenna")
        game.choose(game.talking["tree"]["start"]["options"][0])
        seen["next_line"] = game.node == "l1"
        game.close()
        chest = next(o for o in t.objects if o.get("place") and o["kind"] == "chest")
        gold = game.gold
        game.interact(*chest["footprint"][:2])
        seen["chest"] = game.gold == gold + 30 and chest["opened"]
        aldo = next(n for n in t.npcs if n["name"] == "Brother Aldo")
        game.talk(aldo)
        last = game.talking["tree"]["start"]["options"]
        game.choose(next(o for o in last if o.get("action") == "open_shop"))
        seen["shop"] = game.mode == "shop" and len(aldo["shop"]) == 3

    def stop(view, g):
        g["game"].close()
        g["game"].stop()

    r = harness.run(program("play_rpg2d.py", PLAY2D % {"work": WORK}), frames=130, size=(900, 540),
                    save={8: shot("rpg2d.png"), 46: shot("rpg2d_fight.png"), 90: shot("rpg2d_town.png")},
                    script={2: [_rpg_ready], 6: [start], 12: [pack], 44: [fought], 60: [won], 70: [town],
                            120: [stop]})
    check("rpg2d: plays until stopped", 120 <= r.frames < 130, r.frames)
    check("rpg2d: starts on the overworld with its intro", seen.get("map") == "overworld"
          and "Bramblereach" in (seen.get("said") or ""), seen)
    check("rpg2d: a placed sign reads", "wolves" in (seen.get("sign") or ""), seen)
    check("rpg2d: a placed fight is walked up to", seen.get("going") and seen.get("battle"), seen)
    check("rpg2d: and won, setting its flag", seen.get("result") == "won" and seen.get("flag")
          and seen.get("gone"), seen)
    check("rpg2d: placed people talk, line by line", seen.get("talk") and seen.get("next_line"), seen)
    check("rpg2d: and give what they give, once, and set flags", seen.get("gift") and seen.get("met"), seen)
    check("rpg2d: the preset's script rewards the wolves", seen.get("thanked"), seen)
    check("rpg2d: a placed chest opens", seen.get("chest"), seen)
    check("rpg2d: a placed seller's wares", seen.get("shop"), seen)
    for name in ("rpg2d.png", "rpg2d_fight.png", "rpg2d_town.png"):
        check(f"rpg2d: {name} is drawn", busy(shot(name)) > 10)


def test_editor_rpg2d():
    games = os.path.join(WORK, "games_rpg")
    seen = {}

    def start(view, g):
        g["app"].open("bramble", "bramble")

    def design(view, g):
        from andopy_gui import touch
        ed = g["app"].editor
        d = ed.rpg
        seen["designer"] = d is not None and ed.tab in ("Game", "World", "Places")
        d.show("town0")
        d.ensure_world()
        f = ed.frame_
        d.fit(f)
        d.art.ground(d.map)
        for o in d.map.objects:
            d.art.object(o)
        d.art.wait(600)
        n = len(d.st["places"])
        d.adding = "person"
        x, y = d.to_screen(f, 10.5, 24.5)
        t = touch.Finger(5, x, y, 0.0)
        ed._down(t)
        t.down = False
        ed._up(t)
        p = d.place()
        seen["added"] = len(d.st["places"]) == n + 1 and p["map"] == "town0" and p["cell"] == [10, 24]
        seen["selected"] = d.sel == p["id"] and ed.tab == "Places"
        t = touch.Finger(6, x, y, 0.0)
        ed._down(t)
        seen["grabbed"] = d.drag == 6
        tx, ty = d.to_screen(f, 12.5, 24.5)
        t._px, t._py, t.x, t.y = t.x, t.y, tx, ty
        ed._move(t)
        t.down = False
        ed._up(t)
        seen["moved"] = p["cell"] == [12, 24]
        p["name"], p["props"]["lines"] = "Tester Tam", ["Hello from the editor."]
        zoom = d.zoom
        d.wheel(2)
        seen["zoom"] = d.zoom > zoom
        wenna = next(q for q in d.st["places"] if q["name"] == "Old Wenna")
        x, y = d.to_screen(f, wenna["cell"][0] + 0.5, wenna["cell"][1] + 0.5)
        seen["pick"] = d.pick(f, x, y) == wenna["id"]

    def play(view, g):
        ed = g["app"].editor
        ed.play(0, here=True)
        seen["playing"] = ed.game is not None and not ed.region.enabled

    def playing(view, g):
        ed = g["app"].editor
        game = ed.game.game
        while not game.loader.run():
            pass
        game.art.wait(600)
        seen["here"] = game.map.id == "town0"
        seen["tam"] = any(n["name"] == "Tester Tam" and n["cell"] == [12, 24] for n in game.map.npcs)

    def stop(view, g):
        ed = g["app"].editor
        ed.game.game.stop()

    def back(view, g):
        ed = g["app"].editor
        seen["back"] = ed.game is None and ed.region.enabled
        q = proj.load(ed.project.folder)
        seen["saved"] = any(p["name"] == "Tester Tam" for p in q.data["rpg2d"]["places"])

    harness.run(program("edit_rpg.py", EDIT % {"games": games}), frames=110, size=(1000, 620),
                save={30: shot("maker_rpg2d.png"), 90: shot("maker_rpg2d_play.png")},
                script={5: [start], 20: [design], 60: [play], 70: [playing], 100: [stop], 104: [back]})
    check("editor rpg2d: a 2D RPG opens in the designer", seen.get("designer"), seen)
    check("editor rpg2d: a tap adds the armed kind", seen.get("added") and seen.get("selected"), seen)
    check("editor rpg2d: a drag moves a place", seen.get("grabbed") and seen.get("moved"), seen)
    check("editor rpg2d: the wheel zooms, a tap picks", seen.get("zoom") and seen.get("pick"), seen)
    check("editor rpg2d: play here", seen.get("playing") and seen.get("here"), seen)
    check("editor rpg2d: places made in the editor are in the game", seen.get("tam"), seen)
    check("editor rpg2d: stop comes back, and play saved", seen.get("back") and seen.get("saved"), seen)
    check("editor rpg2d: draws the map", busy_view(shot("maker_rpg2d.png"), 420) > 15)
    check("editor rpg2d: draws the game", busy(shot("maker_rpg2d_play.png")) > 10)

ARM = """from procibattle.made import Made, pack, shape_lathe, show, cut
import numpy as np


def build():
    m = Made("arm", {"tan": ("composite", (0.9, 0.4, 0.2))}, smooth=40)
    m.part("low")
    m.part("high", at=(0, 0.5, 0), parent="low")
    p, faces = shape_lathe([(0.1, k / 8) for k in range(9)], 12)
    w = np.clip((p[:, 1] - 0.3) / 0.4, 0, 1)
    m.skin(pack(p, cut(p, faces), None, np.tile([0, 1], (len(p), 1)), w), ["low", "high"], "tan")
    m.clip("bend", {"high": [(0, None, (0, 0, 90)), (10, None, (0, 0, 90))]}, length=10)
    return m


if __name__ == "__main__":
    show(build)
"""

VIEW = """
from andopy_gui import bringin, gl, imgui
view = gl.window("Model")
app = bringin.Viewer(bringin.load(%r), view, imgui.Renderer(view))
app.spin, app.cam.yaw, app.cam.pitch = False, 0.0, 0.0
gl.run(view, app.frame)
"""


def a_model(path, aid="creatures/humanoid"):
    """One of our own, as another program's file."""
    from procibattle import gltf, registry, texgen
    a = registry.get(aid)
    m = a.build(None, 1)
    gltf.export(m, path, texture_png=pngio.encode_png(texgen.atlas_image(tile=32, layout=m.meta["atlas"])),
                skinned=True, clips=a.clips(None, 1))
    return path


def test_brought_in_viewer():
    path = os.path.join(WORK, "arm.py")
    with open(path, "w") as f:
        f.write(ARM)
    seen = {}

    def bend(view, g):
        seen["clips"] = sorted(g["app"].rig.clips)
        g["app"].clip = "bend"

    harness.run(program("view_arm.py", VIEW % path), frames=14, size=(800, 600), script={8: [bend]},
                save={6: shot("brought_straight.png"), 12: shot("brought_bent.png")})

    def tan(name):
        """Where the arm is in the picture, right of the panel: (rows it's in, columns it's in)."""
        a = np.asarray(pngio.read_png(shot(name)), dtype=float)[..., :3]
        on = (a[..., 0] > a[..., 2] * 1.6) & (a[..., 0] > 70)
        on[:, :250] = on[:100] = False                # (the panel; what an earlier test's awards still say)
        return on.any(1).sum(), on.any(0).sum()

    straight, bent = tan("brought_straight.png"), tan("brought_bent.png")
    check("brought in: the viewer has its clips", {"idle", "bend"} <= set(seen.get("clips", ())), seen)
    check("brought in: a straight arm is tall", straight[0] > 3 * straight[1] > 30, straight)
    check("brought in: a soft skin bends with its bones", bent[0] < 0.8 * straight[0] and bent[1] > 2 * straight[1],
          (straight, bent))


def test_brought_in():
    games = os.path.join(WORK, "brought")
    folder = os.path.join(games, "crypt")
    p = proj.new(folder, preset="crypt")
    os.makedirs(p.path("models"))
    a_model(p.path("models", "Stranger.glb"))
    with open(p.path("models", "arm.py"), "w") as f:
        f.write(ARM)
    with open(p.path("models", "broken.py"), "w") as f:
        f.write("def build(:\n")
    seen, spec = {}, {}

    def start(view, g):
        from andopy_gui import imgui
        g["app"].open("crypt")
        ed = g["app"].editor
        seen["wrong"] = [n for n, _ in ed.project.model_errors]
        panel = ed.panel

        def both(f):
            panel(f)
            imgui.set_next_window_pos((400, 20))
            imgui.begin("Bring", None, imgui.WindowFlags_.always_auto_resize)
            imgui.set_next_item_open(True)
            ed.bring_fields(spec)
            imgui.end()
        ed.panel = both

    def bring(view, g):
        ed = g["app"].editor
        seen["files"] = ed.bring_files()
        ed.bring.update(path="nothing.glb")
        ed.bring_in(spec)
        seen["missing"] = ed.bring["report"]
        ed.bring.update(path="Stranger.glb", height=2.0)
        ed.bring_in(spec)
        seen["report"], seen["spec"] = ed.bring["report"], dict(spec)
        # and what was made by hand, in the hub's workshop
        from andopy_gui import pieces
        from procibattle import clay
        os.environ[pieces.FOLDER] = os.path.join(games, "pieces")
        mug = clay.Piece("blue mug", {"blue": ("paint", (0.1, 0.2, 0.7))})
        mug.part("body").can((0, 0.05, 0), (0.04, 0.04, 0.10), "blue")
        pieces.Shelf().keep(mug)
        own = {}
        ed.bring["pieces"] = proj.pieces()
        ed.bring_piece("blue mug", own)
        seen["own"] = ed.bring["pieces"], own.get("asset"), os.path.exists(ed.project.path("models", "blue_mug.py"))
        del os.environ[pieces.FOLDER]

    def place(view, g):
        ed = g["app"].editor
        seen["built"] = ed.level is not None
        e = ed.spec["entities"][0]
        lv = ed.spec
        foe = ed.project.add_entity(lv, "enemy", list(e["pos"]), anchor=e.get("anchor", ""))
        foe["model"] = dict(spec)
        arm = ed.project.add_entity(lv, "prop", list(e["pos"]), anchor=e.get("anchor", ""))
        arm["model"] = {"asset": "mine/arm", "variant": None, "seed": 0}
        seen["ids"] = foe["id"], arm["id"]

    def playing(view, g):
        g["app"].editor.play(0)

    def look(view, g):
        game = g["app"].editor.game
        seen["state"] = game.state
        got = {e.spec["id"]: e for e in game.entities if getattr(e, "spec", None)}
        foe, arm = (got.get(k) for k in seen["ids"])
        if foe is None or arm is None:
            return
        for e in game.entities:
            if e.kind == "enemy":
                e.aggro = 0.0
        start = game.player.pos = next(e for e in game.entities if e.kind == "chest").pos + 0
        for e, side in ((foe, 0.5), (arm, -0.5)):
            e.pos = start + np.array([side, 0, -2.5], dtype=np.float32)
        game.player.yaw, game.player.pitch = 180.0, 0.0
        game.mode.hands = None
        seen["rig"] = foe.rig if hasattr(foe, "rig") else game.models.get(foe.spec["model"], animated=True)

    def after(view, g):
        game = g["app"].editor.game
        seen["errors"] = list(game.scripts.errors)
        game.running = False

    harness.run(program("edit_brought.py", EDIT % {"games": games}), frames=150, size=(1000, 620),
                save={30: shot("maker_bring.png"), 130: shot("maker_brought.png")},
                script={5: [start], 15: [bring], 80: [place], 84: [playing], 110: [look], 140: [after]})
    check("brought in: what the player's made by hand", seen.get("own") == (["blue mug"], "mine/blue_mug", True), seen)
    check("brought in: a models/*.py that's wrong is told, and the rest work", seen.get("wrong") == ["broken.py"], seen)
    check("brought in: files in models/ are offered", seen.get("files") == ["Stranger.glb"], seen)
    check("brought in: a file that isn't there is said", "nothing.glb" in seen.get("missing", ""), seen)
    check("brought in: a .glb becomes the project's own", seen.get("spec", {}).get("asset") == "mine/stranger"
          and os.path.exists(p.path("models", "stranger.py")) and "nearness" in seen.get("report", ""), seen)
    check("brought in: it plays", seen.get("state") == "play" and seen.get("errors") == [], seen)
    check("brought in: with its clips", {"walk", "attack"} <= set(getattr(seen.get("rig"), "clips", ())), seen)
    a = np.asarray(pngio.read_png(shot("maker_brought.png")), dtype=float)[250:, 250:640]
    tan = int(((a[..., 0] > a[..., 2] * 2.5) & (a[..., 0] > a[..., 1] * 1.6) & (a[..., 0] > 40)).sum())
    check("brought in: a soft one is seen in the game", tan > 300, tan)
    out = os.path.join(WORK, "export_brought")
    export.standalone(proj.load(folder), out)
    check("brought in: an exported game takes them along",
          {"arm.py", "stranger.py"} <= set(os.listdir(os.path.join(out, "models"))), os.listdir(out))
    from procibattle import registry
    q = proj.load(out)
    check("brought in: and has them", procgen.build("mine/stranger").parts and [n for n, _ in q.model_errors]
          == ["broken.py"])
    proj.load(proj.new(os.path.join(WORK, "unbrought"), preset="crypt").folder)
    check("brought in: another project hasn't", not [a for a in registry.assets() if a.kit == "mine"])


def test_export():
    p = proj.new(os.path.join(WORK, "exported"), preset="crypt")
    out = os.path.join(WORK, "export_game")
    export.standalone(p, out)
    check("export: a standalone game", sorted(os.listdir(out)) == ["game.json", "main.py", "scripts"]
          and os.path.exists(os.path.join(out, "scripts", "crypt.py")))
    check("export: it loads", proj.load(out).title == p.title)
    gen = export.levels(p, os.path.join(WORK, "export_godot"), "godot", only=[0])
    try:
        while True:
            next(gen)
    except StopIteration as s:
        folders = s.value
    files = set(os.listdir(folders[0])) if folders else set()
    check("export: a level for Godot", {"level.glb", "level.json", "level.tscn", "maker_entities.json"} <= files,
          files)
    v = proj.Project(presets.frontier())
    v.levels[0]["generator"]["params"]["size"] = "small"
    gen = export.levels(v, os.path.join(WORK, "export_voxel"), "gltf", only=[0])
    try:
        while True:
            next(gen)
    except StopIteration as s:
        folders = s.value
    files = set(os.listdir(folders[0])) if folders else set()
    check("export: a voxel world", {"world.npz", "level.json", "maker_entities.json"} <= files, files)


def test_example():
    os.environ["ANDOPY_WORKSPACE"] = os.path.join(WORK, "workspace")
    r = harness.run("game_maker.py", frames=6, size=(800, 500), save={5: shot("maker_example.png")})
    check("example: game_maker.py opens the chooser", r.frames == 6 and busy(shot("maker_example.png")) > 5)


MAP2D = '''
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, runtime
p = project.new(os.path.join(%(work)r, "map2d"), preset="works")
p.data["factory"]["view"] = "2d"
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = runtime.Game(p, view, ui, editor=True)
gl.run(view, game.frame)
'''


def test_works_map():
    seen = {}

    def start(view, g):
        game = g["game"]
        m = game.map2d
        seen["state"], seen["on"] = game.state, m.on
        seen["look_off"] = not game.mode.look.enabled
        seen["ready"] = m.sheets.wait(900)

    def build(view, g):
        from procibattle import factory as F
        game = g["game"]
        m, w, p = game.map2d, game.works, game.player
        seen["sheets"] = m.sheets.progress
        seen["failed"] = list(m.sheets.failed)
        seen["ground"] = sum(1 for v in m.ground.values() if v is not None)
        # build a belt facing east by tapping a free tile two to the player's south-west
        x, z = (int(v) for v in (float(p.pos[0]) - 2, float(p.pos[2]) - 2))
        while w.factory.at(x, z) is not None:
            x -= 1
        w.building, w.choice, w.turn = True, "belt", F.EAST
        stone = p.pack.count("stone")
        m.tap(*m.to_screen(x + 0.5, z + 0.5))
        q = w.factory.at(x, z)
        seen["built"] = q is not None and q.kind == "belt" and q.dir == F.EAST and \
            p.pack.count("stone") == stone - 1
        m.tap(*m.to_screen(x + 0.5, z + 0.5))          # a tap on it picks it, and Take up takes it away
        seen["unbuilt"] = w.unbuild() == "belt" and w.factory.at(x, z) is None
        w.building, w.aim = False, None
        furnace = next(q for q in w.factory.pieces if q.kind == "furnace")
        m.tap(*m.to_screen(*furnace.centre()))         # from anywhere: its window
        seen["menu"] = w.menu is not None and w.menu.piece is furnace
        w.menu = None
        seen["from"] = p.pos.copy()
        m.tap(*m.to_screen(float(p.pos[0]) + 0.2, float(p.pos[2]) + 3.0))    # walk there (down the map)
        seen["goal"] = m.goal is not None
        for _ in range(300):                           # let the works run, so belts carry ore
            w.factory.step(0.1)

    def walked(view, g):
        game = g["game"]
        seen["walked"] = float(game.player.pos[2]) - float(seen["from"][2])
        game.map2d.zoom = 0.8

    def three(view, g):
        game = g["game"]
        game.map2d.set(False)
        seen["off"] = not game.map2d.on and game.mode.look.enabled

    r = harness.run(program("play_map2d.py", MAP2D % {"work": WORK}), frames=70, size=(800, 500),
                    script={22: [start], 26: [build], 40: [walked], 60: [three]},
                    save={50: shot("maker_map2d.png"), 66: shot("maker_map2d_3d.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("map2d: ran", r.frames == 70)
    check("map2d: a level set to 2D starts on the map", seen.get("state") == "play" and seen.get("on"), seen)
    check("map2d: the map takes the right thumb's drag", seen.get("look_off"), seen)
    check("map2d: every sheet drawn", seen.get("ready") and not seen.get("failed")
          and seen.get("sheets", (0, 1))[0] >= 6, seen)
    check("map2d: the floor is mapped", seen.get("ground", 0) > 200, seen)
    check("map2d: a tap builds the chosen piece, facing the way Turn set", seen.get("built"), seen)
    check("map2d: Take up takes away the tapped piece", seen.get("unbuilt"), seen)
    check("map2d: a tap on a machine opens it from afar", seen.get("menu"), seen)
    check("map2d: a tap on the ground walks there", seen.get("goal") and 1.5 < seen.get("walked", 0) < 3.5, seen)
    check("map2d: M goes back to 3D", seen.get("off"), seen)
    img = np.asarray(pngio.read_png(shot("maker_map2d.png")), dtype=float)[..., :3]
    check("map2d: the map is drawn", float(img.std()) > 10)
    check("map2d: and 3D again", busy(shot("maker_map2d_3d.png")) > 10)


# --------------------------------------------------------------------------- ships: shipyards and the Ships tab

SHIPS = """
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, runtime, ships
p = project.new(os.path.join(%(work)r, "ships"), preset="crypt")
st = ships.settings(p.data)
ships.add_design(st, "scout", name="Wren")
ships.add_design(st, "frigate", name="Bulwark")
st.update(player="Wren", unlocked=["thruster", "blaster", "fusion", "deflector", "plating", "sensor", "wings"],
          max_tier=2)
lv = p.levels[0]
lv["encounters"]["on"] = False
yard = p.add_entity(lv, "shipyard", [3.0, 0.0, 0.0], name="Dock Seven")
yard["anchor"] = "start"
yard["scale"] = 0.3
plan = p.add_entity(lv, "pickup", [0.0, 0.0, 0.0], name="Blueprint", gold=0, part="railgun")
plan["anchor"] = "start"
p.save()
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = runtime.Game(p, view, ui, editor=True)
gl.run(view, game.frame)
"""


def test_shipyard():
    seen = {}

    def start(view, g):
        game = g["game"]
        h = game.ships
        seen["state"] = game.state
        seen["ship"] = (h.ship or {}).get("name")
        seen["blueprint"] = h.parts is not None and "railgun_s1" in h.parts and "lance_s1" not in h.parts
        game.player.gold = 40000
        yard = next(e for e in game.entities if e.kind == "shipyard")
        game.player.pos = yard.pos + np.array([1.0, 0.0, 0.0], dtype=np.float32)
        game.use()
        seen["menu"] = h.yard is yard and h.busy

    def refit(view, g):
        game = g["game"]
        yard = game.ships.refit()
        seen["rules"] = yard.rules.allows("railgun_s1") and not yard.rules.allows("missiles_s1") \
            and not yard.rules.allows("thruster_s3")
        seen["locked"] = not yard.fit("missiles_s1", "weapon1")
        seen["fitted"] = yard.fit("railgun_s1", "weapon1") and yard.fit("thruster_s2", "engine1")
        seen["cost"] = yard.cost()
        seen["waits"] = game.time

    def bought(view, g):
        game = g["game"]
        seen["waited"] = game.time == seen.get("waits")
        game.ships.designer.finish(True)
        h = game.ships
        seen["refitted"] = h.designer is None and h.ship["parts"]["weapon1"] == "railgun_s1" and \
            game.player.gold == 40000 - seen["cost"]
        gold, worth = game.player.gold, h.worth()
        from procibattle import shipyard as sy
        frigate = next(d for d in game.project.data["ships"]["designs"] if d["name"] == "Bulwark")
        seen["bought"] = h.buy(frigate) and h.ship["class"] == "frigate" and \
            game.player.gold == gold - (sy.price(frigate) - worth)
        game.player.gold = 10
        seen["broke"] = not h.buy(frigate)

    def escape(view, g):
        game = g["game"]
        seen["still_open"] = game.ships.yard is not None
        game.keys.tapped.add("escape")

    def closed(view, g):
        game = g["game"]
        seen["closed"] = game.ships.yard is None and game.running
        seen["errors"] = game.scripts.errors

    r = harness.run(program("play_ships.py", SHIPS % {"work": WORK}), frames=90, size=(900, 560),
                    script={30: [start], 40: [refit], 55: [bought], 75: [escape], 80: [closed]},
                    save={36: shot("maker_shipyard.png"), 50: shot("maker_refit.png"),
                          70: shot("maker_shipyard2.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("ships: ran", r.frames == 90)
    check("ships: the player starts in the game's ship", seen.get("state") == "play" and seen.get("ship") == "Wren",
          seen)
    check("ships: a blueprint unlocks its family", seen.get("blueprint"), seen)
    check("ships: USE on a shipyard opens its menu", seen.get("menu"), seen)
    check("ships: a refit allows only unlocked parts up to the best tier", seen.get("rules") and seen.get("locked"),
          seen)
    check("ships: the refit fits parts and costs gold", seen.get("fitted") and seen.get("cost", 0) > 0
          and seen.get("refitted"), seen)
    check("ships: the game waits during a refit", seen.get("waited"), seen)
    check("ships: a ship is bought in part exchange, not without the gold", seen.get("bought") and seen.get("broke"),
          seen)
    check("ships: Esc closes the menu, not the game", seen.get("still_open") and seen.get("closed"), seen)
    check("ships: no script errors", not seen.get("errors"), seen.get("errors"))
    check("ships: the menu is drawn", busy(shot("maker_shipyard.png")) > 10)
    check("ships: the designer is drawn for a refit", busy_view(shot("maker_refit.png"), 400) > 8)


def test_editor_ships():
    games = os.path.join(WORK, "games_ships")
    seen = {}

    def start(view, g):
        g["app"].open("crypt", "crypt")

    def tab(view, g):
        ed = g["app"].editor
        ed.tab = "Ships"
        d = ed.add_ship("gunship")
        ed.add_ship("fighter", "voxel")
        st = ed.project.data["ships"]
        seen["added"] = len(st["designs"]) == 2 and st["player"] == d["name"] and \
            st["designs"][1].get("mode") == "voxel"
        e = ed.project.add_entity(ed.spec, "shipyard", [0.0, 0.0, 0.0])
        e["props"]["sells"] = [st["designs"][1]["name"]]
        seen["yard"] = e

    def edit(view, g):
        ed = g["app"].editor
        seen["tab_shown"] = ed.tab == "Ships"
        yard = ed.edit_ship(0)
        seen["open"] = ed.ship_designer is yard and yard.rules.allows("lance_m3")

    def done(view, g):
        from procibattle import shipyard as sy
        ed = g["app"].editor
        yard = ed.ship_designer
        sid = next(s["id"] for s in sy.slots(yard.design()) if s["type"] == "armour")
        seen["fit"] = yard.fit("plating_s3", sid)
        yard.d["name"] = "Hammer"
        yard.finish(True)
        st = ed.project.data["ships"]
        d = st["designs"][0]
        seen["edited"] = ed.ship_designer is None and d["parts"][sid] == "plating_s3" and d["name"] == "Hammer" \
            and st["player"] == "Hammer"
        old = st["designs"][1]["name"]
        seen["renamed"] = ed.rename_ship(st["designs"][1], "Moth") and seen["yard"]["props"]["sells"] == ["Moth"] \
            and not ed.rename_ship(st["designs"][1], "Hammer") and old != "Moth"
        ed.delete_ship(1)
        seen["deleted"] = len(st["designs"]) == 1 and seen["yard"]["props"]["sells"] == []
        ed.save()
        seen["saved"] = proj.load(ed.project.folder).data["ships"]["designs"][0]["name"] == "Hammer"

    def back(view, g):
        ed = g["app"].editor
        seen["region"] = ed.region.enabled and not any(r.name == "shipyard-view" for r in ed.pad._regions)

    harness.run(program("edit_ships.py", EDIT % {"games": games}), frames=120, size=(1100, 640),
                script={5: [start], 60: [tab], 70: [edit], 95: [done], 110: [back]},
                save={66: shot("maker_ships_tab.png"), 90: shot("maker_ship_edit.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor ships: new ships, the first is the player's", seen.get("added"), seen)
    check("editor ships: the Ships tab shows", seen.get("tab_shown"), seen)
    check("editor ships: Edit opens the designer with every part", seen.get("open"), seen)
    check("editor ships: Done puts the design back", seen.get("fit") and seen.get("edited"), seen)
    check("editor ships: renames follow to shipyards and stay unique", seen.get("renamed"), seen)
    check("editor ships: delete takes it off shipyards", seen.get("deleted"), seen)
    check("editor ships: saved", seen.get("saved"), seen)
    check("editor ships: the designer's touches end with it", seen.get("region"), seen)
    check("editor ships: the designer is drawn", busy_view(shot("maker_ship_edit.png"), 420) > 8)


# --------------------------------------------------------------------------- space games

PLAYSPACE = '''
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, space_play
p = project.new(os.path.join(%(work)r, "hollowstar"), preset="hollowstar")
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = space_play.Flight(p, view, ui, editor=True)
gl.run(view, game.frame)
'''


def _space_ready(game):
    """Builds the system now (the loading screen would take a few frames)."""
    if game.state == "loading":
        while not game.loader.run():
            pass
        game._enter(game.loader.result)


def test_space():
    """Hollowstar Run (the space preset): pirates, bounties, mining, docking, refits, jumps, death and respawn."""
    seen = {}

    def start(view, g):
        game = g["game"]
        _space_ready(game)
        seen["state"], seen["index"] = game.state, game.index
        seen["ship"] = game.ships.ship.get("name")
        seen["intro"] = "Hollowstar" in game.msg or game.flags.get("kills") == 0
        seen["parts"] = sorted(game.ships.parts or [])[:3]
        foes = game.pirates()
        seen["pirate"] = len(foes)
        gold = game.player.gold
        worth = foes[0].worth
        foes[0].hurt(1e9, game.craft)
        seen["kill"] = game.player.gold >= gold + worth and game.flags.get("kills") == 1
        for _ in range(2):
            game.spawn_pirate("fighter").hurt(1e9, game.craft)
        seen["bounty"] = game.flags.get("kills") == 3 and game.player.gold >= gold + worth * 3 + 300
        rock = game.rocks[0]
        game._broke(rock)
        seen["ore"] = game.craft.cargo
        seen["rock_gone"] = all(x is not rock for x in game.rocks)

    def shielded(view, g):  # a shot on the ship's shield: the oval shows where it struck, in blue flame
        game = g["game"]
        c = game.craft
        foe = game.spawn_pirate("fighter")
        foe.pos = c.pos + c.forward() * 60.0
        hull, sh = c.hull, c.shield
        c.hurt(sh * 0.5, foe)
        b = getattr(c, "bubble", None)
        seen["shield_took"] = c.hull == hull and c.shield < sh
        seen["shield_seen"] = b is not None and b.hits and b.hits[0][0][2] > 0.5 and c in game.struck
        seen["shield_flare"] = any(fx["sheet"] is g["procgen"].effect("shield_flare") for fx in game.fx.live) \
            if "procgen" in g else bool(game.fx.live)
        foe.hurt(1e9, c)

    def dock(view, g):
        game = g["game"]
        c = game.craft
        mine = next(t for t in game.stations if t.role == "mining")
        c.pos = mine.pos + np.array([0.0, 0.0, -(mine.size + 40.0)], dtype=np.float32)
        seen["usable"] = game.usable() is mine
        game.use()
        seen["docked"] = game.docked is mine and game.respawn == (0, mine.name)
        c.hull = c.max_hull - 50
        gold = game.player.gold
        game.repair()
        seen["repaired"] = c.hull == c.max_hull and game.player.gold == gold - 100
        gold, ore, price = game.player.gold, c.cargo, game.ore_price()
        game.sell_ore()
        seen["sold"] = c.cargo == 0 and price == 60 and game.player.gold == gold + ore * price

    def refit(view, g):
        game = g["game"]
        game.player.gold = 40000
        yard = game.ships.refit()
        seen["refit_rules"] = yard.rules.allows("blaster_s2") and not yard.rules.allows("blaster_s3")
        seen["fitted"] = yard.fit("blaster_s2", "weapon1")
        seen["cost"] = yard.cost()
        seen["paused"] = game.time

    def refitted(view, g):
        game = g["game"]
        seen["waited"] = game.time == seen.get("paused")
        game.ships.designer.finish(True)
        seen["refitted"] = game.ships.ship["parts"]["weapon1"] == "blaster_s2" \
            and game.player.gold == 40000 - seen.get("cost", 0)

    def research(view, g):
        game = g["game"]
        seen["new_craft"] = game.craft.design["parts"]["weapon1"] == "blaster_s2"
        lab = next(t for t in game.stations if t.role == "research")
        game.undock()
        game.craft.pos = lab.pos + np.array([0.0, 0.0, -(lab.size + 40.0)], dtype=np.float32)
        game.use()
        offers = game.offers()
        seen["offers"] = len(offers)
        fam = offers[0] if offers else None
        seen["researched"] = fam is not None and game.research(fam) and game.ships.parts is not None \
            and any(p.startswith(fam) for p in game.ships.parts)
        bastion = next(d for d in game.project.data["ships"]["designs"] if d["name"] == "Bastion")
        seen["bought"] = game.ships.buy(bastion)

    def jump(view, g):
        game = g["game"]
        seen["frigate"] = game.craft.design["class"] == "frigate"
        game.undock()
        for p in game.pirates():
            p.hurt(1e9, game.craft)
        gate = next(t for t in game.gates if t.plan["to"] == 1)
        game.craft.pos = gate.pos * (1.0 - (gate.size + 60.0) / float(np.linalg.norm(gate.pos)))
        game.use()
        seen["jumping"] = game.state == "loading"

    def arrived(view, g):
        game = g["game"]
        _space_ready(game)
        seen["arrived"] = game.index == 1 and game.state == "play"
        back = next(t for t in game.gates if t.plan["to"] == 0)
        seen["by_gate"] = math.dist(game.craft.pos, back.pos) < back.size + 400
        seen["yard_here"] = any(t.role == "shipyard" for t in game.stations)
        game.map_open = True

    def lost(view, g):
        game = g["game"]
        game.map_open = False
        game.craft.hurt(1e9)
        seen["dead"] = game.state == "dead"

    def respawn(view, g):
        game = g["game"]
        game.respawn_now()
        _space_ready(game)
        seen["respawned"] = game.state == "play" and game.index == 0 and game.craft.alive \
            and game.craft.hull == game.craft.max_hull
        seen["errors"] = game.scripts.errors
        game.keys.tapped.add("escape")

    r = harness.run(program("play_space.py", PLAYSPACE % {"work": WORK}), frames=150, size=(960, 560),
                    script={3: [start], 12: [shielded], 20: [dock], 30: [refit], 40: [refitted], 50: [research],
                            60: [jump],
                            66: [arrived], 90: [lost], 110: [respawn]},
                    save={14: shot("space_shield.png"), 18: shot("space.png"), 25: shot("space_station.png"),
                          35: shot("space_refit.png"),
                          80: shot("space_map.png"), 100: shot("space_dead.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("space: plays until stopped", 110 <= r.frames < 150, r.frames)
    check("space: starts in the start system in the Tern", seen.get("state") == "play" and seen.get("index") == 0
          and seen.get("ship") == "Tern", seen)
    check("space: a pirate in the start system", seen.get("pirate", 0) >= 1, seen)
    check("space: kills pay, and the preset's script pays a bounty", seen.get("kill") and seen.get("bounty"), seen)
    check("space: shots spend the shield first and light its oval where they strike",
          seen.get("shield_took") and seen.get("shield_seen") and seen.get("shield_flare"), seen)
    check("space: a broken rock gives ore", seen.get("ore", 0) > 0 and seen.get("rock_gone"), seen)
    check("space: USE docks at a station near", seen.get("usable") and seen.get("docked"), seen)
    check("space: repairs cost, ore sells dearer at a mining station", seen.get("repaired") and seen.get("sold"),
          seen)
    check("space: a refit under the game's rules", seen.get("refit_rules") and seen.get("fitted")
          and seen.get("refitted"), seen)
    check("space: the game waits during a refit", seen.get("waited"), seen)
    check("space: the refitted ship flies", seen.get("new_craft"), seen)
    check("space: research stations sell blueprints", seen.get("offers", 0) > 0 and seen.get("researched"), seen)
    check("space: a ship bought flies", seen.get("bought") and seen.get("frigate"), seen)
    check("space: a gate jumps to its system, arriving by the gate back", seen.get("jumping")
          and seen.get("arrived") and seen.get("by_gate"), seen)
    check("space: a lost ship, and Try again at the last dock", seen.get("dead") and seen.get("respawned"), seen)
    check("space: no script errors", not seen.get("errors"), seen.get("errors"))
    for name in ("space.png", "space_station.png", "space_map.png", "space_dead.png"):
        check(f"space: {name} is drawn", busy(shot(name)) > 10)
    check("space: the designer is drawn for a refit", busy_view(shot("space_refit.png"), 400) > 8)


def _near(game, place, gap=40.0):
    """Puts the player's ship just outside place (a station or a planet), on its sunward side."""
    out = place.pos / max(1.0, float(np.linalg.norm(place.pos)))
    game.craft.pos = (place.pos - out * (place.size + gap)).astype(np.float32)
    game.craft.speed = 0.0


def test_space_trade():
    """Farhaul Traders (space with trade on): markets, missions, a battleboat, crime, canisters, a haven,
    turning pirate, and a lost ship's cargo and missions."""
    seen = {}

    def start(view, g):
        game = g["game"]
        _space_ready(game)
        t = game.trade
        seen["ship"] = (game.ships.ship.get("name"), game.craft.design["class"], game.craft.capacity)
        seen["worlds"] = sorted(w.name for w in game.worlds)
        seen["npcs"] = sorted({n.team for n in t.npcs})
        for p in game.pirates():
            p.alive = False
        meadow = next(w for w in game.worlds if w.name == "Meadowreach")
        _near(game, meadow)
        seen["usable"] = game.usable() is meadow
        game.use()
        seen["docked"] = game.docked is meadow
        m = t.here()
        seen["economy"] = m.economy if m else None
        gold, price = game.player.gold, m.price("food", "buy")
        seen["bought"] = t.buy("food", 20) == 20 and game.craft.hold.get("food") == 20
        seen["paid"] = gold - game.player.gold
        seen["price"] = price
        seen["dearer"] = m.price("food", "buy") > price
        gold = game.player.gold
        seen["sold"] = t.sell("food", 5) > 0 and game.player.gold > gold and game.craft.hold["food"] == 15
        seen["no_weapons"] = t.buy("weapons", 1) == 0
        board = t.board(meadow)
        seen["board"] = len(board)
        seen["board_again"] = t.board(meadow) is board
        job = {"id": "test#1", "kind": "courier", "from": "0:Meadowreach", "to": "0:Ironhollow",
               "to_name": "Ironhollow", "system": 0, "amount": 1, "reward": 500, "text": "Rush a parcel",
               "count": 0, "done": 0}
        seen["accepted"] = t.accept(job) and game.craft.hold.get("parcel#test#1") == 1
        seen["cargo"] = game.craft.cargo

    def deliver(view, g):
        game = g["game"]
        t = game.trade
        game.undock()
        iron = next(w for w in game.worlds if w.name == "Ironhollow")
        _near(game, iron)
        gold = game.player.gold
        game.use()
        seen["delivered"] = not t.missions and t.done == 1 and game.player.gold == gold + 500 \
            and "parcel#test#1" not in game.craft.hold
        brawler = next(d for d in game.project.data["ships"]["designs"] if d["name"] == "Brawler")
        game.player.gold = 30000
        seen["brawler"] = game.ships.buy(brawler)

    def crime(view, g):
        game = g["game"]
        t = game.trade
        c = game.craft
        seen["battleboat"] = (c.design["class"], c.hold.get("food"),
                              sum(1 for w in c.weapons if w.get("kind") == "turret"))
        game.undock()
        trader = next(n for n in t.npcs if n.team == "trader")
        police = next(n for n in t.npcs if n.team == "police")
        seen["lawful"] = not t.hostile(police, c) and t.hostile(c, trader) and t.hostile(police, game.spawn_pirate())
        t.shot(trader, c)
        trader.hurt(1e9, c)
        seen["wanted"] = t.wanted()
        seen["police_hostile"] = t.hostile(police, c)
        seen["canisters"] = len(t.canisters)
        seen["notoriety"] = t.notoriety
        c.pos = t.canisters[0]["pos"].copy() if t.canisters else c.pos
        c.speed = 0.0
        seen["hold0"] = c.cargo
        meadow = next(w for w in game.worlds if w.name == "Meadowreach")
        seen["refused"] = not t.can_dock(meadow)

    def scooped(view, g):
        game = g["game"]
        seen["scooped"] = game.craft.cargo > seen.get("hold0", 0)
        meadow = next(w for w in game.worlds if w.name == "Meadowreach")
        _near(game, meadow)
        game.use()
        seen["kept_out"] = game.docked is None
        game.goto(2, came_from=0)

    def haven(view, g):
        game = g["game"]
        _space_ready(game)
        t = game.trade
        for p in game.pirates():
            p.alive = False
        lantern = next(s for s in game.stations if s.name == "Black Lantern")
        seen["lantern_haven"] = t.place_of(lantern)["haven"]
        _near(game, lantern)
        t.stars[2] = 2                          # wanted here too: a haven still lets you in
        game.use()
        seen["haven_dock"] = game.docked is lantern
        seen["contraband"] = t.here().trades("weapons")
        cost = t.clear_cost()
        game.player.gold = 30000
        seen["cleared"] = cost > 0 and t.clear_record() and not t.wanted() and not t.stars \
            and game.player.gold == 30000 - cost
        seen["raids"] = sum(1 for m in t.board(lantern) if m["kind"] == "raid")
        t.notoriety = 3
        game.undock()
        p = game.spawn_pirate("fighter", near=game.craft.pos + np.array([150.0, 0.0, 0.0], dtype=np.float32))
        p.angry = False
        seen["friend"] = t.pirate_friend() and t.pirate_target(p, 1300.0) is not game.craft
        p.provoked = True
        seen["provoked"] = t.pirate_target(p, 1300.0) is not None
        p.alive = False
        t.missions.append({"id": "test#2", "kind": "delivery", "to": "0:Ironhollow", "amount": 10, "reward": 900,
                           "text": "Carry sealed cargo", "count": 0, "done": 0})
        game.craft.hold["sealed#test#2"] = 10
        game.craft.hurt(1e9)
        seen["dead"] = game.state == "dead"

    def respawn(view, g):
        game = g["game"]
        game.respawn_now()
        _space_ready(game)
        t = game.trade
        seen["respawned"] = game.state == "play" and game.craft.alive and game.craft.cargo == 0 and not t.missions
        seen["errors"] = game.scripts.errors
        game.keys.tapped.add("escape")

    r = harness.run(program("play_trade.py", PLAYSPACE.replace('"hollowstar"', '"farhaul"') % {"work": WORK}),
                    frames=130, size=(960, 560),
                    script={3: [start], 20: [deliver], 30: [crime], 40: [scooped], 50: [haven], 80: [respawn]},
                    save={12: shot("trade_market.png"), 25: shot("trade_yard.png"), 36: shot("trade_crime.png"),
                          60: shot("trade_haven.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("trade: plays until stopped", 80 <= r.frames < 130, r.frames)
    check("trade: starts in the Wren, a courier with a hold", seen.get("ship") == ("Wren", "courier", 120), seen)
    check("trade: two worlds to land on, traders and police", seen.get("worlds") == ["Ironhollow", "Meadowreach"]
          and seen.get("npcs") == ["police", "trader"], seen)
    check("trade: USE lands on a world", seen.get("usable") and seen.get("docked"), seen)
    check("trade: buying fills the hold and costs credits", seen.get("economy") == "agricultural"
          and seen.get("bought") and seen.get("paid", 0) >= 20 * seen.get("price", 1), seen)
    check("trade: buying raises the price; selling pays", seen.get("dearer") and seen.get("sold"), seen)
    check("trade: no contraband at a lawful market", seen.get("no_weapons"), seen)
    check("trade: a mission board", seen.get("board", 0) >= 1 and seen.get("board_again"), seen)
    check("trade: a parcel goes in the hold and pays on arrival", seen.get("accepted") and seen.get("delivered"),
          seen)
    check("trade: an industrial world sells the battleboat; the cargo comes along", seen.get("brawler")
          and seen.get("battleboat") == ("battleboat", 15, 2), seen)
    check("trade: police and traders are friends until you shoot", seen.get("lawful"), seen)
    check("trade: destroying a trader makes you wanted and spills its cargo", seen.get("wanted", 0) >= 3
          and seen.get("police_hostile") and seen.get("canisters", 0) >= 1 and seen.get("notoriety") == 1, seen)
    check("trade: canisters are scooped up", seen.get("scooped"), seen)
    check("trade: lawful places turn a wanted ship away", seen.get("refused") and seen.get("kept_out"), seen)
    check("trade: the haven docks anyone, deals contraband and clears records", seen.get("lantern_haven")
          and seen.get("haven_dock") and seen.get("contraband") and seen.get("cleared"), seen)
    check("trade: the haven posts raids", seen.get("raids", 0) >= 1, seen)
    check("trade: pirates leave a known pirate be, until shot at", seen.get("friend") and seen.get("provoked"),
          seen)
    check("trade: a lost ship loses its cargo and those missions", seen.get("dead") and seen.get("respawned"), seen)
    check("trade: no script errors", not seen.get("errors"), seen.get("errors"))
    for name in ("trade_market.png", "trade_crime.png", "trade_haven.png"):
        check(f"trade: {name} is drawn", busy(shot(name)) > 10)



def test_space_carrier():
    """Farhaul's superfreighter (maker.space_carrier): bought to orbit, docked with, flown (no station docking),
    ships launched from its bay, cargo moved, drones launched, recalled and built, crippled and repaired, and
    walked aboard."""
    seen = {}

    def start(view, g):
        game = g["game"]
        _space_ready(game)
        for p in game.pirates():
            p.alive = False
        iron = next(w for w in game.worlds if w.name == "Ironhollow")
        _near(game, iron)
        game.use()
        barge = next(d for d in game.project.data["ships"]["designs"] if d["name"] == "Hearthbarge")
        seen["is_carrier"] = space_carrier.is_carrier(barge) and space_carrier.is_capital(barge)
        game.player.gold = 200000
        seen["bought"] = game.buy_carrier(barge) is not False and game.carrier is not None
        k = game.carrier
        seen["paid"] = 200000 - game.player.gold
        seen["still_wren"] = game.ships.ship.get("name") == "Wren"
        seen["stats"] = (k.ports, k.drone_cap, k.control, k.drones)

    def dock(view, g):
        game = g["game"]
        k = game.carrier
        game.undock()
        game.craft.hold.clear()
        game.craft.hold["food"] = 12
        game.craft.hull = game.craft.max_hull * 0.5
        game.craft.pos = (k.craft.pos + np.array([0.0, 0.0, k.craft.radius + 60.0], dtype=np.float32))
        game.craft.speed = 0.0
        seen["usable"] = game.usable() is k.dock
        game.use()
        seen["docked"] = game.docked is k.dock
        seen["moved"] = k.move("food", 8, True) == 8 and k.craft.hold.get("food") == 8 \
            and game.craft.hold.get("food") == 4
        cost = k.repair_cost()
        gold = game.player.gold
        seen["repaired"] = cost > 0 and k.repair() and game.player.gold == gold - cost \
            and game.craft.hull == game.craft.max_hull

    def helm(view, g):
        game = g["game"]
        k = game.carrier
        seen["boarded"] = k.board() and k.flown and game.craft is k.craft and len(k.bay) == 1 \
            and k.bay[0]["design"].get("name") == "Wren" and game.docked is None
        meadow = next(w for w in game.worlds if w.name == "Meadowreach")
        _near(game, meadow, gap=k.craft.radius + 40.0)
        game.use()
        seen["refused"] = game.docked is None
        game.bay_open = True

    def drones(view, g):
        game = g["game"]
        k = game.carrier
        game.bay_open = False
        out = [k.launch_drone() for _ in range(5)]
        seen["launched"] = (sum(1 for d in out if d is not None), len(k.active), k.drones)
        foe = game.spawn_pirate("fighter", near=game.craft.pos + np.array([300.0, 0.0, 0.0], dtype=np.float32))
        seen["foe"] = foe

    def fight(view, g):
        game = g["game"]
        k = game.carrier
        foe = seen.pop("foe")
        seen["drones_fought"] = foe.hull < foe.max_hull or not foe.alive or foe.shield < foe.max_shield
        foe.alive = False
        lost = k.active[0]
        lost.hurt(1e9)
        k.recall()
        seen["recalling"] = all(d.recalled for d in k.active)

    def recalled(view, g):
        game = g["game"]
        k = game.carrier
        k.stow_all()
        seen["stowed"] = (len(k.active), k.drones)
        gold = game.player.gold
        seen["built"] = k.build_drone() and k.drones == 8 and game.player.gold == gold - space_carrier.DRONE_COST
        seen["full"] = not k.build_drone()
        wren = k.bay[0]
        seen["launch"] = k.launch(wren) and game.ships.ship.get("name") == "Wren" and not k.flown \
            and k.parked_here() and not k.bay

    def cripple(view, g):
        game = g["game"]
        k = game.carrier
        k.craft.hurt(1e9)
        seen["crippled"] = k.crippled and k.craft.alive and game.state == "play"
        game.player.gold = 100000
        seen["mended"] = k.repair() and not k.crippled
        game.craft.pos = (k.craft.pos + np.array([0.0, 0.0, k.craft.radius + 60.0], dtype=np.float32))
        game.use()
        game.walk_aboard()
        seen["walking"] = game.walk is not None

    def aboard(view, g):
        game = g["game"]
        w = game.walk
        seen["walk_state"] = w.game.state if w is not None else None
        if w is not None and w.game.state == "play":
            wg = w.game
            seen["crew"] = sorted(e.name for e in wg.entities if getattr(e, "kind", "") == "npc")
            seen["ships_aboard"] = sum(1 for e in wg.entities if getattr(e, "kind", "") == "prop")
            ex = next(e for e in wg.entities if getattr(e, "kind", "") == "exit")
            wg.player.pos = ex.pos.copy()

    def back(view, g):
        game = g["game"]
        seen["back"] = game.walk is None and game.state == "play"
        seen["errors"] = game.scripts.errors
        game.undock()
        game.keys.tapped.add("escape")

    r = harness.run(program("play_carrier.py", PLAYSPACE.replace('"hollowstar"', '"farhaul"') % {"work": WORK}),
                    frames=150, size=(960, 560),
                    script={3: [start], 8: [dock], 16: [helm], 24: [drones], 60: [fight], 64: [recalled],
                            72: [cripple], 100: [aboard], 112: [back]},
                    save={14: shot("carrier_bay.png"), 22: shot("carrier_helm.png"), 40: shot("carrier_drones.png"),
                          95: shot("carrier_aboard.png")})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("carrier: plays until stopped", 112 <= r.frames < 150, r.frames)
    check("carrier: the Hearthbarge is a capital carrier", seen.get("is_carrier"), seen)
    check("carrier: bought outright, delivered to orbit; you keep your ship", seen.get("bought")
          and seen.get("paid", 0) >= 90000 and seen.get("still_wren"), seen)
    check("carrier: three ports, eight drones, four flown at once", seen.get("stats") == (3, 8, 4, 8), seen)
    check("carrier: USE docks with it", seen.get("usable") and seen.get("docked"), seen)
    check("carrier: cargo moves between the holds; repairs", seen.get("moved") and seen.get("repaired"), seen)
    check("carrier: taking the helm lands your ship in the bay", seen.get("boarded"), seen)
    check("carrier: a capital ship can't land on a world", seen.get("refused"), seen)
    check("carrier: four drones out at once", seen.get("launched") == (4, 4, 4), seen)
    check("carrier: drones attack pirates", seen.get("drones_fought"), seen)
    check("carrier: recalled and stowed; a lost drone is gone", seen.get("recalling")
          and seen.get("stowed") == (0, 7), seen)
    check("carrier: the bay builds drones up to its room", seen.get("built") and seen.get("full"), seen)
    check("carrier: a ship launches from the bay; the carrier stays", seen.get("launch"), seen)
    check("carrier: crippled at zero hull, never lost; repaired", seen.get("crippled") and seen.get("mended"), seen)
    check("carrier: walking aboard: its crew and your ships", seen.get("walking") and seen.get("walk_state") == "play"
          and len(seen.get("crew", [])) == 4 and seen.get("ships_aboard", 0) >= 1, seen)
    check("carrier: the hatch brings you back", seen.get("back"), seen)
    check("carrier: no script errors", not seen.get("errors"), seen.get("errors"))
    for name in ("carrier_bay.png", "carrier_helm.png", "carrier_drones.png", "carrier_aboard.png"):
        check(f"carrier: {name} is drawn", busy(shot(name)) > 10)

TITAN = """
from andopy_gui import gl, imgui
from andopy_gui.maker import titan_play
view = gl.window("Titan")
ui = imgui.Renderer(view)
cmd = titan_play.Command(view, ui, titan="warden", seed=2)
gl.run(view, cmd.frame)
"""


def test_titan():
    """maker.titan_play: the titan's decks (walkable/titan) as levels joined by a lift entity, the command chair
    (a seat entity) handing over to the pilot's view, and getting up putting you back on the bridge."""
    seen = {}

    def near(game, spot, k=0):
        s = game.level.model.meta["spots"][spot][k]
        return float(np.linalg.norm(game.player.pos[[0, 2]] - np.array([s[0], s[2]], dtype=np.float32)))

    def bridge(view, g):
        cmd = g["cmd"]
        game = cmd.game
        seen["bridge"] = (cmd.state, game.state, game.index, game.spec["name"])
        seen["by_chair"] = near(game, "stand")
        seen["kinds"] = sorted({e.kind for e in game.entities})
        seen["crew"] = sum(e.kind == "npc" for e in game.entities)
        lift = next(e for e in game.entities if e.kind == "lift")
        game.player.pos = lift.pos.copy()
        seen["lift_near"] = game.usable_near() is lift
        game.use()
        opts = game.talking["options"] if game.talking else []
        seen["stops"] = [label for label, fn in opts]
        fn = next(fn for label, fn in opts if label.startswith("Mess hall"))
        fn()

    def mess(view, g):
        game = g["cmd"].game
        seen["mess"] = (game.state, game.spec["name"], game.level.model.meta.get("titan_deck", {}).get("deck"))
        seen["at_lift"] = near(game, "lift")
        game.travel("Bridge")

    def seat(view, g):
        cmd = g["cmd"]
        game = cmd.game
        seen["back_on_bridge"] = (game.state, game.index)
        chair = next(e for e in game.entities if e.kind == "seat")
        game.player.pos = chair.pos.copy() + np.array([0.0, 0.0, -2.0], dtype=np.float32)
        seen["seat_near"] = game.usable_near() is chair
        game.use()
        seen["took"] = cmd.state

    def piloting(view, g):
        cmd = g["cmd"]
        p = cmd.pilot
        seen["pilot"] = cmd.state
        seen["foes"] = len(p.foes)
        seen["xz0"] = (p.x, p.z)

    def walking(view, g):
        seen["clip"] = g["cmd"].pilot.clip

    def fire(view, g):
        p = g["cmd"].pilot
        seen["walked"] = math.hypot(p.x - seen["xz0"][0], p.z - seen["xz0"][1])
        foe = p.foes[0]
        p.heading = math.degrees(math.atan2(foe.x - p.x, foe.z - p.z))
        p.fire_t = 99.0
        h = foe.health
        p.fire()
        seen["hit"] = foe.health < h and p.clip == "fire" and len(p.fx.live) > 0
        p.view_k = 1                             # the bridge's view

    def stood(view, g):
        cmd = g["cmd"]
        game = cmd.game
        seen["stood"] = (cmd.state, game.index if game else None)

    def standing(view, g):
        game = g["cmd"].game
        seen["standing"] = (game.state, game.index, round(near(game, "stand"), 2))
        seen["errors"] = game.scripts.errors

    r = harness.run(program("titan.py", TITAN), frames=230, size=(800, 500),
                    save={40: shot("titan_bridge.png"), 75: shot("titan_mess.png"), 150: shot("titan_chase.png"),
                          175: shot("titan_cockpit.png"), 225: shot("titan_aboard.png")},
                    script={45: [bridge], 80: [mess], 110: [seat], 140: [piloting], 141: [("keydown", "w")],
                            160: [walking], 165: [("keyup", "w")], 166: [fire], 180: [("key", "f")], 185: [stood],
                            220: [standing]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("titan: plays", r.frames >= 225, r.frames)
    check("titan: starts on the bridge by the chair", seen.get("bridge") == ("aboard", "play", 0, "Bridge")
          and seen.get("by_chair", 9) < 1.0, seen)
    check("titan: the bridge has the lift, the chair and its crew",
          {"lift", "seat", "npc"} <= set(seen.get("kinds", [])) and seen.get("crew") == 2, seen)
    check("titan: the lift stops at every deck", seen.get("lift_near") and len(seen.get("stops", [])) == 8
          and seen["stops"][0].startswith("Bridge") and "(you are here)" in seen["stops"][0], seen)
    check("titan: the lift goes to the mess hall at once", seen.get("mess") == ("play", "Mess hall", "mess_hall")
          and seen.get("at_lift", 9) < 1.5, seen)
    check("titan: and back to the bridge", seen.get("back_on_bridge") == ("play", 0), seen)
    check("titan: the chair takes the controls", seen.get("seat_near") and seen.get("took") in ("loading", "pilot")
          and seen.get("pilot") == "pilot", seen)
    check("titan: walkers come", seen.get("foes", 0) >= 3, seen)
    check("titan: W walks the titan", seen.get("walked", 0) > 8.0 and seen.get("clip") == "walk", seen)
    check("titan: it fires and hits", seen.get("hit"), seen)
    check("titan: getting up puts you back on the bridge, by the chair", seen.get("stood") == ("aboard", 0)
          and seen.get("standing", ("", -1, 9))[:2] == ("play", 0) and seen["standing"][2] < 1.0, seen)
    check("titan: no script errors", not seen.get("errors"), seen.get("errors"))
    for name in ("titan_bridge.png", "titan_mess.png", "titan_chase.png", "titan_cockpit.png", "titan_aboard.png"):
        check(f"titan: {name} is drawn", busy(shot(name)) > 10)


def sp_docks(plan):
    from andopy_gui.maker import space
    return space.docks(plan)


def test_editor_space():
    games = os.path.join(WORK, "games_space")
    seen = {}

    def start(view, g):
        g["app"].open("hollowstar", "hollowstar")

    def design(view, g):
        from andopy_gui import touch
        ed = g["app"].editor
        d = ed.space
        seen["designer"] = d is not None and ed.map_side is d and ed.tab in ("Game", "Galaxy", "Ships", "Scripts")
        ed.tab = "Galaxy"
        f = ed.frame_
        pts = d._galaxy_points(f)
        x, y = pts[4][:2]
        t = touch.Finger(5, x, y, 0.0)
        ed._down(t)
        t.down = False
        ed._up(t)
        seen["picked"] = d.sel == 4

    def system(view, g):
        d = g["app"].editor.space
        d.view = "system"
        d.st["trade"]["on"] = True             # the markets and hand-set worlds draw in the Galaxy tab
        d.st["trade"]["systems"] = [None] * d.sel + [{"planets": [{"name": "Tidewell", "economy": "hightech"}],
                                                      "outposts": [{"name": "Burrow", "economy": "haven",
                                                                    "haven": True}]}]

    def traded(view, g):
        d = g["app"].editor.space
        plan = d.plan()
        seen["hand_set"] = sorted((x["name"], x["economy"]) for x in sp_docks(plan) if x["name"] in
                                  ("Tidewell", "Burrow"))

    def play(view, g):
        ed = g["app"].editor
        ed.space.st["trade"]["on"] = False
        ed.space.view = "galaxy"
        ed.play(0, here=True)
        seen["playing"] = ed.game is not None and not ed.region.enabled

    def playing(view, g):
        game = g["app"].editor.game
        _space_ready(game)
        seen["here"] = game.index == 4 and game.state == "play"

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        seen["back"] = ed.game is None and ed.region.enabled

    harness.run(program("edit_space.py", EDIT % {"games": games}), frames=80, size=(1000, 620),
                save={18: shot("maker_space.png"), 28: shot("maker_space_system.png"),
                      50: shot("maker_space_play.png")},
                script={5: [start], 15: [design], 22: [system], 30: [traded], 35: [play], 40: [playing],
                        60: [stop], 66: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor space: a space game opens in its designer", seen.get("designer"), seen)
    check("editor space: a tap on the galaxy map picks a system", seen.get("picked"), seen)
    check("editor space: hand-set worlds and outposts trade", seen.get("hand_set") == [("Burrow", "haven"),
                                                                                       ("Tidewell", "hightech")], seen)
    check("editor space: play here starts in the picked system", seen.get("playing") and seen.get("here"), seen)
    check("editor space: Esc comes back to the editor", seen.get("back"), seen)
    for name in ("maker_space.png", "maker_space_system.png", "maker_space_play.png"):
        check(f"editor space: {name} is drawn", busy(shot(name)) > 10)


# --------------------------------------------------------------------------- saved games, undo, level choices

SAVED = """
import importlib
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, rpg2d, runtime, space_play
from andopy_gui.maker import project, rpg2d, runtime, space_play
from andopy_gui.maker import project, rpg2d, runtime, space_play
folder = os.path.join(%(work)r, "saved_" + %(name)r)
p = project.load(folder) if os.path.exists(folder) else project.new(folder, preset=%(name)r)
view = gl.window(p.title)
ui = imgui.Renderer(view)
kinds = {"space": space_play.Flight, "rpg2d": rpg2d.Play}
if p.mode in runtime.STAGED:
    mod, name = runtime.STAGED[p.mode]
    kinds[p.mode] = getattr(importlib.import_module("andopy_gui.maker." + mod), name)
play = kinds.get(p.mode, runtime.Game)(p, view, ui)
game = getattr(play, "game", play)
had = (game.saved.slot if hasattr(game, "entities") else game.slot).exists()
gl.run(view, play.frame)
"""


def _saved(name, change, look, first=30, script=None, frames=40):
    """Plays a preset, change(game)s it and saves it, plays it again, continues, and look(game)s at it."""
    prog = program(f"saved_{name}.py", SAVED % {"work": WORK, "name": name})
    out = {}

    def ready(game):
        if hasattr(game, "art"):                    # the 2D RPG
            game.choosing = False
            game.loader = game.loader or procgen.Loader(game._setup(), "x")
            while not game.loader.run():
                pass
        elif hasattr(game, "salvaged"):             # space
            _space_ready(game)
        elif hasattr(game, "stars"):                # a game in stages
            if game.state != "stages":
                game.go(game.index, game._resumed)
            _tower_ready(game)
        elif game.state == "title":
            game.start_level(0)

    def begin(view, g):
        out["fresh"] = g["had"]
        ready(g["game"])

    def alter(view, g):
        out["changed"] = change(g["game"])
        game = g["game"]
        out["wrote"] = game.saved.save() if hasattr(game, "entities") else game.save()

    def go_on(view, g):
        game = g["game"]
        if hasattr(game, "art"):
            out["offered"] = game.choosing
            game.saved = game.saved_here()
            ready(game)
            out["found"] = look(game)
        elif hasattr(game, "salvaged") or hasattr(game, "stars"):
            out["offered"] = game.state == "title"
            game.load()
            ready(game)
            out["found"] = look(game)
        else:
            out["offered"] = game.state == "title" and game.saved.slot.exists()
            entered = game.saved.entered

            def look_at_once():
                entered()
                out["found"] = look(game)
            game.saved.entered = look_at_once
            game.saved.load()

    def see(view, g):
        out["errors"] = list(getattr(g["game"], "scripts", None).errors) if hasattr(g["game"], "scripts") else []

    kw = dict(frames=frames, size=(800, 500))
    harness.run(prog, script={3: [begin], first: [alter]}, **kw)
    harness.run(prog, script={3: [go_on], first: [see]}, keep_saves=True,
                save={2: shot(f"maker_saved_{name}.png"), frames: shot(f"maker_back_{name}.png")}, **kw)
    check(f"saves {name}: nothing saved at first", out["fresh"] is False, out)
    check(f"saves {name}: it's written, and Continue offered", out.get("wrote") and out.get("offered"), out)
    check(f"saves {name}: all back as it was", out["changed"] == out.get("found"), out)
    check(f"saves {name}: no script errors", not out.get("errors"), out)
    return out


def test_saves():
    """saves: the codec, a slot's files, and the history that undo steps through."""
    from andopy_gui import saves
    from andopy_gui.maker import history
    big = np.arange(4000, dtype=np.uint8).reshape(40, 100)
    data = {"a": 1, "b": [1.5, None, True, "x"], "t": (1, (2, 3)), "s": {3, 1}, "k": {(1, 2): "p", 7: {"q": 1}},
            "small": np.array([1.5, 2.0], np.float32), "big": big, "raw": b"abc", "~odd": 3, "n": np.int64(4)}
    back = saves.decode(json.loads(json.dumps(saves.encode(data))))
    check("saves: plain data comes back", all(back[k] == data[k] for k in data if k not in ("small", "big"))
          and type(back["t"]) is tuple and back["small"].dtype == np.float32
          and np.array_equal(back["small"], data["small"]) and np.array_equal(back["big"], big), back)
    loop = []
    loop.append(loop)
    check("saves: the rest is left out", sorted(saves.plain({"ok": 1, "no": object(), "f": check, "loop": loop,
                                                            "skip": 2}, skip=("skip",))) == ["ok"])
    slot = saves.Slot("A game: one/two")
    slot.clear()
    check("saves: no save yet", not slot.exists() and slot.read() is None and slot.about() == "")
    check("saves: written and read", slot.write({"n": 1}, "Here") and slot.write({"n": 2}, "There")
          and saves.Slot(slot.name).read() == {"n": 2} and slot.about().startswith("There, "), slot.about())
    with open(slot.path, "w") as f:
        f.write("{half a fi")
    check("saves: a broken file falls back to the one before", saves.Slot(slot.name).read() == {"n": 1})
    slot.clear()
    check("saves: cleared", not os.path.exists(slot.path) and not saves.Slot(slot.name).exists())

    d = {"title": "a", "part": {"n": 1, "list": [1]}}
    part, h = d["part"], history.History(d)
    d["title"] = "b"
    h.settle(d)
    d["part"].update(n=1.00000001, extra=0)
    check("history: a rounded number and a zero filled in are no step", not h.settle(d) and len(h.back) == 1)
    d["part"].update(n=2, more=3)
    check("history: undo takes what hasn't settled too", h.undo(d) and round(part["n"], 6) == 1 and "more" not in part
          and d["title"] == "b" and d["part"] is part, d)
    check("history: back to the start", h.undo(d) and d["title"] == "a" and not h.undo(d), d)
    check("history: redo", h.redo(d) and h.redo(d) and not h.redo(d)
          and part == {"n": 2, "list": [1], "more": 3, "extra": 0}, d)
    h.undo(d)
    d["title"] = "c"
    h.settle(d)
    check("history: a new change ends redo", not h.redo(d) and d["title"] == "c")


def test_editor_climate():
    """The level's air temperature set by hand, and let go again: ticking the box on, then off."""
    from andopy_gui import imgui
    seen = {}

    def tick(want):
        def go(view, g):
            ed, real = g["app"].editor, imgui.checkbox

            def checkbox(label, on, *a):
                real(label, on, *a)
                return (label == "Set the temperature" and on != want, want if "temperature" in label else on)
            imgui.checkbox = checkbox
            try:
                ed.ui.new_frame(types.SimpleNamespace(width=1000, height=620, dt=0.03, time=0.0, scale=1.0))
                imgui.begin("Level again")
                ed.level_tab()
                imgui.end()
                ed.ui.render()
            finally:
                imgui.checkbox = real
            seen[want] = ed.spec["environment"]["temp"]
        return go
    harness.run(program("climate.py", EDIT % {"games": os.path.join(WORK, "climate")}), frames=130, size=(1000, 620),
                script={5: [lambda view, g: g["app"].open("climate", "crypt")], 100: [tick(True)], 110: [tick(False)]})
    check("editor: the temperature is set, and goes back to auto", seen == {True: 0.0, False: "auto"}, seen)


def press(view, label):
    """Presses the ImGui button of that name in the next frame that has one."""
    from andopy_gui import imgui
    real = imgui.button

    def button(text, *a, **kw):
        real(text, *a, **kw)
        if str(text).split("##")[0] != label:
            return False
        imgui.button = real
        return True
    imgui.button = button


def test_pause_3d():
    """A 3D or space game of its own pauses on Esc, the II button and a gamepad's Start, stands still, goes on the
    same way, and is left for its title screen, where Continue goes on from there. The editor's plays stop on Esc."""
    for name in ("crypt", "skirmish", "hollowstar"):
        seen = {}

        def play(view, g):
            game = g["game"]

            def wait(n):
                for _ in range(n):
                    yield

            def into(game):
                for _ in range(600):
                    if game.state == "play":
                        return
                    yield
                raise TimeoutError(name)

            def still():
                t = game.time
                yield from wait(3)
                return game.pause.on and game.time == t
            if name == "hollowstar":
                yield from into(game)
            else:
                game.start_level(0)
                yield from into(game)
            ctl = game.keys
            ctl.set_mode("mouse", save_it=False)
            t = game.time
            yield from wait(4)
            seen["runs"] = game.time > t
            harness.key(view, "Escape")
            yield from wait(2)
            seen["Esc"] = yield from still()
            harness.key(view, "Escape")
            yield from wait(3)
            seen["Esc"] = seen["Esc"] and not game.pause.on
            ctl.set_mode("touch", save_it=False)
            yield from wait(2)
            x0, y0, x1, y1 = game.pause.button.rect()
            harness.touch(view, "down", (x0 + x1) / 2, (y0 + y1) / 2)
            yield
            harness.touch(view, "up", (x0 + x1) / 2, (y0 + y1) / 2)
            yield
            seen["II"] = yield from still()
            yield "paused.png"
            press(view, "Resume")
            yield from wait(2)
            seen["II"] = seen["II"] and not game.pause.on
            yield "play.png"
            harness.pad(view, "axes", {"lx": 0.45})
            yield from wait(3)
            harness.pad(view, "axes", {})
            yield from wait(2)
            for a in ("down", "up"):
                harness.pad(view, a, "start")
                yield from wait(3)
            seen["Start"] = yield from still()
            harness.pad(view, "gone")
            game.player.gold = 77
            press(view, "Leave the game")
            yield from wait(4)
            seen["left"] = game.state == "title" and not game.pause.on
            press(view, "Continue")
            yield from wait(2)
            yield from into(game)
            seen["back"] = game.player.gold == 77
            seen["buttons"] = sum(getattr(o, "name", "") == "pause" for lst in (
                game.pad._first, game.pad._regions, game.pad._last) for o in lst) == 1
        want = [None]

        class Shots(dict):
            def __contains__(self, n):
                self.now, want[0] = want[0], None
                return self.now is not None

            def __getitem__(self, n):
                return shot(f"maker_{name}_{self.now}")

        def drive(view, g):
            for w in play(view, g):
                want[0] = w
                yield
        os.makedirs(os.path.join(WORK, "pause"), exist_ok=True)
        harness.run(program(f"pause_{name}.py", SAVED % {"work": os.path.join(WORK, "pause"), "name": name}),
                    frames=2500, size=(960, 540), drive=drive, save=Shots(any=1))
        check(f"{name}: pauses, goes on, leaves and comes back", len(seen) == 7 and all(seen.values()), seen)


def test_saves_3d():
    """The first-person crypt, saved in mid-level: the player, foes, chests, doors, drops and what a script keeps."""
    folder = os.path.join(WORK, "saved_crypt")
    p = proj.new(folder, preset="crypt")
    with open(p.path("scripts", "keeps.py"), "w") as f:
        f.write("COUNT = [0]\n\n\ndef on_save(game):\n    return {'count': COUNT[0]}\n\n\n"
                "def on_load(game, data):\n    COUNT[0] = data['count']\n")
    p.data["scripts"].append("scripts/keeps.py")
    p.save()

    def seen(game):
        q = game.player
        foes = [(e.id, e.alive, round(e.health, 2)) for e in game.entities if e.kind == "enemy"]
        return {"pos": np.round(q.pos, 2).tolist(), "gold": q.gold, "keys": sorted(q.keys), "hp": round(q.health),
                "weapon": (q.weapon or {}).get("name"), "pack": dict(q.pack.items), "xp": q.skills.xp["mining"],
                "flags": dict(game.flags), "foes": foes, "count": game.scripts.modules["keeps.py"].COUNT[0],
                "chests": [e.id for e in game.entities if e.kind == "chest" and e.opened],
                "drops": sorted((e.id, e.name, e.alive) for e in game.entities if e.kind == "pickup"),
                "met": [o["done"] for o in game.objectives], "objective": [
                    o["entity"] in game.entities for o in game.objectives if o.get("entity") is not None],
                "unlocked": [it["locked"] for it in game.level.movers.items], "state": game.state}

    def change(game):
        from andopy_gui.maker import activities, loot
        q = game.player
        foes = [e for e in game.entities if e.kind == "enemy"]
        for e in foes:
            e.aggro = 0.0
        q.pos = foes[0].pos.copy()
        foes[0].hurt(9999, q)
        foes[1].hurt(3, q)
        next(e for e in game.entities if e.kind == "chest" and not e.props.get("key")).use(q)
        loot.equip(game, loot.make(game, "rifle", "rare", seed=4))
        game.drop_pickup(q.pos + np.array([30.0, 0, 0], np.float32), name="Far coins", gold=9)
        q.keys.add("brass")
        q.gold, q.health = 123, 61.0
        activities.give(game, "copper_ore", 5)
        q.skills.add("mining", 40)
        game.flags["met"] = {"who": ("Ada", 3)}
        for it in game.level.movers.items:
            it["locked"] = False
        game.scripts.modules["keeps.py"].COUNT[0] = 7
        return seen(game)

    out = _saved("crypt", change, seen, first=200, frames=203)
    check("saves crypt: something had changed", out["changed"]["chests"] and out["changed"]["gold"] == 123
          and any(d[1] == "Far coins" for d in out["changed"]["drops"]), out)

    seen_end = {}

    def ends(view, g):              # killed, the level starts again with you whole; won, there's nothing to continue
        game = g["game"]
        slot = game.saved.slot
        game.player.gold = 77
        game.player.hurt(1e6)
        d = slot.read()
        seen_end["dead"] = (game.state, d["player"]["health"] == game.player.max_health, d["player"]["gold"],
                            "level" in d)
        game.state = "play"
        game.win()
        seen_end["won"] = slot.exists()

    r = harness.run(program("saved_end.py", SAVED % {"work": WORK, "name": "crypt"}), frames=203, size=(800, 500),
                    script={3: [lambda view, g: g["game"].start_level(0)], 200: [ends]})
    check("saves: a death restarts the level, a win clears the save",
          seen_end == {"dead": ("dead", True, 77, False), "won": False}, (seen_end, r.frames))


def test_saves_blocks():
    """A block world and its factory: dug blocks, machines built, what's on the belts, and carts."""
    def works(game):
        w = game.works
        return {"pieces": sorted((p.kind, p.x, p.z, p.dir, p.recipe or "", len(p.items), sorted(p.store.items()))
                                 for p in w.factory.pieces),
                "machines": sorted((e.name, e.alive, e.piece is not None) for e in game.entities
                                   if e.kind == "machine" and e.alive),
                "carts": sorted((c.x, c.z, c.moving, sorted(c.cargo.items())) for c in w.factory.carts),
                "cart_things": sum(e.kind == "cart" and e.alive and e.cart in w.factory.carts for e in game.entities),
                "covered": sorted(e.id for e in game.entities if e.kind == "rock" and not e.visible)}

    def build(game):
        from procibattle import factory as F
        w, p = game.works, game.player
        for _ in range(60):
            w.step(0.1)
        x, z = next((x, z) for x in range(int(p.pos[0]) - 12, int(p.pos[0]) + 12)
                    for z in range(int(p.pos[2]) - 12, int(p.pos[2]) + 12) if w.factory.fits("crate", x, z, 0))
        w.place("crate", x, z).store["copper_bar"] = 4
        gone = next(q for q in w.factory.pieces if q.kind == "belt")
        w.remove(gone.x, gone.z)
        for c in w.factory.carts:
            c.cargo["coal"] = 2
        assert F.MACHINES
        return works(game)

    out = _saved("works", build, works, first=120, frames=122)
    check("saves works: belts carry, and there are carts", any(p[5] for p in out["changed"]["pieces"])
          and out["changed"]["carts"], out["changed"])

    def ground(game):
        w = game.level.voxels
        x, z = (int(v) for v in game.player.pos[[0, 2]])
        n = game.level.grid.node_at(x + 3.5, 0.0, z + 0.5)
        return {"tops": [int(w.top(x + i, z + j)) for i in range(-4, 5) for j in range(-4, 5)], "dug":
                game.level._pristine is not None, "node": None if n is None else round(float(
                    game.level.grid.node_y[n]), 2), "deposits": len(game.works.factory.deposits)}

    def dig(game):
        w = game.level.voxels
        x, z = (int(v) for v in game.player.pos[[0, 2]])
        for i in range(2, 5):
            for j in range(-1, 2):
                for _ in range(2):
                    game.digging.dig(x + i, w.top(x + i, z + j) - 1, z + j)
        return ground(game)

    _saved("claim", dig, ground, first=120, frames=121)


def test_saves_command():
    """The commander game: units trained in play come back, with their health and the camera."""
    def seen(game):
        return {"units": sorted((e.id, e.team, e.alive, round(e.health), np.round(e.pos, 1).tolist())
                                for e in game.entities if e.kind == "unit"), "gold": game.player.gold,
                "at": np.round(game.mode.target, 1).tolist(), "dist": game.mode.dist}

    def change(game):
        game.player.gold = 321
        name = game.project.data["army"][0]["name"]
        units = game.spawn_unit(name, "blue", count=2)
        units[0].hurt(5)
        game.mode.target = game.mode.target + np.array([3.0, 0, 4.0], np.float32)
        game.mode.dist = 44.0
        return seen(game)

    _saved("skirmish", change, seen, first=150, frames=150)


def test_saves_rpg2d():
    folder = os.path.join(WORK, "saved_bramble")
    p = proj.new(folder, preset="bramble")
    with open(p.path("scripts", "keeps.py"), "w") as f:
        f.write("COUNT = [0]\n\n\ndef on_save(game):\n    game.flags['kept'] = COUNT[0]\n    return COUNT[0]\n\n\n"
                "def on_load(game, data):\n    COUNT[0] = data\n    game.kept = data\n")
    p.data["scripts"].append("scripts/keeps.py")
    p.save()

    def seen(game):
        return {"map": game.map.id, "pos": list(game.pos), "gold": game.gold, "bag": dict(game.bag),
                "hp": [h["hp"] for h in game.party], "flags": dict(game.flags), "kills": dict(game.kills),
                "gone": not any(n["name"] == "Wolf pack" for n in game.world.maps["overworld"].npcs),
                "opened": [o["id"] for m in game.world.maps.values() for o in m.objects if o.get("opened")],
                "kept": getattr(game, "kept", None),
                "gear": [it["name"] for it in game.gear], "given": [n["id"] for m in game.world.maps.values()
                                                                    for n in m.npcs if n.get("given")]}

    def change(game):
        from procibattle import rpg
        over, town = game.world.maps["overworld"], game.world.maps["town0"]
        over.npcs.remove(next(n for n in over.npcs if n["name"] == "Wolf pack"))
        game.enter(town, *town.start, "n")
        game.gold, game.flags["wolves"], game.kills["wolf"] = 555, True, 4
        game.party[1]["hp"] = 3
        game.gear.append(rpg.item("longsword"))
        town.npcs[0]["given"] = True
        chest = next(o for m in game.world.maps.values() for o in m.objects if o["kind"] == "chest")
        chest["opened"] = True
        game.keeps[1]({"keeps.py": 5})
        game.flags["kept"] = 5
        return seen(game)

    _saved("bramble", change, seen)


def test_saves_space():
    def seen(game):
        t, k = game.trade, game.carrier
        return {"system": game.system["name"], "gold": game.player.gold, "hold": dict(game.craft.hold),
                "hull": round(game.craft.hull), "ship": game.ships.ship["name"], "visited": sorted(game.visited),
                "missions": [m["id"] for m in t.missions], "stars": dict(t.stars), "visits": dict(t.visits),
                "stock": {p: {g: round(v) for g, v in m.stock.items()} for p, m in t.markets.items()},
                "carrier": (k.name, k.system, len(k.bay), k.drones, dict(k.craft.hold))}

    def change(game):
        for p in game.pirates():
            p.alive = False
        game.player.gold = 300000
        _near(game, next(w for w in game.worlds if w.name == "Ironhollow"))
        game.use()
        barge = next(d for d in game.project.data["ships"]["designs"] if d["name"] == "Hearthbarge")
        game.buy_carrier(barge)
        game.player.gold = 5000                 # (150000 wins the game, which ends the save)
        game.carrier.craft.hold["food"] = 9
        game.trade.accept(next(m for m in game.trade.board(game.docked)))
        game.undock()
        game.craft.hold["ore"], game.craft.hull = 2, 20.0
        game.trade.stars[0] = 2
        return seen(game)

    _saved("farhaul", change, seen, first=6, frames=8)


def test_undo():
    """The editor's undo and redo: adding, moving and deleting things, levels, and the space designer's galaxy."""
    seen = {}

    def start(view, g):
        g["app"].open("undo", "crypt")

    def edit(view, g):
        ed = g["app"].editor
        seen["n"], seen["none"] = len(ed.spec["entities"]), not ed.history.back
        ed.add_entity("pickup")

    def move(view, g):
        ed = g["app"].editor
        seen["added"] = len(ed.history.back)
        ed.sel = len(ed.spec["entities"]) - 1
        seen["at"] = list(ed.spec["entities"][-1]["pos"])
        ed.spec["entities"][-1]["pos"] = [9.0, 0.0, 9.0]

    def level(view, g):
        ed = g["app"].editor
        seen["moved"] = len(ed.history.back)
        ed.project.levels.append(proj.new_level("Extra", "interior/room"))
        ed.k = len(ed.project.levels) - 1

    def back(view, g):
        ed = g["app"].editor
        seen["level"], seen["levels"] = len(ed.history.back), len(ed.project.levels)
        ed.undo()
        seen["shown"] = ed.k < len(ed.project.levels) == seen["levels"] - 1 and ed.k + 1 == len(ed.project.levels)
        ed.k = 0

    def keys(view, g):
        ed = g["app"].editor
        seen["back"] = list(ed.spec["entities"][-1]["pos"]) == seen["at"]

    def twice(view, g):
        ed = g["app"].editor
        seen["gone"] = len(ed.spec["entities"]) == seen["n"] and ed.sel is None and ed.level is not None

    def redone(view, g):
        ed = g["app"].editor
        seen["redone"] = len(ed.spec["entities"]) == seen["n"] + 1 and list(ed.spec["entities"][-1]["pos"]) == \
            seen["at"]

    def last(view, g):                      # its last step, by the button: which empties the history as it's drawn
        ed = g["app"].editor
        seen["steps"] = len(ed.history.back)
        press(view, "Undo")

    def lasted(view, g):
        ed = g["app"].editor
        seen["last"] = seen["steps"] == 1 and not ed.history.back and len(ed.spec["entities"]) == seen["n"]

    z = [("keydown", "Control_L"), ("keydown", "z")], [("keyup", "z"), ("keyup", "Control_L")]
    y = [("keydown", "Control_L"), ("keydown", "y")], [("keyup", "y"), ("keyup", "Control_L")]
    harness.run(program("undo.py", EDIT % {"games": os.path.join(WORK, "undo")}), frames=230, size=(1000, 620),
                script={5: [start], 100: [edit], 120: [move], 140: [level], 160: [back], 170: z[0], 172: z[1],
                        176: [keys], 180: z[0], 182: z[1], 200: [twice], 204: y[0], 206: y[1], 212: [redone],
                        214: [last], 218: [lasted]},
                save={225: shot("maker_undo.png")})
    check("undo: opening a game is no step", seen.get("none"), seen)
    check("undo: each change is a step", (seen.get("added"), seen.get("moved"), seen.get("level")) == (1, 2, 3), seen)
    check("undo: a level added goes, and the one before shows", seen.get("shown"), seen)
    check("undo: Ctrl+Z puts back a move, then an added thing", seen.get("back") and seen.get("gone"), seen)
    check("undo: Ctrl+Y does it again", seen.get("redone"), seen)
    check("undo: the button takes the last step back", seen.get("last"), seen)

    side = {}

    def space(view, g):
        g["app"].open("undo_space", "hollowstar")

    def galaxy(view, g):
        ed = g["app"].editor
        side["was"] = ed.space.st["galaxy"]["seed"]
        ed.space.st["galaxy"]["seed"] = 99

    def undone(view, g):
        ed = g["app"].editor
        ed.undo()
        side["undone"] = ed.space.st["galaxy"]["seed"] == side["was"] == ed.project.data["space"]["galaxy"]["seed"]

    harness.run(program("undo2.py", EDIT % {"games": os.path.join(WORK, "undo")}), frames=60, size=(1000, 620),
                script={5: [space], 25: [galaxy], 45: [undone]})
    check("undo: the space designer sees it", side.get("undone"), side)


SETTING = '''
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, runtime
p = project.new(os.path.join(%(work)r, "settings"), title="Settings")
p.data["levels"] = [project.new_level(e, "region/" + e, None, 3, {"size": 128}) for e in %(eras)r]
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = runtime.Game(p, view, ui, editor=True)
gl.run(view, game.frame)
'''


def test_settings():
    """Region levels of the newer settings: offered, playable, and with foes, weapons and air to suit."""
    from procibattle import encounters, gear, region, regioneras, rpg
    from andopy_gui.maker import climate, loot
    offered = {a for a, _ in proj.LEVEL_ASSETS}
    check("settings: every region setting is a choice", {f"region/{e}" for e in region.ERAS} <= offered)
    check("settings: every ground has its temperature", set(region.STYLES) <= set(climate.STYLE_TEMP))
    eras = list(regioneras.ERAS)
    check("settings: weapons are given on purpose", all(e in gear.ERA_ALIASES for e in eras))
    seen = {}

    def look(view, g):
        game = g["game"]
        era = game.spec["name"]
        if game.state != "play" or era in seen:
            return
        foes = [e for e in game.entities if e.kind == "enemy"]
        seen[era] = dict(state=game.state, foes=len(foes), gear=loot.era_for(game),
                         names=sorted({e.model["variant"] for e in foes if e.model}),
                         temp=climate.level_temp(game.level, game.spec["environment"]),
                         errors=list(game.scripts.errors))
        if len(seen) < len(eras):
            game.start_level(len(seen))

    frames = 40 * len(eras)
    harness.run(program("play_settings.py", SETTING % {"work": WORK, "eras": eras}), frames=frames,
                size=(480, 300), script={k: [look] for k in range(5, frames)})
    for era in eras:
        s = seen.get(era, {})
        check(f"settings: {era} plays", s.get("state") == "play" and s.get("foes", 0) > 0 and not s.get("errors"), s)
        check(f"settings: {era} has its own foes and arms",
              bool(s.get("names")) and s.get("gear") == gear.era_of(era)
              and set(s["names"]) <= {rpg.enemy(v)["model"]["variant"] for v in encounters.POOLS[era]}, s)
    check("settings: the jungle is hot", (seen.get("jungle", {}).get("temp") or 0) > 24, seen.get("jungle"))


def test_venues():
    """The newer buildings as levels: all are real assets, and a prison has foes inside and an exit past them."""
    from procibattle import registry
    ids = {a.id for a in registry.assets()} | {"voxel/world"}
    check("levels: every choice exists", all(a in ids for a, _ in proj.LEVEL_ASSETS))
    check("levels: every walkable building is a choice",
          {a for a in ids if a.startswith("walkable/")} <= {a for a, _ in proj.LEVEL_ASSETS})
    seen = {}
    folder = os.path.join(WORK, "saved_venue")
    d = proj.default_data("first_person", "Venue")
    d["levels"] = [proj.new_level("Prison", "walkable/prison")]
    proj.Project(d).save(folder)

    def look(view, g):
        game = g["game"]
        way = next(e for e in game.entities if e.kind == "exit")
        grid, reg = game.level.grid, game.level.grid.regions()
        seen.update(state=game.state, foes=sum(e.kind == "enemy" for e in game.entities),
                    far=game.player.distance(way), way_in=round(game.level.start[1]) % 360,
                    joined=bool(reg[grid.nearest(*game.player.pos)] == reg[grid.nearest(*way.pos)]))

    harness.run(program("venue.py", SAVED % {"work": WORK, "name": "venue"}), frames=300, size=(800, 500),
                save={300: shot("maker_venue.png")},
                script={3: [lambda view, g: g["game"].start_level(0)], 299: [look]})
    check("levels: the prison is guarded, and you don't start on the exit", seen.get("state") == "play"
          and seen["foes"] > 10 and seen["far"] > 10 and seen["joined"], seen)
    check("levels: you start facing its door", seen.get("way_in") == 180, seen)


# --------------------------------------------------------------------------- tower defence

def _battle(**spec):
    from andopy_gui.maker import tower
    st = proj.tower_settings({"tower": {"maps": [dict({"theme": "desert", "seed": 1}, **spec)]}})
    return tower.Battle(st, 0)


def test_tower_rules():
    from andopy_gui.maker import tower
    p = presets.make("starling")
    check("tower: the preset's maps all lay out", len(p.data["tower"]["maps"]) == 4 and not proj.validate(p.data))
    bad = {"maps": [{"name": "A", "theme": "swamp"}, {"name": "A", "path": [[0, 0], [2, 0], [3, 0]]},
                    {"name": "B", "towers": ["trebuchet"], "wave_list": [{"creeps": {"dragon": 1}}]}]}
    probs = " ".join(proj.validate_tower(proj.tower_settings({"tower": bad})))
    check("tower: validate finds what's wrong", all(w in probs for w in ("theme", "two maps", "touch", "trebuchet",
                                                                         "wave 1")), probs)
    b = _battle()
    pad = b.pads[0]
    check("tower: spikes go on the path and towers on pads", b.build("spikes", pad) is None
          and b.build("arrow", b.path_cells[0]) is None and b.build("arrow", (999.0, 0.0)) is None)
    b.gold = 60
    t = b.build("arrow", pad)
    check("tower: a tower costs its price, once a pad", t is not None and b.gold == 0 and b.build("arrow", pad) is None)
    check("tower: no gold, no upgrade", not b.upgrade(t) and t["level"] == 1)
    b.gold = 500
    check("tower: two upgrades and no more", b.upgrade(t) and b.upgrade(t) and not b.upgrade(t) and t["level"] == 3)
    gold, spent = b.gold, t["spent"]
    b.sell(t)
    check("tower: selling gives back part", b.gold == gold + int(spent * tower.SELL) and not b.towers)

    b = _battle()                                        # nothing built: they walk in
    b.next_wave()
    c = b.spawn("slime")
    b.step(1.0)
    check("tower: creeps walk the path at their pace", abs(c["d"] - 1.6) < 0.05, c)
    c["slow"], c["slow_t"] = 0.5, 9.0
    d = c["d"]
    b.step(1.0)
    check("tower: frost slows them", abs(c["d"] - d - 0.8) < 0.05, c)
    while not b.over and b.time < 400:
        b.step(1.0)
    kinds = [e[0] for e in b.events]
    check("tower: undefended, the core falls", b.over == "lost" and b.lives == 0 and "leak" in kinds
          and kinds[-1] == "lost" and b.stars() == 0)

    b = _battle()
    hit = {}
    for kind in ("cannon", "missile", "mage", "tesla", "frost", "laser", "mortar"):
        b.gold, b.towers, b.creeps, b.shots = 999, [], [], []
        t = b.build(kind, min(b.pads, key=lambda p: min(math.dist(p, q) for q in b.path_cells)))
        d = min(range(int(b.track.length)), key=lambda d: math.dist(b.track.at(d)[:2], t["pos"]))
        walker, flyer = b.spawn("beetle", 50, d=d - 2), b.spawn("bat", 50)
        flyer["d"] = min(range(int(b.air.length)), key=lambda d: math.dist(b.air.at(d)[:2], t["pos"])) - 1
        near = b.spawn("beetle", 50, d=d - 1)
        for _ in range(40):
            b.step(0.1)
        hit[kind] = (walker["hp"] < walker["max"] or near["hp"] < near["max"], flyer["hp"] < flyer["max"],
                     walker["slow"] > 0 or near["slow"] > 0)
    check("tower: ground towers miss flyers, missiles only hit them", hit["cannon"][:2] == (True, False)
          and hit["missile"][:2] == (False, True) and hit["tesla"][:2] == (True, False)
          and hit["mortar"][:2] == (True, False), hit)
    check("tower: mages, lasers and frost hit, and frost slows", hit["mage"][0] and hit["laser"][0] and hit["frost"][2]
          and not hit["cannon"][2], hit)

    b = _battle(waves=2)                                 # a good defence wins, with gold for the waves
    b.gold = 9000
    for i, p in enumerate(b.pads):
        t = b.build(("arrow", "frost", "mage", "laser", "mine")[i % 5], p)
        while b.upgrade(t):
            pass
    gold = b.gold
    b.next_wave()
    check("tower: the next wave can't be called while one is still coming", not b.next_wave() and b.queue)
    while b.queue:
        b.step(0.5)
    b.next_wave()
    check("tower: calling early pays", any(e[0] == "wave" and e[1]["bonus"] == 20 for e in b.events))
    state = b.state()
    while not b.over and b.time < 300:
        b.step(0.5)
    mines = sum(t["kind"] == "mine" for t in b.towers)
    pays = [e[1]["pay"] for e in b.events if e[0] == "cleared"]
    check("tower: a good defence wins three stars", b.over == "won" and b.stars() == 3 and b.lives == 20)
    check("tower: waves and mines pay", len(pays) == 2 and pays[0] == 24 + mines * tower.stats("mine", 3)["pays"]
          and b.gold > gold, pays)
    from andopy_gui import saves
    again = _battle(waves=2)
    check("tower: a battle saves and loads", again.load(saves.decode(json.loads(json.dumps(saves.encode(state)))))
          and again.state() == state and not _battle(waves=3).load(state))


PLAYTOWER = PLAYSPACE.replace("hollowstar", "%(name)s").replace("space_play", "tower_play").replace("Flight", "Defence")


def _tower_ready(game):
    if game.state == "loading":
        while not game.loader.run():
            pass
        game._enter(game.loader.result)


def _at(game, x, z):
    """The pixel of a point on the ground."""
    return tuple(float(v) for v in procgen.project(game.cam, game.frame_, (x, 0.2, z)))


def test_tower_play():
    seen = {}

    def start(view, g):
        g["game"].go(0)
        _tower_ready(g["game"])

    def pads(game):
        """Two pads in plain view."""
        f = game.frame_
        ok = [p for p in game.battle.pads if 100 < _at(game, *p)[1] < f.height - 130 and _at(game, *p)[0] < 700]
        return ok[0], ok[-1]

    def tap(which, key):
        def go(view, g):
            game = g["game"]
            at = _at(game, *(pads(game)[which] if isinstance(which, int) else which(game)))
            harness.touch(view, "down", *at)
            harness.touch(view, "up", *at)
            seen[key] = at
        return go

    def chosen(view, g):
        game = g["game"]
        seen["pad"] = game.spot == pads(game)[0]
        game.choose("arrow")
        seen["shown"] = game.pick == "arrow" and not game.battle.towers
        game.choose("arrow")
        seen["built"] = [t["kind"] for t in game.battle.towers] == ["arrow"] and game.pick is None
        game.choose("cannon")                      # now the other way about: the tower, then the pad

    def placed(view, g):
        game = g["game"]
        seen["placed"] = [(t["kind"], t["pos"]) for t in game.battle.towers][1:] == [("cannon", pads(game)[1])]

    def picked(view, g):
        game = g["game"]
        seen["sel"] = game.sel is game.battle.towers[0]
        game.battle.gold = 400
        game.upgrade()
        seen["level"] = game.battle.towers[0]["level"]
        game.sel = None
        game.next_wave()
        track, at = game.battle.track, game.battle.towers[0]["pos"]
        near = min(range(int(track.length)), key=lambda d: math.dist(track.at(d)[:2], at))
        game.battle.spawn("boss", d=near)["hp"] = 1.0
        seen["gold"] = game.battle.gold
        seen["target"], seen["dist"] = list(game.target), game.dist

    def fought(view, g):
        game = g["game"]
        seen["kills"], seen["said"] = game.battle.kills, game.flags.get("seen")
        seen["paid"] = game.battle.gold - seen["gold"]
        seen["errors"] = list(game.scripts.errors)

    def drag(view, g):
        harness.touch(view, "down", 480, 250)
        for i in range(1, 6):
            harness.touch(view, "move", 480 - i * 20, 250)
        harness.touch(view, "up", 380, 250)

    def dragged(view, g):
        game = g["game"]
        seen["panned"] = game.target[0] - seen["target"][0]
        game.battle.lives = 1
        game.battle.towers, c = [], game.battle.spawn("slime")
        c["d"] = game.battle.track.length - 0.1

    def lost(view, g):
        game = g["game"]
        seen["over"] = game.battle.over
        game.go(0)
        _tower_ready(game)
        game.battle.over = None
        game.battle.wave, game.battle.open_waves = len(game.battle.waves), []
        game.step(0.05)
        seen["won"], seen["stars"] = game.battle.over, dict(game.stars)

    r = harness.run(program("play_tower.py", PLAYTOWER % {"work": WORK, "name": "starling"}), frames=150,
                    size=(960, 540), save={3: shot("maker_tower_title.png"), 40: shot("maker_tower.png"),
                                           146: shot("maker_tower_end.png")},
                    script={4: [start], 8: [tap(0, "a")], 12: [chosen], 16: [tap(1, "b")], 20: [placed],
                            24: [tap(lambda game: game.battle.towers[0]["pos"], "c")], 28: [picked],
                            110: [fought, drag], 116: [dragged], 126: [lost]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("tower play: it runs", r.frames == 150)
    check("tower play: tap a pad, see a tower's reach, build it", seen.get("pad") and seen.get("shown")
          and seen.get("built"), seen)
    check("tower play: or choose one and tap where it goes", seen.get("placed"), seen)
    check("tower play: tap a tower to upgrade it", seen.get("sel") and seen.get("level") == 2, seen)
    check("tower play: the towers fight, and kills pay", seen.get("kills", 0) >= 1 and seen.get("paid", 0) >= 120, seen)
    check("tower play: no script errors", seen.get("errors") == [], seen)
    check("tower play: a drag looks round", seen.get("panned", 0) > 1, seen)
    check("tower play: lost, played again and won", seen.get("over") == "lost" and seen.get("won") == "won"
          and seen.get("stars") == {"The Gate Road": 3}, seen)
    for name in ("maker_tower.png", "maker_tower_end.png"):
        check(f"tower play: {name} is drawn", busy(shot(name)) > 10)


def test_tower_mouse():
    seen = {}

    def start(view, g):
        game = g["game"]
        game.go(3)
        _tower_ready(game)
        game.keys.set_mode("mouse", save_it=False)
        game.battle.gold = 900

    def click(b=1):
        def go(view, g):
            game = g["game"]
            x, y = seen["at"] = _at(game, *max(game.battle.pads, key=lambda p: -abs(p[0]) - abs(p[1])))
            harness.mouse(view, "press", x, y, b=b)
            harness.mouse(view, "release", x, y, b=b)
        return go

    def built(view, g):
        game = g["game"]
        seen["built"], seen["dist"] = [t["kind"] for t in game.battle.towers], game.dist
        seen["held"] = game.pick
        harness.mouse(view, "press", 480, 270, b=3)
        harness.mouse(view, "release", 480, 270, b=3)
        harness.mouse(view, "wheel", 480, 270, d=2)

    def after(view, g):
        game = g["game"]
        seen["let_go"], seen["closer"], seen["wave"] = game.pick is None, game.dist < seen["dist"], game.battle.wave
        seen["speed"], seen["x"] = game.speed, game.target[0]

    def ended(view, g):
        seen["moved"], seen["paused"] = g["game"].target[0] - seen["x"], g["game"].paused

    harness.run(program("mouse_tower.py", PLAYTOWER % {"work": WORK, "name": "starling"}), frames=60, size=(960, 540),
                save={58: shot("maker_tower_mouse.png")},
                script={4: [start], 8: [("key", "3")], 12: [click()], 18: [built], 22: [("key", "space"), ("key", "f")],
                        26: [after, ("keydown", "d")], 40: [("keyup", "d"), ("key", "p")], 44: [ended]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("tower mouse: 3 and a click build a mage, still in hand", seen.get("built") == ["mage"]
          and seen.get("held") == "mage", seen)
    check("tower mouse: right click lets go, the wheel zooms", seen.get("let_go") and seen.get("closer"), seen)
    check("tower mouse: Space calls the wave, F is faster", seen.get("wave") == 1 and seen.get("speed") == 2, seen)
    check("tower mouse: D looks right, P pauses", seen.get("moved", 0) > 1 and seen.get("paused"), seen)


def test_saves_tower():
    def look(game):
        b = game.battle
        return {"map": b.spec["name"], "gold": b.gold, "wave": b.wave, "lives": b.lives, "creeps": len(b.creeps),
                "towers": [(t["kind"], t["level"], tuple(t["pos"]), t["mode"]) for t in b.towers],
                "stars": dict(game.stars), "seen": game.flags["seen"]}

    def change(game):
        game.stars = {"The Gate Road": 2}
        game.go(1)
        _tower_ready(game)
        b = game.battle
        b.gold = 500
        b.build("mage", b.pads[2])["mode"] = "strong"
        b.build("spikes", b.path_cells[1])
        b.next_wave()
        b.step(4.0)
        b.lives = 13
        game.flags["seen"] = ["slime"]
        return look(game)

    _saved("starling", change, look, first=6, frames=8)


def test_editor_tower():
    seen = {}

    def start(view, g):
        g["app"].open("starling", "starling")

    def finger(ed, *cells):
        """A finger over cells of the map, one after another."""
        from andopy_gui import touch
        d = ed.map_side
        x0, y0, k = d._box(ed.frame_, d.plan()["n"])
        pts = [(x0 + (c + 0.5) * k, y0 + (r + 0.5) * k) for c, r in cells]
        t = touch.Finger(5, *pts[0], 0.0)
        ed._down(t)
        for t.x, t.y in pts[1:]:
            ed._move(t)
        t.down = False
        ed._up(t)

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["designer"] = d is not None and ed.map_side is d
        ed.tab = "Maps"
        d.sel = 1
        d.plan()
        d.brush = "path"
        finger(ed, (0, 0), (0, 4), (6, 4), (3, 4), (3, 6))       # back three cells, then on
        seen["path"] = d.spec["path"]
        finger(ed, (3, 6), (3, 8))                                 # carried on from its end
        seen["longer"] = d.spec["path"][-1] == [3, 8] and d.spec["path"][0] == [0, 0]
        d.brush = "pad"
        finger(ed, (5, 5), (6, 5), (0, 2))                         # (the last is the path: left alone)
        k = d.plan()["kinds"]
        seen["pads"] = (k[5][5], k[5][6], k[2][0], sorted(d.spec["ground"]))
        d.spec["wave_list"] = [{"creeps": {"bat": 3}, "interval": 1.0, "hp_scale": 1.0}]

    def undo(view, g):
        ed = g["app"].editor
        ed.map_side.spec["name"] = "Elsewhere"

    def undone(view, g):
        ed = g["app"].editor
        ed.undo()
        seen["undone"] = ed.map_side.spec["name"] == "Saltpan Crossing"

    def play(view, g):
        g["app"].editor.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _tower_ready(game)
        b = game.battle
        seen["here"] = (game.index, b.waves, b.track.points[-1] == (-4.0, 16.0), game.slot)

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        seen["back"] = ed.game is None and ed.region.enabled
        seen["valid"] = proj.validate(ed.project.data)

    harness.run(program("edit_tower.py", EDIT % {"games": os.path.join(WORK, "games_tower")}), frames=84,
                size=(1000, 620),
                save={28: shot("maker_tower_edit.png"), 60: shot("maker_tower_edit_play.png")},
                script={5: [start], 15: [draw], 32: [undo], 44: [undone], 48: [play], 52: [playing], 64: [stop],
                        72: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor tower: it opens in its designer", seen.get("designer"), seen)
    check("editor tower: a path is drawn, and shortened by going back",
          seen.get("path") == [[0, r] for r in range(5)] + [[1, 4], [2, 4], [3, 4], [3, 5], [3, 6]], seen)
    check("editor tower: and carried on from its end", seen.get("longer"), seen)
    check("editor tower: pads are painted, but not over the path", seen.get("pads", ())[:3] == ("pad", "pad", "path")
          and "0,2" not in seen["pads"][3], seen)
    check("editor tower: undo", seen.get("undone"), seen)
    check("editor tower: play here plays the drawn map, unsaved", seen.get("here") ==
          (1, [{"creeps": {"bat": 3}, "interval": 1.0, "hp_scale": 1.0}], True, None), seen)
    check("editor tower: Esc comes back to the editor", seen.get("back") and seen.get("valid") == [], seen)
    for name in ("maker_tower_edit.png", "maker_tower_edit_play.png"):
        check(f"editor tower: {name} is drawn", busy(shot(name)) > 10)


# --------------------------------------------------------------------------- racing

def _racing(**track):
    d = proj.default_data("racing", "Race")
    d["racing"] = {"tracks": [dict({"name": "One", "style": "kart", "seed": 3, "laps": 1}, **track)]}
    return d, proj.racing_settings(d)


def _meet(st, index=0, limit=400):
    """A race the computer drives for the player, and how often each thing happened."""
    from andopy_gui.maker import racing
    m, seen = racing.Meet(st, index), {}
    m.autoplay = True
    while not m.over and m.time < limit:
        m.step(1 / 60)
        for what, _ in m.events:
            seen[what] = seen.get(what, 0) + 1
        m.events = []
    return m, seen


def test_racing_rules():
    from andopy_gui.maker import racing
    p = presets.make("larkspur")
    check("racing: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    d, st = _racing()
    m, seen = _meet(st)
    check("racing: five lights, the start, a lap and the flag", seen.get("lamp") == 5 and seen.get("go") == 1
          and seen.get("lap") == 1 and seen.get("finish") == 1, seen)
    check("racing: everybody finishes, and it's won or lost by place", m.over == ("won" if m.me.place <= 3 else "lost")
          and all(r.finished for r in m.racers), [(r.name, r.finished) for r in m.racers])
    pts = m.points()
    check("racing: points by place", [pts[r.name] for r in m.standings()] == [10, 8, 6, 5, 4, 3], pts)
    table = racing.season_table({"One": {"You": 6, "Ann": 10}, "Two": {"You": 10, "Ann": 6}, "Three": {"Bo": 1}})
    check("racing: a season adds up, you first in a tie", table == [("You", 16), ("Ann", 16), ("Bo", 1)], table)
    _, wet = _racing(weather="snow")
    slow, _ = _meet(wet)
    check("racing: snow makes a race slower", slow.standings()[0].finished > m.standings()[0].finished * 1.1,
          (slow.standings()[0].finished, m.standings()[0].finished))
    names = [[r["name"] for r in racing.rivals(st, st["tracks"][0], s)] for s in (0, 1)]
    check("racing: the same rivals at every race", names[0] == names[1] and len(set(names[0])) == 5, names)

    # by hand: the corners a seed gave make the same track, moved ones another, and bad ones say why
    spec = st["tracks"][0]
    was = racing.track(spec).length
    racing.bake(spec)
    check("racing: a track's corners make it again", abs(racing.track(spec).length - was) < was * 0.02,
          (was, racing.track(spec).length))
    check("racing: laid out by hand it's still valid", proj.validate(d) == [], proj.validate(d))
    spec["corners"] = [[0, 0, 10], [100, 0, 10]]
    check("racing: a bad layout says why", any("at least 3 corners" in e for e in proj.validate(d)), proj.validate(d))
    spec.update(corners=None, style="motorway", pace="mad", laps=0)
    bad = proj.validate(d)
    check("racing: other mistakes are named", all(any(w in e for e in bad) for w in ("style", "pace", "laps")), bad)


def _stage_ready(game):
    if game.state == "loading":
        while not game.loader.run():
            pass
        game._enter(game.loader.result)


PLAYSTAGES = """
import os
from andopy_gui import gl, imgui
from andopy_gui.maker import project, %(mod)s
p = project.new(os.path.join(%(work)r, "%(name)s_play"), preset="%(name)s")
view = gl.window(p.title)
ui = imgui.Renderer(view)
game = %(mod)s.%(cls)s(p, view, ui)
gl.run(view, game.frame)
"""


def test_racing_play():
    """Larkspur Cup: the title, the flyover skipped, driven by thumb and by keys, a win, and the next round open."""
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(4)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["intro"] = game.intro is not None and not game.meet.started

    def tap(view, g):
        harness.touch(view, "down", 480, 200, 1)

    def tapped(view, g):
        harness.touch(view, "up", 480, 200, 1)

    def lights(view, g):
        game = g["game"]
        seen["skipped"] = game.intro is None and tuple(game.cam.up) == (0.0, 1.0, 0.0)
        for _ in range(600):
            if not game.meet.started:
                game.step(1 / 60)
        harness.touch(view, "down", 860, 420, 2)                        # GAS

    def drive(view, g):
        game = g["game"]
        for _ in range(90):
            game.step(1 / 60)
        seen["speed"], seen["pedals"] = game.meet.me.speed, game.pedals
        game.view_k = 3                                                 # from the driver's seat
        harness.touch(view, "up", 860, 420, 2)
        harness.touch(view, "down", 672, 300, 3)                        # DRIFT
        game.keys.held.add("s")

    def brake(view, g):
        game = g["game"]
        me = game.meet.me
        seen["seat"] = (float(np.linalg.norm(game.cam.position - me.pos)) < 2.0, game.cam.fov)
        game.keys.tapped.add("c")
        game.controls(0.0)
        seen["out"] = (game.view_k, game.cam.fov)
        seen["brake"], seen["drift"] = game.pedals[:2], game.hand
        harness.touch(view, "up", 672, 300, 3)
        game.keys.held.discard("s")
        seen["marks"] = sorted(game.scripts.errors)
        game.meet.reset()
        seen["reset"] = (game.meet.me.speed, abs(game.meet.me.lateral) < 0.5)
        game.meet.autoplay = True

    def finish(view, g):
        game = g["game"]
        me = game.meet.me
        me.spec = dict(me.spec, vmax=me.spec["vmax"] * 1.3, accel=me.spec["accel"] * 2, grip=me.spec["grip"] * 1.6)
        game.meet.helper = type(game.meet.helper)(game.meet.track, me, skill=2.5)
        for _ in range(60 * 200):
            if not game.over:
                game.step(1 / 60)

    def end(view, g):
        game = g["game"]
        seen["over"], seen["place"] = game.meet.over, game.meet.me.place
        seen["stars"], seen["unlocked"] = dict(game.stars), game.unlocked(1)
        seen["season"], seen["flags"] = game.table()[0], dict(game.flags)
        seen["errors"] = list(game.scripts.errors)

    r = harness.run(program("play_racing.py", PLAYSTAGES % {"work": WORK, "name": "larkspur", "mod": "racing_play",
                                                            "cls": "Racing"}), frames=70, size=(960, 540),
                    save={24: shot("maker_racing.png"), 32: shot("maker_racing_cockpit.png"),
                          66: shot("maker_racing_end.png")},
                    script={4: [go], 6: [ready], 12: [tap], 14: [tapped], 20: [lights], 26: [drive], 34: [brake],
                            40: [finish], 60: [end]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("racing: it opens on its title, the first track open", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False, False], seen)
    check("racing: a flight round the track, skipped with a tap, the camera level after",
          seen.get("intro") and seen.get("skipped"), seen)
    check("racing: GAS drives", seen.get("speed", 0) > 5 and seen["pedals"][0] == 1.0, seen)
    check("racing: DRIFT is the handbrake", seen.get("drift") == 1.0, seen)
    check("racing: S brakes", seen.get("brake") == (0.0, 1.0), seen)
    check("racing: reset stands on the track", seen.get("reset") == (0.0, True), seen)
    check("racing: a win is worth three stars and opens the next", seen.get("over") == "won" and seen["place"] == 1
          and seen["stars"] == {"Pocket Kartway": 3} and seen["unlocked"], seen)
    check("racing: and leads the season", seen.get("season") == ("You", 10), seen)
    check("racing: the scripts ran without errors", seen.get("errors") == [], seen)
    check("racing: C steps from the driver's seat back to the chase view", seen.get("seat", (0,))[0]
          and seen["seat"][1] == 70.0 and seen.get("out") == (0, 68), seen)
    for name in ("maker_racing.png", "maker_racing_cockpit.png", "maker_racing_end.png"):
        check(f"racing: {name} is drawn", busy(shot(name)) > 10)


def test_saves_racing():
    def look(game):
        return {"stars": dict(game.stars), "table": game.table(), "races": game.races, "flags": dict(game.flags)}

    def change(game):
        game.stars = {"Pocket Kartway": 2}
        game.season, game.races = {"Pocket Kartway": {"You": 8, "Thianae": 10}}, 3
        game.flags["clean_laps"] = 4
        return look(game)

    _saved("larkspur", change, look, first=6, frames=8)


def _drag(ed, *pts, up=True):
    """A finger over the plane of an editor's canvas (maker.stages_edit.Canvas), one point after another."""
    from andopy_gui import touch
    d = ed.map_side
    pts = [d.px(ed.frame_, *p) for p in pts]
    t = touch.Finger(5, *pts[0], 0.0)
    ed._down(t)
    for t.x, t.y in pts[1:]:
        ed._move(t)
    t.down = False
    ed._up(t)


def test_editor_racing():
    seen = {}

    def start(view, g):
        g["app"].open("larkspur", "larkspur")

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        ed.tab = d.TAB
        c = d.corners()[4][:2]
        seen["seeded"] = d.spec["corners"] is None
        _drag(ed, c, (c[0] + 4, c[1] + 3))
        seen["moved"] = [round(b - a) for a, b in zip(c, d.spec["corners"][4][:2])]
        seen["chosen"], n = d.corner, len(d.spec["corners"])
        good = [list(c) for c in d.spec["corners"]]
        _drag(ed, d.corners()[4][:2], d.corners()[0][:2])           # onto another corner: refused
        seen["refused"] = d.spec["corners"] == good and "Not kept" in ed.msg
        d.add_corner()
        seen["added"] = (len(d.spec["corners"]) - n, d.corner)
        d.remove_corner()
        seen["removed"] = len(d.spec["corners"]) == n and d.corner is None
        x, y = d.centre
        _drag(ed, (x + 1, y + 1), (x + 21, y + 1))                    # nothing there: the view moves
        seen["panned"] = round(d.centre[0] - x)
        s = d.scale
        d.wheel(2)
        seen["zoomed"] = d.scale > s
        d.corner = 4

    def undo(view, g):
        ed = g["app"].editor
        ed.map_side.spec["laps"] = 9

    def undone(view, g):
        ed = g["app"].editor
        ed.undo()
        seen["undone"] = ed.map_side.spec["laps"] == 3 and ed.map_side.spec["corners"] is not None

    def play(view, g):
        g["app"].editor.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        spec = g["app"].editor.map_side.spec
        seen["here"] = (game.index, game.intro, game.slot, game.meet.track.by_hand, len(game.meet.racers))
        seen["same"] = game.meet.track.corners[4][:2] == spec["corners"][4][:2]

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)

    harness.run(program("edit_racing.py", EDIT % {"games": os.path.join(WORK, "games_racing")}), frames=76,
                size=(1000, 620), save={28: shot("maker_racing_edit.png")},
                script={5: [start], 15: [draw], 32: [undo], 44: [undone], 48: [play], 52: [playing], 60: [stop],
                        68: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor racing: dragging a corner lays the track out by hand", seen.get("seeded")
          and seen.get("moved") == [4, 3] and seen["chosen"] == 4, seen)
    check("editor racing: a layout that can't be raced on isn't kept", seen.get("refused"), seen)
    check("editor racing: corners are added and taken out", seen.get("added") == (1, 5) and seen["removed"], seen)
    check("editor racing: the view pans and zooms", seen.get("panned") == -20 and seen["zoomed"], seen)
    check("editor racing: a change can be undone", seen.get("undone"), seen)
    check("editor racing: Play here races on it", seen.get("here") == (0, None, None, True, 6) and seen["same"], seen)
    check("editor racing: and back, still valid", seen.get("back") and seen.get("valid") == [], seen)
    check("editor racing: it's drawn", busy(shot("maker_racing_edit.png")) > 10)


# --------------------------------------------------------------------------- platformer

def _flat(width=30, **kw):
    """A platformer project with one level of flat ground, and its settings."""
    from andopy_gui.maker import platformer
    d = proj.default_data("platformer", "Run")
    d["platformer"] = {"levels": [dict({"name": "One"}, **kw)]}
    st = proj.platformer_settings(d)
    platformer.blank(st["levels"][0], width, 20)
    return d, st, st["levels"][0]


def _cell(spec, c, r, tile, inside=None):
    spec["grid"][r] = spec["grid"][r][:c] + tile + spec["grid"][r][c + 1:]
    if inside:
        spec["blocks"][f"{c},{r}"] = inside


def _run(st, seconds=1.0, until="", run=None, **held):
    """A run (a new one, or on from run) with keys held: (run, the names of what happened)."""
    from andopy_gui.maker import platformer
    run = run or platformer.Run(st, 0)
    seen = []
    for _ in range(int(seconds * 60)):
        run.step(1 / 60, **held)
        seen += [e[0] for e in run.events]
        run.events = []
        if run.over or until and until in seen:
            break
    return run, seen


def test_platformer_rules():
    from andopy_gui.maker import platformer
    p = presets.make("thistledown")
    check("platformer: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    levels = p.data["platformer"]["levels"]
    check("platformer: its level by hand can be won", platformer.check(levels[0]) == "", platformer.check(levels[0]))
    st = proj.platformer_settings(p.data)
    won = {}
    for k in (0, 1):
        run = platformer.Run(st, k, bot=True)
        run, seen = _run(st, 120, run=run)
        won[k] = (run.over, run.stars(), "checkpoint" in seen)
    check("platformer: the planner plays them to the goal", all(w[0] == "won" and w[1] >= 1 and w[2]
                                                               for w in won.values()), won)
    spec = levels[1]
    before = platformer.level(spec)
    platformer.bake(spec)
    after = platformer.level(spec)
    check("platformer: laid out by hand a level stays as it was", before.grid == after.grid
          and before.blocks == after.blocks and len(before.entities) == len(after.entities))

    # what's met on flat ground (ground at row 16): coins, blocks, foes, spikes, water, falling, the time
    d, st, spec = _flat()
    spec["things"] += [{"kind": "coin", "x": 5.5, "y": 15.5}, {"kind": "gem", "x": 6.5, "y": 15.5}]
    run, seen = _run(st, 6, move=1)
    check("platformer: coins, a gem and the goal", run.over == "won" and run.got["coins"] == 1 and run.stars() == 3
          and seen == ["coin", "gem", "won"], (seen, run.got))
    _cell(spec, 2, 12, "$", "shield")
    run, seen = _run(st, 1.2, jump=True)
    check("platformer: a bonus block gives a shield", "bump" in seen and run.items, seen)
    run.body.y = 12.0                                         # (on top of the block, where it hangs)
    run, seen = _run(st, 0.1, run=run)
    check("platformer: which is picked up", run.shield and "item" in seen, seen)
    run.safe = 0.0
    run.hurt("test")
    check("platformer: and takes a hit", not run.shield and run.hearts == 3 and run.safe > 1)
    spec["things"].append({"kind": "foe", "type": "walker", "x": 9.5, "y": 16.0})
    run = platformer.Run(st, 0)
    run.safe = 0.0                                             # (the first second is safe)
    run, seen = _run(st, 4, "hurt", run=run, move=1)
    check("platformer: walking into a foe hurts", "hurt" in seen and run.hearts == 2, seen)
    run = platformer.Run(st, 0)
    run.body.x, run.body.y, run.body.vy, run.body.on_ground = run.foes[0].x, 13.0, 5.0, False
    run, seen = _run(st, 1, "stomp", run=run)
    check("platformer: landing on one beats it", "stomp" in seen and run.got["foes"] == 1 and run.hearts == 3, seen)
    st["lives"] = 2
    for r in range(16, 20):
        for c in range(12, 18):
            _cell(spec, c, r, "w" if r else ".")
    spec["things"] = [e for e in spec["things"] if e["kind"] != "foe"]
    spec["things"].append({"kind": "checkpoint", "x": 9.5, "y": 16.0})
    run, seen = _run(st, 5, "back", move=1)
    check("platformer: water costs a life, and back to the checkpoint", run.lives == 1 and "splash" in seen
          and run.respawn == (9.5, 16.0) and abs(run.body.x - 9.5) < 1, (seen, run.lives, run.respawn))
    keep = json.loads(json.dumps(run.state()))
    again = platformer.Run(st, 0)
    check("platformer: a run carries on from its state", again.load(keep) and again.lives == 1
          and again.respawn == (9.5, 16.0) and again.state() == run.state(), keep)
    run, seen = _run(st, 5, run=run, move=1)
    check("platformer: the last life ends it", run.over == "lost" and run.stars() == 0, seen)
    check("platformer: a pool too wide to jump can't be won", "can't be reached" in platformer.check(spec),
          platformer.check(spec))
    spec["time"] = 2
    run, seen = _run(st, 5)
    check("platformer: out of time", run.over == "lost" and run.time < 2.1, run.time)
    check("platformer: a changed level isn't carried on", not again.load(dict(keep, key="other")))

    platformer.resize(spec, 40)
    goal = [e for e in spec["things"] if e["kind"] == "goal"][0]
    check("platformer: made longer, the goal goes with the end", len(spec["grid"][0]) == 40 and goal["x"] == 37.5)
    spec["things"] = [e for e in spec["things"] if e["kind"] != "goal"] + [{"kind": "decor", "x": 3.5, "y": 16.0,
                                                                          "name": "lamp"}]
    check("platformer: mistakes are named", any("no decor 'lamp'" in e for e in proj.validate(d)), proj.validate(d))
    spec["things"].pop()
    check("platformer: a goal is needed", any("needs one goal" in e for e in proj.validate(d)), proj.validate(d))


def test_platformer_play():
    """Thistledown Trail: run by touch and by keys, hearts and pauses, a win by the planner, and the next open."""
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["x"] = game.run.body.x
        harness.touch(view, "down", 170, 460, 1)                        # right

    def ran(view, g):
        game = g["game"]
        for _ in range(20):
            game.step(1 / 60)
        seen["ran"] = game.run.body.x
        harness.touch(view, "up", 170, 460, 1)
        harness.touch(view, "down", 860, 440, 2)                        # JUMP

    def jumped(view, g):
        game = g["game"]
        seen["jumped"] = game.want[1] and game.run.body.y
        harness.touch(view, "up", 860, 440, 2)
        game.keys.held.add("a")

    def back(view, g):
        game = g["game"]
        seen["left"] = game.want[0]
        game.keys.held.discard("a")
        game.keys.tapped.add("p")

    def paused(view, g):
        game = g["game"]
        seen["paused"] = game.paused
        t = game.run.time
        game.step(0.1)
        seen["still"] = game.run.time == t
        game.paused = False
        game.run.safe = 0.0
        game.run.hurt("test")

    def watch(view, g):
        game = g["game"]
        seen["hearts"] = game.run.hearts
        game.watch = True
        game.go(0)
        _stage_ready(game)
        game.step(0.05)
        for _ in range(60 * 60):
            if not game.over:
                game.step(1 / 60)

    def end(view, g):
        game = g["game"]
        seen["over"], seen["stars"], seen["open"] = game.run.over, dict(game.stars), game.unlocked(1)
        seen["saved"] = game.slot.read()["stars"]
        seen["told"], seen["errors"] = game.flags.get("told"), list(game.scripts.errors)

    r = harness.run(program("play_platformer.py", PLAYSTAGES % {
        "work": WORK, "name": "thistledown", "mod": "platformer_play", "cls": "Platformer"}), frames=66,
        size=(960, 540), save={18: shot("maker_platformer.png"), 62: shot("maker_platformer_end.png")},
        script={4: [go], 6: [ready], 12: [ran], 16: [jumped], 22: [back], 28: [paused], 34: [watch], 56: [end]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("platformer: it opens on its title", seen.get("title") == "title", seen)
    check("platformer: the right button runs", seen.get("ran", 0) > seen.get("x", 99) + 1, seen)
    check("platformer: JUMP jumps", seen.get("jumped") and seen["jumped"] < 16, seen)
    check("platformer: A runs left", seen.get("left") == -1, seen)
    check("platformer: P pauses", seen.get("paused") and seen.get("still"), seen)
    check("platformer: a knock costs a heart", seen.get("hearts") == 2, seen)
    check("platformer: the goal opens the next, and is saved", seen.get("over") == "won" and seen["open"]
          and seen["saved"] == seen["stars"] == {"First Steps": seen["stars"].get("First Steps", 0)}, seen)
    check("platformer: the scripts ran without errors", seen.get("told") and seen.get("errors") == [], seen)
    for name in ("maker_platformer.png", "maker_platformer_end.png"):
        check(f"platformer: {name} is drawn", busy(shot(name)) > 10)


def test_saves_platformer():
    def look(game):
        run = game.run
        return {"level": run.spec["name"], "lives": run.lives, "respawn": tuple(run.respawn), "got": dict(run.got),
                "coins": len(run.coins), "bricks": sum(r.count("B") for r in run.level.grid),
                "stars": dict(game.stars), "told": game.flags.get("told")}

    def change(game):
        run = game.run
        run.lives, run.got["coins"] = 3, 2
        run.coins = run.coins[2:]
        run.level.hit_block(27, 12)
        cp = run.checkpoints[0]
        cp["reached"], run.respawn = True, (cp["x"], cp["y"])
        game.stars, game.flags["told"] = {"Hollow Way": 1}, True
        return look(game)

    _saved("thistledown", change, look, first=6, frames=8)


def test_editor_platformer():
    seen = {}

    def start(view, g):
        g["app"].open("thistledown", "thistledown")

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        ed.tab = d.TAB
        spec = d.spec
        d.brush = "X"
        _drag(ed, (4.5, 12.5), (5.5, 12.5), (6.5, 12.5))
        seen["row"] = spec["grid"][12][3:8]
        d.brush = "$"
        _drag(ed, (9.5, 12.5))
        seen["bonus"] = spec["blocks"].get("9,12")
        d.brush = "."
        _drag(ed, (9.5, 12.5), (8.5, 15.5))                          # the bonus block, then a coin
        seen["cleared"] = ("9,12" not in spec["blocks"] and spec["grid"][12][9] == "."
                           and not any(e["kind"] == "coin" and e["x"] == 8.5 for e in spec["things"]))
        d.brush, d.foe = "foe", "hopper"
        _drag(ed, (24.5, 15.5))
        foe = spec["things"][d.pick]
        seen["foe"] = (foe["type"], foe["x"], foe["y"])
        d.brush = "look"
        _drag(ed, (24.5, 15.5), (25.5, 15.5))                        # the picked one moves
        seen["foe moved"] = foe["x"]
        d.brush = "goal"
        _drag(ed, (76.5, 15.5))
        seen["goals"] = [e["x"] for e in spec["things"] if e["kind"] == "goal"]
        d.brush = "look"
        x = d.centre[0]
        d.pick = None
        _drag(ed, (30.5, 5.5), (25.5, 5.5))
        seen["panned"] = round(d.centre[0] - x)

    def wait(view, g):
        """The level is tried off to the side: given time, it says there's a way."""
        import time
        d = g["app"].editor.map_side
        g["app"].editor.t += 5
        end = time.time() + 40
        while d.way() is None and time.time() < end:
            time.sleep(0.05)
        seen["way"] = len(d.way() or [])

    def second(view, g):
        """A level still from its seed is laid out by hand by painting on it."""
        import time
        d = g["app"].editor.map_side
        d.sel = 1
        d.chosen()
        end = time.time() + 40
        while not d.ready and time.time() < end:
            time.sleep(0.05)

    def painted(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["seeded"] = d.spec["grid"] is None
        d.brush = "="
        _drag(ed, (20.5, 4.5))
        seen["by hand"] = d.spec["grid"] is not None and d.spec["grid"][4][20] == "="

    def undone(view, g):
        ed = g["app"].editor
        ed.undo()
        seen["undone"] = ed.map_side.spec["grid"] is None
        ed.map_side.sel = 0

    def play(view, g):
        g["app"].editor.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = (game.index, game.slot, "".join(game.run.level.grid[12][3:8]), len(game.run.foes))

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)

    harness.run(program("edit_platformer.py", EDIT % {"games": os.path.join(WORK, "games_platformer")}), frames=110,
                size=(1100, 620),
                save={34: shot("maker_platformer_edit.png"), 52: shot("maker_platformer_edit2.png")},
                script={5: [start], 15: [draw], 24: [wait], 38: [second], 44: [painted], 74: [undone], 80: [play],
                        84: [playing], 92: [stop], 100: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor platformer: tiles are painted along a drag", seen.get("row") == ".XXX.", seen)
    check("editor platformer: a bonus block holds a coin; Clear takes blocks and things", seen.get("bonus") == "coin"
          and seen.get("cleared"), seen)
    check("editor platformer: a foe is put down and dragged", seen.get("foe") == ("hopper", 24.5, 16.0)
          and seen["foe moved"] == 25.5, seen)
    check("editor platformer: there's one goal, and it moves", seen.get("goals") == [76.5], seen)
    check("editor platformer: the view pans", seen.get("panned") == 5, seen)
    check("editor platformer: the level is tried, and a way found", seen.get("way", 0) > 5, seen)
    check("editor platformer: painting lays a seed's level out by hand", seen.get("seeded")
          and seen.get("by hand"), seen)
    check("editor platformer: which can be undone", seen.get("undone"), seen)
    check("editor platformer: Play here plays it", seen.get("here", ())[:3] == (0, None, ".XXX."), seen)
    check("editor platformer: and back, still valid", seen.get("back") and seen.get("valid") == [], seen)
    for name in ("maker_platformer_edit.png", "maker_platformer_edit2.png"):
        check(f"editor platformer: {name} is drawn", busy(shot(name)) > 10)


# --------------------------------------------------------------------------- titans

def _pictured(ask):
    """Waits for a picture an editor makes off to the side."""
    until = time.time() + 60
    while ask() is None and time.time() < until:
        time.sleep(0.02)


def _titan(**mission):
    d = proj.default_data("titan", "Titan")
    d["titan"] = {"missions": [dict({"name": "One", "seed": 3}, **mission)]}
    return d, proj.titan_settings(d)


def _fight(st, limit=600):
    """A mission fought by the computer: (the battle, how often each thing happened)."""
    from andopy_gui.maker import titan
    b, seen = titan.Battle(titan.mission(st, 0)), {}
    while not b.over and b.time < limit:
        b.step(1 / 30, **b.helper())
        for what, _ in b.events:
            seen[what] = seen.get(what, 0) + 1
        b.events.clear()
    return b, seen


def test_titan_rules():
    from andopy_gui.maker import titan
    p = presets.make("stonewake")
    check("titans: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    d, st = _titan(waves=2)
    b, seen = _fight(st)
    check("titans: the computer beats two waves", b.over == "won" and seen.get("wave") == 2 and seen.get("clear") == 2
          and seen.get("kill") == b.kills, (b.over, seen))
    _, st = _titan(goal="reach", count=2, waves=0)
    b, seen = _fight(st)
    check("titans: it walks to every mark", b.over == "won" and seen.get("mark") == 2, (b.over, seen))
    _, st = _titan(goal="destroy", count=2, waves=0)
    b, seen = _fight(st)
    check("titans: it destroys the bunkers", b.over == "won" and b.kills == 2 and not b.alive("bunker"), (b.over, seen))
    _, st = _titan(goal="defend", waves=1)
    b = titan.Battle(titan.mission(st, 0))
    while not b.over and b.time < 1500:
        b.step(1 / 15)
        b.events.clear()
    check("titans: left alone, it's lost", b.over == "lost", (b.over, b.time, b.base_health, b.hull))

    # the player's right is the way +x goes when facing -z
    b = titan.Battle(titan.mission(_titan(waves=1)[1], 0))
    was = b.heading
    for _ in range(60):
        b.step(1 / 30, turn=1.0)
    check("titans: right turns right", -60 < (b.heading - was + 180) % 360 - 180 < -5, (was, b.heading))
    x, z, (fx, fz) = b.x, b.z, b.forward()
    for _ in range(60):
        b.step(1 / 30, ahead=1.0)
    check("titans: forward goes forward", (b.x - x) * fx + (b.z - z) * fz > 10, (x, z, b.x, b.z))

    # by hand, and mistakes
    d, st = _titan(goal="reach", marks=[[300, 0], [300, 400]], start=[0, 0, 90], wave_list=[{"tank": 2}])
    b = titan.Battle(titan.mission(st, 0))
    check("titans: places and waves by hand", b.marks == [(300, 0), (300, 400)] and (b.x, b.z, b.heading) == (0, 0, 90)
          and b.waves == [{"tank": 2}] and proj.validate(d) == [], (b.marks, b.waves, proj.validate(d)))
    s = json.loads(json.dumps(b.snapshot()))
    check("titans: a fight is only carried on in its own mission", s["key"] == titan.key(titan.mission(st, 0)), s)
    d["titan"]["missions"][0].update(titan="colossus", land="the moon", goal="sleep", wave_list=[{"duck": 1}])
    bad = proj.validate(d)
    check("titans: mistakes are named", all(any(w in e for e in bad) for w in ("titan", "land", "goal", "wave")), bad)


def test_titan_play():
    """Stonewake March: aboard first, then the chair; turning by thumb, firing by key, the bridge; and a win."""
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(5)]
        game.go(0)

    def ready(view, g):
        _stage_ready(g["game"])

    def aboard(view, g):
        game = g["game"]
        seen["aboard"] = (game.aboard, game.battle.time)
        game.deck_game.on_seat(None)

    def turn(view, g):
        game = g["game"]
        seen["seated"], seen["heading"] = not game.aboard, game.battle.heading
        harness.touch(view, "down", 150, 420, 1)
        harness.touch(view, "move", 215, 420, 1)                    # the thumb to the right

    def fire(view, g):
        game = g["game"]
        seen["turned"] = (game.battle.heading - seen["heading"] + 180) % 360 - 180
        harness.touch(view, "up", 215, 420, 1)
        e = game.battle.spawn("tank", *(p + 400 * d for p, d in zip((game.battle.x, game.battle.z),
                                                                    game.battle.forward())))
        e.health = 0.5
        game.keys.held.add("space")

    def bridge(view, g):
        game = g["game"]
        for _ in range(120):
            game.step(1 / 60)
        game.keys.held.discard("space")
        seen["kills"], seen["flags"] = game.battle.kills, dict(game.flags)
        game.keys.tapped.add("v")

    def finish(view, g):
        game = g["game"]
        seen["view"] = game.field.view_k
        b = game.battle
        for _ in range(30 * 400):
            if b.over:
                break
            b.step(1 / 30, **b.helper())
            b.events.clear()

    def end(view, g):
        game = g["game"]
        seen["over"], seen["stars"], seen["next"] = game.battle.over, dict(game.stars), game.unlocked(1)
        seen["errors"] = list(game.scripts.errors)

    r = harness.run(program("play_titan.py", PLAYSTAGES % {"work": WORK, "name": "stonewake", "mod": "titan_war",
                                                           "cls": "TitanWar"}), frames=130, size=(960, 540),
                    save={2: shot("maker_titanwar_title.png"), 26: shot("maker_titanwar_decks.png"),
                          52: shot("maker_titanwar.png"), 90: shot("maker_titanwar_bridge.png"),
                          128: shot("maker_titanwar_end.png")},
                    script={4: [go], 6: [ready], 28: [aboard], 34: [turn], 54: [fire], 78: [bridge], 92: [finish],
                            120: [end]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("titans: it opens on its title, the first mission open", seen.get("title") == "title"
          and seen.get("locked") == [True] + [False] * 4, seen)
    check("titans: the first mission starts aboard, and waits", seen.get("aboard") == (True, 0.0), seen)
    check("titans: the chair gives you the titan", seen.get("seated"), seen)
    check("titans: the thumb to the right turns it right", seen.get("turned", 0) < -0.5, seen)
    check("titans: Space fires, and the script counts", seen.get("kills") == 1 and seen["flags"].get("felled") == 1,
          seen)
    check("titans: V is the view from the bridge", seen.get("view") == 1, seen)
    check("titans: a win gives stars and opens the next", seen.get("over") == "won"
          and seen["stars"].get("Walking the Bounds", 0) >= 1 and seen["next"], seen)
    check("titans: the scripts ran without errors", seen.get("errors") == [], seen)
    for name in ("maker_titanwar_decks.png", "maker_titanwar.png", "maker_titanwar_bridge.png",
                 "maker_titanwar_end.png"):
        check(f"titans: {name} is drawn", busy(shot(name)) > 10)


def test_headset_seats():
    """In a headset: a made race's wheel, and a titan's two sticks, in the player's own hands."""
    seen = {}
    BY_HAND = """
import math
import numpy as np
from andopy_gui import vr
head = vr.Pretend(size=(320, 320))
stage = vr.start(view, head, samples=1)
stage.world.want = True


def homes(cab, *names):
    cs = [cab._holds[n] for n in names]
    return cs, [(c.at @ np.append(c._spot() if hasattr(c, "_spot") else (0, 0, 0), 1.0))[:3] for c in cs]


def put(side, x, y, z):
    head.grip[side] = head.aim[side] = vr.Pose((-x, y, -z), np.eye(3))
"""

    def program_of(name, mod, cls):
        text = PLAYSTAGES % {"work": WORK, "name": name, "mod": mod, "cls": cls}
        return text.replace("\ngl.run(", BY_HAND + "\ngl.run(", 1)

    def go(view, g):
        g["game"].slot.clear()
        g["game"].go(0)

    def ready(view, g):
        _stage_ready(g["game"])

    # the race
    def grid(view, g):
        game = g["game"]
        if game.intro is not None:
            game.intro.skip()
        for _ in range(600):
            if not game.meet.started:
                game.step(1 / 60)
        game.view_k = 3

    def rim(g, a):
        w = g["game"].cab._holds.controls[0]
        for side, b in ((0, a), (1, math.pi + a)):
            p = w.at @ np.array([math.cos(b) * w.r, math.sin(b) * w.r, 0.0, 1.0])
            g["put"](side, *p[:3])

    def reach(view, g):
        rim(g, 0.0)

    def grip(view, g):
        g["head"].squeeze[:] = [1.0, 1.0]

    def turn(view, g):
        rim(g, 0.5)

    def steered(view, g):
        game = g["game"]
        seen["wheel"], seen["hands"] = game.wheel, sorted(game.cab._holds.controls[0].hands)
        seen["race errors"] = list(game.scripts.errors)
        g["head"].buttons[0] = {"stick"}

    def pulled(view, g):
        seen["hand"] = g["game"].hand
        g["vr"].stop(view)

    r = harness.run(program("vr_racing.py", program_of("larkspur", "racing_play", "Racing")), frames=60,
                    size=(480, 270), script={4: [go], 6: [ready], 12: [grid], 20: [reach], 24: [grip], 30: [turn],
                                             44: [steered], 48: [pulled]})
    check("headset seats: a made race is steered by its wheel", r.error is None and seen.get("hands") == [0, 1]
          and seen["wheel"] > 0.1 and seen["hand"] == 1.0 and seen["race errors"] == [], (seen, r.error))

    # the titan
    def seat(view, g):
        game = g["game"]
        if game.aboard:
            game.deck_game.on_seat(None)
        game.keys.tapped.add("v")

    def near(view, g):
        g["sticks"], g["at"] = g["homes"](g["game"].field.cab, "stick_left", "stick_right")
        for side in (0, 1):
            g["put"](side, *g["at"][side])

    def lean(view, g):
        game, (x, y, z) = g["game"], g["at"][0]
        seen["held"], seen["was"] = [sorted(c.hands) for c in g["sticks"]], (game.battle.heading, game.battle.x,
                                                                             game.battle.z)
        long = g["sticks"][0].long
        g["put"](0, x - long * 0.2, y, z + long * 0.2)              # to the right, and ahead

    def shoot(view, g):
        b = g["game"].battle
        seen["turned"] = (b.heading - seen["was"][0] + 180) % 360 - 180
        seen["walked"] = math.hypot(b.x - seen["was"][1], b.z - seen["was"][2])
        b.fire_t = b.salvo_t = 99.0
        g["head"].trigger[1] = 1.0

    def salvo(view, g):
        b = g["game"].battle
        seen["fired"] = b.fire_t < 50, b.salvo_t < 50
        g["head"].trigger[:] = [1.0, 0.0]

    def end(view, g):
        seen["salvo"], seen["errors"] = g["game"].battle.salvo_t < 50, list(g["game"].scripts.errors)
        g["vr"].stop(view)

    r = harness.run(program("vr_titan.py", program_of("stonewake", "titan_war", "TitanWar")), frames=100,
                    size=(480, 270), script={4: [go], 6: [ready], 14: [seat], 24: [near], 27: [grip], 32: [lean],
                                             62: [shoot], 66: [salvo], 70: [end]})
    check("headset seats: a titan's sticks are held", r.error is None and seen.get("held") == [[0], [1]],
          (seen, r.error))
    check("headset seats: the left one walks and turns it", seen.get("turned", 0) < -0.2 and seen["walked"] > 0.5, seen)
    check("headset seats: a trigger for its guns, one for its missiles", seen.get("fired") == (True, False)
          and seen.get("salvo") and seen["errors"] == [], seen)


def test_saves_titan():
    def look(game):
        b = game.battle
        return {"stars": dict(game.stars), "wave": b.wave, "kills": b.kills, "hull": b.hull,
                "at": (round(b.x), round(b.z)), "index": game.index}

    def change(game):
        game.stars = {"Walking the Bounds": 3, "The Lights of Stonewake": 2}
        game.go(3)
        _stage_ready(game)
        b = game.battle
        b.wave, b.kills, b.hull, b.x, b.z, b.foes = 1, 4, 61.0, 120.0, -80.0, []
        return look(game)

    _saved("stonewake", change, look, first=6, frames=8)


def test_editor_titan():
    seen = {}

    def start(view, g):
        g["app"].open("stonewake", "stonewake")

    def draw(view, g):
        from andopy_gui.maker import titan
        ed = g["app"].editor
        d = ed.map_side
        ed.tab = d.TAB
        _pictured(d.ground)
        d._set_count(d.spec, 4)
        was = d.places()
        mark = was["marks"][1]
        spot = (mark[0] * 0.8, mark[1] * 0.8)
        _drag(ed, mark, spot)
        seen["mark"] = [round(a - b) for a, b in zip(d.spec["marks"][1], spot)]
        at = d.places()["start"]
        _drag(ed, d._nose(at), (at[0] - 400, at[1]))
        seen["turned"] = d.spec["start"][2]
        _drag(ed, at[:2], (at[0] + 200, at[1] + 100))
        seen["start"] = [a - b for a, b in zip(d.spec["start"], at)][:2]
        seen["others"] = d.places()["marks"][0] == was["marks"][0]
        d.spec["wave_list"].append({"bomber": 2})
        seen["battle"] = len(titan.Battle(titan.mission(d.st, 0)).marks)

    def play(view, g):
        g["app"].editor.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = (game.index, len(game.battle.marks), len(game.battle.waves), game.slot)

    def stop(view, g):
        game = g["app"].editor.game
        if game.aboard:
            game.sit()
        game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)
        ed.map_side.sel = 1
        ed.map_side.chosen()
        _pictured(ed.map_side.ground)

    harness.run(program("edit_titan.py", EDIT % {"games": os.path.join(WORK, "games_titan")}), frames=120,
                size=(1000, 620), save={48: shot("maker_titan_edit.png"), 118: shot("maker_titan_edit2.png")},
                script={5: [start], 15: [draw], 50: [play], 54: [playing], 66: [stop], 76: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor titan: a mark is dragged", seen.get("mark") == [0, 0], seen)
    check("editor titan: the titan's turned and moved, the marks stay", seen.get("turned") == 270
          and seen["start"] == [200, 100] and seen["others"], seen)
    check("editor titan: Play here plays it", seen.get("here") == (0, 4, 2, None) and seen["battle"] == 4, seen)
    check("editor titan: and back, still valid", seen.get("back") and seen.get("valid") == [], seen)
    for name in ("maker_titan_edit.png", "maker_titan_edit2.png"):
        check(f"editor titan: {name} is drawn", busy(shot(name)) > 10)


# --------------------------------------------------------------------------- planes and boats

def _voyage(**trip):
    d = proj.default_data("voyage", "Voyage")
    d["voyage"] = {"trips": [dict({"name": "One", "seed": 2, "sea": 1}, **trip)]}
    return d, proj.voyage_settings(d)


def _go(st, limit=900):
    """A trip made by the computer: (the trip, how often each thing happened)."""
    from andopy_gui.maker import voyage
    t, seen = voyage.Trip(st, 0), {}
    while not t.over and t.time < limit:
        t.step(1 / 30, t.helper())
        for what, _ in t.events:
            seen[what] = seen.get(what, 0) + 1
        t.events.clear()
    return t, seen


def test_voyage_rules():
    from andopy_gui.maker import voyage
    p = presets.make("tamarisk")
    check("voyage: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    for kind, goal, what, n in (("rib", "deliver", "delivered", 2), ("floatplane", "deliver", "delivered", 2),
                                ("highwing", "deliver", "delivered", 2), ("light_heli", "rescue", "aboard", 2),
                                ("dinghy", "course", "gate", 6), ("fighter", "course", "gate", 8)):
        d, st = _voyage(craft=kind, goal=goal, count=n)
        t, seen = _go(st)
        check(f"voyage: a {kind} makes its trip ({goal})", t.over == "won" and t.missed < 2
              and seen.get(what, 0) + t.missed == n and t.mishaps == 0 and proj.validate(d) == [],
              (t.over, seen, proj.validate(d)))
        if kind in ("floatplane", "highwing"):
            check(f"voyage: a {kind} takes off and lands each time", seen.get("takeoff") == 2
                  and seen.get("touchdown", 0) >= 2, seen)
    _, st = _voyage(craft="jetski", goal="course", count=5, rivals=3, pace="hard")
    t = voyage.Trip(st, 0)
    while t.time < 200 and not all(r.done for r in t.rivals):
        t.step(1 / 30)                                              # you stay at the start
    check("voyage: the rivals get round without you", all(r.done for r in t.rivals) and t.standing == 4,
          [r.done for r in t.rivals])
    _, st = _voyage(craft="rib", goal="deliver", time=20)
    t = voyage.Trip(st, 0)
    while t.time < 60 and not t.over:
        t.step(1 / 30)
    check("voyage: out of time is lost", t.over == "lost", (t.over, t.time))

    # which way the controls go: + is the player's right, headings grow to the left
    for kind in ("rib", "fighter", "light_heli"):
        _, st = _voyage(craft=kind, goal="course", count=5)
        t = voyage.Trip(st, 0)
        for _ in range(150):                                        # under way first
            t.step(1 / 30, t.helper())
        out = t.levers(1 / 30, stick=(1.0, 0.0))
        way = [out.get(k, 0.0) for k in (("rudder",) if kind == "rib" else ("roll",))]
        was = t.heading()
        for _ in range(45 if kind != "light_heli" else 1):
            t.step(1 / 30, t.levers(1 / 30, stick=(1.0, 0.0)))
        turned = (t.heading() - was + 180) % 360 - 180
        check(f"voyage: a {kind}'s stick to the right goes right", way[0] < 0 and (kind == "light_heli" or turned < -3),
              (way, turned))
    _, st = _voyage(craft="fighter", goal="course", count=5)
    t = voyage.Trip(st, 0)
    high = t.me.pos[1]
    for _ in range(60):
        t.step(1 / 30, t.levers(1 / 30, stick=(0.0, 1.0), power=1.0))
    check("voyage: stick up climbs", t.me.pos[1] > high + 5, (high, t.me.pos[1]))

    # by hand, saved and mistaken
    d, st = _voyage(craft="rib", goal="course", places=[[400, 0]], gates=[[0, 0, 0], [0, 90, 0], [-60, 160, 0]])
    t = voyage.Trip(st, 0)
    check("voyage: islands and gates by hand", len(t.islands) == 1 and len(t.gates) == 3 and t.begin[1] < 0
          and proj.validate(d) == [], (t.gates, t.begin, proj.validate(d)))
    a, b = _voyage(craft="rib", goal="deliver", count=3)[1], None
    t, seen = _go(a, limit=1)
    while t.done < 1:
        t.step(1 / 30, t.helper())
    b = voyage.Trip(a, 0)
    b.restore(json.loads(json.dumps(t.snapshot())))
    check("voyage: a trip is carried on from its last island", (b.done, b.home) == (1, t.jobs[0]["to"])
          and math.dist(b.pos(), t.pos()) < 60, (b.done, b.home, b.pos(), t.pos()))
    d["voyage"]["trips"][0].update(craft="bathtub", sea=9, gates=[[0, 0]], pace="mad")
    bad = proj.validate(d)
    check("voyage: mistakes are named", all(any(w in e for e in bad) for w in ("craft", "sea", "gates", "pace")), bad)
    d["voyage"]["trips"][0].update(craft="airliner", goal="rescue")
    check("voyage: an airliner can't pick people up", any("goal" in e for e in proj.validate(d)), proj.validate(d))


def test_voyage_play():
    """Tamarisk Mail: the count-in, a boat by thumb and keys, its views; the course won; then AUTO in the floatplane."""
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(6)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["count"] = game.count

    def off(view, g):
        game = g["game"]
        seen["waits"] = game.trip.time
        game.count = 0.01
        game.keys.held.add("w")

    def steer(view, g):
        game = g["game"]
        for _ in range(90):
            game.step(1 / 60)
        seen["speed"], seen["heading"] = game.trip.me.speed, game.trip.heading()
        seen["auto"] = game.can_auto
        harness.touch(view, "down", 150, 420, 1)
        harness.touch(view, "move", 215, 420, 1)                    # the thumb to the right

    def steered(view, g):
        game = g["game"]
        seen["turned"] = (game.trip.heading() - seen["heading"] + 180) % 360 - 180
        harness.touch(view, "up", 215, 420, 1)
        game.keys.held.discard("w")
        for _ in range(3):
            game.world.next_view()                                  # from the seat

    def home(view, g):
        game = g["game"]
        t = game.trip
        seen["inside"] = game.world.inside
        game.levers = lambda dt: t.helper()                         # the computer steers for you
        for _ in range(60 * 200):
            if game.ended:
                break
            game.step(1 / 60)
        seen["over"], seen["stars"], seen["next"] = t.over, dict(game.stars), game.unlocked(1)
        del game.levers

    def fly(view, g):
        game = g["game"]
        game.go(1)

    def flying(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["job"] = game.goal_words()
        game.keys.tapped.add("t")

    def lifted(view, g):
        game = g["game"]
        t = game.trip
        seen["on auto"] = t.auto
        for _ in range(60 * 200):
            if not t.auto:                                          # it hands back close by, low and slow
                break
            game.step(1 / 60)
        seen["handed"] = (t.me.pos[1], t.me.speed / t.about["stall"], math.dist(t.pos()[::2], t.bound_for().berth))
        game.levers = lambda dt: t.helper()
        for _ in range(60 * 200):
            if t.done:
                break
            game.step(1 / 60)
        del game.levers
        game.keys.tapped.add("t")
        game.controls(0.0)
        seen["done"], seen["flags"] = game.trip.done, dict(game.flags)
        for _ in range(60 * 45):
            game.step(1 / 60)

    def hands(view, g):
        game = g["game"]
        seen["high"] = game.trip.me.pos[1]
        game.keys.held.add("right")

    def end(view, g):
        game = g["game"]
        seen["hands"], seen["roll"] = not game.trip.auto, game.trip.me.roll
        seen["errors"] = list(game.scripts.errors)

    r = harness.run(program("play_voyage.py", PLAYSTAGES % {"work": WORK, "name": "tamarisk", "mod": "voyage_play",
                                                            "cls": "Voyages"}), frames=130, size=(960, 540),
                    save={2: shot("maker_voyage_title.png"), 14: shot("maker_voyage_start.png"),
                          44: shot("maker_voyage_seat.png"), 58: shot("maker_voyage_end.png"),
                          106: shot("maker_voyage_air.png")},
                    script={4: [go], 6: [ready], 18: [off], 22: [steer], 38: [steered], 46: [home], 60: [fly],
                            64: [flying], 72: [lifted], 108: [hands], 126: [end]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("voyage: it opens on its title, the first trip open", seen.get("title") == "title"
          and seen.get("locked") == [True] + [False] * 5, seen)
    check("voyage: a course is counted in", seen.get("count", 0) > 2 and seen.get("waits") == 0.0, seen)
    check("voyage: W opens the throttle, the thumb to the right turns right", seen.get("speed", 0) > 2
          and seen.get("turned", 0) < -2, seen)
    check("voyage: no AUTO on a course", seen.get("auto") is False, seen)
    check("voyage: V as far as her own seat", seen.get("inside"), seen)
    check("voyage: the course won opens the next", seen.get("over") == "won"
          and seen["stars"].get("Harbour Test", 0) >= 1 and seen["next"], seen)
    check("voyage: AUTO hands back near the island, low and slow", seen.get("on auto") and seen["handed"][0] < 90
          and seen["handed"][1] < 2.0 and seen["handed"][2] < 500, seen)
    check("voyage: the post is flown there", seen.get("done") == 1
          and seen["flags"].get("delivered") == 1 and seen.get("high", 0) > 5, seen)
    check("voyage: the stick takes over from AUTO, and right banks right", seen.get("hands")
          and seen["roll"] < -2, seen)
    check("voyage: the scripts ran without errors", seen.get("errors") == [], seen)
    for name in ("maker_voyage_start.png", "maker_voyage_seat.png", "maker_voyage_end.png", "maker_voyage_air.png"):
        check(f"voyage: {name} is drawn", busy(shot(name)) > 10)


def test_saves_voyage():
    def look(game):
        t = game.trip
        return {"stars": dict(game.stars), "done": t.done, "home": t.home, "time": round(t.time), "index": game.index,
                "wrecks": game.flags.get("wrecks")}

    def change(game):
        game.stars = {"Harbour Test": 3}
        game.go(1)
        _stage_ready(game)
        t = game.trip
        t.done, t.home, t.time = 1, t.jobs[0]["to"], 100.0
        game.flags["wrecks"] = 2
        return look(game)

    _saved("tamarisk", change, look, first=6, frames=8)


def test_editor_voyage():
    seen = {}

    def start(view, g):
        g["app"].open("tamarisk", "tamarisk")

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        ed.tab = d.TAB
        was = d.places()
        gate = was["gates"][2]
        _drag(ed, gate[:2], (gate[0] + 20, gate[1] - 15))
        seen["gate"] = [round(a - b) for a, b in zip(d.spec["gates"][2][:2], gate)]
        x, z = d.spec["gates"][2][:2]
        _drag(ed, (x, z))
        seen["picked"] = d.picked
        isle = was["places"][1]
        _drag(ed, isle, (isle[0] * 1.1, isle[1] * 1.1))
        seen["isle"] = [round(a - 1.1 * b) for a, b in zip(d.spec["places"][1], isle)]
        seen["course"] = d.places()["gates"][0] == was["gates"][0]
        at = d.places()["start"]
        _drag(ed, at, (at[0] + 30, at[1] + 30))
        seen["all"] = [round(a - b) for a, b in zip(d.places()["gates"][0], was["gates"][0])]
        d.picked = ("gate", 2)
        for k in range(4):
            _pictured(lambda: d.ground(k))  # noqa: B023  (called at once)

    def play(view, g):
        g["app"].editor.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        spec = g["app"].editor.map_side.spec
        seen["here"] = (game.index, game.slot, [list(q) for q in game.trip.gates] == spec["gates"])

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)
        d._set_craft(d.spec, "airliner")                            # each craft gets a goal it can have
        seen["high"] = all(q[2] > 20 for q in d.spec["gates"])
        d.sel = 3
        d.chosen()
        d._set_craft(d.spec, "highwing")
        seen["goal"] = d.spec["goal"]
        d._set_islands(d.spec, 3)
        d.sel = 4
        d.chosen()
        seen["still"] = proj.validate(ed.project.data)
        for k in range(5):
            _pictured(lambda: d.ground(k))  # noqa: B023  (called at once)

    harness.run(program("edit_voyage.py", EDIT % {"games": os.path.join(WORK, "games_voyage")}), frames=120,
                size=(1000, 620), save={48: shot("maker_voyage_edit.png"), 118: shot("maker_voyage_edit2.png")},
                script={5: [start], 15: [draw], 50: [play], 54: [playing], 62: [stop], 72: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor voyage: a gate is dragged, and tapped to choose it", seen.get("gate") == [20, -15]
          and seen["picked"] == ("gate", 2), seen)
    check("editor voyage: an island moves, the course stays", seen.get("isle") == [0, 0] and seen["course"], seen)
    check("editor voyage: the arrow moves the course as one", seen.get("all") == [30, 30, 0], seen)
    check("editor voyage: Play here makes the trip", seen.get("here") == (0, None, True), seen)
    check("editor voyage: and back, still valid", seen.get("back") and seen.get("valid") == [], seen)
    check("editor voyage: another craft gets heights and a goal that suit it", seen.get("high")
          and seen["goal"] == "deliver" and seen["still"] == [], seen)
    for name in ("maker_voyage_edit.png", "maker_voyage_edit2.png"):
        check(f"editor voyage: {name} is drawn", busy(shot(name)) > 10)


def test_farm_rules():
    from andopy_gui.maker import farm
    from procibattle import farmland as F
    p = presets.make("rookery")
    check("farm: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    st = proj.farm_settings(p.data)
    lands = [farm.make(spec) for spec in st["farms"]]
    check("farm: each begins with its goal still to do", all(a < b for a, b in map(farm.progress, lands, st["farms"])))
    hay, corn, herd, orders, lane = lands
    hay.sell("hay", 5)
    check("farm: bales sold count", farm.progress(hay, st["farms"][0]) == (5, 12)
          and "5 of 12 bales of hay sold, 6 days left" == farm.short(hay, st["farms"][0]),
          farm.short(hay, st["farms"][0]))
    lane.coins = 9999
    for f in lane.fields:
        lane.buy_field(f)
    check("farm: fields bought count", farm.progress(lane, st["farms"][4]) == (5, 5))
    check("farm: buying them all doesn't mind the count", farm.problems(dict(st["farms"][4], count=5000)) == [])
    check("farm: stars by the days", [farm.stars(st["farms"][0], d) for d in (1, 2, 3, 4)] == [3, 3, 2, 1])
    # a combine and a trailer, with a hand on each, bring the corn home in a day
    spec = st["farms"][1]
    comb, cart = corn.find("combine"), corn.find("utility")
    corn.at = cart.id
    corn.fetch(corn.find("trailer"))
    for u in (cart, comb):
        corn.bring(u, corn.fields[0])
    corn.at = 0
    corn.hire(comb, corn.fields[0])
    corn.hire(cart, corn.fields[0])
    while (comb.hand or cart.hand) and corn.hour < 21:
        corn.step(1 / 15)
    corn.collect("wheat")
    got, n = farm.progress(corn, spec)
    check("farm: the harvest is home in a day", got >= n, (got, n, corn.hour))
    # where fields can go
    every = farm.fields(dict(spec, fields=None))
    check("farm: the usual seven, as fields to move", len(every) == 7
          and F.problems({"fields": every}) == [], F.problems({"fields": every}))
    at = farm.room(every, 0, "yard", 10, 30)
    trial = [dict(f) for f in every]
    trial[0]["at"] = at
    check("farm: a field dragged onto the yard goes beside it", at is not None and F.problems({"fields": trial}) == [],
          at)
    three = [dict(F.FIELD, title=f"F{i}", side="far", at=a, along=60) for i, a in enumerate((-70, 20, 120))]
    check("farm: no room is no room", farm.room(three, None, "far", 0, 60) is None
          and farm.another(three)["side"] == "yard", farm.another(three))
    d = proj.default_data("farm", "Farm")
    d["farm"] = {"farms": [{"name": "One", "goal": "sell", "what": "beet", "crops": ["wheat"], "limit": -1,
                            "machines": ["classic", "plough"], "season": "monsoon"}, {"name": "One", "goal": "win"}]}
    bad = proj.validate(d)
    check("farm: mistakes are named", all(any(w in e for e in bad) for w in ("sugar beet", "limit", "season", "goal")),
          bad)


def test_farm_play():
    """Rookery Lane: the title, driving by keys and by thumb, the farm's pages, a night, the hay sold, and staying."""
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(5)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        me = game.yard.me
        seen["at"] = (me.x, me.z)
        game.keys.held.add("w")

    def driven(view, g):
        game = g["game"]
        me = game.yard.me
        seen["far"] = math.dist(seen["at"], (me.x, me.z))
        game.keys.held.discard("w")
        harness.touch(view, "down", 150, 420, 1)
        harness.touch(view, "move", 215, 420, 1)
        go_btn = game.yard.btn["go"].rect()
        harness.touch(view, "down", (go_btn[0] + go_btn[2]) / 2, (go_btn[1] + go_btn[3]) / 2, 2)
        seen["yaw"] = me.yaw

    def steered(view, g):
        game = g["game"]
        me = game.yard.me
        seen["turned"] = (me.yaw - seen["yaw"] + math.pi) % math.tau - math.pi
        harness.touch(view, "up", 215, 420, 1)
        harness.touch(view, "up", 900, 340, 2)
        game.keys.tapped.add("m")

    def pages(view, g):
        game = g["game"]
        seen["menu"], seen["stands"] = game.yard.state, game.farm.hour
        game.yard.tab = "Machines"

    def shut(view, g):
        game = g["game"]
        seen["stood"] = game.farm.hour == seen["stands"]
        game.keys.tapped.add("escape")

    def sleep(view, g):
        game = g["game"]
        seen["shut"] = game.yard.state, game.menu_open
        game.yard.sleep()

    def morning(view, g):
        game = g["game"]
        for _ in range(60 * 12):
            if game.yard.state == "play":
                break
            game.step(1 / 60)
        seen["day"] = game.farm.days
        game.farm.store["hay"] = 12
        game.farm.collect("hay")

    def won(view, g):
        game = g["game"]
        seen["ended"], seen["stars"], seen["next"] = game.ended, dict(game.stars), game.unlocked(1)

    def stay(view, g):
        game = g["game"]
        game.menu_open, game.ended, game.staying = False, None, True
        game.save()

    def stayed(view, g):
        game = g["game"]
        seen["stayed"] = game.ended, game.yard.goal, game.snapshot()["staying"]
        seen["errors"] = list(game.scripts.errors)

    r = harness.run(program("play_farm.py", PLAYSTAGES % {"work": WORK, "name": "rookery", "mod": "farm_play",
                                                          "cls": "Farms"}), frames=150, size=(960, 540),
                    save={2: shot("maker_farm_title.png"), 20: shot("maker_farm_start.png"),
                          66: shot("maker_farm_pages.png"), 112: shot("maker_farm_end.png"),
                          146: shot("maker_farm_stay.png")},
                    script={4: [go], 6: [ready], 34: [driven], 56: [steered], 60: [pages], 72: [shut], 76: [sleep],
                            84: [morning], 110: [won], 116: [stay], 148: [stayed]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("farm: it opens on its title, the first farm open", seen.get("title") == "title"
          and seen.get("locked") == [True] + [False] * 4, seen)
    check("farm: W drives", seen.get("far", 0) > 0.5, seen)
    check("farm: GO and the thumb to the right turn her right", seen.get("turned", 0) < -0.02, seen)
    check("farm: M opens the farm's pages, and time stands still", seen.get("menu") == "menu" and seen["stood"], seen)
    check("farm: Esc shuts them, and not into the menu", seen.get("shut") == ("play", False), seen)
    check("farm: a night goes by", seen.get("day") == 1, seen)
    check("farm: the hay sold wins it, and opens the next", seen.get("ended") == "won"
          and seen["stars"].get("Hay While It Shines") == 3 and seen["next"], seen)
    check("farm: you can stay on afterwards", seen.get("stayed") == (None, "", True), seen)
    check("farm: the scripts ran without errors", seen.get("errors") == [], seen)
    for name in ("maker_farm_start.png", "maker_farm_pages.png", "maker_farm_end.png", "maker_farm_stay.png"):
        check(f"farm: {name} is drawn", busy(shot(name)) > 10)


def test_saves_farm():
    def look(game):
        farm = game.farm
        return {"stars": dict(game.stars), "coins": round(farm.coins), "days": farm.days, "index": game.index,
                "herd": farm.herd, "titles": [f.title for f in farm.fields if f.owned], "jobs": game.flags.get("jobs")}

    def change(game):
        game.stars = {"Hay While It Shines": 3, "Harvest Home": 2}
        game.go(2)
        _stage_ready(game)
        game.farm.coins, game.farm.herd = 1500, 5
        game.farm.buy_field(game.farm.fields[2])
        game.farm.sleep()
        game.flags["jobs"] = ["sown"]
        return look(game)

    _saved("rookery", change, look, first=6, frames=8)


def test_editor_farm():
    seen = {}

    def start(view, g):
        g["app"].open("rookery", "rookery")

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        ed.tab = d.TAB
        _drag(ed, (30, -6), (30, 34))                               # down the lane
        seen["down"] = d.spec["fields"][0]["at"]
        seen["picked"] = d.picked
        fld = d.spec["fields"][0]
        a, top, b, low = d.box(fld)
        _drag(ed, (b, (top + low) / 2), (b + 12, (top + low) / 2))
        seen["wide"] = d.spec["fields"][0]["across"]
        _drag(ed, ((a + b) / 2, top), ((a + b) / 2, top - 10))
        f = d.spec["fields"][0]
        seen["long"] = f["along"], f["at"] - f["along"] / 2 - (seen["down"] - 20)
        _drag(ed, (30, 34), (-30, -30))                             # over the lane, where the yard is in the way
        f = d.spec["fields"][0]
        seen["over"], seen["fits"] = f["side"], proj.validate(ed.project.data)

    def play(view, g):
        g["app"].editor.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = (game.index, game.slot, game.farm.fields[0].w)

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)
        d.sel = 3
        d.chosen()
        seen["usual"] = d.spec["fields"] is None and len(d.fields()) == 7
        d.picked = 2
        d.change(2, title="Rushy Bottom", start="maize", grown=1.0)
        d._set_goal(d.spec, "coins")
        seen["named"] = d.spec["fields"][2]["title"], d.spec["count"], proj.validate(ed.project.data)

    harness.run(program("edit_farm.py", EDIT % {"games": os.path.join(WORK, "games_farm")}), frames=110,
                size=(1000, 620), save={40: shot("maker_farm_edit.png"), 106: shot("maker_farm_edit2.png")},
                script={5: [start], 15: [draw], 44: [play], 48: [playing], 60: [stop], 70: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor farm: a field is dragged down the lane", seen.get("down") == -34 and seen["picked"] == 0, seen)
    check("editor farm: its edges make it wider and longer", seen.get("wide") == 46 and seen["long"] == (50, 0), seen)
    check("editor farm: over the lane, it goes where there's room", seen.get("over") == "yard" and seen["fits"] == [],
          seen)
    check("editor farm: Play here farms it", seen.get("here") == (0, None, 46), seen)
    check("editor farm: and back, still valid", seen.get("back") and seen.get("valid") == [], seen)
    check("editor farm: the usual fields can be changed too", seen.get("usual")
          and seen["named"] == ("Rushy Bottom", 5000, []), seen)
    for name in ("maker_farm_edit.png", "maker_farm_edit2.png"):
        check(f"editor farm: {name} is drawn", busy(shot(name)) > 10)


def test_dive_rules():
    from andopy_gui.maker import dive
    p = presets.make("cuttlewick")
    check("dive: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    dives = proj.dive_settings(p.data)["dives"]
    seas = [dive.make(spec) for spec in dives]
    check("dive: each can be done, and is still to do", all(
        dive.check(spec, sea) == [] and dive.progress(sea, spec)[0] < dive.progress(sea, spec)[1]
        for spec, sea in zip(dives, seas)))
    post, snaps, jobs, band, _ = seas
    post.undock()
    check("dive: the marker's at a wreck with a letter", "Penny Stamp" in dive.advice(post, dives[0])[0]
          and dive.advice(post, dives[0])[1] is not None, dive.advice(post, dives[0]))
    post.logs += [1, 2]
    check("dive: with the known ones read, there's the sonar", dive.progress(post, dives[0]) == (2, 3)
          and "Ping" in dive.advice(post, dives[0])[0], dive.advice(post, dives[0]))
    snaps.photos.update(reef=2, crab=1)
    snaps.t += 60
    check("dive: photographs count by the kind", dive.short(snaps, dives[1]) == "2 of 6 kinds, 13 min left",
          dive.short(snaps, dives[1]))
    jobs.undock()
    check("dive: with no work yet, it's off to a board", "what work" in dive.advice(jobs, dives[2])[0])
    for f in band.sites[0].finds:
        f.got = True
    check("dive: a wreck stripped is a goal reached, whatever else there is", dive.progress(band, dives[3]) == (10, 10)
          and band.sites[1].left > 0)
    check("dive: stars by the minutes", [dive.stars(dives[0], m) for m in (1, 7, 9, 12)] == [3, 3, 2, 1])
    wrecks, bases = dive.layout(dive.make(dives[4]))
    hand = dict(dives[4], wrecks=wrecks, bases=bases)
    check("dive: the usual sea can be laid out by hand", len(wrecks) == 11 and dive.problems(hand) == [],
          dive.problems(hand))
    a, b = dive.make(dives[4]), dive.make(hand)
    check("dive: and it's all where it was", [(round(s.x), round(s.z)) for s in a.sites]
          == [(s.x, s.z) for s in b.sites])
    low = dict(dives[3], shop=False, gear={}, goal="strip")
    check("dive: what can't be done is said", any("torch" in w for w in dive.check(low)), dive.check(low))
    check("dive: a goal with nothing to count doesn't mind the count", dive.problems(dict(dives[0], count=1500)) == []
          and dive.problems(dict(dives[3], count=0)) == [])
    d = proj.default_data("dive", "Dive")
    d["dive"] = {"dives": [{"name": "One", "goal": "letters", "limit": -1, "boats": ["canoe"]},
                           {"name": "One", "goal": "win"}, {"name": "Three", "goal": "strip", "what": "The Moon"}]}
    bad = proj.validate(d)
    check("dive: mistakes are named", all(any(w in e for e in bad) for w in ("read", "limit", "boats", "goal", "Moon")),
          bad)


def test_dive_play():
    """Cuttlewick Sound: the title, a base, out to sea by keys and by thumb, the boat's pages, a letter, and staying."""
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(5)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["inside"] = game.sea.at, game.helm.inside is not None

    def off(view, g):
        game = g["game"]
        game.helm.cast_off()
        seen["at"] = (game.sea.x, game.sea.z)
        game.keys.held.add("w")

    def driven(view, g):
        game = g["game"]
        seen["far"] = math.dist(seen["at"], (game.sea.x, game.sea.z))
        game.keys.held.discard("w")
        harness.touch(view, "down", 150, 420, 1)
        harness.touch(view, "move", 215, 400, 1)
        up = game.helm.btn["up"].rect()
        harness.touch(view, "down", (up[0] + up[2]) / 2, (up[1] + up[3]) / 2, 2)
        seen["yaw"], seen["y"] = game.sea.heading, game.sea.y

    def steered(view, g):
        game = g["game"]
        seen["turned"] = (game.sea.heading - seen["yaw"] + math.pi) % math.tau - math.pi
        seen["rose"] = game.sea.y - seen["y"]
        harness.touch(view, "up", 215, 400, 1)
        up = game.helm.btn["up"].rect()
        harness.touch(view, "up", (up[0] + up[2]) / 2, (up[1] + up[3]) / 2, 2)
        game.keys.tapped.add("m")

    def pages(view, g):
        game = g["game"]
        seen["menu"], seen["stands"] = game.helm.state, game.sea.t
        game.helm.tab = "Chart"

    def shut(view, g):
        game = g["game"]
        seen["stood"] = game.sea.t == seen["stands"]
        game.keys.tapped.add("escape")

    def letter(view, g):
        game = g["game"]
        sea = game.sea
        seen["shut"] = game.helm.state, game.menu_open
        s = sea.sites[0]
        sea.x, sea.z = s.x + 25, s.z                                # beside the first wreck, its canister in the arms
        sea.y, sea.v = sea.ground.at(sea.x, sea.z) + 4, 0.0
        sea.logs.append(1)
        sea.events.append(("log", 1))

    def reading(view, g):
        game = g["game"]
        seen["page"] = game.helm.state, game.helm.page[0]
        game.keys.tapped.add("escape")

    def rest(view, g):
        game = g["game"]
        seen["read"] = game.helm.state, game.menu_open
        game.sea.logs += [2, 3]

    def won(view, g):
        game = g["game"]
        seen["ended"], seen["stars"], seen["next"] = game.ended, dict(game.stars), game.unlocked(1)

    def stay(view, g):
        game = g["game"]
        game.menu_open, game.ended, game.staying = False, None, True
        game.save()

    def stayed(view, g):
        game = g["game"]
        seen["stayed"] = game.ended, game.helm.goal, game.snapshot()["staying"]
        seen["errors"], seen["flags"] = list(game.scripts.errors), dict(game.flags)

    r = harness.run(program("play_dive.py", PLAYSTAGES % {"work": WORK, "name": "cuttlewick", "mod": "dive_play",
                                                          "cls": "Dives"}), frames=150, size=(960, 540),
                    save={2: shot("maker_dive_title.png"), 9: shot("maker_dive_base.png"),
                          20: shot("maker_dive_start.png"), 66: shot("maker_dive_pages.png"),
                          88: shot("maker_dive_letter.png"), 112: shot("maker_dive_end.png"),
                          146: shot("maker_dive_stay.png")},
                    script={4: [go], 6: [ready], 10: [off], 34: [driven], 56: [steered], 60: [pages], 72: [shut],
                            76: [letter], 90: [reading], 96: [rest], 110: [won], 116: [stay], 148: [stayed]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("dive: it opens on its title, the first dive open", seen.get("title") == "title"
          and seen.get("locked") == [True] + [False] * 4, seen)
    check("dive: it begins in a base", seen.get("inside") == ("reach", True), seen)
    check("dive: W drives", seen.get("far", 0) > 0.3, seen)
    check("dive: the thumb to the right turns her right, and UP rises", seen.get("turned", 0) < -0.01
          and seen.get("rose", 0) > 0.05, seen)
    check("dive: M opens the boat's pages, and time stands still", seen.get("menu") == "menu" and seen["stood"], seen)
    check("dive: Esc shuts them, and not into the menu", seen.get("shut") == ("play", False), seen)
    check("dive: a letter is read out", seen.get("page") == ("read", "The Penny Stamp") and seen["read"]
          == ("play", False), seen)
    check("dive: the last letter wins it, and opens the next", seen.get("ended") == "won"
          and seen["stars"].get("Second Post") == 3 and seen["next"], seen)
    check("dive: you can stay down afterwards", seen.get("stayed") == (None, "", True), seen)
    check("dive: the scripts ran without errors", seen.get("errors") == [] and seen["flags"].get("dives") == 1, seen)
    for name in ("base", "start", "pages", "letter", "end", "stay"):
        check(f"dive: maker_dive_{name}.png is drawn", busy(shot(f"maker_dive_{name}.png")) > 10)


def test_dive_out_of_time():
    """A dive's minutes are up: a nickel buys some more of them (andopy_gui.prizes), and without one it's lost."""
    from andopy_gui import prizes
    seen = {}

    def go(view, g):
        shelf = prizes.shelf()
        shelf.nickels, shelf.cube, shelf.toys = 2, 0, {}
        shelf.keep()
        g["game"].slot.clear()
        g["game"].list()[0]["limit"] = 12
        g["game"].go(0)

    def late(view, g):
        game = g["game"]
        if not seen:
            _stage_ready(game)
            game.helm.cast_off()
        game.sea.began = game.sea.t - 12 * 60 - 1

    def asked(say):
        def ask(view, g):
            seen["asked", say] = prizes.asking(), g["game"].ended
            prizes.answer(say)
        return ask

    def then(say):
        def look(view, g):
            seen["then", say] = g["game"].ended, prizes.shelf().read().nickels, g["game"].helm.goal
        return look

    r = harness.run(program("play_dive.py", PLAYSTAGES % {"work": WORK, "name": "cuttlewick", "mod": "dive_play",
                                                          "cls": "Dives"}), frames=40, size=(480, 270),
                    script={4: [go], 6: [late], 12: [asked(True)], 16: [then(True)], 18: [late], 24: [asked(False)],
                            28: [then(False)]})
    shelf = prizes.shelf()
    shelf.nickels = 0
    shelf.keep()
    check("dive: out of time asks for the nickel", seen.get(("asked", True)) == (True, None)
          and seen.get(("asked", False)) == (True, None), (seen, r.error))
    check("dive: which buys three minutes more", seen.get(("then", True), ())[:2] == (None, 1)
          and "3 min left" in seen["then", True][2], seen)
    check("dive: without it, it's lost", seen.get(("then", False), ())[:2] == ("lost", 1), seen)


def test_saves_dive():
    def look(game):
        sea = game.sea
        return {"stars": dict(game.stars), "coins": sea.coins, "index": game.index, "at": sea.at, "boat": sea.boat,
                "photos": dict(sea.photos), "jobs": [j.text for j in sea.jobs], "found": game.flags.get("found")}

    def change(game):
        game.stars = {"Second Post": 3, "Say Cheese": 1}
        game.go(2)
        _stage_ready(game)
        game.sea.coins, game.flags["found"] = 1500, 7
        game.sea.photos["crab"] = 2
        game.sea.accept(next(j for j in game.sea.offers["reach"] if game.sea.weight() + j.kg <= game.sea.kind.hold))
        return look(game)

    _saved("cuttlewick", change, look, first=6, frames=8)


def test_editor_dive():
    seen = {}

    def start(view, g):
        g["app"].open("cuttlewick", "cuttlewick")

    def made(d):
        while d.made() is None or d.worker.thread.is_alive():
            d.worker.thread.join()

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        ed.tab = d.TAB
        made(d)
        _drag(ed, (-90, 330), (-150, 300))                          # the trawler (x goes left, and z up)
        seen["moved"], seen["picked"] = d.spec["wrecks"][0]["at"], d.picked
        _drag(ed, (-150, 300), (190, 330))                          # onto the yacht: it stops beside it
        a, b = (w["at"] for w in d.spec["wrecks"][:2])
        seen["beside"] = math.dist(a, b)
        x, _, z = d.sea.bases["reach"]
        _drag(ed, (-x, -z), (-x - 40, -z))
        seen["base"] = d.spec["bases"]["reach"][0] - round(x), d.picked, proj.validate(ed.project.data)
        seen["more"] = d.another(), len(d.spec["wrecks"]), proj.validate(ed.project.data)

    def play(view, g):
        ed = g["app"].editor
        seen["there"] = ed.map_side.spec["wrecks"][0]["at"]
        ed.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        s = game.sea.sites[0]
        seen["here"] = game.index, game.slot, [s.x, s.z]

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)
        d.sel = 4
        d.chosen()
        made(d)
        seen["usual"] = d.spec["wrecks"] is None and len(d.things()) == 14

    def touched(view, g):
        ed = g["app"].editor
        d = ed.map_side
        s = d.sea.sites[0]
        d.press(-s.x, -s.z)
        d._set_goal(d.spec, "jobs")
        seen["hand"] = len(d.spec["wrecks"]), d.picked, d.spec["count"], proj.validate(ed.project.data)

    harness.run(program("edit_dive.py", EDIT % {"games": os.path.join(WORK, "games_dive")}), frames=110,
                size=(1000, 620), save={40: shot("maker_dive_edit.png"), 106: shot("maker_dive_edit2.png")},
                script={5: [start], 15: [draw], 44: [play], 48: [playing], 60: [stop], 70: [back], 80: [touched]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor dive: a wreck is dragged over the bottom", seen.get("moved") == [150, -300]
          and seen["picked"] == ("wreck", 0), seen)
    check("editor dive: but not onto another", seen.get("beside", 0) >= 88, seen)
    check("editor dive: a base moves too", seen.get("base") == (40, ("base", "reach"), []), seen)
    check("editor dive: there's room for another wreck", seen.get("more") == (True, 4, []), seen)
    check("editor dive: Play here dives it", seen.get("here") == (0, None, seen["there"]), seen)
    check("editor dive: and back, still valid", seen.get("back") and seen.get("valid") == [], seen)
    check("editor dive: the usual sea is laid out by hand when touched", seen.get("usual")
          and seen["hand"] == (11, ("wreck", 0), 3, []), seen)
    for name in ("maker_dive_edit.png", "maker_dive_edit2.png"):
        check(f"editor dive: {name} is drawn", busy(shot(name)) > 10)


def test_cosmos_rules():
    """maker.cosmos: the preset, what's wrong with a voyage and what would stop it, and a galaxy by hand."""
    from andopy_gui.maker import cosmos, cosmos_tale
    from procibattle import universe
    p = presets.make("tallow")
    check("cosmos: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    st = proj.cosmos_settings(p.data)
    try:
        us = [cosmos.make(spec, st["peoples"]) for spec in st["voyages"]]
        check("cosmos: each can be done, and is still to do", all(
            cosmos.check(s, u) == [] and cosmos.progress(u, s)[0] < cosmos.progress(u, s)[1]
            for s, u in zip(st["voyages"], us)), [cosmos.check(s, u) for s, u in zip(st["voyages"], us)])
        check("cosmos: the peoples have the game's names", universe.FACTIONS["engine"]["name"] == "The Sextons")
        lamps, boots, jobs, war, cup, own = st["voyages"]
        check("cosmos: words for them", [cosmos.words(s) for s in (lamps, jobs, war, own)]
              == ["A story in 6 steps", "Do 4 jobs", "See off 6 ships", "Live there as you like"])
        us[2].you.tally["jobs"] = 3
        check("cosmos: jobs are counted", cosmos.short(us[2], dict(jobs, limit=10)) == "3 of 4 jobs, 10 min left",
              cosmos.short(us[2], dict(jobs, limit=10)))
        check("cosmos: stars by the minutes", [cosmos.stars(jobs, m) for m in (1, 46, 91)] == [3, 2, 1])
        tale = cosmos_tale.Tale(cosmos.tale(lamps, st))
        check("cosmos: a place is found by its name", us[0].places[tale.find(us[0], "visit", "Last Match")].system == 2
              and tale.find(us[0], "visit", "Nowhere") is None)
    finally:
        universe.adjust()
    base = proj.cosmos_settings({})["voyages"][0]

    def told(story=None, **change):
        return dict(base, **change, **({"story": story} if story is not None else {}))
    for word, spec in {
            "no steps": told([]), "a title": told([cosmos.step(title="")]), "to mine": told([
                cosmos.step("mine", goal=["mine", "relics", 1])]), "1 to 1000": told([cosmos.step("leave", goal=[
                    "leave", "", 0])]), "sends 1": told([cosmos.step("foes", foes=[["scout"], "Sid", "reavers"])]),
            "no ships called raft": told([cosmos.step("foes", foes=[["raft"] * 2, "Sid", "reavers"])]),
            "count": told(goal="jobs"), "begin should": told(begin="bed"), "a ship should": told(ships=["raft"]),
            "anvil": told(pack={"anvil": 1}), "to give": told([cosmos.step(gift={"items": {"cake": 1}})])}.items():
        got = cosmos.problems(spec)
        check(f"cosmos: it says {word!r}", any(word in q for q in got), got)
    for what in cosmos.STEPS:
        check(f"cosmos: a new step ({what}) is a good one", cosmos.check(told([cosmos.step(what)], seed=3)) == [],
              cosmos.check(told([cosmos.step(what)], seed=3)))
    rock = dict(universe.SYSTEM, name="Rock", worlds=[dict(universe.WORLD, kind="gas_giant")], belts=["ice"],
                stations=[dict(universe.STATION)])
    alone = told([cosmos.step("mine", goal=["mine", "silica", 1]), cosmos.step("landmark"), cosmos.step("system"),
                  cosmos.step("visit", goal=["visit", "Atlantis", 1])], systems=[rock], begin="foot")
    got = cosmos.check(alone)
    check("cosmos: what can't be done there is said", [any(w in q for q in got) for w in (
        "no town", "walk on", "nowhere like that", "'Atlantis'")] == [True] * 4 and len(got) == 4, got)
    hand = told(seed=5)
    cosmos.by_hand(hand)
    n = len(hand["systems"])
    check("cosmos: a made galaxy can be laid out by hand", n == 14 and cosmos.check(hand) == [], cosmos.check(hand))
    was = [s["name"] for s in hand["systems"]]
    cosmos.first(hand, 3)
    check("cosmos: and begun elsewhere", hand["systems"][0]["name"] == was[3] and universe.problems(
        cosmos.plan(hand)) == [], universe.problems(cosmos.plan(hand)))
    hand["systems"].append(dict(universe.SYSTEM, name="Far Out", at=[9.0, 9.0]))
    check("cosmos: a system with no gate is told of", any("no gates lead" in q for q in cosmos.problems(hand)),
          cosmos.problems(hand))
    joined = cosmos.gate(hand, n, 0)
    check("cosmos: and a gate puts it right", joined is True and cosmos.problems(hand) == []
          and cosmos.gate(hand, 0, n) is False, cosmos.problems(hand))
    cosmos.gate(hand, 0, n)
    cosmos.take_out(hand, 0)
    check("cosmos: a system taken out goes with its gates", len(hand["systems"]) == n and all(
        max(e) < n for e in hand["links"]) and hand["systems"][-1]["name"] == "Far Out", hand["links"])
    d = proj.default_data("cosmos", "Mine")
    d["cosmos"] = {"voyages": [{"name": "One", "goal": "win"}, {"name": "One"}], "peoples": {"elves": {}},
                   "voices": {"Bo": ["trumpet", 1]}}
    bad = proj.validate(d)
    check("cosmos: mistakes in a project are named", all(any(w in e for e in bad) for w in (
        "goal should", "name of its own", "elves", "Bo should")), bad)


def test_cosmos_features():
    """What a voyage leaves out, the steps that need it, a cyber city by hand, and what scripts hear."""
    from andopy_gui.maker import cosmos, cosmos_play, cosmos_tale
    from procibattle import features
    base = proj.cosmos_settings({})["voyages"][0]
    told = lambda steps=(), **kw: dict(base, story=list(steps) or [cosmos.step("leave")], **kw)  # noqa: E731
    bare = told(off=list(features.FEATURES), seed=3)
    u = cosmos.make(bare)
    check("cosmos: a voyage with none of it can be made", cosmos.check(bare, u) == [] and not u.cities()
          and not any(u.allows(k) for k in features.FEATURES), cosmos.check(bare, u))
    needs = {k: v for k, v in cosmos.NEEDS.items() if k in cosmos.STEPS}
    for what, need in needs.items():
        got = cosmos.problems(told([cosmos.step(what)], off=[need]))
        check(f"cosmos: {what} can't be asked for without {need}", any("left out" in q for q in got), got)
    check("cosmos: nor can a goal", any("left out" in q for q in cosmos.problems(dict(
        base, goal="races", count=2, off=["racing"]))))
    for what, spec in {"no feature": told(off=["elves"]), "no setting": told(cyber={"elves": 1})}.items():
        check(f"cosmos: {what} called that", any(what in q for q in cosmos.problems(spec)), cosmos.problems(spec))
    town = {"name": "A", "at": [0, 0], "owner": "league", "stations": [{"kind": "port"}], "belts": [],
            "worlds": [{"kind": "terran", "towns": ["Till"]}]}
    spec = told([cosmos.step("city"), cosmos.step("visit", goal=["visit", "@city", 1])], systems=[town])
    got = cosmos.check(spec)
    check("cosmos: it says there's no city by hand", len(got) == 2, got)
    town["worlds"][0]["city"] = "Lampblack"
    u = cosmos.make(spec)
    check("cosmos: and there is, once it's asked for", cosmos.check(spec, u) == [] and [p.name for p in u.cities()]
          == ["Lampblack"], cosmos.check(spec, u))
    check("cosmos: a story knows every step", set(cosmos.STEPS) == set(cosmos_tale.WHAT))
    check("cosmos: the new goals are counted", [cosmos.progress(u, dict(base, goal=g, count=2)) for g in (
        "races", "pets", "stations", "territory")] == [(0, 2)] * 4)
    world = {"name": "B", "at": [40, 0], "worlds": [{"kind": "city", "name": "The Shut Door"}]}
    asks = [cosmos.step(w) for w in ("wake", "lance", "warp", "beat_grey", "prometheus", "beam")]
    spec = told(asks, systems=[town, world], links=[[0, 1]], hollow={"grace": 1.0})
    got = cosmos.check(spec)
    check("cosmos: it says there's no hollow world by hand", len(got) == 6 and all("hollow" in q for q in got), got)
    world["worlds"][0]["hollow"] = True
    q = cosmos.make(spec)
    check("cosmos: and there is, once it's asked for, with its settings", cosmos.check(spec, q) == [] and
          q.hollow_set("grace") == 1.0 and q.well().name == "The Well of The Shut Door", cosmos.check(spec, q))
    tale = cosmos_tale.Tale(cosmos.tale(spec))
    check("cosmos: whoever asks for it to be woken says where it is", tale._which(q, "wake", "") == ("", "", {})
          and q.well().known)
    check("cosmos: they never come, if there are none", any("never come" in p for p in cosmos.check(told(
        asks[3:4], systems=[town, world], links=[[0, 1]], hollow={"waves": 0}))))
    calls = []

    class Scripts:
        def call(self, name, *a):
            calls.append((name, *a[1:]))

    game = cosmos_play.Voyages.__new__(cosmos_play.Voyages)
    game.u, game.scripts, game.heard = u, Scripts(), []
    game.happened = lambda *a: None
    u.heard = lambda what, which, n: game.heard.append((what, which))
    u.note("tame", "x")
    u.note("city", u.cities()[0].id)
    u.note("annex", "0")
    u.note("wake", "0")
    u.note("warp", "0")
    u.note("sleep")
    game._noted()
    check("cosmos: scripts hear of it, by name", [c for c in calls if c[0] != "on_note"] == [
        ("on_tamed",), ("on_city", "Lampblack"), ("on_annexed", "A"), ("on_woken",), ("on_warp", "A")] and
          calls[-1] == ("on_note", "sleep", "")
        and game.heard == [], calls)
    game.allow("racing", False)
    check("cosmos: and leave things out later", not u.allows("racing"))


def _made_there(game, most=1500):
    """Lets the space game's models and ground be made, for so many looks at the most."""
    pic = game.helm.pic
    for _ in range(most):
        if pic.store.step(0.05) is None and not pic.store.queue and "making" not in pic.store.asked.values():
            return
        time.sleep(0.02)


def test_cosmos_play():
    """Tallow Reach: the title, out of the harbour, the pages, the menu, a story carried on to its end, and staying."""
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        game.light = True
        seen["locked"] = [game.unlocked(k) for k in range(6)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        game.keys.set_mode("mouse", False)
        u = game.u
        seen["docked"] = u.places[u.you.place].name, game.helm.parked, u.ship.name, game.helm.tale.stage(u)["title"]
        _made_there(game)

    def page(view, g):
        game = g["game"]
        seen["played"] = game.u.you.more["played"] > 0
        game.keys.tapped.add("tab")

    def paged(view, g):
        game = g["game"]
        seen["pages"] = game.helm.state, game.menu_open
        game.keys.tapped.add("escape")

    def menu(view, g):
        game = g["game"]
        seen["shut"] = game.helm.state, game.menu_open
        game.keys.tapped.add("escape")

    def in_menu(view, g):
        game = g["game"]
        seen["menu"], seen["time"] = game.menu_open, game.u.time
        game.keys.tapped.add("escape")

    def leave(view, g):
        game = g["game"]
        seen["stood"] = game.u.time - seen["time"] < 0.5
        game.did("dock")
        game.helm._leave()
        game.helm.frame_begin(0.6)

    def left(view, g):
        game = g["game"]
        u = game.u
        seen["step"] = game.helm.tale.stage(u)["title"], game.helm.tale.job(u)["goal"]["key"] and u.places[
            game.helm.tale.job(u)["goal"]["key"]].name
        for want in ("Candleford", "Next door", "at the lamps", "The last lamp"):
            goal = game.helm.tale.job(u)["goal"]
            u.note(goal["type"], goal["key"], goal["n"])
            game.helm.tale.step(game.helm)
            seen.setdefault("steps", []).append(want in game.helm.tale.stage(u)["title"])
        seen["money"] = u.you.money
        goal = game.helm.tale.job(u)["goal"]
        u.note(goal["type"], goal["key"])

    def end(view, g):
        game = g["game"]
        seen["read"] = game.helm.state, game.helm.reading and game.helm.reading[0]
        game.keys.tapped.add("e")

    def won(view, g):
        game = g["game"]
        seen["ended"], seen["stars"], seen["next"] = game.ended, dict(game.stars), game.unlocked(1)
        seen["paid"] = game.u.you.money - seen["money"]

    def stay(view, g):
        game = g["game"]
        game.ended, game.staying = None, True
        game.save()

    def stayed(view, g):
        game = g["game"]
        seen["stayed"] = game.ended, game.snapshot()["staying"]
        seen["sent"] = game.send(["scout"], "Sid"), len(game.sc.movers)
        seen["errors"], seen["flags"] = list(game.scripts.errors), dict(game.flags)

    r = harness.run(program("play_cosmos.py", PLAYSTAGES % {"work": WORK, "name": "tallow", "mod": "cosmos_play",
                                                            "cls": "Voyages"}), frames=100, size=(960, 540),
                    save={2: shot("maker_cosmos_title.png"), 14: shot("maker_cosmos_start.png"),
                          20: shot("maker_cosmos_pages.png"), 32: shot("maker_cosmos_menu.png"),
                          62: shot("maker_cosmos_end.png"), 74: shot("maker_cosmos_won.png"),
                          96: shot("maker_cosmos_stay.png")},
                    script={4: [go], 6: [ready], 16: [page], 22: [paged], 26: [menu], 34: [in_menu], 38: [leave],
                            46: [left], 64: [end], 72: [won], 80: [stay], 98: [stayed]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("cosmos: it opens on its title, the first voyage open", seen.get("title") == "title"
          and seen.get("locked") == [True] + [False] * 5, seen)
    check("cosmos: it begins in the harbour, as the plan has it", seen.get("docked") == (
        "Lamp Harbour", True, "Short Wick", "Cast off"), seen)
    check("cosmos: Tab opens the pages, and Esc shuts them, and not into the menu", seen.get("pages")
          == ("menu", False) and seen["shut"] == ("play", False) and seen["played"], seen)
    check("cosmos: Esc is the menu, and time stands still", seen.get("menu") and seen["stood"], seen)
    check("cosmos: casting off is the first step", seen.get("step") == ("Oil for the round", "The Tallow Works"), seen)
    check("cosmos: one step after another", seen.get("steps") == [True] * 4, seen)
    check("cosmos: the end is told", seen.get("read") == ("read", "All lit"), seen)
    check("cosmos: and wins it, three stars and a bonus from the script", seen.get("ended") == "won"
          and seen["stars"].get("The Lamplighter's Round") == 3 and seen["next"] and seen["paid"] == 9000, seen)
    check("cosmos: you can stay there afterwards", seen.get("stayed") == (None, True), seen)
    check("cosmos: scripts send ships, and ran without errors", seen.get("sent", (0, 0))[0] and seen["sent"][1] > 0
          and seen["errors"] == [] and seen["flags"].get("on_dock"), seen)
    for name in ("title", "start", "pages", "menu", "end", "won", "stay"):
        check(f"cosmos: maker_cosmos_{name}.png is drawn", busy(shot(f"maker_cosmos_{name}.png")) > 6,
              busy(shot(f"maker_cosmos_{name}.png")))


def test_saves_cosmos():
    def look(game):
        u = game.u
        return {"stars": dict(game.stars), "money": round(u.you.money), "index": game.index, "at": u.you.place,
                "mode": game.helm.mode, "pack": dict(u.you.pack), "step": u.you.more["tale"]["at"],
                "light": game.light, "home": game.flags.get("home")}

    def change(game):
        game.stars, game.light = {"The Lamplighter's Round": 2}, True
        game.go(1)
        _stage_ready(game)
        game.flags["home"], game.u.you.money = 3, 777
        game.u.you.pack["ore"] = 5
        goal = game.helm.tale.job(game.u)["goal"]
        game.u.note(goal["type"], goal["key"], goal["n"])
        game.helm.tale.step(game.helm)
        return look(game)

    _saved("tallow", change, look, first=6, frames=8)


def test_editor_cosmos():
    """The space simulation editor: a system dragged and joined, one added, a galaxy from the seed laid out by hand,
    every field drawn, the story's steps, and Play here."""
    import copy
    from andopy_gui import imgui
    from andopy_gui.maker import cosmos
    from procibattle import universe
    seen, opened = {}, []

    def start(view, g):
        g["app"].open("tallow", "tallow")

    def made(d):
        for _ in range(3):
            d.made()
            if d.worker.thread is not None:
                d.worker.thread.join()
        return d.made()

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        ed.tab = d.TAB
        made(d)
        _drag(ed, (80, 25), (90, 50))
        seen["moved"], seen["picked"] = d.spec["systems"][1]["at"], d.picked
        _drag(ed, (90, 50), (2, 2))                                 # onto the first: it stops short of it
        seen["short"] = math.dist(d.spec["systems"][1]["at"], (0, 0)) * 100
        d.joining = True
        d.press(170, -15)
        d.joining = False
        seen["joined"] = [1, 4] in d.spec["links"]
        seen["more"] = d.another(), len(d.spec["systems"]), cosmos.problems(d.spec)

    def panel(view, g):
        if not opened:
            opened.append(panels(g["app"].editor))
        next(opened[0], None)

    def panels(ed):                                             # every setting there is, opened up
        d = ed.map_side
        spec, header = d.spec, imgui.collapsing_header
        story = copy.deepcopy(spec["story"])
        for d.picked in range(len(spec["systems"])):            # (what they leave out is filled in)
            yield
        was = json.dumps(cosmos.settings(ed.project), sort_keys=True)
        imgui.collapsing_header = lambda *a, **k: True
        spec["story"][:] = [cosmos.step(k) for k in cosmos.STEPS]
        for d.at_step in range(len(spec["story"])):
            yield
        for d.picked in range(len(spec["systems"])):
            yield
        for spec["goal"] in cosmos.GOALS:
            yield
        off, spec["off"] = spec["off"], ["cyber", "cities"]
        yield
        spec["off"] = off
        spec["goal"], spec["count"], d.at_step, d.picked = "story", 0, 0, 1
        spec["story"][:] = story
        ed.tab = "Game"
        yield
        ed.tab = d.TAB
        yield
        imgui.collapsing_header = header
        now = json.dumps(cosmos.settings(ed.project), sort_keys=True)
        seen["panels"] = [(a, b) for a, b in zip(was.split(", "), now.split(", ")) if a != b][:4]

    def play(view, g):
        g["app"].editor.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        game.light = True
        _stage_ready(game)
        u = game.u
        seen["here"] = game.index, game.slot, len(u.systems), u.systems[-1].name, [g for g in u.systems[4].gates]

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)
        d.sel = 5
        d.chosen()
        made(d)
        seen["made"] = d.spec["systems"] is None and len(d.systems())

    def touched(view, g):
        ed = g["app"].editor
        d = ed.map_side
        name, x, y, _, _ = d.systems()[2]
        _drag(ed, (x, y), (x + 5, y + 5))
        d._set_goal(d.spec, "story")
        made(d)
        seen["hand"] = len(d.spec["systems"]), d.spec["systems"][2]["name"] == name, d.wrong, cosmos.problems(d.spec)

    script = {5: [start], 15: [draw], 106: [play], 110: [playing], 120: [stop], 130: [back], 140: [touched]}
    script.update({k: [panel] for k in range(18, 100)})
    r = harness.run(program("edit_cosmos.py", EDIT % {"games": os.path.join(WORK, "games_cosmos")}), frames=160,
                    size=(1000, 620), save={103: shot("maker_cosmos_edit.png"), 154: shot("maker_cosmos_edit2.png")},
                    script=script)
    universe.adjust()
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("editor cosmos: every setting's drawn, and changes nothing by itself", r.error is None
          and seen.get("panels") == [], (seen, r.error))
    check("editor cosmos: a system is dragged", seen.get("moved") == [0.9, 0.5] and seen["picked"] == 1, seen)
    check("editor cosmos: but not onto another", seen.get("short", 0) > 12, seen)
    check("editor cosmos: a gate joins two", seen.get("joined"), seen)
    check("editor cosmos: there's room for another system", seen.get("more") == (True, 6, []), seen)
    check("editor cosmos: Play here flies it", seen.get("here") == (0, None, 6, "New Star", [1, 3]), seen)
    check("editor cosmos: and back, still valid", seen.get("back") and seen.get("valid") == [], seen)
    check("editor cosmos: a galaxy from the seed is laid out by hand when touched", seen.get("made") == 16
          and seen["hand"] == (16, True, [], []), seen)
    for name in ("maker_cosmos_edit.png", "maker_cosmos_edit2.png"):
        check(f"editor cosmos: {name} is drawn", busy(shot(name)) > 10)


def test_fishing_rules():
    import random
    from andopy_gui.maker import fishing as fish
    from procibattle import fishing as F
    p = presets.make("pennywort")
    check("fishing: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    outings = proj.fishing_settings(p.data)["outings"]
    check("fishing: each can be done, and is still to do", all(
        fish.check(s) == [] and fish.progress(fish.make(s), s)[0] < fish.progress(fish.make(s), s)[1] for s in outings),
        [fish.check(s) for s in outings])
    church, duchess, sorts, fete, ice, supper, rod = outings

    def land(career, species, weight, name=None):
        c = F.Catch(F.Fish(species, weight, 0, 0, random.Random(1), name), "pond", "worm", 8.0)
        career.note(c)
        return c
    c = fish.make(church)
    land(c, "perch", 0.4)
    check("fishing: fish are counted", fish.short(c, church) == "1 of 4 fish", fish.short(c, church))
    perch = dict(church, what="perch", count=2, limit=10)
    land(c, "sunfish", 0.2)
    check("fishing: or only one kind", fish.short(c, perch, 3.5) == "1 of 2 perch, 7 min left",
          fish.short(c, perch, 3.5))
    check("fishing: kinds, kilograms and the biggest", fish.progress(c, sorts) == (2, 4)
          and fish.progress(c, ice) == (0.6, 8) and fish.progress(c, dict(church, goal="big")) == (0.4, 4))
    d = fish.make(duchess)
    land(d, "koi", 8.0)
    check("fishing: a koi isn't the Duchess", fish.progress(d, duchess) == (0, 1)
          and fish.words(duchess) == "Catch The Duchess")
    land(d, "koi", 12.5, "The Duchess")
    check("fishing: she is", fish.progress(d, duchess) == (1, 1))
    asked = fish.make(supper)
    a = asked.asked[0]
    for _ in range(a["n"]):
        asked.keep(land(asked, a["species"], F.SPECIES[a["species"]].weight[1]))
    check("fishing: somebody's supper", fish.progress(asked, supper) == (1, 2) and set(asked.stock) == set(
        supper["stock"]), asked.tally)
    m = fish.match(fete)
    check("fishing: a match's stars are for the place", len(m.board()) == 5 and m.left == 300
          and [fish.stars(fete, 5, k) for k in (1, 2, 3)] == [3, 2, 1])
    check("fishing: the rest by the minutes", [fish.stars(church, t) for t in (1, 8, 12, 13)] == [3, 3, 2, 1])
    for spec, word in ((dict(duchess, rods=["willow"], shop=False), "hold"), (dict(sorts, count=9), "only 5 kinds"),
                       (dict(church, what="tuna"), "no tuna"), (dict(church, goal="legend"), "no great fish"),
                       (dict(church, goal="big", count=9), "so big"), (dict(fete, count=5), "can't be lost"),
                       (dict(duchess, legend=dict(duchess["legend"], hours=[20, 23]), limit=5, rest=False), "until 20"),
                       (dict(church, lures={"spoon": 1}, shop=False), "land anything")):
        wrong = fish.check(spec)
        check(f"fishing: what can't be done is said ({word})", any(word in w for w in wrong), wrong)
    usual = dict(proj.DEFAULTS_FISHING_OUTING, water="lake", seed=5)
    was = fish.water(usual)
    hand = dict(usual, **{k: fish.layout(was, k) for k in (*fish.SPOTS, "stands")})
    now = fish.water(hand)
    check("fishing: a water can be laid out by hand", fish.check(hand, now) == [], fish.check(hand, now))
    check("fishing: and it's all where it was", all(
        a["name"] == b["name"] and math.dist((a["x"], a["z"]), (b["x"], b["z"])) < 0.6
        for a, b in zip(was.stands, now.stands)) and abs(was.H - now.H).max() < 0.2,
        [(a, b) for a, b in zip(was.stands, now.stands)])
    d = proj.default_data("fishing", "Fish")
    d["fishing"] = {"outings": [{"name": "One", "goal": "catch", "count": 0, "limit": -1},
                                {"name": "One", "goal": "win"}, {"name": "Three", "rods": ["pole"]},
                                {"name": "Four", "water": "bath"}]}
    bad = proj.validate(d)
    check("fishing: mistakes are named", all(any(w in e for e in bad) for w in (
        "count", "limit", "goal", "rods", "water")), bad)


def test_fishing_play():
    """Pennywort Waters: the title, a cast by thumb, a fish struck and kept, the bag, a win, and the match."""
    import random

    from procibattle import fishing as F
    seen = {}

    def at(game, name):
        x0, y0, x1, y1 = game.bank.btn[name].rect()
        return (x0 + x1) / 2, (y0 + y1) / 2

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(7)]
        game.go(0)

    def ready(view, g):
        _stage_ready(g["game"])

    def draw_back(view, g):
        harness.touch(view, "down", *at(g["game"], "cast"), 1)

    def cast(view, g):
        harness.touch(view, "up", *at(g["game"], "cast"), 1)

    def bite(view, g):
        game = g["game"]
        o = game.trip
        seen["cast"] = o.state
        while o.state == "cast":
            o.step(1 / 30)
        f = F.Fish("perch", 0.3, o.x, o.z, random.Random(3))
        f.y, f.home = o.y, (o.x, o.z)
        o.fish = [f]
        f.state, f.t, f.window, o.on = "bite", 0.0, 9.0, f
        o.events.append(("bite", f))

    def strike(view, g):
        harness.touch(view, "down", *at(g["game"], "strike"), 2)

    def struck(view, g):
        game = g["game"]
        harness.touch(view, "up", *at(game, "strike"), 2)
        seen["on"] = game.trip.state
        game.bank.lean, game.trip.on.stamina, game.trip.line = 0.0, 0.0, 1.0

    def card(view, g):
        game = g["game"]
        seen["card"] = game.bank.state, game.ended, game.flags.get("caught"), game.career.tally["fish"]
        game.bank.put_by(True)

    def bag(view, g):
        game = g["game"]
        seen["kept"] = game.career.coins, game.bank.goal
        game.keys.tapped.add("p")

    def shut(view, g):
        game = g["game"]
        seen["bag"], seen["took"] = game.bank.state, game.took
        game.keys.tapped.add("escape")

    def rest(view, g):
        game = g["game"]
        seen["shut"] = game.bank.state, game.menu_open, game.took - seen["took"] < 0.3
        game.career.records["perch"]["count"] = 4

    def won(view, g):
        game = g["game"]
        seen["ended"], seen["stars"], seen["next"] = game.ended, dict(game.stars), game.unlocked(1)
        seen["errors"] = list(game.scripts.errors)
        game.stars.update({"The Duchess": 1, "Four Sorts of Trouble": 1})
        game.go(3)

    def match(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["match"] = game.bank.match is not None and len(game.bank.match.rivals)

    def over(view, g):
        game = g["game"]
        m = game.bank.match
        m.mine += [30.0, 30.0]
        m.t = m.seconds - 0.01

    def result(view, g):
        game = g["game"]
        seen["result"] = game.bank.state, game.bank.place
        game.bank.match, game.bank.state = None, "play"

    def first(view, g):
        game = g["game"]
        seen["first"] = game.ended, game.stars.get("The Fete"), list(game.scripts.errors)
        game.ended, game.staying, game.bank.place = None, True, None
        seen["stay"] = game.snapshot()["staying"]

    r = harness.run(program("play_fish.py", PLAYSTAGES % {"work": WORK, "name": "pennywort", "mod": "fishing_play",
                                                          "cls": "Outings"}), frames=170, size=(960, 540),
                    save={2: shot("maker_fish_title.png"), 12: shot("maker_fish_start.png"),
                          54: shot("maker_fish_bite.png"), 66: shot("maker_fish_card.png"),
                          80: shot("maker_fish_bag.png"), 108: shot("maker_fish_end.png"),
                          130: shot("maker_fish_match.png"), 144: shot("maker_fish_result.png")},
                    script={4: [go], 6: [ready], 14: [draw_back], 34: [cast], 50: [bite], 55: [strike], 57: [struck],
                            70: [card], 74: [bag], 84: [shut], 90: [rest], 110: [won], 114: [match], 134: [over],
                            148: [result], 156: [first]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("fishing: it opens on its title, the first outing open", seen.get("title") == "title"
          and seen.get("locked") == [True] + [False] * 6, seen)
    check("fishing: held and let go, it casts", seen.get("cast") in ("cast", "water"), seen)
    check("fishing: STRIKE hooks it", seen.get("on") == "fight", seen)
    check("fishing: landed, it's on the card and in the script's count", seen.get("card") == ("card", None, 1, 1), seen)
    check("fishing: kept, it's worth something and counts", seen.get("kept", (0,))[0] > 20
          and seen["kept"][1] == "1 of 4 fish", seen)
    check("fishing: P opens the bag, and the clock stands still", seen.get("bag") == "bag" and seen["shut"]
          == ("play", False, True), seen)
    check("fishing: four fish win it, and open the next", seen.get("ended") == "won"
          and seen["stars"].get("Behind the Church") == 3 and seen["next"], seen)
    check("fishing: the match is on from the start", seen.get("match") == 4, seen)
    check("fishing: the heaviest wins it, for three stars", seen.get("result") == ("result", 1)
          and seen["first"][:2] == ("won", 3) and seen["stay"], seen)
    check("fishing: the scripts ran without errors", seen.get("errors") == [] and seen["first"][2] == [], seen)
    for name in ("start", "bite", "card", "bag", "end", "match", "result"):
        check(f"fishing: maker_fish_{name}.png is drawn", busy(shot(f"maker_fish_{name}.png")) > 10)


def test_saves_fishing():
    def look(game):
        c, m = game.career, game.bank.match
        return {"stars": dict(game.stars), "coins": c.coins, "index": game.index, "records": dict(c.records),
                "lures": dict(c.lures), "stand": game.bank.stand, "caught": game.flags.get("caught"),
                "match": m and [m.mine, round(m.left)]}

    def change(game):
        game.stars = {"Behind the Church": 3, "The Duchess": 1, "Four Sorts of Trouble": 2}
        game.go(3)
        _stage_ready(game)
        game.career.coins, game.flags["caught"] = 150, 7
        game.career.records["perch"] = dict(count=2, weight=1.0, length=0.3)
        game.bank.match.mine.append(1.5)
        game.bank.match.t = 120.0
        game.bank.go(1)
        return look(game)

    _saved("pennywort", change, look, first=6, frames=8)


def test_editor_fishing():
    from procibattle import fishing as F
    seen = {}

    def start(view, g):
        g["app"].open("pennywort", "pennywort")

    def made(d):
        while d.made() is None or d.worker.thread.is_alive():
            d.worker.thread.join()

    def show(view, g):
        ed = g["app"].editor
        ed.tab = ed.map_side.TAB
        ed.map_side.sel = 1
        ed.map_side.chosen()
        made(ed.map_side)

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        x, z = d.spec["weeds"][0][:2]
        _drag(ed, (-x, -z), (-x - 3, -z - 2))                       # the weeds (x goes left, and z up)
        seen["weeds"] = [d.spec["weeds"][0][0] - x, d.spec["weeds"][0][1] - z], d.picked
        a, b = d.spec["stands"][0]["at"]
        _drag(ed, (-a, -b), (-a - 2, -b - 1))
        seen["dock"] = [d.spec["stands"][0]["at"][0] - a, d.spec["stands"][0]["at"][1] - b], d.picked
        _drag(ed, (-a - 2, -b - 1), (-300, -b))                     # a mile away: it stays where it was
        seen["stays"] = d.spec["stands"][0]["at"][0] - a
        more = [d.another(s) for s in ("snags", "stands")]
        seen["more"] = more, len(d.spec["stands"]), proj.validate(ed.project.data)

    def play(view, g):
        ed = g["app"].editor
        seen["there"] = ed.map_side.spec["weeds"][0]
        ed.play(1, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = game.index, game.slot, list(game.trip.water.weeds[0]), len(game.trip.water.stands)

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)
        d.sel = 6
        d.chosen()
        made(d)

    def touched(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["usual"] = d.spec["weeds"] is None
        s = d.water.stands[1]
        d.press(-s["x"], -s["z"])
        seen["hand"] = d.picked, len(d.spec["stands"]), d.spec["weeds"]
        bad = {}
        for kind in F.WATERS:                                       # every kind of water, laid out by hand
            d._set_water(d.spec, kind)
            d.worker.thread.join()
            made(d)
            for sort in ("stands", "weeds", "holes"):
                d.by_hand(sort)
            bad[kind] = proj.validate(ed.project.data)
        seen["waters"] = bad
        d._set_goal(d.spec, "match")
        seen["goal"] = d.spec["count"], proj.validate(ed.project.data)

    harness.run(program("edit_fish.py", EDIT % {"games": os.path.join(WORK, "games_fish")}), frames=120,
                size=(1000, 620), save={40: shot("maker_fish_edit.png"), 116: shot("maker_fish_edit2.png")},
                script={5: [start], 10: [show], 22: [draw], 44: [play], 48: [playing], 60: [stop], 70: [back],
                        90: [touched]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    near = lambda a, b: all(abs(p - q) < 0.15 for p, q in zip(a, b))  # noqa: E731
    check("editor fishing: weeds are dragged about", near(seen["weeds"][0], (3, 2)) and seen["weeds"][1]
          == ("weeds", 0), seen)
    check("editor fishing: a dock too, but not off the map", near(seen["dock"][0], (2, 1)) and seen["dock"][1]
          == ("stands", 0) and near([seen["stays"]], [2]), seen)
    check("editor fishing: there's room for more", seen.get("more") == ([True, True], 3, []), seen)
    check("editor fishing: Play here fishes it", seen.get("here") == (1, None, seen["there"], 3), seen)
    check("editor fishing: and back, still valid", seen.get("back") and seen.get("valid") == [], seen)
    check("editor fishing: what the seed gave is laid out by hand when touched", seen.get("usual")
          and seen["hand"] == (("stands", 1), 3, None), seen)
    check("editor fishing: in every water", all(v == [] for v in seen["waters"].values()) and seen["goal"] == (1, []),
          seen)
    for name in ("maker_fish_edit.png", "maker_fish_edit2.png"):
        check(f"editor fishing: {name} is drawn", busy(shot(name)) > 10)


def test_railway_rules():
    """maker.railway: every goal, what's wrong with a run, and one driven to its end."""
    from andopy_gui.maker import presets, railway
    from procibattle import railroad as R
    p = presets.make("marlwick")
    check("railway: the preset's valid", proj.validate(p.data) == [], proj.validate(p.data))
    base = proj.DEFAULTS_RAILWAY_RUN
    for goal in railway.GOALS:
        spec = dict(base, goal=goal, name="A run")
        line = railway.line(spec)
        check(f"railway: {goal} can be won as it comes", railway.check(spec, line) == [], railway.check(spec, line))
        shift = railway.shift(spec, line)
        check(f"railway: {goal} has words", railway.words(spec, line) and shift.duty.title == "A run")
    three = [{"kind": "station"}, {"kind": "station"}, {"kind": "works", "works": "farm"}]
    for word, change in (("somewhere other", {"stops": [1, 1]}), ("station's number", {"start": 9}),
                         ("stations' numbers", {"stops": []}), ("two works", {"goal": "goods", "sites": three,
                                                                              "stops": [1]}),
                         ("works' numbers", {"goal": "goods", "leave": 0}), ("no yard", {"goal": "sort",
                                                                                         "sites": three}),
                         ("number of its own", {"goal": "sort", "sides": [[1, 1], [], []], "want": [1]}),
                         ("already", {"goal": "sort", "sides": [[1, 2], [3], []], "want": [1, 2]}),
                         ("room at a platform", {"cars": 9}), ("engine", {"engine": "kettle"}),
                         ("roads hold", {"goal": "sort", "sides": [[], [1, 2, 3, 4], []], "want": [1]}),
                         ("more trains", {"sites": three, "stops": [1], "traffic": 2}), ("least", {"least": 4}),
                         ("two stations", {"sites": three[1:] + three[2:]}), ("hills", {"hills": 99})):
        got = railway.problems(dict(base, **change))
        check(f"railway: it says {word!r}", any(word in q for q in got), got)
    got = railway.check(dict(base, limit=2))
    check("railway: there isn't time", any("isn't time" in q for q in got), got)
    got = railway.check(dict(base, goal="goods", wagons=40))
    check("railway: nor room", any("room in the sidings" in q for q in got), got)
    spec = proj.railway_settings(p.data)["runs"][0]
    shift = railway.shift(spec, railway.line(spec))
    d = R.Driver(shift)
    while not shift.over and shift.t < 900:
        shift.step(0.05, **d.play(0.05))
    check("railway: the inspector can do the first run", shift.over and railway.stars(spec, shift) >= 2, shift.result())
    check("railway: with his help it's one star", railway.stars(spec, shift, True) == 1)


def test_railway_play():
    """The Marlwick Line: the title, the lever by thumb, doors, the run's menu, a win, goods, and a crash."""
    seen = {}

    def at(game, name):
        x0, y0, x1, y1 = game.cab.btn[name].rect()
        return (x0 + x1) / 2, (y0 + y1) / 2

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(7)]
        game.go(0)

    def ready(view, g):
        _stage_ready(g["game"])

    def push(view, g):
        game = g["game"]
        x0, y0, x1, y1 = game.cab.btn["lever"].rect()
        harness.touch(view, "down", (x0 + x1) / 2, (y0 + y1) / 2, 1)
        harness.touch(view, "move", (x0 + x1) / 2, y0 + 20, 1)

    def rolling(view, g):
        game = g["game"]
        harness.touch(view, "up", *at(game, "lever"), 1)
        seen["rolls"] = game.cab.lever, game.shift.you.v > 0
        game.keys.tapped.add("p")

    def menu(view, g):
        game = g["game"]
        seen["menu"], seen["t"] = game.cab.state, game.shift.t
        game.keys.tapped.add("escape")

    def drive(view, g):                                     # the inspector's hands, to the last stop but its doors
        from procibattle import railroad as R
        game = g["game"]
        s = game.shift
        seen["shut"] = game.cab.state, game.menu_open, s.t - seen["t"] < 0.3
        d = R.Driver(s)
        while not (s.stage == len(s.duty.stops) - 1 and s.at_platform() == s.next_stop and s.you.v == 0):
            s.step(0.05, **d.play(0.05))
            for e in s.pop_events():
                game.cab.event(e)
        game.cab.lever = -1.0

    def doors(view, g):
        harness.touch(view, "down", *at(g["game"], "doors"), 2)

    def board(view, g):
        game = g["game"]
        harness.touch(view, "up", *at(game, "doors"), 2)
        seen["calls"], seen["ended"] = game.flags.get("calls"), game.ended
        game.shift.boarding, game.cab.after = 0.01, 3.0

    def won(view, g):
        game = g["game"]
        seen["won"], seen["stars"], seen["next"] = game.ended, dict(game.stars), game.unlocked(1)
        seen["errors"] = list(game.scripts.errors)
        game.stars.update({"The Milk": 1})
        game.go(2)

    def yard(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["yard"] = game.cab.view, game.shift.duty.want, game.line is game.cab.line

    def crash(view, g):
        game = g["game"]
        game.shift._fail("You hit the buffers.")
        game.cab.after = 3.4

    def lost(view, g):
        game = g["game"]
        seen["lost"] = game.ended, game.why, "Buffer's Puzzle" in game.stars, list(game.scripts.errors)

    r = harness.run(program("play_rail.py", PLAYSTAGES % {"work": WORK, "name": "marlwick", "mod": "railway_play",
                                                          "cls": "Runs"}), frames=160, size=(960, 540),
                    save={2: shot("maker_rail_title.png"), 12: shot("maker_rail_start.png"),
                          60: shot("maker_rail_menu.png"), 78: shot("maker_rail_doors.png"),
                          94: shot("maker_rail_end.png"), 112: shot("maker_rail_yard.png"),
                          150: shot("maker_rail_lost.png")},
                    script={4: [go], 6: [ready], 14: [push], 54: [rolling], 62: [menu], 68: [drive], 72: [doors],
                            74: [board], 98: [won], 102: [yard], 120: [crash], 154: [lost]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("railway: it opens on its title, the first run open", seen.get("title") == "title"
          and seen.get("locked") == [True] + [False] * 6, seen)
    check("railway: the lever pulls away", seen.get("rolls", (0,))[0] > 0.6 and seen["rolls"][1], seen)
    check("railway: P is the run's menu, and the clock stands still", seen.get("menu") == "pause" and seen["shut"]
          == ("play", False, True), seen)
    check("railway: the doors open, and the script counts", seen.get("calls") == 2 and seen["ended"] is None, seen)
    check("railway: the last call wins it, and opens the next", seen.get("won") == "won" and seen["next"]
          and seen["stars"].get("The First Train", 0) >= 1, seen)
    check("railway: the yard's from above", seen.get("yard") == ("above", [1, 2, 3], True), seen)
    check("railway: a crash loses it", seen.get("lost", ())[:3] == ("lost", "You hit the buffers.", False), seen)
    check("railway: the scripts ran without errors", seen.get("errors") == [] and seen["lost"][3] == [], seen)
    for name in ("start", "menu", "doors", "end", "yard", "lost"):
        check(f"railway: maker_rail_{name}.png is drawn", busy(shot(f"maker_rail_{name}.png")) > 10)


def test_saves_railway():
    def look(game):
        s = game.shift
        return {"stars": dict(game.stars), "index": game.index, "at": [round(q, 1) if type(q) is float else q
                                                                       for q in s.you.pos], "stage": s.stage,
                "cars": len(s.you.cars), "calls": game.flags.get("calls"), "km": round(game.km, 2),
                "helped": game.cab.helped}

    def change(game):
        from procibattle import railroad as R
        game.stars = {"The First Train": 3}
        game.go(1)
        _stage_ready(game)
        s = game.shift
        d = R.Driver(s)
        while s.stage < 3:                                  # the wagons are on, and out on the line again
            s.step(0.05, **d.play(0.05))
        s.pop_events()
        s.you.v, s.power, s.handle = 0.0, 0.0, -1.0
        game.cab.lever, game.cab.driven, game.cab.helped, game.flags["calls"] = -1.0, 2500.0, True, 7
        return look(game)

    _saved("marlwick", change, look, first=6, frames=8)


def test_editor_railway():
    from procibattle import railroad as R
    seen = {}

    def start(view, g):
        g["app"].open("marlwick", "marlwick")

    def made(d):
        while d.made() is None or d.worker.thread.is_alive():
            d.worker.thread.join()
        d.made()

    def show(view, g):
        ed = g["app"].editor
        ed.tab = ed.map_side.TAB
        ed.map_side.sel = 4
        ed.map_side.chosen()
        made(ed.map_side)

    def tap(view, g):
        ed = g["app"].editor
        d = ed.map_side
        sites = d.sites()
        n = next(i for i, q in enumerate(sites) if q[0] == "station" and q[1] == 2)
        d.release(-sites[n][3], -sites[n][4], True)
        seen["picked"] = d.picked == n
        names = [q[2] for q in sites]
        seen["usual"] = d.spec["sites"] is None
        d.rearrange(lambda q: q.insert(0, {"kind": "station", "name": "Up Along"}))
        made(d)
        seen["more"] = [q[2] for q in d.sites()] == ["Up Along"] + names, d.spec["stops"], d.spec["start"]
        d.rearrange(lambda q: q.pop(0))
        made(d)
        seen["less"] = [q[2] for q in d.sites()] == names, d.spec["stops"], d.spec["start"]
        seen["valid"] = proj.validate(ed.project.data)
        d.picked = n

    def play(view, g):
        g["app"].editor.play(1, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = game.index, game.slot, len(game.line.stations), game.shift.next_stop

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["back"] = ed.game is None and ed.region.enabled
        d.sel = 2                                           # the yard, and its table
        d.chosen()
        made(d)
        d.wagon = 3

    def goals(view, g):
        ed = g["app"].editor
        d = ed.map_side
        bad = {}
        for theme in R.THEMES:
            for goal in ("call", "goods", "sort", "drive"):
                d.spec.update(theme=theme, goal=goal, sites=None, stops=[1])
                made(d)
                bad[theme, goal] = proj.validate(ed.project.data), d.wrong, d.line.theme
        seen["goals"] = {k: v for k, v in bad.items() if v != ([], [], k[0])}
        d.spec["goal"] = "drive"

    harness.run(program("edit_rail.py", EDIT % {"games": os.path.join(WORK, "games_rail")}), frames=120,
                size=(1000, 620), save={40: shot("maker_rail_edit.png"), 86: shot("maker_rail_edit2.png"),
                                        116: shot("maker_rail_edit3.png")},
                script={5: [start], 10: [show], 22: [tap], 44: [play], 48: [playing], 60: [stop], 70: [back],
                        90: [goals]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor railway: a tap chooses a station", seen.get("picked") and seen.get("usual"), seen)
    check("editor railway: another station, and the timetable keeps its places", seen.get("more")
          == (True, [2, 4], 1), seen)
    check("editor railway: and out again", seen.get("less") == (True, [1, 3], 0) and seen["valid"] == [], seen)
    check("editor railway: Play here drives it", seen.get("here") == (4, None, 4, 1), seen)
    check("editor railway: and back", seen.get("back"), seen)
    check("editor railway: every goal in every country", seen.get("goals") == {}, seen)
    for name in ("maker_rail_edit.png", "maker_rail_edit2.png", "maker_rail_edit3.png"):
        check(f"editor railway: {name} is drawn", busy(shot(name)) > 10)


def test_stealth_rules():
    """maker.stealth: every building, what's wrong with a job, and one done by the bot."""
    from andopy_gui.maker import presets, stealth
    from procibattle import stealth as S
    p = presets.make("lostproperty")
    check("stealth: the preset's valid", proj.validate(p.data) == [], proj.validate(p.data))
    base = proj.DEFAULTS_STEALTH_JOB
    for place in stealth.PLACES:
        spec = dict(base, name="A job", place=place)
        check(f"stealth: {place} can be done as it comes", stealth.check(spec) == [], stealth.check(spec))
    task = base["tasks"][0]
    for word, change in (("place should", {"place": "moon"}), ("nothing to do", {"tasks": []}),
                         ("do should", {"tasks": [dict(task, do="eat")]}), ("item", {"tasks": [dict(task, item="x")]}),
                         ("no such guard", {"guards": [{"kind": "ogre"}]}), ("loot should", {"loot": ["moon"]}),
                         ("kit should", {"kit": {"cannon": 1}}), ("skills should", {"skills": ["flying"]}),
                         ("wants a card", {"cards": 1, "guards": [{"kind": "dog"}]}), ("dark should", {"dark": 2}),
                         ("level should", {"level": "cosy"}), ("cameras should", {"cameras": 12}),
                         ("a round should", {"guards": [{"kind": "watch", "round": [[0, 0]] * 9}]})):
        got = stealth.problems(dict(base, **change))
        check(f"stealth: it says {word!r}", any(word in q for q in got), got)
    inn = dict(base, place="hotel")
    lift = next(k for k, r in stealth.mission(inn).site.rooms.items() if r["kind"] == "lift")
    got = stealth.check(dict(inn, tasks=[dict(task, room=lift)]))
    check("stealth: there's no room for it there", any("no room" in q for q in got), got)
    got = stealth.check(dict(base, door=99))
    check("stealth: nor that door", any("that door" in q for q in got), got)
    spec = proj.stealth_settings(p.data)["jobs"][0]
    m = stealth.mission(spec)
    b = S.Bot(m)
    for _ in range(30 * 200):
        if m.over:
            break
        b.step(1 / 30)
    check("stealth: the bot can do the first job", m.won and stealth.stars(m) >= 2, (m.reason, stealth.stars(m)))
    check("stealth: in words", stealth.words(spec) == "Take the darts cup, and get out", stealth.words(spec))


def test_stealth_play():
    """Lost Property: the title, creeping by thumb, the menu, being caught and going back, a win, and being seen."""
    from procibattle import stealth as S
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(7)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        game.night.level = dict(game.night.level, sight=0.0)        # (nobody sees anything, for now)
        seen["from"] = game.night.you.x, game.night.you.z

    def push(view, g):
        x0, y0, x1, y1 = g["game"].dark.stick.rect()
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        harness.touch(view, "down", x, y, 1)
        harness.touch(view, "move", x, y - 60, 1)

    def crept(view, g):
        game, (x, z) = g["game"], seen["from"]
        x0, y0, x1, y1 = game.dark.stick.rect()
        harness.touch(view, "up", (x0 + x1) / 2, (y0 + y1) / 2, 1)
        y = game.night.you
        seen["crept"] = math.hypot(y.x - x, y.z - z) > 0.5, y.gait
        game.keys.tapped.add("p")

    def menu(view, g):
        game = g["game"]
        seen["menu"], seen["took"] = game.dark.state, game.took
        game.keys.tapped.add("escape")

    def catch(view, g):
        game = g["game"]
        m = game.night
        seen["shut"] = game.dark.state, game.menu_open, game.took - seen["took"] < 0.3
        m.site.of("loot")[0].done = True
        m._finish(False, "Caught red-handed.")
        game.dark.after = 1.5

    def caught(view, g):
        game = g["game"]
        seen["caught"] = game.dark.state, game.ended
        game.dark.back()

    def take(view, g):                                              # hold USE by the cup
        game = g["game"]
        m = game.night
        m.level = dict(m.level, sight=0.0)
        seen["back"] = game.dark.state, m.over, m.tries
        for q in m.guards:
            q.stowed, q.asleep, q.state = True, 1e9, "sleep"
        t = m.tasks[0]
        m.you.x, m.you.z = t.ax, t.az
        x0, y0, x1, y1 = game.dark.btn["use"].rect()
        harness.touch(view, "down", (x0 + x1) / 2, (y0 + y1) / 2, 2)

    def out(view, g):
        game = g["game"]
        x0, y0, x1, y1 = game.dark.btn["use"].rect()
        harness.touch(view, "up", (x0 + x1) / 2, (y0 + y1) / 2, 2)
        m = game.night
        seen["done"] = m.ready, game.flags.get("ledger")
        m._finish(True, "Out.")
        game.dark.after = 1.2

    def won(view, g):
        game = g["game"]
        seen["won"], seen["stars"], seen["next"] = game.ended, dict(game.stars), game.unlocked(1)
        seen["errors"] = list(game.scripts.errors)
        game.stars.update({q["name"]: 1 for q in game.list()[1:4]})
        game.go(4)

    def spot(view, g):                                              # the job where nobody may see you
        game = g["game"]
        _stage_ready(game)
        m = game.night
        seen["watch"] = m.level_name, game.dark.levels
        m.guards[0].seen = m.you.x, m.you.z
        m._spot(m.guards[0])

    def lost(view, g):
        game = g["game"]
        seen["lost"] = game.ended, game.why, "Not a Soul" in game.stars, list(game.scripts.errors)
        game.go(5)

    def friend(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["friend"] = [t.label for t in game.night.tasks], game.dark.people["friend"].who

    game = PLAYSTAGES % {"work": WORK, "name": "lostproperty", "mod": "stealth_play", "cls": "Nights"}
    r = harness.run(program("play_stealth.py", game), frames=190, size=(960, 540),
                    save={2: shot("maker_stealth_title.png"), 12: shot("maker_stealth_start.png"),
                          60: shot("maker_stealth_menu.png"), 86: shot("maker_stealth_caught.png"),
                          160: shot("maker_stealth_end.png"), 176: shot("maker_stealth_lost.png"),
                          188: shot("maker_stealth_jail.png")},
                    script={4: [go], 6: [ready], 14: [push], 54: [crept], 62: [menu], 68: [catch], 88: [caught],
                            92: [take], 150: [out], 162: [won], 166: [spot], 178: [lost], 180: [friend]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("stealth: it opens on its title, the first job open", seen.get("title") == "title"
          and seen.get("locked") == [True] + [False] * 6, seen)
    check("stealth: the thumb creeps", seen.get("crept") == (True, "sneak"), seen)
    check("stealth: P is the job's menu, and the clock stands still", seen.get("menu") == "pause" and seen["shut"]
          == ("play", False, True), seen)
    check("stealth: caught, and back to a quiet moment", seen.get("caught") == ("caught", None)
          and seen["back"] == ("play", False, 1), seen)
    check("stealth: USE takes it, and the script writes it down", seen.get("done") == (True, 1), seen)
    check("stealth: getting out wins it, and opens the next", seen.get("won") == "won" and seen["next"]
          and seen["stars"].get("The Darts Cup") == 1, seen)
    check("stealth: a job may say how sharp the watch is", seen.get("watch") == ("easy", False), seen)
    check("stealth: being seen loses that one", seen.get("lost", ())[:3] == ("lost", "You were seen", False), seen)
    check("stealth: somebody to bring out", seen.get("friend") == (["Mr Abernethy"], "professor"), seen)
    check("stealth: the scripts ran without errors", seen.get("errors") == [] and seen["lost"][3] == [], seen)
    check("stealth: the people of the levels are the rules' own", set(S.PEOPLE) == {"watch", "captain", "clerk", "dog"})
    for name in ("start", "menu", "caught", "end", "lost", "jail"):
        check(f"stealth: maker_stealth_{name}.png is drawn", busy(shot(f"maker_stealth_{name}.png")) > 10)


def test_saves_stealth():
    def look(game):
        m = game.night
        return {"stars": dict(game.stars), "index": game.index, "at": [round(m.you.x, 1), round(m.you.z, 1)],
                "done": [t.done for t in m.tasks], "found": m.found, "kit": dict(m.kit), "took": round(game.took),
                "ledger": game.flags.get("ledger"), "up": [q.up for q in m.guards], "seen": m.spotted}

    def change(game):
        game.stars = {"The Darts Cup": 3, "Slightly Scratched": 1, "Hymn Forty-One": 1}
        game.go(3)
        _stage_ready(game)
        m = game.night
        m.level = dict(m.level, sight=0.0)
        t = m.tasks[0]
        m.you.x, m.you.z = t.ax, t.az
        t.done, m.loot[0].done, m.found, m.spotted, game.took = True, True, 1, 1, 300.0
        m.kit["coin"], game.flags["ledger"] = 1, 9
        m._sleep(m.guards[0])
        m.pop_events()
        return look(game)

    _saved("lostproperty", change, look, first=6, frames=8)


def test_strategy_rules():
    """maker.strategy: the preset and what's wrong with a battle, drawing its ground, and the computer trying some."""
    from andopy_gui.maker import presets, strategy
    from procibattle import warkinds
    p = presets.make("wintergate")
    check("strategy: the preset's valid", proj.validate(p.data) == [], proj.validate(p.data))
    st = proj.strategy_settings(p.data)
    for spec in st["battles"]:
        check(f"strategy: {spec['name']} can be fought", strategy.check(spec) == [], strategy.check(spec))
    base = proj.strategy_settings({})["battles"][0]
    you, foe = base["sides"]
    unit = {"side": 1, "kind": "nipper", "at": [20, 20], "tag": ""}
    for word, change in (("theme should", {"theme": "moon"}), ("size should", {"size": 71}),
                         ("2 to 4", {"sides": [you]}), ("first side", {"sides": [foe, you]}),
                         ("people should", {"sides": [you, dict(foe, people="elves")]}),
                         ("another team", {"sides": [you, dict(foe, team=0)]}),
                         ("no 'cow'", {"units": [dict(unit, kind="cow")]}),
                         ("to allow", {"sides": [dict(you, allow=["cow"]), foe]}),
                         ("nothing to hunt", {"goal": "hunt"}),
                         ("no place", {"goal": "reach"}), ("minutes should", {"minutes": 0}),
                         ("waits for nothing", {"events": [{"when": {}, "do": [["win", 0]]}]}),
                         ("does nothing", {"events": [{"when": {"time": 1}, "do": []}]}),
                         ("can't be 0", {"events": [{"when": {"told": 0}, "do": [["win", 0]]}]}),
                         ("can't wait", {"events": [{"when": {"moon": 1}, "do": [["win", 0]]}]}),
                         ("can't 'dance'", {"events": [{"when": {"time": 1}, "do": [["dance"]]}]}),
                         ("spawn:", {"events": [{"when": {"time": 1}, "do": [["spawn", 1, "cow", 1, 2, 3]]}]})):
        got = strategy.problems(dict(base, **change))
        check(f"strategy: it says {word!r}", any(word in q for q in got), got)
    alone = [dict(you, starts="nothing"), dict(foe, starts="nothing")]
    got = strategy.check(dict(base, sides=alone))
    check("strategy: nobody there, and nothing to raze", len(got) == 2 and "neither" in got[0]
          and "raze" in got[1], got)
    spec = dict(base, goal="reach", place=[60, 60, 2])
    strategy.blank(spec)
    f = strategy.field(spec)
    got = strategy.check(spec, f)
    check("strategy: somewhere to start is wanted", "nowhere to start" in got[0], got)
    for what, at, r in (("high", (12, 12), 11), ("start", (12, 12), 1)):
        check(f"strategy: {what} is drawn", strategy.brush(f, what, [at], r, 2) == "")
    check("strategy: not one on another", "room" in strategy.brush(f, "start", [(14, 12)], 1, 2))
    got = strategy.check(spec, f)
    check("strategy: there's no way down yet", any("reached" in q for q in got)
          and any("walked" in q for q in got), got)
    strategy.brush(f, "road", [(12, 12), (36, 36)], 2.5, 2)
    strategy.brush(f, "vent", [(36, 20)], 1, 2)
    check("strategy: a road puts it right", strategy.check(spec, f) == [], strategy.check(spec, f))
    spec["map"] = f.to_dict()
    check("strategy: and it's kept", proj.validate({"mode": "strategy"} | p.data) == [] and strategy.field(spec).text()
          == f.text())
    for k in (0, 1, 2, 3):
        got = strategy.trial(st, k, level="normal")
        check(f"strategy: {st['battles'][k]['name']} can be won", got["won"] and got["stars"] >= 1, got)
    check("strategy: the changed kinds are put back", warkinds.KINDS["trooper"]["title"] == "Trooper")
    w = strategy.world(st, st["battles"][0])
    check("strategy: rangers are tougher", warkinds.KINDS["trooper"]["hp"] == 55 and w.sides[1].name == "The Thaw")
    strategy.adjust(None)


PLANET = """
import numpy as np
from andopy_gui import gl, scene
from andopy_gui.maker import planet_view as V
from procibattle import deepspace, space, worldground
V._SHARED.clear()
planet = space.planet("terran", seed=4)
ground = worldground.Ground(planet)
body = deepspace.Body("Home", true=ground.R, air=8000.0)
view = gl.window("planet")
land, ball = V.PlanetView(planet, body, ground), V.Ball(planet, body, 512)
land.MOST = 60  # (fewer kept than are wanted at once: they come all the same)
stars = V.Sky(space.sky(seed=3), 256)
d = ground.dry(space.direction(25, 40))
high = ground.stand(d)[0]
e, n = worldground.east(d), worldground.north(d)
sun = worldground.unit(d + 0.5 * e)
steps = [2.0e7, 4.0e6, 2.2e6, 1.4e6, 9.0e5, 40000.0, 400.0, 1.7]
seen = []


def frame(f):
    h = steps[min(len(seen), len(steps) - 1)]
    at = tuple(np.asarray(body.above(d, high + h)))
    down = h > 1e5
    cam = scene.Camera((0, 0, 0), tuple(-d if down else n - 0.1 * d), tuple(n if down else d), 60.0)
    look = V.Look(cam, f, at, sun=sun)
    land.follow(look)
    for _ in range(12000):
        if land.ready >= 1.0:
            break
        V.threading.Event().wait(0.01)
        land.take(200)
        land.follow(look)
    asked = []
    stars.draw(look, land)
    land.scene(look, lambda near, far: asked.append((near, far)), ball=ball)
    seen.append((h, body.sight(at)["angle"], land.ready, len(land.shown), ball.over(look), asked,
                 land.daylight(look)[0].tolist()))
"""


CLOUDS = """
import numpy as np
from andopy_gui import clouds, gl, procgen, scene
view = gl.window("Clouds")
W, EYES = {}, {2: (0.0, 30.0, 0.0), 4: (0.0, 900.0, 0.0), 6: "in", 8: (0.0, 30.0, 0.0)}


def frame(f):
    if not W:
        W["sky"], W["layer"], W["n"] = procgen.Sky("day", 2), clouds.Layer(420.0, 640.0, 0.5, seed=3), 0
    W["n"] += 1
    sky, layer, r = W["sky"], W["layer"], procgen.renderer()
    k = max([a for a in EYES if a <= W["n"]], default=2)
    layer.cover = 0.0 if k == 8 else 0.5
    eye = EYES[k]
    if eye == "in":
        spots = [(x, 500.0, z) for x in range(-1500, 1500, 100) for z in range(-1500, 1500, 100)]
        eye = max(spots, key=layer.thick)
    sky.apply(r.lights)
    r.lights.fog_near, r.lights.fog_far = 1500.0, 8000.0
    layer.step(0.0)
    layer.apply(r.lights, eye)
    W["inside"] = layer.inside
    down = (eye[0], eye[1] + (60.0 if eye[1] < 400 else -60.0), eye[2] - 100.0)
    scene.clear(sky.clear_colour)
    r.begin(scene.Camera(eye, down, fov=60, near=0.5, far=8000.0), f)
    sky.draw(r)
    layer.draw(r)
    r.end()


gl.run(view, frame)
"""


def test_clouds():
    """Clouds with an inside: where they are is the same for rules and picture; seen from all sides."""
    from andopy_gui import clouds
    a, b = clouds.Layer(420.0, 640.0, 0.5, seed=3), clouds.Layer(420.0, 640.0, 0.0, seed=3)
    spots = [(x, z) for x in range(-2000, 2000, 100) for z in range(-2000, 2000, 100)]
    share = sum(a.cloudy(*p) > 0.05 for p in spots) / len(spots)
    check("clouds: the cover is the share of the sky they take", 0.35 < share < 0.65, share)
    check("clouds: none at no cover", not any(b.cloudy(*p) for p in spots))
    most = max(a.thick((x, 500.0, z)) for x, z in spots)
    check("clouds: thick inside, nothing under or over them", most > 0.8
          and not any(a.thick((x, y, z)) for x, z in spots for y in (419.0, 641.0)), most)
    sun = (0.0, 1.0, 0.0)
    dull = max(spots, key=lambda p: a.cloudy(*p))
    clear = min(spots, key=lambda p: a.cloudy(*p))
    check("clouds: they take some of the sun under them", a.shadow((dull[0], 0.0, dull[1]), sun) < 0.6
          and a.shadow((clear[0], 0.0, clear[1]), sun) == 1.0 and a.shadow((dull[0], 700.0, dull[1]), sun) == 1.0)
    was = a.cloudy(0.0, 0.0), a.cloudy(70.0, 30.0)
    a.step(10.0)
    check("clouds: the wind takes them along", abs(a.cloudy(0.0, 0.0) - was[1]) < 1e-6, (was, a.cloudy(0.0, 0.0)))
    seen = {}

    def note(name):
        return lambda view, g: seen.__setitem__(name, g["W"]["inside"])

    harness.run(program("clouds.py", CLOUDS), frames=9, size=(480, 270),
                save={3: shot("clouds_below.png"), 5: shot("clouds_above.png"), 7: shot("clouds_in.png"),
                      9: shot("clouds_none.png")}, script={4: [note("below")], 7: [note("in")]})
    from PIL import Image
    pics = [np.asarray(Image.open(shot(f"clouds_{n}.png")).convert("RGB"), float)
            for n in ("below", "above", "in", "none")]
    check("clouds: inside is known", seen.get("below") == 0.0 and seen.get("in", 0) > 0.8, seen)
    check("clouds: they're seen from below", np.abs(pics[0] - pics[3]).mean() > 8, np.abs(pics[0] - pics[3]).mean())
    check("clouds: bright from above", pics[1].max(2).mean() > 130, pics[1].max(2).mean())
    check("clouds: inside there's only fog", pics[2].std((0, 1)).max() < 9 < pics[0].std((0, 1)).max(),
          (pics[2].std((0, 1)), pics[0].std((0, 1))))


def test_planet_view():
    """From far off to standing on it: the planet is as big on the screen as it should be all the way, lit by day, with
    no holes in the ground and no black where the sky is."""
    n, shots = 8, {k: os.path.join(SHOTS, f"planet{k}.png") for k in range(1, 9)}
    ran = harness.run(program("planet.py", PLANET + "\n\ngl.run(view, frame)\n"), frames=n, size=(320, 240), save=shots)
    ran.globals["land"].close()
    seen = {"all": ran.globals["seen"]}
    check("planet: it all came", len(seen["all"]) == n and all(s[2] >= 1.0 for s in seen["all"]), seen)
    px = 120 / math.tan(math.radians(30))
    was = 0.0
    for k, (h, angle, _, patches, over, asked, sun) in enumerate(seen["all"]):
        a = np.asarray(pngio.read_png(shots[k + 1]), float)[:, :, :3]
        check(f"planet {h:g}: far and near", [round(v[1]) for v in asked] == [400000000, 3060, 122] and all(
            a[0] < b[1] for a, b in zip(asked, asked[1:])), asked)  # (each laps over the next, or there'd be a gap)
        if h > 1e6:                                    # a ball in the middle: as wide as its angle says
            want = px * math.tan(angle)
            r = np.hypot(*np.meshgrid(np.arange(320) - 159.5, np.arange(240) - 119.5))
            lit, bright = a.sum(2) > 60, a.sum(2) > 200                  # (brighter than the stars round it)
            if want < 110:
                check(f"planet {h:g}: as big as it should be", lit[r < want - 3].mean() > 0.99
                      and bright[(r > want + 6) & (r < want + 25)].mean() < 0.25, (want, lit[r < want - 3].mean()))
            check(f"planet {h:g}: bigger", want > was, (want, was))
            was = want
        elif h < 1e5:
            check(f"planet {h:g}: ground below", a[200:].min() > 8 and a[200:].std() > 1, a[200:].min())
        if h < 1000:
            check(f"planet {h:g}: a sky, brighter than nothing", a[:60].sum(2).min() > 60, a[:60].sum(2).min())
            check(f"planet {h:g}: daylight", min(sun) > 0.2, sun)
    check("planet: the ball gives way to the ground", [s[4] for s in seen["all"]][0] == 1.0
          and [s[4] for s in seen["all"]][5] == 0.0 and any(0 < s[4] < 1 for s in seen["all"]),
          [s[4] for s in seen["all"]])


HIFI = """
import numpy as np
from andopy_gui import gl, scene
from andopy_gui.gl import gles as g
from andopy_gui.maker import hifi_view as W, planet_view as V
from procibattle.hifi import geo, hulls, people, rooms
win = gl.window("hifi")
ship, who = hulls.make("fighter", "league", 1, 0.3), people.make("human", "crew", 1, 0.25)
inn = rooms.Interior("league", 1, 0.5)
inn.room("office", -4, -4, 4, 4, 3.0)
inn.build()
kept, counted = {}, []


def frame(f):
    if not kept:
        kept.update(view=W.View(0.5), ship=W.Thing(ship.body.arrays()),
                    who=W.Thing(who.arrays), inn=W.Thing(inn.solid.arrays()))
    n, view = len(counted), kept["view"]
    look = V.Look(scene.Camera((0, 0, 0), (0, 0, -1), (0, 1, 0), 50.0), f, (0, 0, 0), sun=(0.5, 0.6, 0.6))
    g.glClearColor(0, 0, 0, 1)                                  # (whatever was drawn before in this window)
    g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
    if n == 0:
        things = [(kept["ship"], geo.place((0, 0, -24), yaw=30, pitch=20), {"macro": ship.macro})]
        view.begin(look)
        view.shadows(things, (0, 0, -24), 12)
    else:
        things = [(kept["inn"], geo.place((0, -1.6, -3.5))),
                  (kept["who"], geo.place((0, -1.6, -3)), who.pose("walk" if n == 1 else "wave", 0.4))]
        view.begin(look, sky=inn.sky, ground=inn.ground, outside=0.0)
        view.lamps([(np.add(a, (0, -1.6, -3.5)), c, r) for a, c, r in inn.lamps])
    view.draw(things, 0.1, 500.0)
    counted.append((view.counted, g.glGetError()))
"""


def test_hifi_view():
    """The high-detail ships, rooms and people: drawn whole, lit, and moving."""
    shots = {k: os.path.join(SHOTS, f"hifi{k}.png") for k in (1, 2, 3)}
    ran = harness.run(program("hifi.py", HIFI + "\n\ngl.run(win, frame)\n"), frames=3, size=(320, 240), save=shots)
    counted = ran.globals["counted"]
    check("hifi: drawn without a fault", len(counted) == 3 and all(n > 1000 and not e for n, e in counted), counted)
    a, b, c = (np.asarray(pngio.read_png(shots[k]), float)[:, :, :3] for k in (1, 2, 3))
    lit = a.sum(2) > 40
    check("hifi: a ship against the dark", 0.02 < lit.mean() < 0.6 and not lit[:20].any(), lit.mean())
    check("hifi: a room lit all through", np.median(b.sum(2)) > 90, np.median(b.sum(2)))
    check("hifi: someone in it, moving", (np.abs(b - c).sum(2) > 30).mean() > 0.002, np.abs(b - c).mean())


TEXELS = """
import math
import numpy as np
from andopy_gui import gl, scene
from andopy_gui.gl import gles as g
from andopy_gui.maker import planet_view as V, texel_screen as T
win = gl.window("texels")
kept, faults = {}, []
EYES = [((0.0, 0.0, 0.0), 0.0), ((0.4, 0.1, -0.3), 0.12), ((0.4, 0.1, -0.3), 0.12), ((3.0, 0.0, 0.0), 0.0),
        ((0.4, 0.1, -0.3), 0.12)]


def wall():                                             # squares of 10 cm, no two alike, three metres off
    n, d = 90, 0.10
    a, b = np.meshgrid(np.arange(n), np.arange(n))
    at = np.stack([a.ravel(), b.ravel()], 1)[:, None] + [(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)]
    pos = np.concatenate([(at - n / 2) * d, np.full((n * n, 6, 1), -3.0)], 2).reshape(-1, 3)
    rgb = np.repeat(np.random.default_rng(2).uniform(0.1, 0.9, (n * n, 3)), 6, 0)
    return scene.Mesh(pos, None, None, np.concatenate([rgb, np.ones((len(rgb), 1))], 1))


def frame(f):
    if not kept:
        kept.update(wall=wall(), t=T.Texels(128, False), s=scene.Shader('''#version 300 es
layout(location = 0) in vec3 position;
layout(location = 3) in vec4 color;
uniform mat4 view, projection;
uniform vec3 eye;
out vec4 v;
void main() { v = color; gl_Position = projection * view * vec4(position - eye, 1.0); }''', '''#version 300 es
precision mediump float;
in vec4 v;
out vec4 frag;
void main() { frag = v; }'''))
    k = len(faults)
    eye, yaw = EYES[min(k, 4)]
    texels = k != 2
    q = kept["t"].begin(f, 50.0) if texels else f
    look = V.Look(scene.Camera((0, 0, 0), (math.sin(yaw), 0, -math.cos(yaw)), (0, 1, 0), 50.0), q, eye, time=k * 9.0)
    g.glClearColor(0, 0, 0, 1)
    g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
    g.glEnable(g.GL_DEPTH_TEST)
    g.glDisable(g.GL_CULL_FACE)
    s = kept["s"].use()
    for name, v in (("view", look.view), ("projection", look.projection(0.1, 50.0)), ("eye", eye)):
        s.set(name, v)
    kept["wall"].draw()
    if texels:
        kept["t"].take(look, 0.1, 50.0)
        shell = kept["t"].shell("room", np.eye(3), eye, 1.0, now=look.time)
        kept["t"].finish(look, [shell])
        kept.setdefault("points", []).append(kept["t"].points["room"][1][1].tolist())
    faults.append(g.glGetError())
"""


def test_texel_screen():
    """The texel look over a picture: whole texels, that stay where they are on a wall as you move and turn."""
    import math
    shots = {k: os.path.join(SHOTS, f"texels{k}.png") for k in (1, 2, 3, 5)}
    ran = harness.run(program("texels.py", TEXELS + "\n\ngl.run(win, frame)\n"), frames=5, size=(480, 360), save=shots)
    check("texels: drawn without a fault", ran.globals["faults"][:5] == [0] * 5, ran.globals["faults"])
    points = ran.globals["kept"]["points"]
    check("texels: seen from one point till you're well away from it", points[0] == points[1] == [0, 0, 0]
          and points[2] == [3, 0, 0], points)
    a, b, plain, other = (np.asarray(pngio.read_png(shots[k]), int)[:, :, :3] for k in (1, 2, 3, 5))
    y, x = np.mgrid[0:360, 0:480]                            # where in the first picture what's in the second is
    t = math.tan(math.radians(25))
    u, v = ((x + 0.5) / 240 - 1) * t * 4 / 3, (1 - (y + 0.5) / 180) * t
    c, s = math.cos(0.12), math.sin(0.12)
    way = np.stack([u * c + s, v, u * s - c], -1)
    p = np.array((0.4, 0.1, -0.3)) + way * (-2.7 / way[..., 2])[..., None]
    x0 = np.floor((p[..., 0] / 3 / t / 4 * 3 + 1) * 240).astype(int)
    y0 = np.floor((1 - p[..., 1] / 3 / t) * 180).astype(int)
    ok = (x0 >= 0) & (x0 < 480) & (y0 >= 0) & (y0 < 360)
    # (the last is the same view in texels seen from the eye, that don't)
    off = [np.abs(a[y0[ok], x0[ok]] - q[ok]).max(-1).mean() for q in (b, other)]
    check("texels: they stay put", ok.mean() > 0.6 and off[0] < 16 and off[0] < off[1] * 0.55, (ok.mean(), off))
    runs = [(np.abs(np.diff(q, axis=1)).max(2) > 0).mean() for q in (b, plain)]
    check("texels: over the picture's own edges", (np.abs(b - plain).max(2) > 30).mean() > 0.1, runs)


def test_strategy_play():
    """Wintergate: the title, a barracks bought by touch, the menu, a win and its stars, a loss, and the ice road."""
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(6)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        w = game.world
        seen["sides"] = [(s.name, s.people, s.ai) for s in w.sides]
        seen["names"] = [t.spec["title"] for t in w.of(0, "rigger")][0], game.count(0, "rigger")
        game.war.go(*w.field.starts[0])

    def tap(view, g):
        game = g["game"]
        t = game.world.of(0, "command")[0]
        x, y = game.war.screen(*game.war.scene.ground.flat(t.x, t.y))
        harness.touch(view, "down", x, y, 1)

    def tapped(view, g):
        game = g["game"]
        t = game.world.of(0, "command")[0]
        x, y = game.war.screen(*game.war.scene.ground.flat(t.x, t.y))
        harness.touch(view, "up", x, y, 1)

    def order(view, g):
        game = g["game"]
        seen["chosen"] = [t.kind for t in game.war.things()]
        ore = game.world.sides[0].ore
        next(q for q in game.war.card() if q and q["title"] == "Navvy")["act"]()
        seen["spent"] = ore - game.world.sides[0].ore
        x0, y0, x1, y1 = game.menu_btn.rect()
        harness.touch(view, "down", (x0 + x1) / 2, (y0 + y1) / 2, 2)

    def menu(view, g):
        game = g["game"]
        x0, y0, x1, y1 = game.menu_btn.rect()
        harness.touch(view, "up", (x0 + x1) / 2, (y0 + y1) / 2, 2)
        seen["menu"], seen["t"] = game.menu_open, game.world.t

    def shut(view, g):
        game = g["game"]
        seen["still"] = game.world.t == seen["t"]
        game.menu_open = False
        game.bring(1, "nipper", 3, 20, 20)
        seen["came"] = game.count(1, "nipper")
        for t in game.world.of(1, "nipper"):
            game.world._gone(t, game.world.of(0, "command")[0])

    def win(view, g):
        game = g["game"]
        seen["felled"] = game.flags["fell"]
        game.world._end(0)

    def won(view, g):
        game = g["game"]
        seen["won"], seen["stars"], seen["next"] = game.ended, dict(game.stars), game.unlocked(1)
        seen["flag"], seen["errors"] = game.flags.get("won"), list(game.scripts.errors)
        game.go(1)

    def road(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["mark"] = game.war.marks[0][:3]
        for t in list(game.world.units(0)):
            if t.tag == "keep":
                game.world._gone(t, game.world.of(1, "maw")[0])

    def lost(view, g):
        game = g["game"]
        seen["lost"] = game.ended, "The Ice Road" in game.stars, [q.get("done") for q in game.world.goals]
        seen["errors2"] = list(game.scripts.errors)

    game = PLAYSTAGES % {"work": WORK, "name": "wintergate", "mod": "strategy_play", "cls": "Battles"}
    r = harness.run(program("play_strategy.py", game), frames=300, size=(960, 540),
                    save={3: shot("maker_strategy_title.png"), 30: shot("maker_strategy_start.png"),
                          46: shot("maker_strategy_menu.png"), 210: shot("maker_strategy_end.png"),
                          222: shot("maker_strategy_road.png"), 298: shot("maker_strategy_lost.png")},
                    script={4: [go], 6: [ready], 20: [tap], 23: [tapped], 32: [order], 35: [menu], 48: [shut],
                            60: [win], 212: [won], 214: [road], 296: [lost]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("strategy: it opens on its title, the first battle open", seen.get("title") == "title"
          and seen.get("locked") == [True] + [False] * 5, seen)
    check("strategy: its sides", seen.get("sides") == [("Wintergate", "compact", None),
                                                          ("The Thaw", "skarn", "easy")], seen)
    check("strategy: the game's own names", seen.get("names") == ("Navvy", 8), seen)
    check("strategy: a tap chooses, and the card buys", seen.get("chosen") == ["command"] and seen["spent"] == 50, seen)
    check("strategy: the menu's button stops the clock", seen.get("menu") and seen["still"], seen)
    check("strategy: scripts bring troops and hear of them", seen.get("came") == 3 and seen["felled"] == 3, seen)
    check("strategy: a win has three stars, and opens the next", seen.get("won") == "won" and seen["next"]
          and seen["stars"] == {"The Thaw": 3} and seen["flag"] == 1, seen)
    check("strategy: the mark on the ice road", seen.get("mark") == (76, 10, 4), seen)
    check("strategy: losing the crawler loses it", seen.get("lost") == ("lost", False, [None, False]), seen)
    check("strategy: the script ran without errors", seen.get("errors") == [] and seen["errors2"] == [], seen)
    for name in ("title", "start", "menu", "end", "road", "lost"):
        check(f"strategy: maker_strategy_{name}.png is drawn", busy(shot(f"maker_strategy_{name}.png")) > 10)


def test_saves_strategy():
    def look(game):
        w = game.world
        return {"stars": dict(game.stars), "index": game.index, "mark": w.mark() if w.t == 40 else None, "t": w.t,
                "ranger": w.of(0, "trooper")[0].hp, "at": [round(v, 1) for v in game.war.cam],
                "won": game.flags.get("won")}

    def change(game):
        game.stars = {"The Thaw": 3, "The Ice Road": 1}
        game.go(1)
        _stage_ready(game)
        game.world.of(0, "trooper")[0].hp = 33.0
        for _ in range(40):
            game.world.step()
        game.world.pop_events()
        game.war.go(60, 20)
        game.flags["won"] = 2
        return look(game)

    _saved("wintergate", change, look, first=6, frames=8)


def test_editor_stealth():
    from andopy_gui.maker import stealth
    seen = {}

    def start(view, g):
        g["app"].open("lostproperty", "lostproperty")

    def made(d):
        while d.made() is None or d.worker.thread.is_alive():
            d.worker.thread.join()
        d.made()

    def show(view, g):
        ed = g["app"].editor
        ed.tab = ed.map_side.TAB
        ed.map_side.sel = 4
        ed.map_side.chosen()
        made(ed.map_side)

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        s = d.m.site
        x, z = d.round(0)[0]
        seen["own"] = d.spec["guards"][0]["round"]
        k = next(r["id"] for r in s.usable() if r["id"] != d.room_at(x, z))
        to = s.middle(k)
        _drag(ed, (x, z), to)                                       # the guard, to another room
        a = d.spec["guards"][0]["round"][0]
        seen["guard"] = math.hypot(a[0] - to[0], a[1] - to[1]) < 1.0, d.picked
        _drag(ed, a, (s.x0 - 40, s.z0 - 40))                        # and off the map: it stays inside
        seen["stays"] = d.room_at(*d.spec["guards"][0]["round"][0]) is not None
        made(d)
        g0 = d.m.guards[0]
        a = d.spec["guards"][0]["round"][0]
        seen["there"] = math.hypot(g0.x - a[0], g0.z - a[1]) < 1.0
        out = next(q for q in d.m.site.doors if q.way_out and q is not d.m.site.way_in)
        d.release(out.x, out.z, True)
        seen["door"] = d.picked
        d.spec["door"] = out.id
        made(d)
        seen["way in"] = d.m.site.way_in.id == out.id
        x0, z0, x1, z1 = s.rooms[k]["rect"]
        for at in ((x0 + 1, z0 + 1), (x1 - 1, z0 + 1), (x0 + 1, z1 - 1), (x1 - 1, z1 - 1), s.middle(k)):
            d.held = False
            d.release(*at, True)
            if d.picked == ("room", k):
                break
        seen["room"] = d.picked == ("room", k)
        d.spec["lamps"][str(k)] = False
        d.spec["cameras"] = [k]
        made(d)
        seen["dark"] = d.m.site.on[k], [t.room for t in d.m.site.of("camera")] == [k]
        seen["valid"] = proj.validate(ed.project.data)

    def play(view, g):
        g["app"].editor.play(1, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = game.index, game.slot, len(game.night.site.of("camera"))

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["back"] = ed.game is None and ed.region.enabled
        bad = {}
        for place in ("pub", "jail", "history"):
            d._set_place(d.spec, place)
            made(d)
            bad[place] = proj.validate(ed.project.data), d.wrong, d.m.site.variant
        seen["places"] = bad
        d.picked = "guard", 0, 0

    harness.run(program("edit_stealth.py", EDIT % {"games": os.path.join(WORK, "games_stealth")}), frames=110,
                size=(1000, 620), save={20: shot("maker_stealth_edit.png"), 40: shot("maker_stealth_edit2.png"),
                                        106: shot("maker_stealth_edit3.png")},
                script={5: [start], 10: [show], 22: [draw], 44: [play], 48: [playing], 60: [stop], 70: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor stealth: a guard's dragged, and the round's laid out by hand", seen.get("own", 1) is None
          and seen["guard"] == (True, ("guard", 0, 0)) and seen["stays"] and seen["there"], seen)
    check("editor stealth: in by another door", seen.get("door", ("",))[0] == "door" and seen["way in"], seen)
    check("editor stealth: a tap chooses a room, to darken and to watch", seen.get("room")
          and seen["dark"] == (False, True), seen)
    check("editor stealth: still valid", seen.get("valid") == [], seen)
    check("editor stealth: Play here breaks in", seen.get("here") == (4, None, 1), seen)
    check("editor stealth: and back", seen.get("back"), seen)
    check("editor stealth: other buildings", all(v == ([], [], k) for k, v in seen["places"].items()), seen)
    check("editor stealth: every place has a name", len(stealth.PLACES) == 14)
    for name in ("maker_stealth_edit.png", "maker_stealth_edit2.png", "maker_stealth_edit3.png"):
        check(f"editor stealth: {name} is drawn", busy(shot(name)) > 10)


def test_editor_climb():
    """The climbing editor: a hold dragged, others tapped on, a gap that's noticed, another size, and Play here."""
    from procibattle import crag as C
    seen = {}

    def start(view, g):
        g["app"].open("thrumble", "thrumble")

    def made(d):
        while d.made() is None or d.worker.thread.is_alive():
            d.worker.thread.join()
        d.made()

    def show(view, g):
        ed = g["app"].editor
        ed.tab = ed.map_side.TAB
        ed.map_side.sel = 1
        ed.map_side.chosen()
        made(ed.map_side)

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["seeds"] = d.spec["holds"] is None and d.high == d.crag.top
        x, y, kind = d.crag.holds[4]
        mid = y - C.HOLDS[kind][1] * C.CELL / 2 * (1 if C.HOLDS[kind][2] > 0 else -1)
        _drag(ed, (x, -mid), (x + 0.3, -mid - 0.1))
        q = d.spec["holds"][4]
        seen["moved"] = d.picked == ("holds", 4) and abs(q[0] - x - 0.3) < 0.06 and abs(q[1] - y - 0.1) < 0.06
        seen["keeps"] = len(d.spec["crystals"]) == len(d.crag.crystals) > 0
        n = len(d.spec["holds"])
        d.put, d.kind = "holds", "horn"
        d.press(3.6, -8.0)
        d.held = False
        d.release(3.6, -8.0, True)
        seen["put"] = len(d.spec["holds"]) - n, d.spec["holds"][-1], d.picked == ("holds", n)
        made(d)
        seen["there"] = d.crag.grip((3.6, 8.0, d.crag.out(3.6, 7.9) + 0.25)) is not None
        had = [len(d.rows(q)) for q in ("ledges", "crystals")]
        for sort in ("ledges", "bumps", "crystals"):
            d.put = sort
            d.release(-2.0, -9.0, True)
        seen["more"] = [len(d.spec[q]) - n for q, n in zip(("ledges", "crystals"), had)], d.spec["bumps"][-1][:2]
        seen["valid"] = proj.validate(ed.project.data)
        d.put, d.picked = "", ("holds", 4)
        made(d)

    def play(view, g):
        g["app"].editor.play(1, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = game.index, game.slot, len(game.crag.holds) == len(game.spec["holds"]), game.stage

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["back"] = ed.game is None and ed.region.enabled
        d.spec["holds"] = [q for q in d.spec["holds"] if not 5.5 < q[1] < 8.2]
        d.spec["ledges"] = []
        made(d)
        seen["gap"] = d.high, d.wrong
        rocks = {}
        for rock in C.ROCKS:
            d.spec["rock"] = rock
            made(d)
            rocks[rock] = proj.validate(ed.project.data), d.crag.rock
        d.spec["tall"], d.spec["need"] = 8.0, 0
        d._cut(d.spec)
        made(d)
        seen["rocks"], seen["cut"] = rocks, (proj.validate(ed.project.data), d.crag.top)
        d.spec["tall"] = 12.0
        made(d)

    harness.run(program("edit_climb.py", EDIT % {"games": os.path.join(WORK, "games_climb")}), frames=96,
                size=(1000, 620), save={20: shot("maker_climb_edit.png"), 40: shot("maker_climb_edit2.png"),
                                        92: shot("maker_climb_edit3.png")},
                script={5: [start], 10: [show], 22: [draw], 44: [play], 48: [playing], 60: [stop], 70: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor climb: the seed's wall can be climbed", seen.get("seeds"), seen)
    check("editor climb: a hold's dragged, and the crystals stay", seen.get("moved") and seen.get("keeps"), seen)
    check("editor climb: a tap puts another, to be held", seen.get("put") == (1, [3.6, 8.0, "horn"], True)
          and seen.get("there"), seen)
    check("editor climb: and ledges, bumps and crystals", seen.get("more") == ([1, 1], [-2.0, 9.0])
          and seen.get("valid") == [], seen)
    check("editor climb: Play here has that wall", seen.get("here") == (1, None, True, None), seen)
    check("editor climb: and back", seen.get("back"), seen)
    check("editor climb: a gap's noticed", seen["gap"][0] < 8 and any("no way up past" in w for w in seen["gap"][1]),
          seen["gap"])
    check("editor climb: every rock", all(v == ([], k) for k, v in seen["rocks"].items()), seen["rocks"])
    check("editor climb: what's off a smaller wall goes", seen.get("cut") == ([], 8.0), seen)
    for name in ("maker_climb_edit.png", "maker_climb_edit2.png", "maker_climb_edit3.png"):
        check(f"editor climb: {name} is drawn", busy(shot(name)) > 10)


def test_climb_flat():
    """Thrumble Bells without a headset: every climb can be won, the cliff to look round, and what to do about it; and
    a saved climb. (tests/xr climbs one.)"""
    from andopy_gui.maker import climb
    seen = {}
    p = presets.make("thrumble")
    check("climb: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    climbs = proj.climb_settings(p.data)["climbs"]
    check("climb: there's a way up each", len(climbs) == 7 and all(climb.check(m) == [] for m in climbs),
          [climb.check(m) for m in climbs])

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(3)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["from"] = list(game.round)
        game.keys.held.update(("w", "d"))

    def looked(view, g):
        game = g["game"]
        seen["round"] = game.round[1] > seen["from"][1] and game.round[0] > seen["from"][0]
        seen["clock"], seen["errors"] = game.run.took, list(game.scripts.errors)

    harness.run(program("climb_flat.py", PLAYSTAGES % {"work": WORK, "name": "thrumble", "mod": "climb_play",
                                                       "cls": "Climbs"}), frames=40, size=(960, 540),
                save={2: shot("maker_climb_title.png"), 36: shot("maker_climb_flat.png")},
                script={4: [go], 8: [ready], 34: [looked]})
    check("climb: the first is open, the rest wait", seen.get("title") == "title"
          and seen.get("locked") == [True, False, False], seen)
    check("climb: on a flat screen you can look round it", seen.get("round") and seen.get("clock") == 0.0, seen)
    check("climb: no script errors", seen.get("errors") == [], seen)
    for name in ("title", "flat"):
        check(f"climb: maker_climb_{name}.png is drawn", busy(shot(f"maker_climb_{name}.png")) > 10)

    def change(game):
        game.run.took, game.run.falls, game.run.started = 33.0, 2, True
        game.run.got.add(0)
        return game.run.kept()

    def look(game):
        return game.run.kept()

    _saved("thrumble", change, look, first=6, frames=8)


def test_backrooms_rules():
    """The backrooms' rules, without a window: every wander of Underhum can be won, by one who walks; what's far off
    changes with the clock, what's near or held by an anchor doesn't; and a saved game has the base and nothing else."""
    import walker
    from andopy_gui.maker import backrooms
    from procibattle import backrooms as B
    p = presets.make("underhum")
    check("backrooms: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    wanders = proj.backrooms_settings(p.data)["wanders"]
    for w in wanders:
        r = walker.run(**dict(w, creatures=0))
        seen, most = [], [0]

        def look(r, seen=seen, most=most):
            most[0] = max(most[0], len(r.world.recipes))
            if r.level.name not in seen:
                seen.append(r.level.name)
        state = walker.play(r, seen=look)
        check(f"backrooms: {w['name']} can be won", state == "won" and backrooms.stars(w, r) >= 1,
              (state, r.took, seen))
        if w["goal"] == "escape":
            check("backrooms: by every level in turn", seen == backrooms.levels(w), seen)
        check("backrooms: and the place is never big", most[0] < 120, most)

    now = [100.0]
    r = walker.run(lambda: now[0], levels=["offices"], seed=5, creatures=0, anchor_first=True, luck=0.0)
    side = B.N * r.world.cell

    def like(c):
        q = r.world.plan(*c)
        return None if q is None else (q.what.tobytes(), q.floor.tobytes())
    base = r.world.at(r.x, r.z)
    check("backrooms: an anchor's set down", r.set_anchor() and base in r.world.pinned() and r.home)
    held = {c: like(c) for c in r.world.pinned()}
    far = (base[0] + 7, base[1])
    r.world.walk([((far[0] + 0.5) * side, (far[1] + 0.5) * side)])
    there, was = like(far), like((far[0] + 1, far[1]))
    now[0] += 3.0                                        # one shift on
    r.world.walk([((far[0] + 0.5) * side, (far[1] + 0.5) * side)])
    check("backrooms: nothing changes round anybody", like(far) == there and like((far[0] + 1, far[1])) == was)
    r.world.walk([(r.x, r.z)])
    check("backrooms: what's anchored is as it was", {c: like(c) for c in held} == held and len(held) == 9, len(held))
    r.world.walk([((far[0] + 0.5) * side, (far[1] + 0.5) * side)])
    check("backrooms: what nobody saw has changed", there is not None and like(far) not in (None, there))

    at = r._free(r.x + 1.0, r.z)
    r.world.walk([(r.x, r.z)])
    r.hand = 3
    r.put_down((at[0], 1.0, at[1]))
    for _ in range(60):
        r.step(0.05)
    r.x, r.z = r._free((base[0] + 4.5) * side, (base[1] + 0.5) * side)
    r.step(0.05)
    out = r.world.at(r.x, r.z)
    kept = json.loads(json.dumps(r.kept()))
    outside = like(out)
    again = backrooms.Run(r.spec, lambda: now[0], kept)
    r2, r = r, again
    check("backrooms: gone on with in the same shift, it's all as it was", like(out) == outside
          and math.hypot(again.x - r2.x, again.z - r2.z) < 0.01, (again.x, r2.x))
    now[0] += 6.0
    r = later = backrooms.Run(r2.spec, lambda: now[0], kept)
    check("backrooms: after a shift, it's another place, with room to stand", like(out) not in (None, outside)
          and not later.world.solid(later.x, later.z))
    later.world.walk([((base[0] + 0.5) * side, (base[1] + 0.5) * side)])
    check("backrooms: but the base is there, and what was left in it", {c: like(c) for c in held} == held
          and any(t.kind == "loose" and t.which == 3 for t in later.lying), [t.kind for t in later.lying])
    check("backrooms: and one can walk home", bool(later.world.path(
        (later.x, later.z), ((base[0] + 0.5) * side, (base[1] + 0.5) * side), 1, 60000, True, True)))
    check("backrooms: a save is small", len(json.dumps(kept)) < 20000, len(json.dumps(kept)))

    bad = dict(p.data, backrooms=dict(p.data["backrooms"], wanders=[dict(wanders[0], levels=["attic"], hours=0)]))
    check("backrooms: nonsense is noticed", len(proj.validate(bad)) >= 2, proj.validate(bad))


def test_backrooms_play():
    """Underhum on a flat screen: walked into, the torch, a note, a throw, a locker, on to another level, caught, and
    out; and a saved wander."""
    from andopy_gui.maker import backrooms
    seen = {}

    def drive(view, g):
        yield
        game = g["game"]
        game.clock = lambda: 100.0
        seen["title"] = game.state
        game.slot.clear()
        yield
        game.list()[0].update(creatures=0, outages=False)
        game.go(0)
        yield
        _stage_ready(game)
        r = game.run

        def lit():
            for _ in range(2500):
                if game.dim < 0.02 and r.next is None:
                    return
                time.sleep(0.004)
                yield
        yield from lit()
        x, z = r.x, r.z
        game.keys.held.add("w")
        for _ in range(25):
            yield
        game.keys.held.discard("w")
        seen["walked"] = math.hypot(r.x - x, r.z - z)
        x0, y0, x1, y1 = game.buttons["torch"].rect()    # (a finger's tap on TORCH, twice: on and off)
        seen["taps"] = []
        for how in ("down", "up", "down", "up"):
            harness.touch(view, how, (x0 + x1) / 2, (y0 + y1) / 2, 7)
            yield
            yield
            seen["taps"].append(r.torch)
        game.keys.tapped.add("f")
        yield
        yield
        seen["torch"] = r.torch, game.place.torch is not None
        r.lying.append(backrooms.Thing("note", r.eye + r.ahead() * 0.9 - (0, 0.05, 0), which=1))
        yield
        yield
        seen["aim"] = game.target is not None and game.target.kind
        game.keys.tapped.add("e")
        yield
        yield
        seen["note"], seen["read"] = game.note_up, len(r.read)
        yield
        yield
        game.keys.tapped.add("e")
        yield
        yield
        seen["away"] = game.note_up
        r.hand, r.pitch = 1, 0.2
        game.keys.tapped.add("q")
        yield
        yield
        seen["thrown"] = r.hand, len(r.lying)
        for name in ("tunnels", "hotel"):
            r.next = (name, None)
            yield
            yield from lit()
            seen[name] = r.level.name
            for _ in range(4):
                yield
        r.spec["chances"] = r.chances = 2
        r.taken_by(backrooms.B.lurkers.Lurker(r.world, "porter", r.x, r.z, r.rng, 1.0))
        yield
        yield from lit()
        seen["caught"] = r.state, r.chances, r.caught
        x, z = r.x, r.z
        seen["saved"] = bool(game.save())
        r.state = "won"
        r.events.append(("won",))
        for _ in range(80):
            yield
        seen["won"], seen["over"], seen["stars"] = r.state, game.over, dict(game.stars)
        seen["errors"] = list(game.scripts.errors)
        yield

    harness.run(program("backrooms_play.py", PLAYSTAGES % {
        "work": WORK, "name": "underhum", "mod": "backrooms_play", "cls": "Wanders"}), frames=9000, size=(960, 540),
        save={3: shot("maker_backrooms_title.png"), 40: shot("maker_backrooms.png")}, drive=drive)
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("backrooms: a tap on TORCH is the torch's, in the middle of where one looks round",
          seen["taps"] == [True, True, False, False], seen["taps"])
    check("backrooms: W walks", seen.get("title") == "title" and seen.get("walked", 0) > 0.8, seen)
    check("backrooms: F is the torch", seen.get("torch") == (True, True), seen)
    check("backrooms: a note's read, and put away", seen.get("aim") == "note" and seen.get("note") and seen["read"] == 1
          and seen.get("away") == "", seen)
    check("backrooms: Q throws", seen.get("thrown") == (None, 1), seen)
    check("backrooms: on from level to level", seen.get("tunnels") == "tunnels" and seen.get("hotel") == "hotel", seen)
    check("backrooms: caught, and put back", seen.get("caught") == ("in", 1, 1), seen)
    check("backrooms: out", seen.get("won") == "won" and seen.get("over") and seen.get("stars"), seen)
    check("backrooms: no script errors", seen.get("errors") == [], seen)
    check("backrooms: maker_backrooms.png is drawn", busy(shot("maker_backrooms.png")) > 10)

    def change(game):
        r = game.run
        r.bag["drink"], r.battery, r.took = 3, 0.5, 77.0
        return r.level.name, round(r.x, 2), round(r.z, 2), dict(r.bag), r.battery

    def look(game):
        r = game.run
        return r.level.name, round(r.x, 2), round(r.z, 2), dict(r.bag), r.battery

    _saved("underhum", change, look, first=6, frames=8)


def test_backrooms_arches():
    """The ways to the hub: an arch in each of the places without a number, and the street's front door in the others.
    One's out of it all by them, but it isn't won: it goes on from there. None of it where there's no hub."""
    import walker
    from andopy_gui.maker import backrooms
    B = backrooms.B

    def begin(start=None, hub=True, kept=None, **said):
        return backrooms.Run(walker.spec(creatures=0, **said), lambda: 100.0, start=start, hub=hub, kept=kept)

    def goals(r):
        for _ in range(20):
            r.step(0.05)
        return {g["kind"] for g in r.world.goals}

    for start, name in (("poolrooms", "pools"), ("funrooms", "playrooms")):
        r = begin(start, seed=4)
        check(f"in by the {start}", r.level.name == name)
        check(f"an arch in the {name}", "hub" in goals(r), r.world.goals)
        goal = next(g for g in r.world.goals if g["kind"] == "hub")
        side = B.N * r.world.cell
        while r.state == "in" and r.took < 400:          # walked to, and through, by somebody who presses nothing
            got = walker.before(r, goal)
            if got is None:
                x, z = ((q + 0.5) * side for q in goal["at"])
                k = min(1.0, 22.0 / max(1e-6, math.hypot(x - r.x, z - r.z)))
                walker.go(r, r._free(r.x + (x - r.x) * k, r.z + (z - r.z) * k), 1.0, 60.0)
            elif walker.go(r, got[1]):
                m = backrooms.frame_of(r.world, goal["at"], got[0])
                for _ in range(80):
                    if r.state == "in":
                        r.step(0.05, (m[0, 3] - r.x, m[2, 3] - r.z))
        check(f"{name}: out by it, and it isn't won", (r.state, r.to) == ("aside", name)
              and ("aside", name) in r.events and not any(e[0] == "won" for e in r.events), (r.state, r.to, r.took))
        again = begin(hub=True, seed=4, kept=json.loads(json.dumps(r.kept())))
        q = np.linalg.inv(m) @ (again.x, again.y, again.z, 1.0)
        check(f"{name}: and back before it, facing away", again.level.name == name and again.state == "in"
              and 0.8 < q[2] < 2.2 and abs(q[0]) < 0.8, q)
        goals(again)
        check(f"{name}: and not straight through it again", again.state == "in", again.state)
        r = begin(start, False, seed=4)
        check(f"{name}: none where there's no hub", "hub" not in goals(r), r.world.goals)

    def doors(r):
        return [(c, s) for x in range(-2, 3) for z in range(-2, 3) for c in [(x, z)]
                for p in [r.world.plan(*c)] if p is not None for s in p.spots if s["kind"] == "street"]

    r = begin(seed=3, luck=100.0)
    r.world.walk([(0.0, 0.0)])
    found = doors(r)
    check("front doors about, with enough luck", len(found) > 0, len(found))
    r.through(*found[0], "street")
    check("and one leads to the street", (r.state, r.to) == ("aside", "street"), (r.state, r.to))
    r = begin(seed=3, luck=100.0, hub=False)
    r.world.walk([(0.0, 0.0)])
    check("and none without a hub", doors(r) == [], doors(r))


def test_backrooms_aside():
    """The two places that have no number: found, swum, climbed out of, waded, left again; the slide, and coming in by
    it; and both on a flat screen."""
    import walker
    from andopy_gui.maker import backrooms
    B = backrooms.B
    r = walker.run(seed=5, creatures=0)
    spot = r.x, r.z
    r.aside("poolrooms")
    r.enter(*r.next)
    L, w = r.level, r.world
    check("the poolrooms are where a hidden way leads", L.name == "pools" and L.number is None
          and r.back[0] == "yellow")

    def cells(ok):
        for c in sorted(w.recipes, key=lambda c: (max(map(abs, c)), c)):
            p = w.plan(*c)
            for i in range(4, 28):
                for j in range(4, 28):
                    if ok(p, i, j):
                        yield ((c[0] * B.N + i + 0.5) * w.cell, (c[1] * B.N + j + 0.5) * w.cell)

    r.x, r.z = next(cells(lambda p, i, j: (p.what[i - 2:i + 3, j - 2:j + 3] == 0).all()
                          and p.floor[i - 2:i + 3, j - 2:j + 3].max() < -2.4))
    r.y = -0.5
    for _ in range(80):
        r.step(0.05)
    check("deep water carries them, with their eyes over it", r.swims and 0 < r.eye[1] - L.water < 0.3, r.eye[1])
    for _ in range(40):
        r.step(0.05, up=-1.0)
    low = r.breath
    check("and they can go under", r.under and r.eye[1] < L.water - 0.8 and low < 1.0, (r.eye[1], low))
    for _ in range(80):
        r.step(0.05)
    check("and come up again to breathe", not r.under and r.breath > low, r.breath)

    # a ladder; and the brink, with a heave
    c, s, at = next((c, s, (c[0] * B.N * w.cell + s["x"], c[1] * B.N * w.cell + s["z"])) for c in w.recipes
                    for s in w.plan(*c).spots if s["kind"] == "ladder")
    f = backrooms.frame_of(w, c, s)
    for how in ("ladder", "heave", "no heave"):
        r.x, r.z = (f[:3, :3] @ (1.0 if how != "ladder" else 0.0, 0, 0.5) + f[:3, 3])[[0, 2]]
        r.y = L.water - backrooms.TALL
        for _ in range(10):
            r.step(0.05)
        if how == "ladder":
            r.press(next(u for u in r.usable(r.x, r.z) if u.kind == "ladder"))
        else:
            for _ in range(30):
                r.step(0.05, tuple(-f[[0, 2], 2]), jump=how == "heave")
        check(f"out of the pool: {how}", (abs(r.y) < 0.5 and not r.swims) == (how != "no heave"), (how, r.y, at))

    # the one who lives there keeps to the deep
    x, z = next(cells(lambda p, i, j: (p.what[i - 2:i + 3, j - 2:j + 3] == 0).all()
                      and p.floor[i - 2:i + 3, j - 2:j + 3].max() < -2.4))
    one = B.lurkers.Lurker(w, "bather", x, z, r.rng, 1.0)
    least = 9.0
    for k in range(1500):
        one.step(0.05, {"x": r.x, "z": r.z, "seen": 1.0}, [(r.x, r.z, 30.0)] if k % 40 == 0 else ())
        least = min(least, w.depth(one.x, one.z))
    check("what's in the water stays in the deep of it", least >= 0.6, least)
    r.out()
    check("and the way out leads back to where they were", r.next[0] == "yellow"
          and math.hypot(r.next[1][0] - spot[0], r.next[1][1] - spot[1]) < 0.1, r.next)

    # walked right through, both of them, by somebody who only looks for the way out
    for way, seed in (("poolrooms", 1), ("poolrooms", 6), ("funrooms", 2), ("funrooms", 3)):
        r = walker.run(seed=seed, creatures=0)
        r.aside(way)
        r.enter(*r.next)
        began = r.took
        while r.next is None and r.state == "in" and r.took - began < 600:
            goal, side = r.world.goals[0], B.N * r.world.cell
            got = walker.before(r, goal)
            if got is not None:
                if walker.go(r, got[1]):
                    walker.use(r, got[0], goal)
                continue
            x, z = ((q + 0.5) * side for q in goal["at"])
            k = min(1.0, 22.0 / max(1e-6, math.hypot(x - r.x, z - r.z)))
            walker.go(r, r._free(r.x + (x - r.x) * k, r.z + (z - r.z) * k), 1.0, 60.0)
        check(f"the way out of the {way} can be walked to", (r.next is not None and r.next[0] == "yellow")
              if way == "poolrooms" else r.state == "funrooms", (seed, r.state, r.next, r.took - began))

    # balls to wade in
    r = backrooms.Run(walker.spec(seed=2, creatures=0), lambda: 100.0, start="funrooms")
    check("start=\"funrooms\" is in the playrooms", r.level.name == "playrooms")
    w = r.world
    x, z = next(cells(lambda p, i, j: (p.what[i:i + 4, j] == 0).all() and p.floor[i:i + 4, j].max() < -0.6))
    r.x, r.z, r.y = x, z, w.floor(x, z)
    r.events = []
    for _ in range(20):
        r.step(0.05, (1.0, 0.0))
    gone = r.x - x
    check("balls are slow going, and heard", 0.8 < gone < 1.6
          and any(e[:2] == ("sound", "balls_wade") for e in r.events), gone)
    kept = r.kept()
    r.out()
    check("and there's a way on for whoever came in that way", r.next[0] == "yellow", r.next)
    again = backrooms.Run(walker.spec(seed=2, creatures=0), lambda: 100.0, kept=json.loads(json.dumps(kept)))
    check("a wander's kept there too, but one comes to on dry ground", again.level.name == "playrooms"
          and again.world.floor(again.x, again.z) > again.level.balls and again.y == again.world.floor(again.x, again.z)
          and math.hypot(again.x - (x + gone), again.z - r.z) < 8.0, (again.x, again.y, again.z))
    q = [r.x, r.z]
    r = again
    r.x, r.z, r.y = x, z, w.floor(x, z)
    for _ in range(20):                                  # (somebody who sits, in a headset, has their head low)
        r.step(0.05, (1.0, 0.0), crouch=True)
    check("no slower for whoever's low down", 0.8 < r.x - x < 1.6, (r.x - x, q))

    # in the middle of them there's no floor to speak of: in over one's head, the playrooms have one
    r = backrooms.Run(walker.spec(seed=2, creatures=0, chances=2), lambda: 100.0, start="funrooms")
    w, L = r.world, r.level
    dry = r.safe
    over = lambda p, i, j: p.floor[i, j] < L.over and p.floor[i, j - 1] >= L.over    # noqa: E731
    for a in range(60):
        got = next(cells(over), None)
        if got is not None:
            break
        w.walk([(a * 19.2, 0.0)])
    x, z = got
    for a in range(1, 12):                               # (from where it's shallow)
        if w.floor(x, z - a * w.cell) > -0.7:
            break
    r.x, r.z = x, z - a * w.cell
    w.walk([(r.x, r.z)])
    r.y, r.events = w.floor(r.x, r.z), []
    shut = lambda: r.y + backrooms.TALL < L.balls        # noqa: E731
    for _ in range(400):
        r.step(0.05, (0.0, 1.0))
        if shut():
            break
    said = [e[1] for e in r.events if e[0] == "say"]
    check("it's waded into, step by step, and one's told", shut() and r.caught == 0 and any("floor" in s for s in said),
          (r.y, r.caught, said))
    t = r.took
    for _ in range(200):                                 # (and back out, for whoever thinks better of it)
        r.step(0.05, (0.0, -1.0))
        if r.y > -0.7:
            break
    check("one can still turn round", r.caught == 0 and r.y > -0.7 and r.took - t < 8, (r.caught, r.y, r.took - t))
    for _ in range(400):
        r.step(0.05, (0.0, 1.0 if not shut() else 0.0))
        if r.caught:
            break
    check("who stays under is taken", r.caught == 1 and ("caught", "balls") in r.events and r.state == "in"
          and w.floor(r.x, r.z) > L.balls and math.dist((r.x, r.z), dry) < 1.0, (r.caught, r.state, r.x, r.z, dry))
    r.shut = 0.0
    r.taken_by("balls")
    check("and the last time that's that", r.state == "lost" and r.why == "The playrooms have you.", (r.state, r.why))

    seen = {}

    def drive(view, g):
        yield
        game = g["game"]
        game.clock = lambda: 100.0
        game.slot.clear()
        game.list()[0].update(creatures=0, outages=False)
        game.go(0)
        yield
        _stage_ready(game)
        r = game.run

        def lit():
            for _ in range(2500):
                if game.dim < 0.02 and r.next is None:
                    return
                time.sleep(0.004)
                yield
        yield from lit()
        r.aside("poolrooms")
        yield
        yield from lit()
        seen["pools"] = r.level.name, game.place.level.water
        w, (cx, cz) = r.world, r.world.at(r.x, r.z)
        i, j = next((i, j) for c in [w.plan(cx, cz)] for i in range(2, 30) for j in range(8, 30)
                    if (c.what[i - 1:i + 2, j - 7:j + 1] == 0).all() and not c.low[i - 1:i + 2, j - 7:j + 1].any()
                    and c.floor[i - 1:i + 2, j - 7:j + 1].max() < -0.2)        # (four metres of water before them)
        r.x, r.z, r.yaw = (cx * 32 + i + 0.5) * w.cell, (cz * 32 + j + 0.5) * w.cell, 0.0
        r.y = w.floor(r.x, r.z)
        game.keys.held.add("w")
        for _ in range(40):
            yield
        game.keys.held.discard("w")
        seen["rings"] = sum(q[3] > 0 for q in game.place.rings)
        save[drawn[0] + 1] = shot("maker_backrooms_pools.png")
        for _ in range(3):
            yield
        w = r.world
        for c in w.recipes:
            p = w.plan(*c)
            deep = [(i, j) for i in range(6, 26) for j in range(6, 26)
                    if p.floor[i - 2:i + 3, j - 2:j + 3].max() < -2.4]
            if deep:
                r.x, r.z = ((q * 32 + k + 0.5) * w.cell for q, k in zip(c, deep[len(deep) // 2]))
                break
        r.y, r.pitch = -2.4, 0.7
        yield from lit()
        for _ in range(4):
            r.y = -2.7
            yield
        seen["under"] = r.under
        save[drawn[0] + 1] = shot("maker_backrooms_under.png")
        yield
        r.y = -2.7
        yield
        r.next = ("playrooms", None)
        yield
        yield from lit()
        seen["play"] = r.level.name
        save[drawn[0] + 1] = shot("maker_backrooms_playrooms.png")
        for _ in range(3):
            yield
        r.slide()
        for _ in range(60):
            yield
        seen["down"], seen["over"], seen["saved"] = r.state, game.over, bool(game.save())
        seen["errors"] = list(game.scripts.errors)
        yield

    drawn, save = [0], {-1: ""}

    def counted(view, g):
        for _ in drive(view, g):
            drawn[0] += 1
            yield
        yield

    harness.run(program("backrooms_aside.py", PLAYSTAGES % {
        "work": WORK, "name": "underhum", "mod": "backrooms_play", "cls": "Wanders"}), frames=9000, size=(960, 540),
        save=save, drive=counted)
    check("backrooms: into the poolrooms", seen.get("pools", ("",))[0] == "pools" and seen.get("rings", 0) > 1, seen)
    check("backrooms: under the water", seen.get("under"), seen)
    check("backrooms: into the playrooms, and down the slide", seen.get("play") == "playrooms"
          and seen.get("down") == "funrooms" and seen.get("over") and seen.get("saved"), seen)
    check("backrooms: no script errors there", seen.get("errors") == [], seen)
    for name in ("pools", "under", "playrooms"):
        check(f"backrooms: maker_backrooms_{name}.png is drawn", busy(shot(f"maker_backrooms_{name}.png")) > 8)


def test_editor_backrooms():
    """The backrooms' editor: a level from above, dragged along, another level, another shift, another order, and Play
    here."""
    seen = {}

    def start(view, g):
        g["app"].open("underhum", "underhum")

    def made(d):
        for _ in range(2):
            d.made()
            while d.worker.thread is not None and d.worker.thread.is_alive():
                d.worker.thread.join()
        d.made()

    def show(view, g):
        ed = g["app"].editor
        ed.tab = ed.map_side.TAB
        made(ed.map_side)

    def drag(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["marks"] = {q[0] for q in d.marks}
        seen["first"], had = d.art[1].copy(), d.where
        _drag(ed, (0, 0), (-60, 0))
        made(d)
        seen["along"] = had, d.where, len(d.world[1].recipes)
        d.scale = None
        d.centre = [0.0, 0.0]
        made(d)
        d.later = 1
        made(d)
        seen["shift"] = d.art[1].shape == seen["first"].shape and (d.art[1] != seen["first"]).mean()
        d.shown = 5
        made(d)
        seen["level"] = d.world[1].level.name
        d.scale = None

    def order(view, g):
        ed = g["app"].editor
        d = ed.map_side
        d.spec["levels"] = ["hotel", "yellow"]
        d.shown = d.later = 0
        made(d)
        seen["order"] = d.world[1].level.name, d.names()[:2], proj.validate(ed.project.data)
        ed.play(1, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = game.index, game.slot, game.run.level.name

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        seen["back"] = ed.game is None and ed.region.enabled
        ed.tab = "Game"

    harness.run(program("edit_backrooms.py", EDIT % {"games": os.path.join(WORK, "games_backrooms")}), frames=80,
                size=(1100, 680), save={20: shot("maker_backrooms_edit.png"), 34: shot("maker_backrooms_edit2.png"),
                                        78: shot("maker_backrooms_edit3.png")},
                script={5: [start], 10: [show], 24: [drag], 40: [order], 46: [playing], 58: [stop], 68: [back]})
    first = seen.pop("first", None)
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor backrooms: what's in it is marked", first is not None and {"exit", "note"} <= seen["marks"], seen)
    check("editor backrooms: there's more, however far it's dragged", seen["along"][0] != seen["along"][1], seen)
    check("editor backrooms: another shift is another place", seen.get("shift", 0) > 0.05, seen)
    check("editor backrooms: any of its levels", seen.get("level") == "hotel", seen)
    check("editor backrooms: in any order", seen.get("order") == ("hotel", ["hotel", "yellow"], []), seen)
    check("editor backrooms: Play here", seen.get("here") == (0, None, "hotel") and seen.get("back"), seen)
    for name in ("maker_backrooms_edit.png", "maker_backrooms_edit2.png", "maker_backrooms_edit3.png"):
        check(f"editor backrooms: {name} is drawn", busy(shot(name)) > 10)


def test_editor_strategy():
    """The strategy editor: ground drawn on both sides, a road, ore, troops put, moved and tagged, events, a unit
    changed, the computer trying it, and Play here."""
    import copy
    from andopy_gui import imgui
    from andopy_gui.maker import strategy
    seen, opened = {}, []

    def start(view, g):
        g["app"].open("wintergate", "wintergate")

    def show(view, g):
        ed = g["app"].editor
        d = ed.map_side
        ed.tab = d.TAB
        ed.project.data["strategy"]["battles"].append(dict(d.DEFAULTS, name="Mine", size=56))
        d.sel = 6
        d.chosen()
        d.st = d.settings()

    def bare(view, g):
        d = g["app"].editor.map_side
        strategy.blank(d.spec)
        d.chosen()

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        spec = d.spec
        d.mirror, d.brush, d.size = 2, "high", 10.0
        _drag(ed, (13, 13))
        seen["high"] = [spec["map"]["rows"][y][2 * x] for x, y in ((13, 13), (42, 42), (27, 27))]
        d.brush = "start"
        _drag(ed, (13, 13))
        seen["starts"], seen["wrong"] = len(spec["map"]["starts"]), bool(d.checked())
        d.brush, d.size = "road", 2.5
        _drag(ed, (13, 13), (20, 20), (28, 28))
        seen["right"] = d.checked()
        d.brush, d.size = "pool", 2.0
        _drag(ed, (30, 12), (38, 12))
        seen["pool"] = [spec["map"]["rows"][12][2 * x + 1] for x in (30, 34, 38)]
        d.brush, d.mirror = "ore", 1
        n = len(spec["map"]["nodes"])
        _drag(ed, (28, 44))
        d.brush = "lift"
        seen["ore"] = len(spec["map"]["nodes"]) - n
        _drag(ed, (28, 44))
        seen["lifted"] = len(spec["map"]["nodes"]) - n

    def put(view, g):
        ed = g["app"].editor
        d = ed.map_side
        spec = d.spec
        d.brush, d.side, d.kind = "unit", 1, "brute"
        _drag(ed, (30, 30))
        d.brush = "look"
        _drag(ed, (30, 30))
        seen["picked"] = d.pick
        _drag(ed, (30, 30), (32, 26))
        u = spec["units"][0]
        u["tag"] = "target"
        seen["unit"] = u["kind"], u["side"], [round(v) for v in u["at"]]
        spec["goal"] = "hunt"
        spec["events"].append({"when": {"time": 30}, "do": [["spawn", 1, "nipper", 3, 5, 5, ["attack", 9, 9], ""]],
                               "again": None})
        spec["events"].append({"when": {"inside": [5, 5, 4]}, "do": [["say", "A", "B"], ["light", 0, 5, 5, 4, 9]],
                               "again": 30})
        d.event = 0
        d.placing = (spec["events"][0]["do"][0], 4)
        _drag(ed, (40, 20))
        seen["placed"] = spec["events"][0]["do"][0][4:6], d.placing
        d.st["kinds"]["brute"] = {"hp": 40}
        seen["valid"] = proj.validate(ed.project.data), d.checked()

    def second(view, g):
        g["app"].editor.map_side.event = 1

    def panel(view, g):
        if not opened:
            opened.append(panels(g["app"].editor.map_side))
        next(opened[0], None)

    def panels(d):                                              # every setting there is, opened up
        spec = d.spec
        kept = copy.deepcopy(spec["events"]), d.event, imgui.collapsing_header
        imgui.collapsing_header = lambda *a, **k: True
        does = [v[1] for v in strategy.DOES.values()]
        spec["events"][:] = [{"when": {k: copy.deepcopy(v[1])}, "do": copy.deepcopy(does), "again": None}
                             for k, v in strategy.WHENS.items()]
        spec["sides"][1]["allow"] = ["nipper"]
        for d.event in range(len(spec["events"])):
            yield
        seen["panels"] = proj.validate(d.ed.project.data)
        for spec["goal"] in strategy.GOALS:
            yield
        spec["events"][:], d.event, imgui.collapsing_header = kept
        spec["goal"], spec["sides"][1]["allow"] = "hunt", None

    def ask(view, g):
        d = g["app"].editor.map_side
        d.asked = json.dumps([d.said, d.sel, d.st["kinds"]], sort_keys=True)

    def tried(view, g):
        d = g["app"].editor.map_side
        d.tester.thread.join()
        seen["tried"] = d.tester.done.get(d.asked, ({}, ""))[0]

    def game_tab(view, g):
        ed = g["app"].editor
        ed.tab = "Game"
        ed.map_side.changing = "trooper"

    def play(view, g):
        g["app"].editor.play(6, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = game.index, game.slot, [t.spec["hp"] for t in game.world.of(1, "brute")]

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        seen["back"] = ed.game is None and ed.region.enabled
        ed.tab = ed.map_side.TAB
        ed.map_side.sel = 4
        ed.map_side.chosen()

    script = {5: [start], 10: [show], 20: [bare], 23: [draw], 30: [put], 47: [second], 48: [ask], 51: [tried],
              56: [game_tab], 66: [play], 70: [playing], 90: [stop], 100: [back]}
    script.update({k: [panel] for k in range(31, 46)})
    r = harness.run(program("edit_strategy.py", EDIT % {"games": os.path.join(WORK, "games_strategy")}), frames=130,
                    size=(1000, 620), save={18: shot("maker_strategy_edit.png"), 50: shot("maker_strategy_edit2.png"),
                                            62: shot("maker_strategy_edit3.png"),
                                            128: shot("maker_strategy_edit4.png")}, script=script)
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor strategy: every setting's drawn, and changes nothing by itself", r.error is None
          and seen.get("panels") == [], seen)
    check("editor strategy: high ground, on both sides", seen.get("high") == ["2", "2", "1"], seen)
    check("editor strategy: starts that can't be reached are told of", seen.get("starts") == 2 and seen["wrong"], seen)
    check("editor strategy: a road puts it right", seen.get("right") == [], seen)
    check("editor strategy: a pool all along a drag", seen.get("pool") == ["~"] * 3, seen)
    check("editor strategy: ore, and none", seen.get("ore") == 1 and seen["lifted"] == 0, seen)
    check("editor strategy: a unit's put, picked and moved", seen.get("picked") == 0
          and seen["unit"] == ("brute", 1, [32, 26]), seen)
    check("editor strategy: an event's place chosen on the map", seen.get("placed") == ([40, 20], None), seen)
    check("editor strategy: still valid", seen.get("valid") == ([], []), seen)
    check("editor strategy: the computer wins it", seen.get("tried", {}).get("won"), seen)
    check("editor strategy: Play here fights it, with the units changed", seen.get("here") == (6, None, [40]), seen)
    check("editor strategy: and back", seen.get("back"), seen)
    for k in ("", "2", "3", "4"):
        check(f"editor strategy: maker_strategy_edit{k}.png is drawn", busy(shot(f"maker_strategy_edit{k}.png")) > 10)


# --------------------------------------------------------------------------- gamepads (andopy_gui.gamepad)

def _tactics(**battle):
    d = proj.default_data("tactics", "Tactics")
    d["tactics"] = {"battles": [dict({"name": "One", "seed": 3}, **battle)]}
    return d, proj.tactics_settings(d)


def test_tactics_rules():
    from andopy_gui.maker import tactics
    p = presets.make("kettleford")
    check("tactics: the preset is a valid project", proj.validate(p.data) == [], proj.validate(p.data))
    st = proj.tactics_settings(p.data)
    check("tactics: each of its battles can be fought", not any(tactics.check(m) for m in st["battles"]))
    got = [tactics.trial(st, k) for k in range(len(st["battles"]))]
    check("tactics: the computer wins them all", all(g["won"] for g in got), got)
    for kind in ("rout", "hold", "rescue", "seize", "wreck", "hunt"):
        d, st = _tactics(kind=kind, theme="wood", size=[12, 18], level=2)
        spec = st["battles"][0]
        was = tactics.field(spec)
        foes = sorted((u.kind, u.at) for u in tactics.battle(st, 0, tactics.party(st, 0)).foes())
        tactics.bake(spec)
        now = tactics.field(json.loads(json.dumps(spec)))
        check(f"tactics: {kind} laid out by hand is the ground the seed gave", was.ground == now.ground
              and was.height == now.height and set(was.things) == set(now.things) and was.starts == now.starts
              and sorted(was.marks) == now.marks)
        again = sorted((u.kind, u.at) for u in tactics.battle(st, 0, tactics.party(st, 0)).foes())
        check(f"tactics: {kind} has the same foes, in the same places", foes == again, (foes, again))
        check(f"tactics: {kind} by hand is valid", proj.validate(d) == [] and tactics.check(spec) == [],
              (proj.validate(d), tactics.check(spec)))
        tactics.resize(spec, 16, 14)
        check(f"tactics: {kind} takes another size", len(spec["ground"]) == 14 and proj.validate(d) == []
              and tactics.check(spec) == [], tactics.check(spec))
    # open ground, and what each kind needs put on it
    d, st = _tactics(size=[10, 12])
    spec = st["battles"][0]
    tactics.blank(spec)
    for kind in ("hold", "seize", "rescue", "wreck", "hunt", "rout"):
        spec["kind"] = kind
        tactics.suit(spec)
        check(f"tactics: open ground is made to suit {kind}", tactics.check(spec) == [], tactics.check(spec))
    spec["kind"], spec["things"] = "seize", ["." * 10] * 12
    tactics.suit(spec)
    gx, gy = spec["goal"]
    for x in range(10):
        for y in range(gy - 1, gy + 2):
            if [x, y] != spec["goal"]:
                tactics.put(spec, "things", (x, y), "#")
    check("tactics: a goal walled in is named", any("goal" in e for e in tactics.check(spec)), tactics.check(spec))
    spec["kind"], spec["foes"] = "hunt", [tactics.foe("goblin", (0, 11)), tactics.foe("wolf", (0, 11))]
    bad = tactics.check(spec)
    check("tactics: no captain, and one on top of another, are named", any("captain" in e for e in bad)
          and any("stands on" in e for e in bad), bad)
    # the band
    st = proj.tactics_settings(presets.make("kettleford").data)
    band = tactics.Band.start(st)
    check("tactics: heroes join when they should", len(band.heroes) == 4 and band.join(st, 3) == ["Garrod"]
          and band.join(st, 3) == [] and band.join(st, 5) == ["Lark"], band.met)
    for fallen, hurt, left in (("back", 0, 4), ("rest", 1, 4), ("gone", 0, 3)):
        st["fallen"] = fallen
        band = tactics.Band.start(st)
        b = tactics.battle(st, 0, band)
        one = b.heroes()[0]
        one.hp, one.down = 0, True
        b.over, b.won = True, True
        band.finish(b, st, 1)
        check(f"tactics: those who fall ({fallen})", (sum(h["hurt"] > 0 for h in band.heroes), len(band.heroes))
              == (hurt, left), band.heroes)
        check("tactics: a star less for the fallen", tactics.stars(b, st["battles"][0]) == 2)
    st["grow"] = False
    band = tactics.Band.start(st)
    b = tactics.battle(st, 0, band)
    b.over, b.won = True, True
    band.finish(b, st, 1)
    check("tactics: without growing, nobody gets experience", all(h["xp"] == 0 and h["level"] in (1, 3)
                                                                  for h in band.heroes), band.heroes)
    check("tactics: lines said", tactics.spoken(["Maud: Quiet: now.", "", "Night falls."])
          == [("Maud", "Quiet: now."), ("", "Night falls.")])
    d, st = _tactics(kind="picnic", theme="moon", size=[5, 99], weather="frogs", level=0)
    st["heroes"][0].update(cls="baker")
    st["heroes"][1]["name"] = st["heroes"][2]["name"]
    bad = proj.validate(d)
    check("tactics: mistakes are named", all(any(w in e for e in bad) for w in (
        "kind", "theme", "size", "weather", "level", "cls", "name of their own")), bad)
    d, st = _tactics(ground=["..", "."], heights=["00"], things=["zz"], starts=[[0, 0]], foes=[], size=[2, 2])
    check("tactics: a map that's the wrong shape is named", any("heights" in e for e in proj.validate(d)),
          proj.validate(d))


def test_tactics_play():
    """Kettleford: what's said first, a walk and a blow by touch, help from the script, the battle won, the band."""
    seen = {}

    def go(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(6)]
        game.go(0)

    def ready(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["said"] = [who for who, _ in game.scene]

    def tap(view, g):
        harness.touch(view, "down", 480, 300, 1)
        harness.touch(view, "up", 480, 300, 1)

    def talked(view, g):
        game = g["game"]
        seen["left"], seen["playing"] = len(game.scene), game.fight.playing
        fight = game.fight
        fight.opt["quick"] = True
        one = game.battle.heroes()[0]
        fight.me = one
        reach = game.battle.reach(one)
        seen["to"] = max((c for c in reach if c != one.at), key=lambda c: c[1])
        seen["one"] = one.id

    def walk(view, g):
        game = g["game"]
        game.battle.move(game.fight.me, seen["to"])

    def walked(view, g):
        game = g["game"]
        seen["at"] = next(u.at for u in game.battle.heroes() if u.id == seen["one"])
        for n in range(2):                                          # two turns pass
            game.battle.end_turn()
            while game.battle.side == 1 and game.battle.foe_step():
                pass
            for _ in range(900):
                game.controls(1 / 30)
                game.step(1 / 30)
                if game.scene:
                    game.go_on()

    def helped(view, g):
        game = g["game"]
        seen["wolf"] = any(u.kind == "wolf" for u in game.battle.units)
        seen["round"] = game.battle.round
        for u in game.battle.foes():
            game.battle._hurt(u, 999, game.battle.heroes()[0])
        game.battle._judge()

    def over(view, g):
        game = g["game"]
        for _ in range(1500):
            if game.ended:
                break
            game.controls(1 / 30)
            game.step(1 / 30)
        seen["ended"], seen["after"] = game.ended, [who for who, _ in game.scene]
        game.scene.clear()
        seen["stars"], seen["next"], seen["xp"] = dict(game.stars), game.unlocked(1), game.band.heroes[0]["xp"]
        seen["gold"] = game.band.gold

    def camp(view, g):
        game = g["game"]
        game.leave()
        game.to_camp()

    def pages(view, g):
        game = g["game"]
        seen["camp"] = game.at_camp
        game.tab = "Pedlar"

    def fire(view, g):
        g["game"].tab = "Fire"

    def second(view, g):
        game = g["game"]
        game.go(1)

    def trees(view, g):
        game = g["game"]
        _stage_ready(game)
        seen["cages"] = len(game.battle.field.marks)
        game.scene.clear()
        seen["errors"] = list(game.scripts.errors)

    harness.run(program("play_tactics.py", PLAYSTAGES % {"work": WORK, "name": "kettleford", "mod": "tactics_play",
                                                         "cls": "Skirmishes"}), frames=150, size=(960, 540),
                save={2: shot("maker_tactics_title.png"), 14: shot("maker_tactics_said.png"),
                      40: shot("maker_tactics_fight.png"), 74: shot("maker_tactics_end.png"),
                      84: shot("maker_tactics_band.png"), 94: shot("maker_tactics_pedlar.png"),
                      146: shot("maker_tactics_wood.png")},
                script={4: [go], 6: [ready], 16: [tap], 20: [tap], 26: [talked], 30: [walk], 42: [walked],
                        52: [helped], 60: [over], 76: [camp], 86: [pages], 96: [fire], 106: [second], 110: [trees]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("tactics: it opens on its title, the first battle open", seen.get("title") == "title"
          and seen["locked"] == [True] + [False] * 5, seen)
    check("tactics: people talk first, a tap at a time", seen.get("said") == ["Wick", "Marrin"]
          and seen["left"] == 0 and seen["playing"], seen)
    check("tactics: she walks there", seen.get("at") == seen.get("to"), seen)
    check("tactics: the script brings a wolf in on round 3", seen.get("wolf") and seen["round"] == 3, seen)
    check("tactics: the battle won opens the next, with stars, gold and experience", seen.get("ended")
          and seen["stars"].get("The Ford", 0) >= 2 and seen["next"] and seen["xp"] > 0 and seen["gold"] > 60, seen)
    check("tactics: and somebody has the last word", seen.get("after") == ["Nessa"], seen)
    check("tactics: the band's pages", seen.get("camp"), seen)
    check("tactics: the next battle has its cages", seen.get("cages", 0) >= 1, seen)
    check("tactics: the scripts ran without errors", seen.get("errors") == [], seen)
    for name in ("title", "said", "fight", "end", "band", "pedlar", "wood"):
        check(f"tactics: {name} is drawn", busy(shot(f"maker_tactics_{name}.png")) > 10)


def test_saves_tactics():
    def look(game):
        b = game.battle
        return {"stars": dict(game.stars), "round": b.round, "at": [u.at for u in b.units], "index": game.index,
                "hp": [u.hp for u in b.units], "gold": game.band.gold, "flags": game.flags.get("fallen"),
                "band": [(h["name"], h["level"], h["skills"]) for h in game.band.heroes]}

    def change(game):
        game.stars = {"The Ford": 3}
        game.go(1)
        _stage_ready(game)
        b = game.battle
        one = b.heroes()[0]
        b.move(one, max(b.reach(one), key=lambda c: (c[1], c)))
        b.heroes()[1].hp -= 3
        b.end_turn()
        while b.side == 1 and b.foe_step():
            pass
        game.band.gold, game.flags["fallen"] = 77, 2
        game.band.heroes[0]["level"] = 3
        return look(game)

    _saved("kettleford", change, look, first=6, frames=8)


def test_editor_tactics():
    from andopy_gui.maker import tactics
    seen = {}

    def start(view, g):
        g["app"].open("kettleford", "kettleford")

    def mid(d, c):
        return d.spot(c)

    def draw(view, g):
        ed = g["app"].editor
        d = ed.map_side
        ed.tab = d.TAB
        d.trying = False
        seen["left"] = mid(d, (9, 4))[0] < mid(d, (2, 4))[0] and mid(d, (4, 9))[1] < mid(d, (4, 2))[1]
        d.brush = "wall"
        _drag(ed, mid(d, (2, 5)), mid(d, (4, 5)))
        seen["walls"] = [tactics.got(d.spec, "things", (x, 5)) for x in (2, 3, 4)]
        d.brush = "up"
        _drag(ed, mid(d, (9, 5)))
        _drag(ed, mid(d, (9, 5)))
        seen["high"] = d.field().h((9, 5))
        d.brush = "sand"
        _drag(ed, mid(d, (5, 0)))
        seen["sand"] = d.field().ground[0][5]
        d.brush, d.foe = "foe", "ogre"
        _drag(ed, mid(d, (5, 11)))
        seen["ogre"] = d.pick is not None and d.spec["foes"][d.pick]["kind"]
        d.brush = "look"
        _drag(ed, mid(d, (5, 11)), mid(d, (4, 11)))             # (picked as it was put down)
        seen["moved"] = d.spec["foes"][d.pick]["at"]
        d.brush = "start"
        _drag(ed, mid(d, (7, 1)))
        seen["starts"] = [7, 1] in d.spec["starts"], len(d.spec["starts"])
        d.brush = "clear"
        _drag(ed, mid(d, (3, 5)))
        seen["cleared"] = tactics.got(d.spec, "things", (3, 5))
        d.brush, d.trying = "look", True
        d.pick = len(d.spec["foes"]) - 1

    def tried(view, g):
        d = g["app"].editor.map_side
        d.since = -9.0
        for _ in range(400):
            seen["bot"] = d.tried()
            if seen["bot"] is not None or d.tester.error:
                break
            time.sleep(0.05)
        seen["error"] = d.tester.error

    def play(view, g):
        g["app"].editor.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = (game.index, game.slot, any(u.kind == "ogre" and u.at == (4, 11) for u in game.battle.units))

    def stop(view, g):
        ed = g["app"].editor
        ed.game.menu_open = False
        ed.game.scene.clear()
        ed.game.fight.me = ed.game.fight.skill = None
        ed.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        d = ed.map_side
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)
        d.sel = 1                                                   # one a seed made: painting lays it out by hand
        d.chosen()
        seen["seeded"] = not tactics.by_hand(d.spec) and len(d.foes()) >= 3
        was = [(q["kind"], q["at"]) for q in d.foes()]
        free = next(c for c in d.field()._cells() if c not in d.field().things and c not in d.field().starts
                    and d.foe_at(c) is None)
        d.scale = None
        d.fit(ed.frame_, -0.5, -0.5, d.field().w + 0.5, d.field().d + 0.5, 0.94)
        d.brush = "brush"
        _drag(ed, mid(d, free))
        seen["by hand"] = tactics.by_hand(d.spec) and was == [(q["kind"], q["at"]) for q in d.spec["foes"]]
        seen["still"] = proj.validate(ed.project.data) + d.wrong

    harness.run(program("edit_tactics.py", EDIT % {"games": os.path.join(WORK, "games_tactics")}), frames=130,
                size=(1000, 620), save={48: shot("maker_tactics_edit.png"), 128: shot("maker_tactics_edit2.png")},
                script={5: [start], 15: [draw], 40: [tried], 60: [play], 64: [playing], 80: [stop], 100: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen)
    check("editor tactics: the map is the way round it's played", seen.get("left"), seen)
    check("editor tactics: walls are drawn, one cleared", seen.get("walls") == ["#"] * 3
          and seen["cleared"] == ".", seen)
    check("editor tactics: higher ground, and sand", seen.get("high") == 2 and seen["sand"] == "sand", seen)
    check("editor tactics: a foe is put down, then moved", seen.get("ogre") == "ogre"
          and seen["moved"] == [4, 11], seen)
    check("editor tactics: a place to start is taken away", seen.get("starts") == (False, 5), seen)
    check("editor tactics: the computer tries it", seen.get("bot") and seen["bot"]["rounds"] > 0, seen)
    check("editor tactics: Play here fights the battle", seen.get("here") == (0, None, True), seen)
    check("editor tactics: and back, still valid", seen.get("back") and seen.get("valid") == [], seen)
    check("editor tactics: painting on a seed's field keeps the rest of it", seen.get("seeded") and seen["by hand"]
          and seen["still"] == [], seen)
    for name in ("maker_tactics_edit.png", "maker_tactics_edit2.png"):
        check(f"editor tactics: {name} is drawn", busy(shot(name)) > 10)


def test_gamepad_walk():
    """First person, the builder's pieces and the commander's pointer."""
    seen = {}

    def ready(game, p):
        yield from p.until(lambda: game.state == "play" and game.talking is None)
        yield

    def crypt(view, g, p):
        game = g["game"]
        yield from ready(game, p)
        x0, y0, x1, y1 = game.mode.low_btn.rect()
        for how in ("down", "up", "down", "up"):         # (a tap of the screen's own button, and another)
            harness.touch(view, how, (x0 + x1) / 2, (y0 + y1) / 2, 7)
            for _ in range(20):
                yield
            seen.setdefault("button", []).append(game.mode.pace)
        x0, y0, x1, y1 = game.mode.jump_btn.rect()
        harness.touch(view, "down", (x0 + x1) / 2, (y0 + y1) / 2, 7)
        for _ in range(8):
            yield
            seen["hop"] = max(seen.get("hop", 0.0), game.player.lift)
        harness.touch(view, "up", (x0 + x1) / 2, (y0 + y1) / 2, 7)
        for _ in range(40):
            yield
        yield from p.wake()
        at, yaw = game.player.pos.copy(), game.player.yaw
        yield from p.hold(12, ly=-1.0)
        seen["walk"] = float(np.linalg.norm(game.player.pos - at))
        yield from p.hold(8, rx=1.0)
        seen["look"] = yaw - game.player.yaw
        yield from p.tap("rt")
        seen["attack"] = game.mode.cool > 0
        seen["prompt"] = game.keys.prompt("@use", "F")
        yield from p.tap("a")
        for _ in range(8):
            seen["up"] = max(seen.get("up", 0.0), game.player.lift)
            yield
        for name in ("down", "stood"):                   # a press of the left stick crouches, another gets up
            yield from p.tap("ls")
            for _ in range(40):
                yield
            seen[name] = (round(float(game.cam.position[1] - game.player.pos[1]), 1), game.player.quiet, game.mode.pace,
                          round(float(game.player.head[1]), 1))
        yield from p.tap("y")
        seen["bag"] = game.bag_open
        yield from p.tap("b")
        seen["bag_shut"] = not game.bag_open and game.running
        game.dialogue(types.SimpleNamespace(name="Tester"), "An offer.",
                      [("First", lambda: seen.update(picked=1)), ("Second", lambda: seen.update(picked=2))])
        yield
        yield
        yield
        yield from p.tap("down")
        yield from p.tap("a")
        seen["talked"] = game.talking is None
        seen["game"] = game
        yield from p.tap("start")

    def works(view, g, p):
        game = g["game"]
        yield from ready(game, p)
        yield from p.wake()
        on = game.works.building
        yield from p.tap("down")
        seen["build"] = game.works.building != on
        if not game.works.building:
            game.works.building = True
        first = game.works.choice
        yield from p.tap("rb")
        seen["piece"] = game.works.pieces().index(game.works.choice) - game.works.pieces().index(first)
        turn = game.works.turn
        yield from p.tap("left")
        seen["turn"] = (game.works.turn - turn) % 4

    def skirmish(view, g, p):
        game = g["game"]
        yield from ready(game, p)
        yield from p.hold(4, lx=0.6)
        seen["pointer"] = p.state.pointer is not None
        yield from p.tap("y")
        seen["units"] = len(game.mode.selected)
        p.state.pointer = (300.0, 200.0)
        yield from p.tap("x")
        seen["orders"] = sum(1 for u in game.mode.selected if u.order is not None or u.target is not None)
        dist = game.mode.dist
        yield from p.hold(8, lt=1.0)
        seen["zoom"] = game.mode.dist > dist

    for name, play_ in (("crypt", crypt), ("works", works), ("skirmish", skirmish)):
        harness.pad_run(program(f"pad_{name}.py", PLAY % {"work": WORK, "name": name}), play_, size=(640, 400))
    check("gamepad: the first person walks, looks, attacks", seen["walk"] > 0.3 and seen["look"] > 15
          and seen["attack"] and seen["prompt"] == "X", seen)
    check("touch: JUMP jumps", 0.1 < seen["hop"] < 1.5, seen["hop"])
    check("touch: CROUCH goes down, and gets up again", seen["button"][1::2] == [0.5, 1.0], seen["button"])
    check("gamepad: A jumps", 0.1 < seen["up"] < 1.5, seen)
    check("gamepad: the left stick crouches, and gets up again", seen["down"] == (0.9, 0.5, 0.5, -0.7) and
          seen["stood"] == (1.6, 1.0, 1.0, 0.0), seen)
    check("gamepad: Y is the bag and B shuts it", seen["bag"] and seen["bag_shut"], seen)
    check("gamepad: a talk's answers by the d-pad and A", seen.get("picked") == 2 and seen["talked"], seen)
    check("gamepad: Start goes back to the editor", not seen["game"].running, seen)
    check("gamepad: builder mode's pieces and turns", seen["build"] and seen["piece"] == 1 and seen["turn"] == 1, seen)
    check("gamepad: the commander's pointer selects, orders and zooms", seen["pointer"] and seen["units"] > 0
          and seen["orders"] > 0 and seen["zoom"], seen)


def test_gamepad_stages():
    """The staged modes: their buttons, and their menus."""
    seen = {}

    def begin(g, p):
        """The title's Play and the first stage, with nothing but the gamepad."""
        game = g["game"]
        yield from p.wake()
        if game.state == "title":
            yield from p.tap("a")
        if game.state == "stages":
            yield from p.tap("a")
        yield from p.until(lambda: game.state == "play")
        yield
        yield
        return game

    def tower(view, g, p):
        game = yield from begin(g, p)
        yield from p.hold(3, lx=0.6)
        x, z = next(q for q in game.battle.pads if 100 < _at(game, *q)[1] < 330 and 40 < _at(game, *q)[0] < 560)
        p.state.pointer = tuple(float(v) for v in _at(game, x, z))
        yield from p.tap("a")
        seen["pad"] = game.spot is not None
        yield from p.tap("b")
        seen["let_go"] = game.spot is None
        speed = game.speed
        yield from p.tap("rb")
        seen["speed"] = game.speed != speed
        yield from p.tap("start")
        seen["menu"] = game.menu_open
        yield from p.tap("b")
        seen["menu_shut"] = not game.menu_open and game.running

    def race(view, g, p):
        game = yield from begin(g, p)
        if game.intro is not None:
            yield from p.tap("a")
        yield from p.until(lambda: game.intro is None, 30)
        p.axes(rt=0.5, lx=1.0)
        for _ in range(12):
            yield
        seen["pedals"] = game.pedals
        p.axes()
        yield from p.tap("start")
        seen["race_menu"] = game.menu_open

    def leap(view, g, p):
        game = yield from begin(g, p)
        p.axes(lx=1.0)
        harness.pad(view, "down", "a")
        yield
        yield
        seen["leap"] = game.want
        harness.pad(view, "up", "a")
        p.axes()
        yield

    def board(view, g, p):
        game = yield from begin(g, p)
        t = game.table
        m = t.g.moves()[0]
        for c in (m.src, m.dst):
            p.state.pointer = tuple(float(v) for v in t.middle(c))
            yield from p.tap("a")
            yield
        yield from p.until(lambda: t.g.moves_made == 2 and t.mine() and not t.going)
        seen["board"] = t.g.moves_made
        yield from p.tap("x")
        seen["board undone"] = t.g.moves_made

    def walk(view, g, p):
        game = yield from begin(g, p)
        yield from p.tap("a")                       # by the command chair: USE
        yield from p.until(lambda: not game.aboard)
        was = game.battle.heading
        p.axes(lx=1.0, ly=0.0)
        for _ in range(20):
            yield
        p.axes()
        seen["titan"] = (game.battle.heading - was + 180) % 360 - 180

    def march(view, g, p):
        game = yield from begin(g, p)
        yield from p.tap("a")
        yield
        yield
        game.scene.clear()
        yield
        seen["turn"] = game.battle.round
        yield from p.tap("y")                                              # the next of them
        yield
        yield
        seen["who"] = game.fight.me is not None
        yield from p.tap("start")
        yield
        yield
        seen["tactics menu"] = game.menu_open
        yield from p.tap("b")
        yield
        yield
        seen["tactics back"] = not game.menu_open

    def sail(view, g, p):
        game = yield from begin(g, p)
        game.count = 0.0
        p.axes(lx=0.8, rt=1.0)
        for _ in range(20):
            yield
        seen["boat"] = game.world.controls
        p.axes()
        yield

    stages = {"work": WORK, "name": "lanternhook", "mod": "table_play", "cls": "Tables"}
    harness.pad_run(program("pad_table.py", PLAYSTAGES % stages), board, size=(640, 400))
    stages.update(name="larkspur", mod="racing_play", cls="Racing")
    harness.pad_run(program("pad_race.py", PLAYSTAGES % stages), race, size=(640, 400))
    stages.update(name="thistledown", mod="platformer_play", cls="Platformer")
    harness.pad_run(program("pad_leap.py", PLAYSTAGES % stages), leap, size=(640, 400))
    stages.update(name="starling", mod="tower_play", cls="Defence")
    harness.pad_run(program("pad_tower.py", PLAYSTAGES % stages), tower, size=(640, 400))
    stages.update(name="stonewake", mod="titan_war", cls="TitanWar")
    harness.pad_run(program("pad_titan.py", PLAYSTAGES % stages), walk, size=(640, 400))
    stages.update(name="kettleford", mod="tactics_play", cls="Skirmishes")
    harness.pad_run(program("pad_tactics.py", PLAYSTAGES % stages), march, size=(640, 400))
    stages.update(name="tamarisk", mod="voyage_play", cls="Voyages")
    harness.pad_run(program("pad_voyage.py", PLAYSTAGES % stages), sail, size=(640, 400))
    check("gamepad: into the command chair and turning right", seen.get("titan", 0) < -0.5, seen)
    check("gamepad: tactics: the next of the band, the menu and back", seen["who"] and seen["tactics menu"]
          and seen["tactics back"], seen)
    check("gamepad: throttle and helm", seen["boat"]["throttle"] > 0 and seen["boat"]["rudder"] < -0.5, seen)
    check("gamepad: tower defence: a pad picked, let go, the speed", seen["pad"] and seen["let_go"]
          and seen["speed"], seen)
    check("gamepad: Start is the menu, B back out", seen["menu"] and seen["menu_shut"] and seen["race_menu"], seen)
    check("gamepad: half the throttle and all the wheel", 0.4 < seen["pedals"][0] < 0.6 and seen["pedals"][2] == 1.0,
          seen)
    check("gamepad: a piece moved with the pointer, and taken back", seen["board"] == 2
          and seen["board undone"] == 0, seen)
    check("gamepad: run and jump", seen["leap"][:2] == (1, True), seen)


def test_gamepad_space():
    """A ship, and the titan's controls."""
    seen = {}

    def space(view, g, p):
        game = g["game"]
        yield from p.wake()
        yield from p.until(lambda: game.state == "play")
        yield
        throttle = game._throttle
        yield from p.hold(10, ly=-1.0)
        seen["throttle"] = game._throttle > throttle
        yield from p.tap("select")
        seen["map"] = game.map_open
        yield from p.tap("b")
        seen["map_shut"] = not game.map_open and game.running
        p.axes(rt=1.0)
        yield
        yield
        seen["guns"] = game.fire_btn.held
        p.axes()
        yield

    def titan(view, g, p):
        cmd = g["game"]
        yield from p.until(lambda: cmd.game is not None and cmd.game.state == "play")
        cmd.take_controls()
        yield from p.until(lambda: cmd.state == "pilot")
        yield
        x, z = cmd.pilot.x, cmd.pilot.z
        yield from p.hold(10, ly=-1.0)
        seen["titan"] = math.hypot(cmd.pilot.x - x, cmd.pilot.z - z)
        yield from p.tap("y")
        seen["view"] = cmd.pilot.view_k
        yield from p.tap("b")
        seen["stood"] = cmd.state

    harness.pad_run(program("pad_space.py", PLAYSPACE % {"work": WORK}), space, size=(640, 400))
    harness.pad_run("ironvale_watch.py", titan, size=(480, 300))
    check("gamepad: a ship's throttle, map and guns", seen["throttle"] and seen["map"] and seen["map_shut"]
          and seen["guns"], seen)
    check("gamepad: the titan walks, shows another view, and B stands up", seen["titan"] > 1 and seen["view"] == 1
          and seen["stood"] == "aboard", seen)


def test_awards():
    """Achievements: the rules, a project's own, every preset's, and that they come in play and are kept."""
    from andopy_gui import awards, rumble, saves
    from andopy_gui.maker import presets, saving
    rows = [{"id": "wolf", "title": "Wolf", "when": "kill", "what": "Grey_Wolf", "goal": 2},
            {"id": "any", "title": "Any", "when": "kill", "goal": 3}, {"id": "say", "title": "Say", "goal": 2},
            {"id": "all", "title": "All", "when": "level", "goal": 2}, {"id": "one", "title": "One", "when": "level",
                                                                      "what": "Two"},
            {"id": "lamp", "title": "Lamp", "when": "flag", "what": "lamp"},
            {"id": "rich", "title": "Rich", "when": "gold", "goal": 50}]
    c = awards.Rules("x", rows, keep=False)
    c.event("kill", ["Old Snarl", "grey wolf"])
    c.event("kill", "rat")
    check("awards: a kill of the right kind", c.count("wolf") == 1 and c.count("any") == 2 and not c.got)
    c.event("kill", "grey_wolf")
    c.event("level", "One")
    c.event("level", "One")
    check("awards: levels count once each", c.has("wolf") and c.has("any") and not c.has("all") and not c.has("one"))
    c.event("level", "two")
    c.watch(gold=49, flags={"lamp": False})
    check("awards: not yet", c.has("all") and c.has("one") and not c.has("rich") and not c.has("lamp"))
    c.watch(gold=50, flags={"lamp": 1})
    check("awards: gold and flags", c.has("rich") and c.has("lamp") and not c.has("say"))
    check("awards: what's wrong is named", not awards.problems(rows) and len(awards.problems([
        {"id": "a"}, {"id": "b", "title": "B", "when": "later"}, {"id": "b", "title": "B", "icon": "zzz"},
        {"id": "f", "title": "F", "when": "flag"}, {"id": "g", "title": "G", "goal": 0}])) == 6)
    for name in presets.NAMES:
        data = presets.make(name).data
        check(f"awards: {name} has some, and they're sound", len(data["awards"]) >= 2 and not proj.validate(data),
              proj.validate(data))
        whens = {a["when"] for a in data["awards"]}
        check(f"awards: {name}'s words", all(a["about"] and len(a["title"]) < 32 for a in data["awards"]) and whens)
    old = proj.default_data("racing")
    del old["awards"]
    proj.fill_defaults(old)
    check("awards: a project from before has none", old["awards"] == [])

    shutil.rmtree(os.environ["ANDOPY_SAVES"], ignore_errors=True)
    awards._queue.clear()
    seen, felt = {}, []

    def begin(view, g):
        rumble.set_sink(lambda *a: felt.append(a))
        seen["title"] = g["game"].state
        g["game"].start_level(0)

    def fight(view, g):
        game = g["game"]
        foe = next(e for e in game.entities if e.kind == "enemy" and e.alive)
        n = len(felt)
        game.player.hurt(5, foe)
        seen["felt"] = len(felt) > n
        foe.hurt(9999, game.player)
        seen["first"] = game.cups.has("first") and game.cups.count("kills") == 1
        game.player.gold = 250
        seen["script"] = game.award("nothing") is False

    def richer(view, g):
        game = g["game"]
        seen["gold"] = game.cups.has("gold")
        game.exit_to("next") if game.spec["goal"] != "objectives" else game.happened("level", game.spec["name"])
        seen["level"] = game.cups.has("in")
        game.win()
        game.win()
        seen["won"] = game.cups.has("won")
        seen["shown"] = len(awards._queue)
        rumble.set_sink(None)
        folder = game.project.folder
        game.cups.write()
        seen["kept"] = saving.awards_for(proj.load(folder)).got
        seen["editor"] = saving.awards_for(proj.load(folder), editor=True).got

    prog = program("awards_play.py", SAVED % {"work": WORK, "name": "crypt"})
    r = harness.run(prog, frames=80, size=(800, 500), script={3: [begin], 40: [fight], 44: [richer]},
                    save={2: shot("awards_title.png"), 60: shot("awards_toast.png")})
    game = r.globals["game"]
    check("awards: they come in play", seen.get("first") and seen.get("gold") and seen.get("level")
          and seen.get("won") and seen.get("shown") == 4 and seen.get("script"), seen)
    check("awards: a blow is felt", seen.get("felt"), seen)
    check("awards: kept with the project, not from the editor", seen.get("kept") == 4 and seen.get("editor") == 0, seen)
    check("awards: no script errors", not game.scripts.errors, game.scripts.errors)
    check("awards: drawn", busy(shot("awards_title.png")) > 5 and busy(shot("awards_toast.png")) > 5)

    stages = {}

    def stage(view, g):
        game = g["game"]
        stages["title"] = game.state
        game.go(0)

    def cleared(view, g):
        game = g["game"]
        for k in range(len(game.list())):
            game.index = k
            game.won(3)
        stages["got"] = sorted(a.id for a in game.cups if game.cups.has(a.id))

    prog = program("awards_stages.py", SAVED % {"work": WORK, "name": "starling"})
    harness.run(prog, frames=30, size=(800, 500), script={3: [stage], 20: [cleared]},
                save={2: shot("awards_stages.png")})
    check("awards: every map, every star and the end", stages.get("got") == ["map", "stars", "won"], stages)
    awards._queue.clear()

    def open_it(view, g):
        g["app"].open("larkspur_cups", "larkspur")

    def header(view, g):
        g["app"].editor.tab = "Game"

    def add(view, g):
        ed = g["app"].editor
        rows = ed.project.data["awards"]
        seen["editor_rows"] = len(rows)
        old, opened = imgui.collapsing_header, imgui.tree_node
        imgui.collapsing_header = lambda label, *a, **k: True if "###awards" in label else old(label, *a, **k)
        imgui.button, seen["button"] = (lambda label, *a, **k: label == "Add an achievement"
                                        or seen["button"](label, *a, **k)), imgui.button
        seen["undo"] = (old, opened)

    def added(view, g):
        imgui.collapsing_header = seen["undo"][0]
        imgui.button = seen["button"]
        rows = g["app"].editor.project.data["awards"]
        seen["added"] = len(rows) - seen["editor_rows"]
        seen["sound"] = awards.problems(rows)

    from andopy_gui import imgui
    harness.run(program("awards_editor.py", EDIT % {"games": os.path.join(WORK, "games_awards")}), frames=70,
                size=(1000, 640), script={2: [open_it], 30: [header], 40: [add], 42: [added]},
                save={41: shot("awards_editor.png")})
    check("awards: the editor adds one", seen.get("added", 0) >= 1 and seen.get("sound") == [],
          {k: seen.get(k) for k in ("added", "sound", "editor_rows")})
    check("awards: no save is touched", saves.Slot("x").read() is None)


def test_table():
    """The card and board games' rules without a window: what a table plays by, writing it out by hand, and checks."""
    from andopy_gui.maker import table
    from procibattle import cardduel, tablegames
    d = proj.default_data("table", "Tables")
    st = proj.table_settings(d)
    check("table: a new game has a table, and is valid", len(st["tables"]) == 1 and not proj.validate(d),
          proj.validate(d))
    spec = st["tables"][0]
    for game in tablegames.RULES:
        spec["board"] = {"game": game}
        before = table.board_rules(spec)
        part = table.own_board(spec)
        check(f"table: {game} is the same by hand", part["game"] == "own" and table.board_rules(spec) == before
              and not table.check(st, spec), table.check(st, spec))
    for name in tablegames.CHESS_PIECES:            # changing your own pieces leaves the ready-made ones be
        spec["board"] = {"game": "chess"}
        table.own_board(spec)["pieces"][name]["steps"][0]["range"] = 5
    check("table: the ready-made games aren't changed", tablegames.CHESS_PIECES["K"]["steps"][0]["range"] == 1)
    spec["kind"] = "track"
    wrong = []
    for seed in range(1, 40):
        for shape in table.SHAPES:
            spec.update(seed=seed, track={"shape": shape, "cols": 4 + seed % 11, "rows": 3 + seed % 7})
            why = table.check(st, spec)
            if why:
                wrong.append((seed, shape, why))
    check("table: every seed's track can be raced on", not wrong, wrong[:3])
    kept = table.track_rules(spec)
    check("table: a track by hand is the seed's", table.own_track(spec)["path"] == kept["path"]
          and table.track_rules(spec)["spaces"] == kept["spaces"])
    for change, word in (({"kind": "board", "board": {"game": "own", "setup": []}}, ""),
                         ({"kind": "board", "board": {"game": "ludicrous"}}, "ludicrous"),
                         ({"kind": "board", "board": {"game": "breakthrough", "pieces": {
                             "P": {"art": "pets/pet:gryphon", "steps": [{"dirs": "all"}]}}}}, "gryphon"),
                         ({"kind": "track", "track": {"path": [[0, 0], [1, 0]]}}, "six"),
                         ({"kind": "patience", "patience": {"layout": "nap"}}, "nap"),
                         ({"kind": "duel", "duel": {"foe_deck": {"nobody": 9}}}, "nobody"),
                         ({"kind": "duel", "duel": {"prize": ["nothing"]}}, "nothing")):
        why = table.check(st, dict(proj.DEFAULTS_TABLE_TABLE, **change))
        check(f"table: check says what's wrong with {change}", why and word in why, why)
    st["cards"] = [cardduel.card(id="a", name="A", art="creatures/beast:unheard_of"), cardduel.card(id="a", name="B")]
    probs = proj.validate_table(st)
    check("table: validate finds a card's bad art and a repeated id", any("unheard_of" in p for p in probs)
          and any("two cards" in p for p in probs), probs)


def _spot(game, x, y, x1=None, y1=None):
    """A touch on a table at a point, or from one to another, through the game's own touch handling."""
    from andopy_gui import touch
    f = touch.Finger(5, x, y, 0.0)
    game._down(f)
    if x1 is not None:
        for k in range(1, 5):
            f.x, f.y = x + (x1 - x) * k / 4, y + (y1 - y) * k / 4
            game._move(f)
    f.down = False
    game._up(f)


def _settle(game, seconds=0.0, until=None, most=3000):
    """Lets a table run: so many seconds, or until something's so. The computer is given time to think."""
    n = 0
    while n < most and (until is not None and not until() or until is None and n < seconds * 30):
        mind = getattr(game.table, "mind", None)
        if mind is not None:
            mind.join()
        game.step(1 / 30)
        n += 1
    return until is None or until()


def test_table_play():
    """Lanternhook Inn: draughts by touch, taken back, saved and gone on with; the track; patience; a duel won for its
    prize; the deck screen."""
    seen = {}

    def go(k):
        def run(view, g):
            g["game"].st["unlock"] = False
            g["game"].go(k)
        return run

    def title(view, g):
        game = g["game"]
        seen["title"] = game.state
        game.slot.clear()
        seen["locked"] = [game.unlocked(k) for k in range(3)]

    def draughts(view, g):
        game = g["game"]
        _stage_ready(game)
        t = game.table
        m = t.g.moves()[0]
        _spot(game, *t.middle(m.src))
        seen["chosen"] = t.chosen == m.src
        _spot(game, *t.middle(m.dst))
        seen["moved"] = t.g.moves_made == 1 and t.g.board[m.dst] != 0
        seen["answered"] = _settle(game, until=lambda: t.mine() and not t.going) and t.g.moves_made == 2
        m = t.g.moves()[-1]
        _spot(game, *t.middle(m.src), *t.middle(m.dst))
        seen["dragged"] = t.g.moves_made == 3
        _settle(game, until=lambda: t.mine() and not t.going)
        now = t.g.moves_made
        t.undo()
        seen["undone"] = (now, t.g.moves_made, t.undos)
        t.hint()
        seen["hint"] = t.told in t.g.moves()
        _spot(game, 5, view.winfo_height() - 5)            # nowhere: nothing moves
        seen["still"] = t.g.moves_made == now - 2
        seen["board"] = list(t.g.board)

    def resumed(view, g):
        game = g["game"]
        game.save()
        seen["slot"] = (game.slot.read() or {}).get("state", {}).get("kind")
        game.go(2)

    def patience(view, g):
        game = g["game"]
        _stage_ready(game)
        t = game.table
        way = t.g.way(3000)
        seen["fair"] = bool(way)
        t.layout()
        a = next(i for i, p in enumerate(t.g.piles) if len(p))
        x, y = t.xs[a] + t.cw / 2, t.pile_ys(a)[-1] + 8
        cx, cy = t.top[("cell", 0)]
        _spot(game, x, y, cx + t.cw / 2, cy + t.ch / 2)
        seen["celled"] = t.g.cells[0] is not None
        t.undo()
        seen["back"] = t.g.cells[0] is None
        for m in way or []:
            t.do(*m)
        seen["patience"] = (t.result, game.stars.get("Rainy Afternoon"))

    def track(view, g):
        game = g["game"]
        _stage_ready(game)
        t = game.table
        _settle(game, 1)
        t.layout()
        _spot(game, *t.tray)
        seen["threw"] = t.g.dice is not None
        turns = set()

        def on():
            turns.add(t.g.turn)
            t.go()
            return t.result is not None
        seen["raced"] = _settle(game, until=on, most=20000)
        seen["turns"], seen["tokens"] = sorted(turns), t.shown == [list(a) for a in t.g.at]

    def duel(view, g):
        game = g["game"]
        _stage_ready(game)
        t = game.table
        _settle(game, 1)
        t.g.me.energy = 9
        i = next(i for i, k in enumerate(t.g.me.hand) if t.lib[k]["kind"] == "creature"
                 and not any(e.get("to", "").startswith("chosen") for e in t.lib[k]["effects"]))
        n = len(t.g.me.hand)
        t.layout()
        _spot(game, t.hand_xs[i], t.hand_y, t.mid, t.ys[1])
        seen["played"] = (len(t.g.me.hand) == n - 1, len(t.g.sides[0].row) >= 1)
        t.press(t.hand_xs[0], t.hand_y)
        t.step(0.6)
        seen["read"] = t.reading == t.g.me.hand[0]

    def won(view, g):
        game = g["game"]
        t = game.table
        t.cancel()
        t.g.sides[0].row[0].health = 60                     # sure to see the rival's turn out
        a, b, c, d = t.end_box
        _spot(game, (a + c) / 2, (b + d) / 2)
        seen["ended"] = t.g.turn == 2
        seen["foe went"] = _settle(game, until=t.mine)
        unit = t.g.sides[0].row[0]
        unit.ready, unit.words, t.g.sides[1].row = True, [], []
        t.g.sides[1].health = 1
        t.layout()
        _settle(game, 1)
        _spot(game, *t.where[unit.uid], *t.faces[2])
        seen["won"] = (t.result, "player" in game.have, game.stars.get("Penny a Card"))

    def deck(view, g):
        game = g["game"]
        seen["prize told"] = game.prize_text
        game.state, game.decking = "stages", True
        n = sum(game.deck.values())
        seen["swap"] = (game.swap("player", 1), game.swap("player", 1), sum(game.deck.values()) - n,
                        game.swap("rat", -1), game.swap("rat", -1))

    def end(view, g):
        game = g["game"]
        seen["kept"] = game.slot.read()
        game.kept(json.loads(json.dumps(game.keep())))
        seen["deck kept"] = game.deck.get("player") == 1 and game.prized == ["Penny a Card"]
        seen["errors"] = list(game.scripts.errors)

    r = harness.run(program("play_table.py", PLAYSTAGES % {
        "work": WORK, "name": "lanternhook", "mod": "table_play", "cls": "Tables"}), frames=80, size=(960, 540),
        save={18: shot("maker_table_board.png"), 45: shot("maker_table_track.png"),
              56: shot("maker_table_duel.png"), 72: shot("maker_table_deck.png")},
        script={4: [title, go(0)], 8: [draughts], 20: [resumed], 24: [patience], 32: [go(1)], 36: [track],
                48: [go(4)], 52: [duel], 60: [won], 66: [deck], 76: [end]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("table play: it opens on its title, with one table open", seen.get("title") == "title"
          and seen["locked"] == [True, False, False], seen)
    check("table play: a piece is tapped, then where it goes, and the rival answers", seen.get("chosen")
          and seen.get("moved") and seen.get("answered"), seen)
    check("table play: a piece can be dragged", seen.get("dragged"), seen)
    check("table play: undo goes back to your last move, and hints are moves", seen.get("undone", (0, 0, 0))[1:]
          == (seen.get("undone", (9,))[0] - 2, 1) and seen.get("hint") and seen.get("still"), seen)
    check("table play: patience is dealt so it can be won", seen.get("fair") and seen["patience"][0][0], seen)
    check("table play: a card is dragged to a free space, and taken back", seen.get("celled")
          and seen.get("back"), seen)
    check("table play: the race runs to its end", seen.get("threw") and seen.get("raced")
          and seen.get("turns") == [1, 2, 3] and seen.get("tokens"), seen)
    check("table play: a card is dragged on to the table, and one is read", seen.get("played") == (True, True)
          and seen.get("read"), seen)
    check("table play: the turn passes and comes back", seen.get("ended") and seen.get("foe went"), seen)
    check("table play: an attack wins, and the prize is yours", seen.get("won", (0,))[0] and seen["won"][0][0]
          and seen["won"][1:] == (True, 3) and "Accordionist" in seen.get("prize told", ""), seen)
    check("table play: the deck changes within what you have", seen.get("swap", ())[:4] == (True, False, 1, True)
          and seen["swap"][4] is False and seen.get("deck kept"), seen)
    check("table play: the scripts ran without errors", seen.get("errors") == [], seen)
    for name in ("board", "track", "duel", "deck"):
        check(f"table play: {name} is drawn", busy(shot(f"maker_table_{name}.png")) > 10)


def test_table_saved():
    """A table left halfway is there again: each kind goes through its saved state and plays on."""
    seen = {}

    def run(view, g):
        game = g["game"]
        game.st["unlock"] = False
        for k in (0, 1, 2, 4):
            game.go(k)
            _stage_ready(game)
            t = game.table
            _settle(game, 1)
            if k == 0:
                t.play(t.g.moves()[0])
                _settle(game, until=lambda: t.mine() and not t.going)
            elif k == 1:
                t.go()
                _settle(game, 3)
            elif k == 2:
                m = t.g.moves()[0]
                t.do(*m)
            else:
                t.do(("end",))
                _settle(game, until=t.mine)
            was = json.loads(json.dumps(game.snapshot()))
            fits = game.fits(k, was)
            new = type(t)(game, t.spec, game.made, was)
            now = json.loads(json.dumps(dict(new.snapshot(), seed=was["seed"], key=was["key"])))
            seen[k] = (fits, now == was)
            spec = game.list()[k]
            kept = dict(spec)
            spec[spec["kind"]] = dict(spec[spec["kind"]], changed=1)
            seen[k] += (not game.fits(k, was),)
            spec.update(kept)

    harness.run(program("saved_table.py", PLAYSTAGES.replace("_play", "_saved", 1) % {
        "work": WORK, "name": "lanternhook", "mod": "table_play", "cls": "Tables"}), frames=10, size=(640, 400),
        script={4: [run]})
    for k, kind in ((0, "board"), (1, "track"), (2, "patience"), (4, "duel")):
        check(f"table saved: a {kind} is there again, unless its rules changed", seen.get(k) == (True, True, True),
              seen)


def test_editor_table():
    seen = {}

    def start(view, g):
        g["app"].open("lanternhook", "lanternhook")

    def choose(name):
        def run(view, g):
            ed = g["app"].editor
            d = ed.map_side
            ed.tab = d.TAB
            d.sel = [m["name"] for m in d.list].index(name)
            d.chosen()
        return run

    def paint(view, g):
        ed = g["app"].editor
        d = ed.map_side
        spec = d.spec
        seen["was"] = spec["board"]["game"]
        d.brush, d.letter, d.player = "piece", list(table_letters(spec))[0], 1
        _drag(ed, (2.5, 3.5), (3.5, 3.5), (4.5, 3.5))
        seen["row"] = spec["board"]["setup"][3][2:5]
        d.brush = "clear"
        _drag(ed, (3.5, 3.5))
        d.brush = "hole"
        _drag(ed, (7.5, 4.5))
        d.brush = "mark"
        _drag(ed, (0.5, 0.5))
        b = spec["board"]
        seen["by hand"] = (b["game"], b["setup"][3][2:5], b["holes"], b["marks"], b["goal"])

    def table_letters(spec):
        from andopy_gui.maker import table
        return table.board_rules(spec)["pieces"]

    def look(view, g):
        ed = g["app"].editor
        ed.map_side.brush = "look"
        _drag(ed, (2.5, 5.5))
        seen["looked"] = ed.map_side.looked

    def lay(view, g):
        ed = g["app"].editor
        d = ed.map_side
        path = d.spec["track"]["path"]
        _drag(ed, (path[4][0] + 0.5, path[4][1] + 0.5))
        seen["space"] = d.space
        d.laying = True
        d.spec["track"].update(path=[], spaces={})
        for c, r in ((0, 0), (1, 0), (2, 0), (5, 5), (2, 1), (2, 2), (1, 2), (0, 2), (0, 1), (0, 1)):
            _drag(ed, (c + 0.5, r + 0.5))
        seen["path"] = d.spec["track"]["path"]

    def cards(view, g):
        ed = g["app"].editor
        d = ed.map_side
        n = len(d.st["cards"])
        _drag(ed, (1.12 + 0.5, 0.7))
        seen["card"] = d.card
        d.new_card(d.card)
        k = d.card
        d.card_dict(k)["attack"] = 7
        d.spec["duel"]["foe_deck"][k] = 2
        d.remove_card("rat")
        foe, called = d.spec["duel"]["foe_deck"], [e for c in d.st["cards"] for e in c["effects"]
                                                   if e.get("card") == "rat"]
        seen["cards"] = (len(d.st["cards"]) - n, k in foe, "rat" in foe, "rat" in d.st["deck"], called)
        d.card = k

    def drawn(view, g):
        d = g["app"].editor.map_side
        seen["drawn"] = (d.undrawn, d.error)

    def fair(view, g):
        ed = g["app"].editor
        d = ed.map_side
        d.spec["seed"] = 1
        d.asked = 2

    def found(view, g):
        import time
        d = g["app"].editor.map_side
        end = time.time() + 60
        while (d.deals.thread is None or d.deals.thread.is_alive()) and time.time() < end:
            time.sleep(0.05)

    def after(view, g):
        d = g["app"].editor.map_side
        seen["fair"] = (d.asked, d.spec["seed"])

    def play(view, g):
        g["app"].editor.play(0, here=True)

    def playing(view, g):
        game = g["app"].editor.game
        _stage_ready(game)
        seen["here"] = (game.index, game.slot, game.table.spec["kind"])

    def stop(view, g):
        g["app"].editor.game.keys.tapped.add("escape")

    def back(view, g):
        ed = g["app"].editor
        seen["back"], seen["valid"] = ed.game is None and ed.region.enabled, proj.validate(ed.project.data)

    r = harness.run(program("edit_table.py", EDIT % {"games": os.path.join(WORK, "games_table")}), frames=150,
                    size=(1100, 620),
                    save={36: shot("maker_table_edit.png"), 56: shot("maker_table_edit2.png"),
                          84: shot("maker_table_edit3.png")},
                    script={5: [start], 15: [choose("The Snug")], 20: [paint], 28: [look],
                            40: [choose("The Coast Road")], 46: [lay], 60: [choose("Penny a Card")], 66: [cards],
                            88: [drawn], 90: [choose("Rainy Afternoon")],
                            96: [fair], 100: [found], 104: [after], 110: [play], 114: [playing], 122: [stop],
                            130: [back]})
    if os.environ.get("ANDOPY_TEST_VERBOSE"):
        print(seen, r.error)
    check("editor table: painting makes a game your own", seen.get("was") == "draughts" and seen.get("by hand", "")[0]
          == "own" and seen.get("row") == "MMM", seen)
    check("editor table: pieces are cleared; holes and goals put down", seen.get("by hand", ())[1:]
          == ("M.M", [[7, 4]], [[0, 0]], "reach"), seen)
    check("editor table: a piece can be looked at", seen.get("looked") == (2, 5), seen)
    check("editor table: a space is chosen, and a path laid beside its end", seen.get("space") == 4 and seen.get("path")
          == [[0, 0], [1, 0], [2, 0], [2, 1], [2, 2], [1, 2], [0, 2]], seen)
    check("editor table: cards are chosen, copied, and taken out of every deck", seen.get("card") == "moth"
          and seen.get("cards") == (0, True, False, False, []), seen)
    check("editor table: every card is drawn, with nothing wrong", seen.get("drawn") == ("", ""), seen)
    check("editor table: a deal that comes out is found", seen.get("fair", (1, 0))[0] is None and seen["fair"][1] > 1,
          seen)
    check("editor table: play here plays the chosen table", seen.get("here") == (2, None, "patience"), seen)
    check("editor table: Escape goes back to a valid project", seen.get("back") and seen.get("valid") == [], seen)
    for name in ("maker_table_edit.png", "maker_table_edit2.png", "maker_table_edit3.png"):
        check(f"editor table: {name} is drawn", busy(shot(name)) > 10)


def _prized(program_, begin, kill, alive, cleared=None):
    """A game (not the editor's) with two nickels and a whole cube: a level cleared, then killed and bought back, and
    killed and let go."""
    from andopy_gui import prizes
    seen = {}

    def drive(view, g):
        game, shelf = g["game"], prizes.shelf()
        shelf.win("nickel")
        shelf.nickels, shelf.cube, shelf.toys = 2, 27, {}
        shelf.keep()
        begin(view, g)
        yield
        yield
        if cleared is not None:
            seen["used"] = prizes.use_cube(), shelf.read().cube
            yield
            seen["cleared"] = cleared(game)
            begin(view, g)
            yield
        for say in (True, False):
            kill(game)
            for _ in range(60):
                yield
                if prizes.asking():
                    break
            seen["asked", say] = prizes.asking()
            for _ in range(5):
                yield
            prizes.answer(say)
            for _ in range(3):
                yield
            seen["alive", say] = alive(game)
        seen["left"] = shelf.read().nickels

    try:
        harness.run(program_, frames=900, size=(640, 400), drive=drive)
    finally:
        prizes.levels(None)
    ok = seen.get("asked", True)
    return (ok and seen["asked", True] and seen["asked", False] and seen["alive", True] and not seen["alive", False]
            and seen["left"] == 1 and (cleared is None or seen["used"] == (True, 26) and bool(seen["cleared"]))), seen


def test_prizes_on_foot():
    """The hub's nickel and rainbow cube (andopy_gui.prizes) in a made game: a level on foot, and never the editor's."""
    from andopy_gui import prizes
    text = PLAY.replace(", editor=True", "") % {"work": os.path.join(WORK, "prized"), "name": "crypt"}

    def begin(view, g):
        game = g["game"]
        game.start_level(0)
        game.loader = procgen.Loader(world.build(game.spec, runtime.TEAM), "x")
        while not game.loader.run():
            pass

    def kill(game):
        game.spared = -1.0                               # (past the moment when nothing hurts)
        game.player.hurt(1e6, None)

    ok, seen = _prized(program("prized_crypt.py", text), begin, kill,
                       lambda game: game.state == "play" and game.player.alive and game.player.health > 0,
                       lambda game: game.state != "play")
    check("prizes: a nickel in a level on foot", ok, seen)
    shelf = prizes.shelf()

    def edited(view, g):
        game = g["game"]
        shelf.win("nickel")
        n = shelf.nickels
        game.player.hurt(1e6, None)
        seen["editor"] = game.state, prizes.asking(), shelf.read().nickels == n, prizes.clears()

    harness.run(program("prized_editor.py", PLAY % {"work": os.path.join(WORK, "prized2"), "name": "crypt"}), frames=12,
                size=(640, 400), script={10: [edited]})
    check("prizes: not while it's being made", seen["editor"] == ("dead", False, True, None), seen)


def test_the_hubs_weapons():
    """What's in the hub's bag (andopy_gui.carried) in a made first person level: shot, thrown, and put away."""
    from andopy_gui import carried
    text = PLAY.replace(", editor=True", "") % {"work": os.path.join(WORK, "carried"), "name": "crypt"}
    seen, bag = {}, carried.bag()

    def drive(view, g):
        game = g["game"]
        game.start_level(0)
        for _ in range(3000):
            if game.state == "play":
                break
            yield
        bag.things = [carried.weapon("rifle", "cut"), carried.weapon("grenade", "cut")]
        p, lv = game.player, game.level
        foe = game._make(proj.new_entity("enemy", p.pos, health=60))
        foe.update = lambda dt: None
        for a in np.linspace(0, 2 * math.pi, 24, endpoint=False):        # (whichever way there's room)
            to = p.pos + np.array((math.sin(a), 0.0, math.cos(a)), np.float32) * 2.5
            if lv.can_stand(to) and lv.clear_line(p.pos, to):
                break
        foe.pos, p.yaw, p.pitch = to, math.degrees(a), -14.0
        game.entities = [e for e in game.entities if e.kind != "enemy"] + [foe]
        for kind, q in zip(("rifle", "grenade"), bag.weapons):
            bag.take_out(q)
            for _ in range(6):
                yield
            was = foe.health
            for _ in range(40):
                game.keys.buttons.add(1)
                p.health = p.max_health
                yield
                if foe.health < was:
                    break
            game.keys.buttons.discard(1)
            seen[kind] = foe.health < was, q["shots"] < q["full"], game.mode.arms._at is not None
            for _ in range(20):
                yield
        game.mode.arms.away()
        yield
        seen["away"] = game.mode.arms.out is None and not game.scripts.errors

    os.environ["ANDOPY_HUB"] = "1"
    try:
        harness.run(program("carried_crypt.py", text), frames=4000, size=(640, 400), drive=drive)
    finally:
        os.environ.pop("ANDOPY_HUB", None)
        bag.things, bag.out = [], None
        bag.keep()
    check("carried: they hurt a made game's foes", seen["rifle"] == seen["grenade"] == (True, True, True)
          and seen["away"], seen)


def test_prizes_in_stages():
    """The nickel and the cube in made games of stages: a platformer, a tower defence, a titan's war and a climb."""
    def made(name, mod, cls):
        return program(f"prized_{name}.py", PLAYSTAGES % {"work": os.path.join(WORK, "prized"), "name": name,
                                                          "mod": mod, "cls": cls})

    def begin(view, g):
        g["game"].go(0)
        _stage_ready(g["game"])

    def pit(game):
        game.run.lives = 1
        game.run.dying = 0.02

    def second(game):
        return game.index == 1 and len(game.stars) == 1
    ok, seen = _prized(made("thistledown", "platformer_play", "Platformer"), begin, pit,
                       lambda game: game.run.over is None, second)
    check("prizes: a platformer's last life, and a stage", ok, seen)

    def leak(game):
        game.battle.lives = 0
    ok, seen = _prized(made("starling", "tower_play", "Defence"), begin, leak,
                       lambda game: game.battle.over is None and game.battle.lives > 0, second)
    check("prizes: a tower defence's core, and a map", ok, seen)
    def down(game):
        b = game.battle
        b.lives, b.falls, b.down_t = 0, 0, 0.0
        b.hurt(1e9)
    ok, seen = _prized(made("stonewake", "titan_war", "TitanWar"), begin,
                       down,
                       lambda game: game.battle.over is None, second)
    check("prizes: a titan's last fall, and a battle", ok, seen)

    def slip(game):
        game.run.spec = dict(game.run.spec, falls=1)
        game.run.falls = 1
        game.run.fell()
    ok, seen = _prized(made("thrumble", "climb_play", "Climbs"), begin, slip,
                       lambda game: game.run.state == "climbing", second)
    check("prizes: a climb's one fall too many, and a climb", ok, seen)


def main():
    tests = parts.chosen([v for k, v in list(globals().items()) if k.startswith("test_")])
    for t in tests:
        print("--", t.__name__, flush=True)
        began = time.time()
        try:
            t()
        except Exception:
            traceback.print_exc()
            failures.append(t.__name__)
        print(f"   {time.time() - began:.0f}s", flush=True)
    print("FAILED: " + ", ".join(failures) if failures else f"all {len(tests)} maker tests passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
