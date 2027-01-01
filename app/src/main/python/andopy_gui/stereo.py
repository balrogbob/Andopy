"""Any 3D game in a headset, as it is: its world all round the player, for andopy_gui.vr (see that for how to use it).

A game draws its world once, into the left eye, and what it told GL is kept and told again for the right one, with that
eye's lens: a game's own work is only done once a frame. Its HUD and menus (what's drawn by Dear ImGui, or with no
perspective) go to the canvas, on glasses that go along with the head; in a cockpit it's on the glass before the seat
and stays there, to be glanced at. Either way it's a little below what's straight ahead: scene.middle(w, h) is where
that is on the canvas (for crosshairs), and what the camera's matrices mark is over what it marks.

The head looks out of the game's own scene.Camera: view_matrix() and projection_matrix() give what the player sees, so
what a game marks on its screen, and what it finds under a finger, are where they should be. Which kind of camera it
is says how the head goes with it:

    inside    the eyes of somebody on foot (its target is right in front of it): the player's own. The game's aim
              follows the head, the right stick turns it, and the horizon stays level.
    riding    a camera that banks (its up isn't always up): a cockpit, that carries the head along.
    outside   one that looks on from afar. Its yaw's kept, a little of its slope is taken away, and a wide battlefield
              is a model on a table: the farther away it looks from, the smaller the world.

A game may say so itself: camera.kind = "inside". camera.scale is how many of its metres are one of the player's, and
camera.ground, for one on foot where up isn't always up (a deck of a ship that rolls): a 3x3 matrix, which way what they
stand on is turned; without it, it's worked out from the camera's up as they go along.
camera.tall is how high the eyes are over the feet (1.6 unless it's said), for the player's own body (body.py), and
camera.body = False leaves that out. camera.hands = False leaves the player's hands out, for a game that draws arms of
its own. Only somebody seen from the inside has hands to begin with: in a view from behind or above they come up when
there's something for them to do (a menu, a panel to point at, a thing that's held), or with camera.hands = True, as in
a cockpit with levers to take.
"""

import contextlib
import ctypes
import math

import numpy as np

from andopy_gui import _platform, ears, scene

__all__ = ["World", "wide"]

FOV = 43.0                                               # the glasses': degrees from top to bottom, if the player
                                                         # hasn't said (vr.settings' "glasses"): lenses blur farther out
LOW, AWAY = 0.16, 2.0                                    # how far below the middle they are, in their own heights; and
                                                         # how far off
WIDE = 118.0                                             # what may be in view of either eye, if that isn't known
SEES = 1.2, 1.0                                          # how much of the view marks may be in, each way from the
                                                         # middle: tangents
FAR = 30.0                                               # and how far off they are in a cockpit; else as the HUD is
ASIDE = 10000.0                                          # where theirs begins, in a cockpit, in ImGui's pixels
SPARE = 0.05                                             # so much farther aside than the eyes see: tangents
STEP = 30.0                                              # degrees a push of the stick turns, by steps
SWEEP = 140.0                                            # or a second, smoothly
EASY = 25.0                                              # degrees of an outside camera's slope that are taken away

_STATE = """glUseProgram glBindVertexArray glBindBuffer glBindBufferBase glBindBufferRange glBindTexture glActiveTexture
glBindSampler glDisable glBlendFunc glBlendFuncSeparate glBlendEquation glBlendEquationSeparate glBlendColor glDepthFunc
glDepthMask glDepthRangef glColorMask glCullFace glFrontFace glPolygonOffset glLineWidth glStencilFunc glStencilMask
glStencilOp glStencilFuncSeparate glStencilMaskSeparate glStencilOpSeparate glEnableVertexAttribArray
glDisableVertexAttribArray glVertexAttribDivisor glVertexAttrib1f glVertexAttrib2f glVertexAttrib3f glVertexAttrib4f
glUniform1f glUniform2f glUniform3f glUniform4f glUniform1i glUniform2i glUniform3i glUniform4i glUniform1ui
glUniform2ui glUniform3ui glUniform4ui""".split()
_DRAWS = """glDrawArrays glDrawElements glDrawArraysInstanced glDrawElementsInstanced glDrawRangeElements""".split()
_ARRAYS = {"glUniform1fv": (1, "f"), "glUniform2fv": (2, "f"), "glUniform3fv": (3, "f"), "glUniform4fv": (4, "f"),
           "glUniform1iv": (1, "i"), "glUniform2iv": (2, "i"), "glUniform3iv": (3, "i"), "glUniform4iv": (4, "i"),
           "glUniform1uiv": (1, "I"), "glUniform2uiv": (2, "I"), "glUniform3uiv": (3, "I"), "glUniform4uiv": (4, "I")}
_MATRICES = {"glUniformMatrix2fv": 4, "glUniformMatrix3fv": 9}
_LATER = ["glDelete" + k for k in ("Buffers", "Textures", "Framebuffers", "Renderbuffers", "VertexArrays", "Program",
                                   "Samplers")]
_ASKS = ("glGetIntegerv", "glReadPixels", "glBlitFramebuffer", "glCopyTexImage2D", "glCopyTexSubImage2D",
         "glClearBufferfv", "glClearBufferiv", "glClearBufferuiv", "glClearBufferfi", "glCheckFramebufferStatus",
         "glFramebufferTexture2D", "glFramebufferRenderbuffer", "glDrawBuffers", "glReadBuffer",
         "glInvalidateFramebuffer")

_BOTH = {"pv", "view_projection", "mvp", "model_view", "view_proj", "model_view_projection"}     # a lens and more
_BACK = {"inv_pv", "inverse_vp", "inv_view_projection", "back"}                  # from the screen to the world


