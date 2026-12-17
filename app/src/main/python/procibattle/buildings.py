"""Procedural RTS buildings with construction stages and ruins.

Standard library only. Every building sits on a footprint of whole grid
tiles (TILE metres each), centred on the origin, entrance facing +Z.

    hq = buildings.build("hq", seed=2)                       # finished
    half = buildings.build("factory", seed=0, stage=0.5)     # under construction
    ruin = buildings.build("barracks", seed=1, ruined=True)  # destroyed
    for s in buildings.STAGES: buildings.build("refinery", 0, stage=s)

`stage` runs from 0 (a foundation slab and scaffolding) to 1 (finished).
Walls rise with the stage, scaffolding wraps the unfinished parts, and roof
details and moving parts appear only at 1. A ruined building keeps the
foundation and broken stumps of the walls, burnt, with rubble.
Moving parts (radar dishes, gun turrets, gates, cranes) are separate parts.
The model meta gives the footprint, the tile size and the exit point.
"""

import math
import random

from . import damage
from .mesh import (Mesh, Model, box, compose, cylinder, extrude, loft, panel, ring, rot_x, rot_y, rot_z, sphere,
                   translate)
from .props import displace, seat

TILE = 4.0
STAGES = (0.0, 0.33, 0.66, 1.0)


class _Builder:
    """Collects a building's pieces and assembles them for a stage or a ruin."""

    def __init__(self, name, seed, footprint, stage, ruined):
        self.name, self.seed = name, seed
        self.r = random.Random(f"building-{name}-{seed}")
        self.ruin_rng = random.Random(f"ruin-{name}-{seed}")
        self.w, self.d = footprint[0] * TILE, footprint[1] * TILE
        self.footprint = footprint
        self.stage = max(0.0, min(1.0, stage))
        self.ruined = ruined
        self.mesh = Mesh()
        self.planned = []  # (box size, centre) of unfinished structure, for scaffolding
        self.parts = []    # (name, mesh, offset, rot)
        self.complete = self.stage >= 1.0 and not ruined
        self.slab_h = 0.3

    # ------------------------------------------------------------- pieces
    def slab(self, margin=0.3):
        w, d = self.w - margin, self.d - margin
        self.mesh.merge(box(w, self.slab_h, d, {"default": "concrete", "top": "concrete"},
                            center=(0, self.slab_h / 2, 0), top=((w - 0.3) / w, (d - 0.3) / d)))

    def _grow(self, h):
        """Height actually built for a piece planned to be h tall."""
        if self.ruined:
            return h * self.ruin_rng.uniform(0.15, 0.55)
        return h * min(1.0, self.stage * 1.25)

    def block(self, sx, h, sz, cx=0.0, cz=0.0, y0=None, mats=None, top=(1.0, 1.0), roof_mat="roof_metal"):
        """A structural box from y0 (default: slab top) up h metres."""
        y0 = self.slab_h if y0 is None else y0
        mats = dict(mats or {"default": "concrete"})
        built = self._grow(h)
        if built > 0.05:
            if self.ruined or built < h:
                mats["top"] = "rubble" if self.ruined else mats.get("default", "concrete")
                top = (1.0, 1.0)
            else:
                mats.setdefault("top", roof_mat)
            self.mesh.merge(box(sx, built, sz, mats, center=(cx, y0 + built / 2, cz), top=top))
        if built < h - 0.05 and not self.ruined:
            self.planned.append(((sx, h, sz), (cx, y0, cz), built))
        return y0 + max(built, 0.0)  # what is actually built, so stacked pieces sit on it

    def cyl(self, r0, r1, h, cx=0.0, cz=0.0, y0=None, mat="concrete", sides=12, cap="roof_metal"):
        y0 = self.slab_h if y0 is None else y0
        built = self._grow(h)
        if built > 0.05:
            rr = r0 + (r1 - r0) * (built / h)
            capm = "rubble" if self.ruined else (cap if built >= h else mat)
            self.mesh.merge(cylinder(r0, rr, built, mat, sides, "y", (cx, y0 + built / 2, cz), cap_mats=(mat, capm)))
        if built < h - 0.05 and not self.ruined:
            self.planned.append(((2 * r0, h, 2 * r0), (cx, y0, cz), built))
        return y0 + max(built, 0.0)

    def detail(self, mesh):
        """Finishing details: only on a complete building."""
        if self.complete:
            self.mesh.merge(mesh)

    def always(self, mesh):
        """Pieces present at every stage (pads, fences)."""
        self.mesh.merge(mesh)

    def part(self, name, mesh, offset=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0)):
        if self.complete:
            self.parts.append((name, mesh, offset, rot))

    def gable_roof(self, sx, sz, y0, height, mat="roof_tile", overhang=0.3, along="x"):
        """Pitched roof on a block whose top is at y0; the ridge runs along `along`."""
        if not self.complete:
            return
        if along == "x":
            prof = [(-sz / 2 - overhang, y0), (sz / 2 + overhang, y0), (0.0, y0 + height)]
            m = extrude(prof, sx + 2 * overhang, {"default": mat, "left": "plaster", "right": "plaster"})
        else:
            prof = [(-sx / 2 - overhang, y0), (sx / 2 + overhang, y0), (0.0, y0 + height)]
            m = extrude(prof, sz + 2 * overhang, {"default": mat, "left": "plaster", "right": "plaster"})
            m = m.transformed(rot_y(math.pi / 2))
        self.mesh.merge(m)

    def windows(self, sx, sz, cx, cz, y0, floors, floor_h, per_side=3, sides="fblr", mat="window",
                w=1.0, h=1.2):
        """Window decals on the faces of a block (f=+z, b=-z, l=+x, r=-x)."""
        built_top = y0 + self._grow(floors * floor_h)
        for f in range(floors):
            y = y0 + f * floor_h + floor_h * 0.55
            if y + h / 2 > built_top or self.ruined:
                continue
            for k in range(per_side):
                t = (k + 0.5) / per_side - 0.5
                if "f" in sides:
                    self.mesh.merge(panel((cx + t * sx * 0.9, y, cz + sz / 2 + 0.02), (w / 2, 0, 0), (0, h / 2, 0), mat))
                if "b" in sides:
                    self.mesh.merge(panel((cx - t * sx * 0.9, y, cz - sz / 2 - 0.02), (-w / 2, 0, 0), (0, h / 2, 0), mat))
                if "l" in sides:
                    self.mesh.merge(panel((cx + sx / 2 + 0.02, y, cz - t * sz * 0.9), (0, 0, -w / 2), (0, h / 2, 0), mat))
                if "r" in sides:
                    self.mesh.merge(panel((cx - sx / 2 - 0.02, y, cz + t * sz * 0.9), (0, 0, w / 2), (0, h / 2, 0), mat))

    def door(self, cx, cz, y0, w, h, face="f", mat="door"):
        if self._grow(h) < h * 0.9 and not self.complete:
            return
        if self.ruined:
            return
        if face == "f":
            self.mesh.merge(panel((cx, y0 + h / 2, cz + 0.03), (w / 2, 0, 0), (0, h / 2, 0), mat))
        else:
            self.mesh.merge(panel((cx + 0.03, y0 + h / 2, cz), (0, 0, -w / 2), (0, h / 2, 0), mat))

    def team_band(self, sx, sz, cx, cz, y, h=0.35):
        if self.complete:
            self.mesh.merge(box(sx + 0.06, h, sz + 0.06, {"default": "team", "top": "team", "bottom": "team"},
                                center=(cx, y, cz)))

    def insignia(self, cx, cz, y, size):
        if self.complete:
            self.mesh.merge(panel((cx, y + 0.02, cz), (0, 0, -size), (size, 0, 0), "insignia"))

    # ------------------------------------------------------------- assembly
    def _scaffold(self):
        m = Mesh()
        for (sx, h, sz), (cx, y0, cz), built in self.planned:
            top = y0 + h
            pad = 0.5
            xs = (cx - sx / 2 - pad, cx + sx / 2 + pad)
            zs = (cz - sz / 2 - pad, cz + sz / 2 + pad)
            # poles every ~3 m around the outline
            nx = max(2, int(sx / 3) + 1)
            nz = max(2, int(sz / 3) + 1)
            poles = [(xs[0] + (xs[1] - xs[0]) * i / (nx - 1), z) for i in range(nx) for z in zs]
            poles += [(x, zs[0] + (zs[1] - zs[0]) * i / (nz - 1)) for i in range(1, nz - 1) for x in xs]
            for x, z in poles:
                m.merge(box(0.08, h, 0.08, "metal", center=(x, y0 + h / 2, z)))
            # walkway planks every 2 m up to the built height, rails up to the top
            y = y0 + 2.0
            while y < top:
                mat = "planks" if y <= built + y0 + 0.5 else "hazard"
                thick = 0.08 if mat == "planks" else 0.05
                for z in zs:
                    m.merge(box(xs[1] - xs[0], thick, 0.35 if mat == "planks" else 0.06, mat,
                                center=((xs[0] + xs[1]) / 2, y, z)))
                for x in xs:
                    m.merge(box(0.35 if mat == "planks" else 0.06, thick, zs[1] - zs[0], mat,
                                center=(x, y, (zs[0] + zs[1]) / 2)))
                y += 2.0
        return m

    def model(self, meta):
        mesh = self.mesh
        if self.planned:
            mesh = Mesh().merge(mesh).merge(self._scaffold())
        if self.ruined:
            mesh = damage._burn(mesh, self.ruin_rng, 0.6, f"{self.name}-{self.seed}")
            for _ in range(max(2, int(self.w * self.d / 40))):
                s = self.ruin_rng.uniform(0.8, 1.8)
                c = (self.ruin_rng.uniform(-self.w / 2.6, self.w / 2.6), self.slab_h + s * 0.25,
                     self.ruin_rng.uniform(-self.d / 2.6, self.d / 2.6))
                mat = self.ruin_rng.choice(["rubble", "rubble", "char", "concrete", "brick"])
                mesh.merge(displace(sphere(s, mat, 2, 6, c, (1, 0.45, 1)), self.ruin_rng, s * 0.3))
        state = "ruined" if self.ruined else ("complete" if self.complete else "construction")
        name = f"building_{self.name}_{self.seed}" + ("_ruin" if self.ruined else
                                                      ("" if self.complete else f"_stage{int(self.stage * 100)}"))
        m = Model(name, dict({"kind": "building", "building": self.name, "seed": self.seed, "state": state,
                              "stage": self.stage, "tile_size": TILE, "footprint_tiles": list(self.footprint),
                              "footprint_m": [self.w, self.d], "blocks_movement": True}, **meta))
        m.add("root", mesh)
        for name_, part_mesh, offset, rot in self.parts:
            m.add(name_, part_mesh, offset, rot, "root")
        return m


