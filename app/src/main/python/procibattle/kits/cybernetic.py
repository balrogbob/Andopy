"""Cybernetic kit (the "alien" atlas): what grows and stands on a world of
flesh and machine, where the plants were rebuilt too.

  cybernetic/plant  wire_tree, cable_bush, antenna_mast, lamp_pod, graft_tree, coil_fern
  cybernetic/rock   scrap_heap, slag, pipe_ruin, server_stack, pylon, cooling_tower

Plants with a crown put it on a "crown" part that rocks in the "sway" clip
(the wire tree's tangle, the graft tree's canopy, the lamp pods). Big
things have a box collider. Models stand on y = 0 centred on the origin;
meta has height and footprint (radius). The races and animals are
procibattle.cybernetic. Standard library only.
"""

import math

from .. import assembly as asm
from ..beast import tube
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import nature as N

LAYOUT = "alien"
TAU = 2 * math.pi
PLANTS = ["wire_tree", "cable_bush", "antenna_mast", "lamp_pod", "graft_tree", "coil_fern"]
ROCKS = ["scrap_heap", "slag", "pipe_ruin", "server_stack", "pylon", "cooling_tower"]
GLOWS = ["optic", "energy_blue", "energy_green", "energy_red"]
METALS = ["gunmetal", "cyber_plate", "chrome", "iron", "steel"]


def _rng(*key):
    return H.rng_for("cybernetic", *key)


def _finish(m, collider=None):
    lo, hi = m.world_mesh().bounds()
    m.meta.update(height=round(hi[1], 2), footprint=round(max(hi[0] - lo[0], hi[2] - lo[2]) / 2, 2))
    if collider:
        r, h = collider
        asm.box_collider(m, "body", (-r, 0.0, -r), (r, h, r))
    return m


def _about(c, tilt, yaw):
    """Turn about point c: yaw about y, then tilt about x."""
    return compose(translate(*c), rot_y(yaw), rot_x(tilt), translate(-c[0], -c[1], -c[2]))


def _cable(rng, a, b, r, sag=0.3, mat="cable"):
    mid = ((a[0] + b[0]) / 2, min(a[1], b[1]) - sag * rng.uniform(0.6, 1.2), (a[2] + b[2]) / 2)
    q1 = tuple((a[i] + mid[i]) / 2 for i in range(3))
    q2 = tuple((b[i] + mid[i]) / 2 for i in range(3))
    q1 = (q1[0], q1[1] - sag * 0.2, q1[2])
    q2 = (q2[0], q2[1] - sag * 0.2, q2[2])
    return tube([a, q1, mid, q2, b], [r] * 5, mat, 5)


# --------------------------------------------------------------------------- plants

