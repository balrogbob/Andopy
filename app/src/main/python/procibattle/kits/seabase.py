"""Undersea bases you can walk through, from the plans of
procibattle.seabaseplan (atlas "seabase": the ships' rooms and the undersea
kit's hulls).

  walkable/seabase  outpost: a hub with the command deck over it, quarters,
             a power plant, an airlock, an observation room; research: with
             laboratories, a moon pool, a farm, a mess and a dock; mine: a
             workshop, stores, two ways out; colony: the most, with a garden
             under glass; derelict: a research base left to the sea (dead
             lamps, rust, weed on the hull).
  seabase/furniture  this kit's own pieces: pool_well (a moon pool's coaming,
             the lit water in it), dive_rack (cylinders, fins and masks),
             compressor, sample_tank (an aquarium of deep things),
             sonar_desk, garden_bed

Modules stand on legs over the sea floor at y = GROUND, joined by glass
tunnels: y = 0 is the floor inside. Every window, tunnel wall and glass roof
can be seen through, so whatever a game puts outside shows:

    m = registry.build("walkable/seabase", "research", 1)
    m.meta["seabase"]["hatches"]      # where divers and submarines come in
    m.meta["spots"]["moon_pool"]      # beside the pool, facing it
    walkable.cutaway(m, 0)            # without the roofs and the command deck
"""

import functools
import math

from .. import assembly as asm
from .. import plan as P
from .. import seabaseplan as BP
from .. import shapes as SH
from ..mesh import Mesh, box, compose, cylinder, rot_x, rot_y, sphere, translate, uv_density
from ..registry import Param, register
from . import houses as H
from . import interiors as I
from . import modern as M
from . import orbital as O
from . import ship as S
from . import spaceship as SS
from . import undersea as U
from . import walkable as W

LAYOUT = "seabase"
C = P.C
T = I.THICK
GROUND = -1.4           # metres: the sea floor under the base
TAU = 2 * math.pi
HULLS = {"white": ("base_white", "base_orange"), "orange": ("base_orange", "base_white"),
         "yellow": ("base_yellow", "base_white"), "teal": ("base_teal", "base_white")}
_NEW = ["base_white", "base_orange", "base_yellow", "base_teal", "base_dark", "base_overgrown"]
FACES = dict(S.FACES, sea_glass="tunnel_glass", **{k: k for k in _NEW})
SOLID = S.SOLID + _NEW


# --------------------------------------------------------------------------- furniture

def pool_well():
    """A moon pool: a coaming round the lit water, a ladder down into it, a rail on two sides."""
    m = Mesh()
    w, h = 3.4, 0.45
    for s in (1, -1):
        m.merge(box(w, h, 0.3, {"default": "base_white", "top": "hazard"}, center=(0.0, h / 2, s * (w / 2 - 0.15))))
        m.merge(box(0.3, h, w - 0.6, {"default": "base_white", "top": "hazard"}, center=(s * (w / 2 - 0.15), h / 2,
                                                                                         0.0)))
    m.merge(box(w - 0.6, 0.04, w - 0.6, "moon_pool", center=(0.0, h * 0.55, 0.0)))
    for x in (-0.25, 0.25):
        m.merge(U._path([(x, 0.3, w / 2 - 0.4), (x, 1.2, w / 2 - 0.4), (x, 1.2, w / 2 + 0.05),
                         (x, 0.0, w / 2 + 0.05)], 0.03,
                        "paint_yellow", 6))
    for s in (1, -1):
        for z in (-w / 2 + 0.15, 0.0, w / 2 - 0.15):
            m.merge(box(0.05, 0.65, 0.05, "steel", center=(s * (w / 2 - 0.1), h + 0.325, z)))
        m.merge(box(0.06, 0.06, w - 0.2, "steel", center=(s * (w / 2 - 0.1), h + 0.65, 0.0)))
    return m


