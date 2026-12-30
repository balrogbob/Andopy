"""What's on the ground, and what races, by the player's own hands in a headset: Voyage.reins is a Reins, that does
nothing without one (andopy_gui.vr), or on the chase view, or if it isn't wanted (options, in cosmos_helm).

A car, a hover car and a racing car have a steering wheel, and a tube racer a yoke. The right trigger goes and the left
one brakes, then backs. A mech has two sticks:

    left stick      ahead and back: how fast it walks; aside: turns all of it
    right stick     ahead and back: looks up and down; aside: turns its body, and its legs go straight on
    triggers        each fires its own side's weapons
    first button    the right hand's steps to the right, and the left's to the left; both, within a second of each
                    other: the jump jets, or for a mech without them, your ship's guns on what you look at
    second button   the right hand's: which weapons; the left's: who's marked
    a stick, in     the body comes back to the middle

They're taken with the grips (andopy_gui.holds). A hand that has a stick has only what's above; one that hasn't is the
gamepad's as ever, and its thumbstick does what its mech's would.
"""

import numpy as np

from andopy_gui import vr
from andopy_gui.holds import FLIP, Holds, MechSticks, Stick, Wheel, Yoke, gentle
from andopy_gui.maker import hifi_view
from procibattle import citycars, mechs
from procibattle.hifi import controls, geo, traffic
from procibattle.hifi.geo import place

LEGS, BODY = (0.300, -0.640, 0.345), (-0.300, -0.640, 0.345)       # the sticks, from the eye (+X left, +Y up, +Z ahead)
LONG, LEAN = 0.180, 0.36
YOKE = (0.0, -0.360, 0.470)
SPIN, NOD = 1.5, 0.9                                     # radians a second, the body's turn and its nod
ARMS = {"": "Everything", "arms": "Arms", "shoulders": "Shoulders", "chest": "Chest", "gun": "Main gun",
        "roof": "Roof gun", "shields": "Shields", "beam": "Great beam"}
STYLE = {"genome": "elegant", "combine": "engine", "reavers": "patched", "aumbrel": "aumbrel"}


