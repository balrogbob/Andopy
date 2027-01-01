"""Weapons worked by hand, in a headset (andopy_gui.vr): the slide, the handle or the pump of a gun is pulled with the
other hand, a bow is drawn by its string, and a scope is looked through. For any procgen.Viewmodel that has such a thing
(procibattle's "fps/gun", "fps/gear" and "fps/bow").

    w = handling.of(view)                      # None without a headset, or if the player would rather it did itself
    if w is not None:
        w.hold(hands, shots)                   # each frame: the Viewmodel, and how many shots are in it
    ...
    if w is not None and w.bow:
        if w.loosed:                           # let go of, this frame: how far it was drawn, from 0 to 1
            shoot(speed * w.loosed)
    elif trigger:
        if w is None or w.ready():             # (it clicks, if it isn't)
            shoot()
            if w is not None:
                w.fired()
    ...
    w.tell(say)                                # "Pull its slide back", the first few times: say(words)
    w.load()                                   # a clip's gone in (belt.py's "load")

A gun that's been shot empty wants a clip and then a pull at its slide or handle; one with a pump, and a sniper's bolt,
want one after each shot. Guns that have nothing to pull load as the game has them load (w.manual is False). w.hint is
what to tell the player, or "". While an eye is at a scope, w.sighted is where its line begins, in the game's world: a
shot from there goes where the cross is. The scope works in every game, asked for or not.
"""
import math

import numpy as np

__all__ = ["Works", "of", "option", "wanted"]

REACH = 0.10                                             # metres from a handle within which a squeeze takes it
DRAWN = 0.45                                             # metres a string goes back at the most
LEAST = 0.12                                             # and at the least, for an arrow to leave
EYE = 0.32                                               # how near an eye is to a scope to look through it
CONE = math.radians(17.0)                                # and how far off its line
SIZE = 640                                               # pixels of the picture in it
ZOOM = {"sniper": 6.5, "rifle": 9.0, "pistol": 13.0}     # degrees from side to side
FLIP = np.diag([-1.0, 1.0, -1.0, 1.0])

_VS = """#version 300 es
layout(location = 0) in vec3 position;
uniform mat4 at;
out vec2 spot;
void main() { spot = position.xy; gl_Position = at * vec4(position, 1.0); }
"""
_FS = """#version 300 es
precision highp float;
uniform sampler2D picture;
uniform vec2 aside;                                      // how far off its line the eye is
in vec2 spot;
out vec4 frag;
void main() {
    float r = length(spot);
    if (r > 1.0) discard;
    vec3 c = texture(picture, spot * 0.5 / 0.94 + 0.5).rgb;
    vec2 a = abs(spot);
    float w = fwidth(spot.x);
    float thick = smoothstep(0.45, 0.47, max(a.x, a.y)) * 0.014 + 0.003;
    float line = 1.0 - smoothstep(thick, thick + w, min(a.x, a.y));
    c = mix(c, vec3(0.02), line * 0.9);
    c = mix(c, vec3(0.9, 0.1, 0.05), 1.0 - smoothstep(0.012, 0.012 + w, r));
    float edge = max(r, length(spot + aside));           // the dark ring that comes in from a side
    frag = vec4(c * (1.0 - smoothstep(0.86, 0.94, edge)), 1.0);
}
"""


def wanted():
    """Whether the player works weapons by hand: they do, unless they've said otherwise."""
    from andopy_gui import vr
    return vr.settings().get("handling") is not False


def option():
    """The same, to choose, in an ImGui window (vr.likes() has it)."""
    from andopy_gui import imgui, vr
    changed, on = imgui.checkbox("Load guns and draw bows by hand", wanted())
    if changed:
        vr.keep(handling=on)


def _back(far):
    m = np.eye(4)
    m[2, 3] = -far
    return m