def dive_rack():
    """Air cylinders in a row, fins and masks on the pegs over them (a wall piece)."""
    m = Mesh()
    m.merge(box(2.0, 0.1, 0.45, "gunmetal", center=(0.0, 0.05, 0.25)))
    m.merge(box(2.0, 0.08, 0.06, "steel", center=(0.0, 0.62, 0.42)))
    for k in range(6):
        x = -0.8 + k * 0.32
        mat = ("base_yellow", "tank_silver")[k % 2]
        m.merge(SH.lathe([(0.1, 0.1), (0.11, 0.15), (0.11, 0.68), (0.06, 0.78), (0.0, 0.8)], 10, mat,
                         center=(x, 0.0, 0.25)))
        m.merge(cylinder(0.035, 0.035, 0.08, "chrome", 8, "y", (x, 0.83, 0.25)))
    m.merge(box(2.0, 0.14, 0.04, "gunmetal", center=(0.0, 1.72, 0.03)))
    for k in range(4):
        x = -0.72 + k * 0.48
        if k % 2:
            m.merge(box(0.26, 0.15, 0.1, "acrylic", center=(x, 1.5, 0.1)))
            m.merge(box(0.3, 0.19, 0.06, "neoprene", center=(x, 1.5, 0.07)))
        else:
            for s in (-0.1, 0.1):
                m.merge(box(0.17, 0.55, 0.035, "neoprene", center=(x + s, 1.38, 0.07), top=(0.6, 1.0)))
    return m


def compressor():
    """An air compressor on its skid: a motor, a receiver, a gauge and a hose."""
    m = Mesh()
    m.merge(box(1.6, 0.12, 0.8, "gunmetal", center=(0.0, 0.06, 0.0)))
    m.merge(cylinder(0.3, 0.3, 1.4, "base_orange", 14, "x", (0.0, 0.46, 0.0)))
    m.merge(box(0.55, 0.4, 0.45, "base_dark", center=(-0.35, 0.95, 0.0)))
    m.merge(cylinder(0.24, 0.24, 0.1, "steel", 14, "z", (-0.35, 0.95, 0.28)))
    m.merge(cylinder(0.17, 0.17, 0.36, "steel", 12, "x", (0.25, 0.92, 0.0)))
    m.merge(cylinder(0.1, 0.1, 0.05, "white_paint", 12, "z", (0.55, 0.86, 0.18)))
    m.merge(U._path([(0.6, 0.6, 0.2), (0.85, 0.5, 0.35), (0.8, 0.1, 0.5), (0.4, 0.05, 0.6)], 0.035, "neoprene", 6))
    return m


def sample_tank():
    """An aquarium on a cabinet: silt, a chimney's worms, a lamp over it (a wall piece)."""
    m = Mesh()
    m.merge(box(1.8, 0.8, 0.7, "hull_plate", center=(0.0, 0.4, 0.38)))
    m.merge(box(1.7, 0.1, 0.62, "abyss_silt", center=(0.0, 0.85, 0.38)))
    for s in (1, -1):
        m.merge(box(0.05, 0.85, 0.7, "gunmetal", center=(s * 0.88, 1.22, 0.38)))
    m.merge(box(1.8, 0.1, 0.7, {"default": "gunmetal", "bottom": "light_panel"}, center=(0.0, 1.66, 0.38)))
    m.merge(box(1.72, 0.75, 0.02, "acrylic", center=(0.0, 1.24, 0.05)))
    for z, out in ((0.72, 1.0), (0.7, -1.0)):
        q = [(-0.85, 0.82, z), (0.85, 0.82, z), (0.85, 1.6, z), (-0.85, 1.6, z)]
        m.poly(q, "tunnel_glass", outward=(0.0, 1.2, z - out))
    for k in range(7):
        x, h = -0.6 + k * 0.2, 0.2 + 0.12 * ((k * 5) % 4)
        m.merge(cylinder(0.018, 0.022, h, "white_paint", 6, "y", (x, 0.9 + h / 2, 0.36 + 0.08 * (k % 3))))
        m.merge(sphere(0.04, "paint_red", 4, 6, (x, 0.93 + h, 0.36 + 0.08 * (k % 3)), (1.0, 1.6, 1.0)))
    return m


def sonar_desk():
    """A sonar operator's desk: a round scope between two screens (a wall piece)."""
    m = Mesh()
    m.merge(box(2.0, 0.85, 0.8, {"default": "hull_plate_dark", "top": "space_console"}, center=(0.0, 0.425, 0.42)))
    m.merge(cylinder(0.42, 0.46, 0.1, "gunmetal", 16, "z", cap_mats=("gunmetal", "radar_screen")).transformed(
        compose(translate(0.0, 1.32, 0.2), rot_x(-0.25))))
    for s in (1, -1):
        m.merge(box(0.5, 0.4, 0.06, {"default": "gunmetal", "front": "chart_screen"}).transformed(
            compose(translate(s * 0.72, 1.24, 0.2), rot_y(-s * 0.2), rot_x(-0.2))))
    return m