class Reins:
    """See the module doc. on: "mech", "car", "race" (a wheel) or "tube" (a yoke) while there's one to be held."""

    def __init__(self, game):
        self.game, self.stage, self.kind, self.holds = game, None, None, None
        self.sticks, self.jets, self.mid = None, 0.0, False
        self.steer, self.things, self.racing = 0.0, {}, False

    @property
    def on(self):
        return self.kind if self.kind is not None and self._which() == self.kind else None       # (or they've got out)

    # ------------------------------------------------------------------ each frame, before the game's
    def _which(self):
        g = self.game
        if self.stage is None or g.trip is not None or not vr.settings().get("helm", True):
            return None
        q = g.mech_on()
        if q is not None and g.view == "eyes":
            return "car" if q["kind"] == "car" or q["kind"] in citycars.CARS else "mech"
        if g.mode == "race" and g.view == "cockpit" and g.race is not None and g.race.heat is not None:
            return "race" if g.race.course.track is not None else "tube"
        return None

    def step(self, stage, dt):
        """What the hands do; before the game reads its keys. stage: the vr.Stage, or None."""
        g, self.stage = self.game, stage
        if stage is not None and g.mode == "race" and not self.racing:
            g.view = "cockpit"
        self.racing = g.mode == "race"
        on = self._which()
        if on != self.kind:
            self.free()
            self.kind = on
            if on is not None:
                self.holds = self._made(on)
                self.sticks = MechSticks(self.holds)
                g.say("Squeeze the grips by the two sticks" if on == "mech" else
                      "Squeeze the grips by the yoke" if on == "tube" else "Squeeze the grips by the wheel", 4.0)
        if on is None:
            return
        if g.state != "play":                            # (reading, or at the pages: they're there, and let go)
            self.holds.drop()
            self._loose(0.0)
            return
        stage.grips = False
        self.holds.keep(g.gl)
        if self.holds.values and g.msg.startswith("Squeeze the grips"):
            g.msg_t = min(g.msg_t, 0.4)
        if on == "mech":
            self._mech(dt)
        elif on == "car":
            self._car()
        else:
            self._race()

    def free(self):
        """Lets go of it all: whoever drives does it as they would without a headset."""
        if self.holds is not None:
            self.holds.drop()
        self._loose(None)
        self.kind, self.holds, self.jets, self.mid, self.steer = None, None, 0.0, False, 0.0

    def _loose(self, legs):
        L = self.game.land
        if L is not None:
            L.by_legs, L.sides = legs, (False, False)

    @staticmethod
    def _made(on):
        if on == "mech":
            h = Holds([Stick("legs", place(np.add(LEGS, (0.0, 0.02, 0.0))), LONG, LEAN),
                       Stick("body", place(np.add(BODY, (0.0, 0.02, 0.0))), LONG, LEAN)])
            h.quiet = "held"
            return h
        if on == "tube":
            c = controls.make("wheel")
            h = Holds([Yoke("steer", place(YOKE), [g[1] for g in c.grips], 0.95, 0.062)])
        else:
            h = Holds([Wheel("steer", controls.WHEEL_AT, controls.RIM, controls.LOCK)])
        h.quiet = "all"
        return h

    # ------------------------------------------------------------------ a mech's sticks
    def _mech(self, dt):
        g, k = self.game, self.sticks
        kind = g.land.mech["kind"]
        k.step(g.t)
        self.jets = max(0.0, self.jets - dt)
        if k.both:                                       # off the ground, or fire from the sky
            if g.can_mech("jets"):
                self.jets = 0.4
            else:
                g.ctl.tapped.add("t")
        if k.middle:
            self.mid = True
        if k.weapon:
            self._weapons(kind)
        if k.mark:
            self._marks(kind)
        if kind == "builder" and g.raise_kind and "trigger" in self.stage.hands[1].pressed and k.pulls[1]:
            g.hits.add("a")

    def _weapons(self, kind):
        g, L = self.game, self.game.land
        if kind == "builder":
            g.ctl.tapped.add("x")
            return
        some = L.arsenal()
        L.armed = some[(some.index(L.armed) + 1) % len(some)] if L.armed in some else some[0]
        g.say(ARMS.get(L.armed, L.armed), 1.2)
        g.sound("equip", 0.25, 1.4)

    def _marks(self, kind):
        g = self.game
        if kind == "builder":
            g.ctl.tapped.add("b")
            return
        m = g.land.mark_next()
        g.say("Nobody's after you" if m is None else f"Marked: {self.name(m)}", 1.2)
        g.sound("ui_click", 0.3, 1.2)

    @staticmethod
    def name(m):
        """What somebody marked is called."""
        k = m.look
        if "mech" in k:
            return mechs.spec(k["mech"], k.get("who", "league")).name
        return str(k.get("name") or m.kind).capitalize()

    def _drive(self, a, dt):
        L, k = self.game.land, self.sticks
        kind, pulls = L.mech["kind"], k.pulls
        x, z = a["move"] if k.walk is None else (k.turn, k.walk)
        side = k.side
        if k.yaw is not None:
            self.mid = self.mid and abs(k.yaw) + abs(k.nod) < 0.02
            quick = dt if kind in ("light", "tank") else 0.7 * dt
            a["look"] = k.yaw * SPIN * quick, k.nod * NOD * quick
        if self.mid:
            most = 2.6 * dt
            a["look"] = max(-most, min(most, L.twist)), max(-most, min(most, -L.pitch))
            self.mid = abs(L.twist) + abs(L.pitch) > 0.02
        if L.dropping:                                   # (on its way down it goes where it's sent)
            x, L.by_legs, side = 0.0, 0.0, side + x
        else:
            L.by_legs = x
        a["move"] = max(-1.0, min(1.0, side)), z
        a["run"] = True
        a["scan"] = a.get("scan", False) or k.walk is not None and "stick" in self.holds.of("legs")[0].held
        a["jump"] = a["jump"] or self.jets > 0 or k.lift and self.game.can_mech("jets")
        L.sides = (False, False)
        if kind == "builder":
            a["fire"], a["dig"] = (pulls[1] and not self.game.raise_kind), pulls[0]
        elif kind == "giant":                            # (its shoulders, and its arm)
            a["fire"], a["dig"] = pulls
        elif L.armed in ("shields", "beam"):
            a["fire"], a["dig"] = False, any(pulls)
        else:
            a["fire"], a["dig"], L.sides = False, False, pulls

    # ------------------------------------------------------------------ a car's wheel
    def _wheel(self):
        """How far it's steered, -1 to 1: by the wheel, or by a thumb."""
        v = self.holds.values.get("steer")
        if v is None:
            x = self.stage.hands[0].stick[0]
            return gentle(x, 1.6) if abs(x) > 0.12 else 0.0
        v = v[0] if isinstance(v, tuple) else v
        return gentle(v, 1.15) if abs(v) > 0.015 else 0.0

    def _pedals(self):
        left, right = self.stage.hands
        go, stop = (h.trigger if h.on is None or h.holds is not None else 0.0 for h in (right, left))
        return go if go > 0.04 else 0.0, stop if stop > 0.04 else 0.0

    def _car(self):
        g, (left, right) = self.game, self.stage.hands
        for h, button, key in ((left, "first", "e"), (left, "second", "tab")):
            if button in h.pressed and h.on is None:
                g.ctl.tapped.add(key)
                h.buzz(0.3, 0.02)
        if ("stick" if g.land.mech["kind"] == "car" else "second") in right.pressed:
            g.ctl.tapped.add("l")

    def _go(self, a, dt):
        L, (left, right) = self.game.land, self.stage.hands
        go, stop = self._pedals()
        self.steer = L.by_legs = self._wheel()
        a.update(move=(0.0, go - stop), run=True, look=(0.0, -L.pitch * min(1.0, dt * 6.0)), dig=False,
                 jump="first" in right.held or "stick" in right.held and not self._flies(),
                 scan="stick" in left.held or a.get("scan", False),
                 fire="second" in right.held and L.mech["kind"] == "car")

    def _flies(self):
        kind = self.game.land.mech["kind"]
        return kind == "car" or kind in citycars.HOVER

    def _race(self):
        g = self.game
        if "first" in self.stage.hands[1].pressed and g.race.done:
            g.ctl.tapped.add("e")

    def feed(self, a, dt):
        """Into what the game's told (Voyage.acts), once it's read its keys."""
        if self.on == "mech":
            self._drive(a, dt)
        elif self.on == "car":
            self._go(a, dt)
        elif self.on is not None:
            left, right = self.stage.hands
            go, stop = self._pedals()
            self.steer, lift = self._wheel(), 0.0
            v = self.holds.values.get("steer")
            if self.on == "tube":
                lift = gentle(-v[1], 1.3) if v is not None else left.stick[1] if abs(left.stick[1]) > 0.12 else 0.0
            a.update(steer=self.steer, lift=lift, throttle=0.0 if stop > 0.5 else go, brake=stop,
                     boost=any({"first", "stick"} & h.held for h in (left, right)),
                     hand=any("stick" in h.held for h in (left, right)), hop="second" in right.pressed)

    # ------------------------------------------------------------------ what they're told
    def words(self, key):
        """What a key's called here, or None."""
        if self.on == "mech":
            free = "Let go of the left stick, X"
            return {"e": free, "@a": "Trigger", "t": "Both first buttons", "space": "Both first buttons",
                    "b": "Left stick's second button", "x": "Right stick's second button"}.get(key)
        if self.on == "car":
            return {"e": "X", "@a": "B", "space": "A", "tab": "Y"}.get(key)
        return None

    def tips(self):
        """What the hands' buttons do, for the bottom of the picture."""
        g = self.game
        if self.on == "mech":
            up = "jets" if g.can_mech("jets") else "your ship fires"
            second = "building, what to build" if g.land.mech["kind"] == "builder" else "next target, weapons"
            return f"Left stick: walk and turn    Right stick: body    Triggers: each side fires    " \
                   f"First buttons: sidestep, both: {up}    Second: {second}    Sticks in: scan, straight ahead"
        if self.on == "car":
            kind = g.land.mech["kind"]
            up = "up" if self._flies() else "handbrake"
            return f"Right trigger: go    Left trigger: brake    A: {up}    X: climb out" + \
                   ("    B: laser" if kind == "car" else "    B: lights") + "    Left stick in: scan" + \
                   ("    Right: lights" if kind == "car" else "" if self._flies() else "    Right: handbrake")
        if self.on is not None:
            more = "".join(f"    {b}: {w}" for b, w in (("A", "boost"), ("B", "hop")) if g.can_race(w))
            more += "    Stick in: handbrake" if g.can_race("handbrake") else "    Stick in: boost"
            return f"Right trigger: go    Left trigger: brake{more}"
        return ""

    def sight(self, f):
        """Where on the picture its guns point, as Voyage.spot() has it; None: in the middle."""
        g = self.game
        if self.on not in ("mech", "car") or g.pic.on is None:
            return None
        armed = self.on == "mech" or g.land.mech["kind"] == "car"
        x, y, ok = g.spot(f, g.pic.on[0][:3, :3] @ np.asarray(g.land.aim(), float) * 1000.0)
        return x, y, ok and armed

    # ------------------------------------------------------------------ to be drawn
    def _style(self):
        g = self.game
        who = g.land.mech["who"] if self.on in ("mech", "car") else "league"
        return who if who in controls.STYLES else STYLE.get(who, "league")

    def _parts(self, key, make):
        got = self.things.pop(key, None)
        if got is None:
            got = [(part, hifi_view.Thing(a)) for part, a in make()]
        self.things[key] = got
        while len(self.things) > 8:
            for _, t in self.things.pop(next(iter(self.things))):
                t.delete()
        return got

    def cab(self, pic):
        """For Picture._inside: what's round the driver, what they hold, and their arms."""
        g, W, style, out = self.game, self.stage.world.origin @ FLIP, self._style(), []

        def add(name, at, values):
            c = controls.make(name, style)
            now = c.at(values)
            for part, t in self._parts((name, style), lambda: [(k, s.arrays()) for k, s in c.parts.items()]):
                out.append((t, W @ at @ now[part]))

        if self.on == "mech":
            got = pic.drive_pose(g)
            if got is not None and "tub" in got[0].things:
                out.append((got[0].things["tub"], W @ place(tuple(-np.asarray(got[0].made.sat)))))
            for name, at in (("legs", LEGS), ("body", BODY)):
                s = self.holds[name]
                add("stick", place(at), {"pitch": s.ahead, "roll": s.aside})
            out += [(t, W) for _, t in self._parts(("posts", style), lambda: [("posts", self._posts(style))])]
        else:
            q = g.mech_on()
            got = pic._car(g) if q is not None and q["kind"] == "car" else None
            if got is not None and "tub" in got[0].things:
                out.append((got[0].things["tub"], W @ place(tuple(-np.asarray(got[0].made.eye)))))
            else:
                paint = traffic.PAINTS[q.get("paint", 0) % len(traffic.PAINTS)] if q is not None else (0.30, 0.34, 0.40)
                wide = 1.44 if q is not None else 1.16
                out += [(t, W) for _, t in self._parts(("cabin", style, paint, wide), lambda: [
                    ("cabin", controls.cabin(style, paint, wide))])]
            s = self.holds["steer"]
            if self.on == "tube":
                add("wheel", place(YOKE), {"turn": s.angle, "push": s.push})
            else:
                add("rim", controls.WHEEL_AT, {"steer": s.angle})
        out.extend(g.helm.body(pic, clip="sit") or ())
        return W, out, None

    @staticmethod
    def _posts(style):
        """What the sticks stand on, and what's before the driver's feet."""
        body, dark, metal, _ = controls.STYLES[style]
        s = geo.Solid()
        s.box((1.20, 0.62, 0.05), dark, 0.010, (0.0, -0.88, 1.02))
        for x in (-0.13, 0.13):
            s.box((0.11, 0.24, 0.02), metal, 0.006, matrix=place((x, -1.02, 0.90), pitch=32.0))
        for x, y, z in (LEGS, BODY):
            s.box((0.135, 0.035, 0.170), body, 0.012, (x, y - 0.030, z))
            s.box((0.075, 0.50, 0.085), dark, 0.014, (x, y - 0.29, z + 0.01))
            s.tube([(x, y - 0.06, z), (x * 1.35, y - 0.06, z)], 0.018, metal, 12)
        return s.arrays()

    def bars(self):
        """{side: a 4x4 matrix for the fist that's on something}, from the eye."""
        return {i: m for i, (_, m) in self.holds.bars().items()} if self.holds is not None else {}
