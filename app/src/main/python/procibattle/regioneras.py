"""The settings regions can be settled in beyond the modern, western, medieval
and cyber eras (procibattle.region): norse, classical, eastern, bazaar,
steampunk, gothic, wasteland and jungle. Each is one table of what stands
where, all taken from that setting's kit:

- layout: the atlas a chunk is built into; style: the ground that suits it best
- ground: wilds materials of its lots, streets, sites and parks
- catalogue: buildings by role (house, terrace, main, midtown, downtown), as
  (asset, variant, weight) or (asset, variant, weight, "once")
- landmarks: what a town or a city gets a block for, most wanted first; a list
  in a list is a choice of one
- farm: the farmhouse, then its outbuildings; farm_props; fields: what grows
  round farms and villages (None: nothing)
- road: the tile of a road, and of a junction if that differs; along: which way
  the road tile's markings run ("" if it has none)
- winter: landmarks instead of those, where the ground is snowed under; snowy:
  the assets with a "snow" parameter, set to match the style's season
- lamp, trees, yard: things along the streets and beside the houses
- square: a paved middle to the town: its tile, what stands at its centre and
  the stalls round it; park: the centre and the things round a green
- wall: what rings a town ("town") or only a city ("city"): the run, the gate
  and its width, the corner and how far from the corner the wall starts

No numpy needed here; region.py reads it.
"""