def garden_bed():
    """A raised bed of greens."""
    m = Mesh()
    m.merge(box(2.0, 0.4, 0.9, {"default": "base_white", "top": "dirt"}, center=(0.0, 0.2, 0.0)))
    for k in range(6):
        m.merge(sphere(0.2, "leaves", 4, 7, (-0.8 + k * 0.32, 0.5, 0.18 * (-1) ** k), (1.0, 1.0 + 0.3 * (k % 3), 1.0)))
    return m


FURNITURE = {f.__name__: f for f in (pool_well, dive_rack, compressor, sample_tank, sonar_desk, garden_bed)}
PIECES = sorted(FURNITURE)


@functools.lru_cache(maxsize=None)
def _piece(name):
    if name in FURNITURE:
        return H.one(f"seabase_{name}", FURNITURE[name](), "furniture", LAYOUT)
    return O._piece(name)


def _use(p, *names):
    for n in names:
        if n not in S.OLD and (n, 0) not in p.cache:
            p.register(n, _piece(n))


# --------------------------------------------------------------------------- rooms

def _f_pool_room(p, w, d, rng):
    _use(p, "pool_well", "dive_rack", "suit_rack", "compressor", "cargo_rack")
    p.free("pool_well", (0.0, 0.0), 0.0)
    p.spots.setdefault("moon_pool", []).append([0.0, 0.0, 2.4, math.pi])
    for side, a, b in (("w", "dive_rack", "suit_rack"), ("e", "suit_rack", "cargo_rack")):
        p.wall(a, side, -d / 4 - 0.6)
        p.wall(b, side, d / 4 + 0.6)
    p.free("compressor", (-w / 2 + 1.3, -d / 2 + 0.7), 0.0)


def _f_concourse(p, w, d, rng):
    _use(p, "vending", "plant", "passenger_seat", "sample_tank")
    p.wall("sample_tank", "n", -w / 2 + 1.6)
    p.wall("vending", "n", w / 2 - 1.4)
    p.wall("plant", "e", d / 2 - 0.9)
    p.wall("plant", "w", -d / 2 + 0.9)
    for k in range(3):
        p.free("passenger_seat", (w / 2 - 2.4 + k * 0.75, d / 2 - 1.2), math.pi)


def _f_observation(p, w, d, rng):
    _use(p, "passenger_seat", "plant", "sonar_desk")
    for x in (-0.8, 0.8):
        p.free("passenger_seat", (x, 0.0), math.pi)
    p.wall("plant", "w", d / 2 - 0.8)


def _f_airlock(p, w, d, rng):
    _use(p, "suit_rack", "dive_rack")
    p.wall("suit_rack", "w", 0.0)
    p.wall("dive_rack", "e", 0.0)


def _f_bridge(p, w, d, rng):
    _use(p, "sonar_desk", "ops_console", "holo_table", "pilot_seat", "flight_console")
    p.free("holo_table", (1.0, 0.0), 0.0)
    p.wall("flight_console", "n", 0.0)
    p.free("pilot_seat", (0.0, -d / 2 + 1.9), math.pi)
    p.wall("sonar_desk", "e", -d / 4)
    p.wall("ops_console", "e", d / 4)
    p.wall("ops_console", "s", w / 4)


def _f_park(p, w, d, rng):
    _use(p, "planter_tree", "garden_bed", "mess_bench")
    p.free("planter_tree", (0.0, 0.0), 0.0)
    for sx in (-1, 1):
        for sz in (-1, 1):
            p.free("garden_bed", (sx * w / 3.4, sz * d / 3.4), 0.0 if sz > 0 else math.pi)
    p.free("mess_bench", (0.0, 2.2), 0.0)


def _f_hydroponics(p, w, d, rng):
    _use(p, "grow_rack", "garden_bed", "life_support_unit")
    for side in ("w", "e"):
        for z in (-d / 4 - 0.7, d / 4 + 0.7):
            p.wall("grow_rack", side, z)
    for x in (-1.6, 1.6):
        for z in (-1.7, 1.7):
            p.free("garden_bed", (x, z), math.pi / 2)


