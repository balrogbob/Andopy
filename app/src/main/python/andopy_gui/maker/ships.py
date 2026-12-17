"""Ships in maker games (procibattle.shipyard designs, edited with andopy_gui.shipyard): the game's ship
designs, the player's ship, shipyards to refit it or buy another, and blueprints that unlock parts.

game.json's "ships":

    designs     [design, ...]: the game's ships (standard or voxel shipyard designs), each with its own name;
                made and edited in the editor's Ships tab
    player      the name of the design the player starts with ("": no ship until they buy one)
    era         "scifi" or "space": the parts of that era and before can be fitted
    max_tier    1-3: the best part tier a shipyard fits (a shipyard's own max_tier can raise or lower it)
    unlocked    None: every part may be fitted; or a list of part ids and families ("thruster") the player
                starts with; blueprints (a pickup's "part") and scripts unlock more

A shipyard (entity kind "shipyard", USE) offers a refit of the player's ship in the designer, under the game's
rules (the parts they have unlocked, their gold, the ship's class and mode), and sells the designs in its
"sells" ("*": all of them), taking the old ship in part exchange at 60% of its price. While its menu or
the designer is open the game waits.

In a running game, game.ships is the player's Hangar:

    game.ships.ship                 the player's ship (a design dict) or None
    game.ships.unlock("lance")      unlocks a part or a whole family; True if anything was new
    game.ships.set_ship(design)     gives the player a ship
    game.ships.stats()              the ship's numbers (procibattle.shipyard.stats), or None

and scripts can have on_refit(game, design, cost) and on_ship(game, design, price) (a ship bought).
"""

import copy
import json

from andopy_gui import imgui, procgen
from andopy_gui.maker import entities as _entities
from andopy_gui.maker.entities import Behaviour
from andopy_gui.maker import project as _proj

ERAS = _proj.SHIP_ERAS


def _sy():
    from procibattle import shipyard
    return shipyard


def settings(data):
    """A game.json dict's "ships" part, with anything missing filled in (in place)."""
    st = data.setdefault("ships", {})
    for k, v in _proj.SHIPS_DEFAULTS.items():
        st.setdefault(k, copy.deepcopy(v))
    return st


def validate(st):
    """Problems with a "ships" dict (a list of strings)."""
    return _proj.validate_ships(st)


def find(st, name):
    """The design called name, or None."""
    return next((d for d in st.get("designs", []) if d.get("name") == name), None) if name else None


def unique_name(st, name):
    names = {d.get("name") for d in st.get("designs", [])}
    base, k = name, 2
    while name in names:
        name = f"{base} {k}"
        k += 1
    return name


def add_design(st, cls="fighter", mode="standard", name=None, seed=0):
    """A new stock design of a class (standard or voxel), added to the game's designs."""
    sy = _sy()
    d = sy.stock(cls, seed=seed)
    if mode == "voxel":
        d = sy.VoxelShip.from_design(d).design()
    d["name"] = unique_name(st, name or d.get("name") or cls.title())
    st["designs"].append(d)
    return d


def parts(spec):
    """Part ids for a list of part ids and families (None stays None: every part)."""
    if spec is None:
        return None
    sy = _sy()
    out = set()
    for u in spec:
        if u in sy.FAMILIES:
            out |= {pid for pid, p in sy.PARTS.items() if p["family"] == u}
        elif u in sy.PARTS:
            out.add(u)
    return out


def sold(st, yard_props):
    """The designs a shipyard with these props sells."""
    names = list(yard_props.get("sells") or [])
    designs = st.get("designs", [])
    return list(designs) if "*" in names else [d for d in designs if d.get("name") in names]


# --------------------------------------------------------------------------- in a running game

