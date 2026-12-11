---
name: andopy-gui
summary: Andopy's built-in tkinter (drawn with Android views): what's supported, touch/multitouch, and Andopy-only extras for games — canvas item alpha, #RRGGBBAA colors, PPM/PAM images, fast frame swaps with configure(data=), chroma_key transparency. Read before writing any GUI or game.
---
# Andopy's GUI toolkit (tkinter-compatible)

Andopy ships its own `tkinter`, `tkinter.ttk` and `turtle`: the standard API, drawn with native
Android views instead of Tcl/Tk. Write normal tkinter code; it runs unchanged. When a program opens
a window the app switches to it; Back closes it. pygame/Kivy are NOT available — use this instead.

## Supported
- Widgets: Tk, Toplevel, Frame, LabelFrame, Label, Message, Button, Checkbutton, Radiobutton, Entry,
  Spinbox, Text, Scale, Listbox, Scrollbar, Canvas, Menu, Menubutton, OptionMenu, PanedWindow, PhotoImage.
- ttk: the above plus Combobox, Progressbar, Notebook, Separator, Sizegrip, basic Style.
- pack / grid / place; StringVar/IntVar/DoubleVar/BooleanVar with traces; `after`; `bind`;
  canvas `tag_bind`; messagebox, simpledialog, filedialog, colorchooser, scrolledtext, font.
- Not supported: ttk.Treeview, Text tag styling, Canvas.create_window, postscript, raw Tcl
  (`tk.call`, `eval`). Don't use them.

## Screen and input
- Units are Android dp: a phone is roughly 360–420 dp wide. Design for portrait, or let the layout
  stretch (`pack(fill="both", expand=True)`, grid weights). Query size with `winfo_width()` after
  `update()`, or `winfo_screenwidth()`.
- Touch is mouse button 1: `<Button-1>`, `<B1-Motion>`, `<ButtonRelease-1>`, `<Double-Button-1>`.
  There is no hover and no right-click; use long-press-free designs with big targets (≥ 48 dp).
- **Multitouch:** each finger acts as its own mouse on the widget or canvas item it touched, so
  several buttons/items can be held at once (game pads). `event.pointer` tells fingers apart
  (0 = first finger down, then 1, 2…). Track held controls per pointer:
  ```python
  held = {}
  def press(e, name): held[e.pointer] = name
  def release(e): held.pop(e.pointer, None)
  c.tag_bind("left", "<ButtonPress-1>", lambda e: press(e, "left"))
  c.tag_bind("left", "<ButtonRelease-1>", release)
  ```
- Keys: the window menu offers a soft keyboard and an arrow-key pad; hardware keyboards work.
  `root.bind("<Left>", ...)`, `<KeyPress>`/`<KeyRelease>` with `event.keysym`.
  On phones, prefer on-screen touch controls.

## Andopy-only extras (not in desktop Tk — mention that when you use them)
- **Canvas item alpha:** every canvas item takes `alpha=` 0.0–1.0, e.g.
  `c.create_oval(..., fill="red", alpha=0.4)`; change with `c.itemconfigure(item, alpha=0.8)`.
  Works for images too (`create_image(..., alpha=0.5)`). Tk's `stipple="gray50"` (gray75/50/25/12)
  is drawn as alpha 0.5 etc., so stipple-based desktop code also looks right.
- **Colors with alpha:** `"#RRGGBBAA"` strings and `(r, g, b, a)` tuples are accepted for canvas
  `fill`/`outline` and in `PhotoImage.put`. `"#00000000"` or `""` in `put` is a see-through pixel.
- **Netpbm images:** `PhotoImage(data=...)` / `file=` reads PNG, GIF, JPEG, and PPM (P6/P3), PGM
  (P5/P2) and PAM (P7, with alpha when DEPTH is 2 or 4). `data` may be raw `bytes`.
- **Fast frame swap:** `img.configure(data=frame_bytes)` (or `img["data"] = ...`) replaces the
  picture in place; every label/canvas item showing it updates. With PPM/PAM/PNG data the size is
  read locally, so there's no round trip — fast enough for animation.
- **Chroma key:** `img.chroma_key("#ff00ff", tolerance=0)` makes that color see-through, now and
  after every reload (classic sprite background skip). `img.chroma_key(None)` turns it off.
- `transparency_get(x, y)` / `transparency_set(x, y, flag)` work per pixel.
- **Non-rectangular controls:** draw them as canvas items (polygons, ovals, images with alpha or
  chroma key) and `tag_bind` touches; hits follow the item's shape for ovals/polygons.

## Pixel rendering with numpy (games, plasma, raycasters)
Render into a small numpy array, scale it up with `repeat`, and swap it in as a PPM frame:
```python
import tkinter as tk
import numpy as np

W, H, S = 120, 80, 3            # render size and scale; keep W*H*S*S modest (≈ 100k–300k pixels)
root = tk.Tk()
c = tk.Canvas(root, width=W * S, height=H * S, bg="black", highlightthickness=0)
c.pack()
img = tk.PhotoImage(width=W * S, height=H * S)
c.create_image(0, 0, image=img, anchor="nw")
header = b"P6 %d %d 255\n" % (W * S, H * S)
ys, xs = np.mgrid[0:H, 0:W]

def frame(t=0):
    rgb = np.empty((H, W, 3), np.uint8)
    rgb[..., 0] = (xs + t) % 256
    rgb[..., 1] = (ys * 3) % 256
    rgb[..., 2] = 128
    big = rgb.repeat(S, axis=0).repeat(S, axis=1)
    img.configure(data=header + big.tobytes())
    root.after(16, frame, t + 2)  # ~60 fps target; real rate depends on frame size

frame()
root.mainloop()
```
- For RGBA sprites use PAM: `b"P7\nWIDTH %d\nHEIGHT %d\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n" % (w, h) + rgba.tobytes()`.
- Draw HUD/controls as separate canvas items on top of the frame image (they don't need redrawing).
- Use `root.after(ms, fn)` for the game loop — never `while True` + `time.sleep` (it freezes the UI).
  Measure elapsed time with `time.perf_counter()` for frame-rate-independent movement.
- Cheaper than pixels when it fits: move existing canvas items with `c.coords`/`c.move` instead of
  deleting and recreating them each frame.

## Sound
For sound effects, music and beeps use the built-in `andopy_audio` module: read the andopy-audio skill.
For GPU drawing, shaders and 3D, put a `GLView` in the window (OpenGL ES 3.0): read the andopy-gl skill.
For tool-style or editor UIs, Dear ImGui is also available (`andopy_gui.imgui`): read the andopy-imgui skill.

## turtle
Standard library turtle works unchanged (it's built on the Canvas). `turtle.done()` at the end.
