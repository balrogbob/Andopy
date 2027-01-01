"""Models from other programs, made into Python (procibattle.convert): to look at, and to use in a game.

    from andopy_gui import bringin, procgen
    robot = bringin.rig("robot.glb")                 # a procgen.Rig: the first time, robot.py is written beside it
    robot.draw(r, scene.translate(0, 0, -5), clip="walk", time=f.time)

    bringin.show(bringin.load("robot.py"))           # turns it about in a window, with its clips

robot.py is a program of its own that builds the model (procibattle.made): change it, and that's the model from then on;
delete it to have it made again. On a PC: andopy import robot.glb --show
"""
import os

SOURCES = (".glb", ".gltf", ".fbx", ".obj")


def load(path, **options):
    """The procibattle.made.Made of a .py that builds one, or of a .glb, .gltf, .fbx or .obj: its .py is written beside
    it if there's none yet, with options as procibattle.convert.convert takes them (height=1.8, up="z",
    pictures=False...)."""
    from procibattle import made
    if path.lower().endswith(SOURCES):
        from procibattle import convert
        code = os.path.join(os.path.dirname(path), convert.file_name(path))
        if not os.path.exists(code):
            return convert.convert(path, code, **options).made
        path = code
    return made.load(path)


def rig(path, **options):
    """A procgen.Rig of such a file, with its clips. (While a frame's being drawn: it's sent to the graphics card.)"""
    from andopy_gui import procgen
    m = load(path, **options)
    return procgen.Rig(m.model(), clips=m.clips())


class Viewer:
    """A model on a floor to turn about, with its clips to pick from. frame(f) draws one frame."""

    def __init__(self, made, view, ui):
        import numpy as np
        from andopy_gui import scene
        self.made, self.view, self.ui = made, view, ui
        lo, hi = made.bounds()
        self.size = max(float(np.linalg.norm(hi - lo)), 1e-3)
        self.floor = float(lo[1])
        self.cam = scene.OrbitCamera(target=(lo + hi) / 2, distance=self.size * 1.6, pitch=18, fov=45,
                                     near=self.size * 0.01, far=self.size * 40).attach(view)
        self.cam.min_distance, self.cam.max_distance = self.size * 0.2, self.size * 12
        self.clip, self.spin, self.held = "idle", True, None
        self.rig = None

    def frame(self, f):
        from andopy_gui import imgui, procgen, scene
        if self.rig is None:
            self.rig = procgen.Rig(self.made.model(), clips=self.made.clips())
            self.ground = scene.Mesh.plane(self.size * 4, self.size * 4)
        if self.cam._fingers:
            self.spin = False
        if self.spin:
            self.cam.orbit(f.dt * 20, 0)
        scene.clear((0.50, 0.56, 0.62, 1))
        r = procgen.renderer()
        r.begin(self.cam, f, procgen.Lights(fog_far=0))
        r.draw(self.ground, scene.translate(0, self.floor - self.size * 0.002, 0), tint=(0.36, 0.40, 0.42, 1))
        self.rig.draw(r, clip=self.clip, time=f.time)
        r.end()
        self.ui.new_frame(f)
        imgui.set_next_window_pos((12, 12), imgui.Cond_.first_use_ever)
        imgui.begin(self.made.name, None, imgui.WindowFlags_.always_auto_resize)
        lo, hi = self.made.bounds()
        imgui.text(f"{len(self.made.parts)} parts, {self.made.triangles} triangles")
        imgui.text(" x ".join(f"{v:.3g}" for v in hi - lo) + " m")
        _, self.spin = imgui.checkbox("Turn", self.spin)
        for name in self.rig.clips:
            if imgui.radio_button(name, name == self.clip):
                self.clip = name
        imgui.end()
        self.ui.render()
        return True


def show(made):
    """Opens a window with the model in it, until it's closed."""
    from andopy_gui import gl, imgui
    view = gl.window(made.name)
    viewer = Viewer(made, view, imgui.Renderer(view))
    gl.run(view, viewer.frame)
    return viewer


__all__ = ["Viewer", "load", "rig", "show"]