FILLS = dict(O.FILLS, pool_room=_f_pool_room, concourse=_f_concourse, observation=_f_observation, airlock=_f_airlock,
             bridge=_f_bridge, park=_f_park, hydroponics=_f_hydroponics)


# --------------------------------------------------------------------------- walls

def _pane(m, x0, x1, y0, y1, z, mat="tunnel_glass"):
    """A see-through pane, seen from both sides."""
    q = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    m.poly(q, mat, outward=(0.0, y0, z - 1.0))
    m.poly(q[::-1], mat, outward=(0.0, y0, z + 1.0))


def sea_wall(style="base_white", opening="none", height=3.0, glass="tunnel_glass"):
    """One 2 m wall facing +z: panelled, with a picture window or a pressure door; a tunnel's
    (style "sea_glass" on its inner side) is glass from the sill up."""
    pair = style if isinstance(style, tuple) else (style, style)
    if "sea_glass" in pair:
        if opening == "none":
            m = Mesh()
            solid = pair[0] if pair[0] != "sea_glass" else pair[1]
            m.merge(box(2.0, 0.35, T, FACES.get(solid, "base_dark"), center=(0.0, 0.175, -T / 2)))
            m.merge(box(2.0, 0.25, T, FACES.get(solid, "base_dark"), center=(0.0, height - 0.125, -T / 2)))
            for x in (-0.94, 0.94):
                m.merge(box(0.12, height - 0.6, T, "gunmetal", center=(x, height / 2 + 0.05, -T / 2)))
            _pane(m, -0.88, 0.88, 0.35, height - 0.25, -T / 2)
            return m, None
        pair = tuple("bulkhead_dark" if s == "sea_glass" else s for s in pair)
    if opening == "window":
        m = Mesh()
        ff, fb = FACES[pair[0]], FACES[pair[1]]
        mats = {"default": "gunmetal", "front": ff, "back": fb}
        y0, y1, hw = 0.8, min(2.35, height - 0.4), 0.8
        for a, b, lo, hi in ((-1.0, 1.0, 0.0, y0), (-1.0, 1.0, y1, height), (-1.0, -hw, y0, y1), (hw, 1.0, y0, y1)):
            m.merge(box(b - a, hi - lo, T, mats, center=((a + b) / 2, (lo + hi) / 2, -T / 2)))
        for x in (-hw, hw):
            m.merge(box(0.08, y1 - y0 + 0.16, T + 0.1, "gunmetal", center=(x, (y0 + y1) / 2, -T / 2)))
        for y in (y0, y1):
            m.merge(box(2 * hw, 0.08, T + 0.1, "gunmetal", center=(0.0, y, -T / 2)))
        _pane(m, -hw + 0.04, hw - 0.04, y0 + 0.04, y1 - 0.04, -T / 2, glass)
        return m, None
    m, leaf = M.modern_wall(pair, opening, height, glass, faces=FACES, solid=SOLID)
    if leaf is not None and opening == "door":
        leaf = S._hatch_leaf("base_dark")
    return m, leaf


def style_for(kind="research", seed=0, decay=None, hull="white"):
    """The walkable builder's style for an undersea base."""
    st = SS.style_for("derelict" if kind == "derelict" else kind, seed, decay)
    dead = st["decay"] >= 0.5
    fills = dict(FILLS)
    if st["decay"] > 0:
        rng = H.rng_for("seabase-decay", kind, seed)
        fills = {k: SS._ruined(v, st["decay"]) if dead or rng.random() < st["decay"] else v for k, v in fills.items()}
        fills["pool_room"] = _f_pool_room
    st.update(layout=LAYOUT, wall_fn=sea_wall, faces=FACES, fills=fills, window_kind="window", window_below="window",
              glass="tunnel_glass", frame="gunmetal")
    st["floor"] = dict(st["floor"], concourse="floor_tile", park="dirt" if dead else "grass", hydroponics="grate_floor",
                       pool_room="tread_plate", tunnel="grate_floor", bridge="space_floor")
    st["inner_by"] = dict(st["inner_by"], tunnel="sea_glass", pool_room="rust" if dead else "bulkhead_dark")
    st["ceiling_by"] = dict(st["ceiling_by"], pool_room="pipe_run", tunnel="tunnel_glass",
                            **{k: "dome_pane" for k in BP.GLASS})
    st["light_by"] = dict(st["light_by"], tunnel=None, **{k: None for k in BP.GLASS})
    st["outer"] = [["base_overgrown" if dead else HULLS[hull][0]] for _ in range(6)]
    return st


