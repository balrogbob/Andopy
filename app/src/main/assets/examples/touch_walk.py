"""Walk around with two thumbs while using a Dear ImGui panel: andopy_gui.touch gives each finger
to one owner. Left half: movement stick. Right half: drag to look. Top-right: jump button."""
import math

import numpy as np
from andopy_gui import gamepad, gl, imgui, scene, touch

view = gl.window("Walk")
ui = imgui.Renderer(view)                  # Dear ImGui takes fingers that land on its windows
t = touch.layer(view)
move = t.stick((0, 0.35, 0.5, 1), radius=70)
look = t.drag((0.5, 0.2, 1, 1))
jump = t.button((0.75, 0, 1, 0.2), name="jump")
pads = gamepad.layer(view)                 # a gamepad's sticks are the stick and the drag; A is the jump button
pads.bind({"a": ("@jump", "Jump")})
pads.playing = True

cam = scene.Camera(fov=70)
player = {"pos": np.array([0.0, 0.0, 6.0]), "yaw": 0.0, "pitch": 0.0, "vy": 0.0}
opts = {"speed": 4.0, "look": 0.25, "debug": True}
meshes = {}


def draw(f):
    if not meshes:
        meshes["cube"] = scene.Mesh.cube()
        meshes["floor"] = scene.Mesh.plane(40, 40)
    p = player
    # look: pixels -> degrees
    dx, dy = look.take()
    p["yaw"] -= dx / t.scale * opts["look"]
    p["pitch"] = max(-85.0, min(85.0, p["pitch"] - dy / t.scale * opts["look"]))
    # move along the ground, relative to where we look
    mx, my = move.value
    yaw = math.radians(p["yaw"])
    forward = np.array([-math.sin(yaw), 0, -math.cos(yaw)])
    right = np.array([math.cos(yaw), 0, -math.sin(yaw)])
    p["pos"] += (forward * -my + right * mx) * opts["speed"] * f.dt
    # jump and fall
    if jump.pressed and p["pos"][1] <= 0:
        p["vy"] = 5.0
    p["vy"] -= 12 * f.dt
    p["pos"][1] = max(0.0, p["pos"][1] + p["vy"] * f.dt)
    eye = p["pos"] + (0, 1.6, 0)
    pitch = math.radians(p["pitch"])
    cam.position = eye
    cam.target = eye + np.array([-math.sin(yaw) * math.cos(pitch), math.sin(pitch), -math.cos(yaw) * math.cos(pitch)])

    scene.clear((0.55, 0.75, 0.95, 1))
    scene.draw(meshes["floor"], cam, f, color=(0.35, 0.55, 0.3))
    for i in range(-3, 4):
        for j in range(-3, 4):
            if (i + j) % 2 == 0:
                scene.draw(meshes["cube"], cam, f, model=scene.translate(i * 4, 0.5, j * 4),
                           color=(0.8, 0.6 + 0.05 * i, 0.4))

    ui.new_frame(f)
    imgui.set_next_window_pos((10, 10), imgui.Cond_.first_use_ever)
    imgui.begin("Settings")
    _, opts["speed"] = imgui.slider_float("speed", opts["speed"], 1, 10)
    _, opts["look"] = imgui.slider_float("look", opts["look"], 0.05, 1)
    _, opts["debug"] = imgui.checkbox("show touches", opts["debug"])
    imgui.text(f"{imgui.get_io().framerate:.0f} fps, fingers: {len(t.fingers)}")
    imgui.end()
    if opts["debug"]:
        t.debug_draw()
    ui.render()


gl.run(view, draw)