class Works:
    """See the module's doc. A vr.Stage has one: stage.works."""

    def __init__(self, stage):
        self.stage, self.on = stage, False               # on: the game asks about it, and the player wants it
        self.gun, self.shots = None, 0
        self.open = False                                # it wants a pull before it shoots
        self.back = 0.0                                  # how far back the slide is, metres
        self.pull = 0.0                                  # and a bow's string
        self.loosed, self.hint, self.events = 0.0, "", []
        self._asked, self._at = False, None              # at: the weapon's frame, in the hand's
        self._held, self._from, self._done = False, 0.0, False
        self._clicked = False
        self._told = ["", {}]
        self._target = self._shader = self._disc = None
        self._scope, self._seen = None, False            # where it is, in the player's room; if its picture's made

    # ------------------------------------------------------------------ for the game
    def hold(self, viewmodel, shots):
        if viewmodel is not self.gun:
            self.gun, self.open, self.back, self.pull, self._held, self._at = viewmodel, False, 0.0, 0.0, False, None
        self.shots, self._asked = int(shots), True

    @property
    def _meta(self):
        return self.gun.model.meta if self.gun is not None else {}

    @property
    def manual(self):
        """Whether what's in the hand is loaded with a pull."""
        return self.on and "action" in self._meta

    @property
    def bow(self):
        """Whether it's a bow, to be drawn."""
        return self.on and "string" in self._meta

    def ready(self):
        """Whether it shoots, now that the trigger's pulled."""
        if not self.manual:
            return not self.bow
        if self.shots > 0 and not self.open:
            return True
        if not self._clicked:
            self._clicked = True
            self._buzz(self.stage.world.armed, 0.25, 0.02)
            self._sound("ui_click", 0.4, 1.6)
        return False

    def fired(self, left=None):
        """A shot's gone. left: how many there are now, if it isn't one less."""
        self.shots = self.shots - 1 if left is None else int(left)
        if self.manual and (self.shots <= 0 or self._meta["action"]["each"]):
            self.open, self._from, self._done = True, None, False

    def load(self, whole=False):
        """There are shots in it again. whole: and it's been pulled too (the controller's way does it all)."""
        self.shots = max(1, self.shots)
        if whole:
            self.open = False

    @property
    def sighted(self):
        """Where a scope that's looked through begins, in the game's world, or None."""
        if not self._seen or self._scope is None:
            return None
        return (self.stage.world.origin @ np.append(self._scope[1], 1.0))[:3]

    # ------------------------------------------------------------------ for the Viewmodel that's drawn
    def seen(self, viewmodel, at):
        """It's in the hand: at: its weapon's frame, in the hand's. Whether it's one that's worked here."""
        if viewmodel is self.gun:
            self._at = at
        self._show = viewmodel, at
        return self.on and viewmodel is self.gun

    _show = None

    def moves(self):
        """{part: a matrix that goes after its own} for what's moved of it."""
        if self.bow:
            m = _back(self.pull)
            return {"arrow": m if self.shots > 0 else np.zeros((4, 4)), "hand_r": m}
        if not self.manual or self.back < 0.001:
            return {}
        m = _back(self.back)
        return {"action": m, "hand_l": m} if self._meta["action"]["kind"] == "pump" else {"action": m}

    @property
    def each(self):
        """Whether it's the player who loads each shot (and not the clip of its firing)."""
        return self.manual and self._meta["action"]["each"]

    def string(self, r, weapon):
        """A bow's string, from its ends to where it's drawn to. weapon: the matrix of the weapon's frame."""
        from andopy_gui import scene
        if Works._cube is None:
            Works._cube = scene.Mesh.cube(1.0)
        lo, mid, hi = (np.array(p, float) for p in self._meta["string"])
        mid = mid - (0.0, 0.0, self.pull)
        for end in (lo, hi):
            way = end - mid
            long = float(np.linalg.norm(way))
            y = way / long
            m = np.eye(4)
            m[:3, 0], m[:3, 2] = (1.0, 0.0, 0.0), np.cross((1.0, 0.0, 0.0), y)
            m[:3, 1], m[:3, 3] = y, (mid + end) / 2
            r.draw(Works._cube, (weapon @ m @ np.diag([0.004, long, 0.004, 1.0])).astype(np.float32), None,
                   (0.86, 0.84, 0.78, 1.0))

    _cube = None

    # ------------------------------------------------------------------ each frame, before the game's
    def step(self, dt):
        """The stage calls it, before the world's told of the hands."""
        s, w = self.stage, self.stage.world
        self.loosed, self.events = 0.0, []
        self.on, self._asked = self._asked and wanted(), False
        w.lets = None
        if not self.on or w.armed is None or not w.on or s._menus or self._at is None:
            self._held, self.pull, self.hint = False, 0.0, ""
            if not self.on:
                self.open, self.back = False, 0.0
            return
        a, b = s.hands[w.armed], s.hands[1 - w.armed]
        if "trigger" not in a.held:
            self._clicked = False
        if self.bow:
            self._string(a, b, w)
        elif self.manual:
            self._action(a, b, w, dt)
        self.hint = self._says()

    def _says(self):
        if self.bow:
            return ""
        if not self.manual or not self.open and self.shots > 0:
            return ""
        if self.shots <= 0:
            return "Empty: take a clip from your belt to it"
        return {"slide": "Pull its slide back", "pump": "Pump it: pull your front hand back"}.get(
            self._meta["action"]["kind"], "Pull its handle back")

    def _string(self, a, b, w):
        was = self.pull
        if not (w.both and a.here and b.here):
            self.pull = 0.0
            return
        far = float(np.linalg.norm(b.grip.p - a.grip.p)) - abs(self._meta["string"][1][2])
        self.pull = min(DRAWN, max(0.0, far))
        if "grip" in b.held:
            if int(self.pull / 0.05) != int(was / 0.05):         # (it creaks)
                b.buzz(0.1 + 0.5 * self.pull / DRAWN, 0.012)
            return
        self.pull = 0.0
        if was <= 0.0:
            return
        w.lets = True                                    # (it still points from hand to hand, for this frame)
        if was > LEAST and self.shots > 0:
            self.loosed = min(1.0, was / (DRAWN * 0.93))
            self.events.append("loosed")
            a.buzz(0.7, 0.04)

    def _action(self, a, b, w, dt):
        act = self._meta["action"]
        travel, gun = act["travel"], w.pose(w.armed) @ self._at
        ahead = gun[:3, 2] / np.linalg.norm(gun[:3, 2])
        if act["kind"] == "pump":
            self._held = w.both and "grip" in b.held
            along = float((b.grip.p - a.grip.p) @ ahead)
            if not self._held or not self.open and self.back <= 0.0:
                self._from = None
            elif self._from is None:
                self._from = along
            else:
                self._from = max(self._from, along)
            self.back = min(travel, max(0.0, self._from - along)) if self._held and self._from is not None else 0.0
        else:
            at = (gun @ np.array([*act["at"], 1.0]))[:3] - ahead * self.back
            along = float((b.grip.p - gun[:3, 3]) @ ahead)
            if self._held and ("grip" not in b.held or not b.here):
                self._held = False
                b.buzz(0.3, 0.02)
            elif not self._held and b.here and not b.busy and not b.keeps and "grip" in b.pressed and not w.both:
                near = float(np.linalg.norm(b.grip.p - at))
                other = w._fits[1]
                far = 9.0 if other is None else float(np.linalg.norm((w.pose(w.armed) @ other)[:3, 3] - b.grip.p))
                if near < REACH and (near < far or self.open):
                    self._held, self._from = True, along + self.back
                    b.buzz(0.35, 0.02)
            if self._held:
                self.back = min(travel, max(0.0, self._from - along))
                b.busy, b.clasps, b.shape = True, True, "hold"
                b.pressed.discard("grip")
                m = b.grip.matrix
                m[:3, :3] = b.aim.R
                m[:3, 3] = (gun @ np.array([*act["at"], 1.0]))[:3] - ahead * self.back
                b.at = m
            else:                                        # a spring takes it home, but for a slide with nothing in
                rest = travel if self.open and act["kind"] == "slide" and self.shots <= 0 else \
                    self.back if self.open and act["kind"] == "slide" else 0.0
                self.back += (rest - self.back) * min(1.0, 30.0 * dt)
        if self.back > 0.82 * travel and self._held:
            if not self._done:
                self._done = True
                b.buzz(0.7, 0.03)
                self._sound("lever", 0.5, 1.5)
        elif self._done and (self.back < 0.4 * travel or not self._held):
            self._done = False
            if self.open and self.shots > 0:
                self.open = False
                self.events.append("racked")
                self._buzz(w.armed, 0.4, 0.02)
                self._sound("lever", 0.5, 1.9)

    def tell(self, say):
        """Tells the player what to do with it, the first few times it comes up: say(words)."""
        if self.hint != self._told[0]:
            self._told[0] = self.hint
            n = self._told[1].get(self.hint, 0)
            if self.hint and n < 3:
                self._told[1][self.hint] = n + 1
                say(self.hint)

    def _buzz(self, side, strong, long):
        if side is not None:
            self.stage.hands[side].buzz(strong, long)

    @staticmethod
    def _sound(name, volume, pitch):
        from andopy_gui import procgen
        try:
            procgen.play(name, volume, pitch)
        except Exception:  # noqa: BLE001  no sound here, then
            pass

    # ------------------------------------------------------------------ the scope
    def look(self):
        """After the game has drawn, before the eyes are finished: what's in the scope, if an eye is near it."""
        s, w = self.stage, self.stage.world
        self._seen, self._scope, show = False, None, self._show
        self._show = None
        if show is None or w.armed is None or s._menus or s.hands[w.armed].keeps:
            return
        meta = show[0].model.meta
        scope = meta.get("scope")
        if scope is None:
            return
        gun = w.pose(w.armed) @ show[1]
        eye, front = ((gun @ np.array([*scope[k], 1.0]))[:3] for k in ("eye", "front"))
        line = (front - eye) / np.linalg.norm(front - eye)
        R = (gun @ FLIP)[:3, :3]
        self._scope = eye, front, R, scope["r"] * 1.3, line
        if all(self._through(e.pose.p) is None for e in s.eyes):
            return
        from andopy_gui import scene, vr
        g = s._g
        if self._target is None:
            self._target = scene.RenderTarget(SIZE, SIZE)
            self._shader = scene.Shader(_VS, _FS)
            t = np.linspace(0.0, 2 * np.pi, 49)
            ring = np.stack([np.cos(t), np.sin(t), 0.0 * t], 1)
            p = np.zeros((48, 3, 3), np.float32)
            p[:, 1], p[:, 2] = ring[:-1], ring[1:]
            self._disc = scene.Mesh(p.reshape(-1, 3))
        half = math.tan(math.radians(ZOOM.get(meta.get("variant"), 9.0) / 2))
        lens = vr.Eye(None, vr.Pose(front, R), (-half, half, half, -half), SIZE, SIZE)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, self._target.fbo)
        g.glViewport(0, 0, SIZE, SIZE)
        g.glDisable(g.GL_SCISSOR_TEST)
        g.glDepthMask(True)
        g.glColorMask(True, True, True, True)
        g.glClearColor(0.0, 0.0, 0.0, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT | g.GL_STENCIL_BUFFER_BIT)
        w.draw(lens, last=False)
        self._seen = True

    def _through(self, p):
        """How far off a scope's line an eye at p is, against how far it may be: a pair, or None: nowhere near."""
        eye, _, R, _, line = self._scope
        v = eye - p
        far = float(np.linalg.norm(v))
        if not 0.015 < far < EYE or float(v @ line) < far * math.cos(CONE):
            return None
        off = R.T @ (v / float(v @ line))
        return np.array([off[0], off[1]]) / math.tan(CONE) * 1.7

    def draw(self, eye):
        """The glass, in an eye's picture."""
        if not self._seen:
            return
        aside = self._through(eye.pose.p)
        at, _, R, r, line = self._scope
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = R * r, at - line * 0.003
        g, s = self.stage._g, self._shader.use()
        s.set("at", (eye.projection(eye.near, eye.far) @ eye.view @ m).astype(np.float32))
        off = (9.0, 9.0) if aside is None else tuple(map(float, aside))
        s.set("aside", off)
        g.glActiveTexture(g.GL_TEXTURE0)
        g.glBindTexture(g.GL_TEXTURE_2D, self._target.texture.id)
        s.set("picture", 0)
        self._disc.draw()


def of(view):
    """The Works of a view's player, if there's a headset on, the world's all round them and they like it so; else
    None."""
    from andopy_gui import vr
    stage = vr.stage(view)
    if stage is None or not stage.world.want or not stage.world.on or stage.world.kind != "inside" or not wanted():
        return None
    return stage.works
