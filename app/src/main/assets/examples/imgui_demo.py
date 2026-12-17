"""Dear ImGui in Andopy (andopy_gui.imgui): a small tool window, docking, and ImGui's own demo."""
from andopy_gui import imgui

state = {"name": "Andopy", "speed": 0.5, "count": 0, "color": [0.4, 0.7, 1.0], "demo": False, "item": 0}


def gui():
    imgui.begin("Hello, Dear ImGui")
    imgui.text(f"{imgui.get_io().framerate:.0f} frames per second")
    _, state["name"] = imgui.input_text("name", state["name"])
    _, state["speed"] = imgui.slider_float("speed", state["speed"], 0.0, 1.0)
    _, state["color"] = imgui.color_edit3("color", state["color"])
    _, state["item"] = imgui.combo("fruit", state["item"], ["apple", "banana", "cherry"])
    if imgui.button("Count"):
        state["count"] += 1
    imgui.same_line()
    imgui.text(f"pressed {state['count']} times")
    _, state["demo"] = imgui.checkbox("Show Dear ImGui's demo", state["demo"])
    imgui.text_wrapped("Drag a window's title bar onto another window or a screen edge to dock it. "
                       "Two fingers scroll.")
    imgui.end()
    if state["demo"]:
        state["demo"] = imgui.show_demo_window(True)


imgui.run(gui, title="Dear ImGui", dockspace=True)