# =========================================================================== building types

def hq(b):
    r = b.r
    b.slab()
    w, d = b.w * 0.7, b.d * 0.6
    top1 = b.block(w, 6.0, d, 0, -b.d * 0.05, mats={"default": "concrete"})
    b.windows(w, d, 0, -b.d * 0.05, b.slab_h, 2, 3.0, per_side=5)
    b.team_band(w, d, 0, -b.d * 0.05, top1 - 0.3)
    tw, td = w * 0.55, d * 0.6
    top2 = b.block(tw, 4.0, td, -w * 0.12, -b.d * 0.08, y0=top1, mats={"default": "concrete"})
    b.windows(tw, td, -w * 0.12, -b.d * 0.08, top1, 1, 3.5, per_side=3, mat="glass", w=1.6, h=1.6)
    b.door(0, -b.d * 0.05 + d / 2, b.slab_h, 3.0, 3.0)
    b.detail(panel((w * 0.28, top1 + 0.02, -b.d * 0.05), (0, 0, -2.0), (2.0, 0, 0), "pad"))  # helipad
    b.insignia(-w * 0.12, -b.d * 0.08, top2, 1.6)
    b.detail(cylinder(0.08, 0.05, 6, "gunmetal", 5, "y", (-w * 0.3, top2 + 3, -b.d * 0.15)))  # antenna mast
    flag_x = b.w * 0.38
    b.detail(cylinder(0.07, 0.05, 9, "metal", 6, "y", (flag_x, 4.8, b.d * 0.38)))
    b.part("flag", box(0.04, 1.2, 1.8, "team", center=(0, 0, 0.9)), offset=(flag_x, 8.6, b.d * 0.38))
    for sx in (-1, 1):  # entrance pillars
        b.block(0.6, 3.6, 0.6, sx * 2.2, -b.d * 0.05 + d / 2 + 1.5)
    b.detail(box(5.2, 0.3, 2.0, "concrete", center=(0, 3.9 + b.slab_h, -b.d * 0.05 + d / 2 + 1.0)))
    return {"role": "command", "exit": [0.0, b.d / 2 + 2.0]}


