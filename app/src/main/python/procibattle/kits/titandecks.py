"""Inside a titan: walkable decks joined by a turbolift (atlas "ship").

  walkable/titan  one deck a model: bridge (the command chair on a dais
                  before a great viewport, flight and ops consoles), mess_hall
                  (benches, the galley), head (stalls, sinks under a mirror,
                  showers, lockers), engineering (the reactor in a grated pit,
                  engines, life support, fuel), weapons_control (fire-control
                  stations facing a wall of plots, the gunnery chief's desk,
                  lockers), war_room (a great plotting table, map walls),
                  quarters (bunk pods, lockers), medbay (med pods, a lab).
                  Every deck has a lift lobby at the stern (-z) with the
                  turbolift car open behind it.
  titan/chair     the command chair on its own.

Param titan: which machine the decks are in (bastion, paladin, warden,
seraph, ark, drake), for the trim colour and the size of the rooms.

meta["spots"]: "lift" (in the lobby, facing the bow), "car" (inside the
lift car: put the lift's controls here), "entrance" (= lift, or the chair
on the bridge), "chair" and "stand" (the bridge: the command seat, and
where whoever gets up from it stands), "crew" (where the crew work).
meta["titan_deck"]: {"deck", "titan", "name", "decks" (every stop, in
order), "size"}:

    m = registry.build("walkable/titan", "bridge", 0, titan="warden")
    m.meta["spots"]["chair"]          # [[x, y, z, yaw]] the command seat
    m.meta["titan_deck"]["decks"]     # the lift's stops
"""

import math
import random

from .. import assembly as asm
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, scale, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import spaceship as SS
from . import walkable as W

LAYOUT = "ship"
DECKS = ["bridge", "war_room", "weapons_control", "mess_hall", "quarters", "medbay", "head", "engineering"]
NAMES = {"bridge": "Bridge", "war_room": "War room", "weapons_control": "Weapons control", "mess_hall": "Mess hall",
         "quarters": "Quarters", "medbay": "Medbay", "head": "Head", "engineering": "Engineering"}
TITANS = ["bastion", "paladin", "warden", "seraph", "ark", "drake"]
# trim colour, room scale
STYLE = {"bastion": ("paint_yellow", 1.1), "paladin": ("brass", 0.9), "warden": ("paint_red", 1.0),
         "seraph": ("plastic_blue", 0.9), "ark": ("paint_orange", 1.25), "drake": ("hull_red", 1.0)}
HEIGHT = 4.6     # floor to ceiling
LOBBY = 5.0      # depth of the lift lobby
WALL = 0.3
CAR = (2.8, 2.6)  # lift car width, depth
DOOR = 3.0       # the lobby's doorway into the room


# --------------------------------------------------------------------------- pieces

