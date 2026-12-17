"""Shipyard kit: procibattle.shipyard's designs as assets (the "alien" atlas).

    m = registry.build("shipyard/ship", "frigate", 1, style="sleek", tier=2)            # a stock design, Mk II
    m = registry.build("shipyard/ship", "fighter", 1, mode="voxel")                      # its voxel hull
    m = registry.build("shipyard/part", "afterburner", 0, size="M", tier=3)              # one part, for a picker

meta["ship"]["design"] is the design (JSON) the model was built from: start a
designer from it. meta["slots"] (standard) has each slot's position and type.
"""

from .. import fleet
from .. import shipyard as sy
from ..registry import Param, register
from . import houses as H
from .fleet import PARAMS as LOOK, _look

LAYOUT = sy.LAYOUT
SHIP_PARAMS = dict(LOOK, tier=Param(1, 1, 3, doc="the parts' tier (Mk I to Mk III)"),
                   mode=Param("standard", doc="slots and parts, or a voxel hull", choices=["standard", "voxel"]))
PART_PARAMS = dict(LOOK, size=Param("S", doc="the part's size", choices=list(sy.SIZES)),
                   tier=Param(1, 1, 3, doc="Mk I to Mk III"))


def ship(variant="frigate", seed=0, style="plated", trim="armour_red", glow="auto", tier=1, mode="standard"):
    """A class's stock design (its fleet loadout) with parts of a tier, built standard or as voxels."""
    look = _look(style, trim, glow)
    if mode == "voxel":
        return sy.VoxelShip.stock(variant, seed=seed, tier=tier, **look).model()
    return sy.build(sy.stock(variant, seed=seed, tier=tier, **look))


def part(variant="thruster", seed=0, style="plated", trim="armour_red", glow="auto", size="S", tier=1):
    """One ship part (shipyard.FAMILIES) of a size and tier: L only parts are built at the smallest size they have."""
    sizes = sy.FAMILIES[variant].get("sizes", sy.SIZES)
    if size not in sizes:
        size = sizes[0]
    return sy.part_model(sy.part_id(variant, size, tier), **_look(style, trim, glow))


register("shipyard", "ship", ship, fleet.SHIP_CLASSES, ("space", "vehicle", "ship", "design"), LAYOUT,
         clips=lambda variant, seed=0, **p: H.idle(lambda: ship(variant, seed, **p)), params=SHIP_PARAMS,
         doc="designable ships: each class's hull with its stock parts, standard (slots) or voxel")
register("shipyard", "part", part, sy.FAMILY_NAMES, ("space", "ship", "part", "icon"), LAYOUT,
         clips=lambda variant, seed=0, **p: H.idle(lambda: part(variant, seed, **p)), params=PART_PARAMS,
         doc="ship parts for a designer: guns, turrets, engines, reactors, shields, armour, utility, cargo, wings")
