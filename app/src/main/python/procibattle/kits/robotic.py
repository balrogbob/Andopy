"""Robotic kit (the "alien" atlas): what stands on a machine world, where
even the plants were built.

  robotic/plant  solar_tree, fiber_grass, beacon, crystal_array, dish_flower, conduit
  robotic/rock   factory_shell, data_spire, walker_wreck, panel_slab, rail, dome

Plants with a crown put it on a "crown" part that rocks in the "sway" clip
(the solar tree's panels, the dish flower's dishes). Big things have a box
collider. Models stand on y = 0 centred on the origin; meta has height and
footprint (radius). The races and machines are procibattle.robotic.
Standard library only.
"""

import math

from .. import assembly as asm
from ..beast import tube
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, rot_z, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N

LAYOUT = "alien"
TAU = 2 * math.pi
PLANTS = ["solar_tree", "fiber_grass", "beacon", "crystal_array", "dish_flower", "conduit"]
ROCKS = ["factory_shell", "data_spire", "walker_wreck", "panel_slab", "rail", "dome"]
GLOWS = ["optic", "energy_blue", "energy_green", "energy_violet", "eye_glow"]
PANELS = ["robo_white", "robo_yellow", "robo_red", "robo_blue", "robo_black"]


def _rng(*key):
    return H.rng_for("robotic", *key)


def _finish(m, collider=None):
    lo, hi = m.world_mesh().bounds()
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    if collider:
        r, h = collider
        asm.box_collider(m, "body", (-r, 0.0, -r), (r, h, r))
    return m


def _at(c, yaw=0.0, tilt=0.0, roll=0.0):
    return compose(translate(*c), rot_y(yaw), rot_x(tilt), rot_z(roll))


# --------------------------------------------------------------------------- plants

