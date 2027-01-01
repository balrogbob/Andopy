---
name: andopy-maker
summary: Andopy's game maker (andopy_gui.maker): 3D, 2D RPG, space, space simulation, tower defence, racing, platform, card and board, titan, planes-and-boats, tactics, farming, submarine, fishing, railway, stealth, strategy, backrooms and VR climbing games as a folder with game.json (play mode, player, levels, things) and Python scripts that subclass maker.Prop, Npc, Enemy... Read before making one.
---
# The game maker: `andopy_gui.maker`

A maker game is a folder: `game.json` (what the game is) and `scripts/*.py` (behaviour). The editor is
`game_maker.py` in the examples (on a PC: `andopy maker FOLDER`); `maker.play(folder)` plays a game, and
the editor's Export writes a standalone folder whose `main.py` does just that. Don't write a game loop,
camera, HUD or level loader: the maker has them. Write scripts and edit `game.json`.

```python
from andopy_gui.maker import project
p = project.new("games/mine", preset="crypt")     # presets: crypt, village, skirmish, contact, frontier,
                                                  # whiteout, homestead, delve, works, claim, bramble,
                                                  # hollowstar, farhaul, starling, larkspur, thistledown, lanternhook,
                                                  # stonewake, tamarisk, kettleford, lowlight,
                                                  # rookery, cuttlewick, pennywort, marlwick,
                                                  # lostproperty, wintergate, tallow, thrumble, underhum
p = project.load("games/mine")
lv = p.levels[0]
p.add_entity(lv, "chest", (2, 0, 3), name="Old chest", gold=40, key="")
p.save()                                          # validates first (project.validate(data) lists problems)
```

Somebody new to it: "Make your first game" on the editor's first screen starts an empty game with a guide beside it
(`maker/guide.py`): a card with one step at a time (a place, foes, a try, a person and their words, a second level, a
title), which outlines what the step is about, notices when it's done and can do it for them. "Show me how" on the Game
tab starts one on any game. `project.data["editor"]["guide"]` is true while a new game's guide is still open.

Controls: every maker game offers touch or keyboard and mouse (`andopy_gui.controls`; the title screen,
the editor's "Play with" and the space HUD's Controls button switch it, saved for every game). With
keyboard and mouse the on-screen thumbs go; first and third person lock the mouse while playing (it looks;
left button attacks, right button or F uses; Esc frees it); the commander selects with the left button,
orders with the right and zooms with the wheel; in space the left button fires and the right uses.
`game.keys` is the view's `controls.Controls` (`keys.any(...)`, `keys.tap(...)`, `keys.mouse`).

Models from other programs: put a `.glb`, `.gltf`, `.fbx` or `.obj` in the game's `models` folder, then, in any model's asset
list ("..."), "Bring in a model". It becomes `models/<name>.py`, code that builds it and that you can edit, and the
asset `mine/<name>`. In code: `project.bring_model(p.folder, "robot.glb", height=1.8)` returns (asset id, report). Every
`models/*.py` with a `build()` is an asset when the game is loaded, ones written by hand too (see the andopy-procgen
skill); an exported game takes them along. What the player has made in the hub's workshop is under *From
the hub's workshop* there (`project.pieces()`, `project.bring_piece(p.folder, "blue mug")`). Clips called idle, walk, run, attack, hit and die are used by foes and people.

First person jumps (`JUMP`, C, or space with the mouse; A on a gamepad, where X uses), block worlds too. In a headset
the grips climb: whatever juts out of a level, its models, building or blocks, can be held on to. Nothing in a level
has to be marked for it.

First person in a headset: the player's weapons hang in holsters, with a fresh clip on the
belt; doors, and the doors and drawers of furniture (desks, dressers, cabinets, wardrobes), go with the hand that has
hold of them. A door that's locked stays shut to a hand too.

On the arm there's a display with health, what's to be done and a radar (space simulations and the Backrooms have one
too). A **menu on the wrist** is an option, for first and third person and space simulations: a text file `wrist.menu`
beside `game.json`, made under *Menu on the wrist* in the Game tab or written by hand (its lines are in the andopy-vr
skill). On a screen the same menu opens with Y (Backspace in a space simulation). Buttons do `save`, `bag`, `map`, `say WORDS`,
or any function of the scripts; `<- weapons`, `<- goals`, `<- keys`, or a script's function, fill pages; the values are
`gold`, `health`, `max_health`, `ammo`, `level` and `foes`, and any other name is one of `game.flags`:
```
Gold: {gold}
Bag:
    <- weapons
    Drink some ale -> drink ale
Lamp = lamp
Save the game -> save
```
```python
def drink(game, what): game.say(f"You drink the {what}.")      # in one of the scripts
```
A space simulation's: `save`, `open Pack` (or another page of its menu), `heal`, `say`; `goals` and `pack`; `money`,
`place`, `ship` and `goal`. A `cosmos_game.Voyage` of your own has it in `wrist_menu` (the text), with `wrist_does` and
`wrist_fills` for functions of its own. What's misspelt is among the script errors.

A gamepad plays every maker game too (`andopy_gui.gamepad`, see the andopy-gl skill), with no choice to make: the
left stick walks and the right one looks (first and third person), or the left stick moves a pointer
(commander, builder's 2D map, tower defence). A play mode's `pad` is its table of buttons ({button: (target,
label)}) and `pad_pointer` says whether the left stick is a pointer. In a script, name what to press with
`game.keys.prompt("f", "F")`, never a fixed key, so that it is right for whatever the player holds.

Achievements: `"awards"` in game.json (the Game tab's Achievements; every preset has some), in any play mode:
```python
p.data["awards"] = [{"id": "wolves", "title": "Shepherd", "about": "Drive off 10 wolves", "icon": "sword",
                     "when": "kill", "what": "wolf", "goal": 10, "secret": False}]
```
`when` is what brings it (`andopy_gui.awards.WHEN`): kill, boss, item, quest (objectives, missions, races won as
"first place"), level, battle, won, gold (held at once), stars (in all), flag (`what`: a key of `game.flags`), or
script: only `game.award("wolves")` gives it. `what` narrows it to one name, model variant or kind; "" is any.
`icon` is one of `procibattle.icons.ICONS`. The title screen lists them. They outlast the saved game; plays from
the editor announce them without keeping them.

Vibration: the runtimes shake the gamepad or phone for blows, shots, crashes and blasts. A script adds its own with
`game.rumble("explosion", 0.8)` (`andopy_gui.rumble.EFFECTS`).

The `contact` preset (First Contact, third person) is set on an alien world: its first level's
generator is `region/alien` (variant: the race, furrian, horror, cybernetic, robotic or humanoid; params
`era` tribal/modern/scifi/space, `world`, `size`), a chunk of that race's village built their way. Its
spots (`spot:temple:0`, `spot:trader:0`, `spot:resident:k`, `spot:guard:0`, also hall, market,
landmark, port) place the elder, trader and folk, whose models are `alien/species` refs
(`procibattle.alien.model_ref(sp, world, caste=...)`); the beasts are the world's hunters. To set it on
another world: `presets.contact(race="robotic", era="space", world=7)` gives the game.json dict. Its trader
(`props` race, era, people) talks like one of the race and sells their goods and weapons of their era.

The `lowlight` preset (Lowlight Deep, third person) is set in underwater bases: generator `walkable/seabase`, variants
outpost, research, mine, colony and derelict, param `hull` (white, orange, yellow or teal). Such a level has the sea
round it, `game.level.outside` (`andopy_gui.maker.seafloor`): the sea floor, weed, coral, a submarine at the dock and
shoals of fish, seen through the glass. Its spots are `spot:entrance:0`, `spot:hatch:k`, `spot:moon_pool:0`,
`spot:work:k` and `spot:beds:k`; the people are `characters/undersea`.

## Climate: snow, ice and the cold
Outdoor levels (regions, planet landing sites, sports grounds) have a climate (`game.climate`, from
`andopy_gui.maker.climate`; None indoors and in voxel worlds, which have `game.block_ice` instead):
- `environment["temp"]`: the air in C, or `"auto"`: a landing site's biome (an ice moon -16, a desert
  46, lava fields 58...), a region's style (arctic -12, frozen -20, desert 40, jungle 28...), colder in snow.
- `environment["surface"]` (`"auto"`: when below 3 C or wet; `"on"`, `"off"`): snow piles up and
  packs down, still water (triangles of a `water` material) freezes, rain freezes to glaze, warm lights
  melt it, all in native code (`andopy_surface`, see the andopy-surface guide). Cold levels start
  under old snow. Deep snow slows the player, foes and units; ice and glaze make them slide.
- Frozen water is walkable: ice from 5 cm thick holds anyone (`game.level.step_to(x, y, z)` and
  `can_stand`, `clear_line` know it, through `game.level.liquid`). Thinner ice cracks under the player
  and gives way after a moment: they drop into icy water (`game.level.swimming(pos)`), swim slowly, lose
  warmth fast and climb out onto the shore or thicker ice. Open water stops walkers at its edge.
  Foes and units route across frozen rivers and lakes too: `game.route` flow fields take in frozen
  water (`climate.water_cells`) and leave out open water, and are made again as the ice forms or thaws.
  Thin ice gives way under foes and units as well (`climate.foes_on_ice`): sooner under big ones, at
  once under tanks, and icy water below 15 C hurts them each second until they climb out.
- `environment["afar"]`: `True` in a first-person level, and players in a headset may choose to take things from afar:
  point, squeeze the grip, and it comes. (A space game has it in its rooms: `Voyage.takes_afar`, metres, or `None`; and
  `Voyage.takes_hold`: whether they may choose to touch and hold people and creatures.)
- `environment["touch"]`: `True` in a first-person level, and players in a headset may choose to touch people and
  creatures: a touch turns an npc round and wakes an enemy, a squeeze leads them along for a few seconds, small animals
  and enemies (up to 0.8 m high) are picked up and thrown, a quick squeeze is still USE. Children are never held. A
  script hears of it: `handled(self, what, by)`, `what` being `"touch"`, `"take"`, `"let"` or `"loose"`; `self.grip`
  isn't `None` while a hand has it (its `update` isn't called then).
- `environment["gravity"]`: `"none"` in a first-person level, and the player and what's loose drift: hands pull along by
  what they hold, the stick is little jets, JUMP kicks off from what's near.
- `environment["hazards"]` (`"auto"`: below 4 C or above 42 C): `player.warmth` (0..100) drains in the
  cold (more in wind and blizzards) and in great heat, and comes back under roofs, by warm lights
  (`light` entities and level lamps whose colour is warmer than blue) and in mild air; at 0 it costs
  health. A planet landing adds a suit worth 15 C. The HUD shows a warmth bar; blizzards white out
  the view and frost creeps in as warmth runs out.
- Scripts: `game.climate.temp` (change it), `game.climate.at(pos)` (`depth, grip, ice, glaze, water`),
  `game.climate.feels(pos)`, `game.climate.surface` (an `andopy_surface.Surface`), `player.warmth`.

The `whiteout` preset (Whiteout, third person) lands you on an ice moon in a blizzard: go from heater
(warm `light` entities) to heater to the relay beacon (`whiteout.py:Beacon`, which wants you warm).

## Loot weapons

