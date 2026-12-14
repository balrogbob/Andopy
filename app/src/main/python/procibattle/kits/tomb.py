"""Pyramids and tombs you can walk through, built from the plans of
procibattle.tombplan in the "tomb" atlas.

  pyramid    stepped (tiers of rough core blocks, entered at the foot),
             smooth (cased in white limestone, entered up a stair on the
             front face) and great (bigger, with a grand gallery; most of its
             casing robbed). The outside and every passage and chamber
             inside, cut as one.
  tomb       rock_cut (in a cliff: descending passages, a well shaft, a
             pillared hall, a turn, a pillared burial chamber), mastaba (a
             bench-shaped chapel over a stairway down to the burial chamber)
             and sunken (a stair cut down from the sand to sealed doors).
  outside    the outside alone (a pyramid, a cliff with its tomb door, a
             mastaba, the stair in the sand): cheap, for maps and distance.
  furniture  every piece on its own: sarcophagi, coffins, canopic chests and
             jars, statues, shrines, offering tables, braziers, columns,
             funerary beds, chairs, model boats, chests of gold...

Inside, the rooms are cut out of solid stone: walls stand wherever a room
meets anything but itself, and the ways between storeys are sloping
passages (3 m up over 6 m, about 27 degrees) whose roofs follow their floors;
the grand gallery's roof is corbelled, each course stepping in. Doors are
stone slabs that slide aside, dropping portcullis slabs, secret doors (a
piece of wall that turns), plastered seals stamped all over (meta["seals"]:
break them) and granite plugs wedged in a passage (meta["plugs"]).

Traps (meta["traps"]: kind, the trigger rectangle, the parts and joints):
pit (trapdoors over a pit of spikes), spikes (they come up out of the floor),
darts (from slots in both walls when the plate is trodden on: "emitters"),
blade (a pendulum swings across the passage), crusher (a block drops from
the roof) and boulder (it drops from a recess over the top of a slope and
rolls down it: "path").

Parts are named by storey like the walkable kit's ("f2_walls", "b1_floor",
"f3_ramp_1", "f3_door_2", "f3_trap_1_leaf_a", "f3_room5/..."); the outside
is "outside_*". cutaway(model, level) opens a storey from above. meta: the
plan, rooms, doors, links (the slopes, bottom and top), traps, plugs, seals,
secrets, chambers (role -> room), entrances, shape and spots: entrance,
burial (by the sarcophagus), loot (treasure), guard (posts by the doors of
the chambers) and work. cutaway() also drops the roofs of the slopes.
"""

import functools
import math

from .. import assembly as asm
from .. import plan as P
from .. import tombplan as TP
from ..mesh import (Mesh, _cells, box, compose, cross, cylinder, dot, flat_poly, normalize, rot_x, rot_y,
                    rot_z, sphere, sub, translate, wall)
from ..registry import Param, register
from . import houses as H
from . import walkable as W

LAYOUT = "tomb"
C, STOREY = TP.C, TP.H
DOOR_W, DOOR_H = 1.6, 2.1
FRAME = 0.5        # depth of a door frame through the wall
CORBEL = {"base": 2.4, "inset": 0.09, "rise": 6.0 / 7, "n": 7}   # a grand gallery's roof


def _one(name, mesh_, kind="furniture", **meta):
    return H.one(name, mesh_, kind, LAYOUT, **meta)


# --------------------------------------------------------------------------- furniture

def sarcophagus(stone="granite_red"):
    """A stone chest with a painted coffin inside; its lid slides off along x."""
    m = H.model("sarcophagus", "furniture", LAYOUT)
    b = Mesh()
    b.merge(box(1.3, 0.12, 2.5, stone, center=(0.0, 0.06, 0.0)))
    for x in (-0.55, 0.55):
        b.merge(box(0.14, 1.0, 2.3, stone, center=(x, 0.6, 0.0)))
    for z in (-1.08, 1.08):
        b.merge(box(1.1, 1.0, 0.14, stone, center=(0.0, 0.6, z)))
    b.merge(box(0.96, 0.1, 2.02, stone, center=(0.0, 0.15, 0.0)))
    coffin = box(0.7, 0.4, 1.9, {"top": "coffin_paint", "default": "gold_leaf"}, center=(0.0, 0.4, 0.0),
                 top=(0.85, 0.95))
    coffin.merge(sphere(0.2, "gold_leaf", 4, 8, (0.0, 0.62, -0.72), (1.0, 0.6, 1.2)))
    b.merge(coffin)
    lid = box(1.34, 0.22, 2.4, {"top": "hieroglyphs", "default": stone}, center=(0.0, 0.11, 0.0), top=(0.92, 0.96))
    m.add("body", b)
    m.add("lid", lid, (0.0, 1.1, 0.0), parent="body")
    H.joint(m, "lid", "x", 0.0, 1.35, kind="slide")
    return m


def sarcophagus_open():
    """A plain stone chest, its lid broken and pushed aside: empty (a decoy, or robbed)."""
    m = Mesh()
    m.merge(box(1.2, 0.12, 2.4, "granite_dark", center=(0.0, 0.06, 0.0)))
    for x in (-0.5, 0.5):
        m.merge(box(0.14, 0.95, 2.2, "granite_dark", center=(x, 0.55, 0.0)))
    for z in (-1.03, 1.03):
        m.merge(box(1.0, 0.95, 0.14, "granite_dark", center=(0.0, 0.55, z)))
    m.merge(box(1.2, 0.2, 1.4, "granite_dark", center=(0.0, 0.0, 0.0)).transformed(
        compose(translate(1.1, 0.5, 0.3), rot_z(0.5))))
    m.merge(box(1.2, 0.2, 0.9, "granite_dark", center=(0.0, 0.1, 0.0)).transformed(compose(translate(-0.9, 0.0, -1.4),
                                                                                        rot_y(0.3))))
    return _one("sarcophagus_open", m)


def canopic_chest():
    """A gilded chest on a sledge, four jars' lids showing in its top."""
    m = Mesh()
    m.merge(box(1.0, 0.1, 1.0, "dark_wood", center=(0.0, 0.05, 0.0)))
    m.merge(box(0.8, 0.7, 0.8, {"top": "alabaster", "default": "gold_leaf"}, center=(0.0, 0.45, 0.0)))
    for x in (-0.18, 0.18):
        for z in (-0.18, 0.18):
            m.merge(sphere(0.11, "alabaster", 3, 6, (x, 0.83, z), (1.0, 0.9, 1.0)))
    m.merge(box(0.9, 0.08, 0.9, "frieze", center=(0.0, 0.84, 0.0), top=(0.8, 0.8)))
    return _one("canopic_chest", m)


def canopic_jars():
    """Four alabaster jars on a low table."""
    m = Mesh()
    m.merge(box(1.0, 0.35, 0.5, "dark_wood", center=(0.0, 0.175, 0.0)))
    for k, x in enumerate((-0.36, -0.12, 0.12, 0.36)):
        m.merge(cylinder(0.08, 0.1, 0.32, "alabaster", 8, "y", (x, 0.51, 0.0)))
        m.merge(sphere(0.085, ["gold_leaf", "faience", "alabaster", "lapis"][k], 3, 6, (x, 0.72, 0.0)))
    return _one("canopic_jars", m)


def jar():
    """A tall storage jar of red clay, stoppered."""
    m = Mesh()
    m.merge(sphere(0.28, "terracotta", 5, 8, (0.0, 0.42, 0.0), (1.0, 1.4, 1.0)))
    m.merge(cylinder(0.12, 0.1, 0.2, "terracotta", 8, "y", (0.0, 0.88, 0.0)))
    m.merge(cylinder(0.12, 0.12, 0.05, "mud_brick", 8, "y", (0.0, 1.0, 0.0)))
    m.merge(cylinder(0.06, 0.12, 0.08, "terracotta", 8, "y", (0.0, 0.04, 0.0)))
    return _one("jar", m)


def jars():
    """A huddle of jars of different sizes."""
    m = Mesh()
    for x, z, s, mat in ((-0.3, 0.0, 1.0, "terracotta"), (0.25, -0.15, 0.75, "terracotta"),
                         (0.15, 0.3, 0.6, "alabaster"), (-0.1, -0.4, 0.55, "faience")):
        m.merge(sphere(0.24 * s, mat, 4, 8, (x, 0.32 * s, z), (1.0, 1.35, 1.0)))
        m.merge(cylinder(0.09 * s, 0.08 * s, 0.14 * s, mat, 6, "y", (x, 0.68 * s, z)))
    return _one("jars", m)


def chest(gilded=True):
    """A chest with a curved lid: gilded, or plain wood with ivory inlay; the lid lifts."""
    m = H.model("chest" if gilded else "chest_plain", "furniture", LAYOUT)
    skin = "gold_leaf" if gilded else "dark_wood"
    b = box(0.9, 0.55, 0.55, {"front": "frieze" if gilded else "oak", "default": skin}, center=(0.0, 0.35, 0.0))
    for x in (-0.4, 0.4):
        for z in (-0.22, 0.22):
            b.merge(box(0.06, 0.1, 0.06, skin, center=(x, 0.05, z)))
    lid = box(0.92, 0.12, 0.57, skin, center=(0.0, 0.06, 0.285), top=(1.0, 0.7))
    m.add("body", b)
    m.add("lid", lid, (0.0, 0.62, -0.285), parent="body")
    H.joint(m, "lid", "x", 0.0, -1.2)
    return m


def chest_plain():
    return chest(False)


def gold_heap():
    """Coins and cups and bars heaped on the floor."""
    m = Mesh()
    m.merge(sphere(0.55, "gold_pile", 4, 8, (0.0, 0.0, 0.0), (1.0, 0.45, 0.8)))
    for k, (x, z) in enumerate(((0.4, 0.2), (-0.35, 0.25), (0.1, -0.35))):
        m.merge(box(0.22, 0.08, 0.1, "gold", center=(x, 0.05 + 0.04 * k, z)))
    m.merge(cylinder(0.06, 0.09, 0.14, "gold", 8, "y", (-0.1, 0.3, 0.05)))
    m.merge(sphere(0.06, "gem_red", 2, 5, (0.25, 0.18, -0.05)))
    m.merge(sphere(0.05, "gem_blue", 2, 5, (-0.2, 0.2, -0.15)))
    return _one("gold_heap", m)


