---
name: andopy-imgui
summary: Dear ImGui (docking branch) in Andopy with the built-in andopy_gui.imgui module — immediate-mode GUIs (tools, editors, debug panels, overlays on OpenGL scenes) with an imgui-bundle-style snake_case API. pyimgui, imgui-bundle and glfw don't exist here. Read before writing any Dear ImGui code.
---
# Dear ImGui: `andopy_gui.imgui`

Andopy ships Dear ImGui 1.93 (docking branch), drawn with OpenGL ES in a `GLView`. It's a second
GUI option beside tkinter: immediate mode (the UI is code that runs every frame), dense and fast,
good for tools, editors, inspectors and overlays on GL scenes. pyimgui / imgui-bundle / glfw
backends don't exist here; `andopy_gui.imgui` is Andopy-only and follows **imgui-bundle's**
naming, so most imgui-bundle examples port by changing the import and the runner.

```python
from andopy_gui import imgui

state = {"v": 0.5, "name": "", "on": True}

def gui():
    imgui.begin("Hello")
    imgui.text("Dear ImGui on Android")
    _, state["v"] = imgui.slider_float("value", state["v"], 0.0, 1.0)
    _, state["name"] = imgui.input_text("name", state["name"])
    _, state["on"] = imgui.checkbox("enabled", state["on"])
    if imgui.button("Reset"):
        state["v"] = 0.5
    imgui.end()

imgui.run(gui)                          # until the window closes; gui() runs every frame
```

## Running
- `imgui.run(gui, title="…", dockspace=False, clear_color=(r,g,b,a), fps=None, font_size=16,
  theme="dark"|"light"|"classic", docking=True, ini="imgui.ini", font=None, view=None)`.
  `gui()` is called once per frame; returning `False` ends the loop.
- `dockspace=True` turns the whole screen into a dock space (drag windows by their title bar onto
  each other or the edges to dock them). Docking is on by default (`ConfigFlags_.docking_enable`).
- `ini="imgui.ini"` saves window positions/docking next to the script; `ini=None` doesn't save.
- Fonts: the system's Roboto at `font_size` (Tk units, scaled by screen density); sizes, padding
  and touch targets are scaled to the screen too. `font=` takes a .ttf path.
- Inside a tkinter layout: `view = gl.GLView(root, width=…, height=…)`, then `imgui.run(gui, view=view)`.
- **Overlay on your own OpenGL drawing** (3D scene + ImGui tools):
  ```python
  from andopy_gui import gl, imgui
  view = gl.window("Scene"); ui = imgui.Renderer(view)
  def draw(f):
      ...your GL drawing...        # see the andopy-gl skill
      ui.new_frame(f)
      imgui.begin("Tools"); ...; imgui.end()
      ui.render()                   # draws ImGui on top
  gl.run(view, draw)
  ```
  The context exists once `Renderer(view)` returns, so `imgui.get_io()` / `get_style()` can set
  flags, fonts and colors before the first frame, as in Dear ImGui's own examples (ImGui calls with
  no Renderer at all raise `ImGuiError`). The view's size in pixels is `f.width`, `f.height`.
- Draw-list and other calls follow Dear ImGui's current argument order, not old pyimgui's:
  `dl.add_rect(p_min, p_max, col, rounding=0.0, thickness=1.0, flags=0)`. A wrong type raises a
  TypeError that names the argument and the signature.

## API conventions (imgui-bundle style)
- Functions: C++ `ImGui::SliderFloat` → `imgui.slider_float`, `BeginMenuBar` → `begin_menu_bar`,
  `GetIO` → `get_io`. Overloads share one name (`push_id("x")` / `push_id(3)`, `begin_child(str or
  int id)`, `combo(label, i, ["a","b"])`, `tree_node(label)` / `tree_node(id, text)`).
- **In/out values are returned**, not passed by pointer: `changed, v = imgui.slider_float(…, v, …)`,
  `changed, on = imgui.checkbox("x", on)`, `changed, rgb = imgui.color_edit3("c", rgb)` (lists),
  `changed, text = imgui.input_text("t", text)`, `changed, i = imgui.combo("c", i, items)`,
  `changed, (a, b) = imgui.drag_int2("d", [a, b])`. Optional pointers (`p_open`) are returned only
  when given: `imgui.begin("W")` → bool; `expanded, still_open = imgui.begin("W", True)` (window
  with a close button — stop calling it when still_open is False).
