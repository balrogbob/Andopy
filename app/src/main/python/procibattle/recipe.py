"""Recipes: new assets made from a pack asset plus a list of steps.

A recipe is JSON (format "procibattle.recipe/1"):

    {"format": "procibattle.recipe/1", "name": "lantern_oak", "seed": 0,
     "doc": "an oak with a lantern on a bracket",
     "params": {"lamps": {"default": 2, "lo": 0, "hi": 6, "doc": "lanterns round the trunk"}},
     "variants": {"default": {}, "lit": {"lamps": 5}},
     "base": {"asset": "forest/tree", "variant": "oak", "params": {"height": 9}},
     "steps": [
       {"id": "lamp", "add": "kitbash/light", "variant": "lantern", "scale": 0.8,
        "at": {"anchor": [0.5, 0, 0.5], "offset": [0, 2.2, 0.45]},
        "repeat": {"count": "$lamps", "ring": 0.45}},
       {"id": "plinth", "primitive": "cylinder", "size": [1.4, 0.3, 1.4], "material": "stone",
        "at": {"pos": [0, -0.05, 0]}},
       {"id": "moss", "swap": {"bark": "moss"}, "parts": "body"},
       {"id": "old", "detail": {"wear": 0.4, "scale": [1, 1.1, 1]}}]}

The base is any registered asset (another recipe too). Steps run in order:

  add        another asset ("kit/name", variant "random" picks one) or a
  primitive  box, cylinder, cone, sphere, dome or wedge (size [x, y, z],
             standing on y = 0) with "material". Both take:
               at      {"socket": "top"} (a glob: one copy per matching socket;
                       "socket_of" names the added model's own socket, by
                       default "base"),
                       {"anchor": [u, v, w], "offset": [x, y, z]} (u, v, w in
                       0..1 across the model's current bounds), or
                       {"pos": [x, y, z]}; "part" parents it to a part (so it
                       follows joints), "spin" turns it about the frame's up
                       (degrees) and "drop": true lowers it onto the surface
                       below.
               rot     [x, y, z] degrees, scale (a number or [x, y, z]),
               repeat  {"count": n} with "step" [x, y, z], "ring" r or
                       "scatter" r (in the placement's own frame),
               swap    {"from": "to"} materials of what is added.
  remove     part names (globs); their children go too.
  swap       {"from": "to"} materials ("*" for any), on "parts" (a glob).
  detail     whole-model controls: scale, wear (0..1, weathers materials in
             patches).

Every step gets its own seed, made from the recipe seed and the step id (or
"seed" pins it), and each repeated copy its own again (unless "same": true),
so a new recipe seed
changes the base and every added part. Any value may be "$name" for one of
the recipe's params; variants are sets of param values.

Recipes in the recipes/ folder (or the folders in PROCIBATTLE_RECIPES,
separated by os.pathsep) are registered as the "custom" kit, so the kit
command, scatter() and other recipes can use them like any asset.

Standard library only.
"""

import copy
import fnmatch
import glob
import hashlib
import json
import math
import os
import random
import sys
import threading

from . import assembly as asm
from . import atlas
from .mesh import IDENTITY, Model, box, compose, cylinder, euler, matmul, scale, sphere, translate, uv_density

FORMAT = "procibattle.recipe/1"
PRIMITIVES = ["box", "cylinder", "cone", "sphere", "dome", "wedge"]
STEP_KINDS = ["add", "primitive", "remove", "swap", "detail"]
KIT = "custom"
DEG = math.pi / 180.0

# what "wear" turns materials into, where the layout has the result
WEAR = {
    "metal": "rust", "iron": "rust", "gunmetal": "rust", "steel": "rust", "chrome": "rust", "paint": "rust",
    "panel_light": "rust", "panel_dark": "rust", "plate_bolted": "rust", "tread_plate": "rust",
    "planks": "weathered", "oak": "weathered", "dark_wood": "weathered", "logs": "weathered", "wood": "weathered",
    "stone": "moss_stone", "ashlar": "moss_stone", "carved": "moss_stone", "sandstone": "moss_stone",
    "brick": "moss_stone", "plaster": "concrete", "canvas": "char", "cloth_red": "char", "cloth_blue": "char",
    "thatch": "char", "roof_tile": "moss_stone", "glass": "char", "window": "char",
}


