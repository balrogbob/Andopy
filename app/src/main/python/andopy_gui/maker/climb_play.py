"""Plays a climbing project (mode "climb"): its cliffs in turn, climbed by hand in a headset, each with a bell to ring
at the top. It's the one kind of game that needs a headset; on a flat screen there's only the cliff to look at.

    from andopy_gui.maker import climb_play
    game = climb_play.Climbs(project, view, ui)
    gl.run(view, game.frame)

Squeeze the grip where there's something to close your fingers over, and pull: the hand stays and it's you that moves.
The chalked holds are the way up, but an edge is an edge, wherever it is. A small one tires the hand, which buzzes
before it slips. Pull yourself over a ledge and let go to stand on it: that's where a fall puts you. A (or C) pushes
off with the legs; the left stick walks, on a ledge; the right one turns. Menu, or Esc, is the menu. What's on the
screen is maker/crag_view.py, and the rules are maker/climb.py over procibattle's crag.

Scripts may have these hooks, called with this Climbs (game.run is the climb.Run: took, falls, got, ledge, high, tired;
game.crag the crag.Crag; game.pos your feet): on_start(game), on_climb(game, spec) as each begins, on_grip(game, hand,
long) (0 left, 1 right; the seconds it could hang there, math.inf for a good hold), on_slip(game, hand), on_ledge(game,
n), on_crystal(game, n) (how many so far), on_fall(game, far), on_climb_won(game, stars), on_lost(game),
on_update(game, dt), on_won(game) once every climb is done, and on_save(game) and on_load(game, data). game.say(text)
puts up a line, and game.flags is a dict that's saved.
"""
import math

import numpy as np

from andopy_gui import afoot, imgui, physics, prizes, procgen, scene, vr, wayback
from andopy_gui.maker import climb, crag_view, stages
from andopy_gui.maker.modes import forward, right_of

TALL, WALK = 1.6, 2.2                           # the eyes' height; metres a second
EDGE = 0.3                                      # how near the side of the wall you may go


class Hands(afoot.Climber):
    """The climber: what can be held is what the crag says can be. grips: what each hand has hold of, or None."""

    LEAP = 4.0

    def __init__(self, world, crag):
        super().__init__(world, None, TALL)
        self.crag, self.grips = crag, [None, None]

    def _take(self, i, h, q, head):
        g = self.crag.grip(q)
        if g is not None:
            self.holds[i], self.grips[i] = q, g
            self.took.append(i)
            h.buzz(0.6 if math.isinf(g.long) else 0.3, 0.05)

    def slip(self, i):
        self.holds[i] = None

    def put(self, p):
        """Stands you at p."""
        self.off, self.on, self.holds, self.grips = True, True, [None, None], [None, None]
        self.p, self.v, self.slack, self._past = np.array(p, float), np.zeros(3), np.zeros(3), []


