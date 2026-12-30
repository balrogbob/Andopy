"""Feathermoor: a quiet fairground at dusk, where everything comes to you. A playground for taking things from afar:
five small jobs, each worth a golden feather, and every one can be done from the spot where you begin, sitting down if
you like, without a step, a stretch or a stoop.

In a headset: point at something, wait for the ring round it, and squeeze the grip. It flies to your hand; open your
hand and it's let go, or thrown. Doors, drawers and the big lever go as your hand goes, from where you are. (It's a
choice in the menu, and on from the start here; reaching out for things works too, of course.)
Without one: look at something and hold the left button (FETCH on a touch screen, RT on a gamepad) to have it come, and
let go to drop it, or to throw it if you're turning. The same button opens doors and drawers, and works the lever.
W A S D or the stick walks, if you'd like a closer look. Escape is the menu.

It's a small example of andopy_gui.afar with a physics.World and leaves: `world.afar = 6.0` is all that it asks for.
"""
import math

import numpy as np

from andopy_gui import afar, afoot, controls, gl, imgui, leaves, pausing, physics as P, procgen, scene
from andopy_gui import touch, vr, wayback
from procibattle.mesh import Mesh, Model, box, cylinder, rot_x

TALL, WALK, FAR, YARD = 1.6, 2.0, 6.0, 5.4          # your eyes; metres a second; how far things come from; the yard
CRATE, STOOL = (-0.85, -0.75), (0.85, -0.75)        # beside you, one on each side: x, z
JOBS = (("fruit", "Put all the fruit in the crate on your left"),
        ("drawer", "Something's in the dresser: open the drawers"),
        ("teddy", "Let the bear out of the wardrobe, and sit it on the stool on your right"),
        ("cans", "Knock the cans off their shelf with the balls, or just take them"),
        ("lever", "Pull the big lever"))

afar.starts = True                                  # it's what this place is for
view = gl.window("Feathermoor")
ui = imgui.Renderer(view)
pad = touch.layer(view)
walk = pad.stick((0.0, 0.45, 0.4, 1.0), radius=70, name="move")
look = pad.drag((0.0, 0.0, 1.0, 1.0), name="look")
fetch = pad.button((0.80, 0.68, 0.98, 0.94), name="fetch")
pad.bring_forward(fetch)
ctl = controls.Controls(view)
ctl.pads.bind({"rt": ("@fetch", "Fetch"), "start": ("Escape", "Menu")})


def place(x, y, z, turn=0.0):
    m = np.eye(4)
    a = math.radians(turn)
    m[:3, :3] = ((math.cos(a), 0, math.sin(a)), (0, 1, 0), (-math.sin(a), 0, math.cos(a)))
    m[:3, 3] = x, y, z
    return m


def corners(mesh):
    """(corners, triangles) of a procibattle mesh, for the physics."""
    p = np.array([t[0] + t[1] + t[2] for t in mesh.tris], float).reshape(-1, 3)
    return p, np.arange(len(p)).reshape(-1, 3)


def of_boxes(name, *boxes):
    """A model of planks: (size, middle, material) for each."""
    mesh = Mesh()
    for size, middle, mat in boxes:
        mesh.merge(box(*size, mat, middle))
    model = Model(name, {"atlas": "pennant"})
    model.add("body", mesh)
    return model


def crate():
    w, h, d, t, top = 0.62, 0.30, 0.50, 0.03, 0.42
    return of_boxes("crate", ((w, t, d), (0, top, 0), "planks"),
                    *(((t, h, d), (s * (w - t) / 2, top + h / 2, 0), "planks") for s in (-1, 1)),
                    *(((w, h, t), (0, top + h / 2, s * (d - t) / 2), "stripes_red") for s in (-1, 1)),
                    *(((0.06, top, 0.06), (sx * 0.26, top / 2, sz * 0.20), "planks") for sx in (-1, 1)
                      for sz in (-1, 1)))


def table(wide, high, deep, cloth):
    return of_boxes("table", ((wide, 0.05, deep), (0, high - 0.025, 0), "planks"),
                    ((wide + 0.01, 0.16, 0.02), (0, high - 0.13, deep / 2), cloth),
                    *(((0.07, high - 0.05, 0.07), (sx * (wide / 2 - 0.08), high / 2 - 0.025, sz * (deep / 2 - 0.08)),
                       "planks") for sx in (-1, 1) for sz in (-1, 1)))