def barracks(b):
    b.slab()
    w, d = b.w * 0.8, b.d * 0.42
    for cz in (-b.d * 0.22, b.d * 0.2):
        top = b.block(w, 3.0, d, 0, cz, mats={"default": "planks" if b.r.random() < 0.4 else "concrete"})
        b.gable_roof(w, d, top, 1.4, "roof_metal")
        b.windows(w, d, 0, cz, b.slab_h, 1, 3.0, per_side=4, sides="fb")
        b.door(w * 0.4, cz + d / 2, b.slab_h, 1.4, 2.2)
        b.team_band(w, d, 0, cz, top - 0.25, 0.25)
    b.detail(_sandbags(b.w * 0.45, b.d * 0.47, 4.0))
    b.detail(cylinder(0.06, 0.05, 6, "metal", 6, "y", (-b.w * 0.42, 3.3, b.d * 0.44)))
    b.part("flag", box(0.04, 0.9, 1.4, "team", center=(0, 0, 0.7)), offset=(-b.w * 0.42, 5.8, b.d * 0.44))
    return {"role": "infantry", "exit": [w * 0.4, b.d / 2 + 2.0]}


def factory(b):
    b.slab()
    w, d = b.w * 0.85, b.d * 0.7
    cz = -b.d * 0.08
    top = b.block(w, 7.0, d, 0, cz, mats={"default": "roof_metal", "front": "concrete", "back": "concrete"})
    if b.complete:  # sawtooth roof
        teeth = 4
        for i in range(teeth):
            z0 = cz - d / 2 + d * i / teeth
            prof = [(z0, top), (z0 + d / teeth, top), (z0 + d / teeth, top + 2.0)]
            b.mesh.merge(extrude(prof, w, {"default": "roof_metal", "front": "glass"}))
    b.door(0, cz + d / 2, b.slab_h, w * 0.45, 5.5)
    b.detail(panel((0, b.slab_h + 0.02, cz + d / 2 + 2.5), (w * 0.25, 0, 0), (0, 0, 2.2), "hazard"))
    b.team_band(w, d, 0, cz, top - 0.4, 0.4)
    for sx in (-1, 1):
        b.cyl(0.7, 0.55, 12.0, sx * w * 0.36, cz - d * 0.3, y0=top, mat="brick", sides=8, cap="char")
    b.detail(box(w * 0.3, 2.0, 3.0, {"default": "panel", "top": "grille"}, center=(-w * 0.25, top + 1.0, cz)))
    gantry = Mesh()
    for sx in (-1, 1):
        gantry.merge(box(0.4, 6.0, 0.4, "hazard", center=(sx * w * 0.42, 3.0, 0)))
    gantry.merge(box(w * 0.9, 0.6, 0.6, "hazard", center=(0, 6.2, 0)))
    b.part("crane", gantry, offset=(0, b.slab_h, cz + d / 2 + 4.0))
    return {"role": "vehicles", "exit": [0.0, b.d / 2 + 2.0]}


