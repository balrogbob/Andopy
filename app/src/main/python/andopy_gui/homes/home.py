"""Your home: a house of your own on the street that has no end (street.py), to walk about in and to build with your
hands, in a headset or on a screen.

    home = Home(view)                         # or Home(view, came="backrooms"): far down the street, on foot
    gl.run(view, home.frame); home.close()

It's a level of the backrooms, and it has an arch to the hub: there's a way out of there. Some plots are free, and yours
for the building. While you've no home on it, and have come from the backrooms, there's somebody else about (walks.py).

What's kept is shelf.py's: each house is a program that builds it. The tools are builder.py's, and their window is
panel.py's; what stands on a plot is a site.py Site.
"""
import math
import os
import queue
import random
import threading

import numpy as np

from procibattle import joinery
from procibattle.joinery import JoineryError

from andopy_gui import afoot, controls, imgui, physics, procgen, scene, touch, vr, wayback
from andopy_gui.gl import gles as g
from andopy_gui.homes import builder, panel, scenery, shelf as shelves, site, street, walks
from andopy_gui.leaves import Leaves
from andopy_gui.maker import hifi_view, planet_view
from andopy_gui.maker.modes import forward, right_of

EYE, TALL, WALK, RUN, FLY = 1.65, 1.66, 2.2, 4.6, 3.2    # metres; metres a second
SEEN, SOLID, GONE = 5 * street.WIDE + 1, 34.0, 48.0      # how far along houses are there; can be bumped into; no longer
ENOUGH = 8                                               # steps: it's somebody's home, then
ARCH = (-7.0, 0.0, 11.9)                                 # the way to the hub: on your own lawn, turned to the house
CARD, EDGE = (470, 640), 3                               # pixels of the tools' panel, and between it and the HUD
COLOUR, TINT = (1.0, 0.80, 0.52), (0.50, 0.24, 0.10)
PAD = {"start": ("Escape", "Menu"), "a": ("e", "Use"), "lt": ("shift_l", "Run"), "y": ("b", "Build")}
MAKING = {"start": ("Escape", "Menu"), "lt": ("shift_l", "Fast"), "y": ("b", "Done building"), "rt": ("f1", "Do it"),
          "a": ("r", "Turn"), "b": ("z", "Undo"), "lb": ("q", "Down"), "rb": ("x", "Up")}


class Walker(afoot.Climber):
    """Somebody on the street."""

    def __init__(self, world):
        super().__init__(world, _low, TALL)
        self.off = self.on = True

    def go(self, dt, ahead, want, jump):
        if self.world.hands is not None:
            self.step(dt, self.p, ahead, want, jump)
            self.off = True
        else:
            self.landed, self.holds = 0.0, [None, None]
            self._go(dt, want, jump)
        return self.at


def _low(p):
    return -street.LOW if street.KERB < p[2] < street.KERB + street.ROAD else 0.0


class Plot:
    """One of the street's. b: what stands there (None: nothing yet); own: whether you can build on it; sites: while
    it's near, the house and what's before it."""

    def __init__(self, n):
        self.n, self.base = n, street.base(n)
        self.b = self.front = self.far = None
        self.own, self.lamps, self.sites, self.arrays = street.kind(n) != "house", [], [], []

    def make(self):
        """What takes a while: on another thread."""
        self.b = None if self.own else street.house(self.n)
        self.front = street.front(self.n, getattr(self.b, "drive", None))
        for b in (self.b, self.front):
            if b is not None:
                self.arrays.append(b.solid().arrays())
                self.lamps += site.glowing(b, b.things(), self.base)
        return self

    def upload(self):
        self.far = [hifi_view.Thing(a) for a in self.arrays]
        self.arrays = []

    def clear(self):
        for s in self.sites:
            s.clear()
        self.sites = []

    def delete(self):
        self.clear()
        for t in self.far or ():
            t.delete()
        self.far = None