`game.json`'s `loot` turns on procedural weapons (`procibattle.gear`): `{"on": true, "era": "auto",
"drop_chance": 0.25, "chest_chance": 0.6, "luck": 0.0, "start": null}`. Foes drop them (bosses always),
chests hold them, and generated merchants, smiths and hunters sell them. With `era` "auto" a level's
weapons follow its generator: crossbows and swords in a dungeon, smart guns in a megablock, an alien
village's own era. `start` is `{"role", "era", "rarity"}` for a weapon in hand from the start.

A weapon is a `gear.roll()` dict: role (pistol, smg, rifle, shotgun, sniper, launcher, melee), era,
rarity, stats (damage per pellet, rate, magazine, reload, spread, range, speed, crit, element), and a
legendary's effect. While the player holds one (`game.player.weapon`), its numbers replace
`player.attack`. FIRE shoots, R reloads, and B opens the bag (`game.player.bag`, six slots) to equip or
drop. First person shows it in hand (`fps/gear`). Elements burn, corrode, chill, arc or echo. Effects
are vampire, split, endless, homing, frenzy and nova. In scripts:

```python
from andopy_gui.maker import loot
from procibattle import gear
loot.take(game, gear.roll("shotgun", "western", level=5, rarity="epic", seed=3))   # into hand or bag
loot.equip(game, w)
loot.spawn(game, pos, gear.drop(level=4, seed=9, era="scifi"))                     # one on the ground
loot.make(game, "melee", "rare", seed=7)   # rolled for this game: the level's era and level
```

To place a weapon in a level, give a pickup a `weapon` prop: `{"role": "sniper", "rarity": "rare",
"seed": 11}` (optional `era`, default "auto", and `level`). It is rolled when the level starts. The editor
shows combos for it. Crypt Crawler places two, and Village Quest's captain hands over a blade by script.

## Work: mining, farming, husbandry, crafting

`andopy_gui.maker.activities` runs `procibattle.work` in a game (first and third person). The work kinds
are entities like the others (subclass `maker.Rock`, `Herb`, `Plot`, `Animal`, `Station` in scripts):
- `rock` (props `source`: a work.SOURCES rock such as boulder, coal_seam, copper_vein, iron_vein;
  `regrow` seconds, 0 for the source's own). USE mines it with a pickaxe, stroke by stroke. It cracks,
  breaks into ore and stone, and comes back later. Too high a level says what skill it needs.
- `herb` (props `source`: redleaf_patch, bluecap_patch...): USE picks it; it grows back.
- `plot` (props `crop`: what it takes, "" for any seed you carry; `planted`: sown at the start; `wet`:
  seconds it starts watered). Its model is `work/field` with params cells and rows. USE sows the nearest
  empty cell (needs a hoe and a seed), waters a dry plot (a watering can; rain waters it too), harvests
  the nearest ripe cell, or clears a wilted one. Crops grow only while the soil is wet and wilt after
  `work.CROP_WILT` dry seconds. A gourd regrows after picking.
- `animal` (props `animal`: dappled_cow, woolback_sheep, speckled_hen, tusked_hog, shaggy_goat; `wander`
  metres; `young`; `ready`: has produce at the start). It roams near home, grazes and calls. USE milks,
  shears or collects from it when it's ready (with the tool it needs), else feeds it (its feed from your
  pack). Once fed it's ready again after its `every` seconds.
- `station` (props `station`: smelter, anvil, mill, oven, churn, workbench, apothecary_bench...;
  `recipes`: only these, or [] for all; `lit`). USE opens its recipes. Make starts a job that takes the
  time and then takes the inputs and adds the outputs. The station plays its work clip meanwhile. A
  `healer_cot` heals you for a bandage instead.
- `npc` with props `trade` set to a profession (miner, blacksmith, farmer, rancher, apothecary,
  healer): USE opens their trade. Buy what they sell; sell them the kinds they buy.

The player has `game.player.skills` (`work.Skills`: mining, smithing, farming, husbandry, herbalism,
healing; levels 1 to 30), `game.player.pack` (`work.Inventory`) and one job at a time
(`game.player.job`). Walking off stops the job. I (or the Pack button) shows the pack and the skills. In
third person the player's character plays the work's clip (mine, hoe, plant, water, milk, shear...).

```python
from andopy_gui.maker import activities
activities.give(game, "iron_ore", 3)       # into the pack (returns how many fitted)
activities.take(game, "wheat_seed")
activities.xp(game, "mining", 50)          # says so when it levels up
activities.has(game, "pickaxe")
activities.open_trade(game, npc, "miner")
activities.start_job(game, thing, work.activity("dig"), strokes=3, done=lambda: game.say("Dug."))
```

`game.json`'s `work` is `{"capacity": 24, "tools": [...], "items": {name: n}, "speed": 1.0}`: the pack's
stacks, what you start with, and how fast crops grow, animals get ready and rocks come back. A level's
`resources` `{"rocks": n, "herbs": n, "level": L}` scatters rocks and herb patches of sources up to
skill level L over it when it starts (ids res_rock0, res_herb0...). Goal `"work"` ends the level once its
`work_goal` is met: `{"gold": n, "have": {resource: n}, "skills": {skill: level}, "made": {item: n},
"text": "..."}`. The HUD lists it. Hollowfield Farm (`homestead`) and Copperdeep (`delve`) are the presets
that use all this.

## Factory: belts and machines

`andopy_gui.maker.factory` runs a `procibattle.factory.Factory` in each level (first and third person):
`game.works`. It is a grid of 1 m tiles (tile (x, z) spans x..x+1, z..z+1). Pieces face north (+z), east
(+x), south or west:
- belts (`belt`, `fast_belt`) carry items forward; one fed only from a side turns the corner.
- `drill` (2x2) stands on a rock and mines its source into its output: put drills on rocks.
- `furnace` (2x2) smelts ore and coal into bars (the smelter's recipes).
- `assembler` (2x2) makes one recipe of the workbench, anvil, mill, oven, loom... (chosen with USE).
- `crate` stores what reaches it; `hopper` takes what you put in and feeds it out; `splitter` hands on
  to the front, left and right in turn.
Machines take items from belts pointing into any side, and hand their output to the tiles in front.
They pass on what they can't use, so a stray stone doesn't jam a line; but a belt full of ore with no
coal coming stops, so feed a furnace's coal from another side rather than merging it into the ore line.

Rails carry carts. Rails beside each other join into lines, turning corners. A cart runs to the end of
its line and stops. Stopped, it loads what belts and drills hand onto its rail, and unloads into the
machines and outgoing belts beside it. An `auto` cart sets off again by itself (full, emptied, idle a
while with a load, or empty where nothing loads it), so a drill at one end and a furnace at the other
make a shuttle. USE gets in (and sets it off) or out. Aboard, FIRE sets it off again from an end.

In a level, a `machine` entity (props `machine`: drill, furnace, assembler, crate, hopper, splitter;
`recipe`: an assembler's) goes on the grid where it stands, facing its yaw rounded to a side. A `belt`
entity (props `length`, `fast`) lays a run of belt from where it stands along its yaw, a `rail` entity
(prop `length`) a run of rail, and a `cart` entity (prop `auto`) puts a cart on the rail where it stands. With the
`start` anchor, positions count from the start rounded to whole tiles, so a layout keeps to the grid.

`game.json`'s `factory` is `{"build": false, "free": false, "pieces": [], "speed": 1.0, "view": "3d"}`. With
`build`, G (or the Build button) is builder mode: a ghost of the piece shows where it goes, FIRE (space)
places it facing the way you face (T turns it; hold it while walking to lay a line of belt), X takes up the
piece in front (its cost and what it held go to your pack), 1-9 and 0 pick a piece (`pieces`: those you may
build, [] for all; "cart" is a cart on the rail in front). Building costs `procibattle.factory.PIECES` items
(a cart `CART_COST`) from the pack unless `free`. `speed` is how fast machines work. USE on a machine shows
what it holds and does: take its output, put things in, choose an assembler's recipe. Belts carry the player
too. The belts are stepped in native code (`andopy_belts`) where the library is (`game.works.native`), the
same as in Python, only faster.

```python
w = game.works
w.place("drill", 4, -2, 1)                 # a piece by its first tile and direction (0 N, 1 E, 2 S, 3 W)
w.remove(4, -2)                            # {item: n} it held
w.factory.at(4, -2), w.factory.made        # the piece on a tile; {item: n} machines have made
w.tile(game.player.pos)                    # the tile under a point
cart = w.add_cart(4, 0, 1)                 # a Cart entity on the rail at (4, 0): cart.cart is the
cart.cart.push(); cart.cart.cargo          #   procibattle Cart; w.riding is the one the player is in
```

The 2D map (`maker.map2d`): M (or the 2D map button) shows a factory level from above as sprites
(`procibattle.sprites2d` sheets, drawn in the background the first time and cached): the floor, belts and
what they carry, rails and carts, machines lit or idle, rocks as they're mined, herbs, fields and crops,
animals and stations; people and foes are marks, the player a white arrow. +x is right and +z (north)
down. The stick walks up and across the screen; a tap on the ground walks there, on a person or rock
goes and USEs it, on a machine opens it from anywhere. Building, a tap puts the piece on that tile
(its top left), facing the way Turn sets; a tap on a piece picks it for Take up. Drag pans, pinch or
the wheel zooms. `factory.view: "2d"` starts levels on the map. `game.map2d.on`, `.set(True)`,
`.zoom`, `.sheets` (a `procgen.Sheets2D`). The same sheets in your own 2D game: `procgen.Sheets2D`,
`procgen.Sheet2D` and `procgen.sheet2d_image` (see andopy-procgen).

The editor has the same map: the "2D map" button (top right; "3D view" goes back, Fit recentres) draws the
level from above with the same sprites, factory runs laid on the grid as they'll be built, encounters as
squares and the start and lights as dots. Tap a thing to pick it, drag it to move it (belts, rails and
machines snap to tiles), drag the ground or WASD to pan, pinch or the wheel to zoom; Add puts a new thing
at the middle of the view. `editor.set_view2d(True)`, `editor.preview` (a `map2d.Preview`).

A work goal's `made` (`{"copper_bar": 6}`) counts what machines have made. Brasswick Works (`works`) is
the preset: a copper line whose coal drill the player must link with belt, and an ore cart that
shuttles from a far drill to the furnace.

In a block world (`voxel/world`) the player digs and mines the blocks themselves (`maker.digging`,
`game.digging`): USE with nothing at hand works the block in front, outlined (under the crosshair in
first person). Ore blocks need a pickaxe and their `work.SOURCES` vein's mining level and give its ore
and xp; stone gives stone; dirt, sand, gravel and snow dig quicker with a shovel; bedrock, water and
lava won't budge. The walk grid follows the holes, and a block world kept between plays gets its blocks
back. What's dug bursts into little cubes that people kick about (`game.level.voxels.bits`, see andopy-voxel).
Copper and tin run through the stone, and a few 3 x 3 ore seams crop out near the start
(`params["seams"]`, default on): ore in a column's top two blocks is ground for drills, which mine
it without using it up. Greyvein Claim (`claim`) is the preset.

```python
d = game.digging
hit = d.aim()                              # the andopy_voxel Hit USE would work, or None
d.dig(x, y, z)                             # takes a block out now: {resource: n} it gave
digging.deposits(game.level.voxels)        # {(x, z): work source} for drills
```

## Buildings: houses and halls of your own

A building is a Python file in the game's `models` folder whose `build()` returns a `procibattle.joinery.Building`
(see that module: walls, floors, doors, windows, roofs, stairs, primitives, cuts, kit models). The editor's
**Buildings** tab makes them on a workbench, copies one of the player's homes, and puts them in the level.
A ship's rooms are there too (`b.chamber`, `b.corridor`, `b.airlock`, `b.hatch`, `b.hangar`, `b.porthole`, `b.lift`...: `procibattle.hullparts`).
It reads a `.glb`, `.gltf`, `.fbx` or `.obj` of a building too (`procibattle.housein.read(path)` in a program).
What it says is loose (`b.prop("stool")`) can be picked up and thrown by a player in a headset.

```python
from procibattle.joinery import Building

def build():
    b = Building("mill", {"stone": ("rock", (0.5, 0.48, 0.44)), "oak": ("boards", (0.45, 0.3, 0.18))})
    b.floor((0, 0, 0), (6, 0.2, 5), "oak")
    for at, wide, turn in (((0, 0.2, 2.4), 6, 0), ((0, 0.2, -2.4), 6, 0), ((2.9, 0.2, 0), 5, 90), ((-2.9, 0.2, 0), 5, 90)):
        b.wall(at, (wide, 2.7, 0.2), "stone", turn=turn)
    b.door((0, 0.2, 2.4), (1.0, 2.1, 0.2), "oak")              # it makes its own hole
    b.roof((0, 2.9, 0), (6, 1.8, 5), "oak")
    return b
```

```python
p.add_entity(lv, "building", [12, 0, -4], model={"asset": "mine/mill"}, yaw=90)      # models/mill.py
level.standing                             # the ids of the "building" things that are part of the level
level.ground(x, z, y)                      # how high the level itself is there, whatever's been built on it
```

A `building` thing is built into its level: its floors and stairs are walked on, its doors open for whoever comes
near, nobody's put on a roof that slopes, and it's exported with the rest. So to move one is to build the level again
(the editor does it by itself). `pos` is the middle of its foot; give the ground's height. They're for 3D levels, not
block worlds. Allow a doorway 0.9 m or more, and nothing right in front of it.

## Ships: shipyards, refits and blueprints

`andopy_gui.maker.ships` gives a game ships (`procibattle.shipyard` designs, edited in
`andopy_gui.shipyard`'s designer; see andopy-procgen). The editor's **Ships** tab lists the game's designs:
New (a stock ship of a class, standard or voxel), Copy, Delete, a name, and Edit, which opens the designer
with every part, for free (Done puts it back; renames follow to shipyards). It also sets which ship the
player starts in and what refits allow: the era (`"scifi"`: Mk I-II parts; `"space"`: every part), the best
tier, and either every part or the families the player starts with.

```python
from andopy_gui.maker import ships
st = ships.settings(p.data)                      # game.json's "ships", defaults filled in
d = ships.add_design(st, "frigate", "standard", name="Bulwark")
st.update(player="Bulwark", era="scifi", max_tier=2, unlocked=["thruster", "blaster", "plating"])
p.add_entity(lv, "shipyard", [3, 0, 0], name="Dock Seven", sells=["*"])
p.add_entity(lv, "pickup", [0, 0, 6], name="Blueprint", gold=0, part="railgun")   # unlocks a family
```

`game.json`'s `ships` is `{"designs": [design, ...], "player": "name" or "", "era", "max_tier": 1-3,
"unlocked": null (every part) or [part id or family, ...]}`. A `shipyard` thing (USE) opens a menu: Refit
opens the designer on the player's ship under game rules (its class and mode, unlocked parts up to the
best tier, paid in gold: new parts at full price, old ones back at 60%), and its `sells` (design names,
`"*"` for all) can be bought, the old ship going in part exchange. The game waits while it is open; Esc
or Leave closes it. Props: `refit` (true), `sells`, `max_tier` (0: the game's), `dock` (true: it shows the
player's ship in place of its model). A pickup's `part` is a blueprint for a part id or family.

```python
h = game.ships                       # the Hangar: the player's ships while the game runs
h.ship, h.parts, h.stats()           # the design (or None), unlocked part ids (None: all), its numbers
h.unlock("lance"); h.set_ship(d); h.buy(d); h.refit()    # refit() opens the designer
def on_refit(game, design, cost): ...                    # script hooks
def on_ship(game, design, price): ...                    # a ship was bought
```

## 2D role-playing games

Mode `"rpg2d"` is a 2D RPG, top-down or isometric (`andopy_gui.maker.rpg2d`, playing `andopy_gui.jrpg2d`).
Its levels aren't used; `game.json` keeps it all in `"rpg2d"`:

```python
st = p.data["rpg2d"]                      # project.rpg2d_settings(p.data) fills in what's missing
st["view"] = "iso"                        # or "topdown"
st["world"].update(seed=4, style="highlands", towns=2, dungeons=2, floors=3, size=56)
st["party"] = ["knight", "archer", "cleric"]   # up to 4 of knight guard archer mage rogue cleric barbarian
st.update(level=1, gold=60, items={"health_potion": 3}, encounters=1.0, intro="...", goal="bosses")
# goal: "bosses" (every dungeon's boss), "flag" (st["goal_flag"] set), "none"; won_text says it's won
pl = project.new_place(st, "person", "town0", (13, 24), "Old Wenna")   # maps: overworld, town0..,
pl["props"].update(variant="herder", lines=["Wolves took my flock.", "Drive them off?"],  # dungeon2_1..
                   sells=["health_potion"], wander=1, flag="met_wenna", gives={"gold": 0, "items": []})
