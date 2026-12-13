---
name: andopy-procgen
summary: Generated 3D game assets in Andopy — the bundled procibattle generator (tanks, soldiers, RTS buildings, fantasy/western/modern/cyber characters with walk/attack clips, items, medieval and modern towns, forests, dungeon levels with doors, props and torches) drawn on OpenGL ES with andopy_gui.procgen. Use for 3D games that need models without asset files. Read before writing one.
---
# Generated assets: `andopy_gui.procgen`

Andopy bundles **procibattle**, a generator of low-poly textured models, and `andopy_gui.procgen`, which
draws them with `andopy_gui.scene` (read the andopy-scene skill for cameras, meshes and math). Models
are made in Python from an id, a variant and a seed, so the same seed gives the same model. No files
are needed. Textures (atlases) are painted on first use and cached on disk.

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
  merchant, blacksmith), `characters/western`, `characters/modern`, `characters/cyber`. Pass
  `style="stylized"` to build. Clips: idle, walk, run, attack, hit, die (and wave, cast, work if you
  ask: `procgen.clips(model, ["idle", "walk", "wave"])`). They face +z.
- Items: `items/melee`, `items/ranged`, `items/shield`, `items/magic`, `items/consumable`
  (health_potion, ...), `items/treasure` (chest, coin_pile, gem, ...), `items/tool`, `items/headwear`.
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

## Drawing
- `procgen.Static(model)`: everything in one mesh per atlas. Cheapest: scenery, buildings, levels.
  `procgen.Static.merge([(model, matrix), ...])` bakes many placed models (a forest, a village) into one.
- `procgen.Rig(model)`: one mesh per part, so parts move. `rig.draw(r, matrix, clip="walk", time=t)`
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

## Picking and labels
`procgen.screen_ray(cam, f, x, y)` gives the ray under a finger; `procgen.ray_plane(o, d, 0)` where it
meets the ground; `procgen.ray_box(o, d, lo, hi)` hits a box. `procgen.project(cam, f, point)` gives a
world point's pixel (health bars and names with imgui's draw lists).

## Tips
- Build models once (they take 10-300 ms each, dungeons ~0.3 s); keep Rigs and Statics in a dict made in draw.
- Building in a loop of many different seeds is slow on a phone; reuse a few looks.
- Game objects in dicts that hold numpy arrays: `list.remove(obj)` compares them and fails; filter
  by identity instead (`items[:] = [x for x in items if x is not obj]`).
- Examples to read: `fps_crypt.py` (dungeon crawler: generated levels, doors, lights, enemies),
  `rts_skirmish.py` (picking, selection, pinch zoom, team colours, turrets), `rpg_village.py`
  (third-person camera, NPC dialogue, item icons rendered with `scene.RenderTarget`).