def wide(projection):
    """A projection to tell what's in view with: what isn't needn't be drawn. In a headset it's one that both eyes'
    views are in, and not much else, so that telling once does for the two of them."""
    if scene.through is None:
        return projection
    m = np.array(projection, float)
    if m[3, 2] == 0:
        return projection
    left, right, up, down, back = scene.through.both_eyes()
    m[0, :3] = 2 / (right - left), 0.0, (right + left) / (right - left)
    m[1, :3] = 0.0, 2 / (up - down), (up + down) / (up - down)
    m[:, 3] -= back * m[:, 2] * (m[:, 3] == 0)           # (from a little behind the eyes; as near and far as it was)
    through = scene.through                              # (in a cockpit the view's the seat's, not the head's)
    m[:, :3] = m[:, :3] @ through.stage.head.R.T @ through.looks.R
    return m


def _settings():
    from andopy_gui import vr
    return vr.settings()


def _lens(m):
    """Whether a matrix is a perspective projection and nothing else."""
    return m[3, 2] == -1 and m[3, 3] == 0 and m[3, 0] == 0 and m[3, 1] == 0 and m[0, 1] == 0 and m[1, 0] == 0


def _copied(value, count, kind):
    """What a GL call was given, kept: the program may use its own again."""
    if value is None or isinstance(value, int):
        return value
    if isinstance(value, np.ndarray):
        return np.array(value, order="C")
    if isinstance(value, (bytes, str)):
        return value
    try:
        return bytes(memoryview(value))
    except TypeError:
        size = {"f": 4, "i": 4, "I": 4, "b": 1}[kind] * count
        return ctypes.string_at(ctypes.cast(value, ctypes.c_void_p), size)


def _matrix(count, turned, value):
    """A 4x4 uniform as numpy has it, or None if it's an array of them."""
    if count != 1:
        return None
    m = np.asarray(value, np.float32) if isinstance(value, np.ndarray) else \
        np.frombuffer(_copied(value, 16, "f"), np.float32)
    m = m.reshape(4, 4)
    return m if turned else m.T


