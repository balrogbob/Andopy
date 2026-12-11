"""3D with andopy_gui.scene: lit cubes on a floor, an orbit camera (drag to turn, pinch to zoom),
and a Dear ImGui panel on top."""
from andopy_gui import gl, imgui, scene

view = gl.window("Cubes")
ui = imgui.Renderer(view)
cam = scene.OrbitCamera(distance=7, pitch=25).attach(view, ui)  # touches on ImGui windows don't turn it
things = {}
settings = {"spin": 40.0, "count": 5, "color": [0.95, 0.55, 0.2]}


def draw(f):
    if not things:
        things["cube"] = scene.Mesh.cube()
        things["floor"] = scene.Mesh.plane(12, 12)
        things["ball"] = scene.Mesh.sphere(0.6)
    scene.clear((0.12, 0.13, 0.17, 1))
    scene.draw(things["floor"], cam, f, model=scene.translate(0, -0.5, 0), color=(0.35, 0.38, 0.42))
    n = settings["count"]
    for i in range(n):
        x = (i - (n - 1) / 2) * 1.6
        model = scene.translate(x, 0, 0) @ scene.rotate_y(f.time * settings["spin"] + i * 25)
        scene.draw(things["cube"], cam, f, model=model, color=settings["color"])
    scene.draw(things["ball"], cam, f, model=scene.translate(0, 1.6, 0), color=(0.3, 0.6, 1.0))

    ui.new_frame(f)
    imgui.set_next_window_pos((20, 20), imgui.Cond_.first_use_ever)
    imgui.begin("Scene")
    _, settings["spin"] = imgui.slider_float("spin", settings["spin"], 0, 180, "%.0f deg/s")
    _, settings["count"] = imgui.slider_int("cubes", settings["count"], 1, 9)
    _, settings["color"] = imgui.color_edit3("color", settings["color"])
    imgui.end()
    ui.render()


gl.run(view, draw)
