# Andopy

A free and open-source Python IDE for Android: write, run and debug Python 3 directly on your phone or tablet.

No ads, no accounts, no "premium" packages. Licensed under Apache 2.0, apart from the bundled procibattle asset generators, which have their own license (see [Procibattle's license](#procibattles-license)).

## Features

- **Code editor** with Python syntax highlighting, line numbers, auto-indent, bracket and quote pairing, undo/redo, find and replace, word wrap and adjustable text size.
- **Symbol bar** above the keyboard for the characters that are awkward to type on a phone (`( ) : = " [ ] { }` and Tab).
- **Run** any script with one tap. Output appears in an interactive console that supports `input()`, coloured error tracebacks, Ctrl-C (interrupt), Ctrl-D (end of input) and stopping a stuck program.
- **Python console (REPL)** for trying things out interactively.
- **Packages:** install, uninstall and list packages with pip from inside the app. Pure-Python packages from PyPI install anywhere. Packages with native code (numpy, pandas, pillow…) need Android builds; the app points pip at [Chaquopy's package index](https://chaquo.com/pypi-13.1/) by default. Packages written in C or C++ can also be built from source on the device (see [Building C and C++ extensions](#building-c-and-c-extensions)); Rust and Fortran code still need a ready-built wheel. When a program stops because a library isn't installed, the app offers to install it, along with whatever else that program and its own modules import and don't find, by the names pip knows (`import PIL` is `pillow`, `import cv2` is `opencv-python`…): you see the names before anything is installed. Kivy isn't available; tkinter is built in (see below).
- **Files:** a file browser for your workspace (create, rename and delete files and folders), plus opening and saving any file on the device through Android's file picker. "Open with Andopy" works from file managers.
- **AI assistant** (optional, bring your own model): a chat panel beside the editor that can see the open file and selection, with quick actions (explain, find bugs, improve, add comments, write tests), "Ask the assistant to fix" after a crash, and one-tap insert or replace for code in answers. Works with Claude through the Anthropic API, or any OpenAI-compatible server, including a local llama.cpp or Ollama model. See [AI assistant](#ai-assistant).
- **MCP server** (optional): lets AI tools you already use (Claude Code, Cursor, other MCP clients) read, edit and run the Python files on your phone, while you watch the changes in Andopy's editor. See [MCP server](#mcp-server).
- **GUI programs:** `tkinter`, `tkinter.ttk` and `turtle` work, drawn with native Android views. See [GUI programs](#gui-programs-tkinter-and-turtle).
- **3D games without asset files:** OpenGL ES, Dear ImGui, multitouch and a bundled 3D model generator (units, characters, items, villages, forests, dungeons), with first-person, strategy and role-playing example games, and texel splatting for 3D pixel art. See [Generated 3D assets and example games](#generated-3d-assets-and-example-games).
- **Game maker:** make 3D games from generated levels, things placed in an editor and Python scripts, played in first person, third person or as a commander, or 2D role-playing games, top-down or isometric; export them as standalone games or as levels for Godot, Unity, glTF or the web. See [Game maker](#game-maker).
- **Virtual reality:** every game plays in a headset, on a big screen or with its 3D world all round you and your own hands in it: on a Meta Quest by itself, or on a PC through OpenXR (SteamVR, Virtual Desktop). See [Virtual reality](#virtual-reality).
- **Andopy for PC:** the same libraries on Windows, macOS and Linux, so the games run unchanged on a PC, with Cython compiling the hot loops. See [Andopy for PC](#andopy-for-pc).
- **Git and GitHub:** clone repositories into the workspace, commit, pull, push, switch and create branches, and open pull requests, with a GitHub token. The assistant can do the same, and can copy a library's source straight into your project. See [Git and GitHub](#git-and-github).
- **Export as an app:** turn a script and its folder into a standalone, signed APK you can install, share or publish, built on the phone and offline. See [Exporting apps](#exporting-apps).
- Every program runs in its own process with a fresh interpreter, so a crash or infinite loop can never take the editor down with it.

Python 3.13 is provided by [Chaquopy](https://github.com/chaquo/chaquopy) (MIT license). Dear ImGui and cimgui are MIT licensed. On a PC, windows come from [GLFW](https://www.glfw.org/) (zlib license) and compiling uses [Cython](https://cython.org/) (Apache 2.0). Sound uses [miniaudio](https://github.com/mackron/miniaudio) and [stb_vorbis](https://github.com/nothings/stb) (both public domain or MIT-0/MIT). Block worlds use [stb_voxel_render, stb_perlin and stb_image](https://github.com/nothings/stb) (public domain), vendored in `app/src/main/cpp/stb/`. Headsets are reached through Khronos's [OpenXR](https://github.com/KhronosGroup/OpenXR-SDK) headers and Android loader (Apache 2.0 or MIT). The editor is [Sora Editor](https://github.com/Rosemoe/sora-editor) (LGPL 2.1) with the MagicPython TextMate grammar (MIT license).

## Download

Every pull request (and every version tag) is built by GitHub Actions; a build can also be started by hand from the Actions tab (Run workflow). Open the [Actions tab](../../actions), choose the latest successful **Build APK** run and download the `andopy-debug-apk` artifact. Unzip it and install the APK (Android 7.0 or newer, 64-bit ARM or x86_64). Debug builds are all signed with the same key (`app/debug.keystore`, committed on purpose), so a newer one installs as an update and keeps your scripts and settings. Release builds use your own key, so switching between debug and release APKs needs an uninstall.

## GUI programs (tkinter and turtle)

Andopy has its own `tkinter`: the same API, drawn with Android views instead of Tcl/Tk. When a program opens a window, the console switches to it; the toolbar buttons switch between the app and the console, and Back closes the window.

Supported:

- `Tk`, `Toplevel`, `Frame`, `LabelFrame`, `Label`, `Message`, `Button`, `Checkbutton`, `Radiobutton`, `Entry`, `Spinbox`, `Text`, `Scale`, `Listbox`, `Scrollbar`, `Canvas`, `Menu`, `Menubutton`, `OptionMenu`, `PanedWindow`, `PhotoImage` (PNG, GIF, JPEG and PPM/PGM/PAM files or data, `put`, `get`, `copy`, `zoom`, `subsample`, `write`, transparency)
- `pack`, `grid` and `place`, using Tk's own pack algorithm
- `StringVar`/`IntVar`/`DoubleVar`/`BooleanVar` with traces, `after`, `bind` with event sequences, bindtags and canvas `tag_bind`
- `ttk`: the themed widgets above plus `Combobox`, `Progressbar`, `Notebook`, `Separator`, `Sizegrip` and a basic `Style`
- `messagebox`, `simpledialog`, `filedialog` (browses the device), `colorchooser`, `scrolledtext`, `font`
- `turtle`, unchanged from the standard library

Touch counts as mouse button 1 (`<Button-1>`, `<B1-Motion>`, `<ButtonRelease-1>`, `<Double-Button-1>`). Multitouch works: every finger is its own mouse on the widget or canvas item it touched, so several buttons or items can be held at once (a game pad, for example). `event.pointer` tells fingers apart: 0 for the first finger down, then 1, 2… The menu also offers the soft keyboard and an arrow-key pad for programs that read keys, and a hardware keyboard works too.

Andopy extras for games and custom controls (not in desktop Tk):

- **Alpha on canvas items:** every item takes `alpha=` from 0.0 to 1.0 (`c.create_oval(…, fill="red", alpha=0.4)`, `c.itemconfigure(item, alpha=…)`), images included. Tk's `stipple="gray50"` (and gray75/25/12) is drawn as the matching alpha. Canvas colors and `PhotoImage.put` also take `"#RRGGBBAA"` and `(r, g, b, a)`.
- **Fast frames:** `img.configure(data=…)` replaces a `PhotoImage` in place and every widget or item showing it updates; with PPM, PAM or PNG data there's no round trip, so a numpy array rendered as `b"P6 w h 255\n" + rgb.tobytes()` can be shown every frame. PAM (`P7`, `DEPTH 4`) carries alpha.
- **Chroma key:** `img.chroma_key("#ff00ff", tolerance=0)` makes a color see-through, now and after each reload, for sprites and non-rectangular controls.

Not supported (yet): `ttk.Treeview`, styling of `Text` tags, `Canvas.create_window`, `postscript`, raw Tcl (`tk.call`/`eval`). Units are Android dp, so a 400-pixel window fits on a phone.

The `andopy_gui` package is where Andopy's own, Android-first GUI API will grow; `tkinter` is built on it.

## Sound

Programs can play sound with Andopy's built-in `andopy_audio` module, which uses [miniaudio](https://miniaud.io) (with stb_vorbis for Ogg) through AAudio or OpenSL ES:

```python
import andopy_audio as audio

boom = audio.Sound("boom.wav")          # WAV, MP3, FLAC or Ogg Vorbis
boom.play(volume=0.8, pan=-0.3, pitch=1.2)   # plays can overlap; returns a Voice to adjust or stop
music = audio.play("theme.ogg", loop=True)
boom.play(place=(2.0, 0.0, -3.0))       # 2 m to the right and 3 m ahead, for headphones: move it with voice.place()
audio.tone(440, 0.2, wave="square")     # beeps: sine, square, saw, triangle, noise

stream = audio.Stream(rate=22050)       # generated audio: keep writing numpy/array samples
stream.write(samples)
```

Mixing happens in native code, so a busy Python loop doesn't make sound stutter; Python pushes samples rather than running on the audio thread. Sound stops when the program ends. `tkinter`'s `bell()` beeps. The library is `app/src/main/cpp/andopy_audio.c`, loaded with `ctypes`, so it doesn't depend on the Python version.

## Block worlds

`andopy_voxel` is a built-in module for worlds of 1 m blocks: terrain generated with stb_perlin (hills, mountains, caves, rivers, a sea, trees and ore), digging and building, sky light and torch light kept apart and drawn by the shader (night darkens the sky; torches glow warm and flicker, lava glows red-orange), a sky that turns smoothly from dawn to day, dusk and a starry night with drifting clouds and changing weather (rain, snow that settles in layers a sixteenth of a block deep until it makes snow blocks and freezes still water into slippery ice (torches and lava melt it again), lightning storms, with rain that drums on the roof when you shelter and thunder that rolls in after the flash), finite water and lava that flow (water meeting lava turns to stone), rays and body movement against the blocks, and saving. The world lives in native code (`app/src/main/cpp/andopy_voxel.c`, on [stb_voxel_render](https://github.com/nothings/stb)) and is drawn with stb_voxel_render's shaders on OpenGL ES 3.0, a few changed chunks remeshed each frame. Procibattle models become voxel models at 16 voxels to the metre (items at 16 voxels along their longest side) and keep their animations:

```python
import andopy_voxel as vx

blocks = vx.default_blocks()
world = vx.World((128, 64, 128), blocks)
world.generate(seed=1)
world.set(10, world.top(10, 10), 10, "torch")
hit = world.raycast(eye, forward)            # .block, .before (where to place), .id
pos, hits = world.move(pos, velocity * dt)   # "ground", "head", "x", "z"
r = vx.Renderer(blocks)                      # then r.begin(camera, frame); r.draw_world(world); r.end()
boar = vx.VoxelModel(procgen.build("creatures/beast", "boar"))   # boar.draw(r, matrix, clip="walk", time=t)
```

A block taken out with `world.smash(x, y, z)` bursts into little cubes with its own textures (`app/src/main/cpp/andopy_bits.h`). They fall, pile up, float, burn in lava, are kicked aside by whoever walks through, and shrink away after a few seconds; in a headset a grip picks one up and opening the hand throws it. Blockhaven and the Game Maker's block worlds do this by themselves. How a cube's corners meet the blocks is taken from [TruVoxel](https://github.com/balrogbob/TruVoxel), by Andopy's author, and is under Andopy's license here.

The example `voxel_survival.py` (Blockhaven) is a small survival game on it: break and place blocks, craft tools at a crafting table and smelt ore at a furnace, keep fed, mind fall damage, lava and drowning, carry water and lava in a pail, and trade coins with villagers. Animals roam by day and monsters by night and in dark caves; all of them, and every item, are procibattle models as voxels. `tests/voxel/test_voxel.py` checks the library without a GPU.

### OpenGL ES

Programs can draw with the GPU through `andopy_gui.gl`: a `GLView` tkinter widget plus bindings for every OpenGL ES 3.0 function, generated from Khronos' registry (`tools/gen_gles.py`) and called through `ctypes`. Buffers and textures take numpy arrays. The program owns the frame loop:

```python
from andopy_gui import gl
from andopy_gui.gl.gles import *

view = gl.window("Demo")

def draw(frame):                       # frame.width/height in pixels, frame.dt in seconds
    glClearColor(0.1, 0.2, 0.3, 1)
    glClear(GL_COLOR_BUFFER_BIT)

gl.run(view, draw)                     # vsync-paced, handles tkinter events between frames
```

The EGL side is `app/src/main/cpp/andopy_gl.c`. `tests/gl/test_gl.py` runs it headless on Mesa.

### Dear ImGui

`andopy_gui.imgui` is a second GUI toolkit: [Dear ImGui](https://github.com/ocornut/imgui) (docking branch) drawn with OpenGL ES, with an imgui-bundle-style snake_case API generated from [cimgui](https://github.com/cimgui/cimgui)'s description (`tools/gen_imgui.py`):

```python
from andopy_gui import imgui

value = 0.5
def gui():
    global value
    imgui.begin("Hello")
    changed, value = imgui.slider_float("value", value, 0.0, 1.0)
    imgui.end()

imgui.run(gui, dockspace=True)
```

Touch acts as the mouse, two fingers scroll, and the soft keyboard opens while a text field is edited. Sizes and fonts follow the screen's density. `imgui.Renderer` draws Dear ImGui over a program's own OpenGL frames. `tests/imgui/test_imgui.py` checks the struct layouts against C++ and drives a GUI headless on Mesa.

### 3D scenes

`andopy_gui.scene` is a small 3D layer on top: numpy matrix helpers, meshes (cube, sphere, plane, OBJ files or your own arrays), a lit default shader, textures, render targets and an orbit camera driven by touch:

```python
from andopy_gui import gl, scene

view = gl.window("Cube")
cam = scene.OrbitCamera(distance=4).attach(view)   # drag to orbit, pinch to zoom
mesh = {}

def draw(f):
    mesh.setdefault("cube", scene.Mesh.cube())
    scene.clear((0.1, 0.1, 0.15, 1))
    scene.draw(mesh["cube"], cam, f, model=scene.rotate_y(f.time * 30), color=(0.9, 0.5, 0.2))

gl.run(view, draw)
```

### Multitouch

`andopy_gui.touch` tracks each finger on a GL view separately and gives it to one owner when it lands: Dear ImGui (for fingers on its windows), then the program's regions (virtual sticks, drag areas, buttons), then catch-alls such as the orbit camera. So an ImGui panel, a movement stick and a look area can all be used at once:

```python
from andopy_gui import touch
t = touch.layer(view)
move = t.stick((0, 0.4, 0.5, 1))     # value: (-1..1, -1..1) while held
look = t.drag((0.5, 0, 1, 1))        # take(): pixels moved since last time
```

`t.debug_draw()` shows fingers and their owners on screen, and `t.log = True` prints them.

The bundled examples `gl_triangle.py`, `imgui_demo.py`, `scene_cubes.py` (3D with a Dear ImGui panel) and `touch_walk.py` (first-person movement with two thumbs plus a panel) show the layers, and the three games below put them together.

### Keyboard and mouse

Every example game and every game maker game can be played with touch or with a keyboard and mouse
(Chromebooks and PCs): the choice is in each game's first menu (the maker: its title screen and the editor's
"Play with"), and it is remembered for every game. Keyboard and mouse is the default on a PC, touch on
Android. With keyboard and mouse the on-screen sticks and buttons go away; first- and third-person games
lock the mouse while you play (it looks, the left button attacks or fires, the right button uses; Esc
frees it, a click takes it back); strategy games select with the left button (drag a box), order with
the right and zoom with the wheel. On Android the mouse lock uses pointer capture (Android 8 and up,
ChromeOS included). Games use it through `andopy_gui.controls`:

```python
from andopy_gui import controls
ctl = controls.Controls(view)          # lock=False for games without a look
ctl.update(playing=True)               # each frame: locks the mouse in play, frees it in menus
dx, dy = ctl.look(look_drag)           # the touch drag, or the locked mouse
if ctl.down(1, "space"): fire()        # mouse buttons are 1-3, keys are Tk keysyms
controls.option(ctl)                   # in a menu: Touch / Keyboard & mouse
```

### Gamepads

Every example game and every game maker game also plays with a gamepad, plugged in or over Bluetooth, on a PC
or Android. Pick it up at any time: it works beside touch or keyboard and mouse, the on-screen buttons go away
while you use it, and what the screen tells you to press changes to its buttons. The d-pad or left stick moves
through menus, A chooses, B goes back and Start is the game's menu. In play the left stick moves and the right
one looks; in strategy, builder and board games the left stick moves a pointer, A clicks (hold it to drag), X
is a right click, the right stick pans and the triggers zoom. A game's controls menu lists its buttons while a
gamepad is connected, with the look speed and an option to turn up and down over. Dear ImGui programs get the
menu part with no code at all, and in plain tkinter windows the d-pad, A and B are the arrow keys, Return and
Escape. A game says what its buttons do with `andopy_gui.gamepad`:

```python
ctl.pads.bind({"rt": ("@fire", "Fire"),      # the touch button named "fire"
               "x": ("f", "Use"), "start": ("Escape", "Menu")})      # keys
ctl.prompt("f", "F")                          # what to press: "X" on a gamepad, "F" on a keyboard
```

### Playing together

Nine of the example games can be played with others, on phones and PCs alike: Lamplight Parlour (board games
against each other, sudoku and jigsaws together), Larkmoor Links (up to four in a round), Apexridge Racing (up to
six drivers at once, with computer drivers in the other places), Lanternhook Inn (cards and board games), The
Kettleford Watch (tactics, the band shared out among you), Starling Gate (defending it together), Skarnfall (up to four, against each other or the computer), Tallow Reach (up to four in one galaxy), Bramblecombe Farm
(up to four on the host's farm, who may come and go) and Harrowfen Banner (two bands against each other, or side by side).

So can the games you make with the Game Maker, in nine of its modes; see [Game maker](#game-maker).

- **On one device.** The Parlour's board games, golf and Harrowfen's bands take turns. Apexridge splits the screen for two: a gamepad
  each, two sides of a keyboard, or a thumb each on a touch screen.
- **On the same Wi-Fi.** Choose *Play with friends* (or the button that says so in the game's own words). One of you hosts; the others
  see the game in their list and join it. If the list stays empty (some routers and phones block it), type the
  address the host's screen shows. A PC's firewall may ask whether to let the game in: say yes for private networks.
- **From different homes.** One of you runs the relay, a small server that passes messages on, on a computer the
  others can reach: a rented server, or a PC at home with TCP port 47610 forwarded to it by the router.

  ```bash
  andopy relay --password "a long one"                   # with Andopy for PC
  python relay.py --password "a long one"                # or that one file by itself, needing only Python
  ```

  In the game everybody types the relay's address and password under *Over the internet*. The host opens a room and
  tells the others its code. Without `--cert` and `--key` the connection isn't encrypted: anybody on the way could read
  the names, moves and password, so don't reuse a password. With a certificate, put `tls://` before the address.

Someone whose connection drops has half a minute to come back to their place; after that a computer plays on for them
in golf and racing. Your own games do it with `andopy_gui.net`:

```python
lobby = net.Lobby("mygame/1", "My Game", seats=4)        # a window: who's here, hosting, joining, Start
if lobby.draw(f) == "start":                             # the host pressed it
    lobby.room.send({"start": seed})
for what, who, msg in lobby.room.events():               # what the others said, once a frame
    ...
```

### Vibration and achievements

The example games and game maker games shake the gamepad, or the phone when you play by touch, for blows, shots,
crashes and explosions. A game's controls menu turns it off or down, for every game at once. On a PC it works with
gamepads on Windows (XInput) and Linux (where your user may write to the gamepad's `/dev/input` device).

They also have achievements, listed from the title screen and announced as you earn them. They are kept apart from
the saved game, so starting over doesn't lose them. In the game maker, the Game tab's Achievements says what brings
each one: foes felled, gold held, levels won, a flag, or a script. For a game of your own:

```python
from andopy_gui import awards, rumble

rumble.play("explosion", 0.8)                 # or tap, shot, strike, hurt, crash, heartbeat...
cups = awards.Awards("my_game", [awards.Award("gems", "Magpie", "Pick up 100 gems", icon="gem", goal=100)])
cups.add("gems")                              # announced, with a chime, at the hundredth
cups.menu()                                   # in a Dear ImGui window: the button that lists them
```

### Generated 3D assets and example games

Andopy bundles [procibattle](https://github.com/balrogbob/Procibattle) (under its own license, see [below](#procibattles-license)), a generator of low-poly textured models: tanks, soldiers and RTS buildings, fantasy, western, modern and cyber characters with animation clips, weapons and items, medieval villages, castles, modern offices and flats with lifts, hundred-storey cyber megablocks built a few storeys at a time, forests, towns and whole dungeon levels. Every model comes from an id, a variant and a seed, so a game needs no asset files. `andopy_gui.procgen` draws them with OpenGL ES: `Static` merges a model (or a whole placed level) into a few meshes, `Rig` keeps the parts separate so clips play, doors open and turrets turn, and its renderer lights them with a sun, up to 8 point lights and fog. It also has picking helpers (`screen_ray`, `ray_plane`, `project`).

The rest of a game comes from there too: skies and weather (rain, snow, fog, lightning; with `andopy_surface`, snow that piles up and melts into puddles, ice on ponds and slippery glaze, worked out in native code), hills with water, furnished rooms with walkable-floor grids, creatures with their own voices, first-person weapon models, explosions, fire and other sprite effects, decals (blood, scorch marks, puddles), flags and emblems, distance LOD and wrecks, sounds and music (generated, cached, and positioned in the world), and NPCs with names, dialogue trees and shops. `procgen.Loader` runs a generator a little each frame behind a progress bar, so a game shows a loading screen instead of freezing while it builds its world. `procgen.AdaptiveMusic` plays a score's stems together and fades each one in or out as a game's danger rises and falls (`procibattle.adaptive`), with stingers on the bar lines. `procgen.Cutscene` plays a `procibattle.cutscene` timeline (camera paths, cuts and blends, subtitles, fades, letterbox bars and cues) on a camera, and a tap skips it. `andopy_gui.hud` draws the rest of a heads-up display on Dear ImGui: crosshairs that open as you fire, hit markers, damage numbers that pop out of what you hit, a health bar whose lost part drains away after a hit, red arcs that point at whoever hit you, a compass strip, a radar, gauges, waypoint markers that cling to the screen edge when off screen, cooldowns, a message feed, key prompts and status icons (the bookkeeping is `procibattle.hud`). `andopy_gui.talk` runs `procibattle.story` conversations in a dialogue box (lines type themselves out, options are buttons or number keys, skill checks show their odds) and shows a quest journal and quest news. With `talk.Voices`, people speak their lines in a made-up language (`procibattle.voices`: invented words that stay the same each time, ten kinds of voice, moods, a question that rises at the end), and the text types out in time with them; or they chirp as it types. `procgen.play_samples` plays any generated sound, such as a voice's laugh or sigh. `talk.Radio` plays short barks (`procibattle.voices.Barks`: a unit answering an order, a base under attack, a control tower clearing a landing) over a radio-sounding handset, one at a time with the most urgent first, made on a worker thread, with a subtitle that types out in time. `andopy_gui.companion.Companion` is a pet that follows the player (any `pets/pet`): it comes to heel, sits and lies down when you stop, swims after you, turns up beside you when it falls behind, and dogs bite foes that come close. `procgen.Cockpit` is the view from a vehicle's own seat: a car, truck, plane, helicopter, boat, train, mech, titan or spacecraft interior round the camera, its wheel, sticks, needles, lamps and screens following the game.

```python
from andopy_gui import gl, procgen, scene

view = gl.window("Generated")
cam = scene.OrbitCamera(distance=12, pitch=25).attach(view)
things = {}

def draw(f):
    if not things:
        things["tank"] = procgen.Rig(procgen.build("rts/tank", "heavy", seed=3), team="red")
        things["hero"] = procgen.Rig(procgen.build("characters/fantasy", "knight", seed=1))
    r = procgen.renderer()
    scene.clear((0.6, 0.7, 0.8, 1))
    r.begin(cam, f)
    things["tank"].draw(r, scene.translate(-3, 0, 0), turn={"turret": f.time})
    things["hero"].draw(r, procgen.yaw_matrix(3, 0, 0, 180), clip="walk", time=f.time)
    r.end()

gl.run(view, draw)
```

Force fields come from `procibattle.shields` and `procgen.Shields`. A `Shield` keeps the numbers: a ship's
shield soaks damage and comes back after a few quiet seconds; a spell ward is cast, lasts a while, breaks
when it has taken enough and then has to cool down. `procgen.Shields` draws it as a translucent blue oval
(or sphere) with a hex grid, fitted round a model and moving with it. A ship's shield can't be seen until
something hits it: then the grid lights up where the shot landed, a ripple spreads out, and a blue flare
bursts on the surface. A ward glows faintly the whole time it's up. `strike` spends a hit on the shield and
returns what gets through to the hull; `react` plays the shield's sounds and flares.

```python
from procibattle import shields
bubbles = procgen.Shields()
ward = shields.Shield.spell(45, duration=8, cooldown=12, radii=(0.8, 1.1, 0.8), centre=(0, 1, 0))
ward.cast()
hurt = bubbles.strike(ward, player_matrix, damage, source=foe_pos)   # what passes through
ward.step(dt); bubbles.step(dt); bubbles.react(ward, player_matrix, fx)
bubbles.draw(r, ward, player_matrix)                                  # after the opaque things
```

Five example games use it with Dear ImGui and multitouch. Each shows a loading screen while it generates; the 3D ones play generated sounds and music:

| Example | Game |
|---|---|
| `fps_crypt.py` | First-person dungeon crawler. Each level is generated (dungeon, crypt, prison, sewer, cave or mine) with doors that open as you come near, torch and brazier lights, traps, chests, gold and potions. Slimes, skeletons, goblins, spiders and orcs chase you through the corridors; you cast bolts from a staff held in your hands, and hits leave sparks, scorch marks and blood. Move with the left thumb, look with the right; there are FIRE and USE buttons, a minimap, and stairs down to a harder level. The music is adaptive: it turns from calm to danger as foes hunt you and close in, and settles again once they're gone. The HUD has a crosshair that opens as you fire, damage numbers, a health bar with a draining ghost, red arcs toward whatever hit you, and a compass and marker for the stairs once you've seen them. WARD (R, or the middle mouse button) casts a bubble of blue force round you that soaks blows until it breaks or fades, then needs time to come back. The menu's look can switch to texel splatting (3D pixel art, `andopy_texel`), with blocky creatures. Gentle, Normal and Fierce set how hard foes hit, and the descent is kept as you reach each floor. |
| `rts_skirmish.py` | Real-time strategy against a computer opponent. Drag to scroll and pinch to zoom; tap to select, move and attack, or box-select. Train soldiers and three kinds of tank, and build refineries and gun turrets. Includes health bars, a minimap and enemy attack waves. Fight on an open field or inside a generated arena (bunker, foundry, ruins or cavern) with corridors, choke points, high ground and resource sites; units find their way round the walls. Each battle has its own weather and sky; tanks leave tracks, explode into burning wrecks and switch to simpler models far away. Destroy the enemy HQ to win. The battle music is adaptive: it climbs from calm through tension to battle as the enemy comes near and your units open fire. Your units answer over the radio in a made-up tongue, with subtitles (`procibattle.voices.Barks` through `andopy_gui.talk.Radio`): when picked, ordered to move or attack, in position, under fire or fresh from the factory, and HQ calls the news (buildings finished, the base under attack, units lost, enemy waves). Easy, Normal and Hard set the enemy's income and how soon, how often and how strongly it attacks. |
| `voxel_survival.py` | Blockhaven: a survival game in a generated world of blocks (see [Block worlds](#block-worlds)). Mine with the MINE button (tools of wood, stone and iron mine faster and get ore; mining rock trains a Mining skill that speeds it up), smelt copper and tin into bronze, PLACE blocks, open the BAG to craft, USE to eat, fill and pour a pail, or trade with villagers. Health, hunger, breath, fall damage, day and night, animals, monsters and skeleton archers. Win over the stray dog with raw meat and it follows you and bites the monsters that come for you; compies bolt through the grass, and a ceratopsian charges if you strike it. |
| `rpg_village.py` | Third-person role-playing game: a village in a clearing among forested hills, with a pond and passing weather. Talk to the guard, merchant, smith, priest, the village elder and a child who skips about by the chapel, or walk into the tavern to talk to its innkeeper and patrons and buy food. Fight the bandits at their camp and the wolves in the woods, recover the strongbox for the reward, and buy potions and weapon upgrades. WARD (R, or the middle mouse button) raises a shield spell of blue force that takes the blows for a while. The quests and talk run on `procibattle.story` (a journal of quests, talk scripts with conditions and effects) in `andopy_gui.talk`'s dialogue box and journal window (J), and the villagers speak a made-up tongue in voices that suit them (`procibattle.voices`; the menu switches it to chirps or quiet). Mine copper, coal and stone in the old quarry with a pickaxe from the smith and sell it to him, and pick redleaf by the pond for the merchant's potions; Mining and Herbalism level up as you work (`procibattle.work`). The priest sends you down into the crypt behind the chapel: a generated dungeon whose foes, boss, loot, keys and locked doors are placed by `procibattle.encounters`. Item icons in the bag are drawn with a render target. Sella the beastkeeper sells pets (dogs that guard you, cats, a rabbit and more, by `andopy_gui.companion`) and hires out a riding dinosaur, and has a quest to bring home a lost calf; dinosaurs graze the meadow and raptors hunt in the woods. Swim the pond, or climb the lookout's ladder and dive in. The menu's look can switch to texel splatting: the village under its own sky, the tavern and the crypt, with blocky people and beasts. |
| `factory_2d.py` | Tinmarsh Works: a top-down factory in 2D. Drills mine copper and coal, belts carry the ore to a furnace and a cart takes the bars along the rails to a crate (`procibattle.factory`). Pick a piece (belts, fast belts, drills, furnaces, crates, splitters, rails, carts), turn it and tap the map to build; tap a piece to see what it holds, turn it or take it away. Every piece, rock, cart and item is a sprite from `procibattle.sprites2d` sheets (a row per state and animation, a column per facing), drawn with Dear ImGui's draw list; the sheets are rendered once and cached. |
| `thistlewick_saga.py` | Thistlewick Saga: a top-down 2D role-playing game in the classic style, on `andopy_gui.jrpg2d`. A knight, a mage and a cleric walk a generated world (`procibattle.jrpg`): an overworld of fields, forest and roads, towns whose doors open on an inn, shops, a smith and a chapel, villagers with talk, wares and quests that send you to this world's own dungeons, and dungeons floor by floor down to a boss. Monsters jump out in the wilds for turn-based fights (`procibattle.battle`): attack, skills and magic by class, items, guarding and running, weaknesses and poison, then xp, gold, loot and levels. Mages and clerics learn Ward, a bubble of blue force round an ally that soaks damage and flares where it's struck. Arrow keys or a tap walk; tap a person to talk. Every tile, building, tree and person is a sprite rendered once and cached. |
| `quillmoor_ascent.py` | Quillmoor Ascent: the same game in isometric 2D (2:1 diamond tiles), in the highlands, with a barbarian, an archer, a rogue and a cleric and three floors to each dungeon. Change `SEED`, `PARTY` or the style for another game. |
| `ship_designer.py` | Ship Designer: design spaceships as a game's shipyard would let you, on `andopy_gui.shipyard`. Pick a hull (fighter to colony ship) and a race's style, then fit its slots with parts (guns, turrets, engines, reactors, shields, armour, sensors, cargo pods...) in sizes S to L and Mk I to Mk III, and watch the stats change; or switch to Voxel and build the ship voxel by voxel (armour, glass, thrusters, reactors...) and stamp parts anywhere, up to the class's voxel cap, with mirror, brush, undo and redo. Done saves the ship (and a MagicaVoxel .vox) to `ships/`. A Rules switch tries it as a game's refit: unlocked parts, an era, and credits to pay. |
| `hollowstar_run.py` | Hollowstar Run: a space game made with the Game Maker's Space mode (`andopy_gui.maker.space_play`). Fly the Tern between eight star systems joined by jump gates. Shoot asteroids for ore and sell it at mining stations, fight raiders for credits and blueprints, and dock at a shipyard to refit your ship in the ship designer or buy a better one. Raiders get bolder the further you jump from home, and their flagship waits in the furthest system. Every ship's shield is an unseen oval round it until a shot lands: then a blue hex grid ripples out from the hit, and it bursts when the shield gives out. The first run saves it as a maker project in `games/hollowstar_run`, so the Game Maker can open it and change anything. Station control and your ship's computer talk over the comms in a made-up tongue, with subtitles (the HUD's Comms button turns them to subtitles or off). |
| `ironvale_watch.py` | Ironvale Watch: command a titan, a walking fortress a hundred and forty metres tall (`andopy_gui.maker.titan_play`). Start on its bridge by the command chair, walk the decks and talk to the crew, and ride the turbolift between the bridge, war room, weapons control, mess hall, quarters, medbay, head and engineering. Sit in the chair to take the controls: the titan strides across the hills, seen from behind or from its bridge window, while walkers come over the ridges in waves. Get up to stand on the bridge again. |
| `farhaul_traders.py` | Farhaul Traders: a space trading game made with the Game Maker's Space mode with trade on (`andopy_gui.maker.space_trade`). Three star systems, six inhabited worlds and four belt outposts, each with a market and a mission board. Start in the Wren, a courier: buy where goods are made and sell where they're wanted, carry sealed cargo and parcels, hunt bounties, buy the Brawler (a battleboat with turrets and heavy shields) at an industrial world, or turn pirate: destroy traders, scoop up their cargo, sell it at the Black Lantern and dodge the police. Then buy the Hearthbarge, a superfreighter that is a mobile base (`andopy_gui.maker.space_carrier`): eight auto-targeting turrets, the strongest shields, a bay your ships land in, eight drones (four out at once) and decks you walk around. Make 150000 credits to win. Saved as a maker project in `games/farhaul_traders`. Station control, pirates, the police and your ship's computer talk over the comms, voiced in a made-up tongue with subtitles (every maker space game has them; the HUD's Comms button turns them to subtitles or off). |
| `starling_gate.py` | Starling Gate: a tower defence game made with the Game Maker's Tower defence mode (`andopy_gui.maker.tower_play`). Creeps follow the path from the portal to the Starling Stone over four maps, from the meadows to a volcano. Tap a pad and build: arrow, cannon, mage, frost, tesla, mortar, laser and missile towers at three levels, spikes on the path and gold mines. Tap a tower to upgrade it, sell it or say whom it aims at; calling a wave early pays gold. Bats fly straight over, beetles shrug off small hits, and a boss costs ten lives. Up to three stars a map, by the lives left; stars and the battle you're in are saved. |
| `galactic_dominion.py` | Galactic Dominion: real-time strategy across four star systems joined by warp lanes, on `procibattle.dominion`. Play humans, furrians, robots or horrors against one to three AI rivals. Each system has an asteroid field (miners haul its alloy home), two habitable planets with building slots (mines, power plants, defence batteries) and a Lagrange point where a base trains your fleet: fighters, gunships, frigates and cruisers, each race's ships in its own style. Each race also has a ship and a building of its own: human carriers and trade ports, furrian prowlers and hunting lodges, robot menders and foundries, horror leeches and hives. The AIs play their race's way, on easy, normal or hard. Constructors raise new bases to claim systems. The galaxy view shows who holds what and sends fleets along the lanes; the system view is where you select, move, attack, mine and build; the planet view lands on a world, where you build on its four plots in your race's style or pull buildings down. Research unlocks the rest of the fleet: frigate and cruiser hulls, your race's own ship, new parts (railguns, missiles, lances, afterburners, regenerating shields and more) and Mk II and Mk III parts. The base's Shipyard opens the ship designer (`andopy_gui.shipyard`) on the hulls you can train, with only the parts you've researched; a design you name joins the base's build buttons and flies with its own hull, shields, guns, range and speed. The AIs research their race's way and refit their warships as they go. Ships, bases and defence batteries have shields that take fire before the hull and come back after a few quiet seconds; struck, they light up as blue hex ovals where the shots land. Destroy every rival base to win. Your crews answer over the radio in your race's own made-up tongue, with subtitles, and your race's adviser calls the news: bases under attack, buildings finished, ships lost, rival bases falling. |
| `ashen_spiral.py` | Ashen Spiral: a first-person roguelike. Each run goes down a spiral of generated dungeon floors, harder as it goes, with a boss every third floor. Weapons are loot from `procibattle.gear` (hand crossbows, bows, staves, blades) of every rarity, with elements and legendary effects. WARD (G, or the middle mouse button) casts a shield spell that soaks blows until it breaks. Kills give experience, and each level offers three perks for the run. Death ends the run, but the embers earned from kills, floors, bosses and shards are kept: in the Sanctum between runs they buy permanent upgrades (health, damage, attack speed, a rarer starting weapon, flasks, fortune, warding, a second wind), saved to `ashen_spiral/` in the workspace. Voices in the spiral's own made-up tongue, with subtitles: you call out level-ups, flasks, fine weapons, low health and your second wind; each boss taunts you, rages when hurt and curses you as it falls; the shrine keeper and the Sanctum's keeper talk you through the stairs and the upgrades. The Sanctum's look can switch to texel splatting, with blocky foes. |
| `apexridge_racing.py` | Apexridge Racing: arcade racing on tracks generated from a seed (`procibattle.racetrack` and the `racing` kit). Pick a grand circuit, a street track, a banked oval, a kart track or a dirt rally loop, then the laps, the number of rivals and their pace, your paint and number. The road, kerbs, barriers, land, stands, pits, trees and cars are generated, and AI drivers race along the racing line. Each race opens with a flyover of the track that comes down onto the grid (tap to skip). There are start lights, laps, sectors, places and best laps, a minimap, tyre smoke, dust and skid marks, and generated engine, tyre, crash and crowd sounds. Steer with the left thumb and use GAS and BRAKE on the right (hold BRAKE when stopped to reverse); VIEW changes the camera (the last view is from the driver's seat, with working dials), RESET puts you back on the track, and braking help is optional. Your race engineer talks to you over the team radio (lights out, places won and lost, laps, the fastest lap, knocks and the flag), voiced in a made-up tongue with subtitles. Two can race on a split screen, and up to six [together](#playing-together) from their own. |
| `emberwing_sortie.py` | Emberwing Sortie: a scrolling shooter (`procibattle.shooter` and the `shmup` kit). Pick the Interceptor, Striker, Gunship or Delta and fly over the sea, a forest, a city and out into space, with waves made from a seed, guns on the ground and a boss at the end of each: a battleship, a serpent, a fortress and a mothership, whose turrets can be shot off and whose attacks change as they're hurt. Clear a whole wave to get what it carried: weapon power (homing missiles from level three), shields, bombs, speed and lives. Gems and near misses raise the score multiplier. Three levels, a campaign or endless rounds, a save as each stage begins and tables of best scores. The ship flies right on a wide screen and up on a tall one; drag anywhere to move it, or use the mouse, keys or a gamepad. |
| `mothfall.py` | Mothfall: an arcade shooter on `andopy_gui.arcade`. It's moth season: rows of giant glowing moths march down the sky towards the town's lamps, faster the fewer there are. Throw sparks from the lamplighter's lantern, shelter behind the hedges while they last, and catch the great moon moth when it crosses |
| `hailguard.py` | Hailguard: an arcade defence game on `andopy_gui.arcade`. The sky's throwing ice at six cottages. Three bell towers with ten charges each send up thunderclaps that burst it: aim where it's going to be, with the stick, a finger or the mouse. Later storms split and swerve |
| `ropewalk_rumble.py` | Ropewalk Rumble: a side-scrolling beat-'em-up on `andopy_gui.arcade`. The dock gang has the town's bell, and Bess wants it back: through the ropewalk, along the quay, up the market steps and onto the barge. Three-hit combinations, flying kicks, throws and pies in barrels. Everybody in it is one of `procibattle`'s people, drawn from the side |
| `rindfall.py` | Rindfall: a climbing game on `andopy_gui.arcade`. A goat the size of a haycart is at the top of the cheese cellar, kicking the cheeses down. Go up and ring the bell for help: jump the cheeses, or flatten them with the butter paddle, through three different cellars |
| `brolly_brawl.py` | Brolly Brawl: umbrellas over the rooftops, on `andopy_gui.arcade`. Flap to rise, and whoever's higher when two meet pops the other's umbrella. Get to the losers while they're sulking on the roofs, or they're back, and better at it |
| `bookworm_bop.py` | Bookworm Bop: a library at night, on `andopy_gui.arcade`. Bump the shelf from underneath to turn the things eating the books on their backs, then boot them off |
| `paper_squadron.py` | Paper Squadron: a shooter on `andopy_gui.arcade` with folded paper: cranes, frogs and swans that swoop out of formation. A swan's string can take your dart; get it back and you fly two |
| `pier_pressure.py` | Pier Pressure: a fighting game with sprites, on `andopy_gui.arcade` and `andopy_gui.bout`. Seven people settle who's in charge of the seaside, the best of three, from the pier to the lighthouse. Everybody has a special of their own |
| `shardlight.py` | Shardlight: a fighting game with depth, on `andopy_gui.arcade` and `andopy_gui.bout`. Eight fighters of three hundred flat facets each, a camera that goes round them, steps to the side, and an edge to be put over |
| `larkmoor_links.py` | Larkmoor Links: golf and minigolf (`procibattle.golf` and the `golf` kit). Golf is 3, 9 or 18 holes of parkland, links, desert or highland made from a layout number, with wind, slopes, sand, water and trees that all matter to the ball. Pick a club, aim and swing with three presses (or an easy two), then read the arrows on the green to putt. Minigolf has thirteen kinds of hole, among them a windmill, ramps, a castle, bank shots and a sliding block. Up to four play in turns on one screen or [together](#playing-together) from their own: people, or computer players who plan their own shots at three levels. A talking caddie, a map from above, a save before every shot, scorecards and the best rounds. Touch, mouse, keys or a gamepad, on wide and tall screens. |
| `skarnfall.py` | Skarnfall: a futuristic real-time strategy game in two dimensions (`procibattle.warfront`, its `warstory` missions and the `warfront` kit's models turned into sprites that face sixteen ways). Three peoples who play differently: the Compact build by hand and mend, the Skarn grow everything on a spreading mat and come in swarms, and the Lattice's few strong machines come out at any beacon behind shields that recover. Gather ore and gas, build, study, scout through the fog, take the high ground, and win nine missions, battles against one to three of the computer's sides at four levels on fields made fresh each time, or battles with up to three friends, on one side or not. Command card, groups, orders one after another, rally points, little map, alarms, spoken answers, music that follows the fighting, a battle kept when you leave it, and achievements. Touch, keys and mouse or a gamepad |
| `bramblecombe_farm.py` | Bramblecombe Farm: a farm of your own (`procibattle.farmland`, the `farming` kit, and shaders of its own for crops that stand, sway and fall as they're cut). Start with one small field, a meadow and an old tractor: plough, harrow and sow in the right season, cut the crop before it sheds, cart it to the store or the merchant, and make hay for the cows. Buy six more fields and bigger machines, hire a combine for the day, or put hands to work up and down the rows while you do something else. Prices move, neighbours place orders, rain stops the harvest and snow covers it all in winter. The next job worth doing is always on the screen with a marker to it. Up to four can work the one farm together, each on their own device: everybody drives something, the purse is shared, and it's night when all of you want to sleep. Touch, keys and mouse or a gamepad, and it saves every morning. |
| `brinehollow_salvage.py` | Brinehollow Salvage: a small round submarine of your own (`procibattle.fathoms`, the `undersea` and `coast` kits, and shaders of its own for the water, the lamps and weed that sways). Ping the sonar and follow the echoes to eleven wrecks, take what's lying about with the arms, send heavy things up on lift bags and cut strongboxes open. Tie up at a base and get out: walk round it, talk to people, take jobs, sell where it pays best, and buy plating to go deeper, lamps to see there and three more submarines. Photograph twenty-two kinds of animal, go dark when the big octopus stirs, read what a lost survey boat left behind, and find out what's singing in the trench. The next thing worth doing is always on the screen with a marker to it, and the boat will take you there by itself if you like. Touch, keys and mouse or a gamepad, and it saves at every dock. |
| `willowmere_waters.py` | Willowmere Waters: fishing (`procibattle.fishing`, the `fishing` and `coast` kits, and shaders of its own for clear water, reflections and ice). Five waters made from a seed, from a millpond to the end of a pier and a boat offshore, with 14 kinds of fish that keep their own depths, hours and tastes. Hold to cast, watch the float and strike when it goes under, or wind lures at the pace they like; then wind while the fish rests, give line when it runs, and lean the bending rod against it. Sell or release what you catch, buy tackle, bring people what they asked for, fill the journal, enter matches against the clock, and find each water's one great fish. Days, weather, a sounder in boats and on the ice, touch, mouse and gamepad, and it saves as you go. |
| `tansy_vale_railway.py` | Tansy Vale Railway: driving trains (`procibattle.railroad` and the `railway`, `cockpit` and scenery kits). Four lines made from a seed (farmland with its fields and machinery at work, coast, red canyons and snowy fells), each a ring with stations, sidings, a sorting yard, bridges, crossings and tunnels you can drive through. Run stopping trains and expresses to time, fetch wagons from one siding and leave them in another, sort a yard, or go where you like, past signals that keep you clear of the other trains. One lever for power and brake, a reverser, points, coupling, a whistle for crossings and for sheep on the line, and coal to shovel if you'd rather do without a fireman. Ride in the cab, beside the train, at the lineside or above; earn coins for three more engines and their paint, and hand over to an inspector whenever you like. People of all ages wait on the platforms, dressed for the weather (`procibattle.people`). Day, night, rain and snow, touch (upright or on its side), mouse and gamepad, and it saves as you go. |
| `brackmoor_company.py` | Brackmoor Company: combat mechs and power armour (`procibattle.mechwar`, `procibattle.mechfield` and the `mech`, `armour`, `cockpit` and nature kits). Lead a company for hire: take a contract, fit your mech's arms and back within its weight, and walk into a moor, a red canyon, a snowy fell or a field of ash made from a seed. Raid a depot, hold a command post, hunt an ace, see lorries home, or climb down the ladder and go in on foot where the gates are too narrow. Each arm has its own armour and takes its weapon with it, legs can be shot out, guns make heat until the reactor shuts down, trees and buildings fall, and a mech of theirs that can't move can be boarded and kept. Six kinds of mech to own, five suits, hired pilots, salvage, repairs and paint; a cockpit or a view from behind; touch (upright or on its side), mouse and gamepad, and it saves after every job. |
| `harrowfen_banner.py` | Harrowfen Banner: turn-based tactics (`procibattle.tactics` and the fantasy, dungeon and nature kits). Lead a small band up a long road, one battle at a time, over meadows, woods, snowy fells, marshes and crypts made from a seed. High ground, cover and coming from behind all count; people can be shoved off ledges and into water, grass burns, water freezes and carries lightning, barrels go up, and what a blow will do is always shown before you do it. Six kinds of battle: a rout, a standard to hold, captives to free, a seat to seize, siege engines to wreck and a beast to hunt. Seven callings with skills to learn, arms to improve, charms, and strangers to hire at the fire. Walks can be taken back, the danger view shows where they could strike, it can play itself, and it saves in the middle of a battle. Touch (upright or on its side), mouse and keys, or a gamepad. With a friend, there or on the one device, it's band against band on ground that's as good from either end, or side by side with half the band each. |
| `quietfoot_and_daughter.py` | Quietfoot & Daughter: a sneaking game (`procibattle.stealth` and the venue, `security`, character and pet kits). A family firm takes things back for their owners, by night: a pub, a gallery, a depot, a museum, a hotel, a jail and more, ten jobs with a story and as many others as you like. You see where the watch is looking, the dark hides you and so does anything waist-high; creeping is silent, running isn't. Pick locks, crack safes, crawl through vents, hide in lockers, pull the fuse, copy a card, dodge cameras and light beams, and use pennies, smoke, darts, a clockwork mouse or a biscuit for the dog. Being caught takes you back to the last quiet moment; three stars a job, gear to buy, and saves. Touch (upright or on its side), mouse and keys, or a gamepad. |
| `mossmere_leap.py` | Mossmere Leap: a side-scrolling platformer on levels generated from a seed (`procibattle.platformer`). Each level is checked before you play: a planner jumps it with the game's own physics. The journey runs through meadows, caverns, a castle, frozen peaks and dunes, a little harder each stage. There are coins and gems, bonus blocks and bricks to bump from below, springs, ladders, ice, moving platforms, spikes, water and lava, checkpoints, and foes to stomp (not the spiky ones) or dodge (archers shoot). The tiles, parallax backdrops, the hero's and the foes' sprites and the sounds are all generated. Arrows on the left and JUMP on the right (hold to jump higher); *Watch a run* lets the planner play. |
| `lanternhook_inn.py` | Lanternhook Inn: card and board games at an old inn, made with the Game Maker's Cards and board games mode (`andopy_gui.maker.table_play`). Eight tables: draughts, a dice race up the coast road, patience dealt so it can be won, a board game with leaping rabbits, king's table, and three duels with a deck of cards you win and choose yourself. The computer plays at three levels, moves can be taken back, and hints are there if you want them. Your stars, your deck and the table you're at are saved |
| `stonewake_march.py` | Stonewake March: five missions at the controls of a walking machine as tall as a hill, made with the Game Maker's Titans mode (`andopy_gui.maker.titan_war`). Walk the bounds, guard a power station, stamp on bunkers in a canyon, hold a winter road, and meet the enemy's own titan in the mountains. Guns that heat up, missiles, very large feet, a view from behind or from the bridge, and a crew who talk over the intercom. The first mission starts on foot aboard: walk the decks, then take the command chair. |
| `tamarisk_mail.py` | Tamarisk Mail: six trips by boat and by air among the Tamarisk isles, made with the Game Maker's Planes and boats mode (`andopy_gui.maker.voyage_play`). A buoy course in a rigid inflatable, the post by floatplane, a dinghy race, a rescue by helicopter in rough weather, deliveries from strip to strip at dusk, and an air race through the rings. Easy steering that won't stall, an autopilot to take you most of the way, views from outside and from the seat, and a harbour office on the radio. |
| `rookery_lane.py` | Rookery Lane: five farms along the same lane, made with the Game Maker's Farming mode (`andopy_gui.maker.farm_play`). Hay to make while it's dry, ripe corn to get in before it sheds, a herd to build up on its own milk, promises to keep, and one poor field to turn into the whole lane. Tractors, combines and balers to drive, or hands to hire for them, with up to three stars by the days each farm took. Edit it with the Game Maker |
| `cuttlewick_sound.py` | Cuttlewick Sound: five dives in a small round submarine, made with the Game Maker's Submarine mode (`andopy_gui.maker.dive_play`). The lost post to find in three old wrecks, animals to photograph, odd jobs for the bases, a brass band's trumpets with a big octopus sitting on them, and a fortune to make, with up to three stars by the minutes each dive took. Edit it with the Game Maker |
| `pennywort_waters.py` | Pennywort Waters: seven outings with a rod and a great-uncle, made with the Game Maker's Fishing mode (`andopy_gui.maker.fishing_play`). A first pond, a very old koi called the Duchess who's only about before eleven, a brook with four sorts of trouble in it, the match at the fete, a hole in the ice, suppers to be caught at the pier, and a rod to save up for, with up to three stars by the minutes each took (or your place in the match). Edit it with the Game Maker |
| `marlwick_line.py` | The Marlwick Line: seven runs with a train to drive, made with the Game Maker's Railway mode (`andopy_gui.maker.railway_play`). The first stopping train of the day, the milk to fetch from the dairy, a yard to put in order, a wet day with no fireman, the boat train, coal down from the snow, and the last train home, with up to three stars for how well each was driven, and a station cat. Edit it with the Game Maker |
| `lost_property.py` | Lost Property: seven nights with the clerk of a lost property office, made with the Game Maker's Stealth mode (`andopy_gui.maker.stealth_play`). A darts cup that was only lent, a violin behind one of many doors, a hymn book in a safe, a tortoise with a dog on his door, a gallery where nobody may see you, a gentleman to bring out of a lock-up, and the auction rooms, with up to three stars for getting out, for nobody ever knowing, and for the little things found on the way. Edit it with the Game Maker |
| `wintergate.py` | Wintergate: six battles for a mining town in the ice, made with the Game Maker's Strategy mode (`andopy_gui.maker.strategy_play`). Build a base, dig ore and raise an army; see a crawler full of medicine up a hand-drawn ice road; last out a very long night; gather faster than the neighbours; put out three humming machines; and fight for the town's gate, alone or with a friend. Up to three stars for winning, for being quick, and for losing few |
| `tallow_reach.py` | Tallow Reach: six voyages in a space simulation, made with the Game Maker's Space simulation mode (`andopy_gui.maker.cosmos_play`). Light the lamps of three systems in a galaxy laid out by hand; make a home on one world and never leave it; take what jobs there are; fight some machines who look after a graveyard; or have sixteen systems to do as you like in. Planets are as big as planets by the time you land. Up to three stars for the minutes each took. Up to four can be in the same galaxy [together](#playing-together), or race for its goal |
| `feathermoor.py` | Feathermoor: a fairground at dusk where everything comes to you, a playground for taking things from afar (`andopy_gui.afar`). Five small jobs, and all of them can be done from the spot where you begin, sitting down if you like. In a headset, or with a look and one button |
| `thrumble_bells.py` | Thrumble Bells, for a VR headset: seven cliffs of little cubes to climb with your own hands, made with the Game Maker's Climbing mode (`andopy_gui.maker.climb_play`). Squeeze a grip where there's an edge, and pull. A granite doorstep, a limestone larder with crystals in it, sandstone stairs, basalt organ pipes, a way across and back laid out by hand, a tooth of ice, and the big one. There are ledges to rest on, small edges that tire your hands, and a bell to ring at the top of each. Up to three stars, for the bell, the time and the crystals. Run it with `andopy run --vr thrumble_bells.py`; on a flat screen there's only the view |
| `underhum.py` | Underhum: rooms that have no end, seen from your own eyes, on a screen or in a VR headset, made with the Game Maker's Backrooms mode (`andopy_gui.maker.backrooms_play`). Yellow rooms that hum, a wet garage, pipe tunnels, brick corridors, an empty office and a hotel that's all corridor: find the way on from each, and out of the last. Everything shifts every few hours by the clock, whether you play or not, unless a reality anchor holds it. Something lives on every level, and hears you sooner than it sees you. If you're lucky there's a way into the poolrooms, or the playrooms, and their slide lets you out in the hub's fun hall. There's a street, too, and all three have an arch to the hub. In a headset (`andopy run --vr underhum.py`) doors, wheels, ladders, the torch and swimming are all done by hand. `ANDOPY_START=funrooms` comes in by the playrooms, `ANDOPY_START=poolrooms` by the poolrooms |
| `your_home.py` | Your home: a house of your own on a street that has no end, to walk about in and to build by hand or with a mouse (`andopy_gui.homes`). See [Your home](#your-home) |
| `kettleford_watch.py` | The Kettleford Watch: six turn-based battles for a village watch, made with the Game Maker's Tactics mode (`andopy_gui.maker.tactics_play`). A ford laid out by hand, a rescue in the woods, a mill to hold until help comes, siege engines in the snow, a crypt, and the Toll-King in his own hall. Up to three stars a battle; between them the band learns, rests, buys and hires. The game is a maker project, saved to `games/kettleford_watch` to open in the Game Maker |
| `parlour.py` | Lamplight Parlour: seven table games on generated art (`procibattle.cards`, `puzzles` and `boardgames`). *Patience* is Klondike with a deck drawn from scratch, with portraits on the court cards; drag cards or tap one to send it where it can go, with undo, a hint and auto-play. *Gem Swap* is match-3 with cascades, a target score and a move limit. *Sudoku* always has one answer, in three difficulties. *Jigsaw* cuts a painted landscape into 12 to 35 pieces that snap home. *Draughts*, *Reversi* and *Four in a Row* are played against the computer at three strengths, or against somebody else at the same screen. With friends in a room (see [Playing together](#playing-together)), play the board games against each other or do a sudoku or jigsaw together. |
| `lanternwick_tales.py` | Lanternwick Tales: a short story game made fresh from a seed each time (`procibattle.story`). A tale is a chain of quests: a theft, a cult, a missing heir or a feud between two houses. Each has its own people, places, villain and followers, and a choice partway through that sends it to one of two or three endings. Talk to people in a dialogue box: their offers, news, bribes, skill checks and choices come from generated dialogue trees. Travel between the town, the wilds, a hideout and a lair to fight, search and bring things home, while a journal keeps track. Before a fight you can raise a ward (W): a hex bubble by your health bar that takes the blows until it breaks or fades, then rests a while. Everyone speaks a made-up language of the tale's own, in a voice that suits them (`procibattle.voices`). Pick a calling (sellsword, silver tongue or wanderer) and a kind of tale. |
| `saltreach_isles.py` | Saltreach Isles: island-hopping deliveries on a sea generated from a seed (`procibattle.craft` and the `aircraft` and `boats` kits). Five islands, each with palms, a jetty and a helipad, round a lagoon with a lighthouse. Fly a floatplane or a helicopter, or take a rigid inflatable, a sailing catamaran or a hydrofoil. Carry loads from island to island: tie up at the jetty's end, set the helicopter down on the pad, or land the floatplane on the water nearby. Planes need speed to take off, bank to turn and stall when slow; helicopters lift on the collective; boats ride the waves, the catamaran sails by the wind and the hydrofoil rises onto its foils. Pick calm, breezy or squally weather. Fishing boats, a tug, a yacht and a mail plane go about their own business. AUTO flies or steers you toward the next island. The left thumb is the stick, UP and DOWN on the right are the throttle, and the arrows are the pedals; VIEW ends up in the craft's own cockpit, its instruments working. Control gives out the loads, harbours call you in, the other craft chatter, and Control answers your take-offs, landings, stalls and maydays over the radio, voiced in a made-up tongue with subtitles. |
| `cinderhill_vigil.py` | Cinderhill Vigil: a first-person pixel-art game drawn with texel splatting (`andopy_texel`, see below). Dusk on a hill generated from a seed, with a ruined ring of columns on the summit, woods and boulders on the slopes and six old beacons. Stand by a beacon to kindle it: its fire lights the hill around it and keeps the gloamwisps away, which come up the slopes faster the more beacons burn. FLARE scatters the wisps around you, then has to recover. WARD (R, or the middle button) raises a hex bubble round you: a wisp that reaches it breaks on it instead of taking an ember, until the ward gives way. Three touches put out your embers; six beacons bring the dawn, the sky and the light turning to morning. The menu sets the pixel size, outlines, the eye probe and blocky or smooth wisps. Gentle, Normal and Fierce set how fast and how often the wisps come. |

`tests/games/test_games.py` runs the games offscreen on Mesa with scripted touches and keys (through `tests/games/harness.py`) and checks the procgen layer. It and `tests/maker/test_maker.py` take test names, or `--part 2/4` for the second of four even parts (`tests/parts.py`): pull requests run the parts side by side. `tools/sync_procibattle.py /path/to/procibattle` updates the bundled copy (`app/src/main/python/procibattle/VERSION` names the commit).

### Texel splatting

`andopy_texel` draws 3D scenes as pixel art whose pixels stay put: turning the camera never makes them crawl and walking only changes them when you cross into another grid cell, where the new view crossfades in. It is Dylan Ebert's texel splatting ("Texel Splatting: Perspective-Stable 3D Pixel Art", arXiv 2603.14587; [reference implementation](https://github.com/dylanebert/texel-splatting), MIT licensed), on OpenGL ES 3 without compute shaders. A `Scene` of procgen models and lights is captured into a small cube probe from the middle of the camera's grid cell; each texel is lit there (sun with a shadow map, ambient, up to 8 point lights, glowing materials), outlined where objects end or faces crease, and posterized in OKLab lightness bands; then every texel is drawn as a little world-space square. A second, smaller probe at the eye fills what the grid probe can't see. Native code (`andopy_texel.c`, in the voxel library) builds the squares from the probe's depth, normals and object ids, and holds a BVH for ray casts (ground, walls, line of sight). Moving things are actors drawn on top, posterized the same way, smooth or blocky. Lighting changes go into the probes by themselves.

```python
import andopy_texel as tx
from andopy_gui import gl, procgen, scene

view = gl.window("Texels")
cam = scene.Camera(position=(0, 1.6, 8), target=(0, 1, 0), fov=70, near=0.05, far=80)
world = {}

def draw(f):
    if not world:
        s = tx.Scene()
        s.add_ground(60, (0.35, 0.42, 0.28), rough=0.1)
        s.add(procgen.Static(procgen.build("desert/ruin", "column", seed=1)), scene.translate(3, 0, 0))
        s.add(procgen.Static(procgen.build("dungeon/prop", "brazier", seed=1)))
        s.lights.points = [((0, 1.2, 0), (1.6, 0.8, 0.3), 7.0)]
        world["tx"] = tx.Splatter(s, size=128)
    world["tx"].render(cam, f)               # the sky and the splats; then actors:
    r = world["tx"].actor_renderer()          # or: with world["tx"].pixelated(cam, f, 3) as r:
    ...

gl.run(view, draw)
```

A game that already draws with procgen can take the look with `tx.Look`: add the still world once, then each frame `r = look.frame(cam, f, lights, steady=torches, lamp=(colour, range))` draws the splats and returns the actor renderer for what moves (`look.pixelated()` for blocky actors, `look.decals(d)` keeps floor marks in the probes, `backdrop=sky.draw` puts the game's own sky behind them). Crypt Crawler, Ashen Spiral and Thornbury offer it from their menus.

Games where everything moves (space simulations made in Game Maker) have the same look another way: `andopy_gui.maker.texel_screen` draws the picture once, as ever, and works out for each pixel of the screen which texel's square would be seen there, of 96 to 640 along a side, round a point that keeps still on the ground, the ship or the stars. It's off until it's picked under Look in the game's options.

`tests/texel/test_texel.py` checks the native half against numpy (face table, posterizing, quads from synthetic probes, BVH rays); `cinderhill_vigil.py` is a whole game on it.

### Models from other programs

A `.glb`, `.gltf`, `.fbx` or `.obj` model isn't loaded as it is: it's made into a short Python program that builds it, which you can read and change like the rest of your game.

```sh
andopy import robot.glb --height 1.8 --show     # writes robot.py, says how near it came, and shows it
andopy run robot.py                             # looks at it again, after you've changed it
```

```python
from andopy_gui import bringin
robot = bringin.rig("robot.glb")                # makes robot.py the first time, then uses that
```

Boxes, cylinders, turned shapes, balls and prisms are recognised and written as such, with their sizes, places and colours to change; things there many times over are written as loops. Moulded shapes, such as a sculpted face, have no simple description and stay as packed points in the same file. Colours, pictures, joints, soft skins that bend with their bones, and clips come along. Left out: face morphs, clips that change a part's size, glow pictures and see-through blending. For `.fbx`, open the file in Blender and export it as `.glb`. Check that a model's licence lets you use it: turning it into code doesn't change whose it is.

### Game maker

`game_maker.py` (on a PC, `andopy maker`) is a game maker built on the same layers, with Python as its scripting language. New to it? "Make your first game" on its first screen goes with you from an empty game to one you can play, a step at a time: it outlines what to press, notices when you've done it, and does it for you if you'd rather. ("Show me how", on the Game tab, does the same for any game.) A game is a folder holding `game.json` and its scripts. `game.json` sets how the game plays (first person, third person, or commander: top-down, giving orders to units), the player, and a list of levels. Each level comes from a generator: a dungeon, castle, tomb or pyramid, a medieval, modern or cyber building, a mall, school, hospital, tavern, church, office lobby, laboratory, museum, prison, warehouse, ship, spaceship, orbital habitat or a titan's decks, an RTS arena, a region, a planet landing site, or a voxel world of blocks. First- and third-person games can also take a texel splatting look (3D pixel art, with outlines and chunky or fine pixels, and optionally blocky creatures) from the Game tab. You pick its seed and settings, and choose whether foes, loot, keys and locked doors are placed for you. You can also place things by hand, keep them where you want them with an anchor (the start, the far end, a spot in the level), and give them behaviour in Python:

```python
from andopy_gui import maker

class Shrine(maker.Prop):              # a thing whose script is "crypt.py:Shrine"
    def use(self, by):                 # the player pressed USE beside it
        self.game.give(heal=50)
        self.say("You feel better.")

def on_start(game):                    # also on_level(game, level), on_update(game, dt), on_won(game)
    game.say("Find the way down.")
```

Models made in other programs can be used too: put a `.glb`, `.gltf`, `.fbx` or `.obj` file in the game's `models` folder and choose "Bring in a model" in any list of models. It's turned into Python that builds it (see [Models from other programs](#models-from-other-programs)).

Things you can place:

- **Scenery** (`prop`)
- **Foes** (`enemy`): they wake up, chase you along the floor and attack.
- **People** (`npc`): fixed lines, or a generated character with a dialogue tree and a shop.
- **Pickups**: gold, health, keys and items.
- **Chests**, which can be locked.
- **Exits**, to the next level or a named one.
- **Lights**
- For commander games, **bases** that train units or send waves, and **units**.

First- and third-person players can have a **ward**, a shield spell (the Game tab's *Ward* box sets its
strength, how long it lasts and its cooldown). G, the middle mouse button or the WARD button casts it; it
soaks blows until it breaks or fades, glowing blue and flaring where it's struck. The crypt and village
presets have one. Space games give every ship a shield that lights up as a blue hex oval where shots land.

Scripts reach the game through `game`: `say`, `dialogue`, `give`, `spawn`, `spawn_unit`, `play` (sounds), `effect`, `exit_to`, `win`, `lose`, `flags` (kept across levels), `player`, `entities` and the level's floor (`game.level.floor`, `path`, `anchor`).

The editor has panels for the game, the levels, the things in them and the scripts, beside a 3D view of the level:
- Drag to look around and pinch to zoom.
- Tap a thing to select it, and drag it to move it along the floor. Tick *Keep height when dragging* (Things tab) to stop a drag lifting it onto a table top or dropping it off a ledge.
- A level rebuilds itself a moment after you change its generator.
- **Undo** and **Redo** (Ctrl+Z, and Ctrl+Y or Ctrl+Shift+Z) step through the last 200 changes to the game, a whole drag at a time; Ctrl+S saves. Script text isn't part of it.
- **Play** runs the game right there and **Stop** comes back.
- **Export** writes a standalone game (`main.py` plus `game.json` and the scripts). It runs in Andopy, or on a PC with `andopy play FOLDER`. Export can also write every level as glTF, or for Godot, Unity or the web, through `procibattle.levelpack`.

Players' games are **saved**: every 30 seconds, on entering a level and on leaving, and the title screen then offers *Continue* beside *New game*. A save keeps the player, foes, chests, drops, doors, quests, flags, the factory, dug blocks, units, or the space game's ships and markets. Dying starts the level again; winning clears the save. Plays inside the editor aren't saved, and *Players' games are saved* in the Game tab (`"saves"` in `game.json`) turns it off. `game.flags` is saved for you; a script with more to keep adds two functions:

```python
def on_save(game):
    return {"count": COUNT[0]}         # plain data: numbers, text, lists, dicts, numpy arrays

def on_load(game, data):
    COUNT[0] = data["count"]
```

Any game can use the same saves through `andopy_gui.saves`: `slot = saves.Slot("mygame")`, then `slot.write(data, "Level 3")`, `slot.read()` and `saves.menu(slot)` for the Continue and New game buttons. Each write keeps the one before as a backup, in the workspace's `saves/` folder (`ANDOPY_SAVES` moves it). `saves.pack(world, "mygame.rules")` turns a whole web of objects into data that a slot can hold, and `saves.unpack` puts it back together. The example games you'd leave half-way keep your place like this: Galactic Dominion's war, a run in Crypt Crawler or the Ashen Spiral, Thornbury, Blockhaven, a journey in Mossmere Leap, a tale in Lanternwick and more.

`andopy_gui.pausing` gives any game a pause: P, Esc, a gamepad's Start or the II button stop it, and its window has Resume, how to play, the controls, achievements and a way out:

```python
from andopy_gui import pausing

pause = pausing.Pause(ctl, how="Left thumb moves, right thumb looks.", leave="Leave the crypt")
...
ctl.update(playing=playing and not pause.on)
if playing and not pause.step():       # each frame: whether it's paused
    step(dt)
...
if playing and pause.window(f) == "leave":     # in the ImGui frame: the II button, or the window
    back_to_the_menu()
```

Game maker games have it when they run on their own; in the editor, Esc stops the game.

The editor opens with these presets:

| Preset | |
|---|---|
| Crypt Crawler | First person: a crypt, a flooded cave and a sunken tomb, with a healing shrine scripted in `crypt.py`; fantasy loot weapons lie by the start and in the cave, and drop from foes and chests |
| Village Quest | Third person: a generated valley village; the captain's wolf quest (scripted in `village.py`), a merchant with a shop, a smith selling loot weapons, and a crypt that opens once you're paid (with a rare blade as part of the reward) |
| First Contact | Third person: land by a village of an alien race, built their way (`region/alien`); its elder, trader and folk are their species, the beasts of their world stalk the fields, and the elder's quest (`contact.py`) sends your shuttle up to a derelict station. The trader talks like one of the race and sells their goods and weapons of their era. Change the level's race, era or world and the village and its people follow |
| Skirmish | Commander: train riflemen and tanks at your HQ and destroy the enemy's in a generated bunker, while `skirmish.py` sends reinforcements |
| Whiteout | Third person: land on an ice moon in a blizzard. Deep snow slows you, black ice makes you slide, and the cold drains your warmth; go from heater to heater to the relay beacon (`whiteout.py`), then clear the thaw line |
| Hollowfield Farm | Third person: a farm to run. Sow, water and harvest the fields, feed and milk the cow, shear the sheep, collect the eggs, mill and bake, and sell it all to the farmer and the herder to pay the rent |
| Copperdeep | Third person: an old mine with rocks scattered through it. Mine copper and coal, smelt them into bars at the smelter, and fill the guild's order; a miner and a smith trade with you, and things lurk in the dark |
| Brasswick Works | Third person: a copper works half built. A drill on the copper vein feeds a belt to a furnace and a crate, but the coal drill isn't linked: build belt to the furnace, then more drills, belts and furnaces to make the foundry's order of bars. An ore cart shuttles from a far drill to the furnace; ride it |
| Greyvein Claim | Third person: a claim in a world of blocks. Dig and mine the blocks themselves; copper, coal and tin seams crop out near the start: build drills on them and belt the ore and coal to a furnace for the assay office's bars |
| Bramblereach | 2D RPG (top-down; switch it to isometric in the Game tab): a generated land of towns and dungeons. Old Wenna in Ashwell lost her flock to a wolf pack on the moor road; beat the pack and she rewards you (`bramble.py`). A healer sells potions, and a signpost and a chest are on the way. Beat the dungeons' bosses to win |
| Hollowstar Run | Space: eight star systems on jump lanes. Mine asteroids and sell the ore, fight raiders for credits and blueprints, and refit the Tern or trade her in at a shipyard. The raiders' flagship waits in the furthest system; destroy it to win. `hollowstar.py` pays a bounty for your first three raiders |
| Farhaul Traders | Space trading: three systems, six worlds and four belt outposts with markets and mission boards. Haul goods, sealed cargo and parcels, hunt bounties, buy a battleboat and a superfreighter (a mobile base with a bay, drones and walkable decks), or raid the traders and fence the loot at a pirate haven while the police hunt you. Make 150000 credits to win |
| Starling Gate | Tower defence: four maps, one drawn by hand and three from seeds, each allowing more towers than the last. The first map's waves are set by hand. `starling.py` has old Hesper explain each new kind of creep the first time it comes, and pays a bounty for bosses |
| Larkspur Cup | Racing: a season of four rounds against the same rivals: karts, streets at dusk, a dirt rally in the rain and a grand circuit laid out by hand. An engineer talks on the radio, and `larkspur.py` counts clean laps |
| Thistledown Trail | Platformer: five levels from a meadow to a keep, the first laid out by hand to teach running, jumping, bonus blocks, foes and springs. `thistledown.py` gives a heart back for every 25 coins |
| Lanternhook Inn | Cards and board games: eight tables of all four kinds, with a track laid out by hand, a board game of its own and 24 cards. `lanternhook.py` is the innkeeper's remarks, and a card's own effect |
| Stonewake March | Titans: five missions, one for each kind of goal and a rival titan to finish, with four titans to drive. The first starts aboard, on the bridge. `stonewake.py` keeps the crew's count |
| Tamarisk Mail | Planes and boats: six trips in six craft, with every goal: courses with and without rivals, deliveries by water and from strips, and a rescue. `tamarisk.py` is the postmistress's remarks |
| Rookery Lane | Farming: five farms, with every goal: selling hay and wheat, a herd, promises kept, and fields to buy; on fields laid out by hand and on the usual seven, with the shop open and shut. `rookery.py` is the neighbour, and the rooks |
| Cuttlewick Sound | Submarines: five dives, with every goal: letters, photographs, jobs, a wreck to empty and coins to make; in seas laid out by hand and as they come, with the shop open and shut. `cuttlewick.py` is Aunt Dot on the tender, and her teapots |
| Pennywort Waters | Fishing: seven outings on all five sorts of water, with nearly every goal: so many fish, a great one, kinds, a match, kilograms, suppers and coins; one pond laid out by hand, the rest as they come, with their own fish. `pennywort.py` is Great-uncle Wick, who has always caught a bigger one |
| The Marlwick Line | Railway: seven runs with four engines, on a line laid out by hand and three others: stopping trains, goods to fetch and leave, a yard to sort, and your own coal to shovel in the rain. `marlwick.py` is Buffer, the station cat, who has views on how you stop |
| Lost Property | Stealth: seven jobs in as many buildings, with everything to do there is: things to take, safes, papers to copy, somebody to bring out, a job lost by being seen, and one against the clock. `lostproperty.py` is the office's ledger, where whatever comes home is written down |
| Wintergate | Strategy: six battles with every goal there is, a map drawn by hand, troops that come in the night, changed units with names of their own, and a last battle for two. `radio.py` is the town's radio operator |
| Tallow Reach | Space simulation: six voyages, with a galaxy laid out by hand and one made from a number, two stories told step by step (one all in the air, one all on foot), jobs, a war, one with no end to it, and peoples with names of their own. `radio.py` is Aunt Tansy, on the radio |
| Thrumble Bells | Climbing, in a VR headset: seven cliffs in five kinds of rock, one of them laid out by hand, one with something to find first and one with only so many falls. `thrumble.py` is Old Fennick, who calls up from his bench |
| Underhum | Backrooms: four wanders: all six levels in turn, the yellow rooms alone, five lost things to find, and a quarter of an hour to last in the office with an anchor to begin with. `underhum.py` is a loudspeaker, with notices for people who left years ago |
| The Kettleford Watch | Tactics: six battles, one for each kind, two of them laid out by hand, with two heroes who join on the way. `kettleford.py` brings a wolf, and then the miller, into the middle of a fight |
| Lowlight Deep | Third person: a research base on the sea floor (`walkable/seabase`) with its power out. Reset three breakers, meet the crew, and take the submarine to a colony that has stopped answering. Outside the glass is the sea: coral, weed, vents and shoals of fish (`andopy_gui.maker.seafloor`) |

**Region levels** are a town with the country round it, in twelve settings: medieval, western, modern, cyber, norse, classical, eastern, bazaar, steampunk, gothic, wasteland and jungle. *Variant* picks the ground (temperate, arctic, desert, swamp, jungle...); *(default)* is the one that suits the setting. Each has foes, loot weapons and weather to match: wolves and trolls round a norse village, scorpions and gunmen in the wasteland.

Outdoor levels have a **climate** (`andopy_gui.maker.climate`). The air temperature comes from the level: a planet landing site's biome, a region's style, or the weather. In the cold, snow piles up and packs down, still water freezes, and rain freezes to black ice, all worked out in native code by `andopy_surface`. Deep snow slows the player, foes and units, and ice makes them slide. When it warms up, the melting snow leaves puddles that run into hollows and dry in the sun (and freeze into black ice again if it turns cold). Frozen ponds, rivers and shores can be walked across once the ice is thick enough; thin ice cracks and drops the player into icy water to swim for the shore. Foes and units find their way across frozen water too, and back around it once it thaws; thin ice gives way under them as well, sooner under big ones, and the icy water hurts them. Block worlds freeze too: below zero their lakes and rivers turn to ice blocks that foes crack through, and that give way under a player who stands still on them. The player's warmth drains there as well, and comes back under a roof or by a torch. Below freezing, and in great heat, the player's warmth drains (faster in a blizzard, which also whites out the view). It comes back under a roof, by fires and warm lights, or in a spacesuit's margin on other worlds. At zero it costs health.

Every game has **loot weapons** (`procibattle.gear`), unless its `loot` setting turns them off. They
work like a looter-shooter's, in every era: bows and atlatls, crossbows and blunderbusses, revolvers,
rifles, smart guns and plasma cannons. Each has a rarity from common to legendary, and numbers that do
what they say. Foes drop them, chests hold them and traders sell them. They come with elements (fire,
acid, cryo, shock, void), and legendaries add effects (vampire, split, endless, homing, frenzy, nova).
FIRE shoots, R reloads, and B opens the bag to compare, equip or drop. Hovering a weapon shows its
card.

Games can have **work** in them too (`andopy_gui.maker.activities`, built on `procibattle.work`). Rocks and ore veins are mined stroke by stroke with a pickaxe; they crack, break into ore and come back later. Herb patches are picked. Fields are sown, watered (or rained on) and harvested; crops grow only while the soil is wet and wilt if it stays dry. Farm animals roam and graze; once fed they give milk, wool or eggs. Stations (smelter, anvil, mill, oven, churn, apothecary's bench and more) turn what you carry into bars, flour, bread, potions and tools. Traders buy and sell by profession. Each kind of work trains a skill (mining, smithing, farming, husbandry, herbalism, healing) from level 1 to 30, and higher levels open harder rocks, crops and animals. In third person your character mines, hoes, waters and milks with clips of its own. A level can scatter rocks and herbs over itself, and its goal can be a work goal: earn so much gold, have so many bars, reach a skill level.

Games can be **factories** too (`andopy_gui.maker.factory`, built on `procibattle.factory`). Each level has a grid of 1 m tiles for belts and machines: drills that stand on rocks and mine them, furnaces that smelt ore and coal into bars, assemblers that make a recipe of the workbench, anvil, mill or oven, crates that store what reaches them, hoppers to feed things in by hand, and splitters. Belts carry items forward, turn corners and carry the player too. Machines can be placed in the editor (`machine` and `belt` things), and with the game's *Factory* setting on, players build them: G is builder mode, where a ghost shows where the piece goes, FIRE places it (hold it while walking to lay belt), T turns it and X takes it up again. Pieces cost stone and copper bars from the pack. USE on a machine shows what it holds and does. Rails carry carts: a cart runs to the end of its line, loads what belts and drills hand onto it there, and unloads into the machines beside the other end, shuttling by itself; climb in (USE) for a ride. The belts are stepped in native code (`andopy_belts`, in the voxel library), item for item as in Python and several times faster. A work goal can ask for so many things made by machines.

Factory levels have a **2D view** as well (`andopy_gui.maker.map2d`): M, or the 2D map button, shows the level from above as sprites rendered from the same models by `procibattle.sprites2d` (belts and what they carry, rails and carts, machines lit or idle, rocks as they're mined, herbs, crops, animals and stations), drawn in the background the first time and cached. Walk with the stick or tap where to go; tap a tile to build there, a piece to take it up, a machine to open it from anywhere; drag to pan and pinch to zoom. `"factory": {"view": "2d"}` starts a game's levels on the map (the editor's Settings has it). Your own 2D games can use the sheets through `procgen.Sheets2D`, as `factory_2d.py` does. The editor has a **2D map** button too: the level from above with the same sprites, where you tap a thing to pick it, drag it to move it (factory pieces snap to tiles), pan and zoom.

Games can have **buildings of your own** in their levels (`andopy_gui.maker.building_edit`, over `procibattle.joinery`). The editor's *Buildings* tab opens a workbench with the tools [your home](#your-home) is built with: walls, floors, doors, windows, roofs, stairs and columns, boxes, balls, rings and the like, things cut out of others, colours and materials, and every model of the kitbash kit. Draw a wall with the mouse or a finger; the right button, or two fingers, look about. *From your home...* brings in a house you've built in there. *Put it in this level* stands it on the ground, where it's dragged about like anything else. It's a part of the level from then on: people walk in through its doors, which open for them, over its floors and up its stairs, and it's in what's exported. Each one is a short Python program in the game's `models` folder, a line for each thing, to change by hand if you like. (They stand in 3D levels; block worlds have blocks.)

Games can have **ships** too (`andopy_gui.maker.ships`). The editor's *Ships* tab holds the game's ship designs: add a stock ship of any class, standard or voxel, and open it in the ship designer to fit parts, restyle it or place voxels. You choose which ship the player starts with and what refits allow: the era, the best part tier, and either every part or the families the player starts with. A *shipyard* thing (USE) refits the player's ship in the same designer under game rules. Only parts the player has unlocked can be fitted, the work is paid in gold, and old parts sell back at 60%. Shipyards also sell the game's other designs, taking the old ship in part exchange. A pickup can be a part's blueprint, which unlocks it. Scripts get `on_refit` and `on_ship`, and `game.ships` has the player's ship.

A game can also be a **2D role-playing game** (play mode *2D RPG*, `andopy_gui.maker.rpg2d`, on `andopy_gui.jrpg2d` as in the example games). Its world is generated by `procibattle.jrpg`: an overworld, towns whose doors open on an inn, shops, a smith and a chapel, villagers with talk, wares and quests, and dungeons floor by floor down to a boss. Fights are turn based (`procibattle.battle`). The editor's tabs change for it. **Game** sets the view (top-down or isometric), the party (up to four heroes), their level, gold and bag, the first words, and the goal: beat every boss, set a flag, or none. **World** sets the seed, the land (temperate, highlands, river, islands, desert, arctic), the number of towns, dungeons and floors, and the size and how often monsters jump out. It also lists the maps. **Places** puts things on a map by hand: people who say their lines in turn, sell things, give gifts once and set flags; chests; signs; and fights that set a flag when won. The map on the right is drawn as the game draws it: tap *+ person* and then the map, tap a thing to pick it, drag it to move it, drag the map to pan, pinch to zoom. *Play here* starts on the map shown. Scripts get hooks: `on_start`, `on_map`, `on_update`, `on_talk`, `on_use`, `on_battle` and `on_won`, each passed the game.

A game can also be a **space game** (play mode *Space*, `andopy_gui.maker.space_play`; the format is `andopy_gui.maker.space`). The player flies a ship from the *Ships* tab through a galaxy generated by procibattle's galaxy and space kit: star systems joined by jump lanes, each with a star and its worlds, stations, a gate for each lane and asteroid belts. Flight is flat, like a ship at sea. The stick or A/D turns, W/S sets the throttle, FIRE fires every gun (fixed guns ahead, turrets at the target), USE docks at a station or jumps through a gate, and CRUISE goes fast when no pirates are near. Broken asteroids give ore for the cargo hold. Pirates lie in wait, and get more and tougher the more jumps a system is from the start; a kill pays credits and may drop a part's blueprint. Docked, a station repairs the hull and buys ore (mining stations pay more). Shipyards refit the ship in the ship designer and sell the game's other designs, research stations sell blueprints, and derelicts can be salvaged once. A lost ship comes back at the last station it docked at. The editor's tabs change for it. **Game** sets the starting credits, how many and how tough the pirates are, their ships' style, the ore price, the first words and the goal: destroy the pirate flagship in the furthest system, reach a sum of credits, or none. **Galaxy** sets the seed, the shape (spiral, barred, elliptical, ring, irregular or cluster) and the number of systems, and lists them with their stations, gates and pirates. The view shows the galaxy map, or a system from above: tap a system to pick it, and *Play here* starts there. Scripts get hooks: `on_start`, `on_system`, `on_update`, `on_dock`, `on_kill` and `on_won`, as well as `on_refit` and `on_ship`.

A game can also be a **tower defence game** (play mode *Tower defence*, `andopy_gui.maker.tower_play`; the rules, without a window, are `andopy_gui.maker.tower`). The *Maps* tab lists its maps: each has its ground (meadow, desert, frost or volcano), size, gold, lives, toughness, sky, weather and what may be built on it. A map and its waves are made from a seed, or by hand: beside the panel the map is shown from above, and the *Path* brush draws the creeps' way cell by cell while the others lay pads, rocks, trees and water; *Set the waves by hand* lists each wave's creeps, how far apart they come and how tough they are. *Play here* starts on the chosen map.

A **racing game** (play mode *Racing*, `andopy_gui.maker.racing_play`; rules in `andopy_gui.maker.racing`) is a list of tracks, raced with the same rivals all season for points. Each has a style (grand circuit, street, oval, kart track or dirt rally), laps, rivals and their pace, a class of car, sky and weather: rain and snow take grip away from everyone. A track comes from its seed; to lay it out by hand, drag its corners on the map in the *Tracks* tab, set a corner's radius, add corners or take them out. A layout that can't be raced on (a corner too tight, two stretches too close) isn't kept, and the editor says why.

A **platformer** (play mode *Platformer*, `andopy_gui.maker.platformer_play`; rules in `andopy_gui.maker.platformer`) is a list of side-scrolling levels in five looks: meadow, cavern, castle, frost and desert. A level comes from its seed, always with a way to the goal, or is painted by hand in the *Levels* tab: ground, blocks, bricks, bonus blocks, ledges, ladders, ice, spikes and water, with coins, gems, checkpoints, springs, moving platforms and five kinds of foe. A moment after each change the editor tries the level and draws a way to the goal, or says it can't be reached.

A game of **cards and board games** (play mode *Cards and board games*, `andopy_gui.maker.table_play`; rules in `andopy_gui.maker.table`) is a list of tables of four kinds:

- a *board game*: chess, draughts, reversi, four in a row and six more to start from. Paint on one in the *Tables* tab and it's your own: the board's size and holes, where pieces start, what each looks like and how it moves, and what wins
- a *race along a track* with dice, for two to four: laid out from a seed or a cell at a time, with spaces that send you on, back or home, and cards to draw
- *patience*: klondike, free cells, spider, yukon, golf and forty thieves, or how you'd have the piles, the stock and the free spaces. The editor can look for a deal that's known to come out
- a *card duel* with cards you make up: creatures, spells and relics with a cost, words such as guard and swift, and effects as they're played, attack or die. Say how many of each are in either deck and which are the prize; players can choose their own deck from the cards they've won

Play against the computer (easy, steady or sharp), or take turns with a friend at boards and tracks. The rules are procibattle's `tablegames`, `patience` and `cardduel`, which play without a window.

A **titan game** (play mode *Titans*, `andopy_gui.maker.titan_war`; rules in `andopy_gui.maker.titan`) is a list of missions in one of procibattle's six giant walking machines: beat every wave, defend a place, walk to every mark, or destroy every bunker. Choose the ground (hills, plains, mountains, canyon, dunes, tundra or swamp), what comes in each wave, how tough they are, and whether the mission starts on foot on the titan's own bridge. In the *Missions* tab the ground is shown from above: drag the titan, the marks or the place it guards.

A game of **planes and boats** (play mode *Planes and boats*, `andopy_gui.maker.voyage_play`; rules in `andopy_gui.maker.voyage`) is a list of trips among islands made from a seed, in any of 33 craft, from a kayak and a junk to a floatplane, a helicopter and an airliner. A trip delivers loads from island to island, follows a course of rings or buoys (against up to five rivals), or rescues people adrift. The sea runs from glassy to very rough, and the wind matters: it fills sails, and drifts planes. In the *Trips* tab the islands are shown from above: drag them or the course's gates, set a ring's height, add gates and take them out.

A **tactics game** (play mode *Tactics*, `andopy_gui.maker.tactics_play`; rules in `andopy_gui.maker.tactics`) is a list of turn-based battles on a grid with real height, fought by a band of up to eight heroes of seven classes: rout them, hold a standard until help comes, free captives, seize a seat, wreck siege engines or hunt a captain. A battlefield comes from its seed in one of five looks (meadow, wood, snowy fell, marsh, crypt), or is painted by hand in the *Battles* tab, where it's shown from above: ten kinds of ground, higher and lower, trees, rocks, walls, brush that burns, oil barrels and chests, where the band starts, and each of 21 kinds of foe, with a level and a name if you like. Say who comes later and in which round, and what people say before and after. A moment after each change the computer fights the battle out and says how it went. Between battles the band can learn skills, buy arms and charms and take on strangers, and those who fall can be back at once, sit a battle out or be gone for good; any of it can be turned off. Scripts can bring somebody in or have somebody speak in the middle of a fight.

A **farming game** (play mode *Farming*, `andopy_gui.maker.farm_play`; rules in `andopy_gui.maker.farm`) is a list of farms along a lane, each with something to do in so many days: have so many coins, sell so much of a crop, own every field, bring people what they ask for, or build up a herd. Say what's in the yard (tractors, combines, balers and the rest: 19 machines), the season it starts in, the crops there are, how often it rains, how fast the days go, and whether there are hands to hire and a shop to buy from. In the *Farms* tab the lane is shown from above: drag the fields along it or over to the other side, make them bigger and smaller, and choose what's growing on each and what it costs.

A **submarine game** (play mode *Submarine*, `andopy_gui.maker.dive_play`; rules in `andopy_gui.maker.dive`) is a list of dives, each in a sea of its own with something to do there in so many minutes: have so many coins, bring up everything from a wreck, read the letters left in them, do jobs for the bases, or photograph the animals. Say which of the four boats you have, what's fitted to them, where you begin, what work there is, and whether there's a shop. In the *Dives* tab the sea is shown from above, by its depth: drag the wrecks and bases about, add more, and choose what each wreck is, what's written there and whether an octopus guards it. The editor says if something's too deep for any boat to reach.

A **fishing game** (play mode *Fishing*, `andopy_gui.maker.fishing_play`; rules in `andopy_gui.maker.fishing`) is a list of outings, each to a pond, river, lake, frozen lake or pier with something to do there in so many minutes: catch so many fish, or of one kind, so many kilograms, a big one, different kinds or the water's great fish; come high enough in a match; have so many coins; or bring people what they've asked for. Say which rods and lures are in the bag, whether there's a shop, what lives in the water and how common each is, how deep it is, the hour and the weather, and make up a great fish of your own, with the hours it's about. In the *Outings* tab the water is shown from above: drag the docks, boats and other places to fish from, the weeds, lilies, snags and deep holes, and add more. The editor says if there's no rod to hold what you're asking for.

A **railway game** (play mode *Railway*, `andopy_gui.maker.railway_play`; rules in `andopy_gui.maker.railway`) is a list of runs, each a piece of work on a line of its own: call at stations by the timetable, fetch so many wagons from one works and leave them at another, put the wagons in a yard in order, or drive so many kilometres. Say which engine it is and how it's painted, how many coaches or wagons, how kind the timetable is, whether there's a fireman or you shovel for yourself, the hour and the weather, other trains and beasts on the line, and how many stars it takes. A line comes from its country (vale, shore or fell) and its seed; in the *Runs* tab it's shown from above, and you can tap its stations and works to name them, move them round, change what they are, add more, and choose where the train begins, calls, fetches and leaves. The editor says if there isn't the time or the room for what you're asking.

A **stealth game** (play mode *Stealth*, `andopy_gui.maker.stealth_play`; rules in `andopy_gui.maker.stealth`) is a list of jobs, each a night in a building: a pub, an inn, a church or chapel, a storage firm, a depot, offices, a hotel, a gallery, a museum, a laboratory or a lock-up, made from a number. Say what's to be taken, which safes are to be cracked and what's to be copied, or who's to be brought out; who's about (watchmen, a captain, late workers, dogs); how many cameras, light beams, locked doors, air vents and lockers there are; what's in the satchel; and whether being seen, or running out of time, loses it. In the *Jobs* tab the building is shown from above, lit as it will be: drag the guards' rounds about, and tap a room to turn its light off, to say what's in it or to have a camera watch it, or a door to come in by it.

A **strategy game** (play mode *Strategy*, `andopy_gui.maker.strategy_play`; rules in `andopy_gui.maker.strategy`) is a list of battles in real time, with bases, ore, gas and armies, for three peoples who have nothing in common. Say what's to be done (raze, hold out, gather, reach a place, or hunt), who fights and as well as what, what each side starts with and may make, and what happens on the way: somebody speaks, troops come, a place is lit, a team wins. In the *Battles* tab the field is shown from above: use one made from a number, or draw your own with brushes for high and low ground, roads (ramps are made where they climb), pools, rocks, bases, ore and gas, the same on both sides if you like; then put troops and buildings on it. The editor says if somewhere can't be reached, and *Can the computer win it?* has the computer fight it out. In the *Game* tab any unit or building can have another name, cost, health, speed or weapon.

A **space simulation** (play mode *Space simulation*, `andopy_gui.maker.cosmos_play`; rules in `andopy_gui.maker.cosmos`) is a list of voyages, each a whole galaxy with trade, jobs, peoples who fall out, ships from fighters to carriers, stations to walk about in and planets to land on and explore. Say what's to be done: a story of your own, or so much money, so many jobs, ships seen off, systems, creatures, landmarks or ships owned, or nothing at all. A story is a list of steps, and a step is somebody speaking and something to do: go to a place, look at a planet, cut ore, see off the ships it sends, gather, build, read old stones, tame a creature, win a race, see a city, take a station or found a people of your own, and more. *What there is in it* has a tick for each of the big things (cyber cities, racing, mechs, cybernetics, caves, boarding, police and the rest): take it away, and that voyage has none of it. Begin at the controls or on foot, so a game can stay on one planet or never touch one. In the *Voyages* tab the galaxy is a chart: use one made from a number, or drag its systems about, join them with gates, and say who has each, what worlds, moons, towns, stations and belts are in it. The editor says what couldn't be done there. In the *Game* tab the peoples can have other names and tempers. High-detail models are meant for a PC; *Lighter picture* halves the work for slower machines and phones.

What there is in such a galaxy (`andopy_gui.maker.cosmos_game`, over `procibattle.deepspace`, `universe`, `skirmish` and `outland`; a game of your own can be a subclass of its `Voyage`):

- **Flight**: ships keep the speed they have, with six ways to push and flight assist to switch off. A radar and coloured boxes show who's about (red foes, yellow allies, blue neutral ships, green yours, white things); hold H to scan further. Planets grow as you come down to them, with no loading and no seam.
- Seas to fly into: slowly does no harm, fast costs shield and hull, and the deeper a ship goes the slower she moves. She can stand on the bottom, too.
- **Fleets and crews**: anything from an interceptor to a carrier, drones with jobs of their own, wings, formations and orders, crews and marines who learn and want their wages, boarding on foot, escape pods, and one page with all that's yours across the galaxy.
- **Building**: stations, factories, yards, satellites, mines and gun platforms, research, hulls you draw yourself, prototypes (one of each class for each people), and a people of your own with systems, taxes, wars and allies.
- **On the ground**: towns, wild animals to tame, ruins, caves, digging, bases to build, power armour, mechs light and heavy, tanks and builders, fire from orbit, craters, and a colossus that can be made into a base.
- **Cities and people**: cyber cities of up to ten square kilometres with homes, shops, work, gangs and police; cybernetics, robots and full conversions; races through tubes, up antigrav pipes and on circuits.
- **Things to find**: the lost mechs, ships, car and modular station of Genome Corp, and a hollow world with its own small sun, what comes to have it back, and the ship that's the prize for beating it.

A **climbing game** (play mode *Climbing*, `andopy_gui.maker.climb_play`; rules in `andopy_gui.maker.climb`, over `procibattle.crag`) is a list of cliffs to climb by hand, and the one kind of game here that needs a VR headset. A cliff is made from a number: its rock (granite, sandstone, limestone, basalt or ice), how hard it is, how wide and tall, how far it leans, and the light. It's built of cubes a sixteenth of a metre across, and whatever juts out far enough can be held, not only the chalked holds. In the *Climbs* tab the wall is shown from the front: tap to put holds, ledges, bumps and crystals on it, and drag them about. The editor draws a red line where the next hold is out of reach, and says so. A climb can ask for crystals before the bell counts, for no more than so many falls, or to be done in time. A fall goes back to the last ledge.

A **backrooms game** (play mode *Backrooms*, `andopy_gui.maker.backrooms_play`; rules in `andopy_gui.maker.backrooms`, over `procibattle.backrooms`) is a list of wanders through rooms that have no end, on a flat screen, a phone or in a headset. Choose which levels and in what order, how far off the way on is, how light it is, who's about and how sharp their ears are, and what there is to do: get out, find so many lost things, or last so many minutes. The rooms are made in squares round the player and let go of behind them, and every few hours by the clock they shift: whoever comes back finds another place, with a way through it. A reality anchor holds the rooms round it as they are, and only those are saved. In the *Wanders* tab a level is seen from above; drag it along, look at another shift, and choose *Play here*. Three places have no number and are only found with luck (say how much, for each): the poolrooms, with water to wade and swim in; the playrooms, with a slide that ends, on a computer, in the hub's fun hall; and a street of houses that has no end, where your own home can stand. On a computer each of the three also has a stone arch somewhere that lets you out in the hub, with your wander kept as it is: that's not winning, as the last way out and the slide are. (Untick *Ways to the hub and its street* for a wander without the arches or the street.)

In all fourteen, each stage is worth up to three stars and opens the next, and the game is saved as it's played.

**Friends** can play a game you've made together, on the same Wi-Fi or [over the internet](#playing-together), with nothing to write (`andopy_gui.maker.together`). Its title screen has *Play with friends*; the Game tab's *Friends can play it together* takes that away. Everybody needs the same copy of the game: only identical copies find each other, and no level, rule or script is ever sent.

- *First person* and *third person* (up to 4, `andopy_gui.maker.company`): through the levels together. Foes go for whoever's nearest; keys, gold, chests, quests, digging and building are shared; weapons and healing lying about are each player's own. A foe's shots are seen by everybody, and whoever they're meant for can step aside, or stop them with a blade; a thing somebody in a headset picks up, throws or knocks over lies where they left it for all of you, on a screen too. Whoever falls is up again beside a friend in a few seconds, and if nobody's standing the level begins again.
- *Cards and board games* (up to 4): against each other, with the computer in the empty seats. Patience stays a game for one.
- *Tactics* (up to 4): the band is shared out, and each commands their own.
- *Racing* (up to 6): one track, with computer drivers in the other places.
- *Platformer* (up to 4): together, or a race to the flag.
- *Tower defence* (up to 4): one battle, one purse, everybody builds.
- *Space simulation* (up to 4, `andopy_gui.maker.cosmos_company`): one galaxy with all of you in it. Meet in space, on the decks of a station, in its rooms or on the ground, fly side by side and fight the same ships. The places, the wars, what the peoples think and what yours own are everybody's; money, ships, crew, jobs and research are each player's own, and the *Friends* page gives money and goods, sends a few words and sets a course to a friend. A voyage's goal is done together (a story goes on whoever does the step, and pays each of you) or raced for. Time goes on for everybody, so menus don't stop it and beds don't skip it. The host's device keeps the galaxy with everybody's part in it, to go on with another day.
- *Strategy* (up to 4): each has a side of their own, wherever a battle has places for friends; the computer takes the empty ones.

Otherwise a game with friends isn't saved. The other modes (commander, 2D RPG, space, titans, planes and boats, farming, submarine, fishing, railway, stealth) are for one player.

The modules are `andopy_gui.maker.project` (the format), `presets`, `world` (levels from the generators), `entities` (the built-in behaviours), `activities` (mining, farming, husbandry and crafting), `factory` (belts, machines and building), `ships` (ship designs, shipyards and blueprints), `space`, `space_play` and `space_edit` (space games), `tower`, `racing`, `platformer`, `table`, `titan`, `voyage`, `tactics`, `farm`, `dive`, `fishing`, `railway`, `stealth`, `strategy` and `cosmos` (the rules of the games in stages, each with its game in `_play`, or `titan_war`, and its editor's designer in `_edit`, on `stages` and `stages_edit`), `tactics_view` (how a battle is drawn and played, which Harrowfen Banner uses too), `tactics_together` (a battle's orders among several people), `farm_view` (a farm on the screen, which Bramblecombe Farm uses too), `war_view` and `war_match` (a strategy battle on the screen, and a whole match with friends too, which Skarnfall uses; `war_scene`, `war_ground`, `war_art` and `war_sound` draw and voice it), `farm_together` (one farm with several people on it), `sea_view` (the sea and its bases on the screen, which Brinehollow Salvage uses too), `bank_view` (a water and the rod in your hands, which Willowmere Waters uses too), `cab_view` (a railway on the screen, which Tansy Vale Railway uses too), `night_view` (a building at night, which Quietfoot & Daughter uses too), `cosmos_game` (a galaxy to live in, on the screen; `cosmos_view`, `cosmos_menu`, `cosmos_assets`, `cosmos_art`, `cosmos_make`, `cosmos_storm`, `cosmos_hollow`, `cosmos_prometheus` and `cosmos_tale` draw it, its pages and its models, take you boarding, inside the hollow world and aboard the Prometheus, and tell its story), `planet_view` (a whole planet, from a ball among the stars to the grass at your feet, without a break), `texel_screen` (pixel art whose pixels stay put, over a whole moving picture), `hifi_view` (the high-detail ships, stations, towns and people of `procibattle.hifi`, with real materials, shadows and lamps), `titan_play` (a titan's decks and its controls), `modes` (controls and cameras), `loot` (weapons), `climate` (snow, ice and exposure), `runtime` (the game), `together`, `company` and `cosmos_company` (playing with friends), `editor` and `export`. `tests/maker/test_maker.py` plays each preset and drives the editor offscreen; `tests/maker/test_friends.py` plays games between two programs.

## Andopy for PC

The same Python libraries also run on Windows, macOS and Linux, so a program written in Andopy runs unchanged on a PC, the three example games included. `pc/` packages them as `andopy-pc`: `andopy_gui.gl` (windows from GLFW, on desktop OpenGL 3.3 or OpenGL ES 3.0), Dear ImGui, `scene`, `procgen` with the bundled procibattle, `touch` (the mouse is finger 0) and `andopy_audio` (miniaudio on the system's sound output).

```sh
pip install ./pc                 # from a checkout; or a wheel from the "Andopy for PC" workflow's artifacts
andopy examples                  # copies the example programs into ./andopy_examples
andopy run andopy_examples/rpg_village.py
andopy info                      # what is available: OpenGL, Dear ImGui, sound, Cython
andopy maker                     # the game maker (andopy maker FOLDER --preset crypt|village|contact|skirmish|frontier|whiteout|homestead|delve|works|claim|bramble|hollowstar|farhaul|starling|larkspur|thistledown|lanternhook|stonewake|tamarisk|kettleford|lowlight|rookery|cuttlewick|pennywort|marlwick|lostproperty|wintergate|tallow|thrumble|underhum)
andopy play FOLDER               # play a game made with it
andopy hub                       # a house with a portal for every program you have (--vr: in a headset)
andopy import MODEL.glb          # another program's model, made into Python that builds it
andopy relay --password WORD     # a relay for playing together over the internet
```

Without installing, `python pc/andopy.py run GAME.py` runs a program from a checkout: the native libraries are built on first use with the system's C/C++ compiler (gcc or clang, or MSVC on Windows) into `~/.cache/andopy_pc`. It needs `pip install numpy glfw` and, on Debian, Ubuntu or a Chromebook's Linux, `sudo apt install build-essential`; on Windows, `setuptools` too.

**Virtual reality.** `andopy run --vr GAME.py` plays any game in a headset, through OpenXR. See [Virtual reality](#virtual-reality).

**Cython.** A wheel compiles the hot modules (mesh math, LOD, noise, pathfinding, the procgen renderer, touch and the GL bindings) with Cython, untyped so they behave exactly as the Python does; a module that won't compile stays Python. `andopy compile GAME.py` compiles a program too, into `__andopy_build__/` beside it, and `andopy run` then uses it for as long as the source is unchanged (`--source` runs the Python). Cython's [pure Python mode](https://cython.readthedocs.io/en/latest/src/tutorial/pure.html) adds C types in Python syntax (`import cython`, `x: cython.double`, `@cython.cfunc`) where a loop needs more; Andopy bundles Cython's shadow module, so the same file still runs uncompiled on the phone. Typed `.pxd` files for the shared modules go in `pc/cython/`.

| Variable | Effect |
|---|---|
| `ANDOPY_WINDOW` | Window size, `1280x720`, or `fullscreen` |
| `ANDOPY_GL_API` | `gl` (OpenGL 3.3 compatibility, the default), `core` (core profile, the default on macOS) or `es` (OpenGL ES 3.0); the others are tried if one fails |
| `ANDOPY_SCALE` | Pixels per Tk unit (default: the monitor's content scale) |
| `ANDOPY_VSYNC=0`, `ANDOPY_MSAA=4` | No vsync; multisampling |
| `ANDOPY_FRAMES`, `ANDOPY_SCREENSHOT` | Stop after N frames, saving the last as a PNG (tests, CI) |

Differences from a phone: plain `tkinter` programs use the PC's real Tk; a GL window holds one view, filling it; keys and the mouse wheel arrive as Tk events (`<Key>`, `<MouseWheel>`); `toast()` prints. Shaders are written for OpenGL ES (`#version 300 es`, or GLSL ES 1.00) and translated for desktop OpenGL. `tests/pc/test_pc.py` tests it all on Xvfb.

## Git and GitHub

*Git…* in the menu works on the repository the open file is in (or the folder shown in the file browser):

- **Clone** any Git repository over HTTPS into the workspace. Public repositories need no account.
- **Commit** all changes with a message (and push right away if you like), **Pull**, **Push**, **Discard changes**, **History**.
- **Branches:** switch to a local branch or one that's only on GitHub, or create a new one.
- **Pull request:** pushes the current branch and opens a pull request into the default branch (or one you name), then links to it.
- **GitHub account:** paste a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) with *Contents* and *Pull requests* set to *Read and write* for the repositories you want. It's stored encrypted and only sent to github.com. Commits use the name and email shown there (your GitHub no-reply address by default). Signing in with your browser instead of a token is planned.
- **Conflicts:** a pull never leaves a half-merged file behind. If your commits and GitHub's change the same lines, nothing is changed and Andopy lists the files; pull again choosing *Keep mine* or *Take theirs* for the clashing lines (all other changes merge normally). Commit your work before pulling.

The assistant has the same abilities as tools (`git_clone`, `git_status`, `git_commit`, `git_pull`, `git_push`, `git_branch`, `git_pull_request`), and asks before each one that downloads, changes files or talks to GitHub. `git_clone` with `vendor` copies a repository's files, or just one folder of it, into your project without Git history: the quick way to use a pure-Python library that isn't on PyPI ("vendor the `rich` package from github.com/Textualize/rich into this project").

Git is built on [JGit](https://www.eclipse.org/jgit/) (EDL 1.0) and needs Android 8.0 or newer. SSH remotes, Git LFS and submodules aren't supported.

## Procibattle's license

The procibattle generators bundled in Andopy (`app/src/main/python/procibattle/`) are not under Apache 2.0:
they have the [Procibattle License](app/src/main/python/procibattle/LICENSE), which ships with them. Programs
you write in Andopy, and the apps you export from it, may use everything procibattle generates royalty-free,
including commercially, with no revenue limit. What that license never allows is selling or sharing the
generated assets as assets: asset packs, template or project packs whose value is the assets, exported model
files, or an Andopy app made as a wrapper to hand them out. Outside Andopy, procibattle is free for
non-commercial use and for commercial use up to US$1,000 of revenue; after that it needs a commercial license.

## Building C and C++ extensions

pip can build a package written in C or C++ on the device, with AndoC, a compiler that is part of Andopy (its source is the `app/src/main/cpp/andoc` submodule). Install it as usual, for example `pip install <package>`: if no ready-built wheel exists for the package, pip builds it from its source with AndoC. C goes up to C23 (`-std=c23`: `constexpr`, `nullptr`, `_BitInt`, `#embed`, `<stdckdint.h>` and the rest), complex numbers, inline assembly, assembly files (`.S`) and vector intrinsics (NEON; SSE to AVX2) included. C++ goes up to C++17 with parts of C++20 (concepts, `<=>`), with exceptions and AndoC's own standard library; packages made with pybind11, nanobind or Cython's C++ mode build. Not supported yet in C++: coroutines, modules, `<format>` and OpenMP. An extension built here cannot pass C++ exceptions or standard library objects to a library that was built with another C++ compiler; Python objects are fine. Rust and Fortran code needs a ready-built wheel from Chaquopy's index. The build runs inside the app, so a large package can take a while. The build does not install build dependencies on its own: install them first (for example `pip install numpy` before a package whose build needs numpy). Packages that build with Meson (their `pyproject.toml` names `mesonpy`) don't build on the device yet: Meson needs Ninja and starts new Python processes, which an Android app can't do.

AndoC's compiler and its resources (headers, the C library stubs for Android API 24, and Python's headers) are packaged in the app. They are extracted to the app's storage the first time they are needed. Before building Andopy's APK, run `python3 tools/build_andoc_rt.py` once: it builds AndoC's runtime archives for the app to carry (128-bit and bit-precise integers, the C23 and complex number functions Android's C library lacks, and the C++ runtime and standard library, which needs the Android NDK: it is found through `ANDROID_NDK_ROOT` or `ANDROID_HOME`). Without them the app still builds, but C code that uses `_BitInt` or those functions, and most C++ code, doesn't link on the device. Exported apps do not include AndoC; the packages it builds go into exported apps like any other installed package.

## Virtual reality

Any game that runs with `gl.run()` plays in a headset, unchanged:

- A 2D game is on a big screen in front of you. Point at it and pull the trigger, or touch it; a grip takes hold of the screen and moves it.
- A 3D game's world is all round you, with its HUD on glasses and its menus on a screen that comes up when they're open. **Menu + B** puts it on the big screen instead, and back.
- **What you read, and what marks things:** on foot the HUD goes along with your head, a little below the middle of your view. In anything you drive or fly it stays on the glass in front of the seat, so you can glance at it. Reticles, name tags, target boxes and other marks are on the things themselves, all across your view, with an arrow at the side for what's out of sight.
- The controllers are the gamepad the game already knows: sticks, triggers and grips, A, B, X and Y, with Menu as Start (held, the right stick is the d-pad).
- **Menu held for a second** is the way out: quit (the game saves first, if it can), play on in the PC's window, or the big screen. It also has how the right stick turns you, smoothly or by steps, how much of the view the HUD takes and how low it is, and whether the edges darken while a stick moves you, for anyone it makes queasy (off to begin with).
- In first person your hands are your own: the grip picks things up, turns wheels and pulls levers, and what you let go of flies. Bumping things pushes them, and presses buttons. Seen from behind or above, the hands stay away till there's something for them to do.
- **Two hands on a weapon:** squeeze the other grip near the fore end of a long gun, a spear or a big sword, and it points from hand to hand, which is steadier. Let go to have that hand back.
- **Climbing:** in games seen from your own eyes, squeeze a grip on anything that juts out (a ledge, a rung, a crate's edge, a beam, a block's corner, steep rock) and that hand stays there while you move. Go hand over hand, pull and let go to leap, or let go over a ledge to stand on it. The first button jumps. It's in Game Maker's first-person levels, block worlds too, in Crypt Crawler, Ashen Spiral, Cinderhill Vigil and Blockhaven, and in the space game, aboard and on planets.
- **Sounds all round you:** footsteps behind you, a ship going over, a voice from whoever speaks. A sound stays where it is while you turn your head: it reaches one ear before the other, is duller from behind and changes with height (`andopy_gui.ears`; the ears are worked out in `andopy_audio.c`). On a screen, tick "I wear headphones" in a game's options for the same.
- **Crouching and leaning:** in games seen from your own eyes, duck and you're lower, lean and you see round the corner, and the game knows it. Down low you walk slowly and quietly, and what sleeps notices you later. Crates, rocks and bulkheads stop shots in the space game when you're behind them, and a head round a corner is harder to hit. In Blockhaven you can crawl through a gap one block high. Put your head in a wall and it gets dark. On a screen, hold Ctrl for the same (or press Z, or a gamepad's left stick, to go down and to get up; in the space game it's down on the D-pad).
- **Sitting down:** choose *You play: sitting down* in the headset's options, and your eyes are as high as a standing player's, however low the chair. Pull the right stick down to crouch and again to get up (or push it up). *This is how high I am* measures you again.
- **Weapons worked by hand:** a gun that's shot empty wants a clip from your belt and then a pull at its slide or handle; pump a shotgun with your front hand after each shot, and work a sniper rifle's bolt. Take a bow's string, draw it and let go: the farther, the harder it hits. Hold a scope up to your eye and look through it. It's so in Game Maker's first person levels and the Ashen Spiral. The reload button still does it all, and *Load guns and draw bows by hand* in the headset's options turns it off.
- **Blades with weight:** a sword, an axe or a fist hits what you swing it through, harder the faster it goes, and a heavy one comes slower after your hand. Hold it across a blow to block it; bring it up just then, or meet it with a swing, and the foe reels. It stops shots as well, and a swing sends one back to whoever shot it (Game Maker's foes that reach further than 3.5 m shoot; without a blade, step aside or duck). In the space games, draw the knife from your hip (or a blade you brought from the hub) on a planet or in a boarding fight, and the shots at you fly slowly enough to see: hold it out in front of you to stop one, or swing to send it back. Mechs' guns and shells are too much for it. The trigger still strikes, and *Swing, block and parry by hand* turns it off; with that off, in the space games, hold the trigger to stop shots from ahead, or pull it just in time to send one back. In worlds of blocks (Blockhaven, and the Game Maker's), swing it into a block to break it, a blow at a time.
- **A keyboard when there's something to type:** wherever a game, its menus or its lobby has a text field, a keyboard comes up before you the moment you touch the field. Type with both forefingers, or point at the keys and pull the trigger; take hold of it with a grip to put it somewhere else. It goes with the field: Enter, Esc, or a press elsewhere. It can be turned off with the rest of what you like, if you'd rather use the PC's own.
- **One squeeze to hold on:** if keeping the grip squeezed is hard on your hand, tick *A hand keeps what it's taken till you squeeze again*. Squeeze once and let go of the grip: you still have the mug, the wheel, the ledge or the gun's barrel. Squeeze again to put it down, or swing and squeeze to throw. An empty hand opens by itself. It works in the hub and in every game.
- **Going where you point:** if a stick that moves you makes you ill, choose *The left stick moves you: to where you point* among what you like. Push the stick ahead and an arc goes from your left hand to a spot on the ground; let go, and you're there. Aside or back is one step. It works in every game seen from your own eyes: the game still walks you there at its own pace, through doors, up stairs and no further than a wall, but you see only where you've got to, a few times a second.
- **Sharper words:** panels are drawn with a finer filter. Among what you like there's also *Sharper words and menus (the headset shows them itself)*: the menu, HUD or big screen then goes to the headset's own program as a picture of its own, which is as sharp as it gets, and your hands are still in front of it. Not every headset's program can do it, so it's tried first: it goes back by itself after 15 seconds unless you say that you can read it.
- **Swimming with your arms:** pull your hands back through the water with the grip held (or just fast) and you go ahead; pull down and you come up. It's so in the backrooms' pools, block worlds, the space game's seas, and when the ice breaks under you in a Game Maker level. The stick still swims too.
- **Nothing weighs anything:** tick *Nothing weighs anything* for a Game Maker first person level, or press *Gravity off* on the Ship page aboard your own ship out in space. You drift, and so do the chairs and mugs. Take hold of anything and pull yourself along, let go and you keep going, or jump to kick off from what's near. It works on a screen as well: you go the way you look.
- **Taking things from afar:** point at something across the room, squeeze the grip, and it flies to your hand; doors, drawers and levers move as your hand does, from where you are. It's easier than reaching and bending, for whoever finds those hard. It's in the hub (the armoury's racks and the fun hall), the space game's rooms, and Game Maker first person levels that tick *Things may be taken from afar*. Playing alone you turn it on among the headset's options, for each game by itself. Whoever hosts has it from the start, and ticks whether guests may too. `feathermoor.py` is a small fairground to try it in.
- **Touching people and creatures:** in the space game a hand on somebody's shoulder has them turn round. Squeeze the grip and you have them by the arm: they come along a slow step at a time, tell you what they think of it, and pull free before long; while you hold one of the other side, they can't shoot. On a planet, shy creatures run from your hand and bold ones bite, one you've made friends with likes it, and anything small enough can be picked up and thrown (it lands on its feet). Game Maker first person levels have it where *People and creatures may be touched and held* is ticked: people turn round and can be led a few steps, farm animals calm down under a hand, hens and other small creatures are picked up and thrown, foes wake and can be held off for a moment, and children are only ever tapped on the shoulder. Crypt Crawler, Ashen Spiral and Blockhaven have it as well: hold a skeleton off with your free hand, throw a slime (it bites), lead a villager along, pat the dog or pick up a fox. You turn it on among the headset's options, by the same rules as taking things from afar.
- **Spacewalks:** in the space game, go out for a walk round your own ship: *Spacewalk* on the Ship page, K twice, or the way out when you're walking about aboard. You see it with your own eyes, in a suit with little jets and ten minutes of air. Within 20 metres a hull has its real shape: squeeze a grip on it and pull yourself along, or kick off. She waits with her crew aboard and is still yours; go into a harbour without her and you can order her pilot from there. It works on a screen too.
- **Asteroids:** on a spacewalk they're as solid as a hull: hold on, climb, kick off. Near one there's a cutter in your right hand: hold its trigger (the left mouse button at a screen, RB on a gamepad) to dig in, as far as you like. Look at a rock and scan it, from your ship, to hear what ore it has; the lodes show in the walls of what you've dug, and what you cut goes across to your ship if she's within 3 km. Shots and mining beams leave their marks too. Holes stay, saved with the game, and friends see them.
- **Bases on asteroids:** by a rock on a spacewalk, press B (a headset has a button for it too) to start a base there, for five tonnes of construction supplies, and build with the home builder's parts: rooms, airlocks, hangar doors, portholes, and whole houses. The rock makes way for it. Inside there's air and a pull under your feet; leave a way out open and the air goes. Small and medium ships can be flown into its hangars.
- **Bases at sea:** fly low over a sea, or under it, with five tonnes of construction supplies, and the **Bases** page begins a base there. A *floating* one has a deck to land on (F, or come down on it by hand) and a cabin, and three more tonnes put pylons under it, as far as 400 metres down. One *in the water* stays at the depth you were at, and can be sent up or down from the page; one *on the sea floor* stands on pylons. Those two start with a hangar whose dock shield keeps the sea out while ships go through it, and an airlock for going out in your suit. Under your feet there's a deck or a dry floor to walk on; in the water you swim, by jets or with your arms, and jets lift you back on to a deck. Leave a hatch open to the sea and that room fills up; shut it and it's pumped dry. Build on with B, as on an asteroid.
- **Pirate clans:** the pirates have homes now. A clan starts small, in a belt in some lawless system, with about 50 ships, and replaces 5 lost ships a week (a week is 70 minutes). Left alone, it builds a base in a big asteroid, then a large dock, a factory and a shipyard, and grows to 800 ships. Its raiders come from there. The Pirates page of the menu shows who they are, where they live and the bounty on them. Shoot down the last ship and the clan is gone: you get the bounty, or choose its base instead if it had one. The Game Maker can leave clans out, or ask for one to be beaten in a story ("Get rid of a pirate clan").
- **Digging on planets:** the cutter (the right mouse button, or the left trigger) goes into the ground of any planet, and what you dig stays dug: pits, shafts, tunnels right through a hill. It's kept with your game and the same for your friends. Every planet has three sorts of ore of its own, in rocks lying about and in richer lumps underground. Begin a base (B) with rock over your head and a hall is cut for it; the **Bases** page in the menu cuts more rooms, the way you face. There are canyons to fly down too, hundreds of metres deep, and more of them on dry planets.
- **Landing on asteroids:** the big ones (200 metres and up) can be landed on. Fly up to one and press F: your ship finds somewhere flat and lets herself down; push the controls to take her back. Then step outside. They have a faint pull, so you can walk about, with long slow jumps, and your suit's jets take you up and over. R lifts off.
- **Asteroid stations:** give a base a large dock, or a capital dock on a bigger rock (the build window's Base page, pointing at the rock where it's to stand), and it becomes a station: ships come alongside, and there's a market, a bar and people in its halls. Its own page shows it from the side; pick a factory, refinery, shipyard, solar panels, stores, quarters, turret or another dock, and where it goes. It's built out of the station's stores and your ships' holds, load by load, with a room added inside for each kind. One lock leads to your ship, the other down to the base in your suit; F brings you back up.
- **Air and clouds:** from space a planet's air is a thin, see-through globe round it: it glows along the edge, turns orange where the sun is setting, and bends the light of the sun and stars behind it. The clouds have a top, a bottom and an inside. Fly into one and you're in fog; fly on and you're out of it, with more of them round you. From below, sunlight falls through the gaps. It's done with a few flat layers rather than true volumetric clouds, so phones can draw it too. The same clouds (`andopy_gui.clouds`) are over the islands of Saltreach Isles and of Game Maker's planes and boats, and round the shoulders of the tallest titan. Underground, dust hangs in your torch's beam.
- **Dock shields:** a flat green haze of small squares lies over every station's dock and over shielded hangar doors. A ship with shields up pushes through it: her own shield shows where the two meet, the haze opens inside it, and ripples run outwards.
- **Docking:** once you're through the field, the dock has the helm. It carries you to your pad, turns you round at a steady rate to face the way out, and lowers you; when you cast off, it lifts you and sends you out. Ships too big for the hangar are brought round to an arm and laid alongside. You can look about meanwhile.
- **Hangars of your own:** build a hangar door that leads outside from a room, and press F near it in a ship that fits. The door opens, you're flown in, turned round to face the way out, and set down, and it shuts behind you. Step out onto the floor and go about your base; get back in and press R to leave. You can fly in by hand too, if the door's open. Most small ships go through a small door (18 × 8 m); corvettes, gunships and wide bombers need the 44 × 20 m one. Only the ship you came in waits there: take another, and the one you left follows her orders, as anywhere.
- **Taking off:** R (or the lever ahead, in a headset) and your ship takes herself up off the ground: the engines wind up and blow the dust about, she rises, folds her legs and hangs there, yours. Move the controls and you have her sooner, as soon as she's clear. Coming down, she lets her legs out, and levels herself over the last few metres if you leave the stick alone.
- **Your own body:** look down in any game that's seen from your own eyes and you're there: arms that go to your hands, a chest, and legs that walk, crouch and sit. It's whoever you are in the hub's mirror, in the clothes you chose or made; where a game has gloves or sleeves of its own, you wear those. *See my own body* in the headset's options turns it off.
- **A game that's all climbing:** `thrumble_bells.py` is seven cliffs with a bell at the top of each, and Game Maker's Climbing mode makes more. It's the first kind of game here that's for headsets only.
- **Backrooms by hand:** `underhum.py` has a torch at your left hip, doors with handles, wheels to turn hand over hand, ladders, drawers, lockers to hide in, things to throw, and water to swim in with your arms. The view never moves unless you do.
- **What you wear:** weapons hang in holsters at your hips and over your shoulders, and small things sit in pouches along your belt. Squeeze a grip there to take one, without looking. Bring a medkit to your chest, throw a grenade, bring a fresh clip to the gun. The space game, Game Maker's first-person levels and Ashen Spiral have it. Everything else stays in your pack.
- **Friends in the hub.** *Friends* in the hub's menu opens your house to up to seven others, or takes you to theirs, on the same Wi-Fi or [over the internet](#playing-together). You see each other as you've made yourselves, with your own head and hands in a headset, names overhead, and what somebody says over them. In a friend's house you see their portals, pictures and all; one opens if you have the very same world. If you haven't, the host can let friends have copies (a tick box in *Friends*, off to begin with): walk into the portal, and you're shown what it is, whose, and can read it, before you say yes. **It's a program, and can do whatever you can on your computer, so only say yes to people you trust.** *Always* goes by the key that signed it, not by a name. Lent worlds are kept in `vrworlds/.friends`, apart from your own; only the program is sent, not other files it may use. You can give each other what you've made in the workshop: it's steps and numbers, checked, and yours only once you say so.
- **Talking.** Tick *My microphone is on* in *Friends* (or in the F4 window over a game) and the others hear you: in the same room from where you stand, and beside them when you're in different rooms or games. It's off to begin with, every time; while it's on, a red dot says so. Only what's louder than your room is sent, 8 KB a second to each friend while you talk, and nothing is kept. Each voice can be muted by name.
- **Games together, from the hub.** Everybody runs a world on their own device, so you can all be in different ones. Once the host and a friend are in the same one, and it can be played together, the host's game opens a room for them by itself and the friend's goes into it: their own game is saved first, and is as they left it when they go back. In the space game the host can begin with their own galaxy as it is, and friends bring their ships, crews, money and what they've learnt; in first and third person games you bring what you carry, your gold and your skills, and what has happened in the story is as it is for the host. What's said in the hub is shown over your game wherever you are, and **F4** opens a window to answer (`andopy_gui.friends`, for a game of your own).
- **Movie night.** With friends in your hub, put a program on the TV and tick *My friends see it too*: they see it on theirs, and on Windows they hear it as well (a program's own sound, on Windows 10 from version 2004 on, or 11). Any of you can also put a window on the big screen in the fun hall, from *Friends* in the menu; a guest's goes up once the host lets it. Pictures are at most 800 by 480, five a second on the big screen and fifteen on the TV, and only what has changed is sent, to whoever's near enough to see it. The host sets how much may go out altogether (600 KB a second to begin with; what you choose is remembered), and somebody whose line is slow gets fewer pictures rather than old ones.
- **Friends see your hands.** [Playing together](#playing-together) in Game Maker's levels or its space simulation, a friend in a headset is seen to look about, wave, point and crouch as they really do, by those with a headset and those without.
- **On your wrist** there's a display: health, what there is to do, messages, and a radar. Look at it and it lights up. It's there in Game Maker's levels, the space games, the Backrooms and the hub, on either arm or not at all (headset options). A game can also put a **menu** there: touch the display and it opens over your arm, for the other hand to work, and a grip leaves it hanging in the air. Making one takes no programming. It's a short text file, `wrist.menu`, that Game Maker's editor writes for you or you write yourself, one line for each button, switch, slider or page. Without one, games keep the menus they had.
- **Doors, cupboards, lids and drawers** go with the hand that has hold of them, or push them open. That's in Game Maker's levels, where desks, dressers, cabinets and wardrobes open, and in the space game's rooms, with lockers, drawers, and a lever by each door that turns the lights down.
- In space games you fly from the pilot's seat with a flight wheel in one hand and the throttle in the other. The wheel turns for yaw, pushes and pulls for pitch, and shifts from side to side for bank. The two screens before you are live: radar, shield, hull, guns and boost on the left, speed, height and cargo on the right. Trigger fires, the first button picks a weapon, the second holds the turrets on your target. The throttle has target, missile and, on its trigger, the stride drive. A board of buttons and a touch screen with the ship's pages are beside you, and the chairs aboard have the screen too.

### The hub

`andopy hub --vr` (or without `--vr`, on the screen) opens a house to walk about in, on a PC:

- **The gallery** has a portal for every program in your `vrworlds` folder, with a picture of it as you last saw it. Andopy's example games are put there to begin with, and have pictures before you've played them. Walk through one and you're in it. Hold Menu and choose **Warp back to the hub**, and you're in front of its portal again. Worlds you walk about in also have a portal of their own that leads back, close to where you start (behind you, in first person): the dungeon crawlers, Cinderhill Vigil, Blockhaven, Thornbury, the space games' station hangars, and Game Maker's first-person, third-person and climbing games. It's only there when the world was opened from the hub, and going through it counts as closing the game, so what's saved then is saved. Put a `.py` in the folder and it has a portal a second or two later. An ordinary Python program can go there too, an example you found somewhere, say: one that talks in a console, or that opens windows of its own with tkinter, is shown on a page that floats before you, with a keyboard under it. Point at its window and that's its mouse. It runs on the computer as it always would, and only its own windows are looked at. `andopy hub FOLDER` uses another folder.
- **The study** has a computer. Sit down, press its keys with your forefingers and hold its mouse with the grip, and write a world: an editor with undo and a bin, a page that starts new ones, and Run, which takes you straight into it. If it stops with a mistake, the screen shows what and where. *Lights* sets what the keys, the mouse and the tower beside the screen glow with: a rainbow, a colour cycle, breathing, an aurora, one of seven colours, or nothing.
- **The game room** is through the study: a couch before a big TV. Its list is every window that's open on the computer; touch one and it fills the screen, with bars where its shape doesn't. Then play it from the couch with your controllers: as a gamepad (`python -m pip install vgamepad` first; on Windows that also installs the driver it needs), as keys (the arrows and Z X A S most emulators begin with, or W A S D and the mouse), or by pointing at the picture like a mouse, for films and menus. It remembers which for each program. Menu with X or Y gives you your controllers back. The TV shows only the window you chose, and sends nothing unless that window is in front. It works on Windows 10 (1903) or later, and on Linux with X11. A game that takes the whole screen for itself may not show: set it to a window, or borderless. Protected films come out black, and a program run as administrator doesn't hear keys from one that isn't. Your own programs can do the same with `andopy_gui.programs`.
- **The arcade cabinets** stand in the same room, and run Andopy's own flat games. Walk up to one and take hold of its stick with the grip; press its buttons with a finger. If that's too fiddly, press A in front of it to play with your controllers instead (Menu with X or Y gives them back). GAMES on the cabinet lists what it can play: Mothfall, Hailguard, Ropewalk Rumble, and other games from the examples. Each cabinet remembers its game. Two can run at once; begin a third and the one you've left alone longest is switched off. At a desk, E steps up to a cabinet and Escape steps back. There are ten more cabinets up the stairs in the fun hall, each with a different game on it.
- **The fun hall** is through the other door of the game room: a play hall on three floors. Take the stairs, or climb the tower from inside with the grip: ladders, net cages, crawling tubes to duck through, and slides down again. Jump into the ball pit, wade about in it, pick the balls up and throw them. In the bouncy castle, hold A to bounce higher. At a desk, walk at a ladder to climb it; Space jumps. By the way in is a portal of the hall's own, to the playrooms of Underhum's backrooms. Whoever finds the playrooms in there and goes down the slide comes out in front of it, whichever way they went in, and is still who they were in the game: at every portal, till they choose *Be yourself again* at the mirror. There's another portal in the hall, to the poolrooms, that nobody tells you about.
- **The fun hall's games** give tickets, and those are kept from one visit to the next: ball rolling, hoops, darts, claw machines, coin pushers, a frog catapult, a prize wheel and a stop-the-light machine. Each is a real thing in the hall's physics, so play it by hand: take a ball or a dart with the grip and throw it, bend the lever, pull the wheel round, push the button. Or stand at it and hold A (E or Space at a desk) to take aim, and let go. Tickets are only for fun: they can't be bought with money.
- **Your home** is through the arch between the ferns, in the round room: see [Your home](#your-home).
- **The prize counter** is where the tickets go. Pick up a toy, look it over, and ring the bell with it in your hand: it's yours, and lies in the crate at the counter's end whenever you come back. (Or look at one and press A, and A again for the bell.) Two prizes go with you into other games. The **1UP nickel**, for 100,000 tickets, buys you back from one death: when a game is about to end, it asks whether you want to use it, and if you say no you keep it. The **rainbow cube of doom**, for 1,000,000, clears a level from the pause menu of any game that has levels. Each time takes away one of its 27 little cubes, and with the last one it's gone. Neither works in games with friends.
- **An assistant** on that computer writes worlds with you. It's either Claude, with an Anthropic API key of your own, or a model on any **OpenAI-compatible server**: Ollama, LM Studio or llama.cpp on your own PC, or one on the internet. Choose under *Key & model*: give the address, a key if it wants one, and pick or type the model. What you ask and the worlds it reads are sent to the one you chose, and to nobody else. Keys are kept in a file on your PC that only you can read. The model must be able to call tools to write files itself (llama.cpp: start `llama-server` with `--jinja`). It asks before it runs anything.
- **The dressing room** has a tall mirror, and in it whoever you'd like to be: seven peoples, machine parts, nine sets of clothes, and as many looks as there are numbers. They move as you do. Their hands are yours in the worlds too, where a world has none of its own to give you.
- **The armoury** is behind the doorway of mist: racks of pistols, rifles, knives and grenades to take with the grip and try on plates that fall over. Get them all down and it says how long you took.
- **The workshop** is behind the other doorway of mist, in the dressing room. Whatever you make floats over a bench, and you work it with your hands: hold the trigger to draw with clay, or pull a ball, a box or a can out between two places; lay cubes; smooth it, take hold of it and pull it out; add, cut or paint. A grip takes hold of the piece, and both hands make it bigger or smaller. The stick makes the tool bigger, B undoes, A goes on to cutting and painting. The panel beside you has colours and materials, both sides alike, parts, and the way from clay into cubes and back. The asset packs' models and your own `.glb`, `.gltf`, `.fbx` or `.obj` files can be added as parts. At a desk, E steps up to the bench, and the mouse does it.
    - Every stroke is kept as a step, and the steps are a Python program: each piece is a `.py` in the `pieces` folder in `vrworlds`, short enough to read and change. *Tidy up* leaves out the steps that nobody sees.
    - Make **a weapon** and it goes in your bag, to use as a blade, a pistol, a rifle or something thrown, in every world the bag goes to. Make **something to wear**, or **somebody to be**, and it's on whoever's in the mirror: each part moves with what it's named after (head, chest, hands...), or with what it's nearest to. Parts and vehicles are for Game Maker: *From the hub's workshop* in its list of models brings them into a game.
    - To give a piece to somebody, send the `.clay` beside it; they put it in their own `pieces` folder. There's no program in it, only the names of the steps and their numbers, signed with a key that's yours. Their Andopy checks every number and writes the program itself, so nothing of a stranger's is ever run, and one that has been changed on the way isn't let in.
- **Your bag** goes through the portals with you. What's in your hands and holsters as you leave the armoury (let go of a rifle over a shoulder, of a pistol, knife or grenade at a hip; on a screen E puts it away and takes the next, R changes to it) is in your holsters in Blockhaven, Crypt Crawler, the Ashen Spiral, every first person game made with Game Maker and, on foot, the space games, with the shots that are in it: only the armoury fills it again. F2, or "Your bag" in a pause menu, opens it in any game that's opened from the hub; F3 takes the next weapon. Each achievement you earn out there puts a charm in it, of strength, pace or toughness: wear it in whichever world you like, and it lasts ten minutes of play. A weapon from the Ashen Spiral can be kept for other worlds, too, when a run ends.

A world is a program that runs by itself, so whatever goes wrong in it, the hub's still there. The hub isn't on a Quest by itself yet.

**On a Meta Quest (2, 3, 3S, Pro).** Turn on developer mode for the headset, then install Andopy's APK on it with a computer (`adb install andopy.apk`, or SideQuest); it's among the apps from unknown sources. Open a game and choose **Run in the headset** in the menu. (A console program, or one with tkinter windows, stays a floating window there, with the headset's own keyboard.) Or export the game with *For a VR headset* ticked, on the headset or on a phone, and install that APK: it opens straight into the game. If the headset's GPU can't keep up, the picture gets a little less sharp by itself until it can. After an error, the traceback is shown on a flat panel.

**On a PC.** `andopy run --vr GAME.py`, with SteamVR, Virtual Desktop or Meta's link set as the active OpenXR runtime (`andopy info` says which is). A console program, or one with tkinter windows, is shown on a page that floats before you, with a keyboard. `ANDOPY_VR=pretend` stands in for a headset when there's none to try with, and `ANDOPY_VR_SCALE=0.8` draws fewer pixels. On Windows the pictures reach the headset by OpenGL, or by Direct3D 11 on Intel graphics cards and wherever else the driver can't share OpenGL's (`ANDOPY_XR_WAY=gl` or `d3d` insists on one).

**At the wheel.** In a cockpit in a headset, reach for the wheel or the sticks and squeeze the grips. Cars have a wheel, with the right trigger to go and the left one to brake. Mechs have two sticks: the left one walks and turns it, the right one turns and tilts its body while the legs go straight on, and each trigger fires the weapons on its own side. The A and X buttons step aside, and both together are the jump jets, or the big weapon of a mech without them; B chooses weapons and Y the next target. The sticks pressed in are buttons too: the handbrake in a race car, a scan in the space game's mechs, cars and ships, boost at a ship's lever or in a tube race, and in a mech the right one brings the body back to the middle. That's so in Apexridge Racing, Brackmoor Company, the space game, and Game Maker's races and titans.

Games can do more with a headset than that, with `andopy_gui.vr` (panels anywhere, hands, a world of their own) and `andopy_gui.physics` (things that fall, stack and swing, and hands that hold them), `andopy_gui.holds` (wheels, sticks and levers to hold), `andopy_gui.afoot` (jumping and climbing, for a first-person game with a player of its own), `andopy_gui.posture` (crouching and leaning), `andopy_gui.belt` (holsters and pouches) and `andopy_gui.leaves` (doors, drawers and levers in a room); the assistant's `andopy-vr` guide shows how.


### Your home

A house of your own, on a street that has no end (`your_home.py`, or the arch in the hub's round room). There's a cottage to begin with. Keep it, change it, or clear the plot and begin again; the plots along the street with an empty board are free too. It's a level of the backrooms, so whoever wanders there can stumble on it, a long way down the road. While nobody has a home there, something else walks about; once yours stands, they keep away.

- **Building.** Press B (Y on the left hand in a headset). *Build* puts things there: walls, floors, roofs, doors, windows, stairs, columns and rails, and boxes, balls, cylinders, pyramids, wedges, prisms, domes, rings and pipes. Press where one is to go, or press and draw it out. Walls join at their ends; a floor or a roof pointed at a wall takes the size of the whole room; doors and windows go into walls and make their own opening. A shape can also be cut out of what's there. *Move*, *Copy*, *Size*, *Paint* and *Take away* do what they say, *Change* has the numbers and kinds (arched windows, hipped roofs, glazed doors), *Colours* the materials, and *Models* has procibattle's kits: furniture, lamps, and all the rest.
- **Ships and bases.** *Ship and base* on the same page has rooms, corridors, airlocks, hatches, hangar doors, portholes and glass walls, crawlways, ladder shafts and lifts, walls for inside and outside, and a helm, consoles, panels, seats, sleepers, bunks and lockers to put in them. A corridor drawn from a room's side is open into it; everything else is shut, so what's built holds air. Hatches slide, an airlock only opens one of its two at a time, and a lift comes to whoever waits by it: touch its panel to go on. A hangar door can have a field that keeps the air in while it's open. The kitbash kit's pipes, vents and plates are under *Models*, and everything for houses goes with them.
- **By hand.** In a headset the tools hang at your left arm. Your right hand points and its trigger uses the tool; A turns, B undoes, and its stick turns you and lifts you up or down. Squeeze the grip on something to pick it up and carry it; squeeze both and draw them apart to make it bigger.
- **On a screen** the left button uses the tool and the right one looks. W A S D, Q and X move you, R turns, the wheel turns or raises, Z and Y undo and redo.
- **From another program.** Put a `.glb`, `.gltf`, `.fbx` or `.obj` of a building in `vrworlds/homes`, and it's to be chosen on the tools' *House* page, under *From another program*. It comes apart into walls, floors, roofs, doors that open, and simple shapes wherever they fit, to be changed like anything else; what's none of those stays a mesh. How big it is and which way is up are guessed, and can be put right there. Whatever has a name of its own in the file, or stands apart (a chair, a pot, a letterbox), is a thing of its own; a file that's all one mesh is one building. All of it is kept as a pack in `vrworlds/homes/packs`, and *Models* has its shell and its things to use again. An `.obj` needs its `.mtl` beside it for its colours; without it they're guessed from the materials' names.
- **Loose things** lie where they were put until somebody takes them: with a hand in a headset, or on a screen with E (E again puts it down, the left button throws it). *Change* says of anything whether it stands fast or can be taken. They're back in their places when you build, or come home again. Friends who are over see them moved and thrown, and can take them too.
- **It's a program.** Each house is kept in `vrworlds/homes` as a Python file that builds it, a line for each thing, made with `procibattle.joinery`. Change it there and it's changed on the street.
- **The time** is yours to choose, in the menu: noon, a red evening, a violet dusk, the middle of the night with the street lamps lit.
- **Friends over.** With friends in the hub, *Friends* there has *Ask them to my home* beside each name. You go home first, and they're asked as soon as you're there (at home, F4 or the menu's *Friends* asks more of them over). They say yes in their own *Friends* window, from the hub or out of any game, and stand on your street: they see what you've built, and whatever you build while they watch, and you see each other with heads, hands and names. Everybody opens doors; only you build. It's your device that hosts it, whoever's hub you met in, and only those with your invitation get in. The hub's room stays open all the while for talking, for words, and for more invitations. When you leave, or a friend goes through the arch, they're back in the hub. Their own home is always on their own device, whichever hub they're in.
- **What's sent** is a house's steps: numbers, colours and names, checked when they come. No program of anybody's is run by it.

## Exporting apps

*Export as app (APK)…* in the menu builds an installable Android app from the open file. The app starts that script the way the Run button does: a tkinter, OpenGL or Dear ImGui window fills the screen once it opens, and text output, `input()` and tracebacks show in a plain console otherwise. The app closes when a windowed program ends without printing anything.

- **What goes in:** every file in the open file's folder and its subfolders (hidden files and `__pycache__` are left out), so data files, images and sounds the program opens by relative path work as before. The packages you installed with pip (numpy…) can be included too. At first start the app copies its files to its own storage, so the program can also write files next to itself.
- **Name, package and version:** the package name is the app's identity on Android and in stores; by default it's `io.github.balrogbob.andopy.app.<name>`. Raise the version code for every update you want to install over an older one. The choices are kept in the folder (`.andopy_app.json`), with the icon you pick (`.andopy_icon.png`, cropped to a square).
- **For a VR headset:** ticked, the app opens all round you on a Meta Quest (2, 3, 3S, Pro) or another standalone headset with OpenXR, and stays an ordinary app on a phone. It's for OpenGL and Dear ImGui programs. See [Virtual reality](#virtual-reality).
- **Options:** screen orientation, full screen, keep the screen on, and which devices to build for (arm64 phones and tablets, x86_64 emulators and Chromebooks; one of them makes a smaller APK).
- **Signing:** apps are signed with a key Andopy makes for you on the first export. Android only installs an update of an app signed with the same key, so use *Save key* to keep a copy of it (a PKCS#12 file, password `andopy`) before you uninstall Andopy or change phones.
- **Install, share or save** the APK when it's built. Installing needs your permission for Andopy to install apps (Android asks the first time).
- Programs can tell they run as an exported app: the environment variable `ANDOPY_EXPORTED_APP` is `1`.

It all works offline: Andopy carries a small template app (the `runner` module, without Python), and each export adds the Python runtime and native libraries from Andopy's own APK, your files, a rewritten manifest and a new signature (made with Android's own `apksig`). An exported app for one device type is about 35 MB plus your files (most of it is Python and its standard library). App Bundles (`.aab`) for Google Play are planned.

## AI assistant

Open it with the ✦ button in the toolbar, then tap ⚙ to choose a model. Nothing is sent anywhere until you set it up.

- **Claude:** create an API key in the [Claude Console](https://console.anthropic.com/settings/keys) and paste it in. Requests go directly from your phone to the Anthropic API using the official Anthropic Java SDK, billed to your own Console account. The default model is `claude-opus-5-5`; `claude-sonnet-5-5` and `claude-haiku-5-5` are faster and cheaper.
- **Local model with llama.cpp:** run `llama-server -m model.gguf --port 8080` (for example in [Termux](https://termux.dev) on the same phone, or on a computer on your network), choose *OpenAI-compatible server*, and pick the *llama.cpp server* preset (`http://127.0.0.1:8080/v1`). Use the computer's IP address instead of `127.0.0.1` for a server on your network.
- **Others:** Ollama, LM Studio, OpenAI, OpenRouter and other servers with an OpenAI-compatible `/v1/chat/completions` endpoint work the same way. *Fetch* lists the server's models.
- **OpenCode:** choose *OpenAI-compatible server*, pick the *OpenCode Go* (`https://opencode.ai/zen/go/v1`) or *OpenCode API* (`https://opencode.ai/inference/openai/v1`) preset and enter your OpenCode API key. Andopy identifies itself as `Andopy/<version>` and sends a stable `x-opencode-session` ID per conversation (a new one after *New chat*), as OpenCode asks of coding clients.

What the assistant can do:

- **Edit the open file** with tools: `edit_file` replaces an exact piece of text (the cheap way to make small changes), `insert_text` adds lines, `write_file` rewrites the file and `read_file` reads it, or some of its lines. Edits show up in the editor at once, and Undo reverts them. Models on OpenAI-compatible servers need tool-call support for this (llama.cpp: start `llama-server` with `--jinja`); without it, Andopy turns tools off for that request and the assistant answers with code blocks instead.
- **Run and debug:** `run_file` runs the open file in the console and gives the assistant the exit status and the end of the output; `read_console` lets it read the newest run's output (a traceback, say) when you ask about an error. Running asks you first: *Allow*, *Allow for this chat* or *Don't allow*. A program waiting for input or showing a window keeps running for you. The assistant can have the console close by itself when the program ends (`close_when_done`), or stop a game or windowed program after a number of seconds (`stop_after_seconds`), so you aren't left closing consoles after its test runs.
- **Edit and run other files:** `edit_file` and `insert_text` take a `path`, so the assistant changes other files of the project in place instead of rewriting them whole (files outside the open file's folder need your OK). `run_file` with a `path` runs any `.py` file, such as a test script the assistant keeps in the project and reruns after each change. Running a file other than the open one always asks you, even with *Allow everything* on; *Allow for this chat* covers that one file.
- **Scratch scripts:** `run_scratch` runs a quick test, probe or experiment the assistant writes, from a private scratch file, with your project's folder as the working folder so its modules import. Your files, and the open file, stay untouched. It asks like `run_file`, and the console closes by itself when the script ends.
- **See the program:** `screenshot` captures the console screen (a tkinter window, Dear ImGui, an OpenGL or 3D view, or the text output) after a delay the assistant picks, so it can check how a GUI or game looks a few seconds in. With `run` it starts the open file first (asking you, like `run_file`). Only Andopy's console is captured, never other apps. Offered to models that can see images: every Claude model, and OpenAI-compatible models when *Model can see images* is on in the settings.
- **Attach files** with the 📎 button: images and PDFs are shown to the model (PDFs to Claude only), text and code files are included in the message, and any other file is copied to the workspace's `attachments` folder and the model is told where, so your programs can use it. Attachments are kept with the saved chat and deleted with it.
- **Other files:** `create_file` makes new files (modules, data, assets) in the open file's folder or its subfolders, and `read_file` can read them. Creating files anywhere else, reading files outside that folder, or replacing an existing file asks you first.
- **Show its work:** reasoning and each tool call appear as collapsed "▸" lines in the answer; tap one to expand it. To watch it all scroll by, turn on *Show reasoning as it streams* and *Show tool call details* in the assistant settings. Claude sends a summary of its thinking; local models' `reasoning_content` and `<think>` sections are shown the same way.
- **Allow everything (unsafe):** *Allow everything without asking* in the assistant settings skips every permission question, for long unattended tasks. The assistant can then run code, create and replace files anywhere, download and push to GitHub on its own, so use it for work you trust it with and keep your project in Git. The header shows "⚠ Allow all" while it's on. Running Python files other than the open file and the scratch script still asks you every time.
- **Tool-call limit:** one reply may make up to 25 rounds of tool calls by default (change it under *Tool calls per reply* in the assistant settings, 1–200). When a reply stops at the limit, say "continue": every tool call and result of earlier replies is sent back with the chat, so the model picks up where it stopped instead of redoing its work.
- **Regenerate** the last answer (or **Retry** one that failed) with the button under it.
- **Saved chats:** every conversation is saved on the device as it happens (each message's text, plus the tool calls and results of each answer), and the chat that was open comes back when Andopy restarts, after a crash or an update too. The 🕘 button lists saved chats: tap one to open it, long-press to rename or delete it. After the first answer, the model gives the chat a short title.
- **Skills:** the assistant knows what's special about Andopy. Short summaries of its guides (Python basics, installing packages, the GUI toolkit and its extras, how Android differs from a desktop) are in every request, and the model loads a whole guide with a `read_skill` tool only when it needs it. Add your own with the 💡 **Skills** button: paste Markdown or choose a `.md` file. Your skills are kept in the `skills` folder of the workspace, as `name.md` or as a `name/` folder with a `SKILL.md` plus scripts (`description:` front matter from other tools works too). The assistant can also write a skill for you (`write_skill_file`), and Python scripts find the folder in the `ANDOPY_SKILLS` environment variable. Andopy's own guides are in `app/src/main/assets/skills/`.
- **Suggest code:** long-press in the editor and tap the ✦ button in the bar that appears (or right-click with a mouse and choose *Suggest code*). The model proposes code for the cursor position; *Insert* puts it in, *Retry* asks again.

API keys are encrypted with a key kept in the Android Keystore and never leave the device except in requests to the server you configured.

## MCP server

Andopy can run a [Model Context Protocol](https://modelcontextprotocol.io) server so that an AI tool on your computer (or anywhere that can reach the phone) can work on your Andopy workspace. Open **⋮ → MCP server…**, turn it on and tap **Apply**. A notification shows while it runs; tap **Stop** there or turn it off in the same dialog.

Tools offered to clients:

| Tool | What it does |
| --- | --- |
| `list_files`, `read_file` | Browse and read the workspace |
| `write_file`, `edit_file`, `move_path`, `delete_path` | Change files (the editor reloads open files live) |
| `run_python` | Run code or a script on the phone with Python 3.13, with arguments, stdin and a timeout; returns exit code, stdout and stderr |
| `pip` | Install, list or remove packages |
| `open_in_editor` | Show a file in Andopy's editor |
| `read_skill` | Read Andopy's guides and the user's skills (list them, or read one, or a file in a skill folder) |

**Connecting.** The server uses HTTPS by default. Andopy creates its own small certificate authority (CA) on first use and, each time the server starts, issues the server a certificate for the phone's current addresses. You trust the CA once on each computer, even if the phone's address changes later.

**Copy Claude Code setup** in the dialog copies a ready-made script for macOS or Linux, along these lines:

```sh
cat > ~/.andopy-ca.pem <<'EOF'
-----BEGIN CERTIFICATE-----
...
-----END CERTIFICATE-----
EOF
export NODE_EXTRA_CA_CERTS=~/.andopy-ca.pem   # also add this line to your shell profile
claude mcp add --transport http andopy https://PHONE_IP:8765/mcp --header "Authorization: Bearer YOUR_TOKEN"
```

Claude Code must always be started with `NODE_EXTRA_CA_CERTS` set, or it reports `SELF_SIGNED_CERT_IN_CHAIN`. On Windows, save the certificate (**Copy certificate**) as a `.pem` file and run `setx NODE_EXTRA_CA_CERTS C:\path\to\andopy-ca.pem`. `NODE_EXTRA_CA_CERTS` holds a single file; if you already use it for another CA, append Andopy's certificate to that file. The dialog shows the certificate's SHA-256 fingerprint so you can check that it was copied intact. HTTPS can be turned off for clients that accept plain `http://`.

- **Over USB (most private):** keep "Allow other devices" off, run `adb forward tcp:8765 tcp:8765` on the computer, and use `https://127.0.0.1:8765/mcp`.
- **Over Wi-Fi:** turn on "Allow other devices on the network" and use the phone's address shown in the dialog. Only do this on networks you trust.
- **From the phone itself** (for example a client in Termux): use `https://127.0.0.1:8765/mcp`.
- **From anywhere:** put the phone and computer on a private network such as [Tailscale](https://tailscale.com) and use the phone's Tailscale address.
- **Clients that connect from the cloud** (the Claude app's Claude Code, Claude Code on the web, claude.ai custom connectors): see the next section.
- **Clients that only support stdio** (such as Claude Desktop's local config) can use a bridge like `npx mcp-remote https://PHONE_IP:8765/mcp --header "Authorization: Bearer YOUR_TOKEN"`, started with the same `NODE_EXTRA_CA_CERTS` variable.

### Using Andopy from the Claude app (Claude Code in the cloud)

Claude Code in the Claude app (Android, iOS or web) runs in Anthropic's cloud, so the connection to Andopy comes from the internet, not from your phone. It needs a public `https://` address with a normal certificate, and claude.ai connectors can't send the token header. The way to do it is a tunnel plus a connector URL that contains the token.

1. **In Andopy** (**⋮ → MCP server…**): turn the server on, leave *Allow other devices* **off**, turn *Use HTTPS* **off** (the tunnel provides HTTPS), turn *Allow token in URL* **on**, and tap **Apply**.
2. **Start a tunnel** on the phone. With [Termux](https://termux.dev) (from F-Droid or GitHub):

   ```sh
   pkg install cloudflared
   cloudflared tunnel --url http://127.0.0.1:8765
   ```

   It prints an address like `https://random-words.trycloudflare.com`. That quick-tunnel address changes every time; a free Cloudflare account with a named tunnel gives you a fixed one.
3. **Back in Andopy**, enter that address as the *Public tunnel address* and tap **Copy connector URL**. It copies `https://random-words.trycloudflare.com/mcp/YOUR_TOKEN`.
4. **Add a custom connector** at [claude.ai/customize/connectors](https://claude.ai/customize/connectors) with that URL (no OAuth settings), then **start a new Claude Code session**: connectors are read when a session starts.

The connector URL is a password: anyone who has it can read, change and run code on your phone while the server and tunnel are running. Keep the server off when you are not using it, and tap **New token** (then update the connector) if the URL leaks. Cloudflare terminates the HTTPS connection, so it can see the traffic; a named tunnel on your own account, or Tailscale Funnel, works the same way.

**Security.** The server is off by default, encrypts traffic with HTTPS, requires the access token on every request (as a header, or in the URL only if you allow it), listens only on the phone itself unless you allow other devices, rejects browser requests from other sites, and can't reach files outside the workspace. You can turn off file changes or code running separately. Code run through MCP has the same access as code you run yourself in Andopy, including the network. Make a new token in the dialog if it leaks.

Programs run one at a time and are stopped after their timeout (60 seconds by default). A program that ignores the stop request blocks further runs until you restart the server.

## Release signing

Android security scanners (Play Protect, antivirus apps) are more suspicious of apps signed with a debug key. To produce properly signed release APKs, create a release key once and keep it safe: every future update must be signed with the same key.

```sh
keytool -genkeypair -v -keystore andopy-release.jks -alias andopy \
  -keyalg RSA -keysize 4096 -validity 10000
base64 -w0 andopy-release.jks   # copy the output
```

Then add four repository secrets (*Settings → Secrets and variables → Actions*): `ANDOPY_KEYSTORE_BASE64` (the base64 text), `ANDOPY_KEYSTORE_PASSWORD`, `ANDOPY_KEY_ALIAS` (`andopy`) and `ANDOPY_KEY_PASSWORD`. From then on every build also produces an `andopy-release-apk` artifact, and pushing a tag like `v0.2.0` publishes a GitHub Release with the signed APK.

Note: switching from the debug build to the signed release build requires uninstalling the debug build first (Android refuses updates signed with a different key). Copy your scripts out of `Android/data/io.github.balrogbob.andopy/files/projects` before uninstalling.

## Building

Requirements:

- JDK 17
- Android SDK (Android Studio installs it; set `ANDROID_HOME` or create `local.properties` with `sdk.dir=...`)
- **Python 3.13** on your `PATH` (Chaquopy uses it at build time to install pip into the app)

```sh
./gradlew assembleDebug
# APK: app/build/outputs/apk/debug/app-debug.apk
```

## How it works

| Part | File |
| --- | --- |
| Editor screen, file browser, menus | `app/src/main/java/io/github/balrogbob/andopy/MainActivity.kt` |
| Console screen (runs in the `:runner` process) | `ConsoleActivity.kt` |
| stdin/stdout bridge between Python and the console | `core/.../ConsoleBridge.kt`, `app/src/main/python/andopy_runner.py` |
| MCP server: service, HTTP/JSON-RPC, tools, settings | `app/src/main/java/io/github/balrogbob/andopy/mcp/` |
| AI assistant: chat panel, settings, Claude and OpenAI-compatible backends | `app/src/main/java/io/github/balrogbob/andopy/ai/` |
| GUI toolkit: Android side (views, Tk layout, canvas, GL surfaces), shared with exported apps | `core/src/main/java/io/github/balrogbob/andopy/gui/` |
| Git (JGit) and GitHub: repository operations, token and pull requests, Git screen | `app/src/main/java/io/github/balrogbob/andopy/git/` |
| App export: binary manifest editing, APK assembly and signing, export dialog | `app/src/main/java/io/github/balrogbob/andopy/export/` |
| Template of exported apps | `runner/` |
| GUI toolkit: Python side | `app/src/main/python/andopy_gui/`, `app/src/main/python/tkinter/` |
| Syntax highlighting setup | `EditorSetup.kt`, `app/src/main/assets/textmate/` |
| Example scripts copied into the workspace on first start (and rewritten ones again after an update, the old copy kept as `.bak`) | `app/src/main/assets/examples/` |

Your scripts live in `Android/data/io.github.balrogbob.andopy/files/projects` on the device storage. Packages installed with pip go into the app's private storage.

## Roadmap

Ideas for future work:

- Code completion and inline errors (Jedi, or a language server)
- Run a GGUF model inside the app with llama.cpp, without a separate server
- Tabs for several open files
- Light theme and theme selection
- Graphics output: matplotlib plots shown in the app
- More of Andopy's own GUI API (`andopy_gui`): gestures, Material widgets, layouts beyond Tk
- Bundled scientific packages for offline use
- Sign in to GitHub in the browser (OAuth device flow) instead of pasting a token
- Export to Android App Bundles (`.aab`) for Google Play
- A signed release build published on GitHub Releases / F-Droid

## License

Apache License 2.0. See [LICENSE](LICENSE).