def feather():
    """A golden one, 0.3 m long, its quill down."""
    mesh = Mesh()
    mesh.merge(cylinder(0.006, 0.002, 0.32, "trim_gold", 6, "y", (0, 0.16, 0)))
    for k in range(8):                              # its two vanes, a slip at a time
        y = 0.08 + 0.028 * k
        w = 0.052 * math.sin(math.pi * (k + 1.5) / 10)
        for s in (-1, 1):
            mesh.merge(box(w, 0.030, 0.004, "cloth_yellow", (s * w / 2, y, 0), (0.8, 1.0), (s * 0.006, 0.0)))
    model = Model("feather", {"atlas": "pennant"})
    model.add("body", mesh)
    return model


class Thing:
    """Something loose: where it belongs, and what it's drawn with."""

    def __init__(self, fair, kind, model, home, mass, high=0.0, **like):
        self.kind, self.home, self.art = kind, home, fair.art(model)
        points, tris = corners(model.world_mesh())
        middle = (points.min(0) + points.max(0)) / 2
        self.off = place(*-middle)                  # (it's held by its middle)
        self.at = home @ place(0, float(middle[1] - points[:, 1].min()) + high, 0)
        self.body = fair.world.free(P.fit(points - middle, tris, most=6), self.at, mass, **like)
        self.touched = False                        # whether a hand has had it


