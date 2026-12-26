"""The asset registry: every generator, grouped into kits.

A kit is a themed set of assets ("rts", "roads", "city", ...). An asset is
one generator with named variants, for example ("roads", "sign") with
variants stop, yield, speed... Each builds a mesh.Model for (variant, seed);
the command line, the sprite renderer and every engine exporter work from
this list, so a new generator only has to register itself.

    from procibattle import registry
    registry.kits()                              # ['city', 'roads', 'rts']
    registry.assets(kit="roads")                 # [Asset(...), ...]
    m = registry.build("roads/sign", "stop", seed=2)
    for a in registry.assets(tags=["vehicle"]): ...

Standard library only.
"""

import importlib
import inspect
import threading

KIT_MODULES = ["rts", "roads", "city", "kitbash", "construction", "suburbs", "town", "western", "medieval", "forest", "desert", "cyber", "items", "characters", "dungeon", "creatures", "viewmodels", "interiors", "walkable", "castle", "arena", "modern", "megablock", "tomb", "mall", "school", "sports", "emergency", "region", "ship", "spaceship", "orbital", "space", "landing", "alien", "prehistoric", "horror", "cybernetic", "robotic", "humanoid", "settlement", "fleet", "gear", "work", "factory", "shipyard", "racing", "tabletop", "aircraft", "boats", "coast", "frost", "norse", "railway", "jungle", "swamp", "cave", "wasteland", "steampunk", "classical", "gothic", "sail", "carnival", "towerdefence", "shmup", "fishing", "golf", "food", "mounts", "vehicles", "powerarmour", "mechs", "titans", "titandecks", "grassland", "mountain", "volcanic", "stepped", "eastern", "bazaar", "industrial", "underground", "military", "venues", "security", "dinosaurs", "pets", "sportsgear", "instruments", "cockpits", "farming", "undersea", "seabase",
               "warfront"]  # procibattle.kits.<name>; each registers its assets on import

_ASSETS = {}
_LOADED = _loading = False
_LOADING = threading.RLock()


class Param:
    """A number (or choice) an asset can be built with, besides its variant."""

    def __init__(self, default, lo=None, hi=None, doc="", choices=None):
        self.default, self.lo, self.hi, self.doc, self.choices = default, lo, hi, doc, choices

    def check(self, name, value):
        if self.choices is not None:
            if value not in self.choices:
                raise ValueError(f"{name} must be one of {self.choices}, not {value!r}")
            return value
        if isinstance(self.default, bool):
            return value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
        value = type(self.default)(value)
        if self.lo is not None:
            value = max(self.lo, value)
        if self.hi is not None:
            value = min(self.hi, value)
        return value

    def describe(self):
        if self.choices is not None:
            return f"{self.default} ({'|'.join(map(str, self.choices))})"
        rng = f" [{self.lo}..{self.hi}]" if self.lo is not None or self.hi is not None else ""
        return f"{self.default}{rng}"


class Asset:
    """One generator. builder(variant, seed, **params) -> Model.
    clips(variant, seed, **params) -> anim clips dict (default: a single "idle" frame).
    params: {name: Param} the builder accepts; build() fills in defaults,
    clamps values to their range and records them in model.meta["params"]."""

    def __init__(self, kit, name, builder, variants, tags=(), layout="rts", clips=None, doc="", footprint=None,
                 params=None):
        self.kit, self.name, self.builder = kit, name, builder
        self.params = dict(params or {})
        self.variants = list(variants)
        self.tags = set(tags)
        self.layout = layout
        self._clips = clips
        # a clips function that takes keyword arguments gets the asset's parameters too
        self._clips_take_params = clips is not None and any(
            p.kind in (p.KEYWORD_ONLY, p.VAR_KEYWORD) or p.name in self.params
            for p in inspect.signature(clips).parameters.values())
        self.doc = doc
        self.footprint = footprint

    @property
    def id(self):
        return f"{self.kit}/{self.name}"

    def __repr__(self):
        return f"Asset({self.id!r}, {len(self.variants)} variants)"

    def build(self, variant=None, seed=0, **kwargs):
        variant = variant or self.variants[0]
        if variant not in self.variants:
            raise ValueError(f"unknown variant {variant!r} of {self.id}: use one of {self.variants}")
        _UNDER.way += 1
        try:
            if self.params:
                values = self.values(kwargs)
                model = self.builder(variant, seed, **values)
                model.meta.setdefault("params", values)
            else:
                model = self.builder(variant, seed, **kwargs)
        finally:
            _UNDER.way -= 1
        _tidy(model, self.layout)
        model.meta.setdefault("atlas", self.layout)
        model.meta.setdefault("kit", self.kit)
        model.meta.setdefault("asset", self.name)
        model.meta.setdefault("variant", variant)
        model.meta.setdefault("seed", seed)
        if self.tags:
            model.meta.setdefault("tags", sorted(self.tags))
        return model

    def values(self, kwargs):
        """Every parameter's value: those given, checked, and the defaults."""
        unknown = set(kwargs) - set(self.params)
        if unknown:
            raise ValueError(f"{self.id} has no parameter {sorted(unknown)}: use {sorted(self.params)}")
        return {k: p.check(k, kwargs.get(k, p.default)) for k, p in self.params.items()}

    def clips(self, variant=None, seed=0, **params):
        """Animation clips. Parameters reach clips functions that take them
        (see clips_take_params); the others animate the default build."""
        if self._clips is not None:
            if self._clips_take_params:
                clips = self._clips(variant or self.variants[0], seed, **self.values(params))
            else:
                clips = self._clips(variant or self.variants[0], seed)
            done = {}                       # the frames of a rigid clip share their meshes: tidied once is enough
            for c in clips.values():
                for m in c["models"]:
                    meshes = {id(p.mesh): p.mesh for p in getattr(m, "parts", {}).values()}
                    if not meshes or not c.get("rigid", True) or not meshes.keys() <= done.keys():
                        _tidy(m, self.layout)
                        done.update(meshes)
                    m.meta.setdefault("atlas", self.layout)
            return clips
        return {"idle": {"models": [self.build(variant, seed, **params)], "fps": 1, "loop": True, "rigid": True}}

    @property
    def clips_take_params(self):
        """Whether clips() follows the parameters (or animates the default build)."""
        return self._clips is None or self._clips_take_params


