---
name: andopy-gl
summary: OpenGL ES 3.0 graphics in Andopy with the built-in andopy_gui.gl module (pyopengl, moderngl, glfw, pygame's display and pyglet don't exist here): a GLView widget, the frame loop, shaders, buffers with numpy, textures, touch input. Read before writing any GPU, shader or 3D code.
---
# OpenGL ES: `andopy_gui.gl`

For ordinary 3D (meshes, lighting, cameras) start with the higher-level `andopy_gui.scene`
(andopy-scene skill); this skill covers raw OpenGL ES.

Andopy draws with **OpenGL ES 3.0** (GLSL ES 3.00), the GPU API of phones. Desktop libraries —
PyOpenGL, moderngl, glfw, pyglet, pygame's OpenGL display, vispy — don't work here. Desktop OpenGL
code ports easily, but only ES 3.0 functions exist: no `glBegin`/`glEnd`, no fixed-function
pipeline (`glMatrixMode`, `glVertex`, lighting), no `GL_QUADS`, no `glPolygonMode`. Everything is
vertex buffers, vertex array objects and shaders. `andopy_gui.gl` is Andopy-only.

```python
from andopy_gui import gl
from andopy_gui.gl.gles import *   # every GLES 3.0 function and GL_ constant, like PyOpenGL
```

## The view and the loop
Your program owns the loop (like glfw/pygame), and `gl.run` is the usual way to drive it:

```python
view = gl.window("My demo")          # a window filled by one GLView; or gl.GLView(parent, width=, height=)

prog = None
def draw(f):                          # called once per frame, paced by the screen (usually 60 Hz)
    global prog
    if prog is None:                  # create GL objects lazily, or after the first begin()
        prog = gl.program(VS, FS)
    glClearColor(0.1, 0.1, 0.15, 1)
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
    ...
    # return False to stop the loop
gl.run(view, draw)                    # until the window closes; gl.run(view, draw, fps=30) caps the rate
```
- `f.width`, `f.height`: the view's size in **pixels** (the viewport is already set). `f.aspect`,
  `f.time` (seconds since the first frame), `f.dt` (seconds since the last), `f.number`,
  `f.scale` (pixels per Tk unit: multiply event coordinates by it).
- The view gets its surface a moment after the window shows; until then no frames are drawn. GL
  calls work any time after `gl.run`/`view.begin()` has started (the context exists then), so
  creating shaders and buffers inside the first `draw` is simplest.
- Your own loop instead of `run`: `f = view.begin()` (None = no surface yet: wait and retry),
  draw, `view.end()`. Or `with view.frame() as f: if f: ...`. Call
  `view._app.conn.flush(); view._app.conn.process_pending()` (or `root.update()`) every frame so
  events are handled.
- A GLView is a normal tkinter widget: `pack`/`grid`/`place` it next to Buttons, Labels, Scales.
  Sizes (`width=`, `height=`) are Tk units like other widgets; use `pack(fill="both", expand=True)`
  to fill space.
- Stopping: the loop ends when the window closes; GL resources go with the program.