def plant(variant="solar_tree", seed=0, height=0.0):
    """A built plant on y = 0. height 0 picks one from the seed."""
    rng = _rng("plant", variant, seed)
    m = H.model(f"robotic_{variant}_{seed}", "plant", LAYOUT)
    body, crown = Mesh(), Mesh()
    m.add("body", body)
    pivot, collider = None, None
    glow = rng.pick(GLOWS)
    with uv_density(1.0):
        if variant == "solar_tree":  # a mast with tiers of solar panels for leaves, turned to the light
            h = height or rng.uniform(3.0, 7.0)
            body.merge(cylinder(h * 0.035, h * 0.05, h, "gunmetal", 6, "y", (0.0, h / 2, 0.0)))
            body.merge(cylinder(h * 0.1, h * 0.12, h * 0.06, "robo_black", 8, "y", (0.0, h * 0.03, 0.0)))
            for k in range(rng.randrange(3, 6)):
                y = h * (0.45 + 0.12 * k)
                a = rng.uniform(0, TAU)
                L = h * (0.32 - 0.04 * k)
                for sd in (0, math.pi):
                    c = (math.cos(a + sd) * L * 0.55, y, math.sin(a + sd) * L * 0.55)
                    crown.merge(box(L * 0.06, L * 0.06, L * 0.55, "servo")
                                .transformed(_at((c[0] / 2, y, c[2] / 2), -(a + sd) + math.pi / 2)))
                    crown.merge(box(L * 0.55, L * 0.03, L * 0.4, {"default": "solar_panel", "bottom": "gunmetal"})
                                .transformed(_at(c, -(a + sd), 0.35)))
            crown.merge(sphere(h * 0.03, glow, 2, 5, center=(0.0, h, 0.0)))
            pivot, collider = (0.0, h * 0.4, 0.0), (h * 0.05, h)
        elif variant == "fiber_grass":  # a tuft of optical fibres, their tips lit
            h = height or rng.uniform(0.3, 0.8)
            for _ in range(rng.randrange(10, 18)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.25) * h
                b = (math.cos(a) * d, 0.0, math.sin(a) * d)
                t = (b[0] + math.cos(a) * h * 0.3, h * rng.uniform(0.6, 1.0), b[2] + math.sin(a) * h * 0.3)
                body.merge(tube(N.bent(b, t, (0.0, 0.0), 3), [h * 0.012] * 4, "cable", 3))
                body.merge(sphere(h * 0.025, glow, 2, 4, center=t))
        elif variant == "beacon":  # a striped pole with a light on top
            h = height or rng.uniform(1.5, 3.5)
            for k in range(4):
                body.merge(cylinder(h * 0.03, h * 0.03, h * 0.22, "robo_yellow" if k % 2 else "robo_black", 6, "y",
                                    (0.0, h * (0.11 + 0.22 * k), 0.0)))
            body.merge(cylinder(h * 0.08, h * 0.1, h * 0.04, "gunmetal", 8, "y", (0.0, h * 0.02, 0.0)))
            body.merge(sphere(h * 0.06, glow, 3, 6, center=(0.0, h * 0.94, 0.0)))
            collider = (h * 0.05, h)
        elif variant == "crystal_array":  # glowing crystals grown in a metal socket, wired together
            h = height or rng.uniform(0.6, 1.6)
            body.merge(cylinder(h * 0.35, h * 0.4, h * 0.12, "gunmetal", 8, "y", (0.0, h * 0.06, 0.0)))
            for _ in range(rng.randrange(3, 7)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.22) * h
                sh = h * rng.uniform(0.5, 1.0)
                b = (math.cos(a) * d, h * 0.1, math.sin(a) * d)
                t = (b[0] + math.cos(a) * sh * 0.25, b[1] + sh, b[2] + math.sin(a) * sh * 0.25)
                body.merge(tube([b, t], [sh * 0.12, sh * 0.02], "crystal_glow", 6))
        elif variant == "dish_flower":  # a stem of servo ending in a cluster of little dishes
            h = height or rng.uniform(0.8, 2.0)
            body.merge(tube(N.bent((0.0, 0.0, 0.0), (0.0, h * 0.8, 0.0), (h * 0.1, 0.0)), [h * 0.03] * 5, "servo", 5))
            for k in range(rng.randrange(3, 6)):
                a = TAU * k / 5 + rng.uniform(-0.3, 0.3)
                c = (math.cos(a) * h * 0.12, h * 0.85, math.sin(a) * h * 0.12)
                crown.merge(cylinder(h * 0.01, h * 0.1, h * 0.04, "cyber_plate", 8, "y", (0.0, 0.0, 0.0),
                                     cap_mats=("chrome", "cyber_plate")).transformed(_at(c, -a, 0.0, -0.6)))
            crown.merge(sphere(h * 0.03, glow, 2, 5, center=(0.0, h * 0.85, 0.0)))
            pivot = (0.0, h * 0.4, 0.0)
        elif variant == "conduit":  # a pipe arching out of the ground and back, lit through windows
            h = height or rng.uniform(0.6, 1.5)
            a = rng.uniform(0, TAU)
            L = h * rng.uniform(1.5, 2.5)
            pts = [(math.cos(a) * L * (t - 0.5), -0.1 + h * math.sin(t * math.pi), math.sin(a) * L * (t - 0.5))
                   for t in [i / 6 for i in range(7)]]
            body.merge(tube(pts, [h * 0.12] * 7, "gunmetal", 8))
            for p in pts[1:-1:2]:
                body.merge(sphere(h * 0.13, glow, 2, 6, center=p, stretch=(1.0, 0.6, 1.0)))
        else:
            raise ValueError(f"unknown plant {variant!r}: use one of {PLANTS}")
    if len(crown):
        N.sway(m, crown, pivot or (0.0, 0.0, 0.0))
    return _finish(m, collider)


def plant_clips(variant, seed=0, **params):
    build = lambda: plant(variant, seed, **params)  # noqa: E731
    if variant in ("solar_tree", "dish_flower"):
        return asm.joint_clips(build, 8, 4, "sway")
    return H.idle(build)


# --------------------------------------------------------------------------- structures and wreckage