def _figure(m, mat, trim, seated=False, staff=True, s=1.0):
    """A standing (or seated) figure in a tall headdress, arms at its sides; its front is +z."""
    if seated:
        m.merge(box(0.7 * s, 0.55 * s, 0.75 * s, mat, center=(0.0, 0.275 * s, 0.0)))     # the throne
        m.merge(box(0.42 * s, 0.6 * s, 0.32 * s, mat, center=(0.0, 0.85 * s, -0.12 * s)))  # torso
        m.merge(box(0.4 * s, 0.16 * s, 0.5 * s, mat, center=(0.0, 0.63 * s, 0.1 * s)))     # lap
        for x in (-0.11, 0.11):
            m.merge(box(0.13 * s, 0.6 * s, 0.14 * s, mat, center=(x * s, 0.3 * s, 0.38 * s)))
        top = 1.15 * s
    else:
        m.merge(box(0.5 * s, 0.15 * s, 0.7 * s, mat, center=(0.0, 0.075 * s, 0.0)))      # base
        m.merge(box(0.14 * s, 0.9 * s, 0.16 * s, mat, center=(-0.1 * s, 0.6 * s, 0.05 * s)))
        m.merge(box(0.14 * s, 0.9 * s, 0.16 * s, mat, center=(0.1 * s, 0.6 * s, -0.08 * s)))
        m.merge(box(0.36 * s, 0.28 * s, 0.22 * s, trim, center=(0.0, 1.12 * s, 0.0), top=(0.8, 1.0)))  # kilt
        m.merge(box(0.4 * s, 0.55 * s, 0.24 * s, mat, center=(0.0, 1.5 * s, 0.0), top=(1.1, 0.9)))   # torso
        top = 1.78 * s
    m.merge(sphere(0.13 * s, mat, 4, 6, (0.0, top + 0.12 * s, 0.02 * s), (0.9, 1.1, 1.0)))
    m.merge(box(0.3 * s, 0.34 * s, 0.26 * s, trim, center=(0.0, top + 0.12 * s, -0.04 * s), top=(0.6, 0.8)))
    m.merge(box(0.18 * s, 0.3 * s, 0.2 * s, trim, center=(0.0, top + 0.42 * s, -0.04 * s), top=(0.5, 0.6)))
    for x in (-0.24, 0.24):
        arm_y = (0.62 if seated else 1.35) * s
        m.merge(box(0.1 * s, 0.5 * s, 0.12 * s, mat, center=(x * s, arm_y, (0.05 if seated else 0.0) * s)))
    if staff and not seated:
        m.merge(cylinder(0.025 * s, 0.025 * s, 1.9 * s, "gold", 5, "y", (0.33 * s, 0.95 * s, 0.12 * s)))
    return m


def statue():
    """A guardian standing on a block, in black stone picked out in gold, a staff in its hand."""
    return _one("statue", _figure(Mesh(), "basalt", "gold_leaf"))


def statue_seated():
    """A figure seated on a block throne, in limestone painted and worn."""
    return _one("statue_seated", _figure(Mesh(), "limestone", "lapis", seated=True, s=1.2))


def guardian_beast():
    """A long-eared beast lying on a gilded shrine box (an invented guardian)."""
    m = Mesh()
    m.merge(box(1.3, 0.7, 0.6, {"front": "frieze", "back": "frieze", "default": "gold_leaf"},
                center=(0.0, 0.35, 0.0)))
    m.merge(box(1.0, 0.3, 0.38, "basalt", center=(-0.05, 0.86, 0.0)))   # body
    for x in (0.35, 0.5):
        m.merge(box(0.08, 0.06, 0.1, "basalt", center=(x + 0.05, 0.74, 0.08 if x > 0.4 else -0.08)))
    m.merge(box(0.22, 0.4, 0.2, "basalt", center=(0.42, 1.06, 0.0)))   # chest and neck
    m.merge(box(0.26, 0.14, 0.12, "basalt", center=(0.6, 1.22, 0.0)))  # snout
    for z in (-0.05, 0.05):
        m.merge(box(0.05, 0.22, 0.06, "basalt", center=(0.45, 1.38, z), top=(0.3, 0.5)))  # ears
    m.merge(box(0.5, 0.05, 0.06, "basalt", center=(-0.6, 0.73, 0.0)))   # tail
    m.merge(box(0.08, 0.05, 0.16, "gold_leaf", center=(0.42, 1.18, 0.0)))  # collar
    return _one("guardian_beast", m)


def shrine():
    """A gilded shrine cabinet with doors that open."""
    m = H.model("shrine", "furniture", LAYOUT)
    b = Mesh()
    b.merge(box(1.4, 0.1, 1.0, "dark_wood", center=(0.0, 0.05, 0.0)))
    for x in (-0.65, 0.65):
        b.merge(box(0.1, 1.9, 0.9, "gold_leaf", center=(x, 1.05, 0.0)))
    b.merge(box(1.4, 0.1, 0.9, "gold_leaf", center=(0.0, 0.15, 0.0)))
    b.merge(box(1.3, 1.8, 0.08, {"front": "hieroglyphs", "default": "gold_leaf"}, center=(0.0, 1.05, -0.41)))
    b.merge(box(1.5, 0.3, 1.05, {"default": "gold_leaf", "front": "frieze"}, center=(0.0, 2.1, 0.0),
                top=(1.0, 0.7)))
    b.merge(_figure(Mesh(), "gold_leaf", "lapis", s=0.45).transformed(translate(0.0, 0.2, -0.1)))
    m.add("body", b)
    for k, x in enumerate((-0.6, 0.6)):
        leaf = box(0.6, 1.75, 0.05, {"front": "hieroglyphs", "default": "gold_leaf"},
                   center=(0.3 if x < 0 else -0.3, 0.0, 0.0))
        m.add(f"door_{'lr'[k]}", leaf, (x, 1.05, 0.45), parent="body")
        H.joint(m, f"door_{'lr'[k]}", "y", 0.0, -1.6 if x < 0 else 1.6)
    return m


def offering_table():
    """A low stone table heaped with bread, fruit and jars."""
    m = Mesh()
    m.merge(box(1.2, 0.55, 0.7, {"top": "alabaster", "default": "limestone"}, center=(0.0, 0.275, 0.0)))
    for x, z, r, mat in ((-0.35, 0.1, 0.1, "wood_light"), (0.0, -0.1, 0.12, "cloth_red"),
                         (0.35, 0.1, 0.08, "gold")):
        m.merge(sphere(r, mat, 3, 6, (x, 0.55 + r * 0.7, z)))
    m.merge(cylinder(0.06, 0.08, 0.25, "alabaster", 6, "y", (0.42, 0.68, -0.18)))
    return _one("offering_table", m)


def brazier():
    """A bronze bowl of fire on a tripod."""
    m = Mesh()
    for k in range(3):
        a = k * math.tau / 3
        m.merge(cylinder(0.025, 0.02, 0.95, "bronze", 4, "y", (math.cos(a) * 0.2, 0.47, math.sin(a) * 0.2)))
    m.merge(cylinder(0.32, 0.18, 0.22, "bronze", 10, "y", (0.0, 1.0, 0.0)))
    m.merge(sphere(0.22, "fire", 3, 6, (0.0, 1.15, 0.0), (1.0, 1.3, 1.0)))
    return _one("brazier", m, kind="light")


def torch():
    """A torch in a bronze bracket on a wall (back on z = 0), flame alight."""
    m = Mesh()
    m.merge(box(0.12, 0.3, 0.06, "bronze", center=(0.0, 1.7, 0.03)))
    m.merge(cylinder(0.035, 0.045, 0.55, "dark_wood", 5, "y", (0.0, 1.85, 0.18)).transformed(
        compose(translate(0.0, 1.85, 0.18), rot_x(0.35), translate(0.0, -1.85, -0.18))))
    m.merge(sphere(0.09, "fire", 3, 6, (0.0, 2.17, 0.29), (1.0, 1.6, 1.0)))
    return _one("torch", m, kind="light")


def column():
    """A lotus column: a bundled shaft, a flaring capital, an abacus block."""
    m = Mesh()
    m.merge(cylinder(0.42, 0.42, 0.15, "limestone", 10, "y", (0.0, 0.075, 0.0)))
    m.merge(cylinder(0.3, 0.27, 2.75, "column_lotus", 12, "y", (0.0, 1.5, 0.0)))
    m.merge(cylinder(0.28, 0.45, 0.5, "faience", 12, "y", (0.0, 3.1, 0.0)))
    m.merge(box(0.8, 0.25, 0.8, "limestone", center=(0.0, 3.47, 0.0)))
    return _one("column", m, height=3.6)


def obelisk():
    """A tall tapering needle of granite with a gilded tip, on a plinth (outside)."""
    m = Mesh()
    m.merge(box(1.6, 0.6, 1.6, "granite_red", center=(0.0, 0.3, 0.0)))
    m.merge(box(0.9, 8.0, 0.9, {"front": "hieroglyphs", "back": "hieroglyphs", "default": "granite_red"},
                center=(0.0, 4.6, 0.0), top=(0.65, 0.65)))
    m.merge(box(0.585, 0.6, 0.585, "gold_leaf", center=(0.0, 8.9, 0.0), top=(0.02, 0.02)))
    return _one("obelisk", m, height=9.2)


def funerary_bed():
    """A long bed on beast legs, a linen-wrapped figure laid on it."""
    m = Mesh()
    m.merge(box(0.9, 0.08, 2.0, "gold_leaf", center=(0.0, 0.62, 0.0)))
    for x in (-0.38, 0.38):
        for z in (-0.9, 0.9):
            m.merge(box(0.08, 0.6, 0.1, "gold_leaf", center=(x, 0.3, z)))
        m.merge(box(0.1, 0.35, 0.1, "gold_leaf", center=(x, 0.9, -1.02)))
        m.merge(sphere(0.09, "gold_leaf", 3, 6, (x, 1.1, -1.05)))
    m.merge(sphere(0.3, "linen_wrap", 4, 8, (0.0, 0.8, 0.1), (0.8, 0.45, 2.6)))
    m.merge(sphere(0.14, "linen_wrap", 3, 6, (0.0, 0.82, -0.72)))
    return _one("funerary_bed", m)


def mummy():
    """A figure wrapped in linen, lying on the floor (head toward -z)."""
    m = Mesh()
    m.merge(sphere(0.28, "linen_wrap", 4, 8, (0.0, 0.18, 0.1), (0.85, 0.55, 2.8)))
    m.merge(sphere(0.13, "linen_wrap", 3, 6, (0.0, 0.17, -0.75)))
    return _one("mummy", m)