def airfield(b):
    b.always(panel((0, 0.05, 0), (b.w * 0.48, 0, 0), (0, 0, b.d * 0.12), "pad"))  # strip under everything
    b.always(box(b.w * 0.96, 0.12, b.d * 0.24, {"default": "concrete", "top": "pad"}, center=(0, 0.06, b.d * 0.3)))
    stripes = Mesh()
    for i in range(8):  # runway centre line
        x = -b.w * 0.42 + i * b.w * 0.12
        stripes.merge(panel((x, 0.13, b.d * 0.3), (1.6, 0, 0), (0, 0, 0.2), "plaster"))
    b.always(stripes)
    # hangar: half-cylinder roof
    hw, hd = b.w * 0.42, b.d * 0.5
    hx, hz = -b.w * 0.22, -b.d * 0.18
    b.slab_h = 0.12
    if b.complete or b.ruined or b.stage > 0:
        k = 1.0 if b.complete else (0.4 if b.ruined else min(1.0, b.stage * 1.25))
        rad = hw / 2
        n = 8
        half = [(math.cos(math.pi * i / n) * rad, b.slab_h + math.sin(math.pi * i / n) * rad * 0.8 * k) for i in range(n + 1)]
        rings = [[(x, y, hz - hd / 2) for x, y in half], [(x, y, hz + hd / 2) for x, y in half]]
        mats = "roof_metal" if not b.ruined else "char"
        roof = loft(rings, mats, caps=(False, False))
        roof.merge(Mesh().poly([(x, y, hz - hd / 2) for x, y in half], "concrete", outward=(0, 1, hz)))
        if b.complete:
            roof.merge(Mesh().poly([(x * 0.98, y, hz + hd / 2 + 0.01) for x, y in half], "door", outward=(0, 1, hz)))
        b.mesh.merge(roof.transformed(translate(hx, 0, 0)))
        if b.stage < 1 and not b.ruined:
            b.planned.append(((hw, rad * 0.8, hd), (hx, b.slab_h, hz), rad * 0.8 * k))
    # control tower
    tx, tz = b.w * 0.3, -b.d * 0.25
    top = b.cyl(1.4, 1.2, 9.0, tx, tz, mat="concrete", sides=8, cap="concrete")
    if b.complete:
        b.mesh.merge(cylinder(2.0, 2.3, 2.2, "glass", 8, "y", (tx, top + 1.1, tz), cap_mats=("concrete", "roof_metal")))
        b.mesh.merge(cylinder(2.35, 2.35, 0.3, "team", 8, "y", (tx, top + 2.35, tz)))
    b.part("radar", box(2.4, 0.4, 0.15, "gunmetal").merge(box(0.12, 0.6, 0.12, "gunmetal", center=(0, -0.4, 0))),
           offset=(tx, top + 3.3, tz))
    b.insignia(hx, hz, b.slab_h + hw / 2 * 0.8, 2.0)
    return {"role": "aircraft", "exit": [0.0, b.d * 0.3]}


