"""Region kit: one chunk (128 m square) of a generated region as an asset, for
browsing regions in the GUI and the kit exporters. One asset per era, each in
its era's atlas (region/modern: urban, region/western and region/medieval:
rustic, region/cyber: neon); the variant is the terrain style. Needs numpy.

    m = registry.build("region/medieval", "coast", 3)              # the main town's chunk
    m = registry.build("region/modern", "temperate", 0, chunk_x=4, chunk_z=9, size=256)

The chunk is the region's ground with everything standing on it, built into
one prefab (other atlases retargeted); meta["region"] has the region's name,
the chunk and the settlements in it. For whole regions, maps and engine-ready
folders use procibattle.region directly.
"""

from functools import lru_cache

from .. import region as R
from ..registry import Param, register


@lru_cache(maxsize=4)
def _region(era, style, seed, size, density, decay):
    return R.generate(style, era, seed, size=size, density=density, decay=decay)


def _chunk_builder(era):
    def build(variant="temperate", seed=0, size=128, chunk_x=-1, chunk_z=-1, density=1.0, decay=0.0, nature=True):
        r = _region(era, variant, seed, int(size), float(density), float(decay))
        n = r.size // R.CHUNK
        if chunk_x < 0 or chunk_z < 0:
            towns = sorted(r.settlements, key=lambda s: -R.KINDS.index(s.kind))
            c = towns[0].centre if towns else (r.size // 2, r.size // 2)
            ci, cj = c[0] // R.CHUNK, c[1] // R.CHUNK
        else:
            ci, cj = min(int(chunk_x), n - 1), min(int(chunk_z), n - 1)
        m = R.Region.chunk_model(r, ci, cj, nature=nature)
        a0, b0 = ci * R.CHUNK, cj * R.CHUNK
        here = [s.name for s in r.settlements
                if s.rect[0] < a0 + R.CHUNK and s.rect[2] > a0 and s.rect[1] < b0 + R.CHUNK and s.rect[3] > b0]
        m.meta["region"] = {"name": r.name, "style": variant, "era": era, "seed": seed, "size": r.size,
                            "chunk": [ci, cj], "chunks": n, "at": list(r.at), "settlements": here}
        return m
    return build


PARAMS = {
    "size": Param(128, 64, 512, "region cells across (8 m each; a multiple of 16)"),
    "chunk_x": Param(-1, -1, 31, "chunk column (-1: the chunk at the biggest settlement)"),
    "chunk_z": Param(-1, -1, 31, "chunk row"),
    "density": Param(1.0, 0.0, 3.0, "how many settlements"),
    "decay": Param(0.0, 0.0, 1.0, "abandoned landmarks"),
    "nature": Param(True, doc="trees, bushes and rocks"),
}
for _era in R.ERAS:
    register("region", _era, _chunk_builder(_era), list(R.STYLES), ("region", "terrain", "prefab", _era),
             R.LAYOUTS[_era], params=PARAMS)
