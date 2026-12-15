"""Tests the game maker (andopy_gui.maker) offscreen on Mesa: the project format, the presets, building
levels, playing each preset (first person, third person, commander) with scripted checks of what happens,
the editor (its chooser, selecting and moving things, rebuilding, play and stop) and export.

Run: python tests/maker/test_maker.py  (exits nonzero on failure; needs numpy, g++, libegl-dev, Mesa)
Saves the frames it checks in $ANDOPY_TEST_SHOTS if set.
"""
import json
import os
import sys
import tempfile
import traceback

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "games"))
import harness  # noqa: E402  (sets up GL, ImGui and the fake GUI first)

from andopy_gui.maker import export, presets, world  # noqa: E402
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
        for e in game.entities:
            if e.kind == "enemy":
                e.aggro = 0.0
        foe = min(foes, key=lambda e: e.health)
        game.player.pos = foe.pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.player.yaw = -90.0
        seen["gold0"] = game.player.gold
        foe.hurt(9999, game.player)
        seen["dead"] = not foe.alive
        chest = next(e for e in game.entities if e.kind == "chest" and not e.props.get("key"))
        game.player.pos = chest.pos + np.array([1.0, 0, 0], dtype=np.float32)
        game.use()
        seen["opened"] = chest.opened
        seen["gold1"] = game.player.gold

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

    r = play("crypt", 150, {30: [first], 40: [("keydown", "w")], 70: [("keyup", "w")], 72: [leave], 76: [after],
                            150: [last]}, {60: shot("maker_crypt.png")})
    check("crypt: playing", seen.get("state") == "play", seen)
    check("crypt: foes placed", seen.get("foes", 0) >= 5, seen)
    check("crypt: a foe dies and pays", seen.get("dead") and seen.get("gold1", 0) > seen.get("gold0", 0), seen)
    check("crypt: a chest opens", seen.get("opened"), seen)
    check("crypt: the exit clears the level", seen.get("cleared") == "cleared", seen)
    check("crypt: the next level plays", seen.get("next", ("",))[:2] == ("play", 1), seen)
    check("crypt: no script errors", not seen.get("next", ("", 0, ["?"]))[2], seen)
    check("crypt: draws", busy(shot("maker_crypt.png")) > 8, r.frames)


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
        m = by["Merchant"]
        game.player.pos = m.pos + np.array([1.2, 0, 0], dtype=np.float32)
        game.use()
        ch = (game.talking or {}).get("character") or {}
        seen["shop"] = bool(ch.get("shop"))
        game.talking = None
        game.player.pos = by["Crypt steps"].pos.copy()

    def down(view, g):
        seen["down"] = g["game"].state
        seen["errors"] = g["game"].scripts.errors

    play("village", 90, {20: [talk], 24: [gate], 28: [down]}, {80: shot("maker_village.png")})
    check("village: the captain gives the quest", seen.get("quest"), seen)
    check("village: the steps are barred until paid", seen.get("gated") == "play", seen)
    check("village: the captain pays for the wolves", seen.get("paid", (0, 0))[0] and seen["paid"][1] >= 50, seen)
    check("village: the merchant has a shop", seen.get("shop"), seen)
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
    check("contact: the shuttle waits for the stone", seen.get("grounded") == "play", seen)
    check("contact: the elder gives the stone", seen.get("stone", (0, 0))[0] and seen["stone"][1] >= 40, seen)
    check("contact: then the shuttle takes off", seen.get("up") == "cleared", seen)
    check("contact: no script errors", not seen.get("errors"), seen)
    check("contact: draws", busy(shot("maker_contact.png")) > 8)


def runtime_key(model):
    from andopy_gui.maker import runtime
    return runtime.Models.key(model)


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


def test_export():
    p = proj.load(os.path.join(WORK, "games", "crypt"))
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


def test_example():
    os.environ["ANDOPY_WORKSPACE"] = os.path.join(WORK, "workspace")
    r = harness.run("game_maker.py", frames=6, size=(800, 500), save={5: shot("maker_example.png")})
    check("example: game_maker.py opens the chooser", r.frames == 6 and busy(shot("maker_example.png")) > 5)


def main():
    for t in (test_project, test_world, test_crypt, test_village, test_contact, test_skirmish, test_editor, test_export,
              test_example):
        print("--", t.__name__)
        try:
            t()
        except Exception:
            traceback.print_exc()
            failures.append(t.__name__)
    print("FAILED: " + ", ".join(failures) if failures else "all maker tests passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