def shipyard(b):
    # the back half sits on land; the pier runs out over the water at +Z
    land_d = b.d * 0.45
    lz = -b.d / 2 + land_d / 2
    b.always(box(b.w - 0.3, 0.3, land_d, "concrete", center=(0, 0.15, lz)))
    b.slab_h = 0.3
    pier = Mesh()
    pier.merge(box(b.w * 0.25, 0.4, b.d * 0.55, {"default": "concrete", "top": "deck"},
                   center=(-b.w * 0.3, 0.6, b.d * 0.2)))
    pier.merge(box(b.w * 0.25, 0.4, b.d * 0.55, {"default": "concrete", "top": "deck"},
                   center=(b.w * 0.3, 0.6, b.d * 0.2)))
    for x in (-0.3, 0.3):
        for z in (0.0, 0.2, 0.4):
            pier.merge(cylinder(0.3, 0.3, 3.0, "concrete", 6, "y", (b.w * x, -0.9, b.d * z)))
    b.always(pier)
    top = b.block(b.w * 0.5, 5.0, land_d * 0.7, 0, lz, mats={"default": "roof_metal", "front": "concrete"})
    b.windows(b.w * 0.5, land_d * 0.7, 0, lz, 0.3, 1, 5.0, per_side=4, sides="f")
    b.team_band(b.w * 0.5, land_d * 0.7, 0, lz, top - 0.3)
    b.insignia(0, lz, top, 1.5)
    crane = Mesh()
    crane.merge(box(0.6, 12.0, 0.6, "hazard", center=(0, 6.0, 0)))
    crane.merge(box(0.5, 0.5, 14.0, "hazard", center=(0, 12.0, 4.0)))
    crane.merge(box(1.6, 1.4, 2.0, {"default": "panel", "front": "glass"}, center=(0, 11.0, -1.0)))
    crane.merge(cylinder(0.04, 0.04, 6.0, "gunmetal", 4, "y", (0, 9.0, 9.5)))
    b.part("crane", crane, offset=(b.w * 0.3, 0.8, b.d * 0.05))
    return {"role": "naval", "exit": [0.0, b.d / 2 + 4.0], "requires_shore": True, "water_side": "+z"}


def power_plant(b):
    b.slab()
    r = b.r
    for i, x in enumerate((-b.w * 0.22, b.w * 0.22) if b.footprint[0] >= 3 else (0,)):
        rings_y = [0.0, 0.45, 0.8, 1.0]
        radii = [1.0, 0.68, 0.72, 0.8]
        height = 11.0
        built = b._grow(height)
        if built > 0.1:
            k = built / height
            rings = [ring((x, b.slab_h + y * height * k, -b.d * 0.15), b.w * 0.17 * rr, b.w * 0.17 * rr, 12, "y")
                     for y, rr in zip(rings_y, radii)]
            cap = "char" if built >= height or b.ruined else "concrete"
            b.mesh.merge(loft(rings, "concrete", caps=(True, True), cap_mats=("concrete", cap)))
            if b.complete:
                b.mesh.merge(loft([ring((x, b.slab_h + height * 0.86, -b.d * 0.15), b.w * 0.124, b.w * 0.124, 12, "y"),
                                   ring((x, b.slab_h + height * 0.92, -b.d * 0.15), b.w * 0.127, b.w * 0.127, 12, "y")],
                                  "team", caps=(False, False)))
        if built < height - 0.1 and not b.ruined:
            b.planned.append(((b.w * 0.34, height, b.w * 0.34), (x, b.slab_h, -b.d * 0.15), built))
    top = b.block(b.w * 0.5, 3.0, b.d * 0.25, 0, b.d * 0.3, mats={"default": "panel"})
    for k in range(3):  # transformers
        b.detail(box(1.0, 1.6, 1.0, {"default": "gunmetal", "top": "hazard"},
                     center=(-b.w * 0.3 + k * b.w * 0.3, b.slab_h + 0.8, b.d * 0.12)))
    b.insignia(0, b.d * 0.3, top, 1.0)
    return {"role": "power", "exit": [0.0, b.d / 2 + 2.0]}


