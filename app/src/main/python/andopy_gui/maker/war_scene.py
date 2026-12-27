"""A battle of procibattle.warfront on the screen: the ground, everybody on it, what's flying about, the marks round
what's chosen, and the little map. It only looks: the battle itself is stepped elsewhere, and says what happened.

    s = war_scene.Scene()
    yield from s.lay_out(world, me)         # (fraction, words) for a procgen.Loader
    for e in world.pop_events(): s.heard(e) # explosions and all that
    s.step(dt)                              # every frame
    s.draw(f, view, ahead, chosen)          # ahead: how far it is to the world's next step, 0 to 1
    s.pick(fx, fy), s.among(x0, y0, x1, y1) # what's at a place on the picture (see war_ground for places)
"""
import math
import random

import numpy as np

from andopy_gui import scene
from andopy_gui.gl import gles as g
from andopy_gui.maker import war_art, war_ground
from andopy_gui.maker.war_art import COS, SIN, facing_of
from procibattle import icons, warart
from procibattle.warfront import BUILDINGS, DT, KINDS, UNITS

COLOURS = ((0.25, 0.55, 1.0), (1.0, 0.3, 0.24), (0.98, 0.78, 0.2), (0.72, 0.42, 1.0))  # the sides', by default
MINE, FRIEND, FOE, NOBODY = (0.35, 1.0, 0.45), (0.4, 0.75, 1.0), (1.0, 0.35, 0.3), (0.95, 0.9, 0.5)
UP = 1.25  # how much higher on the picture what flies is drawn
MOST = 420  # effects at once
HUES = {"compact": (1.0, 0.72, 0.35), "skarn": (0.55, 0.95, 0.35), "lattice": (0.4, 0.95, 1.0)}  # their shots
SIGNS = {                       # what the buttons that aren't a kind of thing show: procibattle.icons, and a colour
    "move": ("forward", (90, 200, 110)), "stop": ("stop", (200, 90, 80)), "hold": ("defence", (120, 150, 200)),
    "patrol": ("refresh", (110, 180, 190)), "attack": ("attack", (220, 90, 70)), "gather": ("pickaxe", None),
    "return": ("home", (120, 190, 120)), "mend": ("hammer", None), "build": ("add", (230, 180, 70)),
    "rally": ("notify", (120, 200, 120)), "salvage": ("delete", (210, 110, 80)), "cancel": ("close", (210, 90, 80)),
    "out": ("portal", None), "queue": ("menu", (160, 170, 190)), "army": ("party", (120, 170, 230)),
    "idle": ("search", (220, 190, 90)), "box": ("fullscreen", (140, 220, 150)), "place": ("confirm", (110, 220, 120)),
    "ore": ("gem", None), "gas": ("mana", None), "supply": ("player", (170, 200, 230)),
    "surge": ("speed", None), "tend": ("health", None), "anchor": ("lock", (220, 180, 80)), "broadside": ("bomb", None),
    "burrow": ("down", (190, 140, 90)), "mire": ("potion", None), "mend_trick": ("health", None),
    "step": ("portal", None), "aegis": ("shield", None), "unmake": ("danger", None),
    "weapons": ("attack", (230, 120, 70)), "plating": ("armour", None), "servos": ("settings", (190, 200, 210)),
    "frenzy": ("speed", None), "lens": ("search", (120, 230, 230)), "flux": ("refresh", (110, 160, 240)),
}
TILE = 96  # a button's picture, in pixels


class Fx:
    __slots__ = ("name", "x", "y", "t", "life", "scale", "grow", "vx", "vy", "tint", "alpha", "wait", "fade")

    def __init__(self, name, x, y, life, scale, grow, vx, vy, tint, alpha, wait, fade):
        self.name, self.x, self.y, self.t, self.life = name, x, y, 0.0, life
        self.scale, self.grow, self.vx, self.vy, self.tint = scale, grow, vx, vy, tint
        self.alpha, self.wait, self.fade = alpha, wait, fade


def picture(field):
    """A field from above, a dot for each cell, as an array of colours (0 to 255)."""
    look = warart.ground(field.theme, 64)
    mean = {k: v[..., :3].reshape(-1, 3).mean(0) for k, v in look.items()}
    h, wall = np.array(field.h), np.array(field.wall)
    base = np.where((h < 0.5)[..., None], mean["low"], np.where((h < 1.5)[..., None], mean["mid"], mean["high"]))
    base = base * (0.8 + 0.22 * h[..., None])
    base = np.where((wall == "cliff")[..., None], mean["cliff"] * 0.6, base)
    base = np.where((wall == "pool")[..., None], mean["pool"], base)
    base = np.where((wall == "rock")[..., None], base * 0.72, base)
    return np.where((wall == "edge")[..., None], 8.0, base).astype(np.float32)


