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

## Keyboard and mouse: `andopy_gui.controls`
Chromebooks and PCs have a keyboard and a mouse. Give a game a choice of controls, touch or keyboard and
mouse, with `controls.Controls`: it holds the mode (saved for every game in the workspace's
controls.json; keyboard and mouse is the default on a PC, touch on Android), keys, mouse buttons and the
wheel, and locks the mouse while playing for games that look around.
```python
from andopy_gui import controls, touch
pad = touch.layer(view)
move, look = pad.stick((0, 0.3, 0.45, 1)), pad.drag((0.45, 0.1, 1, 1))
fire = pad.button((0.8, 0.6, 1, 1))
ctl = controls.Controls(view)            # lock=False for games without a look (strategy, 2D, driving)
# in draw(f):
ctl.update(playing=state == "play")      # locks the mouse as play starts, frees it in menus
dx, dy = ctl.look(look)                  # the drag on a touch screen, the locked mouse's moves otherwise
mx = move.value[0] + ctl.axis(("a", "left"), ("d", "right"))
if fire.held or ctl.down(1, "space"): ...    # ints are mouse buttons (1 left, 2 middle, 3 right)
if ctl.tap("e", 3): ...                  # pressed this frame (keys or buttons); ctl.wheel: notches (up +)
if ctl.touch: draw_the_on_screen_buttons()
controls.option(ctl)                     # in a menu (inside an ImGui window): Touch / Keyboard & mouse
ctl.hint(f)                              # "Click to play" while the mouse should be locked but isn't
ctl.end_frame()                          # taps, clicks and the wheel belong to one frame
```
- In mouse mode the touch layer's regions (sticks, drags, buttons) take no fingers: clicks go to Dear
  ImGui and catch-all handlers. `ctl.held`/`ctl.tapped` are sets of lower-case keysyms; `ctl.pointer` is
  where the mouse is (pixels) while it isn't locked.
- Esc frees a locked mouse (and is only that); a click on the game (not on an ImGui window) takes it
  back. `ctl.lock()`/`ctl.unlock()` do it by hand; `view.pointer_lock(on)` and `view.pointer_locked` are
  the view's own (GLFW on a PC, pointer capture on Android 8+, ChromeOS included).
- Mouse events in plain bindings: `<Motion>` (with `e.dx`, `e.dy` while locked), `<ButtonPress>`
  (`e.num` 1-3), `<ButtonRelease>`, `<MouseWheel>` (`e.delta`, 120 a notch). `$ANDOPY_CONTROLS`
  (touch or mouse) overrides the saved choice.

## Pausing: `andopy_gui.pausing`
```python
pause = pausing.Pause(ctl, how="Left thumb moves, right thumb looks.", leave="Leave the crypt",
                      lost="This run ends.", awards=CUPS)      # lost: asked first; area=: the II button's place
ctl.update(playing=playing and not pause.on)
if playing and not pause.step(allowed=not bag_open):           # P, Esc, Start, II, or letting go of the mouse
    step(dt)
dl = pause.draw_list()                   # for marks and gauges: under the window while it's paused
if playing and pause.window(f) == "leave":                     # in the ImGui frame, after the HUD
    state = "menu"
```
Bind a gamepad's Start to `("@pause", "Pause")` or Escape. A key that opens a window in `step` is still in
`ctl.tapped` as that window is drawn: don't shut it with the same press. `hud.flow(width)` before each button
of a row starts another row where the screen is too narrow (a phone held upright).

## Gamepads: `andopy_gui.gamepad`
Every GL view reads a connected gamepad by itself (GLFW on a PC, USB or Bluetooth on Android), beside touch and
keys. Dear ImGui menus work with no code: d-pad or left stick to move, A to press, B or Start for Escape, the
right stick for a pointer that RT clicks. Tell it what the buttons do in play:
```python
fire = pad.button((0.8, 0.6, 1, 1), name="fire")       # the name is what "@fire" means
ctl.pads.bind({"rt": ("@fire", "Fire"), "a": ("space", "Jump"), "x": ("@use|f", "Use"),
               "start": ("Escape", "Menu")})           # {button: (target, label)}
ctl.update(playing=state == "play")      # each frame. False: the gamepad works the menus
imgui.text(f"{ctl.prompt('space', 'Space', 'Jump')} to jump")    # A, Space or Jump: whatever is in use
```
- Buttons go by place: a (bottom), b (right), x (left), y (top), lb, rb, lt, rt, select, start, ls, rs, up,
  down, left, right. Targets: "@name" (a touch button, held or pressed as by a finger), a keysym, "@name|key"
  (the key when there is no such button), mouse2, mouse3, wheel_up, wheel_down.
- The left stick is the view's touch stick (`move.value`), or else W, A, S and D; the right one is its look
  area, so `ctl.look(look)` has it already. `button.amount` is how far a trigger is pulled (0 to 1).
