"""Tests your home (andopy_gui.homes): the tools it's built with, what's kept of it, and the street it stands on, on a
screen and in a headset that isn't there.

    xvfb-run -a -s "-screen 0 1280x800x24" python tests/hub/test_homes.py [test names]    # exits nonzero on failure
"""
import math
import os
import shutil
import sys
import tempfile
import time
import traceback
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SHOTS = os.environ.get("ANDOPY_TEST_SHOTS")
KEPT = tempfile.mkdtemp(prefix="andopy-homes-")
os.environ.update(XDG_CONFIG_HOME=os.path.join(KEPT, "config"), HOME=KEPT, ANDOPY_VR="pretend")
sys.path.insert(0, os.path.join(ROOT, "pc"))

import andopy_pc  # noqa: E402

andopy_pc.setup()

import numpy as np  # noqa: E402
from andopy_gui import friends, gl, net, physics, vr, wayback  # noqa: E402
from andopy_gui.homes import company, home, shelf, site, street  # noqa: E402
from andopy_gui.homes.builder import Builder  # noqa: E402
from procibattle import housein, joinery, made  # noqa: E402

failures = []


def check(name, cond, detail=""):
    if not cond:
        failures.append(name)
        print("FAIL", name, detail)


def drawn(b, a, c, eye=(0.0, 1.7, 9.0)):
    """Presses at one place and lets go at another."""
    for k, p in enumerate((a, c)):
        b.aim(eye, np.subtract(p, eye))
        b.press() if k == 0 else b.drag()
    return b.let_go()


# ---------------------------------------------------------------------- the tools

def test_building():
    b = Builder(shelf.plot())
    b.pick_kind("wall")
    corners = [(-3, 0, -2), (3, 0, -2), (3, 0, 2), (-3, 0, 2)]
    for k in range(4):
        check(f"wall {k}", drawn(b, corners[k], corners[(k + 1) % 4], (0.1, 8.0, 0.2)), b.said)
    walls = b.b.steps
    check("four walls, end to end", len(walls) == 4 and len(b.room(0)) == 4, walls)
    check("as long as they were drawn", sorted(round(s["size"][0], 2) for s in walls) == [4.2, 4.2, 6.2, 6.2], walls)
    # what goes on them is as big as the room is
    for kind, wide in (("floor", (6.2, 4.2)), ("roof", (6.2, 4.2))):
        b.pick_kind(kind)
        b.aim((0, 1.5, 8), (0, -0.05, -1))
        got = b.planned()
        check(f"a {kind} for the room", got and np.allclose((got[0]["size"][0], got[0]["size"][2]), wide) and
              abs(got[0]["at"][1] - walls[0]["size"][1]) < 0.01, got)
    check("put there", b.press() and b.let_go() and b.b.steps[-1].name == "roof", b.said)
    # a door goes in a wall, and nowhere else
    b.pick_kind("door")
    b.aim((0, 1.5, 8), (0.02, -0.05, -1))
    check("a door in it", b.press() and b.let_go() and b.b.steps[-1].name == "door", b.said)
    door = len(b.b.steps) - 1
    check("it's a way through", b.b.ray((*b.b.steps[door]["at"][:1], 1.0, 8.0), (0, 0, -1), 30.0, (door, ))[0] > 6.2)
    n = len(b.b.steps)
    b.aim((0, 1.7, 9), (0.9, -0.5, 0.2))
    b.press()
    check("not in the lawn", not b.let_go() and len(b.b.steps) == n and "wall" in b.said, b.said)
    # the wall's moved, and its door with it
    wall = next(i for i, s in enumerate(b.b.steps) if s.name == "wall" and i != door and door in b.with_it(i))
    was = b.b.steps[door]["at"][2]
    b.pick_tool("move")
    b.aim((2, 1.5, 8), (0, -0.05, -1))
    check("a wall's hit", b.spot[3] == wall, b.spot)
    b.press()
    b.aim((2, 1.5, 8), (0, -0.25, -1))
    b.drag()
    check("it's moved", b.let_go() and b.b.steps[door]["at"][2] > was + 0.2 and
          abs(b.b.steps[wall]["at"][2] - b.b.steps[door]["at"][2]) < 1e-6, b.b.steps)
    b.undo()
    check("and back", b.b.steps[door]["at"][2] == was)
    b.redo()
    check("and again", b.b.steps[door]["at"][2] > was)
    b.undo()
    # bigger, by one of its sides
    b.pick_tool("size")
    b.aim((2, 1.5, 8), (0, -0.05, -1))
    b.press()
    check("it's chosen", b.chosen == wall, b.chosen)
    p = next(p for p, axis, side in b.handles() if axis == 1 and side == 1)
    b.aim((2, 1.5, 8), p - (2, 1.5, 8))
    check("by its top", b.press())
    b.aim((2, 1.5, 8), p + (0, 1, 0) - (2, 1.5, 8))
    b.drag()
    check("it's higher", b.let_go() and abs(b.b.steps[wall]["size"][1] - walls[wall]["size"][1] - 1.0) < 0.3,
          b.b.steps[wall])
    # paint, and away
    b.pick_tool("paint")
    b.pick_colour("blue")
    b.aim((2, 1.5, 8), (0, -0.05, -1))
    b.press()
    check("painted", b.b.steps[wall].colour == b.b.number("blue"), b.b.steps[wall])
    b.pick_tool("away")
    b.aim((2, 1.5, 8), (0, -0.05, -1))
    b.press()
    check("gone, and what was in it", [s.name for s in b.b.steps].count("wall") == 3 and
          "door" not in [s.name for s in b.b.steps], b.b.steps)


