---
name: andopy-surface
summary: Surface weather for 3D games in Andopy with the built-in andopy_surface module (native code): snow that piles up, compacts and melts, ice that forms on still water, glaze where wet ground freezes, and the grip and drag they give walkers and vehicles, over procgen landscapes, maker levels or any height function. Read before adding snow, ice or slippery ground to a non-block game.
---
# Snow, ice and grip: `andopy_surface`

`andopy_surface` is built into Andopy (no install). It keeps snow, ice and glaze on a grid of nodes over
the ground and works them out in native code (`andopy_surface.c`, in the voxel library), so a whole
landscape steps in well under a millisecond. It is for games drawn with `andopy_gui.procgen`; block games
have their own snow in `andopy_voxel` (see the andopy-voxel guide). Maker games get it without code:
outdoor levels have a climate (`game.climate`, see the andopy-maker guide).

```python
import andopy_surface as sf
from andopy_gui import procgen

land = procgen.landscape("tundra", seed=3, size=64, cell=2.0)
terrain = procgen.Terrain(land)
surf = sf.Surface.from_landscape(land)      # the landscape's own vertices and water level
cover = sf.Cover(surf)                      # draws it (make it any time; GL is used on the first draw)

def update(dt):
    surf.step(dt, "snow", temp=-8, heat=[(fire_x, fire_z, 6.0, 40.0)])
    spot = surf.at(player.x, player.z)      # Spot(depth, grip, ice, glaze, water)
    speed = WALK * sf.drag(spot.depth)      # deep snow slows
    player.slip(spot.grip)                  # your physics: grip 1 bare .. 0.08 on ice

def draw(r):                                # between r.begin() and r.end()
    terrain.draw(r, t)
    cover.draw(r)                           # after the ground and water, before what stands on them
    # ... people, trees, buildings
```

## Making a surface
- `sf.Surface.from_landscape(land)`: over a procgen landscape, its vertices and water.
- `sf.Surface.from_function(height_at, (x0, z0), (x1, z1), cell=2.0, water=None)`: over any ground
  (`height_at(x, z)`, vectorised or not); `water` is a level or a grid of levels.
- `sf.Surface.from_level(level, cell=1.0)`: over a maker level (or a procibattle nav grid): its top floors,
  sheltered under roofs so no snow falls indoors.
- `sf.Surface(ground, cell, origin, water=None, open=None)`: ground `[j, i]` heights at
  `(x0 + i * cell, z0 + j * cell)` (NaN where there is none); `open` 0..1 how open to the sky each node is.

## Weather
`surf.step(dt, weather, temp=None, sun=None, heat=(), speed=60, **rates)` advances it `dt` seconds of
play, which is `dt * speed` seconds of weather (a second of play is a minute of weather by default:
snow builds over minutes, not days). Step every frame or every second or so with the time since.
- `weather`: a procibattle preset name or dict (snow, blizzard, rain, storm...; the same as
  `procgen.Weather`), or None for dry skies. Snow presets snow; rain presets rain.
- `temp`: air temperature in C (default: cold for snow presets, mild otherwise). Snow settles at 1 C and
  below; rain below 0 is freezing rain, which glazes the ground.
- `sun` 0..1 melts snow and ice (default from the preset's light); `heat`: `[(x, z, radius, degrees)]`
  for fires (40), torches (15), lava (80), engines: the ground round them stays bare and thaws.
- `rates`: override `snowfall` (metres of water an hour), `rain` (mm an hour), `wind` (0..1, drifts).
- Fresh snow is light (density 0.1) and compacts towards 0.35 (0.5 when near thawing); deep snow is
  thinner after a cold night than when it fell. Snow slides off slopes steeper than about 50 degrees.
- Ice grows on still water by Stefan's law (fast at first, slower as it thickens, slower under snow;
  about four times real speed) and melts when warm. It holds a walker from `sf.SUPPORT` (5 cm).
- Rain wets the ground; wet ground freezes to glaze (black ice) when it turns cold. Sun dries it.
- Puddles: once the ground is soaked, melting snow (and heavy rain) stands in puddles (`surf.pool`, metres
  of water, at most 8 cm). They run down into hollows, soak in, dry in the sun and wind where no snow covers
  them (shallow ones within a few game hours, a hollow's over a day), and freeze over into glaze when cold.

## Queries (fast, native)
- `surf.at(x, z)` -> `Spot(depth, grip, ice, glaze, water, puddle)`; `water` is None away from water,
  `puddle` the puddle's depth (0 where none).
- `surf.query(xz)`: the same for many points at once, an (n, 6) array (water -1e30 where none): use it
  for every mob or unit in one call.
- `surf.depth_at`, `grip_at` (1 bare, 0.85 wet, 0.75 puddle, 0.55-0.8 snow, 0.12 glaze, 0.08 ice),
  `puddle_at(x, z)`, `surf.puddles()` (how many nodes hold one), `frozen_at(x, z)`
  (ice that holds), `sheltered_at(x, z)`, `surface_at(x, z, ground_y)` (where feet rest: on the snow, or on
  the ice over frozen water).
- `sf.drag(depth, knee=0.5)`: a speed factor, about half at knee depth, never under 0.25. Vehicles pass
  their own knee (a buggy 0.3, a tank 1.2).
- `surf.depth()` (every node), `surf.stats()` (nodes with snow, the deepest), `surf.state()` /
  `surf.restore(state)` to save and load.

## Drawing
`sf.Cover(surf, radius=90)` draws the snow (raised by its depth, faded out at its edges, glints in the
sun), the ice (see-through, glossy) and the puddles (dark, see-through, shiny) with the renderer's sun,
ambient and fog, blended. It rebuilds its
triangles when the surface steps or the camera moves, within `radius` metres of the camera. It writes
depth, so feet and wheels sink into deep snow when drawn after it. `cover.triangles()` says how many it
drew (`cover.puddle_triangles()` the puddles). `surf.mesh("snow" | "ice" | "puddles", lift, region)`
gives the raw triangles (x, y, z, normal, RGBA) to draw your own way.
