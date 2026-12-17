"""Alien kit: the creatures of procibattle.alien as assets (the "alien"
atlas). A world's species are a theme and a world seed:

    m = registry.build("alien/species", "prehistoric", 7, index=3)      # world 7's fourth species
    m = registry.build("alien/archetype", "tyrant", 2)                  # a tyrant species of its own

Every model has the clips idle, walk, run, attack, hit and die; folk
(furrian races) also have them reared up on their hind legs (idle_up,
walk_up, run_up, attack_up, hit_up, die_up, rise, drop) and a `caste`
(worker, hunter, warrior, elder or chief; "auto" picks one by individual)
and an `era` (tribal, modern, scifi or space: see procibattle.civ).
meta has the species, its role and temperament, voice, walk and run speeds.
"""

from .. import alien, civ
from ..registry import Param, register

LAYOUT = alien.LAYOUT
SPECIES_PARAMS = {
    "index": Param(0, 0, 15, "which of the world's species (its roster: alien.roster(theme, world))"),
    "individual": Param(0, 0, 9999, "one animal of the species: a little bigger or smaller"),
    "caste": Param("auto", doc="folk only: how one is dressed and armed", choices=["auto"] + civ.CASTES),
    "era": Param("tribal", doc="folk only: how far they have come (procibattle.civ)", choices=civ.ERAS),
}
ARCHETYPE_PARAMS = {"caste": SPECIES_PARAMS["caste"], "era": SPECIES_PARAMS["era"]}
THEME_OF = {a: next(t for t, d in alien.THEMES.items() if a in d["archetypes"]) for a in alien.ARCHETYPES}


def _caste(caste):
    return None if caste in (None, "auto") else caste


def species(variant="prehistoric", seed=0, index=0, individual=0, caste="auto", era="tribal"):
    """Species `index` of world `seed` of theme `variant`."""
    return alien.build(alien.species(variant, seed, int(index), era), int(individual), _caste(caste))


def species_clips(variant, seed=0, **params):
    return alien.clips(species(variant, seed, **params))


def archetype(variant="tyrant", seed=0, caste="auto", era="tribal"):
    """A species of one archetype, its proportions and colours from the seed."""
    return alien.build(alien.make_species(THEME_OF[variant], variant, seed, era=era), 0, _caste(caste))


def archetype_clips(variant, seed=0, **params):
    return alien.clips(archetype(variant, seed, **params))


register("alien", "species", species, list(alien.THEMES), ("creature", "alien"), LAYOUT, clips=species_clips,
         doc="a world's wildlife by theme and world seed", params=SPECIES_PARAMS)
register("alien", "archetype", archetype, list(alien.ARCHETYPES), ("creature", "alien"), LAYOUT,
         clips=archetype_clips, params=ARCHETYPE_PARAMS,
         doc="every alien body shape: longnecks, tyrants, giant bugs, skywings, furrian folk...")