def test_shapes_and_hands():
    b = Builder(shelf.plot())
    for kind in [k for k in joinery.PRIMITIVES if k in b.usual]:
        b.pick_kind(kind)
        b.aim((0, 2, 6), (0, -0.4, -1))
        check(f"a {kind}", b.press() and b.let_go() and b.b.steps[-1].name == kind, b.said)
        b.begin(shelf.plot())
    b.pick_kind("box")
    b.aim((0, 2, 6), (0, -0.4, -1))
    b.press()
    b.let_go()
    box = b.b.steps[0]
    b.how = "cut"
    b.pick_kind("can")
    x, y, z = box["at"]
    b.aim((x, y + 0.5, 6), (0, 0, -1))
    b.press()
    b.let_go()
    check("a hole in it", b.b.steps[-1].how == "cut" and b.b.ray((x, y + 0.5, 6), (0, 0, -1), 20.0) is None or
          b.b.ray((x, y + 0.5, 6), (0, 0, -1), 20.0)[0] > 6 - z - box["size"][2] / 2 + 0.05, b.b.steps)
    b.how = "add"
    # by hand
    b.begin(shelf.plot())
    b.b.box((0, 0, 0), (1, 1, 1), "red")
    m = np.eye(4)
    m[:3, 3] = 0.2, 0.5, 0.1
    check("taken hold of", b.grab(m) and b.busy)
    m[:3, 3] = 1.2, 2.5, 0.1
    b.carry(m)
    check("it goes along", b.let_go() and np.allclose(b.b.steps[0]["at"], (1.0, 2.0, 0.0)), b.b.steps)
    m[:3, 3] = 1.2, 2.5, 0.1
    b.grab(m, True)
    b.stretch(2.0)
    m[:3, 3] = 4.2, 2.5, 0.1
    b.carry(m)
    check("another, twice as big", b.let_go() and len(b.b.steps) == 2 and
          np.allclose(b.b.steps[1]["size"], (2, 2, 2)), b.b.steps)
    m[:3, 3] = 0, 40, 0
    m[:3, :3] = np.eye(3)
    check("nothing there", not b.grab(m))


def test_kept():
    s = shelf.Shelf(tempfile.mkdtemp(prefix="andopy-shelf-"))
    b = shelf.cottage("my house")
    s.keep(b)
    s.homes[0], s.homes[3], s.hour = "my house", "other", 21.5
    s.note()
    t = shelf.Shelf(s.where)
    check("what stands where", t.homes == {0: "my house", 3: "other"} and t.hour == 21.5, (t.homes, t.hour))
    c = t.open("my house")
    check("the same steps", list(c.steps) == list(b.steps) and c.colours == b.colours)
    got, card = shelf.unpack(shelf.pack(b, "Robin"))
    check("in a parcel", list(got.steps) == list(b.steps) and card["by"] == "Robin" and card["mine"], card)
    for bad in (b"", b"no", shelf.zlib.compress(b"[1]"), shelf.zlib.compress(b"{}"), shelf.zlib.compress(b"[" * 90000)):
        try:
            shelf.unpack(bad)
            check("no parcel", False, bad[:20])
        except joinery.JoineryError:
            pass
    shutil.rmtree(s.where)


def test_the_street():
    b = [street.house(n) for n in (-5, -4, 1, 4, 5)]
    check("houses", all(len(q.steps) > 20 for q in b if q is not None))
    check("yours, and one that's free", street.kind(0) == "home" and street.kind(3) == "empty")
    kinds = [street.kind(n) for n in range(-60, 60)]
    check("some free, most not", 8 < kinds.count("empty") < 40, kinds.count("empty"))
    for n in (-3, 0, 5, 8):
        p = street.base(n)[:3, 3]
        check(f"plot {n}'s where it is", street.plot_at(p[0], p[2]) == n, p)


# ---------------------------------------------------------------------- on it

class Visit:
    """Somebody at home."""

    def __init__(self, vr_=False, came="hub", shelf_=None, step=None, **more):
        os.environ["ANDOPY_VR"] = "pretend" if vr_ else ""
        vr.settings()["inside"] = True
        self.view = gl.window("home")
        self.view._vr_tried = True
        self.shelf = shelf_ or shelf.Shelf(tempfile.mkdtemp(prefix="andopy-shelf-"))
        self.home, self.time = home.Home(self.view, came, shelf=self.shelf, seed=5, **more), 0.0
        self.head = vr.Pretend(size=(480, 480))
        if vr_:
            vr.start(self.view, self.head, canvas=(960, 600), scale=1.2)
        self.until(lambda: self.home.mode == "street" and not self.home.shut, 60, "it's there", step)

    def until(self, when, most=20.0, what="", step=None):
        until, end = self.time + most, time.perf_counter() + max(60.0, most * 5)

        def draw(f):
            self.time += min(f.dt, 0.05)
            if step is not None:
                step(f)
            keep = self.home.frame(f)
            return keep and not when() and self.time < until and time.perf_counter() < end
        gl.run(self.view, draw)
        if what:
            check(what, when(), (self.home.p, self.home.said))

    def frames(self, n=3, step=None):
        got = []
        self.until(lambda: len(got) >= n, 20, "", lambda f: (got.append(1), step and step(f)))

    def key(self, name, type_="Press"):
        self.view.event_generate(f"<Key{type_}-{name}>", when="now")

    def tap(self, name):
        self.key(name)
        self.frames(2)
        self.key(name, "Release")
        self.frames(1)

    def stand(self, x, z, yaw=None, y=None):
        h = self.home
        h.walker.p = np.array((x, home._low((x, 0, z)) if y is None else y, z), float)
        h.walker.v, h.walker.on, h._was = np.zeros(3), True, None
        h.yaw, h.pitch = h.yaw if yaw is None else yaw, 0.0

    def shot(self, name):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            os.environ.update(ANDOPY_FRAMES="4", ANDOPY_SCREENSHOT=os.path.join(SHOTS, name + ".png"))
            gl.run(self.view, self.home.frame)
            del os.environ["ANDOPY_FRAMES"], os.environ["ANDOPY_SCREENSHOT"]

    def close(self):
        self.home.close()
        vr.stop(self.view)
        self.view.master.destroy()