class Hangar:
    """The player's ships in a running maker Game (game.ships): see the module doc."""

    def __init__(self, game):
        self.game = game
        self.st = settings(game.project.data)
        start = find(self.st, self.st.get("player"))
        self.ship = copy.deepcopy(start) if start else None
        self.parts = parts(self.st.get("unlocked"))
        self.yard = None                     # the shipyard whose menu is open
        self.designer = None                 # the refit, while it is open
        self._model = None                   # (design json, procgen.Static) of the ship shown at yards

    @property
    def busy(self):
        """A shipyard's menu or the designer is open (the game waits)."""
        return self.yard is not None or self.designer is not None

    def unlock(self, what):
        """Unlocks a part id or a family for the player; True if anything was new (always False when every
        part is allowed already)."""
        if self.parts is None:
            return False
        new = parts([what]) - self.parts
        self.parts |= new
        return bool(new)

    def set_ship(self, design):
        self.ship = copy.deepcopy(design) if design else None
        self._drop_model()

    def stats(self):
        return _sy().stats(self.ship) if self.ship else None

    def worth(self):
        """What the player's ship fetches in part exchange."""
        sy = _sy()
        return int(sy.price(self.ship) * sy.RESALE) if self.ship else 0

    def price_of(self, design):
        """What buying design costs now: its price less the old ship's worth (negative: they get money)."""
        return int(_sy().price(design)) - self.worth()

    # the menu and the refit
    def open(self, yard):
        self.yard = yard
        self.game.play("ui_open")

    def close(self):
        self.yard = None

    def tier(self):
        t = int((self.yard.props.get("max_tier") if self.yard is not None else 0) or 0)
        return t if t in (1, 2, 3) else int(self.st.get("max_tier", 2) or 2)

    def refit(self):
        """Opens the designer on the player's ship under the game's rules."""
        from andopy_gui import shipyard
        if self.ship is None:
            self.game.say("You have no ship to refit.")
            return None
        rules = shipyard.Rules.game(base=self.ship, credits=self.game.player.gold, unlocked=self.parts,
                                    era=self.st.get("era", "scifi"), max_tier=self.tier())
        title = self.yard.name if self.yard is not None else "Shipyard"
        self.designer = shipyard.Designer(self.game.view, self.game.ui, self.ship, rules, self._refitted, title)
        return self.designer

    def _refitted(self, design, cost):
        self.designer = None
        if design is None:
            return
        p = self.game.player
        p.gold = max(0, p.gold - int(cost))
        self.set_ship(design)
        self.game.say(f"{design.get('name', 'Your ship')} is refitted." if cost >= 0 else
                      f"{design.get('name', 'Your ship')} is refitted: you get {-int(cost)} gold back.")
        self.game.play("coin")
        self.game.scripts.call("on_refit", self.game, self.ship, int(cost))

    def buy(self, design):
        """Buys a design (part-exchanging the old ship); False if the player can't afford it."""
        p, price = self.game.player, self.price_of(design)
        if price > p.gold:
            self.game.say("You can't afford that ship.")
            self.game.play("ui_error")
            return False
        p.gold -= price
        self.set_ship(design)
        self.game.say(f"You buy the {design.get('name', 'ship')}.")
        self.game.play("coin")
        self.game.scripts.call("on_ship", self.game, self.ship, price)
        return True

    def frame(self, f):
        """A frame of the refit designer (the game waits behind it)."""
        if self.designer is not None and not self.designer.frame(f):
            self.designer = None
        return True

    def window(self, f):
        """The open shipyard's menu."""
        y = self.yard
        if y is None:
            return
        if not y.alive or self.game.player.distance(y) > y.reach + 1.5:
            self.close()
            return
        g, p = self.game, self.game.player
        g._centred(f, f"{y.name}##yard", 440)
        imgui.text(f"You have {p.gold} gold.")
        if self.ship is not None:
            imgui.text_wrapped(f"Your ship: {self.ship.get('name', 'ship')} ({self.ship['class']}, "
                               f"{self.ship.get('mode', 'standard')}), worth {self.worth()} in part exchange")
        else:
            imgui.text_disabled("You have no ship.")
        if y.props.get("refit", True) and self.ship is not None:
            if imgui.button("Refit your ship", (-1, 0)):
                self.refit()
        mine = self.ship.get("name") if self.ship is not None else None
        designs = [d for d in sold(self.st, y.props) if d.get("name") != mine]   # not the one they fly
        if designs:
            imgui.separator_text("Ships for sale")
            for k, d in enumerate(designs):
                price = self.price_of(d)
                pay = f"{price} gold" if price >= 0 else f"you get {-price} gold"
                if imgui.button(f"{d.get('name', 'Ship')} ({d['class']})  {pay}##buy{k}", (-1, 0)):
                    self.buy(d)
                if imgui.is_item_hovered():
                    s = _sy().stats(d)
                    imgui.set_tooltip(f"hull {s['hull']:.0f}  shield {s['shield']:.0f}  speed {s['speed']:.0f}  "
                                      f"damage/s {s['dps']:.0f}  cargo {s['cargo']:.0f}")
        if imgui.button("Leave", (-1, 0)):
            self.close()
        imgui.end()

    # the ship shown at a shipyard
    def model(self):
        if self.ship is None:
            return None
        key = json.dumps(self.ship, sort_keys=True)
        if self._model is None or self._model[0] != key:
            self._drop_model()
            self._model = (key, procgen.Static(_sy().build(self.ship)))
        return self._model[1]

    def _drop_model(self):
        if self._model is not None:
            for _, mesh in self._model[1].meshes:
                mesh.delete()
            self._model = None


class Shipyard(Behaviour):
    """A shipyard (USE): its menu refits the player's ship and sells the game's designs. With props
    "dock" true it shows the player's ship (else its own model)."""
    kind = "shipyard"
    reach = 3.0

    def use(self, by):
        if by is self.game.player:
            self.game.ships.open(self)

    def draw(self, r):
        ships = getattr(self.game, "ships", None)
        model = ships.model() if ships is not None and self.props.get("dock") else None
        if model is None:
            super().draw(r)
        elif self.visible:
            model.draw(r, self.matrix())


KINDS = {"shipyard": Shipyard}
_entities.KINDS.update(KINDS)