def chair():
    """A gilded chair with beast legs and an inlaid back."""
    m = Mesh()
    m.merge(box(0.55, 0.06, 0.5, "gold_leaf", center=(0.0, 0.45, 0.0)))
    for x in (-0.23, 0.23):
        for z in (-0.2, 0.2):
            m.merge(box(0.06, 0.45, 0.06, "gold_leaf", center=(x, 0.225, z)))
    m.merge(box(0.55, 0.6, 0.06, {"front": "tomb_paint", "default": "gold_leaf"}, center=(0.0, 0.8, -0.23)))
    return _one("chair", m)


def stool():
    m = Mesh()
    m.merge(box(0.45, 0.05, 0.4, "dark_wood", center=(0.0, 0.4, 0.0)))
    for x in (-0.18, 0.18):
        m.merge(box(0.05, 0.4, 0.34, "dark_wood", center=(x, 0.2, 0.0)))
    return _one("stool", m)


def model_boat():
    """A model boat on a stand: a hull upswept at both ends, a cabin, oars."""
    m = Mesh()
    m.merge(box(0.6, 0.5, 0.3, "dark_wood", center=(0.0, 0.25, 0.0)))
    hull = Mesh()
    hull.merge(box(0.36, 0.14, 1.6, "ochre_plaster", center=(0.0, 0.6, 0.0), top=(1.2, 1.1)))
    for z in (-0.85, 0.85):
        hull.merge(box(0.1, 0.35, 0.18, "ochre_plaster", center=(0.0, 0.78, z)))
    hull.merge(box(0.25, 0.2, 0.4, "tomb_paint", center=(0.0, 0.77, 0.1)))
    for k in range(4):
        hull.merge(box(0.6, 0.02, 0.02, "wood_light", center=(0.0, 0.66, -0.5 + k * 0.33)))
    m.merge(hull)
    return _one("model_boat", m)


def baskets():
    """Woven baskets and bundles of grain."""
    m = Mesh()
    for x, z, s in ((-0.25, 0.0, 1.0), (0.25, 0.15, 0.8), (0.05, -0.3, 0.7)):
        m.merge(cylinder(0.22 * s, 0.17 * s, 0.4 * s, "sacks", 8, "y", (x, 0.2 * s, z)))
    m.merge(cylinder(0.12, 0.12, 0.7, "dry_grass", 6, "x", (0.0, 0.12, 0.35)))
    return _one("baskets", m)


def rubble():
    """Broken blocks and chips, a basket and a mallet: work never finished."""
    m = Mesh()
    for k, (x, z, s) in enumerate(((0.0, 0.0, 0.7), (0.5, 0.3, 0.45), (-0.45, 0.25, 0.4), (0.2, -0.45, 0.5))):
        m.merge(box(s, s * 0.7, s * 0.9, "limestone_blocks", center=(x, s * 0.35, z)).transformed(
            compose(translate(x, 0.0, z), rot_y(k * 0.7), translate(-x, 0.0, -z))))
    m.merge(sphere(0.6, "rubble", 3, 6, (-0.2, 0.0, -0.3), (1.0, 0.4, 0.8)))
    m.merge(cylinder(0.05, 0.05, 0.4, "wood_light", 5, "x", (0.6, 0.06, -0.35)))
    m.merge(box(0.12, 0.12, 0.2, "wood_light", center=(0.85, 0.06, -0.35)))
    return _one("rubble", m)


def plug_block():
    """A granite plug, cut to fill a passage (2 m by 2.4 m, 1.2 m long)."""
    return _one("plug_block", box(1.96, 2.36, 1.2, "granite_red", center=(0.0, 1.18, 0.0)), kind="block")


def false_door():
    """A carved false door on a slab against a wall (back on z = 0), for offerings."""
    m = Mesh()
    m.merge(box(1.4, 2.4, 0.2, {"front": "false_door", "default": "limestone"}, center=(0.0, 1.2, 0.1)))
    m.merge(box(1.6, 0.2, 0.3, "limestone", center=(0.0, 2.5, 0.15)))
    return _one("false_door", m)


FURNITURE = {f.__name__: f for f in (
    sarcophagus, sarcophagus_open, canopic_chest, canopic_jars, jar, jars, chest, chest_plain, gold_heap, statue,
    statue_seated, guardian_beast, shrine, offering_table, brazier, torch, column, obelisk, funerary_bed, mummy,
    chair, stool, model_boat, baskets, rubble, plug_block, false_door)}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    out = FURNITURE[name]()
    return out if hasattr(out, "parts") else _one(name, out)


def piece(name):
    """A piece of tomb furniture by name (PIECES)."""
    return _piece(name)


# --------------------------------------------------------------------------- rooms

def _use(p, *names):
    for n in names:
        if (n, 0) not in p.cache:
            p.register(n, _piece(n))


def _spot(p, key, pos, yaw=0.0):
    p.spots.setdefault(key, []).append([round(pos[0], 3), 0.0, round(pos[2], 3), round(yaw, 4)])


def _torches(p, sides=("w", "e")):
    for s in sides:
        p.wall("torch", s, 0.0)


def _f_burial(p, w, d, rng):
    """The sarcophagus across the back, the canopic chest beside it, the goods round the walls."""
    _use(p, "sarcophagus", "canopic_chest", "chest", "gold_heap", "statue", "shrine", "jars", "torch", "model_boat")
    turn = math.pi / 2 if w > d + 0.5 else 0.0
    back = -d / 2 + (1.3 if turn else 1.9)
    got = p.put("sarcophagus", (0.0, 0.0, back), turn) or p.free("sarcophagus", (0.0, -d / 4), turn)
    if got:
        pos = got if isinstance(got[0], float) else got[0]
        _spot(p, "burial", (pos[0], 0.0, pos[2] + 1.6), math.pi)
        _spot(p, "loot", (pos[0], 0.0, pos[2]), 0.0)
    if rng.random() < 0.4 and w >= 4:
        p.wall("shrine", "n", w / 3)
    p.wall("canopic_chest", "w" if rng.random() < 0.5 else "e", -d / 4)
    for k, s in enumerate(["e", "w", "n"]):
        got = p.wall("chest", s, d / 6, k=k)
        if got:
            _spot(p, "loot", got[0], got[1])
    got = p.free("gold_heap", (w / 3, d / 4))
    if got:
        _spot(p, "loot", got[0], 0.0)
    p.wall("jars", "e", d / 3, k=1)
    p.wall("model_boat", "w", d / 3)
    for x in (-1.3, 1.3):
        got = p.put("statue", (x, 0.0, d / 2 - 0.9), math.pi)
        if got:
            _spot(p, "guard", (x, 0.0, d / 2 - 1.6), math.pi)
    _torches(p)


def _f_antechamber(p, w, d, rng):
    """Two guardians by the way on, a jumble of goods: a bed, chairs, chests, jars."""
    _use(p, "statue", "chest", "chest_plain", "chair", "stool", "jars", "baskets", "funerary_bed", "torch")
    for s, at in (("n", -w / 4), ("n", w / 4)):
        got = p.wall("statue", s, at)
        if got:
            _spot(p, "guard", got[0], got[1])
    for name, s in (("funerary_bed", "w"), ("chest", "e"), ("chair", "e"), ("jars", "w"), ("baskets", "n"),
                    ("chest_plain", "w"), ("stool", "e")):
        got = p.wall(name, s, rng.uniform(-d / 4, d / 4))
        if got and name.startswith("chest"):
            _spot(p, "loot", got[0], got[1])
    _torches(p, ("w",))


def _f_treasury(p, w, d, rng):
    _use(p, "gold_heap", "chest", "guardian_beast", "jars", "canopic_jars")
    got = p.wall("guardian_beast", "n", 0.0)
    if got:
        _spot(p, "guard", got[0], got[1])
    for k, s in enumerate(["w", "e", "n"]):
        got = p.wall("chest", s, -0.4, k=k)
        if got:
            _spot(p, "loot", got[0], got[1])
    for k in range(2):
        got = p.free("gold_heap", (rng.uniform(-w / 4, w / 4), rng.uniform(-d / 4, d / 4)), k=k)
        if got:
            _spot(p, "loot", got[0], 0.0)
    p.wall("jars", "e", d / 4)


def _f_false_chamber(p, w, d, rng):
    """A decoy: an empty sarcophagus (or none), a niche statue, a few broken jars."""
    _use(p, "sarcophagus_open", "statue_seated", "jars", "rubble", "torch")
    if rng.random() < 0.6:
        p.free("sarcophagus_open", (0.0, -d / 6), math.pi / 2 if w > d else 0.0)
    p.wall("statue_seated", "n", 0.0)
    p.wall("jars", rng.choice(["w", "e"]), 0.0)
    if rng.random() < 0.5:
        p.free("rubble", (w / 4, d / 4))


def _f_pit_chamber(p, w, d, rng):
    _use(p, "rubble", "baskets")
    for k in range(2):
        p.free("rubble", (rng.uniform(-w / 3, w / 3), rng.uniform(-d / 3, d / 3)), rng.uniform(0, 3), k=k)
    p.wall("baskets", rng.choice(["w", "e", "n"]), 0.0)


def _f_pillared_hall(p, w, d, rng):
    """Four (or six) lotus columns in two rows, an offering table between, braziers."""
    _use(p, "column", "offering_table", "brazier", "jars", "statue_seated")
    xs = [-w / 4, w / 4]
    zs = [-d / 4, d / 4] if d < 9 else [-d / 3, 0.0, d / 3]
    for x in xs:
        for z in zs:
            p.put("column", (x, 0.0, z), 0.0)
    p.free("offering_table", (0.0, -d / 2 + 1.2))
    for k, s in enumerate(("w", "e")):
        p.wall("brazier", s, -d / 4, k=k)
    p.wall("statue_seated", "n", 0.0)


def _f_chapel(p, w, d, rng):
    """The false door on the far wall, an offering table before it, braziers."""
    _use(p, "false_door", "offering_table", "brazier", "jars")
    got = p.wall("false_door", "n", 0.0)
    p.free("offering_table", (0.0, -d / 2 + 1.4))
    if got:
        _spot(p, "work", (0.0, 0.0, -d / 2 + 2.3), math.pi)
    for k, s in enumerate(("w", "e")):
        p.wall("brazier", s, -d / 6, k=k)
    p.wall("jars", "w", d / 4)


def _f_serdab(p, w, d, rng):
    _use(p, "statue_seated")
    p.wall("statue_seated", "n", 0.0)


def _f_store(p, w, d, rng):
    _use(p, "jars", "jar", "baskets", "chest_plain")
    for k, (name, s) in enumerate((("jars", "n"), ("jar", "w"), ("baskets", "e"), ("jar", "e"), ("chest_plain", "w"))):
        got = p.wall(name, s, rng.uniform(-d / 3, d / 3), k=k)
        if got and name == "chest_plain":
            _spot(p, "loot", got[0], got[1])


