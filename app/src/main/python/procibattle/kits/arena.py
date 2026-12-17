"""Interior battlefields for RTS games (procibattle.arena): one storey, no roof,
halls, corridors, choke points, platforms and ramps, a base and resources for
each of 2 to 4 players, laid out with rotational symmetry. The variant is the
look: bunker (concrete, hazard stripes, strip lights), foundry (rusted steel),
ruins (stone and brick) or cavern (rock and dirt). meta["arena"] is the map
(starts, resources, chokes, halls, platforms, ramps, props) and meta["spots"]
has start, resource and choke points; arena.generate(...) with the same
players, seed and style gives the grids and the pathfinding for a game.
"""

from .. import arena as A
from ..registry import Param, register


def interior(variant="bunker", seed=0, players=2, size=0, furnished=True):
    a = A.generate(players, seed, variant, size or None)
    m = a.model(furnished, name=f"arena_interior_{variant}_{players}p_{seed}")
    m.meta["variant"] = variant
    return m


register("arena", "interior", interior, list(A.STYLES), ("arena", "rts", "level", "interior"), "rts",
         params={"players": Param(2, 2, 4, "players (2 to 4), each with a base hall"),
                 "size": Param(0, 0, 400, "the side in metres (0: 160 for two players, 208 for three or four)"),
                 "furnished": Param(True, doc="props and resource deposits")})
