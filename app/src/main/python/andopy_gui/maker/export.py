"""Exporting a game project: as a game that runs on its own, and its levels for other engines.

    from andopy_gui.maker import export, project
    p = project.load("games/crawler")
    export.standalone(p, "dist/crawler")            # game.json, scripts, models, main.py: run with Andopy
    for done, what in export.levels(p, "dist/crawler_godot", engine="godot"):
        print(f"{done:.0%} {what}")                  # one ready-made level folder per level

standalone() writes a folder that plays the game: main.py calls maker.play() on its own folder, so it
runs in the Andopy app on Android, and on a PC with `andopy play <folder>` or `python main.py`.

levels() is a generator (it takes a while: every level is built and packed): it writes each level with
procibattle.levelpack (level.glb, level.json with its lights, markers, doors, colliders and navigation,
navmesh.obj, and the engine's scene and script), plus maker_entities.json: the entities placed in the
maker, as game.json has them (positions are offsets from their anchor, if they have one). Voxel worlds
(generator voxel/world) are written as world.npz (andopy_voxel.World.save) and level.json (start, markers)
for any engine.
"""

import json
import os
import shutil

from andopy_gui.maker import project as proj

ENGINES = ("gltf", "godot", "unity", "web")

MAIN = '''"""{title}: made with the Andopy game maker.

Runs with Andopy: open this file in the Andopy app and press Run, or on a PC: andopy play {folder}
"""
import os

from andopy_gui import maker

maker.play(os.path.dirname(os.path.abspath(__file__)))
'''


def standalone(project, out):
    """Writes project as a game folder that runs on its own (see the module doc). Returns out."""
    proj.validate(project.data)
    os.makedirs(out, exist_ok=True)
    data = project.copy().data
    with open(os.path.join(out, "game.json"), "w") as f:
        json.dump(data, f, indent=1)
    for rel in data.get("scripts", []):
        src = project.path(rel) if project.folder else None
        if src is None or not os.path.exists(src):
            continue
        dst = os.path.join(out, rel)
        os.makedirs(os.path.dirname(dst) or out, exist_ok=True)
        if os.path.abspath(src) != os.path.abspath(dst):
            shutil.copyfile(src, dst)
    menu = project.path("wrist.menu") if project.folder else ""      # (maker.onarm)
    if os.path.exists(menu) and os.path.abspath(menu) != os.path.abspath(os.path.join(out, "wrist.menu")):
        shutil.copyfile(menu, os.path.join(out, "wrist.menu"))
    models = project.path("models") if project.folder else ""
    for name in sorted(os.listdir(models)) if os.path.isdir(models) else ():
        src, dst = os.path.join(models, name), os.path.join(out, "models", name)
        if name.endswith(".py") and os.path.abspath(src) != os.path.abspath(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
    with open(os.path.join(out, "main.py"), "w") as f:
        f.write(MAIN.format(title=project.title, folder=os.path.basename(os.path.abspath(out))))
    return out


def levels(project, out, engine="gltf", only=None):
    """Writes every level (or the indices in only) for engine, one folder each: a generator yielding
    (fraction done, what's next); its return value is the list of folders written."""
    from procibattle import levelpack
    from andopy_gui.maker import world
    if engine not in ENGINES:
        raise ValueError(f"unknown engine {engine!r}: use one of {ENGINES}")
    picked = [k for k in range(len(project.levels)) if only is None or k in only]
    written = []
    for n, k in enumerate(picked):
        spec = project.levels[k]
        gen, enc = spec["generator"], spec["encounters"]
        folder = os.path.join(out, f"{k + 1:02d}_{proj.slug(spec['name']) or 'level'}")
        yield n / max(1, len(picked)), f"Building {spec['name']}"
        if gen["asset"].split("/")[0] == "voxel":
            # a block world: its blocks (andopy_voxel.World.save: numpy .npz with the block names) and the data
            level = yield from world.build(spec)
            os.makedirs(folder, exist_ok=True)
            level.voxels.save(os.path.join(folder, "world.npz"))
            with open(os.path.join(folder, "level.json"), "w") as f:
                json.dump(dict(level.data, format="andopy.voxel_level/1", generator=gen), f, indent=1)
        else:
            model, _ = world.with_buildings(world.make_model(gen), spec)
            yield (n + 0.3) / max(1, len(picked)), f"Writing {spec['name']} for {engine}"
            levelpack.write(model, folder, engine, level=int(enc.get("level", 1)), seed=int(gen.get("seed", 0)),
                            difficulty=enc.get("difficulty", "normal"), density=float(enc.get("density", 0.6)),
                            encounters=bool(enc.get("on", True)),
                            cell=world.FINE if world.buildings(spec) else world.cell_for(model))
        with open(os.path.join(folder, "maker_entities.json"), "w") as f:
            json.dump({"level": spec["name"], "goal": spec["goal"], "environment": spec["environment"],
                       "entities": spec["entities"]}, f, indent=1)
        written.append(folder)
    yield 1.0, "Done"
    return written
