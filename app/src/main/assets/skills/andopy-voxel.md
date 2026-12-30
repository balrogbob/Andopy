---
name: andopy-voxel
summary: Block (voxel) worlds in Andopy with the built-in andopy_voxel module (stb_voxel_render, stb_perlin and stb_image in native code): generated terrain of 1 m blocks, digging and building, light, finite flowing water and lava, rays and body movement, and procibattle models as 16-voxels-per-metre voxel models. Read before writing a block game.
---
# Block worlds: `andopy_voxel`

`andopy_voxel` is built into Andopy (no install): a world of 1 m blocks kept in native code, meshed with
Sean Barrett's stb_voxel_render (public domain) and drawn with its shaders on OpenGL ES 3.0. Python only
says what changes. It works with `andopy_gui.gl` and `scene`, and on a PC with andopy-pc. Axes are
Andopy's: y up, metres.

```python
import andopy_voxel as vx
from andopy_gui import gl, scene

view = gl.window("Blocks")
blocks = vx.default_blocks()             # stone, dirt, grass, sand, water, lava, logs, leaves, ores, torches...
world = vx.World((128, 64, 128), blocks) # x, y (up, at most 250), z
world.generate(seed=1)                   # hills, caves, rivers, sea, trees, ore (stb_perlin)
cam = scene.Camera(position=(64, 40, 64), target=(70, 30, 70), far=90)
r = None

def draw(f):
    global r
    r = r or vx.Renderer(blocks)         # make GL things while GL runs
    world.step(f.dt)                     # fluids flow, light catches up
    scene.clear((0.62, 0.78, 0.95, 1))
    sky.at(clock)                        # sky = voxel.Sky(); clock 0..1: 0 dawn, .25 noon, .5 dusk, .75 night
    world.daylight = world.day_level(sky.daylight)  # dims sky light, torches and lava stay bright
    scene.clear((*sky.fog, 1))
    r.begin(cam, f, sky=sky.fog, sun=sky.sun, daylight=sky.daylight)   # fog= (far distance)
    r.draw_sky(sky)                      # gradient, sun, moon, stars, clouds; before draw_world
    r.draw_world(world)                  # meshes a few changed chunks a frame, nearest first
    r.end()

gl.run(view, draw)
```

## Blocks
- `Blocks.add(name, textures, solid=True, fluid=None, shape="cube", emit=0, glow=False, **props)`:
  textures is one tile for all faces, `(top, side, bottom)`, or `{"up":..., "side":..., "south":...}`.
  Tiles are procibattle material names (stone, planks, brick, thatch, ashlar...) plus grass_side, ores,
  furnace and crafting tiles, sprites (tall_grass, flower, torch); `vx.paint_tile(name)` paints one.
- shapes: cube, cross (plants, torches), leaves, transparent (glass), layer (thin layers a sixteenth of a
  block each, kept in meta 1-15; the sixteenth makes the block named by `full=`). `fluid="water"|"lava"`.
  `emit` (0-15) is block light; `glow` draws it full bright. Extra keyword props are yours:
  `blocks["stone"].hardness`, `.drop`, `.tool` (default_blocks sets these).
- At most 255 kinds; `blocks.id("stone")`, `blocks[3]`.

## The world
- `get(x, y, z)` id, `block(x, y, z)` Block, `set(x, y, z, "stone")` (or `"air"`), `fill(a, b, block)`,
  `top(x, z)` (the height to stand at), `level(x, y, z)` (fluid 1-8), `light_at(x, y, z)` (0-15: the brighter of
  block light and sky light dimmed by `daylight`), `sky_light_at`, `block_light_at`, `brightness_at` (0-1 on
  the light curve, no colour) and `light_rgb(p, time)`.
- Light is two kinds kept apart: sky light (15 under open sky, down each column, then spreading) and block
  light from `emit` blocks. `world.daylight` (0 night .. 15 noon, fractions fade smoothly;
  `World.day_level(d)` turns a 0-1 time of day into one, night 6) takes `15 - daylight` off sky light only,
  so torches glow at night. Meshes hold only ambient occlusion: the shader reads the light from two 3D
  textures the Renderer keeps up to date, so daylight, colour and flicker cost no remeshing.
