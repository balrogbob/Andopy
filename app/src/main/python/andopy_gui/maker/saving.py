"""Saved games for the maker's first-person, third-person and commander games (runtime.Game).

A game saves itself as each level starts, every half minute of play, when a level is cleared and when its
window closes; its title screen then offers Continue. Winning clears the save, and so does a new game's first
save. A game played from the editor never saves, nor one whose data has "saves": false.

Kept: the level, the player (health, gold, keys, items, weapons, skills, pack, place), the game's flags, the
player's ship and blueprints, objectives met, doors, every thing in the level (matched by id: what a script
spawned is made again, what's gone stays gone), the factory with its carts and what's on its belts, and the
blocks dug out of a block world. Not kept: shots in flight, talk, weather as it lay.

A level edited since the save starts afresh, with the player as they were.

A script's own classes need nothing: a thing's plain attributes (numbers, text, lists, dicts, arrays) are kept.
For what a script holds elsewhere, two hooks:

    def on_save(game):          # returns plain data
        return {"wave": WAVE}

    def on_load(game, data):    # after everything else is back
        global WAVE
        WAVE = data["wave"]
"""

import hashlib
import os

import numpy as np

from andopy_gui import saves

PLAYER_SKIP = ("game", "spec", "ward", "job", "skills", "pack", "hurt_t")
THING_SKIP = ("game", "spec", "mover", "piece", "cart", "target", "info", "id", "kind", "_said", "_inside", "flash")
VIEW = ("target", "dist", "yaw", "pitch", "cam_yaw", "cam_pitch", "income_t")   # a mode's camera and purse


def slot_for(project):
    """The project's save slot, or None (it says no saves, or it was never kept in a folder)."""
    if not project.folder or not project.data.get("saves", True):
        return None
    return saves.Slot(_name(project))


def _name(project):
    from andopy_gui.maker.project import slug
    where = hashlib.sha1(os.path.realpath(project.folder).encode()).hexdigest()[:8]
    return f"{slug(project.title) or 'game'}-{where}"


def awards_for(project, editor=False):
    """The project's achievements ("awards" in its data). They stay when its save goes; the editor's plays and
    a project without a folder only announce them."""
    from andopy_gui import awards
    specs = project.data.get("awards") or []
    for problem in awards.problems(specs):      # (a broken one is left out, not the game)
        print(f"{project.title}: {problem}")
    good, seen = [], set()
    for s in specs if isinstance(specs, list) else []:
        if not awards.problems([s]) and s["id"] not in seen:
            seen.add(s["id"])
            good.append(s)
    return awards.Rules(_name(project) if project.folder else "game", good, keep=bool(project.folder) and not editor)


def script_state(scripts, game):
    """What the scripts' on_save hooks return, by file."""
    out = {}
    for name, mod in scripts.modules.items():
        got = scripts.call_one(name, "on_save", game) if callable(getattr(mod, "on_save", None)) else None
        if got is not None:
            out[name] = got
    return saves.plain(out)


def scripts_loaded(scripts, game, state):
    for name, data in (state or {}).items():
        if name in scripts.modules and callable(getattr(scripts.modules[name], "on_load", None)):
            scripts.call_one(name, "on_load", game, data)


# --------------------------------------------------------------------------- writing

