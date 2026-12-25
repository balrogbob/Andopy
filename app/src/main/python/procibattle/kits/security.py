"""What keeps thieves out, and what a careful one works with (atlas "civic").

  security/prop   camera: a wall camera on a bracket (its head turns: the part "head"); safe: a floor safe with a dial
                  and a wheel, empty behind its door; locker: a tall steel locker somebody could stand in; vent: a
                  low air vent behind a louvred grille that lifts off; fuse_box: a grey box with a big lever;
                  light_switch: a plate by a door; beam_post: a slim post that shines or catches a light beam;
                  pedestal: a marble stand with a velvet cushion, for something worth guarding.

Wall pieces have their backs on z = 0 and face +z; the camera hangs from its own origin, so put it as high as you like.
The safe's and the locker's doors open, the vent's grille lifts off, the fuse box's lever drops and the camera's head
sweeps ("open" plays them all). The pedestal's top is a socket, "top"; the safe's shelf another, "inside".
"""

from .. import assembly as asm
from ..mesh import Mesh, box, cylinder
from ..registry import register
from . import houses as H

LAYOUT = "civic"


def camera():
    """A camera on a bracket: the head turns about y."""
    m = H.model("camera", "prop", LAYOUT)
    b = Mesh()
    b.merge(box(0.16, 0.2, 0.04, "white_paint", center=(0.0, 0.0, 0.02)))
    b.merge(box(0.05, 0.05, 0.24, "steel", center=(0.0, 0.04, 0.15)))
    b.merge(cylinder(0.035, 0.035, 0.1, "steel", 8, "y", (0.0, 0.0, 0.27)))
    m.add("body", b)
    h = Mesh()
    h.merge(box(0.15, 0.14, 0.34, "white_paint", center=(0.0, 0.0, 0.08)))
    h.merge(box(0.19, 0.02, 0.4, "plastic_grey", center=(0.0, 0.08, 0.1)))
    h.merge(cylinder(0.055, 0.055, 0.05, "gunmetal", 10, "z", (0.0, 0.0, 0.27)))
    h.merge(cylinder(0.035, 0.035, 0.02, "mirror", 10, "z", (0.0, 0.0, 0.3)))
    h.merge(box(0.03, 0.03, 0.02, "lamp_amber", center=(0.05, 0.045, 0.255)))
    m.add("head", h, (0.0, -0.1, 0.27), parent="body")
    H.joint(m, "head", "y", -0.9, 0.9)
    asm.add_socket(m, "lens", (0.0, 0.0, 0.32), (0, 0, 1), part="head")
    return m


def safe():
    """A floor safe: the door has a dial and a wheel, and swings open on an empty shelf."""
    m = H.model("safe", "prop", LAYOUT)
    b = Mesh()
    w, h, d, t = 0.76, 0.94, 0.62, 0.08
    b.merge(box(w, t, d, "gunmetal", center=(0.0, 0.04 + t / 2, d / 2)))
    b.merge(box(w, t, d, "gunmetal", center=(0.0, 0.04 + h - t / 2, d / 2)))
    for x in (-1, 1):
        b.merge(box(t, h - 2 * t, d, "gunmetal", center=(x * (w - t) / 2, 0.04 + h / 2, d / 2)))
        for z in (0.1, d - 0.1):
            b.merge(cylinder(0.05, 0.05, 0.04, "steel", 8, "y", (x * 0.28, 0.02, z)))
    b.merge(box(w - 2 * t, h - 2 * t, 0.04, "panel_dark", center=(0.0, 0.04 + h / 2, 0.02)))
    b.merge(box(w - 2 * t, 0.03, d - 0.14, "felt_green", center=(0.0, 0.5, d / 2 - 0.05)))
    m.add("body", b)
    door = Mesh()
    dw, dh = w - 0.06, h - 0.06
    door.merge(box(dw, dh, 0.06, "panel_dark", center=(dw / 2, 0.0, 0.03)))
    door.merge(box(dw - 0.12, dh - 0.12, 0.02, "gunmetal", center=(dw / 2, 0.0, 0.07)))
    door.merge(cylinder(0.08, 0.08, 0.05, "brass", 14, "z", (dw / 2, 0.16, 0.1)))
    door.merge(cylinder(0.03, 0.03, 0.05, "steel", 10, "z", (dw / 2, 0.16, 0.14)))
    door.merge(cylinder(0.035, 0.035, 0.08, "steel", 10, "z", (dw / 2, -0.12, 0.12)))
    door.merge(box(0.3, 0.035, 0.03, "chrome", center=(dw / 2, -0.12, 0.15)))
    door.merge(box(0.035, 0.3, 0.03, "chrome", center=(dw / 2, -0.12, 0.15)))
    m.add("door", door, (-dw / 2, 0.04 + h / 2, d), parent="body")
    H.joint(m, "door", "y", 0.0, -1.9)
    asm.add_socket(m, "inside", (0.0, 0.52, d / 2), (0, 1, 0), part="body")
    return m


def locker():
    """A tall steel locker, wide enough to stand in, with vents in its door."""
    m = H.model("locker", "prop", LAYOUT)
    b = Mesh()
    w, h, d, t = 0.74, 1.92, 0.6, 0.03
    b.merge(box(w, 0.08, d, "gunmetal", center=(0.0, 0.04, d / 2)))
    b.merge(box(w, t, d, "paint_slate", center=(0.0, h - t / 2, d / 2)))
    b.merge(box(w, h - 0.1, t, "paint_slate", center=(0.0, h / 2, t / 2)))
    for x in (-1, 1):
        b.merge(box(t, h - 0.1, d, "paint_slate", center=(x * (w - t) / 2, h / 2, d / 2)))
    m.add("body", b)
    door = Mesh()
    dw, dh = w - 0.02, h - 0.12
    door.merge(box(dw, dh, 0.03, "paint_slate", center=(dw / 2, 0.0, 0.015)))
    for k in range(5):
        door.merge(box(dw * 0.5, 0.02, 0.012, "gunmetal", center=(dw / 2, dh / 2 - 0.16 - 0.05 * k, 0.034)))
    door.merge(box(0.03, 0.16, 0.03, "chrome", center=(dw - 0.08, 0.0, 0.045)))
    m.add("door", door, (-dw / 2, 0.08 + dh / 2, d), parent="body")
    H.joint(m, "door", "y", 0.0, -1.7)
    return m


