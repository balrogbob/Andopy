"""The backrooms: levels without end that shift behind your back, made from numbers in pieces as somebody walks.

    from procibattle import backrooms
    w = backrooms.World("yellow", seed=7)               # world.py: chunks, shifts, exits, bases
    w.walk([(0.0, 0.0)])
    mesh = backrooms.build(w, 0, 0)                     # build.py: corners and triangles, what's laid on, the light
    shade, relief = backrooms.surfaces.pictures(w.level.looks)

LEVELS holds the levels, by name: one class each, in a module of its own (levels.py says what's in one). Another is
added by writing the class and calling add().
"""
from . import surfaces
from .levels import Level

LEVELS = {}
ORDER = []                              # the numbered ones, in their order


def add(cls):
    """Puts a level in; one with a number goes into the order. (It can stand before a class.)"""
    made = cls()
    LEVELS[made.name] = made
    if made.number is not None and made.name not in ORDER:
        ORDER.append(made.name)
        ORDER.sort(key=lambda n: LEVELS[n].number)
    return cls


def level(name):
    """A level by its name, or as it is."""
    if isinstance(name, Level):
        return name
    if name not in LEVELS:
        raise ValueError(f"no level {name!r}: one of {', '.join(LEVELS)}")
    return LEVELS[name]


from .build import build, start  # noqa: E402
from .shape import Shape  # noqa: E402
from .world import CELL, KEEP, MAKE, N, Edge, Plan, World  # noqa: E402
from . import lurkers, notes, sounds, things  # noqa: E402
from . import bricks, garage, hotel, offices, playrooms, pools, tunnels, yellow  # noqa: E402

for _m in (yellow, garage, tunnels, bricks, offices, hotel, pools, playrooms):
    for _c in _m.LEVELS:
        add(_c)

__all__ = ["CELL", "KEEP", "LEVELS", "MAKE", "N", "ORDER", "Edge", "Level", "Plan", "Shape", "World", "add", "build",
           "level", "lurkers", "notes", "sounds", "start", "surfaces", "things"]