def capture(game, index=None):
    """The game as plain data; index: a level to start instead of the state of this one."""
    from andopy_gui.maker import world
    p = game.player
    out = {"index": game.index if index is None else index, "player": saves.plain(vars(p), PLAYER_SKIP),
           "flags": saves.plain(game.flags), "team": game.player_team,
           "ship": game.ships.ship, "parts": game.ships.parts, "scripts": script_state(game.scripts, game)}
    if hasattr(p, "pack"):
        out["skills"] = dict(p.skills.xp)
        out["pack"] = {"capacity": p.pack.capacity, "items": dict(p.pack.items)}
    if index is not None or game.level is None:
        if p.health <= 0:                  # killed: up again as the level starts
            out["player"]["health"] = p.max_health
        return out
    out["key"] = world.level_key(game.spec)
    out["level"] = {
        "time": game.time, "key_names": saves.plain(game.key_names),
        "view": saves.plain({k: getattr(game.mode, k) for k in VIEW if hasattr(game.mode, k)}),
        "met": [bool(o["done"]) for o in game.objectives],
        "movers": [[it["open"], it["target"], it["locked"]] for it in game.level.movers.items],
        "things": [{"id": e.id, "kind": e.kind, "name": e.spec.get("name", ""), "spec": _spec(e),
                    "state": saves.plain(vars(e), THING_SKIP)} for e in game.entities],
        "works": _works(game), "dug": _dug(game.level)}
    return out


def _spec(e):
    return saves.plain(e.spec)


def _works(game):
    w = game.works
    if w is None or not w.factory.pieces:
        return None
    index = {id(e): k for k, e in enumerate(game.entities)}
    carts = {id(e.cart): index[id(e)] for e in game.entities if getattr(e, "cart", None) is not None}
    d = w.factory.to_dict()
    for piece, e in zip(w.factory.pieces, d["pieces"]):
        e["thing"] = index.get(id(w.machines.get(piece)))
        e["y"] = float(w.heights.get((piece.x, piece.z), game.player.pos[1]))
    for cart, e in zip(w.factory.carts, d["carts"]):
        e["thing"] = carts.get(id(cart))
    del d["deposits"]
    return d


def _dug(level):
    """The blocks that differ from the level as built: (cells, ids, meta), or None."""
    kept = getattr(level, "_pristine", None)
    if kept is None:
        return None
    w = level.voxels
    at = np.nonzero((w.ids != kept[0]) | (w.meta != kept[1]))
    return np.stack(at, axis=1).astype(np.int16), w.ids[at].copy(), w.meta[at].copy()


# --------------------------------------------------------------------------- reading

def restore(game, d):
    """Lays a capture() over the game, which has just entered its level."""
    from andopy_gui.maker import world
    from procibattle import work as W
    p = game.player
    where = p.pos, p.yaw, p.pitch
    vars(p).update(d["player"])
    p.alive = True
    if "pack" in d:
        p.skills = W.Skills(d["skills"])
        p.pack = W.Inventory(d["pack"]["capacity"])
        p.pack.items = dict(d["pack"]["items"])
    game.flags.clear()
    game.flags.update(d["flags"])
    game.player_team = d["team"]
    game.ships.set_ship(d["ship"])
    game.ships.parts = d["parts"]
    if p.weapon is not None:
        game._safe(game.mode.weapon_changed)
    lv = d.get("level")
    if lv is not None and d.get("key") == world.level_key(game.spec):
        _level(game, lv)
    else:                                  # a level not begun, or changed since: from its start
        p.pos, p.yaw, p.pitch = where
    game.talking = game.shop = None
    game.state = "play"
    scripts_loaded(game.scripts, game, d.get("scripts"))


def _level(game, lv):
    game.time = lv["time"]
    game.key_names.update(lv["key_names"])
    if lv["dug"] is not None and hasattr(game.level, "voxels"):
        _dig(game, *lv["dug"])
    if game.works is not None:             # taken up, to be laid as it was
        for piece in list(game.works.factory.pieces):
            game.works.remove(piece.x, piece.z)
    things = _things(game, lv["things"])
    if lv["works"] is not None and game.works is not None:
        _lay(game.works, lv["works"], things)
    for o, met in zip(game.objectives, lv["met"]):
        o["done"] = met
    for it, (is_open, target, locked) in zip(game.level.movers.items, lv["movers"]):
        it["open"], it["target"], it["locked"] = is_open, target, locked
    vars(game.mode).update(lv["view"])