- Coloured, flickering light: `add(name, tex, emit=14, light_colour=(1, 0.68, 0.36), flicker=1.0)`.
  Torches are warm and flicker, lava glows red-orange and pulses slowly, lamps are steady. Where two
  lights meet, the colours blend. `world.light_rgb(p, r.time)` is the (r, g, b) light at a point with the
  same colour and flicker: pass it as `light=` to `model.draw` and `r.draw_block` so mobs and items match.
- `world.ids`, `world.meta`, `world.light` (sky `>> 4`, block `& 15`): numpy views (x, z, y) of the C arrays.
  After writing them directly call `world.touched()`.
- Fluids are finite: a pail of water (level 8) spreads out thinner and runs downhill, it doesn't
  multiply. Lava flows slower; water meeting lava makes obsidian (a source) or cobblestone.
  `world.step(dt)` moves them (`fluid_rate` steps a second); `world.settle()` runs them till they stop.
- `raycast(origin, direction, distance=6)` -> `Hit(block, before, id, distance)` or None (`before` is
  the cell in front: where a placed block goes). `fluids=True` hits water and lava too.
- `move(pos, delta, half=0.3, height=1.8)` -> `(pos, hits)`: a box standing at pos (its feet) moved
  against the blocks; hits holds "x", "z", "ground", "head". `fluids(pos)` -> {"water", "lava"}.
  `ground(pos)` is the Block underfoot (None in the air); its `grip` prop (default 1, ice 0.03) says how
  fast feet change speed on it: Blockhaven eases velocity toward the wanted one by `60 * grip * dt` a
  frame (its mobs: `min(8, 60 * grip) * dt`), so on ice you speed up slowly, run a little faster and slide on
  when you let go, and mobs slide and get knocked back further.
- `smash(x, y, z, push=(0, 0, 0), leave="air")` is `set` with a burst: the block goes, and little cubes with
  its textures fly out (125 for a full block; `fine=` a side, default 5; `life=` seconds, default 9; `wild=`
  how hard). Glass, plants, snow layers and glowing blocks each do it their own way. `world.bits` is the cubes
  (`vx.Bits`, at most 2500, the oldest going first); `draw_world` draws them. Every frame call
  `world.bits.step(dt, who)`, with who = `[(feet, half width, height)]` of those walking about, who kick them
  aside, and before the player moves `world.bits.hands(view)`: a headset's grip picks one up and throws it.
  `bits.burst(cell, block="stone")` makes some without breaking anything; `bits.clear()` when a level starts
  again. Cubes that lie still cost next to nothing, one block's worth of flying ones about 0.3 ms on a PC.
- `save(path)` / `World.load(path)` (numpy .npz with block names).

## Drawing
- `Sky(clock=0.25, overcast=0)`: `at(clock, overcast=None)` moves it through the day. Zenith and horizon
  colours blend smoothly from night through a warm dawn or dusk to blue day; `fog` (the horizon: pass it as
  begin's `sky=` so far terrain fades into the sky), `sun` (the light's direction: the sun by day, the moon
  by night), `daylight` (0-1), `stars` (0-1, out at night, faded by `overcast`), `dusk`, `to_sun`.
  `r.draw_sky(sky)` draws it behind the world: the sun and its glow (wide and orange at dusk), the moon
  opposite, and twinkling stars that wheel round with the clock.
