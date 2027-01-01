"""A space game's controls in a headset, taken hold of with the player's own hands: Voyage.helm is a Helm, that does
nothing till there's a headset (andopy_gui.vr) and the game's seen from inside it.

In the pilot's seat there's a flight wheel (turned, pushed or pulled, and shifted from side to side) and a lever that
keeps the speed it's set to; a board of buttons for a finger; and a screen with the game's pages, live as she flies,
to touch. A chair aboard has the screen too. Nothing's held but with the grip: what's only bumped stays as it is, but
for the buttons.

    the wheel's hand    trigger: fire; first button: which weapon; second: the turrets keep to your target
    the lever's hand    trigger: stride drive; first button: target; second: missile; its stick: aside, up and down

The arms and hands are those of whoever the player is, as in the view from their eyes: they go where the player's own
are, or on what they hold. On foot what's carried is in the right hand, and aimed by it; a squeeze of the left, near
something to use, uses it.

Places are in metres from the pilot's eye with the axes models have: +X to the left, +Y up, +Z ahead.
"""
import math
import types

import numpy as np

from andopy_gui import body as bodies
from andopy_gui import hud, imgui, vr
from andopy_gui.maker import hifi_view
from procibattle.hifi import controls, geo, people
from procibattle.hifi.geo import place

FLIP = np.diag([-1.0, 1.0, -1.0, 1.0])                   # those axes, and a headset's (+X right, +Z back)
WHEEL, LEVER = (0.0, -0.40, 0.50), (0.44, -0.445, 0.34)
PIVOT = np.array(LEVER) + (0.0, -0.075, 0.0)             # what the lever turns about
BOARD = place((-0.41, -0.40, 0.42), yaw=-30.0) @ place(pitch=48.0)
SCREEN = place((-0.66, -0.10, 0.42), yaw=-58.0) @ place(pitch=9.0)
WIDE, HIGH = 0.50, 0.364                                 # the screen, in metres
PAGE = (880, 640)                                        # and in pixels, beside what the glasses show
LABEL = (150, 34)
DIAL = 400                                               # the ship's own two screens there, so wide and at most so high
STRIP = PAGE[0] + LABEL[0] + DIAL
NEAR = 0.12                                              # how close a hand must be to take hold
# the board: what each is called, and the key it's pressed for (or, in capitals, a button of the screen's)
BUTTONS = (("Dock", "f"), ("Autopilot", "n"), ("Scan", "M"), ("Drones", "b"), ("View", "v"), ("Assist", "x"),
           ("Power", "y"), ("Stand up", "u"))
