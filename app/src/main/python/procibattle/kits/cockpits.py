"""Cockpits ("cockpit/..."): the inside of a car, a truck, an aircraft, a boat, a train, a mech or a
spacecraft, seen from the driver's seat. Atlas layout "cockpit" (cockpittex.py).

Space: +z ahead, +y up, +x to the driver's left, the floor at y = 0 and the driver's eyes at meta["eye"]
(socket "eye"). Put the eye at the camera, turned as the vehicle is, and draw it after the world with the
depth cleared and a near plane of meta["near"], so it never cuts into anything; leave out the vehicle's own
outside. Windows are openings: there is no glass in them. meta["look"] is how far down (radians, negative) the
driver looks to have the instruments in view, meta["fov"] the vertical field of view it was framed for and
meta["eye_height"] how high the eyes of someone driving the real thing are above the road, the water or the
aircraft's wheels.

What moves is one table, meta["drives"]: which value moves which part, how and how far. Pass the values you have:

    m = registry.build("cockpit/car", "gt", paint="car_blue")
    joints = cockpits.state(m, steer=0.3, speed=41.0, rpm=0.7, fuel=0.4)   # {part: radians or metres}
    asm.pose(m, joints)                      # or a renderer's own way of moving parts (meta["joints"])

Values (all optional; what a cockpit has is in cockpits.values(m)):
    steer, roll_stick, pitch_stick, pedals    -1..1, right, right, nose up and right are positive
    strafe, walk                              -1..1, right and ahead: a mech's left stick
    shift_stick                               -1..1, a flight wheel moved sideways: right is positive
    throttle, brake, clutch, collective       0..1 (throttle -1..1 in boats)
    gear                                      -1, 0, 1, 2... (the lever leans)
    speed, altitude, climb, depth             m/s, m, m/s, m (each dial's end is in cockpits.scales(m))
    rpm, fuel, temp, pressure, power, heat, hull, shield, ammo      0..1
    heading, pitch, roll                      radians: turned right from north, nose up, right side down
    spin                                      radians: a propeller, a rotor
    wipers                                    0..1 across the glass
    warn, low_fuel, gear_down, lock, brake_on, left, right          0 or 1: lamps

meta["grips"] says where hands take hold of what (a headset's player drives with their own):
    {"kind": "wheel", "part", "values": ["steer"], "r": how far its rim is from its middle, "turn": radians each way}
    {"kind": "yoke", "part", "values": ["roll_stick", "pitch_stick"], "at": [the hands' places], "turn", "slide"}
    {"kind": "stick", "part", "values": [aside, ahead or back], "at": [the handle's place], "long", "lean"}
    {"kind": "lever", "part", "values": [its value], "at": [the knob's place], "bar": whether it lies across}
Places are in the part's own space; build with hands="none" to leave the painted ones out.

meta["screens"] gives each display's part and corners (top left, top right, bottom right, bottom left as the
driver sees them, in the part's own space), for a game that draws its own picture there.

- cockpit/car: sedan, sports, classic, offroad, gt, stock, rally, formula, kart
- cockpit/truck: lorry, bus, digger, tank
- cockpit/aircraft: light (high wing), tourer (low wing), biplane, fighter, glider, airliner, helicopter, airship
- cockpit/boat: speedboat, trawler, yacht, galleon, submarine
- cockpit/train: steam, diesel, metro
- cockpit/mech: combat, loader, suit (inside a helmet), titan
- cockpit/spacecraft: starfighter, shuttle, freighter
- cockpit/seat and cockpit/control: the seats and the controls by themselves, to build others with

Parameters: paint (what shows of the outside; "auto" is the usual one with seed 0 and changes with the
seed), hands (gloves or skin on the controls, or none). suits(model) names the cockpit that goes with a
vehicle from the other kits. Makes, badges and liveries: none, all invented.
"""

import math
import random

from .. import assembly as asm
from .. import shapes as S
from ..mesh import Mesh, Model, box, compose, cylinder, extrude, hexa, loft, ring, rot_x, rot_y, rot_z, sphere
from ..mesh import translate
from ..registry import Param, register
from .viewmodels import WRIST, _fist

LAYOUT = "cockpit"
PI = math.pi
SWEEP = 2.36                 # a dial's scale either side of the top, as cockpittex paints it
PAINTS = ["car_red", "car_blue", "car_white", "car_black", "car_yellow", "car_silver", "car_green", "car_orange",
          "car_cream", "car_maroon", "matte_olive", "race_red", "race_blue", "race_green", "race_orange",
          "race_purple", "race_silver", "air_white", "air_skin", "doped_fabric", "hull_white", "hull_navy",
          "hull_plate", "hull_plate_dark", "titan_hull", "mech_white", "mech_grey", "mech_olive", "mech_sand",
          "mech_navy", "mech_red", "mech_orange", "mech_black", "mech_camo", "mech_snow", "loco_green", "loco_red",
          "loco_black", "loco_blue", "loco_maroon", "diesel_yellow", "diesel_blue", "diesel_red", "electric_white",
          "dump_yellow"]
CAR_PAINTS = ["car_red", "car_blue", "car_white", "car_black", "car_silver", "car_green", "car_orange", "car_cream",
              "car_maroon", "car_yellow"]
RACE_PAINTS = [p for p in PAINTS if p.startswith("race_")]
FIELD_PAINTS = ["matte_olive", "car_green", "car_cream", "car_orange", "mech_sand"]
PLANE_PAINTS = ["air_white", "car_red", "car_blue", "car_yellow", "car_silver", "car_cream"]
BOAT_PAINTS = ["hull_white", "hull_navy", "car_red", "car_green", "car_cream"]
MECH_PAINTS = [p for p in PAINTS if p.startswith("mech_")]
HANDS = ["auto", "none", "glove_black", "glove_tan", "glove_white", "skin_light", "skin_tan", "skin_brown",
         "skin_deep"]
KMH, KNOT = 1 / 3.6, 0.5144


# --------------------------------------------------------------------------- the builder

def _beam(a, b, w, h, mat):
    """A straight bar from a to b, w wide and h deep."""
    return S.sweep([a, b], S.rect(w, h), mat)


def _rail(path, r, mat, sides=6, closed=False):
    """A round bar along a path."""
    return S.sweep(path, S.circle(r, sides), mat, closed=closed)


def _slab(pts, t, mats):
    """A plate t thick on the quad pts (in order round it), going the way its normal points."""
    a, b, d = pts[0], pts[1], pts[3]
    u, v = [b[i] - a[i] for i in range(3)], [d[i] - a[i] for i in range(3)]
    n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    k = t / math.sqrt(sum(c * c for c in n))
    return hexa([tuple(p) for p in pts] + [tuple(p[i] + n[i] * k for i in range(3)) for p in pts], mats)


def _circle3(r, n=24, z=0.0, a0=0.0, a1=2 * PI, closed=True):
    k = n if closed else n + 1
    return [(r * math.cos(a0 + (a1 - a0) * i / n), r * math.sin(a0 + (a1 - a0) * i / n), z) for i in range(k)]


def _paint(paint, default, seed, others=()):
    """The paint asked for; for "auto" the cockpit's own with seed 0, one of the others with another seed."""
    if paint != "auto":
        return paint
    return random.Random(f"cockpit-paint-{seed}").choice(others) if seed and others else default


