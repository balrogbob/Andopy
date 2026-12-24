"""Region kit: one chunk (128 m square) of a generated region as an asset, for
browsing regions in the GUI and the kit exporters. One asset per era (modern,
western, medieval, cyber, norse, classical, eastern, bazaar, steampunk,
gothic, wasteland, jungle), each in its era's atlas (region.LAYOUTS); the variant is the terrain style. region/alien
is a chunk of an intelligent race's land (the variant is the race; params
era, style, world), its town built their way, in the alien atlas. Needs numpy.

    m = registry.build("region/medieval", "coast", 3)              # the main town's chunk
    m = registry.build("region/modern", "temperate", 0, chunk_x=4, chunk_z=9, size=256)

The chunk is the region's ground with everything standing on it, built into
one prefab (other atlases retargeted); meta["region"] has the region's name,
the chunk and the settlements in it. For whole regions, maps and engine-ready
folders use procibattle.region directly.
"""

import math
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
        if era in R.NEW:
            way = _way_in(r, ci, cj)
            if way:
                m.meta.setdefault("spots", {})["entrance"] = [way]
        return m
    return build


def _way_in(r, ci, cj):
    """[x, y, z, yaw]: where a road comes into a chunk, facing its middle (None: no road does)."""
    n, mid = R.CHUNK, (R.CHUNK - 1) / 2
    cells = [(i, j) for i, j in r.roads if i // n == ci and j // n == cj and (i, j) not in r.bridges]
    if not cells:
        return None

    def out(c):
        return abs(c[0] - ci * n - mid), abs(c[1] - cj * n - mid)
    i, j = max(cells, key=lambda c: (max(out(c)), -min(out(c)), c))     # by the edge, then nearest its middle
    x, z = r.cell_xz(i, j)
    cx, cz = r.cell_xz(ci * n + mid, cj * n + mid)
    return [x, r.roads[i, j]["h"], z, math.atan2(cx - x, cz - z)]


@lru_cache(maxsize=4)
def _race_region(race, era, style, seed, size, density):
    return R.generate(style, era, seed, size=size, density=density, race=race)


def race_style(race):
    """The region style a race's world has by default (its themed ground: procibattle.space.THEME_STYLES)."""
    from ..space import THEME_STYLES
    return THEME_STYLES.get(race, {}).get("temperate", "temperate")


def alien(variant="humanoid", seed=0, era="tribal", style="", world=0, size=128, chunk_x=-1, chunk_z=-1,
          density=1.0, nature=True):
    """One chunk of a region an intelligent race has settled (procibattle.settlement), at its biggest
    settlement unless chunk_x/chunk_z say, in the alien atlas. meta["spots"] has where its folk stand
    (resident, trader, guard: settlement.residents) and its big buildings (temple, hall, landmark, port,
    market) in the chunk; meta["residents"] the folk with their alien/species model refs (of world)."""
    from .. import settlement as ST
    style = style or race_style(variant)
    r = _race_region(variant, era, style, seed, int(size), float(density))
    n = r.size // R.CHUNK
    if chunk_x < 0 or chunk_z < 0:
        towns = sorted(r.settlements, key=lambda s: (-R.KINDS.index(s.kind), -len(s.lots)))
        c = towns[0].centre if towns else (r.size // 2, r.size // 2)
        ci, cj = c[0] // R.CHUNK, c[1] // R.CHUNK
    else:
        ci, cj = min(int(chunk_x), n - 1), min(int(chunk_z), n - 1)
    m = R.Region.chunk_model(r, ci, cj, layout="alien", nature=nature)
    x0, z0 = r.cell_xz(ci * R.CHUNK, cj * R.CHUNK, centre=False)
    x1, z1 = x0 + R.CHUNK * R.CELL, z0 + R.CHUNK * R.CELL

    def inside(p, pad=4.0):
        return x0 + pad <= p[0] <= x1 - pad and z0 + pad <= p[2] <= z1 - pad
    folk = [f for f in ST.residents(r, world, seed) if inside(f["pos"])]
    spots = {}
    for f in folk:
        spots.setdefault(f["role"] if f["role"] in ("trader", "guard") else "resident", []).append(
            list(f["pos"]) + [round(math.radians(f["yaw"]), 4)])
    for s in r.settlements:
        for p in s.landmarks + s.lots:
            if p["asset"] == "settlement/building" and p["variant"] in ("temple", "hall", "landmark", "port",
                                                                         "market") and inside(p["pos"]):
                ex, yaw = p.get("extent"), p["rot"][1]
                reach = max(ex[2] - ex[0], ex[3] - ex[1]) / 2 + 1.5 if ex else 6.0
                spots.setdefault(p["variant"], []).append([round(p["pos"][0] + math.sin(yaw) * reach, 2),
                                                           p["pos"][1],
                                                           round(p["pos"][2] + math.cos(yaw) * reach, 2), yaw])
    if spots.get("resident"):
        spots["start"] = [spots["resident"][0]]
    m.meta["spots"] = spots
    m.meta["residents"] = folk
    here = [s.name for s in r.settlements
            if s.rect[0] < (ci + 1) * R.CHUNK and s.rect[2] > ci * R.CHUNK
            and s.rect[1] < (cj + 1) * R.CHUNK and s.rect[3] > cj * R.CHUNK]
    m.meta["region"] = {"name": r.name, "style": style, "era": r.era, "race": [variant, era], "seed": seed,
                        "size": r.size, "chunk": [ci, cj], "chunks": n, "at": list(r.at), "settlements": here}
    return m


PARAMS = {
    "size": Param(128, 64, 512, "region cells across (8 m each; a multiple of 16)"),
    "chunk_x": Param(-1, -1, 31, "chunk column (-1: the chunk at the biggest settlement)"),
    "chunk_z": Param(-1, -1, 31, "chunk row"),
    "density": Param(1.0, 0.0, 3.0, "how many settlements"),
    "decay": Param(0.0, 0.0, 1.0, "abandoned landmarks"),
    "nature": Param(True, doc="trees, bushes and rocks"),
}
for _era in R.ERAS:
    # the ground that suits a setting comes first (its default), then every other
    _styles = sorted(R.STYLES, key=lambda k, own=R.NEW.get(_era, {}).get("style"): k != own)
    register("region", _era, _chunk_builder(_era), _styles, ("region", "terrain", "prefab", _era),
             R.LAYOUTS[_era], params=PARAMS)

register("region", "alien", alien, ["furrian", "horror", "cybernetic", "robotic", "humanoid"],
         ("region", "terrain", "prefab", "alien", "settlement"), "alien",
         params=dict({k: v for k, v in PARAMS.items() if k != "decay"}, era=Param("tribal", doc="how far the race has come", choices=["tribal", "modern",
                                                                                          "scifi", "space"]),
                     style=Param("", doc="region style ('': the race's own ground)"),
                     world=Param(0, 0, 1 << 20, "the world (planet seed) whose species the folk are")))