class RecipeError(ValueError):
    pass


# --------------------------------------------------------------------------- loading

def load(path):
    with open(path, encoding="utf-8") as f:
        return validate(json.load(f))


def save(recipe, path):
    validate(recipe)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(recipe, f, indent=2)
        f.write("\n")
    return path


def new(name, asset, variant=None, params=None, seed=0):
    """A recipe with only a base: the starting point for editing."""
    return validate({"format": FORMAT, "name": name, "seed": seed,
                     "base": {"asset": asset, "variant": variant, "params": dict(params or {})}, "steps": []})


def validate(recipe):
    """Check a recipe's shape (not that its assets exist); returns it."""
    if not isinstance(recipe, dict):
        raise RecipeError("a recipe is a JSON object")
    if recipe.get("format") != FORMAT:
        raise RecipeError(f"format must be {FORMAT!r}")
    name = recipe.get("name")
    if not isinstance(name, str) or not name or not all(c.isalnum() or c in "_-" for c in name):
        raise RecipeError(f"name must be letters, digits, _ or -, not {name!r}")
    base = recipe.get("base")
    if not isinstance(base, dict) or not isinstance(base.get("asset"), str):
        raise RecipeError("base needs an asset, e.g. {\"asset\": \"forest/tree\"}")
    for pname, p in recipe.get("params", {}).items():
        if not isinstance(p, dict) or "default" not in p:
            raise RecipeError(f"param {pname!r} needs a default")
    for vname, values in recipe.get("variants", {}).items():
        unknown = set(values) - set(recipe.get("params", {}))
        if unknown:
            raise RecipeError(f"variant {vname!r} sets unknown params {sorted(unknown)}")
    ids = set()
    for i, step in enumerate(recipe.get("steps", [])):
        kinds = [k for k in STEP_KINDS if k in step]
        if len(kinds) != 1:
            raise RecipeError(f"step {i} needs exactly one of {STEP_KINDS}, has {kinds}")
        sid = step_id(step, i)
        if sid in ids:
            raise RecipeError(f"two steps are called {sid!r}")
        ids.add(sid)
        if "primitive" in step and step["primitive"] not in PRIMITIVES:
            raise RecipeError(f"step {sid}: primitive must be one of {PRIMITIVES}")
        at = step.get("at", {})
        if sum(k in at for k in ("socket", "anchor", "pos")) > 1:
            raise RecipeError(f"step {sid}: at takes one of socket, anchor or pos")
    return recipe


def step_id(step, index):
    return str(step.get("id", f"step{index}"))


def sub_seed(*key):
    """A small, stable seed from any key."""
    return int(hashlib.sha1("-".join(map(str, key)).encode()).hexdigest()[:8], 16) % 100000


# --------------------------------------------------------------------------- values

def _values(recipe, variant, overrides):
    out = {k: p["default"] for k, p in recipe.get("params", {}).items()}
    variants = recipe.get("variants", {})
    if variant in (None, "default"):
        out.update(variants.get("default", {}))
    elif variant in variants:
        out.update(variants[variant])
    else:
        raise RecipeError(f"{recipe['name']} has no variant {variant!r}: use one of {sorted(variants)}")
    out.update(overrides or {})
    return out


def _resolve(value, values):
    """value with every "$name" replaced by that param's value."""
    if isinstance(value, str) and value.startswith("$"):
        if value[1:] not in values:
            raise RecipeError(f"unknown param {value}")
        return values[value[1:]]
    if isinstance(value, list):
        return [_resolve(v, values) for v in value]
    if isinstance(value, dict):
        return {k: _resolve(v, values) for k, v in value.items()}
    return value


def _vec(v, default):
    if v is None:
        return default
    if isinstance(v, (int, float)):
        return (float(v),) * 3
    return tuple(float(c) for c in v)


def _scale(v):
    s = _vec(v, (1.0, 1.0, 1.0))
    return tuple(math.copysign(max(abs(c), 0.01), c) for c in s)


# --------------------------------------------------------------------------- building

class _Building(threading.local):
    """names: the recipes being built on this thread, to catch one that uses itself."""

    def __init__(self):
        self.names = []