FORE = place((0.0, -0.045, 0.27), yaw=-35.0) @ place(roll=-100.0)       # where a long gun's other hand goes
SPOTS = [((0.096 - 0.064 * (i % 4)), 0.042 - 0.070 * (i // 4)) for i in range(8)]
WEAPONS = ("Guns", "Mining beam")
WORDS = {"f": "Dock button", "e": "Grip", "r": "Lever ahead", "n": "Autopilot button", "t": "Lever's first button",
         "g": "Lever's second button", "j": "Lever's trigger", "y": "Power button", "k": "Get out"}


def _roomy(craft):
    from andopy_gui.maker import cosmos_view               # (it's the one that draws all this)
    return cosmos_view.in_a_room(craft)


def _share(v, most, dead=0.08):
    """How much of its way something's gone, -1 to 1, with a little that's nothing, and gentle to begin with."""
    v = max(-1.0, min(1.0, v / most))
    n = abs(v)
    return 0.0 if n < dead else math.copysign(((n - dead) / (1.0 - dead))**1.5, v)


class Helm:
    """See the module doc. fly: whether the wheel's there now; seat: whether the screen is; stage: the vr.Stage, while
    the player's in the game's world."""

    def __init__(self, game):
        self.game, self.stage = game, None
        self.fly = self.seat = self.paging = False
        self.fresh = None                                # the galaxy that's been begun in the headset
        self.held = [None, None]                         # what each hand has: (control, which grip, ...)
        self.over = [None, None]                         # what each is near enough to take
        self.wheel = {"turn": 0.0, "push": 0.0, "shift": 0.0}
        self.lever, self.weapon, self.trigger = 0.0, 0, False
        self.pressed, self.down = [0.0] * len(BUTTONS), [False] * len(BUTTONS)
        self.was_auto, self.kick, self.moved = False, 0.0, 0.0
        self.things, self.arms, self.style = {}, {}, None
        self.screen = vr.Panel(None, FLIP @ SCREEN @ place((0.0, 0.0, -0.003)) @ FLIP, WIDE, near=True)
        self.labels = [vr.Panel(None, FLIP @ BOARD @ place((x, y - 0.029, -0.002)) @ FLIP, 0.058, touch=False)
                       for x, y in SPOTS]
        self.dials = [vr.Panel(touch=False) for _ in range(2)]
        self.steps, self.stepped = bodies.Steps(), 0.0   # those the player takes in their own room, and when
        self.live = []                                   # where on the canvas those two are, if she has them

    # ------------------------------------------------------------------ each frame, before the game's
    def step(self, dt):
        """What the hands do; before the game reads its keys."""
        g = self.game
        stage = vr.stage(g.gl)
        if stage is not None:
            going = g.state not in ("title", "loading") and g.u is not None and not g.committed
            stage.leaving = g.save if going else None
        self.stage = stage if stage is not None and stage.world.on and stage.world.want else None
        if self.stage is None:
            if stage is not None:
                stage.more, stage.grips = [], True
            self.fly, self.seat, self.fresh, self.live = False, False, None, []
            g.reins.step(None, dt)
            return
        if self.fresh is not g.u and g.state == "play":  # (from your own eyes, to begin with)
            self.fresh = g.u
            g.view = "cockpit" if g.mode in ("fly", "race") else "eyes"
            if g.mode == "fly":
                g.say("Squeeze the grips by the wheel and the lever, and she's yours", 6.0)
        g.bob = g.shake = 0.0                            # (a head has enough of its own)
        up = g.state == "play" and g.trip is None
        pilot = up and g.mode == "fly" and g.view == "cockpit" and not g.sc.suited and not g.sc.podded
        self.fly = pilot and vr.settings().get("helm", True)
        self.seat = pilot or up and g.mode == "aboard" and g.seat is not None and g.view == "eyes"
        if pilot:
            g.free = [0.0, 0.0]
        stage.grips = not self.fly
        stage.more = []
        if self.seat:
            stage.strip = STRIP
            w = stage.size[0]
            self.screen.area = w, 0, w + PAGE[0], PAGE[1]
            stage.more = [self.screen]
        self.live = self._dials(stage) if pilot else []
        if self.fly:
            for i, p in enumerate(self.labels):
                p.area = w + PAGE[0], i * LABEL[1], w + PAGE[0] + LABEL[0], (i + 1) * LABEL[1]
            stage.more += self.labels
            self._take(stage, dt)
            self._lever(dt)
            self._keys(stage)
            self._board(stage)
        else:
            self.held, self.over = [None, None], [None, None]
            self._still(dt)
            if up and g.reins.on is None:                # (there it's a wheel or a stick that's squeezed)
                self._reaches(stage)
        g.reins.step(stage, dt)
        if g.kick > self.kick + 0.3 and stage.world.armed is not None:
            stage.hands[stage.world.armed].buzz(0.7, 0.05)
        self.kick = g.kick

    def _dials(self, stage):
        """The ship's own two screens before the pilot show how she is, in place of what's painted there: puts them up,
        and gives where on the canvas each is, (left, top, right, bottom); [] for a ship that has none."""
        g, c = self.game, self.game.u.ship
        if _roomy(c):
            m = g.pic.store.models.get(("aboard", c.kind, c.style))
            made, turn = (m.interior, m.interior.frame) if m is not None else (None, None)
        else:
            made, turn = g.hull_of(), np.eye(4)
        out = []
        for i, (p, (at, wide, high)) in enumerate(zip(self.dials, getattr(made, "dials", None) or ())):
            x = stage.size[0] + STRIP - DIAL
            p.at, p.wide = FLIP @ place(tuple(-np.asarray(made.eye, float))) @ turn @ at, wide
            p.area = x, i * DIAL, x + DIAL, i * DIAL + min(DIAL, round(DIAL * high / wide))
            stage.more.append(p)
            out.append(p.area)
        return out if stage._strip >= STRIP else []

    def _reaches(self, stage):
        """On foot: a squeeze is a hand on what's there to be used."""
        g = self.game
        if g.then is not None or g.near is None and not (g.mode == "foot" and g.land is not None and g.land.riding):
            return
        for h in stage.hands:
            if h.here and "grip" in h.pressed and stage.world.armed != h.side and g.view == "eyes" and \
                    not g.stuff.takes(h) and not g.climb.takes(h) and not g.reach.takes(h):
                g.hits.add("i")
                h.buzz(0.4, 0.03)

    # ------------------------------------------------------------------ the wheel and the lever
    def grips(self):
        """{(control, i): the 4x4 matrix of a bar to hold, +Y along it}: where they are now."""
        out = {}
        for name, at, values in (("wheel", WHEEL, self.wheel), ("throttle", LEVER, {"throttle": self.lever})):
            c = controls.make(name, self._style())
            now = c.at(values)
            for i, (part, p, way) in enumerate(c.grips):
                y = np.asarray(way, float)
                m = np.eye(4)
                m[:3, 0], m[:3, 1], m[:3, 3] = np.cross(y, (0.0, 0.0, 1.0)), y, p
                out[name, i] = place(at) @ now[part] @ m
        return out

    def _style(self):
        s = getattr(self.game.u.ship, "style", "league")
        return s if s in controls.STYLES else "league"

    @staticmethod
    def _spot(h):
        """Where a hand is, in the seat's own axes."""
        return FLIP[:3, :3] @ h.grip.p

    def _take(self, stage, dt):
        bars = self.grips()
        for h in stage.hands:
            i, p = h.side, self._spot(h)
            got = self.held[i]
            if got is not None and (not h.here or "grip" not in h.held):
                self.held[i] = got = None
                h.buzz(0.2, 0.02)
            if got is None and h.here:
                far, k = min((float(np.linalg.norm(m[:3, 3] - p)), k) for k, m in bars.items()
                             if all(o is None or o[0] != k for o in self.held) or k[0] == "throttle" and
                             all(o is None or o[0][0] != "throttle" for o in self.held))
                was, self.over[i] = self.over[i], k if far < NEAR else None
                if self.over[i] is not None and was is None:
                    h.buzz(0.12, 0.012)
                if self.over[i] is not None and "grip" in h.pressed:
                    self._hold(i, k, p)
                    h.buzz(0.5, 0.03)
            h.keeps = h.steers = self.held[i] is not None or self.over[i] is not None
        self._steer(stage, dt)

    def _hold(self, i, k, p):
        bars = self.grips()[k][:3, 3]
        if k[0] == "wheel":                              # (where the hand would be with the wheel at rest)
            rest = np.array(WHEEL) + controls.make("wheel", self._style()).grips[k[1]][1]
            self.held[i] = k, p - (bars - rest), rest
        else:
            q = p - PIVOT
            self.held[i] = k, self.lever - math.atan2(q[2], q[1]), None

    def _steer(self, stage, dt):
        on = [(got, self._spot(stage.hands[i])) for i, got in enumerate(self.held)
              if got is not None and got[0][0] == "wheel"]
        want, quick = {"turn": 0.0, "push": 0.0, "shift": 0.0}, 9.0
        if len(on) == 1:
            (_, home, rest), p = on[0]
            d, x = p - home, rest[0] - WHEEL[0]
            turn = math.asin(max(-0.95, min(0.95, d[1] / x)))
            arc = x * (math.cos(turn) - 1.0)             # (straight down will do for round: that's no shift)
            want.update(turn=turn, push=d[2], shift=d[0] - max(min(0.0, arc), min(max(0.0, arc), d[0])))
        elif on:
            (a, p), (b, q) = sorted(on, key=lambda e: -e[0][2][0])
            now, then = p - q, a[1] - b[1]
            turn = math.atan2(now[1], now[0]) - math.atan2(then[1], then[0])
            d = (p - a[1] + q - b[1]) / 2
            want.update(turn=math.remainder(turn, 2 * math.pi), push=d[2], shift=d[0])
        if on:
            quick = 30.0
        for (name, v), most in zip(want.items(), (1.25, 0.07, 0.05)):
            self.wheel[name] += (max(-most, min(most, v)) - self.wheel[name]) * (1.0 - math.exp(-quick * dt))

    def _still(self, dt):
        for name in self.wheel:
            self.wheel[name] *= math.exp(-9.0 * dt)
        self.lever = 0.0

    def _lever(self, dt):
        g, sc = self.game, self.game.sc
        got = next(((i, e) for i, e in enumerate(self.held) if e is not None and e[0][0] == "throttle"), None)
        auto = bool(sc.auto or sc.tow)
        if auto and not self.was_auto:
            self.moved = self.lever
        self.was_auto = auto
        if got is not None:
            i, e = got
            h = self.stage.hands[i]
            q = self._spot(h) - PIVOT
            v = max(-0.55, min(0.55, e[1] + math.atan2(q[2], q[1])))
            v = 0.0 if abs(v) < 0.05 else v
            if (v == 0.0) != (self.lever == 0.0):
                h.buzz(0.45, 0.02)                       # (the notch in the middle)
            self.lever = v
            if g.parked and v > 0.25:
                g.ctl.tapped.add("space")                # ahead: she casts off
        elif g.parked or auto:                           # (it's the autopilot that has it)
            self.lever *= math.exp(-6.0 * dt)
            self.moved = self.lever

    # ------------------------------------------------------------------ what's pressed
    def _keys(self, stage):
        g = self.game
        self.trigger = False
        for h, got in zip(stage.hands, self.held):
            if got is None:
                continue
            if got[0][0] == "wheel":
                self.trigger = self.trigger or "trigger" in h.held
                if "first" in h.pressed:
                    self.weapon = (self.weapon + 1) % len(WEAPONS)
                    g.say(WEAPONS[self.weapon], 1.2)
                    g.sound("equip", 0.25, 1.4)
                    h.buzz(0.3, 0.02)
                if "second" in h.pressed:
                    self._turrets(h)
            elif not g.parked:
                for button, key in (("trigger", "j"), ("first", "t"), ("second", "g")):
                    if button in h.pressed:
                        g.ctl.tapped.add(key)
                        h.buzz(0.3, 0.02)

    def _turrets(self, h):
        g, sc = self.game, self.game.sc
        h.buzz(0.3, 0.02)
        if not g.u.ship.guns[1]:                         # (she has none: a target, then)
            g.ctl.tapped.add("t")
            return
        got = sc.turret_lock()
        g.sound("ui_click", 0.3, 1.2)
        g.say("Turrets: your target" if got is not None else "Turrets: whoever's nearest" if sc.target is not None else
              "Turrets: choose a target first", 1.6)

    def _board(self, stage):
        """Fingers on the buttons."""
        back = np.linalg.inv(BOARD)
        deep = [0.0] * len(BUTTONS)
        whose = [None] * len(BUTTONS)
        for i, h in enumerate(stage.hands):
            if not h.here or self.held[i] is not None:
                continue
            x, y, z, _ = back @ np.append(FLIP[:3, :3] @ h.tip, 1.0)
            if abs(x) < 0.17 and abs(y) < 0.12 and -0.14 < z < 0.06:
                h.keeps = True
            for k, (a, b) in enumerate(SPOTS):
                if math.hypot(x - a, y - b) < 0.024 and -0.02 < z < 0.045:
                    d = max(0.0, min(0.0065, z + 0.0138))
                    if d > deep[k]:
                        deep[k], whose[k] = d, h
        g = self.game
        for k, d in enumerate(deep):
            self.pressed[k] = d
            if d > 0.005 and not self.down[k]:
                self.down[k] = True
                key = BUTTONS[k][1]
                (g.hits if key.isupper() else g.ctl.tapped).add(key.lower())
                whose[k].buzz(0.6, 0.025)
                g.sound("ui_click", 0.35, 1.1)
            elif d < 0.002:
                self.down[k] = False

    def feed(self, a):
        """Into what the ship's told (Voyage.acts), with whatever the sticks say."""
        if not self.fly:
            return
        s, w = self.stage, self.wheel
        yaw, roll = -_share(w["turn"], 0.95), _share(-w["shift"], 0.045)        # (her +X is to the left)
        if vr.settings().get("swapped"):
            yaw, roll = -roll, yaw
        turn = -_share(w["push"], 0.062), yaw, roll
        a["turn"] = tuple(max(-1.0, min(1.0, u + v)) for u, v in zip(a["turn"], turn))
        x, y, z = a["thrust"]
        sc = self.game.sc
        if not (sc.auto and abs(self.lever - self.moved) < 0.08):       # (moved, it takes her back)
            z += _share(self.lever, 0.52, 0.02)
        for h, got in zip(s.hands, self.held):
            if got is not None and got[0][0] == "wheel" and "stick" in h.held:
                a["scan"] = True                         # (and a missile with it: the ship's own trick, as on a pad)
            if got is not None and got[0][0] == "throttle":
                x, y = x + (h.stick[0] if abs(h.stick[0]) > 0.2 else 0.0), y + (h.stick[1] if abs(h.stick[1]) > 0.2
                                                                               else 0.0)
                a["boost"] = a["boost"] or "stick" in h.held
        a["thrust"] = tuple(max(-1.0, min(1.0, v)) for v in (x, y, z))
        if self.trigger:
            a["beam" if self.weapon else "fire"] = True

    def words(self, key):
        """What a key's called here, or None."""
        if self.game.reins.on:
            return self.game.reins.words(key)
        return WORDS.get(key) if self.fly or key == "e" and self.stage is not None else None

    def tips(self):
        """What the hands' buttons do at the wheel, for the bottom of the picture."""
        if not self.fly:
            return self.game.reins.tips()
        turrets = "turrets" if self.game.u.ship.guns[1] else "target"
        return f"Wheel: trigger fires, then weapon, {turrets}, stick in: scan    " \
               "Lever: trigger is the stride drive, then target, missile, stick in: boost"

    # ------------------------------------------------------------------ the pages on the screen
    def page(self, dl):
        """The game's own, on the part of the canvas the screen shows (in an ImGui frame)."""
        s, g = self.stage, self.game
        if s is None or not self.seat or s._strip < STRIP:
            return
        w = s.size[0]
        dl.add_rect_filled((w, 0), (w + STRIP, s.size[1]), hud.col((6, 12, 20), 1.0))
        for i, (name, _) in enumerate(BUTTONS if self.fly else ()):
            on = name == "Autopilot" and g.sc.auto or name == "Assist" and g.sc.ship.assist or \
                name == "Scan" and g.sweeping
            hud.text(dl, (w + PAGE[0] + LABEL[0] / 2, (i + 0.5) * LABEL[1]), (255, 214, 120) if on else (226, 236, 244),
                     name, 23, centre=True)
        to = self.screen.at[:3, 3] - s.head.p
        if float(-s.head.R[:, 2] @ to) < 0.35 * float(np.linalg.norm(to)):
            return                                       # (nobody's looking)
        self.paging = True
        try:
            g.menu(types.SimpleNamespace(width=PAGE[0], height=PAGE[1]))
        finally:
            self.paging = False

    def window(self, title):
        """For Pages.window(), while it's on the screen."""
        F = imgui.WindowFlags_
        imgui.set_next_window_pos((self.stage.size[0], 0), imgui.Cond_.always)
        imgui.set_next_window_size(PAGE, imgui.Cond_.always)
        imgui.begin(title + "screen", None, F.no_collapse | F.no_move | F.no_resize | F.no_nav)

    # ------------------------------------------------------------------ to be drawn
    def _parts(self, name, make):
        got = self.things.get(name)
        if got is None:
            got = self.things[name] = [(part, hifi_view.Thing(a)) for part, a in make()]
        return got

    def rows(self):
        """[(Thing, matrix)] for what's about the seat, once the picture's camera is made."""
        if self.stage is None or not self.seat:
            return []
        W, style, out = self.stage.world.origin @ FLIP, self._style(), []
        if style != self.style:
            for t in self.things.values():
                for _, thing in t:
                    thing.delete()
            self.things, self.style = {}, style

        def add(name, at, values, **more):
            c = controls.make(name, style, **more)
            now = c.at(values)
            for part, t in self._parts(name, lambda: [(k, s.arrays()) for k, s in c.parts.items()]):
                out.append((t, W @ at @ now[part]))

        add("screen", SCREEN, None, size=(WIDE, HIGH))
        if self.fly:
            add("wheel", place(WHEEL), self.wheel)
            add("throttle", place(LEVER), {"throttle": self.lever})
            out += [(t, W @ BOARD) for _, t in self._parts("board", self._plate)]
            if _roomy(self.game.u.ship):
                out += [(t, W) for _, t in self._parts("stand", self._stand)]
            for (x, y), d in zip(SPOTS, self.pressed):
                add("button", BOARD @ place((x, y, 0.0)), {"press": d})
        return out

    def _plate(self):
        body, dark, metal, glow = controls.STYLES[self.style]
        s = geo.Solid()
        s.box((0.285, 0.175, 0.030), body, 0.010, (0.0, -0.004, 0.0155))
        s.box((0.268, 0.158, 0.003), dark, 0.001, (0.0, -0.004, 0.0002))
        s.tube([(0.0, -0.02, 0.02), (0.0, -0.05, 0.10), (0.0, -0.05, 0.20)], 0.018, metal, 14)
        return [("plate", s.arrays())]

    def _stand(self):
        """What the wheel, the board and the screen are on, where there's a floor and nothing else before the chair."""
        body, dark, metal, glow = controls.STYLES[self.style]
        s, z = geo.Solid(), WHEEL[2] + 0.33
        s.box((0.17, 1.10, 0.07), body, 0.020, (0.0, WHEEL[1] - 0.50, z))
        s.box((0.05, 0.86, 0.01), dark, 0.003, (0.0, WHEEL[1] - 0.52, z - 0.037))
        for at in (BOARD @ np.array([0.0, -0.05, 0.10, 1.0]), SCREEN @ np.array([0.0, -HIGH / 2 - 0.06, 0.03, 1.0])):
            x, y, d = at[:3]
            low = WHEEL[1] - 0.16
            s.tube([(x, y, d), (x, low + 0.05, d), (x * 0.8, low, d + (z - d) * 0.3), (0.0, low, z)], 0.020, metal, 14)
        return [("stand", s.arrays())]

    # ------------------------------------------------------------------ whose hands they are
    def body(self, pic, tool=None, clip="idle", speed=None, high=None):
        """[rows for the picture] of who the player is, from their own eyes, with their hands where the player's are;
        None if it can't be, yet."""
        s, g = self.stage, self.game
        if s is None:
            return None
        who = g.looks()
        m = pic.store.person(who["people"], who["role"], who.get("seed", 1), 1.0)
        if m is None or "body" not in m.things:
            return None
        w, W = m.made, s.world.origin @ FLIP
        aside, back = 0.0, False
        if high:
            R, climber = s.head.R, g.climb.climber
            ahead = -R[:, 2] if abs(R[1, 2]) < 0.75 else R[:, 1] * math.copysign(1.0, R[1, 2])
            self.steps.step(s.head, math.atan2(-ahead[0], -ahead[2]), pic.time - self.stepped)
            if clip == "idle" and self.steps.pace > 0.25 and (climber is None or not climber.off):
                clip, speed, aside, back = "walk", self.steps.pace, self.steps.aside, self.steps.back
        self.stepped = pic.time
        pose = w.pose(clip, pic.strides("you", clip, -speed if back else speed), speed=speed)
        if abs(aside) > 0.02:
            bodies.Body._twist(w, pose, aside)
        eye = w.joint(pose, "head") + (0.0, w.eye[1] - w.joints[people.AT["head"]][1], 0.06)
        w.within(pose, 0.0)
        k = high / w.eye[1] if high else 1.0
        head = FLIP[:3, :3] @ s.head.p
        turn = np.eye(4)
        if high:                                         # (on your feet: all of you turns with your head)
            z = FLIP[:3, :3] @ -s.head.R[:, 2]
            turn = place(yaw=math.degrees(math.atan2(z[0], z[2])))
        M = W @ place(head) @ turn @ np.diag([k, k, k, 1.0]) @ place(-eye - (0.0, 0.01, 0.10))
        back, out, shapes = np.linalg.inv(M), [], {}
        climbs = g.climb.held and g.climb.climber.holds[1] is not None       # (then there's nothing else in it)
        gun, right = self._gun(pic, tool, out) if tool and not climbs else None, "r"
        if gun is None and not climbs and (got := g.bag.grip(None)) is not None:
            gun, right = got[0], "lr"[got[2]]
        out.extend(g.kit.rows(pic))
        bars, reins = self.grips() if self.fly else {}, g.reins.bars()
        for h, side in zip(s.hands, "lr"):
            shapes[side] = "open"
            if not h.here:
                continue
            got, G, fist = self.held[h.side], None, False
            if g.kit.holds(h.side):
                a = np.eye(4)
                a[:3, :3], a[:3, 3] = FLIP[:3, :3] @ h.aim.R @ FLIP[:3, :3], self._spot(h)
                G, shapes[side] = W @ a, "hold"
            elif h.side in reins:
                G, shapes[side], fist = W @ reins[h.side], "hold", True
            elif got is not None:
                G, shapes[side] = self._on(bars[got[0]], got[0][0], side), "hold"
            elif gun is not None and side == right and not climbs:
                G, shapes[side] = gun, "hold"
            elif gun is not None and s.world.both:
                G, shapes[side] = gun @ FORE, "hold"
            else:
                a = np.eye(4)
                a[:3, :3], a[:3, 3] = FLIP[:3, :3] @ h.aim.R @ FLIP[:3, :3], self._spot(h)
                there = g.reach.hand(h.side) or g.climb.hand(h.side) or g.stuff.hand(h.side)     # (on what it holds)
                if there is not None:
                    a, fist = FLIP @ there[0] @ FLIP, there[1]
                    shapes[side] = "hold" if fist else "open"
                G = W @ a
                if shapes[side] == "open":
                    shapes[side] = "fist" if "grip" in h.held else "point" if self._points(h) else "open"
            if got is not None:
                G = W @ G
            G = back @ G
            G[:3, :3] /= np.linalg.norm(G[:3, 0])
            (w.grasp if got is not None or fist else w.reach)(pose, side, G)
            h.shown = False                              # (it's this one that's seen)
        both = self._hands(m, shapes["l"]), self._hands(m, shapes["r"])
        out += [(both[0]["body"], M, pose), (both[0]["l"], M, pose), (both[1]["r"], M, pose)]
        return out

    @staticmethod
    def _on(bar, name, side):
        """How a hand goes on a bar: the wheel's stand, thumbs up; the lever's lies across, thumbs to the middle."""
        if name == "wheel":
            return bar
        m = bar.copy()
        y = bar[:3, 1] * (1.0 if side == "r" else -1.0)
        ahead = np.cross((1.0, 0.0, 0.0), bar[:3, 0])
        z = ahead / np.linalg.norm(ahead) if np.linalg.norm(ahead) > 1e-6 else bar[:3, 2]
        z = z if z[2] > 0 else -z
        m[:3, 0], m[:3, 1], m[:3, 2] = np.cross(y, z), y, z
        return m

    def _points(self, h):
        """Whether there's something for a finger."""
        if h.on is not None:
            return True
        if not self.fly:
            return False
        q = np.linalg.inv(BOARD) @ np.append(FLIP[:3, :3] @ h.tip, 1.0)
        return bool(np.linalg.norm(q[:3]) < 0.28)

    def _hands(self, m, shape):
        """{"body", "l", "r"}: a person's Things, their fingers in a shape. Kept for the last few people."""
        key = m.key, shape
        got = self.arms.pop(key, None)
        if got is None:
            got = {k: hifi_view.Thing(a) for k, a in m.made.handed(shape).items() if len(a["idx"])}
            for t in got.values():                       # (a hand's wherever its arm has it)
                t.middle, t.radius = got["body"].middle, got["body"].radius
        self.arms[key] = got
        while len(self.arms) > 8:
            for t in self.arms.pop(next(iter(self.arms))).values():
                t.delete()
        return got

    def _gun(self, pic, tool, out):
        """What's carried, in the right hand; its matrix, or None."""
        t = pic.store.get(("tool", tool, "league"), 2.0)
        m = self.stage.world.carry(1)
        if t is None or "body" not in t.things or m is None:
            return None
        G = m @ FLIP
        out.append((t.things["body"], G))
        if tool not in ("pistol", "knife"):
            self.stage.world.fits(None, FLIP @ FORE)
        return G


def options(game):
    """The boxes to tick for a headset, while there's one."""
    s = vr.stage(game.gl)
    if s is None:
        return
    now = vr.settings()
    imgui.text("In the headset:")
    for name, words, usual in (("helm", "Fly and drive with the wheels, the lever and the sticks", True),
                               ("swapped", "Turning the wheel banks, shifting it turns", False),
                               ("nosed", "A mech's right stick pulled back looks up", False)):
        changed, on = imgui.checkbox(words, bool(now.get(name, usual)))
        if changed:
            vr.keep(**{name: on})
    vr.likes()
    imgui.text_disabled("Hold Menu for a moment for the way out, or with B for the big screen and back.")
    if imgui.button("Quit" if s.leaving is None else "Save, and quit"):
        vr.quit(game.gl)