def vent():
    """A low air vent: a dark hole in a steel frame behind a louvred grille."""
    m = H.model("vent", "prop", LAYOUT)
    b = Mesh()
    w, h = 0.8, 0.62
    b.merge(box(w - 0.08, h - 0.08, 0.02, "rubber", center=(0.0, 0.06 + h / 2, 0.02)))
    for y in (0.06 + 0.03, 0.06 + h - 0.03):
        b.merge(box(w, 0.06, 0.06, "steel", center=(0.0, y, 0.03)))
    for x in (-1, 1):
        b.merge(box(0.06, h, 0.06, "steel", center=(x * (w - 0.06) / 2, 0.06 + h / 2, 0.03)))
    m.add("body", b)
    g = Mesh()
    for k in range(7):
        g.merge(box(w - 0.12, 0.035, 0.03, "metal", center=(0.0, 0.03 + 0.07 * k, 0.0)))
    for x in (-0.3, 0.3):
        g.merge(box(0.04, h - 0.12, 0.02, "metal", center=(x, h / 2 - 0.07, -0.01)))
    m.add("grille", g, (0.0, 0.12, 0.07), parent="body")
    H.joint(m, "grille", "x", 0.0, 1.45)
    return m


def fuse_box():
    """A grey box with a lever as long as your hand, up for on."""
    m = H.model("fuse_box", "prop", LAYOUT)
    b = Mesh()
    b.merge(box(0.6, 0.8, 0.2, "plastic_grey", center=(0.0, 1.25, 0.1)))
    b.merge(box(0.52, 0.72, 0.02, "steel", center=(0.0, 1.25, 0.205)))
    b.merge(box(0.6, 0.07, 0.01, "hazard", center=(0.0, 1.6, 0.215)))
    b.merge(cylinder(0.035, 0.035, 0.75, "metal", 8, "y", (-0.18, 2.02, 0.08)))
    b.merge(cylinder(0.035, 0.035, 0.75, "metal", 8, "y", (0.18, 2.02, 0.08)))
    b.merge(box(0.05, 0.05, 0.02, "lamp_amber", center=(0.2, 1.45, 0.22)))
    b.merge(box(0.1, 0.34, 0.03, "gunmetal", center=(0.0, 1.22, 0.22)))
    m.add("body", b)
    k = Mesh()
    k.merge(box(0.05, 0.24, 0.05, "paint_red", center=(0.0, 0.12, 0.06)))
    k.merge(cylinder(0.04, 0.04, 0.12, "rubber", 8, "x", (0.0, 0.25, 0.07)))
    m.add("lever", k, (0.0, 1.22, 0.22), parent="body")
    H.joint(m, "lever", "x", 0.0, 2.4)
    return m


def light_switch():
    """A brass plate with a rocker, at hand height."""
    m = Mesh()
    m.merge(box(0.16, 0.24, 0.02, "brass", center=(0.0, 1.2, 0.01)))
    m.merge(box(0.07, 0.12, 0.03, "white_paint", center=(0.0, 1.2, 0.025)))
    return H.one("light_switch", m, "prop", LAYOUT)


def beam_post():
    """A slim post with three lenses: one shines its beams at another's."""
    m = Mesh()
    m.merge(cylinder(0.11, 0.13, 0.05, "gunmetal", 10, "y", (0.0, 0.025, 0.0)))
    m.merge(box(0.12, 1.35, 0.12, "panel_dark", center=(0.0, 0.72, 0.0)))
    m.merge(box(0.14, 0.04, 0.14, "steel", center=(0.0, 1.41, 0.0)))
    for y in (0.35, 0.8, 1.25):
        m.merge(cylinder(0.035, 0.035, 0.02, "paint_red", 10, "z", (0.0, y, 0.068)))
    return H.one("beam_post", m, "prop", LAYOUT)


def pedestal():
    """A marble stand with a velvet cushion on it."""
    m = Mesh()
    m.merge(box(0.6, 0.1, 0.6, "marble", center=(0.0, 0.05, 0.0)))
    m.merge(box(0.44, 0.78, 0.44, "marble", center=(0.0, 0.49, 0.0)))
    m.merge(box(0.54, 0.08, 0.54, "marble", center=(0.0, 0.92, 0.0)))
    m.merge(box(0.4, 0.07, 0.4, "velvet", center=(0.0, 0.995, 0.0)))
    out = H.one("pedestal", m, "prop", LAYOUT)
    asm.add_socket(out, "top", (0.0, 1.03, 0.0), (0, 1, 0), part="body")
    return out


PROPS = {"camera": camera, "safe": safe, "locker": locker, "vent": vent, "fuse_box": fuse_box,
         "light_switch": light_switch, "beam_post": beam_post, "pedestal": pedestal}


def prop(variant="camera", seed=0):
    return PROPS[variant]()


def _clips(variant, seed, **params):
    from .dungeon import _joint_frames
    return _joint_frames(prop(variant, seed))


register("security", "prop", prop, list(PROPS), ("security", "modern", "stealth", "interior"), LAYOUT, clips=_clips)