_BUILDING = _Building()


def build(recipe, seed=None, variant=None, placements=None, reuse=False, base_model=None, **params):
    """The recipe's model. seed defaults to the recipe's own; params override
    the recipe's params. The rest are for clips: `placements` (a dict) is
    filled with where each step put things, or with reuse=True those places
    are used again, on `base_model` (another frame of the base)."""
    from . import registry

    validate(recipe)
    if recipe["name"] in _BUILDING.names:
        raise RecipeError(f"recipe {recipe['name']!r} uses itself")
    _BUILDING.names.append(recipe["name"])
    try:
        seed = recipe.get("seed", 0) if seed is None else seed
        values = _values(recipe, variant, params)
        base = _resolve(recipe["base"], values)
        asset = registry.get(base["asset"])
        bvariant = _pick_variant(asset, base.get("variant"), seed, "base")
        model = base_model if base_model is not None else \
            asset.build(bvariant, base.get("seed", seed), **base.get("params", {}))
        model = copy.deepcopy(model)
        layout = recipe.get("layout", model.meta.get("atlas", asset.layout))
        if model.meta.get("atlas") != layout:
            model = asm.retarget(model, layout)
        model.name = recipe["name"]
        placements = {} if placements is None else placements
        for i, raw in enumerate(recipe.get("steps", [])):
            step = _resolve(raw, values)
            sid = step_id(step, i)
            sseed = step.get("seed", sub_seed(seed, sid))
            if "add" in step or "primitive" in step:
                _add(model, step, sid, sseed, layout, placements, reuse)
            elif "remove" in step:
                remove(model, step["remove"])
            elif "swap" in step:
                swap(model, step["swap"], step.get("parts", "*"), layout)
            else:
                model = _detail(model, step["detail"], sseed, layout)
        lo, hi = model.world_mesh().bounds()
        model.meta.update(kit=KIT, asset=recipe["name"], variant=variant or "default", seed=seed, params=values,
                          atlas=layout, recipe=recipe["name"],
                          bounds=[[round(c, 3) for c in lo], [round(c, 3) for c in hi]],
                          base={"asset": asset.id, "variant": bvariant})
        if "height" in model.meta:
            model.meta["height"] = round(hi[1], 2)
        return model
    finally:
        _BUILDING.names.pop()


def _pick_variant(asset, variant, seed, key):
    if variant == "random":
        return random.Random(f"recipe-{key}-{seed}").choice(asset.variants)
    return variant or asset.variants[0]


