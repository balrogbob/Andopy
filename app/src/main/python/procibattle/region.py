"""Regions: square kilometres of land with its towns. Needs numpy.

A region is a stretch of country on an 8 m grid (the road tile), a few km
across: terrain shaped by a style (hills and mountain ranges, coasts, rivers
that cut valleys, forest, desert, snow, marsh), and settlements of an era
joined by roads: farmsteads and hamlets, villages strung along a main street,
towns and cities on a street grid. Towns and cities hold their landmarks on
sites of merged blocks: in the modern era malls, schools (with their fields),
hospitals, fire, ambulance and police stations, stadiums and pools; in the
medieval era castles and town walls; in the cyber era megablocks. Eight more
settings (norse, classical, eastern, bazaar, steampunk, gothic, wasteland and
jungle) are tables in procibattle.regioneras. The
towns of an intelligent race (race=, procibattle.settlement) are built their
own way: tents, pods, domes, spires and landing pads, as far along as they are.

    from procibattle import region
    r = region.generate("temperate", era="modern", seed=3)          # 2 km square
    r.settlements                    # name, kind, rect, level, landmarks, lots
    img = r.map_image()              # an illustrated map (towns named)
    r.height_at(120.0, -40.0)        # ground height under a point (metres)
    items = r.instances()            # every placed asset: buildings, road tiles,
                                     # fields, trees...: {"asset", "variant", "seed",
                                     # "params", "pos", "rot", "chunk"}
    c = r.chunk(3, 5)                # one 128 m chunk: its ground Model and instances
    m = r.chunk_model(3, 5)          # the chunk built as one prefab (previews)
    region.write(r, "out/region", chunks="all", engine="godot")

Coordinates are metres, +Y up, +X east, +Z south, the region centred on the
origin. Grid cells are (i, j) = (column east, row south). Every asset is
placed the way its kit stands it (front facing +z), turned by rot[1] radians
about y; road tiles on a slope also carry a tilt (rot[0]) so their ends meet.

Planet surfaces: generate(..., at=(ax, az)) builds the region at that place
on an endless grid of regions with the same seed and style. Height, water,
rivers and biomes are functions of world position, so neighbouring regions
meet seamlessly; roads leave each edge at points both neighbours agree on;
settlements keep clear of the edges.
"""

import heapq
import json
import math
import os
import random
import warnings

import numpy as np

from . import regioneras
from .regioneras import ERAS as NEW   # the settings whose tables are in regioneras.py

CELL = 8.0       # metres: one road tile
PITCH = 6        # cells from one town street to the next (a 40 m block and an 8 m street)
CHUNK = 16       # cells per chunk side (128 m)
SUB = 4          # ground vertices per cell side in a chunk (2 m)
ERAS = ["modern", "western", "medieval", "cyber"] + list(NEW)
KINDS = ["farm", "village", "town", "city"]
LAYOUTS = {"modern": "urban", "western": "rustic", "medieval": "rustic", "cyber": "neon"}
LAYOUTS.update({k: v["layout"] for k, v in NEW.items()})

TYPES = ["water", "river", "shore", "grass", "forest", "scrub", "sand", "marsh", "rock", "snow", "field",
         "track", "road", "street", "lot", "site", "park"]
T = {n: k for k, n in enumerate(TYPES)}
BUILT = {T["road"], T["street"], T["lot"], T["site"], T["park"], T["track"], T["field"]}
COLOURS = {"water": (52, 92, 140), "river": (66, 120, 170), "shore": (214, 200, 152), "grass": (120, 160, 84),
           "forest": (60, 104, 56), "scrub": (168, 160, 102), "sand": (222, 196, 140), "marsh": (96, 114, 80),
           "rock": (138, 132, 124), "snow": (236, 240, 246), "field": (186, 170, 96), "track": (160, 128, 88),
           "road": (70, 70, 76), "street": (90, 90, 96), "lot": (196, 186, 170), "site": (176, 196, 150),
           "park": (104, 168, 92)}

#  relief: metres; land: how much of the world is above the sea (-1..1 bias);
#  mountains: how often ranges rise; rivers: how many (0: none); forest: share
#  of the land; desert: dry land (sand and scrub, dry riverbeds); snow: snowline
#  in metres (None: none); marsh: low wet ground; ponds: small lakes
STYLES = {
    "temperate": dict(palette="temperate", relief=55.0, land=0.35, mountains=0.6, rivers=1.0, forest=0.42,
                      desert=False, snow=95.0, marsh=0.0, ponds=0.0, season="summer"),
    "autumn": dict(palette="autumn", relief=45.0, land=0.4, mountains=0.4, rivers=1.0, forest=0.5,
                   desert=False, snow=None, marsh=0.0, ponds=0.0, season="autumn"),
    "highlands": dict(palette="temperate", relief=90.0, land=0.55, mountains=1.0, rivers=0.8, forest=0.3,
                      desert=False, snow=80.0, marsh=0.0, ponds=0.2, season="summer"),
    "coast": dict(palette="temperate", relief=40.0, land=0.1, mountains=0.3, rivers=0.9, forest=0.35,
                  desert=False, snow=None, marsh=0.0, ponds=0.0, season="summer"),
    "desert": dict(palette="desert", relief=50.0, land=0.7, mountains=0.6, rivers=0.6, forest=0.0,
                   desert=True, snow=None, marsh=0.0, ponds=0.0, season="summer"),
    "arctic": dict(palette="arctic", relief=50.0, land=0.3, mountains=0.6, rivers=0.7, forest=0.25,
                   desert=False, snow=12.0, marsh=0.0, ponds=0.3, season="winter"),
    "swamp": dict(palette="swamp", relief=14.0, land=0.25, mountains=0.0, rivers=1.4, forest=0.45,
                  desert=False, snow=None, marsh=0.5, ponds=0.6, season="summer"),
    "jungle": dict(palette="jungle", relief=42.0, land=0.35, mountains=0.4, rivers=1.4, forest=0.65,
                   desert=False, snow=None, marsh=0.2, ponds=0.3, season="summer"),
    "wasteland": dict(palette="wasteland", relief=32.0, land=0.8, mountains=0.4, rivers=0.5, forest=0.0,
                      desert=True, snow=None, marsh=0.0, ponds=0.0, season="summer", liquid="toxic"),
    # other worlds (procibattle.landing): liquid is what fills seas and rivers (None: dry beds),
    # craters: how many impact bowls, flora: the scatter set (alien plants and rock formations)
    "barren": dict(palette="barren", relief=60.0, land=2.0, mountains=0.5, rivers=0.0, forest=0.0,
                   desert=False, snow=None, marsh=0.0, ponds=0.0, season="summer", liquid=None, craters=1.0,
                   flora="barren"),
    "rust": dict(palette="rust", relief=70.0, land=1.6, mountains=0.7, rivers=0.6, forest=0.0,
                 desert=True, snow=None, marsh=0.0, ponds=0.0, season="summer", liquid=None, craters=0.4,
                 flora="rust"),
    "volcanic": dict(palette="volcanic", relief=80.0, land=0.45, mountains=0.9, rivers=1.2, forest=0.35,
                     desert=False, snow=None, marsh=0.0, ponds=0.0, season="summer", liquid="lava", craters=0.0,
                     flora="volcanic"),
    "toxic": dict(palette="toxic", relief=24.0, land=0.3, mountains=0.2, rivers=1.0, forest=0.4,
                  desert=False, snow=None, marsh=0.4, ponds=0.4, season="summer", liquid="toxic", craters=0.0,
                  flora="toxic"),
    "crystal": dict(palette="crystal", relief=60.0, land=1.4, mountains=0.8, rivers=0.0, forest=0.3,
                    desert=False, snow=None, marsh=0.0, ponds=0.0, season="summer", liquid=None, craters=0.3,
                    flora="crystal"),
    "frozen": dict(palette="frozen", relief=50.0, land=1.2, mountains=0.6, rivers=0.5, forest=0.3,
                   desert=False, snow=None, marsh=0.0, ponds=0.0, season="winter", liquid=None, craters=0.2,
                   flora="frozen"),
    "prehistoric": dict(palette="prehistoric", relief=55.0, land=0.35, mountains=0.6, rivers=1.2, forest=0.5,
                        desert=False, snow=None, marsh=0.3, ponds=0.4, season="summer", liquid="water", craters=0.0,
                        flora="prehistoric"),
    "horror": dict(palette="horror", relief=50.0, land=0.6, mountains=0.6, rivers=0.8, forest=0.45,
                   desert=False, snow=None, marsh=0.35, ponds=0.4, season="summer", liquid="toxic", craters=0.0,
                   flora="horror"),
    "cybernetic": dict(palette="cybernetic", relief=45.0, land=0.7, mountains=0.5, rivers=0.6, forest=0.35,
                       desert=False, snow=None, marsh=0.3, ponds=0.3, season="autumn", liquid="toxic", craters=0.05,
                       flora="cybernetic"),
    "robotic": dict(palette="robotic", relief=35.0, land=0.9, mountains=0.4, rivers=0.4, forest=0.3,
                    desert=False, snow=None, marsh=0.1, ponds=0.2, season="summer", liquid="water", craters=0.1,
                    flora="robotic"),
    "humanoid": dict(palette="humanoid", relief=50.0, land=0.5, mountains=0.5, rivers=1.0, forest=0.45,
                     desert=False, snow=None, marsh=0.2, ponds=0.35, season="summer", liquid="water", craters=0.0,
                     flora="humanoid"),
    "dust": dict(palette="dust", relief=45.0, land=1.5, mountains=0.5, rivers=0.5, forest=0.0,
                 desert=True, snow=None, marsh=0.0, ponds=0.0, season="summer", liquid=None, craters=0.3,
                 flora="dust"),
}
ALIEN = [k for k, v in STYLES.items() if v.get("flora")]
LIQUIDS = {"water": "water", "lava": "lava", "toxic": "toxic_sea"}  # wilds material of each liquid
GROUND = {  # wilds-atlas material of each ground type, per palette
    "temperate": dict(water="sand", river="gravel", shore="sand", grass="grass", forest="forest_floor",
                      scrub="dry_grass", sand="sand", marsh="mud", rock="rock", snow="snow", field="dirt",
                      track="trail", road="gravel", street="gravel", lot="grass", site="grass", park="grass"),
    "autumn": dict(forest="forest_floor", scrub="dry_grass", grass="grass"),
    "desert": dict(grass="dry_grass", forest="dry_grass", scrub="dry_grass", sand="sand", shore="sand",
                   rock="red_rock", river="red_sand", lot="cracked_earth", site="cracked_earth", park="dry_grass",
                   field="red_sand", track="red_sand", water="sand"),
    "arctic": dict(grass="lichen", forest="needles", scrub="gravel", rock="rock", lot="gravel", site="gravel",
                   park="snow", field="gravel", track="gravel", marsh="ice", shore="gravel"),
    "swamp": dict(grass="moss", forest="mud", scrub="grass", marsh="mud", lot="grass", site="grass",
                  shore="mud", river="mud", field="mud"),
}
GROUND.update({
    "barren": dict(grass="crater_dust", forest="crater_dust", scrub="gravel", sand="crater_dust", shore="gravel",
                   rock="rock", snow="ice", marsh="ash", river="gravel", water="gravel", field="crater_dust",
                   track="gravel", road="gravel", street="gravel", lot="gravel", site="gravel", park="crater_dust"),
    "rust": dict(grass="rust_dust", forest="rust_dust", scrub="red_sand", sand="rust_dust", shore="red_sand",
                 rock="red_rock", river="red_sand", water="red_sand", field="red_sand", track="red_sand",
                 lot="cracked_earth", site="cracked_earth", park="rust_dust", marsh="red_sand", snow="salt"),
    "volcanic": dict(grass="ash", forest="char", scrub="char", sand="ash", shore="basalt", rock="basalt",
                     snow="obsidian", river="basalt", water="basalt", marsh="char", field="ash", track="gravel",
                     lot="gravel", site="gravel", park="ash"),
    "toxic": dict(grass="toxic_land", forest="moss", scrub="mud", sand="toxic_land", shore="mud", rock="moss_stone",
                  marsh="mud", river="mud", water="mud", field="mud", track="mud", lot="gravel", site="gravel",
                  park="moss", snow="salt"),
    "crystal": dict(grass="gravel", forest="crater_dust", scrub="gravel", sand="salt", shore="salt", rock="rock",
                    snow="salt", marsh="salt", river="gravel", water="gravel", field="gravel", track="gravel",
                    lot="gravel", site="gravel", park="crater_dust"),
    "frozen": dict(grass="snow", forest="ice", scrub="gravel", sand="snow", shore="ice", rock="rock", snow="snow",
                   marsh="ice", river="ice", water="ice", field="snow", track="gravel", road="gravel", street="gravel",
                   lot="gravel", site="gravel", park="snow"),
    "prehistoric": dict(grass="moss", forest="forest_floor", scrub="grass", marsh="mud", shore="mud", sand="sand",
                        rock="rock", river="gravel", field="grass", track="trail", lot="grass", site="grass",
                        park="moss"),
    "horror": dict(grass="ash", forest="char", scrub="mud", marsh="mud", shore="basalt", sand="ash", rock="obsidian",
                   river="mud", field="ash", track="mud", lot="gravel", site="gravel", park="ash", snow="salt"),
    "cybernetic": dict(grass="rust_dust", forest="cracked_earth", scrub="gravel", marsh="mud", shore="basalt",
                       sand="crater_dust", rock="basalt", river="gravel", field="rust_dust", track="gravel",
                       lot="gravel", site="gravel", park="dirt", snow="salt"),
    "robotic": dict(grass="metal", forest="iron", scrub="gravel", marsh="salt", shore="metal", sand="salt",
                    rock="basalt", river="gravel", field="metal", track="gravel", lot="metal", site="metal",
                    park="gravel", snow="salt"),
    "humanoid": dict(grass="moss", forest="forest_floor", scrub="lichen", marsh="mud", shore="sand", sand="sand",
                     rock="moss_stone", river="gravel", field="bloom", track="trail", lot="grass", site="grass",
                     park="bloom"),
    "dust": dict(grass="sand", forest="dune", scrub="sand", sand="dune", shore="sand", rock="sandstone",
                 river="sand", water="sand", field="sand", track="gravel", lot="cracked_earth", site="cracked_earth",
                 park="sand", marsh="sand", snow="salt"),
})
GROUND.update({
    "jungle": dict(grass="grass", forest="moss", scrub="grass", marsh="mud", shore="mud", river="mud",
                   rock="moss_stone", field="dirt", track="trail", park="moss", lot="grass", site="grass"),
    "wasteland": dict(grass="cracked_earth", forest="dry_grass", scrub="cracked_earth", sand="sand", shore="mud",
                      rock="rock", river="mud", water="mud", field="cracked_earth", track="gravel",
                      lot="cracked_earth", site="cracked_earth", park="dry_grass", marsh="mud"),
})
ERA_GROUND = {"western": dict(lot="dry_grass", street="dirt", site="dry_grass"),
              "medieval": dict(lot="dirt", street="mud", site="grass"),
              "cyber": dict(lot="gravel", street="gravel", site="gravel", park="moss")}
ERA_GROUND.update({k: v["ground"] for k, v in NEW.items()})


def ground_material(palette, era, kind):
    if kind in ERA_GROUND.get(era, {}) and not (palette == "arctic" and kind == "park") \
            and not STYLES.get(palette, {}).get("flora"):
        mat = ERA_GROUND[era][kind]
        if era in NEW and mat in ("grass", "moss") and palette in ("arctic", "desert", "wasteland"):
            return "snow" if palette == "arctic" else GROUND[palette][kind]   # no lawns in the snow or the dust
        return mat
    return GROUND.get(palette, {}).get(kind) or GROUND["temperate"][kind]