class Home:
    """See the module's doc. mode: "loading", "street"; building: whether you are; p: your feet."""

    def __init__(self, view, came="hub", who=None, shelf=None, seed=None):
        self.view, self.ui, self.keys, self.pad = view, imgui.Renderer(view), controls.Controls(view), touch.layer(view)
        self.stick = self.pad.stick((0.0, 0.45, 0.4, 1.0), radius=70, name="move")
        self.drag = self.pad.drag((0.4, 0.0, 1.0, 1.0), name="look")
        self.cam = scene.Camera(near=0.05, far=200.0, fov=72.0)
        self.cam.kind, self.cam.position = "inside", np.zeros(3, np.float32)
        self.came, self.who, self.shelf = came, who, shelf or shelves.Shelf()
        self.rng = random.Random(seed)
        self.mode, self.running, self.hub, self.time, self.shut = "loading", True, None, 0.0, 1.0
        self.menu_open, self.building, self.said, self._said_at = False, False, "", -99.0
        self.world = physics.World(substeps=3, view=view)
        self.world.fixed([physics.Floor(-street.LOW)], friction=0.8)
        self.leaves = Leaves(self.world)
        m = wayback_at()
        self.world.fixed([physics.Box((0.42, 2.9, 0.5), (s * 1.0, 1.45, 0.0)) for s in (-1, 1)], m)
        self.arch = m
        self.walker = Walker(self.world)
        self.yaw, self.pitch, self._was, self._stepped = 0.0, 0.0, None, 0.0
        self.plots, self._asked, self._todo, self._made = {}, set(), queue.Queue(), queue.Queue()
        self.houses, self.changed, self._saved = {}, set(), 0.0
        if came != "backrooms" and not self.shelf.homes:         # (what's there the first time)
            b = shelves.cottage(self.shelf.new_name("cottage"))
            self.houses[0], self.shelf.homes[0] = b, b.name
            self.changed.add(0)
        self.strays = walks.Strays(self._stands, self.rng.randrange(1 << 30)) if came == "backrooms" else None
        self.builder = builder.Builder(shelves.plot(), self.sound)
        self.on = None                                   # the number of the plot that's being built on
        self.panel = panel.Panel(self.builder, ("House", self._page))
        self.tools = vr.Panel(None, None, 0.40, near=True)
        self.tools.arm = 0
        self._name, self._ghost, self._both, self._mouse = "", {}, None, None
        self.scenery = self.look = self.art = None
        self._shade, self._version, self._wind = None, 0, None
        self._start()
        threading.Thread(target=self._work, daemon=True).start()

    # ------------------------------------------------------------------ where one comes in
    p = property(lambda self: self.walker.p, doc="Your feet.")
    at_home = property(lambda self: any(len(b.steps) >= ENOUGH for b in self._own().values()) or any(
        n not in self.houses for n in self.shelf.homes), doc="Whether somebody lives here: you.")

    def _start(self):
        """Before the arch; or from the backrooms, a good way off from it."""
        if self.came == "backrooms":
            way = self.rng.choice((-1, 1))
            self.walker.p = np.array((way * (self.rng.uniform(4.0, 6.0) * street.WIDE), -street.LOW,
                                      street.KERB + street.ROAD / 2))
            self.yaw = self.rng.choice((-90.0, 90.0))
        else:
            n = self.arch[:3, 2]
            self.walker.p = self.arch[:3, 3] + n * 1.3
            self.yaw = math.degrees(math.atan2(-self.walker.p[0], -self.walker.p[2] + 2.0))
        self.walker.v, self.walker.on, self._was = np.zeros(3), True, None

    @property
    def stage(self):
        s = vr.stage(self.view)
        return s if s is not None and s.world.want else None

    def _work(self):
        """The other thread: houses, as they're asked for."""
        while True:
            n = self._todo.get()
            if n is None:
                return
            try:
                self._made.put(Plot(n).make())
            except Exception as e:  # noqa: BLE001  (a plot without a house, then: and it's said why)
                q = Plot(n)
                q.front = street.front(n)
                self._made.put(q)
                print(f"number {n} of the street: {type(e).__name__}: {e}")

    def _own(self):
        return self.houses

    def _stands(self, n):
        """For those who walk there: what's on a plot, or None if it isn't known yet."""
        q = self.plots.get(n)
        return None if q is None else q.b if q.b is not None else self.houses.get(n) or _nothing()

    def _house(self, n):
        """What you've built on a plot, or nothing yet: a Building."""
        if n not in self.houses:
            name = self.shelf.homes.get(n)
            b = None
            if name:
                try:
                    b = self.shelf.open(name)
                except (JoineryError, OSError) as e:
                    self.say(f"{name} can't be put up: {e}")
                except Exception as e:  # noqa: BLE001  (it's a program of the player's own: anything can be wrong)
                    self.say(f"{name}'s program stopped: {type(e).__name__}: {e}")
            if b is None:
                b = shelves.plot(self.shelf.new_name("house"))
                b.broken = name                          # (that file is left as it is)
            self.houses[n] = b
        return self.houses[n]

    # ------------------------------------------------------------------ what's round you
    def _round(self, dt):
        """Houses come and go as you walk: a little of it each frame."""
        x = float(self.p[0])
        for n in street.near(x, SEEN):
            if n not in self._asked:
                self._asked.add(n)
                self._todo.put(n)
        if self._made.qsize():
            q = self._made.get()
            q.upload()
            self.plots[q.n] = q
            self._version += 1
            return
        for n, q in list(self.plots.items()):
            far = abs(q.base[0, 3] - x)
            if far > SEEN + street.WIDE:
                q.delete()
                del self.plots[n]
                self._asked.discard(n)
                return
            if q.sites and far > GONE:
                q.clear()
                self._version += 1
                return
        for q in sorted(self.plots.values(), key=lambda q: abs(q.base[0, 3] - x)):
            if abs(q.base[0, 3] - x) < SOLID and not q.sites:
                q.sites = [site.Site(b, self.world, self.sound, q.base, self.leaves)
                           for b in ([self._house(q.n)] if q.own else [q.b]) + [q.front]]
                for s in q.sites:
                    s.update(draw=False)
                return
            if q.sites and not all(s.painted for s in q.sites):
                for s in q.sites:
                    s.update()
                self._version += 1
                return

    ready = property(lambda self: all(n in self.plots and self.plots[n].sites and
                                      all(s.painted for s in self.plots[n].sites)
                                      for n in street.near(float(self.p[0]), SOLID - 1.0)),
                     doc="Whether what's near is there.")

    # ------------------------------------------------------------------ each frame
    def frame(self, f):
        if self.hub is not None:                         # (that's where one is, now)
            return self.hub.frame(f)
        dt = min(f.dt, 0.05)
        self.time += dt
        s = vr.stage(self.view)
        if s is not None:
            s.leaving = self.save
        self.keys.pads.bind(MAKING if self.building else PAD)
        self.keys.lock_wanted = not self.building or not self.keys.mouse
        inside = self.mode == "street" and not self.menu_open
        self.keys.update(playing=inside)
        self.stick.enabled = self.drag.enabled = inside
        getattr(self, "_" + self.mode)(f, dt)
        self.keys.end_frame()
        return self.running

    def _loading(self, f, dt):
        if self.scenery is None:
            self.scenery = scenery.Scenery(self.shelf.hour)
            self.look = hifi_view.View()
            self.art = wayback._Art("The hub", os.environ.get(wayback.PICTURE))
        self._round(dt)
        near = street.near(float(self.p[0]), SOLID - 1.0)
        self.done = sum(0.6 * (n in self.plots) + 0.4 * (n in self.plots and bool(self.plots[n].sites)) for n in near)
        self.done /= len(near)
        if self.ready:
            self.mode, self.shut = "street", 1.0
        scene.clear((0.03, 0.035, 0.05, 1))
        self.ui.new_frame(f)
        self._words(f, "Your home" if self.came != "backrooms" else "The street", 0.44, 1.6)
        w, h = f.width * 0.3, 8 * self.pad.scale
        x, y, dl = (f.width - w) / 2, f.height * 0.56, imgui.get_background_draw_list()
        dl.add_rect_filled((x, y), (x + w, y + h), imgui.color_u32(1, 1, 1, 0.12), h / 2)
        dl.add_rect_filled((x, y), (x + max(h, w * self.done), y + h), imgui.color_u32(1.0, 0.8, 0.5, 0.95), h / 2)
        self.ui.render()

    def _street(self, f, dt):
        self.shut = max(0.0, self.shut - dt * 1.2)
        self._round(dt)
        k, typing = self.keys, self.ui.io.want_text_input
        if k.tap("escape"):
            if self.building and not self.menu_open and self.builder.busy:
                self.builder.drop()
            elif self.building and not self.menu_open and self.stage is None:
                self.build(False)
            else:
                self.menu_open = not self.menu_open
        if not self.menu_open:
            if k.tap("b") and not typing:
                self.build(not self.building)
            self._look_about(dt)
            if self.building:
                self._fly(dt, typing)
            else:
                self._walk(dt, typing)
        self._sites(dt)
        if self.building and not self.menu_open:
            self._make(f, dt, typing)
        if self.strays is not None:
            self._strays(dt)
        if self.time - self._saved > 60.0 and self.changed and not self.builder.busy:
            self.save()
        self._hum()
        if self.hub is not None or not self.running:
            return
        self._draw(f)
        self.ui.new_frame(f)
        self._windows(f)
        if self.shut > 0 and self.stage is None:
            imgui.get_foreground_draw_list().add_rect_filled((0, 0), (f.width, f.height),
                                                             imgui.color_u32(0, 0, 0, min(1.0, self.shut)))
        self.ui.render()

    # ------------------------------------------------------------------ on your feet
    def eye(self):
        """Where your eyes would be, standing up straight."""
        return self.walker.at + (0.0, EYE, 0.0)

    def _seat(self):
        """The headset's own axes, in the street's: a 4x4 matrix."""
        W = np.array(self.stage.world.origin, float)
        W[:3, 3] += self.eye()
        return W

    def head(self):
        s = self.stage
        return self.eye() if s is None or not s.world.on else (self._seat() @ (*s.head.p, 1.0))[:3]

    def ahead(self):
        s = self.stage
        return forward(self.yaw, self.pitch) if s is None or not s.world.on else \
            -(s.world.origin[:3, :3] @ s.head.R)[:, 2]

    def _look_about(self, dt):
        k, s = self.keys, self.pad.scale
        if self.building and k.mouse and not k.pads.active and self.stage is None:       # (the right button looks)
            p, was = k.pointer, self._mouse
            self._mouse = p if k.down(3) else None
            dx, dy = (0.0, 0.0) if was is None or self._mouse is None else (p[0] - was[0], p[1] - was[1])
            k.look(self.drag)
        else:
            dx, dy = k.look(self.drag)
        self.yaw -= dx / s * 0.3
        self.pitch = max(-85.0, min(85.0, self.pitch - dy / s * 0.3))

    def _want(self, typing):
        k = self.keys
        mx, my = self.stick.value
        if not typing:
            mx, my = mx + k.axis(("a", "left"), ("d", "right")), my + k.axis(("w", "up"), ("s", "down"))
        return mx, my

    def _walk(self, dt, typing):
        k, w = self.keys, self.walker
        mx, my = self._want(typing)
        go = (forward(self.yaw) * -my + right_of(self.yaw) * mx) / max(1.0, math.hypot(mx, my))
        go = go * (RUN if k.down("shift_l", "shift") else WALK)
        jump, use = not typing and k.tap("space"), not typing and k.tap("e")
        if use:
            d = self._door()
            if d is not None:
                d[0].touch(d[1])
            else:
                jump = jump or self.stage is not None or k.pads.active
        was, on = w.p.copy(), w.on
        w.go(dt, forward(self.yaw), go, jump)
        if w.landed > 1.5:
            self.sound("footstep_stone", min(0.4, w.landed * 0.06))
        if on:
            self._stepped += float(np.linalg.norm((w.p - was)[[0, 2]]))
            if self._stepped > 0.78:
                self._stepped = 0.0
                z = min(w.p[2], street.ACROSS - w.p[2])
                self.sound("footstep_wood" if w.p[1] > 0.12 else "footstep_grass" if z < street.WALK else
                           "footstep_stone", 0.15)
        self._through()

    def _fly(self, dt, typing):
        """While building nothing's in your way, and you can be anywhere."""
        k, w, s = self.keys, self.walker, self.stage
        mx, my = self._want(typing)
        up = 0.0 if typing else k.axis(("q", "page_down"), ("x", "page_up", "space"))
        ahead = forward(self.yaw, self.pitch if s is None and k.mouse else 0.0)
        if s is not None:
            y = s.hands[1].stick[1]
            up += y if abs(y) > 0.35 and s.hands[1].on is None else 0.0
        v = (ahead * -my + right_of(self.yaw) * mx) / max(1.0, math.hypot(mx, my)) + np.array((0.0, up * 0.7, 0.0))
        fast = FLY * (2.5 if k.down("shift_l", "shift") else 1.0)
        p = w.p + v * fast * dt
        p[1] = max(_low(p), min(40.0, p[1]))
        w.p, w.v, w.slack, w.on, self._was = p, np.zeros(3), np.zeros(3), False, None

    def _door(self):
        eye, way, best = self.head(), self.ahead(), None
        for q in self.plots.values():
            if abs(q.base[0, 3] - eye[0]) < street.WIDE:
                for s in q.sites:
                    d = s.door(eye, way)
                    best = best or (d and (s, d))
        return best

    def _through(self):
        """Whether that step was through the arch."""
        p = self.head() - (0.0, EYE, 0.0)
        was, self._was = self._was, p
        if was is None or math.dist(was, p) > 1.0:
            return
        back = np.linalg.inv(self.arch)
        a, b = ((back @ (*q, 1.0))[:3] for q in (was, p))
        if (a[2] > 0.0) != (b[2] > 0.0) and abs(b[0]) < 0.72 and -0.8 < b[1] < 1.6:
            self.leave()

    def leave(self):
        """To the hub: the one it was opened from, or one of its own."""
        self.save()
        self.sound("warp_in", 0.25)
        if wayback.from_hub():
            wayback.land(self.view, "home", self.who, by="arch")
            return
        from andopy_gui import hub
        s = vr.stage(self.view)
        if s is not None:
            s.more, s.strip, s.leaving = [], 0, None
        self._shut_down()
        self.hub = hub.Hub(self.view, land={"where": "home", "who": self.who, "by": "arch"})

    def _strays(self, dt):
        if self.at_home:
            if self.strays.gone():
                self.say("It's your street now. They keep away from where somebody lives")
                self.sound("warp_in", 0.2, 0.7)
            self.strays.delete()
            self.strays = None
            return
        p = self.head()
        q = street.plot_at(p[0], p[2])
        q = self.plots.get(q)
        inside = q is not None and any(_within(s, p) for s in q.sites[:1])
        prey = {"x": p[0], "z": p[2], "seen": 0.55 if self.scenery.now["night"] > 0.5 else 0.9, "hidden": inside}
        fast = float(np.linalg.norm(self.walker.v[[0, 2]]))
        noises = [(p[0], p[2], 9.0 if fast > 3.0 else 3.5)] if fast > 0.5 and self.walker.on else []
        for word, *more, who in self.strays.step(dt, prey, noises):
            if word == "sound":
                self.sound(more[0], min(1.0, more[1]) * 0.6, 1.0, (who.x, 1.2, who.z))
            elif word == "caught" and not self.building and not self.shut:
                self.sound("hum_wrong", 0.5)
                self.strays.gone()
                self.strays.wait = 12.0
                x = float(self.p[0])
                self._start()
                self.walker.p[0] = max(-190.0, min(190.0, x + math.copysign(40.0, x)))
                self.shut = 2.2
                self.say("You wake up on the road. It's the same street")

    # ------------------------------------------------------------------ building
    def build(self, on):
        """Begins to, or is done with it."""
        if on == self.building:
            return
        self.building, s = on, vr.stage(self.view)
        self.builder.drop()
        self._both = self._mouse = None
        if on:
            self.keys.unlock()
            self.sound("ui_click", 0.4, 1.2)
            return
        self.save()
        self.on = None
        if s is not None and self.tools in s.more:
            s.more, s.strip = [], 0
        w = self.walker                                  # (down on one's feet, from wherever one was)
        for _ in range(40):
            if w._room(w.p):
                break
            w.p = w.p + (0.0, 0.25, 0.0)
        w.v, w.on = np.zeros(3), False

    def _site(self):
        """The Site that's being built on: of the plot one is on, or looks at."""
        q = self.plots.get(self.on)
        if self.builder.busy and q is not None and q.sites:
            return q.sites[0]
        p, a = self.head(), self.ahead()
        rows = [q for q in self.plots.values() if q.own and q.sites]

        def off(q):
            to = q.base[:3, 3] - p
            return abs(to[0]) * 0.6 + abs(to[2]) * 0.6 - 7.0 * float(to @ a) / max(1.0, float(np.linalg.norm(to)))
        here = self.plots.get(street.plot_at(p[0], p[2]))
        q = here if here in rows else min(rows, key=off, default=None)
        if q is None or q is not here and abs(q.base[0, 3] - p[0]) > street.WIDE:
            self.on = None
            return None
        if q.n != self.on or self.builder.b is not q.sites[0].b:
            self.on = q.n
            self.builder.begin(q.sites[0].b)
            self._name = q.sites[0].b.name
        return q.sites[0]

    def _make(self, f, dt, typing):
        """The tool, in a hand or by the mouse."""
        b, s, k = self.builder, self.stage, self.keys
        site_ = self._site()
        if s is not None:
            self._on_arm(s)
        if site_ is None:
            return
        back = np.linalg.inv(site_.base)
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
        if b.changed:
            b.changed = False
            self.changed.add(self.on)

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

    _beam = None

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

    def _sites(self, dt):
        for q in self.plots.values():
            if q.own and q.sites:
                q.sites[0].update()
                if q.sites[0].changed:
                    self._version += 1
            for s in q.sites:
                s.step(dt)
        self.leaves.step(dt)
        self.world.step(dt, self.eye())
        self.leaves.after()
        self.leaves.events.clear()

    # ------------------------------------------------------------------ what's kept
    def save(self):
        """Every house that's been changed, and where they stand."""
        for n in list(self.changed):
            b = self.houses.get(n)
            if b is None:
                continue
            try:
                if b.steps:
                    was = self.shelf.homes.get(n)
                    self.shelf.keep(b)
                    self.shelf.homes[n] = b.name
                    if was not in (None, b.name, getattr(b, "broken", None)) and \
                            self.shelf.path(was) != self.shelf.path(b.name):      # (it's called something else now)
                        self.shelf.throw_out(was)
                elif n in self.shelf.homes and not getattr(b, "broken", None):
                    del self.shelf.homes[n]
            except OSError as e:
                self.say(f"It couldn't be kept: {e}")
                return
        self.changed.clear()
        self._saved = self.time
        if self.scenery is not None or self.shelf.homes:
            self.shelf.note()

    def put(self, b):
        """Another building on the plot that's being built on, in the place of what's there (which is kept)."""
        n = self.on
        if n is None:
            return
        self.save()
        if b.steps:
            self.shelf.homes[n] = b.name
        else:
            self.shelf.homes.pop(n, None)
        self.houses[n] = b
        self.plots[n].sites[0].begin(b)
        self.builder.begin(b)
        self._name = b.name
        self._version += 1
        if b.steps:
            self.changed.add(n)

    def _page(self, size, wide):
        """The tools' last page: which house it is, and what time."""
        b = self.builder.b
        imgui.set_next_item_width(wide * 0.62)
        _, self._name = imgui.input_text("Name", self._name)
        if self._name.strip() and self._name != b.name and imgui.button("Call it that", (-1, size * 1.9)):
            taken = self.shelf.path(self._name) in [self.shelf.path(n) for n in self.shelf.names]
            if taken and self.shelf.path(self._name) != self.shelf.path(b.name):
                self.say("There's one of that name already")
            else:
                b.name = self._name = joinery._label(self._name) or b.name
                self.changed.add(self.on)
        self._hour(wide)
        imgui.text("On this plot")
        half = (wide - size * 0.4) / 2
        if imgui.button("A cottage", (half, size * 1.9)):
            self.put(shelves.cottage(self.shelf.new_name("cottage")))
        imgui.same_line(0, size * 0.4)
        if imgui.button("Nothing yet", (half, size * 1.9)):
            self.put(shelves.plot(self.shelf.new_name("house")))
        here = set(self.shelf.homes.values()) | {q.name for q in self.houses.values()}
        for name in self.shelf.names:
            if name not in here and imgui.button(name.capitalize() + "##put", (-1, size * 1.9)):
                try:
                    self.put(self.shelf.open(name))
                except Exception as e:  # noqa: BLE001  (it's a program of the player's own)
                    self.say(f"{name}: {e}")
        imgui.text_disabled("Each is a program in")
        imgui.text_wrapped(self.shelf.where)

    def _hour(self, wide):
        imgui.set_next_item_width(wide * 0.62)
        h = self.shelf.hour
        changed, h = imgui.slider_float("The time", h, 0.0, 23.99, f"{int(h):02d}:{int(h % 1 * 60):02d}")
        if changed:
            self.shelf.hour = h
            self.scenery.at_hour(h)
            self._version += 1

    def say(self, words):
        self.said, self._said_at = str(words), self.time

    # ------------------------------------------------------------------ windows
    def _beside(self, f):
        em = max(14.0, min(f.height / 38, f.width / 62))
        wide = min(em * 23, f.width * 0.45)
        return f.width - wide - em * 0.6, em * 0.6, wide, min(f.height - 1.2 * em, em * 42), em

    def _windows(self, f):
        s = self.stage
        if self.menu_open:
            return self._menu(f)
        if self.building:
            if self.on is None:
                self._words(f, "Somebody else's. The plots with an empty board are free, and so is number one", 0.86)
            if s is not None:
                if self.tools in s.more and s._strip >= CARD[0] and self.on is not None:
                    self.panel.window((s.size[0] + EDGE, 0, CARD[0] - EDGE, self.tools.area[3]), 23.0)
            else:
                *at, em = self._beside(f)
                if self.on is not None and self.panel.window(at, em, "Done building"):
                    self.build(False)
                if self.keys.pads.active or self.keys.touch:
                    x, y, dl = f.width / 2, f.height / 2, imgui.get_background_draw_list()
                    dl.add_circle((x, y), 7 * self.pad.scale, imgui.color_u32(1, 1, 1, 0.8), 20, 2.0)
                elif self.time < 90 and not self.builder.busy:
                    self._words(f, "Right button: look.  W A S D, Q and X: move.  R: turn.  Z: undo", 0.94, 0.85, 0.7,
                                at[0])
        else:
            self._hint(f)
            self.keys.hint(f, "Click to look about  -  Esc for the menu")
        if self.time - self._said_at < 7.0:
            self._words(f, self.said, 0.70, 1.0)

    def _hint(self, f):
        s, k = self.stage, self.keys
        pad = s is not None or k.pads.active
        far = math.dist(self.p, self.arch[:3, 3])
        if far < 2.6:
            self._words(f, "The hub", 0.74, 1.25)
            return self._words(f, "Always here: this street has a way out", 0.82, 0.9, 0.8)
        if s is None and self._door() is not None:
            return self._words(f, f"{'A' if pad else 'E'}: the door", 0.90)
        q = self.plots.get(street.plot_at(self.p[0], self.p[2]))
        if q is not None and q.own and self.time - self._said_at > 7.0:
            b = self.houses.get(q.n)
            if b is None or not b.steps or self.time < 25.0:
                self._words(f, "Nobody's plot. It could be yours" if b is None or not b.steps else b.name.capitalize(),
                            0.82, 1.1)
                self._words(f, f"{'Y, on the left hand' if s is not None else 'Y' if pad else 'B'}: build", 0.90, 0.95,
                            0.85)
        elif self.strays is not None and self.time < 14.0:
            self._words(f, "Houses, and nobody home. Somewhere along here is a door that shines", 0.84, 1.0)

    def _menu(self, f):
        em, F = imgui.get_font_size(), imgui.WindowFlags_
        imgui.set_next_window_pos((f.width / 2, f.height / 2), imgui.Cond_.always, (0.5, 0.5))
        imgui.set_next_window_size((min(f.width * 0.94, em * 32), 0), imgui.Cond_.always)
        imgui.begin("Your home###home", None, F.no_collapse | F.no_move | F.no_resize | F.no_saved_settings)
        if imgui.button("Go on", (-1, em * 2.2)):
            self.menu_open = False
        if imgui.button("Done building" if self.building else "Build", (-1, em * 2.0)):
            self.menu_open = False
            self.build(not self.building)
        self._hour(imgui.get_content_region_avail()[0])
        if vr.stage(self.view) is not None:
            vr.likes()
        else:
            controls.option(self.keys)
        if self.strays is None and imgui.button("To the hub", (-1, em * 2.0)):
            self.menu_open = False
            self.leave()
        if imgui.button("Leave", (-1, em * 2.0)):
            self.save()
            wayback.leave(self.view) if wayback.from_hub() else setattr(self, "running", False)
        imgui.end()

    def _words(self, f, text, y, size=1.0, alpha=0.95, wide=None):
        if not text:
            return
        size *= 1.3 if vr.stage(self.view) is not None else 1.0
        px, wide = imgui.get_font_size() * size, wide or f.width
        w = imgui.calc_text_size(text)[0] * size
        k = min(1.0, wide * 0.94 / max(1.0, w))
        dl, x, y = imgui.get_background_draw_list(), (wide - w * k) / 2, f.height * y
        p = 7 * self.pad.scale
        if self.mode != "loading":
            dl.add_rect_filled((x - p * 1.6, y - p * 0.7), (x + w * k + p * 1.6, y + px * k + p * 0.7),
                               imgui.color_u32(0.02, 0.02, 0.04, 0.55), p)
        dl.add_text_font_ptr(imgui.get_font(), px * k, (x, y), imgui.color_u32(1.0, 0.95, 0.86, alpha), text)

    # ------------------------------------------------------------------ the picture
    def _draw(self, f):
        eye, now, v = self.eye(), self.scenery.now, self.look
        c = self.cam
        c.target = forward(self.yaw, self.pitch).astype(np.float32)
        c.at, c.tall, c.sits, c.sunk = tuple(eye), EYE, False, 0.0
        back = np.eye(4)
        back[:3, 3] = -eye
        look = planet_view.Look(c, f, tuple(eye), sun=now["sun"], colour=tuple(now["sunlight"]), time=self.time)
        scene.clear((*(float(q) for q in now["edge"]), 1.0))
        self.scenery.sky(look, self.time)
        bright = 1.0 - min(1.0, self.shut) if self.stage is not None else 1.0
        v.begin(look, sky=now["above"] * bright, ground=now["below"] * bright, outside=bright)
        lit = 0.12 + 0.88 * now["night"]
        lamps = []
        for q in self.plots.values():
            for p, colour, reach in q.lamps + ([w for w in q.sites[0].lamps((0, 0, 0))] if q.own and q.sites else []):
                if math.dist(p, eye) < 60.0:
                    lamps.append((tuple(np.asarray(p) - eye), tuple(np.asarray(colour) * lit), reach))
        v.lamps(lamps)
        rows, near = [], []
        for q in self.plots.values():
            if q.sites and all(s.painted for s in q.sites):
                near += [r for s in q.sites for r in s.rows(back)]
            else:
                rows += [(t, back @ q.base) for t in q.far or ()]
        self._shadows(v, eye, near, rows)
        self.scenery.ground(look, eye, v)
        v.draw([(*r, {"lit": 0.25 + 0.75 * now["night"]}) for r in near + rows], 0.05, 200.0)
        if self.strays is not None and self.strays.all:
            v.draw(self.strays.rows(back), 0.05, 200.0)
        m = back @ self.arch
        at = (np.linalg.inv(np.asarray(look.view, float) @ m) @ (0, 0, 0, 1))[:3]
        near_ = max(0.0, 1.0 - math.dist(self.p, self.arch[:3, 3]) / 2.6)
        if np.linalg.norm(at) < 140.0:
            self.art.draw(look.view, look.projection(0.05, 200.0), m, at, near_, (0.35 + 0.5 * (1 - now["night"])) *
                          bright, self.time, colour=COLOUR, tint=TINT)
        if self.building and self.plots.get(self.on) is not None and not self.menu_open:
            self._draw_tools(v, back @ self.plots[self.on].base)

    def _shadows(self, v, eye, near, rows):
        """The sun's: they're drawn again when there's something new, or you've gone some way."""
        moving = any(d.want is not None or any(h is not None for h in d.leaf.hold)
                     for q in self.plots.values() for s in q.sites for d in s.doors.values())
        was = self._shade
        if was is None or was[3] != self._version or moving or was[4] or math.dist(was[0], eye) > 3.0:
            things = [r[:2] for r in near + rows]
            v.shadows(things, (0.0, 0.0, 0.0), 26.0, 80.0, things)
            self._shade = eye.copy(), v.shade_at, v.wide_at, self._version, moving
        else:
            by = np.eye(4, dtype=np.float32)
            by[:3, 3] = eye - was[0]
            v.shade_at, v.wide_at, v.dark = was[1] @ by, was[2] @ by, True

    def _part(self, key, steps):
        """Steps as a Thing, by themselves: kept as long as they're the same."""
        b = self.builder.b
        now = tuple(steps), tuple(b.colours.values())
        was = self._ghost.get(key)
        if was is None or was[0] != now:
            if was is not None and was[1] is not None:
                was[1].delete()
            t = None
            try:
                rows = [s.but(how="add") if "how" in s.fields else s for s in steps]
                rows = [s if s.colour >= 0 or s.name == "kit" else s.but(colour=0) for s in rows]
                a = joinery.Building("part", b.colours, rows).solid().arrays() if rows else None
                t = hifi_view.Thing(a) if a is not None and len(a["idx"]) else None
            except JoineryError:
                pass
            self._ghost[key] = was = now, t
        return was[1]

    def _draw_tools(self, v, back):
        """What there'd be, what would be changed, the plot's edges, and where it's pointed."""
        b, rows = self.builder, []
        t = self._part("ghost", b.ghosts())
        if t is not None:
            cut = any(s.how == "cut" for s in b.ghosts())
            burn = (1.0, 0.15, 0.08, 0.55) if not b.fits or cut else (0.45, 0.75, 1.0, 0.22)
            rows.append((t, back @ _swollen(b.ghosts()[0]), {"burn": burn}))
        i = b.marked()
        t = self._part("marked", [b.b.steps[i]] if i is not None and i < len(b.b.steps) else [])
        if t is not None:
            burn = (1.0, 0.25, 0.1, 0.6) if b.tool == "away" else (1.0, 0.75, 0.25, 0.45)
            rows.append((t, back @ _swollen(b.b.steps[i]), {"burn": burn}))
        if rows:
            v.draw(rows, 0.05, 200.0, seeing=0.55)
        lit, over = [(self._simple("edge"), back)], []
        for p, _, _ in b.handles() if b.tool == "size" else ():
            m = np.eye(4)
            m[:3, 3] = p
            far = float(np.linalg.norm((back @ m)[:3, 3]))
            over.append((self._simple("ball"), back @ m @ np.diag((*[0.05 + 0.014 * far] * 3, 1.0))))
        if self.stage is not None and self._beam is not None:
            far = b.spot[0] if b.spot is not None else 6.0
            lit.append((self._simple("beam"), back @ self._beam @ np.diag((1.0, 1.0, max(0.05, far), 1.0))))
        if b.spot is not None and not b.busy:
            m = np.eye(4)
            m[:3, 3] = b.spot[1]
            lit.append((self._simple("ball"), back @ m @ np.diag((*[0.02 + 0.004 * b.spot[0]] * 3, 1.0))))
        v.draw(lit, 0.03, 200.0)
        if over:                                         # (its handles are in the middle of its sides: seen through it)
            g.glDepthFunc(g.GL_ALWAYS)
            v.draw(over, 0.03, 200.0)
            g.glDepthFunc(g.GL_LESS)

    def _simple(self, kind):
        if kind not in self._ghost:
            q = joinery.Building(kind, {"lit": ("lit", (1.0, 0.72, 0.34), 1.6)})
            if kind == "ball":
                q.ball((0, -0.5, 0), (1, 1, 1), "lit", sides=12)
            elif kind == "beam":
                q.box((0, -0.0015, -0.5), (0.003, 0.003, 1.0), "lit")
            else:
                w, d = street.WIDE, street.LAWN - street.BACK
                for x in (-w / 2, w / 2):
                    q.box((x, 0, street.BACK + d / 2), (0.05, 0.03, d), "lit")
                for z in (street.BACK, street.LAWN):
                    q.box((0, 0, z), (w, 0.03, 0.05), "lit")
            self._ghost[kind] = None, hifi_view.Thing(q.solid().arrays())
        return self._ghost[kind][1]

    # ------------------------------------------------------------------ sounds, and the end of it
    def sound(self, name, volume=0.5, pitch=1.0, at=None):
        try:
            procgen.play(name, volume, pitch, **({} if at is None else {
                "at": tuple(np.asarray(at, float)), "camera": self.cam, "reach": 26.0}))
        except Exception:  # noqa: BLE001  a missing sound is no reason to stop
            pass

    def _hum(self):
        if self._wind is None:
            try:
                self._wind = [procgen.play("amb_wind", 0.10, 0.8, loop=True) or False,
                              procgen.play("amb_night", 0.0, loop=True) or False]
            except Exception:  # noqa: BLE001
                self._wind = [False, False]
        if self._wind[1]:
            self._wind[1].volume = 0.22 * float(self.scenery.now["night"])

    def _shut_down(self):
        self._todo.put(None)
        for q in self._wind or ():
            if q:
                q.stop()
        self._wind = None
        for q in self.plots.values():
            q.delete()
        self.plots = {}
        for _, t in self._ghost.values():
            if t is not None:
                t.delete()
        self._ghost = {}
        if self.strays is not None:
            self.strays.delete()
            self.strays = None
        self.world.close()

    def close(self):
        if self.hub is not None:
            self.hub.close()
        elif self.world._w:
            self.save()
            self._shut_down()


def _within(s, p):
    """Whether a place is in a house: there's something of it over that, and something under."""
    q = (np.linalg.inv(s.base) @ (*p, 1.0))[:3]
    return s.b.ray(q, (0.0, 1.0, 0.0), 9.0) is not None and s.b.ray(q, (0.0, -1.0, 0.0), 3.0) is not None


def _swollen(s, by=0.012):
    """What makes a step a hair bigger about its middle, so that it's seen over what's in the same place."""
    lo, hi = builder.box_of(s)
    k = 1.0 + by / np.maximum(hi - lo, 0.05)
    m = np.diag((*k, 1.0))
    m[:3, 3] = (lo + hi) / 2 * (1.0 - k)
    return s.matrix @ m @ np.linalg.inv(s.matrix)


def _nothing():
    return shelves.plot()


def wayback_at():
    """Where the arch to the hub stands: a matrix, its +z coming out of it."""
    m = np.diag((-1.0, 1.0, -1.0, 1.0))
    m[:3, 3] = ARCH
    return m


def play(title="Your home"):
    """Opens a window on it, and stays till it's left."""
    from andopy_gui import gl
    view = gl.window(title)
    home = Home(view)
    try:
        gl.run(view, home.frame)
    finally:
        home.close()