def _things(game, saved):
    """Puts the level's things as they were; returns them in the saved order."""
    fresh = {}
    for e in game.entities:
        fresh.setdefault((e.id, e.kind, e.spec.get("name", ""), e.spec.get("script", "")), []).append(e)
    out, unmatched = [], []
    for s in saved:
        same = fresh.get((s["id"], s["kind"], s["name"], s["spec"].get("script", "")))
        if same:
            e = same.pop(0)
        else:                              # spawned in play: made again
            spec = dict(s["spec"])
            spec["pos"], spec["anchor"] = [float(v) for v in s["state"].get("pos", spec["pos"])], ""
            e = game._make(spec)
            if e.kind not in ("machine", "cart", "belt", "rail"):      # those start as they're laid
                game._safe(e.start)
        out.append(e)
    for left in fresh.values():            # there at the start, but not in the save
        unmatched += left
    for e in unmatched:
        e.remove()
    for e, s in zip(out, saved):
        vars(e).update(s["state"])
    game.entities = out + [e for e in game.entities if e not in out and any(o.get("entity") is e
                                                                            for o in game.objectives)]
    return out


def _lay(works, d, things):
    """The factory's pieces, carts and what's on them, onto a cleared grid."""
    def thing(e):
        return things[e["thing"]] if e.get("thing") is not None else None
    laid = []
    for e in d["pieces"]:
        p = works.place(e["kind"], e["x"], e["z"], e["dir"], y=e.get("y"), entity=thing(e), recipe=e["recipe"])
        if p is not None:
            laid.append((p, e))
    for p, e in laid:                      # once they're all down: a belt's items need its neighbours
        p.items = [list(it) for it in e["items"]]
        p.inbox, p.outbox, p.store, p.switch = dict(e["inbox"]), list(e["outbox"]), dict(e["store"]), e["switch"]
    for e in d["carts"]:
        ent = works.add_cart(e["x"], e["z"], e["d_in"], e["auto"], entity=thing(e))
        if ent is not None:
            ent.cart.from_dict(e)
            ent.attach(ent.cart)
    works.factory.made = dict(d["made"])


def _dig(game, cells, ids, meta):
    level = game.level
    w = level.voxels
    if getattr(level, "_pristine", None) is None:
        level._pristine = (w.ids.copy(), w.meta.copy())
    at = tuple(cells.astype(np.int64).T)
    w.ids[at], w.meta[at] = ids, meta
    w.touched()
    columns = {(int(x), int(z)) for x, z in cells[:, :2]}
    if game.digging is not None:
        game.digging.changed(columns)
    else:
        level.blocks_changed()


# --------------------------------------------------------------------------- the game's side

class Keeper:
    """A running game's saves (runtime.Game.saved): slot (None: it doesn't save), and pending, a capture to
    lay over the level being loaded."""

    def __init__(self, game):
        self.game = game
        self.slot = None if game.editor else slot_for(game.project)
        self.auto = saves.Auto()
        self.pending = None

    def save(self, index=None):
        """Saves the game now (index: as about to start that level). True if it was written."""
        g = self.game
        if self.slot is None or index is None and (g.state != "play" or not g.player.alive):
            return False
        d = capture(g, index)
        self.auto.t = 0.0
        return self.slot.write(d, g.project.levels[d["index"]]["name"])

    def step(self, dt):
        if self.slot is not None and self.auto.due(dt):
            self.save()

    def load(self):
        """Continues the saved game. False if it can't be read or its level is gone."""
        d = self.slot.read() if self.slot is not None else None
        try:
            if d is None or not 0 <= d["index"] < len(self.game.project.levels):
                return False
        except (KeyError, TypeError):
            return False
        self.pending = d
        self.game.start_level(d["index"])
        return True

    def entered(self):
        """The level is ready: what was saved goes over it, or a fresh start is saved."""
        d, self.pending = self.pending, None
        if d is not None:
            restore(self.game, d)
        else:
            self.save()

    def over(self):
        if self.slot is not None:
            self.slot.clear()