def test_at_home():
    v = Visit()
    h = v.home
    check("a cottage to begin with", v.shelf.homes == {0: "cottage"} and h.at_home and h.strays is None, v.shelf.homes)
    # up to the front door: it's shut, till it's opened
    door = next(iter(h.plots[0].sites[0].doors.values()))
    x, z = float(door.leaf.matrix[0, 3]), float(door.leaf.matrix[2, 3])
    mid = next(s for s in h.houses[0].steps if s.name == "door")["at"]
    v.stand(mid[0], mid[2] + 2.0, 180.0)
    v.key("w")
    v.until(lambda: h.p[2] < mid[2] - 0.5, 4)
    check("a shut door", h.p[2] > mid[2], (h.p, x, z))
    v.key("w", "Release")
    v.tap("e")
    v.until(lambda: door.share > 0.9, 8, "it opens")
    v.key("w")
    v.until(lambda: h.p[2] < mid[2] - 1.0, 12, "and in")
    v.key("w", "Release")
    check("there's a roof over it", home._within(h.plots[0].sites[0], h.head()) and h.p[1] > 0.02, h.p)
    v.shot("home_inside")
    # building: a wall on the lawn, by the mouse
    v.stand(6.0, 9.0, 180.0)
    v.tap("b")
    check("building", h.building and h.on == 0 and h.builder.b is h.houses[0])
    n = len(h.houses[0].steps)
    h.builder.pick_kind("wall")
    h.pitch = -20.0
    f = {}
    v.frames(2, lambda q: f.update(w=q.width, h=q.height))
    v.view.event_generate("<Motion>", x=int(f["w"] * 0.2), y=int(f["h"] * 0.7), when="now")
    v.frames(2)
    v.shot("home_building")
    v.view.event_generate("<ButtonPress-1>", x=int(f["w"] * 0.2), y=int(f["h"] * 0.7), when="now")
    v.frames(2)
    v.view.event_generate("<B1-Motion>", x=int(f["w"] * 0.4), y=int(f["h"] * 0.7), when="now")
    v.frames(2)
    v.view.event_generate("<ButtonRelease-1>", x=int(f["w"] * 0.4), y=int(f["h"] * 0.7), when="now")
    v.frames(3)
    check("a wall", len(h.houses[0].steps) == n + 1 and h.houses[0].steps[-1].name == "wall", h.houses[0].steps[-1])
    v.tap("z")
    check("undone", len(h.houses[0].steps) == n)
    v.tap("y")
    check("and there again", len(h.houses[0].steps) == n + 1)
    for page in ("Change", "Colours", "Models", "House"):
        h.panel.page = page
        v.frames(3)
    v.tap("b")
    check("kept", not h.building and len(shelf.Shelf(v.shelf.where).open("cottage").steps) == n + 1)
    v.until(lambda: h.walker.on and h.p[1] < 0.05, 8, "on one's feet")
    # it can be bumped into
    s = h.houses[0].steps[-1]
    v.stand(s["at"][0], s["at"][2] + 1.5, 180.0)
    v.key("w")
    v.until(lambda: h.p[2] < s["at"][2] - 0.3, 3)
    v.key("w", "Release")
    check("in the way", h.p[2] > s["at"][2], h.p)
    # another plot: it's free, and what's built there stays there
    q = street.base(3)[:3, 3]
    v.stand(q[0], q[2] + (-9.0 if q[2] > 20 else 9.0), 0.0 if q[2] > 20 else 180.0)
    v.until(lambda: h.ready, 30, "it's there, too")
    h.build(True)
    v.frames(3)
    check("the plot over the way", h.on == 3 and not h.builder.b.steps, h.on)
    h.put(shelf.cottage(v.shelf.new_name("cottage")))
    h.build(False)
    check("two of them", set(shelf.Shelf(v.shelf.where).homes) == {0, 3}, v.shelf.homes)
    # and a neighbour's isn't
    x = street.base(4)[:3, 3]
    v.stand(x[0], street.KERB + 2.0)
    v.until(lambda: h.ready, 30, "next door")
    v.shot("home_street")
    v.close()


def hideout(name="hideout"):
    """A base of a ship's parts: rooms on two floors, a corridor, an airlock, a lift and a ladder."""
    b = joinery.Building(name, shelf.COLOURS)
    b.chamber((0, 0, 0), (7, 3, 6), "hull", "inside")
    b.chamber((0, 3, 0), (7, 3, 6), "hull", "inside")
    b.corridor((6.4, 0, 0), (6, 2.8, 2.4), "hull", "inside")
    b.airlock((11.05, 0, 0), (3.3, 2.8, 2.4), "hull", "inside")
    b.lift((-4.7, 0, 0), (2.4, 6, 2.4), "hull", "inside")
    b.shaft((2.2, 0.2, -2.1), (1.3, 4.2, 1.3), "hull", "inside", turn=0)
    b.hatch((0, 0.2, 2.925), (1.2, 2.1, 0.25), "inside", "hull")
    b.helm((0.3, 0.2, -2.1), (1.8, 1.45, 1.0), "inside", "hull")
    b.seat((0.3, 0.2, -1.0), (0.75, 1.35, 0.8), "hull", "inside", turn=180)
    b.console((-2.2, 0.2, -2.1), (1.6, 1.35, 0.8), "inside", "hull")
    b.screen((3.3, 1.2, 1.6), (1.4, 0.9, 0.1), "hull", turn=270)
    b.sleeper((-2.4, 3.2, -1.5), (1.05, 1.05, 2.3), "inside", "hull")
    b.bunk((0, 3.2, -1.6), (1.0, 2.1, 2.1), "hull", "inside")
    b.locker((-2.2, 0.2, 2.4), (0.8, 2.0, 0.55), "hull", "inside", turn=180)
    b.plating((4, 0, 6), (4, 3, 0.3), "hull", "steel")
    b._did.clear()
    return b


def test_a_base():
    """Built of a ship's parts: with the builder's tools, and walked about in."""
    b = shelf.plot()
    b.colours.pop("hull")
    b = Builder(b)
    b.pick_kind("chamber")
    check("its colours come with it", "hull" in b.b.colours, list(b.b.colours))
    check("a room, drawn out", drawn(b, (-3, 0, -3), (3, 0, 2), (0.1, 8.0, 0.2)), b.said)
    b.pick_kind("corridor")
    check("a corridor from its side", drawn(b, (3, 1, 0), (9, 0, 0), (9.0, 3.0, 4.0)), b.said)
    s = b.b.steps[-1]
    check("level with it", s.name == "corridor" and s["at"][1] == 0.0 and abs(s["at"][2]) < 0.3, s["at"])
    inside = [q for q in b.b.things() if q.step == 0]
    check("and open into it", not any(t.shape.holds((2.95, 1.2, s["at"][2])) for t in inside))
    b.pick_kind("hatch")
    b.aim((0, 1.7, 8.0), (0, -0.05, -1))
    check("a hatch in its wall", b.press() and b.let_go(), b.said)
    s = b.b.steps[-1]
    check("on its floor, in the middle of the wall", np.allclose(s["at"][1:], (0.2, 1.925), atol=0.01), s["at"])
    b.tool = "move"
    check("it goes along with the room", len(b.with_it(0)) == 1, b.with_it(0))


class Base(Visit):
    """In a base of one's own."""

    def __init__(self):
        super().__init__()
        h = self.home
        h.build(True)
        self.frames(2)
        h.put(hideout(self.shelf.new_name("hideout")))
        h.build(False)
        self.until(lambda: h.ready and h.plots[0].sites[0].painted, 40, "it's there")
        self.site = s = h.plots[0].sites[0]
        self.steps = {q.name: i for i, q in enumerate(s.b.steps)}

    def go(self, x, y, z, way):
        B = self.site.base
        p, d = (B @ (x, y, z, 1.0))[:3], B[:3, :3] @ np.array(way, float)
        self.stand(p[0], p[2], math.degrees(math.atan2(d[0], d[2])), p[1])
        self.frames(4)

    at = property(lambda self: np.linalg.inv(self.site.base)[:3] @ (*self.home.p, 1.0))

    def doors(self, name):
        return sorted((d for d in self.site.doors.values() if d.step == self.steps[name]), key=lambda d: d.group)

    def ahead(self, when, most=6, what=""):
        self.key("w")
        self.until(when, most, what)
        self.key("w", "Release")


