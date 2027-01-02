"""The picture of a space game: ships, stations, gates and rocks round yours, planets from a dot to the grass, towns and
landmarks on them, people and creatures, and the rooms you walk about in. What there is comes from procibattle's
skirmish, outland and hifi modules; a game (maker/cosmos_game.py) says where the eye is.

    pic = cosmos_view.Picture()
    pic.arrive(scene)                                  # a system is entered
    pic.wanted(game)                                   # the keys (cosmos_art) a loading screen should wait for
    pic.step(game, dt)                                 # blasts and sparks go on
    pic.draw(f, game)

What it asks of a game: u, sc (a skirmish.Scene), mode ("fly", "aboard", "deck" or "foot"), land (an outland.Outland or
None), deck (an outland.Deck or None), house (which building the deck's in: (town's Place, index), or None), and eye():
(where the eye is in metres from your ship along the chart's axes, the way it looks, the way up, the field of view).
"""
import math
import random

import numpy as np

from andopy_gui import _platform, posture, presence, scene
from andopy_gui import gl
from andopy_gui.gl import gles as g
from andopy_gui.maker import cosmos_anchor, cosmos_arc, cosmos_art, cosmos_hollow, cosmos_prometheus
from andopy_gui.maker import hifi_view, planet_view, texel_screen
from andopy_gui.maker.cosmos_art import frame, matrix, turn_y
from andopy_gui.maker.cosmos_city import CITY, Skyline
from andopy_gui.maker.cosmos_race import Raceway
from andopy_gui.maker.cosmos_giant import Giantry
from andopy_gui.maker.cosmos_mech import Machinery
from andopy_gui.maker.cosmos_base import Standing
from andopy_gui.maker.cosmos_work import Racks
from procibattle import convoy
from procibattle import deepspace as ds
from procibattle import citycars, cybercity, hollow, prometheus
from procibattle import anchorage, arcology, bailing, colossus, genomeships, holdings, outland, skirmish, space
from procibattle import underground
from procibattle.hifi import people
from procibattle.hifi.geo import place, pointing
from procibattle.deepspace import spec_of
from procibattle.universe import FACTIONS, STAR_COLOURS

add, sub, mul, dot, cross, unit, size = ds.add, ds.sub, ds.mul, ds.dot, ds.cross, ds.unit, ds.size
SKIES = ("deep", "deep", "nebula", "core")
FIRE = {
    "you": (0.5, 1.0, 0.55), "league": (0.45, 0.7, 1.0), "combine": (1.0, 0.8, 0.3), "aumbrel": (0.4, 1.0, 0.95),
    "grown": (0.6, 1.0, 0.3), "cut": (0.85, 0.5, 1.0), "engine": (1.0, 0.35, 0.2), "reavers": (1.0, 0.45, 0.15),
    "grey": (0.85, 0.95, 1.0)
}
VEIN = {
    "stone": None, "ore": (0.95, 0.50, 0.18), "silica": (0.85, 0.85, 0.70), "copper": (0.35, 0.80, 0.62),
    "nickel": (0.80, 0.84, 0.72), "rock": (0.42, 0.39, 0.36), "ice": (0.55, 0.80, 1.0),
    "titan": (0.62, 0.72, 0.88), "gold": (1.0, 0.78, 0.22), "gem": (0.30, 0.85, 1.0),
    "scrap": (0.55, 0.30, 0.12), "crystal": (0.75, 0.45, 1.0), "metal": (0.95, 0.55, 0.22)
}
STONE = {
    "desert": (0.55, 0.40, 0.27), "arid": (0.48, 0.30, 0.22), "ice": (0.55, 0.60, 0.66), "tundra": (0.42, 0.42, 0.42),
    "lava": (0.17, 0.15, 0.15), "toxic": (0.36, 0.38, 0.27), "crystal": (0.40, 0.36, 0.48)
}
# what grows on each kind of planet: its trees, its small things, and pairs of hues for leaves and stems
GREEN = {
    "terran": (("tree", "tree", "palm"), ("fern", "grass", "grass"), (((0.20, 0.36, 0.14), (0.30, 0.22, 0.15)),
                                                                      ((0.42, 0.30, 0.10), (0.28, 0.20, 0.14)))),
    "ocean": (("palm", "tree"), ("grass", "fern"), (((0.24, 0.42, 0.18), (0.38, 0.30, 0.20)), )),
    "jungle": (("palm", "tree", "bulb"), ("fern", "fern", "tendril"), (((0.12, 0.38, 0.16), (0.24, 0.18, 0.12)),
                                                                       ((0.38, 0.14, 0.34), (0.20, 0.18, 0.18)))),
    "city": (("tree", ), ("grass", ), (((0.26, 0.36, 0.18), (0.28, 0.22, 0.16)), )),
    "desert": (("cactus", "palm"), ("grass", "cactus"), (((0.42, 0.44, 0.24), (0.40, 0.30, 0.20)), )),
    "arid": (("cactus", "bulb"), ("tendril", ), (((0.50, 0.26, 0.20), (0.36, 0.24, 0.20)), )),
    "ice": (("crystal", ), (), (((0.60, 0.80, 0.95), (0.40, 0.45, 0.50)), )),
    "tundra": (("tree", ), ("grass", ),
               (((0.22, 0.32, 0.26), (0.26, 0.22, 0.20)),
                ((0.50, 0.24, 0.16), (0.26, 0.22, 0.20)))), "lava": ((), (), (((0.5, 0.2, 0.1), (0.2, 0.1, 0.1)), )),
    "toxic": (("shroom", "bulb", "tendril"), ("shroom", "fern"),
              (((0.46, 0.50, 0.14), (0.42, 0.40, 0.28)),
               ((0.50, 0.20, 0.48), (0.46, 0.42, 0.36)))), "barren": ((), (), (((0.4, 0.4, 0.4), (0.3, 0.3, 0.3)), )),
    "crystal": (("crystal", "bulb"), ("crystal", ), (((0.55, 0.40, 0.80), (0.35, 0.30, 0.45)), ((0.30, 0.65, 0.70),
                                                                                                (0.30, 0.34, 0.40))))
}
DRIVES = {
    "S": (0.55, 0.78, 1.0), "M": (0.5, 0.75, 1.0), "L": (0.6, 0.8, 1.0), "XL": (0.65, 0.8, 1.0), "XXL": (0.7, 0.85, 1.0)
}
PEOPLE_DRIVE = {
    "grown": (0.6, 1.0, 0.35), "cut": (0.85, 0.5, 1.0), "engine": (1.0, 0.4, 0.2), "patched": (1.0, 0.65, 0.3),
    "aumbrel": (0.4, 1.0, 0.9)
}


def quat_axes(q):
    return ds.qturn(q, (1.0, 0.0, 0.0)), ds.qturn(q, (0.0, 1.0, 0.0)), ds.qturn(q, (0.0, 0.0, 1.0))


def in_a_room(c):
    """Whether a craft's pilot sits in a room of it (its windows, or screens), and not under the hull's own glass."""
    return c.kind != "boarding pod" and (spec_of(c.kind)["long"] >= 20 or c.style == "engine")


SHUDDER = 1.1  # seconds


class Sparks:
    """Bits of light that fly off and die away, in some frame of their own."""

    def __init__(self, most=1400):
        self.a, self.most, self.r = np.zeros((0, 13)), most, random.Random(5)
        self.new = []  # place 3, velocity 3, colour 3, radius, how it grows, age, life

    def one(self, p, v, colour, r, life, grow=0.0):
        self.new.append((*p, *v, *colour, r, grow, 0.0, life))

    def burst(self, p, n, speed, colour, r, life, v=(0.0, 0.0, 0.0), grow=0.0):
        for _ in range(n):
            d = unit((self.r.gauss(0, 1), self.r.gauss(0, 1), self.r.gauss(0, 1)), (0.0, 1.0, 0.0))
            k = speed * self.r.uniform(0.15, 1.0)
            self.one(p, add(v, d, k), colour, r * self.r.uniform(0.5, 1.2), life * self.r.uniform(0.5, 1.2), grow)

    def step(self, dt, moved=None):
        if self.new:
            self.a = np.concatenate([self.a, np.array(self.new, float)])[-self.most:]
            self.new = []
        a = self.a
        if len(a):
            if moved is not None:
                a[:, :3] -= moved
            a[:, :3] += a[:, 3:6] * dt
            a[:, 9] += a[:, 10] * dt
            a[:, 11] += dt
            self.a = a[a[:, 11] < a[:, 12]]

    def rows(self, eye, turn=None, long=0.035):
        """For Glow.many, about an eye (and with the axes turned)."""
        a = self.a
        if not len(a):
            return ()
        out = np.zeros((len(a), 10))
        p, v = a[:, :3] - eye, a[:, 3:6] * long / 2
        if turn is not None:
            p, v = p @ turn.T, v @ turn.T
        k = 1.0 - a[:, 11] / a[:, 12]
        out[:, :3], out[:, 3:6], out[:, 6:9], out[:, 9] = p, v, a[:, 6:9] * k[:, None], a[:, 9]
        return out


