---
name: andopy-procgen
summary: Generated 3D game assets in Andopy: the bundled procibattle generator (vehicles, characters, creatures, weapons, towns, castles, malls, schools, stadiums, hospitals, dungeons, enemies, loot, regions, ships, planets, landings, terrain, skies, weather, effects, sounds, music, NPC talk, crafting) drawn with andopy_gui.procgen on OpenGL ES. Read before a 3D game needing assets without files.
---
# Generated assets: `andopy_gui.procgen`

Andopy bundles **procibattle**, a generator of low-poly textured models, and `andopy_gui.procgen`, which
draws them with `andopy_gui.scene` (read the andopy-scene skill for cameras, meshes and math). Models
are made in Python from an id, a variant and a seed, so the same seed gives the same model. No files
are needed. Textures (atlases) are painted on first use and cached on disk.

For a whole game with levels, foes, loot, people and a HUD already done, the game maker
(`andopy_gui.maker`, read the andopy-maker guide) may be all you need: it is built on this module.

```python
from andopy_gui import gl, procgen, scene

view = gl.window("Generated")
cam = scene.OrbitCamera(distance=12, pitch=25).attach(view)
things = {}

def draw(f):
    if not things:                                    # GL objects: make them inside draw
        things["tank"] = procgen.Rig(procgen.build("rts/tank", "heavy", seed=3), team="red")
        things["hero"] = procgen.Rig(procgen.build("characters/fantasy", "knight", seed=1))
    r = procgen.renderer()
    scene.clear((0.6, 0.7, 0.8, 1))
    r.begin(cam, f)                                   # lights and fog come from r.lights
    things["tank"].draw(r, scene.translate(-3, 0, 0), turn={"turret": f.time})
    things["hero"].draw(r, procgen.yaw_matrix(3, 0, 0, 180), clip="walk", time=f.time)
    r.end()

gl.run(view, draw)
```

## What there is
`procgen.kits()` gives `{asset id: [variants]}`. Main ones:
- RTS: `rts/tank` (light, medium, heavy, artillery, apc; parts hull/turret/gun), `rts/soldier`
  (rifle, rocket, mg, sniper, officer; clips idle/walk/run/aim/die), `rts/building` (hq, barracks,
  factory, refinery, gun_turret, ...), `rts/prop` (pine, oak, rock, crate, ...), `rts/plane`, `rts/boat`.
  Team colours: `Rig(model, team="blue"|"red"|...)`.
- Characters: `characters/fantasy` (knight, guard, archer, mage, rogue, cleric, barbarian, peasant,
  merchant, blacksmith, miner, farmer, herder, apothecary, healer), `characters/western`,
  `characters/modern`, `characters/cyber`. Pass `style="stylized"` to build. Clips: idle, walk, run,
  attack, hit, die (and wave, cast, work if you ask: `procgen.clips(model, ["idle", "walk", "wave"])`),
  and work clips mine, hoe, hammer, plant, tend, milk, shear, water, grind, stir, carry, push. They face +z.
- People of today and of every age: `characters/everyday` (tshirt, hoodie, suit, summer_dress, raincoat,
  gym, commuter, teacher, wheelchair...), `characters/children`, `characters/elders`, and
  `characters/heroes` (caped, masked, speedster, flyer, mastermind, henchperson...). `age="elder"` (toddler,
  child, teen, adult) works on any character; those under age have no weapons and no attack, hit or die
  clips. More clips to ask for: talk, sit_talk, phone, read, cheer, clap, point, shrug, think, dance, skip;
  heroes hover, fly, dash, landing, blast, slam. `items/everyday` and `items/mobility` are what they hold.
- Crowds: `from procibattle import people`; `people.crowd(12, seed, "town", "rain")` gives dicts
  (`clip`, `age`, `group`, `walks`...), `people.build(p)` the model. Settings: town, station, office,
  park, beach, school, gym, festival, party, garden, village, frontier, neon; weather: clear, hot, rain, snow.
- Creatures: `creatures/beast` (wolf, dire_wolf, fox, boar, bear, great_cat, giant_rat, lizard, drake),
  `creatures/humanoid` (goblin, orc, troll, ogre...), `creatures/undead` (skeleton, zombie, ghost...),
  `creatures/bug` (giant_spider, scorpion...), `creatures/slime`, `creatures/flyer`, `creatures/golem`.
  Clips idle, walk, run, attack, hit, die; `model.meta["voice"]` maps alert/attack/hurt/die to
  `(sound name, pitch)` for `procgen.play`.
- First-person weapons: `fps/magic` (staff, wand, orb...), `fps/melee`, `fps/gun`, `fps/bow`, `fps/tool`,
  `fps/fists`: arms and weapon, for `procgen.Viewmodel`.
- Rooms: `interior/room` (tavern, cottage, shop, smithy, chapel, bedroom; furnished; `cutaway="front"`
  leaves the south wall and ceiling off for a third-person camera). `model.meta["spots"]` has where
  people go: `door`, `keeper`, `hearth`, `seats`, `work`, `beds` (`[x, y, z, yaw radians]`). Also
  `interior/wall`, `floor`, `furniture`, `fireplace`, `stairs`, and `interior/entrance` (cave, crypt... ways down).
- Items: `items/melee`, `items/ranged`, `items/shield`, `items/magic`, `items/consumable`
  (health_potion, ...), `items/treasure` (chest, coin_pile, gem, ...), `items/tool` (pickaxe, hoe,
  watering_can, sickle, shears, milk_pail, tongs, mortar, herb_knife, healer_bag...), `items/resource`
  (ores, bars, coal, crops, seed sacks, milk, wool, herbs, draughts, bandages...), `items/headwear`.
- Places: `medieval/building` (cottage, tavern, smithy, chapel, market_hall, windmill, ...),
  `medieval/prop`, `forest/tree`, `forest/bush`, `forest/rock`, `forest/camp`, `town/...`, `city/...`.
- Dungeons: `dungeon/dungeon` (variants dungeon, crypt, prison, sewer, cave, mine; whole level),
  `dungeon/room`, `dungeon/door`, `dungeon/prop`. For a game, generate the layout yourself to get the map:
  ```python
  from procibattle import dungeon as layouts
  from procibattle.kits import dungeon as kit
  d = layouts.generate("crypt", seed=4, size=24)   # d.walkable(x, y), d.start, d.exit, d.rooms, d.distances(cell)
  level = kit.build(d, "level", cutaway="none", caps=False)   # cell (x, y) spans x*2..x*2+2 m, z likewise
  ```
- RTS battlefields indoors: `arena/interior` (bunker, foundry, ruins, cavern; `players=` 2 to 4). For a game,
  generate the arena to get its map and pathfinding (numpy only, fast enough to use while playing):
  ```python
  from procibattle import arena
  a = arena.generate(players=2, seed=7, style="bunker")   # on x, z in [0, a.size]; floor at y = 0
  a.starts[0]["pos"], a.resources                   # HQ sites (the first in the low-x, high-z corner), sites
  a.height_at(x, z), a.walkable(x, z)               # platforms are 2 m up, ramps between
  a.steer(pos, goal)       # the point to head for now (x, z): straight if clear, else round the walls
  a.sight_clear(p, q)      # walls and pillars block shots; a.image() is a minimap (RGB)
  level = procgen.Static(a.model())                # the level, in the rts atlas
  ```
- Castles and walkable buildings: `castle/castle` (fort, castle, fortress: walls, towers, gatehouse,
  keep, dungeons, secret tunnel), `castle/keep`, `walkable/medieval` (cottage, tavern, ... with every
  storey inside, stairs and doors); `cutaway_floor=` for a look inside; `procgen.nav(model)` walks them.
- Modern buildings: `walkable/modern` (office_block, office_tower, apartment_block, walkup, mixed_use;
  `floors=`, `furnished=`): lobby, open offices, meeting rooms, flats with kitchens and bedrooms,
  switchback stairs, lifts and a flat roof. `model.meta["lifts"]` lists each lift: `car` part (a slide
  joint, raise it with `joints={car: y}`), `stops` (the y of each floor), `doors` per floor (pairs of
  sliding leaves). `procibattle.floorplan.generate(kind, seed)` gives just the plan. Furniture alone:
  `modern/furniture` (desk_pod, sofa_3, bed_double, fridge, ...).
- Cyber megablocks: `walkable/megablock` (arcology, hab_stack, corp_spire, vertical_slum; 70 to 120
  storeys, 48 m square). Too big to build whole: `level=` is the first storey and `span=` how many, the
  same seed always giving the same storey. Storey kinds: street, mall, sky_lobby, hab, capsule, clinic,
  server, hydro, office, penthouse and the roof (landing pad, `spots["pad"]`); atriums through stacked
  malls and habs, escalators, express and local lifts. `meta["megablock"]` has `kinds`, `ys`, `heights`,
  `sky_lobbies` and `storeys`; `procibattle.kits.megablock.storey_at(variant, seed, y)` finds the storey
  at a height, so build what the player is near. Lifts as in modern buildings, plus `floors` (storeys per
  stop) and `base` (the stop the car is built at; the slide joint is relative to it).
  `megablock/shell` is the same tower from outside (neon atlas, a few thousand triangles, `roof` and
  `door` sockets): show it, then swap in storeys. `cyber/block` variant `arcology` puts one in a city
  block. Furniture alone: `megablock/furniture` (server_rack, capsule_stack, food_stall, ...).