def _f_annex(p, w, d, rng):
    _use(p, "jars", "baskets", "chair", "stool", "model_boat", "chest_plain", "canopic_jars")
    for k, (name, s) in enumerate((("model_boat", "n"), ("jars", "w"), ("chest_plain", "e"), ("baskets", "w"),
                                   ("stool", "e"), ("canopic_jars", "n"))):
        got = p.wall(name, s, rng.uniform(-d / 3, d / 3), k=k)
        if got and name == "chest_plain":
            _spot(p, "loot", got[0], got[1])


FILLS = {"burial": _f_burial, "antechamber": _f_antechamber, "treasury": _f_treasury,
         "false_chamber": _f_false_chamber, "pit_chamber": _f_pit_chamber, "pillared_hall": _f_pillared_hall,
         "chapel": _f_chapel, "serdab": _f_serdab, "store": _f_store, "annex": _f_annex}


# --------------------------------------------------------------------------- styles

_PYR_SHARED = {"floor": {"default": "limestone", "tunnel": "rubble", "pit_chamber": "bedrock", "gallery": "limestone"},
               "below": {"wall": "bedrock", "floor": "bedrock", "ceiling": "bedrock"},
               "keep_below": {"burial", "treasury", "antechamber"}, "ramp": "ramp_floor", "slab": "limestone",
               "tile": {"tomb_paint": (2.0, 1.8)}}
STYLES = {
    "stepped": dict(_PYR_SHARED, wall={"default": "limestone_blocks", "burial": "hieroglyphs",
                                       "antechamber": "hieroglyphs", "treasury": "hieroglyphs", "tunnel": "rubble",
                                       "false_chamber": "limestone"},
                    ceiling={"default": "limestone_blocks", "burial": "star_ceiling", "treasury": "star_ceiling",
                             "antechamber": "star_ceiling"},
                    frame="limestone", portcullis="granite_dark"),
    "smooth": dict(_PYR_SHARED, wall={"default": "limestone", "burial": "hieroglyphs", "antechamber": "granite_dark",
                                      "treasury": "hieroglyphs", "tunnel": "rubble"},
                   ceiling={"default": "limestone", "burial": "star_ceiling", "treasury": "star_ceiling"},
                   frame="granite_dark", portcullis="granite_dark"),
    "great": dict(_PYR_SHARED, wall={"default": "limestone", "burial": "granite_red", "antechamber": "granite_red",
                                     "treasury": "hieroglyphs", "tunnel": "rubble"},
                  ceiling={"default": "limestone", "burial": "granite_red", "antechamber": "granite_red",
                           "treasury": "star_ceiling"},
                  floor=dict(_PYR_SHARED["floor"], burial="granite_red", antechamber="granite_red"),
                  frame="granite_red", portcullis="granite_red"),
    "rock_cut": dict(wall={"default": "hieroglyphs", "well": "bedrock", "pillared_hall": "tomb_paint",
                           "burial": "tomb_paint", "antechamber": "hieroglyphs", "store": "ochre_plaster",
                           "annex": "ochre_plaster", "treasury": "tomb_paint", "entrance": "bedrock"},
                     floor={"default": "bedrock", "burial": "flagstone"},
                     ceiling={"default": "ochre_plaster", "burial": "star_ceiling", "pillared_hall": "star_ceiling",
                              "well": "bedrock", "entrance": "bedrock"},
                     ramp="ramp_floor", slab="limestone", frame="limestone", portcullis="granite_dark",
                     tile={"tomb_paint": (2.0, 1.8)}),
    "mastaba": dict(wall={"default": "limestone", "chapel": "tomb_paint", "stairway": "limestone_blocks",
                          "burial": "hieroglyphs"},
                    floor={"default": "limestone"},
                    ceiling={"default": "limestone", "burial": "star_ceiling"},
                    below={"wall": "bedrock", "floor": "bedrock", "ceiling": "bedrock"},
                    keep_below={"burial"}, ramp="ramp_floor", slab="limestone", frame="limestone",
                    portcullis="granite_dark", tile={"tomb_paint": (2.0, 1.8)}),
    "sunken": dict(wall={"default": "ochre_plaster", "burial": "tomb_paint", "stairway": "bedrock",
                         "passage": "bedrock", "treasury": "tomb_paint"},
                   floor={"default": "bedrock", "burial": "limestone", "treasury": "limestone"},
                   ceiling={"default": "ochre_plaster", "burial": "star_ceiling", "stairway": "bedrock",
                            "passage": "bedrock"},
                   ramp="ramp_floor", slab="limestone", frame="limestone", portcullis="granite_dark",
                   tile={"tomb_paint": (2.0, 1.8)}),
}


def _mat(st, part, kind, below):
    if below and "below" in st and kind not in st.get("keep_below", ()):
        return st["below"][part]
    table = st[part]
    return table.get(kind, table["default"])


# --------------------------------------------------------------------------- geometry

def _tiled(m, pts, mat, inside, cell=(C, C), up=(0.0, 1.0, 0.0)):
    """A planar convex polygon (3D points) cut into tiles of `cell` metres along
    its own axes (u level, v up the face; for a level face u = x, v = z), its
    front away from `inside`, the tiles anchored to world space."""
    a, b = sub(pts[1], pts[0]), sub(pts[2], pts[0])
    n = normalize(cross(a, b))
    if dot(n, sub(pts[0], inside)) < 0:
        n = (-n[0], -n[1], -n[2])
    if abs(n[1]) > 0.98:
        u, v = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
    else:
        u = normalize(cross(up, n))
        v = normalize(cross(n, u))
        if v[1] < 0:
            v = (-v[0], -v[1], -v[2])
    cw, ch = cell
    flat = [(dot(p, u), dot(p, v)) for p in pts]
    a0, b0 = flat[0]
    for piece, (cu, cv) in _cells(flat, cw, ch, (0.0, 0.0)):
        p3 = [tuple(pts[0][i] + u[i] * (pa - a0) + v[i] * (pb - b0) for i in range(3)) for pa, pb in piece]
        uvs = [((pa - cu) / cw, 1.0 - (pb - cv) / ch) for pa, pb in piece]
        m.poly(p3, mat, outward=inside, uvs=uvs)
    return m


def _rect_wall(m, a, b, y0, y1, mat, into, tile, v0):
    """A wall on the line a-b (x, z) between heights y0 and y1, facing the point `into` (x, z)."""
    if y1 - y0 > 1e-4:
        wall(a, b, y0, y1, mat, cell=tile, outside=into, mesh=m, v_origin=v0)


def _profile(kind, clear):
    """The cross-section of a room or passage: [(height, half width)] from the
    floor up one side (corbelled for a gallery)."""
    if kind != "gallery":
        return [(0.0, C / 2), (clear, C / 2)]
    out = [(0.0, C / 2), (CORBEL["base"], C / 2)]
    for k in range(1, CORBEL["n"] + 1):
        w = C / 2 - k * CORBEL["inset"]
        out += [(CORBEL["base"] + (k - 1) * CORBEL["rise"], w), (CORBEL["base"] + k * CORBEL["rise"], w)]
    return out


def _tube(m, start, d, length, y0, rise, profile, mats, tile, sides=(1, -1), floor=True, roof=None):
    """The inside of a passage (or a slope) from `start` (x, z on its centre
    line, at its floor) along d (unit x, z) for `length`, rising `rise`: the
    floor, each side (by the profile, its corbels too) and the roof."""
    lx, lz = -d[1], d[0]
    top_w = profile[-1][1]

    def pt(t, off, h):
        return (start[0] + d[0] * t + lx * off, y0 + rise * t / length + h, start[1] + d[1] * t + lz * off)
    w0 = profile[0][1]
    mid = pt(length / 2, 0.0, profile[-1][0] / 2)
    if floor:
        _tiled(m, [pt(0, -w0, 0), pt(length, -w0, 0), pt(length, w0, 0), pt(0, w0, 0)], mats["floor"],
               (mid[0], mid[1] - 50.0, mid[2]), tile["floor"])
    _tiled(m if roof is None else roof, [pt(0, -top_w, profile[-1][0]), pt(length, -top_w, profile[-1][0]),
               pt(length, top_w, profile[-1][0]), pt(0, top_w, profile[-1][0])], mats["ceiling"],
           (mid[0], mid[1] + 50.0, mid[2]), tile["ceiling"])
    for sgn in sides:
        for (h0, w0_), (h1, w1) in zip(profile, profile[1:]):
            if abs(h1 - h0) < 1e-6 and abs(w1 - w0_) < 1e-6:
                continue
            quad = [pt(0, sgn * w0_, h0), pt(length, sgn * w0_, h0), pt(length, sgn * w1, h1), pt(0, sgn * w1, h1)]
            far = pt(length / 2, sgn * (C / 2 + 3.0), (h0 + h1) / 2) if abs(h1 - h0) > 1e-6 else \
                pt(length / 2, sgn * (w0_ + w1) / 2, h0 + 3.0)
            _tiled(m, quad, mats["wall"], far, tile["wall"])
    return m


def _end_wall(m, edge, side, y, h0, h1, profile, mat, tile, v0):
    """A cell's side wall from h0 to h1 above y, shaped by the profile (stepped in
    over a gallery's corbels), facing back into the cell."""
    dx, dz = P.SIDES[side]
    into = (edge[0] - dx, edge[2] - dz)
    for (ha, wa), (hb, wb) in zip(profile, profile[1:]):
        lo, hi = max(ha, h0), min(hb, h1)
        if hi - lo < 1e-4 or abs(wa - wb) > 1e-6:
            continue
        a = (edge[0] - dz * wa, edge[2] + dx * wa)
        b = (edge[0] + dz * wa, edge[2] - dx * wa)
        _rect_wall(m, a, b, y + lo, y + hi, mat, into, tile, v0)


def _wall_collider(out, part, edge, side, y0, y1):
    dx, dz = P.SIDES[side]
    ex, ez = edge[0] + dx * 0.15, edge[2] + dz * 0.15
    hx, hz = (0.15, C / 2) if dx else (C / 2, 0.15)
    asm.box_collider(out, part, (ex - hx, y0, ez - hz), (ex + hx, y1, ez + hz))


def _square(cx, cz, h=C / 2):
    return [(cx - h, cz - h), (cx + h, cz - h), (cx + h, cz + h), (cx - h, cz + h)]