# --------------------------------------------------------------------------- footprints
# (x0, z0, x1, z1) metres of each building as its kit builds it, front at +z:
# the most any seed takes (tests check new builds still fit)
FOOT = {
    ('suburbs/house', 'ranch'): (-7.5, -4.5, 7.5, 5.0), ('suburbs/house', 'two_storey'): (-5.5, -4.5, 5.5, 7.5),
    ('suburbs/house', 'cape'): (-5.5, -4.5, 5.5, 4.5), ('suburbs/house', 'split_level'): (-7.5, -5.0, 6.5, 4.5),
    ('suburbs/house', 'bungalow'): (-5.0, -6.0, 5.0, 8.0), ('suburbs/house', 'farmhouse'): (-5.5, -4.0, 5.5, 7.0),
    ('suburbs/house', 'townhouse'): (-3.5, -5.5, 3.5, 6.5), ('suburbs/house', 'modern'): (-6.5, -4.5, 6.5, 6.0),
    ('suburbs/garage', 'double'): (-3.5, -3.5, 3.5, 3.5), ('suburbs/garage', 'carport'): (-3.5, -3.5, 3.5, 3.5),
    ('suburbs/shed', 'garden'): (-1.5, -1.0, 1.5, 1.0), ('suburbs/shed', 'greenhouse'): (-2.0, -1.5, 2.0, 1.5),
    ('suburbs/shed', 'barn'): (-2.0, -1.5, 2.0, 1.5),
    ('town/building', 'diner'): (-9.5, -4.0, 9.5, 5.5), ('town/building', 'motel'): (-10.5, -4.0, 10.5, 8.0),
    ('town/building', 'grocery'): (-7.5, -6.5, 7.5, 7.5), ('town/building', 'hardware'): (-4.5, -6.5, 4.5, 7.5),
    ('town/building', 'feed_store'): (-6.5, -4.5, 6.5, 8.5), ('town/building', 'town_hall'): (-7.5, -5.5, 7.5, 9.5),
    ('town/building', 'fire_station'): (-6.5, -6.5, 6.5, 6.5),
    ('town/building', 'post_office'): (-5.5, -5.5, 8.5, 7.0), ('town/building', 'church'): (-4.5, -9.5, 4.5, 7.5),
    ('town/building', 'gas_station'): (-6.0, -7.0, 6.0, 9.0),
    ('town/farm', 'barn'): (-5.5, -8.5, 5.5, 8.5), ('town/farm', 'silo'): (-3.0, -3.0, 3.0, 3.0),
    ('town/farm', 'grain_bin'): (-4.5, -4.5, 5.0, 4.5), ('town/farm', 'water_tower'): (-4.5, -4.5, 4.5, 4.5),
    ('town/farm', 'windpump'): (-2.0, -3.5, 5.0, 3.0),
    ('western/building', 'saloon'): (-5.5, -7.0, 5.5, 9.5), ('western/building', 'hotel'): (-6.5, -7.0, 6.5, 9.5),
    ('western/building', 'bank'): (-5.5, -6.5, 5.5, 7.0), ('western/building', 'sheriff'): (-4.5, -5.5, 4.5, 7.5),
    ('western/building', 'general_store'): (-5.5, -5.0, 5.5, 8.0),
    ('western/building', 'livery'): (-6.5, -8.5, 11.5, 9.5), ('western/building', 'barber'): (-3.5, -5.0, 3.5, 8.0),
    ('western/building', 'assayer'): (-4.0, -5.0, 4.0, 8.0), ('western/building', 'church'): (-4.5, -6.5, 4.5, 7.0),
    ('western/building', 'cabin'): (-5.0, -3.0, 4.5, 5.0), ('western/building', 'adobe'): (-6.5, -3.0, 4.0, 3.5),
    ('medieval/building', 'cottage'): (-4.0, -3.0, 4.0, 3.0),
    ('medieval/building', 'longhouse'): (-8.0, -4.0, 8.0, 4.0),
    ('medieval/building', 'townhouse'): (-4.0, -4.5, 4.0, 5.5),
    ('medieval/building', 'tavern'): (-5.5, -4.5, 5.5, 5.5), ('medieval/building', 'smithy'): (-4.5, -4.0, 8.0, 4.5),
    ('medieval/building', 'chapel'): (-4.0, -6.5, 4.0, 6.0), ('medieval/building', 'barn'): (-6.5, -5.0, 10.0, 5.0),
    ('medieval/building', 'market_hall'): (-5.5, -3.5, 5.5, 3.5),
    ('medieval/building', 'watch_tower'): (-3.0, -3.0, 3.0, 3.0),
    ('medieval/building', 'windmill'): (-6.0, -3.0, 6.0, 3.5),
    ('medieval/building', 'watermill'): (-4.5, -4.0, 5.5, 4.0),
    ('city/building', 'shop'): (-4.5, -4.5, 4.5, 5.5), ('city/building', 'corner_shop'): (-6.5, -6.5, 7.5, 7.5),
    ('city/building', 'apartment'): (-6.5, -6.5, 6.5, 7.5), ('city/building', 'office'): (-8.5, -8.5, 8.5, 9.0),
    ('city/building', 'tower'): (-8.5, -8.5, 8.5, 9.0),
    ('walkable/modern', 'office_block'): (-15.0, -10.5, 15.0, 13.5),
    ('walkable/modern', 'office_tower'): (-15.0, -10.5, 15.0, 13.5),
    ('walkable/modern', 'apartment_block'): (-14.0, -12.0, 14.0, 13.5),
    ('walkable/modern', 'walkup'): (-10.0, -11.0, 10.0, 12.5),
    ('walkable/modern', 'mixed_use'): (-14.0, -11.0, 14.0, 12.5),
    # sites
    ('walkable/mall', 'strip'): (-57.0, -18.5, 57.0, 36.5), ('walkable/mall', 'indoor'): (-54.0, -25.5, 54.0, 43.5),
    ('walkable/mall', 'abandoned'): (-52.0, -25.5, 52.0, 43.5),
    ('walkable/mall', 'dead_strip'): (-57.0, -18.5, 57.0, 36.5),
    ('walkable/school', 'elementary'): (-57.0, -32.5, 57.0, 35.5),
    ('walkable/school', 'middle'): (-101.0, -160.5, 101.0, 35.5),
    ('walkable/school', 'high'): (-101.0, -160.5, 101.0, 35.5),
    ('walkable/school', 'college'): (-104.0, -182.5, 104.0, 35.5),
    ('walkable/school', 'abandoned'): (-101.0, -160.5, 101.0, 35.5),
    ('walkable/hospital', 'clinic'): (-28.5, -30.5, 28.0, 34.5),
    ('walkable/hospital', 'community'): (-53.5, -30.5, 45.0, 34.5),
    ('walkable/hospital', 'general'): (-62.5, -30.5, 54.0, 34.5),
    ('walkable/hospital', 'abandoned'): (-55.5, -30.5, 47.0, 34.5),
    ('walkable/station', 'fire_volunteer'): (-24.0, -10.5, 24.0, 26.5),
    ('walkable/station', 'fire_station'): (-29.0, -10.5, 29.0, 26.5),
    ('walkable/station', 'fire_hq'): (-33.0, -22.5, 33.0, 26.5),
    ('walkable/station', 'ambulance_station'): (-24.0, -10.5, 24.0, 26.5),
    ('walkable/station', 'police_post'): (-26.0, -10.5, 26.0, 26.5),
    ('walkable/station', 'police_station'): (-38.0, -10.5, 38.0, 26.5),
    ('sports/field', 'american_football'): (-74.0, -54.0, 78.0, 62.0),
    ('sports/field', 'soccer'): (-68.0, -62.0, 72.0, 68.0), ('sports/field', 'baseball'): (-90.0, -136.0, 90.0, 52.0),
    ('sports/field', 'major_american_football'): (-106.0, -74.0, 106.0, 78.0),
    ('sports/field', 'major_soccer'): (-102.0, -84.0, 102.0, 86.0),
    ('sports/field', 'major_baseball'): (-104.0, -160.0, 104.0, 56.0),
    ('sports/pool', 'public_outdoor'): (-40.0, -24.0, 28.0, 28.0),
    ('sports/pool', 'public_indoor'): (-45.0, -18.0, 24.0, 22.0),
    ('castle/castle', 'fort'): (-30.0, -29.0, 30.0, 29.0), ('castle/castle', 'castle'): (-34.0, -31.0, 34.0, 31.0),
    ('castle/castle', 'fortress'): (-40.0, -36.0, 40.0, 36.0),
    ('megablock/shell', 'arcology'): (-28.5, -25.5, 28.5, 26.0),
    ('megablock/shell', 'hab_stack'): (-28.5, -25.5, 28.5, 26.0),
    ('megablock/shell', 'corp_spire'): (-28.5, -25.5, 28.5, 26.0),
    ('megablock/shell', 'vertical_slum'): (-28.5, -25.5, 28.5, 26.0),
}


def footprint(asset, variant, params=None):
    """(x0, z0, x1, z1) of a building as built, front at +z (None if unknown)."""
    params = params or {}
    if asset == "cyber/tower":
        w, d = params.get("width", 6), params.get("depth", 5)
        return (-w - 0.5, -d - 0.5, w + 0.5, d + 1.5)
    if asset == "cyber/building":
        w = params.get("width", 5)
        return (-w, -3.0, w, 4.5)
    if asset == "sports/field" and params.get("size") == "major_league":
        return FOOT.get((asset, "major_" + variant))
    if asset == "settlement/building":
        from . import settlement as ST
        return ST.footprint(variant, params)
    if asset == "settlement/prop":
        return (-2.0, -2.0, 2.0, 2.0)
    return FOOT.get((asset, variant)) or regioneras.footprint(asset, variant)


def _turned(box, turn):
    """The axis-aligned box round `box` (x0, z0, x1, z1) turned `turn` radians about y."""
    c, s = round(math.cos(turn), 6), round(math.sin(turn), 6)
    pts = [(x * c + z * s, -x * s + z * c) for x in (box[0], box[2]) for z in (box[1], box[3])]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


# --------------------------------------------------------------------------- world noise

def _hash(ix, iz, seed):
    h = (ix * 374761393 + iz * 668265263 + ((int(seed) * 2246822519) & 0xFFFFFFFF)) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return (h ^ (h >> 16)).astype(np.float64) / 4294967296.0


def _vnoise(x, z, seed):
    fx0, fz0 = np.floor(x), np.floor(z)
    ix, iz = fx0.astype(np.int64), fz0.astype(np.int64)
    fx, fz = x - fx0, z - fz0
    ux = fx * fx * fx * (fx * (fx * 6 - 15) + 10)
    uz = fz * fz * fz * (fz * (fz * 6 - 15) + 10)
    a, b = _hash(ix, iz, seed), _hash(ix + 1, iz, seed)
    c, d = _hash(ix, iz + 1, seed), _hash(ix + 1, iz + 1, seed)
    return (a * (1 - ux) + b * ux) * (1 - uz) + (c * (1 - ux) + d * ux) * uz


def fbm(x, z, scale, seed, octaves=5, gain=0.5):
    """Fractal value noise of world position (metres), about 0..1, mean 0.5."""
    x, z = np.asarray(x, float), np.asarray(z, float)
    total, amp, norm, f = 0.0, 1.0, 0.0, 1.0 / scale
    for o in range(octaves):
        total = total + amp * _vnoise(x * f + o * 17.31, z * f - o * 31.77, seed * 7919 + o * 101)
        norm += amp
        amp *= gain
        f *= 2.03
    return total / norm


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _spread(n, k=2.6):
    """Stretch fbm (bunched round 0.5) towards 0..1."""
    return np.clip((n - 0.5) * k + 0.5, 0.0, 1.0)


def _craters(x, z, seed, amount, relief, cell=420.0):
    """Impact bowls with raised rims: one chance per cell of a cell-sized grid."""
    out = np.zeros(np.shape(x))
    gx, gz = np.floor(x / cell).astype(np.int64), np.floor(z / cell).astype(np.int64)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            ix, iz = gx + di, gz + dj
            here = _hash(ix, iz, seed) < 0.35 * amount
            cx = (ix + 0.2 + 0.6 * _hash(ix, iz, seed + 1)) * cell
            cz = (iz + 0.2 + 0.6 * _hash(ix, iz, seed + 2)) * cell
            rad = cell * (0.12 + 0.3 * _hash(ix, iz, seed + 3) ** 2)
            a = np.hypot(x - cx, z - cz) / rad
            bowl = np.where(a < 1.0, (a * a - 1.0) * 0.32, 0.0) + 0.1 * np.exp(-((a - 1.0) / 0.22) ** 2)
            out = out + np.where(here & (a < 1.8), bowl * np.minimum(rad * 0.5, relief * 0.6), 0.0)
    return out


def terrain(x, z, seed, style="temperate"):
    """Ground height (metres, sea at 0), river channel (0..1), river surface
    (metres) and moisture (0..1) at world points: the same anywhere for a seed."""
    sp = STYLES[style]
    s = seed * 13 + 7
    relief = sp["relief"]
    cont = _spread(fbm(x, z, 5200.0, s + 1, 4), 2.4) * 2 - 1 + sp["land"]           # -2..2: sea below 0
    land = np.clip(cont * 2.0, 0.0, 1.0)
    base = cont * relief * 0.5
    hills = (_spread(fbm(x, z, 800.0, s + 2, 5)) - 0.5) * relief * 0.55 * (0.3 + 0.7 * land)
    mask = _smooth(0.45, 0.72, fbm(x, z, 4200.0, s + 3, 3)) * sp["mountains"]
    ridge = 1.0 - np.abs(2 * _spread(fbm(x, z, 1300.0, s + 4, 5), 1.6) - 1)
    mount = ridge ** 2.2 * mask * relief * 2.0 * land
    h = base + hills + mount
    if sp.get("craters"):
        h = h + _craters(x, z, s + 11, sp["craters"], relief)
    if sp["ponds"]:
        pond = _smooth(0.66, 0.74, fbm(x, z, 300.0, s + 8, 3)) * sp["ponds"]
        h = h * (1 - pond) + (-1.5) * pond
    moist = fbm(x, z, 1500.0, s + 7, 4)
    # rivers: lines where warped noise crosses its middle, carving a valley down
    # to a slowly varying level
    rch = np.zeros_like(h)
    surface = np.full_like(h, np.nan)
    if sp["rivers"] > 0:
        wx = x + 420.0 * (fbm(x, z, 1100.0, s + 5, 3) - 0.5)
        wz = z + 420.0 * (fbm(x + 913.0, z - 377.0, 1100.0, s + 5, 3) - 0.5)
        width = 0.0036 * sp["rivers"]
        rr = np.abs(fbm(wx, wz, 2600.0, s + 6, 3) - 0.5) / width               # main rivers
        rt = np.abs(fbm(wx - 4111.0, wz + 2777.0, 1200.0, s + 9, 3) - 0.5) / (width * 0.55)  # tributaries
        rt = np.where(fbm(x, z, 1700.0, s + 10, 2) > 0.5, rt, 99.0)              # only some of them
        rr = np.minimum(rr, rt)
        strength = (1.0 - _smooth(1.0, 14.0, rr)) * np.clip(cont * 4.0, 0.0, 1.0) * (1.0 - mask * 0.3)
        level = np.maximum(base * 0.45 + hills * 0.15 + 1.2, 0.6)
        floor = h * (1 - strength) + (level + 1.2) * strength
        h = floor - 3.2 * (1.0 - _smooth(0.15, 1.5, rr)) * np.clip(strength * 1.6, 0.0, 1.0)  # banks sloping
        rch = ((rr < 0.8) & (strength > 0.45)).astype(float)
        surface = np.where(rch > 0.5, floor - 1.3, np.nan)
    return h, rch, surface, moist


# --------------------------------------------------------------------------- the region