def test_in_a_base():
    """Hatches and an airlock, walked through."""
    v = Base()
    v.go(0, 0.25, 6.0, (0, 0, -1))
    v.shot("base_outside")
    v.ahead(lambda: v.at[2] < 2.9, 3)
    check("a shut hatch", v.at[2] > 2.95, v.at)
    v.tap("e")
    v.until(lambda: v.doors("hatch")[0].share > 0.99, 5, "it slides open")
    v.ahead(lambda: v.at[2] < 1.5, 5, "and in")
    v.go(-1.0, 0.25, 2.3, (0.4, 0, -1))
    v.shot("base_room")
    v.go(5.0, 0.25, 0, (1, 0, 0))
    v.shot("base_corridor")
    v.ahead(lambda: v.at[0] > 9.0)
    check("down the corridor to the airlock", 8.0 < v.at[0] < 9.5, v.at)
    near, far = v.doors("airlock")[::2]
    v.tap("e")
    v.until(lambda: near.share > 0.99, 5, "its first hatch")
    v.site.touch(far)
    v.frames(2)
    check("one's shut before the other opens", far.share < 0.01 and near.want == 0.0, (far.share, near.want))
    v.until(lambda: far.share > 0.99, 6, "then it does")
    v.frames(3)
    check("and is shut", near.share < 0.01 and near.leaf.locked, (near.share, near.leaf.locked))
    v.close()


def test_a_bases_lift():
    """A lift takes one up, and comes to who waits for it."""
    v = Base()
    lift = v.doors("lift")[0]
    v.go(-4.7, 0.25, 0, (1, 0, 0.9))
    v.shot("base_lift")
    v.site.touch(lift)
    v.until(lambda: lift.share > 0.99, 8, "up")
    v.frames(5)
    check("and somebody in it", abs(v.at[1] - 3.2) < 0.06, v.at)
    v.go(-4.7, v.at[1], 0, (1, 0, 0))
    v.ahead(lambda: v.at[0] > -2.0, 6, "out on the next floor")
    check("still up there", abs(v.at[1] - 3.2) < 0.06, v.at)
    v.go(1.5, 3.25, 2.2, (-0.75, 0, -1))
    v.shot("base_sleeper")
    v.go(-3.0, 0.25, 0, (-1, 0, 0))
    v.until(lambda: lift.share < 0.01, 9, "it comes to who waits for it")
    v.close()


def test_a_name_for_it():
    s = shelf.Shelf(tempfile.mkdtemp(prefix="andopy-shelf-"))
    v = Visit(shelf_=s)
    h = v.home
    h.build(True)
    v.frames(3)
    h.houses[0].name = "Gull Cottage"
    h.changed.add(0)
    h.save()
    check("it's called that", s.homes == {0: "Gull Cottage"} and [n.lower() for n in s.look()] == ["gull cottage"],
          (s.homes, s.names))
    h.put(shelf.plot(s.new_name("house")))
    check("an empty plot", s.homes == {} and [n.lower() for n in s.look()] == ["gull cottage"], (s.homes, s.names))
    v.close()
    with open(s.path("Gull Cottage"), "w") as f:         # (whoever writes their own can get it wrong)
        f.write("1 / 0\n")
    s.homes[0] = "Gull Cottage"
    s.note()
    v = Visit(shelf_=shelf.Shelf(s.where))
    check("it says so", "Gull" in v.home.said, v.home.said)
    v.home.build(True)
    v.frames(3)
    v.home.houses[0].box((0, 0, 0), (1, 1, 1), "red")
    v.home.changed.add(0)
    v.close()
    with open(s.path("Gull Cottage")) as f:
        check("and leaves it be", f.read() == "1 / 0\n")


def test_from_the_backrooms():
    v = Visit(came="backrooms")
    h = v.home
    check("a good way off", 80 < abs(h.p[0]) < 130 and not v.shelf.homes and not h.at_home, h.p)
    v.until(lambda: h.strays.all, 30, "somebody's about")
    q = h.strays.all[0]
    check("on the street, not in a house", not h.strays.world.solid(q.x, q.z), (q.x, q.z))
    w = h.strays.world
    at = [n for n in street.near(h.p[0], 30) if street.kind(n) == "house"][0]
    inside = street.base(at)[:3, 3]
    check("a house is shut to them", w.solid(inside[0] + 4.5, inside[2]) or w.solid(inside[0], inside[2] + 3.5) or
          any(w.solid(inside[0] + x, inside[2]) for x in np.arange(-6, 6, 0.3)))
    # it gets you
    q.x, q.z = float(h.p[0]) + 1.2, float(h.p[2])
    was = h.p.copy()

    def near(f):
        for q in h.strays.all if h.strays is not None else ():
            q.x, q.z, q.state = float(h.p[0]) + 0.3, float(h.p[2]), "hunt"
    v.until(lambda: "wake" in h.said, 25, "caught, and awake again", near)
    check("somewhere else", abs(h.p[0] - was[0]) > 10 and not h.strays.all, (h.p, was))
    v.until(lambda: not h.shut and h.ready, 40)
    h.strays.wait = 0.0
    v.until(lambda: h.strays.all, 30)
    # a home, and they're gone
    x = h.arch[0, 3]
    v.stand(x + 4.0, 9.0, 180.0)
    v.until(lambda: h.ready, 40, "the plot with the arch")
    h.build(True)
    v.frames(3)
    h.put(shelf.cottage())
    h.build(False)
    v.frames(3)
    check("nobody else, now", h.strays is None and h.at_home and v.shelf.homes == {0: "cottage"})
    v.close()


def test_the_way_out():
    """Through the arch: to the hub it came from, or to one of its own."""
    got = []
    land, was = wayback.land, os.environ.get(wayback.HUB)
    wayback.land = lambda *a, **k: got.append((a[1:], k))
    os.environ[wayback.HUB] = "1"
    try:
        v = Visit(who={"people": "robot"})
        h = v.home
        h.yaw = 0.0
        v.key("w")
        v.until(lambda: got, 10, "through it")
        v.key("w", "Release")
        check("to where the hub's arch is", got and got[0] == (("home", {"people": "robot"}), {"by": "arch"}), got)
        v.close()
    finally:
        wayback.land = land
        os.environ.pop(wayback.HUB) if was is None else os.environ.update({wayback.HUB: was})
    v = Visit()
    v.home.leave()
    v.until(lambda: v.home.hub.mode == "house", 60, "a hub of its own")
    v.close()