def plant(variant="wire_tree", seed=0, height=0.0):
    """A cybernetic plant on y = 0. height 0 picks one from the seed."""
    rng = _rng("plant", variant, seed)
    m = H.model(f"cybernetic_{variant}_{seed}", "plant", LAYOUT)
    body, crown = Mesh(), Mesh()
    m.add("body", body)
    pivot, collider = None, None
    glow = rng.pick(GLOWS)
    with uv_density(1.0):
        if variant == "wire_tree":  # a trunk of braided cable, branches of wire hung with sagging loops
            h = height or rng.uniform(3.0, 6.0)
            stem, top = N.trunk(h, h * 0.06, h * 0.03, rng, "cable", 0.12, 4, 6, 0.4)
            body.merge(stem)
            ends = []
            for _ in range(rng.randrange(5, 9)):
                a = rng.uniform(0, TAU)
                L = h * rng.uniform(0.25, 0.45)
                end = (top[0] + math.cos(a) * L, top[1] + rng.uniform(-0.1, 0.25) * h, top[2] + math.sin(a) * L)
                crown.merge(tube(N.bent(top, end, (0.0, 0.0)), [h * 0.018] * 5, "cable", 5))
                crown.merge(sphere(h * 0.02, glow, 2, 5, center=end))
                ends.append(end)
            for a, b in zip(ends, ends[1:]):
                crown.merge(_cable(rng, a, b, h * 0.007, h * 0.12))
            pivot, collider = (0.0, h * 0.7, 0.0), (h * 0.06, h)
        elif variant == "cable_bush":  # loops of cable coming out of the ground and going back in
            h = height or rng.uniform(0.5, 1.2)
            for _ in range(rng.randrange(5, 10)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.5) * h
                b = (math.cos(a) * d, -0.05, math.sin(a) * d)
                a2 = a + rng.uniform(-1.2, 1.2)
                e = (b[0] + math.cos(a2) * h * 0.5, -0.05, b[2] + math.sin(a2) * h * 0.5)
                body.merge(_cable(rng, b, e, h * 0.03, -h * rng.uniform(0.6, 1.0),
                                  rng.pick(["cable", "cable", "rubber", "synth_muscle"])))
        elif variant == "antenna_mast":  # a living stalk grown into an aerial, dishes for leaves
            h = height or rng.uniform(2.0, 5.0)
            stem, top = N.trunk(h, h * 0.035, h * 0.015, rng, "gunmetal", 0.05, 4, 6)
            body.merge(stem)
            for k in range(rng.randrange(2, 4)):
                y = h * (0.45 + 0.17 * k)
                a = rng.uniform(0, TAU)
                c = (math.cos(a) * h * 0.08, y, math.sin(a) * h * 0.08)
                crown.merge(cylinder(h * 0.01, h * 0.09, h * 0.05, "cyber_plate", 8, "y", c,
                                     cap_mats=("chrome", "gunmetal")))
            crown.merge(sphere(h * 0.03, glow, 3, 6, center=top))
            pivot, collider = (0.0, h * 0.3, 0.0), (h * 0.04, h)
        elif variant == "lamp_pod":  # fleshy stems ending in glass pods with a light inside
            h = height or rng.uniform(0.6, 1.5)
            body.merge(N.blob((0.0, 0.05, 0.0), h * 0.22, "synth_muscle", rng, (1.0, 0.5, 1.0), 0.2))
            for _ in range(rng.randrange(3, 6)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.15) * h
                sh = h * rng.uniform(0.6, 1.0)
                top = (math.cos(a) * (d + sh * 0.2), sh, math.sin(a) * (d + sh * 0.2))
                body.merge(tube(N.bent((math.cos(a) * d, 0.0, math.sin(a) * d), top, (0.0, 0.0)),
                                [h * 0.03] * 5, "cable", 5))
                crown.merge(sphere(h * 0.09, "glass", 3, 6, center=top, stretch=(1.0, 1.3, 1.0)))
                crown.merge(sphere(h * 0.05, glow, 2, 5, center=top))
            pivot = (0.0, h * 0.3, 0.0)
        elif variant == "graft_tree":  # a real tree, half its limbs replaced with pipes and plates
            h = height or rng.uniform(4.0, 8.0)
            stem, top = N.trunk(h, h * 0.06, h * 0.035, rng, "bark_dark", 0.1, 4, 7, 0.3)
            body.merge(stem)
            body.merge(box(h * 0.13, h * 0.25, h * 0.13, "cyber_plate", center=(0.0, h * 0.35, 0.0)))
            for _ in range(rng.randrange(3, 6)):
                a = rng.uniform(0, TAU)
                L = h * rng.uniform(0.2, 0.35)
                end = (top[0] + math.cos(a) * L, top[1] + rng.uniform(0.0, 0.15) * h, top[2] + math.sin(a) * L)
                metal = rng.random() < 0.5
                crown.merge(tube([top, end], [h * 0.025, h * 0.015], "gunmetal" if metal else "bark_dark", 5))
                crown.merge(N.blob(end, h * 0.14, "circuit" if metal else "frond_dark", rng, (1.0, 0.7, 1.0), 0.2))
            pivot, collider = (0.0, h * 0.6, 0.0), (h * 0.07, h)
        elif variant == "coil_fern":  # fronds of copper coil uncurling from a metal socket
            h = height or rng.uniform(0.5, 1.4)
            body.merge(cylinder(h * 0.12, h * 0.15, h * 0.12, "gunmetal", 8, "y", (0.0, h * 0.06, 0.0)))
            for _ in range(rng.randrange(5, 9)):
                a = rng.uniform(0, TAU)
                pts = [(math.cos(a) * h * 0.08 * (1 + t), h * (0.1 + 0.9 * math.sin(t * 1.4)),
                        math.sin(a) * h * 0.08 * (1 + t)) for t in [i / 5 for i in range(6)]]
                pts[-1] = (pts[-1][0] * 1.3, pts[-2][1] * 0.85, pts[-1][2] * 1.3)
                body.merge(tube(pts, [h * 0.02] * 6, "copper", 4))
        else:
            raise ValueError(f"unknown plant {variant!r}: use one of {PLANTS}")
    if len(crown):
        N.sway(m, crown, pivot or (0.0, 0.0, 0.0))
    return _finish(m, collider)