- Pyramids and tombs (tomb atlas): `tomb/pyramid` (stepped, smooth, great; 54 to 90 m square) and
  `tomb/tomb` (rock_cut in a cliff, mastaba, sunken), built whole, inside and out, entrance toward +z.
  Sloping passages (3 m up over 6 m), a grand gallery, pit and false chambers, a burial chamber.
  Doors: `slab` and `portcullis` (slide joints), `secret` (a turning wall), `sealed` (`meta["seals"]`,
  collider, no joint: break it), granite plugs (`meta["plugs"]`). `meta["traps"]`: pit, spikes, darts
  (`emitters`), blade, crusher, boulder (`path`), each with a `trigger` rectangle, `parts` and `joints`.
  Spots: `entrance` (outside), `burial`, `loot`, `guard`; `meta["chambers"]` names the key rooms.
  `procibattle.kits.tomb.cutaway(m, level)` opens it from above; `tomb/outside` is the shell alone;
  `casing=` sets how much of a smooth pyramid's casing is left. Furniture alone: `tomb/furniture`
  (sarcophagus, canopic_chest, statue, shrine, funerary_bed, ...).
- Shopping malls (mall atlas): `walkable/mall` (strip: one storey of shops on a covered walkway;
  indoor: two storeys round a concourse, a centre court, a food court, a cinema, anchor stores,
  escalators, fire stairs, lifts; abandoned and dead_strip: the same run down), furnished, with a
  car park (`outside=False` leaves it off). `decay=` (0 to 1) runs any of them down: shutters,
  boards, broken glass, dead lights, debris; encounters there use the `dead_mall` pool.
  `meta["mall"]` has `shops`, `anchors`, `court`, `food_court`, `escalators` and `decay`; spots:
  `entrance`, `keeper`, `seats`, `work`. Furniture alone: `mall/furniture` (gondola, checkout,
  fountain, food_counter, cinema_seats, kiosk, trolley, ...).
- Schools (school atlas): `walkable/school` (elementary: one storey, infant classrooms, a hall
  with a stage, a playground; middle and high: two storeys, rows of desks, labs, lockers, a gym
  two storeys high with bleachers, an auditorium (high), the library upstairs, an outdoor court;
  college: three storeys, seminar rooms, a raked lecture hall you can walk up, faculty offices, a
  quad; abandoned: the high school run down), furnished, with a car park, a flag and a school
  bus (`outside=False` leaves them off). `decay=` (0 to 1) runs any of them down; encounters
  there use the `dead_school` pool. `meta["school"]` has `level`, `classrooms`, `offices`,
  `gym`, `cafeteria`, `library`, `big_room` and `decay`. Furniture alone: `school/furniture`
  (student_desk, chalk_board, lab_bench, lockers, bleachers, stage, lunch_table, slide, ...).
  Middle, high and college schools also have a sports field behind (`fields=False` leaves it
  off; `meta["school"]["field"]` is its extent).
- Sports (sports atlas): `sports/field` (american_football, soccer, baseball, hockey, track,
  tennis, volleyball, basketball, school_field: a track round football with soccer goals under
  the goal posts), marked out to real dimensions; `size=` school (bleachers, a fence, light
  poles), small_league (stands, a press box, floodlights) or major_league (two-tier bowl, roofs,
  big screens); `cover=` auto/indoor/outdoor puts it in an arena or not; `crowd=` 0 to 1 fills
  seats. Stand rows are walkable by aisles. `sports/pool` (public_outdoor, public_indoor,
  school_outdoor, school_indoor): `meta["water"]` gives each pool's rect, surface and floor for
  swimming. `meta["extent"]` is the site. Pieces alone: `sports/furniture` (soccer_goal,
  uprights, basketball_hoop, floodlight, starting_block, diving_tower, ...).
- Racing (sports atlas): `procibattle.racetrack.Track(style, seed)` (circuit, street, oval, kart,
  rally) is a closed track: `point(s, lateral)`, `yaw(s)`, `locate(pos)`, `under(s, lateral)` (the
  surface under a wheel), `ground(points)` (the land's height), `grid(n)`, `racing_line(class)`,
  `scenery(seed)` (placements), `image(size)` and `map_xy(pos)` for a minimap. `Racer` is an
  arcade car (`control(throttle, brake, steer)`; Race steps it), `Driver(track, racer, skill)` an AI
  (`drive()` gives the controls), `Race(track, racers, laps)` counts laps and places, with events
  from `pop_events()`. Models: `racing/track`, `racing/ground`, `racing/car` (formula, gt, touring,
  stock, kart, rally; wheels roll on `meta["joints"]` and steer with `Rig.draw(turn=...)`),
  `racing/gantry` (`lit=` 0-5 start lights), `grandstand`, `pit_building`, `billboard`, `marshal_post`,
  `light_tower`, `tyre_stack`, `podium`, `venue`. Sounds: loops engine_race, tyre_squeal and
  amb_crowd, plus car_crash, start_beep, start_go and crowd_cheer.
- Card and board game rules, no window or numpy: `procibattle.tablegames.BoardGame(RULES["chess"])` (chess,
  draughts, reversi, four in a row..., or a dict of your own: pieces and their steps, setup, what wins) with
  `moves()`, `play(m)`, `winner()` and `think(g, "steady")` for the computer's move; `TrackGame(rules, seed)` (dice
  and tokens on a path of spaces); `procibattle.patience.Patience(LAYOUTS["cells"], seed)` with `move`, `draw`,
  `undo`, `hint`, and `solve`/`fair_seed` for deals that come out; `procibattle.cardduel.Duel(lib, deck, foe_deck)`
  (creatures, spells and relics you make up with `card(...)`). All have `to_dict`/`from_dict` for saves.
- 2D platformers: `procibattle.platformer.generate(theme, seed, length, difficulty, movers)` (meadow,
  cavern, castle, frost, desert) gives a `Level`, proven playable by its planner: `grid` rows of tile
  characters (`#` ground, `I` ice, `X` stone, `B` brick, `$` bonus block, `U` used, `=` one-way
  ledge, `H` ladder, `^` spikes, `~`/`w` liquid), `entities` (start, goal, checkpoint, coin, gem,
  spring, platform, enemy, decor), `hit_block(c, r)` and `platforms(t)`. `Body(x, y)` is the player's
  physics in tiles (`step(dt, lv, move, jump, climb, platforms)` returns events: jump, land, bump,
  spring, hurt, dead); `Foe(e)` walks, hops, flies or shoots (`touch(body)`: stomp or hurt); `Bot`
  plays a level for attract modes. Art: `tileset(theme, tile)` (one image, `info["index"]` by
  name, `tile_name(lv, c, r)` says which), `render_tiles`, `backdrop(theme, w, h)` (parallax
  layers), `player_sheet(variant, tile)` and `enemy_sheet(asset, variant, tile)` (side-view
  Sheet2D sheets). Sounds: jump, stomp, bump, spring, gem.
- Cards, boards and puzzles: `procibattle.puzzles` (`sudoku(seed, clues)` with exactly one answer,
  `nonogram`, `jigsaw(image, cols, rows)` with RGBA pieces and `snap`, `picture()` to cut, `sliding`,
  `match3` whose `swap(a, b)` returns cascade steps, `gem_images`, `wordsearch`, `minesweeper`,
  `maze`); `procibattle.cards` (`deck`, `card_face(rank, suit, w, figures=True)`, `card_back`,
  `deck_sheet(w)` with `info["cards"][name]` rects, `game_card(title, text, cost, stats, art)`,
  `Klondike` with `cards_at`, `move`, `draw`, `undo`, `hint`, `play`); `procibattle.boardgames`
  (`Draughts`, `Reversi`, `FourRow`; `best(game, depth, blunder=)`). The `tabletop` kit: dice d4 to
  d20 (`face_up(model, matrix)`, a `roll` clip), chess, draughts, go stones, meeples, boards with
  `meta["squares"]`, hex terrain tiles, cards, chips, a table, `chess_set`. Sounds: card_flip,
  card_slide, shuffle, piece_tap, dice_roll, chips, match_chime.
- Cutscenes: `procibattle.cutscene` (`Timeline.add(shot, "cut"|"blend"|"dip")`; shots `orbit`,
  `dolly`, `crane`, `push_in(vertigo=True)`, `flyby`, `establishing`, `over_shoulder`, `two_shot`,
  `follow(actor)`, `track_flyover(track)`; `subtitle`, `cue`, `fade_in/out`, letterbox, `ground` to
  keep it above the land; whole ones: `intro`, `dialogue(a, b, lines, names)` with a `voice` cue per
  line, `track_intro(track)`). `procgen.Cutscene(timeline, on_cue=)`: `update(cam, dt, actors)` moves
  the camera and fires cues ("sound" cues play), `overlay(f)` draws bars, fades and subtitles after
  `ui.new_frame`, `skip()` on a tap. `apexridge_racing.py` opens each race with `track_intro`.
- HUD extras: `from andopy_gui import hud` draws on an ImGui draw list (`dl =
  imgui.get_foreground_draw_list()` after `ui.new_frame`): `crosshair(dl, centre, style, spread)`,
  `hit_marker(dl, centre, fresh, kill)`, `compass(dl, rect, yaw, things, origin)` (things: dicts with
  "pos", "label", "colour"), `radar(dl, centre, radius, yaw, origin, things, reach, sweep)`, `gauge(dl,
  centre, radius, value, lo, hi, red, label)`, `bar(dl, rect, fraction, ghost)`, `damage_arcs(dl,
  centre, radius, arcs)`, `marker(dl, cam, f, point, label, colour, distance)` (pinned to the edge
  when off screen), `damage_numbers(dl, cam, f, numbers)`, `cooldown`, `feed`, `keycap(dl, pos, "E",
  hint=)`, `status_icons(dl, pos, ["poison", ...])`. The bookkeeping is `procibattle.hud`'s:
  `DamageNumbers().add(pos, amount, "crit", target=)`, `GhostBar(value, max).set(v)`,
  `DamageArcs().add(from, me, amount)` then `.arcs(yaw)`, `Spread().kick()`, `Feed`, `Cooldown`;
  `.step(dt)` each one per frame. Yaw is a bearing (0 along +z, 90 along +x). `fps_crypt.py` uses them.