# --------------------------------------------------------------------------- outside

def _slab(m, w, d, y0, y1, mat, top=1.0, faces=None):
    """A block w x d from y0 up to y1, its top `top` metres narrower on every side."""
    m.merge(box(w, y1 - y0, d, faces or mat, center=(0.0, (y0 + y1) / 2, 0.0),
                top=((w - 2 * top) / w, (d - 2 * top) / d)))


def _glass_roof(w, d, y, h, trim, dead):
    """A hipped roof of panes in a frame."""
    m = Mesh()
    k = h * 1.1
    lo = [(-w / 2, y, -d / 2), (w / 2, y, -d / 2), (w / 2, y, d / 2), (-w / 2, y, d / 2)]
    hi = [(-w / 2 + k, y + h, -d / 2 + k), (w / 2 - k, y + h, -d / 2 + k), (w / 2 - k, y + h, d / 2 - k),
          (-w / 2 + k, y + h, d / 2 - k)]
    c = (0.0, y, 0.0)
    n = max(2, round(w / 2))

    def mix(a, b, t):
        return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
    for i in range(4):
        j = (i + 1) % 4
        for s in range(n):
            a, b = s / n, (s + 1) / n
            q = [mix(lo[i], lo[j], a), mix(lo[i], lo[j], b), mix(hi[i], hi[j], b), mix(hi[i], hi[j], a)]
            if not (dead and (i * 3 + s) % 5 == 0):
                U._two_sided(m, q, "dome_pane", c)
            m.merge(U._bar(q[0], q[3], 0.06, trim, 5))
        m.merge(U._bar(lo[i], lo[j], 0.1, trim, 6))
        m.merge(U._bar(hi[i], hi[j], 0.08, trim, 6))
    U._two_sided(m, hi, "dome_pane", c)
    m.merge(U._bar(mix(hi[0], hi[1], 0.5), mix(hi[2], hi[3], 0.5), 0.06, trim, 5))
    return m


def _module_outside(kind, w, d, y1, hull, trim, dead, rng):
    """(the base under a module, what stands on it) in the module's own frame: legs and a belly
    under the floor, round corner posts, a roof."""
    under, roof = Mesh(), Mesh()
    _slab(under, w - 0.6, d - 0.6, -0.75, -W.SLAB - 0.005, "base_dark", 0.0)
    under.merge(box(w + 0.3, 0.3, d + 0.3, trim, center=(0.0, -W.SLAB - 0.16, 0.0)))
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, z = sx * w / 2, sz * d / 2
            under.merge(cylinder(0.34, 0.34, y1 + 0.5, trim, 12, "y", (x, (y1 - 0.5) / 2, z)))
            under.merge(U._bar((x * 0.92, -0.5, z * 0.92), (x * 1.06, GROUND + 0.1, z * 1.06), 0.16, "gunmetal", 8))
            under.merge(cylinder(0.6, 0.45, 0.24, "ballast_block", 12, "y", (x * 1.06, GROUND + 0.1, z * 1.06)))
    glassy = kind in ("garden", "farm", "observation")
    roof.merge(_rim(w, d, y1, trim) if glassy else box(w + 0.4, 0.3, d + 0.4, trim, center=(0.0, y1 + 0.12, 0.0)))
    if glassy:
        roof.merge(_glass_roof(w, d, y1 + 0.2, 1.5 if w > 8 else 1.1, trim, dead))
        return under, roof
    _slab(roof, w, d, y1 + 0.26, y1 + 0.95, hull, 0.75)
    lamp = "dead_panel" if dead else "lamp_amber"
    if kind == "hub":
        roof.merge(SH.lathe([(1.7, y1 + 0.94), (1.7, y1 + 1.3), (1.2, y1 + 1.8), (0.0, y1 + 1.95)], 16, "acrylic",
                            [trim, None, None]))
        for k in range(3):
            a = TAU * k / 3 + 0.4
            x, z = 2.4 * math.cos(a), 2.4 * math.sin(a)
            roof.merge(U._bar((x, y1 + 0.9, z), (x, y1 + 3.6 - k * 0.6, z), 0.04, "steel", 5))
            roof.merge(cylinder(0.08, 0.06, 0.14, "dead_panel" if dead else "lamp_red", 8, "y",
                                (x, y1 + 3.66 - k * 0.6, z)))
    elif kind == "plant":
        for x in (-w / 4, w / 4):
            roof.merge(cylinder(0.8, 0.7, 0.7, "gunmetal", 14, "y", (x, y1 + 1.25, -d / 5)))
            roof.merge(cylinder(0.5, 0.5, 0.06, "base_dark" if dead else "reactor_glow", 14, "y",
                                (x, y1 + 1.62, -d / 5)))
        for k in range(5):
            roof.merge(box(w * 0.6, 0.5, 0.08, "steel", center=(0.0, y1 + 1.15, d / 10 + k * 0.45)))
    elif kind in ("stores", "workshop"):
        for k in range(3):
            roof.merge(cylinder(0.45, 0.45, d * 0.45, "tank_silver", 12, "z", (-w / 4 + k * 1.1, y1 + 1.35, 0.0)))
        roof.merge(U._path([(w / 3, y1 + 0.9, 0.0), (w / 3, y1 + 2.2, 0.0), (w / 3 + 1.6, y1 + 2.6, 0.0)], 0.1,
                           "paint_yellow", 6))
    else:
        roof.merge(cylinder(0.45, 0.45, 0.3, "steel", 14, "y", (w / 5, y1 + 1.08, -d / 6),
                            cap_mats=("wheel_hatch",) * 2))
        roof.merge(box(1.4, 0.35, 0.8, "base_dark", center=(-w / 5, y1 + 1.1, d / 6)))
        roof.merge(cylinder(0.1, 0.08, 0.2, lamp, 8, "y", (0.0, y1 + 1.05, 0.0)))
    return under, roof