project.new_place(st, "fight", "overworld", (27, 34), "Wolf pack")["props"].update(
    foes=["wolf", "wolf", "dire_wolf"], level=2, flag="wolves")       # a fight there, once
project.new_place(st, "chest", "town0", (24, 26))["props"].update(gold=30, items=["bread"])
project.new_place(st, "sign", "overworld", (22, 32))["props"]["text"] = "North: Ashwell."
```

A place on a wall or door moves to the nearest free tile. Scripts get `on_start(game)`, `on_map(game, m)`,
`on_update(game, dt)`, `on_talk(game, person)`, `on_use(game, thing)`, `on_battle(game, result, foes)` and
`on_won(game)`, where `game` is the `jrpg2d.Game`: `game.say(text)`, `game.flags`, `game.gold`, `game.bag`,
`game.take(rpg.item(v))`, `game.party`, `game.map`, `game.start_battle(rpg2d.foes("orc", level=3))`,
`game.win_game(text)`. Bramblereach (`bramble`) is the preset; `rpg2d.build_world(st)` gives the world with
the places on it, without a window.

## Aboard a titan

(For a game of titan missions see "Titan games" below.) `andopy_gui.maker.titan_play` walks the decks of a
kaiju-class titan and pilots it. `Command(view, ui, titan="warden", seed=0, start="aboard")` (titan: bastion,
paladin, warden, seraph, ark or drake; run it with `gl.run(view, cmd.frame)`). Aboard is a maker project
(`aboard_project(titan, seed)`): one third-person level per deck of procibattle's `walkable/titan` (bridge, war
room, weapons control, mess hall, quarters, medbay, head, engineering), a `lift` in each lift car, crew at their
posts and a `seat` on the command chair. USE on the chair hands over to the pilot: the titan on open hills, a
chase view or the view from the cockpit in its head (V); W/S walk, A/D turn, Space or FIRE fires at waves of
walkers, F or STAND gets up again, by the chair on the bridge. Example: `ironvale_watch.py`.

## Space games

Mode `"space"` flies a ship between star systems (`andopy_gui.maker.space_play`; the format and galaxy are
`andopy_gui.maker.space`, GL-free). Its levels aren't used; `game.json` keeps it in `"space"`, and the ship
comes from `"ships"` (the player's design; a stock scout if none):

```python
st = p.data["space"]                       # project.space_settings(p.data) fills in what's missing
st["galaxy"].update(seed=7, shape="cluster", systems=8)   # shapes: project.SPACE_SHAPES; 2-60 systems
st.update(start=0, credits=600, pirates=1.0, danger=1, style="augmented", ore_price=40,
          goal="flagship", intro="...", won_text="...")  # goal: "flagship", "credits" (goal_credits), "none"
from andopy_gui.maker import space
space.system(space.settings(p), 3)         # a system's plan: star, bodies, stations, gates, rocks, pirates
space.jumps(space.settings(p))             # jumps from the start to each system
```

Each system has a star and worlds, stations (roles from their kind: `"shipyard"`, `"mining"`, `"research"`,
`"derelict"`, `"port"`), a gate for each lane and asteroid belts. Pirates get more and tougher with jumps
from the start (`pirates` scales the count, `danger` the level); the furthest system holds the boss
flagship. Controls: the stick or A/D turns, W/S throttle, FIRE (Space) fires, USE (F) docks or jumps,
CRUISE (Shift) when no pirate is near, Tab cycles targets, M the galaxy map. Kills pay the ship's worth
and may drop a blueprint (the boss always does). Docked: repair, sell ore (x1.5 at mining stations),
refit and buy ships at shipyards, blueprints at research stations, salvage a derelict once. A lost ship
comes back at the last dock. The editor's Galaxy tab sets the galaxy and lists systems; tap one on the
map, then Play here.

Scripts get `on_start(game)`, `on_system(game, plan)`, `on_update(game, dt)`, `on_dock(game, station)`,
`on_kill(game, ship)`, `on_won(game)`, and `on_refit`/`on_ship`. `game` is the `space_play.Flight`:
`game.say(text)`, `game.flags`, `game.player.gold`, `game.craft` (hull, shield, cargo, capacity; a struck
shield lights up as a blue hex oval, `space_play.bubble_of(craft)`),
`game.ships` (the Hangar), `game.system`, `game.pirates()`, `game.spawn_pirate("frigate", tier=2)`,
`game.jump(k)`, `game.win(text)`; docked, `game.repair()`, `game.sell_ore()`, `game.research(family)`.
Hollowstar Run (`hollowstar`) is the preset.

Trade (`space.trade`, the Game tab's Trade box) adds markets and mission boards to inhabited worlds (USE
lands on them), stations and outposts in the belts (`andopy_gui.maker.space_trade`):

```python
st["trade"].update(on=True, traders=1.0, police=1.0, systems=[      # systems: hand-set worlds, by index
    {"planets": [{"name": "Meadowreach", "economy": "agricultural"}],  # else generated (None: generated)
     "outposts": [{"name": "Black Lantern", "economy": "haven", "haven": True}]}])