- Quests and talk: `procibattle.story`. `chain(seed, level, arc)` (relic, cult, heir, feud) gives a
  storyline: `cast`, `places`, `quests`, `talks` ({name: tree}), `endings`, `minion`, `villain`. A
  middle choice sends it one way or another. `state = story.new_game(chain, gold, stats={"charm": 2})`
  (flags, gold, items, rep, `state.journal`). `story.Conversation(tree, state)`: `.speaker`,
  `.text`, `.options` (skill-check odds in labels), `.choose(i)`, `.done`. Write trees by hand with
  `story.parse(script)` (`@node`, `Name: line | alt`, `> [if gold>=5] [do gold-5; set:paid] Pay -> n`,
  `[check charm 2 fail=n]`, `-> END`). `state.journal.notify("kill", target)` / "find" / "reach";
  `journal.log()`; `story.ending(chain, state)`. On screen: `from andopy_gui import talk`:
  `box = talk.Dialogue()`, `box.open(conv)`, `box.draw(f, dt, tapped)` (a line types out, keys 1-9
  answer), `box.take_events()`; `talk.journal(state.journal, pos, width)`; `talk.news(journal,
  hud_feed)`. `lanternwick_tales.py` is a whole story game on them; `rpg_village.py` puts
  hand-written quests and talk scripts on them, ticking objectives off with `journal.notify`,
  and voices its villagers by role (`voices.ROLE_KINDS`, `voices.PERSONALITY_MOODS`).
- Made-up voices: `procibattle.voices`. `lang = voices.Language(seed, style)` (soft, harsh, bright,
  round, hiss, sing): `lang.translate(text)`, `lang.name(seed)`. `voices.voice(kind, seed)` (child,
  woman, man, elder, giant, goblin, sprite, robot, ghost, beast), `voices.voice_for(name)`,
  `voices.cast(chain)` ({name: (Voice, mood)}). `sp = voices.speak(text, voice, lang, mood="angry")`:
  `.audio` (float32, 22050 Hz), `.made`, `.words`, `.chars_at(t)`, `.mouth(fps)`.
  `voices.emote("laugh", voice)` (giggle, sigh, gasp, hmm, yes, no, huh, ow, cheer, grumble, scream),
  `voices.blips(voice)`. Play samples with `procgen.play_samples(sp.audio)`. In a talk box:
  `talk.Dialogue(voices=talk.Voices(lang, voices.cast(chain), mode="speak"))` (or `"blip"`); the
  text types out in time with the voice; `Voices.emote(speaker, "laugh")`.
- Radio barks: `b = voices.Barks(voice, lang, lines=None, radio=True, moods=None, seed)` (lines
  {event: [lines]}, default `voices.BARKS`: select, move, attack, done, hurt, base, lost, ready,
  built, kill, win, lose; `{words}` filled in): `b.say("move")` -> Speech, never the same line twice
  running, made once and kept; `voices.radio(audio)` makes any audio sound like a handset. On screen
  `radio = talk.Radio(gap=6.0, priority={event: n})`: `radio.say(b, "hurt", "Tank", answer=False,
  rest=10.0, **words)` queues a line (dropped if something more urgent is on air or the speaker said
  it lately; synthesis runs on a worker thread), `radio.update(dt)` each frame, `radio.draw(f, pos,
  width)` the subtitle, `radio.mode` "speak", "text" or "off", `radio.asked` / `.said`. Used by
  `rts_skirmish.py`, `galactic_dominion.py`, `apexridge_racing.py`, `saltreach_isles.py`,
  `ashen_spiral.py` (plain voices: `radio=False`) and the maker space runtime (`game.hail(who, kind,
  event)`).
- Emergency (emergency atlas): `walkable/hospital` (clinic, community, general with a roof
  helipad, abandoned): an emergency department with an ambulance bay, imaging, theatres, wards,
  ICU. `walkable/station` (fire_volunteer, fire_station, fire_hq, ambulance_station,
  police_post, police_station): apparatus bays with the vehicles parked inside, bunk rooms and a
  fire pole, holding cells behind bars, a sally port. `decay=`, `furnished=`, `outside=`.
  `meta["hospital"]` (wards, er, theatres, helipad, vehicles) and `meta["station"]` (bays, cells,
  vehicles as `[part, variant]`, bay_doors, pole_at); abandoned hospitals use the
  `dead_hospital` encounter pool. Vehicles: `city/car` ambulance, fire_engine, ladder_truck,
  police_car, police_van (clips `lights`, `respond`, and `raise` for the ladder);
  `western/wagon` fire_wagon, prison_wagon, doctor_buggy; `medieval/cart` water_cart, cage_cart;
  `cyber/vehicle` med_hover, police_hover, fire_hover. Furniture: `emergency/furniture`.
- Regions: `procibattle.region.generate(style, era, seed, size=256, at=None)` settles a 2 km
  area (styles temperate, autumn, highlands, coast, desert, arctic, swamp; eras modern, western,
  medieval, cyber) with farms, villages, towns and cities, their landmarks (malls, schools,
  stadiums, hospitals, stations, castles, megablocks), roads and bridges. Regions at `at=(1, 0)`
  and `(0, 0)` meet seamlessly. `r.height_at(x, z)`, `r.type_at`, `r.water_at`,
  `r.settlements`; `r.chunk(ci, cj)` gives a 128 m chunk's ground Model and its placed
  instances (asset, variant, seed, params, pos, rot); `r.chunk_model(ci, cj)` is one prefab.
  Stream chunks round the player; build each instance once with a cache. `r.map_image()` is a
  minimap. Kit: `region/<era>` (variant = style) builds one chunk.
- Ships and spaceships: `walkable/ship` (cog, galleon, trawler, freighter, yacht, patrol) and
  `walkable/spaceship` (shuttle, freighter, corvette, explorer, derelict) are walkable vessels:
  modelled hulls, decks linked by ladders or stairs, furnished rooms, rigging and deck gear.
  Params: ship `furnished`, `sails`; spaceship `furnished`, `decay` (derelict is run down).
  `meta["ship"]` (waterline, length, beam, masts, gear) and `meta["spaceship"]` (ground, decks,
  door); spots `gangway` / `hatch`. Encounter pools `ship`, `modern`, `cyber`, `derelict`. Also
  `ship/furniture`, `ship/boat` (rowboat, sailboat, lifeboat, speedboat), `spaceship/furniture`,
  `spaceship/craft` (fighter, interceptor, pod, drone).
- Aircraft and boats: `procibattle.craft`. `craft.AIRCRAFT` (16: highwing, lowwing, biplane, floatplane,
  flying_boat, glider, fighter, airliner, cargo, light_heli, utility_heli, tandem_heli, gyrocopter,
  vtol, airship, balloon) and `craft.BOATS` (22: raft, dugout, outrigger, reedboat, longship, junk, dhow,
  kayak, canoe, dinghy, catamaran, rib, fishing, tug, ferry, motor_yacht, jetski, hovercraft, hydrofoil,
  skimmer, submarine, bioskiff) give sizes, speeds, rates, seats, `lands_on` and `sound`.
  `f = craft.Flight(kind, pos, yaw, ground=fn(x, z) -> (h, is_water), wind=(x, z))`;
  `f.step(dt, throttle, pitch, roll, yaw, lift)` returns events (takeoff, touchdown, stall, crash,
  splash); read `pos`, `yaw`/`pitch`/`roll` (degrees), `speed`, `altitude`, `state`. Helicopters
  hover at `lift` 0.5. `sea = craft.Sea(seed, state 0-6, wind=(from_deg, speed))`, `sea.height(x, z, t)`;
  `b = craft.Boat(kind, sea, pos=(x, z), heading, land=fn(x, z) -> height or None)`,
  `b.step(dt, throttle, rudder, dive)`: `x`, `z`, `y` (the water at it), `heading`, `pitch`, `roll`,
  `sail`, `state` (afloat, foiling, hovering, submerged, aground, swamped). AI:
  `f.step(dt, **craft.autopilot(f, altitude, heading))`, `b.step(dt, **craft.helm(b, heading))`.
  Models (`ship` atlas): `aircraft/plane`, `aircraft/helicopter`, `aircraft/lighter`,
  `aircraft/airfield` (runway, helipad, hangar, tower, windsock...), `boats/boat` (any BOATS kind),
  `boats/harbour` (jetty, pontoon, buoys, lighthouse, boathouse, slipway, crane). The nose is +z;
  draw with `procgen.Rig` at `yaw_matrix(x, y, z, yaw) @ scene.rotate_x(-pitch) @ scene.rotate_z(-roll)`
  (a boat at `y - meta["waterline"]`), `joints={p: angle}` for `meta["props"]`, `["rotors"]`,
  `["sails"]` and `rudder`. Sounds `engine_prop`, `engine_heli`, `engine_outboard`, `engine_boat`,
  `amb_sea`. `saltreach_isles.py` is an island-hopping game on them.