def _shaft(m, cx, cz, y0, y1, mat, bottom=None):
    """The four walls of a 2 m square shaft from y0 up to y1 (facing in), and its bottom."""
    for s in P.SIDES:
        dx, dz = P.SIDES[s]
        ex, ez = cx + dx * C / 2, cz + dz * C / 2
        a, b = (ex - dz * C / 2, ez + dx * C / 2), (ex + dz * C / 2, ez - dx * C / 2)
        _rect_wall(m, a, b, y0, y1, mat, (cx, cz), (C, C), y0)
    if bottom:
        flat_poly(_square(cx, cz), y0, bottom, cell=C, mesh=m)
    return m


def _spikes(m, cx, cz, y, n=4, h=0.55):
    for i in range(n):
        for j in range(n):
            m.merge(cylinder(0.05, 0.0, h, "steel", 4, "y",
                             (cx - 0.6 + i * 1.2 / (n - 1), y + h / 2, cz - 0.6 + j * 1.2 / (n - 1))))
    return m


_FACE_KEY = {"s": ("back", "front"), "n": ("front", "back"), "e": ("right", "left"), "w": ("left", "right")}


def _door(out, plan, d, n, st, wmats, tops, pre):
    """A doorway's frame (into the walls mesh returned) and its leaf, slab or seal (parts)."""
    f, c, s = d["floor"], tuple(d["cell"]), d["side"]
    y = plan.floors[f]["y"]
    ex, _, ez = plan.edge(f, c, s)
    dx, dz = P.SIDES[s]
    ax, az = (1.0, 0.0) if dz else (0.0, 1.0)      # along the edge
    axis = "x" if dz else "z"
    kind = d["kind"]
    ftop = min(tops)
    lintel = min(DOOR_H + 0.35, ftop)
    frame = Mesh()
    rec = {"part": None, "parts": [], "kind": kind, "floor": f, "pos": [round(ex, 3), y, round(ez, 3)], "side": s,
           "rooms": list(d["rooms"])}
    fm = st["frame"]
    if kind != "secret":
        jw = (C - DOOR_W) / 2
        for sgn in (-1, 1):
            off = sgn * (DOOR_W / 2 + jw / 2)
            size = (jw, DOOR_H, FRAME) if dz else (FRAME, DOOR_H, jw)
            frame.merge(box(*size, fm, center=(ex + ax * off, y + DOOR_H / 2, ez + az * off)))
            asm.box_collider(out, pre + "walls", (ex + ax * off - size[0] / 2, y, ez + az * off - size[2] / 2),
                             (ex + ax * off + size[0] / 2, y + DOOR_H, ez + az * off + size[2] / 2))
        if lintel > DOOR_H + 1e-3:
            size = (C, lintel - DOOR_H, FRAME) if dz else (FRAME, lintel - DOOR_H, C)
            frame.merge(box(*size, fm, center=(ex, y + (DOOR_H + lintel) / 2, ez)))
    name = f"{pre}door_{n}"
    if kind == "slab":
        sx = DOOR_W + 0.1
        out.add(name, box(sx if dz else 0.2, DOOR_H, 0.2 if dz else sx, st["slab"], center=(0.0, DOOR_H / 2, 0.0)),
                (ex, y, ez))
        H.joint(out, name, axis, 0.0, sx, kind="slide")
    elif kind == "portcullis":
        sx = DOOR_W + 0.2
        out.add(name, box(sx if dz else 0.3, DOOR_H, 0.3 if dz else sx, st["portcullis"],
                          center=(0.0, DOOR_H / 2, 0.0)), (ex, y + DOOR_H + 0.02, ez))
        H.joint(out, name, "y", 0.0, -(DOOR_H + 0.02), kind="slide")
    elif kind == "sealed":
        name = f"{pre}seal_{n}"
        out.add(name, box(DOOR_W if dz else 0.25, DOOR_H, 0.25 if dz else DOOR_W,
                          {"default": "seal_plaster"}, center=(0.0, DOOR_H / 2, 0.0)), (ex, y, ez))
        asm.box_collider(out, name, (-DOOR_W / 2 if dz else -0.13, 0.0, -0.13 if dz else -DOOR_W / 2),
                         (DOOR_W / 2 if dz else 0.13, DOOR_H, 0.13 if dz else DOOR_W / 2))
    elif kind == "secret":
        ka, kb = _FACE_KEY[s]
        mats = {ka: wmats[0], kb: wmats[1], "default": wmats[0]}
        h = ftop - 0.02
        size = (C - 0.04, h, 0.24) if dz else (0.24, h, C - 0.04)
        mesh = box(*size, mats, center=(ax * (C / 2), h / 2, az * (C / 2)))
        out.add(name, mesh, (ex - ax * C / 2, y, ez - az * C / 2))
        H.joint(out, name, "y", 0.0, 1.3)
    else:
        name = None
    if name:
        rec["part"], rec["parts"] = name, [name]
    return frame, rec


def _trap(out, plan, t, n, top, pre, meta):
    """A trap's parts, joints and record (see the module docstring)."""
    f, c = t["floor"], tuple(t["cell"])
    y = plan.floors[f]["y"]
    cx, cz = plan.x(c[0]), plan.z(c[1])
    along = t.get("along", "z")
    kind = t["kind"]
    base = f"{pre}trap_{n}"
    rec = {"kind": kind, "floor": f, "cell": list(c), "pos": [round(cx, 3), y, round(cz, 3)],
           "trigger": [round(cx - C / 2, 3), round(cz - C / 2, 3), round(cx + C / 2, 3), round(cz + C / 2, 3)],
           "parts": [], "along": along}

    def part(nm, mesh, pos, joint=None):
        out.add(nm, mesh, pos)
        rec["parts"].append(nm)
        if joint:
            H.joint(out, nm, *joint[:3], kind=joint[3] if len(joint) > 3 else "rotate")
    if kind == "pit":
        pit = _shaft(Mesh(), cx, cz, y - STOREY, y, "bedrock", "bedrock")
        out.add(base + "_pit", _spikes(pit, cx, cz, y - STOREY))
        rec["parts"].append(base + "_pit")
        for k, sgn in enumerate((-1, 1)):
            if along == "z":    # the leaves hinge on the side walls (x), swinging down about z
                leaf = box(C / 2 - 0.02, 0.08, C - 0.04, "flagstone", center=(-sgn * C / 4, -0.04, 0.0))
                part(f"{base}_leaf_{'ab'[k]}", leaf, (cx + sgn * C / 2, y, cz), ("z", 0.0, sgn * 1.5))
            else:
                leaf = box(C - 0.04, 0.08, C / 2 - 0.02, "flagstone", center=(0.0, -0.04, -sgn * C / 4))
                part(f"{base}_leaf_{'ab'[k]}", leaf, (cx, y, cz + sgn * C / 2), ("x", 0.0, -sgn * 1.5))
    elif kind == "spikes":
        part(base + "_spikes", _spikes(Mesh(), 0.0, 0.0, 0.0), (cx, y - 0.62, cz), ("y", 0.0, 0.62, "slide"))
    elif kind == "darts":
        part(base + "_plate", box(1.2, 0.03, 1.2, "pressure_plate", center=(0.0, 0.016, 0.0)), (cx, y, cz),
             ("y", 0.0, -0.03, "slide"))
        slots, emit = Mesh(), []
        lat = (1.0, 0.0) if along == "z" else (0.0, 1.0)
        for sgn in (-1, 1):
            wx, wz = cx + lat[0] * sgn * (C / 2 - 0.01), cz + lat[1] * sgn * (C / 2 - 0.01)
            for h in (0.8, 1.2, 1.6):
                for o in (-0.4, 0.4):
                    px, pz = wx + lat[1] * o, wz + lat[0] * o
                    slots.merge(box(0.02 if lat[0] else 0.12, 0.05, 0.12 if lat[0] else 0.02, "pit",
                                    center=(px, y + h, pz)))
                    emit.append({"pos": [round(px, 3), round(y + h, 3), round(pz, 3)],
                                 "dir": [-lat[0] * sgn, 0.0, -lat[1] * sgn]})
        out.add(base + "_slots", slots)
        rec["parts"].append(base + "_slots")
        rec["emitters"] = emit
    elif kind == "blade":
        m = Mesh()
        drop = top - 1.0
        m.merge(cylinder(0.04, 0.04, drop, "iron", 5, "y", (0.0, -drop / 2, 0.0)))
        w = (0.0, 1.3) if along == "x" else (1.3, 0.0)
        m.merge(box(w[0] or 0.05, 0.32, w[1] or 0.05, "blade", center=(0.0, -drop - 0.1, 0.0), top=(1.0, 1.0)))
        m.merge(box(0.2, 0.2, 0.2, "bronze", center=(0.0, 0.0, 0.0)))
        part(base + "_blade", m, (cx, y + top - 0.1, cz), (along, -0.9, 0.9))
        slot = box(0.2 if along == "x" else C, 0.02, C if along == "x" else 0.2, "pit", center=(cx, y + top - 0.01, cz))
        out.add(base + "_slot", slot)
        rec["parts"].append(base + "_slot")
    elif kind == "crusher":
        part(base + "_block", box(C - 0.06, 1.4, C - 0.06, "granite_dark", center=(0.0, 0.7, 0.0)), (cx, y + top, cz),
             ("y", 0.0, -(top - 0.45), "slide"))
        out.add(base + "_recess", _shaft(Mesh(), cx, cz, y + top, y + top + 1.45, "bedrock"))
        rec["parts"].append(base + "_recess")
    elif kind == "boulder":
        r = 0.92
        out.add(base + "_recess", _shaft(Mesh(), cx, cz, y + top, y + top + 2.3, "bedrock"))
        lid = flat_poly(_square(cx, cz), y + top + 2.3, "bedrock", cell=C, up=False)
        out.parts[base + "_recess"].mesh.merge(lid)
        part(base + "_boulder", sphere(r, "rubble", 5, 8, (0.0, 0.0, 0.0)), (cx, y + top + 1.2, cz),
             ("y", 0.0, -(top + 1.2 - r), "slide"))
        rec["parts"].insert(0, base + "_recess")
        k = plan.links[t["link"]]
        bot = plan.centre(k.floor, k.approach[0])
        rec["path"] = [[round(cx, 3), round(y + top + 1.2, 3), round(cz, 3)], [round(cx, 3), y + r, round(cz, 3)],
                       [round(bot[0], 3), round(bot[1] + r, 3), round(bot[2], 3)]]
    rec["joints"] = [j for j in out.meta.get("joints", []) if j["part"] in rec["parts"]]
    return rec


# --------------------------------------------------------------------------- building