class There:
    """Somebody else's end: as much of a Home as a Company needs."""
    stage = strays = on = None
    yaw = pitch = 0.0

    def __init__(self, houses=(), at=(0.0, 0.0, 9.0)):
        self.houses, self.plots, self.said, self.p = dict(houses), {}, [], np.array(at, float)
        self.shelf, self.hours = company.Theirs(), []
        self.shelf.homes = {n: b.name for n, b in self.houses.items()}
        self.walker, self.builder = types.SimpleNamespace(at=self.p), types.SimpleNamespace(busy=False)

    def _house(self, n):
        return self.houses[n]

    def head(self):
        return self.p + (0.0, 1.65, 0.0)

    def say(self, words):
        self.said.append(words)

    def sound(self, *a):
        pass

    def arrive(self, n, b):
        self.houses[n] = b

    def at_hour(self, h):
        self.hours.append(h)


class Hubs:
    """The hub's end of the files between it and a home's program."""

    def __init__(self, **d):
        self.folder = tempfile.mkdtemp(prefix="andopy-hub-")
        os.environ["ANDOPY_FRIENDS"] = self.folder
        friends._link.clear()
        self.pipe = friends.Pipe(self.folder, "hub.json", "game.json")
        self.pipe.mine = {"here": [], "all": [], "me": "Wren", "relay": "", "guests": [[3, "Ada"]], "over": [], **d}

    def way(self, name="Wren"):
        return company.Invitation(name, self.pipe.its["home"]["at"]).way()

    def close(self):
        del os.environ["ANDOPY_FRIENDS"]
        friends._link.clear()
        shutil.rmtree(self.folder, ignore_errors=True)


def test_a_friend_comes():
    """Your home's open to whoever's been asked, and to nobody else: they see what stands there, and you them."""
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    k = Hubs()
    v = Visit()
    h, c, seen = v.home, v.home.company, []

    def step(f):
        k.pipe.step()
        for q in seen:
            q.step(min(f.dt, 0.05))
    v.frames(30, step)
    check("nobody's asked, and it's shut", c.room is None and k.pipe.its.get("home") == {"at": None}, k.pipe.its)
    k.pipe.mine["over"] = [3]
    v.until(lambda: (k.pipe.its.get("home") or {}).get("at"), 15, "it's open", step)
    # somebody who only knows where it is
    way = k.way()
    bad = company.Company(There(), {**way, "key": "0" * 16})
    seen.append(bad)
    v.until(lambda: bad.lost, 20, "not without the key", step)
    check("and they've seen nothing", not bad.home.houses and not c.friends and "asked over" in bad.lost, bad.lost)
    # and Ada, who has it
    ada = company.Company(There(), way)
    seen[:] = [ada]
    v.until(lambda: ada.ready and c.there and c.there[0].who.rows(), 60, "she's there", step)
    check("she sees the house", ada.home.houses[0].text() == h.houses[0].text(), ada.home.houses)
    check("and what time it is", abs(ada.home.hours[-1] - h.shelf.hour) < 0.02, ada.home.hours)
    check("each knows where the other is", np.allclose(c.there[0].at, ada.home.p, atol=0.05) and ada.there and
          np.allclose(ada.there[0].head, h.head(), atol=0.1), (c.there[0].at, ada.there))
    v.stand(-3.0, 13.0, 143.0)
    v.frames(5, step)
    check("she's drawn", c.rows(np.eye(4)))
    v.shot("home_friend")
    # what's built, she sees; and a door that's opened
    h.build(True)
    v.frames(3, step)
    n = len(h.houses[0].steps)
    h.houses[0].box((5, 0, 5), (1, 1, 1), "red")
    h.changed.add(0)
    v.until(lambda: len(ada.home.houses[0].steps) == n + 1, 15, "what's new", step)
    h.build(False)
    door = next(iter(h.plots[0].sites[0].doors.values()))
    said, was = [], ada._door
    ada._door = lambda *a: (said.append(a), was(*a))
    h.plots[0].sites[0].touch(door)
    v.until(lambda: said, 10, "she hears of the door", step)
    check("which one", said and said[0][:3] == (0, 0, door.step) and said[0][4] == 100, said)
    v.until(lambda: door.share > 0.95 and door.want is None, 10, "it's open", step)
    ada.room.send(["door", *said[0][:4], 0])
    v.until(lambda: door.share < 0.05, 10, "she shuts it", step)
    # what nobody's program ought to say
    was = {n: b.text() for n, b in h.houses.items()}, h.shelf.hour, len(c.friends)
    for m in (None, 5, [], ["street", {"0": "0" * 20}, 5], ["house", 0, "0" * 20, 0, 1, "AAAA"],
              ["door", 0, 0, 0, 0, 101], ["door", "a", None, 1, 1, 1], ["at", "street", [9 ** 12, 0, 0], None, False],
              ["who", {}, 5], ["_open"], ["piece", "gift", 1, 1, 1, 1]):
        ada.room.send(m)
        c.room.send(m)
    v.frames(20, step)
    check("nonsense changes nothing", was == ({n: b.text() for n, b in h.houses.items()}, h.shelf.hour,
                                              len(c.friends)) and c.on and ada.on, h.houses)
    ada.close()
    v.until(lambda: not c.friends, 40, "she's gone home", step)
    seen.clear()
    v.close()
    k.close()