- Orbitals you walk through and land in: `walkable/orbital` (outpost, station, depot, habitat,
  derelict): octagonal decks, a hangar open to space at the front (+z; no wall or collider across
  the mouth, two or three decks tall) with landing pads, docking airlocks with collars on the
  flanks. Params `furnished`, `decay`, `look` (a fleet style). `meta["orbital"]` has the hangar
  (mouth x0/x1/y1/z), `pads` (pos, size, class small|large, clear headroom) and `docks`; spots
  `approach`, `entrance`, `pad_N`, `dock_N`, `hatch`. Part `bay_field` marks where to draw a force
  field. A station's large pad fits a `walkable/spaceship` shuttle. `fleet.faction(...)["interiors"]`
  gives refs in the faction's look. Also `orbital/furniture` (grow_rack, market_stall, ...).
- Underwater bases: `walkable/seabase` (outpost, research, mine, colony, derelict; params `furnished`, `decay`,
  `hull`) has rooms on legs joined by glass tunnels, a command deck and a moon pool; `meta["seabase"]` has `ground`
  (the sea floor's height) and `hatches`. `andopy_gui.maker.seafloor.Seafloor(model)` draws the sea outside one.
  From outside: `undersea/base`, `undersea/module` (15, snapping together at their "tunnel" sockets), `undersea/sub`
  (bubble, deep_diver, glider, crawler, tug, scooter, rov, bell), `undersea/equipment`, `undersea/vent`,
  `undersea/ground` and `undersea/patch`. The crew and divers are `characters/undersea`, their gear `items/diving`.
- Farm machinery: `farming/tractor` (classic, compact, utility, loader, row_crop, articulated, crawler,
  traction_engine), `farming/harvester`, `farming/handler`, `farming/implement` (plough, seed_drill, round_baler, ...),
  `farming/trailer`, `farming/horse`, `farming/equipment`, `farming/produce`, `farming/field` (8 m tiles) and
  `farming/patch`. `procibattle.kits.farming.rig("utility", "farming/implement:plough", seed=1)` hitches one up. The
  workers are `characters/farm`. `tansy_vale_railway.py` has them at work in the fields beside its line.
- Settlements of the intelligent races (`procibattle.settlement`, atlas `alien`):
  `settlement/building` (dwelling, hall, workshop, granary, shrine, tower, market, temple, landmark,
  port: a landing pad and control tower, scifi and space) and `settlement/prop` (lamp, well, totem,
  stall, crates, fire_pit, banner, fence), params `race` (furrian, horror, cybernetic, robotic,
  humanoid), `era` (tribal, modern, scifi, space), `floors`. Each race builds its own way: tents and
  thatch, membrane pods on bone ribs, plated blocks with grafted pods, stacked modules with solar
  panels, domes and gold crescents. Front +z, spot `door`, `meta["settlement"]`.
  `region.generate(style, era, race=...)` lays out their villages, towns and cities (their names,
  plants, temples, ports); `settlement.residents(region)` gives their folk in the streets
  (`alien/species` refs, roles townsfolk, trader, guard). Landing on a race's world
  (`space.planet(..., theme=race, era=...)`) shows their own ground and towns; `Landing.residents()`.
- Space: `procibattle.space.sky(preset, seed)` (deep, nebula, core, void, dust, cluster) gives
  `cubemap(size)` (dict px, nx, py, ny, pz, nz of RGB arrays), `panorama(width)` and `lighting()`.
  `space.planet(kind, seed)` (terran, ocean, jungle, desert, arid, ice, tundra, lava, toxic,
  barren, crystal, city, gas_giant, ice_giant): `texture()`, `render(size)` (RGBA, for sprites
  far off), `biome_at(lat, lon)`; `space.SURFACES[biome]` is the landscape and region style to
  land on. `space.star(kind, seed)`. `galaxy.generate(shape, seed, count)`: systems joined by
  warp lanes, factions, `route(a, b)`, `system(i)` (planets, moons, belts, stations, gates with
  orbits; `positions(days)`, `layout(scale)`), `sky(i)`, `map_image()`. Kit `space/`: `planet`,
  `star`, `asteroid`, `asteroid_field`, `station` (ring, spindle, outpost, shipyard, trade_hub,
  mining, research, derelict; `meta["station"]["docks"]`), `warp_gate` (ring, triad, arch, hex,
  derelict; clip `active`), `prop`, `system` (a whole system as one model). Planet and ring
  station clips `spin`.
- Landing: `procibattle.landing.Landing(kind_or_planet, lat=None, lon=None, seed)` picks a landing
  site on a rocky planet (or use `landing.sites(planet, n)`). `site.surface` is a cube-sphere LOD
  surface: `select(eye)` gives the patch keys to draw from that eye, `patches(keys)` their arrays
  (positions, normals, colours, indices, water) and `patch_model(key)` a model. Near the ground a
  flat region (`site.region()`, alien styles barren, rust, volcanic, toxic, crystal, frozen, dust on
  lifeless worlds) blends in: `site.chunk(ci, cj)`, `site.instances(...)`, `site.zone_model()` (the
  pad or colony with the ship), `site.ground(x, z)`. `site.descent(steps)` is a path from orbit to the
  pad (pos, look, altitude, stage), `site.view(step, w, h)` an RGB preview, `site.sky()`,
  `site.haze()`, `site.gravity`, `site.info()`. Frames: `to_local(p)`, `to_planet(p)`.
  Kit `landing/`: `formation` (boulder, outcrop, basalt_column, vent, crystal_cluster, crystal_spire,
  hoodoo, ice_spike), `flora` (bulb, tendril, glowcap, spire, fan), `outpost` (landing_pad,
  hab_dome, hab_module, greenhouse, comms_mast, solar_array, drill_rig, tank, colony), `site`.
- Alien wildlife: `procibattle.alien` gives each world of a theme its own species. Planets with life
  and nobody living there may have `planet.theme == "prehistoric"` (big lizards and bugs, ferns,
  cycads, mineral deposits); their landings use the `prehistoric` region style and
  `site.wildlife()` gives herds (`species`, `role`, `model` ref, `members` with `pos`, `yaw`,
  `individual`). `alien.roster(theme, world)` lists the species (name, label, role, stats);
  `alien.build(sp, individual)` and `alien.clips(model)` (idle, walk, run, attack, hit, die), or
  `registry.build("alien/species", theme, world, index=k, individual=n)`. `alien.register_foes(rows)`
  makes them rpg foes and an encounter pool `"<theme>-<world>"`. Kit `prehistoric/`: `plant`, `rock`,
  `mineral` (`meta["resource"]`, `meta["amount"]`), `nest`, `fossil`.
  Furrian worlds (`planet.theme == "furrian"`): three races of four-legged folk per world
  (`role == "folk"`) plus furred animals. Folk have hands and a culture; `alien.build(sp, n,
  caste=)` dresses one (worker, hunter, warrior, elder, chief), the held item is part `held_r`
  and a shield part `shield` (`meta["held"]`). `alien.clips(m)` adds the reared-up clips
  `beast.UPRIGHT` (idle_up, walk_up, run_up, attack_up, shoot_up, hit_up, die_up, rise, drop);
  any quadruped can use them. Foes: `"<id>-hunter"`, `"<id>-warrior"`, `"<id>-chief"`.
  Eras (`procibattle.civ.ERAS`: tribal, modern, scifi, space): `alien.roster(theme, world,
  era=)` / `species(..., era=)` dress the same races in uniforms, armour or space suits with
  guns, blasters and energy blades; `meta["era"]`, `meta["title"]` (soldier, trooper,
  marine...), `meta["ranged"]`. Settled planets can be races too: `planet.theme`, `planet.era`.
  Later-era foes are `"<id>-<era>-<caste>"`; asset param `era=`.
  Horror worlds (`planet.theme == "horror"`): biomechanical cosmic horror. Bodies borrow parts
  from other creatures (`sp["mismatch"]`), with eye clusters, tentacles, ribbed pipes, ribs and
  one odd limb (`alien.PARTS`, usable on any theme). Three folk races per world (seerfolk,
  huskfolk, mawfolk, wrongfolk; eras as above) plus six horrors. Kit `horror/`: `plant`
  (eye_stalk, vein_tree, ...), `rock` (ribbed_pillar, monolith, husk, ...); region style "horror".
  Cybernetic worlds (`planet.theme == "cybernetic"`): flesh and machine. Races graftfolk,
  chromefolk, wirefolk; beasts with optics, plates, vents, back arms (`alien.PARTS`: cyber_eye,
  plating, back_arm, ...; `sp["glow"]` lights them). Kit `cybernetic/`: `plant` (wire_tree,
  lamp_pod, ...), `rock` (scrap_heap, server_stack, pylon, ...); region style "cybernetic".
  Robotic worlds (`"robotic"`): machines all through. Races boltfolk, sparkfolk, framefolk;
  hauler, hunterbot, titan, drone, ... (parts head_box, chassis, joint_caps, power_core). Kit
  `robotic/`: `plant` (solar_tree, beacon, ...), `rock` (data_spire, walker_wreck, dome, ...).
  Humanoid worlds (`"humanoid"`): people upright on two legs, on `procibattle.figure`'s rig (plan
  "humanoid"; figure's bone names and clips idle/walk/run/attack/hit/die, folk also wave/cast/work).
  Races tallfolk, crestfolk, veilfolk, stoutfolk, lumefolk (alien skins and face decals; parts
  cranium, crest, head_horns, ear_fins, feelers, tendrils, gills, tail, ...), dressed per era in
  figure's clothes with helmets; wild brute, wildling, strider, lasher, hopper, glider. Kit
  `humanoid/`: `plant` (parasol_tree, spiral_tree, lantern_reed, ...), `rock` (standing_stone,
  stone_arch, monolith, statue, toppled_head, ...); region style "humanoid".
- **Fleets** (`procibattle.fleet`): race spaceships and orbitals in six styles (plated humans,
  sleek furrian, grown horror, augmented cybernetic, lattice robotic, crescent humanoid). `fleet.ship(cls, seed, style,
  trim, glow)` (fighter, scout, gunship, shuttle, freighter, miner, frigate, cruiser, carrier,
  colony; along +z, `meta["ship"]["stats"]`), `fleet.orbital(kind, ...)` (station, habitat,
  factory, shipyard, solar_farm, defense, depot, outpost; `meta["spin"]` rings). Kit `fleet/ship`,
  `fleet/orbital`. `f = fleet.faction(theme, world, "space", seed)` gives a race's faction with ship,
  orbital and crew model refs; `fleet.encounter(f, "patrol"|"raid"|"trader"|...)` ships with stats,
  pilots and a hail; `fleet.npc(f, "trader"|"bounty_hunter"|...)` name, lines, wares or bounty.
  `fleet.presence(galaxy, system)`: what orbits and flies in a system.
- **Shipyard** (`procibattle.shipyard as sy`): ship designs as JSON, for designers and upgrades.
  Standard: a class's hull with set slots (`sy.slots(d)`: weapon, turret, engine, reactor, shield,
  armour, utility, cargo, wings; size S/M/L by class); a slot takes its type at its size or smaller.
  `d = sy.stock(cls, style, tier=1)` (the fleet loadout; its stats are `fleet.BASE_STATS`),
  `sy.choices(d, "engine1", era, unlocked)`, `sy.fit(d, slot, part_id)` (a copy), `sy.validate(d, era,
  unlocked, credits, base)` (problems: fit, power, engine, era, credits), `sy.stats(d)` (hull, shield,
  speed, turn, power, weapons, dps, cost, threat), `sy.compare(a, b)`, `sy.refit_cost(a, b)` (sells back
  60%), `sy.build(d)` (model; `meta["slots"]` positions). Parts `sy.PARTS` ("thruster_m2": family, size,
  tier Mk I-III). Voxel: `v = sy.VoxelShip.stock(cls)`; `place/paint/erase(cells, kind, mirror)`,
  `add_part(id, cell, facing)`, `skin(side)`, `undo/redo`, `count()` vs `cap` (per class, no slots);
  kinds hull, armour, glass, thruster, reactor, cargo...; `v.design()` / `VoxelShip.load(d)`, `v.vox()`.
  Kit `shipyard/ship` (tier, mode standard|voxel), `shipyard/part`.
  The designer UI is `andopy_gui.shipyard`: `yard = shipyard.Designer(view, ui, design, rules, on_done)`,
  then `yard.frame(f)` each frame (False once Done/Buy or Cancel; `on_done(design, cost)` or `(None, 0)`).
  Its panel lists slots with a part picker and the stats' change, or voxel tools (turn, place, paint,
  erase, part; brush, mirror, coat, undo). Taps on the ship pick slots or edit voxels.
  `shipyard.Rules.editor()` allows everything free; `Rules.game(base=ship, credits=n, unlocked=ids,
  era="scifi", max_tier=2)` is a paid refit of the player's ship: parts already on it stay allowed, and
  Buy waits for a ship that flies and credits to pay. `yard.extra = fn(f)` adds ImGui windows. See
  `ship_designer.py`; maker games use it for their Ships tab and shipyards (andopy-maker).