def command_chair():
    """The command chair: a tall seat on a turning pedestal, armrest consoles,
    a hooped holo ring before it, a step up. Faces +z; y = 0 is the dais."""
    m = Mesh()
    m.merge(cylinder(0.5, 0.6, 0.25, "gunmetal", 16, "y", (0.0, 0.125, 0.0)))
    m.merge(cylinder(0.18, 0.18, 0.35, "chrome", 10, "y", (0.0, 0.42, 0.0)))
    m.merge(box(0.8, 0.18, 0.75, {"default": "gunmetal", "top": "leather_dark"}, center=(0.0, 0.66, 0.0)))
    m.merge(box(0.8, 1.15, 0.16, {"default": "gunmetal", "front": "leather_dark"}, center=(0.0, 1.3, -0.33),
                top=(0.85, 1.0)))
    m.merge(box(0.46, 0.3, 0.16, {"default": "gunmetal", "front": "leather_dark"}, center=(0.0, 2.04, -0.31)))
    for s in (-1, 1):
        m.merge(box(0.16, 0.5, 0.2, "gunmetal", center=(s * 0.48, 0.85, -0.2)))
        m.merge(box(0.22, 0.1, 0.72, {"default": "gunmetal", "top": "space_console"}, center=(s * 0.51, 1.12, 0.06)))
        m.merge(box(0.08, 0.16, 0.08, "lamp_amber" if s > 0 else "lamp_green", center=(s * 0.51, 1.22, 0.32)))
        m.merge(box(0.06, 0.12, 0.1, "chrome", center=(s * 0.42, 1.22, 0.3)))   # control sticks
    m.merge(box(0.6, 0.06, 0.3, "tread_plate", center=(0.0, 0.29, 0.55)))      # footrest
    # the holo ring on its arm, before the pilot's face
    m.merge(box(0.08, 0.9, 0.08, "gunmetal", center=(0.62, 0.7, 0.42)))
    m.merge(box(0.6, 0.06, 0.06, "gunmetal", center=(0.33, 1.15, 0.42)))
    ring = Mesh()
    for k in range(12):
        a = k * math.pi / 6
        ring.merge(box(0.2, 0.03, 0.02, "holo").transformed(
            compose(translate(math.cos(a) * 0.34, 1.55 + math.sin(a) * 0.34, 0.62), rot_x(0.0),
                    [[math.cos(a + math.pi / 2), -math.sin(a + math.pi / 2), 0, 0],
                     [math.sin(a + math.pi / 2), math.cos(a + math.pi / 2), 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])))
    m.merge(ring)
    m.merge(box(0.5, 0.36, 0.02, "radar_screen", center=(0.0, 1.55, 0.64)))
    return m


def toilet():
    """A wall-hung toilet (back to the wall, faces +z)."""
    m = Mesh()
    m.merge(box(0.4, 0.5, 0.16, "porcelain", center=(0.0, 0.75, 0.08)))
    m.merge(box(0.38, 0.32, 0.5, "porcelain", center=(0.0, 0.3, 0.38), top=(1.0, 1.0)))
    m.merge(box(0.4, 0.04, 0.52, "white_paint", center=(0.0, 0.48, 0.38)))
    m.merge(box(0.12, 0.08, 0.02, "chrome", center=(0.0, 1.05, 0.17)))
    return m


def washbasin():
    """A basin on a bracket under a mirror (back to the wall, faces +z)."""
    m = Mesh()
    m.merge(box(0.55, 0.16, 0.42, "porcelain", center=(0.0, 0.84, 0.23)))
    m.merge(box(0.44, 0.02, 0.32, "water", center=(0.0, 0.93, 0.24)))
    m.merge(box(0.05, 0.22, 0.05, "chrome", center=(0.0, 1.0, 0.07)))
    m.merge(box(0.05, 0.04, 0.14, "chrome", center=(0.0, 1.1, 0.13)))
    m.merge(box(0.1, 0.7, 0.1, "chrome", center=(0.0, 0.4, 0.08)))
    m.merge(box(0.6, 0.8, 0.03, {"default": "chrome", "front": "mirror"}, center=(0.0, 1.65, 0.02)))
    return m


def shower():
    """A shower stall open on +z: tiled sides and back, a head, a drain."""
    m = Mesh()
    m.merge(box(1.1, 2.3, 0.08, "bath_tile", center=(0.0, 1.15, 0.04)))
    for s in (-1, 1):
        m.merge(box(0.08, 2.3, 1.1, "bath_tile", center=(s * 0.51, 1.15, 0.55)))
    m.merge(box(1.02, 0.06, 1.0, "tile_dark", center=(0.0, 0.03, 0.55)))
    m.merge(box(0.16, 0.02, 0.16, "grate_floor", center=(0.0, 0.065, 0.55)))
    m.merge(cylinder(0.1, 0.1, 0.04, "chrome", 8, "z", (0.0, 2.0, 0.18)))
    m.merge(box(0.04, 0.04, 0.12, "chrome", center=(0.0, 2.0, 0.12)))
    m.merge(box(0.12, 0.12, 0.04, "chrome", center=(0.25, 1.2, 0.1)))
    return m


def stall():
    """A toilet stall: two side panels and a half-open door, the toilet inside
    against the back (+z open; back at z = 0)."""
    m = Mesh()
    for s in (-1, 1):
        m.merge(box(0.05, 2.0, 1.5, "plastic_grey", center=(s * 0.55, 1.15, 0.75)))
    door = box(0.75, 2.0, 0.04, "plastic_grey").transformed(compose(translate(0.53, 1.15, 1.5), rot_y(-1.1),
                                                                       translate(-0.375, 0.0, 0.0)))
    m.merge(door)
    m.merge(toilet().transformed(translate(0.0, 0.0, 0.0)))
    return m


def plotting_table():
    """The war room's great table: a holo top over a chart, the projector
    column rising out of it, a rail around."""
    m = Mesh()
    m.merge(box(5.0, 0.9, 2.8, {"default": "hull_plate_dark", "top": "star_chart"}, center=(0.0, 0.45, 0.0)))
    m.merge(box(5.2, 0.06, 3.0, "gunmetal", center=(0.0, 0.93, 0.0)))
    m.merge(box(4.8, 0.02, 2.6, "star_chart", center=(0.0, 0.97, 0.0)))
    m.merge(cylinder(0.25, 0.3, 0.5, "gunmetal", 12, "y", (0.0, 1.2, 0.0)))
    m.merge(cylinder(1.3, 0.2, 1.2, "holo", 16, "y", (0.0, 2.1, 0.0), cap_mats=("holo", "holo")))
    for x in (-2.4, 2.4):
        for z in (-1.3, 1.3):
            m.merge(box(0.1, 0.5, 0.1, "lamp_white", center=(x, 1.2, z)))
    return m


def plot_wall(w=6.0, h=2.6):
    """A wall of plots and screens (wall piece, its back at z = 0, facing +z)."""
    m = Mesh()
    m.merge(box(w, h + 0.3, 0.12, "hull_plate_dark", center=(0.0, 0.9 + h / 2, 0.06)))
    n = max(2, int(w // 2))
    for k in range(n):
        x = -w / 2 + (k + 0.5) * w / n
        mat = ("radar_screen", "star_chart", "screen", "chart_screen")[k % 4]
        m.merge(box(w / n - 0.2, h - 0.2, 0.03, mat, center=(x, 0.9 + h / 2, 0.135)))
    m.merge(box(w, 0.1, 0.2, "gunmetal", center=(0.0, 0.85, 0.1)))
    return m


def fire_station():
    """A fire-control station: a console with screens and a seat (faces +z,
    the screens before the seat)."""
    m = Mesh()
    m.merge(box(1.4, 0.8, 0.6, {"default": "hull_plate_dark", "top": "space_console"}, center=(0.0, 0.4, 0.6)))
    m.merge(box(1.2, 0.6, 0.06, {"default": "gunmetal", "back": "radar_screen", "front": "gunmetal"},
                center=(0.0, 1.15, 0.86)))
    m.merge(box(0.3, 0.12, 0.2, "paint_red", center=(0.45, 0.86, 0.55)))
    m.merge(SS.pilot_seat().transformed(translate(0.0, 0.0, -0.2)))
    return m


def bulkhead_pipes(length):
    """Pipes run along a wall (back at z = 0, along x)."""
    m = Mesh()
    for k, (y, r) in enumerate(((0.5, 0.12), (0.85, 0.08), (3.4, 0.16), (3.8, 0.1))):
        m.merge(cylinder(r, r, length, "pipe_run" if k % 2 == 0 else "galvanised", 8, "x", (0.0, y, r + 0.04)))
    for x in range(int(length // 2)):
        m.merge(box(0.12, 3.6, 0.06, "gunmetal", center=(-length / 2 + 1.0 + 2 * x, 2.1, 0.03)))
    return m


EXTRA = {"command_chair": command_chair, "toilet": toilet, "washbasin": washbasin, "shower": shower,
         "stall": stall, "plotting_table": plotting_table, "fire_station": fire_station}


def _piece(name):
    if name in EXTRA:
        return EXTRA[name]()
    return SS._piece(name).world_mesh()


# --------------------------------------------------------------------------- building the deck

class Deck:
    """The deck being built: its mesh, colliders, spots."""

    def __init__(self, name, w, d, trim):
        self.m = H.model(name, "interior", LAYOUT)
        self.mesh = Mesh()
        self.roof = Mesh()               # the ceiling and its lights: a part of its own, for cutaways
        self.w, self.d, self.trim = w, d, trim
        self.spots = {}
        self.x0, self.x1 = -w / 2, w / 2
        self.z0, self.z1 = -d / 2, d / 2
        self.room_z0 = self.z0 + LOBBY      # where the room starts, past the lobby wall

    def put(self, name, x, z, yaw=0.0, y=0.0, s=1.0, mesh=None):
        g = mesh if mesh is not None else _piece(name)
        self.mesh.merge(g.transformed(compose(translate(x, y, z), rot_y(yaw), scale(s))))

    def wall_piece(self, name, side, along, out=0.0, mesh=None, s=1.0):
        """A piece with its back to a wall of the room (n: the bow wall, e/w the sides), `along` the wall."""
        if side == "n":
            self.put(name, along, self.z1 - out, math.pi, mesh=mesh, s=s)
        elif side == "e":   # -x
            self.put(name, self.x0 + out, along, math.pi / 2, mesh=mesh, s=s)
        else:               # w: +x
            self.put(name, self.x1 - out, along, -math.pi / 2, mesh=mesh, s=s)

    def spot(self, key, x, z, yaw, y=0.0):
        self.spots.setdefault(key, []).append([round(x, 3), round(y, 3), round(z, 3), round(yaw, 4)])

    def collide(self, lo, hi):
        asm.box_collider(self.m, "body", lo, hi)


def _wall(dk, x0, z0, x1, z1, mats, y0=0.0, y1=HEIGHT):
    """A wall slab from (x0, z0) to (x1, z1) (axis-aligned), WALL thick, with a skirting."""
    lo = (min(x0, x1), y0, min(z0, z1))
    hi = (max(x0, x1), y1, max(z0, z1))
    c = ((lo[0] + hi[0]) / 2, (y0 + y1) / 2, (lo[2] + hi[2]) / 2)
    dk.mesh.merge(box(hi[0] - lo[0], y1 - y0, hi[2] - lo[2], mats, center=c))
    dk.collide(lo, hi)


def _shell(dk, rng, viewport=False):
    """Floor, ceiling and lights, outer walls (the bow wall a viewport on the
    bridge: the world outside through glass), the lobby wall with its doorway, the lift car behind the stern wall."""
    w, d, t = dk.w, dk.d, WALL
    x0, x1, z0, z1 = dk.x0, dk.x1, dk.z0, dk.z1
    m = dk.mesh
    # floor: the room's plates, a darker lobby, a trim band at the doorway
    m.merge(box(w, 0.2, d - LOBBY, {"top": "space_floor", "default": "bulkhead_dark"},
                center=(0.0, -0.1, (dk.room_z0 + z1) / 2)))
    m.merge(box(w, 0.2, LOBBY, {"top": "grate_floor", "default": "bulkhead_dark"},
                center=(0.0, -0.1, (z0 + dk.room_z0) / 2)))
    for sx, x in ((1, x0), (-1, x1)):       # the lobby lined in dark panels, the room's walls lighter
        m.merge(box(0.04, HEIGHT - 0.3, LOBBY - 0.3, "bulkhead_dark",
                    center=(x + sx * 0.02, 0.3 + (HEIGHT - 0.3) / 2, (z0 + dk.room_z0) / 2)))
    # ceiling and its light strips (inset into a frame so they sit clear of the tiles)
    dk.roof.merge(box(w + 2 * t, 0.2, d + 2 * t, {"bottom": "ceiling_tile", "default": "bulkhead_dark"},
                center=(0.0, HEIGHT + 0.1, 0.0)))
    for x in [x for x in (-w / 3, 0.0, w / 3)]:
        zs = dk.room_z0 + 1.0, z1 - 1.0
        dk.roof.merge(box(0.7, 0.08, zs[1] - zs[0], "gunmetal", center=(x, HEIGHT - 0.04, sum(zs) / 2)))
        dk.roof.merge(box(0.5, 0.02, zs[1] - zs[0] - 0.2, "light_panel", center=(x, HEIGHT - 0.09, sum(zs) / 2)))
    dk.roof.merge(box(0.6, 0.02, LOBBY - 1.5, "light_panel", center=(0.0, HEIGHT - 0.02, (z0 + dk.room_z0) / 2)))
    walls = {"default": "bulkhead"}
    # the sides
    _wall(dk, x0 - t, z0 - t, x0, z1 + t, walls)
    _wall(dk, x1, z0 - t, x1 + t, z1 + t, walls)
    # skirting and a trim stripe along the sides
    for s, x in ((1, x0), (-1, x1)):
        m.merge(box(0.06, 0.3, d, "bulkhead_dark", center=(x + s * 0.03, 0.15, 0.0)))
        m.merge(box(0.04, 0.12, d - LOBBY, dk.trim, center=(x + s * 0.02, 1.4, (dk.room_z0 + z1) / 2)))
        for k in range(int((z1 - dk.room_z0 - 1.0) // 3.0)):     # vents high on the walls
            m.merge(box(0.04, 0.4, 1.2, "vent", center=(x + s * 0.02, HEIGHT - 0.7, dk.room_z0 + 2.0 + k * 3.0)))
    # the bow wall
    if viewport:
        _wall(dk, x0, z1, x1, z1 + t, walls, 0.0, 1.0)
        _wall(dk, x0, z1, x1, z1 + t, walls, HEIGHT - 0.5, HEIGHT)
        m.merge(box(w, HEIGHT - 1.5, 0.06, "glass", center=(0.0, (1.0 + HEIGHT - 0.5) / 2, z1 + t * 0.6)))
        dk.collide((x0, 1.0, z1), (x1, HEIGHT - 0.5, z1 + t))
        n = max(3, int(w // 3.2))
        for k in range(n + 1):
            x = x0 + k * w / n
            m.merge(box(0.22, HEIGHT - 1.5, 0.3, "gunmetal", center=(x, (1.0 + HEIGHT - 0.5) / 2, z1 + 0.05)))
        m.merge(box(w, 0.12, 0.4, dk.trim, center=(0.0, 1.0, z1 - 0.05)))
    else:
        _wall(dk, x0, z1, x1, z1 + t, walls)
        m.merge(box(w, 0.3, 0.06, "bulkhead_dark", center=(0.0, 0.15, z1 - 0.03)))
    # the lobby wall, a doorway in its middle with a frame and a sign band over it
    zl = dk.room_z0
    _wall(dk, x0, zl - t / 2, -DOOR / 2, zl + t / 2, walls)
    _wall(dk, DOOR / 2, zl - t / 2, x1, zl + t / 2, walls)
    _wall(dk, -DOOR / 2, zl - t / 2, DOOR / 2, zl + t / 2, walls, 3.2, HEIGHT)
    for s in (-1, 1):
        m.merge(box(0.2, 3.2, t + 0.12, dk.trim, center=(s * (DOOR / 2 + 0.1), 1.6, zl)))
    m.merge(box(DOOR + 0.4, 0.2, t + 0.12, dk.trim, center=(0.0, 3.3, zl)))
    m.merge(box(1.6, 0.3, 0.04, "screen", center=(0.0, 3.75, zl - t / 2 - 0.03)))
    # the stern wall, open on the lift car
    cw, cd = CAR
    _wall(dk, x0, z0 - t, -cw / 2, z0, walls)
    _wall(dk, cw / 2, z0 - t, x1, z0, walls)
    _wall(dk, -cw / 2, z0 - t, cw / 2, z0, walls, 3.0, HEIGHT)
    # the car: its walls, a grated floor, a lit ceiling, the doors drawn back into the wall
    zc0, zc1 = z0 - t - cd, z0 - t
    m.merge(box(cw + 0.4, 0.2, cd + t, {"top": "grate_floor", "default": "bulkhead_dark"},
                center=(0.0, -0.1, (zc0 + z0) / 2)))
    m.merge(box(cw + 0.4, 0.2, cd + t, {"bottom": "light_panel", "default": "bulkhead_dark"},
                center=(0.0, 3.1, (zc0 + z0) / 2)))
    car = {"default": "bulkhead_dark"}
    _wall(dk, -cw / 2 - 0.2, zc0 - 0.2, cw / 2 + 0.2, zc0, car, 0.0, 3.0)
    _wall(dk, -cw / 2 - 0.2, zc0, -cw / 2, zc1, car, 0.0, 3.0)
    _wall(dk, cw / 2, zc0, cw / 2 + 0.2, zc1, car, 0.0, 3.0)
    for s in (-1, 1):
        m.merge(box(cw / 2 - 0.1, 2.9, 0.08, "airlock_door", center=(s * (cw / 2 + 0.6), 1.45, z0 + 0.06)))
        m.merge(box(0.18, 3.0, 0.3, dk.trim, center=(s * (cw / 2 + 0.09), 1.5, z0 + 0.02)))
        m.merge(box(0.06, 2.4, 0.04, "lamp_white", center=(s * (cw / 2 - 0.12), 1.4, zc0 + 0.6)))
    m.merge(box(cw + 0.36, 0.2, 0.3, dk.trim, center=(0.0, 3.1, z0 + 0.02)))
    m.merge(box(1.2, 0.36, 0.04, "screen", center=(0.0, 3.5, z0 + 0.03)))     # the deck indicator
    # the car's panel, and the call panel in the lobby
    m.merge(box(0.5, 0.7, 0.08, {"default": "gunmetal", "front": "space_console"}, center=(0.0, 1.4, zc0 + 0.04)))
    m.merge(box(0.3, 0.45, 0.06, {"default": "gunmetal", "front": "space_console"},
                center=(cw / 2 + 1.5, 1.35, z0 + 0.03)))
    dk.spot("lift", 0.0, z0 + 1.6, 0.0)
    dk.spot("car", 0.0, (zc0 + zc1) / 2, 0.0)
    # lobby dressing: benches against the side walls and a deck plaque
    for s in (-1, 1):
        dk.put("passenger_seat", s * (dk.w / 2 - 0.5), z0 + LOBBY / 2, -s * math.pi / 2)


def _crew_at(dk, x, z, yaw, forward=0.75):
    """A crew spot in front of a piece at (x, z) facing `yaw`."""
    dk.spot("crew", x + math.sin(yaw) * forward, z + math.cos(yaw) * forward, yaw + math.pi)


# --------------------------------------------------------------------------- the decks

def _bridge(dk, rng):
    z1, w = dk.z1, dk.w
    m = dk.mesh
    # the dais, two steps up, and the chair on it facing the viewport
    cz = (dk.room_z0 + z1) / 2 - 0.5
    m.merge(cylinder(2.4, 2.4, 0.25, dk.trim, 20, "y", (0.0, 0.125, cz), cap_mats=(dk.trim, "tread_plate")))
    m.merge(cylinder(1.6, 1.6, 0.25, "gunmetal", 20, "y", (0.0, 0.375, cz), cap_mats=("gunmetal", "space_floor")))
    dk.put("command_chair", 0.0, cz, 0.0, y=0.5)
    dk.spot("chair", 0.0, cz, 0.0, y=0.5)
    dk.spot("stand", 0.0, cz - 2.9, 0.0)
    # flight consoles under the viewport, pilots before them
    for k, x in enumerate((-w / 4, w / 4)):
        dk.put("flight_console", x, z1 - 0.15, math.pi)
        dk.put("pilot_seat", x, z1 - 1.7, 0.0)
        dk.spot("crew", x, z1 - 1.7, 0.0)
    # ops consoles along the sides, a holo table behind the dais
    for k, z in enumerate((cz - 2.0, cz + 2.4)):
        for side, x, yaw in (("e", dk.x0 + 0.15, math.pi / 2), ("w", dk.x1 - 0.15, -math.pi / 2)):
            dk.put("ops_console", x, z, yaw)
            _crew_at(dk, x, z, yaw, 1.0)
    dk.put("holo_table", 0.0, dk.room_z0 + 2.2)
    for s in (-1, 1):
        m.merge(box(0.08, 2.4, 0.08, "lamp_amber", center=(s * (w / 2 - 0.25), 1.6, z1 - 0.3)))


def _mess_hall(dk, rng):
    rows = max(2, int((dk.z1 - dk.room_z0 - 3.0) // 2.6))
    for r in range(rows):
        z = dk.room_z0 + 2.2 + r * 2.6
        for x in (-dk.w / 4, dk.w / 4):
            dk.put("mess_bench", x, z, 0.0)
            dk.spot("crew", x + 0.8, z - 0.9, 0.0)
    for k, x in enumerate((-dk.w / 2 + 2.0, -dk.w / 2 + 4.6, dk.w / 2 - 4.6, dk.w / 2 - 2.0)):
        dk.put("galley_unit", x, dk.z1 - 0.15, math.pi)
        if k in (1, 2):
            _crew_at(dk, x, dk.z1 - 0.6, math.pi)
    dk.put("space_crate", -dk.w / 2 + 0.7, dk.z1 - 2.8, 0.3)


def _head(dk, rng):
    z0 = dk.room_z0
    n = max(3, int((dk.w - 2.0) // 1.2))
    for k in range(n):       # stalls along the bow wall
        x = -dk.w / 2 + 1.0 + (k + 0.5) * (dk.w - 2.0) / n
        dk.put("stall", x, dk.z1, math.pi)
    for k in range(max(3, int((dk.z1 - z0 - 5.0) // 1.1))):   # basins down one side
        dk.put("washbasin", dk.x1, z0 + 1.5 + k * 1.1, -math.pi / 2)
    for k in range(max(2, int((dk.z1 - z0 - 5.0) // 1.25))):  # showers down the other
        dk.put("shower", dk.x0, z0 + 1.2 + k * 1.25, math.pi / 2)
    for k in range(3):
        dk.put("suit_rack", -1.6 + k * 1.6, z0 + 3.0, math.pi)
    dk.put("mess_bench", 0.0, z0 + 5.0, math.pi / 2, s=0.7)
    dk.spot("crew", dk.x1 - 1.0, z0 + 2.0, -math.pi / 2)


def _engineering(dk, rng):
    m = dk.mesh
    cz = (dk.room_z0 + dk.z1) / 2 + 0.5
    # a grated ring round the reactor, a hazard band at its edge
    m.merge(cylinder(3.6, 3.6, 0.04, "hazard", 24, "y", (0.0, 0.02, cz)))
    m.merge(cylinder(3.3, 3.3, 0.06, "grate_floor", 24, "y", (0.0, 0.03, cz)))
    dk.put("reactor_core", 0.0, cz, 0.0, s=1.6)
    for k in range(6):
        a = k * math.pi / 3
        m.merge(cylinder(0.14, 0.14, HEIGHT - 3.2, "pipe_run", 8, "y",
                         (math.sin(a) * 2.3, 3.2 + (HEIGHT - 3.2) / 2, cz + math.cos(a) * 2.3)))
    for k, z in enumerate((dk.room_z0 + 2.0, dk.z1 - 2.5)):
        dk.put("engine_unit", dk.x0 + 1.4, z, math.pi / 2)
        dk.put("life_support_unit" if k else "fuel_tank", dk.x1 - 1.2, z, -math.pi / 2)
    dk.put("ops_console", 0.0, dk.z1 - 0.15, math.pi)
    _crew_at(dk, 0.0, dk.z1 - 0.15, math.pi, 1.0)
    dk.put("fuel_tank", dk.x1 - 1.2, cz, -math.pi / 2)
    m.merge(bulkhead_pipes(dk.z1 - dk.room_z0 - 1.0).transformed(
        compose(translate(dk.x0, 0.0, (dk.room_z0 + dk.z1) / 2), rot_y(math.pi / 2))))
    dk.spot("crew", 2.0, cz - 4.2, 0.0)


def _weapons_control(dk, rng):
    dk.put("plot", 0.0, dk.z1, math.pi, mesh=plot_wall(min(dk.w - 2.0, 12.0)))
    cols = max(2, int((dk.w - 4.0) // 2.6))
    for r in range(2):
        z = dk.z1 - 3.4 - r * 2.8
        for c in range(cols):
            x = -dk.w / 2 + 2.0 + (c + 0.5) * (dk.w - 4.0) / cols
            dk.put("fire_station", x, z - 0.6, 0.0)
            dk.spot("crew", x, z - 0.8, 0.0)
    dk.put("ops_console", 0.0, dk.room_z0 + 1.8, 0.0)
    dk.put("pilot_seat", 0.0, dk.room_z0 + 1.2, 0.0)
    for k in range(3):
        dk.put("weapon_locker", dk.x0 + 0.1, dk.room_z0 + 1.2 + k * 1.1, math.pi / 2)
        dk.put("space_crate", dk.x1 - 0.7, dk.room_z0 + 1.2 + k * 1.2, rng.uniform(-0.2, 0.2))


def _war_room(dk, rng):
    cz = (dk.room_z0 + dk.z1) / 2
    dk.put("plotting_table", 0.0, cz, 0.0)
    for x in (-1.8, 0.0, 1.8):
        for s in (-1, 1):
            dk.put("pilot_seat", x, cz + s * 2.2, math.pi if s > 0 else 0.0)
    dk.put("pilot_seat", -3.4, cz, math.pi / 2)
    dk.put("pilot_seat", 3.4, cz, -math.pi / 2)
    dk.spot("crew", -3.4, cz, math.pi / 2)
    dk.spot("crew", 1.8, cz - 2.2, 0.0)
    dk.spot("crew", 0.0, cz + 2.2, math.pi)
    span = min(dk.w - 2.0, 10.0)
    dk.put("plot", 0.0, dk.z1, math.pi, mesh=plot_wall(span))
    for side in ("e", "w"):
        dk.wall_piece("plot", side, cz, mesh=plot_wall(min(dk.z1 - dk.room_z0 - 3.0, 8.0)))


def _quarters(dk, rng):
    n = max(3, int((dk.z1 - dk.room_z0 - 1.0) // 2.4))
    for k in range(n):
        z = dk.room_z0 + 1.6 + k * 2.4
        dk.put("bunk_pod", dk.x0 + 1.4, z, math.pi / 2)
        dk.put("bunk_pod", dk.x1 - 1.4, z, -math.pi / 2)
    for k in range(4):
        dk.put("suit_rack", -2.4 + k * 1.6, dk.z1 - 0.4, math.pi)
    dk.put("mess_bench", 0.0, (dk.room_z0 + dk.z1) / 2, math.pi / 2)
    dk.spot("crew", 1.2, (dk.room_z0 + dk.z1) / 2, -math.pi / 2)


def _medbay(dk, rng):
    n = max(2, int((dk.z1 - dk.room_z0 - 2.0) // 2.6))
    for k in range(n):
        z = dk.room_z0 + 2.0 + k * 2.6
        dk.put("med_pod", dk.x0 + 1.4, z, math.pi / 2)
        dk.put("med_pod", dk.x1 - 1.4, z, -math.pi / 2)
    for k, x in enumerate((-2.2, 2.2)):
        dk.put("lab_station", x, dk.z1 - 0.15, math.pi)
        _crew_at(dk, x, dk.z1 - 0.15, math.pi, 1.0)
    dk.put("holo_table", 0.0, (dk.room_z0 + dk.z1) / 2)
    dk.put("cryo_pod", 0.0, dk.z1 - 0.6, math.pi)


FILL = {"bridge": _bridge, "mess_hall": _mess_hall, "head": _head, "engineering": _engineering,
        "weapons_control": _weapons_control, "war_room": _war_room, "quarters": _quarters, "medbay": _medbay}
SIZE = {"bridge": (18.0, 22.0), "mess_hall": (16.0, 20.0), "head": (12.0, 14.0), "engineering": (18.0, 22.0),
        "weapons_control": (16.0, 18.0), "war_room": (14.0, 18.0), "quarters": (14.0, 20.0), "medbay": (14.0, 18.0)}


def titan_deck(variant="bridge", seed=0, titan="warden", furnished=True):
    """One deck of a titan (see the module's doc)."""
    rng = random.Random(seed)
    trim, k = STYLE[titan]
    w, d = SIZE[variant]
    w, d = round(w * k), round(d * k)
    dk = Deck(f"titan_deck_{titan}_{variant}_{seed}", w, d, trim)
    with uv_density(2.0):
        _shell(dk, rng, viewport=variant == "bridge")
        if furnished:
            FILL[variant](dk, rng)
        elif variant == "bridge":
            dk.spot("chair", 0.0, (dk.room_z0 + dk.z1) / 2 - 0.5, 0.0, y=0.5)
            dk.spot("stand", 0.0, (dk.room_z0 + dk.z1) / 2 - 3.4, 0.0)
    dk.m.add("body", dk.mesh)
    dk.m.add("roof", dk.roof)
    spots = dk.spots
    spots["entrance"] = [list(spots["lift"][0])]
    if variant == "bridge":
        spots["start"] = [list(spots["stand"][0])]
    m = dk.m
    m.meta["spots"] = spots
    m.meta["variant"] = variant
    m.meta["titan_deck"] = {"deck": variant, "titan": titan, "name": NAMES[variant], "decks": list(DECKS),
                            "size": [w, d], "height": HEIGHT}
    W._to_layout(m, LAYOUT)
    return m


def chair(variant="command", seed=0):
    return H.one(f"titan_chair_{seed}", command_chair(), "furniture", LAYOUT)


register("walkable", "titan", titan_deck, DECKS, ("walkable", "titan", "mech", "interior", "scifi"), LAYOUT,
         params={"titan": Param("warden", choices=TITANS, doc="which titan the deck is in"),
                 "furnished": Param(True, doc="put the furniture in")},
         doc="A deck inside a titan, with a turbolift lobby; the bridge has the command chair.")
register("titan", "chair", chair, ["command"], ("furniture", "titan", "scifi"), LAYOUT)
