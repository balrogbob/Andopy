"""High-detail models for games on a PC: ships from fighters to dreadnoughts with their insides, stations, people and
creatures, buildings, rocks and plants, with bevelled edges, smooth curves and real materials. Needs numpy.

    geo       the mesh builder: Solid, bevelled boxes, lathes, tubes, panelled curved hulls
    surfaces  what things are made of: tiling pictures (colour, height, normal, roughness, metal) for each material
    hulls     ships, 17 classes in six styles (forms: the shapes of the alien ones)
    stations  outposts, ports, refineries, shipyards and citadels, with hangars to fly into and halls to walk about
    habitat   buildings and whole settlements to land beside and walk into, and the rooms aboard ships
    rooms     insides: rooms, doors, furniture, lamps, where one can walk, and what a hand holds
    people    six peoples in eight roles, with 14 clips (sculpt: how they're modelled)
    wild      creatures, plants and rocks, asteroids among them

They're numpy arrays from the start (Solid.arrays()), made for a renderer with one texture array for all materials
(andopy_gui.maker.hifi_view); nothing here uses the low-poly kits' atlases. Every maker takes a detail (0 to 1) for
smaller computers and for what's far off.
"""