## Models from other programs (.glb, .gltf, .fbx, .obj)
```python
from andopy_gui import bringin
robot = bringin.rig("robot.glb", height=1.8)       # inside draw: a procgen.Rig with its clips
robot.draw(r, scene.translate(0, 0, -5), clip="walk", time=f.time)
```
The file isn't loaded each time: it's made into a program, `robot.py` beside it, that builds the model, and that is what
the game uses from then on. Edit it freely, delete it to have it made again. Such a file is also how to write a model
by hand (`procibattle.made`; its docstring has an example):
```python
from procibattle.made import Made, show
COLOURS = {"iron": ("metal", (0.2, 0.2, 0.22)), "flame": ("lit", (1.0, 0.8, 0.3), 1.0)}    # material, colour, glow
def build():
    m = Made("lantern", COLOURS, smooth=40)        # edges under 40 degrees are shaded round
    body = m.part("body")
    for x, z in ((-0.08, -0.08), (0.08, -0.08), (0.08, 0.08), (-0.08, 0.08)):
        body.box((0.01, 0.2, 0.01), "iron", at=(x, 0.13, z))        # also cylinder, lathe, ball, prism, flat, mesh
    body.ball(0.03, "flame", at=(0, 0.12, 0))
    return m
if __name__ == "__main__":
    show(build)                                    # a window to turn it about in
```
- `procibattle.made.register("lantern.py")` puts it among the assets as `mine/lantern`, for `procgen.build`.

Round, melted or carved shapes are easier in clay (`procibattle.clay`), a step at a time, where later steps cut into
earlier ones. It's also what the hub's workshop writes, one `.py` a piece in `vrworlds/pieces`:
```python
from procibattle.clay import Piece

p = Piece("mug", {"glaze": ("paint", (0.2, 0.4, 0.7))}, grid=0.004, block=0.01)      # grid: how fine clay is, metres
body = p.part("body")
body.can((0, 0.05, 0), (0.035, 0.04, 0.10), "glaze")           # its middle; radius below, above, height
body.can((0, 0.06, 0), (0.031, 0.036, 0.10), how="cut")        # also how="paint", or "hard" for sharp edges
body.stroke([(0.038, 0.08, 0), (0.07, 0.05, 0), (0.038, 0.025, 0)], 0.006, "glaze", melt=0.004)
# also ball, box, blocks (cubes), smooth, pull, mesh
build = p.made                                                 # so the file's an asset like the others
```
- On a PC: `andopy import robot.glb --height 1.8 --show` (`--up z` for one lying on its back, `--colours` for plain
  colours instead of pictures, `--triangles N`). It says what it found and how near the result is.
- Boxes, cylinders, lathes, balls and prisms in the model become calls with numbers to change; moulded shapes stay as
  packed points. Joints, soft skins and clips come along; face morphs, clips that change a part's size, see-through
  blending and glow pictures don't. .fbx: 7.0 (2010) and later; open older ones in Blender.

## Drawing
- `procgen.Static(model)`: everything in one mesh per atlas. Cheapest: scenery, buildings, levels.
  `procgen.Static.merge([(model, matrix), ...])` bakes many placed models (a forest, a village) into one.
  `procgen.Static.copies(model, matrices)` does it with numpy for many copies of one model (hundreds of
  trees in milliseconds); keep one per stretch of ground and leave out those behind the camera (`bounds`).
  `procgen.Static.many([(model, matrices), ...])` is for many copies of several, still one mesh per atlas.
- `procgen.Rig(model)`: parts that move, all drawn in one go. `rig.draw(r, matrix, clip="walk", time=t)`
  plays a clip; `joints={"leaf": -1.5}` moves parts along the model's joints (door leaves, chest lids,
  spikes); `turn={"turret": radians}` turns a part about its y axis. Share one Rig between many
  characters of the same look and draw it at each one's matrix.
- `procgen.renderer()`: `begin(camera, frame)`, `draw(mesh, matrix, texture, tint, glow)`, `end()`.
  `r.draw(scene.Mesh.sphere(), m, None, (1, 0.8, 0.3), glow=1)` draws a plain glowing shape (bullets, sparks).
  Set the light before begin: `r.lights.sun_dir, .sun, .ambient`, `.fog, .fog_near, .fog_far`
  (fog_far 0 means no fog) and up to 8 point lights `r.lights.points = [(pos, color, range)]`; with more,
  `r.lights.nearest(all_lights, camera_pos, 8)` keeps the closest.
- `procgen.yaw_matrix(x, y, z, yaw_degrees, size)` places most things. Bounds: `static.bounds`, `rig.bounds`.
- `procgen.sockets(model)`: world positions of named points, e.g. every `".../light"` of a dungeon's
  torches and braziers; `rig.sockets(matrix)` for a placed rig.

## Loading screens
Generating takes seconds on a phone. Write the setup as a generator that yields `(fraction, "what's next")`
and let `procgen.Loader` run it a little each frame behind a progress bar:
```python
def make_world():
    yield 0.0, "Raising the hills"
    things["land"] = procgen.Terrain(procgen.landscape("hills", seed=4))
    yield 0.5, "Building the village"
    ...

def draw(f):
    if "loader" not in things:
        things["loader"] = procgen.Loader(make_world(), "Generating")
    if not things["loader"].run():               # about 50 ms of work a frame
        things["loader"].screen(f, ui, note="Everything is generated, nothing is loaded")
        return
```
`loader.window(f)` draws only the window (between `ui.new_frame` and `ui.render`). An error in a step is
raised again with a note naming the step.

## World: sky, weather, terrain, water
- `sky = procgen.Sky("day"|"dawn"|"dusk"|"night"|"overcast"|"storm", seed)`: `sky.apply(r.lights)`
  before begin (sun, ambient, fog), `scene.clear(sky.clear_colour)`, then `sky.draw(r)` first after begin.
- `andopy_gui.clouds`: clouds to fly through, over a flat world. `layer = clouds.Layer(base=420.0, top=640.0,
  cover=clouds.cover("day"), seed=3)` (metres; cover 0 to 1); each frame `layer.step(dt)`, then
  `layer.apply(r.lights, cam.position)` after the sky and the weather and before begin (fog inside a cloud, less sun
  under one), and `layer.draw(r)` after everything solid. `layer.thick(at)` is 0 in clear air to 1 deep in a cloud,
  for hiding from radar, icing or rain.