def _primitive(step, layout):
    kind = step["primitive"]
    sx, sy, sz = _vec(step.get("size"), (1.0, 1.0, 1.0))
    mat = step.get("material", atlas.layout(layout).slots[0])
    _check_material(mat, layout)
    sides = int(step.get("sides", 12))
    with uv_density(float(step.get("uv", 1.0))):
        if kind == "box":
            mesh = box(sx, sy, sz, mat, center=(0.0, sy / 2, 0.0))
        elif kind == "wedge":
            mesh = box(sx, sy, sz, mat, center=(0.0, sy / 2, 0.0), top=(1.0, 0.02), shift=(0.0, -sz * 0.49))
        elif kind in ("cylinder", "cone"):
            top = sx / 2 * float(step.get("top", 1.0 if kind == "cylinder" else 0.0))
            mesh = cylinder(sx / 2, top, sy, mat, sides, center=(0.0, sy / 2, 0.0)).transformed(scale(1.0, 1.0, sz / sx))
        elif kind == "sphere":
            mesh = sphere(0.5, mat, max(3, sides // 2), sides, center=(0.0, 0.5, 0.0)).transformed(scale(sx, sy, sz))
        else:  # dome
            mesh = sphere(0.5, mat, max(2, sides // 4), sides, hemisphere=True).transformed(scale(sx, 2 * sy, sz))
    m = Model(kind, {"atlas": layout, "kind": "primitive"})
    m.add("body", mesh)
    asm.add_socket(m, "base", (0.0, 0.0, 0.0), (0.0, -1.0, 0.0), part="body", size=min(sx, sz) / 2)
    asm.add_socket(m, "top", (0.0, sy, 0.0), (0.0, 1.0, 0.0), part="body", size=min(sx, sz) / 2)
    return m


def _check_material(mat, layout):
    if mat not in atlas.layout(layout).slots:
        raise RecipeError(f"material {mat!r} is not in the {layout} atlas")


def _piece(step, sid, seed, layout):
    """The model a step adds (one copy, built with `seed`)."""
    from . import registry

    if "primitive" in step:
        m = _primitive(step, layout)
    else:
        asset = registry.get(step["add"])
        variant = _pick_variant(asset, step.get("variant"), seed, sid)
        m = asset.build(variant, seed, **step.get("params", {}))
        if m.meta.get("atlas", asset.layout) != layout:
            m = asm.retarget(m, layout)
    if "scale" in step:
        m = asm.scaled(m, _scale(step["scale"]))
    if "swap" in step:
        swap(m, step["swap"], "*", layout)
    return m


def _add(model, step, sid, seed, layout, placements, reuse):
    """Add a step's pieces. Each lands at spot . rot . align, where spot is a
    frame on the model and align stands the piece's own base socket (or its
    origin) on that frame's origin."""
    if reuse:
        spots = placements.get(sid, [])
        for name in {s["socket"] for s in spots if s["socket"]}:
            model.meta.get("sockets", {}).pop(name, None)
    else:
        rep = step.get("repeat", {})
        count = max(0, int(rep.get("count", 1)))
        spots = [{"parent": parent, "matrix": matmul(frame, _repeat_matrix(rep, k, count, seed)), "socket": sock}
                 for parent, frame, sock in _anchors(model, step) for k in range(count)]
        spin = asm._rot_about_y(float(step.get("at", {}).get("spin", 0.0)) * DEG)
        for spot in spots:
            spot["matrix"] = matmul(spot["matrix"], spin)
        placements[sid] = spots
    rot = euler(*(c * DEG for c in _vec(step.get("rot"), (0.0, 0.0, 0.0))))
    for k, spot in enumerate(spots):
        piece = _piece(step, sid, seed if step.get("same") or len(spots) == 1 else sub_seed(seed, k), layout)
        prefix = f"{sid}/" if len(spots) == 1 else f"{sid}_{k + 1}/"
        if not reuse:
            spot["matrix"] = compose(spot["matrix"], rot, asm.FLIP, asm.invert_rigid(_own_socket(step, piece)))
            if step.get("at", {}).get("drop"):
                spot["matrix"] = _drop(model, spot["parent"], spot["matrix"], piece)
        _graft_piece(model, piece, prefix, spot["parent"], spot["matrix"])


def _graft_piece(model, piece, prefix, parent, mtx):
    explicit = bool(model.meta.get("colliders"))
    extra = asm.colliders(piece) if explicit else []
    asm._graft(model, piece, prefix, parent, mtx)
    for name, s in asm.sockets(piece).items():
        if name != "base":
            model.meta.setdefault("sockets", {})[prefix + name] = dict(s, part=prefix + s["part"])
    for j in piece.meta.get("joints", []):
        model.meta.setdefault("joints", []).append(dict(j, part=prefix + j["part"]))
    for c in extra:
        model.meta["colliders"].append(dict(c, part=prefix + c["part"]))
    model.meta.setdefault("attached", []).append(
        {"prefix": prefix, **{k: piece.meta[k] for k in ("kit", "asset", "variant", "seed", "kind") if k in piece.meta}})


def _own_socket(step, piece):
    """The frame of the added piece that meets the target."""
    name = step.get("at", {}).get("socket_of", "base")
    if name in asm.sockets(piece):
        return asm.socket_matrix(piece, name)
    return asm.frame((0.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0))


def _anchors(model, step):
    """[(parent part, frame in the parent's space, socket used)] for a step's `at`."""
    at = step.get("at", {})
    if "socket" in at:
        names = sorted(n for n in asm.sockets(model) if fnmatch.fnmatchcase(n, at["socket"]))
        if not names:
            raise RecipeError(f"{model.name} has no socket matching {at['socket']!r}: "
                              f"{sorted(asm.sockets(model))}")
        out = [(asm.sockets(model)[n]["part"], asm.socket_matrix(model, n, world=False), n) for n in names]
        for n in names:
            del model.meta["sockets"][n]
        return out
    if "anchor" in at:
        lo, hi = model.world_mesh().bounds()
        u = _vec(at["anchor"], (0.5, 0.0, 0.5))
        pos = tuple(lo[i] + (hi[i] - lo[i]) * u[i] for i in range(3))
    else:
        pos = _vec(at.get("pos"), (0.0, 0.0, 0.0))
    pos = tuple(pos[i] + o for i, o in enumerate(_vec(at.get("offset"), (0.0, 0.0, 0.0))))
    parent = at.get("part")
    if parent is None:
        return [(None, translate(pos), None)]
    if parent not in model.parts:
        raise RecipeError(f"{model.name} has no part {parent!r}")
    return [(parent, matmul(asm.invert_rigid(model.world_matrix(parent)), translate(pos)), None)]


def _repeat_matrix(rep, k, count, seed):
    if count <= 1 and not rep.get("scatter"):
        return IDENTITY
    if "ring" in rep:
        a = 2 * math.pi * k / count + float(rep.get("phase", 0.0)) * DEG
        r = float(rep["ring"])
        return compose(translate(math.sin(a) * r, 0.0, math.cos(a) * r), asm._rot_about_y(a))
    if "scatter" in rep:
        rng = random.Random(f"repeat-{seed}-{k}")
        a, r = rng.uniform(0, 2 * math.pi), float(rep["scatter"]) * math.sqrt(rng.random())
        return compose(translate(math.sin(a) * r, 0.0, math.cos(a) * r), asm._rot_about_y(rng.uniform(0, 2 * math.pi)))
    step = _vec(rep.get("step"), (1.0, 0.0, 0.0))
    return translate(step[0] * k, step[1] * k, step[2] * k)


def _drop(model, parent, mtx, piece):
    """mtx moved down (in model space) until the piece's base rests on the model."""
    world = mtx if parent is None else matmul(model.world_matrix(parent), mtx)
    x, y, z = world[0][3], world[1][3], world[2][3]
    lo = piece.world_mesh().bounds()[0][1]
    hit = surface_y(model, x, z, below=y + 1e-3)
    if hit is None:
        return mtx
    world = matmul(translate(0.0, hit - lo - y, 0.0), world)
    return world if parent is None else matmul(asm.invert_rigid(model.world_matrix(parent)), world)


def surface_y(model, x, z, below=float("inf")):
    """The highest point of the model straight below (x, below, z), or None."""
    best = None
    for a, b, c, *_ in model.world_mesh().tris:
        d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
        if abs(d) < 1e-12:
            continue
        w0 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
        w1 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
        w2 = 1.0 - w0 - w1
        if min(w0, w1, w2) < -1e-9:
            continue
        y = w0 * a[1] + w1 * b[1] + w2 * c[1]
        if y <= below and (best is None or y > best):
            best = y
    return best


# --------------------------------------------------------------------------- edits

def _matching(model, patterns):
    patterns = [patterns] if isinstance(patterns, str) else list(patterns)
    return [n for n in model.parts if any(fnmatch.fnmatchcase(n, p) for p in patterns)]


def remove(model, patterns):
    """Remove the parts matching patterns (globs) and their children, with
    their sockets, joints and colliders."""
    gone = set(_matching(model, patterns))
    if not gone:
        raise RecipeError(f"{model.name} has no part matching {patterns!r}")
    changed = True
    while changed:
        changed = False
        for name, part in model.parts.items():
            if name not in gone and part.parent in gone:
                gone.add(name)
                changed = True
    for name in gone:
        del model.parts[name]
    meta = model.meta
    meta["sockets"] = {k: s for k, s in meta.get("sockets", {}).items() if s["part"] not in gone}
    for key in ("joints", "colliders"):
        if key in meta:
            meta[key] = [j for j in meta[key] if j["part"] not in gone]
    return model


def swap(model, mapping, parts="*", layout=None):
    """Change materials ("*" maps every material) on the parts matching `parts`."""
    layout = layout or model.meta.get("atlas", "rts")
    for mat in mapping.values():
        _check_material(mat, layout)
    for name in _matching(model, parts):
        part = model.parts[name]
        tris = [t[:6] + (mapping.get(t[6], mapping.get("*", t[6])),) for t in part.mesh.tris]
        part.mesh = type(part.mesh)()
        part.mesh.tris = tris
    return model


def _detail(model, detail, seed, layout):
    wear = float(detail.get("wear", 0.0))
    if wear > 0:
        slots = set(atlas.layout(layout).slots)
        for name, part in model.parts.items():
            tris = []
            cells = {}
            for t in part.mesh.tris:
                to = WEAR.get(t[6])
                if to in slots:
                    c = tuple(int(sum(p[i] for p in t[:3]) / 3 // 0.9) for i in range(3))
                    if c not in cells:
                        cells[c] = random.Random(f"wear-{seed}-{name}-{c}").random()
                    if cells[c] < wear:
                        t = t[:6] + (to,)
                tris.append(t)
            part.mesh = type(part.mesh)()
            part.mesh.tris = tris
    if "scale" in detail:
        model = asm.scaled(model, _scale(detail["scale"]))
    return model


# --------------------------------------------------------------------------- clips

def clips(recipe, seed=None, variant=None, **params):
    """The base asset's clips with the recipe applied to every frame (added
    parts keep their places and follow the parts they hang from), plus a
    "work" clip moving the joints of added parts, if any."""
    from . import registry

    placements = {}
    rest = build(recipe, seed, variant, placements, **params)
    values = rest.meta["params"]
    base = _resolve(recipe["base"], values)
    asset = registry.get(base["asset"])
    bseed = base.get("seed", rest.meta["seed"])
    out = {}
    if not base.get("params") or asset.clips_take_params:  # other clips are made with the default params
        for cname, clip in asset.clips(rest.meta["base"]["variant"], bseed, **base.get("params", {})).items():
            frames = [build(recipe, seed, variant, placements, True, f, **params) for f in clip["models"]]
            out[cname] = dict(clip, models=frames)
    base_parts = {n for n in asset.build(rest.meta["base"]["variant"], bseed, **base.get("params", {})).parts}
    if any(j["part"] not in base_parts for j in rest.meta.get("joints", [])):
        out.update({k: v for k, v in asm.joint_clips(
            lambda: build(recipe, seed, variant, placements, True, **params), 8, 8, "work").items()
            if k == "work"})
    out.setdefault("idle", {"models": [rest], "fps": 1, "loop": True, "rigid": True})
    return out


# --------------------------------------------------------------------------- the custom kit

def folders():
    env = os.environ.get("PROCIBATTLE_RECIPES")
    return [p for p in env.split(os.pathsep) if p] if env else ["recipes"]


def register(recipe, source=None):
    """Register a recipe as the asset custom/<name>."""
    from . import registry

    validate(recipe)
    params = {k: registry.Param(p["default"], p.get("lo"), p.get("hi"), p.get("doc", ""), p.get("choices"))
              for k, p in recipe.get("params", {}).items()}
    variants = list(recipe.get("variants", {})) or ["default"]
    base = registry.get(recipe["base"]["asset"])
    layout = recipe.get("layout", base.layout)

    def builder(variant, seed, **values):
        return build(recipe, seed, variant, **values)

    asset = registry.register(KIT, recipe["name"], builder, variants, tuple(recipe.get("tags", ("custom",))), layout,
                              clips=lambda v, s: clips(recipe, s, v), doc=recipe.get("doc", ""), params=params)
    asset.recipe = recipe
    asset.source = source
    return asset


def load_dir(paths=None):
    """Register every recipes/*.json, those that others build on first; a
    broken one is reported and skipped."""
    pending, out = [], []
    for folder in paths or folders():
        for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
            try:
                pending.append((path, load(path)))
            except (OSError, ValueError) as e:
                _skip(path, e)
    while pending:
        left = []
        for path, r in pending:
            try:
                out.append(register(r, path))
            except ValueError as e:
                left.append((path, r, e))
        if len(left) == len(pending):
            for path, _, e in left:
                _skip(path, e)
            break
        pending = [(path, r) for path, r, _ in left]
    return out


def _skip(path, error):
    print(f"procibattle: skipping recipe {path}: {error}", file=sys.stderr)