def build(plan, seed=0, floors=None, furnished=True, outside=True, casing=None, name=None):
    """A model of a tomb plan (or some storeys of it): see the module docstring."""
    meta = plan.meta
    variant = meta["variant"]
    st = STYLES[variant]
    want = set(range(len(plan.floors))) if floors is None else set(floors)
    out = H.model(name or f"{plan.name}_{seed}", "level", LAYOUT, variant=variant)
    clear = meta["clear"]
    by_id = {r.id: r for r in plan.rooms}

    def tile(mat):
        return st.get("tile", {}).get(mat, (C, C))
    door_at = {}
    for d in plan.doors:
        c = tuple(d["cell"])
        door_at[(d["floor"], c, d["side"])] = d
        if d["rooms"][1] is not None:
            door_at[(d["floor"], plan.neighbour(c, d["side"]), P.OPPOSITE[d["side"]])] = d
    ramp_end = {}
    for li, k in enumerate(plan.links):
        ramp_end[(k.floor, tuple(k.approach[0]), k.exit)] = meta["ramp_clear"][li]
        ramp_end[(k.floor + 1, tuple(k.landing[0]), P.OPPOSITE[k.exit])] = meta["ramp_clear"][li]
    no_floor, no_ceiling, floor_mat = set(), set(), {}
    for t in meta["traps"]:
        key = (t["floor"], tuple(t["cell"]))
        if t["kind"] == "pit":
            no_floor.add(key)
        elif t["kind"] == "spikes":
            floor_mat[key] = "grate_floor"
        elif t["kind"] in ("crusher", "boulder"):
            no_ceiling.add(key)
    shafts = [(q["floor"], tuple(q["cell"]), STOREY, None) for q in meta.get("pits", [])] + \
        [(q["floor"], tuple(q["cell"]), q["depth"], q["room"]) for q in meta.get("wells", [])]
    no_floor |= {(f, c) for f, c, _, _ in shafts}
    saved = {f: set(v) for f, v in plan.voids.items()}
    for f, c in no_floor:     # furniture keeps clear of the holes
        plan.voids.setdefault(f, set()).add(c)
    spots, rooms_meta, doors_meta, traps_meta, plugs_meta = {}, [], [], [], []
    n_door = n_trap = n_ramp = 0
    try:
        for f in sorted(want):
            y = plan.floors[f]["y"]
            pre = plan.prefix(f)
            below = y < -0.01
            fl, wl, cl = Mesh(), Mesh(), Mesh()
            for r in plan.rooms_on(f):
                top = clear[r.id]
                corb = r.kind == "gallery"
                prof = _profile(r.kind, top)
                mats = {"wall": _mat(st, "wall", r.kind, below), "floor": _mat(st, "floor", r.kind, below),
                        "ceiling": _mat(st, "ceiling", r.kind, below)}
                wt = tile(mats["wall"])
                for c in r.cells:
                    cx, cz = plan.x(c[0]), plan.z(c[1])
                    if (f, c) not in no_floor:
                        flat_poly(_square(cx, cz), y, floor_mat.get((f, c), mats["floor"]), cell=C, mesh=fl)
                        asm.box_collider(out, pre + "floor", (cx - C / 2, y - 0.2, cz - C / 2),
                                         (cx + C / 2, y, cz + C / 2))
                    if corb:
                        _tube(wl, (cx, cz + C / 2), (0.0, -1.0), C, y, 0.0, prof[1:], mats,
                              {"wall": wt, "ceiling": tile(mats["ceiling"]), "floor": (C, C)}, floor=False)
                    elif (f, c) not in no_ceiling:
                        flat_poly(_square(cx, cz), y + top, mats["ceiling"], cell=C, up=False, mesh=cl)
                    for s in P.SIDES:
                        nb = plan.neighbour(c, s)
                        o = plan.room_at(f, nb)
                        if o is r:
                            continue
                        edge = plan.edge(f, c, s)
                        cap = CORBEL["base"] if corb and s in "we" else top
                        eprof = prof if corb and s in "ns" else [(0.0, C / 2), (cap, C / 2)]
                        d = door_at.get((f, c, s))
                        if d is not None:
                            kind = d["kind"]
                            otop = clear[o.id] if o is not None else cap
                            if o is not None and o.kind == "gallery" and s in "we":
                                otop = min(otop, CORBEL["base"])
                            if kind == "open" and (o is None or (r.kind in TP.WALKS and o.kind in TP.WALKS)):
                                _end_wall(wl, edge, s, y, min(otop, cap), cap, eprof, mats["wall"], wt, y)
                                continue
                            ftop = min(cap, otop)
                            start = ftop if kind == "secret" else min(DOOR_H + 0.35, ftop)
                            _end_wall(wl, edge, s, y, start, cap, eprof, mats["wall"], wt, y)
                            if (tuple(d["cell"]), d["side"]) == (c, s):
                                n_door += 1
                                omat = _mat(st, "wall", o.kind, below) if o is not None else mats["wall"]
                                frame, rec = _door(out, plan, d, n_door, st, (mats["wall"], omat), (cap, otop), pre)
                                wl.merge(frame)
                                doors_meta.append(rec)
                            continue
                        e = ramp_end.get((f, c, s))
                        if e is not None:
                            _end_wall(wl, edge, s, y, min(e, cap), cap, eprof, mats["wall"], wt, y)
                            continue
                        _end_wall(wl, edge, s, y, 0.0, cap, eprof, mats["wall"], wt, y)
                        _wall_collider(out, pre + "walls", edge, s, y, y + cap)
            out.add(pre + "floor", fl)
            out.add(pre + "walls", wl)
            if cl.tris:
                out.add(pre + "ceiling", cl)
            # the slopes up from this storey
            for li, k in enumerate(plan.links):
                if k.floor != f:
                    continue
                n_ramp += 1
                rc = meta["ramp_clear"][li]
                kind = "gallery" if rc > STOREY else (plan.room_at(f, tuple(k.approach[0])) or P.Room(0, f, "passage",
                                                                                                   (0, 0, 0, 0))).kind
                mats = {"wall": _mat(st, "wall", kind, below), "floor": st["ramp"],
                        "ceiling": _mat(st, "ceiling", kind, below)}
                dx, dz = P.SIDES[k.exit]
                ex, _, ez = plan.edge(f, tuple(k.approach[0]), k.exit)
                length = TP.RAMP * C
                roof = Mesh()
                prof = _profile(kind if rc > STOREY else "passage", rc)
                m = _tube(Mesh(), (ex, ez), (dx, dz), length, y, STOREY, prof,
                          mats, {"wall": tile(mats["wall"]), "ceiling": tile(mats["ceiling"]), "floor": (C, C)},
                          roof=roof)
                rname = f"{pre}ramp_{n_ramp}"
                out.add(rname, m)
                out.add(rname + "_roof", roof)
                steps = 9
                for q in range(steps):
                    t0, t1 = q * length / steps, (q + 1) * length / steps
                    hy = y + STOREY * (q + 0.5) / steps
                    xs = sorted((ex + dx * t0, ex + dx * t1))
                    zs = sorted((ez + dz * t0, ez + dz * t1))
                    lo = (xs[0] - (C / 2 if dz else 0.0), hy - 0.3, zs[0] - (C / 2 if dx else 0.0))
                    hi = (xs[1] + (C / 2 if dz else 0.0), hy, zs[1] + (C / 2 if dx else 0.0))
                    asm.box_collider(out, rname, lo, hi)
                for pl in meta.get("plugs", []):
                    if pl["link"] != li:
                        continue
                    slope = math.atan2(STOREY, length)
                    names = []
                    for b in range(pl["blocks"]):
                        t = 0.7 + b * 1.22
                        px, pz = ex + dx * t, ez + dz * t
                        py = y + STOREY * t / length
                        turn = math.atan2(dx, dz)
                        mesh = box(1.96, 2.3, 1.2, "granite_red", center=(0.0, 1.15, 0.0)).transformed(rot_x(-slope))
                        nm = f"{pre}plug_{n_ramp}_{b + 1}"
                        out.add(nm, mesh, (px, py, pz), (0.0, turn, 0.0))
                        asm.box_collider(out, nm, (-0.98, 0.0, -0.6), (0.98, 2.3, 0.6))
                        names.append(nm)
                    plugs_meta.append({"parts": names, "link": li, "floor": f})
            # traps, pits and wells
            for t in meta["traps"]:
                if t["floor"] != f:
                    continue
                n_trap += 1
                r = plan.room_at(f, tuple(t["cell"]))
                traps_meta.append(_trap(out, plan, t, n_trap, clear[r.id] if r else TP.PASSAGE, pre, meta))
            for sf, c, depth, room in shafts:
                if sf != f:
                    continue
                cx, cz = plan.x(c[0]), plan.z(c[1])
                sm = _shaft(Mesh(), cx, cz, y - depth, y, "bedrock", "bedrock")
                if room is not None:   # a well: rubble at the bottom, a bridge of planks over
                    sm.merge(sphere(0.9, "rubble", 3, 6, (cx, y - depth, cz), (1.0, 0.3, 1.0)))
                    r = by_id[room]
                    along_x = r.rect[2] - r.rect[0] > 1
                    bridge = Mesh()
                    for o in (-0.35, 0.0, 0.35):
                        bridge.merge(box(C + 0.4 if along_x else 0.3, 0.08, 0.3 if along_x else C + 0.4, "planks",
                                         center=(cx + (0.0 if along_x else o), y + 0.04, cz + (o if along_x else 0.0))))
                    out.add(f"{pre}bridge", bridge)
                    asm.box_collider(out, f"{pre}bridge", (cx - C / 2, y - 0.1, cz - C / 2), (cx + C / 2, y + 0.08,
                                                                                             cz + C / 2))
                out.add(f"{pre}shaft_{c[0]}_{c[1]}", sm)
            # furniture
            for r in plan.rooms_on(f):
                got = W.furnish(plan, r, seed, spots, LAYOUT, FILLS) if furnished and r.kind in FILLS else None
                own = {}
                if got is not None:
                    scene, turn, centre, own = got
                    if scene.parts:
                        asm.place(out, scene, (centre[0], y, centre[1]), turn, f"{pre}room{r.id}")
                i0, j0, i1, j1 = r.rect
                rooms_meta.append({"id": r.id, "floor": f, "level": plan.level(f), "kind": r.kind,
                                   "rect": [round(plan.x(i0) - C / 2, 3), round(plan.z(j0) - C / 2, 3),
                                            round(plan.x(i1 - 1) + C / 2, 3), round(plan.z(j1 - 1) + C / 2, 3)],
                                   "y": y, "clear": clear[r.id], "spots": own})
    finally:
        plan.voids.clear()
        plan.voids.update(saved)
    if outside:
        _outside(out, plan, meta, seed, casing)
    seals = [{"part": d["part"], "pos": d["pos"], "rooms": d["rooms"]} for d in doors_meta if d["kind"] == "sealed"]
    secrets = [{"part": d["part"], "pos": d["pos"], "rooms": d["rooms"]} for d in doors_meta if d["kind"] == "secret"]
    links = []
    for li, k in enumerate(plan.links):
        links.append(dict(k.to_dict(), clear=meta["ramp_clear"][li],
                          bottom=[list(plan.centre(k.floor, tuple(c))) for c in k.approach],
                          top=[list(plan.centre(k.floor + 1, tuple(c))) for c in k.landing]))
    if outside:
        spots["entrance"] = out.meta.pop("outside_spots", [])
    out.meta.update(
        plan=plan.to_dict(), tomb={k: v for k, v in meta.items() if k not in ("clear",)}, spots=spots,
        rooms=rooms_meta, doors=doors_meta, traps=traps_meta, plugs=plugs_meta, seals=seals, secrets=secrets,
        links=links, chambers=dict(meta["chambers"]), built=sorted(want),
        floors=[{"index": f, "level": plan.level(f), "y": fl["y"], "height": fl["height"], "prefix": plan.prefix(f),
                 "deck": False} for f, fl in enumerate(plan.floors)])
    return out