- `w = procgen.Weather("rain", seed, box=(40, 20, 40))` (clear, drizzle, rain, storm, snow, blizzard, hail,
  fog, sandstorm, ashfall, embers, autumn): `w.step(dt, cam.position)`, `w.apply(r.lights)` after the sky,
  `w.draw(r)` last. `w.preset["sky"]` names the sky to go with it, `["ambient"]` a sound loop, `["wet"]`
  how wet; `w.struck` is True on a lightning frame.
- `land = procgen.landscape("hills", seed, size=64, cell=2.0)` (plains, hills, mountains, island, canyon,
  dunes, swamp, tundra): `land.height_at(x, z)` (arrays too), `land.heights` (edit them and make a new
  `type(land)(heights, land.cell, None, None, land.palette)` to flatten a village in),
  `land.scatter(...)`. Draw with `procgen.Terrain(land)`. `procgen.Water(width, depth, level, centre)`
  is an animated water plane: `water.draw(r, time)`.
- Snow that settles, ice on ponds and slippery ground: `andopy_surface` (read the andopy-surface guide):
  `surf = andopy_surface.Surface.from_landscape(land)`, `surf.step(dt, "snow", temp=-8)`,
  `andopy_surface.Cover(surf).draw(r)` after the terrain, `surf.at(x, z).grip` for movement.
- Pixel art whose pixels stay put as the camera moves: `andopy_texel` (read the andopy-texel guide) splats
  a `tx.Scene` of Statics into world-space texels; actors go on top with `splatter.actor_renderer()`.

## Effects, decals, sprites
- `fx = procgen.Effects()`; `fx.spawn("explosion", pos, size)` plays once; `fire = fx.spawn("fire", pos,
  1.5, hold=1e9, anchor=0)` loops until `fx.stop(fire)` (smoke, dust, sparks, debris, impact,
  muzzle_flash, splash, scorch, tracer too). Each frame `fx.step(dt)`; `fx.draw(r)` after the opaque things.
- Force fields: `bubbles = procgen.Shields()` draws `procibattle.shields.Shield`s as blue hex-grid ovals.
  `ward = shields.Shield.spell(45, duration=8, cooldown=12, radii=(0.8, 1.1, 0.8), centre=(0, 1, 0))`,
  `ward.cast()`; a ship's: `shields.Shield.ship(capacity, radii=r, centre=c)` with
  `c, r = shields.fit_box(*static.bounds)` (unseen until hit). `left = bubbles.strike(shield, matrix,
  damage, source=pos)` returns what gets through; `shield.hit(direction, strength)` only lights it. Each
  frame `shield.step(dt)`, `bubbles.step(dt)`, `bubbles.react(shield, matrix, fx)` (sounds, shield_flare
  and shield_break effects), then `bubbles.draw(r, shield, matrix, visible=0.14)` after the opaque things.
- `marks = procgen.Decals(["blood_splat", "scorch", "puddle"])`; `marks.add(name, x, z, y, size)` lays one
  on the ground (`normal=` for walls); `marks.draw(r)`. Old ones go past `limit`.
- `procgen.SpriteSheet(frames, blend="alpha"|"additive")` and `r.sprites(sheet, centres, sizes, frames,
  colors, axis=None, anchor=0.5)`: camera-facing pictures (`axis=(0, 1, 0)` keeps flags and trees
  upright); `r.quads(sheet, corners, ...)` for pictures on any four points.
  `procgen.image_texture(rgba)` makes a texture of any picture, e.g. `procgen.emblem_image(seed)`,
  `procgen.flag_image(seed)`, or procibattle's `ui.selection_circle(...)` and `ui.marker(...)`.
- Sprite sheets are GL textures: make them (and Effects, Decals, Weather draws) inside draw or a Loader step.

## Sound and music
`procgen.play("sword_hit", volume, pitch, at=pos, camera=cam)` plays a generated sound where `at` is: it
fades with distance (silent past `reach=35` metres) and stays there while the player turns and walks. In a headset it's
heard all round, behind and overhead too; on a screen from its side. `at` may be a point, or something that moves: a
thing with a `.pos`, a dict with `"pos"`, or a function giving a point. `play_samples(data, at=, camera=)` too: a voice.
`loop=True` returns a voice to `.fade(0.0, seconds)` or `.stop()`.

`from andopy_gui import ears`: `steps = ears.Steps(cam)`, then `steps.step(id(foe), foe.pos, "footstep_stone")` for
everybody each frame, for footsteps you can hear behind you. `hums = ears.Hums(cam, reach=120)`, then
`hums.update([(key, "engine_race", car.pos, volume, pitch), ...], dt)` for engines: the nearest four are heard, their
pitch falling as they go past; `hums.stop()` at the end. A `talk.Voices` with
`.where = lambda speaker: {"at": place, "camera": cam}` speaks from where people stand.
Names: footstep_grass/stone/wood/gravel/water, sword_swing, sword_hit, flesh_hit, hurt, death_cry,
growl, howl, roar, magic_bolt, spell_cast, fireball, explosion, gunshot, coin, pickup, potion_drink,
chest_open, door_creak, quest_complete, level_up, ui_click, ui_confirm, ui_error, thunder (close: a
crack and a roll), thunder_far (a low rumble), and loops amb_forest, amb_rain, amb_rain_roof (rain heard
from under a roof), amb_wind, amb_tavern, amb_dungeon, amb_cave, amb_fire, amb_night...
(`procibattle.sfx.SOUNDS`).
`ws = procgen.WeatherSounds(volume=0.8)` mixes weather sound: each frame
`ws.update(dt, rain, wind, sheltered, muffled)` (all 0-1) fades rain outdoors into rain drumming on the
roof as `sheltered` rises, wind, and quietens it all when `muffled` (underground); `ws.thunder(metres)`
plays thunder after the time sound takes to come that far (343 m/s): a crack close by, a rumble far off.
`music = procgen.Music("village"|"tavern"|"dungeon"|"exploration", seed)` renders in the background and
starts when ready: call `music.update()` each frame, `music.stop()` to fade it.
`tune = procgen.AdaptiveMusic(mood, seed)` (battle, stealth, boss, dungeon, exploration, village,
tavern) plays `procibattle.adaptive` stems together, in time: `tune.set(rest)`,
`tune.threat(adaptive.danger(near=, attacking=, spotted=, health=))` lifts it (held, then easing back),
`tune.calm()`, `tune.stinger("rise"|"hit"|"alert"|"victory"|"defeat")` on the next bar; call
`tune.update(dt)` each frame (it returns beat, bar, layer and stinger events); `tune.layer`,
`tune.intensity`. `fps_crypt.py` and `rts_skirmish.py` use it. Without audio (a desktop) these
quietly do nothing (the conductor still runs). Sounds and atlases are cached on disk per procibattle revision.

## First person, LOD, wrecks, walkable floors
- `staff = procgen.Viewmodel("fps/magic", "staff", seed=2)`: `staff.play("cast")`, `staff.update(dt,
  moving)`, `staff.busy` while a clip plays, `staff.draw(r)` last (over everything, at the camera), and
  `staff.socket(r, "focus")` for where a bolt starts. Use `scene.Camera(near=0.03)`.
- `cab = procgen.Cockpit(vehicle_model)`: the view from a vehicle's own seat (cars, trucks, planes, helicopters,
  boats, trains, mechs, titans, spacecraft), or `procgen.Cockpit("cockpit/car", "gt")` by name (car, truck,
  aircraft, boat, train, mech, spacecraft). Each frame `cab.seat(camera, matrix, turn=0.0)` with the vehicle's
  matrix, draw the world without the vehicle, then last `cab.draw(r, speed=41.0, rpm=0.6, steer=0.3)`;
  `cab.leave(camera)` when the view changes. `cab.values` lists what it shows: right and nose up are positive,
  m/s, metres and radians, the rest 0..1. An Andopy yaw grows to the left, so `heading=-yaw`.
  `pictures={"map": texture}` puts a `scene.Texture` on a screen (`cab.model.meta["screens"]`). ValueError when
  nothing goes with the vehicle (a canoe). `apexridge_racing.py` and `saltreach_isles.py` use it.
- `procgen.Lod(model, ratios=(1, 0.45, 0.2), distances=(40, 90), rig=True)` draws fewer triangles far
  away; build the chain once with `procgen.lod_chain(model)` and pass `chain=` to share it.
- `procgen.wreck(model, seed)` is a burnt, broken copy for destroyed vehicles and buildings.
- `grid = procgen.nav(room_model, cell=0.25, agent_radius=0.3)`: the walkable floor. `grid.node_at(x, y, z)`,
  `grid.nearest(...)`, `grid.centre(n)`, `grid.is_walkable(x, y, z)`, `grid.path(start, goal)`.