def test_things_together():
    """A loose thing's where whoever moved it left it, for everybody; and back, once the house is built on."""
    net._settings.clear()
    net._settings.update(name="Wren", relay="", password="", address="")
    k = Hubs(over=[3])
    v = Visit()
    h, c = v.home, v.home.company
    b = h.houses[0]
    b.all([s for s in b.steps if s.name == "floor"][:1])
    top = b.bounds[1][1]
    for i, name in enumerate(("stool", "crate")):
        b.box((-1.5 + 3 * i, top, 0), (0.4, 0.4, 0.4), next(iter(b.colours)), name=name)
        b.prop(name, True)
    h.changed.add(0)
    worlds = []

    class Far(There):
        """One with physics of its own."""
        def __init__(self):
            super().__init__()
            self.world = physics.World()
            worlds.append(self)

        def arrive(self, n, b):
            super().arrive(n, b)
            s = site.Site(b, self.world, base=h.plots[n].sites[0].base)
            s.update(draw=False)
            s.let(True)
            self.plots[n] = types.SimpleNamespace(sites=[s], base=h.plots[n].base)

    some = []

    def step(f):
        k.pipe.step()
        for q in some:
            q.step(min(f.dt, 0.05))
            q.home.world.step(min(f.dt, 0.05))
            for p in q.home.plots.values():
                p.sites[0].step(min(f.dt, 0.05))

    def at(q, name):
        return q.plots[0].sites[0].loose[name].body

    def alike(name, far=0.02):
        return all(0 in q.plots and math.dist(at(q, name).p, at(h, name).p) < far for q in worlds)
    v.until(lambda: (k.pipe.its.get("home") or {}).get("at"), 15, "it's open", step)
    way = k.way()
    ada = company.Company(Far(), way)
    some.append(ada)
    v.until(lambda: ada.ready and c.there, 60, "she's there", step)
    v.until(lambda: at(h, "stool").kind == physics.FREE, 10, "it's loose", step)
    check("all as it was built", alike("stool", 0.002) and not c.things.off and not ada.things.off)
    # the host's hand
    home_, was = at(h, "stool").p.copy(), at(h, "crate").p.copy()
    m = at(h, "stool").matrix
    g = physics.Grip(h.world)
    g.at(m, 1 / 60)
    g.take(at(h, "stool"))

    def lift(f):
        m[1, 3] = min(home_[1] + 1.0, m[1, 3] + 0.03)
        g.at(m, 1 / 60)
        step(f)
    v.until(lambda: at(ada.home, "stool").p[1] > home_[1] + 0.9, 15, "she sees it lifted", lift)
    low = []
    v.frames(15, lambda f: (lift(f), low.append(at(ada.home, "stool").p[1])))
    check("and it doesn't sink in between", min(low) > home_[1] + 0.85, min(low))
    # she takes it out of nobody's hand, and it's hers once it's let go of
    g.drop()
    at(h, "stool").go((1.0, 1.0, 1.5))
    v.until(lambda: at(h, "stool").asleep and not c.things._said, 20, "it's down", step)
    v.until(lambda: alike("stool"), 5, "it lies in the same place", step)
    check("the other one never stirred", math.dist(at(ada.home, "crate").p, was) < 0.005, at(ada.home, "crate").p)
    m = at(ada.home, "crate").matrix
    g = physics.Grip(ada.home.world)
    g.at(m, 1 / 60)
    g.take(at(ada.home, "crate"))

    def hers(f):
        m[1, 3] = min(was[1] + 0.8, m[1, 3] + 0.03)
        g.at(m, 1 / 60)
        step(f)
    v.until(lambda: at(h, "crate").p[1] > was[1] + 0.7, 15, "the host sees hers", hers)
    g.drop()
    at(ada.home, "crate").go((-1.0, 0.5, 1.0))
    v.until(lambda: at(ada.home, "crate").asleep and not ada.things._mine, 20, "hers is down", step)
    v.until(lambda: alike("crate"), 5, "the same place again", step)
    # somebody who comes later, and nonsense
    bo = company.Company(Far(), way)
    some.append(bo)
    v.until(lambda: bo.ready and 0 in bo.home.plots and alike("crate") and alike("stool"), 60, "as it lies now", step)
    row, before = c.things._row((0, 0, "crate"), 2), at(h, "crate").p.copy()
    for bad in (None, [5], [row[:5]], [[*row[:4], [10 ** 9, 0, 0], *row[5:]]], [[*row[:5], [0, 0, 0, 0], *row[6:]]],
                [[*row[:-1], 7]], [[0, 0, "no such thing", *row[3:]]], [[*row[:3], "0" * 20, *row[4:]]], [row] * 30):
        bo.room.send(["lies", bad])
    v.frames(20, step)
    check("nonsense moves nothing", math.dist(at(h, "crate").p, before) < 0.005 and c.on and bo.on)
    # building has it all back
    h.build(True)
    v.frames(3, step)
    v.until(lambda: all(math.dist(at(q, "stool").p, home_) < 0.02 for q in worlds), 10, "it's all back", step)
    h.build(False)
    v.until(lambda: at(h, "stool").kind == physics.FREE, 10, "loose again", step)
    v.frames(10, step)
    check("and stays there", alike("stool") and math.dist(at(h, "stool").p, home_) < 0.02, at(h, "stool").p)
    for q in some:
        q.close()
    v.close()
    k.close()


def test_at_a_friends():
    """In somebody else's home: what they've built stands there, it's theirs alone to build, and it ends with them."""
    net._settings.clear()
    net._settings.update(name="Ada", relay="", password="", address="")
    k = Hubs(over=[1])
    b, ivy = shelf.cottage("gull cottage"), shelf.cottage("ivy")
    host = company.Company(There({0: b, 3: ivy}))

    def pump(*_):
        friends.link().step()
        k.pipe.step()
        host.step(0.02)
    until = time.time() + 20
    while not (k.pipe.its.get("home") or {}).get("at") and time.time() < until:
        pump()
        time.sleep(0.01)
    kept = shelf.Shelf(tempfile.mkdtemp(prefix="andopy-shelf-"))
    v = Visit(shelf_=kept, visit=k.way("Wren"), step=pump)
    h = v.home
    check("theirs, and not yours", h.houses[0].name == "gull cottage" and h.houses[3].name == "ivy" and
          h.shelf is not kept, h.houses)
    v.until(lambda: h.company.there, 30, "they're there", pump)
    v.tap("b")
    check("nothing's built", not h.building and "Wren" in h.said, h.said)
    b.box((3, 0, 6), (1, 2, 1), "red")
    v.until(lambda: len(h.houses[0].steps) == len(b.steps) and h.plots[0].sites[0].painted, 20, "but by them", pump)
    v.shot("home_at_a_friends")
    got, land, was = [], wayback.land, os.environ.get(wayback.HUB)
    wayback.land = lambda *a, **q: got.append(a[1:])
    os.environ[wayback.HUB] = "1"
    try:
        host.close()
        v.until(lambda: got, 40, "they've gone, and you're back in the hub")
        v.frames(10)
        check("once", len(got) == 1 and got[0][0] == "home", got)
    finally:
        wayback.land = land
        os.environ.pop(wayback.HUB) if was is None else os.environ.update({wayback.HUB: was})
    v.close()
    check("nothing's kept", not kept.homes and not os.path.exists(os.path.join(kept.where, shelf.NOTE)), kept.homes)
    k.close()
    for row in (None, [], [["8.8.8.8"], 1, "", "0" * 15], [["x"], 1, "", "0" * 16], [[], 70000, "", "0" * 16],
                [[], 1, "a b", "0" * 16]):
        try:
            company.Invitation("x", row)
            check("no invitation", False, row)
        except (ValueError, TypeError):
            pass
    check("only to somewhere near", company.Invitation("x", [["8.8.8.8", "10.0.0.2"], 1, "", "0" * 16]).ats ==
          ["10.0.0.2"])


