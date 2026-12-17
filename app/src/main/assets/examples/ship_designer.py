"""Ship Designer: design spaceships the way a game's shipyard would let you. Pick a hull (fighter to colony
ship) and a race's style, then fit its slots with parts: guns, turrets, engines, reactors, shields, armour,
sensors, cargo pods and more, each in sizes S to L and Mk I to Mk III. The stats show what every change does,
and problems (too little power, no engine) in red.

Switch to Voxel to build the ship voxel by voxel instead: place, paint and erase voxels of working kinds
(armour, glass, thrusters, reactors, cargo...) and stamp parts anywhere on the hull, up to the class's voxel
cap. Mirror does both sides at once.

Done saves the ship to ships/ in your workspace (voxel ships as MagicaVoxel .vox too). The Rules window tries
the designer as a game would open it: a refit of your ship with 5,000 credits, sci-fi era parts only.

Drag the ship to turn it, pinch or use the wheel to zoom. The designer is andopy_gui.shipyard.
"""
import json
import os

from andopy_gui import gl, imgui, shipyard

FOLDER = os.path.join(os.environ.get("ANDOPY_WORKSPACE") or os.path.expanduser("~"), "ships")

view = gl.window("Ship Designer")
ui = imgui.Renderer(view)
app = {"design": None, "game": False, "yard": None, "saved": ""}


def save(design, cost):
    if design is None:                     # Cancel: start again from the ship as it was
        open_yard()
        return
    from procibattle import shipyard as sy, voxel
    os.makedirs(FOLDER, exist_ok=True)
    stem = "".join(c if c.isalnum() else "_" for c in (design.get("name") or "ship")).strip("_") or "ship"
    path = os.path.join(FOLDER, stem + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(design, f)
    if design.get("mode") == "voxel":
        voxel.write_vox(sy.VoxelShip.load(design).vox(), os.path.join(FOLDER, stem + ".vox"))
    app["design"], app["saved"] = design, path
    open_yard()


def open_yard():
    d = app["design"]
    if app["game"] and d is not None:
        rules = shipyard.Rules.game(base=d, credits=5000, era="scifi", max_tier=2)
    else:
        rules = shipyard.Rules.editor()
    yard = shipyard.Designer(view, ui, d, rules, on_done=save)
    yard.extra = rules_window
    if app["saved"]:
        yard.say(f"Saved {app['saved']}")
    old = app["yard"]
    if old is not None and old.active:     # switching rules: close the old one quietly
        old.on_done = None
        old.finish(False)
    app["yard"] = yard


def rules_window(f):
    yard = app["yard"]
    imgui.set_next_window_pos((f.width - 10, 10), imgui.Cond_.always, (1.0, 0.0))
    imgui.begin("Rules", None, imgui.WindowFlags_.always_auto_resize | imgui.WindowFlags_.no_saved_settings
                | imgui.WindowFlags_.no_move)
    if imgui.radio_button("Editor", not app["game"]) and app["game"]:
        app["game"] = False
        app["design"] = yard.design()
        open_yard()
    if imgui.radio_button("Game refit", app["game"]) and not app["game"]:
        app["game"] = True
        app["design"] = yard.design()
        open_yard()
    imgui.end()


def frame(f):
    yard = app["yard"]
    if yard is None:
        open_yard()
        yard = app["yard"]
    yard.frame(f)
    return True


gl.run(view, frame)