def refinery(b):
    b.slab()
    r = b.r
    tanks = [(-b.w * 0.25, -b.d * 0.22), (b.w * 0.05, -b.d * 0.25), (-b.w * 0.25, b.d * 0.12)]
    for x, z in tanks:
        top = b.cyl(2.2, 2.2, 4.5, x, z, mat="metal", sides=12, cap="roof_metal")
        if b.complete:
            b.mesh.merge(loft([ring((x, top - 1.0, z), 2.22, 2.22, 12, "y"), ring((x, top - 0.6, z), 2.22, 2.22, 12, "y")],
                              "team", caps=(False, False)))
    cx, cz = b.w * 0.3, b.d * 0.05
    top = b.cyl(0.9, 0.8, 14.0, cx, cz, mat="metal", sides=10, cap="gunmetal")  # distillation column
    if b.complete:
        for y in range(3, 14, 3):
            b.mesh.merge(cylinder(1.0, 1.0, 0.3, "gunmetal", 10, "y", (cx, b.slab_h + y, cz)))
        b.mesh.merge(cylinder(0.25, 0.2, 4.0, "rust", 6, "y", (cx + 1.5, b.slab_h + 2.0, cz + 1.5)))
        b.mesh.merge(cylinder(0.12, 0.08, 3.0, "gunmetal", 6, "y", (cx + 1.5, b.slab_h + 5.5, cz + 1.5), cap_mats=("gunmetal", "glow")))
        for (x0, z0) in tanks:  # pipes from the column to each tank
            dx, dz = cx - x0, cz - z0
            length = math.hypot(dx, dz)
            pipe = cylinder(0.18, 0.18, length, "rust", 6, "z", (0, 0, length / 2))
            b.mesh.merge(pipe.transformed(translate(x0, b.slab_h + 1.2, z0), rot_y(math.atan2(dx, dz))))
    top2 = b.block(b.w * 0.3, 3.0, b.d * 0.2, b.w * 0.15, b.d * 0.33, mats={"default": "plaster"})
    b.windows(b.w * 0.3, b.d * 0.2, b.w * 0.15, b.d * 0.33, b.slab_h, 1, 3.0, per_side=2, sides="f")
    b.door(b.w * 0.25, b.d * 0.33 + b.d * 0.1, b.slab_h, 1.2, 2.2)
    b.insignia(b.w * 0.15, b.d * 0.33, top2, 0.9)
    return {"role": "resources", "exit": [b.w * 0.25, b.d / 2 + 2.0], "accepts": ["ore", "crystal", "oil"]}


def radar(b):
    b.slab()
    top = b.block(b.w * 0.55, 3.0, b.d * 0.55, 0, 0, mats={"default": "concrete"})
    b.door(0, b.d * 0.275, b.slab_h, 1.2, 2.2)
    b.team_band(b.w * 0.55, b.d * 0.55, 0, 0, top - 0.25, 0.25)
    mast_top = b.cyl(0.35, 0.25, 4.0, 0, 0, y0=top, mat="gunmetal", sides=8, cap="gunmetal")
    dish = Mesh()
    dish.merge(sphere(2.2, "metal", 3, 10, (0, 0, 0), (1, 1, 0.35), hemisphere=True).transformed(rot_x(-math.pi / 2 + 0.4)))
    dish.merge(cylinder(0.06, 0.06, 1.8, "gunmetal", 5, "z", (0, 0.5, 0.8)))
    b.part("dish", dish, offset=(0, mast_top + 0.6, 0))
    return {"role": "radar", "exit": [0.0, b.d / 2 + 1.5]}


def bunker(b):
    b.slab(margin=0.1)
    built = b._grow(1.8)
    if built > 0.05:
        mats = {"default": "concrete", "top": "rubble" if b.ruined else ("grass" if b.r.random() < 0.5 else "concrete")}
        b.mesh.merge(box(b.w * 0.85, built, b.d * 0.85, mats, center=(0, b.slab_h + built / 2, 0), top=(0.75, 0.75)))
    if built < 1.75 and not b.ruined:
        b.planned.append(((b.w * 0.85, 1.8, b.d * 0.85), (0, b.slab_h, 0), built))
    if b.complete:
        for k in range(3):  # firing slits on three sides
            a = k * math.pi / 2
            slit = panel((0, b.slab_h + 1.2, b.d * 0.36 + 0.02), (0.7, 0, 0), (0, 0.12, 0.03), "char")
            b.mesh.merge(slit.transformed(rot_y(a)))
        b.mesh.merge(_sandbags(b.w * 0.5, b.d * 0.5, 1.5))
    return {"role": "defence", "exit": [0.0, b.d / 2 + 1.0], "garrison": 4}


def gun_turret(b):
    b.slab(margin=0.1)
    top = b.cyl(b.w * 0.36, b.w * 0.3, 1.5, 0, 0, mat="concrete", sides=8, cap="panel")
    tur = Mesh()
    tur.merge(box(1.6, 0.9, 2.0, {"default": "paint", "top": "panel"}, center=(0, 0.45, 0), top=(0.85, 0.8)))
    tur.merge(cylinder(0.85, 0.85, 0.15, "team", 8, "y", (0, 0.08, 0)))
    gun = cylinder(0.09, 0.08, 3.2, "gunmetal", 6, "z", (0, 0, 1.6))
    gun.merge(box(0.5, 0.4, 0.4, "panel", center=(0, 0, 0)))
    b.part("turret", tur, offset=(0, top, 0))
    b.part("gun", gun, offset=(0, 0.5, 0.9), rot=(-0.05, 0, 0))  # re-parented to the turret in build()
    return {"role": "defence", "exit": None, "_gun_parent": "turret"}