class Settlement:
    """A farm, village, town or city: its cell rect, ground level, streets, blocks and what stands there."""

    def __init__(self, name, kind, era, rect, level):
        self.name, self.kind, self.era = name, kind, era
        self.race = None          # (race, its era) for a race's town (procibattle.settlement)
        self.rect = rect          # (i0, j0, i1, j1) cells, end exclusive
        self.level = level        # metres: the flattened ground
        self.streets = set()      # cells
        self.links = set()        # pairs of street cells joined
        self.blocks = []          # dicts: rect (metres), fronts, role
        self.lots = []            # placements
        self.landmarks = []       # placements of the big sites
        self.gates = []           # street cells on the edge, where roads come in
        self.centre = ((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2)

    def data(self, region):
        x0, z0 = region.cell_xz(self.rect[0], self.rect[1], centre=False)
        x1, z1 = region.cell_xz(self.rect[2], self.rect[3], centre=False)
        cx, cz = region.cell_xz(*self.centre)
        return {"name": self.name, "kind": self.kind, "era": self.era, "rect": list(self.rect),
                "race": list(self.race) if self.race else None,
                "extent": [x0, z0, x1, z1], "centre": [cx, self.level, cz], "level": round(self.level, 2),
                "landmarks": [dict(p) for p in self.landmarks], "buildings": len(self.lots)}


class Region:
    """A generated region (see the module doc). Grids are numpy arrays indexed [j, i]."""

    def __init__(self, style, era, seed, size, at):
        self.style, self.era, self.seed, self.size, self.at = style, era, seed, size, tuple(at)
        self.race = None          # (race, its era): whose settlements these are (procibattle.settlement)
        self.spec = STYLES[style]
        self.span = size * CELL
        self.half = self.span / 2
        self.origin = ((at[0] + 0.5) * self.span, (at[1] + 0.5) * self.span)  # world x, z of the centre
        self.name = ""
        self.settlements = []
        self.roads = {}           # cell -> {"kind": road|track|street, "h": metres, "links": set of dirs}
        self.paths = []           # [{"kind", "cells": [...], "from", "to"}]
        self.exits = {}           # side -> cell
        self.fields = {}          # cell -> field variant
        self.placed = []          # settlement and road-side placements
        self.bridges = []         # cells
        self._scatter_cache = {}

    # ---- coordinates

    def cell_xz(self, i, j, centre=True):
        o = 0.5 if centre else 0.0
        return ((i + o) * CELL - self.half, (j + o) * CELL - self.half)

    def cell_of(self, x, z):
        return (int(math.floor((x + self.half) / CELL)), int(math.floor((z + self.half) / CELL)))

    def inside(self, i, j):
        return 0 <= i < self.size and 0 <= j < self.size

    def world(self, x, z):
        return x + self.origin[0], z + self.origin[1]

    # ---- queries

    def type_at(self, x, z):
        i, j = self.cell_of(x, z)
        i, j = min(max(i, 0), self.size - 1), min(max(j, 0), self.size - 1)
        return TYPES[self.types[j, i]]

    def height_at(self, x, z):
        """Ground height (metres) under local (x, z); arrays work too."""
        out = self._ground(np.asarray(x, float), np.asarray(z, float))
        return float(out) if np.ndim(out) == 0 else out

    def water_at(self, x, z):
        """The water surface over (x, z), or None on dry land."""
        i, j = self.cell_of(x, z)
        if not self.inside(i, j):
            return None
        w = self.water[j, i]
        return None if np.isnan(w) else float(w)

    def settlement_at(self, x, z):
        i, j = self.cell_of(x, z)
        for s in self.settlements:
            if s.rect[0] <= i < s.rect[2] and s.rect[1] <= j < s.rect[3]:
                return s
        return None

    # ---- the ground surface (shared by height_at and the chunk meshes)

    def _bilinear(self, grid, x, z):
        gx = np.clip((x + self.half) / CELL, 0.0, self.size - 1e-9)
        gz = np.clip((z + self.half) / CELL, 0.0, self.size - 1e-9)
        i, j = gx.astype(int), gz.astype(int)
        fx, fz = gx - i, gz - j
        return ((grid[j, i] * (1 - fx) + grid[j, i + 1] * fx) * (1 - fz)
                + (grid[j + 1, i] * (1 - fx) + grid[j + 1, i + 1] * fx) * fz)

    def _ground(self, x, z):
        h = self._bilinear(self.heights, x, z)
        wx, wz = self.world(x, z)
        detail = (fbm(wx, wz, 23.0, self.seed + 91, 3) - 0.5) * 1.6
        h = h + detail * self._bilinear(self.rough, x, z)
        # road tiles: the ground just under the tile's surface
        i = np.clip(np.floor((x + self.half) / CELL).astype(int), 0, self.size - 1)
        j = np.clip(np.floor((z + self.half) / CELL).astype(int), 0, self.size - 1)
        on = self.tiled[j, i]
        if np.any(on):
            surf = self._tile_surface(i, j, x, z)
            h = np.where(on, surf - 0.06, h)
        return h

    def _tile_surface(self, i, j, x, z):
        """Height of the tile surface in cells (i, j) at (x, z): flat at the cell's
        height, or sloping along a straight road between its two ends."""
        ci, cj = np.atleast_1d(i), np.atleast_1d(j)
        cx = (ci + 0.5) * CELL - self.half
        cz = (cj + 0.5) * CELL - self.half
        base = self.tile_h[cj, ci]
        sx, sz = self.tile_sx[cj, ci], self.tile_sz[cj, ci]
        out = base + sx * (np.atleast_1d(x) - cx) + sz * (np.atleast_1d(z) - cz)
        return out.reshape(np.shape(x)) if np.ndim(x) else out[0]

    # ---- outputs

    def data(self):
        """Everything but the instances, as plain data (region.json)."""
        return {
            "format": "procibattle.region/1", "name": self.name, "style": self.style, "era": self.era,
            "race": list(self.race) if self.race else None,
            "seed": self.seed, "size": self.size, "at": list(self.at), "cell_m": CELL,
            "liquid": self.spec.get("liquid", "water"), "chunk_cells": CHUNK,
            "chunks": self.size // CHUNK, "extent": [-self.half, -self.half, self.half, self.half],
            "origin_world": [round(self.origin[0], 3), round(self.origin[1], 3)],
            "coordinates": "metres, +y up, +x east, +z south, centred on the region; cells (i, j) = (east, south)",
            "height_range": [round(float(self.heights.min()), 2), round(float(self.heights.max()), 2)],
            "settlements": [s.data(self) for s in self.settlements],
            "roads": [{"kind": p["kind"], "from": p["from"], "to": p["to"],
                       "points": [[*map(lambda v: round(v, 2), self.cell_xz(*c))] for c in p["cells"]]}
                      for p in self.paths],
            "exits": {k: list(self.cell_xz(*c)) for k, c in self.exits.items()},
            "types": TYPES, "grid": ["".join("~=-.TsSmR*fkrelxp"[t] for t in row) for row in self.types],
        }

    def landmarks(self):
        return [p for s in self.settlements for p in s.landmarks]

    def instances(self, chunk=None, nature=True):
        """Every placed asset (or one chunk's: (ci, cj)): settlements, road tiles,
        field tiles and, with nature, the trees, bushes and rocks."""
        if chunk is not None:
            return self.chunk(*chunk, ground=False)["instances"] if nature else \
                [p for p in self.placed if tuple(p["chunk"]) == tuple(chunk)]
        out = list(self.placed)
        if nature:
            n = self.size // CHUNK
            for cj in range(n):
                for ci in range(n):
                    out += self._nature(ci, cj)
        return out

    def chunk(self, ci, cj, ground=True, sub=SUB):
        """One chunk: {"rect": metres, "ground": Model (wilds atlas) or None, "instances": [...]}."""
        x0, z0 = self.cell_xz(ci * CHUNK, cj * CHUNK, centre=False)
        out = {"chunk": [ci, cj], "rect": [x0, z0, x0 + CHUNK * CELL, z0 + CHUNK * CELL],
               "instances": [p for p in self.placed if tuple(p["chunk"]) == (ci, cj)] + self._nature(ci, cj)}
        out["ground"] = chunk_ground(self, ci, cj, sub) if ground else None
        return out

    def chunk_model(self, ci, cj, layout=None, nature=True, sub=SUB):
        """The chunk built into one prefab (the era's atlas; other atlases
        retargeted): for previews and simple use. Engines that care about every
        texture place the instances themselves."""
        from . import assembly as asm
        from . import registry
        layout = layout or LAYOUTS[self.era]
        c = self.chunk(ci, cj, sub=sub)
        scene = asm.scene(f"{self.name or 'region'}_{ci}_{cj}", layout, kind="region_chunk", chunk=[ci, cj],
                          rect=c["rect"])
        asm.place(scene, c["ground"], (0.0, 0.0, 0.0), name="ground")
        cache = {}
        for p in c["instances"]:
            if not nature and p.get("nature"):
                continue
            key = (p["asset"], p["variant"], p["seed"], json.dumps(p.get("params", {}), sort_keys=True))
            if key not in cache:
                cache[key] = registry.build(p["asset"], p["variant"], p["seed"], **p.get("params", {}))
            asm.place(scene, cache[key], tuple(p["pos"]), rot=tuple(p["rot"]))
        return scene

    def map_image(self, px=4, labels=True, buildings=True):
        return map_image(self, px, labels, buildings)

    def _nature(self, ci, cj):
        key = (ci, cj)
        if key not in self._scatter_cache:
            self._scatter_cache[key] = _nature(self, ci, cj)
        return self._scatter_cache[key]


# --------------------------------------------------------------------------- generation

def generate(style="temperate", era="modern", seed=0, size=256, at=None, density=1.0, settlements=None,
             decay=0.0, name=None, race=None):
    """A Region of size x size cells (8 m each; a multiple of CHUNK) in a STYLES
    style, settled in an era (ERAS). at: the region's place on the world grid
    ((0, 0), (1, 0)... meet seamlessly); None picks a place that suits the
    style (mostly land; a coastline for "coast"). density scales how many settlements;
    settlements={"city": 1, "town": 2, "village": 3, "farm": 6} sets the counts;
    decay (0..1) runs the landmarks down (abandoned malls, schools, hospitals).
    race: an intelligent race (procibattle.settlement.RACES) whose towns these
    are, built their way; era may then be theirs (tribal, modern, scifi, space;
    the roads and fields follow settlement.REGION_ERA). Races settle alien
    styles too."""
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}: use one of {sorted(STYLES)}")
    folk = None
    if race is not None:
        from . import settlement as ST
        civ_era = era if era in ST.ERAS else {"medieval": "tribal", "western": "tribal", "cyber": "scifi"}.get(era, era)
        ST.check(race, civ_era)
        folk, era = (race, civ_era), ST.REGION_ERA[civ_era]
    if era not in ERAS:
        raise ValueError(f"unknown era {era!r}: use one of {ERAS}")
    size = max(CHUNK * 4, int(size) // CHUNK * CHUNK)
    if at is None:
        at = find_place(style, seed, size)
    r = Region(style, era, seed, size, at)
    r.race = folk
    rng = random.Random(f"region-{style}-{era}-{seed}-{at[0]}-{at[1]}" + (f"-{folk[0]}-{folk[1]}" if folk else ""))
    from . import rpg
    r.name = name or rpg.region(rng.randrange(10 ** 6)).title()
    _shape_land(r)
    _place_settlements(r, rng, density, settlements)
    for s in r.settlements:
        _lay_out(r, s, rng, decay)
    _flatten(r)
    _connect(r, rng)
    for s in r.settlements:
        if s.era == "medieval" and s.kind in ("town", "city") and not s.race:
            _walls(r, s, rng)
        elif s.era in NEW and not s.race and s.kind in NEW[s.era].get("wall", {}).get("of", ()):
            _setting_walls(r, s, rng)
    _fields(r, rng)
    _grade_roads(r)
    _edges(r)
    _road_tiles(r, rng)
    for s in r.settlements:
        if s.era in NEW and not s.race:
            regioneras.dress(s.era, s.lots + s.landmarks, r.spec["season"] == "winter")
        for p in s.lots + s.landmarks:
            _put(r, p)
    r.placed.sort(key=lambda p: (p["chunk"][1], p["chunk"][0]))
    return r


def find_place(style, seed, size=256, tries=48):
    """A place on the world grid (ax, az) whose land suits the style: a
    coastline for "coast", otherwise mostly dry land."""
    rng = random.Random(f"region-place-{style}-{seed}")
    span = size * CELL
    g = (np.arange(17) / 16.0 - 0.5) * span
    best = None
    for k in range(tries):
        at = (0, 0) if k == 0 else (rng.randrange(-500, 500), rng.randrange(-500, 500))
        X, Z = np.meshgrid(g + (at[0] + 0.5) * span, g + (at[1] + 0.5) * span)
        h, _, _, _ = terrain(X, Z, seed, style)
        land = float((h > 0).mean())
        score = abs(land - 0.55) if style == "coast" else max(0.0, 0.9 - land)
        if best is None or score < best[0]:
            best = (score, at)
        if score < 0.05:
            break
    return best[1]


def _shape_land(r):
    n = r.size
    vi = np.arange(n + 1) * CELL - r.half
    X, Z = np.meshgrid(vi + r.origin[0], vi + r.origin[1])
    h, _, _, _ = terrain(X, Z, r.seed, r.style)
    r.raw = h.copy()
    ci = (np.arange(n) + 0.5) * CELL - r.half
    CX, CZ = np.meshgrid(ci + r.origin[0], ci + r.origin[1])
    hc, rch, surf, moist = terrain(CX, CZ, r.seed, r.style)
    r.heights = h
    r.cell_h = hc
    sp = r.spec
    gz, gx = np.gradient(hc, CELL)
    slope = np.hypot(gx, gz)
    t = np.full((n, n), T["grass"], dtype=np.int16)
    forest = moist > 1.0 - sp["forest"] * 0.95 - 0.08 if sp["forest"] else np.zeros_like(moist, bool)
    if sp["forest"]:
        forest &= _spread(fbm(CX, CZ, 260.0, r.seed + 12, 3)) > 0.28
    t[forest] = T["forest"]
    if sp["desert"]:
        t[:] = T["scrub"]
        t[moist < 0.5] = T["sand"]
    if sp["marsh"]:
        t[(hc < 2.2) & (moist > 0.45)] = T["marsh"]
    t[slope > 0.6] = T["rock"]
    if sp["snow"] is not None:
        snowline = sp["snow"] + (fbm(CX, CZ, 200.0, r.seed + 13, 3) - 0.5) * 20
        t[hc > snowline] = T["snow"]
    water = np.full((n, n), np.nan)
    liquid = sp.get("liquid", "water")
    sea = (hc < 0.0) if liquid else np.zeros((n, n), bool)
    near = sea.copy()
    for _ in range(2):
        p = np.pad(near, 1, mode="edge")
        near = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    t[near & (hc < 2.5) & ~sea] = T["shore"]
    water[sea] = 0.0
    river = (rch > 0.5) & ~sea
    if sp["desert"] or not liquid:        # dry riverbeds
        t[river] = T["sand"]
    else:
        water[river] = surf[river]
        t[river] = T["river"]
    t[sea] = T["water"]
    # river surfaces even out along the river (each cell towards its wet neighbours)
    inner = np.zeros((n, n), bool)
    inner[3:-3, 3:-3] = True                 # the edges keep the world's own level (neighbours match)
    for _ in range(10):
        p = np.pad(water, 1, constant_values=np.nan)
        stack = np.stack([p[1:-1, 1:-1], p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            mean = np.nanmean(stack, axis=0)
        water = np.where(river & inner, mean, water)
    r.types = t
    r.water = water
    r.moist = moist
    r.slope = slope
    r.rough = np.ones((n + 1, n + 1))     # how much fine detail the ground gets (vertices)
    r.tiled = np.zeros((n, n), bool)
    r.tile_h = np.zeros((n, n))
    r.tile_sx = np.zeros((n, n))
    r.tile_sz = np.zeros((n, n))


# ---- settlements

SIZES = {  # blocks (or cells for farms): across, deep
    "farm": ((4, 6), (4, 6)),
    "village": ((3, 5), (1, 1)),
    "town": ((4, 6), (4, 6)),
    "city": ((10, 13), (10, 13)),
}


def _rect_size(kind, rng):
    a, b = SIZES[kind]
    nx, nz = rng.randint(*a), rng.randint(*b)
    if kind == "farm":
        return nx, nz, (nx, nz)
    if kind == "village":
        return nx * PITCH + 1, 7, (nx, 1)
    return nx * PITCH + 1, nz * PITCH + 1, (nx, nz)


def _place_settlements(r, rng, density, counts):
    km2 = (r.span / 1000.0) ** 2
    if counts is None and r.race:
        from . import settlement as ST
        counts = ST.counts(r.race[1], km2, density, rng)
    if counts is None and r.spec.get("flora"):
        counts = {}  # other worlds stay wild unless asked (procibattle.landing lays out colonies)
    if counts is None:
        f = density * km2
        counts = {"city": int(rng.random() < f / 5.0) + int(f / 9.0), "town": int(f / 2.2 + rng.random()),
                  "village": int(f / 1.1 + rng.random()), "farm": int(f / 0.45 + rng.random())}
        if r.spec["desert"] or r.style == "arctic":
            counts = {k: max(0, int(v * 0.6)) for k, v in counts.items()}
    n = r.size
    occupied = np.zeros((n, n), bool)
    wet = ~np.isnan(r.water)
    # integral images for fast rect tests
    bad = (wet | (r.types == T["rock"]) | (r.types == T["snow"])).astype(np.int32)
    ii = np.pad(bad.cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    def count(a, i0, j0, i1, j1):
        return a[j1, i1] - a[j0, i1] - a[j1, i0] + a[j0, i0]

    used = 0
    for kind in ("city", "town", "village", "farm"):
        for k in range(counts.get(kind, 0)):
            best = None
            w, d, blocks = _rect_size(kind, rng)
            if kind == "village" and rng.random() < 0.5:
                w, d = d, w
                blocks = ("z", blocks[0])
            margin = 7 if kind == "farm" else 9
            tries = 140 if kind != "farm" else 60
            for _ in range(tries):
                i0 = rng.randrange(margin + 2, max(margin + 3, n - w - margin - 2))
                j0 = rng.randrange(margin + 2, max(margin + 3, n - d - margin - 2))
                i1, j1 = i0 + w, j0 + d
                if i1 + margin >= n - 1 or j1 + margin >= n - 1:
                    continue
                if count(ii, max(0, i0 - 2), max(0, j0 - 2), min(n, i1 + 2), min(n, j1 + 2)) > 0:
                    continue
                gap = {"city": 10, "town": 8, "village": 6, "farm": 4}[kind]
                if occupied[max(0, j0 - gap):j1 + gap, max(0, i0 - gap):i1 + gap].any():
                    continue
                hs = r.cell_h[j0:j1, i0:i1]
                spread = float(hs.max() - hs.min())
                level = float(np.median(hs))
                score = spread + abs(level - 8.0) * 0.05
                # near water is good (towns grow by rivers and coasts)
                near = wet[max(0, j0 - 12):j1 + 12, max(0, i0 - 12):i1 + 12].any()
                score -= 3.0 if near else 0.0
                score += rng.random() * 2.0
                if best is None or score < best[0]:
                    best = (score, (i0, j0, i1, j1), level, blocks)
            if best is None or best[0] > {"city": 30, "town": 26, "village": 22, "farm": 16}[kind]:
                continue
            _, rect, level, blocks = best
            i0, j0, i1, j1 = rect
            occupied[j0:j1, i0:i1] = True
            level = max(level, 1.8)
            s = Settlement(_settlement_name(r, rng, used), kind, r.era, rect, level)
            s.race = r.race
            s.blocks_across = blocks
            used += 1
            r.settlements.append(s)


def _settlement_name(r, rng, k):
    from . import rpg
    seen = {s.name for s in r.settlements}
    for t in range(20):
        if r.race:
            from . import settlement as ST
            nm = ST.place_name(r.race[0], rng)
        else:
            nm = rpg.town(rng.randrange(10 ** 6))
        if nm not in seen:
            return nm
    return f"{nm} {k}"


def _flatten(r):
    """Level every settlement's ground (with a slope down to the land round it)."""
    n = r.size
    j, i = np.mgrid[0:n + 1, 0:n + 1]
    for s in r.settlements:
        i0, j0, i1, j1 = s.rect
        m = 1
        dx = np.maximum(np.maximum(i0 - m - i, i - (i1 + m)), 0)
        dz = np.maximum(np.maximum(j0 - m - j, j - (j1 + m)), 0)
        d = np.hypot(dx, dz)
        w = 1.0 - _smooth(0.0, 7.0, d)
        r.heights = r.heights * (1 - w) + s.level * w
        r.rough = np.minimum(r.rough, _smooth(0.5, 5.0, d))
        cells = (slice(max(0, j0 - m), min(n, j1 + m)), slice(max(0, i0 - m), min(n, i1 + m)))
        r.cell_h[cells] = s.level
        r.water[cells] = np.nan
        sub = r.types[cells]
        sub[np.isin(sub, [T["water"], T["river"], T["rock"], T["snow"], T["marsh"]])] = T["grass"]
        inner = r.types[j0:j1, i0:i1]
        inner[~np.isin(inner, [T["street"], T["site"], T["park"]])] = T["lot"]
        for a0, b0, a1, b1 in getattr(s, "wild", ()):   # a city's dropped corners stay open ground
            cells = r.types[b0:b1, a0:a1]
            cells[cells == T["lot"]] = T["grass"]


# ---- what stands in a settlement

def _entry(asset, variant, weight=1.0, params=None, once=False):
    return {"asset": asset, "variant": variant, "weight": weight, "params": params, "once": once}


def _cyber_tower(variants, lo, hi):
    def f(rng, room_w, room_d):
        w = max(3, min(int(room_w // 2), rng.randint(4, 7)))
        d = max(3, min(int(room_d // 2) - 1, rng.randint(4, 6)))
        return {"floors": rng.randint(lo, hi), "width": w, "depth": d}
    return [_entry("cyber/tower", v, 1.0, f) for v in variants]


def _cyber_low(variants):
    def f(rng, room_w, room_d):
        return {"floors": rng.randint(1, 3), "width": max(2, min(int(room_w // 2), rng.randint(3, 6)))}
    return [_entry("cyber/building", v, 1.0, f) for v in variants]


CATALOGUE = {
    "modern": {
        "house": [_entry("suburbs/house", v, w) for v, w in
                  (("ranch", 3), ("two_storey", 3), ("cape", 2), ("split_level", 2), ("bungalow", 2),
                   ("modern", 1), ("farmhouse", 0.5))],
        "terrace": [_entry("suburbs/house", "townhouse", 3), _entry("suburbs/house", "two_storey", 1)],
        "main": [_entry("town/building", "diner", 2), _entry("town/building", "grocery", 2),
                 _entry("town/building", "hardware", 2), _entry("town/building", "feed_store", 1),
                 _entry("town/building", "post_office", 1, once=True), _entry("town/building", "gas_station", 1),
                 _entry("town/building", "motel", 1), _entry("town/building", "church", 1, once=True),
                 _entry("town/building", "town_hall", 1, once=True), _entry("city/building", "shop", 2)],
        "downtown": [_entry("city/building", "office", 3), _entry("city/building", "tower", 3),
                     _entry("city/building", "apartment", 1), _entry("city/building", "corner_shop", 1),
                     _entry("walkable/modern", "office_block", 1), _entry("walkable/modern", "office_tower", 1),
                     _entry("walkable/modern", "mixed_use", 1)],
        "midtown": [_entry("city/building", "apartment", 3), _entry("city/building", "shop", 2),
                    _entry("city/building", "corner_shop", 1), _entry("walkable/modern", "walkup", 1),
                    _entry("walkable/modern", "apartment_block", 1), _entry("suburbs/house", "townhouse", 1)],
    },
    "western": {
        "house": [_entry("western/building", "cabin", 3), _entry("western/building", "adobe", 2)],
        "main": [_entry("western/building", v, w, once=o) for v, w, o in
                 (("saloon", 2, False), ("hotel", 1, False), ("bank", 1, True), ("sheriff", 1, True),
                  ("general_store", 2, False), ("livery", 1, False), ("barber", 1, False),
                  ("assayer", 1, False), ("church", 1, True))],
    },
    "medieval": {
        "house": [_entry("medieval/building", "cottage", 3), _entry("medieval/building", "longhouse", 1),
                  _entry("medieval/building", "townhouse", 1)],
        "main": [_entry("medieval/building", "townhouse", 4), _entry("medieval/building", "tavern", 2),
                 _entry("medieval/building", "smithy", 1), _entry("medieval/building", "chapel", 1, once=True),
                 _entry("medieval/building", "market_hall", 1, once=True),
                 _entry("walkable/medieval", "tavern", 0.6), _entry("walkable/medieval", "townhouse", 0.6)],
    },
    "cyber": {
        "house": _cyber_tower(["residential", "stacked"], 5, 12) + _cyber_low(["capsule_hotel", "shop_row"]),
        "main": _cyber_low(["shop_row", "noodle_bar", "arcade", "clinic", "capsule_hotel", "garage"]),
        "downtown": _cyber_tower(["corp_spire", "arcology", "megablock"], 14, 40),
        "midtown": _cyber_tower(["residential", "stacked", "pagoda"], 8, 20) + _cyber_low(["noodle_bar", "arcade"]),
    },
}
for _name, _spec in NEW.items():
    CATALOGUE[_name] = {role: [_entry(*e[:3], once=len(e) > 3) for e in entries]
                        for role, entries in _spec["catalogue"].items()}
for _era in CATALOGUE.values():
    _era.setdefault("downtown", _era["main"])
    _era.setdefault("midtown", _era["main"])
    _era.setdefault("terrace", _era["house"])

#  how each role sits on its lots: setback from the street, gap between
#  buildings, deepest strip used (metres)
ROLE_SPACING = {"house": (5.0, (3.0, 6.0), 18.0), "terrace": (3.0, (0.5, 1.5), 16.0),
                "main": (1.0, (1.0, 3.0), 20.0), "downtown": (0.5, (0.5, 1.5), 20.0),
                "midtown": (1.0, (0.5, 2.0), 20.0)}


def _landmarks(era, kind, rng, decay, winter=False):
    """The sites a town or city of an era gets, most wanted first: (asset, variant, params)."""
    if era in NEW:
        return regioneras.landmarks(era, kind, rng, winter)
    dead = rng.random() < decay

    def pick(*v):
        return rng.choice(v)

    if era == "modern":
        if kind == "city":
            out = [("walkable/hospital", "abandoned" if dead else "general", {}),
                   ("walkable/station", "fire_station", {}), ("walkable/station", "police_station", {}),
                   ("walkable/mall", "abandoned" if rng.random() < decay else "indoor", {}),
                   ("walkable/school", "abandoned" if rng.random() < decay else "high", {}),
                   ("sports/field", pick("american_football", "soccer", "baseball"), {"size": "major_league"}),
                   ("walkable/school", "elementary", {}), ("walkable/station", "ambulance_station", {}),
                   ("sports/pool", "public_indoor", {}), ("walkable/station", "fire_hq", {}),
                   ("walkable/school", "college", {}), ("walkable/mall", "strip", {})]
        else:
            out = [("walkable/school", "elementary", {}),
                   ("walkable/hospital", "abandoned" if dead else pick("clinic", "community"), {}),
                   ("walkable/station", "fire_volunteer", {}), ("walkable/station", "police_post", {}),
                   ("walkable/mall", "dead_strip" if rng.random() < decay else "strip", {}),
                   ("sports/field", pick("soccer", "baseball", "american_football"), {"size": "small_league"}),
                   ("sports/pool", "public_outdoor", {}), ("walkable/school", "middle", {})]
        for p in out:
            if p[0] in ("walkable/hospital", "walkable/school", "walkable/mall", "walkable/station") and decay:
                p[2]["decay"] = round(decay * 0.5, 2) if "abandon" not in p[1] and "dead" not in p[1] else decay
        return out
    if era == "medieval":
        return [("castle/castle", "castle" if kind == "city" else pick("fort", "castle"), {})] + \
            ([("castle/castle", "fortress", {})] if kind == "city" and rng.random() < 0.4 else [])
    if era == "cyber":
        n = 2 if kind == "city" else 1
        return [("megablock/shell", pick("arcology", "hab_stack", "corp_spire", "vertical_slum"), {})
                for _ in range(n)]
    return []


def _area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def _blocks(box):
    """How many town blocks a site needs (turned whichever way needs fewer)."""
    w, d = box[2] - box[0] + 10.0, box[3] - box[1] + 10.0
    k = lambda v: max(1, math.ceil(v / (PITCH * CELL)))  # noqa: E731
    return min(k(w) * k(d), k(d) * k(w))


def _lay_out(r, s, rng, decay):
    if s.kind == "farm":
        _farm(r, s, rng)
    elif s.kind == "village":
        _village(r, s, rng)
    else:
        _grid_town(r, s, rng, decay)
    for c in s.streets:
        r.types[c[1], c[0]] = T["street"]


def _add_street(s, a, b):
    s.streets.update((a, b))
    s.links.add((min(a, b), max(a, b)))


def _grid_town(r, s, rng, decay):
    i0, j0, i1, j1 = s.rect
    nbx, nbz = s.blocks_across
    # which blocks the town takes: corners drop away in cities
    keep = {}
    for bx in range(nbx):
        for bz in range(nbz):
            ex = (bx + 0.5 - nbx / 2) / (nbx / 2)
            ez = (bz + 0.5 - nbz / 2) / (nbz / 2)
            keep[(bx, bz)] = s.kind != "city" or ex * ex + ez * ez < 1.45 + rng.uniform(-0.25, 0.25)
    sites = []  # (bx, bz, kx, kz, asset, variant, params, turn)
    taken = set()
    cx, cz = nbx / 2, nbz / 2
    R = max(nbx, nbz) / 2
    core = set()
    if s.kind == "city":
        core = {(bx, bz) for bx in range(nbx) for bz in range(nbz)
                if max(abs(bx + 0.5 - cx), abs(bz + 0.5 - cz)) <= 1.0}
    if s.race:
        from . import settlement as ST
        wanted = ST.landmarks(*s.race, s.kind, rng)
    else:
        wanted = _landmarks(s.era, s.kind, rng, decay, r.spec["season"] == "winter")
    if s.kind == "city":
        # the most wanted sites that leave the city half its blocks, then the biggest
        # of those placed first, so they find room
        k = next((i for i, w in enumerate(wanted) if w[0] == "sports/field"), 0)
        if k and rng.random() < 0.5:   # a stadium city or a school city
            wanted.insert(k - 1, wanted.pop(k))
        budget, chosen = 0.5 * sum(keep.values()), []
        for w in wanted:
            need = _blocks(footprint(*w))
            if need <= budget:
                chosen.append(w)
                budget -= need
        wanted = sorted(chosen, key=lambda w: -_area(footprint(*w)))
    for asset, variant, params in wanted:
        box = footprint(asset, variant, params)
        far = asset in ("walkable/school", "sports/field", "castle/castle") or variant == "college"
        best = None
        for turn in (0.0, math.pi, math.pi / 2, -math.pi / 2):  # (sites may take the trimmed outskirts)
            tb = _turned(box, turn)
            w, d = tb[2] - tb[0] + 2.0, tb[3] - tb[1] + 2.0
            kx = max(1, math.ceil((w + 8.0) / (PITCH * CELL)))
            kz = max(1, math.ceil((d + 8.0) / (PITCH * CELL)))
            for bx in range(nbx - kx + 1):
                for bz in range(nbz - kz + 1):
                    cells = {(bx + a, bz + b) for a in range(kx) for b in range(kz)}
                    if cells & taken or cells & core:
                        continue
                    dist = math.hypot(bx + kx / 2 - cx, bz + kz / 2 - cz) / R
                    # the front faces the town centre
                    fx, fz = math.sin(turn), math.cos(turn)
                    to = (cx - bx - kx / 2, cz - bz - kz / 2)
                    face = -(fx * to[0] + fz * to[1]) / (math.hypot(*to) + 1e-6)
                    score = abs(dist - (0.85 if far else 0.45)) + face * 0.3 + kx * kz * 0.02 + rng.random() * 0.1
                    if best is None or score < best[0]:
                        best = (score, bx, bz, kx, kz, turn)
        if best is None:
            continue
        _, bx, bz, kx, kz, turn = best
        taken |= {(bx + a, bz + b) for a in range(kx) for b in range(kz)}
        for a in range(kx):
            for b in range(kz):
                keep[(bx + a, bz + b)] = True
        sites.append((bx, bz, kx, kz, asset, variant, params, turn))
    s.wild = [(i0 + bx * PITCH + 1, j0 + bz * PITCH + 1, i0 + (bx + 1) * PITCH, j0 + (bz + 1) * PITCH)
              for (bx, bz), k in keep.items() if not k]
    # streets round every kept block, except inside a site
    inner = set()
    for bx, bz, kx, kz, *_ in sites:
        for li in range(bx * PITCH + 1, (bx + kx) * PITCH):
            for lj in range(bz * PITCH + 1, (bz + kz) * PITCH):
                inner.add((i0 + li, j0 + lj))
    for (bx, bz), k in keep.items():
        if not k:
            continue
        ring = [(bx * PITCH + a, bz * PITCH) for a in range(PITCH + 1)] + \
               [(bx * PITCH + a, (bz + 1) * PITCH) for a in range(PITCH + 1)] + \
               [(bx * PITCH, bz * PITCH + a) for a in range(PITCH + 1)] + \
               [((bx + 1) * PITCH, bz * PITCH + a) for a in range(PITCH + 1)]
        for li, lj in ring:
            c = (i0 + li, j0 + lj)
            if c not in inner:
                s.streets.add(c)
    for c in list(s.streets):
        for d in ((1, 0), (0, 1)):
            o = (c[0] + d[0], c[1] + d[1])
            if o in s.streets:
                s.links.add((c, o))
    # gates: street ends on the town's outline
    for c in s.streets:
        if c[0] in (i0, i1 - 1) or c[1] in (j0, j1 - 1):
            if (c[0] - i0) % PITCH == 0 and (c[1] - j0) % PITCH == 0:
                s.gates.append(c)
    if s.era in NEW and not s.race and s.kind in NEW[s.era].get("wall", {}).get("of", ()):
        # a gatehouse has no room beside a corner tower: roads come in along the sides
        s.gates = [c for c in s.gates if not (c[0] in (i0, i1 - 1) and c[1] in (j0, j1 - 1))] or s.gates
    # sites
    for bx, bz, kx, kz, asset, variant, params, turn in sites:
        a0, b0 = i0 + bx * PITCH + 1, j0 + bz * PITCH + 1
        a1, b1 = i0 + (bx + kx) * PITCH, j0 + (bz + kz) * PITCH
        x0, z0 = r.cell_xz(a0, b0, centre=False)
        x1, z1 = r.cell_xz(a1, b1, centre=False)
        tb = _turned(footprint(asset, variant, params), turn)
        mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
        fx, fz = round(math.sin(turn)), round(math.cos(turn))
        # centred, then pushed so the front is near its street
        px, pz = mx - (tb[0] + tb[2]) / 2, mz - (tb[1] + tb[3]) / 2
        if fz > 0:
            pz = z1 - 1.0 - tb[3]
        elif fz < 0:
            pz = z0 + 1.0 - tb[1]
        elif fx > 0:
            px = x1 - 1.0 - tb[2]
        else:
            px = x0 + 1.0 - tb[0]
        for a in range(a0, a1):
            for b in range(b0, b1):
                r.types[b, a] = T["site"]
        s.landmarks.append(_placement(asset, variant, rng.randrange(1000), params, (px, s.level, pz), turn,
                                      role="landmark", extent=[px + tb[0], pz + tb[1], px + tb[2], pz + tb[3]]))
    # the other blocks
    parks = 0
    for (bx, bz), k in sorted(keep.items()):
        if not k or (bx, bz) in taken:
            continue
        a0, b0 = i0 + bx * PITCH + 1, j0 + bz * PITCH + 1
        x0, z0 = r.cell_xz(a0, b0, centre=False)
        rect = (x0, z0, x0 + (PITCH - 1) * CELL, z0 + (PITCH - 1) * CELL)
        dist = math.hypot(bx + 0.5 - cx, bz + 0.5 - cz) / R
        if s.kind == "city":
            role = "downtown" if (bx, bz) in core else ("midtown" if dist < 0.6 else "house")
        else:
            role = "main" if (bz == nbz // 2 or (bz == nbz // 2 - 1)) and abs(bx + 0.5 - cx) < nbx / 2 - 0.5 \
                else "house"
        if role == "house" and parks < (2 if s.kind == "city" else 1) and dist < 0.7 and rng.random() < 0.25:
            role = "park"
            parks += 1
        squared = s.era == "medieval" or s.era in NEW
        if squared and not s.race and role == "main" and parks == 0 and abs(bx + 0.5 - cx) < 1:
            role = "square"
            parks += 1
        _fill_block(r, s, rect, "nsew", role, rng)


def _village(r, s, rng):
    i0, j0, i1, j1 = s.rect
    along_x = (i1 - i0) > (j1 - j0)
    if along_x:
        jm = j0 + 3
        cells = [(i, jm) for i in range(i0, i1)]
    else:
        im = i0 + 3
        cells = [(im, j) for j in range(j0, j1)]
    for a, b in zip(cells, cells[1:]):
        _add_street(s, a, b)
    s.gates = [cells[0], cells[-1]]
    if along_x:
        top = r.cell_xz(i0, j0, centre=False)
        bot = r.cell_xz(i1, jm + 1, centre=False)
        blocks = [((top[0], top[1], bot[0], top[1] + 3 * CELL), "s"),
                  ((top[0], top[1] + 4 * CELL, bot[0], top[1] + 7 * CELL), "n")]
    else:
        lft = r.cell_xz(i0, j0, centre=False)
        blocks = [((lft[0], lft[1], lft[0] + 3 * CELL, lft[1] + (j1 - j0) * CELL), "e"),
                  ((lft[0] + 4 * CELL, lft[1], lft[0] + 7 * CELL, lft[1] + (j1 - j0) * CELL), "w")]
    for rect, front in blocks:
        # the middle of the street is the village centre: its main buildings
        _fill_block(r, s, rect, front, "village", rng)


def _fill_block(r, s, rect, fronts, role, rng):
    """Buildings round a block's street sides, fronts facing out (or a park or square)."""
    x0, z0, x1, z1 = rect
    if role in ("park", "square"):
        _park(r, s, rect, role, rng)
        return
    cat = _catalogue(s)
    W, D = x1 - x0, z1 - z0
    sides = [f for f in "snew" if f in fronts]
    depth = {}
    for f in sides:
        full = D if f in "ns" else W
        opposite = {"n": "s", "s": "n", "e": "w", "w": "e"}[f] in sides
        depth[f] = full / 2 if opposite else full
    for f in sides:
        if f in "ns":
            a, b = x0, x1
        else:   # the east and west strips fill between the north and south ones
            a = z0 + (depth["n"] if "n" in sides else 0.0)
            b = z1 - (depth["s"] if "s" in sides else 0.0)
        turn = {"s": 0.0, "n": math.pi, "e": math.pi / 2, "w": -math.pi / 2}[f]
        front = {"s": z1, "n": z0, "e": x1, "w": x0}[f]
        _strip(r, s, cat, role, f, turn, front, a, b, depth[f], rng)


def _catalogue(s):
    if not s.race:
        return CATALOGUE[s.era]
    from . import settlement as ST
    key = tuple(s.race)
    if key not in _RACE_CATALOGUES:
        _RACE_CATALOGUES[key] = ST.catalogue(*key)
    return _RACE_CATALOGUES[key]


_RACE_CATALOGUES = {}


def _strip(r, s, cat, role, side, turn, front, a, b, room, rng):
    """Buildings in a row along one street side, from a to b."""
    pos_mid = (a + b) / 2
    span = b - a
    at = a
    while b - at > 4.0:
        here = role
        if role == "village":   # the main buildings near the middle of the street
            mid = abs((at - pos_mid) / max(span / 2, 1.0))
            here = "main" if mid < 0.35 else "house"
        setback, gap, deep = ROLE_SPACING.get(here, ROLE_SPACING["house"])
        entries = [e for e in cat[here] if not (e["once"] and (e["asset"], e["variant"]) in s.used_once)] \
            if hasattr(s, "used_once") else list(cat[here])
        s.__dict__.setdefault("used_once", set())
        rngw = b - at
        fits = []
        for e in entries:
            params = e["params"](rng, rngw, min(room, deep)) if callable(e["params"]) else dict(e["params"] or {})
            fb = footprint(e["asset"], e["variant"], params)
            if fb is None:
                continue
            tb = _turned(fb, turn)
            w = (tb[2] - tb[0]) if side in "ns" else (tb[3] - tb[1])
            d = (tb[3] - tb[1]) if side in "ns" else (tb[2] - tb[0])
            if w <= rngw and d + setback <= room:
                fits.append((e, params, tb, w))
        if not fits:
            break
        e, params, tb, w = rng.choices(fits, [f[0]["weight"] for f in fits])[0]
        if e["once"]:
            s.used_once.add((e["asset"], e["variant"]))
        g = rng.uniform(*gap)
        centre = at + w / 2 + (g / 2 if b - at - w > g else 0.0)
        if side == "s":
            px, pz = centre - (tb[0] + tb[2]) / 2, front - setback - tb[3]
        elif side == "n":
            px, pz = centre - (tb[0] + tb[2]) / 2, front + setback - tb[1]
        elif side == "e":
            px, pz = front - setback - tb[2], centre - (tb[1] + tb[3]) / 2
        else:
            px, pz = front + setback - tb[0], centre - (tb[1] + tb[3]) / 2
        p = _placement(e["asset"], e["variant"], rng.randrange(6), params, (px, s.level, pz), turn, role=here,
                       extent=[px + tb[0], pz + tb[1], px + tb[2], pz + tb[3]])
        s.lots.append(p)
        _yard(r, s, p, here, side, turn, front, setback, rng)
        at = centre + w / 2 + g / 2


def _yard(r, s, p, role, side, turn, front, setback, rng):
    """A few things round a house: a mailbox, a tree, a car on the drive, a shed."""
    if role not in ("house", "main"):
        return
    ex = p["extent"]
    n = {"s": (0, 1), "n": (0, -1), "e": (1, 0), "w": (-1, 0)}[side]
    t = (n[1], -n[0])  # along the street
    cx, cz = (ex[0] + ex[2]) / 2, (ex[1] + ex[3]) / 2
    half_w = abs((ex[2] - ex[0]) * t[0] + (ex[3] - ex[1]) * t[1]) / 2
    fl = front - (setback - 0.8) * (n[0] + n[1])  # just inside the lot line
    if side in "ns":
        edge = (cx + t[0] * (half_w - 0.5), fl)
    else:
        edge = (fl, cz + t[1] * (half_w - 0.5))
    era = s.era
    if s.race:
        _race_yard(r, s, p, role, turn, cx, cz, t, n, half_w, rng)
        return
    if era in NEW:
        _setting_yard(r, s, p, turn, cx, cz, t, half_w, rng)
        return
    if era == "modern" and role == "house":
        s.lots.append(_placement("suburbs/yard_prop", "mailbox", rng.randrange(3), {}, (edge[0], s.level, edge[1]),
                                 turn, role="yard"))
        if rng.random() < 0.45:
            off = half_w + 2.0
            s.lots.append(_placement("city/car", rng.choice(["sedan", "hatchback", "van", "pickup"]), rng.randrange(6),
                                     {}, (cx + t[0] * off + n[0] * 1.0, s.level, cz + t[1] * off + n[1] * 1.0),
                                     turn, role="car"))
        if rng.random() < 0.35:
            back = -(n[0] * (abs(ex[2] - ex[0]) * abs(n[0]) + abs(ex[3] - ex[1]) * abs(n[1])) / 2 + n[0] * 3.0)
            backz = -(n[1] * (abs(ex[2] - ex[0]) * abs(n[0]) + abs(ex[3] - ex[1]) * abs(n[1])) / 2 + n[1] * 3.0)
            s.lots.append(_placement("suburbs/shed", rng.choice(["garden", "greenhouse", "barn"]), rng.randrange(3),
                                     {}, (cx + back, s.level, cz + backz), turn, role="yard"))
    if rng.random() < (0.5 if era != "cyber" else 0.0):
        tree = {"modern": ("forest/tree", rng.choice(["oak", "maple", "birch", "blossom"])),
                "western": ("desert/tree", rng.choice(["mesquite", "acacia"])),
                "medieval": ("forest/tree", rng.choice(["oak", "willow", "blossom"]))}[era]
        if r.spec["desert"]:
            tree = ("desert/tree", rng.choice(["date_palm", "fan_palm", "mesquite"]))
        off = half_w + 2.5
        sgn = rng.choice([-1, 1])
        params = {"season": r.spec["season"]} if tree[0] == "forest/tree" else {}
        s.lots.append(_placement(tree[0], tree[1], rng.randrange(4), params,
                                 (cx - sgn * t[0] * off, s.level, cz - sgn * t[1] * off), rng.uniform(0, 6.28),
                                 role="tree"))


def _tree_params(r, asset):
    return {"season": r.spec["season"]} if asset == "forest/tree" else {}


def _clear(s, x, z, pad):
    """Whether nothing standing in a settlement is within pad metres of a point."""
    return not any(p.get("extent") and p["extent"][0] - pad < x < p["extent"][2] + pad
                   and p["extent"][1] - pad < z < p["extent"][3] + pad for p in s.lots)


def _setting_yard(r, s, p, turn, cx, cz, t, half_w, rng):
    """A tree in the gap on one side of a building and one of the setting's own things on the other
    (where there is room: the next building along is not up yet, so only the side behind is checked)."""
    spec = NEW[s.era]
    sgn = rng.choice([-1, 1])
    for chance, things, off, side, role in ((0.4, spec["trees"], 2.2, sgn, "tree"),
                                            (0.45, spec["yard"], 1.5, -sgn, "yard")):
        asset, variant = rng.choice(things)
        x, z = cx - side * t[0] * (half_w + off), cz - side * t[1] * (half_w + off)
        if rng.random() < chance and _clear(s, x, z, 0.8):
            s.lots.append(_placement(asset, variant, rng.randrange(4), _tree_params(r, asset), (x, s.level, z),
                                     turn if role == "yard" else rng.uniform(0, 6.28), role=role))


def _setting_park(r, s, rect, role, rng):
    """A setting's square (paved, stalls or statues round a centrepiece) or green (trees round one)."""
    spec = NEW[s.era][role]
    x0, z0, x1, z1 = rect
    mx, mz, y = (x0 + x1) / 2, (z0 + z1) / 2, s.level
    if role == "square":
        asset, variant = spec["tile"]
        a0, b0 = r.cell_of(x0 + 1, z0 + 1)
        a1, b1 = r.cell_of(x1 - 1, z1 - 1)
        for a in range(a0, a1 + 1):
            for b in range(b0, b1 + 1):
                cx, cz = r.cell_xz(a, b)
                s.lots.append(_placement(asset, variant, rng.randrange(3), {}, (cx, y, cz), 0.0, role="ground"))
        y += 0.05

    def put(thing, x, z, turn, kind="prop"):
        s.lots.append(_placement(thing[0], thing[1], rng.randrange(4), _tree_params(r, thing[0]), (x, y, z), turn,
                                 role=kind))
    put(spec["centre"], mx, mz, 0.0)
    ring, n = spec["ring"], 6 if role == "square" else 4
    first = rng.randrange(len(ring))
    for k in range(n):
        a = k * 2 * math.pi / n + rng.uniform(-0.12, 0.12)
        put(ring[(first + k) % len(ring)], mx + math.cos(a) * 11, mz + math.sin(a) * 11, -a - math.pi / 2)
    if role == "park":
        for k in range(rng.randint(8, 14)):
            px, pz = rng.uniform(x0 + 3, x1 - 3), rng.uniform(z0 + 3, z1 - 3)
            if math.hypot(px - mx, pz - mz) > 13.5:
                put(rng.choice(NEW[s.era]["trees"]), px, pz, rng.uniform(0, 6.28), "tree")


def _race_yard(r, s, p, role, turn, cx, cz, t, n, half_w, rng):
    """A race's yard: one of their plants beside the building, now and then a prop by the door."""
    from . import settlement as ST
    race, era = s.race
    off = half_w + 2.5
    if rng.random() < 0.55:
        sgn = rng.choice([-1, 1])
        asset, variant = ST.flora(race, rng)
        params = {"season": r.spec["season"]} if asset == "forest/tree" else {}
        s.lots.append(_placement(asset, variant, rng.randrange(4), params,
                                 (cx - sgn * t[0] * off, s.level, cz - sgn * t[1] * off), rng.uniform(0, 6.28),
                                 role="tree"))
    if rng.random() < 0.35:
        sgn = rng.choice([-1, 1])
        kind = rng.choice(["crates", "fire_pit", "banner"] if era == "tribal" else ["crates", "lamp", "banner"])
        a, v, params = ST.prop(kind, race, era)
        s.lots.append(_placement(a, v, rng.randrange(4), params,
                                 (cx + sgn * t[0] * (half_w + 1.6), s.level, cz + sgn * t[1] * (half_w + 1.6)),
                                 turn, role="prop"))


def _race_park(r, s, rect, rng):
    """A race's green: a well or fountain in the middle, totems, banners and stalls round it, their plants."""
    from . import settlement as ST
    race, era = s.race
    x0, z0, x1, z1 = rect
    mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
    y = s.level

    def put(kind, x, z, turn):
        a, v, params = ST.prop(kind, race, era)
        s.lots.append(_placement(a, v, rng.randrange(4), params, (x, y, z), turn, role="prop"))
    put("well", mx, mz, 0.0)
    ring = ["totem", "banner", "stall", "totem", "stall", "banner"]
    for k, kind in enumerate(ring):
        a = k * 2 * math.pi / len(ring) + rng.uniform(-0.15, 0.15)
        put(kind, mx + math.cos(a) * 9, mz + math.sin(a) * 9, -a - math.pi / 2)
    if era == "tribal":
        put("fire_pit", mx + rng.uniform(-14, 14), mz + rng.choice([-15, 15]), 0.0)
    for k in range(rng.randint(7, 12)):
        px, pz = rng.uniform(x0 + 3, x1 - 3), rng.uniform(z0 + 3, z1 - 3)
        if math.hypot(px - mx, pz - mz) < 12:
            continue
        asset, variant = ST.flora(race, rng)
        params = {"season": r.spec["season"]} if asset == "forest/tree" else {}
        s.lots.append(_placement(asset, variant, rng.randrange(4), params, (px, y, pz), rng.uniform(0, 6.28),
                                 role="tree"))


def _park(r, s, rect, role, rng):
    x0, z0, x1, z1 = rect
    ci0, cj0 = r.cell_of(x0 + 1, z0 + 1)
    ci1, cj1 = r.cell_of(x1 - 1, z1 - 1)
    for a in range(ci0, ci1 + 1):
        for b in range(cj0, cj1 + 1):
            r.types[b, a] = T["park"]
    mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
    y = s.level
    era = s.era
    if s.race:
        _race_park(r, s, rect, rng)
        return
    if era in NEW:
        _setting_park(r, s, rect, role, rng)
        return
    if role == "square":
        for a in range(ci0, ci1 + 1):
            for b in range(cj0, cj1 + 1):
                cx, cz = r.cell_xz(a, b)
                s.lots.append(_placement("medieval/ground", "square" if (a, b) == r.cell_of(mx, mz) else "cobble",
                                         rng.randrange(3), {}, (cx, y, cz), 0.0, role="ground"))
        s.lots.append(_placement("medieval/prop", "well", rng.randrange(3), {}, (mx + 6, y + 0.05, mz), 0.0,
                                 role="prop"))
        for k in range(rng.randint(3, 6)):
            a = k * 2 * math.pi / 6 + rng.uniform(-0.2, 0.2)
            s.lots.append(_placement("medieval/prop", "market_stall", rng.randrange(6), {},
                                     (mx + math.cos(a) * 12, y + 0.05, mz + math.sin(a) * 12), -a + math.pi / 2,
                                     role="prop"))
        return
    if era == "modern":
        s.lots.append(_placement("city/fountain", rng.choice(["round", "square"]), rng.randrange(3), {},
                                 (mx, y, mz), 0.0, role="prop"))
        for k in range(4):
            a = k * math.pi / 2 + math.pi / 4
            s.lots.append(_placement("city/bench", "park", rng.randrange(3), {},
                                     (mx + math.cos(a) * 8, y, mz + math.sin(a) * 8), -a - math.pi / 2, role="prop"))
    elif era == "western":
        s.lots.append(_placement("western/prop", "water_tower", rng.randrange(3), {}, (mx, y, mz), 0.0, role="prop"))
    elif era == "cyber":
        s.lots.append(_placement("cyber/prop", "holo_kiosk", rng.randrange(3), {}, (mx, y, mz), 0.0, role="prop"))
    else:
        s.lots.append(_placement("medieval/prop", "well", rng.randrange(3), {}, (mx, y, mz), 0.0, role="prop"))
    trees = {"modern": ("forest/tree", ["oak", "maple", "birch", "blossom"]),
             "western": ("desert/tree", ["mesquite", "acacia"]),
             "medieval": ("forest/tree", ["oak", "willow"]), "cyber": ("forest/tree", ["blossom", "birch"])}[era]
    for k in range(rng.randint(8, 14)):
        px, pz = rng.uniform(x0 + 3, x1 - 3), rng.uniform(z0 + 3, z1 - 3)
        if math.hypot(px - mx, pz - mz) < 11:
            continue
        params = {"season": r.spec["season"]} if trees[0] == "forest/tree" else {}
        s.lots.append(_placement(trees[0], rng.choice(trees[1]), rng.randrange(4), params, (px, y, pz),
                                 rng.uniform(0, 6.28), role="tree"))


FARMS = {
    "modern": [("suburbs/house", "farmhouse"), ("town/farm", "barn"), ("town/farm", "silo"),
               ("town/farm", "grain_bin"), ("town/farm", "windpump"), ("suburbs/garage", "double")],
    "western": [("western/building", "cabin"), ("town/farm", "barn"), ("town/farm", "windpump"),
                ("western/building", "adobe")],
    "medieval": [("medieval/building", "longhouse"), ("medieval/building", "barn"), ("medieval/building", "cottage"),
                 ("medieval/building", "windmill")],
    "cyber": [("cyber/building", "garage"), ("cyber/building", "shop_row"), ("cyber/building", "capsule_hotel")],
}
FARMS.update({k: v["farm"] for k, v in NEW.items()})
FARM_PROPS = {
    "modern": [("town/farm_prop", ["hay_round", "hay_square", "trough", "fuel_tank", "picnic_table"]),
               ("town/vehicle", ["tractor", "hay_wagon"])],
    "western": [("western/prop", ["well", "trough", "woodpile", "outhouse", "barrel", "water_tower"]),
                ("western/wagon", ["buckboard", "covered_wagon"])],
    "medieval": [("medieval/prop", ["haystack", "woodpile", "well", "beehives", "trough"]),
                 ("medieval/cart", ["hay_cart", "cart"])],
    "cyber": [("cyber/prop", ["generator", "water_tank", "antenna", "dish", "drone_pad"]),
              ("cyber/vehicle", ["cargo_van", "hover_bike"])],
}
FARM_PROPS.update({k: v["farm_props"] for k, v in NEW.items()})


def _farm(r, s, rng):
    """A farmstead: a house, outbuildings round a yard, a few props."""
    i0, j0, i1, j1 = s.rect
    x0, z0 = r.cell_xz(i0, j0, centre=False)
    x1, z1 = r.cell_xz(i1, j1, centre=False)
    mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
    boxes = []
    if s.race:
        from . import settlement as ST
        pieces = ST.farm(*s.race)
    else:
        pieces = FARMS[s.era]
    if s.era == "medieval" and not s.race and any(not np.isnan(r.water[b, a])
                                                  for a in range(max(0, i0 - 4), min(r.size, i1 + 4))
                                                  for b in range(max(0, j0 - 4), min(r.size, j1 + 4))):
        pieces = pieces + [("medieval/building", "watermill")]
    order = [pieces[0]] + rng.sample(pieces[1:], min(len(pieces) - 1, rng.randint(2, 4)))
    for k, piece in enumerate(order):
        asset, variant = piece[:2]
        params = dict(piece[2]) if len(piece) > 2 else {}
        if asset == "cyber/building":
            params = {"floors": rng.randint(1, 2), "width": 4}
        fb = footprint(asset, variant, params)
        for _ in range(30):
            turn = rng.choice([0.0, math.pi / 2, math.pi, -math.pi / 2])
            tb = _turned(fb, turn)
            if k == 0:   # the house faces the yard
                px, pz = mx - (tb[0] + tb[2]) / 2, z0 + 2.0 - tb[1]
                turn, tb = 0.0, _turned(fb, 0.0)
                px, pz = mx - (tb[0] + tb[2]) / 2, z0 + 2.0 - tb[1]
            else:
                px = rng.uniform(x0 + 2 - tb[0], x1 - 2 - tb[2]) if x1 - 2 - tb[2] > x0 + 2 - tb[0] else mx
                pz = rng.uniform(z0 + 2 - tb[1], z1 - 2 - tb[3]) if z1 - 2 - tb[3] > z0 + 2 - tb[1] else mz
            box = (px + tb[0] - 1.5, pz + tb[1] - 1.5, px + tb[2] + 1.5, pz + tb[3] + 1.5)
            if all(box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3] for b in boxes):
                boxes.append(box)
                s.lots.append(_placement(asset, variant, rng.randrange(6), params, (px, s.level, pz), turn,
                                         role="farm", extent=[px + tb[0], pz + tb[1], px + tb[2], pz + tb[3]]))
                break
    props = FARM_PROPS[s.era]
    if s.race:
        props = [("settlement/prop", ["crates", "fence", "fence", "fire_pit" if s.race[1] == "tribal" else "lamp",
                                      "well"])]
    for asset, variants in props:
        for _ in range(rng.randint(1, 3) if asset.endswith(("prop", "farm_prop")) else 1):
            px, pz = rng.uniform(x0 + 3, x1 - 3), rng.uniform(z0 + 3, z1 - 3)
            if any(b[0] - 1 < px < b[2] + 1 and b[1] - 1 < pz < b[3] + 1 for b in boxes):
                continue
            boxes.append((px - 2, pz - 2, px + 2, pz + 2))
            params = {"race": s.race[0], "era": s.race[1]} if s.race else {}
            s.lots.append(_placement(asset, rng.choice(variants), rng.randrange(4), params, (px, s.level, pz),
                                     rng.uniform(0, 6.28), role="prop"))
    s.gates = [(i0 + (i1 - i0) // 2, j1 - 1)]


def _placement(asset, variant, seed, params, pos, turn, role="", extent=None):
    p = {"asset": asset, "variant": variant, "seed": seed, "params": dict(params or {}),
         "pos": [round(pos[0], 3), round(pos[1], 3), round(pos[2], 3)], "rot": [0.0, round(turn, 5), 0.0],
         "role": role}
    if extent is not None:
        p["extent"] = [round(v, 2) for v in extent]
    return p


def _put(r, p):
    i, j = r.cell_of(p["pos"][0], p["pos"][2])
    p["chunk"] = [min(max(i, 0), r.size - 1) // CHUNK, min(max(j, 0), r.size - 1) // CHUNK]
    r.placed.append(p)


# ---- roads

DIRS = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}


def _exit_cells(r):
    """Where roads cross each edge: decided from the world position of the edge
    so the neighbouring region picks the same place."""
    out = {}
    n = r.size
    for side in "nsew":
        ax, az = r.at
        # the edge's identity is the same from both sides
        if side in "ns":
            key = (ax, az + (0 if side == "n" else 1), "h")
        else:
            key = (ax + (0 if side == "w" else 1), az, "v")
        rng = random.Random(f"region-edge-{r.seed}-{r.style}-{key}")
        if rng.random() > 0.7:
            continue
        k = rng.randrange(n // 4, 3 * n // 4)
        cell = {"n": (k, 0), "s": (k, n - 1), "w": (0, k), "e": (n - 1, k)}[side]
        if not np.isnan(r.water[cell[1], cell[0]]):
            continue
        out[side] = cell
    return out


def _astar(r, starts, goals, kind, roads):
    """Cheapest 4-way path from any start cell to any goal cell over the land."""
    n = r.size
    goals = set(goals)
    if not goals:
        return None
    gx = sum(g[0] for g in goals) / len(goals)
    gz = sum(g[1] for g in goals) / len(goals)
    h = r.cell_h
    t = r.types
    blocked = r._blocked
    best = {}
    heap = []
    for st in starts:
        best[st] = 0.0
        heapq.heappush(heap, (0.0, 0.0, st, None))
    came = {}
    steep = 0.14 if kind == "road" else 0.3
    while heap:
        f, g, c, d0 = heapq.heappop(heap)
        if g > best.get(c, 1e18) + 1e-9:
            continue
        if c in goals:
            path = [c]
            while path[-1] in came:
                path.append(came[path[-1]])
            return path[::-1]
        ci, cj = c
        for d, (di, dj) in DIRS.items():
            a, b = ci + di, cj + dj
            if not (0 <= a < n and 0 <= b < n):
                continue
            o = (a, b)
            if blocked[b, a] and o not in goals:
                continue
            ty = t[b, a]
            if ty == T["water"]:
                continue
            cost = 1.0
            if o in roads:
                cost = 0.35
            dh = abs(h[b, a] - h[cj, ci]) / CELL
            if dh > steep:
                cost += 30.0 * (dh - steep) / steep + 4.0
            cost += 25.0 * dh * dh
            if ty == T["river"]:
                cost += 7.0
            elif ty in (T["forest"], T["marsh"]):
                cost += 0.6
            elif ty in (T["rock"], T["snow"]):
                cost += 1.5
            if d0 is not None and d != d0:
                cost += 1.2
            ng = g + cost
            if ng < best.get(o, 1e18):
                best[o] = ng
                came[o] = c
                heu = (abs(a - gx) + abs(b - gz)) * 0.35
                heapq.heappush(heap, (ng + heu, ng, o, d))
    return None


def _connect(r, rng):
    n = r.size
    blocked = np.zeros((n, n), bool)
    for s in r.settlements:
        i0, j0, i1, j1 = s.rect
        blocked[j0:j1, i0:i1] = True
        for c in s.streets:
            blocked[c[1], c[0]] = False
    # roads keep out of the edge band, but for the straight run in from each exit
    blocked[:3, :] = blocked[-3:, :] = True
    blocked[:, :3] = blocked[:, -3:] = True
    r.exits = _exit_cells(r)
    for side, (ei, ej) in r.exits.items():
        di, dj = DIRS[side]
        for k in range(4):
            blocked[ej - dj * k, ei - di * k] = False
    r._blocked = blocked
    big = [s for s in r.settlements if s.kind != "farm"]
    paved = r.era in ("modern", "cyber")
    roads = {}

    def add_path(cells, kind, a, b):
        if not cells:
            return
        r.paths.append({"kind": kind, "cells": cells, "from": a, "to": b})
        for c in cells:
            if not any(c in s.streets for s in big):
                roads.setdefault(c, kind if kind == "road" or roads.get(c) != "road" else "road")
                if kind == "road":
                    roads[c] = "road"
        for a_, b_ in zip(cells, cells[1:]):
            r._links.add((min(a_, b_), max(a_, b_)))

    r._links = set()
    for s in r.settlements:
        r._links |= s.links
    # a spanning tree over villages, towns and cities, plus a loop or two
    pairs = []
    for x in range(len(big)):
        for y in range(x + 1, len(big)):
            a, b = big[x], big[y]
            pairs.append((math.dist(a.centre, b.centre), x, y))
    pairs.sort()
    parent = list(range(len(big)))

    def root(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    chosen = []
    extra = []
    for dist, x, y in pairs:
        if root(x) != root(y):
            parent[root(x)] = root(y)
            chosen.append((x, y))
        elif len(extra) < max(1, len(big) // 4) and dist < r.size * 0.45:
            extra.append((x, y))
    for x, y in chosen + extra:
        a, b = big[x], big[y]
        kind = "road" if paved else "track"
        if a.kind == "village" and b.kind == "village" and not paved:
            kind = "track"
        path = _astar(r, a.gates or [a.centre], b.gates or [b.centre], kind, roads)
        add_path(path, kind, a.name, b.name)
    # roads out of the region
    for side, cell in r.exits.items():
        if not big:
            break
        target = min(big, key=lambda s: math.dist(s.centre, cell))
        path = _astar(r, [cell], target.gates or [target.centre], "road" if paved else "track", roads)
        add_path(path, "road" if paved else "track", side, target.name)
    # farms join the nearest road or settlement by a track
    for s in r.settlements:
        if s.kind != "farm":
            continue
        goals = set(roads) | {g for b in big for g in b.gates}
        if not goals:
            continue
        blocked[s.rect[1]:s.rect[3], s.rect[0]:s.rect[2]] = False
        path = _astar(r, s.gates, goals, "track", roads)
        blocked[s.rect[1]:s.rect[3], s.rect[0]:s.rect[2]] = True
        if path:
            path = [c for c in path if not (s.rect[0] <= c[0] < s.rect[2] and s.rect[1] <= c[1] < s.rect[3])]
            add_path(path, "track", s.name, "road")
    for s in r.settlements:
        for c in s.streets:
            r.roads[c] = {"kind": "street", "h": s.level, "links": set()}
    for c, kind in roads.items():
        if c not in r.roads:
            r.roads[c] = {"kind": kind, "h": float(r.cell_h[c[1], c[0]]), "links": set()}
    for a, b in r._links:
        if a in r.roads and b in r.roads:
            da = (b[0] - a[0], b[1] - a[1])
            for name, v in DIRS.items():
                if v == da:
                    r.roads[a]["links"].add(name)
                if v == (-da[0], -da[1]):
                    r.roads[b]["links"].add(name)
    for side, cell in r.exits.items():     # exit roads run straight out through the edge
        if cell in r.roads:
            r.roads[cell]["links"].add(side)
            r.roads[cell]["exit"] = side
    for c, info in r.roads.items():
        if info["kind"] != "street":
            ty = T["road"] if info["kind"] == "road" else T["track"]
            if r.types[c[1], c[0]] == T["river"]:
                r.bridges.append(c)
            r.types[c[1], c[0]] = ty
            if info["kind"] == "road" or c in r.bridges:
                r.water[c[1], c[0]] = np.nan if info["kind"] == "road" else r.water[c[1], c[0]]


def _walls(r, s, rng):
    """A curtain wall round a medieval town: round towers at the corners, a
    gatehouse wherever a road comes in, square towers along the way."""
    used = {c for p in r.paths for c in (p["cells"][0], p["cells"][-1])} & set(s.gates)
    x0, z0 = r.cell_xz(s.rect[0], s.rect[1], centre=False)
    x1, z1 = r.cell_xz(s.rect[2], s.rect[3], centre=False)
    x0, z0, x1, z1 = x0 - 3.0, z0 - 3.0, x1 + 3.0, z1 + 3.0
    y = s.level
    # each side: start, direction along it, turn (outer face outwards), gates along it
    sides = [((x0, z1), (1, 0), 0.0, [r.cell_xz(*g)[0] - x0 for g in used if g[1] == s.rect[3] - 1]),
             ((x1, z0), (-1, 0), math.pi, [x1 - r.cell_xz(*g)[0] for g in used if g[1] == s.rect[1]]),
             ((x1, z1), (0, -1), math.pi / 2, [z1 - r.cell_xz(*g)[1] for g in used if g[0] == s.rect[2] - 1]),
             ((x0, z0), (0, 1), -math.pi / 2, [r.cell_xz(*g)[1] - z0 for g in used if g[0] == s.rect[0]])]
    seed = rng.randrange(1000)

    def put(variant, start, d, t, at, length=None):
        params = {"length": round(length, 2)} if length else {}
        pos = (start[0] + d[0] * at, y, start[1] + d[1] * at)
        s.lots.append(_placement("medieval/town_wall", variant, seed, params, pos, t, role="wall"))

    for start, d, t, gates in sides:
        total = (x1 - x0) if d[1] == 0 else (z1 - z0)
        put("round_tower", start, d, t, -3.0)
        cuts = sorted(g for g in gates if 8 < g < total - 8)
        spans, at = [], 3.0
        for g in cuts:
            spans.append((at, g - 4.5))
            put("gate", start, d, t, g - 4.5)
            at = g + 4.5
        spans.append((at, total - 3.0))
        for a, b in spans:
            n = max(1, math.ceil((b - a) / 22.0))
            step = (b - a) / n
            for k in range(n):
                lo = a + k * step
                if k:
                    put("tower", start, d, t, lo - 2.5)
                    lo += 2.5
                hi = a + (k + 1) * step - (2.5 if k < n - 1 else 0.0)
                if hi - lo > 0.5:
                    put("straight", start, d, t, lo, hi - lo)


def _setting_walls(r, s, rng):
    """A setting's own wall round a town (NEW[era]["wall"]): a palisade, a tiled or a scrap wall between
    corner towers, with a gate over every road in and short runs of wall up to its posts."""
    spec = NEW[s.era]["wall"]
    used = {c for p in r.paths for c in (p["cells"][0], p["cells"][-1])} & set(s.gates)
    x0, z0 = r.cell_xz(s.rect[0], s.rect[1], centre=False)
    x1, z1 = r.cell_xz(s.rect[2], s.rect[3], centre=False)
    x0, z0, x1, z1 = x0 - 3.0, z0 - 3.0, x1 + 3.0, z1 + 3.0
    sides = [((x0, z1), (1, 0), 0.0, [r.cell_xz(*g)[0] - x0 for g in used if g[1] == s.rect[3] - 1]),
             ((x1, z0), (-1, 0), math.pi, [x1 - r.cell_xz(*g)[0] for g in used if g[1] == s.rect[1]]),
             ((x1, z1), (0, -1), math.pi / 2, [z1 - r.cell_xz(*g)[1] for g in used if g[0] == s.rect[2] - 1]),
             ((x0, z0), (0, 1), -math.pi / 2, [r.cell_xz(*g)[1] - z0 for g in used if g[0] == s.rect[0]])]
    seed = rng.randrange(1000)

    def put(piece, start, d, t, at, length=None):
        params = {"length": round(length, 2)} if length else {}
        pos = (start[0] + d[0] * at, s.level, start[1] + d[1] * at)
        s.lots.append(_placement(piece[0], piece[1], seed, params, pos, t, role="wall"))

    (*corner, inset), (*gate, width) = spec["corner"], spec["gate"]
    # the town_wall's round tower starts at its edge; the others stand on their centre
    corner_at = -inset if corner[0] == "medieval/town_wall" else 0.0
    for start, d, t, gates in sides:
        total = (x1 - x0) if d[1] == 0 else (z1 - z0)
        put(corner, start, d, t, corner_at)
        spans, at = [], inset
        for g in sorted(g for g in gates if 8 < g < total - 8):
            spans.append((at, g - width / 2))
            put(gate, start, d, t, g - width / 2 if spec.get("gate_from_end") else g)
            at = g + width / 2
        spans.append((at, total - inset))
        for a, b in spans:
            n = max(1, math.ceil((b - a) / 24.0))
            for k in range(n):
                if b - a > 0.5:
                    put(spec["run"], start, d, t, a + k * (b - a) / n, (b - a) / n)


def _fields(r, rng):
    """Farmland round farms and villages: patches of crops on gentle dry ground."""
    if r.era == "cyber" or r.style == "arctic" or (r.era in NEW and not NEW[r.era]["fields"]):
        return
    n = r.size
    variants = NEW[r.era]["fields"] if r.era in NEW else \
        {"modern": ["crops", "wheat", "plowed", "pasture"], "western": ["pasture", "plowed", "pasture"],
         "medieval": ["wheat", "plowed", "pasture", "crops"]}[r.era]
    ci = (np.arange(n) + 0.5) * CELL - r.half
    CX, CZ = np.meshgrid(ci + r.origin[0], ci + r.origin[1])
    patch = fbm(CX, CZ, 90.0, r.seed + 21, 2)
    for s in r.settlements:
        if s.kind not in ("farm", "village") or (r.spec["desert"] and s.kind != "farm"):
            continue
        reach = (9 if s.kind == "farm" else 12) // (2 if r.spec["desert"] else 1)
        i0, j0, i1, j1 = s.rect
        for b in range(max(1, j0 - reach), min(n - 1, j1 + reach)):
            for a in range(max(1, i0 - reach), min(n - 1, i1 + reach)):
                if (a, b) in r.roads or r.types[b, a] not in (T["grass"], T["scrub"]):
                    continue
                if r.slope[b, a] > 0.09 or patch[b, a] < 0.42:
                    continue
                dx = max(i0 - a, a - i1 + 1, 0)
                dz = max(j0 - b, b - j1 + 1, 0)
                if dx == 0 and dz == 0:
                    continue
                if math.hypot(dx, dz) > reach * (0.7 + 0.6 * patch[b, a]):
                    continue
                r.types[b, a] = T["field"]
                k = int(_hash(np.array([a // 3]), np.array([b // 3]), r.seed + 5)[0] * len(variants))
                r.fields[(a, b)] = variants[k]


def _grade_roads(r):
    """Heights along the roads: smoothed along each path, raised over rivers,
    level in towns; then each tile's surface, flat or sloping end to end."""
    if not r.roads:
        return
    sums, counts = {}, {}
    for p in r.paths:
        cells = p["cells"]
        hs = []
        for c in cells:
            info = r.roads.get(c)
            if info is None:
                hs.append(float(r.cell_h[c[1], c[0]]))
                continue
            h = info["h"]
            if c in r.bridges or not np.isnan(r.water[c[1], c[0]]):
                w = r.water[c[1], c[0]]
                h = max(h, (0.0 if np.isnan(w) else w) + 2.5)
            hs.append(h)
        hs = np.array(hs)
        pinned = np.array([r.roads.get(c, {}).get("kind") == "street" or c in r.exits.values() for c in cells])
        for _ in range(6):
            sm = hs.copy()
            sm[1:-1] = (hs[:-2] + hs[1:-1] * 2 + hs[2:]) / 4
            hs = np.where(pinned, hs, sm)
        for c, h in zip(cells, hs):
            sums[c] = sums.get(c, 0.0) + h
            counts[c] = counts.get(c, 0) + 1
    for c, info in r.roads.items():
        if info["kind"] != "street" and c in sums:
            info["h"] = sums[c] / counts[c]
    # junctions and bends are flat: tiles joined to each other share one height
    groups = {}
    for c, info in r.roads.items():
        info["straight"] = info["links"] in ({"n", "s"}, {"e", "w"})
    seen = set()
    for c, info in r.roads.items():
        if info["straight"] or c in seen:
            continue
        stack, group = [c], []
        seen.add(c)
        while stack:
            x = stack.pop()
            group.append(x)
            for d in r.roads[x]["links"]:
                o = (x[0] + DIRS[d][0], x[1] + DIRS[d][1])
                if o in r.roads and not r.roads[o]["straight"] and o not in seen:
                    seen.add(o)
                    stack.append(o)
        h = float(np.mean([r.roads[x]["h"] for x in group]))
        for x in group:
            r.roads[x]["h"] = h
            groups[x] = h
    # straight tiles slope from one end to the other
    for c, info in r.roads.items():
        i, j = c
        r.tiled[j, i] = info["kind"] in ("road", "street")
        if not r.tiled[j, i]:
            continue
        r.tile_h[j, i] = info["h"]
        if info["straight"]:
            ends = []
            for d in sorted(info["links"]):
                o = (i + DIRS[d][0], j + DIRS[d][1])
                ho = r.roads[o]["h"] if o in r.roads else info["h"]
                if not r.inside(*o):   # the region's edge: the world's own height there
                    ex, ez = r.cell_xz(i, j)
                    ex, ez = r.world(ex + DIRS[d][0] * CELL / 2, ez + DIRS[d][1] * CELL / 2)
                    ends.append(float(terrain(np.array([ex]), np.array([ez]), r.seed, r.style)[0][0]))
                elif o in groups:
                    ends.append(ho)
                else:
                    ends.append((ho + info["h"]) / 2)
            if info["links"] == {"n", "s"}:   # sorted: n then s
                r.tile_h[j, i] = (ends[0] + ends[1]) / 2
                r.tile_sz[j, i] = (ends[1] - ends[0]) / CELL
            else:                             # e then w
                r.tile_h[j, i] = (ends[0] + ends[1]) / 2
                r.tile_sx[j, i] = (ends[0] - ends[1]) / CELL
        info["h"] = float(r.tile_h[j, i])
    # the ground follows: road cells' corners at the road, no fine detail near roads
    n = r.size
    acc = np.zeros((n + 1, n + 1))
    cnt = np.zeros((n + 1, n + 1))
    for c, info in r.roads.items():
        i, j = c
        if not r.tiled[j, i]:
            continue
        for a, b in ((0, 0), (1, 0), (0, 1), (1, 1)):
            x, z = r.cell_xz(i + a, j + b, centre=False)
            acc[j + b, i + a] += r._tile_surface(i, j, x, z) - 0.06
            cnt[j + b, i + a] += 1
    m = cnt > 0
    r.heights[m] = acc[m] / cnt[m]
    near = np.zeros((n + 1, n + 1), bool)
    for c in r.roads:
        near[c[1]:c[1] + 2, c[0]:c[0] + 2] = True
    r.rough[near] = 0.0
    for (a, b) in r.fields:
        r.rough[b:b + 2, a:a + 2] = np.minimum(r.rough[b:b + 2, a:a + 2], 0.15)


def _edges(r):
    """Within a few cells of the region's edge the ground eases back to the
    world's own terrain, so the next region along meets it exactly."""
    n = r.size
    j, i = np.mgrid[0:n + 1, 0:n + 1]
    d = np.minimum(np.minimum(i, j), np.minimum(n - i, n - j))
    w = 1.0 - _smooth(0.0, 5.0, d)
    keep = np.zeros((n + 1, n + 1), bool)
    jj, ii = np.nonzero(r.tiled)
    for a, b in ((0, 0), (1, 0), (0, 1), (1, 1)):
        keep[jj + b, ii + a] = True
    r.heights = np.where(keep, r.heights, r.heights * (1 - w) + r.raw * w)
    r.rough = np.where(keep, r.rough, r.rough * (1 - w) + w)
    _banks(r, keep)


def _banks(r, keep):
    """Ground at the corners of a wet cell stays under its water (so narrow
    rivers never show their banks through the surface), and goes smooth there.
    The region's outermost vertices are left alone: they are the world's."""
    n = r.size
    wl = np.where(np.isnan(r.water), -np.inf, r.water)
    top = np.full((n + 1, n + 1), -np.inf)
    for a, b in ((0, 0), (1, 0), (0, 1), (1, 1)):
        top[b:b + n, a:a + n] = np.maximum(top[b:b + n, a:a + n], wl)
    wet = np.isfinite(top) & ~keep
    wet[0, :] = wet[-1, :] = wet[:, 0] = wet[:, -1] = False
    r.heights = np.where(wet, np.minimum(r.heights, top - 0.15), r.heights)
    r.rough = np.where(wet, 0.0, r.rough)


def _tile_turn(links, base):
    """The turn (radians about y) that takes a tile's base openings to `links`."""
    for turn in (0.0, math.pi / 2, math.pi, -math.pi / 2):
        c, s_ = round(math.cos(turn)), round(math.sin(turn))
        got = set()
        for d in base:
            x, z = DIRS[d]
            v = (x * c + z * s_, -x * s_ + z * c)
            got |= {k for k, w in DIRS.items() if w == v}
        if got == set(links):
            return turn
    return None


ROAD_TILES = {  # era: {shape: (asset, variant, base openings)}
    "modern": {"straight": ("roads/road", "straight", "ns"), "corner": ("roads/road", "corner", "se"),
               "tee": ("roads/road", "tee", "esw"), "cross": ("roads/road", "cross", "nesw"),
               "end": ("roads/road", "end", "s"), "none": ("roads/road", "plaza", "")},
    "cyber": {"straight": ("cyber/street", "straight", "ns"), "corner": ("cyber/street", "crossing", "nsew"),
              "tee": ("cyber/street", "t_junction", "nse"), "cross": ("cyber/street", "crossing", "nsew"),
              "end": ("cyber/street", "straight", "ns"), "none": ("cyber/street", "plaza", "")},
    "western": {"straight": ("western/street", "ruts", "ns"), "corner": ("western/street", "dirt", ""),
                "tee": ("western/street", "crossing", ""), "cross": ("western/street", "crossing", ""),
                "end": ("western/street", "ruts", "ns"), "none": ("western/street", "dirt", "")},
    "medieval": {"straight": ("medieval/ground", "cobble", ""), "corner": ("medieval/ground", "cobble", ""),
                 "tee": ("medieval/ground", "cobble", ""), "cross": ("medieval/ground", "cobble", ""),
                 "end": ("medieval/ground", "cobble", ""), "none": ("medieval/ground", "cobble", "")},
}
ROAD_TILES.update({k: regioneras.road_tiles(k) for k in NEW})


def _shape(links):
    n = len(links)
    if n == 2:
        return "straight" if links in ({"n", "s"}, {"e", "w"}) else "corner"
    return {0: "none", 1: "end", 3: "tee", 4: "cross"}[n]


def _road_tiles(r, rng):
    """A tile on every road and street cell; bridges get piers; fields get their tiles."""
    for c, info in sorted(r.roads.items()):
        i, j = c
        if not r.tiled[j, i]:
            continue
        links = info["links"]
        shape = _shape(links)
        asset, variant, base = ROAD_TILES[r.era][shape]
        if shape == "straight" and r.era == "modern" and info["kind"] == "street" and rng.random() < 0.5 and any(
                len(r.roads.get((i + DIRS[d][0], j + DIRS[d][1]), {}).get("links", ())) > 2 for d in links):
            variant = "crosswalk"
        if base:
            turn = _tile_turn(links, base)
            if turn is None and shape == "end":
                turn = _tile_turn(links, "n")
            turn = 0.0 if turn is None else turn
        else:
            turn = 0.0 if not ({"e", "w"} & links and not {"n", "s"} & links) else math.pi / 2
        x, z = r.cell_xz(i, j)
        y = float(r.tile_h[j, i])
        tilt = 0.0
        if info["straight"]:
            # tilt along the tile's own z: its +z end rises by slope * CELL
            sx, sz = r.tile_sx[j, i], r.tile_sz[j, i]
            fz = (math.sin(turn), math.cos(turn))   # where the tile's +z points
            rise = (sx * fz[0] + sz * fz[1])
            tilt = -math.atan(rise)
        p = _placement(asset, variant, rng.randrange(3), {}, (x, y, z), turn, role=info["kind"])
        p["rot"][0] = round(tilt, 5)
        _put(r, p)
        if c in r.bridges:
            _pier(r, x, y, z, rng, turn)
    for (a, b), variant in sorted(r.fields.items()):
        x, z = r.cell_xz(a, b)
        y = float(np.mean([r.heights[b + q, a + p] for p in (0, 1) for q in (0, 1)]))
        y = max(y, float(np.max([r.heights[b + q, a + p] for p in (0, 1) for q in (0, 1)])) - 0.04)
        asset, _, variant = variant.rpartition("/")       # a setting's own crops, e.g. eastern/ground/rice_paddy
        _put(r, _placement(asset or "town/field", variant, rng.randrange(4), {}, (x, y - 0.03, z), 0.0, role="field"))
    # lamps along town streets, signs where roads enter towns
    for s in r.settlements:
        if s.kind == "farm":
            continue
        for k, c in enumerate(sorted(s.streets)):
            if rng.random() > 0.12:
                continue
            info = r.roads.get(c)
            if not info or not info["straight"]:
                continue
            x, z = r.cell_xz(*c)
            along_z = info["links"] == {"n", "s"}
            side = rng.choice([-1, 1])
            off = 3.4 if r.era in ("modern", "cyber") else 4.6
            px, pz = (x + side * off, z) if along_z else (x, z + side * off)
            turn = (-math.pi / 2 if side > 0 else math.pi / 2) if along_z else (math.pi if side > 0 else 0.0)
            lamp = NEW[r.era]["lamp"] if r.era in NEW else \
                {"modern": ("roads/street_light", "modern"), "cyber": ("cyber/prop", "street_lamp"),
                 "western": ("western/prop", "street_lamp"), "medieval": ("medieval/prop", "brazier")}[r.era]
            params = {}
            if s.race:
                lamp, params = ("settlement/prop", "lamp"), {"race": s.race[0], "era": s.race[1]}
            _put(r, _placement(lamp[0], lamp[1], rng.randrange(3), params, (px, s.level + 0.15, pz), turn,
                               role="lamp"))


def _pier(r, x, y, z, rng, turn):
    """A bridge pier under a road tile over a river (a stone block to the riverbed)."""
    r.bridge_piers = getattr(r, "bridge_piers", [])
    r.bridge_piers.append((x, y, z, turn))


# --------------------------------------------------------------------------- nature

def _layers(r):
    """(types, scatter layers) per ground type for the region's style."""
    from .scatter import Layer
    sp = r.spec
    season = sp["season"]
    sea = {"season": season}
    if sp.get("flora"):
        return _alien_layers(sp["flora"])
    if r.style in ("jungle", "wasteland"):
        return regioneras.layers(r.style)
    if sp["desert"]:
        return {
            "scrub": [Layer("desert/plant", {"sagebrush": 3, "dry_grass": 3, "agave": 1, "yucca": 1, "tumbleweed": 1},
                            spacing=6.0, density=0.5, radius=0.6, cluster=0.3),
                      Layer("desert/cactus", spacing=16.0, density=0.5, radius=0.6),
                      Layer("desert/tree", {"mesquite": 2, "acacia": 1, "dead": 1}, spacing=30.0, density=0.5,
                            radius=1.0),
                      Layer("desert/rock", {"boulder": 2, "red_boulder": 2, "rock_pile": 1}, spacing=24.0,
                            density=0.4, radius=1.2)],
            "sand": [Layer("desert/plant", {"dry_grass": 2, "sagebrush": 1, "tumbleweed": 1}, spacing=12.0,
                           density=0.3, radius=0.5),
                     Layer("desert/cactus", {"saguaro": 2, "barrel": 1}, spacing=26.0, density=0.4, radius=0.6)],
            "rock": [Layer("desert/rock", {"boulder": 1, "red_boulder": 2, "slab": 1}, spacing=14.0, density=0.5,
                           radius=1.2)],
            "river": [Layer("desert/tree", {"date_palm": 2, "fan_palm": 1}, spacing=12.0, density=0.5, radius=1.0)],
        }
    trees = {"temperate": {"oak": 3, "birch": 2, "maple": 2, "pine": 1}, "autumn": {"oak": 3, "maple": 3, "birch": 2},
             "highlands": {"pine": 3, "spruce": 2, "birch": 1}, "coast": {"oak": 2, "pine": 2, "birch": 1},
             "arctic": {"pine": 2, "spruce": 3}, "swamp": {"willow": 3, "dead": 1, "oak": 1}}[r.style]
    out = {
        "forest": [Layer("forest/tree", trees, spacing=7.0, density=0.9, radius=0.9, cluster=0.2, params=sea),
                   Layer("forest/bush", spacing=6.0, density=0.35, radius=0.6, params=sea),
                   Layer("forest/debris", {"fallen_log": 1, "stump": 2, "mossy_stump": 1}, spacing=18.0,
                         density=0.3, radius=0.8)],
        "grass": [Layer("forest/tree", trees, spacing=26.0, density=0.35, radius=1.0, cluster=0.6, params=sea),
                  Layer("forest/bush", spacing=16.0, density=0.3, radius=0.6, params=sea),
                  Layer("forest/rock", {"boulder": 2, "mossy": 1}, spacing=40.0, density=0.3, radius=1.0,
                        params=sea)],
        "rock": [Layer("forest/rock", {"boulder": 2, "outcrop": 1, "slab": 1}, spacing=12.0, density=0.5,
                       radius=1.3, params=sea)],
        "snow": [Layer("forest/tree", {"spruce": 2, "pine": 1}, spacing=30.0, density=0.25, radius=0.9,
                       params={"season": "winter"})],
        "marsh": [Layer("forest/plant", {"reeds": 3, "grass": 1}, spacing=5.0, density=0.5, radius=0.4),
                  Layer("forest/tree", {"willow": 2, "dead": 1}, spacing=20.0, density=0.4, radius=1.0, params=sea)],
        "shore": [Layer("forest/rock", {"pebbles": 2, "boulder": 1}, spacing=20.0, density=0.3, radius=0.8,
                        params=sea)],
    }
    if r.style == "arctic":
        out["grass"] = [Layer("forest/rock", {"boulder": 2, "slab": 1}, spacing=26.0, density=0.4, radius=1.0,
                              params=sea),
                        Layer("forest/tree", trees, spacing=40.0, density=0.2, radius=1.0, params=sea)]
    return out


def _alien_layers(flora):
    """Scatter layers of the other-world styles: landing-kit rocks and plants."""
    from .scatter import Layer

    def rocks(v, spacing, density=0.45, radius=1.6, tone=""):
        return Layer("landing/formation", v, spacing=spacing, density=density, radius=radius, params={"tone": tone})

    def plants(v, spacing, density=0.5, radius=0.8, cluster=0.3):
        return Layer("landing/flora", v, spacing=spacing, density=density, radius=radius, cluster=cluster)
    if flora == "barren":
        return {"grass": [rocks({"boulder": 3, "outcrop": 1}, 24.0, 0.4)],
                "rock": [rocks({"outcrop": 2, "boulder": 1}, 14.0, 0.5, 2.5)]}
    if flora == "rust":
        return {"sand": [rocks({"boulder": 1}, 28.0, 0.35, 1.5, "red")],
                "scrub": [rocks({"boulder": 2, "hoodoo": 1}, 22.0, 0.4, 1.8, "red")],
                "rock": [rocks({"hoodoo": 2, "outcrop": 1}, 16.0, 0.5, 2.0, "red")]}
    if flora == "volcanic":
        return {"grass": [rocks({"boulder": 3, "basalt_column": 1, "vent": 0.3}, 20.0, 0.4, 2.0, "dark")],
                "forest": [rocks({"basalt_column": 2, "vent": 1, "boulder": 2}, 16.0, 0.45, 2.5, "dark")],
                "rock": [rocks({"basalt_column": 2, "outcrop": 1}, 14.0, 0.5, 2.5, "dark")],
                "shore": [rocks({"vent": 1, "boulder": 2}, 30.0, 0.4, 4.0, "dark")]}
    if flora == "toxic":
        return {"forest": [plants({"bulb": 3, "tendril": 2, "glowcap": 2, "fan": 2}, 6.0, 0.8, 0.9, 0.2),
                           plants({"spire": 1}, 20.0, 0.4, 1.0, 0.0)],
                "grass": [plants({"fan": 2, "spire": 1, "glowcap": 1}, 18.0, 0.4)],
                "marsh": [plants({"tendril": 2, "bulb": 1}, 7.0, 0.5, 0.6)],
                "rock": [rocks({"boulder": 2, "outcrop": 1}, 16.0, 0.4, 2.0, "dark")]}
    if flora == "crystal":
        return {"forest": [rocks({"crystal_cluster": 3, "crystal_spire": 1}, 9.0, 0.7, 1.8, "dark")],
                "grass": [rocks({"crystal_cluster": 1, "boulder": 2}, 26.0, 0.35, 1.6, "dark")],
                "rock": [rocks({"crystal_spire": 1, "outcrop": 2}, 16.0, 0.5, 2.0, "dark")]}
    if flora == "frozen":
        return {"grass": [rocks({"ice_spike": 1, "boulder": 2}, 26.0, 0.35, 1.6, "ice")],
                "forest": [rocks({"ice_spike": 3, "boulder": 1}, 10.0, 0.7, 1.6, "ice")],
                "rock": [rocks({"outcrop": 2, "boulder": 1}, 16.0, 0.5, 2.0, "grey")]}
    if flora == "prehistoric":  # procibattle.kits.prehistoric: ferns, cycads, tree ferns, rocks, ores, nests, bones
        def pre(kind, v, spacing, density=0.5, radius=0.8, cluster=0.3):
            return Layer(f"prehistoric/{kind}", v, spacing=spacing, density=density, radius=radius, cluster=cluster)
        trees = {"tree_fern": 3, "conifer": 1, "scale_tree": 1, "cycad": 1}
        under = {"fern": 4, "giant_leaf": 2, "horsetail": 1, "moss_mound": 1}
        return {"forest": [pre("plant", trees, 8.0, 0.85, 1.0, 0.2), pre("plant", under, 4.0, 0.6, 0.6, 0.3),
                           pre("rock", {"boulder": 2, "outcrop": 1}, 40.0, 0.3, 2.0, 0.0),
                           pre("fossil", None, 110.0, 0.3, 1.5, 0.0), pre("nest", None, 90.0, 0.3, 1.2, 0.0)],
                "grass": [pre("plant", {"cycad": 2, "fern": 3, "horsetail": 1, "tree_fern": 1}, 12.0, 0.5, 0.8, 0.5),
                          pre("rock", {"boulder": 2, "outcrop": 1, "slab": 1}, 40.0, 0.3, 2.0, 0.0),
                          pre("nest", None, 80.0, 0.3, 1.2, 0.0), pre("fossil", None, 120.0, 0.3, 1.5, 0.0),
                          pre("mineral", None, 90.0, 0.3, 1.5, 0.0)],
                "scrub": [pre("plant", {"cycad": 2, "fern": 1}, 14.0, 0.45, 0.8, 0.4),
                          pre("rock", {"boulder": 1, "scree": 1}, 30.0, 0.35, 1.8, 0.0)],
                "marsh": [pre("plant", {"horsetail": 3, "giant_leaf": 1, "fern": 1}, 5.0, 0.55, 0.6, 0.3)],
                "shore": [pre("plant", {"horsetail": 1, "fern": 1}, 16.0, 0.3, 0.6, 0.3)],
                "sand": [pre("fossil", None, 60.0, 0.3, 1.5, 0.0), pre("rock", {"scree": 1}, 40.0, 0.3, 1.5, 0.0)],
                "rock": [pre("rock", {"outcrop": 2, "spire": 1, "scree": 1, "boulder": 1}, 14.0, 0.5, 2.0, 0.0),
                         pre("mineral", None, 35.0, 0.4, 1.5, 0.0)]}
    if flora == "horror":  # procibattle.kits.horror: eye stalks, tendrils, vein trees, pods, pillars, husks
        def hor(kind, v, spacing, density=0.5, radius=0.8, cluster=0.3):
            return Layer(f"horror/{kind}", v, spacing=spacing, density=density, radius=radius, cluster=cluster)
        return {"forest": [hor("plant", {"vein_tree": 3, "spore_stalk": 2}, 8.0, 0.8, 1.0, 0.25),
                           hor("plant", {"eye_stalk": 2, "tendril_bush": 3, "pod_cluster": 1, "maw_bloom": 1}, 4.0,
                               0.55, 0.6, 0.3),
                           hor("rock", {"ribbed_pillar": 1, "bone_spire": 1}, 45.0, 0.3, 1.5, 0.0),
                           hor("rock", {"egg_cluster": 1}, 70.0, 0.3, 1.5, 0.0)],
                "grass": [hor("plant", {"eye_stalk": 2, "tendril_bush": 2, "flesh_mound": 1, "spore_stalk": 1},
                              12.0, 0.5, 0.8, 0.5),
                          hor("rock", {"boulder": 2, "bone_spire": 1, "monolith": 1}, 40.0, 0.3, 2.0, 0.0),
                          hor("rock", {"husk": 1}, 150.0, 0.3, 4.0, 0.0)],
                "scrub": [hor("plant", {"tendril_bush": 2, "maw_bloom": 1}, 12.0, 0.45, 0.7, 0.4),
                          hor("rock", {"boulder": 1, "egg_cluster": 1}, 30.0, 0.35, 1.8, 0.0)],
                "marsh": [hor("plant", {"tendril_bush": 3, "pod_cluster": 2, "flesh_mound": 1}, 5.0, 0.55, 0.6, 0.3)],
                "shore": [hor("plant", {"tendril_bush": 1, "pod_cluster": 1}, 16.0, 0.3, 0.6, 0.3)],
                "sand": [hor("rock", {"bone_spire": 1, "boulder": 1}, 40.0, 0.3, 1.5, 0.0)],
                "rock": [hor("rock", {"ribbed_pillar": 1, "monolith": 1, "boulder": 2}, 14.0, 0.5, 2.0, 0.0)]}
    if flora == "cybernetic":  # procibattle.kits.cybernetic: wire trees, masts, lamp pods, scrap, slag, ruins
        def cyb(kind, v, spacing, density=0.5, radius=0.8, cluster=0.3):
            return Layer(f"cybernetic/{kind}", v, spacing=spacing, density=density, radius=radius, cluster=cluster)
        return {"forest": [cyb("plant", {"wire_tree": 3, "graft_tree": 2, "antenna_mast": 1}, 8.0, 0.8, 1.0, 0.25),
                           cyb("plant", {"cable_bush": 3, "lamp_pod": 2, "coil_fern": 2}, 4.0, 0.55, 0.6, 0.3),
                           cyb("rock", {"server_stack": 1, "pipe_ruin": 1}, 45.0, 0.3, 1.5, 0.0)],
                "grass": [cyb("plant", {"cable_bush": 2, "coil_fern": 2, "lamp_pod": 1, "antenna_mast": 1},
                              12.0, 0.5, 0.8, 0.5),
                          cyb("rock", {"scrap_heap": 2, "slag": 1, "pipe_ruin": 1}, 40.0, 0.3, 2.0, 0.0),
                          cyb("rock", {"pylon": 1, "cooling_tower": 1}, 160.0, 0.3, 8.0, 0.0)],
                "scrub": [cyb("plant", {"cable_bush": 2, "coil_fern": 1}, 12.0, 0.45, 0.7, 0.4),
                          cyb("rock", {"scrap_heap": 1, "slag": 2}, 30.0, 0.35, 1.8, 0.0)],
                "marsh": [cyb("plant", {"lamp_pod": 2, "cable_bush": 2}, 6.0, 0.55, 0.6, 0.3)],
                "shore": [cyb("rock", {"slag": 1, "pipe_ruin": 1}, 20.0, 0.3, 1.0, 0.0)],
                "sand": [cyb("rock", {"scrap_heap": 1, "slag": 1}, 40.0, 0.3, 1.5, 0.0)],
                "rock": [cyb("rock", {"slag": 2, "server_stack": 1, "pylon": 1}, 16.0, 0.5, 2.0, 0.0)]}
    if flora == "robotic":  # procibattle.kits.robotic: solar trees, beacons, crystals, spires, wrecks, domes
        def rob(kind, v, spacing, density=0.5, radius=0.8, cluster=0.3):
            return Layer(f"robotic/{kind}", v, spacing=spacing, density=density, radius=radius, cluster=cluster)
        return {"forest": [rob("plant", {"solar_tree": 3, "dish_flower": 1}, 8.0, 0.8, 1.0, 0.25),
                           rob("plant", {"fiber_grass": 3, "crystal_array": 1, "conduit": 1}, 4.0, 0.55, 0.6, 0.3),
                           rob("rock", {"data_spire": 1, "panel_slab": 1}, 45.0, 0.3, 1.5, 0.0)],
                "grass": [rob("plant", {"fiber_grass": 3, "beacon": 1, "dish_flower": 1, "conduit": 1},
                              12.0, 0.5, 0.8, 0.5),
                          rob("rock", {"panel_slab": 2, "walker_wreck": 1, "data_spire": 1}, 40.0, 0.3, 2.0, 0.0),
                          rob("rock", {"factory_shell": 1, "dome": 1, "rail": 1}, 150.0, 0.3, 8.0, 0.0)],
                "scrub": [rob("plant", {"fiber_grass": 2, "crystal_array": 1}, 12.0, 0.45, 0.7, 0.4),
                          rob("rock", {"panel_slab": 1, "walker_wreck": 1}, 30.0, 0.35, 1.8, 0.0)],
                "marsh": [rob("plant", {"crystal_array": 2, "fiber_grass": 2}, 6.0, 0.5, 0.6, 0.3)],
                "shore": [rob("plant", {"beacon": 1}, 25.0, 0.3, 0.6, 0.0)],
                "sand": [rob("plant", {"crystal_array": 1}, 30.0, 0.3, 1.0, 0.3)],
                "rock": [rob("rock", {"data_spire": 2, "panel_slab": 1}, 16.0, 0.5, 2.0, 0.0)]}
    if flora == "humanoid":  # procibattle.kits.humanoid: parasol and spiral trees, reeds, blooms; stones, statues
        def hum(kind, v, spacing, density=0.5, radius=0.8, cluster=0.3):
            return Layer(f"humanoid/{kind}", v, spacing=spacing, density=density, radius=radius, cluster=cluster)
        return {"forest": [hum("plant", {"parasol_tree": 3, "spiral_tree": 2}, 8.0, 0.8, 1.2, 0.25),
                           hum("plant", {"fan_fern": 3, "puffball": 1, "bloom_shrub": 1}, 4.0, 0.55, 0.6, 0.3),
                           hum("rock", {"standing_stone": 1, "balanced_stones": 1}, 50.0, 0.3, 1.5, 0.0)],
                "grass": [hum("plant", {"bloom_shrub": 3, "fan_fern": 2, "parasol_tree": 1, "puffball": 1},
                              12.0, 0.5, 0.8, 0.5),
                          hum("rock", {"standing_stone": 2, "balanced_stones": 1, "monolith": 1}, 45.0, 0.3, 2.0, 0.0),
                          hum("rock", {"stone_arch": 1, "statue": 1, "toppled_head": 1}, 160.0, 0.3, 6.0, 0.0)],
                "scrub": [hum("plant", {"fan_fern": 2, "bloom_shrub": 1}, 12.0, 0.45, 0.7, 0.4),
                          hum("rock", {"balanced_stones": 2, "standing_stone": 1}, 30.0, 0.35, 1.8, 0.0)],
                "marsh": [hum("plant", {"lantern_reed": 3, "fan_fern": 1}, 5.0, 0.6, 0.6, 0.4)],
                "shore": [hum("plant", {"lantern_reed": 1}, 18.0, 0.35, 0.6, 0.3)],
                "sand": [hum("rock", {"balanced_stones": 1}, 35.0, 0.3, 1.0, 0.0)],
                "rock": [hum("rock", {"balanced_stones": 2, "standing_stone": 1, "monolith": 1}, 16.0, 0.5, 2.0, 0.0)]}
    if flora == "dust":
        return {"sand": [rocks({"boulder": 1}, 30.0, 0.3, 1.5, "pale")],
                "scrub": [rocks({"boulder": 2, "hoodoo": 1}, 22.0, 0.4, 1.8, "pale")],
                "rock": [rocks({"hoodoo": 2, "outcrop": 1}, 16.0, 0.5, 2.0, "pale")]}
    raise ValueError(f"unknown flora {flora!r}")


def _nature(r, ci, cj):
    from . import scatter
    layers = _layers(r)
    x0, z0 = r.cell_xz(ci * CHUNK, cj * CHUNK, centre=False)
    span = CHUNK * CELL
    sub = r.types[cj * CHUNK:(cj + 1) * CHUNK, ci * CHUNK:(ci + 1) * CHUNK]
    out = []
    for kind, ls in layers.items():
        if not (sub == T[kind]).any():
            continue
        wx, wz = r.world(x0, z0)
        pl = scatter.plan(ls, size=span, seed=f"{r.seed}-{r.style}-{int(wx)}-{int(wz)}-{kind}")
        for p in pl:
            x, z = p["pos"][0] + x0 + span / 2, p["pos"][1] + z0 + span / 2
            i, j = r.cell_of(x, z)
            if not r.inside(i, j) or r.types[j, i] != T[kind]:
                continue
            y = r.height_at(x, z)
            w = r.water[j, i]
            if not np.isnan(w) and y < w and kind != "marsh":
                continue
            q = {"asset": p["asset"], "variant": p["variant"], "seed": p["seed"], "params": p["params"],
                 "pos": [round(x, 3), round(y, 3), round(z, 3)], "rot": [0.0, p["turn"], 0.0],
                 "role": "nature", "nature": True, "chunk": [ci, cj]}
            out.append(q)
    return out


# --------------------------------------------------------------------------- chunk ground

def chunk_ground(r, ci, cj, sub=SUB):
    """The ground of one chunk as a Model in the wilds atlas: a 2 m grid (sub
    vertices per cell) following height_at, each quad in its cell's ground
    material, water at each cell's water level, and piers under bridges."""
    from .mesh import Mesh, Model, box, rot_y, translate, matmul, uv_density
    n = CHUNK * sub
    step = CELL / sub
    x0, z0 = r.cell_xz(ci * CHUNK, cj * CHUNK, centre=False)
    xs = x0 + np.arange(n + 1) * step
    zs = z0 + np.arange(n + 1) * step
    X, Z = np.meshgrid(xs, zs)
    H = r.height_at(X, Z)
    m = Model(f"ground_{ci}_{cj}", {"atlas": "wilds", "kind": "terrain", "chunk": [ci, cj]})
    mesh = Mesh()
    water = Mesh()
    pal = r.spec["palette"]
    wet = LIQUIDS.get(r.spec.get("liquid", "water"), "water")
    wx, wz = r.world(X, Z)
    wobble = fbm(wx, wz, 9.0, r.seed + 77, 2)
    tracks = _track_mask(r, X, Z)
    WL = _water_surface(r, X, Z)
    with uv_density(4.0):
        for b in range(n):
            for a in range(n):
                cx, cz = (xs[a] + xs[a + 1]) / 2, (zs[b] + zs[b + 1]) / 2
                # ragged borders between ground types: sample the cell a little off the centre
                k = wobble[b, a] - 0.5
                i, j = r.cell_of(cx + k * 5.0, cz - k * 5.0)
                i, j = min(max(i, 0), r.size - 1), min(max(j, 0), r.size - 1)
                ty = TYPES[r.types[j, i]]
                if ty in ("road", "street", "track", "field"):
                    i, j = r.cell_of(cx, cz)
                    ty = TYPES[r.types[j, i]]
                if ty == "track":
                    ty = "track" if tracks[b, a] else _under(r, i, j)
                elif ty in ("road", "street"):
                    ty = "street"
                mat = ground_material(pal, r.era, ty)
                pts = [(xs[a], H[b, a], zs[b]), (xs[a], H[b + 1, a], zs[b + 1]),
                       (xs[a + 1], H[b + 1, a + 1], zs[b + 1]), (xs[a + 1], H[b, a + 1], zs[b])]
                mesh.poly(pts[:3], mat, outward=(0.0, -1e6, 0.0))
                mesh.poly([pts[0], pts[2], pts[3]], mat, outward=(0.0, -1e6, 0.0))
                ii, jj = r.cell_of(cx, cz)
                if _water_level(r, ii, jj) is not None:
                    lv = [WL[b, a], WL[b + 1, a], WL[b + 1, a + 1], WL[b, a + 1]]
                    if min(p[1] - w for p, w in zip(pts, lv)) < 0:
                        wp = [(p[0], w, p[2]) for p, w in zip(pts, lv)]
                        water.poly(wp[:3], wet, outward=(0.0, -1e6, 0.0))
                        water.poly([wp[0], wp[2], wp[3]], wet, outward=(0.0, -1e6, 0.0))
    m.add("ground", mesh)
    if water.tris:
        m.add("water", water)
    piers = Mesh()
    for (x, y, z, turn) in getattr(r, "bridge_piers", []):
        if not (x0 <= x < x0 + CHUNK * CELL and z0 <= z < z0 + CHUNK * CELL):
            continue
        bed = r.height_at(x, z) - 1.0
        for off in (-3.2, 3.2):
            px, pz = (x + off * math.cos(turn), z - off * math.sin(turn))
            piers.merge(box(1.0, y - bed, 6.0, "stone"), matmul(translate(px, (y + bed) / 2 - 0.05, pz), rot_y(turn)))
    if piers.tris:
        m.add("piers", piers)
    return m


def _water_surface(r, x, z):
    """The water level at points, interpolated between cell centres (wet cells
    spread into their dry neighbours first, so it is defined along the banks)."""
    if getattr(r, "_wfill", None) is None:
        w = r.water.copy()
        for _ in range(3):
            p = np.pad(w, 1, constant_values=np.nan)
            stack = np.stack([p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]])
            with np.errstate(all="ignore"):
                fill = np.nanmax(np.where(np.isnan(stack), -np.inf, stack), axis=0)
            w = np.where(np.isnan(w) & np.isfinite(fill), fill, w)
        r._wfill = np.where(np.isnan(w), -1e3, w)
    g = r._wfill
    n = r.size
    gx = np.clip((x + r.half) / CELL - 0.5, 0.0, n - 1 - 1e-9)
    gz = np.clip((z + r.half) / CELL - 0.5, 0.0, n - 1 - 1e-9)
    i, j = gx.astype(int), gz.astype(int)
    fx, fz = gx - i, gz - j
    out = ((g[j, i] * (1 - fx) + g[j, np.minimum(i + 1, n - 1)] * fx) * (1 - fz)
           + (g[np.minimum(j + 1, n - 1), i] * (1 - fx) + g[np.minimum(j + 1, n - 1), np.minimum(i + 1, n - 1)] * fx)
           * fz)
    return out


def _under(r, i, j):
    """The natural ground type round a track cell."""
    for d in DIRS.values():
        a, b = i + d[0], j + d[1]
        if r.inside(a, b) and TYPES[r.types[b, a]] not in ("track", "road", "street", "field", "lot", "site"):
            return TYPES[r.types[b, a]]
    return "grass"


def _water_level(r, i, j):
    if not r.inside(i, j):
        return None
    if not np.isnan(r.water[j, i]):
        return float(r.water[j, i])
    if r.tiled[j, i]:
        return None
    best = None
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            a, b = i + di, j + dj
            if r.inside(a, b) and not np.isnan(r.water[b, a]):
                w = float(r.water[b, a])
                best = w if best is None else max(best, w)
    return best


def _track_mask(r, X, Z):
    """Points within 2.2 m of a track's centre line."""
    out = np.zeros(X.shape[0] - 1 if X.ndim else 0, bool)
    cx = (X[:-1, :-1] + X[1:, 1:]) / 2
    cz = (Z[:-1, :-1] + Z[1:, 1:]) / 2
    out = np.zeros(cx.shape, bool)
    i = np.clip(np.floor((cx + r.half) / CELL).astype(int), 0, r.size - 1)
    j = np.clip(np.floor((cz + r.half) / CELL).astype(int), 0, r.size - 1)
    for (a, b) in set(zip(i.ravel().tolist(), j.ravel().tolist())):
        info = r.roads.get((a, b))
        if not info or info["kind"] != "track":
            continue
        mx, mz = r.cell_xz(a, b)
        sel = (i == a) & (j == b)
        px, pz = cx[sel], cz[sel]
        d = np.full(px.shape, 1e9)
        links = info["links"] or set("n")
        for dname in links:
            ex, ez = mx + DIRS[dname][0] * CELL / 2, mz + DIRS[dname][1] * CELL / 2
            vx, vz = ex - mx, ez - mz
            t = np.clip(((px - mx) * vx + (pz - mz) * vz) / (vx * vx + vz * vz), 0, 1)
            d = np.minimum(d, np.hypot(px - mx - t * vx, pz - mz - t * vz))
        out[sel] = d < 2.2
    return out


# --------------------------------------------------------------------------- the map

def map_image(r, px=4, labels=True, buildings=True):
    """An illustrated map: ground types with hill shading, water, roads and
    streets, every building's outline, settlement names."""
    n = r.size
    cols = np.array([COLOURS[t] for t in TYPES], float)
    if r.spec.get("flora"):  # other worlds: the ground's own colours, and the liquid's
        from .atlas import layout
        wc = layout("wilds").colours
        for k, t in enumerate(TYPES):
            if t not in BUILT:
                cols[k] = wc[ground_material(r.spec["palette"], r.era, t)]
        liquid = r.spec.get("liquid")
        if liquid:
            cols[T["water"]] = cols[T["river"]] = wc[LIQUIDS[liquid]]
    img = cols[r.types]
    shade = np.ones((n, n))
    gz, gx = np.gradient(r.cell_h, CELL)
    shade = np.clip(1.0 + (-gx * 0.7 - gz * 0.5) * 1.6, 0.65, 1.3)
    nat = ~np.isin(r.types, list(BUILT))
    img[nat] *= shade[nat][:, None]
    img = np.repeat(np.repeat(img, px, 0), px, 1)
    # roads as lines along their links, over the cell colour
    S = n * px

    def line(x0, z0, x1, z1, colour, width):
        steps = int(max(abs(x1 - x0), abs(z1 - z0)) * 2) + 1
        for t in np.linspace(0, 1, steps):
            x, z = x0 + (x1 - x0) * t, z0 + (z1 - z0) * t
            a0, b0 = int(x - width / 2), int(z - width / 2)
            img[max(0, b0):max(0, b0 + width), max(0, a0):max(0, a0 + width)] = colour

    for c, info in r.roads.items():
        i, j = c
        if info["kind"] == "street":
            continue
        under = np.array(COLOURS[_under(r, i, j)], float) * 0.95
        img[j * px:(j + 1) * px, i * px:(i + 1) * px] = under
    for c, info in r.roads.items():
        i, j = c
        colour = {"road": (236, 214, 120), "street": (250, 250, 246), "track": (150, 112, 70)}[info["kind"]]
        width = {"road": max(2, px // 2 + 1), "street": max(2, px // 2), "track": max(1, px // 3)}[info["kind"]]
        mx, mz = (i + 0.5) * px, (j + 0.5) * px
        for d in info["links"] or {"n"}:
            line(mx, mz, mx + DIRS[d][0] * px / 2, mz + DIRS[d][1] * px / 2, colour, width)
    for c in r.bridges:
        i, j = c
        img[j * px:(j + 1) * px, i * px:(i + 1) * px] = (120, 110, 100)
        mx, mz = (i + 0.5) * px, (j + 0.5) * px
        for d in r.roads[c]["links"]:
            line(mx, mz, mx + DIRS[d][0] * px / 2, mz + DIRS[d][1] * px / 2, (236, 214, 120), max(2, px // 2))
    if buildings:
        scale = px / CELL
        for s in r.settlements:
            for p in s.landmarks + s.lots:
                ex = p.get("extent")
                if not ex:
                    continue
                a0 = int((ex[0] + r.half) * scale)
                b0 = int((ex[1] + r.half) * scale)
                a1 = max(a0 + 1, int(math.ceil((ex[2] + r.half) * scale)))
                b1 = max(b0 + 1, int(math.ceil((ex[3] + r.half) * scale)))
                colour = (150, 70, 56) if p["role"] == "landmark" else (96, 84, 80)
                if p["role"] == "landmark":
                    img[max(0, b0):b1, max(0, a0):a1] = img[max(0, b0):b1, max(0, a0):a1] * 0.55 + \
                        np.array(colour) * 0.45
                    continue
                img[max(0, b0):b1, max(0, a0):a1] = colour
    img = np.clip(img, 0, 255).astype(np.uint8)
    if labels:
        from . import ui
        for s in r.settlements:
            if s.kind == "farm":
                continue
            scale_ = 3 if s.kind == "city" else 2 if s.kind == "town" else 1
            t = ui.text(s.name, scale=max(1, scale_ * px // 4))
            h, w = t.shape[:2]
            cx = int((s.centre[0] + 0.5) * px - w / 2)
            cy = int(s.rect[1] * px - h - 2)
            if cy < 0:
                cy = int(s.rect[3] * px + 2)
            cx = min(max(cx, 0), S - w)
            cy = min(max(cy, 0), S - h)
            a = t[..., 3:4].astype(float) / 255
            region_ = img[cy:cy + h, cx:cx + w].astype(float)
            img[cy:cy + h, cx:cx + w] = (region_ * (1 - a) + t[..., :3] * a).astype(np.uint8)
    return img


# --------------------------------------------------------------------------- writing

def write(r, out, chunks=None, engine="gltf", tile=128, style="textured", nature=True):
    """Write a region folder: region.json (settlements, roads, landmarks, the
    type grid), map.png, heightmap16.png (with its range in region.json),
    instances.json (every placed asset, by chunk) and, for the chunks asked
    for ("all", or a list of (ci, cj)), chunks/<ci>_<cj>.glb (the ground,
    wilds atlas embedded) and assets/<asset>__<variant>__<seed>.glb for every
    asset those chunks place. engine="godot" adds region.tscn (the chosen
    chunks and their assets, instanced) and region.gd."""
    from . import gltf, pngio, registry, texgen
    os.makedirs(out, exist_ok=True)
    data = r.data()
    with open(os.path.join(out, "region.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))
    pngio.write_png(os.path.join(out, "map.png"), r.map_image())
    lo, hi = data["height_range"]
    pngio.write_png16(os.path.join(out, "heightmap16.png"), (r.heights - lo) / max(hi - lo, 1e-6) * 65535)
    n = r.size // CHUNK
    if chunks == "all":
        chunks = [(ci, cj) for cj in range(n) for ci in range(n)]
    chunks = [tuple(c) for c in (chunks or [])]
    by_chunk = {}
    for p in r.instances(nature=nature):
        by_chunk.setdefault(f"{p['chunk'][0]}_{p['chunk'][1]}", []).append(_clean(p))
    with open(os.path.join(out, "instances.json"), "w") as f:
        json.dump({"format": "procibattle.region-instances/1", "chunks": by_chunk}, f, separators=(",", ":"))
    written = {}
    if chunks:
        os.makedirs(os.path.join(out, "chunks"), exist_ok=True)
        os.makedirs(os.path.join(out, "assets"), exist_ok=True)
        wilds = pngio.encode_png(texgen.atlas_image(tile=tile, layout="wilds", style=style))
        atlases = {}
        for ci, cj in chunks:
            c = r.chunk(ci, cj)
            gltf.export(c["ground"], os.path.join(out, "chunks", f"{ci}_{cj}.glb"), wilds)
            for p in c["instances"]:
                if not nature and p.get("nature"):
                    continue
                key = asset_file(p)
                if key in written:
                    continue
                m = registry.build(p["asset"], p["variant"], p["seed"], **p.get("params", {}))
                lay = m.meta.get("atlas", "rts")
                if lay not in atlases:
                    atlases[lay] = pngio.encode_png(texgen.atlas_image(tile=tile, layout=lay, style=style))
                gltf.export(m, os.path.join(out, "assets", key), atlases[lay])
                written[key] = True
    if engine == "godot":
        with open(os.path.join(out, "region.tscn"), "w") as f:
            f.write(godot_scene(r, chunks, nature))
        with open(os.path.join(out, "region.gd"), "w") as f:
            f.write(GODOT_SCRIPT)
    with open(os.path.join(out, "README.txt"), "w") as f:
        f.write(_readme(r, chunks, engine))
    return data


def asset_file(p):
    params = p.get("params") or {}
    extra = "".join(f"__{k}-{v}" for k, v in sorted(params.items()))
    return f"{p['asset'].replace('/', '-')}__{p['variant']}__{p['seed']}{extra}.glb"


def _clean(p):
    q = {k: p[k] for k in ("asset", "variant", "seed", "pos", "rot", "role") if k in p}
    if p.get("params"):
        q["params"] = p["params"]
    if p.get("extent"):
        q["extent"] = p["extent"]
    q["file"] = asset_file(p)
    return q


def godot_scene(r, chunks, nature=True):
    """A Godot scene instancing the chosen chunks' ground and assets."""
    from .mesh import euler
    res, nodes = [], []
    ids = {}

    def ext(path):
        if path not in ids:
            ids[path] = len(ids) + 1
            res.append(f'[ext_resource type="PackedScene" path="res://{path}" id="{ids[path]}"]')
        return ids[path]

    count = 0
    for ci, cj in chunks:
        c = r.chunk(ci, cj, ground=False)
        k = ext(f"chunks/{ci}_{cj}.glb")
        nodes.append(f'[node name="ground_{ci}_{cj}" parent="." instance=ExtResource("{k}")]')
        for p in c["instances"]:
            if not nature and p.get("nature"):
                continue
            k = ext("assets/" + asset_file(p))
            m = euler(*p["rot"])
            x, y, z = p["pos"]
            basis = ", ".join(f"{m[a][b]:.5f}" for b in range(3) for a in range(3))
            count += 1
            nodes.append(f'[node name="i{count}" parent="." instance=ExtResource("{k}")]\n'
                         f'transform = Transform3D({basis}, {x:.3f}, {y:.3f}, {z:.3f})')
    head = f'[gd_scene load_steps={len(res) + 2} format=3]\n\n' + "\n".join(res) + \
        '\n\n[ext_resource type="Script" path="res://region.gd" id="script"]\n\n'
    return head + '[node name="Region" type="Node3D"]\nscript = ExtResource("script")\n\n' + "\n\n".join(nodes) + "\n"


GODOT_SCRIPT = '''extends Node3D
# The region's data (region.json) and its instances by chunk (instances.json).
# Chunks not in region.tscn can be streamed in: load chunks/<ci>_<cj>.glb and
# each instance's assets/<file> (export them with region.write(chunks=...)).

var data := {}
var instances := {}

func _ready() -> void:
	data = JSON.parse_string(FileAccess.get_file_as_string("res://region.json"))
	instances = JSON.parse_string(FileAccess.get_file_as_string("res://instances.json"))["chunks"]

func chunk_of(pos: Vector3) -> Vector2i:
	var half: float = data["size"] * data["cell_m"] / 2.0
	var c: float = data["chunk_cells"] * data["cell_m"]
	return Vector2i(int(floor((pos.x + half) / c)), int(floor((pos.z + half) / c)))

func settlements() -> Array:
	return data["settlements"]
'''


def _readme(r, chunks, engine):
    lines = [f"{r.name}: a {r.style} region, {r.era} era, seed {r.seed}, "
             f"{r.span / 1000:.2f} km square ({r.size} x {r.size} cells of {CELL:g} m, "
             f"{r.size // CHUNK} x {r.size // CHUNK} chunks of {CHUNK * CELL:g} m).", "",
             "region.json     settlements (name, kind, extent, level, landmarks), roads, exits, the type grid",
             "instances.json  every placed asset by chunk: asset, variant, seed, params, pos, rot (euler x, y, z",
             "                radians, applied x then y then z), and the .glb it is in assets/",
             "map.png         the illustrated map; heightmap16.png the ground (range in region.json)",
             "", "Settlements:"]
    for s in r.settlements:
        lm = ", ".join(f"{p['asset'].split('/')[1]} {p['variant']}" for p in s.landmarks)
        lines.append(f"  {s.name} ({s.kind}){': ' + lm if lm else ''}")
    if chunks:
        lines += ["", f"Chunks written: {len(chunks)} (chunks/*.glb, their assets in assets/)."]
    if engine == "godot":
        lines += ["", "Godot: open region.tscn; region.gd reads region.json and instances.json."]
    return "\n".join(lines) + "\n"