## Input: multitouch with `andopy_gui.touch`
For games, use the touch layer: every finger is tracked separately and owned by one thing from the
moment it lands until it lifts (like Android's MotionEvent pointers).
```python
from andopy_gui import touch
t = touch.layer(view)                     # one per view, shared with Dear ImGui and cameras
move = t.stick((0, 0.4, 0.5, 1))          # virtual joystick in an area: (x0, y0, x1, y1) fractions
look = t.drag((0.5, 0, 1, 1))             # drag area
jump = t.button((0.85, 0.75, 1, 1))       # button area
# in draw(f):
mx, my = move.value                       # -1..1 each while held (y down positive), else (0, 0)
dx, dy = look.take()                      # pixels moved since the last take()
if jump.pressed: ...                      # once per press; jump.held while down
for x, y in t.take_taps(): ...            # quick taps nobody owned
```
- A landing finger is offered, in order, to: Dear ImGui (if an `imgui.Renderer` runs on the view —
  it takes fingers on its windows, or while a popup is open), then regions in creation order, then
  catch-alls (`OrbitCamera.attach`, `t.on_touch(down=, move=, up=)`). So ImGui panels, sticks and
  look-drags all work at the same time.
- Custom areas: `t.region(area, on_down=f, on_move=f, on_up=f, max_fingers=None)`; area may be a
  function `(x, y, width, height) -> bool`. `region.fingers`, `region.held`, `region.enabled`.
- A `Finger` has `id`, `x`, `y` (pixels, from the view's top-left; GL's y grows upward), `start_x`,
  `start_y`, `dx`, `dy` (from the start), `time`, `duration`, `owner`, `cancelled`. `t.fingers`
  is every finger down now.
- Debugging: `t.log = True` prints each finger's owner; inside an ImGui frame `t.debug_draw()`
  shows the regions and fingers with their owners.
- Plain tkinter bindings also work (`view.bind("<Button-1>", fn)`, `event.pointer` per finger,
  `event.x/y` in Tk units — times `f.scale` for pixels), but they see every finger.

## Shaders
- `prog = gl.program(vertex_src, fragment_src)` compiles and links; errors raise `gl.GLError` with
  the compiler log. `gl.compile_shader(kind, src)` and `gl.link_program(*shaders)` are the parts.
- Shaders must start with `#version 300 es`. Fragment shaders need a precision:
  `precision mediump float;` (or `highp`), and declare `out vec4 frag;` (no `gl_FragColor`).
  Use `in`/`out`, not `attribute`/`varying`. `layout(location = 0) in vec3 pos;` fixes attribute slots.
- Uniforms: `loc = glGetUniformLocation(prog, "mvp")`, then `glUniform1f(loc, t)`,
  `glUniform3f(...)`, `glUniformMatrix4fv(loc, 1, GL_FALSE, m)` — m can be a numpy array or list
  (GL reads column-major: for a numpy matrix written row-major pass `GL_TRUE` to transpose).
  `glUniform3fv(loc, n, values)` takes numpy/lists too.

## Buffers and vertices (numpy recommended)
```python
import numpy as np
verts = np.array([...], dtype=np.float32)      # float32, contiguous!
vao = glGenVertexArrays(1); vbo = glGenBuffers(1)
glBindVertexArray(vao)
glBindBuffer(GL_ARRAY_BUFFER, vbo)
glBufferData(GL_ARRAY_BUFFER, verts, GL_STATIC_DRAW)   # size is taken from the array
glEnableVertexAttribArray(0)
glVertexAttribPointer(0, 3, GL_FLOAT, GL_FALSE, 6 * 4, 0)       # stride and offsets in bytes
glEnableVertexAttribArray(1)
glVertexAttribPointer(1, 3, GL_FLOAT, GL_FALSE, 6 * 4, 3 * 4)
# indices: glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, ebo); glBufferData(..., idx.astype(np.uint16), ...)
#          glDrawElements(GL_TRIANGLES, len(idx), GL_UNSIGNED_SHORT, 0)
```
- Pointer arguments accept numpy arrays, `bytes`, `array.array`, ctypes arrays, or an `int` offset
  (into the bound buffer). `glBufferData(target, data, usage)` or `(target, size, data, usage)`.
- `glGen*(n)` returns one name when n == 1, else a list; `glDelete*(names)` takes a list or an int.
- Depth: `glEnable(GL_DEPTH_TEST)` and clear `GL_DEPTH_BUFFER_BIT` (the view has a 24-bit depth
  and 8-bit stencil buffer). Culling: `glEnable(GL_CULL_FACE)`.

## Textures
`tex = glGenTextures(1); glBindTexture(GL_TEXTURE_2D, tex)`,
`glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, pixels)` (pixels:
numpy uint8 (h, w, 4) or bytes), then set `GL_TEXTURE_MIN_FILTER`/`MAG_FILTER` with
`glTexParameteri` (the default min filter needs mipmaps: call `glGenerateMipmap(GL_TEXTURE_2D)` or
use `GL_LINEAR`). Images: load with `tkinter.PhotoImage` or PIL if installed, or generate with numpy.
Render to texture with framebuffers (`glGenFramebuffers`, `glFramebufferTexture2D`).

## Queries and errors
`glGetString(GL_VERSION)` → str; `glGetIntegerv(GL_MAX_TEXTURE_SIZE)` → int;
`glReadPixels(x, y, w, h, GL_RGBA, GL_UNSIGNED_BYTE)` → bytes (bottom row first).
GL doesn't raise by itself: `gl.gles.check_error("after setup")` raises `GLError` if glGetError
reports one. `gl.available()` says whether GL works here.

## Matrices
There is no GLM/glu: build matrices with numpy (perspective, look-at, rotations) and upload them
with `glUniformMatrix4fv`. GL is column-major: for a numpy matrix `m` written the usual row-major
way, call `glUniformMatrix4fv(loc, 1, GL_TRUE, m.astype(np.float32))` (or pass `m.T` with GL_FALSE).

## Many draws: batching
Every GL call from Python goes through ctypes, so a loop of hundreds of draws a frame costs more in Python
than on the GPU (most on a phone). `from andopy_gui.gl import batch`; if `batch.available()`,
`batch.draw_list(vaos, index_counts, transforms=None, transform_loc=-1)` draws a whole list of meshes
(unsigned-int indices, triangles; an optional vec3[3] uniform each) in one call, and
`batch.draw_parts(...)` draws a model's parts with their matrices worked out in C. They live in the native
voxel library and use the GL functions `gles` already has. The voxel `Renderer` uses them
(`renderer.batched`); keep a plain loop for when `available()` is False.

## Offscreen
`v = gl.OffscreenView(w, h)`; `with v.frame(): ... ; rgba = v.read_pixels()` (top row first) draws
without a window — useful to render a picture and save it, or for tests.

## GUI on top
For buttons, sliders and panels over a GL scene, use Dear ImGui's `imgui.Renderer(view)` inside
your draw function (see the andopy-imgui skill).