- `bind(..., pointer=True)` for strategy and board games: the left stick moves a pointer, A clicks or drags
  through the touch layer, X is a right click, the right stick holds W, A, S and D to pan, LT and RT turn the
  wheel. `menus={"y": ("w", "Ward")}` gives keys to buttons the menus leave free.
- `bind` with the same table again does nothing, so call it each frame with the table for what is happening.
- Give the first button of a menu the focus: `imgui.set_item_default_focus()` after it. Have Escape close every
  panel and menu, since that is what B and Start do.
- Without `controls.Controls`, use `pads = gamepad.layer(view)`: `pads.bind(...)`, `pads.playing = True`,
  `pads.active` (used last), `pads.state.axes["lx"]`. Tests: `gamepad.set_source(lambda: gamepad.State({"lx": 1.0},
  {"a"}))` is a made-up gamepad.

## Vibration: `andopy_gui.rumble`
`rumble.play("hurt")` shakes whatever the player holds: the gamepad while it's in use, else the phone, else nothing.
Effects, light to heavy: tick, tap, shot, strike, block, jolt, hurt, crash, explosion, heavy; and heartbeat,
success, fail. `play(effect, strength)` scales one, `pulse(seconds, strong, weak)` makes your own, and
`steady(strong, weak)`, called each frame, hums a gamepad only (an engine, a rough road).
- Use it for what the player's body would feel: a blow taken, their own gun, a landing, a blast close by (weaker
  with distance). Not for every coin, nor for what happens to others far off.
- `controls.option(ctl)` already shows the player's switch and strength. Without it, call `rumble.option()` in a menu.
- Tests: `rumble.set_sink(func)` hears each effect in place of the hardware (`None` puts it back).

## Prizes from the hub: `andopy_gui.prizes`
Players can win a nickel (buys them back from one death) and a rainbow cube (clears a level, 27 times) in the VR hub.
A game takes them with two calls; it needs an `imgui.Renderer`, which draws the question and the pause menu's button:
```python
from andopy_gui import prizes
if hp <= 0:
    prizes.death(die, live)        # the end of it: die(), or live() if a nickel's spent; call it each frame if you like
prizes.levels(lambda: next_level if playing else None)     # once, in a game with levels
```
Call `death` at the real end only (the last life), not in games with friends (`not_now=True`). While the player's
asked, `f.dt` is next to nothing.

## Weapons and charms from the hub: `andopy_gui.carried`
Opened from the hub, a game has the player's bag. With `controls.Controls` and an `imgui.Renderer` it opens by itself
(F2, or a button in the pause); to let what's in it be used in a first person game:
```python
from andopy_gui import carried
def shot(at, way, far, harm):                    # it flies: how far off does it hit (and hurt it), or None?
    d, foe = carried.first(at, way, far, is_wall, [(e, e.middle, 0.6) for e in foes])      # is_wall(point) -> bool
    if foe is not None:
        foe.hp -= harm
    return d
arms = carried.Arms(view, shot, foe=10.0)        # foe: how much health an ordinary foe has here; burst=... for grenades
# each frame: if this is True, the game's own weapon isn't fired
busy = arms.step(f.dt, eye, ahead, ctl.down(1))
# after the world and before the HUD: if this is True, the game's own weapon isn't drawn
arms.draw(camera, f)
speed *= carried.pace(); damage *= carried.strength(); hurt *= carried.soak()        # what the charms do: 1.0 without
arms.away()                                      # the player chose one of the game's own weapons
carried.give(carried.charm("pace"))              # something for the bag, to have in other worlds
```

Where a game isn't simply +y up: `arms.up` is which way that is, `arms.moved(m)` takes what's in the air along when the
picture's places move (`m`, 4x4, from the old ones to the new), `arms.apart` is the weapon's 4x4 matrix when players see
themselves from outside, and `arms.idle = True` keeps it out of hands that are busy. `maker/cosmos_bag.py` does it all.
Nothing of it does anything when the game isn't opened from the hub.

## Achievements: `andopy_gui.awards`
```python
cups = awards.Awards("my_game", [
    awards.Award("boss", "Giant Slayer", "Bring down the hill giant", icon="boss"),
    awards.Award("gems", "Magpie", "Pick up 100 gems", icon="gem", goal=100),
    awards.Award("moon", "Moonstruck", "Dance at midnight", secret=True)])     # hidden until it's done
cups.unlock("boss")              # call it freely: only the first time counts
cups.add("gems", 3)              # counted; cups.best("gems", n) for a record, cups.collect("ends", "sea") for
                                 # different things that each count once
cups.menu()                      # in the title window: a button with the count, and the list it opens
```
- A new one announces itself (a badge, a chime, a buzz) in any view drawn with `imgui.Renderer`. They are kept
  apart from the saved game, so a new game doesn't lose them.
- `icon` is one of `procibattle.icons.ICONS`; any other becomes the trophy.
- `awards.Rules(name, dicts)` gives them by itself from `event("kill", "wolf")` and `watch(gold=..., flags=...)`:
  the game maker and `jrpg2d.Game(awards=...)` use it (`awards.WHEN` lists what can bring one).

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
