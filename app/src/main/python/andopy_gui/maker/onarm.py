"""What a made game has on the player's arm in a headset (andopy_gui.wrist): health, what's to be done and a radar, by
itself; and a menu there, if the project has a wrist.menu beside its game.json (andopy_gui.wristmenu has how that's
written, and the editor's Game tab makes one). On a screen the same menu opens with Y, or its button (Backspace in a
space game).

A menu's buttons do what DOES has, or any function of the game's scripts:

    Drink something -> drink ale                # def drink(game, what): ...
    <- supplies                                 # def supplies(game): return [("Rope", None), ("Eat", eat)]

and its values are gold, health, ammo, level, foes, or else the game's flags: "Torch = torch" is game.flags["torch"].
"""
import math

import numpy as np

from andopy_gui import hud, vr, wrist, wristmenu

__all__ = ["FILE", "DOES", "FILLS", "VALUES", "read", "Arm", "SpaceArm"]

FILE = "wrist.menu"
KEY, SPACE_KEY = "y", "backspace"                        # on a keyboard
DOES = {"save": "saves the game", "bag": "opens the bag", "map": "shows the map", "say": "says the words after it"}
FILLS = {"weapons": "the bag's, to have in the hand", "goals": "what's to be done", "keys": "the keys you have"}
VALUES = ("gold", "health", "max_health", "ammo", "level", "foes")
SPACE_DOES = {"save": "saves the game", "open": "a page of the game's menu: open Pack", "heal": "a medkit",
              "say": "says the words after it"}
SPACE_FILLS = {"goals": "what's to be done", "pack": "what you carry"}
SPACE_VALUES = ("money", "place", "ship", "goal")
RED, GREEN, BLUE, GOLD = (214, 62, 52), (110, 220, 150), (96, 180, 255), (255, 196, 84)