def _yaw_of(ahead):
    """Degrees, counterclockwise from -z as seen from above."""
    return math.degrees(math.atan2(-ahead[0], -ahead[2]))


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def _about_y(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def _about_x(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


class World:
    """The world of a game that wasn't made for a headset, round the player: a vr.Stage has one."""

    def __init__(self, stage):
        self.stage = stage
        self.want = True                                 # inside the game; else it's on the big screen
        self.on = False                                  # whether it had a world to show, in the last frame
        self.scale, self.kind = 1.0, "outside"
        self.hands = True
        self.body, self.tall, self.sunk, self.sits = True, 1.6, 0.0, False       # (see body.py)
        self.at = np.zeros(3)                            # where the camera says it is
        self.axes = np.eye(3)                            # and which way those axes lie, in the picture
        self.ground = np.eye(3)                          # how what the player stands on is turned
        self.origin = np.eye(4)                          # from the player's seat to the game's world
        self.lens = None                                 # the last projection a Camera gave
        self.base = None                                 # inside: which way the seat faces (yaw, degrees)
        self._programs, self._ops, self._later = {}, [], []
        self._live, self._raw, self._wrapped = False, {}, None
        self._turned = self._aim = self._raws = None
        self._gain = [None, None]
        self._sent, self._saw = None, None
        self._stick = 0
        self.armed = None                                # which hand has a weapon in it (carry()), 0 or 1
        self._arming = None                              # the same, for the frame that's being drawn
        self.both = False                                # the other hand's on the weapon too: they aim it together
        self._fits, self._fitting = (None, None), (None, None)   # where hands are on it (fits())
        self._swung, self._ready = [0.0, 0.0], [True, True]
        self.fov, self._cut = FOV, False                 # the glasses'; whether the game has a scissor on
        self.low = LOW

    # ------------------------------------------------------------------ a weapon in the hand
    def carry(self, side=1, swings=False):
        """While the game draws, seen from the inside: a weapon goes in this hand. Where to put it (a 4x4 matrix
        in the game's world, -z the way the hand points), or None if there's no hand to put it in. From then on the
        player's aim is the hand's, not the head's. swings: a swing of the hand is a pull of its trigger too."""
        if not self.on or self.kind != "inside" or self._where == "away" or abs(self.scale - 1.0) > 0.01:
            return None
        h = self.stage.hands[side]
        if not h.here or h.keeps:
            return None
        self._arming = side, swings
        return self.origin @ self.pose(side)

    def fits(self, hand=None, other=None):
        """After carry(): how hands lie on the weapon, from the matrix it gave: 4x4 matrices in the middle of what
        each holds, +Y along it to the thumb and +Z ahead over the knuckles. hand: the one it's in, to draw it there;
        other: where the other one can take hold too, with its grip: then the weapon points from hand to hand."""
        self._fitting = hand, other

    def pose(self, side):
        """Where a hand is and which way it points, as a 4x4 matrix in the player's room: by both, if both have the
        weapon."""
        h = self.stage.hands[side]
        m = h.grip.matrix
        m[:3, :3] = h.aim.R
        if self.both and side == self.armed:
            at = self._fits[1][:3, 3]
            was, now = h.aim.R @ at, self.stage.hands[1 - side].grip.p - h.grip.p
            far, long = float(np.linalg.norm(at)), float(np.linalg.norm(now))
            if far > 0.11 and long > 0.05:               # (a pistol's is only a second hand round the first)
                was, now = was / far, now / long
                v, c = np.cross(was, now), float(was @ now)
                if c > -0.9:
                    k = np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])
                    m[:3, :3] = (np.eye(3) + k + k @ k / (1.0 + c)) @ m[:3, :3]
        if self.heavy is not None and side == self.armed:
            m[:3, :3] = self.heavy
        return m

    def on_weapon(self, side):
        """Where to draw a hand that's on the weapon, as fits() has it but in the player's room, or None."""
        if self.armed is None or side != self.armed and not self.both:
            return None
        lies = self._fits[0 if side == self.armed else 1]
        return None if lies is None else self.pose(self.armed) @ lies

    def _together(self):
        """Whether the other hand is on the weapon: it takes hold where it's meant to, with a squeeze."""
        was, self.both = self.both, False
        if not self.on or self.armed is None or self._fits[1] is None or self.stage._menus:
            return
        a, b = self.stage.hands[self.armed], self.stage.hands[1 - self.armed]
        if not a.here or not b.here or a.keeps or a.busy or b.busy and not was:
            return
        near = float(np.linalg.norm((self.pose(self.armed) @ self._fits[1])[:3, 3] - b.grip.p))
        if was:
            self.both = self.lets or "grip" in b.held and near < 0.5
        elif "grip" in b.pressed and near < 0.17:
            self.both = True
            b.buzz(0.35, 0.03)
        if self.both:                                    # (it's not for anything else, meanwhile)
            b.busy = b.clasps = True
            b.pressed.discard("grip")

    def aim(self):
        """Which way the game has the player aim, from the seat: a direction. None if it's not by hand."""
        if self.armed is None or self.base is None or self._raws is None:
            return None
        return _about_y(self._raws[0] - self.base) @ _about_x(self._raws[1]) @ np.array([0.0, 0.0, -1.0])

    def swing(self, side):
        """Whether this hand is in the middle of a blow."""
        h, now = self.stage.hands[side], self.stage.time
        if self.armed != side or not self._swings or not h.here or self.stage.blows.on:
            return False
        fast = float(np.linalg.norm(h.speed + np.cross(h.turning, h.aim.R @ np.array([0.0, 0.0, -0.5]))))
        if fast > 4.0 and self._ready[side]:
            self._ready[side], self._swung[side] = False, now
        elif fast < 1.5:
            self._ready[side] = True
        return 0 <= now - self._swung[side] < 0.08

    _swings = False
    heavy = None                                         # how a weapon's turned that comes after the hand: 3x3
    lets = None                                          # (the string of a bow that's just been let go of)

    def walk(self, x, y):
        """The left stick while a hand aims: ahead is where the player looks, though the game goes by the aim."""
        if self.armed is None or self._raws is None or self.base is None:
            return x, y
        d = math.radians(self.base + _yaw_of(-self.stage.head.R[:, 2]) - self._raws[0])
        return x * math.cos(d) - y * math.sin(d), y * math.cos(d) + x * math.sin(d)

    # ------------------------------------------------------------------ the camera
    def view(self, camera, m):
        """What a Camera's view_matrix() gives: the game's own, m, seen from the player's head."""
        if self._where == "away" or not self._whole:
            return m
        head = self.stage.head
        m = np.asarray(m, float)
        R, at = m[:3, :3], -m[:3, :3].T @ m[:3, 3]
        ahead, up = -R[2], np.asarray(camera.up, float)
        far = float(np.linalg.norm(np.asarray(camera.target, float) - np.asarray(camera.position, float)))
        kind = getattr(camera, "kind", None)
        if kind is None:
            if abs(up[0]) + abs(up[2]) > 1e-3 * abs(up[1]) or up[1] < 0:
                camera.rides = True
            kind = "riding" if getattr(camera, "rides", False) else "inside" if far < 1.6 else "outside"
        if kind != "riding":                             # (as if its up were up)
            if not self._cams:
                self._stand(up, getattr(camera, "ground", None))
            ahead = self.ground.T @ ahead
        scale = getattr(camera, "scale", None) or (max(1.0, far / 5.0) if kind == "outside" else 1.0)
        if not self._cams:                               # the first is the one that says
            self.stage.blink.walks = getattr(camera, "blinks", True)
            place = np.array(at if getattr(camera, "at", None) is None else camera.at, float)
            axes = getattr(camera, "axes", None)
            self.axes = np.eye(3) if axes is None else np.asarray(axes, float)
            self._apart = at, self.stage.blink.seen(place) if kind == "inside" else np.zeros(3)
            self.kind, self.scale = kind, float(scale)
            hands = getattr(camera, "hands", None)
            self.hands = kind == "inside" if hands is None else hands
            self.body = getattr(camera, "body", None) is not False
            self.tall = float(getattr(camera, "tall", None) or 1.6)
            self.sunk, self.sits = float(getattr(camera, "sunk", 0.0)), bool(getattr(camera, "sits", False))
            self.at = place + self.axes.T @ self._apart[1]
            self._raws = _yaw_of(ahead), math.degrees(math.asin(max(-1.0, min(1.0, ahead[1]))))
        self._cams += 1
        if np.abs(at - self._apart[0]).max() < 0.01:     # (the player's eyes: not some other view)
            at = at + self._apart[1]
        if kind == "inside":
            level = _about_y(self.base if self.base is not None else self._raws[0] - _yaw_of(-head.R[:, 2]))
        elif kind == "outside":
            slope = math.degrees(math.asin(max(-1.0, min(1.0, ahead[1]))))
            level = _about_y(_yaw_of(ahead)) @ _about_x(math.copysign(max(0.0, abs(slope) - EASY), slope))
        else:
            level = R.T
        if kind != "riding":
            level = self.ground @ level
        if self._cams == 1:
            self.origin[:3, :3], self.origin[:3, 3] = level * scale, at
        turn = level @ self.looks.R
        out = np.eye(4)
        out[:3, :3] = turn.T
        out[:3, 3] = -turn.T @ (at + level @ head.p * scale)
        return out.astype(np.float32)

    def _stand(self, up, ground):
        if ground is not None:
            self.ground = np.asarray(ground, float)
            return
        up = up / max(1e-9, float(np.linalg.norm(up)))
        if up[1] > 1.0 - 1e-7:
            self.ground = np.eye(3)
            return
        was = self.ground[:, 1]                          # carried along, the shortest way from the last
        c = float(was @ up)
        if c > 1.0 - 1e-12:
            return
        if c < -0.99:
            was, self.ground, c = np.array([0.0, 1.0, 0.0]), np.eye(3), float(up[1])
            if c < -0.99:
                self.ground = np.diag([1.0, -1.0, -1.0])
                return
        v = np.cross(was, up)
        k = np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])
        q, r = np.linalg.qr((np.eye(3) + k + k @ k / (1.0 + c)) @ self.ground)
        self.ground = q * np.sign(np.diag(r))

    def projection(self, camera, aspect, m):
        """What its projection_matrix() gives: the glasses' own, so that marks on them are where things are."""
        if self._where == "away" or not self._whole:
            return m
        self.lens = self.glass(scene.perspective(self.fov, aspect, camera.near, camera.far))
        return self.lens

    @property
    def looks(self):
        """The pose a game's view is from, in the seat's space: the head's; in a cockpit, only its place, for there it's
        the glass that's looked through (each eye still sees where it looks)."""
        head = self.stage.head
        return head if self.kind != "riding" else type(head)(head.p, np.eye(3))

    def glass(self, m):
        """A projection of the glasses' width, as it is from where the head is to where they are."""
        m, high = np.array(m), 2.0 * self.low
        if self.kind == "riding":
            p, half = self.stage.head.p, math.tan(math.radians(self.fov / 2))
            near = max(0.5, AWAY + float(p[2])) / AWAY
            m[0, 0], m[1, 1] = m[0, 0] * near, m[1, 1] * near
            m[0, 2] = -float(p[0]) / (AWAY * half) * m[0, 0] / m[1, 1]
            high += float(p[1]) / (AWAY * half)
        m[1, 2] = -high
        return m

    def middle(self, w, h):
        """Where straight ahead is on a canvas so big: by the head, or in a cockpit by its nose."""
        m = self.glass(scene.perspective(self.fov, w / h))
        return (1.0 - float(m[0, 2])) * w / 2, (1.0 + float(m[1, 2])) * h / 2

    def panel(self):
        """Where the glasses are, from the head; or in a cockpit the glass, from the seat."""
        out = np.eye(4)
        out[:3, 3] = 0.0, -2.0 * self.low * AWAY * math.tan(math.radians(self.fov / 2)), -AWAY
        return out

    # ------------------------------------------------------------------ marks over what's in the world
    def sights(self):
        """scene.sights() here. The marks have a picture of their own as wide as the view, that goes with the head. On
        foot it's the HUD's own, carried on past its edges; in a cockpit it's apart from what's on the glass."""
        self._marking = True
        if self._sights is None:
            (w, h), t = self.stage.size, math.tan(math.radians(self.fov / 2))
            per, turn = h / 2 / t, None
            if self.kind == "riding":
                x, y, turn = ASIDE + SEES[0] * per, ASIDE + SEES[1] * per, self.stage.head.R.T
                pins = x - 0.62 * per, y - 0.42 * per, x + 0.62 * per, y + 0.42 * per
            else:
                (x, y), pins = self.middle(w, h), (0, 0, w, h)
            left, right, up, down, _ = self.both_eyes()
            a, b = max(left, -SEES[0]), min(right, SEES[0])
            rect = x + a * per, y - min(up, SEES[1]) * per, x + b * per, y - max(down, -SEES[1]) * per
            self._sights = scene.Sights((x, y), per, rect, pins, turn)
        return self._sights

    _sights, _marking, _sheet = None, False, None

    def _ready_sheet(self):
        """Before a frame: the picture the marks go in, if there were any in the last."""
        self._sights, was, self._marking = None, self._marking, False
        if not was:
            return
        per = self.stage.size[1] / 2 / math.tan(math.radians(self.fov / 2))
        size = [int(2 * s * per) for s in SEES]
        k = min(1.0, (2500 if _platform.desktop() else 1400) / size[0])
        size = [int(n * k) for n in size]
        if self._sheet is None or [self._sheet.width, self._sheet.height] != size:
            if self._sheet is not None:
                self._sheet.delete()
            self._sheet = scene.RenderTarget(*size)

    def marks(self, data, draw):
        """After ImGui's drawn on the canvas: once more, with what's beside it. data: its ImDrawData."""
        self.marked = None
        if not self._marking or self._sheet is None or self._sights is None or not (self._live or self.on):
            return
        g, raw, S, c, s = self.stage._g, self._raw, self._sights, self.stage.canvas, self._sheet
        half = [n * S.per for n in SEES]
        was = [(v.x, v.y) for v in (data.display_pos, data.display_size, data.framebuffer_scale)]
        x, y = S.middle[0] - half[0], S.middle[1] - half[1]
        k = s.width / (2 * half[0])
        self.flat(lambda: None)
        raw["glBindFramebuffer"](g.GL_FRAMEBUFFER, s.fbo)
        raw["glDisable"](g.GL_SCISSOR_TEST)
        raw["glColorMask"](True, True, True, True)
        raw["glClearColor"](0.0, 0.0, 0.0, 0.0)
        raw["glClear"](g.GL_COLOR_BUFFER_BIT)
        for v, to in zip((data.display_pos, data.display_size, data.framebuffer_scale),
                         ((x, y), (2 * half[0], 2 * half[1]), (k, s.height / (2 * half[1])))):
            v.x, v.y = to
        try:
            self._over += 1
            draw()
        finally:
            self._over -= 1
            for v, to in zip((data.display_pos, data.display_size, data.framebuffer_scale), was):
                v.x, v.y = to
        raw["glBindFramebuffer"](g.GL_FRAMEBUFFER, s.fbo)
        if self.kind != "riding":                        # (what the HUD's own picture has, and what's beside it)
            w, h = self.stage.size
            raw["glEnable"](g.GL_SCISSOR_TEST)
            a, b = round(-x * k), round((h - y) * k)
            g.glScissor(a, s.height - b, round(w * k), round(h * k))
            raw["glClear"](g.GL_COLOR_BUFFER_BIT)
            if self.stage.beside:
                g.glScissor(a + round(w * k), 0, s.width, s.height)
                raw["glClear"](g.GL_COLOR_BUFFER_BIT)
            raw["glDisable"](g.GL_SCISSOR_TEST)
        raw["glClearColor"](*self._colour)
        raw["glBindFramebuffer"](g.GL_FRAMEBUFFER, c.fbo)
        raw["glViewport"](0, 0, *self.stage.size)
        if self._cut:                                    # (where, a game says before each of its own)
            raw["glEnable"](g.GL_SCISSOR_TEST)
        far = FAR if self.kind == "riding" else AWAY
        at = np.eye(4)
        at[2, 3] = -far
        self.marked = at, 2 * SEES[0] * far

    marked = None                                        # (where the marks' picture is, from the head, and how wide)

    # ------------------------------------------------------------------ the player's aim follows the head
    def steer(self):
        """Before the game's frame: turns whoever it is by as much as the head has turned."""
        from andopy_gui import gamepad
        self._together()
        pads, head = gamepad.layer(self.stage.view), self.stage.head
        if not (self.on and self.kind == "inside" and self._raws is not None):
            self.base, self._sweep = None, 0.0
            self._sent = self._saw = None
            return
        have, looks = self._raws, _yaw_of(-head.R[:, 2])
        if self.base is None:
            self.base = _wrap(have[0] - looks)
        by = head.R if self.armed is None else self.pose(self.armed)[:3, :3]
        yaw, pitch = _yaw_of(-by[:, 2]), math.degrees(math.asin(max(-1.0, min(1.0, -by[1, 2]))))
        area = pads._look_area() if pads.playing and not pads.pointer_play else None
        if area is None:                                 # nothing to turn it with (a menu's up): the seat stays, but
            if self._saw is not None and self._sent is None:             # for what the game turns them itself
                self.base = _wrap(self.base + have[0] - self._saw[0])
            self._sent, self._saw = None, have
            return
        s = pads._scale()
        if self._sent is not None:                       # how far a push of the look turned it: a game's own say
            for k in (0, 1):
                moved = _wrap(have[k] - self._saw[k])
                if abs(self._sent[k]) > 2.0 * s:
                    gain = moved / self._sent[k]
                    if 0.02 < abs(gain) * s < 2.0:
                        self._gain[k] = gain if self._gain[k] is None else self._gain[k] * 0.6 + gain * 0.4
        push, now = self._stick, _wrap(self.base + yaw)
        if push:
            self.base, now = _wrap(self.base - push * STEP), _wrap(now - push * STEP)
            self._stick = 0
        elif self._sweep:                                # (as fast as it's pushed, for as long)
            by = self._sweep * SWEEP * min(0.05, self.stage.took)
            self.base, now = _wrap(self.base - by), _wrap(now - by)
        off = _wrap(now - have[0]), pitch - have[1]
        if abs(off[0]) > 50.0 and not push and self._sent is not None and abs(self._sent[0]) < 1.0:
            self.base = _wrap(self.base + have[0] - self._saw[0])        # the game has turned them itself
            off = 0.0, off[1]
        gain = [g if g is not None else -0.3 / s for g in self._gain]
        sent = [o / g if abs(o) > 0.05 else 0.0 for o, g in zip(off, gain)]
        area.pad_move(*sent)
        self._sent, self._saw = sent, have

    def stick(self, x):
        """The right stick, while it's this that turns the player: smoothly, or a step for each push
        (vr.settings' "steps")."""
        if not _settings().get("steps"):
            self._sweep = math.copysign(((abs(x) - 0.15) / 0.85)**1.5, x) if abs(x) > 0.15 else 0.0
            return
        self._sweep = 0.0
        way = 1 if x > 0.6 else -1 if x < -0.6 else 0 if abs(x) < 0.35 else self._held
        if way != self._held and way:
            self._stick = way
        self._held = way

    _held, _sweep = 0, 0.0

    # ------------------------------------------------------------------ a frame
    _where, _whole, _cams = "canvas", True, 0

    def begin(self, eyes):
        """From here on the game draws. eyes: the two, or () if there's nothing to be seen."""
        self._eyes_, self._ops, self._cams, self._live, self._both = eyes, [], 0, False, None
        self._where, self._whole, self._clear, self._program = "canvas", True, None, 0
        self.marked = None
        self._over, self._cut = 0, False
        self._arming, self._fitting = None, (None, None)
        self.fov = min(60.0, max(30.0, float(_settings().get("glasses", FOV))))
        self.low = min(0.4, max(0.0, float(_settings().get("low", LOW))))
        if not self.want or len(eyes) != 2:
            self.on, ears.seat = False, None
            return
        self._ready_sheet()
        if self._wrapped is None:
            self._wrap_all()
        g = self.stage._g
        self._baseline()
        scene.through = self
        g.__dict__.update(self._wrapped)
        self._batch.__dict__.update(self._batched)

    def finish(self):
        """The game has drawn. Whether there's a world in the eyes (then draw(eye) does the right one)."""
        if scene.through is not self:
            return False
        scene.through = None
        self.stage._g.__dict__.update(self._raw)
        self._batch.__dict__.update(self._batch_raw)
        if self._where == "eye":
            self._home()
        self.on = self._live
        ears.seat = self if self.on else None
        was, now = self.armed, self._arming if self._live and self.kind == "inside" else None
        self.armed, self._swings = now if now is not None else (None, False)
        self._fits = self._fitting if now is not None else (None, None)
        if self.armed != was:
            self._sent = None                            # (the aim jumps from the head to the hand)
        if self._live:
            self.stage.eyes[0].near = self.stage.eyes[1].near = self._near_far()[0]
            self.stage.eyes[0].far = self.stage.eyes[1].far = self._near_far()[1]
        else:
            self._empty()
        return self._live

    def _empty(self):
        self._ops = []
        for f, a in self._later:
            f(*a)
        self._later = []

    def _near_far(self):
        near, far = _depths(self.lens) if self.lens is not None else (0.05, 100.0)
        return near / self.scale, far / self.scale

    def _baseline(self):
        g = self.stage._g
        for c in (g.GL_BLEND, g.GL_CULL_FACE, g.GL_SCISSOR_TEST, g.GL_STENCIL_TEST, g.GL_POLYGON_OFFSET_FILL):
            g.glDisable(c)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glDepthFunc(g.GL_LESS)
        g.glDepthMask(True)
        g.glColorMask(True, True, True, True)
        g.glBlendFunc(g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA)
        g.glBlendEquation(g.GL_FUNC_ADD)
        g.glCullFace(g.GL_BACK)
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glUseProgram(0)

    # ------------------------------------------------------------------ where it's drawn
    def _open(self):
        """The first of the world this frame: the left eye's made ready, and the canvas is only for what's flat."""
        g, raw = self.stage._g, self._raw
        self._live = True
        if self._clear is not None:
            raw["glClearColor"](0.0, 0.0, 0.0, 0.0)
            raw["glClear"](g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
            raw["glClearColor"](*self._clear[0])
        raw["glDepthMask"](True)
        raw["glDisable"](g.GL_SCISSOR_TEST)
        self.stage._ready(self._eyes_[0], (*self._clear[0][:3], 1.0) if self._clear else (0.0, 0.0, 0.0, 1.0))
        raw["glDepthMask"](self._deep)
        self._where = "eye"

    _deep = True

    def _to_eye(self):
        if self._where == "eye":
            return
        if not self._live:
            self._open()
            return
        eye, g = self._eyes_[0], self.stage._g
        self._raw["glBindFramebuffer"](g.GL_FRAMEBUFFER, self.stage._target(eye)[0])
        self._raw["glViewport"](0, 0, eye.width, eye.height)
        self._raw["glDisable"](g.GL_SCISSOR_TEST)        # (it's measured in the canvas's pixels)
        self._where = "eye"

    def _home(self):
        """Back to the canvas, as the game left it."""
        g, c = self.stage._g, self.stage.canvas
        self._raw["glBindFramebuffer"](g.GL_FRAMEBUFFER, c.fbo)
        self._raw["glViewport"](0, 0, *self.stage.size)
        if self._cut:
            self._raw["glEnable"](g.GL_SCISSOR_TEST)
        self._where = "canvas"

    def _route(self):
        """Where the next thing's drawn: True for the world, which is kept for the other eye."""
        if self._where == "away" or not self._whole or self._over:
            if self._where == "eye":
                self._home()
            return False
        kind = self._kinds(self._program)["is"]
        if kind == "flat" or (kind is None and not (self.on or self._live)):
            if self._where == "eye":
                self._home()
            return False
        self._to_eye()
        return True

    def flat(self, draw):
        """Draws something that's only ever for the canvas (Dear ImGui)."""
        if self._where == "eye":
            self._home()
        self._over += 1
        try:
            draw()
        finally:
            self._over -= 1

    # ------------------------------------------------------------------ lenses
    def _kinds(self, program):
        """What's known of a program: which of its uniforms have a lens in them, and whether it draws the world."""
        got = self._programs.get(program)
        if got is None:
            g, names = self.stage._g, {}
            if program:
                n = g.glGetProgramiv(program, g.GL_ACTIVE_UNIFORMS)
                name = ctypes.create_string_buffer(256)
                length, size, kind = ctypes.c_int(), ctypes.c_int(), ctypes.c_uint()
                for i in range(n):
                    g.glGetActiveUniform(program, i, 256, ctypes.byref(length), ctypes.byref(size),
                                         ctypes.byref(kind), name)
                    if kind.value == g.GL_FLOAT_MAT4:
                        text = name.value.decode()
                        names[g.glGetUniformLocation(program, text)] = text
            got = self._programs[program] = {"names": names, "is": None, "sky": "view_rot" in names.values()}
        return got

    def both_eyes(self):
        """What both eyes see together, from the middle of the head: tangents to the left, right, up and down of it; and
        how far behind it that's from, in the game's units, for the eyes aren't in one place."""
        if self._both is None:
            t, back = math.tan(math.radians(WIDE / 2)), 0.0
            out, R = [-t, t, t, -t], self.stage.head.R
            corners, off = [], 0.0
            for e in self._eyes_:
                left, right, up, down = e.tangents
                for x, y in ((left, up), (right, up), (left, down), (right, down)):
                    corners.append(R.T @ e.pose.R @ (x, y, -1.0))
                off = max(off, float(np.linalg.norm(e.pose.p - self.stage.head.p)))
            if corners and max(c[2] for c in corners) < -0.2:
                x, y = [c[0] / -c[2] for c in corners], [c[1] / -c[2] for c in corners]
                out = [min(x) - SPARE, max(x) + SPARE, max(y) + SPARE, min(y) - SPARE]
                back = off / max(0.3, min(map(abs, out))) + off
            self._both = (*out, back * self.scale)
        return self._both

    _both = None

    def _through(self, eye, sky=False):
        """What goes before a view from the middle of the head, for an eye."""
        m = eye.view @ self.looks.matrix
        m[:3, 3] *= 0.0 if sky else self.scale
        return m

    def _changed(self, program, loc, m, eye):
        """The matrix a uniform's to have for an eye, or None if it has no lens in it."""
        kinds = self._kinds(program)
        name = kinds["names"].get(loc, "")
        if name in _BACK:
            if self.lens is None:
                return None
            m, was = m.astype(float), self.lens.astype(float)
            if abs(m[3, 2]) > 1e-12 and not np.abs(m[3, :2]).max() > 1e-6 * abs(m[3, 2]):
                # as near and as far as the one it undoes, or the ways it gives (from the corners of the screen, and
                # evenly between them) are bent wherever an eye looks another way than the game: in a cockpit
                was[2, 3] = 1.0 / m[3, 2]
                was[2, 2] = m[3, 3] * was[2, 3]
            n, f = _depths(was)
            lens = eye.projection(n, f) @ self._through(eye, True) @ np.linalg.inv(was)
            return m @ np.linalg.inv(lens)
        if name in _BOTH:
            if self.lens is None or not np.abs(m[3, :3]).max() > 1e-6:
                return None
            n, f = _depths(self.lens)
            return eye.projection(n, f) @ self._through(eye) @ np.linalg.inv(self.lens.astype(float)) @ m
        if _lens(m):
            return eye.projection(*_depths(m)) @ self._through(eye, kinds["sky"])
        return None

    # ------------------------------------------------------------------ what GL is told, kept
    def _wrap_all(self):
        from andopy_gui.gl import batch
        g, W = self.stage._g, {}
        raw = {k: v for k, v in g.__dict__.items() if k.startswith("gl") and callable(v)}
        world = self

        def state(f):
            def call(*a):
                world._ops.append((f, a))
                return f(*a)
            return call

        def draws(f):
            def call(*a):
                if world._route():
                    world._ops.append((f, a))
                return f(*a)
            return call

        def arrays(f, each, kind):
            def call(loc, count, value):
                world._ops.append((f, (loc, count, _copied(value, count * each, kind))))
                return f(loc, count, value)
            return call

        def matrices(f, each):
            def call(loc, count, turned, value):
                world._ops.append((f, (loc, count, turned, _copied(value, count * each, "f"))))
                return f(loc, count, turned, value)
            return call

        def later(f):
            def call(*a):
                world._later.append((f, a))
            return call

        def asks(f):
            def call(*a):
                if world._where == "eye":
                    world._home()
                return f(*a)
            return call

        for name in _STATE:
            if name in raw:
                W[name] = state(raw[name])
        for name in _DRAWS:
            if name in raw:
                W[name] = draws(raw[name])
        for name, (each, kind) in _ARRAYS.items():
            if name in raw:
                W[name] = arrays(raw[name], each, kind)
        for name, each in _MATRICES.items():
            if name in raw:
                W[name] = matrices(raw[name], each)
        for name in _LATER:
            if name in raw:
                W[name] = later(raw[name])
        for name in _ASKS:
            if name in raw:
                W[name] = asks(raw[name])

        def glUseProgram(p):
            world._program = p
            world._ops.append((raw["glUseProgram"], (p,)))
            raw["glUseProgram"](p)

        def glDepthMask(on):
            world._deep = on
            world._ops.append((raw["glDepthMask"], (on,)))
            raw["glDepthMask"](on)

        def glEnable(cap):
            if cap == g.GL_SCISSOR_TEST:                 # (it's measured in the canvas's pixels: not for an eye)
                world._cut = True
                if world._where == "eye":
                    return
            else:
                world._ops.append((raw["glEnable"], (cap,)))
            raw["glEnable"](cap)

        def glDisable(cap):
            if cap == g.GL_SCISSOR_TEST:
                world._cut = False
            else:
                world._ops.append((raw["glDisable"], (cap,)))
            raw["glDisable"](cap)

        def glUniformMatrix4fv(loc, count, turned, value):
            f, p, m = raw["glUniformMatrix4fv"], world._program, _matrix(count, turned, value)
            if m is None:
                world._ops.append((f, (loc, count, turned, _copied(value, count * 16, "f"))))
                return f(loc, count, turned, value)
            new = None
            if world._where != "away" and world._whole:
                kinds = world._kinds(p)
                if loc in kinds["names"]:
                    new = world._changed(p, loc, m, world._eyes_[0])
                    if new is not None:
                        kinds["is"] = "world"
                    elif abs(m[3, 3] - 1) < 1e-6 and not np.abs(m[3, :3]).max() and _flat(kinds["names"][loc]):
                        kinds["is"] = "flat"
            if new is None:
                keep = np.array(m, np.float32)
                world._ops.append((f, (loc, 1, True, keep)))
                return f(loc, 1, True, keep)
            world._ops.append((None, (p, loc, np.array(m), world.lens)))
            return f(loc, 1, True, np.ascontiguousarray(new, np.float32))

        def glBufferData(target, *a):
            size = a[0] if len(a) == 3 else None
            data = a[-2]
            keep = _copied(data, size or 0, "b") if data is not None and not isinstance(data, int) else data
            world._ops.append((raw["glBufferData"], (target, *a[:-2], keep, a[-1])))
            return raw["glBufferData"](target, *a)

        def glBufferSubData(target, at, *a):
            keep = _copied(a[-1], a[0] if len(a) == 2 else 0, "b")
            world._ops.append((raw["glBufferSubData"], (target, at, *a[:-1], keep)))
            return raw["glBufferSubData"](target, at, *a)

        def glVertexAttribPointer(*a):
            world._ops.append((raw["glVertexAttribPointer"], a))
            return raw["glVertexAttribPointer"](*a)

        def glBindFramebuffer(target, fbo):
            c = world.stage.canvas.fbo
            if fbo in (0, c):
                world._where, fbo = "canvas", c
            else:
                world._where = "away"
            return raw["glBindFramebuffer"](target, fbo)

        def glViewport(x, y, w, h):
            if world._where == "away":
                return raw["glViewport"](x, y, w, h)
            world._whole = (x, y, w, h) == (0, 0, *world.stage.size)
            if world._where == "eye":
                if world._whole:
                    return None
                world._home()
            return raw["glViewport"](x, y, w, h)

        def glClearColor(*a):
            world._colour = a
            world._ops.append((raw["glClearColor"], a))
            return raw["glClearColor"](*a)

        def glClear(mask):
            if world._where == "away" or not world._whole or world._over:
                return raw["glClear"](mask)
            if not world._live:                          # it may be a world's, or only a menu's
                if mask & g.GL_COLOR_BUFFER_BIT:
                    world._clear = (tuple(map(float, world._colour)), mask)
                return raw["glClear"](mask)
            world._to_eye()
            world._ops.append((world._cleared, (mask,)))
            world._now = world._eyes_[0]
            return world._cleared(mask)

        for f in (glUseProgram, glDepthMask, glEnable, glDisable, glUniformMatrix4fv, glBufferData, glBufferSubData,
                  glVertexAttribPointer, glBindFramebuffer, glViewport, glClearColor, glClear):
            W[f.__name__] = f
        self._wrapped, self._raw = W, {k: raw[k] for k in W if k in raw}

        # what's drawn a whole list at a time, in native code
        lists, parts = batch.draw_list, batch.draw_parts

        def draw_list(vaos, indices, transforms=None, transform_loc=-1):
            if world._route():
                t = np.array(transforms, np.float32) if transforms is not None else None
                world._ops.append((lists, (list(vaos), list(indices), t, transform_loc)))
            return lists(vaos, indices, transforms, transform_loc)

        def draw_parts(vaos, indices, base, poses, locals_, pv, *rest):
            if not world._route() or world.lens is None:
                return parts(vaos, indices, base, poses, locals_, pv, *rest)
            keep = [np.array(a) if isinstance(a, np.ndarray) else a for a in (vaos, indices, base, poses, locals_)]
            world._ops.append((parts, (*keep, _Lens(pv, world.lens), *(np.array(r) for r in rest))))
            return parts(vaos, indices, base, poses, locals_, world._pv(pv, world.lens, world._eyes_[0]), *rest)

        self._batch, self._batch_raw = batch, {"draw_list": lists, "draw_parts": parts}
        self._batched = {"draw_list": draw_list, "draw_parts": draw_parts}

    _colour = (0.0, 0.0, 0.0, 0.0)

    def _pv(self, pv, lens, eye):
        n, f = _depths(lens)
        return (eye.projection(n, f) @ self._through(eye) @ np.linalg.inv(lens.astype(float)) @ pv).astype(np.float32)

    @contextlib.contextmanager
    def unseen(self):
        """GL calls that are none of the game's: they aren't kept for the other eye."""
        kept = scene.through is self
        if kept:
            self.stage._g.__dict__.update(self._raw)
        try:
            yield
        finally:
            if kept:
                self.stage._g.__dict__.update(self._wrapped)

    def _cleared(self, mask):
        g = self.stage._g
        self._raw["glClear"](mask)
        if mask & g.GL_DEPTH_BUFFER_BIT and self._deep:
            self.stage.hide(self._now)

    def draw(self, eye, last=True):
        """The world once more, for the other eye: its framebuffer is bound and clear. last: it's not needed again."""
        g = self.stage._g
        set_, now = g.glUniformMatrix4fv, self.lens
        if self._clear is not None:
            g.glClearColor(*self._clear[0][:3], 1.0)
            g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT | g.GL_STENCIL_BUFFER_BIT)
            self.stage.hide(eye)
        self._now = eye
        self._baseline()
        for f, a in self._ops:
            if f is None:
                p, loc, m, self.lens = a
                set_(loc, 1, True, np.ascontiguousarray(self._changed(p, loc, m, eye), np.float32))
            else:
                if len(a) > 5 and type(a[5]) is _Lens:
                    a = (*a[:5], self._pv(a[5].pv, a[5].lens, eye), *a[6:])
                f(*a)
        self.lens = now
        self._baseline()
        if last:
            self._empty()


class _Lens:
    __slots__ = ("pv", "lens")

    def __init__(self, pv, lens):
        self.pv, self.lens = np.array(pv), lens


def _flat(name):
    return "proj" in name.lower() or name in _BOTH


def _depths(m):
    """A projection's near and far."""
    a, b = float(m[2, 2]), float(m[2, 3])
    near = b / (a - 1)
    return near, (b / (a + 1) if a + 1 < -1e-9 else near * 1e6)
