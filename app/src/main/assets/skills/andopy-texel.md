---
name: andopy-texel
summary: Texel splatting in Andopy with the built-in andopy_texel module (native code): 3D pixel art whose pixels stay put as the camera turns and moves, with lighting, sun shadows, outlines and OKLab colour bands baked into each pixel, over procgen scenes, plus a BVH for ground, wall and sight rays. Read before making a pixel-art 3D game.
---
# Texel splatting: `andopy_texel`

`andopy_texel` is built into Andopy (no install) and into Andopy for PC. It draws a 3D scene as pixel art
that doesn't swim: pixels belong to the world, not the screen. The technique is Dylan Ebert's ("Texel
Splatting: Perspective-Stable 3D Pixel Art", arXiv 2603.14587; reference implementation MIT licensed,
https://github.com/dylanebert/texel-splatting). How it works, in short:

- The static scene is rendered into a small **cube probe** (six faces of `size` x `size` texels) from the
  middle of the grid cell the camera is in. Each texel is lit there (sun with a shadow map, ambient, up to 8
  point lights, glowing materials), gets **outlines** (darker where an object in front ends, lighter or darker
  at creases) and is **posterized** in OKLab lightness bands.
- Every texel becomes a little **world-space square** (`andopy_texel.c` works out the squares from the probe's
  depth: they grow just enough to close gaps where the depth jumps). Turning never moves a pixel: a texel is a
  direction from a fixed point.
- When the camera crosses into another grid cell, a new probe is captured (a few faces a frame) and the two
  **crossfade** with a dither. A small **eye probe** at the camera, drawn behind all the grid splats, fills
  only the gaps the grid probe can't see (behind pillars) and never spills over a splat's edge. A **sky check**
  keeps it off the sky: it gives way wherever the grid probe saw sky in that direction, and grid splats don't
  grow into the sky either, so silhouettes against the sky stay crisp.

Moving things (players, monsters, pickups) are not in the probes: they are **actors**, drawn each frame over
the splats with a renderer that posterizes the same way, smooth or blocky at a fraction of the resolution.

```python
import math

import andopy_texel as tx
from andopy_gui import gl, procgen, scene

view = gl.window("Texels")
cam = scene.Camera(position=(0, 1.6, 8), target=(0, 1, 0), fov=70, near=0.05, far=80)
world = {}

def draw(f):
    if not world:                                    # GL objects are made while GL runs
        s = tx.Scene()                               # s.lights is a procgen.Lights, s.sky (zenith, horizon)
        s.add_ground(60, (0.35, 0.42, 0.28), rough=0.1)
        s.add(procgen.Static(procgen.build("desert/ruin", "column", seed=1)), scene.translate(3, 0, 0))
        s.add(procgen.Static(procgen.build("dungeon/prop", "brazier", seed=1)))
        s.lights.points = [((0, 1.2, 0), (1.6, 0.8, 0.3), 7.0)]
        world["s"], world["tx"] = s, tx.Splatter(s)
        world["ghost"] = procgen.Rig(procgen.build("creatures/undead", "ghost", seed=2))
    t = f.time * 0.3
    cam.position = (8 * math.sin(t), 1.6, 8 * math.cos(t))
    world["tx"].render(cam, f)                       # clears, draws the sky and the splats
    with world["tx"].pixelated(cam, f, 3) as r:      # actors at a third of the resolution, depth-tested
        world["ghost"].draw(r, scene.translate(2, 0, 2), clip="idle", time=f.time)

gl.run(view, draw)
```

## The scene

- `tx.Scene(lights=None, sky=((zenith rgb), (horizon rgb)))`. `scene.add(static, matrix, tint, solid=True,
  same_as=None)` takes a `procgen.Static` (or a `scene.Mesh` with `texture=`) and returns a handle for
  `scene.remove(handle)` and `Splatter.tint`. Each thing gets an object id (1..255; outlines come where ids
  meet; `scene.object_id(handle)`), or the id of `same_as` (another handle: decals on a floor, no outline).
  `scene.add_ground(size, colour, cells=24, rough=0.0, height=None)`: a square of ground; `height(x, z)` (numpy
  arrays in) raises a hill or valley.
- **Lighting** is `scene.lights` (a `procgen.Lights`: `sun_dir`, `sun`, `ambient`, `points` [(pos, colour, range)]
  up to 8, `fog`, `fog_near`, `fog_far`). Changing lights is noticed by itself and the probes are captured
  again; after adding things call `scene.touch()`. Each recapture costs a few frames of probe work: change lights
  now and then (a torch lit, the sun moving in steps), not every frame.
- `scene.bvh()`: a native BVH of every solid triangle. `bvh.ray(origin, dir, tmax)` -> (t, normal) or (None, None);
  `bvh.rays(origins, dirs, tmax, any=False)` for many at once (numpy); `bvh.blocked(a, b)`: line of sight;
  `bvh.ground(x, z, top=50, depth=100)`: the first surface below `top` (start just above the feet so roofs and
  canopies don't count). Collide by casting short rays the way you walk and sliding along the normal.

## The renderer

`tx.Splatter(scene, size=128, eye_size=48, grid=1.0, near=0.05, far=80, bands=32, outlines=True, eye=True,
blend=0.5, expansion=0.5, faces_per_frame=2, shadow_size=1024)`

- `size`: texels per probe face side, the pixel size (96 chunky, 128 medium, 192 fine; 256 and 384 for PCs;
  cost grows with the square). A probe is 6 x size texels wide: a GPU that can't render that wide gets the
  largest size it can (a phone's limit may be 2048, so 341).
  `grid`: metres between probe origins. `bands`: lightness steps (0: no posterizing). `blend`: crossfade seconds.
  `faces_per_frame`: probe faces captured per frame while a new grid probe builds (6: all at once).
- `render(camera, frame, clear=True, sky=True)` once a frame (`sky=False, clear=False` after drawing a sky of
  your own, such as a `procgen.Sky`). `actor_renderer()` is a `procgen.Renderer` that posterizes (begin, draw,
  end, as usual; `glow=1.0` for flames). `pixelated(camera, frame, scale, lights=None)` is a context manager
  giving that renderer, drawing at 1/scale resolution and composited with depth.
- `tint(handle, rgb)` multiplies the splats of one scene object (the handle `scene.add` returned) by rgb in the
  next `render()` only, with no recapture: call it every frame of a hit flash (up to 8 objects at once).
- `stats` (`grid`, `previous`, `eye` splat counts, `captures`, `faces`), `snap(position)` (the grid origin for a point),
  `invalidate()` (capture from scratch, after a teleport), `delete()` (GL objects, when you make a new one).
- Lower-level: `tx.posterize(rgb, bands, shift)`, `tx.splat(n, colour, geo, normal, origin, ...)` (quads of probe
  buffers), `tx.FACES` (the face table), `tx.face_view(f, origin)`, `tx.available()`.

## Look: texel splatting for a game that draws with procgen

`tx.Look(size=128, outlines=True, eye=True, far=60.0, blocky=0, sky=None, eye_size=40)` wraps a Scene and a
Splatter for a game that already has a `procgen.Lights` and draws everything with a procgen renderer. Add the
still world once (`h = look.add(static_or_mesh, matrix, texture=, same_as=)`), then each frame:

```python
r = look.frame(cam, f, L, steady=torches, lamp=((0.75, 0.6, 0.45), 7.0))   # sky + splats; r is begun with L
with look.pixelated() as br:          # only when blocky >= 2 (pixelated() returns None otherwise)
    draw_foes(br)
...draw the rest that moves with r (doors, chests, effects, the weapon)...
r.end()
```

- The probes take L's sun, ambient and fog, the `steady` lights (pos, colour, range) nearest the probe and a
  `lamp` (colour, range) the player carries, held at the probe origin (walking doesn't recapture every frame).
  Pass flickering lights without the flicker: actors still get L as it is.
- `look.decals(procgen_decals)` every frame keeps a `procgen.Decals` in the probes (recaptured when it changes).
- `backdrop=sky.draw` draws the game's own sky (with the actor renderer) behind the splats instead of the
  probes' gradient; the sky check keeps silhouettes against it crisp.
- `look.tint(h, rgb)`, `look.remove(h)`, `look.stats`, `look.delete()` (make a new Look for a new level).
- Crypt Crawler (`fps_crypt.py`), Ashen Spiral (`ashen_spiral.py`) and Thornbury (`rpg_village.py`: the village
  under its sky, the tavern and the crypt, one Look each) use it from their menus.

## Notes

- Only the scene in `Scene` is splatted; everything that moves is an actor. Static props that open or vanish
  should be actors too, or come and go with `h = scene.add(...)` and `scene.remove(h)` (each change
  recaptures the probes). Keep still models with a base at ground level in the scene: drawn as actors, such a
  base pokes through the splats in stripes, since each splat lies a little off the true surface.
- Sky: a posterized gradient from `scene.sky` with a sun disc toward `-sun_dir`.
- Game maker games get it without code: game.json `look.style: "texel"` (Game tab, Look) in first and third
  person (`andopy_gui.maker.texel.TexelView`).
- The bundled example `cinderhill_vigil.py` is a whole game on it: a first-person dusk hilltop with beacons to
  kindle (point lights going into the probes), wisps as blocky actors, BVH walking and a dawn that relights the hill.
- Games where everything moves (space simulations, `hifi_view` and `planet_view` pictures): `andopy_gui.maker.texel_screen`
  puts the whole picture into texels, without probes. `t = Texels(256)` (96 to 640), `f = t.begin(frame)`, draw as ever,
  `t.take(look, near, far)` after each depth range, then `t.finish(look, shells)`: shells say what the texels stay put
  on, `held(0.9)` for hands and `t.shell("deck", axes, eye, 1.5, reach=60, now=look.time)` for a ship or the ground.