# --------------------------------------------------------------------------- the outside

def _side_map(side, u, y, depth):
    """A point on a face of a footprint centred on the origin: u across it (x on the front), depth out."""
    return {"s": (u, y, depth), "n": (-u, y, -depth), "e": (depth, y, -u), "w": (-depth, y, u)}[side]


def _face(m, out, part, side, y0, y1, w0, w1, d0, d1, mat_at, holes=(), splits=(), colliders=True, band=1.5):
    """One face of a pyramid, tier or block: half width w0 and distance d0 out
    at y0 narrowing to w1, d1 at y1 (a trapezoid, or a triangle), less the
    holes ((u0, ya, u1, yb) across it). It is cut into bands at the holes'
    edges and `splits`, each band in the material mat_at(its middle height),
    tiled; box colliders step up just behind it."""
    from ..mesh import _clip

    def width(y):
        return w0 + (w1 - w0) * (y - y0) / (y1 - y0)

    def depth(y):
        return d0 + (d1 - d0) * (y - y0) / (y1 - y0)
    poly = [(-w0, y0), (w0, y0), (w1, y1), (-w1, y1)] if w1 > 1e-6 else [(-w0, y0), (w0, y0), (0.0, y1)]
    inside = _side_map(side, 0.0, (y0 + y1) / 2, min(d0, d1) - 50.0)

    def gaps(ya, yb):
        cut = sorted((h[0], h[2]) for h in holes if h[1] < yb - 1e-6 and h[3] > ya + 1e-6)
        xs = [-1e9] + [v for ab in cut for v in ab] + [1e9]
        return list(zip(xs[::2], xs[1::2]))
    cuts = sorted({y0, y1} | {v for h in holes for v in (h[1], h[3]) if y0 < v < y1} |
                  {v for v in splits if y0 < v < y1})
    for ya, yb in zip(cuts, cuts[1:]):
        strip = _clip(_clip(poly, 1, ya, True), 1, yb, False)
        mat = mat_at((ya + yb) / 2)
        for xa, xb in gaps(ya, yb):
            piece = strip
            if xa > -1e8:
                piece = _clip(piece, 0, xa, True)
            if xb < 1e8:
                piece = _clip(piece, 0, xb, False)
            if len(piece) < 3 or max(p[0] for p in piece) - min(p[0] for p in piece) < 1e-4:
                continue
            _tiled(m, [_side_map(side, u, y, depth(y)) for u, y in piece], mat, inside)
    if not colliders:
        return
    cuts = sorted(set(cuts) | {y0 + band * k for k in range(1, int((y1 - y0) / band) + 1) if y0 + band * k < y1})
    for ya, yb in zip(cuts, cuts[1:]):
        wa, da, db = width(ya), depth(ya), depth(yb)
        for xa, xb in gaps(ya, yb):
            ua, ub = max(xa, -wa), min(xb, wa)
            if ub - ua < 0.05:
                continue
            p, q = _side_map(side, ua, ya, min(da, db) - 0.4), _side_map(side, ub, yb, max(da, db))
            asm.box_collider(out, part, tuple(min(a, b) for a, b in zip(p, q)), tuple(max(a, b) for a, b in zip(p, q)))


def _porch(out, plan, meta, st, ent, face_at, m):
    """The bit of passage between an entrance's door and the outer face (at
    face_at(y) out in z), and the hole it leaves in the face: (u0, y0, u1, y1)."""
    f, c = ent["floor"], tuple(ent["cell"])
    y0 = plan.floors[f]["y"]
    r = plan.room_at(f, c)
    y1 = y0 + meta["clear"][r.id]
    ex, _, ez = plan.edge(f, c, "s")
    za, zb = face_at(y0), face_at(y1)
    below = y0 < -0.01
    wm, fm, cm = (_mat(st, part, r.kind, below) for part in ("wall", "floor", "ceiling"))
    if za - ez > 1e-3:
        _tiled(m, [(ex - C / 2, y0, ez), (ex + C / 2, y0, ez), (ex + C / 2, y0, za), (ex - C / 2, y0, za)], fm,
               (ex, y0 - 5.0, (ez + za) / 2))
        asm.box_collider(out, "outside_shell", (ex - C / 2, y0 - 0.2, ez), (ex + C / 2, y0, za))
        for sgn in (-1, 1):
            x = ex + sgn * C / 2
            pts = [(x, y0, ez), (x, y0, za), (x, y1, zb), (x, y1, ez)] if zb - ez > 1e-3 else \
                [(x, y0, ez), (x, y0, za), (x, y1, ez)]
            _tiled(m, pts, wm, (x + sgn * 5.0, (y0 + y1) / 2, (ez + za) / 2), (C, C))
            asm.box_collider(out, "outside_shell", (min(x, x + sgn * 0.3), y0, ez), (max(x, x + sgn * 0.3), y1, za))
    if zb - ez > 1e-3:
        _tiled(m, [(ex - C / 2, y1, ez), (ex + C / 2, y1, ez), (ex + C / 2, y1, zb), (ex - C / 2, y1, zb)], cm,
               (ex, y1 + 5.0, (ez + zb) / 2))
    return (ex - C / 2, y0, ex + C / 2, y1)


def _sand(m, out, x0, z0, x1, z1, rim, y=0.0):
    """A ring of sand `rim` wide round the rectangle x0..x1, z0..z1."""
    a0, b0, a1, b1 = x0 - rim, z0 - rim, x1 + rim, z1 + rim
    for q in ((a0, b0, a1, z0), (a0, z1, a1, b1), (a0, z0, x0, z1), (x1, z0, a1, z1)):
        flat_poly([(q[0], q[1]), (q[2], q[1]), (q[2], q[3]), (q[0], q[3])], y, "sand", cell=C, mesh=m)
        asm.box_collider(out, "outside_ground", (q[0], y - 0.3, q[1]), (q[2], y, q[3]))


def _stair(m, out, x, z_top, y_top, y_foot, out_dir=1.0, w=C, rise=0.3, tread=0.42, mat="limestone_blocks"):
    """Steps from y_foot up to y_top, the top one ending at z_top, running out
    along +z (out_dir 1) or -z, each a block down to y_foot. Returns the
    foot's z."""
    n = max(1, round((y_top - y_foot) / rise))
    rise = (y_top - y_foot) / n
    for k in range(1, n + 1):
        za = z_top + out_dir * (n - k) * tread
        zb = za + out_dir * tread
        lo, hi = min(za, zb), max(za, zb)
        top = y_foot + k * rise
        m.merge(box(w, top - y_foot, hi - lo, {"top": mat, "default": mat}, center=(x, (top + y_foot) / 2,
                                                                                   (lo + hi) / 2)))
        asm.box_collider(out, "outside_stair", (x - w / 2, y_foot, lo), (x + w / 2, top, hi))
    return z_top + out_dir * n * tread