class Fair:
    """The yard and all that's in it."""

    def __init__(self):
        self.made = {}
        self.world = P.World(view=view)
        self.world.afar = FAR
        self.leaves = leaves.Leaves(self.world)
        self.feet = afoot.Climber(self.world, lambda p: 0.0, TALL)
        self.way = wayback.Way(view)
        self.pos, self.yaw, self.pitch = np.zeros(3), 0.0, -6.0
        self.sky = procgen.Sky("dusk", 4)
        self.cam = scene.Camera(near=0.04, far=500.0, fov=70.0)
        self.cam.kind, self.cam.tall = "inside", TALL
        self.grip = P.Grip(self.world, name="fetch")            # the hand there is without a headset
        self.gap, self.aim, self.moving = np.zeros(3), None, {}
        self.done, self.time, self.spin, self.won, self.word = set(), 0.0, 0.0, 0.0, ["", 0.0]
        self.lay_out()
        self.way.at(self.pos, (0.0, 0.0, -1.0))

    def art(self, model):
        if id(model) not in self.made:
            self.made[id(model)] = model, procgen.Static(model)
        return self.made[id(model)][1]

    def lay_out(self):
        world, scenery, solid = self.world, [], []

        def stand(model, m, hard=True):
            scenery.append((model, m))
            if hard:
                p, t = corners(model.world_mesh())
                world.fixed(P.Mesh(p @ m[:3, :3].T + m[:3, 3], t))
                solid.append((m, p.min(0), p.max(0)))

        world.fixed(P.Floor(0.0))
        grass = [procgen.build("carnival/ground", "grass", k) for k in range(3)]
        for i in range(-4, 5):
            for j in range(-4, 5):
                scenery.append((grass[(i * 5 + j * 3) % 3], place(i * 8.0, -0.06, j * 8.0, 90 * ((i + 2 * j) % 4))))
        for a, kind, name, far in ((-62, "stall", "prize_stall", 10.5), (-32, "stall", "food_stall", 11.0),
                                   (34, "tent", "small_tent", 11.5), (66, "stall", "ticket_booth", 10.0),
                                   (100, "tent", "wagon", 11.0), (-100, "stall", "ring_toss", 11.0),
                                   (150, "tent", "big_top", 24.0)):
            x, z = far * math.sin(math.radians(a)), -far * math.cos(math.radians(a))
            scenery.append((procgen.build(f"carnival/{kind}", name, 3), place(x, 0, z, -a)))
        self.lamps = []
        for a in (-48, 0, 48, 125, -125):
            x, z = 7.4 * math.sin(math.radians(a)), -7.4 * math.cos(math.radians(a))
            scenery.append((procgen.build("carnival/prop", "lamp_post", 1), place(x, 0, z, -a)))
            self.lamps.append(((x, 3.1, z), (1.0, 0.72, 0.40), 8.0))
        self.wheel = procgen.Rig(procgen.build("carnival/ride", "carousel", 3))

        stand(crate(), place(CRATE[0], 0, CRATE[1]))
        stool = table(0.42, 0.62, 0.42, "cloth_blue")
        stand(stool, place(STOOL[0], 0, STOOL[1]))
        fruit = table(1.5, 0.95, 0.5, "stripes_red")
        stand(fruit, place(-3.4, 0, -2.4, 55))
        cans = table(1.3, 1.15, 0.32, "cloth_blue")
        stand(cans, place(3.7, 0, -2.6, -55))
        balls = table(0.9, 0.85, 0.40, "stripes_red")
        stand(balls, place(2.3, 0, -1.5, -58))
        self.doors, self.drawn = {}, []
        for name, kind, m in (("dresser", "interior/furniture", place(-0.75, 0, -4.3, 8)),
                              ("wardrobe", "interior/furniture", place(1.15, 0, -4.2, -12)),
                              ("lever", "dungeon/prop", place(-2.2, 0, -4.0, 26))):
            model = procgen.build(kind, name, 3)
            joints = {j["part"]: j for j in model.meta["joints"]}
            still = Model(name, model.meta)
            still.add("body", model.parts["body"].mesh)
            if name == "lever":                     # (it's one for a wall: here it has a post)
                stand(of_boxes("post", ((0.36, 1.62, 0.12), (0, 0.81, -0.062), "planks"),
                               ((0.5, 0.08, 0.4), (0, 0.04, -0.06), "planks")), m)
            stand(still, m)
            for n, j in joints.items():
                part = Model(n, model.meta)
                part.add("body", model.parts[n].mesh)
                points, tris = corners(model.parts[n].mesh)
                slide = j.get("type") == "slide"
                kind = "drawer" if slide else "lever" if name == "lever" else "door"
                base, ends = m @ np.array(model.world_matrix(n), float), j["range"]
                if name == "lever":                 # (up to begin with, and it's pulled down, to you)
                    base, ends = base @ np.array(rot_x(-0.5), float), (0.0, 1.5)
                leaf = self.leaves.add(P.fit(points, tris, most=6), base, kind, [float(j["axis"] == q) for q in "xyz"],
                                       ends, slide)
                self.doors[f"{name}/{n}"] = leaf
                self.drawn.append((leaf, self.art(part)))
        self.solid = solid
        self.ground = procgen.Static.merge(scenery)

        self.things, build = [], procgen.build
        on = place(-3.4, 0.95, -2.4, 55)
        for k, name in enumerate(("apple", "pear", "orange", "apple", "lemon", "pear")):
            self.things.append(Thing(self, "fruit", build("food/produce", name, k),
                                     on @ place(-0.6 + 0.24 * k, 0, 0.05), 0.2, 0.002, bounce=0.05, turn_slow=2.5))
        on = place(3.7, 1.15, -2.6, -55)
        can = build("food/drink", "soda_can", 1)
        for x, y in ((-0.07, 0), (0, 0), (0.07, 0), (-0.035, 1), (0.035, 1), (0, 2)):
            self.things.append(Thing(self, "can", can, on @ place(x, 0.121 * y, 0), 0.06, 0.001, turn_slow=0.6))
        on = place(2.3, 0.85, -1.5, -58)
        ball = build("sportsgear/ball", "baseball", 1)
        for k in range(5):
            self.things.append(Thing(self, "ball", ball, on @ place(-0.32 + 0.16 * k, 0, 0.03), 0.15, 0.002,
                                     turn_slow=2.5))
        bear = place(1.15, 0, -4.2, -12) @ place(0.0, 0.22, 0.34)
        self.bear = Thing(self, "bear", build("items/everyday", "teddy", 2), bear, 0.3, 0.002, friction=0.9,
                          turn_slow=4.0)
        self.plume = Thing(self, "feather", feather(), np.eye(4), 0.05, weight=0.0, slow=1.5, turn_slow=2.0)
        self.things += [self.bear, self.plume]
        self.plume.body.carry = False
        self.score = self.plume.art

    def again(self):
        """Everything back where it was."""
        self.let_go()
        for t in self.things:
            for g in list(t.body.held):
                g.drop()
            t.body.put(t.at)
            t.touched = False
        for leaf in self.leaves.all:
            leaf.set(0.0)
        self.plume.body.carry = False
        self.moving.clear()
        self.done.clear()
        self.won = 0.0

    # ------------------------------------------------------------------ each frame
    @property
    def ahead(self):
        a = math.radians(self.yaw)
        return np.array((-math.sin(a), 0.0, -math.cos(a)))

    @property
    def eye(self):
        return self.pos + (0.0, TALL, 0.0)

    def sight(self):
        b = math.radians(self.pitch)
        return self.ahead * math.cos(b) + np.array((0.0, math.sin(b), 0.0))

    def step(self, dt):
        self.time += dt
        dx, dy = ctl.look(look)
        self.yaw -= dx / pad.scale * 0.25
        self.pitch = max(-80.0, min(80.0, self.pitch - dy / pad.scale * 0.25))
        mx, my = walk.value
        mx, my = mx + ctl.axis(("a", "left"), ("d", "right")), my + ctl.axis(("w", "up"), ("s", "down"))
        side = np.cross(self.ahead, (0.0, 1.0, 0.0))
        want = (self.ahead * -my + side * mx) * WALK / max(1.0, math.hypot(mx, my))
        at = self.feet.step(dt, self.pos, self.ahead, want)
        self.pos = self.clear(self.pos + want * dt if at is None else np.array(at, float))
        self.way.step(self.pos, self.ahead)
        self.shift(dt)
        self.leaves.step(dt)
        self.tend(dt)
        self.world.step(dt, self.eye)
        self.leaves.after()
        for kind, leaf in self.leaves.events:
            if kind in ("take", "end"):
                procgen.play("lever" if leaf.kind == "lever" else "door_creak" if leaf.kind == "door" else "tap", 0.35)
        self.judge(dt)

    def clear(self, p):
        """Out of the furniture, and in the yard."""
        for m, lo, hi in self.solid:
            q = m[:3, :3].T @ (p - m[:3, 3])
            d = np.minimum(q - lo, hi - q)[[0, 2]] + 0.28
            if (d > 0).all():
                k = int(np.argmin(d))
                i = (0, 2)[k]
                q[i] = lo[i] - 0.28 if q[i] < (lo[i] + hi[i]) / 2 else hi[i] + 0.28
                p = m[:3, :3] @ (q * (1, 0, 1)) + m[:3, 3] * (1, 0, 1) + (0, p[1], 0)
        far = math.hypot(p[0], p[2])
        return p * (min(1.0, YARD / far) if far else 1.0, 1.0, min(1.0, YARD / far) if far else 1.0)

    # -- without a headset: the middle of the picture is what's pointed at
    def pointed(self):
        p, way, best = self.eye, self.sight(), None
        spots = [(t.body, t.body.p, 0.05) for t in self.things if t.body.carry]
        spots += self.leaves.spots(p, way, FAR)
        for what, at, size in spots:
            d = np.asarray(at, float) - p
            n = float(np.linalg.norm(d))
            off = math.acos(max(-1.0, min(1.0, float(d @ way) / max(n, 1e-6)))) - math.atan2(size, n)
            if n < FAR and off < math.radians(5) and (best is None or off < best[0]):
                got = self.world.ray(p, d / n, n)
                if got is None or got[0] is getattr(what, "body", what) or got[1] > n - 0.06:
                    best = off, what, np.array(at, float)
        return best and best[1:]

    def let_go(self):
        if self.grip.held is not None:
            self.grip.drop()

    def shift(self, dt):
        """What the FETCH button does."""
        if self.world.hands is not None:
            self.let_go()
            self.aim = None
            return
        way = self.sight()
        hold = np.eye(4)
        hold[:3, :3] = place(0, 0, 0, self.yaw)[:3, :3]
        hold[:3, 3] = self.eye + way * 0.85 + (0.0, -0.10, 0.0)
        if self.grip.held is not None:              # over what you're looking at, if that's near
            on = self.world.ray(self.eye, way, 1.9, P.THINGS, but=self.grip.held)
            if on is not None:
                hold[:3, 3] = self.eye + way * on[1] + (0.0, 0.26, 0.0)
        self.aim = self.pointed() if self.grip.held is None else None
        if self.grip.held is None:
            self.grip.at(hold, dt)
            if (fetch.pressed or ctl.tap(1)) and self.aim is not None:
                what, at = self.aim
                if isinstance(what, P.Body):
                    lie = hold.copy()
                    lie[:3, 3] = what.p
                    self.gap = what.p - hold[:3, 3]
                    self.grip.take(what, lie)
                    procgen.play("draw", 0.3)
                else:
                    self.moving[id(what)] = what, 0.0 if what.share > 0.5 else 1.0
                    procgen.play("lever" if what.kind == "lever" else "door_creak", 0.35)
        elif not (fetch.held or ctl.down(1)):
            self.grip.drop()
        else:
            if self.gap.any():
                self.gap = afar.comes(self.gap, dt)
                if not self.gap.any():
                    self.grip._was = []             # (it's thrown as you turn, not as it came)
            hold[:3, 3] += self.gap
            self.grip.at(hold, dt)
        for key, (leaf, to) in list(self.moving.items()):
            step = max(-dt * 2.0, min(dt * 2.0, to - leaf.share))
            leaf.set(leaf.share + step)
            if abs(to - leaf.share) < 1e-3:
                del self.moving[key]

    # -- the jobs
    def tend(self, dt):
        """What's in the dresser goes with its drawer, and comes up out of it when that's open."""
        for t in self.things:
            t.touched = t.touched or bool(t.body.held)
            p = t.body.p
            if not t.body.held and (p[1] < -0.5 or math.hypot(p[0], p[2]) > 12.0):
                t.body.put(t.at)
        if self.plume.touched:
            return
        leaf = self.doors["dresser/drawer_3"]
        out = max(0.0, min(1.0, (leaf.share - 0.45) / 0.4))
        m = leaf.matrix @ place(0.0, 0.14 + 0.34 * out + 0.015 * math.sin(self.time * 2) * out, -0.12, self.time * 40)
        self.plume.body.put(m)
        self.plume.body.carry = out > 0.9

    def inside(self, p, spot, wide, low, high):
        return abs(p[0] - spot[0]) < wide and abs(p[2] - spot[1]) < wide and low < p[1] < high

    def judge(self, dt):
        loose = [t for t in self.things if not t.body.held]
        at = {k: [t.body.p for t in loose if t.kind == k] for k in ("fruit", "can", "bear")}
        n = sum(self.inside(p, CRATE, 0.32, 0.42, 0.80) for p in at["fruit"])
        self.count = n, sum(t.kind == "fruit" for t in self.things)
        slow = all(np.linalg.norm(t.body.speed) < 0.4 for t in loose if t.kind == "bear")
        for job, done in (("fruit", n == self.count[1]), ("drawer", self.plume.touched),
                          ("teddy", slow and any(self.inside(p, STOOL, 0.22, 0.62, 0.95) for p in at["bear"])),
                          ("cans", sum(p[1] > 1.10 for p in at["can"]) == 0 and
                           not any(t.body.held for t in self.things if t.kind == "can")),
                          ("lever", self.doors["lever/arm"].share > 0.8)):
            if done and job not in self.done:
                self.done.add(job)
                left = len(JOBS) - len(self.done)
                self.say(f"A golden feather! {left} to go." if left else "That's all five. The fair is yours!")
                procgen.play("quest_complete" if not left else "discovery", 0.6)
                if not left:
                    self.won = 1.0
        self.word[1] = max(0.0, self.word[1] - dt)
        self.spin += dt * (28.0 if len(self.done) == len(JOBS) else 10.0) * ("lever" in self.done)

    def say(self, text):
        self.word = [text, 5.0]

    # ------------------------------------------------------------------ the picture
    def draw(self, f):
        eye = self.eye
        self.cam.position, self.cam.target = eye.astype(np.float32), (eye + self.sight()).astype(np.float32)
        r = procgen.renderer()
        self.sky.apply(r.lights)
        r.lights.nearest(self.lamps, self.pos)
        scene.clear(self.sky.clear_colour)
        r.begin(self.cam, f)
        self.sky.draw(r)
        self.ground.draw(r)
        self.wheel.draw(r, scene.translate(-1.5, 0, -15.5), joints={"deck": math.radians(self.spin)})
        for leaf, art in self.drawn:
            art.draw(r, leaf.matrix.astype(np.float32))
        for t in self.things:
            if t is self.plume and "drawer" in self.done and not t.body.held:
                continue                            # (it's with the others, over the lamp)
            t.art.draw(r, (t.body.matrix @ t.off).astype(np.float32))
        for k in range(len(self.done)):             # what you've won goes round over your head's height, ahead
            a = math.radians(-24 + 12 * k)
            up = 2.25 + 0.04 * math.sin(self.time * 1.5 + k)
            m = place(3.2 * math.sin(a), up, -3.2 * math.cos(a), self.time * 50)
            self.score.draw(r, m.astype(np.float32))
        r.end()
        self.way.draw(self.cam, f, r.lights)