def villa(path):
    """A house as another program writes one: a hut with a doorway, a door, a table, two stools and a picture."""
    def box(size, at, turn=0):
        p, t = made.shape_box(size)
        return np.array(p) @ made.turned((turn, 0, 0)).T + at, np.array(t)

    def both(*some):
        n = np.cumsum([0] + [len(p) for p, _ in some])
        return np.concatenate([p for p, _ in some]), np.concatenate([t + k for (_, t), k in zip(some, n)])

    def stool(x, z):
        return both(box((0.4, 0.05, 0.4), (x, 0.6, z)),
                    *(box((0.05, 0.42, 0.05), (x + a, 0.385, z + b)) for a in (-0.15, 0.15) for b in (-0.15, 0.15)))
    rows = [("Floor", "Oak", box((6, 0.2, 5), (0, 0.1, 0))), ("Roof", "Slate", box((6.4, 0.2, 5.4), (0, 2.9, 0))),
            ("Wall_1", "Brick", box((6, 2.6, 0.2), (0, 1.5, -2.4))),
            ("Wall_2", "Brick", box((0.2, 2.6, 4.6), (-2.9, 1.5, 0))),
            ("Wall_3", "Brick", box((0.2, 2.6, 4.6), (2.9, 1.5, 0))),
            ("Wall_4", "Brick", box((2.4, 2.6, 0.2), (-1.8, 1.5, 2.4))),
            ("Wall_5", "Brick", box((2.4, 2.6, 0.2), (1.8, 1.5, 2.4))),
            ("Door", "Green", box((1.18, 2.58, 0.06), (0, 1.5, 2.4))),
            ("Table", "Oak", both(box((1.2, 0.05, 0.8), (-1.5, 0.95, -1)), box((0.1, 0.72, 0.1), (-1.5, 0.565, -1)))),
            ("Stool", "Pine", stool(1.0, 0.0)), ("Stool.001", "Pine", stool(1.8, -1.2)),
            ("Picture", "Red", box((0.8, 0.6, 0.04), (0, 1.7, -2.28)))]
    out, n = [], 1
    for name, mat, (p, t) in rows:
        out += [f"o {name}", f"usemtl {mat}"] + ["v %.5f %.5f %.5f" % tuple(q * 100) for q in p]
        out += ["f " + " ".join(str(k + n) for k in q) for q in t]
        n += len(p)
    with open(path, "w") as f:
        f.write("\n".join(out))


def test_from_another_program():
    """A file in the folder becomes a house on the plot, with what was in it: to pick up, and to put elsewhere."""
    v = Visit()
    h = v.home
    os.makedirs(v.shelf.where, exist_ok=True)
    villa(os.path.join(v.shelf.where, "Summer House.obj"))
    with open(os.path.join(v.shelf.where, "broken.glb"), "wb") as f:
        f.write(b"glTF nothing of the kind")
    v.stand(0.0, 9.0, 180.0)
    h.build(True)
    v.frames(2)
    q = h.bringer
    q._at = -99.0
    check("both are there to choose", [os.path.basename(p) for p in q.files] == ["broken.glb", "Summer House.obj"],
          q.files)
    q.start(q.files[0])
    h.panel.page = "House"
    v.until(lambda: not q.busy, 20)
    q.look()
    check("a broken one", q.pack is None and "broken.glb" in q.said, q.said)
    q.start(q.files[1])
    v.until(lambda: not q.busy, 30)
    q.look()
    check("its size is guessed", q.pack is not None and q.pack.unit == "centimetres" and abs(q.pack.size[1] - 3) < 0.05,
          (q.pack, q.said))
    q.start(q.path, up="z")                              # (lying down, and stood up again)
    v.until(lambda: not q.busy, 30)
    q.look()
    check("lying", q.pack is not None and q.pack.up == "z" and q.pack.size[1] > 4.9, (q.pack, q.said))
    q.start(q.path)
    v.until(lambda: not q.busy, 30)
    q.look()
    # the page itself: what came of it, and then the files there are
    imgui = home.imgui
    folds, page, pack = imgui.collapsing_header, h.panel.page, q.pack
    imgui.collapsing_header = lambda words, *a: words == "From another program" or folds(words, *a)
    try:
        h.panel.page = "House"
        v.frames(3)
        v.shot("home_import")
        q.pack = None
        v.frames(3)
        v.shot("home_import_files")
        check("the page is drawn", q.pack is None and not q.busy, q.said)
    finally:
        imgui.collapsing_header, h.panel.page, q.pack = folds, page, pack
    check("put there", q.put() and h.houses[0].name == "summer house", h.houses[0].name)
    b = h.houses[0]
    check("what's loose", b.props == {"table", "stool", "stool 2"}, b.props)
    v.until(lambda: h.ready, 20, "it's drawn")
    site_ = h.plots[0].sites[0]
    check("while building it all stands fast", all(k.body.kind == physics.FIXED for k in site_.loose.values()))
    v.shot("home_brought")
    # its things are to be had again
    check("a pack of it", h.panel.packs.names == ["summer house"] and h.panel.packs.things("summer house") == [
        ("picture", False), ("stool", True), ("table", True), ("shell", False)], h.panel.packs.things("summer house"))
    h.panel.page = "Models"
    v.frames(2)
    n = len(b.steps)
    h.builder.pick_own("stool", h.panel.packs.open("summer house", "stool"))
    h.builder.aim((0, 3, 9), (0.0, -1.0, -0.2))
    check("before it's put there", len(h.builder.ghosts()) == 5 and h.builder.fits)
    h.builder.press()
    check("another stool", h.builder.let_go() and len(b.steps) == n + 5 and "stool 3" in b.props, b.props)
    v.frames(3)
    i = len(b.steps) - 1
    h.builder.pick_tool("away")
    h.builder.remove(i)
    check("gone, all of it", len(b.steps) == n)
    h.builder.undo()
    was = [np.array(s["at"]) for s in b.steps[n:]]
    h.builder.chosen = i
    h.builder.raise_(0.5)
    check("up, all of it", all(abs(s["at"][1] - w[1] - 0.5) < 1e-3 for s, w in zip(b.steps[n:], was)))
    h.builder.undo()
    # in and out of the house, with a stool in one's hands
    h.build(False)
    v.until(lambda: h.walker.on, 8, "on one's feet")
    kept = shelf.Shelf(v.shelf.where).open("summer house")
    check("kept", kept.text() == b.text() and kept.props == b.props)
    stool = site_.loose["stool"]
    check("it can be taken now", stool.body.kind == physics.FREE and stool.body.asleep and not site_.stirring)
    at = stool.body.p.copy()
    v.stand(at[0] + 0.0, at[2] + 1.0, 180.0)
    h.pitch = -50.0
    v.frames(3)
    check("the stool's before one", h._takeable() is not None and h._takeable()[0] is stool.body, h._takeable())
    v.shot("home_take")
    v.tap("e")
    check("taken", h.fist.held is stool.body)
    h.pitch = 0.0
    v.frames(40)
    check("held up", stool.body.p[1] > 1.0, stool.body.p)
    h._let_go(5.0)
    v.until(lambda: stool.body.asleep, 12, "it lies still again")
    check("it's gone some way", np.linalg.norm(stool.body.p - at) > 0.5 and stool.body.p[1] < 1.2, stool.body.p)
    v.shot("home_thrown")
    h.build(True)
    v.frames(2)
    check("back where it was put", np.allclose(site_.loose["stool"].body.p, at, atol=1e-3))
    # and it can be said that it stands fast
    h.builder.chosen = next(k for k, s in enumerate(b.steps) if s.label == "stool")
    h.builder.loose(False)
    v.frames(3)
    check("fast", "stool" not in b.props and "stool" not in site_.loose, b.props)
    h.builder.loose(True)
    v.frames(3)
    check("and loose", "stool" in site_.loose)
    v.close()