TIDY = True  # set False to skip the anti-flicker pass on builds (quicker, for slow devices)
RETILE = True  # set False to skip the texture-scale pass on builds (see retile.py)


class _Under(threading.local):
    """way: builds under way on this thread. An asset built inside another is retiled with it, as part of the whole."""

    way = 0


_UNDER = _Under()


def _tidy(model, layout=None):
    """Drop repeated triangles and move overlapping coplanar patches apart
    (see audit.resolve), so nothing a kit builds flickers. Then even out the texture
    scale on big faces (see retile.py); it leaves faces that still lie on others whole."""
    if TIDY and hasattr(model, "drop_duplicates"):
        model.drop_duplicates()
        from . import audit
        # a patch moved off one face can land on another: go again, but only
        # once over for the biggest models (a castle, a tower block), for speed
        for _ in range(4 if model.triangle_count() <= 40000 else 1):
            if not audit.resolve(model):
                break
    if RETILE and _UNDER.way == 0 and hasattr(model, "parts"):
        from . import retile
        retile.retile(model, layout)


def register(kit, name, builder, variants, tags=(), layout="rts", clips=None, doc="", footprint=None, params=None):
    asset = Asset(kit, name, builder, variants, tags, layout, clips, doc, footprint, params)
    _ASSETS[asset.id] = asset
    return asset


def _load():
    global _LOADED, _loading
    if _LOADED:
        return
    with _LOADING:                      # (another thread waits until they're all here; this one may ask as it loads)
        if not _LOADED and not _loading:
            _loading = True
            try:
                for k in KIT_MODULES:
                    importlib.import_module(f"procibattle.kits.{k}")
                from . import recipe
                recipe.load_dir()       # recipes/*.json become the "custom" kit
                _LOADED = True
            finally:
                _loading = False


def kits():
    _load()
    return sorted({a.kit for a in _ASSETS.values()})


def assets(kit=None, tags=None, names=None):
    """Registered assets, optionally only those of `kit` (a name or a list), with
    any of `tags`, or named in `names`."""
    _load()
    kit_set = None if kit is None else ({kit} if isinstance(kit, str) else set(kit))
    out = []
    for a in _ASSETS.values():
        if kit_set is not None and a.kit not in kit_set:
            continue
        if tags and not (a.tags & set(tags)):
            continue
        if names and a.name not in names and a.id not in names:
            continue
        out.append(a)
    return sorted(out, key=lambda a: (a.kit, a.name))


def get(asset_id):
    """An asset by "kit/name", or by bare name when only one kit has it."""
    _load()
    if asset_id in _ASSETS:
        return _ASSETS[asset_id]
    matches = [a for a in _ASSETS.values() if a.name == asset_id]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError(f"{asset_id!r} is in several kits: use one of {[a.id for a in matches]}")
    raise ValueError(f"unknown asset {asset_id!r}")


def build(asset_id, variant=None, seed=0, **kwargs):
    return get(asset_id).build(variant, seed, **kwargs)