def watchtower(b):
    b.slab(margin=0.6)
    h = 6.0
    built = b._grow(h)
    s = b.w * 0.3
    for sx in (-1, 1):
        for sz in (-1, 1):
            if built > 0.05:
                b.mesh.merge(box(0.18, built, 0.18, "planks", center=(sx * s, b.slab_h + built / 2, sz * s)))
    if built < h - 0.05 and not b.ruined:
        b.planned.append(((2 * s, h, 2 * s), (0, b.slab_h, 0), built))
    if b.complete:
        b.mesh.merge(box(2 * s + 0.6, 0.15, 2 * s + 0.6, "planks", center=(0, h, 0)))
        for k in range(4):
            rail = box(2 * s + 0.6, 0.9, 0.08, "planks", center=(0, h + 0.5, s + 0.27))
            b.mesh.merge(rail.transformed(rot_y(k * math.pi / 2)))
        b.mesh.merge(extrude([(-s - 0.6, h + 2.2), (s + 0.6, h + 2.2), (0, h + 3.0)], 2 * s + 1.2, "roof_metal"))
        for sx in (-1, 1):
            for sz in (-1, 1):
                b.mesh.merge(box(0.12, 2.2, 0.12, "planks", center=(sx * s, h + 1.1, sz * s)))
        b.mesh.merge(box(0.3, 0.3, 0.4, {"default": "gunmetal", "front": "glow"}, center=(s * 0.6, h + 1.4, s * 0.8)))
    return {"role": "defence", "exit": None, "sight_bonus": True}


def wall(b):
    h = 3.0
    built = b._grow(h)
    if built > 0.05:
        b.mesh.merge(box(b.w, built, 0.8, {"default": "concrete", "top": "rubble" if b.ruined else "concrete"},
                         center=(0, built / 2, 0), top=(1.0, 0.7)))
    if built < h - 0.05 and not b.ruined:
        b.planned.append(((b.w, h, 0.8), (0, 0, 0), built))
    if b.complete:
        b.mesh.merge(box(b.w + 0.02, 0.3, 0.72, "team", center=(0, h * 0.75, 0), top=(1.0, 0.95)))
    b.slab_h = 0.0
    return {"role": "wall", "exit": None, "connects": ["-x", "+x"]}


def gate(b):
    h = 4.0
    for sx in (-1, 1):
        b.slab_h = 0.0
        b.block(1.2, h, 1.2, sx * (b.w / 2 - 0.6), 0, y0=0.0, mats={"default": "concrete", "top": "team"})
    door = box(b.w - 2.4, h * 0.8, 0.3, {"default": "door", "top": "hazard"}, center=(0, h * 0.4, 0))
    b.part("door", door, offset=(0, 0, 0))
    return {"role": "gate", "exit": None, "connects": ["-x", "+x"], "door_open_offset": [b.w - 2.4, 0, 0]}


def depot(b):
    b.slab()
    w, d = b.w * 0.8, b.d * 0.55
    top = b.block(w, 4.5, d, 0, -b.d * 0.15, mats={"default": "roof_metal", "front": "concrete"})
    b.gable_roof(w, d, top, 1.6, "roof_metal", along="x")
    b.door(-w * 0.2, -b.d * 0.15 + d / 2, b.slab_h, 3.5, 3.8)
    b.team_band(w, d, 0, -b.d * 0.15, top - 0.3)
    if b.complete:
        rr = random.Random(f"depot-crates-{b.seed}")
        for _ in range(6):
            s = rr.uniform(0.9, 1.2)
            b.mesh.merge(box(s, s, s, "crate", center=(rr.uniform(-b.w * 0.4, b.w * 0.4), b.slab_h + s / 2,
                                                       rr.uniform(b.d * 0.2, b.d * 0.42))))
    return {"role": "storage", "exit": [-w * 0.2, b.d / 2 + 2.0]}


def lab(b):
    b.slab()
    w, d = b.w * 0.75, b.d * 0.5
    top = b.block(w, 3.5, d, 0, b.d * 0.12, mats={"default": "plaster"})
    b.windows(w, d, 0, b.d * 0.12, b.slab_h, 1, 3.5, per_side=4, sides="flr", mat="glass", w=1.3, h=1.4)
    b.door(0, b.d * 0.12 + d / 2, b.slab_h, 1.6, 2.4)
    b.team_band(w, d, 0, b.d * 0.12, top - 0.25, 0.25)
    dtop = b.cyl(b.w * 0.24, b.w * 0.24, 2.0, 0, -b.d * 0.22, mat="concrete", sides=12, cap="concrete")
    if b.complete:
        b.mesh.merge(sphere(b.w * 0.24, "glass", 4, 12, (0, dtop, -b.d * 0.22), hemisphere=True))
        b.mesh.merge(cylinder(0.05, 0.03, 4.0, "gunmetal", 5, "y", (w * 0.4, top + 2.0, b.d * 0.12)))
        b.mesh.merge(panel((-w * 0.25, top + 0.02, b.d * 0.12), (1.3, 0, 0), (0, 0, 0.9), "solar"))
    return {"role": "research", "exit": [0.0, b.d / 2 + 2.0]}