class Scene:

    def __init__(self, ppc=war_art.PPC, colours=COLOURS):
        self.art, self.colours = war_art.Art(ppc), list(colours)
        self.world, self.me, self.ground = None, 0, None
        self.icons, self.spots = None, {}
        self.little = self.carded = None
        self.rng = random.Random(5)

    def lay_out(self, world, me=0, share=(0.0, 1.0)):
        """Makes what the battle needs: a generator for procgen.Loader."""
        a, b = share
        field = world.field
        kinds = []
        for people in dict.fromkeys(s.people for s in world.sides):
            kinds += war_art.kinds_of(people)
        for d in world.story:  # (a mission may bring somebody else in)
            for do in d.get("do", ()):
                if do[0] == "spawn" and KINDS[do[2]]["people"] not in [KINDS[k]["people"] for k in kinds if k in KINDS]:
                    kinds += war_art.kinds_of(KINDS[do[2]]["people"])
        for t in world.things.values():
            if t.kind not in kinds:
                kinds += war_art.kinds_of(t.spec["people"])
        kinds += [f"doodad/{field.theme}", "node/ore", "node/ore_rich", "node/vent"]
        for k, words in self.art.load(kinds, (a, a + (b - a) * 0.9)):
            yield k, words
        yield a + (b - a) * 0.92, "Raising the ground"
        if self.ground is not None:
            self.ground.delete()
        self.ground = war_ground.Ground(field)
        yield a + (b - a) * 0.97, "Drawing the map"
        self._icons()
        self.start(world, me)
        yield b, "Ready"

    def start(self, world, me=0):
        """Shows a battle whose pictures are there."""
        self.world, self.me = world, me
        self.time = 0.0
        self.fx, self.beams, self.fallen, self.marks, self.pings = [], [], [], [], []
        self.at, self.tricks, self.shields, self.arc, self.flown = {}, {}, {}, {}, {}
        n = world.n
        self.rocks = [(x + 0.5, y + 0.5, (x * 7 + y * 3) % 5) for y in range(n) for x in range(n)
                      if world.field.wall[y][x] == "rock"]
        self._little()
        self.look(now=True)
        self.smoke = 0.0

    @property
    def open(self):
        """Whether there's nothing left to hide: it's over."""
        return self.world.over

    def look(self, now=False):
        """Takes in what can be seen: after each step of the battle."""
        w = self.world
        team = w.sides[self.me].team
        if self.open:
            self.ground.look(None, None, w.mat, now)
        else:
            self.ground.look(w.seen[team], w.ever[team], w.mat, now)

    def sees(self, t):
        return self.open or self.world.sees(self.me, t)

    def colour(self, owner):
        return self.colours[owner % len(self.colours)]

    # ------------------------------------------------------------------------------------------- what's going off

    def puff(self, name, x, y, up=0.0, life=None, scale=1.0, grow=0.0, vx=0.0, vy=0.0, tint=None, alpha=1.0, wait=0.0,
             fade=True):
        """An effect over a place on the ground, up cells on the picture above it."""
        if len(self.fx) > MOST:
            return
        fx, fy = self.ground.flat(x, y)
        life = life or self.art.length("fx/" + name, "all")
        self.fx.append(Fx(name, fx, fy - up, life, scale, grow, vx, vy, tint, alpha, wait, fade))

    def _beam(self, a, b, wide, tint, life):
        if len(self.beams) < MOST:
            self.beams.append([*a, *b, wide, tint, life, life])

    def _spot(self, t, ahead=1.0):
        """Where the middle of a thing is on the picture."""
        x, y = t.px + (t.x - t.px) * ahead, t.py + (t.y - t.py) * ahead
        fx, fy = self.ground.flat(x, y)
        return fx, fy - (UP if t.spec["air"] else 0.0) - (0.35 if t.spec["unit"] else 0.5)

    def heard(self, e):
        """Something that happened, to be seen. Only what can be."""
        w, what = self.world, e[0]
        things = w.things
        if what == "shot":
            self._shot(things.get(e[1]), things.get(e[2]), e[3])
        elif what == "burst":
            self._burst(*e[1:])
        elif what == "shield":
            self.shields[e[1]] = self.time
        elif what == "dead":
            self._dead(*e[1:])
        elif what == "trick":
            self.tricks[e[1]] = self.time
            u = things.get(e[1])
            if u is not None and self.sees(u):
                if e[2] == "step":
                    for x, y in ((u.px, u.py), (e[3], e[4])):
                        self.puff("glow", x, y, 0.4, 0.5, 1.6, tint=(0.4, 0.9, 1.0))
                elif e[2] == "unmake":
                    self._beam(self._spot(u), self.ground.flat(e[3], e[4]), 0.7, (1.0, 0.85, 0.5), 0.6)
                    self.puff("explosion", e[3], e[4], 0.3, scale=1.2, tint=(0.7, 1.0, 1.2))
                elif e[2] in ("mend", "aegis"):
                    self.puff("glow", e[3], e[4], 0.4, 0.8, 2.0, tint=(0.4, 1.0, 0.5) if e[2] == "mend" else
                              (0.5, 0.8, 1))
        elif what == "mode":
            self.arc[e[1]] = (e[2], self.time)
            u = things.get(e[1])
            if u is not None and self.sees(u):
                for _ in range(3):
                    self.puff("dust", u.x + self.rng.uniform(-0.4, 0.4), u.y + 0.2, 0.1, scale=0.8, alpha=0.7)
        elif what == "tend":
            t = things.get(e[2])
            if t is not None and self.time % 0.4 < 0.1 and self.sees(t):
                self.puff("glow", t.x, t.y, 0.4, 0.4, 0.8, tint=(0.4, 1.0, 0.5))
        elif what in ("built", "made") and what == "built":
            b = things.get(e[1])
            if b is not None and self.sees(b):
                for i in range(8):
                    a = i * math.tau / 8
                    self.puff("dust", b.x + math.cos(a) * b.spec["w"] * 0.55, b.y + math.sin(a) * b.spec["h"] * 0.55,
                              0.1, scale=1.2, alpha=0.6)

    def _seen(self, x, y):
        return self.open or self.world.lit(self.me, x, y)

    def _shot(self, u, t, shot):
        if u is None or u.inside or not (self.sees(u) or t is not None and self._seen(t.x, t.y)):
            return
        r, s = self.rng, u.spec["size"]
        hue = HUES[u.spec["people"]]
        x0, y0 = self._spot(u)
        x0, y0 = x0 + u.fx * s * 0.9, y0 + u.fy * s * 0.9 * SIN
        if t is None:
            return
        x1, y1 = self._spot(t)
        near = min(0.8, t.spec["size"] * 0.5)
        x1, y1 = x1 + r.uniform(-near, near), y1 + r.uniform(-near, near) * 0.6
        big = 0.45 + min(1.0, s) * 0.5
        if shot in ("bullet", "shell", "rocket"):
            self.fx.append(Fx("muzzle_flash", x0, y0, 0.09, big, 0, 0, 0, None, 1.0, 0, False))
        if shot == "bullet":
            self._beam((x0, y0), (x1, y1), 0.07 + 0.05 * s, hue, 0.07)
            self.fx.append(
                Fx("sparks" if t.has("machine") or not t.spec["unit"] else "impact", x1, y1, 0.16, 0.35, 0, 0, 0, None,
                   0.9, 0.03, False))
        elif shot == "beam":
            self._beam((x0, y0), (x1, y1), 0.16 + 0.12 * s, hue, 0.22)
            self._beam((x0, y0), (x1, y1), 0.06 + 0.05 * s, (1, 1, 1), 0.18)
            self.fx.append(Fx("glow", x1, y1, 0.25, 0.6 + s * 0.4, 0, 0, 0, hue, 1.0, 0, True))
        elif shot == "arc":
            at = (x0, y0)
            for k in (0.33, 0.66, 1.0):
                to = (x0 + (x1 - x0) * k, y0 + (y1 - y0) * k)
                if k < 1:
                    to = (to[0] + r.uniform(-0.2, 0.2), to[1] + r.uniform(-0.2, 0.2))
                self._beam(at, to, 0.11, (0.6, 0.85, 1.0), 0.11)
                at = to
            self.fx.append(Fx("glow", x1, y1, 0.12, 0.5, 0, 0, 0, (0.6, 0.85, 1.0), 1.0, 0, True))
        elif shot == "blade":
            self.fx.append(
                Fx("sparks" if t.has("machine") or not t.spec["unit"] else "impact", x1, y1, 0.2, 0.4 * big, 0, 0, 0,
                   None, 0.9, 0.12, False))
        elif shot == "spine":
            for k in range(1, 9):
                self.puff("dust", u.x + u.fx * k, u.y + u.fy * k, 0.1, 0.4, 0.8, wait=k * 0.04, alpha=0.8)

    def _burst(self, x, y, r, shot):
        if not self._seen(x, y):
            return
        if shot in ("spit", "orb"):
            self.puff("splash", x, y, 0.1, scale=0.8 * r, tint=(0.6, 1.2, 0.4))
            self.puff("glow", x, y, 0.1, 0.3, 1.6 * r, tint=(0.4, 0.8, 0.25))
        elif shot in ("beam", "arc", "blade"):
            self.puff("sparks", x, y, 0.2, scale=0.6 * r)
        else:
            self.puff("explosion", x, y, 0.3, scale=0.75 * r)
            self.puff("smoke", x, y, 0.4, 1.4, r * 0.8, 0.5, vy=-0.5, alpha=0.6, wait=0.25)
            self._scar(x, y, 0.45 * r)

    def _scar(self, x, y, scale):
        self.marks.append([*self.ground.flat(x, y), "fx/scorch", "all", 3, scale, 14.0, (1, 1, 1)])
        del self.marks[:-90]

    def _dead(self, id, kind, x, y, owner, by, fx, fy):
        self.at.pop(id, None)
        if not self._seen(x, y):
            return
        spec, r = KINDS[kind], self.rng
        if spec["unit"]:
            self.fallen.append([kind, x, y, facing_of(fx, fy), owner, self.time])
            size = spec["size"]
            if "machine" in spec["tags"]:
                self.puff("explosion", x, y, 0.3 + UP * spec["air"], scale=0.5 + size * 1.1, wait=0.1)
                self.puff("debris", x, y, 0.3 + UP * spec["air"], scale=0.6 + size * 0.6, wait=0.1)
                self._scar(x, y, 0.3 + size * 0.5)
            elif spec["people"] == "skarn":
                self.puff("splash", x, y, 0.1 + UP * spec["air"], scale=0.5 + size, tint=(0.75, 0.9, 0.35))
            return
        w, h = spec["w"], spec["h"]
        for i in range(2 + w * 2):
            self.puff("explosion", x + r.uniform(-0.4, 0.4) * w, y + r.uniform(-0.4, 0.4) * h, 0.5,
                      scale=r.uniform(0.9, 1.7), wait=i * 0.09)
        for i in range(w + 2):
            self.puff("smoke", x + r.uniform(-0.4, 0.4) * w, y + r.uniform(-0.4, 0.4) * h, 0.5, 2.6,
                      r.uniform(1.0, 2.0), 0.6, vy=-0.7, alpha=0.7, wait=0.4 + i * 0.15)
        self._scar(x, y, 0.5 * w)
        row = "2" if w == 2 else "3" if w < 5 else "5"
        self._wreck(x, y, war_art.WRECKS[spec["people"]][1], row, id, owner)

    def _wreck(self, x, y, kind, row, k, owner, scale=1.0):
        self.marks.append([*self.ground.flat(x, y), "wreck/" + kind, row, k % 3, scale, 26.0, self.colour(owner)])

    def step(self, dt):
        self.time += dt
        keep = []
        for p in self.fx:
            if p.wait > 0:
                p.wait -= dt
                keep.append(p)
                continue
            p.t += dt
            p.x, p.y = p.x + p.vx * dt, p.y + p.vy * dt
            if p.t < p.life:
                keep.append(p)
        self.fx = keep
        for b in self.beams:
            b[6] -= dt
        self.beams = [b for b in self.beams if b[6] > 0]
        for m in self.marks:
            m[6] -= dt
        self.marks = [m for m in self.marks if m[6] > 0]
        for p in self.pings:
            p[3] += dt
        self.pings = [p for p in self.pings if p[3] < p[4]]
        for f in self.fallen:
            kind, x, y, _, owner, t0 = f
            if self.time - t0 > self.art.length(kind, "die") + 0.9:
                spec = KINDS[kind]
                if spec["people"] != "compact" or "machine" in spec["tags"]:
                    big = spec["size"] >= 0.6
                    self._wreck(x, y, war_art.WRECKS[spec["people"]][0], "2" if big else "1", int(x * 7 + y), owner,
                                max(0.8, spec["size"] / (0.9 if big else 0.45)))
                f[0] = None
        self.fallen = [f for f in self.fallen if f[0]]
        self.ground.step(dt)
        self.smoke -= dt
        if self.smoke <= 0:
            self.smoke = 0.25
            self._smoulder()

    def _smoulder(self):
        """Vents steam, and what's badly hurt burns."""
        r = self.rng
        for k in self.world.nodes.values():
            if k.kind == "vent" and not k.tap and r.random() < 0.5 and self._seen(*k.centre):
                x, y = k.centre
                self.puff("smoke", x + r.uniform(-0.5, 0.5), y + r.uniform(-0.3, 0.3), 0.2, 2.2, 0.5, 0.7, vy=-0.9,
                          tint=(0.6, 0.95, 0.7), alpha=0.35)
        for t in self.world.things.values():
            if not t.spec["unit"] and t.built >= 1 and t.hp < t.spec["hp"] * 0.5 and self.sees(t) and r.random() < 0.6:
                a, b = r.uniform(-0.35, 0.35) * t.spec["w"], r.uniform(-0.35, 0.2) * t.spec["h"]
                if t.spec["people"] != "skarn":
                    self.puff("fire", t.x + a, t.y + b, 0.7, 0.9, r.uniform(0.6, 1.0))
                self.puff("smoke", t.x + a, t.y + b, 1.0, 2.0, 0.6, 0.7, vy=-0.9, alpha=0.5)

    def ping(self, x, y, tint=MINE, wide=1.4, life=0.5):
        """A ring that closes on a place: an order's been given there."""
        self.pings.append([x, y, tint, 0.0, life, wide])

    # ------------------------------------------------------------------------------------------- drawing it

    def _pose(self, t, ahead):
        """(row, seconds into it) of what a unit's doing."""
        w, art, kind = self.world, self.art, t.kind
        now = (w.t + ahead) * DT
        since = now - t.shot_t * DT - DT
        mode, at = self.arc.get(t.id, ("", -99.0))
        gone = self.time - at
        if t.mode == "burrow" or mode == "" and at > 0 and kind in ("nipper", "lurch") and gone < 0.6:
            long = art.length(kind, "burrow")
            return "burrow", min(gone, long) if t.mode else max(0.0, long - gone)
        if "anchor" in t.spec["tricks"] and (t.mode or at > 0):
            long = art.length(kind, "anchor")
            if gone < long:
                return "anchor", gone if t.mode else long - gone
            if t.mode:
                if 0 <= since < art.length(kind, "anchored_attack"):
                    return "anchored_attack", since
                return "anchored", 0.0
        phase = t.id * 0.37
        if self.time - self.tricks.get(t.id, -9) < 0.6 and art.has(kind, "trick"):
            return "trick", self.time - self.tricks[t.id]
        busy = t.state == "dig" or t.orders and t.orders[0][0] in ("build", "mend") and since < 0.3
        if busy and art.has(kind, "work"):
            return "work", self.time + phase
        if 0 <= since < (art.length(kind, "attack") if art.has(kind, "attack") else 0):
            return "attack", since
        if t.x != t.px or t.y != t.py:
            row = "surge" if "surge" in t.status and art.has(kind, "surge") else "walk"
            return row, self.time * (0.7 + 0.3 * min(2.0, w.pace(t) / 2.5)) + phase
        return "idle", self.time + phase

    def draw(self, f, view, ahead=1.0, chosen=(), hover=None, ghost=None, dt=0.0, lines=(), rings=()):
        """view: the middle of the screen on the picture, and cells across it: (x, y, across). chosen: ids; hover: one;
        ghost: (kind, bx, by, {cell: fine}) of a building being placed; lines: (x0, y0, x1, y1, tint) on the
        ground; rings: (x, y, how far, tint)."""
        cx, cy, across = view
        down = across * f.height / f.width
        eye = (cx, cy, 2 / across, 2 / down)
        px = across / f.width  # a pixel, in cells
        w, b, art = self.world, self.art.batch, self.art
        flat, fog = self.ground.flat, self.ground.seen
        scene.clear((0, 0, 0, 1))
        self.ground.draw(eye, self.time)
        x0, x1, y0, y1 = cx - across / 2 - 3, cx + across / 2 + 3, cy - down / 2 - 3, cy + down / 2 + 4

        for x, y, kind, row, k, scale, left, tint in self.marks:
            if x0 < x < x1 and y0 < y < y1:
                b.sprite(art.frame(kind, row, k), x, y, tint,
                         min(1.0, left / 5) * (0.75 if kind == "fx/scorch" else 1.0), scale=scale)
        ring, hoop, disc, plain = (art.cell("fx/" + k, "all") for k in ("ring", "hoop", "disc", "plain"))
        for z in w.zones:
            if self._seen(z["x"], z["y"]):
                x, y = flat(z["x"], z["y"])
                if z["kind"] == "mire":
                    k = 0.42 + 0.05 * math.sin(self.time * 3)
                    b.stretched(disc, x, y, 2 * z["r"], 2 * z["r"] * SIN, (0.3, 0.5, 0.14), k)
                    b.stretched(ring, x, y, 1.6 * z["r"], 1.6 * z["r"] * SIN, (0.5, 0.8, 0.3), 0.4)
                else:
                    b.stretched(hoop, x, y, 2 * z["r"], 2 * z["r"] * SIN, (1.0, 0.4, 0.2),
                                0.6 + 0.4 * (self.time * 8 % 1))

        things = []  # (how far down, ...), to be drawn far to near
        for k in w.nodes.values():
            x, y = k.centre
            light = fog(x, y)
            if light < 0.05 or k.tap and k.tap in w.things:
                continue
            a, c = flat(x, y)
            if x0 < a < x1 and y0 < c < y1:
                name = "node/vent" if k.kind == "vent" else "node/ore_rich" if k.rich else "node/ore"
                left = k.amount / max(1, k.full)
                row = "full" if k.kind == "vent" or left > 0.6 else "half" if left > 0.25 else "low"
                things.append((y, 0, art.frame(name, row, k.id % 4), a, c, (1, 1, 1), light))
        doodad = "doodad/" + w.field.theme
        for x, y, k in self.rocks:
            light = fog(x, y)
            if light > 0.05:
                a, c = flat(x, y)
                if x0 < a < x1 and y0 < c < y1:
                    things.append((y, 0, art.frame(doodad, "all", k), a, c, (1, 1, 1), light))
        team = w.sides[self.me].team
        for i, (kind, x, y, owner) in w.recall[team].items():
            t = w.things.get(i)
            if not self.open and (t is None or not self.sees(t)):
                a, c = flat(x, y)
                if x0 < a < x1 and y0 < c < y1:
                    things.append((y, 0, art.cell(kind, "idle"), a, c, self.colour(owner), max(0.3, fog(x, y))))
        bars, fliers, here = [], [], set()
        turn = 14.0 * dt
        for t in w.things.values():
            if t.inside or not self.sees(t):
                continue
            here.add(t.id)
            x, y = t.px + (t.x - t.px) * ahead, t.py + (t.y - t.py) * ahead
            a, c = flat(x, y)
            if not (x0 < a < x1 and y0 < c - (UP if t.spec["air"] else 0) < y1):
                self.at.pop(t.id, None)
                continue
            if t.id in chosen or t.id == hover:
                own = MINE if t.owner == self.me else FRIEND if w.ally(self.me, t.owner) else FOE
                wide = 2 * t.spec["size"] * (1.45 if t.spec["unit"] else 1.12) + 0.2
                k = 1.0 if t.id in chosen else 0.5
                b.stretched(ring if wide < 2.4 else hoop, a, c, wide, wide * SIN, own, k)
            tint = self.colour(t.owner)
            flash = 0.3 if 0 <= w.t - t.hit_t < 2 and self.time * 20 % 2 < 1 else 0.0
            if not t.spec["unit"]:
                things.append((t.by + t.spec["h"] - 0.6, 1, t, a, c, tint, flash))
                bars.append((t, a, c, art.boxes[art.cell(t.kind, "idle")][1]))
                continue
            was = self.at.get(t.id)
            want = math.atan2(t.fx, t.fy)
            if was is None:
                was = self.at[t.id] = [want, self.ground.height(x, y)]
            d = (want - was[0] + math.pi) % math.tau - math.pi
            was[0] += max(-turn, min(turn, d)) if dt else d
            face = int(was[0] / math.tau * 16 + 32.5) % 16
            row, at = self._pose(t, ahead)
            n = art.cell(t.kind, row, at, face)
            if t.spec["air"]:  # over cliffs, up and down gently
                was[1] += (self.ground.height(x, y) - was[1]) * min(1.0, 3 * dt if dt else 1.0)
                c2 = y * SIN - was[1] * COS - UP + 0.06 * math.sin(self.time * 2 + t.id)
                fliers.append((y, n, a, c, c2, tint, flash, t))
                bars.append((t, a, c2, art.boxes[n][1]))
            else:
                alpha = 0.55 if t.hidden else 1.0
                things.append((y, 2, n, a, c, tint, flash, alpha, t))
                bars.append((t, a, c, art.boxes[art.cell(t.kind, "idle")][1]))
        for kind, x, y, face, owner, t0 in self.fallen:
            a, c = flat(x, y)
            if x0 < a < x1 and y0 < c < y1:
                age = self.time - t0
                over = max(0.0, age - art.length(kind, "die"))
                drop = max(0.0, UP - 3.2 * age * age) if KINDS[kind]["air"] else 0.0
                things.append((y - 0.05, 3, art.cell(kind, "die", age,
                                                     face), a, c - drop, self.colour(owner), max(0.0, 1 - over / 0.9)))
        things.sort(key=lambda v: (v[0], v[1], v[3] if v[1] != 1 else v[3]))
        for v in things:
            what = v[1]
            if what == 0:
                b.sprite(v[2], v[3], v[4], v[5], light=v[6])
            elif what == 1:
                self._building(v[2], v[3], v[4], v[5], v[6], ahead)
            elif what == 2:
                _, _, n, a, c, tint, flash, alpha, t = v
                b.sprite(n, a, c, tint, alpha, flash=flash)
                if t.load:
                    b.sprite(art.cell("fx/glow", "all"), a - t.fx * 0.2, c - 0.45, alpha=0.8, scale=0.4,
                             tint=(0.35, 0.8, 1.0) if t.load[0] == "ore" else (0.4, 1.0, 0.45))
                self._worn(t, a, c)
            else:
                b.sprite(v[2], v[3], v[4], v[5], v[6])
        for _, n, a, c, c2, tint, flash, t in fliers:
            b.sprite(n, a + 0.4, c, alpha=0.35, tint=(0, 0, 0))
        for _, n, a, c, c2, tint, flash, t in sorted(fliers, key=lambda v: v[0]):
            b.sprite(n, a, c2, tint, flash=flash)
            self._worn(t, a, c2)
        self._shots(ahead, (x0, x1, y0, y1))
        for p in self.fx:
            if p.wait <= 0 and x0 < p.x < x1 and y0 < p.y < y1:
                left = 1 - p.t / p.life
                alpha = p.alpha * (min(1.0, left * 2) if p.fade else 1.0)
                b.sprite(art.cell("fx/" + p.name, "all", p.t), p.x, p.y, alpha=alpha, scale=p.scale + p.grow * p.t,
                         tint=p.tint)
        line = art.cell("fx/line", "all")
        for a, c, a2, c2, wide, tint, left, life in self.beams:
            b.beam(line, a, c, a2, c2, wide, tint, left / life)
        for x, y, tint, t, life, wide in self.pings:
            a, c = flat(x, y)
            k = 1 - t / life
            b.stretched(ring, a, c, wide * (0.3 + 0.7 * k), wide * (0.3 + 0.7 * k) * SIN, tint, min(1.0, 2 * k))
        for a, c, a2, c2, tint in lines:
            (p, q), (r, s) = flat(a, c), flat(a2, c2)
            b.beam(line, p, q, r, s, max(0.1, 3 * px), tint, 0.6)
        for a, c, r, tint in rings:
            p, q = flat(a, c)
            b.stretched(hoop, p, q, 2 * r, 2 * r * SIN, tint, min(0.5, 2.4 / r))
        if ghost is not None:
            self._ghost(ghost, plain)
        for t, a, c, top in bars:
            self._bars(t, a, c + top, chosen, hover, px, plain)
        self.at = {k: v for k, v in self.at.items() if k in here}
        b.draw(eye)

    def _worn(self, t, a, c):
        """What's on somebody: a shield just hit, mending, being hurried."""
        b, art = self.art.batch, self.art
        age = self.time - self.shields.get(t.id, -9.0)
        wide = 2.6 * t.spec["size"] + 0.3
        if age < 0.3 and t.spec["shield"]:
            b.stretched(art.cell("fx/glow", "all"), a, c - 0.35, wide * 1.3, wide * 1.2, (0.35, 0.75, 1.0),
                        0.9 * (1 - age / 0.3))
        if "aegis" in t.status:
            b.stretched(art.cell("fx/ring", "all"), a, c - 0.35, wide, wide * 0.95, (0.5, 0.85, 1.0), 0.6)
        if "mend" in t.status:
            b.stretched(art.cell("fx/glow", "all"), a, c - 0.3, wide, wide, (0.3, 0.9, 0.4), 0.5)

    def _building(self, t, a, c, tint, flash, ahead):
        art, b, w = self.art, self.art.batch, self.world
        spec = t.spec
        if t.built < 1.0:
            size = max(2, min(5, spec["w"]))
            b.sprite(art.frame(f"site/{spec['people']}", str(size), int(t.built * 3)), a, c, tint, flash=flash,
                     scale=spec["w"] / size)
            if t.built > 0.8:  # it comes through what's round it
                b.sprite(art.cell(t.kind, "idle"), a, c, tint, (t.built - 0.8) * 5)
            return
        since = (w.t + ahead - t.shot_t) * DT - DT
        light = 1.0 if t.linked else 0.55
        if art.has(t.kind, "attack") and 0 <= since < art.length(t.kind, "attack"):
            n = art.cell(t.kind, "attack", since)
        elif t.linked and (t.queue or spec["weapon"] or spec["taps"] or spec["people"] == "skarn"):
            n = art.cell(t.kind, "work", self.time + t.id * 0.37)
        else:
            n = art.cell(t.kind, "idle")
        b.sprite(n, a, c, tint, light=light, flash=flash * 0.5)
        age = self.time - self.shields.get(t.id, -9.0)
        if age < 0.35 and spec["shield"]:
            wide = 2.6 * spec["size"]
            b.stretched(art.cell("fx/glow", "all"), a, c - 0.4, wide, wide, (0.3, 0.7, 1.0), 0.6 * (1 - age / 0.35))

    def _shots(self, ahead, box):
        b, art, w = self.art.batch, self.art, self.world
        glow, line = art.cell("fx/glow", "all"), art.cell("fx/line", "all")
        now = {}
        for s in w.shots:
            key = (s["by"], s["on"], id(s))
            x0, y0 = now[key] = self.flown.get(key) or (s["px"], s["py"])
            x, y = s["px"] + (s["x"] - s["px"]) * ahead, s["py"] + (s["y"] - s["py"]) * ahead
            if not self._seen(x, y):
                continue
            a, c = self.ground.flat(x, y)
            if not (box[0] < a < box[1] and box[2] < c < box[3]):
                continue
            t = w.things.get(s["on"])
            whole = math.hypot(s["tx"] - x0, s["ty"] - y0) or 1.0
            k = min(1.0, math.hypot(x - x0, y - y0) / whole)
            up = 0.4 + (UP * (1 - k) if s["air"] else 0) + (UP * k if t is not None and t.spec["air"] else 0)
            shot, big = s["shot"], KINDS[s["kind"]]["size"]
            if shot == "shell":
                up += math.sin(k * math.pi) * whole * 0.16
            dx, dy = s["tx"] - x, (s["ty"] - y) * SIN
            d = math.hypot(dx, dy) or 1.0
            dx, dy = dx / d, dy / d
            c -= up
            if shot == "rocket":
                b.beam(line, a - dx * 0.55, c - dy * 0.55, a, c, 0.2, (1.0, 0.75, 0.4), 1.0)
                b.sprite(glow, a - dx * 0.3, c - dy * 0.3, scale=0.35, tint=(1.0, 0.6, 0.25))
                if self.rng.random() < 0.5 and len(self.fx) < MOST:
                    self.fx.append(Fx("smoke", a - dx * 0.5, c - dy * 0.5, 0.7, 0.18, 0.4, 0, -0.1, None, 0.5, 0, True))
            elif shot == "shell":
                b.sprite(glow, a, c, scale=0.3 + 0.25 * big, tint=(1.0, 0.85, 0.5))
                b.beam(line, a - dx * 0.4, c - dy * 0.4, a, c, 0.14, (1.0, 0.9, 0.7), 1.0)
            elif shot == "bolt":
                b.beam(line, a - dx * 0.7, c - dy * 0.7, a + dx * 0.1, c + dy * 0.1, 0.18 + 0.1 * big, (0.4, 0.95, 1.0),
                       1.0)
                b.sprite(glow, a, c, scale=0.5 + 0.3 * big, tint=(0.4, 0.85, 1.0))
            else:  # spit, and the slow rain
                size = 0.4 if shot == "spit" else 0.95
                b.sprite(art.cell("fx/disc", "all"), a, c, scale=size * 0.2, tint=(0.55, 0.85, 0.25), alpha=0.95)
                b.sprite(glow, a, c, scale=size, tint=(0.45, 0.8, 0.2))
        self.flown = now

    def _bars(self, t, a, top, chosen, hover, px, plain):
        b, spec = self.art.batch, t.spec
        picked = t.id in chosen or t.id == hover
        hurt = t.hp < spec["hp"] or t.shield < spec["shield"]
        if not (picked or hurt or t.built < 1):
            return
        wide = max(26 * px, min(spec["size"] * 2.0, 3.2))
        tall, y = 3.5 * px, top - 5 * px
        k = max(0.0, t.hp / spec["hp"])
        rows = [(k, (0.3, 0.9, 0.35) if k > 0.6 else (0.95, 0.8, 0.25) if k > 0.3 else (0.95, 0.3, 0.2))]
        if spec["shield"]:
            rows.append((t.shield / spec["shield"], (0.35, 0.75, 1.0)))
        if spec["energy"] and t.id in chosen and t.owner == self.me:
            rows.insert(0, (t.energy / spec["energy"], (0.8, 0.45, 1.0)))
        if t.built < 1:
            rows.insert(0, (t.built, (0.95, 0.95, 0.95)))
        elif t.queue and t.owner == self.me:
            rows.insert(0, (t.queue[0][1], (0.95, 0.95, 0.95)))
        for v, tint in rows:
            b.stretched(plain, a, y, wide + 2 * px, tall + 2 * px, (0, 0, 0), 0.7)
            v = min(1.0, max(0.0, v))
            b.stretched(plain, a - wide * (1 - v) / 2, y, max(px, wide * v), tall, tint, 1.0)
            y -= tall + 2 * px

    def _ghost(self, ghost, plain):
        kind, bx, by, cells = ghost
        spec, b, flat = BUILDINGS[kind], self.art.batch, self.ground.flat
        for (x, y), fine in cells.items():
            a, c = flat(x + 0.5, y + 0.5)
            b.stretched(plain, a, c, 0.94, 0.94 * SIN, (0.2, 0.9, 0.35) if fine else (1.0, 0.25, 0.2), 0.35)
        a, c = flat(bx + spec["w"] / 2, by + spec["h"] / 2)
        good = all(cells.values())
        b.sprite(self.art.cell(kind, "idle"), a, c, self.colour(self.me), 0.75, tint=(0.8, 1.1, 0.85) if good else
                 (1.2, 0.6, 0.55))

    # ------------------------------------------------------------------------------------------- what's where

    def pick(self, fx, fy, slack=0.0):
        """The id of what's drawn at a point of the picture, or None: things, then ore. slack: how near will do."""
        best = None
        for t in self.world.things.values():
            if t.inside or not self.sees(t):
                continue
            a, c = self.ground.flat(t.x, t.y)
            if t.spec["unit"]:
                c -= UP if t.spec["air"] else 0.0
                r = max(0.45, t.spec["size"] * 1.15) + slack
                d = math.hypot(fx - a, (fy - (c - r * 0.5)) / 1.1)
                if d < r:
                    v = (0, d / r)
                else:
                    continue
            else:
                w, h = t.spec["w"] / 2, t.spec["h"] / 2 * SIN
                if abs(fx - a) > w or not -h - 0.9 < fy - c < h:
                    continue
                v = (1, 0.0)
            if best is None or v < best[0]:
                best = (v, t.id)
        if best is not None:
            return best[1]
        for k in self.world.nodes.values():
            x, y = k.centre
            if not self.world.known(self.me, x, y):
                continue
            a, c = self.ground.flat(x, y)
            if abs(fx - a) < k.w / 2 + slack and -k.h / 2 * SIN - 0.6 - slack < fy - c < k.h / 2 * SIN + slack:
                return k.id
        return None

    def among(self, x0, y0, x1, y1, owner=None):
        """The ids of a side's units (mine) drawn between two corners of the picture."""
        owner = self.me if owner is None else owner
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        out = []
        for t in self.world.things.values():
            if t.owner == owner and t.spec["unit"] and not t.inside:
                a, c = self.ground.flat(t.x, t.y)
                c -= UP + 0.2 if t.spec["air"] else 0.25
                if x0 <= a <= x1 and y0 <= c <= y1:
                    out.append(t.id)
        return out

    # ------------------------------------------------------------------------------------------- the little map

    def _little(self):
        self.base = picture(self.world.field)
        if self.little is None:
            self.little = g.glGenTextures(1)
        self.little_due = 0.0

    def card(self, field):
        """A texture of a whole field, with its ore and where the sides begin: to choose one by."""
        im = picture(field)
        for k in field.nodes:
            im[k["y"]:k["y"] + k["h"],
               k["x"]:k["x"] + k["w"]] = (110, 255, 130) if k["kind"] == "vent" else (115, 215, 255)
        for i, (x, y) in enumerate(field.starts):
            im[int(y) - 2:int(y) + 3, int(x) - 2:int(x) + 3] = np.array(self.colour(i)[:3]) * 255
        out = np.full((*im.shape[:2], 4), 255, np.uint8)
        out[..., :3] = np.clip(im, 0, 255)
        if self.carded is None:
            self.carded = g.glGenTextures(1)
        g.glBindTexture(g.GL_TEXTURE_2D, self.carded)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA8, out.shape[1], out.shape[0], 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                       out)
        for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR), (g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR),
                     (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE)):
            g.glTexParameteri(g.GL_TEXTURE_2D, k, v)
        return self.carded

    def map(self, dt=0.0):
        """The little map's texture (its first row is the far edge), with the fog on it."""
        self.little_due -= dt
        if self.little_due > 0:
            return self.little
        self.little_due = 0.2
        gr = self.ground
        c = self.base * (0.12 + 0.88 * gr.fog[..., None])
        mat = gr.mat[..., None] * (gr.fog[..., None] > 0.2) * 0.45
        c = c * (1 - mat) + np.array([70, 110, 80], np.float32) * mat
        a = np.concatenate([c, np.full((*c.shape[:2], 1), 255.0)], 2)
        n = self.world.n
        g.glBindTexture(g.GL_TEXTURE_2D, self.little)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA, n, n, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE,
                       np.clip(a, 0, 255).astype(np.uint8))
        for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR), (g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR),
                     (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE)):
            g.glTexParameteri(g.GL_TEXTURE_2D, k, v)
        g.glBindTexture(g.GL_TEXTURE_2D, 0)
        return self.little

    # ------------------------------------------------------------------------------------------- the buttons' pictures

    def _icons(self):
        """One texture of a picture for every kind and sign. icon(name) says where on it one is."""
        names = [k for k in (*UNITS, *BUILDINGS) if k in self.art.rows] + list(SIGNS)
        cols = 16
        wide, tall = cols * TILE, (len(names) + cols - 1) // cols * TILE
        if self.icons is None:
            self.icons = g.glGenTextures(1)
        y, x = np.mgrid[0:TILE, 0:TILE] / (TILE - 1) - 0.5
        back = np.clip(1.15 - np.hypot(x, y) * 1.3, 0.25, 1)[..., None] * np.array([46, 58, 76], np.float32)
        sheet = np.zeros((tall, wide, 4), np.uint8)
        sheet[..., 3] = 255
        self.spots = {}
        for i, k in enumerate(names):
            r, c = divmod(i, cols)
            self.spots[k] = (c * TILE / wide, r * TILE / tall, (c + 1) * TILE / wide, (r + 1) * TILE / tall)
            tile = back.copy()
            if k in SIGNS:
                name, tint = SIGNS[k]
                im = np.asarray(icons.icon(name, TILE, "flat")).astype(np.float32)
                a = im[..., 3:] / 255
                rgb = im[..., :3] if tint is None else np.array(
                    tint, np.float32) * (0.55 + 0.45 * im[..., :3].max(2, keepdims=True) / 255)
                tile = tile * (1 - a) + rgb * a
            sheet[r * TILE:(r + 1) * TILE, c * TILE:(c + 1) * TILE, :3] = np.clip(tile, 0, 255)
        g.glBindTexture(g.GL_TEXTURE_2D, self.icons)
        g.glPixelStorei(g.GL_UNPACK_ALIGNMENT, 1)
        g.glTexImage2D(g.GL_TEXTURE_2D, 0, g.GL_RGBA8, wide, tall, 0, g.GL_RGBA, g.GL_UNSIGNED_BYTE, sheet)
        for k, v in ((g.GL_TEXTURE_MIN_FILTER, g.GL_LINEAR), (g.GL_TEXTURE_MAG_FILTER, g.GL_LINEAR),
                     (g.GL_TEXTURE_WRAP_S, g.GL_CLAMP_TO_EDGE), (g.GL_TEXTURE_WRAP_T, g.GL_CLAMP_TO_EDGE)):
            g.glTexParameteri(g.GL_TEXTURE_2D, k, v)
        was = g.glGetIntegerv(g.GL_FRAMEBUFFER_BINDING)
        port = np.zeros(4, np.int32)
        g.glGetIntegerv(g.GL_VIEWPORT, port)
        fb = g.glGenFramebuffers(1)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, fb)
        g.glFramebufferTexture2D(g.GL_FRAMEBUFFER, g.GL_COLOR_ATTACHMENT0, g.GL_TEXTURE_2D, self.icons, 0)
        for i, k in enumerate(names):
            if k in SIGNS:
                continue
            r, c = divmod(i, cols)
            n = self.art.cell(k, "idle", 0.0, 2)
            x0, y0, x1, y1 = self.art.boxes[n]
            across = max(x1 - x0, y1 - y0) * 1.04
            g.glViewport(c * TILE, r * TILE, TILE, TILE)
            self.art.batch.sprite(n, 0, 0, self.colour(0))
            self.art.batch.draw(((x0 + x1) / 2, (y0 + y1) / 2, 2 / across, -2 / across))  # (its first row is the top)
        g.glBindFramebuffer(g.GL_FRAMEBUFFER, int(was))
        g.glViewport(*(int(v) for v in port))
        g.glDeleteFramebuffers([fb])

    def icon(self, name):
        """(texture, its corner, the other corner) for Dear ImGui."""
        x0, y0, x1, y1 = self.spots.get(name) or self.spots["stop"]
        return self.icons, (x0, y0), (x1, y1)

    def delete(self):
        self.art.delete()
        if self.ground is not None:
            self.ground.delete()
            self.ground = None
        for t in (self.icons, self.little, self.carded):
            if t is not None:
                g.glDeleteTextures([t])
        self.icons = self.little = self.carded = None