state = {"fair": None}


def how():
    if vr.stage(view) is not None:
        return "Point at a thing and squeeze the grip: it comes to your hand. Open your hand to let go, or throw it. " \
               "Doors, drawers and the lever go as your hand does."
    if ctl.mouse:
        return "Look at a thing and hold the left button: it comes to you. Let go to drop it, or turn as you do and " \
               "it's thrown. A click opens doors and drawers, and works the lever. W A S D walks, if you like."
    return "Look at a thing and hold FETCH: it comes to you. Let go to drop it, or turn as you do and it's thrown. " \
           "FETCH opens doors and drawers too. The left thumb walks, if you like."


def more():
    if imgui.button("Put everything back", (-1, 38 * pad.scale)):
        state["fair"].again()
        return "resume"
    if vr.stage(view) is not None:
        imgui.separator()
        vr.likes()


pause = pausing.Pause(ctl, area=(0.91, 0.0, 1.0, 0.13), how=how, leave=None, more=more, title="Feathermoor")


def hud(f, fair):
    s = pad.scale
    imgui.set_next_window_pos((12 * s, 12 * s))
    imgui.set_next_window_bg_alpha(0.45)
    imgui.begin("jobs", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.always_auto_resize |
                imgui.WindowFlags_.no_inputs | imgui.WindowFlags_.no_saved_settings)
    for job, words in JOBS:
        if job in fair.done:
            imgui.text_disabled("Done: " + words)
        else:
            imgui.text(words + (f" ({fair.count[0]} of {fair.count[1]})" if job == "fruit" else ""))
    imgui.end()
    dl = imgui.get_foreground_draw_list()
    x, y = f.width / 2, f.height / 2
    if fair.word[1] > 0:
        w, _ = imgui.calc_text_size(fair.word[0])
        dl.add_text((x - w / 2, f.height * 0.30), imgui.color_u32(1.0, 0.9, 0.55, min(1.0, fair.word[1])), fair.word[0])
    if vr.stage(view) is not None:
        return
    dl.add_circle_filled((x, y), 2.5 * s, imgui.color_u32(1, 1, 1, 0.8))
    if fair.aim is not None:
        p = procgen.project(fair.cam, f, fair.aim[1])
        if p is not None:
            dl.add_circle((p[0], p[1]), 18 * s, imgui.color_u32(0.55, 0.95, 0.75, 0.95), 24, 3 * s)
    if ctl.touch:
        x0, y0, x1, y1 = fetch.rect()
        dl.add_circle_filled(((x0 + x1) / 2, (y0 + y1) / 2), min(x1 - x0, y1 - y0) / 2,
                             imgui.color_u32(0.3, 0.6, 0.5, 0.75 if fetch.held else 0.45))
        w, h = imgui.calc_text_size("FETCH")
        dl.add_text(((x0 + x1 - w) / 2, (y0 + y1 - h) / 2), imgui.color_u32(1, 1, 1, 0.9), "FETCH")


def draw(f):
    if state["fair"] is None:
        state["fair"] = Fair()
    fair = state["fair"]
    ctl.update(playing=not pause.on)
    if not pause.step():
        fair.step(min(f.dt, 0.05))
    fair.draw(f)
    ui.new_frame(f)
    hud(f, fair)
    pause.window(f)
    ctl.hint(f)
    ui.render()
    ctl.end_frame()


gl.run(view, draw)
