---
name: andopy-scene
summary: 3D in Andopy with the built-in andopy_gui.scene module on OpenGL ES — meshes (cube, sphere, plane, OBJ files, numpy arrays), a lit default shader, textures, cameras with touch orbit/pinch, render-to-texture, numpy matrix helpers. Use instead of pygame 3D, pyglet, ursina, panda3d, vpython or moderngl (none exist here). Read before writing any 3D code.
---
# 3D scenes: `andopy_gui.scene`

A small 3D layer over OpenGL ES (see the andopy-gl skill for raw GL). It's Andopy-only. Desktop 3D
engines — panda3d, ursina, vpython, pyglet, moderngl, PyOpenGL, pygame's OpenGL — don't work.
numpy is required (it's bundled).

```python
from andopy_gui import gl, scene

view = gl.window("Cubes")
cam = scene.OrbitCamera(distance=6, pitch=25).attach(view)   # drag to orbit, pinch to zoom
things = {}

def draw(f):                       # f: the frame (size, aspect, time, dt)
    if not things:                 # GL objects are made once GL runs: inside draw
        things["cube"] = scene.Mesh.cube()
        things["floor"] = scene.Mesh.plane(10, 10)
    scene.clear((0.1, 0.1, 0.15, 1))                         # also enables depth testing
    scene.draw(things["floor"], cam, f, model=scene.translate(0, -0.5, 0), color=(0.4, 0.4, 0.45))
    scene.draw(things["cube"], cam, f, model=scene.rotate_y(f.time * 45), color=(1, 0.5, 0.2))

gl.run(view, draw)
```

## Math (numpy, degrees)
`identity()`, `translate(x, y, z)`, `scale(s)` / `scale(x, y, z)`, `rotate(angle, axis)`,
`rotate_x/y/z(angle)`, `look_at(eye, target, up)`, `perspective(fovy, aspect, near, far)`,
`ortho(l, r, b, t, n, f)`, `normalize(v)`, `normal_matrix(model)`. Matrices are 4x4 float32 in
normal math (row-major) layout with column vectors: combine with `@`, right to left —
`translate(...) @ rotate_y(...) @ scale(...)` scales first, then rotates, then moves.

## Meshes
- `Mesh.cube(size=1)`, `Mesh.plane(width, depth)` (XZ, facing +Y), `Mesh.sphere(radius, segments, rings)`.
- `Mesh.from_obj("model.obj")` (paths relative to the script); `load_obj(path)` gives the arrays.
- Your own: `Mesh(positions, normals=None, uvs=None, colors=None, indices=None, mode=GL_TRIANGLES)`
  with numpy arrays (n, 3) / (n, 3) / (n, 2) / (n, 3 or 4) and a flat index array. Without normals
  the mesh is drawn unlit. `mesh.bounds` is (min, max).
- `mesh.draw()` draws with the shader in use; `mesh.delete()` frees it.

## Drawing
`scene.draw(mesh, camera, frame, model=None, color=(r, g, b[, a]), texture=None, lit=True,
light_dir=(-0.4, -1, -0.6), light_color=(1, 1, 1), ambient=(0.25, 0.25, 0.28), shininess=32,
shader=None)` — one directional light with Blinn-Phong highlights; vertex colors and the texture
multiply the color. For transparency (alpha < 1) enable blending yourself:
`glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)` and draw transparent
things last.

## Cameras
- `Camera(position, target, up, fov=60, near=0.1, far=100)`: set `.position` / `.target` (numpy).
- `OrbitCamera(target, distance, yaw, pitch)`: `.orbit(d_yaw, d_pitch)`, `.zoom(factor)`,
  `.attach(view)` for touch control: it takes the fingers nothing else took (ImGui windows and
  `andopy_gui.touch` regions such as a movement stick keep theirs). `min_distance`, `max_distance`, `speed` are adjustable.

## Textures and render targets
- `Texture(numpy_image)` — (h, w, 3|4) uint8 or floats 0..1, row 0 at the top; or
  `Texture("file.png")` (PNG/JPEG need Pillow from the pip screen; PPM/PAM always work). Options:
  `smooth=True`, `repeat=True`, `mipmaps=True`. Pass to `scene.draw(..., texture=tex)`.
- `rt = RenderTarget(w, h)`; `with rt: scene.clear(); scene.draw(..., frame=rt)` draws into
  `rt.texture` (use it on a mesh, or in Dear ImGui with `imgui.image(rt.texture.id, (w, h),
  (0, 1), (1, 0))` — flipped because GL's rows start at the bottom). `rt.read_pixels()` → numpy.

## Shaders
`Shader(vertex_src, fragment_src)` compiles GLSL ES 3.00 (`#version 300 es`) with attribute
locations position=0, normal=1, uv=2, color=3; `shader.use()`, then `shader.set("name", value)`
picks the right glUniform for floats, ints, bools, vecs, mat3/mat4 (numpy row-major) and samplers.
`scene.draw(..., shader=mine)` sets `model`, `view`, `projection`, `normal_matrix`, `base_color`,
`light_dir`, `eye`… on it when they exist. `default_shader()` is the built-in one.

## UI over the scene
Use Dear ImGui's `imgui.Renderer(view)`: in `draw`, after the 3D, call `ui.new_frame(f)`, the
imgui calls, then `ui.render()` (see the andopy-imgui skill). The example
`examples/scene_cubes.py` shows all of this together.
