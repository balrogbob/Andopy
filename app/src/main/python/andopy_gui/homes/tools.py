"""A builder.Builder's tools in somebody's hands, for a game that's walked about in: by the mouse or the middle of the
picture on a screen, and by both hands in a headset, with the tools' window on the left arm.

    class Game(Tools):
        def __init__(self, view):
            self.builder, self.panel = ..., ...           # builder.Builder, panel.Panel
            self._tools()
    self.use_tool(f, back)                                # each frame: back: the matrix to the building's own axes

It needs: keys (controls.Controls), stage (the headset's, or None), ui (an imgui.Renderer), cam (its fov is asked for),
yaw and pitch (degrees), eye(), and _seat(), the headset's own axes in the game's (4x4)."""
import math

import numpy as np

from andopy_gui import vr
from andopy_gui.maker.modes import forward

CARD, EDGE = (470, 640), 3                               # pixels of the tools' panel, and between it and the HUD


class Tools:
    """See the module's doc."""
    _beam = _both = _mouse = None

    def _tools(self):
        self.tools = vr.Panel(None, None, 0.40, near=True)
        self.tools.arm = 0

    by_mouse = property(lambda self: self.keys.mouse and not self.keys.pads.active and self.stage is None,
                        doc="Whether the pointer's free, and the right button looks.")

    def looked(self):
        """How far the look goes, while the right button's down: pixels."""
        k = self.keys
        p, was = k.pointer, self._mouse
        self._mouse = p if k.down(3) else None
        k.look()
        return (0.0, 0.0) if was is None or self._mouse is None else (p[0] - was[0], p[1] - was[1])

    def use_tool(self, f, back, typing=False):
        """The tool, in a hand or by the mouse. f: how big the picture is (width, height)."""
        b, s, k = self.builder, self.stage, self.keys
        if s is not None:
            self._by_hand(s, back)
        else:
            free = k.mouse and not k.pads.active
            over = free and (k.pointer[0] > self._beside(f)[0] or self.ui.busy())
            eye, way = self._ray(f, *k.pointer) if free else (self.eye(), forward(self.yaw, self.pitch))
            if not over or b.busy:
                b.aim(back[:3, :3] @ eye + back[:3, 3], back[:3, :3] @ way)
            else:
                b.spot = None
            hit, down = (1, "f1")[not free], (1, "f1") if free else ("f1", )
            if k.tap(hit) and not over:
                b.press()
            elif b.busy and k.down(*down):
                b.drag()
            elif b.busy:
                b.let_go()
            if k.wheel and not over:
                b.raise_(math.copysign(b.grid or 0.05, k.wheel)) if b.tool in ("size", "move", "copy") else \
                    b.turn(int(math.copysign(1, k.wheel)))
        if not typing:
            for keys, do in ((("r", ), b.turn), (("z", ), b.undo), (("y", ), b.redo), (("delete", ), b.remove)):
                if k.tap(*keys):
                    do()

    def _ray(self, f, x, y):
        t = math.tan(math.radians(self.cam.fov) / 2)
        u, v = (2 * x / f.width - 1) * t * f.width / f.height, (1 - 2 * y / f.height) * t
        z = np.asarray(forward(self.yaw, self.pitch), float)
        right = np.cross(z, (0.0, 1.0, 0.0))
        right /= np.linalg.norm(right)
        way = z + right * u + np.cross(right, z) * v
        return self.eye(), way / np.linalg.norm(way)

    def _hand(self, h):
        """A hand's matrix on the street: it points along its -z."""
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = h.aim.R, h.grip.p
        return self._seat() @ m

    def _by_hand(self, s, back):
        """The right hand has the tool: its trigger uses it, A turns, B undoes. A grip takes hold of what's there; both
        make it bigger or smaller."""
        b, right = self.builder, s.hands[1]
        if right.here:
            right.steers, right.shape = True, "point"
            s.world.stick(right.stick[0])
        m = [back @ self._hand(h) if h.here else None for h in s.hands]
        held = b._held is not None and b._held["by"] == "hand"
        if held:
            i, first = self._both or (1, None)
            other = 1 - i
            if m[i] is None or "grip" not in s.hands[i].held:
                self._both = None
                b.let_go()
            else:
                s.hands[i].keeps = True
                if m[other] is not None and "grip" in s.hands[other].held:
                    far = max(0.02, float(np.linalg.norm(m[0][:3, 3] - m[1][:3, 3])))
                    if first is None:
                        self._both = i, far / b._held["size"]
                    else:
                        b.stretch(far / first)
                else:
                    self._both = i, None
                b.carry(m[i])
        else:
            for i, h in enumerate(s.hands):
                if m[i] is not None and "grip" in h.pressed and not h.busy and not b.busy:
                    if b.grab(m[i], b.tool == "copy"):
                        self._both = i, None
                        h.buzz(0.4, 0.03)
                        break
        if right.here and b._held is None or b._held is not None and b._held["by"] == "line":
            self._beam = m[1]
            b.aim(m[1][:3, 3], -m[1][:3, 2]) if m[1] is not None else None
            pointing = right.on is not None and right.on[0].near
            if "trigger" in right.pressed and not pointing and not right.busy:
                if b.press():
                    right.buzz(0.4, 0.02)
            elif b.busy and "trigger" in right.held:
                b.drag()
            elif b.busy:
                b.let_go()
        else:
            self._beam = None
        if "first" in right.pressed:
            b.turn()
        if "second" in right.pressed:
            b.undo()

    def _on_arm(self, s):
        """The tools, on the left arm."""
        h, tall = s.hands[0], min(CARD[1], s.size[1])
        self.tools.area = s.size[0] + EDGE, 0, s.size[0] + CARD[0], tall
        self.tools.shown = h.here
        if h.here:
            at = h.grip.p + np.array((0.0, 0.30, 0.0))
            to = s.head.p - at
            yaw = math.degrees(math.atan2(to[0], to[2]))
            tilt = math.degrees(math.atan2(to[1], math.hypot(to[0], to[2])))
            self.tools.at = vr.place(at, yaw, -tilt * 0.8)
        s.strip, s.more = CARD[0], [self.tools]

    def _beside(self, f):
        em = max(14.0, min(f.height / 38, f.width / 62))
        wide = min(em * 23, f.width * 0.45)
        return f.width - wide - em * 0.6, em * 0.6, wide, min(f.height - 1.2 * em, em * 42), em