def rock(variant="factory_shell", seed=0):
    """Ruins and wreckage of a machine world on y = 0."""
    rng = _rng("rock", variant, seed)
    body = Mesh()
    collider = None
    glow = rng.pick(GLOWS)
    with uv_density(1.0):
        if variant == "factory_shell":  # the walls of a gutted factory, a chimney still standing
            w, d, h = rng.uniform(8.0, 14.0), rng.uniform(6.0, 10.0), rng.uniform(4.0, 7.0)
            t = 0.4
            for sx, sz, lx, lz in ((0, d / 2, w, t), (0, -d / 2, w, t), (w / 2, 0, t, d), (-w / 2, 0, t, d)):
                hh = h * rng.uniform(0.4, 1.0)
                body.merge(box(lx, hh, lz, {"default": "cyber_plate", "top": "hull_dark"}, center=(sx, hh / 2, sz)))
            body.merge(cylinder(0.6, 0.8, h * 1.8, "iron", 8, "y", (w * 0.3, h * 0.9, -d * 0.25)))
            body.merge(box(w * 0.3, 1.2, 0.05, "window_lights", center=(-w * 0.2, h * 0.3, d / 2 + t / 2 + 0.01)))
            collider = (max(w, d) / 2, h)
        elif variant == "data_spire":  # a black prism, lines of light running up it
            h = rng.uniform(6.0, 14.0)
            r = h * 0.1
            body.merge(tube([(0.0, -0.1, 0.0), (0.0, h * 0.8, 0.0), (0.0, h, 0.0)], [r, r * 0.8, r * 0.05],
                            "robo_black", 4))
            for k in range(8):  # light lines up the faces, whichever way the prism is turned
                a = TAU * k / 8
                x, z = math.cos(a) * r * 0.78, math.sin(a) * r * 0.78
                body.merge(box(r * 0.07, h * 0.5, r * 0.07, glow, center=(x, h * 0.3, z)))
            collider = (r, h)
        elif variant == "walker_wreck":  # a fallen two-legged machine: a hull on its side, legs in the air
            s = rng.uniform(2.0, 4.0)
            hull = rng.pick(PANELS)
            body.merge(box(s * 1.2, s * 0.8, s, {"default": hull, "bottom": "servo"}, center=(0.0, s * 0.35, 0.0))
                       .transformed(_at((0.0, 0.0, 0.0), 0.0, 0.0, 0.35)))
            for sd in (-1, 1):
                hip = (sd * s * 0.4, s * 0.9, s * 0.1)
                knee = (sd * s * 0.8, s * 1.5, s * 0.6)
                foot = (sd * s * 1.0, s * 0.8, s * 1.4)
                body.merge(tube([hip, knee], [s * 0.12, s * 0.1], "gunmetal", 6))
                body.merge(tube([knee, foot], [s * 0.1, s * 0.08], "gunmetal", 6))
                body.merge(sphere(s * 0.15, "servo", 3, 6, center=knee))
                body.merge(box(s * 0.35, s * 0.1, s * 0.5, "robo_black", center=foot))
            body.merge(box(s * 0.5, s * 0.15, s * 0.05, "screen", center=(s * 0.1, s * 0.6, s * 0.51)))
            collider = (s, s)
        elif variant == "panel_slab":  # slabs of plating driven into the ground at angles
            for _ in range(rng.randrange(2, 5)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 1.5)
                h = rng.uniform(1.0, 3.0)
                c = (math.cos(a) * d, h * 0.35, math.sin(a) * d)
                body.merge(box(h * 0.8, h, 0.15, {"default": rng.pick(PANELS + ["cyber_plate"]), "top": "hull_dark"})
                           .transformed(_at(c, rng.uniform(0, TAU), rng.uniform(-0.4, 0.4))))
            collider = (1.5, 2.0)
        elif variant == "rail":  # a length of monorail on pylons, broken off at one end
            L = rng.uniform(12.0, 24.0)
            y = rng.uniform(3.0, 6.0)
            body.merge(box(1.2, 0.8, L, {"default": "gunmetal", "top": "chrome"}, center=(0.0, y, 0.0)))
            body.merge(box(0.3, 0.1, L, glow, center=(0.0, y - 0.42, 0.0)))
            for z in (-L * 0.35, L * 0.1):
                body.merge(cylinder(0.35, 0.5, y, "cyber_plate", 8, "y", (0.0, y / 2 - 0.2, z)))
            collider = (0.8, y + 0.4)
        elif variant == "dome":  # a sealed dome of panels, a lit door
            r = rng.uniform(3.0, 6.0)
            body.merge(sphere(r, rng.pick(["robo_white", "cyber_plate", "robo_black"]), 5, 10, hemisphere=True))
            body.merge(box(r * 0.4, r * 0.55, r * 0.3, {"default": "gunmetal", "front": "window_lights"},
                           center=(0.0, r * 0.27, r * 0.93)))
            body.merge(sphere(r * 0.08, glow, 2, 5, center=(0.0, r, 0.0)))
            collider = (r * 0.9, r)
        else:
            raise ValueError(f"unknown rock {variant!r}: use one of {ROCKS}")
    return _finish(H.one(f"robotic_{variant}_{seed}", body, "rock", LAYOUT), collider)


HEIGHT = {"height": Param(0.0, 0.0, 20.0, "metres (0: from the seed)")}
register("robotic", "plant", plant, PLANTS, ("robotic", "vegetation"), LAYOUT, clips=plant_clips, params=HEIGHT,
         doc="solar trees, fibre grass, beacons, crystal arrays, dish flowers and conduits")
register("robotic", "rock", rock, ROCKS, ("robotic", "rock"), LAYOUT,
         doc="factory shells, data spires, fallen walkers, panel slabs, monorail and sealed domes")