class Climbs(stages.Stages):
    KIND = "climb"
    PAD = {"start": ("Escape", "Menu"), "a": ("c", "Push off")}
    BACK = (0.08, 0.10, 0.14, 1)

    # ------------------------------------------------------------------ what a game says
    def settings(self):
        return climb.settings(self.project)

    def list(self):
        return self.st["climbs"]

    def setup(self):
        self.crag = self.place = self.world = self.hands = self.run = self.wind = None
        self.cam = scene.Camera(near=0.04, far=1500.0, fov=72.0)
        self.cam.kind, self.cam.tall = "inside", TALL
        self.walk = self.stick((0.0, 0.45, 0.4, 1.0), 70, "move")
        self.area = self._own(self.pad.drag((0.0, 0.0, 1.0, 1.0), name="look"))
        self.push = self.button((0.80, 0.72, 0.98, 0.96), "push")
        self.keys.lock_wanted = True
        self.yaw = self.pitch = 0.0
        self.shut, self.swing, self.ringing, self.was = 0.0, 0.0, 0.0, [None, None]
        self.near, self.top_y, self.ended, self.round = [False, False], 0.0, 0.0, [0.0, 0.3, 9.0]

    @property
    def spec(self):
        return self.list()[self.index]

    @property
    def stage(self):
        """The headset's stage, with the player in the picture, or None."""
        s = vr.stage(self.view)
        return s if s is not None and s.world.want else None

    @property
    def pos(self):
        return tuple(float(q) for q in self.hands.at) if self.hands is not None else self.run.at

    def build(self):
        yield 0.1, "Raising a cliff"
        crag = climb.wall(self.spec)
        yield 0.5, "Growing the valley under it"
        if self.place is not None:
            self.place.delete()
            self.place = None
        self.place = crag_view.Place(crag, self.spec["hour"])
        yield 0.95, "Chalking the holds"
        return crag

    def begin(self, made, state):
        self.close()
        self.crag, spec = made, self.spec
        self.run = climb.Run(spec, made, state)
        if not self.editor:
            self.run.ask = prizes.death
        self.yaw, self.pitch, self.shut = 180.0, 0.0, 0.0
        self.swing = self.ringing = self.ended = 0.0
        self.was, self.near = [None, None], [False, False]
        y = made.top
        x = (-1 if made.crystals and made.crystals[-1][0] > 0 else 1) * min(1.0, made.p["wide"] / 2 - 0.9)
        self.bell = (x, y, made.out(x, y - 0.05) - 1.1)
        self.round = [0.35, min(4.0, y * 0.4), min(16.0, 7.0 + y * 0.35)]        # (a flat screen's look at it)
        self.wind = procgen.play("amb_wind", 0.12, loop=True)
        self.top_y = 0.0
        self.way = wayback.Way(self.view)       # (the portal at its foot, if it was opened from the hub)
        self.way.at(climb.Run(spec, made).at, (0.0, 0.0, -1.0))
        if state is None:
            self.opening(spec, climb.words(spec) + ". Squeeze the grips to hold on.")
            self.scripts.call("on_climb", self, spec)

    def close(self):
        if self.world is not None:
            self.world.close()
        self.world = self.hands = None
        if self.wind is not None:
            self.wind.stop()
            self.wind = None

    def stopped(self):
        self.close()
        s = vr.stage(self.view)
        if s is not None:
            s.dress()

    def snapshot(self):
        return self.run.kept() if self.run is not None and self.run.state == "climbing" and self.run.started else None

    def fits(self, k, state):
        return state.get("key") == climb.key(self.list()[k])

    @property
    def over(self):
        return self.state == "play" and self.run.state != "climbing" and self.ended <= 0

    # ------------------------------------------------------------------ each frame
    def _open(self):
        """The cliff, solid, once there are hands to climb it with."""
        self.world = w = physics.World(view=self.view)
        w.fixed(physics.Mesh(self.place.corners, self.place.triangles))
        w.fixed(physics.Mesh(*self.place.sides))
        w.fixed(physics.Floor(0.0))
        self.hands = Hands(w, self.crag)
        self.hands.put(self.run.at)
        skin, sleeve = self.st["skin"], self.st["sleeve"]
        if skin:
            self.stage.dress(like=("skin_" + skin, sleeve or "cloth_grey"))

    def look(self, f):
        self.walk.enabled = self.walk.enabled and self.stage is not None
        if self.stage is None:
            if self.world is not None:
                self.run.at = self.run.at if self.hands.off and not self.hands.on else self.pos
                self.world.close()
                self.world = self.hands = None
            a, y, far = self.round
            c = self.crag
            mid = c.out(0.0, min(y, c.top - 0.1))
            self.cam.position = np.array((math.sin(a) * far, y + 0.6, mid + math.cos(a) * far), np.float32)
            self.cam.target = np.array((0.0, y + far * 0.05, mid), np.float32)
            return
        if self.world is None:
            self._open()
        self._eyes()

    def _eyes(self):
        eye = np.asarray(self.hands.at, float) + (0, TALL, 0)
        self.cam.position = eye.astype(np.float32)
        self.cam.target = (eye + forward(self.yaw, self.pitch)).astype(np.float32)

    def controls(self, dt):
        k, s = self.keys, self.pad.scale
        dx, dy = k.look(self.area)
        if self.stage is None:
            a, y, far = self.round
            a = max(-1.1, min(1.1, a - dx / s * 0.004 + k.axis(("a", "left"), ("d", "right")) * dt))
            y += dy / s * 0.02 + k.axis(("s", "down"), ("w", "up")) * 5 * dt
            self.round = [a, max(0.6, min(self.crag.top + 1.5, y)), max(3.0, min(22.0, far - k.wheel))]
            return
        self.yaw -= dx / s * 0.3
        self.pitch = max(-80.0, min(80.0, self.pitch - dy / s * 0.3))
        mx, my = self.walk.value
        mx, my = mx + k.axis(("a", "left"), ("d", "right")), my + k.axis(("w", "up"), ("s", "down"))
        want = (forward(self.yaw) * -my + right_of(self.yaw) * mx) * WALK / max(1.0, math.hypot(mx, my))
        self.move(dt, want, k.jump(self.push))

    def move(self, dt, want=(0.0, 0.0, 0.0), jump=False):
        """dt seconds of the climber's: their hands, and what comes of it."""
        c, run = self.hands, self.run
        if self.shut > 0:                       # the eyes are shut a moment, after a fall
            was, self.shut = self.shut, max(0.0, self.shut - dt)
            if was > 0.35 >= self.shut:
                c.put(run.at)
                self.yaw, self.top_y = 180.0, run.at[1]
            return
        if c.step(dt, c.p, forward(self.yaw), want, jump) is None:
            c.off = True                        # (the headset's hands aren't there yet: it's still this that moves you)
            return
        self._keep_in(c)
        self.way.step(c.p, forward(self.yaw))
        for i in c.took:
            long = c.grips[i].long
            self.play("piece_tap" if math.isinf(long) else "footstep_gravel", 0.35, 0.8,
                      at=c.holds[i], camera=self.cam)
            self.scripts.call("on_grip", self, i, long)
        self._tire(dt)
        self._hands(dt)
        if c.held or c.on:
            self.top_y = c.p[1]
            run.high = max(run.high, self.top_y)
        if c.landed:
            self.play("footstep_stone", min(0.8, 0.2 + 0.08 * c.landed), 0.85)
        if c.on and not c.slack.any():
            n = run.stood(c.p)
            if n:
                self.play("discovery" if n > len(self.crag.ledges) else "ui_confirm", 0.4)
                self.say("The top! Now the bell." if n > len(self.crag.ledges) else
                         f"A ledge, {c.p[1]:.0f} m up. A fall won't take you lower than this.", 3.5)
                self.scripts.call("on_ledge", self, n)
                self.save()
        elif not c.held and self.top_y - c.p[1] > climb.FALL:
            far = self.top_y - c.p[1]
            run.fell()
            self.shut = 0.7
            self.play("whine", 0.25, 0.6)
            self.rumble_all(0.7, 0.2)
            self.scripts.call("on_fall", self, float(far))
            if run.state == "lost":
                self.finished()

    def _keep_in(self, c):
        """On the wall and before it, not round its corners."""
        wide = self.crag.p["wide"] / 2 - EDGE
        x = max(-wide, min(wide, c.p[0]))
        z = min(self.crag.out(x, min(c.p[1] + 0.05, self.crag.top - 0.05)) + 5.0, c.p[2])
        if c.p[1] > self.crag.top - 0.3:
            z = max(z, self.crag.corner[2] + 0.35)
        c.p[0], c.p[2] = x, z

    def _tire(self, dt):
        c, run = self.hands, self.run
        long = [g.long if h is not None else None for h, g in zip(c.holds, c.grips)]
        before = list(run.tired)
        for i in run.step(dt, long):
            c.slip(i)
            self.play("pick_rock", 0.35, 1.3)
            self.scripts.call("on_slip", self, i)
        for i, s in enumerate(self.world.hands.sides):
            t = run.tired[i]
            if t > 0.55 and t > before[i]:      # (quicker and harder, the nearer it is to slipping)
                every = 0.5 - 0.42 * (t - 0.55) / 0.45
                if int(run.took / every) != int((run.took - dt) / every):
                    s.hand.buzz(0.15 + 0.6 * t, 0.03)
        if run.state == "lost":
            self.finished()

    def rumble_all(self, hard, seconds):
        for s in self.world.hands.sides:
            s.hand.buzz(hard, seconds)

    def places(self):
        """Where each hand is in the world, or None if it isn't there."""
        turn, eye = self.stage.world.origin[:3, :3], np.asarray(self.hands.at, float) + (0, TALL, 0)
        return [eye + turn @ s.hand.grip.p if s.hand.here else None for s in self.world.hands.sides]

    def _hands(self, dt):
        """What the hands come to: a hold, a crystal, the bell."""
        run, c = self.run, self.hands
        bell = np.array(self.place.bell_middle(self.bell))
        for i, p in enumerate(self.places()):
            was, self.was[i] = self.was[i], p
            if p is None:
                continue
            near = c.holds[i] is None and self.crag.grip(p) is not None
            if near and not self.near[i]:
                self.world.hands.sides[i].hand.buzz(0.12, 0.012)       # fingers find an edge
            self.near[i] = near
            for _ in run.touch(p):
                self.play("gem", 0.8)
                self.world.hands.sides[i].hand.buzz(0.5, 0.08)
                n, of = len(run.got), len(self.crag.crystals)
                self.say(f"A crystal: {n} of {of}" + (". That's all of them!" if n == of else ""), 3.0)
                self.scripts.call("on_crystal", self, n)
            if was is not None and np.linalg.norm((p - bell) * (1, 0.8, 1)) < 0.34 and self.ringing <= 0.6:
                fast = float(np.linalg.norm(p - was)) / max(dt, 1e-3)
                if fast > 0.25:
                    self.ring(i, min(1.0, 0.4 + fast * 0.2), 1.0 if p[2] < was[2] else -1.0)

    def ring(self, hand=1, hard=1.0, way=1.0):
        """The bell's struck."""
        self.ringing, self.swing = 2.6, way * 26.0 * hard
        self.play("crossing_bell", 0.9 * hard, 0.7, gap=0.2)
        self.world.hands.sides[hand].hand.buzz(0.8, 0.12)
        if self.run.state != "climbing":
            return
        if self.run.ring():
            self.finished()
        else:
            left = int(self.spec["need"]) - len(self.run.got)
            self.say(f"Not yet: {left} more crystal{'s' if left > 1 else ''} first.", 4.0)

    def finished(self):
        """The climb's over, one way or the other."""
        run = self.run
        if run.state == "won":
            n = climb.stars(self.spec, run)
            self.ended = 1.6                    # (long enough to hear it)
            self.play("quest_complete", 0.7)
            self.won(n)
            self.scripts.call("on_climb_won", self, n)
        else:
            self.ended = 0.8
            self.play("fail", 0.6)
            self.scripts.call("on_lost", self)
        self.save()

    def step(self, dt):
        if self.held:
            dt = 0.0
        self.ringing, self.ended = max(0.0, self.ringing - dt), max(0.0, self.ended - dt)
        if self.world is not None:
            self.world.step(dt, np.asarray(self.hands.at, float) + (0, TALL, 0))
            self._eyes()
        if self.wind is not None:
            high = self.hands.at[1] if self.hands is not None else 0.0
            self.wind.volume = 0.08 + min(0.5, 0.018 * max(0.0, high))
        if dt:
            self.scripts.call("on_update", self, dt)

    # ------------------------------------------------------------------ the picture
    def draw_world(self, f):
        p, t = self.place, self.time
        p.bright = max(0.0, abs(self.shut - 0.35) / 0.35) if self.shut > 0 else 1.0
        p.draw(self.cam, f, t)
        for k in range(len(self.crag.crystals)):
            if k not in self.run.got:
                p.gem(self.run.gem(k), t)
        if self.stage is not None:
            self.way.draw(self.cam, f, p.lights)
        k = self.ringing / 2.6
        p.bell(self.bell, self.swing * k * math.cos((2.6 - self.ringing) * 7.0))
        procgen.renderer().end()

    def hud(self, f):
        dl, s, run = imgui.get_background_draw_list(), self.pad.scale, self.run
        n, of = len(run.got), len(self.crag.crystals)
        if self.stage is None:
            self._no_headset(f)
            return
        text = f"{max(0.0, self.hands.p[1]):.0f} of {self.crag.top:.0f} m     {stages.clock(run.took, 0)}"
        if self.spec["limit"]:
            text += f" of {stages.clock(self.spec['limit'], 0)}"
        if of:
            text += f"     Crystals {n} of {of}"
        if run.falls:
            text += f"     Falls {run.falls}"
        w, h = imgui.calc_text_size(text)
        x, y = (f.width - w) / 2, f.height * 0.88
        dl.add_rect_filled((x - 10 * s, y - 5 * s), (x + w + 10 * s, y + h + 5 * s), imgui.color_u32(0, 0, 0, 0.45),
                           6.0)
        dl.add_text((x, y), imgui.color_u32(1, 1, 1, 0.95), text)
        for i, side in enumerate((-1, 1)):      # each hand's strength, while there's less than all of it
            t = run.tired[i]
            if t > 0.02:
                cx, wide = f.width / 2 + side * f.width * 0.16, f.width * 0.10
                y1 = y - 16 * s
                dl.add_rect_filled((cx - wide / 2, y1), (cx + wide / 2, y1 + 7 * s), imgui.color_u32(0, 0, 0, 0.5), 3.0)
                dl.add_rect_filled((cx - wide / 2, y1), (cx + wide * (0.5 - t), y1 + 7 * s),
                                   imgui.color_u32(min(1.0, 0.4 + t), 1.0 - 0.75 * t, 0.25, 0.95), 3.0)
        self.words(f, f.height * 0.70)

    def _no_headset(self, f):
        """On a flat screen."""
        on = vr.stage(self.view) is not None
        lines = [self.spec["name"], climb.words(self.spec) + ".", "",
                 "This one is climbed by hand, in a VR headset."] + (
                     ["Hold Menu and press B to step in."] if on else
                     ["Put yours on, and start it with   andopy run --vr"])
        dl, s = imgui.get_background_draw_list(), self.pad.scale
        sizes = [imgui.calc_text_size(q or " ") for q in lines]
        wide, y = max(w for w, _ in sizes), f.height - sum(h * 1.25 for _, h in sizes) - 30 * s
        x = f.width / 2
        dl.add_rect_filled((x - wide / 2 - 16 * s, y - 10 * s), (x + wide / 2 + 16 * s, f.height - 18 * s),
                           imgui.color_u32(0, 0, 0, 0.55), 8.0)
        for q, (w, h) in zip(lines, sizes):
            dl.add_text((x - w / 2, y), imgui.color_u32(1, 1, 1, 0.95), q)
            y += h * 1.25

    def menu_extras(self):
        imgui.text_wrapped(climb.words(self.spec) + f". Within {stages.clock(climb.par(self.spec), 0)} is a star.")
        if self.hands is not None and imgui.button("Back to the last ledge", (-1, 40 * self.pad.scale)):
            self.hands.put(self.run.at)
            self.menu_open = False

    def ending(self, f):
        run, won = self.run, self.run.state == "won"
        self.centred(f, ("Up!" if won else run.why) + "###end", 380)
        if won:
            stages.star_row(climb.stars(self.spec, run), size=14 * self.pad.scale)
            for what, got in climb.feats(self.spec, run):
                (imgui.text if got else imgui.text_disabled)(("+  " if got else "-  ") + what)
            falls = "no falls" if not run.falls else "one fall" if run.falls == 1 else f"{run.falls} falls"
            imgui.text_disabled(f"{self.crag.top:.0f} m in {stages.clock(run.took, 0)}, with {falls}")
        else:
            imgui.text_wrapped(f"You were {run.high:.0f} m up, of {self.crag.top:.0f}.")
        self.end_buttons(won)
        imgui.end()


def play(project, title=None):
    """Plays a climbing project in a window of its own."""
    stages.play(Climbs, project, title)