ERAS = {
    "norse": dict(
        layout="frost", style="highlands",
        ground=dict(lot="grass", street="mud", site="dirt", park="grass"),
        catalogue={
            "house": [("norse/building", "longhouse", 2), ("norse/building", "hut", 3),
                      ("norse/building", "storehouse", 0.7), ("norse/building", "smithy", 0.4)],
            "main": [("norse/building", "longhouse", 3), ("norse/building", "great_hall", 1, "once"),
                     ("norse/building", "smithy", 1), ("norse/building", "storehouse", 1),
                     ("norse/building", "hut", 1), ("norse/building", "boathouse", 0.6),
                     ("norse/building", "watchtower", 0.4, "once")],
        },
        landmarks={"town": [("norse/building", "great_hall")],
                   "city": [("norse/building", "great_hall"), ("norse/building", "boathouse"),
                            ("norse/building", "great_hall")]},
        winter={"town": [[("norse/patch", "village"), ("norse/patch", "farmstead")]],   # landmarks laid on snow
                "city": [("norse/patch", "village"), ("norse/patch", "farmstead")]},
        snowy=("norse/building", "norse/prop", "norse/wall"),                           # these take a snow parameter
        farm=[("norse/building", "longhouse"), ("norse/building", "storehouse"), ("norse/building", "hut"),
              ("norse/building", "smithy"), ("norse/building", "boathouse")],
        farm_props=[("norse/prop", ["drying_rack", "barrels", "well", "fire_pit", "cauldron"]),
                    ("medieval/prop", ["haystack", "woodpile"])],
        fields=["pasture", "plowed", "pasture", "wheat"],
        road=("medieval/ground", "path"), lamp=("medieval/prop", "brazier"),
        trees=[("forest/tree", "pine"), ("forest/tree", "birch"), ("forest/tree", "spruce")],
        yard=[("norse/prop", "drying_rack"), ("norse/prop", "barrels"), ("norse/prop", "shield_rack"),
              ("norse/prop", "weapon_rack"), ("norse/prop", "carved_post")],
        square=dict(tile=("medieval/ground", "path"), centre=("norse/prop", "fire_pit"),
                    ring=[("norse/prop", "runestone"), ("norse/prop", "carved_post"), ("norse/prop", "long_table")]),
        park=dict(centre=("norse/prop", "well"), ring=[("norse/prop", "runestone")]),
        wall=dict(of=("town", "city"), run=("norse/wall", "palisade"), gate=("norse/wall", "gate", 7.9),
                  corner=("norse/building", "watchtower", 1.8))),
    "classical": dict(
        layout="heritage", style="coast",
        ground=dict(lot="sand", street="gravel", site="sand", park="grass"),
        catalogue={
            "house": [("classical/building", "house", 4), ("classical/building", "villa", 1)],
            "terrace": [("classical/building", "house", 1)],
            "main": [("classical/building", "shop", 3), ("classical/building", "house", 2),
                     ("classical/building", "stoa", 0.7, "once"), ("classical/temple", "prostyle", 1, "once"),
                     ("classical/building", "tenement", 0.7)],
            "midtown": [("classical/building", "house", 2), ("classical/building", "shop", 2),
                        ("classical/building", "tenement", 1.5)],
            "downtown": [("classical/building", "tenement", 3), ("classical/building", "shop", 2),
                         ("classical/building", "stoa", 1), ("classical/temple", "prostyle", 0.5)],
        },
        landmarks={"town": [("classical/patch", "forum"), ("classical/building", "theatre"),
                            ("classical/patch", "sanctuary")],
                   "city": [("classical/patch", "forum"), ("classical/building", "arena"),
                            ("classical/temple", "peripteral"), ("classical/building", "theatre"),
                            ("classical/patch", "sanctuary"), ("classical/patch", "olive_grove")]},
        farm=[("classical/building", "villa"), ("classical/building", "house"), ("medieval/building", "barn"),
              ("classical/building", "shop")],
        farm_props=[("classical/prop", ["amphora_rack", "olive_press", "urn"]),
                    ("medieval/cart", ["cart", "hay_cart"])],
        fields=["wheat", "plowed", "wheat", "pasture"],
        road=("classical/ground", "paving"), lamp=("classical/prop", "brazier"),
        trees=[("classical/plant", "cypress"), ("classical/plant", "olive_tree"), ("classical/plant", "stone_pine")],
        yard=[("classical/prop", "amphora_rack"), ("classical/prop", "urn"), ("classical/prop", "bust"),
              ("classical/plant", "laurel_bush"), ("classical/plant", "vine_pergola")],
        square=dict(tile=("classical/ground", "travertine"), centre=("classical/prop", "fountain"),
                    ring=[("classical/prop", "statue"), ("classical/plant", "cypress"), ("classical/prop", "altar")]),
        park=dict(centre=("classical/prop", "statue"), ring=[("classical/prop", "urn")])),
    "eastern": dict(
        layout="pagoda", style="autumn",
        ground=dict(lot="grass", street="gravel", site="grass", park="moss"),
        catalogue={
            "house": [("eastern/building", "house", 5), ("eastern/building", "tea_house", 1)],
            "main": [("eastern/building", "house", 3), ("eastern/building", "tea_house", 2),
                     ("eastern/building", "hall", 1), ("eastern/building", "pavilion", 0.5),
                     ("eastern/building", "bell_tower", 0.8, "once"), ("eastern/building", "pagoda", 0.6, "once")],
            "downtown": [("eastern/building", "hall", 3), ("eastern/building", "house", 2),
                         ("eastern/building", "tea_house", 1), ("eastern/building", "pagoda", 0.5)],
        },
        landmarks={"town": [("eastern/patch", "temple"),
                            [("eastern/patch", "cherry_park"), ("eastern/patch", "garden")]],
                   "city": [("eastern/patch", "temple"), ("eastern/patch", "cherry_park"), ("eastern/patch", "garden"),
                            ("eastern/patch", "bamboo_grove")]},
        farm=[("eastern/building", "house"), ("eastern/building", "tea_house"), ("eastern/building", "house"),
              ("eastern/building", "pavilion")],
        farm_props=[("eastern/prop", ["hand_cart", "water_basin", "stone_lantern"]), ("medieval/prop", ["haystack"])],
        fields=["eastern/ground/rice_paddy", "eastern/ground/rice_paddy", "crops"],
        road=("eastern/ground", "path"), lamp=("eastern/prop", "stone_lantern"),
        trees=[("eastern/tree", "cherry"), ("eastern/tree", "maple"), ("eastern/tree", "garden_pine"),
               ("eastern/tree", "bamboo")],
        yard=[("eastern/prop", "dwarf_pine"), ("eastern/prop", "water_basin"), ("eastern/prop", "scholar_rock"),
              ("eastern/prop", "hand_cart"), ("eastern/plant", "azalea")],
        square=dict(tile=("eastern/ground", "paving"), centre=("eastern/prop", "incense_burner"),
                    ring=[("eastern/prop", "stone_lantern"), ("eastern/tree", "cherry"), ("eastern/prop", "drum")]),
        park=dict(centre=("eastern/building", "pavilion"), ring=[("eastern/prop", "stone_lantern")]),
        wall=dict(of=("city",), run=("eastern/structure", "wall"), gate=("eastern/building", "gate", 7.4),
                  corner=("eastern/building", "bell_tower", 2.9))),
    "bazaar": dict(
        layout="bazaar", style="desert",
        ground=dict(lot="sand", street="sand", site="sand", park="dry_grass"),
        catalogue={
            "house": [("bazaar/building", "house", 5), ("bazaar/building", "tower_house", 1),
                      ("bazaar/building", "courtyard_house", 1)],
            "main": [("bazaar/building", "house", 3), ("bazaar/building", "tower_house", 1),
                     ("bazaar/building", "courtyard_house", 1), ("bazaar/building", "domed_hall", 1, "once"),
                     ("bazaar/building", "tower", 0.7, "once"), ("bazaar/stall", "spices", 0.6),
                     ("bazaar/stall", "rugs", 0.6), ("bazaar/stall", "fruit", 0.6)],
            "downtown": [("bazaar/building", "courtyard_house", 2), ("bazaar/building", "tower_house", 2),
                         ("bazaar/building", "house", 2), ("bazaar/building", "domed_hall", 1)],
        },
        landmarks={"town": [("bazaar/patch", "market"), [("bazaar/building", "caravanserai"),
                                                         ("bazaar/patch", "caravan")]],
                   "city": [("bazaar/patch", "market"), ("bazaar/building", "caravanserai"),
                            ("bazaar/patch", "courtyard"), ("bazaar/patch", "caravan"), ("bazaar/patch", "oasis")]},
        farm=[("bazaar/building", "courtyard_house"), ("bazaar/building", "house"), ("bazaar/building", "tower_house"),
              ("bazaar/building", "house")],
        farm_props=[("bazaar/prop", ["well", "pottery", "cart", "planter"]), ("bazaar/animal", ["camel", "donkey"])],
        fields=["plowed", "crops", "pasture"],
        road=("bazaar/ground", "cobbles"), lamp=("bazaar/prop", "planter"),
        trees=[("bazaar/tree", "date_palm"), ("bazaar/tree", "fig"), ("bazaar/tree", "orange")],
        yard=[("bazaar/prop", "pottery"), ("bazaar/prop", "rug_pile"), ("bazaar/prop", "spice_sacks"),
              ("bazaar/prop", "planter"), ("bazaar/plant", "bougainvillea")],
        square=dict(tile=("bazaar/ground", "paving"), centre=("bazaar/prop", "fountain"),
                    ring=[("bazaar/stall", "spices"), ("bazaar/stall", "fruit"), ("bazaar/stall", "cloth"),
                          ("bazaar/stall", "brass"), ("bazaar/stall", "pottery"), ("bazaar/stall", "lamps")]),
        park=dict(centre=("bazaar/prop", "well"), ring=[("bazaar/prop", "planter")]),
        wall=dict(of=("town", "city"), run=("bazaar/structure", "wall"), gate=("bazaar/building", "gate", 12.0),
                  corner=("bazaar/building", "tower_house", 2.6))),
    "steampunk": dict(
        layout="salvage", style="temperate",
        ground=dict(lot="grass", street="gravel", site="dirt", park="grass"),
        catalogue={
            "house": [("steampunk/structure", "terrace", 5), ("steampunk/structure", "workshop", 1)],
            "terrace": [("steampunk/structure", "terrace", 1)],
            "main": [("steampunk/structure", "shop", 4), ("steampunk/structure", "terrace", 2),
                     ("steampunk/structure", "workshop", 1), ("steampunk/structure", "clock_tower", 1, "once")],
            "midtown": [("steampunk/structure", "terrace", 3), ("steampunk/structure", "workshop", 1),
                        ("steampunk/structure", "shop", 1), ("steampunk/structure", "chimney_stack", 0.4)],
            "downtown": [("steampunk/structure", "shop", 3), ("steampunk/structure", "terrace", 3),
                         ("steampunk/structure", "clock_tower", 0.6, "once")],
        },
        landmarks={"town": [("steampunk/structure", "factory"), [("steampunk/patch", "airfield"),
                                                                 ("steampunk/patch", "foundry_yard")]],
                   "city": [("steampunk/structure", "factory"), ("steampunk/patch", "airfield"),
                            ("steampunk/patch", "foundry_yard"), ("steampunk/structure", "gas_holder"),
                            ("steampunk/structure", "factory"), ("steampunk/structure", "airship_dock")]},
        farm=[("steampunk/structure", "terrace"), ("steampunk/structure", "workshop"), ("town/farm", "barn"),
              ("town/farm", "silo")],
        farm_props=[("steampunk/prop", ["pressure_tank", "gear_pile", "coal_scuttle"]),
                    ("steampunk/vehicle", ["traction_engine", "steam_carriage"])],
        fields=["crops", "wheat", "plowed", "pasture"],
        road=("steampunk/ground", "cobble"), lamp=("steampunk/prop", "gas_lamp"),
        trees=[("forest/tree", "oak"), ("forest/tree", "maple")],
        yard=[("steampunk/prop", "pipe_cluster"), ("steampunk/prop", "steam_vent"), ("steampunk/prop", "gear_pile"),
              ("steampunk/vehicle", "steam_carriage"), ("steampunk/vehicle", "high_wheeler")],
        square=dict(tile=("steampunk/ground", "soot_brick"), centre=("steampunk/structure", "clock_tower"),
                    ring=[("steampunk/prop", "gas_lamp"), ("steampunk/vehicle", "steam_carriage"),
                          ("steampunk/machine", "beam_engine")]),
        park=dict(centre=("steampunk/machine", "telescope"), ring=[("steampunk/prop", "gas_lamp")])),
    "gothic": dict(
        layout="heritage", style="autumn",
        ground=dict(lot="dirt", street="mud", site="grass", park="grass"),
        catalogue={
            "house": [("gothic/structure", "cottage", 3), ("gothic/structure", "townhouse", 2)],
            "terrace": [("gothic/structure", "townhouse", 1)],
            "main": [("gothic/structure", "townhouse", 5), ("gothic/structure", "chapel", 1, "once"),
                     ("gothic/structure", "cottage", 1)],
            "midtown": [("gothic/structure", "townhouse", 5), ("gothic/structure", "cottage", 1),
                        ("gothic/structure", "haunted_manor", 0.3)],
            "downtown": [("gothic/structure", "townhouse", 5), ("gothic/structure", "haunted_manor", 0.8),
                         ("gothic/structure", "chapel", 0.5, "once")],
        },
        landmarks={"town": [("gothic/patch", "graveyard"), [("gothic/patch", "haunted_grounds"),
                                                            ("gothic/patch", "abbey_ruins")]],
                   "city": [("gothic/patch", "graveyard"), ("gothic/patch", "haunted_grounds"),
                            ("gothic/patch", "abbey_ruins"), ("gothic/patch", "pumpkin_field")]},
        farm=[("gothic/structure", "cottage"), ("medieval/building", "barn"), ("medieval/building", "windmill"),
              ("gothic/structure", "cottage")],
        farm_props=[("gothic/prop", ["scarecrow", "pumpkin", "well", "cauldron"]),
                    ("medieval/cart", ["cart", "wagon"])],
        fields=["plowed", "wheat", "pasture"],
        road=("gothic/ground", "cobble"), lamp=("gothic/prop", "lantern_post"),
        trees=[("gothic/plant", "dead_oak"), ("gothic/plant", "yew"), ("gothic/plant", "weeping_willow")],
        yard=[("gothic/prop", "jack_lantern"), ("gothic/prop", "pumpkin"), ("gothic/prop", "bench"),
              ("gothic/plant", "thorn_bush"), ("gothic/plant", "toadstools")],
        square=dict(tile=("gothic/ground", "flagstone"), centre=("gothic/prop", "well"),
                    ring=[("gothic/prop", "lantern_post"), ("gothic/prop", "gargoyle"), ("gothic/prop", "bench")]),
        park=dict(centre=("gothic/structure", "mausoleum"), ring=[("gothic/grave", "angel"), ("gothic/grave", "cross"),
                                                                 ("gothic/grave", "headstone")]),
        wall=dict(of=("city",), run=("medieval/town_wall", "straight"), gate=("medieval/town_wall", "gate", 9.0),
                  corner=("medieval/town_wall", "round_tower", 3.0), gate_from_end=True)),
    "wasteland": dict(
        layout="salvage", style="wasteland",
        ground=dict(lot="cracked_earth", street="gravel", site="cracked_earth", park="dry_grass"),
        catalogue={
            "house": [("wasteland/structure", "scrap_shack", 4), ("wasteland/structure", "lean_to", 1.5),
                      ("wasteland/structure", "ruined_block", 1)],
            "main": [("wasteland/structure", "scrap_shack", 4), ("wasteland/structure", "ruined_block", 2),
                     ("wasteland/structure", "watchtower", 0.6), ("wasteland/structure", "lean_to", 1),
                     ("wasteland/structure", "water_tower", 0.8, "once"),
                     ("wasteland/structure", "bunker", 0.6, "once")],
            "midtown": [("wasteland/structure", "ruined_block", 3), ("wasteland/structure", "scrap_shack", 2)],
            "downtown": [("wasteland/structure", "ruined_block", 6), ("wasteland/structure", "scrap_shack", 1)],
        },
        landmarks={"town": [("wasteland/patch", "scrapyard"), [("wasteland/patch", "rad_zone"),
                                                               ("wasteland/patch", "ruined_town")]],
                   "city": [("wasteland/patch", "scrapyard"), ("wasteland/patch", "settlement"),
                            ("wasteland/patch", "ruined_town"), ("wasteland/patch", "rad_zone"),
                            ("wasteland/patch", "scrapyard")]},
        farm=[("wasteland/structure", "scrap_shack"), ("wasteland/structure", "water_tower"),
              ("wasteland/structure", "lean_to"), ("town/farm", "windpump"), ("wasteland/structure", "watchtower")],
        farm_props=[("wasteland/prop", ["generator", "wind_turbine", "scrap_pile", "burn_barrel"]),
                    ("wasteland/wreck", ["pickup", "van"])],
        fields=None,
        road=("wasteland/ground", "cracked_road"), junction=("wasteland/ground", "cracked_earth"), along="ew",
        lamp=("wasteland/prop", "burn_barrel"),
        trees=[("wasteland/plant", "dead_tree"), ("wasteland/plant", "dry_bush"), ("wasteland/plant", "glow_cactus")],
        yard=[("wasteland/prop", "tyre_pile"), ("wasteland/prop", "scrap_pile"), ("wasteland/prop", "rad_barrel"),
              ("wasteland/wreck", "sedan"), ("wasteland/wreck", "pickup"), ("wasteland/prop", "scavenger_cart")],
        square=dict(tile=("wasteland/ground", "wasteland"), centre=("wasteland/structure", "water_tower"),
                    ring=[("wasteland/structure", "lean_to"), ("wasteland/prop", "burn_barrel"),
                          ("wasteland/prop", "scavenger_cart")]),
        park=dict(centre=("wasteland/wreck", "bus"), ring=[("wasteland/prop", "tyre_pile"),
                                                           ("wasteland/prop", "scrap_pile")]),
        wall=dict(of=("town", "city"), run=("wasteland/structure", "scrap_wall"),
                  gate=("wasteland/structure", "gate", 4.1), gate_from_end=True,
                  corner=("wasteland/structure", "watchtower", 1.7))),
    "jungle": dict(
        layout="ember", style="jungle",
        ground=dict(lot="grass", street="dirt", site="grass", park="moss"),
        catalogue={
            "house": [("stepped/building", "house", 3), ("stepped/building", "round_house", 2),
                      ("jungle/camp", "stilt_hut", 2), ("stepped/building", "granary", 0.6)],
            "main": [("stepped/building", "house", 3), ("stepped/building", "market_stall", 1),
                     ("stepped/building", "sweat_bath", 0.6), ("stepped/monument", "platform", 0.8, "once"),
                     ("stepped/monument", "round_temple", 0.7, "once"), ("jungle/camp", "lookout", 0.4)],
            "downtown": [("stepped/building", "house", 2), ("stepped/monument", "round_temple", 1),
                         ("stepped/monument", "platform", 1), ("stepped/monument", "palace", 1.5)],
        },
        landmarks={"town": [[("stepped/monument", "temple_pyramid"), ("stepped/monument", "radial_pyramid")],
                            ("stepped/patch", "market"), ("jungle/patch", "temple")],
                   "city": [("stepped/monument", "temple_pyramid"), ("stepped/monument", "radial_pyramid"),
                            ("stepped/monument", "ball_court"), ("stepped/patch", "market"),
                            ("stepped/monument", "palace"), ("jungle/patch", "temple")]},
        farm=[("stepped/building", "house"), ("stepped/building", "granary"), ("stepped/building", "round_house"),
              ("jungle/camp", "stilt_hut"), ("stepped/building", "sweat_bath")],
        farm_props=[("stepped/prop", ["pottery", "grinding_stone", "brazier"]),
                    ("jungle/camp", ["campfire", "hammock"])],
        fields=["stepped/ground/milpa", "stepped/ground/milpa", "crops"],
        road=("stepped/ground", "causeway"), lamp=("stepped/prop", "brazier"),
        trees=[("stepped/tree", "palm"), ("stepped/tree", "cacao"), ("jungle/tree", "banana")],
        yard=[("stepped/prop", "pottery"), ("stepped/prop", "grinding_stone"), ("stepped/plant", "agave"),
              ("jungle/plant", "heliconia"), ("jungle/plant", "fern")],
        square=dict(tile=("stepped/ground", "plaza"), centre=("stepped/prop", "altar"),
                    ring=[("stepped/prop", "stela"), ("stepped/prop", "serpent_head"),
                          ("stepped/prop", "feather_standard")]),
        park=dict(centre=("jungle/ruin", "carved_head"), ring=[("jungle/ruin", "stele"), ("jungle/ruin", "pillar")])),
}