def house(b):
    b.slab(margin=0.8)
    w, d = b.w * 0.62, b.d * 0.55
    wall_mat = b.r.choice(["plaster", "brick", "planks", "stone"])
    top = b.block(w, 2.8 * b.r.choice([1, 1, 2]), d, 0, 0, mats={"default": wall_mat})
    floors = int(round((top - b.slab_h) / 2.8))
    b.windows(w, d, 0, 0, b.slab_h, floors, 2.8, per_side=2, sides="fblr", w=0.8, h=1.0)
    b.door(w * 0.25, d / 2, b.slab_h, 0.9, 2.0, mat="door")
    b.gable_roof(w, d, top, 1.8, b.r.choice(["roof_tile", "roof_tile", "roof_metal"]), along=b.r.choice(["x", "z"]))
    b.detail(box(0.5, 1.2, 0.5, "brick", center=(-w * 0.3, top + 1.2, -d * 0.2)))  # chimney
    return {"role": "civilian", "exit": [w * 0.25, d / 2 + 1.5], "neutral": True}


def apartment(b):
    b.slab(margin=0.5)
    w, d = b.w * 0.8, b.d * 0.7
    floors = b.r.randint(3, 6)
    top = b.block(w, floors * 3.0, d, 0, 0, mats={"default": b.r.choice(["concrete", "plaster", "brick"])},
                  roof_mat="concrete")
    b.windows(w, d, 0, 0, b.slab_h, floors, 3.0, per_side=5, sides="fblr", w=1.0, h=1.3)
    b.door(0, d / 2, b.slab_h, 1.6, 2.4)
    if b.complete:
        b.mesh.merge(box(w * 0.25, 2.0, d * 0.25, {"default": "concrete", "top": "roof_metal"},
                         center=(-w * 0.25, top + 1.0, 0)))  # stair/lift house
        b.mesh.merge(box(1.4, 1.2, 1.4, "metal", center=(w * 0.25, top + 0.6, -d * 0.2)))  # water tank
    return {"role": "civilian", "exit": [0.0, d / 2 + 1.5], "neutral": True, "garrison": 10}


def _sandbags(x, z, length):
    m = Mesh()
    segs = max(2, int(length))
    for i in range(segs):
        m.merge(box(length / segs + 0.05, 0.9, 0.6, "sandbag", center=(x - length / 2 + (i + 0.5) * length / segs, 0.75, z),
                    top=(0.95, 0.7)))
    return m


BUILDINGS = {
    # name: (generator, footprint in tiles (x, z))
    "hq": (hq, (4, 4)), "barracks": (barracks, (3, 3)), "factory": (factory, (4, 5)), "airfield": (airfield, (6, 4)),
    "shipyard": (shipyard, (5, 5)), "power_plant": (power_plant, (3, 3)), "refinery": (refinery, (4, 4)),
    "radar": (radar, (2, 2)), "bunker": (bunker, (1, 1)), "gun_turret": (gun_turret, (1, 1)),
    "watchtower": (watchtower, (1, 1)), "wall": (wall, (1, 1)), "gate": (gate, (2, 1)), "depot": (depot, (3, 2)),
    "lab": (lab, (3, 3)), "house": (house, (2, 2)), "apartment": (apartment, (3, 2)),
}


def build(name, seed=0, stage=1.0, ruined=False):
    """Model for building `name` at a construction `stage` (0..1), or its ruin."""
    try:
        fn, footprint = BUILDINGS[name]
    except KeyError:
        raise ValueError(f"unknown building {name!r}: use one of {sorted(BUILDINGS)}") from None
    b = _Builder(name, seed, footprint, stage, ruined)
    meta = fn(b)
    gun_parent = meta.pop("_gun_parent", None)
    model = b.model(meta)
    if gun_parent and "gun" in model.parts:  # re-parent the turret's gun
        gun = model.parts.pop("gun")
        model.add("gun", gun.mesh, gun.offset, gun.rot, gun_parent)
    return model


def stages(name, seed=0, steps=STAGES, ruin=True):
    """[(label, model)] for every construction step, then the ruin."""
    out = [(("complete" if s >= 1 else f"stage{int(s * 100)}"), build(name, seed, s)) for s in steps]
    if ruin:
        out.append(("ruin", build(name, seed, ruined=True)))
    return out