def plant_clips(variant, seed=0, **params):
    build = lambda: plant(variant, seed, **params)  # noqa: E731
    if variant in ("wire_tree", "antenna_mast", "lamp_pod", "graft_tree"):
        return asm.joint_clips(build, 8, 4, "sway")
    return H.idle(build)


# --------------------------------------------------------------------------- rocks and wreckage

def rock(variant="scrap_heap", seed=0):
    """Scrap, slag and the ruins of machines on y = 0."""
    rng = _rng("rock", variant, seed)
    body = Mesh()
    collider = None
    glow = rng.pick(GLOWS)
    with uv_density(1.0):
        if variant == "scrap_heap":  # plates, beams and drums piled up
            s = rng.uniform(1.5, 3.5)
            body.merge(N.blob((0.0, 0.0, 0.0), s, "rock_dark", rng, (1.0, 0.45, 1.0), 0.25))
            for _ in range(rng.randrange(8, 14)):
                a, d = rng.uniform(0, TAU), rng.uniform(0.0, 0.8) * s
                y = s * 0.45 * math.sqrt(max(0.0, 1 - (d / s) ** 2)) + s * 0.06
                c = (math.cos(a) * d, y, math.sin(a) * d)
                kind = rng.random()
                if kind < 0.5:
                    p = box(s * rng.uniform(0.2, 0.5), s * 0.03, s * rng.uniform(0.2, 0.4), rng.pick(METALS),
                            center=c)
                elif kind < 0.8:
                    p = box(s * 0.06, s * 0.06, s * rng.uniform(0.4, 0.8), "iron", center=c)
                else:
                    p = cylinder(s * 0.1, s * 0.1, s * 0.25, rng.pick(["armour_red", "hull_grey", "gunmetal"]), 8,
                                 "y", c)
                body.merge(p.transformed(_about(c, rng.uniform(-0.6, 0.6), rng.uniform(0, TAU))))
            collider = (s * 0.8, s * 0.5)
        elif variant == "slag":  # a cooled lump of melt, still glowing in the cracks
            s = rng.uniform(0.6, 1.6)
            lump = N.rock(rng, s, "basalt", 0.6, 0.35)
            body.merge(lump)
            pts = [p for t in lump.tris for p in t[:3]]
            for p in sorted(pts, key=lambda q: -q[1])[:40:8]:  # cracks glowing over the top
                a = rng.uniform(0, TAU)
                body.merge(box(s * 0.35, s * 0.05, s * 0.05, "energy_red", center=p)
                           .transformed(_about(p, 0.0, a)))
        elif variant == "pipe_ruin":  # broken pipes coming out of the ground, a valve wheel
            s = rng.uniform(1.0, 2.5)
            for k in range(rng.randrange(2, 4)):
                x = (k - 1) * s * 0.5
                r = s * rng.uniform(0.12, 0.2)
                h = s * rng.uniform(0.4, 1.2)
                body.merge(tube([(x, -0.1, 0.0), (x, h, 0.0), (x, h + r, r * 1.5), (x, h + r, s * 0.6)],
                                [r] * 4, rng.pick(["iron", "gunmetal", "copper"]), 8, caps=(False, True)))
                body.merge(cylinder(r * 1.2, r * 1.2, r * 0.3, "steel", 8, "y", (x, h * 0.5, 0.0)))
            body.merge(cylinder(s * 0.15, s * 0.15, s * 0.03, "armour_red", 8, "z", (0.0, s * 0.3, s * 0.15)))
            collider = (s * 0.8, s)
        elif variant == "server_stack":  # a black monolith of machines, rows of lights
            h = rng.uniform(2.0, 4.5)
            w = h * 0.3
            body.merge(box(w, h, w * 0.8, {"default": "carbon", "front": "panel_tech", "back": "panel_tech"},
                           center=(0.0, h / 2, 0.0)))
            for k in range(int(h / 0.4)):
                body.merge(box(w * 0.7, 0.04, 0.02, glow if (k % 3) else "screen",
                               center=(0.0, 0.3 + k * 0.38, w * 0.41)))
            body.merge(_cable(rng, (w * 0.4, h * 0.9, 0.0), (w * 2.0, 0.0, w * 0.5), 0.04, h * 0.2))
            collider = (w * 0.5, h)
        elif variant == "pylon":  # a lattice tower, its cables broken
            h = rng.uniform(8.0, 16.0)
            w = h * 0.12
            for sx in (-1, 1):
                for sz in (-1, 1):
                    body.merge(tube([(sx * w, 0.0, sz * w), (sx * w * 0.25, h, sz * w * 0.25)], [h * 0.012] * 2,
                                    "iron", 4))
            for k in range(1, 6):
                y = h * k / 6
                ww = w * (1 - 0.75 * k / 6)
                body.merge(box(ww * 2, h * 0.01, h * 0.015, "iron", center=(0.0, y, ww)))
                body.merge(box(ww * 2, h * 0.01, h * 0.015, "iron", center=(0.0, y, -ww)))
                body.merge(box(h * 0.015, h * 0.01, ww * 2, "iron", center=(ww, y, 0.0)))
                body.merge(box(h * 0.015, h * 0.01, ww * 2, "iron", center=(-ww, y, 0.0)))
            arm = h * 0.25
            body.merge(box(arm * 2, h * 0.02, h * 0.02, "iron", center=(0.0, h * 0.85, 0.0)))
            for sx in (-1, 1):
                body.merge(_cable(rng, (sx * arm, h * 0.85, 0.0), (sx * arm * 1.6, 0.0, h * 0.2), h * 0.006, h * 0.1))
            collider = (w, h)
        elif variant == "cooling_tower":  # a broken hyperbolic tower, steam-stained
            h = rng.uniform(8.0, 14.0)
            r = h * 0.35
            pts = [(0.0, h * t, 0.0) for t in (0.0, 0.35, 0.7, 1.0)]
            radii = [r, r * 0.72, r * 0.68, r * 0.78]
            body.merge(tube(pts, radii, "rock_grey", 12, caps=(False, False)))
            body.merge(cylinder(r * 0.77, r * 0.77, h * 0.02, "rock_dark", 12, "y", (0.0, h * 0.97, 0.0)))
            collider = (r, h)
        else:
            raise ValueError(f"unknown rock {variant!r}: use one of {ROCKS}")
    return _finish(H.one(f"cybernetic_{variant}_{seed}", body, "rock", LAYOUT), collider)


HEIGHT = {"height": Param(0.0, 0.0, 20.0, "metres (0: from the seed)")}
register("cybernetic", "plant", plant, PLANTS, ("cybernetic", "vegetation"), LAYOUT, clips=plant_clips,
         params=HEIGHT, doc="wire trees, cable bushes, antenna masts, lamp pods, graft trees and coil ferns")
register("cybernetic", "rock", rock, ROCKS, ("cybernetic", "rock"), LAYOUT,
         doc="scrap heaps, glowing slag, pipe ruins, server stacks, pylons and cooling towers")