def _rim(w, d, y1, trim):
    m = Mesh()
    for s in (1, -1):
        m.merge(box(w + 0.4, 0.3, 0.45, trim, center=(0.0, y1 + 0.12, s * (d / 2 - 0.02))))
        m.merge(box(0.45, 0.3, d - 0.4, trim, center=(s * (w / 2 - 0.02), y1 + 0.12, 0.0)))
    return m


def _tunnel_outside(L, y1, trim):
    """(under, roof) of a tunnel L metres long along z: a keel, a leg, hoops over the glass."""
    under, roof = Mesh(), Mesh()
    under.merge(box(1.5, 0.45, L, "base_dark", center=(0.0, -W.SLAB - 0.24, 0.0)))
    under.merge(U._bar((0.0, -0.5, 0.0), (0.0, GROUND, 0.0), 0.14, "gunmetal", 8))
    under.merge(cylinder(0.5, 0.36, 0.2, "ballast_block", 10, "y", (0.0, GROUND + 0.1, 0.0)))
    r = 1.0 + T
    n = max(2, round(L / 2) + 1)
    pts = [(r * math.cos(math.pi * k / 8), y1 + 0.75 * math.sin(math.pi * k / 8)) for k in range(9)]
    for k in range(n):
        z = min(max(-L / 2 + k * L / (n - 1), -L / 2 + 0.1), L / 2 - 0.1)
        roof.merge(U._path([(x, y, z) for x, y in pts], 0.09, trim, 6))
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        U._two_sided(roof, [(xa, ya, -L / 2), (xa, ya, L / 2), (xb, yb, L / 2), (xb, yb, -L / 2)], "tunnel_glass",
                     (0.0, y1, 0.0))
    return under, roof


