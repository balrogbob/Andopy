"""Fleet kit: the ships and orbitals of procibattle.fleet as assets (the
"alien" atlas). A race's look is a style; a faction's colours are a trim
and a glow:

    m = registry.build("fleet/ship", "cruiser", 3, style="grown")
    m = registry.build("fleet/orbital", "habitat", 1, style="sleek", trim="gold", glow="energy_violet")

Orbitals with a turning ring (station, habitat; a colony ship's hab ring)
have a looping clip `spin` (one turn); meta["spin"] says how fast it
turns in game. fleet.faction() gives model refs with the params filled in.
"""

from .. import assembly as asm
from .. import fleet
from ..registry import Param, register
from . import houses as H

LAYOUT = fleet.LAYOUT
PARAMS = {
    "style": Param("plated", doc="the race's way of building (fleet.STYLES)", choices=fleet.STYLE_NAMES),
    "trim": Param("armour_red", doc="the faction's colour band", choices=["none"] + fleet.TRIMS),
    "glow": Param("auto", doc="drives and lights (auto: the style's)", choices=["auto"] + fleet.GLOWS),
}


def _look(style, trim, glow):
    return {"style": style, "trim": None if trim == "none" else trim, "glow": None if glow == "auto" else glow}


def ship(variant="frigate", seed=0, style="plated", trim="armour_red", glow="auto"):
    """A ship of a class (fleet.SHIPS) in a race's style."""
    return fleet.ship(variant, seed, **_look(style, trim, glow))


def orbital(variant="station", seed=0, style="plated", trim="armour_red", glow="auto"):
    """A structure in orbit (fleet.ORBITALS) in a race's style."""
    return fleet.orbital(variant, seed, **_look(style, trim, glow))


def _clips(build):
    def clips(variant, seed=0, **params):
        m = build(variant, seed, **params)
        if m.meta.get("joints"):
            return asm.joint_clips(lambda: build(variant, seed, **params), 12, 6, "spin")
        return H.idle(lambda: m)
    return clips


register("fleet", "ship", ship, fleet.SHIP_CLASSES, ("space", "vehicle", "ship"), LAYOUT, clips=_clips(ship),
         params=PARAMS, doc="race spaceships: fighters to carriers and colony ships, in five styles")
register("fleet", "orbital", orbital, fleet.ORBITALS, ("space", "structure", "orbital"), LAYOUT,
         clips=_clips(orbital), params=PARAMS,
         doc="stations, habitats, factories, shipyards, solar farms, defence platforms, depots, outposts")