PATCH = 32.0    # metres: a patch as a landmark fills a town block

# (x0, z0, x1, z1) metres of each building, front at +z, as in region.FOOT
FOOT = {
    ("norse/building", "longhouse"): (-10.0, -4.0, 9.0, 4.5),
    ("norse/building", "great_hall"): (-13.0, -5.0, 12.0, 6.5), ("norse/building", "hut"): (-3.0, -2.0, 3.0, 2.0),
    ("norse/building", "storehouse"): (-2.0, -2.0, 2.0, 2.5), ("norse/building", "smithy"): (-3.0, -2.5, 3.0, 2.5),
    ("norse/building", "boathouse"): (-7.5, -3.5, 7.5, 3.5), ("norse/building", "watchtower"): (-2.0, -2.0, 2.0, 3.0),
    ("classical/building", "house"): (-5.0, -5.0, 5.0, 6.0), ("classical/building", "shop"): (-4.0, -4.0, 4.0, 5.5),
    ("classical/building", "tenement"): (-8.0, -6.0, 8.0, 6.5),
    ("classical/building", "villa"): (-9.5, -7.5, 9.5, 7.5), ("classical/building", "stoa"): (-12.5, -3.0, 12.5, 3.0),
    ("classical/building", "theatre"): (-15.0, -15.0, 15.0, 6.0),
    ("classical/building", "arena"): (-18.5, -13.5, 18.5, 13.5),
    ("classical/temple", "prostyle"): (-4.5, -5.5, 4.5, 8.0),
    ("classical/temple", "peripteral"): (-7.5, -13.5, 7.5, 13.5),
    ("eastern/building", "pagoda"): (-5.0, -5.0, 5.0, 5.5), ("eastern/building", "hall"): (-10.0, -6.5, 10.0, 8.5),
    ("eastern/building", "house"): (-5.0, -4.0, 5.0, 4.0), ("eastern/building", "tea_house"): (-3.5, -3.0, 3.5, 3.5),
    ("eastern/building", "bell_tower"): (-3.0, -3.0, 3.0, 3.0),
    ("eastern/building", "pavilion"): (-4.5, -4.5, 4.5, 4.5),
    ("bazaar/building", "house"): (-4.0, -3.5, 4.5, 4.0), ("bazaar/building", "tower_house"): (-3.0, -3.0, 3.0, 3.5),
    ("bazaar/building", "domed_hall"): (-5.0, -5.0, 5.0, 5.5),
    ("bazaar/building", "courtyard_house"): (-8.0, -8.0, 8.0, 8.0),
    ("bazaar/building", "caravanserai"): (-16.0, -16.0, 16.0, 16.5),
    ("bazaar/building", "tower"): (-2.5, -2.5, 2.5, 2.5), ("bazaar/stall", "spices"): (-2.0, -1.5, 2.0, 1.5),
    ("bazaar/stall", "rugs"): (-2.0, -1.5, 2.0, 1.5), ("bazaar/stall", "fruit"): (-2.0, -1.5, 2.0, 1.5),
    ("steampunk/structure", "terrace"): (-4.0, -5.0, 4.0, 6.0),
    ("steampunk/structure", "shop"): (-4.5, -4.5, 4.5, 6.0),
    ("steampunk/structure", "workshop"): (-5.0, -4.0, 5.0, 4.0),
    ("steampunk/structure", "factory"): (-10.5, -9.5, 10.5, 7.0),
    ("steampunk/structure", "clock_tower"): (-2.5, -2.5, 2.5, 2.5),
    ("steampunk/structure", "chimney_stack"): (-2.0, -2.0, 2.0, 2.0),
    ("steampunk/structure", "gas_holder"): (-6.5, -6.5, 6.5, 6.5),
    ("steampunk/structure", "airship_dock"): (-5.0, -8.5, 3.5, 8.5),
    ("gothic/structure", "townhouse"): (-4.0, -5.0, 4.0, 6.0),
    ("gothic/structure", "cottage"): (-5.5, -3.5, 5.5, 3.5), ("gothic/structure", "chapel"): (-3.5, -5.5, 3.5, 5.5),
    ("gothic/structure", "haunted_manor"): (-6.5, -5.0, 7.5, 7.5),
    ("wasteland/structure", "scrap_shack"): (-3.0, -2.5, 3.0, 2.5),
    ("wasteland/structure", "lean_to"): (-2.0, -1.5, 2.0, 1.5),
    ("wasteland/structure", "ruined_block"): (-4.5, -4.5, 4.5, 4.5),
    ("wasteland/structure", "watchtower"): (-2.0, -2.0, 2.0, 2.0),
    ("wasteland/structure", "bunker"): (-4.5, -5.0, 4.5, 4.0),
    ("wasteland/structure", "water_tower"): (-2.0, -2.0, 2.0, 2.0),
    ("stepped/building", "house"): (-3.5, -2.5, 3.5, 3.5),
    ("stepped/building", "round_house"): (-3.5, -3.5, 3.5, 3.5),
    ("stepped/building", "granary"): (-2.0, -2.0, 2.0, 2.5),
    ("stepped/building", "sweat_bath"): (-2.0, -2.5, 2.0, 3.0),
    ("stepped/building", "market_stall"): (-2.0, -1.5, 2.0, 1.5),
    ("jungle/camp", "stilt_hut"): (-2.5, -2.5, 2.5, 3.0), ("jungle/camp", "lookout"): (-2.0, -2.0, 2.0, 2.0),
    ("stepped/monument", "platform"): (-7.0, -7.0, 7.0, 7.0),
    ("stepped/monument", "round_temple"): (-8.0, -8.0, 8.0, 8.0),
    ("stepped/monument", "palace"): (-16.0, -6.5, 16.0, 8.5),
    ("stepped/monument", "temple_pyramid"): (-12.5, -12.5, 12.5, 19.0),
    ("stepped/monument", "radial_pyramid"): (-14.0, -14.0, 14.0, 14.0),
    ("stepped/monument", "ball_court"): (-7.0, -15.0, 7.0, 15.0),
}


