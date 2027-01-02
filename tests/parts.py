"""Splits a long list of tests into parts that run side by side, as the pull request checks do:

    python tests/games/test_games.py --part 2/4        # the second of four parts
    python tests/games/test_games.py test_golf_room    # or only these

Every test is in exactly one part, whatever SECONDS says: that only keeps the parts about as long as each other.
"""
import sys

# The tests that take much longer than the rest (seconds, roughly; the others are taken as USUAL).
SECONDS = {"test_editor_rpg2d": 283, "test_rpg2d": 247, "test_jrpg_iso": 199, "test_saves_rpg2d": 104,
           "test_tansy_vale": 94, "test_settings": 86, "test_works_map": 64, "test_golf_room": 59,
           "test_jrpg_topdown": 59, "test_example_saves": 57, "test_racing_room": 51, "test_saves_blocks": 51,
           "test_gamepad_village_and_blocks": 46, "test_venues": 46, "test_saves_3d": 44, "test_factory_mouse": 43,
           "test_2d_mouse": 42, "test_golf_room_mini": 42, "test_bramblecombe_farm": 35,
           "test_skarnfall": 25, "test_skarnfall_room": 60,
           "test_brinehollow_salvage": 60, "test_mouse_brinehollow": 40, "test_gamepad_brinehollow": 32,
           "test_voyage_racing": 270, "test_voyage_in_space": 146, "test_voyage_genome_ships": 118,
           "test_voyage_mechs": 114, "test_voyage_packed": 100, "test_voyage_genome_station": 110,
           "test_voyage_on_the_ground": 103,
           "test_voyage_cyber_city": 92, "test_voyage_hollow_world": 90, "test_voyage_giants": 83,
           "test_voyage_base_of_a_colossus": 79, "test_voyage_working_ships": 55, "test_tallow_reach": 46,
           "test_voyage_cybernetics": 44, "test_voyage_prometheus": 37, "test_voyage_radar": 28,
           "test_voyage_sea": 50, "test_voyage_in_a_headset": 47, "test_voyage_headset_on_foot": 50,
           "test_voyage_headset_picking_up": 55, "test_voyage_climbing": 60,
           "test_voyage_climbing_rocks": 50, "test_voyage_headset_mech": 127, "test_voyage_headset_driving": 153,
           "test_voyage_belt": 120, "test_voyage_asteroid": 150,
           "test_voyage_hideout": 190, "test_voyage_clans": 60, "test_voyage_digging": 200,
           "test_voyage_raft": 140, "test_voyage_raft_by_hand": 250, "test_voyage_deep": 120,
           "test_voyage_hangar": 120, "test_voyage_hangar_by_hand": 100,
           "test_voyage_takeoff": 90, "test_voyage_headset_takeoff": 60,
           "test_voyage_dock_shield": 110,
           "test_voyage_anchorage": 150, "test_voyage_big_asteroid": 130,
           "test_voyage_big_asteroid_by_hand": 90,
           "test_voyage_headset_warding": 190, "test_voyage_headset_warding_aboard": 80, "test_voyage_way_back": 37, "test_way_back": 60,
           "test_climbing_game": 60, "test_voyage_lockers": 100, "test_blocks_crawl": 30,
           "test_sneaking_crypt": 20, "test_crouch_key": 20, "test_crouch_button": 60,
           "test_blocks_crawl_by_key": 30, "test_blockhaven_headset": 50,
           "test_hands_on_crypt_foes": 20, "test_hands_on_spiral_foes": 20, "test_hands_on_blockhaven": 20,
           "test_prizes_cabinets": 17, "test_the_arcade_upstairs_by_hand": 100,
           "test_dive_out_of_time": 16, "test_voyage_ears": 45,
            "test_backrooms_game": 150, "test_backrooms_walking": 40, "test_backrooms_pools": 180, "test_backrooms_play": 90,
            "test_backrooms_aside": 200, "test_backrooms_arches": 40, "test_editor_buildings": 60,
            "test_editor_backrooms": 45, "test_underhum": 70}
USUAL = 10


def split(names, count):
    """names in `count` parts, each in the order given: the longest first, each to the part with least to do."""
    parts, load = [[] for _ in range(count)], [0] * count
    for name in sorted(names, key=lambda n: -SECONDS.get(n, USUAL)):
        k = load.index(min(load))
        parts[k].append(name)
        load[k] += SECONDS.get(name, USUAL)
    return [sorted(p, key=names.index) for p in parts]


def chosen(tests, args=None):
    """The tests (functions) the command line asks for: all of them, "--part 2/4" of them, or those named."""
    args = sys.argv[1:] if args is None else args
    by_name = {t.__name__: t for t in tests}
    if not args:
        return list(tests)
    if args[0] == "--part":
        k, _, count = args[1].partition("/")
        k, count = int(k), int(count)
        if len(args) != 2 or not 1 <= k <= count:
            sys.exit(f"--part takes k/n, with k from 1 to n, not {' '.join(args[1:])}")
        return [by_name[n] for n in split(list(by_name), count)[k - 1]]
    unknown = [a for a in args if a not in by_name]
    if unknown:
        sys.exit(f"no such test: {', '.join(unknown)}")
    return [by_name[a] for a in args]