- Weather: `Sky(weather="clear", wind=(5, 1.5), changes=False, seed=0)`; set `sky.weather` to clear,
  cloudy, rain, storm or snow and call `sky.step(dt)` every frame (before `at`): cloud cover, rain or snow
  (`precip` 0-1, `snow`) and grey move there over half a minute, rain stops before it turns to snow,
  clouds drift with `wind`, storms flash (`flash`, which also lights the world through `daylight`), and
  `changes=True` picks new weather every few minutes. `sky.visibility` (0-1): multiply begin's `fog=` by it.
  After `draw_world`, `r.draw_weather(sky, world)` draws rain streaks or snowflakes round the camera that
  stop at roofs and trees (`world.roofs()`: the height above each column's top block).
- Settling snow: `world.snow(count, box=(x0, z0, x1, z1))` lands count flakes on random columns; each adds a
  `snow_layer` (1/16 of a block) on the column's top block, roofs and trees included, burying grass and
  flowers. Sixteen layers become a snow block, and new layers start on top of it. None settle on water or
  lava or next to a torch's warm light; still water (a source) freezes into `ice` instead (translucent,
  solid: snow then lies on it). `melt=True` takes layers off instead, or thaws ice back into water. Layers
  are walked on at their height (`move` steps up onto drifts) and drawn by `draw_world` as their own quads.
  Call it in batches (Blockhaven: every 1.5 s, round the player, while `sky.snow`; rain and the noon sun
  melt it).
- Warmth melts snow: `world.thaw(box, warm=11, rate=0.6)` melts a step of every snow layer, snow block
  and ice block with block light of `warm` or more in or beside it (about three blocks from a torch, four
  from lava), more often the warmer it is: layers thin and go, snow blocks become layers, ice becomes
  water. It visits the whole box, so call it now and then (Blockhaven: every 1.5 s round the player).
- Puddles: a column's last snow layer melting away (`snow(melt=True)` or `thaw`) leaves a puddle about one
  time in three (a level-1 block of water, which the fluids leave be; never by lava), drawn as a thin sheet
  with the snow layers. `world.puddles(chance)` sets how often (0 off .. 1; default 0.3). Snow falling on a
  puddle soaks it up into a layer. `world.dry(count, box)` dries them (count random columns; a puddle under
  the open sky or by a torch loses a level): call it while it isn't raining or snowing (Blockhaven: faster
  in the midday sun).
- Weather sound: `sounds = procgen.WeatherSounds()`; each frame, after `sky.step(dt)`,
  `for d in sky.take_strikes(): sounds.thunder(d)` (each bolt's distance: the thunder comes d / 343 s
  later) and `sounds.update(dt, *sky.sound_levels(), sheltered, muffled)`, with sheltered 1 under a roof
  (`world.top(x, z, solid=False) > head`) and muffled from `1 - world.sky_light_at(head) / 10` or so.
  Blockhaven does exactly this.
- `Renderer(blocks)`: `begin(camera, frame, sky, sun, daylight, fog, time)`, `draw_sky(sky)`,
  `draw_world(world)`, `draw_weather(sky, world)`, `draw_block(block, matrix, light)` (a held or dropped
  block, 1 m, centred), `draw_outline(cell)`,
  `end()`. `build_all(world)` meshes everything now (behind a loading screen). Chunks and VoxelModel
  parts are drawn by native batching (`r.batched`, andopy_gui.gl.batch): a call per pass, a call per
  model, not a few ctypes calls per chunk and per part.
- `VoxelModel(procgen.build("creatures/beast", "boar"), vpm=16)`: a procibattle model as coloured
  voxels, 16 to the metre, one mesh per part, so its clips play:
  `model.draw(r, matrix, clip="walk", time=t, light=0.8)`. `fit=16` instead gives 16 voxels along the
  longest side (items: an apple and a sword both get 16); `model.size` is that side in metres.
- Draw VoxelModels and blocks between `begin` and `end`. Drawing to a `scene.RenderTarget` works
  (item icons): pass a frame with width and height.

## Example
`voxel_survival.py` (Blockhaven) is a small survival game: mining with tool tiers and a Mining skill
(`procibattle.work.Skills`) that speeds it, placing, crafting and smelting (copper and tin into
bronze), health, hunger, breath, fall damage, pails of water and lava, day and night, monsters,
animals and trading villagers, all from procibattle models. `World.generate` makes coal, iron and
gold ore; `andopy_gui.maker.digging.sprinkle(world, seed)` adds copper and tin (then `touched()`).
The game maker has a "Voxel world" level kind (`voxel/world`), where the player digs and mines the
blocks (`maker.digging`), and the Block Frontier and Greyvein Claim presets.