def footprint(asset, variant):
    if asset.endswith("/patch"):
        h = PATCH / 2
        return (-h, -h, h, h)
    return FOOT.get((asset, variant))


def landmarks(era, kind, rng, winter=False):
    """(asset, variant, params) of the sites a town or city gets, most wanted first."""
    out = []
    e = ERAS[era]
    for item in (e["winter"] if winter and "winter" in e else e["landmarks"])[kind]:
        asset, variant = rng.choice(item) if isinstance(item, list) else item
        out.append((asset, variant, {"size": PATCH} if asset.endswith("/patch") else {}))
    return out


def dress(era, placements, winter):
    """Snow on the roofs in winter and none in summer, for the assets that take it."""
    for p in placements:
        if p["asset"] in ERAS[era].get("snowy", ()):
            p["params"]["snow"] = 0.6 if winter else 0.0


def road_tiles(era):
    """region.ROAD_TILES' table for an era: {shape: (asset, variant, base openings)}."""
    e = ERAS[era]
    road, along = e["road"], e.get("along", "")
    cross = e.get("junction", road)
    return {k: (road + (along,)) if k in ("straight", "end") else (cross + ("",))
            for k in ("straight", "corner", "tee", "cross", "end", "none")}


def layers(style):
    """Scatter layers per ground type for the jungle and the wasteland."""
    from .scatter import Layer
    if style == "jungle":
        def j(v, spacing, density=0.5, radius=0.6, cluster=0.3, kind="plant"):
            return Layer(f"jungle/{kind}", v, spacing=spacing, density=density, radius=radius, cluster=cluster)
        trees = {"canopy": 3, "kapok": 1, "jungle_palm": 2, "tree_fern": 2, "banana": 1, "strangler_fig": 0.5}
        return {"forest": [j(trees, 9.0, 0.85, 1.2, 0.2, "tree"),
                           j({"monstera": 2, "elephant_ear": 2, "fern": 3, "heliconia": 1, "bromeliad": 1}, 5.0, 0.6)],
                "grass": [j({"jungle_palm": 2, "banana": 2, "tree_fern": 1, "canopy": 1}, 22.0, 0.45, 1.0, 0.5, "tree"),
                          j({"fern": 3, "elephant_ear": 1, "heliconia": 1}, 12.0, 0.45),
                          j({"fallen_pillar": 1, "stele": 1, "wall": 1}, 110.0, 0.3, 2.0, 0.0, "ruin")],
                "scrub": [j({"cycad": 2, "bamboo": 2}, 14.0, 0.45, 0.8, 0.4, "tree")],
                "marsh": [j({"giant_lily": 1, "elephant_ear": 2, "fern": 2}, 6.0, 0.5),
                          j({"jungle_palm": 1, "strangler_fig": 1}, 24.0, 0.4, 1.2, 0.0, "tree")],
                "shore": [j({"jungle_palm": 1}, 18.0, 0.35, 0.8, 0.3, "tree")],
                "rock": [Layer("forest/rock", {"mossy": 2, "boulder": 1}, spacing=14.0, density=0.45, radius=1.3)]}

    def w(kind, v, spacing, density=0.45, radius=0.8, cluster=0.2):
        return Layer(f"wasteland/{kind}", v, spacing=spacing, density=density, radius=radius, cluster=cluster)
    return {"scrub": [w("plant", {"dry_bush": 3, "weeds": 3, "tumbleweed": 1, "dead_tree": 1}, 9.0, 0.45),
                      w("wreck", {"sedan": 2, "van": 1, "truck": 1}, 120.0, 0.3, 4.0, 0.0),
                      w("prop", {"tyre_pile": 1, "scrap_pile": 2, "rad_barrel": 1}, 60.0, 0.3, 1.5, 0.0)],
            "sand": [w("plant", {"tumbleweed": 1, "dry_bush": 3, "weeds": 2, "dead_tree": 1.5}, 11.0, 0.45),
                     w("wreck", {"pickup": 1, "sedan": 1, "bus": 0.5}, 100.0, 0.35, 4.0, 0.0),
                     w("prop", {"scrap_pile": 2, "tyre_pile": 1, "signpost": 0.5}, 50.0, 0.35, 1.5, 0.0)],
            "rock": [Layer("desert/rock", {"boulder": 2, "slab": 1, "rock_pile": 1}, spacing=14.0, density=0.5,
                           radius=1.2)],
            "river": [w("plant", {"glow_fungus": 2, "weeds": 2}, 10.0, 0.5)],
            "shore": [w("plant", {"glow_fungus": 1, "dead_tree": 1}, 16.0, 0.4)]}