def read(project):
    """The project's wrist menu, or None if it hasn't one."""
    try:
        with open(project.path(FILE), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def looking(stage):
    """Where the player's looking, in the game's world: (ahead, right), level."""
    d = -(stage.world.origin[:3, :3] @ stage.head.R)[:, 2]
    n = math.hypot(d[0], d[2]) or 1.0
    return np.array([d[0] / n, 0.0, d[2] / n]), np.array([-d[2] / n, 0.0, d[0] / n])


def radar(dl, box, things, reach):
    """things: [(how far right, how far ahead, a colour, how large)]."""
    x0, y0, x1, y1 = box
    r = min(x1 - x0, y1 - y0) / 2 - 3
    hud.radar(dl, ((x0 + x1) / 2, (y0 + y1) / 2), r, 0.0, (0.0, 0.0),
              [{"pos": (a, b), "colour": c, "size": s} for a, b, c, s in things], reach)


class _Values:
    """A game's, by name; what isn't one of its own is a flag."""

    def __init__(self, own, flags):
        self.__dict__.update(_own=own, _flags=flags)

    def __getattr__(self, name):
        return self._own[name]() if name in self._own else self._flags.get(name, False)

    def __setattr__(self, name, value):
        if name in self._own:
            raise ValueError(f"{name} is only to be read: use another name")
        self._flags[name] = value


class _Named(dict):
    """The game's own by name, and then the functions in its scripts."""

    def __init__(self, own, game, bare=False):
        super().__init__(own)
        self.game, self.bare = game, bare

    def _script(self, name):
        for mod in self.game.scripts.modules.values():
            fn = getattr(mod, name, None)
            if callable(fn) and not isinstance(fn, type) and getattr(fn, "__module__", "") == mod.__name__:
                return lambda *a: fn(self.game, *a)
        return None

    def __contains__(self, name):
        return super().__contains__(name) or self._script(name) is not None

    def get(self, name, other=None):
        return super().get(name) or self._script(name) or other

    def __getitem__(self, name):
        got = self.get(name)
        if got is None:
            raise KeyError(name)
        return got


class Arm:
    """What a runtime.Game has there."""

    def __init__(self, game):
        self.game, self.wrist, self.said = game, wrist.of(game.view), ""
        self.wrist.menu, self.wrist.open = None, False
        text = read(game.project)
        if text is not None:
            self.wrist.menu = self.menu(text)

    def own(self):
        """(does, fills, values) of the game's own."""
        g = self.game
        p = lambda: g.player                             # noqa: E731  (another play has another)
        return ({"save": self._save, "bag": self._bag, "map": self._map, "say": g.say},
                {"weapons": self._weapons, "goals": lambda: [(t, None) for t in self.goals()] or [("Nothing", None)],
                 "keys": lambda: [(g.key_name(k), None) for k in sorted(p().keys)] or [("None", None)]},
                _Values({"gold": lambda: p().gold, "health": lambda: max(0, int(p().health)), "ammo": lambda: p().ammo,
                         "max_health": lambda: int(p().max_health), "level": lambda: g.spec["name"],
                         "foes": lambda: len(self._foes())}, g.flags))

    def menu(self, text):
        g = self.game
        does, fills, values = self.own()
        try:
            m = wristmenu.Menu(text, _Named(does, g), values, _Named(fills, g), title="Menu")
        except wristmenu.Wrong as e:
            g.scripts.errors.append(f"{FILE}, {e}")
            return None
        g.scripts.errors += [f"{FILE}, line {n}: {why}" for n, why in m.missing()]
        return m

    # ------------------------------------------------------------------ what a menu's lines do
    def _save(self):
        g = self.game
        if g.saved.slot is None:
            g.say("This game isn't saved.")
        else:
            g.saved.save()
            g.say("Saved.")

    def _bag(self):
        self.game.bag_open = True
        self.wrist.toggle(False)

    def _map(self):
        m = self.game.map2d
        if m.available():
            m.set(True)
            self.wrist.toggle(False)
        else:
            self.game.say("There's no map of this.")

    def _weapons(self):
        from andopy_gui.maker import loot
        g, p = self.game, self.game.player
        rows = [("In hand: " + p.weapon["name"], None)] if p.weapon is not None else []
        rows += [(w["name"], lambda w=w: loot.equip(g, w)) for w in p.bag]
        return rows or [("Nothing", None)]

    # ------------------------------------------------------------------ what's on the display
    def goals(self):
        g, goal = self.game, self.game.spec["goal"]
        if goal == "objectives":
            out = [{"slay": f"Slay {o.get('target', 'the boss')}",
                    "retrieve": f"Find the {(o.get('item') or {}).get('name', 'relic')}",
                    "rescue": f"Free {o.get('name', 'the prisoner')}", "reach": "Get out"}.get(o["kind"], o["kind"])
                   for o in g.objectives if not o["done"] and (o["kind"] != "reach" or g.objectives_done())]
            return out
        return {"exit": ["Find the way out"], "all_foes": [f"{len(self._foes())} foes left"]}.get(goal, [])

    def _foes(self):
        return [e for e in self.game.entities if e.alive and e.kind == "enemy"]

    def _map_of(self, stage):
        g = self.game
        ahead, right = looking(stage)
        out, me = [], np.asarray(g.player.pos, float)
        for e in g.entities:
            c = {"enemy": RED, "exit": GREEN, "npc": BLUE, "chest": GOLD, "pickup": GOLD}.get(e.kind)
            if c is None or not e.alive:
                continue
            d = np.asarray(e.pos, float) - me
            if abs(d[1]) < 2.6 and (e.kind in ("enemy", "exit") or math.hypot(d[0], d[2]) < 30.0):
                out.append((float(d @ right), float(d @ ahead), c, 6.0 if e.kind == "exit" else 5.0))
        return out

    def frame(self, playing):
        """Each frame, before the game's words are drawn."""
        g, w = self.game, self.wrist
        if not playing:
            w.toggle(False)
            return
        if w.menu is not None and g.keys.tap(KEY):
            w.toggle()
        stage = vr.stage(g.view)
        if stage is None:
            return
        if g.msg_t > 0 and g.msg != self.said:
            w.say(g.msg)
        self.said = g.msg if g.msg_t > 0 else ""
        p, bars = g.player, []
        bars.append(("Health", p.health / max(1.0, p.max_health), RED))
        if p.ward is not None and p.ward.up:
            bars.append(("Ward", p.ward.value / max(1.0, p.ward.capacity), BLUE))
        air = g.climate or g.block_ice
        if air is not None and air.hazards:
            bars.append(("Warmth", p.warmth / 100.0, (255, 150, 60)))
        lines = self.goals()[:2]
        gun = p.weapon
        if gun is not None and gun["role"] != "melee":
            lines.insert(0, "Reloading" if p.reload_t > 0 else f"{p.ammo} / {gun['stats']['magazine']}")
        w.show(bars, lines, lambda dl, box: radar(dl, box, self._map_of(stage), 30.0))


class SpaceArm:
    """What a cosmos_game.Voyage has there. Its menu is Voyage.wrist_menu, a text."""

    def __init__(self, game):
        self.game, self.wrist, self.said, self.flags, self.text = game, wrist.of(game.gl), "", {}, None

    def _menu(self):
        """(It may be given one at any time.)"""
        g, text = self.game, self.game.wrist_menu
        if text == self.text:
            return
        self.text, self.wrist.menu = text, None
        if not text:
            return
        does = {"save": g.save, "open": self._open, "heal": g.heal, "say": g.say, **g.wrist_does}
        fills = {"goals": lambda: [(t, None) for t in self.goals()] or [("Nothing", None)], "pack": self._pack,
                 **g.wrist_fills}
        scripts = getattr(getattr(g, "game", None), "scripts", None)       # (a made game's)
        if scripts is not None:
            does, fills = _Named(does, g.game), _Named(fills, g.game)
        values = _Values({"money": lambda: int(g.u.you.money), "place": g.where, "ship": lambda: g.u.ship.name,
                          "goal": lambda: g.goal}, self.flags)
        self.wrist.menu = wristmenu.Menu(text, does, values, fills, title="Menu")
        for n, why in self.wrist.menu.missing():
            print(f"{FILE}, line {n}: {why}")

    def _open(self, page="Log"):
        self.wrist.toggle(False)
        self.game.open(page)

    def _pack(self):
        from procibattle import outland as O
        return [(f"{O.ITEMS[k][0]}  {n}", None) for k, n in sorted(self.game.u.you.pack.items())
                if n and k in O.ITEMS] or [("Nothing", None)]

    def goals(self):
        g = self.game
        j = g.tale.job(g.u) or (g.u.you.jobs[0] if g.u.you.jobs else None)
        return [t for t in (g.goal, j["title"] if j else "") if t]

    def _around(self, stage):
        """(what's near, how far that goes): on the ground, by where you look; in a ship, by her bow."""
        from andopy_gui.maker.cosmos_radar import COLOURS
        from procibattle import deepspace as ds
        g, out = self.game, []
        if g.mode == "fly":
            near = g.sc.radar_reach()
            for c in g.contacts:
                x, _, z = ds.qback(g.sc.ship.q, c.at)
                out.append((x, -z, COLOURS[c.stand], 5.0 if c.what == "ship" else 3.5))
            return out, near
        if g.mode == "foot" and g.land is not None and g.pic.on is not None:
            ahead, right = looking(stage)
            T, eye, _ = g.pic.on
            for kind, _, p, far in g.land.markers()[:12]:
                q = T[:3, :3] @ (np.asarray(p, float) - eye)
                c = {"job": GOLD, "town": BLUE, "ship": GREEN, "mech": GREEN, "skiff": GREEN}.get(kind, (180, 190, 200))
                out.append((float(q @ right), float(q @ ahead), c, 5.0))
            return out, 400.0
        return None, 0.0

    def frame(self):
        g, w = self.game, self.wrist
        self._menu()
        if g.state != "play" or g.u is None or g.trip is not None:
            w.toggle(False)
            return
        if w.menu is not None and g.ctl.tap(SPACE_KEY):
            w.toggle()
        stage = vr.stage(g.gl)
        if stage is None:
            return
        if g.msg_t > 0 and g.msg != self.said:
            w.say(g.msg)
        self.said = g.msg if g.msg_t > 0 else ""
        if g.mode == "fly":
            sc = g.sc
            bars = [("Shield", sc.shield, BLUE), ("Hull", sc.hull, GREEN)]
        else:
            bars = g.body_bars()
        things, reach = self._around(stage)
        w.show(bars, self.goals()[:2], None if things is None else lambda dl, box: radar(dl, box, things, reach))
