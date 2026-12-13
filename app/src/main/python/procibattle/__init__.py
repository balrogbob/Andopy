"""Procibattle: procedural generators for a small RTS.

    from procibattle import units, buildings, terrain, faction

    tank = units.tank("heavy", seed=3)               # mesh.Model (standard library only)
    hq = buildings.build("hq", seed=1, stage=0.5)    # half-built
    m = terrain.generate(128, players=4, style="islands", seed=7)   # numpy
    f = faction.generate(5)                          # name, doctrine, roster, colours...

Geometry (units, buildings, props, mesh, lod, names, atlas, faction.generate)
needs only the standard library; anything producing pixels or audio needs numpy.
Command line: python -m procibattle -h
"""

__version__ = "0.2.0"