def _outside(out, plan, meta, seed, casing=None):
    """The outside of the pyramid or tomb (parts "outside_*"), holed for its
    entrances; spots["entrance"] in front of each."""
    shape = meta["shape"]
    st = STYLES[meta["variant"]]
    shell, ground = Mesh(), Mesh()
    ents = meta["entrances"]
    spots = out.meta.setdefault("outside_spots", [])

    def spot(x, y, z):
        spots.append([round(x, 3), round(y, 3), round(z, 3), 0.0])
    if shape["kind"] in ("smooth", "stepped"):
        half, top = shape["half"], shape["height"]
        if shape["kind"] == "smooth":
            def face_at(y):
                return pyr_half(y)

            def pyr_half(y):
                return max(0.0, half - y / shape["slope"])
            holes = [_porch(out, plan, meta, st, e, face_at, shell) for e in ents]
            keep = casing if casing is not None else {"smooth": 1.0, "great": 0.3}.get(meta["variant"], 1.0)
            y_case, y_cap = top * (1.0 - keep), top - 2.5

            def mat_at(y):
                return "gold_leaf" if y > y_cap else "limestone" if y > y_case else "limestone_blocks"
            for s in "snew":
                _face(shell, out, "outside_shell", s, 0.0, top, half, 0.0, half, 0.0, mat_at,
                      holes if s == "s" else (), (y_case, y_cap))
            for e, h in zip(ents, holes):
                y0 = h[1]
                x = (h[0] + h[2]) / 2
                if y0 > 0.5 and e["kind"] == "main":
                    foot = _stair(shell, out, x, face_at(y0), y0, 0.0)
                    spot(x, 0.0, foot + 1.5)
                else:
                    spot(x, max(y0, 0.0), face_at(y0) + 1.5)
        else:
            th, inset = shape["tier_h"], shape["inset"]
            holes = []
            for e in ents:
                y0 = plan.floors[e["floor"]]["y"]
                t = max(0, int(y0 // th))
                hw = half - t * inset
                h = _porch(out, plan, meta, st, e, lambda y, hw=hw: hw, shell)
                holes.append((h[0], h[1], h[2], min(h[3], (t + 1) * th)))
                spot((h[0] + h[2]) / 2, max(y0, 0.0), hw + 1.5)
            for t in range(shape["tiers"]):
                hw, ya, yb = half - t * inset, t * th, (t + 1) * th
                for s in "snew":
                    _face(shell, out, "outside_shell", s, ya, yb, hw, hw, hw, hw, lambda y: "limestone_blocks",
                          [h for h in holes if s == "s" and ya <= h[1] < yb])
                inner = half - (t + 1) * inset if t + 1 < shape["tiers"] else 0.0
                if inner > 0:
                    for q in ((-hw, inner, hw, hw), (-hw, -hw, hw, -inner), (-hw, -inner, -inner, inner),
                              (inner, -inner, hw, inner)):
                        flat_poly([(q[0], q[1]), (q[2], q[1]), (q[2], q[3]), (q[0], q[3])], yb, "limestone",
                                  cell=C, mesh=shell)
                        asm.box_collider(out, "outside_shell", (q[0], yb - 0.3, q[1]), (q[2], yb, q[3]))
                else:
                    flat_poly(_square(0.0, 0.0, hw), yb, "limestone", cell=C, mesh=shell)
                    asm.box_collider(out, "outside_shell", (-hw, yb - 0.3, -hw), (hw, yb, hw))
        _sand(ground, out, -half, -half, half, half, 10.0)
    elif shape["kind"] == "cliff":
        hx = plan.cols * C / 2 + 8.0
        z1 = plan.rows * C / 2
        z0 = -z1 - 10.0
        top = shape["height"]
        holes = [_porch(out, plan, meta, st, e, lambda y: z1, shell) for e in ents]
        _face(shell, out, "outside_shell", "s", 0.0, top, hx, hx, z1, z1, lambda y: "red_rock", holes)
        _tiled(shell, [(-hx, 0.0, z0), (hx, 0.0, z0), (hx, top, z0), (-hx, top, z0)], "red_rock", (0.0, top / 2, 0.0))
        for sgn in (-1, 1):   # the sides, not centred in z
            x = sgn * hx
            _tiled(shell, [(x, 0.0, z0), (x, 0.0, z1), (x, top, z1), (x, top, z0)], "red_rock", (0.0, top / 2, 0.0))
        flat_poly([(-hx, z0), (hx, z0), (hx, z1), (-hx, z1)], top, "sand", cell=C, mesh=shell)
        asm.box_collider(out, "outside_shell", (-hx, top - 0.3, z0), (hx, top, z1))
        for h in holes:   # a lintel carved over the door
            x = (h[0] + h[2]) / 2
            shell.merge(box(C + 1.2, 0.6, 0.3, {"front": "frieze", "default": "sandstone"},
                            center=(x, h[3] + 0.4, z1 + 0.15), top=(1.0, 1.0)))
            for sgn in (-1, 1):
                shell.merge(box(0.5, h[3] - h[1], 0.25, "sandstone", center=(x + sgn * (C / 2 + 0.25),
                                                                             (h[1] + h[3]) / 2, z1 + 0.125)))
            spot(x, h[1], z1 + 2.0)
        flat_poly([(-hx - 6, z1), (hx + 6, z1), (hx + 6, z1 + 14), (-hx - 6, z1 + 14)], 0.0, "sand", cell=C,
                  mesh=ground)
        asm.box_collider(out, "outside_ground", (-hx - 6, -0.3, z1), (hx + 6, 0.0, z1 + 14))
    elif shape["kind"] == "mastaba":
        i0, j0, i1, j1 = shape["rect"]
        hx, hz = plan.x(i1 - 1) + C / 2, plan.z(j1 - 1) + C / 2
        top = shape["height"]
        holes = [_porch(out, plan, meta, st, e, lambda y: hz, shell) for e in ents]
        for s in "snew":
            w, d = (hx, hz) if s in "sn" else (hz, hx)
            _face(shell, out, "outside_shell", s, 0.0, top, w, w, d, d, lambda y: "mud_brick" if y > top - 0.6
                  else "limestone_blocks", holes if s == "s" else (), (top - 0.6,))
        flat_poly([(-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)], top, "limestone", cell=C, mesh=shell)
        asm.box_collider(out, "outside_shell", (-hx, top - 0.3, -hz), (hx, top, hz))
        doors = [(h[0] + h[2]) / 2 for h in holes]
        x = -hx + 1.0
        while x < hx - 0.5:     # niched pilasters along the front, clear of the doors
            if all(abs(x - dx) > C / 2 + 0.4 for dx in doors):
                shell.merge(box(0.4, top - 0.7, 0.18, "limestone", center=(x, (top - 0.7) / 2, hz + 0.09)))
            x += C
        for h in holes:
            spot((h[0] + h[2]) / 2, 0.0, hz + 2.0)
        _sand(ground, out, -hx, -hz, hx, hz, 10.0)
    elif shape["kind"] == "sunken":
        hx, hz = plan.cols * C / 2 + 6.0, plan.rows * C / 2 + 6.0
        for e in ents:
            f, c = e["floor"], tuple(e["cell"])
            y0 = plan.floors[f]["y"]
            r = plan.room_at(f, c)
            ex, _, ez = plan.edge(f, c, "s")
            n = max(1, round(-y0 / 0.3))
            run = n * 0.42
            for k in range(1, n + 1):   # up from the door, out along +z
                za, zb = ez + (k - 1) * 0.42, ez + k * 0.42
                ytop = y0 + k * (-y0) / n
                shell.merge(box(C, ytop - y0, 0.42, "limestone_blocks", center=(ex, (ytop + y0) / 2, (za + zb) / 2)))
                asm.box_collider(out, "outside_stair", (ex - C / 2, y0, za), (ex + C / 2, ytop, zb))
            zt = ez + run
            for sgn in (-1, 1):
                x = ex + sgn * C / 2
                _rect_wall(shell, (x, ez), (x, zt), y0, 0.0, "bedrock", (ex, (ez + zt) / 2), (C, C), y0)
                asm.box_collider(out, "outside_shell", (min(x, x + sgn * 0.3), y0, ez),
                                 (max(x, x + sgn * 0.3), 0.0, zt))
            ytop = y0 + meta["clear"][r.id]
            _rect_wall(shell, (ex - C / 2, ez), (ex + C / 2, ez), ytop, 0.0, "bedrock", (ex, ez + 1.0), (C, C), ytop)
            for q in ((-hx, -hz, hx, ez), (-hx, zt, hx, hz), (-hx, ez, ex - C / 2, zt), (ex + C / 2, ez, hx, zt)):
                flat_poly([(q[0], q[1]), (q[2], q[1]), (q[2], q[3]), (q[0], q[3])], 0.0, "sand", cell=C, mesh=ground)
                asm.box_collider(out, "outside_ground", (q[0], -0.3, q[1]), (q[2], 0.0, q[3]))
            for sgn in (-1, 1):    # a kerb of mud brick round the cut
                ground.merge(box(0.4, 0.3, run + 0.4, "mud_brick", center=(ex + sgn * (C / 2 + 0.2), 0.15,
                                                                           (ez + zt) / 2 - 0.2)))
            spot(ex, 0.0, zt + 1.5)
    out.add("outside_shell", shell)
    if ground.tris:
        out.add("outside_ground", ground)


# --------------------------------------------------------------------------- assets

def cutaway(model, level):
    """A copy without the storeys above `level` (0 the ground, -1 the first
    storey down...), that storey's ceiling and the outside: for looking down
    into it."""
    from ..views import without_parts
    cut = W.cutaway(model, level)
    return without_parts(cut, [n for n in cut.parts if n.startswith("outside") or n.endswith("_roof")])


def plan_for(variant, seed=0):
    """The plan (procibattle.tombplan) a pyramid or tomb is built from."""
    return TP.generate(variant, seed)


def _finish(m, variant, cutaway_floor):
    m.meta["variant"] = variant
    return cutaway(m, cutaway_floor) if cutaway_floor < 99 else m


def pyramid(variant="great", seed=0, furnished=True, cutaway_floor=99, outside=True, casing=-1.0):
    """A pyramid, inside and out (see the module docstring), its entrance toward +z."""
    if variant not in TP.PYRAMIDS:
        raise ValueError(f"unknown pyramid {variant!r}: use one of {list(TP.PYRAMIDS)}")
    m = build(plan_for(variant, seed), seed, furnished=furnished, outside=outside,
              casing=None if casing < 0 else casing, name=f"pyramid_{variant}_{seed}")
    return _finish(m, variant, cutaway_floor)


def tomb(variant="rock_cut", seed=0, furnished=True, cutaway_floor=99, outside=True):
    """A rock-cut tomb, a mastaba or a sunken tomb (see the module docstring), its door toward +z."""
    if variant not in TP.TOMBS:
        raise ValueError(f"unknown tomb {variant!r}: use one of {TP.TOMBS}")
    m = build(plan_for(variant, seed), seed, furnished=furnished, outside=outside, name=f"tomb_{variant}_{seed}")
    return _finish(m, variant, cutaway_floor)


def outside(variant="great", seed=0):
    """The outside alone, holed where the entrances are."""
    m = build(plan_for(variant, seed), seed, floors=[], furnished=False, name=f"outside_{variant}_{seed}")
    m.meta["variant"] = variant
    return m


def furniture(variant="sarcophagus", seed=0):
    """A piece of tomb furniture on its own."""
    if variant not in FURNITURE:
        raise ValueError(f"unknown piece {variant!r}: use one of {PIECES}")
    got = FURNITURE[variant]()
    m = got if hasattr(got, "parts") else _one(variant, got)
    m.name = f"tomb_{variant}_{seed}"
    return m


def _clips(fn):
    def clips(variant, seed, **params):
        from .dungeon import _joint_frames
        return _joint_frames(fn(variant, seed, **params))
    return clips


_CUT = {"cutaway_floor": Param(99, -12, 99, "leave out what is above this storey (0 the ground; 99: none)"),
        "furnished": Param(True, doc="put the furniture in"),
        "outside": Param(True, doc="build the outside too")}
_TAGS = ("tomb", "walkable", "desert", "dungeon", "building")
register("tomb", "pyramid", pyramid, list(TP.PYRAMIDS), _TAGS + ("pyramid",), LAYOUT, clips=_clips(pyramid),
         params=dict(_CUT, casing=Param(-1.0, -1.0, 1.0, "how much of the casing is left, from the top "
                                                         "(-1: the variant's own)")))
register("tomb", "tomb", tomb, TP.TOMBS, _TAGS, LAYOUT, clips=_clips(tomb), params=dict(_CUT))
register("tomb", "outside", outside, TP.KINDS, ("tomb", "desert", "building", "landmark"), LAYOUT)
register("tomb", "furniture", furniture, PIECES, ("furniture", "tomb", "desert", "interior"), LAYOUT,
         clips=_clips(furniture))