def _hatch_outside(kind, trim, dead):
    """What stands outside a hatch, out along +z from the wall: an airlock's porch and steps to
    the sea floor, or a dock's collar and guide arms."""
    m = Mesh()
    lit = "dead_panel" if dead else None
    if kind == "airlock":
        m.merge(box(2.6, 0.16, 1.6, "grate_floor", center=(0.0, -0.09, 0.8)))
        for s in (1, -1):
            m.merge(U._bar((s * 1.15, -0.1, 1.4), (s * 1.15, GROUND, 1.4), 0.07, "gunmetal", 6))
            m.merge(U._path([(s * 1.22, 0.0, 0.1), (s * 1.22, 1.0, 0.1), (s * 1.22, 1.0, 1.5), (s * 1.22, 0.0, 2.9)],
                            0.035,
                            "paint_yellow", 6))
            m.merge(box(0.18, 0.5, 0.08, lit or ("lamp_green" if s > 0 else "lamp_red"), center=(s * 0.95, 1.6, 0.05)))
        for k in range(5):
            m.merge(box(2.0, 0.06, 0.34, "tread_plate", center=(0.0, -0.3 - k * 0.24, 1.75 + k * 0.3)))
        for s in (1, -1):
            m.merge(U._bar((s * 1.0, -0.15, 1.6), (s * 1.0, GROUND, 3.15), 0.06, "gunmetal", 6))
        m.merge(box(2.4, 0.14, 1.3, trim, center=(0.0, 2.75, 0.65)))
        m.merge(box(1.4, 0.06, 0.4, lit or "flood_lamp", center=(0.0, 2.66, 0.8)))
        return m
    ring = SH.lathe([(1.25, 0.0), (1.75, 0.0), (1.8, 1.2), (1.95, 1.5), (1.7, 1.55), (1.3, 1.15), (1.25, 0.0)], 18,
                    "neoprene",
                    [trim, trim, None, None, None, "bulkhead_dark"], caps=False, follow=True)
    m.merge(ring.transformed(compose(translate(0.0, 1.1, 0.0), rot_x(math.pi / 2))))
    m.merge(box(1.3, 0.08, 1.5, "tread_plate", center=(0.0, -0.05, 0.75)))
    for s in (1, -1):
        m.merge(U._path([(s * 1.6, 2.2, 0.2), (s * 2.3, 2.3, 1.6), (s * 2.3, 2.3, 4.2), (s * 2.0, 1.2, 4.3)], 0.1,
                        "paint_yellow", 6))
        for k in range(3):
            m.merge(box(0.14, 0.14, 0.14, lit or ("lamp_green" if s > 0 else "lamp_red"),
                        center=(s * 2.3, 2.46, 1.8 + k)))
    return m


def seabase_plan(variant="research", seed=0):
    return BP.generate(variant, seed)


def _seal(m, x, z, name):
    """Makes the ground floor's door at (x, z) a hatch that stays shut: it has the sea behind it."""
    for j in m.meta["joints"]:
        part = m.parts[j["part"]]
        a = part.rot[1]
        if j["part"].startswith("f0_door") and math.hypot(part.offset[0] + 0.6 * math.cos(a) - x,
                                                          part.offset[2] - 0.6 * math.sin(a) - z) < 0.4:
            lo, hi = part.mesh.bounds()
            m.meta["joints"].remove(j)
            m.parts[name] = m.parts.pop(j["part"])
            m.parts[name].name = name
            m.meta["colliders"] = [c for c in m.meta.get("colliders", []) if c["part"] != j["part"]]
            asm.box_collider(m, name, lo, hi)
            return


_OUT = {"s": 0.0, "e": math.pi / 2, "n": math.pi, "w": -math.pi / 2}