- **Text takes plain strings**, no printf formats: `imgui.text(f"{fps:.0f} fps")`,
  `text_colored((1, 0, 0, 1), "error")`, `text_wrapped`, `bullet_text`, `label_text(label, text)`,
  `set_tooltip(text)`, `set_item_tooltip(text)`.
- Vectors: pass tuples `(x, y)` / `(r, g, b, a)`; functions return `ImVec2`/`ImVec4` (unpack them,
  index them, or use `.x .y`; ImVec2 supports + - *).
- Enums: `imgui.WindowFlags_.no_title_bar | imgui.WindowFlags_.no_resize`, `imgui.Col_.button`,
  `imgui.Cond_.first_use_ever`, `imgui.Key.enter`, `imgui.Dir.left`… C names work too
  (`imgui.ImGuiWindowFlags_NoTitleBar`). Flags are plain ints.
- Structs: `io = imgui.get_io()`, `style = imgui.get_style()` — fields in snake_case
  (`io.display_size`, `io.framerate`, `io.config_flags`, `style.colors[imgui.Col_.window_bg] =
  (…)`, `style.window_rounding = 6`); C++ CamelCase names work too.
- Always pair `begin`/`end` (call `end()` even when `begin` returns False), `begin_child`/`end_child`,
  `tree_node`→`tree_pop` (only when True), `begin_menu`→`end_menu` (only when True),
  `begin_table`→`end_table` (only when True), `push_*`/`pop_*`. A mismatch raises `imgui.ImGuiError`
  with Dear ImGui's message instead of crashing.

## Common pieces
- Layout: `same_line()`, `separator()`, `spacing()`, `indent()`, `dummy((w, h))`,
  `set_next_item_width(w)`, `push_item_width`, `begin_group()/end_group()`, `columns` via tables:
  `if imgui.begin_table("t", 3): imgui.table_setup_column("Name") … imgui.table_headers_row();
  imgui.table_next_row(); imgui.table_next_column(); … imgui.end_table()`.
- Windows: `set_next_window_pos((x, y), imgui.Cond_.first_use_ever)`, `set_next_window_size`,
  `begin_child("id", (w, h))`, menus `begin_main_menu_bar()/begin_menu()/menu_item()`, popups
  `open_popup("p")` + `if imgui.begin_popup("p"): … imgui.end_popup()`, `begin_popup_modal`.
- Widgets: `button`, `small_button`, `checkbox`, `radio_button`, `slider_*`, `drag_*`, `input_int`,
  `input_float`, `input_text_multiline(label, text, size)`, `input_text_with_hint`, `combo`,
  `list_box`, `selectable`, `color_edit3/4`, `color_picker4`, `progress_bar(fraction)`,
  `plot_lines/plot_histogram(label, values)` (list or numpy), `image(gl_texture_id, (w, h))`.
- Custom drawing: `dl = imgui.get_window_draw_list()` (or `get_foreground_draw_list()`), then
  `dl.add_line(p1, p2, col, thickness)`, `add_rect_filled(pmin, pmax, col)`, `add_circle_filled(c,
  r, col)`, `add_text(pos, col, text)`, `add_polyline(points, col, thickness)`. Colors are packed
  ints: `imgui.color_u32(r, g, b, a=1.0)` (floats 0..1) or `imgui.get_color_u32((r, g, b, a))`.
- Docking layouts in code: `dock_space_over_viewport()`, and the `dock_builder_*` functions
  (`dock_builder_add_node(id)`, `left, rest = dock_builder_split_node(id, imgui.Dir.left, 0.25)`,
  `dock_builder_dock_window("Tools", left)`, `dock_builder_finish(id)`), once at startup
  (e.g. when `dock_builder_get_node(id)` is None).
- `imgui.show_demo_window()` shows Dear ImGui's whole demo — handy to discover widgets.

## Touch and keyboard
A tap is a left click; drag works for sliders, windows and scrolling scrollbars. **Two fingers
scroll** the window under them. Dear ImGui only takes fingers that land on its windows (or any
finger while a popup is open); other fingers go to the program, through the view's touch layer
(`andopy_gui.touch`, see the andopy-gl skill): sticks, look-drag areas and cameras work while a
finger holds an ImGui slider. With `dockspace=True` the empty middle of the dock space lets
touches through too. The soft keyboard opens by itself while a text field is being
edited and closes after. Hardware keyboards work (arrows, Tab, Enter, Ctrl shortcuts).
Desktop-only features (multiple OS windows / viewports outside the app) aren't available.