space.docks(space.system(st, 0))           # its market places: key, name, kind, economy, haven, pos
```

Economies (`space.ECONOMIES`): agricultural, industrial, hightech, mining, trade, haven. Each makes goods
cheap and needs others dear (`procibattle.trade`); prices move as you buy and sell, and drift back.
Contraband (weapons, relics) only trades at havens. Missions: delivery (sealed cargo in the hold),
courier (a parcel), supply (bring a good), bounty (a named pirate turns up in its system), raid (havens:
destroy traders). NPC traders fly between places and gates; police patrol and fight pirates. Shooting
traders or police makes you wanted in that system (1-5 stars; lawful places refuse you; it wears off out
of their sight, or a haven's fixer clears it); destroyed traders spill canisters to scoop up. With
notoriety 3 (traders destroyed) pirates leave you be until you shoot them. Industrial worlds sell ships.
Only your own kills of pirates pay. `game.trade`: `.buy(good, n)`, `.sell(good, n)`, `.board(place)`,
`.accept(m)`, `.missions`, `.wanted()`, `.notoriety`, `.here()` (the docked market); `game.craft.hold`
is `{good: tonnes}`. Hooks: `on_trade(game, good, tonnes, credits)`, `on_mission(game, mission)`.
Farhaul Traders (`farhaul`) is the preset: the courier Wren, the battleboat Brawler and the superfreighter
Hearthbarge for sale.

Carriers (`andopy_gui.maker.space_carrier`): a design with docking ports (shipyard stats `hangar` > 0,
such as the `superfreighter`) is a mobile base, `game.carrier`. Bought at a yard for its full price, it
waits in orbit; parked, its turrets fire at foes and at zero hull it is crippled, never lost. USE docks
with it: take the helm (your ship lands in its bay, `hangar` ports), fly a ship from the bay, move cargo
between the holds, repair, build drones (600) or walk aboard (a third-person level of its decks,
`walkable/spaceship` `superfreighter`). An L hull can't dock at stations or worlds; B opens its bay at the
helm. Drones (stats `drones`, `drone_control` out at once): G or DRONES launches, H recalls; they escort
whichever ship you fly. `game.carrier`: `.board()`, `.launch(entry)`, `.bay`, `.move(good, n, to_carrier)`,
`.launch_drone()`, `.recall()`, `.build_drone()`, `.repair()`, `.crippled`; `game.buy_carrier(design)`,
`game.walk_aboard()`. Hooks: `on_carrier(game, carrier)`, `on_drone(game, drone)`.

## Tower defence

Mode `"tower"` is tower defence (`andopy_gui.maker.tower_play.Defence`; the rules are `andopy_gui.maker.tower`,
GL-free). Its levels aren't used; `game.json` keeps it in `"tower"`:

```python
from andopy_gui.maker import project, tower
p = project.new("games/gate", preset="starling")
st = p.data["tower"]                       # project.tower_settings(p.data) fills in what's missing
# towers: what may be built in the whole game ([]: all); unlock: each map opens the next; intro, won_text
m = project.new_tower_map(st, "The Ford", theme="frost", size=40, waves=12)      # theme: meadow, desert,
m["path"] = [[0, 2], [1, 2], [2, 2], [2, 3]]      # frost, volcano. path: cells [column, row], each beside the
m["ground"] = {"1,1": "pad", "3,2": "water"}      # last, from the portal to the core (None: from the seed);
m["towers"] = ["arrow", "frost", "spikes"]        # ground: pad, open, rocks, trees, water for other cells
m["wave_list"] = [{"creeps": {"slime": 8, "bat": 3}, "interval": 1.0, "hp_scale": 1.2}]   # None: by the seed
m.update(toughness=1.2, gold=0, lives=20, sky="auto", weather="snow", intro="Hold the ford.")   # gold 0: auto
b = tower.Battle(st, 0)                    # play it without a window: b.build("arrow", b.pads[0]),
b.next_wave(); b.step(1.0)                 # b.upgrade(t), b.sell(t), b.creeps, b.gold, b.lives, b.over
```

Cells are 4 m. Towers: arrow, cannon (blast, walkers), mage (ignores armour), frost (slows), tesla (leaps,
walkers), mortar (far, wide blast, walkers), laser, missile (flyers only), at levels 1 to 3; spikes go on the
path, a mine (gold after each wave) on a pad. Creeps: slime, runner, brute, bat (flies straight over), beetle
(armour), swarmer, raptor, boss. `tower.stats(kind, level)` gives the numbers. A small map with one short path
and few pads is hard; check a map can be won before calling it done (try it with `Battle`).

Scripts get `on_start(game)`, `on_map(game, map)`, `on_wave(game, number)`, `on_kill(game, creep)`,
`on_leak(game, creep)`, `on_built(game, tower)`, `on_update(game, dt)`, `on_map_won(game, stars)`,
`on_lost(game)`, `on_won(game)` (every map won), and `on_save`/`on_load`. `game` is the `Defence`:
`game.say(text)`, `game.flags` (saved), `game.stars`, `game.battle` (`gold`, `lives`, `spawn("runner")`).
Creeps and towers are dicts (`creep["kind"]`, `["hp"]`). Starling Gate (`starling`) is the preset.

## Racing

Mode `"racing"` (`andopy_gui.maker.racing_play.Racing`; the rules are `andopy_gui.maker.racing`, GL-free), kept in
`"racing"`:

```python
from andopy_gui.maker import project, racing
p = project.new("games/cup", preset="larkspur")
st = p.data["racing"]                      # project.racing_settings(p.data) fills in what's missing
st.update(qualify=3, season=True, points=[10, 8, 6, 5, 4, 3, 2, 1], paint="race_blue", number=4, assist=True)
t = project.new_stage(st["tracks"], project.DEFAULTS_RACING_TRACK, "Millrace", style="kart", seed=9, laps=3)
t.update(rivals=5, pace="easy", car="auto", weather="rain", sky="auto", length=0, intro="Mind the wet.")
racing.bake(t)                             # corners by hand, from the seed's: t["corners"] = [[x, z, radius], ...]
m = racing.Meet(st, 0)                     # race it without a window; m.autoplay = True drives for the player
m.step(1 / 60, throttle=1.0, brake=0.0, steer=0.0)      # m.events, m.me, m.standings(), m.over: won or lost
```

Styles: circuit, street, oval, kart, rally. Pace: gentle, easy, normal, hard. Cars: auto, formula, gt, touring,
stock, kart, rally. Up to 11 rivals. Corners are in metres in driving order, at least 3, with a straight of 100 m
(45 for karts) for the start; `racing.track(t)` raises ValueError saying what's wrong with a layout.

Scripts get `on_start(game)`, `on_track(game, track)`, `on_go(game)`, `on_lap(game, lap, seconds)`,
`on_place(game, place, was)`, `on_hit(game, speed)`, `on_finish(game, place)`, `on_update(game, dt)`,
`on_won(game)` (every track won), and `on_save`/`on_load`. `game.meet` is the `Meet`.

## Platformer

Mode `"platformer"` (`andopy_gui.maker.platformer_play.Platformer`; the rules are `andopy_gui.maker.platformer`,
GL-free), kept in `"platformer"`:

```python
from andopy_gui.maker import platformer, project
p = project.new("games/trail", preset="thistledown")
st = p.data["platformer"]                  # project.platformer_settings(p.data) fills in what's missing
st.update(hero="knight", hearts=3, lives=5)               # platformer.heroes() lists the characters
lv = project.new_stage(st["levels"], project.DEFAULTS_PLATFORMER_LEVEL, "Windy Gap", theme="frost", seed=7)
lv.update(length=120, difficulty=0.4, movers=True, enemies=True, time=0)      # time: seconds allowed (0: any)
platformer.bake(lv)                        # by hand from there; platformer.blank(lv, 60) starts from flat ground
lv["grid"]                                 # rows of tiles, all as long as each other
lv["things"].append({"kind": "foe", "type": "hopper", "x": 20.5, "y": 14.0})
lv["blocks"]["31,10"] = "shield"           # what's in the "$" at column 31, row 10: coin, heart or shield
platformer.check(lv)                       # "" if the goal can be reached, else what's wrong: always check
run = platformer.Run(st, 0, bot=True)      # play it without a window (bot: the planner plays)
run.step(1 / 60, move=1, jump=True)        # run.events, run.hearts, run.lives, run.got, run.over
```

Themes: meadow, cavern, castle, frost, desert. Tiles: `#` ground, `X` block, `B` brick, `$` bonus, `=` one-way
ledge, `H` ladder, `I` ice, `^` spikes, `w` liquid, `.` nothing. Things are placed in tiles, y down: start, goal,
checkpoint, spring, foe and decor (`"name"`, by theme) by their feet (`y` is the row of ground they stand on),
coin and gem by the middle, platform by its top left with `"axis"` x or y, `"a"`, `"b"`, `"w"`, `"speed"`. Foes:
walker, hopper, flyer, shooter, spiker (can't be stomped). A jump clears 3 tiles up and about 4 across.

Scripts get `on_start(game)`, `on_level(game, level)`, `on_coin(game, count)`, `on_gem(game, count)`,
`on_stomp(game, foe)`, `on_hurt(game, by)`, `on_die(game, by)`, `on_checkpoint(game)`, `on_level_won(game, stars)`,
`on_lost(game)`, `on_update(game, dt)`, `on_won(game)` (every level won), and `on_save`/`on_load`. `game.run` is
the `Run`.

## Cards and board games

Mode `"table"` (`andopy_gui.maker.table_play.Tables`; settings and art in `andopy_gui.maker.table`; the rules are
procibattle's `tablegames`, `patience` and `cardduel`, all without a window), kept in `"table"`:

```python
from andopy_gui.maker import project, table
p = project.new("games/inn", preset="lanternhook")
st = p.data["table"]                       # project.table_settings(p.data) fills in what's missing
new = lambda name, **kw: project.new_stage(st["tables"], project.DEFAULTS_TABLE_TABLE, name, **kw)
new("Chess", kind="board", board={"game": "chess"}, skill="sharp", rival="friend")     # or rival "computer"
hop = new("Hop", kind="board", board={"game": "own", "cols": 5, "rows": 6, "goal": "reach", "pieces": {
    "F": {"name": "Ferret", "art": "pets/pet:ferret", "steps": [
        {"dirs": "forward", "range": 1, "take": "yes"}, {"dirs": [[1, 2], [-1, 2]], "take": "never"}]}},
    "setup": ["fffff", ".....", ".....", ".....", ".....", "FFFFF"]})     # capitals: the player at the bottom
new("Road", kind="track", seed=7, track={"shape": "ring", "cols": 10, "rows": 7, "players": 4, "tokens": 2})
new("Alone", kind="patience", seed=0, patience={"layout": "klondike", "draw": 3, "fair": True})
st["cards"].append({"id": "imp", "name": "Imp", "cost": 2, "attack": 2, "health": 1, "words": ["swift"],
                    "art": "creatures/humanoid:goblin@4", "effects": [
                        {"when": "death", "do": "damage", "n": 1, "to": "foe"}]})
new("Duel", kind="duel", foe="Nan", duel={"foe_deck": {"imp": 4, "rat": 8}, "prize": ["imp"], "foe_health": 15})
table.check(st, hop)                       # "" if it can be played, else what's wrong: always check
table.check_cards(st)                      # the same for the cards: a list
```

- Boards: `tablegames.RULES` are the ready-made games, `tablegames.DEFAULTS` everything that can be changed (its
  module doc explains pieces' `steps`). `"rules": "place"` is for games of stones: `line`, `flip`, `gravity`.
- Tracks: `path` ([[column, row], ...]), `spaces` ({"5": {"do": "to", "n": 12, "text": "A short cut"}}: what they do
  is `tablegames.SPACES`; `n` for `to` counts from 0) and `cards` lay one out by hand.
- Patience: `patience.LAYOUTS` and `patience.DEFAULTS`; `patience.fair_seed(rules, seed)` finds a deal that comes out.
- Duels: `cardduel`'s module doc lists words and effects. `st["deck"]` is the player's first deck, `st["spare"]` more
  to choose from, `st["build"]` whether they may; a duel's `"deck"` lends one. With no `st["cards"]` there's a
  starter set (`table.STARTER`); copy it before adding to it.
- Art for a piece or a card: a name from `table.PIECES`, a model (`"kit/asset:variant@seed"`), `"icon:potion"`.

Scripts get `on_start(game)`, `on_table(game, table)`, `on_turn(game, player)`, `on_move(game, player, move)`,
`on_take(game, player, piece)`, `on_roll(game, player, total)`, `on_space(game, player, space)`,
`on_card(game, player, card)`, `on_effect(game, name, card, player, target)` (a card's `"do": "script"`),
`on_die(game, player, card)`, `on_home(game, count)`, `on_table_won(game, stars)`, `on_lost(game)`,
`on_update(game, dt)`, `on_won(game)` (every table won), and `on_save`/`on_load`. `game.table.g` is the rules' own
game: a `BoardGame`, `TrackGame`, `Patience` or `Duel`.

## Titan games

Mode `"titan"` (`andopy_gui.maker.titan_war.TitanWar`; the rules, without a window, are `andopy_gui.maker.titan`),
kept in `"titan"`:

```python
from andopy_gui.maker import project, titan
p = project.new("games/march", preset="stonewake")
st = p.data["titan"]                       # project.titan_settings(p.data) fills in what's missing
st["titan"]                                # the game's own: warden, bastion, paladin, seraph, ark or drake
st["missions"].append(dict(project.DEFAULTS_TITAN_MISSION, name="The Ford", land="plains", seed=9, goal="defend",
                           place="depot", wave_list=[{"tank": 4}, {"striker": 2, "bomber": 1}], lives=2))
b = titan.Battle(titan.mission(st, 0))     # a mission without a window: b.step(1/30, ahead=1, turn=0, fire=True)
while not b.over:
    b.step(1 / 30, **b.helper())           # or let the computer fight it: "won" or "lost"
```

- `goal`: `"waves"` (beat them all), `"defend"` (`place`: fort, works, power, depot), `"reach"` (walk to `count` marks)
  or `"destroy"` (`count` bunkers). `land`: hills, plains, mountains, canyon, dunes, tundra, swamp.
- `waves` is how many come, made from the seed; `wave_list` sets them by hand: striker, assault, raptor, spider, crab,
  siege, tank, bomber, rival (another titan).
- `start` ([x, z, heading]), `base` and `marks` ([[x, z], ...]) put things by hand, in metres (up to about 2250).
- `lives`: how often the crew can get it up again; `hull` and `toughness`: 1 is usual; `decks`: start on foot aboard.

Scripts get `on_start(game)`, `on_mission(game, mission)`, `on_wave(game, number)`, `on_clear(game, number)`,
`on_kill(game, foe)` (`foe.kind`), `on_hurt(game, damage)`, `on_down(game)`, `on_mark(game, number)`,
`on_mission_won(game, stars)`, `on_lost(game)`, `on_update(game, dt)`, `on_won(game)`, and `on_save`/`on_load`.
`game.battle` is the fight: `hull`, `heat`, `foes`, `wave`, `spawn(kind)`.

## Planes and boats

Mode `"voyage"` (`andopy_gui.maker.voyage_play.Voyages`; the rules, without a window, are `andopy_gui.maker.voyage`,
on procibattle's `craft`), kept in `"voyage"`:

```python
from andopy_gui.maker import project, voyage
p = project.new("games/mail", preset="tamarisk")
st = p.data["voyage"]                      # project.voyage_settings(p.data) fills in what's missing
voyage.crafts(), voyage.goals_for("highwing")      # every craft; what one can be asked to do
st["trips"].append(dict(project.DEFAULTS_VOYAGE_TRIP, name="Round the Head", craft="catamaran", goal="course",
                        count=10, rivals=3, pace="hard", sea=3, wind=[240, 8], seed=5))
t = voyage.Trip(project.voyage_settings(p.data), 0)        # a trip without a window
while not t.over:
    t.step(1 / 30, t.helper())             # the computer makes it; t.levers(dt, stick, pedal, power) are a player's
```

- `goal`: `"deliver"` (`count` loads, each to its island), `"course"` (`count` rings or pairs of buoys, `rivals` 0 to 5)
  or `"rescue"` (`count` people adrift, then home). Jets, airliners and freighters fly courses only; planes on wheels
  don't rescue.
- `sea` 0 (glassy) to 5 (very rough); `wind`: [the bearing it comes from, metres a second] or None (by the sea).
  Small boats are swamped in a sea too rough for them, and sailing boats can't go straight at the wind.
- `islands` from the seed, or `places` ([[x, z], ...]) and `gates` ([[x, z, height], ...]) by hand, in metres.
- `time`: seconds allowed (0: any). `st["steady"]`: planes level themselves and won't stall; `st["autopilot"]`: AUTO.
- Headings are degrees, 0 along +z and 90 along +x, which is to the *left* of +z on the screen.

Scripts get `on_start(game)`, `on_trip(game, trip)`, `on_delivered(game, load, island)`, `on_aboard(game, left)`,
`on_gate(game, number)`, `on_missed(game, number)`, `on_place(game, place)`, `on_takeoff(game)`, `on_landing(game)`,
`on_wreck(game, how)`, `on_trip_won(game, stars)`, `on_lost(game)`, `on_update(game, dt)`, `on_won(game)`, and
`on_save`/`on_load`. `game.trip` is the trip: `me` (the craft), `islands`, `gates`, `people`, `rivals`, `clock`.

## Turn-based tactics

Mode `"tactics"` (`andopy_gui.maker.tactics_play.Skirmishes`; the rules, without a window, are
`andopy_gui.maker.tactics`, on `procibattle.tactics`), kept in `"tactics"`:

```python
from andopy_gui.maker import project, tactics
p = project.new("games/watch", preset="kettleford")
st = project.tactics_settings(p.data)      # p.data["tactics"], with what's missing filled in
st["battles"].append(dict(project.DEFAULTS_TACTICS_BATTLE, name="The Weir", kind="hold", theme="marsh", seed=8,
                          level=3, limit=6, waves=[[2, {"wolf": 2}], [4, {"orc": 1}]],
                          lines=["Wick: They're in the reeds."]))
k = len(st["battles"]) - 1
tactics.check(st["battles"][k])            # what's wrong with it, in words: always look
tactics.trial(st, k)                       # the computer plays both sides: won, rounds, fallen, stars
tactics.bake(st["battles"][k])             # lays it out by hand as the seed had it, to change from there
```

- `kind`: `"rout"`, `"hold"` (for `limit` rounds), `"rescue"`, `"seize"`, `"wreck"` or `"hunt"` (one foe is the
  `boss`). `theme`: meadow, wood, fell, marsh or crypt. `size`: [across, deep], 10 to 24 and 10 to 26 cells.
- From its `seed`, against a `gang` (`many`: how many of them, 1 being usual); or by hand: `ground`, `heights` and
  `things` are rows of letters, *the furthest from you first*, and `starts`, `goal` and each of `foes` (`{"kind", "at",
  "level", "boss", "name", "awake"}`) are at cells [x, y]. y grows away from you, and x to the *left* as it's seen.
  `tactics`'s docstring has the letters. `tactics.blank(spec)` is open ground, `suit(spec)` adds what a kind needs.
- `heroes`: `{"name", "cls", "level", "look", "skills" ([]: by class), "joins" (the battle they come in at)}`, 8 at
  most; `most` in a battle is how many can go. `grow`: experience and learning; `shop`: gold, arms, charms and people
  for hire; `fallen`: `"back"` for the next battle, `"rest"` for one, or `"gone"`.
- `lines` and `after`: what's said before a battle and once it's won, `"Name: words"`.
- Stars: for winning, for nobody fallen, and for being done in `par` rounds (0: the kind's own).

Scripts get `on_start(game)`, `on_battle(game, battle)`, `on_round(game, number)`, `on_kill(game, foe, by)`,
`on_fallen(game, hero)`, `on_freed(game, captive)`, `on_chest(game, gold)`, `on_wave(game, foes)`,
`on_battle_won(game, stars)`, `on_lost(game)`, `on_update(game, dt)`, `on_won(game)`, and `on_save`/`on_load`.
`game.battle` is the `procibattle.tactics.Battle`; `game.bring(kind, cell, side=1, name=None)` adds somebody to it
(side 0: a friend), and `game.tell("Wick", "Behind you!")` has somebody speak while the battle waits.

## Farming

Mode `"farm"` (`andopy_gui.maker.farm_play.Farms`; the rules, without a window, are `andopy_gui.maker.farm`, on
`procibattle.farmland`), kept in `"farm"`:

```python
from andopy_gui.maker import farm, project
p = project.new("games/lane", preset="rookery")
st = project.farm_settings(p.data)         # p.data["farm"], with what's missing filled in
spec = dict(project.DEFAULTS_FARM_FARM, name="Beet and Bales", goal="sell", what="beet", count=60, limit=12,
            machines=["utility", "cultivator", "planter", "beet_harvester", "trailer"], coins=2500, seed=4,
            fields=[{"title": "Low Field", "side": "far", "at": 0, "across": 40, "along": 50, "price": 0,
                     "start": "beet", "grown": 0.6}])
farm.problems(spec)                        # what's wrong with it, in words: always look
st["farms"].append(spec)
land = farm.make(spec)                     # a farmland.Farm: step(dt, throttle, steer), hire(unit, field), sleep()
farm.progress(land, spec), farm.words(spec)        # (so far, wanted), "Sell 60 tonnes of sugar beet"
```

- `goal`: `"coins"`, `"sell"` (`count` tonnes, or bales, of `what`), `"fields"` (every one there is), `"orders"`
  (`count` times) or `"herd"` (`count` cows). `limit`: days there are for it (0: any). `par`: days for three stars, half
  as long again for two (0: by the goal).
- `fields`: None for the usual seven, or a list of `farmland.FIELD`s: `side` of the lane (`"yard"` or `"far"`), `at` its
  middle up (+) or down (-) the lane, `across` 14 to 100 and `along` 16 to 110 metres, `price` (0: yours already),
  `start` (`stubble`, `ploughed`, `seedbed`, or what's growing) and `grown` (1 is ripe). At least 17 m apart, and on the
  yard's side not between -42 and 47. `farm.room(fields, k, side, at, along)` finds the nearest place that will do.
- `machines` (`farmland.MACHINES`, the first to drive is yours to begin with), `crops` (None: all six), `coins`,
  `season`, `herd`, `weather` (`usual`, `dry`, `wet`), `pace` (`unhurried`, `usual`, `brisk`), `hands` to hire, `shop`.

Scripts get `on_start(game)`, `on_farm(game, farm)`, `on_day(game, day)`, `on_season(game, season)`,
`on_worked(game, field, job)` (`"ploughed"`, `"sown"`, `"mown"`, `"baled"`, `"harvested"`...), `on_sold(game, what)`,
`on_order(game, order)`, `on_farm_won(game, stars)`, `on_lost(game)`, `on_update(game, dt)`, `on_won(game)`, and
`on_save`/`on_load`. `game.farm` is the farm: `coins`, `store`, `fields`, `units`, `herd`, `season`, `days`; and
`game.tell(text)` puts a line in the news.

To put a farm on the screen in a game of your own, subclass `andopy_gui.maker.farm_view.FarmView`, as
`bramblecombe_farm.py` does.

## Submarines

Mode `"dive"` (`andopy_gui.maker.dive_play.Dives`; the rules, without a window, are `andopy_gui.maker.dive`, on
`procibattle.fathoms`), kept in `"dive"`:

```python
from andopy_gui.maker import dive, project
p = project.new("games/sound", preset="cuttlewick")
st = project.dive_settings(p.data)         # p.data["dive"], with what's missing filled in
spec = dict(project.DEFAULTS_DIVE_DIVE, name="The Tin Bath", goal="strip", what="Tin Bath", limit=20, seed=4,
            boats=["whelk"], gear={"torch": 1}, bags=3,
            wrecks=[{"title": "Tin Bath", "kind": "trawler", "at": [90, -330], "known": True,
                     "letter": "Gone for a swim. Back soon."}])
dive.check(spec)                           # what's wrong with it, or would stop it being won, in words: always look
st["dives"].append(spec)
sea = dive.make(spec)                      # a fathoms.Sea: undock(), step(dt, throttle, steer, rise, work), ping(), dock()
dive.progress(sea, spec), dive.words(spec)         # (so far, wanted), "Bring up everything from the Tin Bath"
```

- `goal`: `"coins"` (have `count`), `"strip"` (empty the wreck `what`, or `""` for every one), `"letters"` (read all
  there are), `"jobs"` (`count` for the bases) or `"photos"` (`count` kinds of animal). `limit`: minutes there are for it
  (0: any). `par`: minutes for three stars, half as long again for two (0: by the goal).
- `wrecks`: None for the usual eleven, or a list of `fathoms.WRECK`s: `title`, `kind` (`fathoms.WRECKS`: yacht, trawler,
  longship, flying_boat, jar_ship, merchantman, tug, airship, ferry, brig, heron), `at` [x, z] in metres from the middle
  (within 550), `letter` (what's in a canister there), `guard` (a big octopus) and `known` (on the chart from the start).
  At least 88 m apart, and 134 m from a base. It gets deeper toward +z: about 40 m at -480 to 440 m at 550, and the
  depth there is `-sea.ground.at(x, z)`.
- `bases` ({`reach`, `green` or `pit`: [x, z]}, for any to be moved), `start` (one of them), `boats` (the first is the one
  you're in: `whelk` to 130 m, `skipjack` 200 with no arms, `drayhorse` 240, `plummet` 400), `gear` (steps fitted of
  `hull`, a quarter deeper each, `battery`, `lamps`, `sonar`, and `torch` for strongboxes), `bags` (lift bags, for heavy
  things), `coins`, `hour`, `work` (sorts of job: `carry`, `photo`, `sample`, `mend`, `survey`, `probe`), `shop`, and
  `story` (the usual wrecks have the Patient Heron's canisters in, and Harrow Deep is there).

Scripts get `on_start(game)`, `on_dive(game, dive)`, `on_found(game, kind)`, `on_letter(game, title)`,
`on_wreck(game, title)`, `on_emptied(game, title)`, `on_photo(game, kind, first)`, `on_job(game, job)`,
`on_dock(game, base)`, `on_rescued(game, why)`, `on_sold(game, coins)`, `on_dive_won(game, stars)`, `on_lost(game)`,
`on_update(game, dt)`, `on_won(game)`, and `on_save`/`on_load`. `game.sea` is the sea: `coins`, `hold`, `sites`, `boats`,
`gear`, `depth`, `photos`, `at` (the base you're tied up at); and `game.tell(text)` puts a line in the news.

To put a sea on the screen in a game of your own, subclass `andopy_gui.maker.sea_view.SeaView`, as
`brinehollow_salvage.py` does.

## Fishing

Mode `"fishing"` (`andopy_gui.maker.fishing_play.Outings`; the rules, without a window, are `andopy_gui.maker.fishing`,
on `procibattle.fishing`), kept in `"fishing"`:

```python
from andopy_gui.maker import fishing, project
p = project.new("games/ponds", preset="pennywort")
st = project.fishing_settings(p.data)      # p.data["fishing"], with what's missing filled in
spec = dict(project.DEFAULTS_FISHING_OUTING, name="Dog Kennel Pond", goal="big", what="carp", count=6, water="pond",
            stock={"carp": 3, "sunfish": 5}, rods=["lake"], lures={"corn": 20}, hour=18, limit=20, seed=4,
            legend={"name": "Old Biscuit", "species": "carp", "weight": 19, "hours": [18, 23]})
fishing.check(spec)                        # what's wrong with it, or would stop it being won, in words: always look
st["outings"].append(spec)
career = fishing.make(spec)                # a procibattle.fishing.Career: coins, rods, lures, records, tally
fishing.progress(career, spec), fishing.words(spec)        # (so far, wanted), "Catch a carp of 6 kg or more"
```

- `goal`: `"catch"` (`count` of the kind `what`, or `""` for any), `"weight"` (`count` kg in all), `"big"` (one of `count`
  kg or more, of `what` or any), `"kinds"`, `"legend"` (the great fish), `"match"` (come `count`-th or better), `"coins"`
  or `"ask"` (bring `count` people what they've asked for). `limit`: minutes there are for it (0: any). `par`: minutes
  for three stars, half as long again for two (0: by the goal); a match's stars are for the place.
- `water`: `pond`, `river`, `lake`, `ice` or `sea`, from `seed`. For any of these, None is as it comes: `title`, `stock`
  ({species: how common}; `procibattle.fishing.SPECIES`: sunfish, perch, bass, trout, carp, koi, catfish, pike, salmon,
  bream, cod, flatfish, tuna, swordfish), `fish` (how many), `deep` (metres), `weeds`, `lilies`, `snags`, `holes`
  ([[x, z, radius], ...]), `stands` (places to fish from: `name`, `at` [x, z] and `kind`, one of `bank`, `dock` and
  `boat`, or `hole` in the ice) and `legend` (False for none). You fish from the near bank, at -z, toward +z.
- `rods` (the first in hand: `willow` holds 3 kg, `brook` 5.5, `lake` 11, `deep` 32), `lures` ({name: how many}: bread,
  worm, corn, strip, minnow, spinner, spoon, crank, popper, fly), `coins`, `shop`, `hour`, `weather` (`clear`, `cloud`,
  `rain`, or `""` for whatever comes), `rest` (you can wait for another hour), and a match's `seconds`, `rivals` and
  `skill` (0 to 1).

Scripts get `on_start(game)`, `on_outing(game, spec)`, `on_bite(game, kind)`, `on_caught(game, catch)`,
`on_kept(game, catch, coins)` (coins None: put back), `on_lost_fish(game, how)`, `on_match(game, place)`,
`on_outing_won(game, stars)`, `on_lost(game)`, `on_update(game, dt)`, `on_won(game)`, and `on_save`/`on_load`.
`game.career` is the angler, and `game.trip` the `procibattle.fishing.Outing`: `fish`, `hour`, `weather`, `state`.

To put a water on the screen in a game of your own, subclass `andopy_gui.maker.bank_view.BankView`, as
`willowmere_waters.py` does.

## Railway

Mode `"railway"` (`andopy_gui.maker.railway_play.Runs`; the rules, without a window, are `andopy_gui.maker.railway`, on
`procibattle.railroad`), kept in `"railway"`:

```python
from andopy_gui.maker import project, railway
p = project.new("games/line", preset="marlwick")
st = project.railway_settings(p.data)      # p.data["railway"], with what's missing filled in
spec = dict(project.DEFAULTS_RAILWAY_RUN, name="Apples for the Fair", goal="goods", fetch=0, leave=1, wagons=3,
            engine="tank", hour=9, ease=1.4, theme="vale", seed=8, title="The Orchard Line", sites=[
                {"kind": "station", "name": "Pippin Cross"}, {"kind": "works", "works": "farm", "name": "Long Orchard"},
                {"kind": "station", "name": "Fairfield"}, {"kind": "works", "works": "harbour", "name": "Fair Wharf"}])
railway.check(spec)                        # what's wrong with it, or would stop it being won, in words: always look
st["runs"].append(spec)
line = railway.line(spec)                  # a procibattle.railroad.Line: stations, works, yard, length
railway.words(spec, line)                  # "Take 3 wagons of milk and grain from Long Orchard to Fair Wharf"
```

- `goal`: `"call"` (from station `start` to each of `stops`, by number, with `cars` coaches), `"goods"` (`wagons` from
  the works `fetch` to the works `leave`), `"sort"` (`sides`: the yard's three roads, each a list of its wagons' numbers
  from the points inward, room for 5, 3 and 3; `want`: how the first road is to be) or `"drive"` (`count` km).
  Stations and works are numbered apart, each from 0, in the order the train comes to them.
- The line: `theme` (`vale`, `shore`, `fell`) and `seed`. For any of these, None is as it comes: `title`, `sites` (3 to
  10 of `{"kind": "station" | "works" | "yard", "name"}`, at least two stations and at most one yard; a works has
  `works`: farm, sawmill, harbour, cannery, mine, stockyard, quarry or pithead), `features` (of river, hill, gorge),
  `hills` (metres) and `speed` (km/h).
- `engine` (`tank`, `express`, `diesel`, `shunter`; a yard has its own), `livery` (`procibattle.railroad.LIVERIES`, or
  `""`), `fireman` (False: you shovel), `hour`, `weather` (`clear`, `cloud`, `rain`, `snow`), `traffic` (0 to 2 other
  trains), `crossing` (you may have to wait for one) and `herds` (beasts on the line).
- `ease` stretches the timetable (1.1 brisk, 1.5 kind), `limit` is minutes for all of it (0: any), and `least` the stars
  it takes to have won. Stars are for time, stopping at the mark, and driving without faults; one at most if the
  inspector drove.

Scripts get `on_start(game)`, `on_run(game, spec)`, `on_called(game, station, off, late)` (metres from the mark, seconds
late), `on_coupled(game, wagons)`, `on_uncoupled(game, wagons)`, `on_fault(game, what)` (one of `railway.FAULTS`),
`on_beasts(game)`, `on_run_won(game, stars)`, `on_lost(game)`, `on_update(game, dt)`, `on_won(game)`, and
`on_save`/`on_load`. `game.shift` is the `procibattle.railroad.Shift` (`you`, `stage`, `t`, `late()`), `game.line` its
line, and `game.km` how far you've driven.

To put a railway on the screen in a game of your own, subclass `andopy_gui.maker.cab_view.CabView`, as
`tansy_vale_railway.py` does.

## Stealth

Mode `"stealth"` (`andopy_gui.maker.stealth_play.Nights`; the rules, without a window, are `andopy_gui.maker.stealth`, on
`procibattle.stealth`), kept in `"stealth"`:

```python
from andopy_gui.maker import project, stealth
p = project.new("games/nights", preset="lostproperty")
st = project.stealth_settings(p.data)      # p.data["stealth"], with what's missing filled in
spec = dict(project.DEFAULTS_STEALTH_JOB, name="The Wrong Coat", place="hotel", house=7, called="The Bellweather",
            tasks=[{"do": "take", "label": "the right purse", "item": "purse", "room": None},
                   {"do": "copy", "label": "the guest book", "room": None}],
            guards=[{"kind": "watch", "round": None}, {"kind": "clerk", "round": None}],
            kit={"coin": 3, "mouse": 1}, cameras=1, seed=4)
stealth.check(spec)                        # what's wrong with it, or would stop it being done, in words: always look
st["jobs"].append(spec)
m = stealth.mission(spec)                  # a procibattle.stealth.Mission: site, you, guards, tasks, loot
{k: r["kind"] for k, r in m.site.rooms.items()}            # the rooms' numbers, for room, lamps and cameras
```

- `place`: pub, inn, parish, chapel, storage, distribution, office, hotel, gallery, history, research, biolab, jail or
  prison, made from its number `house`; `called` is its name. `seed` is who goes where in it.
- `tasks` (up to 4): `do` is `"take"` (off a stand), `"crack"` (a safe) or `"copy"` (at a desk), with a `label`, what
  it looks like (`item`, of `maker.stealth.ITEMS`) and the `room` it's in (None: wherever it fits). `friend`: somebody
  to find and bring out (`""` for nobody), looking like `pal` (`maker.night_view.FOLK`).
- `guards` (up to 9): `kind` (`watch`, `captain`, `clerk`, who runs for help, or `dog`) and `round` ([[x, z], ...], or
  None to have them find their own).
- `cameras` (how many, or a list of rooms), `beams`, `locks`, `cards` (1: the last door wants a card, which somebody
  has), `vents`, `lockers`, `loot` (little things: watch, ring, purse, letters), `side_doors` and `dark` (how likely a
  room is to have another door, or no light, 0 to 1), `lamps` ({"room": lit}) and `door` (the id of the way in).
- `kit` ({gadget: how many}: coin, mouse, dart, smoke, jammer, biscuit), `skills` (shoes, coat, fingers, ears, legs,
  powder), `level` (`""` for the player's choice, easy, normal, hard), `limit` (minutes, 0: any), `ghost` (being seen
  loses it) and `second` (False: caught is lost). A star for getting out, one for nobody ever knowing, and one for
  every little thing.

Scripts get `on_start(game)`, `on_job(game, spec)`, `on_task(game, label, left)`, `on_found(game, label)`,
`on_huh(game, why)`, `on_seen(game, who)`, `on_alarm(game)`, `on_asleep(game, who)`, `on_caught(game, why)`,
`on_job_won(game, stars)`, `on_lost(game)`, `on_update(game, dt)`, `on_won(game)`, and `on_save`/`on_load`. `game.night`
is the mission, and `game.took` how many seconds it's been.

To put a building at night on the screen in a game of your own, subclass `andopy_gui.maker.night_view.NightView`, as
`quietfoot_and_daughter.py` does.

## Strategy

Mode `"strategy"` (`andopy_gui.maker.strategy_play.Battles`; the rules, without a window, are
`andopy_gui.maker.strategy`, on `procibattle.warfront`), kept in `"strategy"`:

```python
from andopy_gui.maker import project, strategy
p = project.new("games/winter", preset="wintergate")
st = project.strategy_settings(p.data)     # p.data["strategy"], with what's missing filled in
spec = dict(project.DEFAULTS_STRATEGY_BATTLE, name="The Causeway", theme="rust", size=72, goal="hunt", par=10, spare=20,
            units=[{"side": 1, "kind": "maw", "at": [58, 14], "tag": "target"}],
            events=[{"when": {"time": 90}, "again": 180,
                     "do": [["say", "Hale", "Here they come."],
                            ["spawn", 1, "nipper", 6, 60, 60, ["attack", 12, 12], ""]]}])
f = strategy.blank(spec)                   # open ground, laid out by hand; without it the field comes from "seed"
strategy.brush(f, "high", [(14, 14)], 11, 2)              # the last number: 2 draws it on both sides, 4 on all four
strategy.brush(f, "start", [(14, 14)], 1, 2)
strategy.brush(f, "road", [(14, 14), (36, 36)], 2.5, 2)   # makes ramps where it climbs
spec["map"] = f.to_dict()
strategy.check(spec)                       # what's wrong with it, or would stop it being won, in words: always look
st["battles"].append(spec)
strategy.trial(st, len(st["battles"]) - 1) # the computer plays every side: won, minutes, lost, stars
```

- `goal`: `raze` (every building of the others), `survive` (`minutes`), `gather` (`ore`), `reach` (`place`: [x, y, r],
  by those tagged `"keep"` if there are any) or `hunt` (everything tagged `"target"`). Losing anything tagged `"keep"`
  loses the battle. A star for winning, one within `par` minutes (0: any), one for losing no more than `spare`.
- `sides` (2 to 4; the first is the player's): `people` (compact, skarn, lattice), `who` (you, friend, computer),
  `level` (easy, normal, hard, brutal, or still: does only as events say), `team`, `starts` (base, or nothing but what's
  put there), `ore`, `gas`, and `allow` (the kinds they may make, or None for all).
- `units`: [{"side", "kind", "at": [x, y], "tag"}], buildings too. The kinds are `procibattle.warkinds.KINDS`.
- `events`: `when` has `time`, `has`, `ore`, `inside`, `gone`, `razed`, `flag` or `told`, all of which must hold
  (`strategy.WHENS`); `do` has rows of `say`, `spawn`, `give`, `light`, `order`, `flag` and `win` (`strategy.DOES`).
- The brushes: low, middle, high, road, pool, rock, clear, start, site, ore, rich, vent, lift. `brush` returns why it
  couldn't, or `""`.
- `st["kinds"]` changes units and buildings for the whole game: {"trooper": {"title": "Ranger", "hp": 55}}, of
  `warkinds.CAN_CHANGE` (title, about, ore, gas, supply, time, hp, shield, armour, speed, sight, dmg, cool, range).

Scripts get `on_battle(game, spec)`, `on_second(game, t)`, `on_built(game, thing)`, `on_made(game, thing)`,
`on_dead(game, kind, owner, by, x, y)`, `on_learnt(game, side, study)`, `on_goal(game, goal, done)`,
`on_battle_won(game, stars)`, `on_lost(game)`, `on_update(game, dt)`, `on_won(game)`, and `on_save`/`on_load`.
`game.world` is the `procibattle.warfront.World`; `game.tell(who, text)` has somebody speak, `game.bring(side, kind, n,
x, y, order=None, tag="")` brings troops, and `game.count(side, *kinds)` counts them. With friends, change the battle
only in `on_second` and the hooks for what happens in it, never in `on_update`.

To put such a battle on the screen in a game of your own, use `andopy_gui.maker.war_match.Match`, as `skarnfall.py` does.

## Space simulation

Mode `"cosmos"` (`andopy_gui.maker.cosmos_play.Voyages`; the rules, without a window, are `andopy_gui.maker.cosmos`,
on `procibattle.universe`), kept in `"cosmos"`. (`"space"` is the simpler game: a designed ship, flown between systems.)

```python
from andopy_gui.maker import cosmos, project
p = project.new("games/lamps", preset="tallow")
st = project.cosmos_settings(p.data)       # p.data["cosmos"], with what's missing filled in
spec = dict(project.DEFAULTS_COSMOS_VOYAGE, name="The Long Way", seed=7, size=12, people="league", ships=["courier"],
            money=3000, begin="ship", par=30, story=[
                cosmos.step("visit", title="Tea first", who="Aunt Fen", say="You'll want tea before anything.",
                            text="Dock at {place}.", goal=["visit", "@near", 1], pay=300),
                cosmos.step("foes", title="Company", foes=[["fighter", "interceptor"], "Sid's lot", "reavers"])],
            end={"title": "Home", "text": "The kettle's still warm.", "who": "Aunt Fen", "say": "Well?", "money": 0})
u = cosmos.make(spec, st["peoples"])       # its procibattle.universe.Universe (peoples' names are changed until adjust())
cosmos.check(spec, u)                      # what's wrong with it, or couldn't be done there, in words: always look
cosmos.by_hand(spec, u)                    # its galaxy becomes spec["systems"] and spec["links"], to be changed
cosmos.gate(spec, 0, 5)                    # joins two systems, or parts them; first(spec, k) begins at another
st["voyages"].append(spec)
```

- `goal`: `story`, `money`, `jobs`, `kills`, `systems`, `species`, `landmarks`, `ships`, `races` (won), `pets`, `stations`
  (your own) and `territory` (systems you hold), with `count`, or `free`, which
  has no end and holds up nothing after it. `limit` is the minutes there are (0: any), `par` those for three stars.
- `begin`: `ship` or `foot` (in a town, with a ship on the pad). A story whose steps are all on foot (`gather`, `lore`,
  `landmark`, `build`) never leaves the ground.
- `story`: steps with `title`, `text`, `who`, `say`, `goal` ([what, which, how many]), `pay`, `gift` ({"money", "items"})
  and `foes` ([ships, name, whose]). `cosmos.STEPS` has what can be asked, `cosmos.choices(what, u)` which of it there
  is, and `cosmos.NEEDS` which feature a step is about. A place is `"@near"`, `"@town"`, `"@city"` (a cyber city),
  `"@race"` (the nearest with racing), `"@people:league"`, or its name; `{place}` in the words becomes its name. Besides
  flying and gathering there are `tame`, `cave`, `dig`, `clear`, `craft`, `hire`, `research`, `claim`, `seize`, `built`,
  `mech`, `steal`, `raised`, `race`, `won_race`, `city`, `friend`, `augment`, `prototype`, `genome`, `rebuilt`, `realm`,
  `annex`, `ally`, `stronghold`; `wake`, `lance`, `warp` and `beat_grey` for the hollow world; `prometheus` and `beam`.
- `off`: what the voyage does without, names from `procibattle.features.FEATURES`: `["cities", "racing", "mechs"]`. It's
  then neither sold, met nor offered. A quiet story on one world wants most of them off; a new voyage has them all.
  `cyber` changes `procibattle.cybernetics.SETTINGS`: `{"robots": 0.0, "trade": False}`; `hollow` changes
  `procibattle.hollow.SETTINGS`, in days (an hour each) but for `waves`: `{"grace": 1.0, "waves": 2}`.
- `systems` (None: made from `seed`, `size` and `people`): rows of `universe.SYSTEM` (`name`, `at`, `owner`, `star`,
  `danger`, `capital`, `worlds`, `stations`, `belts`), worlds of `universe.WORLD` (`name`, `kind`, `moons`, `towns`, and
  `city`: a cyber city's name, `""` for any, None for none, and `hollow`: whether it's the hollow world, one at most),
  stations of `universe.STATION` (`name`, `kind`, `world`: which it goes round, `makes`: up to four goods of a
  `factory`; with every station said by hand, give what's needed a factory somewhere). What's None is made up. The first
  system is where you begin; `links` are the gates, as pairs, and every system has to be reached.
- `ships`, `ship` (its name), `money`, `fit`, `cargo`, `pack`, `likes`, `wars`, `politics` (peoples fall out and make up)
  and `danger` (times as many reavers): how it begins.
- `st["peoples"]` changes the peoples for the whole game: {"league": {"name": "The Chandlers", "warlike": 0.1}}.
  `st["voices"]` says who sounds like what: {"Aunt Fen": ["elder", 12]}.

Scripts get `on_voyage(game, spec)`, `on_step(game, title)`, `on_dock(game, place)`, `on_land(game, world)`,
`on_system(game, name)`, `on_kill(game)`, `on_job(game)`, `on_found(game)`, `on_landmark(game)`, `on_species(game)`,
`on_lore(game)`, `on_sold(game, credits)`, `on_bought(game, kind)`, `on_voyage_won(game, stars)`, `on_lost(game)`,
`on_update(game, dt)`, `on_won(game)`, and `on_save`/`on_load`. Of the rest there are `on_tamed(game)`, `on_cave(game)`,
`on_dug(game)`, `on_cleared(game)`, `on_crafted(game, item)`, `on_raised(game, work)`, `on_mech(game, kind)`,
`on_stolen(game, kind)`, `on_claimed(game, kind)`, `on_seized(game, kind)`, `on_built(game, kind)`, `on_hired(game, job)`,
`on_research(game, tech)`, `on_race(game, kind)`, `on_race_won(game, league)`, `on_city(game, name)`, `on_friend(game)`,
`on_arrested(game)`, `on_crime(game, people)`, `on_augment(game, slot)`, `on_borg(game, who)`, `on_prototype(game, kind)`,
`on_genome(game, what)`, `on_realm(game)`, `on_annexed(game, system)`, `on_fell(game, system)`, `on_ally(game, people)`,
`on_woken(game)`, `on_lance_built(game)`, `on_lance(game, what)`, `on_warp(game, system)`, `on_grey(game, wave)`,
`on_world_lost(game)`, `on_world_retaken(game)`, `on_grey_beaten(game)`, `on_prize(game)`, `on_beam(game, kind)`, `on_clan_beaten(game, name)`,
and `on_note(game, what, which)` for whatever the universe notes. `game.allow("racing", False)` leaves a feature out from
then on. `game.u` is the Universe (`game.u.you` the player);
`game.speak(who, words)` has somebody speak, `game.tell(text)` puts a line in the news, `game.pay(credits, why)` pays,
and `game.send(ships, name, whose)` has ships come for you, if you're out in one.

Ships from a corvette up carry drones (`procibattle.drones`): `game.u.ship.drones = {"combat drone": 2}` gives some,
`drones.assign(ship, kind, job, n)` sets them to work, `game.sc.drones_out` (B in play) has them out or home. Crews (`procibattle.crew`) are
hired in harbours: `game.u.hire_many("gunner", 5)`, `game.u.ship.crew`, `ship.skill("gunner")`, `game.u.promote(hand)`.
Ships that follow (`procibattle.fleets`) are told what to do with `game.order_all("protect")` or
`game.sc.command("attack", wing, mover.id)`; `game.u.put(ship, 1)` and `game.u.form(1, "line")` make up wings.
A lost ship leaves you in a suit (`game.sc.suited`) or, from a big one, in a fighter. `game.sc.walk_out()` is a spacewalk from
any ship (`game.sc.may_walk()`: why not, or ""), `game.sc.walk_in()` the way back; `game.sc.bail()` does that, or takes a big
one's yacht: she stays yours, her crew aboard. Whoever's beating you may ask for your ship (`game.sc.demand`,
`game.sc.give_up()`, `game.sc.refuse()`), unless `"demands"` is in `off`; they leave you be after that (`game.sc.truce`).
`game.sc.abandon(mover)` has somebody else leave theirs, and an empty ship (`mover.empty`) can be claimed.
Marines take ships and stations: `game.sc.besiege(place)`, `game.sc.board(mover)`, `game.u.seize(place)`. The player can go
with them (P twice): `game.helm.go_along(True)`, or `game.helm.storm_in(True)` from a hangar in the Marauder (the kind
`"marauder"`, for sale at `game.u.marauder_at()`). Whoever dies aboard has lost, save and all: `game.ended == "slain"`, and
`on_lost(game)` runs. `game.helm.committed` is true while they're over there; nothing's saved meanwhile.
Building: `game.sc.build("factory", makes=["food"])` with a construction ship, `game.sc.make(craft, "fighter")` aboard
one or a carrier, `game.u.ruin(place)`.
Designs (`procibattle.designing`): `game.u.you.designs`, `game.u.buy_plans(kind)`, `game.u.take_apart(craft)`,
`game.u.lay_down(yard, kind)`; a hull of one's own is a kind, `designing.code("frigate", {"wings": 2}, "Long Night")`, kept
with `game.u.keep(kind, "league")`. Research: `game.u.you.lore`, `game.u.you.tech`, `game.u.begin("engine")`.
All that's the player's, anywhere (`procibattle.holdings`): `game.u.holdings(kind="war")`, `game.u.send(ship, place.id,
"patrol")`, `ship.habit = "trade"`, `game.u.transfer(hands, ship, station)` by pod, `game.u.hire_from(place, hand, ship)`,
`game.u.commission("platform", system, by=place.id)` (also "satellite", "mines" and every kind of station),
`game.u.set_lines(factory, ["food"])`. `game.helm.change_to(ship)` takes the player to another of their ships, shown;
`game.sc.change(ship)` does it at once.

A people of one's own (`procibattle.realm`), once there's a station of yours: `game.u.declare("Tern Hollow", colour,
"cut")`, `game.u.annex(system_id)`, `game.u.realm` (`"tax"` 0 to 3, `"fleets"`, `"mood"`), `game.u.aim(system_id)`,
`game.u.start_war("engine")`, `game.u.make_peace("engine")`, `game.u.ally("league")`; `may_declare()` and
`may_annex(i)` say why not, `""` if you can.

On foot, `game.land` (a `procibattle.outland.Outland`, or None): `land.caves_near()`, `land.go_under(site)`,
`land.come_up()`, `land.cave` (None outside), `land.pit(direction)` digs a bite of ground, `land.delve(p)` of a cave's
wall; `land.pets`, `land.feed(mob)`, `land.tell(pet, "follow" | "stay" | "rest")`, `land.free(pet)`, `land.mount`.

Mechs (`procibattle.mechs`): `game.u.mechs` are the player's own, dicts; `game.u.new_mech("heavy", "league")` gives one
(light, heavy, tank or builder), `land.set_down_mech(q)` stands it by the player, `land.climb(q)`, `land.mech` is the one
they're in, `land.add_mech("tank", "reavers", direction)` puts somebody else's there and `land.buy_armour()` is power
armour. `land.call_fire(place)` has their ship in orbit fire. `land.crater(direction, wide, deep)` digs a crater and
`land.burst(place, damage, wide, "you", 0)` is an explosion that digs its own; `land.fought(place)` and
`game.u.trouble(place)` (0 to 1) say how much fighting there's been, which slows building and mending. Ship-sized ones are
ships, kinds `"colossus"` and its carrier `"bearer"`; `game.helm.let_fall(ship)` drops the player in one, and
`land.settle_giant()` makes a base of it, or of its wreck (`procibattle.strongholds`; `land.may_settle()` says why not):
`game.u.strongholds()` are theirs, and `game.u.make_there(p, "tank")` has one build a vehicle or a small ship. Genome Corp's
hidden mech: `game.u.vault_at()`, `game.u.vault_lines()`; `game.u.you.more["genome"] = {"on": False}` leaves it out.

Cyber cities (`procibattle.cybercity`): `game.u.cities()` are the places that are one. While the player's in one,
`land.city` says where (`land.city.inn(land.p)` is x, y, z in its streets, `land.go_to(land.city.way(x, z))` takes them
somewhere) and `land.city.c` is its plan (`.doors`, `.cells`). `game.door` is the door they're behind, or None.
`land.crime(0.5, sure=True)` sets the police on them, `land.heat` is how much they're wanted, `land.contacts()` and
`land.talk_to("doctor")` are the people with stories, `game.u.rent_home(game.u.lodging(p, door, level))` gives them a
home, `game.u.purchase(("fit", "engine"), p)` buys as a shop does and `game.u.parcels` is what's been sent on.

Cybernetics (`procibattle.cybernetics`, `robots`, `automata`): `cybernetics.augments(game.u)` is what's in the player,
`cybernetics.salvage(game.u, "a seed")` gives them a part and `game.u.implant(p, part)` has a surgeon fit it;
`game.u.surgeon(p)` is `"clinic"`, `"alley"` or `""`, and `game.u.convert(p)` makes a full conversion borg of them. A crew
hand's `make` is `""`, `"robot"`, `"cyborg"` (worth ten marines) or `"borg"` (twenty). `game.u.snap(ship, hand)` has a robot
turn on its ship, and `game.u.impostor(p)` says whether there's something at a far-off place that isn't a person.
`game.u.you.more["cyber"]` holds the settings: `on`, `trade` (a borg's price), `chance`, `robots`, `rogue`, `impostor`,
`loiter`.

The hollow world (`procibattle.hollow`): `game.u.hollow` is what's known of it (`state`: `"asleep"`, `"awake"`, or `"grey"`
when they've taken it), `game.u.well()` the way in, over its pole, and `game.u.waken()` opens it, with 300 t of energy
modules and 60 t of circuits in ships that are there. `game.u.within_id` is the system inside it, where stations are built
as anywhere; `game.u.raise_base(ship, way)` puts a base on its ground, `game.u.arm_lance()` begins the lance out of what
the stations inside have, `game.u.lance_targets()` and `game.u.fire(what)` use it, and a Genome station inside takes the
whole world along when it leaps. `game.u.greys()` are the wings that come for it.

The Prometheus (`procibattle.prometheus`) is yours when they're beaten, unless `"prometheus"` is in `off`:
`game.u.prometheus()` is her Craft or None, `game.u.pocket(c)` how full her pocket is (a small ship takes 1 of 200, a medium
one 10), `game.u.on_pads(c)` who stands on her deck, `game.u.to_pad(o)` and `game.u.to_pocket(o)` move one between them, and
`game.u.beam(p, o)` sends a ship from a Genome station `p` with a `"gate"` module into her pocket, wherever she is. An end
screen says it's over, with a way on.

Racing (`procibattle.raceways`): `game.u.raceways(place)` are the courses raced from there, and
`game.enter_race(way, league)` takes the player to one (league 0, 1 or 2, or None against the clock) and back afterwards.
`game.race.heat` is the race: `.me.place`, `.me.laps`, `.standings()`. `game.u.racing()` holds what's been won and
the settings: `on`, `paint` (0 to 15), `wins` in each league, and `best` laps.

Genome Corp's station (`procibattle.arcology`, kind `"genome"`) is put together on the Station page:
`game.u.karyon()` is the one that's adrift, once found, `game.u.raise_module(p, "turret", (3, 0, 1), turn=2)` builds onto
one of yours, `game.u.leap(p, system)` takes it elsewhere, and `game.u.you.more["genome_plans"] = 1` lets the player build
them. Genome Corp's ships (`procibattle.genomeships`): one of each class that fights, kinds such as `"cruiser!genome"`, two of
them adrift in each galaxy. `game.u.strays()` is where, `game.u.stray_lines(i)` what the player's been told, and
`game.u.claim("fighter!genome", "aumbrel")` gives one. The scout, interceptor and fighter are suits: `game.u.stow(ship, suit)`
puts a ship of the same class in its arms, and it has the use of her guns, thrusters and shields. The others take four
small ships outside. Kind `"spacecar"` is their hover car, a small ship with a jump drive: landed, `land.walk_on(ship)`
has the player driving it (`land.mech["kind"] == "car"`). The same `"on": False` leaves them all out.

Working ships (`procibattle.workships`): each people's own miner, freighter and salvager (`workships.kind_of(people,
"mine")`, small to very large), and the `"pocket carrier"`, with four small ships in open clamps. A salvager's dock takes
wrecks: `sc.take_in(sc.salvage())`, then `u.dock_work(ship, "scrap")` or `"rebuild"` (80% of what she was). Police carriers
come for whoever's wanted (`u.crime(people, fine)`, `u.wanted(people)`, `sc.settle(people)`), and one with a pirate's ship
in her clamps can be bribed: `sc.bribe(sc.police(), share)`.

Ships can fly under water. Into the sea at up to 50 m/s does no harm (`deepspace.SPLASH`); faster costs shield and hull.
Under water `ship.deep` is the depth in metres and `deepspace.sea_pace(depth)` the top speed: 50 m/s to 10 km down, 30 to
20 km, 15 below. A ship can be set down on the bottom, but you can't step out there. Molten seas are deadly.

The radar (`procibattle.radar`, drawn by `andopy_gui.maker.cosmos_radar`): `game.sc.contacts()` lists what it sees, nearest
first, each with `stand` (`"foe"`, `"ally"`, `"neutral"`, `"yours"`, `"object"`), `name`, `far` and `at`. On the screen they
have boxes: red, yellow, blue, green and white. `game.sc.ping()` does what holding H does: a minute of seeing 250 km.

Prototypes (`procibattle.prototypes`): one of each class for each people, a kind such as `"cruiser!league"`, and the
Reavers' colony `prototypes.COLONY`. `PROTOTYPES[kind]` has her name and gift, `GIFTS[gift]` its title and what it does;
`game.u.grant(kind)` gives you one (None if somebody has her, or she's lost and not yet built again), `game.trick()` uses her gift.

To put such a galaxy in a game of your own, use `andopy_gui.maker.cosmos_game.Voyage`: its docstring shows
the calls.

## Climbing

Mode `"climb"` (`andopy_gui.maker.climb_play.Climbs`; the rules, without a window, are `andopy_gui.maker.climb`, on
`procibattle.crag`), kept in `"climb"`. It's played in a VR headset only: a flat screen shows the cliff, and says so.

```python
from andopy_gui.maker import climb, project
p = project.new("games/crags", preset="thrumble")
st = project.climb_settings(p.data)        # p.data["climb"], with what's missing filled in
spec = dict(project.DEFAULTS_CLIMB_CLIMB, name="The Chimney", rock="basalt", grade=3, tall=16.0, seed=8, hour="dusk")
c = climb.wall(spec)                       # its procibattle.crag.Crag: c.holds, c.ledges, c.crystals, c.grip(p)
spec.update({k: c.plan()[k] for k in ("holds", "crystals")})              # laid out by hand from here on
spec["holds"].append([1.2, 3.4, "jug"])    # x (right, from the middle), y (up) of where fingers go, in metres
climb.check(spec)                          # what's wrong with it, or that there's no way up past so high: always look
st["climbs"].append(spec)
```

- `rock`: granite, sandstone, limestone, basalt or ice. `grade` 1 (gentle) to 5 (fierce): how far apart the holds
  are, which kinds, and how the wall leans, unless `lean` says (metres out for each up; less than 0 is easier).
- `wide` (4 to 16) and `tall` (4 to 48), in metres. `hour`: dawn, day, dusk, overcast or night.
- `holds` [[x, y, kind]], of `crag.HOLDS`: jug, rail, horn, pocket, crack, or crimp, the small edge that tires hands
  (`tires`: how fast, 0 never). The next hold must be within about 0.95 m. `ledges` [y], `bumps` [[x, y, across the
  half, out]] (in, if less than 0), `crystals` [[x, y]]. None leaves any of them to the seed.
- `need` crystals before the bell counts, `falls` allowed (0: any), `limit` seconds (0: any). Stars: the bell, within
  `par` seconds (0: by the wall), and every crystal (or no falls, where there are none).
- `st["skin"]` (`""` is gloves) and `st["sleeve"]` are the hands.

Scripts get `on_climb(game, spec)`, `on_grip(game, hand, seconds)`, `on_slip(game, hand)`, `on_ledge(game, n)`,
`on_crystal(game, n)`, `on_fall(game, metres)`, `on_climb_won(game, stars)`, `on_lost(game)`, `on_update(game, dt)`,
`on_won(game)`, and `on_save`/`on_load`. `game.run` is the `climb.Run` (took, falls, got, ledge, high), `game.crag` the
wall, `game.say(text)` speaks.

## Backrooms

Mode `"backrooms"` (`andopy_gui.maker.backrooms_play.Wanders`; the rules, without a window, are
`andopy_gui.maker.backrooms`, on `procibattle.backrooms`), kept in `"backrooms"`. Seen from the eyes, on a screen or in
a headset.

```python
from andopy_gui.maker import backrooms, backrooms_play, project
p = project.new("games/below", preset="underhum")
st = project.backrooms_settings(p.data)    # p.data["backrooms"], with what's missing filled in
spec = dict(project.DEFAULTS_BACKROOMS_WANDER, name="Two Floors", seed=8, levels=["garage", "hotel"], size=2)
backrooms.problems(spec)                   # what's wrong with it, in words
st["wanders"].append(spec)
run = backrooms.Run(spec, clock=lambda: 1000.0)     # played with no window: run.step(dt, (dx, dz)), run.events
backrooms_play.play(p)                     # start="funrooms" or "poolrooms" (or ANDOPY_START): in by those
```

- `levels`, in turn: yellow, garage, tunnels, bricks, offices, hotel ([]: all six). `goal`: "escape", "find" (`count`
  lost things) or "survive" (`minutes`). `size`: how many chunks of 19 m off the way on is. `chances` before it's lost.
- `light`, `items`, `outages`, `batteries`; `creatures` at a time and how `sharp` they are; `fear`; `notes` of your own.
- `hours` till a level shifts, by the clock in UTC and not by time played; `luck`: of a hundred chunks, how many have a
  hidden way to a place without a number, `pools`, `playrooms` or `street` (`funrooms` False: never the playrooms). Each
  has `luck` to itself. On a computer they have an arch to the hub each (`hub` False: none, and no street): the run's then "aside", saved
  and not won.
- `anchors`: how often a reality anchor's found; `anchor_reach` chunks round it stay; `anchor_most`; `anchor_first`.
  Nothing else of a level is saved but which shift it was made in.
- `st["who"]` is who you are, as the hub's mirror has them; `game.who` in the game.

`game.clock` is one function that gives hours since 1970: give every player the host's, and they walk through the same
rooms. `game.funrooms()` is called once, when the player goes down the slide in the playrooms: on a computer that lets
them out in the hub's fun hall, as who they were. Override it to have something else at the bottom. Scripts get `on_wander(game, spec)`, `on_level(game, name)`, `on_took(game, kind)`, `on_note(game, text)`,
`on_worked(game, kind, n)`, `on_lamps(game, on)`, `on_lurker(game, kind, state)`, `on_caught(game, kind)` (who by; `"dark"`, or `"balls"` in the deep of the playrooms),
`on_anchor(game, at)`, `on_funrooms(game)`, `on_out(game, stars)`, `on_lost(game)`, `on_update(game, dt)`,
`on_won(game)`, and `on_save`/`on_load`. `game.run` is the `backrooms.Run`: bag, nerves, battery, level, world.
A level of your own is a class: `procibattle.backrooms.Level`'s module shows one.

## game.json

- `mode`: `"first_person"`, `"third_person"`, `"commander"` (top-down; you order units about),
  `"rpg2d"` (a 2D RPG), `"space"` (a space game), `"tower"` (tower defence), `"racing"`, `"platformer"`,
  `"table"` (cards and board games), `"titan"` (titan missions), `"voyage"` (planes and boats),
  `"tactics"` (turn-based battles), `"farm"` (farming), `"dive"` (submarines), `"fishing"`,
  `"railway"`, `"stealth"`, `"strategy"`, `"cosmos"` (a space simulation), `"climb"`
  (cliffs climbed by hand, in a headset only) or `"backrooms"` (endless rooms that shift): see above.
- `player`: `{"model": {asset, variant, seed}, "health", "speed", "attack": {"kind": "bolt"|"melee",
  "damage", "rate", "range"}, "viewmodel", "ward"}`. `ward` (first and third person, optional):
  `{"capacity": 45, "duration": 8.0, "cooldown": 12.0}`, a shield spell cast with G, the middle mouse
  button or WARD; it soaks hits until it breaks or fades. Scripts see `game.player.ward`
  (a `procibattle.shields.Shield`: `ready`, `up`, `value`, `cast()`).
- `army` (commander mode): `[{"name", "model", "count", "health", "damage", "range", "speed", "cost"}]`.
- `levels`: played in order. Each level has:
  - `name`
  - `generator`: `{"asset", "variant", "seed", "params"}`, any level asset (`project.LEVEL_ASSETS`:
    dungeon/dungeon, castle/castle, tomb/tomb, walkable/mall, arena/interior, region/medieval,
    landing/site, voxel/world, ...). Regions come as medieval, western, modern, cyber, norse, classical,
    eastern, bazaar, steampunk, gothic, wasteland and jungle; the variant is the ground (temperate, arctic,
    desert, jungle, wasteland...; None is the one that suits the setting). `params` are the asset's registry params. `voxel/world` is a world
    of 1 m blocks (andopy_voxel): variant hills, islands, mountains, plains or forest, params
    `{"size": "small"|"medium"|"large"}`; walkers step up a block at a time, foes and chests go on the
    surface, and the level's `voxels` is the andopy_voxel.World (scripts can `set` blocks in it, then
    call `game.digging.changed([(x, z), ...])` so walkers and drills catch up).
    Below freezing (`environment["temp"]`, or snow and blizzards) its still water turns to ice blocks
    and snow lies on the ground when the level starts (`game.block_ice`, a `voxel_level.Ice`). Walkers
    cross the ice and foes route over it, but it cracks through under foes and units (sooner under big
    ones, at once under tanks): they drop into icy water that hurts them until they swim out. It
    creaks under a player who stands still on it and then gives way; they swim slowly. The player's
    `warmth` works as on other cold levels (`hazards`): it drains in the open, in snow and blizzards and
    fast in the water, and comes back under a roof (no sky above) and by torches, lava and glowing blocks.
  - `encounters`: `{"on", "level", "difficulty", "density"}`. Foes, loot, keys and locked doors are
    placed by procibattle.
  - `environment`: `{"sky", "weather", "dark", "temp", "surface", "hazards"}`, each `"auto"` or a
    value (see Climate below).
  - `goal`: `"exit"`, `"objectives"`, `"all_foes"`, `"work"` (its `work_goal`; see Work above) or
    `"none"`.
  - `resources` and `work_goal`: rocks and herbs to scatter, and the work goal (see Work above).
  - `entities`: the things placed by hand.
- `scripts`: `["scripts/things.py", ...]`.
- `loot`: procedural weapons (see Loot weapons above).
- `work`: the pack, starting tools and items, and the speed of growing things (see Work above).
- `factory`: builder mode and machine speed (see Factory above).
- `ships`: the game's ship designs, the player's ship and what refits allow (see Ships above).
- `look` (first and third person, and space simulations, where `pixels` goes up to 640, everything's in texels, there's no
  `eye` or `blocky`, and `game.helm.looks_so(256)` changes it): `{"style": "standard"|"texel", "pixels": 96|128|192|256|384, "outlines":
  true, "eye": true, "blocky": 0}`. `"texel"` draws the level with texel splatting (andopy_texel: 3D pixel art
  from grid-snapped cube probes; `pixels` is the probe size, `eye` fills gaps behind things) lit by the sun,
  the level's placed lights and a lamp in dark levels. Still entities (props, exits, stations: a plain model,
  not animated) are splatted with the level, and put back where they go when a script moves or changes them
  (one that keeps changing is drawn as an actor); their hit flashes tint their splats. Creatures, people and
  the player stay smooth, or `blocky` 2-4 draws them at half, a third or a quarter of the resolution. Voxel
  levels, other modes and phones without the native library fall back to standard; the editor view is always
  standard. `game.texel_view()` gives the `maker.texel.TexelView` in use (its `.splatter`), or None.
- `editor`: the editor's own settings, no effect on the game: `{"keep_height": false, "max_jump": 1.5}`
  (when on, dragging a thing never moves it more than max_jump metres up or down).

An entity has these fields:
- `id` (unique in its level), `name`, `kind`.
- `model`: `{asset, variant, seed}`, or None.
- `pos`: `[x, y, z]` in metres, y up.
- `yaw`: degrees about y; 0 faces +z.
- `scale`
- `props`: settings for its kind.
- `script`: `"file.py:Class"`, or empty.
- `anchor`: empty, `"start"`, `"far"`, `"centre"` or `"spot:<name>:<k>"`. With an anchor, `pos` is an offset
  from that point.

Positions are put on the nearest floor when the level is played.

Each kind has these props (`project.ENTITY_KINDS` has the defaults):
- `prop`: solid
- `enemy`: health, damage, speed, range (over 3.5 m it shoots, and the shots can be dodged), aggro, gold, boss
- `npc`: role, lines, generated, shop, trade (and race, era, people for an alien trader)
- `pickup`: gold, heal, key, item, part (a ship part's blueprint), gear (a loot weapon)
- `chest`: gold, key, items
- `exit`: to (`"next"`, `"win"` or a level name)
- `light`: color, range
- `base`: team, health, trains, every
- `unit`: team, health, damage, range, speed
- `start`
- `rock`, `herb`: source, regrow; `plot`: crop, planted, wet; `animal`: animal, wander, young, ready;
  `station`: station, lit, recipes (see Work above)
- `machine`: machine, recipe; `belt`: length, fast; `rail`: length; `cart`: auto (see Factory above)
- `shipyard`: refit, sells, max_tier, dock (see Ships above)
- `lift`: stops (level names; empty for every level), labels ({level: button text}), prompt. USE asks which
  level and goes there with `game.travel(level)`, keeping the player as they are (a turbolift, a lift)
- `seat`: to, text. USE calls `game.on_seat(seat)` when the game sets it (titan_play takes the controls);
  otherwise it exits to `to` (empty: says `text`)

## Scripts

A thing whose script is `"things.py:Shrine"` is made with class `Shrine` from `scripts/things.py`.
Subclass the built-in kind and override hooks. Module-level functions are game hooks.

```python
from andopy_gui import maker

class Shrine(maker.Prop):
    def start(self):                  # once, when the level starts
        self.used = False
    def use(self, by):                # the player pressed USE (F) within self.reach (2.2 m)
        if not self.used:
            self.used = True
            self.game.give(heal=60)
            self.game.play("level_up")
            self.say("You feel better.")

class Gate(maker.Exit):
    def touched(self, by):            # something walked into it (within self.radius)
        if self.game.flags.get("lever"):
            super().touched(by)       # Exit: go to props["to"]
        else:
            self.say("It's shut.", every=3.0)

class Hermit(maker.Npc):
    def use(self, by):
        self.talk("Take this.", [("Thanks", lambda: self.game.give(gold=10)), ("No", None)])

def on_start(game): game.say("Find the lever.")
def on_level(game, level): ...        # each level (level.name, level.floor(pos), level.anchor("far"))
def on_update(game, dt): ...          # every frame
def on_won(game): ...
def on_save(game): return {"count": 3}    # plain data to keep in the player's saved game, beside game.flags
def on_load(game, data): ...              # that data, when they continue
```

Games save themselves (every 30 seconds, on a new level and on leaving) and offer Continue on the title
screen; `"saves": false` in game.json turns it off. The player, foes, chests, drops, doors, objectives,
`flags`, factories, dug blocks and a behaviour's plain attributes come back by themselves. State a script
keeps anywhere else (a module's variables) needs `on_save` and `on_load`. In a game of your own use
`from andopy_gui import saves`: `slot = saves.Slot("mygame")`, `slot.write(data, "Level 3")`, `slot.read()`
(None without a save), `slot.clear()`, and `saves.menu(slot)` in a title window, which returns "continue",
"new" or None.

Run on its own, a 3D or space game pauses on Esc, the II button or a gamepad's Start (`game.pause`,
`andopy_gui.pausing`; None in the editor, where Esc stops the play). Scripts' `update` isn't called while it's
paused; friends playing together don't wait.

Behaviour hooks: `start()`, `update(dt)`, `use(by)`, `touched(by)`, `handled(what, by)`, `hurt(amount, by)`, `died()`. Their
fields are `game`, `id`, `name`, `kind`, `props` (a copy), `pos` (numpy), `yaw`, `health`, `alive`,
`visible`, `clip` and `team`. Their helpers are:
- `say(text, every=None)`
- `talk(text, options)`
- `remove()`
- `distance(other)`
- `face(point)`
- `walk_toward(point, speed, dt)`, which follows the floor and goes round walls.

`Enemy` adds `awake`, `wake()` and `strike(target)`.

`game` has these:
- `say(text)`
- `dialogue(who, text, options)`
- `give(gold=, heal=, key=, item=)`
- `spawn(kind, pos, name=, model=, **props)`, which returns the behaviour.
- `spawn_unit(army_name, team, near=None, count=1)`
- `drop_pickup(pos, **props)`
- `play(sound, volume, pitch, at=pos)`, with procibattle sounds such as coin, door_creak, sword_hit,
  level_up, explosion and amb_*.
- `effect(name, pos, size)`: explosion, smoke, sparks, fire, impact, dust, debris, splash.
- `exit_to(level_name or "next" or "win")`, `travel(level_name or index)` (no screen between), `win(text)`
  and `lose(text)`.
- `flags`: a dict kept across levels, for quest state.
- `player`: health, max_health, gold, keys (a set), items, pos, yaw, alive.
- `entities`
- `people()`: the players who are up (one, but with friends), and `target_for(foe)`: whom a foe goes for.
- `together`: whether friends are playing.

## Playing with friends

First and third person, table, tactics, racing, platformer, tower, strategy and space simulation (cosmos) games have *Play with friends* on their title
screen (`"friends": false` in game.json takes it away). Nothing needs writing for it, but scripts should know this:

- Everybody runs their own copy of the game and its scripts. Only identical copies meet.
- **First and third person.** `use()`, `touched()` and what a `talk()` option calls run on the device of the player who
  did it. The thing's plain attributes and `game.flags` that change in there change for everybody, and `give()` gives
  to everybody. So write `self.used = True` and `flags["paid"] = True` as above, and it works for all.
- `start()`, `update()`, `died()`, `on_level()` and `on_update()` run on every device, each with its own
  `game.player`: `give()` there gives only to that one, so a reward in `died()` reaches everybody once.
- A foe's `update()` runs on the host's device alone. In it use `self.game.target_for(self)`, not `game.player`, and
  `self.strike(target)` or `target.hurt(n, self)`: the blow finds its way to the right device.
- Nothing to write for foes' shots and loose things: a shot flies on every device, and whether it hits is found out
  on that of the player it's meant for; a thing lies where whoever last held, threw or hit it left it.
- `shared(changes, who)` is called when a friend's doing changed a thing: play its sound or start its animation there.
- **Space simulation** (cosmos). Each device runs the hooks for what its own player did, so `game.pay()` in `on_kill()`
  pays whoever made the kill. The story's steps are everybody's: `on_step()` runs on every device. `game.send()` has
  ships come for one player, and everybody sees them; to send them once, do it only `if game.company is None or
  game.company.hosting`. `game.company` is None without friends; else it has `friends` (by seat: `system`, `place`,
  `ship`, `hull`), `name(seat)`, `race` and `progress()`.
- **Games in stages** (table, tactics, tower, strategy): every device plays the same moves and must come to the same thing. Hooks
  run on all of them, so use `game.luck` (a `random.Random` that's the same for everybody), never `random`, the clock
  or which device it is.
- `level`, with floor, walk, path, anchor, can_stand, clear_line and bounds.
- `objectives`
- `time`
- `key_names`: `{key id: shown name}`.

Script errors don't stop the game. They are listed in a window, and in the editor's Scripts tab.
