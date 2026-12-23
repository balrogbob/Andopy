"""Thistlewick Saga: a top-down 2D role-playing game. Three heroes (a knight, a mage and a cleric) set out
from the market town of a generated land: towns with an inn, shops, a smith and a chapel behind their doors,
villagers with quests, roads through fields and forest, and old dungeons whose bosses trouble the countryside.

Everything is generated from the seed by procibattle (procibattle.jrpg makes the world and draws its
tiles, buildings and people as sprites; procibattle.battle runs the turn-based fights) and kept on disk,
so the first start takes a minute and later ones are quick. Change SEED for another world.

Arrow keys or WASD walk; space talks to whoever you face (or opens a chest). Or tap where to go: tap a
person to walk up and talk, tap a door to go in. Monsters jump out in the wilds: pick each hero's move
from the battle menu, and tap a foe to aim it. The Party button shows levels, skills and gear. Beat the
boss at the bottom of every dungeon to win. The game saves itself as you go; next time, Continue.
"""
from andopy_gui import jrpg2d

SEED = 3

game = jrpg2d.Game("Thistlewick Saga", view="topdown", seed=SEED, party=("knight", "mage", "cleric"),
                   towns=2, dungeons=2, floors=2, style="temperate", save=True,
                   intro="Three heroes, one road, and old trouble in the hills. Talk to the townsfolk.")
game.run()