def test_taken_by_hand():
    """What's loose in the house, with a hand of one's own."""
    where = shelf.Shelf(tempfile.mkdtemp(prefix="andopy-shelf-"))
    villa(os.path.join(where.where, "hut.obj"))
    where.keep(housein.read(os.path.join(where.where, "hut.obj")).whole())
    where.homes[0] = "hut"
    v = Visit(True, shelf_=where)
    h, head = v.home, v.head
    v.until(lambda: h.ready, 30, "it's there again")
    body = h.plots[0].sites[0].loose["stool"].body
    v.stand(body.p[0], body.p[2] + 0.6, 180.0)
    v.frames(3)
    p = (np.linalg.inv(h._seat()) @ (*(body.p + (0, 0.22, 0.12)), 1.0))[:3]
    head.grip[1] = vr.Pose(p, vr.turned(tilt=-40))
    head.aim[1] = head.grip[1]
    v.frames(4)
    head.squeeze[1] = 1.0
    v.frames(6)
    head.grip[1] = vr.Pose(p + (0, 0.6, 0), head.grip[1].R)
    v.frames(30)
    check("in the hand", bool(body.held) and body.p[1] > 0.6, (body.p, body.held))
    v.shot("home_in_hand")
    v.close()


def test_by_hand():
    """In a headset: the tools on one arm, and the other has the tool."""
    v = Visit(True)
    h, head = v.home, v.head
    v.stand(3.0, 8.0, 180.0)
    v.frames(3)
    head.buttons[0] = {"y"} if "y" in vr.BUTTON_BITS else {"second"}
    v.frames(2)
    head.buttons[0] = set()
    v.until(lambda: h.building and h.on == 0, 5, "building")
    s = h.stage
    v.frames(4)
    check("the tools, on the arm", h.tools in s.more and h.tools.shown and s.strip == home.CARD[0], s.more)
    n = len(h.houses[0].steps)
    h.builder.pick_kind("box")
    head.grip[0] = vr.Pose((-0.6, -0.5, 0.2), vr.turned(tilt=-25))         # (out of the way)
    head.aim[1] = vr.Pose((0.25, -0.2, -0.3), vr.turned(tilt=-20))
    v.frames(3)
    check("a line from it", h._beam is not None and h.builder.spot is not None, h.builder.spot)
    head.trigger[1] = 1.0
    v.frames(3)
    head.trigger[1] = 0.0
    v.frames(3)
    b = h.houses[0]
    check("a box", len(b.steps) == n + 1 and b.steps[-1].name == "box", b.steps[-1])
    v.shot("home_by_hand")
    # taken hold of, and carried
    was = np.array(b.steps[-1]["at"])
    m = np.linalg.inv(h.plots[0].sites[0].base) @ h._hand(s.hands[1])
    to = b.steps[-1]["at"] + np.array((0, b.steps[-1]["size"][1] / 2, 0)) - m[:3, 3]
    back = np.linalg.inv(h._seat())[:3, :3] @ h.plots[0].sites[0].base[:3, :3] @ to
    yaw = math.degrees(math.atan2(-back[0], -back[2]))
    tilt = math.degrees(math.atan2(back[1], math.hypot(*back[[0, 2]])))
    head.aim[1] = vr.Pose((0.25, -0.2, -0.3), vr.turned(yaw, tilt))
    v.frames(3)
    head.squeeze[1] = 1.0
    v.frames(3)
    check("in hand", h.builder.busy, (h.builder.spot, h.builder.marked()))
    head.grip[1] = vr.Pose((head.grip[1].p[0] + 1.0, head.grip[1].p[1], head.grip[1].p[2]), head.grip[1].R)
    v.frames(4)
    head.squeeze[1] = 0.0
    v.frames(4)
    check("it's gone along", not h.builder.busy and abs(np.linalg.norm(b.steps[-1]["at"] - was) - 1.0) < 0.3,
          (was, b.steps[-1]["at"]))
    head.buttons[1] = {"b"} if "b" in vr.BUTTON_BITS else {"second"}
    v.frames(3)
    head.buttons[1] = set()
    v.frames(3)
    check("B undoes", np.allclose(b.steps[-1]["at"], was), b.steps[-1]["at"])
    # its stick turns you, and lifts you
    y, yaw = h.p[1], s.world.origin.copy()
    head.stick[1] = 0.0, 1.0
    v.until(lambda: h.p[1] > y + 1.0, 6, "up")
    head.stick[1] = 1.0, 0.0
    v.frames(10)
    head.stick[1] = 0.0, 0.0
    check("round", not np.allclose(s.world.origin[:3, :3], yaw[:3, :3], atol=1e-3))
    h.build(False)
    v.until(lambda: h.walker.on and h.p[1] < 0.6, 8, "down again")
    check("the arm's free", h.tools not in s.more)
    v.close()


if __name__ == "__main__":
    tests = {k: t for k, t in list(globals().items()) if k.startswith("test_")}
    for name in sys.argv[1:] or tests:
        t = time.perf_counter()
        try:
            tests[name]()
        except Exception:  # noqa: BLE001
            failures.append(name)
            traceback.print_exc()
        print(f"-- {name}  {time.perf_counter() - t:.0f}s", flush=True)
    shutil.rmtree(KEPT, ignore_errors=True)
    print("FAILED: " + ", ".join(failures) if failures else "all home tests passed")
    sys.exit(bool(failures))