class Picture(Machinery, Giantry, Racks, Standing, Skyline, Raceway, cosmos_arc.Arcology, cosmos_anchor.Anchored,
              cosmos_hollow.Hollow, cosmos_prometheus.Flagship):
    """See the module doc. detail: 1 for a PC, less for something slower."""

    def __init__(self, detail=1.0, store=None):
        self.detail = detail
        self.store = store or cosmos_art.Store(detail)
        self.sharp = cosmos_art.Glow()  # what's lit in the rooms you're in
        self.dimmed = lambda lamps: (lamps, 1.0)  # (cosmos_stuff.Stuff.lit, where there are hands to turn them down)
        self.view, self.glow = hifi_view.View(detail), cosmos_art.Glow()
        self.veil = cosmos_art.Veil()  # over the mouths of docks
        self.skins = cosmos_art.Skins()  # ships' shields, as they go through those
        self.hulls, self.passing = [], {}  # who might be; {(a dock's id, a ship's): [the ring, how big it got, when]}
        self.mote = None
        self.sparks, self.dirt = Sparks(), Sparks()  # round your ship; and on the ground, planet axes
        self._machines()
        self.system, self.sky, self.sky_key = None, None, None
        self.texels, self.stood = None, None  # (drawn in texels; the matrix of the deck you're on)
        self.walls = None  # (the Cave that's drawn, {chunk: Thing})
        self.firm, self.cars = [], set()  # what's drawn that could be climbed: (Thing, matrix, whether it's
        # rough all over, as rock and bark are); and which of outs drive about
        self.planets, self.balls, self.lands = {}, {}, {}
        self.time, self.flash, self.look, self.pv, self.on = 0.0, [], None, None, None
        self.gone = {}  # {who: (when, how many strides since they stood)}, of those whose pace changes
        self.zaps, self.rays, self.rings = [], [], []
        self.wrecks, self.quiet, self.grown, self.dug = [], {}, {}, None
        self.dust = np.random.default_rng(3).uniform(-1, 1, (260, 3))
        self.drift = np.zeros(3)
        self.shaken = {}  # hulls something's gone off in (a mover's id, or a place's): when
        self.shapes = {}  # which hull each ship you've seen has

    # ------------------------------------------------------------------ a system
    def arrive(self, sc):
        """A system is entered."""
        for v in self.lands.values():
            v.close()
        self.system, self.lands, self.balls, self.planets = sc.u.system, {}, {}, {}
        s = self.system
        k = (sc.u.seed * 7 + s.id) % 6
        self.sky_key = ("sky", SKIES[k % len(SKIES)], k)
        self.sky = None
        for i, b in enumerate(s.bodies):
            self.planets[i] = space.planet(b["kind"], seed=b["seed"], radius_km=b["true"] / 1000.0)
        self.grown.clear()
        self.shapes.clear()
        self.shaken.clear()

    def _ball_key(self, i, width):
        b = self.system.bodies[i]
        return "ball", b["kind"], b["seed"], round(b["true"]), width

    def wanted(self, game):
        """What to have before the picture's shown."""
        u, sc = game.u, game.sc
        keys = [self.sky_key + (1024, )] + [self._ball_key(i, 256) for i in range(len(self.system.bodies))]
        c = u.ship
        keys.append(("ship", c.kind, c.style, c.paint % 4, 1.0 if self.detail > 0.8 else 0.5))
        near = sorted((p for p in u.spots() if p.dock and p.kind != "town"), key=lambda p: size(sc.rel(p.at)))[:1]
        here = u.places.get(u.you.place)
        keys.append(("ship", "suit", c.style, 0, 1.0 if self.detail > 0.8 else 0.5))
        for p in near:
            if cosmos_anchor.ours(p):
                keys += cosmos_anchor.keys_of(p)[1:]
                continue
            keys.append(("station", p.kind, p.looks, p.seed % 3, 0.2))
        if cosmos_anchor.ours(here):
            keys += cosmos_anchor.keys_of(here)
        elif here is not None and here.kind != "town":
            keys.append(("station", here.kind, here.looks, here.seed % 3, 1.0))
            if cosmos_arc.ours(here):
                keys += cosmos_arc.keys_of(here, game.arc_level)
        if game.deck is not None and game.mode == "deck":
            keys += [("person", people.made(f.people, f.make), f.role, f.seed % 9, 0.2) for f in game.deck.folk]
        if game.mode == "foot" or here is not None and here.kind == "town":
            keys += self._town_keys(game)
        if game.mates is not None:
            keys += game.mates.wanted()
        return list(dict.fromkeys(keys))

    def _town_keys(self, game):
        land, keys = game.land, []
        if land is None:
            return keys
        for p in land.towns:
            if cybercity.is_one(p):
                if math.dist(p.way, land.up) * land.R < CITY:
                    keys += self._city_keys(land, p)
            elif math.dist(p.way, land.up) * land.R < 1500:
                keys += [("house", b.kind, p.looks, b.seed, 1.0) for b in land.layout(p).places]
        keys += [("person", people.made(m.look["people"], m.look.get("make", "")), m.look["role"], m.seed % 9, 0.2)
                 for m in land.mobs.values() if m.look and "people" in m.look]
        keys += [("mech", m.look["mech"], m.look["who"], 1, 0.2) for m in land.mobs.values()
                 if m.kind == "mech" and m.look["mech"] not in citycars.CARS]
        if land.mech is not None and land.mech["kind"] in citycars.CARS:
            keys.append(("traffic", land.mech["kind"], land.mech.get("paint", 0) % 8, 1.0))
        elif land.mech is not None:
            keys.append(("mech", land.mech["kind"], land.mech["who"], 1, 1.0))
        return keys

    def ball(self, i):
        """A planet from afar, in as much detail as has been made."""
        got = self.balls.get(i)
        for w in (1024, 512, 256):
            if got is not None and got[0] >= w:
                break
            k = self._ball_key(i, w)
            m = self.store.models.get(k)
            if m is not None:
                got = self.balls[i] = w, planet_view.Ball(self.planets[i], self.body(i), pixels=m.made)
                break
        return got[1] if got else None

    def body(self, i):
        return self._space.bodies[i + 1]

    def ground(self, sc, i, ground=None):
        """The PlanetView of a planet, made as it's neared."""
        if i not in self.lands and not self.planets[i].gas:
            self._space = sc.space
            self.lands[i] = planet_view.PlanetView(self.planets[i], self.body(i), ground)
        return self.lands.get(i)

    # ------------------------------------------------------------------ a frame
    def step(self, game, dt):
        self.time += dt
        going = game.mode in ("fly", "aboard", "raid") and not game.sc.docked
        moved = np.asarray(game.sc.moved if going else (0.0, 0.0, 0.0))
        self.sparks.step(dt, moved)
        self.dirt.step(dt)
        self._legs_step(game, dt)
        if going:
            self._wash(game, dt)
        self._machines_step(dt)
        self.drift = np.mod(self.drift + moved / 120.0 + 1.0, 2.0) - 1.0
        for q in self.flash:
            q[3] -= dt
        self.flash = [q for q in self.flash if q[3] > 0]
        for q in self.zaps:
            q[3] -= dt
        self.zaps = [q for q in self.zaps if q[3] > 0]
        for some in (self.rays, self.rings):
            for q in some:
                q[4] -= dt
            some[:] = [q for q in some if q[4] > 0]
        self.store.step()

    legs, legs_down = 1.0, True                          # your ship's: how far out they are; and whether they're to be

    def _legs_step(self, game, dt):
        """She draws them in once she's clear of the ground, and lets them down as she comes to it again."""
        sc, s = game.sc, game.sc.ship
        r = sc.rising
        stands = s.landed or sc.docked or sc.tow is not None or sc.setting is not None or sc.perched is not None
        high = s.height - game.under() if s.body is not None and self.pv is not None else 1e9
        up = ds.dot(s.vel, s.n)
        if stands or r is not None and r.up < r.clear * 0.6:
            self.legs_down = True
        elif r is not None or high > 120 or size(s.vel) > 90 or up > 4.0:
            self.legs_down = False
        elif up < -0.8:
            self.legs_down = True
        if stands or game.mode == "foot":
            self.legs = 1.0
        else:
            self.legs += max(-dt / 1.4, min(dt / 1.4, float(self.legs_down) - self.legs))

    def _wash(self, game, dt):
        """What her engines blow along the ground, or off the sea, as she leaves it or comes down to it."""
        sc, s, land = game.sc, game.sc.ship, game.land
        if s.landed or s.body is None or land is None or sc.suited or sc.podded or self.pv is None or \
                land.body != sc.space.bodies.index(s.body) - 1:
            return
        long, high, r = s.spec["long"], s.height - game.under() - game._tall(), sc.rising
        k = (1.0 - high / (12.0 + long * 0.7)) * (r.wind if r is not None else min(1.0, 0.5 + s.push[1]))
        if high < -1.0 or k <= 0.05 or s.deep:
            return
        self.blown = getattr(self, "blown", 0.0) + k * dt * (110 if _platform.on_android() else 260)
        n, self.blown = int(self.blown), self.blown % 1.0
        way = tuple(map(float, s.body.inside(s.n)))
        x = unit(cross(way, (0.3, 1.0, 0.2)))
        z = cross(x, way)
        sea = land.sea and land.high(way) < 0.0
        day = 0.25 + 0.75 * max(0.0, min(1.0, 0.15 + 2.0 * ds.dot(s.n, tuple(map(float, self.look.sun)))))
        c = mul((0.42, 0.50, 0.54) if sea else (0.34, 0.29, 0.22), day)
        for _ in range(n):
            a, out = random.uniform(0, 2 * math.pi), random.uniform(0.2, 0.5) * long
            side = add(mul(x, math.cos(a)), z, math.sin(a))
            d = land.put_flat(way, math.cos(a) * out, math.sin(a) * out)
            low = max(land.high(d), 0.0) if land.sea else land.high(d)
            v = add(mul(side, (7.0 + 0.28 * long) * random.uniform(0.5, 1.3) * (0.4 + 0.6 * k)), way,
                    random.uniform(0.3, 2.4) * (1.6 if sea else 1.0))
            self.dirt.one(mul(d, land.R + low + 0.25), v, mul(c, random.uniform(0.07, 0.2)),
                          (0.45 + long * 0.02) * random.uniform(0.6, 1.4), random.uniform(0.8, 1.9), 0.9 + long * 0.04)

    def _jets(self, M, s, k):
        """What she stands on, in the air near the ground: four of them, under her hull."""
        long, down = s.spec["long"], -M[:3, 1]
        for x in (-0.09, 0.09):
            for z in (-0.2, 0.2):
                p = (M @ np.array([x * long, -long * 0.035, z * long, 1.0]))[:3]
                f = k * (0.9 + 0.1 * math.sin(self.time * 47 + x * 90 + z * 31))
                self.glow.dot(p, long * 0.018 + 0.1, mul((0.55, 0.75, 1.0), 0.6 * f))
                self.glow.streak(p, p + down * long * (0.05 + 0.13 * f), long * 0.016, mul((0.45, 0.7, 1.0), 0.7 * f))

    def much(self, long, far):
        """How much of the screen's height something so long fills."""
        return long / max(0.1, far) / (2 * math.tan(math.radians(self.look.fov / 2)))

    def texel(self, size, outlines=True):
        """Draws in texels from now on (maker.texel_screen), so many along a side; 0: as things are."""
        if not size:
            if self.texels is not None:
                self.texels.delete()
            self.texels = None
        elif self.texels is None:
            self.texels = texel_screen.Texels(size, outlines)
        else:
            self.texels.size, self.texels.outlines = size, outlines

    def draw(self, f, game):
        """Everything, from game.eye()."""
        t = self.texels if scene.through is None else None  # (a headset has its own two pictures)
        if t is not None:
            try:
                f = t.begin(f)
            except gl.GLError as e:  # (it can't be done here)
                print("texels:", e)
                self.texels = t = None
        look = self._draw(f, game)
        if t is None:
            return look
        t.finish(look, self._shells(look, game))
        return look

    @staticmethod
    def _stands(cam, game, ahead, top):
        """For a headset: what kind of eyes these are (andopy_gui.stereo)."""
        on_foot = game.mode in ("foot", "deck", "aboard", "raid")
        if game.walk.climber is not None and game.walk.out:
            w = game.walk
            cam.kind, cam.scale, cam.blinks, cam.ground = "inside", 1.0, False, w.axes
            cam.at = w.climber.p + (0, 1.66, 0)
            cam.axes = cam.ground
            return
        if not on_foot or game.mech_on() is not None:
            cam.kind = "riding"
            return
        cam.kind, cam.scale = "inside" if game.view == "eyes" else "outside", 1.0
        cam.blinks = not game.adrift
        if game.mode != "foot":                          # (a deck turns with its ship: which way it's laid)
            u, f = np.asarray(top, float), np.asarray(ahead, float)
            f = f - u * (f @ u)
            f /= max(1e-9, np.linalg.norm(f))
            side, s, c = np.cross(u, f), math.sin(game.deck.yaw), math.cos(game.deck.yaw)
            cam.ground = cam.axes = np.column_stack([f * s + side * c, u, f * c - side * s])
            cam.at = game.deck.at[0], game.deck.y + 1.66, game.deck.at[1]
        else:
            b = game.sc.space.bodies[game.land.body + 1]
            cam.axes, cam.at = np.column_stack([b.outside(e) for e in np.eye(3).tolist()]), game.land.eye()

    def _take(self, look, a, b):
        if self.texels is not None:
            self.texels.take(look, a, b)

    def _shells(self, look, game):
        """What the texels stay put on: your hands, the ship or house you're in or fly, and the ground, or the stars."""
        t, now, out = self.texels, look.time, []
        if game.state == "menu" and game.sample is not None:
            return [t.shell("sample", np.eye(3), np.zeros(3), 1.0, now=now)]
        if game.mode != "fly" and game.view == "eyes":
            out.append(texel_screen.held(0.85))
        if game.mode in ("deck", "aboard", "raid") and self.stood is not None:
            B = self.stood[:3, :3]
            out.append(t.shell("deck", B, -B.T @ self.stood[:3, 3], 1.6, 70.0 if self.over else 400.0,
                               key=(game.mode, id(game.deck.inn)), now=now))
        elif game.mode == "fly":
            c = game.sc.ship
            B, long = matrix(c.q)[:3, :3], c.spec["long"]
            out.append(t.shell("ship", B, B.T @ np.asarray(self.E), max(2.0, long * 0.6),
                               float(np.linalg.norm(self.E)) + long * 0.7, key=game.u.ship.id, now=now))
        if self.on is not None:
            T, eye, _ = self.on
            high = max(0.0, self.pv.seen) if self.pv is not None else 0.0
            up = game.land.up if game.land is not None else eye
            out.append(t.shell("ground", T, eye, max(2.0, high * 0.3), up=up, key=id(game.land), now=now))
        else:
            out.append(t.shell("stars", np.eye(3), np.zeros(3), 1.0, now=now))
        return out

    def _draw(self, f, game):
        sc, self.game = game.sc, game
        self._space, self.firm = sc.space, []
        for i, v in *self.lands.items(), *((i, b) for i, (_, b) in self.balls.items()):
            v.body = self.body(i)  # (the same system entered again, in another ship, has a space of its own)
        E, ahead, top, fov = game.eye()
        self.E = E = tuple(map(float, E))
        at = game.eye_at
        star = sc.space.bodies[0]
        sun = unit(sub(star.at, at), (0.0, 1.0, 0.0))
        disc = min(0.6, max(0.004, math.asin(min(0.9, star.small * 0.5 / max(1.0, size(sub(star.at, at)))))))
        cam = scene.Camera((0.0, 0.0, 0.0), ahead, top, fov)
        self._stands(cam, game, ahead, top)
        look = self.look = planet_view.Look(cam, f, at, sun=sun, colour=STAR_COLOURS[self.system.star], time=self.time,
                                            disc=disc)
        g.glViewport(*look.rect)
        if game.sample is not None and game.state == "menu":
            return self._sample(f, game)
        cave = game.land.cave if game.mode == "foot" and game.land is not None else None
        game._feel_rock()
        near = self._planets(sc, look)
        if self.system.inside:
            self._land_all_round(look)
        elif cave is None:
            self._sky(look, near)
        v, planet, far_ball = self.view, None, None
        if near is not None:
            i, pv = near
            self.pv, planet, far_ball = pv, pv, self.ball(i)
        else:
            self.pv = None
        self.on = None
        if self.pv is not None and game.land is not None and game.land.body == near[0] and self.pv.seen < 60000:
            s = self.pv.body.sight(look.at)
            T = np.asarray(planet_view._turning(self.pv.body), float)
            self.on = T, np.asarray(s["eye"], float), s["scale"]
        if cave is not None:
            return self._under(game, look, cave)
        inside = game.mode in ("deck", "aboard", "raid") or game.mode == "fly" and game.view == "cockpit" or \
            game.view == "eyes" and game.mech_on() is not None or game.reins.on is not None
        outs, shade = self._outside(game, look)
        ins = self._inside(game) if inside else None
        if ins is not None and game.helm.seat:
            ins[1].extend(game.helm.rows())
            if game.mode == "fly":
                ins[1].extend(game.helm.body(self, clip="sit") or ())
        self.over = game.mode in ("aboard", "fly") or game.mode == "raid" and not game.boards_station()
        self._shots(game)
        if self.pv is not None:
            v.lamps(self.lamps)  # (the ones that matter most)
            self.pv.lamps = v.lights if self.on is not None else ()

        v.begin(look)
        if shade is not None:
            def round_it(reach, least):
                return [
                    t for t in outs if t[0] in self.vast or least < t[0].radius < reach * 6 and
                    np.linalg.norm(np.asarray(t[1])[:3, 3] - shade[0]) < reach * 2.5 + t[0].radius * 1.3
                ]

            wide = 330.0 if self.on is not None and shade[1] < 200 else None  # (what's far off, on the ground)
            v.shadows(round_it(shade[1], 0.0), *shade, wide, round_it(wide, 0.7) if wide else ())
        shaded = v.dark
        if self.pv is not None:  # (they fall on the ground too)
            self.pv.shade = v if shaded and self.on is not None else None

        def things(a, b):
            v.begin(look, planet=planet if planet is not None and planet.seen < 2.0e5 else None,
                    **(cosmos_hollow.WITHIN if self.system.inside else {}))
            if a < 100.0 and game.roofed > 0.0:          # (under the rock, by the light that gets in)
                v.outside = 1.0 - game.roofed
                v.sky, v.ground = (c * (1.0 - 0.96 * game.roofed) for c in (v.sky, v.ground))
            if a < 2000.0:
                v.dark = shaded
                v.lamps(self.lamps)
            v.draw(outs, a, b)
            self.veil.draw(look, a, b, self.time)
            self.skins.draw(look, a, b, self.time)
            if a < 1.0:
                game.hide.draw(v, self.E, a, b)
            if game.mode == "race":
                self._race_shell(game, look, a, b)
            if a < 1.0 and game.mode == "foot":
                game.bag.draw(look, a, b)
            if a >= 2000.0 or not inside:
                self.glow.draw(look, a, b)
            else:
                self._within(look, ins, a, b, game)
            self._take(look, a, b)

        if near is not None and near[1].leaves:
            near[1].scene(look, things, ball=far_ball, near=0.08 if inside else 0.15)
        else:
            things(2900.0, 4.0e6)
            for a, b in ((118.0, 3000.0), (0.08, 120.0)):
                g.glClear(g.GL_DEPTH_BUFFER_BIT)
                things(a, b)
        self.glow.dots = []
        self.veil.some, self.skins.some = [], []
        return look

    def _under(self, game, look, cave):
        """In a cave: its rock, what's in it, and the light you've brought."""
        self.outs, self.lamps, self.over = [], [], False
        g.glDepthMask(True)
        g.glClearColor(0.0, 0.0, 0.0, 1.0)
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        if self.walls is None or self.walls[0] is not cave:
            self._no_walls()
            self.walls = cave, {}
        parts = self.walls[1]
        tone = STONE.get(game.land.kind, (0.42, 0.39, 0.36))
        T, eye, scale = self.on
        x, _, z = game.land.in_cave(game.land.p)
        many = underground.CHUNK * underground.CELL
        todo = sorted(cave.stale, key=lambda k: math.hypot((k[0] + 0.5) * many - x, (k[1] + 0.5) * many - z))
        for k in todo[:None if not parts else 2]:  # (all of it, to begin with)
            a = cave.arrays(k, tone)
            if k in parts:
                parts.pop(k).delete()
            if len(a["idx"]):
                parts[k] = hifi_view.Thing(a)
                parts[k].of = {n: a[n] for n in ("pos", "idx")}
        m = np.eye(4)
        m[:3, :3] = np.stack(game.land.cave_axes, 1)
        m[:3, 3] = np.asarray(game.land.of_cave(*cave.way_in), float) - m[:3, :3] @ np.asarray(cave.way_in) - eye
        W = np.eye(4)
        W[:3, :3], W[:3, 3] = T[:3, :3] @ m[:3, :3], T[:3, :3] @ m[:3, 3]
        self._on_ground(game)
        self.outs += [(t, W) for t in parts.values()]
        self.firm += [(t, W, True) for t in parts.values()]
        glow = game.land.info["seed"] % 3
        hue = ((0.25, 0.9, 0.75), (0.45, 0.55, 1.0), (0.75, 0.95, 0.35))[glow]
        for i, (a, y, b, r, h) in enumerate(cave.rooms):  # (something grows down here that shines a little)
            if cave.own:
                break
            p = np.array([a + r * 0.5 * math.sin(i * 2.4), y + 0.5, b + r * 0.5 * math.cos(i * 2.4)])
            p = W[:3, :3] @ p + W[:3, 3]
            if np.linalg.norm(p) < 60:
                self.lamps.append((p, mul(hue, 0.9), 5.0 + r * 1.3))
        v = self.view
        for a, b in ((118.0, 400.0), (0.08, 120.0)):
            g.glClear(g.GL_DEPTH_BUFFER_BIT)
            v.begin(look, sky=(0.030, 0.034, 0.040), ground=(0.020, 0.020, 0.022), outside=0.0)
            v.lamps(self.lamps)
            v.draw(self.outs, a, b)
            if a < 1.0:
                game.bag.draw(look, a, b, 0.3)
            self.glow.draw(look, a, b)
            self._take(look, a, b)
        self.glow.dots = []
        self.veil.some = []
        return look

    def _no_walls(self):
        if self.walls is not None:
            for t in self.walls[1].values():
                t.delete()
        self.walls = None

    def _sample(self, f, game):
        """A ship by itself, turning, beside the page that tells of it (cosmos_draft.Drafts.sample)."""
        kind, style = game.sample
        long, wide = spec_of(kind)["long"], f.width / max(1, f.height)
        far = long * max(1.6, 3.0 / wide)
        cam = scene.Camera((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0), 45.0)
        look = self.look = planet_view.Look(cam, f, game.eye_at, sun=unit((0.55, 0.62, -0.56)),
                                            colour=(1.0, 0.97, 0.92), time=self.time, disc=0.004)
        self.pv, self.on, self.over = None, None, True
        self.outs, self.lamps, self.glow.dots = [], [], []
        self._sky(look, None)
        at = (-0.56 * far * math.tan(math.radians(22.5)) * wide, 0.0, far)
        M = matrix(ds.qabout((1.0, 0.0, 0.0), -0.34), at) @ matrix(ds.qabout((0.0, 1.0, 0.0), self.time * 0.35))
        if self.ship_at(kind, style, 0, M, far, 0.4):
            self.shown = kind, style
        elif getattr(self, "shown", None):  # (the one before it, till it's made)
            self.ship_at(*self.shown, 0, M @ np.diag([long / spec_of(self.shown[0])["long"]] * 3 + [1.0]), far, 0.4)
        g.glClear(g.GL_DEPTH_BUFFER_BIT)
        v = self.view
        v.begin(look)
        if self.outs:
            v.shadows(self.outs, np.array(at), long * 0.7)
        v.draw(self.outs, far * 0.05, far * 4.0)
        self.glow.draw(look, far * 0.05, far * 4.0)
        self._take(look, far * 0.05, far * 4.0)
        self.glow.dots = []
        self.veil.some = []
        return look

    def _sky(self, look, near):
        for w in (2048, 1024):
            m = self.store.models.get(self.sky_key + (w, ))
            if m is not None:
                m.used = self.store.now
                if self.sky is None or self.sky[0] < w:
                    self.sky = w, planet_view.Sky(m.made)
                break
        if self.sky is None or self.sky[0] < 2048 and self.detail > 0.8:
            self.store.ask(self.sky_key + (2048 if self.sky else 1024, ), 6.0 if self.sky else 0.0)
        if self.sky is None:
            g.glDepthMask(True)
            g.glClearColor(0.01, 0.012, 0.02, 1.0)
            g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        else:
            self.sky[1].draw(look, near[1] if near is not None else None)
        s = look.view[:3, :3] @ look.sun  # the sun's own glare
        if s[2] < 0 and look.disc < 0.099:  # (nearer than that it has a face)
            self.glow.dot(look.sun * 2.0e6, 2.0e6 * look.disc * 7, tuple(0.5 * c for c in look.colour))
        todo = []
        for i in range(len(self.system.bodies)):
            if near is not None and i == near[0]:
                continue
            b = self.ball(i)
            s = self.body(i).sight(look.at)
            wide = s["angle"] / math.radians(look.fov / 2)
            for w in (256, ) if wide < 0.06 else (256, 512) if wide < 0.3 or self.detail < 0.8 else (256, 1024):
                self.store.ask(self._ball_key(i, w), 1.0 if w == 256 else 7.0 - min(1.0, wide))
            if b is not None and wide > 0.0004:
                todo.append((float(np.linalg.norm(s["middle"])), b))
        for _, b in sorted(todo, key=lambda t: -t[0]):
            b.draw(look)

    def _planets(self, sc, look):
        """The planet whose ground's to be seen: (its number, its PlanetView), or None."""
        b, _, _ = sc.space.near(look.at)
        i = sc.space.bodies.index(b) - 1 if b is not None else -1
        if i < 0 or self.planets[i].gas:
            return None
        s = b.sight(look.at)
        if s["seen"] > b.true * 3.3:
            return None
        pv = self.ground(sc, i)
        pv.sink = 0.15 if self.game.house else 0.0  # (its floor's level with the ground)
        pv.delfs = self.game.land.delfs if self.game.land is not None and self.game.land.body == i else []
        pv.dry = bool(self.game.house) or self.game.roofed > 0.3 or (
            self.game.mode == "foot" and self.game.land is not None and self.game.land.cave is not None)
        pv.follow(look)
        if s["seen"] > b.true * 1.2 and pv.ready < 0.9 and self.ball(i) is not None and s["seen"] > b.true * 2.9:
            return None
        return i, pv

    # ------------------------------------------------------------------ out in the open
    def ship_at(self, kind, style, seed, M, far, power=0.0, gear=False, aim=None, burn=None, glow=True, own=False,
                swing=None):
        """Puts a ship in the picture: its matrix, how far off it is, and how hard it's pushing (0 to 1)."""
        spec = spec_of(kind)
        if far > spec["long"] * 1600:
            return None
        if colossus.stands(kind) and (own or self.much(spec["long"], far) > 0.02):
            return self._walker(kind, style, M, far, power, gear, swing, burn, own)
        m = self.store.ship(kind, style, seed, 1.0 if own else self.much(spec["long"], far))
        if m is None or "body" not in m.things:
            return None
        s, more = m.made, {"macro": m.made.macro, "lit": 0.12 + 0.88 * min(1.0, power * 3.0)}
        if burn:
            more["burn"] = burn
        self.outs.append((m.things["body"], M, more))
        if m.key[-1] > 0.3:
            if gear and "gear" in m.things:              # (or a share of them: they're drawn up into her)
                self.outs.append((m.things["gear"], M if gear is True or gear >= 1.0 else
                                  M @ np.diag([1.0, max(0.02, gear), 1.0, 1.0])))
            if gear is True and "ramp" in m.things and own:
                self.outs.append((m.things["ramp"], M))
            if s.turrets and "turret" in m.things and far < spec["long"] * 60:
                back = np.linalg.inv(M[:3, :3])
                for q, up, sz in s.turrets:
                    T = M @ pointing(q, up, (0, 0, 1)) @ np.diag([sz, sz, sz, 1.0])
                    tip = -8.0
                    if aim is not None:
                        w = back @ (np.asarray(aim) - (M @ np.array([*q, 1.0]))[:3])
                        w = np.linalg.inv(pointing(q, up, (0, 0, 1))[:3, :3]) @ w
                        T = T @ turn_y(math.atan2(w[0], w[2]))
                        tip = -max(-4.0, min(70.0, math.degrees(math.atan2(w[1], math.hypot(w[0], w[2])))))
                    self.outs.append((m.things["turret"], T))
                    if "barrels" in m.things:
                        self.outs.append((m.things["barrels"], T @ place(s.barrel, pitch=tip)))
        if glow and power > 0.02 and s.engines and self.much(spec["long"], far) > 0.004:
            colour = PEOPLE_DRIVE.get(style, DRIVES[spec["size"]])
            back = M[:3, :3] @ np.array([0.0, 0.0, -1.0])
            for q, r in s.engines[:8 if own else 5]:
                p = (M @ np.array([*q, 1.0]))[:3]
                k = power * (0.92 + 0.08 * math.sin(self.time * 40 + q[0]))
                self.glow.dot(p + back * r * 0.4, r * 1.5, mul(colour, 0.5 + 0.6 * k))
                self.glow.streak(p, p + back * r * (2.0 + 9.0 * k), r * 0.75, mul(colour, 0.55 * k))
                self.glow.streak(p, p + back * r * (1.0 + 5.0 * k), r * 0.35, mul((1.0, 1.0, 1.0), 0.8 * k))
        if far < spec["long"] * 260 and glow:  # (its lights are what's seen of it from far off)
            r = max(0.25 + spec["long"] * 0.004, far * 0.0032)
            for q, colour, blink in s.lights[:None if far < spec["long"] * 40 else 4]:
                if not blink or (self.time * 0.9 + q[0]) % 1.0 < 0.12:
                    self.glow.dot((M @ np.array([*q, 1.0]))[:3], r, mul(colour, 0.7))
        return m

    def _own(self, game, look):
        """Your own ship, wherever it stands."""
        sc, c = game.sc, game.u.ship
        M = game.ship_matrix(self.E)
        if M is None:
            return
        s = sc.ship
        if game.mode == "raid" and not sc.stormed:
            return  # (your pod's in the wall)
        if game.mode == "foot" and game.land.mech is not None and game.land.mech.get("craft"):
            return  # (she's what you're walking in, or driving)
        far = float(np.linalg.norm(M[:3, 3]))
        flying = game.mode in ("fly", "aboard") and not sc.docked and not s.landed and sc.perched is None
        if game.mode == "aboard" or game.mode == "fly" and game.view == "cockpit" and in_a_room(c):
            return  # (you're in its rooms)
        if game.walk.climber is not None and game.walk.out:  # (it's what you wear)
            fast = float(np.linalg.norm(game.walk.climber.v))
            clip = "idle" if fast < 1.0 else "fall" if not game.walk.walks else "walk" if fast < 3.5 else "run"
            return self.held(game, game.stones.tool(), game.walk.stands(), clip, fast if game.walk.walks else None,
                             game.walk.pitch)
        power = min(1.0, 0.18 + abs(s.push[2]) * 0.6 + (0.5 if s.stride else 0.0)) if flying else 0.0
        burn = (1.0, 0.45, 0.15, min(0.8, s.heat * 0.9)) if flying and s.heat > 0.05 else None
        if self.quiet.get("shield", 0) > self.time:
            burn = (0.4, 0.75, 1.0, 0.7 * (self.quiet["shield"] - self.time) / 0.3)
        t = sc.movers.get(sc.target)
        aim = sub(sc.rel(t.ship.at), self.E) if t is not None and flying else None
        if sc.manned:
            aim = mul(sc.gun, 3000.0)
        if sc.unseen(0) and flying:
            burn = (0.5, 0.3, 1.0, 0.8)
        gear = True if not flying or self.legs >= 1.0 and s.speed < 0.5 else self.legs if self.legs > 0.02 else False
        first = len(self.outs)
        self.ship_at(c.kind, c.style, c.paint, M, far, power, gear=gear, aim=aim, burn=burn, own=True,
                     swing=sc.swings.get(0))
        if flying and sc.setting is None and s.body is not None and s.push[1] > 0.05 and \
                s.height - game.under() < 400 and not s.deep and not sc.suited and not colossus.stands(c.kind):
            self._jets(M, s, min(1.0, s.push[1] * 1.3))
        self.firm += [(*q[:2], False) for q in self.outs[first:]]
        self._in_clamps(game, c, M, far)
        self._in_dock(c, M, far)

    def _hulls(self, game):
        """Ships that may go in and out of a dock: [(id, kind, style, seed, matrix, how much shield it has)]."""
        sc, c, out = game.sc, game.u.ship, []
        if game.mode in ("fly", "aboard") and not sc.suited and not sc.ship.landed:
            M = game.ship_matrix(self.E)
            if M is not None:
                out.append((0, c.kind, c.style, c.paint, M, sc.shield))
        for m in sc.movers.values():
            if m.spec["size"] not in "SM" or m.fort or m.empty or m.id not in self.shapes or sc.unseen(m.id):
                continue
            p = sub(sc.rel(m.ship.at), self.E)
            if size(p) < 6000:
                out.append((m.id, m.kind, *self.shapes[m.id], matrix(m.ship.q, p),
                            m.shield / max(1.0, m.spec["shield"])))
        return out

    def _crossed(self, game, dock, V, w, h):
        """What ships do to the field over a dock: the rings in it, and their own shields are lit up there."""
        rings, back, n = [], np.linalg.inv(V), V[:3, 2] / np.linalg.norm(V[:3, 2])
        for i, kind, style, seed, M, shield in self.hulls:
            long, q = spec_of(kind)["long"], back @ M[:, 3]
            if abs(q[2]) > long * 1.5 or abs(q[0]) > w / 2 or abs(q[1]) > h / 2 or shield < 0.03:
                continue
            m = self.store.ship(kind, style, seed, 1.0 if i == 0 else self.much(long, float(np.linalg.norm(M[:3, 3]))))
            if m is None or "body" not in m.things:
                continue
            t = m.things["body"]
            ball = M @ place(t.middle) @ np.diag([*(np.maximum(t.half, 0.2) * t.fills * 1.06), 1.0])
            reach = float(np.linalg.norm(ball[:3, :3].T @ n))      # (how far it goes, along the way through)
            plane = float(n @ V[:3, 3])
            off = abs(float(n @ ball[:3, 3]) - plane) - reach
            wide, strong = max(1.2, reach * 0.42), 0.45 + 0.55 * min(1.0, shield)
            if off < wide * 1.5:
                self.skins.add(ball, (*n, plane), wide, strong)
            got = cosmos_art.crossing(V, ball)
            if got is None:
                continue
            (a, b, c), mid = got
            big = (1.0 / max(a * c - b * b, 1e-9))**0.25
            was = self.passing.get((dock, i))
            if was is None and i == 0:
                game.sound("shield_up", 0.4, 1.25)
            self.passing[dock, i] = [(a, b, c), mid, max(big, was[2] if was else 0.0), self.time, strong]
        for (d, i), ((a, b, c), mid, big, at, strong) in list(self.passing.items()):
            since = self.time - at
            if d == dock and 0.0 <= since < 2.5:         # (it goes on for a while, once they're through)
                rings.append(((a, b, c, big * 0.8 + 1.0),
                              (*mid, strong * math.exp(-since * 1.6), max(0.0, 1.0 - since * 5.0))))
            elif not 0.0 <= since < 2.5:
                del self.passing[d, i]
        return rings

    def shudder(self, m):
        """Something's gone off inside a ship or a station (its Mover): she shakes, and sheds sparks."""
        self.shaken[m.fort or m.id] = self.time
        if not m.fort:
            for _ in range(10):
                way = unit([random.gauss(0, 1) for _ in range(3)])
                q = ds.qturn(m.ship.q, (way[0] * 0.09 * m.long, way[1] * 0.07 * m.long, way[2] * 0.36 * m.long))
                self.sparks.one(add(self.game.sc.rel(m.ship.at), q), add(m.ship.vel, ds.qturn(m.ship.q, way), 14.0),
                                (1.0, 0.6, 0.25), m.long * 0.006 + 0.3, 1.0, 1.0)

    def _shaking(self, i, long, M):
        """A hull's matrix, as it shudders."""
        t = self.time - self.shaken.get(i, -99.0)
        if not 0 <= t < SHUDDER:
            return M
        k = (1 - t / SHUDDER)**2
        a, b = math.sin(t * 47.0) * k, math.sin(t * 38.0 + 1.0) * k
        s = min(2.2, long * 0.009)
        turn = place((a * s, b * s * 0.8, 0.0), yaw=0.35 * b * min(1.0, 200.0 / long),
                     roll=1.1 * a * min(1.0, 200.0 / long))
        return M @ turn

    def _outside(self, game, look):
        self.outs, self.lamps, self.vast = [], [], set()
        sc, E = game.sc, self.E
        self.hulls = self._hulls(game) if not sc.docked else []
        self._own(game, look)
        flying = not sc.docked
        shade = None
        for p in self._space_places(sc):
            self._station(sc, p, game)
        if sc.docked and game.mates is not None and game.mode not in ("raid", "race"):
            p = game.u.places.get(game.u.you.place)
            if p is not None and p.dock and (p.kind in skirmish.SHAPES or cosmos_anchor.ours(p)):
                self._ships_in(game, p)
        if flying or game.mode == "foot":
            for m in sc.movers.values():
                if m.fort:
                    continue
                p = sub(sc.rel(m.ship.at), E)
                far = size(p)
                q = m.ship.push
                burn = (0.4, 0.75, 1.0, 0.8) if self.quiet.get(m.id, 0) > self.time else None
                if sc.unseen(m.id):  # (veiled: yours glow, others are next to nothing)
                    if m.side != "you":
                        if far < 4000 and random.random() < 0.3:
                            self.glow.dot(p, m.long * random.uniform(0.1, 0.4), (0.05, 0.03, 0.10))
                        continue
                    burn = (0.5, 0.3, 1.0, 0.8)
                aim = None
                if m.quarry == 0:
                    aim = mul(E, -1.0)
                elif m.quarry in sc.movers:
                    aim = sub(sc.rel(sc.movers[m.quarry].ship.at), E)
                style = self.shapes.get(m.id)
                if style is None:
                    c = game.u.craft(m.craft) if m.craft else None
                    style = self.shapes[m.id] = (c.style, c.paint) if c is not None else sc.style_of(m)
                if m.empty:
                    self.ship_at(m.kind, style[0], style[1], matrix(m.ship.q, p), far, glow=False)
                    continue
                self.ship_at(m.kind, style[0], style[1], self._shaking(m.id, m.long, matrix(m.ship.q, p)), far,
                             0.0 if m.out else 0.25 + 0.6 * abs(q[2]) + (0.4 if m.ship.stride else 0.0), aim=aim,
                             burn=burn, swing=sc.swings.get(m.id))
                if m.craft and (ds.base(m.kind) in colossus.CLAMPS or genomeships.is_one(m.kind) or
                                m.kind == prometheus.KIND):
                    self._in_clamps(game, game.u.craft(m.craft), matrix(m.ship.q, p), far)
                if m.rack:
                    self._racked(m, matrix(m.ship.q, p), far)
                elif m.craft and (c := game.u.craft(m.craft)) is not None and c.dock:
                    self._in_dock(c, matrix(m.ship.q, p), far)
                if m.out and random.random() < 0.25:  # (something's loose in her engine room)
                    back = add(sc.rel(m.ship.at), m.ship.ahead, -0.42 * m.long)
                    self.sparks.one(back, m.ship.vel, (0.6, 0.8, 1.0), m.long * 0.012 + 0.4, 0.7, 1.0)
        if flying and game.mode != "foot":
            self._adrift(sc)
            self._motes(sc)
        if self.on is not None:
            shade = self._on_ground(game)
        if game.mode == "race":
            self._racing(game)
            ahead = np.asarray(game.race.ahead if game.race.ahead is not None else (0.0, 0.0, 0.0), float)
            return self.outs, shade if game.race.body >= 0 else (ahead * 24.0, 40.0)
        if game.mode == "foot":
            return self.outs, shade
        long = spec_of(game.u.ship.kind)["long"]
        if game.mode == "fly" and game.view != "cockpit":
            if game.stones.rock is not None:
                self._by_a_rock(game)
                return self.outs, (np.zeros(3), 26.0)
            M = game.ship_matrix(E)
            if M is not None:
                return self.outs, (M[:3, 3], long * 0.8)
        return self.outs, shade

    def _by_a_rock(self, game):
        """Out in your suit by an asteroid: your lamp, brighter where no sun comes, and the cutter."""
        k = game.stones.rock
        s = game.stones.shape(k)
        if s is None:
            return
        deep = -float(s.work.whole(game.sc.in_rock(k, self.E))[0])
        dark = min(1.0, max(0.25, deep / 5.0)) * (0.35 if game.hide.weighs else 1.0)
        if k.sea:
            dark = min(1.0, max(0.0, -game.sc.ship.height) / 40.0) * (0.35 if game.hide.weighs else 1.0)
        w = np.asarray(self.look.view[:3, :3].T @ np.array([0.0, 0.0, -1.0]))
        self.lamps.append((w * 0.4, mul((1.0, 0.95, 0.85), 1.9 * dark), 30.0))
        if game.stones.beam is not None:
            a, b, hits = game.stones.beam
            a, b = (np.asarray(q) - self.E for q in (a, b))
            self.glow.streak(a, b, 0.03, (1.0, 0.55, 0.2))
            if hits:
                self.glow.dot(b, 0.3 + 0.1 * math.sin(self.time * 60), (1.0, 0.6, 0.25))
                self.lamps.append((b + (a - b) * 0.15, (1.6, 0.9, 0.4), 6.0))

    def chips(self, p, v, ore=False):
        """Bits of rock fly off, from a place (from you), some way."""
        self.sparks.burst(p, 9, 3.0, (0.9, 0.6, 0.3) if ore else (0.5, 0.45, 0.4), 0.05, 0.9, v)

    def _space_places(self, sc):
        return [p for p in sc.u.spots() if p.kind not in ("town", "belt", "razed")]

    def station_matrix(self, sc, p):
        return matrix(sc.turned(p), sub(sc.rel(p.at), self.E))

    def _station(self, sc, p, game):
        q = sub(sc.rel(p.at), self.E)
        far = size(q)
        if (p.was or p.kind) in holdings.OUTWORKS:
            return self._outwork(sc, p, q, far)
        if anchorage.is_one(p):
            M = matrix(sc.turned(p), q)
            if p.id in self.shaken and game.mode != "raid":
                M = self._shaking(p.id, anchorage.reach_of(p), M)
            return self._anchorage(sc, p, game, M, far)
        wide = 5 * skirmish.GATE if p.was == hollow.WELL else 2 * skirmish.GATE if p.kind == "gate" else \
            2 * arcology.reach_of(p) if arcology.KIND in (p.kind, p.was) else {
                "outpost": 260, "refinery": 700, "port": 900, "yard": 1400, "citadel": 2200, "factory": 1000
            }[p.was or p.kind]
        if far > 3.5e6 or self.much(wide, far) < 0.002:
            return
        M = matrix(sc.turned(p), q)
        if p.id in self.shaken and game.mode != "raid":
            M = self._shaking(p.id, wide, M)
        if p.was == hollow.WELL:
            return self._well(sc, p, M, q, far)
        if p.kind == "gate":
            m = self.store.afield("gate", FACTIONS.get(p.owner, FACTIONS["league"])["style"])
            if m is None:
                return
            self.outs.append((m.things["body"], M, {"macro": 0.5}))
            x, y, _ = quat_axes(sc.turned(p))
            if far < 60000:  # what's in the ring, turning
                for i in range(90):
                    a = i * 2.39996 + self.time * (0.10 + 0.25 / (1 + i % 7))
                    r = skirmish.GATE * 0.96 * math.sqrt((i + 0.5) / 90)
                    c, s = math.cos(a) * r, math.sin(a) * r
                    b = a - 0.30
                    e, t = math.cos(b) * r, math.sin(b) * r
                    self.glow.streak(add(add(q, x, c), y, s), add(add(q, x, e), y, t), 9 + r * 0.05,
                                     mul((0.22, 0.42, 0.75), 0.35 + 0.25 * math.sin(self.time * 2 + i)))
            return
        style = p.looks
        if p.was:
            return self._unfinished(sc, p, M, q, far, wide)
        stormed = game.mode == "raid" and game.boards_station() == p.id
        near = stormed or game.mode == "deck" and game.house is None and game.u.you.place == p.id or \
            sc.docked == p.id or far < wide * 6 and sc.asked == p.id
        m = self.store.station(p.kind, style, p.seed, 1.0 if near else self.much(wide, far))
        if m is None or "body" not in m.things:
            return
        self.outs.append((m.things["body"], M, {"macro": m.made.macro}))
        if cosmos_arc.ours(p):
            if near:  # (you may be out in it soon)
                self.store.ask(cosmos_arc.deck_key(p, 0), 4.5)
            self._arc_parts(sc, p, game, M, far)
        if "turret" in m.things and m.made.turrets and far < 12000:
            for at, up, sz in m.made.turrets:
                self.outs.append((m.things["turret"], M @ pointing(at, up, (0, 0, 1)) @ np.diag([sz, sz, sz, 1.0])))
        if far < 25000:
            for at, colour, blink in m.made.lights[:80]:
                if not blink or (self.time * 0.8 + at[0] * 0.01) % 1.0 < 0.14:
                    self.glow.dot((M @ np.array([*at, 1.0]))[:3], 3.0, mul(colour, 0.6))
            if m.interior is not None and far < 4000 and "inside" in m.things and game.mode != "deck" and not stormed:
                self.outs.append((m.things["inside"], M @ m.made.frame))
            if p.kind in skirmish.SHAPES:  # what keeps the air in
                s = skirmish.SHAPES[p.kind]
                w, h, _ = s["bay"]
                V = M @ place((0.0, 0.0, s["mouth"] - 1.2))
                self.veil.add(V, w, h, min(1.0, (25000 - far) / 8000), rings=self._crossed(game, p.id, V, w, h))
            if sc.asked == p.id:  # lights to follow in
                s = skirmish.SHAPES[p.kind]
                w = s["bay"][0] * 0.42
                for i in range(16):
                    z = s["mouth"] + i * 90.0
                    k = 0.35 + 0.65 * max(0.0, math.sin(self.time * 5 + i * 0.7))
                    for x in (-w, w):
                        self.glow.dot((M @ np.array([x, -s["bay"][1] * 0.42, z, 1.0]))[:3], 3.5,
                                      mul((0.35, 1.0, 0.55), k))

    def _outwork(self, sc, p, q, far):
        """A satellite, a minefield or a platform: at work, being built, or what's left of one."""
        kind = p.was or p.kind
        if far > 60000:
            return
        style = FACTIONS.get(p.owner, FACTIONS["league"])["style"]
        m, n = self.store.afield({"mines": "mine"}.get(kind, kind), style), len(self.outs)
        if m is None or "body" not in m.things:
            return
        T = matrix(sc.turned(p), q)
        if kind == "mines":
            blink = self.time % 1.6 < 0.2
            for i, at in enumerate(sc.mines_of(p)):
                w = add(q, at)
                d = size(w)
                if self.much(5.0, d) > 0.002:
                    a = ds.qabout(unit((math.sin(i), 1.0, math.cos(i * 1.7))), self.time * 0.15 + i)
                    self.outs.append((m.things["body"], matrix(a, w)))
                if blink and d < 6000 and p.kind == "mines":
                    self.glow.dot(w, 4.0, (1.0, 0.35, 0.15))
        else:
            self.outs.append((m.things["body"], T))
            if self.time % 1.4 < 0.22 and p.kind == kind:
                for y in (24.2, -24.2) if kind == "platform" else (3.05, ):
                    self.glow.dot(add(q, (0.0, y, 0.0)), 5.0 if kind == "platform" else 2.0, (1.0, 0.4, 0.25))
        if p.kind == "ruin":
            self._char(n)
        elif p.kind == "site" and random.random() < 0.6:  # (welders)
            r = 20.0 if kind == "platform" else 4.0
            w = add(q, [random.uniform(-r, r) for _ in range(3)])
            self.glow.dot(w, 3.0, mul((0.7, 0.85, 1.3), random.uniform(0.4, 1.4)))
            if random.random() < 0.2:
                self.sparks.burst(add(w, self.E), 5, 25.0, (1.0, 0.75, 0.4), 0.5, 0.9)

    def _unfinished(self, sc, p, M, q, far, wide):
        """A station that's being built, or what's left of one."""
        site = p.kind == "site"
        stage = min(4, int(p.built * 5))
        m = self.store.get(("site", p.was, p.looks, p.seed % 3, stage) if site else
                           ("ruin", p.was, p.looks, p.seed % 3), 4.0)
        if m is None and site:  # (till the next stage is made, the last one)
            m = next((e for i in range(4, -1, -1)
                      if (e := self.store.models.get(("site", p.was, p.looks, p.seed % 3, i))) is not None), None)
        if m is not None and "body" in m.things:
            self.outs.append((m.things["body"], M, {"macro": wide / 40.0}))
        if far > 25000:
            return
        r = wide * 0.22
        if site and (sc.building == "on" or sc.u.ship.builds != p.id and int(self.time) % 7 < 5):  # welders
            for i in range(5):
                a = (int(self.time * 0.7 + i * 0.37) * 7 + i * 13) % 97
                at = (math.sin(a * 1.7) * r, math.cos(a * 2.3) * r, math.sin(a * 0.9) * r)
                w = tuple((M @ np.array([*at, 1.0]))[:3])
                if random.random() < 0.6:
                    self.glow.dot(w, wide * 0.012 + 2.0, mul((0.7, 0.85, 1.3), random.uniform(0.4, 1.4)))
                if random.random() < 0.10:
                    self.sparks.burst(add(w, self.E), 5, 25.0, (1.0, 0.75, 0.4), 0.8, 0.9)
        elif not site and random.random() < 0.05:
            w = [random.gauss(0, r) for _ in range(3)]
            self.sparks.one(add(add(q, w), self.E), (0.0, 0.0, 0.0), (0.9, 0.4, 0.12), wide * 0.006 + 1.0, 1.6, 1.0)

    def rock(self, seed, colour, vein, far, wide):
        d = 1.0 if self.much(wide, far) > 0.12 else 0.3
        k = ("rock", seed % 7 + 1, colour, vein)
        return self.store.models.get(k + (d,)) and self.store.get(k + (d,)) or self.store.get(k + (d,), 3.0) or \
            self.store.models.get(k + (0.3,))

    def _adrift(self, sc):
        E = self.E
        for k in sc.rocks:
            p = sub(sc.rel(k.at), E)
            far = size(p)
            if (rows := self.game.stones.rows(k, matrix(sc.turned(k), p))) is not None:  # (near to, as it is)
                self.outs += rows
                self.vast.add(rows[0][0])
                continue
            m = self.rock(k.seed, (0.40, 0.37, 0.34), VEIN.get(k.good, VEIN["ore"]), far, k.size)
            if m is None or "body" not in m.things:
                continue
            self.outs.append((m.things["body"], matrix(sc.turned(k), p, k.size)))
        for k in sc.moorings:                            # (what holds a base at sea)
            for row in self.game.stones.rows(k, matrix(sc.turned(k), sub(sc.rel(k.at), E))) or ():
                self.outs.append(row)
                self.vast.add(row[0])
        self.game.hide.rows(self)
        for k in sc.pods:
            p = sub(sc.rel(k.at), E)
            m = self.store.afield("lifeboat" if k.good == "people" else "pod")
            if m is not None:
                q = ds.qabout(unit((1.0, 0.6, 0.2)), self.time * 0.5 + k.id)
                self.outs.append((m.things["body"], matrix(q, p, 1.6)))
            if self.time % 1.2 < 0.25:
                self.glow.dot(p, 5.0, (0.9, 0.6, 0.2))
        for k in sc.hulks:  # what's left of ships
            p = sub(sc.rel(k.at), E)
            n = len(self.outs)
            a = k.seed + self.time * (0.10 if k.long < 60 else 0.02)
            self.ship_at(k.kind, k.style, k.seed, matrix(ds.qabout(unit((0.7, 0.4, 0.5 + k.seed % 3)), a), p), size(p),
                         glow=False)
            self._char(n)
            if k.time > 860 and random.random() < 0.3:
                self.sparks.one(add(p, E), k.vel, (1.0, 0.5, 0.15), k.long * 0.02 + 0.3, 1.5, 1.0)
        got = self.game.pod_at()
        if got is not None:  # you, on the way to another ship
            at, way = got
            p, m = sub(at, E), self.store.afield("lifeboat")
            if m is not None:
                self.outs.append((m.things["body"], matrix(ds.facing(way, sc.ship.top), p)))
                back = add(p, way, -2.3)
                self.glow.dot(back, 1.6, (0.6, 0.9, 1.4))
                self.glow.streak(back, add(back, way, -9.0), 0.7, (0.35, 0.6, 1.2))
        for at in sc.raid.pods if sc.raid is not None and sc.raid.state == "away" else ():  # marines going over
            p = sub(sc.rel(at), E)
            t = sc.movers.get(sc.raid.id)
            to = sc.space.look(at, t.ship.at) if t is not None else (0.0, 0.0, 1.0)
            M = matrix(ds.facing(unit(to), (0.0, 1.0, 0.1)), p)
            self.ship_at("boarding pod", sc.u.ship.style, 0, M, size(p), 0.9)
        for k in sc.floats:  # people in suits, and escape pods
            p = sub(sc.rel(k.at), E)
            suit = k.kind == "suit"
            way = unit(k.vel)
            q = ds.facing(way, (0.0, 1.0, 0.1))
            if suit:
                q = ds.qabout(unit((0.3, 1.0, 0.2 + k.seed % 3)), self.time * 0.25 + k.seed)
            self.ship_at(k.kind, k.style, 0 if suit else k.seed, matrix(q, p), size(p), 0.0 if suit else 0.9)
        for k in sc.finds:
            p = sub(sc.rel(k.at), E)
            far = size(p)
            if far > (6.0e5 if k.near > 3000 else 60000) or k.done and k.kind != "wreck":
                continue
            if k.kind == "empty":
                kind, style, _, q = bailing.derelict(k)
                self.ship_at(kind, style, k.seed % 9999, matrix(q, p), far, glow=False)
            elif k.kind == "genome":
                got = next((q for q in sc.u.strays() if k.key == f"genome-{q[4]}"), None)
                if got is not None and got[0] == arcology.KIND:
                    m = self.store.get(("ruin", arcology.KIND, arcology.STYLE, 0), 4.0)
                    if m is not None and "body" in m.things:
                        self.outs.append((m.things["body"], matrix((1.0, 0.0, 0.0, 0.0), p), {"macro": 8.0}))
                elif got is not None:
                    self.ship_at(got[0], genomeships.STYLE, 0, matrix(ds.qabout((0.2, 0.97, 0.1), k.seed), p), far,
                                 glow=False)
            elif k.kind == "wreck":
                kind = ("freighter", "frigate", "hauler", "corvette")[k.seed % 4]
                n = len(self.outs)
                self.ship_at(kind, ("league", "patched", "aumbrel")[k.seed % 3], k.seed,
                             matrix(ds.qabout(unit((0.4, 1.0, 0.3)), self.time * 0.02 + k.seed), p), far, glow=False)
                self._char(n)
            else:
                m = self.store.afield("probe")
                if m is not None:
                    self.outs.append((m.things["body"], matrix(ds.qabout((0.0, 1.0, 0.0), self.time * 0.2), p, 3.0)))
                if self.time % 2.0 < 0.3:
                    self.glow.dot(p, 12.0, (1.0, 0.4, 0.25))

    def _char(self, n):
        """What's been put in the picture since is burnt out."""
        self.outs[n:] = [(*t[:2], dict(t[2] if len(t) > 2 else {}, paint=(0.24, 0.21, 0.20), lit=0.0))
                         for t in self.outs[n:]]

    def _motes(self, sc):
        """Dust going by, so that you see that you're moving."""
        s = sc.ship
        air = s.body is not None and s.height < max(3000.0, s.body.air)
        if s.deep > 2.0:  # what drifts in the water, and her bubbles
            q = (np.mod(self.dust - self.drift * 2.0 + 1.0, 2.0) - 1.0) * 60.0 - self.E
            up, d = np.asarray(s.n), np.linalg.norm(q, axis=1)
            some = q[(d > 3) & (d < 55) & (q @ up < s.deep + np.dot(self.E, up) * -1.0 - 0.5)]
            pale = mul((0.30, 0.42, 0.45), 0.25 + 0.75 * math.exp(-s.deep / 160.0))
            for p in some:
                self.glow.dot(p, 0.05, pale)
            return
        if air:
            return
        moving = s.moving
        n = size(moving)
        if s.stride > 500:  # stars drawn out by the drive
            w, k = unit(moving), min(1.0, s.stride / 3.0e5)
            for i in range(90):
                a, r = i * 2.4, 30.0 + (i * 37 % 90)
                x, y = ds.qturn(s.q, (1.0, 0.0, 0.0)), ds.qturn(s.q, (0.0, 1.0, 0.0))
                z = ((i * 97.0 - self.time * (900 + 900 * k)) % 1400.0) - 300.0
                p = sub(add(add(mul(w, z), x, math.cos(a) * r), y, math.sin(a) * r), self.E)
                self.glow.streak(p, add(p, w, 60.0 + 160 * k), 0.16, (0.25, 0.35, 0.55))
            return
        q = np.mod(self.dust - self.drift + 1.0, 2.0) - 1.0
        q = q * 120.0 - self.E
        d = np.linalg.norm(q, axis=1)
        some = q[(d > 6) & (d < 110)]
        way = mul(moving, min(0.03, 6.0 / max(1.0, n)))
        for p in some:
            self.glow.streak(p, add(tuple(p), way), 0.05, (0.35, 0.37, 0.42))

    # ------------------------------------------------------------------ shots and blasts
    def _shots(self, game):
        sc, E = game.sc, self.E
        if game.mode in ("fly", "aboard") and not sc.docked:
            for s in sc.shots:
                p = sub(s.at, E)
                if s.mine:
                    m = self.store.afield("probe")
                    if m is not None and size(p) < 4000:
                        q = ds.qabout((0.3, 1.0, 0.0), self.time * 0.7)
                        self.outs.append((m.things["body"], matrix(q, p, 1.4)))
                    if self.time % 0.8 < 0.2:
                        self.glow.dot(p, 5.0 + size(p) * 0.004, (1.4, 0.15, 0.08))
                    continue
                if s.aim >= 0:
                    w = unit(s.vel)
                    m = self.store.afield("missile")
                    if m is not None:
                        x, y, z = quat_axes(ds.facing(w))
                        self.outs.append((m.things["body"], frame(x, y, z, p) @ np.diag([1.5, 1.5, 1.5, 1.0])))
                    self.glow.streak(add(p, w, -26.0), add(p, w, -2.0), 1.1, (1.0, 0.6, 0.25))
                    self.glow.dot(add(p, w, -3.0), 5.0, (1.0, 0.7, 0.35))
                    if random.random() < 0.6:
                        self.sparks.one(add(s.at, w, -5.0), (0.0, 0.0, 0.0), (0.22, 0.20, 0.18), 2.4, 1.6, 1.5)
                    continue
                c = FIRE.get(s.paint or s.side, FIRE["league"])
                w = unit(sub(s.vel, sc.ship.vel))
                n = 14.0 + 26.0 * s.big
                self.glow.streak(p, add(p, w, n), 0.35 + 0.8 * s.big, mul(c, 1.3))
                self.glow.streak(p, add(p, w, n), 0.12 + 0.3 * s.big, (1.2, 1.2, 1.2))
            for a, b, side, t in self.zaps:  # the drones' little turrets
                c, a, b = FIRE.get(side, FIRE["league"]), sub(a, E), sub(b, E)
                self.glow.streak(a, b, 0.35, mul(c, 14.0 * t))
                self.glow.streak(a, b, 0.10, (18.0 * t, ) * 3)
            self._gifts(sc, E)
            for m in sc.movers.values():  # and what they cut and weld with
                if m.beam is not None and size(m.last) < 5000:
                    a, b = sub(sc.rel(m.ship.at), E), sub(m.beam, E)
                    b = add(b, ((m.seed % 7 - 3) * 0.5, math.sin(self.time * 3 + m.seed) * 2.0, (m.seed % 5 - 2) * 0.6))
                    self.glow.streak(a, b, 0.14, (1.2, 0.8, 0.35))
                    self.glow.dot(b, 2.2 + 1.4 * math.sin(self.time * 60 + m.id), (1.4, 1.1, 0.7))
            if game.beam:  # the mining beam: (from, to), from your ship
                a, b = (sub(q, E) for q in game.beam)
                self.glow.streak(a, b, 0.5, (0.4, 1.0, 0.7))
                self.glow.streak(a, b, 0.16, (1.2, 1.4, 1.3))
                self.glow.dot(b, 7.0 + math.sin(self.time * 50), (0.5, 1.0, 0.7))
            self.glow.many(self.sparks.rows(np.asarray(E)))
        for p, r, c, t, long in self.flash:
            k = max(0.0, t / long)
            self.glow.dot(sub(p, E), r * (1.25 - 0.4 * k), mul(c, 2.2 * k * k))

    def boom(self, p, big, v=(0.0, 0.0, 0.0)):
        """A blast, places from your ship."""
        r = max(6.0, big)
        self.flash.append([p, r * 2.4, (1.0, 0.75, 0.45), 0.7, 0.7])
        self.flash.append([p, r * 5.0, (0.5, 0.4, 0.35), 0.25, 0.25])
        self.sparks.burst(p, 40, r * 1.5, (1.0, 0.55, 0.2), r * 0.10, 1.6, v)
        self.sparks.burst(p, 26, r * 0.7, (0.7, 0.25, 0.08), r * 0.30, 2.4, v, r * 0.1)
        self.sparks.burst(p, 24, r * 3.0, (1.2, 1.0, 0.7), r * 0.02 + 0.2, 1.2, v)

    def hit(self, p, big, rock=False):
        c = (0.9, 0.75, 0.55) if rock else (0.7, 0.85, 1.0)
        self.sparks.burst(p, 7, 60.0, c, 0.5 + big * 0.4, 0.45)
        self.flash.append([p, 4.0 + 6 * big, c, 0.12, 0.12])

    def splash(self, sc, blow):
        """Your ship goes into the sea, or comes up out of it, as hard as that (m/s)."""
        s, long = sc.ship, sc.ship.spec["long"]
        x, _, z = quat_axes(ds.facing(cross(s.n, (0.3, 1.0, 0.2)), s.n))
        k, r = min(1.0, 0.35 + blow / 140.0), random.Random(int(self.time * 60))
        at = mul(s.n, -s.height)
        for i in range(int(90 * k)):
            a, out = r.uniform(0, 2 * math.pi), r.uniform(0.2, 1.0)
            side = add(mul(x, math.cos(a)), z, math.sin(a))
            p = add(at, side, long * 0.22 * out)
            v = add(mul(side, (6.0 + 13.0 * k) * out), s.n, (9.0 + 30.0 * k) * r.uniform(0.3, 1.0))
            self.sparks.one(p, v, (0.55, 0.62, 0.66), long * 0.012 + 0.25, r.uniform(0.6, 1.5), 1.4)
        for i in range(40):  # the foam it leaves, spreading
            a = i * math.pi / 20
            side = add(mul(x, math.cos(a)), z, math.sin(a))
            self.sparks.one(add(at, side, long * 0.2), mul(side, 5.0 + 9.0 * k), (0.26, 0.31, 0.33), long * 0.02 + 0.3,
                            r.uniform(1.4, 2.4), 1.8)

    def zap(self, a, b, side):
        self.zaps.append([a, b, side, 0.09])

    def ray(self, a, b, colour, r, long):
        """A beam that fades."""
        self.rays.append([a, b, colour, r, long, long])

    def ring(self, p, far, colour, long):
        """Something that spreads from a place, as far as that."""
        self.rings.append([p, far, colour, 0.0, long, long])

    def arc(self, a, b):
        """Lightning."""
        n = 9
        w = size(sub(b, a)) / n * 0.35
        p = [a] + [add(add(a, sub(b, a), i / n), [random.uniform(-w, w) for _ in range(3)]) for i in range(1, n)] + [b]
        for u, v in zip(p, p[1:]):
            self.ray(u, v, (0.7, 0.85, 1.4), 0.5, 0.22)

    def _globe(self, p, r, colour, many=5):
        """Rings round a place, for something with the shape of a ball."""
        t = np.linspace(0, 2 * math.pi, 41)
        for i in range(many):
            a, h = i * math.pi / many, (i + 0.5) / many * 2 - 1
            c = math.sqrt(1 - h * h)
            for q in (np.stack([np.cos(t) * math.cos(a), np.sin(t), np.cos(t) * math.sin(a)], 1),
                      np.stack([np.cos(t) * c, np.full_like(t, h), np.sin(t) * c], 1)):
                q = q * r + np.asarray(p, float)
                rows = np.empty((40, 10))
                rows[:, :3], rows[:, 3:6] = (q[1:] + q[:-1]) / 2, (q[1:] - q[:-1]) / 2
                rows[:, 6:9], rows[:, 9] = colour, np.maximum(0.3, np.linalg.norm(rows[:, :3], axis=1) * 0.0016)
                self.glow.many(rows)

    def _gifts(self, sc, E):
        """What prototypes do that's to be seen."""
        for a, b, c, r, t, long in self.rays:
            k = t / long
            a, b = sub(a, E), sub(b, E)
            self.glow.streak(a, b, r * (0.6 + 0.8 * k), mul(c, 1.2 * k))
            self.glow.streak(a, b, r * 0.3, (1.6 * k, ) * 3)
        for p, far, c, _, t, long in self.rings:
            k = t / long
            self._globe(sub(p, E), far * (1.0 - k * k), mul(c, 0.7 * k), 4)
        for i, s in sc.gifts.items():
            if s["on"] > 0 and (i == 0 or i in sc.movers) and sc._is(i, "bubble"):
                p = (0.0, 0.0, 0.0) if i == 0 else sc.rel(sc.movers[i].ship.at)
                long = sc.ship.spec["long"] if i == 0 else sc.movers[i].long
                self._globe(sub(p, E), 2000.0 + long, mul((0.25, 0.6, 0.9), min(1.0, s["on"])), 8)

    def muzzle(self, p, big, side):
        self.flash.append([p, 2.0 + 5.0 * big, FIRE.get(side, FIRE["league"]), 0.07, 0.07])

    # ------------------------------------------------------------------ on a planet
    def stand(self, p, way=None, d=None):
        """A matrix for something on the ground at p (the planet's axes), looking some way along it."""
        T, eye, scale = self.on
        turn = T[:3, :3]
        d = d if d is not None else unit(p)
        z = way or (0.3, 0.2, 0.9)
        z = unit(sub(z, mul(d, dot(z, d))), (0.0, 0.0, 1.0))
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2] = cross(d, z), d, z
        M[:3, :3] = turn @ M[:3, :3] * scale
        M[:3, 3] = turn @ (np.asarray(p, float) - eye) * scale
        return M

    def plot(self, d):
        """The axes of a place on the ground: east, up and south."""
        e = unit((d[2], 0.0, -d[0]), (1.0, 0.0, 0.0))
        return self.stand(mul(d, self.game.land.R + self.game.land.high(d)), mul(cross(d, e), -1.0), d)

    def _on_ground(self, game):
        """Everything that stands on it near the eye. Gives (the shadows' middle, their reach)."""
        land, store = game.land, self.store
        T, eye, scale = self.on
        turn = T[:3, :3]
        up = eye / np.linalg.norm(eye)
        stand, plot = self.stand, self.plot

        def near(p, far):
            return float(np.linalg.norm(np.asarray(p, float) - eye)) < far

        t = self.time
        first, self.cars, rough = len(self.outs), set(), range(0)
        dark = min(1.0, max(0.0, 0.25 - float(np.dot(up, T[:3, :3].T @ self.look.sun))) / 0.25)
        if land.cave is not None:
            dark = 1.0
        elif self.pv.under > 40.0:  # (down there it's always night)
            dark = max(dark, min(1.0, (self.pv.under - 40.0) / 140.0))
        dark = max(dark, game.roofed)
        for p in land.towns:
            q = mul(p.way, land.R + p.has.get("high", 0.0))
            if near(q, 6000):
                self._town(game, p, plot(tuple(p.way)), dark)
        low = land.R + land.high(tuple(up))
        high = float(np.linalg.norm(eye)) - low
        if high < 2500:
            for q in land.sites.values():
                if near(q.p, 1800):
                    self._site(game, q, plot(q.d), dark)
        if high < 260:
            stones = len(self.outs)
            for n in land.nodes.values():
                far = float(np.linalg.norm(np.asarray(n.p) - eye))
                if far < 420:
                    self._node(land, n, stand, far)
            rough = range(stones, len(self.outs))
        for b in land.bases():
            if near(land.base_at(b), 700):
                self._base(land, b, turn, eye, scale)
        self.firm += [(*q[:2], i in rough) for i, q in enumerate(self.outs[first:], first) if i not in self.cars]
        if high < 260 and land.cave is None and game.mode != "race":  # (nobody'd see it at that speed)
            self._small(land, eye, up)
        for q in land.things.values():
            if q.kind in ("crate", "relic", "tablet", "clutch") and q.site is not None and near(q.p, 160):
                m = store.afield(q.kind, "league", q.seed % 3 if q.kind == "tablet" else 0)
                if m is not None:
                    M = stand(q.p, land._flat(tuple(math.sin(q.seed + k) for k in (0, 2, 4))))
                    self.outs.append((m.things["body"], M))
            elif q.kind == "lost" and near(q.p, 160):
                self.person(dict(people="human", role="pilot", seed=q.seed), stand(q.p, mul(land.ahead, -1.0)), "sit",
                            t, 30.0)
        if high < 900:
            for m in land.mobs.values():
                self._mob(game, land, m, stand, eye)
        k = land.f["skiff"]
        m = store.afield("skiff") if k and k["on"] == land.key else None
        if m is not None and land.cave is None and (not land.riding or land.mount is not None):
            d = tuple(k["way"])
            self.outs.append((m.things["body"], stand(mul(d, land.R + land.high(d)))))
        if land.cave is None and game.mates is not None:
            for way, who, sunk in game.mates.ships_down(land):
                self._ship_stands(land, way, who, sunk, stand, eye)
        if land.cave is None:
            self._works_stand(game, land, stand, eye)
        if game.mode == "foot":
            self._you(game, land, stand)
            if game.raise_kind and land.mech is not None:
                self.work_plan(land, game.raise_kind, not land.may_raise(game.raise_kind))
            if land.beam and land.mech is None:  # (the cutter's, from your hand)
                hand = add(add(add(land.p, land.up, 1.25), land.right(), 0.28), land.ahead, 0.55)
                a, b = (tuple(turn @ (np.asarray(q, float) - eye)) for q in (hand, land.beam))
                self.glow.streak(a, b, 0.035, (1.0, 0.55, 0.2))
                self.glow.dot(b, 0.4 + 0.1 * math.sin(t * 60), (1.0, 0.6, 0.25))
            if dark > 0.1 and game.torch:
                w = np.asarray(self.look.view[:3, :3].T @ np.array([0.0, 0.0, -1.0]))
                self.lamps.append((w * 2.0, mul((1.0, 0.95, 0.85), 2.2 * dark), 34.0))
                if land.cave is not None or game.roofed > 0.3:
                    self._torch_dust(np.asarray(land.p, float), turn, w, dark)
        elif game.mode == "fly" and dark > 0.1:  # (her own lights, on the ground)
            deep, long = max(4.0, game.sc.ship.height - game.under()), game.sc.ship.spec["long"]
            if deep < 420:
                d = np.asarray(game.sc.ship.ahead, float)
                for k in (0.3, 1.6):
                    self.lamps.append((-np.asarray(self.E) + d * (long * 0.4 + k * deep) - turn @ up * deep * 0.55,
                                       mul((1.0, 0.96, 0.88), 2.6 * dark), 60.0 + deep * 1.9))
        self.glow.many(self.dirt.rows(eye, turn))
        self._weather(land, turn, up, high)
        reach = 34.0 if high < 60 else min(320.0, high * 2.0)
        w = self.look.view[:3, :3].T @ np.array([0.0, 0.0, -1.0])
        if high > 60:
            return turn @ (-up * high) + w * 0.0, reach
        return w * reach * 0.6, reach

    def _torch_dust(self, at, turn, ahead, dark):
        """Dust hanging in the torch's beam under the ground: specks that stay where they are as you go by (at: where
        you are, planet axes), lit by how near the middle of the beam they are."""
        wide, n = 7.0, 200 if _platform.on_android() else 500
        if self.mote is None:
            self.mote = np.random.default_rng(5).random((500, 4))
        f, t = self.mote[:n], self.time
        sway = np.stack([np.sin(t * 0.31 + f[:, 3] * 40), np.sin(t * 0.23 + f[:, 3] * 71) - t * 0.05,
                         np.cos(t * 0.27 + f[:, 3] * 53)], 1) * 0.12
        p = (np.mod(f[:, :3] * wide + sway - at, wide) - wide / 2) @ turn.T
        d = np.linalg.norm(p, axis=1)
        mid = np.clip((p @ ahead / np.maximum(d, 1e-6) - 0.80) / 0.17, 0.0, 1.0)
        k = mid * np.clip((d - 0.35) / 0.5, 0.0, 1.0) * np.clip((wide / 2 - d) / 1.2, 0.0, 1.0) * dark
        see = k > 0.02
        rows = np.zeros((int(see.sum()), 10))
        rows[:, :3] = p[see]
        rows[:, 6:9] = (0.35 + 0.5 * f[see, 3:4]) * k[see, None] * (1.0, 0.93, 0.8)
        rows[:, 9] = 0.003 + 0.005 * f[see, 3]
        self.glow.many(rows)

    def _town(self, game, p, P, dark):
        land, style = game.land, p.looks
        if cybercity.is_one(p):
            return self._city(game, p, dark)
        far = float(np.linalg.norm(P[:3, 3]))
        self._berthed(game, p, P, far)
        for i, b in enumerate(land.layout(p).places):
            m = self.store.house(b.kind, style, b.seed)
            if m is None or "body" not in m.things:
                continue
            M = P @ place((b.at[0], 0.0, b.at[1]), yaw=b.yaw)
            self.outs.append((m.things["body"], M, {"macro": m.made.macro}))
            if "glass" in m.things:
                self.outs.append((m.things["glass"], M))
            near = float(np.linalg.norm(M[:3, 3])) < 45
            if near and "inside" in m.things and not (game.house and game.house[1] == i):
                self.outs.append((m.things["inside"], M))
            if dark > 0.15 and far < 900:
                for q, colour, reach in getattr(m.made, "lamps", ())[:3]:
                    self.lamps.append(((M @ np.array([*q, 1.0]))[:3], mul(colour, dark), reach))
            if far < 2500:
                for q, colour, blink in m.made.lights:
                    if not blink or (self.time * 0.8 + b.at[0]) % 1.0 < 0.2:
                        self.glow.dot((M @ np.array([*q, 1.0]))[:3], 0.35, mul(colour, 0.5))

    def _site(self, game, q, P, dark):
        land = game.land
        if q.kind == "homestead":
            for kind, seed, (x, z), yaw in q.buildings:
                m = self.store.house(kind, q.style, seed)
                if m is not None and "body" in m.things:
                    M = P @ place((x, 0.0, z), yaw=math.degrees(yaw) if abs(yaw) < 7 else yaw)
                    self.outs.append((m.things["body"], M, {"macro": m.made.macro}))
                    if "glass" in m.things:
                        self.outs.append((m.things["glass"], M))
            return
        if q.kind == "vein":
            return
        if q.kind == "cave":
            self._mouth(q, P)
            return
        m = self.store.afield(q.kind, q.style or "league" if q.kind != "front" else "league", q.seed % 4)
        if m is None:
            return
        n = land.slope(q.d, 6.0) if q.kind in ("wreck", "bones", "nest", "lost", "stone") else q.d
        T, eye, scale = self.on
        M = self.stand(mul(q.d, land.R + land.high(q.d)), (0.0, 1.0, 0.0), n)
        self.outs.append((m.things["body"], M))
        if q.kind == "camp":
            f = 0.8 + 0.2 * math.sin(self.time * 11) * math.sin(self.time * 7.3)
            self.glow.dot((M @ np.array([0, 0.5, 0, 1.0]))[:3], 1.3, mul((1.0, 0.45, 0.12), 0.6 * f))
            self.lamps.append(((M @ np.array([0, 1.0, 0, 1.0]))[:3], mul((1.0, 0.5, 0.2), 2.5 * f), 18.0))
            if random.random() < 0.2:
                self.dirt.one(add(q.p, land.up, 0.6), add(mul(land.up, 1.6), (random.uniform(-.4, .4), 0, 0)),
                              (1.0, 0.45, 0.1), 0.03, 1.6)
        if q.kind == "lost" and self.time % 1.6 < 0.3:
            self.glow.dot((M @ np.array([2.6, 2.4, -1.2, 1.0]))[:3], 3.0, (1.0, 0.3, 0.15))

    def _mouth(self, q, P):
        """A cave's way in; over diggings of your own, a pit with a lamp by it."""
        if q.owner:
            m = self.store.afield("lamp")
            if m is not None:
                M = P @ place((2.9, 0.0, 0.0))
                self.outs.append((m.things["body"], M))
                self.lamps.append(((M @ np.array([0, 2.7, 0, 1.0]))[:3], (2.0, 1.8, 1.4), 14.0))
            return
        m = self.store.afield("cave", "league", q.seed % 4)
        if m is not None:  # (it's come out of by the south, as outland.Delver.come_up has it)
            self.outs.append((m.things["body"], P))

    def hues(self, land):
        trees, small, pairs = GREEN.get(land.kind, GREEN["terran"])
        return trees, small, pairs[land.info["seed"] % len(pairs)]

    def _node(self, land, n, stand, far):
        trees, _, hues = self.hues(land)
        way = (math.sin(n.seed * 2.1), math.cos(n.seed * 3.3), math.sin(n.seed))
        if n.kind == "tree" or n.kind == "crystal":
            kind = "crystal" if n.kind == "crystal" else trees[n.seed % len(trees)] if trees else "crystal"
            pair = ((0.70, 0.45, 0.95), (0.4, 0.35, 0.5)) if n.kind == "crystal" else hues
            high = 2.2 if n.kind == "crystal" else {
                "tree": 7.5, "palm": 8.0, "cactus": 3.6, "shroom": 5.0, "bulb": 4.2, "tendril": 5.0, "crystal": 4.0
            }[kind]
            m = self.store.get(("plant", kind, n.seed % 5 + 1, pair, high, 1.0 if far < 60 else 0.5), 4.6)
            if m is not None and "body" in m.things:
                M = stand(n.p, way)
                M[:3, :3] *= 0.75 + 0.5 * (n.seed % 7) / 7
                self.outs.append((m.things["body"], M))
            return
        m = self.rock(n.seed, STONE.get(land.kind, (0.42, 0.39, 0.36)), VEIN.get(n.kind), far, n.size * 2)
        if m is not None and "body" in m.things:
            M = stand(add(n.p, unit(n.p), n.size * 0.12), way)
            M[:3, :3] *= max(0.8, n.size * 1.25)
            self.outs.append((m.things["body"], M))

    def _small(self, land, eye, up):
        """Grass, ferns and stones round you: the same ones each time."""
        _, small, hues = self.hues(land)
        if not small or self.detail < 0.4:
            return
        across, reach = 7.0, 30.0 if self.detail < 0.9 else 46.0
        f, a, b = land._face(tuple(up))
        n = int(land.R * math.pi / 2 / across)
        x, y = int((a + 1) / 2 * n), int((b + 1) / 2 * n)
        k = int(reach / across) + 1
        N, U, V = (np.array(q, float) for q in outland.L.FACES[f])
        if len(self.grown) > 1500 or self.dug != (land.key, len(land.dug())):
            self.dug = land.key, len(land.dug())
            self.grown.clear()
        made = 0
        for i in range(x - k, x + k + 1):
            for j in range(y - k, y + k + 1):
                key = land.key, f, i, j
                got = self.grown.get(key)
                if got is None:
                    if made > 12:
                        continue
                    made += 1
                    r = random.Random(f"{key}")
                    d = N + U * ((i + r.random()) * 2 / n - 1) + V * ((j + r.random()) * 2 / n - 1)
                    d = tuple(map(float, d / np.linalg.norm(d)))
                    h = land.high(d)
                    if h < land.sea + 1.0 or land.built(d) or (
                            land.delfs and land.gone(mul(d, land.R + h))) or r.random() < 0.25 or dot(land.slope(d), d) < 0.86:
                        got = self.grown[key] = ()
                    else:
                        got = self.grown[key] = (mul(d, land.R + h - 0.03), r.choice(small), r.randrange(1, 5),
                                                 r.uniform(0.6, 1.3), (r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)))
                if not got:
                    continue
                p, kind, seed, s, way = got
                far = float(np.linalg.norm(np.asarray(p) - eye))
                if far > reach:
                    continue
                m = self.store.get(("plant", kind, seed, hues, {"grass": 0.5, "fern": 0.7}.get(kind, 0.6), 0.5), 4.8)
                if m is not None and "body" in m.things:
                    M = self.stand(p, way)
                    M[:3, :3] *= s * min(1.0, (reach - far) / 8.0)
                    self.outs.append((m.things["body"], M))

    def _base(self, land, b, turn, eye, scale):
        x, y, z = land.axes(b)
        P = np.eye(4)
        P[:3, 0], P[:3, 1], P[:3, 2] = x, y, z
        P[:3, :3] = turn @ P[:3, :3]
        P[:3, 3] = turn @ (np.asarray(land.base_at(b), float) - eye)
        for q in b["pieces"]:
            self.piece(P, q)

    def piece(self, P, q, **more):
        m = self.store.afield(q["kind"], more.pop("style", "league"))
        if m is None:
            return
        M = P @ place((q["x"] * outland.GRID, q["y"] * outland.STOREY, q["z"] * outland.GRID), yaw=90.0 * q["r"])
        self.outs.append((m.things["body"], M, more) if more else (m.things["body"], M))
        if q["kind"] == "lamp" and not more:
            self.lamps.append(((M @ np.array([0, 2.7, 0, 1.0]))[:3], (2.0, 1.8, 1.4), 16.0))
        if q["kind"] == "beacon" and self.time % 1.4 < 0.4 and not more:
            self.glow.dot((M @ np.array([0, 4.05, 0, 1.0]))[:3], 1.4, (0.35, 0.7, 1.0))

    # ------------------------------------------------------------------ people and creatures
    def strides(self, who, clip, speed):
        """The moment of a clip that has somebody's feet where they've got to. (By the clock alone, each change of pace
        would put them somewhere else in their stride: the more so, the longer it's been running.)"""
        if clip not in ("walk", "run") or not speed:
            self.gone.pop(who, None)
            return self.time
        way, speed = math.copysign(1.0, speed), abs(speed)  # (less than nothing: backwards)
        run = 1.0 if clip == "run" else min(1.0, max(0.0, (speed - 1.8) / 2.6))
        long = 0.75 + 0.42 * min(speed, 1.8) + 0.55 * run  # (as the clip has it: hifi.people)
        when, n = self.gone.get(who, (self.time, 0.0))
        n += min(0.2, max(0.0, self.time - when)) * speed / long * way
        self.gone[who] = self.time, n
        return n * long / speed

    def person(self, who, M, clip, t, far, speed=None, look=(0.0, 0.0), tool=None, phase=0.0, burn=None, mine=False,
               them=None):
        """them: a friend's presence.Seen, if they're in a headset."""
        kind = people.made(who["people"], who.get("make", ""))
        m = self.store.person(kind, who["role"], who.get("seed", 1), 1.0 if mine else self.much(1.8, far))
        if m is None or "body" not in m.things:
            return None
        if them is not None and them.here and clip in ("idle", "walk", "run", "aim", "talk"):
            pose = presence.person(m.made, "idle" if clip == "aim" else clip, t, them, speed)
            M = M @ turn_y(math.radians(them.facing), (0.0, 0.0, 0.0))
        else:
            pose = m.made.pose(clip, t, speed=speed, look=look, phase=phase)
        row = m.things["body"], M, pose
        self.outs.append(row + ({"burn": burn}, ) if burn else row)
        if tool and far < 60:
            h = self.store.get(("tool", tool, who.get("style", "league")), 4.0)
            if h is not None and "body" in h.things:
                self.outs.append((h.things["body"], M @ np.asarray(m.made.hand(pose, "r"), float)))
        return m, pose

    def _style(self, who):
        """How a friend's ship is built and painted."""
        return str(who.look.get("style", "league")), int(who.look.get("paint", 1))

    def _stood(self, who):
        """How high a friend's ship's middle is over what it stands on."""
        m = self.store.ship(who.kind, *self._style(who), 1.0)
        foot = getattr(getattr(m, "made", None), "foot", None)
        return -float(foot) + 0.02 if foot else spec_of(who.kind)["long"] * 0.13 + 0.8

    def _ship_stands(self, land, way, who, sunk, stand, eye):
        """A friend's ship, on the ground (sunk: under water)."""
        p = mul(way, land.R + max(land.high(way), 0.0 if land.sea and not sunk else -1e9) + self._stood(who))
        far = float(np.linalg.norm(np.asarray(p) - eye))
        if far < spec_of(who.kind)["long"] * 60:
            self.ship_at(who.kind, *self._style(who), stand(p), far, 0.0, gear=True, glow=False)

    def _ships_in(self, game, p):
        """Friends' ships in the harbour you're docked at."""
        sc, mine = game.sc, game.mates.me
        shape = sc.shape_of(p)
        taken = {game._berth(p, mine)} if not sc.alongside(p) else set()
        for seat, who in game.mates.berthed(p):
            long = spec_of(who.kind)["long"]
            if shape["bay"] is None:
                at = sc.quay(p, seat, long)
            elif spec_of(who.kind)["size"] in "SM":
                n = game._berth(p, seat)
                if n in taken:  # (there's no more room to show it)
                    continue
                taken.add(n)
                x, y, z, _ = shape["pads"][n]
                at = x, y + self._stood(who), z
            else:
                side, on = game._quay(seat)
                at = side * (shape["arms"] + long * (0.3 + on) + 60.0), 0.0, shape["mouth"] * 0.4
            q = sub(sc.rel(sc.spot(p, at)), self.E)
            self.ship_at(who.kind, *self._style(who), matrix(sc.turned(p), q), size(q), 0.0, gear=True, glow=False)

    def _mob(self, game, land, m, stand, eye):
        far = float(np.linalg.norm(np.asarray(m.p) - eye))
        if m.kind == "mech":
            self._mech_mob(land, m, stand, eye, far)
            return
        if far > (450 if m.size > 2.5 else 260):
            return
        up = unit(m.p)
        M = stand(add(m.p, up, m.lift), m.way)
        burn = (1.0, 0.9, 0.7, 0.8) if self.quiet.get(("mob", m.id), 0) > self.time else None
        if m.kind == "beast":
            q = self.store.beast(m.species, m.size, self.much(m.size * 1.4, far))
            if q is None or "body" not in q.things:
                return
            pose = q.made.pose(m.clip, m.down if m.clip == "down" else self.time + m.seed, speed=m.speed or None)
            row = q.things["body"], M, pose
            self.outs.append(row + ({"burn": burn}, ) if burn else row)
            return
        look = dict(m.look, seed=m.look.get("seed", m.seed) if m.friend else m.seed)
        if m.friend and "people" not in look:  # (they haven't said yet)
            return
        if m.friend and m.look["what"]:  # (a friend, on a skiff or on a beast's back)
            what = m.look["what"]
            q = self.store.afield("skiff") if what == "skiff" else None
            if q is not None:
                S = stand(add(m.p, up, 0.25), m.way)
                self.outs.append((q.things["body"], S))
                self.glow.dot((S @ np.array([0, 0.2, 0, 1.0]))[:3], 0.9, (0.15, 0.3, 0.45))
                M = S @ place((0, 0.18, -0.2))
            self.person(look, M, "sit", self.time, far)
            return
        if m.kind == "warden":
            M[:3, :3] *= 1.15
        clip = "down" if m.mode == "down" else m.clip
        t = self.strides(m.id, clip, m.speed) if m.friend else self.time + m.seed
        self.person(look, M, clip, m.down if clip == "down" else t, far, m.speed or None,
                    tool="rifle" if m.kind in ("raider", "warden", "wolf") or m.friend or m.kind in (
                        "ganger", "police") and m.mode in ("fight", "down") else None, burn=burn,
                    them=game.mates.seen.get(m.id - convoy.FRIEND) if m.friend and game.mates is not None else None)

    def _you(self, game, land, stand):
        """Yourself, or what's in your hands."""
        if land.mech is not None:
            self._your_mech(game, land)
            return
        you = game.looks()
        if land.mount is not None:
            b = land.mount
            if game.view != "eyes":
                self.person(you, stand(add(land.p, land.up, b.size * 0.80 - 0.45), land.ahead), "sit", self.time, 1.0,
                            mine=True)
            return
        if land.riding:
            m = self.store.afield("skiff")
            M = stand(add(land.p, land.up, 0.25), land.ahead)
            if m is not None:
                self.outs.append((m.things["body"], M))
                self.glow.dot((M @ np.array([0, 0.2, 0, 1.0]))[:3], 0.9, (0.15, 0.3, 0.45))
            if game.view != "eyes":
                self.person(you, M @ place((0, 0.18, -0.2)), "sit", self.time, 1.0, mine=True)
            return
        tool = game.in_hand()
        if game.view != "eyes":
            clip = game.clip()
            M = stand(land.p, land.ahead)
            got = self.person(you, M, clip, self.strides("you", clip, land.speed), 1.0, land.speed or None,
                              (0.0, land.pitch) if clip in ("aim", "dig", "idle") else (0.0, 0.0), tool, mine=True)
            game.bag.shown(got, M)
            if land.jetting:
                p = sub(add(land.p, land.up, 1.0), mul(land.ahead, 0.3))
                for _ in range(2):
                    self.dirt.one(p,
                                  add(mul(land.up, -9.0), (random.gauss(0, 1), random.gauss(0, 1), random.gauss(0, 1))),
                                  (0.5, 0.7, 1.0), 0.12, 0.3, 0.3)
            return
        clip = game.clip()
        self.held(game, tool, stand(land.p, land.ahead),
                  clip if clip in ("walk", "run", "fly", "fall", "dig") else "idle",
                  land.speed or None, land.pitch, high=size(sub(land.eye(), land.p)))

    def held(self, game, tool, M, clip, speed, pitch, high=1.66):
        """Yourself and what you hold, seen from your own eyes: all of you but your head. M: where you stand."""
        self.stands = M, self.time                       # (for friends: where your hands are from there)
        if game.view != "eyes":
            return
        if (rows := game.helm.body(self, tool, "sit" if game.seat else clip, speed, None if game.seat else high)):
            self.outs.extend(rows)
            return
        gun = self._gun_at(game, tool) if tool else None
        if not tool and (got := game.bag.grip(self.look.view)) is not None:
            gun, tool = got[:2]
        who = game.looks()
        m = self.store.person(who["people"], who["role"], who.get("seed", 1), 1.0)
        if m is None or "body" not in m.things:
            return
        w = m.made
        pose = w.pose(clip, self.strides("you", clip, speed), speed=speed)
        k = high / w.eye[1]  # (your eyes are where the picture's are)
        low = posture.sink(game.gl)
        if low > 0.01:  # (a crouch by key: knees bend, and what they can't do is under the ground)
            was = pose[0, 1, 3]
            presence.crouch(w, pose, low / k)
            M = M @ place((0.0, (was - pose[0, 1, 3]) * k - low, 0.0))
        cast = pose.copy()
        M = M @ place((0.0, 0.0, -0.09))
        M[:3, :3] = M[:3, :3] * k
        w.within(pose, pitch)
        if gun is not None:
            G = np.linalg.inv(M) @ gun
            G[:3, :3] *= k
            two = tool in ("rifle", "cutter")
            w.reach(pose, "r", G)
            if two or tool == "pistol":
                at = (0.0, -0.045, 0.27) if tool == "rifle" else (0.0, -0.05, 0.16) if two else (0.035, -0.045, 0.02)
                w.reach(pose, "l", G @ place(at, yaw=-35.0) @ place(roll=-100.0))
        self.outs.append((m.things["body"], M, pose, {"cast": cast}))

    def _gun_at(self, game, tool):
        """Where what you hold is, a bit under your eyes; it's put in the picture."""
        h = self.store.get(("tool", tool, "league"), 2.0)
        if h is None or "body" not in h.things:
            return None
        k, t = game.bob, self.time
        R = self.look.view[:3, :3].T
        V = np.eye(4)
        V[:3, 0], V[:3, 1], V[:3, 2] = -R[:, 0], R[:, 1], -R[:, 2]
        x, y, z = (-0.23, -0.25, 0.52) if tool in ("rifle", "scatter", "lance") else (-0.22, -0.23, 0.55)
        M = V @ place(
            (x + 0.012 * k * math.sin(t * 9), y + 0.012 * k * abs(math.cos(t * 9)) - 0.0, z - game.kick * 0.1), yaw=2.0,
            pitch=-game.kick * 8)
        self.outs.append((h.things["body"], M))
        return M

    # ------------------------------------------------------------------ indoors
    def _inside(self, game):
        """The rooms you're in: (their matrix, what to draw, the Interior), or what the pilot sits in (None for it)."""
        if game.reins.on is not None:
            return game.reins.cab(self)
        if game.mode == "foot":
            return self._mech_cab(game)
        if game.mode == "fly" and not in_a_room(game.u.ship):
            c, M = game.u.ship, game.ship_matrix(self.E)
            m = self.store.ship(c.kind, c.style, c.paint, 1.0)
            out = [(m.things[k], M) for k in ("tub", "levers") if k in m.things and (k == "tub" or not game.helm.fly)] \
                if m is not None else []
            return (M, out, None) if m is not None and M is not None and "tub" in m.things else None
        got = game.deck_model(self.store)
        if got is None:
            return None
        m, B = got
        inn, out = m.interior, []
        if "inside" in m.things:
            out.append((m.things["inside"], B))
        keep, self.outs = self.outs, out
        self._flag_rooms(game, m, B)
        if game.mode == "fly":
            self.outs = keep
            return B, out, inn
        out.extend(game.stuff.draw(m, B))
        self.dimmed = game.stuff.lit
        out.extend((t, B @ m_) for t, m_ in game.kit.flying(self))
        eye = np.linalg.inv(B)[:3, 3]
        for i, f in enumerate(game.deck.folk):
            far = math.hypot(f.at[0] - eye[0], f.at[1] - eye[2])
            if far > 90 or far < 0.45:  # (nor whoever you're looking out of)
                continue
            look = (0.0, 0.0)
            if far < 5 and f.clip in ("idle", "talk", "sit"):
                a = math.remainder(math.atan2(eye[0] - f.at[0], eye[2] - f.at[1]) - f.yaw, 2 * math.pi)
                look = (max(-1.1, min(1.1, a)), 0.0)
            clip = "talk" if game.talking is f else f.clip
            t, tool = self.time + i * 1.7, None
            if game.mode == "raid":
                tool = None if f.given or f.down >= 0 else "rifle"
                t = f.down if f.down >= 0 else self.time + f.id * 1.7
            who = dict(people=f.people, role=f.role, seed=f.seed, make=f.make)
            self.person(who, B @ turn_y(f.yaw, (f.at[0], f.y, f.at[1])), clip, t, far, f.speed or None, look, tool)
        self._arc_home(game, B, eye)
        if game.house:
            self._city_home(game, B)
        for seat, look, at, yaw, clip, speed, them in game.mates.figures() if game.mates is not None else ():
            far = math.dist(at, eye)
            if far > 0.45:
                self.person(look, B @ turn_y(yaw, at), clip, self.strides(seat, clip, speed), far, speed or None,
                            them=them)
        d = game.deck
        if game.view != "eyes":
            clip = "run" if d.speed > 3.5 else "walk" if d.speed > 0.4 else "idle"
            tool = game.in_hand() if game.mode == "raid" else None
            if clip == "idle" and (tool or game.bag.out is not None and game.mode == "raid"):
                clip = "aim"
            M = B @ turn_y(d.yaw, (d.at[0], d.y, d.at[1]))
            got = self.person(game.looks(), M, clip, self.strides("you", clip, d.speed), 1.0, d.speed or None,
                              (0.0, d.pitch) if clip == "aim" else (0.0, 0.0), tool, mine=True)
            game.bag.shown(got, M)
        else:
            clip = "run" if d.speed > 3.5 else "walk" if d.speed > 0.4 else "idle"
            self.held(game, game.in_hand() if game.mode == "raid" else None, B @ turn_y(d.yaw, (d.at[0], d.y, d.at[1])),
                      clip, d.speed or None, d.pitch)
        self.sharp.dots = []
        for a, b, c, t in game.tracers if game.mode == "raid" else ():
            p, q = ((B @ np.array([*v, 1.0]))[:3] for v in (a, b))
            k = t / 0.14
            self.sharp.streak(p, q, 0.035, mul(c, 1.6 * k))
            self.sharp.streak(p, q, 0.010, (1.6 * k, ) * 3)
            self.sharp.dot(q, 0.16, mul(c, 1.8 * k))
            self.sharp.dot(p, 0.05, mul(c, 1.0 * k))
        for q in getattr(game.deck, "incoming", ()) if game.mode == "raid" else ():
            p, v = (B @ np.array([*q.p, 1.0]))[:3], B[:3, :3] @ np.array(q.vel) * 0.03
            c = (0.45, 0.9, 1.0) if q.back else (1.0, 0.42, 0.18)
            self.sharp.streak(p - v, p, 0.045, mul(c, 1.7))
            self.sharp.streak(p - v, p, 0.014, (1.7, ) * 3)
            self.sharp.dot(p, 0.14, mul(c, 1.5))
        self.outs = keep
        return B, out, inn

    def _within(self, look, ins, a, b, game):
        self.glow.draw(look, a, b)
        if ins is None:
            return
        B, out, inn = ins
        v = self.view
        n = v.counted
        self.stood = B
        if inn is None or self.over:  # (nothing outside comes through a ship's walls)
            self._take(look, a, b)
            g.glDepthMask(True)
            g.glClear(g.GL_DEPTH_BUFFER_BIT)
        if inn is None:
            v.draw(out, a, b)
            return
        lamps, dim = self.dimmed(inn.lamps)
        v.begin(look, sky=mul(inn.sky, dim), ground=mul(inn.ground, dim), outside=0.0)
        v.counted = n
        v.lamps([((B @ np.array([*q, 1.0]))[:3], c, r) for q, c, r in lamps])
        v.draw(out, a, b)
        if game.mode == "deck" and game.deck is game.way_deck and a < 100.0:  # (the portal to the hub)
            game.way.draw((look.view, look.projection(a, b)), look, 0.5 * dim, turn=B, first=game.view == "eyes")
        if game.mode == "raid" and a < 1.0:
            game.bag.draw(look, a, b, 0.7 * dim)
        self.sharp.draw(look, a, b)

    # ------------------------------------------------------------------ the weather
    def _weather(self, land, turn, up, high):
        kind, hard = land.weather()
        if hard <= 0.02 or high > 400 or self.game.roofed > 0.3:
            return
        n = int(260 * hard * self.detail)
        fall, wind, colour, r, long = {
            "rain": (16.0, 3.0, (0.16, 0.18, 0.22), 0.012, 0.045), "snow": (1.6, 5.0, (0.5, 0.5, 0.55), 0.03, 0.0),
            "dust": (0.4, 16.0, (0.22, 0.16, 0.09), 0.10, 0.05), "ash": (1.0, 4.0, (0.4, 0.16, 0.06), 0.03, 0.0),
            "acid": (12.0, 4.0, (0.16, 0.24, 0.06), 0.014, 0.05), "glitter": (0.8, 6.0, (0.5, 0.35, 0.7), 0.03, 0.0)
        }[kind]
        e = np.asarray(unit((up[2], 0.0, -up[0]), (1.0, 0.0, 0.0)))
        s = np.cross(up, e)
        v = e * wind - up * fall
        q = self.dust[np.arange(n) % len(self.dust)] * (1.0 + 0.37 * (np.arange(n) // len(self.dust)))[:, None]
        t = self.time
        local = np.mod(q * 14.0 + np.array([wind * t, -fall * t, 0.7 * t]) + 14.0, 28.0) - 14.0
        p = local[:, :1] * e + local[:, 1:2] * up + local[:, 2:] * s
        out = np.zeros((n, 10))
        out[:, :3], out[:, 3:6], out[:, 6:9], out[:, 9] = p @ turn.T, (v * long / 2) @ turn.T, colour, r
        self.glow.many(out)

    def close(self):
        self._no_walls()
        for v in self.lands.values():
            v.close()
        self.lands = {}