def seabase(variant="research", seed=0, furnished=True, decay=-1.0, hull="any"):
    """A walkable undersea base (see the module docstring)."""
    p = seabase_plan(variant, seed)
    rng = H.rng_for("seabase", variant, seed)
    if hull not in HULLS:
        hull = rng.pick(list(HULLS))
    st = style_for(variant, seed, decay, hull)
    dead = st["decay"] >= 0.5
    body, trim = ("base_overgrown", "base_overgrown") if dead else HULLS[hull]
    m = W.build(p, st, seed, furnished=furnished, roof=False, name=f"walkable_seabase_{variant}_{seed}")
    S._sink_caps(m, p)
    under, roof, upper = Mesh(), Mesh(), Mesh()
    mods = []
    with uv_density(1.0):
        for mod in p.meta["modules"]:
            i0, j0, i1, j1 = mod["rect"]
            cx, cz = (p.x(i0) + p.x(i1 - 1)) / 2, (p.z(j0) + p.z(j1 - 1)) / 2
            w, d = (i1 - i0) * C + 2 * T, (j1 - j0) * C + 2 * T
            top = p.floors[mod["floors"] - 1]
            y1 = top["y"] + top["height"]
            a, b = _module_outside(mod["module"], w, d, y1, body, trim, dead, rng)
            at = translate(cx, 0.0, cz)
            under.merge(a.transformed(at))
            (upper if mod["floors"] > 1 else roof).merge(b.transformed(at))
            part = "roof_upper" if mod["floors"] > 1 else "roof_hull"
            asm.box_collider(m, part, (cx - w / 2, y1, cz - d / 2), (cx + w / 2, y1 + 0.9, cz + d / 2))
            mods.append({"module": mod["module"], "pos": [round(cx, 3), 0.0, round(cz, 3)],
                         "size": [round(w, 3), round(d, 3)],
                         "height": round(y1 + 0.95, 3)})
        for r in p.rooms:
            if r.kind != "tunnel":
                continue
            i0, j0, i1, j1 = r.rect
            cx, cz = (p.x(i0) + p.x(i1 - 1)) / 2, (p.z(j0) + p.z(j1 - 1)) / 2
            L = max(i1 - i0, j1 - j0) * C - 2 * T
            a, b = _tunnel_outside(L, p.floors[0]["height"], trim)
            at = compose(translate(cx, 0.0, cz), rot_y(math.pi / 2 if i1 - i0 > j1 - j0 or _links_x(p, r) else 0.0))
            under.merge(a.transformed(at))
            roof.merge(b.transformed(at))
        hatches, meta = Mesh(), []
        spots = m.meta["spots"]
        for k, h in enumerate(p.meta["hatches"]):
            ex, ey, ez = p.edge(0, tuple(h["cell"]), h["side"])
            dx, dz = P.SIDES[h["side"]]
            turn = _OUT[h["side"]]
            hatches.merge(_hatch_outside(h["kind"], trim, dead).transformed(
                compose(translate(ex + dx * T, 0.0, ez + dz * T), rot_y(turn))))
            _seal(m, ex, ez, f"hatch_{k + 1}")
            y, far = (GROUND, 4.4) if h["kind"] == "airlock" else (1.1, 5.5)
            out = [round(ex + dx * far, 3), y, round(ez + dz * far, 3), round(turn + math.pi, 4)]
            inside = [round(ex - dx * 0.8, 3), 0.0, round(ez - dz * 0.8, 3), round(turn + math.pi, 4)]
            spots.setdefault("hatch", []).append(inside)
            spots.setdefault("outside" if h["kind"] == "airlock" else "berth", []).append(out)
            meta.append({"kind": h["kind"], "side": h["side"], "inside": inside, "outside": out})
        if dead:  # weed on the roofs and round the legs
            for mod in mods:
                (x, _, z), (w, d) = mod["pos"], mod["size"]
                for _ in range(10):
                    a, e = rng.uniform(-w / 2, w / 2), rng.choice((-1, 1)) * (d / 2 + rng.uniform(0.3, 1.0))
                    under.merge(U._ribbon((x + a, GROUND, z + e), rng.uniform(1.0, 2.6), rng, "leaves"))
    m.add("hull", under)
    m.add("roof_hull", roof)
    m.add("roof_upper", upper)
    m.add("hatches", hatches)
    x, y, z, yaw = next(h["inside"] for h in meta if h["kind"] == "airlock")      # in, with room to turn round
    spots["entrance"] = [[round(x + 2.0 * math.sin(yaw), 3), y, round(z + 2.0 * math.cos(yaw), 3), yaw]]
    W._to_layout(m, LAYOUT)
    lo, hi = m.world_mesh().bounds()
    m.meta["variant"] = variant
    m.meta["seabase"] = {"kind": variant, "hull": hull, "decay": st["decay"], "ground": GROUND, "modules": mods,
                         "hatches": meta,
                         "size": [round(hi[i] - lo[i], 3) for i in range(3)]}
    return m


def _links_x(p, room):
    """Whether a tunnel's doors are on its east and west ends."""
    return any(d["side"] in "ew" for d in p.doors_of(room))


def furniture(variant="pool_well", seed=0):
    return H.one(f"seabase_{variant}_{seed}", FURNITURE[variant](), "furniture", LAYOUT)


register("walkable", "seabase", seabase, BP.SEABASE_KINDS, ("walkable", "undersea", "interior", "scifi"), LAYOUT,
         clips=S._clips(seabase), doc="undersea bases to walk through: modules on legs, glass tunnels, a command deck",
         params={"furnished": Param(True, doc="put the furniture in"),
                 "decay": Param(-1.0, -1.0, 1.0, "how run down (0 to 1; -1: the variant's own)"),
                 "hull": Param("any", choices=["any"] + list(HULLS), doc="hull colour")})
register("seabase", "furniture", furniture, PIECES, ("furniture", "undersea", "interior", "scifi"), LAYOUT,
         doc="a moon pool's well, dive racks and the rest of an undersea base's furniture")