class Panel:
    """A flat board of instruments: (u, v) on it are right and up as the driver sees them, from its middle."""

    def __init__(self, cab, name, mesh):
        self.cab, self.name, self.mesh = cab, name, mesh

    def at(self, u, v, out=0.0):
        """The point (u, v), standing `out` towards the driver."""
        return (-u, v, -out)

    def picture(self, u, v, w, h, mat, out=0.0025, mesh=None):
        """A tile on the board, facing the driver."""
        m = self.mesh if mesh is None else mesh
        pts = [self.at(u - w / 2, v + h / 2, out), self.at(u + w / 2, v + h / 2, out),
               self.at(u + w / 2, v - h / 2, out), self.at(u - w / 2, v - h / 2, out)]
        c = self.at(u, v, out - 1.0)
        m.poly(pts, mat, outward=c, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
        return pts

    def block(self, u, v, w, h, d, mat, out=0.0):
        """A box standing d out of the board."""
        self.mesh.merge(box(w, h, d, mat, center=self.at(u, v, out + d / 2)))

    def disc(self, u, v, r, mat, out=0.0025, sides=20, mesh=None):
        m = self.mesh if mesh is None else mesh
        pts, uvs = [], []
        for i in range(sides):
            a = 2 * PI * i / sides
            pts.append(self.at(u + r * math.cos(a), v + r * math.sin(a), out))
            uvs.append((0.5 + 0.5 * math.cos(a), 0.5 - 0.5 * math.sin(a)))
        m.poly(pts, mat, outward=self.at(u, v, out - 1.0), uvs=uvs)

    def bezel(self, u, v, r, mat, wide=0.12, d=0.012, sides=20):
        x, y, _ = self.at(u, v)
        self.mesh.merge(S.plate(S.circle(r * (1 + wide), sides), d, mat, holes=[S.circle(r * 0.985, sides)],
                                center_z=0.0).transformed(translate(x, y, -d / 2)))

    # -- instruments
    def dial(self, value, u, v, r, face="dial_dark", top=1.0, bezel="chrome", hand="lamp_red", low=0.0, turns=None,
             centre=False, name=None):
        """A dial for a value from low to top. turns: a hand that goes round once every `turns` instead;
        centre: zero at the top, going both ways."""
        cab = self.cab
        self.disc(u, v, r, face)
        self.bezel(u, v, r, bezel)
        k = name or value
        needle = cab.part(f"needle_{k}", self.at(u, v, 0.006),
                          (0.0, 0.0, 0.0 if turns or centre else -SWEEP), self.name)
        long_ = 0.8 if not (turns and name) else 0.52
        w = r * (0.05 if long_ > 0.6 else 0.085)
        needle.merge(hexa([(-w, -r * 0.18, -0.002), (w, -r * 0.18, -0.002), (w, -r * 0.18, 0.001),
                           (-w, -r * 0.18, 0.001),
                           (-w * 0.3, r * long_, -0.002), (w * 0.3, r * long_, -0.002), (w * 0.3, r * long_, 0.001),
                           (-w * 0.3, r * long_, 0.001)], hand))
        needle.merge(cylinder(r * 0.1, r * 0.1, 0.004, "gunmetal", 8, "z", (0.0, 0.0, -0.003)))
        if turns:
            cab.drive(value, f"needle_{k}", "z", (0.0, turns), (0.0, 2 * PI), wrap=True)
        elif centre:
            cab.drive(value, f"needle_{k}", "z", (-top, top), (-SWEEP, SWEEP))
        else:
            cab.drive(value, f"needle_{k}", "z", (low, top), (0.0, 2 * SWEEP))

    def horizon(self, u, v, r, bezel="gunmetal"):
        """An artificial horizon: a ball behind a round window that rolls and pitches, and a fixed mark."""
        cab, R = self.cab, r * 1.5
        cab.part("horizon_roll", self.at(u, v, -0.75 * R), parent=self.name)
        ball = cab.part("horizon_ball", parent="horizon_roll")
        ball.merge(sphere(R, "horizon_sky", 4, 14, hemisphere=True))
        ball.merge(sphere(R, "horizon_ground", 4, 14, hemisphere=True), rot_x(PI))
        ball.merge(cylinder(R * 1.004, R * 1.004, R * 0.03, "white_paint", 14, "y"))
        self.bezel(u, v, r, bezel, 0.16, 0.4 * r)
        for s in (-1, 1):
            self.block(u + s * r * 0.55, v, r * 0.5, r * 0.07, 0.003, "lamp_amber", 0.4 * r)
        self.block(u, v, r * 0.1, r * 0.1, 0.003, "lamp_amber", 0.4 * r)
        cab.drive("roll", "horizon_roll", "z", (-PI, PI), (PI, -PI))
        cab.drive("pitch", "horizon_ball", "x", (-1.3, 1.3), (1.3, -1.3))

    def compass(self, u, v, r, bezel="gunmetal"):
        """A compass card that turns under a mark at the top."""
        name = "compass_card" if "compass_card" not in self.cab.m.parts else "compass_card_2"
        card = self.cab.part(name, self.at(u, v, 0.003), parent=self.name)
        self.disc(0.0, 0.0, r, "compass_card", 0.0, mesh=card)
        self.bezel(u, v, r, bezel)
        self.block(u, v + r * 0.98, r * 0.09, r * 0.2, 0.004, "lamp_amber", 0.012)
        self.cab.drive("heading", name, "z", (0.0, 2 * PI), (0.0, -2 * PI), wrap=True)

    def screen(self, name, u, v, w, h, mat, frame="gunmetal", rim=0.012):
        """A display in a frame. Its picture is a part of its own (screen_<name>), so a game can swap it."""
        self.block(u, v, w + 2 * rim, h + 2 * rim, 0.01, frame)
        part = self.cab.part(f"screen_{name}", parent=self.name)
        pts = self.picture(u, v, w, h, mat, 0.0125, mesh=part)
        self.cab.m.meta["screens"][name] = {"part": f"screen_{name}", "shows": mat, "size": [round(w, 4), round(h, 4)],
                                            "corners": [[round(c, 4) for c in p] for p in pts]}

    def lamp(self, value, u, v, r=0.008, colour="red", at=0.5, name=None, square=None):
        """A warning lamp: a dark lens, and a lit one that comes out of the board in front of it."""
        off, on = f"lens_{colour}", f"lamp_{colour}"
        part = self.cab.part(f"lamp_{name or value}", self.at(u, v, -0.004), parent=self.name)
        if square:
            self.picture(u, v, *square, off, 0.003)
            part.merge(box(*square, 0.004, on))
        else:
            self.disc(u, v, r, off, 0.003, 8)
            part.merge(cylinder(r, r, 0.004, on, 8, "z"))
        self.cab.drive(value, f"lamp_{name or value}", "z", (at - 1e-3, at), (0.0, -0.007), kind="slide")

    def bar(self, value, u, v, w, h, count=8, colours=("green", "green", "amber", "red"), up=False):
        """A row (or a column) of lamps that light one after another as a value goes from 0 to 1."""
        for i in range(count):
            f = (i + 0.5) / count
            c = colours[min(int(f * len(colours)), len(colours) - 1)]
            du, dv = (0.0, (f - 0.5) * h) if up else ((f - 0.5) * w, 0.0)
            size = (w, h / count * 0.7) if up else (w / count * 0.7, h)
            self.lamp(value, u + du, v + dv, colour=c, at=(i + 0.6) / count, name=f"{value}_{i + 1:02d}", square=size)

    def knob(self, u, v, r=0.014, mat="dash_black", d=0.018):
        x, y, _ = self.at(u, v)
        self.mesh.merge(cylinder(r, r * 0.88, d, mat, 10, "z", (x, y, -d / 2)))
        self.block(u, v + r * 0.4, r * 0.16, r * 0.8, 0.0015, "white_paint", d)

    def vent(self, u, v, w=0.1, h=0.06):
        self.block(u, v, w, h, 0.008, "dash_black")
        self.picture(u, v, w * 0.94, h * 0.9, "dash_vent", 0.0095)

    def toggles(self, u, v, w, count=5, mat="chrome"):
        """Real toggle switches, standing out."""
        for i in range(count):
            x = u + ((i + 0.5) / count - 0.5) * w
            self.mesh.merge(cylinder(0.006, 0.006, 0.006, "gunmetal", 6, "z", self.at(x, v, 0.003)))
            tip = self.at(x, v + (0.012 if i % 3 else -0.012), 0.022)
            self.mesh.merge(_rail([self.at(x, v, 0.004), tip], 0.0028, mat, 5))


class Cab:
    """A cockpit being built: parts by name, and what moves them."""

    def __init__(self, family, variant, seed, eye, height, paint, hands, look=-0.13, fov=70.0, near=0.04):
        self.eye, self.paint, self.hands = eye, paint, hands
        self.m = Model(f"cockpit_{family}_{variant}_{seed}", {
            "atlas": LAYOUT, "kind": "cockpit", "family": family, "variant": variant, "paint": paint, "hands": hands,
            "eye": [round(float(c), 4) for c in eye], "eye_height": height, "look": look, "fov": fov, "near": near,
            "drives": [], "joints": [], "screens": {}, "grips": [], "retile_budget": 2500})
        self.shell = self.part("shell", parent=None)
        asm.add_socket(self.m, "eye", eye, (0.0, 0.0, 1.0), part="shell")

    def part(self, name, offset=(0.0, 0.0, 0.0), rot=(0.0, 0.0, 0.0), parent="shell"):
        return self.m.add(name, Mesh(), offset, rot, parent).mesh

    def drive(self, value, part, axis, ins, outs, wrap=False, kind="rotate"):
        self.m.meta["drives"].append({"value": value, "part": part, "axis": axis, "type": kind,
                                      "in": [round(float(c), 5) for c in ins],
                                      "out": [round(float(c), 5) for c in outs],
                                      "wrap": wrap})
        self.m.meta["joints"].append({"part": part, "axis": axis, "type": kind,
                                      "range": sorted(round(float(c), 5) for c in outs)})

    def grip(self, kind, part, values, at=(), **more):
        self.m.meta["grips"].append({"kind": kind, "part": part, "values": list(values),
                                     "at": [[round(float(c), 4) for c in p] for p in at], **more})

    def panel(self, name, centre, w, h, mat="dash_black", tilt=0.0, yaw=0.0, depth=0.03, parent="shell", bevel=0.0):
        """A board facing the driver, leaning back by tilt and turned by yaw (positive: to face their right)."""
        mesh = self.part(name, centre, (tilt, yaw, 0.0), parent)
        if w:
            b = S.bevel_box(w, h, depth, bevel, mat) if bevel else box(w, h, depth, mat)
            mesh.merge(b, translate(0.0, 0.0, depth / 2))
        return Panel(self, name, mesh)

    # -- hands
    def hand(self, part, at, side, turn=None, elbow=None, steady=None):
        """A gloved fist round a bar that stands up through `at` in the part (side 1: the left hand), and its
        forearm. steady: (value, angle at 1) of a part that turns about its z, so the forearm stays down
        while the fist goes round with it."""
        if self.hands == "none":
            return
        mesh = self.m.parts[part].mesh
        place = compose(translate(*at), turn) if turn is not None else translate(*at)
        mesh.merge(_fist(self.hands, -side), place)
        w = [sum(place[i][j] * WRIST[j] for j in range(3)) + place[i][3] for i in range(3)]
        d = elbow or (0.34 * side, -0.62, -0.72)
        n = math.sqrt(sum(c * c for c in d))
        if steady:
            value, angle = steady
            name = f"arm_{part}_{'l' if side > 0 else 'r'}"
            mesh = self.part(name, w, parent=part)
            self.drive(value, name, "z", (-1.0, 1.0), (angle * 0.85, -angle * 0.85))
            w = (0.0, 0.0, 0.0)
        go = lambda k: tuple(w[i] + d[i] / n * k for i in range(3))  # noqa: E731
        mesh.merge(S.sweep([go(-0.012), go(0.085)], S.circle(0.031, 8), self.hands))
        mesh.merge(S.sweep([go(0.07), go(0.1), go(0.4)], S.circle(0.041, 8), self.sleeve))

    sleeve = "cloth_navy"

    # -- controls
    def wheel(self, kind, centre, tilt, r, turn=1.7, column=0.35, rim="dash_black", spoke="gunmetal",
              hub="dash_black", hands=True):
        """A steering wheel on its column: "road", "classic", "race", "formula", "truck", "bus", "helm", "yacht"."""
        col = self.part("column", centre, (tilt, 0.0, 0.0))
        if column:
            col.merge(cylinder(0.028, 0.036, column, "dash_black" if kind != "classic" else "chrome", 10, "z",
                               (0.0, 0.0, 0.03 + column / 2)))
        w = self.part("wheel", parent="column")
        _wheel(w, kind, r, rim, spoke, hub)
        self.drive("steer", "wheel", "z", (-1.0, 1.0), (-turn, turn))
        self.grip("wheel", "wheel", ["steer"], r=r, turn=turn)
        if kind in ("road", "race", "formula", "truck") and column:
            for s in (-1, 1):                                             # stalks behind the wheel
                col.merge(_rail([(s * 0.04, 0.01, 0.05), (s * 0.15, 0.03, 0.04)], 0.006, "dash_black", 5))
        if hands and self.hands != "none":
            y = 0.0 if kind in ("formula", "race") else r * 0.28
            x = math.sqrt(max(r * r - y * y, 0.0)) if kind != "formula" else r
            for s in (-1, 1):
                self.hand("wheel", (s * x, y, 0.0), s, rot_z(s * math.atan2(y, x)) if y else None,
                          steady=("steer", turn))

    def yoke(self, x, y, z, tag="", hands=True, mat="dash_black"):
        """An aeroplane's control wheel: turns to roll, slides to pitch."""
        slide = self.part(f"yoke_slide{tag}", (x, y, z))
        slide.merge(cylinder(0.018, 0.018, 0.42, "chrome", 8, "z", (0.0, 0.0, 0.23)))
        h = self.part(f"yoke{tag}", parent=f"yoke_slide{tag}")
        h.merge(S.bevel_box(0.15, 0.07, 0.035, 0.01, mat))
        for s in (-1, 1):
            h.merge(_rail([(s * 0.06, 0.0, 0.0), (s * 0.13, -0.02, 0.0), (s * 0.145, 0.03, 0.0), (s * 0.13, 0.12, 0.0)],
                          0.013, mat, 7))
        self.drive("roll_stick", f"yoke{tag}", "z", (-1.0, 1.0), (-1.1, 1.1))
        self.drive("pitch_stick", f"yoke_slide{tag}", "z", (-1.0, 1.0), (0.09, -0.09), kind="slide")
        self.grip("yoke", f"yoke{tag}", ["roll_stick", "pitch_stick"], [(s * 0.14, 0.055, 0.0) for s in (1, -1)],
                  turn=1.1, slide=0.09)
        if hands and self.hands != "none":
            for s in (-1, 1):
                self.hand(f"yoke{tag}", (s * 0.14, 0.055, 0.0), s, steady=("roll_stick", 1.1))

    def stick(self, x, y, z, length, tag="", grip="dash_black", hands=0, lean=0.35,
              values=("roll_stick", "pitch_stick")):
        """A control stick standing at (x, y, z): leans to roll and to pitch. hands: 1 a left hand, -1 a right."""
        root = self.part(f"stick_roll{tag}", (x, y, z))
        root.merge(sphere(0.045, "rubber", 4, 10, stretch=(1.0, 0.8, 1.0)))
        s = self.part(f"stick{tag}", parent=f"stick_roll{tag}")
        s.merge(cylinder(0.013, 0.012, length, "steel", 8, "y", (0.0, length / 2, 0.0)))
        s.merge(cylinder(0.02, 0.024, 0.13, grip, 8, "y", (0.0, length + 0.02, 0.0)))
        s.merge(box(0.045, 0.035, 0.05, grip, center=(0.0, length + 0.1, 0.004), top=(0.8, 0.7)))
        s.merge(cylinder(0.008, 0.008, 0.012, "lamp_red", 6, "y", (0.0, length + 0.122, 0.0)))
        s.merge(box(0.01, 0.028, 0.016, "gunmetal", center=(0.0, length + 0.06, 0.03)))
        self.drive(values[0], f"stick_roll{tag}", "z", (-1.0, 1.0), (-lean, lean))
        back = -lean if values[1] == "walk" else lean                    # (pushed ahead to walk ahead)
        self.drive(values[1], f"stick{tag}", "x", (-1.0, 1.0), (back, -back))
        self.grip("stick", f"stick{tag}", values, [(0.0, length + 0.03, 0.0)], long=length, lean=lean)
        if hands:
            self.hand(f"stick{tag}", (0.0, length + 0.03, 0.0), hands, elbow=(0.25 * hands, -0.42, -0.85))

    def lever(self, value, x, y, z, length, swing=0.5, ins=(0.0, 1.0), knob="dash_black", tag="", hands=0, bar=0.0,
              rod="steel", grip=0.022):
        """A lever that goes forward as its value goes up."""
        name = f"lever_{value}{tag}"
        lv = self.part(name, (x, y, z))
        lv.merge(box(0.014, length, 0.022, rod, center=(0.0, length / 2, 0.0), top=(0.8, 0.8)))
        if bar:
            lv.merge(cylinder(grip * 0.8, grip * 0.8, bar, knob, 8, "x", (0.0, length, 0.0)))
        else:
            lv.merge(sphere(grip, knob, 4, 8, (0.0, length + grip * 0.5, 0.0)))
        self.drive(value, name, "x", ins, (-swing, swing))
        self.grip("lever", name, [value], [(0.0, length, 0.0)], bar=bool(bar))
        if hands:
            self.hand(name, (0.0, length, 0.0), hands, rot_z(PI / 2 * hands), elbow=(0.3 * hands, -0.5, -0.8))
        return lv

    def pedals(self, x, y, z, names=("clutch", "brake", "throttle"), gap=0.12, plate="brushed_alu"):
        """Pedals in a row from the left, each pressed by its value ("pedals": a pair, left and right)."""
        if names == ("pedals",):
            for s, way in ((1, -1.0), (-1, 1.0)):
                name = "pedal_left" if s > 0 else "pedal_right"
                p = self.part(name, (x + s * gap, y, z))
                p.merge(box(0.1, 0.16, 0.02, {"default": "steel", "back": "rubber_mat"}))
                p.merge(_beam((0.0, 0.0, 0.01), (0.0, -0.02, 0.18), 0.02, 0.02, "steel"))
                self.drive("pedals", name, "z", (-1.0, 1.0), (0.06 * -way, 0.06 * way), kind="slide")
            return
        for i, value in enumerate(names):
            px = x + (len(names) - 1) / 2 * gap - i * gap
            p = self.part(f"pedal_{value}", (px, y + 0.18, z), (-0.35, 0.0, 0.0))
            p.merge(box(0.018, 0.2, 0.012, "steel", center=(0.0, -0.1, 0.0)))
            p.merge(box(0.06, 0.09 if value != "throttle" else 0.13, 0.014, {"default": "steel", "back": plate},
                        center=(0.0, -0.19, -0.01)))
            self.drive(value, f"pedal_{value}", "x", (0.0, 1.0), (0.0, -0.3))

    def seat(self, kind, x, y, z, tag="", mats=None):
        """A seat whose cushion's middle is at (x, y, z), facing ahead."""
        self.part(f"seat{tag}", (x, y, z)).merge(_seat(kind, mats))

    def wipers(self, x, w, base, top, count=2):
        """Wipers on a windscreen leaning from base (y, z) to top (y, z), w wide."""
        tilt = math.atan2(top[1] - base[1], top[0] - base[0])
        long_ = min(math.hypot(top[0] - base[0], top[1] - base[1]) * 0.9, w / count * 0.95)
        self.part("wiper_glass", (x, base[0], base[1] + 0.02), (tilt, 0.0, 0.0))
        for i in range(count):
            px = w / 2 - (i + 0.98) * w / count
            arm = self.part(f"wiper_{i + 1}", (px, 0.0, 0.01), (0.0, 0.0, -1.5), "wiper_glass")
            arm.merge(_beam((0.0, 0.0, 0.0), (0.0, long_ * 0.6, 0.0), 0.012, 0.008, "gunmetal"))
            arm.merge(box(0.016, long_ * 0.75, 0.014, "rubber", center=(0.0, long_ * 0.58, 0.0)))
            self.drive("wipers", f"wiper_{i + 1}", "z", (0.0, 1.0), (0.0, 1.35))
            # (parked lying to the right along the glass's foot; they sweep up to upright)

    def hood(self, profile_zy, width, mats, x=0.0):
        self.shell.merge(extrude(profile_zy, width, mats, x))

    def done(self):
        for name in [n for n, p in self.m.parts.items() if not len(p.mesh)]:
            if not any(p.parent == name for p in self.m.parts.values()) and name != "shell":
                del self.m.parts[name]
        return self.m


def _wheel(w, kind, r, rim, spoke, hub):
    if kind in ("helm", "yacht"):
        wood = kind == "helm"
        w.merge(_rail(_circle3(r, 24), 0.026 if wood else 0.016, rim, 8 if wood else 7, closed=True))
        if wood:
            w.merge(_rail(_circle3(r, 24), 0.03, "brass", 4, closed=True).transformed([[0.99, 0, 0, 0], [0, 0.99, 0, 0],
                                                                                    [0, 0, 0.5, 0], [0, 0, 0, 1]]))
        for i in range(8 if wood else 6):
            a = 2 * PI * i / (8 if wood else 6) + PI / 2
            c, s = math.cos(a), math.sin(a)
            far = r * 1.0 if not wood else r * 1.3
            w.merge(_rail([(c * 0.05, s * 0.05, 0.0), (c * far, s * far, 0.0)], 0.014 if wood else 0.007,
                          spoke, 6))
            if wood:
                w.merge(_rail([(c * r * 1.1, s * r * 1.1, 0.0), (c * r * 1.32, s * r * 1.32, 0.0)], 0.019, spoke, 7))
        w.merge(cylinder(0.075, 0.075, 0.09, hub, 12, "z"))
        w.merge(cylinder(0.05, 0.03, 0.03, "brass" if wood else "chrome", 12, "z", (0.0, 0.0, -0.06)))
        return
    if kind == "formula":
        # a slab with a grip at each side, a display, buttons and dials
        w.merge(S.plate([(-r * 0.86, -0.06), (r * 0.86, -0.06), (r * 0.9, 0.05), (r * 0.6, 0.075), (-r * 0.6, 0.075),
                         (-r * 0.9, 0.05)], 0.03, "carbon", bevel=0.005))
        for s in (-1, 1):
            w.merge(_rail([(s * r * 0.86, -0.08, 0.0), (s * r, -0.05, 0.0), (s * r * 1.02, 0.02, 0.0),
                           (s * r * 0.92, 0.075, 0.0)], 0.018, "suede_black", 8))
            for k, col in enumerate(("lamp_red", "lamp_green", "lamp_amber") if s > 0 else
                                    ("lamp_blue", "lamp_amber", "lamp_green")):
                w.merge(cylinder(0.008, 0.008, 0.01, col, 8, "z", (s * r * 0.66, 0.045 - k * 0.032, -0.018)))
            w.merge(cylinder(0.013, 0.011, 0.014, "car_yellow", 8, "z", (s * r * 0.36, -0.045, -0.02)))
            w.merge(box(0.07, 0.025, 0.006, "gunmetal", center=(s * r * 0.7, 0.03, 0.03)))          # shift paddles
        return
    flat = kind == "race"
    pts = _circle3(r, 24)
    if flat:                                                             # cut off flat at the bottom
        pts = [(x, max(y, -r * 0.76), z) for x, y, z in pts]
    thick = {"classic": 0.0115, "truck": 0.017, "bus": 0.017, "race": 0.0175}.get(kind, 0.0155)
    w.merge(_rail(pts, thick, rim, 7, closed=True))
    if flat:
        w.merge(box(0.03, 0.037, 0.037, "car_yellow", center=(0.0, r, 0.0)))                        # the centre mark
    deep = 0.05 if kind != "race" else 0.035
    angles = {"classic": (PI / 2 + PI / 4, PI / 4, -PI / 4, -3 * PI / 4), "truck": (0.12, PI - 0.12, -1.2, PI + 1.2),
              "bus": (0.0, PI, -PI / 2), "race": (0.0, PI, -PI / 2)}.get(kind, (0.05, PI - 0.05, -PI / 2))
    for a in angles:
        c, s = math.cos(a), math.sin(a)
        end = r * (0.76 if flat and s < -0.9 else 1.0)
        if kind == "classic":
            for off in (-0.012, 0.012):
                w.merge(_rail([(c * 0.03 - s * off, s * 0.03 + c * off, deep),
                               (c * end - s * off, s * end + c * off, 0.0)],
                              0.003, "chrome", 5))
        else:
            q = 0.026 if kind != "race" else 0.018
            w.merge(hexa([(c * 0.03 - s * q, s * 0.03 + c * q, deep * 0.5),
                          (c * 0.03 + s * q, s * 0.03 - c * q, deep * 0.5),
                          (c * end + s * q * 0.7, s * end - c * q * 0.7, -0.004),
                          (c * end - s * q * 0.7, s * end + c * q * 0.7, -0.004),
                          (c * 0.03 - s * q, s * 0.03 + c * q, deep), (c * 0.03 + s * q, s * 0.03 - c * q, deep),
                          (c * end + s * q * 0.7, s * end - c * q * 0.7, 0.008),
                          (c * end - s * q * 0.7, s * end + c * q * 0.7, 0.008)],
                         spoke))
    if kind == "classic":
        w.merge(cylinder(0.034, 0.03, 0.02, "chrome", 12, "z", (0.0, 0.0, deep - 0.004)))
    else:
        w.merge(S.lathe([(0.0, 0.0), (r * 0.36, 0.0), (r * 0.36, 0.02), (r * 0.26, 0.04), (0.0, 0.045)], 12, hub)
                .transformed(translate(0.0, 0.0, deep), rot_x(-PI / 2)))
        if flat:
            for s in (-1, 1):
                for k in (-1, 1):
                    w.merge(cylinder(0.009, 0.009, 0.01, "lamp_red" if s * k > 0 else "lamp_blue", 8, "z",
                                     (s * r * 0.6, k * 0.013 + 0.004, 0.0)))


SEATS = ["car", "bucket", "classic", "bench", "truck", "pilot", "ejection", "wicker", "stool", "mech"]


def _seat(kind, mats=None):
    """A seat facing +z, its cushion's top middle at the origin. mats: (middle, sides) in place of its own."""
    m = Mesh()
    if kind == "stool":
        m.merge(cylinder(0.19, 0.17, 0.08, "leather", 14, "y", (0.0, -0.04, 0.0)))
        m.merge(cylinder(0.035, 0.035, 0.42, "steel", 8, "y", (0.0, -0.29, 0.0)))
        m.merge(cylinder(0.2, 0.14, 0.03, "gunmetal", 12, "y", (0.0, -0.5, 0.0)))
        return m
    mid, side, lean, tall, wide = {
        "car": ("seat_grey", "dash_black", 0.32, 0.62, 0.5), "bucket": ("seat_black", "suede_black", 0.38, 0.78, 0.48),
        "classic": ("seat_tan", "leather", 0.3, 0.5, 0.54), "bench": ("seat_tan", "leather", 0.22, 0.48, 1.3),
        "truck": ("seat_blue", "dash_grey", 0.2, 0.68, 0.54), "pilot": ("seat_grey", "dash_black", 0.2, 0.7, 0.5),
        "ejection": ("matte_olive", "gunmetal", 0.3, 0.86, 0.46),
        "wicker": ("leather_quilt", "leather", 0.22, 0.46, 0.46),
        "mech": ("seat_black", "gunmetal", 0.3, 0.84, 0.52)}[kind]
    mid, side = mats or (mid, side)
    m.merge(S.bevel_box(wide - 0.12, 0.12, 0.5, 0.025, {"default": side, "top": mid}, (0.0, -0.06, 0.02)))
    back = Mesh()
    back.merge(S.bevel_box(wide - 0.12, tall, 0.1, 0.025, mid, (0.0, tall / 2, 0.0)))
    back.merge(S.bevel_box(wide - 0.04, tall + 0.02, 0.05, 0.02, side, (0.0, tall / 2, -0.07)))
    deep = 0.12 if kind in ("bucket", "ejection", "mech") else 0.07
    for s in (-1, 1):
        back.merge(S.bevel_box(0.07, tall * 0.8, 0.1 + deep * 0.6, 0.02, side,
                               (s * (wide / 2 - 0.03), tall * 0.42, 0.02)))
        m.merge(S.bevel_box(0.07, 0.12 + deep * 0.4, 0.46, 0.02, side, (s * (wide / 2 - 0.03), -0.03, 0.02)))
    if kind in ("car", "truck", "pilot", "bucket", "ejection", "mech"):
        back.merge(S.bevel_box(0.27, 0.17, 0.09, 0.025, side, (0.0, tall + 0.11, 0.02)))
        for s in (-1, 1):
            back.merge(cylinder(0.007, 0.007, 0.08, "chrome", 6, "y", (s * 0.07, tall + 0.02, 0.0)))
    if kind in ("bucket", "ejection", "mech", "pilot"):                                      # a harness
        belt = "belt_red" if kind in ("bucket", "mech") else "belt_grey"
        for s in (-1, 1):
            back.merge(box(0.05, tall * 0.85, 0.008, belt, center=(s * 0.09, tall * 0.5, 0.056)))
        back.merge(cylinder(0.035, 0.035, 0.02, "steel", 10, "z", (0.0, 0.12, 0.066)))
    if kind == "ejection":
        for s in (-1, 1):
            back.merge(_rail([(s * 0.05, tall + 0.18, 0.06), (s * 0.09, tall + 0.27, 0.06), (0.0, tall + 0.28, 0.06)],
                             0.012, "car_yellow", 6))
    m.merge(back, compose(translate(0.0, 0.0, -0.24), rot_x(-lean)))
    m.merge(box(wide * 0.7, 0.1, 0.4, "gunmetal", center=(0.0, -0.17, 0.0)))
    return m


# --------------------------------------------------------------------------- shared shells

def _slope(near, far):
    """The middle, the tilt and the length of a board from near (y, z) up to far (y, z)."""
    dy, dz = far[0] - near[0], far[1] - near[1]
    return ((near[0] + far[0]) / 2, (near[1] + far[1]) / 2), math.atan2(dz, dy), math.hypot(dy, dz)


def _room(c, w, front, top, back, sill, head, roof, wall="dash_grey", lining="headlining", floor="rubber_mat",
          posts=(0.0,), side_sill=None, side_posts=(), post="dash_black", post_w=0.05, rear=True, outer=None,
          band=None):
    """A cab with windows round it: floor, lower walls, posts, a head band and a roof. front and top are the
    windscreen's z at the sill and at the head."""
    b, hw = c.shell, w / 2
    ss = sill if side_sill is None else side_sill
    outer, band = outer or c.paint, band or post
    b.merge(box(w, 0.04, front - back, floor, center=(0.0, -0.02, (front + back) / 2)))
    b.merge(box(w + 0.1, 0.05, top - back + 0.12, {"default": outer, "bottom": lining},
                center=(0.0, roof + 0.025, (top + back) / 2 + 0.04)))
    b.merge(box(w + 0.08, sill, 0.05, {"default": wall, "front": outer}, center=(0.0, sill / 2, front + 0.025)))
    b.merge(_slab([(-hw, head, top), (hw, head, top), (hw, roof, top - 0.02), (-hw, roof, top - 0.02)], -0.05, band))
    for s in (-1, 1):
        b.merge(box(0.05, ss, front - back, {"default": wall, "left": outer if s > 0 else wall,
                                             "right": outer if s < 0 else wall},
                    center=(s * (hw + 0.025), ss / 2, (front + back) / 2)))
        b.merge(box(0.05, roof - head, top - back, band, center=(s * (hw + 0.025), (roof + head) / 2,
                                                                 (top + back) / 2)))
        b.merge(_beam((s * hw, min(sill, ss) - 0.01, front), (s * hw, head + 0.02, top), post_w * 1.3, post_w * 1.3,
                      post))
        for z in side_posts:
            b.merge(box(post_w, head - ss + 0.02, post_w * 1.4, post, center=(s * (hw + 0.01), (head + ss) / 2, z)))
        b.merge(box(0.07, 0.03, front - back - 0.04, post, center=(s * (hw + 0.015), ss + 0.01, (front + back) / 2)))
    for x in posts:
        b.merge(_beam((x, sill - 0.01, front), (x, head + 0.02, top), post_w * 0.9, post_w, post))
    if rear:
        b.merge(box(w + 0.1, roof, 0.05, wall, center=(0.0, roof / 2, back - 0.025)))


def _console(c, x0, x1, near, lip, crest, far, mat="dash_grey", top="dash_black", foot=0.0):
    """A desk across the cab: from a foot under the lip (y, z) up a sloping face to the crest (y, z) and flat to
    far (z). Returns the slope, for boards on it."""
    ly, lz = lip
    cy, cz = crest
    c.shell.merge(extrude([(near, foot), (lz, ly), (cz, cy), (far, cy), (far, foot)], x1 - x0,
                          {"default": mat, "top": top}, (x0 + x1) / 2))
    return _slope(lip, crest)


def _prop(c, centre, blades, r, mat, axis="z", chord=0.12, hub=0.09, name="prop", value="spin"):
    """A propeller (axis z) or a rotor (axis y) that turns by `spin`."""
    p = c.part(name, centre)
    for i in range(blades):
        a = 2 * PI * i / blades
        if axis == "z":
            blade = box(chord, r - hub, 0.025, mat, center=(0.0, (r + hub) / 2, 0.0), top=(0.55, 0.6))
            p.merge(blade, compose(rot_z(a), rot_y(0.35)))
        else:
            p.merge(box(chord, 0.03, r - hub, mat, center=(0.0, 0.0, (r + hub) / 2)), rot_y(a))
    if axis == "z":
        p.merge(S.lathe([(hub, 0.0), (hub * 0.95, hub * 0.7), (hub * 0.5, hub * 1.6), (0.0, hub * 1.9)], 12, "chrome")
                .transformed(translate(0.0, 0.0, -0.05), rot_x(PI / 2)))
    else:
        p.merge(cylinder(hub, hub, 0.16, "gunmetal", 10, "y"))
    c.drive(value, name, axis, (0.0, 2 * PI), (0.0, 2 * PI), wrap=True)


def _nose(c, y, z0, z1, rx, ry, tip, mat, drop=0.0, steps=6, sides=16):
    """A nose ahead of the windscreen: rings from (rx, ry) at z0 down to tip times that at z1, sinking by drop."""
    rings = []
    for i in range(steps + 1):
        f = i / steps
        k = 1.0 - (1.0 - tip) * f ** 2
        rings.append(ring((0.0, y - drop * f, z0 + (z1 - z0) * f), rx * k, ry * k, sides, "z"))
    c.shell.merge(loft(rings, mat))


# --------------------------------------------------------------------------- cars

CARS = {
    # speed (m/s at the dial's end), wheel, dash, face, seat, paint, eye height
    "sedan": dict(top=240 * KMH, wheel="road", dash="dash_grey", face="dial_dark", seat="car", paint="car_blue",
                  height=1.18),
    "sports": dict(top=320 * KMH, wheel="race", dash="dash_black", face="dial_dark", seat="bucket", paint="car_red",
                   height=1.05),
    "classic": dict(top=180 * KMH, wheel="classic", dash="burr_walnut", face="dial_cream", seat="classic",
                    paint="car_green", height=1.2),
    "offroad": dict(top=180 * KMH, wheel="road", dash="dash_tan", face="dial_dark", seat="car", paint="matte_olive",
                    height=1.6),
    "gt": dict(top=320 * KMH, wheel="race", dash="carbon", face="dial_race", seat="bucket", paint="race_red",
               height=1.0),
    "stock": dict(top=340 * KMH, wheel="race", dash="panel_black", face="dial_race", seat="bucket", paint="car_yellow",
                  height=1.15),
    "rally": dict(top=220 * KMH, wheel="race", dash="suede_black", face="dial_race", seat="bucket", paint="race_blue",
                  height=1.2),
    "formula": dict(top=360 * KMH, wheel="formula", paint="race_orange", height=0.82),
    "kart": dict(top=140 * KMH, wheel="road", paint="race_green", height=0.72),
}


def _mirror(c, pos, w, h, yaw, tilt=0.0, mat="dash_black", stem=None):
    m = Mesh()
    m.merge(S.bevel_box(w, h, 0.045, 0.015, mat, (0.0, 0.0, 0.0235)))
    m.poly([(w * 0.45, h * 0.4, -0.001), (-w * 0.45, h * 0.4, -0.001), (-w * 0.45, -h * 0.4, -0.001),
            (w * 0.45, -h * 0.4, -0.001)], "chrome", outward=(0.0, 0.0, 1.0), uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
    c.shell.merge(m, compose(translate(*pos), rot_y(yaw), rot_x(tilt)))
    if stem:
        c.shell.merge(_rail([(pos[0], pos[1], pos[2] + 0.03), stem], 0.01, mat, 6))


def _car(c, v):
    sp = CARS[v]
    race = v in ("gt", "stock", "rally")
    ex, ey, _ = c.eye
    b, W, dash = c.shell, 1.46, sp["dash"]
    hw, belt, header, roof = W / 2, 0.84, 1.3 if v != "offroad" else 1.36, 1.33 if v != "offroad" else 1.39
    base = (0.8, 1.15) if v != "offroad" else (0.82, 0.95)             # the windscreen's foot and head (y, z)
    head = (header, 0.36) if v != "offroad" else (header, 0.62)
    trim = "dash_black" if not race else "gunmetal"
    floor = "cab_carpet" if not race else "tread_plate"
    line = "headlining" if not race else c.paint
    # floor, tunnel, bulkhead
    b.merge(box(W, 0.04, 3.0, floor, center=(0.0, -0.02, -0.4)))
    b.merge(box(0.24, 0.34, 2.3, floor if not race else "brushed_alu", center=(0.0, 0.17, -0.35), top=(0.8, 1.0)))
    b.merge(box(W, 0.8, 0.05, "dash_black", center=(0.0, 0.4, 1.13)))
    # roof, posts, doors
    b.merge(box(1.24, 0.03, head[1] + 1.0, {"default": c.paint, "bottom": line},
                center=(0.0, roof + 0.015, (head[1] - 1.0) / 2)))
    b.merge(box(1.24, 0.05, 0.07, trim, center=(0.0, header, head[1])))
    b.merge(box(1.24, 0.05, 0.07, trim, center=(0.0, header, -0.98)))
    for s in (-1, 1):
        x0, x1 = s * (hw - 0.03), s * 0.61
        b.merge(_beam((x0, base[0] - 0.02, base[1]), (x1, head[0], head[1]), 0.055, 0.07, trim))
        b.merge(_beam((x1, header, head[1]), (x1, header, -1.0), 0.05, 0.05, trim))
        b.merge(_beam((x0, belt - 0.02, -0.32), (x1, header, -0.42), 0.09, 0.05, trim))
        b.merge(_beam((x0, belt - 0.02, -1.65), (x1, header, -0.98), 0.08, 0.06, trim))
        card = c.paint if race else "door_card"
        b.merge(box(0.06, belt, 2.9, {"default": c.paint, ("right" if s > 0 else "left"): card},
                    center=(s * (hw + 0.0), belt / 2, -0.35)))
        b.merge(box(0.09, 0.035, 2.8, "dash_black" if v != "classic" else "burr_walnut",
                    center=(s * (hw - 0.005), belt + 0.01, -0.36)))
        if race:                                                          # a cage inside
            b.merge(_rail([(s * 0.63, 0.1, 0.75), (s * 0.62, 0.86, 0.72), (s * 0.54, 1.26, 0.3),
                           (s * 0.54, 1.27, -0.45),
                           (s * 0.6, 0.05, -0.5)], 0.021, "white_paint", 7))
            b.merge(_rail([(s * 0.63, 0.65, 0.72), (s * 0.64, 0.4, -0.48)], 0.019, "white_paint", 6))
        else:
            b.merge(S.bevel_box(0.09, 0.06, 0.5, 0.02, dash if v != "classic" else "leather",
                                (s * (hw - 0.06), 0.62, 0.0)))
            b.merge(box(0.02, 0.025, 0.12, "chrome", center=(s * (hw - 0.04), 0.74, 0.22)))
            b.merge(cylinder(0.07, 0.07, 0.012, "speaker_grille", 12, "x", (s * (hw - 0.034), 0.32, 0.42)))
        _mirror(c, (s * (hw + 0.2), 0.93, 0.78), 0.2, 0.13, s * 0.35, mat=c.paint if v != "classic" else "chrome",
                stem=(s * (hw + 0.02), 0.86, 0.8))
    if race:
        b.merge(_rail([(-0.54, 1.27, -0.45), (0.54, 1.27, -0.45)], 0.021, "white_paint", 7))
        b.merge(_rail([(-0.6, 0.1, -0.52), (0.54, 1.25, -0.47)], 0.019, "white_paint", 6))
    b.merge(box(W, 0.86, 0.05, "cab_carpet" if not race else c.paint, center=(0.0, 0.43, -1.62)))
    b.merge(box(W, 0.03, 0.6, "dash_black", center=(0.0, 0.86, -1.38)))
    _mirror(c, (0.0, 1.21, head[1] - 0.02), 0.24, 0.065, 0.25, stem=(0.0, header, head[1] + 0.03))
    if not race:
        for s in (-1, 1):                                                 # sun visors
            b.merge(S.bevel_box(0.36, 0.015, 0.14, 0.006, "headlining", (s * 0.33, header - 0.035, head[1] - 0.08)))
    # the bonnet, sinking ahead
    nose = 2.35 if v != "offroad" else 1.95
    drop = 0.13 if v not in ("offroad", "classic") else 0.03
    b.merge(hexa([(-0.72, 0.4, base[1] + 0.05), (0.72, 0.4, base[1] + 0.05), (0.62, 0.4, nose), (-0.62, 0.4, nose),
                  (-0.7, base[0] - 0.035, base[1] + 0.05), (0.7, base[0] - 0.035, base[1] + 0.05),
                  (0.58, base[0] - 0.05 - drop, nose), (-0.58, base[0] - 0.05 - drop, nose)], c.paint))
    if v in ("sports", "stock"):
        b.merge(hexa([(-0.2, 0.6, 1.3), (0.2, 0.6, 1.3), (0.14, 0.6, 2.0), (-0.14, 0.6, 2.0),
                      (-0.17, 0.81, 1.36), (0.17, 0.81, 1.36), (0.1, 0.72, 1.95), (-0.1, 0.72, 1.95)], c.paint))
    if v in ("classic", "offroad"):
        for s in (-1, 1):
            b.merge(S.bevel_box(0.24, 0.12, nose - base[1] - 0.1, 0.045, c.paint,
                                (s * 0.64, base[0] - 0.1, (nose + base[1]) / 2 + 0.05)))
    if v == "offroad":                                                    # a spare wheel's cover and a snorkel
        b.merge(_rail([(-0.76, 0.6, 1.3), (-0.8, 0.86, 1.05), (-0.72, 1.42, 0.68)], 0.035, "rubber", 8))
    if v == "classic":
        b.merge(S.lathe([(0.02, 0.0), (0.012, 0.03), (0.02, 0.05), (0.0, 0.075)], 8, "chrome",
                        center=(0.0, 0.72, nose - 0.08)))
    if v == "rally":                                                      # lamps across the nose
        for x in (-0.3, -0.1, 0.1, 0.3):
            b.merge(cylinder(0.085, 0.08, 0.07, "gunmetal", 12, "z", (x, 0.66, nose - 0.1)))
        b.merge(box(0.34, 0.09, 0.3, "gunmetal", center=(0.0, roof - 0.06, 0.1)))
    # the dash
    near = 0.6
    if v == "classic":
        b.merge(extrude([(near + 0.06, 0.56), (near + 0.06, 0.8), (near + 0.1, 0.83), (1.14, 0.8), (1.14, 0.56)],
                        W - 0.06,
                        {"default": "leather_dark", "back": "burr_walnut"}))
        p = c.panel("dash", (0.0, 0.7, near + 0.06), 0.0, 0.0)
        for x, w in ((-ex, 0.5), (0.0, 0.0), (0.36, 0.4)):
            if w:
                p.picture(x, 0.0, w, 0.18, "burr_walnut", 0.0015)
        for u, value, top in ((-0.095, "speed", sp["top"]), (0.095, "rpm", 1.0)):
            p.dial(value, -ex + u, 0.025, 0.068, "dial_cream", top, "chrome", "gunmetal")
        for k, value in enumerate(("fuel", "temp", "pressure")):
            p.dial(value, 0.0 + (k - 1) * 0.095, 0.035, 0.036, "dial_cream", 1.0, "chrome", "gunmetal")
        for k in range(5):
            p.knob(-0.13 + k * 0.065, -0.045, 0.011, "chrome", 0.02)
        p.block(0.38, 0.0, 0.34, 0.14, 0.008, "burr_walnut")
        p.knob(0.38, 0.03, 0.012, "chrome", 0.02)
        p.lamp("low_fuel", 0.0, 0.085, 0.006, "amber")
        p.lamp("left", -ex - 0.03, 0.1, 0.006, "green")
        p.lamp("right", -ex + 0.03, 0.1, 0.006, "green")
    else:
        b.merge(extrude([(near + 0.12, 0.5), (near + 0.04, 0.64), (near + 0.06, 0.76), (near + 0.14, 0.81), (1.14, 0.8),
                         (1.14, 0.5)], W - 0.06, {"default": dash, "top": "dash_black" if not race else "suede_black"}))
        # the cluster in its binnacle, before the driver
        p = c.panel("cluster", (ex, 0.785, near + 0.03), 0.4, 0.17, "dash_black", 0.18, 0.0, 0.09, bevel=0.02)
        b.merge(_slab([(ex + 0.215, 0.865, near + 0.0), (ex - 0.215, 0.865, near + 0.0), (ex - 0.19, 0.85, near + 0.22),
                       (ex + 0.19, 0.85, near + 0.22)], 0.018, "dash_black"))
        for s in (-1, 1):
            b.merge(_slab([(ex + s * 0.21, 0.7, near + 0.04), (ex + s * 0.21, 0.88, near + 0.0),
                           (ex + s * 0.19, 0.86, near + 0.2),
                           (ex + s * 0.19, 0.7, near + 0.2)], 0.014, "dash_black"))
        if race:
            p.screen("dash", 0.0, 0.0, 0.17, 0.09, "screen_engine", "carbon")
            p.dial("speed", -0.145, -0.005, 0.045, sp["face"], sp["top"], "gunmetal")
            p.dial("rpm", 0.145, -0.005, 0.045, sp["face"], 1.0, "gunmetal")
            p.bar("rpm", 0.0, 0.069, 0.2, 0.011, 10, ("green", "green", "amber", "red", "red"))
        else:
            p.dial("speed", -0.095, 0.0, 0.066, sp["face"], sp["top"])
            p.dial("rpm", 0.095, 0.0, 0.066, sp["face"], 1.0)
            p.dial("fuel", 0.0, 0.03, 0.026, sp["face"], 1.0, "gunmetal")
            p.dial("temp", 0.0, -0.035, 0.026, sp["face"], 1.0, "gunmetal")
            p.lamp("low_fuel", 0.0, 0.069, 0.005, "amber")
        p.lamp("left", -0.178, 0.062, 0.006, "green")
        p.lamp("right", 0.178, 0.062, 0.006, "green")
        p.lamp("warn", 0.178, -0.062, 0.006, "red")
        # the middle: vents, a screen, knobs
        q = c.panel("middle", (0.0, 0.7, near + 0.02), 0.3, 0.24, dash if race else "dash_black", 0.12, 0.0, 0.07,
                    bevel=0.01)
        if race:
            q.picture(0.0, 0.055, 0.24, 0.1, "switch_row")
            q.toggles(0.0, -0.03, 0.24, 6, "lamp_red" if v == "stock" else "chrome")
            q.block(0.0, -0.085, 0.09, 0.04, 0.012, "lamp_red")
        else:
            q.vent(-0.08, 0.085, 0.12, 0.045)
            q.vent(0.08, 0.085, 0.12, 0.045)
            q.screen("map", 0.0, 0.005, 0.2, 0.08, "screen_map")
            for k in range(3):
                q.knob((k - 1) * 0.09, -0.085, 0.018)
        if not race:
            g = c.panel("glovebox", (-0.42, 0.7, near + 0.03), 0.4, 0.17, dash, 0.1, 0.0, 0.05, bevel=0.015)
            g.block(0.0, 0.06, 0.08, 0.018, 0.012, "chrome")
            for x in (-0.66, 0.66):
                e = c.panel(f"vent_{'l' if x > 0 else 'r'}", (x, 0.75, near + 0.035), 0.0, 0.0, tilt=0.1)
                e.vent(0.0, 0.0, 0.09, 0.07)
        elif v == "rally":                                                # the co-driver's notes and a trip meter
            g = c.panel("codriver", (-0.38, 0.76, near + 0.03), 0.3, 0.12, "carbon", 0.2, 0.0, 0.03)
            g.screen("route", -0.05, 0.0, 0.13, 0.08, "screen_map")
            g.dial("speed", 0.09, 0.0, 0.036, "dial_race", sp["top"], "gunmetal", name="speed_2")
    # controls
    c.wheel(sp["wheel"], (ex, 0.75, 0.42), 0.4, {"classic": 0.205, "race": 0.17}.get(sp["wheel"], 0.185),
            rim={"classic": "rosewood", "offroad": "leather"}.get(v, "suede_black" if race else "dash_black"),
            spoke="gunmetal" if race else "brushed_alu" if v == "sports" else "dash_black", turn=1.9)
    if race:
        c.lever("gear", -0.02, 0.34, 0.3, 0.42, 0.14, (-1.0, 1.0), "brushed_alu", rod="steel")
        c.lever("brake_on", -0.1, 0.34, 0.2, 0.34, 0.16, (1.0, 0.0), "car_red", rod="steel")
    else:
        b.merge(S.bevel_box(0.17, 0.03, 0.3, 0.01, "dash_black" if v != "classic" else "leather", (0.0, 0.35, 0.18)))
        c.lever("gear", 0.0, 0.35, 0.24, 0.17, 0.12, (-1.0, 1.0), "leather_dark" if v != "classic" else "rosewood")
        c.lever("brake_on", -0.05, 0.34, -0.05, 0.2, 0.12, (1.0, 0.0), "chrome", bar=0.05, grip=0.014)
    c.pedals(ex - 0.02, 0.1, 0.86, plate="brushed_alu" if race or v == "sports" else "rubber_mat")
    c.seat(sp["seat"], ex, 0.42, -0.06, "_driver")
    if v != "stock" and v != "gt":
        c.seat(sp["seat"], -ex, 0.42, -0.06, "_passenger")
    if not race and v != "sports":
        c.seat("bench", 0.0, 0.44, -1.1, "_back", ("seat_grey", "dash_black") if v == "sedan" else None)
    c.wipers(0.0, 1.3, (base[0] + 0.01, base[1] + 0.02), (head[0], head[1] + 0.02))


def _formula(c):
    b = c.shell
    ey = c.eye[1]
    for s in (-1, 1):                                                      # the tub's sides and the headrest
        b.merge(hexa([(s * 0.36, 0.0, -0.7), (s * 0.44, 0.0, -0.7), (s * 0.36, 0.0, 1.0), (s * 0.28, 0.0, 1.0),
                      (s * 0.3, ey - 0.16, -0.7), (s * 0.42, ey - 0.18, -0.7), (s * 0.3, ey - 0.24, 1.0),
                      (s * 0.2, ey - 0.24, 1.0)], c.paint))
        b.merge(S.bevel_box(0.1, 0.12, 0.42, 0.03, "suede_black", (s * 0.27, ey - 0.1, -0.12)))
        # front wheels on their wishbones
        w = c.part(f"front_wheel_{'l' if s > 0 else 'r'}", (s * 0.86, 0.22, 1.95))
        w.merge(cylinder(0.34, 0.34, 0.32, "rubber", 18, "x", cap_mats=("gunmetal", "gunmetal")))
        w.merge(cylinder(0.342, 0.342, 0.05, "car_yellow", 18, "x", (0.0, 0.0, 0.0)))
        c.drive("steer", f"front_wheel_{'l' if s > 0 else 'r'}", "y", (-1.0, 1.0), (0.35, -0.35))
        for y0, y1, z in ((0.4, 0.34, 1.75), (0.28, 0.12, 1.9), (0.4, 0.34, 2.15)):
            b.merge(_beam((s * 0.2, y0, z), (s * 0.74, y1, 1.95), 0.05, 0.018, "carbon"))
        _mirror(c, (s * 0.52, ey - 0.12, 0.78), 0.15, 0.06, s * 0.3, mat=c.paint, stem=(s * 0.28, ey - 0.24, 0.85))
    b.merge(box(0.6, 0.03, 1.8, "carbon", center=(0.0, -0.015, 0.1)))
    b.merge(hexa([(-0.3, 0.2, 0.62), (0.3, 0.2, 0.62), (0.13, 0.16, 2.7), (-0.13, 0.16, 2.7),
                  (-0.27, ey - 0.2, 0.66), (0.27, ey - 0.2, 0.66), (0.08, 0.28, 2.7), (-0.08, 0.28, 2.7)], c.paint))
    b.merge(box(1.6, 0.03, 0.4, "carbon", center=(0.0, 0.1, 2.75)))
    for s in (-1, 1):
        b.merge(box(0.03, 0.2, 0.5, c.paint, center=(s * 0.8, 0.18, 2.75)))
    # the halo: a strut ahead and a ring over the driver
    ringed = [(s * x, ey + y, z) for s, x, y, z in ((1, 0.33, 0.02, -0.5), (1, 0.35, 0.11, -0.1), (1, 0.27, 0.15, 0.28),
                                                    (1, 0.0, 0.16, 0.5), (-1, 0.27, 0.15, 0.28), (-1, 0.35, 0.11, -0.1),
                                                    (-1, 0.33, 0.02, -0.5))]
    b.merge(_rail(ringed, 0.028, "carbon", 8))
    b.merge(_beam((0.0, ey + 0.15, 0.5), (0.0, ey - 0.2, 0.74), 0.026, 0.06, "carbon"))
    b.merge(box(0.5, 0.03, 0.05, "carbon", center=(0.0, ey - 0.19, 0.66)))
    c.wheel("formula", (0.0, ey - 0.23, 0.47), 0.3, 0.14, turn=1.3, column=0.2)
    face = c.part("wheel_face", (0.0, 0.0, -0.0155), parent="wheel")
    p = Panel(c, "wheel_face", face)
    p.screen("dash", 0.0, 0.022, 0.105, 0.058, "screen_engine", "gunmetal", 0.004)
    p.bar("rpm", 0.0, 0.0645, 0.13, 0.008, 10, ("green", "green", "red", "red", "blue"))
    p.lamp("warn", -0.066, 0.0, 0.005, "amber")
    c.pedals(0.0, 0.08, 1.05, ("brake", "throttle"), 0.16)
    c.seat("bucket", 0.0, 0.2, -0.12, "_driver")


def _kart(c):
    b = c.shell
    ey = c.eye[1]
    b.merge(box(0.7, 0.02, 1.2, "brushed_alu", center=(0.0, 0.0, 0.35)))
    for s in (-1, 1):
        b.merge(_rail([(s * 0.32, 0.03, -0.6), (s * 0.34, 0.03, 0.4), (s * 0.18, 0.03, 1.05)], 0.016, "gunmetal", 7))
        b.merge(S.bevel_box(0.2, 0.17, 0.75, 0.05, c.paint, (s * 0.55, 0.12, 0.1)))
        w = c.part(f"front_wheel_{'l' if s > 0 else 'r'}", (s * 0.6, 0.11, 0.85))
        w.merge(cylinder(0.14, 0.14, 0.13, "rubber", 14, "x", cap_mats=("gunmetal", "gunmetal")))
        c.drive("steer", f"front_wheel_{'l' if s > 0 else 'r'}", "y", (-1.0, 1.0), (0.4, -0.4))
        b.merge(_beam((s * 0.2, 0.06, 0.8), (s * 0.54, 0.11, 0.85), 0.03, 0.03, "steel"))
    b.merge(S.bevel_box(0.95, 0.16, 0.22, 0.06, c.paint, (0.0, 0.12, 1.2)))
    b.merge(hexa([(-0.17, 0.08, 0.6), (0.17, 0.08, 0.6), (0.2, 0.08, 0.95), (-0.2, 0.08, 0.95),
                  (-0.12, 0.44, 0.68), (0.12, 0.44, 0.68), (0.14, 0.4, 0.78), (-0.14, 0.4, 0.78)], c.paint))
    c.wheel("race", (0.0, ey - 0.27, 0.42), 0.55, 0.16, turn=1.2, column=0.35, rim="suede_black", spoke="gunmetal")
    p = c.panel("lap_timer", (0.0, ey - 0.2, 0.55), 0.13, 0.08, "gunmetal", 0.5, 0.0, 0.025)
    p.dial("speed", -0.031, 0.0, 0.027, "dial_race", 140 * KMH, "gunmetal")
    p.dial("rpm", 0.031, 0.0, 0.027, "dial_race", 1.0, "gunmetal")
    b.merge(_rail([(0.0, ey - 0.23, 0.56), (0.0, 0.42, 0.72)], 0.008, "gunmetal", 5))
    c.pedals(0.0, 0.06, 1.0, ("brake", "throttle"), 0.4)
    c.seat("bucket", 0.0, 0.14, -0.12, "_driver")


def car(variant="sedan", seed=0, paint="auto", hands="auto"):
    """The inside of a car (see the module doc). paint: the bonnet and what else shows of the outside."""
    race = variant in ("gt", "stock", "rally", "formula", "kart")
    eye = {"formula": (0.0, 0.74, 0.0), "kart": (0.0, 0.76, 0.0)}.get(variant, (0.36, 1.1, 0.0))
    if variant == "offroad":
        eye = (0.36, 1.13, 0.0)
    colours = RACE_PAINTS if race else CAR_PAINTS if variant != "offroad" else FIELD_PAINTS
    own = "glove_black" if race else "glove_tan" if variant == "classic" else "skin_tan"
    c = Cab("car", variant, seed, eye, CARS[variant]["height"], _paint(paint, CARS[variant]["paint"], seed, colours),
            own if hands == "auto" else hands,
            look=-0.12 if variant not in ("formula", "kart") else -0.16)
    c.sleeve = {"classic": "cloth_brown", "offroad": "cloth_brown"}.get(variant, c.paint if race else "cloth_navy")
    if variant == "formula":
        _formula(c)
    elif variant == "kart":
        _kart(c)
    else:
        _car(c, variant)
    return c.done()


# --------------------------------------------------------------------------- trucks and machines

def truck(variant="lorry", seed=0, paint="auto", hands="auto"):
    """The cab of a lorry, a bus, a digger or a tank."""
    look = {"lorry": -0.16, "bus": -0.2, "digger": -0.2, "tank": -0.02}[variant]
    default = {"lorry": "car_red", "bus": "car_cream", "digger": "dump_yellow", "tank": "matte_olive"}[variant]
    height = {"lorry": 2.5, "bus": 2.1, "digger": 2.6, "tank": 2.2}[variant]
    eye = {"lorry": (0.55, 1.28, 0.0), "bus": (0.68, 1.32, 0.0), "digger": (0.0, 1.32, 0.0),
           "tank": (0.0, 1.2, 0.0)}[variant]
    others = {"lorry": CAR_PAINTS, "bus": CAR_PAINTS, "tank": FIELD_PAINTS}.get(variant, ())
    c = Cab("truck", variant, seed, eye, height, _paint(paint, default, seed, others),
            {"tank": "glove_black", "digger": "glove_tan"}.get(variant, "skin_brown") if hands == "auto" else hands,
            look=look)
    c.sleeve = {"tank": "matte_olive", "digger": "cloth_navy", "bus": "cloth_white"}.get(variant, "cloth_brown")
    {"lorry": _lorry, "bus": _bus, "digger": _digger, "tank": _tank}[variant](c)
    return c.done()


def _lorry(c):
    ex, _, _ = c.eye
    b = c.shell
    _room(c, 2.0, 0.98, 0.72, -1.1, 0.9, 1.66, 1.78, wall="door_card", posts=(), side_sill=0.92, side_posts=(-0.35,),
          post="dash_black", floor="rubber_mat")
    b.merge(hexa([(-0.85, 0.3, 1.03), (0.85, 0.3, 1.03), (0.72, 0.3, 2.2), (-0.72, 0.3, 2.2),
                  (-0.8, 0.87, 1.03), (0.8, 0.87, 1.03), (0.62, 0.72, 2.2), (-0.62, 0.72, 2.2)], c.paint))
    b.merge(box(0.05, 0.02, 1.0, "chrome", center=(0.0, 0.815, 1.62)))
    for s in (-1, 1):
        b.merge(cylinder(0.07, 0.07, 1.6, "chrome", 12, "y", (s * 1.12, 1.3, 1.25)))
        _mirror(c, (s * 1.24, 1.32, 0.78), 0.2, 0.46, s * 0.3, mat="dash_black", stem=(s * 1.02, 1.55, 0.7))
    (cy, cz), tilt, long_ = _console(c, -0.97, 0.97, 0.72, (0.66, 0.62), (0.9, 0.7), 0.97, "dash_grey")
    p = c.panel("cluster", (ex, cy, cz), 0.56, long_ * 0.98, "dash_black", tilt, 0.0, 0.03)
    p.dial("speed", -0.1, 0.02, 0.075, "dial_dark", 140 * KMH)
    p.dial("rpm", 0.1, 0.02, 0.075, "dial_dark", 1.0)
    for k, (value, face) in enumerate((("fuel", "dial_dark"), ("temp", "dial_dark"), ("pressure", "dial_dark"))):
        p.dial(value, 0.225 if k < 2 else -0.225, 0.065 if k == 0 else -0.04 if k == 1 else 0.02, 0.036, face, 1.0)
    p.lamp("left", -0.03, 0.105, 0.007, "green")
    p.lamp("right", 0.03, 0.105, 0.007, "green")
    p.lamp("low_fuel", -0.03, -0.08, 0.007, "amber")
    p.lamp("brake_on", 0.0, -0.095, 0.007, "red")
    p.lamp("warn", 0.03, -0.08, 0.007, "red")
    q = c.panel("middle", (-0.06, cy, cz - 0.03), 0.46, long_ * 0.98, "dash_grey", tilt, 0.35, 0.09, bevel=0.012)
    q.screen("map", -0.08, 0.04, 0.2, 0.12, "screen_map")
    q.picture(0.13, 0.04, 0.15, 0.13, "switch_row")
    q.vent(-0.13, -0.075, 0.12, 0.05)
    for k in range(4):
        q.knob(0.02 + k * 0.055, -0.075, 0.016)
    g = c.panel("glovebox", (-0.64, cy, cz), 0.5, long_ * 0.9, "dash_grey", tilt, 0.0, 0.02, bevel=0.006)
    g.block(0.0, 0.07, 0.1, 0.02, 0.012, "chrome")
    # a shelf overhead
    # a shelf overhead
    b.merge(box(1.9, 0.14, 0.32, {"default": "headlining", "back": "dash_grey"}, center=(0.0, 1.71, 0.52)))
    r = c.panel("radio", (ex - 0.2, 1.71, 0.36), 0.0, 0.0)
    r.block(0.0, 0.0, 0.2, 0.06, 0.02, "gunmetal")
    r.picture(-0.04, 0.0, 0.09, 0.045, "speaker_grille", 0.021)
    r.knob(0.05, 0.0, 0.012, "dash_black", 0.034)
    b.merge(S.bevel_box(0.4, 0.42, 0.9, 0.03, "cab_carpet", (0.0, 0.21, 0.1)))
    c.wheel("truck", (ex, 0.86, 0.42), 0.95, 0.235, turn=2.2, column=0.3)
    c.lever("gear", ex - 0.38, 0.42, 0.3, 0.42, 0.12, (-1.0, 1.0), "dash_black", grip=0.032)
    c.pedals(ex, 0.1, 0.8)
    for x, tag in ((ex, "_driver"), (-ex, "_passenger")):
        c.seat("truck", x, 0.62, -0.08, tag)
        b.merge(box(0.4, 0.4, 0.4, "gunmetal", center=(x, 0.2, -0.08)))
    b.merge(box(1.98, 0.5, 0.05, "seat_grey", center=(0.0, 1.2, -1.02)))
    c.wipers(0.0, 1.9, (0.9, 1.02), (1.66, 0.76))


def _bus(c):
    ex, _, _ = c.eye
    b = c.shell
    _room(c, 2.4, 0.95, 0.85, -2.6, 0.72, 1.92, 2.15, wall="dash_grey", posts=(0.0,), side_sill=0.92,
          side_posts=(-0.5, -1.6), post="dash_black", floor="rubber_mat", post_w=0.045)
    for s in (-1, 1):
        _mirror(c, (s * 1.36, 1.72, 1.12), 0.2, 0.36, s * 0.35, mat="dash_black", stem=(s * 1.18, 2.05, 0.95))
    (cy, cz), tilt, long_ = _console(c, 0.08, 1.18, 0.66, (0.68, 0.55), (0.88, 0.7), 0.94, "dash_grey")
    b.merge(box(1.2, 0.6, 0.1, "dash_grey", center=(-0.58, 0.3, 0.9)))
    p = c.panel("cluster", (ex, cy, cz), 0.5, long_ * 0.95, "dash_black", tilt, 0.0, 0.03)
    p.dial("speed", 0.0, 0.0, 0.088, "dial_dark", 120 * KMH)
    p.dial("fuel", -0.15, 0.04, 0.04, "dial_dark", 1.0)
    p.dial("temp", 0.15, 0.04, 0.04, "dial_dark", 1.0)
    p.dial("pressure", -0.15, -0.055, 0.04, "dial_dark", 1.0)
    p.lamp("left", 0.11, -0.05, 0.008, "green")
    p.lamp("right", 0.19, -0.05, 0.008, "green")
    p.lamp("warn", 0.15, -0.075, 0.008, "red")
    q = c.panel("doors", (0.21, cy, cz - 0.02), 0.26, long_ * 0.95, "dash_grey", tilt, 0.4, 0.06)
    q.picture(0.0, 0.05, 0.2, 0.1, "button_pad")
    q.knob(-0.06, -0.06, 0.02, "car_red")
    q.knob(0.05, -0.06, 0.02, "car_green")
    # the screen behind the driver
    # the screen behind the driver
    b.merge(box(0.5, 0.95, 0.04, "dash_grey", center=(0.02, 0.48, -0.42)))
    b.merge(_rail([(-0.25, 0.05, 0.45), (-0.25, 1.0, 0.45), (-0.25, 1.0, -0.45)], 0.018, "car_yellow", 7))
    b.merge(_rail([(-0.35, 0.0, -0.6), (-0.35, 2.1, -0.6)], 0.018, "car_yellow", 7))
    t = c.panel("fares", (0.0, 1.0, 0.35), 0.2, 0.26, "gunmetal", 0.3, 0.6, 0.1, bevel=0.01)
    t.screen("fares", 0.0, 0.04, 0.14, 0.1, "button_pad")
    b.merge(box(0.08, 0.9, 0.08, "gunmetal", center=(-0.03, 0.45, 0.4)))
    for z in (-1.2, -2.0):
        for x in (-0.8, 0.75):
            c.seat("bench", x, 0.5, z, f"_{int(-z * 10)}{'l' if x > 0 else 'r'}", ("seat_blue", "dash_grey"))
    c.wheel("bus", (ex, 0.86, 0.4), 1.05, 0.25, turn=2.2, column=0.28)
    c.pedals(ex, 0.1, 0.62, ("brake", "throttle"))
    c.seat("truck", ex, 0.6, -0.1, "_driver")
    b.merge(box(0.4, 0.38, 0.4, "gunmetal", center=(ex, 0.2, -0.1)))
    c.wipers(0.0, 2.2, (0.71, 0.99), (1.92, 0.89))


def _digger(c):
    b = c.shell
    _room(c, 1.15, 0.72, 0.66, -0.75, 0.32, 1.72, 1.82, wall="dash_grey", posts=(), side_sill=0.62, side_posts=(-0.25,),
          post="dash_black", floor="rubber_mat", post_w=0.045)
    # the boom, the stick and the bucket ahead, to the right of the cab
    x = -1.0
    b.merge(box(0.6, 0.7, 1.2, c.paint, center=(x, 0.2, 0.0)))
    c.part("boom", (x, 0.45, 0.6), (-0.65, 0.0, 0.0)).merge(
        hexa([(-0.14, -0.2, 0.0), (0.14, -0.2, 0.0), (0.14, 0.2, 0.0), (-0.14, 0.2, 0.0),
              (-0.12, 0.35, 2.9), (0.12, 0.35, 2.9), (0.12, 0.65, 2.9), (-0.12, 0.65, 2.9)], c.paint))
    boom = c.m.parts["boom"].mesh
    for s in (-1, 1):
        boom.merge(_rail([(s * 0.18, -0.35, 0.25), (s * 0.18, 0.1, 1.5)], 0.055, "gunmetal", 8))
        boom.merge(_rail([(s * 0.18, 0.1, 1.5), (s * 0.18, 0.3, 2.0)], 0.032, "hydraulic", 8))
    c.part("arm", (0.0, 0.5, 2.85), (0.0, 0.0, 0.0), "boom")
    arm = c.m.parts["arm"].mesh
    arm.merge(hexa([(-0.1, 0.25, -0.2), (0.1, 0.25, -0.2), (0.1, 0.35, 0.2), (-0.1, 0.35, 0.2),
                    (-0.08, -1.7, 0.75), (0.08, -1.7, 0.75), (0.08, -1.65, 0.95), (-0.08, -1.65, 0.95)], c.paint))
    c.part("bucket", (0.0, -1.68, 0.85), (0.0, 0.0, 0.0), "arm")
    k = c.m.parts["bucket"].mesh
    k.merge(extrude([(-0.1, 0.1), (0.15, 0.05), (0.2, -0.35), (-0.05, -0.62), (-0.45, -0.55)], 0.62, "gunmetal"))
    for i in range(4):
        k.merge(box(0.06, 0.05, 0.16, "steel", center=(-0.24 + i * 0.16, -0.57, -0.52)))
    c.drive("boom", "boom", "x", (-1.0, 1.0), (0.45, -0.35))
    c.drive("arm", "arm", "x", (-1.0, 1.0), (0.7, -0.5))
    c.drive("bucket", "bucket", "x", (-1.0, 1.0), (0.9, -0.7))
    for s, name, vals in ((1, "_left", ("swing", "arm_stick")), (-1, "_right", ("bucket_stick", "boom_stick"))):
        b.merge(S.bevel_box(0.2, 0.62, 0.55, 0.03, "dash_grey", (s * 0.42, 0.31, 0.05)))
        b.merge(S.bevel_box(0.13, 0.05, 0.34, 0.02, "dash_black", (s * 0.42, 0.72, -0.1)))
        c.stick(s * 0.42, 0.64, 0.24, 0.12, name, hands=s if c.hands != "none" else 0, lean=0.3, values=vals)
        c.lever("track", s * 0.09, 0.05, 0.42, 0.6, 0.3, (-1.0, 1.0), tag=name)
    p = c.panel("cluster", (-0.42, 0.98, 0.5), 0.24, 0.3, "dash_black", 0.25, -0.35, 0.05, bevel=0.01)
    b.merge(_beam((-0.45, 0.62, 0.55), (-0.43, 0.9, 0.53), 0.04, 0.04, "gunmetal"))
    p.screen("engine", 0.0, 0.055, 0.17, 0.12, "screen_engine")
    p.dial("fuel", -0.055, -0.075, 0.034, "dial_dark", 1.0)
    p.dial("temp", 0.055, -0.075, 0.034, "dial_dark", 1.0)
    p.lamp("warn", 0.0, -0.125, 0.008, "red")
    c.seat("truck", 0.0, 0.62, -0.1, "_driver")
    b.merge(box(0.4, 0.4, 0.4, "gunmetal", center=(0.0, 0.25, -0.1)))
    c.wipers(0.0, 0.9, (0.32, 0.76), (1.72, 0.7), 1)


def _tank(c):
    """A commander's cupola: vision blocks round a steel wall, a sight, a radio."""
    b = c.shell
    ey = c.eye[1]
    b.merge(box(1.9, 0.04, 2.0, "tread_plate", center=(0.0, -0.02, 0.0)))
    b.merge(box(1.9, 0.06, 2.0, "white_paint", center=(0.0, ey + 0.32, 0.0)))
    r = 0.62
    for i in range(16):                                                    # a ring of steel, blocks in the front nine
        a = -PI / 2 + PI * (i - 3.5) / 8
        a0, a1 = a - PI / 16, a + PI / 16
        p0, p1 = [(-r * math.sin(a_ + PI / 2), r * math.cos(a_ + PI / 2)) for a_ in (a0, a1)]
        q0, q1 = [(p[0] * 1.14, p[1] * 1.14) for p in (p0, p1)]
        front = math.cos(a + PI / 2) > -0.15
        lo, hi = ey - 0.055, ey + 0.075
        for y0, y1, mat in ((0.0, lo if front else ey + 0.3, "white_paint"), (hi, ey + 0.3, "white_paint")):
            if not front and y0:
                continue
            b.merge(hexa([(p0[0], y0, p0[1]), (p1[0], y0, p1[1]), (q1[0], y0, q1[1]), (q0[0], y0, q0[1]),
                          (p0[0], y1, p0[1]), (p1[0], y1, p1[1]), (q1[0], y1, q1[1]), (q0[0], y1, q0[1])], mat))
        if front:
            b.merge(_beam((p0[0] * 1.05, lo - 0.01, p0[1] * 1.05), (p0[0] * 1.05, hi + 0.01, p0[1] * 1.05), 0.05, 0.05,
                          "gunmetal"))
            m0 = ((p0[0] + p1[0]) / 2 * 0.97, (p0[1] + p1[1]) / 2 * 0.97)
            for y in (lo - 0.012, hi + 0.012):
                b.merge(box(0.23, 0.03, 0.05, "rubber"), compose(translate(m0[0], y, m0[1]),
                                                                 rot_y(math.atan2(m0[0], m0[1]))))
    b.merge(hexa([(-1.3, ey - 1.0, 0.9), (1.3, ey - 1.0, 0.9), (1.0, ey - 1.0, 2.6), (-1.0, ey - 1.0, 2.6),
                  (-1.1, ey - 0.2, 0.9), (1.1, ey - 0.2, 0.9), (0.9, ey - 0.42, 2.6), (-0.9, ey - 0.42, 2.6)], c.paint))
    b.merge(cylinder(0.11, 0.09, 3.4, c.paint, 12, "z", (-0.15, ey - 0.42, 4.2)))             # the gun
    b.merge(cylinder(0.14, 0.14, 0.4, c.paint, 12, "z", (-0.15, ey - 0.42, 5.9)))
    p = c.panel("sight", (0.0, ey - 0.2, 0.52), 0.24, 0.2, "panel_black", 0.35, 0.0, 0.07, bevel=0.012)
    p.screen("target", 0.0, 0.01, 0.16, 0.12, "screen_target")
    p.lamp("lock", -0.06, -0.078, 0.008, "red")
    p.lamp("ready", 0.0, -0.078, 0.008, "green")
    p.lamp("warn", 0.06, -0.078, 0.008, "amber")
    q = c.panel("radio", (0.4, ey - 0.22, 0.38), 0.24, 0.24, "matte_olive", 0.3, 0.75, 0.12, bevel=0.01)
    q.picture(-0.05, 0.05, 0.11, 0.09, "speaker_grille")
    q.picture(0.06, 0.05, 0.08, 0.09, "switch_row")
    for k in range(3):
        q.knob(-0.07 + k * 0.07, -0.06, 0.02)
    s = c.panel("state", (-0.4, ey - 0.22, 0.38), 0.24, 0.24, "panel_grey", 0.3, -0.75, 0.05, bevel=0.01)
    s.dial("speed", -0.055, 0.05, 0.046, "dial_dark", 70 * KMH)
    s.dial("rpm", 0.055, 0.05, 0.046, "dial_dark", 1.0)
    s.dial("fuel", -0.055, -0.055, 0.04, "dial_dark", 1.0)
    s.dial("ammo", 0.055, -0.055, 0.04, "dial_dark", 1.0)
    for sx in (-1, 1):
        c.lever("track", sx * 0.16, 0.3, 0.42, 0.52, 0.25, (-1.0, 1.0), tag="_left" if sx > 0 else "_right",
                hands=sx if c.hands != "none" else 0)
        b.merge(_rail([(sx * 0.62, 0.3, -0.4), (sx * 0.66, 0.3, 0.3)], 0.025, "gunmetal", 6))
        for k in range(5):
            b.merge(cylinder(0.055, 0.055, 0.5, "brass", 10, "y", (sx * 0.75, 0.3, -0.6 - k * 0.09 + 0.2)))
    c.seat("truck", 0.0, 0.5, -0.12, "_driver")


# --------------------------------------------------------------------------- aircraft

def _flight_six(p, u, v, r, top, face="dial_aero", tall=300.0, bezel="gunmetal"):
    """The six main instruments, two rows of three, round (u, v)."""
    d = r * 2.3
    p.dial("speed", u - d, v + d / 2, r, face, top, bezel, "white_paint")
    p.horizon(u, v + d / 2, r, bezel)
    p.dial("altitude", u + d, v + d / 2, r, "dial_alt", bezel=bezel, hand="white_paint", turns=tall)
    p.dial("altitude", u + d, v + d / 2, r, "dial_alt", bezel=bezel, hand="lamp_amber", turns=tall * 10,
           name="altitude_10")
    p.dial("rpm", u - d, v - d / 2, r, "dial_dark", 1.0, bezel, "white_paint")
    p.compass(u, v - d / 2, r, bezel)
    p.dial("climb", u + d, v - d / 2, r, "dial_dark", 15.0, bezel, "white_paint", centre=True)


def aircraft(variant="light", seed=0, paint="auto", hands="auto"):
    """The flight deck of an aeroplane, a helicopter or an airship."""
    paints = {"biplane": "car_red", "fighter": "air_skin", "airship": "canvas", "helicopter": "car_blue"}
    default = paints.get(variant, "air_white")
    eye, height = {"light": ((0.27, 1.2, 0.0), 1.7), "tourer": ((0.27, 1.2, 0.0), 1.7),
                   "biplane": ((0.0, 1.22, 0.0), 2.2), "fighter": ((0.0, 1.16, 0.0), 2.6),
                   "glider": ((0.0, 0.98, 0.0), 1.1), "airliner": ((0.55, 1.32, 0.0), 4.5),
                   "helicopter": ((-0.32, 1.25, 0.0), 1.6), "airship": ((0.0, 1.62, 0.0), 2.6)}[variant]
    others = PLANE_PAINTS if variant in ("light", "tourer", "biplane", "helicopter") else ()
    c = Cab("aircraft", variant, seed, eye, height, _paint(paint, default, seed, others),
            {"biplane": "glove_tan", "fighter": "glove_black", "airship": "glove_white", "airliner": "skin_light",
             }.get(variant, "skin_tan") if hands == "auto" else hands,
            look={"airship": -0.2, "fighter": -0.17, "glider": -0.12, "biplane": -0.13}.get(variant, -0.17))
    c.sleeve = {"biplane": "leather", "fighter": "flight_suit", "airliner": "cloth_white", "airship": "cloth_navy",
                "helicopter": "flight_suit"}.get(variant, "cloth_navy")
    {"light": _light, "tourer": _light, "biplane": _biplane, "fighter": _fighter, "glider": _glider,
     "airliner": _airliner,
     "helicopter": _helicopter, "airship": _airship}[variant](c)
    return c.done()


def _light(c):
    b = c.shell
    ex, ey, _ = c.eye
    high = c.m.meta["variant"] == "light"
    hw = 0.56
    b.merge(box(1.14, 0.04, 2.4, "cab_carpet", center=(0.0, -0.02, -0.2)))
    top, sill = 1.46, 0.98
    b.merge(box(1.14, 0.05, 1.5, {"default": c.paint, "bottom": "headlining"}, center=(0.0, top + 0.025, -0.42)))
    for s in (-1, 1):
        b.merge(box(0.05, 0.86 if high else 0.98, 2.4, {"default": c.paint,
                                                        ("right" if s > 0 else "left"): "door_card"},
                    center=(s * (hw + 0.02), 0.43 if high else 0.49, -0.2)))
        b.merge(_beam((s * hw, sill - 0.1, 0.98), (s * (hw - 0.06), top, 0.33), 0.05, 0.05, "dash_grey"))
        b.merge(_beam((s * (hw - 0.02), 0.84, -0.42), (s * (hw - 0.04), top, -0.45), 0.09, 0.05, "dash_grey"))
        b.merge(_beam((s * (hw - 0.06), top, 0.33), (s * (hw - 0.04), top, -1.2), 0.05, 0.05, "dash_grey"))
        b.merge(box(0.07, 0.05, 0.6, "dash_black", center=(s * (hw - 0.03), 0.7, 0.0)))
    b.merge(_beam((-0.5, top, 0.33), (0.5, top, 0.33), 0.05, 0.05, "dash_grey"))
    b.merge(box(1.14, 1.46, 0.05, "headlining", center=(0.0, 0.73, -1.25)))
    # the engine's cowl and the propeller
    b.merge(hexa([(-0.52, 0.2, 0.98), (0.52, 0.2, 0.98), (0.36, 0.35, 2.05), (-0.36, 0.35, 2.05),
                  (-0.5, sill - 0.05, 0.98), (0.5, sill - 0.05, 0.98), (0.3, 0.84, 2.05), (-0.3, 0.84, 2.05)], c.paint))
    b.merge(box(0.12, 0.012, 1.0, "car_blue" if c.paint != "car_blue" else "white_paint",
                center=(0.0, 0.895, 1.5)))
    _prop(c, (0.0, 0.62, 2.12), 2, 0.95, "gunmetal")
    wing = c.paint
    if high:
        for s in (-1, 1):
            b.merge(hexa([(s * 0.57, top - 0.02, -0.75), (s * 5.2, top + 0.12, -0.65), (s * 5.2, top + 0.12, 0.6),
                          (s * 0.57, top - 0.02, 0.75),
                          (s * 0.57, top + 0.12, -0.75), (s * 5.2, top + 0.2, -0.65), (s * 5.2, top + 0.2, 0.55),
                          (s * 0.57, top + 0.14, 0.6)], wing))
            b.merge(_beam((s * 0.6, 0.25, 0.1), (s * 2.7, top + 0.06, 0.15), 0.1, 0.035, wing))
    else:
        for s in (-1, 1):
            b.merge(hexa([(s * 0.57, 0.12, -1.1), (s * 4.9, 0.42, -0.9), (s * 4.9, 0.42, 0.15), (s * 0.57, 0.12, 0.7),
                          (s * 0.57, 0.27, -1.1), (s * 4.9, 0.5, -0.9), (s * 4.9, 0.48, 0.1), (s * 0.57, 0.25, 0.55)],
                          wing))
            b.merge(box(0.1, 0.03, 0.12, "lamp_red" if s > 0 else "lamp_green", center=(s * 4.93, 0.46, 0.0)))
    # the panel under its shield
    p = c.panel("panel", (0.0, 0.8, 0.62), 1.08, 0.34, "panel_grey", 0.06, 0.0, 0.05)
    b.merge(_slab([(0.55, 0.99, 0.55), (-0.55, 0.99, 0.55), (-0.52, 0.965, 1.0), (0.52, 0.965, 1.0)], 0.02,
                  "dash_black"))
    _flight_six(p, -ex + 0.0, 0.0, 0.062, 90.0)
    p.picture(0.07, 0.075, 0.2, 0.15, "switch_row")
    p.screen("map", 0.07, -0.075, 0.19, 0.11, "screen_map")
    for k, value in enumerate(("fuel", "temp", "pressure")):
        p.dial(value, 0.27, 0.105 - k * 0.1, 0.04, "dial_dark", 1.0, "gunmetal", "white_paint")
    p.picture(0.42, 0.02, 0.16, 0.24, "breaker_panel")
    p.lamp("low_fuel", 0.19, 0.155, 0.007, "amber")
    p.lamp("warn", 0.16, 0.155, 0.007, "red")
    th = c.part("throttle", (0.0, 0.62, 0.57))                             # a push-in knob
    th.merge(cylinder(0.007, 0.007, 0.2, "chrome", 6, "z", (0.0, 0.0, 0.06)))
    th.merge(cylinder(0.022, 0.018, 0.03, "dash_black", 10, "z", (0.0, 0.0, -0.05)))
    c.drive("throttle", "throttle", "z", (0.0, 1.0), (-0.05, 0.04), kind="slide")
    c.yoke(ex, 0.73, 0.42)
    c.yoke(-ex, 0.73, 0.42, "_2", hands=False)
    c.pedals(ex, 0.18, 0.85, ("pedals",))
    for x, tag in ((ex, "_pilot"), (-ex, "_passenger")):
        c.seat("pilot", x, 0.48, -0.1, tag)
    b.merge(_rail([(0.0, 1.43, 0.31), (0.0, 1.35, 0.3)], 0.01, "gunmetal", 5))
    k = c.panel("bubble", (0.0, 1.315, 0.28), 0.0, 0.0)                    # a whisky compass on the frame
    k.block(0.0, 0.0, 0.09, 0.075, 0.05, "gunmetal", -0.05)
    k.compass(0.0, 0.0, 0.03)


def _biplane(c):
    b = c.shell
    ey = c.eye[1]
    skin = c.paint
    # the fuselage: rings round the pilot, open above a padded coaming
    for s in (-1, 1):
        b.merge(hexa([(s * 0.36, 0.0, -0.8), (s * 0.42, 0.0, -0.8), (s * 0.42, 0.0, 0.62), (s * 0.36, 0.0, 0.62),
                      (s * 0.31, ey - 0.27, -0.8), (s * 0.37, ey - 0.27, -0.8), (s * 0.37, ey - 0.25, 0.62),
                      (s * 0.31, ey - 0.25, 0.62)], {"default": skin, ("right" if s > 0 else "left"): "doped_fabric"}))
    b.merge(box(0.78, 0.03, 1.5, "planks", center=(0.0, -0.015, -0.1)))
    rim = [(0.33, ey - 0.25, -0.45), (0.34, ey - 0.24, 0.0), (0.31, ey - 0.21, 0.32), (0.2, ey - 0.17, 0.47),
           (0.0, ey - 0.15, 0.52), (-0.2, ey - 0.17, 0.47), (-0.31, ey - 0.21, 0.32), (-0.34, ey - 0.24, 0.0),
           (-0.33, ey - 0.25, -0.45), (0.0, ey - 0.2, -0.58)]
    b.merge(_rail(rim, 0.032, "leather", 8, closed=True))
    b.merge(box(0.76, ey - 0.24, 0.04, "doped_fabric", center=(0.0, (ey - 0.24) / 2, -0.78)))
    # the deck ahead, the cowl, the cylinders
    rings = []
    for i in range(7):
        f = i / 6
        rings.append(ring((0.0, 0.62 - 0.02 * f, 0.55 + 1.15 * f), 0.4 + 0.07 * f, 0.44 - 0.01 * f, 16, "z"))
    b.merge(loft(rings, skin))
    b.merge(cylinder(0.5, 0.5, 0.24, "gunmetal", 16, "z", (0.0, 0.6, 1.8)))
    for i in range(9):
        a = 2 * PI * i / 9 + PI / 2
        b.merge(cylinder(0.06, 0.05, 0.2, "steel", 8, "y", (0.0, 0.56, 0.0)),
                compose(translate(0.0, 0.6, 1.8), rot_z(a)))
    _prop(c, (0.0, 0.6, 2.02), 2, 1.2, "propeller_wood", chord=0.17, hub=0.07)
    # wings, struts, wires
    up, low = ey + 0.62, 0.12
    b.merge(box(9.0, 0.09, 1.25, "doped_fabric", center=(0.0, up, 1.0)))
    b.merge(box(9.0, 0.03, 0.05, skin, center=(0.0, up, 1.64)))
    b.merge(box(1.0, 0.03, 0.34, "doped_fabric", center=(0.0, up + 0.005, 0.42)))
    for s in (-1, 1):
        b.merge(box(4.0, 0.09, 1.15, "doped_fabric", center=(s * 2.42, low, 0.55)))
        for z0, z1 in ((0.2, 0.62), (0.95, 1.42)):
            b.merge(_beam((s * 2.9, low, z0), (s * 2.9, up, z1), 0.035, 0.07, "propeller_wood"))
        for z in (0.68, 1.4):
            b.merge(_beam((s * 0.34, 0.98, z), (s * 0.5, up, z + 0.02), 0.03, 0.05, "propeller_wood"))
        for a_, e_ in (((s * 0.4, 0.4, 0.95), (s * 2.88, up - 0.04, 1.3)),
                       ((s * 0.52, up - 0.04, 1.3), (s * 2.88, low + 0.05, 0.85)),
                       ((s * 0.4, 0.4, 0.45), (s * 2.88, up - 0.04, 0.72))):
            b.merge(_rail([a_, e_], 0.006, "steel", 4))
    # a little windscreen
    for s in (-1, 1):
        b.merge(_rail([(s * 0.21, ey - 0.13, 0.52), (s * 0.2, ey + 0.1, 0.44)], 0.009, "brass", 5))
    b.merge(_rail([(-0.2, ey + 0.1, 0.44), (0.2, ey + 0.1, 0.44)], 0.009, "brass", 5))
    p = c.panel("panel", (0.0, ey - 0.33, 0.47), 0.56, 0.27, "burr_walnut", 0.05, 0.0, 0.03)
    p.dial("speed", -0.19, 0.06, 0.05, "dial_cream", 60.0, "brass", "gunmetal")
    p.dial("altitude", 0.19, 0.06, 0.05, "dial_alt", bezel="brass", hand="white_paint", turns=1000.0)
    p.compass(0.0, 0.055, 0.058, "brass")
    p.dial("rpm", -0.19, -0.065, 0.045, "dial_cream", 1.0, "brass", "gunmetal")
    p.dial("pressure", -0.07, -0.075, 0.036, "dial_brass", 1.0, "brass", "gunmetal")
    p.dial("fuel", 0.07, -0.075, 0.036, "dial_brass", 1.0, "brass", "gunmetal")
    p.dial("climb", 0.19, -0.065, 0.045, "dial_cream", 10.0, "brass", "gunmetal", centre=True)
    p.lamp("low_fuel", 0.0, -0.115, 0.007, "amber")
    p.toggles(0.0, -0.035, 0.08, 2, "brass")
    c.stick(0.0, 0.1, 0.3, 0.52, grip="leather", hands=-1 if c.hands != "none" else 0, lean=0.24)
    c.lever("throttle", 0.29, 0.62, 0.18, 0.13, 0.55, knob="brass", hands=1 if c.hands != "none" else 0, bar=0.05,
            grip=0.018)
    c.pedals(0.0, 0.15, 0.6, ("pedals",))
    c.seat("wicker", 0.0, 0.44, -0.14, "_pilot")


def _canopy_bow(b, y0, z0, w, h, z1, r, mat, n=10):
    """An arch over the pilot: from side to side at y0, h high, its foot at z0 and its top at z1."""
    pts = []
    for i in range(n + 1):
        a = PI * i / n
        k = math.sin(a)
        pts.append((w * math.cos(a), y0 + h * k, z0 + (z1 - z0) * k))
    b.merge(_rail(pts, r, mat, 6))


def _fighter(c):
    b = c.shell
    ey = c.eye[1]
    sill = ey - 0.2
    b.merge(box(0.9, 0.03, 2.0, "gunmetal", center=(0.0, -0.015, -0.1)))
    for s in (-1, 1):
        b.merge(hexa([(s * 0.44, 0.0, -1.1), (s * 0.52, 0.0, -1.1), (s * 0.52, 0.0, 1.0), (s * 0.44, 0.0, 1.0),
                      (s * 0.39, sill, -1.1), (s * 0.5, sill, -1.1), (s * 0.46, sill, 1.0), (s * 0.35, sill, 1.0)],
                     {"default": c.paint, ("right" if s > 0 else "left"): "panel_grey"}))
        b.merge(box(0.05, 0.03, 2.1, "gunmetal", center=(s * 0.41, sill + 0.01, -0.05)))
        q = c.panel(f"console_{'l' if s > 0 else 'r'}", (s * 0.3, 0.72, 0.05), 0.2, 0.75, "panel_black", PI / 2, 0.0,
                    0.2)
        q.picture(0.0, 0.26, 0.16, 0.16, "switch_row")
        q.picture(0.0, -0.14, 0.16, 0.16, "button_pad" if s < 0 else "switch_row")
        q.picture(0.0, -0.3, 0.16, 0.13, "breaker_panel")
        q.toggles(0.0, 0.13, 0.15, 4)
        b.merge(hexa([(s * 0.5, 0.35, -4.2), (s * 4.0, 0.3, -5.4), (s * 4.0, 0.3, -4.2), (s * 0.5, 0.35, -1.2),
                      (s * 0.5, 0.5, -4.2), (s * 4.0, 0.36, -5.4), (s * 4.0, 0.36, -4.2), (s * 0.5, 0.45, -1.2)],
                      c.paint))
    _nose(c, 0.55, 0.95, 4.6, 0.5, 0.42, 0.08, c.paint, 0.3)
    b.merge(cylinder(0.014, 0.006, 0.7, "gunmetal", 6, "z", (0.0, 0.25, 4.85)))
    _canopy_bow(b, sill, 0.72, 0.38, 0.5, 0.42, 0.022, "gunmetal")
    _canopy_bow(b, sill, -0.75, 0.42, 0.62, -0.75, 0.022, "gunmetal")
    # the main panel: three displays, standby dials, a shield above
    b.merge(_slab([(0.37, sill + 0.015, 0.54), (-0.37, sill + 0.015, 0.54), (-0.35, sill + 0.0, 1.02),
                   (0.35, sill + 0.0, 1.02)],
                  0.02, "dash_black"))
    p = c.panel("panel", (0.0, 0.77, 0.58), 0.74, 0.38, "panel_black", 0.08, 0.0, 0.05)
    p.screen("target", -0.235, 0.07, 0.18, 0.18, "screen_target")
    p.screen("map", 0.235, 0.07, 0.18, 0.18, "radar_screen")
    p.screen("engine", 0.0, -0.075, 0.16, 0.15, "screen_engine")
    p.horizon(-0.055, 0.115, 0.036)
    p.dial("altitude", 0.055, 0.115, 0.036, "dial_alt", bezel="gunmetal", hand="white_paint", turns=1000.0)
    p.dial("speed", -0.16, -0.1, 0.036, "dial_dark", 450.0, "gunmetal", "white_paint")
    p.dial("fuel", 0.16, -0.1, 0.036, "dial_dark", 1.0, "gunmetal", "white_paint")
    p.compass(-0.27, -0.1, 0.036)
    p.dial("rpm", 0.27, -0.1, 0.036, "dial_dark", 1.0, "gunmetal", "white_paint")
    p.lamp("lock", -0.13, 0.165, 0.008, "red")
    p.lamp("warn", 0.13, 0.165, 0.008, "amber")
    p.lamp("gear_down", 0.35, -0.02, 0.007, "green")
    _hud(c, (0.0, ey - 0.005, 0.62), 0.19, 0.16, ey - 0.16)
    c.stick(0.0, 0.28, 0.27, 0.34, hands=-1 if c.hands != "none" else 0, lean=0.2)
    c.lever("throttle", 0.3, 0.72, 0.2, 0.1, 0.5, hands=1 if c.hands != "none" else 0, bar=0.08, grip=0.024)
    c.pedals(0.0, 0.2, 0.9, ("pedals",))
    c.seat("ejection", 0.0, 0.42, -0.14, "_pilot")


def _hud(c, centre, w, h, foot, colour="hud_glow"):
    """A head-up display: a glass in a thin frame and lit marks that stay with the nose; the ladder rolls."""
    x, y, z = centre
    f = c.part("hud_frame", centre, (-0.25, 0.0, 0.0))
    pts = [(-w / 2, -h / 2, 0.0), (w / 2, -h / 2, 0.0), (w / 2 * 0.9, h / 2, 0.0), (-w / 2 * 0.9, h / 2, 0.0)]
    f.merge(_rail(pts, 0.004, "gunmetal", 5, closed=True))
    for s in (-1, 1):
        c.shell.merge(_beam((x + s * w * 0.4, foot, z + 0.03), (x + s * w * 0.48, y - h / 2, z + 0.02), 0.012, 0.02,
                            "gunmetal"))
    k = c.part("hud_ring", (0.0, 0.0, 0.0), parent="hud_frame")
    k.merge(S.plate(S.circle(h * 0.2, 20), 0.0012, colour, holes=[S.circle(h * 0.185, 20)]))
    k.merge(box(0.003, 0.003, 0.0012, colour))
    for s in (-1, 1):
        k.merge(box(w * 0.07, 0.0016, 0.0012, colour, center=(s * h * 0.28, 0.0, 0.0)))
    ld = c.part("hud_ladder", (0.0, 0.0, 0.002), parent="hud_frame")
    for i in (-2, -1, 1, 2):
        for s in (-1, 1):
            ld.merge(box(w * 0.12, 0.0014, 0.001, colour, center=(s * w * 0.2, i * h * 0.17, 0.0)))
            ld.merge(box(0.0014, h * 0.03, 0.001, colour, center=(s * w * 0.26,
                                                                  i * h * 0.17 - math.copysign(h * 0.015, i), 0.0)))
    c.drive("roll", "hud_ladder", "z", (-PI, PI), (PI, -PI))


def _glider(c):
    b = c.shell
    ey = c.eye[1]
    sill = ey - 0.17
    b.merge(box(0.62, 0.03, 2.4, "gunmetal", center=(0.0, -0.015, 0.3)))
    for s in (-1, 1):
        b.merge(hexa([(s * 0.3, 0.0, -0.7), (s * 0.35, 0.0, -0.7), (s * 0.25, 0.0, 1.5), (s * 0.2, 0.0, 1.5),
                      (s * 0.29, sill, -0.7), (s * 0.34, sill, -0.7), (s * 0.22, sill - 0.12, 1.5),
                      (s * 0.17, sill - 0.12, 1.5)],
                     {"default": c.paint, ("right" if s > 0 else "left"): "dash_grey"}))
        b.merge(_rail([(s * 0.31, sill, -0.65), (s * 0.3, sill, 0.2), (s * 0.2, sill - 0.12, 1.48)], 0.016, "gunmetal",
                      6))
        b.merge(hexa([(s * 0.33, sill - 0.05, -1.3), (s * 8.5, sill + 0.35, -1.0), (s * 8.5, sill + 0.35, -0.6),
                      (s * 0.33, sill - 0.05, -0.35),
                      (s * 0.33, sill + 0.06, -1.3), (s * 8.5, sill + 0.4, -1.0), (s * 8.5, sill + 0.4, -0.62),
                      (s * 0.33, sill + 0.05, -0.45)], c.paint))
    _nose(c, sill - 0.42, 1.48, 2.2, 0.24, 0.3, 0.12, c.paint, 0.1, sides=14)
    b.merge(box(0.02, 0.1, 0.002, "car_red", center=(0.0, sill + 0.02, 1.6)))                # the yaw string
    p = c.panel("panel", (0.0, sill - 0.17, 0.62), 0.27, 0.36, "panel_black", 0.12, 0.0, 0.06, bevel=0.03)
    p.dial("speed", -0.06, 0.105, 0.046, "dial_aero", 75.0, "gunmetal", "white_paint")
    p.dial("altitude", 0.06, 0.105, 0.046, "dial_alt", bezel="gunmetal", hand="white_paint", turns=1000.0)
    p.dial("climb", -0.06, -0.005, 0.046, "dial_dark", 5.0, "gunmetal", "white_paint", centre=True)
    p.compass(0.06, -0.005, 0.046)
    p.screen("map", 0.0, -0.115, 0.15, 0.09, "screen_map")
    b.merge(box(0.12, 0.5, 0.1, "dash_grey", center=(0.0, 0.25, 0.7)))
    c.stick(0.0, 0.1, 0.32, 0.32, hands=-1 if c.hands != "none" else 0, lean=0.24)
    c.lever("throttle", 0.25, 0.42, 0.15, 0.1, 0.4, knob="car_blue", bar=0.05)               # the airbrakes
    c.pedals(0.0, 0.2, 1.1, ("pedals",), 0.09)
    c.seat("pilot", 0.0, 0.3, -0.12, "_pilot")


def _airliner(c):
    b = c.shell
    ex = c.eye[0]
    _room(c, 2.0, 1.05, 0.72, -1.2, 1.06, 1.62, 1.86, wall="dash_grey", lining="dash_grey", floor="cab_carpet",
          posts=(-0.42, 0.42), side_sill=1.08, side_posts=(0.18, -0.5), post="dash_grey", post_w=0.07)
    _nose(c, 0.52, 1.08, 3.0, 1.0, 0.52, 0.15, c.paint, 0.35)
    b.merge(_slab([(0.95, 1.07, 0.62), (-0.95, 1.07, 0.62), (-0.95, 1.05, 1.06), (0.95, 1.05, 1.06)], 0.025,
                  "dash_black"))
    p = c.panel("panel", (0.0, 0.87, 0.68), 1.94, 0.38, "panel_grey", 0.1, 0.0, 0.05)
    for s, tag in ((-1, ""), (1, "_2")):
        p.screen(f"flight{tag}", s * ex - 0.115 * s * -1, 0.03, 0.2, 0.23, "screen_flight")
        p.screen(f"map{tag}", s * ex + 0.125 * -s, 0.03, 0.2, 0.23, "screen_map")
    p.screen("engine", 0.0, 0.06, 0.2, 0.18, "screen_engine")
    p.horizon(0.165, 0.11, 0.034)
    p.dial("speed", 0.165, 0.02, 0.034, "dial_aero", 300.0, "gunmetal", "white_paint")
    p.dial("altitude", 0.165, -0.07, 0.034, "dial_alt", bezel="gunmetal", hand="white_paint", turns=1000.0)
    p.lamp("gear_down", 0.0, -0.09, 0.008, "green")
    p.lamp("warn", -0.05, -0.09, 0.008, "red")
    p.lamp("low_fuel", 0.05, -0.09, 0.008, "amber")
    p.picture(-ex, -0.14, 0.3, 0.07, "switch_row")
    p.picture(ex, -0.14, 0.3, 0.07, "switch_row")
    g = c.panel("autopilot", (0.0, 1.115, 0.6), 0.8, 0.075, "panel_black", 0.08, 0.0, 0.1)
    for k in range(6):
        g.knob(-0.33 + k * 0.132, 0.0, 0.014)
    for k in range(5):
        g.lamp("autopilot", -0.264 + k * 0.132, 0.0, 0.007, "green", name=f"autopilot_{k + 1}")
    q = c.panel("pedestal", (0.0, 0.66, 0.22), 0.36, 0.78, "panel_grey", 1.42, 0.0, 0.5)
    q.picture(0.0, -0.26, 0.3, 0.2, "button_pad")
    q.picture(0.0, 0.31, 0.3, 0.1, "switch_row")
    for k, x in enumerate((0.05, -0.05)):
        c.lever("throttle", x, 0.62, 0.3, 0.19, 0.45, tag=f"_{k + 1}", bar=0.055, knob="white_paint", grip=0.02)
    c.lever("flaps", -0.14, 0.62, 0.28, 0.15, 0.4, knob="dash_black", bar=0.05)
    o = c.panel("overhead", (0.0, 1.76, 0.12), 0.7, 0.7, "panel_grey", PI + 1.1, 0.0, 0.05)
    o.picture(-0.17, 0.17, 0.3, 0.3, "switch_row")
    o.picture(0.17, 0.17, 0.3, 0.3, "button_pad")
    o.picture(-0.17, -0.17, 0.3, 0.3, "breaker_panel")
    o.picture(0.17, -0.17, 0.3, 0.3, "switch_row")
    c.yoke(ex, 0.82, 0.42, mat="dash_grey")
    c.yoke(-ex, 0.82, 0.42, "_2", hands=False, mat="dash_grey")
    c.pedals(ex, 0.2, 0.85, ("pedals",))
    for x, tag in ((ex, "_pilot"), (-ex, "_copilot")):
        c.seat("pilot", x, 0.6, -0.12, tag)
        b.merge(box(0.36, 0.42, 0.4, "gunmetal", center=(x, 0.21, -0.12)))
    c.wipers(ex + 0.12, 0.8, (1.05, 1.1), (1.6, 0.77), 1)


def _helicopter(c):
    b = c.shell
    ex = c.eye[0]
    b.merge(box(1.4, 0.04, 1.9, "tread_plate", center=(0.0, -0.02, -0.1)))
    b.merge(box(1.44, 0.05, 1.3, {"default": c.paint, "bottom": "headlining"}, center=(0.0, 1.6, -0.45)))
    b.merge(box(1.44, 1.6, 0.05, "dash_grey", center=(0.0, 0.8, -1.08)))
    # the bubble's ribs: from the roof over and down under the feet
    for x, bow in ((0.0, 1.0), (0.68, 0.72), (-0.68, 0.72)):
        b.merge(_rail([(x * 0.95, 1.6, 0.2), (x * 0.95, 1.42, 0.62 * bow + 0.1), (x, 1.05, 1.12 * bow),
                       (x, 0.6, 1.3 * bow),
                       (x * 0.95, 0.2, 1.12 * bow), (x * 0.9, 0.0, 0.82)], 0.022 if x else 0.017, "dash_black", 7))
    b.merge(_rail([(0.68, 0.6, 0.93), (0.36, 0.6, 1.2), (0.0, 0.6, 1.3), (-0.36, 0.6, 1.2), (-0.68, 0.6, 0.93)], 0.017,
                  "dash_black", 6))
    for s in (-1, 1):
        b.merge(box(0.05, 0.5, 1.6, {"default": c.paint, ("right" if s > 0 else "left"): "door_card"},
                    center=(s * 0.71, 0.25, -0.25)))
        b.merge(_beam((s * 0.7, 0.45, -0.35), (s * 0.68, 1.6, -0.4), 0.09, 0.05, "dash_black"))
        # skids
        # skids
        b.merge(_rail([(s * 1.05, -0.35, -1.2), (s * 1.05, -0.35, 1.3), (s * 1.05, -0.2, 1.55)], 0.04, "gunmetal", 8))
        b.merge(_beam((s * 0.6, 0.0, 0.5), (s * 1.05, -0.33, 0.55), 0.05, 0.05, "gunmetal"))
    b.merge(box(0.34, 0.62, 0.3, "dash_grey", center=(0.0, 0.31, 0.72), top=(1.0, 0.7)))
    p = c.panel("panel", (0.0, 0.83, 0.62), 0.5, 0.42, "panel_black", 0.12, 0.0, 0.12, bevel=0.02)
    b.merge(_slab([(0.28, 1.06, 0.57), (-0.28, 1.06, 0.57), (-0.24, 1.04, 0.84), (0.24, 1.04, 0.84)], 0.018,
                  "dash_black"))
    _flight_six(p, 0.0, 0.065, 0.055, 80.0)
    for k, value in enumerate(("fuel", "temp", "pressure")):
        p.dial(value, -0.16 + k * 0.1, -0.135, 0.036, "dial_dark", 1.0, "gunmetal", "white_paint")
    p.picture(0.17, -0.135, 0.1, 0.09, "switch_row")
    p.lamp("low_fuel", -0.03, 0.19, 0.007, "amber")
    p.lamp("warn", 0.03, 0.19, 0.007, "red")
    c.stick(ex, 0.12, 0.35, 0.5, hands=-1 if c.hands != "none" else 0, lean=0.22)
    c.stick(-ex, 0.12, 0.35, 0.5, "_2", lean=0.22)
    lv = c.part("collective", (ex + 0.29, 0.28, -0.2), (0.0, 0.0, 0.0))
    lv.merge(_rail([(0.0, 0.0, 0.0), (0.0, 0.12, 0.32)], 0.015, "steel", 7))
    lv.merge(_rail([(0.0, 0.11, 0.3), (0.0, 0.17, 0.46)], 0.022, "dash_black", 8))
    c.drive("collective", "collective", "x", (0.0, 1.0), (0.12, -0.35))
    if c.hands != "none":
        c.hand("collective", (0.0, 0.145, 0.39), 1, rot_x(1.2), elbow=(0.2, -0.3, -0.9))
    c.pedals(ex, 0.18, 0.85, ("pedals",))
    for x, tag in ((ex, "_pilot"), (-ex, "_passenger")):
        c.seat("pilot", x, 0.52, -0.12, tag)
        b.merge(box(0.4, 0.4, 0.4, "dash_grey", center=(x, 0.2, -0.12)))
    b.merge(cylinder(0.08, 0.06, 0.5, "gunmetal", 10, "y", (0.0, 1.85, -0.5)))
    _prop(c, (0.0, 2.12, -0.5), 3, 4.6, "gunmetal", "y", 0.2, 0.14, "rotor")


def _airship(c):
    b = c.shell
    _room(c, 2.4, 1.35, 1.45, -1.6, 0.95, 1.95, 2.2, wall="rosewood", lining="headlining", floor="planks",
          posts=(-0.8, 0.0, 0.8), side_sill=0.95, side_posts=(0.7, 0.0, -0.8), post="brass", post_w=0.045,
          outer="rosewood",
          band="burr_walnut")
    _nose(c, 5.2, -9.0, 22.0, 4.4, 2.7, 0.12, "canvas", 0.0, 8, 20)
    for s in (-1, 1):
        for z in (1.2, -1.2):
            b.merge(_rail([(s * 1.15, 2.2, z), (s * 2.0, 3.1, z)], 0.02, "steel", 5))
    # the wheel for the rudder, on a pedestal; one at the side for the elevators
    b.merge(S.lathe([(0.17, 0.0), (0.15, 0.05), (0.07, 0.12), (0.06, 0.85), (0.1, 0.95), (0.0, 1.0)], 12, "brass",
                    center=(0.0, 0.0, 0.72)))
    c.wheel("helm", (0.0, 0.96, 0.56), 0.12, 0.3, 2.6, 0.12, rim="rosewood", spoke="rosewood", hub="brass")
    e = c.part("elevator_wheel", (0.98, 1.0, 0.25), (0.0, PI / 2, 0.0))
    _wheel(e, "helm", 0.26, "rosewood", "rosewood", "brass")
    b.merge(cylinder(0.05, 0.07, 0.95, "brass", 10, "y", (1.08, 0.5, 0.25)))
    c.drive("pitch_stick", "elevator_wheel", "z", (-1.0, 1.0), (-2.2, 2.2))
    p = c.panel("panel", (0.0, 1.2, 1.22), 1.7, 0.25, "burr_walnut", 0.2, 0.0, 0.05, bevel=0.01)
    p.dial("speed", -0.68, 0.0, 0.085, "dial_brass", 45.0, "brass", "gunmetal")
    p.dial("altitude", -0.42, 0.0, 0.085, "dial_cream", 3000.0, "brass", "gunmetal")
    p.dial("climb", -0.16, 0.0, 0.085, "dial_cream", 5.0, "brass", "gunmetal", centre=True)
    p.compass(0.1, 0.0, 0.09, "brass")
    for k, value in enumerate(("pressure", "fuel", "temp")):
        p.dial(value, 0.36 + k * 0.17, 0.0, 0.068, "dial_brass", 1.0, "brass", "gunmetal")
    p.lamp("warn", 0.8, 0.0, 0.012, "red")
    _telegraph(c, -0.85, 0.45)
    b.merge(_rail([(-0.95, 2.05, 1.0), (0.95, 2.05, 1.0)], 0.018, "brass", 6))
    c.seat("stool", -0.5, 0.55, -0.8, "_1")


def _telegraph(c, x, z, y=0.0):
    """An engine telegraph: a brass drum on a post with a lever through it, for the throttle."""
    c.shell.merge(S.lathe([(0.13, 0.0), (0.12, 0.04), (0.05, 0.09), (0.045, 0.8), (0.09, 0.86)], 12, "brass",
                          center=(x, y, z)))
    c.shell.merge(cylinder(0.14, 0.14, 0.12, "brass", 16, "x", (x, y + 0.98, z)))
    d = c.panel(f"telegraph_{'l' if x > 0 else 'r'}", (x - math.copysign(0.061, x), y + 0.98, z), 0.0, 0.0,
                yaw=math.copysign(PI / 2, x))
    d.disc(0.0, 0.0, 0.12, "dial_brass", 0.001)
    lv = c.part("telegraph_lever", (x, y + 0.98, z))
    for s in (-1, 1):
        lv.merge(box(0.012, 0.3, 0.025, "brass", center=(s * 0.075, 0.1, 0.0)))
    lv.merge(cylinder(0.018, 0.018, 0.2, "rosewood", 8, "x", (0.0, 0.24, 0.0)))
    c.drive("throttle", "telegraph_lever", "x", (-1.0, 1.0), (-1.1, 1.1))


# --------------------------------------------------------------------------- boats

def boat(variant="speedboat", seed=0, paint="auto", hands="auto"):
    """The helm of a boat."""
    default = {"galleon": "hull_planks", "submarine": "hull_plate_dark", "trawler": "hull_navy"}.get(variant,
                                                                                                     "hull_white")
    eye = {"speedboat": (-0.42, 1.25, 0.0), "trawler": (0.0, 1.66, 0.0), "yacht": (0.0, 1.7, 0.0),
           "galleon": (0.0, 1.7, 0.0),
           "submarine": (0.0, 1.3, 0.0)}[variant]
    height = {"speedboat": 1.4, "trawler": 3.6, "yacht": 2.6, "galleon": 6.0, "submarine": 1.3}[variant]
    others = BOAT_PAINTS if variant in ("speedboat", "trawler", "yacht") else ()
    c = Cab("boat", variant, seed, eye, height, _paint(paint, default, seed, others),
            {"trawler": "glove_tan", "submarine": "skin_light", "galleon": "skin_brown"}.get(variant, "skin_tan")
            if hands == "auto" else hands, look=-0.2 if variant != "galleon" else -0.14)
    c.sleeve = {"trawler": "car_yellow", "galleon": "cloth_white", "yacht": "cloth_white"}.get(variant, "cloth_navy")
    {"speedboat": _speedboat, "trawler": _trawler, "yacht": _yacht, "galleon": _galleon,
     "submarine": _submarine}[variant](c)
    return c.done()


def _bow(c, y, z0, z1, w, side, deck, flare=0.12, tip=0.08, height=0.9, rail=None, lift=0.25, steps=7):
    """The deck ahead, narrowing to the stem and rising a little, with its sides."""
    b = c.shell
    line = []
    for i in range(steps + 1):
        f = i / steps
        line.append((max(w / 2 * (1 - f ** 2.4), tip), y + lift * f * f, z0 + (z1 - z0) * f))
    for (w0, y0, za), (w1, y1, zb) in zip(line, line[1:]):
        b.merge(hexa([(-w0, y0 - 0.05, za), (w0, y0 - 0.05, za), (w1, y1 - 0.05, zb), (-w1, y1 - 0.05, zb),
                      (-w0, y0, za), (w0, y0, za), (w1, y1, zb), (-w1, y1, zb)], {"default": side, "top": deck}))
        for s in (-1, 1):
            b.merge(hexa([(s * w0 * 0.75, y0 - height, za), (s * (w0 * 0.75 - 0.05), y0 - height, za),
                          (s * max(w1 * 0.75 - 0.05, 0.0), y1 - height, zb), (s * w1 * 0.75, y1 - height, zb),
                          (s * (w0 + flare), y0 + 0.1, za), (s * (w0 - 0.0), y0 + 0.1, za),
                          (s * (w1 - 0.0), y1 + 0.1, zb), (s * (w1 + flare * 0.6), y1 + 0.1, zb)], side))
    if rail:
        for s in (-1, 1):
            b.merge(_rail([(s * w_, y_ + rail, z_) for w_, y_, z_ in line], 0.017, "chrome", 6))
            for w_, y_, z_ in line[::2]:
                b.merge(_rail([(s * w_, y_, z_), (s * w_, y_ + rail, z_)], 0.013, "chrome", 5))
    return line


def _speedboat(c):
    b = c.shell
    ex = c.eye[0]
    b.merge(box(1.9, 0.04, 2.4, "deck_teak", center=(0.0, -0.02, -0.4)))
    for s in (-1, 1):
        b.merge(box(0.16, 0.86, 2.6, {"default": c.paint, ("right" if s > 0 else "left"): "seat_tan"},
                    center=(s * 0.98, 0.43, -0.3)))
        b.merge(_rail([(s * 0.98, 0.95, -1.4), (s * 0.98, 0.95, 0.3)], 0.016, "chrome", 6))
    _bow(c, 0.86, 0.98, 4.2, 2.1, c.paint, "deck_teak", lift=0.12, rail=0.16)
    b.merge(box(1.8, 0.9, 0.1, c.paint, center=(0.0, 0.42, 0.95)))
    # a raked windscreen: only its frame
    lo = [(0.92, 0.9, 0.62), (0.6, 0.92, 1.0), (0.0, 0.93, 1.06), (-0.6, 0.92, 1.0), (-0.92, 0.9, 0.62)]
    hi = [(0.84, 1.17, 0.36), (0.54, 1.24, 0.7), (0.0, 1.26, 0.76), (-0.54, 1.24, 0.7), (-0.84, 1.17, 0.36)]
    b.merge(_rail(lo, 0.014, "chrome", 6))
    b.merge(_rail(hi, 0.014, "chrome", 6))
    for i in (0, 1, 3, 4):
        b.merge(_rail([lo[i], hi[i]], 0.012, "chrome", 5))
    b.merge(extrude([(0.6, 0.5), (0.55, 0.72), (0.66, 0.9), (1.0, 0.91), (1.0, 0.5)], 1.78,
                    {"default": "hull_white", "top": "dash_tan"}))
    (cy, cz), tilt, long_ = _slope((0.72, 0.55), (0.9, 0.66))
    p = c.panel("panel", (ex, cy, cz), 0.6, long_ * 0.96, "burr_walnut", tilt, 0.0, 0.02)
    p.dial("speed", -0.09, 0.0, 0.07, "dial_race", 70 * KNOT)
    p.dial("rpm", 0.09, 0.0, 0.07, "dial_race", 1.0)
    p.dial("fuel", -0.22, 0.03, 0.036, "dial_race", 1.0)
    p.dial("temp", 0.22, 0.03, 0.036, "dial_race", 1.0)
    p.toggles(-0.22, -0.055, 0.1, 4)
    p.lamp("low_fuel", 0.2, -0.05, 0.008, "amber")
    p.lamp("warn", 0.24, -0.05, 0.008, "red")
    q = c.panel("plotter", (0.1, 0.98, 0.72), 0.26, 0.18, "gunmetal", 0.2, -0.3, 0.05, bevel=0.012)
    q.screen("chart", 0.0, 0.0, 0.21, 0.13, "chart_screen")
    b.merge(box(0.05, 0.08, 0.05, "gunmetal", center=(0.1, 0.89, 0.76)))
    _binnacle(c, (0.0 + ex + 0.0, 0.915, 0.86), 0.06, "dash_black")
    c.wheel("race", (ex, 0.87, 0.42), 0.5, 0.17, 1.9, 0.2, rim="leather", spoke="brushed_alu")
    c.lever("throttle", ex - 0.36, 0.72, 0.42, 0.2, 0.6, (-1.0, 1.0), "chrome", bar=0.08)
    b.merge(box(0.08, 0.16, 0.2, "brushed_alu", center=(ex - 0.36, 0.66, 0.44)))
    b.merge(box(0.06, 0.5, 0.16, c.paint, center=(ex - 0.37, 0.35, 0.44)))
    c.seat("classic", ex, 0.55, -0.12, "_driver")
    c.seat("classic", -ex, 0.55, -0.12, "_passenger")
    for x in (ex, -ex):
        b.merge(box(0.4, 0.36, 0.4, c.paint, center=(x, 0.18, -0.12)))
    c.seat("bench", 0.0, 0.5, -1.2, "_back")


def _binnacle(c, pos, r, mat="brass"):
    """A steering compass lying flat in a bowl, its card turning with the heading."""
    x, y, z = pos
    c.shell.merge(S.lathe([(r * 0.7, -r * 0.8), (r * 1.05, -r * 0.3), (r * 1.15, 0.0), (r * 1.02, 0.004)], 14, mat,
                          center=(x, y, z)))
    card = c.part("binnacle_card", (x, y + 0.012, z))
    pts, uvs = [], []
    for i in range(20):
        a = 2 * PI * i / 20
        pts.append((-r * math.cos(a), 0.0, r * math.sin(a)))
        uvs.append((0.5 + 0.5 * math.cos(a), 0.5 - 0.5 * math.sin(a)))
    card.poly(pts, "compass_card", outward=(0.0, -1.0, 0.0), uvs=uvs)
    c.drive("heading", "binnacle_card", "y", (0.0, 2 * PI), (0.0, 2 * PI), wrap=True)
    c.shell.merge(box(r * 0.07, 0.006, r * 0.22, "lamp_red", center=(x, y + 0.017, z + r * 0.95)))


def _trawler(c):
    b = c.shell
    _room(c, 2.3, 1.05, 1.15, -1.3, 1.12, 1.98, 2.14, wall="hull_white", lining="white_paint", floor="planks",
          posts=(-0.42, 0.42), side_sill=1.12, side_posts=(0.35, -0.5), post="hull_white", post_w=0.08)
    _bow(c, 0.0, 1.1, 7.0, 3.6, c.paint, "deck_teak", lift=0.7, height=1.0, rail=0.75)
    # the foremast and its winch
    # the foremast and its winch
    b.merge(cylinder(0.09, 0.07, 4.2, "car_orange", 10, "y", (0.0, 2.1, 4.2)))
    b.merge(_rail([(0.0, 3.6, 4.2), (0.0, 2.2, 6.6)], 0.012, "rope", 5))
    b.merge(_rail([(0.0, 1.0, 4.2), (0.0, 3.4, 1.8)], 0.06, "car_orange", 8))
    b.merge(cylinder(0.24, 0.24, 0.9, "gunmetal", 14, "x", (0.0, 0.45, 3.2)))
    b.merge(cylinder(0.17, 0.17, 0.7, "rope", 14, "x", (0.0, 0.45, 3.2)).transformed(translate(0.0, 0.0, -0.09)))
    for k, x in enumerate((-0.9, 0.95)):
        b.merge(cylinder(0.19, 0.17, 0.36, "car_orange", 12, "y", (x, 0.2, 2.4 + 0.5 * k)))
    (cy, cz), tilt, long_ = _console(c, -1.13, 1.13, 0.72, (0.88, 0.62), (1.1, 0.8), 1.04, "rosewood", "dash_black")
    p = c.panel("panel", (0.0, cy, cz), 0.78, long_ * 0.95, "panel_grey", tilt, 0.0, 0.02)
    p.dial("rpm", -0.28, 0.02, 0.075, "dial_dark", 1.0)
    p.dial("speed", -0.1, 0.02, 0.075, "dial_dark", 25 * KNOT)
    p.dial("rudder", 0.08, 0.02, 0.075, "dial_dark", 1.0, centre=True)
    p.dial("fuel", 0.22, 0.06, 0.042, "dial_dark", 1.0)
    p.dial("temp", 0.32, 0.06, 0.042, "dial_dark", 1.0)
    p.toggles(0.27, -0.03, 0.18, 6)
    p.lamp("low_fuel", 0.2, -0.09, 0.009, "amber")
    p.lamp("warn", 0.27, -0.09, 0.009, "red")
    p.lamp("lights", 0.34, -0.09, 0.009, "green")
    for x, name, mat, yaw in ((-0.75, "radar", "radar_screen", -0.4), (0.75, "sounder", "screen_sounder", 0.4)):
        q = c.panel(name, (x, 1.24, 0.82), 0.42, 0.34, "gunmetal", 0.12, yaw, 0.22, bevel=0.02)
        q.screen(name, -0.03, 0.02, 0.29, 0.25, mat)
        for k in range(4):
            q.knob(0.165, 0.11 - k * 0.07, 0.013)
    q = c.panel("chart", (0.0, 1.205, 0.92), 0.36, 0.22, "gunmetal", 0.15, 0.0, 0.05, bevel=0.012)
    q.screen("chart", 0.0, 0.0, 0.31, 0.17, "chart_screen")
    _binnacle(c, (0.31, 1.13, 0.9), 0.075)
    c.wheel("helm", (0.0, 1.02, 0.5), 0.2, 0.27, 3.0, 0.14, rim="rosewood", spoke="rosewood", hub="brass")
    c.lever("throttle", -0.48, 0.96, 0.62, 0.22, 0.6, (-1.0, 1.0), "car_red", bar=0.05)
    r = c.panel("radio", (0.62, 1.96, 0.72), 0.3, 0.13, "gunmetal", -0.35, 0.3, 0.16, bevel=0.01)
    r.picture(-0.07, 0.0, 0.13, 0.1, "speaker_grille")
    r.knob(0.045, 0.02, 0.016)
    r.knob(0.105, 0.02, 0.016)
    r.lamp("radio", 0.075, -0.035, 0.007, "green")
    c.seat("stool", 0.0, 0.85, -0.45, "_skipper")
    c.wipers(0.0, 2.1, (1.1, 1.1), (1.97, 1.2), 3)


def _yacht(c):
    b = c.shell
    b.merge(box(2.6, 0.05, 2.8, "deck_teak", center=(0.0, -0.025, -0.4)))
    for s in (-1, 1):
        b.merge(box(0.55, 0.46, 2.6, {"default": "hull_white", "top": "seat_blue"}, center=(s * 1.25, 0.23, -0.3)))
        b.merge(box(0.12, 0.8, 2.8, {"default": "hull_white", "top": "deck_teak"}, center=(s * 1.58, 0.4, -0.3)))
        b.merge(cylinder(0.09, 0.075, 0.16, "chrome", 12, "y", (s * 1.58, 0.88, 0.4)))        # winches
        b.merge(_rail([(s * 1.62, 1.35, -1.6), (s * 1.62, 1.35, 1.2)], 0.008, "steel", 4))
        for z in (-1.4, 0.0, 1.2):
            b.merge(_rail([(s * 1.62, 0.75, z), (s * 1.62, 1.36, z)], 0.013, "chrome", 5))
    _bow(c, 0.75, 1.1, 7.6, 3.3, c.paint, "deck_teak", lift=0.35, rail=0.6)
    b.merge(hexa([(-0.95, 0.6, 1.25), (0.95, 0.6, 1.25), (0.5, 0.75, 4.6), (-0.5, 0.75, 4.6),
                  (-0.8, 1.12, 1.45), (0.8, 1.12, 1.45), (0.42, 1.02, 4.3), (-0.42, 1.02, 4.3)], "hull_white"))
    b.merge(box(1.9, 0.75, 0.06, "hull_white", center=(0.0, 0.37, 1.1)))
    b.merge(box(0.6, 0.85, 0.05, "deck_teak", center=(0.0, 0.55, 1.12)))
    for s in (-1, 1):
        b.merge(box(0.9, 0.12, 0.02, "glass", center=(s * 0.66, 0.95, 2.6)), compose(translate(0.0, 0.0, 0.0)))
    # mast, boom, sail
    b.merge(cylinder(0.075, 0.06, 9.0, "white_paint", 10, "y", (0.0, 5.4, 3.7)))
    boom = c.part("boom", (0.0, 2.15, 3.62))
    boom.merge(cylinder(0.05, 0.05, 3.4, "white_paint", 8, "z", (0.0, 0.0, -1.75)))
    boom.merge(hexa([(-0.012, 0.08, -0.05), (0.012, 0.08, -0.05), (0.1, 0.08, -3.3), (0.075, 0.08, -3.3),
                     (-0.012, 7.3, -0.05), (0.012, 7.3, -0.05), (0.03, 7.3, -0.2), (0.01, 7.3, -0.2)], "sailcloth"))
    c.drive("sail", "boom", "y", (-1.0, 1.0), (-1.2, 1.2))
    jib = Mesh()
    pts = [(0.0, 1.35, 7.3), (-0.75, 1.5, 3.95), (-0.02, 7.8, 3.85)]
    jib.poly(pts, "sailcloth", outward=(9.0, 3.0, 5.0))
    jib.poly(pts, "sailcloth", outward=(-9.0, 3.0, 5.0))
    b.merge(jib)
    # the pedestal and the wheel
    b.merge(S.lathe([(0.16, 0.0), (0.13, 0.05), (0.1, 0.8), (0.13, 1.0), (0.0, 1.04)], 12, "hull_white",
                    center=(0.0, 0.0, 0.66)))
    _binnacle(c, (0.0, 1.1, 0.66), 0.1, "gunmetal")
    b.merge(_rail([(0.22, 0.4, 0.74), (0.22, 1.2, 0.76), (-0.22, 1.2, 0.76), (-0.22, 0.4, 0.74)], 0.017, "chrome", 7))
    q = c.panel("plotter", (0.0, 1.28, 0.74), 0.32, 0.19, "gunmetal", 0.35, 0.0, 0.05, bevel=0.012)
    q.screen("chart", -0.045, 0.0, 0.18, 0.14, "chart_screen")
    q.dial("speed", 0.105, 0.035, 0.034, "dial_dark", 20 * KNOT, "gunmetal", "white_paint")
    q.dial("wind", 0.105, -0.045, 0.034, "dial_alt", bezel="gunmetal", hand="lamp_amber", turns=2 * PI)
    c.wheel("yacht", (0.0, 0.96, 0.52), 0.1, 0.43, 2.4, 0.06, rim="leather", spoke="chrome", hub="chrome")
    c.lever("throttle", -0.16, 0.92, 0.66, 0.16, 0.6, (-1.0, 1.0), "car_red")
    b.merge(box(3.2, 0.5, 0.1, "hull_white", center=(0.0, 0.25, -1.75)))


def _galleon(c):
    b = c.shell
    b.merge(box(5.2, 0.08, 5.0, "deck_teak", center=(0.0, -0.04, -0.6)))
    for s in (-1, 1):
        b.merge(box(0.14, 0.9, 5.0, c.paint, center=(s * 2.65, 0.45, -0.6)))
        b.merge(box(0.24, 0.07, 5.1, "rosewood", center=(s * 2.65, 0.93, -0.6)))
        foot, peak = (2.85, -0.65), (0.25, 9.0)                             # shrouds up to the mast, and ratlines
        for dz in (-1.6, -0.8, 0.0):
            b.merge(_rail([(s * foot[0], foot[1], 6.6 + dz), (s * peak[0], peak[1], 6.6)], 0.018, "tarred", 4))
        for k in range(14):
            f = (k + 1) / 18
            x, y = s * (foot[0] + (peak[0] - foot[0]) * f), foot[1] + (peak[1] - foot[1]) * f
            b.merge(_rail([(x, y, 6.6 - 1.6 * (1 - f)), (x, y, 6.6)], 0.01, "tarred", 4))
    # the rail at the break of the deck; the main deck below, the bow
    b.merge(box(5.2, 0.07, 0.16, "rosewood", center=(0.0, 0.92, 1.95)))
    for i in range(13):
        b.merge(S.lathe([(0.035, 0.0), (0.05, 0.2), (0.025, 0.45), (0.045, 0.7), (0.035, 0.88)], 6, "rosewood",
                        center=(-2.4 + i * 0.4, 0.0, 1.95)))
    b.merge(box(5.6, 0.08, 9.0, "deck_teak", center=(0.0, -1.9, 6.4)))
    b.merge(box(5.2, 1.9, 0.08, c.paint, center=(0.0, -0.95, 1.95)))
    _bow(c, -0.9, 10.5, 16.0, 5.6, c.paint, "deck_teak", lift=0.4, tip=0.2, height=2.0)
    b.merge(box(5.4, 1.0, 0.1, c.paint, center=(0.0, -1.4, 10.45)))
    for s in (-1, 1):
        b.merge(box(0.16, 1.3, 9.2, c.paint, center=(s * 2.85, -1.3, 6.5)))
    b.merge(_rail([(0.0, -0.6, 15.6), (0.0, 1.7, 20.5)], 0.16, "propeller_wood", 8))          # the bowsprit
    # masts, yards and sails, brailed up high enough to see under
    for z, k in ((6.6, 1.0), (13.0, 0.9)):
        b.merge(cylinder(0.25 * k, 0.17 * k, 13.0, "propeller_wood", 12, "y", (0.0, 4.6, z)))
        for y in (0.4, 1.4, 2.4):
            b.merge(cylinder(0.265 * k, 0.265 * k, 0.1, "tarred", 12, "y", (0.0, y, z)))
        b.merge(cylinder(0.1, 0.1, 8.4 * k, "propeller_wood", 8, "x", (0.0, 8.2, z + 0.32)))
        n = 8
        for i in range(n):
            x0, x1 = (i / n - 0.5) * 7.8 * k, ((i + 1) / n - 0.5) * 7.8 * k
            sag = lambda x: 4.0 + 0.55 * (2 * x / (7.8 * k)) ** 2  # noqa: E731
            out = lambda x: 0.55 * (1 - (2 * x / (7.8 * k)) ** 2)  # noqa: E731
            quad = [(x0, 8.1, z + 0.4), (x1, 8.1, z + 0.4), (x1, sag(x1) + 0.3, z + 0.5 + out(x1)),
                    (x0, sag(x0) + 0.3, z + 0.5 + out(x0))]
            b.poly(quad, "sailcloth", outward=(0.0, 6.0, z + 99.0))
            b.poly(quad, "sailcloth", outward=(0.0, 6.0, z - 99.0))
    # the wheel between its stanchions, the binnacle before it
    for z in (0.44, 0.66):
        b.merge(box(0.12, 0.98, 0.08, "rosewood", center=(0.0, 0.49, z), top=(0.7, 1.0)))
    b.merge(cylinder(0.1, 0.1, 0.16, "rope", 12, "z", (0.0, 0.95, 0.55)))
    c.wheel("helm", (0.0, 0.95, 0.36), 0.0, 0.5, 3.2, 0.0, rim="rosewood", spoke="rosewood", hub="brass")
    b.merge(S.bevel_box(0.46, 0.9, 0.36, 0.03, "rosewood", (0.0, 0.45, 1.15)))
    _binnacle(c, (0.0, 0.96, 1.15), 0.15)
    for s in (-1, 1):
        b.merge(sphere(0.08, "cast_iron", 5, 10, (s * 0.31, 0.88, 1.15)))
        b.merge(S.lathe([(0.05, 0.0), (0.07, 0.03), (0.07, 0.17), (0.03, 0.22), (0.0, 0.26)], 8, "brass",
                        ["brass", "glow", "brass", "brass"], center=(s * 0.18, 0.9, 1.32)))


def _submarine(c):
    b = c.shell
    ey = c.eye[1]
    # a steel tube, ribbed, with a great round port ahead
    n, R, cy = 16, 1.05, 1.0
    for i in range(n):
        a0, a1 = 2 * PI * i / n, 2 * PI * (i + 1) / n
        p0, p1 = (R * math.cos(a0), cy + R * math.sin(a0)), (R * math.cos(a1), cy + R * math.sin(a1))
        if max(p0[1], p1[1]) < 0.02:
            continue
        b.poly([(p0[0], p0[1], -1.6), (p1[0], p1[1], -1.6), (p1[0], p1[1], 0.95), (p0[0], p0[1], 0.95)],
               "cockpit_green",
               outward=((p0[0] + p1[0]) * 3, cy + (p0[1] + p1[1] - 2 * cy) * 3, 0.0))
    for z in (-1.1, -0.4, 0.3, 0.92):
        b.merge(_rail([(x * 0.99, cy + y * 0.99, z) for x, y,
                       _ in _circle3(R, 20, a0=-0.5, a1=PI + 0.5, closed=False)], 0.03,
                      "white_paint", 6))
    b.merge(box(1.5, 0.04, 2.6, "grate_floor", center=(0.0, 0.25, -0.35)))
    port = (0.0, ey - 0.02)
    b.merge(S.plate([(x, y + cy) for x, y, _ in _circle3(R, 20)], 0.08, "cockpit_green",
                    holes=[S.circle(0.5, 20, port[0], port[1])], center_z=0.99))
    b.merge(_rail([(x + port[0], y + port[1], 0.95) for x, y, _ in _circle3(0.53, 20)], 0.045, "brass", 7, closed=True))
    for i in range(12):
        a = 2 * PI * i / 12
        b.merge(cylinder(0.018, 0.018, 0.03, "steel", 6, "z",
                         (port[0] + 0.6 * math.cos(a), port[1] + 0.6 * math.sin(a), 0.94)))
    b.merge(box(1.8, 1.8, 0.05, "cockpit_green", center=(0.0, 1.0, -1.6)))
    b.merge(_rail([(x, y + 0.95, -1.56) for x, y, _ in _circle3(0.42, 16)], 0.03, "white_paint", 6, closed=True))
    for s in (-1, 1):                                                       # pipes and valves along the sides
        for k, (mat, y) in enumerate((("copper", 1.55), ("white_paint", 1.66), ("car_red", 1.45))):
            x = s * (math.sqrt(R * R - (y - cy) ** 2) - 0.06)
            b.merge(_rail([(x, y, -1.5), (x, y, 0.85)], 0.022, mat, 7))
        for k in range(3):
            v = _circle3(0.06, 12)
            b.merge(_rail([(s * 0.86, 1.32 + y, -0.9 + k * 0.5 + x) for x, y, _ in v], 0.009,
                          ("car_red", "car_blue", "car_yellow")[k],
                          5, closed=True))
            b.merge(_rail([(s * 0.86, 1.32, -0.9 + k * 0.5), (s * 0.98, 1.32, -0.9 + k * 0.5)], 0.012, "brass", 5))
        b.merge(cylinder(0.05, 0.12, 0.35, "lamp_white", 10, "x", (s * 0.75, 0.75, 1.25)))
    b.merge(hexa([(-0.72, 0.25, 0.55), (0.72, 0.25, 0.55), (0.72, 0.25, 0.9), (-0.72, 0.25, 0.9),
                  (-0.78, 0.82, 0.7), (0.78, 0.82, 0.7), (0.78, 0.76, 0.93), (-0.78, 0.76, 0.93)], "panel_grey"))
    p = c.panel("panel", (0.0, 0.7, 0.58), 1.3, 0.3, "panel_grey", 0.55, 0.0, 0.05, bevel=0.012)
    p.dial("depth", 0.0, 0.02, 0.095, "dial_brass", 300.0, "brass", "gunmetal")
    p.dial("speed", -0.2, 0.03, 0.062, "dial_dark", 25 * KNOT, "brass", "white_paint")
    p.compass(0.2, 0.03, 0.062, "brass")
    p.dial("pressure", -0.33, 0.06, 0.04, "dial_brass", 1.0, "brass", "gunmetal")
    p.dial("power", -0.33, -0.05, 0.04, "dial_brass", 1.0, "brass", "gunmetal")
    p.dial("pitch", 0.33, 0.06, 0.04, "dial_cream", 0.6, "brass", "gunmetal", centre=True)
    p.dial("hull", 0.33, -0.05, 0.04, "dial_brass", 1.0, "brass", "gunmetal")
    p.screen("sonar", 0.51, 0.0, 0.19, 0.19, "radar_screen")
    p.screen("sounder", -0.51, 0.0, 0.19, 0.19, "screen_sounder")
    p.lamp("warn", -0.09, -0.11, 0.01, "red")
    p.lamp("lights", 0.09, -0.11, 0.01, "green")
    c.yoke(0.0, 0.84, 0.36, mat="gunmetal")
    c.lever("throttle", -0.42, 0.8, 0.42, 0.18, 0.6, (-1.0, 1.0), "car_red", bar=0.05)
    b.merge(box(0.12, 0.5, 0.2, "panel_grey", center=(-0.42, 0.56, 0.42)))
    b.merge(cylinder(0.07, 0.07, 1.3, "steel", 12, "y", (0.0, 1.62, -0.75)))                  # the periscope, up
    b.merge(box(0.3, 0.14, 0.14, "gunmetal", center=(0.0, 1.55, -0.75)))
    c.seat("pilot", 0.0, 0.66, -0.12, "_pilot")
    b.merge(box(0.3, 0.3, 0.3, "gunmetal", center=(0.0, 0.42, -0.12)))


# --------------------------------------------------------------------------- trains

def train(variant="steam", seed=0, paint="auto", hands="auto"):
    """The cab of a locomotive or a metro train."""
    default = {"steam": "loco_green", "diesel": "diesel_blue", "metro": "electric_white"}[variant]
    eye = {"steam": (0.9, 1.72, 0.0), "diesel": (0.55, 1.45, 0.0), "metro": (0.45, 1.45, 0.0)}[variant]
    others = [p for p in PAINTS if p.startswith({"steam": "loco_", "diesel": "diesel_"}.get(variant, "none"))]
    c = Cab("train", variant, seed, eye, {"steam": 3.1, "diesel": 3.0, "metro": 2.5}[variant],
            _paint(paint, default, seed, others),
            hands if hands != "auto" else "glove_tan" if variant == "steam" else "skin_brown",
            look=-0.12 if variant == "steam" else -0.2)
    c.sleeve = {"steam": "cloth_navy", "diesel": "cloth_brown", "metro": "cloth_navy"}[variant]
    {"steam": _steam, "diesel": _diesel, "metro": _metro}[variant](c)
    return c.done()


def _steam(c):
    b = c.shell
    ex = c.eye[0]
    fz = 1.35                                                               # the cab's front sheet
    b.merge(box(2.7, 0.05, 3.0, "planks", center=(0.0, -0.025, -0.15)))
    b.merge(box(2.8, 0.05, 2.6, {"default": c.paint, "bottom": "loco_black"}, center=(0.0, 2.35, 0.1)))
    R, by = 0.78, 1.28
    # the spectacle plate, pierced for the boiler and two round-topped windows
    turn = [2 * PI * i / 14 for i in range(14)]
    win = [[(s * 1.03 + 0.26 * math.cos(a), 1.74 + 0.34 * math.sin(a)) for a in turn]
           for s in (-1, 1)]
    b.merge(S.plate([(-1.35, 0.0), (1.35, 0.0), (1.35, 2.33), (-1.35, 2.33)], 0.05,
                    {"face": "loco_black", "side": "loco_black"},
                    holes=win, center_z=fz))
    for w in win:
        b.merge(_rail([(x, y, fz - 0.03) for x, y in w], 0.02, "brass", 6, closed=True))
    for s in (-1, 1):
        b.merge(box(0.05, 1.15, 2.7, {"default": c.paint, ("right" if s > 0 else "left"): "loco_black"},
                    center=(s * 1.37, 0.575, 0.0)))
        b.merge(box(0.12, 0.05, 1.2, "rosewood", center=(s * 1.36, 1.17, 0.1)))               # the arm rest
        for z in (-1.25, fz - 0.05):
            b.merge(_rail([(s * 1.37, 1.1, z), (s * 1.37, 2.35, z)], 0.025, "brass", 7))
    # the boiler ahead, seen through the windows, chimney and dome
    b.merge(cylinder(R * 1.04, R * 0.98, 6.2, c.paint, 20, "z", (0.0, by, fz + 3.15)))
    for z in (1.0, 2.4, 3.8, 5.2):
        b.merge(cylinder(R * 1.055, R * 1.055, 0.06, "brass", 20, "z", (0.0, by, fz + z)))
    b.merge(S.lathe([(0.28, 0.0), (0.3, 0.2), (0.2, 0.42), (0.0, 0.5)], 14, "brass",
                    center=(0.0, by + R - 0.05, fz + 2.6)))
    b.merge(S.lathe([(0.24, 0.0), (0.17, 0.12), (0.16, 0.6), (0.24, 0.72), (0.2, 0.72)], 14, "loco_black",
                    center=(0.0, by + R - 0.05, fz + 5.7)))
    # the backhead: the boiler's end with the fire doors
    b.merge(cylinder(R, R, 0.5, "boiler_iron", 22, "z", (0.0, by, fz - 0.25), cap_mats=("boiler_iron", "boiler_iron")))
    z = fz - 0.52
    for i in range(20):
        a = 2 * PI * i / 20
        b.merge(cylinder(0.018, 0.014, 0.02, "iron", 6, "z", (0.7 * math.cos(a), by + 0.7 * math.sin(a), z + 0.01)))
    b.merge(box(0.62, 0.42, 0.05, "cast_iron", center=(0.0, 0.86, z)))
    b.merge(box(0.4, 0.26, 0.02, "fire", center=(0.0, 0.86, z - 0.028)))
    for s in (-1, 1):
        d = c.part(f"fire_door_{'l' if s > 0 else 'r'}", (s * 0.1, 0.86, z - 0.055))
        d.merge(S.bevel_box(0.2, 0.3, 0.03, 0.008, "cast_iron"))
        d.merge(cylinder(0.012, 0.012, 0.05, "steel", 6, "z", (-s * 0.06, 0.05, -0.03)))
        c.drive("fire_doors", f"fire_door_{'l' if s > 0 else 'r'}", "x", (0.0, 1.0), (0.0, s * 0.17), kind="slide")
    p = c.panel("backhead", (0.0, 1.62, z + 0.0), 0.0, 0.0)
    p.dial("pressure", 0.0, 0.17, 0.095, "dial_brass", 1.0, "brass", "gunmetal")
    p.dial("speed", -0.27, 0.1, 0.075, "dial_brass", 45.0, "brass", "gunmetal")
    p.dial("vacuum", 0.27, 0.1, 0.075, "dial_brass", 1.0, "brass", "gunmetal")
    p.dial("temp", -0.17, 0.28, 0.05, "dial_brass", 1.0, "brass", "gunmetal")
    p.dial("water", 0.17, 0.28, 0.05, "dial_brass", 1.0, "brass", "gunmetal")
    for s in (-1, 1):                                                        # gauge glasses
        b.merge(cylinder(0.02, 0.02, 0.32, "glass", 8, "y", (s * 0.12, 1.4, z - 0.07)))
        b.merge(cylinder(0.021, 0.021, 0.16, "lamp_white", 8, "y", (s * 0.12, 1.32, z - 0.07)))
        for y in (1.23, 1.57):
            b.merge(_rail([(s * 0.12, y, z), (s * 0.12, y, z - 0.09)], 0.022, "brass", 7))
        b.merge(_rail([(s * 0.46, 0.5, z - 0.03), (s * 0.5, 1.2, z - 0.05), (s * 0.4, 1.7, z - 0.04),
                       (s * 0.3, 2.3, z)], 0.02, "copper", 7))
        b.merge(_rail([(s * 0.62, 0.05, z - 0.02), (s * 0.6, 0.9, z - 0.06), (s * 0.55, 1.45, z - 0.02)], 0.025,
                      "copper", 7))
        for y, mat in ((1.02, "car_red"), (1.3, "brass")):                   # hand wheels
            b.merge(_rail([(s * 0.56 + q[0], y + q[1], z - 0.12) for q in _circle3(0.055, 12)], 0.009, mat, 5,
                          closed=True))
            b.merge(_rail([(s * 0.56, y, z), (s * 0.56, y, z - 0.12)], 0.012, "brass", 5))
    # regulator, reverser, brake, whistle
    r = c.part("lever_throttle", (0.16, 1.5, z - 0.12))
    r.merge(_rail([(-0.05, -0.02, 0.0), (0.46, 0.05, 0.0)], 0.016, "steel", 7))
    r.merge(_rail([(0.38, 0.04, 0.0), (0.5, 0.055, 0.0)], 0.024, "rosewood", 8))
    b.merge(cylinder(0.05, 0.05, 0.12, "brass", 10, "z", (0.16, 1.5, z - 0.06)))
    c.drive("throttle", "lever_throttle", "z", (0.0, 1.0), (0.35, -0.5))
    c.hand("lever_throttle", (0.44, 0.048, 0.0), -1, rot_z(-PI / 2), elbow=(0.2, -0.45, -0.85))
    b.merge(box(0.12, 0.8, 0.5, "loco_black", center=(ex + 0.4, 0.4, 0.62)))
    c.lever("reverser", ex + 0.4, 0.75, 0.6, 0.55, 0.45, (-1.0, 1.0), "brass", bar=0.09, grip=0.02)
    c.lever("brake", ex - 0.12, 1.02, 0.72, 0.22, 0.45, knob="brass", bar=0.08, rod="brass")
    b.merge(cylinder(0.05, 0.07, 1.02, "loco_black", 10, "y", (ex - 0.12, 0.5, 0.72)))
    b.merge(_rail([(ex, 2.3, 0.7), (ex - 0.02, 1.98, 0.6)], 0.006, "rope", 4))
    b.merge(cylinder(0.018, 0.018, 0.09, "rosewood", 7, "x", (ex - 0.02, 1.98, 0.6)))
    # the tender behind, heaped with coal
    b.merge(box(2.6, 1.3, 0.06, "loco_black", center=(0.0, 0.65, -1.7)))
    for i in range(24):
        q = random.Random(i)
        b.merge(sphere(0.16 + 0.12 * q.random(), "coal", 3, 6,
                       (q.uniform(-1.1, 1.1), 1.2 + 0.35 * q.random(), -2.0 - 0.8 * q.random())))
    c.seat("stool", ex + 0.05, 0.72, -0.35, "_driver")


def _diesel(c):
    b = c.shell
    ex = c.eye[0]
    _room(c, 2.5, 1.15, 0.95, -1.2, 1.02, 1.85, 2.15, wall="cockpit_green", lining="white_paint", floor="rubber_mat",
          posts=(0.0,), side_sill=1.05, side_posts=(0.25,), post="cockpit_green", post_w=0.1)
    b.merge(hexa([(-0.95, 0.1, 1.2), (0.95, 0.1, 1.2), (0.85, 0.1, 3.0), (-0.85, 0.1, 3.0),
                  (-0.9, 0.98, 1.2), (0.9, 0.98, 1.2), (0.75, 0.86, 3.0), (-0.75, 0.86, 3.0)], c.paint))
    b.merge(box(1.72, 0.14, 0.02, "car_yellow", center=(0.0, 0.7, 3.01)))
    (cy, cz), tilt, long_ = _console(c, 0.05, 1.22, 0.75, (0.82, 0.58), (1.0, 0.82), 1.14, "panel_grey", "dash_black")
    p = c.panel("panel", (ex + 0.05, cy, cz), 1.02, long_ * 0.94, "panel_grey", tilt, 0.0, 0.02)
    p.dial("speed", 0.0, 0.03, 0.088, "dial_dark", 55.0)
    p.dial("pressure", -0.2, 0.04, 0.065, "dial_dark", 1.0)
    p.dial("brake", -0.35, 0.04, 0.065, "dial_dark", 1.0, name="brake_pipe")
    p.dial("rpm", 0.2, 0.04, 0.065, "dial_dark", 1.0)
    p.dial("power", 0.35, 0.04, 0.065, "dial_dark", 1.0)
    for k, (value, col) in enumerate((("warn", "red"), ("low_fuel", "amber"), ("lights", "green"), ("doors", "blue"))):
        p.lamp(value, -0.12 + k * 0.08, -0.095, 0.011, col)
    p.picture(-0.36, -0.08, 0.2, 0.08, "switch_row")
    p.picture(0.36, -0.08, 0.2, 0.08, "switch_row")
    for x, value, knob, tag in ((ex + 0.34, "throttle", "dash_black", ""), (ex - 0.34, "brake", "car_red", "")):
        b.merge(cylinder(0.06, 0.07, 0.06, "brass", 12, "y", (x, 0.86, 0.6)))
        c.lever(value, x, 0.88, 0.6, 0.15, 0.5, knob=knob, bar=0.09, grip=0.02, tag=tag,
                hands=(1 if x > ex else -1) if c.hands != "none" else 0)
    c.lever("reverser", ex + 0.18, 0.86, 0.6, 0.1, 0.4, (-1.0, 1.0), "chrome")
    b.merge(box(0.9, 1.7, 0.4, "cockpit_green", center=(-0.7, 0.85, -0.98)))                 # a cubicle behind
    k = c.panel("cubicle", (-0.7, 1.1, -0.77), 0.0, 0.0, yaw=PI)
    k.picture(0.0, 0.2, 0.7, 0.6, "breaker_panel")
    b.merge(box(0.8, 0.55, 0.4, "panel_grey", center=(-0.7, 0.28, 0.9)))
    c.seat("truck", ex, 0.72, -0.1, "_driver")
    c.seat("truck", -0.6, 0.72, -0.1, "_second")
    for x in (ex, -0.6):
        b.merge(cylinder(0.05, 0.05, 0.5, "steel", 8, "y", (x, 0.27, -0.1)))
    c.wipers(0.0, 2.2, (1.02, 1.21), (1.83, 1.01))


def _metro(c):
    b = c.shell
    ex = c.eye[0]
    _room(c, 2.4, 1.05, 0.82, -1.1, 0.95, 1.92, 2.15, wall="dash_grey", lining="headlining", floor="rubber_mat",
          posts=(), side_sill=1.0, side_posts=(0.1,), post="dash_black", post_w=0.08)
    b.merge(hexa([(-1.2, 0.0, 1.1), (1.2, 0.0, 1.1), (1.0, 0.0, 1.55), (-1.0, 0.0, 1.55),
                  (-1.18, 0.93, 1.1), (1.18, 0.93, 1.1), (1.0, 0.7, 1.5), (-1.0, 0.7, 1.5)], c.paint))
    (cy, cz), tilt, long_ = _console(c, -1.18, 1.18, 0.7, (0.78, 0.55), (0.92, 0.78), 1.04, "dash_grey", "dash_black")
    p = c.panel("panel", (ex, cy, cz), 1.1, long_ * 0.95, "panel_black", tilt, 0.0, 0.02)
    p.screen("line", -0.36, 0.02, 0.26, 0.17, "screen_map")
    p.screen("engine", 0.36, 0.02, 0.26, 0.17, "screen_engine")
    p.dial("speed", 0.0, 0.02, 0.09, "dial_dark", 35.0)
    p.dial("pressure", -0.155, 0.02, 0.05, "dial_dark", 1.0)
    p.dial("power", 0.155, 0.02, 0.05, "dial_dark", 1.0)
    for k, (value, col) in enumerate((("doors", "green"), ("warn", "red"), ("brake_on", "amber"), ("lights", "blue"))):
        p.lamp(value, -0.12 + k * 0.08, -0.1, 0.01, col)
    q = c.panel("doors", (-0.52, cy, cz), 0.5, long_ * 0.95, "dash_grey", tilt, 0.0, 0.02)
    q.picture(-0.1, 0.0, 0.2, 0.18, "button_pad")
    q.picture(0.13, 0.0, 0.18, 0.18, "speaker_grille")
    b.merge(S.bevel_box(0.09, 0.05, 0.2, 0.015, "gunmetal", (ex + 0.36, 0.83, 0.56)))
    c.lever("throttle", ex + 0.36, 0.84, 0.56, 0.16, 0.5, (-1.0, 1.0), "dash_black", bar=0.11, grip=0.026,
            hands=1 if c.hands != "none" else 0)
    b.merge(cylinder(0.045, 0.045, 0.03, "car_yellow", 12, "y", (ex - 0.34, 0.83, 0.58)))
    b.merge(cylinder(0.035, 0.04, 0.035, "car_red", 12, "y", (ex - 0.34, 0.86, 0.58)))        # the emergency stop
    v = c.panel("cameras", (-0.72, 1.6, 0.72), 0.46, 0.3, "gunmetal", -0.12, -0.35, 0.05, bevel=0.012)
    v.screen("camera_1", -0.11, 0.0, 0.18, 0.2, "screen_off")
    v.screen("camera_2", 0.11, 0.0, 0.18, 0.2, "screen_off")
    c.seat("truck", ex, 0.7, -0.1, "_driver")
    b.merge(cylinder(0.05, 0.05, 0.5, "steel", 8, "y", (ex, 0.26, -0.1)))
    c.wipers(0.0, 2.1, (0.94, 1.1), (1.9, 0.87), 1)


# --------------------------------------------------------------------------- mechs

def mech(variant="combat", seed=0, paint="auto", hands="auto"):
    """The pilot's place in a mech: a combat machine, a loader's open cage, a suit's helmet, a titan's head."""
    default = {"combat": "mech_olive", "loader": "dump_yellow", "suit": "mech_grey", "titan": "titan_hull"}[variant]
    eye = {"combat": (0.0, 1.35, 0.0), "loader": (0.0, 1.35, 0.0), "suit": (0.0, 0.42, 0.0),
           "titan": (0.0, 1.9, 0.0)}[variant]
    others = MECH_PAINTS if variant in ("combat", "suit") else ()
    c = Cab("mech", variant, seed, eye, {"combat": 8.0, "loader": 5.0, "suit": 2.1, "titan": 80.0}[variant],
            _paint(paint, default, seed, others), "glove_black" if hands == "auto" else hands,
            look={"suit": 0.0, "titan": -0.12}.get(variant, -0.12), fov=75.0 if variant != "suit" else 80.0,
            near=0.03 if variant == "suit" else 0.04)
    c.sleeve = {"loader": "car_orange"}.get(variant, "flight_suit")
    {"combat": _combat, "loader": _loader, "suit": _suit, "titan": _titan}[variant](c)
    return c.done()


def _consoles(c, x, y, z, long_, mat="panel_black", wide=0.24):
    """A console either side of the seat with switches and keys on top."""
    for s in (-1, 1):
        q = c.panel(f"console_{'l' if s > 0 else 'r'}", (s * x, y, z), wide, long_, mat, PI / 2 - 0.08, 0.0, 0.3)
        q.picture(0.0, long_ * 0.33, wide * 0.8, wide * 0.7, "button_pad")
        q.picture(0.0, -long_ * 0.12, wide * 0.8, wide * 0.7, "switch_row")
        q.picture(0.0, -long_ * 0.36, wide * 0.8, wide * 0.6, "breaker_panel")


def _combat(c):
    b = c.shell
    ey = c.eye[1]
    frame = "gunmetal"
    b.merge(box(1.5, 0.05, 2.2, "grate_floor", center=(0.0, -0.025, -0.1)))
    # a faceted canopy: corners of the armour round five panes
    A, B, C_, D = (0.42, ey - 0.3, 1.12), (0.3, ey + 0.42, 0.82), (0.92, ey - 0.22, 0.45), (0.74, ey + 0.46, 0.2)
    E_, F_ = (0.98, ey - 0.2, -0.5), (0.8, ey + 0.48, -0.55)
    mir = lambda p, s: (s * p[0], p[1], p[2])  # noqa: E731
    for s in (-1, 1):
        for p, q, w in ((A, B, 0.07), (C_, D, 0.09), (E_, F_, 0.1), (A, C_, 0.09), (C_, E_, 0.09), (B, D, 0.08),
                        (D, F_, 0.08)):
            b.merge(_beam(mir(p, s), mir(q, s), w, w * 0.9, frame))
        for lo, hi, mat in (((A, C_), 0.0, c.paint), ((C_, E_), 0.0, c.paint)):
            p, q = mir(lo[0], s), mir(lo[1], s)
            b.merge(hexa([(p[0], 0.0, p[2]), (q[0], 0.0, q[2]), (q[0] * 1.06, 0.0, q[2] * 1.06),
                          (p[0] * 1.06, 0.0, p[2] * 1.06),
                          (p[0], p[1], p[2]), (q[0], q[1], q[2]), (q[0] * 1.06, q[1], q[2] * 1.06),
                          (p[0] * 1.06, p[1], p[2] * 1.06)],
                         {"default": mat, "back": "bulkhead", ("right" if s > 0 else "left"): "bulkhead"}))
        b.merge(_rail([(s * 0.85, 0.1, -0.7), (s * 0.88, 0.9, -0.3), (s * 0.72, ey + 0.38, 0.0)], 0.03, "cable_bundle",
                      7))
        b.merge(cylinder(0.05, 0.05, 0.7, "hydraulic", 8, "y", (s * 0.78, 0.4, 0.55)))
        # the machine's shoulders, out to the sides
        b.merge(S.bevel_box(1.5, 1.3, 1.8, 0.2, c.paint, (s * 2.3, 0.2, 0.2)))
        b.merge(cylinder(0.22, 0.2, 2.6, "gunmetal", 12, "z", (s * 2.3, 0.0, 2.2)))
        b.merge(cylinder(0.27, 0.27, 0.3, "gunmetal", 12, "z", (s * 2.3, 0.0, 3.3)))
    b.merge(_beam(mir(B, 1), mir(B, -1), 0.08, 0.08, frame))
    b.merge(_beam(mir(A, 1), mir(A, -1), 0.1, 0.09, frame))
    b.merge(hexa([(-0.42, 0.0, 1.1), (0.42, 0.0, 1.1), (0.45, 0.0, 1.18), (-0.45, 0.0, 1.18),
                  (-0.42, ey - 0.3, 1.12), (0.42, ey - 0.3, 1.12), (0.45, ey - 0.3, 1.2), (-0.45, ey - 0.3, 1.2)],
                 {"default": c.paint, "back": "bulkhead"}))
    b.merge(hexa([(-0.55, ey - 1.0, 1.2), (0.55, ey - 1.0, 1.2), (0.3, ey - 0.9, 2.1), (-0.3, ey - 0.9, 2.1),
                  (-0.45, ey - 0.33, 1.2), (0.45, ey - 0.33, 1.2), (0.22, ey - 0.5, 2.1), (-0.22, ey - 0.5, 2.1)],
                  c.paint))
    b.merge(hexa([(-0.3, ey + 0.42, 0.82), (0.3, ey + 0.42, 0.82), (0.8, ey + 0.46, 0.2), (-0.8, ey + 0.46, 0.2),
                  (-0.3, ey + 0.5, 0.82), (0.3, ey + 0.5, 0.82), (0.8, ey + 0.54, 0.2), (-0.8, ey + 0.54, 0.2)],
                  c.paint))
    b.merge(box(1.7, 0.08, 1.4, {"default": c.paint, "bottom": "bulkhead"}, center=(0.0, ey + 0.5, -0.5)))
    b.merge(box(1.9, ey + 0.5, 0.06, "bulkhead", center=(0.0, (ey + 0.5) / 2, -1.15)))
    # displays
    (cy, cz), tilt, long_ = _slope((0.7, 0.58), (ey - 0.29, 0.78))
    p = c.panel("panel", (0.0, cy, cz), 0.62, long_, "panel_black", tilt, 0.0, 0.08, bevel=0.015)
    p.screen("status", -0.18, 0.05, 0.19, 0.2, "screen_status")
    p.screen("radar", 0.05, 0.05, 0.19, 0.2, "radar_screen")
    p.bar("heat", 0.205, 0.05, 0.03, 0.2, 8, up=True)
    p.bar("ammo", 0.255, 0.05, 0.03, 0.2, 8, ("red", "amber", "green", "green"), up=True)
    p.dial("speed", -0.225, -0.12, 0.045, "dial_lit", 30.0, "gunmetal", "lamp_amber")
    p.compass(-0.11, -0.12, 0.045)
    p.dial("power", 0.005, -0.12, 0.045, "dial_lit", 1.0, "gunmetal", "lamp_amber")
    for k, (value, col) in enumerate((("lock", "red"), ("warn", "amber"), ("shield_up", "blue"))):
        p.lamp(value, 0.11 + k * 0.07, -0.12, 0.013, col)
    for s, name, mat in ((1, "target", "screen_target"), (-1, "map", "screen_map")):
        q = c.panel(f"side_{name}", (s * 0.56, ey - 0.29, 0.6), 0.3, 0.26, "gunmetal", 0.25, s * 0.7, 0.05, bevel=0.012)
        q.screen(name, 0.0, 0.0, 0.25, 0.21, mat)
    _consoles(c, 0.44, 0.74, 0.0, 0.8)
    for s, tag, vals in ((1, "_left", ("strafe", "walk")), (-1, "_right", ("roll_stick", "pitch_stick"))):
        c.stick(s * 0.42, 0.74, 0.24, 0.13, tag, hands=s if c.hands != "none" else 0, lean=0.28, values=vals)
    c.pedals(0.0, 0.2, 0.78, ("pedals",), 0.13)
    c.seat("mech", 0.0, 0.55, -0.12, "_pilot")
    b.merge(box(0.4, 0.4, 0.4, "gunmetal", center=(0.0, 0.2, -0.12)))


def _loader(c):
    b = c.shell
    ey = c.eye[1]
    b.merge(box(1.1, 0.05, 1.8, "tread_plate", center=(0.0, -0.025, 0.0)))
    for s in (-1, 1):                                                        # an open cage
        b.merge(_rail([(s * 0.5, 0.0, 0.8), (s * 0.52, 0.9, 0.86), (s * 0.44, ey + 0.38, 0.4),
                       (s * 0.44, ey + 0.42, -0.5),
                       (s * 0.52, 0.0, -0.75)], 0.035, c.paint, 8))
        b.merge(_rail([(s * 0.52, 0.78, 0.85), (s * 0.54, 0.7, -0.68)], 0.03, c.paint, 8))
        b.merge(box(0.04, 0.3, 1.0, "hazard", center=(s * 0.56, 0.4, 0.1)))
        # the arms, reaching ahead with their claws
        x = s * 1.25
        b.merge(cylinder(0.24, 0.24, 0.5, "gunmetal", 14, "x", (x - s * 0.15, 1.2, -0.1)))
        a = c.part(f"arm_{'l' if s > 0 else 'r'}", (x, 1.2, -0.1))
        a.merge(hexa([(-0.14, -0.16, 0.0), (0.14, -0.16, 0.0), (0.14, 0.16, 0.0), (-0.14, 0.16, 0.0),
                      (-0.11, -0.75, 1.5), (0.11, -0.75, 1.5), (0.11, -0.5, 1.6), (-0.11, -0.5, 1.6)], c.paint))
        a.merge(_rail([(s * 0.19, -0.1, 0.2), (s * 0.19, -0.42, 1.2)], 0.045, "gunmetal", 8))
        a.merge(cylinder(0.17, 0.17, 0.34, "gunmetal", 12, "x", (0.0, -0.62, 1.58)))
        a.merge(hexa([(-0.12, -0.75, 1.6), (0.12, -0.75, 1.6), (0.12, -0.45, 1.6), (-0.12, -0.45, 1.6),
                      (-0.1, -0.68, 2.6), (0.1, -0.68, 2.6), (0.1, -0.48, 2.6), (-0.1, -0.48, 2.6)], c.paint))
        for k in (-1, 1):
            a.merge(hexa([(k * 0.05, -0.65, 2.6), (k * 0.2, -0.65, 2.6), (k * 0.2, -0.5, 2.6), (k * 0.05, -0.5, 2.6),
                          (k * 0.12, -0.62, 3.1), (k * 0.18, -0.62, 3.1), (k * 0.18, -0.53, 3.1),
                          (k * 0.12, -0.53, 3.1)], "steel"))
        c.drive("arms", f"arm_{'l' if s > 0 else 'r'}", "x", (-1.0, 1.0), (0.35, -0.55))
        b.merge(cylinder(0.07, 0.08, 0.1, "lamp_white", 10, "z", (s * 0.4, ey + 0.45, 0.42)))
    for z, y in ((0.4, ey + 0.38), (-0.5, ey + 0.42)):
        b.merge(_rail([(-0.44, y, z), (0.44, y, z)], 0.035, c.paint, 8))
    b.merge(_rail([(-0.52, 0.86, 0.86), (0.52, 0.86, 0.86)], 0.035, c.paint, 8))
    b.merge(box(1.0, 0.03, 1.0, "tread_plate", center=(0.0, ey + 0.46, -0.05)))
    p = c.panel("panel", (0.0, 0.88, 0.64), 0.46, 0.24, "panel_black", 0.35, 0.0, 0.08, bevel=0.015)
    p.screen("status", -0.11, 0.015, 0.17, 0.17, "screen_status")
    p.dial("pressure", 0.06, 0.05, 0.045, "dial_dark", 1.0)
    p.dial("fuel", 0.165, 0.05, 0.045, "dial_dark", 1.0)
    p.dial("temp", 0.06, -0.055, 0.045, "dial_dark", 1.0)
    p.lamp("warn", 0.14, -0.05, 0.012, "red")
    p.lamp("lights", 0.19, -0.05, 0.012, "green")
    b.merge(_beam((0.0, 0.05, 0.72), (0.0, 0.8, 0.7), 0.09, 0.07, "gunmetal"))
    for s, tag, vals in ((1, "_left", ("strafe", "walk")), (-1, "_right", ("roll_stick", "pitch_stick"))):
        b.merge(S.bevel_box(0.16, 0.12, 0.6, 0.02, "gunmetal", (s * 0.36, 0.7, 0.06)))
        c.stick(s * 0.36, 0.76, 0.28, 0.12, tag, hands=s if c.hands != "none" else 0, lean=0.28, values=vals)
    c.pedals(0.0, 0.18, 0.62, ("pedals",), 0.13)
    c.seat("mech", 0.0, 0.55, -0.12, "_pilot")
    b.merge(box(0.4, 0.4, 0.4, "gunmetal", center=(0.0, 0.2, -0.12)))
    b.merge(box(1.0, 1.4, 0.5, c.paint, center=(0.0, 0.7, -0.95)))


def _suit(c):
    """Inside a helmet: the visor's rim close round the eyes, lit readings on its edge, the chin and the collar."""
    b = c.shell
    ey = c.eye[1]
    outline = []
    for i in range(24):                                                      # wide and low, the nose cut up into it
        a = 2 * PI * i / 24
        x, y = 0.185 * math.copysign(abs(math.cos(a)) ** 0.75,
                                     math.cos(a)), 0.105 * math.copysign(abs(math.sin(a)) ** 0.8, math.sin(a))
        outline.append((x, y + ey + 0.004 - (0.0 if y > 0 else 0.016 * (1 - abs(x) / 0.185) * -1)))
    bend = lambda p, k=1.0, z=0.0: (p[0] * k, ey + (p[1] - ey) * k, 0.165 - 1.6 * p[0] ** 2 * k + z)  # noqa: E731
    n = len(outline)
    b.merge(_rail([bend(p) for p in outline], 0.008, "rubber", 6, closed=True))
    for i in range(n):                                                       # rings from the visor back round the head
        p, q = outline[i], outline[(i + 1) % n]
        for (k0, z0), (k1, z1), mat in (((1.0, 0.0), (1.1, 0.02), "gunmetal"), ((1.1, 0.02), (1.22, -0.05), c.paint),
                                        ((1.0, 0.002), (1.12, -0.06), "suede_black"),
                                        ((1.12, -0.06), (1.05, -0.3), "suede_black")):
            quad = [bend(p, k0, z0), bend(q, k0, z0), bend(q, k1, z1), bend(p, k1, z1)]
            if mat == "suede_black":
                mid = [sum(v[j] for v in quad) / 4 for j in range(3)]
                b.poly(quad, mat, outward=(mid[0] * 3, ey + (mid[1] - ey) * 3, mid[2]))
            else:
                b.poly(quad, mat, outward=(0.0, ey, -0.6))
    back = [bend(p, 1.05, -0.3) for p in outline]
    b.poly(back, "suede_black", outward=(0.0, ey, -9.0))
    # readings on the lower rim, one each side, tilted to the eyes
    for s, name, mat in ((1, "status", "screen_status"), (-1, "radar", "radar_screen")):
        p = c.panel(name, (s * 0.112, ey - 0.071, 0.128), 0.056, 0.042, "gunmetal", 0.45, s * 0.5, 0.006)
        p.screen(name, 0.0, 0.0, 0.046, 0.034, mat, rim=0.003)
    p = c.panel("chin", (0.0, ey - 0.083, 0.142), 0.105, 0.022, "gunmetal", 0.6, 0.0, 0.006)
    p.bar("power", 0.0, 0.005, 0.09, 0.005, 10, ("red", "amber", "green", "blue"))
    p.bar("hull", 0.0, -0.005, 0.09, 0.005, 10, ("red", "amber", "green", "green"))
    q = c.panel("brow", (0.0, ey + 0.093, 0.15), 0.13, 0.014, "gunmetal", -0.6, 0.0, 0.006)
    for k, (value, col) in enumerate((("warn", "red"), ("lock", "amber"), ("shield_up", "blue"), ("radio", "green"))):
        q.lamp(value, -0.045 + k * 0.03, 0.0, 0.0045, col)
    h = c.part("hud_ring", (0.0, ey, 0.4))                                   # an aiming mark out ahead
    h.merge(S.plate(S.circle(0.017, 20), 0.0008, "hud_glow", holes=[S.circle(0.0162, 20)]))
    for a in range(4):
        h.merge(box(0.007, 0.001, 0.0008, "hud_glow", center=(0.0235, 0.0, 0.0)), rot_z(a * PI / 2))
    # the collar and the shoulders below
    b.merge(_rail([(x, 0.12, z - 0.02) for x, z, _ in _circle3(0.17, 16)], 0.03, "gunmetal", 7, closed=True))
    for s in (-1, 1):
        b.merge(S.bevel_box(0.34, 0.24, 0.36, 0.07, c.paint, (s * 0.42, 0.0, 0.02)))
    b.merge(S.bevel_box(0.5, 0.2, 0.3, 0.06, c.paint, (0.0, 0.0, 0.12)))
    b.merge(box(0.4, 0.02, 0.4, "suede_black", center=(0.0, 0.0, 0.0)))


def _titan(c):
    b = c.shell
    b.merge(box(5.0, 0.08, 4.4, "space_floor", center=(0.0, -0.04, -0.4)))
    b.merge(cylinder(1.1, 1.0, 0.2, "bulkhead", 20, "y", (0.0, 0.1, -0.1), cap_mats=("bulkhead", "grate_floor")))
    # a great pane ahead, clear of posts to aim through, and one each side, in a heavy brow
    b.merge(S.sweep([(-0.76, 1.05, 1.86), (0.76, 1.05, 1.86), (0.84, 2.82, 1.7), (-0.84, 2.82, 1.7)],
                    S.rect(0.18, 0.22), "gunmetal", closed=True))
    for s in (-1, 1):
        pane = [(0.94, 1.06, 1.79), (2.35, 1.1, 1.35), (2.45, 2.55, 1.2), (1.02, 2.79, 1.62)]
        pts = [(s * x, y, z) for x, y, z in pane]
        b.merge(S.sweep(pts, S.rect(0.18, 0.22), "gunmetal", closed=True))
        b.merge(hexa([(s * 0.0, 0.0, 2.05), (s * 2.5, 0.0, 1.35), (s * 2.6, 0.0, 1.5), (0.0, 0.0, 2.2),
                      (s * 0.0, 1.05, 2.05), (s * 2.5, 1.1, 1.35), (s * 2.6, 1.1, 1.5), (0.0, 1.05, 2.2)],
                      {"default": c.paint, "back": "bulkhead"}))
        b.merge(hexa([(0.0, 2.85, 1.9), (s * 2.5, 2.55, 1.2), (s * 2.6, 2.5, 1.6), (0.0, 2.8, 2.3),
                      (0.0, 3.3, 1.8), (s * 2.5, 3.3, 1.1), (s * 2.6, 3.3, 1.6), (0.0, 3.3, 2.3)],
                      {"default": c.paint, "back": "bulkhead"}))
        b.merge(box(0.12, 3.3, 3.8, "bulkhead", center=(s * 2.55, 1.65, -0.7)))
        b.merge(_rail([(s * 2.4, 3.1, -2.2), (s * 2.4, 3.1, 0.9)], 0.07, "pipe_run", 8))
        b.merge(_rail([(s * 2.42, 0.1, -1.0), (s * 2.3, 1.6, -0.9), (s * 1.6, 3.2, -0.8)], 0.07, "cable_bundle", 8))
    b.merge(box(5.1, 0.1, 4.0, {"default": c.paint, "bottom": "bulkhead"}, center=(0.0, 3.35, -0.7)))
    b.merge(box(5.1, 3.3, 0.1, "bulkhead", center=(0.0, 1.65, -2.6)))
    r = c.part("core", (0.0, 1.7, -2.5))
    r.merge(cylinder(0.5, 0.5, 0.08, "reactor_core", 20, "z"))
    # the pilot's ring of displays
    (cy, cz), tilt, long_ = (1.32, 0.82), 0.5, 0.36
    p = c.panel("panel", (0.0, cy, cz), 0.86, long_, "panel_black", tilt, 0.0, 0.07, bevel=0.02)
    p.screen("status", -0.27, 0.0, 0.24, 0.27, "screen_status")
    p.screen("radar", 0.0, 0.03, 0.23, 0.22, "radar_screen")
    p.dial("speed", 0.2, 0.07, 0.058, "dial_lit", 40.0, "gunmetal", "lamp_amber")
    p.dial("power", 0.34, 0.07, 0.058, "dial_lit", 1.0, "gunmetal", "lamp_amber")
    p.bar("hull", 0.27, -0.045, 0.24, 0.025, 12, ("red", "amber", "green", "green"))
    p.bar("heat", 0.27, -0.09, 0.24, 0.025, 12)
    p.lamp("warn", -0.04, -0.12, 0.012, "red")
    p.lamp("lock", 0.04, -0.12, 0.012, "amber")
    for s, name, mat in ((1, "target", "screen_target"), (-1, "map", "screen_map")):
        q = c.panel(f"side_{name}", (s * 0.78, cy + 0.02, 0.56), 0.6, 0.42, "gunmetal", tilt * 0.7, s * 0.75, 0.06,
                    bevel=0.02)
        q.screen(name, 0.0, 0.0, 0.52, 0.34, mat, rim=0.016)
        b.merge(_beam((s * 0.8, 0.1, 0.62), (s * 0.78, cy - 0.12, 0.62), 0.1, 0.08, "gunmetal"))
    b.merge(_beam((0.0, 0.1, 0.92), (0.0, cy - 0.1, 0.88), 0.16, 0.1, "gunmetal"))
    # harness arms: the pilot's own arms drive the titan's
    for s, tag, vals in ((1, "_left", ("strafe", "walk")), (-1, "_right", ("roll_stick", "pitch_stick"))):
        b.merge(S.bevel_box(0.2, 0.14, 0.72, 0.03, "gunmetal", (s * 0.42, 1.14, 0.02)))
        b.merge(_beam((s * 0.46, 0.2, -0.3), (s * 0.44, 1.08, -0.1), 0.12, 0.1, "gunmetal"))
        c.stick(s * 0.42, 1.21, 0.28, 0.13, tag, hands=s if c.hands != "none" else 0, lean=0.3, values=vals)
    c.seat("mech", 0.0, 1.05, -0.12, "_pilot")
    b.merge(cylinder(0.16, 0.26, 0.7, "gunmetal", 12, "y", (0.0, 0.55, -0.15)))
    ops = c.panel("ops", (-2.3, 1.2, -0.7), 0.0, 0.0, yaw=-PI / 2)
    ops.block(0.0, 0.0, 1.5, 0.8, 0.12, "panel_grey")
    ops.picture(-0.4, 0.0, 0.6, 0.6, "button_pad", 0.125)
    ops.picture(0.35, 0.0, 0.6, 0.6, "switch_row", 0.125)


# --------------------------------------------------------------------------- spacecraft

def spacecraft(variant="starfighter", seed=0, paint="auto", hands="auto"):
    """The flight deck of a starfighter, a shuttle or a freighter."""
    default = {"starfighter": "car_white", "shuttle": "hull_plate", "freighter": "hull_plate_dark"}[variant]
    eye = {"starfighter": (0.0, 1.16, 0.0), "shuttle": (0.55, 1.32, 0.0), "freighter": (0.0, 1.45, 0.0)}[variant]
    others = ("car_white", "car_silver", "car_red", "hull_plate", "hull_plate_dark")
    c = Cab("spacecraft", variant, seed, eye, {"starfighter": 2.0, "shuttle": 4.0, "freighter": 8.0}[variant],
            _paint(paint, default, seed, others),
            {"starfighter": "glove_black", "shuttle": "glove_white"}.get(variant,
                                                                         "skin_deep") if hands == "auto" else hands,
            look=-0.16, fov=72.0)
    c.sleeve = {"starfighter": "car_orange", "shuttle": "white_paint"}.get(variant, "cloth_brown")
    {"starfighter": _starfighter, "shuttle": _shuttle, "freighter": _freighter}[variant](c)
    return c.done()


def _starfighter(c):
    b = c.shell
    ey = c.eye[1]
    sill = ey - 0.2
    b.merge(box(1.1, 0.03, 2.2, "grate_floor", center=(0.0, -0.015, -0.1)))
    for s in (-1, 1):
        b.merge(hexa([(s * 0.52, 0.0, -1.2), (s * 0.62, 0.0, -1.2), (s * 0.5, 0.0, 1.05), (s * 0.4, 0.0, 1.05),
                      (s * 0.5, sill, -1.2), (s * 0.62, sill, -1.2), (s * 0.44, sill, 1.05), (s * 0.34, sill, 1.05)],
                     {"default": c.paint, ("right" if s > 0 else "left"): "bulkhead"}))
        # canopy struts: from the nose up over the head, and a hoop's leg each side
        b.merge(_rail([(s * 0.36, sill, 1.02), (s * 0.3, ey + 0.2, 0.62), (s * 0.24, ey + 0.4, 0.05),
                       (s * 0.26, ey + 0.38, -0.8)], 0.024,
                      "gunmetal", 6))
        b.merge(_rail([(s * 0.52, sill, 0.05), (s * 0.44, ey + 0.2, 0.05), (s * 0.24, ey + 0.4, 0.05)], 0.024,
                      "gunmetal", 6))
        b.merge(box(0.06, 0.03, 2.2, "gunmetal", center=(s * 0.48, sill + 0.01, -0.1)))
        # engines and wing guns out to the sides
        b.merge(cylinder(0.42, 0.5, 2.6, c.paint, 14, "z", (s * 1.7, 0.45, -1.3)))
        b.merge(cylinder(0.43, 0.43, 0.2, "car_red", 14, "z", (s * 1.7, 0.45, 0.1)))
        b.merge(hexa([(s * 0.6, 0.35, -1.8), (s * 1.4, 0.35, -1.8), (s * 1.4, 0.35, -0.3), (s * 0.6, 0.35, 0.3),
                      (s * 0.6, 0.5, -1.8), (s * 1.4, 0.5, -1.8), (s * 1.4, 0.5, -0.4), (s * 0.6, 0.48, 0.2)], c.paint))
        b.merge(cylinder(0.06, 0.05, 3.2, "gunmetal", 10, "z", (s * 2.3, 0.4, 0.9)))
        b.merge(hexa([(s * 2.05, 0.36, -1.9), (s * 3.3, 0.2, -2.3), (s * 3.3, 0.2, -1.2), (s * 2.05, 0.36, -0.4),
                      (s * 2.05, 0.48, -1.9), (s * 3.3, 0.26, -2.3), (s * 3.3, 0.26, -1.2), (s * 2.05, 0.46, -0.5)],
                      c.paint))
    _nose(c, 0.55, 1.02, 3.9, 0.46, 0.42, 0.12, c.paint, 0.25, sides=10)
    b.merge(_rail([(-0.24, ey + 0.4, 0.05), (0.24, ey + 0.4, 0.05)], 0.024, "gunmetal", 6))
    b.merge(box(1.2, ey + 0.3, 0.06, "bulkhead", center=(0.0, (ey + 0.3) / 2, -1.2)))
    b.merge(_slab([(0.38, sill + 0.01, 0.56), (-0.38, sill + 0.01, 0.56), (-0.34, sill, 1.04), (0.34, sill, 1.04)],
                  0.02, "suede_black"))
    p = c.panel("panel", (0.0, 0.79, 0.6), 0.76, 0.35, "panel_black", 0.12, 0.0, 0.05, bevel=0.01)
    p.screen("target", 0.0, 0.055, 0.2, 0.19, "screen_target")
    p.screen("status", -0.225, 0.075, 0.15, 0.15, "screen_status")
    p.screen("map", 0.225, 0.075, 0.15, 0.15, "star_chart")
    p.dial("speed", -0.25, -0.085, 0.05, "dial_lit", 300.0, "gunmetal", "lamp_amber")
    p.dial("power", 0.25, -0.085, 0.05, "dial_lit", 1.0, "gunmetal", "lamp_amber")
    p.bar("shield", 0.0, -0.075, 0.28, 0.018, 12, ("red", "amber", "blue", "blue"))
    p.bar("hull", 0.0, -0.105, 0.28, 0.018, 12, ("red", "amber", "green", "green"))
    p.bar("heat", 0.0, -0.135, 0.28, 0.018, 12)
    p.lamp("lock", -0.125, 0.16, 0.009, "red")
    p.lamp("warn", 0.125, 0.16, 0.009, "amber")
    for s in (-1, 1):
        q = c.panel(f"console_{'l' if s > 0 else 'r'}", (s * 0.37, 0.72, 0.02), 0.22, 0.8, "panel_black",
                    PI / 2 - 0.06, 0.0, 0.25)
        q.picture(0.0, 0.29, 0.18, 0.15, "button_pad")
        q.picture(0.0, -0.1, 0.18, 0.18, "switch_row")
        q.picture(0.0, -0.29, 0.18, 0.15, "button_pad")
    _hud(c, (0.0, ey, 0.66), 0.2, 0.15, ey - 0.16, "hud_amber")
    c.stick(-0.37, 0.73, 0.2, 0.12, hands=-1 if c.hands != "none" else 0, lean=0.25)
    c.lever("throttle", 0.37, 0.73, 0.18, 0.11, 0.5, hands=1 if c.hands != "none" else 0, bar=0.09, grip=0.024)
    c.pedals(0.0, 0.2, 0.9, ("pedals",))
    c.seat("ejection", 0.0, 0.42, -0.14, "_pilot")


def _shuttle(c):
    b = c.shell
    ex = c.eye[0]
    _room(c, 2.1, 1.05, 0.62, -1.4, 1.02, 1.64, 1.88, wall="bulkhead", lining="bulkhead", floor="space_floor",
          posts=(-0.36, 0.36), side_sill=1.08, side_posts=(0.1,), post="gunmetal", post_w=0.1)
    _nose(c, 0.45, 1.08, 3.3, 1.05, 0.55, 0.2, c.paint, 0.2)
    b.merge(_slab([(1.0, 1.03, 0.62), (-1.0, 1.03, 0.62), (-1.0, 1.01, 1.06), (1.0, 1.01, 1.06)], 0.02, "suede_black"))
    p = c.panel("panel", (0.0, 0.84, 0.68), 2.02, 0.36, "panel_grey", 0.12, 0.0, 0.05)
    for s, tag in ((-1, ""), (1, "_2")):
        p.screen(f"flight{tag}", s * ex - 0.12, 0.03, 0.21, 0.21, "screen_flight")
        p.screen(f"map{tag}", s * ex + 0.12, 0.03, 0.21, 0.21, "star_chart")
        p.picture(s * ex, -0.135, 0.42, 0.055, "button_pad")
        p.picture(s * 0.92, 0.0, 0.14, 0.28, "breaker_panel")
    p.screen("engine", 0.0, 0.06, 0.24, 0.17, "screen_engine")
    p.horizon(0.205, 0.105, 0.034)
    p.dial("speed", 0.205, 0.01, 0.034, "dial_lit", 300.0, "gunmetal", "lamp_amber")
    p.dial("fuel", 0.205, -0.08, 0.034, "dial_lit", 1.0, "gunmetal", "lamp_amber")
    p.lamp("warn", -0.06, -0.08, 0.01, "red")
    p.lamp("lock", 0.0, -0.08, 0.01, "amber")
    p.lamp("gear_down", 0.06, -0.08, 0.01, "green")
    q = c.panel("pedestal", (0.0, 0.66, 0.2), 0.36, 0.8, "panel_black", 1.42, 0.0, 0.5)
    q.picture(0.0, -0.24, 0.3, 0.24, "button_pad")
    for k, x in enumerate((0.05, -0.05)):
        c.lever("throttle", x, 0.62, 0.3, 0.18, 0.45, tag=f"_{k + 1}", bar=0.055, knob="car_orange", grip=0.02)
    o = c.panel("overhead", (0.0, 1.78, 0.05), 1.0, 0.7, "panel_grey", 3 * PI / 2 - 0.45, 0.0, 0.05)
    for x in (-0.33, 0.0, 0.33):
        for y in (-0.17, 0.17):
            o.picture(x, y, 0.29, 0.29, ("switch_row", "button_pad", "breaker_panel")[int(x * 3 + y * 6 + 2) % 3])
    c.yoke(ex, 0.8, 0.42, mat="gunmetal")
    c.yoke(-ex, 0.8, 0.42, "_2", hands=False, mat="gunmetal")
    c.pedals(ex, 0.2, 0.85, ("pedals",))
    for x, tag in ((ex, "_pilot"), (-ex, "_copilot")):
        c.seat("pilot", x, 0.6, -0.12, tag)
        b.merge(box(0.36, 0.42, 0.4, "gunmetal", center=(x, 0.21, -0.12)))


def _freighter(c):
    b = c.shell
    _room(c, 3.0, 1.35, 0.95, -1.6, 0.92, 2.05, 2.3, wall="bulkhead", lining="bulkhead", floor="grate_floor",
          posts=(-0.95, -0.32, 0.32, 0.95), side_sill=1.0, side_posts=(0.35, -0.6), post="gunmetal", post_w=0.09)
    b.merge(hexa([(-2.6, -1.2, 1.5), (2.6, -1.2, 1.5), (1.9, -1.2, 9.0), (-1.9, -1.2, 9.0),
                  (-2.4, 0.2, 1.5), (2.4, 0.2, 1.5), (1.7, -0.5, 9.0), (-1.7, -0.5, 9.0)], c.paint))
    for k, (x, z) in enumerate(((-1.1, 3.0), (0.9, 4.2), (-0.5, 5.8), (1.0, 7.0))):
        b.merge(S.bevel_box(0.9, 0.35, 1.1, 0.06, "hull_plate" if k % 2 else "car_orange",
                            (x, 0.2 - (z - 1.5) * 0.09, z)))
    (cy, cz), tilt, long_ = _console(c, -1.48, 1.48, 0.85, (0.72, 0.6), (0.92, 0.84), 1.34, "bulkhead", "dash_black")
    p = c.panel("panel", (0.0, cy, cz), 1.1, long_ * 0.95, "panel_black", tilt, 0.0, 0.02)
    p.screen("status", -0.4, 0.02, 0.24, 0.2, "screen_engine")
    p.screen("map", 0.0, 0.02, 0.34, 0.22, "star_chart")
    p.screen("target", 0.4, 0.02, 0.24, 0.2, "radar_screen")
    for value, x in (("speed", -0.225), ("fuel", 0.225)):
        p.dial(value, x, 0.055, 0.042, "dial_lit", 300.0 if value == "speed" else 1.0, "gunmetal", "lamp_amber")
    p.dial("power", -0.225, -0.05, 0.042, "dial_lit", 1.0, "gunmetal", "lamp_amber")
    p.compass(0.225, -0.05, 0.042)
    p.bar("hull", -0.4, -0.115, 0.24, 0.014, 10, ("red", "amber", "green", "green"))
    p.bar("shield", 0.4, -0.115, 0.24, 0.014, 10, ("red", "amber", "blue", "blue"))
    p.lamp("warn", -0.06, -0.12, 0.009, "red")
    p.lamp("lock", 0.0, -0.12, 0.009, "amber")
    p.lamp("gear_down", 0.06, -0.12, 0.009, "green")
    for s in (-1, 1):
        q = c.panel(f"wing_{'l' if s > 0 else 'r'}", (s * 0.98, cy, cz), 0.76, long_ * 0.95, "panel_grey", tilt, 0.0,
                    0.02)
        q.picture(-0.19, 0.0, 0.32, 0.26, "button_pad")
        q.picture(0.19, 0.0, 0.32, 0.26, "switch_row")
        b.merge(_rail([(s * 1.42, 2.15, -1.5), (s * 1.42, 2.15, 0.9)], 0.05, "pipe_run", 8))
        b.merge(box(0.7, 0.5, 0.5, "bulkhead", center=(s * 1.1, 0.25, -1.3)))
        c.seat("pilot", s * 1.0, 0.6, -0.5, "_l" if s > 0 else "_r")
        b.merge(cylinder(0.06, 0.09, 0.42, "gunmetal", 10, "y", (s * 1.0, 0.2, -0.5)))
    c.yoke(0.0, 0.84, 0.42, mat="gunmetal")
    c.lever("throttle", 0.36, 0.76, 0.52, 0.2, 0.5, bar=0.12, knob="car_orange", grip=0.024)
    b.merge(box(0.18, 0.76, 0.16, "bulkhead", center=(0.36, 0.38, 0.56)))
    c.lever("warp", -0.36, 0.76, 0.52, 0.2, 0.5, bar=0.12, knob="car_blue", grip=0.024)
    b.merge(box(0.18, 0.76, 0.16, "bulkhead", center=(-0.36, 0.38, 0.56)))
    c.seat("pilot", 0.0, 0.74, -0.12, "_pilot")
    b.merge(cylinder(0.08, 0.12, 0.55, "gunmetal", 12, "y", (0.0, 0.28, -0.12)))
    # something hung in the window
    # something hung in the window
    b.merge(sphere(0.05, "car_red", 5, 10, (0.3, 0.97, 1.05)))
    b.merge(_rail([(0.3, 1.01, 1.05), (0.32, 2.05, 0.97)], 0.003, "rope", 4))


# --------------------------------------------------------------------------- pieces by themselves

CONTROLS = ["wheel_road", "wheel_classic", "wheel_race", "wheel_formula", "wheel_truck", "wheel_helm", "wheel_yacht",
            "yoke",
            "stick", "lever", "pedals", "telegraph", "compass", "six_pack"]


def seat(variant="car", seed=0):
    """A seat by itself, standing on the floor."""
    m = Model(f"cockpit_seat_{variant}_{seed}", {"atlas": LAYOUT, "kind": "furniture"})
    mesh = _seat(variant)
    low = mesh.bounds()[0][1]
    m.add("seat", mesh, (0.0, -low, 0.0))
    asm.add_socket(m, "sit", (0.0, 0.0, 0.0), (0.0, 0.0, 1.0), part="seat")
    return m


def control(variant="wheel_road", seed=0, hands="none"):
    """One control by itself on a plain stand, moving as it does in a cockpit (the same drives)."""
    c = Cab("control", variant, seed, (0.0, 1.45, 0.0), 1.45, "car_red", hands if hands != "auto" else "glove_black")
    b = c.shell
    b.merge(box(0.5, 0.04, 0.5, "gunmetal", center=(0.0, 0.02, 0.6)))
    if variant.startswith("wheel_"):
        kind = variant[6:]
        r = {"truck": 0.235, "helm": 0.32, "yacht": 0.43, "formula": 0.14}.get(kind, 0.185)
        rim = {"classic": "rosewood", "helm": "rosewood", "race": "suede_black", "yacht": "leather"}.get(kind,
                                                                                                         "dash_black")
        spoke = {"helm": "rosewood", "yacht": "chrome"}.get(kind, "brushed_alu")
        b.merge(box(0.09, 1.0, 0.09, "gunmetal", center=(0.0, 0.52, 0.64)))
        c.wheel(kind, (0.0, 1.05, 0.46), 0.2, r, 1.7, 0.16, rim, spoke, "brass" if kind == "helm" else "dash_black")
    elif variant == "yoke":
        b.merge(box(0.3, 1.1, 0.12, "panel_grey", center=(0.0, 0.57, 0.72)))
        c.yoke(0.0, 1.0, 0.42)
    elif variant == "stick":
        b.merge(box(0.3, 0.4, 0.3, "panel_grey", center=(0.0, 0.24, 0.6)))
        c.stick(0.0, 0.45, 0.6, 0.35, hands=-1 if c.hands != "none" else 0)
    elif variant == "lever":
        b.merge(box(0.3, 0.6, 0.3, "panel_grey", center=(0.0, 0.34, 0.6)))
        c.lever("throttle", 0.0, 0.64, 0.6, 0.2, 0.5, bar=0.09, hands=1 if c.hands != "none" else 0)
    elif variant == "pedals":
        b.merge(box(0.45, 0.4, 0.05, "panel_grey", center=(0.0, 0.24, 0.8)))
        c.pedals(0.0, 0.2, 0.72)
    elif variant == "telegraph":
        _telegraph(c, 0.0, 0.6, 0.04)
    elif variant == "compass":
        b.merge(S.bevel_box(0.4, 0.9, 0.36, 0.03, "rosewood", (0.0, 0.49, 0.6)))
        _binnacle(c, (0.0, 1.03, 0.6), 0.14)
    else:
        b.merge(box(0.1, 0.8, 0.1, "gunmetal", center=(0.0, 0.42, 0.66)))
        p = c.panel("panel", (0.0, 1.0, 0.6), 0.52, 0.34, "panel_grey", 0.1)
        _flight_six(p, 0.0, 0.0, 0.066, 90.0)
    return c.done()


GRABS = ["flight_wheel", "throttle", "button", "button_panel", "switch", "switch_row", "dial", "handle", "screen",
         "touch_screen"]


def grab(variant="flight_wheel", seed=0, hands="none"):
    """Something made to be taken hold of or pressed by a hand in virtual reality, by itself: no stand, its back
    (+Z) goes on a wall or a console. meta["grips"] says where hands hold it: [{"part", "at", "way"}], and
    meta["pushes"] what a finger presses: [{"part", "at", "radius", "value"}]."""
    c = Cab("grab", variant, seed, (0.0, 0.25, -0.6), 0.25, "car_red", hands if hands != "auto" else "glove_black")
    grips, pushes = [], []

    def button(p, value, u, v, r=0.016, colour="red"):
        """A cap in a ring, that goes in as its value goes to 1."""
        p.bezel(u, v, r, "chrome", 0.3, 0.012, 14)
        p.disc(u, v, r, "dash_black", 0.001, 14)
        cap = c.part(f"button_{value}", p.at(u, v, 0.0), parent=p.name)
        cap.merge(cylinder(r * 0.9, r * 0.8, 0.012, f"lamp_{colour}", 14, "z", (0.0, 0.0, -0.007)))
        c.drive(value, f"button_{value}", "z", (0.0, 1.0), (0.0, 0.007), kind="slide")
        pushes.append({"part": f"button_{value}", "at": [0.0, 0.0, -0.013], "radius": round(r * 1.2, 4),
                       "value": value})

    def switch(p, value, u, v, colour="green"):
        """A toggle that tips up as its value goes to 1, with a lamp over it."""
        p.block(u, v, 0.032, 0.055, 0.004, "gunmetal")
        x, y, _ = p.at(u, v)
        p.mesh.merge(cylinder(0.009, 0.008, 0.008, "steel", 6, "z", (x, y, -0.008)))
        t = c.part(f"switch_{value}", p.at(u, v, 0.010), parent=p.name)
        t.merge(cylinder(0.0055, 0.0035, 0.03, "chrome", 8, "z", (0.0, 0.0, -0.014)))
        c.drive(value, f"switch_{value}", "x", (0.0, 1.0), (-0.42, 0.42))
        p.lamp(value, u, v + 0.022, 0.004, colour)
        pushes.append({"part": f"switch_{value}", "at": [0.0, 0.0, -0.028], "radius": 0.018, "value": value})

    if variant == "flight_wheel":
        c.shell.merge(S.bevel_box(0.24, 0.088, 0.03, 0.008, "dash_black", (0.0, 0.0, 0.3)))
        shift = c.part("wheel_shift")                                     # from side to side, in and out, and round
        shift.merge(cylinder(0.034, 0.034, 0.07, "gunmetal", 12, "z", (0.0, 0.0, 0.25)))
        slide = c.part("wheel_slide", parent="wheel_shift")
        slide.merge(cylinder(0.02, 0.02, 0.27, "chrome", 10, "z", (0.0, 0.0, 0.15)))
        w = c.part("wheel", parent="wheel_slide")
        w.merge(S.bevel_box(0.12, 0.08, 0.045, 0.012, "dash_black"))
        p = Panel(c, "display", c.part("display", (0.0, 0.0, -0.0215), parent="wheel"))
        p.screen("wheel", 0.0, 0.0, 0.07, 0.036, "screen_target", "gunmetal", 0.004)
        for s in (-1, 1):
            w.merge(_rail([(s * 0.045, -0.012, 0.0), (s * 0.1, -0.034, 0.0), (s * 0.15, -0.058, 0.0)], 0.012,
                          "dash_black", 8))
            w.merge(_rail([(s * 0.15, -0.066, 0.0), (s * 0.159, -0.02, 0.0), (s * 0.158, 0.05, 0.0),
                           (s * 0.15, 0.08, 0.0)], 0.017, "rubber", 9))
            w.merge(S.bevel_box(0.04, 0.026, 0.044, 0.008, "dash_black", (s * 0.15, 0.09, 0.0)))
            w.merge(box(0.012, 0.024, 0.012, "steel", center=(s * 0.153, 0.058, 0.021)))
            side = "left" if s > 0 else "right"
            for k, colour in ((-1, "red"), (1, "blue")):
                name = f"thumb_{side}_{'a' if k < 0 else 'b'}"
                b = c.part(name, (s * 0.15 + k * 0.009, 0.103, -0.006), parent="wheel")
                b.merge(cylinder(0.0055, 0.0045, 0.006, f"lamp_{colour}", 8, "y", (0.0, 0.002, 0.0)))
                c.drive(name, name, "y", (0.0, 1.0), (0.0, -0.004), kind="slide")
            grips.append({"part": "wheel", "at": [round(s * 0.159, 4), 0.005, 0.0], "way": [0.0, 1.0, 0.0]})
            c.hand("wheel", (s * 0.159, 0.005, 0.0), s, steady=("roll_stick", 1.1))
        c.drive("roll_stick", "wheel", "z", (-1.0, 1.0), (-1.1, 1.1))
        c.drive("shift_stick", "wheel_shift", "x", (-1.0, 1.0), (0.05, -0.05), kind="slide")
        c.drive("pitch_stick", "wheel_slide", "z", (-1.0, 1.0), (0.07, -0.07), kind="slide")
    elif variant == "throttle":
        c.shell.merge(S.bevel_box(0.11, 0.06, 0.23, 0.01, "panel_grey", (0.0, -0.03, 0.0)))
        c.shell.merge(box(0.02, 0.004, 0.19, "dash_black", center=(0.0, 0.001, 0.0)))
        for i in range(9):
            c.shell.merge(box(0.014 if i % 4 else 0.022, 0.003, 0.004, "white_paint",
                              center=(-0.036, 0.001, -0.08 + 0.02 * i)))
        lv = c.lever("throttle", 0.0, -0.06, 0.0, 0.18, 0.5, bar=0.1, hands=1 if c.hands != "none" else 0, grip=0.025)
        for s in (-1, 1):                                                 # a trigger and two buttons, either hand's
            lv.merge(box(0.024, 0.012, 0.014, "steel", center=(s * 0.032, 0.178, 0.023)))
            lv.merge(S.bevel_box(0.026, 0.046, 0.044, 0.008, "dash_black", (s * 0.062, 0.182, 0.0)))
            side = "left" if s > 0 else "right"
            for k, colour in ((-1, "red"), (1, "blue")):
                name = f"thumb_{side}_{'a' if k < 0 else 'b'}"
                b = c.part(name, (s * 0.062, 0.182 - k * 0.009, -0.022), parent="lever_throttle")
                b.merge(cylinder(0.0055, 0.0045, 0.006, f"lamp_{colour}", 8, "z", (0.0, 0.0, -0.002)))
                c.drive(name, name, "z", (0.0, 1.0), (0.0, 0.004), kind="slide")
        grips.append({"part": "lever_throttle", "at": [0.0, 0.18, 0.0], "way": [1.0, 0.0, 0.0]})
    elif variant == "handle":
        for s in (-1, 1):
            c.shell.merge(box(0.034, 0.046, 0.01, "gunmetal", center=(s * 0.085, 0.0, -0.005)))
            c.shell.merge(_rail([(s * 0.085, 0.0, -0.008), (s * 0.085, 0.0, -0.036), (s * 0.072, 0.0, -0.05)], 0.0095,
                                "chrome", 8))
        c.shell.merge(cylinder(0.0105, 0.0105, 0.15, "chrome", 10, "x", (0.0, 0.0, -0.05)))
        c.shell.merge(cylinder(0.015, 0.015, 0.12, "rubber", 10, "x", (0.0, 0.0, -0.05)))
        grips.append({"part": "shell", "at": [0.0, 0.0, -0.05], "way": [1.0, 0.0, 0.0]})
        c.hand("shell", (0.0, 0.0, -0.05), 1, rot_z(PI / 2))
    elif variant in ("screen", "touch_screen"):
        big = variant == "touch_screen"
        w, h = (0.42, 0.3) if big else (0.2, 0.14)
        p = c.panel("panel", (0.0, 0.0, 0.0), w + 0.05, h + 0.05, "dash_black", depth=0.02, bevel=0.006)
        p.screen("main", 0.0, 0.0, w, h, "screen_map" if big else "screen_status", "gunmetal", 0.008)
        c.shell.merge(_rail([(0.0, -h * 0.15, 0.03), (0.0, -h * 0.3, 0.08), (0.0, -h / 2 - 0.09, 0.1)], 0.013, "steel",
                            8))
        c.shell.merge(cylinder(0.03, 0.03, 0.014, "gunmetal", 12, "y", (0.0, -h / 2 - 0.095, 0.1)))
        if big:
            for k, colour in enumerate(("green", "amber", "red")):
                p.lamp("power", (k - 1) * 0.02, -h / 2 - 0.0165, 0.003, colour, 0.2 + 0.3 * k, f"power_{k + 1}")
    else:
        size = {"button_panel": (0.2, 0.13), "switch_row": (0.24, 0.08), "dial": (0.08, 0.08)}.get(variant,
                                                                                                    (0.06, 0.08))
        p = c.panel("panel", (0.0, 0.0, 0.0), *size, "panel_grey", depth=0.012, bevel=0.003)
        if variant == "button":
            button(p, "press", 0.0, 0.0, 0.019)
        elif variant == "button_panel":
            for i, colour in enumerate(("red", "amber", "green", "blue", "green", "amber")):
                button(p, f"press_{i + 1}", (i % 3 - 1) * 0.06, 0.028 - 0.056 * (i // 3), 0.016, colour)
        elif variant == "switch":
            switch(p, "flick", 0.0, 0.0)
        elif variant == "switch_row":
            for i in range(5):
                switch(p, f"flick_{i + 1}", (i - 2) * 0.044, 0.0, ("green", "green", "amber", "green", "red")[i])
        else:
            for i in range(11):
                a = -SWEEP + 2 * SWEEP * i / 10
                p.block(math.sin(a) * 0.032, math.cos(a) * 0.032, 0.003, 0.003, 0.002, "white_paint")
            k = c.part("knob", p.at(0.0, 0.0, 0.0), parent="panel")
            k.merge(cylinder(0.024, 0.021, 0.022, "gunmetal", 14, "z", (0.0, 0.0, -0.011)))
            k.merge(box(0.003, 0.016, 0.002, "white_paint", center=(0.0, 0.011, -0.023)))
            c.drive("turn", "knob", "z", (0.0, 1.0), (-SWEEP, SWEEP))
            pushes.append({"part": "knob", "at": [0.0, 0.0, -0.022], "radius": 0.028, "value": "turn"})
    c.m.meta["grips"], c.m.meta["pushes"] = grips, pushes
    return c.done()


# --------------------------------------------------------------------------- driving them

def values(model):
    """The names of the values a cockpit shows or moves with."""
    return sorted({d["value"] for d in model.meta["drives"]})


def scales(model):
    """{value: (from, to)}: the ends of each value's scale (what a dial goes up to, how far a lever goes)."""
    out = {}
    for d in model.meta["drives"]:
        lo, hi = sorted(d["in"])
        a, b = out.get(d["value"], (lo, hi))
        out[d["value"]] = (min(a, lo), max(b, hi))
    return out


def state(model, values=None, **more):
    """{part: how far it has moved} (radians or metres along its joint's axis) for the values given, by the
    model's drives; values it has no use for are passed over, and parts of values not given stay as built."""
    given = {**(values or {}), **more}
    out = {}
    for d in model.meta["drives"]:
        v = given.get(d["value"])
        if v is None:
            continue
        (i0, i1), (o0, o1) = d["in"], d["out"]
        f = (float(v) - i0) / (i1 - i0)
        f = f % 1.0 if d["wrap"] else min(max(f, 0.0), 1.0)
        out[d["part"]] = o0 + (o1 - o0) * f
    return out


def _demo(model, t):
    """Every value at once, busy: t from 0 to 1 is one turn."""
    w = 2 * PI * t
    out = {}
    for k, (name, (lo, hi)) in enumerate(sorted(scales(model).items())):
        f = 0.5 + 0.4 * math.sin(w + k * 0.9)
        out[name] = lo + (hi - lo) * f
    out.update({n: 0.5 * math.sin(w) for n in ("steer", "roll_stick", "roll")})
    out.update({n: 0.3 * math.cos(w) for n in ("pitch_stick", "pitch")})
    out["heading"] = 0.6 * math.sin(w)
    out["spin"] = 2 * PI * t
    return out


def _clips(builder):
    def clips(variant, seed, **params):
        """idle; work: everything that moves, moving."""
        models = []
        for i in range(12):
            m = builder(variant, seed, **params)
            models.append(asm.pose(m, state(m, _demo(m, i / 12))))
        return {"idle": {"models": [builder(variant, seed, **params)], "fps": 1, "loop": True, "rigid": True},
                "work": {"models": models, "fps": 8, "loop": True, "rigid": True}}
    return clips


SUITS = {  # vehicles of the other kits: their asset, and the cockpit for each variant ("*": any other)
    "racing/car": {"touring": ("car", "gt"), "*": ("car", None)},
    "city/car": {"van": ("truck", "lorry"), "bus": ("truck", "bus"), "school_bus": ("truck", "bus"),
                 "truck": ("truck", "lorry"),
                 "fire_engine": ("truck", "lorry"), "ladder_truck": ("truck", "lorry"), "ambulance": ("truck", "lorry"),
                 "police_van": ("truck", "lorry"), "pickup": ("car", "offroad"), "*": ("car", "sedan")},
    "vehicles/truck": {"*": ("truck", "lorry")},
    "construction/machine": {"dump_truck": ("truck", "lorry"), "mixer_truck": ("truck", "lorry"),
                             "*": ("truck", "digger")},
    "military/vehicle": {"jeep": ("car", "offroad"), "truck": ("truck", "lorry"), "*": ("truck", "tank")},
    "rts/tank": {"*": ("truck", "tank")},
    "rts/plane": {"prop": ("aircraft", "tourer"), "bomber": ("aircraft", "airliner"), "*": ("aircraft", "fighter")},
    "rts/boat": {"submarine": ("boat", "submarine"), "*": ("boat", "trawler")},
    "aircraft/plane": {"highwing": ("aircraft", "light"), "floatplane": ("aircraft", "light"),
                       "flying_boat": ("aircraft", "light"),
                       "lowwing": ("aircraft", "tourer"), "biplane": ("aircraft", "biplane"),
                       "glider": ("aircraft", "glider"),
                       "fighter": ("aircraft", "fighter"), "*": ("aircraft", "airliner")},
    "aircraft/helicopter": {"*": ("aircraft", "helicopter")},
    "aircraft/lighter": {"airship": ("aircraft", "airship")},
    "steampunk/airship": {"*": ("aircraft", "airship")},
    "boats/boat": {"rib": ("boat", "speedboat"), "motor_yacht": ("boat", "speedboat"),
                   "hydrofoil": ("boat", "speedboat"),
                   "skimmer": ("boat", "speedboat"), "fishing": ("boat", "trawler"), "tug": ("boat", "trawler"),
                   "ferry": ("boat", "trawler"), "hovercraft": ("boat", "trawler"), "catamaran": ("boat", "yacht"),
                   "submarine": ("boat", "submarine"), "bioskiff": ("boat", "speedboat"), "junk": ("boat", "galleon")},
    "ship/boat": {"speedboat": ("boat", "speedboat"), "sailboat": ("boat", "yacht")},
    "sail/ship": {"longboat": None, "*": ("boat", "galleon")},
    "railway/loco": {"steam_tank": ("train", "steam"), "steam_express": ("train", "steam"),
                     "electric": ("train", "metro"),
                     "diesel_shunter": ("train", "diesel"), "diesel_mainline": ("train", "diesel")},
    "railway/train": {"local": ("train", "steam"), "express": ("train", "steam"), "electric": ("train", "metro"),
                      "*": ("train", "diesel")},
    "mech/walker": {"loader": ("mech", "loader"), "*": ("mech", "combat")},
    "armour/suit": {"*": ("mech", "suit")},
    "titan/colossus": {"*": ("mech", "titan")},
    "fleet/ship": {"fighter": ("spacecraft", "starfighter"), "scout": ("spacecraft", "starfighter"),
                   "gunship": ("spacecraft", "starfighter"), "courier": ("spacecraft", "shuttle"),
                   "shuttle": ("spacecraft", "shuttle"), "*": ("spacecraft", "freighter")},
}


def suits(vehicle, variant=None):
    """(asset id, variant, parameters) of the cockpit that goes with a vehicle: a built model, or an asset id and
    a variant. The paint is the vehicle's own when the atlas has it. None for what has no cockpit (a canoe)."""
    paint = None
    if not isinstance(vehicle, str):
        meta = vehicle.meta
        vehicle, variant = f"{meta.get('kit')}/{meta.get('asset')}", meta.get("variant")
        paint = meta.get("paint") or meta.get("scheme")
    table = SUITS.get(vehicle, {})
    got = table.get(variant, table.get("*"))
    if got is None:
        return None
    family, kind = got
    paint = paint if paint in PAINTS else f"mech_{paint}" if f"mech_{paint}" in PAINTS else None
    return f"cockpit/{family}", kind or variant, {"paint": paint} if paint else {}


_PARAMS = {"paint": Param("auto", choices=["auto", *PAINTS], doc="what shows of the outside"),
           "hands": Param("auto", choices=HANDS, doc="gloves or skin on the controls")}

for _name, _builder, _variants, _tags, _doc in (
        ("car", car, list(CARS), ("car",), "A car from the driver's seat, its dials, wheel and pedals moving."),
        ("truck", truck, ["lorry", "bus", "digger", "tank"], ("truck",),
         "The cab of a lorry, a bus, a digger or a tank."),
        ("aircraft", aircraft, ["light", "tourer", "biplane", "fighter", "glider", "airliner", "helicopter", "airship"],
         ("aircraft", "air"), "A flight deck, with an artificial horizon, a compass and a propeller that turn."),
        ("boat", boat, ["speedboat", "trawler", "yacht", "galleon", "submarine"], ("boat", "sea"),
         "A boat's helm and the bow ahead."),
        ("train", train, ["steam", "diesel", "metro"], ("train",), "A locomotive's footplate or a train's cab."),
        ("mech", mech, ["combat", "loader", "suit", "titan"], ("mech",),
         "A mech's cockpit, a helmet's inside or a titan's head."),
        ("spacecraft", spacecraft, ["starfighter", "shuttle", "freighter"], ("space",), "A spacecraft's flight deck.")):
    register("cockpit", _name, _builder, _variants, tags=("cockpit", "interior", *_tags), layout=LAYOUT,
             clips=_clips(_builder), doc=_doc, params=_PARAMS)
register("cockpit", "seat", seat, SEATS, tags=("cockpit", "furniture", "seat"), layout=LAYOUT,
         doc="Drivers' and pilots' seats.")
register("cockpit", "control", control, CONTROLS, tags=("cockpit", "prop", "control"), layout=LAYOUT,
         clips=_clips(control),
         doc="Steering wheels, sticks, levers and instruments by themselves.",
         params={"hands": Param("none", choices=HANDS, doc="gloves or skin on the control")})
register("cockpit", "grab", grab, GRABS, tags=("cockpit", "prop", "control", "vr"), layout=LAYOUT,
         clips=_clips(grab),
         doc="Controls to take hold of or press by hand: a flight wheel, a throttle, buttons, switches, a dial, a "
             "handle and small screens.",
         params={"hands": Param("none", choices=HANDS, doc="gloves or skin on the control")})
