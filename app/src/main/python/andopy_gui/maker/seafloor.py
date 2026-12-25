"""The sea outside an underwater base (a level made of walkable/seabase): the sea floor with its coral, weed and
vents, a submarine at the dock, shoals of fish going round, and light that has come down through a lot of water.

A level of that kind gets one as level.outside; you only see it, through the glass. The runtime draws it and asks it
for the light:

    level.outside.light(lights)     # the light and the blue the distance fades to
    level.outside.draw(r, seconds)
"""
import math
import random

import numpy as np

from andopy_gui import procgen

BLUE = (0.012, 0.075, 0.115)          # what's too far off to see
REACH = 34.0                          # metres of sea floor beyond the base
TILE = 8.0                            # an undersea/ground tile
FLOOR = {"mine": "nodules", "outpost": "sand", "colony": "sand"}              # else silt
#  what's about: (asset, its variants, how many for each 1000 square metres)
GROWS = (("coast/seaweed", ("kelp", "red_weed", "seagrass"), 11.0),
         ("coast/coral", ("branching", "fan", "tube", "brain", "table"), 6.0),
         ("coast/seabed", ("rock", "barnacle_rock", "sponge", "anemone"), 7.0),
         ("undersea/vent", ("tubeworms", "chimneys"), 1.0))
SHOALS = (("reef", 9), ("clownfish", 7), ("reef", 6))


def wanted(asset):
    return asset == "walkable/seabase"


class Seafloor:
    """The outside of a base: model is its walkable/seabase model."""

    def __init__(self, model, seed=0):
        info, rng = model.meta["seabase"], random.Random(f"sea floor {seed}")
        self.y, self.rng = float(info["ground"]), rng
        (x0, _, z0), (x1, _, z1) = model.world_mesh().bounds()
        x0, z0, x1, z1 = x0 - REACH, z0 - REACH, x1 + REACH, z1 + REACH
        nx, nz = math.ceil((x1 - x0) / TILE), math.ceil((z1 - z0) / TILE)
        rects = [r["rect"] for r in model.meta["rooms"]]
        ways = [h["outside"] for h in info["hatches"]]

        def free(x, z, edge):
            return all(x < a - edge or x > c + edge or z < b - edge or z > d + edge for a, b, c, d in rects) and \
                all(math.hypot(x - w[0], z - w[2]) > 5.0 + edge for w in ways)
        kind = FLOOR.get(info["kind"], "silt")
        groups = [(procgen.build("undersea/ground", kind, s), []) for s in range(2)]
        for i in range(nx):
            for j in range(nz):
                groups[rng.randrange(2)][1].append(procgen.yaw_matrix(
                    x0 + (i + 0.5) * TILE, self.y - 0.06, z0 + (j + 0.5) * TILE, 90 * rng.randrange(4)))
        area = (x1 - x0) * (z1 - z0) / 1000.0
        self.count = 0
        for asset, variants, share in GROWS:
            mats = {}
            for _ in range(round(share * area)):
                x, z = rng.uniform(x0, x1), rng.uniform(z0, z1)
                if free(x, z, 1.8):
                    mats.setdefault((rng.choice(variants), rng.randrange(2)), []).append(
                        procgen.yaw_matrix(x, self.y - 0.04, z, rng.uniform(0, 360), rng.uniform(0.8, 1.5)))
                    self.count += 1
            groups += [(procgen.build(asset, *key), m) for key, m in mats.items()]
        for h in info["hatches"]:                              # what came by sea is tied up at the dock
            if h["kind"] == "dock":
                x, y, z, yaw = h["outside"]
                out = -math.sin(yaw), -math.cos(yaw)           # (they look back in at the hatch)
                sub = procgen.build("undersea/sub", "deep_diver" if info["decay"] < 0.5 else "tug", 1)
                groups.append((sub, [procgen.yaw_matrix(x + 3.4 * out[0], self.y + 0.9, z + 3.4 * out[1],
                                                        math.degrees(yaw))]))
        self.static = procgen.Static.many([(m, mats) for m, mats in groups if mats])
        self.shoals = []
        for variant, n in SHOALS if info["decay"] < 0.5 else SHOALS[:1]:
            far = rng.uniform(2.2, 3.4)                        # round a place in the open, just off the glass
            spots = [(rng.uniform(x0 + REACH, x1 - REACH), rng.uniform(z0 + REACH, z1 - REACH)) for _ in range(300)]
            near = [q for q in spots if free(*q, far + 1.8)]
            tight = [q for q in near if not free(*q, far + 4.5)]
            cx, cz = rng.choice(tight or near or [(x0 + 12.0, z0 + 12.0)])
            self.shoals.append((procgen.Rig(procgen.build("coast/fish", variant, len(self.shoals))), (cx, cz, far),
                                [(rng.uniform(0, 0.9), rng.uniform(-0.8, 0.8), rng.uniform(0.6, 2.6), rng.random())
                                 for _ in range(n)], rng.choice((-1, 1)) * rng.uniform(0.07, 0.12)))

    def light(self, lights):
        lights.sun_dir, lights.sun, lights.ambient = (-0.15, -1.0, -0.2), (0.4, 0.5, 0.52), (0.36, 0.43, 0.47)
        lights.fog, lights.fog_near, lights.fog_far = BLUE, 9.0, 58.0

    def fish(self, seconds):
        """Where each fish is: [(its Rig, matrix, its own time)]."""
        out = []
        for rig, (cx, cz, far), each, turn in self.shoals:
            for lag, wide, up, own in each:
                a = turn * seconds + lag * (1 if turn < 0 else -1)
                x, z = cx + (far + wide) * math.sin(a), cz + (far + wide) * math.cos(a)
                y = up + 0.25 * math.sin(0.7 * seconds + 6.3 * own)
                out.append((rig, procgen.yaw_matrix(x, y, z, math.degrees(a) + (90 if turn > 0 else -90), 1.6),
                            seconds + own))
        return out

    def draw(self, r, seconds):
        self.static.draw(r)
        eye = np.asarray(r.camera.position, float)
        for rig, m, t in self.fish(seconds):
            if np.linalg.norm(m[:3, 3] - eye) < 45.0:
                rig.draw(r, m, clip="swim", time=t)