## Work: gathering, crafting and skills
`from procibattle import work` is data for mining, smithing, farming, husbandry, herbalism and healing:
`work.Skills()` (xp and levels 1-30, `add` returns a new level), `work.Inventory(capacity)` (`add`,
`take`, `count`, `craft(recipe, skills)`), `work.gather("iron_vein", skills, rng, tool="pickaxe")`
(what one break yields), `work.SOURCES` (rocks, herb patches), `work.CROPS` and `work.crop_stage`,
`work.ANIMALS` (invented breeds and their produce), `work.STATIONS`, `work.RECIPES`, `work.shop(prof)`.
`work.RESOURCES[name]["model"]` is the `(asset, variant)` to build. `work.activity(name)` gives the clip,
the sound per stroke, a nearby loop and a done sound for an activity, station, source, recipe or animal:
`a = work.activity("anvil")`, then play `a["clip"]` and `procgen.play(a["sound"])`. `work.icon(name, 32)`
draws skill, resource and tool icons (RGBA numpy); `work.icon_sheet(32)` puts them on one sheet.
In the world: `asset, v = work.world_asset("iron_vein")` gives the kit asset to build: `work/rock`
(`stage="whole"|"cracked"|"rubble"`), `work/herb` (`picked=True`), `work/crop` (`stage="seed"`...`"ripe"`,
`"wilted"`), `work/field` (`cells`, `rows`, `wet`; `meta["cells"]` where crops go), `work/animal` (clips
idle, walk, run, eat, hit, die; `young`, `shorn`; `meta["voice"]["call"]`) and `work/station` (clips idle and
work; `lit`; sockets `in` and `out`). Each has `meta["spots"]["work"]`: `[x, y, z, yaw]` places to stand.
Work sounds: pick_rock, rock_break, chop, dig, anvil, quench, bellows, saw, bubble, pour, grind, snip,
milk, harvest, craft_done, skill_up; animals moo, baa, cluck, snort; loops amb_farm, amb_forge, amb_mine.
Factories: `from procibattle import factory as F`; `f = F.Factory()` is a grid of 1 m tiles;
`f.place("drill", x, z, F.EAST)` (belt, fast_belt, drill, furnace, assembler, crate, hopper, splitter;
`F.PIECES[kind]` = label, size, cost, what), `f.deposits[(x, z)] = "copper_vein"` puts ore under a drill,
`f.step(dt)` moves belts and runs machines, `f.made` counts what they made, `f.shape(belt)` says
straight/left/right and `F.path_point(shape, s)` where an item at s (0..1) sits on it. Models:
`factory/belt` (variants belt, fast_belt; param shape; joint "track" to scroll; `meta["top"]`, `slat`) and
`factory/machine` (drill, furnace, assembler, crate, hopper, splitter; param lit; spin joints, clips idle
and work). Rails and carts: `f.place("rail", x, z)` (rails beside each other join; `f.rail_shape(rail)` is
straight/corner and a dir), `c = f.add_cart(x, z, F.EAST)` runs to the line's end, loads and unloads
there (`auto` shuttles; `c.push()`, `c.position()` (x, z, yaw), `c.cargo`); models `factory/rail` (param
shape straight/corner) and `factory/cart` (param load; wheel spin joints; `meta["seat"]`). For big
works, `Factory(belts=andopy_belts.engine())` steps the belts in native code (None where it's missing).
2D: `from procibattle import sprites2d`; `img, info = sprites2d.sheet("factory/belt", "belt", "topdown",
ppm=28)` renders an asset's clips and states (rock stages, crop stages, belt corners, cart loads, unlit
furnaces...) as rows of one sheet, with a column for each turn (r0, r90, r180, r270; eight directions
for animals). `info["animations"][row]` is {"row", "frames", "fps", "loop"}; `info["cell"]` and
`info["anchor"]` (the model's origin in a cell). `rows=[...]` and `directions=[("r0", 0)]` render less.
Top-down, +x is right and +z down, so a piece facing dir uses column `(4 - dir) % 4`. Make a texture with
`procgen.image_texture(img)` and draw cells with `dl.add_image(tex.id, p0, p1, uv0, uv1)` (v runs up:
row r spans v 1 - r*h/H down to 1 - (r+1)*h/H). `factory_2d.py` does all of this.
`procgen.Sheets2D(ppm=28)` does it for you: `.get(asset, variant, rows, directions)` is a `Sheet2D`, or
None while a background thread still draws it (cached on disk after); `sheet.draw(dl, row, x, y, scale,
column, frame)` puts a cell's anchor at a screen point, `draw_turned(..., clockwise)` turns it to any
angle, `frame_at(row, t)` animates. `procgen.sheet2d_image(...)` is the image and info, made at once.

2D role-playing games: `from procibattle import jrpg, battle`. `w = jrpg.world(seed)` is an overworld,
towns and dungeon floors (`w.maps[id]`, each a `jrpg.Map` of 0.7 m tiles, x east, y south), every exit
linked: `m.walkable(x, y)`, `m.exit_at(x, y)` (then `m, x, y, facing = w.arrive(exit)`; doors have a
`role`: inn, shop, smith, chapel), `m.npc_at(x, y)` (people from `rpg.village`, with lines, shop and
quest; a dungeon's last floor has a `boss`), `m.object_at(x, y)` (chests have `loot`), and
`m.encounter(x, y, rng)` once per step (rpg.enemy dicts or None). Draw with `m.layers(jrpg.tileset(32,
view))` (tiles layers), `jrpg.screen(view, x, y, tile, rows)`, `m.drawables(view)` (back to front),
`jrpg.walker_sheet(variant, view, tile)` (chibi walkers: rows idle and walk, columns s w n e),
`jrpg.object_sheet(asset, variant, view, tile, kind)` and `jrpg.battler_sheet(model, "foe")`. view is
"topdown" or "iso". Fights: `b = battle.Battle(party, foes, seed, items)` with `party =
battle.party(["knight", "mage", "cleric"])`; loop `f = b.next_actor()`, foes `b.act(*b.ai(f))`, heroes
`b.act(f, action, target)` from `b.options(f)` and `b.targets(f, action)`; `battle.describe(event, b)`;
`b.finish()` gives xp, gold, loot and level-ups; `battle.rest(party)` at the inn. A whole game on these
is `andopy_gui.jrpg2d`: `game = jrpg2d.Game(title, view="topdown" or "iso", seed, party=classes,
towns, dungeons, floors, style)`, then `game.run()`; it draws the maps, people and fights with ImGui draw
lists and caches the art on disk (see `thistlewick_saga.py` and `quillmoor_ascent.py`). Its state is
plain: `game.map`, `pos`, `party`, `gold`, `bag`, `journal`, `mode`; `game.go(x, y)`, `game.start_battle(foes)`,
`game.act(action, target)`, `game.rest()`; `game.encounters = False` stops random fights.

## Characters with something to say
`from procibattle import rpg`: `rpg.npc("innkeeper", seed, town_name="Thornbury")` gives a name, the
fantasy character variant to draw, lines (greeting, idle, rumours...), a dialogue `tree` of nodes
(`{"text", "options": [{"text", "next", "action"}]}`, starting at `"start"`; `action` "open_shop") and a
`shop` of items with prices. Roles: innkeeper, merchant, blacksmith, guard, priest, farmer, mage, hunter,
noble, beggar. Also `rpg.tavern(seed)`, `rpg.town(seed)`, `rpg.quest(...)`, `rpg.item(...)`, `rpg.loot(...)`.
Human foes for other settings: `rpg.FOES` (bandit, cultist, dark_knight, outlaw, gunslinger, thug, gunman,
enforcer, ganger, netrunner, street_samurai, corp_security...); `rpg.enemy(v)["model"]` names the asset
and variant to build for any enemy.

## Enemies and loot in a level
`from procibattle import encounters`: `e = encounters.place(level_model, level=4, seed=1,
difficulty="normal", density=0.6)` for any level asset (dungeon/dungeon, walkable/*, castle/*, tomb/*,
megablock storeys) or a dungeon map dict. It walks the level from its entrance, so danger and the area's
level rise with depth. `e["encounters"]`: kind group, patrol (`patrol` route), ambush (`trigger` near a
point), guard or boss, each with `spawns` (`enemy` stats with `model`, `pos`, `yaw`, rolled `drops`,
`carries` a key id). Also `e["boss"]`, `e["loot"]` (`pos`, `table`, `contents`, `locked`, `key`),
`e["keys"]` (`opens` a door part or a loot id, `held_by` an encounter), `e["locks"]`, `e["objectives"]`
(slay, retrieve a relic, rescue a captive, reach the way out), `e["hazards"]` (traps with damage) and
`e["areas"]` (`depth`, `danger`, `level`, `rect`). Building the walk grid takes a second or three on a
big level: do it once, behind the loading screen.
In a game: one foe dict per spawn (`hp` from `enemy["health"]`, rig from `enemy["model"]`), asleep
until its encounter's `trigger` fires (`enter` a `rect`, or come `near` a `pos`); open loot with
`contents` (`gold`, `items`), add a spawn's `carries` key to the player's keys when it dies, and keep a
locked door's doorway barred until its key is held. `rpg_village.py`'s crypt does all of this.
`from procibattle import levelpack`: `data, grid = levelpack.pack(level_model, level=3)` gives it all
in one dict (`start`, `lights` where the level glows, `markers` of kind start/enemy/loot/key/lock/
objective/hazard, and `nav` with a navmesh: `vertices` and convex `polygons`); `levelpack.write(model,
folder, engine="godot"|"unity"|"web"|"gltf")` writes it out with a textured `level.glb` for other engines.

## Picking and labels
`procgen.screen_ray(cam, f, x, y)` gives the ray under a finger; `procgen.ray_plane(o, d, 0)` where it
meets the ground; `procgen.ray_box(o, d, lo, hi)` hits a box. `procgen.project(cam, f, point)` gives a
world point's pixel (health bars and names with imgui's draw lists).

## Tips
- Build models once (they take 10-300 ms each, dungeons ~0.3 s); keep Rigs and Statics in a dict made in draw.
- Building in a loop of many different seeds is slow on a phone; reuse a few looks.
- Game objects in dicts that hold numpy arrays: `list.remove(obj)` compares them and fails; filter
  by identity instead (`items[:] = [x for x in items if x is not obj]`).
- Examples to read: `fps_crypt.py` (dungeon crawler: generated levels, doors, lights, creatures, a
  staff viewmodel, sparks and decals, sounds and music), `rts_skirmish.py` (picking, selection, pinch
  zoom, team colours, LOD tanks, wrecks, explosions, weather, flags; on an arena map, pathfinding round
  walls, heights and line of sight), `rpg_village.py` (third-person
  camera on generated hills, a pond, a weather cycle, an enterable tavern on a nav grid with a generated
  innkeeper, wolves, item icons rendered with `scene.RenderTarget`, and a crypt whose foes, boss, loot,
  keys and locked doors come from `encounters.place`; foes find you round corners on a field over the
  dungeon map's 2 m cells, which is far cheaper than a path each), `factory_2d.py` (a 2D factory
  from `sprites2d` sheets), `thistlewick_saga.py` and `quillmoor_ascent.py` (2D role-playing games,
  top-down and isometric, on `andopy_gui.jrpg2d`), `ship_designer.py` (`andopy_gui.shipyard`),
  `ashen_spiral.py` (a roguelike on `fps_crypt.py`'s lines: `gear` loot weapons held in `fps/gear`
  viewmodels, perks, bosses, and upgrades kept in a JSON file between runs), `hollowstar_run.py`
  (a maker space game), `farhaul_traders.py` (a maker space game with trade on), `starling_gate.py` (a maker
  tower defence game), `lanternhook_inn.py` (a maker game of cards and board games),
  `stonewake_march.py` (a maker titan game), `tamarisk_mail.py` (a maker game of planes and boats),
  `rookery_lane.py` (a maker farming game), `cuttlewick_sound.py` (a maker submarine game),
  `pennywort_waters.py` (a maker fishing game), `marlwick_line.py` (a maker railway game),
  `lost_property.py` (a maker stealth game), `wintergate.py` (a maker strategy game),
  `tallow_reach.py` (a maker space simulation), `thrumble_bells.py` (a maker climbing game, for a VR headset),
  `underhum.py` (a maker backrooms game: endless rooms on `procibattle.backrooms`),
  `kettleford_watch.py` (a maker tactics game),
  `galactic_dominion.py` (a galactic RTS on `procibattle.dominion`, the rules with no graphics: a
  galaxy, a system and a planet view, four races with their own ships and buildings, AI rivals by
  race and difficulty, shields lit where shots land, research with `world.research(faction, tech)` and
  shipyard designs trained by name after `world.add_design(faction, design)`), and `apexridge_racing.py`
  (racing on `procibattle.racetrack`: a generated
  track, its land and scenery, cars as Rigs whose wheels roll and steer, AI drivers, laps and places,
  and an engine loop whose pitch follows the revs), and `mossmere_leap.py` (a 2D platformer on
  `procibattle.platformer`, drawn with a draw list: static tiles baked into 1024 px pieces, blocks,
  items and Sheet2D sprites each frame), and `parlour.py` (patience, gem swap, sudoku, jigsaw and
  draughts on draw lists, with drag and tap on `pad.on_touch`), and `lanternwick_tales.py` (a story game
  on `procibattle.story` and `andopy_gui.talk`), and `saltreach_isles.py` (planes, a helicopter and boats on
  `procibattle.craft` among generated islands), and `emberwing_sortie.py` (a scrolling shooter on
  `procibattle.shooter`: hundreds of shots as one batch of flat quads from a sheet made with numpy, land
  scrolling below in proper perspective, and a camera that fits the field to any window), `mothfall.py`, `hailguard.py`, `ropewalk_rumble.py`,
  `rindfall.py`, `brolly_brawl.py`, `bookworm_bop.py` and `paper_squadron.py`
  (small arcade games on `andopy_gui.arcade`, which also run on the cabinets in the hub; `arcade.Go` is a go with
  lives, points and an end to build one from), `pier_pressure.py` and `shardlight.py` (fighting games on
  `andopy_gui.bout`, which has the rules, the other one's wits, the rounds and the bars; the second draws people of a
  few hundred flat facets from `arcade.facets`, turned with numpy and drawn far to near with `Board.facets`), `larkmoor_links.py`
  (golf and minigolf on `procibattle.golf`: a ground shader that paints crisp edges from distance maps, a
  computer player that plans over many frames, turns on one screen), `willowmere_waters.py` (fishing on
  `procibattle.fishing`: clear water over a heightfield bed with sky and tree reflections, skies that fade as
  the day goes, a rod that bends and a line drawn as ribbons), `bramblecombe_farm.py` (a farm on
  `procibattle.farmland`: each field one mesh whose shader reads its cells' crop and height from a small texture,
  so cutting a swath is one texture update, and a night of growing spread over many frames), `brinehollow_salvage.py` (a submarine on
  `procibattle.fathoms`: a `Renderer` whose shader is the sea, with colour lost by distance, light on the bottom and
  lamps, weed baked near the camera and swayed in the vertex shader, and bases from `walkable/seabase` built on a thread,
  seen from outside and walked about in with `nav`), `tansy_vale_railway.py` (trains on
  `procibattle.railroad`: a long line of track, ground and scenery cut into pieces so that only what's in
  sight is drawn, tunnel mouths cut out of the ground in its shader, and cabs to sit in),
  `skarnfall.py` (real-time strategy on `procibattle.warfront`: models drawn once into a texture array from sixteen sides
  and in every pose, then hundreds of units as one batch of sprites sorted by where they stand, a ground mesh whose shader
  has the fog of war),
  `brackmoor_company.py` (mechs and power armour on `procibattle.mechwar`: machines posed each frame with
  `mechframe.stand`, models for late arrivals built on a thread, buildings and trees that come down, and
  meshes handed back between contracts), `harrowfen_banner.py` (turn-based tactics on
  `procibattle.tactics`: rules that hand over a list of events, shown one at a time by generators, stepped
  land with marks laid on it, cells picked with a ray, and a saved battle), and `quietfoot_and_daughter.py`
  (sneaking about on `procibattle.stealth`: a `Renderer` with a shader of its own that cuts the walls down and
  takes its light, and what you can see, from a map on the floor). The games use `procgen.Loader`.
- The same code runs on a PC (`andopy run game.py`, see the README's "Andopy for PC"): the mouse is
  finger 0 and keys come as Tk `<Key>` events, so bind keys as well as touch buttons where it helps.

## Whole planets, from space to the ground

`procibattle.deepspace` flies ships with real momentum among worlds that grow, unseen, to their true size as they are
approached; `procibattle.worldground` is the ground of such a world; `andopy_gui.maker.planet_view` draws it, with its
sea, clouds, air and sun, and its night side's lights.

```python
from andopy_gui.maker import planet_view as V
from procibattle import deepspace, space, worldground
planet = space.planet("terran", seed=4)
ground = worldground.Ground(planet)
body = deepspace.Body("Home", true=ground.R, air=8000.0)     # on the system's chart
land, ball, sky = V.PlanetView(planet, body, ground), V.Ball(planet, body), V.Sky(space.sky(seed=3))

def frame(f):                                                 # camera: a scene.Camera at (0, 0, 0)
    look = V.Look(camera, f, ship.at, sun=(0.4, 0.5, 0.75), time=t)
    land.follow(look)                                         # patches are made on a thread; land.ready is 0 to 1
    sky.draw(look, land)                                      # first: it clears the picture
    land.scene(look, things, ball=ball)                       # things(near, far) draws ships and people, twice
```

- Everything is drawn from the eye, at (0, 0, 0): give things their place less the ship's (`Space.look(at, to)`).
- Other planets are a `Ball` each: `ball.draw(look)` after the sky, the furthest first. Gas giants are only that.
- `land.lights(look, renderer.lights)` lights what stands on the ground as the ground is.
- After `ground.flat(...)` clears a place, call `land.cleared()`. `land.close()` ends its thread.
- `andopy_noise.use()` makes procibattle's planets and skies several times as quickly (planet_view does it itself).

### High-detail ships, stations, towns and people

`procibattle.hifi` makes models of tens to hundreds of thousands of triangles for PCs (`detail` 1.0; 0.3 suits a phone);
`andopy_gui.maker.hifi_view` draws them.

```python
from andopy_gui.maker import hifi_view as W
from procibattle.hifi import geo, hulls, people, stations
view = W.View()
ship, who = hulls.make("corvette", "league"), people.make("human", "engineer", seed=7)
hull, body = W.Thing(ship.body.arrays()), W.Thing(who.arrays)  # once; they're slow to make

def draw(look):                                                # a planet_view.Look; everything from the eye
    things = [(hull, geo.place((0, 0, -60), yaw=30), {"macro": ship.macro}),
              (body, geo.place((2, -1.7, -4)), who.pose("walk", look.time))]
    view.begin(look)                                           # indoors: sky=inn.sky, ground=inn.ground, outside=0
    view.shadows(things, (0, 0, -40), 60)
    view.lamps([((0, 3, -5), (2, 1.9, 1.7), 12.0)])            # (place, colour, reach): the 16 that matter most
    view.draw(things, 0.1, 4000)
```

### A whole space game to live in

`andopy_gui.maker.cosmos_game.Voyage` is all of it on a view: flight, trade, fights, docking, landing, towns, bases and
the pages of the menu, over `procibattle.universe`, `skirmish` and `outland`. A game of its own is
a subclass with a title page, awards and saves; the module's docstring shows the calls. Its story is a `cosmos_tale`. Models and ground
are made on threads and in helper processes, so `draw_world` never waits for them: until they're in, something plainer
is drawn. `ANDOPY_NO_HELPERS=1` keeps it all in one process.
